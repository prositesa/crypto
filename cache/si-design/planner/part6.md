
### 6.A EXACT TEXT: P4 AMENDMENT 8 (append to .cache/p4-design/PLAN.md, replacing the placeholder at :1624-1625)

========================================================================
AMENDMENT 8 2026-10-16 (the user): THE SAFE BOX. HIS CEILINGS ARE ALSO ENFORCED BY AN INDEPENDENT CEILING GUARD AT THE SIGNING GATE
========================================================================
Source: docs/spec/readme-answers.md rows "Full freedom for the bot and the brains" (:171), "What 'isolated' means for the bot's own code" (:172), "SAFE BOX: the bot deploys its own changes to the Risk Engine and order execution automatically" (:173) and "Kraken added as a fourth exchange" (:174). Design: .cache/si-design/PLAN.md sections 4.5-4.7 and 6.

Scope:
- This text REPLACES the placeholder "AMENDMENT 8 2026-10-16 (the user): THE SAFE BOX, PLACEHOLDER".
- It binds R8-R14, H1-H4 and V. R0-R7 are unchanged.
- R8 starts only after task SI0 of that plan has landed: trader_domain/guard_wire.py and risk_ceilings.py.
- New codes are appended to risk_codes.py under its append-only rule, each with its GLOSSARY 2.12 line.

**WHY.**
- The self-improvement pipeline may change and deploy trader.risk and trader_domain risk_* by itself; they become CORE-class code.
- decide() stays the complete and authoritative engine for everything adjustable, but it is no longer the LAST line for his ceilings.
- The CEILING GUARD runs inside the safe-box process sbox (uid 1010, container trader-sbox, package src/trader_safebox, changed only with his approval). It re-checks every signed exchange request from its OWN exchange reads and from the request it signs, never from a Risk Engine number.
- The engine is the precise inner optimiser; the guard is the coarse outer fence. The engine must always stay inside the fence. A categorical guard refusal therefore means a bug: it trips GUARD_DISAGREE (below) and marks the running release suspect, which triggers automatic rollback.

**1. ROLES.**
- The guard never sizes, never enlarges or edits an order, and never refuses a risk-reducing request except for the endpoint allow-list, the reduce-only rate budget and the protection floor.
- It answers PASS or REFUSED(GUARD.*), and each refusal kind is CATEGORICAL or RACE.

**2. THE INTERFACE P4 CONSUMES** (read-only; P4 never calls the gate and never signs).
- **L0 types** in trader_domain/risk_ceilings.py, mirrored from the safe-box wire with a parity test:
  - CeilingKey: a closed StrEnum of RISK_PER_TRADE, DAILY_LOSS, DRAWDOWN_FLATTEN, DRAWDOWN_REST_S, TOTAL_LOSS, LEVERAGE, LIQ_BUFFER_MULT, FAST_DAILY_LOSS, OPEN_POSITIONS and MARGIN_MODE.
  - CeilingView: {values; his other class-H numbers held by the safe box (the AMENDMENT 1 liquidity limits, exec.entry.max_slippage_bps.<family>, allowed families); guard constants f_v per venue, a and m; version; sha256; as_of_ns}.
  - GuardFacts, per venue: entry_blocked, block_reasons, equity_guard_usd, day_start_equity_usd, hwm_usd, open_at_risk_usd, pending_entries, headroom_daily_usd, headroom_drawdown_usd, daily_latch, drawdown_rest_until_ns, withdrawal_permission {OFF, ON, UNKNOWN}, venue_switch {STARTED, STOPPED}, canary {active, venue_allowed, risk_cap_fraction, max_positions}, state_age_ms.
  - GuardFacts, global: live_on, halt, total_latch, headroom_total_usd, fast_latch, headroom_fast_usd, open_count, open_count_max, steps {risk_per_trade, daily_loss, drawdown, fast}, human_resumes [{resume_id, kind, scope, at_ns}], registered_authorities {ref -> (kind, symbols or families, excluded_symbols, exclude_venues, sides, size_factor, valid_until_utc_ns)}, ceiling_set_sha256, as_of_ns.
- **Protocols** in risk_ports.py: CeilingSource.ceilings() -> CeilingView, and GuardFactsSource.facts() -> GuardFacts. Each raises GuardUnavailable.
- **Production adapter:** trader.adapters.base.sbox_client, over sbox.sock (verbs ceilings.get and guard.facts). Tests use the frozen FakeGuard of tests/invariants.
- Nothing in trader* imports trader_safebox (contract AR-SB-02).
- **The values** are his decisions (proposed defaults, not financial advice):
  - risk per trade 0.10 of the paying venue's equity;
  - daily loss 0.20 per venue;
  - drawdown flatten 0.25 per venue with a 86,400 s rest;
  - total loss 0.40 of the summed reference capital, which waits for him;
  - leverage at most 50;
  - liquidation at least 3 x the stop distance BEYOND the stop (AMENDMENT 7). The liquidation distance from the entry is therefore at least 4 stop distances;
  - fast-path daily loss 0.10 of the summed day-start equity;
  - at most 10 open positions over all venues;
  - ISOLATED margin only;
  - the guard constants f_v 0.0006 and a 0.002, and the maintenance allowance m 0.005.
- **The climb steps** (readme :168) are also enforced by the guard. Ladders: risk per trade 0.5 -> 10% in ten steps; daily loss 10 -> 20%; drawdown 15 -> 25%; fast path 2 -> 10%. At most one step up per 7 days; down at once; back to the start after any automatic stop.

**3. GR-1 AS P4 MIRRORS IT** (the full rule text is .cache/si-design/PLAN.md 4.5; the guard implements it separately, and SI6 compares the two).
- Inputs: LIMIT price P, declared stop S strictly on the loss side, quantity q in base units after the contract multiplier, or n contracts of size CS for inverse contracts. Then:
  - linear: u = |P − S| + f_v (P + S) + a S, and W = q u;
  - inverse: W = n CS (|P − S| / min(P, S) + 2 f_v + a), valued at index;
  - an ADD sums its legs under the position's one declared stop.
- **G4:** a risk-increasing order is a LIMIT with a price, never MARKET and never a conditional entry; ISOLATED; S on the loss side; any attached stop at or tighter than S.
- **G6:** W ≤ r_eff × E_v, with r_eff = min(the ceiling, the guard step, the canary cap).
- **G7:** L ≤ 50 and L ≤ floor(1 / ((B + 1) d + m)), with d = |P − S| / P and B = 3.
- **Account-level caps,** taken from GuardFacts and never recomputed by P4: G8 (open count), G9 (daily, drawdown and total headroom), G10 (the fast budget), G16 (canary) and G17 (steps).
- **The fence margin:** P4 applies risk.guard.fence_margin (default 0.02) to every guard figure it uses. P4 also subtracts its own reservations that are not yet dispatched.
- **Arithmetic:** Decimal throughout. Losses are rounded up; equity and headroom are rounded down.

**4. WHAT MOVES OUT OF decide()** (the authority over values and the human paths; decide() keeps every check it has).
- **(M1) The VALUES of the CeilingKey items and of his other class-H numbers.**
  - The R1 keys keep their names and classes: risk.limits.max_risk_per_trade_fraction, daily_loss_fraction, max_drawdown_fraction, max_total_loss_fraction, max_leverage, max_open_positions, min_liq_buffer_ratio (now read as "beyond the stop"), allowed_margin_types, risk.limits.fast.daily_loss_fraction, risk.resume.drawdown_cool_h (24 h), the AMENDMENT 1 liquidity keys and P5's exec.entry.max_slippage_bps.*.
  - On LIVE, R11 loads them from CeilingSource and checks the sha256.
  - Core configuration keeps them only as an OFFLINE COPY. That copy is used by BACKTEST, SIMULATION, ctl dry runs and fixtures, and by PAPER when the mirror is unavailable.
  - A HUMAN row for these keys written through core.sock is refused with the message "edit on the safe-box page". He edits them only on the safe-box page: one confirmation, applied at once, with a receipt (readme :170).
- **(M2) The existence check of AMENDMENT 3** ("verified by core before the intent reaches decide()") becomes "registered and attested in the safe box". decide() receives GuardFacts.registered_authorities and keeps every field check it has.
- **(M3) withdrawal_permission_detected** gets the guard's own permission reads as a second source. Either source blocks.
- **(M4) Clearing the HUMAN-only stops of AMENDMENT 4** (STOP LIVE, ENGINE_FAULT, an unresolved reconciliation, a liquidation of our position, withdrawals enabled, a key or account change, and the total-loss stop at 0.40 by AMENDMENT 7) happens only through his act on the safe-box page. R8 clears such a trip only when GuardFacts.human_resumes holds a matching record (actor HUMAN_SAFEBOX). The automatic resumes of AMENDMENTS 4 and 7 stay exactly as they are.
- **(M5) The LIVE consent** (lva_, P5 AMENDMENT 3) is backed by sbox's consent record. GuardFacts.live_on false blocks entries.

**5. WHAT STAYS IN decide()** (automatically changeable):
- sizing: f_req, the evidence ladder, the Kelly cap, the multipliers (m_event, m_learn, m_resume) and the clip chain;
- every cap of R9 step 8: notional, underlying, family, gross and net, open risk, cluster, sector, CVaR, stress, margin, stage;
- the working limits of AMENDMENTS 6-7, under min(working, guard step, ceiling);
- the liquidity limits evaluation, including the depth share (the guard keeps no books);
- choose_leverage with the exact bracket liquidation (D-04);
- the R10 gates;
- the R8 trips and automatic resumes at the WORKING values, per venue (AMENDMENT 7);
- the AMENDMENT 3 authority field checks (first line; the guard is the second, P5 AMENDMENT 2 the third);
- verify_approval, reservations and records.
- decide() must be at least as strict as the guard. A risk-reducing intent needs nothing from the guard: no facts, no ceilings, no authority.

**6. TASKS TOUCHED.**
- **R8.**
  - The trip gains a source {ENGINE, GUARD}.
  - New trip GUARD_DISAGREE(v): a CATEGORICAL guard refusal (GUARD codes of kinds ALLOWLIST, ENVELOPE_MISMATCH, FORM, ISOLATED_ONLY, STOP_SIDE, NO_BRAIN_AUTHORITY, AUTHORITY_UNATTESTED, RISK_PER_TRADE, LEVERAGE, LIQUIDATION_BUFFER, PROTECTION_FLOOR, SETTING) of an intent decide() APPROVED pauses entries on v.
    - It clears automatically after 900 s clean.
    - Three such trips within 24 h raise ENGINE_FAULT (HUMAN-only).
    - Race kinds (VIEW_STALE, UNRESTORED, RATE, HEADROOM_*, FAST_BUDGET, LATCHED, OPEN_POSITIONS, PRICE_BAND, LIQUIDITY, CANARY, CLIMB_STEP, LIVE_OFF, HALT, VENUE_STOPPED, PERMISSION) never count.
  - Guard latches (daily, drawdown, total, fast) are mirrored from GuardFacts as GUARD-source trips that core cannot clear. Automatic ones clear when the facts clear; total clears only with a human_resumes record.
  - resume() refuses a HUMAN resume of any AMENDMENT 4 HUMAN-only trip unless GuardFacts.human_resumes holds the matching record. The actor matrix KS-04 adds HUMAN_SAFEBOX.
  - A core automatic stop calls step.lower on every ladder (readme :168: back to the start).
  - Tests:
    - KS-07: a GUARD trip cannot be resumed through core.sock;
    - KS-08: inconsistency counting, categorical versus race;
    - KS-09: a HUMAN-only resume without a safe-box record is refused.
  - Mutations:
    - M54: core clears a GUARD trip;
    - M55: a race code counted as a disagreement;
    - M56: a HUMAN resume of TOTAL_LOSS accepted with no safe-box record.
- **R9.**
  - Inputs: CeilingView (instead of reading the keys directly), GuardFacts, and entry_cap_bps (P5 exec.entry.max_slippage_bps.<family>, read by R11).
  - worst_entry_price = the intent's LIMIT price. MARKET intents are converted to a LIMIT at the reference price moved by entry_cap_bps against the trade, because the gate refuses MARKET entries.
  - Step 8 gains the fence caps. Each can only shrink the quantity. The binding codes:
    - G6 gives RISK.LIMIT_RISK_PER_TRADE;
    - G8 gives RISK.LIMIT_OPEN_POSITIONS;
    - G9 and G10 give RISK.CEILING_HEADROOM (new);
    - the canary cap and G17 give RISK.LIMIT_RISK_PER_TRADE.
  - Step 9:
    - choose_leverage also requires L ≤ floor(1 / ((B + 1) d + m)) [RISK.LIMIT_LIQUIDATION_BUFFER];
    - CROSSED is never chosen on any book; without ISOLATED the result is REJECTED [RISK.ACCOUNT_MODE_UNSUPPORTED];
    - min_liq_buffer_ratio is measured BEYOND the stop.
  - The ApprovedOrderIntent carries and hashes: origin, reference_symbol, authority_ref, authority_kind (null for MANUAL and SYSTEM), the declared stop, worst_entry_price, target_leverage, margin_type, ceiling_set_sha256 and guard_facts_sha256. P5 builds the gate envelope from these fields.
  - verify_approval re-checks G4, G6, G7 and the GuardFacts caps with its own second implementation.
  - The pure fence functions fence_form, fence_risk and fence_leverage are written in trader_domain/risk_ceilings.py from section 3 of this text, without importing the safe box.
  - Oracle P1 adds "APPROVED implies inside the fence".
  - INDEP-02: a decide() that omits a ceiling is caught by the frozen FakeGuard.
  - Mutations:
    - M97: the fence skipped;
    - M98: ceiling_set_sha256 missing;
    - M99: B instead of B + 1;
    - M100: the fence margin ignored;
    - M101: CROSSED chosen;
    - M102: m = 0.
- **R10.**
  - New entry-only gates:
    - NTC.GUARD_UNAVAILABLE: GuardFacts missing or older than risk.guard.facts_max_age_ms (3,000);
    - NTC.GUARD_BLOCKED: facts show live_on false, halt, a latch, entry_blocked for the venue, a canary venue mismatch, or withdrawal_permission ON or UNKNOWN. Unknown never passes.
  - An AI-book intent whose authority_ref is absent from registered_authorities, or whose scope, side, size factor or valid_until differs from the registered one, gets RISK.NO_BRAIN_AUTHORITY.
  - The withdrawal gate reads the guard fact OR the P5 fact.
  - The inverse property is extended: reductions stay APPROVED with the guard unavailable.
  - CODE_EXAMPLES gains the new codes.
- **R11.**
  - RiskEngine takes CeilingSource and GuardFactsSource.
  - The limit set (R1) = the guard's ceilings and his class-H numbers + core working limits + the guard steps.
  - A ceilings-hash or steps change triggers recheck (H5-02).
  - RiskCheckRecord gains ceiling_set_sha256 and guard_facts_sha256.
  - Tests use FakeGuard. dry_run uses a pinned fixture.
- **R12.**
  - `ctl risk limits` prints the ceilings and steps from the mirror with their sha256 and the line "enforced by the safe box".
  - `ctl risk check` uses a pinned open GuardFacts fixture labelled "guard facts: OFFLINE (dry run)".
  - --limits may only tighten on top of the mirror.
  - No ctl command writes a ceiling.
- **R13.** The leverage ceiling value comes from the mirror.
- **R14.**
  - invariants_green gains GUARD-FENCE: property P9 in property file 2 (test_engine_limit_properties.py, so the phase keeps exactly three property files). P9: for generated books, ceilings, GuardFacts and intents, every APPROVED verdict satisfies G4, G6 and G7 and fits the GuardFacts caps. The oracle is in Fraction, written from section 3 of this text, and never calls engine helpers.
  - ARM64_SPOT_TESTS adds tests/safebox/frozen/test_guard_properties.py.
  - The report gains the section "ceiling guard split".
- **H1** adds these attacks: approvals outside the fence; a MARKET intent without worst_entry_price; a canary escape; a registered-authority mismatch; stale GuardFacts treated as open; a fake core sending an over-ceiling order straight to the gate; a loosening through core.sock or the portal; stale ceilings after his edit.
- **H4** adds M54-M56 and M97-M102. The guard's own mutations are killed by the frozen tests/safebox suites.
- **V** adds: "no ceiling value is read from core configuration on a LIVE book".

**7. NEW NAMES** (append-only):
- NTC.GUARD_UNAVAILABLE, NTC.GUARD_BLOCKED, RISK.CEILING_HEADROOM;
- the trip GUARD_DISAGREE and the trip source GUARD;
- the actor HUMAN_SAFEBOX;
- keys risk.guard.facts_max_age_ms 3000 and risk.guard.fence_margin 0.02 (class H, AI NEVER, HUMAN rows only, "proposed default, to be calibrated").

**8. UNCHANGED.**
- R0-R7; D-01..D-26 except as stated;
- the values and mechanisms of AMENDMENTS 1-7, except where M1-M5 move the human paths;
- the rule that risk-reducing intents are never blocked;
- the three-property-file rule of the phase (the guard's properties live in tests/safebox, outside Phase 4's count).

### 6.B EXACT TEXT: P5 AMENDMENT 5 (append to .cache/p5-design/PLAN.md, replacing the placeholder at :2057-2058)

========================================================================
P5 AMENDMENT 5 2026-10-16 (the user): THE SAFE BOX. THE SIGNING GATE, THE ENDPOINT ALLOW-LIST AND THE VAULT BOUNDARY
========================================================================
Source: docs/spec/readme-answers.md rows "Full freedom for the bot and the brains" (:171), "What 'isolated' means for the bot's own code" (:172), "SAFE BOX" (:173) and "Kraken added as a fourth exchange" (:174). Design: .cache/si-design/PLAN.md sections 4.1-4.8 and 6; P4 AMENDMENT 8.

Scope:
- This text REPLACES the placeholder "P5 AMENDMENT 5 2026-10-16 (the user): THE SAFE BOX, PLACEHOLDER".
- It applies before E0. It binds sections 2, 4.1-4.5, 6, 7.6 and 13; tasks E0-E19; hardening H1-H5 and V; and the AMENDMENT 1, 3 and 4 items named below.
- Order: safe-box tasks SI0-SI6 of that plan land before E7 (SI5 needs E6). SI7 and SI8 land around E16. SI9 (the switch-over) comes after E17 and before E19.
- Order execution, reconciliation and protective orders become CORE-class code that the self-improvement pipeline changes automatically. The vault, the signers, the authenticated connections, the endpoint allow-list and the ceiling guard form the SAFE BOX, which changes only with his approval.

**1. PROCESS BOUNDARY.** This replaces section 2's "core (uid 1001) is the only process with the vault key and the signer".
- **Where sbox runs.** A new container, trader-sbox, uses the same image with ROLE=sbox, at 172.31.2.2/24, with memory-high 384 MiB and memory-max 512 MiB (ESTIMATE, measured in SI10). It is started before trader-vps.
- **What only sbox holds.** Its process sbox (uid 1010, nologin) receives the vault key on fd 3 from its supervisor. It is the ONLY process with:
  - the vault;
  - the exchange signers: Binance Ed25519, Bybit RSA-2048 (HMAC fallback), OKX HMAC with passphrase, Kraken HMAC-SHA512;
  - the SMTP app password;
  - the private CA key;
  - the sealed-intake keys;
  - the authenticated private WebSocket sessions.

  It alone sends signed requests.
- **What core holds.** Core (uid 1001) holds NO secret: no fd 3, no TRADER_VAULT_KEY env (the trader-vps entrypoint exits 78 if one is present), no API key id, no signer, no logged-on session, and no import of signing primitives.
- **Where the safe-box code lives.** In package src/trader_safebox, in its own root-owned slot /data/sb/releases/<sv>, hash-checked at start and installed only by the trader-sbox supervisor against an approval token.
- **Files.** /data/vault moves to /data/sb/state (sbox 0700).
- **The socket.** core reaches sbox only through /run/trader-sbox/sbox.sock:
  - a shared nvme1 folder with SO_PEERCRED per verb;
  - the same identical-uid-map condition as brain.sock (brain P0), with mutual TLS as the fallback.
- **The peer matrix** is pinned in .cache/si-design/PLAN.md 4.4 and in a frozen test:
  - core 1001: gate.write, gate.read, write.status, stream.listen_key, stream.attach, authority.register, guard.facts, ceilings.get, charter.get, step.request, step.lower, halt, venue.stop, mail.send, backup.public_key, status;
  - portal 1002: guard.facts, ceilings.get, charter.get, status, halt, venue.stop, pair.request, approvals.list, link.open;
  - sictl 1007: guard.facts, ceilings.get, status, halt, venue.stop, mail.send, plus its release verbs on sbgk.sock;
  - deploy 1003: ceilings.get, status, halt, venue.stop, plus its release verbs on sbgk.sock;
  - root: halt, venue.stop, status;
  - anyone else: refused.
- No verb signs arbitrary bytes or returns a secret, a signature, a signed query or a session.
- **Egress.** The exchanges see signed traffic only from 172.31.2.2. The fixed-IP relay's policy route covers that address. This replaces the MV split-egress addendum's 172.31.0.3.

**2. THE SIGNING GATE.**
- **Requests are structured.** Core builds every write and every signed read as a WriteRequest {venue, segment, endpoint_id, params, client_id, intent_id, envelope}, never as a URL, a query or bytes. sbox builds the canonical bytes from its row schema, signs exactly those and sends them itself.
- **The write path** keeps this plan's write-ahead order:
  1. tx1 RESERVE (fsync);
  2. tx2 MARK_SENT (fsync), meaning "handed to the signing gate";
  3. gate.write. sbox runs the allow-list and the guard, writes its journal row (write(2) before the bytes leave; fdatasync every 1 s), signs, and sends on a single-use connection (the pre-opened spare when one is ready).
  - No fsync is added on the fast path, so P10 L-1 stays at exactly 2.
- **Outcomes** (E1 classify_write_outcome):

  | gate.write result | Outcome |
  |---|---|
  | REFUSED(GUARD.*) | NOT_SENT with EXCH.GATE_REFUSED and the guard code. Zero bytes sent; never retried. Categorical kinds feed P4 GUARD_DISAGREE |
  | FAULT CONNECT | NOT_SENT |
  | FAULT WRITE or READ | INDETERMINATE |
  | SENT | classified by the venue adapter's write-outcome classifier on status and body |
  | sbox.sock error before the frame was fully written | NOT_SENT |
  | no answer within exec.gate.write_timeout_ms after the frame was written | INDETERMINATE |

  - INDETERMINATE is resolved first by write.status (NEVER_SENT means NOT_SENT; SENT means classify; UNKNOWN means a venue query by client id).
  - The UNKNOWN horizon is computed conservatively from the tx2 time + recvWindow + the clock bound + the gate timeout. It is tightened by the sign_ts that SENT returns.
- **Signed reads:** gate.read, one call, returning status, rate headers and body.
- **User streams:**
  - the Binance listenKey is obtained through stream.listen_key (API key only, no signature, read-only), and core opens the Binance private stream itself;
  - the Bybit, OKX and Kraken private streams are opened, authenticated and subscribed by sbox, and core reads their inbound frames through stream.attach;
  - sbox sends no frame other than its own login, subscribe and ping.
- **Why sessions stay in sbox (DOC):** an authenticated OKX /ws/v5/private accepts order operations (.cache/mv-design/okx-v5/okx-docs-v5-en.txt:15174-15183); the Bybit auth over "GET/realtime" + expires is the same auth form as the /v5/trade order socket; Binance session.logon makes a session that needs no further signature.
- **The ceiling guard:** GR-1 of .cache/si-design/PLAN.md 4.5, as summarised in P4 AMENDMENT 8. Risk-reducing requests are refused only by the allow-list, the reduce-only rate budget or the protection floor.

**3. ENDPOINT ALLOW-LIST.**
- The authoritative rows live in trader_safebox/data/allowlist/<venue>.json:
  - Binance: exactly 4.4 and 4.5, with marginType ISOLATED only, leverage 1..50, risk-increasing orders LIMIT with a price, MARKET only reduce-only, and algo orders reduce-only or closePosition only;
  - Bybit and OKX: per MV17, MV18 and the mode setup of MV22 (toward one-way or net and isolated, only while flat);
  - Kraken: per .cache/kr-design. Every Kraken write is refused until pinned.
- This plan's WRITE_TABLE (E8) and the MV17 and MV18 tables stay as core's request BUILDERS. They are pinned as SUBSETS by tests/security/test_write_path_confinement.py.
- **Refused by name**, in addition to 4.4:
  - every /sapi write; every spot path or category;
  - every transfer, withdraw, convert, sub-account, asset, earn, lending or loan path;
  - Bybit /v5/user/* writes; OKX /api/v5/asset/*, /users/*, /finance/* and close-position;
  - Kraken POST /derivatives/api/v3/withdrawal;
  - batch, cancel-all, mass-cancel and cancel-all-after or countdownCancelAll;
  - priceMatch on entries;
  - positionSide other than BOTH.
- **Transport.** Core's transports keep write_targets = {} on every venue for good. Core sends no signed request and no non-GET request to an exchange host (static rule plus container check C-SB4).

**4. WITHDRAWAL LOCK, LIVE CONSENT, HALT, VENUE SWITCHES.**
- **Withdrawal lock.** sbox polls each key's permissions: Binance GET /sapi/v1/account/apiRestrictions; Bybit /v5/user/query-api; OKX account config; Kraken per kr-design. It polls every 900 s and before GO LIVE and any activation.
  - Withdrawals, transfers, any non-futures write, or an unknown state on any key refuse every risk-increasing write on every venue.
  - NTC.WITHDRAWAL_PERMISSION_DETECTED mirrors it, and reductions pass.
  - Resuming needs his act on the safe-box page after the permission is off.
- **LIVE consent.** The GO LIVE press happens on the safe-box page (tcp/844): the same package of 8 facts, computed by sbox from its own reads, and one press. sbox records the consent; core mints the lva_ (AMENDMENT 3) from sbox's consent record and keeps its voiding rules. The core.sock verb live.go is removed.
- **STOP.** STOP LIVE, Emergency Stop and every STOP button set HALT in sbox from any peer (core, portal, deploy, sictl, root) and stop core. HALT clears only with his act on the safe-box page.
- **Venue switches.** START buttons open the safe-box page. STOP buttons act at once.

**5. TASKS TOUCHED.**
- **E0:**
  - contracts AR-SB-01 (trader_safebox imports no trader*), AR-SB-02 (no trader* module imports trader_safebox; the temporary grant TMP-SB-L6 is pinned until SI9) and AR-SB-03 (outside trader_safebox, no import of cryptography signing or AEAD primitives, smtplib or the vault);
  - test_exec_static gains "no module outside trader_safebox signs or builds a signature, APIKey, Authent or listenKey header";
  - test_no_withdraw_path also scans the union of the gate allow-list.
- **E1:**
  - venue_models.py gains GateEnvelope, built from the P4 AMENDMENT 8 ApprovedOrderIntent fields (origin, reference_symbol, authority_ref and kind, declared stop, worst_entry_price, target_leverage, margin_type, ceiling_set_sha256, guard_facts_sha256), plus GateOutcome and GateRefusal;
  - OWN_CLIENT_ID_RE appends the roles gps (guard protect stop) and gfl (guard flatten);
  - append-only codes: EXCH.GATE_REFUSED, NTC.GATE_DOWN, NTC.SAFEBOX_KEY_MISSING.
- **E2:** plan_dispatch builds the envelope. Risk-increasing plans are LIMIT-priced at worst_entry_price or better. A protective plan never sends a stop looser than the declared stop.
- **E4:** dispatch rows gain gate_request_sha256 and sign_ts. sbox state never enters core.db.
- **E5:** the EmergencyJournal is unchanged. Emergency mode signs only through the gate. With the gate down it records NTC.GATE_DOWN and exits HALTED; exchange-side stops and the guard's backstops B1 and B2 remain.
- **E6:** FakeBinance (and FakeBybit, FakeOKX, FakeKraken) also serve the safe box's loopback suites.
- **E7:**
  - the production write transport is NOT built in core. Core's write path ends at SignedVenueClient (trader/adapters/base/sbox_client.py) over sbox.sock;
  - signing.py, RequestSigner and HttpRequestSigner (AMENDMENT 4, MV5) leave core's runtime and live in trader_safebox;
  - the stale keep-alive measurement and the CONNECT = NOT_SENT and WRITE/READ = INDETERMINATE rules are implemented in the gate's own client (SI5), with the same tests;
  - the canary-key test applies to sbox.
- **E8:**
  - BinanceTradeFace and BinanceReconReads (and the MV17 and MV18 faces) build WriteRequests and call the gate;
  - trade_transport_settings builds core settings with no write target;
  - license.py and LiveLockOpen stay in core: no write is even requested without them;
  - LG-6 is extended: with phase_gate rows 1..5 only, gate.write is never called.
- **E9:** listenKey through stream.listen_key; the Bybit, OKX and Kraken private streams through stream.attach; DELETE stays refused.
- **E11:** dispatch follows section 2. The RateGovernor stays in core, reads the rate headers the gate returns, and sits below the gate's hard caps. A gate refusal is never retried. The kill-test crash points gain CP-SBX (sbox killed after the send and before the reply).
- **E12:**
  - placement is unchanged;
  - PROTECT, TAKE_PROFIT, TRAIL, REDUCE and CLOSE always pass the guard;
  - CANCEL_PROTECT passes only when another verified stop covers at least the position at an equal or tighter price, or a full reduce-only close is in flight (the protection floor);
  - a looser stop is risk-increasing and needs the full Risk chain and authority;
  - settings writes carry a SETTING envelope, with ISOLATED only and modes only toward the required ones while flat;
  - Recon and Guard adopt gps and gfl orders as OWN.
- **E13:**
  - start step S0 "vault state" becomes "safe-box state": READY, KEY_MISSING, UNRESTORED, HALT or LIVE_OFF. No signed read happens before READY;
  - OperatingFacts.withdrawal_permission_detected = the guard fact OR this plan's own poll (made through gate.read);
  - sbox's view differences are reported in recon.report and are rollback trigger S1.
- **E14:**
  - the gate refuses MARKET risk-increasing orders, so exec.entry.market_as_capped_ioc is fixed true on LIVE and PAPER, so that paper measures what live does;
  - the maximum-slippage cap stays in core;
  - every TWAP slice and IOC or FOK cap passes the guard (G12 price band);
  - the AMENDMENT 1 WebSocket-API secondary order path is NOT built in core; it is a later safe-box candidate that needs his approval;
  - connection failover is sbox's spare connection (P10 K7 and OP13 move into the gate).
- **E15 and E18:** unchanged and keyless. PaperVenue never reaches sbox.
- **E16:**
  - LiveGate condition (2) also needs GuardFacts.live_on;
  - the GO LIVE page of the portal becomes a link to the safe-box page;
  - STOP LIVE goes to sbox and to core from any peer;
  - with sbox down, emergency mode reports, relies on the exchange-side stops and on the supervisor restarting sbox.
- **E17:**
  - limits.set for the keys of P4 AMENDMENT 8 M1 is refused on core.sock with "edit on the safe-box page";
  - risk.resume for HUMAN-only trips leaves core.sock;
  - venue.start and the MV22 venue.key.* verbs leave core.sock (they are served by the safe-box page); venue.stop stays and also sends venue.stop to sbox;
  - SMTP sending moves to sbox (mail.send), and P17 notify/smtp.py is retargeted to trader_safebox/mail;
  - the peer matrix adds sbox.sock;
  - new read verb safebox.status;
  - "no plaintext-credential verb" (AMENDMENT 4) stays.
- **E19:**
  - kill tests add sbox: kill -9 before gate.write, during it, and after the send but before the reply;
  - live_writes_enabled is measured at the gate's egress spy;
  - new exit key categorical_gate_refusals = 0 in every campaign;
  - container checks C-SB1..C-SB10.
- **H3** adds the gate adversary: envelope mismatch, parameter smuggling, unicode and encoding tricks, oversize frames, peer spoofing, mail.send imitating a safe-box e-mail, timing.
- **H5** adds the gate mutations. **V** adds: "no signer and no vault in any core module; core sends no signed or non-GET request to an exchange host".
- **AMENDMENT 4 items moved into the safe box:** the MV9 and MV10 signers, the MV22 sealed intake and key generation, and the venue key permission check. vau_ minting stays in core but requires sbox's VENUE_ACCOUNT baseline.

**6. KEYS** (section 13; class H, AI NEVER, HUMAN rows only, "proposed default, to be calibrated by evidence"):
- exec.gate.write_timeout_ms 6000;
- exec.gate.read_timeout_ms 6000;
- exec.entry.market_as_capped_ioc is fixed true and no longer adjustable.
- guard.* values are NOT core configuration; they live in the safe box.

**7. LATENCY.**
- Laptop (2026-10-16, two independent measurements): Ed25519 sign about 30 us p50; RSA-2048 about 0.5 ms; HMAC about 2 us; a guard-like check 12-30 us.
- On the router (×5-6.3) the gate adds at most 1.5 ms p99 per Ed25519 or HMAC write including the socket hop. Bybit's RSA costs about 3-5 ms wherever it is signed. Both are measured in SI5 and SI10.
- The brain AMENDMENT 4 target "below 1 ms at p99" applies to core-side local work (lookup, trigger, RiskGate). The gate is part of the P10 K6 (b) router budget of 25 ms frame-to-bytes.

**8. MUST NOT.**
- Never add a verb that returns secret material, a signature or signed bytes.
- Never let core build signed URLs, queries or bodies.
- Never import trader* in trader_safebox.
- Never build a WebSocket order path in core.
- Never add a safe-box dependency without his approval.

**9. UNCHANGED.**
- AMENDMENTS 1-4, except where sections 4 and 5 above move GO LIVE, limits.set, the key verbs, SMTP and the WebSocket API path.
- Idempotency, protection first, the exchange as the source of truth, and no dead-man switch.

### 6.C OTHER HAND-OFFS (short texts for the lead to append to the owning plans)

- **LX AMENDMENT 6 (2026-10-16, SAFE BOX).**
  - L6 builds the vault as trader_safebox/vault (SI3) with the temporary grant TMP-SB-L6.
  - L8: core gets no fd 3 after SI9.
  - L9:
    - ROLE=sbox and ROLE=workshop;
    - uids 1007 sictl, 1010 sbox, 1011 sbgk, 1012 sbweb, 1201-1206 coders, 1210 bench, 1211 mirror, 1212-1213 shadow, 1221-1226 testrun;
    - the vault key moves to the trader-sbox env;
    - the trader-vps entrypoint exits 78 on TRADER_VAULT_KEY*;
    - the wrappers run in trader-sbox.
  - L10: trader-release gains si-install, activate --canary, promote, rollback, repo-receive and repo-export; services start from the resolved release path (H-SI-02); prune keeps 10 plus LKG.
  - C1-C2 are re-pointed to C-SB1..C-SB3.
  - Kit: the sbox and workshop blocks, the WireGuard line to 172.31.2.2 tcp/844, and the relay policy route for 172.31.2.2.
- **MV ADDENDUM (2026-10-16, SAFE BOX).**
  - The MV5 signer implementations live in trader_safebox/sign; MV9 and MV10 keep their key-type decisions.
  - MV17 and MV18 build WriteRequests; their tables are planning SUBSETS of the safe-box allow-list.
  - MV19 private streams go through the sbox relay.
  - MV22 sealed intake and the connect wizard are served by the safe-box page (T-MV-03 closed).
  - MV29 drills go through the gate.
  - The split-egress addendum becomes "the sbox address through the relay".
  - MV17 must not use batch endpoints.
- **Brain AMENDMENT 6 (2026-10-16, SAFE BOX and SI).**
  - B6 runners send attest frames (4.7) to /run/trader-attest/attest.sock for FINAL, RISK, BULL, BEAR, ARMING, DRILL_CONSENT and CODE_REVIEW results.
  - B2: the FINAL and arming schemas embed the frozen AuthorityStatement v1 sub-object.
  - B8: the charter core block is stored in sbox (charter.get) and placed first; prompts.py composes the core rules plus the validated additions; registration happens when the decision is journaled.
  - New call kinds ENGINEERING and CODE_REVIEW, both in lockdown with no tools.
  - B7: CODING and REVIEW budget lanes below decisions.
  - B11: the sign-in flows also serve the workshop coder accounts.
  - B10: egress also blocks the Kraken hosts.
- **P10 AMENDMENT 3 (2026-10-16, SAFE BOX).**
  - OP13 SpareWriteConnection lives in the gate.
  - K6 (b) includes the gate; K6 (a) is unchanged.
  - The trigger and fast paths are CORE class.
  - Missed-opportunity reasons gain GATE_REFUSED and GUARD_BLOCKED.
- **P12 AMENDMENT 2 (2026-10-16).** The shadow engine (BT-20 = LE9) also serves the SI shadow twins (SI21). BACKTEST and SIMULATION use the pinned CeilingView fixture.
- **P17 AMENDMENT 3 (2026-10-16, SAFE BOX).**
  - FN4: the GO LIVE page, the ceilings and settings Save, resumes and START move to the safe-box page; the portal keeps the displays and the links.
  - FN12: the sender moves into sbox; core uses mail.send.
  - FN13: the Updates page becomes النسخ المنشورة within "التطوير الذاتي".
  - FN16: the key gate facts come from sbox.
  - FN17: the CA private key lives in sbox.
  - FN18 covers uids 1007, 1010-1012 and 1201-1226.
  - FN19 and C9 are amended by readme :173: the SI package path is automatic outside the safe box.
  - FN31: G0 "safe box READY"; the stage from the sbgk token; the G8 refinement for SI releases; the si peer.
  - FN32: .tbk1 is encrypted to sbox's X25519 public key.
  - FN33: watch.rsc checks sbox /healthz, so an sbox outage still produces a RouterOS e-mail.
  - FN34: the wizard steps "pair your phone with the safe box" and "trust the sbgk and bench keys".
  - FN35 runs together with SI28.
  - New portal page "التطوير الذاتي".
- **LEARNING AMENDMENT (2026-10-16, SI).**
  - N8 becomes "code changes only through the self-improvement pipeline; automatically outside the safe box".
  - The governance code (LE10 ChangeGate, ProbationMonitor, RollbackGuard, PromotionDesk) is CORE class.
  - The DSR worked example (SR0 0.1132, DSR 0.9004) and the PBO all-noise ≈ 0.5 goldens become frozen invariants in tests/invariants.
  - Every record carries release_id.
  - L12 strategy plugins arrive as LIGHT releases and trade only after the learning gates.
  - Working limits stay at or below the guard steps.
- **KR hand-off.** The Kraken write table, signer, private WebSocket relay and permission read (Withdrawal API "No Access") are safe-box modules. Their tasks follow kr-design's numbering and land in SI2, SI4, SI5 and SI6 as data rows.
- **H-SI-02 to H-SI-08** (named in the tasks above):
  - per-service resolved release paths;
  - the linux_gate per-test durations;
  - the P4 R9 m_release-free canary (the guard enforces it);
  - the P5 CIJ hook (SI21);
  - the P17 FN31 si peer and G8 refinement;
  - H3 recording durations and RSS;
  - the 600 s nested Hypothesis timeout re-budgeted from a measured factor.
