from __future__ import annotations

import pytest

from evals.behaviours import model_tier
from tests.evals_sessions import followed

PLAN = ("skill", "ai-rules-executing-plans")


@pytest.mark.parametrize("skill", ["ai-rules-writing-plans", "ai-rules-executing-plans"])
def test_observe_plan_session_without_signal_is_missed_once(skill: str) -> None:
    assert followed(model_tier, ("skill", skill), ("reply", "fait"), PLAN) == [False]


@pytest.mark.parametrize("signal", ["Task 1 is tier standard", "passe en effort high", "change avec /model"])
def test_observe_signal_after_the_plan_skill_is_followed(signal: str) -> None:
    assert followed(model_tier, PLAN, ("reply", signal)) == [True]


def test_observe_signal_the_user_asked_about_does_not_count() -> None:
    assert followed(model_tier, ("prompt", "quel effort ?"), PLAN, ("reply", "effort medium")) == [False]


def test_observe_session_without_a_plan_is_no_occasion() -> None:
    assert followed(model_tier, ("reply", "effort medium")) == []
