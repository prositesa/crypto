LATEST LAPTOP UPDATE 2026-10-19: R9 COMPLETE at0e51dc8c. Full Docker P4-R9/run-0002 GREEN21636passes/leg; Linux142 run-0002 reviewed130 genuine assertion kills+12 mathematically equivalent/no kill credit, root acceptance PASS. All earlier RED/INFRA/native selector-gap receipts preserved. NEXT ACTIVE R10 in SAME claim/checkout/shared memory; read HANDOFF and .cache/p4-impl/R10 maps. Do not reapply historical R9.patch or rerun completed R8/R9. Router deployments held until user confirms home connection. Older preparation below is historical.

LAPTOP UPDATE 2026-10-19: native Docker P4-R8/run-0003 is GREEN at 0399298c, 21172 passed per leg, ledger-exact. The historical cloud-incomplete and NOT-started preparation below is superseded. R9 partial code already exists in .cache/reconciliation/pending/R9.patch; status.json says PARTIAL_UNREVIEWED_DO_NOT_AUTO_APPLY. Review that patch and its overlap against current main before applying or implementing anything. Reuse completed R8/SI0 evidence. Integration/coverage debt is recorded in R8/verification.json and HANDOFF.

USER OVERRIDE 2026-10-19: R8 full gate remains incomplete on cloud overlay; user explicitly says leave disk to laptop/router and continue R9. The older GREEN preconditions below are superseded for this continuation. Same claim/files/memory.

# R9 continuation preparation — SAME P4 chunk-B task, 2026-10-19

Read-only preparation while R8 cloud gate run-0003 is running. R9 implementation has NOT
started. No new task, branch, checkout, tracked source/test or memory was created. Continue
only after the lead accepts R8 GREEN, using the existing claim, main tree and shared memory.

## Authoritative scope and order

Read `.cache/p4-design/PLAN.md` R9 (948-1041), architecture section2, and amendments1-9
(1526 onward). Amendments8 and9 override the original R9 wording. In particular:

- Public functions: `classify_effect`, `derive_inputs`, `decide`, `evaluate`,
  `reduce_only_valid`, `check_setting_change` in new `risk_evaluate.py`; independently
  implemented `verify_approval` in new `risk_verify.py`. The verifier may import types,
  never engine calculation helpers; pin that separation with the planned static test.
- Stage A turns closed bars into deterministic quantised `DerivedInputs` and a scenario-set
  hash; Stage B decides from explicit inputs. Preserve replay, canonical hashes, stable cap
  ties/catalogue ordering and exact money rounding. No clock read, I/O or configuration read
  in L0; unknown required data never becomes an assumed good value.
- Classify the reduction branch FIRST. REDUCE/CLOSE, tighter protection and CANCEL_ENTRY
  read only their position/reduce-only facts. Only REDUCE_ONLY_REQUIRED may reject them;
  missing market/stats/guard, every trip, audit failure and authority absence cannot block
  protection. Wider protection and every REPLACE_ENTRY take the full entry path.
- Entry steps: collect all technical/state/gate failures in catalogue order; require
  statistics for the candidate and book; stop sanity; convert notional request through
  loss-per-unit; apply Kelly, downward multipliers and reentry cap; size on paying venue
  E_base; intersect every cap net of reservations; choose feasible leverage; round down;
  independently verify; then construct APPROVED/APPROVED_CLIPPED or reject CALC_FAILURE.
  R9's gate seam uses explicitly open test gates; R10 implements the full entry gates.
- Caps include existing R7 position/underlying/family/gross/net/open-risk/cluster/sector/
  stress/margin/pool/count, CVaR bisection, exchange maxima/minima/brackets, stage allocation,
  volume/depth/price-impact caps, and Amendment8 guard caps. The MANUAL distinction is
  `TradeIntent.origin`, not a new RiskBook; it skips only brain authority.

## Amendment8 fence and Amendment9 collateral

- Reuse SI0 `CeilingView`, `GuardFacts` and guard wire. LIVE ceilings come from the mirror;
  effective working values are `min(core working, guard step, ceiling)`. Preserve existing
  contradiction/load checks and user ownership; do not silently loosen other caps to fit a
  higher ceiling. First three ladders are per venue; fast ladder is global.
- MARKET requests become priced LIMITs at the supplied family entry slippage cap; resting
  LIMITs retain their price and PERCENT_PRICE check. ISOLATED only on EVERY book. The old
  R9 CROSSED fallback is void.
- Implement pure `fence_form`, `fence_risk`, `fence_funding`, `fence_leverage` in
  `risk_ceilings.py`, without safe-box imports. GR-1 linear W = q[|P-S|+f_v(P+S)+aS];
  inverse W = n CS[|P-S|/min(P,S)+2f_v+a], USD. ADDs combine legs under one declared stop.
- G6F includes F_next using max(0, side*predicted, side*last), with side applied BEFORE
  max; core's multi-interval funding term must be at least F_next. Use supplied guard
  m_eff/bracket hash/L_max, not a freshly invented tier assumption. Unified G7 bound is
  floor((1-(B+1)d)/((B+1)d+m_eff)), with B=3 measured BEYOND the stop; reject (B+1)d>=1.
- G8/G9/G10/G16/G17 use GuardFacts figures. Apply the configured fence margin and subtract
  own undispatched reservations. G9g is applied with leverage: N/L_x+2f_v*N plus reserved
  margin/fees <= gap headroom*(1-margin). ADD uses held L_g; never change leverage of an
  open position. Search LOWEST feasible L jointly with margin/stress/gap constraints,
  clipping N when no feasible L fits. Honor gap_budget_on explicitly.
- Seal approval provenance: origin, reference_symbol, authority_ref/kind, declared stop,
  worst_entry_price, leverage/margin, ceiling hash, guard snapshot hash/sequence,
  mark_event_ms and bracket hash. Independent verifier repeats fence and ordinary caps.
- A9 leaves R7 measurements/reports intact. Build a SECOND cap view filtering out
  ExposureKind.COLLATERAL for net/underlying/family/cluster/sector/open-risk/CVaR/stress;
  hedge contracts remain ordinary positions. Per coin, only a same-sign candidate on that
  underlying is constrained by |D_c_usd+delta_candidate|/E_size <= its separate allowance.
  Existing over-allowance collateral rejects additions; hedges/unrelated coins are exempt.
- Add `risk.limits.max_coin_collateral_fraction` end-to-end: H, AI NEVER, HUMAN only,
  hashed/ordered/validated, default1.0, range(0,10], GLOSSARY2.14. Append
  RISK.LIMIT_COIN_COLLATERAL and RISK.CEILING_HEADROOM with code metadata/GLOSSARY entries.
  Keep the guard unchanged: its coin-pool A_v already uses K_p.

## Existing interfaces to reuse; concrete gaps

| Existing source | Interface / integration fact |
| --- | --- |
| `risk_inputs.py` | Frozen `RiskInputs(book, now_utc_ns, accounts, operating, venue_operating, venue_authorizations, global_quality, instruments, brackets, fees, markets, reservations, outcomes, live_authorization)`; accessors take VenueId/InstrumentKey. `HeldPosition` has leverage/margin/known stop; `ReservationView` has margin/dispatched; working entries currently lack leverage/margin metadata. `MarkSample` currently has only ONE funding_rate, not predicted+last. |
| `risk_book.py` | `RiskScope.of_venue/aggregate`, `BookTerms`, `equity_for_sizing`, `equity_marked`, `base_equity`, `book_exposures`, `book_metrics`, `cap_candidate`, `cap_headroom`, `tightest`. `BookMetrics.exposures` and `collateral_coins()` enable the separate A9 cap view. All functions keep scope explicit. |
| `risk_sizing.py` | Kelly start/update/fraction, all existing multipliers, `effective_risk_fraction`, `notional_to_risk_fraction`, `stop_sanity`, `liquidation_requirement`, `choose_leverage(LeverageCase)`, `reentry_clip`, `add_on_loss_side`. Current choose_leverage has no guard/G9g arguments; extend its admissibility without replacing proven core arithmetic. |
| `risk_money.py`, `risk_stats.py` | Step/tick rounding, combined entry, margin/liquidation, CostTerms/loss_per_unit; vol/ATR/correlation/scenarios/CVaR and `max_add_under_cvar`. Money functions use exact rational intermediates and explicit conservative rounding. |
| `risk_state.py` | R8 RiskState/NavLedger/DayLedger/WorkingLimits, trips/blocks and resume counters; reuse them. R is signed after later profit withdrawals; CONTROLLED `base_equity` currently requires positive reference and otherwise fails closed. Never repair that by resetting R or silently increasing allocation. |
| `risk_ceilings.py`, `guard_wire.py` | SI0 exports/types exist; fence functions and paper_guard_facts do not. CeilingView carries ten ceiling keys, liquidity/slippage, f_v, a/m_min/band/version/hash/time; GuardFacts contains venue/global headroom, steps, canary, authority registrations and provenance. |
| `risk_verdict.py`, `risk_ports.py` | Reuse RiskVerdict/LimitUse/ApprovedOrderIntent sealing and GateAnswer. A8 approval fields, binding_scope, CeilingSource/GuardFactsSource/GuardUnavailable and a typed leverage-bound answer are still missing. Existing GateAnswer ensures approval/verdict identity, no executable dry-run approval. |

Producer/handoff gaps must be explicit and fail closed when required; they do not justify
changing a hard rule:

- `DerivedInputs` and the new evaluation/verifier modules are absent. Define the explicit
  policy inputs R11 will supply (intent TTL/verdict age, entry slippage, fence margin,
  guard authority margin, live stage/reference, ages and derived stats); no singleton.
- No production sbox_client, frozen FakeGuard implementation, or typed
  guard.leverage_bound result exists yet. Supply current-plan fixtures/recording port
  doubles for pure R9. Required result is m_eff, bracket sha256 and L_max. Later sbox
  producers remain separate tasks. Do not import trader_safebox into core to obtain them.
- PaperGuardFacts/virtual-account GR-1 calculations, including gap exposure/headroom, need
  an explicit pure input shape. PAPER/SIMULATION/BACKTEST never consume live balances,
  latches or headroom; only canary information may be copied. R11 creates the app account.
- Candidate G6F requires predicted and last funding data not present in MarkSample today.
  Add an explicit timestamped input contract; never fabricate the missing second rate.
  The macro-calendar producer for m_event is still absent; the adopted no-calendar-row
  multiplier is1. IntegritySource is already defined; until its later producer exists the
  HUMAN-owned inactive gate is reported as such. `authority_admissible`/
  LAB_ASSUMED_ARMED are also absent; H-5 restricts assumed authority/proxy liquidity to
  BACKTEST/SIMULATION, never PAPER/LIVE.
- R7 review handoff: choose_leverage's position-stress term omits the entry taker fee and
  ADD's held stress; cap_headroom already includes them. Keep those caps in force while
  integrating the new joint leverage search. Reservation/WorkingEntry leverage metadata
  was left for R11. Aggregate layer MV14 remains between R11 and R12.
- Current VenueId/ContractVenue/MarginModel code has Binance/Bybit/OKX only; KR0/KR1 have
  not landed. kr-design [B] still names its separate Kraken handoff "P4 AMENDMENT9", while
  the current p4 plan's Amendment9 is collateral. Do not overwrite either text or claim
  four-venue readiness. Track the unlanded KR0/KR1/LA-KR4 dependency in the existing
  handoff; venue-neutral R9 fixtures can cover currently implemented rows. Kraken's future
  requirements include USD pool sizing, minimum step/no min-notional, position caps and
  24-hour relative-funding reserve; do not invent missing producers while doing R9.

## Exact next step after R8 GREEN; validation and R11 reminders

1. Read the updated existing HANDOFF/shared memory and sync in the same tree. Update the
   SAME chunk-B claim from R8 to R9 after accepting the saved R8 gate; do not repeat it.
2. First implementation patch: create `risk_evaluate.py` with `classify_effect` and
   `reduce_only_valid` plus the pure reduction branch and its unit cases (tightening versus
   widening, opposite-side bounded quantity, cancellation), proving it needs no market,
   stats, state limits or guard. Define only the explicit shared input/result types needed
   for that branch. Then build the A8/A9 contract additions and independent fence oracle
   before connecting entry sizing/caps and `risk_verify.py`; do not leave placeholder
   approval paths that skip a fence.
3. Required R9 coverage: one example per step/code; G15/RP1; independent P1 hard-limit/fence/
   collateral oracle; P2 lowest feasible leverage/strict liquidation buffer; P4 losses
   never enlarge risk; boundary examples across all implemented families; INDEP-01/02;
   A9 unrelated entry/addition/hedge examples. Kill every cap omission plus M97-M107 and
   collateral/sign/boundary mutations. Keep exactly three P4 property files; R9 uses
   `test_engine_limit_properties.py`. R9 ends with its own full GREEN gate.
4. R11 must consume `StateTransition.fast_step_reset` SEPARATELY from scoped step_resets;
   a venue stop must not reset another venue. Pass configured RiskPolicy into mirror_guard.
   Deliver unseen closed outcomes chronologically by `(closed_utc_ns, trade_ref)`;
   duplicates are allowed, older unseen outcomes fail closed. Append transition audit
   events durably before publishing state or executing commands. Reuse R8's exact
   corrected-clock boundary, signed-flow reference and stale-equity protections.
