# Independent E pool-cost review

Closed with no blocker at source `b4491f11` / current tests `7f98cbf9`. Against preserved `b4979e7b`, independent byte comparison confirms exactly two name substitutions: the old `_pool_cost` definition and cap_candidate call become `pool_cost_per_unit_usd`. The whole original body, units, rounding, source freshness, fee clamping and thresholds are unchanged.

All original337 test lines and the narrow final fixture delta were read. Independent Fraction oracles exercise original MARKET versus LIMIT/side, inverse100USD face, native per-unit ceiling before USD and later q scaling, OKX CV, non-Binance model branch, fee/rebate, hostile Decimal, missing/future/stale mark/last and missing coin-index metadata. They do not use the production cost function as the expected-value oracle.

Actual first Windows run is retained as69 PASS/4 fixture FAIL across73 cases (72new+1existing). All4 failed during valid DTO construction before the accessor: last_price and its moment must appear together. The only test-function repair sets both fields None for actual missing-last, and removes the two impossible isolated-last-asof cases. Source remains byte-identical. The exact2 repaired missing-last cases then PASS; no broad rerun occurred.

Current inventory is70new+1existing. Independently reconciled latest-per-node Windows union has71 PASS:69 unchanged prior passes plus2 repaired cases, excluding precisely2 removed impossible DTO cases. This is not a single full final71 Windows run. Actual source origins, Python3.14.6, gate500 and six watched files stable are retained. Final changed-only Ruff/format/strictmypy2 passed; prior static and4fixture failures remain historical. Linux focused proof is pending.

No arithmetic/source-auth/completeR11/current cash-fence/runtime/LIVE permission is inferred from exposing E. No reviewer product import/test or source/test/Git/sync/router edit occurred.
