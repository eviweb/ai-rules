from __future__ import annotations

from pathlib import Path

from evals.transcripts import claude
from tests.evals_records import claude_assistant, claude_attachment, claude_prompt, claude_tool, write_jsonl


def read(tmp_path: Path, records: list) -> list[tuple[str, str]]:
    path = write_jsonl(tmp_path / "p" / "s1.jsonl", records)
    return [(event.kind, event.detail) for event in claude.read_events(path)]


def test_read_events_tool_calls_yield_skills_edits_and_commit_messages(tmp_path: Path) -> None:
    events = read(tmp_path, [
        claude_tool("Skill", {"skill": "ai-rules-test-driven-development"}),
        claude_tool("Edit", {"file_path": "/work/app/src/cli.py", "new_string": "x = 1"}),
        claude_tool("Write", {"file_path": "/work/app/.private/COMMIT_MESSAGE", "content": "feat: x"}),
        claude_tool("Bash", {"command": "cat > .private/COMMIT_MESSAGE <<'EOF'\nfix: y\nEOF"}),
        claude_tool("Bash", {"command": "ls"}),
        "garbage line",
    ])

    assert events == [
        ("skill", "ai-rules-test-driven-development"),
        ("edit", "/work/app/src/cli.py"),
        ("commit_message", "/work/app/.private/COMMIT_MESSAGE"),
        ("commit_message", "/work/app/.private/COMMIT_MESSAGE"),
    ]


def test_read_events_prompts_skip_injected_text(tmp_path: Path) -> None:
    events = read(tmp_path, [
        claude_prompt([{"type": "text", "text": "prépare la PR"}]),
        claude_prompt("<local-command-stdout>Compacted</local-command-stdout>"),
        claude_prompt("Base directory for this skill: /home/u/.claude/skills/x"),
        claude_prompt("This session is being continued", isCompactSummary=True),
        claude_prompt("injected", isMeta=True),
        claude_prompt([{"type": "tool_result", "content": "ok"}]),
    ])

    assert events == [("prompt", "prépare la PR")]


def test_read_events_assistant_text_yields_reply_model_and_context_size(tmp_path: Path) -> None:
    usage = {"input_tokens": 5, "cache_read_input_tokens": 100, "cache_creation_input_tokens": 20}
    path = write_jsonl(tmp_path / "s.jsonl", [
        claude_assistant({"type": "text", "text": "rien à refactoriser"}, effort="medium",
                         message={"model": "claude-x", "usage": usage}),
    ])

    events = list(claude.read_events(path))

    assert [(e.kind, e.detail, e.size) for e in events] == [
        ("model", "claude-x medium", 0), ("context", "", 125), ("reply", "rien à refactoriser", 0)]


def test_read_events_compaction_and_loaded_rules(tmp_path: Path) -> None:
    events = read(tmp_path, [
        {"type": "system", "subtype": "compact_boundary", "timestamp": "2026-11-30T09:00:00Z"},
        claude_attachment({"type": "nested_memory", "path": "/repo/rules/docs.md"}),
        claude_attachment({"type": "instructions", "files": [{"path": "/home/u/.claude/CLAUDE.md"}]}),
        claude_attachment({"type": "skill_listing", "content": "x"}),
    ])

    assert events == [
        ("compaction", ""), ("rule_load", "/repo/rules/docs.md"), ("rule_load", "/home/u/.claude/CLAUDE.md")]


def test_read_events_sidechain_records_are_ignored(tmp_path: Path) -> None:
    record = claude_tool("Edit", {"file_path": "/work/app/a.py", "new_string": "x"})
    record["isSidechain"] = True

    assert read(tmp_path, [record]) == []


def test_read_events_record_whose_message_is_not_an_object_is_skipped(tmp_path: Path) -> None:
    records = [{"type": kind, "timestamp": "2026-11-30T09:00:00Z", "message": "text"} for kind in ("user", "assistant")]

    assert read(tmp_path, records) == []
