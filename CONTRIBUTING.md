# Contributing to propguard

Thanks for helping traders keep their accounts alive. Small, focused pull requests are merged fastest.

## Setup (2 minutes)

```bash
git clone https://github.com/bryancito1090/propguard.git
cd propguard
python -m venv .venv && . .venv/bin/activate
pip install -e ".[mcp]"
python -m unittest discover -s tests -v
```

No other tools are required. CI runs the same command on Python 3.11, 3.12 and 3.13.

## Add a prop-firm preset (the easiest first contribution)

1. Copy `src/propguard/presets/ftmo_2step.toml` to `src/propguard/presets/<firm>_<program>.toml` (lowercase, underscores).
2. Set the **firm rules** from the firm's official rules page: `daily_loss_limit`, `max_loss_limit`, `max_loss_mode` (`static` or `trailing`) and `day_reset_timezone`.
3. Keep the conservative defaults below the comment unless the firm requires something stricter.
4. At the top of the file, add a comment with the **official source URL** and the date you checked it.
5. Update the expected list in `tests/test_presets.py::test_bundled_presets_are_listed_and_load` and add one test asserting your firm limits.
6. Open a pull request. Presets without an official source will not be merged: wrong limits are worse than no preset.

Numbers in presets are strings (`"0.05"`), never floats, so they stay exact.

## Code changes

- The engine is pure: no I/O, no clock (the caller passes `at`), `Decimal` only. Keep it that way.
- Every new rule needs a reason code, a test that triggers **only** that reason, an entry in the README table and an explanation in `REASONS` in `mcp_server.py`.
- Malformed input raises `ValueError`; a valid input that breaks a rule returns a rejection.
- Do not add runtime dependencies to the core. Optional integrations go behind an extra, like `[mcp]`.

## What we will not merge

- Anything that sends orders by default, or tools in the MCP server that place trades.
- Claims of profitability or strategy signals. propguard checks risk; it does not pick trades.

## Commit style

[Conventional Commits](https://www.conventionalcommits.org/): `feat: ...`, `fix: ...`, `docs: ...`, `test: ...`.
