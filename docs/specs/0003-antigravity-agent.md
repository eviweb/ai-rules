# 0003 — Antigravity agent, agent capabilities and extended `verify`

Status: approved 2026-12-01. 0.11.0 cycle, roadmap phase 6 (part). Breaking: the `gemini` agent is removed. Amended 2026-12-07 (A4): the description is quoted, and the Antigravity CLI turned out not to apply `trigger: glob` rules.

## Problem and goal

Gemini CLI is no longer available to individual accounts, and the user runs Antigravity (`agy` 1.5.20, CLI and IDE), which reads `~/.gemini`. Today ai-rules links an 80 KB flat file to `~/.gemini/GEMINI.md`. Antigravity caps each rule file at 24,000 bytes and cuts the rest on a line boundary without a warning, so it reads the core and part of the scoped rules, and never the rest of the scoped rules or the inlined skill texts. It also loads that whole file on every turn, where Claude Code loads a scoped rule only when a matching file is read.

Goal: Antigravity gets the same rules as Claude Code, loaded the same way (core always, each scoped rule on its globs, skills on demand), within its limits, and `ai-rules verify` fails when a generated file breaks one of those limits. The facts each agent integration rests on are written down with their source, so the next change starts from checked facts rather than from the roadmap.

## Users and scenarios

- The user upgrades and runs `ai-rules update`: the `~/.gemini/GEMINI.md` link disappears, `~/.gemini/config/rules/` holds one `ai-rules-<name>.md` link per rule, `~/.gemini/config/skills/` one link per skill. Their own rules and skills in those directories stay as they were.
- The user edits a shell script in Antigravity: the core rules are in context from the start, the shell rule is added for the `.sh` file, and the Python rules are not loaded.
- A contributor changes `rules/shell.md` and forgets `ai-rules generate`: `ai-rules verify` fails in CI, naming the out-of-date file.
- A contributor makes a rule larger than 24,000 bytes: `ai-rules verify` fails, naming the file and its size.
- A user of an older version runs `ai-rules install gemini`: the command says the agent does not exist (the list of agents shows `antigravity`).

## Requirements

Agent capabilities

- **D1** `docs/agents-capabilities.md` shall describe, for Claude Code, Codex and Antigravity: the instruction files read and their location, conditional rules, skills (location, format, limits), hooks, permissions, and size limits. Each fact shall name the agent version it was checked on and its source (documentation URL, documentation embedded in the binary, or an observed behavior). A fact not checked shall be marked unverified.

Antigravity agent

- **A1** `agents.toml` shall declare an `antigravity` agent named "Antigravity", installed in `~/.gemini`, and no `gemini` agent.
- **A2** `ai-rules generate` shall write one file per source to `agents/antigravity/rules/ai-rules-<name>.md`, where `<name>` is the source file name without `.md`: one for each `core/*.md` file and one for each `rules/*.md` file.
- **A3** A file generated from `core/` shall start with the frontmatter `trigger: always_on`.
- **A4** A file generated from `rules/` shall start with the frontmatter `trigger: glob`, `description` set to the text of the source's first `# ` heading as a double-quoted string, and `globs` set to one string holding the source's `paths:` patterns separated by `, `, where:
  - a brace group is expanded into one pattern per alternative (`**/*.{js,ts,tsx}` gives `**/*.js, **/*.ts, **/*.tsx`);
  - a pattern that does not start with `**/` is prefixed with `**/` (`bin/**` gives `**/bin/**`, `VERSION` gives `**/VERSION`).

  Known limit, observed on 2026-12-07 with `agy` 1.5.22 (`--mode plan -p`): the CLI never adds a glob rule after the agent reads a matching file, so only the `core/` rules apply there. `trigger: model_decision` was tried and dropped: the model asked for three of the six matching rules in one run and none in the next. The scoped rules are loaded by a hook instead, and only the core rules are linked (spec 0005).
- **A5** The body of a generated file shall be the body of its source without its frontmatter, preceded by the provenance header of H1.
- **A6** The `antigravity` agent shall link each generated file to `~/.gemini/config/rules/<file name>`, one symlink per file, so that files the user puts in that directory are never touched.
- **A7** A symlink in `~/.gemini/config/rules/` that points into `agents/antigravity/rules/` to a file that no longer exists shall be removed by `install` and `update`; `remove` shall remove every symlink pointing into that directory. Other entries shall be left alone. `status` shall show one line per rule file, with the same states as skills (`ok`, `not installed`, `symlink mismatch`, `exists (not a symlink)`, `stale`).
- **A8** The `antigravity` agent shall link each skill to `~/.gemini/config/skills/<skill>` with the existing skill directory mechanism.
- **A9** The `antigravity` agent shall not link `~/.gemini/GEMINI.md` or `~/.gemini/AGENTS.md`.

Removal of the `gemini` agent and migration

- **M1** `agents/gemini/` and every reference to the `gemini` agent shall be removed from the code, the tests and the documentation, except the migration of M2 and M3 and the history in `CHANGELOG.md`.
- **M2** When `install` or `update` runs for `antigravity`, a `~/.gemini/GEMINI.md` symlink pointing into the repository shall be removed, through the existing stale-link pruning.
- **M3** When that link is removed and no backup of `GEMINI.md` exists under the `antigravity` backup directory, the most recent backup of `GEMINI.md` under the former `gemini` backup directory shall be restored.
- **M4** When `ai-rules install`, `update`, `remove`, `status`, `generate` or `verify` is given the key `gemini`, the command shall fail as for any undeclared agent: exit code 2 (misuse) and the list of declared agents.

Provenance header

- **H1** Every file written by `ai-rules generate` shall hold, right after its frontmatter (or first when it has none), the line `<!-- Generated by ai-rules from <source>. Do not edit: change the source, then run "ai-rules generate". -->`, where `<source>` is the repository path of the file it is generated from (the template for Codex). The header shall hold no version.

`verify`

- **V1** `ai-rules verify` shall fail when a generated file is missing, out of date, or a generated file exists in `agents/antigravity/rules/` without a source (the message names the file).
- **V2** `ai-rules verify` shall fail when a generated Antigravity rule exceeds 24,000 bytes (the message names the file and its size).
- **V3** `ai-rules verify` shall fail when the generated Antigravity rules with `trigger: always_on` together exceed 20,000 tokens, estimated as the byte count divided by 2.7 and rounded up (the ratio of `scripts/measure-context.sh`); the message gives the estimate and the budget.
- **V4** `ai-rules verify` shall run the checks of `ai-rules skills verify` and fail when they report a problem.
- **V5** Where an agent key is given, `ai-rules verify` shall check only that agent's outputs; V4 shall run for every agent that declares skill directories.

## Acceptance criteria

```gherkin
Given rules/shell.md with paths "**/*.sh", "**/*.bash", "bin/**" and "scripts/**"
When the user runs "ai-rules generate antigravity"
Then agents/antigravity/rules/ai-rules-shell.md starts with "trigger: glob",
  'description: "Shell Scripts"' and "globs: **/*.sh, **/*.bash, **/bin/**, **/scripts/**"
And the provenance header names rules/shell.md

Given rules/naming.md with the path "**/*.{js,ts,tsx}"
When the rules are generated
Then its globs hold "**/*.js, **/*.ts, **/*.tsx"

Given core/language.md
When the rules are generated
Then agents/antigravity/rules/ai-rules-language.md starts with "trigger: always_on"

Given ~/.gemini/GEMINI.md is a symlink to agents/gemini/GEMINI.md
And ~/.gemini/config/rules/my-rule.md is a file of the user
When the user runs "ai-rules update antigravity"
Then ~/.gemini/GEMINI.md is gone
And ~/.gemini/config/rules/ holds one ai-rules-<name>.md symlink per generated file
And ~/.gemini/config/rules/my-rule.md is unchanged

Given a backup of GEMINI.md under the former gemini backup directory
When the GEMINI.md link is removed
Then the backup is restored to ~/.gemini/GEMINI.md

Given the antigravity agent is installed
When the user runs "ai-rules remove antigravity"
Then no symlink into the repository is left under ~/.gemini
And the user's own rules and skills are unchanged

Given rules/shell.md was changed and not regenerated
When the user runs "ai-rules verify"
Then the command exits with code 1 and names agents/antigravity/rules/ai-rules-shell.md

Given a generated Antigravity rule of 24,001 bytes
When the user runs "ai-rules verify"
Then the command exits with code 1 and names the file and its size

Given always_on rules of 54,001 bytes in total (20,001 tokens)
When the user runs "ai-rules verify"
Then the command exits with code 1 and gives the estimate and the budget

Given a skill whose SKILL.md has no description
When the user runs "ai-rules verify"
Then the command exits with code 1

When the user runs "ai-rules install gemini"
Then the command exits with code 1 and lists the declared agents
```

Each scenario becomes a test, against temporary directories for the repository and the install directory.

Manual check, once, recorded in `docs/agents-capabilities.md`: in `agy`, in a project holding a `.sh` and a `.py` file, the core rules are in context from the first turn, and the shell rule is applied when the agent works on the `.sh` file and not on the `.py` file. Not done before the merge (no Antigravity credits until about 2026-12-08); tracked in `TODO.md` R6. In its place, `agy plugin validate --strict` accepted the 19 generated rules and the 16 skills without a warning (2026-12-01).

## Quality requirements

- **Correctness**: every generated rule fits the 24,000-byte cap and the always-on rules fit the 20,000-token budget, checked in CI (V2, V3); nothing Antigravity reads is cut.
- **Safety of the user's files**: ai-rules only removes symlinks that point into the repository; files and links of the user in `~/.gemini/config/rules/` and `~/.gemini/config/skills/` are never changed (A6, A7).
- **Maintainability**: one deployment model for the three agents: generated in the repository, checked by `verify` in CI, linked into place. A rules change reaches Antigravity with `git pull`, without `ai-rules update`, unless a rule is added or removed.
- **Evolvability**: the facts of D1 are dated by agent version, so a later Antigravity or Codex version can be checked against them.

## Non-goals

- Antigravity permissions (`permission.allow` in `~/.gemini/antigravity-cli/settings.json`) and hooks, and the pre-tool guard for Antigravity.
- A single `permissions.toml` source and the Codex execution policy (`~/.codex/rules/ai-rules.rules`): deferred until usage feedback asks for them.
- Reducing the Codex flat file to 32 KiB, and the `project_doc_max_bytes` check: deferred with the above.
- Rules for a project (`.agents/rules/` in a workspace): ai-rules manages global rules only.
- Keeping `gemini` behind an option for enterprise or API-key users.
- A version number in the generated files.

## Decisions taken

- `gemini` removed rather than kept behind an option (2026-12-01): Gemini CLI is not used, and keeping it means generating and checking an 80 KB file nobody reads.
- Generated rules committed in the repository and linked one by one, rather than written as regular files at install time (2026-12-01): same model as Codex, CI sees what is shipped, `git pull` updates the rules; the cost is a new link type and about 50 KB of generated files.
- One generated file per source, not one core file (2026-12-01): the source of each rule stays visible by its name.
- Skills linked to `~/.gemini/config/skills/` although Antigravity also reads `~/.agents/skills/` (2026-12-01): Antigravity then does not depend on the Codex install; on a name clash Antigravity prefers `~/.gemini`.
- Provenance header without version (2026-12-01): with symlinks the file read is the repository's file; a version would change about twenty files at each `VERSION` bump for a rare use.
- No `model_decision` rule: every non-core rule has `paths:` (enforced by a test), and skills replace the on-demand texts that the Gemini flat file inlined.
- Shipped before the manual check in `agy` (2026-12-01): the format is accepted by Antigravity's own validator, the user saw the global rules and the skills applied with the former install, and waiting a week for credits would block 0.11.0 for no other gain.
- Scope of 0.11.0 limited to the capabilities document, this agent and `verify` (2026-12-01): the user has little usage feedback yet, and the one Codex note (an edit outside the requested `.private/` file) is not something an execution policy would stop.

## Sources

Checked in the documentation embedded in `agy` 1.5.20 (`strings ~/.gemini/bin/agy`) on 2026-12-01:

- rules: `trigger` values `always_on`, `glob`, `model_decision`, `manual`; `globs` is one comma-separated string matched against absolute paths and file names; standalone `GEMINI.md` and `AGENTS.md` take no frontmatter;
- global discovery under `~/.gemini/config/` (`rules/`, `skills/`), plus `~/.gemini/GEMINI.md` and `~/.gemini/AGENTS.md`; user skills also from `~/.agents/skills`, `~/.gemini` winning on a name clash;
- limits: 24,000 bytes per rule file, cut on a line boundary; 20,000 tokens shared by always-on and global rules, the excess demoted to a file path; 24 KB per `SKILL.md` body.
