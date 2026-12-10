"""Report whether agents follow some ai-rules instructions, from their session transcripts.

Reads Claude Code and Codex transcripts and prints a Markdown report. Detection is by
keywords: it measures what an agent did or said, not the quality of its work. Nothing
leaves the machine; the report quotes your prompts and paths, so keep it untracked.

Usage, from the repository root:
    python3 -m evals.audit [--since YYYY-MM-DD] [--project PATH] [--samples N]
"""

from __future__ import annotations

import argparse
import importlib
import pkgutil
import sys
from collections import Counter, defaultdict
from datetime import date, datetime, timezone
from pathlib import Path
from types import ModuleType
from typing import Iterator

import evals.behaviours
from evals.events import REPLAY_DIRECTORY_PREFIX, Event
from evals.transcripts import claude, codex

REPOSITORY = Path(__file__).resolve().parents[1]
DEFAULT_SINCE = "2026-11-26"  # release of ai-rules 0.9.0, the first with the process skills
AGENTS = (claude.SOURCE, codex.SOURCE)

Sessions = dict[tuple[str, str], list[Event]]


def collect(claude_dir: Path, codex_dir: Path, since: str, project: str = "") -> Sessions:
    sessions: Sessions = defaultdict(list)
    for reader, root in ((claude, claude_dir), (codex, codex_dir)):
        for path in _transcripts(root, since):
            for event in reader.read_events(path):
                if _is_wanted(event, since, project):
                    sessions[(event.source, event.session)].append(event)
    return dict(sessions)


def _is_wanted(event: Event, since: str, project: str) -> bool:
    """Replayed scenarios are no real sessions: only a ``project`` filter can select them."""
    if event.timestamp[:10] < since or not event.project.startswith(project):
        return False
    return bool(project) or REPLAY_DIRECTORY_PREFIX not in event.project


def _transcripts(root: Path, since: str) -> Iterator[Path]:
    floor = datetime.fromisoformat(since).replace(tzinfo=timezone.utc).timestamp()
    for path in sorted(root.rglob("*.jsonl")):
        if "subagents" not in path.parts and path.stat().st_mtime >= floor:
            yield path


def behaviours() -> list[ModuleType]:
    package = evals.behaviours
    return [importlib.import_module(f"{package.__name__}.{info.name}")
            for info in pkgutil.iter_modules(package.__path__)]


def render_report(sessions: Sessions, since: str, samples: int) -> str:
    lines = [f"# Agent behaviour audit since {since}", ""]
    lines += _activity(sessions)
    lines += _behaviour_sections(sessions, samples)
    lines += _loading(sessions)
    return "\n".join(lines) + "\n"


def _table(*header: str) -> list[str]:
    return ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]


def _row(*cells: object) -> str:
    return "| " + " | ".join(map(str, cells)) + " |"


def _activity(sessions: Sessions) -> list[str]:
    kinds = ("prompt", "edit", "commit_message")
    counts = Counter((event.source, event.project or "?", event.kind)
                     for events in sessions.values() for event in events if event.kind in kinds)
    lines = ["## Activity", "", *_table("Agent", "Project", "Prompts", "Edits", "Commit messages")]
    for source, project in sorted({(source, project) for source, project, _ in counts}):
        lines.append(_row(source, project, *(counts[(source, project, kind)] for kind in kinds)))
    return lines + [""]


def _behaviour_sections(sessions: Sessions, samples: int) -> list[str]:
    summary = ["## Behaviours", "", *_table("Behaviour", "Agent", "Occasions", "Followed", "Rate")]
    details: list[str] = []
    for behaviour in behaviours():
        observations = [observation for events in sessions.values() for observation in behaviour.observe(events)]
        for agent in AGENTS:
            of_agent = [o for o in observations if o.event.source == agent]
            if of_agent:
                kept = sum(o.followed for o in of_agent)
                rate = f"{round(100 * kept / len(of_agent))} %"
                summary.append(_row(behaviour.TITLE, agent, len(of_agent), kept, rate))
        if not observations:
            summary.append(_row(behaviour.TITLE, "-", 0, 0, "-"))
        details += ["", f"### {behaviour.TITLE}", "",
                    f"Occasion: {behaviour.OCCASION}. Followed: {behaviour.FOLLOWED}."]
        missed = sorted((o for o in observations if not o.followed),
                        key=lambda o: o.event.timestamp, reverse=True)[:samples]
        if missed:
            details += ["", "Latest misses:", ""]
        for observation in missed:
            event = observation.event
            prompt = " ".join(observation.prompt.split())[:100]
            details.append(f"- {event.timestamp[:16]} {event.source} {event.project} after: “{prompt}”")
    return summary + details + [""]


def _loading(sessions: Sessions) -> list[str]:
    events = [event for session_events in sessions.values() for event in session_events]
    skills = Counter((event.detail, event.source) for event in events if event.kind == "skill")
    rule_names = sorted(path.name for path in (REPOSITORY / "rules").glob("*.md"))
    loads = {(event.source, event.session, Path(event.detail).name) for event in events
             if event.kind == "rule_load" and _is_ai_rule(event.detail, rule_names)}
    rules = Counter(name for _, _, name in loads)
    lines = ["## Loading", "", *_table("Skill", *AGENTS)]
    for skill in sorted({skill for skill, _ in skills}):
        lines.append(_row(skill, *(skills[(skill, agent)] for agent in AGENTS)))
    known = sorted(path.parent.name for path in (REPOSITORY / "skills").glob("*/SKILL.md"))
    invoked = {skill for skill, _ in skills}
    lines += ["", "Skills never invoked: " + _listed(name for name in known if name not in invoked)]
    lines += ["", "Scoped rules loaded (Claude Code only: Codex always holds them all in AGENTS.md):", ""]
    lines += _table("Rule", "Sessions loading it")
    lines += [_row(name, count) for name, count in rules.most_common()]
    lines += ["", "Rules never loaded: " + _listed(name for name in rule_names if name not in rules)]
    return lines


def _is_ai_rule(path: str, rule_names: list[str]) -> bool:
    """Whether a loaded file is a rule of this repository, directly or through its deployed link."""
    file = Path(path)
    deployed = file.parent.name == "rules" and file.parent.parent.name == ".claude"
    return file.name in rule_names and (deployed or file.parent == REPOSITORY / "rules")


def _listed(names: Iterator[str]) -> str:
    return ", ".join(names) or "none"


def _iso_date(value: str) -> str:
    try:
        return date.fromisoformat(value).isoformat()
    except ValueError:
        raise argparse.ArgumentTypeError(f"expected YYYY-MM-DD, got '{value}'") from None


def _sample_count(value: str) -> int:
    if not value.isdigit():
        raise argparse.ArgumentTypeError(f"expected zero or more, got '{value}'")
    return int(value)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--since", type=_iso_date, default=DEFAULT_SINCE, help="first day to include (YYYY-MM-DD)")
    parser.add_argument("--project", default="", help="keep only sessions whose directory starts with this path")
    parser.add_argument("--samples", type=_sample_count, default=5, help="missed examples listed per behaviour")
    parser.add_argument("--claude-dir", type=Path, default=Path.home() / ".claude" / "projects")
    parser.add_argument("--codex-dir", type=Path, default=Path.home() / ".codex" / "sessions")
    args = parser.parse_args(argv)
    sessions = collect(args.claude_dir, args.codex_dir, args.since, args.project)
    sys.stdout.write(render_report(sessions, args.since, args.samples))
    return 0


if __name__ == "__main__":
    sys.exit(main())
