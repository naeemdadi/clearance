import logging
import re
import sys
from collections.abc import Iterator
from pathlib import Path, PurePosixPath

import yaml

from clearance.ingest.document import DEPARTMENTS, ParsedDoc

log = logging.getLogger(__name__)

HANDBOOK_DIR = Path("data/raw/handbook")
HANDBOOK_BASE_URL = "https://handbook.gitlab.com"
MAX_INCLUDE_DEPTH = 3
WRAPPER_SHORTCODES = {"details", "panel", "alert", "note"}

_FRONT_MATTER = re.compile(r"\A---\n(.*?)\n---\n?", re.DOTALL)
_INCLUDE = re.compile(r'\{\{%\s*include\s+"([^"]+)"\s*%\}\}')
_SHORTCODE = re.compile(r"\{\{([<%])\s*(/?)([\w/-]+)(.*?)\s*[>%]\}\}", re.DOTALL)
_SHORTCODE_ARG = re.compile(r'([\w-]+)="([^"]*)"')
_HTML_COMMENT = re.compile(r"<!--.*?-->", re.DOTALL)
_HTML_LINE_BREAK = re.compile(r"<br\s*/?>|</summary>", re.IGNORECASE)
# Requires a tag name followed by whitespace, "/" or ">", so <https://...> autolinks survive.
_HTML_TAG = re.compile(r"</?[a-zA-Z][a-zA-Z0-9-]*(?:\s[^<>]*)?/?>")
_BLANK_LINES = re.compile(r"\n{3,}")
_VERSIONED = re.compile(r"-v\d+\.md$")


def handbook_url(repo_path: str) -> str:
    """Map `content/handbook/finance/expenses.md` to its published handbook URL."""
    parts = (
        PurePosixPath(repo_path.lower()).relative_to("content").with_suffix("").parts
    )
    if parts[-1] == "_index":
        parts = parts[:-1]
    return f"{HANDBOOK_BASE_URL}/{'/'.join(parts)}/"


def split_front_matter(raw: str) -> tuple[dict[str, object], str]:
    match = _FRONT_MATTER.match(raw)
    if not match:
        return {}, raw
    meta = yaml.safe_load(match.group(1)) or {}
    return {str(key).lower(): value for key, value in meta.items()}, raw[match.end() :]


def resolve_includes(text: str, assets_dir: Path, depth: int = 0) -> str:
    def inline(match: re.Match[str]) -> str:
        name = match.group(1)
        # Nav includes are link bars repeated across many pages: pure noise for retrieval.
        if name.endswith("-nav.md"):
            return ""
        path = assets_dir / name
        if depth >= MAX_INCLUDE_DEPTH or not path.is_file():
            log.warning("dropping unresolvable include %s", name)
            return ""
        return resolve_includes(path.read_text(encoding="utf-8"), assets_dir, depth + 1)

    return _INCLUDE.sub(inline, text)


def _replace_shortcode(match: re.Match[str]) -> str:
    is_closing, name, args = match.group(2), match.group(3), match.group(4)
    if is_closing:
        return ""
    attrs = dict(_SHORTCODE_ARG.findall(args))
    if name == "label":
        return attrs.get("name", "")
    if name in WRAPPER_SHORTCODES:
        heading = (attrs.get("summary") or attrs.get("header") or "").strip("* ")
        return f"**{heading}**" if heading else ""
    # Embeds and data-driven shortcodes render nothing we can index.
    return ""


def clean_markdown(body: str, assets_dir: Path) -> str:
    text = resolve_includes(body, assets_dir)
    text = _SHORTCODE.sub(_replace_shortcode, text)
    text = _HTML_COMMENT.sub("", text)
    text = _HTML_LINE_BREAK.sub("\n", text)
    text = _HTML_TAG.sub("", text)
    return _BLANK_LINES.sub("\n\n", text).strip()


def parse_markdown_file(path: Path, handbook_dir: Path) -> ParsedDoc | None:
    """Parse one handbook page, or return None for pages that publish no content."""
    repo_path = path.relative_to(handbook_dir).as_posix()
    raw = path.read_text(encoding="utf-8").replace("\r\n", "\n")
    meta, body = split_front_matter(raw)
    if meta.get("redirect_to") or meta.get("draft"):
        return None
    text = clean_markdown(body, handbook_dir / "assets")
    if not text:
        return None
    department = DEPARTMENTS[repo_path.split("/")[2]]
    return ParsedDoc(
        title=str(meta.get("title") or path.stem),
        url=handbook_url(repo_path),
        department=department,
        access_level=department,
        source_type="handbook",
        repo_path=repo_path,
        text=text,
    )


def iter_markdown_docs(handbook_dir: Path) -> Iterator[ParsedDoc]:
    for path in sorted((handbook_dir / "content" / "handbook").rglob("*.md")):
        # Legal keeps old contract versions next to the current one; index only the current.
        if (
            _VERSIONED.search(path.name)
            and path.with_name(_VERSIONED.sub(".md", path.name)).exists()
        ):
            continue
        doc = parse_markdown_file(path, handbook_dir)
        if doc is None:
            log.info("skipped %s", path.relative_to(handbook_dir))
            continue
        yield doc


if __name__ == "__main__":
    # Preview one page: uv run python -m clearance.ingest.markdown content/handbook/....md
    preview = parse_markdown_file(HANDBOOK_DIR / sys.argv[1], HANDBOOK_DIR)
    if preview is None:
        sys.exit("skipped: redirect, draft or empty page")
    print(f"{preview.title}\n{preview.url}\n{preview.access_level}\n\n{preview.text}")
