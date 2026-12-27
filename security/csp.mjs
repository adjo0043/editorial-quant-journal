/**
 * Content-Security-Policy, defined once.
 *
 * - `cspMeta` goes in a <meta> tag, so it applies on any host, GitHub Pages included.
 * - `cspHeader` adds `frame-ancestors`, which browsers only accept in an HTTP header.
 *   It must match the header in render.yaml; the build checks that it does.
 *
 * `style-src-attr 'unsafe-inline'` covers the style attributes that KaTeX and Shiki
 * write at build time. Inline <script> and <style> elements stay blocked.
 */
const directives = [
  "default-src 'none'",
  "script-src 'self'",
  "style-src 'self'",
  "style-src-attr 'unsafe-inline'",
  "img-src 'self'",
  "font-src 'self'",
  "base-uri 'none'",
  "form-action 'none'",
];

export const cspMeta = directives.join("; ");
export const cspHeader = [...directives, "frame-ancestors 'none'"].join("; ");
