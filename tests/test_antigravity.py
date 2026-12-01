"""The repository's agents.toml declares Antigravity and no longer Gemini (spec 0003, A1, A6, A8)."""

from __future__ import annotations

from pathlib import Path

from ai_rules.agent import RuleFiles, SkillDir, load_agents

REPO_ROOT = Path(__file__).resolve().parent.parent


def test_repository_declares_antigravity_and_not_gemini() -> None:
    agents = load_agents(REPO_ROOT / "agents.toml")

    assert "gemini" not in agents
    antigravity = agents["antigravity"]
    assert antigravity.name == "Antigravity"
    assert antigravity.install_dir == "~/.gemini"
    assert antigravity.supports_imports is False
    assert antigravity.entry_point is None
    assert antigravity.links == []
    assert antigravity.former_keys == ["gemini"]
    assert antigravity.rule_files == RuleFiles(output="agents/antigravity/rules", target="config/rules")
    assert antigravity.skill_dirs == [SkillDir(source="skills", target="config/skills")]
