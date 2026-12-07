"""The repository's agents.toml declares Antigravity and no longer Gemini (spec 0003, A1, A6, A8)."""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

import pytest

from ai_rules.agent import Agent, Link, RuleFiles, SettingsMerge, SkillDir, load_agents
from ai_rules.installer import install_agent, remove_agent, status_agent, status_scoped_rules_hook

REPO_ROOT = Path(__file__).resolve().parent.parent


def test_repository_declares_antigravity_and_not_gemini() -> None:
    agents = load_agents(REPO_ROOT / "agents.toml")

    assert "gemini" not in agents
    antigravity = agents["antigravity"]
    assert antigravity.name == "Antigravity"
    assert antigravity.install_dir == "~/.gemini"
    assert antigravity.supports_imports is False
    assert antigravity.entry_point is None
    assert antigravity.links == [
        Link(source="hooks/antigravity-scoped-rules.py", target="config/hooks/ai-rules-scoped-rules.py")
    ]
    assert antigravity.settings_merges == [
        SettingsMerge(
            file="config/hooks.json",
            source="agents/antigravity/hooks.json",
            owned=["ai-rules-scoped-rules"],
            user_keys=["enabled"],
        )
    ]
    assert antigravity.former_keys == ["gemini"]
    assert antigravity.rule_files == RuleFiles(
        output="agents/antigravity/rules", target="config/rules", triggers=["always_on"]
    )
    assert antigravity.skill_dirs == [SkillDir(source="skills", target="config/skills")]


# --- the scoped-rules hook (spec 0005, I1, I2, I4) ---

HOOK_NAME = "ai-rules-scoped-rules"
MY_LINT = {"PostToolUse": [{"matcher": "run_command", "hooks": [{"command": "./lint.sh"}]}]}


@pytest.fixture
def antigravity(tmp_path: Path) -> Agent:
    """The repository's Antigravity agent, installed in a temporary directory."""
    declared = load_agents(REPO_ROOT / "agents.toml")["antigravity"]
    return replace(declared, install_dir=str(tmp_path / "gemini"))


def hooks_file(agent: Agent) -> Path:
    return agent.install_path / "config" / "hooks.json"


def write_hooks(agent: Agent, content: str) -> None:
    hooks_file(agent).parent.mkdir(parents=True)
    hooks_file(agent).write_text(content)


def test_hook_fragment_registers_both_events_for_the_file_tools() -> None:
    fragment = json.loads((REPO_ROOT / "agents" / "antigravity" / "hooks.json").read_text())

    command = 'python3 -I -S "$HOME/.gemini/config/hooks/ai-rules-scoped-rules.py"'
    handler = {"type": "command", "command": command, "timeout": 5}
    assert fragment == {
        HOOK_NAME: {
            "PreInvocation": [handler],
            "PostToolUse": [{"matcher": "read_file|write_file|edit_file", "hooks": [handler]}],
        }
    }


def test_install_links_the_hook_and_registers_it_next_to_the_user_hooks(antigravity: Agent) -> None:
    write_hooks(antigravity, json.dumps({"my-lint": MY_LINT}))

    install_agent(REPO_ROOT, antigravity)

    hooks = json.loads(hooks_file(antigravity).read_text())
    assert hooks["my-lint"] == MY_LINT
    assert HOOK_NAME in hooks
    link = antigravity.install_path / "config" / "hooks" / "ai-rules-scoped-rules.py"
    assert link.resolve() == REPO_ROOT / "hooks" / "antigravity-scoped-rules.py"


def test_remove_takes_the_hook_out_and_keeps_the_user_hooks(antigravity: Agent) -> None:
    write_hooks(antigravity, json.dumps({"my-lint": MY_LINT}))
    install_agent(REPO_ROOT, antigravity)

    remove_agent(REPO_ROOT, antigravity)

    assert json.loads(hooks_file(antigravity).read_text()) == {"my-lint": MY_LINT}
    assert not (antigravity.install_path / "config" / "hooks" / "ai-rules-scoped-rules.py").is_symlink()


def test_remove_deletes_the_hooks_file_ai_rules_created(antigravity: Agent) -> None:
    install_agent(REPO_ROOT, antigravity)

    remove_agent(REPO_ROOT, antigravity)

    assert not hooks_file(antigravity).exists()


def set_hook_enabled(agent: Agent, enabled: bool) -> None:
    hooks = json.loads(hooks_file(agent).read_text())
    hooks[HOOK_NAME]["enabled"] = enabled
    hooks_file(agent).write_text(json.dumps(hooks))


def test_update_keeps_the_hook_the_user_disabled(antigravity: Agent) -> None:
    install_agent(REPO_ROOT, antigravity)
    set_hook_enabled(antigravity, False)

    install_agent(REPO_ROOT, antigravity)

    assert json.loads(hooks_file(antigravity).read_text())[HOOK_NAME]["enabled"] is False


@pytest.mark.parametrize("updated_in_between", [False, True])
def test_remove_takes_out_a_disabled_hook(antigravity: Agent, updated_in_between: bool) -> None:
    write_hooks(antigravity, json.dumps({"my-lint": MY_LINT}))
    install_agent(REPO_ROOT, antigravity)
    set_hook_enabled(antigravity, False)
    if updated_in_between:
        install_agent(REPO_ROOT, antigravity)

    remove_agent(REPO_ROOT, antigravity)

    assert json.loads(hooks_file(antigravity).read_text()) == {"my-lint": MY_LINT}


def test_files_status_of_a_disabled_hook_asks_for_no_patch(antigravity: Agent) -> None:
    install_agent(REPO_ROOT, antigravity)
    set_hook_enabled(antigravity, False)

    assert ("config/hooks.json", "ok") in status_agent(REPO_ROOT, antigravity)


def test_hook_status_of_a_disabled_hook_says_so(antigravity: Agent) -> None:
    install_agent(REPO_ROOT, antigravity)
    set_hook_enabled(antigravity, False)

    status = dict(status_scoped_rules_hook(REPO_ROOT, antigravity))

    assert status["registration"] == 'disabled ("enabled": false in hooks.json)'


def test_install_leaves_an_unreadable_hooks_file_and_still_links_the_core_rules(
    antigravity: Agent,
) -> None:
    write_hooks(antigravity, "{ not json")

    install_agent(REPO_ROOT, antigravity)

    assert hooks_file(antigravity).read_text() == "{ not json"
    assert (antigravity.install_path / "config" / "rules" / "ai-rules-language.md").is_symlink()
    assert not (antigravity.install_path / "config" / "rules" / "ai-rules-shell.md").exists()
    assert dict(status_scoped_rules_hook(REPO_ROOT, antigravity))["registration"] == "parse error"


def test_hook_status_of_an_installed_agent_is_ok(antigravity: Agent) -> None:
    install_agent(REPO_ROOT, antigravity)

    status = dict(status_scoped_rules_hook(REPO_ROOT, antigravity))

    assert status["link"] == "ok"
    assert status["registration"] == "ok"
    assert status["python3"].startswith("ok (")


def test_hook_status_of_a_missing_install_says_what_to_run(antigravity: Agent) -> None:
    status = dict(status_scoped_rules_hook(REPO_ROOT, antigravity))

    assert status["link"] == "not linked (run ai-rules install)"
    assert status["registration"] == "not registered in hooks.json (run ai-rules update)"


def test_hook_status_is_empty_for_an_agent_without_the_hook() -> None:
    claude = load_agents(REPO_ROOT / "agents.toml")["claude"]

    assert status_scoped_rules_hook(REPO_ROOT, claude) == []
