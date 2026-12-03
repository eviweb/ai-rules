---
paths:
  - "**/*.rs"
---
# Naming: Rust

Follow RFC 430 (Rust API Guidelines):
- `UpperCamelCase` — types, traits, enum variants
- `snake_case` — functions, methods, variables, modules, crate and file names (`http_client.rs`)
- `SCREAMING_SNAKE_CASE` — constants and statics
- Lifetimes short and lowercase (`'a`), type parameters short and uppercase (`T`, `E`)
- An acronym counts as one word: `Uuid`, not `UUID`
- Conversions: `as_` (cheap, borrowed), `to_` (costly), `into_` (consumes); a getter has no `get_` prefix (`name()`)
