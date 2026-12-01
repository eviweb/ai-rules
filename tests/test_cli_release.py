"""ai-rules release on the command line (spec 0002, C1-C4, E5)."""

from __future__ import annotations

import pytest
from typer.testing import CliRunner

from ai_rules import cli
from tests.forge_fixtures import Project
from tests.test_release import messages, release_commit

RUNNER = CliRunner()


@pytest.fixture
def ready(project: Project, monkeypatch: pytest.MonkeyPatch) -> Project:
    """A pushed release commit with green CI and both message files, the CLI run from the project."""
    release_commit(project)
    messages(project)
    monkeypatch.chdir(project.path)
    monkeypatch.setattr(cli, "_stdin_is_tty", lambda: True)
    return project


def release(*args: str, answer: str = "") -> object:
    return RUNNER.invoke(cli.app, ["--no-log", "release", *args], input=answer)


def test_cli_release_end_to_end_with_yes(ready: Project) -> None:
    sha = ready.head()

    result = release("1.0.0", "--yes")

    assert result.exit_code == 0, result.output
    assert f"commit: {sha} chore(release): bump version to 1.0.0" in result.output
    assert "release: https://github.com/acme/project/releases/tag/1.0.0" in result.output
    assert ready.remote_sha("refs/tags/1.0.0^{commit}") == sha


def test_cli_release_cancelled_exits_3_and_tags_nothing(ready: Project) -> None:
    result = release("1.0.0", answer="n\n")

    assert result.exit_code == 3
    assert not ready.git("tag", "--list").strip()


def test_cli_release_without_tty_exits_2(ready: Project, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(cli, "_stdin_is_tty", lambda: False)

    result = release("1.0.0")

    assert result.exit_code == 2
    assert "--yes" in result.output


def test_cli_release_dry_run_changes_nothing(ready: Project) -> None:
    result = release("1.0.0", "--dry-run")

    assert result.exit_code == 0, result.output
    assert "tag: would run: git tag -a 1.0.0" in result.output
    assert not ready.git("tag", "--list").strip()


def test_cli_release_precondition_error_exits_2(ready: Project) -> None:
    result = release("v1.0.0", "--yes")

    assert result.exit_code == 2
    assert "Error: version v1.0.0 is not X.Y.Z" in result.output


def test_cli_release_step_failure_exits_1_and_prints_the_pinned_resume_command(ready: Project) -> None:
    sha = ready.head()
    ready.set_state(runs={sha: [["FAILURE"]]})

    result = release("1.0.0", "--yes", "--remote", "github")

    assert result.exit_code == 1
    assert "ci: not all passed" in result.output
    assert f"To resume: ai-rules release 1.0.0 --commit {sha} --remote github" in result.output


def test_cli_release_interrupted_exits_130(ready: Project, monkeypatch: pytest.MonkeyPatch) -> None:
    ready.set_state(runs={ready.head(): [["PENDING"]]})

    def interrupt(seconds: float) -> None:
        raise KeyboardInterrupt

    monkeypatch.setattr(cli.time, "sleep", interrupt)

    result = release("1.0.0", "--yes")

    assert result.exit_code == 130
    assert "To resume: ai-rules release 1.0.0 --commit" in result.output


def test_cli_release_summary_shows_the_first_line_of_both_messages(ready: Project) -> None:
    result = release("1.0.0", "--dry-run")

    assert "tag message: 1.0.0" in result.output
    assert "notes: ### Added" in result.output
