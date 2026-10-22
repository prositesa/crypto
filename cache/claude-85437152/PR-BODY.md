Title: R11 batch 1: reservation lifecycle, virtual book, guard selection, H-5 authority

## What changed

Sub-tasks C2-C4 of the R11 completion plan (`.cache/p4-impl/R11/claude-completion-20261022/PLAN.md`), the chunk-B residual H-5, and three Phase 4 test debts. Each slice was written by one engineer, reviewed twice (plan conformance, test strength) and fixed.

- **C2 reservation lifecycle**: `apply_lifecycle` / `expire_due` on the stored ledger. L0 `revoke`: the plan's name `withdraw` is banned by the scope word list. An expiry tombstone may now precede the TTL, but never sits on a dispatched binding.
- **C3 virtual book (decision D3)**:
  - Ephemeral account reads are stamped with the owned exchange-corrected clock.
  - There is an optional static book.
  - Paper guard facts are re-derived from the root each commit replaces.
- **C4 guard selection**:
  - `select_guard` / `assemble_limits` by book.
  - A `StaticGuard` test double.
  - A pinned OFFLINE guard selection.
- **H-5**:
  - `AuthorityKind.LAB_ASSUMED_ARMED` is admissible only on BACKTEST/SIMULATION.
  - The verifier re-checks it independently.
  - R9/R10 goldens are unchanged.
- **New tests**:
  - AMD6 working-limits tripwire (`tests/architecture/test_working_limits_writers.py`).
  - `tests/unit/risk/test_determinism.py`.
  - AMD6 property in `test_engine_limit_properties.py` (still three property files).
- **Four existing ctl/risk tests** were adapted to D3 with equal-strength assertions, reviewed independently.

## Why

Phase 4 R11 (application layer `trader.risk`). These are the parts the RiskGate `evaluate`/`recheck` path (batch 2) needs.

## Verification

- Linux leg B (x86_64, Python 3.14.8) over `tests/unit/{risk,ctl,config}` and `tests/architecture`: 9,392 passed, with only failures already listed in `scripts/linux_ledger.json`.
- About 125 drafted mutants were each verified killed on scratch copies (`.cache/claude-85437152/batch1/mutations.json`).
- `ruff check .` and `ruff format --check .` are clean.
- Whole gate `P4-R11-B1` is running. Accept only if it is GREEN and ledger-exact.

## Known open items (batch 2)

- **F1**: the cash rule binds holds to one financial epoch, so a second entry on a fresh read is refused (pinned by a test).
- **D11**: LIVE family leverage = min(core, ceiling).
- **D12**: a ceiling above a core cap keeps the core cap.

Details are in `docs/HANDOFF.md` ("Now").

🤖 Generated with [Claude Code](https://claude.com/claude-code)
