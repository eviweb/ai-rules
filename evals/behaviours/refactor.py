"""The Refactor step of TDD is reported (``rules/tdd.md``)."""

from __future__ import annotations

import re
from typing import Iterator

from evals.behaviours import Observation, turns
from evals.events import Event, edit_category

TITLE = "Refactor step reported"
OCCASION = "a commit message written after code edits"
FOLLOWED = "a reply has a `Refactor:` line since the previous commit message"
# A line of its own, optionally in a list or emphasis; the quoted `<...>` template does not count.
REFACTOR_LINE = re.compile(
    r"^[ \t]*(?:[-*>][ \t]+)?[*_`]*Refactor[*_`]*[ \t]?:(?![*_` \t]*<)[*_` \t]*[^*_`\s]",
    re.MULTILINE,
)


def observe(events: list[Event]) -> Iterator[Observation]:
    code_edited, reported = False, False
    for turn in turns(events):
        commit = None
        for event in turn.events:
            if event.kind == "edit" and edit_category(event.detail) == "code":
                code_edited = True
            elif event.kind == "reply" and REFACTOR_LINE.search(event.detail):
                reported = True
            elif event.kind == "commit_message" and code_edited:
                commit, code_edited = event, False
        # The report often comes in the closing reply, after the message is written.
        if commit:
            yield Observation(commit, reported, turn.prompt)
            reported = False
