"""git and GitHub (gh) access for ``ai-rules finish`` and ``ai-rules release``.

Spec ``docs/specs/0002-finish-and-release-commands.md`` (C8, C9). Every call
is a subprocess; the readers return the real state of the repository, the
remote and GitHub, which the steps compare with what they expect.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ai_rules.workflow import PreconditionFailed, StepFailed

_NOT_FOUND = "HTTP 404"


@dataclass(frozen=True)
class RepoContext:
    top: Path
    remote: str
    base: str
    owner_repo: str


@dataclass(frozen=True)
class PullRequest:
    number: int
    state: str
    url: str
    head_sha: str | None
    merge_sha: str | None
    title: str = ""
    body: str = ""


def _completed(args: list[str], cwd: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(args, cwd=cwd, capture_output=True, text=True, check=False)


def run(args: list[str], cwd: Path) -> str:
    """Run *args* in *cwd* and return stdout; a non-zero exit raises ``StepFailed``."""
    result = _completed(args, cwd)
    if result.returncode != 0:
        raise StepFailed(f"{' '.join(args)} failed (exit {result.returncode}): {result.stderr.strip()}")
    return result.stdout


def commands_runner(ctx: RepoContext, commands: Callable[[], list[list[str]]]) -> Callable[[], None]:
    """A step action that runs *commands* in order from the repository top."""

    def runner() -> None:
        for command in commands():
            run(command, ctx.top)

    return runner


def gh_json(args: list[str], cwd: Path) -> Any:
    return json.loads(run(["gh", *args], cwd))


_REMOTE_URL = re.compile(r"^(?:[\w.-]+@([\w.-]+):|(?:ssh|https?)://(?:[^@/]+@)?([\w.-]+)(?::\d+)?/)"
                         r"([\w.-]+/[\w.-]+?)(?:\.git)?/?$")


def parse_remote_url(url: str) -> tuple[str, str] | None:
    """``(host, owner/repo)`` of an SSH or HTTPS remote URL, or None for a local path or another form."""
    match = _REMOTE_URL.match(url.strip())
    if match is None:
        return None
    return match.group(1) or match.group(2), match.group(3)


def _upstream_remote(top: Path, branch: str) -> str | None:
    result = _completed(["git", "config", "--get", f"branch.{branch}.remote"], top)
    return result.stdout.strip() or None


def resolve_context(cwd: Path, *, remote: str | None, base: str | None, branch: str | None) -> RepoContext:
    """Find the repository, its remote and base, and check that gh can reach GitHub (C8, C9)."""
    top_result = _completed(["git", "rev-parse", "--show-toplevel"], cwd)
    if top_result.returncode != 0:
        raise PreconditionFailed(f"{cwd} is not a git repository")
    top = Path(top_result.stdout.strip())

    remotes = run(["git", "remote"], top).split()
    if remote is None:
        current = branch or run(["git", "branch", "--show-current"], top).strip()
        remote = _upstream_remote(top, current) if current else None
        if remote is None:
            if len(remotes) != 1:
                raise PreconditionFailed(
                    f"no upstream and {len(remotes)} remotes ({', '.join(remotes) or 'none'}): pass --remote"
                )
            remote = remotes[0]
    elif remote not in remotes:
        raise PreconditionFailed(f"remote {remote} not found (remotes: {', '.join(remotes) or 'none'})")

    if shutil.which("gh") is None:
        raise PreconditionFailed("gh is required: https://cli.github.com")
    url = _completed(["git", "config", "--get", f"remote.{remote}.url"], top).stdout.strip()
    host, named_repo = parse_remote_url(url) or ("github.com", None)
    if _completed(["gh", "auth", "status", "--hostname", host], top).returncode != 0:
        raise PreconditionFailed(f"gh is not authenticated on {host}: run gh auth login --hostname {host}")
    view = ["repo", "view", *([named_repo] if named_repo else []), "--json", "nameWithOwner,defaultBranchRef"]
    repo = gh_json(view, top)
    return RepoContext(
        top=top,
        remote=remote,
        base=base or repo["defaultBranchRef"]["name"],
        owner_repo=repo["nameWithOwner"],
    )


def repo_flag(ctx: RepoContext) -> list[str]:
    """``--repo owner/repo`` for gh commands, so gh never has to choose among several remotes."""
    return ["--repo", ctx.owner_repo]


def remote_ref_sha(ctx: RepoContext, ref: str) -> str | None:
    """Commit of *ref* on the remote itself (``git ls-remote``), never the local tracking ref."""
    output = run(["git", "ls-remote", ctx.remote, ref], ctx.top).split()
    return output[0] if output else None


def head_sha(ctx: RepoContext) -> str:
    return run(["git", "rev-parse", "HEAD"], ctx.top).strip()


def find_pull_request(ctx: RepoContext, branch: str, head: str | None) -> PullRequest | None:
    """The open pull request from *branch*, else the merged one whose head is *head*.

    A branch name reused after an older merged pull request must not make that
    old pull request look like this one. Without *head* (the branch is gone
    locally and on the remote), the latest merged pull request of the branch.
    """
    listed = gh_json(
        ["pr", "list", "--head", branch, "--state", "all", "--json", "number,state,url,headRefOid,mergeCommit,title,body",
         *repo_flag(ctx)],
        ctx.top,
    )
    prs = [
        PullRequest(
            number=item["number"],
            state=item["state"],
            url=item["url"],
            head_sha=item["headRefOid"],
            merge_sha=(item.get("mergeCommit") or {}).get("oid"),
            title=item["title"],
            body=item["body"],
        )
        for item in listed
    ]
    for pr in prs:
        if pr.state == "OPEN":
            return pr
    merged = sorted((pr for pr in prs if pr.state == "MERGED"), key=lambda pr: pr.number, reverse=True)
    for pr in merged:
        if head is None or pr.head_sha == head:
            return pr
    return None


def local_ref_sha(ctx: RepoContext, ref: str) -> str | None:
    result = _completed(["git", "rev-parse", "--verify", "-q", ref], ctx.top)
    return result.stdout.strip() or None


def current_branch(ctx: RepoContext) -> str:
    return run(["git", "branch", "--show-current"], ctx.top).strip()


def is_ancestor(ctx: RepoContext, ancestor: str, descendant: str) -> bool:
    return _completed(["git", "merge-base", "--is-ancestor", ancestor, descendant], ctx.top).returncode == 0


def staged_paths(ctx: RepoContext) -> list[str]:
    return run(["git", "diff", "--cached", "--name-only", "-z"], ctx.top).split("\0")[:-1]


def status_entries(ctx: RepoContext, paths: tuple[str, ...]) -> list[tuple[str, str]]:
    """``(status code, file)`` for every changed, added, deleted or untracked file under *paths*.

    Paths are relative to the top; ignored files are never listed; ``??`` marks an untracked file.
    """
    if not paths:
        return []
    output = run(["git", "status", "--porcelain=v1", "-z", "--no-renames", "--untracked-files=all", "--", *paths],
                 ctx.top)
    return [(entry[:2], entry[3:]) for entry in output.split("\0") if len(entry) > 3]


def addable_paths(ctx: RepoContext, files: tuple[str, ...]) -> list[str]:
    """Those of *files* ``git add`` takes: in the index or in the work tree (a staged deletion is neither)."""
    if not files:
        return []
    indexed = set(run(["git", "ls-files", "-z", "--", *files], ctx.top).split("\0")[:-1])
    return [path for path in files if path in indexed or os.path.lexists(ctx.top / path)]


def changed_paths(ctx: RepoContext, files: tuple[str, ...]) -> list[str]:
    """Those of *files* (relative to the top) that differ from HEAD: modified, added, deleted or untracked."""
    return [path for _, path in status_entries(ctx, files)]


def _check_state(item: dict[str, str]) -> str:
    if item.get("__typename") == "StatusContext":
        state = item.get("state", "PENDING").upper()
        return "PENDING" if state == "EXPECTED" else state
    if item.get("status", "").upper() != "COMPLETED":
        return "PENDING"
    return (item.get("conclusion") or "PENDING").upper()


def check_states(ctx: RepoContext, number: int) -> list[str]:
    """States of the pull request checks: ``PENDING`` or the conclusion (``SUCCESS``, ``FAILURE``...)."""
    rollup = gh_json(["pr", "view", str(number), "--json", "statusCheckRollup", *repo_flag(ctx)],
                     ctx.top)["statusCheckRollup"]
    return [_check_state(item) for item in rollup]


def runs_for(ctx: RepoContext, sha: str) -> list[str]:
    """States of the workflow runs of commit *sha*, as for ``check_states``."""
    runs = gh_json(["run", "list", "--commit", sha, "--json", "status,conclusion", *repo_flag(ctx)], ctx.top)
    return [_check_state(run_item) for run_item in runs]


def _gh_api_or_none(ctx: RepoContext, path: str) -> Any | None:
    result = _completed(["gh", "api", path], ctx.top)
    if result.returncode != 0:
        if _NOT_FOUND in result.stderr:
            return None
        raise StepFailed(f"gh api {path} failed: {result.stderr.strip()}")
    return json.loads(result.stdout)


def remote_tag_commit(ctx: RepoContext, tag: str) -> str | None:
    """Commit the remote tag points to, read through the GitHub API (annotated tags dereferenced)."""
    ref = _gh_api_or_none(ctx, f"repos/{ctx.owner_repo}/git/ref/tags/{tag}")
    if ref is None:
        return None
    if ref["object"]["type"] == "tag":
        return gh_json(["api", f"repos/{ctx.owner_repo}/git/tags/{ref['object']['sha']}"], ctx.top)["object"]["sha"]
    return ref["object"]["sha"]


def release_info(ctx: RepoContext, tag: str) -> dict[str, Any] | None:
    result = _completed(["gh", "release", "view", tag, "--json", "tagName,isDraft,url", *repo_flag(ctx)], ctx.top)
    if result.returncode != 0:
        if "release not found" in result.stderr:
            return None
        raise StepFailed(f"gh release view {tag} failed: {result.stderr.strip()}")
    return json.loads(result.stdout)
