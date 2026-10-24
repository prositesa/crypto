# Phase 4 report: risk engine and public diagnostic commands

2026-10-24 checkpoint on PR #4. **Phase 4 acceptance remains OPEN.** This report records
implemented behavior and the remaining exit evidence; it is not a passed phase-gate record.

## Implemented scope

The pure `trader_domain.risk_*` kernels cover limit sets, instrument filters, statistics,
position and portfolio loss, sizing, leverage, liquidity, state transitions, reservations,
gate checks, independent approval verification and deterministic replay records. Venue and
aggregate scopes retain their own state. Reducing and protective actions retain their
separate safety path when entry inputs are unavailable.

`trader.risk.RiskEngine` supplies `evaluate`, `recheck`, `dry_run` and minimum-size
`feasibility`. The application serializes increasing decisions per book, writes the risk
record before returning, and owns reservation lifecycle transitions. `Portfolio.metrics`
uses the same repository. Phase 4 repositories, audit sinks and emergency journals are
memory implementations; durable restoration remains Phase 5 work.

`ctl risk check` builds the native Phase 3 public hub, virtual account, owned market sources
and R11 engine over one repository/clock bundle. A supplied static book is validated before
virtual genesis. The command calls `dry_run`; it returns no executable approval or
reservation. A stale instrument-listing publication triggers at most three fresh native
reads per segment, using the shared budget and original bootstrap deadline for retries.
Missing rows and persistent conflicts remain refusals; consumed publications are never
rebased or restamped.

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

## Ceiling guard split

Core works inside the minimum of the working limit, guard step and published ceiling,
with the guard fence and independently verified approval arithmetic. The configured fence
margin is 2%, facts maximum age 3000 ms and authority margin 2000 ms. P9
`test_p9_every_approval_lies_inside_the_guard_fence` and its binding controls already exist
with an independent Fraction oracle; this report does not replace them.

The safe box remains the authority for LIVE ceilings, facts and write enforcement.
The public command labels its pinned selection **"guard facts: OFFLINE (dry run)"**.
That offline copy grants no LIVE authority and writes no ceiling. Non-LIVE books use their
virtual guard facts; LIVE-source latches cannot be cleared through core's resume path.
SI1's saved guard implementation and frozen property test still require canonical adoption.

## Running the deliverable and its exit checks

From the project root, these public-data commands need no API key. Their actual user-run
results and measured request weight remain OPEN; a refusal is expected while required
production observations are missing.

```powershell
C:/Python314/python.exe -I scripts/linux_gate.py run -- python -m trader.admin.ctl risk limits
C:/Python314/python.exe -I scripts/linux_gate.py run -- python -m trader.admin.ctl risk check --intent tests/integration/risk/data/intent_btc_long.json
```

`check` accepts PAPER or SIMULATION, optional `--book`, `--limits`, `--equity` and `--wait-s`.
Explicit LIVE input is refused. Exit codes are 0 approved/clipped, 1 risk rejection, 3 only
unverifiable inputs, 2 usage and 4 not run.

Required R14 checks, **not yet completed**, are:

```powershell
C:/Python314/python.exe -I scripts/linux_gate.py gate --label P4-R14
C:/Python314/python.exe -I scripts/linux_gate.py arm64 --label P4-R14
C:/Python314/python.exe -I scripts/linux_gate.py pytest --leg B -- --hypothesis-profile=thorough --hypothesis-show-statistics tests/unit/risk/test_risk_math_properties.py tests/unit/risk/test_engine_limit_properties.py tests/unit/risk/test_engine_gate_properties.py
```

Statistics must prove 10,000 examples per property. The five MV properties now retain the
full thorough count; collected settings prove 2500 to 10000, while dev/ci/gate shares stay
unchanged. That metadata check executed no property examples. The exit evidence must cover
INV-02, INV-05, INV-06, INV-17 and GUARD-FENCE. Phase 4 exit-name metadata and the three
existing risk ARM64 spot paths are now registered. The AMD8 frozen guard path still waits
for SI1 adoption. Under the existing phase-gate API, `property_cases` is a boolean evidence
result: `true` requires statistics proving the numeric target 10,000; the integer 10000 is
not an accepted result value. That evidence remains UNVERIFIED, and no acceptance or user
approval rows have been written. H1-H4 and final verifier V also remain OPEN; V includes two
gates on the same tree, ARM64, the thorough run and its scope/report review.

## Evidence and open production observations

The R12 Linux union is **299 distinct passing cases**: the original 291 passes plus the
eight repaired/new cases on immutable `8b4fe8e755b6d104036a1b319c3979f3f7e39ca4`.
The original five failures remain saved. This focused union is not a whole R14 gate.
The production projection still reports three missing observations: rolling 24h quote
volume, last trade price, and an independent predicted/last-settled funding pair. The engine
refuses missing facts. Positive fixtures provide explicit measured observations; they are
not proof that these production sources exist or that the public command meets its
expected request weight below 40.

Reused design/evidence: `.cache/p4-design/PLAN.md` R14, amendments 8/FV and H5 handoffs;
`.cache/claude-85437152/slices.json` P4-24/P4-25/P4-26; saved
`batch2/P4-08-P9-guard-fence.json`; and
`.cache/continuation-20261024/linux-archives/R12-{FOCUSED,REPAIRED}/` manifests, logs and
results. R12 diagnostics and source pins remain under `continuation-20261024/r12-check/`.
These cache paths are mirrored evidence, not new tracked source. No prior passing campaign
is rerun for this documentation checkpoint.

## Phase 5 handoff

Reuse H5-01's domain types; bind H5-02's gate/recheck at dispatch and H5-03's reservation
lifecycle to execution and restart reconciliation. H5-04 supplies reconciled durable
accounts. H5-05 checks leverage/margin setting changes; H5-06 connects guard kill commands;
H5-07 verifies protection and exchange liquidation after fills. H5-08 provides durable
risk/audit storage and outage recovery, H5-09 signed bracket/fee reads, H5-10 audited runtime
limits/resume/LIVE authorization, and H5-12 dashboard metrics. R13's preflight leverage-cap
implementation is already present; H5-11 is the fallback only if R13 were skipped.
