from __future__ import annotations

import json
import os
import re
import shutil
import tomllib
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from functools import partial
from datetime import datetime
from pathlib import Path

from ai_rules.agent import Agent, ConfigPatch, ConfigValue, Link, RuleFiles, SkillDir
from ai_rules.generator import RULE_FILE_PREFIX
from ai_rules.settings_merge import merge_settings, status_settings, unmerge_settings

_BOOL_TOML = {True: "true", False: "false"}


def _xdg_backup_dir(agent_key: str) -> Path:
    state_home = Path(os.environ.get("XDG_STATE_HOME", Path.home() / ".local" / "state"))
    return state_home / "ai-rules" / "backups" / agent_key


def _backup_dir(agent_key: str) -> Path:
    timestamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    return _xdg_backup_dir(agent_key) / f"backup-{timestamp}"


def _resolve_link(repo_root: Path, agent: Agent, link: Link) -> tuple[Path, Path]:
    source = (repo_root / link.source).resolve()
    target = agent.install_path / link.target
    return source, target


def _toml_format(value: ConfigValue) -> str:
    if isinstance(value, bool):
        return _BOOL_TOML[value]
    if isinstance(value, str):
        return f'"{value}"'
    return str(value)


def _find_link_backup(agent_key: str, name: str, former_keys: Sequence[str] = ()) -> Path | None:
    """Return the most recent backup of *name* from the XDG backup dir.

    The agent's own backups come first; then those kept under each former key
    of the agent (``gemini`` for Antigravity), in order.
    """
    for key in (agent_key, *former_keys):
        backup_root = _xdg_backup_dir(key)
        candidates = sorted(
            (d / name for d in backup_root.glob("backup-*") if (d / name).exists()),
            key=lambda p: p.parent.name,
            reverse=True,
        )
        if candidates:
            return candidates[0]
    return None


def _cleanup_backup_dir(backup_dir: Path) -> None:
    """Remove *backup_dir* if it is empty."""
    if backup_dir.is_dir() and not any(backup_dir.iterdir()):
        backup_dir.rmdir()


def _unlink_and_restore(
    link: Path, label: str, agent: Agent, dry_run: bool, reason: str | None = None
) -> list[str]:
    """Remove the ai-rules *link* and put back the latest backup of the same name."""
    actions = [f"UNLINK  {label}: {reason}" if reason else f"UNLINK  {label}"]
    if not dry_run:
        link.unlink()
    backup = _find_link_backup(agent.key, link.name, agent.former_keys)
    if backup:
        actions.append(f"RESTORE {label}: from {backup.parent.name}/")
        if not dry_run:
            shutil.move(str(backup), link)
            _cleanup_backup_dir(backup.parent)
    return actions


def _find_toml_backup(target_file: Path, agent_key: str) -> Path | None:
    """Return the most recent .bak file for *target_file* from the XDG backup dir."""
    backup_root = _xdg_backup_dir(agent_key)
    candidates = sorted(
        backup_root.glob(f"{target_file.name}.*.bak"),
        reverse=True,
    )
    return candidates[0] if candidates else None


def _patch_toml_file(
    target_file: Path, patch: ConfigPatch, agent_key: str, dry_run: bool = False
) -> list[str]:
    """Ensure *patch.key* is set to *patch.value* in *target_file*.

    Backs up the file to the XDG state dir before any modification.
    Creates the file if absent. Only the root-level section is touched.
    """
    formatted = _toml_format(patch.value)
    new_line = f"{patch.key} = {formatted}"
    actions: list[str] = []

    if target_file.exists():
        content = target_file.read_text()
        try:
            existing = tomllib.loads(content)
        except tomllib.TOMLDecodeError:
            existing = {}
        if existing.get(patch.key) == patch.value:
            actions.append(f"OK      {patch.file}: {patch.key} already set")
            return actions
        timestamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        backup_dir = _xdg_backup_dir(agent_key)
        backup = backup_dir / f"{target_file.name}.{timestamp}.bak"
        actions.append(f"BACKUP  {patch.file} -> {backup.name}")
        if not dry_run:
            backup_dir.mkdir(parents=True, exist_ok=True)
            shutil.copy2(target_file, backup)
    else:
        content = ""

    # Split root section from the rest (first bare [section] header)
    section_match = re.search(r"^\[", content, re.MULTILINE)
    root = content[: section_match.start()] if section_match else content
    rest = content[section_match.start() :] if section_match else ""

    key_pattern = re.compile(rf"^{re.escape(patch.key)}\s*=.*$", re.MULTILINE)
    if key_pattern.search(root):
        new_root = key_pattern.sub(new_line, root)
    else:
        separator = "\n" if root and not root.endswith("\n") else ""
        new_root = root + separator + new_line + "\n"

    patched = new_root + rest
    actions.append(f"PATCH   {patch.file}: {patch.key} = {formatted}")
    if not dry_run:
        target_file.parent.mkdir(parents=True, exist_ok=True)
        target_file.write_text(patched)

    return actions


def _unpatch_toml_file(
    target_file: Path, patch: ConfigPatch, dry_run: bool = False
) -> list[str]:
    """Remove *patch.key* from the root section of *target_file*.

    Used when no backup exists to restore from.
    """
    if not target_file.exists():
        return [f"SKIP    {patch.file}: not found"]
    content = target_file.read_text()
    try:
        existing = tomllib.loads(content)
    except tomllib.TOMLDecodeError:
        return [f"SKIP    {patch.file}: parse error"]
    if patch.key not in existing:
        return [f"OK      {patch.file}: {patch.key} not present"]

    key_pattern = re.compile(rf"^{re.escape(patch.key)}\s*=.*\n?", re.MULTILINE)
    new_content = key_pattern.sub("", content)
    if not dry_run:
        target_file.write_text(new_content)
    return [f"UNPATCH {patch.file}: removed {patch.key}"]


def _skill_target_root(agent: Agent, skill_dir: SkillDir) -> Path:
    """Directory receiving the skill links.

    Relative targets live under the agent's install_dir; ``~`` and absolute
    targets point elsewhere (Codex reads user skills from ``~/.agents/skills``).
    """
    return agent.install_path / Path(skill_dir.target).expanduser()


def _skill_names(source_dir: Path) -> list[str]:
    """Names of the skill folders in *source_dir* (those holding a SKILL.md)."""
    if not source_dir.is_dir():
        return []
    return sorted(
        d.name for d in source_dir.iterdir() if (d / "SKILL.md").is_file()
    )


def _rule_trigger(rule_file: Path) -> str:
    """The ``trigger`` of a generated rule file, or an empty string."""
    for line in rule_file.read_text().splitlines()[:3]:
        if line.startswith("trigger: "):
            return line.removeprefix("trigger: ")
    return ""


def _rule_file_names(source_dir: Path, triggers: list[str]) -> list[str]:
    """Names of the generated rule files in *source_dir* having one of *triggers* (all if none)."""
    if not source_dir.is_dir():
        return []
    return sorted(
        f.name
        for f in source_dir.glob(f"{RULE_FILE_PREFIX}*.md")
        if f.is_file() and (not triggers or _rule_trigger(f) in triggers)
    )


@dataclass(frozen=True)
class _LinkDir:
    """A repository directory whose entries are linked one by one into *target_root*.

    *kind* names an entry in messages (``skill``, ``rule``); *names* lists the
    entries of *source_dir* to link. Only symlinks pointing into *source_dir*
    belong to ai-rules: other entries of *target_root* are never touched.
    """

    source_dir: Path
    target_root: Path
    label: str
    kind: str
    names: Callable[[Path], list[str]]


def _skill_link_dir(repo_root: Path, agent: Agent, skill_dir: SkillDir) -> _LinkDir:
    return _LinkDir(
        source_dir=(repo_root / skill_dir.source).resolve(),
        target_root=_skill_target_root(agent, skill_dir),
        label=skill_dir.target,
        kind="skill",
        names=_skill_names,
    )


def _rule_link_dir(repo_root: Path, agent: Agent, rule_files: RuleFiles) -> _LinkDir:
    return _LinkDir(
        source_dir=(repo_root / rule_files.output).resolve(),
        target_root=agent.install_path / rule_files.target,
        label=rule_files.target,
        kind="rule",
        names=partial(_rule_file_names, triggers=rule_files.triggers),
    )


def _link_dirs(repo_root: Path, agent: Agent) -> list[_LinkDir]:
    """Every directory of the agent linked entry by entry: skills, then rule files."""
    dirs = [_skill_link_dir(repo_root, agent, skill_dir) for skill_dir in agent.skill_dirs]
    if agent.rule_files is not None:
        dirs.append(_rule_link_dir(repo_root, agent, agent.rule_files))
    return dirs


def _unlinked_reason(link_dir: _LinkDir, name: str) -> str:
    """Why the link *name* of *link_dir* is no longer wanted."""
    gone = not (link_dir.source_dir / name).exists()
    return f"{link_dir.kind} {'removed from repository' if gone else 'no longer linked'}"


def _owned_links(source_dir: Path, target_root: Path) -> list[Path]:
    """Symlinks in *target_root* that point into *source_dir* (live or dangling)."""
    if not target_root.is_dir() or target_root.is_symlink():
        return []
    source_dir = source_dir.resolve()
    return sorted(
        entry
        for entry in target_root.iterdir()
        if entry.is_symlink() and entry.resolve().parent == source_dir
    )


def _install_link_dir(agent: Agent, link_dir: _LinkDir, dry_run: bool) -> list[str]:
    source_dir, target_root, label = link_dir.source_dir, link_dir.target_root, link_dir.label

    if not source_dir.is_dir():
        return [f"SKIP    {label}: source not found ({source_dir})"]
    if target_root.is_symlink():
        return [f"SKIP    {label}: target is a symlink, refusing to write through it"]

    actions: list[str] = []
    backup_dir: Path | None = None
    names = link_dir.names(source_dir)

    for entry in _owned_links(source_dir, target_root):
        if entry.name in names:
            continue
        actions.append(f"UNLINK  {label}/{entry.name}: {_unlinked_reason(link_dir, entry.name)}")
        if not dry_run:
            entry.unlink()

    if names and not dry_run:
        target_root.mkdir(parents=True, exist_ok=True)

    for name in names:
        source = source_dir / name
        target = target_root / name
        item = f"{label}/{name}"

        if target.is_symlink():
            if target.resolve() == source:
                actions.append(f"OK      {item}: already linked")
            else:
                actions.append(f"UPDATE  {item}: re-linking to new source")
                if not dry_run:
                    target.unlink()
                    target.symlink_to(source)
            continue

        if target.exists():
            if backup_dir is None:
                backup_dir = _backup_dir(agent.key)
            actions.append(f"BACKUP  {item}: moving to {backup_dir.name}/")
            if not dry_run:
                backup_dir.mkdir(parents=True, exist_ok=True)
                shutil.move(str(target), backup_dir / target.name)

        actions.append(f"LINK    {item}: {target} -> {source}")
        if not dry_run:
            target.symlink_to(source)

    return actions


def _remove_link_dir(agent: Agent, link_dir: _LinkDir, dry_run: bool) -> list[str]:
    actions: list[str] = []
    for entry in _owned_links(link_dir.source_dir, link_dir.target_root):
        actions.extend(_unlink_and_restore(entry, f"{link_dir.label}/{entry.name}", agent, dry_run))

    if not actions:
        actions.append(f"SKIP    {link_dir.label}: no {link_dir.kind} managed by ai-rules")
    return actions


def _status_link_dir(link_dir: _LinkDir) -> list[tuple[str, str]]:
    source_dir, target_root, label = link_dir.source_dir, link_dir.target_root, link_dir.label
    results: list[tuple[str, str]] = []
    names = link_dir.names(source_dir)

    for name in names:
        source = source_dir / name
        target = target_root / name
        item = f"{label}/{name}"
        if not target.exists() and not target.is_symlink():
            results.append((item, "not installed"))
        elif target.is_symlink() and target.resolve() == source:
            results.append((item, "ok"))
        elif target.is_symlink():
            results.append((item, f"symlink mismatch -> {target.resolve()}"))
        else:
            results.append((item, "exists (not a symlink)"))

    for entry in _owned_links(source_dir, target_root):
        if entry.name not in names:
            results.append((f"{label}/{entry.name}", f"stale ({_unlinked_reason(link_dir, entry.name)})"))
    return results


STALE_LINK_REASON = "link no longer declared"


def _stale_links(repo_root: Path, agent: Agent) -> list[Path]:
    """Symlinks into *repo_root* that no ``[[links]]`` entry declares any more.

    Searched in the install dir and its direct sub-directories only (enough
    for ``hooks/``; deeper levels hold transcripts and caches). Linked
    directories are not entered; skill and rule-file directories are left to
    their own pruning, even when linked as a whole.
    """
    root = agent.install_path
    if not root.is_dir():
        return []
    repo = repo_root.resolve()
    declared = {root / link.target for link in agent.links}
    link_roots = {link_dir.target_root for link_dir in _link_dirs(repo_root, agent)}

    def stale_in(directory: Path) -> list[Path]:
        return [
            entry
            for entry in directory.iterdir()
            if entry.is_symlink()
            and entry not in declared
            and entry not in link_roots
            and entry.resolve().is_relative_to(repo)
        ]

    found = stale_in(root)
    for sub in root.iterdir():
        if sub.is_dir() and not sub.is_symlink() and sub not in link_roots:
            found.extend(stale_in(sub))
    return sorted(found)


def _prune_stale_links(repo_root: Path, agent: Agent, dry_run: bool) -> list[str]:
    actions: list[str] = []
    for entry in _stale_links(repo_root, agent):
        label = entry.relative_to(agent.install_path).as_posix()
        actions.extend(_unlink_and_restore(entry, label, agent, dry_run, STALE_LINK_REASON))
    return actions


def install_agent(
    repo_root: Path, agent: Agent, dry_run: bool = False
) -> list[str]:
    """Deploy symlinks and apply config patches for an agent.

    Returns a list of human-readable action lines.
    """
    actions: list[str] = []
    backup_dir: Path | None = None

    if not dry_run:
        agent.install_path.mkdir(parents=True, exist_ok=True)

    actions.extend(_prune_stale_links(repo_root, agent, dry_run))

    for link in agent.links:
        source, target = _resolve_link(repo_root, agent, link)

        if not source.exists():
            actions.append(f"SKIP    {link.target}: source not found ({source})")
            continue

        if target.is_symlink():
            if target.resolve() == source:
                actions.append(f"OK      {link.target}: already linked")
            else:
                actions.append(f"UPDATE  {link.target}: re-linking to new source")
                if not dry_run:
                    target.unlink()
                    target.symlink_to(source)
            continue

        if target.exists():
            if backup_dir is None:
                backup_dir = _backup_dir(agent.key)
            actions.append(f"BACKUP  {link.target}: moving to {backup_dir.name}/")
            if not dry_run:
                backup_dir.mkdir(parents=True, exist_ok=True)
                shutil.move(str(target), backup_dir / target.name)

        actions.append(f"LINK    {link.target}: {target} -> {source}")
        if not dry_run:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.symlink_to(source)

    for link_dir in _link_dirs(repo_root, agent):
        actions.extend(_install_link_dir(agent, link_dir, dry_run))

    for patch in agent.config_patches:
        target_file = agent.install_path / patch.file
        actions.extend(_patch_toml_file(target_file, patch, agent.key, dry_run=dry_run))

    for settings_merge in agent.settings_merges:
        actions.extend(merge_settings(repo_root, agent, settings_merge, dry_run=dry_run))

    return actions


def remove_agent(
    repo_root: Path, agent: Agent, dry_run: bool = False
) -> list[str]:
    """Remove symlinks and revert config patches for an agent.

    For each symlink owned by ai-rules: removes it and restores the most
    recent backup from the XDG state dir if one exists. For each config patch:
    restores the most recent .bak file, or removes the patched key if no
    backup is found.

    Returns a list of human-readable action lines.
    """
    actions: list[str] = []

    for link in agent.links:
        source, target = _resolve_link(repo_root, agent, link)

        if not target.is_symlink() or target.resolve() != source:
            actions.append(f"SKIP    {link.target}: not managed by ai-rules")
            continue

        actions.extend(_unlink_and_restore(target, link.target, agent, dry_run))

    actions.extend(_prune_stale_links(repo_root, agent, dry_run))

    for link_dir in _link_dirs(repo_root, agent):
        actions.extend(_remove_link_dir(agent, link_dir, dry_run))

    for patch in agent.config_patches:
        target_file = agent.install_path / patch.file
        bak = _find_toml_backup(target_file, agent.key)
        if bak:
            actions.append(f"RESTORE {patch.file}: from {bak.name}")
            if not dry_run:
                shutil.copy2(bak, target_file)
                bak.unlink()
        else:
            actions.extend(_unpatch_toml_file(target_file, patch, dry_run=dry_run))

    for settings_merge in agent.settings_merges:
        actions.extend(unmerge_settings(repo_root, agent, settings_merge, dry_run=dry_run))

    return actions


def migrate_agent_backups(agent: Agent, dry_run: bool = False) -> list[str]:
    """Move legacy backups from agent install dir to XDG state dir.

    Handles backup-<ts>/ directories (link backups) and *.bak files
    (TOML patch backups) left in the agent install dir by older versions.
    """
    actions: list[str] = []
    xdg_dir = _xdg_backup_dir(agent.key)

    for legacy_dir in sorted(agent.install_path.glob("backup-*")):
        if not legacy_dir.is_dir():
            continue
        dest = xdg_dir / legacy_dir.name
        actions.append(f"MIGRATE {legacy_dir.name} -> {dest}")
        if not dry_run:
            xdg_dir.mkdir(parents=True, exist_ok=True)
            shutil.move(str(legacy_dir), dest)

    for patch in agent.config_patches:
        target_file = agent.install_path / patch.file
        for bak in sorted(target_file.parent.glob(f"{target_file.name}.*.bak")):
            dest = xdg_dir / bak.name
            actions.append(f"MIGRATE {bak.name} -> {dest}")
            if not dry_run:
                xdg_dir.mkdir(parents=True, exist_ok=True)
                shutil.move(str(bak), dest)

    return actions


GUARD_SOURCE = "hooks/pre-tool-guard.py"
SCOPED_RULES_HOOK_SOURCE = "hooks/antigravity-scoped-rules.py"
SCOPED_RULES_HOOK_NAME = "ai-rules-scoped-rules"


def _declared_link(agent: Agent, source: str) -> Link | None:
    return next((entry for entry in agent.links if entry.source == source), None)


def _hook_link_row(repo_root: Path, agent: Agent, link: Link) -> tuple[str, str]:
    source, target = _resolve_link(repo_root, agent, link)
    linked = target.is_symlink() and target.resolve() == source
    return ("link", "ok" if linked else "not linked (run ai-rules install)")


def _python_row(consequence: str) -> tuple[str, str]:
    python = shutil.which("python3")
    return ("python3", f"ok ({python})" if python else f"not found: the hook cannot run, {consequence}")


def status_guard(repo_root: Path, agent: Agent) -> list[tuple[str, str]]:
    """Return the pre-tool guard state (link, registration, python3), or [] if the agent has none."""
    link = _declared_link(agent, GUARD_SOURCE)
    if link is None:
        return []

    try:
        settings = json.loads((agent.install_path / "settings.json").read_text())
        entries = settings.get("hooks", {}).get("PreToolUse", [])
    except (OSError, ValueError, AttributeError):
        entries = []
    target_name = Path(link.target).name
    registered = any(
        target_name in hook.get("command", "")
        for entry in entries if isinstance(entry, dict)
        for hook in entry.get("hooks", []) if isinstance(hook, dict)
    )

    return [
        _hook_link_row(repo_root, agent, link),
        ("registration", "ok" if registered else "not registered in settings.json (run ai-rules update)"),
        _python_row("the permission rules still apply"),
    ]


def _scoped_rules_registration(agent: Agent) -> str:
    try:
        hooks = json.loads((agent.install_path / "config" / "hooks.json").read_text())
    except FileNotFoundError:
        hooks = {}
    except (OSError, ValueError):
        return "parse error"
    if not isinstance(hooks, dict) or SCOPED_RULES_HOOK_NAME not in hooks:
        return "not registered in hooks.json (run ai-rules update)"
    entry = hooks[SCOPED_RULES_HOOK_NAME]
    if isinstance(entry, dict) and entry.get("enabled") is False:
        return 'disabled ("enabled": false in hooks.json)'
    return "ok"


def status_scoped_rules_hook(repo_root: Path, agent: Agent) -> list[tuple[str, str]]:
    """Return the scoped-rules hook state (link, registration, python3), or [] if the agent has none."""
    link = _declared_link(agent, SCOPED_RULES_HOOK_SOURCE)
    if link is None:
        return []
    return [
        _hook_link_row(repo_root, agent, link),
        ("registration", _scoped_rules_registration(agent)),
        _python_row("the scoped rules are not loaded"),
    ]


def status_skill_dirs(repo_root: Path, agent: Agent) -> list[tuple[str, str]]:
    """Return the deployment status of every skill declared for an agent."""
    results: list[tuple[str, str]] = []
    for skill_dir in agent.skill_dirs:
        results.extend(_status_link_dir(_skill_link_dir(repo_root, agent, skill_dir)))
    return results


def status_agent(repo_root: Path, agent: Agent) -> list[tuple[str, str]]:
    """Return the installation status of each declared link and config patch."""
    results: list[tuple[str, str]] = []

    for link in agent.links:
        source, target = _resolve_link(repo_root, agent, link)

        if not target.exists() and not target.is_symlink():
            results.append((link.target, "not installed"))
        elif target.is_symlink() and target.resolve() == source:
            results.append((link.target, "ok"))
        elif target.is_symlink():
            results.append((link.target, f"symlink mismatch -> {target.resolve()}"))
        else:
            results.append((link.target, "exists (not a symlink)"))

    results.extend(
        (entry.relative_to(agent.install_path).as_posix(), f"stale ({STALE_LINK_REASON})")
        for entry in _stale_links(repo_root, agent)
    )
    results.extend(status_skill_dirs(repo_root, agent))
    if agent.rule_files is not None:
        results.extend(_status_link_dir(_rule_link_dir(repo_root, agent, agent.rule_files)))

    for patch in agent.config_patches:
        target_file = agent.install_path / patch.file
        if not target_file.exists():
            results.append((patch.file, "not installed"))
            continue
        try:
            existing = tomllib.loads(target_file.read_text())
        except tomllib.TOMLDecodeError:
            results.append((patch.file, "parse error"))
            continue
        if existing.get(patch.key) == patch.value:
            results.append((patch.file, "ok"))
        else:
            current = existing.get(patch.key, "<missing>")
            results.append((patch.file, f"patch needed ({patch.key}={current})"))

    for settings_merge in agent.settings_merges:
        results.append(
            (settings_merge.file, status_settings(repo_root, agent, settings_merge))
        )

    return results
