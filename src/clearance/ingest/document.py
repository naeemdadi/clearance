from bisect import bisect_right
from dataclasses import dataclass

# Handbook section folder -> department. Access level is the department name.
DEPARTMENTS = {
    "engineering": "engineering",
    "marketing": "marketing",
    "people-group": "people",
    "finance": "finance",
    "legal": "legal",
}

PAGE_SEPARATOR = "\n\n"


@dataclass(frozen=True)
class ParsedDoc:
    title: str
    url: str
    department: str
    access_level: str
    source_type: str
    repo_path: str
    text: str
    # (offset in text, page number) for each PDF page; empty for handbook pages.
    page_starts: tuple[tuple[int, int], ...] = ()

    def page_at(self, offset: int) -> int | None:
        if not self.page_starts:
            return None
        offsets = [start for start, _ in self.page_starts]
        index = max(bisect_right(offsets, offset) - 1, 0)
        return self.page_starts[index][1]


def doc_from_pages(
    *,
    title: str,
    url: str,
    department: str,
    repo_path: str,
    pages: list[tuple[int, str]],
) -> ParsedDoc:
    parts: list[str] = []
    page_starts: list[tuple[int, int]] = []
    offset = 0
    for page_no, markdown in pages:
        markdown = markdown.strip()
        if not markdown:
            continue
        page_starts.append((offset, page_no))
        parts.append(markdown)
        offset += len(markdown) + len(PAGE_SEPARATOR)
    return ParsedDoc(
        title=title,
        url=url,
        department=department,
        access_level=department,
        source_type="pdf",
        repo_path=repo_path,
        text=PAGE_SEPARATOR.join(parts),
        page_starts=tuple(page_starts),
    )
