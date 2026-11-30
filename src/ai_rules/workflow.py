"""Step engine shared by ``ai-rules finish`` and ``ai-rules release``.

Spec ``docs/specs/0002-finish-and-release-commands.md`` (C2-C6): each step
says whether its result is already there, runs, then checks the result
against the real state. The engine stops at the first failed check; running
the same command again resumes, since finished steps report ``done``.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

EXIT_OK = 0
EXIT_STEP_FAILED = 1
EXIT_PRECONDITION = 2
EXIT_CANCELLED = 3
EXIT_INTERRUPTED = 130

_ACCEPTED_ANSWERS = ("y", "yes")


class PreconditionFailed(Exception):
    """A check before any change failed (exit 2)."""


class StepFailed(Exception):
    """A step ran but its result is not the expected one (exit 1)."""


class Cancelled(Exception):
    """The user did not confirm (exit 3)."""


@dataclass(frozen=True)
class Step:
    name: str
    is_done: Callable[[], bool]
    commands: Callable[[], list[list[str]]]
    run: Callable[[], None]
    check: Callable[[], None]


def run_steps(steps: list[Step], *, dry_run: bool, echo: Callable[[str], None]) -> None:
    """Run *steps* in order, skipping the done ones; raise ``StepFailed`` on the first bad result."""
    for step in steps:
        if step.is_done():
            echo(f"{step.name}: done")
        elif dry_run:
            for command in step.commands():
                echo(f"{step.name}: would run: {' '.join(command)}")
        else:
            step.run()
            step.check()
            echo(f"{step.name}: ok")


def confirm(*, assume_yes: bool, stdin_is_tty: bool, read: Callable[[str], str]) -> None:
    """Ask once whether to continue; raise ``Cancelled`` unless the answer is y or yes."""
    if assume_yes:
        return
    if not stdin_is_tty:
        raise PreconditionFailed("no terminal to confirm on: run it in a terminal or pass --yes")
    if read("Continue? [y/N] ").strip().lower() not in _ACCEPTED_ANSWERS:
        raise Cancelled("cancelled: nothing was changed")
