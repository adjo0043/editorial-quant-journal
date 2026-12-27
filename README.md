# Alex Djousse: quantitative work

Personal site for projects and articles in actuarial science, quantitative finance and numerical methods. It is a static site built with Astro, MDX and KaTeX. Nothing is loaded from another domain.

## Run it

Requires Node.js 22.23.4 or later. Python 3.10 or later is only needed to import notebooks and LaTeX reports.

```bash
npm install
npm run dev       # local site, drafts included
npm run build     # type check, security checks, static site in dist/
npm run preview   # serves dist/
npm test          # Python and Node tests
```

## Add an article

### From scratch

```bash
npm run new
```

The command asks for a title, a theme, tags and a summary, then creates `src/content/articles/<slug>.mdx`. Everything can also be given at once:

```bash
npm run new -- --title "My title" --theme finance --tags "Python, Monte Carlo"
```

### From a notebook or a LaTeX report

```bash
npm run import -- path/to/notebook.ipynb --theme numerical
npm run import -- path/to/report.tex --theme actuarial --slug my-report
```

Formulas, tables, code and figures are converted, and figures are copied to `public/figures/<slug>/`. Images used by a LaTeX report must sit in the report's folder. An existing article is only replaced with `--force`. Run with `--help` for all options.

### Publish it

New articles are drafts. They show in `npm run dev` with a "Draft" label. The public site contains neither the draft nor its figures in `public/figures/<slug>/`, but both are visible in the repository if it is public. After reading one through, set:

```yaml
status: "published"
```

### Fields

| Field | Required | Notes |
| --- | --- | --- |
| `title`, `summary`, `date` | yes | |
| `theme` | yes | an id from `src/themes.json` |
| `tags` | no | free list |
| `status` | no | `draft` (default) or `published` |
| `kind` | no | `article` (default) or `project` |
| `subtitle`, `updatedDate`, `coauthors` | no | |
| `repoUrl`, `pdfUrl` | no | full `http(s)` address |

A misspelled field or an unknown theme stops the build with a message that names it.

### Figures

```mdx
<Figure src="/figures/my-article/plot.svg" caption="What the figure shows." />
```

No import is needed. Figures are numbered automatically.

## Themes

Themes are listed in `src/themes.json`. Add a line there and the theme is available everywhere. The home page shows a theme once it has a published article. A filtered view has its own address, such as `/?theme=finance`.

## Profile

Name, introduction, About page and links are in `src/config.ts`.

## Security

- **Policy.** `security/csp.mjs` defines a Content-Security-Policy that only allows files from this site. Inline scripts are blocked. It ships in every page, and as a header on Render. The build fails if the two differ.
- **Articles.** MDX can run code during the build. `security/content.mjs` refuses imports, expressions, raw HTML, event handlers, unsafe links and remote images.
- **Figures.** The build refuses SVG files with active content, and any file in `public/` that is not an image, a PDF or a text file.
- **Dependencies.** CI runs `npm audit` before each deployment, and Dependabot proposes updates every week. `overrides` in `package.json` forces patched versions of three indirect dependencies.

GitHub Pages cannot send custom headers, so protection against framing by other sites only applies on Render.

## Deployment

- **GitHub Pages:** `.github/workflows/deploy.yml` tests, builds and deploys each push to `main`. Select **GitHub Actions** as the source in the repository settings.
- **Render:** `render.yaml` defines the static site and its headers.

The public address comes from the host. For another host, set `SITE_URL`, and `BASE_PATH` if the site is not at the root.
