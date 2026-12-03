---
paths:
  - "**/*.test.{js,ts}"
---
# Testing: JavaScript / TypeScript (Jest / Vitest)

- One test file per module: `src/auth.ts` → `src/auth.test.ts` or `tests/auth.test.ts`
- Use `describe` blocks to group related tests; `it` / `test` for individual cases
- Use `beforeEach` / `afterEach` for setup/teardown — never `beforeAll` for mutable state
- Mock external modules at the module boundary, not deep inside implementation code
