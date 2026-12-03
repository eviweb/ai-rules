---
paths:
  - "**/*.{js,ts,tsx}"
---
# Naming: JavaScript / TypeScript

- `camelCase` — variables, functions, method names
- `PascalCase` — classes, React components, type aliases, interfaces
- `UPPER_CASE` — module-level constants and enum values
- `_leading_underscore` — discouraged; prefer explicit `private` in TypeScript
- Filenames: `kebab-case.ts` for modules and utilities (e.g. `auth-service.ts`), `PascalCase.tsx` for React components (e.g. `UserCard.tsx`)
- Boolean variables: prefix with `is`, `has`, `can`, `should` (e.g. `isLoading`, `hasError`)
- Event handlers: prefix with `on` or `handle` (e.g. `onSubmit`, `handleClick`)
