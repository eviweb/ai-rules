from __future__ import annotations

import os
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Annotated, Optional

import typer

from ai_rules import __version__
from ai_rules.agent import load_agents
from ai_rules.config import find_repo_root
from ai_rules.finish import (
    finish_preconditions,
    finish_report,
    finish_resume_command,
    finish_steps,
    finish_summary,
)
from ai_rules.forge import resolve_context
from ai_rules.generator import (
    check_rule_files,
    generate_flat_file,
    generate_rule_files,
    verify_flat_file,
)
from ai_rules.installer import (
    install_agent,
    migrate_agent_backups,
    remove_agent,
    status_agent,
    status_guard,
    status_scoped_rules_hook,
    status_skill_dirs,
)
from ai_rules.model_tiers import model_tiers_path, model_tiers_status
from ai_rules.release import (
    release_preconditions,
    release_report,
    release_resume_command,
    release_steps,
    release_summary,
)
from ai_rules.skills import describe_skill, discover_skills, verify_skills
from ai_rules.workflow import (
    CHECKS_POLL_INTERVAL,
    CHECKS_REGISTRATION_TIMEOUT,
    EXIT_CANCELLED,
    EXIT_INTERRUPTED,
    EXIT_PRECONDITION,
    EXIT_STEP_FAILED,
    Cancelled,
    PlainReporter,
    PreconditionFailed,
    Reporter,
    Step,
    StepFailed,
    TerminalReporter,
    confirm,
    run_steps,
)

app = typer.Typer(
    name="ai-rules",
    help="Manage shared rules and configuration for AI coding assistants.",
    no_args_is_help=True,
)


class _State:
    verbose: bool = False
    quiet: bool = False
    debug: bool = False
    no_color: bool = False
    no_log: bool = False
    log_file: Path | None = None


_state = _State()


def _setup_file_logging(log_dir_override: Path | None) -> None:
    if _state.no_log:
        _state.log_file = None
        return
    xdg_state = Path(os.environ.get("XDG_STATE_HOME", Path.home() / ".local" / "state"))
    log_dir = log_dir_override or xdg_state / "ai-rules" / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    today = datetime.now().strftime("%Y-%m-%d")
    _state.log_file = log_dir / f"ai-rules-{today}.log"


def _echo(msg: str = "", *, err: bool = False) -> None:
    """Print respecting --quiet; append to log file when enabled."""
    if not _state.quiet or err:
        typer.echo(msg, err=err)
    if _state.log_file is not None:
        with _state.log_file.open("a") as f:
            f.write(msg + "\n")


def _version_callback(value: bool) -> None:
    if value:
        typer.echo(f"ai-rules {__version__}")
        raise typer.Exit()


@app.callback()
def main(
    version: Annotated[
        Optional[bool],
        typer.Option(
            "--version",
            "-V",
            callback=_version_callback,
            is_eager=True,
            help="Show version and exit.",
        ),
    ] = None,
    verbose: Annotated[
        bool,
        typer.Option("--verbose", "-v", help="Enable verbose output."),
    ] = False,
    quiet: Annotated[
        bool,
        typer.Option("--quiet", "-q", help="Suppress non-error output."),
    ] = False,
    debug: Annotated[
        bool,
        typer.Option("--debug", help="Enable debug mode."),
    ] = False,
    no_color: Annotated[
        bool,
        typer.Option("--no-color", help="Disable colored output."),
    ] = False,
    no_log: Annotated[
        bool,
        typer.Option("--no-log", help="Disable file logging."),
    ] = False,
    log_dir: Annotated[
        Optional[Path],
        typer.Option("--log-dir", help="Override the default log directory."),
    ] = None,
) -> None:
    _state.verbose = verbose
    _state.quiet = quiet
    _state.debug = debug
    _state.no_color = no_color or bool(os.environ.get("NO_COLOR"))
    _state.no_log = no_log
    _setup_file_logging(log_dir)


def _complete_agent_keys(incomplete: str) -> list[tuple[str, str]]:
    """Shell completion of the agent argument: keys of agents.toml, with the display name as help.

    Completion runs inside the user's shell, so it must never print an error:
    when the register cannot be found or read, there is simply nothing to propose.
    """
    try:
        agents = load_agents(find_repo_root() / "agents.toml")
    except (OSError, ValueError, KeyError):
        return []
    return [(key, agent.name) for key, agent in agents.items() if key.startswith(incomplete)]


def _repo_root() -> Path:
    try:
        return find_repo_root()
    except FileNotFoundError as exc:
        _echo(f"Error: {exc}", err=True)
        raise typer.Exit(1)


def _default_flat_source(repo_root: Path, agents: dict, targets: dict) -> Path | None:
    """Entry point of the first agent with native imports, used when a target has no ``flat_source``."""
    if all(t.flat_source for t in targets.values()):
        return None
    source_agent = next((a for a in agents.values() if a.supports_imports), None)
    if source_agent is None:
        _echo("Error: no agent with supports_imports=True found to use as source.", err=True)
        raise typer.Exit(1)
    return repo_root / source_agent.entry_point


def _flat_source(repo_root: Path, agent, default_source: Path | None) -> Path:
    """Template a flat file is generated from: the agent's own, else the default."""
    if agent.flat_source:
        return repo_root / agent.flat_source
    assert default_source is not None
    return default_source


def _has_flat_file(agent) -> bool:
    """True for an agent whose entry point is a flat file generated from templates."""
    return not agent.supports_imports and agent.entry_point is not None


def _mode_label(agent) -> str:
    if agent.supports_imports:
        return "native imports"
    if agent.rule_files is not None:
        return "generated rule files"
    return "generated flat file"


def _rule_files_dir(agent) -> str:
    """Repository directory of an agent's generated rule files, with a trailing slash."""
    return agent.rule_files.output.rstrip("/") + "/"


def _generate_rule_files(repo_root: Path, agent, *, dry_run: bool, verb: str) -> None:
    """Write an agent's rule files (``verb`` is ``generate`` or ``regenerate``)."""
    label = _rule_files_dir(agent)
    if dry_run:
        _echo(f"  [dry-run] would {verb} {label}")
        return
    changes = generate_rule_files(repo_root, repo_root / agent.rule_files.output)
    for change in changes:
        if change.startswith("deleted "):
            _echo(f"  {change}")
    written = sum(change.startswith("wrote ") for change in changes)
    _echo(f"  {verb}d {label} ({written} files)")


def _select_agents(repo_root: Path, agent_key: Optional[str]) -> dict:
    agents = load_agents(repo_root / "agents.toml")
    if not agents:
        _echo("No agents configured in agents.toml.")
        raise typer.Exit()
    if agent_key:
        if agent_key not in agents:
            available = ", ".join(agents.keys())
            _echo(
                f"Error: unknown agent '{agent_key}'. Available: {available}",
                err=True,
            )
            raise typer.Exit(2)
        return {agent_key: agents[agent_key]}
    return agents


@app.command(name="list")
def list_agents() -> None:
    """List available agents."""
    repo_root = _repo_root()
    agents = load_agents(repo_root / "agents.toml")

    if not agents:
        _echo("No agents configured.")
        return

    for key, agent in agents.items():
        _echo(f"  {key:<14} {agent.name} ({_mode_label(agent)})")


@app.command()
def status(
    agent: Annotated[
        Optional[str],
        typer.Argument(help="Agent key (e.g. claude). Defaults to all agents.", autocompletion=_complete_agent_keys),
    ] = None,
) -> None:
    """Show installation status for one or all agents."""
    repo_root = _repo_root()
    agents = _select_agents(repo_root, agent)

    for key, ag in agents.items():
        _echo(f"\n[{key}] {ag.name}")
        for name, state in status_agent(repo_root, ag):
            icon = "✓" if state == "ok" else "✗"
            _echo(f"  {icon}  {name:<32} {state}")
        for title, rows in (
            ("[guard] pre-tool-guard", status_guard(repo_root, ag)),
            ("[hook] scoped-rules", status_scoped_rules_hook(repo_root, ag)),
        ):
            if rows:
                _echo(f"\n{title}")
                for name, state in rows:
                    icon = "✓" if state.startswith("ok") else "✗"
                    _echo(f"  {icon}  {name:<32} {state}")

    tiers_path = model_tiers_path()
    tiers_ok, tiers_message = model_tiers_status(tiers_path, date.today())
    _echo(f"\n[model tiers] {tiers_path}")
    _echo(f"  {'✓' if tiers_ok else '✗'}  {tiers_message}")
    _echo()


@app.command()
def install(
    agent: Annotated[
        Optional[str],
        typer.Argument(help="Agent key (e.g. claude). Defaults to all agents.", autocompletion=_complete_agent_keys),
    ] = None,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", "-n", help="Simulate without making any changes."),
    ] = False,
) -> None:
    """Install rules for one or all agents."""
    repo_root = _repo_root()
    agents = _select_agents(repo_root, agent)

    if dry_run:
        _echo("Dry run — no changes will be made.\n")

    for key, ag in agents.items():
        _echo(f"[{key}] {ag.name}")
        for action in install_agent(repo_root, ag, dry_run=dry_run):
            _echo(f"  {action}")

    _echo("\nDone.")


@app.command()
def generate(
    agent: Annotated[
        Optional[str],
        typer.Argument(help="Agent key to generate flat file for. Defaults to all agents without native import support.", autocompletion=_complete_agent_keys),
    ] = None,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", "-n", help="Simulate without writing any files."),
    ] = False,
) -> None:
    """Generate flat rule files for agents that do not support native imports."""
    repo_root = _repo_root()
    agents = load_agents(repo_root / "agents.toml")

    selected = _select_agents(repo_root, agent)
    targets = {k: v for k, v in selected.items() if _has_flat_file(v)}
    rule_targets = {k: v for k, v in selected.items() if v.rule_files is not None}
    default_source = _default_flat_source(repo_root, agents, targets)

    if not targets and not rule_targets:
        _echo("No agents requiring flat file generation.")
        return

    for ag in rule_targets.values():
        _generate_rule_files(repo_root, ag, dry_run=dry_run, verb="generate")

    for key, ag in targets.items():
        output = repo_root / ag.entry_point
        if dry_run:
            _echo(f"  [dry-run] would generate {output.relative_to(repo_root)}")
        else:
            generate_flat_file(
                repo_root, _flat_source(repo_root, ag, default_source), output,
                condense=ag.condense_flat_file,
            )
            _echo(f"  generated {output.relative_to(repo_root)}")

    if not dry_run:
        _echo("\nDone.")


@app.command()
def verify(
    agent: Annotated[
        Optional[str],
        typer.Argument(help="Agent key to verify. Defaults to all agents.", autocompletion=_complete_agent_keys),
    ] = None,
) -> None:
    """Verify generated files and skills.

    Checks, for each selected agent, that its flat file and its rule files are
    in sync with the sources and within the agent's limits, then checks the
    skills the selected agents deploy. Exits 1 on any problem. Use this in CI to
    ensure 'ai-rules generate' was run after modifying rules.
    """
    repo_root = _repo_root()
    agents = load_agents(repo_root / "agents.toml")

    selected = _select_agents(repo_root, agent)
    targets = {k: v for k, v in selected.items() if _has_flat_file(v)}
    rule_targets = {k: v for k, v in selected.items() if v.rule_files is not None}
    skill_sources = sorted({d.source for ag in selected.values() for d in ag.skill_dirs})
    default_source = _default_flat_source(repo_root, agents, targets)

    if not targets and not rule_targets and not skill_sources:
        _echo("No agents requiring flat file verification.")
        return

    all_ok = True
    for key, ag in targets.items():
        output = repo_root / ag.entry_point
        if verify_flat_file(
            repo_root, _flat_source(repo_root, ag, default_source), output,
            condense=ag.condense_flat_file,
        ):
            _echo(f"  OK      {output.relative_to(repo_root)}")
        else:
            _echo(f"  STALE   {output.relative_to(repo_root)}: run 'ai-rules generate'")
            all_ok = False

    for ag in rule_targets.values():
        label = _rule_files_dir(ag)
        problems = check_rule_files(repo_root, repo_root / ag.rule_files.output)
        if problems:
            all_ok = False
            for problem in problems:
                _echo(f"  FAIL    {label}: {problem}")
        else:
            _echo(f"  OK      {label}")

    for source in skill_sources:
        skills_dir = repo_root / source
        problems_by_skill = verify_skills(skills_dir, repo_root)
        if problems_by_skill:
            all_ok = False
            for name, messages in problems_by_skill.items():
                for message in messages:
                    _echo(f"  FAIL    {source}/{name}: {message}")
        else:
            _echo(f"  OK      {source}/ ({len(discover_skills(skills_dir))} skills)")

    if not all_ok:
        raise typer.Exit(1)


@app.command()
def remove(
    agent: Annotated[
        Optional[str],
        typer.Argument(help="Agent key (e.g. claude). Defaults to all agents.", autocompletion=_complete_agent_keys),
    ] = None,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", "-n", help="Simulate without making any changes."),
    ] = False,
) -> None:
    """Remove rules for one or all agents, restoring original configuration."""
    repo_root = _repo_root()
    agents = _select_agents(repo_root, agent)

    if dry_run:
        _echo("Dry run — no changes will be made.\n")

    for key, ag in agents.items():
        _echo(f"[{key}] {ag.name}")
        for action in remove_agent(repo_root, ag, dry_run=dry_run):
            _echo(f"  {action}")

    _echo("\nDone.")


@app.command()
def update(
    agent: Annotated[
        Optional[str],
        typer.Argument(help="Agent key (e.g. claude). Defaults to all agents.", autocompletion=_complete_agent_keys),
    ] = None,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", "-n", help="Simulate without making any changes."),
    ] = False,
) -> None:
    """Update installation and regenerate flat files for one or all agents.

    Combines install and generate: use this after pulling new rules to apply
    all changes in one step. Also migrates legacy backups to the XDG state dir.
    """
    repo_root = _repo_root()
    all_agents = load_agents(repo_root / "agents.toml")
    selected = _select_agents(repo_root, agent)

    flat_targets = {k: v for k, v in selected.items() if _has_flat_file(v)}
    default_source = _default_flat_source(repo_root, all_agents, flat_targets)

    if dry_run:
        _echo("Dry run — no changes will be made.\n")

    for key, ag in selected.items():
        _echo(f"[{key}] {ag.name}")
        for action in migrate_agent_backups(ag, dry_run=dry_run):
            _echo(f"  {action}")
        if ag.rule_files is not None:
            _generate_rule_files(repo_root, ag, dry_run=dry_run, verb="regenerate")
        for action in install_agent(repo_root, ag, dry_run=dry_run):
            _echo(f"  {action}")
        if _has_flat_file(ag):
            source = _flat_source(repo_root, ag, default_source)
            output = repo_root / ag.entry_point
            if dry_run:
                _echo(f"  [dry-run] would regenerate {output.relative_to(repo_root)}")
            else:
                generate_flat_file(repo_root, source, output, condense=ag.condense_flat_file)
                _echo(f"  regenerated {output.relative_to(repo_root)}")

    _echo("\nDone.")


@dataclass(frozen=True)
class _Workflow:
    """What finish and release hand to the shared runner, once their preconditions passed."""

    summary: list[str]
    build_steps: Callable[[Reporter], list[Step]]
    report: Callable[[], list[str]]
    resume: Callable[[], str]


def _run_workflow(prepare: Callable[[], _Workflow], *, yes: bool, dry_run: bool) -> None:
    """Preconditions, summary, one confirmation, the steps, the report; exit codes of spec 0002."""
    workflow: _Workflow | None = None

    def resume_hint() -> None:
        if workflow is not None:
            _echo(f"To resume: {workflow.resume()}", err=True)

    try:
        workflow = prepare()
        for line in workflow.summary:
            _echo(line)
        if not dry_run:
            confirm(assume_yes=yes, stdin_is_tty=_stdin_is_tty(), read=input)
        reporter = _step_reporter()
        run_steps(workflow.build_steps(reporter), dry_run=dry_run, reporter=reporter)
        if not dry_run:
            for line in workflow.report():
                _echo(line)
    except PreconditionFailed as error:
        _echo(f"Error: {error}", err=True)
        raise typer.Exit(EXIT_PRECONDITION) from None
    except Cancelled as error:
        _echo(str(error), err=True)
        raise typer.Exit(EXIT_CANCELLED) from None
    except StepFailed as error:
        _echo(f"Error: {error}", err=True)
        _echo("Fix the cause, then run the same command again to resume.", err=True)
        resume_hint()
        raise typer.Exit(EXIT_STEP_FAILED) from None
    except KeyboardInterrupt:
        _echo("\ninterrupted: run the same command again to resume", err=True)
        resume_hint()
        raise typer.Exit(EXIT_INTERRUPTED) from None


def _stdin_is_tty() -> bool:
    return sys.stdin.isatty()


def _stdout_is_tty() -> bool:
    return sys.stdout.isatty()


def _log_only(msg: str) -> None:
    if _state.log_file is not None:
        with _state.log_file.open("a") as f:
            f.write(msg + "\n")


def _step_reporter() -> Reporter:
    """Spinner and colours in a terminal (not with --quiet); plain lines otherwise."""
    if _stdout_is_tty() and not _state.quiet:
        return TerminalReporter(sys.stdout, color=not _state.no_color, animate=True, log=_log_only)
    return PlainReporter(_echo)


def _relative_to_top(top: Path, cwd: Path, name: str) -> str:
    """Path of *name* (given from *cwd*) relative to the repository *top*."""
    resolved = Path(os.path.realpath(cwd / name))
    try:
        return resolved.relative_to(top.resolve()).as_posix()
    except ValueError:
        raise PreconditionFailed(f"{name} is outside the repository {top}") from None


@app.command()
def finish(
    paths: Annotated[
        Optional[list[str]],
        typer.Argument(help="Files or directories to commit (. for all changes), relative to the current directory."),
    ] = None,
    branch: Annotated[
        Optional[str],
        typer.Option("--branch", help="Branch to finish. Defaults to the current branch."),
    ] = None,
    base: Annotated[
        Optional[str],
        typer.Option("--base", help="Branch to merge into. Defaults to the GitHub default branch."),
    ] = None,
    remote: Annotated[
        Optional[str],
        typer.Option("--remote", help="Remote to push to. Defaults to the upstream, or the only remote."),
    ] = None,
    modified_only: Annotated[
        bool,
        typer.Option("--modified-only", help="Select only files git already tracks (no new file)."),
    ] = False,
    except_paths: Annotated[
        Optional[list[str]],
        typer.Option("--except", help="File or directory to leave out (repeatable)."),
    ] = None,
    yes: Annotated[
        bool,
        typer.Option("--yes", "-y", help="Do not ask for confirmation."),
    ] = False,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", "-n", help="Check, show the steps and their commands, change nothing."),
    ] = False,
) -> None:
    """Commit, push, open the pull request, wait for checks, merge, update the base and delete the branch.

    Reads .private/COMMIT_MESSAGE (its first line is the pull request title) and
    .private/PR_BODY.md. Each step checks its result; run the same command again
    to resume after a failure. Exit codes: 0 done, 1 step failed, 2 usage or
    precondition error, 3 cancelled.
    """
    cwd = Path.cwd()

    def prepare() -> _Workflow:
        ctx = resolve_context(cwd, remote=remote, base=base, branch=branch)
        relative = [_relative_to_top(ctx.top, cwd, name) for name in paths or []]
        excluded = tuple(_relative_to_top(ctx.top, cwd, name) for name in except_paths or [])
        plan = finish_preconditions(ctx, branch, relative, modified_only=modified_only, excluded=excluded)
        return _Workflow(
            summary=finish_summary(ctx, plan),
            build_steps=lambda reporter: finish_steps(
                ctx, plan, poll_interval=CHECKS_POLL_INTERVAL, registration_timeout=CHECKS_REGISTRATION_TIMEOUT,
                sleep=time.sleep, clock=time.monotonic, on_progress=reporter.update),
            report=lambda: finish_report(ctx, plan),
            resume=lambda: finish_resume_command(ctx, plan, paths=paths or [], modified_only=modified_only,
                                                 excluded=except_paths or [], base=base, remote=remote),
        )

    _run_workflow(prepare, yes=yes, dry_run=dry_run)


@app.command()
def release(
    version: Annotated[str, typer.Argument(help="Version to release, X.Y.Z (no v prefix).")],
    commit: Annotated[
        Optional[str],
        typer.Option("--commit", help="Commit to tag. Defaults to the head of the remote base."),
    ] = None,
    base: Annotated[
        Optional[str],
        typer.Option("--base", help="Release branch. Defaults to the GitHub default branch."),
    ] = None,
    remote: Annotated[
        Optional[str],
        typer.Option("--remote", help="Remote to push the tag to. Defaults to the upstream, or the only remote."),
    ] = None,
    yes: Annotated[
        bool,
        typer.Option("--yes", "-y", help="Do not ask for confirmation."),
    ] = False,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", "-n", help="Check, show the steps and their commands, change nothing."),
    ] = False,
) -> None:
    """Wait for CI on the release commit, tag that exact commit, push the tag and publish the GitHub release.

    Run it after the release pull request is merged. Reads .private/TAGGING_MESSAGE
    and .private/RELEASE_MESSAGE. Local HEAD, local base and remote base must be
    the commit to tag, and VERSION there must hold the version. Exit codes: 0 done,
    1 step failed, 2 usage or precondition error, 3 cancelled, 130 interrupted.
    """
    cwd = Path.cwd()

    def prepare() -> _Workflow:
        ctx = resolve_context(cwd, remote=remote, base=base, branch=None)
        plan = release_preconditions(ctx, version, commit)
        return _Workflow(
            summary=release_summary(ctx, plan),
            build_steps=lambda reporter: release_steps(
                ctx, plan, poll_interval=CHECKS_POLL_INTERVAL, registration_timeout=CHECKS_REGISTRATION_TIMEOUT,
                sleep=time.sleep, clock=time.monotonic, on_progress=reporter.update),
            report=lambda: release_report(ctx, plan),
            resume=lambda: release_resume_command(plan, base=base, remote=remote),
        )

    _run_workflow(prepare, yes=yes, dry_run=dry_run)

skills_app = typer.Typer(
    name="skills",
    help="Inspect and verify the skills shipped by this repository.",
    no_args_is_help=True,
)
app.add_typer(skills_app, name="skills")

SKILLS_DIR = "skills"


@skills_app.command(name="list")
def skills_list() -> None:
    """List the skills of the repository with their size and description."""
    repo_root = _repo_root()
    folders = discover_skills(repo_root / SKILLS_DIR)
    if not folders:
        _echo("No skills found.")
        return
    for folder in folders:
        info = describe_skill(folder, repo_root)
        description = info.description
        if len(description) > 70:
            description = description[:69] + "…"
        marker = "" if info.valid else "  (invalid)"
        _echo(f"  {info.name:<36} {info.size:>6} B  {description}{marker}")


@skills_app.command(name="verify")
def skills_verify() -> None:
    """Check every skill against the format rules; exit 1 on any problem."""
    repo_root = _repo_root()
    skills_dir = repo_root / SKILLS_DIR
    count = len(discover_skills(skills_dir))
    problems = verify_skills(skills_dir, repo_root)
    if not problems:
        _echo(f"{count} {'skill' if count == 1 else 'skills'} verified.")
        return
    for name, messages in problems.items():
        _echo(f"{name}:", err=True)
        for message in messages:
            _echo(f"  - {message}", err=True)
    raise typer.Exit(1)


@skills_app.command(name="status")
def skills_status(
    agent: Annotated[
        Optional[str],
        typer.Argument(help="Agent key (e.g. claude). Defaults to all agents.", autocompletion=_complete_agent_keys),
    ] = None,
) -> None:
    """Show how the skills are deployed for each agent that declares a skill directory."""
    repo_root = _repo_root()
    agents = {
        key: ag for key, ag in _select_agents(repo_root, agent).items() if ag.skill_dirs
    }
    if not agents:
        _echo("No agent deploys skills.")
        return
    for key, ag in agents.items():
        _echo(f"\n[{key}] {ag.name}")
        results = status_skill_dirs(repo_root, ag)
        if not results:
            _echo("  (no skill in the repository)")
        for name, state in results:
            icon = "✓" if state == "ok" else "✗"
            _echo(f"  {icon}  {name:<40} {state}")
    _echo()


if __name__ == "__main__":
    # Run as `python -m ai_rules.cli` (what bin/ai-rules-wrapper does), Click would name
    # the program "python -m ai_rules.cli" and install a completion script for that name.
    app(prog_name="ai-rules")
