/**
 * Rules for what an article or a figure may contain.
 *
 * MDX is code: an `import`, an `{expression}` or a component runs on the build machine.
 * Articles only need prose, maths, code blocks and figures, so everything else is refused.
 */

const FIGURE_IMPORT = 'import Figure from "../../components/Figure.astro";';

/** Allowed tags, with the attributes each one accepts. */
const ALLOWED_TAGS = {
  Figure: ["src", "caption", "alt", "number"],
  br: [],
  kbd: [],
  mark: [],
  sub: [],
  sup: [],
};

const SAFE_LINK_SCHEMES = new Set(["http", "https", "mailto"]);

/** @param {string} url */
function schemeOf(url) {
  // Browsers ignore control characters and spaces inside a scheme ("java\nscript:").
  const compact = url.replace(/[\u0000-\u0020\u007f-\u009f]/g, "");
  return /^([a-z][a-z0-9+.-]*):/i.exec(compact)?.[1].toLowerCase() ?? null;
}

/** @param {string} url */
export function isSafeLink(url) {
  const scheme = schemeOf(url);
  return scheme === null || SAFE_LINK_SCHEMES.has(scheme);
}

/** Figures must be local files: a remote image can track readers or change after review. */
/** @param {string} url */
export function isLocalFigure(url) {
  return /^\/figures\/[\w./-]+$/.test(url) && !url.includes("..");
}

/** @param {any} node @param {(node: any) => void} visitor */
function walk(node, visitor) {
  visitor(node);
  for (const child of node.children ?? []) walk(child, visitor);
}

/**
 * Remark plugin: refuses unsafe nodes and prefixes root-relative links with the site base.
 * @param {{ base?: string }} [options]
 */
export function remarkSafeContent({ base = "/" } = {}) {
  const prefix = base.replace(/\/+$/, "");

  return (/** @type {any} */ tree, /** @type {any} */ file) => {
    walk(tree, (node) => {
      switch (node.type) {
        case "mdxjsEsm":
          if (node.value.trim() !== FIGURE_IMPORT) {
            file.fail("Articles cannot import or export code. <Figure> works without an import.", node);
          }
          break;

        case "mdxFlowExpression":
        case "mdxTextExpression":
          if (!/^\s*(\/\*[^]*?\*\/\s*)?$/.test(node.value) || node.value.split("*/").length > 2) {
            file.fail("Articles cannot contain {expressions}. Write \\{ for a literal brace.", node);
          }
          break;

        case "mdxJsxFlowElement":
        case "mdxJsxTextElement":
          checkElement(node, file);
          break;

        case "html":
          if (!/^<!--[^]*?-->$/.test(node.value.trim())) {
            file.fail("Raw HTML is not allowed in articles.", node);
          }
          break;

        case "image":
          if (!isLocalFigure(node.url)) {
            file.fail(`Image "${node.url}" must be a local file under /figures/.`, node);
          }
          node.url = prefix + node.url;
          break;

        case "link":
        case "definition":
          if (!isSafeLink(node.url)) {
            file.fail(`Link "${node.url}" must use http, https or mailto.`, node);
          }
          if (/^\/(?![/\\])/.test(node.url)) node.url = prefix + node.url;
          break;
      }
    });
  };
}

/** @param {any} node @param {any} file */
function checkElement(node, file) {
  const allowed = Object.hasOwn(ALLOWED_TAGS, node.name ?? "")
    ? ALLOWED_TAGS[/** @type {keyof typeof ALLOWED_TAGS} */ (node.name)]
    : null;
  if (!allowed) {
    file.fail(`<${node.name ?? ""}> is not allowed in articles.`, node);
    return;
  }

  for (const attribute of node.attributes) {
    if (attribute.type !== "mdxJsxAttribute" || !allowed.includes(attribute.name)) {
      file.fail(`<${node.name}> does not accept "${attribute.name ?? "{...}"}".`, node);
    }
    const { value } = attribute;
    const isNumber = value?.type === "mdxJsxAttributeValueExpression" && /^\d+$/.test(value.value);
    if (typeof value !== "string" && !isNumber) {
      file.fail(`"${attribute.name}" must be plain text in quotes.`, node);
    }
    if (attribute.name === "src" && !isLocalFigure(value)) {
      file.fail(`Figure "${value}" must be a local file under /figures/.`, node);
    }
  }
}

const SVG_RULES = [
  [/<(?:[\w-]+:)?(?:script|foreignObject|iframe|embed|object|handler)\b/i, "an active element"],
  [/\son[a-z]+\s*=\s*["']/i, "an event handler"],
  [/javascript:/i, "a javascript: URL"],
  [/<!ENTITY/i, "an entity declaration"],
  [/\bhref\s*=\s*["'](?!#|data:image\/(?:png|jpeg);)/i, "an external reference"],
  [/@import|url\(\s*["']?(?!#|["'])/i, "an external style"],
  [/<\?xml[^>]*encoding\s*=\s*["'](?!utf-8|us-ascii|ascii)/i, "an unusual encoding"],
];

/**
 * An SVG opened directly in a tab runs its scripts on this site's origin.
 * @param {Uint8Array} bytes
 * @returns {string | null} what is wrong, or null when the file is safe
 */
export function findSvgProblem(bytes) {
  let text;
  try {
    text = new TextDecoder("utf-8", { fatal: true }).decode(bytes);
  } catch {
    return "text that is not UTF-8";
  }
  if (text.includes("\u0000")) return "NUL bytes";
  for (const [pattern, problem] of SVG_RULES) {
    if (/** @type {RegExp} */ (pattern).test(text)) return /** @type {string} */ (problem);
  }
  return null;
}
