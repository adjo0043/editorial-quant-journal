import { defineConfig } from "astro/config";
import mdx from "@astrojs/mdx";
import remarkMath from "remark-math";
import rehypeKatex from "rehype-katex";

const siteUrl = process.env.SITE_URL || "https://quant-journal.example.com";
const basePath = process.env.BASE_PATH || "/";

export default defineConfig({
  site: siteUrl,
  base: basePath,
  output: "static",
  integrations: [mdx()],
  markdown: {
    gfm: true,
    remarkPlugins: [remarkMath],
    rehypePlugins: [
      [
        rehypeKatex,
        {
          strict: "error",
          throwOnError: true,
        },
      ],
    ],
    shikiConfig: {
      themes: {
        light: "github-light",
        dark: "github-dark",
      },
      wrap: false,
    },
  },
});
