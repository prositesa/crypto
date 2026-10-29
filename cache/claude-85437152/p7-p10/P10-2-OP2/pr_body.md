Phase 10 task OP2 (lane P10, slice P10-2-OP2): the Phase 4 amendments the opportunity plan needs (`.cache/p10-design/PLAN.md`, OP2 items 1-7, with AMENDMENT 2 and the 2026-10-29 lead readings). Append-only: every existing limit and code keeps its meaning, and every P4 golden stays byte-identical.

## What changes

- **TradeIntent recorded block (item 1).** Seven new fields: `lineage_id`, `plan_id` (`pln_`), `budget_class` (NORMAL/FAST), `authority_size_factor` (0, 1], `not_after_utc_ns`, `fire_ref_price` and `adapt_set_id` (`ads_` or `genesis`). They are not inputs of the `ti_` hash. They follow the KR1 LEGACY BYTES pattern: default None, left out of the dump when None, so old intents and records parse and hash exactly as before. The schema checks that `budget_class` matches what Core derives from `authority_kind` (K38: ARMING and LAB_ASSUMED_ARMED give FAST, PLAN gives NORMAL). A size factor needs an authority. `not_after_utc_ns` can be no later than the authority's valid_until (K39).
- **FAST hard limits (item 2).** `FastLimits` holds `risk.limits.fast.{risk_fraction_of_normal, max_open_positions, daily_loss_fraction}` with ranges (0,1], 0..6 and (0,1]. It also has orderings 11/12 against the set, `fast_looser_keys` (smaller is tighter) and `fast_limit_contradictions`. The limits sit outside `RiskLimitSet`, as the KR1 settlement limits do, and reach the engine through `EvaluationPolicy.fast_limits`, which enters `policy_hash` only when set.
- **Reconciled, not duplicated.** `risk.limits.fast.daily_loss_fraction` is the R1 key of `CeilingKey.FAST_DAILY_LOSS` (P4 AMENDMENT 8 M1). The fast-day cap is min(the key, working `fast`, his ceiling) × day-start equity. The aggregate `FastBudget` (MV14) can never be looser than the limits (`fast_budget_within`).
- **Clip chain (item 3).** The authority factor is now min(registered, recorded). A FAST entry is also multiplied by `risk_fraction_of_normal`. The result can only shrink.
- **Gates (item 4).** Two new codes, `RISK.FAST_POSITIONS_MAX` (new trades only, open FAST trades >= limit) and `RISK.FAST_DAILY_LOSS` (realised FAST loss of the decision's UTC day >= cap). Both are appended to the pinned list and to GLOSSARY 2.12. The book facts come from the new `RiskInputs.fast_use` (`FastBookUse`, LEGACY BYTES). A FAST entry is refused `CALC_FAILURE` while its limits or facts are unknown.
- **Depth (item 5).** New `DepthFact {value_usd, coverage_bps, exact, as_of}` per side (`LiquidityFacts.bid_depth`/`ask_depth`, LEGACY BYTES). It is read only when no fresh `DepthSample` is present. A lower bound feeds the depth cap unchanged and counts only while it is no older than `GatePolicy.partial_depth_max_age_ns`. An exact fact ages like a depth snapshot.
- **Leverage (item 6, Q10).** A FAST new trade keeps the guard's `leverage_in_force` when it lies in [L*, L_hi] and gives the same size.
- **Item 7.** The AI_UNAVAILABLE gate is unchanged.
- **Mirrored elsewhere.** The independent verifier (`risk_verify`) mirrors all of the above. The v2 decision context stores and restores `fast_limits` and the partial-depth age. The v1 AST stays frozen.

## Fail-closed until the registry rows exist (keys.py is a hot file)

`risk.limits.fast.*` and `data.max_age_ms.partial_depth` are not registered yet. Until they are, every FAST-class entry is refused and a partial depth never counts. The exact rows for keys.py, consistency, the export, `policy_terms_from_settings` and paper_config are in the slice report (needs_other_files).

## Checks

- Windows focused run: 1060 passed, 40 deselected (the OP2 file, the reason codes, inputs, the intent schema, the limit set, the replay contexts, the record golden, determinism and the OP2 properties). Separate runs: test_verify_independence and the OP2 file all passed; ctl risk-engine and paper-config wiring all passed; risk/plans static, one-encoder and r10 mutation controls all passed.
- Linux leg B, the broad run of tests/unit/risk, tests/unit/ctl, tests/integration/risk and tests/architecture at f64571844: 12233 passed, 1 failed. The failure was test_verifier_uses_no_risk_calculation_imports, because the verifier had a new `LiquidityFacts` import; 2038f8f60 fixes it.
- Linux leg B, the final focused run on 2038f8f60: 793 passed, 40 deselected (GREEN).
- Mutation table: 18 of 18 killed against a passing control (95 passed), run on a scratch copy.
- ruff check and format: clean. mypy --strict on the changed sources and tests: clean.
- Evidence is in `.cache/claude-85437152/p7-p10/P10-2-OP2/`.
- Not run here: the gate and arm64. The lead runs them.

## Overlap

PR #43 also edits `tests/unit/risk/test_engine_limit_properties.py`; the OP2 properties are appended at its end. PR #20 edits `src/trader/risk/inputs.py` in other hunks; this PR only touches the `PolicyTerms` field and its docstring there.

🤖 Generated with [Claude Code](https://claude.com/claude-code)
