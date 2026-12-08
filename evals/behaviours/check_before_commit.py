"""Verification or review is loaded before a commit is proposed."""

from __future__ import annotations

from typing import Iterator

from evals.behaviours import Observation, after_skill
from evals.events import Event

TITLE = "Verification or review before commit message"
OCCASION = "a commit message written"
FOLLOWED = "ai-rules-verification-before-completion or ai-rules-reviewing-changes was invoked earlier (over-counts misses: the checks are often run without the skill)"


def observe(events: list[Event]) -> Iterator[Observation]:
    return after_skill(events, {"ai-rules-verification-before-completion", "ai-rules-reviewing-changes"},
                       lambda event: event.kind == "commit_message")
