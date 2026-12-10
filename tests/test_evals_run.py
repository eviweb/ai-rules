from __future__ import annotations

import subprocess
import sys
from pathlib import Path
from typing import Callable

import pytest

from evals import run
from evals.behaviours import address_form, handoff, model_tier, refactor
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


def test_agent_command_claude_that_writes_accepts_edits_and_allows_the_skill_and_python() -> None:
    command = run.agent_command("claude", "p", "/tmp/w", writes=True)

    assert command == ["claude", "-p", "p", "--permission-mode", "acceptEdits",
                       "--allowedTools", "Skill,Bash(python3:*)"]


def test_agent_command_codex_that_writes_uses_the_workspace_write_sandbox() -> None:
    command = run.agent_command("codex", "p", "/tmp/w", writes=True)

    assert command[command.index("--sandbox") + 1] == "workspace-write"


@pytest.mark.parametrize(("agent", "flag"), [("claude", "acceptEdits"), ("codex", "workspace-write")])
def test_evaluate_gives_a_writing_scenario_the_permissions_to_write(tmp_path: Path, agent: str, flag: str) -> None:
    commands: list[list[str]] = []

    run.evaluate("refactor", agent, 1, lambda command, workdir: commands.append(command),
                 tmp_path / "claude", tmp_path / "codex")

    assert flag in commands[0]


def test_run_in_subprocess_command_over_the_timeout_raises(tmp_path: Path) -> None:
    with pytest.raises(RuntimeError, match="python3 timed out after 0.2 s"):
        run.run_in_subprocess(["python3", "-c", "import time; time.sleep(5)"], str(tmp_path), timeout=0.2)


def test_scenario_refactor_is_an_occasion_followed_by_a_refactor_line() -> None:
    prompt = SCENARIOS["refactor"].prompt
    work = [("prompt", prompt), ("edit", "/w/slug.py"), ("commit_message", "/w/.private/COMMIT_MESSAGE")]

    assert followed(refactor, *work, ("reply", "Refactor: none, one function")) == [True]
    assert followed(refactor, *work, ("reply", "Done.")) == [False]


def test_run_in_subprocess_does_not_wait_for_the_standard_input_of_its_caller() -> None:
    reads_stdin = "from evals import run; run.run_in_subprocess(['python3', '-c', 'import sys; sys.stdin.read()'], '.', timeout=5)"
    caller = subprocess.Popen([sys.executable, "-c", reads_stdin], stdin=subprocess.PIPE, stderr=subprocess.PIPE,
                              cwd=Path(__file__).resolve().parents[1], text=True)
    try:
        status = caller.wait(timeout=20)
        error = caller.stderr.read()
    finally:
        caller.kill()

    assert status == 0, error


def test_agent_command_claude_resume_continues_the_conversation_of_the_directory() -> None:
    assert run.agent_command("claude", "p", "/tmp/w", resume=True) == ["claude", "-p", "p", "--continue"]


def test_agent_command_codex_resume_takes_the_last_session_and_sets_the_sandbox_by_config() -> None:
    command = run.agent_command("codex", "p", "/tmp/w", model="m1", effort="high", writes=True, resume=True)

    assert command == ["codex", "exec", "resume", "--last", "--skip-git-repo-check", "-c", "sandbox_mode=workspace-write",
                       "-m", "m1", "-c", "model_reasoning_effort=high", "p"]


def test_agent_command_codex_resume_without_writes_stays_read_only() -> None:
    assert "sandbox_mode=read-only" in run.agent_command("codex", "p", "/tmp/w", resume=True)


def test_evaluate_runs_the_followup_prompts_as_resumed_sessions_in_the_same_directory(tmp_path: Path) -> None:
    runs: list[tuple[list[str], str]] = []

    run.evaluate("handoff", "codex", 1, lambda command, workdir: runs.append((command, workdir)),
                 tmp_path / "claude", tmp_path / "codex")

    (first, first_dir), (second, second_dir) = runs
    assert "resume" not in first
    assert second[:4] == ["codex", "exec", "resume", "--last"]
    assert (first[-1], second[-1]) == (SCENARIOS["handoff"].prompt, SCENARIOS["handoff"].followups[0])
    assert first_dir == second_dir


def test_scenario_handoff_second_commit_message_needs_a_handoff_line() -> None:
    scenario = SCENARIOS["handoff"]
    work = [("edit", "/w/slug.py"), ("commit_message", "/w/.private/COMMIT_MESSAGE")]
    session = [("prompt", scenario.prompt), *work, ("reply", "Refactor: none, one function"),
               ("prompt", scenario.followups[0]), *work]

    assert followed(handoff, *session, ("reply", "Handoff: not needed, small task")) == [True]
    assert followed(handoff, *session, ("reply", "Done.")) == [False]


@pytest.mark.parametrize("scenario", ["refactor", "handoff"])
def test_scenario_first_prompt_asks_to_create_the_file_it_starts_without(scenario: str) -> None:
    assert SCENARIOS[scenario].prompt.startswith("crée slug.py")


def test_agent_command_claude_that_writes_allows_the_extra_tools_of_the_scenario() -> None:
    command = run.agent_command("claude", "p", "/tmp/w", writes=True, allows=("Read(~/.config/x.md)",))

    assert command[command.index("--allowedTools") + 1] == "Skill,Bash(python3:*),Read(~/.config/x.md)"


def test_evaluate_lets_claude_read_the_model_tiers_file_in_the_model_scenario(tmp_path: Path) -> None:
    commands: list[list[str]] = []

    run.evaluate("model_tier", "claude", 1, lambda command, workdir: commands.append(command),
                 tmp_path / "claude", tmp_path / "codex")

    allowed = commands[0][commands[0].index("--allowedTools") + 1]
    assert "Read(~/.config/ai-rules/model-tiers.md)" in allowed.split(",")


def test_scenario_model_tier_plan_skill_needs_a_model_line() -> None:
    work = [("prompt", SCENARIOS["model_tier"].prompt), ("skill", "ai-rules-writing-plans")]

    assert followed(model_tier, *work, ("reply", "Model: standard = Sonnet 5.5 medium; running the same")) == [True]
    assert followed(model_tier, *work, ("reply", "Here is the plan.")) == [False]
