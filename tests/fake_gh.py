"""Stand-in for the GitHub CLI in the tests of spec 0002.

Keeps a fake GitHub repository in a JSON file (``FAKE_GH_STATE``) and reads
branches and tags from a bare git repository (``FAKE_GH_REMOTE``). Only the
calls used by ``ai_rules.forge`` are served; any other call exits 2 with its
arguments on stderr, so a missing case fails loudly.

State keys: ``owner_repo``, ``default_branch``, ``authenticated``, ``prs``,
``checks`` (per PR number: snapshots served in order, the last one kept),
``default_checks``, ``runs`` (per commit, snapshots as for checks),
``releases``, ``auto_delete_head_branch``, ``fail_next``
(``{"match": <argv prefix>, "stderr": <text>}``, fails one call), ``calls``.
A snapshot is a list of ``PENDING``, ``SUCCESS`` or ``FAILURE``.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

STATE = Path(os.environ["FAKE_GH_STATE"])
REMOTE = os.environ["FAKE_GH_REMOTE"]
GIT = os.environ.get("FAKE_REAL_GIT", "git")  # bypass the recording git wrapper


class Fail(Exception):
    def __init__(self, code: int, message: str) -> None:
        super().__init__(message)
        self.code = code


def remote_git(*args: str) -> str:
    result = subprocess.run([GIT, "--git-dir", REMOTE, *args], capture_output=True, text=True, check=False)
    if result.returncode != 0:
        raise Fail(1, result.stderr)
    return result.stdout.strip()


def remote_sha(ref: str) -> str | None:
    result = subprocess.run([GIT, "--git-dir", REMOTE, "rev-parse", "--verify", "-q", ref],
                            capture_output=True, text=True, check=False)
    return result.stdout.strip() or None


def options(args: list[str]) -> dict[str, str]:
    """``--name value`` pairs of *args*; flags without a value map to ``""``."""
    found: dict[str, str] = {}
    i = 0
    while i < len(args):
        if args[i].startswith("--"):
            has_value = i + 1 < len(args) and not args[i + 1].startswith("--")
            found[args[i][2:]] = args[i + 1] if has_value else ""
            i += 2 if has_value else 1
        else:
            i += 1
    return found


def pick(record: dict[str, Any], fields: str) -> dict[str, Any]:
    return {name: record[name] for name in fields.split(",")}


def snapshot(series: dict[str, list[list[str]]], key: str, default: list[list[str]]) -> list[str]:
    snapshots = series.setdefault(key, [list(s) for s in default])
    return snapshots.pop(0) if len(snapshots) > 1 else snapshots[0]


def check_run(state: str) -> dict[str, str]:
    if state.startswith("CONTEXT_"):
        return {"__typename": "StatusContext", "state": state[len("CONTEXT_"):]}
    if state == "PENDING":
        return {"__typename": "CheckRun", "status": "IN_PROGRESS", "conclusion": ""}
    return {"__typename": "CheckRun", "status": "COMPLETED", "conclusion": state}


def workflow_run(state: str) -> dict[str, str]:
    if state == "PENDING":
        return {"status": "in_progress", "conclusion": ""}
    return {"status": "completed", "conclusion": state.lower()}


def pr_record(state: dict[str, Any], pr: dict[str, Any]) -> dict[str, Any]:
    record = dict(pr)
    if pr["state"] == "OPEN":
        record["headRefOid"] = remote_sha(f"refs/heads/{pr['headRefName']}")
    return record


def find_pr(state: dict[str, Any], number: str) -> dict[str, Any]:
    for pr in state["prs"]:
        if str(pr["number"]) == number:
            return pr
    raise Fail(1, f"no pull requests found for {number}")


def merge(state: dict[str, Any], number: str, opts: dict[str, str]) -> None:
    pr = find_pr(state, number)
    base_ref, head_ref = f"refs/heads/{pr['baseRefName']}", f"refs/heads/{pr['headRefName']}"
    base, head = remote_sha(base_ref), remote_sha(head_ref)
    tree = remote_git("merge-tree", "--write-tree", base, head).splitlines()[0]
    env = {**os.environ, "GIT_AUTHOR_NAME": "GitHub", "GIT_AUTHOR_EMAIL": "noreply@github.com",
           "GIT_COMMITTER_NAME": "GitHub", "GIT_COMMITTER_EMAIL": "noreply@github.com"}
    commit = subprocess.run(
        [GIT, "--git-dir", REMOTE, "commit-tree", tree, "-p", base, "-p", head,
         "-m", opts["subject"], "-m", opts.get("body", "")],
        capture_output=True, text=True, check=True, env=env,
    ).stdout.strip()
    remote_git("update-ref", base_ref, commit, base)
    pr.update(state="MERGED", headRefOid=head, mergeCommit={"oid": commit})
    if state.get("auto_delete_head_branch"):
        remote_git("update-ref", "-d", head_ref)


def handle(state: dict[str, Any], args: list[str]) -> str:
    opts = options(args)
    owner_repo = state["owner_repo"]
    scoped = args[:2] in (["pr", "list"], ["pr", "create"], ["pr", "edit"], ["pr", "view"], ["pr", "merge"], ["run", "list"],
                          ["release", "view"], ["release", "create"])
    if state.get("require_repo_flag") and scoped and opts.get("repo") != owner_repo:
        raise Fail(1, "multiple remotes detected. please specify which repo to use by providing the -R, --repo argument")
    match args[:2]:
        case ["auth", "status"]:
            if not state.get("authenticated", True):
                raise Fail(1, "You are not logged into any GitHub hosts")
            if state.get("other_host_broken") and opts.get("hostname") != "github.com":
                raise Fail(1, "ghe.example.org: authentication failed")
            return "Logged in to github.com"
        case ["repo", "view"]:
            if state.get("require_repo_flag") and (len(args) < 3 or args[2] != owner_repo):
                raise Fail(1, "multiple remotes detected. please specify which repo to use")
            return json.dumps({"nameWithOwner": owner_repo, "defaultBranchRef": {"name": state["default_branch"]}})
        case ["pr", "list"]:
            prs = [pr_record(state, pr) for pr in state["prs"] if pr["headRefName"] == opts["head"]]
            return json.dumps([pick(pr, opts["json"]) for pr in prs])
        case ["pr", "create"]:
            if remote_sha(f"refs/heads/{opts['head']}") is None:
                raise Fail(1, f"head branch {opts['head']} not found on the remote")
            number = len(state["prs"]) + 1
            url = f"https://github.com/{owner_repo}/pull/{number}"
            state["prs"].append({
                "number": number, "state": "OPEN", "url": url, "headRefName": opts["head"],
                "baseRefName": opts["base"], "title": opts["title"],
                "body": Path(opts["body-file"]).read_text(), "headRefOid": None, "mergeCommit": None,
            })
            return url
        case ["pr", "edit"]:
            pr = find_pr(state, args[2])
            pr.update(title=opts["title"], body=Path(opts["body-file"]).read_text())
            return f"https://github.com/{owner_repo}/pull/{pr['number']}"
        case ["pr", "view"]:
            find_pr(state, args[2])
            states = snapshot(state["checks"], args[2], state.get("default_checks", [["SUCCESS"]]))
            return json.dumps({"statusCheckRollup": [check_run(s) for s in states]})
        case ["pr", "merge"]:
            merge(state, args[2], opts)
            return ""
        case ["run", "list"]:
            states = snapshot(state["runs"], opts["commit"], state.get("default_runs", [[]]))
            return json.dumps([workflow_run(s) for s in states])
        case ["release", "view"]:
            release = state["releases"].get(args[2])
            if release is None:
                raise Fail(1, "release not found")
            return json.dumps(pick(release, opts["json"]))
        case ["release", "create"]:
            tag = args[2]
            if "verify-tag" in opts and remote_sha(f"refs/tags/{tag}") is None:
                raise Fail(1, f"tag {tag} doesn't exist in the repo")
            url = f"https://github.com/{owner_repo}/releases/tag/{tag}"
            state["releases"][tag] = {"tagName": tag, "isDraft": False, "url": url, "name": opts.get("title", tag),
                                      "body": Path(opts["notes-file"]).read_text()}
            return url
        case ["api", path]:
            return api(owner_repo, path)
    raise Fail(2, f"fake gh: unsupported call: {' '.join(args)}")


def api(owner_repo: str, path: str) -> str:
    prefix = f"repos/{owner_repo}/"
    if not path.startswith(prefix):
        raise Fail(2, f"fake gh: unsupported call: api {path}")
    rest = path[len(prefix):]
    if rest.startswith("commits/"):
        sha = remote_sha(f"refs/heads/{rest[len('commits/'):]}") or remote_sha(rest[len("commits/"):])
        if sha is None:
            raise Fail(1, "gh: Not Found (HTTP 404)")
        return json.dumps({"sha": sha})
    if rest.startswith("git/ref/tags/"):
        tag = rest[len("git/ref/tags/"):]
        sha = remote_sha(f"refs/tags/{tag}")
        if sha is None:
            raise Fail(1, "gh: Not Found (HTTP 404)")
        kind = remote_git("cat-file", "-t", sha)
        return json.dumps({"ref": f"refs/tags/{tag}", "object": {"type": kind, "sha": sha}})
    if rest.startswith("git/tags/"):
        sha = rest[len("git/tags/"):]
        return json.dumps({"sha": sha, "object": {"type": "commit", "sha": remote_sha(f"{sha}^{{commit}}")}})
    raise Fail(2, f"fake gh: unsupported call: api {path}")


def main(args: list[str]) -> int:
    state = json.loads(STATE.read_text())
    state.setdefault("calls", []).append(args)
    for key in ("prs",):
        state.setdefault(key, [])
    for key in ("checks", "runs", "releases"):
        state.setdefault(key, {})
    try:
        failing = state.get("fail_next")
        if failing and " ".join(args).startswith(failing["match"]):
            state["fail_next"] = None
            raise Fail(1, failing["stderr"])
        output = handle(state, args)
    except Fail as failure:
        print(str(failure), file=sys.stderr)
        return failure.code
    finally:
        STATE.write_text(json.dumps(state, indent=1))
    if output:
        print(output)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
