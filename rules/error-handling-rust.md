---
paths:
  - "**/*.rs"
---
# Error Handling: Rust

- Return `Result`; use `panic!`, `unwrap()` and `expect()` only for a broken invariant, with a message saying which one
- Propagate with `?`, adding context at each layer
- Libraries: a typed error enum derived with `thiserror`, keeping the source error (`#[from]` or `#[source]`)
- Applications: `anyhow::Result` with `.context("doing X")`
- Never compare error strings; match on the variant
- `main` returns a `Result` or prints `Error: ...` to stderr and exits non-zero; no panic message reaches the user
