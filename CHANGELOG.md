# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [Unreleased]

### Added

- `evals/audit.py` (`python3 -m evals.audit`, from the repository root): report, from Claude Code and Codex session transcripts, how often some instructions are followed (Refactor step, handoff proposal, model and effort signal, informal address, skills before the work they govern) and which skills and scoped rules were loaded. One module per behaviour in `evals/behaviours/`
- `evals/run.py` (`python3 -m evals.run SCENARIO --agent claude|codex`): replays a fixed scenario with a real agent, headless, several times, and reports how many runs followed the instruction, judged by the audit's own detection. First scenario: `address_form` (informal address). The audit ignores the sessions of these replays
- `evals/run.py`: scenario `refactor` (the agent writes a function test-first, then a commit message; judged on the `Refactor:` line) with the permissions to write, and a 15-minute limit per run
- `evals/run.py`: scenario `handoff` (two prompts in one resumed session; judged on the `Handoff:` line due from the second commit message), and the scenarios ask to create `slug.py`, which Codex otherwise went looking for
- `evals/run.py`: scenario `model_tier` (asks for a plan; judged on the `Model:` line), which lets Claude Code read the personal `model-tiers.md` through the scenario's `allows`

### Changed

- TDD: after each green the agent writes `Refactor: <what changed after green>` or `Refactor: none, <reason>`, and lists these lines when it proposes a commit. It used to speak only when there was nothing to refactor, so a skipped step went unnoticed
- Handoff: the agent writes `Handoff: <proposed or not needed, and why>` after a compaction, with each commit message from the second one of a session on, and on a topic change. The instruction moved from `ai-rules-executing-plans`, which no long session had loaded in time, to the always-loaded rules
- Model tiers: `ai-rules-executing-plans` writes `Model: <tier> = <model and effort>; running <model and effort> — <matches, or switch with /model>` before each task, and `ai-rules-writing-plans` ends its summary with this line for the first task. Both read `~/.config/ai-rules/model-tiers.md` themselves, where a line prefixed with the agent's name (`codex deep:`) wins. The agent used to speak only on a mismatch, so a skipped check went unnoticed
- Form of address: the agent is informal (`tu`) unless the user uses the formal form; a message with no pronoun does not count as formal. The rule used to mirror the user and said nothing for such a message, and Codex answered one with `vous`
- The branch deletion commands left the always-loaded git rules; `ai-rules-finishing-a-branch` has them

## [0.13.0] - 2026-12-08

Antigravity now gets the scoped rules: a global hook injects them after a matching file is read, written or edited, in the CLI and the app, not in Zed. Run `ai-rules update` after upgrading.

### Added

- Antigravity scoped-rules hook (spec `docs/specs/0005-antigravity-scoped-rules-hook.md`): after the agent reads, writes or edits a file, the rules whose globs match it are injected before its next step, once per conversation. The CLI never loaded them from their globs. `ai-rules status antigravity` reports the hook; `"enabled": false` in its entry of `hooks.json` switches it off and is kept by `ai-rules update`. Works in the CLI and the app; the Antigravity agent of Zed does not support what the hook needs and gets the core rules only. Run `ai-rules update` after upgrading

### Changed

- Only the `always_on` Antigravity rules are linked into `~/.gemini/config/rules/`; `ai-rules update` removes the links of the scoped ones, now loaded by the hook

### Fixed

- Settings merge: after an update changed a value owned by ai-rules, `ai-rules remove` restored the former ai-rules value instead of removing the key. It also no longer deletes an emptied settings file that existed before an install made from this version

## [0.12.0] - 2026-12-07

The topic rules are split by language, with PHP and Rust added; `ai-rules finish` updates an open pull request, and `ai-rules status` no longer crashes on a bad model tiers file. Known limit, wrongly stated in 0.11.0: the Antigravity CLI loads only the core rules. Run `ai-rules update` after upgrading.

### Added

- PHP and Rust rules (spec `docs/specs/0004-language-split.md`): `naming`, `error-handling`, `logging` and `testing` each gain a `-php` and a `-rust` file of about 0.5 KB, loaded on `*.php` and `*.rs` files (`testing-php` on `*Test.php` and `tests/**/*.php`, `testing-rust` on `tests/**/*.rs` and `tests.rs`; unit tests written inline in a Rust source are not matched). PHP follows PSR-1 and the PER Coding Style (the successor of PSR-12), PSR-3 and PHPUnit; the naming and error-handling files say that a style imposed by the project, such as the Moodle coding style, wins. Rust follows RFC 430, `thiserror` and `anyhow`, `tracing` and `cargo test`. The Codex flat file goes from 50 to 56 KB with the split and these files

### Changed

- `naming`, `error-handling`, `testing` and `logging` are split by language (spec `docs/specs/0004-language-split.md`): each keeps a common file (`rules/naming.md`, …) and gains one file per language (`naming-shell`, `-python`, `-js-ts`, `-go`; the same for `error-handling` and `testing`; `logging-python` and `logging-js-ts`), each with its own `paths:`. Reading a Python file loads 6.2 KB of these rules instead of 10.1 KB, no longer the shell, Go and JavaScript sections. No instruction was changed or reworded. `rules/` goes from 14 to 36 files with the PHP and Rust additions; run `ai-rules update` to refresh the generated Antigravity and Codex files
- `ai-rules finish` updates the title and body of a pull request that is already open: after a fix commit on the same branch, the pull request used to keep the first title and body. The pull request step is now done when the pull request is merged, or open with the title (first line of `.private/COMMIT_MESSAGE`) and body (`.private/PR_BODY.md`) of the files; otherwise it runs `gh pr edit`. The files always win, so a title or body edited by hand on GitHub is overwritten; the summary and `--dry-run` say `will get the new title and body`. Spec 0002, F3 and F4 step 3

### Fixed

- Antigravity: the description of the generated scoped rules is quoted, since a title such as `Naming: Python` is not valid YAML otherwise. **Known limit, correcting the 0.11.0 notes:** the Antigravity CLI (`agy` 1.5.22) does not apply `trigger: glob` rules, so only the five core rules are in effect there (observed 2026-12-07); the IDE was not checked. Run `ai-rules update` after upgrading
- `ai-rules status` no longer crashes with a traceback on a `~/.config/ai-rules/model-tiers.md` that cannot be read (no permission, not UTF-8): it reports `unreadable: <reason>` and exits 0, as the module promises. The `checked:` date must now be written `YYYY-MM-DD` (`20261126` or `2026-W48-4` were accepted), and a date in the future is reported (`checked date is in the future`) instead of passing for a recent check
- The pre-tool guard latency test no longer fails when the machine is busy: it compares the CPU time of the hook with that of a bare interpreter start measured in the same loop (budget 4.5 times), instead of wall-clock time against 50 ms, which reached 132 ms with eight busy processes. A second test checks that a hook burning CPU exceeds the budget; a smaller drift is not reliably detected. README and spec 0001 now say about 30 ms of CPU per command instead of 20 ms

## [0.11.0] - 2026-12-01

Antigravity replaces Gemini, with one rule file per source and the scoped rules loaded only when they apply; `ai-rules finish` and `ai-rules release` replace the pasted command blocks of the finishing and releasing skills; the agent addresses the user the way the user addresses it. Breaking: the `gemini` agent is gone, run `ai-rules update` after upgrading; an unknown agent key now exits 2.

### Removed

- **Breaking:** the `gemini` agent and its 80 KB flat file `agents/gemini/GEMINI.md` (spec `docs/specs/0003-antigravity-agent.md`). Gemini CLI is no longer available to individual accounts, and Antigravity, which reads `~/.gemini`, cut that file at 24,000 bytes, so most scoped rules and every inlined skill text were lost. Run `ai-rules update`: it removes the `~/.gemini/GEMINI.md` link and restores a `GEMINI.md` backed up by the former agent, if any. `ai-rules install gemini` fails as an unknown agent

### Added

- `antigravity` agent (spec 0003): `ai-rules generate` writes one Antigravity rule per `core/` and `rules/` file to `agents/antigravity/rules/ai-rules-<name>.md`, the core with `trigger: always_on`, each scoped rule with `trigger: glob`, its heading as description and its `paths:` as `globs` (one comma-separated string, braces expanded, each pattern anchored with `**/`). They are linked one by one into `~/.gemini/config/rules/` and the skills into `~/.gemini/config/skills/`; rules and skills of your own in those directories are never touched, and `status` lists one line per rule file. Antigravity now loads a scoped rule only when it works on a matching file, as Claude Code does. Checked with Antigravity's own validator (`agy plugin validate --strict`: 19 rules, 16 skills, no warning)
- `docs/agents-capabilities.md`: what Claude Code, Codex and Antigravity read and enforce (instructions, conditional rules, skills, hooks, permissions, size limits), each fact with the agent version and its source
- `former_keys` and `rule_files` in `agents.toml`; `entry_point` is now optional
- `ai-rules finish [PATHS]...` (spec `docs/specs/0002-finish-and-release-commands.md`): commits, pushes, opens the pull request, waits for the checks, merges with a merge commit, updates the base and deletes the branch, in any GitHub project, in place of the pasted command block. Paths are files or directories (`.` for every change, ignored files never taken, deletions included, whether staged with `git rm` or not), with `--modified-only` (tracked files only) and `--except <path>` (repeatable); the summary lists the selected files. Preconditions are checked before any change, a summary is confirmed once (`--yes` to skip; no terminal and no `--yes` stops), and each step is checked against git or the GitHub API afterwards: a `git pull` that leaves the base behind the remote stops the command instead of letting the next step run on the wrong commit. Running the command again resumes, since finished steps report `done`; after a failure or Ctrl-C the exact command is printed (`To resume: ai-rules finish --branch <branch> …`). In a terminal, each step shows a spinner while it runs and its status in colour when it ends; the checks step shows the counts of pending, passed and failed checks and the elapsed time (`--no-color` and `NO_COLOR` honoured, plain lines without a terminal and in the log). `--dry-run` lists the steps and commands. Nothing is forced. Exit codes 0, 1 (step failed), 2 (precondition), 3 (cancelled), 130 (Ctrl-C, rerun to resume). Every `gh` call names the repository of the remote URL, so a clone with several remotes works; only the remote's host must be authenticated in `gh`; a required status still `EXPECTED` is waited for
- `ai-rules release X.Y.Z` (spec 0002): after the release pull request is merged, checks that `HEAD`, the local base and the remote base are the commit to tag and that `VERSION` there holds the version (the check that would have stopped the misplaced 0.10.0 tag), waits for its CI, tags that exact commit (signed when a signing key is configured) with `.private/TAGGING_MESSAGE`, pushes the tag and checks it through the GitHub API, then publishes the GitHub release with `.private/RELEASE_MESSAGE`. A tag already on another commit stops it before any change. Same confirmation, progress display, exit codes and resume line as `finish`, the resume line pinned to the commit
- Pre-tool guard: denies `ai-rules finish` and `ai-rules release` run by the agent, directly, by path, through `uv run`, `uvx` or `bash -c`; `--help` and `--dry-run` (`-n`) stay allowed, as separate options only (not as the value of `--except` or another option, not after `--`)

### Changed

- **Breaking:** an unknown agent key (`ai-rules install foo`, `status`, `update`, `remove`, `generate`, `verify`, `skills status`) exits with code 2 (misuse) instead of 1, as `finish` and `release` already do for usage errors; scripts that tested for 1 must test for 2
- `ai-rules verify` checks every agent by default and fails when a generated Antigravity rule is missing, out of date, left without a source, larger than 24,000 bytes, or when the always-on rules exceed 20,000 tokens (bytes / 2.7); it also runs the skill checks of `ai-rules skills verify`, once for all agents. The CI step is renamed "Verify generated files and skills"
- Generated files (the Codex `AGENTS.md`, the Antigravity rules) start with a comment naming their source and saying to run `ai-rules generate` rather than edit them
- `scripts/measure-context.sh`: the Gemini row is replaced by the Antigravity always-on rules
- `core/language.md`: the agent addresses the user the way the user addresses it, informal or formal (in French, `tu` or `vous`); Codex used the formal form with a user who wrote informally
- `ai-rules-finishing-a-branch` checks the selection with `ai-rules finish --dry-run`, then gives the user one line, `ai-rules finish <paths>`, with the PR body in `.private/PR_BODY.md`; the command block stays as the fallback (another forge, no `ai-rules`). `ai-rules-releasing` has the agent write both the release notes and the tag message for every release, then gives `ai-rules release X.Y.Z` in a message of its own after the release PR is merged; its fallback checks `HEAD` against the remote `main` and `VERSION` (prints `OK: <sha>`) before tagging that SHA in a second block, never in the same block as the merge

## [0.10.0] - 2026-11-30

Roadmap R5a: safety hook. A `PreToolUse` guard for Claude Code blocks the destructive commands the permission rules miss and holds the agent to the commit workflow; `ai-rules` now prunes the links it no longer declares; `rules/docs.md` is 2.8 KB lighter. Run `ai-rules update` after upgrading to link and register the guard.

### Changed

- `rules/docs.md` keeps only the duties that apply while working (docs updated in the same commit, `TODO.md` kept current, version read from `VERSION`): 4.8 KB to 2.0 KB, about 1k tokens less each time `VERSION`, `README.md`, `CHANGELOG.md`, `TODO.md` or `docs/**` is read. The project-setup part (required files, `TODO.md` structure, `.private/` and `.gitignore`, community files, first commit) stays in `ai-rules-starting-a-project`, which carried it already; a test checks that every paragraph of the rule is still in the skill and caps the rule at 2 KiB

### Added

- Stale links: `ai-rules status` reports a symlink into the repository that `agents.toml` no longer declares (in the install directory or one of its direct sub-directories, such as `hooks/`), and `install`, `update` and `remove` unlink it and restore a backed-up file of the same name. A link renamed or dropped in a later version no longer stays behind, still active; links pointing elsewhere, linked directories and skill directories are left alone
- Pre-tool guard for Claude Code (`hooks/pre-tool-guard.py`, `PreToolUse` hook on `Bash`, spec `docs/specs/0001-pre-tool-guard.md`): denies a recursive `rm`, `sudo` and `doas` (also inside `bash -c`), a force-push, `git reset --hard`, `git clean`, `git checkout --` and forced branch deletion in the forms the permission rules miss (`bash -c`, `sh -c`, `eval`, `/bin/rm`, `git -C … push --force`, `+refspec`); asks for `find -delete`, `shred`, `--force-with-lease` and inline code with deletion or process primitives; lets the agent commit only with `git commit -s -F .private/COMMIT_MESSAGE`, a non-empty message and no `git -c` setting that skips the commit hooks, signature or identity. A deny of a call holding several commands tells the agent to run the others in a separate call (Claude Code takes one decision per tool call). It never allows anything; Python standard library, about 20 ms per command; if it fails, the permission rules still apply. `ai-rules status` shows its link, registration and `python3`

### Fixed

- `agents.toml` owned the whole `hooks` key of `~/.claude/settings.json`: as an object it was merged as a single value, so the first ai-rules hook would have replaced the user's own hooks. The owned key is now `hooks.PreToolUse`, a list merged entry by entry
- `ai-rules install` creates the parent directory of a link target (`~/.claude/hooks/`)

## [0.9.0] - 2026-11-26

Roadmap phase 4: process skills. Twelve new skills cover the whole flow, from brainstorming and specification to planning, test-driven development with refactoring, review and release; eight are rewritten from Superpowers (MIT), the four others are original. The agent still never commits: every skill ends with a commit message and a command block for the user. Always-on cost: `CLAUDE.md` + core 4.2k tokens plus about 1.5k for the listing of the sixteen skills. **Breaking:** `rules/release.md` became the `ai-rules-releasing` skill and `scripts/extract-changelog.sh` moved into it; run `ai-rules update` after upgrading.

### Added

- `docs/metrics/0.9.0.md`: measurement after R4 (sixteen skills): `CLAUDE.md` + core 4.2k tokens at launch, skill listing about 1.5k, a skill paid once at the size of its `SKILL.md`, `release` no longer loaded by `VERSION`; a test caps the skill listing (name + description of every skill) at 5 KiB

- `ai-rules-finishing-a-branch` skill (rewritten from Superpowers' `finishing-a-development-branch`, `22f0b46`): verify the tree being integrated, confirm the base and the remote, offer the ways to finish (pull request, local merge in the light profile, keep), prepare the commit message, the pull request and the full command block for the user to run, then handle failing checks, review comments and the cleanup; discarding only on an explicit request confirmed by typing `discard`. Worktrees and agent-run merges are left out
- `ai-rules-releasing` skill (original, from `rules/release.md`): the release in eight steps, from choosing the version out of `[Unreleased]` to opening the next `-dev` version

- `ai-rules-receiving-code-review` skill (rewritten from Superpowers' `receiving-code-review`, `22f0b46`): read all the feedback, restate each item and ask about every unclear one before changing anything, check it against the code, answer with facts or reasoned pushback (YAGNI: check for real callers first), no performative agreement; external reviewers are verified and a conflict with the user's decisions goes back to the user; fixes one at a time, test-first, then the usual commit proposal; pull request replies are drafted in the conversation and posted only with the user's agreement, in the comment's thread
- `review-package.sh` in `ai-rules-reviewing-changes`: writes one Markdown file under `.private/reviews/` with the commits since the base (merge base with `main`, or `master`, or `--base`), then every staged, unstaged and untracked (not ignored) file as a stat summary and a diff with ten lines of context. Read-only on git, written atomically, exit codes 0, 2 (usage) and 3 (nothing to review)

- `ai-rules status` reports the personal model tier mapping (`$XDG_CONFIG_HOME/ai-rules/model-tiers.md`, default `~/.config`): checked within 90 days, stale, missing or without a valid `checked: YYYY-MM-DD` line. A warning only, the exit code is unchanged; `verify` is left alone since CI runs it and has no such file. `ai-rules-writing-plans` points to it

- Planning skills rewritten from Superpowers (`22f0b46`): `ai-rules-brainstorming` (understand the need and its why before building, approaches in a message of their own, work sized into a few lines, a spec or a spec plus a design document, a builder's read of the document, candidates ranked by value and complexity when asked what to do next, time-boxed spikes, no building before the design is approved), `ai-rules-writing-plans` (repository inspection first, tasks with files, interfaces, definition of ready and done, a refactor step and an agent-neutral model tier, one commit point per branch by default, plans in `.private/plans/`, the user's own tier mapping in `~/.config/ai-rules/model-tiers.md` filled from `/model` rather than looked up) and `ai-rules-executing-plans` (tasks in order under TDD, progress and rulings recorded in the plan, rulings that change behavior, scope or structure go back to the user, a stop with a commit message at each commit point, a handoff note in `.private/HANDOFF.md` with resume instructions, a final whole-branch self-review)

- `ai-rules-writing-documents` skill (original): name the reader and the purpose, pick the document type, outline first, verify every command and link, then review. References: writing quality (principles, anti-patterns, changelog practices that keep it readable, review checklist), one reference per document type (specification with EARS requirements and Given-When-Then criteria, design document, README, guides along the four Diátaxis types), diagrams as code (Mermaid by default, C4 vocabulary, a text description under each diagram) and documentation tooling (markdownlint, Vale, lychee, codespell, executed samples, Mermaid CLI). `rules/changelog.md` points to the changelog practices; Diátaxis, C4 and EARS join `docs/sources.md`

- Shell completion of the `agent` argument (`install`, `remove`, `update`, `status`, `generate`, `verify`, `skills status`): the keys of `agents.toml` with the agent's display name as help in zsh and fish. It uses the same lookup as the commands (`AI_RULES_HOME`, then the working directory and its parents) and stays silent when the register is missing or malformed. Tests drive Typer's completion protocol the way the shell scripts do

- `docs/sources.md`: register of the external references ai-rules relies on (WCAG, RGAA, GDPR, OWASP, ISO/IEC 25010, Superpowers and others) with the version used, the official reference, the last verification date, the review period and a status (`verified`, `to confirm`, `not checked`). `scripts/check-sources-age.sh` lists the rows that are due and, with `--check-upstream`, compares the pinned Superpowers commit with the latest one; a monthly workflow (`sources-review.yml`, SHA-pinned, read-only apart from issues, never run on pushes or pull requests) opens one issue when something is due. Tests check the script, the register format, that every standard cited in the skills has an entry, that the derived skills pin the commit of the register, and the workflow's security rules

- `ai-rules-architecture-proposal` skill (original): at project start or for a significant component, frame the problem, derive six to ten criteria from the quality dimensions and contexts (with a measurable quality scenario for the critical ones), propose at least three architectures including the simplest and an existing tool to reuse, compare them in one table with qualitative ratings (effort, operational burden and reversibility always present, no weighted scores), test the riskiest assumption with a time-boxed spike, sketch the threats when security or privacy apply, recommend one with an exit plan and the triggers that would change it, wait for the user's decision, then record an ADR in `docs/design/adr/` and check it after the first slice. References: criteria and project size classes by signals, a catalogue of 17 architecture styles (shape, fit, when to avoid, costs, reversibility) plus the styles not recommended by default, an ADR template and a worked example. `ai-rules-starting-a-project` now defers the architecture decision to it

- `ai-rules-refactoring-and-design` skill (original): arbiters in order (correct, simple, readable, DRY, patterns), two hats, Chesterton's fence, a smell-to-technique scan for the Refactor step, and a refactoring proposal format for deeper structural problems (evidence, why now, options including doing nothing, technique, wait for the user). References: design principles, code smells, refactoring techniques (including large-scale and legacy), design patterns (index of the 23 GoF patterns, 15 detailed, 8 on request) and per-language bundles read only for the project's languages (shell, Python, JS/TS, Go, Rust, PHP, common tools); tests check the index against the files and the size of each bundle

- `ai-rules-test-driven-development` skill (rewritten from Superpowers' `test-driven-development`): Red, verify red, Green, verify green, Refactor as a step with the explicit statement "nothing to refactor"; scope clause (code with testable behavior; configuration and infrastructure are verified instead); bug-first reproduction; code written before its test is reported and a test-first redo is proposed

- `ai-rules-systematic-debugging` skill (rewritten from Superpowers' `systematic-debugging`): root cause before any fix in four phases (investigate, compare, one hypothesis at a time, fix with a failing reproduction), stop after three failed fixes and discuss the design with the user, and a reference of infrastructure examples (DNS, reverse proxies, containers, services, CI)

- `THIRD_PARTY.md`: notice and MIT license text of Superpowers, the upstream of the process skills rewritten for 0.9.0 (v7.0.2, `22f0b46`); tests check the notice and that derived skills pin the upstream version and declare the license of origin
- `ai-rules-verification-before-completion` skill (rewritten from Superpowers' `verification-before-completion`): run the proving command and show its output before any success claim, with an evidence table including an infrastructure variant, and ai-rules specifics (checks before `COMMIT_MESSAGE`, CI read with `gh pr checks`)

### Changed

- **Breaking: `rules/release.md` is removed; the release workflow lives in the `ai-rules-releasing` skill.** Codex reads it as a skill, the Gemini flat file embeds it, and `rules/versioning.md` and `templates/ci-triggers.md` point to it. Changes on the way: tags are annotated and signed from `.private/TAGGING_MESSAGE` (`git tag -s`), only on the merged release commit with CI green on `main`; the tag is checked on the remote too; `gh release create --verify-tag`; artifacts get checksums
- **Breaking: `scripts/extract-changelog.sh` moves to `skills/ai-rules-releasing/scripts/`**, so it is available in every project where the skill is installed; its version no longer depends on a `VERSION` file next to it. It now has tests (section boundaries, pre-release versions, `--changelog`, errors)
- `ai-rules-reviewing-changes` now builds the review package first, then runs the unchanged self-review checklist, then reviews against the spec or plan with a reviewer brief (read-only, findings graded Blocking, Important or Minor by their effect on a user, a "declined to judge" list and a verdict), merged from Superpowers' `requesting-code-review` (`22f0b46`); the solo and team criteria are unchanged
- `core/language.md`: every project artifact, documentation included, stays in English unless the user explicitly chooses another language for an artifact; the choice is recorded in the `README.md` and in the project's agent instructions file. The conversation follows the language the user writes in, instead of naming French. `ai-rules-starting-a-project` asks the artifact language at project start
- `docs/sources.md` first review (issue #57): 14 sources checked at their official source on 2026-11-24 (European Accessibility Act applies from 28 June 2025; ISO/IEC 25010 edition 2 of November 2023; ISO 9241-210:2019; Section 508 harmonised with WCAG 2.0; SLSA 1.2; Saltzer and Schroeder's eight principles; Shostack's four questions; Nielsen's ten heuristics; Conventional Commits 1.0.0; Keep a Changelog 1.1.0; Semantic Versioning 2.0.0; DORA). Two stay `to confirm` with a three-month period (EN 301 549 quoted from the RGAA page, Privacy by Design: the primary document could not be read)
- Corrections that came out of the review: DORA now has five metrics with new names (change lead time, deployment frequency, failed deployment recovery time, change fail rate, deployment rework rate) and the reliability and evolvability guidance follows; the threat-modelling questions use Shostack's wording ("what are we working on"); the changelog header points to Keep a Changelog 1.1.0

- `ai-rules-quality-dimensions` follows ISO/IEC 25010 (2023): 17 dimensions instead of 12, each in its own file under `references/dimensions/` so that a project reads only the ones it needs. Added Correctness, Reliability (with a practice scaled to the size of the project: SLO, error budget, runbooks, failure tests, DORA indicators), Interoperability, Safety and Accessibility; Extensibility is replaced by the deeper Evolvability. New `references/iso-25010.md` maps each ISO characteristic to the dimensions, and five context files are read only when their condition holds: `accessibility.md` (any interface), `privacy-by-design.md` (personal data), `security-by-design.md` (network exposure, secrets, dependencies), `user-centric.md` (end users), `evolvability.md` (anything meant to last: debt, ADR, fitness functions, deprecation). References were checked against official sources on 2026-11-24 (WCAG 2.2, GDPR, OWASP Top 10 2025, ASVS 5.0, API Top 10 2023, RGAA 4.1.2 built on WCAG 2.1). Tests check the table against the files, the ISO mapping, the context index and sizes

- `core/principles.md`: "No refactoring without explicit request" now scopes refactoring to the current change (the TDD Refactor step covers the code the change writes or modifies; anything else noticed is reported and proposed separately, not done in passing), and "No dead code" asks to find out why code exists (history, callers, tests) before removing something that looks unused or odd. The core stays within its budget (9.9 KB of 10 KiB)

- `rules/tdd.md`: the mandate covers code with testable behavior, the Refactor step is explicit (scope: the cycle's code and its surroundings; wider restructurings are proposed to the user), and it points to `ai-rules-test-driven-development` and `ai-rules-refactoring-and-design`

- `docs/metrics/0.8.0.md` records the measured triggering of `testing`, `tdd`, `dependencies` and `api` (rules are paid once per session, cost versus file size, the narrowed `.sh` and `CHANGELOG.md` rule sets) and two candidates for narrowing

- `rules/cli.md` states its scope: user-facing CLI scripts. Internal read-only helpers under `scripts/` (e.g. `measure-context.sh`) only need `-h|--help`, `-V|--version` and `--debug`, so the agent no longer flags the missing no-op options each time it reads one

- `scripts/measure-context.sh` labels the `rules/` row `rules/ scoped (on demand)` when every rule declares `paths:`, so the table no longer shows 16.5k tokens next to the always-on rows (the plain label stays for trees with unscoped rules)

### Fixed

- Shell completion installed through `bin/ai-rules-wrapper` (or `python -m ai_rules.cli`) was registered for a program named `python -m ai_rules.cli` and never worked: Click derives the program name from how it was started. `python -m ai_rules.cli` and `bin/ai-rules` now run the app as `ai-rules`, so `ai-rules --install-completion` and `--show-completion` produce a script for the right command. Tests check the module, the wrapper and the development entry point

- `scripts/check-sources-age.sh --check-upstream` failed in the monthly workflow with "Failure writing output": it parsed the GitHub response through `curl | grep -m1`, and `grep` closing the pipe made `curl` fail under `pipefail`. The response is now read in full before parsing, and the workflow passes its token to the API call to avoid anonymous rate limits. Three tests reproduce the failure with a `curl` that keeps writing after the first line

## [0.8.0] - 2026-11-24

Roadmap phase 3: core slimming and scoped rules. **Breaking:** run `ai-rules update` after upgrading (see the migration note in the README).

### Added

- `core/`: the five always-loaded rules (`language`, `principles`, `security`, `commits`, `git`), 9.5 KB / 139 lines, within a CI budget of 200 lines and 10 KiB. `core/commits.md` carries a pre-commit duties line (TDD including the Refactor step, docs in the same commit, self-review) so these behaviours survive scoped loading
- Scoped rules: the 15 topic rules in `rules/` carry a `paths:` frontmatter, and Claude Code loads each one when it reads or writes a matching file. Always-on memory drops from about 25k to 3.7k tokens (`CLAUDE.md` plus core 3,537 tokens, −86 %), measured in `/context`
- `flat_source` key in `agents.toml`: Codex (`agents/codex/AGENTS.src.md`) and Gemini (`agents/gemini/GEMINI.src.md`) flat files are generated from templates. The generator resolves `@core/`, `@rules/` and `@skills/` imports, strips frontmatter and adds an "Applies when working on" note to scoped rules
- `CLAUDE.md` indexes the four skills, one line each
- Tests: normative invariants (cross-cutting rules stay present wherever they are hosted), core budget, every scoped rule declares `paths:` and stays ≤ 6 KiB, `CLAUDE.md` imports exactly the core, no skill duplicates core content, a glob simulator pinning which rules each file kind loads and bounding their size (`tests/test_scoped_rules_triggering.py`)
- `docs/metrics/0.8.0.md`: third reference measurement, including the measured cost of scoped rules per file read; `docs/metrics/baseline-0.6.1.md` gets a correction note on import resolution

### Changed

- **Breaking: `language`, `principles`, `security`, `commits` and `git` move from `rules/` to `core/`.** `CLAUDE.md` imports them as `@../../core/…`; `core/git.md` is condensed from 4.6 KB to 2.7 KB with the same normative content
- **Breaking: topic rules are no longer imported by `CLAUDE.md`**, which imports only the core. A relative `@import` always loads its file, so scoped rules must not be imported
- **Breaking: `editor`, `quality`, `review`, `pr` and `issues` leave `rules/`.** They live only in their skills (`ai-rules-starting-a-project`, `ai-rules-quality-dimensions`, `ai-rules-reviewing-changes`, `ai-rules-pull-requests-and-issues`); the parity test now covers only `docs.md`, still a scoped rule
- **Breaking: Gemini becomes a generated flat file** (no more `~/.gemini/core` and `~/.gemini/rules` links; delete them by hand). Its content stays equivalent and now also inlines the skill texts, since Gemini has no skills. The Codex flat file drops the texts its native skills carry (54 KB, down from 66 KB; the 32 KB target is not met, so the `project_doc_max_bytes` patch stays)
- `scripts/measure-context.sh` resolves imports from the real path of the entry point, reports imports that do not resolve, and explains that scoped rules are not always-on; `scripts/pre-commit` also triggers on `skills/` and the flat-file templates

### Fixed

- The core was never loaded: Claude Code resolves a relative `@import` against the real path of the symlinked `~/.claude/CLAUDE.md` (`agents/claude/`), so `@core/…` found nothing (`/context` showed 451 memory tokens instead of about 3.8k). Imports are now `@../../core/…`, confirmed with a controlled test; the earlier `@rules/…` imports never resolved either, and the `~/.claude/rules/` auto-load alone loaded the rules. A test now resolves every entry-point import from its real path
- Scoped rules loaded too often: reading one shell script loaded six rules (17.4 KB, about 6.4k tokens). `logging` and `compatibility` no longer match `**/*.sh` and `release` loads with `VERSION` only; a shell script now loads four rules (11.2 KB), `CHANGELOG.md` three (6.3 KB)

## [0.7.0] - 2026-11-24

### Added
- `scripts/measure-context.sh` separates the skills layer: `skills/ listing (always on)` (name + description, the only skill text paid at every turn; 842 bytes, ~312 tokens today), then `SKILL.md` and `references/` rows labelled `(on demand)`, with a note under the table
- Skill directory link type (`[[agents.*.skill_dirs]]` in `agents.toml`): `install` / `update` link each skill folder (a folder holding a `SKILL.md`) under the agent's skills directory, one symlink per skill so user-authored skills coexist; `update` unlinks skills removed from the repository, `remove` unlinks only ai-rules skills (restoring backed-up folders), `status` reports each skill; a target starting with `~` or an absolute path is not relative to `install_dir`
- Four transition skills for Claude Code in `skills/`, with the wording of their rules unchanged: `ai-rules-starting-a-project` (`docs.md`, `editor.md`), `ai-rules-quality-dimensions` (`quality.md`, full text in `references/dimensions.md`), `ai-rules-reviewing-changes` (`review.md`), `ai-rules-pull-requests-and-issues` (`pr.md`, `issues.md`). The rules stay loaded at launch in 0.7.0 (additive release); a test keeps each skill identical to its rule until 0.8.0 unloads the rules. The four skills add about 840 characters (~310 tokens) to the skill listing
- Codex native skills: the same four skills are linked under `~/.agents/skills/` (user skills directory scanned by Codex); Gemini has none until phase 6
- Skill format and `ai-rules skills list|verify|status` (`src/ai_rules/skills.py`, `docs/skills.md`): strict frontmatter parser without YAML dependency; `verify` checks name = folder name with the `ai-rules-` prefix, description starting with `Use when` (≤ 300 characters), supported fields only, `SKILL.md` ≤ 8 KiB, existing references, executable and shellcheck-clean scripts, and the `derived-from` / `license-of-origin` / `THIRD_PARTY.md` chain for skills derived from another project; the same checks run in the test suite

### Changed
- Rules: new generic "No attribution" rule in `commits.md` (no `Co-Authored-By`, `Authored-by`, "Generated with …" or tool credits in commit messages, PR and issue bodies, tag messages, release notes or changelog entries, unless the user asks), with one-line pointers in `pr.md` and `release.md`; the `ai-rules-pull-requests-and-issues` skill follows `pr.md`
- `ROADMAP.md` Phase 2 aligned with what shipped (skill link type named `skill_dirs`, `ai-rules-` namespacing, Codex confirmed); the skills index in `CLAUDE.md` and the "no skill duplicates core content" test move to Phase 3, which also gains the acceptance criterion that `review`, `pr`, `issues` and `quality` leave the loaded memory files (about -3.7k tokens); documented the temporary duplication between the transition skills and the loaded rules
- Skills layer measured with `/context`: the listing of the four skills costs about 0.3k tokens (`docs/metrics/0.7.0.md`)
- Roadmap reordered: skills infrastructure and four transition skills (`starting-a-project`, `quality-dimensions`, `reviewing-changes`, `pull-requests-and-issues`) now come first (0.7.0, additive), then core slimming and scoped rules (0.8.0, breaking), so no rule is unloaded before its skill exists; the global compaction pass is replaced by a targeted condensation of the core with an invariants test

### Fixed

## [0.6.3] - 2026-11-19

### Added
- Managed JSON merge for agent settings (`[[agents.*.settings_merge]]` in `agents.toml`, `src/ai_rules/settings_merge.py`): ai-rules writes only the key paths it owns, records additions in `$XDG_STATE_HOME/ai-rules/state/`, and `update` / `remove` retire or revert exactly those entries; `status` reports the merged file

### Changed
- Claude Code permissions: `git commit *`, `git push *`, `rm *`, `npx *` and `chmod *` move from `allow` to `ask` (aligns with the "never commit autonomously" rule); `deny` now also blocks `rm -fr/-r/-R/-Rf/-fR`, forced `git push` (`--force`, `-f`; `--force-with-lease` still asks), `git reset --hard`, `git checkout -- <path>`, `git clean` and `git branch -D`; `update` retires the entries that left `allow`
- **Breaking:** `~/.claude/settings.json` is no longer a symlink to the repository `settings.json` but a regular file merged by ai-rules, so Claude Code no longer writes into the repository. `ai-rules update` migrates a legacy symlink automatically (backup in `$XDG_STATE_HOME/ai-rules/backups/claude/`, keys written by Claude Code are preserved)

### Fixed

### Removed
- `autoApprove` key from `settings.json`: it is not a documented Claude Code setting (`update` removes it from `~/.claude/settings.json` when ai-rules set it)

## [0.6.2] - 2026-11-19

### Added
- `docs/metrics/baseline-0.6.1.md`: reference measurement of the context cost of the rules (`/context` categories, per-file tokens, estimate versus measurement, effect of the first R0 fixes), the comparison point for the roadmap phases
- `scripts/measure-context.sh`: per-layer byte, line and approximate token counts (Claude `@imports`, `rules/` directory, Gemini imports, Codex flat file, plus `core/` and `skills/` when present) as a Markdown table, with `--files` and a double-loading count; covered by `tests/test_measure_context.py`
- `ROADMAP.md`: roadmap 0.6.2 → 1.0.0 (always-on core, scoped rules, skills, hooks, cross-agent parity, evals) with findings, target architecture, phases and acceptance criteria

### Changed
- `ROADMAP.md`, `TODO.md`: roadmap corrected after the 2026-11-19 measurements. F1 uses the measured ~24.5k tokens instead of ~16k; F2 (double loading) is bounded to what was measured (none with the symlink deployment; the real cost was the non-imported template, fixed); the two deployment options are dropped with their reasons; phase 0 renamed "loading hygiene" and its items ticked
- `README.md`: new section explaining how rules are loaded (imports as table of contents, `rules/` auto-loaded in full, one load per file with symlinks, estimated cost)
- `rules/ci-triggers-template.md` moved to `templates/ci-triggers.md`: the `rules/` directory is auto-loaded in every session, so the experimental, non-imported template cost about 2.4k tokens each time; `rules/ci.md` now points to it. Integrity tests require every `rules/` file to be imported
- `rules/versioning.md`, `rules/release.md`: between releases `VERSION` is `X.Y.Z-dev`; the release commit drops the suffix and the first commit of the next version sets the new `-dev` value
- `TODO.md`: points to `ROADMAP.md`, adds the roadmap phases as `R0`–`R8` checklists; the deferred rules compaction and version header items and the duplicated template-validation item are folded into them

### Fixed
- `scripts/measure-context.sh`: token estimate calibrated against `/context` (2.7 bytes per token instead of 4, which under-estimated by about 50 %), overridable with `--bytes-per-token`; the "double-loaded" warning is reworded as an overlap note, since Claude Code loads each file once when imports and `rules/` resolve to the same real path

## [0.6.1] - 2026-10-29

### Added
- CI: `actionlint` 1.7.12 step in the lint job, installed from the upstream release with a pinned SHA256 verified before extraction, as required by `rules/ci.md` (workflow linting, checksum on downloaded binaries)

### Changed
- `TODO.md`: track the standby rulesets, the CI triggers template validation and the rules compaction idea in the backlog
- `rules/release.md`, `rules/git.md`: release commit flow per project profile (strict: `release/X.Y.Z` branch and PR; light: direct commit allowed)
- `README.md`: declare the strict project profile, refresh rule and test counts, list the experimental CI triggers template
- `CONTRIBUTING.md`: merge commit and signed commits expectations

### Fixed
- `README.md`: the post-bump refresh command is `uv sync --extra dev --reinstall-package ai-rules`; plain `uv sync` leaves the editable install metadata stale and `--version` (and the version guard test) report the previous version

## [0.6.0] - 2026-10-29

### Added
- `tests/test_rules_integrity.py`: checks for unpinned action tags in rule examples and for rules neither imported nor marked experimental
- `rules/ci-triggers-template.md` — experimental, not-yet-mandatory CI trigger pattern (scope `push` to `main`/`develop`/conventional branch prefixes, exclude tags, scope `pull_request` to PRs targeting `main`, skip `lint`/`test` via job-level `if:` on docs-only changes without breaking required status checks). Validated once on a real project; apply manually elsewhere to test before folding into `rules/ci.md`

### Changed
- Version single source: `VERSION` is now the only place to bump; the build backend reads it (`pyproject.toml`), `ai_rules.__version__` comes from the installed metadata with a `VERSION` file fallback when run from source. Run `uv sync` after bumping to refresh installed metadata
- `rules/ci.md`: action examples use a pinned-SHA placeholder (consistent with the supply-chain rule); lint/test jobs are tool-agnostic
- `rules/git.md`: project profile moved first and referenced from the `main` protection row
- `rules/release.md`: tag push uses a generic `<remote>`
- `rules/docs.md`: `VERSION` single-source rule allows a documented toolchain exception; first commit follows Conventional Commits unless `init:` is explicitly requested
- `rules/pr.md`: linked issue mandatory in strict profile only
- `rules/git.md`: default merge strategy is now a merge commit (keeps GPG signatures; squash and rebase replace or drop them), `git branch -d` for cleanup, new light/strict project profile (strict by default)
- `rules/versioning.md`, `docs.md`, `review.md`, `release.md`: `VERSION` is bumped only in the release commit
- `rules/pr.md`: merge with a merge commit

### Fixed
- `rules/language.md`: restore the English-only rule for project artifacts, accidentally
  overwritten by test content since 0.4.0 (propagated to the Codex flat file)
- `tests/test_rules_integrity.py`: guard against rule regressions (language rule content,
  `CLAUDE.md` imports pointing to existing files)

## [0.5.0] - 2026-09-01

### Added
- `rules/ci.md`: "Workflow security" section (explicit `permissions:`, `concurrency`
  with `cancel-in-progress`, `pull_request` vs `pull_request_target`,
  `persist-credentials: false`), "Action supply chain" section (pin actions to a
  full commit SHA with a version comment, review pins deliberately, prefer
  GitHub/upstream-maintained actions, verify checksums/signatures on downloaded
  binaries), "Repository settings (GitHub)" section (workflow permissions,
  actions allow-list, required status checks, fork approval policy, secrets
  scoped to trusted workflows), and a `Rules` bullet on linting workflow files
  (`actionlint`) once the workflow surface grows
- `rules/release.md`: pre-release checklist now includes reviewing workflow
  permissions, action pins, and external downloads used in CI

### Changed
- `.github/workflows/ci.yml`: hardened per `rules/ci.md` guidance — added
  `workflow_dispatch`, workflow-level `permissions: contents: read`,
  `concurrency` with `cancel-in-progress`, `persist-credentials: false` on
  both `actions/checkout` steps (neither job pushes back), and pinned
  `actions/checkout`, `astral-sh/setup-uv`, `actions/cache` to full commit
  SHAs with a trailing version comment (kept on the major version lines
  already in use — v4.x for checkout/cache, v5.x for setup-uv — rather than
  bundling unrelated major bumps into this hardening pass)

### Fixed

## [0.4.0] - 2026-04-21

### Added
- `rules/compatibility.md`: XDG section clarified — scope condition added
  ("applies to any project that writes files to the user's machine; pure
  libraries are exempt"), test isolation rule added, Python code example
  alongside the existing bash one
- Global CLI options: `--verbose`/`-v`, `--quiet`/`-q`, `--debug`, `--no-color`
  (respects `NO_COLOR` env var), `--no-log`, `--log-dir <path>`; file logging
  enabled by default to `XDG_STATE_HOME/ai-rules/logs/ai-rules-YYYY-MM-DD.log`
- XDG Base Directory compliance for backups: link backups and TOML `.bak`
  files now stored under `XDG_STATE_HOME/ai-rules/backups/<agent>/` instead
  of the agent install dir (`~/.claude/backup-*/`, `~/.codex/*.bak`)
- `src/ai_rules/installer.py`: `_xdg_backup_dir()`, `migrate_agent_backups()`
  (moves legacy backups from install dir to XDG state dir, supports `--dry-run`)
- `ai-rules update`: runs `migrate_agent_backups` before install for each agent,
  making it the canonical migration path when upgrading from older versions
- `tests/conftest.py`: autouse fixture redirecting `XDG_STATE_HOME` to a temp
  dir for all tests — prevents writes to `~/.local/state` during the test suite
- `rules/docs.md`: "Keep docs in sync with the code" section — explicit rule
  that doc updates must be in the same commit as the code change, with a table
  mapping change types to affected documents; no more deferred doc passes
- `rules/review.md`: `TODO.md` added to self-review documentation checklist
- `rules/quality.md`: 11 project quality dimensions — robustness, security,
  performance, extensibility, user-friendliness, maintainability, observability,
  testability, portability, auditability, privacy/data minimisation, resilience —
  each with definition, concrete implications, and red flags
- `rules/testing.md`: test pyramid, AAA pattern, naming conventions
  (`test_<unit>_<scenario>_<outcome>`), 80% coverage floor, fixture rules,
  per-language guidance (pytest, bats-core, Jest/Vitest, Go table-driven tests)
- `rules/api.md`: REST API conventions — URL structure, HTTP methods, status codes,
  versioning, JSON envelope, error response format, cursor/offset pagination,
  auth (Bearer), rate limiting with Retry-After, OpenAPI requirement
- `rules/error-handling.md`: exit code table, error message format, per-language
  guidance (shell, Python, Go, JS/TS) — wrapping, re-raising with context, typed errors
- `rules/ci.md`: job timeouts, caching strategies (uv, npm, pnpm, cargo),
  artifact retention policies
- `rules/naming.md`: naming conventions for Python, JavaScript/TypeScript, and Go
- `rules/logging.md`: application-level logging — log levels, structured JSON
  format, XDG log path, aggregation strategies, per-language guidance
- `rules/commits.md`: prefer detailed commit messages
- `rules/cli.md`: require shell completion for every CLI tool
- Gemini integration: native `@./path` imports, 1M token context — `GEMINI.md`
  rewritten as an import file mirroring `CLAUDE.md`; `rules/` symlinked into
  `~/.gemini/`; `supports_imports = true` in `agents.toml`
- Codex: `config_patches` mechanism — installer patches `~/.codex/config.toml`
  in-place (`project_doc_max_bytes = 131072`) with backup, preserving existing
  user configuration; no symlink to a repo-tracked config file
- `ai-rules remove` command: unlinks symlinks managed by ai-rules and restores
  the most recent backup; reverts config patches (restore `.bak` or remove key)
- `ai-rules verify` command: checks flat files are in sync with current rules,
  exits 1 if any are missing or stale — intended for CI use
- `ai-rules update` now combines install + generate: redeploys symlinks and
  regenerates flat files for flat-file agents in one step
- `src/ai_rules/generator.py`: `condense_content()` strips fenced code blocks
  and collapses blank lines; `verify_flat_file()` compares output against
  resolved source; `condense` kwarg on `generate_flat_file()`
- `src/ai_rules/installer.py`: `ConfigPatch` dataclass, `_patch_toml_file()`,
  `_unpatch_toml_file()`, `remove_agent()`, backup/restore helpers
- `src/ai_rules/agent.py`: `ConfigPatch` dataclass, `condense_flat_file` field
- `CONTRIBUTING.md`, `CODE_OF_CONDUCT.md`, `SECURITY.md`, `SUPPORT.md`,
  `.github/ISSUE_TEMPLATE/bug_report.md`, `.github/ISSUE_TEMPLATE/feature_request.md`,
  `.github/PULL_REQUEST_TEMPLATE.md`, `AUTHORS.md`
- `bin/ai-rules-wrapper`: symlink-safe bash entry point
- Codex integration: `agents/codex/AGENTS.md` flat file, `ai-rules generate`
  command, `resolve_imports()` and `generate_flat_file()` in `generator.py`

### Changed
- `.github/workflows/ci.yml`: add `ai-rules verify` step to test job
  (catches forgotten `ai-rules generate` in CI); add job timeouts (lint: 5 min,
  test: 15 min); add uv dependency cache keyed on `uv.lock`
- `scripts/pre-commit`: also triggers on `agents/claude/CLAUDE.md` changes
  (source for Codex flat file generation); Gemini flat file regeneration
  dropped (now uses native imports)
- `ai-rules update`: previously identical to `install`; now also regenerates
  flat files for agents with `supports_imports = false`

### Fixed
- `tests/test_gemini.py`: remove unused `resolve_imports` import (ruff F401)
- CI: `scripts/pre-commit` added to shellcheck step (no `.sh` extension —
  previously excluded by `scripts/*.sh` glob)
- CI: coverage threshold enforced via `--cov-fail-under=80` in pytest config
  (current coverage: 94%)
- CLI e2e test fixture: changed from symlinks to copies of `rules/` and
  `agents/` to prevent tests from modifying real repo files

## [0.3.1] - 2026-03-26

### Added
- `.github/workflows/ci.yml`: CI pipeline with lint (shellcheck + ruff) and
  test (pytest on Python 3.11 and 3.12) jobs, triggered on push and PR
- `ruff>=0.4.0` added to dev dependencies
- CI badge added to `README.md`

### Fixed
- CI workflow: replace `uv pip install --system` with `uv sync` + `uv run`
  to comply with PEP 668 (externally managed Python on Debian/Ubuntu runners)
- Unused imports removed in `tests/test_agent.py` (ruff F401)
- `rules/git.md`: document `git branch -D` requirement after GitHub squash/rebase merge
- `README.md`: fix dev installation command (`uv pip install` → `uv sync --extra dev`)

## [0.3.0] - 2026-03-26

### Added
- Python CLI (`ai-rules`) with `install`, `update`, `status`, and `list` commands
- `src/ai_rules/` package: `agent.py`, `config.py`, `installer.py`, `cli.py`
- `pyproject.toml`: hatchling build backend, typer, pytest dev dependencies
- `bin/ai-rules`: development entry point (no installation required)
- `agents.toml`: agent registry with link declarations (Claude Code)
- `agents/claude/CLAUDE.md`: Claude Code entry point (moved from repo root)
- 20 tests covering agent loading, repo root resolution, and install logic
- `tests/run-tests.sh`: test runner wrapper
- Shell completion support via `ai-rules --install-completion` (bash/zsh/fish)

### Changed
- Repository renamed from `claude-config` to `ai-rules`
- `CLAUDE.md` moved to `agents/claude/CLAUDE.md`
- `README.md` rewritten to reflect new scope and CLI usage
- `.gitignore` extended with Python artifact patterns

### Removed
- `install.sh` replaced by the `ai-rules install` CLI command

## [0.2.0] - 2026-03-26

### Added
- `rules/principles.md`: general coding principles (analyze before coding,
  propose before implementing, propose options before deciding, clarify before
  starting, prefer minimal diffs, no refactoring without request, no speculative
  additions, no dead code, confirm before irreversible actions, explicit naming)
- `scripts/extract-changelog.sh`: extract release notes for a given version
  from CHANGELOG.md — robust against semver metadata and end-of-file edge cases
- `TODO.md`: deferred items tracker (naming conventions, CI advanced topics,
  logging, open source documentation)
- `settings.json` versioned in the repository with global Claude Code permissions
- `install.sh` now deploys a symlink for `settings.json` into `~/.claude/`

### Changed
- `rules/git.md`: full branch workflow (permanent and short-lived branches,
  rebase strategy, squash merge, workflows by case, merge conflict guidelines)
- `rules/cli.md`: add structured invocation format (namespace/command/subcommand)
- `rules/commits.md`: clarify commit message must cover all modified files
- `rules/security.md`: add `.env.example` pattern
- `rules/review.md`: restructure as full review guidelines with self-review
  checklist and code review sections (solo vs team projects)
- `rules/release.md`: detail platform release workflow for GitHub and Forgejo,
  replace inline sed with `scripts/extract-changelog.sh`
- `CLAUDE.md`: add `rules/principles.md` reference under new section

### Fixed
- README structure now lists all 20 rule files including `principles.md`

## [0.1.0] - 2026-03-24

### Added
- 20 global rule files covering language, naming, editor, general principles,
  TDD, security, dependencies, compatibility, documentation, changelog,
  versioning, shell, CLI, git, commits, issues, PR, review, CI/CD, and release
- `install.sh` to deploy symlinks into `~/.claude/`
