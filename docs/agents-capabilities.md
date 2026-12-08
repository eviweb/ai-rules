# Agent capabilities

What each supported agent reads and enforces, and how ai-rules uses it. Every fact names the agent version it was checked on and its source, so a later version can be checked against it. A fact not confirmed is marked **unverified**; a point the documentation does not cover is marked **not stated**.

Checked on 2026-12-01. Sources: the vendor documentation (URL), the documentation embedded in the binary (`strings <binary>`), the binary's own commands, or behavior observed by the user.

## Summary

| Capability | Claude Code | Codex 0.172.0 | Antigravity 1.5.20 |
|---|---|---|---|
| Global instructions | `~/.claude/CLAUDE.md`, `@path` imports | `~/.codex/AGENTS.md`, one flat file | `~/.gemini/config/rules/*.md`, one file per rule |
| Conditional rules | `~/.claude/rules/*.md` with `paths:` | none | `trigger: glob` with `globs`: documented, not applied by the CLI; loaded by an ai-rules hook |
| Skills | `~/.claude/skills/` | `~/.agents/skills/` | `~/.gemini/config/skills/`, also `~/.agents/skills/` |
| Hooks | `settings.json` `hooks` | `~/.codex/hooks.json` or `[hooks]` in `config.toml` | `~/.gemini/config/hooks.json` |
| Permissions | `settings.json` `permissions` | `~/.codex/rules/*.rules` (experimental) | `permission.allow` in the CLI `settings.json` |
| What ai-rules deploys | `CLAUDE.md` importing `core/`, `rules/` linked, skills, settings merge, pre-tool guard | flat `AGENTS.md` (core + scoped rules), skills, `project_doc_max_bytes` patch | the core rules, skills, scoped-rules hook |

## Claude Code

| Topic | Fact | Source |
|---|---|---|
| Instructions | `~/.claude/CLAUDE.md` holds user instructions, loaded at launch in every session | https://code.claude.com/docs/en/memory |
| Imports | `@path` imports are expanded into context alongside the importing file; relative paths resolve from the importing file; at most four hops deep | https://code.claude.com/docs/en/memory |
| Conditional rules | `~/.claude/rules/*.md` apply to every project; a rule without `paths` loads at launch; a rule with `paths:` loads when the agent reads, writes or edits a matching file; `paths` is the only field read | https://code.claude.com/docs/en/memory |
| Skills | `~/.claude/skills/<name>/SKILL.md`; the description is listed at start, the body loads only when the skill is used; description and `when_to_use` truncated at 1,536 characters in the listing (unverified: read from a summary of the page) | https://code.claude.com/docs/en/skills |
| Hooks | Configured in `settings.json` (`~/.claude/settings.json` for all projects); `PreToolUse` runs before a tool call and can block it; `SessionStart` matchers `startup`, `resume`, `clear`, `compact`, `fork`; a hook denies with `hookSpecificOutput.permissionDecision: "deny"` | https://code.claude.com/docs/en/hooks |
| Permissions | `permissions.allow`, `ask`, `deny` in `settings.json`; evaluated deny, then ask, then allow; deny and ask rules apply when any subcommand of a compound command matches; `Bash(git push *)` does not match `git -C . push` | https://code.claude.com/docs/en/permissions |

## Codex

| Topic | Fact | Source |
|---|---|---|
| Instructions | In `~/.codex` (or `CODEX_HOME`), `AGENTS.override.md` if present, else `AGENTS.md`; only the first non-empty file is used | https://learn.chatgpt.com/codex/agent-configuration/agents-md |
| Project files | From the project root down to the current directory, at most one file per directory (`AGENTS.override.md`, `AGENTS.md`, then `project_doc_fallback_filenames`), concatenated root first | https://learn.chatgpt.com/codex/agent-configuration/agents-md |
| Imports | not stated; ai-rules generates a flat file | https://learn.chatgpt.com/codex/agent-configuration/agents-md |
| Size limit | `project_doc_max_bytes`, 32 KiB by default, stops adding files once the combined size reaches it; the documentation does not say whether it applies to `~/.codex/AGENTS.md`. Measured 2026-12-03 with codex-cli 0.173.0: a 66 KB `~/.codex/AGENTS.md` (words planted at 1, 30, 40 and 62 KB) was read whole under the default limit, and Codex warned that the limit "applies only to project files"; the patch to 131,072 only silences that warning and raises the limit for project files | https://learn.chatgpt.com/codex/agent-configuration/agents-md, https://learn.chatgpt.com/codex/config-file/config-reference |
| Conditional rules | none: every instruction file is loaded whole | https://learn.chatgpt.com/codex/agent-configuration/agents-md |
| Skills | user skills in `$HOME/.agents/skills` (unverified: read from a summary of the page); `SKILL.md` must have `name` and `description`; name and description listed first, body loaded on use | https://learn.chatgpt.com/codex/build-skills |
| Hooks | Enabled by default (`[features] hooks = false` disables them); events include `PreToolUse`, `PermissionRequest`, `SessionStart`; configured in `~/.codex/hooks.json` or a `[hooks]` table of `config.toml`; non-managed hooks must be trusted with `/hooks` | https://learn.chatgpt.com/codex/hooks |
| Execution policy | Experimental; `.rules` files in `~/.codex/rules/`; `prefix_rule(pattern=…, decision=…, justification=…, match=…, not_match=…)`; decisions `allow`, `prompt`, `forbidden`, the most restrictive wins; checked with `codex execpolicy check --rules <file> -- <command>` | https://learn.chatgpt.com/codex/agent-configuration/rules; `codex execpolicy --help` |
| Observed | `~/.codex/rules/default.rules` holds 332 `allow` rules written by the interface during sessions; ai-rules must never write that file | `~/.codex/rules/default.rules`, 2026-12-01 |
| Approval and sandbox | `approval_policy`: `on-request`, `never`, or granular; `sandbox_mode`: `read-only`, `workspace-write`, `danger-full-access` | https://learn.chatgpt.com/codex/config-file/config-reference |

## Antigravity

Antigravity reads `~/.gemini`. Its documentation is embedded in the binary (`~/.gemini/bin/agy`, version 1.5.20); the facts below come from it unless stated otherwise.

| Topic | Fact | Source |
|---|---|---|
| Instructions | Global rules from `~/.gemini/GEMINI.md`, `~/.gemini/AGENTS.md`, their counterparts under `~/.gemini/config/`, and `~/.gemini/config/rules/*.md`; standalone `GEMINI.md` and `AGENTS.md` take no frontmatter | embedded documentation |
| Conditional rules | Frontmatter `trigger`: `always_on`, `glob`, `model_decision`, `manual`; only `always_on` rules are loaded unconditionally; `globs` is one comma-separated string matched against absolute paths and file names | embedded documentation |
| Size limits | 24,000 bytes per rule file, cut on a line boundary beyond; 20,000 tokens shared by always-on and global rules, the excess demoted to a file path | embedded documentation |
| Skills | `~/.gemini/config/skills/<name>/SKILL.md` and `~/.agents/skills/`, `~/.gemini` winning on a name clash; names and descriptions listed, the body loaded on activation; 24 KB per `SKILL.md` body | embedded documentation |
| Hooks | `hooks.json` in a customization root (`~/.gemini/config/` globally), one entry per named hook; events `SessionStart`, `PreToolUse`, `PostToolUse` (these two with a `matcher` on the tool name), `PreInvocation`, `PostInvocation`, `Stop`; commands run with `sh -c`, JSON on stdin and stdout, timeout 30 s by default; user hooks fail open | embedded documentation, `agy` 1.5.25 |
| Hooks observed | The global `hooks.json` is loaded; `PreInvocation` runs before every model call, also between tool calls, and a `systemMessage` it injects is seen in the same turn (two messages of 8.8 and 5.2 KB came whole); `PostToolUse` gets `toolCall.name` and `toolCall.args`: `read_file` {`Path`}, `write_file` {`Path`, `Content`, `Overwrite`}, `edit_file` {`Path`, `Target`, `Replacement`} | `agy` 1.5.25 `-p`, hook journal and transcripts, 2026-12-07 |
| Permissions | `permission.allow` in `~/.gemini/antigravity-cli/settings.json` pre-approves file writes; format unverified | `strings ~/.gemini/bin/agy` (changelog) |
| Format check | `agy plugin validate --strict` on a plugin holding the 19 generated rules and the 16 skills: "Validation passed", no warning on rules or skills. The validator checks a plugin "the way the plugin loader reads it": a probe showed it rejects an unknown `trigger` and invalid frontmatter YAML, and warns on a `glob` rule without `globs`, so the unquoted `globs: **/…` value is accepted by the loader's parser | `agy plugin validate`, 2026-12-01 |
| Observed | With the 80 KB `~/.gemini/GEMINI.md` of ai-rules 0.10 (before this change), Antigravity applied the global rules, reading the truncated file in two parts, and used the skills of `~/.agents/skills/` | the user, 2026-11-30 |
| Observed (CLI) | The five `always_on` rules are in context from the first turn. A `trigger: glob` rule is never added after the agent reads a matching file, global (`.py`, `.sh`) or of the workspace (`.sh`). `model_decision`: a workspace rule was read and applied; with the global rules the model asked for three of the six matching a Python file in one run (the read outside the workspace needs a permission, denied in headless mode) and for none in the next | `agy` 1.5.22 `--mode plan -p`, conversation transcripts, 2026-12-07 |
| Observed (CLI, ai-rules hook) | After `read_file` of `src/app.py` the six matching rules are injected, after `write_file` of `scripts/build.sh` the four shell rules not yet sent; the `matcher` `read_file\|write_file\|edit_file` fires | `agy` 1.5.25 `-p`, transcript, 2026-12-07 |
| Observed (app) | The Antigravity app (data in `~/.gemini/antigravity`) loads the `always_on` rules only: no glob rule after a `.py` file is read. Its customization panel lists the glob rules but counts only the `always_on` ones in the rules budget | the app, 2026-12-07 |
| Observed (app, ai-rules hook) | The app (2.32.1) runs the global hooks: after `read_file` of a `.py` file the six matching rules are injected | the app, transcript, 2026-12-07 |
| Observed (Zed) | Zed's Antigravity agent (ACP server 1.5.2, data in `~/.gemini/antigravity-acp`) loads the `always_on` rules; it reads files with `view_file` and `client_view_file`, and refuses paths outside its workspace with a pre-tool hook of its own | Zed, transcript, 2026-12-07 |
| Hooks in Zed | It reads the global `hooks.json` but runs each command without a shell (`shlex` split, `~` expanded, `$HOME` not), in the workspace; the input has no `hookEventName`, `PostToolUse` has no `toolCall`, and `injectSteps` is ignored ("not supported by the SDK yet"). A failing `PreToolUse` hook denies the tool call; failing `PreInvocation` and `PostToolUse` hooks are only logged | server log `/tmp/agy_acp_server.par.*` and `acp_server/hooks.py` in `agy_acp_server.par`, 2026-12-08 |
| Not yet checked | The Antigravity IDE | `TODO.md` |

## How ai-rules uses these capabilities

- **Claude Code** gets the rules through imports and `paths:`, so nothing is generated for it. The pre-tool guard and the permission lists are merged into `settings.json` (spec 0001).
- **Codex** has no conditional rules and no imports. Its `AGENTS.md` is generated with the core and every scoped rule inlined, each with an "Applies when working on" note. The file is 56 KB, above the 32 KiB default, but Codex 0.173.0 does not cut the global file (experiment of 2026-12-03, see the size limit row): its cost is the roughly 20k tokens it adds to every session, not truncation. Reducing it and generating an execution policy are deferred until usage feedback asks for them.
- **Antigravity** gets one generated file per rule (spec 0003). Only the core `always_on` ones are linked; since it does not honour the globs, a hook injects each scoped rule after a matching file is read, written or edited (spec 0005). `ai-rules verify` enforces the 24,000-byte and 20,000-token limits.
