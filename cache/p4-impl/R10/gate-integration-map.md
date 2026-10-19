# R10 gate integration map

Status: read-only preparation in the same task. Frozen code checkpoint: `0e51dc8c976cf2bd6ea911e446dd69eb8f831f0a`. R9 Docker `P4-R9/run-0002` is running according to the parent session; this document grants no R9 acceptance and implements no R10 code. All API additions below are proposals, explicitly distinguished from existing interfaces.

## Adopted scope and precedence

- `.cache/p4-design/PLAN.md:1043-1111`: R10 gates/family examples, D1-D7, P3/P7/P8, replay, code-example coverage and mutation list.
- D-16 at `PLAN.md:181-185`: recompute Phase 3 entry gate; DEGRADED still permits entries; reject excluded/provisional/aged quality and unjudged books without a fresh depth sample; candidate AND every held instrument.
- D-17 at `PLAN.md:188-193`: TradFi unknown/closed sessions and pre-close cutoff prohibit new entries. The existing session size multiplier does not implement these prohibitions.
- Amendments 1-3 at `PLAN.md:1527-1563`: volume/spread/listing gates, measured-vs-proxy liquidity, explicit inactive integrity gate, and registered AI authority. MANUAL needs no brain authority and still obeys other risk rules (`risk_intent.IntentOrigin`).
- Amendment 5 at `PLAN.md:1598-1601`: venue activation, immutable trade venue binding, coin mapping, and authority on `reference_symbol`.
- Amendment 8 R10 at `PLAN.md:1762-1771`, SI `.cache/si-design/PLAN.md:2589` and SI G2/G3/G16/GV-0 around lines 625-671: safe-box/virtual source isolation, withdrawal rules, canary and source-aware gates.
- Amendment 9 at `PLAN.md:1811-1821`: retain R7 measured collateral in reports; R9 cap view removes COLLATERAL rows but ordinary hedge contracts remain. R10 adds no new collateral rejection and must not undo those semantics.
- The later A8/SI numeric values and scoped automatic stops supersede obsolete earlier plan defaults. Do not revive D-06's old universal HUMAN-resume rule or earlier leverage/ceiling defaults.

## Existing raw facts and exact gate mapping

The inputs are frozen models in `src/trader_domain/risk_inputs.py`. Unknown booleans are `None`, never permission to pass. Use `InstrumentKey(segment,symbol)` throughout, not bare symbols; a failed Bybit BTCUSDT fact cannot be replaced by a Binance BTCUSDT fact.

| Raw source | Required R10 predicate / result | Existing implementation boundary |
|---|---|---|
| `AccountState.modes.one_way/single_asset_ok` | Both exactly True; otherwise `RISK.ACCOUNT_MODE_UNSUPPORTED` | Current R9 does not provide the complete R10 mode gate. `AccountModes.of_flags` is the adapter helper. |
| `AccountState.modes.trading_locked` | Exactly False; True/unknown closes with `NTC.EXCHANGE_DEGRADED` | Read candidate paying venue. |
| `AccountState.reconciled` | True; false gives `NTC.RECONCILIATION_PENDING` | R9 book arithmetic also checks reconciliation and freshness, but that late generic refusal does not replace R10's specific code. |
| `AccountState.as_of_utc_ns` | `0 <= now-as_of <= recon.account_max_age_ms*1e6`; absent/stale/future account => `RISK.CALC_FAILURE` | Reuse `EvaluationPolicy.book_terms.max_account_age_ns`, already sourced from this key. Preserve scope-specific R7 rules. |
| `OperatingFacts.ai_available` | False/unknown => `NTC.AI_UNAVAILABLE` | Global fact; do not turn MANUAL's authority exemption into an exemption from every other gate. |
| `OperatingFacts.db_ok/audit_ok` | Must be True; failures => `NTC.DB_CORRUPTION` / `NTC.AUDIT_UNWRITABLE` | Audit persistence itself remains R11; the R10 fact is a precondition only. |
| `OperatingFacts.malformed_ai_response` | Must be False; otherwise `NTC.MALFORMED_AI_RESPONSE` | Unknown fails closed. |
| `VenueOperatingFacts.network_down/exchange_degraded/exchange_inconsistent` | Each must be False; otherwise the corresponding `NTC.NETWORK_DOWN`, `EXCHANGE_DEGRADED`, `EXCHANGE_INCONSISTENT` | Only the applicable venue; do not spread one venue's transient outage globally. |
| `VenueOperatingFacts.reconciliation` | CLEAN; PENDING => `NTC.RECONCILIATION_PENDING`; FAILED => `NTC.RECONCILIATION_FAILED`; unknown closes | The precise code for a wholly missing venue operating row should be pinned (`NTC.VENUE_STATE_UNKNOWN` is already in the catalogue), not accidentally become an exception. |
| `VenueOperatingFacts.position_unknown(key)` | Candidate/affected held instrument unknown => `NTC.UNKNOWN_POSITION_STATE` | It binds the venue and symbol; not a global bare-symbol list. |
| `VenueOperatingFacts.clock_usable` | Exactly True, otherwise `NTC.CLOCK_SKEW` | No host clock recovery/read in L0. |
| `VenueOperatingFacts.withdrawal_permission_detected` | True => `NTC.WITHDRAWAL_PERMISSION_DETECTED` on every book; guard and P5 facts are an OR | PAPER's unknown safe-box permission is allowed; it does not erase a real positive P4/P5 detection. Unknown P5 fact remains fail-closed per the operating-fact contract; do not confuse it with virtual `PermissionState.NOT_CONNECTED`. |
| `InstrumentRiskSpec.family` / limits / ceiling | Known family, allowed by hard limits and ceiling => otherwise `RISK.FAMILY_NOT_ALLOWED` | Preserve current R9 family caps; UNKNOWN does not become allowed merely by malformed input. |
| `InstrumentRiskSpec.status` | Only TRADING; any other raw/unknown status => `RISK.SYMBOL_NOT_ACTIVE` | PRE_DELIVERING blocks increases while reductions bypass. |
| `InstrumentRiskSpec.entry_side_blocked(direction)` | False required; otherwise `NTC.SYMBOL_REDUCE_ONLY` | Resolve held side for ADD/widening and working-entry side for REPLACE; do not invent sizing/order fields for management. Unknown control text blocks both sides. |
| `delivery_ms` | Quarterly: known delivery sufficiently far away; within adopted cutoff => `RISK.DELIVERY_TOO_CLOSE` | Compare `now_utc_ns` with `delivery_ms*1e6` exactly, never a local date/time. Missing required delivery is unknown, not perpetual. |
| `MarketFacts.sessions`, `sessions_as_of_utc_ns`, `spec.session_group` | TradFi current segment unambiguous, matching group, known/fresh, not NO_TRADING, and outside pre-close cutoff => otherwise `RISK.SESSION_CLOSED` | `session_at` returns None for absent/overlapping coverage. Segment interval is `[start_ms,end_ms)`. Existing `session_multiplier` only reduces size. |
| spec, chosen bracket, fees, mark, index, funding | Missing/inadmissible/stale required facts => `RISK.CALC_FAILURE` | `best_bracket_table` selects admissible real tables ahead of synthetic, newest real first, signed-read tie-break. LIVE never uses synthetic. Funding signed values may be zero/negative; missing required funding differs from a valid zero. |
| `MarketFacts.quality`, `RiskInputs.global_quality` | Recompute Phase 3 gate; see next section; preserve every original NTC code | `gate_open` is recorded evidence, never authority. |
| `LiquidityFacts.source/volume/top/depth`, `spec.onboard_ms` | Inadmissible proxy or missing/stale required liquidity => `RISK.LIQUIDITY_UNKNOWN`; absolute volume below minimum => `RISK.VOLUME_TOO_LOW`; spread above family maximum => `RISK.SPREAD_TOO_WIDE`; younger than listing cooldown => `RISK.LISTING_COOLDOWN` | R9 already clips volume share/depth share/impact. Keep those caps; R10 adds preflight refusals. Fresh depth for D16 is distinct from size clipping. |
| IntegrityFact plus explicit HUMAN enable setting | Default inactive while producer absent, report inactivity; enabled+flagged blocks entries, missing/stale enabled input fails closed | `IntegritySource` port and `IntegrityFact` exist; enable key/policy and emitted code do not exist. Do not invent a new code without append-only glossary/catalogue work. A2 explicitly exempts protective moves. |
| MV activation and coin mapping | `RISK.VENUE_NOT_ACTIVE`, `RISK.INSTRUMENT_UNMAPPED`; trade route mismatch => `RISK.VENUE_MISMATCH` | `venue_binding_code` exists; `coin_map.py`/`venue_state.py` and corresponding RiskInputs facts do not yet exist. A spec's presence is not proof of activation or approved alias mapping. |

All active gate codes must be collected then deduplicated in existing `catalogue_order`, with a deterministic primary code. Preserve NTC names/values verbatim through `RiskCode(code.value)`; never rewrite a producer's four Phase 3 codes into a generic substitute. For a forged internally inconsistent quality projection with closed recomputed state but no producer NTC, fail closed and explicitly report the inconsistency (recommended existing `CALC_FAILURE` plus any authentic provided NTC); do not silently APPROVE or fabricate a new Phase 3 code.

## Quality and timing contract

`market_quality.entry_gate_open(state,global_state)` permits exactly FRESH, QUIET or LAGGING with global OK or DEGRADED. STALE, GAP, DESYNC, CROSSED, INVALID, DISCONNECTED and UNKNOWN close; global NO_TRADE/UNKNOWN close. The same decision must be implemented independently in the verifier from the raw state vocabulary, without importing the gate evaluator or a risk calculation helper.

For the candidate and all held instruments in the evaluated book/scope: require a matching MarketFacts/quality row, not excluded, not provisional, and quality age in `[0, verdict_max_age_ns]`; check global quality age too. Evaluate a sorted set of keys; each held key must be covered even when the candidate quality is perfect. Include working-entry/reservation keys when they are required by the R7 cap snapshot; the original D16 minimum says candidate+held, so widening the gating scope to every dormant reservation should be justified rather than accidental.

If `book_judged=False`, a matching fresh measured depth sample is required even if the stored `gate_open=True`; validate its actual bid/ask and side completeness/band, not just timestamp existence. A2/H5 proxy admission still applies. Do not use a zero-quantity fabricated sample as proof of a usable book. `book_judged=True` does not excuse stale quality or other missing required market facts.

Use `RiskInputs.now_utc_ns` as the sole evaluation time. `SymbolQuality.of`/`GlobalQuality.of` project Phase 3 monotonic timestamps into UTC using the caller's clock state; they do not perform that conversion themselves. The R11 collector must pin one clock state and one `now` per snapshot. R10 must not compare UTC risk ages directly against the hub's monotonic `as_of_mono_ns`.

Known settings already registered:

| Policy input | Existing source | Adopted relation |
|---|---|---|
| account age | `recon.account_max_age_ms` / BookTerms.max_account_age_ns | future fails; equality passes |
| quality age | `risk.inv.verdict_max_age_ms` / RiskMethod.verdict_max_age_ms | future fails; equality passes; do not confuse with executable verdict lifetime |
| executable verdict lifetime | `exec.risk.max_verdict_age_ms` / current EvaluationPolicy.verdict_max_age_ns | This is currently used to expire an approval; inspect collector naming before reusing it for quality. |
| spec age | `data.max_age_ms.instrument_spec` | field absent from current EvaluationPolicy; convert to ns explicitly |
| unjudged-depth age | `data.max_age_ms.depth_snapshot` | field absent from current EvaluationPolicy; registry wording is 'at most', while D16 says 'younger than'; pin equality case and document chosen reading |
| guard/bound age | `risk.guard.facts_max_age_ms` / EvaluationPolicy.max_guard_age_ns | `0<=age<=max`, LIVE unavailable => NTC.GUARD_UNAVAILABLE; virtual failure must not emit that LIVE-only code |
| authority margin | `risk.guard.authority_margin_ms` / EvaluationPolicy.authority_margin_ns | both created and now strictly before expiry-margin; equality rejects |
| intent age | `exec.intent.ttl_s` / EvaluationPolicy.intent_ttl_ns | future fails; equality at max passes |
| liquidity ages | existing R9 BookTerms.max_price_age_ns; depth has its own registered setting above | Distinguish the borrowed R9 cap horizon from R10's actual depth freshness policy before implementation. No new guessed defaults. |
| schedule/operating/fee/real-bracket age | timestamps exist; no dedicated adopted limits found in the inspected R10/current registry | Need an explicit mapping to an existing documented limit or a scoped policy field and recorded design rationale. Never silently treat None/future/ancient values as current. Synthetic non-live bracket has None timestamp by design. |

Delivery/pre-close and listing cooldown use integer ns or exact rational conversions. Prefer `remaining_ns <= cutoff_s*1e9` rejection for the literal 'within' cutoff, with tests exactly on and one ns outside; preserve the chosen recorded interpretation. A spec with onboard_ms in the future must not pass a cooldown by signed-age confusion. Current session is start-inclusive/end-exclusive. Require schedule horizon sufficient to establish the next relevant NO_TRADING transition; a missing future horizon is not evidence that no close approaches.

## Guard source, authority, withdrawal and virtual books

Existing `GuardFacts` has no source or book field. `EvaluationPolicy` carries guard/ceiling/bound but no provenance for which producer supplied them. `paper_guard_facts(PaperAccount,CeilingView,PaperSteps,canary)` accepts no LIVE GuardFacts; PaperAccount rejects LIVE. It computes virtual balances/losses/headrooms/counts/gap and retains own persisted latches. Its registry of authorities comes from the virtual account, not from a copied LIVE registry. Only the optional canary block may cross from live state into PAPER. This function returns the same untagged GuardFacts wire type, so R10/R11 need explicit source/book metadata outside the wire parity model.

Proposed immutable source metadata: `GuardFactsSourceKind` with SBOX_CLIENT and VIRTUAL_ACCOUNT, plus book and virtual-account identity/hash when virtual; optional canary source/status (`SBOX_LAST`, `CIJ`, `UNAVAILABLE`), and an explicit canary-other-venues policy (`TRADE_AT_CAP`, `PAUSE`). These are proposal names, not existing APIs. Hash all consumed values into EvaluationPolicy.policy_hash and the eventual gate evidence. A tag is not cryptographic authenticity: R11 must obtain it through the correct typed producer; do not claim a caller-set enum attests safe-box provenance.

- LIVE: require SBOX_CLIENT, fresh GuardFacts, target venue present and restored/fresh, live_on, no halt/global latch/sbox_unstable, started venue switch, no entry block/daily latch/active drawdown rest; fast latches gate the applicable fast path. Preserve current stricter R9 checks until their exact path applicability is reviewed against G10 (do not loosen during R9 acceptance). R10 returns GUARD_UNAVAILABLE or GUARD_BLOCKED with evidence rather than relying on late CALC_FAILURE.
- LIVE withdrawal: guard permission OR P5 detection. ON on any connected venue blocks every venue unless a valid WITHDRAW_PERMISSION_OTHERS record covers the target and the target is not the ON venue. UNKNOWN blocks its own venue only; NOT_CONNECTED is excluded. SI retains OFF up to its specified failed-read grace in the producer; P4 consumes the resulting fresh state and must not extend it itself.
- The wire has HumanResume(kind,scope,at_ns) and permission_read_at_ns but lacks an explicit ON-event generation covered by a resume. Repeated reads of an already-ON venue are not equivalent to a new ON on another venue. Do not implement invalidation by naively comparing every latest read timestamp to resume time. Require current producer-valid resume semantics or a new explicit attested generation/validity fact; document this dependency.
- CANARY PAUSE: only evidence venue can increase; TRADE_AT_CAP retains all started venues with the guard's cap/count. Existing CanaryFacts carries active/evidence/cap/count, but not the other-venues policy. Carry the adopted policy explicitly from the mirror; do not infer PAUSE from absent rows.
- PAPER/BACKTEST/SIMULATION/twins: require own virtual-account source. Never apply LIVE live_on/switch/entry-block/latches/balances/headrooms/counts/withdrawal UNKNOWN to these books. NTC.GUARD_UNAVAILABLE never applies. Canary alone comes from the last safe-box snapshot (or CIJ for twins); absence => inactive and explicit evidence 'guard facts: PAPER (sbox unavailable)'. Valid proxy liquidity and LAB_ASSUMED_ARMED authority remain BACKTEST/SIMULATION-only.
- Own virtual daily/total latch, future drawdown rest and applicable fast latch MUST still prohibit increases after headroom recovers. These are virtual historical gates, not imported LIVE fields. Saved regression-only draft `.cache/p4-impl/R9/paper-virtual-guard-gates.patch` proves the gap and expects GUARD_BLOCKED. Integrate it during R10 with source-aware virtual predicates; the A8 wording 'LIVE-only gates' must not be read as permission to ignore the book's own persisted stops. Pin the virtual code/evidence interpretation explicitly before production patching.
- Registered AI authority: current evaluator/verifier already bind reference_symbol, kind, exact expanded scope/sides/exclusions/expiry, authority factor once, created and now strictly before margin. Preserve this independent implementation. Do not copy the LIVE registry into a virtual snapshot merely to get a test approval. Reduce/close/tightening bypass authority; MANUAL is exempt from brain authority only.

## Integration shape and deterministic boundary

Proposed pure API:

```python
evaluate_gates(intent, inputs, limits, state, policy) -> GateReport
```

`GateReport` should contain catalogue-ordered codes plus immutable, deterministically ordered gate evidence (including inactive integrity and virtual-source availability). Its open status is derived from codes, not an independent trusted Boolean. GateReport is an output/evidence object; a caller-provided report must never replace checks of raw facts.

Add explicit GatePolicy/source settings to EvaluationPolicy (or a nested immutable object) and bind them in policy_hash. Reuse existing hard-limit values; do not duplicate them in a second unchecked cap policy. At minimum the current shape needs spec age, depth age, guard source/book/canary availability and policy, and integrity enable/source freshness policy. Activation/coin-map facts need proper typed MV2/MV3 inputs; no implicit 'present spec means ACTIVE/MATCHED'. Dedicated timestamp rules with no adopted numeric producer stay documented dependencies, not fabricated defaults.

Control flow:

1. classify_effect and return reductions BEFORE every new gate/clock/market dependency, as today.
2. For risk-increasing requests, collect gate codes from raw facts before duplicate-prior return AND before statistics/size/search. Keep collecting active codes deterministically; do not stop at first NTC. Retain the current state/technical _early_codes and union external policy.gate_codes as supplemental closures, not proof of open gates.
3. Reject closed gates with correct codes and no executable entry/protection approval. Report source/integrity inactivity without exposing implementation internals in product flows.
4. On open gates use the unchanged R9 full chain; liquidity cap clipping, A9 ordinary-cap view, exact LP/fences and requested-size rules remain.
5. Both independent `_Check` and `_ProtectionCheck` reconstruct applicable raw gate predicates. They must not call evaluate_gates, entry_gate_open, sizing/book/ceiling calculation helpers, or accept empty policy.gate_codes as proof. Enum/type imports are fine. Current `_shape`/`_management_shape` only require `not policy.gate_codes`; that seam is insufficient once R10 owns these rules.
6. Recheck/prior and internal dry-run candidate follow the same gates; public dry-run still strips executable approvals and reservation. R11 owns I/O, audit append, reservation and producer collection.

Applicability must be explicit per gate. R10's base gates cover risk increases including widening MOVE_PROTECTION (R9 full-chain rule). Liquidity sizing is for new entry commitments; widening creates no new entry notional/order. A2 explicitly excludes every protective move from the integrity gate. Do not replace these narrow rules with a blanket 'all actions' or 'all protective changes exempt'. Tightening/reduce/close/cancel remain in the unconditional safety path.

D1-D7/P7/P8 have a separate read-only audit owned by the entry helper. The integration hazard is already clear: `risk_records.plain` preserves tuple/array order and the current verdict/verifier uses the whole raw RiskInputs hash. Therefore reordering positions/reservations changes that hash today. Canonicalize semantically unordered snapshots consistently for verdict, prior equality, approval provenance and record construction; preserve chronological outcomes/candles/session segments and monetary input binding. Never solve D2 by omitting relevant raw fields from the hash. Map insertion order is already normalized by canonical JSON, but guard wire encoding order and all new source/evidence maps need the same review. Cross-reference the companion determinism audit when saved.

## Test and acceptance handoff (no tests run by this preparation)

The quality helper owns a separate P3/inverse/replay draft using the real aggregate builders, not handwritten gate_open flags as its only oracle. Minimum integration obligations:

- P3 states x global states, forged gate_open, excluded/provisional, future/old/equality timestamps; candidate healthy but one held key fails; matching segment identity and NTC union/order. Real PASS/QUIET/DEGRADED positive controls, not only rejections.
- Account mode/lock/reconciliation and every operating-fact false/None boundary; venue-local faults do not contaminate another venue; LIVE ON exception/UNKNOWN scope/canary policy; source mismatch and virtual persisted latches after recovered headroom.
- Volume absolute minimum equality/one-under, exact spread equality/one-over using cross multiplication (`TopSample.spread_above`), listing cutoff, measured/proxy source admission, and preservation of R9 clipping caps. Fraction oracles independent of gate helpers.
- Quarterly delivery exact cutoff and captured expiry; TradFi Saturday, ambiguous/missing/stale/group-mismatched schedule, segment end and pre-close boundary. Unknown family/status, stale spec, missing mark/index/funding/fee/bracket with proper codes. Synthetic real-source ranking and LIVE refusal stay pinned.
- Valid reducing/tightening intents approve with every NTC/trip/guard unavailable, no stats and missing/invalid market inputs. If NaN cannot inhabit the validated MarketFacts model, demonstrate the malformed model_copy fault deliberately and require early reduction bypass; never weaken validators to admit NaN fixtures.
- Prior approved answer cannot bypass newly closed gate with otherwise resealed/current data; deliberately forged executable entry AND management answers are independently refused with policy.gate_codes empty. Mutate only the entry gate and prove verifier catches it without sharing the helper.
- D1-D7/P7/P8 companion: byte-equal pinned record, subprocess hash seeds 0/1/4242 (not -I), hostile decimal context, permutations, saved DerivedInputs replay, benchmark/target-field absence and fixed-equity PnL variants. Avoid random/host time/uuid in outputs.
- `tests/integration/risk/test_replay_gate.py` wraps the existing `load_recording('weekend')` + real `Replay` driver (`tests/integration/marketdata/replay.py`); adapt its monotonic trace to UTC from one recorded clock, feed candidate and held facts, and assert codes/entry implications plus inverse protection behavior. Captured replay alone is not proof of every new policy boundary.
- CODE_EXAMPLES must equal emitted code set; append-only glossary/catalogue coverage for any new integrity code, never a test-local made-up string. Keep exactly three risk property files (R10's file 3 is test_engine_gate_properties.py).
- Kill M30-M37/M43/M90-M93 and the held-symbol/host-delivery-clock mutants with meaningful positive and negative controls; add A8 source/PAPER/canary mutants. Preserve independently proven equivalents honestly; never count timeout/infrastructure/equivalence as assertion kills.

First implementation step AFTER R9 acceptance: agree the typed GatePolicy/source/activation/mapping boundary and pin source-aware failing tests (including the saved virtual-guard regression), then implement pure evaluate_gates plus the separate verifier predicates. Do not begin R11 persistence/application plumbing or router deployment as part of this read-only map. Exact unresolved producers/settings above are acceptance debt, not permission to label R10 complete.
