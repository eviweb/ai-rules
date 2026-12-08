"""A ``Model:`` line compares the task's tier with the running model (plan skills)."""

from __future__ import annotations

from typing import Iterator

from evals.behaviours import Observation, fixed_line, turns
from evals.events import Event

TITLE = "Model and effort signalled"
OCCASION = "a plan skill loaded, once until the other plan skill is loaded"
FOLLOWED = "a reply has a `Model:` line before the next occasion"
PLAN_SKILLS = ("ai-rules-writing-plans", "ai-rules-executing-plans")
MODEL_LINE = fixed_line("Model")


def observe(events: list[Event]) -> Iterator[Observation]:
    skill, prompt, signalled = None, "", False
    for turn in turns(events):
        for event in turn.events:
            if event.kind == "skill" and event.detail in PLAN_SKILLS:
                if skill and skill.detail == event.detail:
                    continue
                if skill:
                    yield Observation(skill, signalled, prompt)
                skill, prompt, signalled = event, turn.prompt, False
            elif skill and event.kind == "reply":
                signalled = signalled or bool(MODEL_LINE.search(event.detail))
    if skill:
        yield Observation(skill, signalled, prompt)
