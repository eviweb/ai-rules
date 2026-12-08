"""Build a session, as the behaviours see it, from (kind, detail[, size]) tuples."""

from __future__ import annotations

from evals.events import Event


def session(*items: tuple) -> list[Event]:
    return [Event("claude", "s1", "/w", f"2026-11-30T09:00:{index:02d}Z", *item) for index, item in enumerate(items)]


def followed(module: object, *items: tuple) -> list[bool]:
    return [observation.followed for observation in module.observe(session(*items))]
