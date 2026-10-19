# R10 scoped positive-fixture repair result, 2026-10-19

Same original main/chunk-B claim. Root explicitly corrected ownership to allow the
single instrument-age field in test_verify_independence.py, plus family_support.py.
No production code, limits, assertions, negative captured schedule, docs or memory were
changed. No sync/commit. test_verify_gates.py remained byte-identical.

## Changes and checks

- test_verify_independence._case has explicit synthetic instrument_max_age_ns120s,
  consistent with entry_case. Existing instrument fact times stay unchanged.
- family_case now supplies a synthetic matching REGULAR TradFi session covering injected
  now±one day, with an explicit fresh schedule read time. It is clearly marked as a
  synthetic positive control; captured-schedule negative tests replace it unchanged.
- fixture-baseline.json: verifier _case and TradFi family each have OPEN raw gates,
  APPROVED, approval present and independent_verify=True.
- Ruff check, Ruff format --check, strict mypy: PASS on both changed files. Separate
  static-checks.json and tool .txt outputs are preserved.
- Focused pytest:82 passed /5 failed, fixtures-focused.xml. Per-file: test_verify_gates
  45 passed; test_engine_family_gates27 passed/1 failed; test_verify_independence10 passed/
  4 failed. Summary and frozen input hashes: fixtures-focused-summary.json.

Commands:

```powershell
.venv/Scripts/python.exe -I -B .cache/p4-impl/R10/resume-20261019/fixture_baseline.py
.venv/Scripts/python.exe -I -B -m pytest -q tests/unit/risk/test_verify_independence.py tests/unit/risk/test_verify_gates.py tests/unit/risk/test_engine_family_gates.py --junitxml=.cache/p4-impl/R10/resume-20261019/fixtures-focused.xml
.venv/Scripts/python.exe -I -B -m ruff check tests/unit/risk/family_support.py tests/unit/risk/test_verify_independence.py
.venv/Scripts/python.exe -I -B -m ruff format --check tests/unit/risk/family_support.py tests/unit/risk/test_verify_independence.py
.venv/Scripts/python.exe -I -B -m mypy tests/unit/risk/family_support.py tests/unit/risk/test_verify_independence.py
```

Native Python3.14.6 focused evidence only; not the authoritative Docker gate or R10
acceptance. R8/R9 checks were not rerun.

## Remaining failures and precise next fixture work

remaining-fixture-diagnostic.json records actual independent-verifier failed checks from
runtime observation wrappers that returned every original value unchanged. No additional
fixture repair was applied.

1. test_management_checks_whole_held_risk_and_downward_brakes and
   test_management_risk_keeps_raw_declared_stop_after_tick_rounding both fail at
   risk_verify.py2081: `_known(answer.verdict.gates)`. `_management_case` creates its
   risk-increasing management verdict without a GateReport. Actual raw gates for those
   snapshots are open. Next: attach the actual recomputed evaluate_gates report when
   constructing that changed management verdict, rather than stamping an empty report.

2. test_live_consent_binds_ceiling_hash_instead_of_current_working_limits fails at
   risk_verify._guard286: origin.book is PAPER while intent.book is LIVE. Its unchanged
   origin.source is VIRTUAL_ACCOUNT. Raw evaluator correctly closes GUARD_UNAVAILABLE.
   Next: construct explicit synthetic LIVE guard producer/provenance facts for this LIVE
   fixture, including SBOX_CLIENT source, no virtual hash, SBOX_LAST canary source and
   current open raw gates; keep the consent ceiling-vs-working-limit assertions.

3. test_coin_wallet_k_consumes_account_headroom_without_reducing_trade_budget fails at
   risk_verify._guard_headrooms1773. Its added0.2BTC wallet makes K above$4,500 while the
   current atomic guard positive fixture describes a$10,000 account with daily step0.1
   and drawdown step0.15 (headrooms$1,000/$1,500). Increasing only total headroom to$10,000
   cannot make min(daily,drawdown,total) cover K. Next: choose a synthetic wallet exposure
   that still proves K exceeds the trade budget while fitting all real guard headrooms,
   and rebuild the virtual account's atomic facts/origin consistently with the changed
   account. Do not enlarge product limits or weaken this min-headroom check.

4. test_unknown_and_ambiguous_tradfi_sessions_are_closed[overlap] expects SESSION_CLOSED
   but receives CALC_FAILURE before the session gate: it supplies two same-start segments
   with the later end before the earlier end in tuple order, violating MarketFacts'
   required (start,end) chronological order during canonical revalidation. Next: keep a
   genuine ambiguous overlap while ordering the shorter-end segment first, so the
   snapshot is structurally valid and reaches the intended ambiguous-session gate.
   This file was outside the repair scope and was not edited. Do not change its expected
   refusal code to mask the wrong fixture.

Production debt from the pause (global P5 withdrawal and continuous known TradFi open
horizon in the independent verifier, retimed replay, remaining quality/source/hash and
mutation/full-gate work) remains separate and incomplete.

## Source hashes after scoped edits

| File | SHA256 |
| --- | --- |
| tests/unit/risk/family_support.py | 5d23f195dc3ac562d9c03fb2684b6a851982553b418ffaa6565763a8fe76dc46 |
| tests/unit/risk/test_verify_independence.py | a5244b53e81565fd3ee2af55208c09d95b1ed06594285cb17256390681982ed5 |
| tests/unit/risk/test_verify_gates.py (unchanged) | 2d29e3b6c0d5655f973d1f240ccdc2b976f5c55915527a12dc6e3d70c0218788 |
| tests/unit/risk/test_engine_family_gates.py (unchanged) | fd3e184cd5b96336ecea1eae31f9067126bb312c20a8997749379c5d18c8314f |
| src/trader_domain/risk_evaluate.py (unchanged) | 803bf18f98444bd8f080261a07064d8e2f8d9684d3cf7634503b9dab6b82d936 |
| src/trader_domain/risk_verify.py (unchanged) | 3d227559ab9a984ed9c1aa310b67824aef9af87f7f5a4d9e73934cb0997af616 |
