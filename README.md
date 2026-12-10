# ai-rules

[![CI](https://github.com/eviweb/ai-rules/actions/workflows/ci.yml/badge.svg)](https://github.com/eviweb/ai-rules/actions/workflows/ci.yml)

Shared rules and conventions for AI coding assistants.

Provides a structured set of rules covering language, naming, git workflow,
security, testing, documentation, and more — applied consistently across all
supported AI assistants.

## Supported assistants

| Key           | Assistant    | Config files                  | Rules delivered as          |
|---------------|--------------|-------------------------------|-----------------------------|
| `claude`      | Claude Code  | `agents/claude/CLAUDE.md`     | native imports              |
| `codex`       | Codex        | `agents/codex/AGENTS.md`      | generated flat file         |
| `antigravity` | Antigravity  | `agents/antigravity/rules/`   | generated rule files, hook  |

What each assistant reads and enforces, with sources: `docs/agents-capabilities.md`.

## Structure

```
ai-rules/
├── agents/
│   ├── claude/
│   │   └── CLAUDE.md       # Claude Code entry point (imports the core only)
│   ├── codex/
│   │   ├── AGENTS.md       # Codex entry point (flat file, generated via `ai-rules generate`)
│   │   └── AGENTS.src.md   # Template of the Codex flat file (core and scoped rules)
│   └── antigravity/
│       ├── rules/          # One Antigravity rule per core/ and rules/ file (generated)
│       └── hooks.json      # Entry of the scoped-rules hook, merged into ~/.gemini/config/hooks.json
├── core/                   # Always-loaded core rules (5 files, ≤ 200 lines / 10 KiB)
├── rules/                  # Scoped rules (`paths:` frontmatter, loaded when a matching file is touched); naming, error-handling, testing and logging are a common file plus one file per language (`naming-python.md`, `testing-go.md`, …) for shell, Python, JavaScript/TypeScript, Go, PHP and Rust
│   ├── naming.md
│   ├── tdd.md
│   ├── testing.md
│   ├── dependencies.md
│   ├── compatibility.md
│   ├── docs.md
│   ├── changelog.md
│   ├── versioning.md
│   ├── shell.md
│   ├── cli.md
│   ├── logging.md
│   ├── error-handling.md
│   ├── api.md
│   └── ci.md
├── skills/                 # Skills (ai-rules-<topic>/SKILL.md), loaded on demand; see docs/skills.md
│                           # (scripts such as releasing/scripts/extract-changelog.sh ship with their skill)
├── templates/              # On-demand references, not auto-loaded
│   └── ci-triggers.md      # experimental CI triggers pattern
├── hooks/
│   ├── pre-tool-guard.py   # Claude Code PreToolUse hook on Bash (logic in src/ai_rules/guard.py)
│   └── antigravity-scoped-rules.py  # Antigravity hook injecting the scoped rules
├── docs/
│   ├── metrics/            # Context-cost measurements per version (baseline-0.6.1.md, then 0.7.0.md to 0.13.0.md)
│   ├── specs/              # Specifications (0001 pre-tool guard, 0002 finish and release, 0003 Antigravity, 0004 language split, 0005 Antigravity scoped-rules hook)
│   ├── skills.md           # How to write a skill (format, description style, derived skills)
│   └── sources.md          # Register of the standards and upstream projects relied on, with review dates
├── scripts/
│   ├── measure-context.sh    # Size of each rule-loading layer (bytes, lines, ~tokens)
│   └── check-sources-age.sh  # Lists the sources of docs/sources.md that are due for a review
├── bin/
│   └── ai-rules              # Development entry point
├── src/ai_rules/             # Python CLI package
├── evals/                    # Audit of agent behaviour from session transcripts, and replayed scenarios (see Development)
├── tests/                    # Test suite (pytest, 477 tests)
├── .github/workflows/
│   ├── ci.yml                # CI pipeline (lint + test + coverage)
│   └── sources-review.yml    # Monthly check of docs/sources.md; opens an issue when sources are due
├── agents.toml               # Agent registry and link declarations
├── THIRD_PARTY.md            # Notices for the upstream projects some skills are derived from
└── pyproject.toml            # Python package definition
```

## Requirements

- Python 3.11+
- [pipx](https://pipx.pypa.io) (recommended) or [uv](https://github.com/astral-sh/uv)

## Installation

```bash
git clone git@github.com:eviweb/ai-rules.git

# Install with pipx (isolated, globally available)
pipx install ./ai-rules

# Or with uv (for development)
cd ai-rules
uv sync
```

### Shell wrapper (symlink-friendly)

`bin/ai-rules-wrapper` is a bash entry point that works from any directory,
including when installed via symlink. It resolves the repository root
automatically (no `AI_RULES_HOME` required):

```bash
ln -s /path/to/ai-rules/bin/ai-rules-wrapper ~/.local/bin/ai-rules
```

If you prefer to set `AI_RULES_HOME` explicitly (e.g. in your shell profile),
the wrapper will use it instead of auto-detection:

```bash
export AI_RULES_HOME=~/path/to/ai-rules
```

## Usage

```
ai-rules [OPTIONS] COMMAND [ARGS]

Options:
  -V, --version            Show version and exit.
  -v, --verbose            Enable verbose output.
  -q, --quiet              Suppress non-error output.
  --debug                  Enable debug mode.
  --no-color               Disable colored output.
  --no-log                 Disable file logging.
  --log-dir PATH           Override the default log directory.
  --help                   Show this message and exit.

Commands:
  list      List available agents.
  status    Show installation status for one or all agents.
  install   Install rules for one or all agents.
  update    Update installation and regenerate flat files for one or all agents.
  remove    Remove rules for one or all agents, restoring original configuration.
  generate  Generate flat rule files for agents without native import support.
  verify    Verify flat rule files are in sync with current rules.
  skills    Inspect and verify the skills shipped by this repository.
  finish    Commit, push, open the pull request, wait for checks, merge,
            update the base and delete the branch.
  release   Wait for CI on the release commit, tag that exact commit, push
            the tag and publish the GitHub release.
```

### Examples

```bash
# List configured agents
ai-rules list

# Check installation status (also reports whether the personal model tier
# mapping ~/.config/ai-rules/model-tiers.md exists and was checked within
# 90 days; a warning only, never a failure)
ai-rules status
ai-rules status claude

# Skills: list, check the format rules (exit 1 on any problem), deployment state
ai-rules skills list
ai-rules skills verify
ai-rules skills status

# Install all agents
ai-rules install

# Install a specific agent
ai-rules install claude

# Dry run
ai-rules install --dry-run

# Update after pulling new rules (redeploys symlinks + regenerates flat files)
ai-rules update

# Remove all agents, restoring original configuration
ai-rules remove
ai-rules remove codex

# Regenerate flat files for agents without native import support
ai-rules generate
ai-rules generate codex

# Verify generated files and skills: in sync, within each agent's limits (useful in CI)
ai-rules verify

# Shell completion (bash/zsh/fish)
ai-rules --install-completion

# Finish a branch (in any GitHub project, run by you, never by the agent)
ai-rules finish src/app.py tests/test_app.py
ai-rules finish .                                  # every change under the current directory
ai-rules finish . --except docs/draft.md --except scratch/
ai-rules finish src --modified-only                # tracked files only, no new file
ai-rules finish --dry-run .

# Publish a release once the release pull request is merged (run by you)
ai-rules release 1.4.0
ai-rules release 1.4.0 --dry-run
```

Completion covers commands and options, and the `agent` argument of `install`, `remove`, `update`, `status`, `generate`, `verify` and `skills status` (keys read from `agents.toml`, with the agent's display name as help in zsh and fish). Paths such as `--log-dir` are completed by the shell. Completion stays silent when `agents.toml` cannot be found. `--install-completion` also edits your shell startup file (with a dotfiles-managed `.bashrc` that means an uncommitted change in your dotfiles); to avoid that, write the script yourself, for bash `ai-rules --show-completion bash > ~/.local/share/bash-completion/completions/ai-rules` (loaded on demand by the `bash-completion` package).

### What install does

For each declared link in `agents.toml`, `ai-rules install`:

1. Creates a symlink in the agent's `install_dir`
2. Backs up any existing non-symlink file before replacing it
3. Applies config patches (updates specific keys in existing config files)
4. Merges settings files key by key (see below)
5. Skips links that are already correctly in place
6. Links skill folders one by one (see below)

| Symlink                    | Source                            |
|----------------------------|-----------------------------------|
| `~/.claude/CLAUDE.md`      | `agents/claude/CLAUDE.md`         |
| `~/.claude/rules`          | `rules/`                          |
| `~/.codex/AGENTS.md`       | `agents/codex/AGENTS.md`          |
| `~/.gemini/config/rules/ai-rules-<name>.md` | `agents/antigravity/rules/ai-rules-<name>.md` (one per core rule) |
| `~/.gemini/config/hooks/ai-rules-scoped-rules.py` | `hooks/antigravity-scoped-rules.py` |

Config patches applied:

| File                       | Key                    | Value    |
|----------------------------|------------------------|----------|
| `~/.codex/config.toml`     | `project_doc_max_bytes`| `131072` |

Settings merge (`[[agents.*.settings_merge]]` in `agents.toml`):

| File                       | Fragment        | Keys owned by ai-rules                                      |
|----------------------------|-----------------|-------------------------------------------------------------|
| `~/.claude/settings.json`  | `settings.json` | `permissions.allow`, `permissions.ask`, `permissions.deny`, `hooks` |
| `~/.gemini/config/hooks.json` | `agents/antigravity/hooks.json` | `ai-rules-scoped-rules` |

`~/.claude/settings.json` is a regular file, not a symlink: Claude Code writes its own keys into it (plugins, `/permissions`, theme), which would otherwise land in this repository. ai-rules adds its list entries and scalars (`allow`, `ask` and `deny` rules; `git commit`, `git push`, `rm`, `npx` and `chmod` ask first, destructive variants such as `rm -r`, `git push --force`, `git reset --hard` and `git clean` are denied, `--force-with-lease` still asks), never touches other keys, and records what it added in `$XDG_STATE_HOME/ai-rules/state/claude-settings.json`. `ai-rules update` retires entries that left the fragment. A legacy symlinked install is migrated automatically: the content is backed up to `$XDG_STATE_HOME/ai-rules/backups/claude/` and replaced by a regular file with the same content.

Skill directories (`[[agents.*.skill_dirs]]` in `agents.toml`): each sub-folder of `source` that holds a `SKILL.md` is linked to `<install_dir>/<target>/<folder name>`, one symlink per skill, so skills you write yourself live in the same directory and are never touched. `ai-rules update` unlinks the skills that were deleted from the repository (only symlinks pointing into the source directory are considered ai-rules', never other entries); a real folder with the same name is backed up first. `status` lists one line per skill (`ok`, `not installed`, `symlink mismatch`, `exists (not a symlink)`, `stale`). Claude Code links them under `~/.claude/skills/`, Codex under `~/.agents/skills/` (the user skills directory Codex scans) and Antigravity under `~/.gemini/config/skills/`; a target starting with `~` or an absolute path is not relative to `install_dir`.

Rule files (`rule_files` in `agents.toml`): the files `ai-rules generate` writes for Antigravity are linked the same way, one symlink per file, into `~/.gemini/config/rules/` (only the `always_on` ones, `triggers` in `agents.toml`: the hook below loads the others); rules you write yourself in that directory are never touched, a real file with an `ai-rules-` name is backed up first, and `status` lists one line per rule file.

Stale links: a symlink in the agent's install directory, or in one of its direct sub-directories such as `hooks/`, that points into this repository but is no longer declared in `[[agents.*.links]]` (a link renamed or removed in a later version). `status` reports it as `stale (link no longer declared)`; `install`, `update` and `remove` unlink it and restore a backed-up file of the same name. Links pointing elsewhere, linked directories, skill and rule-file directories are left alone. When a link is unlinked, a backup kept under a former key of the agent (`former_keys` in `agents.toml`) is restored if the agent has none of its own: Antigravity restores a `GEMINI.md` backed up by the former `gemini` agent.

#### Pre-tool guard (Claude Code)

The permission rules above match every subcommand of a compound command, but not the same program invoked in another form. `ai-rules install` also links `hooks/pre-tool-guard.py` to `~/.claude/hooks/ai-rules-pre-tool-guard.py` and registers it as a `PreToolUse` hook on `Bash` (only the `hooks.PreToolUse` list is merged; your own hooks are left alone). Before each shell command of the agent it:

- denies a recursive `rm` hidden in `bash -c`, `sh -c`, `eval` or a path such as `/bin/rm`; `sudo` and `doas` at any level (the `sudo` rule does not see inside `bash -c`); force-push behind global options (`git -C x push --force`) or as a `+refspec`; `git reset --hard`, `git clean`, `git checkout --` and forced branch deletion in the same forms;
- asks for `find -delete`, `find -exec rm`, `shred`, `git push --force-with-lease`, and inline Python, Perl, Ruby or Node code that uses a deletion or process primitive (`rmtree`, `unlink`, `remove`, `rmdir`, `os.system`, `subprocess`, `rm -`);
- lets the agent run `git commit` only as `git commit -s -F .private/COMMIT_MESSAGE` with a non-empty reviewed message and no `git -c` setting that would skip your commit hooks, signature or identity (`core.hooksPath`, `commit.gpgSign`, `user.*`); you still confirm it.

It never allows anything, so it can only make the rules stricter. It needs `python3` (standard library only, about 30 ms of CPU per command, Python startup included); if `python3` is missing or the hook fails, Claude Code shows a hook error and the permission rules still apply. `ai-rules status claude` shows its link, registration and `python3`. To turn it off, remove its entry from `hooks.PreToolUse` in `~/.claude/settings.json` (an `ai-rules update` adds it back). Specification: `docs/specs/0001-pre-tool-guard.md`.

### Finishing a branch

`ai-rules finish [PATHS]...` replaces the command block that `ai-rules-finishing-a-branch` used to give: it runs in the project you are in (any GitHub repository), not in this one. The agent writes `.private/COMMIT_MESSAGE` and `.private/PR_BODY.md`; you run the command.

1. Selects the files: a path given as a file stands for itself, a directory (`.` included) for every modified, new, deleted or untracked file under it, never an ignored one (so never `.private/`); `--modified-only` keeps only the files git already tracks, `--except <path>` (repeatable, file or directory) leaves files out. Paths are relative to the current directory; no path at all is an error, so nothing is committed without being named.
2. Checks before changing anything: `gh` installed and authenticated, the branch is not the base, both message files are not empty, no staged file outside the selection, each given path holds a change, the selection is not empty.
3. Prints a summary (repository, branch and base, head commit, the selected files one per line, title: the first line of the commit message) and asks `Continue? [y/N]` once; `--yes` skips the question, and without a terminal the command stops unless `--yes` is given.
4. Runs seven steps, each checked against git or GitHub afterwards: `git add -- <selected files>` and `git commit -s -F .private/COMMIT_MESSAGE`; `git push -u`; `gh pr create`, or `gh pr edit` when the pull request is already open with another title or body (the files `.private/COMMIT_MESSAGE` and `.private/PR_BODY.md` win, and the summary tells you); wait for the checks (up to 60 seconds for them to appear, then until they finish); `gh pr merge --merge` with the subject `Merge pull request from <owner>/<branch>`; `git checkout` and `git pull --ff-only` of the base, which must then equal the remote base and contain the merge commit; `git branch -d` and `git push --delete` of the branch.
5. A step whose result is already there reports `done`, so after a failure (push refused, red check, network) or Ctrl-C you fix the cause and run the command printed after `To resume:`: it keeps the paths and selection options only while the commit is not made yet, and always names the branch with `--branch`, since the run may stop after switching to the base.

In a terminal each step shows a spinner while it runs, then its status in colour (`✓ ok`, `· done`, `✗ failed`); the checks step shows how many checks are pending, passed and failed, and the time spent. `--no-color` or `NO_COLOR` removes the colours; without a terminal (a pipe, a log) the output is one plain line per step.

It never forces anything (no `--force`, no `branch -D`). Options: `--branch` (default: the current branch, needed to resume from the base), `--base` (default: the GitHub default branch), `--remote` (default: the upstream, or the only remote), `--dry-run` (checks, then lists the steps and their commands). Exit codes: 0 done, 1 a step failed (rerun to resume), 2 usage or precondition error, 3 cancelled, 130 interrupted with Ctrl-C (rerun to resume). The pre-tool guard denies `ai-rules finish` and `ai-rules release` to the agent, except with `--help` or `--dry-run`. Specification: `docs/specs/0002-finish-and-release-commands.md`.

### Publishing a release

`ai-rules release X.Y.Z` replaces the tag and release commands of `ai-rules-releasing`, after the release pull request is merged. The agent writes `.private/TAGGING_MESSAGE` and `.private/RELEASE_MESSAGE` (the notes, usually the changelog section); you run the command.

1. Checks before changing anything: the version is `X.Y.Z` (no `v`, no suffix), both message files are not empty, `HEAD`, the local base and the remote base are the same commit (the commit to tag), `VERSION` at that commit holds the version, `CHANGELOG.md` there has a `## [X.Y.Z]` section, and no tag of that name exists on another commit, locally or on GitHub (such a tag is left untouched).
2. Prints a summary (repository, version, commit and subject, signed or annotated tag, first line of the tag message and of the notes, so a message left from another release shows) and asks once, as `finish` does.
3. Runs four steps, each checked afterwards: wait for the workflow runs of the commit (60 seconds to appear, then until they finish; all must pass); `git tag -s` (`-a` without a signing key) `X.Y.Z -F .private/TAGGING_MESSAGE <sha>` on that exact commit, signature verified; `git push <remote> refs/tags/X.Y.Z`, the remote tag checked through the GitHub API; `gh release create X.Y.Z --notes-file .private/RELEASE_MESSAGE --verify-tag --latest`.
4. Prints the release URL, the tag and the commit. After a failure, `To resume:` gives the command pinned to the commit with `--commit <sha>`.

Options: `--commit` (tag another commit than the head of the remote base), `--base`, `--remote`, `--yes`, `--dry-run`. Exit codes as for `finish`.

### What remove does

`ai-rules remove` is the inverse of `install`:

1. Removes symlinks owned by ai-rules, stale ones included (links into the repository no longer declared)
2. Restores the most recent backup if one exists
3. Reverts config patches (restores `.bak` backup, or removes the patched key)
4. Reverts settings merges: removes only the entries ai-rules added and restores the scalars it replaced (the file is deleted if it ends up empty)
5. Unlinks the skills deployed by ai-rules and restores a backed-up folder of the same name; other skills are left alone

### How rules are loaded (Claude Code)

- `~/.claude/CLAUDE.md` imports only the core (`@../../core/<name>.md`): five files, always in context. Claude Code resolves a relative import against the **real path** of the file that holds it, and `~/.claude/CLAUDE.md` is a symlink into this repository, so the paths are written relative to `agents/claude/` (checked by a test). `@core/…` would look for `agents/claude/core/` and silently load nothing.
- `~/.claude/rules/` holds the topic rules. Each has a `paths:` frontmatter, so Claude Code loads it only when it reads or writes a matching file (patterns are relative to the session's working directory). A rule is never imported: an `@import` always loads its file. The tests enforce both.
- Task-type material (project start, quality dimensions, review, pull requests and issues) lives in skills, loaded on demand, for all three assistants.
- Always-on cost: `CLAUDE.md` and the core are about 12 KB (about 4.2k tokens, measured) plus the listing of the sixteen skills (about 1.5k, capped at 5 KiB by a test). Estimate it with `scripts/measure-context.sh` and confirm with `/context`.
- Migration from 0.9.x: run `ai-rules update` to link the pre-tool guard and register it in `~/.claude/settings.json`.
- Migration from 0.8.x: run `ai-rules update` to link the twelve new skills; `rules/release.md` disappears with the `rules/` link, and release notes are extracted with `skills/ai-rules-releasing/scripts/extract-changelog.sh` instead of `scripts/extract-changelog.sh`.
- Migration from 0.7.x: run `ai-rules update`. The `~/.claude/core` (0.8.0-dev builds only), `~/.gemini/core` and `~/.gemini/rules` links are not used; since 0.10.0, `ai-rules update` removes them as stale links.
- Migration from 0.12.x: run `ai-rules update antigravity`. It removes the scoped rule links from `~/.gemini/config/rules/`, links the scoped-rules hook and registers it in `~/.gemini/config/hooks.json`.
- Migration from 0.10.x (breaking): the `gemini` agent is replaced by `antigravity`. Run `ai-rules update`: it removes the `~/.gemini/GEMINI.md` link (restoring a backed-up `GEMINI.md` if there is one), links the rules into `~/.gemini/config/rules/` and the skills into `~/.gemini/config/skills/`. `ai-rules install gemini` now fails as an unknown agent, and an unknown agent key exits with code 2 instead of 1.

### Codex: a generated flat file

Codex loads a single flat file, generated from its template (`flat_source` in
`agents.toml`: `agents/codex/AGENTS.src.md`) with every `@core/` and `@rules/`
line resolved inline, frontmatter removed and each scoped rule introduced by a
one-line "Applies when working on" note. Its native skills carry the rest. The
file starts with a comment naming its template: edit the sources, never the
generated file.

### Antigravity: one generated rule per file

Antigravity reads its global rules from `~/.gemini/config/rules/`, one file per
rule, each with a `trigger` frontmatter. `ai-rules generate` writes
`agents/antigravity/rules/ai-rules-<name>.md` for every `core/` and `rules/`
file:

- a core file gets `trigger: always_on`: always in context;
- a scoped rule gets `trigger: glob`, its first heading as `description`, and
  its `paths:` as `globs`, one comma-separated string, braces expanded and each
  pattern anchored with `**/` (`bin/**` becomes `**/bin/**`), since Antigravity
  matches globs against absolute paths.

The Antigravity CLI (`agy` 1.5.22 to 1.5.25) does not apply `glob` rules, so
only the core rules are linked and a hook loads the scoped ones.

#### Scoped-rules hook (Antigravity)

`ai-rules install` links `hooks/antigravity-scoped-rules.py` into
`~/.gemini/config/hooks/` and registers it in `~/.gemini/config/hooks.json`
under the name `ai-rules-scoped-rules`; your other hooks are left alone. When
the agent reads, writes or edits a file, the hook notes its path; before the
next model call it injects the scoped rules whose globs match, each once per
conversation. Globs are matched against the path relative to the workspace.

- Files seen only through shell commands (`cat`, `sed`) load nothing.
- Whether a rule injected before a conversation compaction survives it is not
  known.
- The hook works in the CLI and the Antigravity app. It cannot work in Zed:
  Zed's Antigravity agent ignores the messages a hook injects and does not tell
  it which file was touched. Only the core rules apply there, and its log
  reports the hook as failed.
- It needs `python3` (standard library only). If it fails, Antigravity logs it
  (`~/.gemini/antigravity-cli/cli.log`) and goes on with the core rules.
- `ai-rules status antigravity` shows its link, registration and `python3`.
- Turn it off with `"enabled": false` in its entry of `hooks.json`. `update`
  keeps that key, `status` reports the hook as disabled and `remove` takes the
  whole entry out. The other keys of the entry are rewritten by `update`.
- Its per-conversation state is in `$XDG_STATE_HOME/ai-rules/antigravity/`,
  deleted after 30 days.

Specification: `docs/specs/0005-antigravity-scoped-rules-hook.md`.

Antigravity cuts a rule file beyond 24,000 bytes and demotes always-on rules
beyond 20,000 tokens to a file path: `ai-rules verify` fails before either
happens. `~/.gemini/GEMINI.md` is no longer managed by ai-rules: it is yours.

Regenerate after updating any rule or skill, then verify (e.g. in CI):

```bash
ai-rules generate          # Codex flat file and Antigravity rule files
ai-rules update            # or: regenerate and link in one step
ai-rules verify
```

## XDG Base Directory paths

ai-rules follows the [XDG Base Directory Specification](https://specifications.freedesktop.org/basedir-spec/latest/). All files it writes on the user's machine respect XDG defaults:

| Purpose | Path | Default |
|---------|------|---------|
| Backups (link files) | `$XDG_STATE_HOME/ai-rules/backups/<agent>/backup-<ts>/` | `~/.local/state/ai-rules/backups/<agent>/backup-<ts>/` |
| Backups (config patches) | `$XDG_STATE_HOME/ai-rules/backups/<agent>/` | `~/.local/state/ai-rules/backups/<agent>/` |
| Logs | `$XDG_STATE_HOME/ai-rules/logs/` | `~/.local/state/ai-rules/logs/` |

Log filename format: `ai-rules-YYYY-MM-DD.log`. File logging is enabled by default; disable with `--no-log` or override the directory with `--log-dir <path>`.

If upgrading from a version that stored backups in the agent install dirs (`~/.claude/backup-*/`, `~/.codex/*.bak`), run `ai-rules update` once to migrate them automatically.

## Project profile

`ai-rules` follows the **strict** profile defined in `core/git.md`: every change goes through a pull request, merged with a merge commit (`gh pr merge --merge`) so that commit signatures are preserved, with CI required on `main`. Releases are bumped only in the release commit (`VERSION` is the single source of the version).

## Development

```bash
# Install with dev dependencies
uv sync --extra dev

# After changing VERSION, refresh the installed metadata so `--version` matches
# (plain `uv sync` keeps the stale metadata of the editable install)
uv sync --extra dev --reinstall-package ai-rules

# Install git hooks (regenerates flat files automatically on commit)
ln -sf ../../scripts/pre-commit .git/hooks/pre-commit

# Run tests
tests/run-tests.sh
# or
uv run pytest -v
```

### Behaviour audit

```bash
python3 -m evals.audit > .private/behaviour-audit.md   # from the repository root
python3 -m evals.audit --since 2026-12-01 --project ~/path/to/project --samples 10
```

Reads the Claude Code (`~/.claude/projects`) and Codex (`~/.codex/sessions`) transcripts and reports, per behaviour and agent, the occasions where an instruction applied and how often it was followed, then the skills and scoped rules loaded. Nothing leaves the machine. The report quotes your prompts and paths: keep it untracked.

The Refactor step, the handoff and the model signal count only on a `Refactor:`, `Handoff:` or `Model:` line (or, for the handoff, on writing the note), so sessions older than these instructions show as missed. The topic change that also calls for a `Handoff:` line is not detected, and the `Model:` line is expected once per plan skill, not checked task by task. The other detections are by keywords or by the skills loaded, so read their rates as hints. Antigravity transcripts are not read yet.

To add a behaviour, add a module to `evals/behaviours/` (contract in its `__init__.py`) and its test; the report picks it up. The audit leaves out the sessions of replayed scenarios (below).

### Replayed scenarios

```bash
python3 -m evals.run address_form --agent claude --runs 5 --label after --model claude-sonnet-5-5 --effort medium
python3 -m evals.run address_form --agent codex --runs 5 --label after
```

Runs a fixed scenario (`evals/scenarios.py`, one per behaviour) with a real agent, headless (`claude -p`, `codex exec`), each run in a fresh `/tmp/ai-rules-eval-*` directory. It then judges the transcripts the run left with the same detection as the audit, and prints how many runs gave an occasion and how many followed the instruction. The agent really runs and spends from your plan: start with `--runs 1`, and pin `--model` and `--effort` to compare two states of the rules. `address_form` is read-only. `refactor` and `handoff` make the agent write code and tests in its directory, then a commit message (`handoff` asks for a second function in the same session, resumed with `--continue` or `codex exec resume --last`, so that the second message is due a `Handoff:` line; the compaction case is not replayed). `model_tier` asks for an implementation plan, so that a plan skill reads your `~/.config/ai-rules/model-tiers.md` and owes a `Model:` line; Claude Code is allowed to read that one file: Codex runs in the `workspace-write` sandbox, Claude Code with `acceptEdits` and only `Skill` and `Bash(python3:*)` allowed, and a run stops after 15 minutes. The directory, the global deny rules and the guard are the only limits: the allowed `python3` can run anything. Not part of the default CI job.

## OS support

| Platform | Status |
|----------|--------|
| Ubuntu 22.04 LTS | supported |
| Ubuntu 24.04 LTS | supported (primary) |
| Termux (Android) | supported |

Requires Bash 5+ and zsh for shell scripts. No `sudo` needed — all files are installed in user directories.
