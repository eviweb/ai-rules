# 0002 — `ai-rules finish` and `ai-rules release`

Status: approved 2026-11-30. 0.11.0 cycle, independent of roadmap phase 6. GitHub only.

## Problem and goal

The agent never commits, pushes or merges (`core/commits.md`): `ai-rules-finishing-a-branch` and `ai-rules-releasing` end with a block of about fifteen commands that the user pastes into a terminal. Pasted commands run on even when one of them fails without stopping the next. On 2026-11-30 a `git pull` did not update `main` (the SSH agent refused to sign), the tag was created on the previous `HEAD`, and release 0.10.0 was published on a commit whose `VERSION` was `0.10.0-dev`; the tag and the release had to be deleted and recreated. A printed `cat VERSION` in the block did not stop anything.

Goal: two commands that the user runs in place of the blocks. Each step checks the real result (the state of git and GitHub, not only an exit code), stops at the first discrepancy with a message saying what to do, and running the same command again resumes where it stopped.

## Users and scenarios

- The agent finishes a branch: it writes `.private/COMMIT_MESSAGE` and `.private/PR_BODY.md` and gives the user one line, `ai-rules finish <files…>`. The user reads the summary, confirms once, and the command commits, pushes, opens the pull request, waits for the checks, merges, updates the base and deletes the branch.
- The release pull request is merged: the agent has written `.private/TAGGING_MESSAGE` and `.private/RELEASE_MESSAGE`; the user runs `ai-rules release X.Y.Z`, which checks the merge commit, waits for CI on it, tags that commit, pushes the tag and publishes the release.
- A step fails (a push refused, a check red, the network down): the command stops and says why; once the cause is fixed, the user runs the same command again and the steps already done are recognized and skipped.
- The agent tries to run one of these commands itself: the pre-tool guard denies it.

## Requirements

Common

- **C1** The commands shall be `ai-rules finish` and `ai-rules release`, subcommands of the existing CLI, with its global options (`--verbose`, `--quiet`, `--debug`, `--no-color`, `--no-log`, `--log-dir`) and shell completion of their options.
- **C2** Before changing anything, each command shall check its preconditions; if one fails, it shall exit with code 2 and a message naming the failed check and the fix.
- **C3** Once the preconditions pass, each command shall print a summary (repository, remote, branch or version, the commit concerned, the selected files one per line, the title) and ask `Continue? [y/N]` once; any answer other than `y` or `yes` cancels with exit code 3 and no change. `--yes` skips the question. Without a terminal on stdin and without `--yes`, the command shall stop with exit code 2.
- **C4** `--dry-run` shall check the preconditions, print the summary and the steps it would run with their commands, and change nothing.
- **C5** Each step shall first check whether its result is already there; if so it shall report `done` and move on; if a different result is there (for example a tag on another commit), it shall stop without touching it.
- **C6** After running a step, the command shall check the result against git or the GitHub API; if the result is not the expected one, it shall stop with exit code 1, name the step and what was found, and say that running the same command again resumes from there.
- **C7** The commands shall never force anything: no `--force` push, no tag deletion or move, no `branch -D`, no history rewriting.
- **C8** The remote shall default to the upstream of the branch, or to the only remote of the repository; with several remotes and no upstream, the command shall ask for `--remote`. The base shall default to the default branch of the GitHub repository; `--base` overrides it.
- **C9** A precondition of both commands: `gh` is installed and authenticated for the host of the remote (only that host is checked). The GitHub repository is the one the remote URL names, passed to every `gh` call, so gh never has to choose among several remotes; a remote that is not an SSH or HTTPS URL falls back to gh's own choice.
- **C10** In a terminal, each step shall show a running indicator from its start, rewritten in place by its status in colour (`ok` green, `done` grey, `failed` red); a long step shall show its progress (the checks step: counts by outcome and elapsed time). Without a terminal, or with `--quiet`, the output shall be one plain line per outcome; with `--no-color` or `NO_COLOR`, no colour; the log file never holds escape codes.

`ai-rules finish [--branch <name>] [--base <branch>] [--remote <name>] [--modified-only] [--except <path>]… [--yes] [--dry-run] [<path>…]`

- **F1** The branch shall default to the current branch; it shall not be the base.
- **F1b** The files to commit shall be selected from the given paths, relative to the current directory: a file stands for itself, a directory (`.` included) for every changed, added, deleted or untracked file under it; files ignored by git are never selected. `--modified-only` shall keep only the files git already tracks (modified or deleted, no new file). `--except <path>`, repeatable, shall drop a file, or every file under a directory, from the selection.
- **F2** Preconditions: `.private/COMMIT_MESSAGE` and `.private/PR_BODY.md` exist and are not empty; no change is staged outside the selected files; when the branch has no commit to make yet, at least one path is given, each given path holds a change, and the selection is not empty.
- **F3** The pull request title shall be the first line of `.private/COMMIT_MESSAGE`; the body shall be `.private/PR_BODY.md` (the files stay the source of truth: an open pull request showing another title or body is overwritten); the merge subject shall be `Merge pull request from <owner>/<branch>` and the merge body the title.
- **F4** Steps, in order:
  1. **commit**: done when the selected files have no difference from `HEAD`, nothing is staged and the branch has commits not in the base; otherwise `git add -- <selected files>` (only those git can still add: a deletion already staged with `git rm` needs nothing, and there is no `git add` when none is left), then `git commit -s -F .private/COMMIT_MESSAGE`; checked: a new `HEAD`, the selected files clean.
  2. **push**: done when the remote branch is at `HEAD`; otherwise `git push -u <remote> <branch>`; checked: `git ls-remote` gives `HEAD`.
  3. **pull request**: done when the pull request from the branch is merged, or is open with the title and body of F3 (compared after turning `\r\n` into `\n` and trimming the ends); otherwise `gh pr create` when there is none, or `gh pr edit <number> --title <title> --body-file .private/PR_BODY.md` when an open one differs; checked: its head commit is `HEAD` and it shows that title and body. The summary and `--dry-run` say whether the pull request will be opened or updated.
  4. **checks**: wait until checks are registered (up to 60 seconds), then wait for them to finish; checked: all passed. No check after 60 seconds stops the command.
  5. **merge**: done when the pull request is merged; otherwise `gh pr merge --merge` with the subject and body of F3; checked: state `MERGED` and a merge commit.
  6. **update the base**: `git checkout <base>` and `git pull --ff-only <remote> <base>`; checked: the merge commit is in `HEAD` and `HEAD` equals the remote base.
  7. **delete the branch**: done when it is gone locally and on the remote; otherwise `git branch -d <branch>` and `git push <remote> --delete <branch>` for whichever still exists; checked: gone from both.
- **F5** At the end, the command shall print the pull request URL and the merge commit.
- **F6** When a step fails or the user interrupts the run, the command shall print the command that resumes it: `ai-rules finish --branch <branch>`, with `--base` and `--remote` when they were given, and the paths, `--modified-only` and `--except` as typed while the commit is not made yet.

`ai-rules release <X.Y.Z> [--commit <sha>] [--remote <name>] [--base <branch>] [--yes] [--dry-run]`

- **E1** The version shall match `X.Y.Z` (no `v` prefix, no suffix).
- **E2** The commit to tag shall default to the head of the remote base on GitHub; `--commit` overrides it.
- **E3** Preconditions: `.private/TAGGING_MESSAGE` and `.private/RELEASE_MESSAGE` exist and are not empty; the local `HEAD`, the local base and the remote base all equal the commit to tag (unless `--commit` names another commit); `VERSION` at that commit holds `X.Y.Z`; `CHANGELOG.md` at that commit has a `## [X.Y.Z]` heading.
- **E4** Steps, in order:
  1. **CI**: wait for the workflow runs of the commit to finish; checked: at least one run, all successful.
  2. **tag**: done when the local tag exists on the commit; stops if it exists on another commit; otherwise `git tag -s` (or `-a` when no signing key is configured) `X.Y.Z -F .private/TAGGING_MESSAGE <sha>`; checked: the tag points to the commit, and its signature verifies when signed.
  3. **push the tag**: done when the remote tag exists on the commit; stops if it exists on another commit; otherwise `git push <remote> X.Y.Z`; checked through the GitHub API: the remote tag points to the commit.
  4. **release**: done when the GitHub release exists for the tag; otherwise `gh release create X.Y.Z --title X.Y.Z --notes-file .private/RELEASE_MESSAGE --verify-tag --latest`; checked: the release is published (not a draft) on the tag.
- **E5** At the end, the command shall print the release URL, the tag and the commit.

Guard and skills

- **G1** The pre-tool guard shall deny `ai-rules finish` and `ai-rules release` run by the agent, including through a path, `uv run` or `bash -c`, with a reason saying that the user runs them, unless `--help`, `--dry-run` or `-n` is given as an option (a separate word, not the value of an option such as `--except`, not after `--`): those change nothing.
- **G2** `ai-rules-finishing-a-branch` shall prepare `.private/COMMIT_MESSAGE` and `.private/PR_BODY.md` and give the `ai-rules finish` line, keeping the manual command block for another forge or when `ai-rules` is not installed; `ai-rules-releasing` shall do the same with `ai-rules release` after the release pull request is merged.

## Acceptance criteria

```gherkin
Given a feature branch with changed files and both message files
When the user runs "ai-rules finish src/a.py tests/test_a.py" and answers "y"
Then the branch is committed, pushed, merged through a pull request with a merge commit,
  the base is at the merge commit locally and on the remote, and the branch is deleted on both

Given the push was refused on a first run
When the user runs the same command again
Then the commit step reports done and the push is attempted again

Given a pull request whose checks fail
When the user runs "ai-rules finish …"
Then the command stops at the checks step with exit code 1 and does not merge

Given the local main is behind the remote main
When the user runs "ai-rules release 0.11.0"
Then the command stops before any change with exit code 2, naming the two commits

Given VERSION at the commit holds "0.11.0-dev"
When the user runs "ai-rules release 0.11.0"
Then the command stops with exit code 2

Given the tag 0.11.0 exists on another commit
When the user runs "ai-rules release 0.11.0"
Then the command stops at the tag step and leaves the tag untouched

Given the user answers anything but "y" or "yes" to the confirmation
Then nothing changes and the exit code is 3

Given stdin is not a terminal and --yes is not given
Then the command stops with exit code 2

Given --dry-run
Then the summary and the commands are printed and nothing changes

When the agent runs "ai-rules finish a.py", "uv run ai-rules release 1.0.0" or "bash -c 'ai-rules finish'"
Then the guard denies the call
```

Each scenario becomes a test, against real git repositories with a bare remote and a stand-in `gh` on `PATH` that keeps the pull request, check, run, tag and release state of a fake GitHub repository.

## Quality requirements

- **Reliability**: no step is assumed; every step is checked against the state it should have produced (C6). A run interrupted at any point leaves a state the next run recognizes (C5).
- **Security**: nothing forced (C7); one explicit confirmation (C3); the agent cannot run the commands (G1); no token is read, written or logged by `ai-rules` (`gh` holds the authentication).
- **Testability**: the decisions (what is done, what to run next) are pure functions of a state read from git and `gh`; the commands are a thin layer that reads the state, runs one step, and reads it again.
- **Dependencies**: `git` and `gh` only, called as subprocesses; no new Python dependency.

## Non-goals

- Forgejo or any forge other than GitHub (not needed now).
- Squash or rebase merges: merge commit only (`core/git.md`).
- Opening the next `-dev` version after a release: an ordinary branch finished with `ai-rules finish`.
- Writing the messages: the agent prepares them with the skills, the user reviews them before running the command.
- A state file: the state is read from git and GitHub at each run, so a manual action between two runs cannot make it lie.

## Decisions taken

- A tag of the version already on another commit, locally or on GitHub, stops `release` in its preconditions (exit 2, nothing changed) rather than at the tag step (E4): same outcome, earlier. The resume line of `release` pins `--commit <sha>`, so a resumed release never moves to a newer head of the base (2026-12-01).
- `--help` and `--dry-run` allowed to the agent on 2026-11-30 (G1): they change nothing, and a dry run lets the agent check a branch before giving the user the command. Grouped short options (`-yn`) stay denied: the guard only recognizes the separate forms.
- Paths and `--modified-only`, `--except` added on 2026-11-30 after the first live run: listing twenty files by hand was the friction; no path at all stays an error, so a forgotten file is never committed without being asked for.

- Subcommands of `ai-rules` rather than scripts in the skill folders (2026-11-30): the skills exist only through `ai-rules install`, so the command is present wherever the skill is, including for Codex; the CLI brings completion, logging and the global options of `rules/cli.md`; the guard can match a fixed program name.
- One confirmation after the summary rather than one per publishing step (2026-11-30): the summary is where a wrong commit or version is caught; repeated questions get approved without being read.
- Two commands rather than one (2026-11-30): finishing a branch and publishing a release happen at different times, and a release goes through `finish` first.
