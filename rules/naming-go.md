---
paths:
  - "**/*.go"
---
# Naming: Go

- `camelCase` — unexported (private) identifiers: variables, functions, methods, fields
- `PascalCase` — exported (public) identifiers: functions, types, methods, constants
- `UPPER_CASE` — avoid; Go idiom is `PascalCase` even for constants (e.g. `MaxRetries`)
- Short names for short-lived variables: `i`, `n`, `err`, `ok`, `v`, `k` are idiomatic
- Receiver names: short, consistent abbreviation of the type (e.g. `c` for `Client`, `s` for `Server`)
- Interface names: single-method interfaces use the method name + `-er` suffix (e.g. `Reader`, `Stringer`)
- Filenames: `snake_case.go` (e.g. `http_client.go`); test files: `snake_case_test.go`
- Packages: short, lowercase, single word — no underscores, no camelCase (e.g. `httputil`, `auth`)
- Avoid stutter: don't repeat the package name in exported identifiers (e.g. prefer `http.Client` over `http.HttpClient`)
