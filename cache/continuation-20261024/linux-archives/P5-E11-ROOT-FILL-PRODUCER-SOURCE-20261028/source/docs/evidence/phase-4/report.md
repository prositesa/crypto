# Phase 4 report: risk engine and public diagnostics

2026-10-24 verified product and test source: `97e636807182ccfc19058232b848c98509e4faf6`,
1279 pinned files, archive SHA256 `6957b2f92d0960a31b8b7c155364e985c6fcc7364d8c865366160a7085d4e6b7`.
All 330 production files match repair checkpoint `6d8ed76a85e13ef929e2555a122c38b305b0094e`.
**Phase 4 is CLOSED: required native verification and final evidence review passed.**
Both authoritative gates and all 40 properties have terminal results. Metadata publication changes
only HANDOFF, the recorded later user decision and this report; production, tests, locks and gate
scripts remain the tested bytes. The actual passing pure phase-exit verdict is saved with the final acceptance evidence.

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
The original DDD-source receipts retain their historical flags. Final source applicability is
closed in `h4-execution/acceptance/source-bound-obligations-final-97e.json`, SHA256
`7a64518b99e48d14aadf35b97f63f62a1729914cb3883802af428122a4d96814`. It binds the accepted
payloads and unchanged oracles through the repair and property-grid delta, without a new campaign
or new execution/kill credit. Final combined evidence review precedes formal publication.

KR12 passed **84 focused Linux cases**; all **14 original KR12 mutations** reached their
named causal assertions with exact restoration. R12's historical 299-case union and its
7-failure/2-pass public-boundary baseline remain saved; the boundary repair passed 13 native
cases. The final supported-clock invalidation controls passed **2 cases**; the lifetime
meter passed **16** (8 new, 8 affected). Earlier unsupported-clock failures remain recorded.
ARM64 passed **1102 cases on A70**, with zero failures/skips. Independent source applicability
to 97e is closed in `final-integrated-batch-review/dddaf3b505/arm64-applicability-97e/review.json`,
SHA256 `5a239c4c84240fe2f470d50e5fc09c7007a9f2ae5aa5f46d2673a78b024c91c0`.
Twelve of its 13 selected test files are byte-identical; the remaining mathematical oracle and
physical bounds are unchanged, with a denser price grid. Selected consumers do not execute the
new replay, flow-delegator or meter paths. This reuses the actual A70 ARM evidence; it claims no
fresh ARM execution or current expanded-grid draws on ARM.

The A70 whole gate finished RED with 33429 passes and 22 failures per leg: five retained
failures and 17 new distinct failures. The scoped repairs now pass **76 native Linux cases**:
53 replay/schema/import controls, 18 R8/scanner/native-flow controls, four package/MANIFEST
controls and one catalog case. All 1279 source pins remained unchanged. The replay producer
now preserves both independently optional typed settlement-policy operands in V2; unsupported
configured V1 captures refuse explicitly, while literal legacy V1/V2 bytes remain exact.
R8 owns the pre-flow ledger update without changing working limits. The isolated catalog pass
does not prove the old full-load cause. Source 97e separates the direct native retry contract
from full-command readiness; its **7 native cases passed** in 27.02 s, including unchanged
PAPER/SIM positive commands and full-command refusals. The contract fixture has an explicit
10 s test window; product deadlines, retry budgets and freshness rules remain unchanged.

## Run commands and actual public result

These are the official command interfaces used from the committed archive; public diagnostics
require no API key. Reuse the saved results while the qualified source is unchanged.

```powershell
C:/Python314/python.exe -I scripts/linux_gate.py run -- python -m trader.admin.ctl risk limits
C:/Python314/python.exe -I scripts/linux_gate.py run -- python -m trader.admin.ctl risk check --intent tests/integration/risk/data/intent_btc_long.json
C:/Python314/python.exe -I scripts/linux_gate.py gate --label P4-CLOSE-V1
C:/Python314/python.exe -I scripts/linux_gate.py gate --label P4-CLOSE-V2
C:/Python314/python.exe -I scripts/linux_gate.py arm64 --label P4-V-ARM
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

## Terminal verification and formal exit

`P4-CLOSE-V1` and `P4-CLOSE-V2` both finished **GREEN / exit 0** on the same immutable 97e
archive, using the unchanged authoritative gate. Each run's A and B legs recorded **33493
passes, 5 known failures, 3 known collection entries and 115 known skips**. The expected ledger
matched exactly with no new findings; GREEN does not mean those historical debts disappeared.
Their raw wrapper logs have SHA256
`f5a687e0710bd6422819ed6aa5cd0a1f05b0041e04e3a791d2707bf3ea9d0a1c` and
`56b6f71b97352c9503b2b9f268ebf8eca802849ec15e6a4493684ca050591433`.
Both used Python 3.14.8 on Linux x86_64. All 1279 source pins remained unchanged. The native
inner summary honestly reports HEAD unknown because a Git archive contains no .git; the outer
committed manifest and file hashes bind the results to 97e.

All **40 current properties** have actual terminal statistics of **10000 passing, 0 failing
examples each**: 22 math, 12 limits and 6 gates. The 37 new per-property processes used the
official pytest-B interface with `--hypothesis-profile=thorough --hypothesis-show-statistics`
and one exact node per process, retaining the existing timeout and every raw result. Three
prior R14 terminal proofs are reused through exact source/helper/fixture qualification.
Invalid generated trials remain recorded and are not counted as passing examples. This is
400000 recorded passing examples across 40 properties, not 40 new executions on one tree.
The final map is `thorough-A70-diagnosis/thorough40-final-evidence.json`, SHA256
`2cafb852a5756aa98a5ba38eae93f69d740f89b8876670087435187a47ccf48f`.

The older DDD-source final jobs both finished naturally RED, as requested: V1 leg A and V2
leg B each had 33439 passes and 22 failures; their other legs exited -9 without reports.
Measured RSS near 4 GiB does not establish a kill cause. Those jobs tested the older source.
The older A70 thorough process timed out at its unchanged 7200 s wall limit and contributes
no numeric sampling credit. These failures remain preserved rather than relabelled GREEN.

The final evidence review covers the source-bound mutation dispositions, scoped repair proofs,
ARM applicability, gate pair, actual property statistics and the existing INV-02/05/06/17 and
GUARD-FENCE obligations. No passed campaign is repeated for this publication.

The existing pure `evaluate_phase_exit(4, results)` API consumes exactly five boolean results:
`invariants_green`, `property_cases`, `regression_green`, `docs_updated`, `user_approval`.
Detailed counts and raw pins belong in `.cache/continuation-20261024/phase4-acceptance-97e/`;
numeric 10000 is not substituted for a boolean. The final `phase-exit.json` records the actual
API verdict after the independent review and report update. Existing user authorization covers
verified closure/publication and agent merging. This API writes no runtime database and grants
no LIVE unlock; the existing later-phase Store/Sys ownership remains unchanged.

## Phase 5 handoff

Reuse H5-01 domain types; bind H5-02 gate/recheck at dispatch, H5-03 reservation lifecycle and
H5-04 reconciled durable accounts. H5-05 checks setting changes; H5-06 connects kill commands;
H5-07 verifies protection and exchange liquidation after fills. H5-08 supplies durable risk
storage/audit/outage recovery, preserving the later virtual-account durability amendment;
H5-09 signed reads, H5-10 audited runtime limits/resume/LIVE authorization and H5-12 dashboard
metrics remain explicit integration work. R13 already supplies the preflight leverage cap;
H5-11 is only its fallback. This is a handoff, not Phase 5 or LIVE acceptance.

Evidence root: `.cache/continuation-20261024/`; the accepted source remains in ordinary Git and
ignored evidence travels through `sync-state`. The final acceptance directory binds the pair,
40-property map, independent reviews, report and literal phase-exit verdict. Earlier scoped
proofs, unsuccessful trials and checkpoint13 remain preserved under their original labels.
No future safe-box publisher, router deployment, LIVE runtime or Phase 5 acceptance is claimed.
