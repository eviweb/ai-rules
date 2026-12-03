---
paths:
  - "**/*Test.php"
  - "tests/**/*.php"
---
# Testing: PHP (PHPUnit)

- One test class per class under test, named `<Class>Test`, in `tests/` mirroring `src/`
- Test methods name the scenario and the expected outcome; use the `#[Test]` attribute or the `test` prefix, one style per project
- Use data providers (`#[DataProvider]`) for repetitive cases
- Isolate with `setUp()` and `tearDown()`; never share state between tests
- Use test doubles (`createMock`) at the boundaries, never for the class under test
