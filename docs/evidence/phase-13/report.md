# Phase 13 PAPER closure

Status: OPEN. Owner: Root Codex e4de / win-naji, successor on `claude/p13-lane`.
Native target: `test`, shared with Phase 6, one official job at a time after Linux x86.
Authority: P13-CONTINUE-TEST-20261202, PHASE-EXIT-DEPENDENCY-ONLY-20261202,
the closing SIMPLIFY-P12-P13 amendment in canonical `.cache/p12-design/PLAN.md`,
and its later amendments. Closed Phase 5 satisfies the formal dependency.

## Proven source and existing evidence

- Preserved lane `cae1880dc88d8364bbc3d939c8c3229db458ed32` contains twelve
  pure domain kernels and direct tests. Existing PRE-lane-p13-A/B receipts
  identify that source and tree `966040fcf`; each records GREEN 2824.
  ROUTER-lane-p13-B records 2824 but is explicitly DIAGNOSTIC_NOT_QUALIFYING.
  These receipts do not qualify the amended runtime or the current carrier.
- Saved r6 successors were composed by ordinary merge: ladder `f265acf32a`
  (including failsafe r4d/r5a), thinning `b8f5b2769c`, feed `674975c6ad`,
  gate/evidence `b3730ce074`. Their source and review fixes are reused;
  their Linux checks and remaining review findings are not recorded as GREEN.
- Current main is composed before current qualification. No phase GREEN,
  native runtime acceptance, release or deployment is claimed here.

## Measured first gap

The original adapter still enforces `fill_model_version=1`, zero impact and
unit queue factor in `adapters/paper/settings.py`; its genesis and transitions
also carry v1. VenueCore has no aggTrade queue-ahead input or FillAudit state.
The saved P13 kernels alone cannot change actual PAPER execution. Extend
PaperVenue/PaperMarket/VenueCore in place; preserve their existing financial
checks, original clock domains, consumed book liquidity and durable commit
before response. Do not construct a second broker, ledger or event hub.

## Remaining work and exit evidence

This is the single remaining-work list. Each row remains OPEN until its actual
producer, test, exact source and accepted evidence are linked here.

| Scope | Required remaining result |
|---|---|
| BT17 latency/feed | Measure original RestRttWindow cold/reused connection coverage on native test under recorded load; reuse LagMonitor; add only measured missing SafeBox hop. Consume OP4 original-coordinate public trade events/continuity and WatchControl pin/unpin with cap 50. |
| BT18 FM2 | Original PaperVenue v2 BASE/STRESS, T2 queue and FillAudit with real partial-fill/cancel behavior; funding uses existing VenueCore; one STRESS adverse-funding case. |
| BT18 durability/parity | Persist new profile/queue/audit fields through the original snapshot/codec/recovery; one restart case, recorded-stream parity with LabVenue faults off, and runtime transport-spy session. Reuse unaffected P5 recovery evidence. |
| Outage reconstruction | Catch up/reconstruct on the same PaperVenue. Never clear INCOMPLETE without complete proved replay; unknown/incomplete stays ineligible for learning and promotion. |
| BT19 calibration | Residuals and haircut consume reconciled genuine outcomes. Cost lowering uses LE6/L8; no duplicate lowering keys or execution engine. Calibration figures are informational, with no readiness/soak lock. |
| BT20 / LE9 | One shadow implementation, FM2 STRESS on both sides, forward-only collection, original twin identity, measured native primitive/CPU budget and scheduling. Public market and simulated account only; no private account/order/order-test/listenKey requests. |
| BT21 evidence | Read view over LE4 PAPER learn_obs with LE1 n_eff/e-process; no separate episode table. Per-version OBSERVE/PAPER/SHADOW evidence before the first real-money order. |
| Capital ladder | Automatic 10/25/50/100 percent runtime/journal state, entry 1000 USD and exit 950 USD band, immediate step-down, drawdown restart at 10 percent, AI tighten-only. Coordinate actual P6 Risk/Store owner integration. |
| BT22 session | One short virtual-clock session covering each new path: BASE/STRESS fills, queue, adverse funding boundary, shadow thinning, calibration update, restart/gap replay. Prove native start -> PAPER order -> durable result -> restart/recovery. |
| Protection/spy | Zero prohibited transport requests; SHADOW with a real position permits only protection/reduction. Preserve money/risk/kill/freshness/slippage/deadline/concurrency/isolation safety. |
| Exit registry/report | Register only current approved exit names through their owner; no seven-day soak/readiness gate; do not convert empty/unknown values to passes. Pump report consumes P10 records when delivered. |
| External components | Close every allocated phase/project comparison or licensed adoption row, preserving the approved default REFERENCE_ONLY and any measured-gap-only adoption. No silent NOT_SELECTED decision. |
| Qualification | Full pre-gate, affected Linux B and required encoding/file-I/O A, relevant safety, required mutations once per changed subject; one initial whole x86/native final train, then impact-based repairs with explicit old/new association. |
| Closure | One integrated independent source/evidence review, exact-head PR merge/tree verification, applicable authorized release/deploy, sync and owned cleanup. LIVE and RouterOS remain user acts. |

The current exit facts are `paper_non_get_requests=0`,
`shadow_order_creating_requests=0`, `paper_to_account_paths=0`,
`twin_collisions=0` (existing evidence), `gap_replay_goldens_green` (existing
evidence), `calibration_labels_present` and `void_soak_absent`. The same spy
session supplies `shadow_non_allowlisted_requests=0`; the real-position
SHADOW protection/reduction witness is still required. COMMON checks and
applicable mutation survivors remain obligations. `readiness_computed` is retired.

External-project comparisons are OPEN until concrete comparison findings and
source/control identities are linked. No project is claimed adopted by a plan:

| Project | Phase 13 allocation / remaining comparison |
|---|---|
| Cryptofeed | REFERENCE_ONLY: compare original public-feed chronology, continuity and gap handling for BT17. |
| CCXT | REFERENCE_ONLY: compare PAPER exchange/product/precision/partial-fill assumptions with the original venue contracts. |
| Freqtrade | REFERENCE_ONLY: compare BT17-22 execution, fees and timing assumptions against original PAPER controls. |
| Hummingbot | REFERENCE_ONLY: compare maker/taker, queue uncertainty, partial/cancel latency, stale feeds, inventory and restart. |
| Jesse | REFERENCE_ONLY: compare reconciled PAPER/offline reporting for BT19/21-22 without a second executor. |
| NautilusTrader | BT17-22 comparison allocation; apply the approved closing disposition only with its actual rationale/comparison. No native engine adoption. |
| QuantStats | Report comparison at BT21-22; adoption only for a measured gap. |

TA-Lib's test-only indicator oracle and the detailed DuckDB, TradingAgents and
AI Hedge Fund research-input tasks belong to P12's allocation. Preserve that
phase's evidence and the closing amendment; do not invent P13 runtime imports
or duplicate its tests to fill this ledger.

## Ownership and integration

P13 owns its domain leaves/direct tests, the in-place paper adapter/VenueCore
FM2 package and this evidence. P6 keeps Store, Risk, service composition,
runner, configuration and existing financial test hunks. P12 keeps lab
fill/latency/cost/result-record contracts. OP4 uses its existing planned event
paths; a missing producer is an integration dependency, not authority to add
a parallel event stream. Frozen qualifying source remains immutable until terminal.
