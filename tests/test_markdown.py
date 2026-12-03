from pathlib import Path

from clearance.ingest.markdown import iter_markdown_docs, parse_markdown_file


def make_handbook(root: Path, files: dict[str, str]) -> Path:
    for repo_path, content in files.items():
        path = root / repo_path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
    return root


def page(title: str, body: str, extra_front_matter: str = "") -> str:
    return f'---\ntitle: "{title}"\n{extra_front_matter}---\n{body}'


EXPENSES_BODY = """
## Travel

{{% details summary="Per diem rules" %}}
Up to $50 per day.<br>Receipts required.
{{% /details %}}

{{% panel header="**Important Notes**" header-bg="warning" %}}
Submit within 30 days.
{{% /panel %}}

{{% alert color="info" %}}
Ask in #finance.
{{% /alert %}}

Status: {{< label name="Visibility: Audit" color="#E24329" >}}

{{< youtube "abc123" >}}
{{% include "includes/finance/expenses-nav.md" %}}
{{% include "includes/finance/policy.md" %}}

<details><summary>Exceptions</summary>Ask your <i>manager</i>.</details>
<!-- TODO: link the form -->
Questions: <https://example.com/help>
"""


def test_handbook_page_parses_into_clean_text_with_a_clickable_url(
    tmp_path: Path,
) -> None:
    handbook = make_handbook(
        tmp_path,
        {
            "content/handbook/finance/expenses.md": page("Expenses", EXPENSES_BODY),
            "assets/includes/finance/policy.md": "Policy text.\n",
            "assets/includes/finance/expenses-nav.md": "[Back to Finance](/handbook/finance/)\n",
        },
    )

    doc = parse_markdown_file(
        handbook / "content/handbook/finance/expenses.md", handbook
    )

    assert doc is not None
    assert doc.title == "Expenses"
    assert doc.url == "https://handbook.gitlab.com/handbook/finance/expenses/"
    assert (doc.department, doc.access_level, doc.source_type) == (
        "finance",
        "finance",
        "handbook",
    )
    assert doc.repo_path == "content/handbook/finance/expenses.md"
    assert doc.page_at(0) is None
    assert doc.text == (
        "## Travel\n\n"
        "**Per diem rules**\nUp to $50 per day.\nReceipts required.\n\n"
        "**Important Notes**\nSubmit within 30 days.\n\n"
        "Ask in #finance.\n\n"
        "Status: Visibility: Audit\n\n"
        "Policy text.\n\n"
        "Exceptions\nAsk your manager.\n\n"
        "Questions: <https://example.com/help>"
    )


def test_corpus_walk_keeps_published_pages_and_skips_the_rest(tmp_path: Path) -> None:
    handbook = make_handbook(
        tmp_path,
        {
            "content/handbook/finance/_index.md": page("Finance", "Finance home."),
            "content/handbook/people-group/Paid-Time-Off.md": page(
                "PTO", "Take time off."
            ),
            "content/handbook/legal/ai-terms.md": "---\nTitle: AI Terms\n---\nCurrent terms.",
            "content/handbook/legal/ai-terms-v1.md": page("AI Terms v1", "Old terms."),
            "content/handbook/legal/ai-terms-v2.md": page(
                "AI Terms v2", "Older terms."
            ),
            "content/handbook/engineering/on-call.md": page(
                "On-Call", "This page has moved.", 'redirect_to: "/handbook/oncall/"\n'
            ),
            "content/handbook/legal/readmes/template.md": page(
                "[NAME] README", "## About Me", "draft: true\n"
            ),
            "content/handbook/finance/readmes/someone.md": page(
                "Someone's README", '{{% include-readme username="someone" %}}'
            ),
            "content/handbook/marketing/brand.md": page("Brand", "Brand guide.\r\n"),
        },
    )

    docs = list(iter_markdown_docs(handbook))

    assert [(d.url, d.title, d.access_level) for d in docs] == [
        ("https://handbook.gitlab.com/handbook/finance/", "Finance", "finance"),
        ("https://handbook.gitlab.com/handbook/legal/ai-terms/", "AI Terms", "legal"),
        ("https://handbook.gitlab.com/handbook/marketing/brand/", "Brand", "marketing"),
        (
            "https://handbook.gitlab.com/handbook/people-group/paid-time-off/",
            "PTO",
            "people",
        ),
    ]
    assert [d.text for d in docs] == [
        "Finance home.",
        "Current terms.",
        "Brand guide.",
        "Take time off.",
    ]
