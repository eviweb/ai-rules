---
paths:
  - "**/*_test.go"
---
# Testing: Go

- Test files alongside source: `config.go` → `config_test.go`
- Use table-driven tests for multiple input/output combinations:
  ```go
  tests := []struct {
      name  string
      input string
      want  string
  }{
      {"empty input", "", ""},
      {"valid value", "foo", "foo"},
  }
  for _, tt := range tests {
      t.Run(tt.name, func(t *testing.T) {
          got := process(tt.input)
          if got != tt.want {
              t.Errorf("got %q, want %q", got, tt.want)
          }
      })
  }
  ```
- Use `t.Helper()` in helper functions to get accurate failure line numbers
- Prefer `testify/assert` over raw `t.Error` for readability
