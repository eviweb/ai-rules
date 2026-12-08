# 0005 — Antigravity scoped rules through a hook

Status: approved 2026-12-07. 0.13.0 cycle, `TODO.md` item "load the Antigravity scoped rules through a `PreInvocation` hook". Not breaking: the core rules stay where they are; `ai-rules update` moves the scoped rules from Antigravity's rule directory to the hook.

## Problem and goal

Spec 0003 gives Antigravity one generated file per rule: the core rules `always_on`, each scoped rule `trigger: glob`. The Antigravity CLI (`agy` 1.5.22 to 1.5.25) never loads a glob rule after the agent reads or writes a matching file, so in the CLI only the core rules apply. The user works with Python, shell and other languages there without their naming, testing, error-handling and logging rules.

Goal: in the Antigravity CLI, the scoped rules whose globs match a file the agent reads, creates or edits are in the agent's context before its next step, once per conversation, as Claude Code loads `rules/*.md` on `paths:`. Success is observed in a transcript: after the agent touches `src/app.py`, the six rules of spec 0004 that match it are in context, and no rule for shell or Go is.

## Approaches considered

- **Merged entry in the global `~/.gemini/config/hooks.json`** (chosen, 2026-12-07): the configuration the probes validated, and the same managed merge ai-rules already uses for Claude Code's `settings.json`.
- **An Antigravity plugin** bundling rules, skills and the hook: one unit that `agy plugin` enables or disables, but plugin hooks were not probed and the per-file links of 0.11.0 would be redone. Can follow later.
- **Inject every scoped rule at session start**: back to the Gemini flat file, with its per-session cost and size limits. Dropped.

## Users and scenarios

- The user asks `agy` to fix `src/app.py`. The agent reads the file; before its next step, `naming`, `naming-python`, `error-handling`, `error-handling-python`, `logging` and `logging-python` are in context.
- The agent then creates `scripts/build.sh` in the same conversation: the shell rules are added; `naming` and `error-handling`, already in context, are not sent again.
- The agent reads `README.md` only: the documentation rules whose globs list `README.md` are added, no language rule is.
- The user runs `ai-rules update antigravity` after upgrading from 0.12: `~/.gemini/config/hooks.json` gains the `ai-rules-scoped-rules` entry, the scoped rule links leave `~/.gemini/config/rules/`, the core links stay, and the user's own hooks and rules are unchanged.
- The user runs `ai-rules remove antigravity`: the entry and the hook script link are gone; a `hooks.json` that ai-rules created and that holds nothing else is removed.
- The hook script crashes: Antigravity logs the failure and the session goes on with the core rules only.

## Requirements

Hook behavior

- **K1** When a `read_file`, `write_file` or `edit_file` tool call completes, the hook shall record its `Path` argument for the conversation named by `conversationId`. Other tools, including `run_command`, shall record nothing.
- **K2** Before each model call (`PreInvocation`), the hook shall select every generated scoped rule (`trigger: glob`) of which at least one glob matches at least one recorded path and that was not yet injected in this conversation, and inject them as one `systemMessage` step; when none is selected, it shall output `{"injectSteps": []}`.
- **K3** The injected text shall start with one line naming the paths that triggered the rules, followed by the body of each selected rule without its frontmatter, in file name order.
- **K4** Where a recorded path is inside a directory of `workspacePaths`, the hook shall match the path relative to that directory, so that the names of its parent directories match nothing; otherwise it shall match the absolute path. It shall match as Antigravity's generated globs mean it (spec 0003, A4): `*` matches within one path segment, `**/` matches zero or more whole segments, and a trailing `/**` matches everything below. `/w/tests/test_a.py` matches `**/tests/**/*.py`; `/w/src/a.py` does not; `/w/scripts/x/build.sh` matches `**/scripts/**`.
- **K5** The hook shall read the rules from the repository's `agents/antigravity/rules/`, found through the resolved location of its own script, so that `git pull` updates the injected text without `ai-rules update`.
- **K6** The hook shall keep its per-conversation state (recorded paths, injected rules) under `$XDG_STATE_HOME/ai-rules/antigravity/`, one file per `conversationId`, and delete state files not modified for 30 days when it writes one.
- **K7** If the input is not the JSON Antigravity documents, a rule file cannot be read, or any other error occurs, then the hook shall exit with code 1 and a one-line message on stderr naming the cause (Antigravity logs it and continues).
- **K8** The hook shall use only the Python standard library and run on the Python versions of the CI matrix.

Installation

- **I1** `ai-rules install` and `update` for `antigravity` shall link the hook script into `~/.gemini/config/hooks/` and register it in `~/.gemini/config/hooks.json` under the hook name `ai-rules-scoped-rules`, for `PostToolUse` (the three tools of K1) and `PreInvocation`, through the settings merge: other named hooks and other keys are never changed, and `hooks.json` is created when absent.
- **I2** `ai-rules remove antigravity` shall remove the `ai-rules-scoped-rules` entry and the script link, and leave every other entry; it shall delete `hooks.json` only when ai-rules created it and nothing else is left in it.
- **I3** The `antigravity` agent shall link only the `always_on` rule files into `~/.gemini/config/rules/`. `install` and `update` shall remove the links in that directory that point to a generated scoped rule; other entries shall be left alone.
- **I4** `ai-rules status antigravity` shall show the state of the hook: script link, registration in `hooks.json`, and whether `python3` is on the `PATH`.
- **I5** (added 2026-12-07) The `enabled` key of the `ai-rules-scoped-rules` entry is the user's: `install` and `update` shall keep it, `remove` shall remove the entry whatever its value, and `status` shall report `enabled: false` as disabled.

Documentation

- **D1** `docs/agents-capabilities.md` shall record the hook facts this spec rests on (Sources below) with the `agy` version and the date, and the scoped rules row shall say they are loaded by the hook.
- **D2** Spec 0003 A4 shall point to this spec for the known limit.

## Acceptance criteria

```gherkin
Given a conversation where no file was touched
When the hook receives PostToolUse for read_file with Path "/w/src/app.py"
And then PreInvocation for the same conversationId
Then it injects one systemMessage holding the bodies of naming, naming-python,
  error-handling, error-handling-python, logging and logging-python
And no frontmatter line ("trigger:", "globs:")

Given naming and error-handling were injected in this conversation
When the hook receives PostToolUse for write_file with Path "/w/scripts/build.sh"
And then PreInvocation
Then it injects the shell rules except naming and error-handling

Given a PreInvocation with nothing new recorded
Then the hook outputs {"injectSteps": []}

When the hook receives PostToolUse for run_command with CommandLine "cat /w/a.py"
And then PreInvocation
Then it injects nothing

Given two conversations
When a path is recorded in the first
Then a PreInvocation of the second injects nothing

Given the glob "**/tests/**/*.py"
Then "/w/tests/test_a.py" and "/w/tests/unit/test_b.py" match
And "/w/src/a.py" does not
And "/w/scripts/x/build.sh" matches "**/scripts/**"

Given the workspace "/home/u/docs/project"
When "/home/u/docs/project/src/app.py" is recorded
Then no documentation rule is injected
And a path outside every workspace is matched as an absolute path

Given a state file last modified 31 days ago
When the hook writes the state of another conversation
Then the old file is deleted

When the hook receives "not json" on stdin
Then it exits with code 1 and names the cause on stderr

Given ~/.gemini/config/hooks.json holds a hook "my-lint"
And ~/.gemini/config/rules/ holds links to every generated rule (0.12 install) and a file my-rule.md
When the user runs "ai-rules update antigravity"
Then hooks.json holds "my-lint" unchanged and "ai-rules-scoped-rules"
And ~/.gemini/config/rules/ holds only the always_on links and my-rule.md

Given ai-rules created hooks.json
When the user runs "ai-rules remove antigravity"
Then hooks.json is gone
And when hooks.json also held "my-lint", only "ai-rules-scoped-rules" is removed
```

Each scenario becomes a test, against temporary directories for the repository, the install directory and `XDG_STATE_HOME`.

Manual check, once, recorded in `docs/agents-capabilities.md`: one `agy -p` call in a scratch workspace that reads a `.py` file and creates a `.sh` file; the transcript holds one injection per file, with the expected rules.

## Quality requirements

- **Correctness**: the rules injected for a path are exactly those whose globs match it (K4 tested on every glob the generated rules use), each at most once per conversation.
- **Reliability**: a broken hook never blocks the user (K7 plus Antigravity's fail-open); the failure is visible in `~/.gemini/antigravity-cli/cli.log`.
- **Performance**: the hook runs before every model call. The CPU time of an injecting call at the 95th percentile stays within 6 times the median of a bare interpreter start (`python3 -I -S -c pass`) measured in the same loop, as in spec 0001, checked by a test. Observed on 2026-12-07: 3.2 to 3.9 on Python 3.11, 3.6 to 4.9 on 3.12 (about 30 to 75 ms); a loop of a million iterations gives 13 to 18. The pre-tool guard's 4.5 was too tight for a hook that reads every rule and writes its state.
- **Safety of the user's files**: only the `ai-rules-scoped-rules` entry, the script link and links pointing into the repository are written or removed (I1 to I3).
- **Context cost**: a rule is sent once per conversation; with the 0.12 rules, a Python file costs about 6.8 KB and a shell script under `scripts/` about 7.9 KB (`docs/metrics/0.13.0.md`).

## Non-goals

- Support in the Antigravity app (data in `~/.gemini/antigravity`), the IDE and other clients: not promised. The app's glob rules do not load either (Sources), so I3 takes nothing from it; it runs the hook (checked 2026-12-07). Zed's Antigravity agent cannot run it as designed and gets no scoped rule (`docs/agents-capabilities.md`).
- Rule re-injection after a conversation compaction: whether an injected `systemMessage` survives `agy conversations compact` is not known; recorded as a known limit.
- Paths seen in shell commands (`cat`, `sed -i`) or other tools (`grep_search`, `list_directory`).
- A plugin packaging (see Approaches), and the pre-tool guard for Antigravity.
- A cap on the size of one injection: all scoped rules together weigh about 51 KB.

## Open questions

None. The matcher `read_file|write_file|edit_file` fires in `agy` 1.5.25 (live check of 2026-12-07).

## Decisions taken

- Global `hooks.json` merge rather than a plugin (2026-12-07): see Approaches.
- Scoped rules leave `~/.gemini/config/rules/` (2026-12-07): if a later Antigravity honours globs, they would be loaded twice; and whether glob rules count in the 20,000-token budget of global rules is unknown.
- Triggered by file tools only (2026-12-07): their `Path` argument is a plain absolute path; parsing shell commands would guess.
- State in `$XDG_STATE_HOME` rather than in the conversation's artifact directory (2026-12-07): ai-rules already keeps its state there, and the artifact directory is the agent's.

## Sources

Probes on 2026-12-07 with `agy` 1.5.25, model Gemini 4 Hydrogen (low), `-p` print mode, a global `~/.gemini/config/hooks.json` (removed after each run); transcripts under `~/.gemini/antigravity-cli/brain/<id>/.system_generated/logs/`:

- `hooks.json` in `~/.gemini/config/` is loaded (`hooks_manager.go: loaded 1 named hooks`).
- `PreInvocation` runs before every model call of a turn (`invocationNum` 0, 1, 2), including after tool calls; a `systemMessage` it injects is seen by the model in the same turn.
- `PostToolUse` receives `toolCall.name` and `toolCall.args`: `read_file` {`Path`}, `write_file` {`Path`, `Content`, `Overwrite`}, `edit_file` {`Path`, `Target`, `Replacement`}; paths are absolute. It also receives `result` and `error`.
- Two tool calls in one step (`write_file`, `read_file`) are followed by one `PreInvocation`; two `systemMessage` steps of 8.8 KB and 5.2 KB were injected whole (a marker at the end of each was quoted by the model).
- Glob rules in `~/.gemini/config/rules/` were still not loaded after reading a `.py` file, in the CLI and in the Antigravity app (data in `~/.gemini/antigravity`, same day): only the five `always_on` rules.
- The probe hook did not run in the app; inconclusive, since the folder was not the conversation's workspace (the probe filtered on it) and the app's server had started before `hooks.json` existed.

Hook contract: `~/.gemini/antigravity-cli/builtin/skills/agy-customizations/docs/hooks.md` (embedded in `agy` 1.5.25): command run with `sh -c`, working directory the one holding `hooks.json`, JSON on stdin and stdout, timeout 30 s, user hooks fail open.
