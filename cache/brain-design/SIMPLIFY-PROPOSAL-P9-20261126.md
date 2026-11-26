# SIMPLIFICATION OF THE PHASE 9 PART OF THE BRAIN PLAN (2026-11-26) - APPROVED

STATUS: APPROVED by the user 2026-11-26 («موافق عالكل»): every item verdict and the three recommendations below. Binding through AMENDMENT SIMPLIFY-P9-20261126 at the end of .cache/brain-design/PLAN.md; decision record readme-answers PLAN-SIMPLIFY-P9-APPROVED-20261126. Scope: Phase 9 tasks only (B3, B4, B7, B8, B9, B13-B18 and the cross-cutting rules as they bind Phase 9); B5, B6, B10, B11 and B12 belong to Phases 6-8 (Codex). Method: 4 readers and 4 independent skeptics (19 verdicts corrected, 11 missed items added); verdicts KEEP, SIMPLIFY, ALREADY_DONE (origin/main 2026-11-26), OBSOLETE.

Decided with the approval: Mistral (vibe_cli) and DeepSeek stay out: nothing is built, Phase 9 closes without them, the Mistral tile shows UNAVAILABLE with its reason, and DEEPSEEK_API_KEY stays on the forbidden-env list; reopened only on the user's explicit word. The brain confidence factor m_conf (HA-04) is not built now; no confidence factor enters position sizing until FINAL calibration reaches CALIBRATED (n_eff >= 150), and then it comes back to the user. Both local models (Qwen and Llama) are installed, but one local model runs per role or cycle (no request-id change, lighter on the router); same-cycle voting by both only if the user asks later, after the Llama file is chosen and its memory measured.

Totals: ALREADY_DONE 57, KEEP 96, OBSOLETE 12, SIMPLIFY 54 (219 items).

## Tasks B3 and B4: targets, labels, scoring, weights, calibration, pool, role routing, discussion state machine (plan lines 707-813)

This part covers brain plan tasks B3 (targets, labels, scores, weights, calibration; PLAN.md 707-768) and B4 (pool, role routing, discussion state machine, records; 770-812). Both are pure L0 kernels that have been on origin/main since 9956bf270b (brain stage A, gate BR-final GREEN, 17594 passed per leg). Their mutation kills are recorded: .cache/brain-impl/B3/results.json has 25/25 KILLED and B4/results.json has 19/19 KILLED. Neither these files nor their tests contain self-tamper fences. The only later changes on main are a rename in scoring/calibration (697b659deb) and a portfolio-dissent fix in discussion_outcome (55cd8ce339). So nothing is rebuilt. Every out-of-sample and safety rule stays as written: targets frozen before any label bar closes, the embargo, EXCLUDED_LATE, walk-forward w_clim and calibration, Kish n_eff with the HAC factor, ABSTAIN scored as climatology, no PnL input, never an input to a risk limit, the 0.15 local cap, the step cap, the quorum with NO_DECISION AI_UNAVAILABLE, the risk veto, and the on-disk hash chain. The simplification is in acceptance. Recorded kills are reused and a mutant reruns only when its subject changed (M42, once the branch's family voting units land). There is no per-task whole gate: a change gets the pre-gate plus focused legs, then ONE x86 gate and ONE router A/B run in the final train, where the determinism and replay goldens also run natively on arm64. The 3 s property budget is measured on the quiet x86 Linux leg. Two Phase 9 refinements of B4 sit unmerged on origin/claude/p09-lane and PR31 (origin/codex/p9-ensemble): family voting units (r1c), and the EPISODE_TAKEN skip reason (r3b/r4d) with its reader-revision bump. They are requalified on current main, not rewritten.

Final verdicts: ALREADY_DONE 24, KEEP 5, SIMPLIFY 4

### Items that change the plan (approved)

**P9-SCORE-POOL/B3/MUTATIONS: Mutations M48-M57** (plan 761) -> **SIMPLIFY**
- Why: The kills are already recorded, and the mutants' subjects have not changed since (only renames).
- Change: Cut any new run of M48-M57 now and the second container run (HB5's 'twice'). Reuse the recorded kills. A mutant reruns once on x86 leg B only when its subject, killing test, import-graph affected set or refusal path changes (lesson 46). The restore is checked by lock-free clean-tree identity.
- Protection that remains: Every scoring mutant (forming bar, late horizon end, label before embargo, late record, gap as FLAT, reference re-read, post-snapshot labels, floor, step cap, PnL) stays proven killed.
- Evidence: .cache/brain-impl/B3/results.json 25/25 KILLED (M48-M57, M48b, M57b, B3-X1..X13); results-rerun.json 8/8 KILLED. git diff 9956bf270b..origin/main shows only renames in brain_scoring/brain_calibration (697b659deb: LOG_LOSS_FLOOR to LOG_SCORE_PROB_FLOOR, _loss_table to _log_score_table); brain_targets and brain_weights are unchanged.
- SKEPTIC CORRECTION (SIMPLIFY -> SIMPLIFY): The verdict is right, but the evidence has a slip. I checked every recorded anchor (B3/mutations.json and mutations-rerun.json) against origin/main. All match exactly once except B3-X8 (log-loss floor): it matches 0 times, because merge 697b659deb renamed LOG_LOSS_FLOOR to LOG_SCORE_PROB_FLOOR. So the claim that the subjects have not changed does not hold for X8. Corrected proposal: reuse the 24 other recorded B3 kills unchanged (brain_targets.py and brain_weights.py are byte-identical and no B3 test file changed). Re-anchor B3-X8 to LOG_SCORE_PROB_FLOOR and run it once on x86 leg B the next time the list is used. Drop HB5's second container run (brain PLAN 1379), as the draft says. Protection kept: every scoring mutant stays proven killed, X8 included.

**P9-SCORE-POOL/B3/ACCEPTANCE: GATE GREEN; property file <=3 s at dev** (plan 763) -> **SIMPLIFY**
- Why: B3 passed the stage A gate (BR-final GREEN). A separate per-task whole gate and laptop dev timing add cost without adding protection.
- Change: Any change touching these modules gets the pre-gate plus the import-graph focused legs with a source receipt. The Phase 9 final train runs ONE x86 whole gate (full leg B plus the leg-A subset) and ONE router A/B run, on the same frozen commit, through the closed --target selector, with no emulated arm64 leg. The replay goldens and determinism digests run natively there. The 3 s property-file budget is kept but measured on the quiet x86 Linux leg (as in P11/OP15-ACCEPT).
- Protection that remains: Same tests, same goldens, and arm64 bit-identity proven natively once on the final head.
- Evidence: commit 9956bf270b message 'Gate BR-final GREEN, ledger-exact: 17594 passed per leg'; AMENDMENT SIMPLIFY-P17-P20-20261126 standing changes; .cache/p10-design/PLAN.md rows P11/OP15-ACCEPT and P10-CROSS/L7.

**P9-SCORE-POOL/B4/MUTATIONS: Mutations M34, M38-M45** (plan 808) -> **SIMPLIFY**
- Why: The kills are recorded. On main no mutated target line changed: 55cd8ce339 changed only the vote gathering in discussion_outcome, which no recorded mutant targets.
- Change: Reuse all recorded kills and cut HB5's second container run. When r1c lands, rerun M42 once on x86 leg B, with one added mutant ('one family's children counted as two blocking units') if the branch has none. Any other rerun only when its subject, killing test, affected set or refusal path changes.
- Protection that remains: Every ensemble mutant (ABSTAIN as HOLD, renormalisation over all, quorum removed, tie by order, veto ignored, local in FINAL/BULL, float shares, stale answer reuse, two accounts voting twice) stays proven killed.
- Evidence: .cache/brain-impl/B4/results.json 19/19 KILLED (M34, M38a/b, M39, M40a/b, M41a/b, M42, M43a-c, M44a-c, M45a/b, R1, R2); B4/mutations.json targets; git diff 9956bf270b..origin/main brain_ensemble.py (5 lines, 55cd8ce339).
- SKEPTIC CORRECTION (SIMPLIFY -> SIMPLIFY): The verdict is right, but the rerun set is incomplete under the approved rule (rerun when subject, killing test, affected set or refusal path changed). It is true that no target line changed: all 19 anchors match once on main. But the B4 kills were recorded before these later changes. (1) 55cd8ce339 (2026-10-21) now gathers votes in discussion_outcome straight from answers through _counts. _counts is the subject of M38b, M43c and M45b, so their refusal path gained a new consumer. (2) brain_records.py grew by 503 lines over 8 commits, and R2's killing test test_the_record_hash_is_the_sha256_of_prev_hash_and_record was edited, so R1 and R2 changed in affected set and killing test. (3) When r1c lands, it rewrites risk_veto on voting units. That changes the path of M42 and also of M44c, whose only killing test is test_the_veto_ignores_the_order_of_the_risk_answers and which may turn equivalent (lesson 46). Corrected proposal: run R1, R2, M38b, M43c and M45b once now on x86 leg B. When r1c lands, run M42, M44c and the one new 'one family counted as two blocking units' mutant once. Reuse the other 11 recorded kills. Drop HB5's second container run. All are cheap single runs over the 4 B4 test files.

**P9-SCORE-POOL/B4/ACCEPTANCE: GATE GREEN** (plan 810) -> **SIMPLIFY**
- Why: B4 passed the stage A gate. A per-task whole gate repeats the same suite.
- Change: Any change gets the pre-gate plus the import-graph focused legs with a receipt. ONE x86 whole gate plus ONE native router A/B run in the Phase 9 final train, through --target, with no emulated or container legs.
- Protection that remains: Same tests, and the determinism digest proven natively on arm64 once on the final head.
- Evidence: commit 9956bf270b gate BR-final GREEN; AMENDMENT SIMPLIFY-P17-P20-20261126 standing changes.

### Unchanged or already delivered

| Item | Verdict | Note |
|---|---|---|
| P9-SCORE-POOL/B3/FILES: B3 new source, test and fixture files | ALREADY_DONE | git ls-tree origin/main: src/trader_domain/brain_{targets,scoring,weights,calibration}.py; tests/unit/brain/test_{targets,scoring,weights,calibration,scoring_properties}.py; tests/integration/brain/data/{README.md,klines_btcusdt_1h.json,klines_ethusdt_1h.json,klines_xauusdt_1h.json}; tests/integrati |
| P9-SCORE-POOL/B3/TARGETS: target_version 1: r, P_ref, P_end, theta_h, sigma_1h, climatology, regime bucket, frozen b | ALREADY_DONE | origin/main brain_targets.py:79-111 (THETA_SIGMA_FACTOR 0.43, half-life 24, SIGMA_MIN_RETURNS 168, VOL_LONG_BARS 168), :242 regime_of, :359 frozen_targets_of, :465-490 reference_open_ms/fix_reference; test_replay_scores.py:332 test_targets_were_frozen_from_closed_bars_only; test_scoring_properties.p |
| P9-SCORE-POOL/B3/BARRIER: Barrier label: first touch of stop/TP1, AMBIGUOUS scored as STOP_FIRST, TIMEOUT, NOT_FILLE | ALREADY_DONE | origin/main brain_targets.py:32-33 and :156-163 (BarrierOutcome AMBIGUOUS/TIMEOUT/NOT_FILLED); test_scoring_properties.py P-LA7. |
| P9-SCORE-POOL/B3/VOID: VOID on a 1m gap, a TradFi NO_TRADING/UNKNOWN window, or unresolved after ai.label.void_af | ALREADY_DONE | origin/main brain_targets.py:119-121 (DEFAULT/MIN/MAX_VOID_AFTER_S), :148 VoidReason, :501 _session_closed, :511-518 _missing_status; .cache/brain-impl/B3/results.json M52 KILLED; git grep finds no ai.label.void_after_s row in src/trader/config on origin/main. |
| P9-SCORE-POOL/B3/LABEL-TIMING: PENDING before horizon end + embargo, never partial; EXCLUDED_LATE after as_of + max_recor | ALREADY_DONE | origin/main brain_targets.py:37 and :139-145 (LabelStatus PENDING/VOID/EXCLUDED_LATE); test_scoring_properties.py P-LA3, P-LA5; .cache/brain-impl/B3/results.json M50, M51 KILLED. |
| P9-SCORE-POOL/B3/SCORES: 3-class Brier, log loss floored at 0.01, hit rate, paired skill, ABSTAIN as climatology, K | ALREADY_DONE | origin/main brain_scoring.py:165 brier3, :182 log_loss3, :367 hac_lag, :374 hac_factor, :397 kish_n_eff, :474 skill_estimates, :510 expected_calibration_error, :536 murphy_decomposition, :556 wilson_interval, :589 diebold_mariano, :763 cell_score. |
| P9-SCORE-POOL/B3/WEIGHTS: Partial pooling n0=300, 30-day decay with sign rule, LCB/lambda/targets, exclusion at UCB9 | ALREADY_DONE | origin/main brain_weights.py:81-111 (min_n_eff 150, shrink_n0 300, step_cap 0.10, local cap 0.15, w_clim 0.25 until n_eff 300, 60-day window), :395 weight_snapshot, :508 w_clim_next; .cache/brain-impl/B3/results.json M54, M55, M56 KILLED. |
| P9-SCORE-POOL/B3/CALIBRATION: Power map a in [0.2,1.5] step 0.01 once n_eff>=150, accepted only on walk-forward gain >=0 | ALREADY_DONE | origin/main brain_calibration.py:62 grid, :67 MIN_GAIN_NATS 0.002, :176 successor_calibration_prior, :274 walk_forward, :303 calibrate_cell; tests/unit/brain/test_calibration.py. |
| P9-SCORE-POOL/B3/NO-PNL: Inputs never include trade PnL or loss streaks (M§26, AP-04) | KEEP | This is a real learning limit. It also binds the Phase 9 consumers still to be merged. |
| P9-SCORE-POOL/B3/TESTS: Fraction oracles, Brier/log-loss goldens, P-LA1..P-LA7, weight rules, calibration accept/r | ALREADY_DONE | origin/main tests/unit/brain/test_scoring_properties.py (P-LA1..P-LA7), test_scoring.py, test_weights.py, test_calibration.py, test_targets.py; tests/integration/brain/test_replay_scores.py:343 goldens, :364 weights/calibration goldens, :424 test_rescoring_in_another_order_gives_the_same_bytes. |
| P9-SCORE-POOL/B3/MUST-NOT: No math.log/pow outside brain_scoring and brain_calibration; never feed a risk limit; no u | KEEP | These are cheap, already enforced and real: decisions stay deterministic on x86 and arm64, and learning never touches risk limits (standing law, lines 525-527). |
| P9-SCORE-POOL/B4/FILES: B4 new source and test files | ALREADY_DONE | origin/main src/trader_domain/brain_ensemble.py, brain_records.py; tests/unit/brain/test_ensemble.py, test_ensemble_properties.py, test_records.py, test_ensemble_determinism.py (9956bf270b). |
| P9-SCORE-POOL/B4/POOL: pool(): w_clim mix, shares renormalised over OK forecasts only, exact rational shares, div | ALREADY_DONE | origin/main brain_ensemble.py:496 _voters, :521 _shares, :550 pool; test_ensemble.py:133, :156, :201; test_ensemble_properties.py:137, :169. |
| P9-SCORE-POOL/B4/CANDIDATE-GATE: candidate_gate(pool, dq, session, counters) -> Candidate \| Skip(reason) | ALREADY_DONE | origin/main brain_ensemble.py:610 SkipReason, :674 candidate_gate; git diff merge-base..origin/claude/p09-lane brain_ensemble.py adds EPISODE_TAKEN with the 'BLOCKING ... reader-revision bump' note (on branch claude/p09-lane, not merged). |
| P9-SCORE-POOL/B4/ROLE-ROUTING: RoleRouting.chain: at most 2 hops, BULL/BEAR different families when possible, RISK family | ALREADY_DONE | origin/main brain_ensemble.py:728 _NEVER_FINAL_PLANS, :741 _check_chain, :754 RoleRouting; brain_catalog.py:91 LOCAL_ROLES; test_ensemble.py:545, :561, :569, :575, :852. |
| P9-SCORE-POOL/B4/DEFAULT-CHAINS: Default chains FORECASTER/BULL/BEAR/RISK/FINAL | ALREADY_DONE | origin/main brain_ensemble.py:718-726 DEFAULT_CHAINS; readme-answers P9-SEATS-DEFERRED-20261113 (origin/main line 2043). |
| P9-SCORE-POOL/B4/DISCUSSION-STATE: DiscussionState FORECASTS -> POOLED -> CANDIDATE -> ADVISORS_R1 -> CRITIQUE_R2 -> FINAL -> | ALREADY_DONE | origin/main brain_ensemble.py:857 DiscussionPhase, :871 NoDecisionReason, :905 DiscussionState. |
| P9-SCORE-POOL/B4/QUORUM: decide_quorum: FINAL + RISK + at least one BULL/BEAR OK, else NO_DECISION AI_UNAVAILABLE | ALREADY_DONE | origin/main brain_ensemble.py:1129 decide_quorum; test_ensemble.py:545 test_risk_shares_the_final_family_only_when_it_is_the_only_brain; .cache/brain-impl/B4/results.json M40a, M40b KILLED. |
| P9-SCORE-POOL/B4/RISK-VETO: risk_veto: a BLOCKING objection gives NO_TRADE (source SYSTEM) unless a second RISK opinio | ALREADY_DONE | origin/main brain_ensemble.py:1182 risk_veto, :1307 discussion_outcome; test_ensemble.py:880 test_a_blocking_risk_vetoes_whatever_the_majority_says; git diff merge-base..origin/claude/p09-lane brain_ensemble.py (voting_units, VotingUnit, risk_units; on branch claude/p09-lane, not merged). |
| P9-SCORE-POOL/B4/RECORDS: brain_records: one pydantic model per journal kind and chain(prev_hash, record) -> record_ | ALREADY_DONE | origin/main brain_records.py:36-47 (chain, read_entry, verify_chain, DAY_ANCHOR/CHECKPOINT), :207-226 RecordKind; .cache/brain-impl/B4/results.json R1, R2 KILLED. |
| P9-SCORE-POOL/B4/TESTS-PROPERTIES: Properties (a)-(g): no OK FINAL means no direction; directions trace to OK FINAL; ABSTAIN  | ALREADY_DONE | origin/main test_ensemble_properties.py:268 (a, b, d), :300 (c), :308 (e), :325 (g); test_ensemble.py:880 (f). |
| P9-SCORE-POOL/B4/TESTS-INVARIANCE: Permutation invariance; weight scaling invariance; two accounts of one provider count as o | ALREADY_DONE | origin/main test_ensemble_properties.py:155, :169; test_ensemble.py:156; .cache/brain-impl/B4/results.json M34 KILLED. |
| P9-SCORE-POOL/B4/TESTS-LOCAL: The local model refused on FINAL, BULL, BEAR and RISK | ALREADY_DONE | origin/main test_ensemble.py:561, :569, :852; .cache/brain-impl/B4/results.json M43a-c KILLED. |
| P9-SCORE-POOL/B4/TESTS-GOLDEN-HASH: 50-set golden hash in 2 subprocesses with different hash seeds | ALREADY_DONE | origin/main test_ensemble_determinism.py:53, :57 (PYTHONHASHSEED 0 and 12345); .cache/p10-design/PLAN.md row P10-CROSS/L7. |
| P9-SCORE-POOL/B4/TESTS-CHAIN: Record chain tamper test: one flipped byte breaks the chain at that record | ALREADY_DONE | origin/main test_records.py:418, :432, :444, :470. |
| P9-SCORE-POOL/B4/MUST-NOT: Never break ties by order, use floats in shares, or reuse an answer whose pack_ref differs | KEEP | These are real: determinism, and no stale answer (freshness). |
| P9-SCORE-POOL/B4/AMEND-NO-FAKE-QUORUM: 2026-10-26 amendment: one voting unit per family, children add evidence not votes; 'Coordi | KEEP | Added by the skeptic (missed by the draft). |
| P9-SCORE-POOL/B3/AMEND-MATCHED-LABELS: 2026-10-26 amendment: 'Forecast calibration with correctly matched truth labels' plus BR-R | KEEP | Added by the skeptic (missed by the draft). |
| P9-SCORE-POOL/B3/AMEND3-SELFREVIEW-C: AMENDMENT 3 SelfReview (c): per-bucket stated vs realised hit rate from B3 scoring, only a | ALREADY_DONE | Added by the skeptic (missed by the draft). |

### Open questions raised by the reader (settled by the approval note or left to the phase owner)

- Coordination note, not a user question: the section 5.4 keys tagged B3/B4 (ai.label.embargo_s, ai.label.void_after_s, ai.label.max_record_lag_s, ensemble.pool.min_ok, ensemble.pool.w_clim_initial, ensemble.weights.min_n_eff/shrink_n0/half_life_days/step_cap, ensemble.local.weight_cap, ensemble.candidate.min_edge) are not registered as settings on origin/main. registry.py:285 only reserves the ai./ensemble. prefixes as never-AI, and the kernels take code defaults through LabelPolicy/WeightPolicy/EnsemblePolicy. This belongs to the B7/B8 settings revision, not to B3/B4. Recommended default: keep them as the plan's HUMAN keys and read them from Settings at the composition (lesson 10), with no new B3/B4 work.
- Ordering, from decisions already recorded, not a question: requalifying the two branch refinements of B4 (p09-lane r1c voting units; r3b/r4d EPISODE_TAKEN with its reader-revision bump) is Codex's code work and waits for Phase 9's turn after Phases 5 and 6 close (PHASE56-FIRST-STOP7-20-THREE-TEST-CONTAINERS-20261117, CLOSE-IN-ORDER-5-THEN-6-20261119).

## Tasks B7, B8 and B9: link server, provider book, budgets, settings, cycle, routing, read views, discussion rounds (plan lines 950-1095)

B7-B9 (plan lines 950-1095) ask for the core side of the brain: link server, provider book, budgets, settings, journal and admin verbs (B7); the forecast cycle, pack, prompts, routing, checks, pool, labels, scores and read views (B8); and the discussion rounds (B9). Almost all of B7 and the B8 cycle, pack, routing, check and pool are already on origin/main as Phase 6 core work (PR22 78ad0db999, ed45d234be, 1dc1a06070, 18bcba079a, 111f0215a1, e759c63e8f). labels, scores, read views, candidates, debate and discussion exist only on origin/claude/p09-lane fc2936ea97 and origin/codex/p9-ensemble 7dc61ab8c1 (PR31), both cut from 8e709fbb45 on 2026-11-12 and not merged. That work is requalified on current main, not rewritten. The main simplification removes whole-history replays and same-owner re-verification: the journal re-reads every daily file at each start and keeps every entry in RAM; CallBudget re-parses the whole journal on every admission; ProviderBook re-runs verify_chain twice per transition; cycle recovery is O(n^2). These change to a checkpoint restore plus incremental projections, measured first, as in SPEEDUP-PATH-ITEMS (b), (d) and (h). It also drops the emulated arm64 gate leg and the in-process mutation tests, runs each mutant once, and shares one injection corpus with HB2. Every real protection stays: budgets and QUOTA parking, fsync before dispatch, AI health and no decision under AI_NONE, peer text quoted as data, the drift/LATE/STALE freshness checks, the risk veto, secrets kept out of the journal and prompts, and no exchange write until B17.

Final verdicts: ALREADY_DONE 13, KEEP 15, SIMPLIFY 19

### Items that change the plan (approved)

**P9-CORE/B7-PROVIDERBOOK: ProviderBook states and the M80 tile mapping** (plan 959-960, 976) -> **SIMPLIFY**
- Why: On main (providers_state.py, d70f4b7936). runtime._transition calls book.rebuild() before and after every transition (6 rebuild calls in runtime.py). Each rebuild runs verify_chain over the whole journal again, and _healthy() replays on every read. The journal already verified that chain when it was written or restored, so this re-verifies the same owner's own writes. The 'class dispatch cannot be replaced by an instance-supplied replay callable' guard (providers_state.py:155-156) and the exact-type checks are self-tamper fences.
- Change: Rebuild the book once at startup from the verified journal. After that, update it in memory on each append (single writer). Remove the full-chain re-verification per transition and per read, and the class-dispatch and exact-type self-replacement guards.
- Protection that remains: The full state set and M80 mapping, one PROVIDER_STATE per transition, JOURNAL_BROKEN latching the brain off, durable journal hash chain.
- Evidence: origin/main src/trader/agent/brain/providers_state.py:57,125,155; src/trader/agent/brain/runtime.py:2340-2358 (rebuild before and after the append).

**P9-CORE/B7-BUDGET: CallBudget: per-provider windows, min_gap, C33 ramp, QUOTA parking** (plan 961, 980) -> **SIMPLIFY**
- Why: On main (budget.py, 7205373456). _ledger() replays and re-parses every journal entry (read_entry(entry.line())) on every admission (budget.py:66-68, 259), commented 'instance callbacks cannot replace it'. That is a whole-history replay plus re-validation of entries the journal already verified, and the cost grows with the journal at dozens of admissions per cycle.
- Change: Keep the hour, 5 h, day and week window ledgers in memory and update them on each append; rebuild them at startup only (checkpoint plus the last 7 days). Drop the per-call re-parse and the self-replacement comment and guard. Leave room for the ARMING, MANAGE and FAST_REVIEW purposes that OP10 adds (P10 HB-02 row). Measure admission cost before and after.
- Protection that remains: Per-provider caps and min_gap, ramp, 0 calls while parked in QUOTA, AI_DISPATCH fsynced before any send, uncertain delivery charged and never refunded, no automatic account switch.
- Evidence: origin/main src/trader/agent/brain/budget.py:66-68,259,281-294,404-453; tests/unit/brain/test_budget.py.

**P9-CORE/B7-JOURNAL: BrainJournal: fsync per record, hash chain, DAY_ANCHOR, CHECKPOINT, replay at start, JOURNAL_BROKEN** (plan 963, 995-996) -> **SIMPLIFY**
- Why: On main (journal.py 411bb7563c; PR22 78ad0db999). At every start _restore re-reads, re-verifies and fsyncs every daily file, and _entries keeps every entry in RAM for good (journal.py:265-290, 424-427). At about 5 MB a day (plan section 9) startup time and RAM grow without bound. The baseline replaces whole-history replays with verified checkpoints (approved for P5 as SPEEDUP-PATH-ITEMS (d)).
- Change: First measure native restore time and RAM at a projected 90-day and 365-day journal. If they are material: CHECKPOINT carries the derived state (budget windows, provider book, account book). Restore starts from the last verified CHECKPOINT/DAY_ANCHOR, sealed older days are not re-verified at every start, and the in-memory tail is bounded. Add one causal test: checkpoint restore equals a full replay.
- Protection that remains: Fsync before acknowledgement, hash chain and daily anchors, JOURNAL_BROKEN disabling only the brain, flock single owner, private 0600 files, tamper detection on the tail read.
- Evidence: origin/main src/trader/agent/brain/journal.py:180-183,265-290,420-427; tests/unit/brain/test_journal.py (tamper and SIGTERM).

**P9-CORE/B7-TESTS: Peer refusal, frame caps, budget ladder and ramp, QUOTA parking, journal-before-effect, switch rules, journal tamper, replay, SIGTERM** (plan 989-996) -> **SIMPLIFY**
- Why: These tests are on main and check real behaviour; no donor or counterfeit patterns were found in them.
- Change: With the B7-JOURNAL change, 'replay equality' becomes the one test that a checkpoint restore equals a full replay.
- Protection that remains: All listed behaviours stay tested.
- Evidence: origin/main tests/unit/brain/test_link_server.py, test_budget.py, test_provider_book.py, test_journal.py, test_admin_accounts.py; tests/integration/brain/test_core_runner_loopback.py.
- SKEPTIC CORRECTION (ALREADY_DONE -> SIMPLIFY): The draft's claim of 'no donor or counterfeit patterns' does not hold. test_budget.py:278-287, test_mutated_dispatch_bool_is_not_a_native_timestamp_debit, uses object.__setattr__ on a frozen AiDispatchRecord. The 'nested_usage' case of test_runtime.py:348-395 uses object.__setattr__ on result.usage after decode. Both test forged data inside our own process, which SIMPLIFY-SELF-TAMPER-FENCES-20261119 cancelled. Remove those two cases together with the re-validations they justify. Keep every behaviour the plan lists, the account/model_reported/cli_version/future_time binding cases (built by constructor, so external-data checks), test_journal's replaced-path case (filesystem) and replay equality, which becomes the checkpoint-restore-equals-full-replay test.

**P9-CORE/B7-MUT: Mutations M30, M32, M33, M62, M69-M71, M75, M78** (plan 998) -> **SIMPLIFY**
- Why: No recorded kill evidence was found in docs on main. The approved form runs each mutant once.
- Change: Each mutant runs once on x86 leg B in the Phase 9 train, or reuses recorded kill evidence if it exists. A mutant is rerun only when its subject, killing test, affected set or refusal path changed (lesson 46).
- Protection that remains: The same mutant set must be killed.
- Evidence: git grep for M69/M70/M32/M33 in origin/main docs: no hits.

**P9-CORE/B7-ACCEPT: Acceptance: GATE (a) and (b) GREEN** (plan 1000 (with section 6 line 510: add arm64 for B7)) -> **SIMPLIFY**
- Why: (b) is the emulated arm64 leg, which the approved revisions (P17-P20, P7-S4) removed.
- Change: Per change: the pre-gate plus import-graph focused legs with a receipt. ONE whole x86 gate plus ONE native router A/B run through the closed --target selector in the Phase 9 final train. No emulated arm64.
- Protection that remains: Native aarch64 evidence and a whole gate before merge.
- Evidence: APPROVED P7 PLAN REVISION (PLAN.md 1883-1889, P7-S4); AMENDMENT SIMPLIFY-P17-P20-20261126 standing changes.

**P9-CORE/B8-PACK: Pack from closed bars only, stored once per sha256** (plan 1026) -> **SIMPLIFY**
- Why: On main (pack.py d42e959970, brain_packs.py). pack._snapshot re-runs ContractRecord.model_validate(strict) and copies hub facts that the Phase 3 market-data boundary already validated in the same process ('native fact validators are re-entered'). The baseline says validate once at the boundary.
- Change: Use the hub facts as already validated. Drop the strict re-validation and the defensive copies in _snapshot.
- Protection that remains: Only CLOSED TRADE candles at or before the exchange cut, missing facts become skips or INSUFFICIENT_DATA, content-addressed pack files with file and directory fsync, no balance or bench field, no look-ahead.
- Evidence: origin/main src/trader/agent/brain/pack.py:1-6,83-99; src/trader/sys/service/brain_packs.py.

**P9-CORE/B8-CHECK: B2 validation plus at most ONE repair for INVALID_OUTPUT; LATE, STALE and wrong pack_ref dropped** (plan 1036) -> **SIMPLIFY**
- Why: check.py and the cycle's repair path are on main.
- Change: None. The recovery-time re-checks are handled in B8-RESTART.
- Protection that remains: Fail closed: ABSTAIN with a reason, at most one repair, no answer reused across packs.
- Evidence: origin/main src/trader/agent/brain/check.py (1b740cd2a7); tests/unit/brain/test_cycle_repair.py, test_output_check.py.
- SKEPTIC CORRECTION (ALREADY_DONE -> SIMPLIFY): The behaviour is on main, but check.py:39-48 _native dumps and re-validates the request (96), the whole EvidencePack (97) and the result (149). The request and pack are same-process objects already validated when built. The result is already validated when the link frame is decoded, and again in runtime.receive. That is duplicate validation, and the pack copy grows with the number of symbols, once per provider answer. Remove _native. KEEP the answer-belongs-to-call binding (151-158), the LATE/STALE/clock-regression check (_time_refusal), parse_output's schema and grounding check of the model text (external data) and the single repair.

**P9-CORE/B8-LABELS-SCORES: PREDICTION records; labels and scores after horizon plus embargo from CandleStore or REST 1m klines** (plan 1010, 1038) -> **SIMPLIFY**
- Why: PredictionRecord is on main, but labels.py (371 lines) and scores.py (841 lines) exist only on branches, not merged. The REST kline reader is not built. Both kernels recompute from all journal entries on every run.
- Change: Requalify the branch code on current main; do not rewrite it. After measuring, run labels and scores incrementally from the last label watermark and the last WEIGHT_SNAPSHOT instead of the whole journal. Take 1m bars from the hub CandleStore when Phase 3 marks the window complete. Use REST klines only for gaps, inside the shared IP budget, and never poll again what the standalone recorder already holds (HOT-TAPE-KEPT-20261126).
- Protection that remains: No look-ahead (embargo, closed bars, exchange time), a late record is not scored, a gap is not scored as FLAT, and labels come from verified external data.
- Evidence: On branch origin/claude/p09-lane fc2936ea97 and origin/codex/p9-ensemble 7dc61ab8c1 (PR31), not merged; merge-base 8e709fbb45. The lane legs at fc2936ea9 were RED with 1 failed and 7067 passed on each of legs A and B (PR31 HANDOFF line 253).

**P9-CORE/B8-RESTART: Restart: open cycles end as CYCLE_ABORTED (CRASH); deterministic ids; a host-clock jump never changes a label** (plan 1040) -> **SIMPLIFY**
- Why: On main, but cycle.recover walks the whole journal at every start, and _check_finished builds dicts over the full prefix for every FINISHED cycle. That is O(n^2), at about 35k cycles a year. _entries() also re-parses every entry at five call sites, and pool.recover replays everything too. This re-verifies the owner's own committed bindings at each restart.
- Change: Check the terminal bindings once, when the FINISHED record is written. Recovery scans only from the last verified checkpoint for open cycles. Reuse the entries the journal already verified, with no read_entry(entry.line()) re-parse. Measure startup before and after.
- Protection that remains: Open cycles are aborted as CRASH, model calls are never replayed, deterministic ids prevent duplicates, labels use exchange time, and the journal hash chain is verified on read.
- Evidence: origin/main src/trader/agent/brain/cycle.py:183-221,256-300 (+326,433,622,833 _entries); pool.py:482-493.

**P9-CORE/B8-READVIEWS: Read views: brain.status, scoreboard, calibration, log on golden journals** (plan 1014, 1051) -> **SIMPLIFY**
- Why: readviews.py (658 lines) is a pure kernel over all journal entries on every request; it is on the branch only. brain_admin on main lists the read views as unavailable.
- Change: Requalify from the branch. Serve views from the maintained projections (provider book, account book, last score and calibration snapshots) plus the journal tail, not a full replay per request. Drop the re-check of record self-hashes in test_readviews' forged-record cases if the record validator already binds score_sha256.
- Protection that remains: Read-only, exchange-time as_of, no secrets or e-mails, golden-journal tests.
- Evidence: On branch origin/claude/p09-lane (r2a, r4a fix) and origin/codex/p9-ensemble, not merged; origin/main brain_admin.py:13-14 (B8/B11 read views unavailable).

**P9-CORE/B8-TESTS: Stale feed gives 0 calls, closed TradFi skip, N providers on one pack hash, mid-cycle kill and clock jump, P-LA1, T-S8, no balance or bench field, golden read views** (plan 1043-1051) -> **SIMPLIFY**
- Why: All eight listed tests check real behaviour and stay. The B8 test files on main also hold in-process self-distrust cases, cancelled by SIMPLIFY-SELF-TAMPER-FENCES-20261119.
- Change: Remove from tests/unit/brain/test_pack_builder.py the 'mutated_price' case (object.__setattr__ on a frozen mark) and test_current_pack_rejects_forged_exchange_time_before_a_pack_owner (monkeypatching the clock class to return True, -1 or 2**63). Keep the external-data cases.
- Protection that remains: The stale, unknown, future-top, foreign-candle, closed-gate and provisional cases, P-LA1 end to end, and T-S8.
- Evidence: origin/main tests/unit/brain/test_pack_builder.py:126-161,244-268.

**P9-CORE/B8-MUT: Mutations M45, M46, M48-M51, M59, 'cycle on an OK=false provider', 'pack includes the forming bar'** (plan 1053) -> **SIMPLIFY**
- Why: The approved form runs each mutant once. M46 (drift check removed) is B9's subject and is also listed in B9.
- Change: Each mutant runs once on x86 leg B. M46 is counted once, under B9. Rerun only when the subject, killing test, affected set or refusal path changed.
- Protection that remains: The same kill set.
- Evidence: Plan mutation list 1390 (M46 drift check); AMENDMENT SIMPLIFY-P17-P20-20261126.

**P9-CORE/B8-ACCEPT: Acceptance: GATE (a) and (b) GREEN; the integration replay shows the expected PREDICTION and label counts** (plan 1055) -> **SIMPLIFY**
- Why: (b) is the emulated arm64 leg, which was removed.
- Change: Pre-gate plus focused legs with a receipt per change. The replay-count golden runs in the focused leg and in the final train's ONE native router A/B run; ONE whole x86 gate in the final train.
- Protection that remains: The end-to-end replay golden and native aarch64 evidence.
- Evidence: P7-S4 (PLAN.md 1887); AMENDMENT SIMPLIFY-P17-P20-20261126.

**P9-CORE/B9-TESTS: Quorum and fallback hops, separation, injection corpus in peer theses, LATE and STALE, cap and dedupe, free-text invariance** (plan 1082-1088) -> **SIMPLIFY**
- Why: All the cases are real. The peer-text injection corpus duplicates HB2's peer-thesis insertion point (section 8).
- Change: One shared injection corpus file, run once by the B9 tests. HB2 references it instead of re-running it. All cases are kept.
- Protection that remains: Injection never changes a decision field or escapes the quoted field; every other listed case stays.
- Evidence: Plan 1085 vs HB2 at plan 1345-1352 (peer theses and critiques insertion point).

**P9-CORE/B9-MUT: Mutations M40-M43, M46, M47, 'peer text in the system text', 'critique round sees the pool before round 1'** (plan 1090) -> **SIMPLIFY**
- Why: The approved form runs each mutant once.
- Change: Each mutant runs once on x86 leg B (M46 counted here only). Rerun only when the subject, killing test, affected set or refusal path changed.
- Protection that remains: The same kill set.
- Evidence: AMENDMENT SIMPLIFY-P17-P20-20261126 standing changes.

**P9-CORE/B9-ACCEPT: Acceptance: GATE GREEN** (plan 1092) -> **SIMPLIFY**
- Why: A per-task whole gate is replaced by the final-train form.
- Change: Pre-gate plus import-graph focused legs with a receipt per change. ONE whole x86 gate plus ONE native router A/B run in the Phase 9 final train.
- Protection that remains: A whole gate and native evidence before merge.
- Evidence: FINAL TRAIN rule (AGENTS.md); P7-S5.

**P9-CORE/B7-PROJECTIONS: Per-call whole-journal replays outside the budget and the provider book: AccountBook.of and runtime._entries** (plan 959-963, 969-974) -> **SIMPLIFY**
- Why: AccountBook.of (accounts.py:463-482, 'Fresh full native replay') re-parses every journal entry on each lookup. It is called at runtime.py:867, 1317, 1535 and 1554; brain_admin.py:827, 842, 906 and 968; and brain_account_context.py:1307. runtime._entries (runtime.py:363-364) re-parses everything on each submit (453, 508). This is the same pattern the draft fixes only for CallBudget and ProviderBook. Change: keep one in-memory projection (provider states, account book, budget ledgers, dispatch/request-id index), update it in the same synchronous step as each append, and rebuild it at start from the verified CHECKPOINT. Measure first. Keep the C13 rules, no automatic switch, request-id idempotence and AI_DISPATCH fsynced before send.
- Added by the skeptic (missed by the draft).

**P9-CORE/BR-REF-20261026: BRAIN AMENDMENT 2026-10-26: specialists under each brain (worker graph and acceptance additions to qualify within B7/B8/B9)** (plan 1750-1822) -> **SIMPLIFY**
- Why: The draft leaves this amendment out entirely. The scope is the user's own (readme-answers 2026-10-26 'Specialists under each brain') and stays. Keep: the Core-owned bounded worker DAG, a versioned worker identity in request ids (BR-REF-2), same-family children adding no votes and no n_eff, and calls queued under max_parallel 1 per account. Cut the acceptance rows that duplicate existing evidence by reusing it: poisoned peer text uses the shared B9 injection corpus; exhausted quota and no account rotation use B7's QUOTA parking and the static activate test; FINAL+RISK+BULL/BEAR and a RISK veto that cannot be outvoted use the B9 quorum and veto tests plus the family voting units (origin/claude/p09-family-voting-units-r1c, in p09-lane, not merged). New tests are needed only for worker-id collisions, the DAG bound and vote invariance under same-family duplicates. The decision-to-money audit trail and the portal rows belong to B11, B17, P5 and P17, not to B7-B9.
- Added by the skeptic (missed by the draft).

### Unchanged or already delivered

| Item | Verdict | Note |
|---|---|---|
| P9-CORE/B7-LINK: BrainLink: frames over L8, peers 1101-1109, one connection per uid, unsolicited results dr | ALREADY_DONE | origin/main commits 1dc1a06070 (link server routes sign-in events) and 18bcba079a (kernel-peer loopback). tests/unit/brain/test_link_server.py (7 tests); tests/integration/brain/test_core_runner_loopback.py (8 tests, real SO_PEERCRED). |
| P9-CORE/B7-SETTINGS: BrainSettings snapshot validated by the composition root; B7 config keys | ALREADY_DONE | origin/main src/trader/agent/brain/settings.py; src/trader/config/brain_keys.py:99 (provider.<id>.models.<role>); plan 1826 (weekly 1050 qualification). |
| P9-CORE/B7-ADMIN: BrainAdmin write verbs; HUMAN with device_id; BRAIN_ADMIN journaled before the effect | ALREADY_DONE | origin/main src/trader/sys/service/brain_admin.py; src/trader_domain/brain_records.py:298-313 (AdminVerb); tests/unit/brain/test_admin_accounts.py:870 test_crash_between_record_and_effect_leaves_the_record_without_any_effect. |
| P9-CORE/B7-SIGNIN: Sign-in relay: core re-checks the URL host; the code is held in memory only | ALREADY_DONE | origin/main src/trader/agent/brain/runtime.py (SIGNIN_URL_REFUSED); src/trader/sys/service/brain_admin.py:810,1042,1131 (code_chars only). |
| P9-CORE/B7-ACTIVATE: Account activate under the C13 rules; history kept | ALREADY_DONE | origin/main ed45d234be (B7: account book, C13 switch rules); src/trader/agent/brain/accounts.py (SWITCH_MIN_NS); tests/unit/brain/test_admin_accounts.py:476. |
| P9-CORE/B7-STATIC-ACTIVATE: Static call-site test: BrainAdmin.activate is the only path that changes active_account | ALREADY_DONE | origin/main tests/unit/brain/test_admin_accounts.py:559 test_static_only_brain_admin_activate_writes_account_activate. |
| P9-CORE/B7-FAULTS: 3 consecutive CLI_ERROR or TIMEOUT give ERROR with a 15 min to 1 h cooldown; one record pe | ALREADY_DONE | origin/main src/trader/agent/brain/runtime.py:102 (_FAULT_TRIP = 3), 2391-2396 (min(3600, 900*2^k)). |
| P9-CORE/B7-ISOLATION: The brain runs as a supervised task group; a brain exception never stops market data | KEEP | A real availability protection. The start-up part is on main. Restarting only a crashed brain while it runs is still to be proven (HB4). |
| P9-CORE/B7-TERMS: A provider without a TermsRecord cannot be enabled; enable writes the terms status shown | ALREADY_DONE | origin/main src/trader/sys/service/brain_admin.py:9-12,662-669. |
| P9-CORE/B7-CONTRACTS: AR-B-10-AGENT import contract; EARLY_BRAIN_PACKAGES; zero new grant rows | ALREADY_DONE | origin/main pyproject.toml:659 (B7 AR-B-10 contract); tests/architecture/rules/scope_brain.py:26; tests/architecture/test_tripwires.py:49,143,1264. |
| P9-CORE/B7-MUSTNOT: No trading, vault, limit, GO LIVE or RESUME verb; the portal never reaches a runner; no co | KEEP | Real authority and secret protections. |
| P9-CORE/B8-TRIGGER: Deadline heap at the 15m close plus offset, per-provider cadence, ai.early.enabled, at lea | ALREADY_DONE | origin/main src/trader/agent/brain/cycle.py:10,87-109,179; src/trader/sys/service/brain_cycle.py docstring (SI6 preparer missing). AAL availability.py on origin/codex/p9-ensemble (PR31), not merged; BrainJournalHealth src/trader/agent/brain/health.py on origin/claude/p5-path-merge (PR216), not merge |
| P9-CORE/B8-GATES: Per-symbol gates: Phase 3 PASS/WARN with a recomputed entry gate, TradFi session open, jou | ALREADY_DONE | origin/main src/trader/sys/service/brain_market.py (recomputes the current entry gate conservatively); src/trader/agent/brain/pack.py _session; brain_records.py CycleSkippedRecord; tests/unit/brain/test_cycle_runtime.py. |
| P9-CORE/B8-PROMPT: Prompt role card (bp-1): JSON only, honest probabilities, cite pack ids, no tools; canary  | KEEP | Real protections: no secret ever reaches a prompt, and vendor names never drive a prompt. Partly built: main has the seven-role BP2 candidate texts, marked not activated, and the PROMPT_REFUSED canary scan. Activation with a recorded hash and the role-labelled track-record table remain. |
| P9-CORE/B8-ROUTING: FORECASTER: one batched call per READY brain covering all symbols, spread over the slots,  | ALREADY_DONE | origin/main src/trader/agent/brain/routing.py; cycle.py:55-61,173 (111f0215a1). |
| P9-CORE/B8-POOL: Forecast pool (B4) | ALREADY_DONE | origin/main src/trader/agent/brain/pool.py (e759c63e8f); tests/unit/brain/test_pool_runtime.py. |
| P9-CORE/B8-DAILY: Daily 00:30 UTC WEIGHT_SNAPSHOT and CALIBRATION_SNAPSHOT; the portal is told of a weight c | KEEP | Cheap and needed by the learning limits (LE3-a reuses these records). The snapshot journal owner is on the branch; the 00:30 schedule and the notice are not wired. |
| P9-CORE/B8-BASELINES: Quota-free code baselines CLIMATOLOGY and NAIVE MOMENTUM (z1, z24, walk-forward), scored t | KEEP | A cheap, honest, out-of-sample benchmark of whether the brains add value. It is not built: the branch scores.py says these baselines are not produced, and climatology exists only as a pool component. |
| P9-CORE/B8-MUSTNOT: No exchange write; no config outside the injected settings; no news or free text in the pa | KEEP | Real authority and prompt-injection protections. |
| P9-CORE/B9-FILES: discussion.py; advisor.v1 gains round, peer_refs and critiques (append-only schema plus go | KEEP | Built on the branches, not merged. The B9 keys in section 5.4 (ensemble.mode, debate.rounds, max_per_day, dedupe_s, drift_sigma) are not registered on main or on PR31. |
| P9-CORE/B9-ROUNDS: On a CANDIDATE: round 1 BULL and BEAR blind plus RISK; round 2 critiques; FINAL moderator  | KEEP | This is the core Phase 9 ensemble scope. Phase 9 closes only with every provider wired in (2026-10-29 item 3). Seats for the new providers are proposed later from measured performance (P9-SEATS-DEFERRED-20261113). |
| P9-CORE/B9-DEADLINES: Deadlines 150/150/210 s; next-cycle FORECASTER slot priority; NO_DECISION LATE at t0_next  | KEEP | Freshness and quota protections. |
| P9-CORE/B9-PEER-QUOTING: Peer text as quoted DATA in peer_answers, truncated to 600 characters, control characters  | KEEP | A real protection: prompt injection through another model's output, which is external data. |
| P9-CORE/B9-DRIFT: Drift check before recording: \|mark_now - pack_mark\| > drift_sigma x sigma_1h gives NO_D | KEEP | Freshness: no decision on a market that has moved away from the pack. |
| P9-CORE/B9-VETO: Risk veto (B4) | KEEP | The AI RISK role's veto. It stays advice on top of, never instead of, the deterministic RiskEngine. |
| P9-CORE/B9-DECISION-RECORD: DECISION record, mode EARLY (hypothetical); its barrier label scores FINAL; NO_TRADE score | KEEP | Needed to measure FINAL honestly, with no order authority. The EARLY DecisionRecord writer is on the branch. The barrier_label kernel is on main, but no journal producer of FINAL barrier labels exists: r2d is a backup ref with no own commit. |
| P9-CORE/B9-DEBATE-VALUE: Debate value measured: FINAL Brier against the pool; if LCB90 <= 0 at n_eff >= 300, code m | KEEP | Cheap, and it limits what the bot may change by itself: it may only lower the cap, which saves quota. Not built: provperf.py compares providers, not FINAL against the pool. |
| P9-CORE/B9-MUSTNOT: No vendor name drives a weight in a prompt; no discussion output reaches an order until B1 | KEEP | Real authority protections. |

### Open questions raised by the reader (settled by the approval note or left to the phase owner)

- Ownership and timing: B7-PROVIDERBOOK, B7-BUDGET, B7-JOURNAL, B8-PACK and B8-RESTART change Phase 6 code that is already on origin/main, and Codex owns Phase 6 (P6-FULL-CLOSURE-01a20b61-20261124). Recommended default: do them in the Phase 9 carrier after Phases 5 and 6 close (PHASE56-FIRST-STOP7-20-THREE-TEST-CONTAINERS-20261117). Do them earlier only if a native measurement shows brain startup or admission cost hurting the Phase 5/6 path.
- Measurement to settle first (NO GUESSING): native restore time and RAM of BrainJournal at a projected 90-day and 365-day journal (about 5 MB a day), CallBudget admission time, and cycle.recover time. If they are small, B7-JOURNAL and B8-RESTART reduce to removing the per-call re-parse only.
- Requalification base: origin/claude/p09-lane fc2936ea97 and origin/codex/p9-ensemble 7dc61ab8c1 (PR31) both branch from 8e709fbb45 (2026-11-12). PR31 is the superset: it adds provperf.py and discussion_engine.py. Recommended default: requalify PR31 on current main, strip any self-tamper guards found, and close p09-lane once its commits are proven included.
- AI health: the AAL availability book (PR31 availability.py) and the AI-health producer BrainJournalHealth (PR216 health.py) should become one source. It counts external brains only, quorum one, and never the local model. The owner chooses which module survives when both merge; this is not a user decision.

## Tasks B13-B18: provider waves 2-3, conditional providers, Phase 4 and 5 hookups, LIVE gate (plan lines 1238-1333)

This part covers plan lines 1238-1333: building the wave-2/3 providers (B13 Codex/Grok/Copilot, B14 Kimi/local), the optional providers (B15), the hookups to Phase 4 risk (B16) and Phase 5 PAPER (B17), the LIVE gate (B18) and the V-B verifier. The main change is that building the B13/B14 adapters is no longer Phase 9 work. P8-CODEX-COPILOT-LLAMA-20261112, GROK-P8 and KIMI-P8 moved it into Phase 8, which Codex owns (P8-FULL-CLOSURE-20261117). Codex and Grok are already on origin/main. Phase 9 keeps only one duty for them: wiring every provider into routing, the pool, the voting units and the AI-availability level (AAL), which the 2026-10-29 item 3 decision requires. The all-brains coverage control for this sits on branch claude/p09-all-brains-coverage-r5d, not merged; requalify it, do not rewrite it. Much of B16/B17/B18 is already delivered and is marked as duplicates: P4 delivered TradeIntent (deterministic ti_ id, floats refused, decision_id required), dry_run with no reservation and LIVE authorization bound to the limit-set hash. P5 delivered intake idempotency, the manual-symbol lock and HOLD_PROTECTED. The AI-health/AI_FAULT producer is P5's, on PR216 and not merged. What remains to build is the decision-to-TradeIntent mapping (intent_of), the ai.book setting, the EV/quorum/drift sequence and one end-to-end replay. DeepSeek is removed (2026-10-23) and Mistral needs the user's word. Every task follows the standing rules of AMENDMENT SIMPLIFY-P17-P20-20261126 (no emulated legs, one final train, mutants run once). Every real protection stays: tool lockdown, forbidden-env leaks, quota no-retry, honest costs, AI never touches risk.limits, outage blocks entries, LIVE only with the user's authorization.

Final verdicts: ALREADY_DONE 9, KEEP 22, OBSOLETE 4, SIMPLIFY 15

### Items that change the plan (approved)

**P9-PROV-HOOK/B13: Providers wave 2 (Codex, Grok, Copilot): phase placement** (plan 1238-1255) -> **OBSOLETE**
- Why: P8-CODEX-COPILOT-LLAMA-20261112 says Phase 8 now covers Codex and Copilot ('brain plan B13/B14'). GROK-P8-20261109 moved Grok into Phase 8. Codex continues Phase 8 (P8-FULL-CLOSURE-20261117). So building the adapters is no longer Phase 9 work. What Phase 9 still owes (2026-10-29 item 3) is having each provider wired into routing and the ensemble.
- Change: Retitle B13 as 'built in Phase 8 by its owner; Phase 9 depends on it'. Phase 9 keeps: (1) Codex, Grok and Copilot in RoleRouting/DEFAULT_CHAINS, the pool, the voting units and the AAL; (2) default seats proposed from measured performance after they run (P9-SEATS-DEFERRED-20261113). Requalify the existing all-brains coverage control instead of writing a new one.
- Protection that remains: Every provider still passes the same routing, quorum, veto and AAL kernels. Copilot Free is never FINAL. API-key adapters are never counted. Phase 9 does not close until each one runs (2026-10-29 item 3).
- Evidence: readme-answers P8-CODEX-COPILOT-LLAMA-20261112, GROK-P8-20261109, P8-FULL-CLOSURE-20261117; origin/claude/p09-all-brains-coverage-r5d tests/unit/brain/test_all_brains.py (every ProviderId through routing/pool/units/labels/scores/AAL; on branch claude/p09-all-brains-coverage-r5d, not merged).

**P9-PROV-HOOK/B13/mutations: Per-provider mutations: env-forbidden leak, lockdown event ignored, quota string mapped to CLI_ERROR** (plan 1253) -> **SIMPLIFY**
- Why: These mutants guard real protections (secret env leak, tool lockdown, quota no-retry), but re-running them for providers already killed in Phase 6/8 is repeated work (AMENDMENT SIMPLIFY-P17-P20 standing change, lesson 46).
- Change: Keep the three mutants for each provider. Run each once on x86. Reuse the recorded kills for Codex and Grok. Only Copilot's three are new. Rerun only when the subject, killing test, import-graph affected set or refusal path changes. Verify the restore by clean-tree identity, not by a gate re-run.
- Protection that remains: Each of the three protections keeps a killing test per provider.
- Evidence: AMENDMENT SIMPLIFY-P17-P20-20261126 standing changes (.cache/p17-design/PLAN.md:2130, CROSS/GATE-MUTATION :2235).

**P9-PROV-HOOK/B13/acceptance: Acceptance: GATE GREEN; the user signs in from the portal per provider** (plan 1255) -> **SIMPLIFY**
- Why: A whole gate per task is replaced by per-task pre-gate plus focused legs and one final train. Sign-ins happen once, at the P7/P8 acceptance session, not per task.
- Change: Per task: the pre-gate plus the import-graph focused legs with a receipt. ONE whole x86 gate plus ONE native router A/B run (closed --target selector, no emulated arm64/container leg) in the final train. Sign-in: the user signs in to every provider once, through the portal, in the P7/P8 acceptance session.
- Protection that remains: Full gates, the native router run and integrated review still happen once on the exact head. Sign-in stays the user's act.
- Evidence: readme-answers SIGNIN-AT-P7-P8-ACCEPTANCE-20261113, ONE-FINAL-TRAIN-20261109; AMENDMENT SIMPLIFY-P17-P20-20261126 standing changes.

**P9-PROV-HOOK/B14: Providers wave 3 (Kimi, local model): phase placement** (plan 1257-1271) -> **OBSOLETE**
- Why: KIMI-P8-20261109 and GROK-P8-20261109 (local model) put both into Phase 8, and P8-CODEX-COPILOT-LLAMA-20261112 names 'brain plan B13/B14' as Phase 8. README row 8 keeps the local model in Phase 8 (RD-Q-02).
- Change: Retitle B14 as 'built in Phase 8; Phase 9 depends on it'. Phase 9 keeps Kimi and the local family in routing, the pool, the units and the AAL. The local family never counts toward ai_available. Kimi's default seat is proposed after measured performance (P9-SEATS-DEFERRED-20261113).
- Protection that remains: Same routing and quorum kernels. The local model never makes ai_available true.
- Evidence: readme-answers KIMI-P8-20261109, GROK-P8-20261109, P8-CODEX-COPILOT-LLAMA-20261112; origin/main docs/README.md phase row 8; origin/main src/trader_harness/providers/local/__init__.py ('Filled in: Phase 8').

**P9-PROV-HOOK/B14/kimi-chip: Kimi chip NOT ALLOWED; user enables explicitly** (plan 1262) -> **OBSOLETE**
- Why: On 2026-10-23 the user approved Kimi with the terms risk accepted: 'its terms gate no longer blocks it ... enabled by his switch like every provider'. KIMI-ENDED-20261109 adds that a renewed subscription is the user's act.
- Change: Replace with: Kimi is enabled by his HUMAN switch like every provider, without a NOT ALLOWED chip. Connecting it needs his subscription renewal and the portal sign-in.
- Protection that remains: Enable stays a HUMAN row; never-true stays until the adapter exists.
- Evidence: readme-answers '2026-10-23 — DeepSeek removed completely; Kimi approved and completed'; brain PLAN amendment :1744-1745; readme-answers KIMI-ENDED-20261109, KIMI-P8-20261109.

**P9-PROV-HOOK/B14/acceptance: Acceptance: GATE GREEN; the container-check memory stays under the cap** (plan 1271) -> **SIMPLIFY**
- Why: No emulated container leg (standing change). Memory is a real router limit and is measured natively.
- Change: Pre-gate plus focused legs per task. The memory cap is measured natively on the router test container through the closed --target selector. The whole gate and router A/B run happen once in the final train.
- Protection that remains: Memory under the cap is still proven on the real hardware.
- Evidence: AMENDMENT SIMPLIFY-P17-P20-20261126 standing changes; APPROVED P7 PLAN REVISION P7-S4 (PLAN.md:1887).

**P9-PROV-HOOK/B15/deepseek: Conditional DeepSeek (dsh_cli) with SSH-tunnel sign-in and per-uid isolation** (plan 1276) -> **OBSOLETE**
- Why: The user removed DeepSeek completely on 2026-10-23: no provider, no switch, no install, no plan task.
- Change: Delete the bullet. Only DEEPSEEK_API_KEY stays on the defensive forbidden-env list.
- Protection that remains: The forbidden-env entry still blocks a key.
- Evidence: readme-answers '2026-10-23 — DeepSeek removed completely'; brain PLAN amendment :1738-1743; origin/main brain_specs.py:265.

**P9-PROV-HOOK/B15/unavailable-tiles: Until opt-in, both tiles show UNAVAILABLE with their reason** (plan 1277) -> **SIMPLIFY**
- Why: The DeepSeek part is gone, and Mistral's enable lock is already on main.
- Change: Only the Mistral tile shows UNAVAILABLE with its reason (portal B11/P17). There is no DeepSeek tile. No other work.
- Protection that remains: The enable refusal is in config (keys.py:492).
- Evidence: origin/main src/trader/config/keys.py:492.

**P9-PROV-HOOK/B16/risk-dry-run-port: Composition-root wiring of RiskGate.dry_run behind a new L0 RiskDryRun Protocol** (plan 1281) -> **SIMPLIFY**
- Why: P4 already gives an L0 port for this: trader_domain.risk_ports.RiskGate with dry_run and feasibility. The agent can use it without importing trader.risk. A second Protocol would duplicate it.
- Change: Wire P4's existing RiskGate (trader_domain/risk_ports.py) at the composition root and drop the new RiskDryRun Protocol. P10's 'RiskDryRun (B16)' dependency is met by that port.
- Protection that remains: The agent still never imports trader.risk. The dry run has no effects.
- Evidence: origin/main src/trader_domain/risk_ports.py:369-392 (RiskGate.evaluate/dry_run/recheck/feasibility); src/trader/risk/engine.py:1065 dry_run.

**P9-PROV-HOOK/B16/dry-run-ephemeral: dry_run on an EPHEMERAL virtual account gives a RISK_REF record** (plan 1289) -> **SIMPLIFY**
- Why: The ephemeral account was a workaround from before Phase 5. P4's dry_run already judges with no reservation or trace, and can pick its offline PAPER/SIMULATION guard. Once B17 sends PAPER decisions to evaluate, also dry-running the same decision would judge it twice.
- Change: Drop the ephemeral virtual-account builder. Use P4's dry_run on the current book state only when ai.book is not PAPER/LIVE (OBSERVE/PREDICT). When ai.book is PAPER, the evaluate verdict itself becomes the RISK_REF record. Keep the RISK_REF journal record.
- Protection that remains: The dry run has no reservation, consumes no id and changes no state (P4 tests). Every FINAL still gets a recorded risk verdict.
- Evidence: origin/main src/trader/risk/engine.py:1065-1074; tests/unit/risk/test_engine_evaluate.py:881, test_engine_rules.py:182, test_hardening_bypass.py:596.
- SKEPTIC CORRECTION (SIMPLIFY -> SIMPLIFY): I keep the simplification but fix one false claim. Dropping the ephemeral builder is right: P4 R12 already provides an offline native virtual book (admin/ctl/risk_wiring.py, 'explicit OFFLINE dry run, PAPER/SIMULATION only'), and engine.dry_run takes offline_guard (engine.py:1065-1074). Use that rather than 'the current book state', which does not exist in OBSERVE/PREDICT. The false claim is 'Every FINAL still gets a recorded risk verdict'. Under the draft, in PAPER a FINAL stopped earlier by the EV gate, quorum or drift never reaches evaluate, so it gets no verdict and no risk_feedback. Safer rule: a FINAL that reaches evaluate uses the evaluate verdict as its RISK_REF. Every other FINAL gets one effect-free dry_run, or records its gate code. This keeps the feedback loop without judging the same decision twice.

**P9-PROV-HOOK/B16/fault-accounting: Dry-run REJECTED is not AI_FAULT; invalid FINAL outputs counted per provider and reported to P4 R8 from B17 on** (plan 1292) -> **SIMPLIFY**
- Why: Counting malformed answers per brain and feeding AI_FAULT is the Phase 5 AI-HEALTH producer (on PR216), and the P4 AI_FAULT trip is on main. Phase 9 should not build a second counter.
- Change: Keep the rule 'a risk REJECTED never counts as an AI fault' as one test. Reuse PR216's BrainJournalHealth for malformed counting. No separate Phase 9 counter.
- Protection that remains: Malformed answers count against that brain only. AI_FAULT trips and blocks entries. A risk verdict never trips AI_FAULT.
- Evidence: on branch claude/p5-path-merge (PR216), not merged: src/trader/agent/brain/health.py, src/trader_domain/ai_health.py; origin/main risk_state.py:94, :711, :720, :1113 (TripKind.AI_FAULT, malformed_streak).

**P9-PROV-HOOK/B16/tests: Tests: mapping goldens; metamorphic higher raw confidence never raises approved quantity; dry_run makes no reservation; no limit hash changes** (plan 1295-1299) -> **SIMPLIFY**
- Why: P4 already tests that dry_run makes no reservation. The limit-hash check fits as one assertion.
- Change: Keep the mapping goldens and the metamorphic confidence test (the AI cannot buy size with claimed confidence). Drop the dry_run no-reservation test and cite P4's. 'No limit hash change' becomes one assertion (limit_set_hash before == after) inside the B16 integration test.
- Protection that remains: Mapping correctness. The confidence-to-size monotonic guard. Limits untouched.
- Evidence: origin/main tests/unit/risk/test_engine_rules.py:182, test_engine_evaluate.py:881, test_hardening_bypass.py:596.
- SKEPTIC CORRECTION (SIMPLIFY -> SIMPLIFY): The P4 tests are real: test_engine_rules.py:182, test_engine_evaluate.py:881 and test_hardening_bypass.py:596. But they prove only that engine.dry_run leaves no reservation. They do not prove that B16's composition actually calls dry_run and not evaluate. That wiring mistake would reserve risk budget from a preview. Keep one assertion in the B16 integration test that no reservation exists after a brain dry run, next to the 'limit_set_hash unchanged' assertion. Keep the mapping goldens and the metamorphic confidence test.

**P9-PROV-HOOK/B16/mutations: Mutations: M74, 'intent carries a float price', 'dry run reserves'** (plan 1301) -> **SIMPLIFY**
- Why: The float-refusal and dry-run-reservation protections are Phase 4's and already have killing tests. Repeating them here duplicates an earlier phase.
- Change: Keep M74 (the learner writes risk.limits.* or promo.*), run once on x86. Drop 'intent carries a float price' (P4 TradeIntent refuses floats) and 'dry run reserves' (P4 tests); record them as evidence rows citing P4.
- Protection that remains: P4's validator and tests keep both protections. M74 still guards AI reach.
- Evidence: origin/main risk_intent.py:283-286; tests/unit/risk/test_intent_schema.py:153-190; test_engine_rules.py:182; PLAN.md:1393 (M74).

**P9-PROV-HOOK/B17/order-path: An ApprovedOrderIntent goes to the Phase 5 order manager and the internal paper book** (plan 1308) -> **SIMPLIFY**
- Why: Phase 5's intake, ExecEngine/OMS and PAPER venue are the only order path. A separate internal paper book would be a second engine, which the P12-P13 amendment rejected (PaperBroker is P5's PaperVenue/PaperMarket).
- Change: Send the brain's TradeIntent through P5's IntentIntake (execution/intake.py), then ExecEngine/OMS, then the PAPER venue. No brain-side paper book.
- Protection that remains: One OMS/financial Store/risk authority. A trade counts only after the durable commit.
- Evidence: origin/main src/trader/execution/intake.py; readme-answers PLAN-SIMPLIFY-P12-P16-APPROVED-20261126 ('Phase 13 builds no second paper engine').

**P9-PROV-HOOK/B17/ai-fault-r8: AI_FAULT feeds P4 R8** (plan 1310) -> **SIMPLIFY**
- Why: Duplicates Phase 5: the AI-HEALTH producer (malformed_ai_response, quorum-one) is P5 work on PR216, and the P4 AI_FAULT trip is on main. Nothing is lost.
- Change: Remove as Phase 9 work. Depend on PR216's merge. Phase 9 adds one integration assertion: a malformed FINAL from the ensemble reaches BrainJournalHealth and blocks entries.
- Protection that remains: The P4 AI_FAULT trip, G07/RK-81 and the PR216 producer.
- Evidence: on branch claude/p5-path-merge (PR216), not merged: agent/brain/health.py, trader_domain/ai_health.py, tests/unit/service/test_native_paper_ai_health.py; origin/main risk_state.py:94, :711, :720; settlement.py:320.
- SKEPTIC CORRECTION (REMOVE -> SIMPLIFY): REMOVE is too strong. AI health is on the KEEP list (AI-HEALTH-PRODUCER-20261121), and its producer exists only on PR216, not merged. The producer counts what the brain journal records, so the Phase 9 ensemble must journal FINAL-level malformed outcomes in the kind BrainJournalHealth reads, or they never reach AI_FAULT. Keep that small wiring duty plus the draft's one integration assertion: a malformed FINAL reaches BrainJournalHealth and entries stay blocked. Build no second counter, and record the PR216 merge as a dependency.

**P9-PROV-HOOK/B17/outage: Outage: no new position; open positions HOLD_PROTECTED; no invented decision** (plan 1311) -> **SIMPLIFY**
- Why: P4 and P5 already enforce this (AI_UNAVAILABLE blocks risk-increasing intents, HOLD_PROTECTED in config and Guard). Phase 9 should only prove it end to end.
- Change: No new outage mechanism. Phase 9 tests the AAL outage scenarios through the existing gates and pins the README Phase 9 keys aal_scenarios_pass = all and invented_decisions = 0.
- Protection that remains: No entry without a healthy external brain. Protection keeps running. Never an invented decision.
- Evidence: origin/main risk_codes.py:94; config/keys.py:536-542 (ai_outage.position_policy HOLD_PROTECTED); execution/guard.py:10, :80; docs/README.md phase row 9.

**P9-PROV-HOOK/B17/journal-ingest: The P5 migration ingests the brain journal idempotently (and verifies its chain on ingest)** (plan 1313) -> **SIMPLIFY**
- Why: Core's brain journal is already durable (fsync before publication) and hash-linked, and core.db carries decision_id. Bulk-copying it into new core.db tables, and re-verifying the chain while doing so, duplicates storage and replays history.
- Change: No bulk ingest or migration. The audit join and P4 R11's decision-existence check read the brain journal by decision_id. To settle: if R11 or the audit join measurably needs a core.db index, add only a minimal decision-id row written at decision time, not a replay.
- Protection that remains: The decision is durable before its intent. The decision_id is validated on every AI intent. The decision-to-money audit join (BR-REF-20261026-7) stays.
- Evidence: origin/main src/trader/agent/brain/journal.py (durable, fsync, hash-linked); store/migrations/0001_core.sql (no AI tables); risk_intent.py:682 ('Whether the decision exists is checked by Core before the engine (plan task R11)').

**P9-PROV-HOOK/B17/tests: Tests: end-to-end replay forecast to paper fill; idempotency; outage; manual lock; AI_FAULT trip** (plan 1316) -> **SIMPLIFY**
- Why: Idempotency, the manual lock and the AI_FAULT trip are already tested in P4/P5. Repeating whole campaigns duplicates earlier phases.
- Change: Keep ONE end-to-end replay: forecast, discussion, decision, intent_of, intake, RiskEngine.evaluate, PAPER fill through the real P5 components, run natively in the final train. Add one brain-path assertion each for a repeated decision, a manual-locked symbol, a malformed FINAL and an outage. Cite the P4/P5 tests for the rest.
- Protection that remains: The full path is proven once on the real components. Each protection keeps a killing test.
- Evidence: origin/main tests/unit/execution/test_intake.py; tests/unit/risk/*; AMENDMENT SIMPLIFY-P17-P20-20261126 standing changes.

**P9-PROV-HOOK/V-B: Verifier: strict gate twice; arm64; container; all mutations re-run; scope scan; report matches code (after B12, after B15, after B17)** (plan 1325-1330) -> **SIMPLIFY**
- Why: Running the gate twice, emulated arm64/container legs and re-running every mutant are over-heavy (standing changes of AMENDMENT SIMPLIFY-P17-P20). The 'after B12' run belongs to P7/P8 (P7-S4/S5). The 'after B15' run goes with Mistral staying out.
- Change: Keep one Phase 9 verifier, after B17: ONE x86 whole gate (full leg B plus the leg-A subset) and ONE native router A/B run on the same frozen commit through --target, with no emulation. Rerun only mutants whose subject or killing test changed. Keep the scope scan (no exchange write in brain code, exactly the named grant rows, no secret/credential path/transcript) and the report-matches-code check. Drop the 'after B15' instance.
- Protection that remains: Whole gate, native router run, scope and secret scan, and mutation kills, each once on the exact head.
- Evidence: AMENDMENT SIMPLIFY-P17-P20-20261126 (.cache/p17-design/PLAN.md:2130, CROSS/VX :2240); APPROVED P7 PLAN REVISION P7-S4/S5 (PLAN.md:1887); readme-answers ROUTER-AND-LAPTOP-TOGETHER-20261121.

### Unchanged or already delivered

| Item | Verdict | Note |
|---|---|---|
| P9-PROV-HOOK/B13/spec-rows: Spec rows in brain_specs.py | ALREADY_DONE | origin/main src/trader_domain/brain_specs.py CODEX_SPEC:684, GROK_SPEC:812, SPECS:879-886 (Claude, agy, Codex, Grok only); no COPILOT_SPEC on main or on any p8/kimi/copilot branch. |
| P9-PROV-HOOK/B13/parsers: Parsers and classifier strings in brain_cli.py | ALREADY_DONE | origin/main src/trader_domain/brain_cli.py parse_codex_stream:770 (lockdown surface :679-703), parse_grok_envelope:863. |
| P9-PROV-HOOK/B13/prep-modules: trader_harness/providers/<id> prep modules (COPILOT_HOME, GROK_MEMORY=0, CODEX_HOME, max_p | ALREADY_DONE | origin/main src/trader_harness/providers/chatgpt/prep.py, providers/grok/prep.py; src/trader/config/brain_keys.py:94 PARALLEL_KEYS budget.<p>.max_parallel range 1..1; agent/brain/settings.py:64. |
| P9-PROV-HOOK/B13/fixtures: Fixtures (CAPTURED S01, S02, S10/S11 required) | KEEP | Checking parsers against real captures of our pinned CLIs is real validation of external data (AMENDMENT EXTERNAL-COMPONENTS P6-9: 'capture on OUR pinned CLIs before accepting a parser fixture'). |
| P9-PROV-HOOK/B13/never-true: Remove the provider's _never_true in keys.py | ALREADY_DONE | origin/main src/trader/config/keys.py:479-493 (CODEX_CLI None, GROK_CLI None, COPILOT_CLI _never_true(_ADAPTER_IN_B13)). |
| P9-PROV-HOOK/B13/early-brain-packages: An EARLY_BRAIN_PACKAGES row | KEEP | A one-line image-role package row, and cheap. Not on main yet. It belongs to the B10/B12 image role, which P7-S4 revised. |
| P9-PROV-HOOK/B13/scope-url: SCOPE-URL row for auth.openai.com if it appears as a literal | KEEP | The scope scanner's provider-host rule is a real outbound-URL control. The row exists only if the literal appears. |
| P9-PROV-HOOK/B13/codex-note: Codex: LOCKDOWN on tool items; SANDBOX_UNAVAILABLE disables; musl segfault settled by O2 | ALREADY_DONE | origin/main brain_cli.py:679-703; brain_wire.py:183,232 (SANDBOX_UNAVAILABLE -> DISABLE); trader_harness/supervisor/runner.py:253; brain_specs.py:745. |
| P9-PROV-HOOK/B13/copilot-note: Copilot: EXTRACT mode; Free never FINAL; default cadence 7200 s | KEEP | These rules protect decision quality and quota, and are mostly in place: EXTRACT schema mode exists, Free/unknown plan is never FINAL, and the Copilot budget caps and min_gap are registered. |
| P9-PROV-HOOK/B14/kimi-spec-deny: Kimi: spec, EXTRACT mode, the 15 deny rules asserted by its prep module before each call | KEEP | The deny rules sit in an external CLI's config, which the CLI process itself (a prompt-injection target) or an update could change. Checking them is real tool-lockdown protection against an outside process, not self-distrust, and it is cheap. |
| P9-PROV-HOOK/B14/kimi-lockdown: Kimi: any tool event is LOCKDOWN | KEEP | This is the tool-lockdown backstop at runtime, a real protection. |
| P9-PROV-HOOK/B14/local-ollama-module: Local: providers/local/ollama.py over httpx2 to 127.0.0.1:11434; URL literal exempt | KEEP | This is the only loopback bridge to the local model. The work is needed but sits in Phase 8. |
| P9-PROV-HOOK/B14/local-grant: Grant row SCOPE-NET; import-linter fallback move to supervisor/local_http.py | KEEP | There is exactly one grant row, and it already says to measure first: run import-linter, move only if it reports, no second row. |
| P9-PROV-HOOK/B14/local-service: Ollama server as brain-role supervisor service ai-local; model on /data/ollama/models; one | KEEP | The resource caps protect router performance and memory on a home router, which LEGENDARY-HOME-ROUTER-20261120 makes a first-class requirement. |
| P9-PROV-HOOK/B14/local-roles-cap: Local cadence 3600 s; roles LOCAL_ROLES; weight cap 0.15 | KEEP | SKEPTIC CORRECTION (OBSOLETE -> KEEP): The item is still correct and is partly built on main: LOCAL_ROLES = {FORECASTER, SCREENER} (brain_catalog.py:91), refused outside those roles at brain_ensemble.py:749/:794/:1097 (mutant M43), and the 0.15 cap (brain_weights.py:96). The cadence 3600 s is still  |
| P9-PROV-HOOK/B14/local-br6: BR6 memory set only after llama-bench / Ollama tokens-per-second measured (O3) | KEEP | Measure before fixing a number (NO GUESSING). This protects router memory. |
| P9-PROV-HOOK/B15/mistral: Conditional Mistral (vibe_cli) | KEEP | SKEPTIC CORRECTION (NEEDS_USER -> KEEP): The answer is already recorded, so asking again breaks golden rule 8 and lesson 66. The brain defaults row (2026-10-15, line 205) says 'Mistral and DeepSeek unavailable until he opts in'. 'No API keys for AI' is line 143. P9-SEATS-DEFERRED-20261113 (line 2043 |
| P9-PROV-HOOK/B16/intent-mapping-module: intent.py: intent_of(DecisionV1, pack, ids) -> TradeIntent, pure, using P4's L0 TradeInten | KEEP | This decision-to-TradeIntent constructor is not built anywhere. P10 depends on it (p10 PLAN: OP9 needs B16, PLN-5 lists B16 as a TradeIntent constructor) and so does B17. |
| P9-PROV-HOOK/B16/ntc-enum: BrainReason.ntc_name swapped to P4's NTC enum | KEEP | A small type-safety change. P4's RiskCode.AI_UNAVAILABLE and MALFORMED_AI_RESPONSE exist, and brain_wire returns matching strings. |
| P9-PROV-HOOK/B16/mapping-rules: Mapping per the quant table: core fills ids; raw_confidence = probability_pct/100 Decimal; | KEEP | Honest costs and exact numbers are on the baseline KEEP list, and the AI's stated RR/EV are never trusted. |
| P9-PROV-HOOK/B16/risk-feedback: The next pack carries risk_feedback in HA-02's fixed wording | KEEP | Cheap, and part of how the brains learn from risk refusals. Fixed wording means no free text from risk reaches the prompt. |
| P9-PROV-HOOK/B16/ai-reach-never: AI reach to risk.limits stays NEVER (P4 D-02, D-23) | ALREADY_DONE | origin/main src/trader/config/registry.py:239-244 (risk.limits. NEVER, human_rows_only), :285 (ai., ai_outage., ensemble., debate. H NEVER). |
| P9-PROV-HOOK/B16/ha04-mconf: Proposed HA-04 factor m_conf = clamp((p_cal - p_be)/0.10, 0, 1), downward only, owned by P | KEEP | SKEPTIC CORRECTION (NEEDS_USER -> KEEP): It is not a question for him now. The factor is downward-only, so it can never raise risk. P4's sizing already reserves a slot for such factors (risk_sizing.py: 'downward-only factors of D-08 (hand-off HA-04) ... none of them has a producer'). It cannot be bu |
| P9-PROV-HOOK/B17/ai-book: ai.book = PAPER (HUMAN) | KEEP | The user chooses which book the AI trades. Not registered yet. The namespace already forces HUMAN-only. |
| P9-PROV-HOOK/B17/entry-gates: Every CHECKED ENTER decision passes, in order: EV gate (ai.ev_min_r 0.10), quorum (FINAL + | KEEP | Honest costs (EV net of fees), the M§16 consensus decided as Q10, and no trade on stale analysis. decide_quorum and risk_veto are already on main, and the one-brain case is allowed (one provider may fill all seats), matching AI-HEALTH-QUORUM-ONE. |
| P9-PROV-HOOK/B17/idempotent-ids: Every order carries decision_id; trade_intent_id deterministic (ti_ + SHA-256); a repeated | ALREADY_DONE | origin/main risk_intent.py:101-103, :654-656, :761-762; execution/intake.py:77-79, :98-102. |
| P9-PROV-HOOK/B17/manual-lock: A symbol with a manual position or order is locked for the AI | ALREADY_DONE | origin/main src/trader/execution/intake.py:148-183; tests/unit/execution/test_intake.py:310, :335. |
| P9-PROV-HOOK/B17/not-balance: The paper book is never displayed as his balance (Amendment 4) | KEEP | The user's display rule. PREDICT/PAPER provenance must not be shown as real money. |
| P9-PROV-HOOK/B18/live-refusal: ai.book = LIVE refused until the software live lock and the M§77 LiveAuthorization bound t | ALREADY_DONE | origin/main src/trader_domain/risk_inputs.py:1969-2027; src/trader/adapters/base/license.py:16, :71; src/trader/sys/control/authority.py:194; PLAN.md:1393 (M79). |
| P9-PROV-HOOK/B18/q11-calibrated-final: LIVE also needs FINAL calibration CALIBRATED (n_eff >= 150), else NO_TRADE BRAIN_UNCALIBRA | KEEP | The user took this default (Q11) on 2026-10-15: 'LIVE also needs a calibrated FINAL (a strategy rule he may change)'. It stops an uncalibrated decider from trading real money. |
| P9-PROV-HOOK/B16/precondition: B16 start condition: after P4 R14 and the core service wiring of RiskEngine | KEEP | Added by the skeptic (missed by the draft). |

### Open questions raised by the reader (settled by the approval note or left to the phase owner)

- B15 Mistral (vibe_cli): Mistral was never approved and its CLI stores an auto-generated API key. Recommended default: keep it out, so Phase 9 closes without it and its tile stays UNAVAILABLE.
- B16 HA-04 confidence factor m_conf: recommended default is not to build it now. Reconsider only after FINAL calibration reaches CALIBRATED (n_eff >= 150); until then no confidence factor enters sizing (P4 is closed).
- Local model, Qwen plus Llama (P8-CODEX-COPILOT-LLAMA-20261112, 'both'): the p09 r5d control measured a blocker. The route table holds one FORECASTER model per provider and request_id has no model field, so two local models in one cycle share one request id. Recommended default: install both but run one local model per role or cycle (no request-id change, lighter on the router). Only add same-cycle support if he wants both voting in the same cycle, and only after he picks the Llama file and its memory is measured.
- Not a question, a dependency: Kimi needs his renewed subscription (KIMI-ENDED-20261109). Every provider sign-in happens in the one P7/P8 acceptance session (SIGNIN-AT-P7-P8-ACCEPTANCE-20261113), and Phase 9 cannot close until Codex, Grok, Copilot, Kimi and the local model are actually running (2026-10-29 item 3).

## Standing laws, hardening round, cost, hand-off, questions, unverified items, account-route recheck (plan lines 506-570, 1334-1831)

This part covers the cross-cutting rules of the brain plan as they bind Phase 9: the B3/B4/B7/B8/B9 tasks and the wiring of every provider from the B13/B14 waves (2026-10-29 item 3). It contains the section 6 standing laws, the HB1-HB5 hardening round with the M01-M84 mutation list, the section 9 runtime and quota estimates, the section 10 hand-off to Phase 5, questions Q1-Q15, the section 12 unverified list, the 2026-10-21 account-route recheck and the B7 qualification note. Almost every law and every mutation guards a real risk that stays on the KEEP list: validation of external AI/CLI output, secrets, no rate-limit evasion, determinism and no look-ahead, the AI authority boundary, fail-closed ABSTAIN/NO_DECISION handling and AI health. None of them is an in-process self-tamper fence. The simplification is in how they are run. Each Phase 9 task gets the pre-gate plus its import-graph focused legs. Phase 9's final train gets ONE x86 whole gate plus ONE native router A/B run through --target. There are no arm64-emulation or container legs, each mutant runs once on x86 and reruns only under lesson 46, and HB1-HB4 move into their owning tasks (map each case to an existing test, add only the missing ones, one independent reviewer); HB4 merges into Phase 9's AAL outage scenarios. Every Q1-Q15 is already answered (readme row 'Brain plan and its defaults' plus later decisions), many section 12 items are settled by the 2026-10-23 verification, and the lane work on origin/claude/p09-lane and PR31 is requalified rather than rewritten. AMENDMENTS 1-6, the VERIFICATION and the 2026-10-26 sections inside the line range serve here only as evidence; they get no verdicts in this part.

Final verdicts: ALREADY_DONE 11, KEEP 54, OBSOLETE 8, SIMPLIFY 16

### Items that change the plan (approved)

**P9-CROSS/S6-GATE-WHOLE: Every brain task leaves `linux_gate.py gate --label B<n>` GREEN, ledger-exact** (plan 509) -> **SIMPLIFY**
- Why: A whole gate per brain task replays unchanged checks (golden rule 8, ONE-FINAL-TRAIN-20261109). The ledger clause is moot: origin/main has no scripts/linux_ledger.json. The P7 revision already did the same for Phase 7 (P7-S5).
- Change: For each Phase 9 task: the mandatory pre-gate, then the import-graph focused legs it prints (full leg B; the leg-A subset only where encoding or file I/O is touched; tests/architecture; tests/hardening when named), each with a source receipt. Phase 9 branches reach main only through the Phase 9 train carrier, which gets ONE serial x86 whole gate plus ONE native router A/B run on the phase's assigned test target (--target, named in HANDOFF), both on the same frozen commit (ROUTER-AND-LAPTOP-TOGETHER-20261121). A RED is requalified only under FINAL-TRAIN-DELTA. Drop 'ledger-exact'.
- Protection that remains: Static tools run on every change, every affected test runs per change, and the full suite runs on x86 and on router hardware before any merge. A focused leg never qualifies a merge.
- Evidence: git ls-tree origin/main scripts/ shows no linux_ledger.json; .cache/p17-design/SIMPLIFY-PROPOSAL-20261126.md CROSS/GATE-PER-TASK (SIMPLIFY) and CROSS/GATE-A-LEGS (ALREADY_DONE); brain PLAN:1887 P7-S5; readme LEGENDARY-HOME-ROUTER-20261120 (1).

**P9-CROSS/S6-GATE-ARM64-CONTAINER: Add arm64 for B6, B7, B10 and container for B10, B12** (plan 510) -> **SIMPLIFY**
- Why: The container leg is banned emulation, and main has no container subcommand. The arm64 command now runs natively on the router. Of the tasks named here, only B7 binds Phase 9; B6/B10/B12 are Phase 7 work, and P7-S4 already replaced the B12 ARM emulation.
- Change: For Phase 9 (B7 only): no separate arm64 leg per task. The arm64 spot check (`linux_gate.py arm64 --target <t>`) and router-pytest run natively inside the Phase 9 final-train router run. For Phase 9, delete 'container for B10 and B12'. An image change follows the P7 rule (x86 scripts/container_checks.py, then a native trial on a router test container).
- Protection that remains: B7 link/budget/journal code is still tested on real arm64 hardware. Image hashes and the real image trial stay with Phase 7.
- Evidence: origin/main scripts/linux_gate.py subcommands l.5767-5811 (none called container), l.5784 arm64 'natively on the router', --target l.5799-5805; readme 2026-10-29 'Tests on the router itself, never emulated'; P17 proposal CROSS/GATE-C-CONTAINER (OBSOLETE) and CROSS/GATE-B-ARM64 (KEEP); brain PLAN:1887 P7-S4.
- SKEPTIC CORRECTION (SIMPLIFY -> SIMPLIFY): The container part is right: no container subcommand exists on main (linux_gate.py l.5767-5811) and emulation is banned. The arm64 part is wrong: the draft moves B7's arm64 leg into the final train only, which cuts a check the approved revisions keep. P17 CROSS/GATE-B-ARM64 was corrected to KEEP (SIMPLIFY-PROPOSAL l.953), and P18/P18-GATES, P19/P19-GATE and P20/P20-GATES keep per-task native router legs for sockets, timing and store tasks. B7 has exactly those checks: real SO_PEERCRED peer refusals, a SIGTERM in mid-write and fsync journal recovery (PLAN:991-1000; acceptance GATE (a)+(b)). B8 also lists GATE (b) (PLAN:1055). Safer form: drop 'container for B10/B12' (an image change uses x86 scripts/container_checks.py plus a native trial, owned by B10/P7). Keep a per-task native `linux_gate.py arm64 --target <Phase 9 target>` or router-pytest leg for the router-specific tests of B7 and B8, next to the final-train router run.

**P9-CROSS/S6-GIT: No git writes; the lead commits only when asked; never revert, stash, reset or clean** (plan 515) -> **OBSOLETE**
- Why: The PR workflow replaced 'no git writes' (readme 2026-10-24 automatic merge of verified PRs; AGENTS section 4). P17 marked the same law OBSOLETE.
- Change: Replace with: work goes to a task branch and PR and merges only through the train, with exact-head verification. Never force-push, rebase or reset a shared branch, and never stash or clean another owner's work. Stage explicit paths (lesson 76).
- Protection that remains: Review, exact-head merge and no loss of shared history.
- Evidence: P17 proposal CROSS/LAW-10 (OBSOLETE); AGENTS section 4 'Pull requests'.

**P9-CROSS/S6-MUTATIONS: Host mutation driver mutate.py (back up, replace, run leg B, restore, hash check); one handoff line per mutation; survivors fix the tests** (plan 553-556) -> **SIMPLIFY**
- Why: Re-running every mutant and re-gating after each one adds no protection (SPEEDUP-13 #4). HANDOFF now holds only the current state (LEGENDARY-HOME-ROUTER (2)).
- Change: Each mutant runs once on the x86 leg B. The restore is checked by clean-tree identity (lock-free git status and tree hash), never by a gate rerun. A mutant reruns only when its subject, killing test, import-graph affected set or refusal path has changed (lesson 46). Results go as rows in the Phase 9 evidence report's mutation map, not as HANDOFF lines. 'A survivor means the tests get fixed' stays.
- Protection that remains: Every mutant must still turn its test RED, and a new guard that makes a mutant equivalent is still caught.
- Evidence: P17 proposal CROSS/GATE-MUTATION (SIMPLIFY with skeptic correction); .cache/p10-design/PLAN.md row P11/OP15-MUT; r3d report section 5 mutation map.

**P9-CROSS/S7-STAGES: Stages A/B/B+/C/D (after port V, after Phase 4, after Phase 5, then LIVE)** (plan 562-569) -> **OBSOLETE**
- Why: Order now follows the README phase rows: Phase 7 Claude, Phase 8 Gemini/local/Grok/Kimi/Codex/Copilot (P8-CODEX-COPILOT-LLAMA-20261112), Phase 9 routing and ensemble. PHASE56-FIRST-STOP7-20-THREE-TEST-CONTAINERS-20261117 pauses Phases 7-20 until 5 and 6 close; P9-CONTINUATION-20261117 resumes Phase 9 afterwards.
- Change: Replace the stage labels with phase ownership. Keep only the real dependencies: B16 needs the P4 RiskEngine core wiring, B17 needs Phase 5, B18 is LIVE.
- Protection that remains: The phase order and real dependencies stay.
- Evidence: origin/main docs/README.md phase rows 6-9; readme 2026-11-17 'Stop phases 7 through 20', P9-CONTINUATION-20261117, P8-CODEX-COPILOT-LLAMA-20261112.

**P9-CROSS/S8-HEADER: Hardening round as a separate round after B11, before B12** (plan 1334) -> **SIMPLIFY**
- Why: B12 is the Phase 7/8 router acceptance, while the HB2-HB5 cases mostly test Phase 9 code (discussion, ensemble, budget storms, AAL). A separate round duplicates task tests. P17 HX-ROUND took the same shape.
- Change: No separate round. Each HB case lives in its owning task: HB1 with every task that adds a sink; HB2/HB3 in B2/B8/B9; HB4 in B7 plus Phase 9 AAL. Before Phase 9 closes, ONE independent reviewer who built none of it maps each HB case to an existing test and attacks only the uncovered ones. The finder fixes each finding with a causal test and one mutant (readme 2026-11-05 'Fix the defects the hardening finds').
- Protection that remains: The same threat areas, an independent reviewer, and a reproduction test for every finding.
- Evidence: P17 proposal CROSS/HX-ROUND (SIMPLIFY); AGENTS 'Lean agent use'; PLAN:1200.

**P9-CROSS/HB1: Secret isolation: re-run T-S1..T-S8 and C8-C14, canaries through every path, no vault wrapper, SCOPE-PROVCRED/SCOPE-ENV empty** (plan 1336-1342) -> **SIMPLIFY**
- Why: Secrets are KEEP. 'Re-run' of checks already GREEN in Phase 7/8 without a changed input repeats work. C8-C14 are B10 container checks, which are no longer run under emulation.
- Change: For Phase 9: plant the canaries (tvk1, 64-char Binance-shaped string, PEM, base64, hex, fake e-mail and OAuth code) only into the sinks Phase 9 adds: discussion material and peer text in prompts, DECISION/CANDIDATE/ProvPerf journal records, read views (portal JSON/SSE), DEBUG logs. Assert they appear nowhere. Reuse the T-S1..T-S8 and C8-C14 evidence of Phases 7/8 and rerun only where a sink changed. The /proc cmdline and 'no vault wrapper' checks stay with B10's native image trial. Use the existing scope rows instead of SCOPE-PROVCRED/SCOPE-ENV.
- Protection that remains: No secret in any Phase 9 prompt, record, log or portal payload. The SECRET_IN_PROMPT refusal and M58/M59 stay.
- Evidence: origin/main src/trader/agent/brain/runtime.py:1996-1998 (SECRET_IN_PROMPT, PROMPT_REFUSED); scripts/container_checks.py on origin/main; r3d report l.188 (T-S8 partial).
- SKEPTIC CORRECTION (SIMPLIFY -> SIMPLIFY): Secrets stay KEEP, but the draft's evidence is wrong in two ways. (1) T-S8 ('no secret-named value in the prompt even in a poisoned config') is a B8 test, so it is Phase 9's own (PLAN:1049), not reusable Phase 7/8 evidence. It is only PARTIAL: the r3d report says a Core-guard BrainRuntime test asserting PROMPT_REFUSED, SECRET_IN_PROMPT and no dispatch is missing. T-S1..T-S7 are B6 (PLAN:924-930), still-open P7/P8 obligations (P7-S5) with no recorded GREEN to reuse yet. (2) The draft mixes up canary SOURCES and SINKS. Safer form: plant the canaries in the sources Phase 9 code reads: config values, exception texts, account labels, the parent env, peer and advisor text, knowledge cards and SelfReview validator messages. Then assert they appear in no Phase 9 sink: prompts, DECISION/CANDIDATE/ProvPerf/AAL records, portal JSON and SSE read views, DEBUG logs. Complete T-S8 with the missing Core-guard test. Reuse T-S1..T-S7 and C8-C14 only once P7/P8/B10 record them, and rerun one only if a Phase 9 change touches its subject. /proc cmdline and 'no vault wrapper' stay with B10's native image trial.

**P9-CROSS/HB2: Prompt injection from market text and peer text (corpus, insertion points, decisions invariant to free text)** (plan 1344-1352) -> **SIMPLIFY**
- Why: External AI and market text is untrusted input, so this is real external validation and stays. Several cases already exist on main and on the lane; a second corpus run would duplicate them.
- Change: Keep ONE shared injection corpus fixture (bidi, zero-width, fake JSON, tool requests, long strings, fence breaks) and reuse it in the existing tests: symbol regex and pack field pin (B2), FREE_TEXT_FIELDS invariance (test_outputs), peer theses and critiques quoted, capped and stripped (B9 lane tests). Add only the missing insertion points. The Phase 10 news hook stays a pointer to the P10 plan.
- Protection that remains: Free text can never change a decision field or trigger a tool, and the output schema always applies.
- Evidence: origin/main tests/unit/brain/test_outputs.py:972,1026 (FREE_TEXT_FIELDS), test_pack.py:612 (zero-width case); lane test_debate.py mutant 'free text reaches the decision' and test_advisor_critiques.py per r3d report l.260 (on branch origin/claude/p09-lane, not merged).

**P9-CROSS/HB3: ABSTAIN and NO_DECISION integrity: fuzz S01-S26 x roles x rounds** (plan 1354-1361) -> **SIMPLIFY**
- Why: Fail closed is KEEP. The S x role x round cartesian fuzz is heavy: the parse outcome depends on the CLI output and the provider, while role and round only pick the schema and the downstream counting.
- Change: S01-S26 run once per provider spec at the parser boundary (the Phase 7/8 corpus is reused). Add ONE Phase 9 property over role x round, in the existing test_output_properties.py or test_ensemble_properties.py: every non-parsed outcome is ABSTAIN with a reason, never a stance; at most one repair; no answer reused across packs; LATE and STALE are ignored; NO_DECISION is never recorded as the AI's NO_TRADE.
- Protection that remains: The same invariants for every role and round, without the combinatorial run cost.
- Evidence: origin/main tests/unit/brain/test_output_properties.py, test_ensemble_properties.py; lane commit 46d0db0a65 'a round-2 ABSTAIN keeps the counted answer' (on branch origin/claude/p09-lane, not merged).

**P9-CROSS/HB4: Quota and sign-in failure storms over a 24 h ManualClock (spawns, journal growth, no switch, no tight loop, market data unaffected, brain-only restart, portal states)** (plan 1363-1376) -> **SIMPLIFY**
- Why: No rate-limit evasion, quota budgets, router CPU and market-data isolation are real protections. The ManualClock simulation is cheap. It overlaps Phase 9's own exit test 'AAL outage scenarios' and B11's tile mapping.
- Change: Merge HB4 into Phase 9's AAL outage scenario suite as ONE ManualClock module over CallBudget, ProviderBook and AAL: the four storms (all QUOTA with no reset, all SIGN_IN_NEEDED, all CLI_ERROR, flapping). Keep every listed assert except the portal one. Add: ai_available is false and there is no decision under AI_NONE, and a local-only state does not count. For 'portal shows each state', cite B11's ProviderBook-to-tile mapping test instead of asserting it again.
- Protection that remains: No account switch on QUOTA, bounded spawns and journal growth, no tight loop, market data and core.sock unaffected, brain-only restart, and entries blocked when no brain is healthy.
- Evidence: origin/main src/trader/agent/brain/accounts.py:1-49 (C13); AAL commits b5ac60e503 and 55fc55e543 (on branch origin/claude/p09-lane, not merged); r3d report l.146 'AAL outage scenarios MISSING'.

**P9-CROSS/HB5: Mutation testing: the full list M01-M84 run twice in container runs** (plan 1378-1381) -> **SIMPLIFY**
- Why: Running twice and in container runs is replayed and emulated work (SPEEDUP-13 #4). The Phase 7/8 mutants already have, or will get, their own recorded kills.
- Change: Phase 9 runs its own subset once on x86: M30, M32-M34, M38-M57, the B8/B9 extras and the mutants of the provider wiring for each B13/B14 provider. Execute first the mutants that are NAMED but not yet EXECUTED (M34, M39, M41, M44 per the r3d map). Reuse the recorded kills of M01-M29, M35-M37 and M58-M73, rerunning one only under lesson 46. M82-M84 belong to B10 (x86 synthetic image controls). Survivors are fixed in the tests.
- Protection that remains: Every Phase 9 mutant must be killed, and old kills are revalidated whenever their refusal path changes.
- Evidence: r3d report section 5 (HB5 'never run so far'; NAMED vs EXECUTED rows l.250-260) on origin/claude/p09-phase-evidence-r3d, not merged; P17 proposal CROSS/GATE-MUTATION.
- SKEPTIC CORRECTION (SIMPLIFY -> SIMPLIFY): Running once on x86 instead of twice in containers is right, but the draft's subset and reuse claims do not hold. The r3d report on origin/claude/p09-phase-evidence-r3d (not merged) says every row is UNRUN-PENDING-LINUX and HB5 has 'never run so far'. So the lane's 'EXECUTED' mutants (M38, M40, M42, M43, M45-M47, M50, M54, M56, M57) have no Linux receipt to reuse. Besides M34/M39/M41/M44, M48, M49, M51 and M55 are only NAMED, and M59 has NO test (MISSING). B7's own subset M62, M69-M71, M75 and M78 (PLAN:998) is left out although the draft counts B7 as Phase 9, and M69-M71 have no named test on main. Correct form: Phase 9 runs once on Linux x86 every mutant of its tasks: B3 M48-M57, B4 M34/M38-M45, B7 M30/M32/M33/M62/M69-M71/M75/M78, B8 M45/M46/M48-M51/M59 plus its two extras, B9 M40-M43/M46/M47 plus its two extras, and the wiring mutants of each B13/B14 provider. Write the missing M59 killing test first. Reuse only kills recorded with a Linux receipt, and rerun under lesson 46. M01-M29, M31, M35-M37 and M60-M68 stay P7/P8 obligations; M82-M84 belong to B10.

**P9-CROSS/MUT-CONTAINER: M82-M84 container mutations (vault key env, ai homes 0755, writable /data/bin)** (plan 1393) -> **SIMPLIFY**
- Why: The protection is real (OS isolation), but 'container runs' would be emulation. This is B10 (Phase 7), not Phase 9.
- Change: Run them as x86 synthetic image controls (scripts/container_checks.py) plus the native image trial, owned by B10. Phase 9 has no container mutants.
- Protection that remains: Isolation of the brain role and the AI homes is still mutation-proven.
- Evidence: origin/main scripts/container_checks.py, tests/unit/deploy/test_container_checks.py; P17 proposal CROSS/GATE-C-CONTAINER.

**P9-CROSS/S9-GATE-COST: Gate cost estimates (4 property files x 3 seeded runs, ~200 fake-CLI spawns, container checks, 84 mutations run twice)** (plan 1397-1402) -> **SIMPLIFY**
- Why: The cost model assumes a whole gate per task (baseline L5 run-0002, an 833 s leg), container checks and double mutation runs, all replaced since.
- Change: Replace with: per-task focused legs, then ONE x86 whole gate plus ONE router A/B run in the final train. Properties run once per leg at the dev profile. The thorough profile runs once at the phase verifier, only if the property subject changed since the recorded pass. Mutants run once (HB5). No container checks in Phase 9.
- Protection that remains: Same test and mutation coverage at lower cost.
- Evidence: P17 proposal CROSS/VX; .cache/p10-design/PLAN.md row P11/OP18-THOROUGH.

**P9-CROSS/H10-1: Ingest the brain journal record kinds into the P5 audit and AI tables, idempotent by record_hash, chain verified on ingest** (plan 1439) -> **SIMPLIFY**
- Why: Idempotent ingest and on-disk verification are durability protections. Verifying the whole chain on every ingest replays history.
- Change: Keep idempotent ingest by record_hash. Verify the chain incrementally from the last verified CHECKPOINT/DAY_ANCHOR, and do not re-verify records the same writer just appended in the same job. This is B17/P5 work, not Phase 9. Settle whether P5 took it before B17 starts.
- Protection that remains: No duplicate rows, and on-disk corruption is still detected.
- Evidence: git grep finds no brain ingest under origin/main src/trader/store; simplification-baseline 'checkpoints instead of whole-history replays'; P5-REMAINING-BEFORE-ANY-PHASE-20261126.

**P9-CROSS/H10-8: Hot files: P5 should run after B12, or the lead serialises them** (plan 1446) -> **OBSOLETE**
- Why: P5 is closing before B12. Shared files are governed by the PARALLEL WORK LAW (one writer per file, trains) and the 5/6-first stop order.
- Change: Replace with: one writer per file; brain hot files change only on a branch merged after the current owner's train.
- Protection that remains: No concurrent edits to scope.py, test_tripwires, the pyproject contracts or the Store.
- Evidence: AGENTS PARALLEL WORK LAW 1-3; readme PHASE56-FIRST-STOP7-20-THREE-TEST-CONTAINERS-20261117.

**P9-CROSS/Q2: Which Claude plan and account holds the brain; the same account as development?** (plan 1455) -> **OBSOLETE**
- Why: Overtaken by one dedicated account per provider.
- Change: Close: the user's dedicated vendor account per provider; C13 switch rules unchanged.
- Protection that remains: Account switching stays journaled and limited (C13).
- Evidence: readme 2026-10-24 'One dedicated account per provider'; P17 proposal CROSS/Q22 (ALREADY_DONE).

**P9-CROSS/Q5: Mistral and DeepSeek UNAVAILABLE until opt-in** (plan 1458) -> **OBSOLETE**
- Why: DeepSeek was removed completely, and Mistral stays out (never approved).
- Change: Close: no Mistral and no DeepSeek; B15 cancelled for DeepSeek.
- Protection that remains: No API-key or paid provider.
- Evidence: brain PLAN:1737-1745 (DeepSeek removed 2026-10-23); readme P9-SEATS-DEFERRED-20261113 ('Mistral stays out').

**P9-CROSS/Q7: Memory: trader-vps 5/6 GiB, trader-brain 3/4 GiB (6/7 with local)** (plan 1460) -> **OBSOLETE**
- Why: The fixed numbers were replaced by native measurement.
- Change: Set memory-high and memory-max from the native measurement under the MX-2 rule.
- Protection that remains: Measured limits on the router.
- Evidence: .cache/p17-design/PLAN.md AMENDMENT SIMPLIFY-P17-P20 row P20/FN33-containers.

**P9-CROSS/U12-ROUTEROS: RouterOS 7.24.5 syntax items (envlists, DNS lists, connection-state, dns=, cpu-list, /container/shell)** (plan 1491) -> **SIMPLIFY**
- Why: D01-D05, D07 and X1 are verified, and the router now runs 7.25. Only cpu-list still needs inspect.
- Change: Close the verified items. Retarget the check to RouterOS 7.25. Keep the cheap /console/inspect step before each block. Not Phase 9.
- Protection that remains: Every RouterOS command is still syntax-checked before he runs it.
- Evidence: brain PLAN:1644-1650, 1687; AGENTS router list (RouterOS 7.25); P17 proposal CROSS/U10-ROS-SETTLED.

**P9-CROSS/U12-KERNEL-PAGE: Container kernel version and page size (Copilot ripgrep on 64 KiB pages)** (plan 1493) -> **SIMPLIFY**
- Why: The kernel is settled (D10: 5.6.3). Only the page size is still open (D11).
- Change: Close the kernel item; a single getconf PAGESIZE read in the container at the P8 Copilot capture.
- Protection that remains: Copilot is not enabled on a page size that breaks it.
- Evidence: brain PLAN:1653-1654.

**P9-CROSS/U12-TESTLAYOUT: Whether test_layout pins the trader_domain module list** (plan 1495) -> **OBSOLETE**
- Why: Answered by D34: it pins packages, not modules.
- Change: Close.
- Protection that remains: n/a
- Evidence: brain PLAN:1683.

**P9-CROSS/U12-BINANCE-CDN: Binance CDN address coverage of the DNS address list** (plan 1496) -> **SIMPLIFY**
- Why: Cannot be verified (D35 correction). The real control is in code.
- Change: Drop it as a verification item. Keep the deny list best-effort with at least the twelve names of the D35 correction (B10). Keep the static control 'no brain code has any Binance host'.
- Protection that remains: The brain cannot address Binance from code; the deny list stays as defence in depth.
- Evidence: brain PLAN:1699-1711.

**P9-CROSS/AR-DEEPSEEK: DeepSeek free-account-only route; install 0.2.1-rc.2** (plan 1600-1608) -> **OBSOLETE**
- Why: DeepSeek was removed completely on 2026-10-23.
- Change: Delete the paragraph and point to the 2026-10-23 amendment.
- Protection that remains: n/a
- Evidence: brain PLAN:1737-1745; readme '2026-10-23 — DeepSeek removed completely'.

**P9-CROSS/BR-REF-20261026: Specialists per brain and auditable judgment: BR-REF-20261026-1..7 plus the acceptance additions** (plan 1749-1821) -> **SIMPLIFY**
- Why: This is user-directed scope (readme 2026-10-26 'Specialists under each brain'), binding B4/B7/B8/B9. Keep the real protections: same-family children add no votes or n_eff; RISK veto not outvoted; no account rotation; UNKNOWN for missing evidence; finite WATCH; calibration matched to a prospective target; no winner-only selection; PREDICT never in PnL. Work identity is partly on main (src/trader_domain/brain_work.py). Cut the duplicates: the 'decision-to-money audit trail' and 'portal hierarchy' acceptance rows duplicate P5 E13 and P17 FN8/FN9/React, so they become evidence rows there, not Phase 9 acceptance. The '100 logical workers' check becomes one ManualClock property under max_parallel 1.
- Added by the skeptic (missed by the draft).

### Unchanged or already delivered

| Item | Verdict | Note |
|---|---|---|
| P9-CROSS/S6-GATE-VENV: A laptop .venv run never counts | KEEP | Real evidence discipline, extended later by NO-WINDOWS-TESTS-20261112. Costs nothing. |
| P9-CROSS/S6-GATE-STOP: linux_gate.py missing or exit 3: STOP, complete=false | KEEP | Cheap fail-closed rule. Without the ledger, it still stops a run that has no valid gate. |
| P9-CROSS/S6-SCRATCH: Scratch under .cache/brain-impl/<task>/ | KEEP | Cheap, and keeps scratch out of tracked files. |
| P9-CROSS/S6-NODOWNLOAD: No downloads, no new dependency, no version bump | KEEP | Supply chain is on the KEEP list. The Phase 9 external-component evaluations (TradingAgents, AI Hedge Fund, OpenMausBot for B4/B8/B9) are reference work on pinned upstream source, not new runtime dependencies. |
| P9-CROSS/S6-NOPROVIDER: No AI provider call, no sign-in, no key; tests use FAKE CLIs only | KEEP | Tests on fake CLIs with no keys stay. Phase 9 acceptance (first GOVERN cycle, every provider wired) needs real calls, which the user pre-approved for the acceptance cycle and the canaries (2026-10-29 item 4), after his portal sign-in session. |
| P9-CROSS/S6-EXCHANGE-RO: Read-only towards the exchange until B17; no signed endpoint; the brain imports nothing fr | KEEP | LIVE boundary plus the architecture contract on the AI authority surface (P17 LAW-9: these are real pins, not self-tamper). |
| P9-CROSS/S6-AUTHORITY: AI never reads or writes risk.limits.*, promo.*, universe.eligible.*, bench.*, GO LIVE, ST | KEEP | Money limits, LIVE only with the user's word, and the learning limits are all KEEP items (INV-17: no benchmark read). |
| P9-CROSS/S6-DETERMINISM: Decimal with explicit Contexts, quantised floats, no random or uuid, exchange clock only,  | KEEP | Replay, deterministic ids and no look-ahead in scoring depend on it. The cost is static lint rules that already exist. |
| P9-CROSS/S6-PROPFILES: Exactly four Hypothesis property files, each about 3 s at the dev profile | KEEP | This is a cost cap and adds no work. Three of the files exist on main; the fourth (test_account_properties.py) belongs to B6 (Phase 7). |
| P9-CROSS/S6-HYPO-SETTINGS: No @settings(max_examples); @example for edges | KEEP | Profiles control cost centrally. Cheap. |
| P9-CROSS/S6-ORACLES: Inputs built by construction; oracles use fractions.Fraction | KEEP | Exact oracles for vote shares and weights. Cheap. |
| P9-CROSS/S6-FIXTURES: Fixtures are trimmed copies with a README source line; tests never read .cache | KEEP | Reproducible tests. The approved P10 revision keeps the same rule (OP18-MUSTNOT). |
| P9-CROSS/S6-FAILCLOSED: UNKNOWN is never PASS; non-schema output is ABSTAIN with a reason; ABSTAIN never LONG, SHO | KEEP | This is the core of AI health and decision integrity, and Phase 9's own exit ('no decision under AI_NONE', invented_decisions = 0). |
| P9-CROSS/S6-TRIPWIRES: Tables grow only by the exact named rows; SCOPE-PROVCRED and SCOPE-ENV are never granted | KEEP | The scope and grant tables pin the real authority surface (P17 LAW-9). SCOPE-PROVCRED and SCOPE-ENV were never created under those names. |
| P9-CROSS/S6-HANDOFF: Honest counts; complete=false with not_done | KEEP | Lesson 55. Cheap. |
| P9-CROSS/MUT-PARSING: M01-M13 parsing mutations | KEEP | Validation of external CLI/AI output at the boundary. |
| P9-CROSS/MUT-PROCESS: M14-M29 process mutations (drain, group kill, SIGKILL, deadline, env, close_fds, lockdown, | KEEP | Real external-process hygiene, secrets in the env, lockdown and binary digest (supply chain). This is Phase 7/8 (B5/B6). |
| P9-CROSS/MUT-PACING: M30-M37 pacing and accounts mutations | KEEP | No rate-limit evasion, quota ledgers and one vote per provider. M30/M32/M33 (B7) and M34 (B4) bind Phase 9. |
| P9-CROSS/MUT-ENSEMBLE: M38-M47 ensemble and discussion mutations | KEEP | SKEPTIC CORRECTION (KEEP -> KEEP): KEEP is right, but 'execute only the NAMED ones (M39, M41, M44)' is wrong. The lane executions have no Linux receipt (r3d: UNRUN-PENDING-LINUX) and the lane is on branch origin/claude/p09-lane, not merged. All of M38-M47 run once on Linux x86 after the lane is requ |
| P9-CROSS/MUT-SCORING: M48-M57 scoring mutations | KEEP | No look-ahead (forming bar, embargo, labels after the snapshot, reference re-read) and the learning limits (n_eff floor, step cap, no trade PnL into weights). |
| P9-CROSS/MUT-SECRETS: M58-M68 secrets and sign-in mutations | KEEP | SKEPTIC CORRECTION (KEEP -> KEEP): KEEP is right, but 'M58/M59 rerun only if the Phase 9 prompt code changes' assumes recorded kills that do not exist. M59 (vault path in the prompt) has no test at all (r3d: MISSING; no named test on main). M58 is named in tests/unit/brain/test_pack.py but not execu |
| P9-CROSS/MUT-LINK: M69-M73 link mutations (peer uid, second connection, unsolicited result, frame cap) | KEEP | SKEPTIC CORRECTION (KEEP -> KEEP): KEEP is right (OS isolation via SO_PEERCRED), but 'B7 kills reused' is unsupported. M69, M70 and M71 are named in no test on main, and there is no recorded mutation evidence for them. tests/unit/brain/test_link_server.py holds behaviour controls only. M69-M71 (B7)  |
| P9-CROSS/MUT-AUTHORITY: M74-M81 authority and config mutations | KEEP | Money limits, promotion, terms, LIVE lock, no password in the portal, deterministic ids. |
| P9-CROSS/S9-ROUTER-RES: Router CPU, memory and disk estimates (CLI start-up cost, at most 3 concurrent calls, CLIs | KEEP | Router performance is a first-class requirement (LEGENDARY-HOME-ROUTER-20261120). These are UNVERIFIED estimates that must be measured, not changed blindly. |
| P9-CROSS/S9-QUOTA: Quota per provider per day (Claude/Gemini table, ramp, tokens, Copilot credits, local 60 m | KEEP | Quota caps, no rate-limit evasion and no API spend or top-up are real money and budget protections. |
| P9-CROSS/S9-STATS: Statistics timeline (n_eff 150 floor, LCB, separation, weights near equal for 1-3 weeks) | KEEP | An honest display of what the learning can claim. Informational and free. |
| P9-CROSS/H10-2: Every order carries decision_id; trade_intent_id = 'ti_' + SHA-256; duplicate decisions ar | KEEP | Idempotence and the audit join are real durability and race protections. |
| P9-CROSS/H10-3: Minimal internal paper book (PaperBroker) in Phase 5 | ALREADY_DONE | origin/main src/trader/adapters/paper/venue.py:138 class PaperVenue; readme PLAN-SIMPLIFY-P12-P16-APPROVED-20261126 («صلحها»). |
| P9-CROSS/H10-4: RiskGate (dry_run, evaluate) in the core service with B16's RiskDryRun port; malformed res | KEEP | The risk calculation and AI health are KEEP. dry_run exists. The malformed_ai_response producer is on the PR216 path branch. |
| P9-CROSS/H10-5: Config rows plus AdminApi absorb the brain settings snapshot as HUMAN rows; brain.* verbs  | KEEP | HUMAN-only config writes are an authority protection. It is partly on main as the BRAIN_ADMIN projection. |
| P9-CROSS/H10-6: A symbol with a manual position or order is locked for the AI | KEEP | SKEPTIC CORRECTION (ALREADY_DONE -> KEEP): Not delivered end to end on main. The aggregate rule exists (risk_aggregate.py:805-861, exec.manual.lock_scope key), but its input producer does not. AggregateFactsReader.manual is only a Protocol on main (risk/inputs.py:1075-1084: 'Without this reader his  |
| P9-CROSS/H10-7: ai_outage.position_policy HOLD_PROTECTED honoured by Guard; no new position while NO_DECIS | KEEP | AI health is KEEP. The risk side (G07/RK-81) and the policy key are on main. The producer is on the PR216 branch, and Phase 9's AAL is on the p09 lane: there must not be two ai_available sources. |
| P9-CROSS/Q1: (SAFETY) Placement (b) separate trader-brain container; run P0 | KEEP | Answered with the default (readme row 'Brain plan and its defaults'). P0 is still the user's RouterOS act and is still owed; the trader-brain container does not exist yet. It binds Phase 9 only through B7's brain.sock peer identity. |
| P9-CROSS/Q3: Start at 15 minutes or ramp 60, 30, 15 (C33) | ALREADY_DONE | origin/main src/trader/config/brain_keys.py:90-91 (budget.<id>.ramp default True); readme row 'Brain plan and its defaults'. |
| P9-CROSS/Q4: Account switch while in QUOTA (BLOCKED at once, others wait, 24 h minimum) | ALREADY_DONE | origin/main src/trader/agent/brain/accounts.py:1-49 (SWITCH_MIN_NS 24 h, BLOCKED immediate). |
| P9-CROSS/Q6: (SAFETY) CLI delivery into trader-brain as hash-checked bundles re-downloaded on the lapto | KEEP | Answered (default), with the downloads pre-approved on 2026-10-29. Supply chain is KEEP. This is B10/B12 (Phase 7) work. |
| P9-CROSS/Q8: Brain egress: block LAN, router, WireGuard, vps and Binance; per-vendor allow-lists later | KEEP | Answered (default). The P17 egress decision covers only trader-sbox and trader-vps. The trader-brain deny-list stays B10 (Phase 7) work; the real control is that no brain code holds a Binance host. |
| P9-CROSS/Q9: Discussion: 2 rounds plus the moderator, at most 12 a day | KEEP | Answered (default). It is B9 (Phase 9) and bounds quota use. |
| P9-CROSS/Q10: Phase 5 minimal paper book; every paper entry needs a completed discussion | KEEP | Answered. The paper book is on main (H10-3). The entry rule is the UNIVERSAL ENTRY RULE, enforced by B17 and NO_BRAIN_AUTHORITY. |
| P9-CROSS/Q11: LIVE also requires a CALIBRATED FINAL (n_eff >= 150) | KEEP | Answered (default). It is a strategy rule he may change (B18). Later decisions add the per-version gates and the capital ladder; they do not replace this rule. |
| P9-CROSS/Q12: (SAFETY) Sign out the trial CLIs in trader-vps before the vault key; re-sign from the port | KEEP | Answered. The six CLIs and their sign-ins are still in trader-vps. The timing is set by SIGNIN-AT-P7-P8-ACCEPTANCE. Real OS isolation. |
| P9-CROSS/Q13: Terms register versioned in code; portal warns after 30 days or on a re-check date | ALREADY_DONE | origin/main src/trader_domain/brain_catalog.py:1-6; brain PLAN:1744. |
| P9-CROSS/Q14: Early TradFi symbol is XAUUSDT | ALREADY_DONE | origin/main src/trader/config/brain_keys.py:143. |
| P9-CROSS/Q15: FINAL sees track records labelled by role, not vendor | KEEP | Answered (default). It is B8 prompt assembly (Phase 9) and guards against brand bias. |
| P9-CROSS/U12-UIDMAP: Identical uid maps across RouterOS containers (P0) | KEEP | Still open (D08 not web-verifiable). Cross-container peer identity is an acceptance dependency. |
| P9-CROSS/U12-CLAUDE-BUN: Claude 2.1.292 Bun binary on the CCR2116 (SIGILL #79425) | ALREADY_DONE | brain PLAN:1657, 1712-1716; readme 2026-10-24 'real headless canary answer from each of the six' on origin/main. |
| P9-CROSS/U12-CLAUDE-FLAGS: Claude flags: --tools "" with --json-schema, --restricted login, max-turns, login hosts | ALREADY_DONE | SKEPTIC CORRECTION (SIMPLIFY -> ALREADY_DONE): Fully settled on main, so no --restricted call is owed. brain_specs.py:18-22 fixes Claude's flag set as the one O2 ran: '--max-turns 2', '--tools ""' and '--disallowedTools' (argv l.420-433), and NEVER '--restricted'. So the D15 question (whether --rest |
| P9-CROSS/U12-AGY: agy: credential-store persistence, PTY, quota/auth texts, login menu keys | KEEP | PTY is settled (D19, pipe). D18, D20 (quota text) and D21 are still open. This is Phase 8. |
| P9-CROSS/U12-CODEX: Codex read-only sandbox in the container; musl segfault #14474 | KEEP | D22 and D23 are not settled on the web, although Codex answered a real router canary on 2026-10-24. Phase 6/8 owner. |
| P9-CROSS/U12-GROK-COPILOT-KIMI: Grok, Copilot, Kimi flag names, JSON shapes, exit codes, quota and sign-in texts | KEEP | Flags are verified (D24), but captures are owed (D25). Their classifiers are Phase 8 work, and Phase 9 wiring waits for them. |
| P9-CROSS/U12-SETPRIV: setpriv --pdeathsig and prlimit in the RouterOS container (C12) | KEEP | Still open (D27, with the thread caveat). Phase 7 B10. |
| P9-CROSS/U12-MEM-LATENCY: Memory and latency per call; local model speed (O3, B12) | KEEP | D28-D30 are open. Phase 9 debate deadlines and the local model's helper roles (a 340 s trial answer) depend on these numbers. |
| P9-CROSS/U12-IMPORTLINTER: Whether import-linter refuses forbidden module names that do not exist yet | ALREADY_DONE | SKEPTIC CORRECTION (OBSOLETE -> ALREADY_DONE): The question is answered by D33, and its follow-up guard test is delivered on main: tests/architecture/test_import_contracts.py:439-467. That test checks that every internal module named in a contract exists, except the declared P5 future targets ('Pinn |
| P9-CROSS/AR-GROK: Grok Build matches (account sign-in, headless JSON/ACP, shared allowance); installed 1.0.5 | KEEP | Grok is a Phase 8 provider (GROK-P8-20261109) that Phase 9 must wire in. |
| P9-CROSS/AR-QWEN: Qwen cloud remains unavailable (API-key plans) | KEEP | Matches the no-key decision. The local Ollama models are a separate item. |
| P9-CROSS/AR-MISTRAL: Mistral remains unavailable (Vibe stores an API key) | KEEP | Reinforced later: Mistral was never approved. |
| P9-CROSS/AR-PLACEMENT: All cloud providers keep the separate trader-brain/per-UID placement and no-vault boundary | KEEP | Real OS isolation. |
| P9-CROSS/AR-USE-SCOPE: Kimi keyless OAuth versus subscription use-scope; agy FAQ; Claude unattended permission no | KEEP | These are terms facts the program shows, not gates. Kimi was approved with the terms risk accepted, and its renewal is his act (KIMI-ENDED-20261109). |
| P9-CROSS/B7Q-WEEKLY: Weekly call bound 1050 for Claude, Gemini and Codex | ALREADY_DONE | origin/main src/trader/config/brain_keys.py:4,33-35,73. |
| P9-CROSS/B7Q-SOCKET: brain.sock core:brainrun 0660 under parent 0710; fixed peer UID allowlist, one connection  | ALREADY_DONE | origin/main src/trader/sys/service/brain.py:3,133 (brainrun gid); deploy/router/Dockerfile:76-91. |
| P9-CROSS/B7Q-IMAGE-GROUP: B10/phase20 image provisions the native brainrun group mapping; cross-container peer ident | KEEP | The group is in the image on main, but real cross-container peer identity on RouterOS is unproven (P0/B10). |
| P9-CROSS/AMD3-CHARTER-SELFREVIEW: AMENDMENT 3: BRAIN_CHARTER_V1, SelfReview, BrainProject (B8/B11 obligations and tests) | KEEP | Added by the skeptic (missed by the draft). |
| P9-CROSS/AMD6-BR-AUTH: AMENDMENT 6 BR-AUTH: DecisionV1 authority sub-object validated against the parsed plan fie | KEEP | Added by the skeptic (missed by the draft). |
| P9-CROSS/AMD-20261023-DEEPSEEK-KIMI: BRAIN AMENDMENT 2026-10-23: DeepSeek removed, Kimi approved | ALREADY_DONE | Added by the skeptic (missed by the draft). |
| P9-CROSS/AMD1-AMD4-AMD5-FV-VERIFICATION: Amendments 1, 4, 5, FV and the 2026-10-23 VERIFICATION sections (conditional plans, fast p | KEEP | Added by the skeptic (missed by the draft). |

### Open questions raised by the reader (settled by the approval note or left to the phase owner)

- Two ai_available producers exist, both unmerged: PR216's AI-health producer (src/trader_domain/ai_health.py and src/trader/agent/brain/health.py on origin/claude/p5-path-merge) and the Phase 9 AAL kernel (src/trader_domain/brain_availability.py, commit b5ac60e503, on origin/claude/p09-lane). Recommended (engineering, following AI-HEALTH-PRODUCER, AI-HEALTH-QUORUM-ONE and AI-HEALTH-LOCAL-NOT-COUNTED, so no user question needed): PR216's producer stays the single source, and Phase 9 requalifies AAL levels and ensemble modes on top of it. Confirm with the P5 owner in HANDOFF.
- Phase 9 has no dedicated router test target. The current mapping is P5=test3, P6=test, P7=test2 (ROUTER-PHASE-DEDICATED-TARGETS-20261124). When Phase 9 resumes after 5/6 close, it takes a freed target and names it in HANDOFF. A user question arises only if capacity conflicts.
- This revision does not verify whether the P5 plan absorbed the section 10 hand-offs H10-1 (brain-journal ingest into the P5 audit tables), H10-4 (B16 RiskDryRun/AI_FAULT) and H10-5 (AdminApi HUMAN rows); git grep finds no brain ingest under src/trader/store on origin/main. Settle by reading the P5 exit list before B16/B17 start (P5-REMAINING-BEFORE-ANY-PHASE-20261126).
