---
paths:
  - "**/*.py"
---
# Logging: Python

- Use the standard `logging` module — never `print()`
- Configure via `logging.basicConfig()` or a `logging.config.dictConfig()` file
- Library code: attach a `NullHandler` only — never configure handlers in library code
  ```python
  import logging
  logging.getLogger(__name__).addHandler(logging.NullHandler())
  ```
- Application code: configure at entry point, propagate to all modules
