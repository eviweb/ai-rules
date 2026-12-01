"""Step engine shared by ``ai-rules finish`` and ``ai-rules release``.

Spec ``docs/specs/0002-finish-and-release-commands.md`` (C2-C6): each step
says whether its result is already there, runs, then checks the result
against the real state. The engine stops at the first failed check; running
the same command again resumes, since finished steps report ``done``.
"""

from __future__ import annotations

import threading
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol, TextIO

EXIT_OK = 0
EXIT_STEP_FAILED = 1
EXIT_PRECONDITION = 2
EXIT_CANCELLED = 3
EXIT_INTERRUPTED = 130

_ACCEPTED_ANSWERS = ("y", "yes")

PASSED_CHECK_STATES = frozenset({"SUCCESS", "NEUTRAL", "SKIPPED"})
CHECKS_POLL_INTERVAL = 5.0
CHECKS_REGISTRATION_TIMEOUT = 60.0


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


class Reporter(Protocol):
    """Receives the progress of the steps, to show it to the user."""

    def start(self, name: str) -> None: ...
    def update(self, name: str, detail: str) -> None: ...
    def done(self, name: str) -> None: ...
    def ok(self, name: str) -> None: ...
    def failed(self, name: str, message: str) -> None: ...
    def would_run(self, name: str, command: str) -> None: ...


class PlainReporter:
    """One line per outcome, for a log or a pipe; an update is written only when it changes."""

    def __init__(self, echo: Callable[[str], None]) -> None:
        self._echo = echo
        self._last_detail: dict[str, str] = {}

    def start(self, name: str) -> None:
        return None

    def update(self, name: str, detail: str) -> None:
        if self._last_detail.get(name) != detail:
            self._last_detail[name] = detail
            self._echo(f"{name}: {detail}")

    def done(self, name: str) -> None:
        self._echo(f"{name}: done")

    def ok(self, name: str) -> None:
        self._echo(f"{name}: ok")

    def failed(self, name: str, message: str) -> None:
        self._echo(f"{name}: failed")

    def would_run(self, name: str, command: str) -> None:
        self._echo(f"{name}: would run: {command}")


SPINNER_FRAMES = "⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏"
_CLEAR_LINE = "\r\x1b[2K"
_GREEN, _RED, _YELLOW, _GREY, _RESET = "\x1b[32m", "\x1b[31m", "\x1b[33m", "\x1b[90m", "\x1b[0m"


class TerminalReporter:
    """A running line with a spinner, rewritten in place, then the status in colour.

    The log receives the same plain lines as ``PlainReporter``, without escape codes.
    """

    def __init__(self, out: TextIO, *, color: bool, animate: bool, log: Callable[[str], None],
                 interval: float = 0.1) -> None:
        self._out = out
        self._color = color
        self._animate = animate
        self._interval = interval
        self._plain = PlainReporter(log)
        self._lock = threading.Lock()
        self._running: str | None = None
        self._detail = ""
        self._frame = 0
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def _paint(self, text: str, colour: str) -> str:
        return f"{colour}{text}{_RESET}" if self._color else text

    def _draw_running(self) -> None:
        frame = self._paint(SPINNER_FRAMES[self._frame % len(SPINNER_FRAMES)], _YELLOW)
        detail = f" {self._detail}" if self._detail else ""
        self._out.write(f"{_CLEAR_LINE}{frame} {self._running}…{detail}")
        self._out.flush()

    def _spin(self) -> None:
        while not self._stop.wait(self._interval):
            with self._lock:
                if self._running is None:
                    return
                self._frame += 1
                self._draw_running()

    def _end(self, line: str) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join()
            self._thread = None
        with self._lock:
            self._running = None
            self._out.write(f"{_CLEAR_LINE}{line}\n")
            self._out.flush()

    def start(self, name: str) -> None:
        with self._lock:
            self._running, self._detail, self._frame = name, "", 0
            self._draw_running()
        if self._animate:
            self._stop.clear()
            self._thread = threading.Thread(target=self._spin, daemon=True)
            self._thread.start()

    def update(self, name: str, detail: str) -> None:
        self._plain.update(name, detail)
        with self._lock:
            self._detail = detail
            self._draw_running()

    def done(self, name: str) -> None:
        self._plain.done(name)
        self._end(f"{self._paint('·', _GREY)} {name} {self._paint('done', _GREY)}")

    def ok(self, name: str) -> None:
        self._plain.ok(name)
        self._end(f"{self._paint('✓', _GREEN)} {name} {self._paint('ok', _GREEN)}")

    def failed(self, name: str, message: str) -> None:
        self._plain.failed(name, message)
        self._end(f"{self._paint('✗', _RED)} {name} {self._paint('failed', _RED)}")

    def would_run(self, name: str, command: str) -> None:
        self._plain.would_run(name, command)
        with self._lock:
            self._out.write(f"{self._paint('→', _GREY)} {name}: would run: {command}\n")


def run_steps(
    steps: list[Step],
    *,
    dry_run: bool,
    echo: Callable[[str], None] | None = None,
    reporter: Reporter | None = None,
) -> None:
    """Run *steps* in order, skipping the done ones; raise ``StepFailed`` on the first bad result.

    Progress goes to *reporter*, or to plain lines through *echo*.
    """
    if reporter is None:
        if echo is None:
            raise TypeError("run_steps needs echo or reporter")
        reporter = PlainReporter(echo)
    for step in steps:
        if step.is_done():
            reporter.done(step.name)
        elif dry_run:
            for command in step.commands():
                reporter.would_run(step.name, " ".join(command))
        else:
            reporter.start(step.name)
            try:
                step.run()
                step.check()
            except StepFailed as error:
                reporter.failed(step.name, str(error))
                raise
            except KeyboardInterrupt:
                reporter.failed(step.name, "interrupted")
                raise
            reporter.ok(step.name)


def confirm(*, assume_yes: bool, stdin_is_tty: bool, read: Callable[[str], str]) -> None:
    """Ask once whether to continue; raise ``Cancelled`` unless the answer is y or yes."""
    if assume_yes:
        return
    if not stdin_is_tty:
        raise PreconditionFailed("no terminal to confirm on: run it in a terminal or pass --yes")
    if read("Continue? [y/N] ").strip().lower() not in _ACCEPTED_ANSWERS:
        raise Cancelled("cancelled: nothing was changed")


def read_private_message(top: Path, relative: str) -> str:
    """Text of the message file *relative* to *top*; a missing or blank file is a precondition error."""
    path = top / relative
    text = path.read_text() if path.is_file() else ""
    if not text.strip():
        raise PreconditionFailed(f"{relative} is missing or empty: write it before running the command")
    return text


def _duration(seconds: float) -> str:
    seconds = int(seconds)
    return f"{seconds // 60} min {seconds % 60:02d} s" if seconds >= 60 else f"{seconds} s"


def checks_detail(states: list[str], elapsed: float, what: str = "checks") -> str:
    """Progress of a wait on checks or workflow runs: counts by outcome and the time spent."""
    if not states:
        return f"waiting for {what} to appear ({_duration(elapsed)})"
    pending = states.count("PENDING")
    passed = sum(state in PASSED_CHECK_STATES for state in states)
    failed = len(states) - pending - passed
    counts = [f"{count} {label}" for count, label in ((pending, "pending"), (passed, "passed"), (failed, "failed"))
              if count]
    return f"{', '.join(counts)} ({_duration(elapsed)})"


def wait_for_states(
    read_states: Callable[[], list[str]],
    *,
    name: str,
    what: str,
    poll_interval: float,
    registration_timeout: float,
    sleep: Callable[[float], None],
    clock: Callable[[], float],
    on_progress: Callable[[str, str], None],
) -> list[str]:
    """Wait until checks or runs appear (at most *registration_timeout*), then until none is pending."""
    started = clock()

    def poll() -> list[str]:
        states = read_states()
        on_progress(name, checks_detail(states, clock() - started, what))
        return states

    states = poll()
    while not states:
        if clock() - started >= registration_timeout:
            raise StepFailed(f"{name}: no {what} registered after {registration_timeout:g} s: does the repository "
                             "have CI?")
        sleep(poll_interval)
        states = poll()
    while "PENDING" in states:
        sleep(poll_interval)
        states = poll()
    return states
