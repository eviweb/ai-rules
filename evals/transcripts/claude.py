"""Read Claude Code transcripts (``~/.claude/projects/**/*.jsonl``)."""

from __future__ import annotations

from pathlib import Path
from typing import Iterator

from evals.events import Event, edit_kind, read_records, shell_commit_message

SOURCE = "claude"
EDIT_TOOLS = {"Edit": "new_string", "Write": "content", "MultiEdit": "", "NotebookEdit": "new_source"}
INJECTED_PREFIXES = ("<", "Base directory for this skill:")
CONTEXT_TOKEN_FIELDS = ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens")


def read_events(path: Path) -> Iterator[Event]:
    for record in read_records(path):
        if record.get("isSidechain"):
            continue
        for kind, detail, size in _facts(record):
            yield Event(SOURCE, path.stem, record.get("cwd", ""), record.get("timestamp", ""), kind, detail, size)


def _facts(record: dict) -> Iterator[tuple[str, str, int]]:
    """(kind, detail, size) of every event held by one record."""
    record_type, message = record.get("type"), record.get("message")
    if record_type in ("user", "assistant") and not isinstance(message, dict):
        return
    if record_type == "system" and record.get("subtype") == "compact_boundary":
        yield "compaction", "", 0
    elif record_type == "attachment":
        yield from _loaded_rules(record.get("attachment") or {})
    elif record_type == "user" and not (record.get("isMeta") or record.get("isCompactSummary")):
        yield from _prompt(message)
    elif record_type == "assistant":
        yield from _assistant(record)


def _loaded_rules(attachment: dict) -> Iterator[tuple[str, str, int]]:
    if attachment.get("type") == "nested_memory":
        yield "rule_load", attachment.get("path", ""), 0
    elif attachment.get("type") == "instructions":
        for loaded in attachment.get("files") or []:
            yield "rule_load", loaded.get("path", ""), 0


def _prompt(message: dict) -> Iterator[tuple[str, str, int]]:
    """The user's own words: text blocks, without injected text or tool results."""
    content = message.get("content")
    if isinstance(content, list):
        content = " ".join(b.get("text", "") for b in content if isinstance(b, dict) and b.get("type") == "text")
    text = str(content or "").strip()
    if text and not text.startswith(INJECTED_PREFIXES):
        yield "prompt", text, 0


def _assistant(record: dict) -> Iterator[tuple[str, str, int]]:
    message = record.get("message") or {}
    if message.get("model"):
        yield "model", f"{message['model']} {record.get('effort') or ''}".strip(), 0
    usage = message.get("usage") or {}
    tokens = sum(usage.get(field) or 0 for field in CONTEXT_TOKEN_FIELDS)
    if tokens:
        yield "context", "", tokens
    for block in message.get("content") or []:
        if not isinstance(block, dict):
            continue
        if block.get("type") == "text" and block.get("text", "").strip():
            yield "reply", block["text"], 0
        elif block.get("type") == "tool_use":
            yield from _tool_use(block.get("name"), block.get("input") or {}, record.get("cwd", ""))


def _tool_use(name: str, tool_input: dict, cwd: str) -> Iterator[tuple[str, str, int]]:
    if name == "Skill" and str(tool_input.get("skill", "")).startswith("ai-rules-"):
        yield "skill", tool_input["skill"], 0
    elif name in EDIT_TOOLS and tool_input.get("file_path"):
        path = tool_input["file_path"]
        yield edit_kind(path), path, len(str(tool_input.get(EDIT_TOOLS[name], "")))
    elif name == "Bash":
        target = shell_commit_message(str(tool_input.get("command", "")), cwd)
        if target:
            yield "commit_message", target, 0
