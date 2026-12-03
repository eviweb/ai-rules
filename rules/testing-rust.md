---
paths:
  - "tests/**/*.rs"
  - "**/tests.rs"
---
# Testing: Rust (cargo test)

- Unit tests sit in the module they test, in a `#[cfg(test)] mod tests` block; integration tests in `tests/`, one file per area, through the public API only
- Test names state the scenario and the outcome: `parses_empty_input_as_none`
- Return `Result<(), E>` from a test and use `?` instead of `unwrap()`
- Use `#[should_panic(expected = "...")]` only for panics that belong to the contract
- Table-driven cases: loop over `(input, want)` tuples and name the case in the assertion message
- Doc examples are tests too: run everything with `cargo test`
