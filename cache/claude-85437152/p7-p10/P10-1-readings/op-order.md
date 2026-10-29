# Phase 10: the OP order that is possible now (after the lead readings of 2026-10-29)

Written 2026-10-29 by Claude 85437152, slice P10-1-readings (lane P10). Read-only plan; no code, no branch.

Inputs:
- `.cache/p10-design/PLAN.md`: the dependency table (section 6.0, lines 672-694), the OP texts, and the new
  `AMENDMENT 2026-10-29 (Claude, lead readings)` (LR-1..LR-9; its banner is line 2572, its title line 2573).
- `docs/spec/readme-answers.md`, the two 2026-10-29 rows: build now; the formal exit of phases 7-10 waits until
  phases 5 and 6 close; LE1/LE2 leave PR #28 in a small separate PR; downloads and subscription calls are approved,
  while RouterOS steps and sign-ins stay his own acts.
- `.cache/claude-85437152/p7-p10/p9p10_map.md` (corrections and ordered plan).
- Checked on origin/main `449b605f0` and the open PR heads on 2026-10-29 (`gh pr list`, `git diff origin/main...<head>`).

Naming: "OP<n>" here is always a Phase 10 task. The "OP1/OP2/OP3" in HANDOFF's Phase 5 rows are Phase 5 property
files and have nothing to do with these tasks.

## 1. Where each task stands on main (verified)

| Task | State on `449b605f0` |
|---|---|
| OP0 guardrails | Present: `scope.py` `_PHASE_10` / `PHASE_10_PACKAGES` / `PHASE_10_GRANTS` and the reserved class names; `contracts.py` AR-P-10-INTEL, AR-P-10-PLANS, AR-P-10-ROOT-ONLY; `tests/architecture/rules/plans_static.py` PLN-1..10 with the PLN-3 allow-list; `src/trader/plans`, `src/trader/intel`; GLOSSARY `pln_`/`srg_`/`shl_`; ARCHITECTURE rows AR-P-10/AR-P-11. Landed with PR23/PR24; its acceptance is re-run at V10. |
| OP6 | Lane E L0 part merged (PR24): `plan_vocab.py`, `arming.py`, `plan_eval.py`, `tests/unit/trigger/`. Missing: the LR decisions (OP6-R), ParamSpec bindings, `intent_of_plan`, hot V1/V2, `plan_records.py`, `plan_ports.py`, arm64 goldens. |
| OP7 | Lane E L0 part merged (PR24): `scan_vocab`, `scan_features`, `btc_state`, `surge`, `regime_v1`, `scan_rank`, `tests/unit/scanner/`. Missing: LR-8 (a) (OP7-R), ParamSpec bindings, ADOPT cards, the S5 producer, NIS-C09, GLOSSARY `rgm_`, arm64 goldens. |
| OP1-OP5, OP8-OP14 | Not started anywhere (map; the p10 sync-wip snapshot is superseded). |

Open PRs that matter (all DRAFT):
- #31 `codex/p9-ensemble` (Phase 9, now Claude's lane): edits `src/trader/config/keys.py`, adds `brain_keys.py`.
- #20 `codex/p5-e2-order-state` (Codex, P5): edits `keys.py`; `src/trader/risk/` `engine.py`, `inputs.py`,
  `durable_repository.py`, `durable_state.py`, `market_source.py`, `memory_store.py`, `portfolio.py`, `prepared.py`,
  `resume.py`, `settlement.py`; `src/trader_domain/` `risk_book.py`, `risk_records.py`, `risk_scope.py`,
  `risk_verdict.py`.
- #41 `codex/p5-e15-paper-venue` (Codex, P5): edits `keys.py`, `src/trader/risk/paper_financial.py`,
  `risk_book.py`, `risk_ceilings.py`, `risk_records.py`, `risk_scope.py`, `risk_verdict.py` (and, per the map,
  `adapters/binance/market_client.py`, `market_endpoints.py`, which OP5 edits too).
- #28 `codex/p11-position-management` (Codex, frozen): the LE1/LE2 source (`learn_stats`, `learn_records`,
  `learn_adapt` with ParamSpec). It touches none of the P10 files below.
- #25 `codex/p6-supervisor-runtime` (Codex, P6): the L9 supervisor OP8 needs.
- No open PR touches `plan_vocab.py`, `plan_eval.py`, `arming.py`, `regime_v1.py`, `scan_*.py`, `btc_state.py`,
  `surge.py`, `brain_outputs.py`, `tests/unit/trigger/`, `tests/unit/scanner/` or `docs/GLOSSARY.md`
  (checked #20, #25, #26, #28, #30, #31, #41).
- The MV/KR WIP `667104328` on `origin/claude/preserve-lanes-20261023` (84 files; `stream_seam.py`, transport,
  Bybit stream catalog and codec, Kraken dialect tests) is not on main and has no PR.

## 2. The order

Gates are run by the lead: `C:/Python314/python.exe -I scripts/linux_gate.py gate --label <TASK>`, plus
`linux_gate.py arm64` for OP2, OP3, OP4, OP5, OP6, OP7, OP8, OP11, OP13, the container leg for OP8 and
`linux_gate.py perf` for OP13. Each task: own `claude/` branch off main, a PR, the L12 mutation table, a verified
merge; HANDOFF on the branch with a pointer on main.

### Step 1: NOW (two independent lanes, no hot file, no Codex file)

**1a. OP6-R + OP7-R: the amendment's decisions into the merged Lane E code (one small PR).** This step is my
proposal beyond the lane plan's "OP6/OP7 after LE1/LE2": these changes need neither LE2, OP2 nor OP4, and two of them
(LR-7 items 1 and 4) close fail-open paths that exist on main today (an empty C5 calendar reads "outside every
window"; V6 LE is decided on a lower bound).
- Files: `src/trader_domain/plan_vocab.py`, `plan_eval.py`, `regime_v1.py`; the two docstrings of
  `src/trader_domain/brain_outputs.py` (lines 143 and 382) and the `vol_ratio` wording of `brain_pack.py:17` (LR-1
  addendum: it is a volatility ratio); `tests/unit/trigger/` and its oracle;
  `tests/unit/scanner/test_regime_v1.py`, `test_scanner_properties.py` (SP-7) and `oracles/regime_reference.py`.
- Content: LR-1 (median baseline, B2 VOLUME_RATIO migration restored, B2_SEMANTICS removed); LR-2 (C6 pinned to
  SessionType without UNKNOWN; S5 refused until its producer); LR-3 R-1 without "fresh"; LR-5 (no age check on a
  known side of a continuous stream); LR-6 (S11 is a market condition); LR-7 item 1 (calendar coverage) and item 4
  (BPS/FRACTION exact conversion; lower-bound facts decide GE only); LR-8 (a) (UNKNOWN primary during a lock,
  `FORMULA_TAG` `regime_v1.labels.3`). Kind-table digest re-pinned; HB-01 re-sent.
- Gate label `OP6R` (no arm64 yet: the trigger goldens join ARM64_SPOT_TESTS with OP6-C).
- If the lead keeps the original framing instead, these items move into OP6-C / OP7-C of step 4 unchanged.

**1b. OP2a: the Phase 4 amendments that need no key and no Codex file.** Phase 4 is CLOSED (PR9 merged
`bcdf167c2`), so OP2's "P4 R14 closed" holds. The plan's "OP2 needs OP1" is only the shared registry (`keys.py`);
OP2's L0/risk parts do not need OP1's namespaces (risk.limits.* is not one of them), so OP2a goes first.
- Allowed files: `src/trader_domain/risk_intent.py` (TradeIntent recorded fields: lineage_id, plan_id, budget_class,
  authority_size_factor, not_after_utc_ns, fire_ref_price, adapt_set_id; not in the ti_ hash), `risk_evaluate.py`
  (decide(): the effective risk fraction times authority_size_factor, shrink only), `risk_sizing.py`
  (choose_leverage keeps L_cur in [L*, L_hi] for FAST), `risk_inputs.py` (the DepthFact {value_usd, coverage_bps,
  exact, as_of} input type, exact = false being a LOWER BOUND), `risk_verify.py` if the verifier mirrors them;
  `tests/unit/risk/` (properties into P4's existing property files only).
- Reconcile, never duplicate: K25's `risk.limits.fast.max_open_positions` and `daily_loss_fraction` map onto what
  main already has: `risk_aggregate.FastBudget` (`max_trades`, `daily_loss_fraction`; AggregateRule FAST_POSITIONS
  and FAST_LOSS; P4 AMENDMENTS 6 and 7) and the working limit `CeilingKey.FAST_DAILY_LOSS`. OP2a confirms the
  meanings match and adds no second limit.
- Fence: do NOT edit `keys.py`, `src/trader/risk/inputs.py` or `engine.py` (PR #20), `risk_book.py`,
  `risk_records.py`, `risk_scope.py`, `risk_verdict.py` (PR #20 and #41), `risk_ceilings.py` (PR #41) or
  `src/trader_safebox/**`. If recording the new TradeIntent fields needs `risk_records.py`, or the depth wiring needs
  `src/trader/risk/inputs.py`, that part waits for #20/#41 to merge (or goes to Codex as needs_other_files).
- Left for OP2b (step 2): the FAST factor `risk.limits.fast.risk_fraction_of_normal` (the one K25 value with no home
  on main) and `data.max_age_ms.partial_depth` (1000 ms): both are new keys in `keys.py`.
- Gate label `OP2` plus arm64 once OP2b lands; until then a focused Linux run of `tests/unit/risk`.

### Step 2: after PR #31 merges, in a keys.py slot leased from Codex

**OP1 + OP2b.** `keys.py` is a Codex hot file and PR #31, #20 and #41 all edit it, so this slot is serialised: PR #31
first (it is our own lane), then a lease from Codex (or after #20/#41 merge).
- OP1: `universe.active_set` class H, HUMAN rows only; `set_active_universe` and the RISK_GOVERNOR write role removed;
  the namespaces scan.*, hot.*, warm.*, plans.*, arming.*, fast.*, manage.*, tape.*, oi.* class H, AI NEVER;
  `registry.py`, `config/settings/defaults.export.toml`, `tests/unit/config/*`, `src/trader/sys/preflight/facts.py`.
- OP2b: the two keys above, bound into the OP2a code; then the OP2 gate plus arm64.
- Not in this slot: `plans.fire_margin_ms` (OP11) and the `debate.max_per_day` binding (OP9) wait for their tasks;
  OP1 registers only the namespace rules.

### Step 3: after the MV/KR WIP is reconciled

**OP4 (stream side).** First settle `667104328` (MV/KR lane, owner Claude 85437152): land it as its own MV/KR PR or
drop it file by file; it changes `stream_seam.py`, transport and the Bybit stream catalog that OP4's multi-venue
StreamKinds and subscriptions build on (AMENDMENT 2). Then OP4: ALL_TICKERS, ALL_LIQUIDATIONS, AGG_TRADE,
PARTIAL_DEPTH, DepthFact (with `exact`, LR-7 item 4), TickTap, WarmBooks, WatchControl, the hot tier, strict and
scan-grade decoders, and the LR-5 continuity rule (a StreamGap at every loss of continuity: disconnect, resubscribe,
demotion out of the hot tier, decoder drop, aggTrade id jump). At its start, check whether the new
`trader.marketdata` modules need `scope.py` rows; if so, that is a Codex hot file (needs_other_files or a lease).
Gate `OP4` plus arm64 (decoder and DepthFact goldens appended to ARM64_SPOT_TESTS, serialised by the lead).

### Step 4: after the LE1/LE2 PR merges (lane `claude/le1-le2`; not on origin yet, only its sync-backup)

- **OP7-C**: ParamSpec bindings (LE2), the Knowledge ADOPT cards as zero-weight DATA features, the S5 Donchian-20
  close-break producer and S5 admissible (LR-2), GLOSSARY `rgm_`, `test_scanner_goldens.py` into ARM64_SPOT_TESTS.
  NIS-C09 (the last-seconds flag) needs OP4's hot aggTrade: after step 3. Property file 2 measured on Linux (LR-7
  item 9). Gate `OP7` plus arm64.
- **OP6-C**: ParamSpec bindings (kappa; the max ages, with 70 s as the upper limit of the BTC state age; k_f, which
  unlocks the P1 bar confirm now refused with CONFIRM_NOT_BOUND), `intent_of_plan` with the OP2 fields (needs OP2a
  merged), `test_plan_eval_goldens.py` into ARM64_SPOT_TESTS, property file 1 at most 2 s on Linux (LR-7 item 9). The
  hot V1/V2 forms (LR-7 item 5) need OP4: after step 3. `plan_records.py` and `plan_ports.py` depend on P5 records,
  LE5 and OP10 types (OPE-6 deviation 1), so they land with OP11 (step 6). Gate `OP6` plus arm64.

### Step 5: after PR #25 merges (the L9 supervisor), with OP4 and OP7-C done

**OP8 scout service** (keyless uid 1004, three exchanges, `scout.sock`, barstore, `scan_client`, exact SCOPE-NET
rows, a supervisor row). `scope.py` SCOPE-NET rows and the `deploy/router` supervisor row are Codex hot files /
PR #25 territory: serialised with Codex. Code and gate (`OP8`, arm64, container leg) can finish before phase 5; the
router deploy goes only through `sync_state.py deploy`, and the labelled router soak is a later step on the user's
home network.

### Step 6: after phase 5 closes (P5 E11, E12, E13, E17, E19 and P5-V: PR #20, PR #41 and the rest)

In this order, each on its own gate:
1. **OP3** (needs P5 E19 and OP2): IntentIntake origin PLAN, tx1 PLAN_EXPIRED, the E14 touch reference, the manual
   lock over PLAN, exit reasons group B, outbox events. arm64.
2. **OP5** (needs OP4, P4 R3 and P5 E11; PR #41 also edits `market_client.py`/`market_endpoints.py`): OI poll,
   ratio/basis polls (COIN-M at IP weight 1), TapeWriter, TapeView. arm64.
3. **B16** (Phase 9 lane; needs P5 E17), then **OP9** (needs OP7, OP8, P4 R11 and B16): hot lane, RegimeKeeper
   (S3 token = RegimeReading.primary, LR-8 (a)), BtcWatch (the S1/S2 contract, LR-4), C6 publication (LR-2),
   OppEngine, BrainCandidates (per_day bound to debate.max_per_day, LR-8 (d)), SCOPE-LATER row.
4. **B17** (decisions reach PAPER; needs P5-V), then **LE3** (needs LE1/LE2 and B8), **LE4** (needs P5 and B17),
   **LE5**, **LE6** (learning lane).
5. **OP10** (needs B17, OP6, OP9 and LE3): the DecisionV1 plan block (its form decided here, LR-9), ArmingV1 with the
   AuthorityStatement and objection_level, ReviewV1, the arming cycle (renewal at two thirds), CandidateSink;
   BR-REF-4/6 (log every lead).
6. **OP11** (needs OP3, OP6, OP9, OP10, P5 E11-E13 and LE5): ArmingBook, PlanBook, TriggerEngine, the store migration,
   `plans_wiring.py`, `plan_records.py`/`plan_ports.py`, the LR-4 wiring tests, the LR-5 demotion-gap test, the
   retention memory check (LR-7 item 8). arm64.
7. **OP12** (needs OP11, LE5 and LE6): RuleBook and lineages v1.
8. **OP13** (needs OP12 and the router M0 numbers F02, F05, F06, measured with the user present): FastLane, prepared
   entries, the sbox spare connection, the new `linux_gate.py perf` subcommand; p99 below 1 ms. arm64 and perf.
9. **OP14** (needs OP11-OP13 and LE4): MissedLedger, PathLabeller, views, the AdminApi read verbs, miss reasons
   NO_ROUTE, GATE_REFUSED, GUARD_BLOCKED.
10. **V10**: the gate twice, arm64, perf, every Phase 10 mutation re-run, the scope scan, the report reconciled with
    the code; then the user runs `ctl scan top`, `ctl plans status`, `ctl bench trigger` on the router and approves.
    The formal phase exit also waits for phases 5 and 6 (readme-answers 2026-10-29, answer 1).

## 3. Deviations from the plan's dependency table (section 6.0), with reasons

- OP0 is not a step: its guardrails are on main (section 1).
- OP2 before OP1: OP1 is blocked by the `keys.py` slot (PR #31, #20, #41 and Codex's hot-file ownership), and OP2's
  only coupling to OP1 is that registry; OP2a avoids it and OP2b joins the OP1 slot.
- OP6-R / OP7-R are new: the amendment's decisions as their own small change, possible now (proposal; see 1a).
- OP6 and OP7 are split: the LE2-bound parts after the LE1/LE2 PR, the OP4-bound parts (hot V1/V2, NIS-C09) after
  OP4, `plan_records.py`/`plan_ports.py` with OP11.
- OP8's code may finish before phase 5 (its needs are OP4, OP7 and the L9 supervisor); its router soak may not.
