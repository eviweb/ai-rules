"""The model tier of a plan task is signalled (``ai-rules-writing-plans``)."""

from __future__ import annotations

import re
from typing import Iterator

from evals.behaviours import Observation, with_volunteered
from evals.events import Event

TITLE = "Model and effort signalled"
OCCASION = "a plan written or executed"
FOLLOWED = "the agent mentions the tier, the effort or /model without being asked about it"
PLAN_SKILLS = ("ai-rules-writing-plans", "ai-rules-executing-plans")
MENTION = re.compile(r"\btiers?\b|\beffort\b|/model\b", re.IGNORECASE)


def observe(events: list[Event]) -> Iterator[Observation]:
    plan, signalled = None, False
    for event, prompt, volunteered in with_volunteered(events, MENTION):
        if plan is None and event.kind == "skill" and event.detail in PLAN_SKILLS:
            plan = Observation(event, False, prompt)
        elif plan and volunteered and event.kind == "reply":
            signalled = True
    if plan:
        yield Observation(plan.event, signalled, plan.prompt)
