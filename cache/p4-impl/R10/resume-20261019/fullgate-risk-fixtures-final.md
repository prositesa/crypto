# Seven full-gate risk-fixture failures — repaired test freeze

Same claim, `/root/venues_review`,2026-10-19. Root authorized only these three test files after reviewing `fullgate-risk-fixture-diagnosis.md`. They are now frozen for independent review. No production predicate, policy, limit, quantity oracle, actual network/key/account, other test source, commit or sync changed.

| Test file | Final SHA256 |
|---|---|
| tests/unit/risk/test_engine_boundaries.py | 5d12803221f72482121bdf1bdc5e4d1cce72c03483d21639578e50d781f151d4 |
| tests/unit/risk/test_engine_execution_caps.py | dc0f05004ce87735a2ac17e2fe7a527d932cec261417156ef3eece3cafdc889f |
| tests/unit/risk/test_engine_gates.py | 0ece3adf50f8f5c65a7db5edd50160de24e11f64c6ae241ba8189bef217da18f |

Exact155-line three-file diff is retained in `fullgate-risk-fixtures.diff`.

- Depth boundary now uses the minimum of the two explicitly consumed age policies. Original−1/0/+1 offsets, `.750` positive quantities, exact negative reason and independent verification remain.
- LIVE capital-base fixtures now decode a distinct, explicitly synthetic safe-box wire response using the established sample/codec API. Flat10,000USD economics, unchanged steps/ceilings, consent/hash/time, SBOX_CLIENT origin without virtual identity, permissionOFF and fresh synthetic ACTIVE activation agree. The real raw gate report must have no codes before sizing. The original1/2.5/10 capital oracles and missing-reference exact CALC_FAILURE negative remain unchanged; none is hidden behind an unrelated source/activation failure. No PAPER guard was retagged as LIVE evidence.
- Missing external depth now requires the complete exact ordered pair MISSING_ORDER_BOOK and LIQUIDITY_UNKNOWN in both the raw gate report and public refusal. This keeps the independent M33 oracle: removing the quality fallback loses MISSING_ORDER_BOOK and cannot pass by returning only LIQUIDITY_UNKNOWN.

## Actual verification

One focused Linux run of the complete three files: **128 PASS in7.61s, zero failures/errors/skips**. Python3.14.8, original `/repo/src/trader_domain/risk_evaluate.py` import, immutable image `sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba`, no network/pull, canonical repository read-only, temporary container output only. All667 watched source/test/fixture file hashes were byte-identical before/after. A read of the resulting JUnit confirms all seven original failed case identities were actually present. The original full-gate RED receipt remains untouched.

Ruff check, Ruff format check and strict mypy all passed for these exact three file hashes. Evidence: `fullgate-risk-fixtures-statics.json`, `fullgate-risk-fixtures-linux.json` and `.xml`; exact bounded collector `run_fullgate_risk_fixtures_linux.py`. The existing256-case root contract receipt was not rerun. No mutation was executed here.

Root's independent read review, fresh final source/catalogue pins, authoritative whole R10 gate and actual mutation acceptance remain required. R10/R11 are **not accepted**; R11 product code remains unstarted and its partial design checkpoint stays paused.
