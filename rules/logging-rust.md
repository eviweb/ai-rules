---
paths:
  - "**/*.rs"
---
# Logging: Rust

- Use the `tracing` crate (or `log` with a backend such as `env_logger`); never `println!` or `eprintln!` for application logs
- A library emits events and never installs a subscriber; the binary installs it once at startup
- Use structured fields, not formatted strings: `tracing::error!(path = %path, "cannot read config")`
- Set the level with `RUST_LOG` (`EnvFilter`)
- Record an error as a field (`error = %err`) instead of interpolating it
- Skip secrets in `#[instrument]` spans: `skip(password)`
