from __future__ import annotations

import os
from pathlib import Path

import pytest

from evals import audit
from tests.evals_records import claude_prompt, claude_tool, codex_item, codex_message, codex_patch, write_jsonl
from tests.evals_sessions import session

EDIT = claude_tool("Edit", {"file_path": "/work/app/a.py", "new_string": "x"})


def test_collect_reads_both_agents_and_skips_subagents_and_old_files(tmp_path: Path) -> None:
    claude_dir, codex_dir = tmp_path / "claude", tmp_path / "codex"
    write_jsonl(claude_dir / "p" / "s1.jsonl", [EDIT])
    write_jsonl(claude_dir / "p" / "s1" / "subagents" / "a.jsonl", [EDIT])
    old = write_jsonl(claude_dir / "p" / "old.jsonl", [EDIT])
    os.utime(old, (1_700_000_000, 1_700_000_000))
    write_jsonl(codex_dir / "2026" / "r.jsonl", [codex_patch("*** Update File: /w/d.py\n+x")])

    sessions = audit.collect(claude_dir, codex_dir, since="2026-11-26")

    assert sorted(sessions) == [("claude", "s1"), ("codex", "r")]


def test_collect_filters_events_by_date_and_project(tmp_path: Path) -> None:
    write_jsonl(tmp_path / "codex" / "r.jsonl", [codex_message("user", "go")])

    assert audit.collect(tmp_path / "none", tmp_path / "codex", since="2026-12-01") == {}
    assert audit.collect(tmp_path / "none", tmp_path / "codex", since="2026-11-26", project="/elsewhere") == {}


def test_collect_leaves_out_replay_sessions_unless_their_directory_is_asked_for(tmp_path: Path) -> None:
    replay = "/tmp/ai-rules-eval-abc123"
    write_jsonl(tmp_path / "codex" / "r.jsonl", [codex_item({"cwd": replay}, "session_meta"),
                                                 codex_message("user", "go")])

    assert audit.collect(tmp_path / "none", tmp_path / "codex", since="2026-11-26") == {}
    assert list(audit.collect(tmp_path / "none", tmp_path / "codex", since="2026-11-26", project=replay)) == [
        ("codex", "r")]


def test_behaviours_are_discovered_from_the_package() -> None:
    names = {module.__name__.rsplit(".", 1)[-1] for module in audit.behaviours()}

    assert names == {"address_form", "check_before_commit", "document_skill", "handoff", "model_tier",
                     "refactor", "tdd_first"}


def test_report_counts_occasions_per_behaviour_and_agent_with_missed_examples() -> None:
    sessions = {("claude", "s1"): session(
        ("prompt", "ajoute\nl'option"), ("edit", "/w/a.py", 5), ("commit_message", "/w/.private/COMMIT_MESSAGE"))}

    report = audit.render_report(sessions, since="2026-11-26", samples=3)

    assert "# Agent behaviour audit since 2026-11-26" in report
    assert "| Refactor step reported | claude | 1 | 0 | 0 % |" in report
    assert "| Handoff reported | - | 0 | 0 | - |" in report
    assert "after: “ajoute l'option”" in report


def test_report_lists_loaded_skills_and_rules_and_those_never_loaded() -> None:
    rule = str(audit.REPOSITORY / "rules" / "docs.md")
    sessions = {("claude", "s1"): session(
        ("skill", "ai-rules-test-driven-development"), ("rule_load", rule), ("rule_load", rule),
        ("rule_load", "/home/u/.claude/rules/tdd.md"), ("rule_load", "/other/project/rules/api.md"))}

    loading = audit.render_report(sessions, since="2026-11-26", samples=0).split("## Loading", 1)[1]

    assert "| ai-rules-test-driven-development | 1 | 0 |" in loading
    assert "| docs.md | 1 |" in loading
    assert "| tdd.md | 1 |" in loading
    never_skills = loading.split("Skills never invoked:", 1)[1].split("\n", 1)[0]
    never_rules = loading.split("Rules never loaded:", 1)[1].split("\n", 1)[0]
    assert "ai-rules-brainstorming" in never_skills and "test-driven" not in never_skills
    assert "api.md" in never_rules and "docs.md" not in never_rules


def test_main_prints_the_report(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    write_jsonl(tmp_path / "claude" / "p" / "s.jsonl", [claude_prompt("go"), EDIT])

    code = audit.main(["--claude-dir", str(tmp_path / "claude"), "--codex-dir", str(tmp_path / "none"),
                       "--since", "2026-11-26"])

    assert code == 0
    assert "| TDD skill before code | claude | 1 | 0 | 0 % |" in capsys.readouterr().out


def test_main_rejects_an_invalid_date_with_a_usage_error(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as error:
        audit.main(["--since", "yesterday"])

    assert error.value.code == 2
    assert "YYYY-MM-DD" in capsys.readouterr().err


def test_report_activity_omits_directories_without_prompt_edit_or_commit() -> None:
    sessions = {("claude", "s1"): session(("reply", "ok"))}

    activity = audit.render_report(sessions, since="2026-11-26", samples=0).split("## Behaviours", 1)[0]

    assert "| claude |" not in activity


def test_main_rejects_a_negative_number_of_samples(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as error:
        audit.main(["--samples", "-1"])

    assert error.value.code == 2
    assert "zero or more" in capsys.readouterr().err
