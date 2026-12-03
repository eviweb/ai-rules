---
paths:
  - "**/*.php"
---
# Naming: PHP

A style imposed by the project (for example the Moodle coding style) wins over this file.

- `PascalCase` — classes, interfaces, traits, enums and enum cases
- `camelCase` — methods and properties (PSR-1)
- `UPPER_CASE` — class constants
- Variables and parameters: `camelCase` or `snake_case`, one per project, never mixed
- One class per file, named after the class (`UserRepository.php`); namespaces follow the directory tree (PSR-4)
- Boolean names read as a question: `isActive`, `hasAccess`
