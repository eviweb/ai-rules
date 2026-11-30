from __future__ import annotations

from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
DOCS_RULE = REPO_ROOT / "rules" / "docs.md"
DOCS_RULE_BUDGET_BYTES = 2 * 1024


def test_docs_rule_stays_small_since_reading_version_or_the_readme_loads_it() -> None:
    assert len(DOCS_RULE.read_bytes()) <= DOCS_RULE_BUDGET_BYTES


def test_docs_rule_keeps_the_doc_sync_duties() -> None:
    text = DOCS_RULE.read_text()

    assert "## Keep docs in sync with the code" in text
    assert "**in the same commit**" in text
    assert "`TODO.md` must reflect the current state of the work" in text
    assert "must read its version from the `VERSION` file" in text


def test_docs_rule_leaves_project_setup_to_the_starting_skill() -> None:
    text = DOCS_RULE.read_text()

    assert "`ai-rules-starting-a-project`" in text
    for setup_only in ("## TODO.md structure", "## Private directory", "## Community / open source", "```gitignore"):
        assert setup_only not in text
