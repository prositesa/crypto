# LEARNING_RESEARCH - learning loop, Strategy Lab, backtests, promotion

Document ID: LR. Date: 2026-10-08; revised 2026-10-09 (review round: demotion pin LR-44, allocation semantics LR-45, feature-history tags from MI LR-46; second pass: `loosen_direction` register in LR-32, loss-event hold on allocation increases LR-47, SC-D04 pending state). Phase 1 of 20 (M§84): architecture only, no implementation code. Vocabulary: `GLOSSARY.md` (GL), binding. Ids `LR-nn`. Owned: M§28-M§42, M§47, M§49-M§52, M§75, M§76 (evaluation side), A§27-A§29. Other documents are cited by file: `RISK_PORTFOLIO.md`, `AI_PROVIDERS.md`, `EXECUTION.md`, `MARKET_INTELLIGENCE.md`, `TOOLS.md`, `AI_AGENT.md`, `SECURITY.md`. Amended 2026-10-09 to apply the user's answers (`spec/readme-answers.md`, binding); every changed passage is labelled "USER DEPARTURE 2026-10-09" or "ANSWERED 2026-10-09" with its answer row id, and "Amendments 2026-10-09" at the end lists them. Amended 2026-11-26 to the user's decisions of that day (LIVE-CAPITAL-LADDER-AUTO-20261126, NO-UPS-20261126, HOT-TAPE-KEPT-20261126); "Amendments 2026-11-26" at the end lists the changed passages.

Convention: every threshold is a named key; its value sits in a column headed "Proposed default - to be calibrated by evidence" (8.3, 8.5, 14).

Live path (current rule, LIVE-PATH-PAPER-SHADOW-LADDER-20261201). No demo account exists anywhere (RD-Q-29). SHADOW is parallel paper and never touches the real account (SHADOW-PARALLEL-PAPER-20261201). A version reaches real money only through paper, then that shadow book, with no rung skipped upward (INV-13, FIRST-LIVE-EVIDENCE-20261113). Its capital share then follows the automatic capital ladder of section 8 (LIVE-CAPITAL-LADDER-AUTO-20261126): per exchange account, 10% of capital at first once the account reaches 1,000 USD, rising to 25%, 50% and 100%, and the full balance below the band. The AI may set a smaller share, never a larger one, and never above the user's ceiling. The evidence floor, automatic demotion, the demotion pin (LR-44) and the loss-event hold (LR-47) stay. The template numbers of 8.3 and LR-40 to LR-42 are seeds of the mechanism, to be calibrated: they add up to 7 days (OBSERVE_to_PAPER) + 21 days (PAPER_to_SHADOW) + 30 days and 100 trades (SHADOW_to_CONTROLLED_LIVE), about two months, before a new version could reach real money.

## 1. Principles and component map

| ID | Principle |
|---|---|
| LR-01 | No single trade, autopsy, lesson, counterfactual or report changes live behavior. The only path to real money is Strategy Version at stage LAB, then `Promo` gates under the AI-approved `PromotionPolicy`. A hypothesis may start from one trade; promotion evidence may not (M§28) |
| LR-02 | Journal rows are facts. Patterns, lessons and statistics are claims with a validation status; below the floor they are `INSUFFICIENT_DATA` (M§41, E-06) |
| LR-03 | Real, PAPER, SHADOW and hypothetical results live in separate tables (`book`, CF ledger); nothing pools them (INV-16) |
| LR-04 | Evidence is computed by deterministic code from recorded rows; an AI never supplies a metric, label or gate input (INV-13, R-02) |
| LR-05 | Backtests evaluate deterministic Strategy Specs only. AI judgement is evaluated forward-only; a historical replay of an AI is `LEAKY_REPLAY`, excluded from gates (D-12, E-04) |
| LR-06 | Learning is fail-isolated and P4: an outage of `Learn`, `LabCtl` or `LabWorker` never blocks protection, management or entries. `Promo` demotion needs no AI episode and runs under AI_NONE (M§55) |
| LR-07 | REVIEW and RESEARCH episodes have no TRADE or governance tools; they reach governance only through `request_limit_review`, which queues a GOVERN cycle. Research never modifies limits directly (M§38) |
| LR-08 | No profit promise and no performance figure anywhere (M§83) |

| Component | Process | Owns here |
|---|---|---|
| `Learn` | core | `TrainingExample`, autopsies, CF ledger, patterns, lessons, memory, outcome labels, reports |
| `LabCtl` | core | hypotheses, trial ledger, job queue, Strategy Versions, validation orchestration |
| `LabWorker` | lab | backtests, walk-forward, Monte Carlo, pattern scans; `market.db` read-only; returns hashed result files, never writes the database |
| `Promo` | core | evidence snapshots, gate evaluation, vs_champion, promotion, demotion, policy pinning |

```mermaid
flowchart LR
  TC["TRADE_COMPLETED"] --> TE["TrainingExample"]
  TE --> AU["Autopsy: REVIEW cycle"]
  ND["NO_TRADE, rejected and OBSERVE intents"] --> CF["CF ledger: counterfactual marks"]
  AU --> PV["Pattern and lesson validation"]
  CF --> PV
  PV --> HY["Hypothesis: RESEARCH cycle"]
  HY --> LAB["Lab pipeline on LabWorker"]
  LAB --> SV["Strategy Version at stage LAB"]
  SV --> PR["Promo gates: PAPER, SHADOW, CONTROLLED_LIVE, FULL_LIVE"]
  PR --> MEM["Memory and playbook read through tools"]
  PR -->|"demotion triggers"| SV
```

The M§28 chain maps to the nodes as: TRADE and RECORD (2), ANALYZE and IDENTIFY CAUSE (3, 5, 11), GENERATE HYPOTHESIS (6.1), BACKTEST to VALIDATE (6, 8), VERSION (7), PROMOTE and LIVE (8). Only the last step touches real money, only through the SHADOW to live gate (FIRST-LIVE-EVIDENCE-20261113), at the capital share of the automatic ladder (8 intro), and only while `live_authorized`; every earlier node writes records or acts in virtual books.

## 2. Trade record as training example (M§47, A§27)

`TrainingExample`: one per trade in any book (key `trade_id`, field `book`), append-only; corrections are new versions. OBSERVE intents are not trades and enter the CF ledger (4). `Learn` builds it at `TRADE_COMPLETED` from OMS rows, the decision log, Evidence Pack refs and a point-in-time statistics snapshot.

| Group | Fields (M§47) |
|---|---|
| Context | `evidence_pack_hash`, `regime_entry`, `regime_exit` (RegimeState), multi-timeframe summary ref, Opportunity score and breakdown |
| AI analysis | advisor output refs (market, bull, bear, risk, execution, portfolio) with stance and raw and calibrated confidence; `decision_id`; debate ref |
| Decision | thesis, invalidation, planned stop, target and R, reason codes, `limit_set_version`, `strategy_version_id`, `stage`, `book` |
| Execution | decision-time bid/ask, intended vs filled price, slippage fraction, fees with `commissionAsset` and quote-converted amount, funding paid, decision-to-fill latency, partial-fill and reject counts (BX-DC-04, BX-DC-21) |
| Result and path | PnL (decimal string), R, fraction of equity, holding time, `exit_reason`; MFE, MAE, time to MFE from the mark-price series; post-exit excursion over `learn.post_exit_window_h` (filled later, flag `PATH_COMPLETE`) |
| Attribution, comparison | `primary_cause`, `secondary_causes[]`, `loss_class`, lesson refs; statistics of the same setup, regime and version as of decision time, frozen |
| Provenance | per role: `provider_id`, model, `cli_version`, `episode_id`, `instructions_version`; `quality_flags[]` (stale-data NTC windows, DEGRADED state, reconciliation incidents) |

A§27 journal mapping: Market, Setup, Evidence = Context + AI analysis; Thesis, Entry, Stop, Target, Risk, Decision = Decision; Execution = Execution; Outcome = Result and path; Mistakes, Lesson = Attribution.

LR-09: knowledge-at-decision fields are frozen at decision time; post-trade fields are separate; the Lab reads training data only through the as-of reader (6.4). LR-10: rows with `quality_flags` are kept and excluded from statistics unless a query overrides, so a data-quality window never silently feeds a claim.

## 3. Autopsy engines (M§29, M§30, A§28)

`TRADE_COMPLETED` queues a REVIEW cycle (P4) for LIVE, PAPER and SHADOW trades. `TRADE_REVIEWER` runs Form A on an Evidence Pack built from the `TrainingExample`; a local model is allowed (D-33). With `learn.autopsy.two_pass`, pass 1 sees only point-in-time groups and scores thesis quality, evidence use and risk plan; it is stored before pass 2 sees result and path and assigns causes. This limits outcome bias.

| Cause class | Codes (GL 2.9) | Check |
|---|---|---|
| C1 code-verifiable | `SLIPPAGE`, `EXECUTION_FAILURE`, `DATA_QUALITY`, `BAD_POSITION_SIZE`, `RISK_ERROR`, `EXCESSIVE_LEVERAGE`, `STOP_TOO_TIGHT`, `STOP_TOO_WIDE`, `EARLY_EXIT`, `OVERTRADING`, `NEWS` | Code tests: modelled vs realized slippage (`learn.autopsy.slip_excess_fraction`); OMS/Recon incidents and NTC windows; realized risk vs the sizing function of the stored limit-set version (`RISK_PORTFOLIO.md`); MAE and post-exit excursion (`learn.autopsy.early_exit_R`); trade-count baseline per regime; `NEWS_EVENT` proximity. A code verdict overrides the AI |
| C2 judgement with evidence test | `WRONG_REGIME`, `FALSE_BREAKOUT`, `LIQUIDITY_TRAP`, `TREND_REVERSAL`, `LATE_ENTRY`, `ABNORMAL_VOLATILITY` | The AI cites evidence fields; code checks them against the record (regimes, re-entry into range, spread/depth change, ATR extension, volatility percentile). Contradicted proposals are stored `UNVERIFIED` |
| C3 judgement | `BAD_ENTRY`, `BAD_EXIT`, `INSUFFICIENT_CONFIRMATION`, `AI_REASONING_ERROR`, `NORMAL_LOSS`, `UNKNOWN` | Low weight in aggregates. `NORMAL_LOSS` only if every C1 check is clean; `UNKNOWN` is a valid answer |

LR-11: `loss_class` = GOOD_LOSS iff pass-1 process score is at least `learn.autopsy.good_process_score`, realized R is within plan plus `learn.autopsy.loss_overrun_R`, no C1 incident exists, and `primary_cause` is in `learn.autopsy.good_loss_causes`; otherwise BAD_LOSS. The system targets BAD_LOSS, not all losses (M§29). LR-12: one autopsy has no effect beyond its record; per-cause counts and BAD_LOSS rates per version, setup, regime, provider and model are claims subject to sections 5 and 11.

**Winning-trade autopsy (M§30).** Triggered at R at least `learn.autopsy.win_significance_R`, plus a random audit sample (`learn.autopsy.win_sample_fraction`) so learning is not limited to large wins. Same record shape, `outcome=WIN`. Fields: why it worked (thesis vs path), regime, setup, confirmation, liquidity, timeframe alignment (MI), entry quality (position in bar range, MAE over planned risk), exit quality (capture ratio = realized R over MFE R), `left_on_table_R`, `taken_too_early` (code test), luck check (result without the single largest bar or news event).

## 4. Missed-opportunity and counterfactual engines (M§31, M§32)

Intake: every NO_TRADE decision on an Opportunity or watch (not only those followed by a large move: selection bias, R-03); rejected or clipped intents; OBSERVE-book intents; a sample of non-escalated Opportunities (`learn.cf.unescalated_sample_fraction`); candidates a strategy detector fired but the AI vetoed (spec-only baseline, which measures the value of the AI overlay).

**Construction, fixed at record time so hindsight cannot shape it.** Entry = first executable price after the decision (opposite side of the book plus modelled slippage); a LIMIT counterfactual fills only if price trades through by `learn.cf.limit_through_ticks`. Stop = the AI's stop, else the spec stop rule at decision time. Exit = first touch of stop, target or spec exit, or the horizon `learn.cf.horizon_h`. Costs = the Lab cost model. Outputs: hypothetical R, MFE, MAE, time to first touch, `significant_move` (favourable excursion at least `learn.cf.significant_move_atr` x ATR). Marks are written after the horizon with `ledger=CF`, `hypothetical=true`.

| M§31 question | Aggregate metric (interval, or INSUFFICIENT_DATA) |
|---|---|
| Was avoiding correct? | share of NO_TRADE with hypothetical R below zero after costs |
| Confidence too low? | stated confidence vs hypothetical outcome (calibration hook, 11.3) |
| Confirmation too strict? | hypothetical expectancy grouped by missing-confirmation reason code (`AGENT.WAIT_FOR_TRIGGER`, `AGENT.INSUFFICIENT_EVIDENCE`) |
| Regime misunderstood? | outcome by regime label at decision vs at horizon |
| Risk/reward miscalculated? | planned vs realized hypothetical R/R |

LR-13: `cf_*` tables never join real PnL except in a report section labelled HYPOTHETICAL, and every display states the optimism bias (no market impact, assumed fills). LR-14: CF marks are evidence only for the OBSERVE to PAPER gate (operational readiness), never for later gates.

## 5. Pattern discovery and statistical validation (M§33, M§42)

A `PatternSpec` is a deterministic detector over MI feature ids (detectors belong to `MARKET_INTELLIGENCE.md`). Seeds are the 13 families of M§33 (`pattern_family`: BREAKOUT_VOLUME, LIQUIDITY_SWEEP_REVERSAL, EXTREME_FUNDING_REVERSAL, OI_EXPANSION_CONFIRM, OI_EXPANSION_REJECT, VOLUME_DIVERGENCE, MOMENTUM_EXHAUSTION, VOL_COMPRESSION_EXPANSION, SUPPORT_RECLAIM, RESISTANCE_REJECTION, TREND_CONTINUATION, FAILED_BREAKOUT, STRUCTURE_SHIFT). Systematic search tries conjunctions of at most `lab.pattern.max_conditions` features; every test is a trial in the ledger.

| Stage | Test | Failure |
|---|---|---|
| V0 events | de-duplicate overlapping signals (spacing at least the horizon); count independent events `n` and `n_eff` | INSUFFICIENT_DATA below floor |
| V1 effect | mean net R vs a matched baseline (same regime, volatility bucket, symbol, random times, `lab.pattern.baseline_draws`), stationary-bootstrap interval (LR-M02) | UNVALIDATED |
| V2 multiplicity | Benjamini-Hochberg (LR-M06) at `lab.fdr_alpha` over all patterns tested in the run; best-of-N haircut (6.3) | UNVALIDATED |
| V3 confirmation | rule registered beforehand, applied to a later untouched window | UNVALIDATED or REFUTED |
| V4 robustness | sign agreement over `lab.pattern.min_symbols` symbols and both time halves; cost stress | REGIME_SPECIFIC or UNVALIDATED |
| V5 regime split | effect per regime tag with a per-regime floor | REGIME_SPECIFIC |

Statuses: INSUFFICIENT_DATA, UNVALIDATED, SUPPORTED (V0-V2), VALIDATED (V0-V4), REGIME_SPECIFIC, DEGRADED (10), REFUTED, EXPIRED. LR-15: only VALIDATED or REGIME_SPECIFIC patterns may be Strategy Spec building blocks, and a pattern reaches LIVE only inside a promoted version; this is the "validated before LIVE use" of M§33. LR-16: `inv.evidence.min_n_floor` (class C, section 14) is the minimum number of independent observations for any displayed estimate. `Promo` evaluates every gate with `max(policy value, floor)`; `set_promotion_policy` is not rejected for a lower value (the AI owns appetite), but the lower value has no effect.

## 6. Strategy Lab (M§34, M§35, M§75, A§29)

### 6.1 Hypothesis and Strategy Spec

`Hypothesis` (`hyp_`, `propose_hypothesis`): falsifiable statement, mechanism, predicted sign and horizon, data and universe plan, success criteria, origin refs, `kind` in {STRATEGY, PARAMETER, PROMPT_OR_TOOL_PROPOSAL}. It is hash-chained into the trial ledger before any job runs (pre-registration). The third kind is a note for the human maintainer with no deployment path (A§29).

**Strategy Spec** (defined here) is data, never code: a JSON document in a closed grammar of MI feature ids, operators, stop and exit primitives and parameter bounds. A new primitive is a software release, i.e. human-approved maintenance (A§29). Illustrative; ids invented.

```json
{"spec_v":1,"strategy_id":"brk_vol","hypothesis_ref":"hyp_...","side":"LONG",
 "universe":{"rule":"active_set"},"timeframes":["15m","1h"],
 "setup":{"all":[{"f":"range_break","tf":"15m","p":{"lookback":"$lb"}},
                 {"f":"vol_ratio","tf":"15m","op":">","v":"$vr"},
                 {"f":"regime.primary","op":"in","v":["BREAKOUT","UPTREND"]}]},
 "entry":{"type":"MARKET","after":"candle_close"},"stop":{"f":"atr_stop","p":{"mult":"$sm"}},
 "exits":[{"f":"target_R","v":"$tr"},{"f":"time_stop_bars","v":"$tb"}],
 "params":{"lb":[20,60],"vr":[1.2,3],"sm":[1,3],"tr":[1.5,4],"tb":[8,48]},
 "agent_profile":{"prompt_bundle":"v3","routing":"default","ensemble":"SINGLE"}}
```

The `agent_profile` (existing prompt bundle, routing, ensemble) cannot be backtested (LR-05). The Lab gate therefore certifies the deterministic spec only; spec plus AI overlay is certified forward, because PAPER and SHADOW book results are those of the whole version. The comparison with spec-only candidates (4) is a diagnostic of overlay value in the strategy report, not gate evidence (LR-14).

### 6.2 Pipeline and mandatory evidence (M§35, E-03)

```mermaid
flowchart TD
  H["Hypothesis registered in trial ledger"] --> S["Spec from closed grammar"]
  S --> TV["Search on TRAIN, select on VALIDATION"]
  TV --> OOS["TEST segment: counted look"]
  OOS --> WF["Walk-forward"]
  WF --> PS["Parameter stability"]
  PS --> MC["Monte Carlo and cost stress"]
  MC --> RB["Random-entry baseline and multiplicity haircut"]
  RB --> G{"Promo gate LAB to PAPER"}
  G -->|"pass"| P["Stage PAPER"]
  G -->|"fail"| R["REJECTED, evidence kept"]
```

| Item | Method | Evidence key in `promo.gate.lab_to_paper.require` |
|---|---|---|
| Periods | chronological TRAIN, VALIDATION, TEST with purge and embargo of at least the longest holding horizon (LR-M11); TEST is looked at once per lineage, each look recorded; after `lab.max_test_looks` it is burned and a newer segment is used | `oos_expectancy_lcb_R` |
| Walk-forward | rolling `lab.wf.train_days`, `.test_days`, `.step_days`; parameters chosen only inside train; concatenated out-of-sample result | `wf_positive_window_fraction`, `wf_degradation_ratio` |
| Parameter stability | grid neighbourhood of radius `lab.stability.radius`; an isolated peak fails | `param_stability_ratio` |
| Costs | fees, slippage, funding, stressed by `lab.slip.stress_multiple` | `stress_expectancy_lcb_R` |
| Monte Carlo, drawdown | stationary bootstrap of the R sequence (`lab.mc.draws`, `lab.mc.mean_block_trades`), cost and parameter perturbation, protection-failure injection; drawdown and time under water at `lab.ref_risk_fraction` | `mc_drawdown_pctl_fraction` |
| Regime | expectancy per regime tag with a per-regime floor | `regime_coverage` |
| Baseline, multiplicity | permutation test against random entries with the same exits and frequency; best-of-N haircut from the lineage trial count; reality check across the family | `baseline_p`, `dsr_min`, `pbo_max` |
| Leakage | canary tests (6.4) | `leakage_flags` equal to zero |

### 6.3 Overfitting controls

Every run, failed ones included, is a trial. The haircut uses Deflated Sharpe, Probability of Backtest Overfitting and the reality-check family (LR-M03..LR-M05); suitability at our sample sizes is REQUIRES_VERIFICATION (G-RV-12). Also: at most `lab.max_free_params` free parameters; the simpler spec wins ties; a result tied to one regime is REGIME_SPECIFIC (M§35). Results are in R; equity curves use the fixed `lab.ref_risk_fraction`, so versions compare without the AI's current limits.

### 6.4 Backtest engine (M§75)

| Aspect | Design (basis) |
|---|---|
| Data | 1m klines from `market.db`, aggregated with the MI code; a bar is usable only after close (klines are identified by open time, BX §13 V); mark-price klines for stops per `workingType` (BX-ALG-03 V); the `markPriceKlines` dump is listed (MI 3.2, V listing), per-symbol depth REQUIRES_VERIFICATION (MI-P11) |
| Feature history (LR-46) | `MARKET_INTELLIGENCE.md` owns the data: every feature carries `FEATURE_HISTORY` in {FULL, PARTIAL, FORWARD_ONLY} (MI-D09, catalogue 7.2) and its covered span per symbol; the Lab reads both from MI, assumes neither and repeats no history figure of its own. Live REST reach limits only what polling collects; the bulk archives at `data.binance.vision` that MI 3.2 lists extend it (listing read 2026-10-09 by MI, V as a listing; contents unread until MI-P05). MI 3.2 corrects the earlier reading of BX-DC-19 (one-month open interest, 30-day ratios, three dump types) |
| Point-in-time universe | daily `exchangeInfo` snapshots (status, filters, brackets, `onboardDate`, BX-FLT-01 V); delisted-symbol history availability REQUIRES_VERIFICATION, so results carry `SURVIVORSHIP_RISK` until shown otherwise |
| No look-ahead | features come from the live `Intel` code (one implementation); the reader returns only rows closed at or before t; decision at close t, order at t+1 open plus latency. CI canaries: a spec reading future data is rejected; shuffled labels show no edge; a time-reversed run does not reproduce results |
| Fills, latency | MARKET: next-bar open plus slippage model. LIMIT: fills only if price trades through by `lab.fill.through_ticks`, size capped at `lab.fill.max_participation` of bar volume (partial fills). Point-in-time tick, step and minimum notional rounding (BX-FLT-02, BX-DC-17). Delay distribution `lab.latency_ms.*`, replaced by measured PAPER and LIVE values; AI latency is not modelled |
| Stops | stop and target in one bar: stop first. Stop-market fills at the worse of trigger and next price (gaps) plus stress slippage. A resting stop has no pre-trigger margin check and can end REJECTED (BX-ALG-02, BX-ALG-08 V), so Monte Carlo injects protection failures |
| Fees, funding | fees from account `commissionRate` and `feeTier` snapshots with BNB-discount conversion (BX-ACC-10, BX-ACC-11 V; no fee figure asserted here). Funding from historical `fundingRate` rows (limit 1000 per call, weight 0, shared 500 per 5 minutes per IP) charged at each funding timestamp on positions open then; interval may be 8, 4 or 1 hour (BX-FND-01..03 V) |
| Liquidation | approximate isolated-margin liquidation from brackets (BX-ACC-05 V); a path crossing it before the stop is a `LIQUIDATION_PATH` failure. Formula undocumented (BX-ACC-08 RV); the live exchange value stays authoritative |
| Sizing, determinism | the Risk Engine's pure sizing and clip functions as a shared module (`RISK_PORTFOLIO.md`); each run stores `data_manifest_hash`, `code_version`, `cost_model_version`, `seed`, `spec_hash`, result hash |

LR-17: Lab and live share feature, sizing and cost code, so train/serve skew is prevented structurally. LR-18: a cost-model update from real fills (8.4) re-runs affected candidates; old results keep their `cost_model_version` and are not pooled with new ones. LR-19: jobs (`run_backtest`, `run_simulation`, `get_job_result`) run as separate CPU-only `LabWorker` processes at below-normal priority (`lab.max_parallel_jobs`, `lab.job_timeout_s`), paused during RECOVERING (no battery pause: no UPS or battery state exists, NO-UPS-20261126); `core` ingests the hashed result file (single writer, D-17). Vector work uses numpy 2.5.3 (cp314 win_amd64 wheel, PKG-10 V); pandas is not required (PKG-11 RV, D-35); scipy was not assessed (REQUIRES_VERIFICATION). LR-20: `run_simulation` in the Lab is an execution-model sweep (fees, slippage, latency, reject rates); fault-injection replay on `SimExchange` is a test activity (`DEPLOYMENT_DESKTOP.md`). LR-46 (feature-history tags, derived from MI and never typed): a Strategy Spec carries the worst `FEATURE_HISTORY` among the features it reads. All FULL: no tag. Any PARTIAL: `DATA_WINDOW_LIMITED`; the Lab uses only the covered span of each such feature and symbol, the result states that span, and a gate whose `min_days` exceeds it cannot pass on Lab evidence, so the spec needs forward evidence. Any FORWARD_ONLY: `FORWARD_ONLY_FEATURES`; MI-D09 excludes these from backtest and Lab-based promotion evidence (reading LR-A10), so the Lab yields no gate evidence for the spec and it can gather evidence only forward in the virtual books (route: OQ-LR-6). Until MI-P05 confirms a PARTIAL span, the covered span is the locally collected window plus checksum-verified downloaded files. Tags are re-derived when MI revises a span; results computed under different spans are not pooled (as LR-18).

## 7. Strategy version control (M§36, A§29)

Ids per GL 2.13 (content-addressed). `StrategyVersion` fields: identity (`strategy_version_id`, `parent_id`, `created_by`, `content_hash`); change (`spec_diff`, `agent_profile_diff`, `reason` with hypothesis and evidence refs); evidence (job ids and `EvidenceSnapshot` ids per stage; backtest, out-of-sample, paper, shadow and live results are computed pointers, never typed values); risk characteristics (R and MAE quantiles, holding time, trade frequency); supported regimes; known weaknesses (auto-appended from DEGRADED claims and BAD_LOSS aggregates, plus Research Analyst text); append-only `StageRecord` list; derived playbook for `get_playbook`.

LR-21: versions are immutable; any change is a new version at stage LAB. MINOR = parameter values inside declared bounds or a routing change; MAJOR = changed setup, entry, stop or exit logic, or a different prompt bundle. LR-22: a version at a live tier cannot be edited; limits are not part of a version. LR-23: A§29 holds for code and prompts: the AI changes only data (Strategy Specs, hypotheses, limits, policy); new detectors, tools, CLI versions and prompt text are human-approved maintenance. The A§29 step "Human Approval" is replaced, for data-only versions, by `Promo` under the AI-approved policy (UD-17(6)); this is a recorded departure.

## 8. Champion/Challenger and automatic promotion (M§37, M§52, M§53, M§76, UD-17(6))

**Live capital share: the automatic capital ladder (LIVE-CAPITAL-LADDER-AUTO-20261126; it replaces the full-share readings of the RD-Q-29 clarification of 2026-10-09 and of ONE-LIVE-RUNG-20261113 for the capital share).** A version enters real money only after its OBSERVE, PAPER and SHADOW gates (FIRST-LIVE-EVIDENCE-20261113). Its equity share c (LR-45) follows the ladder of its exchange account: (1) once the account's reference capital reaches 1,000 USD, real money starts at c = 0.10, the first rung (P4 `risk.limits.controlled_live_capital_fraction` 0.10), and steps up to 0.25, 0.50 and 1.00 by itself when the code criteria of the step pass (BT21 of the Phase 12 plan: at least 45 days and 100 live trades at the current rung, live LCB95 >= 0 at real costs, drawdown <= 10% of E_base, slippage model error <= 0.25, zero incidents and no loss event) and the brains' discussion does not object (the brains can delay a step, never force one); (2) a step down is immediate; after a drawdown the ladder restarts at 0.10; (3) below the band the account trades its full balance, c = 1.00 (readme row 'The bot trades with the full available balance', 2026-10-16): the ladder starts at 1,000 USD and the full balance returns only below 950 USD, so a small gain, loss or USDT/USD move cannot flip the size tenfold; (4) the rung is SYSTEM-owned runtime state, never an AI or SYSTEM configuration row, and the user's step criteria are HUMAN `promo.live.ladder.*` keys; (5) the AI policy may set a smaller share (a TIGHTEN, INV-05), never a larger one. A version at either live tier (CONTROLLED_LIVE, FULL_LIVE) sizes at the account's current rung, or at the smaller share its policy sets. No demo account exists (RD-Q-29), so the first real fills come at the first rung (or at the full balance below the band) and calibrate the cost model from then on (8.4). Kept as written: the evidence floor, automatic demotion, LR-44 and LR-47 (a step up waits for the end of any loss event).

### 8.1 Comparison (M§37)

Champion = the version holding the real book at the highest live stage; Challenger = a version in LAB, PAPER or SHADOW under comparison; a candidate strategy (M§34) is a version that passed PAPER to SHADOW. The comparison is paired and model-equalised: both see the same Opportunity stream and period, and the Champion's trades are re-marked with the SHADOW fill model, so differences come from decisions, not fill luck (the Champion's real fills are judged by the slippage criterion).

| Metric | Role | Computation |
|---|---|---|
| Expectancy R, profit factor | primary | paired difference per Opportunity or day, stationary-bootstrap interval at `promo.ci_level` |
| Sharpe, Sortino | reported, never gated alone | daily book returns, annualisation 365 (24/7 market), interval shown |
| Maximum drawdown, tail risk | veto | upper bound vs Champion on stage-book equity (reference sizing in LAB); CVaR at `promo.tail_q`, worst-k trades |
| Volatility, stability | veto | sd of R; fraction of rolling windows with positive expectancy |
| Slippage and fee drag, regime robustness | veto | fraction of gross R lost; worst regime lower bound with per-regime floor |

LR-24: PROMOTE only if (a) every veto metric of the Challenger is no worse than the Champion's by more than the margin in `promo.gate.vs_champion.noworse_metrics`; (b) a primary metric improves with the lower bound of the paired difference above `promo.gate.vs_champion.min_improvement`; (c) the data are paired as above. M§37's example (Sharpe and return up, drawdown far up) fails (a). With no Champion, absolute gates alone apply. Several Challengers: Holm step-down (LR-M07), at most `promo.max_concurrent_challengers`; a promoted Challenger shares allocation per `promo.handover.*` (reading in LR-45), and summed live allocation stays within the current limits (GL 2.3): each live version has its own c, and the account-wide rows of the limit set bound the sum (`RISK_PORTFOLIO.md` RK-S7).

### 8.2 Evaluation by `Promo`

```mermaid
flowchart TD
  T["Trigger: promo.eval_interval_s, TRADE_COMPLETED, STRATEGY_EVALUATION"] --> P["Pin PromotionPolicy version for the open window, then apply active demotion pins (tighter value per key, LR-44)"]
  P --> D{"Dwell and cooldown met, pinned values"}
  D -->|"no"| H0["HOLD: PROMO.DWELL_NOT_MET"]
  D -->|"yes"| E["EvidenceSnapshot: code-produced rows only"]
  E --> F["Floors: max of policy value and inv.evidence.min_n_floor"]
  F --> C["Evaluate each criterion with promo.ci_level bounds"]
  C --> V{"vs_champion required"}
  V -->|"yes"| W["Paired comparison 8.1"]
  W --> X{"All criteria pass in promo.persistence_windows consecutive evaluations"}
  V -->|"no"| X
  X -->|"no"| H1["HOLD or REJECT with failing criteria"]
  X -->|"yes"| LE{"Move raises c while a loss event is active (LR-47)"}
  LE -->|"yes"| H2["HOLD: criterion loss_event_inactive failed, persistence count kept"]
  LE -->|"no"| A["Audit row first, then stage change, STAGE_PROMOTED, Notify, dashboard"]
```

LR-25: the snapshot excludes `LEAKY_REPLAY`, hypothetical rows (except for the OBSERVE gate), quality-flagged rows and rows of books the gate does not name. A missing policy key returns `SYS.POLICY_INCOMPLETE` and nothing is promoted. A criterion may be waived by the explicit value `NOT_REQUIRED`; the waiver is recorded and classed LOOSEN; floor-protected items (n, interval) cannot be waived. LR-26: upward moves go to the next rung only (INV-13; LAB may enter PAPER directly); live tiers also need `live_authorized` and the entry-gate prerequisites; allocation is applied by the Risk Engine as the equity share c of LR-45 (sizing base and the version's own exposure caps, `RISK.LIMIT_STAGE_ALLOCATION`), not as a clip on exposure rows alone; a move that raises c waits for the end of any loss event (LR-47).

### 8.3 Starting template (the AI reviews and adopts it through `set_promotion_policy`)

Keys are `promo.gate.<from>_to_<to>.<suffix>`; all keys are required. Slippage error = relative error of mean slippage, modelled vs reference: the recorded-book walk in PAPER and SHADOW, real fills in LIVE (8.4).

| Gate | Proposed default - to be calibrated by evidence: `min_trades`, `min_days`, `min_distinct_regimes` | `min_expectancy_lcb_R` | `max_drawdown_fraction` | `max_slippage_model_error` | `max_unresolved_incidents` | Evidence from |
|---|---|---|---|---|---|---|
| LAB_to_PAPER | 200, 365, 3 | 0.0 (out-of-sample, stressed costs) | 0.20 (reference sizing) | NOT_REQUIRED | 0 | Lab jobs |
| OBSERVE_to_PAPER | 30, 7, 1 | NOT_REQUIRED | NOT_REQUIRED | NOT_REQUIRED | 0 | OBSERVE CF marks (readiness only) |
| PAPER_to_SHADOW | 50, 21, 2 | -0.10 | 0.15 | 0.50 | 0 | PAPER book |
| SHADOW_to_CONTROLLED_LIVE | 100, 30, 2 | 0.0 | 0.12 | 0.35 | 0 | SHADOW book plus `vs_champion`; this gate stands before every version's first real-money order (FIRST-LIVE-EVIDENCE-20261113) |
| CONTROLLED_LIVE_to_FULL_LIVE | 100, 45, 2 | 0.0 | 0.10 | 0.25 | 0 | LIVE book at the current rung. This is the per-version gate of the AI-authored promotion policy (class A). The automatic capital ladder's step criteria are BT21's HUMAN `promo.live.ladder.*` keys with the same numbers (LIVE-CAPITAL-LADDER-AUTO-20261126) |

| Key | Proposed default - to be calibrated by evidence |
|---|---|
| `promo.ci_level`, `promo.persistence_windows`, `promo.eval_interval_s` | 0.95, 3, 86400 |
| `promo.gate.lab_to_paper.require` | `oos_expectancy_lcb_R` 0.0; `wf_positive_window_fraction` 0.6; `wf_degradation_ratio` 0.5; `param_stability_ratio` 0.6; `stress_expectancy_lcb_R` 0.0; `mc_drawdown_pctl_fraction` 0.30 (95th percentile); `baseline_p` 0.05; `dsr_min` 0.95; `pbo_max` 0.20; `leakage_flags` 0 |
| `promo.gate.vs_champion.noworse_metrics`, `.min_improvement` | drawdown, tail CVaR, fee/slippage drag, stability, regime robustness at margin 0.10 relative; 0.0 R on the lower bound |
| `promo.min_dwell_s.PAPER`, `.SHADOW`, `.CONTROLLED_LIVE` | 604800, 1209600, 1814400 |
| Live capital share c (`RISK_PORTFOLIO.md` RK-40, `E_base = c x E_acct`: LR-45) | Not a `promo.*` policy key: the rung of the automatic capital ladder (8 intro), 0.10, 0.25, 0.50 or 1.00 for an account of 1,000 USD or more and 1.00 below the band; the first rung is P4 `risk.limits.controlled_live_capital_fraction` 0.10; the AI policy may only lower c |
| `promo.tail_q`, `promo.max_concurrent_challengers`, `promo.handover.champion_share` | 0.05, 2, 0.5 until the Challenger completes its CONTROLLED_LIVE dwell; the handover reads against the current rung of the automatic capital ladder (LR-A6) |

**LR-45 (allocation cap is an equity share; closes RQ-05 of `RISK_PORTFOLIO.md` and, with LR-47, RK-AS6).** For a version at a live tier, c is its live share (8 intro): the account's current ladder rung, or a smaller share its policy sets; `E_base = c x E_acct`, with `E_acct = min(totalWalletBalance, totalMarginBalance)` (RK-40). The Risk Engine sizes on `E_base`, so c scales the realized risk of every trade and not only the exposure caps:

| Quantity (RK-L row) | Bound at tier T |
|---|---|
| Planned loss per trade (L01) | at most `f_eff x c x E_acct` |
| Position and symbol notional (L03, L04) | at most `L03 x c x E_acct`, and the symbol cap likewise |
| The version's own gross notional (L05), open risk (L06) | at most `c x L05 x E_acct`, `c x L06 x E_acct` (`q_stage`, `RISK.LIMIT_STAGE_ALLOCATION`) |
| Account-wide rows (L07, L08, L11 to L13) | unchanged: on E_acct and on the whole account, never rescaled by c |

Reading c as a multiplier on L05 and L06 alone is wrong: at the first rung, c = 0.10, it would leave `f_eff x E_acct` as the risk per trade, ten times the intended value. A version without a live tier (PAPER, SHADOW) has c = 1 (RK-40), so its rows are at full-tier sizing and its R-based evidence stays comparable across tiers while the money at risk is not. Stage-book drawdown (8.1, 8.3, 8.5) of a live tier is taken on `E_base` plus the version's cumulative net PnL, so one fraction means the same relative loss at c = 0.10 and at c = 1. Handover reading (LR-A6): while a Challenger is in its CONTROLLED_LIVE dwell, the Champion's effective c is its current ladder share x `promo.handover.champion_share`. If `f_eff x c x E_acct` or the notional bound falls below exchange minimums, Risk returns `RISK.SIZE_BELOW_MINIMUM`, never rounding up (RK-45); the tier then produces no real fills and no cost calibration (8.4, LR-A7). Under the ladder c is 0.10, 0.25, 0.50 or 1.00 for an account of 1,000 USD or more and 1.00 below the band (LIVE-CAPITAL-LADDER-AUTO-20261126), so the formula applies at every rung and to any lower share a policy sets (a TIGHTEN, INV-05). Acceptance test: LR-T02.

**LR-47 (no allocation increase inside a loss event; the loss-state half of RK-AS6 and the allocation half of RQ-07; Promo invariant, class C key `inv.promo.loss_event_hold`, no tool or role can switch it off).** A move that gives a version a larger c, or a first live c, takes effect only while no loss event of `RISK_PORTFOLIO.md` RK-28 is active (a daily or weekly latch, a breach with its grace or breach action running, or loss state). The moves are: promotion into CONTROLLED_LIVE or FULL_LIVE; a step up of the capital ladder; the end of a handover that returns the Champion to its full ladder share (LR-A6); a raised `promo.handover.champion_share` reaching a live version. `Promo` reads the loss-event flags from `risk_state`, read-only (LR-A11); it never computes them and never accepts them from an AI. While a loss event is active the verdict is HOLD with the named criterion `loss_event_inactive` failed (a criterion row of the `PromotionRecord`, not a new `PROMO` code); the version keeps its stage, its current c and its dwell, and the allocation applied stays at the value in force before the event. The persistence count of the other criteria is not reset, and the move is made at the first evaluation after release at which they still pass. A lower c (demotion, a ladder step down, a TIGHTEN of the share, the start of a handover) applies at once (INV-05), and demotion never waits for a release. Reason: `E_base = c x E_acct`, so a larger c raises the absolute risk per trade by the same factor (LR-45), while RK-53 compares fractions of `E_base` and would not catch it; a gate pass that coincides with losses elsewhere in the account must not become a path to larger size after losses (M§26, M§44). The hold delays and does not cap: after release a promotion proceeds under the policy of LR-30. Cost, stated plainly: loss state lasts until a new closed-equity high (RK-53), so a version that qualifies can wait as long as the account stays below its last closed high; promotion is slower by design. Acceptance test: LR-T04.

### 8.4 PAPER and SHADOW evidence (M§76, evaluation side)

PAPER and SHADOW rows carry the PaperBroker's modelled latency, slippage, fees, partial fills and rejects (model owned by `EXECUTION.md`) and are pooled with neither each other nor LIVE. A realism audit compares modelled slippage with a book-walk reference from the recorded depth at decision time and tracks reject and partial-fill rates. SHADOW does not add real equity, margin or adapter calls (SHADOW-PARALLEL-PAPER-20261201). The earlier sentence that SHADOW added real equity, margin, fee tier, filters and adapter validation is superseded. Neither rung sees queue position, own market impact or stress liquidity, and demo is not used to calibrate fills (BX-DC-20). USER DEPARTURE 2026-10-09 (RD-Q-29): no Binance demo account exists at all, so nothing exchange-side calibrates the cost model before real money; the fills of PAPER and SHADOW stay modelled. Real fills first exist at the first live rung (10% of capital for an account of 1,000 USD or more, the full balance below the band; 8 intro); they update the cost model (LR-18) and feed the slippage criterion of each ladder step (8.3).

### 8.5 Demotion, rollback and records

| Trigger | Keys (`promo.demote.`) | Proposed default - to be calibrated by evidence | Action |
|---|---|---|---|
| Drawdown at the stage book | `drawdown.soft_fraction`, `.hard_fraction` | 0.08, 0.15 | one rung; PAPER |
| Expectancy degradation (CUSUM against the lower bound accepted at the last gate, LR-M09) | `expectancy.arl0_trades` | 200 | one rung |
| Execution incident | `exec_incidents.max`, `.window_days` | 1, 30 | one rung |
| Protection failure (INV-01 emergency close) | `protection_failures.max` | 1 | PAPER |
| Loss of provider diversity | `aal.max_hours` below AI_FULL | 72 | one rung |
| Data-quality failure | `dq.max_hours` | 12 | one rung |
| Slippage error vs real fills | `slip_error` | 0.50 | one rung |

The Action column is `promo.demote.<trigger>.action`. LR-27: demotion is immediate, deterministic, needs no AI episode, uses no persistence window and cannot raise risk anywhere (INV-05). Open positions of the demoted version follow `promo.demote.open_positions_policy`: MANAGE_ONLY (default: no new entries by the version; positions run under protection and reduce-only AI management) or FLATTEN_AFTER at `promo.demote.flatten_after_s` (86400; exit reason `STAGE_DEMOTION`). Cooldown `promo.cooldown_s.after_demotion` (1209600); re-promotion uses only rows recorded after the demotion, and the values that govern this version's cooldown, dwell and re-promotion gate are fixed by the demotion pin (LR-44). Retirement after `promo.retire.max_demotions` within `promo.retire.window_days` (3, 90). LR-28: every step writes the audit row first (INV-20), then acts, then emits `STAGE_PROMOTED` or `STAGE_DEMOTED`, notifies and updates the dashboard; a demotion also wakes GOVERN, whose changes reach the demoted version only as LR-44 allows (a TIGHTEN at once, a LOOSEN after the pin horizon). For a live version the capital ladder steps down at once on a drawdown or failed criteria, and after a drawdown it restarts at the first rung, 0.10 (LIVE-CAPITAL-LADDER-AUTO-20261126). A demotion to SHADOW or PAPER ends real entries.

**LR-44 (demotion pin; Promo invariant, class C key `inv.promo.demotion_pin`, no tool or role can switch it off).** At every DEMOTE verdict `Promo` stores the policy version in force as the version's demotion pin, with the horizon `t_demote + max(C, D)`, where C = `promo.cooldown_s.after_demotion` and D = `promo.min_dwell_s.<stage entered>` (0 where that stage has no dwell key), both read from the pinned policy. "In force" means the ACTIVE version: a LOOSEN or MIXED version is PENDING for `sec.gov.loosen_effect_delay_s` while the current version governs (SECURITY 6.3, SC-D04 rule 3), and the pin stores the ACTIVE one. Until the horizon, every evaluation of that version (re-promotion gates, dwell, cooldown, demotion triggers, retirement, allocation) uses, per `promo.*` key, the tighter of the pinned value and the current value, with "tighter" as in the LR-32 register (a key missing from the register counts as LOOSEN on any change, so its pinned value applies). A key absent from the pinned policy takes the current value. The pin is a durable `demotion_pin` row (`ARCHITECTURE.md` AR-S-20), written in the same step as the audit row of the demotion (LR-28) and reloaded at restart, so a restart inside the horizon keeps it.

| Case | Effect on the demoted version |
|---|---|
| Later version TIGHTENs a key, including the GOVERN cycle woken by this demotion | applies at once (the tighter value is the current one). A MIXED version is PENDING as a whole (SC-D04 rule 3), so to act at once the AI submits a separate TIGHTEN |
| Later version LOOSENs a key (cooldown or dwell falls, a `min_*` or `ci_level` falls, a threshold or allowance rises, a criterion becomes NOT_REQUIRED) | accepted, audited and flagged; ACTIVE after the SC-D04 delay and then in force for other versions under LR-30; for this version the pinned value stays until the horizon |
| Second demotion inside the horizon | adds a pin; the tighter-of rule runs across all active pins and the horizon is the latest |
| Horizon elapsed | the current policy applies in full, including the floor `inv.evidence.min_n_floor` and "rows recorded after the demotion" |

Every evaluation record lists the pins used and each key where a pin overrode the current value; replay from stored ids reproduces the verdict. The pin does not delay or edit the policy: the new version is created, audited and notified as usual, and SECURITY.md 6.3 (rule 2: a TIGHTEN or NEUTRAL version is effective at once) is untouched. It removes one coupling only: a single incident can no longer change both the live behavior of a version and the net that reacted to it within the window in which that version is judged again. Acceptance test: LR-T01.

`PromotionRecord` (`prm_`): version id, from and to stage, trigger, pinned policy id and version, active demotion pins and the keys they overrode, `EvidenceSnapshot` id (`evs_`), per-criterion rows (name, required, floor applied, observed, bound, pass), waivers, verdict (PROMOTE, HOLD, REJECT, DEMOTE), actor SYSTEM, audit seq, allocation applied. HOLD evaluations are stored compactly. `StageRecord` = the append-only transition rows of a version.

## 9. The promotion policy (UD-17)

**Authoring and approval.** A GOVERN cycle starts at first RUN when no policy exists, on schedule, on `STAGE_DEMOTED` or on `request_limit_review`. `RISK_GOVERNOR` reads `get_promotion_policy`, `get_strategy_report`, research evidence and the objections of `RISK_ANALYST` and `PORTFOLIO_ANALYST`, then calls `set_promotion_policy` with keys, rationale and evidence references. Core validates structure only (a gap returns `SYS.POLICY_INCOMPLETE`), writes the audit row first (INV-20), creates a new immutable version, classes it from the per-key directions of the LR-32 register as BOOTSTRAP, TIGHTEN, NEUTRAL, LOOSEN or MIXED, and emits `POLICY_CHANGED` (status PENDING or ACTIVE), Notify and the dashboard with loosening flagged. TIGHTEN, NEUTRAL and BOOTSTRAP are effective at once; a LOOSEN or MIXED version needs a code-written evidence record of a matching class and becomes ACTIVE only after `sec.gov.loosen_effect_delay_s`, while the current version keeps governing (SECURITY 6.3, SC-D04 rules 3, 4, 6). Under UD-17, approval is this successful call; there is no human approval step. The guardrails of D-09 (GOVERN cycles only, rationale and evidence mandatory) apply. ANSWERED 2026-10-09 (RD-Q-06, RD-Q-10): the user adopted procedural guardrails only (changes in dedicated cycles with rationale and evidence; a loosening waits a short delay with notification), no numeric cap on the AI's authority, and the optional per-step slew cap stays OFF.

LR-29: a policy version is immutable and append-only; an edit is a new version. LR-30 (gate pinning): an evaluation window pins the ACTIVE policy version in force when it opens; a change applies to windows opened afterwards, so a LOOSEN never re-grades past or in-flight evidence. TIGHTEN of demotion triggers and allocation caps applies immediately because it only reduces risk. A demotion adds a per-version pin: a window of the demoted version opened before its pin horizon uses, per key, the tighter of its own policy version and the pinned values (LR-44), so a LOOSEN made after the incident cannot re-grade that version in the meantime. LR-31: while `live_authorized` is true the same rules hold; the GO LIVE package is a snapshot (GL 1.4), and later versions are notified and shown as "changed since GO LIVE". LR-32 (fixed `loosen_direction` register, below: the declaration that SECURITY SC-R03 and SC-R07 assign to this document, and the definition of "tighter" in LR-44). A change in the LOOSEN direction is a LOOSEN, the reverse is a TIGHTEN, a version with both is MIXED, a version whose values all equal the current ones is NEUTRAL (the pure cancel), and a key missing from the register is a LOOSEN on any change (fail-safe). LR-33: a deterministic `policy_strength` indicator (keys looser than this template, effective minimum sample sizes) appears on the dashboard and in the GO LIVE package.

**LR-32 register (`loosen_direction` of every class A `promo.*` key; GL 1.7 lists patterns, this table fixes the direction, and a key added later needs a row before it can be written).**

| Key | LOOSEN when |
|---|---|
| `promo.ci_level`, `promo.persistence_windows`, `promo.eval_interval_s`, `promo.min_dwell_s.<stage>`, `promo.cooldown_s.after_demotion`, `promo.gate.<g>.min_trades`, `.min_days`, `.min_distinct_regimes`, `.min_expectancy_lcb_R`, `promo.gate.vs_champion.min_improvement` | the value falls (for `min_expectancy_lcb_R` and `min_improvement`, falls includes becoming more negative) |
| `promo.gate.<g>.max_drawdown_fraction`, `.max_slippage_model_error`, `.max_unresolved_incidents`, the margin of `promo.gate.vs_champion.noworse_metrics`, `promo.tail_q`, `promo.max_concurrent_challengers`, `promo.handover.champion_share`, `promo.retire.max_demotions` | the value rises |
| `promo.gate.lab_to_*.require`, lower-bound items: `oos_expectancy_lcb_R`, `wf_positive_window_fraction`, `wf_degradation_ratio`, `param_stability_ratio`, `stress_expectancy_lcb_R`, `dsr_min` | the value falls |
| `promo.gate.lab_to_*.require`, upper-bound items: `mc_drawdown_pctl_fraction`, `baseline_p`, `pbo_max`, `leakage_flags` | the value rises |
| `promo.demote.<trigger>` thresholds (`drawdown.soft_fraction`, `.hard_fraction`, `expectancy.arl0_trades`, `exec_incidents.max`, `protection_failures.max`, `aal.max_hours`, `dq.max_hours`, `slip_error`), `promo.demote.flatten_after_s` | the value rises |
| `promo.demote.exec_incidents.window_days`, `promo.retire.window_days` | the value falls (fewer events are counted) |
| `promo.demote.<trigger>.action` | the action changes from PAPER to one rung |
| `promo.demote.open_positions_policy` | FLATTEN_AFTER becomes MANAGE_ONLY |
| any criterion, or a member of `noworse_metrics` or `.require` | it becomes NOT_REQUIRED or is removed |

The live capital share is not a `promo.*` key, so it has no row: the ladder rung is SYSTEM runtime state that code steps, and the AI may only lower the share (LIVE-CAPITAL-LADDER-AUTO-20261126). An evaluation adds to `promo.persistence_windows` only if at least `promo.eval_interval_s` separates it from the previous counted one; evaluations woken by `TRADE_COMPLETED` or `STRATEGY_EVALUATION` refresh the record and add no count, which is why a shorter interval is a LOOSEN. Direction conventions that rest on a reading (`wf_degradation_ratio`, `promo.tail_q`) are LR-A9. Acceptance test: LR-T05.

**Residual risk, stated plainly (GL 1.5).** The AI authors the gates that decide which strategies receive real money and also the limits those strategies trade under. A hallucination, an injected instruction in news text or a miscalibrated model can loosen both together; pinning (LR-30) stops retroactive re-grading, and the demotion pin (LR-44) keeps a loosening made after an incident from re-promoting the demoted version before its horizon, but neither stops permissive values. After the horizon, and for every version that was not demoted, a loosened policy applies in full, loosened demotion thresholds included (a loosening is evidence-gated, delayed, rate-limited and flagged per SC-D04, and not capped in magnitude: ANSWERED 2026-10-09 (RD-Q-10), the optional slew cap of Q-SC-02 stays OFF by the user's answer). The pin is per version: a changed spec or agent profile is a new version (LR-21) with no pin, so a loosened policy can still promote a re-submitted variant of a demoted strategy; the variant starts at LAB with empty evidence and climbs every rung under the policy of each window it opens, and what limits this is the same evidence floor, not the pin. LR-47 stops a promotion from raising size inside a loss event; it does not stop one outside it. Outside the AI remain: the statistical floor (class C), rung order, code-computed evidence, automatic demotion, the capital ladder (the AI may only lower the share), the funded capital, exchange-side constraints and protection, withdrawals disabled, GO LIVE (one press on the safe-box page, P17 FN4-GOLIVE of PLAN-SIMPLIFY-P17-P20-APPROVED-20261126; at isolation level L1 with no second factor, by the user's decision of 2026-10-09, RD-Q-17/18/19 resolution) and STOP LIVE. Under the automatic capital ladder an account of 1,000 USD or more places its first real orders at 10% of capital; below the band the account trades its full balance, and only the funded capital limits its first real losses. Statistical gates lower but do not remove the chance that a lucky strategy is promoted: among many tested lineages some pass by chance, and the haircuts of 6.3 reduce this without eliminating it. In the worst case the loss is bounded by the funded capital, not by anything in this document. The human remedy is STOP LIVE.

## 10. Regime-change detection and knowledge decay (M§39, M§40)

| Signal | Method | Output |
|---|---|---|
| Outcome drift | CUSUM on per-trade R per version and pattern (LR-M09) | `DRIFT_SUSPECTED`; for live tiers the demotion trigger of 8.5 |
| Input drift | PSI and two-sample KS of feature distributions, recent vs reference, per regime (LR-M10) | flag |
| Regime-mix shift | chi-square on `RegimeState.primary` frequencies and transition rates | flag; consumes `REGIME_CHANGED` |
| Cost drift | slippage, spread, fee drag vs the cost model | cost-model update (LR-18) |
| Judgement drift, structure break | provider-cell calibration and accuracy; rolling correlation and volatility break per cluster | to ProvPerf (R-08); to `RISK_PORTFOLIO.md` |

LR-34 (action ladder): (1) the claim becomes DEGRADED and `get_setup_statistics` shows long, medium and recent side by side; (2) `LEARNING_EVENT` kind `DRIFT_SUSPECTED` and a RESEARCH cycle; (3) variants go through the Lab and PAPER; (4) live effect only through `Promo` demotion and the AI's own GOVERN cycle. "Reduce confidence" (M§39) means an annotation visible to the AI and to gates, never an automatic change of size or limits. Cooldown `learn.drift.cooldown_s`.

LR-35 (decay): long window = all rows since the claim began; medium `learn.window.medium_days`; recent `learn.window.recent_days`; current belief = time-weighted estimate with half-life `learn.half_life_days` and `n_eff` by Kish (LR-M08). A conclusion needs sign agreement between weighted and long estimates (E-07, R-08). If recent disagrees with long, only a significant change-point test (`lab.changepoint.alpha`) justifies overriding (DEGRADED or REGIME_SPECIFIC); otherwise flag `RECENT_ONLY`, which cannot satisfy a gate. Long-term rows are never deleted; decay changes weights. No observation for `learn.expire_days` gives EXPIRED.

## 11. Learning memory, statistical validation, provider hooks (M§41, M§42, M§9, M§48)

### 11.1 `MemoryRecord` and lessons

Fields: identity (`pattern_id` or `lesson_id`, `pattern_family`, `conditions` spec ref, `strategy_version_id`, `books`); sample (`n`, `n_eff` per window: long, medium, recent, weighted); statistics (win rate with Wilson interval LR-M01, average win R, average loss R, expectancy R with interval, maximum drawdown R, CVaR R, skew, excess kurtosis, quantiles, trimmed mean); per-regime rows; interval level and width (statistical, not the AI's confidence); `validation_status`, `last_observed_ts_utc_ns`, `as_of`. LR-36: when `n` or `n_eff` is below the floor or the interval half-width exceeds `learn.max_ci_halfwidth_R`, the record returns `INSUFFICIENT_DATA` with counts only and no rate (M§41); every displayed rate shows its interval. M§42's items are covered by these fields and by stages V0-V5 and 6.2.

Lessons: `CANDIDATE` (`write_lesson`, roles TR and RA; hidden from ENTRY contexts), then `SUPPORTED` (at least the floor of independent observations, counterfactuals included, passes Benjamini-Hochberg), then `VALIDATED` (confirmed on later untouched data), then `APPLIED` (embodied in a new Strategy Version at LAB), or `REFUTED`, `EXPIRED`. LR-37: `get_lessons` returns SUPPORTED and VALIDATED with status and `n`; ENTRY Evidence Packs include only statuses at or above `learn.lessons.min_status_for_entry_context`. A lesson holds no numeric parameter that overrides a spec, the limit set or the Risk Engine. Advisory context is the AI's memory (A§11), not a behavior change; deterministic behavior changes only through `Promo` and GOVERN.

### 11.2 Methods register

Literature methods, not exchange or provider facts. "Bibliographic" = the record was seen in web-search summaries in this session; formulas were not read.

| ID | Method | Tag |
|---|---|---|
| LR-M01 | Wilson score interval (proportions) | REQUIRES_VERIFICATION (textbook, not re-read) |
| LR-M02 | Stationary bootstrap, Politis and Romano, JASA 1994 | VERIFIED bibliographic; block length REQUIRES_VERIFICATION |
| LR-M03 | Deflated Sharpe Ratio, Bailey and López de Prado, J. Portfolio Management 2014 (SSRN 2460551) | VERIFIED bibliographic; formulas REQUIRES_VERIFICATION |
| LR-M04 | Probability of Backtest Overfitting, Bailey, Borwein, López de Prado, Zhu, J. Computational Finance (SSRN 2326253) | VERIFIED bibliographic; formulas REQUIRES_VERIFICATION |
| LR-M05 | Reality Check, White, Econometrica 2000; Superior Predictive Ability, Hansen, JBES 2005 | VERIFIED bibliographic (Hansen via secondary summaries) |
| LR-M06 | False discovery rate, Benjamini and Hochberg, JRSS B 1995 | VERIFIED bibliographic |
| LR-M07 | Step-down test, Holm, Scand. J. Statistics 1979 | VERIFIED bibliographic |
| LR-M08 | Kish effective sample size, (sum w)^2 / sum w^2 | REQUIRES_VERIFICATION |
| LR-M09 | CUSUM sequential test, Page, 1954 | REQUIRES_VERIFICATION (not searched) |
| LR-M10 | Population stability index, two-sample KS | REQUIRES_VERIFICATION (PSI is an industry heuristic) |
| LR-M11 | Purge and embargo between time-series segments, López de Prado, Advances in Financial Machine Learning, 2018 | REQUIRES_VERIFICATION (from knowledge) |

### 11.3 Provider performance hooks (data model owned by `AI_PROVIDERS.md`)

| Hook | Produced by, when | Consumer |
|---|---|---|
| `OutcomeLabel` (`lbl_`) per scorable task: regime at horizon (MI classifier), direction or barrier outcome, adverse-excursion bound, risk flag, probability outcome | `Learn` label job, code only (R-02), after horizon plus `learn.label.embargo_s` | ProvPerf (accuracy, Brier, ECE) |
| Counterfactual labels for NO_TRADE and rejected cases | CF ledger, with the CF mark | ProvPerf (R-03) |
| Pairing key (Evidence Pack hash, `request_id`) and cell key (provider, model, `cli_version`, task type, regime bucket) on every label row | at episode completion and with the label | paired comparison (R-04), R-06, R-09 |
| Trade attribution per role | `TRADE_COMPLETED`; trade PnL is not used to rank providers (R-01) | ProvPerf |

`Learn` emits `LEARNING_EVENT` kind `LABELS_READY`. Accuracy, calibration maps and routing belong to `AI_PROVIDERS.md`.

## 12. Research schedule and reports (M§38, M§49-M§51)

| Cadence | Trigger | Work | Output |
|---|---|---|---|
| Continuous | `Intel`, no AI | features, regime, events | `REGIME_CHANGED` and others |
| After every trade | `TRADE_COMPLETED` | REVIEW: `TRADE_REVIEWER` | `Autopsy`, labels |
| Pattern analysis | `learn.pattern.interval_h` | `LabWorker` scan, then `RESEARCH_ANALYST` reads results | pattern updates, hypotheses |
| Daily, weekly | `learn.report.daily_utc`, `.weekly_utc` | RESEARCH: `RESEARCH_ANALYST`, `NEWS_ANALYST`, `MARKET_ANALYST` (Form A) | daily report, weekly review |
| Monthly | `learn.report.monthly_utc` | deep evaluation: walk-forward re-run of every non-retired version on the current cost model, drift summary, provider-cell review, `policy_strength` summary | monthly evaluation |
| Event-driven | `REGIME_CHANGED`, `STRATEGY_EVALUATION`, `STAGE_DEMOTED` | targeted RESEARCH | investigation notes |

LR-38: all research is P4 and dropped first under scarcity (O-05); a skipped report is recorded `SKIPPED_BUDGET`, never fabricated, and one combined catch-up follows. LR-39: numbers come from a deterministic `ReportBuilder`; narrative comes from `RESEARCH_ANALYST` in Form A on those numbers with the grounding check (INV-18). Sections are tagged `[REAL]`, `[PAPER]`, `[SHADOW]`, `[HYPOTHETICAL]`. No benchmark appears in text an AI sees (INV-17); the dashboard adds benchmark panels outside the AI path. External-provider episodes get R and fractions only (D-28). Reports are hashed; `REPORT_READY` follows.

| Report | Template (every number from `ReportBuilder`, split by book) |
|---|---|
| Daily (M§50) | market overview, BTC and ETH analysis, regime changes (regime vector, volatility, funding, OI, liquidations labelled SAMPLE, per-timeframe views); major opportunities and decisions; current positions (R, protection status, stage); today's trades, wins, losses and loss causes with BAD_LOSS and GOOD_LOSS counts; missed opportunities `[HYPOTHETICAL]`; strategy and AI provider performance with intervals or INSUFFICIENT_DATA; weaknesses; new hypotheses; risk status (limit utilisation, drawdown, limit-set and policy changes in 24 hours) |
| Weekly (M§51) | total trades; win rate (Wilson); profit factor (gross win R over gross loss R); expectancy and average R with intervals; maximum drawdown (peak-to-trough of book equity); Sharpe and Sortino (daily book returns, annualisation 365, intervals, flagged unreliable below the floor); fees and slippage (R and fraction of gross R); best and worst setup and regime (ranked by lower bound among cells above the floor, never by point estimate); strategy degradation (DEGRADED list, stage changes, policy changes with the LOOSEN list); AI accuracy (label-based cells) |
| Monthly (M§49) | the deep evaluation of the schedule above |

## 13. Never learn by gambling (M§52)

LR-40: no real order exists to gather information; real money is reached only through the rung order and the SHADOW to CONTROLLED_LIVE gate (FIRST-LIVE-EVIDENCE-20261113), and discovery runs offline (Lab, CF ledger) or in virtual books. The staged form of M§52 ("never learn by gambling") is the automatic capital ladder (LIVE-CAPITAL-LADDER-AUTO-20261126): an account of 1,000 USD or more places its first real orders at 10% of capital, and an account below the band trades its full balance; there is no demo stage (RD-Q-29); the ban on exploratory orders stays. LR-41: "need more data" is not an entry rationale; a Decision that enters while carrying `AGENT.INSUFFICIENT_EVIDENCE` is inconsistent and refused at intake (hook for `TOOLS.md`), and the correct outcome is NO_TRADE with a watch. LR-42: CONTROLLED_LIVE is not exploration; it admits only a version that passed SHADOW under the pinned policy (FIRST-LIVE-EVIDENCE-20261113), with the ladder share as the equity share c of LR-45 (risk per trade, notional and exposure all scale by c) and automatic demotion, and its real fills calibrate the cost model (the only source of real fill data). This tier can lose real money: at the first rung (c = 0.10) the share bounds the first real losses of an account of 1,000 USD or more; below the band the account trades its full balance and the funded capital is the bound (LIVE-CAPITAL-LADDER-AUTO-20261126). LR-43: allocation rises only on a gate pass, never on a loss streak or for information, and demotion only lowers it (INV-05); provider exploration (R-05) acts on code-labelled tasks, never on trade size.

## 14. Configuration register

Class C = code constant; class H = human or installer, AI NEVER (GL 2.14); class A keys are in 8.3 and 8.5.

| Keys | Class | Proposed default - to be calibrated by evidence |
|---|---|---|
| `inv.evidence.min_n_floor` | C | 30 independent observations (a refusal floor, not a sufficiency level; interval coverage at this n is checked in the learning-engine phase, G-RV-12) |
| `inv.promo.demotion_pin` | C | ON: a code constant with no off switch. The horizon is not a key of its own: it derives from the pinned `promo.cooldown_s.after_demotion` and `promo.min_dwell_s.<stage>` (LR-44) |
| `inv.promo.loss_event_hold` | C | ON: a code constant with no off switch. A move that raises c waits for the end of a loss event (LR-47); the loss-event definition is RK-28 and is not a key here |
| `learn.autopsy.two_pass`, `.slip_excess_fraction`, `.early_exit_R`, `.good_process_score`, `.loss_overrun_R`, `.good_loss_causes`, `.win_significance_R`, `.win_sample_fraction` | H | true, 0.25, 1.0, 0.6, 0.25, [NORMAL_LOSS, TREND_REVERSAL, NEWS, ABNORMAL_VOLATILITY], 1.0, 0.2 |
| `learn.post_exit_window_h`, `learn.cf.horizon_h`, `.significant_move_atr`, `.limit_through_ticks`, `.unescalated_sample_fraction` | H | 24, 24, 2.0, 1, 0.1 |
| `learn.window.medium_days`, `.recent_days`, `learn.half_life_days`, `.expire_days`, `learn.drift.cooldown_s`, `learn.max_ci_halfwidth_R`, `learn.label.embargo_s` | H | 90, 14, 60, 180, 86400, 0.5, 60 |
| `learn.pattern.interval_h`, `learn.lessons.min_status_for_entry_context`, `learn.report.daily_utc`, `.weekly_utc`, `.monthly_utc` | H | 24, VALIDATED, 00:15, Monday 00:30, day 1 01:00 |
| `lab.pattern.max_conditions`, `.baseline_draws`, `.min_symbols`, `lab.fdr_alpha`, `lab.changepoint.alpha` | H | 3, 1000, 3, 0.10, 0.05 |
| `lab.max_test_looks`, `lab.wf.train_days`, `.test_days`, `.step_days`, `lab.stability.radius`, `lab.max_free_params` | H | 1, 180, 30, 30, 1 grid step, 6 |
| `lab.slip.stress_multiple`, `lab.fill.through_ticks`, `.max_participation`, `lab.ref_risk_fraction`, `lab.latency_ms.p50`, `.p95` | H | 2.0, 1, 0.05, 0.005, 300, 1500 (until measured) |
| `lab.mc.draws`, `lab.mc.mean_block_trades`, `lab.max_parallel_jobs`, `lab.job_timeout_s` | H | 5000, 5, 2, 3600 |

## 15. Acceptance tests owned here

Phase numbers follow M§84. Each test runs on synthetic data and the `SimExchange`/`PaperBroker` fakes; none touches an exchange or a credential.

| ID | Phase | Test | Pass condition |
|---|---|---|---|
| LR-T01 | 16 | Demotion pin (LR-44). V holds CONTROLLED_LIVE under complete policy P1; a protection failure demotes it to PAPER; a complete policy P2 changes every key in its LOOSEN direction (cooldown 0, dwell 0, `min_*` and `ci_level` lowered, demotion thresholds and allowances raised, caps raised, criteria NOT_REQUIRED where permitted) and P2 becomes ACTIVE (SC-D04 delay and interval elapsed); V is re-evaluated at once on a synthetic snapshot that passes P2 and fails P1 | verdict HOLD (`PROMO.DWELL_NOT_MET`); the record names P1 as pin and lists each overridden key; the same snapshot one second after the horizon passes under P2, still subject to `inv.evidence.min_n_floor` and to rows recorded after the demotion. Variants: (a) P2 tightens a gate and it applies at once; (b) mixed P2 resolves per key by the LR-32 direction; (c) a second demotion inside the horizon adds a pin; (d) a version W with no pin is graded under P2; (e) replay from stored ids reproduces every verdict; (f) a `set_promotion_policy` call carrying `inv.promo.demotion_pin` is refused with `SYS.CLASS_VIOLATION`; (g) a restart between the demotion and the horizon reloads the `demotion_pin` row and the verdict is unchanged; (h) a MIXED P2 is PENDING as a whole and the version stays under the tighter-of rule, while a separate TIGHTEN applies at once; (i) a key missing from the LR-32 register keeps its pinned value |
| LR-T02 | 16 | Tier risk against formula (LR-45). For c in {the ladder rungs 0.10, 0.25, 0.50 and 1.00, a random grid of values in (0, 1]} and random equity, stop distance, cost inputs and a fixed limit set, run the Risk Engine sizing function and record the realized planned loss, notional, version gross notional and open risk of each tier | planned loss at most `f_eff x c x E_acct`; notional at most `L03 x c x E_acct`; version gross at most `c x L05 x E_acct`; version open risk at most `c x L06 x E_acct`; c = 1 equals the no-tier result; a mutant that scales only L05 and L06 fails; the same bound holds on the recorded planned loss of every trade of a simulated CONTROLLED_LIVE tier run on `SimExchange` |
| LR-T03 | 12 | Feature-history tags (LR-46). Specs built from FULL only, from one PARTIAL, and from one FORWARD_ONLY feature, with spans and `FEATURE_HISTORY` supplied by a stubbed MI | tags none, `DATA_WINDOW_LIMITED` with the stated span, `FORWARD_ONLY_FEATURES` with no Lab gate evidence; changing the stubbed span changes the tag and the result hash without pooling old results |
| LR-T04 | 16 | Loss-event hold (LR-47). A stubbed `risk_state` reports, in turn, a daily latch, a weekly latch, a breach in grace, a breach action running and loss state alone; a version passes every other criterion of SHADOW_to_CONTROLLED_LIVE, another of CONTROLLED_LIVE_to_FULL_LIVE; a third meets the criteria of a ladder step up; a Champion's handover ends | each move is HOLD with `loss_event_inactive` failed; stage, c and the planned-loss bound of LR-T02 stay at the pre-event values; the persistence count is intact; after the stub reports no loss event the move is made at the first evaluation at which the other criteria still pass; a demotion and a ladder step down apply during the event; `inv.promo.loss_event_hold` in a `set_promotion_policy` call is refused with `SYS.CLASS_VIOLATION` |
| LR-T05 | 16 | Direction register (LR-32). Property test over every key row of 8.3, 8.5 and the register, with random value pairs (a, b), and policies that move some, all or no keys | direction(a to b) is LOOSEN iff direction(b to a) is TIGHTEN, equal values give NEUTRAL; mixed policies are MIXED; every key of 8.3 and 8.5 has a row; a key absent from the register is LOOSEN on any change; a shorter `promo.eval_interval_s` is LOOSEN, and evaluations closer together than the interval add at most one persistence count between them |

The tests and the ladder: LR-T01, LR-T02 and LR-T04 use the ladder rungs and shares below them (an AI TIGHTEN), because LR-45 and LR-47 apply at every rung (LIVE-CAPITAL-LADDER-AUTO-20261126). No test depends on a demo account (all run on synthetic data and the fakes, as stated above).

## Spec coverage

| M§ | A§ | Section |
|---|---|---|
| 28 | 28 | 1 (LR-01, loop table), 3, 8.5 (LR-44), 9 (LR-30, LR-32 register) |
| 29, 30 | 28 | 3 (LR-11, LR-12) |
| 31, 32 | | 4 (LR-13, LR-14) |
| 33 | | 5 (LR-15, LR-16) |
| 34, 35 | 29 | 6.1-6.3 |
| 36 | 29 | 7 (LR-21..LR-23) |
| 37 | | 8.1 (LR-24), 8.3 (LR-45 handover reading, LR-47) |
| 38 | 29 | 6.1, 12, LR-07 |
| 39, 40 | | 10 (LR-34, LR-35) |
| 41, 42 | | 5, 11.1, 11.2 |
| 47 | 27 | 2 (LR-09, LR-10) |
| 49, 50, 51 | | 12 (LR-38, LR-39) |
| 52 (staged form kept by the automatic capital ladder, LIVE-CAPITAL-LADDER-AUTO-20261126; no demo, RD-Q-29) | | 13 (LR-40..LR-43), 8 intro, 8.3 (LR-45, LR-47), 8.5 (LR-44), 9 (LR-32 register), 15 (LR-T01, LR-T02, LR-T04, LR-T05) |
| 26, 44 (not departed from; read through RISK_PORTFOLIO RK-28, RK-53) | | 8.3 (LR-47), 15 (LR-T04) |
| 75 | | 6.4 (LR-17..LR-20, LR-46), 15 (LR-T03) |
| 76 (evaluation side) | | 8.4 |
| 9, 48 (hooks only); 14, 53, 83 (used) | | 11.3; 2 and 5; 8; LR-08 |

## Assumptions and REQUIRES_VERIFICATION

Assumptions: LR-A1 the setups the Lab tests fit the closed Spec grammar (GL A-06), otherwise only forward evidence exists. LR-A2 `learn.*` and `lab.*` are class H: the AI cannot tune the evidence procedure (GL A-08). LR-A3 template values (8.3, 14) are seeds the AI may replace (UD-17); trade frequency is unknown, so some gates may take long. LR-A4 available history covers few market cycles; regime coverage is reported, never assumed. LR-A5 learning episodes use subscription budget at P4; no volume is asserted (GL A-03). LR-A6 `promo.handover.champion_share` multiplies the Champion's current ladder share while a Challenger is in its CONTROLLED_LIVE dwell: the Champion/Challenger handover reads against the current rung of the automatic capital ladder (LIVE-CAPITAL-LADDER-AUTO-20261126); P4's `risk.limits.controlled_live_capital_fraction` 0.10 is the first rung for accounts of 1,000 USD or more, and P4's hard limits bound the account. LR-A7 with small funded capital, `f_eff x c x E_acct` may fall below exchange minimums, so a rung would trade rarely or never and give no real fills. The ladder limits this: below the band an account trades its full balance (c = 1.00), and c = 0.10 applies only once the account reaches 1,000 USD (LIVE-CAPITAL-LADDER-AUTO-20261126); what remains is the account-level `f_eff x E_acct` against exchange minimums. LR-A8 the pin horizon (LR-44) uses the dwell of the stage the demotion enters, so a demotion to PAPER is pinned for the longer of cooldown and PAPER dwell; with the template values that is the 14-day cooldown; a stage without a dwell key counts as dwell 0. LR-A9 two directions in the LR-32 register rest on a reading: `wf_degradation_ratio` is read as the minimum retained out-of-sample fraction (a lower-bound item), and `promo.tail_q` as "a larger quantile sees less of the tail" (LOOSEN when it rises); if the Phase 12 or Phase 16 design defines either the other way, the register row flips with it and LR-T05 is re-run. LR-A10 MI-D09 says FORWARD_ONLY features "cannot enter backtest or promotion evidence" while MI 3.2 says they serve OBSERVE, PAPER and SHADOW evidence; LR-46 reads the first as excluding Lab evidence for `LAB_to_PAPER` and the second as allowing forward rows of the virtual books at later gates, and asks MI to align the wording of MI-D09 (as OQ-LR-6). LR-A11 `Promo` can read the RK-28 loss-event flags from `risk_state`; `RISK_PORTFOLIO.md` lists `Promo` as a source of stage and allocation for the Risk Engine and not as a reader of `risk_state`, so this read path is a requirement on RISK_PORTFOLIO.md and ARCHITECTURE.md; without it LR-47 cannot hold and no allocation increase is made.

| ID | REQUIRES_VERIFICATION item | Closes by |
|---|---|---|
| LR-RV-01 | Floor 30 and suitability of bootstrap, Benjamini-Hochberg, Holm and haircut methods at our sample sizes (G-RV-12) | synthetic-data coverage study, learning-engine phase |
| LR-RV-02 | Formulas of LR-M01..LR-M11 (only bibliographic records seen) | read sources before implementation |
| LR-RV-03 | Only what MI has not yet confirmed: contents, columns, granularity and per-symbol start dates of the `metrics`, `bookDepth` and `bookTicker` dumps (MI-P05) and REST/dump kline depth per symbol (MI-P11), which fix the covered spans behind LR-46; delisted-symbol history (not an MI item) | MI-P05, MI-P11 (market-data phase); delisted history by data probe |
| LR-RV-04 | Liquidation-price formula (BX-ACC-08); exchange value stays authoritative | BX-PROBE-20 |
| LR-RV-05 | pandas cp314 wheel (PKG-11); scipy not assessed | VP-08 |
| LR-RV-06 | Fill and slippage model fidelity until real fills exist; Futures demo fidelity is NOT_APPLICABLE (USER DEPARTURE 2026-10-09, RD-Q-29: no demo account exists) | the first live fills (at the first ladder rung, or the full balance below the band), LR-18 |
| LR-RV-07 | Meaning of fill commission field `n` and BNB-discount accounting (BX-LIF-03) | BX-PROBE-11, BX-PROBE-13 |
| LR-RV-08 | Local-model conformance for `TRADE_REVIEWER`; provider terms for the volume of REVIEW and RESEARCH episodes. USER DEPARTURE 2026-10-09 (RD-Q-22): the user accepted the provider-terms risk without waiting for a vendor reply, so the terms question stays open (not closed) and the replies are optional; the Codex acceptance still needs the PRB-10 reading | PRB-15; PRB-10 (reading), PRB-11 optional |

## Open questions for the user

STATUS: ANSWERED 2026-10-09. The user adopted the recommended default of every row below: OQ-LR-1, OQ-LR-3, OQ-LR-4, OQ-LR-5 and OQ-LR-6 through README RD-Q-39 ("ALL OTHER RD-Q"), OQ-LR-2 through README RD-Q-38; GL Q-04 (the procedural guardrails) was answered explicitly as README RD-Q-06. RD-Q-07 (the loss-event hold) also took its default, so LR-47 stands as written. The record is `spec/readme-answers.md`. The 20 GiB Lab-history cap and the 90-day tape pruning of OQ-LR-2 no longer apply (PLAN-SIMPLIFY-P12-P16-APPROVED-20261126); the hot tape follows the storage governor and the NVMe free-space floor (HOT-TAPE-KEPT-20261126). Two texts approved that day differ on the lab cap: the learning plan's LE-CROSS/14-DISK-B sets no fixed tape clock or lab cap and lets the storage governor and its reserve decide, while the readings of the Phase 12 plan's AMENDMENT SIMPLIFY-P12-P13-20261126 keep a 200 GiB cap for lab-derived files only, with the raw archive under the NVMe free-space floor. The plan owner settles which one applies; until then this document states neither as the rule. The rows are kept as the record of what was asked.

GL conflicts: none requiring deviation. Clarifications: GL 1.7 key `promo.gate.lab_to_*.require` is extended with the items of 6.2; the class C value of `inv.evidence.min_n_floor` is supplied here; GL 4.3 lists A§29 under SECURITY, and this document covers its learning side (LR-23). GL Q-04 already covers GOVERN-only changes, rationale, statistical floors and no stage skipping. The class A keys of GL 1.7 stay class A; LR-44 only limits when a loosening of them reaches a demoted version, through the class C key `inv.promo.demotion_pin` in the `inv.*` namespace of GL 2.14 (GL is not changed here; a one-line cross-reference in GL 1.7 is proposed). GL 2.3 describes the edge LAB to OBSERVE as bootstrap only; OQ-LR-6 concerns its use for FORWARD_ONLY_FEATURES specs. GL 1.7 does not list every `promo.*` key used here (`promo.persistence_windows`, `promo.eval_interval_s`, `promo.tail_q`, `promo.max_concurrent_challengers`, `promo.handover.*`, `promo.retire.*`, `promo.demote.open_positions_policy`, `promo.demote.flatten_after_s` and the members of `.require`); all are class A under the `promo.*` row of GL 2.14, the LR-32 register declares their direction, and a GL 1.7 line for them is proposed, not made here. LR-45 answers RQ-05 of `RISK_PORTFOLIO.md` (equity share, yes). LR-47 answers the allocation half of RQ-07 and the loss-state half of RK-AS6 with the RQ-07 default (a raise waits for the end of a loss event); the question itself stays with the user in `RISK_PORTFOLIO.md`, and its answer, if different, changes LR-47 and `inv.promo.loss_event_hold` only.

| ID | Question | Recommended default |
|---|---|---|
| OQ-LR-1 | Accept gate pinning (LR-30) and the demotion pin (LR-44): an evaluation window uses the policy version in force when it opened, and a demoted version cannot be re-graded under a policy loosened after the demotion until its pin horizon (the longer of pinned cooldown and entered-stage dwell) has passed? | Yes |
| OQ-LR-2 | Disk budget for Lab history in `market.db` (1m klines, funding history, own tape)? | 20 GiB cap; tape pruned after 90 days; klines and funding never pruned |
| OQ-LR-3 | Report schedule in UTC (daily 00:15, weekly Monday 00:30, monthly day 1) or in your local time? | UTC schedule, local time shown on the dashboard |
| OQ-LR-4 | Run historical replays of an AI judgement as `LEAKY_REPLAY`, for information only (D-12 already forbids using them as evidence)? | No in v1 |
| OQ-LR-5 | Run the outcome-blind first autopsy pass, which doubles review episodes? | Yes, pass 1 on the local model |
| OQ-LR-6 | May a spec tagged `FORWARD_ONLY_FEATURES` (LR-46: liquidation, news or context features with no history) enter OBSERVE from LAB and reach PAPER through the observe gate, since it can never pass `LAB_to_PAPER`? | Yes, rung order unchanged; OBSERVE evidence counts as operational readiness only (LR-14), and PAPER_to_SHADOW and every later gate apply in full on its own forward rows |

## Amendments 2026-10-09

Source: `spec/readme-answers.md` (the user's answers, 2026-10-09). Each line is answer id -> section changed. Edits only; nothing was executed.

| Answer id | Sections changed |
|---|---|
| RD-Q-29 clarification (real money from the first run, no staged allocation; USER DEPARTURE from M§52, M§53, A§21 and the staged path of UD-17(6)) | Header and notice paragraph; 1 (note under the component map); 8 intro (new departure paragraph); 8.3 (gate row CONTROLLED_LIVE_to_FULL_LIVE marked NOT_APPLICABLE as a staging gate; `promo.alloc.CONTROLLED_LIVE.cap_fraction` 0.10 -> 1.00; dwell and handover notes); LR-45 (departure sentence); 8.4 (real fills at the first live tier at full size); 8.5 (one-rung demotion note); 9 (residual risk sentence); 13 (LR-40 and LR-42); 15 (note on LR-T01, LR-T02, LR-T04); Spec coverage (M§52 row); Assumptions (LR-A6, LR-A7) |
| RD-Q-29 (no Binance demo account anywhere; USER DEPARTURE) | 8.4; Assumptions (LR-RV-06 NOT_APPLICABLE for demo fidelity); 15 note (no test depends on a demo) |
| RD-Q-06, RD-Q-10 (procedural guardrails only, no numeric cap, slew cap OFF; ANSWERED) | 9 (authoring paragraph and residual-risk paragraph) |
| RD-Q-07 (default: loss-event hold) | Open questions status line (LR-47 stands) |
| RD-Q-22 (provider terms accepted from the start; USER DEPARTURE) | Assumptions (LR-RV-08) |
| RD-Q-17/18/19 resolution (GO LIVE at L1, no second factor; USER DEPARTURE) | 9 (residual-risk paragraph: GO LIVE as a typed phrase at L1) |
| RD-Q-38, RD-Q-39, ALL OTHER RD-Q (defaults; ANSWERED) | Open questions for the user: status line for OQ-LR-1 to OQ-LR-6 |
| RD-Q-37 (universe: every eligible USD-M perpetual; USER DEPARTURE) | Open questions status line: the 20 GiB Lab-history cap of OQ-LR-2 flagged (README RD-Q-51) |
| Review DA-01 (2026-10-09; no user answer) | Header, 8 intro, 8.3 (SHADOW_to_CONTROLLED_LIVE and CONTROLLED_LIVE_to_FULL_LIVE rows, dwell and handover notes), 8.5, LR-40, LR-42, Assumptions (LR-A6), this section: UNDECIDED-FIRST-LIVE (RD-Q-48, RD-Q-49): the text no longer says the rung order, INV-13 and the SHADOW to live gate "stay as written" before the first real-money entry; the template numbers (7 + 21 + 30 days and 100 trades) are stated as a mechanism, not a decision |

Kept unchanged because the user did not change them: the evidence floor `inv.evidence.min_n_floor`; the rung order and INV-13 (confirmed later by FIRST-LIVE-EVIDENCE-20261113); gate pinning LR-30; the demotion pin LR-44; the loss-event hold LR-47; automatic demotion; LR-05 (backtests cover deterministic Strategy Specs only; no `LEAKY_REPLAY`); reports on external episodes in fractions and R only (RD-Q-21 confirmed); no profit promise (LR-08).

Settled later: README RD-Q-48 by FIRST-LIVE-EVIDENCE-20261113 (the evidence gates stay before a version's first real-money order) and README RD-Q-49 by LIVE-CAPITAL-LADDER-AUTO-20261126 (the automatic capital ladder; the AI may set a smaller share, never a larger one; the handover reads against the current rung). See Amendments 2026-11-26.

## Amendments 2026-11-26

Source: `spec/readme-answers.md` (the user's decisions of 2026-11-26). Each line is decision id -> sections changed. Edits only; nothing was executed.

| Decision id | Sections changed |
|---|---|
| LIVE-CAPITAL-LADDER-AUTO-20261126 (automatic capital ladder: per exchange account 10% of capital at first once it reaches 1,000 USD, then 25, 50 and 100% on the code criteria with no brain objection, an immediate step down, a restart at 10% after a drawdown, and the full balance below 950 USD; the AI may only lower the share), with FIRST-LIVE-EVIDENCE-20261113 (the OBSERVE, PAPER and SHADOW gates stay before a first real-money order) | Header; live-path paragraph; 1 (note under the component map); 8 intro (the ladder replaces the full-share paragraph); 8.3 (SHADOW_to_CONTROLLED_LIVE and CONTROLLED_LIVE_to_FULL_LIVE rows, the per-version gate kept apart from BT21's ladder keys, dwell and handover rows; the live share row replaces the `promo.alloc` cap keys); LR-45; LR-47; 8.4; 8.5; 9 (register row and note, residual risk); 13 (LR-40, LR-42); 15 (LR-T02, LR-T04 and the note); Spec coverage (M§52 row); Assumptions (LR-A6, LR-A7, LR-RV-06); the closing lines of Amendments 2026-10-09. The UNDECIDED-FIRST-LIVE text is removed |
| NO-UPS-20261126 (no UPS and no battery state) | 6.4 (LR-19: no battery pause); 14 (the battery-pause key is removed) |
| PLAN-SIMPLIFY-P17-P20-APPROVED-20261126 (P17 FN4-GOLIVE: GO LIVE is one press on the safe-box page) | 9 (residual risk: GO LIVE is no longer described as a typed phrase) |
| HOT-TAPE-KEPT-20261126 and PLAN-SIMPLIFY-P12-P16-APPROVED-20261126 (the 20 GiB cap and the 90-day tape pruning end; the hot tape follows the storage governor and the NVMe free-space floor; LE-CROSS/14-DISK-B and the Phase 12 lab-cap reading differ and go to the plan owner) | Open questions status line (OQ-LR-2) |
