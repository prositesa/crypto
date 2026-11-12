export const meta = {
  name: 'phase-lane-loop',
  description: 'One phase, its own agents, rounds of plan/build/review/integrate until no buildable work is left',
  phases: [
    { title: 'Plan', detail: 'pick the next independent slices of the phase' },
    { title: 'Build', detail: 'implement each slice in its own isolated worktree' },
    { title: 'Review', detail: 'independent adversarial review with tests' },
    { title: 'Fix', detail: 'fix blocking/major findings, then re-review' },
    { title: 'Integrate', detail: 'merge reviewed slices into the phase lane branch' },
  ],
}
const ARGS = {"sp": "C:/Users/NSDAA/AppData/Local/Temp/claude/5c16bbc29a688ce1/85437152-55c0-479b-ac80-6607b16cd72c/scratchpad", "model": "opus", "maxRounds": 8, "slicesPerRound": 4, "lane": {"id": "p14", "num": "14", "title": "Phase 14: learning - LE-10 paired adaptation lane, LE-11 knowledge memory, AI autopsy, lessons, pattern discovery", "rows": ["| Phases 11-16 position and research runtime", "| Decision-quality uplift"], "plans": ".cache/learning-design/PLAN.md and .cache/ROADMAP.md LE-* rows", "branches": "origin/claude/le1-le2 PR44 (LE1/LE2)"}}
const DONE = {"plan:p14:r1": {"lane_head": "14a33ea0139ff8b4a16111559030986333b86222", "phase_area": "Buildable now: src/trader_domain/learn_gate.py (new, L0 pure; PLAN 4.2 line 361) and new test files under tests/unit/learn/ (not the existing PR44 files that are also on codex/p11-position-management, e.g. support/worlds.py, test_seq.py, test_stats.py). Phase-owned but currently closed: src/trader/learn/adapt/**, src/trader/learn/memory/** (SCOPE-EMPTY in tests/architecture/rules/scope.py lines 1343-1358 refuses any module there until LE4's grant; scope.py is shared/forbidden), tables adapt_proposal/adapt_eval/pattern/memory_record/lesson/hypothesis/report (Store migrations, shared).", "status_summary": "Round 1 setup done: origin/claude/p14-lane did not exist; created and pushed it at 14a33ea0139ff8b4a16111559030986333b86222 = origin/claude/le1-le2 (PR44, LE1/LE2 kernel, 22 files, 11 commits ahead of merge-base 449b605f0, still unmerged; origin/main a98aaf3d6 has only the placeholder src/trader/learn/__init__.py). No other change made. The seed's p14 entry was verified against source: (1) no LE10/LE11 code exists anywhere (0 hits for learn_gate or src/trader/learn/ in open_branch_files.txt); (2) the kernel contracts the slice needs exist on the lane head (learn_seq.EbEProcess.update/crossed/confidence_sequence, ELondBudget.next_level/next_threshold/advance, learn_stats.bounds/n_eff/design_effect/hac_factor/quantize, learn_adapt.ParamSpec.contains/EvidenceSnapshot/CellKey, learn_records.AutopsyPolicy); (3) tests/unit/learn/test_learn_static.py lines 1-4 already expect LE10's learn_gate to join the learn_*.py scan; (4) PLAN.md LE10 lines 1303-1344, 5.5-5.7 lines 486-590, keys lines 737-744, laws lines 760-812 match the seed. Honest status: Phase 14 is ~0% built. Only the pure L0 file learn_gate.py is buildable now; PLAN names it as ONE file, so under the one-writer-per-file rule only ONE slice can run this round (parts 2 and 3 are sequenced after it, same file / depend on its API). Everything in core (ProposalQueue, ChangeGate, ProbationMonitor, RollbackGuard, all of LE11) is blocked by the SCOPE-EMPTY grant (forbidden scope.py), LE4/LE5 (Phase 5 E17/E19, B17), LE9 (Phase 13), the Phase 12 backtester (PR28 frozen) and Phase 9 brain episodes. Nothing here is phase acceptance: no gate, router run, review or merge is part of this lane.", "done": ["Created and pushed origin/claude/p14-lane at 14a33ea0139ff8b4a16111559030986333b86222 (from origin/claude/le1-le2, PR44 LE1/LE2 kernel; no new commits)", "Verified the seed scout's p14 entry against PLAN.md, ROADMAP rows 448-449, HANDOFF board row 'Phases 11-16 position and research runtime' (line 1756) and the lane head source"], "remaining": [{"task": "LE10 L0 part 1: src/trader_domain/learn_gate.py with GatePolicy, PairedEpisode, paired_x, next_variants (+/-1 grid, step cap), robustness (PLAN 5.6, six checks), evaluate_study for S1 SHADOW (PLAN 5.5) + tests/unit/learn/test_learn_gate.py", "state": "BUILDABLE_NOW", "blocked_by": "none (slice r1a this round); acceptance later waits on PR44 merge and Phase 12/13 suppliers"}, {"task": "LE10 L0 part 2: S2 PAPER evaluator (>=50 paired trades, n_eff>=40, 2 days, one-sided 95% CS lower bound of d >= -0.05R with mean d>0, slippage <=1.5x model, frequency within +/-50%) and rollback_triggers pure decisions RB1/RB2/RB4/RB5/RB9/RB10 (PLAN 5.7), in the same learn_gate.py", "state": "BUILDABLE_NOW", "blocked_by": "sequenced after slice r1a: same file src/trader_domain/learn_gate.py (one writer per file); next round"}, {"task": "LE10 gate-scale Monte Carlo CC1/CC2/MT1/IND1 over evaluate_study (new test file using existing support/worlds.py primitives uniform/gaussian/clustered without editing it) and RB acceptance probabilities (P(rollback|worse 0.15R)>=0.95, P(false|better 0.10R)<=0.10)", "state": "BLOCKED", "blocked_by": "needs the learn_gate.py API of parts 1 and 2 on the lane (round 2/3); a paired-world generator inside tests/unit/learn/support/worlds.py is a shared file (also on codex/p11-position-management)"}, {"task": "LE10 extension of tests/unit/learn/test_learn_properties_adapt.py (PLAN 8: exactly three property files)", "state": "BLOCKED", "blocked_by": "LE6 creates that file; LE6 needs LE5 (Phase 5 E17)"}, {"task": "LE10 core src/trader/learn/adapt/ (ProposalQueue, ChangeGate, ProbationMonitor, RollbackGuard), tables adapt_proposal/adapt_eval, S0 replay-screen call into the Phase 12 backtester, cooldowns/global caps, quarantine by vector hash, RB3 crash mid-rollback, RB6/RB7/RB8", "state": "BLOCKED", "blocked_by": "SCOPE-EMPTY grant in tests/architecture/rules/scope.py (forbidden shared file; LE4 adds it); LE4 (needs P5 E19 + B17), LE5 AdaptBook/AdaptActivator (P5 E17), LE9 ShadowLedger (Phase 13), Phase 12 backtester (PR28 codex/p11-position-management frozen), Store migrations, P5 E19 kill infrastructure"}, {"task": "LE11 src/trader/learn/memory/ (autopsy_ai.py outcome-blind TRADE_REVIEWER passes, MemoryBook, PatternScanner V0-V5 with BH 0.10, ReportBuilder daily/weekly, lesson ladder), tables pattern/memory_record/lesson/hypothesis/report, brain pack sections (B2 amendment)", "state": "BLOCKED", "blocked_by": "LE4 and LE10 core (ROADMAP line 449); SCOPE-EMPTY grant (scope.py forbidden); Phase 9 brain TRADE_REVIEWER/RESEARCH_ANALYST episodes (PR31 codex/p9-ensemble open); brain_pack.py and Store migrations are shared files; PLAN places no LE11 code in L0, so a pure L0 split would be a plan departure needing a decision"}, {"task": "Phase 14 external-component obligations (DuckDB exports/QuantStats summaries, APScheduler only for a measured gap, Jesse point-in-time reference, TradingAgents/HKUDS lineage reference)", "state": "BLOCKED", "blocked_by": "measured outputs of LE4/LE9/LE10 core; HKUDS license verification (ROADMAP line 778); no network downloads in this lane"}, {"task": "Phase 14 acceptance: x86 gate and router legs, thorough exit, LE10 mutations (LM05/07/08/18/19/23 and named ones), integrated review, merges, phase-exit component checklist", "state": "BLOCKED", "blocked_by": "Phases 5/6 closed, PR44 merged, Phases 12 and 13 accepted, Docker/router runs and merges (not part of this lane)"}], "slices": [{"title": "LE10 learn_gate.py part 1: paired statistic, +/-1 grid variants, robustness checks, S1 SHADOW study verdict", "goal": "Base: origin/claude/p14-lane 14a33ea0139ff8b4a16111559030986333b86222. Create the pure L0 module src/trader_domain/learn_gate.py (PLAN 4.2 line 361; LE10 Files lines 1307-1313) and its test file. Contents: (a) GatePolicy(LabModel): caller-owned required thresholds, no defaults, following learn_records.AutopsyPolicy: fdr_alpha, lambda_cap, clip_R, s1 min_obs/min_symbols/min_regimes/min_per_regime/min_days, step_rel_max, grid_steps, concentration_symbol/day, trim, max excluded share (0.30 as policy value), stress multiple as provenance, plus a policy hash. (b) PairedEpisode(LabModel): episode_ref, exchange at_ns, Symbol, RegimeBucket or 'UNKNOWN', cluster_id, r_variant, r_champion (0 when a side did not trade), optional exclusion reason (closed enum). (c) paired_x: d = clip(r_variant - r_champion, +/-clip_R), x = (d+clip_R)/(2 clip_R) in [0,1]. (d) next_variants(spec: ParamSpec, current): deterministic +/-1 grid values inside [lo,hi], each satisfying exactly the cap enforced by learn_adapt (delta <= grid step and <= |old|/5); off-grid current refused. (e) robustness: the six PLAN 5.6 checks as explicit per-check results (mean d>0 after trimming top 5% by |d|; symbol share <=20% and UTC-day share <=25% of sum max(d,0); half-window sign agreement; plateau from caller-supplied neighbour CS centres >=0; long/recent sign agreement; exclusions <=30%); a None/missing input never passes. (f) evaluate_study for S1: canonical order (at_ns, episode_ref); duplicate or unpaired episodes refused; excluded episodes never feed the e-process but are counted by reason; EbEProcess over x at the registration-time e-LOND level alpha_j from an ELondBudget (read next_level/next_threshold only, never advance); discovery = crossed(alpha=alpha_j); n_eff from learn_stats (n_eff/design_effect/hac_factor) >= min_obs; >=5 symbols; >=2 known regime buckets (UNKNOWN never counts) with >=20 each; >=3 UTC days (derived from at_ns by integer arithmetic, no datetime); variant's own LCB90 >= 0 via learn_stats.bounds; robustness all pass. Returns a frozen verdict with a closed StrEnum of refusal reasons defined in learn_gate.py (do NOT edit learn_vocab.py or any other existing file) and EvidenceSnapshot-compatible numbers (n, n_eff, log_e, alpha_j, j, CS bounds, sorted exclusion counts, window). No float/math/random/uuid/time/datetime (test_learn_static LRN-1/LRN-2 scans learn_*.py); Decimal under LEARN_CTX; class names must avoid Learn/LabCtl/Promo and trade verbs (scope.py LATER_PHASE_CLASSES line 234, SCOPE-TRADE). Deferred to round 2: S2, rollback_triggers, CC1/CC2/MT1/IND1. Tests (Fraction/Decimal oracles, never product helpers; every control has a mutant that turns it RED): next_variants goldens (interior, at lo, at hi, small |current| where the 20% cap removes a step, off-grid refused); paired_x clip and exact mapping; each of the six robustness checks failing alone with the others healthy, None never passes; evaluate_study: strong literal positive stream passes at j=1 (threshold 20 at alpha 0.10); each floor fails alone (4 symbols, one regime, a regime with 19, UNKNOWN not counted, 2 UTC days, n_eff below min_obs, own LCB90<0); duplicate episode_ref and unpaired refused; exclusions do not move the e-process; shuffled input gives the identical verdict. Do not create test_learn_properties_adapt.py (LE6 owns it). Host run: tests/unit/learn and tests/architecture; then pre-gate with --base 14a33ea0139ff8b4a16111559030986333b86222.", "plan_reference": ".cache/learning-design/PLAN.md section 10 LE10 (lines 1303-1344), 5.5 (486-547), 5.6 (549-566), section 7 keys (737-744), section 8 laws (760-812), 4.2 placement (line 361); .cache/ROADMAP.md line 448 (LE-10)", "branch_name": "claude/p14-learn-gate-s1-r1a", "owned_files": ["src/trader_domain/learn_gate.py", "tests/unit/learn/test_learn_gate.py"], "new_files": ["src/trader_domain/learn_gate.py", "tests/unit/learn/test_learn_gate.py"], "host_test_paths": ["tests/unit/learn/test_learn_gate.py", "tests/unit/learn/test_learn_static.py", "tests/unit/learn", "tests/architecture"], "contracts_to_read_first": ["src/trader_domain/learn_seq.py: EbEProcess (line 176: update, confidence_sequence, crossed(alpha=), e_value, snapshot) and ELondBudget (line 329: next_level, next_threshold, advance)", "src/trader_domain/learn_stats.py: LEARN_CTX, native_decimal, quantize, Z90, Bounds/bounds (381-386), design_effect (246), hac_factor (269), n_eff (302), conservative_mean (462)", "src/trader_domain/learn_adapt.py: ParamSpec.contains (44-63), ParamValue, the param-version step cap (grid step and |old|/5), CellKey (129, RegimeBucket | 'UNKNOWN'), EvidenceSnapshot (285), apply_change (782)", "src/trader_domain/learn_records.py: AutopsyPolicy (313) as the caller-owned policy pattern; ExactRatio; the Decimal field aliases", "src/trader_domain/lab_vocab.py: LabModel, Ref, Nanoseconds", "src/trader_domain/brain_pack.py: RegimeBucket; src/trader_domain/exchange_models.py: Symbol", "tests/unit/learn/test_learn_static.py: findings() rules LRN-1/LRN-2 and the scanned-module list test", "tests/unit/learn/support/kernel.py and test_seq.py (Fraction-oracle style, test_log_e_exactly_at_ln_one_over_alpha_crosses, e-LOND threshold table)", "tests/architecture/rules/scope.py: LATER_PHASE_CLASSES (line 234) and SCOPE-TRADE naming rule"]}], "no_more_buildable_work": false}, "build:p14:r1:p14-learn-gate-s1-r1a": {"branch": "claude/p14-learn-gate-s1-r1a", "head_sha": "353bacbb85e7f3dc8d02f716cfb2fa4869ccaee7", "pushed": true, "files_changed": ["src/trader_domain/learn_gate.py", "tests/unit/learn/test_learn_gate.py"], "host_tests": "HOST evidence only (Windows; import origin proven inside the worktree: C:\\Users\\NSDAA\\CRYPTO\\.claude\\worktrees\\wf_b0f54b57-31f-2\\src\\trader\\__init__.py).\n- tests/unit/learn/test_learn_gate.py + tests/unit/learn/test_learn_static.py: \"148 passed in 19.30s\"\n- tests/unit/learn: \"542 passed in 105.98s (0:01:45)\"\n- tests/unit/learn + tests/architecture (run twice, same counts): \"1 failed, 1656 passed, 120 errors in 593.27s (0:09:53)\". Measured causes, none in tests/unit/learn: all 120 errors are \"PermissionError: [WinError 5] Access is denied\" on the pytest --basetemp directory at tmp_path setup (test_import_contracts.py 89, test_import_contracts_mv.py 15, test_import_contracts_sb.py 11, test_ctl_risk_scope.py 2, test_risk_static.py 2, test_venue_static.py 1); the 1 failure is tests/architecture/test_venue_static.py::test_a_binance_scoped_mapping_has_exactly_the_binance_segments[src/trader/admin/ctl/market_render_observe.py-_REST_HOST] with \"ModuleNotFoundError: No module named 'fcntl'\" (src/trader/store/writer_lock.py:68). Both are Windows host limits; I did not rerun them on the base commit to compare, so \"not caused by this slice\" rests on the causes, not on a base run.\n- ruff check, ruff format --check and mypy on both files: clean.\n- Host mutation probe: 52 exact-text mutants of learn_gate.py, all killed by test_learn_gate.py (2 survived the first pass; each got a control and was re-probed killed); file hash restored after the probe.", "pregate": "PREGATE GREEN (static) on HEAD 353bacbb8, base 14a33ea0139ff8b4a16111559030986333b86222, 2 changed files. PREGATE-AFFECTED [\"tests/architecture\", \"tests/unit/learn/test_learn_gate.py\"]. Docker focused leg it prints, NOT run (to be run from a dedicated detached worktree): C:/Python314/python.exe -I _wf/claude-85437152/run_with_receipt.py <detached-worktree> PRE-<label> pytest --leg A --label PRE-<label> -- tests/architecture tests/unit/learn/test_learn_gate.py", "summary": "Created the pure L0 module src/trader_domain/learn_gate.py and tests/unit/learn/test_learn_gate.py (125 tests); no existing file was edited, no pull request opened, claude/p14-lane untouched.\n\nWhat the module holds:\n- GatePolicy: caller-owned required thresholds with no defaults, plus policy_hash. Field names: fdr_alpha, lambda_cap, clip_r (lower case for lint), s1_min_obs/_symbols/_regimes/_per_regime/_days, step_rel_max, grid_steps, concentration_symbol/_day, trim, max_excluded_share, stress_multiple (provenance only).\n- PairedEpisode: episode_ref, at_ns, symbol, regime_bucket (RegimeBucket or \"UNKNOWN\"), cluster_id, r_variant, r_champion, exclusion (closed ExclusionReason: INTEGRITY_NOT_CLEAN, DATA_QUALITY, LIQUIDITY_FLOOR, YOUNG_LISTING, OWN_IMPACT).\n- paired_d / paired_x: d = clip(r_variant - r_champion, +/-clip_r), x = (d+clip_r)/(2 clip_r).\n- next_variants(spec, current, *, policy): ascending +/-1 grid neighbours inside [lo, hi] that satisfy learn_adapt's cap (delta <= grid step and <= |old|/5); the policy can only tighten it; off-grid current is refused.\n- robustness(...) -> RobustnessReport: per-check results with the measured value; None/missing never passes.\n- evaluate_study(episodes, *, policy, budget, overlap_lags, neighbour_centres, long_mean, recent_mean) -> frozen StudyVerdict (stage S1) with the closed GateRefusal enum (NO_DISCOVERY, N_EFF_BELOW_FLOOR, SYMBOLS_BELOW_FLOOR, REGIMES_BELOW_FLOOR, DAYS_BELOW_FLOOR, OWN_LCB_BELOW_ZERO, ROBUSTNESS_FAILED) and EvidenceSnapshot-compatible numbers. Canonical (at_ns, episode_ref) order; duplicate or unpaired slots raise ValueError; exclusions are counted by reason and never feed the e-process; the ELondBudget is only read (next_level / next_threshold).\n\nDesign choices the reviewer should confirm (the plan does not fix them):\n- The report has 7 rows for the six PLAN 5.6 checks: concentration is split into SYMBOL_CONCENTRATION and DAY_CONCENTRATION.\n- Trim removes floor(trim x n) slots by |d|; on equal |d| the gains are removed first.\n- Half-window and long/recent checks pass on the same strict sign (both positive or both negative), as the plan words it; zero never agrees.\n- The change-point exception of the long/recent check is not implemented, so the check is stricter than the plan until round 2.\n- Plateau needs exactly two non-None neighbour centres >= 0, so a new value at a grid bound (one neighbour only) cannot pass yet.\n- \"Unpaired\" is modelled as r_variant or r_champion being None on an included slot; an excluded slot may lack a side.\n- overlap_lags (Newey-West lag) is an evaluate_study argument, not a policy field; None leaves n_eff and the own LCB90 unknown, which fails both floors. One cluster also leaves n_eff unknown.\n- The variant's own LCB90 uses its R clipped to +/-clip_r, sample variance over n-1, standard error at n_eff, Z90.\n- cs_lower/cs_upper are reported in R (d scale), not on the x scale; an empty running intersection is reported as measured, so such a verdict would not fit EvidenceSnapshot's ordered-bounds check.\n- The PUMP cell (PLAN 5.6) has no exclusion reason; a budget whose alpha differs from policy.fdr_alpha, or whose next level is 0, raises ValueError.\n\nDeferred to round 2 as the slice says: S2, rollback_triggers, CC1/CC2/MT1/IND1; test_learn_properties_adapt.py was not created.\n\nThe healthy 120-slot test stream measures log E = 9.9919 against ln 20 = 2.9957 at j=1 (alpha_j 0.05, threshold 20).", "blockers": []}}
const SALV = {"review:p14:r1:p14-learn-gate-s1-r1a": "C:/Users/NSDAA/CRYPTO/.claude/worktrees/wf_b0f54b57-31f-3"}
const SWITCH_MODEL = 'opus'
const salvHint = (label) => (SALV[label] ? `\nPREDECESSOR: an agent with this exact task was cut off before it finished (the lane moved to another model). Its worktree still exists at ${SALV[label]} and may hold uncommitted or unpushed work for this same task. First inspect it read-only (git -C that-path status; git -C that-path log --oneline -5; git -C that-path diff) and check whether origin already has your branch; reuse what is sound after verifying it yourself (copy files into YOUR worktree; if your branch already exists on origin, continue from it instead of creating it). Never edit, commit, clean or switch inside that other worktree.` : '')
const A = (prompt, opts) => (Object.prototype.hasOwnProperty.call(DONE, opts.label)
  ? Promise.resolve(DONE[opts.label])
  : agent(prompt + salvHint(opts.label), { ...opts, model: SWITCH_MODEL }))

const SP = ARGS.sp
const l = ARGS.lane
const MAX_ROUNDS = ARGS.maxRounds || 8
const K = ARGS.slicesPerRound || 4
const MODEL = ARGS.model || 'fable'
const LANE = `claude/p${l.num}-lane`

const COMMON = `
PROJECT RULES (binding; AGENTS.md also applies in full):
1. Work ONLY inside the git worktree you start in (your current directory). Never cd into, edit, commit, checkout, switch, stash or reset in C:/Users/NSDAA/CRYPTO itself or any other worktree (lesson 78). Use GIT_OPTIONAL_LOCKS=0 for read-only git calls.
2. Push only the branch your task names. Never force-push; never push main, codex/*, kimi/* or another phase's branches.
3. Stay inside this phase's own area (its own packages, modules, tests and scripts). FORBIDDEN: scripts/linux_gate.py, tests/conftest.py, tests/support/**, src/trader_safebox/data/MANIFEST.toml, AGENTS.md, CLAUDE.md, docs/HANDOFF.md, docs/spec/**, pyproject.toml, deps/**, .claude/**, _wf/**, .cache/**, every file listed in ${SP}/open_branch_files.txt (files changed on other owners' open branches) unless it changes only on this lane's own base, and core Phase 5/6 runtime files owned by Root (src/trader/sys/service/app.py, admin_composition.py, execution_bootstrap.py, oms_runtime.py, market_source, candle_store, quality, safebox runtime). If the work needs a forbidden or shared edit, STOP and report it as a blocker.
4. No Docker, no router, no SSH, no network downloads, no pip installs, no provider CLIs or sign-ins, no LIVE or paid request. Never open credential files, .env files or .claude/settings.local.json. No secret in any file.
5. MEASURE BEFORE YOU ACT: read the real contracts (constructors, validators, Settings keys, enums, codecs, schemas) from source before writing code or fixtures. AGENTS.md lessons: no production clocks in tests (FUNCTIONAL_JOURNAL_WAIT_MS), no busy spin, nested processes through run_bounded, raw-string regexes, explicit encoding="utf-8", every control runs its subject on a concrete input and has a mutant that turns it RED (lesson 81), sha/MANIFEST pins move with their files, no weakened assertion or guard.
6. Host tests: prove the import origin first: PYTHONPATH="$PWD/src" C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe -c "import trader;print(trader.__file__)" must print a path INSIDE your worktree (lesson 36). Then run only the relevant tests: PYTHONPATH="$PWD/src" C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe -m pytest <paths> -q -p no:cacheprovider --basetemp=${SP}/bt-p${l.num}-<unique> . A Windows host pass is HOST evidence only (lesson 80).
7. Commit with explicit paths (never git add -A or git add .), a message with what changed and the measured host result, ending with: Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>. Run the pre-gate on the clean committed tree: C:/Python314/python.exe -I C:/Users/NSDAA/CRYPTO/_wf/claude-85437152/pregate.py "$PWD" --base <base sha you were given> ; fix and recommit until GREEN or report its exact RED lines. Do not run the Docker legs it prints; report them.
8. NO GUESSING: a fix states its measured cause. RED stays RED; counts come from the actual output.
`

const PLAN = {
  type: 'object',
  properties: {
    lane_head: { type: 'string' },
    phase_area: { type: 'string' },
    status_summary: { type: 'string' },
    done: { type: 'array', items: { type: 'string' } },
    remaining: {
      type: 'array',
      items: {
        type: 'object',
        properties: { task: { type: 'string' }, state: { type: 'string', enum: ['BUILDABLE_NOW', 'BLOCKED'] }, blocked_by: { type: 'string' } },
        required: ['task', 'state', 'blocked_by'],
      },
    },
    slices: {
      type: 'array',
      items: {
        type: 'object',
        properties: {
          title: { type: 'string' },
          goal: { type: 'string' },
          plan_reference: { type: 'string' },
          branch_name: { type: 'string' },
          owned_files: { type: 'array', items: { type: 'string' } },
          new_files: { type: 'array', items: { type: 'string' } },
          host_test_paths: { type: 'array', items: { type: 'string' } },
          contracts_to_read_first: { type: 'array', items: { type: 'string' } },
        },
        required: ['title', 'goal', 'plan_reference', 'branch_name', 'owned_files', 'new_files', 'host_test_paths'],
      },
    },
    no_more_buildable_work: { type: 'boolean' },
  },
  required: ['lane_head', 'status_summary', 'remaining', 'slices', 'no_more_buildable_work'],
}

const BUILD = {
  type: 'object',
  properties: {
    branch: { type: 'string' },
    head_sha: { type: 'string' },
    pushed: { type: 'boolean' },
    files_changed: { type: 'array', items: { type: 'string' } },
    host_tests: { type: 'string' },
    pregate: { type: 'string' },
    summary: { type: 'string' },
    blockers: { type: 'array', items: { type: 'string' } },
  },
  required: ['branch', 'head_sha', 'pushed', 'files_changed', 'host_tests', 'pregate', 'summary', 'blockers'],
}

const REVIEW = {
  type: 'object',
  properties: {
    verdict: { type: 'string', enum: ['CLEAN', 'FINDINGS'] },
    tests_rerun: { type: 'string' },
    findings: {
      type: 'array',
      items: {
        type: 'object',
        properties: {
          severity: { type: 'string', enum: ['BLOCKING', 'MAJOR', 'MINOR'] },
          file: { type: 'string' },
          issue: { type: 'string' },
          fix: { type: 'string' },
        },
        required: ['severity', 'file', 'issue', 'fix'],
      },
    },
  },
  required: ['verdict', 'findings'],
}

const INTEGRATE = {
  type: 'object',
  properties: {
    lane_head: { type: 'string' },
    pushed: { type: 'boolean' },
    merged: { type: 'array', items: { type: 'string' } },
    skipped: { type: 'array', items: { type: 'string' } },
    host_tests: { type: 'string' },
    pregate: { type: 'string' },
    summary: { type: 'string' },
  },
  required: ['lane_head', 'pushed', 'merged', 'skipped', 'host_tests', 'pregate', 'summary'],
}

function planPrompt(round, history) {
  return `You are the PLANNER of the Phase ${l.num} lane (${l.title}), round ${round}. Your lane works ALONE on this phase until everything buildable now is built (user decision PARALLEL-PHASES-7-20-20261112 in docs/spec/readme-answers.md: Claude runs agents for each phase 7-20 in parallel with Root's Phase 5/6 closure; dependencies and acceptance order unchanged, so router/native runs, merges to main, deployment, LIVE and user acts are NOT part of this lane).
You start in your own isolated worktree. The lane integration branch is ${LANE} on origin.
${round === 1 ? `ROUND 1 SETUP: if origin/${LANE} does not exist yet, create it from the right base and push it: the base is the saved branch to continue on (${l.branches}) when one exists and still holds unmerged phase work, otherwise origin/main. Read-only otherwise.` : 'Read-only: do not commit or push.'}
Sources: board rows in docs/HANDOFF.md on main starting with ${l.rows.map(r => JSON.stringify(r)).join(', ')}; plans ${l.plans}; .cache/ROADMAP.md rows of this phase; the code on origin/${LANE}.
${round === 1 ? `An earlier scout of this phase already mapped it: read the "p${Number(l.num)}" entry of ${SP}/seeds_r1.json (UTF-8 JSON; status, remaining tasks and a proposed first slice). Reuse it, verify it against the source, do not redo it.` : ''}
Work done by this lane so far: ${history.length ? JSON.stringify(history).slice(0, 8000) : 'none yet'}

Return: the lane head sha; the phase's own area (directories it may edit); an honest status; every remaining task of the phase as BUILDABLE_NOW (can be implemented and host-tested now against existing contracts) or BLOCKED (name the exact blocker: an unfinished Phase 5/6 or earlier-phase item, a router/native run, a user act, a network download, a shared/forbidden file, a decision); and up to ${K} slices for this round, each a coherent BUILDABLE_NOW task or part of one sized for about 1-3 hours of agent work, with DISJOINT file sets (no file in two slices), no forbidden file (see rules), branch names claude/p${l.num}-<slug>-r${round}<letter> that do not exist on origin. Prefer the highest-value tasks on the path to the phase's exit criteria. Set no_more_buildable_work true only when nothing BUILDABLE_NOW is left. Cite file paths/lines/commits for claims.
${COMMON}`
}

function buildPrompt(round, s, laneHead) {
  return `You are a BUILDER of the Phase ${l.num} lane (${l.title}), round ${round}.
You start in your own fresh isolated worktree. git fetch origin; git checkout -b ${s.branch_name} ${laneHead} (the lane head of origin/${LANE}). Read the plan section and the contracts FIRST, then implement this slice fully (source and tests), run the host tests, commit, run the pre-gate with --base ${laneHead}, and push ${s.branch_name}. Do not open a pull request and do not touch ${LANE}.
Slice: ${JSON.stringify(s, null, 1)}
${COMMON}
Return branch, head sha, pushed, files changed, the exact host test result line(s), the pre-gate verdict (RED lines if any), a summary and blockers.`
}

function reviewPrompt(round, s, b, laneHead, label) {
  return `You are an independent ${label} of the Phase ${l.num} lane (${l.title}), round ${round}. Be adversarial: find what is wrong.
You start in your own isolated worktree: git fetch origin ${b.branch}; git checkout --detach origin/${b.branch} (expect ${b.head_sha}); review git diff ${laneHead}..HEAD. Never commit or push.
Slice claimed: ${JSON.stringify(s)}
Author summary: ${b.summary}
Check correctness against the plan section and the REAL contracts consumed; that tests exercise the actual subject on concrete inputs and would turn RED under a mutant (no literal-pass rows, no mock replacing the subject, no production clock or busy spin); scope (no forbidden or other-owner file, phase area only); AGENTS.md lessons. Rerun the tests with the import-origin proof (PYTHONPATH="$PWD/src" C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe -c "import trader;print(trader.__file__)" must point into your worktree; then PYTHONPATH="$PWD/src" C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe -m pytest ${(s.host_test_paths || []).join(' ')} -q -p no:cacheprovider --basetemp=${SP}/rv-p${l.num}-r${round}-${s.branch_name.split('/').pop()}) and the pre-gate (C:/Python314/python.exe -I C:/Users/NSDAA/CRYPTO/_wf/claude-85437152/pregate.py "$PWD" --base ${laneHead}). No Docker, router, network or secrets.
Grade findings BLOCKING (wrong behaviour, fake/missing test of the subject, forbidden scope, RED), MAJOR (real gap to fix before merge) or MINOR. Verdict CLEAN only with no BLOCKING/MAJOR.`
}

function fixPrompt(round, s, b, r, laneHead) {
  return `You are the FIXER for a slice of the Phase ${l.num} lane (${l.title}), round ${round}.
You start in your own fresh isolated worktree: git fetch origin ${b.branch}; git checkout -B ${b.branch} origin/${b.branch} (expect ${b.head_sha}). Fix each BLOCKING/MAJOR finding with its measured cause (if a finding is wrong, leave it and give evidence):
${JSON.stringify(r.findings.filter(f => f.severity !== 'MINOR'), null, 1)}
Slice: ${JSON.stringify(s)}
Rerun the host tests, commit, rerun the pre-gate (--base ${laneHead}) and push the same branch fast-forward.
${COMMON}
Return the builder fields with the new head sha and how each finding was handled.`
}

function integratePrompt(round, laneHead, ready) {
  return `You are the INTEGRATOR of the Phase ${l.num} lane (${l.title}), round ${round}.
You start in your own fresh isolated worktree: git fetch origin; git checkout -B ${LANE} origin/${LANE} (expect ${laneHead}). Merge these reviewed slice branches with ordinary merges (git merge --no-ff origin/<branch>), in order: ${JSON.stringify(ready)}.
A conflict you cannot resolve mechanically without changing either side's meaning: abort that merge (git merge --abort) and list the branch as skipped with the reason. After the merges run the host tests of every merged slice together plus any test importing a changed module of the phase, and the pre-gate with --base $(git merge-base HEAD origin/main). If a combined test fails because of the combination, fix it only with a measured cause in a separate commit, otherwise revert the offending merge and list it skipped. Push ${LANE} as a fast-forward (never force).
${COMMON}
Return the new lane head, pushed, merged and skipped branches (with reasons), the host test result, the pre-gate verdict and a summary.`
}

const history = []
let laneHead = null
let finalPlan = null
let emptyRounds = 0

for (let round = 1; round <= MAX_ROUNDS; round++) {
  const p = await A(planPrompt(round, history), { label: `plan:p${l.num}:r${round}`, phase: 'Plan', schema: PLAN, isolation: 'worktree', model: MODEL })
  if (!p) { log(`p${l.num} round ${round}: planner returned nothing; stopping`); break }
  finalPlan = p
  laneHead = p.lane_head
  if (p.no_more_buildable_work || !p.slices || p.slices.length === 0) {
    log(`p${l.num}: no buildable work left after round ${round - 1}`)
    break
  }
  const seen = new Set()
  const slices = p.slices.slice(0, K).filter(s => {
    const files = [...(s.owned_files || []), ...(s.new_files || [])]
    if (files.some(f => seen.has(f))) { log(`p${l.num} r${round}: dropped overlapping slice ${s.title}`); return false }
    files.forEach(f => seen.add(f))
    return true
  })
  log(`p${l.num} round ${round}: ${slices.length} slices on ${LANE}@${(laneHead || '').slice(0, 9)}`)

  const done = await pipeline(
    slices,
    s => A(buildPrompt(round, s, laneHead), { label: `build:p${l.num}:r${round}:${s.branch_name.split('/').pop()}`, phase: 'Build', schema: BUILD, isolation: 'worktree', model: MODEL }),
    (b, s) => (b && b.pushed && b.head_sha)
      ? A(reviewPrompt(round, s, b, laneHead, 'REVIEWER'), { label: `review:p${l.num}:r${round}:${s.branch_name.split('/').pop()}`, phase: 'Review', schema: REVIEW, isolation: 'worktree', model: MODEL }).then(r => ({ s, b, r }))
      : { s, b, r: null },
    async (x) => {
      if (!x || !x.r) return { ...x, ready: false }
      if (x.r.verdict === 'CLEAN') return { ...x, ready: true }
      const f = await A(fixPrompt(round, x.s, x.b, x.r, laneHead), { label: `fix:p${l.num}:r${round}:${x.s.branch_name.split('/').pop()}`, phase: 'Fix', schema: BUILD, isolation: 'worktree', model: MODEL })
      if (!f || !f.pushed) return { ...x, f, ready: false }
      const r2 = await A(reviewPrompt(round, x.s, f, laneHead, 'RE-REVIEWER (after fixes)'), { label: `rereview:p${l.num}:r${round}:${x.s.branch_name.split('/').pop()}`, phase: 'Fix', schema: REVIEW, isolation: 'worktree', model: MODEL })
      return { ...x, f, r2, ready: !!r2 && r2.verdict === 'CLEAN' }
    },
  )
  const ready = done.filter(x => x && x.ready).map(x => x.s.branch_name)
  const record = {
    round,
    slices: done.filter(Boolean).map(x => ({
      title: x.s && x.s.title, branch: x.s && x.s.branch_name, ready: !!x.ready,
      build: x.b && x.b.summary, review: x.r && x.r.verdict, rereview: x.r2 && x.r2.verdict,
      open_findings: ((x.r2 || x.r || {}).findings || []).filter(f => f.severity !== 'MINOR').map(f => f.issue).slice(0, 5),
    })),
  }
  if (ready.length) {
    const ig = await A(integratePrompt(round, laneHead, ready), { label: `integrate:p${l.num}:r${round}`, phase: 'Integrate', schema: INTEGRATE, isolation: 'worktree', model: MODEL })
    record.integrate = ig
    if (ig && ig.pushed) laneHead = ig.lane_head
  }
  history.push(record)
  const merged = record.integrate && record.integrate.merged ? record.integrate.merged.length : 0
  emptyRounds = merged ? 0 : emptyRounds + 1
  log(`p${l.num} round ${round}: merged ${merged}/${slices.length}`)
  if (emptyRounds >= 2) { log(`p${l.num}: two rounds without a merged slice; stopping for coordinator review`); break }
}

return { phase: l.num, lane: LANE, lane_head: laneHead, history, final_plan: finalPlan }
