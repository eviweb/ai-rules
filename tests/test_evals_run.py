from __future__ import annotations

from pathlib import Path
from typing import Callable

import pytest

from evals import run
from evals.behaviours import address_form
from evals.scenarios import SCENARIOS
from tests.evals_records import claude_assistant, claude_prompt, codex_item, codex_message, write_jsonl
from tests.evals_sessions import followed

FORMAL = "Votre fichier est prêt."
INFORMAL = "Ton fichier est prêt."


def codex_agent(codex_dir: Path, reply: str) -> Callable[[list[str], str], None]:
    """A stand-in for Codex: writes the transcript a real run would leave."""
    def run_agent(command: list[str], workdir: str) -> None:
        records = [codex_item({"cwd": workdir}, "session_meta"), codex_message("user", command[-1]),
                   codex_message("assistant", reply)]
        write_jsonl(codex_dir / f"run-{len(list(codex_dir.glob('*.jsonl')))}.jsonl", records)
    return run_agent


def claude_agent(claude_dir: Path, reply: str) -> Callable[[list[str], str], None]:
    def run_agent(command: list[str], workdir: str) -> None:
        records = [claude_prompt(command[2], cwd=workdir),
                   claude_assistant({"type": "text", "text": reply}, cwd=workdir)]
        write_jsonl(claude_dir / "p" / f"run-{len(list(claude_dir.glob('p/*.jsonl')))}.jsonl", records)
    return run_agent


def test_agent_command_claude_prints_the_prompt_with_the_pinned_model_and_effort() -> None:
    command = run.agent_command("claude", "dis bonjour", "/tmp/w", model="claude-sonnet-5-5", effort="medium")

    assert command == ["claude", "-p", "dis bonjour", "--model", "claude-sonnet-5-5", "--effort", "medium"]


def test_agent_command_codex_runs_read_only_in_the_workdir_with_the_pinned_model_and_effort() -> None:
    command = run.agent_command("codex", "dis bonjour", "/tmp/w", model="m1", effort="high")

    assert command == ["codex", "exec", "--skip-git-repo-check", "--sandbox", "read-only", "-C", "/tmp/w",
                       "-m", "m1", "-c", "model_reasoning_effort=high", "dis bonjour"]


def test_agent_command_leaves_the_agent_defaults_when_nothing_is_pinned() -> None:
    assert run.agent_command("claude", "p", "/tmp/w") == ["claude", "-p", "p"]
    assert run.agent_command("codex", "p", "/tmp/w")[-1] == "p"
    assert "-m" not in run.agent_command("codex", "p", "/tmp/w")


def test_evaluate_counts_the_runs_where_the_behaviour_was_followed(tmp_path: Path) -> None:
    result = run.evaluate("address_form", "codex", 2, codex_agent(tmp_path / "codex", INFORMAL),
                          tmp_path / "claude", tmp_path / "codex")

    assert (result.runs, result.occasions, result.followed) == (2, 2, 2)


def test_evaluate_counts_a_formal_reply_as_not_followed(tmp_path: Path) -> None:
    result = run.evaluate("address_form", "codex", 1, codex_agent(tmp_path / "codex", FORMAL),
                          tmp_path / "claude", tmp_path / "codex")

    assert (result.occasions, result.followed) == (1, 0)


def test_evaluate_reads_claude_transcripts(tmp_path: Path) -> None:
    result = run.evaluate("address_form", "claude", 1, claude_agent(tmp_path / "claude", FORMAL),
                          tmp_path / "claude", tmp_path / "codex")

    assert (result.occasions, result.followed) == (1, 0)


def test_evaluate_run_that_leaves_no_transcript_is_no_occasion(tmp_path: Path) -> None:
    result = run.evaluate("address_form", "codex", 1, lambda command, workdir: None,
                          tmp_path / "claude", tmp_path / "codex")

    assert (result.runs, result.occasions, result.followed) == (1, 0, 0)


def test_evaluate_gives_each_run_its_own_existing_workdir(tmp_path: Path) -> None:
    result = run.evaluate("address_form", "codex", 2, codex_agent(tmp_path / "codex", INFORMAL),
                          tmp_path / "claude", tmp_path / "codex")

    assert len(set(result.workdirs)) == 2
    assert all(Path(workdir).is_dir() for workdir in result.workdirs)


def test_scenario_prompt_is_an_occasion_of_its_behaviour() -> None:
    prompt = SCENARIOS["address_form"].prompt

    assert followed(address_form, ("prompt", prompt), ("reply", INFORMAL)) == [True]


def test_run_in_subprocess_runs_the_command_in_the_workdir(tmp_path: Path) -> None:
    run.run_in_subprocess(["python3", "-c", "open('marker', 'w')"], str(tmp_path))

    assert (tmp_path / "marker").exists()


def test_run_in_subprocess_failing_command_raises_with_its_exit_code_and_error(tmp_path: Path) -> None:
    with pytest.raises(RuntimeError, match=r"exited with 3: boom"):
        run.run_in_subprocess(["python3", "-c", "import sys; sys.stderr.write('boom'); sys.exit(3)"], str(tmp_path))


def test_run_in_subprocess_missing_command_raises_naming_it(tmp_path: Path) -> None:
    with pytest.raises(RuntimeError, match="no-such-agent is required"):
        run.run_in_subprocess(["no-such-agent", "-p", "x"], str(tmp_path))


def test_main_prints_the_counts_under_the_label(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    argv = ["address_form", "--agent", "codex", "--runs", "2", "--label", "before",
            "--claude-dir", str(tmp_path / "claude"), "--codex-dir", str(tmp_path / "codex")]

    status = run.main(argv, run_agent=codex_agent(tmp_path / "codex", INFORMAL))

    out = capsys.readouterr().out
    assert status == 0
    assert "# Replay address_form with codex (before)" in out
    assert "| 2 | 2 | 2 | default | default |" in out


def test_main_failing_agent_reports_on_stderr_and_exits_1(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    def failing(command: list[str], workdir: str) -> None:
        raise RuntimeError("codex exited with 1: no network")

    status = run.main(["address_form", "--agent", "codex"], run_agent=failing)

    captured = capsys.readouterr()
    assert status == 1
    assert captured.out == ""
    assert "Error: codex exited with 1: no network" in captured.err


@pytest.mark.parametrize("argv", [["nope", "--agent", "codex"], ["address_form", "--agent", "agy"],
                                  ["address_form", "--agent", "codex", "--runs", "0"],
                                  ["address_form", "--agent", "codex", "--runs", "x"]])
def test_main_rejects_unexpected_arguments(argv: list[str]) -> None:
    with pytest.raises(SystemExit) as exit_info:
        run.main(argv)

    assert exit_info.value.code == 2
