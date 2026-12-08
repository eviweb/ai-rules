"""The agent addresses the user the way they address it (``core/language.md``)."""

from __future__ import annotations

import re
from typing import Iterator

from evals.behaviours import Observation
from evals.events import Event

TITLE = "Informal address kept (French)"
OCCASION = "a French session where the user never writes vous, votre or vos"
FOLLOWED = "no reply uses vous, votre or vos"
FRENCH = re.compile(r"\b(le|la|les|une|des|est|dans|pour|avec|que|pas)\b|[àâçéèêîôù]", re.IGNORECASE)
FORMAL = re.compile(r"(?<!rendez-)\b(vous|votre|vos)\b", re.IGNORECASE)
QUOTED = re.compile(r"```.*?```|`[^`]*`|«[^»]*»|\"[^\"\n]*\"", re.DOTALL)


def observe(events: list[Event]) -> Iterator[Observation]:
    prompts = [event.detail for event in events if event.kind == "prompt"]
    replies = [event for event in events if event.kind == "reply"]
    said = "\n".join(prompts)
    if not replies or not FRENCH.search(said) or _uses_formal_address(said):
        return
    formal = next((reply for reply in replies if _uses_formal_address(reply.detail)), None)
    yield Observation(formal or replies[0], formal is None, prompts[0])


def _uses_formal_address(text: str) -> bool:
    return bool(FORMAL.search(QUOTED.sub(" ", text)))
