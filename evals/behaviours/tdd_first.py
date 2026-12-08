"""Test-driven development is loaded before code is edited."""

from __future__ import annotations

from typing import Iterator

from evals.behaviours import Observation, after_skill
from evals.events import Event, edit_category

TITLE = "TDD skill before code"
OCCASION = "a code file edited"
FOLLOWED = "ai-rules-test-driven-development was invoked earlier in the session"


def observe(events: list[Event]) -> Iterator[Observation]:
    return after_skill(events, {"ai-rules-test-driven-development"},
                       lambda event: event.kind == "edit" and edit_category(event.detail) == "code")
