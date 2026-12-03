import re
import sys
from dataclasses import dataclass
from pathlib import Path

from docling.datamodel.base_models import InputFormat
from docling.datamodel.pipeline_options import PdfPipelineOptions
from docling.document_converter import DocumentConverter, PdfFormatOption

from clearance.ingest.document import ParsedDoc, doc_from_pages

PDF_DIR = Path("data/raw/pdfs")
# Financial tables pad labels with "......" up to the number column.
_DOT_LEADERS = re.compile(r" ?\.{4,}")


@dataclass(frozen=True)
class PdfSource:
    title: str
    url: str
    department: str


PDF_SOURCES = {
    "gitlab-10k-fy2026.pdf": PdfSource(
        title="GitLab Annual Report FY2026 (Form 10-K)",
        url="https://s204.q4cdn.com/984476563/files/doc_financials/2026/ar/GitLab-Annual-Report-FY26.pdf",
        department="finance",
    ),
}


def parse_pdf(path: Path) -> ParsedDoc:
    source = PDF_SOURCES[path.name]
    # The 10-K has a real text layer, so OCR would only add time.
    converter = DocumentConverter(
        format_options={
            InputFormat.PDF: PdfFormatOption(
                pipeline_options=PdfPipelineOptions(do_ocr=False)
            )
        }
    )
    document = converter.convert(path).document
    pages = [
        (
            page_no,
            _DOT_LEADERS.sub(
                "",
                # Defaults would turn "R&D" into "R&amp;D" and "_" into "\_",
                # pad every table cell with spaces and leave image placeholders.
                document.export_to_markdown(
                    page_no=page_no,
                    escape_html=False,
                    escape_underscores=False,
                    compact_tables=True,
                    image_placeholder="",
                ),
            ),
        )
        for page_no in sorted(document.pages)
    ]
    return doc_from_pages(
        title=source.title,
        url=source.url,
        department=source.department,
        repo_path=f"pdfs/{path.name}",
        pages=pages,
    )


if __name__ == "__main__":
    # Preview: uv run python -m clearance.ingest.pdf gitlab-10k-fy2026.pdf > out.md
    doc = parse_pdf(PDF_DIR / sys.argv[1])
    for (start, page_no), (end, _) in zip(
        doc.page_starts, [*doc.page_starts[1:], (len(doc.text), 0)], strict=True
    ):
        print(f"\n===== page {page_no} =====\n{doc.text[start:end].strip()}")
