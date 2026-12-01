"""ai-rules release: preconditions and steps (spec 0002, E1-E5, C5-C7)."""

from __future__ import annotations

import subprocess

import pytest

from ai_rules.forge import RepoContext, resolve_context
from ai_rules.release import ReleasePlan, release_preconditions, release_report, release_steps
from ai_rules.workflow import PreconditionFailed, StepFailed, run_steps
from tests.forge_fixtures import Project

NOTES = "### Added\n\n- Something\n"


class FakeClock:
    def __init__(self) -> None:
        self.now = 0.0

    def sleep(self, seconds: float) -> None:
        self.now += seconds

    def time(self) -> float:
        return self.now


def release_commit(project: Project, version: str = "1.0.0", changelog: bool = True) -> str:
    """Commit VERSION (and CHANGELOG) on main, push it, mark its CI green; return the commit."""
    (project.path / "VERSION").write_text(f"{version}\n")
    heading = f"## [{version}] - 2026-11-30\n\n{NOTES}" if changelog else "## [Unreleased]\n"
    (project.path / "CHANGELOG.md").write_text(f"# Changelog\n\n{heading}")
    project.git("add", "VERSION", "CHANGELOG.md")
    project.git("commit", "-q", "-m", f"chore(release): bump version to {version}")
    project.git("push", "-q", "github", "main")
    sha = project.head()
    runs = project.state().get("runs", {})
    runs[sha] = [["SUCCESS"]]
    project.set_state(runs=runs)
    return sha


def messages(project: Project) -> None:
    private = project.path / ".private"
    private.mkdir(exist_ok=True)
    (private / "TAGGING_MESSAGE").write_text("1.0.0\n\nFirst release.\n")
    (private / "RELEASE_MESSAGE").write_text(NOTES)


def context(project: Project) -> RepoContext:
    return resolve_context(project.path, remote=None, base=None, branch=None)


def plan_for(project: Project, version: str = "1.0.0", commit: str | None = None) -> tuple[RepoContext, ReleasePlan]:
    ctx = context(project)
    return ctx, release_preconditions(ctx, version, commit)



def release(project: Project, version: str = "1.0.0", commit: str | None = None,
            clock: FakeClock | None = None) -> list[str]:
    ctx, plan = plan_for(project, version, commit)
    clock = clock or FakeClock()
    lines: list[str] = []
    steps = release_steps(ctx, plan, poll_interval=5, registration_timeout=60, sleep=clock.sleep, clock=clock.time)
    run_steps(steps, dry_run=False, echo=lines.append)
    return lines


def remote_tag_target(project: Project, tag: str) -> str | None:
    return project.remote_sha(f"refs/tags/{tag}^{{commit}}")


# --- end to end ---


def test_release_tags_the_commit_pushes_the_tag_and_publishes_the_release(project: Project) -> None:
    sha = release_commit(project)
    messages(project)

    lines = release(project)

    assert lines == ["ci: done", "tag: ok", "push tag: ok", "release: ok"]
    assert project.git("cat-file", "-t", "1.0.0").strip() == "tag"
    assert project.git("rev-parse", "1.0.0^{commit}").strip() == sha
    assert remote_tag_target(project, "1.0.0") == sha
    published = project.state()["releases"]["1.0.0"]
    assert (published["name"], published["body"], published["isDraft"]) == ("1.0.0", NOTES, False)


def test_release_report_gives_the_url_the_tag_and_the_commit(project: Project) -> None:
    sha = release_commit(project)
    messages(project)
    release(project)
    ctx, plan = plan_for(project)

    assert release_report(ctx, plan) == [
        "release: https://github.com/acme/project/releases/tag/1.0.0",
        "tag: 1.0.0",
        f"commit: {sha}",
    ]


def test_release_never_forces_and_tags_with_the_message_file(project: Project) -> None:
    sha = release_commit(project)
    messages(project)

    release(project)

    calls = project.git_calls() + project.gh_calls()
    assert not [call for call in calls if {"--force", "-f", "-d", "--delete"} & set(call)]
    assert ["tag", "-a", "1.0.0", "-F", ".private/TAGGING_MESSAGE", sha] in calls
    assert ["push", "github", "refs/tags/1.0.0"] in calls


def test_release_rerun_reports_every_step_done(project: Project) -> None:
    release_commit(project)
    messages(project)
    release(project)

    assert release(project) == ["ci: done", "tag: done", "push tag: done", "release: done"]


# --- preconditions (E1-E3) ---


@pytest.mark.parametrize("version", ["v1.0.0", "1.0.0-dev", "1.0", "1.0.0.1"])
def test_release_rejects_a_version_that_is_not_x_y_z(project: Project, version: str) -> None:
    release_commit(project)
    messages(project)

    with pytest.raises(PreconditionFailed, match="X.Y.Z"):
        plan_for(project, version)


@pytest.mark.parametrize("name", ["TAGGING_MESSAGE", "RELEASE_MESSAGE"])
def test_release_requires_both_message_files(project: Project, name: str) -> None:
    release_commit(project)
    messages(project)
    (project.path / ".private" / name).write_text("  \n")

    with pytest.raises(PreconditionFailed, match=name):
        plan_for(project)


def test_release_stops_when_the_local_base_is_behind_the_remote_base(project: Project) -> None:
    sha = release_commit(project)
    messages(project)
    project.git("reset", "-q", "--hard", "HEAD~1")
    behind = project.head()

    with pytest.raises(PreconditionFailed) as error:
        plan_for(project)

    assert sha[:12] in str(error.value) and behind[:12] in str(error.value)


def test_release_stops_when_head_is_not_the_base(project: Project) -> None:
    release_commit(project)
    messages(project)
    project.git("checkout", "-q", "-b", "other")
    (project.path / "x.txt").write_text("x\n")
    project.git("add", "x.txt")
    project.git("commit", "-q", "-m", "x")

    with pytest.raises(PreconditionFailed, match="HEAD"):
        plan_for(project)


def test_release_stops_when_version_at_the_commit_is_not_the_version(project: Project) -> None:
    release_commit(project, version="1.0.0-dev")
    messages(project)

    with pytest.raises(PreconditionFailed, match="1.0.0-dev"):
        plan_for(project)


def test_release_stops_without_the_changelog_section(project: Project) -> None:
    release_commit(project, changelog=False)
    messages(project)

    with pytest.raises(PreconditionFailed, match=r"## \[1.0.0\]"):
        plan_for(project)


def test_release_stops_untouched_when_the_local_tag_is_on_another_commit(project: Project) -> None:
    release_commit(project)
    messages(project)
    project.git("tag", "-a", "1.0.0", "-m", "old", "HEAD~1")
    before = project.git("rev-parse", "1.0.0").strip()

    with pytest.raises(PreconditionFailed, match="another commit"):
        plan_for(project)

    assert project.git("rev-parse", "1.0.0").strip() == before


def test_release_stops_untouched_when_the_remote_tag_is_on_another_commit(project: Project) -> None:
    release_commit(project)
    messages(project)
    project.git("tag", "-a", "1.0.0", "-m", "old", "HEAD~1")
    project.git("push", "-q", "github", "refs/tags/1.0.0")
    project.git("tag", "-d", "1.0.0")
    before = remote_tag_target(project, "1.0.0")

    with pytest.raises(PreconditionFailed, match="another commit"):
        plan_for(project)

    assert remote_tag_target(project, "1.0.0") == before


# --- steps (E4) ---


def test_release_ci_failure_stops_before_tagging(project: Project) -> None:
    sha = release_commit(project)
    messages(project)
    project.set_state(runs={sha: [["PENDING"], ["SUCCESS", "FAILURE"]]})

    with pytest.raises(StepFailed, match="FAILURE"):
        release(project)

    assert not project.git("tag", "--list", "1.0.0").strip()


def test_release_waits_for_ci_to_appear_and_finish(project: Project) -> None:
    sha = release_commit(project)
    messages(project)
    project.set_state(runs={sha: [[], ["PENDING"], ["SUCCESS"]]})

    assert release(project)[0] == "ci: ok"


def test_release_no_ci_run_stops_after_the_timeout(project: Project) -> None:
    sha = release_commit(project)
    messages(project)
    project.set_state(runs={sha: [[]]})
    clock = FakeClock()

    with pytest.raises(StepFailed, match="no workflow run"):
        release(project, clock=clock)

    assert 60 <= clock.now <= 65


def test_release_tag_already_on_the_commit_is_done(project: Project) -> None:
    sha = release_commit(project)
    messages(project)
    project.git("tag", "-a", "1.0.0", "-m", "1.0.0", sha)

    lines = release(project)

    assert lines[1] == "tag: done"


def test_release_existing_release_on_the_tag_is_done(project: Project) -> None:
    release_commit(project)
    messages(project)
    release(project)
    project.gh_calls()

    assert release(project)[-1] == "release: done"
    assert not [call for call in project.state()["calls"][-6:] if call[:2] == ["release", "create"]]


def test_release_tag_failure_stops_with_the_git_message(project: Project) -> None:
    release_commit(project)
    messages(project)
    project.git("config", "user.signingkey", "ABCDEF")
    project.git("config", "gpg.program", "false")

    with pytest.raises(StepFailed, match="git tag -s"):
        release(project)

    assert not project.git("tag", "--list", "1.0.0").strip()


def test_release_tags_the_explicit_commit_not_head(project: Project) -> None:
    first = release_commit(project, version="1.0.0")
    release_commit(project, version="1.1.0-dev")
    messages(project)

    release(project, commit=first)

    assert remote_tag_target(project, "1.0.0") == first
    assert project.head() != first


def test_release_dry_run_lists_commands_and_changes_nothing(project: Project) -> None:
    sha = release_commit(project)
    messages(project)
    ctx, plan = plan_for(project)
    lines: list[str] = []
    steps = release_steps(ctx, plan, poll_interval=5, registration_timeout=60, sleep=lambda s: None,
                          clock=lambda: 0.0)

    run_steps(steps, dry_run=True, echo=lines.append)

    assert f"tag: would run: git tag -a 1.0.0 -F .private/TAGGING_MESSAGE {sha}" in lines
    assert "push tag: would run: git push github refs/tags/1.0.0" in lines
    assert not project.git("tag", "--list").strip()
    assert "1.0.0" not in project.state().get("releases", {})


def test_release_signs_the_tag_and_verifies_it_when_a_signing_key_is_configured(project: Project) -> None:
    key = project.path.parent / "signing-key"
    subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", "test", "-f", str(key)], check=True)
    allowed = project.path.parent / "allowed-signers"
    allowed.write_text(f"test@example.org {(key.with_suffix('.pub')).read_text()}")
    for name, value in (("gpg.format", "ssh"), ("user.signingkey", str(key)),
                        ("gpg.ssh.allowedSignersFile", str(allowed))):
        project.git("config", name, value)
    sha = release_commit(project)
    messages(project)

    release(project)

    assert ["tag", "-s", "1.0.0", "-F", ".private/TAGGING_MESSAGE", sha] in project.git_calls()
    assert "-----BEGIN SSH SIGNATURE-----" in project.git("cat-file", "-p", "1.0.0")


def test_release_names_the_repository_in_every_gh_call_when_there_are_several_remotes(project: Project) -> None:
    from tests.test_forge import github_url_remote

    github_url_remote(project)
    project.git("remote", "add", "fork", "git@github.com:someone/fork.git")
    project.set_state(require_repo_flag=True)
    release_commit(project)
    messages(project)

    release(project)

    assert project.state()["releases"]["1.0.0"]["isDraft"] is False
