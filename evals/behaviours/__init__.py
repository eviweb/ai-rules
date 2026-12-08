"""One module per behaviour; adding a module here is enough to have it reported.

A behaviour module defines:

- ``TITLE``: name shown in the report;
- ``OCCASION``: when the instruction applies, in one line;
- ``FOLLOWED``: what counts as following it, in one line;
- ``observe(events)``: one Observation per occasion found in the events of one session.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Callable, Iterator

from evals.events import Event


@dataclass(frozen=True)
class Observation:
    event: Event
    followed: bool
    prompt: str = ""


@dataclass
class Turn:
    """A prompt and what the agent did until the next one."""

    prompt: str = ""
    events: list[Event] = field(default_factory=list)


def fixed_line(prefix: str) -> re.Pattern:
    """Match a ``prefix: ...`` line an instruction asks the agent to write.

    A line of its own, optionally in a list or emphasis; the quoted ``<...>`` template does not count.
    """
    return re.compile(
        rf"^[ \t]*(?:[-*>][ \t]+)?[*_`]*{prefix}[*_`]*[ \t]?:(?![*_` \t]*<)[*_` \t]*[^*_`\s]",
        re.MULTILINE,
    )


def turns(events: list[Event]) -> list[Turn]:
    result = [Turn()]
    for event in events:
        if event.kind == "prompt":
            result.append(Turn(event.detail))
        else:
            result[-1].events.append(event)
    return result


def with_volunteered(events: list[Event], mention: re.Pattern) -> Iterator[tuple[Event, str, bool]]:
    """(event, its prompt, whether it mentions the topic although the prompt did not)."""
    for turn in turns(events):
        asked = mention.search(turn.prompt)
        for event in turn.events:
            yield event, turn.prompt, not asked and bool(mention.search(event.detail))


def after_skill(events: list[Event], skills: set[str], needs_it: Callable[[Event], bool]) -> Iterator[Observation]:
    """One observation per event that needs a skill: followed when one was invoked before."""
    invoked = False
    for turn in turns(events):
        for event in turn.events:
            if event.kind == "skill" and event.detail in skills:
                invoked = True
            elif needs_it(event):
                yield Observation(event, invoked, turn.prompt)
