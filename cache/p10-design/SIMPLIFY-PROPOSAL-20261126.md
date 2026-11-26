# SIMPLIFICATION OF THE PHASE 10-11 PLAN (2026-11-26) - APPROVED

STATUS: APPROVED by the user 2026-11-26 («كلها باستثناء الاولى»): every item verdict and recommendations 2-4 (external components, callbackRate cap 10%, routine reviews on the local model first); recommendation 1 (drop the hot-symbol tape) was REJECTED, so HOT-TAPE-KEPT-20261126 keeps it (see the items marked USER). Binding through AMENDMENT SIMPLIFY-P10-P11-20261126 at the end of .cache/p10-design/PLAN.md; decision record readme-answers PLAN-SIMPLIFY-P10-P11-APPROVED-20261126. Method: 5 readers and 5 independent skeptics (24 verdicts corrected, 12 missed items added); verdicts KEEP, SIMPLIFY, REMOVE, ALREADY_DONE (origin/main 2026-11-26), OBSOLETE.

Decided with the approval: External components of Phases 10-11, as approved for Phases 12-13: TA-Lib as a test-only comparison oracle for the RULE_CATALOGUE indicators; Hummingbot (TWAP, maker/taker, cancel-reprice) REFERENCE_ONLY with one recorded comparison (exits are reduce-only MARKET or LIMIT orders through P5). The callbackRate policy cap stays 10% although the exchange now allows 20%: the tighter limit. Routine 4-hourly MANAGE_DUE reviews of open positions go to the local model first; FAST-entry and event reviews stay on the external brains; the local model never counts toward ai_available (AI-HEALTH-LOCAL-NOT-COUNTED-20261122).

Totals: ALREADY_DONE 32, KEEP 130, OBSOLETE 46, REMOVE 2, SIMPLIFY 100 (310 items).

## Phase 11 tasks OP15-OP18 (plan lines 1920-2174)

Phase 11 (OP15-OP18) is the code that manages an open position: the stop, take-profits, trailing, time stops, funding exits, brain reviews, crash campaigns and the phase exit. These are real-money protections, so every rule stays. Most of OP15 is already on origin/main: the pure position-management code went in with commit 06583bd668 (manage_vocab.py, manage_eval.py, tests/unit/position with its own Fraction oracle and property file 3), and its mutants are recorded in .cache/claude-85437152/laneC/OPE-15.json. OP15 only needs its named wiring: P4's liquidation_price with a recompute after each funding (M10-43), P4 BookMetrics, and the ParamSpecs once LE2 is merged. The main cut is duplication. Phase 5 already owns protective replacement, the replace-gap and deadline campaigns, the 'trailing stop is extra' rule and the kill points before protection. P4 already owns the liquidation formula and its oracles. Phase 17 FN3 owns the Trading Center page. PR28 (origin/codex/p11-position-management, not merged) already holds a PositionManager and ReviewDue, so they should be requalified instead of writing a second copy, stripping PR28's self round-trip checks. On acceptance, the same standing changes as the approved P17-P20 and P12-P13 revisions apply: no emulated arm64 or container legs, each mutant once on x86, thorough runs once, and ONE x86 whole gate plus ONE router A/B run in the Phase 10-11 final train.

Final verdicts: ALREADY_DONE 5, KEEP 21, OBSOLETE 1, SIMPLIFY 19

### Items that change the plan (approved)

**P11/OP15-PARAM-RANGES: be_R range 0.5..2.0 and trailing start 1.0-3.0 R** (plan 1941, 1946) -> **OBSOLETE**
- Why: Later user decisions set floors: readme row 'Phase 10-11 plan and its defaults' (break-even at 1R, trailing after 1.5R) and the user's 2026-10-16 amendment cited in manage_eval ('break-even only after +1R, trailing only after +1.5R').
- Change: Change the ranges to be_R [1.0, 2.0] and trailing start [1.5, 3.0] R. This is already enforced on main.
- Protection that remains: Break-even never before +1R and trailing never before +1.5R; both floors are pinned by mutants A6-1 and A6-2.
- Evidence: origin/main manage_vocab.py:70 BREAK_EVEN_MIN_R = Decimal(1), :77 TRAIL_MIN_START_R = Decimal('1.5'); OPE-15.json mutants A6-1 and A6-2 killed; readme-answers row 198.

**P11/OP15-LIQ-ORACLE: A new Fraction oracle of Binance's isolated liquidation formula in tests/unit/position** (plan 1924-1925) -> **SIMPLIFY**
- Why: P4 is closed and owns the liquidation formula together with its Fraction oracles and goldens. PM-1 must use P4's function, so a second oracle of the same function duplicates P4's tests. It would also be Binance-only, while P4's tests already cover the multi-venue rows (P10 AMENDMENT 2).
- Change: Cut the new liquidation oracle. OP15 tests only that PM-1 consumes P4's value (a binding golden) and recomputes after funding (M10-43).
- Protection that remains: P4's liquidation goldens and Fraction-oracle properties stay. The PM-1 invariant stays, through PP-1 and the binding golden.
- Evidence: origin/main tests/unit/risk/test_engine_limit_properties.py:229 (Fraction oracles for liquidation buffer), test_risk_cash.py:603/696/716 (liquidation goldens), test_kraken_rows.py:148, test_risk_cash.py:980 (OKX).

**P11/OP15-F18: Settle from the docs whether isolated funding is taken from isolated margin, and write the drift golden** (plan 2002-2003) -> **SIMPLIFY**
- Why: The lane D review withdrew the docs answer (F18 is STILL UNVERIFIED). It can only be settled by a signed positionRisk read around a funding time. The conservative model (funding moves the isolated margin and the liquidation price) is safe in both cases.
- Change: Cut the documentation-settling step and the drift golden. Always recompute the liquidation price after each funding event (M10-43). Record the isolatedWallet reading before and after one funding time as an evidence row when P5's signed reads first run.
- Protection that remains: The liquidation price is recomputed after every funding, so the stop never ends up inside the buffer because of funding.
- Evidence: PLAN.md 2529-2537 (VERIFICATION 2026-10-23: F18 corrected to STILL UNVERIFIED; OP15 writes no drift-0 golden).
- SKEPTIC CORRECTION (SIMPLIFY -> SIMPLIFY): Cutting the docs step and the drift golden is right (lane D correction, PLAN 2529-2537). But 'the conservative model is safe in both cases' is false for RECEIVED funding. Adding received funding to the computed isolated wallet moves the estimated LP away from the mark. If the venue actually credits the available balance, that estimate is LOOSER than reality. Safe form: after each funding, recompute the LP from the venue-reported isolated wallet (ACCOUNT_UPDATE P.iw / positionRisk, validated external data) when present. Otherwise apply only PAID funding to the wallet and never received funding. PLAN:2429 stays open as an evidence row. Pin it with M10-43 plus one golden for received funding.

**P11/OP15-MUT: Mutations M10-29..M10-44** (plan 2005-2021) -> **SIMPLIFY**
- Why: Every listed mutant except M10-43, plus 17 extra ones (A6, LAD, PM1, PM6, PM7, M10-29b...), is already recorded as killed on x86 leg B.
- Change: Reuse the recorded kills. M10-43 runs once on x86 with the P4 binding. Any other mutant reruns only if its subject, killing test, import-graph affected set or refusal path changed (lesson 46). Check the restore by clean-tree identity, not by rerunning the gate.
- Protection that remains: Zero survivors; every safety mutant keeps a named killing test (L9).
- Evidence: .cache/claude-85437152/laneC/OPE-15.json fix.mutations (33 entries; M10-43 marked NOT APPLICABLE until the P4 binding).
- SKEPTIC CORRECTION (SIMPLIFY -> SIMPLIFY): The evidence does not hold. OPE-15.json fix.mutations reads 'named N failed; deterministic M failed' from driver.py: host runs (Windows) of the pre-merge lane-E worktree, not linux_gate leg B with a receipt, which L12 requires. In addition, the remaining OP15 bindings edit manage_eval/manage_vocab, which are the mutants' subject and import graph: the PM-1/P4 liquidation, the funding recompute, BookMetrics, ParamSpecs and PR28's continuous-funding change. Corrected: after the bindings land, run the OP15 list ONCE on x86 leg B. That is M10-29..44 including M10-43, plus the recorded extras and the two Kraken PM-6 mutants. No arm64, no second run. The October table stays as the map of killing tests, not as qualifying evidence.

**P11/OP15-ACCEPT: OP15 GREEN plus arm64; property file 3 at most 3 s at dev** (plan 2023) -> **SIMPLIFY**
- Why: Same standing change as the approved P17-P20 and P12-P13 amendments: no emulated arm64 leg.
- Change: Per task: the pre-gate plus the import-graph focused legs with a receipt. The goldens and determinism hashes run natively in the Phase 10-11 final-train router A/B run through --target. Keep the 3 s budget but measure it on the quiet x86 Linux leg (the recorded post-fix laptop run summed about 3.6 s while loaded). Never drop a property to meet it.
- Protection that remains: Determinism of the goldens is checked natively on the router; all properties stay.
- Evidence: p17-design/PLAN.md:2130 standing changes; p12-design/PLAN.md:1674; OPE-15.json fix.windows_result (property file wall 3.94-4.47 s, calls about 3.6 s).

**P11/OP16-FILES: ExitEngine module, manage_action repo, wiring, the PHASE_11 SCOPE-LATER grant row** (plan 2028-2033) -> **SIMPLIFY**
- Why: A runtime manager already exists on PR28 (src/trader/positions/manager.py, 907 lines: journalled prepare/dispatch/progress over P5's execution port), on branch origin/codex/p11-position-management, not merged, and based on main of 2026-10-27. A second exits.py would duplicate it. PR28 also contains in-process round-trip re-verification of its own TradeIntent objects (_checked_intent and _same_native, commit 8a87235651), which is the cancelled self-distrust class.
- Change: Build ExitEngine from PR28's PositionManager, requalified onto current main and P5's final ProtectionDesk and OMS. Strip _checked_intent, _same_native and their tests. Keep the manage_action durable record, journal-first recovery and the SCOPE-LATER grant row.
- Protection that remains: Durable management records with recovery, P5 idempotency and reconciliation, validation of external events, and the static scope rule that only P5 writes orders.
- Evidence: origin/codex/p11-position-management a578b26f43: src/trader/positions/manager.py, tests/unit/position/test_manager_runtime.py; commit 8a87235651 'reject corrupted native inputs' (_checked_intent and _same_native: model_dump, then revalidate an in-process object); merge-base 282b758e12 (2026-10-27).

**P11/OP16-REPLACE: Protective replacement (new before old, otherwise P5's replace gap) and move rate limits** (plan 2048-2051) -> **SIMPLIFY**
- Why: P5's ProtectionDesk.move_stop already does exactly this. With coexistence it places the new stop, verifies it inside protect.replace.max_gap_ms, then cancels the old one. Without coexistence it uses the safe-box zero-gap replace_stop. It refuses loosening and keeps the old stop if the new one fails. Phase 11 should not reimplement it.
- Change: ExitEngine only calls move_stop. It keeps just its rate limit: the minimum improvement is already in PM-3, plus manage.trail.min_interval_s. Drop the BX-PROBE-06 handling from Phase 11; it is P5's.
- Protection that remains: No gap without a verified cover, loosening refused, the old stop kept on failure: all in P5 code.
- Evidence: origin/main src/trader/execution/protection.py:1425-1514 (move_stop docstring and steps); tests/unit/execution/test_protection.py:324, 350; test_protection_closes.py:462, 506.
- SKEPTIC CORRECTION (SIMPLIFY -> SIMPLIFY): The verdict is right but the evidence is factually wrong. On main, move_stop WITHOUT coexistence does NOT use a zero-gap replace_stop. It returns PROTECTION_MOVE_NEEDS_REPLACE_STOP and touches nothing, because core has no gate.replace_stop (protection.py:1437-1443, :1467-1468; test_protection.py:462 test_move_without_coexistence_needs_replace_stop_and_touches_nothing). Corrected: ExitEngine calls move_stop only. Coexistence (BX-PROBE-06) and the sbox bridge stay P5's. ExitEngine must treat any not-applied outcome as 'old stop stays': no tighten_state_stop, a note, and never a close, because a tightening is impossible. Keep manage.trail.min_interval_s plus the PM-3 minimum improvement.

**P11/OP16-TESTS: OP16 tests** (plan 2077-2089) -> **SIMPLIFY**
- Why: Two tests duplicate P5 tests already on main: the replace-gap campaign and 'the exchange trailing order is additional and the fixed stop stays' (also killed at L0 by M10-44). The 1h/4h/8h funding intervals are L0 arithmetic.
- Change: Drop the replace-gap campaign; cite P5's. Make 'trailing is additional' one assertion inside the trailing golden. Cover the funding intervals with L0 goldens plus one integration case. Keep: a golden per action through the real ExecEngine on SimExchange, KS-01 inverse, AI_NONE, TradFi pre-close and delivery-day close, BTC-shock break-even, cluster drift, invalidation once with full quantity, stale state_ver, the manual position untouched.
- Protection that remains: Every ExitEngine-specific integration path is still tested; the P5 replace and trailing behaviour stays tested by P5.
- Evidence: origin/main tests/unit/execution/test_protection.py:324 (replace campaign), :409 (trailing additive), test_protection_closes.py:618 (deadline campaign); P5 PLAN 1531 (E12 tests).
- SKEPTIC CORRECTION (SIMPLIFY -> SIMPLIFY): Do not drop the replace-gap campaign. README Phase 11 (docs/README.md:226) names 'SimExchange campaigns: deadline, rejected stop, replace gap, INV-04' as PHASE 11 exit tests. SPEEDUP-13 item 11 removes exit rows only with the user's word on each one. Its subject here is ExitEngine's own frequent trailing and break-even moves through move_stop under faults (rate limit, handling of not-applied and failed moves, ManageState consistency), which P5's fixed unit campaign (test_protection.py:324) does not drive. The approved BT14 skeptic correction made the same point. Keep ONE ExitEngine-driven replace-gap SimExchange campaign on shared E19 campaign support, with the RC-U checker after each run; do not re-test P5's primitive. The other cuts stand: trailing-is-additive as one assertion in the trailing golden, funding intervals as L0 goldens plus one integration case, and add a Kraken CONTINUOUS_HOURLY case.

**P11/OP16-MUT: OP16 mutations** (plan 2091-2092) -> **SIMPLIFY**
- Why: Four of the six re-mutate subjects already killed elsewhere: trailing replaces the stop (M10-44, plus P5 add_trailing), a loosening accepted (M10-41/41b plus P5 LoosenPolicy.REFUSE), the time stop on the host clock (M10-38 plus the L6 static clock rule) and the funding sign (M10-39). In ExitEngine they would be equivalent mutants behind those guards (lesson 46).
- Change: Keep 'ExitEngine acts during a Guard emergency', 'a review directive applied without manage_merge' and add 'a stale state_ver accepted'. Each runs once on x86. Reuse the recorded kills for the other four.
- Protection that remains: Each safety rule keeps a killing test at the layer that enforces it.
- Evidence: OPE-15.json kills M10-38/39/41/41b/44; origin/main protection.py:1466-1468 (loosen refused).
- SKEPTIC CORRECTION (SIMPLIFY -> SIMPLIFY): Only two of the four drops are equivalent. 'Trailing replaces the fixed stop' and 'a loosening accepted' sit behind P5's ProtectionDesk: add_trailing is additive, there is no cancel of the only cover, and LoosenPolicy.REFUSE applies. Main already kills them (test_protection.py:409, :308, :446), so drop them. But 'time stop on the host clock' and 'funding sign inverted' hit ExitEngine's OWN new code: the timer scheduling and the mapping from events to ManageFacts. A late timer means a missed time stop, and a sign flipped while mapping a venue rate feeds L0 a wrong fact. M10-38/M10-39 mutate decide_manage, not that code. Keep both, plus Guard emergency, review without merge and stale state_ver, each once on x86.

**P11/OP16-ACCEPT: OP16 GREEN plus arm64** (plan 2094) -> **SIMPLIFY**
- Why: Standing change: no emulated arm64 leg.
- Change: Pre-gate plus the import-graph focused legs with a receipt. The native router run is part of the Phase 10-11 final train.
- Protection that remains: All tests still run, on x86 and natively on the router once.
- Evidence: p17-design/PLAN.md:2130.

**P11/OP17-FILES: ReviewDue (src/trader/plans/review.py), the brain ReviewV1 call, MANAGE pack, ReviewSink** (plan 2099-2104) -> **SIMPLIFY**
- Why: PR28 already holds ReviewDue (review.py, 724 lines: durable bound review batches, call reservations, outbox over the E4 journal, wakes, 30 min dedup, the effective expiry deadline), on branch, not merged.
- Change: Requalify PR28's review.py on current main instead of a second implementation, and strip any self-replacement checks found while doing so. The brain-side ReviewV1 call, the MANAGE pack and ReviewSink are still to build, with the brain package's owner.
- Protection that remains: Reviews are journalled and reserved before external calls; code exits never wait for them.
- Evidence: origin/codex/p11-position-management: src/trader/plans/review.py, tests/unit/position/test_review_due.py; commits 2e555072c2, 29e35c5bdb, c477258081.

**P11/OP17-TESTS: Wake goldens, quota properties, validator corpus, LATE answer ignored, AI_NONE HOLD plus alert, merge goldens** (plan 2123-2129) -> **SIMPLIFY**
- Why: The merge goldens are already on main. L8 caps Phases 10-11 at three property files and none of them belongs to OP17, so the quota 'properties' must be named tests.
- Change: Cite the existing merge goldens. Write the quota checks as named tests (never above the cap, FAST first). Keep the wake goldens, the validator corpus, LATE ignored (an older pack or a closed position) and AI_NONE HOLD with the alert.
- Protection that remains: Every review safety rule is tested.
- Evidence: origin/main test_manage_eval.py (test_a_review_for_another_state_version_is_ignored and the AMENDMENT 6 review ceiling tests listed in OPE-15.json fix.tests_added 18-27); PLAN.md L8 (622-626).

**P11/OP17-MUT: OP17 mutations** (plan 2131) -> **SIMPLIFY**
- Why: 'A review widens a stop' and 'an ADD from a review' are already killed at L0: M10-41, M10-35/36, and the type has no ADD.
- Change: Keep 'FAST entry review not queued at HEAD' and 'late review applied'. Each runs once on x86. Reuse the L0 kills for widen and ADD. If the brain-side validator is new, mutate it together with manage_merge once, because alone it is an equivalent mutant behind the merge (lesson 46).
- Protection that remains: Every review safety rule keeps a killing test.
- Evidence: OPE-15.json kills M10-35, M10-36, M10-41.

**P11/OP17-ACCEPT: OP17 GREEN and the brain lead's review** (plan 2133) -> **SIMPLIFY**
- Why: Codex now owns both the brain package code and Phases 5-20. The one integrated review of the Phase 10-11 train covers OP17's brain edits, so a separate lead-review step adds no protection.
- Change: Pre-gate plus focused legs with a receipt. The integrated review of the final train explicitly includes the brain-package diff.
- Protection that remains: Independent integrated review of every line before merge.
- Evidence: AGENTS.md section 2 (Codex owns 5-20); approved P7 revision (integrated review preserved).

**P11/OP18-KILLS: Process kills TP-D (fill before protection), TP-E (inside the trailing cancel-replace gap), TP-F (during a partial exit)** (plan 2154-2155) -> **SIMPLIFY**
- Why: TP-D is P5's protect-first-after-fill kill point (E19 CP-4/CP-4s plus the kill-9 loop). TP-E and TP-F are kills around Phase 11's own state (the trailing move and TP slice with cover resize). This follows the approved P19 FN25-T3 and FN29-K1 form: kill only around the phase's own new writes and reuse P5 E19.
- Change: Drop TP-D and cite P5 E19's evidence on the final-train head. Keep TP-E and TP-F as deterministic kill points through E19's real-kill harness.
- Protection that remains: Protect-first after a fill stays proven by P5. Phase 11's partial-exit and trailing states are proven crash-safe.
- Evidence: .cache/p5-design/PLAN.md:1742-1765 (E19 CP-1..CP-4s, kill loop, power-cut model); tests/integration/execution/test_crash_kill.py on origin/claude/p5-path-merge (not merged); p17-design/PLAN.md P19/FN25-T3 and FN29-K1.

**P11/OP18-POWERCUT: A virtual 24 h power-cut day with 3 router reboots** (plan 2156) -> **SIMPLIFY**
- Why: P5 E19's power-cut model already covers the order machine across outages: the venue keeps matching while core is down, the host clock jumps, protection comes first, resting entries are cancelled. What Phase 11 adds is its own state across a restart.
- Change: Replace the 24 h day with 3 single restart cases at Phase 11 states: trailing active; after a partial TP; a hard or soft time stop or funding window falling inside the outage. Each asserts protection first, the trailing state rebuilt from the exchange's algo orders, and the time stop honoured on the exchange clock after restart. Reuse E19's power-cut model.
- Protection that remains: Restart safety of every Phase 11 state; the order-machine restart stays proven by P5.
- Evidence: P5 PLAN 1756 (router power-cut model); approved P19/FN29-K1 (reuse P5 E19/H2 evidence); p12 BT14 'Phase 11 and Phase 19 reuse that evidence'.

**P11/OP18-THOROUGH: Thorough exit: three property files at 10,000 examples once, plus the full crash days** (plan 2168) -> **SIMPLIFY**
- Why: Property file 3's thorough run is already recorded. The trigger and scanner files are Phase 10's and get their thorough run at V10. Rerunning them unchanged is replay without a changed input.
- Change: Property file 3 runs thorough once at the phase verifier on x86, only if manage_eval or manage_vocab changed since the recorded pass. Reuse V10's runs for property files 1 and 2 unless their subjects changed. The full crash days run once.
- Protection that remains: Each property file has one recorded thorough pass on its current source.
- Evidence: OPE-15.json impl.windows_result (HYPOTHESIS_PROFILE=thorough, 10000 examples, green); PLAN.md L8.
- SKEPTIC CORRECTION (SIMPLIFY -> SIMPLIFY): The evidence does not hold. No thorough run exists on the current property file 3. The recorded HYPOTHESIS_PROFILE=thorough pass is in OPE-15.json impl.windows_result: a Windows-host run of the pre-fix tree (8 properties), before the fix round rewrote PP-1, changed PP-2/PP-3/PP-4 and added the PP-4 sequence test. The OP15 bindings will also edit manage_eval. Corrected: run property file 3 at thorough ONCE on x86 leg B at the Phase 11 verifier, on the final source. Reuse V10's thorough runs for files 1-2 only if their subjects are unchanged. The full crash days run once.

**P11/OP18-VIEWS: Trading Center management-state views** (plan 2147) -> **SIMPLIFY**
- Why: Phase 17 FN3 owns the Trading Center page (Positions tab with protection state, R now, liquidation price). The portal is React+TS (PORTAL-REACT-TS-20261108). Phase 11 view code would be a second UI.
- Change: OP18 supplies only the read model and `ctl manage status` (ExitProfile, MFE/MAE, R, the next time stop, trailing state, protection state). FN3 renders it.
- Protection that remains: Read-only display with no balance field; the data stays authoritative in core.
- Evidence: .cache/p17-design/PLAN.md:922-944 (FN3 Trading Center); PLAN.md:556 ('Phase 17 (portal): the read views of OP14 and OP18').

**P11/OP18-ACCEPT: OP18 GREEN plus arm64 plus container plus the thorough run, then section 7** (plan 2170) -> **SIMPLIFY**
- Why: Standing changes of the approved P17-P20 and P12-P13 amendments. Also, the README Phase 11 exit keys are not mapped anywhere in the plan.
- Change: No emulated arm64 or container leg. The phase exit is ONE x86 whole gate plus ONE router A/B run on the target container named in HANDOFF, on the same frozen commit, plus ONE integrated review. Map the README keys verify_deadline_breaches = 0 and campaign_runs = 1000 onto the OP16/OP18 SimExchange campaigns (fixed seeds, run once on x86, the RC-U checker after each run). Then section 7, in its own revision.
- Protection that remains: README Phase 11 exit keys, the whole gate, the native router run, integrated review.
- Evidence: origin/main docs/README.md:226 (Phase 11 keys); p17-design/PLAN.md:2130; ROUTER-AND-LAPTOP-TOGETHER-20261121.

**P11/OP18-MUSTNOT: Do not use data.binance.vision files; do not download anything** (plan 2172) -> **SIMPLIFY**
- Why: The data.binance.vision ban predates the approved archive mirror. The archive is now downloaded to the router under the user's approval, and FX-4 is already captured. 'Tests download nothing and read no .cache' (L11, L13) is still a real determinism rule.
- Change: Reword to: tests download nothing and never read .cache. Fixtures are checked-in, trimmed files and may be cut from the router's already-mirrored archive or tape.
- Protection that remains: Deterministic tests without network access.
- Evidence: readme-answers row 175 'Archive downloads approved'; MORE-MARKET-DATA-ALL-HISTORY-TO-CODEX-20261124; .cache/p10-design/fixtures/README.md (FX-4 CAPTURED).

### Unchanged or already delivered

| Item | Verdict | Note |
|---|---|---|
| P11/OP15-L0-RULES: ExitProfile and the pure PM-2..PM-6, PM-8 and PM-9 rules (break-even, trailing, time stops | ALREADY_DONE | origin/main src/trader_domain/manage_eval.py (1120 lines; header lists PM-1..PM-9), src/trader_domain/manage_vocab.py, tests/unit/position/test_manage_eval.py, test_manage_vocab.py, oracle.py; commit 06583bd668 (Lane E, merged by PR24). Kill table in .cache/claude-85437152/laneC/OPE-15.json (fix.mut |
| P11/OP15-PM1: PM-1 liquidation safety (stop beyond liquidation plus the P4 buffer; never add margin or l | ALREADY_DONE | origin/main manage_eval.py:299 liquidation_restore_level; header 'Not bound yet ... P4's liquidation function ... M10-43 belongs to that binding'; src/trader_domain/risk_money.py:764 liquidation_price. |
| P11/OP15-PM7: PM-7 correlated exposure (BTC shock break-even, cluster drift review, auto_reduce) | ALREADY_DONE | origin/main manage_eval.py header PM-7 ('P4 BookMetrics (PM-7 reads the cluster facts as values)'); readme-answers row 198. |
| P11/OP15-PARAMSPEC: Management parameters as ParamSpecs (bounded, with a direction-register entry) | KEEP | Declared bounds are the structural limit on what learning may tune; the approved learning revision keeps LE8-c. Today the parameters are plain frozen values. |
| P11/OP15-PP1-8: Property file 3: PP-1..PP-8 | ALREADY_DONE | origin/main tests/unit/position/test_position_properties.py:222-517; OPE-15.json impl.windows_result (ci and thorough profiles green) and fix.linux_result (leg B 151 passed). |
| P11/OP15-PP9: PP-9: every P4 limit holds after any action (metamorphic with more correlated exposure) | KEEP | It needs the P4 binding and is not built. It touches real money limits. It may be implied by PP-1, PP-2 and PP-5 plus P4's own property tests, but that is not proven. |
| P11/OP15-GOLDENS-PINS: A golden per PM rule; M§22 action set and M§23 group A pinned | ALREADY_DONE | origin/main tests/unit/position/test_manage_vocab.py (M§22 set, group A verbatim); test_manage_eval.py goldens. |
| P11/OP15-MUSTNOT: No risk-increasing action; no second liquidation formula | KEEP | Real-money protection. |
| P11/OP16-STATE-EVENTS: One ExitEngine per core; ManageState per trade; events consumed (ticks, bars, funding, BTC | KEEP | This is the MANAGE cycle the README asks for. ManageState is already defined in L0. Standing down on PROTECTION_MISSING avoids a real race with Guard. |
| P11/OP16-ACTIONS: Actions through P5 primitives (REDUCE, CLOSE, MOVE_PROTECTION tighten, CANCEL, REPLACE, ex | KEEP | There is one order path (L4), every exit is reduce-only (INV-04), and the stale-state refusal prevents a real race between code, review and fills. |
| P11/OP16-OWNERSHIP: Stand down while Guard owns the symbol; AI outage keeps code management (HOLD_PROTECTED);  | KEEP | Real ownership and race rules plus README Phase 11's wind-down. P5 has HOLD_PROTECTED, SYMBOL_LOCKED_MANUAL and the WIND_DOWN_REDUCE_ONLY code. |
| P11/OP16-KEYS: manage.* keys (class H; tunables as ParamSpecs; cluster.auto_reduce HUMAN) | KEEP | Keys must be registered before use, and none is on main yet. |
| P11/OP16-MUSTNOT: No ADD, no widening, no touching manual positions, no acting while Guard owns the symbol | KEEP | Real-money protection. |
| P11/OP17-REVIEWDUE: ReviewDue queue: HEAD review after every FAST first fill, event wakes (dedup 30 min), cade | KEEP | The user's default: 'brain review immediately for every fast entry, every 4 hours and on events, close or tighten only'. |
| P11/OP17-BATCH-PACK: One batched call per review for all open positions; MANAGE pack contents (M§22 list) | KEEP | Batching keeps the subscription quota realistic; the pack is the brain's grounding. |
| P11/OP17-ROLE: Role POSITION_MANAGER: a single brain from its chain, no debate | KEEP | Matches the routing table and the later AI-health decision: routine MANAGE_DUE reviews and a reduce-only POSITION_MANAGER fallback may use the local model, which never counts as ai_available. |
| P11/OP17-VALIDATE-MERGE: ReviewV1 to the validator (refuses widening, extension, ADD), then manage_merge | KEEP | The validator checks untrusted external AI output once, at the boundary. manage_merge is a different check: it compares the review with the CURRENT state at merge time (a real race). It is on main, including the rule that without THESIS_INVALIDATED a review may not close and may tighten no further t |
| P11/OP17-NOANSWER: No answer means HOLD, code exits keep running; alert at the first missed cycle (REQ-11-12) | KEEP | AI health: a review outage must neither block exits nor go unnoticed. |
| P11/OP17-QUOTA: Quota purposes FAST_REVIEW and MANAGE; manage.review.max_per_day 24 | KEEP | A bounded subscription budget, with FAST reviews served first. |
| P11/OP17-MUSTNOT: A review never increases risk and never blocks a code exit | KEEP | Real-money protection. |
| P11/OP18-CRASHDAYS: Crash-day replays X-M1, X-M2, X-M3 (worst intrabar order) under SimExchange faults | KEEP | This is the only test of Phase 11's own exits on real crash paths: liquidation safety and protection under latency, 429/503, -2021 and stream gaps. |
| P11/OP18-XM4: X-M4: a real cascade from the router tape, SYNTHETIC until one is recorded | KEEP | Real data beats synthetic data, and the router now records the tape and liquidations. |
| P11/OP18-ASSERTIONS: Campaign assertions (no LIQUIDATION_PATH, protected within the deadline or closed by Guard | KEEP | They are cheap inside runs that happen anyway, and several are real-money and limit integration checks during a crash. |
| P11/OP18-TRAINEX: TrainingExample fields (regime v0/v1 at entry and exit, exit_source, MFE/MAE times, entry- | KEEP | Learning needs honest costs (funding paid and received) and an outcome path recorded after the fact with no look-ahead. |
| P11/OP15-PM6-KRAKEN: PM-6 per funding model: KRAKEN_PF CONTINUOUS_HOURLY close (P10 AMENDMENT 4), its NEAR gold | KEEP | Added by the skeptic (missed by the draft). |
| P11/OP16-TRAIL-QTY: A reduce-only trailing order whose quantity exceeds the position after partial TPs | KEEP | Added by the skeptic (missed by the draft). |

### Open questions raised by the reader (settled by the approval note or left to the phase owner)

- The README Phase 11 key campaign_runs = 1000 is not mapped by the plan. Recommended default: keep it as 1000 fixed-seed SimExchange runs, run once on x86 in the final train with the E19 RC-U checker after each run. Lowering it would need the user's word for that exit row (SPEEDUP-13 item 11).
- Phase 11's external-component obligation (Hummingbot TWAP, maker/taker and cancel-reprice for position management; COMPONENT-PHASE-EXIT-20261108) needs a disposition before the phase closes. Recommended default: REFERENCE_ONLY with one recorded comparison, because exits are reduce-only MARKET or LIMIT orders through P5 with no child-order grammar. The phase owner proposes it to the user then, as approved for Phases 12-13.
- Which router test container hosts the Phase 10-11 native run? The dedicated mapping covers only phases 5, 6 and 7. This is planning for HANDOFF, not a user question.
- Section 7 (hardening H4 and the final verifier, PLAN.md 2209-2289) is outside this part but repeats the same arm64, 'gate twice' and container items. The reviewer of that part should apply the same standing changes.

## Phase 10 tasks OP9-OP14 and V10 (plan lines 1407-1919)

This part (plan lines 1407-1919) covers the Phase 10 runtime: wiring the core intel (OP9), the brains' arming cycle (OP10), ArmingBook, PlanBook and TriggerEngine (OP11), RuleBook and the code lineages (OP12), FastLane and perf (OP13), missed-opportunity records and views (OP14), and the V10 exit. Nothing in it is an in-process self-tamper fence. The simplification is about duplicates and heavy acceptance work. The spare write connection is already built in the safe-box gate. The knowledge-card loader and the rule_sim_fire table repeat BT8's card registration and LE4's CfLedger, so they go. Counterfactuals and modelled fills reuse LE4 and P5 VenueCore, so Phase 10 has no second fill model (the same rule as the user's «صلحها» for Phase 13). Emulated arm64, a whole gate per task, the user-run router probe and 'the gate twice' are replaced by the approved standing changes. Later user decisions overtake four items: the pump hunter enters at MARKET (3% cap, or no cap when sure), a restart gap over 120 s invalidates every plan made before the gap, and both router deployment and the phase-closure approval are delegated to the assistants. The L0 kernels are already on main (select_hot, brain_candidates, BtcState, regime v1, surge, arming coverage with its refusal corpus, MissReason). Every real protection stays: arming authority, a fresh RiskGate at fire, one dispatch per plan across crashes, the fast budget, the exchange-side stop, no look-ahead, HYPOTHETICAL results never in PnL, and zero exchange writes in PAPER.

Final verdicts: ALREADY_DONE 3, KEEP 7, OBSOLETE 4, REMOVE 1, SIMPLIFY 13

### Items that change the plan (approved)

**P10-LATE/P10/OP9-OP14-GATES: Gates, arm64 tags, mutations and acceptance of OP9-OP14** (plan 1474-1477, 1553-1556, 1562 (arm64 tag), 1655-1660, 1772-1776, 1781 (arm64; perf), 1848-1851, 1902-1905; laws 571-579, 627-631) -> **SIMPLIFY**
- Why: Same standing changes as the approved P17-P20, P12-P13 and learning revisions. The arm64 leg in the plan is emulated (QEMU), which the user's rule forbids, and the plan runs a whole gate per task.
- Change: Per task: the pre-gate GREEN on a clean frozen tree, then the import-graph focused legs (full leg B; the leg-A subset only when encoding or file I/O is touched; tests/architecture; tests/hardening when named), each with a source receipt. The 'arm64' tag of OP11 and OP13 becomes router-pytest --target <Phase 10 dedicated container> --leg B on that task's golden and determinism files, with a receipt. Each listed mutant (M10-05..M10-57 and the unnumbered ones) runs once on x86 leg B, in the task that delivers its subject. Its restore is checked by lock-free clean-tree identity, and it reruns only when its subject, killing test, affected set or refusal path changes (lesson 46). The whole x86 gate and ONE router A/B run happen only in the Phase 10 final train (V10).
- Protection that remains: Every listed mutant is still killed by a named test (L9). The determinism goldens are still proven natively on arm64. The final-train gates are unchanged.
- Evidence: AMENDMENT SIMPLIFY-P17-P20-20261126 standing changes (.cache/p17-design/PLAN.md:2130); SIMPLIFY-LEARNING standing changes and LE-CROSS/S8-GOLDEN-PER-TASK (.cache/learning-design/PLAN.md:1850, 1944). On origin/main, scripts/linux_gate.py describes 'arm64' as 'the arm64 spot check, natively on the router', router-pytest exists, and there is no perf subcommand.

**P10-LATE/P10/OP9-SP9: SP-9 invariance property in property file 2** (plan 1469-1470) -> **SIMPLIFY**
- Why: L9 already requires a deterministic named test to kill the mutation 'a balance field enters a score'. A Hypothesis property on top repeats that test and spends property file 2's 3 s budget, which was already at 2.68 s.
- Change: Replace the property with one named test: bench absent, 0, 10000 or 1e9, with daily PnL varied, gives identical shortlist, candidate and decision hashes. Keep the existing L0 field-name refusal (attention_score refuses 'bench'; the ranker oracle's FORBIDDEN set).
- Protection that remains: No bench, balance, target or goal field can reach a score, shortlist or candidate (L2); the mutation is still killed.
- Evidence: origin/main tests/unit/scanner/test_scan_rank.py:90; tests/unit/scanner/oracles/ranker.py:46 FORBIDDEN; plan L8/L9 609-616; LR-7 item 9 (file 2 at 2.68 s).

**P10-LATE/P10/OP10-SCHEMA: ArmingV1 / ReviewV1 schemas (6.10, HB-02)** (plan 1486-1500) -> **SIMPLIFY**
- Why: The L0 ArmingV1 reader (decimal-string factor, validity 5..60, closed enums, free-text refusal, duplicate-entry refusal, row caps) and coverage() are merged, and so is the L0 ReviewDirective (no ADD, no widening, no horizon).
- Change: Do not rebuild them. What remains: the AMENDMENT 3 AuthorityStatement v1 sub-object and objection_level; the pack-dependent checks (an excluded symbol must be in the pack's universe; the lineage must be listed in the pack); the brain-side ArmingV1/ReviewV1 wire schemas (B2/HB-02); and ReviewSink (OP17).
- Protection that remains: Unchanged: a factor above 1, a validity off its range, an unknown field and every value outside its enum are refused as values.
- Evidence: origin/main src/trader_domain/arming.py:1-40 (reader), :340 (coverage); tests/unit/trigger/test_arming.py:328-375 (refusal corpus); src/trader_domain/manage_vocab.py:35 (ReviewDirective). Commit 06583bd668. The ReviewSink protocol is on branch codex/p11-position-management (PR28), not merged.
- SKEPTIC CORRECTION (ALREADY_DONE -> SIMPLIFY): Only the core-side L0 counterparts are merged. arming.py SHEET_KEYS has arm_id, decided_at_exch_ms, discussion_ref, entries, excluded and disarm_all. It has no 'arming.v1' schema, pack_ref, note or data_used, and no check of excluded symbols against the pack. manage_vocab.ReviewDirective is the directive 'as the ReviewV1 validator passes it'. The strict ReviewV1 parser of the AI's answer is not on main (decimal strings, 'NONE' sentinels, the reduce_fraction set, the M§23 reason enum), and SET_TRAIL handling is still open (manage_vocab.py:749-751). The HB-02 deliverable is therefore not done. It also validates AI output, which the baseline keeps. Correct form: reuse arming_sheet_of, ReviewDirective and guard_wire.AuthorityStatementV1, which already has kind ARMING (guard_wire.py:250-257, 682). Build only the brain-side envelope, the ReviewV1 parser, the pack checks and objection_level.

**P10-LATE/P10/OP10-TESTS: OP10 test list** (plan 1543-1551) -> **SIMPLIFY**
- Why: Three of the listed tests repeat tests already on main: the L0 refusal corpus, the charter binding that the dispatch-record constructor enforces on every DECISION call, and the generic role fallback chains.
- Change: (1) The refusal corpus reuses test_arming.py; add only the pack-dependent cases (an excluded symbol outside the pack's universe, a lineage absent from the pack, duplicate JSON keys at the brain parser). (2) Drop the separate 'charter hash in every arming call' test. AiDispatchRecord already refuses a DECISION dispatch without charter_sha256; if OP10 adds new pack-bearing purposes, extend that validator to them and test it there once. (3) Drop 'one RISK brain down, the next takes the role' (the generic chain behaviour). Keep the arming-specific case: every FINAL candidate down gives no new arming, and old armings hold only until valid_until. Keep the renewal goldens, AI NONE giving DISARM_ALL within one evaluation, quota lapse writing NOT_ARMED rows, and the five mutants.
- Protection that remains: No arming without FINAL, no factor above 1, no extension on a renewal failure, DISARM_ALL on AI NONE, no inverted purpose order, and a charter binding on every decision call.
- Evidence: origin/main src/trader_domain/brain_records.py:604-648 ('decision needs pack and actual charter binding'); tests/unit/trigger/test_arming.py:367; tests/unit/brain/test_ensemble.py:512 (default chains).

**P10-LATE/P10/OP10-REVIEW: 'Acceptance: OP10 GREEN and the brain lead's review'** (plan 1556) -> **SIMPLIFY**
- Why: The brain package and the Phase 10 code now have one owner (Codex 01a187fc). Per-slice review does not block work; the phase's integrated review is the merge precondition.
- Change: No separate brain-lead sign-off as a per-task gate. The phase's ONE integrated review in the final train covers OP10's trader.agent.brain edits.
- Protection that remains: An independent integrated review before merge.
- Evidence: AGENTS.md section 4 'Independent review' and 'Pull requests'; ownership in AGENTS section 2.

**P10-LATE/P10/OP11-RESTART: Plan reload after a restart; T-SEQ-04** (plan 1591-1593, 1641) -> **OBSOLETE**
- Why: Overtaken by P19/FN25-S13b, DECIDED by the user on 2026-11-26: after any restart gap over 120 s, every plan made before the gap is invalidated, and the kline gap read is dropped.
- Change: Gap over 120 s: every pre-gap plan is journaled INVALIDATED (restart gap) and never fires; the brains re-plan. Gap of 120 s or less: unexpired plans reload only after P5 S11 and the hub PASS; expired plans are journaled EXPIRED and never fired late. T-SEQ-04 covers both cases. Add the mutant 'a pre-gap plan reloaded after a gap over 120 s'. At its consumer, this rule replaces resume_model.evaluate_plan_gap's 900 s kline-crossing branch.
- Protection that remains: No stale plan ever fires after a restart; the new rule is stricter than the plan text.
- Evidence: .cache/p17-design/PLAN.md:2164 (P19/FN25-S13b DECIDED); .cache/p17-design/SIMPLIFY-PROPOSAL-20261126.md:240; origin/main src/trader_domain/resume_model.py:27 (PLAN_MAX_GAP_S 900), :176.

**P10-LATE/P10/OP11-L1: L-1 operation counts 'in every leg and in arm64'** (plan 1651-1652) -> **SIMPLIFY**
- Why: The count is deterministic, so running it in every leg and again under emulation adds nothing. Emulated legs are retired.
- Change: One deterministic L-1 test (exactly 1 RiskGate call, 2 fsyncs (P5 tx1 and tx2), 0 REST requests, 0 brain calls per trigger-to-dispatch) runs in the focused x86 leg B and inside the final-train native router A/B run.
- Protection that remains: M10-17, M10-56 and M10-57 stay killed; the count is still proven on arm64 natively.
- Evidence: AMENDMENT SIMPLIFY-P17-P20-20261126 standing changes; plan 571-578 (the arm64 leg was QEMU).

**P10-LATE/P10/OP11-SPY: Transport spy: zero non-GET requests in PAPER (and L5's 'in every Phase 10-11 test')** (plan 1653 (law L5 600-601)) -> **SIMPLIFY**
- Why: A spy in every test repeats the static write confinement and the existing hardening spies. The approved P13 and learning revisions keep one runtime spy session.
- Change: ONE runtime transport-spy session over the trigger-to-dispatch path in PAPER (zero non-GET, zero non-allowlisted requests), built on the existing tests/hardening/h3 spies. The static write confinement and the scope scan cover every other path. BT22 later reuses this session (one spy, not three).
- Protection that remains: PAPER never writes to an exchange: proven at runtime on the real path and statically everywhere.
- Evidence: origin/main tests/hardening/h3/spies.py, tests/hardening/h3/test_write_paths.py, tests/security/test_write_path_confinement.py; BT-P13/BT22-ZERO-WRITES (.cache/p12-design/PLAN.md, AMENDMENT SIMPLIFY-P12-P13); LE-LATE/LE9-T-SPY.

**P10-LATE/P10/OP12-SIMFIRE: rule_sim_fire table for SIMULATION fires** (plan 1672, 1686-1687) -> **SIMPLIFY**
- Why: It would be a second HYPOTHETICAL store with its own marks, while OP14 already sends kind RULE_SIM_FIRE to LE4's CfLedger. Pricing the hypothetical entry with a Phase 10 fill model would also be a second paper fill model, against the user's «صلحها».
- Change: Drop the rule_sim_fire migration and repo. SIMULATION fires go through CfSink into LE4's cf_case/cf_mark as kind RULE_SIM_FIRE, with one mark rule (24 h, 2x stress costs). The hypothetical entry is priced with P5 VenueCore's fill model (E10) and stamped with cost_model_version.
- Protection that remains: SIMULATION never reaches the intake (the spy test stays); HYPOTHETICAL results never reach PnL, a balance or a gate (LE4 tests); the CF is fixed at record time (no look-ahead).
- Evidence: plan 1874-1875; LE4 CfLedger (.cache/learning-design/PLAN.md:1073-1084); LE-LATE/LE9-FILL ('same fill model on both sides'); origin/main src/trader_domain/venue_core.py (P5 E10 fill model); PLAN-SIMPLIFY-P12-P16-APPROVED-20261126 «صلحها».

**P10-LATE/P10/OP12-CARDS: Knowledge-card hypothesis loader (cards.py) and C-7** (plan 1671, 1691-1695, 1768) -> **REMOVE**
- Why: It would be a fourth registration path for the same cards. Under the approved one-path rule, BT8 registers each card once in its TrialLedger and LE11 references that trial id, and BT16-b makes the 211-card parse report the lab's first research queue after Phase 12.
- Change: No cards.py and no C-7 in OP12. The rule 'a card becomes a lineage only as code with a ParamSpec in a human-reviewed release' stays as a plan rule: RuleBook instantiates only RULE_CATALOGUE code.
- Protection that remains: 'Cards never change a limit or a spec' stays tested where cards are consumed (LE11-PACK KEEP; brain AMENDMENT 2). Each card is counted once in the multiple-testing budget.
- Evidence: LE-LATE/LE11-HYP (.cache/learning-design/SIMPLIFY-PROPOSAL-20261126.md:83-88); BT-P12/BT16-b DECIDED (.cache/p12-design/PLAN.md:1728); .cache/p12-design/PLAN.md:976 (BT8 registers the 211 cards).

**P10-LATE/P10/OP12-CRP1-ENTRY: Pump hunter entry template (capped IOC, chase_bps) and crp1_dump_follow stage** (plan 1701, 1702, 1726) -> **OBSOLETE**
- Why: Overtaken by PUMP-HUNTER-MARKET-20261122 ('long on a confirmed real pump and short on a confirmed real dump', at MARKET), PUMP-SLIPPAGE-3PCT-20261122 and PUMP-NO-CAP-WHEN-SURE-20261122.
- Change: crp1 (LONG) and crp1_dump_follow (SHORT) enter at MARKET at once on confirmation. When the confirmation meets the brains' preset SURE condition, there is no slippage cap and no shrink for slippage. Otherwise a pump-only 3% (300 bps) cap applies, estimated by walking the current book, with the size cut to fit; this cap is a new class-H HUMAN row, AI NEVER. Drop the chase_bps ParamSpec for these entries. crp1_dump_follow ships as SIMULATION + PAPER (armed), like crp1. The 15 bps cap stays for every other entry.
- Protection that remains: The Risk Engine and every hard limit; the liquidity limits (at most 0.1% of 24 h volume, at most 10% of visible depth near the price, minimum volume, spread caps); the G8 cost gate; the exchange-side stop placed at once; the fast budget; daily loss and drawdown limits; arming required.
- Evidence: readme-answers on main 2189 (PUMP-HUNTER-MARKET-20261122 with amendments PUMP-SLIPPAGE-3PCT and PUMP-NO-CAP-WHEN-SURE).

**P10-LATE/P10/OP13-PERF: Perf step: linux_gate.py perf, budgets, L-2 smoke bound, emulated arm64** (plan 1789, 1814-1819, 1845, 1851) -> **SIMPLIFY**
- Why: The budgets protect the user's speed rule, but a new linux_gate subcommand is a shared-infrastructure edit the existing runners make unnecessary. A wall-time bound in the shared legs flakes under load (lessons 3 and 9), and emulated arm64 is retired.
- Change: Keep budget (a), arming lookup + trigger + RiskGate.evaluate p99 under 1 ms (the user's rule). Keep (b), frame to bytes out unloaded p99 at most 8 ms, and (c), the loaded replay p99 at most 20 ms, both on x86, with AMENDMENT 3's two-process mode (core plus sbox over a real Unix socket, CIJ journal on). Cut the new `perf` subcommand. tests/perf carries a marker the normal legs exclude, and runs through the existing `linux_gate.py pytest --leg B` on a quiet laptop and natively through `router-pytest --target <Phase 10 container>`, with no other native job running; it reports p50, p99 and max. Cut the L-2 p99 50 ms smoke bound and the 'arm64 under emulation: L-1 counts only' line. Run the perf step once per final train and reuse it while its inputs are unchanged.
- Protection that remains: The user's under-1 ms local fire-path budget is measured on the real router. The deterministic L-1 counts run every time.
- Evidence: brain AMENDMENT 4 SPEED (.cache/brain-design/PLAN.md:1548); P10 AMENDMENT 3 (PLAN 2477-2478); origin/main scripts/linux_gate.py (no perf subcommand; router-pytest present); AGENTS lessons 3 and 9.
- SKEPTIC CORRECTION (SIMPLIFY -> SIMPLIFY): Cutting the perf subcommand, the L-2 wall-time bound in shared legs and the emulated arm64 line is fine. But 'run once per final train' contradicts the approved pattern (P12 BT-P12/6-X-ARM64: router-specific checks 'once in the final train unless the task's subject is router timing or memory'). OP13's subject is router timing. Correct form: run the perf natively (and on quiet x86) when OP13 lands, then reuse it in the final train only if the fire-path inputs are unchanged. Also keep P10 AMENDMENT 3's exchangeInfo and Kraken instruments reload inside the (c) window (PLAN:2478).

**P10-LATE/P10/OP13-PROBE: Router probe `ctl bench trigger` run by the user after deploy** (plan 1791, 1820-1824, 1851) -> **SIMPLIFY**
- Why: The probe would run with a temporary database on nvme1 inside the production container trader-vps, which never takes tests, and it needs a user act. The phase's dedicated test container is the same CCR2116 hardware and runs under the real trader-vps load.
- Change: Drop the ctl verb and the user step. The three numbers come from the native perf run (OP13-PERF) on the Phase 10 dedicated test container, run by the assistant with a receipt. Keep the proposed router budgets ((a) under 1 ms, (b) at most 25 ms, (c) at most 60 ms) and the miss rule: report the numbers; the only fix is a pure P4 per-bar DerivedInputs cache keyed by the inputs hash, never skipping Risk.
- Protection that remains: The same measurement on the same hardware, and nothing touches trader-vps.
- Evidence: AGENTS 'Testing on the router' (never in trader-vps); PHASE-DEDICATED-NATIVE-TARGETS-20261124 and ROUTER-PHASE-DEDICATED-TARGETS-20261124 (readme-answers on main 2307-2314).

**P10-LATE/P10/OP13-MARKET: Must NOT 'send a MARKET entry' and the touch-priced cap test** (plan 1839, 1848 (cap mutant), 1853) -> **OBSOLETE**
- Why: PUMP-HUNTER-MARKET-20261122 lets the pump hunter send MARKET entries (the 3% cap, or no cap when sure).
- Change: Remove 'send a MARKET entry' from Must NOT. Recast the test: a normal entry stays capped at the 15 bps HUMAN row, priced from the current touch; a pump MARKET entry that is not SURE walks the current book and is cut to stay within 3%; a SURE pump entry is not shrunk for slippage but stays inside the liquidity limits and G8. Keep the mutant 'cap priced from the signal price' for both caps, and add 'an uncapped MARKET entry when the SURE condition is not met'.
- Protection that remains: Caps are priced from the current market, never the signal. Liquidity limits, the cost gate, the immediate exchange-side stop, the fast budget and the Risk Engine all stay.
- Evidence: readme-answers on main 2189 (PUMP-HUNTER-MARKET, PUMP-SLIPPAGE-3PCT, PUMP-NO-CAP-WHEN-SURE).

**P10-LATE/P10/OP14-CF: CF construction, its tests and modelled fills** (plan 1876-1879, 1882-1883, 1897, 1899, 1902 (M10-53)) -> **SIMPLIFY**
- Why: The CF construction (entry at the decision mid or modelled fill; stop and TP from the plan, else the median forecaster plan, else 1 ATR14 SYNTHETIC; marks after 24 h at 2x stress; HYPOTHETICAL) is LE4's CfLedger, which has the same tests. A Phase 10 fill model would be a second paper engine.
- Change: OP14 adds no second CF builder or table: it maps its events to CfSink inputs. Modelled fills and the 5 ms counterfactual slippage use P5 VenueCore's fill model and cost_model_version. 'A CF is unchanged when later bars change' and O-2 ('HYPOTHETICAL never reaches PnL, separate table') become evidence rows citing LE4's tests, and OP14 adds one mapping test per new CfSink kind. M10-53 stays and is killed through OP14's path.
- Protection that remains: No look-ahead; HYPOTHETICAL never in PnL, a balance or a gate; honest 2x stress costs.
- Evidence: .cache/learning-design/PLAN.md:1073-1100 (LE4 CF construction and its tests 'CF construction is unchanged when future bars change', 'CF rows never appear in a gate snapshot view'); origin/main src/trader_domain/venue_core.py.

**P10-LATE/P10/V10: V10 Phase 10 exit verifier** (plan 1909-1915) -> **SIMPLIFY**
- Why: 'The gate twice', emulated arm64 and re-running every mutation cost much and protect nothing the one final train does not.
- Change: ONE final train: one serial x86 whole gate (full leg B plus the leg-A subset, tools) together with ONE native router A/B run on the Phase 10 dedicated test container, on the same frozen commit, with receipts (ROUTER-AND-LAPTOP-TOGETHER-20261121). Add the OP13 native perf run on that commit, reused if its inputs are unchanged. Rerun only the mutants whose subject, killing test, affected set or refusal path changed since their recorded kill. Keep the scope scan (exactly the named SCOPE-LATER rows; no new signed endpoint), the report-matches-code check, and the component-exit checklist (TA-Lib for P10, Hummingbot for P10-11; COMPONENT-PHASE-EXIT-20261108). Keep the M§85 order as a merge order: Phase 11 work already on branches merges only after V10 is GREEN.
- Protection that remains: All acceptance gates on x86 and natively on the router, the scope confinement, the mutation kills and the component obligations.
- Evidence: AMENDMENT SIMPLIFY-P17-P20-20261126 (P20/V20, P17/V17-TWICE, CROSS/VX); PLAN 2993-3015 (component obligations); Phase 11 code on branches codex/p11-position-management (PR28) and claude/p11-*, not merged.
- SKEPTIC CORRECTION (SIMPLIFY -> SIMPLIFY): The single final train, changed-only mutant reruns, scope scan and component checklist are right. Two corrections. (1) Do not reword M§85 to 'merges only after V10'. RULES-PRECEDENCE.md:21 keeps M§84/M§85 'do not continue until the previous phase passes its tests', and Q14's default (PLAN:2401) is 'before Phase 11 code starts'. Keep: Phase 11 work, including continuing the saved branches, resumes only after V10 passes, and those branches stay preserved until then. (2) V10 must map the README Phase 10 exit keys (see the missed item).

**P10-LATE/P10/V10-USER: User runs `ctl scan top`, `ctl plans status`, `ctl bench trigger` and approves closing Phase 10** (plan 1916-1917) -> **OBSOLETE**
- Why: Router deployment and the phase-closure approval were delegated to the assistants on 2026-11-05, and `ctl bench trigger` is replaced by the native perf run (OP13-PROBE).
- Change: The assistant deploys the GREEN-gated source through the official deploy tools. After deploy, the assistant may read the read-only status verbs (`ctl scan top`, `ctl plans status`) as evidence, and records the closure approval once every acceptance item is verified. No user act remains for Phase 10; LIVE, RouterOS acts and sign-ins stay his, and none is needed here.
- Protection that remains: Closure only with every acceptance item verified with evidence.
- Evidence: readme-answers on main line 1656 ('2026-11-05 — Router deployment and phase-closure approval delegated to the assistants'); P20/P20-HDR OBSOLETE (.cache/p17-design/PLAN.md:2136).

**P10-LATE/P10/OP13-NEEDS-M0: OP13 Needs: M0 results (handshake time, idle survival, CPU factor)** (plan 1783) -> **SIMPLIFY**
- Why: The CPU factor is settled by AMENDMENT 1's router benchmark (PLAN:2447-2449; F01). Handshake time no longer matters because the gate's spares are always on (conn.py:25). Only idle survival remains, for the gate's SPARE_MAX_AGE_S placeholder (senders.py:52-53). Replace the Needs line with that one keyless native measurement.
- Added by the skeptic (missed by the draft).

### Unchanged or already delivered

| Item | Verdict | Note |
|---|---|---|
| P10-LATE/P10/OP9-L0: L0 kernels OP9 wires: select_hot, brain_candidates, BtcState, regime v1, surge | ALREADY_DONE | origin/main src/trader_domain/scan_rank.py:501 (select_hot), :655 (brain_candidates); btc_state.py; regime_v1.py; surge.py; tests/unit/scanner/* (test_scanner_properties.py SP-1..SP-8). Commit 06583bd668 (P10 Lane E). FORMULA_TAG is still regime_v1.labels.2 on main; the readings are on branches clau |
| P10-LATE/P10/OP9: Core intel wiring: HotLane, RegimeKeeper, BtcWatch, OppEngine, BrainCandidates | KEEP | This is the README Phase 10 scope: every pair is watched, opportunities are scored, and NO_TRADE is recorded honestly. Its protections are real: pins are never shed, there is no trade on stale data through the BTC UNKNOWN veto, OppEngine stays advisory, and the feasibility check reserves nothing. It |
| P10-LATE/P10/OP10: Brain hookup: ArmingCycle, short discussion, fail-closed rules, cadence, quota purposes, j | KEEP | It carries the user's rule 'nothing trades without the brains' (brain AMENDMENT 4): code rules fire only while armed, and the whole cycle fails closed. Those are real AI-health and authority protections. |
| P10-LATE/P10/OP11: ArmingBook, PlanBook admission, TriggerEngine, LatencyLedger, outage behaviour and their t | KEEP | These are real protections: authority coverage, a fresh RiskGate at fire, races (one per symbol, inflight caps, OCO), durability (journal before effect, at most one dispatch per plan across a crash), bounded resources (backlog refusal; exits never blocked), and a shed ladder that never sheds held or |
| P10-LATE/P10/OP12: RuleSpec, RuleBook, RULE_CATALOGUE v1, ParamSpecs and tests C-1..C-6 | KEEP | The closed primitives bound to human-approved ParamSpecs are the structural limit on what the bot may tune (LE8-c), and genesis PROBATION is LE8-f. C-5 (look-ahead canary) and C-6 (honest costs) are KEEP-list protections. The C-1 hash pin of the bound table guards those learning limits. |
| P10-LATE/P10/OP13: FastLane coordinator, PreparedEntries, immediate review and their tests | KEEP | These are the user's fast-path rules (brain AMENDMENT 4): orders are prepared while armed, every FAST fill triggers an immediate brain review, the human off switch stays, and the protective stop is mandatory. |
| P10-LATE/P10/OP13-SPARE: SpareWriteConnection, its keys, tests and mutant | ALREADY_DONE | SKEPTIC CORRECTION (ALREADY_DONE -> ALREADY_DONE): The gate build is verified (senders.py, conn.py:25 SPARES_PER_WRITE_HOST 2, commits 96050b73ad and 35e2e1054c). But the claim that the 'M0 idle-survival dependency' is obsolete is contradicted by main: senders.py:52-53 has SPARE_MAX_AGE_S = 30.0, 't |
| P10-LATE/P10/OP14: MissedLedger, PathLabeller, 5 ms counterfactual, views and read verbs | KEEP | It measures missed moves honestly (catch rate, reasons, a counterfactual labelled ESTIMATE forever), and that feeds learning (LE8-d plan lifecycle CF marks; LE8-e PUMP cell). Phase 13's pump report cites OP14's O-1/O-3 as evidence rows, so OP14 is the single producer. |
| P10-LATE/P10/OP14-MISSREASON: MissReason closed enum and SurgeRecord path-mark fields | ALREADY_DONE | origin/main src/trader_domain/scan_vocab.py:228-270 (commit 54578b2b94); src/trader_domain/surge.py docstring (path marks filled by OP14; commit 06583bd668). |
| P10-LATE/P10/V10-README-EXIT-KEYS: README Phase 10 deliverables and exit keys not mapped by V10 (SCAN_DUE, ENTRY cycle in OBS | KEEP | Added by the skeptic (missed by the draft). |

### Open questions raised by the reader (settled by the approval note or left to the phase owner)

- For the phase owner, not a new user decision: how to encode the 'sure' condition of PUMP-NO-CAP-WHEN-SURE-20261122, which the user left to 'the brains' pre-set condition'. Recommended default: crp1 and crp1_dump_follow get a stricter SURE confirmation tier, written as code with human-approved ParamSpec bounds, and the covering ArmingV1 entry gains one closed boolean (an append-only schema field) that lets the brains allow the uncapped SURE entry for that scope. Without that field the 3% book-walk cap applies.
- For the user at V10 (COMPONENT-PHASE-EXIT-20261108): how to close the Phase 10-11 external-component obligations. Recommended default, matching the approved Phase 12-13 choice: TA-Lib as a test-only comparison oracle for the indicators the RULE_CATALOGUE uses (ATR14, ADX14, ER10, the Donchian channel, CLV). Hummingbot TWAP and maker/taker/cancel-reprice as REFERENCE_ONLY with one recorded comparison, since pump entries are MARKET and other entries are a single limit or IOC order.

## Section 6.0 and Phase 10 tasks OP0-OP8 (plan lines 647-1406)

This part covers the 6.0 slotting rows and tasks OP0-OP8 of the Phase 10 plan: guardrails, universe and keys, the Phase 4 and Phase 5 amendments, stream and REST data, the trigger vocabulary, scan features and the keyless scout. Most of the early lanes are already on origin/main: P0-2, P0-4, P0-5, Lane E (the L0 parts of OP6/OP7 with LE8-a/b) and all of OP0 (06583bd668, f49240632a). OP2 and the OP6-R/OP7-C corrections sit unmerged on origin/claude/p10-op2 (PR45) and origin/claude/p10-lane. The main simplification has three parts. First, the standing changes of the approved P17-P20 and P12-P13 amendments: no emulated arm64 or container legs, per-task pre-gate plus focused legs, one final train, mutants once on x86. Second, OP5's in-core TapeWriter and the recorder retirement are dropped, because the standalone recorders are permanent. Third, OP3/OP4 reuse what Phase 5 already delivers or delivers on PR216 (claude/p5-path-merge, not merged): the manual lock, the group-B exit reasons, the E14 slippage cap, and the ALL_TICKERS and aggTrade stream kinds with their strict decoders. OP4 still adds its own pieces: WarmBooks/DepthFact, WatchControl, TickTap, liquidations and StreamGap continuity. No OP task builds a second paper engine: PLAN intents go to Phase 5's PaperVenue (L5), in line with the user's «صلحها» for Phase 13. Every money limit, freshness bound, durability, authority (nothing trades without the brains), data-validation, OS-isolation and no-signed-request rule stays.

Final verdicts: ALREADY_DONE 9, KEEP 10, OBSOLETE 4, SIMPLIFY 18

### Items that change the plan (approved)

**P10-EARLY/P10/6.0-HDR-GATE: 6.0 header: engineers in series on one tree, gate GREEN per task, one laptop gate slot** (plan 647-648, 667-668) -> **SIMPLIFY**
- Why: A whole gate per task and the serial-tree rule are the costly part. The approved amendments already replaced them. The SLOT_COUNT sentence was about Lane E, which is merged.
- Change: Per OP task: the mandatory pre-gate plus the import-graph focused legs it prints (full leg B, the leg-A subset only where encoding or file I/O is touched, tests/architecture, tests/hardening when named), each with a source receipt. ONE x86 whole gate plus ONE native router A/B run on the same frozen commit in the Phase 10 final train (Phase 11 its own). 'Engineers work one after another on the same tree' becomes: one owner per phase (Codex 01a187fc), one writer per file (PARALLEL WORK LAW 1). Delete the SLOT_COUNT / Lane E gate sentence; laptop Docker follows PARALLEL WORK LAW 5.
- Protection that remains: Every task still ends GREEN on its focused legs with a receipt. The whole gate, the native router run and the integrated review still come before merge.
- Evidence: AMENDMENT SIMPLIFY-P17-P20-20261126 (CROSS/GATE-PER-TASK, CROSS/LAW-1); AMENDMENT SIMPLIFY-P12-P13-20261126 standing changes; Lane E merged on origin/main (06583bd668, f49240632a).

**P10-EARLY/P10/6.0-DEPS: Preconditions and dependency summary table** (plan 652-653, 670-694) -> **SIMPLIFY**
- Why: Several rows are already delivered or out of date. PR216 now changes files the plan calls Phase-3-only.
- Change: Mark these rows. OP0: DELIVERED (f49240632a). OP6/OP7 L0: DELIVERED (06583bd668); their rest (OP6-C/OP7-C) needs LE2 (PR44 claude/le1-le2 not merged; no learning code before Phase 5 closes, then LE0-LE6 run alongside Phase 6, S9-ORDER) and OP2. OP2: on branch origin/claude/p10-op2 (PR45), not merged; requalify after PR216. OP1, OP3, OP4, OP5: start after PR216 (claude/p5-path-merge) merges, because it changes their files. P5 E11's DATA lane exists. Every other dependency is unchanged (P5 E19, B16/B17, LE2-LE6, Linux L9 supervisor).
- Protection that remains: Phase order, dependency gates and one writer per file are unchanged.
- Evidence: git diff --name-only origin/main...origin/claude/p5-path-merge lists execution/intake.py, dispatch.py, tools.py, adapters/binance/stream_names.py, parse_stream.py, market_client.py, market_endpoints.py, marketdata/subscriptions.py, ingest.py, trader_domain/market_models.py, market_ports.py, risk_evaluate/inputs/replay/verify.py, config/keys.py and tests/architecture/rules/scope.py; origin/main src/trader_domain/rate_budget.py:10-16 (Lane.DATA); learning amendment LE-EARLY/S9-ORDER (DECIDED).
- SKEPTIC CORRECTION (SIMPLIFY -> SIMPLIFY): The facts hold: PR216 changes keys.py, intake.py, dispatch.py, tools.py, stream_names, parse_stream, market_client/endpoints, subscriptions, ingest, market_models/ports and risk_evaluate/inputs/replay/verify, and Lane.DATA is at rate_budget.py:12-18. One correction is needed. 'OP1, OP3, OP4, OP5 start after PR216 merges' is only the file-lease condition, and it is not enough. The phase order still applies: Codex does phases 5-8, then 9-20 in dependency order (AGENTS section 2; PLANS-TOP-DOWN-CLAUDE-20261126 'no change to the phase order of code'; P5-REMAINING-BEFORE-ANY-PHASE-20261126). OP3 also keeps 'P5 E19 closed', because merging PR216 is not Phase 5 closure. Write: each task starts in Phase 10's turn, after its listed dependencies and after PR216 merges. Also note that origin/claude/p10-lane already contains the whole OP2 branch (33799a53ba is its ancestor) and touches risk_evaluate.py and risk_intent.py. So OP2, OP6-R and OP7-C are requalified as one integration after PR216.

**P10-EARLY/P10/P0-1: M0 router benchmark and 10-minute live soak inside trader-vps** (plan 659) -> **SIMPLIFY**
- Why: The decode and WebSocket-receive factors were measured on the router on 2026-10-15 (AMENDMENT 1; lane D F01 settled). Still unmeasured: loop-lag p99 under the stream plan, RSS, wire bytes, SUBSCRIBE-to-first-frame, TCP+TLS handshake and idle TLS survival. Tests may no longer run inside trader-vps.
- Change: Drop the separate M0 lane. Measure each missing number natively at the task that uses it, on a Phase 10 router test container through the official runner's --target selector (target named in HANDOFF), run by the assistant: the soak, loop-lag, RSS and first frame in the OP8 soak; handshake and idle survival at OP13. First check whether the existing RestRttWindow samples already include DNS, TCP and TLS set-up, as approved BT17-PROBE does. No user-run labelled command and nothing inside trader-vps.
- Protection that remains: Measure before changing (NO GUESSING). The planning factor stays replaced by measured router numbers.
- Evidence: PLAN.md 2447-2449 (router_bench_2026-10-15.json: decode 5.0-6.3x, WS receive 9-15x); lane D F01/F05/F06 (PLAN 2493-2498); P12 approved BT-P13/BT17-PROBE and BT20-PRECOND; AGENTS 'NEVER run tests in the product container trader-vps'.

**P10-EARLY/P10/P0-2: Recorder fix: USD-M liquidation URL to /market/ws/!forceOrder@arr** (plan 660) -> **SIMPLIFY**
- Why: The deployed recorder already uses the routed /market path. Dropping dstream was overtaken by a measurement: dstream's all-market streams carry USD-M data, so COIN-M stays on per-symbol streams.
- Change: None. The tape_recorder.py change is already on origin/main and deployed; the dedupe/drop-dstream part is not done.
- Protection that remains: Liquidations stay recorded from both venues, labelled SAMPLE / lower bound, by the permanent standalone recorder.
- Evidence: origin/main deploy/router/tape_recorder.py:7-16 and :134 (UM_LIQUIDATIONS = wss://fstream.binance.com/market/ws/!forceOrder@arr), :582-593 (COIN-M per-symbol dstream); readme-answers LIQUIDATIONS-FOUR-VENUES-20261125 (scripts/public_liquidation_recorder.py), AUTOSTART-SERVICES-20261123.
- SKEPTIC CORRECTION (ALREADY_DONE -> SIMPLIFY): Only the URL fix is done (origin/main deploy/router/tape_recorder.py:134, UM_LIQUIDATIONS = .../market/ws/!forceOrder@arr). The claim that dropping dstream and deduplicating was overtaken by a measurement does not hold. The 2026-10-15 note concerns dstream's '!' streams. The later verified F10 (P10 PLAN 2499: the merged fstream /market !forceOrder@arr carries CM rows, st 2) and F11 (P12 PLAN 1574: one fstream /market subscription suffices; a dstream copy is only a redundant feed) confirm P0-2's intent. The recorder's per-symbol COIN-M dstream connection (tape_recorder.py:582-593) therefore duplicates the CM rows. Fix: first check on the router tape that the um files hold st=2 rows (F08, read-only). Then either drop the dstream copy from the standalone recorder through the official deploy, or deduplicate on (st, s, T) in the BT3 importer. Core is not changed. The recorder stays permanent (AUTOSTART-SERVICES-20261123). 'Deployed' cannot be verified from origin/main alone.

**P10-EARLY/P10/P0-3: HB-01/HB-02: send the vocabulary and ArmingV1/ReviewV1 to the brain lead** (plan 661) -> **SIMPLIFY**
- Why: The L0 side is on main, and one owner (Codex) now holds the Phase 9-20 code, so no message has anyone to go to.
- Change: No hand-off message. OP10's claim checks the brain plan block and arming schema against plan_vocab, arming and manage_vocab on main as a dependency check; the DecisionV1 plan-block form stays OP10's decision (LR-9).
- Protection that remains: One vocabulary with no fork (K21, HB-01 append-only migration). Brain plans are still validated by plan_vocab.
- Evidence: origin/main src/trader_domain/plan_vocab.py:34 and :1522 (migrate_b2_triggers), arming.py:13,38 (ArmingV1 L0), manage_vocab.py:35,744-749 (ReviewV1 directive); PLAN LR-9; AGENTS section 2 (Codex Phases 9-20); P12 approved BT-P12/6.0-P5 (same change for H-1..H-10); PR31 origin/codex/p9-ensemble not merged.

**P10-EARLY/P10/OP4-EARLY: OP4 may run early: it touches only Phase 3 packages, no P4 or P5 file** (plan 665) -> **OBSOLETE**
- Why: The premise is false now. Codex's Phase 5 PR216 changes OP4's files and adds ALL_TICKERS and AGGREGATE_TRADE.
- Change: OP4 starts after PR216 merges (one writer per file) and builds on PR216's stream kinds.
- Protection that remains: No concurrent edits to the same file. Phase 5 keeps priority.
- Evidence: origin/claude/p5-path-merge src/trader_domain/market_models.py:142-143 (ALL_TICKERS, AGGREGATE_TRADE); diff lists stream_names.py, parse_stream.py, marketdata/subscriptions.py, ingest.py, market_ports.py; AGENTS PARALLEL WORK LAW 1.

**P10-EARLY/P10/OP1: OP1 universe and authority corrections; Phase 10-11 key namespaces** (plan 758-793) -> **SIMPLIFY**
- USER 2026-11-26: HOT-TAPE-KEPT-20261126: keep the tape.* keys the kept TapeWriter reads (tape.enabled, tape.hot_depth_symbols, tape.aggtrade_hot); no tape.retention_days (storage governor). Every other OP1 behaviour, test and mutation stays; start after PR216 merges.
- Why: Everything is still needed and none of it is done. One change is required: the tape.* namespace has no keys left once OP5's TapeWriter is removed.
- Change: Keep every behaviour, test and mutation. Remove tape.* from the namespace list. Start after PR216 merges, because PR216 changes keys.py (hot file, L14).
- Protection that remains: active_set becomes HUMAN-only with AI reach NEVER, and set_active_universe/RISK_GOVERNOR are removed. The contract family decides eligibility, never the quote asset. Recording is never narrowed. No risk.limits meaning changes and no AI tool is added.
- Evidence: origin/main src/trader/config/keys.py:602-650 (PERPETUAL and USDT constants, active_set class A); registry.py:217-231 (set_active_universe, _RISK_GOVERNOR); no open branch changes these rows (p10-lane and p10-op2 diffs do not touch keys.py).

**P10-EARLY/P10/OP3-1: OP3.1 IntentIntake origin PLAN (core-internal port, never tool.sock or the 10-per-minute AI cap, own caps, PLAN decision record)** (plan 874-880, 905, 911, 913) -> **SIMPLIFY**
- Why: There is no tool.sock server and no 10-per-minute intake cap on main (brains are no-tools). P4/P5 already classify plan and fast-rule intents as IntentOrigin.AI, and AI origin requires brain authority. A third origin member would touch the closed P4 enum and P5's ownership rules for no gain.
- Change: Add no new IntentOrigin member. PLAN intents enter P5's existing IntentIntake as IntentOrigin.AI, carrying authority_kind PLAN or ARMING, authority_ref and trigger_ref pln_#occurrence (OP2 fields). Keep the plans.max_fires_per_10s and plans.max_inflight caps and the PLAN decision record linking pln_/arm_, dec_, ti_, the verdict, orders, fills and the trade. Drop the 'never through tool.sock' text, the tool.sock spy test and the 'PLAN origin through tool.sock' mutation.
- Protection that remains: Nothing trades without the brains: an AI-origin entry needs a valid authority (RISK.NO_BRAIN_AUTHORITY). One risk path (RiskGate, intake, ExecEngine), fire-rate caps and an auditable decision record.
- Evidence: origin/main src/trader_domain/risk_intent.py:149-158 (IntentOrigin AI covers brain plans, fast rules and code rule plans), :678 authority_ref_valid; grep of origin/main src finds tool.sock only in a keys.py comment (line 171); P12 approved BT-P12/BT15-b ('No tool.sock server'); P18 FN18-g.

**P10-EARLY/P10/OP3-3: OP3.3 E14 slippage reference from the freshest strict top (250 ms), cap = min(touch cap, plan entry bound)** (plan 882-886, 907-908, 913) -> **SIMPLIFY**
- Why: P5 E14 already caps every risk-increasing IOC entry against a reference and best-opposite price and never caps reduce-only, protective or emergency orders. Two later user decisions changed the pump-hunter path: MARKET entry, a 3% book-estimated cap, and no cap when sure. P5's check_entry_cap refuses every uncapped MARKET.
- Change: Reuse P5's cap_applies, cap_price and check_entry_cap. OP3 adds only three things: (1) the 250 ms freshness on the strict top (exec.entry.max_touch_age_ms), unless P5's PlanFacts reference already is a fresh strict top (read its producer first); (2) min(cap, the plan's entry bound); (3) the pump-hunter MARKET path, with a 300 bps cap estimated from the current book and the size cut so the estimated walk fits, or no slippage cap when the detector's confirmation meets the brains' pre-set condition. Path (3) is an exception to P5's 'an uncapped MARKET never leaves core' and to OP3's 'Must NOT raise any cap', for that path only. Keep the stale-touch NTC test and the 'cap from the touch, not the signal price' test.
- Protection that remains: Every hard limit and the liquidity caps (at most 0.1% of 24 h volume, 10% of visible depth, the minimum 24 h volume and the spread caps) bound every entry, a pump MARKET entry included. The protective stop goes on the exchange at once. Every other entry keeps the 15 bps cap. Reduce-only, protective and emergency orders are never capped.
- Evidence: origin/main src/trader/execution/tools.py:15-20, :168-215 (cap_applies, check_entry_cap, 'MARKET_AS_CAPPED_IOC'); src/trader_domain/exec_plan.py:89-93, :443; readme-answers PRICE-MOVES-LIMIT-ORDERS-20261119, PUMP-HUNTER-MARKET-20261122, PUMP-SLIPPAGE-3PCT-20261122, PUMP-NO-CAP-WHEN-SURE-20261122.

**P10-EARLY/P10/OP3-6: OP3.6 outbox events SURGE_DETECTED ... MANAGE_ACTION appended to the M§61 list** (plan 899-901) -> **SIMPLIFY**
- Why: The names are already in GLOSSARY. There is no code list of outbox events on main, and the plan's claim that OPPORTUNITY_DETECTED and REGIME_CHANGED 'exist already' is true only in the docs. A pre-registered list with no producer would be placeholder code (L16).
- Change: Each event name enters code in the task that produces it (OP7/OP9 SURGE_DETECTED, SHORTLIST_CHANGED, REGIME_CHANGED; OP11 PLAN_*, ARMING_CHANGED; OP2/OP11 FAST_BUDGET_EXHAUSTED; OP16 MANAGE_ACTION), append-only, with its consumer test.
- Protection that remains: The same events reach the portal, notifications and learning; the vocabulary stays append-only.
- Evidence: origin/main docs/GLOSSARY.md:869-871 (OP3 event names), :813 (REGIME_CHANGED); src/trader/bus/outbox.py has no event enum; grep of origin/main src finds no OPPORTUNITY_DETECTED or SURGE_DETECTED.

**P10-EARLY/P10/OP4: OP4 stream data: new kinds, strict and scan-grade decoders, MarketView facts, WarmBooks, WatchControl, TickTap, book.max_symbols 40** (plan 920-1017) -> **SIMPLIFY**
- Why: Core needs these live inputs: 24 h volume for the P4 volume floor, the DepthFact lower bound, hot aggTrade for V1/V2/NIS-C09, liquidations for V6/S11, and gaps for LR-5. P12's approved BT17 reuses OP4's aggTrade and WatchControl. But PR216 already adds ALL_TICKERS, AGGREGATE_TRADE, their routes, strict 24hrTicker and aggTrade decoders and the USD-M 24 h quote statistics. Archival recording of aggTrades and liquidations belongs to the standalone recorders, not the hub.
- Change: After PR216 merges, reuse its StreamKind.ALL_TICKERS and AGGREGATE_TRADE (no second AGG_TRADE name), build_all_tickers and build_aggregate_trade, the strict decoders, the AggregateTrade model and the USD-M quote-statistics producer. OP4 adds only: ALL_LIQUIDATIONS (SAMPLE; st and ps read in 'o'); PARTIAL_DEPTH with WarmBooks; the COIN-M 24 h volume conversion and the depth_fact, onboard_date and top facts PR216 lacks; WatchControl, accepting BT17's paper pins; TickTap; scan_decode with PLN-11; the LR-5/LR-10 4(c) StreamGap continuity rule; DepthFact.exact. OP4 records nothing. Re-point only the test lines that still use a now-read kind as the 'unknown' example after PR216 (the listed line numbers will have moved). Measure hot-set receive cost in the OP8 soak; hot.max_symbols and book.max_symbols are HUMAN keys.
- Protection that remains: Strict Decimal decoders for core. Scan-grade values never reach RiskGate or an order. A lower bound only shrinks a trade. More than 900 streams is refused whole. Held and pinned symbols are never unwatched. The churn budget and gaps on every loss of continuity stay. No private stream, no aggTrades/forceOrders REST names, scope law unchanged.
- Evidence: origin/claude/p5-path-merge (not merged): src/trader_domain/market_models.py:142-143; market_ports.py:515-520 (build_all_tickers, build_aggregate_trade); adapters/binance/parse_stream.py:145,356-359 (24hrTicker strict); stream_names.py:69-70; marketdata/session.py:128-130 (quote statistics); trader_domain/trade_display.py (AggregateTrade). origin/main market_models.py:133-142 lacks them; market_ports.py:311 counts aggTrade/forceOrder as UnknownEvent. P12 approved BT-P13/BT17-AGGTRADE-D19 and BT17-FEEDS; readme-answers AGGTRADES-LIVE-STREAM-20261124, PUBLIC-RECORDER-RAW-CLOCK-20261124.

**P10-EARLY/P10/OP5-REST: OP5 keyless REST rows and poll plan (OI, openInterestHist, taker ratio, basis, fundingInfo; dapi) on the RateGovernor DATA lane** (plan 1027-1043, 1054-1059, 1066-1068, 1072, 1074, 1078) -> **SIMPLIFY**
- Why: These are live inputs to core features: V7 OI_CHANGE (age part of the fact), dOI, D4 BASIS and funding. The recorder's files carry archival receive time, which is never execution freshness.
- Change: None, except lane D I1: dapi rows cost IP weight 1 each. The IP-weight model must count the standalone recorder's own openInterestHist/taker/basis sweeps against the shared 1000-per-5-min limit (see P10/OP5-RETIRE for the reserve).
- Protection that remains: Keyless GETs only, no signed endpoint (scope law), within rate.ip_weight_fraction. A 429 stops non-essential polls first and a 418 stops all but P5's allowed requests. The 24 h weight-ledger simulation and the 'openInterestHist counter not shared' mutant stay.
- Evidence: origin/main src/trader_domain/rate_budget.py:10-16 (Lane.DATA); deploy/router/tape_recorder.py:17-20,140-142 (recorder polls the same 5m statistics); readme-answers PUBLIC-RECORDER-RAW-CLOCK-20261124; PLAN lane D I1 (2519-2520).
- SKEPTIC CORRECTION (KEEP -> SIMPLIFY): Part of this item duplicates PR216, which is not merged. origin/claude/p5-path-merge already adds the /fapi/v1/openInterest and /dapi/v1/openInterest rows (market_endpoints.py:298-312), the TradeOpenInterest parse (parse_market_rest.py:97) and the shared fundingRate/fundingInfo quota of 500 requests per 5 min per IP (adapters/binance/funding_budget.py). Reuse them. fundingInfo MUST charge that same funding counter, or the shared exchange limit is double-spent. OP5 adds only the /futures/data openInterestHist, takerlongshortRatio and basis rows (dapi at weight 1, lane D I1), the fundingInfo row, a shared 1000-per-5-min pool counter and the poll plan. Everything else stays: the DATA lane, the 429/418 order, the 24 h weight-ledger simulation including the recorder's measured sweeps, the 'counter not shared' mutant, and keyless GET only.

**P10-EARLY/P10/OP5-TAPE: OP5 TapeWriter (core and scout instances: forceOrder, OI/ratio/basis 5m, hot aggTrade, hot depth20, kline_1m for every pair; JSONL, gzip, retention), tape.* keys, cross-host dedupe** (plan 1024-1025 (tape.py), 1044-1048, 1060-1064, 1069, 1071, 1074 (dedupe and gap mutants)) -> **SIMPLIFY**
- USER 2026-11-26: HOT-TAPE-KEPT-20261126 (the user rejected dropping it): Phase 10 keeps recording the raw data of hot symbols, so small-cap pumps outside the standalone recorder's top-50 set can be replayed. Core's TapeWriter keeps hot aggTrade and hot depth20@500ms (tape.hot_depth_symbols 10, tape.aggtrade_hot true) for hot and held symbols, and scout keeps kline_1m for every pair unless the standalone recorder already records it. A symbol and feed the standalone recorder already writes (top-50 live aggTrade, forceOrder, OI/ratio/basis 5m) is not written twice and its REST endpoints are not polled twice inside the shared IP limit. Retention follows the storage governor and NVMe free-space floor like the other recordings (no fixed 90-day prune). TapeView's stale-or-gapped-window WITHHOLD rule stays. The step 'retire the temporary /data/recorder' is obsolete: the standalone recorder is permanent (AUTOSTART). The gap goldens, the stale-tape test and the 'gap not logged' and 'stale tape used' mutants stay; the cross-host dedupe test and mutant stay only if core and scout both write one feed.
- Why: It duplicates the permanent standalone recorders: liquidations from four venues, Binance OI/taker/basis 5m, depth snapshots, top-50 live aggTrades and Bybit/OKX ratios. The 1m klines for every pair come from the Binance archive mirror. P12's approved BT4 already dropped the in-core recorder. Retention becomes a recorder setting.
- Change: Delete the TapeWriter, both instances, the tape.* keys, the 'dedupe across the two hosts' test and the 'dedupe without st' mutant. If a consumer later measures that the top-50 live recording plus per-day archive files are not enough for hot aggTrade or hot depth20 (OP14 O-3, BT17-BT19), the feed is added to the standalone recorder, as approved BT4 does, never as a core writer.
- Protection that remains: No protection is lost: archival data stays recorded 24/7, auto-started and watched by MONITOR-ALERT-EARLY. Core never writes archive files, and Phase 12 keeps its no-look-ahead import rules.
- Evidence: origin/main deploy/router/tape_recorder.py:1-60,134-142; scripts/public_market_recorder.py (live aggTrade at :816-846, ratios); scripts/public_liquidation_recorder.py; readme-answers AUTOSTART-SERVICES-20261123, MORE-MARKET-DATA-20261124, AGGTRADES-LIVE-STREAM-20261124, LIQUIDATIONS-FOUR-VENUES-20261125; P12 approved BT-P12/BT3, BT4 and BT-DESIGN/C1 (1m klines from the archive).

**P10-EARLY/P10/OP5-TAPEVIEW: OP5 TapeView: as_of, quality and gaps; a feature on a stale or gapped series is WITHHELD (REQ-10-17)** (plan 1049-1050, 1070, 1074) -> **SIMPLIFY**
- Why: The protection is real (no decision on stale or gapped data). The disk tape behind it is removed, so the view becomes the in-memory polled series.
- Change: Keep TapeView as an in-memory view of the polled series (as_of, quality, logged gaps with exchange times). Keep the stale-series fixture test and the 'gap not logged' and 'stale series used' mutants on it. Gap goldens run on the in-memory series.
- Protection that remains: A feature whose series is stale or has a gap in its window is WITHHELD, never imputed.
- Evidence: PLAN 1049-1050 (REQ-10-17); plan_eval keeps the L0 in-memory tape (PLAN LR-7 item 8, RETENTION_MS).

**P10-EARLY/P10/OP5-RETIRE: Retire the temporary /data/recorder after a parity check; the 20% weight reserve held 'until OP5 retires it'** (plan 1039, 1051-1052, 1076) -> **OBSOLETE**
- Why: The recorder is permanent. The trader-vps image entrypoint starts it on every container start.
- Change: Drop the parity check and the retirement request. The recorder/mirror weight reserve becomes permanent, sized from their REST weight measured at container start (P19 FN26-c), not a fixed 20%.
- Protection that remains: The shared IP weight stays under the exchange limits for core and recorder together.
- Evidence: readme-answers AUTOSTART-SERVICES-20261123, AUTOSTART-TO-CODEX-20261123; P20 FN33-legacy-recorder (OBSOLETE) and P19 FN26-c in AMENDMENT SIMPLIFY-P17-P20-20261126; P12 approved BT-P12/BT3 ('The recorder is no longer temporary').
- SKEPTIC CORRECTION (OBSOLETE -> OBSOLETE): Dropping the retirement and the parity check is right: the recorder is permanent (AUTOSTART-SERVICES-20261123; P20 FN33-legacy-recorder; P12 BT3). The reserve wording needs a fix. The per-IP-pool reserve guards against an exchange 429/418 ban on the shared home IP, which would also block core's REST reads and protective requests. Keep the 20% reserve as the default until the P19 FN26-c measurement of the recorder's real usage replaces it with a measured value. It is never removed, and never sized before that measurement exists. Also update the stale 'Temporary ... until the Phase 3 hub takes over' docstring of tape_recorder.py:2-5 in its next official deploy.

**P10-EARLY/P10/OP6-ORDERKIND: intent_of_plan order kind: LIMIT, TIF IOC (GTX only in PAPER and SIMULATION)** (plan 1182) -> **OBSOLETE**
- Why: The user later decided that the pump hunter enters at MARKET on a confirmed real pump or dump, with its own 3% cap or no cap when sure. Limit orders stay the rule for every other entry.
- Change: Pump-hunter rule intents carry MARKET under the pump cap rules of P10/OP3-3. Every other plan intent stays LIMIT IOC (GTX only in PAPER and SIMULATION), as written.
- Protection that remains: Risk Engine, size and liquidity caps, the protective stop at once, daily loss and drawdown limits, and the 15 bps cap for non-pump entries.
- Evidence: readme-answers PRICE-MOVES-LIMIT-ORDERS-20261119, PUMP-HUNTER-MARKET-20261122, PUMP-SLIPPAGE-3PCT-20261122, PUMP-NO-CAP-WHEN-SURE-20261122.

**P10-EARLY/P10/OP8-TESTS: OP8 container test (no key or vault path, cannot open core.sock), ARM64_SPOT_TESTS append, bar store at most 400 MB at 1000 pairs** (plan 1347, 1393-1396) -> **SIMPLIFY**
- Why: The emulated arm64 and container legs are dropped by the approved standing changes. The OS-isolation checks themselves are real and stay.
- Change: Remove the ARM64_SPOT_TESTS append; the final-train native router A/B run covers decode and framing bytes on arm64. Run the isolation checks (environ, cmdline and open files hold no key or vault path; cannot open core.sock; GET and SUBSCRIBE only) as x86 synthetic image controls (scripts/container_checks.py), then a native trial of the derived image on a throwaway router test container (CROSS/GATE-C-CONTAINER). The 400 MB bound becomes a unit computation of column bytes plus one RSS measurement in the native soak.
- Protection that remains: The same isolation assertions, the transport spy and the memory bound.
- Evidence: AMENDMENT SIMPLIFY-P17-P20-20261126 CROSS/GATE-C-CONTAINER; origin/main scripts/container_checks.py, scripts/linux_gate.py:319 (ARM64_SPOT_TESTS) and :5801 (--target).

**P10-EARLY/P10/OP8-SOAK: OP8 acceptance: GREEN plus arm64 plus container; the user runs a labelled router soak after the deploy** (plan 1401-1402) -> **SIMPLIFY**
- Why: No emulation legs. The assistant can measure natively on a test container, and nothing is measured inside trader-vps.
- Change: Acceptance follows P10/ACCEPT-LEGS. The assistant runs the soak (CPU and RSS of scout and core, core loop-lag p99, SUBSCRIBE-to-first-frame) natively on a Phase 10 router test container through the official runner, target named in HANDOFF, before the deploy. The numbers replace the section 8 estimates. Deploy goes through the official deploy tools under the 2026-11-05 delegation; the image swap in RouterOS stays the user's act.
- Protection that remains: Measured router CPU, memory and loop-lag before production. Production data untouched.
- Evidence: AGENTS 'NEVER run tests in trader-vps'; readme-answers ROUTER-THREE-CONTAINER-CAPACITY-20261124; 2026-11-05 deploy delegation (AGENTS section 4 'Pull requests').

**P10-EARLY/P10/ACCEPT-LEGS: Acceptance lines and task markers 'arm64', 'container' and 'GREEN plus arm64' for OP2-OP8** (plan 754, 791, 796, 859-860, 865, 916, 921, 1014, 1020, 1076, 1081, 1221, 1226, 1327, 1332, 1347, 1401) -> **SIMPLIFY**
- Why: The arm64 leg is QEMU emulation, which proves bytes, never timing, and the approved amendments drop it everywhere.
- Change: Per task: the pre-gate plus import-graph focused legs with a receipt. Native router-pytest through the closed --target selector only for router-specific subjects (decoder or golden bit-identity is covered by the final-train native A/B run; timing and memory in the OP8 soak). ONE x86 whole gate plus ONE router A/B run in the Phase 10 final train. P4 golden re-pins in OP2 keep their reason in the hand-off (pins move with their files).
- Protection that remains: Determinism goldens are hashed and still checked on real arm64 (router) and x86, under PYTHONHASHSEED 0 and 4242. Property files stay at most 3 s on Linux leg B.
- Evidence: AMENDMENT SIMPLIFY-P17-P20-20261126 standing changes; AMENDMENT SIMPLIFY-P12-P13-20261126 (BT-P12/6-X-ARM64); learning amendment LE-CROSS/S8-GATE-2.

**P10-EARLY/P10/MUTATIONS: Mutation lists of OP0-OP8 (host driver, every mutant killed, kill table in the hand-off)** (plan 752, 789, 855-857, 913-914, 1011-1012, 1074, 1215-1219, 1321-1325, 1398-1399) -> **SIMPLIFY**
- Why: Re-running unchanged kills is waste.
- Change: Each mutant runs once on x86 when its task lands, with the killing test recorded. A rerun happens only when the mutant's subject, killing test, import-graph affected set or refusal path changed (lesson 46). The restore is verified by lock-free clean-tree identity, not a gate rerun. Reuse the Lane E kills already recorded for unchanged subjects. Drop the mutants of removed items (tape dedupe, the tool.sock origin).
- Protection that remains: Zero survivors. Every safety mutant is killed by a named deterministic test (L9).
- Evidence: AMENDMENT SIMPLIFY-P17-P20-20261126 CROSS/GATE-MUTATION; P12 BT-P12/6-X-MUT; .cache/claude-85437152/laneC/OPE-6.json and OPE-7.json (impl.mutations, fix.mutations).

**P10-EARLY/P10/M0-MULTIVENUE: P10-M0 keyless time-endpoint RTT and offset probes to Bybit and OKX (P10 AMENDMENT 2), extended to Kraken by the Kraken plan** (plan 2463 (amends P0-1 at 659); kr-design PLAN 783) -> **SIMPLIFY**
- Why: Neither P0-1 nor the draft mentions it. The adapters already expose server_time_ms and server_time_offset (origin/main adapters/base/interface.py:124-132; Bybit /v5/market/time at bybit/endpoints.py:178). There is no separate M0 lane: measure each venue's RTT and offset natively from the Phase 10 test container at OP13, together with the fapi handshake and idle-survival numbers. Nothing runs inside trader-vps.
- Added by the skeptic (missed by the draft).

**P10-EARLY/P10/OP4-PLN11-FALLBACK: 'If OP4 runs before OP0, OP4 creates test_plans_static.py with PLN-11 and OP0 extends it'** (plan 1007-1009) -> **OBSOLETE**
- Why: OP0 already delivered tests/architecture/rules/plans_static.py and test_plans_static.py on origin/main (f49240632a). OP4 only appends the PLN-11 scan_decode import rule with one violating fixture.
- Added by the skeptic (missed by the draft).

### Unchanged or already delivered

| Item | Verdict | Note |
|---|---|---|
| P10-EARLY/P10/P0-4: HL-01: reserve TriggerEngine, PlanBook, ArmingBook, FastLane, ExitEngine in LATER_PHASE_CL | ALREADY_DONE | origin/main tests/architecture/rules/scope.py:229-241. |
| P10-EARLY/P10/P0-5: Scratch fixtures and oracles (FX-1, FX-3 DSL, FX-4 crash days, Fraction oracles) | ALREADY_DONE | origin/main tests/unit/scanner/data/fx1_scan.json.gz, fx4_crash.json.gz; tests/unit/trigger/support/streams.py (FX-3 DSL); tests/unit/trigger/oracles/fraction_eval.py; tests/unit/scanner/oracles/*.py; commit 06583bd668. |
| P10-EARLY/P10/LANE-E: Lane E: early pure L0 code of OP6, OP7, OP15 in a separate worktree | ALREADY_DONE | origin/main 06583bd668 (plan_vocab, arming, plan_eval, scan_features, btc_state, surge, regime_v1, scan_rank, manage_vocab, manage_eval), 54578b2b94 (scan_vocab), f49240632a (PR24); PLAN AMENDMENT 2026-10-29 line 2579. |
| P10-EARLY/P10/OP0: OP0 guardrails: scope rows, AR-P-10 contracts, PLN-1..10, plans package, GLOSSARY/ARCHITEC | ALREADY_DONE | origin/main tests/architecture/rules/scope.py:740-745; pyproject.toml:677-699 (three contracts); tests/architecture/rules/contracts.py:54-58,151; tests/architecture/rules/plans_static.py + test_plans_static.py (PLN-1..10); src/trader/plans/__init__.py; docs/GLOSSARY.md:521-526,1113-1114; docs/ARCHIT |
| P10-EARLY/P10/OP2: OP2 Phase 4 amendments: recorded intent fields, FAST hard limits, clip chain, FAST gates,  | KEEP | These are real money limits and risk calculation: the FAST budget, the size factor that only shrinks, the lower-bound depth and the leverage inside [L*, L_hi]. The Q3 and Q10 defaults were taken. |
| P10-EARLY/P10/OP3-2: OP3.2 tx1 refuses an intent at or after not_after_utc_ns (PLAN_EXPIRED) | KEEP | This is real freshness: nothing is sent after the plan's or the authority's validity. |
| P10-EARLY/P10/OP3-4: OP3.4 the manual lock covers every non-MANUAL origin, PLAN included | ALREADY_DONE | origin/main src/trader/execution/intake.py:161-185 (ownership_refusal, SYMBOL_LOCKED_MANUAL); src/trader/execution/engine.py:807-816. |
| P10-EARLY/P10/OP3-5: OP3.5 exit reasons group B mapped to M§23 categories | ALREADY_DONE | origin/main src/trader_domain/exec_machine.py:2645-2668 (ExitReason: TIME_STOP_HIT, PLAN_INVALIDATED, FUNDING_AVOIDANCE, CLUSTER_DRIFT_REDUCE, TRADFI_SESSION_CLOSE, BTC_SHOCK_TIGHTEN); src/trader_domain/manage_vocab.py:172-203 (category map); docs/GLOSSARY.md:789-791. |
| P10-EARLY/P10/OP3-7: OP3.7 P5 AMENDMENT 2's dispatch refusal without authority stays | KEEP | This is the real 'nothing trades without the brains' guard and a statement of no change. |
| P10-EARLY/P10/OP6-L0: OP6 6.6 trigger vocabulary (record, 34 kinds, grammar, three-valued E-time semantics, impl | ALREADY_DONE | origin/main src/trader_domain/plan_vocab.py (1553 lines), plan_eval.py (1591), arming.py (651), commit 06583bd668; plan_eval.py:44-59 G5 AdaptView (learning amendment LE-EARLY/LE8-b ALREADY_DONE). |
| P10-EARLY/P10/OP6-REMAINING: OP6-C/OP6-R remainder: the LR-1..LR-10 readings, ParamSpec binding (LE2), hot V1/V2 forms  | KEEP | These are real correctness fixes: fail-open paths closed, lower-bound facts, C5 coverage, cross cadence and the pre-activation cross. ParamSpec bounds are what limit the bot's self-tuning (LE8-c KEEP). |
| P10-EARLY/P10/OP6-INTENT: OP6 intent_of_plan: book, rv_, dec_/arm_, trade_ref, trigger_ref pln_#occurrence inside th | KEEP | This is the single intent builder. trigger_ref in the ti_ hash makes a replay a RISK.DUPLICATE_INTENT, which is real idempotence. |
| P10-EARLY/P10/OP6-TESTS: OP6 goldens G-T01..G-T10, named sequences T-SEQ, arming goldens, property file 1 (TP-1..TP | ALREADY_DONE | origin/main tests/unit/trigger/test_plan_eval_goldens.py:1-19 (G-T01..G-T09, T-SEQ-05/06/07/09; G-T10 deferred to OP11), test_plan_vocab.py (T-SEQ-11), test_arming.py, test_trigger_properties.py (TP-1,4,5,6,7,8,9). |
| P10-EARLY/P10/OP7-L0: OP7 scan features, BtcState, SurgeDetector, regime v1 (LE8 hysteresis, flip budget), ranki | ALREADY_DONE | origin/main src/trader_domain/scan_features.py (1866 lines), btc_state.py, surge.py, regime_v1.py, scan_rank.py, scan_vocab.py; tests/unit/scanner/* incl. test_scanner_canaries.py and test_scanner_properties.py; commits 06583bd668, 54578b2b94, f49240632a; learning amendment LE-EARLY/LE8-a ALREADY_DO |
| P10-EARLY/P10/OP7-REMAINING: OP7-R/OP7-C remainder: regime lock publishes UNKNOWN (LR-8a), S5 Donchian producer, knowle | KEEP | These are the user's knowledge-canon vocabulary (KNOWLEDGE CANON 2026-10-15) and fail-closed regime fixes. The ParamSpec binding bounds self-tuning. |
| P10-EARLY/P10/OP8-SCOUT: OP8 scout: keyless separate process (uid 1004, scoutlink group, scout.sock 0660), kline_1m | KEEP | The protection is real: the scout runs in its own uid and holds no key, isolated at the OS level. The CPU split is justified by the measured 9-15x WebSocket receive cost on the router. Core checks frame sequence and age at the boundary. Q4 default taken. |
| P10-EARLY/P10/MUSTNOT: 'Must NOT' lines of OP0-OP8 | KEEP | SKEPTIC CORRECTION (KEEP -> KEEP): Every boundary is kept, but one line conflicts with delivered code and needs rewording. OP4's 'name forceOrders ... or /futures/data in BinanceAdapter' contradicts P5's signed reconciliation read of the account's own forceOrders through gate.read (origin/main adapt |
| P10-EARLY/P10/OP7-XV: OP7 features add the cross-venue XV block (information only; it never opens a trade) | KEEP | Added by the skeptic (missed by the draft). |
| P10-EARLY/P10/OP4-BOOK40: book.max_symbols default 25 to 40 (HUMAN key, bound 100 unchanged; Q5) | KEEP | Added by the skeptic (missed by the draft). |

### Open questions raised by the reader (settled by the approval note or left to the phase owner)

- OP5: core's 5-minute polls of openInterestHist, taker ratio and basis share Binance's 1000-requests-per-5-minutes IP limit with the standalone recorder's sweeps of the same endpoints (deploy/router/tape_recorder.py:140-142). Measure the recorder's real usage first (P19 FN26-c), then fix core's poll cadence and the permanent reserve. This is a measurement, not a user question.
- Hot aggTrade and hot depth20 for hot symbols outside the top 50 are no longer taped by core. OP14 (O-3, the 5 ms what-if) and BT17-BT19 should check whether the top-50 live recording plus per-day archive files are enough. If not, add the feed to the standalone recorder, as approved P12 BT4 does.
- Phase 10 has no dedicated router test target: ROUTER-PHASE-DEDICATED-TARGETS-20261124 maps only Phases 5, 6 and 7. The phase owner names one in HANDOFF before the first native run.
- OP2 (PR45, origin/claude/p10-op2, merge-base 2026-10-29) and the OP6-R/OP7-C branches (origin/claude/p10-lane) must be requalified on main after PR216 and wave B merge, because PR216 changes risk_evaluate, risk_inputs, risk_replay and risk_verify. The owner decides whether to merge the branch forward or rebuild on the simplified files.
- OP3-3: read who produces P5's PlanFacts.reference_price before adding the 250 ms touch-age rule. It may already be a fresh strict top, in which case only the plan-bound min() and the pump-hunter cap remain.

## Sections 3 and 4: conflicts and architecture (plan lines 163-560)

Sections 3 and 4 (plan lines 163-560) settle 39 design conflicts and describe where Phases 10-11 run, which packages they add, and which interfaces they take from Phases 3-9 and hand to Phases 12-19. The real protections all stay: nothing trades without a brain arming or plan, a lapsed arming or a total AI outage disarms everything, the fast-entry limits belong to the user, the depth lower bound can only shrink size, a FULL RiskGate.evaluate runs at fire time, every commit is durable, and the price data must be fresh. Later decisions settled many conflicts: K1 by the AI-health producer with quorum one, K18/K19/K20/K28/K29/K38 by the defaults the user adopted in readme row 198, K24 by the 30 s approval, K26 by the MARKET entry and slippage caps for the pump hunter, K22 by measured container memory, K31 by the recorder fix already done, K34 by the two-leg primitive on main, and K3 by the lab research queue that starts after Phase 12. In the architecture, the SI9 safe box moves venue keys, signing and the spare single-use write connections into trader-sbox (K7 is already built in the sbox gate). The tape that core and scout would archive duplicates the deployed standalone recorders, so it is dropped. P4's gate interfaces and P5's intake, Guard HOLD_PROTECTED, PaperVenue and two-leg code already exist. The main cuts are the new IntentOrigin PLAN, the scan.placement two-mode switch, the auto-reduce switch and a new linux_gate perf subcommand. Sections 3-4 contain no self-tamper fence, and the 11 delivered L0 modules contain only input validation.

Final verdicts: ALREADY_DONE 11, KEEP 43, OBSOLETE 10, REMOVE 1, SIMPLIFY 12

### Items that change the plan (approved)

**P10-DESIGN/K1: Total AI outage** (plan 168-179) -> **OBSOLETE**
- Why: The winner and its effects stand. AI-HEALTH-PRODUCER-20261121 confirms that the AI_UNAVAILABLE gate blocks every risk-increasing intent, manual orders included. The definition of 'total outage' (FINAL or RISK role cannot be filled) was overtaken by AI-HEALTH-QUORUM-ONE (one healthy brain is enough) and AI-HEALTH-LOCAL-NOT-COUNTED (only external brains count).
- Change: Keep the winner and the three effects: every arming DISARMED, AI_UNAVAILABLE blocks every risk-increasing intent, protection continues under HOLD_PROTECTED. Keep 'no M§67 fallback'. Replace the parenthetical with: total outage = no external brain healthy on fresh measured evidence, or that state unknown, as reported by the AI-health producer. The local Ollama never counts.
- Protection that remains: Fail-closed AI gate (G07/RK-81) for every risk-increasing order. Armings disarmed on outage. Exchange-side protection keeps working.
- Evidence: origin/main src/trader_domain/risk_codes.py:94 AI_UNAVAILABLE; src/trader/execution/guard.py:61-80,290 HOLD_PROTECTED. The producer is on branch origin/claude/p5-path-merge src/trader/agent/brain/health.py (PR216), not merged. readme AI-HEALTH-PRODUCER-20261121 and its two amendments.

**P10-DESIGN/K3: SL-C1** (plan 190-194) -> **OBSOLETE**
- Why: The retest mechanism is overtaken: PLAN-SIMPLIFY-P12-P16 item (2) and the approved BT16-b put SL-C1..C9 in the lab's first research queue after Phase 12 closes, not on a quarterly Phase 15 schedule.
- Change: Keep SL-C1 as a SIMULATION-only lineage (forward shadow, Q19) that never goes to PAPER unless a lab test passes the gate. Replace 'quarterly Lab retest through the Phase 15 queue' with 'retested in the lab research queue after Phase 12 closes'.
- Protection that remains: A rejected strategy never trades. The burned 2026-06-17..10-15 window stays (P12 4.5-PARTITION).
- Evidence: readme PLAN-SIMPLIFY-P12-P16-APPROVED-20261126 (2); .cache/p12-design/PLAN.md AMENDMENT SIMPLIFY-P12-P13 rows BT-P12/BT16-b and 4.5-PARTITION; readme row 169 (SL-C1 rejected).

**P10-DESIGN/K6: Latency budgets** (plan 210-219) -> **SIMPLIFY**
- Why: The sub-1 ms p99 local path (lookup + trigger + evaluate) is the user's SPEED requirement (readme row 172) and stays. The 'honest limit' text is obsolete: there are no QEMU/arm64 emulation legs now, and native router tests run through router-pytest --target by the assistant, not as a probe the user runs.
- Change: Keep (a) p99 < 1 ms and (b) frame to bytes out with the 2 durable commits and the sbox hop (P10 AMENDMENT 3). Measure both on the x86 focused leg and natively on the phase's test container through router-pytest --target. Its per-container lock gives the 'strict single-container' run. Drop the emulated arm64 operation-count leg and the user-run probe. Run the loaded case (all-market arrays replayed) once in the final train. If the native M0/OP13 measurement shows (b) is unreachable with the durable path, take it to the user with the numbers (see open questions).
- Protection that remains: Durable commits before send stay inside (b). The speed requirement is still measured on target hardware.
- Evidence: readme row 172 (SPEED, below 1 ms at p99); AGENTS.md 'Testing on the router'; .cache/p17-design/PLAN.md AMENDMENT SIMPLIFY-P17-P20 standing changes; readme APPROVAL-VALIDITY-30S-20261122 (native ~15 s judge to TX1 FULL).

**P10-DESIGN/K10: Intake origin PLAN** (plan 242-249) -> **SIMPLIFY**
- Why: A new IntentOrigin member duplicates what main already carries. IntentOrigin.AI's docstring covers brain plans, fast rules and code rule plans. TradeIntent carries authority_kind PLAN/ARMING, and the L0 PlanOrigin is BRAIN_PLAN/RULE/FAST. The other reason given (avoid tool.sock and its 10-per-minute AI cap) is gone: no tool.sock exists (no-tools brains).
- Change: Add no PLAN origin. TriggerEngine/FastLane pass intents in-process to IntentIntake as IntentOrigin.AI, carrying authority_kind PLAN or ARMING and the plan's PlanOrigin. Derive the learning origin from these as written. ExitEngine reduces go to the gate as GateOrigin.SYSTEM, which already exists and is never RISK_INCREASING. Drop the tool.sock sentence.
- Protection that remains: RISK.NO_BRAIN_AUTHORITY on every risk-increasing intent, and the order manager refuses again. The manual lock (AI vs MANUAL ownership refusal) covers plan intents. SYSTEM is never risk-increasing.
- Evidence: origin/main src/trader_domain/risk_intent.py:149-158 (IntentOrigin AI/MANUAL), :224-226 (AuthorityKind), :739-740; plan_vocab.py:311 PlanOrigin; guard_wire.py:309 GateOrigin SYSTEM; execution/intake.py:173-178; src/trader/tools/ holds only __init__.py; P17 FN18-g and P12 BT15-b (no tool.sock).

**P10-DESIGN/K15: Process placement (scout)** (plan 281-287) -> **SIMPLIFY**
- Why: The user adopted a separate keyless process (row 198), and it isolates scan load from Guard and protection. Keeping a HUMAN switch scan.placement {SCOUT, CORE} means two code paths and two test sets for a fold-back nobody has asked for.
- Change: Build the scout placement only. Drop scan.placement and the CORE mode. If M0 measures that the scan fits in core with margin, ask the user once at that point instead of carrying both modes.
- Protection that remains: Scout is keyless, with no vault and no core.sock (OS isolation). Guard and protection are not delayed by scan bursts.
- Evidence: readme row 198 ('the all-market watcher runs as its own process under a separate user with no key').

**P10-DESIGN/K19: Correlation drift after entry** (plan 313-317) -> **SIMPLIFY**
- Why: The user chose 'tighten and ask for a review, no forced sale' (row 198). A HUMAN switch manage.cluster.auto_reduce (default false) adds an auto-REDUCE path that nobody uses.
- Change: Drop manage.cluster.auto_reduce and the auto-reduce code path. Keep the PORTFOLIO_RISK review, break-even tightening at +1R or better, and P4's entry block.
- Protection that remains: P4 correlation/cluster caps still block new entries. The review can close or tighten.
- Evidence: readme row 198 ('a correlation change after entry tightens and asks for a review, no forced sale'); no manage.cluster key on origin/main.

**P10-DESIGN/K22: Memory 5/6 GiB** (plan 330-332) -> **OBSOLETE**
- Why: Fixed container numbers were replaced by measured limits: P20 FN33-containers sets memory-high/max from the FN35 native measurement under MX-2. trader-vps currently runs with memory-max 14 GiB.
- Change: Replace with: trader-vps limits come from the FN35 measurement (MX-2). Scout's memory counts inside trader-vps.
- Protection that remains: Memory limits set from real measurement.
- Evidence: .cache/p17-design/PLAN.md AMENDMENT SIMPLIFY-P17-P20 row P20/FN33-containers; AGENTS.md router list (trader-vps memory-max 14 GiB).

**P10-DESIGN/K23: Loop lag** (plan 334-337) -> **SIMPLIFY**
- Why: The approved learning amendment asks for one loop-lag governor (one scheduler, one loop-lag governor). Separate shed and pause mechanisms would duplicate it.
- Change: One shared loop-lag governor with ordered levels: Phase 10 sheds scan work at plans.shed.loop_lag_ms 20, and the LE9/BT20 shadow pauses at 50 ms. Phase 3's 500/2000 ms verdict thresholds stay unchanged.
- Protection that remains: Scan and shadow work yield before Guard and protection. The Phase 3 verdicts are unchanged.
- Evidence: .cache/learning-design/PLAN.md AMENDMENT SIMPLIFY-LEARNING-20261126 (line 'one scheduler, one loop-lag governor').

**P10-DESIGN/K24: Verdict life 3000 vs 5000 ms** (plan 339-342) -> **OBSOLETE**
- Why: Overtaken by APPROVAL-VALIDITY-30S-20261122 (exec.risk.max_verdict_age_ms 30000).
- Change: Replace with: the verdict life is 30000 ms (APPROVAL-VALIDITY-30S). HL-02 is closed. The trigger still evaluates fresh at fire.
- Protection that remains: Fresh FULL evaluate at fire, and current-state checks at commit, TX1 and TX2.
- Evidence: origin/main src/trader/config/keys.py:2139-2141 (5000); origin/claude/p5-path-merge keys.py:2150-2151 (30_000, PR216, not merged); readme APPROVAL-VALIDITY-30S-20261122.

**P10-DESIGN/K34: SL-C2 two legs** (plan 387-388) -> **OBSOLETE**
- Why: The premise 'P5 has no two-leg primitive' is false now: the two-leg coordinator is on main (MV23), as P10 AMENDMENT 2 recorded.
- Change: Replace with: the two-leg primitive exists. SL-C2 stays a lab research candidate (post-Phase-12 queue), with legs counted gross (P4 AMENDMENT 2).
- Protection that remains: Gross leg accounting in P4.
- Evidence: origin/main src/trader/execution/two_leg.py (eee9ab24a3, 519f37da58, 65095852ef MV23); P10 AMENDMENT 2 ('K34: the two-leg primitive exists').

**P10-DESIGN/4.1-HDR: Runtime placement header (trader-vps 5/6 GiB)** (plan 419) -> **OBSOLETE**
- Why: The fixed memory figure was overtaken (K22). The runtime now includes the safe-box container (SI9).
- Change: Header reads: router containers trader-vps (core, scout), trader-sbox (keys, signing, gate), trader-brain (brains); memory limits from FN35.
- Protection that remains: N/A.
- Evidence: P20 FN33-containers; P10 AMENDMENT 3 (SAFE BOX).

**P10-DESIGN/4.1-SCOUT: scout process row** (plan 423) -> **SIMPLIFY**
- Why: 'Writes its own tape files (kline-all)' duplicates the daily history mirror, which delivers every pair's 1m klines and which Phase 12 imports. On main, gid 1004 is the coresock group (core.sock access), so the planned uid 1004 must not get that group.
- Change: Drop scout's tape writing. Same-day path labels use the barstore (24 h of 1m bars) and OP14 records. Keep everything else: keyless, no vault, no core.sock, public streams only, 1 Hz ScanSnapshot and SurgeAlarm over scout.sock, venues per AMENDMENT 2. The scout account gets its own primary group, never gid 1004 (coresock) or 1005 (supctl).
- Protection that remains: OS isolation: scout can open neither the vault nor core.sock (checked by the P18 socket test).
- Evidence: origin/main deploy/router/Dockerfile:60 and README.md:26 (coresock 1004, supctl 1005); readme HISTORY-DAILY-FULLSPEED-20261125; P12 approved rows BT3, BT-DESIGN/C1.

**P10-DESIGN/4.1-CORE: core process row ('holds the vault key')** (plan 424) -> **OBSOLETE**
- Why: The SI9 safe-box split moves venue keys, signing and the exchange write path (with its spares) into trader-sbox's gate (P10 AMENDMENT 3). The core vault is an interim holder that is retired at SI9 (Q-SI3-1/A3; P20 FN32-files).
- Change: core: holds no venue key after SI9; keeps the hub, tiers, intel, plans, P4 RiskEngine, P5 ExecEngine, Guard, Recon, Store. Add a trader-sbox row: gate, venue keys, signing, spares; no scan, no plans. Until SI9 merges, the interim core vault of Q-SI3-1/A3 applies.
- Protection that remains: Secrets stay in the vault, now in the safe box. Trading keys have no withdrawal right.
- Evidence: origin/main src/trader_safebox/gate/{senders,conn,venueio}.py; P10 AMENDMENT 3; .cache/p17-design/PLAN.md row P20/FN32-files; SI9 branches origin/claude/p6-si9-*, origin/codex/p6-si9-* not merged.

**P10-DESIGN/4.2-L0-NEW: L0 still to write (rule_specs, plan_records, plan_ports, Phase 3 appends)** (plan 460-461,472-478) -> **SIMPLIFY**
- Why: Not on main. OP4's AggTradeEvent is also the type the approved BT17 consumes.
- Change: None.
- Protection that remains: Typed, strict records for new stream kinds.
- Evidence: origin/main src/trader_domain has no rule_specs.py, plan_records.py or plan_ports.py; market_models.py:133-142 has only the Phase 3 StreamKinds.
- SKEPTIC CORRECTION (KEEP -> SIMPLIFY): plan_records.py (line 472) would redefine records that already exist on main: SurgeRecord (surge.py:187), ShortlistChange (scan_rank.py:335) and ScanSnapshot (scan_features.py:1670). Import and reuse them (single definition, no duplicate code). Reconcile ScanSummary and RegimeTransition with AR-S-16 scan_result and regime_state (see 4.2-STORE). Write only what is new: PlanEvent, ArmingRecord, TriggerLatency, ManageRecord, rule_specs.py, plan_ports.py and the Phase 3 appends (AggTradeEvent etc.; market_models.py StreamKind has none yet). Strict typed records stay.

**P10-DESIGN/4.2-TAPE: tape.py TapeWriter/TapeView (core and scout tape)** (plan 486 (TapeWriter detail at 1044-1049)) -> **SIMPLIFY**
- USER 2026-11-26: HOT-TAPE-KEPT-20261126 (the user rejected dropping it): Phase 10 keeps recording the raw data of hot symbols, so small-cap pumps outside the standalone recorder's top-50 set can be replayed. Core's TapeWriter keeps hot aggTrade and hot depth20@500ms (tape.hot_depth_symbols 10, tape.aggtrade_hot true) for hot and held symbols, and scout keeps kline_1m for every pair unless the standalone recorder already records it. A symbol and feed the standalone recorder already writes (top-50 live aggTrade, forceOrder, OI/ratio/basis 5m) is not written twice and its REST endpoints are not polled twice inside the shared IP limit. Retention follows the storage governor and NVMe free-space floor like the other recordings (no fixed 90-day prune). TapeView's stale-or-gapped-window WITHHOLD rule stays. The step 'retire the temporary /data/recorder' is obsolete: the standalone recorder is permanent (AUTOSTART).
- Why: Archival recording duplicates the deployed standalone recorders. They already record: forceOrder on the routed path, COIN-M, 5m statistics, 5-min spreads, 20-level depth every 30 min and funding (tape_recorder.py); top-50 live aggTrade and Bybit/OKX ratios (public_market_recorder.py); Bybit/OKX liquidations; 1m klines through the daily mirror. The approved P12 BT3/BT4 import those and drop any in-core recorder.
- Change: Drop TapeWriter in core and scout, and the tape.* keys. Feeds that are measured missing go into the standalone recorder (P12 BT4). Keep TapeView as core's in-memory windows (plan_eval RETENTION 4 h + 1 h) with as_of, quality and gaps, and keep the rule that a stale or gapped window WITHHOLDS the feature.
- Protection that remains: No trade on stale or gapped data. A durable archive with verified batches by the recorders. Still no core.db writes from tape.
- Evidence: origin/main deploy/router/tape_recorder.py; scripts/public_market_recorder.py:815-846; scripts/public_liquidation_recorder.py; P12 approved rows BT-P12/BT3, BT-P12/BT4.

**P10-DESIGN/4.2-STORE: plans migration and tables** (plan 502-504) -> **SIMPLIFY**
- Why: AR-DB-03's single-definition rule applies, and AR-S-16 already names detector_hit, opportunity, scan_result and regime_state. Several planned tables (surge, scan_summary, regime_transition) may duplicate them.
- Change: Before the migration, reuse the AR-S-16 tables where the meaning matches. Register only genuinely new tables (plan, plan_event, arming, shortlist_change, rule_sim_fire, trigger_latency, manage_action) in AR-DB-03 first. Keep append-only and single writer.
- Protection that remains: Durable append-only records of plans, armings, surges and latency (user row 166 measurement).
- Evidence: origin/main docs/ARCHITECTURE.md:295 (AR-DB-03), :304 (AR-S-16).

**P10-DESIGN/4.2-P4P5: P4 and P5 amendments (OP2, OP3, OP13 spare)** (plan 507) -> **SIMPLIFY**
- Why: OP2 is written on an open branch. Some OP3 items are already delivered by P5 or are dropped: origin PLAN (K10), GateOrigin SYSTEM, the two-leg primitive, the capped-IOC framework. The OP13 spare is in the sbox gate (K7).
- Change: OP2: requalify PR45 on current main after P5 merges, with no rewrite. OP3: only what P5 lacks: tx1 PLAN_EXPIRED, the K26 reference fact on P5's existing exec_plan/tools cap, the pump-only cap exception, exit-reason group B, outbox events, SymbolExecState and capacity facts (HO10-01/02). Each is checked against PR216 before writing, one writer per file. OP13: no spare build.
- Protection that remains: Every P4/P5 limit, refusal and the authority check stay.
- Evidence: On branch origin/claude/p10-op2 (PR45) and origin/claude/p5-path-merge (PR216), not merged; origin/main src/trader_domain/exec_plan.py:80-97, execution/tools.py, execution/two_leg.py, guard_wire.py:309.

**P10-DESIGN/4.2-PERF: scripts/linux_gate.py perf subcommand** (plan 508) -> **REMOVE**
- Why: A new subcommand changes shared infrastructure (PARALLEL WORK LAW 4) to do what router-pytest --target already does: a native run under a per-container lock.
- Change: Write the K6 perf as ordinary tests run on the x86 focused leg and natively through router-pytest --target on the phase's test container. Run the loaded case once in the final train.
- Protection that remains: The same latency budgets, measured on target hardware.
- Evidence: AGENTS.md 'Testing on the router' (one lock per container) and PARALLEL WORK LAW 4; P17 standing changes.

**P10-DESIGN/4.4-P12: Hand-off to Phase 12** (plan 544-548) -> **SIMPLIFY**
- Why: L0 replay and RULE_CATALOGUE stay. 'Tape files' from core and scout are replaced by the deployed recorders' files and the daily archive (approved P12 BT3/BT4/C1).
- Change: Hand over the L0 modules and RULE_CATALOGUE with ParamSpecs. Phase 12 imports the recorder files and the daily 1m archive, not a Phase 10 tape.
- Protection that remains: Identical L0 replay (no look-ahead). Gap logs from the recorders.
- Evidence: P12 approved rows BT-P12/BT3, BT-P12/BT4, BT-DESIGN/C1.

**P10-DESIGN/4.4-P13: Hand-off to Phase 13** (plan 549-550) -> **SIMPLIFY**
- USER 2026-11-26: HOT-TAPE-KEPT-20261126: the hot aggTrade and depth20 tape stays in the Phase 13 hand-off (pump replay, BT19 slippage calibration, BT22 pump report); SIMULATION fire records feed BT20 and SurgeRecords feed BT19 and BT22.
- Why: LE9 is built once as BT20. The queue model consumes OP4's live AggTradeEvent (BT17-AGGTRADE-D19), not a core tape.
- Change: SIMULATION fire records feed BT20. SurgeRecords feed the slippage calibration (BT19) and BT22's pump report. Drop 'hot aggTrade tape'.
- Protection that remains: Honest fill realism from live data.
- Evidence: P12 approved rows BT-P13/BT17-AGGTRADE-D19, BT20-SHADOW, BT22-PUMP-REPORT.

**P10-DESIGN/4.4-P15: Hand-off to Phase 15** (plan 553) -> **OBSOLETE**
- Why: The 'SL-C1 retest schedule' was replaced by the post-Phase-12 lab research queue. LE12 reuses BT7/BT8/BT11/BT13.
- Change: Hand over the card hypothesis rows. Lineage stage transitions go through LE12 on the shared BT kernels. Drop the SL-C1 schedule.
- Protection that remains: Out-of-sample gates unchanged.
- Evidence: readme PLAN-SIMPLIFY-P12-P16 (2); learning amendment line 9 ('LE12 reuses BT7/BT8 ... BT11/BT13').

**P10-DESIGN/4.4-P16: Hand-off to Phase 16 (LineageStage CONTROLLED_LIVE/FULL_LIVE)** (plan 554-555) -> **OBSOLETE**
- Why: The stage path follows FIRST-LIVE-EVIDENCE-20261113 (OBSERVE, PAPER and SHADOW per-version gates, produced in BT21) and then the automatic capital ladder (LIVE-CAPITAL-LADDER-AUTO-20261126). LineageStage is not on main yet.
- Change: At OP12, align the LineageStage values with the BT21 OBSERVE/PAPER/SHADOW gates and the ladder rungs (10/25/50/100%, step down at once). Every LIVE entry still needs an authority.
- Protection that remains: No stage skipped upward. Authority on every LIVE entry. Immediate step-down.
- Evidence: readme FIRST-LIVE-EVIDENCE-20261113 (readme:2040), LIVE-CAPITAL-LADDER-AUTO-20261126; no LineageStage in origin/main src/trader_domain.

**P10-DESIGN/4.4-P19: Hand-off to Phase 19 (plan, arming, exit state in kill drills)** (plan 558) -> **OBSOLETE**
- Why: Overtaken by the approved P19 simplification. FN25-S13b (DECIDED) invalidates all pre-gap plans after a restart gap over 120 s. FN29-G1 needs one integration through the real trigger/arming hook. FN25-T3 cuts the cases to about 6.
- Change: Replace with: Phase 10 exposes the plan/arming invalidation hook for FN25-S13b and one real trigger/arming integration for FN29-G1. Exit state recovers through P5.
- Protection that remains: No stale plan fires after a restart gap. Recovery after restart through P5.
- Evidence: .cache/p17-design/PLAN.md AMENDMENT SIMPLIFY-P17-P20 rows P19/FN25-S13b, P19/FN29-G1, P19/FN25-T3.

### Unchanged or already delivered

| Item | Verdict | Note |
|---|---|---|
| P10-DESIGN/K2: Code lineages on PAPER before Phase 12 | KEEP | PAPER entries need an arming ('Nothing trades without the brains' holds in paper as in live, readme row 173). Labelling evidence UNVALIDATED/HYPOTHETICAL and keeping it out of LIVE/LOOSEN gates is the out-of-sample protection. It agrees with FIRST-LIVE-EVIDENCE-20261113. |
| P10-DESIGN/K4: Owner of the trigger engine | ALREADY_DONE | origin/main tests/architecture/rules/scope.py:229,241 LATER_PHASE_CLASSES contains TriggerEngine, PlanBook, ArmingBook, FastLane, ExitEngine; src/trader/plans/__init__.py placeholder. |
| P10-DESIGN/K5: RiskGate recheck at fire time | KEEP | A FULL RiskGate.evaluate at fire is the judge's risk calculation, a KEEP-list protection. The dry_run at admission is cheap early feedback with no reservation. |
| P10-DESIGN/K7: Spare single-use write connection | ALREADY_DONE | origin/main src/trader_safebox/gate/conn.py:24 SPARES_PER_WRITE_HOST=2; src/trader_safebox/gate/senders.py (Spares, single-use write connections); readme row 198. |
| P10-DESIGN/K8: Universe eligibility | KEEP | The later rows (all four families, now four venues) still have to be applied in code. Main still restricts the universe to USDT PERPETUAL. |
| P10-DESIGN/K9: universe.active_set | KEEP | RULES-PRECEDENCE voids AI-owned limits. Main still has class A with AI WRITE through set_active_universe. |
| P10-DESIGN/K11: TradeIntent timeframe {15m,1h,4h} | KEEP | 'No enum change' is already true on main. The cost/timeframe rule (median cost at most 0.15 R per tier) is an honest-cost protection that is not built yet. |
| P10-DESIGN/K12: Regime 'posterior' | ALREADY_DONE | origin/main src/trader_domain/regime_v1.py:6,23 (UNCALIBRATED membership score). |
| P10-DESIGN/K13: Regime groups | ALREADY_DONE | origin/main src/trader_domain/regime_v1.py:9-12,33,43-48 (LABEL_MAP, FLIP_GROUPS, lock). |
| P10-DESIGN/K14: Stream plan | KEEP | The pump hunter needs an early look at every pair (readme row 166). The plan is already 'subject to M0', and P10 AMENDMENT 1 measured the router costs (about 55 us receive per message). |
| P10-DESIGN/K16: Two different lists (hot lane, brain candidates) | KEEP | The user adopted 'up to 40 pairs watched in full detail' (row 198). The L0 selection is on main. |
| P10-DESIGN/K17: Position reviews | KEEP | The user adopted this (row 198: immediate review of every fast entry, every 4 h and on events, close or tighten only). |
| P10-DESIGN/K18: Quota for armings | KEEP | Q1 is settled by row 198 (forecasts every 30 minutes until more brains connect). A lapse to DISARMED when the quota runs out fails closed. |
| P10-DESIGN/K20: BTC filter numbers | ALREADY_DONE | origin/main src/trader_domain/btc_state.py:1-55,100,482. LE2 ParamSpec is on branch origin/claude/le1-le2 (PR44), not merged. |
| P10-DESIGN/K21: Trigger vocabulary TV v1 | ALREADY_DONE | origin/main src/trader_domain/plan_vocab.py:154 PredicateKind; tests/unit/trigger KIND_TABLE_SHA256 (LR-2). |
| P10-DESIGN/K25: Fast budget numbers as hard limits | KEEP | These are money limits and belong to the user (class H). |
| P10-DESIGN/K26: Slippage reference | KEEP | SKEPTIC CORRECTION (OBSOLETE -> KEEP): Not overtaken. The pump decisions add a pump-only exception; the reference definition for every other entry still binds. On main, exec_plan.PlanFacts.reference_price is consumed by tools.py:210 cap_price, but nothing in src sets it, so K26 is still the missing  |
| P10-DESIGN/K27: aggTrade in Phase 10 | KEEP | The hot lane needs a live in-core aggTrade stream for trading facts. The recorder's top-50 aggTrade is archival only and never execution freshness (PUBLIC-RECORDER-RAW-CLOCK-20261124). The approved BT17 consumes OP4's AggTradeEvent. |
| P10-DESIGN/K28: DepthFact lower bound for warm pairs | KEEP | The user adopted it (row 198: top-20-level book minimum that can only shrink size). It is a liquidity limit. |
| P10-DESIGN/K29: book.max_symbols 25 to 40 | KEEP | The user adopted 40 (row 198). Main still defaults to 25 with bound 100. |
| P10-DESIGN/K30: ARCHITECTURE 11.2 amendment | ALREADY_DONE | origin/main docs/ARCHITECTURE.md:417 ('Phase 10 amendment K30 ...'). |
| P10-DESIGN/K31: Recorder legacy URL | ALREADY_DONE | origin/main docs/spec/readme-answers.md:174 ('Q1 DONE the same day ... fixed on the router'); deploy/router/tape_recorder.py; readme AUTOSTART-SERVICES-20261123; P12 approved row BT-P12/6.0-P1 ALREADY_DONE. |
| P10-DESIGN/K32: SL-C4 source | KEEP | SPEC only, from official keyless exchangeInfo diffs, matching P10 AMENDMENT 2 (cross-venue) and F38 (FORWARD_ONLY). No Phase 10 build. It sits in the post-Phase-12 lab research queue. |
| P10-DESIGN/K33: SL-C5 grid | KEEP | 'Never martingale or averaging down' (M§26) is a money protection. |
| P10-DESIGN/K35: Funding rule | KEEP | PM-6 in R terms includes entry cost (honest costs). |
| P10-DESIGN/K36: Trailing and time stop details | KEEP | Phase 11 protection rules. The user adopted the defaults in row 198. |
| P10-DESIGN/K37: ADD | KEEP | ADD only as a brain plan through the full P4 chain, never on the loss side. This is a money protection (no averaging down). |
| P10-DESIGN/K38: Who the fast budget covers | KEEP | The conservative reading was adopted by the user (row 198: 'the small separate budget covers ALL code rules'). Q2 is closed. |
| P10-DESIGN/K39: Plan validity | KEEP | Bounded plan and arming validity is a freshness protection. The L0 bounds are on main. |
| P10-DESIGN/4.1-BRAIN: trader-brain container row | KEEP | Matches the router-only runtime (separate brain container, never a vault key). |
| P10-DESIGN/4.1-TIERS: Stream tiers U/C/W/H | KEEP | Strict Decimal decode for core inputs vs float scan-grade in scout is a real external-data validation boundary. Costs are bounded by M0 and AMENDMENT 1. |
| P10-DESIGN/4.1-HOT: Hot membership rules (pins, alarm path, family quota, churn) | KEEP | The L0 implementation is on main. The WatchControl runtime is OP4. The approved BT17-FEEDS adds paper working orders and positions as pins. |
| P10-DESIGN/4.2-L0-DONE: L0 modules already delivered | ALREADY_DONE | origin/main commits 06583bd668, 54578b2b94, 32ed1d762f, 1cfb3a9ea0; tests/architecture/rules/plans_static.py; no 'def intent_of_plan' on main. |
| P10-DESIGN/4.2-MARKETDATA: marketdata additions: ticktap, warm, watch, oi_poll, edits | KEEP | Core needs its own live derivatives facts, because the recorder's data is archival only. The recorder polls the same 5m statistics from the same public IP, so they share the IP limit. |
| P10-DESIGN/4.2-ADAPTERS: binance adapter additions | KEEP | Edits to existing files plus scan_decode.py for scout. Strict decoders for core inputs validate external data. |
| P10-DESIGN/4.2-SCOUT-PKG: src/trader/sys/scout (main, streams, barstore, link) | KEEP | Needed for the keyless scan process (K15). |
| P10-DESIGN/4.2-SCAN-CLIENT: sys/service/scan_client.py | KEEP | Keeps network code out of trader.intel (layering). |
| P10-DESIGN/4.2-INTEL: src/trader/intel (hotlane, regime, opp_engine, candidates, missed, views) | KEEP | Core Phase 10 work. Only the package placeholder exists. |
| P10-DESIGN/4.2-PLANS: src/trader/plans (book, armings, trigger, fast_lane, prepared, rules, latency, views; exit | KEEP | Core Phase 10/11 work. PR28 places the Phase 11 manager in a different package. |
| P10-DESIGN/4.2-WIRING: plans_wiring.py composition root | KEEP | The static contract is already on main; only the file remains. A static layering rule is not runtime self-distrust. |
| P10-DESIGN/4.2-BRAIN: trader.agent.brain additions (plan block, ArmingV1, ReviewV1, arming cycle, purposes, sink | KEEP | Needed for armings and reviews. DecisionV1 is on main. The plan-block form is decided at OP10 (LR-9). |
| P10-DESIGN/4.2-DEPLOY: deploy/router scout supervisor row and account | KEEP | OS isolation for scout. A supervisor exists on main. |
| P10-DESIGN/4.3-P3: Phase 3 interfaces consumed | KEEP | The existing rows exist. The new kinds are OP4. |
| P10-DESIGN/4.3-P4-DONE: P4 rows marked 'needed' that exist | ALREADY_DONE | origin/main src/trader/risk/engine.py:1008-1076; risk_ports.py:377-390; risk_intent.py:224-226,739-740; risk_verdict.py:185,382; risk/portfolio.py:36; risk_book.py:1657. |
| P10-DESIGN/4.3-P4-OPEN: P4 rows still open (m_regime HA-04; OP2 rows) | KEEP | m_regime is not on main. The OP2 rows are on an open branch. |
| P10-DESIGN/4.3-P5-DONE: P5 rows that exist | ALREADY_DONE | origin/main src/trader/execution/intake.py:64, engine.py:190, guard.py:61-80,290, rate.py:213, two_leg.py; adapters/paper/venue.py:138, market.py:25; readme PLAN-SIMPLIFY-P12-P16 ('no second paper engine'). |
| P10-DESIGN/4.3-P5-OPEN: P5 rows still open (HO10-01/02, HO11-01..03, E19) | KEEP | SymbolExecState, capacity facts, trade state_ver, MANAGE events, exit-reason fields and the E19 harness are not on main. The intent actions themselves exist in P4. |
| P10-DESIGN/4.3-BRAIN: Brain interfaces consumed | KEEP | Mixed status. DecisionV1, EvidencePack and CallBudget are on main. DiscussionEngine is on PR31. The AI-available fact is the AI-health producer on PR216 (quorum one, external brains only). The plan block, ArmingV1, ReviewV1 and the call purposes are still to build. |
| P10-DESIGN/4.3-LEARNING: Learning interfaces consumed (LE2, LE4, LE5, LE6) | KEEP | Real dependencies. Per PLAN-SIMPLIFY-P12-P16 (4) there is no LE code before Phase 5 closes; then LE0-LE6 run alongside Phase 6, ahead of Phase 10 code. |
| P10-DESIGN/4.3-INFRA: Infrastructure interfaces (Store, Audit, Bus, Timers, AdminApi, supervisor) | KEEP | Store, audit and outbox exist. AdminApi is P5 E17 (Codex). |
| P10-DESIGN/4.4-P14: Hand-off to Phase 14 | KEEP | CF rows, TrainingExample context, regime transitions for M§72 calibration and PUMP cells are real learning inputs. |
| P10-DESIGN/4.4-P17: Hand-off to Phase 17 (read views, no balance field) | KEEP | The read views are needed by the portal. |
| P10-DESIGN/4.4-P18: Hand-off to Phase 18 (scout account and sockets) | KEEP | OS isolation. P18 keeps uid 1004 scout. |
| P10-DESIGN/4.2-L0-PLANVOCAB-REST: plan_vocab parts listed in 4.2 that are not on origin/main: SpeedClass {BAR, FAST}, EntryS | KEEP | Added by the skeptic (missed by the draft). |

### Open questions raised by the reader (settled by the approval note or left to the phase owner)

- K6(b): the 8 ms unloaded / 20 ms loaded budget from frame to bytes out (with 2 durable commits and the sbox hop) has never been measured on the router. Phase 5's native durable path took about 15 s from the judge to TX1 FULL (APPROVAL-VALIDITY-30S). Recommended default: OP13 measures the fast path natively first; if it cannot meet 20 ms with the commits kept durable, bring the numbers to the user. Never drop the durable commit.
- Pump entries against P5 E14: main's execution/tools.py says 'MARKET is always a capped IOC, no switch'. PUMP-SLIPPAGE-3PCT and PUMP-NO-CAP-WHEN-SURE need a pump-only exception. Recommended: OP3 adds it on Codex's P5 files after PR216 merges (one writer per file).
- Hot-lane aggTrade/depth for pump symbols outside the top 50: the standalone recorder covers only the top-50 symbols, so dropping the core 90-day hot tape (4.2-TAPE) leaves no raw record of small-cap pumps for the Phase 12/13 replay. Recommended default: drop it; SurgeRecords keep the path labels; add capture of a window per surge to the standalone recorder only if Phase 12/13 measures a need.
- K17 quota: AI_PROVIDERS 6.4 (verified under AI-HEALTH-LOCAL-NOT-COUNTED) gives the local model the routine MANAGE_DUE reviews. Recommended: the 4-hourly routine reviews go to the local model first and FAST-entry/event reviews stay on external brains. The local model never counts toward ai_available.
- Scout account: gid 1004 is the coresock group on main. Recommended: scout gets its own primary group; P18 owns the account table and the socket test.
- Phase 11 home: PR28 puts the position manager in src/trader/positions/manager.py, while this plan uses plans/exits.py. Codex picks one at OP15/OP16.
- Table names: reconcile surge, scan_summary and regime_transition with AR-S-16's detector_hit, scan_result and regime_state before the migration (AR-DB-03 single definition).

## Laws and gate, hand-offs, hardening round, cost, questions, unverified items, review rounds, amendments (plan lines 561-646, 2175-3015)

This part covers the standing laws and gate of section 5, the 6.19 hand-offs, the section 7 hardening round and verifier, the section 8 runtime-cost tables, the section 9 questions, the section 10 unverified list, the lane D verification and the amendments (plan lines 561-646 and 2175-3015). None of it asks for in-process self-tamper fences, so the cuts are process cuts, applied as in the approved SIMPLIFY-P17-P20, SIMPLIFY-P12-P13 and SIMPLIFY-LEARNING amendments. The cuts: no emulated arm64 or container leg and no ARM64_SPOT_TESTS appends; each task gets the pre-gate plus import-graph focused legs with a receipt; ONE x86 whole gate plus ONE native router A/B run happen in the Phase 10-11 final train; each mutant runs once on x86 and reruns only on a changed input; one map-first hardening reviewer replaces the separate adversaries; the verifier runs the gate once. Several items are already on origin/main: LATER_PHASE_CLASSES, the plan_vocab/arming/ReviewV1 L0 code, the three property files, the independent oracles, the AR-P-10 contracts, AuthorityStatementV1 and the safe-box spare write connection. Almost every section 9/10 entry is already answered or settled by row 198, row 175 ("no monthly cap"), the AMENDMENT 1 router benchmark, APPROVAL-VALIDITY-30S, FIRST-LIVE-EVIDENCE, the 2026-11-05 closure delegation and the recorders now deployed. The LR-1..LR-10 readings (fail-closed trigger semantics) all stay; their code sits only on the unmerged origin/claude/p10-lane branch family. Every real protection stays: brain authority, one risk path, read-only exchange access, limits and budgets, freshness, durability and restart, independent Fraction oracles, honesty labels, decision-hash determinism on x86 and natively on the router, and the user's fire-path p99 below 1 ms, measured on the router.

Final verdicts: ALREADY_DONE 4, KEEP 49, OBSOLETE 27, SIMPLIFY 38

### Items that change the plan (approved)

**P10-CROSS/P10-CROSS/GATE-PER-TASK: THE GATE: whole gate GREEN at the end of every OP task** (plan 564-568) -> **SIMPLIFY**
- Why: A whole x86 gate per task (OP0-OP18 plus each hardening adversary) repeats what the final train proves. The approved P17/P12/LE amendments replaced it with per-task focused legs.
- Change: Each OP task ends with: the mandatory pre-gate GREEN on a clean frozen tree; then the import-graph focused legs it prints (full leg B; the leg-A subset only where encoding or file I/O is touched; tests/architecture; tests/hardening when named), each with a source receipt. Phase 10 (then Phase 11) reaches main only through its final train: ONE serial x86 whole gate (full leg B, leg-A subset, tools) and ONE native router A/B run on the phase's named test container, started together on the same frozen commit. A repaired RED follows FINAL-TRAIN-DELTA. Before the phase starts, record its evidence-linked remaining-work ledger (P5-REMAINING-BEFORE-ANY-PHASE-20261126).
- Protection that remains: The same tests still run before merge (affected set per task; whole suite on x86 and natively on the router at the train), with source receipts and strict judging.
- Evidence: AMENDMENT SIMPLIFY-P17-P20 CROSS/GATE-PER-TASK; SIMPLIFY-P12-P13 BT-CROSS/BT-GATE-LABEL; LE-CROSS/S8-GATE-1; ROUTER-AND-LAPTOP-TOGETHER-20261121; AGENTS FINAL TRAIN.

**P10-CROSS/P10-CROSS/GATE-LEDGER: Ledger-exact failure set (scripts/linux_ledger.json)** (plan 569-570) -> **OBSOLETE**
- Why: The law applies only while scripts/linux_ledger.json exists. It no longer exists, so the law is void.
- Change: Delete the sentence.
- Protection that remains: The gate judges strictly: any failure is RED.
- Evidence: git ls-tree origin/main scripts/ lists no linux_ledger.json; the same sentence was deleted in SIMPLIFY-P12-P13 BT-CROSS/BT-GATE-LEDGER.

**P10-CROSS/P10-CROSS/GATE-ARM64: Emulated arm64 leg (QEMU) and ARM64_SPOT_TESTS appends for decoder/trigger/management/scout/transport/determinism tasks** (plan 571-578) -> **SIMPLIFY**
- Why: Emulation proves no timing (the plan says so itself), and the standing rule forbids emulated legs. The real cross-architecture concern, identical decision bytes on the aarch64 router, is better proven natively.
- Change: Cut the QEMU leg, the per-task `linux_gate.py arm64` step and the ARM64_SPOT_TESTS appends. A task that changes decoders, the trigger or management core, scout, transport or a determinism hash runs `linux_gate.py router-pytest --target <P10 test container> --leg B -- <that task's golden and determinism files>` once, with a receipt. The final-train router A/B run (full leg B) covers all goldens again.
- Protection that remains: Golden decision hashes and decoder bytes are still checked on real arm64 hardware, both per task and in the train.
- Evidence: origin/main scripts/linux_gate.py:5784 ('arm64 ... natively on the router'; no emulation); LE-CROSS/S8-GOLDEN-PER-TASK and S8-GATE-2; BT-P12/6-X-ARM64; AMENDMENT SIMPLIFY-P17-P20 standing changes.

**P10-CROSS/P10-CROSS/GATE-PERF: perf step `linux_gate.py perf --label OP<n>` in one container for perf tasks** (plan 579) -> **SIMPLIFY**
- Why: origin/main has no perf subcommand, and laptop timings do not decide router acceptance (RULES-REVIEW #334). The user's speed requirement (fire path below 1 ms p99) is real and stays.
- Change: Do not add a gate subcommand. Perf tasks (OP13 latency, the OP8 CPU/RSS figures, OP11 memory per LR-7 item 8) measure natively on the router through router-pytest --target <P10 container>, with nothing else on that container, once when the task lands and once on the final-train head. Laptop amd64 timings are diagnosis only.
- Protection that remains: The p99 < 1 ms fire-path requirement and the loop-lag target are still measured, on the real hardware.
- Evidence: origin/main scripts/linux_gate.py _parser 5763-5812 (image/gate/pytest/tool/arm64/router-pytest/router-gate/lock/run only); readme-answers row 172 SPEED; RULES-REVIEW-20261120 #334.

**P10-CROSS/P10-CROSS/L1: L1 no product code outside the task's file list; no edit to docs/spec** (plan 582) -> **SIMPLIFY**
- Why: Scope discipline prevents real conflicting edits between owners. But 'no edit to docs/spec' contradicts AGENTS, which requires each user decision to go into readme-answers, and each lesson into mistakes-ledger, in the same commit as the work.
- Change: Keep the task file list and docs/*.md edits only where the task names them. Add one writer per file and the open-branch diff check (PARALLEL WORK LAW 1). Allow docs/spec edits only for the AGENTS-required records (readme-answers decision rows, mistakes-ledger lessons).
- Protection that remains: No lost patches or concurrent edits; specs change only through recorded user decisions.
- Evidence: AMENDMENT SIMPLIFY-P17-P20 CROSS/LAW-1; AGENTS section 1 step 2 and section 4 (record every decision in readme-answers in the same commit).

**P10-CROSS/P10-CROSS/L5: L5 read-only towards the exchange; orders only via the P5 order manager; transport spy in EVERY Phase 10-11 test; live lock** (plan 597-602) -> **SIMPLIFY**
- Why: Read-only access and the live lock are KEEP. A spy wired into every test duplicates the static write confinement and the verifier scope scan. The approved P13 form is one runtime spy session.
- Change: Keep: orders only through the P5 order manager; only PaperVenue or SimExchange until GO LIVE; the live lock; the existing static write-path confinement; the verifier scope scan (zero SCOPE-TRADE/CRED rows). Replace the per-test spy with ONE runtime transport-spy session over the composed Phase 10-11 service (scout, scan_client, triggers, fast lane, manage). It asserts zero non-GET and zero non-allowlisted requests to every venue host (Binance, Bybit, OKX, Kraken), not only Binance.
- Protection that remains: Static confinement, the scope scan, the live lock and one end-to-end runtime spy over the real composition.
- Evidence: origin/main tests/security/test_write_path_confinement.py and tests/hardening/h3/test_write_paths.py; SIMPLIFY-P12-P13 BT-P13/BT22-ZERO-WRITES; SIMPLIFY-LEARNING LE9-T-SPY; P10 AMENDMENT 2 plus readme row 196 (Kraken).

**P10-CROSS/P10-CROSS/L7: L7 determinism: hashed golden decision lists equal in leg A, leg B, arm64 and under PYTHONHASHSEED 0/4242; sorted iteration; symbol tie-break** (plan 605-608) -> **SIMPLIFY**
- Why: Identical decisions across hash seeds and architectures matter: lab replay must equal live. But leg A is now only an encoding/file-I/O subset, decision goldens write no files, and arm64 emulation is gone.
- Change: Keep the hashed decision lists, sorted iteration, the symbol tie-break and the two PYTHONHASHSEED subprocess runs. The pinned hash must match on x86 leg B and natively on the router (leg B; per task when changed, per GATE-ARM64, and in the final-train router run). Drop 'leg A' and emulated 'arm64'.
- Protection that remains: Decision identity across seeds and across x86 and the real aarch64 router.
- Evidence: LEGENDARY-HOME-ROUTER-20261120 (1) leg A subset; SIMPLIFY-P12-P13 BT-CROSS/BH2 (only file-writing goldens in the leg-A subset); LE-CROSS/S8-GATE-2.

**P10-CROSS/P10-CROSS/L12: L12 mutation discipline: host driver edits the file, runs leg B, restores, checks sha256; all killed; kill table in the hand-off** (plan 627-631) -> **SIMPLIFY**
- Why: Editing the working tree conflicts with frozen-tree runs (lessons 69/73). Rerunning unchanged mutants repeats passed work.
- Change: Each listed mutant runs ONCE on x86 leg B (killing ids only), in its own detached frozen worktree. The restore is verified by lock-free clean-tree identity (GIT_OPTIONAL_LOCKS=0 status plus tree hash). A mutant reruns only when its subject, killing test, import-graph affected set or refusal path changed (lesson 46). The kill table becomes an evidence row named by one HANDOFF line.
- Protection that remains: Zero survivors; every survivor gets a killing named test in the same task.
- Evidence: AMENDMENT SIMPLIFY-P17-P20 CROSS/GATE-MUTATION; LE-CROSS/S8-MUT-1; SIMPLIFY-P12-P13 BT-CROSS/S10.

**P10-CROSS/P10-CROSS/L13: L13 no downloads; public REST GETs only via `linux_gate.py run` within the shared budget; no key; data.binance.vision files not used in Phases 10-11 (Phase 12, file by file, TRIAGE Q6)** (plan 632-636) -> **SIMPLIFY**
- Why: The archive is already on the router: the stage-1 mirror, all free history and the top-50 aggTrades, run by the deployed worker. The file-by-file Phase 12 step is gone.
- Change: Keep: no package or file download by a Phase 10-11 task or test; no key; no signed request; laptop public GETs only through `linux_gate.py run` within the shared IP budget (laptop and router share the home IP, and the recorder and history workers run around the clock). Replace the data.binance.vision ban: files the deployed mirror and recorders already hold may be trimmed into CAPTURED fixtures under L11, with no new download and no per-file approval.
- Protection that remains: No new external fetch; exchange rate limits respected; no keys.
- Evidence: readme row 175 (stage 1 done); MORE-MARKET-DATA-ALL-HISTORY-TO-CODEX-20261124; AGGTRADES-TOP50-20261124; SIMPLIFY-P12-P13 BT-P12/6.0-P2 (OBSOLETE) and BT5.
- SKEPTIC CORRECTION (SIMPLIFY -> SIMPLIFY): The cut is right, but it contradicts the draft's own EXT-COMP-P10-TALIB. 'No package download by a Phase 10-11 task or test' rules out a test that imports TA-Lib. Reconcile in one of two ways: (a) TA-Lib reference outputs are generated once from a pinned version and checked in as L10 goldens, or (b) TA-Lib is added only as a hash-locked dev dependency through the existing lock process, after its Python 3.14 aarch64 build is checked. Fixtures taken from data already on trader-vps are read-only copies; nothing runs there. The no-key, no-signed-request and shared-IP REST budget rules stay.

**P10-CROSS/P10-CROSS/L14: L14 hot files serialised by the lead (scope.py, test_tripwires.py, contracts.py, pyproject.toml, keys.py, registry.py, migrations, ARM64_SPOT_TESTS); append only** (plan 637-638) -> **SIMPLIFY**
- Why: The real protection is no concurrent edits and no rewriting of another phase's rows. 'The lead' is now the phase owner, and ARM64_SPOT_TESTS appends are dropped.
- Change: Before editing a hot file, check every open branch's diff for it. If another owner has the file, ask TO <owner> and edit only after RELEASED. Append-only for other phases' rows stays; pins and MANIFEST rows move with their files. Remove ARM64_SPOT_TESTS from the list.
- Protection that remains: One writer per hot file; no lost rows.
- Evidence: SIMPLIFY-LEARNING LE-CROSS/S8-HANDOFF-2; AGENTS PARALLEL WORK LAW 1 and 4; GATE-ARM64 above.

**P10-CROSS/P10-CROSS/L16: L16 no placeholder code; done only with tests, mutations killed and gate GREEN** (plan 644) -> **SIMPLIFY**
- Why: 'Gate GREEN' per task becomes the focused-leg form (GATE-PER-TASK).
- Change: Done = its tests, its mutants killed once (L12), and the pre-gate plus focused legs GREEN with a receipt. The whole gate runs in the final train. No placeholder code, unchanged.
- Protection that remains: M§84/M§85: no placeholder code; whole gate before merge.
- Evidence: AMENDMENT SIMPLIFY-P17-P20 CROSS/GATE-PER-TASK.

**P10-CROSS/P10-CROSS/HL-02: HL-02 verdict-age inconsistency 3000 vs 5000 ms** (plan 2179-2180) -> **OBSOLETE**
- Why: The user fixed the approval validity at 30 s. The 3 s market-quality verdict age is a different bound and stays.
- Change: Replace with: exec.risk.max_verdict_age_ms = 30000 (APPROVAL-VALIDITY-30S); risk.inv.verdict_max_age_ms 3 s for market-quality verdicts and risk.guard.facts_max_age_ms 10 s stay. P10 reads these keys from Settings, never a copied constant (lesson 10).
- Protection that remains: Every freshness bound, plus current-state checks at commit, TX1 and TX2.
- Evidence: APPROVAL-VALIDITY-30S-20261122; GUARD-AGE-10S-20261121. Default 30_000 is on branch origin/claude/p5-path-merge (PR216), src/trader/config/keys.py:2150-2151, not merged; origin/main keys.py:2138-2140 still has 5000.

**P10-CROSS/P10-CROSS/HL-04: HL-04 P5 hand-off: OP3 items, OP13 spare single-use write connection, HO13-03 aggTrade into Phase 10, HO10-01/02** (plan 2183-2188) -> **SIMPLIFY**
- Why: The spare write connection moved into the safe-box gate (AMENDMENT 3) and is on main. Codex owns both P5 and P10, so this is a coordination note, not a lead negotiation.
- Change: Drop the OP13 spare-connection request to P5. Keep the OP3 list (origin PLAN, not_after, touch-based cap reference, manual lock for PLAN, exit reasons, events) as a checklist against what PR216 delivers once merged; build only the remainder. Keep HO13-03: OP4 builds the in-core AggTradeEvent once and BT17 reuses it. The recorder's live aggTrade tape is archival only and never feeds triggers. HO10-01/02 unchanged.
- Protection that remains: One write path through P5 and the gate; trading freshness from core streams only.
- Evidence: origin/main src/trader_safebox/gate/conn.py:25 SPARES_PER_WRITE_HOST=2; PR216 origin/claude/p5-path-merge guard_wire.py:255 PLAN and okx_write.py not_after (not merged); SIMPLIFY-P12-P13 BT-P13/BT17-AGGTRADE-D19; PUBLIC-RECORDER-RAW-CLOCK-20261124.
- SKEPTIC CORRECTION (SIMPLIFY -> SIMPLIFY): The direction is right: drop the OP13 spare request (it lives in the gate, conn.py:25) and keep HO13-03 and HO10-01/02. The evidence is wrong. guard_wire.py:255 PLAN is AuthorityKind.PLAN and okx_write.py not_after is the OKX expiry header. Both are already on origin/main, not PR216-only, and neither is the OP3 item. OP3 item 5 (exit reasons group B) is already on main: exec_machine.py:2645 ExitReason 'GL2.8/OP3 canonical exit vocabulary' (TIME_STOP_HIT..BTC_SHOCK_TIGHTEN, DATA only). On neither main nor PR216 (81e0bef09f, not merged): the IntentIntake origin PLAN (IntentOrigin is AI/MANUAL only), tx1 PLAN_EXPIRED, exec.entry.max_touch_age_ms, the manual lock for PLAN, and the outbox events SURGE_DETECTED..MANAGE_ACTION (no match in src). The OP3 checklist is therefore: build items 1-4 and 6; item 5 is done.

**P10-CROSS/P10-CROSS/HB-02: HB-02 ArmingV1 and ReviewV1 schemas, CallBudget purposes and reservation order, ARMING journal kind with arm_ id, quota table** (plan 2191-2193) -> **SIMPLIFY**
- Why: The L0 validators are on main. Only the CallBudget purposes and the ARMING journal kind remain. A fixed quota table is not needed because CallBudget computes it.
- Change: Mark ArmingV1/ReviewV1 delivered. OP10 adds the CallBudget purposes ARMING, MANAGE and FAST_REVIEW with their reservation order, and the ARMING journal kind with the arm_ id, with the brain owner (Codex owns both). The section 8 quota table is a planning estimate, not a pin (see RC-QUOTA). B17 'Outage: no new position' stays.
- Protection that remains: Armings lapse when the quota runs out (fail closed); reductions are unaffected.
- Evidence: origin/main src/trader_domain/arming.py (ArmingV1 6.10), manage_vocab.py (ReviewV1 directive); src/trader/agent/brain/budget.py has roles only; docs/GLOSSARY.md:1115 reserves arm_.
- SKEPTIC CORRECTION (SIMPLIFY -> SIMPLIFY): 'Mark ArmingV1/ReviewV1 delivered' overstates. The ArmingV1 L0 is on main (arming.py ArmingSheet/ArmingEntry/coverage). ReviewV1 is not: manage_vocab.py:743 has only ReviewDirective ('as the ReviewV1 validator passes it'), with no validator or producer on main; the ReviewV1 work sits on origin/claude/p11-review-v1-r2b, not merged. arming.py also lacks AMENDMENT 3's AuthorityStatement sub-object and objection_level. What remains: the ReviewV1 validator, the AuthorityStatement in ArmingV1, the CallBudget purposes ARMING/MANAGE/FAST_REVIEW and their reservation order (budget.py has none), and the ARMING journal kind (GLOSSARY:1115 reserves only the arm_ prefix). Treating the quota table as an estimate: agreed.

**P10-CROSS/P10-CROSS/HLE-01: HLE-01 learning hand-off: LE8 in OP6/OP7/OP11/OP12, CfLedger kinds (OP14), TrainingExample fields (OP18), PUMP cell, UNCALIBRATED regime score** (plan 2194-2199) -> **SIMPLIFY**
- Why: Two LE8 hooks are already on main; the approved learning revision defines the rest.
- Change: Mark LE8-a (regime hysteresis) and LE8-b (AdaptView stamps) delivered. Keep LE8-c ParamSpecs, LE8-d lifecycle records with CF marks, LE8-e the PUMP cell, LE8-f genesis PROBATION with DecayWatch, the OP14 CfLedger kinds and the OP18 TrainingExample fields (with segment and venue_id, AMENDMENT 2). LE8 qualifies in the Phase 10-11 final train. No LE code before Phase 5 closes.
- Protection that remains: m_learn bounds, no look-ahead in counterfactuals, probation and the UNCALIBRATED labels.
- Evidence: SIMPLIFY-LEARNING item file LE8-a/LE8-b ALREADY_DONE (regime_v1.py, plan_eval.py:44-59), LE8-c..f KEEP, LE-ACCEPT skeptic correction; LE1/LE2 only on origin/claude/le1-le2 (PR44), not merged.

**P10-CROSS/P10-CROSS/HP12-01: HP12-01 Phase 12 hand-off: L0 modules and tape as replay inputs; SL-C1 quarterly retest; CRP lab tests need data.binance.vision 1m files file by file** (plan 2200-2204) -> **SIMPLIFY**
- Why: The archive is already mirrored, and SL-C1..C9 became the post-Phase-12 research queue.
- Change: Keep: the L0 modules are the lab's replay kernels (H-3 rule specs, feature kernels, intent_of with available_ns and prefix invariance). The tape inputs are the files the deployed recorders write (BT3). The SL-C1 retest becomes a research-queue item after Phase 12 closes. Drop 'data.binance.vision 1m files file by file at the start of Phase 12'.
- Protection that remains: Lab replays use the same L0 kernels as live (no second implementation; no look-ahead).
- Evidence: PLAN-SIMPLIFY-P12-P16-APPROVED-20261126 decision (2); SIMPLIFY-P12-P13 BT-DESIGN/4.2-L0-HANDOFF-FILES, BT3, BT-P12/6.0-P2.

**P10-CROSS/P10-CROSS/HL-05: HL-05 Linux hand-off: scout uid 1004, scoutlink group and supervisor row; ARM64_SPOT_TESTS appends; scout memory inside trader-vps 5/6 GiB** (plan 2205-2206) -> **SIMPLIFY**
- Why: OS isolation of the keyless scout is KEEP (Q4). But id 1004 is already taken, the arm64 appends are dropped, and container limits now come from measurement.
- Change: Keep a separate scout uid and group with no key, plus its supervisor row. OP8 picks a free id from the deploy uid table: 1004 is the coresock group on main. Drop the ARM64_SPOT_TESTS appends. Set memory limits from native router measurement (P20 FN33-containers/MX-2), not '5/6 GiB'; trader-vps memory-max is 14 GiB today. The image change goes through the GATE-C trial: x86 container_checks.py plus a native trial on a throwaway test container; RouterOS acts stay the user's.
- Protection that remains: Separate uid, no key, no vault path in the scout process.
- Evidence: origin/main deploy/router/Dockerfile:60 (groupadd --gid 1004 coresock) and README.md:26; readme row 198 (watcher under a separate user with no key); AMENDMENT SIMPLIFY-P17-P20 P20/FN33-containers and CROSS/GATE-C-CONTAINER; origin/main scripts/container_checks.py.

**P10-CROSS/P10-CROSS/HX-RULES: Section 7 rules: independent adversaries each leave gate OP-H<n> GREEN, one line per finding, no property file** (plan 2209-2217) -> **SIMPLIFY**
- Why: Five adversaries, each running a whole gate, repeat the final train. The approved form is one map-first reviewer.
- Change: One independent reviewer who built none of OP0-OP18 walks the H1-H4 checklists. The reviewer first maps each case to an existing OP test and attacks only the cases with no test. Each finding gets a fix at the root with a reproduction test (one causal control plus one mutant) and the pre-gate plus focused legs with a receipt. No per-adversary gate: the whole gate runs once in the final train (FINAL-TRAIN-DELTA for a repaired RED). Starting from plan and tree, one line per finding and no property file all stay.
- Protection that remains: Every H1-H4 case is covered by a test or attacked; real defects are fixed with causal tests.
- Evidence: AMENDMENT SIMPLIFY-P17-P20 CROSS/HX-ROUND; SIMPLIFY-P12-P13 BT-CROSS/BH-ROUND and BH-FIX; SIMPLIFY-LEARNING LE-CROSS/LH-ROUND.

**P10-CROSS/P10-CROSS/H2: H2 timing, concurrency and restarts: named interleavings, kill -9 at every journal point of plans, armings and exits, clock steps, stream gaps, scout crash, 3x/5x burst with shed ladder, writer backlog** (plan 2238-2246) -> **SIMPLIFY**
- Why: Races, restart recovery and gaps are real. But 'kill -9 at every journal point' as repeated process runs is the heavy part the approved P19 form cut, and P5 already proves its own order-machine restart.
- Change: Keep the named interleavings, clock steps, UNKNOWN offset, gaps across a cross, scout crash and seq gaps, and writer backlog (admissions refused, exits never blocked). Kills: one deterministic kill point at each distinct NEW Phase 10-11 durable transition (plan, arming and exit journals), in two states (flat; one protected position), on x86 leg B. Reuse P5's native restart and recovery evidence for the order machine on the final-train head. Burst replay correctness (pins never shed) on x86; the loop-lag figure measured once natively on the router.
- Protection that remains: Every Phase 10-11 durable write is proven crash-safe; real races are named tests; protection is never shed.
- Evidence: AMENDMENT SIMPLIFY-P17-P20 P19/FN25-T3 (kills only around the phase's own new writes, 2 states), P19/FN29-K1 and K8 (reuse P5 E19/H2 native evidence).

**P10-CROSS/P10-CROSS/H4: H4 position arithmetic and protection with Fraction oracles; cross-architecture goldens under `linux_gate.py arm64`** (plan 2257-2266) -> **SIMPLIFY**
- Why: The money arithmetic is KEEP. The emulated cross-architecture step goes.
- Change: Keep every arithmetic case: leverage 1-125, brackets, COIN-M inverse, rounding, dust, funding at 1h/4h/8h, callbackRate at 0.1 and 10, break-even near mark, trailing against fixed stop, replace-gap timing. 10 stays the policy callbackRate cap (lane D I2: the exchange maximum is now 20). Replace the arm64 step with the goldens' pinned hashes compared in the final-train native router A/B run.
- Protection that remains: Fraction-exact position math on x86 and on the real router.
- Evidence: SIMPLIFY-LEARNING LE-CROSS/LH3-b; plan VERIFICATION lane D I2 (lines 2520, 2560-2562).

**P10-CROSS/P10-CROSS/H5: H5 mutation testing: re-apply every task's list from scratch (about 110) plus at least 20 new on critical lines; full kill table** (plan 2268-2273) -> **SIMPLIFY**
- Why: Re-applying about 110 unchanged mutants repeats recorded kills. The 20 new critical-line mutants protect money logic and stay.
- Change: Rerun only mutants whose subject, killing test, import-graph affected set or refusal path changed since their recorded kill; reuse the other kills. Keep at least 20 new mutants on comparisons, min/max, rounding modes, signs, clamps, coverage, expiry, caps and merge order. Each runs once on x86 leg B with clean-tree restore identity. The kill table becomes an evidence row.
- Protection that remains: Zero survivors across all listed and new mutants.
- Evidence: SIMPLIFY-P12-P13 BT-CROSS/BH-MUTANT-RERUN; SIMPLIFY-LEARNING LE-CROSS/LH2-c; AMENDMENT SIMPLIFY-P17-P20 CROSS/GATE-MUTATION.

**P10-CROSS/P10-CROSS/V-GATES: V: the gate twice on the same tree; arm64; perf; container; the thorough run** (plan 2275-2276) -> **SIMPLIFY**
- Why: Running the gate twice, emulated arm64 and container legs are the costs removed in every approved revision.
- Change: ONE x86 whole gate (full leg B, leg-A subset, tools) plus ONE native router A/B run on the phase's test container, started together on the same frozen commit with receipts. Perf = the native router K6 measurement on the final head (GATE-PERF). No container emulation: an image change uses the GATE-C trial. The thorough run (property files at 10,000 examples plus crash days) runs once on x86, its result recorded. Only changed mutants rerun.
- Protection that remains: Whole suite on x86 and on the router, real perf numbers, thorough properties once.
- Evidence: AMENDMENT SIMPLIFY-P17-P20 P17/V17-TWICE (REMOVE), P17/V17, P18/V18, CROSS/VX; SIMPLIFY-LEARNING LE10-ACCEPT (thorough once on x86).

**P10-CROSS/P10-CROSS/V-USER-CLOSE: V: the lead asks the user to run `ctl plans status`, `ctl manage status`, `ctl bench trigger` on the router and to approve closing Phase 11** (plan 2286-2287) -> **OBSOLETE**
- Why: The user delegated deployment and phase-closure approval to the assistants once every acceptance item is verified with evidence. Tests and benchmarks never run in trader-vps.
- Change: After the official deploy of GREEN source, the deploy self-check runs the read-only `ctl plans status` and `ctl manage status`. The trigger benchmark runs on the phase's router test container (same hardware), never in trader-vps. The assistant records the Phase 10 and Phase 11 closures under the 2026-11-05 delegation. GO LIVE and RouterOS acts stay the user's.
- Protection that remains: Closure only on verified evidence; a RED or UNRUN item blocks it; production stays untouched by tests.
- Evidence: readme-answers '2026-11-05 Router deployment and phase-closure approval delegated to the assistants'; AGENTS router rules (no tests in trader-vps).

**P10-CROSS/P10-CROSS/RC-CPU: Section 8 CPU table, based on laptop figures times the UNVERIFIED 6-10x factor** (plan 2293-2306) -> **SIMPLIFY**
- Why: The plan's AMENDMENT 1 router benchmark already replaced the factor. The binding numbers are router measurements.
- Change: Keep the table as estimates, with the measured factors (decode 5.0-6.3x, WebSocket receive 9-15x) as basis. Binding figures come from native measurements on the phase test container at OP4, OP8 and OP13, not trader-vps. Lazy mark-array decoding happens only if that measurement confirms the block. No per-event in-process fence may be added: these were the largest per-event router cost.
- Protection that remains: Measure before changing; Guard and protection never shed.
- Evidence: Plan AMENDMENT 1 ROUTER BENCHMARK (lines 2447-2449); lane D F01; RULES-REVIEW #334; SIMPLIFY-SELF-TAMPER-FENCES-20261119.

**P10-CROSS/P10-CROSS/RC-MEM: Memory estimates (scout 250-350 MB, core additions under 150 MB) 'fit inside trader-vps 5 GiB high and 6 GiB max'** (plan 2310-2318) -> **SIMPLIFY**
- Why: Fixed container numbers are superseded: trader-vps memory-max is 14 GiB, and limits come from measurement.
- Change: Keep the estimates. Acceptance is the measured RSS on the router at OP8 and OP11; the OP8 soak is run by the assistant after deploy, under the delegation. Container memory-high and memory-max come from the FN35 measurement (MX-2); RouterOS changes are the user's act.
- Protection that remains: Measured memory headroom; no blind fixed caps.
- Evidence: AMENDMENT SIMPLIFY-P17-P20 P20/FN33-containers; SIMPLIFY-P12-P13 BT-CROSS/RC-MEM; AGENTS router list (memory-max 14 GiB).
- SKEPTIC CORRECTION (SIMPLIFY -> SIMPLIFY): The estimates and the measured-limit rule are fine, but 'the OP8 soak is run by the assistant after deploy' contradicts the draft's own GATE-PERF and RC-CPU, which measure the OP8 CPU and RSS natively on the phase test container. It also conflicts with AGENTS (no tests in trader-vps). The scout's new uid needs an image swap, which is the user's RouterOS act. Safer form: the acceptance soak (scout and core RSS, loop lag, live public streams) runs on the phase test container, which reaches the exchanges and has a 4-6 GiB memory-max. After the production deploy, only a passive read-only RSS reading is recorded as operating evidence. LR-7 item 8's '5/6 GiB' follows the same measured rule.

**P10-CROSS/P10-CROSS/RC-DISK: Disk estimates: tape forceOrder, OI/ratio/basis, kline_1m all pairs, hot aggTrade, hot depth20; 90-day retention inside the 200 GiB Lab cap** (plan 2320-2331) -> **SIMPLIFY**
- USER 2026-11-26: HOT-TAPE-KEPT-20261126: Phase 10-11 tapes what the deployed recorders do not: decision records in core.db, hot aggTrade and hot depth20 of hot and held symbols outside the recorder's set, kline_1m of every pair if not recorded. Disk follows the NVMe free-space floor and the storage governor.
- Why: The deployed recorders already tape liquidations (four venues), 5m OI/taker statistics and the live top-50 aggTrades. A second copy from core would duplicate disk and REST load. Disk is now governed by the free-space floor.
- Change: Phase 10-11 tapes only what the deployed recorders do not: decision records in core.db, hot depth20 for pinned symbols, kline_1m of every pair if not recorded. It reads the recorders' files for replay. Disk follows the NVMe free-space floor and storage-governor rule, not a fixed 90-day/200 GiB clock. The live aggTrade stream is pruned after the daily archive verifies that day.
- Protection that remains: Free-space floor and reserve; no data loss; no duplicate polling.
- Evidence: LIQUIDATIONS-FOUR-VENUES-20261125; AGGTRADES-LIVE-STREAM-20261124; BINANCE-OI-RETENTION-RECOVERY-20261125; origin/main scripts/public_market_recorder.py, public_liquidation_recorder.py; SIMPLIFY-LEARNING LE-CROSS/14-DISK-B; SIMPLIFY-P12-P13 readings.

**P10-CROSS/P10-CROSS/RC-NET: Network 17-22 GB/day; switch off scans if the line is metered (Q6)** (plan 2333-2337) -> **OBSOLETE**
- Why: The user answered: 300 megabit, no monthly cap.
- Change: Delete the metered-line fallback; keep the download estimate as information.
- Protection that remains: Not applicable (no cap).
- Evidence: readme row 175 'Archive downloads approved' (300 megabit, no monthly cap).

**P10-CROSS/P10-CROSS/RC-REST: Binance REST weight table (OI, openInterestHist shared with the recorder 'until OP5 retires it', fundingInfo, snapshots, scout warm-up)** (plan 2339-2349) -> **SIMPLIFY**
- Why: The IP weight budget is a real external limit. 'Until OP5 retires the recorder' is overtaken: the standalone recorder stays permanently.
- Change: Keep the budget table and the core governor share. Drop 'until OP5 retires it'. Count the always-running recorder and history workers on the same home IP, measured on the router (as in P19 FN26-c). Core polls OI itself only for hot and held symbols, because recorder timestamps are archival and never execution freshness.
- Protection that remains: No exchange rate-limit breach; trading freshness from core's own data.
- Evidence: AUTOSTART-SERVICES-20261123; PUBLIC-RECORDER-RAW-CLOCK-20261124; HISTORY-DAILY-FULLSPEED-20261125; AMENDMENT SIMPLIFY-P17-P20 P19/FN26-c.

**P10-CROSS/P10-CROSS/RC-QUOTA: Brain quota table per provider per day with Claude and Gemini only** (plan 2351-2366) -> **SIMPLIFY**
- Why: Phase 8 adds Codex, Copilot, Grok and Kimi before Phase 10. The plan already says CallBudget computes the split, so the fixed table is only a worst case.
- Change: Keep the table as the worst-case estimate. CallBudget computes the live split from the connected providers and returns the 900 s forecaster when a wave-2 provider carries ARMING and MANAGE. Nothing pins the table.
- Protection that remains: Over the cap, armings lapse (fail closed); reductions never wait.
- Evidence: P8-CODEX-COPILOT-LLAMA-20261112; plan lines 2363-2366; AI-HEALTH-QUORUM-ONE-20261121.

**P10-CROSS/P10-CROSS/RC-GATECOST: Gate cost estimate (per-leg growth, arm64 spot, perf x6, thorough, about 130 container mutation runs, 4 GiB gate container)** (plan 2368-2377) -> **SIMPLIFY**
- Why: The arm64 spot and perf-run lines disappear with GATE-ARM64 and GATE-PERF, mutants run once, and the leg growth is paid once in the train.
- Change: Replace the list with: leg-growth budget measured and recorded in the final-train receipt; about 130 mutants once on x86 leg B plus only changed reruns; perf natively on the router per GATE-PERF; thorough run once; fixtures at most 3.5 MB gz. Drop the arm64 and gate-container memory lines.
- Protection that remains: Same checks at lower cost.
- Evidence: SIMPLIFY-LEARNING LE-CROSS/14-RUNNING-TOTAL and 14-MUTATIONS; SIMPLIFY-P12-P13 BT-CROSS/RC-GATE.

**P10-CROSS/P10-CROSS/Q1: Q1 slow the forecast cycle to 30 minutes until another brain is connected** (plan 2388) -> **OBSOLETE**
- Why: Answered: default yes.
- Change: Record as answered: forecasts every 30 minutes; CallBudget returns to 15 minutes once a Phase 8 wave-2 provider carries ARMING and MANAGE.
- Protection that remains: Quota fail-closed.
- Evidence: readme row 198 ('brain forecasts every 30 minutes instead of 15 until more brains are connected'); P8-CODEX-COPILOT-LLAMA-20261112.

**P10-CROSS/P10-CROSS/Q2: Q2 does the smaller fast budget cover every code rule plan?** (plan 2389) -> **OBSOLETE**
- Why: Answered: it covers ALL code rules.
- Change: Record the answer.
- Protection that remains: Fast budget on all code rules.
- Evidence: readme row 198 ('the small separate budget covers ALL code rules').

**P10-CROSS/P10-CROSS/Q3: Q3 top-20 levels as a LOWER BOUND of depth for pairs without a full book** (plan 2390) -> **OBSOLETE**
- Why: Answered yes. LR-10 item 5 fixes the fail-closed lower-bound semantics.
- Change: Record the answer.
- Protection that remains: Depth can only shrink size.
- Evidence: readme row 198 ('a top-20-level book minimum for depth ... it can only shrink size'); plan LR-10 item 5.

**P10-CROSS/P10-CROSS/Q4: Q4 the all-market scan in a separate process with its own account and no key** (plan 2391) -> **OBSOLETE**
- Why: Answered yes.
- Change: Record the answer. The uid is chosen as in HL-05 (1004 is taken).
- Protection that remains: OS isolation of the keyless scout.
- Evidence: readme row 198 ('the all-market watcher runs as its own process under a separate user with no key').

**P10-CROSS/P10-CROSS/Q5: Q5 watch up to 40 pairs in full detail** (plan 2392) -> **OBSOLETE**
- Why: Answered yes.
- Change: Record the answer.
- Protection that remains: The bound of 100 is unchanged.
- Evidence: readme row 198 ('up to 40 pairs watched in full detail').

**P10-CROSS/P10-CROSS/Q6: Q6 is the home line metered?** (plan 2393) -> **OBSOLETE**
- Why: Answered: 300 megabit, no monthly cap.
- Change: Record the answer; the per-pair minute scan and the warm book stay on.
- Protection that remains: Not applicable.
- Evidence: readme row 175.

**P10-CROSS/P10-CROSS/Q7: Q7 cluster-cap drift after entry: review and break-even only, no forced sale** (plan 2394) -> **OBSOLETE**
- Why: Answered yes.
- Change: Record the answer (manage.cluster.auto_reduce off).
- Protection that remains: Tightening and review; limits unchanged.
- Evidence: readme row 198 ('a correlation change after entry tightens and asks for a review, no forced sale').

**P10-CROSS/P10-CROSS/Q8: Q8 a sharp BTC rise blocks new altcoin shorts** (plan 2395) -> **OBSOLETE**
- Why: Answered yes.
- Change: Record the answer (measured against a random veto).
- Protection that remains: Entry veto only.
- Evidence: readme row 198 ('a BTC upward shock blocks new altcoin shorts').

**P10-CROSS/P10-CROSS/Q9: Q9 pre-opened single-use write connection after the router measurement** (plan 2396) -> **OBSOLETE**
- Why: Answered yes, and the spare connection now lives in the safe-box gate as frozen constants.
- Change: Record the answer; OP13 consumes the gate's spares (AMENDMENT 3).
- Protection that remains: One-order-per-connection rule in the gate.
- Evidence: readme row 198; origin/main src/trader_safebox/gate/conn.py:25 SPARES_PER_WRITE_HOST=2.

**P10-CROSS/P10-CROSS/Q10: Q10 fast rules keep the pair's current leverage inside the safe range** (plan 2397) -> **OBSOLETE**
- Why: Answered yes.
- Change: Record the answer.
- Protection that remains: Leverage stays inside the Risk Engine's safe range.
- Evidence: readme row 198 ('the fast rules prefer the pair's current leverage when it is inside the safe range').

**P10-CROSS/P10-CROSS/Q11: Q11 (USER ACTION) router speed measurement and the liquidation recorder URL fix** (plan 2398) -> **OBSOLETE**
- Why: Both done on 2026-10-15; liquidations later extended to four venues.
- Change: Close. Future measurements run on the phase's router test container, never in trader-vps.
- Protection that remains: Not applicable.
- Evidence: Plan AMENDMENT 1 ROUTER BENCHMARK (.cache/p10-design/marketdata-feasibility/router_bench_2026-10-15.json); readme row 174 Q1 DONE; LIQUIDATIONS-FOUR-VENUES-20261125.

**P10-CROSS/P10-CROSS/Q12: Q12 daily 'cost of the volume floor' view** (plan 2399) -> **OBSOLETE**
- Why: Answered yes.
- Change: Record the answer.
- Protection that remains: The volume floor stays his limit.
- Evidence: readme row 198 ('a daily cost of the liquidity limit view').

**P10-CROSS/P10-CROSS/Q13: Q13 pump hunter only on pairs with at least 20,000,000 USD daily volume** (plan 2400) -> **OBSOLETE**
- Why: Answered by the recommended defaults taken in row 198. The later pump decisions changed the entry order type and cap, not this floor.
- Change: Record the answer: a ParamSpec default of 20,000,000 USD; learning may raise it, never below his 5,000,000 floor. The liquidity limits still bound MARKET pump entries.
- Protection that remains: His volume floor and the liquidity limits.
- Evidence: readme row 198 ('Taken with the recommended defaults'); PUMP-HUNTER-MARKET-20261122 and PUMP-NO-CAP-WHEN-SURE-20261122 (liquidity limits unchanged).

**P10-CROSS/P10-CROSS/Q14: Q14 close Phase 10 with its own check and his approval before Phase 11 code starts** (plan 2401) -> **OBSOLETE**
- Why: Answered yes, then overtaken. Closure approval is delegated, and Phase 11 L0 code (OP15 manage_eval) is already on main.
- Change: Phase 11 work merges to main only after Phase 10's closure record, made by the assistant under the 2026-11-05 delegation on verified evidence. Phase 10 itself starts only after Phases 5 and 6 close, with the remaining-work ledger.
- Protection that remains: Phase order and verified-evidence closure.
- Evidence: readme row 198; '2026-11-05 Router deployment and phase-closure approval delegated'; origin/main src/trader_domain/manage_eval.py (06583bd668); PHASE56-FIRST-STOP7-20-THREE-TEST-CONTAINERS-20261117; P5-REMAINING-BEFORE-ANY-PHASE-20261126.

**P10-CROSS/P10-CROSS/NOTQ-PAPER-FIRST: Decided: paper first for every fast rule** (plan 2406) -> **OBSOLETE**
- Why: AMENDMENT 1 replaced it with 'live from the first day'. FIRST-LIVE-EVIDENCE then requires OBSERVE, PAPER and SHADOW per-version gates before any version's first real-money order.
- Change: Replace with: every fast-rule version passes OBSERVE, PAPER and SHADOW (BT21 evidence) before its first real-money order, then probation at half size inside the automatic capital ladder.
- Protection that remains: Per-version evidence gates before real money.
- Evidence: FIRST-LIVE-EVIDENCE-20261113; LIVE-CAPITAL-LADDER-AUTO-20261126; SIMPLIFY-P12-P13 BT-P13/BT21-OBSERVE-SHADOW-GATES.

**P10-CROSS/P10-CROSS/U10-CPU-FACTOR: U10: CPU factor of the Cortex-A72 against the laptop** (plan 2415) -> **OBSOLETE**
- Why: Settled by the 2026-10-15 router benchmark.
- Change: Close; use the AMENDMENT 1 factors.
- Protection that remains: Not applicable.
- Evidence: Plan AMENDMENT 1 P0-1; lane D F01.

**P10-CROSS/P10-CROSS/U10-TLS: U10: TCP+TLS handshake time and idle survival of a pre-opened connection** (plan 2418) -> **SIMPLIFY**
- Why: The pre-opened spares live in the safe-box gate (AMENDMENT 3); Phase 13 already plans to read RestRttWindow.
- Change: Settle once on the router from the gate's spare-connection telemetry and the RestRttWindow samples. Add no separate P10 probe.
- Protection that remains: Measured, not assumed.
- Evidence: Lane D F05; SIMPLIFY-P12-P13 BT-P13/BT17-PROBE; origin/main src/trader_safebox/gate/conn.py.

**P10-CROSS/P10-CROSS/U10-WS-LIMIT: U10: futures WebSocket connections-per-IP limit** (plan 2420) -> **SIMPLIFY**
- Why: Settled as far as documents go: undocumented, while 10 messages/s and 1024 streams per connection are documented. The Phase 3 reconnect cap stands.
- Change: Close; normal operation logs any refusal.
- Protection that remains: Phase 3 reconnect cap (30/hour/host).
- Evidence: Lane D F07 VERIFIED.
- SKEPTIC CORRECTION (OBSOLETE -> SIMPLIFY): F07 only verified that the limit is undocumented. No later decision settles the fact, so OBSOLETE has no basis. Keep the row open with a cheap settling step: no separate soak observation; the Phase 3 reconnect cap (30/hour/host) stays; normal operation logs any connection refusal.

**P10-CROSS/P10-CROSS/U10-RECORDER: U10: deployed recorder equals the repo copy; USD-M liquidation file empty** (plan 2421) -> **OBSOLETE**
- Why: The recorder was fixed on 2026-10-15, and the recorders are now repo scripts deployed through AUTOSTART.
- Change: Close.
- Protection that remains: Not applicable.
- Evidence: readme row 174 Q1 DONE; origin/main scripts/public_market_recorder.py and public_liquidation_recorder.py; AUTOSTART-SERVICES-20261123.

**P10-CROSS/P10-CROSS/U10-COINM: U10: COIN-M rows in the merged arrays and in forceOrder** (plan 2423) -> **OBSOLETE**
- Why: Verified (st 1 = UM, 2 = CM).
- Change: Close; OP4's decoder goldens pin it.
- Protection that remains: Decoder goldens.
- Evidence: Lane D F10 VERIFIED.

**P10-CROSS/P10-CROSS/U10-AGGCADENCE: U10: aggTrade push cadence** (plan 2424) -> **SIMPLIFY**
- Why: The documented 100 ms is confirmed, and the live top-50 aggTrade tape already exists.
- Change: Settle from the deployed recorder's live aggTrade tape (E against T), not a new OP5 tape.
- Protection that remains: Measured.
- Evidence: Lane D F12; AGGTRADES-LIVE-STREAM-20261124.

**P10-CROSS/P10-CROSS/U10-OIHIST-LAG: U10: openInterestHist publication lag** (plan 2425) -> **SIMPLIFY**
- Why: The deployed OI recorder already logs its five-minute observations.
- Change: Settle from the recorder's poll timestamps.
- Protection that remains: Measured.
- Evidence: Lane D F13; BINANCE-OI-RETENTION-RECOVERY-20261125; SIMPLIFY-P12-P13 BT-CROSS/U10-22 (settle from existing logs).

**P10-CROSS/P10-CROSS/U10-TAPE-DISK: U10: tape disk use per day** (plan 2434) -> **SIMPLIFY**
- Why: The recorders' real daily sizes are already measurable, and Phase 10 tapes only non-duplicated streams (RC-DISK).
- Change: Settle from the deployed recorders' daily file sizes; measure only Phase 10's own extra tape at OP5.
- Protection that remains: Free-space floor.
- Evidence: Lane D F23; AGGTRADES-TOP50-20261124 (measured archive sizes); MORE-MARKET-DATA-ALL-HISTORY-TO-CODEX-20261124.

**P10-CROSS/P10-CROSS/U10-CPULIST: U10: CCR2116 RouterOS cpu-list format for pinning the scout** (plan 2435) -> **OBSOLETE**
- Why: No fixed pinning plan any more.
- Change: Close. Propose a cpu-list only if a measurement shows contention; that is the user's RouterOS act.
- Protection that remains: Not applicable.
- Evidence: Lane D F24; SIMPLIFY-LEARNING LE-CROSS/14-CORE-PLAN and U18-5.

**P10-CROSS/P10-CROSS/U10-QUOTA: U10: quota realism with Claude and Gemini only** (plan 2436) -> **SIMPLIFY**
- Why: Phase 8 connects more providers before Phase 10.
- Change: Settle from CallBudget telemetry after OP10, with the providers actually connected (RC-QUOTA).
- Protection that remains: Quota fail-closed.
- Evidence: Lane D F25; P8-CODEX-COPILOT-LLAMA-20261112.

**P10-CROSS/P10-CROSS/U10-LINE: U10: the home line, metered or not** (plan 2437) -> **OBSOLETE**
- Why: Answered.
- Change: Close: 300 megabit, no monthly cap.
- Protection that remains: Not applicable.
- Evidence: readme row 175; lane D F26.

**P10-CROSS/P10-CROSS/AM1-SPEED: AMENDMENT 1 SPEED: only local work at fire; latency tests pin below 1 ms p99 on amd64 and arm64; renewal at 2/3** (plan 2444) -> **SIMPLIFY**
- Why: The requirement stays. A p99 wall-time assertion in loaded shared legs would be flaky, and emulated arm64 measures nothing about time.
- Change: Keep local-only fire work, the below-1 ms p99 target and renewal at 2/3 of validity. Acceptance is a dedicated native router measurement (GATE-PERF); amd64 timing is a diagnosis. The latency check does not sit inside the general gate legs.
- Protection that remains: The p99 requirement is proven on the production hardware.
- Evidence: readme row 172 SPEED; AGENTS lesson 9 (no timing guesses under load); RULES-REVIEW #334.

**P10-CROSS/P10-CROSS/AM1-LIVE-FIRST-DAY: AMENDMENT 1: live from the first day: a rule passing the Phase 12 gates trades LIVE at probation size from day one while armed** (plan 2445) -> **OBSOLETE**
- Why: Refined by later user decisions: per-version OBSERVE/PAPER/SHADOW gates, the automatic capital ladder, and SHADOW before half size for every bot-initiated loosening.
- Change: Replace with: a rule version that passes the Phase 12 gates and its OBSERVE, PAPER and SHADOW gates may trade real money at probation size (m_state 0.5) while armed and inside the fast budget. The capital share follows the automatic ladder (10% for accounts of 1,000 USD or more, then 25/50/100%). Shadow and paper keep running in parallel. There is no other calendar wait.
- Protection that remains: Per-version evidence gates, probation, fast budget, arming, capital ladder.
- Evidence: FIRST-LIVE-EVIDENCE-20261113; LIVE-CAPITAL-LADDER-AUTO-20261126; PLAN-SIMPLIFY-P12-P16-APPROVED-20261126 decision (5).

**P10-CROSS/P10-CROSS/AM2-P12-LE: P10 AMENDMENT 2 P12 and LE part (BT-5/BT-6 import the Bybit and OKX mirrors, BT-9/BT-10, BT-16, SL-C7, TrainingExample segment/venue, L8 COST_MODEL keys)** (plan 2466-2474) -> **OBSOLETE**
- Why: These lines belong to the Phase 12-13 and learning plans, now revised and approved.
- Change: Point to AMENDMENT SIMPLIFY-P12-P13 (BT5 imports already-downloaded files; BT6-b sync.py removed; SL-C7 in the post-Phase-12 research queue) and SIMPLIFY-LEARNING. Keep 'the routing formula is code and never learned' and TrainingExample segment/venue_id (HLE-01).
- Protection that remains: No learned routing.
- Evidence: SIMPLIFY-P12-P13 BT5, BT-P12/BT6-b (REMOVE), AM1-SLC7-9 (DECIDED); SIMPLIFY-LEARNING LE-DESIGN/3.2-N8.

**P10-CROSS/P10-CROSS/AM3-PERF: P10 AMENDMENT 3: OP13 two-process perf (core plus stub sbox over a real Unix socket), K6(b) includes the hop, K6(c) with the CIJ journal on, exchangeInfo and Kraken reload in the window** (plan 2477-2478) -> **SIMPLIFY**
- Why: The hop and the journal are real parts of the latency. The measurement belongs on the router, not the laptop container.
- Change: Run the two-process K6 measurement natively on the phase router test container: real Unix socket, CIJ on, exchangeInfo and Kraken reload inside the window. Once at OP13 and once on the final-train head; laptop runs are diagnosis only.
- Protection that remains: The fire-path budget includes the gate hop, on the real hardware.
- Evidence: GATE-PERF above; RULES-REVIEW #334.

**P10-CROSS/P10-CROSS/LR-9: LR-9 oracle readings accepted, PLN-3 done, GLOSSARY rgm_, ARM64 goldens with OP6-C/OP7-C, DecisionV1 plan-block form left to OP10** (plan 2797-2811) -> **SIMPLIFY**
- Why: All stays except the ARM64_SPOT_TESTS goldens line, which GATE-ARM64 replaces.
- Change: Replace 'test_plan_eval_goldens.py rides with OP6-C, test_scanner_goldens.py with OP7-C into ARM64_SPOT_TESTS' with a per-task native router-pytest of those golden files (GATE-ARM64). Everything else unchanged.
- Protection that remains: Goldens are still checked natively on aarch64.
- Evidence: GATE-ARM64 above; LE-CROSS/S8-GOLDEN-PER-TASK.

**P10-CROSS/P10-CROSS/EXT-COMP-P10-TALIB: P10 owning delivery: selected TA-Lib indicators via a pinned adapter or comparison oracle** (plan 2993-2995) -> **SIMPLIFY**
- Why: The amendment allows either form. The comparison oracle avoids a native C library and an ARM64 wheel in the router runtime, and matches the user's approved Phase 12-13 choice.
- Change: TA-Lib as a test-only comparison oracle for the CANON indicators Phase 10 computes (ATR14, Donchian and the others a strategy or feature contract names). Agreement, warm-up, NaN/gap/short-history and prefix-invariance cases are recorded; no runtime dependency in core or L0. Record the disposition in the Phase 10 component checklist.
- Protection that remains: Indicator formulas are cross-checked against an independent implementation; outputs stay analysis features, never authorization.
- Evidence: PLAN-SIMPLIFY-P12-P16-APPROVED-20261126 decision (3) (TA-Lib test-only oracle for 12-13); SIMPLIFY-P12-P13 BT-CROSS/COMP-P12-P13.
- SKEPTIC CORRECTION (SIMPLIFY -> SIMPLIFY): A test-only oracle matches the approved Phase 12-13 choice, but the reason 'avoids an ARM64 wheel' is wrong. The final-train router A/B run executes the full leg B natively with no skips, so any test that imports TA-Lib needs a hash-locked Python 3.14 aarch64 build in the router test venv. The draft's own L13 also forbids package downloads. Safer form: generate the TA-Lib reference outputs once from a pinned version (license and NOTICE recorded) and check them in as L10 goldens with L11 provenance, so no test imports TA-Lib. Otherwise add it as a hash-locked dev dependency, only after that build is verified. There is no runtime dependency in core or L0, and the disposition goes in the Phase 10 checklist.

**P10-CROSS/P10-CROSS/HUMMINGBOT-P10-11: AMENDMENT HUMMINGBOT-20261108: Phase 10-11 owners evaluate TWAP and maker/taker/cancel-reprice; acceptance compares shortfall, completion, failures, churn and resources against baseline** (plan 2997-3003) -> **SIMPLIFY**
- Why: Phase 10-11 adds no new child-order grammar (normal entries are limit orders through P5; pump entries are MARKET). A full comparative acceptance campaign is disproportionate.
- Change: Close as REFERENCE_ONLY with one recorded comparison of Hummingbot's cancel-reprice and TWAP against P5's limit entry and reprice behaviour, used by OP13/OP16, with a linked conclusion. Market-making models stay LE12 research candidates. Proposing NOT_SELECTED instead requires the user's word (SPEEDUP item 11).
- Protection that remains: One OMS, risk and signer authority; no stock executor wired in.
- Evidence: PLAN-SIMPLIFY-P12-P16-APPROVED-20261126 decision (3) (Hummingbot REFERENCE_ONLY with one comparison); ALL-OPEN-WORK-ACK-CODEX-20261123 (item 11 needs the user per removal).

**P10-CROSS/P10-CROSS/AM-20261029-PREAMBLE: AMENDMENT 2026-10-29 preamble: 'none needs the user (V10's approval stays his)'** (plan 2573-2586) -> **OBSOLETE**
- Why: Phase closure approval is delegated to the assistants on verified evidence ('2026-11-05 Router deployment and phase-closure approval delegated', readme 1656). The rest of the preamble (lead readings, code read on origin/main, OP6-R/OP7-R adoption per LR-10 1(a)) stays as a record.
- Added by the skeptic (missed by the draft).

**P10-CROSS/P10-CROSS/6.19-HEADER: 6.19 header: hand-offs 'sent by the lead; no code from this plan touches their trees before the slots above'** (plan 2175) -> **SIMPLIFY**
- Why: Codex 01a187fc owns the phase 5-20 code and Claude revises plans only (PLANS-TOP-DOWN-CLAUDE-20261126), so hand-offs become addressed HANDOFF lines to the file owner, not lead-to-lead sends. The protection that remains is one writer per file and the open-branch diff check (PARALLEL WORK LAW 1).
- Added by the skeptic (missed by the draft).

### Unchanged or already delivered

| Item | Verdict | Note |
|---|---|---|
| P10-CROSS/P10-CROSS/L2: L2 new keys class H, AI reach NEVER; risk.limits.* HUMAN-only and hashed; ParamSpecs with  | KEEP | These are the limits on what the bot and the AI may change by themselves and on goal-seeking sizing: KEEP list items. |
| P10-CROSS/P10-CROSS/L3: L3 nothing trades without the brains; REDUCE, CLOSE, tightening and CANCEL_ENTRY never wai | KEEP | The user's binding rule; reductions that wait for an AI would be a danger. |
| P10-CROSS/P10-CROSS/L4: L4 one risk path (TradeIntent, RiskGate.evaluate fresh at fire, IntentIntake origin PLAN,  | KEEP | One risk path and no AI call on the fire path are real protections (and the speed requirement). The import contracts are cheap static checks. |
| P10-CROSS/P10-CROSS/L6: L6 event-driven only, Timers heap, no sleep loop (TID251); exchange-corrected clock inject | KEEP | Clock correctness is freshness; the static rule is cheap. |
| P10-CROSS/P10-CROSS/L8: L8 exactly three property files, each at most 3 s at the dev profile, no @settings(max_exa | KEEP | A cheap budget rule that keeps the legs fast. The three files already exist. |
| P10-CROSS/P10-CROSS/L9: L9 named-sequence law: every safety mutation killed by a deterministic named test or golde | KEEP | Matches the baseline rule 'each change gets a causal control and one mutant'; costs nothing extra. |
| P10-CROSS/P10-CROSS/L10: L10 independent oracles (Fraction re-evaluator, Fraction ranker, Binance liquidation formu | KEEP | Independent oracles guard money, position and decision arithmetic against self-confirming tests; the clock trap guards against host-clock use (no look-ahead). Neither is a self-tamper fence. |
| P10-CROSS/P10-CROSS/L11: L11 fixtures trimmed and gzipped with a source README; CAPTURED/SYNTHETIC labels; 3.5 MB g | KEEP | Honesty labels and a git-tracked, bounded fixture set; .cache is git-ignored by design. |
| P10-CROSS/P10-CROSS/L15: L15 honesty labels (UNCALIBRATED until M§72; SAMPLE, MODEL ESTIMATE, ESTIMATE, APPROXIMATE | KEEP | Honest labelling and no hypothetical PnL keep learning and records honest (no look-ahead, honest costs). |
| P10-CROSS/P10-CROSS/HL-01: HL-01 reserve TriggerEngine, PlanBook, ArmingBook, FastLane, ExitEngine in LATER_PHASE_CLA | ALREADY_DONE | origin/main tests/architecture/rules/scope.py:229-241 (OppEngine, TriggerEngine, PlanBook, ArmingBook, FastLane, ExitEngine). |
| P10-CROSS/P10-CROSS/HL-03: HL-03 OP2 append-only P4 extension (recorded fields, risk.limits.fast.*, authority size fa | KEEP | The fast budget is the user's own hard limit (row 172). OP2 extends P4; it does not reopen it. |
| P10-CROSS/P10-CROSS/HB-01: HB-01 vocabulary of 6.6 in trader_domain/plan_vocab.py, used by B2 and the trigger engine | ALREADY_DONE | origin/main src/trader_domain/plan_vocab.py (commit 06583bd668), migrate_b2_triggers at line 1522. |
| P10-CROSS/P10-CROSS/H1: H1 authority, budget and limit bypass (arming expiry at the boundary, DISARM racing a fire | KEEP | Authority, limits, budgets, real races, external AI-data validation and idempotence are all on the KEEP list. |
| P10-CROSS/P10-CROSS/H3: H3 data quality and degraded feeds: every M§55 item reaches no entry while reductions stay | KEEP | External and exchange data validation and no trading on stale data are KEEP items. |
| P10-CROSS/P10-CROSS/V-SCOPE: V scope scan: no order-write code outside P5, no new signed endpoint, exact SCOPE-LATER an | KEEP | Cheap static checks of read-only exchange access and confinement. |
| P10-CROSS/P10-CROSS/RC-LOOP: Core loop target: lag p99 at most 20 ms (shed ladder); Guard and protection never shed | KEEP | Router performance is a first-class requirement, and protection must never be shed. |
| P10-CROSS/P10-CROSS/NOTQ-K1: Decided: nothing trades without the brains (K1), no deterministic fallback when every brai | KEEP | The user's rule. |
| P10-CROSS/P10-CROSS/NOTQ-SLC1: Decided: SL-C1 stays a shadow lineage (K3) | KEEP | SKEPTIC CORRECTION (OBSOLETE -> KEEP): Decision (2) of PLAN-SIMPLIFY-P12-P16 moves only SL-C1..C9 research and reports into the post-Phase-12 queue (P12 BT16-b, which also keeps the SL-C1 parity). It does not overtake K3 (plan 190-194): slc1_hour_close (plan 1708, OP12) stays a SIMULATION-only linea |
| P10-CROSS/P10-CROSS/NOTQ-FASTBUDGET: Decided: fast budget numbers confirmed at the M§77 screen with the other limits | KEEP | User-owned hard limits bound at M§77. |
| P10-CROSS/P10-CROSS/U10-LOOPLAG: U10: core loop lag under the stream plan; mark-array decode block on the router | KEEP | Still unmeasured, and it decides OP4's lazy decode. |
| P10-CROSS/P10-CROSS/U10-FIREPATH: U10: arming lookup + trigger + RiskGate.evaluate below 1 ms p99 on the router | KEEP | The user's speed requirement. |
| P10-CROSS/P10-CROSS/U10-SUBSCRIBE: U10: time from SUBSCRIBE to the first frame on the router | KEEP | Small and unmeasured. |
| P10-CROSS/P10-CROSS/U10-FORCEORDER: U10: forceOrder 'latest' against 'largest' | KEEP | Still officially unresolved; it affects V6 thresholds. |
| P10-CROSS/P10-CROSS/U10-TWO-STOPS: U10: two stop orders coexisting / new-before-old protective replacement (BX-PROBE-06) | KEEP | Undocumented. The safe fallback (P5's replace gap) exists. |
| P10-CROSS/P10-CROSS/U10-TRADFI-REDUCE: U10: reduce-only acceptance during TradFi NO_TRADING | KEEP | Undocumented; no exit plan depends on it. |
| P10-CROSS/P10-CROSS/U10-TRAIL-QTY: U10: reduce-only trailing order quantity above the position after partial TPs | KEEP | Undocumented trigger-time behaviour. |
| P10-CROSS/P10-CROSS/U10-ISO-FUNDING: U10: funding on an isolated position taken from its isolated margin | KEEP | Corrected to STILL UNVERIFIED; the conservative model is required for liquidation price. |
| P10-CROSS/P10-CROSS/U10-POSTERIOR: U10: a regime 'posterior' | KEEP | An honesty label until calibration. |
| P10-CROSS/P10-CROSS/U10-EDGE: U10: any edge in following pumps or fading cascades | KEEP | No evidence of edge yet; it must pass the gates. |
| P10-CROSS/P10-CROSS/U10-CATCHRATE: U10: catch rate from home | KEEP | Decides the Tokyo question on measured data. |
| P10-CROSS/P10-CROSS/U10-5MS: U10: the 5 ms counterfactual | KEEP | A model, labelled ESTIMATE forever. |
| P10-CROSS/P10-CROSS/AM1-BRAINS: AMENDMENT 1: nothing trades without the brains, enforced by Risk Engine and order manager; | KEEP | The user's rule. |
| P10-CROSS/P10-CROSS/AM1-CANON: AMENDMENT 1 KNOWLEDGE CANON: 60 ADOPT rules as measurement/filter vocabulary; never open a | KEEP | No look-ahead, plus limits on what the bot may change by itself. |
| P10-CROSS/P10-CROSS/AM1-ROUTER-BENCH: AMENDMENT 1 router benchmark P0-1 and its consequences for OP4/OP8 (prefer all-market arra | KEEP | A recorded measurement that drives a real design choice. |
| P10-CROSS/P10-CROSS/AM2-P10: P10 AMENDMENT 2 multi-venue: routing at FIRE with RouteRecord in tx1, PreparedEntries per  | KEEP | Product scope; routing stays code and is never learned. |
| P10-CROSS/P10-CROSS/AM3-SPARE: P10 AMENDMENT 3: SpareWriteConnection lives in the gate; exec.write.spare_* keys retire; f | ALREADY_DONE | origin/main src/trader_safebox/gate/conn.py:25 SPARES_PER_WRITE_HOST=2 (GENERAL and PROTECT); no exec.write.spare_* key in src/trader/config/keys.py. |
| P10-CROSS/P10-CROSS/AM3-CORE-MISSED: P10 AMENDMENT 3: trigger and fast paths are CORE class; missed reasons GATE_REFUSED and GU | KEEP | Correct classification and honest miss accounting. |
| P10-CROSS/P10-CROSS/AM3-ARMING-AUTH: P10 AMENDMENT 3: ArmingV1 carries AuthorityStatement v1 (kind ARMING); the RISK answer car | KEEP | The safe-box risk veto is a cross-container boundary (KEEP). authority.register is a safe-box peer verb, not an in-process self-replacement registry. |
| P10-CROSS/P10-CROSS/VERIF-LANE-D: VERIFICATION 2026-10-23 lane D and its review corrections (F01-F44, I1-I3) | KEEP | A record of facts and corrections; costs nothing. Its actionable outcomes (F18 conservative case, I2 policy cap 10) are carried in H4 and the U10 rows. |
| P10-CROSS/P10-CROSS/LR-1: LR-1 V1 VOLUME_RATIO baseline = median of the 60 prior closed bars; B2 migration restored; | KEEP | One fail-closed meaning for the volume ratio across scanner, brain and trigger. |
| P10-CROSS/P10-CROSS/LR-2: LR-2 state ref enums: C6 pinned; S5 ref and tf required, refused until its producer; S4/S6 | KEEP | A ref without a closed enum fails open, and a word without a producer silently never fires. |
| P10-CROSS/P10-CROSS/LR-3: LR-3 readings R-1 (edge seed without 'fresh'), R-2 gaps judged by E, R-5 suspension, R-7 r | KEEP | Fail-closed trigger semantics; R-7 is L3. |
| P10-CROSS/P10-CROSS/LR-4: LR-4 S1/S2 age 70 s (upper bound) and the republish contract for OP9/OP11 | KEEP | A stopped BTC publisher blinds G6 within 70 s instead of 2 h (fail closed). |
| P10-CROSS/P10-CROSS/LR-5: LR-5 stale-symbol cross cadence: a known side on a continuous stream does not age; CONTINU | KEEP | Removes a cadence-dependent false miss. Its safety rests on the continuity rule and the wiring precondition of LR-10 4(b), which stay. |
| P10-CROSS/P10-CROSS/LR-6: LR-6 every SAMPLE/ESTIMATE kind counts as a market condition (S11 alone refused) | KEEP | A model estimate must never open the window alone. |
| P10-CROSS/P10-CROSS/LR-7: LR-7 OPE-6 issues 1-9 (C5 coverage end, S9/S11 blocks, S1 ref, units and lower-bound facts | KEEP | Each closes a fail-open path or pins an engineering bound; item 8 measures memory and latency rather than assuming them. |
| P10-CROSS/P10-CROSS/LR-8: LR-8 OPE-7 readings (a) regime lock publishes primary UNKNOWN, FORMULA_TAG labels.3; (b) e | KEEP | Fail-closed regime and BTC handling; honest catch-rate denominator. |
| P10-CROSS/P10-CROSS/LR-10: LR-10 corrections after review: framing, S5 tokens, S1/S2 bound in code, LR-5 safety rests | KEEP | Each item closes an observed fail-open (for example the pre-activation FIRE, or the V6 INVALIDATION firing on a lower bound) or pins a real decision. |
| P10-CROSS/P10-CROSS/LR-MAP: IMPLEMENTATION MAP and LR-10 map additions (which task carries which LR item) | KEEP | Assignment table; no cost. |
| P10-CROSS/P10-CROSS/LR-1-ADDENDUM: LR-1 ADDENDUM: brain_pack vol_ratio is a VOLATILITY ratio; fix the brain_pack.py:17 docstr | KEEP | Prevents a prompt author or engineer from reading it as VOLUME_RATIO. |
| P10-CROSS/P10-CROSS/EXT-COMP-GENERAL: AMENDMENT EXTERNAL-COMPONENTS-20261107 general rules (claim, freeze source/license, measur | KEEP | User rule; a recording obligation that reuses evidence. |
| P10-CROSS/P10-CROSS/COMPONENT-PHASE-EXIT: AMENDMENT COMPONENT-PHASE-EXIT-20261108: close every component obligation of the phase bef | KEEP | User rule; cheap when evidence is reused. |
| P10-CROSS/P10-CROSS/AM3-SBOX-DECODER: AMENDMENT 3: sbox's market view decodes large documents incrementally with GIL yields (si- | ALREADY_DONE | Added by the skeptic (missed by the draft). |

### Open questions raised by the reader (settled by the approval note or left to the phase owner)

- Router test container for Phases 10-11: ROUTER-PHASE-DEDICATED-TARGETS-20261124 maps only phases 5, 6 and 7. Recommended default: when Phase 5 closes, its test3 becomes the Phase 10-11 target, named in HANDOFF. This is a planning note, not a user question, unless three-job capacity changes.
- TA-Lib form for Phase 10 (EXT-COMP-P10-TALIB): the recommended default is a test-only comparison oracle, as the user approved for Phases 12-13. It goes to the user with this revision; a runtime adapter would add a native ARM64 library to the image.
- callbackRate policy cap (lane D I2): the exchange maximum rose from 10 to 20. Recommended default: keep 10 as the policy cap (H4 tests 0.1 and 10). This needs the user only if he wants the cap to follow the exchange maximum.
