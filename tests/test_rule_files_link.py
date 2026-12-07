"""Generated rule files linked one by one, and the Gemini migration (spec 0003, A6, A7, M2, M3)."""

from __future__ import annotations

from pathlib import Path

import pytest

from ai_rules.agent import Agent, RuleFiles, SkillDir
from ai_rules.installer import install_agent, remove_agent, status_agent

OUTPUT = "agents/antigravity/rules"


@pytest.fixture()
def repo_root(tmp_path: Path) -> Path:
    root = tmp_path / "repo"
    output = root / OUTPUT
    output.mkdir(parents=True)
    (output / "ai-rules-language.md").write_text("language\n")
    (output / "ai-rules-shell.md").write_text("shell\n")
    return root


@pytest.fixture()
def install_dir(tmp_path: Path) -> Path:
    target = tmp_path / "gemini-home"
    target.mkdir()
    return target


@pytest.fixture()
def rules_dir(install_dir: Path) -> Path:
    return install_dir / "config" / "rules"


def make_antigravity(install_dir: Path, target: str = "config/rules") -> Agent:
    return Agent(
        key="antigravity",
        name="Antigravity",
        entry_point=None,
        install_dir=str(install_dir),
        supports_imports=False,
        condense_flat_file=False,
        links=[],
        rule_files=RuleFiles(output=OUTPUT, target=target),
        former_keys=["gemini"],
    )


def _backup(xdg_state_home: Path, key: str, stamp: str, name: str, content: str) -> Path:
    path = xdg_state_home / "ai-rules" / "backups" / key / f"backup-{stamp}" / name
    path.parent.mkdir(parents=True)
    path.write_text(content)
    return path


def _repository_links(root: Path, repo_root: Path) -> list[Path]:
    repo = repo_root.resolve()
    return [p for p in root.rglob("*") if p.is_symlink() and p.resolve().is_relative_to(repo)]


# --- install ---


def test_install_links_each_rule_file(repo_root: Path, install_dir: Path, rules_dir: Path) -> None:
    actions = install_agent(repo_root, make_antigravity(install_dir))

    for name in ("ai-rules-language.md", "ai-rules-shell.md"):
        assert (rules_dir / name).is_symlink()
        assert (rules_dir / name).resolve() == (repo_root / OUTPUT / name).resolve()
    assert any(a.startswith("LINK    config/rules/ai-rules-shell.md") for a in actions)


def test_install_is_idempotent_for_rule_files(repo_root: Path, install_dir: Path) -> None:
    agent = make_antigravity(install_dir)
    install_agent(repo_root, agent)

    actions = install_agent(repo_root, agent)

    assert "OK      config/rules/ai-rules-shell.md: already linked" in actions


def test_install_keeps_a_user_rule_in_the_rules_dir(
    repo_root: Path, install_dir: Path, rules_dir: Path, tmp_path: Path
) -> None:
    rules_dir.mkdir(parents=True)
    (rules_dir / "my-rule.md").write_text("mine\n")
    (tmp_path / "elsewhere.md").write_text("linked by the user\n")
    (rules_dir / "my-link.md").symlink_to(tmp_path / "elsewhere.md")

    install_agent(repo_root, make_antigravity(install_dir))

    assert (rules_dir / "my-rule.md").read_text() == "mine\n"
    assert (rules_dir / "my-link.md").resolve() == (tmp_path / "elsewhere.md").resolve()


def test_install_backs_up_a_user_file_with_an_ai_rules_name(
    repo_root: Path, install_dir: Path, rules_dir: Path
) -> None:
    rules_dir.mkdir(parents=True)
    (rules_dir / "ai-rules-shell.md").write_text("mine\n")
    agent = make_antigravity(install_dir)

    install_agent(repo_root, agent)
    assert (rules_dir / "ai-rules-shell.md").is_symlink()

    remove_agent(repo_root, agent)
    assert not (rules_dir / "ai-rules-shell.md").is_symlink()
    assert (rules_dir / "ai-rules-shell.md").read_text() == "mine\n"


def test_install_refuses_a_symlinked_rules_dir(
    repo_root: Path, install_dir: Path, tmp_path: Path
) -> None:
    dotfiles = tmp_path / "dotfiles-rules"
    dotfiles.mkdir()
    (install_dir / "config").mkdir()
    (install_dir / "config" / "rules").symlink_to(dotfiles)

    actions = install_agent(repo_root, make_antigravity(install_dir))

    assert "SKIP    config/rules: target is a symlink, refusing to write through it" in actions
    assert list(dotfiles.iterdir()) == []


def test_install_unlinks_a_rule_file_removed_from_the_repository(
    repo_root: Path, install_dir: Path, rules_dir: Path
) -> None:
    agent = make_antigravity(install_dir)
    install_agent(repo_root, agent)
    (repo_root / OUTPUT / "ai-rules-shell.md").unlink()

    actions = install_agent(repo_root, agent)

    assert "UNLINK  config/rules/ai-rules-shell.md: rule removed from repository" in actions
    assert not (rules_dir / "ai-rules-shell.md").is_symlink()
    assert (rules_dir / "ai-rules-language.md").is_symlink()


def test_install_dry_run_links_no_rule_file(repo_root: Path, install_dir: Path, rules_dir: Path) -> None:
    actions = install_agent(repo_root, make_antigravity(install_dir), dry_run=True)

    assert any(a.startswith("LINK    config/rules/ai-rules-shell.md") for a in actions)
    assert not rules_dir.exists()


def test_rule_links_in_a_first_level_target_are_not_stale(repo_root: Path, install_dir: Path) -> None:
    agent = make_antigravity(install_dir, target="rules")
    install_agent(repo_root, agent)

    actions = install_agent(repo_root, agent)

    assert (install_dir / "rules" / "ai-rules-shell.md").is_symlink()
    assert not any("no longer declared" in a for a in actions)
    assert not any("link no longer declared" in state for _, state in status_agent(repo_root, agent))


# --- remove ---


def test_remove_unlinks_every_rule_file_and_keeps_user_rules(
    repo_root: Path, install_dir: Path, rules_dir: Path
) -> None:
    agent = make_antigravity(install_dir)
    install_agent(repo_root, agent)
    (rules_dir / "my-rule.md").write_text("mine\n")

    actions = remove_agent(repo_root, agent)

    assert "UNLINK  config/rules/ai-rules-shell.md" in actions
    assert sorted(p.name for p in rules_dir.iterdir()) == ["my-rule.md"]


def test_remove_unlinks_a_dangling_rule_link(repo_root: Path, install_dir: Path, rules_dir: Path) -> None:
    agent = make_antigravity(install_dir)
    install_agent(repo_root, agent)
    (repo_root / OUTPUT / "ai-rules-shell.md").unlink()

    remove_agent(repo_root, agent)

    assert not (rules_dir / "ai-rules-shell.md").is_symlink()


def test_remove_leaves_no_repository_link_under_the_install_dir(
    repo_root: Path, install_dir: Path
) -> None:
    (repo_root / "skills" / "ai-rules-x").mkdir(parents=True)
    (repo_root / "skills" / "ai-rules-x" / "SKILL.md").write_text("x\n")
    (install_dir / "GEMINI.md").symlink_to(repo_root / "agents" / "gemini" / "GEMINI.md")
    agent = make_antigravity(install_dir)
    agent.skill_dirs = [SkillDir(source="skills", target="config/skills")]
    install_agent(repo_root, agent)
    (install_dir / "GEMINI.md").symlink_to(repo_root / "agents" / "gemini" / "GEMINI.md")

    remove_agent(repo_root, agent)

    assert _repository_links(install_dir, repo_root) == []


# --- status ---


def test_status_lists_one_line_per_rule_file(repo_root: Path, install_dir: Path, rules_dir: Path) -> None:
    agent = make_antigravity(install_dir)
    install_agent(repo_root, agent)
    (rules_dir / "ai-rules-language.md").unlink()
    (repo_root / OUTPUT / "ai-rules-old.md").write_text("old\n")
    install_agent(repo_root, agent)
    (rules_dir / "ai-rules-language.md").unlink()
    (repo_root / OUTPUT / "ai-rules-old.md").unlink()

    status = dict(status_agent(repo_root, agent))

    assert status["config/rules/ai-rules-shell.md"] == "ok"
    assert status["config/rules/ai-rules-language.md"] == "not installed"
    assert status["config/rules/ai-rules-old.md"] == "stale (rule removed from repository)"


# --- migration from the gemini agent ---


def _dangling_gemini_md(install_dir: Path, repo_root: Path) -> Path:
    link = install_dir / "GEMINI.md"
    link.symlink_to(repo_root / "agents" / "gemini" / "GEMINI.md")
    return link


def test_install_prunes_a_dangling_gemini_md_link(repo_root: Path, install_dir: Path) -> None:
    link = _dangling_gemini_md(install_dir, repo_root)

    actions = install_agent(repo_root, make_antigravity(install_dir))

    assert "UNLINK  GEMINI.md: link no longer declared" in actions
    assert not link.is_symlink()
    assert not link.exists()


def test_pruned_gemini_md_restores_the_former_gemini_backup(
    repo_root: Path, install_dir: Path, xdg_state_home: Path
) -> None:
    _dangling_gemini_md(install_dir, repo_root)
    _backup(xdg_state_home, "gemini", "20260420-100000", "GEMINI.md", "my global rules\n")

    actions = install_agent(repo_root, make_antigravity(install_dir))

    assert "RESTORE GEMINI.md: from backup-20260420-100000/" in actions
    assert not (install_dir / "GEMINI.md").is_symlink()
    assert (install_dir / "GEMINI.md").read_text() == "my global rules\n"


def test_own_backup_wins_over_the_former_key_backup(
    repo_root: Path, install_dir: Path, xdg_state_home: Path
) -> None:
    _dangling_gemini_md(install_dir, repo_root)
    _backup(xdg_state_home, "gemini", "20261130-100000", "GEMINI.md", "former\n")
    _backup(xdg_state_home, "antigravity", "20260101-100000", "GEMINI.md", "own\n")

    install_agent(repo_root, make_antigravity(install_dir))

    assert (install_dir / "GEMINI.md").read_text() == "own\n"


def test_former_key_backup_is_not_used_by_an_agent_without_former_keys(
    repo_root: Path, install_dir: Path, xdg_state_home: Path
) -> None:
    _dangling_gemini_md(install_dir, repo_root)
    _backup(xdg_state_home, "gemini", "20260420-100000", "GEMINI.md", "my global rules\n")
    agent = make_antigravity(install_dir)
    agent.former_keys = []

    install_agent(repo_root, agent)

    assert not (install_dir / "GEMINI.md").exists()


# --- only the rules of the declared triggers are linked (spec 0005, I3) ---


@pytest.fixture()
def triggered_repo(repo_root: Path) -> Path:
    """The rule files with their frontmatter: language always on, shell on its globs."""
    output = repo_root / OUTPUT
    (output / "ai-rules-language.md").write_text("---\ntrigger: always_on\n---\nlanguage\n")
    (output / "ai-rules-shell.md").write_text("---\ntrigger: glob\nglobs: **/*.sh\n---\nshell\n")
    return repo_root


def always_on_only(install_dir: Path) -> Agent:
    agent = make_antigravity(install_dir)
    agent.rule_files = RuleFiles(output=OUTPUT, target="config/rules", triggers=["always_on"])
    return agent


def test_install_unlinks_the_scoped_rules_of_an_earlier_install_and_keeps_user_rules(
    triggered_repo: Path, install_dir: Path, rules_dir: Path
) -> None:
    install_agent(triggered_repo, make_antigravity(install_dir))
    (rules_dir / "my-rule.md").write_text("mine\n")

    actions = install_agent(triggered_repo, always_on_only(install_dir))

    assert "UNLINK  config/rules/ai-rules-shell.md: rule no longer linked" in actions
    assert sorted(p.name for p in rules_dir.iterdir()) == ["ai-rules-language.md", "my-rule.md"]


def test_remove_unlinks_a_scoped_rule_left_by_an_earlier_install(
    triggered_repo: Path, install_dir: Path, rules_dir: Path
) -> None:
    install_agent(triggered_repo, make_antigravity(install_dir))

    remove_agent(triggered_repo, always_on_only(install_dir))

    assert _repository_links(install_dir, triggered_repo) == []


def test_status_lists_no_line_for_a_rule_that_is_not_linked(
    triggered_repo: Path, install_dir: Path
) -> None:
    agent = always_on_only(install_dir)
    install_agent(triggered_repo, agent)

    status = dict(status_agent(triggered_repo, agent))

    assert status == {"config/rules/ai-rules-language.md": "ok"}


def test_status_reports_a_scoped_link_of_an_earlier_install(
    triggered_repo: Path, install_dir: Path
) -> None:
    install_agent(triggered_repo, make_antigravity(install_dir))

    status = dict(status_agent(triggered_repo, always_on_only(install_dir)))

    assert status["config/rules/ai-rules-shell.md"] == "stale (rule no longer linked)"
