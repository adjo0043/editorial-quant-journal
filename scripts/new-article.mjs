#!/usr/bin/env node
/**
 * Creates a draft article.
 *
 *   npm run new
 *   npm run new -- --title "My title" --theme finance --tags "Python, Monte Carlo"
 */
import { mkdir, readFile, writeFile } from "node:fs/promises";
import { createInterface } from "node:readline/promises";
import { parseArgs } from "node:util";

const root = new URL("../", import.meta.url);

/** @param {string} title */
export function slugify(title) {
  return title
    .normalize("NFD")
    .replace(/\p{Diacritic}/gu, "")
    .toLowerCase()
    .replace(/['’]/g, "")
    .replace(/[^a-z0-9]+/g, "-")
    .slice(0, 80)
    .replace(/^-+|-+$/g, "");
}

/** @param {{ title: string, summary: string, theme: string, tags: string[], date: string }} article */
export function renderArticle({ title, summary, theme, tags, date }) {
  const figures = `/figures/${slugify(title)}`;
  // A JSON string is also a valid YAML string, so quotes and colons are safe.
  return `---
title: ${JSON.stringify(title)}
summary: ${JSON.stringify(summary)}
theme: ${JSON.stringify(theme)}
tags: ${JSON.stringify(tags)}
date: ${date}
status: "draft"
---

Write the introduction here.

## First section

Inline maths: $a^2 + b^2 = c^2$. Display maths:

$$
\\int_0^1 x^2\\,dx = \\frac{1}{3}
$$

{/* To add a figure, put the file in public${figures}/ and write:
    <Figure src="${figures}/plot.svg" caption="What the figure shows." /> */}
`;
}

/** @typedef {{ id: string, label: string }} Theme */

async function main() {
  /** @type {Theme[]} */
  const themes = JSON.parse(await readFile(new URL("src/themes.json", root), "utf8"));
  const { values } = parseArgs({
    options: {
      title: { type: "string" },
      summary: { type: "string" },
      theme: { type: "string" },
      tags: { type: "string" },
    },
  });

  const interactive = process.stdin.isTTY;
  const prompt = createInterface({ input: process.stdin, output: process.stdout });
  /** @param {string | undefined} value @param {string} question */
  const ask = async (value, question) =>
    (value ?? (interactive ? await prompt.question(question) : "")).trim();

  try {
    const title = await ask(values.title, "Title: ");
    const slug = slugify(title);
    if (!slug) throw new Error("The title needs at least one letter or digit.");

    if (values.theme === undefined && interactive) {
      themes.forEach((theme, index) => console.log(`  ${index + 1}. ${theme.label}`));
    }
    const answer = await ask(values.theme, "Theme (number): ");
    const theme = themes.find((item) => item.id === answer) ?? themes[Number(answer) - 1];
    if (!theme) {
      throw new Error(`Unknown theme. Choose one of: ${themes.map((item) => item.id).join(", ")}.`);
    }

    const tags = await ask(values.tags, "Tags, separated by commas (optional): ");
    const summary = await ask(values.summary, "Summary in one or two sentences (optional): ");

    const file = new URL(`src/content/articles/${slug}.mdx`, root);
    await mkdir(new URL("./", file), { recursive: true });
    await writeFile(
      file,
      renderArticle({
        title,
        summary: summary || "To be written.",
        theme: theme.id,
        tags: tags.split(",").map((tag) => tag.trim()).filter(Boolean),
        date: new Date().toISOString().slice(0, 10),
      }),
      { flag: "wx" }, // Never overwrite an existing article.
    );

    console.log(`\nCreated src/content/articles/${slug}.mdx as a draft.`);
    console.log(`Preview: npm run dev, then http://localhost:4321/articles/${slug}`);
    console.log('Publish: change status to "published" in that file.');
  } catch (error) {
    const { code, message } = /** @type {NodeJS.ErrnoException} */ (error);
    console.error(code === "EEXIST" ? "An article with this title already exists." : `Error: ${message}`);
    process.exitCode = 1;
  } finally {
    prompt.close();
  }
}

if (import.meta.main) await main();
