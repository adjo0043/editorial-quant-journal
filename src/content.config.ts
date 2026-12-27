import { defineCollection } from "astro:content";
import { glob } from "astro/loaders";
import { z } from "astro/zod";
import themes from "./themes.json";

const webUrl = z.url({ protocol: /^https?$/, error: "Use a full http(s) address." });

const articles = defineCollection({
  loader: glob({ pattern: "[^_]*.{md,mdx}", base: "./src/content/articles" }),
  // Strict: a misspelled field name stops the build instead of being ignored.
  schema: z.strictObject({
    title: z.string().trim().min(1),
    subtitle: z.string().trim().min(1).optional(),
    summary: z.string().trim().min(1),
    /** One of the ids in src/themes.json. */
    theme: z.enum(themes.map((theme) => theme.id)),
    tags: z.array(z.string().trim().min(1)).default([]),
    /** "project" presents work hosted elsewhere, usually on GitHub. */
    kind: z.enum(["article", "project"]).default("article"),
    /** Publication date of an article, or start date of a project. */
    date: z.coerce.date(),
    updatedDate: z.coerce.date().optional(),
    coauthors: z.array(z.string().trim().min(1)).default([]),
    repoUrl: webUrl.optional(),
    pdfUrl: webUrl.optional(),
    /** Drafts only show in `npm run dev`. Nothing is published by default. */
    status: z.enum(["draft", "published"]).default("draft"),
  }),
});

export const collections = { articles };
