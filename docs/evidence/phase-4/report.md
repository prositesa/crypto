# Phase 4 report: risk engine and public diagnostics

2026-10-24 verification checkpoint: repaired product source `6d8ed76a85e13ef929e2555a122c38b305b0094e`,
1279 pinned files, archive SHA256 `5c89faab9da2119df82fe499ca7c4b1e523ea04d7b76d9bd4228ce3fe84cc1b8`.
**Phase 4 remains OPEN at this draft checkpoint.** The final same-tree gate pair, thorough
statistics and formal acceptance publication are pending; no pending result is treated as GREEN.

## What is implemented

Pure kernels cover limits, inputs, statistics, portfolio loss, sizing, leverage, liquidity,
state, reservations and independent approval verification. Venue and aggregate state stay
separate; reductions retain their own path. `RiskEngine` supplies `evaluate`, `recheck`,
`dry_run` and minimum-size feasibility with serialized book admission and audited publication.
Its memory-backed risk-store composition does not prohibit existing durable virtual accounts.

KR12 adds typed Kraken collateral/FX facts and venue-scoped USD conversion. USDT haircut
quantities do not borrow FX factors. Stale FX tightens entry headroom; loss trips use the last
fresh price or par. Reference flow uses adverse valuation; trip NAV units use last-price
valuation, so stored trip-ledger R−E can change. Activation grants no state slot or trading
authority; missing accounts stay estimated, held faults stay held, and mail is an injected port.

`ctl risk check` composes the native public hub, virtual account, owned sources and R11 engine
over one repository/clock bundle, then calls `dry_run`, creating no executable approval or
reservation. Static books validate before genesis. Listing retries stay within the original
deadline/shared budget and publication fences. Missing corrected time remains a not-run
failure; a supported native invalidation now refreshes time through the native probe.
The read-only lifetime meter preserves quotas and counts uncertain sends, subtracting each
proved-never-sent refund once even after the rolling window expires.

## Limit label and shipped values

Registry label: **"proposed default, not financial advice, to be calibrated; SIMULATION and
PAPER only (RULES-PRECEDENCE resolved 2)"**. These are the current registry defaults, not a
new proposed change. `ctl risk limits` prints the complete effective set, its
`REGISTRY_DEFAULT` or `USER_SET` status and hash; a supplied limits file must pass type,
consistency and tighten-only checks. Values below come from
[`defaults.export.toml`](../../../config/settings/defaults.export.toml).

| Registry limit | Default |
|---|---|
| Per-trade / initial / probe risk | 0.5% / 0.25% / 0.1% |
| Kelly fraction | 0.25 |
| Position / underlying notional | 25% / 25% of equity |
| Gross / net exposure | 150% / 100% of equity |
| Open / cluster / sector risk | 1.5% / 1% / 0.75% |
| Portfolio CVaR / position stress / total stress | 4% / 3% / 12% |
| Margin / separate coin-collateral allowance | 60% / 100% |
| Global leverage / open positions | 5 / 6 |
| Daily loss / drawdown | 2% / 10%; drawdown action `FLATTEN` |
| Loss velocity / consecutive losses | 1.5% over 3600 s / 10 |
| Liquidation distance floors | buffer ratio 3; sigma multiple 4; fraction 8% |
| Volume / size share of volume / size share of depth | USD 5,000,000 / 0.1% / 10% |
| Listing cooldown / delivery exclusion / TradFi pre-close | 72 h / 172800 s / 1800 s |
| Margin type / virtual starting equity | `ISOLATED` / USD 10,000 |

Family order is crypto perpetual, quarterly delivery, TradFi perpetual, COIN-M perpetual,
COIN-M delivery. Their risk caps are 1.5%, 0.5%, 0.75%, 0.75%, 0.5%; leverage caps are
5, 5, 3, 3, 3; spread caps are 15, 25, 30, 20, 20 bps. This remains the existing five-family
scope; later FV expansion is outside this checkpoint.

## Ceiling authority and bounded proof

Core uses the minimum working limit, guard step and published ceiling, with independent
verification and the existing 2% fence, 3000 ms facts age and 2000 ms authority margin.
Guard dependency controls passed **174 native cases**. Actual literal INDEP02 omitted both
HUMAN checks, emitted quantity 15 and was caught by unchanged FakeGuard; baseline/restoration
passed. Preview facts remain **"OFFLINE (dry run)"**, conferring no LIVE authority.

The accepted **first1005** table preserves original snapshots and raw unsuccessful trials.
The final source review reconciles **1031 original obligations**: 1015 causally covered,
14 documented equivalences and two approved supersessions. Required M0-8 spellings and alias
links reduce to 984 distinct task-fault payloads; 20 new own faults and actual INDEP02 yield
1005 unique complete payloads. Equivalences, supersessions and rechecks add no kill credit.
All four CTX faults have actual accepted evidence; old hold prose is retained as history.
The lead accepted the earlier DDD-source obligation closure in receipt `96821046...`;
its H4 gate/full-acceptance and whole-phase flags remain false. The new repair delta requires
qualified source applicability and the final integrated review, with no new mutation credit.

KR12 passed **84 focused Linux cases**; all **14 original KR12 mutations** reached their
named causal assertions with exact restoration. R12's historical 299-case union and its
7-failure/2-pass public-boundary baseline remain saved; the boundary repair passed 13 native
cases. The final supported-clock invalidation controls passed **2 cases**; the lifetime
meter passed **16** (8 new, 8 affected). Earlier unsupported-clock failures remain recorded.
ARM64 passed **1102 cases on A70**; it remains historical source-bound evidence. Applicability
to the replay/R8/package repair delta is under review; this is not a fresh final-tree execution.

The A70 whole gate finished RED with 33429 passes and 22 failures per leg: five retained
failures and 17 new distinct failures. The scoped repairs now pass **76 native Linux cases**:
53 replay/schema/import controls, 18 R8/scanner/native-flow controls, four package/MANIFEST
controls and one catalog case. All 1279 source pins remained unchanged. The replay producer
now preserves both independently optional typed settlement-policy operands in V2; unsupported
configured V1 captures refuse explicitly, while literal legacy V1/V2 bytes remain exact.
R8 owns the pre-flow ledger update without changing working limits. The isolated catalog pass
does not resolve the old full-load cause; its dedicated retry-contract fixture is being separated
from end-to-end readiness, retaining the unpatched PAPER/SIM positive controls.

## Run commands and actual public result

Run from the project root; public diagnostics require no API key:

```powershell
C:/Python314/python.exe -I scripts/linux_gate.py run -- python -m trader.admin.ctl risk limits
C:/Python314/python.exe -I scripts/linux_gate.py run -- python -m trader.admin.ctl risk check --intent tests/integration/risk/data/intent_btc_long.json
C:/Python314/python.exe -I scripts/linux_gate.py gate --label P4-V1-FINAL
C:/Python314/python.exe -I scripts/linux_gate.py gate --label P4-V2-FINAL
C:/Python314/python.exe -I scripts/linux_gate.py arm64 --label P4-V-ARM
C:/Python314/python.exe -I scripts/linux_gate.py pytest --leg B -- --hypothesis-profile=thorough --hypothesis-show-statistics tests/unit/risk/test_risk_math_properties.py tests/unit/risk/test_engine_limit_properties.py tests/unit/risk/test_engine_gate_properties.py
```

`check` accepts PAPER/SIMULATION and optional `--book`, `--limits`, `--equity`, `--wait-s`;
LIVE is refused. Exits remain 0 approved/clipped, 1 rejection, 3 only unverifiable inputs,
2 usage and 4 not run. Actual `limits` exited 0. Earlier exit-4 runs, including A70's 119.4 s
run with weight UNKNOWN, remain unchanged; no exit was remapped.

The final unwrapped public run produced the native **REJECTED verdict, exit 1**, ASCII output
in **147.2 s**, with actual whole-run lifetime charged weight **56**, sampled after resource
teardown. The plan's below-40 engineering expectation was **not met**; this does not introduce
a new mandatory product threshold or alter quota, timeout, freshness or financial limits.
The native verdict includes stale-intent, calculation, liquidity and mapping refusals;
it is not an approval or a claim of production readiness.

Three production observations remain missing: rolling 24h quote volume, last trade price,
and an independent predicted/last-settled funding pair. The same run recorded four optional
read TIMEOUTs: `risk_listing`, `schedule`, `klines`, `depth`. Positive fixtures supply no
evidence that those missing production facts were obtained.

## Remaining formal exit evidence

The older DDD-source `P4-V2-FINAL` finished RED: leg B had 33439 passes and 22 failures,
including the same 17 new findings; leg A exited -9 without a report. Its measured maximum
RSS was about 4 GiB, but no memory-kill cause is proven. `P4-V1-FINAL` is still running and
is left to finish naturally, as the user requested. Neither job tests the new repaired source.
The A70 thorough process hit the unchanged 7200 s wall timeout and exited 3; no terminal
per-property statistics survived. Its progress dots earn no 10000-example credit.

V still requires two authoritative gates on one coherent accepted tree and actual statistics
for **40 current properties** (22 math, 12 limits, 6 gates), 10000 passing examples each.
The three earlier terminal R14 proofs may be reused only with exact source applicability.
Two new KR12 price grids had fewer than 10000 possible tuples; their claimed repair refines
price resolution within the same bounds and preserves every oracle. Remaining runs will save
actual statistics per completed case, using the existing timeout. The affected source/evidence
review is reopened by the real whole-gate findings. Final integrated closure, report and formal
phase-exit publication await all required results, including INV-02/05/06/17 and GUARD-FENCE.

The existing phase-exit API consumes five boolean results: `invariants_green`, `property_cases`,
`regression_green`, `docs_updated`, `user_approval`. Numeric 10000 is not a valid replacement
for `property_cases=true`; detailed statistics belong in its evidence envelope. Existing
recorded user authorization supports verified publication/merge and does not replace missing
gate evidence. The pure API writes no runtime database or LIVE unlock.

## Phase 5 handoff

Reuse H5-01 domain types; bind H5-02 gate/recheck at dispatch, H5-03 reservation lifecycle and
H5-04 reconciled durable accounts. H5-05 checks setting changes; H5-06 connects kill commands;
H5-07 verifies protection and exchange liquidation after fills. H5-08 supplies durable risk
storage/audit/outage recovery, preserving the later virtual-account durability amendment;
H5-09 signed reads, H5-10 audited runtime limits/resume/LIVE authorization and H5-12 dashboard
metrics remain explicit integration work. R13 already supplies the preflight leverage cap;
H5-11 is only its fallback. This is a handoff, not Phase 5 or LIVE acceptance.

Evidence indexes: `.cache/continuation-20261024/phase4-report-proposal/final-delivery-claims.json`,
`gate-closure-A70/checkpoint13/receipt.json`, and the pinned `P4-REPAIR13-6D8` native results.
One combined final batch closes delivery after the actual exit evidence is complete;
the cancelled per-slice review blocking is not reintroduced. No future safe-box publisher,
router deployment, LIVE runtime or Phase 5 acceptance is claimed.
