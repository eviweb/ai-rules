from pathlib import Path

import pytest

from ai_rules.agent import RuleFiles, load_agents


SAMPLE_TOML = """
[agents.claude]
name            = "Claude Code"
entry_point     = "agents/claude/CLAUDE.md"
install_dir     = "~/.claude"
supports_imports = true

  [[agents.claude.links]]
  source = "agents/claude/CLAUDE.md"
  target = "CLAUDE.md"

  [[agents.claude.links]]
  source = "rules"
  target = "rules"
"""


@pytest.fixture()
def config_file(tmp_path: Path) -> Path:
    path = tmp_path / "agents.toml"
    path.write_text(SAMPLE_TOML)
    return path


def test_load_agents_returns_all_agents(config_file: Path) -> None:
    agents = load_agents(config_file)
    assert "claude" in agents


def test_load_agents_parses_agent_fields(config_file: Path) -> None:
    agent = load_agents(config_file)["claude"]
    assert agent.key == "claude"
    assert agent.name == "Claude Code"
    assert agent.entry_point == "agents/claude/CLAUDE.md"
    assert agent.install_dir == "~/.claude"
    assert agent.supports_imports is True


def test_load_agents_parses_links(config_file: Path) -> None:
    agent = load_agents(config_file)["claude"]
    assert len(agent.links) == 2
    assert agent.links[0].source == "agents/claude/CLAUDE.md"
    assert agent.links[0].target == "CLAUDE.md"
    assert agent.links[1].source == "rules"
    assert agent.links[1].target == "rules"


def test_load_agents_defaults_supports_imports_to_false(tmp_path: Path) -> None:
    config = tmp_path / "agents.toml"
    config.write_text("""
[agents.codex]
name = "Codex"
entry_point = "agents/codex/AGENTS.md"
install_dir = "~/.codex"
""")
    agent = load_agents(config)["codex"]
    assert agent.supports_imports is False


def test_agent_install_path_expands_home(config_file: Path) -> None:
    agent = load_agents(config_file)["claude"]
    assert not str(agent.install_path).startswith("~")
    assert agent.install_path == Path.home() / ".claude"


def test_load_agents_empty_file(tmp_path: Path) -> None:
    config = tmp_path / "agents.toml"
    config.write_text("")
    assert load_agents(config) == {}


def test_load_agents_reads_flat_source_and_defaults_it_to_none(tmp_path: Path) -> None:
    path = tmp_path / "agents.toml"
    path.write_text(
        '[agents.codex]\nname = "Codex"\nentry_point = "agents/codex/AGENTS.md"\n'
        'install_dir = "~/.codex"\nflat_source = "agents/codex/AGENTS.src.md"\n\n'
        '[agents.other]\nname = "Other"\nentry_point = "o.md"\ninstall_dir = "~/.o"\n'
    )

    agents = load_agents(path)

    assert agents["codex"].flat_source == "agents/codex/AGENTS.src.md"
    assert agents["other"].flat_source is None


ANTIGRAVITY_TOML = """
[agents.antigravity]
name             = "Antigravity"
install_dir      = "~/.gemini"
former_keys      = ["gemini"]
rule_files       = { output = "agents/antigravity/rules", target = "config/rules" }
"""


def test_load_agents_reads_rule_files(tmp_path: Path) -> None:
    path = tmp_path / "agents.toml"
    path.write_text(ANTIGRAVITY_TOML)
    agent = load_agents(path)["antigravity"]
    assert agent.rule_files == RuleFiles(output="agents/antigravity/rules", target="config/rules")


def test_load_agents_rule_files_default_to_none(config_file: Path) -> None:
    assert load_agents(config_file)["claude"].rule_files is None


def test_load_agents_entry_point_is_optional(tmp_path: Path) -> None:
    path = tmp_path / "agents.toml"
    path.write_text(ANTIGRAVITY_TOML)
    assert load_agents(path)["antigravity"].entry_point is None


def test_load_agents_reads_former_keys(tmp_path: Path) -> None:
    path = tmp_path / "agents.toml"
    path.write_text(ANTIGRAVITY_TOML)
    assert load_agents(path)["antigravity"].former_keys == ["gemini"]


def test_load_agents_former_keys_default_to_empty(config_file: Path) -> None:
    assert load_agents(config_file)["claude"].former_keys == []


def test_load_agents_reads_the_triggers_of_rule_files(tmp_path: Path) -> None:
    config = tmp_path / "agents.toml"
    config.write_text(
        '[agents.a]\nname = "A"\ninstall_dir = "~/.a"\n'
        'rule_files = { output = "out", target = "rules", triggers = ["always_on"] }\n'
    )

    assert load_agents(config)["a"].rule_files == RuleFiles(output="out", target="rules", triggers=["always_on"])
