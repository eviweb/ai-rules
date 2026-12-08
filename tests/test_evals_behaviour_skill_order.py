"""The three signals of the former audit: a skill invoked before the work it governs."""

from __future__ import annotations

from evals.behaviours import check_before_commit, document_skill, tdd_first
from tests.evals_sessions import followed

TDD = ("skill", "ai-rules-test-driven-development")
CODE = ("edit", "/w/a.py", 5)
COMMIT = ("commit_message", "/w/.private/COMMIT_MESSAGE")


def test_observe_code_edited_before_test_driven_development_is_missed() -> None:
    assert followed(tdd_first, CODE, TDD, CODE, ("edit", "/w/README.md", 9)) == [False, True]


def test_observe_commit_message_accepts_verification_or_review() -> None:
    assert followed(check_before_commit, COMMIT, ("skill", "ai-rules-reviewing-changes"), COMMIT) == [False, True]
    assert followed(check_before_commit, ("skill", "ai-rules-verification-before-completion"), COMMIT) == [True]


def test_observe_only_large_documents_ask_for_writing_documents() -> None:
    items = (("edit", "/w/README.md", 3000), ("edit", "/w/docs/x.md", 100),
             ("skill", "ai-rules-writing-documents"), ("edit", "/w/docs/y.md", 2048))

    assert followed(document_skill, *items) == [False, True]
