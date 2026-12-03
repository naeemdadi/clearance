import itertools

from tiktoken import encoding_for_model

from clearance.ingest.chunking import (
    EMBEDDING_MODEL,
    FIXED_OVERLAP,
    FIXED_TOKENS,
    PIECE_TOKENS,
    SECTION_MAX_TOKENS,
    count_tokens,
    fixed_chunks,
    heading_chunks,
)
from clearance.ingest.document import ParsedDoc, doc_from_pages


def handbook_doc(title: str, text: str) -> ParsedDoc:
    return ParsedDoc(
        title=title,
        url="https://handbook.gitlab.com/handbook/finance/expenses/",
        department="finance",
        access_level="finance",
        source_type="handbook",
        repo_path="content/handbook/finance/expenses.md",
        text=text,
    )


PARAGRAPHS = [
    f"Paragraph {i}. " + ("This rule applies to every trip. " * 12).strip()
    for i in range(8)
]
SMALL_TABLE = "| Country | Rate |\n| --- | --- |\n| Germany | 40 |"
RATE_HEADER = "| Country | Daily rate in USD |\n| --- | --- |"
RATE_ROWS = [f"| Country number {i} | {i * 7} |" for i in range(150)]

EXPENSES = f"""Intro paragraph about expenses.

## Travel {{#travel}}

Book through Navan.

### **Per diem**

Up to $50 per day.

```bash
## not a heading
echo hi
```

## Long policy

{"\n\n".join(PARAGRAPHS)}

{SMALL_TABLE}

## Rates

{RATE_HEADER}
{"\n".join(RATE_ROWS)}
"""


def test_heading_chunks_follow_the_page_outline_and_never_split_a_table() -> None:
    chunks = heading_chunks(handbook_doc("Expenses", EXPENSES))

    assert [c.chunk_index for c in chunks] == list(range(len(chunks)))
    assert list(dict.fromkeys(c.heading_path for c in chunks)) == [
        None,
        "Travel",
        "Travel > Per diem",
        "Long policy",
        "Rates",
    ]
    assert all(c.strategy == "heading" and c.page is None for c in chunks)
    assert all(c.token_count == count_tokens(c.content) for c in chunks)
    assert all(c.token_count <= SECTION_MAX_TOKENS for c in chunks)

    # Short sections stay whole, behind a breadcrumb; the fenced "##" is not a heading.
    assert chunks[0].content == "Expenses\nIntro paragraph about expenses."
    assert chunks[2].content == (
        "Expenses > Travel > Per diem\n"
        "Up to $50 per day.\n\n```bash\n## not a heading\necho hi\n```"
    )

    long_policy = [c for c in chunks if c.heading_path == "Long policy"]
    assert len(long_policy) > 1
    assert all(c.token_count <= PIECE_TOKENS for c in long_policy)
    for paragraph in PARAGRAPHS:
        assert sum(paragraph in c.content for c in long_policy) == 1
    assert sum(SMALL_TABLE in c.content for c in long_policy) == 1

    rates = [c for c in chunks if c.heading_path == "Rates"]
    assert len(rates) > 1
    bodies = [c.content.removeprefix("Expenses > Rates\n") for c in rates]
    assert all(body.startswith(RATE_HEADER + "\n") for body in bodies)
    assert [row for body in bodies for row in body.split("\n")[2:]] == RATE_ROWS


def test_pdf_chunks_from_both_strategies_cite_the_page_and_section_they_start_in() -> (
    None
):
    doc = doc_from_pages(
        title="Annual Report",
        url="https://example.com/annual-report.pdf",
        department="finance",
        repo_path="pdfs/annual-report.pdf",
        pages=[
            (1, "## Item 1. Business\n\n" + "growth " * 700),
            (2, "## Item 7. MD&A\n\n" + "revenue " * 700),
        ],
    )
    section_on_page = {1: "Item 1. Business", 2: "Item 7. MD&A"}

    heading = heading_chunks(doc)
    assert [c.page for c in heading] == sorted(c.page for c in heading)
    assert {c.page for c in heading} == {1, 2}
    for chunk in heading:
        assert chunk.heading_path == section_on_page[chunk.page]
        assert chunk.content.startswith(f"Annual Report > {chunk.heading_path}\n")
        # A section over the limit with no paragraphs or sentences falls back to token splits.
        assert chunk.token_count <= PIECE_TOKENS

    fixed = fixed_chunks(doc)
    assert len(fixed) > 2
    assert all(c.strategy == "fixed" for c in fixed)
    assert all(c.token_count == FIXED_TOKENS for c in fixed[:-1])
    assert {c.page for c in fixed} == {1, 2}
    for chunk in fixed:
        assert chunk.heading_path == section_on_page[chunk.page]
    encoding = encoding_for_model(EMBEDDING_MODEL)
    for previous, current in itertools.pairwise(fixed):
        overlap = encoding.encode(previous.content)[-FIXED_OVERLAP:]
        assert encoding.encode(current.content)[:FIXED_OVERLAP] == overlap
    assert fixed[-1].content.endswith("revenue")
