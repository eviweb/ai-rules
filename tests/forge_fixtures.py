"""A git project with a bare remote and a stand-in gh, for the tests of spec 0002.

Git runs with an isolated global configuration (identity, no hooks, no
signing), so the user's own hooks and keys never run in a test. ``git`` and
``gh`` on ``PATH`` are wrappers that record every call, so tests can assert on
the exact commands the code under test ran.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

FAKE_GH = Path(__file__).resolve().parent / "fake_gh.py"
OWNER_REPO = "acme/project"
REMOTE_NAME = "github"
_SEPARATOR = "\x1f"


class Project:
    """Work tree on ``main`` with one commit pushed to a bare remote named ``github``."""

    def __init__(self, root: Path) -> None:
        self.path = root / "project"
        self.remote = root / "remote.git"
        self.gh_state = root / "gh-state.json"
        self.bin = root / "bin"
        self._git_log = root / "git-calls.log"

    def git(self, *args: str) -> str:
        return subprocess.run(["git", *args], cwd=self.path, capture_output=True, text=True, check=True).stdout

    def gh(self, *args: str, check: bool = True) -> subprocess.CompletedProcess[str]:
        return subprocess.run(["gh", *args], cwd=self.path, capture_output=True, text=True, check=check)

    def head(self) -> str:
        return self.git("rev-parse", "HEAD").strip()

    def remote_sha(self, ref: str) -> str | None:
        result = subprocess.run(["git", "--git-dir", str(self.remote), "rev-parse", "--verify", "-q", ref],
                                capture_output=True, text=True, check=False)
        return result.stdout.strip() or None

    def commit_on_branch(self, branch: str, name: str, content: str) -> None:
        """Check out *branch* (created from the current HEAD if needed) and commit one file."""
        exists = subprocess.run(["git", "rev-parse", "--verify", "-q", branch], cwd=self.path,
                                capture_output=True, check=False).returncode == 0
        self.git("checkout", "-q", branch) if exists else self.git("checkout", "-q", "-b", branch)
        (self.path / name).write_text(content)
        self.git("add", name)
        self.git("commit", "-q", "-m", f"feat: {name}")

    def open_pull_request(self, branch: str, title: str = "feat: change") -> int:
        """Push *branch* and open a pull request from it toward ``main``; return its number."""
        self.git("push", "-q", REMOTE_NAME, branch)
        body = self.path.parent / f"pr-body-{branch.replace('/', '-')}.md"
        body.write_text("Body\n")
        url = self.gh("pr", "create", "--base", "main", "--head", branch, "--title", title,
                      "--body-file", str(body)).stdout.strip()
        return int(url.rsplit("/", 1)[1])

    def state(self) -> dict[str, Any]:
        return json.loads(self.gh_state.read_text())

    def set_state(self, **values: Any) -> None:
        state = self.state()
        state.update(values)
        self.gh_state.write_text(json.dumps(state))

    def git_calls(self) -> list[list[str]]:
        """Return the git calls made through ``PATH`` since the last call, and forget them."""
        if not self._git_log.exists():
            return []
        lines = self._git_log.read_text().splitlines()
        self._git_log.write_text("")
        return [line.split(_SEPARATOR) for line in lines]

    def gh_calls(self) -> list[list[str]]:
        return self.state().get("calls", [])


def make_project(root: Path, monkeypatch: pytest.MonkeyPatch) -> Project:
    project = Project(root)
    real_git = shutil.which("git")
    assert real_git, "git is required by these tests"

    hooks = root / "no-hooks"
    hooks.mkdir()
    global_config = root / "gitconfig"
    global_config.write_text(
        "[user]\n\tname = Test\n\temail = test@example.org\n"
        f"[core]\n\thooksPath = {hooks}\n"
        "[commit]\n\tgpgSign = false\n[tag]\n\tgpgSign = false\n"
        "[init]\n\tdefaultBranch = main\n[advice]\n\tdetachedHead = false\n"
    )
    project.bin.mkdir()
    (project.bin / "git").write_text(
        "#!/bin/sh\n"
        f"( IFS=$(printf '\\037'); printf '%s\\n' \"$*\" ) >> '{project._git_log}'\n"
        f"exec '{real_git}' \"$@\"\n"
    )
    # -I -S: no site import (about 40 ms instead of 250 ms per call, and no coverage hook)
    (project.bin / "gh").write_text(f"#!/bin/sh\nexec '{sys.executable}' -I -S '{FAKE_GH}' \"$@\"\n")
    for wrapper in ("git", "gh"):
        (project.bin / wrapper).chmod(0o755)

    monkeypatch.setenv("PATH", f"{project.bin}:{os.environ['PATH']}")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(global_config))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    monkeypatch.setenv("FAKE_GH_STATE", str(project.gh_state))
    monkeypatch.setenv("FAKE_GH_REMOTE", str(project.remote))
    monkeypatch.setenv("FAKE_REAL_GIT", real_git)
    project.gh_state.write_text(json.dumps({"owner_repo": OWNER_REPO, "default_branch": "main"}))

    subprocess.run([real_git, "init", "-q", "--bare", str(project.remote)], check=True)
    project.path.mkdir()
    project.git("init", "-q", "-b", "main")
    (project.path / ".gitignore").write_text(".private/\n")
    (project.path / "README.md").write_text("# Project\n")
    project.git("add", ".gitignore", "README.md")
    project.git("commit", "-q", "-m", "chore: initial commit")
    project.git("remote", "add", REMOTE_NAME, str(project.remote))
    project.git("push", "-q", "-u", REMOTE_NAME, "main")
    project.git_calls()
    return project
