---
paths:
  - "**/*.sh"
---
# Error Handling: Shell

- `set -euo pipefail` catches most silent failures — always enable at the top of every script
- Wrap critical commands with explicit error messages:
  ```bash
  foo_output=$(some_command) || { echo "Error: some_command failed" >&2; exit 1; }
  ```
- Check for required commands before use:
  ```bash
  command -v jq >/dev/null 2>&1 || { echo "Error: jq is required (apt install jq)" >&2; exit 1; }
  ```
- Use `trap` to clean up on unexpected exit (see `rules/shell.md`)
