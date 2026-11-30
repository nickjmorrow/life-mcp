@SYSTEM.md

Before calling a change done, run `scripts/check` (ruff format and lint, then the server and Hue tests; CI runs the same script). `scripts/check --fast` is format and lint only; `ruff format .` and `ruff check --fix .` fix what they can. Rules: `ruff.toml`.
