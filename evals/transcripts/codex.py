"""Read Codex transcripts (``~/.codex/sessions/**/*.jsonl``)."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Iterator

from evals.events import Event, edit_kind, read_records, shell_commit_message

SOURCE = "codex"
SKILL_READ = re.compile(r"skills/(ai-rules-[a-z0-9-]+)/SKILL\.md")
PATCH_FILE = re.compile(r"^\*\*\* (?:Update|Add) File: (.+)$")
INJECTED_PREFIXES = ("<", "# AGENTS.md")


def read_events(path: Path) -> Iterator[Event]:
    """Events of one session; a subagent session (approval guardian...) yields none."""
    project, last_prompt = "", ""
    for record in read_records(path):
        record_type, payload = record.get("type"), record.get("payload")
        if not isinstance(payload, dict):
            continue
        if record_type == "session_meta" and isinstance(payload.get("source"), dict):
            if "subagent" in payload["source"]:
                return
        if record_type in ("session_meta", "turn_context") and payload.get("cwd"):
            project = payload["cwd"]
        for kind, detail, size, workdir in _facts(record_type, payload, project):
            # Some versions record a prompt twice: as a message and as a user_message event.
            if kind == "prompt":
                if detail == last_prompt:
                    continue
                last_prompt = detail
            elif kind == "reply":
                last_prompt = ""
            yield Event(SOURCE, path.stem, workdir or project, record.get("timestamp", ""), kind, detail, size)


def _facts(record_type: str, payload: dict, project: str) -> Iterator[tuple[str, str, int, str]]:
    """(kind, detail, size, working directory) of every event held by one record."""
    kind = payload.get("type")
    if record_type == "turn_context" and payload.get("model"):
        yield "model", f"{payload['model']} {payload.get('effort') or ''}".strip(), 0, ""
    elif kind == "compaction":
        yield "compaction", "", 0, ""
    elif kind == "token_count":
        tokens = ((payload.get("info") or {}).get("last_token_usage") or {}).get("input_tokens")
        if tokens:
            yield "context", "", tokens, ""
    elif kind == "user_message":
        yield from _prompt(str(payload.get("message", "")))
    elif kind == "message":
        text = " ".join(b.get("text", "") for b in payload.get("content") or [] if isinstance(b, dict))
        if payload.get("role") == "user":
            yield from _prompt(text)
        elif payload.get("role") == "assistant" and text.strip():
            yield "reply", text, 0, ""
    elif kind in ("custom_tool_call", "function_call"):
        yield from _tool_call(payload, project)


def _prompt(text: str) -> Iterator[tuple[str, str, int, str]]:
    text = text.strip()
    if text and not text.startswith(INJECTED_PREFIXES):
        yield "prompt", text, 0, ""


def _tool_call(payload: dict, project: str) -> Iterator[tuple[str, str, int, str]]:
    name = payload.get("name")
    if payload.get("type") == "custom_tool_call":
        text = str(payload.get("input", ""))
        if name == "apply_patch":
            yield from _patched_files(text)
        elif name == "exec":
            # JavaScript calling tools.exec_command(...) or tools.apply_patch("...").
            yield from _shell(text, project)
            if "*** " in text:
                yield from _patched_files(text.replace("\\n", "\n"))
        return
    try:
        arguments = json.loads(payload.get("arguments") or "{}")
    except ValueError:
        return
    if name == "apply_patch":
        yield from _patched_files(str(arguments.get("input", "")))
    elif name in ("exec_command", "shell"):
        command = arguments.get("cmd") or arguments.get("command") or ""
        command = " ".join(command) if isinstance(command, list) else str(command)
        yield from _shell(command, arguments.get("workdir") or project)


def _shell(command: str, workdir: str) -> Iterator[tuple[str, str, int, str]]:
    for skill in SKILL_READ.findall(command):
        yield "skill", skill, 0, workdir
    target = shell_commit_message(command, workdir)
    if target:
        yield "commit_message", target, 0, workdir


def _patched_files(patch: str) -> Iterator[tuple[str, str, int, str]]:
    current, size = None, 0
    for line in patch.splitlines():
        match = PATCH_FILE.match(line)
        if match:
            if current:
                yield edit_kind(current), current, size, ""
            current, size = match.group(1).strip(), 0
        elif current and line.startswith("+"):
            size += len(line) - 1
    if current:
        yield edit_kind(current), current, size, ""
