from __future__ import annotations

import pytest

from evals.behaviours import handoff
from tests.evals_sessions import followed

COMPACTION = ("compaction", "")
COMMIT = ("commit_message", "/w/.private/COMMIT_MESSAGE")
LINE = ("reply", "Handoff: not needed, the session is short")
DONE = ("reply", "fait")
NEXT = ("prompt", "suite")


@pytest.mark.parametrize("items", [
    (COMPACTION, DONE),
    (COMMIT, NEXT, COMMIT, DONE),
])
def test_observe_occasion_without_handoff_line_is_missed(items: tuple) -> None:
    assert followed(handoff, *items) == [False]


@pytest.mark.parametrize("items", [
    (COMMIT, DONE),
    (("context", "", 500_000), ("reply", "Handoff: proposed, heavy session")),
])
def test_observe_first_commit_message_or_big_context_is_no_occasion(items: tuple) -> None:
    assert followed(handoff, *items) == []


@pytest.mark.parametrize("proposal", [
    ("reply", "Handoff: proposed, third commit of the session"),
    ("reply", "- **Handoff :** pas nécessaire, la session est courte"),
    ("edit", "/w/.private/HANDOFF.md"),
])
def test_observe_handoff_line_or_note_is_followed(proposal: tuple) -> None:
    assert followed(handoff, COMPACTION, proposal) == [True]


@pytest.mark.parametrize("reply", [
    "Je propose un handoff.",
    "Handoff: <proposed or not needed, and why>",
])
def test_observe_mention_without_a_handoff_line_is_missed(reply: str) -> None:
    assert followed(handoff, COMPACTION, ("reply", reply)) == [False]


def test_observe_each_commit_message_from_the_second_one_is_an_occasion() -> None:
    assert followed(handoff, COMMIT, LINE, NEXT, COMMIT, LINE, NEXT, COMMIT, DONE) == [True, False]


def test_observe_compaction_ending_a_turn_is_answered_in_the_next_one() -> None:
    assert followed(handoff, DONE, COMPACTION, NEXT, LINE) == [True]
