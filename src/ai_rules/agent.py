from __future__ import annotations

import tomllib
from dataclasses import dataclass, field
from pathlib import Path

ConfigValue = int | float | str | bool


@dataclass
class Link:
    source: str
    target: str


@dataclass
class ConfigPatch:
    file: str
    key: str
    value: ConfigValue


@dataclass
class SettingsMerge:
    """A JSON settings file merged key by key instead of linked.

    *source* is the fragment in the repository; *owned* lists the dotted key
    paths ai-rules is allowed to write (every other key belongs to the agent).
    *user_keys* are keys inside an owned object that stay the user's: ai-rules
    keeps them on update and they do not stop it from removing the object.
    """

    file: str
    source: str
    owned: list[str]
    user_keys: list[str] = field(default_factory=list)


@dataclass
class SkillDir:
    """A directory of skill folders, linked one symlink per skill.

    Each sub-folder of *source* that holds a ``SKILL.md`` is linked to
    ``<install_dir>/<target>/<folder name>``, so skills written by the user
    live next to the ai-rules ones in the same target directory.
    """

    source: str
    target: str


@dataclass
class RuleFiles:
    """Generated rule files, linked one symlink per file.

    *output* is the repository directory ``ai-rules generate`` writes them to;
    *target* the directory, relative to ``install_dir``, receiving the links.
    Where *triggers* is given, only the files with one of these frontmatter
    ``trigger`` values are linked.
    """

    output: str
    target: str
    triggers: list[str] = field(default_factory=list)


@dataclass
class Agent:
    key: str
    name: str
    entry_point: str | None
    install_dir: str
    supports_imports: bool
    condense_flat_file: bool
    links: list[Link]
    config_patches: list[ConfigPatch] = field(default_factory=list)
    settings_merges: list[SettingsMerge] = field(default_factory=list)
    skill_dirs: list[SkillDir] = field(default_factory=list)
    flat_source: str | None = None
    rule_files: RuleFiles | None = None
    former_keys: list[str] = field(default_factory=list)

    @property
    def install_path(self) -> Path:
        return Path(self.install_dir).expanduser()


def load_agents(config_path: Path) -> dict[str, Agent]:
    """Load and parse agents.toml, returning a dict keyed by agent identifier."""
    with open(config_path, "rb") as f:
        data = tomllib.load(f)

    agents: dict[str, Agent] = {}
    for key, agent_data in data.get("agents", {}).items():
        links = [
            Link(source=lnk["source"], target=lnk["target"])
            for lnk in agent_data.get("links", [])
        ]
        config_patches = [
            ConfigPatch(file=p["file"], key=p["key"], value=p["value"])
            for p in agent_data.get("config_patches", [])
        ]
        settings_merges = [
            SettingsMerge(
                file=m["file"],
                source=m["source"],
                owned=list(m["owned"]),
                user_keys=list(m.get("user_keys", [])),
            )
            for m in agent_data.get("settings_merge", [])
        ]
        skill_dirs = [
            SkillDir(source=d["source"], target=d["target"])
            for d in agent_data.get("skill_dirs", [])
        ]
        rule_files_data = agent_data.get("rule_files")
        rule_files = (
            RuleFiles(
                output=rule_files_data["output"],
                target=rule_files_data["target"],
                triggers=list(rule_files_data.get("triggers", [])),
            )
            if rule_files_data
            else None
        )
        agents[key] = Agent(
            key=key,
            name=agent_data["name"],
            entry_point=agent_data.get("entry_point"),
            install_dir=agent_data["install_dir"],
            supports_imports=agent_data.get("supports_imports", False),
            condense_flat_file=agent_data.get("condense_flat_file", False),
            links=links,
            config_patches=config_patches,
            settings_merges=settings_merges,
            skill_dirs=skill_dirs,
            flat_source=agent_data.get("flat_source"),
            rule_files=rule_files,
            former_keys=list(agent_data.get("former_keys", [])),
        )

    return agents
