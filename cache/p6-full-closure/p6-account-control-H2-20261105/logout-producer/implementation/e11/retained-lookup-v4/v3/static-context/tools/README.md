# tools/

Probe runners and document checks (ARCHITECTURE.md section 6 repository layout). Empty in
Step 1b: the first probe runners arrive with Phase 2 (BX-PROBE-01 and the transport contract
suite). Project tooling that exists now lives in `scripts/` (`lock.py`, `vp08_import_check.py`).

Rules for anything placed here: no network client for Binance or AI providers outside the
phase that owns it, no credentials, explicit `encoding="utf-8"`, and a ruff and mypy clean tree.
