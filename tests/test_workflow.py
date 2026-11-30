"""Step engine shared by ai-rules finish and release (spec 0002, C2-C6)."""

from __future__ import annotations

import io
import time

import pytest

from ai_rules.workflow import (
    EXIT_CANCELLED,
    EXIT_OK,
    EXIT_PRECONDITION,
    EXIT_STEP_FAILED,
    Cancelled,
    SPINNER_FRAMES,
    PlainReporter,
    PreconditionFailed,
    Step,
    StepFailed,
    TerminalReporter,
    confirm,
    run_steps,
)


class Recorder:
    """Records what the engine asks of each step."""

    def __init__(self) -> None:
        self.calls: list[str] = []
        self.lines: list[str] = []

    def step(self, name: str, *, done: bool = False, check_fails: bool = False) -> Step:
        def run() -> None:
            self.calls.append(f"run {name}")

        def check() -> None:
            self.calls.append(f"check {name}")
            if check_fails:
                raise StepFailed(f"{name}: unexpected result")

        return Step(
            name=name,
            is_done=lambda: done,
            commands=lambda: [["git", name]],
            run=run,
            check=check,
        )


def test_exit_codes_match_the_spec() -> None:
    assert (EXIT_OK, EXIT_STEP_FAILED, EXIT_PRECONDITION, EXIT_CANCELLED) == (0, 1, 2, 3)


def test_run_steps_skips_a_step_already_done() -> None:
    rec = Recorder()

    run_steps([rec.step("push", done=True)], dry_run=False, echo=rec.lines.append)

    assert rec.calls == []
    assert rec.lines == ["push: done"]


def test_run_steps_runs_then_checks_each_pending_step_in_order() -> None:
    rec = Recorder()

    run_steps([rec.step("commit"), rec.step("push")], dry_run=False, echo=rec.lines.append)

    assert rec.calls == ["run commit", "check commit", "run push", "check push"]


def test_run_steps_reports_ok_after_each_successful_check() -> None:
    rec = Recorder()

    run_steps([rec.step("commit", done=True), rec.step("push")], dry_run=False, echo=rec.lines.append)

    assert rec.lines == ["commit: done", "push: ok"]


def test_run_steps_stops_at_the_first_failed_check() -> None:
    rec = Recorder()

    with pytest.raises(StepFailed, match="push: unexpected result"):
        run_steps(
            [rec.step("push", check_fails=True), rec.step("merge")],
            dry_run=False,
            echo=rec.lines.append,
        )

    assert "run merge" not in rec.calls


def test_run_steps_dry_run_lists_commands_and_runs_nothing() -> None:
    rec = Recorder()

    run_steps([rec.step("commit", done=True), rec.step("push")], dry_run=True, echo=rec.lines.append)

    assert rec.calls == []
    assert rec.lines == ["commit: done", "push: would run: git push"]


@pytest.mark.parametrize("answer", ["y", "Y", "yes", "YES", " yes "])
def test_confirm_accepts_y_and_yes_any_case(answer: str) -> None:
    confirm(assume_yes=False, stdin_is_tty=True, read=lambda prompt: answer)


@pytest.mark.parametrize("answer", ["", "n", "no", "yep"])
def test_confirm_cancels_on_anything_else(answer: str) -> None:
    with pytest.raises(Cancelled):
        confirm(assume_yes=False, stdin_is_tty=True, read=lambda prompt: answer)


def test_confirm_asks_continue_after_the_summary() -> None:
    prompts: list[str] = []

    confirm(assume_yes=False, stdin_is_tty=True, read=lambda p: prompts.append(p) or "y")

    assert prompts == ["Continue? [y/N] "]


def test_confirm_without_tty_and_without_yes_is_a_precondition_error() -> None:
    with pytest.raises(PreconditionFailed, match="--yes"):
        confirm(assume_yes=False, stdin_is_tty=False, read=lambda prompt: "y")


def test_confirm_with_yes_asks_nothing() -> None:
    def read(prompt: str) -> str:
        raise AssertionError("asked")

    confirm(assume_yes=True, stdin_is_tty=False, read=read)


# --- progress display ---


class Events:
    """A reporter that records the events it receives."""

    def __init__(self) -> None:
        self.events: list[tuple[str, ...]] = []

    def start(self, name: str) -> None:
        self.events.append(("start", name))

    def update(self, name: str, detail: str) -> None:
        self.events.append(("update", name, detail))

    def done(self, name: str) -> None:
        self.events.append(("done", name))

    def ok(self, name: str) -> None:
        self.events.append(("ok", name))

    def failed(self, name: str, message: str) -> None:
        self.events.append(("failed", name, message))

    def would_run(self, name: str, command: str) -> None:
        self.events.append(("would_run", name, command))


def test_run_steps_reports_start_before_running_and_the_outcome_after() -> None:
    rec, events = Recorder(), Events()

    with pytest.raises(StepFailed):
        run_steps([rec.step("commit", done=True), rec.step("push"), rec.step("merge", check_fails=True)],
                  dry_run=False, reporter=events)

    assert events.events == [
        ("done", "commit"),
        ("start", "push"), ("ok", "push"),
        ("start", "merge"), ("failed", "merge", "merge: unexpected result"),
    ]


def test_plain_reporter_writes_one_line_per_outcome_and_only_changed_updates() -> None:
    lines: list[str] = []
    reporter = PlainReporter(lines.append)

    reporter.start("checks")
    reporter.update("checks", "1 pending")
    reporter.update("checks", "1 pending")
    reporter.update("checks", "1 passed")
    reporter.ok("checks")
    reporter.done("commit")
    reporter.failed("merge", "boom")

    assert lines == ["checks: 1 pending", "checks: 1 passed", "checks: ok", "commit: done", "merge: failed"]


def test_terminal_reporter_rewrites_the_running_line_with_a_coloured_status() -> None:
    out = io.StringIO()
    logged: list[str] = []
    reporter = TerminalReporter(out, color=True, animate=False, log=logged.append)

    reporter.start("push")
    reporter.ok("push")

    text = out.getvalue()
    assert text.startswith(f"\r\x1b[2K\x1b[33m{SPINNER_FRAMES[0]}\x1b[0m push…")
    assert "\r\x1b[2K" in text
    assert "\x1b[32m✓\x1b[0m push \x1b[32mok\x1b[0m\n" in text
    assert logged == ["push: ok"]


def test_terminal_reporter_without_color_has_no_escape_code_but_the_line_reset() -> None:
    out = io.StringIO()
    reporter = TerminalReporter(out, color=False, animate=False, log=lambda line: None)

    reporter.start("checks")
    reporter.update("checks", "2 pending (5 s)")
    reporter.failed("checks", "red")
    reporter.done("commit")

    text = out.getvalue().replace("\r\x1b[2K", "")
    assert "\x1b[" not in text
    assert "checks… 2 pending (5 s)" in text
    assert "✗ checks failed\n" in text
    assert "· commit done\n" in text


def test_terminal_reporter_animates_the_spinner_until_the_step_ends() -> None:
    out = io.StringIO()
    reporter = TerminalReporter(out, color=False, animate=True, log=lambda line: None, interval=0.01)

    reporter.start("push")
    time.sleep(0.1)
    reporter.ok("push")
    after = out.getvalue()
    time.sleep(0.05)

    assert SPINNER_FRAMES[1] in after
    assert out.getvalue() == after


def test_run_steps_reports_an_interruption_as_a_failure_and_reraises_it() -> None:
    events = Events()

    def interrupt() -> None:
        raise KeyboardInterrupt

    step = Step(name="checks", is_done=lambda: False, commands=lambda: [], run=interrupt, check=lambda: None)

    with pytest.raises(KeyboardInterrupt):
        run_steps([step], dry_run=False, reporter=events)

    assert events.events == [("start", "checks"), ("failed", "checks", "interrupted")]
