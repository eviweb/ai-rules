---
paths:
  - "**/*.go"
---
# Error Handling: Go

- Return errors explicitly — never panic for expected failure conditions
- Wrap errors with context at each layer using `fmt.Errorf("doing X: %w", err)`:
  ```go
  if err := db.Connect(dsn); err != nil {
      return fmt.Errorf("connecting to database: %w", err)
  }
  ```
- Use `errors.Is` / `errors.As` for sentinel checks — never compare error strings
- Panic only for truly unrecoverable programmer errors (invariant violations), not for runtime conditions
- At the top level (main), log the error and exit with a non-zero code:
  ```go
  if err := run(); err != nil {
      log.Fatalf("Error: %v", err)
  }
  ```
