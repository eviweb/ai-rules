"""ai-rules finish on the command line (spec 0002, C1-C4, F5)."""

from __future__ import annotations

import pytest
from typer.testing import CliRunner

from ai_rules import cli
from tests.forge_fixtures import Project

RUNNER = CliRunner()


@pytest.fixture
def branch(project: Project, monkeypatch: pytest.MonkeyPatch) -> Project:
    """A feature branch ready to finish, with the CLI run from the project."""
    project.git("checkout", "-q", "-b", "feat/x")
    (project.path / "greet.py").write_text("print('hello')\n")
    (project.path / ".private").mkdir()
    (project.path / ".private" / "COMMIT_MESSAGE").write_text("feat: add greeting\n")
    (project.path / ".private" / "PR_BODY.md").write_text("Body\n")
    monkeypatch.chdir(project.path)
    monkeypatch.setattr(cli, "_stdin_is_tty", lambda: True)
    return project


def finish(*args: str, answer: str = "") -> object:
    return RUNNER.invoke(cli.app, ["--no-log", "finish", *args], input=answer)


def test_cli_finish_end_to_end_with_yes(branch: Project) -> None:
    result = finish("greet.py", "--yes")

    assert result.exit_code == 0, result.output
    assert "title: feat: add greeting" in result.output
    assert "merge: ok" in result.output
    assert "pull request: https://github.com/acme/project/pull/1" in result.output
    assert branch.git("branch", "--show-current").strip() == "main"


def test_cli_finish_runs_after_typing_yes(branch: Project) -> None:
    result = finish("greet.py", answer="yes\n")

    assert result.exit_code == 0, result.output
    assert "Continue? [y/N]" in result.output


def test_cli_finish_cancelled_exits_3(branch: Project) -> None:
    head = branch.head()

    result = finish("greet.py", answer="n\n")

    assert result.exit_code == 3
    assert "nothing was changed" in result.output
    assert branch.head() == head
    assert branch.state().get("prs", []) == []


def test_cli_finish_without_tty_exits_2(branch: Project, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(cli, "_stdin_is_tty", lambda: False)

    result = finish("greet.py")

    assert result.exit_code == 2
    assert "--yes" in result.output


def test_cli_finish_dry_run_changes_nothing_and_asks_nothing(branch: Project, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(cli, "_stdin_is_tty", lambda: False)
    head = branch.head()

    result = finish("greet.py", "--dry-run")

    assert result.exit_code == 0, result.output
    assert "commit: would run: git commit -s -F .private/COMMIT_MESSAGE" in result.output
    assert branch.head() == head
    assert branch.state().get("prs", []) == []


def test_cli_finish_precondition_error_exits_2(branch: Project) -> None:
    branch.git("checkout", "-q", "main")

    result = finish("greet.py", "--yes")

    assert result.exit_code == 2
    assert "Error: main is the base branch" in result.output


def test_cli_finish_step_failure_exits_1_and_says_how_to_resume(branch: Project) -> None:
    branch.set_state(default_checks=[["FAILURE"]])

    result = finish("greet.py", "--yes")

    assert result.exit_code == 1
    assert "checks: not all passed" in result.output
    assert "run the same command again" in result.output


def test_cli_finish_takes_files_relative_to_the_current_directory(
    branch: Project, monkeypatch: pytest.MonkeyPatch
) -> None:
    (branch.path / "sub").mkdir()
    (branch.path / "sub" / "x.py").write_text("x = 1\n")
    monkeypatch.chdir(branch.path / "sub")

    result = finish("x.py", "../greet.py", "--yes")

    assert result.exit_code == 0, result.output
    assert "files:\n  greet.py\n  sub/x.py\n" in result.output


def test_cli_finish_rejects_a_file_outside_the_repository(branch: Project) -> None:
    result = finish("../outside.py", "--yes")

    assert result.exit_code == 2
    assert "outside the repository" in result.output


def test_cli_finish_summary_names_the_branch_head(branch: Project) -> None:
    result = finish("greet.py", "--dry-run")

    assert f"head: {branch.head()}" in result.output


def test_cli_finish_interrupted_exits_130_and_says_how_to_resume(
    branch: Project, monkeypatch: pytest.MonkeyPatch
) -> None:
    branch.set_state(default_checks=[["PENDING"]])

    def interrupt(seconds: float) -> None:
        raise KeyboardInterrupt

    monkeypatch.setattr(cli.time, "sleep", interrupt)

    result = finish("greet.py", "--yes")

    assert result.exit_code == 130
    assert "interrupted" in result.output
    assert "run the same command again" in result.output


def test_cli_finish_takes_a_directory_with_except_and_modified_only(branch: Project) -> None:
    (branch.path / "README.md").write_text("# Changed\n")
    (branch.path / "notes.txt").write_text("n\n")

    result = finish(".", "--except", "notes.txt", "--dry-run")
    modified = finish(".", "--modified-only", "--dry-run")

    assert "files:\n  README.md\n  greet.py\ntitle:" in result.output
    assert "files:\n  README.md\ntitle:" in modified.output
    assert "commit: would run: git add -- README.md greet.py" in result.output


def test_cli_finish_except_everything_is_a_precondition_error(branch: Project) -> None:
    result = finish(".", "--except", ".", "--yes")

    assert result.exit_code == 2
    assert "no file selected" in result.output


def test_cli_finish_failure_after_the_commit_prints_the_resume_command(branch: Project) -> None:
    branch.set_state(default_checks=[["FAILURE"]])

    result = finish("greet.py", "--yes", "--remote", "github")

    assert result.exit_code == 1
    assert "To resume: ai-rules finish --branch feat/x --remote github" in result.output


def test_cli_finish_failure_before_the_commit_repeats_the_paths(branch: Project) -> None:
    hooks = branch.path.parent / "failing-hooks"
    hooks.mkdir()
    (hooks / "pre-commit").write_text("#!/bin/sh\nexit 1\n")
    (hooks / "pre-commit").chmod(0o755)
    branch.git("config", "core.hooksPath", str(hooks))
    (branch.path / "notes.txt").write_text("n\n")
    (branch.path / "README.md").write_text("# Changed\n")

    result = finish(".", "--except", "notes.txt", "--modified-only", "--yes")

    assert result.exit_code == 1
    assert "To resume: ai-rules finish . --modified-only --except notes.txt --branch feat/x" in result.output


def test_cli_finish_interrupted_prints_the_resume_command(branch: Project, monkeypatch: pytest.MonkeyPatch) -> None:
    branch.set_state(default_checks=[["PENDING"]])

    def interrupt(seconds: float) -> None:
        raise KeyboardInterrupt

    monkeypatch.setattr(cli.time, "sleep", interrupt)

    result = finish("greet.py", "--yes")

    assert result.exit_code == 130
    assert "To resume: ai-rules finish --branch feat/x" in result.output


def test_cli_finish_in_a_terminal_shows_coloured_statuses(branch: Project, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(cli, "_stdout_is_tty", lambda: True)

    result = finish("greet.py", "--yes")

    assert result.exit_code == 0, result.output
    assert "\x1b[32m✓\x1b[0m commit \x1b[32mok\x1b[0m" in result.output
    assert "checks…" in result.output


def test_cli_finish_in_a_terminal_without_color(branch: Project, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(cli, "_stdout_is_tty", lambda: True)

    result = RUNNER.invoke(cli.app, ["--no-log", "--no-color", "finish", "greet.py", "--yes"])

    assert result.exit_code == 0, result.output
    assert "✓ commit ok" in result.output
    assert "\x1b[3" not in result.output
