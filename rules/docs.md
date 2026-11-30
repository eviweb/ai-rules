---
paths:
  - "README.md"
  - "CHANGELOG.md"
  - "TODO.md"
  - "VERSION"
  - "docs/**"
---
# Documentation

Keep all documentation up to date as the project evolves.

The files every project starts with (`README.md`, `CHANGELOG.md`, `VERSION`, `LICENSE.md`, `TODO.md`, `.private/`, `.gitignore`), the `TODO.md` structure, the community files and the first commit are set up with `ai-rules-starting-a-project`.

## Keep docs in sync with the code

Update documentation **in the same commit** as the code change that affects it — never defer doc updates to a separate pass:

| Change type | Documents to update |
|---|---|
| New feature or command | `README.md` (usage, examples), `CHANGELOG.md` (`[Unreleased]` → Added), `TODO.md` (mark done or add new tasks) |
| Behaviour change | `README.md` (affected sections), `CHANGELOG.md` (`[Unreleased]` → Changed) |
| Bug fix | `CHANGELOG.md` (`[Unreleased]` → Fixed) |
| Breaking change | `README.md` (migration notes), `CHANGELOG.md` (`[Unreleased]` → Changed or Removed; flag as breaking so release bumps MAJOR) |
| New environment variable or config key | `.env.example`, `README.md` (configuration section) |
| Dependency added or removed | `README.md` (requirements section if user-facing) |

Rules:
- A commit that adds or changes observable behaviour without updating `README.md` and `CHANGELOG.md` is incomplete
- `TODO.md` must reflect the current state of the work: mark tasks done as soon as they are, add new tasks as soon as they are identified
- Do not batch doc updates into a dedicated "docs" commit at the end of a session — keep them co-located with the code they describe

The application/script must read its version from the `VERSION` file, not from a hardcoded constant — unless the language or packaging toolchain imposes another single source (e.g. `__version__` consumed by the build backend). In that case document the exception in `README.md` and keep `VERSION` in sync at release.
