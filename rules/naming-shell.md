---
paths:
  - "**/*.sh"
---
# Naming: Shell scripts

- `UPPER_CASE` — constants, global variables, environment variables
- `lower_case` — local variables inside functions
- `_leading_underscore` — internal/private functions not meant to be called directly
- `lower_case` — public functions (descriptive verb-noun, e.g. `parse_arguments`, `check_dependencies`)
- Avoid abbreviations unless universally understood (e.g. `dir`, `tmp`, `cmd`)
