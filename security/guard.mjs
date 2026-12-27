import { readdir, readFile, rm } from "node:fs/promises";
import { extname, join, relative, sep } from "node:path";
import { fileURLToPath } from "node:url";
import { cspHeader, cspMeta } from "./csp.mjs";
import { findSvgProblem } from "./content.mjs";

const PUBLIC_EXTENSIONS = new Set([".svg", ".png", ".jpg", ".jpeg", ".webp", ".avif", ".gif", ".pdf", ".txt"]);
/** The only script served as is: it sets the colour theme before first paint. */
const PUBLIC_SCRIPTS = new Set(["theme-init.js"]);

/** @param {string} dir @returns {Promise<string[]>} */
async function listFiles(dir) {
  const entries = await readdir(dir, { withFileTypes: true, recursive: true });
  return entries.filter((entry) => !entry.isDirectory()).map((entry) => join(entry.parentPath, entry.name));
}

/** @param {string} dir @returns {Promise<string[]>} */
export async function checkPublicFiles(dir) {
  const problems = [];
  for (const file of await listFiles(dir)) {
    const name = relative(dir, file).split(sep).join("/");
    const extension = extname(name).toLowerCase();
    if (PUBLIC_SCRIPTS.has(name)) continue;
    if (!PUBLIC_EXTENSIONS.has(extension)) {
      problems.push(`public/${name}: this file type is not published. Use an image or a PDF.`);
    } else if (extension === ".svg") {
      const problem = findSvgProblem(await readFile(file));
      if (problem) problems.push(`public/${name}: the SVG contains ${problem}.`);
    }
  }
  return problems;
}

/** @param {string} dir @returns {Promise<string[]>} */
export async function checkBuiltPages(dir) {
  const problems = [];
  for (const file of (await listFiles(dir)).filter((name) => name.endsWith(".html"))) {
    const name = relative(dir, file).split(sep).join("/");
    const html = await readFile(file, "utf8");
    if (!html.includes(`content="${cspMeta}"`)) problems.push(`${name}: the security policy is missing.`);
    if (/<script(?![^>]*\ssrc=)[^>]*>/i.test(html)) problems.push(`${name}: inline script, blocked by the policy.`);
    if (/<style[\s>]/i.test(html)) problems.push(`${name}: inline <style>, blocked by the policy.`);
  }
  return problems;
}

/**
 * public/ is copied whole, so the figures of drafts have to be taken out of the built site.
 * @param {string} articlesDir @param {string} outDir
 */
export async function removeDraftFigures(articlesDir, outDir) {
  for (const name of await readdir(articlesDir)) {
    const extension = extname(name);
    if (extension !== ".mdx" && extension !== ".md") continue;
    const frontmatter = (await readFile(join(articlesDir, name), "utf8")).split(/^---\s*$/m)[1] ?? "";
    if (/^status:\s*["']?published\b/m.test(frontmatter)) continue;
    await rm(join(outDir, "figures", name.slice(0, -extension.length)), { recursive: true, force: true });
  }
}

/** @param {string[]} problems */
function assertClean(problems) {
  if (problems.length > 0) {
    throw new Error(`Security check failed:\n${problems.map((problem) => `  - ${problem}`).join("\n")}`);
  }
}

/** Stops the build when a published file or page breaks the site's security rules. */
/** @returns {import("astro").AstroIntegration} */
export default function securityGuard() {
  /** @type {URL} */
  let publicDir;
  /** @type {URL} */
  let root;

  return {
    name: "security-guard",
    hooks: {
      "astro:config:done": ({ config }) => {
        publicDir = config.publicDir;
        root = config.root;
      },
      "astro:build:start": async () => {
        const problems = await checkPublicFiles(fileURLToPath(publicDir));
        const renderConfig = await readFile(new URL("render.yaml", root), "utf8");
        if (!renderConfig.includes(cspHeader)) {
          problems.push("render.yaml: Content-Security-Policy differs from security/csp.mjs.");
        }
        assertClean(problems);
      },
      "astro:build:done": async ({ dir, logger }) => {
        await removeDraftFigures(fileURLToPath(new URL("src/content/articles/", root)), fileURLToPath(dir));
        assertClean(await checkBuiltPages(fileURLToPath(dir)));
        logger.info("Figures, pages and security policy checked.");
      },
    },
  };
}
