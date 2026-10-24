# Phase 4 report: risk engine and public diagnostics

2026-10-24 review checkpoint: integrated source `a70bb5ec662869300df12c7ccb26ac5d44cfc024`
(KR12 `0691ca070`, R12 boundary repair `709822d407`). **Phase 4 remains OPEN.** These are scoped implementation and evidence
checkpoints; acceptance must bind the final integrated source and its actual gate results.

## What is implemented

Pure risk kernels cover limits, inputs, statistics, portfolio loss, sizing, leverage,
liquidity, state, reservations and independent approval verification. Venue and aggregate
state stay separate; reductions retain their own path. `RiskEngine` supplies `evaluate`,
`recheck`, `dry_run` and minimum-size `feasibility`, with serialized book admission and
audited publication. Its risk-store/audit composition is memory-backed, without prohibiting
existing durable virtual-account infrastructure.

KR12 adds original Kraken component/FX facts and venue-scoped USD conversion. USDT haircut
quantities do not borrow FX factors. Stale FX tightens entry headroom; total-loss decisions
use the last fresh price or par. Reference flow uses adverse valuation; trip NAV units use
last-price valuation. Their neutrality laws differ: stored trip-ledger R−E can change.
Financial activation grants no state slot or trading authority. Missing accounts remain
estimated, held faults remain held, and fixed-template mail is an injected port.

`ctl risk check` composes the native public hub, virtual account, owned sources and R11 engine
over one repository/clock bundle, then calls `dry_run`, creating no executable approval or
reservation. Static books validate before genesis. Listing recovery allows three fresh reads
per segment within the original deadline/shared budget, never rebasing publications. Optional
read failures stay missing for native judgment; nontrading symbols skip depth. Unexpected
faults or missing required clock data remain not-run failures.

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

Core uses the minimum working limit, guard step and published ceiling, with the independent
approval verifier and a 2% fence, 3000 ms facts age and 2000 ms authority margin. Guard
dependency controls passed **174 native cases**. Literal INDEP02 omitted both HUMAN ceiling
checks, emitted quantity 15, and was caught by unchanged independent FakeGuard; baseline
and restored control passed. This grants no future safe-box publisher, router deployment
or LIVE runtime acceptance. Public preview guard facts remain labelled
**"OFFLINE (dry run)"** and confer no LIVE authority.

Accepted **first1005** retains distinct, scoped mutation proofs on recorded snapshots
(root receipt `08504c291856909b146217f0ed161202fc059021c637bf12c1deb097aebaad7f`).
Aliases/rechecks add no credit; raw errors and unsuccessful trials remain saved. Current-source
impact and H4 acceptance remain open. KR12's focused Linux run passed **84 cases**, all 1260
source files unchanged. All fourteen original KR12 mutations were caught at their real
assertions: 41 fresh processes, 137 case executions, zero errors/skips, exact source/private
restoration; each complete payload is distinct and adds no own-mutation extra credit.

R12's earlier **299-case union** is retained. The public-boundary baseline has **7 assertion
failures and 2 passes**; its repair passed **13 native cases**, with all 1275 files unchanged.
Existing property
and ARM evidence remains bounded to its source, including the earlier 10,000-example proofs.
Final-tree applicability must cover KR12's four appended properties.

## Run commands and open exit evidence

Run from the project root; these diagnostics use public data without an API key:

```powershell
C:/Python314/python.exe -I scripts/linux_gate.py run -- python -m trader.admin.ctl risk limits
C:/Python314/python.exe -I scripts/linux_gate.py run -- python -m trader.admin.ctl risk check --intent tests/integration/risk/data/intent_btc_long.json
C:/Python314/python.exe -I scripts/linux_gate.py gate --label P4-R14
C:/Python314/python.exe -I scripts/linux_gate.py arm64 --label P4-R14
C:/Python314/python.exe -I scripts/linux_gate.py pytest --leg B -- --hypothesis-profile=thorough --hypothesis-show-statistics tests/unit/risk/test_risk_math_properties.py tests/unit/risk/test_engine_limit_properties.py tests/unit/risk/test_engine_gate_properties.py
```

`check` accepts PAPER or SIMULATION and optional `--book`, `--limits`, `--equity`, `--wait-s`;
LIVE is refused. Exit codes remain 0 approved/clipped, 1 risk rejection, 3 only unverifiable
inputs, 2 usage, and 4 not run. Actual `limits` exited 0. The original public `check` exited 4
with `ValueError` and no verdict; a separate diagnostic encountered `MarketRestError` and
does not establish the first cause. The actual integrated public check also exited 4, with
no verdict/weight (119.4 s). One bounded diagnostic pinned this run to an unavailable native
corrected clock at `risk_wiring.py:202`, consumed by the history bootstrap. A legitimate
native refresh is being investigated; host-time fallback, age relaxation and exit remapping
remain forbidden. Current public completion and measured weight below 40 remain open.
Unprinted weight is UNKNOWN, not zero.
A rolling-window snapshot alone is not a cumulative-weight measurement.

Three production observations remain missing: rolling 24h quote volume, last trade price,
and an independent predicted/last-settled funding pair. Explicit positive fixtures do not
prove those sources exist. Final V still requires two gates on the same integrated tree,
ARM64, actual thorough statistics proving 10,000 examples per property, current scope/impact
review and a report consistent with the code. INV-02/05/06/17 and GUARD-FENCE need final
evidence. The phase-gate `property_cases` result is boolean evidence, not a truthy integer
10000. No current whole-gate GREEN or formal phase-closure record is asserted here.

## Phase 5 handoff

Reuse H5-01 domain types; bind H5-02 gate/recheck at dispatch, H5-03 reservation lifecycle and
H5-04 reconciled durable accounts. H5-05 checks setting changes; H5-06 connects kill commands;
H5-07 verifies protection and exchange liquidation after fills. H5-08 supplies durable risk
storage/audit/outage recovery, preserving the later virtual-account durability amendment;
H5-09 signed reads, H5-10 audited runtime limits/resume/LIVE authorization and H5-12 dashboard
metrics remain explicit integration work. R13 already supplies the preflight leverage cap;
H5-11 is only its fallback. This is a handoff, not Phase 5 or LIVE acceptance.

Evidence index: `.cache/continuation-20261024/phase4-report-proposal/root-current-claims.json`.
The user cancelled per-slice peer-review blocking (readme-answers, 2026-10-24); completed
reviews remain saved, and one final batch review must cover the integrated delivery before
merge. Plans, raw evidence and unsuccessful runs remain at their existing paths.
