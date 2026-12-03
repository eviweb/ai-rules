---
paths:
  - "**/*.php"
---
# Error Handling: PHP

A style imposed by the project (for example the Moodle coding style) wins over this file.

- Throw exceptions for failures; do not return `false` or `null` to signal an error where an exception fits
- Throw specific classes (extending `\RuntimeException` or `\LogicException`), never a bare `\Exception`
- Chain the cause with the `previous` argument:
  ```php
  throw new ConfigException("Cannot read $path", 0, $e);
  ```
- Catch at the boundary that can add context or recover; never an empty `catch`
- Do not use the `@` suppression operator
- Entry points: catch what escapes, print a short message to stderr and exit non-zero; never show a stack trace to end users
