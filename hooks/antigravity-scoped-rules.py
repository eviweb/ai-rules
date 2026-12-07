"""Antigravity hook loading the scoped rules the CLI does not load from their globs.

Run as ``python3 -I -S <this file>`` for ``PostToolUse`` (records the file a
tool touched) and ``PreInvocation`` (injects the matching rules, once per
conversation). Reads the hook input JSON on stdin and prints the output JSON.
On an error it exits 1 with a message on stderr: Antigravity logs it and goes
on. Spec: ``docs/specs/0005-antigravity-scoped-rules-hook.md``.
"""

from __future__ import annotations

import fcntl
import json
import os
import re
import sys
import time

# The hook runs before every model call: os rather than pathlib, which would
# add about a tenth to its start time.
RULES_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.realpath(__file__))), "agents", "antigravity", "rules")
FILE_TOOLS = ("read_file", "write_file", "edit_file")
CONVERSATION_ID = re.compile(r"[A-Za-z0-9_-]+")
STATE_LIFETIME_SECONDS = 30 * 86_400

GLOBS_PREFIX = "globs: "
GLOB_TOKEN = re.compile(r"(\*\*/|/\*\*$|\*)")
# What the wildcards of the generated globs mean; any other text is literal.
GLOB_TOKEN_REGEX = {"**/": "(?:.*/)?", "/**": "/.*", "*": "[^/]*"}


def glob_regex(pattern: str) -> re.Pattern[str]:
    """Regex to ``fullmatch`` a path against one of Antigravity's generated globs."""
    return re.compile(
        "".join(GLOB_TOKEN_REGEX.get(part) or re.escape(part) for part in GLOB_TOKEN.split(pattern))
    )


def match_path(path: str, workspaces: list[str]) -> str:
    """*path* relative to the first workspace holding it, so its parents match no glob.

    Compared as written first, then with symlinks resolved: a workspace file
    that links outside still belongs to the workspace.
    """
    for resolve in (os.path.normpath, os.path.realpath):
        resolved = resolve(path)
        for workspace in workspaces:
            prefix = resolve(workspace) + os.sep
            if resolved.startswith(prefix):
                return resolved[len(prefix) :]
    return path


def _globs_and_body(rule: str) -> tuple[list[str], str]:
    """Globs and body of a generated rule; no glob for an ``always_on`` one."""
    with open(rule, encoding="utf-8") as content:
        _, frontmatter, body = content.read().split("---\n", 2)
    globs = [
        glob
        for line in frontmatter.splitlines()
        if line.startswith(GLOBS_PREFIX)
        for glob in line[len(GLOBS_PREFIX) :].split(", ")
    ]
    return globs, body


def select_rules(
    rules_dir: str | os.PathLike[str], paths: list[str], injected: set[str]
) -> list[tuple[str, str, list[str]]]:
    """``(file name, body, matching paths)`` of the scoped rules to inject for *paths*."""
    selected = []
    for name in sorted(os.listdir(rules_dir)):
        if not name.endswith(".md") or name in injected:
            continue
        globs, body = _globs_and_body(os.path.join(rules_dir, name))
        regexes = [glob_regex(glob) for glob in globs]
        matching = [path for path in paths if any(regex.fullmatch(path) for regex in regexes)]
        if matching:
            selected.append((name, body, matching))
    return selected


def _state_file(payload: dict, state_dir: str | os.PathLike[str]) -> str:
    conversation = payload.get("conversationId")
    if not isinstance(conversation, str) or not CONVERSATION_ID.fullmatch(conversation):
        raise ValueError(f"unexpected conversationId: {conversation!r}")
    return os.path.join(state_dir, f"{conversation}.json")


def _read_state(state_file: str) -> dict[str, list[str]]:
    try:
        with open(state_file, encoding="utf-8") as content:
            return json.load(content)
    except FileNotFoundError:
        return {"pending": [], "injected": []}


def _write_state(state_file: str, state: dict[str, list[str]], now: float) -> None:
    """Write *state* atomically and drop the states of long-finished conversations."""
    state_dir = os.path.dirname(state_file)
    temporary = state_file + ".tmp"
    with open(temporary, "w", encoding="utf-8") as content:
        json.dump(state, content)
    os.replace(temporary, state_file)
    with os.scandir(state_dir) as entries:
        for entry in entries:
            if entry.path != state_file and now - entry.stat().st_mtime > STATE_LIFETIME_SECONDS:
                os.unlink(entry.path)


def _record(payload: dict, state_file: str, now: float) -> dict:
    call = payload.get("toolCall") or {}
    path = (call.get("args") or {}).get("Path")
    if call.get("name") in FILE_TOOLS and isinstance(path, str):
        state = _read_state(state_file)
        state["pending"].append(match_path(path, payload.get("workspacePaths") or []))
        _write_state(state_file, state, now)
    return {}


def _inject(rules_dir: str | os.PathLike[str], state_file: str, now: float) -> dict:
    state = _read_state(state_file)
    if not state["pending"]:
        return {"injectSteps": []}
    rules = select_rules(rules_dir, state["pending"], set(state["injected"]))
    steps = []
    if rules:
        matched = {path for _, _, matching in rules for path in matching}
        triggers = [path for path in dict.fromkeys(state["pending"]) if path in matched]
        bodies = "\n".join(body for _, body, _ in rules)
        text = f"Rules for {', '.join(triggers)}:\n\n{bodies}"
        steps.append({"systemMessage": {"systemMessage": text}})
    injected = state["injected"] + [name for name, _, _ in rules]
    _write_state(state_file, {"pending": [], "injected": injected}, now)
    return {"injectSteps": steps}


def handle(
    payload: dict, rules_dir: str | os.PathLike[str], state_dir: str | os.PathLike[str], now: float
) -> dict:
    """Output of the hook for one input *payload*."""
    event = payload["hookEventName"]
    if event not in ("PostToolUse", "PreInvocation"):
        raise ValueError(f"unexpected hookEventName: {event!r}")
    state_file = _state_file(payload, state_dir)
    os.makedirs(state_dir, exist_ok=True)
    # Parallel tool calls run one hook process each: the directory lock keeps
    # them from reading and writing the same state at once.
    lock = os.open(state_dir, os.O_RDONLY)
    try:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if event == "PostToolUse":
            return _record(payload, state_file, now)
        return _inject(rules_dir, state_file, now)
    finally:
        os.close(lock)


def _state_dir() -> str:
    state_home = os.environ.get("XDG_STATE_HOME") or os.path.expanduser("~/.local/state")
    return os.path.join(state_home, "ai-rules", "antigravity")


def main() -> int:
    try:
        output = handle(json.loads(sys.stdin.read()), RULES_DIR, _state_dir(), time.time())
    except Exception as error:  # top-level boundary: Antigravity gets a cause, not a traceback
        cause = " ".join(f"{type(error).__name__}: {error}".split())
        print(f"ai-rules scoped rules: {cause}", file=sys.stderr)
        return 1
    print(json.dumps(output))
    return 0


if __name__ == "__main__":
    sys.exit(main())
