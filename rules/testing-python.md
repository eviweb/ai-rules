---
paths:
  - "**/test_*.py"
  - "tests/**/*.py"
---
# Testing: Python (pytest)

- One test file per module: `src/ai_rules/installer.py` → `tests/test_installer.py`
- Use `pytest.fixture` for setup; use `tmp_path` for temporary filesystem operations
- Parametrize repetitive cases with `@pytest.mark.parametrize`
- Mark slow or integration tests with `@pytest.mark.slow` and skip in fast runs
