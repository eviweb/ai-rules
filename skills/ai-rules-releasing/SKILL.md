---
name: ai-rules-releasing
description: "Use when preparing or publishing a release: decide the version from the changelog, release commit with VERSION and CHANGELOG, release and tag messages, tag, platform release with notes from the changelog, artifacts, then open the next -dev version."
---
# Releasing

A release turns `[Unreleased]` into a published version. Every step that publishes (commit, tag, push, platform release) is run or confirmed by the user; the agent prepares the files, the messages and the commands, and checks each result.

## 1. Decide the version

- Read `[Unreleased]` in `CHANGELOG.md` and propose the level (`rules/versioning.md`): any breaking change → MAJOR (before 1.0.0, MINOR), any addition → MINOR, fixes only → PATCH. Give the reason in one line and wait for the user's choice.
- Check that the tag does not exist yet (`git tag -l X.Y.Z`, and on the remote with `git ls-remote --tags <remote> X.Y.Z`).

## 2. Pre-release checklist

- All tests pass and CI is green on the commit the release starts from.
- `[Unreleased]` is complete and readable (`ai-rules-writing-documents`, changelog practices): breaking changes first with their migration step, no internal noise; add a short release summary under the version heading when the release has a theme or many entries.
- Review workflow permissions, action pins, and external downloads used in CI (see `rules/ci.md`).
- `README.md` matches the release (version-specific instructions, measured figures).

## 3. Release commit

- Strict profile: commit on a `release/X.Y.Z` branch and merge through a PR (see `core/git.md`). Light profile: the release commit may go directly on `main`.
- Set `VERSION` to the final `X.Y.Z` (dropping the `-dev` suffix) in the release commit only.
- Update `CHANGELOG.md`: rename `[Unreleased]` to `[X.Y.Z] - YYYY-MM-DD` and add a new empty `[Unreleased]` section; update the comparison links at the bottom if the file has them.
- Commit message: `chore(release): bump version to X.Y.Z`, written to `.private/COMMIT_MESSAGE`.
- Wait for explicit user validation before committing and tagging; give the command block (`ai-rules-finishing-a-branch`).

## 4. Release and tag messages

The agent writes both messages, from the sources it judges right (the `CHANGELOG.md` section, which [`scripts/extract-changelog.sh`](scripts/extract-changelog.sh) in this skill's folder extracts, the commits, the pull requests), and presents them to the user for review before any release action:

- `.private/RELEASE_MESSAGE`: the release notes, covering the summary of changes, breaking changes and migration steps (if any), notable fixes.
- `.private/TAGGING_MESSAGE`: the version and the release summary in a few lines.
- Both files are rewritten for every release (create if absent, overwrite if present): a file left from the previous release would be published.
- No attribution line in release and tag messages (see `core/commits.md`).

## 5. Tag and publish

- Tag format: `X.Y.Z` (no `v` prefix), must match the content of `VERSION`.
- Tag only the release commit once it is on `main` and CI is green on it (`core/git.md`), never in the same block as the merge: a `git pull` that fails without stopping the next commands leaves the tag on the previous commit.
- **On GitHub with `ai-rules` installed**: once the release pull request is merged, check with `ai-rules release X.Y.Z --dry-run`, then give the user, in a message of its own:

```bash
ai-rules release X.Y.Z
```

  It checks that `HEAD`, the local `main` and the remote `main` are one commit whose `VERSION` holds `X.Y.Z`, waits for its CI, tags that exact commit (signed when a signing key is configured) with `.private/TAGGING_MESSAGE`, pushes the tag, checks it through the GitHub API and publishes the release with `.private/RELEASE_MESSAGE` (`--verify-tag`). If it stops, fix the cause and give the `To resume:` line it printed.
- **Otherwise**, two blocks. First the check, which must print `OK`:

```bash
git checkout main
git pull <remote> main
sha=$(git rev-parse HEAD)
test "$sha" = "$(git ls-remote <remote> refs/heads/main | cut -f1)" && test "$(git show "$sha":VERSION)" = "X.Y.Z" && echo "OK: $sha"
```

  Then, only after `OK`, the tag on that SHA (annotated, signed when the user signs commits), pushed after user confirmation, and the platform release:

```bash
git tag -s X.Y.Z -F .private/TAGGING_MESSAGE <sha>    # -a instead of -s without a signing key
git push <remote> refs/tags/X.Y.Z
gh release create X.Y.Z --title "X.Y.Z" --notes-file .private/RELEASE_MESSAGE --verify-tag --latest
```

  Forgejo, with the `tea` CLI (https://gitea.com/gitea/tea), instead of `gh release create`:

```bash
tea releases create --tag X.Y.Z --title "X.Y.Z" --note "$(cat .private/RELEASE_MESSAGE)"
```

  Without `tea`, the REST endpoint is `POST https://<forgejo-host>/api/v1/repos/<owner>/<repo>/releases` with `tag_name`, `name`, `body`, `draft` and `prerelease`, and a token from the environment (`Authorization: token $FORGEJO_TOKEN`), never written in a file or a command line that gets saved.

## 6. Artifacts

- Package and attach release artifacts if applicable (e.g. `.tar.gz` archive), with their checksums.
- GitHub: add artifact paths as additional arguments to `gh release create`; after `ai-rules release`, attach them with `gh release upload X.Y.Z <files>`.
- Forgejo: use `tea releases assets create` or the API endpoint `POST /repos/{owner}/{repo}/releases/{id}/assets`.

## 7. Open the next version

In the first commit after the release, set `VERSION` to the next planned version with the `-dev` suffix (`X.Y.Z-dev`, `rules/versioning.md`), on its own branch in the strict profile, finished like any branch (`ai-rules-finishing-a-branch`, `ai-rules finish`). Then check that the release page, the tag and `VERSION` agree, and propose cleaning `.private/RELEASE_MESSAGE` and `.private/TAGGING_MESSAGE`.
