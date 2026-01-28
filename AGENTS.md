# Repository Guidelines

## Project Structure & Module Organization
- Repository root currently holds design and research docs (e.g., `DESIGN_CONSIDERATIONS.md`, `research.md`).
- Code is expected to live in domain packages such as `core/`, `data/`, `backtest/`, `cli/`, and `screener/`.
- Keep tests in `tests/` with fixtures under `tests/fixtures/`. Avoid placing synthetic data elsewhere.

## Build, Test, and Development Commands
- `make install` — install the workspace (Python 3.11) and UV-managed editable packages.
- `make lint` — run Ruff-based lint checks.
- `make format` — format targeted files (preferred over ad-hoc formatters).
- `make check-types` — run mypy across all `qx-*` packages.
- `make test` — run the full test suite.
- `pytest tests/path/to_file.py::test_case` or `pytest -k keyword` — run a focused test.
- `make test-daily-hmm` — daily HMM smoke check (SIP regression sanity).
- `python examples/daily_hmm_sip_example.py` — CLI pipeline smoke test.

## Coding Style & Naming Conventions
- Python 3.11; Ruff-managed style; deterministic edits.
- 100-character line limit; `snake_case` modules; `CapWords` classes.
- Explicit imports only; no wildcard imports. Use f-strings.
- Import order: standard library, third-party, local.
- Favor pure functions; annotate public APIs/configs with precise types.
- Validate inputs early; raise `ValueError`/`RuntimeError` with actionable messages.
- Avoid silent `except`; use existing logging utilities when context matters.

## Testing Guidelines
- Use `pytest`. Keep tests colocated in `tests/` and name them consistently (e.g., `test_*.py`).
- Prefer focused runs while iterating; use `make test` for full validation.

## Commit & Pull Request Guidelines
- No Git history is present in this checkout; follow team conventions.
- Use concise, imperative commit subjects and include context in the body when needed.
- PRs should describe intent, scope, and testing performed; include logs/metrics when changing trading logic.

## Agent-Specific Instructions
- Configuration-first: prefer toggles/YAML updates before touching strategy logic.
- Respect existing Makefile targets; avoid inventing ad-hoc scripts.
- Before large changes, review `.pre-commit-config.yaml` and run required hooks locally.
