"""The agent-neutral events every transcript reader produces."""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Iterator

REPLAY_DIRECTORY_PREFIX = "ai-rules-eval-"  # working directories of replayed scenarios (evals/run.py)
COMMIT_MESSAGE = ".private/COMMIT_MESSAGE"
COMMIT_REDIRECT = re.compile(r">>?\s*['\"]?(\S*\.private/COMMIT_MESSAGE)")
CODE_EXTENSIONS = {
    ".py", ".sh", ".bash", ".js", ".mjs", ".cjs", ".ts", ".tsx", ".jsx", ".go", ".rs", ".php",
    ".rb", ".java", ".kt", ".c", ".h", ".cpp", ".cs", ".lua", ".vue", ".svelte",
}


@dataclass(frozen=True)
class Event:
    """One thing that happened in a session.

    ``kind`` is prompt, reply, skill, edit, commit_message, rule_load, compaction,
    context (``size`` = tokens in context) or model (``detail`` = "model effort").
    """

    source: str
    session: str
    project: str
    timestamp: str
    kind: str
    detail: str = ""
    size: int = 0


def read_records(path: Path) -> Iterator[dict]:
    """The JSON objects of a transcript; unreadable lines are skipped."""
    with path.open(errors="replace") as handle:
        for line in handle:
            try:
                record = json.loads(line)
            except ValueError:
                continue
            if isinstance(record, dict):
                yield record


def shell_commit_message(command: str, workdir: str) -> str | None:
    """Path of the commit message a shell command writes by redirection, if it does."""
    match = COMMIT_REDIRECT.search(command)
    if not match:
        return None
    return os.path.normpath(os.path.join(workdir, match.group(1))) if workdir else match.group(1)


def edit_category(path: str) -> str | None:
    """``code``, ``doc`` or None for a file an agent edited."""
    if "/.private/" in path:
        return None
    name = path.rsplit("/", 1)[-1]
    if name == "README.md" or ("/docs/" in path and name.endswith(".md")):
        return "doc"
    if os.path.splitext(name)[1] in CODE_EXTENSIONS:
        return "code"
    return None


def edit_kind(path: str) -> str:
    return "commit_message" if path.endswith(COMMIT_MESSAGE) else "edit"
