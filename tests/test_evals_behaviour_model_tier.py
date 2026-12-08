from __future__ import annotations

import pytest

from evals.behaviours import model_tier
from tests.evals_sessions import followed

WRITING = ("skill", "ai-rules-writing-plans")
EXECUTING = ("skill", "ai-rules-executing-plans")
LINE = ("reply", "Model: deep = Opus 5.5, high; running Sonnet 5.5, medium — switch with /model")


@pytest.mark.parametrize("plan", [WRITING, EXECUTING])
def test_observe_plan_skill_without_a_model_line_is_missed(plan: tuple) -> None:
    assert followed(model_tier, plan, ("reply", "fait")) == [False]


@pytest.mark.parametrize("plan", [WRITING, EXECUTING])
def test_observe_model_line_after_the_plan_skill_is_followed(plan: tuple) -> None:
    assert followed(model_tier, plan, LINE) == [True]


def test_observe_talk_about_tiers_without_the_line_is_missed() -> None:
    assert followed(model_tier, EXECUTING, ("reply", "tier deep, effort high, /model")) == [False]


def test_observe_model_line_in_a_later_turn_is_followed() -> None:
    assert followed(model_tier, WRITING, ("prompt", "oui"), LINE) == [True]


def test_observe_reloading_the_same_plan_skill_is_one_occasion() -> None:
    assert followed(model_tier, EXECUTING, ("reply", "fait"), EXECUTING, LINE) == [True]


def test_observe_writing_then_executing_are_two_occasions() -> None:
    assert followed(model_tier, WRITING, ("reply", "plan prêt"), EXECUTING, LINE) == [False, True]


def test_observe_session_without_a_plan_is_no_occasion() -> None:
    assert followed(model_tier, LINE) == []
