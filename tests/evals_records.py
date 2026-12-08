"""Builders of the transcript records the audit reads (Claude Code and Codex shapes)."""

from __future__ import annotations

import json
from pathlib import Path

DAY = "2026-11-30T09:00:00.000Z"


def write_jsonl(path: Path, records: list) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(json.dumps(record) for record in records) + "\n")
    return path


def claude_prompt(content: object, **extra: object) -> dict:
    return {"type": "user", "timestamp": DAY, "cwd": "/work/app", "message": {"content": content}, **extra}


def claude_assistant(*blocks: dict, **extra: object) -> dict:
    message = {"content": list(blocks), **extra.pop("message", {})}
    return {"type": "assistant", "timestamp": DAY, "cwd": "/work/app", "message": message, **extra}


def claude_tool(name: str, tool_input: dict) -> dict:
    return claude_assistant({"type": "tool_use", "name": name, "input": tool_input})


def claude_attachment(attachment: dict) -> dict:
    return {"type": "attachment", "timestamp": DAY, "cwd": "/work/app", "attachment": attachment}


def codex_item(payload: dict, record_type: str = "response_item") -> dict:
    return {"type": record_type, "timestamp": DAY, "payload": payload}


def codex_message(role: str, text: str) -> dict:
    kind = "input_text" if role == "user" else "output_text"
    return codex_item({"type": "message", "role": role, "content": [{"type": kind, "text": text}]})


def codex_exec(cmd: str, workdir: str = "/work/svc") -> dict:
    arguments = json.dumps({"cmd": cmd, "workdir": workdir})
    return codex_item({"type": "function_call", "name": "exec_command", "arguments": arguments})


def codex_patch(body: str) -> dict:
    return codex_item({"type": "custom_tool_call", "name": "apply_patch", "input": body})
