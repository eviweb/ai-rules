"""``ai-rules finish``: commit, push, pull request, checks, merge, update the base, delete the branch.

Spec ``docs/specs/0002-finish-and-release-commands.md`` (F1-F5). The state is
read again from git and GitHub at every step, so a second run resumes where
the first one stopped.
"""

from __future__ import annotations

import shlex
from collections.abc import Callable
from dataclasses import dataclass

from ai_rules.forge import (
    PullRequest,
    RepoContext,
    changed_paths,
    check_states,
    current_branch,
    find_pull_request,
    head_sha,
    is_ancestor,
    local_ref_sha,
    remote_ref_sha,
    run,
    staged_paths,
    status_entries,
)
from ai_rules.workflow import PreconditionFailed, Step, StepFailed

COMMIT_MESSAGE = ".private/COMMIT_MESSAGE"
PR_BODY = ".private/PR_BODY.md"
PASSED_CHECK_STATES = frozenset({"SUCCESS", "NEUTRAL", "SKIPPED"})
CHECKS_POLL_INTERVAL = 5.0
CHECKS_REGISTRATION_TIMEOUT = 60.0


@dataclass(frozen=True)
class FinishPlan:
    branch: str
    files: tuple[str, ...]
    title: str
    owner: str


def _read_message(ctx: RepoContext, relative: str) -> str:
    path = ctx.top / relative
    text = path.read_text() if path.is_file() else ""
    if not text.strip():
        raise PreconditionFailed(f"{relative} is missing or empty: write it before finishing the branch")
    return text


class _State:
    """Reads of the branch state shared by the preconditions and the steps."""

    def __init__(self, ctx: RepoContext, plan: FinishPlan) -> None:
        self.ctx = ctx
        self.plan = plan

    def local_head(self) -> str | None:
        return local_ref_sha(self.ctx, f"refs/heads/{self.plan.branch}")

    def remote_head(self) -> str | None:
        return remote_ref_sha(self.ctx, f"refs/heads/{self.plan.branch}")

    def pending_changes(self) -> bool:
        if current_branch(self.ctx) != self.plan.branch:
            return False
        return bool(staged_paths(self.ctx) or changed_paths(self.ctx, self.plan.files))

    def pull_request(self) -> PullRequest | None:
        """The pull request of this work; a merged one does not count while changes are pending."""
        pr = find_pull_request(self.ctx, self.plan.branch, self.local_head() or self.remote_head())
        if pr is not None and pr.state == "MERGED" and self.pending_changes():
            return None
        return pr

    def merged(self) -> PullRequest | None:
        pr = self.pull_request()
        return pr if pr is not None and pr.state == "MERGED" else None

    def committed(self) -> bool:
        """Nothing left to commit and the branch has commits the base does not have."""
        if self.pending_changes():
            return False
        head = self.local_head()
        base = local_ref_sha(self.ctx, f"refs/remotes/{self.ctx.remote}/{self.ctx.base}") or local_ref_sha(
            self.ctx, f"refs/heads/{self.ctx.base}"
        )
        return head is not None and base is not None and head != base and not is_ancestor(self.ctx, head, base)

    def base_updated(self, merge_sha: str) -> bool:
        if current_branch(self.ctx) != self.ctx.base:
            return False
        head = head_sha(self.ctx)
        return head == remote_ref_sha(self.ctx, f"refs/heads/{self.ctx.base}") and is_ancestor(
            self.ctx, merge_sha, head
        )


UNTRACKED = "??"


def _under(path: str, directory: str) -> bool:
    directory = directory.rstrip("/")
    return directory in (".", "") or path == directory or path.startswith(directory + "/")


def select_files(
    ctx: RepoContext, paths: tuple[str, ...], *, modified_only: bool = False, excluded: tuple[str, ...] = ()
) -> tuple[str, ...]:
    """F1b: the changed files under *paths*, minus new files (*modified_only*) and anything under *excluded*.

    All paths are relative to the repository top; ignored files are never selected.
    """
    return tuple(sorted({
        path
        for code, path in status_entries(ctx, paths)
        if not (modified_only and code == UNTRACKED) and not any(_under(path, skip) for skip in excluded)
    }))


def finish_preconditions(
    ctx: RepoContext,
    branch: str | None,
    paths: list[str],
    *,
    modified_only: bool = False,
    excluded: tuple[str, ...] = (),
) -> FinishPlan:
    """Check F1, F1b and F2 and return the plan; *paths* are relative to the repository top."""
    current = current_branch(ctx)
    branch = branch or current
    if not branch:
        raise PreconditionFailed("HEAD is detached: check out the branch or pass --branch")
    if branch == ctx.base:
        raise PreconditionFailed(f"{branch} is the base branch: check out the feature branch or pass --branch")
    title = _read_message(ctx, COMMIT_MESSAGE).strip().splitlines()[0].strip()
    _read_message(ctx, PR_BODY)
    files = select_files(ctx, tuple(paths), modified_only=modified_only, excluded=excluded)
    plan = FinishPlan(branch=branch, files=files, title=title, owner=ctx.owner_repo.split("/")[0])

    state = _State(ctx, plan)
    if state.merged() is not None:
        return plan
    if current != branch:
        raise PreconditionFailed(f"check out {branch} first (current branch: {current or 'detached HEAD'})")
    outside = [path for path in staged_paths(ctx) if path not in plan.files]
    if outside:
        raise PreconditionFailed(f"staged files not selected: {', '.join(outside)}: select them or unstage them")
    if not state.committed():
        if not paths:
            raise PreconditionFailed("no file or directory given and nothing committed on the branch yet")
        unchanged = [path for path in paths if not status_entries(ctx, (path,))]
        if unchanged:
            raise PreconditionFailed(f"paths without changes: {', '.join(unchanged)}")
        if not plan.files:
            raise PreconditionFailed("no file selected: check --except and --modified-only")
    return plan


def finish_summary(ctx: RepoContext, plan: FinishPlan) -> list[str]:
    state = _State(ctx, plan)
    return [
        f"repository: {ctx.owner_repo} (remote {ctx.remote})",
        f"branch: {plan.branch} -> {ctx.base}",
        f"head: {state.local_head() or state.remote_head() or '(deleted)'}",
        *(["files:", *(f"  {path}" for path in plan.files)] if plan.files else ["files: (already committed)"]),
        f"title: {plan.title}",
    ]


def finish_steps(
    ctx: RepoContext,
    plan: FinishPlan,
    *,
    poll_interval: float,
    registration_timeout: float,
    sleep: Callable[[float], None],
    clock: Callable[[], float],
    on_progress: Callable[[str, str], None] = lambda name, detail: None,
) -> list[Step]:
    """The seven steps of F4, in order; *on_progress* receives the progress of the long steps."""
    state = _State(ctx, plan)
    branch, remote, base = plan.branch, ctx.remote, ctx.base
    before: dict[str, str | None] = {}

    def git(*args: str) -> None:
        run(["git", *args], ctx.top)

    def run_all(commands: Callable[[], list[list[str]]]) -> Callable[[], None]:
        def runner() -> None:
            for command in commands():
                run(command, ctx.top)

        return runner

    def number() -> int:
        pr = state.pull_request()
        if pr is None:
            raise StepFailed(f"no pull request found for {branch}")
        return pr.number

    # commit
    def commit_commands() -> list[list[str]]:
        return [["git", "add", "--", *plan.files], ["git", "commit", "-s", "-F", COMMIT_MESSAGE]]

    def commit_run() -> None:
        before["head"] = state.local_head()
        run_all(commit_commands)()

    def commit_check() -> None:
        if state.local_head() == before["head"] or not state.committed():
            raise StepFailed(f"commit: no new commit on {branch}, or files left uncommitted")

    # push
    def push_commands() -> list[list[str]]:
        return [["git", "push", "-u", remote, branch]]

    def pushed() -> bool:
        return state.merged() is not None or (state.local_head() is not None
                                              and state.remote_head() == state.local_head())

    def push_check() -> None:
        if state.remote_head() != state.local_head():
            raise StepFailed(f"push: {remote}/{branch} is at {state.remote_head()}, expected {state.local_head()}")

    # pull request
    def pr_commands() -> list[list[str]]:
        return [["gh", "pr", "create", "--base", base, "--head", branch, "--title", plan.title,
                 "--body-file", PR_BODY]]

    def pr_check() -> None:
        pr = state.pull_request()
        if pr is None or pr.state != "OPEN" or pr.head_sha != state.local_head():
            raise StepFailed(f"pull request: no open pull request from {branch} at {state.local_head()}")

    # checks
    def checks_run() -> None:
        started = clock()

        def poll() -> list[str]:
            states = check_states(ctx, number())
            on_progress("checks", checks_detail(states, clock() - started))
            return states

        states = poll()
        while not states:
            if clock() - started >= registration_timeout:
                raise StepFailed(
                    f"checks: no check registered after {registration_timeout:g} s: does the repository have CI?"
                )
            sleep(poll_interval)
            states = poll()
        while "PENDING" in states:
            sleep(poll_interval)
            states = poll()

    def checks_check() -> None:
        states = check_states(ctx, number())
        if not states or not set(states) <= PASSED_CHECK_STATES:
            raise StepFailed(f"checks: not all passed ({', '.join(states) or 'none'}): nothing was merged")

    # merge
    def merge_commands() -> list[list[str]]:
        pr = state.pull_request()
        return [["gh", "pr", "merge", str(pr.number) if pr else "<pull request>", "--merge",
                 "--subject", f"Merge pull request from {plan.owner}/{branch}", "--body", plan.title]]

    def merge_check() -> None:
        pr = state.merged()
        if pr is None or not pr.merge_sha:
            raise StepFailed(f"merge: the pull request from {branch} is not merged")

    # update base
    def base_commands() -> list[list[str]]:
        return [["git", "checkout", "-q", base], ["git", "pull", "--ff-only", remote, base]]

    def base_done() -> bool:
        pr = state.merged()
        return pr is not None and pr.merge_sha is not None and state.base_updated(pr.merge_sha)

    def base_check() -> None:
        if not base_done():
            raise StepFailed(
                f"update base: HEAD is {head_sha(ctx)} on {current_branch(ctx) or 'detached HEAD'}, "
                f"{remote}/{base} is {remote_ref_sha(ctx, f'refs/heads/{base}')}, "
                "expected the base checked out at the remote base, merge commit included"
            )

    # delete branch
    def branch_gone() -> bool:
        return state.local_head() is None and state.remote_head() is None

    def delete_run() -> None:
        if state.local_head() is not None:
            git("branch", "-d", branch)
        if state.remote_head() is not None:
            git("push", remote, "--delete", branch)

    def delete_check() -> None:
        if not branch_gone():
            raise StepFailed(f"delete branch: {branch} still exists locally or on {remote}")

    return [
        Step("commit", lambda: state.merged() is not None or state.committed(), commit_commands, commit_run,
             commit_check),
        Step("push", pushed, push_commands, run_all(push_commands), push_check),
        Step("pull request", lambda: state.pull_request() is not None, pr_commands, run_all(pr_commands),
             pr_check),
        Step("checks", lambda: state.merged() is not None,
             lambda: [["gh", "pr", "view", "<pull request>", "--json", "statusCheckRollup"]], checks_run,
             checks_check),
        Step("merge", lambda: state.merged() is not None, merge_commands, run_all(merge_commands), merge_check),
        Step("update base", base_done, base_commands, run_all(base_commands), base_check),
        Step("delete branch", branch_gone,
             lambda: [["git", "branch", "-d", branch], ["git", "push", remote, "--delete", branch]], delete_run,
             delete_check),
    ]


def _duration(seconds: float) -> str:
    seconds = int(seconds)
    return f"{seconds // 60} min {seconds % 60:02d} s" if seconds >= 60 else f"{seconds} s"


def checks_detail(states: list[str], elapsed: float) -> str:
    """Progress of the checks step: counts by outcome and the time spent waiting."""
    if not states:
        return f"waiting for checks to appear ({_duration(elapsed)})"
    pending = states.count("PENDING")
    passed = sum(state in PASSED_CHECK_STATES for state in states)
    failed = len(states) - pending - passed
    counts = [f"{count} {label}" for count, label in ((pending, "pending"), (passed, "passed"), (failed, "failed"))
              if count]
    return f"{', '.join(counts)} ({_duration(elapsed)})"


def finish_resume_command(
    ctx: RepoContext,
    plan: FinishPlan,
    *,
    paths: list[str],
    modified_only: bool,
    excluded: list[str],
    base: str | None,
    remote: str | None,
) -> str:
    """The command that resumes this run: the selection only while the commit is not made yet.

    *paths*, *excluded*, *base* and *remote* are the values the user typed.
    """
    state = _State(ctx, plan)
    words = ["ai-rules", "finish"]
    if not state.committed() and state.merged() is None:
        words += paths
        words += ["--modified-only"] if modified_only else []
        for path in excluded:
            words += ["--except", path]
    words += ["--branch", plan.branch]
    words += ["--base", base] if base else []
    words += ["--remote", remote] if remote else []
    return shlex.join(words)


def finish_report(ctx: RepoContext, plan: FinishPlan) -> list[str]:
    """F5: the pull request URL and the merge commit."""
    pr = _State(ctx, plan).merged()
    if pr is None:
        return []
    return [f"pull request: {pr.url}", f"merge commit: {pr.merge_sha}"]
