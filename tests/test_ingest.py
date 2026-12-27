"""Automated test suite for scripts/ingest.py.

Compatible with both `python -m pytest tests/test_ingest.py` and
`python -m unittest tests/test_ingest.py`. Uses only temporary directories
and never modifies repository content or figure folders.
"""

from __future__ import annotations

import base64
import datetime
import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = PROJECT_ROOT / "scripts"
INGEST_SCRIPT = SCRIPTS_DIR / "ingest.py"

if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import ingest  # noqa: E402

# Minimal valid 1x1 transparent PNG (67 bytes)
TINY_PNG_BYTES = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNkYAAAAAYAAjCB0C8AAAAASUVORK5CYII="
)

SAMPLE_SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 200 100">'
    "<title>Strong Convergence Curve</title>"
    '<rect width="200" height="100" fill="#ffffff"/>'
    '<line x1="20" y1="80" x2="180" y2="20" stroke="#111111" stroke-width="2"/>'
    "</svg>"
)


def parse_frontmatter(mdx_text: str) -> tuple[dict[str, Any], str]:
    """Parse emitted YAML frontmatter into a Python dict and return `(frontmatter, body)`."""
    lines = mdx_text.splitlines()
    if not lines or lines[0].strip() != "---":
        raise AssertionError("MDX must start with '---' YAML frontmatter delimiter.")
    end_idx = None
    for idx in range(1, len(lines)):
        if lines[idx].strip() == "---":
            end_idx = idx
            break
    if end_idx is None:
        raise AssertionError("MDX frontmatter is missing closing '---' delimiter.")

    fm: dict[str, Any] = {}
    current_list_key: str | None = None
    for line in lines[1:end_idx]:
        if not line.strip():
            continue
        list_match = re.match(r"^\s+-\s+(.*)$", line)
        if list_match and current_list_key is not None:
            raw_item = list_match.group(1).strip()
            fm[current_list_key].append(
                json.loads(raw_item) if raw_item.startswith('"') else raw_item
            )
            continue
        current_list_key = None
        kv_match = re.match(r"^([A-Za-z][A-Za-z0-9_]*):\s*(.*)$", line)
        if not kv_match:
            raise AssertionError(f"Unparseable frontmatter line: {line!r}")
        key, raw_val = kv_match.group(1), kv_match.group(2).strip()
        if raw_val == "":
            fm[key] = []
            current_list_key = key
        elif raw_val.startswith('"'):
            fm[key] = json.loads(raw_val)
        else:
            fm[key] = raw_val

    body = "\n".join(lines[end_idx + 1 :])
    return fm, body


def assert_strict_frontmatter(testcase: unittest.TestCase, fm: dict[str, Any]) -> None:
    """Validate that frontmatter strictly satisfies the schema in src/content.config.ts."""
    for required_str in ("title", "summary"):
        testcase.assertIn(required_str, fm)
        testcase.assertIsInstance(fm[required_str], str)
        testcase.assertGreater(len(fm[required_str].strip()), 0)
    # Optional: only written when the source has one, and never empty.
    if "subtitle" in fm:
        testcase.assertGreater(len(fm["subtitle"].strip()), 0)
    # Summaries are shown as plain text.
    testcase.assertNotRegex(fm["summary"], r"[$\\]")

    testcase.assertIn("date", fm)
    testcase.assertRegex(str(fm["date"]), r"^\d{4}-\d{2}-\d{2}$")
    datetime.date.fromisoformat(str(fm["date"]))

    testcase.assertIn("tags", fm)
    testcase.assertIsInstance(fm["tags"], list)
    testcase.assertGreater(len(fm["tags"]), 0)
    for tag in fm["tags"]:
        testcase.assertIsInstance(tag, str)
        testcase.assertGreater(len(tag.strip()), 0)

    testcase.assertIn("status", fm)
    testcase.assertIn(fm["status"], ("draft", "published"))

    for optional_url in ("repoUrl", "pdfUrl"):
        if optional_url in fm:
            testcase.assertRegex(fm[optional_url], r"^https?://\S+")


def assert_strict_katex_blocks(testcase: unittest.TestCase, body: str) -> None:
    """Assert all display math blocks are KaTeX strict-mode compliant and blank-line padded."""
    # No forbidden LaTeX macros/environments inside math blocks
    blocks = list(re.finditer(r"(?m)^\$\$\n(.*?)\n\$\$", body, flags=re.DOTALL))
    testcase.assertGreater(len(blocks), 0, "Expected at least one display math block.")
    for m in blocks:
        inner = m.group(1)
        testcase.assertNotIn(r"\label{", inner)
        testcase.assertNotIn(r"\nonumber", inner)
        testcase.assertNotIn(r"\notag", inner)
        testcase.assertNotIn(r"\begin{align}", inner)
        testcase.assertNotIn(r"\begin{align*}", inner)
        testcase.assertNotIn(r"\begin{equation}", inner)
        testcase.assertNotIn(r"\begin{equation*}", inner)
        # No blank lines inside $$...$$
        for ln in inner.splitlines():
            testcase.assertTrue(ln.strip(), "Blank line found inside $$...$$ block.")
        # Strictly ASCII inside math
        for ch in inner:
            testcase.assertLessEqual(
                ord(ch), 127, f"Non-ASCII char {ch!r} inside math block: {inner!r}"
            )
        # Blank line before and after $$ block
        start = m.start()
        end = m.end()
        if start > 0:
            testcase.assertTrue(
                body[:start].endswith("\n\n"),
                f"Display math missing blank line before: {body[max(0, start - 20):start]!r}",
            )
        if end < len(body):
            testcase.assertTrue(
                body[end:].startswith("\n\n") or body[end:].strip() == "",
                f"Display math missing blank line after: {body[end:end + 20]!r}",
            )


class TestNotebookIngestion(unittest.TestCase):
    def _build_sample_notebook(self) -> dict[str, Any]:
        png_b64 = base64.b64encode(TINY_PNG_BYTES).decode("ascii")
        svg_b64 = base64.b64encode(SAMPLE_SVG.encode("utf-8")).decode("ascii")
        return {
            "nbformat": 4,
            "nbformat_minor": 5,
            "metadata": {
                "kernelspec": {
                    "display_name": "Python 3",
                    "language": "python",
                    "name": "python3",
                },
                "language_info": {"name": "python"},
            },
            "cells": [
                {
                    "cell_type": "markdown",
                    "metadata": {},
                    "source": [
                        "# Antithetic Variates for Geometric Brownian Motion\n",
                        "\n",
                        "We estimate $\\mathbb{E}[\\max(S_T - K, 0)]$ under risk-neutral dynamics with σ ≤ 0.5 via $S_T = S_0 \\exp((\\mu - \\tfrac{1}{2}\\sigma^2)T + σ W_T)$.\n",
                        "\n",
                        "\\begin{align*}\n",
                        "\\hat{Y}_{\\mathrm{AV}} &= \\frac{1}{2}(Y(Z) + Y(-Z)) \\label{eq:av} \\\\\n",
                        "\\operatorname{Var}(\\hat{Y}_{\\mathrm{AV}}) &= \\frac{1}{2}\\operatorname{Var}(Y)(1 + \\rho). \\nonumber\n",
                        "\\end{align*}\n",
                    ],
                },
                {
                    "cell_type": "code",
                    "execution_count": 1,
                    "metadata": {},
                    "outputs": [],
                    "source": [
                        "%matplotlib inline\n",
                        "%config InlineBackend.figure_format = 'svg'\n",
                        "# %%\n",
                        "!pip install numpy\n",
                    ],
                },
                {
                    "cell_type": "code",
                    "execution_count": 2,
                    "metadata": {"caption": "PNG payoff histogram"},
                    "outputs": [
                        {
                            "output_type": "display_data",
                            "data": {
                                "application/vnd.jupyter.widget-view+json": {
                                    "model_id": "abc123"
                                },
                                "text/plain": ["<Figure size 640x480 with 1 Axes>"],
                            },
                            "metadata": {},
                        },
                        {
                            "output_type": "display_data",
                            "data": {
                                "image/png": png_b64,
                                "text/plain": ["<Figure size 640x480 with 1 Axes>"],
                            },
                            "metadata": {},
                        },
                    ],
                    "source": [
                        "%%time\n",
                        "%matplotlib inline\n",
                        "import math\n",
                        "\n",
                        "def gbm_terminal(s0, r, sigma, t, z):\n",
                        "    return s0 * math.exp((r - 0.5 * sigma**2) * t + sigma * math.sqrt(t) * z)\n",
                    ],
                },
                {
                    "cell_type": "code",
                    "execution_count": 3,
                    "metadata": {},
                    "outputs": [
                        {
                            "output_type": "execute_result",
                            "execution_count": 3,
                            "data": {
                                "image/svg+xml": svg_b64,
                                "text/plain": ["<IPython.core.display.SVG object>"],
                            },
                            "metadata": {},
                        }
                    ],
                    "source": ["plot_convergence()\n"],
                },
                {
                    "cell_type": "code",
                    "execution_count": 4,
                    "metadata": {},
                    "outputs": [
                        {
                            "output_type": "display_data",
                            "data": {
                                "image/svg+xml": [
                                    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 50">',
                                    "<title>Raw SVG List Output</title>",
                                    '<circle cx="50" cy="25" r="20" fill="#222"/>',
                                    "</svg>",
                                ]
                            },
                            "metadata": {},
                        }
                    ],
                    "source": ["render_raw_svg()\n"],
                },
            ],
        }

    def test_ipynb_full_pipeline(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            nb_path = root / "sample.ipynb"
            nb_path.write_text(json.dumps(self._build_sample_notebook()), encoding="utf-8")

            result = ingest.ingest_file(
                input_path=nb_path,
                slug="antithetic-gbm",
                project_root=root,
                tags=["Monte Carlo", "Variance Reduction"],
                date="2026-03-10",
            )

            self.assertEqual(
                result.mdx_path,
                root / "src" / "content" / "articles" / "antithetic-gbm.mdx",
            )
            self.assertTrue(result.mdx_path.is_file())
            mdx = result.mdx_path.read_text(encoding="utf-8")

            fm, body = parse_frontmatter(mdx)
            assert_strict_frontmatter(self, fm)
            self.assertEqual(fm["title"], "Antithetic Variates for Geometric Brownian Motion")
            self.assertEqual(fm["date"], "2026-03-10")
            self.assertEqual(fm["tags"], ["Monte Carlo", "Variance Reduction"])
            self.assertEqual(fm["status"], "draft")

            # Figure import emitted exactly once right after frontmatter
            self.assertEqual(mdx.count(ingest.FIGURE_IMPORT_LINE), 1)
            self.assertTrue(body.lstrip().startswith(ingest.FIGURE_IMPORT_LINE))

            # Execution boilerplate stripped completely
            self.assertNotIn("%matplotlib", body)
            self.assertNotIn("%config", body)
            self.assertNotIn("%%time", body)
            self.assertNotIn("# %%", body)
            self.assertNotIn("!pip install", body)
            self.assertNotIn("execution_count", body)
            self.assertNotIn("<Figure size", body)
            self.assertNotIn("widget-view", body)
            self.assertNotIn("```python\n\n```", body)

            # Real Python code preserved in fenced python block
            self.assertIn("```python\nimport math", body)
            self.assertIn("def gbm_terminal", body)

            # Math strictly valid KaTeX (align* -> aligned, no \label/\nonumber, ASCII σ -> \sigma)
            assert_strict_katex_blocks(self, body)
            self.assertIn(r"\begin{aligned}", body)
            self.assertIn(r"\sigma W_T", body)

            # All 3 figures extracted (PNG + base64 SVG + raw SVG list)
            fig_dir = root / "public" / "figures" / "antithetic-gbm"
            png_file = fig_dir / "figure-01.png"
            svg_b64_file = fig_dir / "figure-02.svg"
            svg_raw_file = fig_dir / "figure-03.svg"

            self.assertTrue(png_file.is_file())
            self.assertTrue(png_file.read_bytes().startswith(b"\x89PNG\r\n\x1a\n"))

            self.assertTrue(svg_b64_file.is_file())
            self.assertIn("<svg", svg_b64_file.read_text(encoding="utf-8"))

            self.assertTrue(svg_raw_file.is_file())
            self.assertIn("<circle", svg_raw_file.read_text(encoding="utf-8"))

            self.assertIn(
                '<Figure src="/figures/antithetic-gbm/figure-01.png" caption="PNG payoff histogram" />',
                body,
            )
            self.assertIn(
                '<Figure src="/figures/antithetic-gbm/figure-02.svg" caption="Strong Convergence Curve" />',
                body,
            )
            self.assertIn(
                '<Figure src="/figures/antithetic-gbm/figure-03.svg" caption="Raw SVG List Output" />',
                body,
            )

    def test_ipynb_without_figures_and_custom_kernel_language(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            nb = {
                "nbformat": 4,
                "nbformat_minor": 5,
                "metadata": {"kernelspec": {"language": "julia", "name": "julia-1.10"}},
                "cells": [
                    {"cell_type": "markdown", "metadata": {}, "source": ["## Julia SDE Kernel\n\nSimple note with {braces} and <tag>."]},
                    {"cell_type": "code", "execution_count": 1, "metadata": {}, "outputs": [], "source": ["step(x, dt) = x + 0.1 * dt"]},
                ],
            }
            nb_path = root / "julia_note.ipynb"
            nb_path.write_text(json.dumps(nb), encoding="utf-8")

            result = ingest.ingest_file(
                input_path=nb_path,
                slug="julia-kernel",
                project_root=root,
                publish=True,
            )
            mdx = result.mdx_path.read_text(encoding="utf-8")
            fm, body = parse_frontmatter(mdx)
            assert_strict_frontmatter(self, fm)
            self.assertEqual(fm["status"], "published")
            self.assertNotIn(ingest.FIGURE_IMPORT_LINE, mdx)
            self.assertIn("```julia\nstep(x, dt) = x + 0.1 * dt\n```", body)
            self.assertIn(r"\{braces\}", body)
            self.assertIn("&lt;tag>", body)
            self.assertFalse((root / "public" / "figures" / "julia-kernel").exists())


class TestLatexIngestion(unittest.TestCase):
    def _create_sample_tex(self, source_dir: Path) -> Path:
        svg_path = source_dir / "convergence_plot.svg"
        svg_path.write_text(SAMPLE_SVG, encoding="utf-8")

        tex_content = r"""\documentclass{article}
\usepackage{amsmath,amssymb,booktabs,graphicx,listings}
\title{Strong Convergence of \textbf{Milstein} Schemes: A Quantitative Study}
\author{Quant Research Desk}
\date{2026-02-14}

\begin{document}
\maketitle

\begin{abstract}
We benchmark Euler--Maruyama and Milstein discretizations for geometric Brownian motion $\mathrm{d}X_t = \mu X_t \mathrm{d}t + \sigma X_t \mathrm{d}W_t$ across dyadic step refinements.
\end{abstract}

% Leading comment that must not appear in output MDX
\section{Discretization Schemes}
Consider a process with \textbf{strong order} and \textit{pathwise} error control.\footnote{All trials use $M = 10^5$ independent Brownian paths.}
We verify \emph{convergence} and inspect \texttt{milstein\_step} at 95\% confidence.

\subsection{Multi-Line Derivation}
The Milstein update follows from It\^o--Taylor expansion:
\begin{align*}
X_{n+1} &= X_n + \mu X_n \Delta t + \sigma X_n \Delta W_n \label{eq:euler} \\
        &\quad + \frac{1}{2}\sigma^2 X_n \left((\Delta W_n)^2 - \Delta t\right). \nonumber
\end{align*}

We also consider the single-equation error bound:
\begin{equation}
\mathbb{E}\left[\left|X_T - \hat{X}_T^{(\Delta t)}\right|\right] \le C (\Delta t)^{\gamma}. \label{eq:bound}
\end{equation}

\subsubsection{Implementation Notes}
\begin{itemize}
\item Use antithetic increments for variance reduction.
\item Track wall-clock runtime across refinements.
\end{itemize}

\begin{enumerate}
\item Draw standard normals $Z_n \sim \mathcal{N}(0, 1)$.
\item Advance trajectories over $N = T / \Delta t$ steps.
\end{enumerate}

\begin{lstlisting}[language=Python]
def milstein_step(x, mu, sigma, dt, dw):
    return x + mu * x * dt + sigma * x * dw + 0.5 * (sigma ** 2) * x * (dw ** 2 - dt)
\end{lstlisting}

\section{Numerical Results}
\begin{table}[h]
\centering
\caption{Strong convergence benchmark across schemes}
\begin{tabular}{lcccc}
\toprule
Scheme & $\Delta t$ & Strong RMSE & Empirical Order & Runtime (ms) \\
\midrule
Euler--Maruyama & $2^{-6}$ & 0.0824 & 0.51 & 6.2 \\
Euler--Maruyama & $2^{-8}$ & 0.0411 & 0.50 & 24.5 \\
Milstein & $2^{-6}$ & 0.0085 & 0.99 & 7.1 \\
Milstein & $2^{-8}$ & 0.0021 & 1.01 & 27.8 \\
\bottomrule
\end{tabular}
\end{table}

\begin{figure}[htbp]
\centering
\includegraphics[width=0.85\textwidth]{convergence_plot.svg}
\caption{Log-log strong convergence error for Euler--Maruyama and Milstein.}
\label{fig:conv}
\end{figure}

\end{document}
"""
        tex_path = source_dir / "sample_report.tex"
        tex_path.write_text(tex_content, encoding="utf-8")
        return tex_path

    def _assert_tex_output_valid(self, root: Path, result: ingest.IngestResult, slug: str) -> None:
        self.assertEqual(result.mdx_path, root / "src" / "content" / "articles" / f"{slug}.mdx")
        mdx = result.mdx_path.read_text(encoding="utf-8")
        fm, body = parse_frontmatter(mdx)
        assert_strict_frontmatter(self, fm)

        self.assertEqual(fm["title"], "Strong Convergence of Milstein Schemes: A Quantitative Study")
        self.assertEqual(fm["date"], "2026-02-14")
        self.assertIn("Euler-Maruyama", fm["summary"])
        self.assertEqual(fm["status"], "draft")

        # Figure import emitted once right after frontmatter
        self.assertEqual(mdx.count(ingest.FIGURE_IMPORT_LINE), 1)
        self.assertTrue(body.lstrip().startswith(ingest.FIGURE_IMPORT_LINE))

        # Section headings converted to ## / ### / ####
        self.assertIn("## Discretization Schemes", body)
        self.assertIn("### Multi-Line Derivation", body)
        self.assertIn("#### Implementation Notes", body)
        self.assertIn("## Numerical Results", body)

        # Comments stripped, escaped percent preserved
        self.assertNotIn("Leading comment that must not appear", body)
        self.assertIn("95%", body)

        # Formatting & code
        self.assertIn("**strong order**", body)
        self.assertIn("*pathwise*", body)
        self.assertIn("```python", body)
        self.assertIn("def milstein_step", body)

        # Strict KaTeX math blocks
        assert_strict_katex_blocks(self, body)
        self.assertIn(r"\begin{aligned}", body)
        self.assertIn(r"\end{aligned}", body)
        self.assertNotIn(r"\label{eq:euler}", body)
        self.assertNotIn(r"\label{eq:bound}", body)
        self.assertNotIn(r"\nonumber", body)

        # 5-column GFM pipe table
        pipe_lines = [ln.strip() for ln in body.splitlines() if ln.strip().startswith("|")]
        self.assertGreaterEqual(len(pipe_lines), 6, f"Expected 6+ pipe table lines, got: {pipe_lines}")
        for pl in pipe_lines[:6]:
            # 5 columns -> 6 pipe delimiters
            self.assertEqual(pl.count("|"), 6, f"Expected 5-column pipe row, got: {pl!r}")
        self.assertIn("Euler", pipe_lines[2])
        self.assertIn("Milstein", pipe_lines[4])

        # Local SVG copied and <Figure /> emitted
        copied_svg = root / "public" / "figures" / slug / "convergence_plot.svg"
        self.assertTrue(copied_svg.is_file())
        self.assertEqual(copied_svg.read_text(encoding="utf-8"), SAMPLE_SVG)
        self.assertIn(
            f'<Figure src="/figures/{slug}/convergence_plot.svg" '
            'caption="Log-log strong convergence error for Euler-Maruyama and Milstein." />',
            body,
        )

    def test_tex_pure_python_fallback(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src_dir = root / "tex_src"
            src_dir.mkdir()
            tex_path = self._create_sample_tex(src_dir)

            result = ingest.ingest_file(
                input_path=tex_path,
                slug="milstein-pure",
                project_root=root,
                no_pandoc=True,
            )
            self.assertFalse(result.used_pandoc)
            self._assert_tex_output_valid(root, result, "milstein-pure")

    def test_tex_default_pandoc_mode(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src_dir = root / "tex_src"
            src_dir.mkdir()
            tex_path = self._create_sample_tex(src_dir)

            result = ingest.ingest_file(
                input_path=tex_path,
                slug="milstein-pandoc",
                project_root=root,
                no_pandoc=False,
            )
            if shutil.which("pandoc"):
                self.assertTrue(result.used_pandoc)
            self._assert_tex_output_valid(root, result, "milstein-pandoc")

    def test_tex_hline_table_and_unicode_math_sanitization(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            tex_path = root / "hline.tex"
            tex_path.write_text(
                r"""\documentclass{article}
\title{Unicode and Hline Test}
\date{March 5, 2026}
\begin{document}
\section{Equations}
Inline \(x ≤ y\) and display:
\[
\sigma_t = \sqrt{v_t} \times Δt \notag
\]
\begin{tabular}{|l|c|r|}
\hline
Col A & Col B & Col C \\
\hline
Alpha & $1.0$ & 10 \\
Beta & $2.0$ & 20 \\
\hline
\end{tabular}
\begin{verbatim}
literal_code = {1, 2, 3}
\end{verbatim}
\end{document}
""",
                encoding="utf-8",
            )
            result = ingest.ingest_file(
                input_path=tex_path,
                slug="hline-test",
                project_root=root,
                no_pandoc=True,
            )
            mdx = result.mdx_path.read_text(encoding="utf-8")
            fm, body = parse_frontmatter(mdx)
            assert_strict_frontmatter(self, fm)
            self.assertEqual(fm["date"], "2026-03-05")
            assert_strict_katex_blocks(self, body)
            self.assertIn(r"$x \le y$", body)
            self.assertIn(r"\Delta t", body)
            self.assertIn("| Col A | Col B | Col C |", body)
            self.assertIn("literal_code = {1, 2, 3}", body)


class TestCLISubprocessAndEdgeCases(unittest.TestCase):
    def test_cli_draft_vs_publish_and_metadata_overrides(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            nb_path = root / "mini.ipynb"
            nb = {
                "nbformat": 4,
                "nbformat_minor": 5,
                "metadata": {"kernelspec": {"language": "python"}},
                "cells": [
                    {"cell_type": "markdown", "metadata": {}, "source": ["## Intro\n\nMinimal test note."]},
                    {"cell_type": "code", "execution_count": 1, "metadata": {}, "outputs": [], "source": ["x = 42\n"]},
                ],
            }
            nb_path.write_text(json.dumps(nb), encoding="utf-8")

            # 1. Default without --publish -> status: "draft"
            cmd_draft = [
                sys.executable,
                str(INGEST_SCRIPT),
                str(nb_path),
                "--slug",
                "cli-draft-note",
                "--theme",
                "numerical",
                "--title",
                'Quoted: "Title" with #hash',
                "--subtitle",
                "Editorial subtitle",
                "--tags",
                "SDE, Calibration, Monte Carlo",
                "--summary",
                "Concise summary for schema validation.",
                "--date",
                "2026-04-01",
                "--repo-url",
                "https://github.com/example/quant-repo",
                "--pdf-url",
                "https://example.com/papers/note.pdf",
                "--project-root",
                str(root),
            ]
            proc_draft = subprocess.run(
                cmd_draft, capture_output=True, text=True, encoding="utf-8", check=False
            )
            self.assertEqual(proc_draft.returncode, 0, msg=proc_draft.stderr)

            draft_mdx = (root / "src" / "content" / "articles" / "cli-draft-note.mdx").read_text(
                encoding="utf-8"
            )
            fm_draft, _ = parse_frontmatter(draft_mdx)
            assert_strict_frontmatter(self, fm_draft)
            self.assertEqual(fm_draft["status"], "draft")
            self.assertEqual(fm_draft["theme"], "numerical")
            self.assertEqual(fm_draft["title"], 'Quoted: "Title" with #hash')
            self.assertEqual(fm_draft["tags"], ["SDE", "Calibration", "Monte Carlo"])
            self.assertEqual(fm_draft["repoUrl"], "https://github.com/example/quant-repo")
            self.assertEqual(fm_draft["pdfUrl"], "https://example.com/papers/note.pdf")

            # 2. With --publish -> status: "published"
            cmd_pub = cmd_draft + ["--publish"]
            cmd_pub[cmd_pub.index("cli-draft-note")] = "cli-published-note"
            proc_pub = subprocess.run(
                cmd_pub, capture_output=True, text=True, encoding="utf-8", check=False
            )
            self.assertEqual(proc_pub.returncode, 0, msg=proc_pub.stderr)

            pub_mdx = (root / "src" / "content" / "articles" / "cli-published-note.mdx").read_text(
                encoding="utf-8"
            )
            fm_pub, _ = parse_frontmatter(pub_mdx)
            assert_strict_frontmatter(self, fm_pub)
            self.assertEqual(fm_pub["status"], "published")

    def test_cli_tex_no_pandoc_flag(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            tex_path = root / "quick.tex"
            tex_path.write_text(
                r"\documentclass{article}\title{Quick}\begin{document}\section{One}Hello $a+b$.\end{document}",
                encoding="utf-8",
            )
            proc = subprocess.run(
                [
                    sys.executable,
                    str(INGEST_SCRIPT),
                    str(tex_path),
                    "--theme",
                    "numerical",
                    "--slug",
                    "quick-tex",
                    "--no-pandoc",
                    "--publish",
                    "--project-root",
                    str(root),
                ],
                capture_output=True,
                text=True,
                encoding="utf-8",
                check=False,
            )
            self.assertEqual(proc.returncode, 0, msg=proc.stderr)
            self.assertIn("engine=pure-python", proc.stdout)
            mdx = (root / "src" / "content" / "articles" / "quick-tex.mdx").read_text(encoding="utf-8")
            fm, body = parse_frontmatter(mdx)
            assert_strict_frontmatter(self, fm)
            self.assertEqual(fm["status"], "published")
            self.assertIn("## One", body)
            self.assertIn("$a+b$", body)

    def test_error_handling_for_invalid_inputs(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            txt_path = root / "unsupported.txt"
            txt_path.write_text("hello", encoding="utf-8")

            with self.assertRaises(ValueError):
                ingest.ingest_file(txt_path, slug="bad-ext", project_root=root)

            nb_path = root / "ok.ipynb"
            nb_path.write_text(json.dumps({"nbformat": 4, "cells": []}), encoding="utf-8")
            with self.assertRaises(ValueError):
                ingest.ingest_file(nb_path, slug="../escape", project_root=root)
            with self.assertRaises(ValueError):
                ingest.ingest_file(nb_path, slug="bad-date", project_root=root, date="2026-13-40")
            with self.assertRaises(ValueError):
                ingest.ingest_file(nb_path, slug="bad-url", project_root=root, repo_url="not-a-url")

            bad_tex = root / "missing_img.tex"
            bad_tex.write_text(
                r"\documentclass{article}\begin{document}\begin{figure}\includegraphics{nope.svg}\caption{Missing}\end{figure}\end{document}",
                encoding="utf-8",
            )
            with self.assertRaises(FileNotFoundError):
                ingest.ingest_file(bad_tex, slug="missing-img", project_root=root, no_pandoc=True)

    def test_slug_from_filename(self) -> None:
        self.assertEqual(ingest.slug_from_filename(Path("Été & Modèles v2.ipynb")), "ete-modeles-v2")

    def test_unknown_theme_is_refused(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            nb_path = root / "ok.ipynb"
            nb_path.write_text(json.dumps({"nbformat": 4, "cells": []}), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "Unknown theme"):
                ingest.ingest_file(nb_path, slug="ok", project_root=root, theme="astrology")

    def test_existing_article_is_kept_unless_forced(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            nb_path = root / "ok.ipynb"
            nb_path.write_text(json.dumps({"nbformat": 4, "cells": []}), encoding="utf-8")
            first = ingest.ingest_file(nb_path, slug="ok", project_root=root)
            first.mdx_path.write_text("edited by hand", encoding="utf-8")

            with self.assertRaises(FileExistsError):
                ingest.ingest_file(nb_path, slug="ok", project_root=root)
            self.assertEqual(first.mdx_path.read_text(encoding="utf-8"), "edited by hand")

            ingest.ingest_file(nb_path, slug="ok", project_root=root, force=True)
            self.assertNotEqual(first.mdx_path.read_text(encoding="utf-8"), "edited by hand")

    def test_tex_cannot_publish_files_outside_its_folder(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "secret.txt").write_text("private", encoding="utf-8")
            (root / "private.png").write_bytes(TINY_PNG_BYTES)
            report_dir = root / "report"
            report_dir.mkdir()
            (report_dir / "notes.txt").write_text("private", encoding="utf-8")
            tex_path = report_dir / "report.tex"

            for target in (
                "../secret.txt",
                "../private.png",
                "notes.txt",
                (root / "private.png").as_posix(),
            ):
                with self.subTest(target=target):
                    tex_path.write_text(
                        r"\documentclass{article}\graphicspath{{../}}\begin{document}\includegraphics{"
                        + target
                        + r"}\end{document}",
                        encoding="utf-8",
                    )
                    with self.assertRaises(FileNotFoundError):
                        ingest.ingest_file(tex_path, slug="report", project_root=root, no_pandoc=True)
            self.assertEqual(list((root / "public").rglob("*.*")), [])

    def test_tex_input_does_not_read_other_files(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            secret = root / "secret.tex"
            secret.write_text("TOPSECRET", encoding="utf-8")
            tex_path = root / "report.tex"
            tex_path.write_text(
                r"\documentclass{article}\begin{document}\section{One}Hello. \input{"
                + secret.as_posix()
                + r"}\end{document}",
                encoding="utf-8",
            )
            result = ingest.ingest_file(tex_path, slug="report", project_root=root)
            self.assertNotIn("TOPSECRET", result.mdx_content)


if __name__ == "__main__":
    unittest.main()
