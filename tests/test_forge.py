"""git and gh access for ai-rules finish and release (spec 0002, C8, C9)."""

from __future__ import annotations

import pytest

from ai_rules.forge import (
    RepoContext,
    addable_paths,
    check_states,
    find_pull_request,
    parse_remote_url,
    release_info,
    remote_ref_sha,
    remote_tag_commit,
    resolve_context,
    run,
    runs_for,
)
from ai_rules.workflow import PreconditionFailed, StepFailed
from tests.forge_fixtures import Project


def context(project: Project, **overrides: str) -> RepoContext:
    return resolve_context(project.path, remote=overrides.get("remote"), base=overrides.get("base"),
                           branch=overrides.get("branch"))


def test_context_uses_the_upstream_remote(project: Project) -> None:
    project.git("remote", "add", "other", str(project.remote))

    ctx = context(project)

    assert ctx == RepoContext(top=project.path, remote="github", base="main", owner_repo="acme/project")


def test_context_uses_the_only_remote_without_upstream(project: Project) -> None:
    project.git("checkout", "-q", "-b", "feat/x")

    assert context(project).remote == "github"


def test_context_asks_for_remote_when_several_and_no_upstream(project: Project) -> None:
    project.git("remote", "add", "other", str(project.remote))
    project.git("checkout", "-q", "-b", "feat/x")

    with pytest.raises(PreconditionFailed, match="--remote"):
        context(project)


def test_context_rejects_an_unknown_remote(project: Project) -> None:
    with pytest.raises(PreconditionFailed, match="nowhere"):
        context(project, remote="nowhere")


def test_context_base_defaults_to_the_github_default_branch(project: Project) -> None:
    project.set_state(default_branch="trunk")

    assert context(project).base == "trunk"
    assert context(project, base="main").base == "main"


def test_context_fails_when_gh_is_not_authenticated(project: Project) -> None:
    project.set_state(authenticated=False)

    with pytest.raises(PreconditionFailed, match="gh auth login"):
        context(project)


def test_context_fails_outside_a_git_repository(project: Project) -> None:
    outside = project.path.parent / "elsewhere"
    outside.mkdir()

    with pytest.raises(PreconditionFailed, match="not a git repository"):
        resolve_context(outside, remote=None, base=None, branch=None)


def test_run_raises_step_failed_with_command_and_stderr(project: Project) -> None:
    with pytest.raises(StepFailed, match=r"git rev-parse nope(.|\n)*nope"):
        run(["git", "rev-parse", "nope"], project.path)


def test_addable_paths_drops_a_staged_deletion_and_keeps_an_unstaged_one(project: Project) -> None:
    (project.path / "a.md").write_text("a\n")
    (project.path / "b.md").write_text("b\n")
    project.git("add", "a.md", "b.md")
    project.git("commit", "-q", "-m", "chore: add a and b")
    project.git("rm", "-q", "a.md")
    (project.path / "b.md").unlink()
    (project.path / "new.md").write_text("new\n")

    assert addable_paths(context(project), ("a.md", "b.md", "new.md")) == ["b.md", "new.md"]


def test_remote_ref_sha_reads_the_remote_not_the_tracking_ref(project: Project) -> None:
    ctx = context(project)
    project.commit_on_branch("main", "b.txt", "b\n")
    project.git("push", "-q", "github", "main")
    project.git("update-ref", "refs/remotes/github/main", "HEAD~1")

    assert remote_ref_sha(ctx, "refs/heads/main") == project.head()
    assert remote_ref_sha(ctx, "refs/heads/absent") is None


def test_find_pull_request_ignores_an_old_merged_pr_of_the_same_branch(project: Project) -> None:
    project.commit_on_branch("feat/x", "a.txt", "a\n")
    old = project.open_pull_request("feat/x")
    project.gh("pr", "merge", str(old), "--merge", "--subject", "s", "--body", "b")
    project.commit_on_branch("feat/x", "c.txt", "c\n")
    ctx = context(project)

    assert find_pull_request(ctx, "feat/x", project.head()) is None


def test_find_pull_request_returns_the_merged_pr_of_this_head(project: Project) -> None:
    project.commit_on_branch("feat/x", "a.txt", "a\n")
    number = project.open_pull_request("feat/x")
    project.gh("pr", "merge", str(number), "--merge", "--subject", "s", "--body", "b")

    pr = find_pull_request(context(project), "feat/x", project.head())

    assert pr is not None
    assert (pr.number, pr.state, pr.merge_sha) == (1, "MERGED", project.remote_sha("refs/heads/main"))


def test_check_states_normalizes_check_runs(project: Project) -> None:
    project.commit_on_branch("feat/x", "a.txt", "a\n")
    project.open_pull_request("feat/x")
    project.set_state(checks={"1": [["PENDING", "SUCCESS", "FAILURE"]]})

    assert check_states(context(project), 1) == ["PENDING", "SUCCESS", "FAILURE"]


def test_remote_tag_commit_dereferences_an_annotated_tag(project: Project) -> None:
    project.git("tag", "-a", "1.0.0", "-m", "1.0.0")
    project.git("push", "-q", "github", "1.0.0")
    ctx = context(project)

    assert remote_tag_commit(ctx, "1.0.0") == project.head()
    assert remote_tag_commit(ctx, "2.0.0") is None


def test_runs_for_normalizes_workflow_runs(project: Project) -> None:
    project.set_state(runs={"abc": [["PENDING", "SUCCESS"]]})

    assert runs_for(context(project), "abc") == ["PENDING", "SUCCESS"]


def test_release_info_is_none_without_a_release(project: Project) -> None:
    assert release_info(context(project), "1.0.0") is None


def test_find_pull_request_without_a_head_returns_the_latest_merged_pr(project: Project) -> None:
    project.commit_on_branch("feat/x", "a.txt", "a\n")
    first = project.open_pull_request("feat/x")
    project.gh("pr", "merge", str(first), "--merge", "--subject", "s", "--body", "b")
    project.commit_on_branch("feat/x", "c.txt", "c\n")
    second = project.open_pull_request("feat/x")
    project.gh("pr", "merge", str(second), "--merge", "--subject", "s", "--body", "b")

    pr = find_pull_request(context(project), "feat/x", None)

    assert pr is not None and pr.number == second



def test_check_states_counts_an_expected_status_context_as_pending(project: Project) -> None:
    project.commit_on_branch("feat/x", "a.txt", "a\n")
    project.open_pull_request("feat/x")
    project.set_state(checks={"1": [["CONTEXT_EXPECTED", "CONTEXT_SUCCESS", "CONTEXT_ERROR"]]})

    assert check_states(context(project), 1) == ["PENDING", "SUCCESS", "ERROR"]


def github_url_remote(project: Project, name: str = "github") -> None:
    """Point *name* to a GitHub URL that git rewrites to the bare remote."""
    project.git("remote", "set-url", name, "git@github.com:acme/project.git")
    project.git("config", f"url.{project.remote}.insteadOf", "git@github.com:acme/project.git")


def test_context_names_the_repository_from_the_remote_when_gh_cannot_choose(project: Project) -> None:
    github_url_remote(project)
    project.git("remote", "add", "fork", "git@github.com:someone/fork.git")
    project.set_state(require_repo_flag=True)

    ctx = context(project)

    assert ctx.owner_repo == "acme/project"
    assert find_pull_request(ctx, "main", project.head()) is None
    assert runs_for(ctx, project.head()) == []
    assert release_info(ctx, "9.9.9") is None


def test_context_checks_gh_auth_only_for_the_remote_host(project: Project) -> None:
    github_url_remote(project)
    project.set_state(other_host_broken=True)

    assert context(project).owner_repo == "acme/project"


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        ("git@github.com:acme/project.git", ("github.com", "acme/project")),
        ("ssh://git@github.com/acme/project.git", ("github.com", "acme/project")),
        ("https://github.com/acme/project", ("github.com", "acme/project")),
        ("https://github.com/acme/project.git", ("github.com", "acme/project")),
        ("/srv/git/project.git", None),
    ],
)
def test_parse_remote_url(url: str, expected: tuple[str, str] | None) -> None:
    assert parse_remote_url(url) == expected
