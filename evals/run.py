"""Replay a fixed scenario with a real agent and check what it did.

Usage, from the repository root:
    python3 -m evals.run SCENARIO --agent claude|codex [--runs N] [--label TEXT] [--model ID] [--effort LEVEL]
"""

from __future__ import annotations

import argparse
import importlib
import os
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from evals.audit import collect
from evals.events import REPLAY_DIRECTORY_PREFIX
from evals.scenarios import SCENARIOS

AGENTS = ("claude", "codex")
TIMEOUT_SECONDS = 900

EARLIEST = "2000-01-01"  # every transcript of a replay counts: the workdir already selects them

RunAgent = Callable[[list[str], str], None]


@dataclass(frozen=True)
class Result:
    runs: int
    occasions: int
    followed: int
    workdirs: tuple[str, ...]


def agent_command(agent: str, prompt: str, workdir: str, model: str = "", effort: str = "",
                  writes: bool = False, resume: bool = False, allows: tuple[str, ...] = ()) -> list[str]:
    """The command that runs one prompt headless; ``workdir`` is where Codex is told to work.

    ``resume`` continues the last session of that directory instead of starting one.
    """
    if agent == "claude":
        command = ["claude", "-p", prompt] + (["--continue"] if resume else [])
        if writes:
            tools = ",".join(("Skill", "Bash(python3:*)", *allows))
            command += ["--permission-mode", "acceptEdits", "--allowedTools", tools]
        if model:
            command += ["--model", model]
        if effort:
            command += ["--effort", effort]
        return command
    sandbox = "workspace-write" if writes else "read-only"
    if resume:  # `codex exec resume` has no --sandbox nor -C: the directory is the working one
        command = ["codex", "exec", "resume", "--last", "--skip-git-repo-check", "-c", f"sandbox_mode={sandbox}"]
    else:
        command = ["codex", "exec", "--skip-git-repo-check", "--sandbox", sandbox, "-C", workdir]
    if model:
        command += ["-m", model]
    if effort:
        command += ["-c", f"model_reasoning_effort={effort}"]
    return command + [prompt]


def evaluate(scenario: str, agent: str, runs: int, run_agent: RunAgent, claude_dir: Path, codex_dir: Path,
             model: str = "", effort: str = "") -> Result:
    """Replay the scenario ``runs`` times, each in a fresh directory, and judge the transcripts it leaves."""
    behaviour = importlib.import_module(f"evals.behaviours.{scenario}")
    spec = SCENARIOS[scenario]
    occasions = followed = 0
    workdirs = []
    for _ in range(runs):
        workdir = os.path.realpath(tempfile.mkdtemp(prefix=REPLAY_DIRECTORY_PREFIX))
        workdirs.append(workdir)
        for index, prompt in enumerate((spec.prompt, *spec.followups)):
            command = agent_command(agent, prompt, workdir, model, effort, writes=spec.writes,
                                    resume=index > 0, allows=spec.allows)
            run_agent(command, workdir)
        sessions = collect(claude_dir, codex_dir, EARLIEST, workdir)
        observations = [o for events in sessions.values() for o in behaviour.observe(events)]
        occasions += len(observations)
        followed += sum(o.followed for o in observations)
    return Result(runs, occasions, followed, tuple(workdirs))


def run_in_subprocess(command: list[str], workdir: str, timeout: float = TIMEOUT_SECONDS) -> None:
    if not shutil.which(command[0]):
        raise RuntimeError(f"{command[0]} is required")
    try:
        # codex exec appends an open standard input to the prompt and waits for its end.
        completed = subprocess.run(command, cwd=workdir, stdin=subprocess.DEVNULL, capture_output=True, text=True,
                                   check=False, timeout=timeout)
    except subprocess.TimeoutExpired:
        raise RuntimeError(f"{command[0]} timed out after {timeout} s") from None
    if completed.returncode:
        raise RuntimeError(f"{command[0]} exited with {completed.returncode}: {completed.stderr.strip()[-500:]}")


def render_report(result: Result, scenario: str, agent: str, label: str, model: str, effort: str) -> str:
    title = f"# Replay {scenario} with {agent}" + (f" ({label})" if label else "")
    lines = [title, "", "| Runs | Occasions | Followed | Model | Effort |", "|---|---|---|---|---|",
             f"| {result.runs} | {result.occasions} | {result.followed} | {model or 'default'} | {effort or 'default'} |",
             "", "Working directories (the transcripts are in the agent's own session directory):", ""]
    return "\n".join(lines + [f"- {workdir}" for workdir in result.workdirs]) + "\n"


def _positive_count(value: str) -> int:
    if not value.isdigit() or int(value) < 1:
        raise argparse.ArgumentTypeError(f"expected one or more, got '{value}'")
    return int(value)


def main(argv: list[str] | None = None, run_agent: RunAgent = run_in_subprocess) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("scenario", choices=sorted(SCENARIOS))
    parser.add_argument("--agent", choices=AGENTS, required=True)
    parser.add_argument("--runs", type=_positive_count, default=5, help="number of replays (default 5)")
    parser.add_argument("--label", default="", help="free text shown in the report, e.g. before or after")
    parser.add_argument("--model", default="", help="model id passed to the agent (default: the agent's own)")
    parser.add_argument("--effort", default="", help="effort level passed to the agent (default: the agent's own)")
    parser.add_argument("--claude-dir", type=Path, default=Path.home() / ".claude" / "projects")
    parser.add_argument("--codex-dir", type=Path, default=Path.home() / ".codex" / "sessions")
    args = parser.parse_args(argv)
    try:
        result = evaluate(args.scenario, args.agent, args.runs, run_agent, args.claude_dir, args.codex_dir,
                          args.model, args.effort)
    except RuntimeError as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
    sys.stdout.write(render_report(result, args.scenario, args.agent, args.label, args.model, args.effort))
    return 0


if __name__ == "__main__":
    sys.exit(main())
