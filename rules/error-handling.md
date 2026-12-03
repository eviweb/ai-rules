---
paths:
  - "**/*.sh"
  - "**/*.py"
  - "**/*.{js,ts,tsx}"
  - "**/*.go"
  - "**/*.php"
  - "**/*.rs"
---
# Error Handling

The conventions of each language are in `rules/error-handling-<language>.md`.

## General principles

- Fail explicitly — never silently swallow errors
- Error messages go to `stderr`, never `stdout`
- Every error must include enough context to diagnose the cause without reading source code (what failed, why, what to do)
- Distinguish between user errors (wrong input → recoverable) and system errors (unexpected state → may require abort)

## Exit codes (shell / CLI)

Use consistent, documented exit codes:

| Code | Meaning |
|------|---------|
| `0` | Success |
| `1` | General error (unspecified) |
| `2` | Misuse — bad arguments, missing required input |
| `3`–`125` | Application-specific errors — document them in the script header or `--help` |
| `126` | Command found but not executable |
| `127` | Command not found |
| `128+N` | Terminated by signal N (e.g. `130` = SIGINT) |

Rules:
- Never use `exit 0` to mask a failure
- Avoid `|| true` unless the case is explicitly justified with a comment
- Define and document custom exit codes at the top of the script

## Error message format

Write messages that help the user act, not just observe:

```
Error: <what failed>: <reason>
```

Examples:
```
Error: config file not found: /home/user/.config/app/config.toml
Error: required dependency missing: jq (install with: apt install jq)
Error: invalid argument: --timeout must be a positive integer, got '-5'
```

Rules:
- Capitalise the first word, no trailing period
- Name the exact resource or value that caused the failure
- Include a remediation hint when the fix is known and unambiguous
- Never expose internal stack traces to end users — log them at DEBUG level
