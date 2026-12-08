"""A ``Handoff:`` line is written when a handoff note may be due (``core/principles.md``)."""

from __future__ import annotations

from typing import Iterator

from evals.behaviours import Observation, fixed_line, turns
from evals.events import Event

TITLE = "Handoff reported"
OCCASION = "a compaction, or a commit message from the second one of the session on"
FOLLOWED = "a reply has a `Handoff:` line, or the agent writes the note, in that turn"
HANDOFF_LINE = fixed_line("Handoff")


def observe(events: list[Event]) -> Iterator[Observation]:
    commit_messages, due = 0, None
    for turn in turns(events):
        reported, answered = False, False
        for event in turn.events:
            if event.kind == "compaction":
                due, answered = due or event, False
                continue
            answered = True
            if event.kind == "commit_message":
                commit_messages += 1
                if commit_messages > 1:
                    due = due or event
            elif _is_report(event):
                reported = True
        # A compaction that closes a turn can only be answered in the next one.
        if due and answered:
            yield Observation(due, reported, turn.prompt)
            due = None


def _is_report(event: Event) -> bool:
    if event.kind == "reply":
        return bool(HANDOFF_LINE.search(event.detail))
    return event.kind == "edit" and event.detail.endswith(".private/HANDOFF.md")
