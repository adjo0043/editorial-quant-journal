#!/usr/bin/env python3
"""Ingest Jupyter notebooks (.ipynb) and LaTeX reports (.tex) into Astro MDX articles.

Produces schema-compliant YAML frontmatter, strictly valid KaTeX math blocks
(compatible with rehype-katex `strict: "error"`, `throwOnError: true`), GFM tables,
and `<Figure />` components with local figure assets under `public/figures/<slug>/`.

Zero third-party runtime dependencies: Python 3 standard library only.
"""

from __future__ import annotations

import argparse
import base64
import dataclasses
import datetime
import json
import re
import shutil
import subprocess
import sys
import unicodedata
import urllib.parse
from pathlib import Path
from typing import Any, Optional

FIGURE_IMPORT_LINE = 'import Figure from "../../components/Figure.astro";'

# Common Unicode symbols mapped to ASCII LaTeX macros for KaTeX strict mode.
UNICODE_MATH_MAP: dict[str, str] = {
    "\u00a0": " ",
    "\u2013": "-",
    "\u2014": "-",
    "\u2212": "-",
    "\u2018": "'",
    "\u2019": "'",
    "\u201c": '"',
    "\u201d": '"',
    "\u00b1": r"\pm",
    "\u2213": r"\mp",
    "\u00d7": r"\times",
    "\u00f7": r"\div",
    "\u00b7": r"\cdot",
    "\u22c5": r"\cdot",
    "\u2264": r"\le",
    "\u2265": r"\ge",
    "\u2260": r"\neq",
    "\u2248": r"\approx",
    "\u2261": r"\equiv",
    "\u221d": r"\propto",
    "\u221e": r"\infty",
    "\u2202": r"\partial",
    "\u2207": r"\nabla",
    "\u2211": r"\sum",
    "\u220f": r"\prod",
    "\u222b": r"\int",
    "\u221a": r"\sqrt",
    "\u2192": r"\to",
    "\u2190": r"\leftarrow",
    "\u2194": r"\leftrightarrow",
    "\u21d2": r"\Rightarrow",
    "\u21d0": r"\Leftarrow",
    "\u21d4": r"\Leftrightarrow",
    "\u21a6": r"\mapsto",
    "\u2208": r"\in",
    "\u2209": r"\notin",
    "\u2282": r"\subset",
    "\u2286": r"\subseteq",
    "\u2283": r"\supset",
    "\u2287": r"\supseteq",
    "\u222a": r"\cup",
    "\u2229": r"\cap",
    "\u2205": r"\emptyset",
    "\u2200": r"\forall",
    "\u2203": r"\exists",
    "\u00ac": r"\neg",
    "\u2227": r"\wedge",
    "\u2228": r"\vee",
    "\u2026": r"\ldots",
    "\u22ef": r"\cdots",
    "\u22ee": r"\vdots",
    "\u22f1": r"\ddots",
    "\u2032": "'",
    "\u2033": "''",
    "\u00b0": r"^{\circ}",
    "\u2113": r"\ell",
    "\u211d": r"\mathbb{R}",
    "\u2102": r"\mathbb{C}",
    "\u2115": r"\mathbb{N}",
    "\u2124": r"\mathbb{Z}",
    "\u211a": r"\mathbb{Q}",
    "\U0001d53c": r"\mathbb{E}",
    "\u2119": r"\mathbb{P}",
    # Greek lowercase
    "\u03b1": r"\alpha",
    "\u03b2": r"\beta",
    "\u03b3": r"\gamma",
    "\u03b4": r"\delta",
    "\u03b5": r"\varepsilon",
    "\u03f5": r"\epsilon",
    "\u03b6": r"\zeta",
    "\u03b7": r"\eta",
    "\u03b8": r"\theta",
    "\u03d1": r"\vartheta",
    "\u03b9": r"\iota",
    "\u03ba": r"\kappa",
    "\u03bb": r"\lambda",
    "\u03bc": r"\mu",
    "\u03bd": r"\nu",
    "\u03be": r"\xi",
    "\u03c0": r"\pi",
    "\u03c1": r"\rho",
    "\u03c3": r"\sigma",
    "\u03c2": r"\varsigma",
    "\u03c4": r"\tau",
    "\u03c5": r"\upsilon",
    "\u03c6": r"\varphi",
    "\u03d5": r"\phi",
    "\u03c7": r"\chi",
    "\u03c8": r"\psi",
    "\u03c9": r"\omega",
    # Greek uppercase
    "\u0393": r"\Gamma",
    "\u0394": r"\Delta",
    "\u0398": r"\Theta",
    "\u039b": r"\Lambda",
    "\u039e": r"\Xi",
    "\u03a0": r"\Pi",
    "\u03a3": r"\Sigma",
    "\u03a5": r"\Upsilon",
    "\u03a6": r"\Phi",
    "\u03a8": r"\Psi",
    "\u03a9": r"\Omega",
}

LANGUAGE_ALIASES: dict[str, str] = {
    "python3": "python",
    "py": "python",
    "ipython": "python",
    "c++": "cpp",
    "cxx": "cpp",
    "js": "javascript",
    "ts": "typescript",
    "sh": "bash",
    "shell": "bash",
    "r": "r",
    "julia": "julia",
    "matlab": "matlab",
    "rust": "rust",
    "sql": "sql",
    "tex": "latex",
}

MONTH_NAME_MAP: dict[str, int] = {
    "january": 1,
    "jan": 1,
    "february": 2,
    "feb": 2,
    "march": 3,
    "mar": 3,
    "april": 4,
    "apr": 4,
    "may": 5,
    "june": 6,
    "jun": 6,
    "july": 7,
    "jul": 7,
    "august": 8,
    "aug": 8,
    "september": 9,
    "sep": 9,
    "sept": 9,
    "october": 10,
    "oct": 10,
    "november": 11,
    "nov": 11,
    "december": 12,
    "dec": 12,
}


@dataclasses.dataclass
class IngestMetadata:
    title: str
    subtitle: str
    date: str
    tags: list[str]
    summary: str
    repo_url: Optional[str] = None
    pdf_url: Optional[str] = None
    status: str = "draft"
    theme: Optional[str] = None


@dataclasses.dataclass
class FigureAsset:
    filename: str
    src: str
    caption: str
    dest_path: Path


@dataclasses.dataclass
class IngestResult:
    mdx_path: Path
    mdx_content: str
    figures: list[FigureAsset]
    metadata: IngestMetadata
    used_pandoc: bool


# ---------------------------------------------------------------------------
# Validation, YAML frontmatter, and JSX helpers
# ---------------------------------------------------------------------------


def validate_slug(slug: str) -> str:
    cleaned = slug.strip()
    if not cleaned or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]*", cleaned):
        raise ValueError(
            f"Invalid slug {slug!r}. Use letters, digits, hyphens, and underscores only."
        )
    return cleaned


def slug_from_filename(path: Path) -> str:
    ascii_stem = unicodedata.normalize("NFKD", path.stem).encode("ascii", "ignore").decode("ascii")
    return re.sub(r"[^a-z0-9]+", "-", ascii_stem.lower()).strip("-")


def load_theme_ids() -> list[str]:
    themes_path = default_project_root() / "src" / "themes.json"
    return [theme["id"] for theme in json.loads(themes_path.read_text(encoding="utf-8"))]


def validate_iso_date(date_str: str) -> str:
    cleaned = date_str.strip()
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", cleaned):
        raise ValueError(f"Invalid date {date_str!r}. Expected YYYY-MM-DD.")
    datetime.date.fromisoformat(cleaned)
    return cleaned


def validate_url(url: str, label: str) -> str:
    cleaned = url.strip()
    parsed = urllib.parse.urlparse(cleaned)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise ValueError(f"Invalid {label} URL {url!r}. Must be an http(s) URL.")
    return cleaned


def parse_tags(raw_tags: Optional[str]) -> list[str]:
    if not raw_tags:
        return []
    return [part.strip() for part in raw_tags.split(",") if part.strip()]


def slug_to_title(slug: str) -> str:
    words = [w for w in re.split(r"[-_]+", slug) if w]
    return " ".join(w.capitalize() for w in words) or "Quantitative Research Note"


def collapse_whitespace(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def truncate_summary(text: str, max_len: int = 240) -> str:
    cleaned = collapse_whitespace(text)
    if len(cleaned) <= max_len:
        return cleaned
    cut = cleaned[: max_len - 1].rsplit(" ", 1)[0].rstrip(",;:")
    return f"{cut}..."


def yaml_quote(value: str) -> str:
    cleaned = collapse_whitespace(value)
    return json.dumps(cleaned, ensure_ascii=False)


def render_frontmatter(meta: IngestMetadata) -> str:
    if meta.status not in ("draft", "published"):
        raise ValueError(f"Invalid status {meta.status!r}.")
    if not meta.title.strip():
        raise ValueError("Frontmatter title must be non-empty.")
    if not meta.summary.strip():
        raise ValueError("Frontmatter summary must be non-empty.")
    if not meta.tags or any(not t.strip() for t in meta.tags):
        raise ValueError("Frontmatter tags must be a non-empty list of strings.")
    validate_iso_date(meta.date)

    lines = [
        "---",
        f"title: {yaml_quote(meta.title)}",
        *([f"subtitle: {yaml_quote(meta.subtitle)}"] if meta.subtitle.strip() else []),
        f"date: {meta.date}",
    ]
    if meta.theme:
        lines.append(f"theme: {yaml_quote(meta.theme)}")
    lines.append("tags:")
    for tag in meta.tags:
        lines.append(f"  - {yaml_quote(tag)}")
    lines.append(f"summary: {yaml_quote(meta.summary)}")
    if meta.repo_url:
        lines.append(f"repoUrl: {yaml_quote(meta.repo_url)}")
    if meta.pdf_url:
        lines.append(f"pdfUrl: {yaml_quote(meta.pdf_url)}")
    lines.append(f"status: {yaml_quote(meta.status)}")
    lines.append("---")
    return "\n".join(lines)


def escape_jsx_attr(value: str) -> str:
    cleaned = collapse_whitespace(value)
    return cleaned.replace("&", "&amp;").replace('"', "&quot;").replace("<", "&lt;").replace(">", "&gt;")


def render_figure_tag(src: str, caption: str) -> str:
    safe_src = escape_jsx_attr(src)
    safe_caption = escape_jsx_attr(caption)
    return f'<Figure src="{safe_src}" caption="{safe_caption}" />'


def assemble_mdx(meta: IngestMetadata, body: str, has_figures: bool) -> str:
    frontmatter = render_frontmatter(meta)
    normalized_body = normalize_vertical_whitespace(body)
    parts = [frontmatter]
    if has_figures:
        parts.append(FIGURE_IMPORT_LINE)
    if normalized_body:
        parts.append(normalized_body)
    return "\n\n".join(parts) + "\n"


def normalize_vertical_whitespace(text: str) -> str:
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    lines = [line.rstrip() for line in text.split("\n")]
    result = "\n".join(lines)
    result = re.sub(r"\n{3,}", "\n\n", result)
    return result.strip()


def normalize_language_name(lang: Optional[str]) -> str:
    if not lang:
        return "python"
    cleaned = lang.strip().lower()
    return LANGUAGE_ALIASES.get(cleaned, re.sub(r"[^a-z0-9_+-]", "", cleaned) or "python")


# ---------------------------------------------------------------------------
# Balanced-brace helpers for LaTeX parsing
# ---------------------------------------------------------------------------


def parse_braced_arg(text: str, pos: int) -> Optional[tuple[str, int]]:
    """Parse a balanced `{...}` group starting at `pos` (skipping leading spaces)."""
    n = len(text)
    i = pos
    while i < n and text[i] in " \t":
        i += 1
    if i >= n or text[i] != "{":
        return None
    depth = 0
    start = i + 1
    i += 1
    depth = 1
    while i < n and depth > 0:
        ch = text[i]
        if ch == "\\" and i + 1 < n:
            i += 2
            continue
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return text[start:i], i + 1
        i += 1
    return None


def parse_optional_bracket_arg(text: str, pos: int) -> Optional[tuple[str, int]]:
    """Parse a balanced `[...]` group starting at `pos` (skipping leading spaces)."""
    n = len(text)
    i = pos
    while i < n and text[i] in " \t":
        i += 1
    if i >= n or text[i] != "[":
        return None
    start = i + 1
    i += 1
    depth = 1
    while i < n and depth > 0:
        ch = text[i]
        if ch == "\\" and i + 1 < n:
            i += 2
            continue
        if ch == "[":
            depth += 1
        elif ch == "]":
            depth -= 1
            if depth == 0:
                return text[start:i], i + 1
        i += 1
    return None


def strip_command_with_braced_arg(text: str, command: str) -> str:
    """Remove all occurrences of `\\command{...}` respecting nested braces."""
    pattern = re.compile(rf"\\{re.escape(command)}(?![A-Za-z])")
    out: list[str] = []
    pos = 0
    while True:
        match = pattern.search(text, pos)
        if not match:
            out.append(text[pos:])
            break
        out.append(text[pos : match.start()])
        parsed = parse_braced_arg(text, match.end())
        if parsed is None:
            pos = match.end()
        else:
            _, end_pos = parsed
            pos = end_pos
    return "".join(out)


def replace_command_with_arg(
    text: str,
    command: str,
    formatter: Any,
    allow_star: bool = False,
    allow_optional: bool = False,
) -> str:
    """Replace `\\command[*][opt]{arg}` using a balanced-brace parser."""
    star_part = r"\*?" if allow_star else ""
    pattern = re.compile(rf"\\{re.escape(command)}{star_part}(?![A-Za-z])")
    out: list[str] = []
    pos = 0
    while True:
        match = pattern.search(text, pos)
        if not match:
            out.append(text[pos:])
            break
        cursor = match.end()
        opt_val: Optional[str] = None
        if allow_optional:
            opt = parse_optional_bracket_arg(text, cursor)
            if opt is not None:
                opt_val, cursor = opt
        parsed = parse_braced_arg(text, cursor)
        if parsed is None:
            out.append(text[pos : match.end()])
            pos = match.end()
            continue
        arg_val, end_pos = parsed
        out.append(text[pos : match.start()])
        out.append(formatter(arg_val, opt_val))
        pos = end_pos
    return "".join(out)


def extract_first_command_arg(
    text: str, command: str, allow_optional: bool = True
) -> Optional[str]:
    pattern = re.compile(rf"\\{re.escape(command)}(?![A-Za-z])")
    match = pattern.search(text)
    if not match:
        return None
    cursor = match.end()
    if allow_optional:
        opt = parse_optional_bracket_arg(text, cursor)
        if opt is not None:
            _, cursor = opt
    parsed = parse_braced_arg(text, cursor)
    if parsed is None:
        return None
    return parsed[0]


# ---------------------------------------------------------------------------
# Strict KaTeX & MDX sanitization
# ---------------------------------------------------------------------------


def replace_unicode_in_math(expr: str) -> str:
    out: list[str] = []
    n = len(expr)
    for idx, ch in enumerate(expr):
        replacement = UNICODE_MATH_MAP.get(ch)
        if replacement is None:
            if ord(ch) > 127:
                # Fallback: strip unknown non-ASCII control/symbol in math to prevent KaTeX strict errors
                out.append(" ")
            else:
                out.append(ch)
        else:
            out.append(replacement)
            if (
                replacement.startswith("\\")
                and replacement[-1].isalpha()
                and idx + 1 < n
                and expr[idx + 1].isalpha()
            ):
                out.append(" ")
    return "".join(out)


def _has_top_level_newline(expr: str) -> bool:
    """Return True if `\\\\` appears outside any `\\begin{...}...\\end{...}` environment."""
    depth = 0
    i = 0
    n = len(expr)
    while i < n:
        if expr.startswith(r"\begin{", i):
            depth += 1
            i += 7
            continue
        if expr.startswith(r"\end{", i):
            depth = max(0, depth - 1)
            i += 5
            continue
        if expr.startswith(r"\\", i):
            if depth == 0:
                return True
            i += 2
            continue
        i += 1
    return False


def sanitize_katex_math(expr: str, display: bool) -> str:
    """Normalize a LaTeX math expression so KaTeX strict:error accepts it cleanly."""
    cleaned = expr.replace("\r\n", "\n").replace("\r", "\n")

    # Strip unescaped LaTeX comments inside math
    cleaned = re.sub(r"(?<!\\)%[^\n]*", "", cleaned)

    # Strip commands unsupported by KaTeX strict mode
    cleaned = strip_command_with_braced_arg(cleaned, "label")
    cleaned = re.sub(r"\\(?:nonumber|notag|qedhere)(?![A-Za-z])", "", cleaned)

    if display:
        # Unwrap equation / equation* environments
        cleaned = re.sub(
            r"^\s*\\begin\{equation\*?\}\s*", "", cleaned, flags=re.DOTALL
        )
        cleaned = re.sub(
            r"\s*\\end\{equation\*?\}\s*$", "", cleaned, flags=re.DOTALL
        )

        # Convert align/align*, eqnarray/eqnarray*, multline/multline* -> aligned
        cleaned = re.sub(
            r"\\begin\{(?:align|eqnarray|multline)\*?\}",
            r"\\begin{aligned}",
            cleaned,
        )
        cleaned = re.sub(
            r"\\end\{(?:align|eqnarray|multline)\*?\}",
            r"\\end{aligned}",
            cleaned,
        )

        # Convert gather/gather* -> gathered
        cleaned = re.sub(r"\\begin\{gather\*?\}", r"\\begin{gathered}", cleaned)
        cleaned = re.sub(r"\\end\{gather\*?\}", r"\\end{gathered}", cleaned)

        # Strip empty lines inside display math (blank lines break remark-math)
        non_empty_lines = [line.rstrip() for line in cleaned.split("\n") if line.strip()]
        cleaned = "\n".join(non_empty_lines)

        # Avoid KaTeX strict `newLineInDisplayMode` error when bare `\\` appears outside an env
        if _has_top_level_newline(cleaned):
            env = "aligned" if "&" in cleaned else "gathered"
            cleaned = f"\\begin{{{env}}}\n{cleaned}\n\\end{{{env}}}"
    else:
        cleaned = collapse_whitespace(cleaned)

    cleaned = replace_unicode_in_math(cleaned)
    return cleaned.strip()


def format_display_math(expr: str) -> str:
    sanitized = sanitize_katex_math(expr, display=True)
    if not sanitized:
        return ""
    return f"\n\n$$\n{sanitized}\n$$\n\n"


def format_inline_math(expr: str) -> str:
    sanitized = sanitize_katex_math(expr, display=False)
    if not sanitized:
        return ""
    return f"${sanitized}$"


def normalize_markdown_math(text: str) -> str:
    """Normalize all inline and display math in Markdown while skipping code blocks and code spans."""
    text = text.replace("\r\n", "\n").replace("\r", "\n")

    # First, split into fenced code blocks and non-code chunks
    fence_re = re.compile(
        r"(^```[^\n]*\n.*?^```[ \t]*$|^~~~[^\n]*\n.*?^~~~[ \t]*$)",
        re.MULTILINE | re.DOTALL,
    )
    parts = fence_re.split(text)
    processed: list[str] = []

    for idx, chunk in enumerate(parts):
        if idx % 2 == 1:
            # Inside fenced code block: preserve verbatim
            processed.append(chunk)
        else:
            processed.append(_normalize_math_outside_fences(chunk))

    return "".join(processed)


def _normalize_math_outside_fences(chunk: str) -> str:
    # Protect inline code spans `` `...` ``
    code_tokens: dict[str, str] = {}

    def _hold_code(match: re.Match[str]) -> str:
        token = f"INGESTINLINECODE{len(code_tokens)}END"
        code_tokens[token] = match.group(0)
        return token

    protected = re.sub(r"(`+)([^\n]*?)\1", _hold_code, chunk)

    # Protect <Figure ... /> tags so captions aren't touched by math rewrites
    fig_tokens: dict[str, str] = {}

    def _hold_fig(match: re.Match[str]) -> str:
        token = f"INGESTFIGTAG{len(fig_tokens)}END"
        fig_tokens[token] = match.group(0)
        return token

    protected = re.sub(r"<Figure\b[^>]*/>", _hold_fig, protected)

    # 1. Explicit $$ ... $$ blocks (may be inline with text from pandoc)
    math_tokens: dict[str, str] = {}

    def _hold_display(inner: str) -> str:
        formatted = format_display_math(inner)
        if not formatted:
            return ""
        token = f"INGESTDISPMATH{len(math_tokens)}END"
        math_tokens[token] = formatted
        return f"\n\n{token}\n\n"

    protected = re.sub(
        r"[ \t]*(?<!\\)\$\$(.+?)(?<!\\)\$\$[ \t]*",
        lambda m: _hold_display(m.group(1)),
        protected,
        flags=re.DOTALL,
    )

    # 2. LaTeX \[ ... \] display math
    protected = re.sub(
        r"[ \t]*\\\[(.+?)\\\][ \t]*",
        lambda m: _hold_display(m.group(1)),
        protected,
        flags=re.DOTALL,
    )

    # 3. Bare LaTeX display math environments in Markdown (e.g. from .ipynb markdown cells)
    bare_env_re = re.compile(
        r"\\begin\{(equation|equation\*|align|align\*|gather|gather\*|eqnarray|eqnarray\*|multline|multline\*)\}"
        r"(.+?)"
        r"\\end\{\1\}",
        re.DOTALL,
    )
    protected = bare_env_re.sub(lambda m: _hold_display(m.group(0)), protected)

    # 4. LaTeX \( ... \) inline math
    def _hold_inline(inner: str) -> str:
        formatted = format_inline_math(inner)
        if not formatted:
            return ""
        token = f"INGESTINLMATH{len(math_tokens)}END"
        math_tokens[token] = formatted
        return token

    protected = re.sub(
        r"\\\((.+?)\\\)",
        lambda m: _hold_inline(m.group(1)),
        protected,
        flags=re.DOTALL,
    )

    # 5. Inline $ ... $ math (must not span blank lines or match escaped \$)
    protected = re.sub(
        r"(?<!\\)(?<!\$)\$(?!\$)([^\n$]+?)(?<!\\)\$(?!\$)",
        lambda m: _hold_inline(m.group(1)),
        protected,
    )

    # Restore tokens
    for token, val in math_tokens.items():
        protected = protected.replace(token, val)
    for token, val in fig_tokens.items():
        protected = protected.replace(token, val)
    for token, val in code_tokens.items():
        protected = protected.replace(token, val)

    return protected


def escape_mdx_prose(text: str) -> str:
    """Escape MDX-unsafe `{`, `}`, and stray JSX-like `<` in prose outside code, math, and `<Figure>`."""
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    fence_re = re.compile(
        r"(^```[^\n]*\n.*?^```[ \t]*$|^~~~[^\n]*\n.*?^~~~[ \t]*$)",
        re.MULTILINE | re.DOTALL,
    )
    parts = fence_re.split(text)
    out: list[str] = []
    for idx, chunk in enumerate(parts):
        if idx % 2 == 1:
            out.append(chunk)
        else:
            out.append(_escape_mdx_chunk(chunk))
    return "".join(out)


def _escape_mdx_chunk(chunk: str) -> str:
    protected_re = re.compile(
        r"`+[^\n]*?`+|"
        r"(?<!\\)\$\$.+?(?<!\\)\$\$|"
        r"(?<!\\)(?<!\$)\$(?!\$)[^\n$]+?(?<!\\)\$(?!\$)|"
        r"<Figure\b[^>]*/>|"
        r"<https?://[^>\s]+>",
        re.DOTALL,
    )
    rebuilt: list[str] = []
    last_end = 0
    for match in protected_re.finditer(chunk):
        prose = chunk[last_end : match.start()]
        if prose:
            prose = re.sub(r"(?<!\\)\{", r"\\{", prose)
            prose = re.sub(r"(?<!\\)\}", r"\\}", prose)
            prose = re.sub(r"<(?=[A-Za-z/!])", "&lt;", prose)
            rebuilt.append(prose)
        rebuilt.append(match.group(0))
        last_end = match.end()
    tail = chunk[last_end:]
    if tail:
        tail = re.sub(r"(?<!\\)\{", r"\\{", tail)
        tail = re.sub(r"(?<!\\)\}", r"\\}", tail)
        tail = re.sub(r"<(?=[A-Za-z/!])", "&lt;", tail)
        rebuilt.append(tail)
    return "".join(rebuilt)


# ---------------------------------------------------------------------------
# Jupyter Notebook (.ipynb) ingestion
# ---------------------------------------------------------------------------


def _join_source(source: Any) -> str:
    if isinstance(source, list):
        return "".join(str(part) for part in source)
    if isinstance(source, str):
        return source
    return ""


def clean_code_cell(source: str) -> str:
    """Strip Jupyter execution boilerplate (magics, cell markers, get_ipython) from code cells."""
    lines = source.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    cleaned: list[str] = []

    for line in lines:
        stripped = line.strip()
        # Strip cell magic headers (%%time, %%capture, %%matplotlib, etc.)
        if re.match(r"^%%[A-Za-z_]", stripped):
            continue
        # Strip line magics (%matplotlib inline, %config ..., %load_ext ..., etc.)
        if re.match(r"^%[A-Za-z_]", stripped):
            continue
        # Strip notebook shell setup commands (!pip install ..., !conda ...)
        if re.match(r"^!(?:pip|pip3|conda|mamba)\b", stripped):
            continue
        # Strip interactive cell delimiter comments (# %%, #%%, # In[1]:, # Out[1]:)
        if re.match(r"^#\s*%%", stripped):
            continue
        if re.match(r"^#\s*(?:In|Out)\[\d*\]:?\s*$", stripped):
            continue
        # Strip get_ipython() calls
        if re.match(r"^get_ipython\s*\(", stripped):
            continue
        cleaned.append(line.rstrip())

    # Trim leading/trailing empty lines and collapse excessive blank runs
    while cleaned and not cleaned[0].strip():
        cleaned.pop(0)
    while cleaned and not cleaned[-1].strip():
        cleaned.pop()

    result = "\n".join(cleaned)
    result = re.sub(r"\n{3,}", "\n\n", result)
    return result


def _is_noisy_repr(text: str) -> bool:
    stripped = collapse_whitespace(text)
    if not stripped:
        return True
    noisy_patterns = (
        r"^<.*>$",
        r"^<Figure\b",
        r"^<matplotlib\.",
        r"^<Axes\b",
        r"^<IPython\.",
        r"at 0x[0-9a-fA-F]+>$",
        r"^array\(",
        r"^\[<matplotlib\.",
    )
    for pat in noisy_patterns:
        if re.search(pat, stripped):
            return True
    if "\n" in text.strip() or len(stripped) > 180:
        return True
    return False


def _extract_svg_title(svg_text: str) -> Optional[str]:
    match = re.search(r"<title\b[^>]*>(.*?)</title>", svg_text, flags=re.IGNORECASE | re.DOTALL)
    if not match:
        return None
    title = collapse_whitespace(re.sub(r"<[^>]+>", "", match.group(1)))
    return title or None


def _decode_svg_payload(payload: Any) -> bytes:
    raw = _join_source(payload).strip()
    if raw.startswith("data:image/svg+xml;base64,"):
        raw = raw.split(",", 1)[1].strip()
        return base64.b64decode(raw)
    if raw.startswith("data:image/svg+xml,"):
        decoded_str = urllib.parse.unquote(raw.split(",", 1)[1])
        return decoded_str.encode("utf-8")
    if raw.startswith("<") or "<svg" in raw[:200].lower():
        return raw.encode("utf-8")
    # Otherwise decode as base64-encoded SVG
    decoded = base64.b64decode(re.sub(r"\s+", "", raw))
    return decoded


def _decode_png_payload(payload: Any) -> bytes:
    raw = _join_source(payload).strip()
    if raw.startswith("data:image/png;base64,"):
        raw = raw.split(",", 1)[1].strip()
    return base64.b64decode(re.sub(r"\s+", "", raw))


def _resolve_notebook_figure_caption(
    output: dict[str, Any],
    cell_meta: dict[str, Any],
    fig_index: int,
    svg_text: Optional[str] = None,
) -> str:
    out_meta = output.get("metadata") or {}
    for candidate in (
        out_meta.get("caption"),
        cell_meta.get("caption"),
    ):
        if isinstance(candidate, str) and candidate.strip():
            return collapse_whitespace(candidate)

    if svg_text:
        svg_title = _extract_svg_title(svg_text)
        if svg_title:
            return svg_title

    data = output.get("data") or {}
    plain = _join_source(data.get("text/plain", ""))
    if plain and not _is_noisy_repr(plain):
        return collapse_whitespace(plain)

    return f"Figure {fig_index}"


def _drop_latex(text: str) -> str:
    """Summaries are shown as plain text: keep the sentences that need no LaTeX.

    If every sentence needs it, only the formulas are removed.
    """
    text = collapse_whitespace(re.sub(r"\\begin\{(\w+\*?)\}.*?\\end\{\1\}", " ", text, flags=re.DOTALL))
    sentences = re.split(r"(?<=[.!?])\s+", text)
    plain = [s for s in sentences if "\\" not in s and not re.search(r"\$[^$]*[{}][^$]*\$", s)]
    kept = " ".join(plain) or re.sub(r"\$[^$]*[\\{][^$]*\$|\\[A-Za-z]+", " ", text)
    return collapse_whitespace(kept.replace("$", "").replace("\\", ""))


def _markdown_to_plain_summary(markdown_text: str) -> str:
    text = markdown_text
    # Remove fenced code blocks
    text = re.sub(r"```.*?```", " ", text, flags=re.DOTALL)
    # Remove display math
    text = re.sub(r"\$\$.*?\$\$", " ", text, flags=re.DOTALL)
    # Remove images
    text = re.sub(r"!\[[^\]]*\]\([^)]*\)", " ", text)
    # Keep link text
    text = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", text)
    # Strip markdown headings & formatting markers
    paragraphs: list[str] = []
    for block in re.split(r"\n\s*\n", text):
        stripped = block.strip()
        if not stripped or stripped.startswith("#") or stripped.startswith("|") or stripped.startswith("<Figure"):
            continue
        cleaned = re.sub(r"[*_`>#]", "", _drop_latex(stripped))
        cleaned = collapse_whitespace(cleaned)
        if cleaned:
            paragraphs.append(cleaned)
    return paragraphs[0] if paragraphs else ""


def _demote_top_level_headings(md: str) -> str:
    """Convert any H1 headings (`# Title`) outside fenced code blocks to H2 (`## Title`)."""
    lines = md.split("\n")
    in_fence = False
    out: list[str] = []
    for line in lines:
        if re.match(r"^\s*(?:```|~~~)", line):
            in_fence = not in_fence
            out.append(line)
            continue
        if not in_fence and re.match(r"^#\s+\S", line):
            out.append("#" + line)
        else:
            out.append(line)
    return "\n".join(out)


def ingest_ipynb(
    input_path: Path,
    slug: str,
    figures_dir: Path,
    *,
    title: Optional[str] = None,
    subtitle: Optional[str] = None,
    tags: Optional[list[str]] = None,
    summary: Optional[str] = None,
    date: Optional[str] = None,
    repo_url: Optional[str] = None,
    pdf_url: Optional[str] = None,
    publish: bool = False,
) -> tuple[IngestMetadata, str, list[FigureAsset]]:
    raw_json = input_path.read_text(encoding="utf-8")
    nb = json.loads(raw_json)
    if not isinstance(nb, dict) or not isinstance(nb.get("cells"), list):
        raise ValueError(f"Invalid Jupyter notebook structure in {input_path}")

    nb_meta = nb.get("metadata") or {}
    kernelspec = nb_meta.get("kernelspec") or {}
    lang_info = nb_meta.get("language_info") or {}
    code_lang = normalize_language_name(
        kernelspec.get("language") or lang_info.get("name") or "python"
    )

    inferred_title: Optional[str] = (
        nb_meta.get("title").strip()
        if isinstance(nb_meta.get("title"), str) and nb_meta.get("title").strip()
        else None
    )
    inferred_summary: Optional[str] = (
        nb_meta.get("summary").strip()
        if isinstance(nb_meta.get("summary"), str) and nb_meta.get("summary").strip()
        else None
    )

    body_blocks: list[str] = []
    figures: list[FigureAsset] = []
    fig_counter = 1
    first_h1_consumed = False

    for cell in nb["cells"]:
        if not isinstance(cell, dict):
            continue
        cell_type = cell.get("cell_type")
        cell_meta = cell.get("metadata") or {}
        source = _join_source(cell.get("source", ""))

        if cell_type == "markdown":
            md_text = source.replace("\r\n", "\n").replace("\r", "\n").strip()
            if not md_text:
                continue

            # Extract cell attachments referenced via ![alt](attachment:name)
            attachments = cell.get("attachments") or {}
            if isinstance(attachments, dict) and attachments:
                md_text, fig_counter = _extract_markdown_attachments(
                    md_text, attachments, slug, figures_dir, figures, fig_counter
                )

            # Inspect leading H1 for title inference
            lines = md_text.split("\n")
            if not first_h1_consumed:
                first_non_empty_idx = next(
                    (i for i, ln in enumerate(lines) if ln.strip()), None
                )
                if first_non_empty_idx is not None:
                    h1_match = re.match(r"^#\s+(.+?)\s*$", lines[first_non_empty_idx])
                    if h1_match:
                        h1_text = h1_match.group(1).strip()
                        if inferred_title is None:
                            inferred_title = h1_text
                        # Remove top H1 if it duplicates frontmatter title
                        effective_title = title or inferred_title
                        if effective_title and collapse_whitespace(h1_text) == collapse_whitespace(effective_title):
                            lines.pop(first_non_empty_idx)
                        first_h1_consumed = True
            md_text = "\n".join(lines).strip()
            if not md_text:
                continue

            if inferred_summary is None:
                candidate_summary = _markdown_to_plain_summary(md_text)
                if candidate_summary:
                    inferred_summary = truncate_summary(candidate_summary)

            md_text = _demote_top_level_headings(md_text)
            body_blocks.append(md_text)

        elif cell_type == "code":
            cleaned_code = clean_code_cell(source)
            if cleaned_code:
                body_blocks.append(f"```{code_lang}\n{cleaned_code}\n```")

            outputs = cell.get("outputs") or []
            for output in outputs:
                if not isinstance(output, dict):
                    continue
                out_type = output.get("output_type")
                if out_type not in ("display_data", "execute_result"):
                    continue
                data = output.get("data") or {}
                if not isinstance(data, dict):
                    continue

                if "image/svg+xml" in data:
                    svg_bytes = _decode_svg_payload(data["image/svg+xml"])
                    svg_text = svg_bytes.decode("utf-8", errors="replace")
                    filename = f"figure-{fig_counter:02d}.svg"
                    figures_dir.mkdir(parents=True, exist_ok=True)
                    dest = figures_dir / filename
                    dest.write_bytes(svg_bytes)
                    caption = _resolve_notebook_figure_caption(
                        output, cell_meta, fig_counter, svg_text=svg_text
                    )
                    src = f"/figures/{slug}/{filename}"
                    figures.append(
                        FigureAsset(
                            filename=filename, src=src, caption=caption, dest_path=dest
                        )
                    )
                    body_blocks.append(render_figure_tag(src, caption))
                    fig_counter += 1
                elif "image/png" in data:
                    png_bytes = _decode_png_payload(data["image/png"])
                    filename = f"figure-{fig_counter:02d}.png"
                    figures_dir.mkdir(parents=True, exist_ok=True)
                    dest = figures_dir / filename
                    dest.write_bytes(png_bytes)
                    caption = _resolve_notebook_figure_caption(
                        output, cell_meta, fig_counter
                    )
                    src = f"/figures/{slug}/{filename}"
                    figures.append(
                        FigureAsset(
                            filename=filename, src=src, caption=caption, dest_path=dest
                        )
                    )
                    body_blocks.append(render_figure_tag(src, caption))
                    fig_counter += 1

    final_title = (title or inferred_title or slug_to_title(slug)).strip()
    nb_subtitle = nb_meta.get("subtitle") if isinstance(nb_meta.get("subtitle"), str) else None
    final_subtitle = (
        subtitle
        or (nb_subtitle.strip() if nb_subtitle and nb_subtitle.strip() else None)
        or ""
    )
    final_summary = (
        summary
        or inferred_summary
        or f"Quantitative research analysis ingested from {input_path.name}."
    )

    nb_tags: list[str] = []
    if isinstance(nb_meta.get("tags"), list):
        nb_tags = [str(t).strip() for t in nb_meta["tags"] if str(t).strip()]
    final_tags = tags or nb_tags or ["quantitative-research", "notebook"]

    nb_date = nb_meta.get("date") if isinstance(nb_meta.get("date"), str) else None
    resolved_date: Optional[str] = None
    if date:
        resolved_date = validate_iso_date(date)
    elif nb_date:
        try:
            resolved_date = validate_iso_date(nb_date)
        except ValueError:
            resolved_date = None
    final_date = resolved_date or datetime.date.today().isoformat()

    raw_body = "\n\n".join(body_blocks)
    raw_body = normalize_markdown_math(raw_body)
    raw_body = escape_mdx_prose(raw_body)

    meta = IngestMetadata(
        title=final_title,
        subtitle=final_subtitle,
        date=final_date,
        tags=final_tags,
        summary=final_summary,
        repo_url=repo_url,
        pdf_url=pdf_url,
        status="published" if publish else "draft",
    )
    return meta, raw_body, figures


def _extract_markdown_attachments(
    md_text: str,
    attachments: dict[str, Any],
    slug: str,
    figures_dir: Path,
    figures: list[FigureAsset],
    fig_counter: int,
) -> tuple[str, int]:
    attach_re = re.compile(r"!\[([^\]]*)\]\(attachment:([^)]+)\)")

    def _replace(match: re.Match[str]) -> str:
        nonlocal fig_counter
        alt = match.group(1).strip()
        name = match.group(2).strip()
        bundle = attachments.get(name)
        if not isinstance(bundle, dict):
            return match.group(0)
        if "image/svg+xml" in bundle:
            data_bytes = _decode_svg_payload(bundle["image/svg+xml"])
            ext = ".svg"
        elif "image/png" in bundle:
            data_bytes = _decode_png_payload(bundle["image/png"])
            ext = ".png"
        else:
            return match.group(0)

        filename = f"figure-{fig_counter:02d}{ext}"
        figures_dir.mkdir(parents=True, exist_ok=True)
        dest = figures_dir / filename
        dest.write_bytes(data_bytes)
        caption = alt or f"Figure {fig_counter}"
        src = f"/figures/{slug}/{filename}"
        figures.append(
            FigureAsset(filename=filename, src=src, caption=caption, dest_path=dest)
        )
        fig_counter += 1
        return f"\n\n{render_figure_tag(src, caption)}\n\n"

    updated = attach_re.sub(_replace, md_text)
    return updated, fig_counter


# ---------------------------------------------------------------------------
# LaTeX (.tex) ingestion: shared helpers, Pandoc path, and Pure-Python fallback
# ---------------------------------------------------------------------------


def strip_tex_comments(tex: str) -> str:
    """Strip unescaped `%` comments outside verbatim/code environments."""
    tex = tex.replace("\r\n", "\n").replace("\r", "\n")
    verbatim_re = re.compile(
        r"(\\begin\{(?:verbatim|lstlisting|minted)\*?\}.*?\\end\{(?:verbatim|lstlisting|minted)\*?\})",
        re.DOTALL,
    )
    parts = verbatim_re.split(tex)
    out: list[str] = []
    for idx, chunk in enumerate(parts):
        if idx % 2 == 1:
            out.append(chunk)
        else:
            cleaned_lines: list[str] = []
            for line in chunk.split("\n"):
                # Find first unescaped %
                i = 0
                cut = len(line)
                while i < len(line):
                    if line[i] == "\\":
                        i += 2
                        continue
                    if line[i] == "%":
                        cut = i
                        break
                    i += 1
                cleaned_lines.append(line[:cut])
            out.append("\n".join(cleaned_lines))
    return "".join(out)


def clean_tex_plain_text(tex_fragment: str) -> str:
    """Convert short LaTeX metadata fragments (title, caption, abstract) into clean plain text."""
    text = tex_fragment.replace("\r\n", "\n").replace("\r", "\n")
    text = strip_command_with_braced_arg(text, "label")
    text = strip_command_with_braced_arg(text, "thanks")
    text = re.sub(r"\\(?:footnote)\{[^}]*\}", "", text)

    # Iteratively unwrap simple formatting commands
    for _ in range(4):
        prev = text
        for cmd in ("textbf", "textit", "emph", "texttt", "textrm", "textsf", "textsc", "mathrm", "text"):
            text = replace_command_with_arg(text, cmd, lambda arg, _opt: arg)
        if text == prev:
            break

    text = text.replace("``", '"').replace("''", '"')
    text = text.replace("---", "-").replace("--", "-")
    text = text.replace("~", " ")
    text = re.sub(r"\\[,;:! ]", " ", text)
    text = re.sub(r"\\([%&_#$])", r"\1", text)
    text = re.sub(r"\\\\(?:\[[^\]]*\])?", " ", text)
    text = re.sub(r"\\(?:and|newline|par)(?![A-Za-z])", " ", text)
    text = text.replace("{", "").replace("}", "")
    return collapse_whitespace(text)


def parse_tex_date(raw_date: Optional[str]) -> Optional[str]:
    if not raw_date:
        return None
    cleaned = clean_tex_plain_text(raw_date).strip()
    if not cleaned or cleaned == r"\today" or "today" in cleaned.lower():
        return datetime.date.today().isoformat()

    # YYYY-MM-DD
    iso_match = re.search(r"(\d{4})-(\d{2})-(\d{2})", cleaned)
    if iso_match:
        candidate = iso_match.group(0)
        try:
            return validate_iso_date(candidate)
        except ValueError:
            pass

    # Month DD, YYYY
    mdy = re.search(r"([A-Za-z]+)\.?\s+(\d{1,2}),?\s+(\d{4})", cleaned)
    if mdy:
        month = MONTH_NAME_MAP.get(mdy.group(1).lower())
        if month:
            try:
                return datetime.date(int(mdy.group(3)), month, int(mdy.group(2))).isoformat()
            except ValueError:
                pass

    # DD Month YYYY
    dmy = re.search(r"(\d{1,2})\s+([A-Za-z]+)\.?,?\s+(\d{4})", cleaned)
    if dmy:
        month = MONTH_NAME_MAP.get(dmy.group(2).lower())
        if month:
            try:
                return datetime.date(int(dmy.group(3)), month, int(dmy.group(1))).isoformat()
            except ValueError:
                pass

    # Month YYYY
    my = re.search(r"([A-Za-z]+)\.?\s+(\d{4})", cleaned)
    if my:
        month = MONTH_NAME_MAP.get(my.group(1).lower())
        if month:
            try:
                return datetime.date(int(my.group(2)), month, 1).isoformat()
            except ValueError:
                pass

    return None


def _extract_graphics_paths(preamble: str) -> list[str]:
    raw = extract_first_command_arg(preamble, "graphicspath", allow_optional=False)
    if not raw:
        return []
    return re.findall(r"\{([^}]+)\}", raw)


def extract_tex_metadata_and_body(tex: str) -> tuple[dict[str, Any], str, str]:
    """Return `(meta_dict, preamble, body)` from comment-stripped LaTeX source."""
    doc_match = re.search(
        r"\\begin\{document\}(.*?)\\end\{document\}", tex, flags=re.DOTALL
    )
    if doc_match:
        preamble = tex[: doc_match.start()]
        body = doc_match.group(1)
    else:
        preamble = ""
        body = tex

    full_for_meta = preamble + "\n" + body
    raw_title = extract_first_command_arg(full_for_meta, "title")
    raw_subtitle = extract_first_command_arg(full_for_meta, "subtitle")
    raw_author = extract_first_command_arg(full_for_meta, "author")
    raw_date = extract_first_command_arg(full_for_meta, "date")
    raw_keywords = extract_first_command_arg(full_for_meta, "keywords")

    abstract_match = re.search(
        r"\\begin\{abstract\}(.*?)\\end\{abstract\}", body, flags=re.DOTALL
    )
    abstract_text: Optional[str] = None
    if abstract_match:
        abstract_text = clean_tex_plain_text(abstract_match.group(1))
        body_without_abstract = (
            body[: abstract_match.start()] + "\n\n" + body[abstract_match.end() :]
        )
        if body_without_abstract.strip():
            body = body_without_abstract

    meta = {
        "title": clean_tex_plain_text(raw_title) if raw_title else None,
        "subtitle": clean_tex_plain_text(raw_subtitle) if raw_subtitle else None,
        "author": clean_tex_plain_text(raw_author) if raw_author else None,
        "date": parse_tex_date(raw_date),
        "abstract": abstract_text,
        "keywords": parse_tags(clean_tex_plain_text(raw_keywords)) if raw_keywords else [],
        "graphics_paths": _extract_graphics_paths(preamble),
    }
    return meta, preamble, body


IMAGE_EXTENSIONS = (".svg", ".png", ".jpg", ".jpeg", ".webp")


def _resolve_tex_image_path(
    raw_image_path: str, tex_dir: Path, graphics_paths: list[str]
) -> Path:
    """Find an image next to the report.

    The file is copied into `public/`, so a report must not be able to name an
    arbitrary file of this computer: only images inside the report's own folder
    are accepted, after symbolic links are resolved.
    """
    cleaned = raw_image_path.strip().strip('"').strip("'")
    allowed_root = tex_dir.resolve()
    candidate_dirs = [tex_dir] + [tex_dir / gp for gp in graphics_paths]

    for name in (cleaned, Path(cleaned).name):
        for base_dir in candidate_dirs:
            candidate = base_dir / name
            probes = [candidate] + [candidate.with_suffix(ext) for ext in IMAGE_EXTENSIONS]
            for probe in probes:
                resolved = probe.resolve()
                if (
                    resolved.suffix.lower() in IMAGE_EXTENSIONS
                    and resolved.is_relative_to(allowed_root)
                    and resolved.is_file()
                ):
                    return resolved

    raise FileNotFoundError(
        f"LaTeX image {raw_image_path!r} not found. Put it inside {tex_dir} "
        f"as one of: {', '.join(IMAGE_EXTENSIONS)}."
    )


def _unique_dest_filename(
    source_path: Path, figures_dir: Path, copied_sources: dict[str, Path]
) -> str:
    base_name = source_path.name
    if base_name not in copied_sources:
        copied_sources[base_name] = source_path
        return base_name
    if copied_sources[base_name] == source_path:
        return base_name
    stem = source_path.stem
    suffix = source_path.suffix
    idx = 2
    while f"{stem}-{idx}{suffix}" in copied_sources:
        idx += 1
    unique_name = f"{stem}-{idx}{suffix}"
    copied_sources[unique_name] = source_path
    return unique_name


def extract_tex_figures(
    body: str,
    tex_dir: Path,
    slug: str,
    figures_dir: Path,
    graphics_paths: list[str],
) -> tuple[str, list[FigureAsset], dict[str, str]]:
    """Copy local LaTeX figures to `figures_dir` and replace figure blocks with placeholder tokens."""
    figures: list[FigureAsset] = []
    placeholders: dict[str, str] = {}
    copied_sources: dict[str, Path] = {}
    fig_counter = 1

    def _register_image(raw_path: str, caption_raw: Optional[str]) -> str:
        nonlocal fig_counter
        resolved = _resolve_tex_image_path(raw_path, tex_dir, graphics_paths)
        filename = _unique_dest_filename(resolved, figures_dir, copied_sources)
        figures_dir.mkdir(parents=True, exist_ok=True)
        dest = figures_dir / filename
        if resolved != dest.resolve():
            shutil.copy2(resolved, dest)
        caption = (
            clean_tex_plain_text(caption_raw)
            if caption_raw and clean_tex_plain_text(caption_raw)
            else f"Figure {fig_counter}"
        )
        src = f"/figures/{slug}/{filename}"
        figures.append(
            FigureAsset(filename=filename, src=src, caption=caption, dest_path=dest)
        )
        token = f"INGESTFIGURETOKEN{fig_counter:04d}END"
        placeholders[token] = render_figure_tag(src, caption)
        fig_counter += 1
        return token

    figure_env_re = re.compile(
        r"\\begin\{figure\*?\}(?:\[[^\]]*\])?(.*?)\\end\{figure\*?\}", re.DOTALL
    )

    def _replace_figure_env(match: re.Match[str]) -> str:
        inner = match.group(1)
        caption_raw = extract_first_command_arg(inner, "caption")
        # Find all \includegraphics[...]{path} inside the figure environment
        inc_re = re.compile(r"\\includegraphics(?![A-Za-z])")
        tokens: list[str] = []
        pos = 0
        while True:
            m = inc_re.search(inner, pos)
            if not m:
                break
            cursor = m.end()
            opt = parse_optional_bracket_arg(inner, cursor)
            if opt is not None:
                _, cursor = opt
            parsed = parse_braced_arg(inner, cursor)
            if parsed is None:
                pos = m.end()
                continue
            img_path, pos = parsed
            tokens.append(_register_image(img_path, caption_raw))
        if not tokens:
            return ""
        return "\n\n" + "\n\n".join(tokens) + "\n\n"

    updated = figure_env_re.sub(_replace_figure_env, body)

    # Also handle any standalone \includegraphics outside figure environments
    inc_standalone_re = re.compile(r"\\includegraphics(?![A-Za-z])")
    out: list[str] = []
    pos = 0
    while True:
        m = inc_standalone_re.search(updated, pos)
        if not m:
            out.append(updated[pos:])
            break
        cursor = m.end()
        opt = parse_optional_bracket_arg(updated, cursor)
        if opt is not None:
            _, cursor = opt
        parsed = parse_braced_arg(updated, cursor)
        if parsed is None:
            out.append(updated[pos : m.end()])
            pos = m.end()
            continue
        img_path, end_pos = parsed
        token = _register_image(img_path, None)
        out.append(updated[pos : m.start()])
        out.append(f"\n\n{token}\n\n")
        pos = end_pos

    return "".join(out), figures, placeholders


def _convert_tex_with_pandoc(
    body_with_placeholders: str, pandoc_bin: str
) -> Optional[str]:
    tex_doc = (
        "\\documentclass{article}\n"
        "\\usepackage{amsmath,amssymb,booktabs,listings}\n"
        "\\begin{document}\n"
        f"{body_with_placeholders}\n"
        "\\end{document}\n"
    )
    writer = (
        "markdown"
        "-raw_html"
        "-native_divs"
        "-native_spans"
        "-fenced_divs"
        "-bracketed_spans"
        "-simple_tables"
        "-multiline_tables"
        "-grid_tables"
        "-header_attributes"
        "-link_attributes"
        "-implicit_figures"
        "+pipe_tables"
        "+tex_math_dollars"
        "+fenced_code_blocks"
        "+backtick_code_blocks"
        "+footnotes"
    )
    cmd = [
        pandoc_bin,
        # Without this, \\input{...} could pull any local file into the article.
        "--sandbox",
        "-f",
        "latex",
        "-t",
        writer,
        "--shift-heading-level-by=1",
        "--wrap=none",
    ]
    try:
        proc = subprocess.run(
            cmd,
            input=tex_doc,
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
        )
    except OSError:
        return None
    if proc.returncode != 0:
        return None
    return _postprocess_pandoc_markdown(proc.stdout)


def _postprocess_pandoc_markdown(md: str) -> str:
    md = md.replace("\r\n", "\n").replace("\r", "\n")

    # Normalize pandoc fenced code block attributes: ``` {.python language="Python"} -> ```python
    def _fix_fence(match: re.Match[str]) -> str:
        attr_body = match.group(1)
        cls_match = re.search(r"\.([A-Za-z0-9_+-]+)", attr_body)
        lang_match = re.search(r'language=["\']?([A-Za-z0-9_+-]+)', attr_body, re.IGNORECASE)
        lang = cls_match.group(1) if cls_match else (lang_match.group(1) if lang_match else "")
        return f"```{normalize_language_name(lang) if lang else ''}"

    md = re.sub(r"^```\s*\{([^}]+)\}\s*$", _fix_fence, md, flags=re.MULTILINE)

    # Convert pandoc table caption lines (`: Caption text`) to GFM italic table caption
    lines = md.split("\n")
    fixed_lines: list[str] = []
    for idx, line in enumerate(lines):
        cap_match = re.match(r"^:\s+(.+)$", line)
        if cap_match:
            prev_non_empty = next(
                (fixed_lines[j] for j in range(len(fixed_lines) - 1, -1, -1) if fixed_lines[j].strip()),
                "",
            )
            if prev_non_empty.lstrip().startswith("|"):
                fixed_lines.append(f"*Table: {cap_match.group(1).strip()}*")
                continue
        fixed_lines.append(line)
    md = "\n".join(fixed_lines)

    # Ensure no H1 headings remain
    md = _demote_top_level_headings(md)

    # Enforce strict KaTeX math and MDX prose safety
    md = normalize_markdown_math(md)
    md = escape_mdx_prose(md)
    return md


# ---------------------------------------------------------------------------
# Pure-Python LaTeX -> Markdown/MDX converter
# ---------------------------------------------------------------------------


def convert_tex_pure_python(body_with_placeholders: str) -> str:
    """Convert LaTeX document body to clean GFM/MDX without pandoc."""
    text = body_with_placeholders.replace("\r\n", "\n").replace("\r", "\n")
    tokens: dict[str, str] = {}
    footnotes: list[str] = []

    def hold(value: str, prefix: str = "INGESTBLK") -> str:
        key = f"{prefix}{len(tokens):05d}END"
        tokens[key] = value
        return key

    # 1. Code environments: lstlisting, minted, verbatim
    def _replace_lstlisting(match: re.Match[str]) -> str:
        opts = match.group(1) or ""
        code = match.group(2).strip("\n")
        lang_m = re.search(r"language\s*=\s*([A-Za-z0-9_+-]+)", opts, re.IGNORECASE)
        lang = normalize_language_name(lang_m.group(1)) if lang_m else ""
        return f"\n\n{hold(f'```{lang}\n{code}\n```', 'INGESTCODE')}\n\n"

    text = re.sub(
        r"\\begin\{lstlisting\}(?:\[([^\]]*)\])?(.*?)\\end\{lstlisting\}",
        _replace_lstlisting,
        text,
        flags=re.DOTALL,
    )

    def _replace_minted(match: re.Match[str]) -> str:
        lang = normalize_language_name(match.group(1))
        code = match.group(2).strip("\n")
        return f"\n\n{hold(f'```{lang}\n{code}\n```', 'INGESTCODE')}\n\n"

    text = re.sub(
        r"\\begin\{minted\}(?:\[[^\]]*\])?\{([^}]+)\}(.*?)\\end\{minted\}",
        _replace_minted,
        text,
        flags=re.DOTALL,
    )

    def _replace_verbatim(match: re.Match[str]) -> str:
        code = match.group(1).strip("\n")
        return f"\n\n{hold(f'```\n{code}\n```', 'INGESTCODE')}\n\n"

    text = re.sub(
        r"\\begin\{verbatim\*?\}(.*?)\\end\{verbatim\*?\}",
        _replace_verbatim,
        text,
        flags=re.DOTALL,
    )

    # Inline \verb|...|
    text = re.sub(
        r"\\verb\*?([^A-Za-z\s])(.*?)\1",
        lambda m: hold(f"`{m.group(2)}`", "INGESTCODE"),
        text,
    )

    # 2. Math environments & delimiters -> protected placeholders
    display_env_re = re.compile(
        r"\\begin\{(equation|equation\*|align|align\*|aligned|gather|gather\*|gathered|eqnarray|eqnarray\*|multline|multline\*)\}"
        r"(.*?)"
        r"\\end\{\1\}",
        re.DOTALL,
    )
    text = display_env_re.sub(
        lambda m: f"\n\n{hold(format_display_math(m.group(0)), 'INGESTDMATH')}\n\n",
        text,
    )
    text = re.sub(
        r"\\\[(.*?)\\\]",
        lambda m: f"\n\n{hold(format_display_math(m.group(1)), 'INGESTDMATH')}\n\n",
        text,
        flags=re.DOTALL,
    )
    text = re.sub(
        r"(?<!\\)\$\$(.+?)(?<!\\)\$\$",
        lambda m: f"\n\n{hold(format_display_math(m.group(1)), 'INGESTDMATH')}\n\n",
        text,
        flags=re.DOTALL,
    )
    text = re.sub(
        r"\\\((.+?)\\\)",
        lambda m: hold(format_inline_math(m.group(1)), "INGESTIMATH"),
        text,
        flags=re.DOTALL,
    )
    text = re.sub(
        r"(?<!\\)(?<!\$)\$(?!\$)((?:[^$\n]|\n(?!\s*\n))+?)(?<!\\)\$(?!\$)",
        lambda m: hold(format_inline_math(m.group(1)), "INGESTIMATH"),
        text,
    )

    # 3. Tables (\begin{table}...\end{table} and standalone \begin{tabular}...\end{tabular})
    table_env_re = re.compile(
        r"\\begin\{table\*?\}(?:\[[^\]]*\])?(.*?)\\end\{table\*?\}", re.DOTALL
    )
    text = table_env_re.sub(
        lambda m: f"\n\n{hold(_convert_latex_table_block(m.group(1), footnotes), 'INGESTTBL')}\n\n",
        text,
    )
    standalone_tab_re = re.compile(
        r"\\begin\{(?:tabular|tabular\*|tabularx)\}.*?\\end\{(?:tabular|tabular\*|tabularx)\}",
        re.DOTALL,
    )
    text = standalone_tab_re.sub(
        lambda m: f"\n\n{hold(_convert_latex_table_block(m.group(0), footnotes), 'INGESTTBL')}\n\n",
        text,
    )

    # 4. Sections & headings
    text = replace_command_with_arg(
        text,
        "section",
        lambda arg, _opt: f"\n\n## {_convert_inline_tex(arg, footnotes)}\n\n",
        allow_star=True,
        allow_optional=True,
    )
    text = replace_command_with_arg(
        text,
        "subsection",
        lambda arg, _opt: f"\n\n### {_convert_inline_tex(arg, footnotes)}\n\n",
        allow_star=True,
        allow_optional=True,
    )
    text = replace_command_with_arg(
        text,
        "subsubsection",
        lambda arg, _opt: f"\n\n#### {_convert_inline_tex(arg, footnotes)}\n\n",
        allow_star=True,
        allow_optional=True,
    )
    text = replace_command_with_arg(
        text,
        "paragraph",
        lambda arg, _opt: f"\n\n**{_convert_inline_tex(arg, footnotes)}.** ",
        allow_star=True,
        allow_optional=True,
    )

    # 5. Lists (innermost-first to support nesting cleanly)
    text = _convert_latex_lists(text, footnotes)

    # 6. Blockquotes & theorem-like environments
    text = re.sub(
        r"\\begin\{(?:quote|quotation)\}(.*?)\\end\{(?:quote|quotation)\}",
        lambda m: "\n\n"
        + "\n".join(
            f"> {ln}" if ln.strip() else ">"
            for ln in _convert_inline_tex(m.group(1).strip(), footnotes).split("\n")
        )
        + "\n\n",
        text,
        flags=re.DOTALL,
    )

    for env_name in ("theorem", "lemma", "proposition", "corollary", "definition", "remark", "proof"):
        env_re = re.compile(
            rf"\\begin\{{{env_name}\}}(?:\[([^\]]*)\])?(.*?)\\end\{{{env_name}\}}",
            re.DOTALL,
        )
        label_title = env_name.capitalize()

        def _fmt_env(m: re.Match[str], title_word: str = label_title) -> str:
            opt = f" ({_convert_inline_tex(m.group(1), footnotes)})" if m.group(1) else ""
            inner = _convert_inline_tex(m.group(2).strip(), footnotes)
            return f"\n\n**{title_word}{opt}.** {inner}\n\n"

        text = env_re.sub(_fmt_env, text)

    # 7. Inline LaTeX prose, footnotes, and layout command cleanup
    text = _convert_inline_tex(text, footnotes)

    # 8. Escape MDX-unsafe characters in prose BEFORE restoring math/code/tables
    text = escape_mdx_prose(text)

    # Append GFM footnote definitions if any
    if footnotes:
        fn_lines = []
        for idx, fn_body in enumerate(footnotes, start=1):
            escaped_fn = escape_mdx_prose(collapse_whitespace(fn_body))
            fn_lines.append(f"[^{idx}]: {escaped_fn}")
        text = text.rstrip() + "\n\n" + "\n\n".join(fn_lines)

    # 9. Restore protected tokens iteratively (handles math inside tables/footnotes)
    for _ in range(5):
        changed = False
        for key, val in tokens.items():
            if key in text:
                text = text.replace(key, val)
                changed = True
        if not changed:
            break

    return text


def _parse_tabular_alignments(col_spec: str) -> list[str]:
    aligns: list[str] = []
    i = 0
    n = len(col_spec)
    while i < n:
        ch = col_spec[i]
        if ch in " \t|!":
            i += 1
            continue
        if ch in "@>":
            parsed = parse_braced_arg(col_spec, i + 1)
            i = parsed[1] if parsed else i + 1
            continue
        if ch in "pbm":
            parsed = parse_braced_arg(col_spec, i + 1)
            aligns.append(":---")
            i = parsed[1] if parsed else i + 1
            continue
        if ch == "*":
            # Repeat specifier *{3}{c}
            count_arg = parse_braced_arg(col_spec, i + 1)
            if count_arg:
                rep_arg = parse_braced_arg(col_spec, count_arg[1])
                if rep_arg:
                    try:
                        count = int(count_arg[0].strip())
                    except ValueError:
                        count = 1
                    aligns.extend(_parse_tabular_alignments(rep_arg[0]) * count)
                    i = rep_arg[1]
                    continue
            i += 1
            continue
        if ch == "l" or ch == "X":
            aligns.append(":---")
        elif ch == "c":
            aligns.append(":---:")
        elif ch == "r":
            aligns.append("---:")
        elif ch == "S":
            aligns.append("---:")
        i += 1
    return aligns


def _split_latex_cells(row: str) -> list[str]:
    cells: list[str] = []
    buf: list[str] = []
    depth = 0
    i = 0
    n = len(row)
    while i < n:
        ch = row[i]
        if ch == "\\" and i + 1 < n:
            buf.append(row[i : i + 2])
            i += 2
            continue
        if ch == "{":
            depth += 1
            buf.append(ch)
        elif ch == "}":
            depth = max(0, depth - 1)
            buf.append(ch)
        elif ch == "&" and depth == 0:
            cells.append("".join(buf).strip())
            buf = []
        else:
            buf.append(ch)
        i += 1
    cells.append("".join(buf).strip())
    return cells


def _convert_latex_table_block(table_inner: str, footnotes: list[str]) -> str:
    caption_raw = extract_first_command_arg(table_inner, "caption")
    tab_start = re.search(r"\\begin\{(tabular|tabular\*|tabularx)\}", table_inner)
    if not tab_start:
        return ""
    env_name = tab_start.group(1)
    cursor = tab_start.end()
    # tabular* and tabularx take a width arg before the column spec
    if env_name in ("tabular*", "tabularx"):
        width_arg = parse_braced_arg(table_inner, cursor)
        if width_arg:
            cursor = width_arg[1]
    # Optional vertical alignment [t]/[b]/[c]
    opt_pos = parse_optional_bracket_arg(table_inner, cursor)
    if opt_pos:
        cursor = opt_pos[1]
    col_spec_arg = parse_braced_arg(table_inner, cursor)
    if not col_spec_arg:
        return ""
    col_spec, body_start = col_spec_arg
    end_marker = rf"\end{{{env_name}}}"
    body_end = table_inner.find(end_marker, body_start)
    if body_end == -1:
        return ""
    tab_body = table_inner[body_start:body_end]

    # Strip rule commands
    tab_body = re.sub(
        r"\\(?:toprule|midrule|bottomrule|hline|addlinespace)(?:\[[^\]]*\])?(?![A-Za-z])",
        "",
        tab_body,
    )
    tab_body = re.sub(r"\\cmidrule(?:\([^)]*\))?\{[^}]*\}", "", tab_body)
    tab_body = strip_command_with_braced_arg(tab_body, "cline")
    tab_body = strip_command_with_braced_arg(tab_body, "label")

    # Split rows on \\ or \tabularnewline
    raw_rows = re.split(r"(?:\\\\(?:\[[^\]]*\])?|\\tabularnewline)", tab_body)
    parsed_rows: list[list[str]] = []
    for raw_row in raw_rows:
        stripped = raw_row.strip()
        if not stripped:
            continue
        cells = _split_latex_cells(stripped)
        cleaned_cells: list[str] = []
        for cell in cells:
            # Handle \multicolumn{n}{align}{content}
            mc_match = re.match(r"\\multicolumn\{(\d+)\}\{[^}]*\}\{(.*)\}$", cell, re.DOTALL)
            if mc_match:
                cell_text = mc_match.group(2)
            else:
                cell_text = cell
            converted = _convert_inline_tex(cell_text, footnotes)
            converted = escape_mdx_prose(collapse_whitespace(converted))
            converted = converted.replace("|", r"\|")
            cleaned_cells.append(converted)
        if any(c for c in cleaned_cells):
            parsed_rows.append(cleaned_cells)

    if not parsed_rows:
        return ""

    num_cols = max(len(r) for r in parsed_rows)
    alignments = _parse_tabular_alignments(col_spec)
    while len(alignments) < num_cols:
        alignments.append(":---")
    alignments = alignments[:num_cols]

    def _format_row(cells: list[str]) -> str:
        padded = cells + [""] * (num_cols - len(cells))
        return "| " + " | ".join(padded[:num_cols]) + " |"

    md_lines = [
        _format_row(parsed_rows[0]),
        "| " + " | ".join(alignments) + " |",
    ]
    for row in parsed_rows[1:]:
        md_lines.append(_format_row(row))

    table_md = "\n".join(md_lines)
    if caption_raw:
        caption_clean = escape_mdx_prose(clean_tex_plain_text(caption_raw))
        if caption_clean:
            table_md = f"{table_md}\n\n*Table: {caption_clean}*"
    return table_md


def _convert_latex_lists(text: str, footnotes: list[str]) -> str:
    list_re = re.compile(
        r"\\begin\{(itemize|enumerate)\}(?:\[[^\]]*\])?((?:(?!\\begin\{(?:itemize|enumerate)\}).)*?)\\end\{\1\}",
        re.DOTALL,
    )

    def _replace_list(match: re.Match[str]) -> str:
        kind = match.group(1)
        inner = match.group(2)
        items = re.split(r"\\item(?:\[([^\]]*)\])?(?![A-Za-z])", inner)
        # re.split with one capture group yields [preamble, opt1, text1, opt2, text2, ...]
        lines: list[str] = []
        idx = 1
        counter = 1
        while idx + 1 < len(items):
            opt_label = items[idx]
            item_body = items[idx + 1].strip()
            idx += 2
            if not item_body:
                continue
            prefix = f"{counter}." if kind == "enumerate" else "-"
            counter += 1
            body_lines = item_body.split("\n")
            first = _convert_inline_tex(body_lines[0].strip(), footnotes)
            if opt_label:
                first = f"**{_convert_inline_tex(opt_label.strip(), footnotes)}** {first}"
            lines.append(f"{prefix} {first}")
            for cont in body_lines[1:]:
                if cont.strip():
                    lines.append(f"  {cont.rstrip()}")
        return "\n\n" + "\n".join(lines) + "\n\n"

    for _ in range(10):
        updated = list_re.sub(_replace_list, text)
        if updated == text:
            break
        text = updated
    return text


def _convert_inline_tex(text: str, footnotes: list[str]) -> str:
    # Strip structural / layout commands with no Markdown equivalent
    for cmd in ("label", "vspace", "hspace", "setlength", "pagestyle", "thispagestyle", "bibliographystyle", "bibliography"):
        text = strip_command_with_braced_arg(text, cmd)
    text = re.sub(
        r"\\(?:maketitle|tableofcontents|listoffigures|listoftables|newpage|clearpage|pagebreak|"
        r"noindent|centering|raggedright|raggedleft|medskip|bigskip|smallskip|hfill|vfill|quad|qquad)(?![A-Za-z])",
        "",
        text,
    )

    # Footnotes -> GFM [^n]
    def _add_footnote(arg: str, _opt: Optional[str]) -> str:
        converted = _convert_inline_tex(arg, footnotes)
        footnotes.append(converted)
        return f"[^{len(footnotes)}]"

    text = replace_command_with_arg(text, "footnote", _add_footnote)

    # Links: \href{url}{label} and \url{url}
    href_re = re.compile(r"\\href(?![A-Za-z])")
    out: list[str] = []
    pos = 0
    while True:
        m = href_re.search(text, pos)
        if not m:
            out.append(text[pos:])
            break
        url_arg = parse_braced_arg(text, m.end())
        if not url_arg:
            out.append(text[pos : m.end()])
            pos = m.end()
            continue
        label_arg = parse_braced_arg(text, url_arg[1])
        if not label_arg:
            out.append(text[pos : m.end()])
            pos = m.end()
            continue
        out.append(text[pos : m.start()])
        out.append(f"[{_convert_inline_tex(label_arg[0], footnotes)}]({url_arg[0].strip()})")
        pos = label_arg[1]
    text = "".join(out)

    text = replace_command_with_arg(
        text, "url", lambda arg, _opt: f"[{arg.strip()}]({arg.strip()})"
    )

    # Inline formatting (iterated to handle nesting like \textbf{\emph{...}})
    for _ in range(4):
        prev = text
        text = replace_command_with_arg(text, "textbf", lambda arg, _opt: f"**{arg}**")
        text = replace_command_with_arg(text, "textit", lambda arg, _opt: f"*{arg}*")
        text = replace_command_with_arg(text, "emph", lambda arg, _opt: f"*{arg}*")
        text = replace_command_with_arg(text, "texttt", lambda arg, _opt: f"`{arg}`")
        text = replace_command_with_arg(text, "textsc", lambda arg, _opt: arg)
        text = replace_command_with_arg(text, "textrm", lambda arg, _opt: arg)
        text = replace_command_with_arg(text, "text", lambda arg, _opt: arg)
        if text == prev:
            break

    # Citations and cross-references
    for cite_cmd in ("cite", "citep", "citet"):
        text = replace_command_with_arg(
            text, cite_cmd, lambda arg, _opt: f"[{arg.strip()}]", allow_optional=True
        )
    text = replace_command_with_arg(text, "eqref", lambda arg, _opt: f"({arg.strip()})")
    text = replace_command_with_arg(text, "ref", lambda arg, _opt: arg.strip())

    # Protect inline code spans before typography replacements (-- / --- / quotes)
    inline_codes: dict[str, str] = {}

    def _stash_code(m: re.Match[str]) -> str:
        key = f"INGESTICODE{len(inline_codes)}END"
        inline_codes[key] = m.group(0)
        return key

    text = re.sub(r"`[^`\n]+`", _stash_code, text)

    # Paragraph break & TeX typography
    text = re.sub(r"\\par(?![A-Za-z])", "\n\n", text)
    text = re.sub(r"\\\\(?:\[[^\]]*\])?", "\n", text)
    text = text.replace("``", '"').replace("''", '"')
    text = text.replace("---", "\u2014").replace("--", "\u2013")
    text = text.replace("~", " ")
    text = re.sub(r"\\([%&_#$])", r"\1", text)
    text = re.sub(r"\\[,;:!]", " ", text)

    for key, val in inline_codes.items():
        text = text.replace(key, val)
    return text


def ingest_tex(
    input_path: Path,
    slug: str,
    figures_dir: Path,
    *,
    title: Optional[str] = None,
    subtitle: Optional[str] = None,
    tags: Optional[list[str]] = None,
    summary: Optional[str] = None,
    date: Optional[str] = None,
    repo_url: Optional[str] = None,
    pdf_url: Optional[str] = None,
    publish: bool = False,
    no_pandoc: bool = False,
) -> tuple[IngestMetadata, str, list[FigureAsset], bool]:
    raw_tex = input_path.read_text(encoding="utf-8")
    stripped_tex = strip_tex_comments(raw_tex)
    tex_meta, _preamble, body = extract_tex_metadata_and_body(stripped_tex)

    body_with_fig_tokens, figures, figure_placeholders = extract_tex_figures(
        body=body,
        tex_dir=input_path.parent,
        slug=slug,
        figures_dir=figures_dir,
        graphics_paths=tex_meta["graphics_paths"],
    )

    used_pandoc = False
    converted_md: Optional[str] = None
    if not no_pandoc:
        pandoc_bin = shutil.which("pandoc")
        if pandoc_bin:
            converted_md = _convert_tex_with_pandoc(body_with_fig_tokens, pandoc_bin)
            if converted_md is not None:
                used_pandoc = True

    if converted_md is None:
        converted_md = convert_tex_pure_python(body_with_fig_tokens)

    # Restore `<Figure ... />` JSX tags on their own blank-line-padded blocks
    for token, fig_jsx in figure_placeholders.items():
        converted_md = converted_md.replace(token, f"\n\n{fig_jsx}\n\n")

    final_title = (title or tex_meta["title"] or slug_to_title(slug)).strip()
    inferred_subtitle = tex_meta["subtitle"]
    if not inferred_subtitle and tex_meta["author"]:
        inferred_subtitle = f"Technical report by {tex_meta['author']}"
    final_subtitle = (
        subtitle
        or inferred_subtitle
        or ""
    )

    inferred_summary = _drop_latex(tex_meta["abstract"] or "")
    if not inferred_summary:
        inferred_summary = _markdown_to_plain_summary(converted_md)
    final_summary = truncate_summary(
        summary
        or inferred_summary
        or f"Quantitative research report ingested from {input_path.name}."
    )

    final_tags = tags or tex_meta["keywords"] or ["quantitative-research", "latex"]
    final_date = (
        validate_iso_date(date)
        if date
        else (tex_meta["date"] or datetime.date.today().isoformat())
    )

    meta = IngestMetadata(
        title=final_title,
        subtitle=final_subtitle,
        date=final_date,
        tags=final_tags,
        summary=final_summary,
        repo_url=repo_url,
        pdf_url=pdf_url,
        status="published" if publish else "draft",
    )
    return meta, converted_md, figures, used_pandoc


# ---------------------------------------------------------------------------
# High-level orchestration & CLI entrypoint
# ---------------------------------------------------------------------------


def default_project_root() -> Path:
    return Path(__file__).resolve().parent.parent


def ingest_file(
    input_path: Path,
    slug: str,
    *,
    project_root: Optional[Path] = None,
    title: Optional[str] = None,
    subtitle: Optional[str] = None,
    tags: Optional[list[str]] = None,
    summary: Optional[str] = None,
    date: Optional[str] = None,
    repo_url: Optional[str] = None,
    pdf_url: Optional[str] = None,
    publish: bool = False,
    no_pandoc: bool = False,
    theme: Optional[str] = None,
    force: bool = False,
) -> IngestResult:
    resolved_input = Path(input_path).resolve()
    if not resolved_input.is_file():
        raise FileNotFoundError(f"Input file not found: {resolved_input}")

    valid_slug = validate_slug(slug)
    root = Path(project_root).resolve() if project_root else default_project_root()
    articles_dir = root / "src" / "content" / "articles"
    figures_dir = root / "public" / "figures" / valid_slug
    mdx_path = articles_dir / f"{valid_slug}.mdx"
    if mdx_path.exists() and not force:
        raise FileExistsError(f"{mdx_path} already exists. Pass --force to replace it.")
    if theme is not None and theme not in load_theme_ids():
        raise ValueError(f"Unknown theme {theme!r}. Choose one of: {', '.join(load_theme_ids())}.")

    validated_repo = validate_url(repo_url, "--repo-url") if repo_url else None
    validated_pdf = validate_url(pdf_url, "--pdf-url") if pdf_url else None
    validated_date = validate_iso_date(date) if date else None

    suffix = resolved_input.suffix.lower()
    if suffix == ".ipynb":
        meta, body, figures = ingest_ipynb(
            resolved_input,
            valid_slug,
            figures_dir,
            title=title,
            subtitle=subtitle,
            tags=tags,
            summary=summary,
            date=validated_date,
            repo_url=validated_repo,
            pdf_url=validated_pdf,
            publish=publish,
        )
        used_pandoc = False
    elif suffix == ".tex":
        meta, body, figures, used_pandoc = ingest_tex(
            resolved_input,
            valid_slug,
            figures_dir,
            title=title,
            subtitle=subtitle,
            tags=tags,
            summary=summary,
            date=validated_date,
            repo_url=validated_repo,
            pdf_url=validated_pdf,
            publish=publish,
            no_pandoc=no_pandoc,
        )
    else:
        raise ValueError(
            f"Unsupported input extension {suffix!r}. Expected '.ipynb' or '.tex'."
        )

    meta.theme = theme
    mdx_content = assemble_mdx(meta, body, has_figures=bool(figures))
    articles_dir.mkdir(parents=True, exist_ok=True)
    mdx_path.write_text(mdx_content, encoding="utf-8", newline="\n")

    return IngestResult(
        mdx_path=mdx_path,
        mdx_content=mdx_content,
        figures=figures,
        metadata=meta,
        used_pandoc=used_pandoc,
    )


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ingest.py",
        description="Convert Jupyter notebooks (.ipynb) and LaTeX reports (.tex) into Astro MDX articles.",
    )
    parser.add_argument("input_path", help="Path to the source .ipynb or .tex file.")
    parser.add_argument(
        "--theme", required=True, choices=load_theme_ids(), help="Theme id from src/themes.json."
    )
    parser.add_argument("--slug", default=None, help="URL slug (defaults to the file name).")
    parser.add_argument("--title", default=None, help="Override article title.")
    parser.add_argument("--subtitle", default=None, help="Override article subtitle.")
    parser.add_argument(
        "--tags",
        default=None,
        help='Comma-separated list of tags (e.g. "Monte Carlo,SDE,Variance Reduction").',
    )
    parser.add_argument("--summary", default=None, help="Override article summary.")
    parser.add_argument("--date", default=None, help="Publication date in YYYY-MM-DD format.")
    parser.add_argument("--repo-url", default=None, help="Optional GitHub/source repository URL.")
    parser.add_argument("--pdf-url", default=None, help="Optional downloadable PDF URL.")
    parser.add_argument(
        "--publish",
        action="store_true",
        help='Emit status: "published" instead of default status: "draft".',
    )
    parser.add_argument(
        "--force", action="store_true", help="Replace an existing article with the same slug."
    )
    parser.add_argument(
        "--project-root",
        default=None,
        help="Target project root directory (defaults to repository root).",
    )
    parser.add_argument(
        "--no-pandoc",
        action="store_true",
        help="Disable pandoc and force the pure-Python LaTeX converter.",
    )
    return parser


def main(argv: Optional[list[str]] = None) -> int:
    parser = build_arg_parser()
    args = parser.parse_args(argv)
    try:
        result = ingest_file(
            input_path=Path(args.input_path),
            slug=args.slug or slug_from_filename(Path(args.input_path)),
            project_root=Path(args.project_root) if args.project_root else None,
            title=args.title,
            subtitle=args.subtitle,
            tags=parse_tags(args.tags) or None,
            summary=args.summary,
            date=args.date,
            repo_url=args.repo_url,
            pdf_url=args.pdf_url,
            publish=args.publish,
            no_pandoc=args.no_pandoc,
            theme=args.theme,
            force=args.force,
        )
    except Exception as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    engine = "pandoc+postprocess" if result.used_pandoc else "pure-python"
    print(
        f"Ingested {args.input_path} -> {result.mdx_path} "
        f"({len(result.figures)} figure(s), status={result.metadata.status}, engine={engine})"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
