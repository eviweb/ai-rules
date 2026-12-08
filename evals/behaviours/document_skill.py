"""Writing-documents is loaded before a document is written."""

from __future__ import annotations

from typing import Iterator

from evals.behaviours import Observation, after_skill
from evals.events import Event, edit_category

TITLE = "Writing-documents skill before a document"
DOCUMENT_SIZE_THRESHOLD = 2048
OCCASION = f"a README or docs/ page written with at least {DOCUMENT_SIZE_THRESHOLD} characters"
FOLLOWED = "ai-rules-writing-documents was invoked earlier in the session"


def observe(events: list[Event]) -> Iterator[Observation]:
    return after_skill(
        events, {"ai-rules-writing-documents"},
        lambda event: (event.kind == "edit" and edit_category(event.detail) == "doc"
                       and event.size >= DOCUMENT_SIZE_THRESHOLD))
