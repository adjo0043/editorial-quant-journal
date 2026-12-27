import { defineConfig } from "astro/config";
import { unified } from "@astrojs/markdown-remark";
import mdx from "@astrojs/mdx";
import remarkMath from "remark-math";
import rehypeKatex from "rehype-katex";
import { remarkSafeContent } from "./security/content.mjs";
import securityGuard from "./security/guard.mjs";

// GitHub Pages sets SITE_URL and BASE_PATH; Render sets RENDER_EXTERNAL_URL.
const site = process.env.SITE_URL || process.env.RENDER_EXTERNAL_URL || "https://adjo0043.github.io";
const base = process.env.BASE_PATH || "/";

export default defineConfig({
  site,
  base,
  devToolbar: { enabled: false },
  output: "static",
  // Same whitespace rules as HTML, so spaces between inline elements are kept.
  compressHTML: true,
  integrations: [mdx(), securityGuard()],
  build: {
    // The security policy blocks inline <style>, so CSS always ships as files.
    inlineStylesheets: "never",
  },
  vite: {
    // Same reason: no small script or font may be inlined into the page.
    build: { assetsInlineLimit: 0 },
  },
  markdown: {
    processor: unified({
      remarkPlugins: [remarkMath, [remarkSafeContent, { base }]],
      rehypePlugins: [[rehypeKatex, { strict: "error", throwOnError: true, trust: false, maxSize: 50 }]],
    }),
    shikiConfig: {
      themes: { light: "github-light", dark: "github-dark" },
      wrap: false,
    },
  },
});
