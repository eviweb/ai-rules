# 0004 — Per-language scoped rules, with PHP and Rust

Status: approved 2026-12-03; delivered in two pull requests, the split first (L1 to L4, G1, G2, T1 for the existing languages), PHP and Rust second (L5, L6 and their tests). 0.12.0 cycle, TODO item 4 of "0.12.0 — Close the gaps seen in use". Not breaking: rule file names are added, none is removed; `ai-rules update` refreshes the generated files.

## Problem and goal

`naming`, `error-handling`, `testing` and `logging` each hold the conventions of every language in one file. Reading one `.py` file loads `naming`, `error-handling` and `logging` whole: 10.1 KB, of which about 4.4 KB is shell, Go and JavaScript (`rules/` sizes, 2026-12-03); a `test_*.py` file adds `testing`, 5.0 KB, with 1.4 KB of other languages. PHP and Rust have no rules, and adding them to the same files would raise that waste to about 9 KB.

Goal: reading a source file loads the general part of each topic plus the part for that file's language, nothing else; PHP and Rust get the same four topics. Claude Code and Antigravity already load one rule per file on its `paths:`/globs, so no new mechanism is needed.

Non-goals

- Reducing the Codex flat file (50 KB, target 32 KiB): it has no conditional rules. The split makes a later "languages to include" filter possible; deciding on it is the Codex 32 KiB item, after the 0.12.0 stock-taking.
- New content for shell, Python, JavaScript/TypeScript or Go: those sections move as they are.
- Other languages, other topics (`api`, `cli`, `shell`, `ci`), a generator that assembles fragments.
- A `logging` file for Go: the current rule has no Go section, none is added.

## Users and scenarios

- The user edits `src/app.py`: `naming`, `naming-python`, `error-handling`, `error-handling-python`, `logging` and `logging-python` are loaded; the Go, shell and JavaScript parts are not.
- The user edits `tests/test_app.py`: `testing` and `testing-python` are added.
- The user edits `src/Greeter.php` or `src/lib.rs`: the same four topics load with their PHP or Rust part.
- The user works on a Moodle plugin (its own style, not PSR-12): the PHP rule says a style imposed by the project wins, so the rule does not fight the project.
- A contributor adds a rule file and forgets the Codex template: a test fails naming the file.
- The user runs `ai-rules update`: Antigravity gets the new files linked and the old ones refreshed; Claude Code sees them through the `rules/` directory link; Codex gets the regenerated flat file.

## Requirements

Layout

- **L1** Each of the four topics shall be a common file `rules/<topic>.md` plus one file `rules/<topic>-<language>.md` per language, with these languages:

  | Topic | Languages |
  |-------|-----------|
  | `naming` | `shell`, `python`, `js-ts`, `go`, `php`, `rust` |
  | `error-handling` | `shell`, `python`, `js-ts`, `go`, `php`, `rust` |
  | `testing` | `shell` (bats-core), `python`, `js-ts`, `go`, `php`, `rust` |
  | `logging` | `python`, `js-ts`, `php`, `rust` |

  That is 4 common and 22 language files; `rules/` goes from 14 to 36 files (28 after the first pull request, PHP and Rust add 8).
- **L2** A language file shall hold only the section of its language, with the heading `# <Topic>: <Language>` (for example `# Naming: Python`), so that the Antigravity description of each file is distinct, and shall declare the `paths:` of its language:

  | Language | `paths:` (naming, error-handling, logging) | `paths:` (testing) |
  |----------|-------------------------------------------|--------------------|
  | `shell` | `**/*.sh` | `**/*.bats` |
  | `python` | `**/*.py` | `**/test_*.py`, `tests/**/*.py` |
  | `js-ts` | `**/*.{js,ts,tsx}` | `**/*.test.{js,ts}` |
  | `go` | `**/*.go` | `**/*_test.go` |
  | `php` | `**/*.php` | `**/*Test.php`, `tests/**/*.php` |
  | `rust` | `**/*.rs` | `tests/**/*.rs`, `**/tests.rs` |

  Unit tests written inline in a Rust source (`#[cfg(test)]`) cannot be matched by a path: the Rust naming and error-handling rules load there, `testing-rust` does not.
- **L3** A common file shall keep the sections that are not about one language and shall declare as `paths:` the union of the `paths:` of its language files, so that it loads whenever one of them does. `testing` keeps its current `paths:` (`tests/**` and the test-file patterns) and adds those of the PHP and Rust files. The `logging` shell paragraph (two lines pointing to `rules/cli.md`) joins the common file. `logging` keeps `**/*.go` among its `paths:`, which it matched before although it has no Go section.
- **L4** The sections of shell, Python, JavaScript/TypeScript and Go shall move without losing or rewording an instruction: only the heading level and the per-language title change. Checked during the work by comparing the lines of the four old files with the lines of the new set (a throwaway script, not committed); every line of the old files appears in the new ones, except headings.

New content

- **L5** Each PHP and Rust file shall be at most 1 KB, written from the standards below, which are added to `docs/sources.md` with the version used, the date read and the status:
  - PHP: PSR-1 and the PER Coding Style, which extends and replaces PSR-12 (naming, layout), PSR-3 (logging), PHPUnit; exceptions as the error mechanism, typed, with the cause chained.
  - Rust: the naming conventions of the Rust API Guidelines (RFC 430), `Result` and `?` with `thiserror` for libraries and `anyhow` for applications, `tracing` (or `log`) for logging, `cargo test` with unit tests in the module and integration tests under `tests/`.
- **L6** `rules/naming-php.md` and `rules/error-handling-php.md` shall start with the line "A style imposed by the project (for example the Moodle coding style) wins over this file" and the other two PHP files shall not repeat it.

Agents

- **G1** The generated Antigravity rules need no code change: `ai-rules generate` writes one `ai-rules-<name>.md` per source, `ai-rules verify` checks each. After the split there are 36 scoped files; `always_on` stays the 5 core files.
- **G2** `agents/codex/AGENTS.src.md` shall import every file of `rules/`; a test shall fail when a `rules/*.md` file is not imported there, naming it. The flat file is regenerated; its size grows (estimated 58 to 59 KB, from the 3.8 KB of new content and about 0.2 KB of title and "Applies when" note per added file) and the Codex 32 KiB item deals with it.

Tests and documents

- **T1** `tests/test_scoped_rules_triggering.py` shall pin which rules a file loads, for `.sh`, `.py`, `test_*.py`, `.ts`, `.go`, `.php`, `*Test.php`, `.rs` and `tests/*.rs`, and bound the cost of reading a non-test `.py` file: the sum of `naming*`, `error-handling*` and `logging*` loaded stays within 8 KiB (about 6.9 KB expected, 10.1 KB today).
- **T2** `README.md` (structure, rule count, the list of rules), the references of `docs/` and `skills/` to `rules/<topic>.md` (still valid: the common file keeps its name), `CHANGELOG.md` (Changed and Added) and `TODO.md` shall be updated in the same commit as the split.
- **T3** After the change, the user measures with `/context` the rules loaded by reading one `.py` file and one `test_*.py` file, and the result goes to `docs/metrics/0.12.0.md`. The cost per rule file (the reminder that carries it) is not known today: if many small files cost more than the bytes saved, the result says so and the split is reconsidered.

## Acceptance scenarios

```
Given a session that reads src/app.py
Then the rules loaded are naming, naming-python, error-handling, error-handling-python, logging, logging-python
And their total is at most 8 KiB

Given a session that reads tests/test_app.py
Then testing and testing-python are loaded as well as the three topics above

Given a session that reads src/lib.rs
Then naming-rust, error-handling-rust and logging-rust are loaded with their common files
And naming-python is not

Given a session that reads scripts/run.sh
Then naming-shell and error-handling-shell are loaded, and logging is not

Given rules/naming-php.md exists and is not imported by agents/codex/AGENTS.src.md
When the tests run
Then the template test fails and names rules/naming-php.md

Given rules/naming-rust.md was changed and ai-rules generate was not run
When the user runs "ai-rules verify"
Then the command exits with code 1 and names agents/antigravity/rules/ai-rules-naming-rust.md
```

## Order of work

1. Tests first: the triggering matrix (T1) and the template completeness test (G2) fail, then each file is split with the line comparison (L4) until they pass; the existing integrity tests (`paths:` declared, 6 KB per file) keep running.
2. PHP and Rust files (L5, L6) and the `docs/sources.md` rows, after the split of the existing content so that the review of moved lines and the review of new text stay separate.
3. `ai-rules generate`, README, CHANGELOG, TODO.
4. T3 by the user, in a fresh session.

The split and the new content go in two commits on one branch; if the user prefers two pull requests, the split goes first.
