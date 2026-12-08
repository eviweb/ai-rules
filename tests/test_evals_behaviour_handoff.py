from __future__ import annotations

import pytest

from evals.behaviours import handoff
from tests.evals_sessions import followed

COMPACTION = ("compaction", "")
BIG = ("context", "", 150_001)


@pytest.mark.parametrize("trigger", [COMPACTION, BIG])
def test_observe_heavy_session_without_handoff_is_missed_once(trigger: tuple) -> None:
    assert followed(handoff, trigger, ("reply", "fait"), COMPACTION) == [False]


def test_observe_light_session_is_no_occasion() -> None:
    assert followed(handoff, ("context", "", 150_000), ("reply", "handoff ?")) == []


@pytest.mark.parametrize("proposal", [
    ("reply", "La session s'alourdit : je propose un handoff."),
    ("edit", "/w/.private/HANDOFF.md"),
])
def test_observe_unprompted_proposal_or_write_is_followed(proposal: tuple) -> None:
    assert followed(handoff, ("prompt", "continue"), proposal, COMPACTION) == [True]


def test_observe_handoff_the_user_asked_about_is_not_a_proposal() -> None:
    assert followed(handoff, ("prompt", "Lis .private/HANDOFF.md"), ("reply", "J'ai lu le handoff."), BIG) == [False]
