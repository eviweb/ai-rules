---
paths:
  - "**/*.py"
---
# Error Handling: Python

- Use specific exception types — never `except Exception` or bare `except:` for flow control
- Catch exceptions at the boundary where you can add context, not deep inside library code:
  ```python
  try:
      config = load_config(path)
  except FileNotFoundError:
      raise SystemExit(f"Error: config file not found: {path}")
  ```
- Re-raise with context using `raise ... from`:
  ```python
  except OSError as exc:
      raise RuntimeError(f"Failed to write {path}") from exc
  ```
- Use `logging.exception()` to log the full traceback at ERROR level before exiting
- CLI entry points: catch top-level exceptions and exit with a clean message + non-zero code; never let a raw traceback reach the user
