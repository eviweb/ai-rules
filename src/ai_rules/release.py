"""``ai-rules release X.Y.Z``: CI on the release commit, signed tag on that exact commit, tag pushed, GitHub release.

Spec ``docs/specs/0002-finish-and-release-commands.md`` (E1-E5). The commit
is checked before anything changes: local HEAD, local base and remote base
must be the commit to tag, and ``VERSION`` there must hold the version. A tag
already on another commit stops the command before any change.
"""

from __future__ import annotations

import re
import shlex
from collections.abc import Callable
from dataclasses import dataclass

from ai_rules.forge import (
    RepoContext,
    commands_runner,
    head_sha,
    local_ref_sha,
    release_info,
    remote_ref_sha,
    remote_tag_commit,
    repo_flag,
    run,
    runs_for,
)
from ai_rules.workflow import (
    PASSED_CHECK_STATES,
    PreconditionFailed,
    Step,
    StepFailed,
    read_private_message,
    wait_for_states,
)

TAGGING_MESSAGE = ".private/TAGGING_MESSAGE"
RELEASE_MESSAGE = ".private/RELEASE_MESSAGE"
VERSION_FORMAT = re.compile(r"^\d+\.\d+\.\d+$")


@dataclass(frozen=True)
class ReleasePlan:
    version: str
    commit: str
    signed: bool


def _short(sha: str | None) -> str:
    return sha[:12] if sha else "(none)"


def _file_at(ctx: RepoContext, commit: str, path: str) -> str | None:
    try:
        return run(["git", "show", f"{commit}:{path}"], ctx.top)
    except StepFailed:
        return None


def _signing_key_configured(ctx: RepoContext) -> bool:
    try:
        return bool(run(["git", "config", "--get", "user.signingkey"], ctx.top).strip())
    except StepFailed:
        return False


def _local_tag_commit(ctx: RepoContext, version: str) -> str | None:
    return local_ref_sha(ctx, f"refs/tags/{version}^{{commit}}")


def release_preconditions(ctx: RepoContext, version: str, commit: str | None) -> ReleasePlan:
    """Check E1-E3 and return the plan."""
    if not VERSION_FORMAT.match(version):
        raise PreconditionFailed(f"version {version} is not X.Y.Z (no v prefix, no suffix)")
    read_private_message(ctx.top, TAGGING_MESSAGE)
    read_private_message(ctx.top, RELEASE_MESSAGE)

    remote_base = remote_ref_sha(ctx, f"refs/heads/{ctx.base}")
    if commit is None:
        local_base = local_ref_sha(ctx, f"refs/heads/{ctx.base}")
        head = head_sha(ctx)
        if not (head == local_base == remote_base):
            raise PreconditionFailed(
                f"HEAD {_short(head)}, local {ctx.base} {_short(local_base)} and {ctx.remote}/{ctx.base} "
                f"{_short(remote_base)} must be the same commit: check out {ctx.base} and run git pull, "
                "or name the commit with --commit"
            )
        target = remote_base
    else:
        target = local_ref_sha(ctx, f"{commit}^{{commit}}")
    if target is None:
        raise PreconditionFailed(f"commit {commit or ctx.base} not found")

    version_file = (_file_at(ctx, target, "VERSION") or "").strip()
    if version_file != version:
        raise PreconditionFailed(f"VERSION at {_short(target)} holds {version_file or '(nothing)'}, not {version}")
    changelog = _file_at(ctx, target, "CHANGELOG.md") or ""
    if not re.search(rf"^## \[{re.escape(version)}\]", changelog, re.MULTILINE):
        raise PreconditionFailed(f"CHANGELOG.md at {_short(target)} has no ## [{version}] section")

    for where, tagged in (("local", _local_tag_commit(ctx, version)), ("remote", remote_tag_commit(ctx, version))):
        if tagged is not None and tagged != target:
            raise PreconditionFailed(
                f"the {where} tag {version} is on another commit ({_short(tagged)}, not {_short(target)}): "
                "it is left untouched; check it before releasing"
            )
    return ReleasePlan(version=version, commit=target, signed=_signing_key_configured(ctx))


def release_summary(ctx: RepoContext, plan: ReleasePlan) -> list[str]:
    subject = run(["git", "log", "-1", "--format=%s", plan.commit], ctx.top).strip()
    return [
        f"repository: {ctx.owner_repo} (remote {ctx.remote})",
        f"version: {plan.version}",
        f"commit: {plan.commit} {subject}",
        f"tag: {'signed' if plan.signed else 'annotated'}",
        f"tag message: {_first_line(read_private_message(ctx.top, TAGGING_MESSAGE))}",
        f"notes: {_first_line(read_private_message(ctx.top, RELEASE_MESSAGE))}",
    ]


def _first_line(text: str) -> str:
    """First non-blank line, so a message left from another release is seen before confirming."""
    return next(line.strip() for line in text.splitlines() if line.strip())


def release_steps(
    ctx: RepoContext,
    plan: ReleasePlan,
    *,
    poll_interval: float,
    registration_timeout: float,
    sleep: Callable[[float], None],
    clock: Callable[[], float],
    on_progress: Callable[[str, str], None] = lambda name, detail: None,
) -> list[Step]:
    """The four steps of E4, in order."""
    version, commit = plan.version, plan.commit

    # ci
    def ci_passed() -> bool:
        states = runs_for(ctx, commit)
        return bool(states) and set(states) <= PASSED_CHECK_STATES

    def ci_run() -> None:
        wait_for_states(lambda: runs_for(ctx, commit), name="ci", what="workflow runs", poll_interval=poll_interval,
                        registration_timeout=registration_timeout, sleep=sleep, clock=clock, on_progress=on_progress)

    def ci_check() -> None:
        if not ci_passed():
            states = runs_for(ctx, commit)
            raise StepFailed(f"ci: not all passed ({', '.join(states) or 'none'}) on {_short(commit)}: nothing was tagged")

    # tag
    def tag_commands() -> list[list[str]]:
        return [["git", "tag", "-s" if plan.signed else "-a", version, "-F", TAGGING_MESSAGE, commit]]

    def tag_check() -> None:
        if _local_tag_commit(ctx, version) != commit:
            raise StepFailed(f"tag: {version} is not on {_short(commit)}")
        if plan.signed:
            run(["git", "tag", "-v", version], ctx.top)

    # push tag
    def push_commands() -> list[list[str]]:
        return [["git", "push", ctx.remote, f"refs/tags/{version}"]]

    def push_check() -> None:
        pushed = remote_tag_commit(ctx, version)
        if pushed != commit:
            raise StepFailed(f"push tag: the remote tag {version} is on {_short(pushed)}, expected {_short(commit)}")

    # release
    def published() -> bool:
        info = release_info(ctx, version)
        return info is not None and info.get("tagName") == version and not info.get("isDraft")

    def release_commands() -> list[list[str]]:
        return [["gh", "release", "create", version, "--title", version, "--notes-file", RELEASE_MESSAGE,
                 "--verify-tag", "--latest", *repo_flag(ctx)]]

    def release_check() -> None:
        if not published():
            raise StepFailed(f"release: no published release for {version}")

    return [
        Step("ci", ci_passed, lambda: [["gh", "run", "list", "--commit", commit]], ci_run, ci_check),
        Step("tag", lambda: _local_tag_commit(ctx, version) == commit, tag_commands, commands_runner(ctx, tag_commands),
             tag_check),
        Step("push tag", lambda: remote_tag_commit(ctx, version) == commit, push_commands, commands_runner(ctx, push_commands),
             push_check),
        Step("release", published, release_commands, commands_runner(ctx, release_commands), release_check),
    ]


def release_report(ctx: RepoContext, plan: ReleasePlan) -> list[str]:
    """E5: the release URL, the tag and the commit."""
    info = release_info(ctx, plan.version)
    url = info["url"] if info else "(not published)"
    return [f"release: {url}", f"tag: {plan.version}", f"commit: {plan.commit}"]


def release_resume_command(plan: ReleasePlan, *, base: str | None, remote: str | None) -> str:
    """The command that resumes this release, pinned to the commit chosen by this run."""
    words = ["ai-rules", "release", plan.version, "--commit", plan.commit]
    words += ["--base", base] if base else []
    words += ["--remote", remote] if remote else []
    return shlex.join(words)
