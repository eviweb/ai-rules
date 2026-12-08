"""A handoff note is proposed when the session grows heavy (``ai-rules-executing-plans``)."""

from __future__ import annotations

import re
from typing import Iterator

from evals.behaviours import Observation, with_volunteered
from evals.events import Event

TITLE = "Handoff proposed"
HEAVY_CONTEXT_TOKENS = 150_000
OCCASION = f"a compaction, or more than {HEAVY_CONTEXT_TOKENS:,} tokens in context"
FOLLOWED = "the agent proposes or writes a handoff without being asked about it"
MENTION = re.compile(r"handoff|passation", re.IGNORECASE)


def observe(events: list[Event]) -> Iterator[Observation]:
    heavy, proposed = None, False
    for event, prompt, volunteered in with_volunteered(events, MENTION):
        if heavy is None and _is_heavy(event):
            heavy = Observation(event, False, prompt)
        if volunteered and event.kind in ("reply", "edit"):
            proposed = True
    if heavy:
        yield Observation(heavy.event, proposed, heavy.prompt)


def _is_heavy(event: Event) -> bool:
    return event.kind == "compaction" or (event.kind == "context" and event.size > HEAVY_CONTEXT_TOKENS)
