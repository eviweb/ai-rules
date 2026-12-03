---
paths:
  - "**/*.{js,ts,tsx}"
---
# Logging: Node.js / TypeScript

- Use a structured logger (e.g. `pino`, `winston`) — never `console.log()` in production code
- Configure log level via `LOG_LEVEL` env var
