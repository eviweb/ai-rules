---
paths:
  - "**/*.bats"
---
# Testing: Shell (bats-core)

- One `.bats` file per script under test
- Use `setup()` and `teardown()` for test isolation
- Use `bats-support` and `bats-assert` for readable assertions:
  ```bash
  load 'bats-support/load'
  load 'bats-assert/load'

  @test "script exits 0 on success" {
    run ./my-script.sh
    assert_success
  }
  ```
