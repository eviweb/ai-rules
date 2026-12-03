"""ai-rules finish: preconditions and steps (spec 0002, F1-F5, C5-C7)."""

from __future__ import annotations

import json

import pytest

from ai_rules.finish import (
    FinishPlan,
    finish_preconditions,
    finish_report,
    finish_steps,
    finish_summary,
    select_files,
)
from ai_rules.forge import RepoContext, resolve_context
from ai_rules.workflow import PreconditionFailed, StepFailed, checks_detail, run_steps
from tests.forge_fixtures import Project

TITLE = "feat: add greeting"


class FakeClock:
    def __init__(self) -> None:
        self.now = 0.0

    def sleep(self, seconds: float) -> None:
        self.now += seconds

    def time(self) -> float:
        return self.now


def prepare(project: Project, branch: str = "feat/x") -> None:
    """A feature branch with one modified and one new file, and both message files."""
    project.git("checkout", "-q", "-b", branch)
    (project.path / "README.md").write_text("# Project\n\nHello.\n")
    (project.path / "greet.py").write_text("print('hello')\n")
    private = project.path / ".private"
    private.mkdir(exist_ok=True)
    (private / "COMMIT_MESSAGE").write_text(f"{TITLE}\n\n- README and greet.py\n")
    (private / "PR_BODY.md").write_text("## Summary\nGreeting.\n")


def context(project: Project, branch: str | None = None) -> RepoContext:
    return resolve_context(project.path, remote=None, base=None, branch=branch)


def plan_for(project: Project, files: list[str], branch: str | None = None) -> tuple[RepoContext, FinishPlan]:
    ctx = context(project, branch)
    return ctx, finish_preconditions(ctx, branch, files)


def finish(project: Project, files: list[str], branch: str | None = None,
           clock: FakeClock | None = None, steps_slice: slice = slice(None)) -> list[str]:
    ctx, plan = plan_for(project, files, branch)
    clock = clock or FakeClock()
    lines: list[str] = []
    steps = finish_steps(ctx, plan, poll_interval=5, registration_timeout=60, sleep=clock.sleep, clock=clock.time)
    run_steps(steps[steps_slice], dry_run=False, echo=lines.append)
    return lines


def branch_exists(project: Project, branch: str) -> bool:
    return bool(project.git("branch", "--list", branch).strip())


# --- end to end ---


def test_finish_commits_pushes_merges_updates_the_base_and_deletes_the_branch(project: Project) -> None:
    prepare(project)

    finish(project, ["README.md", "greet.py"])

    merge = project.remote_sha("refs/heads/main")
    parents = project.git("rev-list", "--parents", "-n", "1", merge).split()
    message = project.git("log", "-1", "--format=%B", merge)
    assert len(parents) == 3
    assert message.startswith(f"Merge pull request from acme/feat/x\n\n{TITLE}")
    assert project.git("branch", "--show-current").strip() == "main"
    assert project.head() == merge
    assert not branch_exists(project, "feat/x")
    assert project.remote_sha("refs/heads/feat/x") is None
    pr = project.state()["prs"][0]
    assert (pr["title"], pr["body"], pr["state"]) == (TITLE, "## Summary\nGreeting.\n", "MERGED")
    assert "Signed-off-by: Test <test@example.org>" in project.git("log", "-1", "--format=%B", parents[2])


def test_finish_never_passes_force_or_capital_d(project: Project) -> None:
    prepare(project)

    finish(project, ["README.md", "greet.py"])

    calls = project.git_calls() + project.gh_calls()
    forbidden = {"--force", "-f", "-D", "--force-with-lease", "--admin"}
    assert not [call for call in calls if forbidden & set(call)]
    assert ["add", "--", "README.md", "greet.py"] in calls
    assert ["commit", "-s", "-F", ".private/COMMIT_MESSAGE"] in calls


def test_finish_report_gives_the_pull_request_url_and_the_merge_commit(project: Project) -> None:
    prepare(project)
    finish(project, ["README.md", "greet.py"])
    ctx, plan = plan_for(project, [], branch="feat/x")

    report = finish_report(ctx, plan)

    assert report == [
        "pull request: https://github.com/acme/project/pull/1",
        f"merge commit: {project.remote_sha('refs/heads/main')}",
    ]


# --- preconditions (F1, F2) ---


def test_finish_preconditions_reject_the_base_branch(project: Project) -> None:
    prepare(project)
    project.git("checkout", "-q", "main")

    with pytest.raises(PreconditionFailed, match="base"):
        plan_for(project, ["README.md"])


def test_finish_preconditions_reject_an_empty_commit_message(project: Project) -> None:
    prepare(project)
    (project.path / ".private" / "COMMIT_MESSAGE").write_text("\n")

    with pytest.raises(PreconditionFailed, match="COMMIT_MESSAGE"):
        plan_for(project, ["README.md"])


def test_finish_preconditions_reject_a_missing_pr_body(project: Project) -> None:
    prepare(project)
    (project.path / ".private" / "PR_BODY.md").unlink()

    with pytest.raises(PreconditionFailed, match="PR_BODY.md"):
        plan_for(project, ["README.md"])


def test_finish_preconditions_reject_staged_files_outside_the_list(project: Project) -> None:
    prepare(project)
    project.git("add", "greet.py")

    with pytest.raises(PreconditionFailed, match="greet.py"):
        plan_for(project, ["README.md"])


def test_finish_preconditions_reject_an_unchanged_listed_file(project: Project) -> None:
    prepare(project)

    with pytest.raises(PreconditionFailed, match=".gitignore"):
        plan_for(project, ["README.md", ".gitignore"])


def test_finish_preconditions_require_a_file_when_there_is_nothing_committed(project: Project) -> None:
    prepare(project)

    with pytest.raises(PreconditionFailed, match="no file"):
        plan_for(project, [])


def test_finish_takes_the_title_from_the_first_line_of_the_commit_message(project: Project) -> None:
    prepare(project)

    _, plan = plan_for(project, ["README.md"])

    assert (plan.branch, plan.title, plan.files) == ("feat/x", TITLE, ("README.md",))


# --- resuming (C5, C6) ---


def test_finish_push_failure_stops_and_rerun_resumes_at_push(project: Project) -> None:
    prepare(project)
    hook = project.remote / "hooks" / "pre-receive"
    hook.write_text("#!/bin/sh\necho refused >&2\nexit 1\n")
    hook.chmod(0o755)
    project.git("--git-dir", str(project.remote), "config", "core.hooksPath", str(hook.parent))

    with pytest.raises(StepFailed, match="push"):
        finish(project, ["README.md", "greet.py"])
    hook.unlink()
    lines = finish(project, ["README.md", "greet.py"])

    assert lines[0] == "commit: done"
    assert project.state()["prs"][0]["state"] == "MERGED"


def test_finish_commit_step_is_done_after_a_hook_rewrote_the_message(project: Project) -> None:
    prepare(project)
    finish(project, ["README.md", "greet.py"], steps_slice=slice(0, 1))
    project.git("commit", "-q", "--amend", "-m", "feat: ✨ add greeting")

    lines = finish(project, ["README.md", "greet.py"], steps_slice=slice(0, 1))

    assert lines == ["commit: done"]


def test_finish_rerun_after_merge_resumes_at_update_base(project: Project) -> None:
    prepare(project)
    finish(project, ["README.md", "greet.py"], steps_slice=slice(0, 5))

    lines = finish(project, ["README.md", "greet.py"])

    assert lines == ["commit: done", "push: done", "pull request: done", "checks: done", "merge: done",
                     "update base: ok", "delete branch: ok"]
    assert project.git("branch", "--show-current").strip() == "main"


def test_finish_rerun_from_the_base_with_the_branch_option(project: Project) -> None:
    prepare(project)
    finish(project, ["README.md", "greet.py"], steps_slice=slice(0, 6))
    assert project.git("branch", "--show-current").strip() == "main"

    lines = finish(project, [], branch="feat/x")

    assert lines[:6] == ["commit: done", "push: done", "pull request: done", "checks: done", "merge: done",
                         "update base: done"]
    assert not branch_exists(project, "feat/x")


def test_finish_with_a_reused_branch_name_opens_a_new_pull_request(project: Project) -> None:
    project.commit_on_branch("feat/x", "old.txt", "old\n")
    old = project.open_pull_request("feat/x")
    project.gh("pr", "merge", str(old), "--merge", "--subject", "s", "--body", "b")
    (project.path / ".private").mkdir()
    (project.path / ".private" / "COMMIT_MESSAGE").write_text(f"{TITLE}\n")
    (project.path / ".private" / "PR_BODY.md").write_text("Body\n")
    (project.path / "greet.py").write_text("print('hello')\n")

    finish(project, ["greet.py"])

    assert [pr["state"] for pr in project.state()["prs"]] == ["MERGED", "MERGED"]
    assert "greet.py" in project.git("ls-tree", "--name-only", "HEAD")


# --- pull request update (F4.3) ---

NEW_TITLE = "fix: greet by name"
NEW_BODY = "## Summary\nGreets by name.\n"


def pr_edit_calls(project: Project) -> list[list[str]]:
    return [call for call in project.gh_calls() if call[:2] == ["pr", "edit"]]


def reword(project: Project, title: str = NEW_TITLE, body: str = NEW_BODY) -> None:
    """A second change on the branch, with a new commit message and pull request body."""
    (project.path / "greet.py").write_text("print('hello, name')\n")
    (project.path / ".private" / "COMMIT_MESSAGE").write_text(f"{title}\n\n- greet.py\n")
    (project.path / ".private" / "PR_BODY.md").write_text(body)


def test_finish_updates_the_title_and_body_of_the_open_pull_request_after_a_new_commit(project: Project) -> None:
    prepare(project)
    finish(project, ["README.md", "greet.py"], steps_slice=slice(0, 3))
    reword(project)

    lines = finish(project, ["greet.py"], steps_slice=slice(0, 3))

    pr = project.state()["prs"][0]
    assert (pr["title"], pr["body"]) == (NEW_TITLE, NEW_BODY)
    assert len(project.state()["prs"]) == 1
    assert lines[2].startswith("pull request: ok")


def test_finish_leaves_an_up_to_date_pull_request_alone(project: Project) -> None:
    prepare(project)
    finish(project, ["README.md", "greet.py"], steps_slice=slice(0, 3))

    lines = finish(project, [], steps_slice=slice(0, 3))

    assert lines == ["commit: done", "push: done", "pull request: done"]
    assert pr_edit_calls(project) == []


def test_finish_ignores_line_ending_and_trailing_whitespace_differences_in_the_body(project: Project) -> None:
    prepare(project)
    finish(project, ["README.md", "greet.py"], steps_slice=slice(0, 3))
    state = project.state()
    state["prs"][0]["body"] = "## Summary\r\nGreeting."
    project.gh_state.write_text(json.dumps(state))

    lines = finish(project, [], steps_slice=slice(0, 3))

    assert lines[2] == "pull request: done"
    assert pr_edit_calls(project) == []


def test_finish_does_not_edit_a_merged_pull_request_on_resume(project: Project) -> None:
    prepare(project)
    finish(project, ["README.md", "greet.py"], steps_slice=slice(0, 5))
    (project.path / ".private" / "PR_BODY.md").write_text(NEW_BODY)

    lines = finish(project, [])

    assert lines[2] == "pull request: done"
    assert pr_edit_calls(project) == []


def test_finish_summary_announces_that_the_pull_request_will_be_updated(project: Project) -> None:
    prepare(project)
    finish(project, ["README.md", "greet.py"], steps_slice=slice(0, 3))
    reword(project)
    ctx, plan = plan_for(project, ["greet.py"])

    summary = finish_summary(ctx, plan)

    assert "pull request: #1 will get the new title and body" in summary


def test_finish_summary_says_a_pull_request_will_be_opened_when_there_is_none(project: Project) -> None:
    prepare(project)
    ctx, plan = plan_for(project, ["README.md", "greet.py"])

    assert "pull request: will be opened" in finish_summary(ctx, plan)


def test_finish_dry_run_shows_the_pull_request_edit(project: Project) -> None:
    prepare(project)
    finish(project, ["README.md", "greet.py"], steps_slice=slice(0, 3))
    reword(project)
    ctx, plan = plan_for(project, ["greet.py"])
    lines: list[str] = []
    steps = finish_steps(ctx, plan, poll_interval=5, registration_timeout=60, sleep=lambda s: None,
                         clock=lambda: 0.0)

    run_steps(steps, dry_run=True, echo=lines.append)

    assert any(line.startswith("pull request: would run: gh pr edit 1 --title") for line in lines)


# --- checks (F4.4) ---


def test_finish_checks_fail_stops_before_merge(project: Project) -> None:
    prepare(project)
    project.set_state(default_checks=[["PENDING"], ["SUCCESS", "FAILURE"]])

    with pytest.raises(StepFailed, match="FAILURE"):
        finish(project, ["README.md", "greet.py"])

    assert project.state()["prs"][0]["state"] == "OPEN"


def test_finish_waits_for_checks_to_register_and_complete(project: Project) -> None:
    prepare(project)
    project.set_state(default_checks=[[], [], ["PENDING"], ["SUCCESS", "SKIPPED"]])

    finish(project, ["README.md", "greet.py"])

    assert project.state()["prs"][0]["state"] == "MERGED"


def test_finish_no_check_registered_stops_after_the_timeout(project: Project) -> None:
    prepare(project)
    project.set_state(default_checks=[[]])
    clock = FakeClock()

    with pytest.raises(StepFailed, match="no check"):
        finish(project, ["README.md", "greet.py"], clock=clock)

    assert 60 <= clock.now <= 65


# --- base and branch (F4.6, F4.7) ---


def test_finish_update_base_fails_when_head_is_not_the_remote_base(project: Project) -> None:
    prepare(project)
    ctx, plan = plan_for(project, ["README.md", "greet.py"])
    steps = finish_steps(ctx, plan, poll_interval=5, registration_timeout=60, sleep=lambda s: None,
                         clock=lambda: 0.0)
    run_steps(steps[:5], dry_run=False, echo=lambda line: None)
    project.git("checkout", "-q", "main")

    with pytest.raises(StepFailed, match="update base"):
        steps[5].check()


def test_finish_remote_branch_already_deleted_by_github_is_done(project: Project) -> None:
    prepare(project)
    project.set_state(auto_delete_head_branch=True)

    finish(project, ["README.md", "greet.py"])

    calls = project.git_calls()
    assert not [call for call in calls if "--delete" in call]
    assert not branch_exists(project, "feat/x")


def test_finish_dry_run_lists_commands_and_changes_nothing(project: Project) -> None:
    prepare(project)
    ctx, plan = plan_for(project, ["README.md", "greet.py"])
    lines: list[str] = []
    steps = finish_steps(ctx, plan, poll_interval=5, registration_timeout=60, sleep=lambda s: None,
                         clock=lambda: 0.0)

    run_steps(steps, dry_run=True, echo=lines.append)

    assert "commit: would run: git commit -s -F .private/COMMIT_MESSAGE" in lines
    assert "push: would run: git push -u github feat/x" in lines
    assert project.state().get("prs", []) == []
    assert project.remote_sha("refs/heads/feat/x") is None


# --- path selection (F1b) ---


def changes_with_subdirectory(project: Project) -> RepoContext:
    prepare(project)
    (project.path / "sub").mkdir()
    (project.path / "sub" / "a.py").write_text("a = 1\n")
    return context(project)


def test_select_a_directory_takes_every_changed_new_and_untracked_file_under_it(project: Project) -> None:
    ctx = changes_with_subdirectory(project)

    assert select_files(ctx, (".",)) == ("README.md", "greet.py", "sub/a.py")
    assert select_files(ctx, ("sub",)) == ("sub/a.py",)


def test_select_never_takes_ignored_files(project: Project) -> None:
    ctx = changes_with_subdirectory(project)

    assert not [path for path in select_files(ctx, (".",)) if path.startswith(".private")]


def test_select_modified_only_drops_new_files(project: Project) -> None:
    ctx = changes_with_subdirectory(project)

    assert select_files(ctx, (".",), modified_only=True) == ("README.md",)


def test_select_except_drops_a_file_and_every_file_under_a_directory(project: Project) -> None:
    ctx = changes_with_subdirectory(project)

    assert select_files(ctx, (".",), excluded=("greet.py", "sub")) == ("README.md",)


def test_select_except_does_not_drop_a_file_sharing_a_prefix(project: Project) -> None:
    ctx = changes_with_subdirectory(project)
    (project.path / "subway.py").write_text("x = 1\n")

    assert select_files(ctx, (".",), excluded=("sub",)) == ("README.md", "greet.py", "subway.py")


def test_select_takes_a_deleted_file(project: Project) -> None:
    prepare(project)
    (project.path / "README.md").unlink()

    assert select_files(context(project), (".",)) == ("README.md", "greet.py")


def test_finish_preconditions_select_files_from_a_directory(project: Project) -> None:
    changes_with_subdirectory(project)

    _, plan = plan_for(project, ["."])

    assert plan.files == ("README.md", "greet.py", "sub/a.py")


def test_finish_preconditions_reject_an_empty_selection(project: Project) -> None:
    prepare(project)
    ctx = context(project)

    with pytest.raises(PreconditionFailed, match="no file selected"):
        finish_preconditions(ctx, None, ["."], excluded=("README.md", "greet.py"))


def test_finish_commits_a_deletion_selected_by_directory(project: Project) -> None:
    prepare(project)
    (project.path / "README.md").unlink()

    finish(project, ["."])

    assert "README.md" not in project.git("ls-tree", "--name-only", "HEAD")
    assert "greet.py" in project.git("ls-tree", "--name-only", "HEAD")


def test_finish_commits_a_deletion_already_staged_with_git_rm(project: Project) -> None:
    prepare(project)
    project.git("rm", "-q", "-f", "README.md")

    finish(project, ["."])

    assert "README.md" not in project.git("ls-tree", "--name-only", "HEAD")
    assert "greet.py" in project.git("ls-tree", "--name-only", "HEAD")


def test_finish_commits_only_a_staged_deletion_without_git_add(project: Project) -> None:
    prepare(project)
    (project.path / "greet.py").unlink()
    project.git("rm", "-q", "-f", "README.md")

    finish(project, ["README.md"])

    assert "README.md" not in project.git("ls-tree", "--name-only", "HEAD")
    assert not [call for call in project.git_calls() if call[:1] == ["add"]]


# --- progress (checks) ---


@pytest.mark.parametrize(
    ("states", "elapsed", "expected"),
    [
        ([], 5, "waiting for checks to appear (5 s)"),
        (["PENDING", "PENDING", "SUCCESS"], 65, "2 pending, 1 passed (1 min 05 s)"),
        (["SUCCESS", "SKIPPED", "FAILURE"], 160, "2 passed, 1 failed (2 min 40 s)"),
    ],
)
def test_checks_detail_counts_states_and_elapsed_time(states: list[str], elapsed: float, expected: str) -> None:
    assert checks_detail(states, elapsed) == expected


def test_finish_checks_step_reports_its_progress(project: Project) -> None:
    prepare(project)
    project.set_state(default_checks=[[], ["PENDING"], ["SUCCESS"]])
    ctx, plan = plan_for(project, ["README.md", "greet.py"])
    clock = FakeClock()
    progress: list[tuple[str, str]] = []
    steps = finish_steps(ctx, plan, poll_interval=5, registration_timeout=60, sleep=clock.sleep, clock=clock.time,
                         on_progress=lambda name, detail: progress.append((name, detail)))

    run_steps(steps[:4], dry_run=False, echo=lambda line: None)

    assert progress == [
        ("checks", "waiting for checks to appear (0 s)"),
        ("checks", "1 pending (5 s)"),
        ("checks", "1 passed (10 s)"),
    ]


def test_finish_names_the_repository_in_every_gh_call_when_there_are_several_remotes(project: Project) -> None:
    from tests.test_forge import github_url_remote

    github_url_remote(project)
    project.git("remote", "add", "fork", "git@github.com:someone/fork.git")
    project.set_state(require_repo_flag=True)
    prepare(project)
    ctx = resolve_context(project.path, remote="github", base=None, branch=None)
    plan = finish_preconditions(ctx, None, ["README.md", "greet.py"])
    clock = FakeClock()

    run_steps(finish_steps(ctx, plan, poll_interval=5, registration_timeout=60, sleep=clock.sleep, clock=clock.time),
              dry_run=False, echo=lambda line: None)

    assert project.state()["prs"][0]["state"] == "MERGED"
