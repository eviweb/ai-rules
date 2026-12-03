---
paths:
  - "**/*.php"
---
# Logging: PHP

- Log through a PSR-3 `LoggerInterface` (Monolog is the usual implementation); never `echo`, `print_r()` or `error_log()` for application logs
- Inject the logger; do not build it inside a class
- Keep the message constant and put the data in the context array: `$logger->error('Cannot read config', ['path' => $path])`
- Pass an exception under the `exception` context key
