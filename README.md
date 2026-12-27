# Editorial Quantitative Journal

A static technical portfolio and quantitative project journal built with Astro 4, TypeScript, MDX, and build-time KaTeX math rendering. All typography, stylesheets, syntax themes, and figures are served locally with zero external CDN dependencies.

## Architecture Overview

- **Static Site (`src/`)**: Astro content collections (`src/content/articles/*.mdx`) validated against a strict Zod schema in `src/content/config.ts`. Only articles with `status: "published"` appear on the index, article routes, and `/rss.xml`.
- **Strict Build-Time Math (`astro.config.mjs`)**: `remark-math` and `rehype-katex` run with `strict: "error"` and `throwOnError: true`. Invalid LaTeX fails `npm run build` immediately.
- **Ingestion Pipeline (`scripts/ingest.py`)**: Python 3 standard-library CLI (zero third-party runtime dependencies) that converts Jupyter notebooks (`.ipynb`) and LaTeX reports (`.tex`) from `raw_sources/` into schema-compliant MDX drafts or published articles, extracting plots into `public/figures/<slug>/`.

## Local Development

Requires Node.js 22+ and Python 3.10+.

```bash
# Install Node dependencies
npm install

# Start the local Astro dev server
npm run dev

# Run TypeScript/Astro checks and build the static bundle into dist/
npm run build

# Preview the production static build locally
npm run preview
```

## Ingesting Notebooks and LaTeX Reports

Source notebooks and reports live in `raw_sources/`. Run `scripts/ingest.py` to convert them into Astro MDX articles under `src/content/articles/<slug>.mdx` and copy or extract figures into `public/figures/<slug>/`.

By default, ingested articles are written with `status: "draft"` so they can be reviewed before publication. Pass `--publish` to mark an article `status: "published"` immediately.

### CLI Usage

```bash
python3 scripts/ingest.py <input_path> --slug <slug> \
  [--title "..."] \
  [--subtitle "..."] \
  [--tags "tag1,tag2"] \
  [--summary "..."] \
  [--date "YYYY-MM-DD"] \
  [--repo-url "https://..."] \
  [--pdf-url "https://..."] \
  [--publish] \
  [--project-root <dir>] \
  [--no-pandoc]
```

### Examples Using Provided Fixtures

```bash
# Ingest the sample Jupyter notebook (strips %matplotlib inline boilerplate and extracts embedded SVG output)
python3 scripts/ingest.py raw_sources/sample_notebook.ipynb \
  --slug variance-reduction-gbm \
  --tags "monte-carlo,variance-reduction,python" \
  --publish

# Ingest the sample LaTeX technical report (converts align* math, tabular tables, and copies convergence_plot.svg)
python3 scripts/ingest.py raw_sources/sample_report.tex \
  --slug gbm-strong-convergence \
  --tags "stochastic-calculus,numerical-methods,latex" \
  --publish
```

When `pandoc` is installed on `PATH`, `.tex` ingestion uses pandoc with strict KaTeX/MDX post-processing; pass `--no-pandoc` to force the pure-Python LaTeX parser.

## Running Ingestion Tests

The test suite in `tests/test_ingest.py` runs under both `pytest` and Python's built-in `unittest` runner without mutating workspace content directories:

```bash
python -m pytest tests/test_ingest.py
python -m unittest tests/test_ingest.py
```

## Customizing Site Metadata and Author Profile

Edit `src/config.ts` (`SITE_CONFIG`) to update:

- Journal title, description, and canonical `siteUrl`
- Author name, role, affiliation, location, 3-line index bio (`bioLines`), about-page paragraphs (`aboutParagraphs`), research focus list, and profile links (GitHub, LinkedIn, email)
- Top-level navigation links (`nav`)

Article frontmatter fields are enforced by `src/content/config.ts`:

- Required: `title`, `subtitle`, `date`, `tags`, `summary`, `status` (`"draft"` or `"published"`)
- Optional: `updatedDate`, `repoUrl`, `pdfUrl`

## Deployment

### Render Static Site

`render.yaml` defines a Render static site blueprint that builds with `npm ci && npm run build`, publishes `./dist`, and attaches security and caching headers. Connect the repository in the Render dashboard and select Blueprint deployment.

### GitHub Pages

`.github/workflows/deploy.yml` builds and publishes the site on pushes to `main` (or manual `workflow_dispatch`) using Node 22, `actions/upload-pages-artifact`, and `actions/deploy-pages`. The workflow automatically sets `SITE_URL` and `BASE_PATH` from GitHub Pages outputs, which `astro.config.mjs` reads at build time. Enable GitHub Pages with source **GitHub Actions** in repository settings.
