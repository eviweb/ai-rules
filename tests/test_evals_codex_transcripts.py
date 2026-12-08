from __future__ import annotations

from pathlib import Path

from evals.transcripts import codex
from tests.evals_records import codex_exec, codex_item, codex_message, codex_patch, write_jsonl

META = codex_item({"cwd": "/work/svc", "source": "vscode"}, "session_meta")


def read(tmp_path: Path, records: list) -> list[tuple[str, str]]:
    path = write_jsonl(tmp_path / "2026" / "rollout-x.jsonl", records)
    return [(event.kind, event.detail) for event in codex.read_events(path)]


def test_read_events_messages_yield_prompts_and_replies_without_injected_text(tmp_path: Path) -> None:
    events = read(tmp_path, [
        META,
        codex_message("user", "# AGENTS.md instructions"),
        codex_message("user", "<environment_context>x</environment_context>"),
        codex_message("developer", "policy"),
        codex_message("user", "corrige le test"),
        codex_item({"type": "user_message", "message": "corrige le test"}, "event_msg"),
        codex_message("assistant", "Je regarde."),
    ])

    assert events == [("prompt", "corrige le test"), ("reply", "Je regarde.")]


def test_read_events_tool_calls_yield_skills_edits_and_commit_messages(tmp_path: Path) -> None:
    patch = ("*** Begin Patch\n*** Update File: /work/svc/lib/a.py\n@@\n+x = 1\n"
             "*** Add File: /work/svc/README.md\n+" + "y" * 10 + "\n*** End Patch")
    path = write_jsonl(tmp_path / "rollout-x.jsonl", [
        META,
        codex_exec("sed -n 1,200p /home/u/.agents/skills/ai-rules-systematic-debugging/SKILL.md"),
        codex_patch(patch),
        codex_exec("printf 'feat: z' > .private/COMMIT_MESSAGE"),
        codex_exec("ls"),
    ])

    events = list(codex.read_events(path))

    assert [(e.kind, e.detail) for e in events] == [
        ("skill", "ai-rules-systematic-debugging"),
        ("edit", "/work/svc/lib/a.py"),
        ("edit", "/work/svc/README.md"),
        ("commit_message", "/work/svc/.private/COMMIT_MESSAGE"),
    ]
    assert events[2].size == 10
    assert {e.project for e in events} == {"/work/svc"}


def test_read_events_javascript_exec_calls_are_read_for_skills_commits_and_patches(tmp_path: Path) -> None:
    code = ('await tools.exec_command({"cmd":"cat ~/.agents/skills/ai-rules-writing-plans/SKILL.md'
            ' && printf x > .private/COMMIT_MESSAGE"});\n'
            'await tools.apply_patch("*** Begin Patch\\n*** Update File: /work/svc/a.py\\n+x\\n*** End Patch");')

    events = read(tmp_path, [codex_item({"type": "custom_tool_call", "name": "exec", "input": code})])

    assert sorted(events) == [
        ("commit_message", ".private/COMMIT_MESSAGE"),
        ("edit", "/work/svc/a.py"),
        ("skill", "ai-rules-writing-plans"),
    ]


def test_read_events_model_context_size_and_compaction(tmp_path: Path) -> None:
    usage = {"last_token_usage": {"input_tokens": 36750}}
    path = write_jsonl(tmp_path / "rollout-x.jsonl", [
        codex_item({"cwd": "/work/svc", "model": "gpt-x", "effort": "medium"}, "turn_context"),
        codex_item({"type": "token_count", "info": usage}, "event_msg"),
        codex_item({"type": "token_count", "info": None}, "event_msg"),
        codex_item({"type": "compaction"}),
    ])

    assert [(e.kind, e.detail, e.size) for e in codex.read_events(path)] == [
        ("model", "gpt-x medium", 0), ("context", "", 36750), ("compaction", "", 0)]


def test_read_events_subagent_sessions_are_ignored(tmp_path: Path) -> None:
    meta = codex_item({"cwd": "/work/svc", "source": {"subagent": {"other": "guardian"}}}, "session_meta")

    assert read(tmp_path, [meta, codex_message("assistant", "approved")]) == []
