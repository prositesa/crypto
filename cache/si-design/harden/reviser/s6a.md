### 6.A EXACT TEXT: P4 AMENDMENT 8 (append to .cache/p4-design/PLAN.md, replacing the placeholder at :1624-1625)

========================================================================
AMENDMENT 8 2026-10-16 (the user): THE SAFE BOX. HIS CEILINGS ARE ALSO ENFORCED BY AN INDEPENDENT CEILING GUARD AT THE SIGNING GATE
========================================================================
Source: docs/spec/readme-answers.md rows "Full freedom for the bot and the brains" (:171), "What 'isolated' means for the bot's own code" (:172), "SAFE BOX: the bot deploys its own changes to the Risk Engine and order execution automatically" (:173) and "Kraken added as a fourth exchange" (:174). Design: .cache/si-design/PLAN.md sections 4.5-4.7 and 6 (hardened 2026-10-16, section 11 there).

Scope:
- This text REPLACES the placeholder "AMENDMENT 8 2026-10-16 (the user): THE SAFE BOX, PLACEHOLDER".
- It binds R8-R14, H1-H4 and V. R0-R7 are unchanged.
- R8 starts only after task SI0 of that plan has landed: trader_domain/guard_wire.py and risk_ceilings.py.
- New codes are appended to risk_codes.py under its append-only rule, each with its GLOSSARY 2.12 line.

**WHY.**
- The self-improvement pipeline may change and deploy trader.risk and trader_domain risk_* by itself; they become CORE-class code.
- decide() stays the complete and authoritative engine for everything adjustable, but it is no longer the LAST line for his ceilings.
- The CEILING GUARD runs inside the safe-box process sbox (uid 1010, container trader-sbox, package src/trader_safebox, changed only with his approval). It re-checks every signed exchange request from its OWN exchange reads and from the request it signs, never from a Risk Engine number.
- The engine is the precise inner optimiser; the guard is the coarse outer fence. The engine must always stay inside the fence. A categorical guard refusal therefore means a bug: it trips GUARD_DISAGREE (below) and marks the running release suspect, which triggers automatic rollback. A refusal that is only a timing race (the request passes against the facts it cites) is classified RACE and never counts.

**1. ROLES.**
- The guard never sizes, never enlarges or edits an order, and never refuses a risk-reducing request except for the endpoint allow-list, core's share of the reduce-only rate budget (retryable) and the protection floor.
- It answers PASS or REFUSED(GUARD.*), and each refusal kind is CATEGORICAL or RACE.

**2. THE INTERFACE P4 CONSUMES** (read-only; P4 never calls the gate and never signs).
- **L0 types** in trader_domain/risk_ceilings.py, mirrored from the safe-box wire with a parity test:
  - CeilingKey: a closed StrEnum of RISK_PER_TRADE, DAILY_LOSS, DRAWDOWN_FLATTEN, DRAWDOWN_REST_S, TOTAL_LOSS, LEVERAGE, LIQ_BUFFER_MULT, FAST_DAILY_LOSS, OPEN_POSITIONS and MARGIN_MODE.
  - CeilingView: {values; his other class-H numbers held by the safe box (the AMENDMENT 1 liquidity limits, exec.entry.max_slippage_bps.<family>, allowed families); guard constants f_v per venue, a, m_min and band_tol_bps; version; sha256; as_of_ns}.
  - GuardFacts, per venue: entry_blocked, block_reasons, unrestored, stale, equity_guard_usd, day_start_equity_usd, hwm_nav, nav_units, open_at_risk_usd (A_v), pending_entries, headroom_daily_usd, headroom_drawdown_usd, daily_latch, drawdown_rest_until_ns, fast_latch, headroom_fast_usd, withdrawal_permission {NOT_CONNECTED, OFF, ON, UNKNOWN}, permission_read_at_ns, venue_switch {state STARTED or STOPPED, reason}, steps {risk_per_trade, daily_loss, drawdown, last_up_ns}, positions [{symbol, s_star, whole_cover, x_pos_usd, f_next_usd}], funding_reserve_usd, leverage_in_force {symbol -> L_g}, canary {active, evidence_venue, risk_cap_fraction, max_positions_per_venue}, state_age_ms.
  - GuardFacts, global: live_on, halt, total_latch, headroom_total_usd, fast_latch_total, headroom_fast_total_usd, sbox_unstable, open_count (distinct venue-symbol pairs), open_count_max, steps {fast}, human_resumes [{resume_id, kind, scope, at_ns}], registered_authorities {ref -> (kind, symbols or families, excluded_symbols, exclude_venues, sides, size_factor, valid_until_utc_ns)}, ceiling_set_sha256, consent_id, facts_seq, as_of_ns. If his Q23 answer is yes: gap_exposure_usd and headroom_gap_usd.
- **Protocols** in risk_ports.py: CeilingSource.ceilings() -> CeilingView, and GuardFactsSource.facts() -> GuardFacts. Each raises GuardUnavailable.
- **Production adapter:** trader.adapters.base.sbox_client, over sbox.sock (verbs ceilings.get, guard.facts and guard.leverage_bound). Tests use the frozen FakeGuard of tests/invariants.
- **PaperGuardFacts:** a pure function paper_guard_facts(virtual_account, ceilings, steps, canary) in trader_domain/risk_ceilings.py applies the GR-1 formulas (E_v, E_v^day, HWM, A_v, D_v, H_v, T, F_used, the open count with pending entries) to a PAPER, SIMULATION, BACKTEST or shadow-twin account (R10, R11).
- Nothing in trader* imports trader_safebox (contract AR-SB-02).
- **The values** are his decisions (proposed defaults, not financial advice):
  - risk per trade 0.10 of the paying venue's equity;
  - daily loss 0.20 per venue;
  - drawdown flatten 0.25 per venue with a 86,400 s rest;
  - total loss 0.40 of the summed reference capital, which waits for him;
  - leverage at most 50;
  - liquidation at least 3 x the stop distance BEYOND the stop (AMENDMENT 7). The liquidation distance from the entry is therefore at least 4 stop distances;
  - fast-path daily loss 0.10 of each venue's day-start equity and of the summed day-start equity (readme :158 Q8);
  - at most 10 open positions (distinct venue-symbol pairs) over all venues;
  - ISOLATED margin only;
  - the guard constants f_v 0.0006 and a 0.002, and m_eff = max(m_min 0.005, the tier maintenance rate + the OKX close fee), from the guard's tier read.
- **The climb steps** (readme :168) are also enforced by the guard. Ladders: risk per trade 0.5 -> 10% in ten steps; daily loss 10 -> 20%; drawdown 15 -> 25%; fast path 2 -> 10%. The first three are kept per venue; the fast ladder is global. At most one step up per (venue, ladder) per 7 days; down at once; back to the start after any automatic stop, for the venues that stop covers.

**3. GR-1 AS P4 MIRRORS IT** (the full rule text is .cache/si-design/PLAN.md 4.5; the guard implements it separately, and SI6 compares the two).
- Inputs: LIMIT price P, declared stop S strictly on the loss side, quantity q in base units after the contract multiplier, or n contracts of size CS for inverse contracts. Then:
  - linear: u = |P − S| + f_v (P + S) + a S, and W = q u;
  - inverse: W = n CS (|P − S| / min(P, S) + 2 f_v + a), in USD (CS is USD per contract; no further conversion);
  - an ADD sums its legs under the position's one declared stop.
- **G4:** a risk-increasing order is a LIMIT with a price, never MARKET and never a conditional entry; ISOLATED; S on the loss side of P and of the mark; any attached stop at or tighter than S.
- **G6:** W ≤ r_eff × E_v, with r_eff = min(the ceiling, the venue's guard step, the canary cap).
- **G6F:** W + F_next ≤ r_eff × E_v, where F_next is the order's next single funding payment at max(predicted, last settled) rate (race). P4's own L_u funding term (n_fund = 3 intervals at its own rate) must be at least F_next.
- **G7:** L ≤ 50 and L ≤ floor((1 − (B + 1) d) / ((B + 1) d + m_eff)), refused when (B + 1) d ≥ 1, with d = |P − S| / P, B = 3 and m_eff from guard.leverage_bound (the guard's tier read and its bracket sha256). The one bound covers linear and inverse, long and short.
- **G12** is not mirrored in decide(). Core prices every capped IOC or FOK at its reference ± entry_cap_bps; that lies inside the guard's one-sided band whenever the guard's reference trails core's by at most band_tol_bps. Resting LIMIT entries are bounded only by PRICE_OUT_OF_BAND (PERCENT_PRICE).
- **Account-level caps,** taken from GuardFacts and never recomputed by P4: G8 (open count), G9 (daily, drawdown and total headroom, with A_v as the worst E_v fall), G10 (the fast budget, per venue and total), G16 (canary) and G17 (steps).
- **The fence margin:** P4 applies risk.guard.fence_margin (default 0.02) to every guard figure it uses. P4 also subtracts its own reservations that are not yet dispatched.
- **Which refusals count.** The guard classifies a refusal of G5, G6, G6F, G7, G14's entry block or G15's flat state as CATEGORICAL only if the request also fails against the GuardFacts snapshot it cites (guard_facts_sha256 and facts_seq), at that snapshot's as_of_ns, with the guard's own mark at the cited mark_event_ms and the cited bracket table. Otherwise it is <CODE>_RACE. A cited hash the guard never published is ENVELOPE_MISMATCH (categorical); a cited snapshot older than risk.guard.facts_max_age_ms is ENVELOPE_STALE (race).
- **Arithmetic:** Decimal throughout. Losses are rounded up; equity and headroom are rounded down.

**4. WHAT MOVES OUT OF decide()** (the authority over values and the human paths; decide() keeps every check it has).
- **(M1) The VALUES of the CeilingKey items and of his other class-H numbers.**
  - The R1 keys keep their names and classes: risk.limits.max_risk_per_trade_fraction, daily_loss_fraction, max_drawdown_fraction, max_total_loss_fraction, max_leverage, max_open_positions, min_liq_buffer_ratio (now read as "beyond the stop"), allowed_margin_types, risk.limits.fast.daily_loss_fraction, risk.resume.drawdown_cool_h (24 h), the AMENDMENT 1 liquidity keys and P5's exec.entry.max_slippage_bps.*.
  - On LIVE, R11 loads them from CeilingSource and checks the sha256.
  - Core configuration keeps them only as an OFFLINE COPY. That copy is used by BACKTEST, SIMULATION, ctl dry runs and fixtures, and by PAPER when the mirror is unavailable.
  - A HUMAN row for these keys written through core.sock is refused with the message "edit on the safe-box page". He edits them only on the safe-box page: one confirmation, applied at once, with a receipt (readme :170).
- **(M2) The existence check of AMENDMENT 3** ("verified by core before the intent reaches decide()") becomes "registered and attested in the safe box". decide() receives GuardFacts.registered_authorities and keeps every field check it has.
- **(M3) withdrawal_permission_detected** gets the guard's own permission reads as a second source. Either source blocks: ON on any connected venue blocks every venue unless a human_resumes WITHDRAW_PERMISSION_OTHERS record covers the intent's venue (and that venue is not the one that read ON); UNKNOWN blocks only the intent's venue.
- **(M4) Clearing the HUMAN-only stops of AMENDMENT 4** (STOP LIVE, ENGINE_FAULT, an unresolved reconciliation, a liquidation of our position, withdrawals enabled, a key or account change, and the total-loss stop at 0.40 by AMENDMENT 7) happens only through his act on the safe-box page. R8 clears such a trip only when GuardFacts.human_resumes holds a matching record (actor HUMAN_SAFEBOX). The automatic resumes of AMENDMENTS 4 and 7 stay exactly as they are.
- **(M5) The LIVE consent** (lva_, P5 AMENDMENT 3) is backed by sbox's consent record. GuardFacts.live_on false blocks LIVE entries. LiveGate condition (3) and D-15(b) compare CeilingView.sha256 with GuardFacts.ceiling_set_sha256 and with the consent record's current ceiling_set_sha256, which his Save on the safe-box page rebinds in the same transaction (P5 AMENDMENT 5 section 4). Core working limits and guard steps never take part in the LIVE_CONFIRMED comparison.

**5. WHAT STAYS IN decide()** (automatically changeable):
- sizing: f_req, the evidence ladder, the Kelly cap, the multipliers (m_event, m_learn, m_resume) and the clip chain;
- every cap of R9 step 8: notional, underlying, family, gross and net, open risk, cluster, sector, CVaR, stress, margin, stage;
- the working limits of AMENDMENTS 6-7, under min(working, guard step, ceiling), kept per venue (the fast path global) and reset by the scope of the stop, so P4's own reset never brings a global reset back through min();
- the liquidity limits evaluation, including the depth share (the guard keeps no books);
- choose_leverage with the exact bracket liquidation (D-04), also bounded by guard.leverage_bound;
- the R10 gates;
- the R8 trips and automatic resumes at the WORKING values, per venue (AMENDMENT 7);
- the AMENDMENT 3 authority field checks (first line; the guard is the second, P5 AMENDMENT 2 the third);
- verify_approval, reservations and records.
- decide() must be at least as strict as the guard (G12 excepted, as stated in section 3). A risk-reducing intent needs nothing from the guard: no facts, no ceilings, no authority.

**6. TASKS TOUCHED.**
- **R8.**
  - The trip gains a source {ENGINE, GUARD}.
  - New trip GUARD_DISAGREE(v): a CATEGORICAL guard refusal (GUARD codes of kinds ALLOWLIST, ENVELOPE_MISMATCH, FORM, ISOLATED_ONLY, STOP_SIDE, NO_BRAIN_AUTHORITY, AUTHORITY_UNATTESTED, AUTHORITY_VETOED, RISK_PER_TRADE, LEVERAGE, LIQUIDATION_BUFFER, PROTECTION_FLOOR, SETTING, CANCEL_UNKNOWN), classified by the cited-snapshot rule of section 3, of an intent decide() APPROVED pauses entries on v.
    - It clears automatically after 900 s clean.
    - Three such trips within 24 h raise ENGINE_FAULT (HUMAN-only).
    - Race kinds never count: VIEW_STALE, UNRESTORED, RATE, WEIGHT, HEADROOM_*, FAST_BUDGET, FUNDING_RESERVE, LATCHED, OPEN_POSITIONS, PRICE_BAND, LIQUIDITY, CANARY, CLIMB_STEP, LIVE_OFF, HALT, VENUE_STOPPED, PERMISSION, STOP_SIDE_MARK, AUTHORITY_EXPIRED, SETTING_NOT_FLAT, LEVERAGE_UNKNOWN, LEVERAGE_CHANGED, BRACKET_CHANGED, ENVELOPE_STALE, NOT_READY and every <CODE>_RACE.
  - Guard latches (daily, drawdown, fast per venue; total, fast-total and SBOX_UNSTABLE across venues) are mirrored from GuardFacts as GUARD-source trips that core cannot clear. Automatic ones clear when the facts clear; total clears only with a human_resumes record.
  - resume() refuses a HUMAN resume of any AMENDMENT 4 HUMAN-only trip unless GuardFacts.human_resumes holds the matching record. The actor matrix KS-04 adds HUMAN_SAFEBOX.
  - A core automatic stop calls step.reset for its Trip.scope: VENUE(v) resets v's ladders; AGGREGATE or GLOBAL resets all ladders (readme :168 back to the start; AMENDMENT 7 each exchange stops alone). step.lower is a one-step tightening only.
  - Tests:
    - KS-10: a GUARD trip cannot be resumed through core.sock;
    - KS-11: inconsistency counting, categorical versus race, with goldens: a 2.1% E_v fall between snapshot and gate gives RISK_PER_TRADE_RACE; a ladder reset from 0.10 to 0.005 after the cited snapshot gives RISK_PER_TRADE_RACE; a mark crossing S after mark_event_ms gives STOP_SIDE_RACE; an authority expiring between as_of_ns and the gate gives AUTHORITY_EXPIRED; a fabricated hash gives ENVELOPE_MISMATCH (categorical);
    - KS-12: a HUMAN-only resume without a safe-box record is refused;
    - a Kraken VENUE stop leaves Binance's steps unchanged.
  - Mutations:
    - M54: core clears a GUARD trip;
    - M55: a race code counted as a disagreement;
    - M55b: a snapshot-passing G6 refusal counted as GUARD_DISAGREE;
    - M56: a HUMAN resume of TOTAL_LOSS accepted with no safe-box record;
    - M57: a VENUE-scope stop resets another venue's ladder.
- **R9.**
  - Inputs: CeilingView (instead of reading the keys directly), GuardFacts, guard.leverage_bound, and entry_cap_bps (P5 exec.entry.max_slippage_bps.<family>, read by R11).
  - worst_entry_price = the intent's LIMIT price. MARKET intents are converted to a LIMIT at the reference price moved by entry_cap_bps against the trade, because the gate refuses MARKET entries. This price lies inside the guard's band whenever the guard's reference trails core's by at most band_tol_bps. Resting LIMIT entries are not subject to entry_cap_bps; they are bounded by PRICE_OUT_OF_BAND (PERCENT_PRICE).
  - Step 8 gains the fence caps. Each can only shrink the quantity. The binding codes:
    - G6 and G6F give RISK.LIMIT_RISK_PER_TRADE;
    - G8 gives RISK.LIMIT_OPEN_POSITIONS;
    - G9 and G10 give RISK.CEILING_HEADROOM (new);
    - the canary cap and G17 give RISK.LIMIT_RISK_PER_TRADE.
  - Step 9:
    - choose_leverage also requires L ≤ floor((1 − (B + 1) d) / ((B + 1) d + m_eff)) with m_eff from guard.leverage_bound [RISK.LIMIT_LIQUIDATION_BUFFER];
    - CROSSED is never chosen on any book; without ISOLATED the result is REJECTED [RISK.ACCOUNT_MODE_UNSUPPORTED];
    - min_liq_buffer_ratio is measured BEYOND the stop.
  - The ApprovedOrderIntent carries and hashes: origin, reference_symbol, authority_ref, authority_kind (null for MANUAL and SYSTEM), the declared stop, worst_entry_price, target_leverage, margin_type, ceiling_set_sha256, guard_facts_sha256, facts_seq, mark_event_ms and bracket_sha256. P5 builds the gate envelope from these fields.
  - verify_approval re-checks G4, G6, G6F, G7 and the GuardFacts caps with its own second implementation.
  - The pure fence functions fence_form, fence_risk, fence_funding and fence_leverage are written in trader_domain/risk_ceilings.py from section 3 of this text, without importing the safe box.
  - Oracle P1 adds "APPROVED implies inside the fence".
  - INDEP-02: a decide() that omits a ceiling is caught by the frozen FakeGuard.
  - Mutations:
    - M97: the fence skipped;
    - M98: ceiling_set_sha256 missing;
    - M99: B instead of B + 1;
    - M100: the fence margin ignored;
    - M101: CROSSED chosen;
    - M102: m = 0;
    - M103: the (1 − (B + 1) d) numerator dropped;
    - M104: F_next omitted from the fence.
- **R10.**
  - New entry-only gates. They read sbox's GuardFacts on the LIVE book only:
    - NTC.GUARD_UNAVAILABLE: GuardFacts missing or older than risk.guard.facts_max_age_ms (3,000);
    - NTC.GUARD_BLOCKED: facts show live_on false, halt, a latch, entry_blocked for the venue, withdrawal_permission ON on any connected venue (unless a WITHDRAW_PERMISSION_OTHERS record covers the intent's venue and that venue is not the one that read ON), or withdrawal_permission UNKNOWN on the intent's venue. Unknown never passes for its venue. During CANARY with canary.other_venues PAUSE, a non-evidence venue also blocks.
  - Book scope (guard_facts_admissible(book, source), in the style of H-5): LIVE uses only GuardFactsSource = sbox_client. PAPER uses PaperGuardFacts over the PAPER VirtualAccount, with the ceilings and steps from the mirror (the offline copy when the mirror is unavailable). On PAPER live_on, venue_switch, entry_blocked, the live latches, the live headroom and the live open count are never read; withdrawal_permission UNKNOWN does not block; P4's own NTC.WITHDRAWAL_PERMISSION_DETECTED still blocks. The canary block {active, evidence_venue, risk_cap_fraction, max_positions_per_venue} is copied from the last sbox GuardFacts, so that SI28's canary scopes paper entries the way G16 scopes live ones; with no sbox facts the canary is inactive and the record says "guard facts: PAPER (sbox unavailable)". BACKTEST, SIMULATION and the SI shadow twins use paper_guard_facts over their own account; the twins take the canary from the CIJ. NTC.GUARD_UNAVAILABLE never applies to PAPER, SIMULATION or BACKTEST.
  - An AI-book intent whose authority_ref is absent from registered_authorities, or whose scope, side, size factor or valid_until differs from the registered one, gets RISK.NO_BRAIN_AUTHORITY. An AI-book intent is also rejected when the intent time is at or after authority_valid_until minus risk.guard.authority_margin_ms.
  - The withdrawal gate reads the guard fact OR the P5 fact.
  - The inverse property is extended: reductions stay APPROVED with the guard unavailable.
  - Tests: PAPER and SIMULATION entries are APPROVED with live_on false, every venue STOPPED, a live latch and withdrawal_permission UNKNOWN; PAPER G9 is computed from the virtual account, not the live account.
  - Mutations: live_on read on PAPER; PAPER headroom taken from live GuardFacts; the canary ignored on PAPER.
  - CODE_EXAMPLES gains the new codes.
- **R11.**
  - RiskEngine takes CeilingSource and a GuardFactsSource chosen by book (sbox_client for LIVE; paper_guard_facts otherwise).
  - The limit set (R1) = the guard's ceilings and his class-H numbers + core working limits + the guard steps.
  - A ceilings-hash or steps change triggers recheck (H5-02).
  - RiskCheckRecord gains ceiling_set_sha256, guard_facts_sha256 and facts_seq.
  - Tests use FakeGuard. dry_run uses a pinned fixture.
- **R12.**
  - `ctl risk limits` prints the ceilings and steps from the mirror with their sha256 and the line "enforced by the safe box".
  - `ctl risk check` uses a pinned open GuardFacts fixture labelled "guard facts: OFFLINE (dry run)".
  - --limits may only tighten on top of the mirror.
  - No ctl command writes a ceiling.
- **R13.** The leverage ceiling value comes from the mirror.
- **R14.**
  - invariants_green gains GUARD-FENCE: property P9 in property file 2 (test_engine_limit_properties.py, so the phase keeps exactly three property files). P9: for generated books, ceilings, GuardFacts (live or PaperGuardFacts) and intents, every APPROVED verdict satisfies G4, G6, G6F and G7 and fits the GuardFacts caps. The oracle is in Fraction, written from section 3 of this text, and never calls engine helpers.
  - ARM64_SPOT_TESTS adds tests/safebox/frozen/test_guard_properties.py.
  - The report gains the section "ceiling guard split".
- **H1** adds these attacks: approvals outside the fence; a MARKET intent without worst_entry_price; a canary escape; a registered-authority mismatch; stale GuardFacts treated as open; a fake core sending an over-ceiling order straight to the gate; a loosening through core.sock or the portal; stale ceilings after his edit; a cited snapshot forged or replayed.
- **H2** adds the fence arithmetic: inverse W in USD, the unified leverage bound, rounding, m_eff from the tier read.
- **H3** adds: GuardFacts stale or UNRESTORED treated as closed; PAPER never reading live facts.
- **H4** adds M54-M57 and M97-M104. The guard's own mutations are killed by the frozen tests/safebox suites.
- **V** adds: "no ceiling value is read from core configuration on a LIVE book; no live GuardFacts field other than canary is read on a non-LIVE book".

**7. NEW NAMES** (append-only):
- NTC.GUARD_UNAVAILABLE, NTC.GUARD_BLOCKED, RISK.CEILING_HEADROOM;
- the trip GUARD_DISAGREE and the trip source GUARD;
- the actor HUMAN_SAFEBOX;
- keys risk.guard.facts_max_age_ms 3000, risk.guard.fence_margin 0.02 and risk.guard.authority_margin_ms 2000 (class H, AI NEVER, HUMAN rows only, "proposed default, to be calibrated").

**8. UNCHANGED.**
- R0-R7; D-01..D-26 except as stated;
- the values and mechanisms of AMENDMENTS 1-7, except where M1-M5 move the human paths;
- the rule that risk-reducing intents are never blocked;
- the three-property-file rule of the phase (the guard's properties live in tests/safebox, outside Phase 4's count).

