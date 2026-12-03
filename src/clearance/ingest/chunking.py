import re
import statistics
from bisect import bisect_right
from collections.abc import Iterator
from dataclasses import dataclass
from functools import cache

import tiktoken

from clearance.ingest.document import ParsedDoc

EMBEDDING_MODEL = "text-embedding-3-small"
FIXED_TOKENS = 512
FIXED_OVERLAP = 64
SECTION_MAX_TOKENS = 600
PIECE_TOKENS = 400
PATH_SEPARATOR = " > "

_HEADING = re.compile(r"^(#{2,3})\s+(.*?)\s*$")
_HEADING_ANCHOR = re.compile(r"\s*\{#[^}]*\}$")
_TABLE_DIVIDER = re.compile(r"^\|[\s:|-]+\|$")
_SENTENCE_END = re.compile(r"(?<=[.!?])\s+")


@dataclass(frozen=True)
class Chunk:
    strategy: str
    chunk_index: int
    # Exactly what gets embedded and stored. Heading chunks start with their breadcrumb.
    content: str
    token_count: int
    heading_path: str | None
    page: int | None


@dataclass(frozen=True)
class _Block:
    offset: int
    text: str
    is_table: bool = False


@dataclass(frozen=True)
class _Section:
    offset: int
    headings: tuple[str, ...]
    blocks: tuple[_Block, ...]


@cache
def _encoding() -> tiktoken.Encoding:
    return tiktoken.encoding_for_model(EMBEDDING_MODEL)


def count_tokens(text: str) -> int:
    return len(_encoding().encode(text))


def _clean_heading(raw: str) -> str:
    return _HEADING_ANCHOR.sub("", raw).strip("*_ ")


def _sections(text: str) -> list[_Section]:
    """Split text at ## and ### headings into sections of paragraph/table/code blocks."""
    sections: list[_Section] = []
    h2: str | None = None
    h3: str | None = None
    blocks: list[_Block] = []
    section_offset = 0
    # Lines of the block being built: (offset, line).
    pending: list[tuple[int, str]] = []
    pending_is_table = False
    in_fence = False

    def flush_block() -> None:
        nonlocal pending, pending_is_table
        if pending:
            body = "\n".join(line for _, line in pending).strip()
            if body:
                blocks.append(_Block(pending[0][0], body, pending_is_table))
        pending, pending_is_table = [], False

    def flush_section() -> None:
        nonlocal blocks
        flush_block()
        if blocks:
            headings = tuple(h for h in (h2, h3) if h)
            sections.append(_Section(section_offset, headings, tuple(blocks)))
        blocks = []

    offset = 0
    for line in text.split("\n"):
        line_offset, offset = offset, offset + len(line) + 1
        if line.lstrip().startswith("```"):
            in_fence = not in_fence
        heading = None if in_fence else _HEADING.match(line)
        if heading:
            flush_section()
            name = _clean_heading(heading.group(2))
            if len(heading.group(1)) == 2:
                h2, h3 = name, None
            else:
                h3 = name
            section_offset = line_offset
            continue
        is_table_line = not in_fence and line.startswith("|")
        if in_fence or line.lstrip().startswith("```"):
            pending.append((line_offset, line))
        elif not line.strip():
            flush_block()
        else:
            if pending and is_table_line != pending_is_table:
                flush_block()
            pending_is_table = is_table_line
            pending.append((line_offset, line))
    flush_section()
    return sections


def _hard_split(text: str, budget: int) -> list[str]:
    tokens = _encoding().encode(text)
    return [
        _encoding().decode(tokens[i : i + budget])
        for i in range(0, len(tokens), budget)
    ]


def _split_text(text: str, budget: int, separators: tuple[str, ...]) -> list[str]:
    """Pack text into pieces under budget, splitting on lines, then sentences, then tokens."""
    if count_tokens(text) <= budget:
        return [text]
    if not separators:
        return _hard_split(text, budget)
    separator, *rest = separators
    parts = (
        _SENTENCE_END.split(text) if separator == "sentence" else text.split(separator)
    )
    joiner = " " if separator == "sentence" else separator
    pieces: list[str] = []
    current = ""
    for part in parts:
        candidate = f"{current}{joiner}{part}" if current else part
        if count_tokens(candidate) <= budget:
            current = candidate
            continue
        if current:
            pieces.append(current)
        if count_tokens(part) <= budget:
            current = part
        else:
            pieces.extend(_split_text(part, budget, tuple(rest)))
            current = ""
    if current:
        pieces.append(current)
    return pieces


def _split_table(table: str, budget: int) -> list[str]:
    """Split an oversized table by rows, repeating the header in every piece."""
    lines = table.split("\n")
    header_size = 2 if len(lines) > 1 and _TABLE_DIVIDER.match(lines[1]) else 1
    header, rows = lines[:header_size], lines[header_size:]
    pieces: list[list[str]] = [[]]
    for row in rows:
        if pieces[-1] and count_tokens("\n".join([*header, *pieces[-1], row])) > budget:
            pieces.append([])
        pieces[-1].append(row)
    return ["\n".join([*header, *piece]) for piece in pieces if piece]


def _block_pieces(block: _Block, budget: int) -> list[str]:
    if block.is_table:
        return _split_table(block.text, budget)
    return _split_text(block.text, budget, ("\n", "sentence"))


def _pack(blocks: tuple[_Block, ...], budget: int) -> Iterator[tuple[int, str]]:
    """Greedily join blocks (or pieces of oversized ones) into chunks under budget."""
    current: list[str] = []
    current_offset = 0
    for block in blocks:
        for piece in _block_pieces(block, budget):
            candidate = "\n\n".join([*current, piece])
            if current and count_tokens(candidate) > budget:
                yield current_offset, "\n\n".join(current)
                current = []
            if not current:
                current_offset = block.offset
            current.append(piece)
    if current:
        yield current_offset, "\n\n".join(current)


def heading_chunks(doc: ParsedDoc) -> list[Chunk]:
    chunks: list[Chunk] = []
    for section in _sections(doc.text):
        heading_path = PATH_SEPARATOR.join(section.headings) or None
        prefix = PATH_SEPARATOR.join((doc.title, *section.headings)) + "\n"
        whole = "\n\n".join(block.text for block in section.blocks)
        if count_tokens(prefix + whole) <= SECTION_MAX_TOKENS:
            pieces = [(section.blocks[0].offset, whole)]
        else:
            pieces = list(_pack(section.blocks, PIECE_TOKENS - count_tokens(prefix)))
        for offset, text in pieces:
            content = prefix + text
            chunks.append(
                Chunk(
                    strategy="heading",
                    chunk_index=len(chunks),
                    content=content,
                    token_count=count_tokens(content),
                    heading_path=heading_path,
                    page=doc.page_at(offset),
                )
            )
    return chunks


def fixed_chunks(doc: ParsedDoc) -> list[Chunk]:
    tokens = _encoding().encode(doc.text)
    _, token_offsets = _encoding().decode_with_offsets(tokens)
    # Fixed chunks ignore structure but still record the heading they start under,
    # so eval labels (url + heading_path) work for both strategies.
    sections = _sections(doc.text)
    section_offsets = [section.offset for section in sections]
    chunks: list[Chunk] = []
    start = 0
    while start < len(tokens):
        window = tokens[start : start + FIXED_TOKENS]
        char_offset = token_offsets[start]
        section_index = bisect_right(section_offsets, char_offset) - 1
        headings = sections[section_index].headings if section_index >= 0 else ()
        chunks.append(
            Chunk(
                strategy="fixed",
                chunk_index=len(chunks),
                content=_encoding().decode(window),
                token_count=len(window),
                heading_path=PATH_SEPARATOR.join(headings) or None,
                page=doc.page_at(char_offset),
            )
        )
        if start + FIXED_TOKENS >= len(tokens):
            break
        start += FIXED_TOKENS - FIXED_OVERLAP
    return chunks


CHUNKERS = {"fixed": fixed_chunks, "heading": heading_chunks}


if __name__ == "__main__":
    # Corpus stats: uv run python -m clearance.ingest.chunking
    from clearance.ingest.markdown import HANDBOOK_DIR, iter_markdown_docs
    from clearance.ingest.pdf import PDF_DIR, parse_pdf

    corpora = {
        "handbook": list(iter_markdown_docs(HANDBOOK_DIR)),
        "10-K": [parse_pdf(PDF_DIR / "gitlab-10k-fy2026.pdf")],
    }
    for corpus, docs in corpora.items():
        for strategy, chunker in CHUNKERS.items():
            sizes = [chunk.token_count for doc in docs for chunk in chunker(doc)]
            print(
                f"{corpus:9} {strategy:8} chunks={len(sizes):5} "
                f"avg={statistics.mean(sizes):4.0f} median={statistics.median(sizes):4.0f} "
                f"min={min(sizes):3} max={max(sizes):4}"
            )
