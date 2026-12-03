from clearance.ingest.document import doc_from_pages


def test_pdf_pages_join_into_one_text_that_still_knows_each_offsets_page() -> None:
    doc = doc_from_pages(
        title="Annual Report",
        url="https://example.com/annual-report.pdf",
        department="finance",
        repo_path="pdfs/annual-report.pdf",
        pages=[
            (1, "  "),
            (2, "Dear stockholders."),
            (3, "## Item 7\n\nRevenue grew 26%."),
        ],
    )

    assert doc.text == "Dear stockholders.\n\n## Item 7\n\nRevenue grew 26%."
    assert (doc.source_type, doc.access_level) == ("pdf", "finance")
    # Page 1 had no text, so the document starts on page 2.
    assert doc.page_at(0) == 2
    assert doc.page_at(doc.text.index("stockholders")) == 2
    assert doc.page_at(doc.text.index("## Item 7")) == 3
    assert doc.page_at(doc.text.index("Revenue")) == 3
