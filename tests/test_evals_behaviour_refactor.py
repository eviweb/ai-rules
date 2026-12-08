from __future__ import annotations

import pytest

from evals.behaviours import refactor
from tests.evals_sessions import followed, session

CODE = ("edit", "/w/src/a.py")
COMMIT = ("commit_message", "/w/.private/COMMIT_MESSAGE")


@pytest.mark.parametrize("report", [
    "Refactor: none, the diff is three lines",
    "Refactor : rien, le diff est minimal",
    "Vert.\n- **Refactor:** extracted `parse_line`",
    "`Refactor: renamed the fixture`",
    "Refactor: `parse` split in two",
])
def test_observe_refactor_line_before_the_commit_message_is_followed(report: str) -> None:
    assert followed(refactor, CODE, ("reply", report), COMMIT) == [True]


@pytest.mark.parametrize("reply", [
    "rien à refactoriser",
    "J'ai remanié le test",
    "I will write a Refactor: line after each green",
    "Refactor: <what changed after green>",
    "- `Refactor: <what changed after green>`",
    "refactor: extract the parser",
    "Refactor:",
])
def test_observe_mention_without_a_refactor_line_is_missed(reply: str) -> None:
    assert followed(refactor, CODE, ("reply", reply), COMMIT) == [False]


def test_observe_report_after_the_commit_message_in_the_same_turn_is_followed() -> None:
    assert followed(refactor, CODE, COMMIT, ("reply", "Refactor : rien à faire")) == [True]


def test_observe_commit_without_any_report_is_missed() -> None:
    observations = list(refactor.observe(session(("prompt", "ajoute l'option"), CODE, ("reply", "fait"), COMMIT)))

    assert [(o.followed, o.event.kind, o.prompt) for o in observations] == [(False, "commit_message", "ajoute l'option")]


def test_observe_report_of_a_previous_commit_does_not_count_for_the_next() -> None:
    assert followed(refactor, CODE, ("reply", "Refactor: none, one line"), COMMIT, ("prompt", "suite"), CODE, COMMIT) == [True, False]


@pytest.mark.parametrize(("items", "occasions"), [
    ((("edit", "/w/README.md"), COMMIT), 0),
    ((CODE,), 0),
    ((CODE, ("reply", "Refactor: none, one line"), COMMIT, ("prompt", "reformule"), COMMIT), 1),
])
def test_observe_no_occasion_without_code_since_the_last_commit_message(items: tuple, occasions: int) -> None:
    assert len(followed(refactor, *items)) == occasions
