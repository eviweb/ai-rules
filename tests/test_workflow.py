"""Step engine shared by ai-rules finish and release (spec 0002, C2-C6)."""

from __future__ import annotations

import pytest

from ai_rules.workflow import (
    EXIT_CANCELLED,
    EXIT_OK,
    EXIT_PRECONDITION,
    EXIT_STEP_FAILED,
    Cancelled,
    PreconditionFailed,
    Step,
    StepFailed,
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
