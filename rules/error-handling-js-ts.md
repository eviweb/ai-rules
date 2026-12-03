---
paths:
  - "**/*.{js,ts,tsx}"
---
# Error Handling: JavaScript / TypeScript

- Use typed errors — extend `Error` with a custom class for domain-specific failures:
  ```typescript
  class ConfigError extends Error {
    constructor(message: string) {
      super(message);
      this.name = "ConfigError";
    }
  }
  ```
- Always handle Promise rejections — never leave unhandled `.catch()` absent on async chains
- In async/await code, wrap at the boundary that owns the recovery decision:
  ```typescript
  try {
      await loadConfig(path);
  } catch (err) {
      if (err instanceof ConfigError) { /* handle */ }
      throw err; // re-throw unexpected errors
  }
  ```
- Never use `console.error` in library code — throw and let the caller decide
- Express API endpoints: always use an error-handling middleware as the last middleware; never send raw error objects to the client
