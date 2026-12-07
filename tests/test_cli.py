from __future__ import annotations

import shutil
from pathlib import Path

import pytest
from typer.testing import CliRunner

from ai_rules import __version__
from ai_rules.cli import app

RUNNER = CliRunner()

# ---------------------------------------------------------------------------
# Fixture
# ---------------------------------------------------------------------------

REAL_REPO = Path(__file__).parent.parent


def _agents_toml(install_root: Path) -> str:
    """agents.toml identical to the real one but with install_dirs in tmp."""
    return f"""
[agents.claude]
name             = "Claude Code"
entry_point      = "agents/claude/CLAUDE.md"
install_dir      = "{install_root}/claude"
supports_imports = true

  [[agents.claude.links]]
  source = "agents/claude/CLAUDE.md"
  target = "CLAUDE.md"

  [[agents.claude.links]]
  source = "rules"
  target = "rules"

  [[agents.claude.links]]
  source = "settings.json"
  target = "settings.json"

  [[agents.claude.links]]
  source = "hooks/pre-tool-guard.py"
  target = "hooks/ai-rules-pre-tool-guard.py"

[agents.codex]
name               = "Codex"
entry_point        = "agents/codex/AGENTS.md"
install_dir        = "{install_root}/codex"
supports_imports   = false
condense_flat_file = false
flat_source        = "agents/codex/AGENTS.src.md"

  [[agents.codex.links]]
  source = "agents/codex/AGENTS.md"
  target = "AGENTS.md"

  [[agents.codex.config_patches]]
  file  = "config.toml"
  key   = "project_doc_max_bytes"
  value = 131072

[agents.antigravity]
name             = "Antigravity"
install_dir      = "{install_root}/antigravity"
supports_imports = false
former_keys      = ["gemini"]
rule_files       = {{ output = "agents/antigravity/rules", target = "config/rules" }}
"""


@pytest.fixture()
def repo(tmp_path: Path) -> Path:
    """Minimal repo wired to tmp install dirs, real rules/agents content copied."""
    repo_root = tmp_path / "repo"
    repo_root.mkdir()

    install_root = tmp_path / "install"
    install_root.mkdir()

    (repo_root / "agents.toml").write_text(_agents_toml(install_root))
    shutil.copytree(REAL_REPO / "rules", repo_root / "rules")
    shutil.copytree(REAL_REPO / "core", repo_root / "core")
    shutil.copytree(REAL_REPO / "agents", repo_root / "agents")
    shutil.copytree(REAL_REPO / "hooks", repo_root / "hooks")
    if (REAL_REPO / "settings.json").exists():
        shutil.copy2(REAL_REPO / "settings.json", repo_root / "settings.json")

    return repo_root


def invoke(args: list[str], repo: Path) -> object:
    return RUNNER.invoke(app, args, env={"AI_RULES_HOME": str(repo)})


# ---------------------------------------------------------------------------
# --version
# ---------------------------------------------------------------------------


def test_version(repo: Path) -> None:
    result = invoke(["--version"], repo)
    assert result.exit_code == 0
    assert __version__ in result.output


# ---------------------------------------------------------------------------
# list
# ---------------------------------------------------------------------------


def test_list_shows_all_agents(repo: Path) -> None:
    result = invoke(["list"], repo)
    assert result.exit_code == 0
    assert "claude" in result.output
    assert "codex" in result.output
    assert "antigravity" in result.output


def test_list_labels_import_mode(repo: Path) -> None:
    result = invoke(["list"], repo)
    assert "native imports" in result.output
    assert "generated flat file" in result.output


# ---------------------------------------------------------------------------
# status
# ---------------------------------------------------------------------------


def test_status_all_agents_not_installed(repo: Path) -> None:
    result = invoke(["status"], repo)
    assert result.exit_code == 0
    assert "[claude]" in result.output
    assert "[codex]" in result.output
    assert "[antigravity]" in result.output
    assert "not installed" in result.output


def test_status_single_agent(repo: Path) -> None:
    result = invoke(["status", "codex"], repo)
    assert result.exit_code == 0
    assert "[codex]" in result.output
    assert "[claude]" not in result.output
    assert "[antigravity]" not in result.output


def test_status_shows_ok_after_install(repo: Path) -> None:
    invoke(["install"], repo)
    result = invoke(["status"], repo)
    assert "ok" in result.output


def test_status_reports_a_missing_model_tiers_file_without_failing(repo: Path) -> None:
    result = invoke(["status"], repo)

    assert result.exit_code == 0
    assert "[model tiers]" in result.output
    assert "missing (optional)" in result.output


def test_status_reports_a_stale_model_tiers_file_without_failing(
    repo: Path, xdg_config_home: Path
) -> None:
    tiers = xdg_config_home / "ai-rules" / "model-tiers.md"
    tiers.parent.mkdir(parents=True)
    tiers.write_text("checked: 2000-01-01\n")

    result = invoke(["status", "claude"], repo)

    assert result.exit_code == 0
    assert "[model tiers]" in result.output
    assert "stale: checked 2000-01-01" in result.output


def test_status_reports_the_guard_before_install(repo: Path) -> None:
    result = invoke(["status", "claude"], repo)

    assert "[guard] pre-tool-guard" in result.output
    assert "not linked" in result.output
    assert "not registered" in result.output
    assert "python3" in result.output


def test_status_reports_the_guard_linked_after_install(repo: Path) -> None:
    invoke(["install", "claude"], repo)

    result = invoke(["status", "claude"], repo)

    assert "✓  link" in result.output


def test_status_omits_the_guard_for_agents_without_it(repo: Path) -> None:
    assert "[guard]" not in invoke(["status", "codex"], repo).output


def test_status_unknown_agent_exits_2(repo: Path) -> None:
    result = invoke(["status", "unknown"], repo)
    assert result.exit_code == 2


# ---------------------------------------------------------------------------
# install
# ---------------------------------------------------------------------------


def test_install_all_agents_creates_symlinks(repo: Path, tmp_path: Path) -> None:
    result = invoke(["install"], repo)
    assert result.exit_code == 0
    assert "Done." in result.output
    assert (tmp_path / "install" / "claude" / "CLAUDE.md").is_symlink()
    assert (tmp_path / "install" / "codex" / "AGENTS.md").is_symlink()


def test_install_single_agent(repo: Path, tmp_path: Path) -> None:
    result = invoke(["install", "codex"], repo)
    assert result.exit_code == 0
    assert (tmp_path / "install" / "codex" / "AGENTS.md").is_symlink()
    assert not (tmp_path / "install" / "claude" / "CLAUDE.md").exists()


def test_install_dry_run_makes_no_changes(repo: Path, tmp_path: Path) -> None:
    result = invoke(["install", "--dry-run"], repo)
    assert result.exit_code == 0
    assert "Dry run" in result.output
    assert not (tmp_path / "install" / "claude" / "CLAUDE.md").exists()


def test_install_unknown_agent_exits_2(repo: Path) -> None:
    result = invoke(["install", "unknown"], repo)
    assert result.exit_code == 2


def test_install_is_idempotent(repo: Path) -> None:
    invoke(["install"], repo)
    result = invoke(["install"], repo)
    assert result.exit_code == 0
    assert "already linked" in result.output


# ---------------------------------------------------------------------------
# remove
# ---------------------------------------------------------------------------


def test_remove_all_agents_unlinks(repo: Path, tmp_path: Path) -> None:
    invoke(["install"], repo)
    result = invoke(["remove"], repo)
    assert result.exit_code == 0
    assert "Done." in result.output
    assert not (tmp_path / "install" / "claude" / "CLAUDE.md").exists()
    assert not (tmp_path / "install" / "codex" / "AGENTS.md").exists()


def test_remove_single_agent(repo: Path, tmp_path: Path) -> None:
    invoke(["install"], repo)
    invoke(["remove", "codex"], repo)
    assert not (tmp_path / "install" / "codex" / "AGENTS.md").exists()
    assert (tmp_path / "install" / "claude" / "CLAUDE.md").is_symlink()


def test_remove_dry_run_keeps_symlinks(repo: Path, tmp_path: Path) -> None:
    invoke(["install"], repo)
    result = invoke(["remove", "--dry-run"], repo)
    assert result.exit_code == 0
    assert "Dry run" in result.output
    assert (tmp_path / "install" / "claude" / "CLAUDE.md").is_symlink()


def test_remove_unknown_agent_exits_2(repo: Path) -> None:
    result = invoke(["remove", "unknown"], repo)
    assert result.exit_code == 2


# ---------------------------------------------------------------------------
# generate
# ---------------------------------------------------------------------------


def test_generate_writes_flat_file_for_codex(repo: Path) -> None:
    result = invoke(["generate"], repo)
    assert result.exit_code == 0
    assert "generated" in result.output
    assert (repo / "agents" / "codex" / "AGENTS.md").exists()


def test_generate_skips_native_import_agents(repo: Path) -> None:
    result = invoke(["generate"], repo)
    assert result.exit_code == 0
    assert "claude" not in result.output


def test_generate_dry_run_writes_nothing(repo: Path, tmp_path: Path) -> None:
    output = repo / "agents" / "codex" / "AGENTS.md"
    size_before = output.stat().st_size if output.exists() else None
    result = invoke(["generate", "--dry-run"], repo)
    assert result.exit_code == 0
    assert "[dry-run]" in result.output
    if size_before is not None:
        assert output.stat().st_size == size_before


def test_generate_single_agent(repo: Path) -> None:
    result = invoke(["generate", "codex"], repo)
    assert result.exit_code == 0
    assert "generated" in result.output


def test_generate_native_import_agent_outputs_no_agents_message(repo: Path) -> None:
    result = invoke(["generate", "claude"], repo)
    assert result.exit_code == 0
    assert "No agents requiring" in result.output


# ---------------------------------------------------------------------------
# verify
# ---------------------------------------------------------------------------


def test_verify_exits_0_when_in_sync(repo: Path) -> None:
    invoke(["generate"], repo)
    result = invoke(["verify"], repo)
    assert result.exit_code == 0
    assert "OK" in result.output


def test_verify_exits_1_when_stale(repo: Path) -> None:
    invoke(["generate"], repo)
    (repo / "core" / "language.md").write_text("# Updated language rule\n")
    result = invoke(["verify"], repo)
    assert result.exit_code == 1
    assert "STALE" in result.output


def test_verify_exits_1_when_flat_file_missing(repo: Path) -> None:
    flat = repo / "agents" / "codex" / "AGENTS.md"
    if flat.exists():
        flat.unlink()
    result = invoke(["verify"], repo)
    assert result.exit_code == 1
    assert "STALE" in result.output


def test_verify_skips_native_import_agents(repo: Path) -> None:
    invoke(["generate"], repo)
    result = invoke(["verify", "claude"], repo)
    assert result.exit_code == 0
    assert "No agents requiring" in result.output


def test_verify_single_agent(repo: Path) -> None:
    invoke(["generate"], repo)
    result = invoke(["verify", "codex"], repo)
    assert result.exit_code == 0
    assert "OK" in result.output


# ---------------------------------------------------------------------------
# update
# ---------------------------------------------------------------------------


def test_update_installs_when_not_present(repo: Path, tmp_path: Path) -> None:
    result = invoke(["update"], repo)
    assert result.exit_code == 0
    assert (tmp_path / "install" / "claude" / "CLAUDE.md").is_symlink()


def test_update_is_idempotent(repo: Path) -> None:
    invoke(["install"], repo)
    result = invoke(["update"], repo)
    assert result.exit_code == 0
    assert "already linked" in result.output


def test_update_regenerates_flat_file_for_codex(repo: Path) -> None:
    invoke(["install"], repo)
    (repo / "core" / "language.md").write_text("# Language\n\nUpdated rule.\n")
    result = invoke(["update", "codex"], repo)
    assert result.exit_code == 0
    assert "regenerated" in result.output
    assert "Updated rule." in (repo / "agents" / "codex" / "AGENTS.md").read_text()


def test_update_dry_run_does_not_regenerate(repo: Path) -> None:
    invoke(["generate"], repo)
    original = (repo / "agents" / "codex" / "AGENTS.md").read_text()
    (repo / "core" / "language.md").write_text("# Language\n\nUpdated rule.\n")
    invoke(["update", "--dry-run"], repo)
    assert (repo / "agents" / "codex" / "AGENTS.md").read_text() == original


def test_update_skips_regeneration_for_native_import_agents(repo: Path) -> None:
    invoke(["install"], repo)
    result = invoke(["update", "claude"], repo)
    assert result.exit_code == 0
    assert "regenerated" not in result.output


def test_update_migrates_legacy_backups(repo: Path, tmp_path: Path) -> None:
    invoke(["install"], repo)
    legacy_dir = tmp_path / "install" / "codex" / "backup-20240101-120000"
    legacy_dir.mkdir()
    (legacy_dir / "AGENTS.md").write_text("old")
    result = invoke(["update", "codex"], repo)
    assert result.exit_code == 0
    assert "MIGRATE" in result.output
    assert not legacy_dir.exists()


# ---------------------------------------------------------------------------
# global options
# ---------------------------------------------------------------------------


def test_quiet_suppresses_action_output(repo: Path) -> None:
    result = RUNNER.invoke(
        app, ["--quiet", "install"], env={"AI_RULES_HOME": str(repo)}
    )
    assert result.exit_code == 0
    assert "LINK" not in result.output
    assert "Done." not in result.output


def test_quiet_still_shows_errors(repo: Path) -> None:
    result = RUNNER.invoke(
        app, ["--quiet", "install", "unknown"], env={"AI_RULES_HOME": str(repo)}
    )
    assert result.exit_code == 2
    assert "Error" in result.output


def test_no_log_disables_file_logging(repo: Path, tmp_path: Path) -> None:
    result = RUNNER.invoke(
        app, ["--no-log", "list"], env={"AI_RULES_HOME": str(repo)}
    )
    assert result.exit_code == 0
    log_dir = tmp_path / "state" / "ai-rules" / "logs"
    assert not log_dir.exists()


def test_file_logging_creates_log_file(repo: Path, tmp_path: Path) -> None:
    invoke(["list"], repo)
    log_dir = tmp_path / "state" / "ai-rules" / "logs"
    assert log_dir.exists()
    assert any(log_dir.glob("ai-rules-*.log"))


def test_log_dir_overrides_log_directory(repo: Path, tmp_path: Path) -> None:
    custom_log_dir = tmp_path / "custom-logs"
    result = RUNNER.invoke(
        app,
        ["--log-dir", str(custom_log_dir), "list"],
        env={"AI_RULES_HOME": str(repo)},
    )
    assert result.exit_code == 0
    assert any(custom_log_dir.glob("ai-rules-*.log"))


# ---------------------------------------------------------------------------
# outside repo
# ---------------------------------------------------------------------------


def test_error_when_no_repo_found(tmp_path: Path) -> None:
    result = RUNNER.invoke(app, ["list"], env={"AI_RULES_HOME": str(tmp_path)})
    assert result.exit_code == 1


# ---------------------------------------------------------------------------
# Antigravity rule files (spec 0003, A2, M4)
# ---------------------------------------------------------------------------

ANTIGRAVITY_RULES = Path("agents") / "antigravity" / "rules"


@pytest.fixture()
def repo_without_rule_files(repo: Path) -> Path:
    """The fixture repo before any Antigravity rule file was generated."""
    shutil.rmtree(repo / ANTIGRAVITY_RULES, ignore_errors=True)
    return repo


def _expected_rule_names(repo: Path) -> list[str]:
    return sorted(f"ai-rules-{p.name}" for d in ("core", "rules") for p in (repo / d).glob("*.md"))


def test_generate_writes_antigravity_rule_files(repo: Path) -> None:
    result = invoke(["generate"], repo)

    assert result.exit_code == 0
    assert "generated agents/antigravity/rules/" in result.output
    output = repo / ANTIGRAVITY_RULES
    assert sorted(p.name for p in output.iterdir()) == _expected_rule_names(repo)


def test_generate_antigravity_alone(repo: Path) -> None:
    result = invoke(["generate", "antigravity"], repo)

    assert result.exit_code == 0
    assert (repo / ANTIGRAVITY_RULES / "ai-rules-shell.md").exists()
    assert "agents/codex/AGENTS.md" not in result.output


def test_generate_dry_run_writes_no_rule_file(repo_without_rule_files: Path) -> None:
    repo = repo_without_rule_files
    result = invoke(["generate", "--dry-run", "antigravity"], repo)

    assert result.exit_code == 0
    assert "[dry-run] would generate agents/antigravity/rules/" in result.output
    assert not (repo / ANTIGRAVITY_RULES).exists()


def test_generate_reports_a_deleted_orphan(repo: Path) -> None:
    output = repo / ANTIGRAVITY_RULES
    output.mkdir(parents=True, exist_ok=True)
    (output / "ai-rules-gone.md").write_text("old\n")

    result = invoke(["generate", "antigravity"], repo)

    assert "deleted ai-rules-gone.md" in result.output
    assert not (output / "ai-rules-gone.md").exists()


def test_update_regenerates_rule_files(repo: Path) -> None:
    invoke(["generate", "antigravity"], repo)
    (repo / "rules" / "shell.md").write_text('---\npaths:\n  - "**/*.sh"\n---\n# Shell\n\nUpdated.\n')

    result = invoke(["update", "antigravity"], repo)

    assert result.exit_code == 0
    assert "regenerated agents/antigravity/rules/" in result.output
    assert "Updated." in (repo / ANTIGRAVITY_RULES / "ai-rules-shell.md").read_text()


def test_update_dry_run_does_not_regenerate_rule_files(repo_without_rule_files: Path) -> None:
    repo = repo_without_rule_files
    result = invoke(["update", "--dry-run", "antigravity"], repo)

    assert "[dry-run] would regenerate agents/antigravity/rules/" in result.output
    assert not (repo / ANTIGRAVITY_RULES).exists()


def test_list_shows_generated_rule_files(repo: Path) -> None:
    result = invoke(["list"], repo)

    line = next(line for line in result.output.splitlines() if "antigravity" in line)
    assert "generated rule files" in line


def test_install_gemini_is_an_unknown_agent(repo: Path) -> None:
    result = invoke(["install", "gemini"], repo)

    assert result.exit_code == 2
    assert "unknown agent 'gemini'" in result.output
    assert "antigravity" in result.output


# ---------------------------------------------------------------------------
# verify: rule files and skills (spec 0003, V1-V5)
# ---------------------------------------------------------------------------

SKILLS_FOR_TWO_AGENTS = """
  [[agents.codex.skill_dirs]]
  source = "skills"
  target = "skills"

  [[agents.antigravity.skill_dirs]]
  source = "skills"
  target = "config/skills"
"""


def _broken_skill(repo: Path) -> None:
    skill = repo / "skills" / "ai-rules-broken"
    skill.mkdir(parents=True)
    (skill / "SKILL.md").write_text("---\nname: ai-rules-broken\n---\n# Broken\n")


def _with_skills_for_two_agents(repo: Path) -> None:
    toml = repo / "agents.toml"
    toml.write_text(toml.read_text() + SKILLS_FOR_TWO_AGENTS)


def test_verify_checks_antigravity_rule_files(repo: Path) -> None:
    invoke(["generate"], repo)
    result = invoke(["verify", "antigravity"], repo)
    assert result.exit_code == 0
    assert "OK      agents/antigravity/rules/" in result.output


def test_verify_fails_on_a_stale_rule_file(repo: Path) -> None:
    invoke(["generate"], repo)
    (repo / "rules" / "shell.md").write_text('---\npaths:\n  - "**/*.sh"\n---\n# Shell\n\nChanged.\n')

    result = invoke(["verify"], repo)

    assert result.exit_code == 1
    assert "FAIL    agents/antigravity/rules/: ai-rules-shell.md: out of date" in result.output


def test_verify_fails_on_a_broken_skill(repo: Path) -> None:
    invoke(["generate"], repo)
    _with_skills_for_two_agents(repo)
    _broken_skill(repo)

    result = invoke(["verify", "antigravity"], repo)

    assert result.exit_code == 1
    assert "FAIL    skills/ai-rules-broken:" in result.output


def test_verify_reports_a_broken_skill_once_for_several_agents(repo: Path) -> None:
    invoke(["generate"], repo)
    _with_skills_for_two_agents(repo)
    _broken_skill(repo)

    result = invoke(["verify"], repo)

    assert result.exit_code == 1
    assert result.output.count("FAIL    skills/ai-rules-broken:") == 1


def test_verify_with_a_key_checks_only_that_agent(repo: Path) -> None:
    invoke(["generate"], repo)
    (repo / "rules" / "shell.md").write_text('---\npaths:\n  - "**/*.sh"\n---\n# Shell\n\nChanged.\n')
    _with_skills_for_two_agents(repo)
    _broken_skill(repo)

    result = invoke(["verify", "claude"], repo)

    assert result.exit_code == 0
    assert "agents/antigravity/rules/" not in result.output
    assert "skills/" not in result.output


def test_status_reports_an_undecodable_model_tiers_file_without_failing(
    repo: Path, xdg_config_home: Path
) -> None:
    tiers = xdg_config_home / "ai-rules" / "model-tiers.md"
    tiers.parent.mkdir(parents=True)
    tiers.write_bytes(b"checked: 2026-11-26\ncaf\xe9\n")

    result = invoke(["status", "claude"], repo)

    assert result.exit_code == 0
    assert "unreadable:" in result.output


def test_status_shows_the_scoped_rules_hook_of_antigravity(tmp_path: Path) -> None:
    repository = Path(__file__).resolve().parent.parent
    env = {"AI_RULES_HOME": str(repository), "HOME": str(tmp_path)}

    result = RUNNER.invoke(app, ["status", "antigravity"], env=env)

    assert "[hook] scoped-rules" in result.output
    assert "not registered in hooks.json" in result.output
