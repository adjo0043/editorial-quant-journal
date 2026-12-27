import assert from "node:assert/strict";
import { mkdtemp, mkdir, readdir, rm, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { test } from "node:test";
import { compile } from "@mdx-js/mdx";
import remarkMath from "remark-math";
import { findSvgProblem, isSafeLink, remarkSafeContent } from "../security/content.mjs";
import { cspMeta } from "../security/csp.mjs";
import { checkBuiltPages, checkPublicFiles, removeDraftFigures } from "../security/guard.mjs";
import { renderArticle, slugify } from "../scripts/new-article.mjs";

const toJsx = async (source, base = "/") =>
  String(await compile(source, { jsx: true, remarkPlugins: [remarkMath, [remarkSafeContent, { base }]] }));

const accepted = {
  "prose, code and links": "Text with `{code}` and [a link](https://example.com).\n\n```js\nimport x from 'x';\n```",
  "maths with braces": "Inline $\\frac{a}{b}$ and\n\n$$\n\\{x\\}\n$$",
  "a figure": '<Figure src="/figures/a/plot.svg" caption="A plot" number={2} />',
  "the figure import": 'import Figure from "../../components/Figure.astro";\n\n<Figure src="/figures/a.png" caption="A" />',
  "a comment": "{/* a note */}",
  "simple inline tags": "H<sub>2</sub>O and <kbd>Ctrl</kbd>",
};
for (const [name, source] of Object.entries(accepted)) {
  test(`accepts ${name}`, () => assert.doesNotReject(toJsx(source)));
}

const refused = {
  "an import": 'import fs from "node:fs";',
  "a second import hidden after the allowed one":
    'import Figure from "../../components/Figure.astro";\nimport fs from "node:fs";',
  "an export": "export const x = 1;",
  "an expression": "{process.env.HOME}",
  "an expression hidden behind a comment": "{/* a */ process.env.HOME /* b */}",
  "a script": "<script>alert(1)</script>",
  "an iframe": '<iframe src="https://example.com" />',
  "an event handler": '<kbd onclick="alert(1)">x</kbd>',
  "a spread attribute": "<Figure {...globalThis} />",
  "a computed attribute": "<Figure src={process.env.HOME} caption='x' />",
  "a javascript link": "[x](javascript:alert%281%29)",
  "a javascript link with a hidden newline": "[x](<java&#10;script:alert(1)>)",
  "a data link": "[x](data:text/html,x)",
  "a remote image": "![x](https://example.com/pixel.png)",
  "a remote figure": '<Figure src="//example.com/pixel.png" caption="x" />',
  "a figure outside its folder": '<Figure src="/figures/../secret.png" caption="x" />',
};
for (const [name, source] of Object.entries(refused)) {
  // The message proves that the rule refused it, not a syntax error.
  test(`refuses ${name}`, () =>
    assert.rejects(toJsx(source), /Articles cannot|is not allowed|must (use|be)|does not accept/));
}

test("adds the site base to local links only", async () => {
  const jsx = await toJsx("[a](/about) [b](//example.com) [c](#top) ![d](/figures/d.png)", "/journal/");
  assert.match(jsx, /href="\/journal\/about"/);
  assert.match(jsx, /href="\/\/example\.com"/);
  assert.match(jsx, /href="#top"/);
  assert.match(jsx, /src="\/journal\/figures\/d\.png"/);
});

test("checks link schemes", () => {
  for (const url of ["https://a.b", "mailto:a@b.c", "/a", "#a", "a/b"]) assert.ok(isSafeLink(url), url);
  for (const url of ["javascript:x", "JaVaScRiPt:x", " java\tscript:x", "vbscript:x", "file:///x"]) {
    assert.ok(!isSafeLink(url), url);
  }
});

const svg = (body) => new TextEncoder().encode(`<svg xmlns="http://www.w3.org/2000/svg">${body}</svg>`);

test("accepts a normal plot", () => {
  const plot =
    '<!-- matplotlib --><style>*{stroke-linejoin:round}</style><defs><clipPath id="a"/></defs>' +
    '<use xlink:href="#a"/><g clip-path="url(#a)"><path d="M0 0"/></g><image href="data:image/png;base64,AA=="/>' +
    "<text>response on = 1</text>";
  assert.equal(findSvgProblem(svg(plot)), null);
});

test("refuses active SVG content", () => {
  const cases = [
    "<script>alert(1)</script>",
    "<svg:script>alert(1)</svg:script>",
    '<rect onload="alert(1)"/>',
    '<a href="javascript:alert(1)"/>',
    '<a xlink:href="&#106;avascript:alert(1)"/>',
    '<image href="https://example.com/x.png"/>',
    '<image href="data:image/svg+xml;base64,AA=="/>',
    "<foreignObject/>",
    "<style>@import url(https://example.com)</style>",
    '<rect fill="url(https://example.com/#a)"/>',
  ];
  for (const body of cases) assert.notEqual(findSvgProblem(svg(body)), null, body);
  assert.notEqual(findSvgProblem(new Uint8Array([0xff, 0xfe, 0x3c, 0x00])), null, "UTF-16");
});

test("checks published files and built pages", async () => {
  const dir = await mkdtemp(join(tmpdir(), "guard-"));
  try {
    await mkdir(join(dir, "figures"));
    await writeFile(join(dir, "theme-init.js"), "");
    await writeFile(join(dir, "figures", "ok.png"), "");
    assert.deepEqual(await checkPublicFiles(dir), []);

    await writeFile(join(dir, "figures", "page.html"), "");
    await writeFile(join(dir, "figures", "theme-init.js"), "");
    await writeFile(join(dir, "figures", "bad.svg"), svg("<script/>"));
    assert.equal((await checkPublicFiles(dir)).length, 3);

    const policy = `<meta http-equiv="Content-Security-Policy" content="${cspMeta}">`;
    await writeFile(join(dir, "figures", "page.html"), `${policy}<script src="/a.js"></script>`);
    assert.deepEqual(await checkBuiltPages(dir), []);
    await writeFile(join(dir, "figures", "page.html"), "<script>alert(1)</script><style>a{}</style>");
    assert.equal((await checkBuiltPages(dir)).length, 3);
  } finally {
    await rm(dir, { recursive: true });
  }
});

test("figures of drafts are not published", async () => {
  const dir = await mkdtemp(join(tmpdir(), "journal-"));
  try {
    const statuses = { live: 'status: "published"', bare: "status: published # ok", draft: 'status: "draft"', unset: "" };
    for (const [slug, status] of Object.entries(statuses)) {
      await writeFile(join(dir, `${slug}.mdx`), `---\ntitle: "A"\n${status}\n---\n\nstatus: "published"\n`);
      await mkdir(join(dir, "out", "figures", slug), { recursive: true });
    }
    await mkdir(join(dir, "out", "figures", "shared"));
    await removeDraftFigures(dir, join(dir, "out"));
    assert.deepEqual((await readdir(join(dir, "out", "figures"))).sort(), ["bare", "live", "shared"]);
  } finally {
    await rm(dir, { recursive: true });
  }
});

test("new articles start as safe drafts", async () => {
  assert.equal(slugify("L'été : modèles & risques !"), "lete-modeles-risques");
  const article = renderArticle({
    title: 'A "quoted": title',
    summary: "Summary",
    theme: "finance",
    tags: ["Python"],
    date: "2026-01-01",
  });
  assert.match(article, /^title: "A \\"quoted\\": title"$/m);
  assert.match(article, /^status: "draft"$/m);
  await toJsx(article.replace(/^---[^]*?---\n/, ""));
});
