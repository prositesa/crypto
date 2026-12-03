# Phase 16 external-component comparisons

Owner: Root Codex 01a23746 / win-naji; comparison helper `p16_exit_reconcile`.
Inspected 2026-12-02. Scope: LE13, the closing SIMPLIFY-LEARNING-20261126
amendment and the nine phase16 allocations in `docs/spec/readme-answers.md`.
The phase's single remaining-work list is [report.md](report.md).

These are completed static comparisons against actual promotion code and named
controls. Each result either checks a retained decision boundary or identifies
a specific missing producer/runtime contract. No upstream code was copied,
derived, imported, installed or executed. No test, provider call, SSH session or
Docker/native job was run for this document. Named tests are inspected controls,
not passing receipts. All Linux validation, genuine producer integration and
phase acceptance remain OPEN until the owning evidence proves them.

The P16 comparison source is `07b937dc2f9bb0bbc5aa501152ccfcad7f8ff491`,
which preserves the original lane kernels through ordinary main integration.
Relevant Git blob identities are:

| P16 path | Git blob |
|---|---|
| `src/trader_domain/promo_desk.py` | `c20110dc49e4a1b2e5f62d43c94e01494c2e975c` |
| `src/trader_domain/promo_gate.py` | `84fb1ceb3f2caecbb9fcee857369fb3582fdedeb` |
| `src/trader_domain/promo_alloc.py` | `d739a2593a1e80354ca360107eba6e1298464c4f` |
| `src/trader_domain/promo_criteria.py` | `255db1a14daea7496df696e68791602a1ec4a26a` |
| `src/trader_domain/promo_stage.py` | `bfd47c01a0548d93d255ae096b1d2956a04d0e4d` |
| `src/trader_domain/promo_pin.py` | `278bd77f372cf4dfe9f57be945b4abcfa20457e4` |

Existing comparisons were read first: P15's
`origin/claude/p15-lane:docs/evidence/phase-15/external-comparisons.md`,
P12's `origin/claude/p12-lane:docs/evidence/phase-12/external-components.md`
and canonical `.cache/external-components-20261107` records. Eight upstream
pins below reuse P15's inspected identities; their bodies/licences relevant to
these P16 comparisons were checked again through read-only primary GitHub
fetches. QuantStats receives its own immutable pin, resolved from the official
`quantstats/stats.py` commit history. No claim of latest or best release follows.

## Source and licence identities

| Project | Frozen revision and primary reference | Licence/status of this reference |
|---|---|---|
| VectorBT | `34b6d5935e3ea3eccd549e2592bc0f455b8045f5`; [portfolio/base.py](https://github.com/polakowo/vectorbt/blob/34b6d5935e3ea3eccd549e2592bc0f455b8045f5/vectorbt/portfolio/base.py) | [Apache-2.0 with Commons Clause](https://github.com/polakowo/vectorbt/blob/34b6d5935e3ea3eccd549e2592bc0f455b8045f5/LICENSE.md). Reference only; no Apache-only adoption clearance. |
| skfolio | `029ae0bdaf0021fcce34abc2805365edc3a473c1`; [optimization/convex/_base.py](https://github.com/skfolio/skfolio/blob/029ae0bdaf0021fcce34abc2805365edc3a473c1/src/skfolio/optimization/convex/_base.py) | [BSD-3-Clause](https://github.com/skfolio/skfolio/blob/029ae0bdaf0021fcce34abc2805365edc3a473c1/LICENSE); selected file also carries Riskfolio-Lib attribution. No solver/library incorporated. |
| QuantStats | `9ef4c6d0a4ffe7831f6ebba6a5824fd33a90c05a`; [stats.py](https://github.com/ranaroussi/quantstats/blob/9ef4c6d0a4ffe7831f6ebba6a5824fd33a90c05a/quantstats/stats.py) | [Apache-2.0](https://github.com/ranaroussi/quantstats/blob/9ef4c6d0a4ffe7831f6ebba6a5824fd33a90c05a/LICENSE.txt); reporting/numerical contract comparison only. |
| Hummingbot | `2bfaccc48dd49e71a5b6d9b3011808e127dd00cd`; [twap_executor.py](https://github.com/hummingbot/hummingbot/blob/2bfaccc48dd49e71a5b6d9b3011808e127dd00cd/hummingbot/strategy_v2/executors/twap_executor/twap_executor.py) | [Apache-2.0](https://github.com/hummingbot/hummingbot/blob/2bfaccc48dd49e71a5b6d9b3011808e127dd00cd/LICENSE); no connector, executor or financial owner adopted. |
| Jesse | `54f99227fd801b4b90166fcd5be07ac2828f329e`; [services/metrics.py](https://github.com/jesse-ai/jesse/blob/54f99227fd801b4b90166fcd5be07ac2828f329e/jesse/services/metrics.py) | [MIT](https://github.com/jesse-ai/jesse/blob/54f99227fd801b4b90166fcd5be07ac2828f329e/LICENSE); no premium entitlement or dependency qualification inferred. |
| TradingAgents | `be952b8eccb49720509af544c6675233bc1f10d0`; [trading_graph.py](https://github.com/TauricResearch/TradingAgents/blob/be952b8eccb49720509af544c6675233bc1f10d0/tradingagents/graph/trading_graph.py) | [Apache-2.0](https://github.com/TauricResearch/TradingAgents/blob/be952b8eccb49720509af544c6675233bc1f10d0/LICENSE); graph/provider/tool packages not adopted. |
| AI Hedge Fund | `fc1bf250ead209ae5f02c39c3d0062c4bb554505`; [VISION.md](https://github.com/virattt/ai-hedge-fund/blob/fc1bf250ead209ae5f02c39c3d0062c4bb554505/VISION.md) | [MIT](https://github.com/virattt/ai-hedge-fund/blob/fc1bf250ead209ae5f02c39c3d0062c4bb554505/LICENSE); the vision includes aspirational architecture. No runtime capability inferred. |
| NautilusTrader | `27a8e54e7ac3c57d6cbf8891f0283dfbaee97317`; [fill-models.md](https://github.com/nautechsystems/nautilus_trader/blob/27a8e54e7ac3c57d6cbf8891f0283dfbaee97317/docs/concepts/backtesting/fill-models.md) | [LGPL-3.0](https://github.com/nautechsystems/nautilus_trader/blob/27a8e54e7ac3c57d6cbf8891f0283dfbaee97317/LICENSE); no engine linkage, derived code or compatible distribution determination claimed. |
| HKUDS AI-Trader | `d03ff6c056b32ced735adf7c19ed8175adb1c8df`; [README.md](https://github.com/HKUDS/AI-Trader/blob/d03ff6c056b32ced735adf7c19ed8175adb1c8df/README.md), [experiment_metrics.py](https://github.com/HKUDS/AI-Trader/blob/d03ff6c056b32ced735adf7c19ed8175adb1c8df/service/server/experiment_metrics.py) | Pinned root [LICENSE](https://github.com/HKUDS/AI-Trader/blob/d03ff6c056b32ced735adf7c19ed8175adb1c8df/LICENSE) returned HTTP404 again. **COPYING_BLOCKED_LICENSE_PENDING**; README badge supplies no missing grant. Idea-level comparison only; licence obligation OPEN. |

Reference-only analysis adds no dependency graph to the product. Any later
adoption needs a separate selected distribution/source, exact notices and
transitive/native dependency disposition, real consumed path and authoritative
Linux/native evidence. None is supplied by these licence labels.

## Completed comparisons and their P16 consequences

### VectorBT: a selected column set cannot define the challenger population

The pinned `Portfolio` supports broadcasting, column/group selection and
statistics on selected groups. It also distinguishes open and closed trades;
saved objects do not retain global default settings automatically. These are
useful screening/reporting features, but a selected winner table can omit the
other attempted candidates or change the comparison basis.

The P16 comparison found that [`e_bh`](../../../src/trader_domain/promo_gate.py)
uses `len(e_values)` as its family size; it cannot discover an omitted challenger.
`test_the_e_bh_thresholds_for_three_e_values_at_level_005_are_60_30_20` and
`test_e_bh_selects_exactly_what_the_fraction_oracle_selects` in the
[`gate tests`](../../../tests/unit/promo/test_promo_gate.py) check the supplied
map, not its completeness against the original registered population.

**Delivered conclusion:** any candidate screening export must remain DATA; the
original trial/eligible-challenger census must supply the complete e-BH family
and its identity. Each selected candidate needs its exact settings, data, cost
and closed-outcome association. Winner-only exports cannot supply the denominator
or promotion evidence. **OPEN:** genuine census-to-Desk completeness/refusal
control and qualified candidate consumption; no VectorBT run or speed claim.

### skfolio: returned weights do not establish convergence or a permitted share

The pinned solver path may return weights with a warning when status is not
OPTIMAL; fallbacks can replace the primary result with previous weights or
another estimator. Its cost model also requires costs and expected returns to
use matching periodicity. Thus a weights vector alone loses convergence,
fallback and cost-basis facts needed to judge a portfolio candidate.

[`promo_alloc.py`](../../../src/trader_domain/promo_alloc.py) computes promotion
share and tests exact aggregate share bounds; it deliberately never sizes an
order. Existing controls
`test_the_summed_live_share_bound_at_its_boundary`,
`test_a_raise_inside_any_loss_event_is_held` and
`test_the_end_of_a_handover_waits_for_the_release` in the
[`allocation tests`](../../../tests/unit/promo/test_promo_alloc.py) remain
necessary even for an apparently feasible external allocation.

**Delivered conclusion:** retain candidate weights with solver status, fallback
trace, returns/covariance/calendar identity and cost periodicity; they cannot
replace the persisted account ladder, HUMAN ceilings or original risk sizing.
**OPEN:** any consumed constrained-weight candidate needs infeasible,
nonconvergent and fallback controls plus LR-T02 actual risk bounds. Source
comparison proves no solver result or native resource acceptance.

### QuantStats: similarly named metrics have different estimator and sign contracts

The pinned `conditional_value_at_risk` defaults to a normal-parametric estimator;
its historical mode averages values at or below an empirical quantile and drops
missing observations. `max_drawdown` returns a negative fraction, and Sharpe
defaults to 252 periods. These definitions are not P16's exact net-R tail,
nonnegative drawdown magnitude and explicit evidence calendar.

P16's [`cvar_r`](../../../src/trader_domain/promo_gate.py) selects exactly
`ceil(q*n)` outcomes and returns their mean as a loss magnitude. Inspected
controls include `test_the_tail_count_is_the_exact_ceiling_of_q_times_n`,
`test_a_negative_drawdown_is_refused_not_compared`, finite-Decimal refusals and
the M37/CC3 goldens in the
[`gate tests`](../../../tests/unit/promo/test_promo_gate.py).

**Delivered conclusion:** raw QuantStats summary fields cannot be substituted
for `NicheMetrics` or a PaperGate verdict. Reports must label estimator, sign,
units, sampling/calendar and missing-data rules while displaying the original
producer's authoritative values. **OPEN:** producer-bound report reconciliation
and mismatch/UNKNOWN controls. No reporting gap requiring runtime adoption or
numerical parity was measured.

### Hummingbot: marked PnL and executor termination are different from settled evidence

The pinned TWAP implementation preserves executed exposure from planned,
refreshed and failed orders when collecting held positions. Its displayed trade
PnL uses current mid-price; net PnL subtracts reported fees. Neither a failed
slice nor a stopped executor means that all financial exposure has disappeared
or that the displayed return is a closed, reconciled trade outcome.

[`EvidenceRow`](../../../src/trader_domain/promo_gate.py) carries only a
timestamp and exclusion flags. P16's
`test_a_flagged_evidence_row_rejects_the_promotion` and
`test_inadmissible_or_missing_evidence_is_reject_with_the_count_reset` in the
[`gate`](../../../tests/unit/promo/test_promo_gate.py) and
[`desk`](../../../tests/unit/promo/test_promo_desk.py) tests check marked
inadmissibility, but cannot establish settlement from those two fields.

**Delivered conclusion:** market-making/TWAP/hedge candidates must arrive through
the original mature, durable outcomes, preserving residual/partial-fill and
incident facts, costs and outage exclusions. Marked PnL and termination labels
are report DATA. **OPEN:** real candidate-to-PaperGate association and incomplete
settlement refusal; no second executor or financial authority is introduced.

### Jesse: a daily-return tail cannot silently become the net-R veto

The pinned metric implementation takes the integer floor of tail proportion
times sample count, falls back to the single worst return for an empty selected
tail, and returns zero for fewer than two observations. Its balance report
expresses maximum drawdown in percent and carries annualization separately.
P16 uses a ceiling-count loss tail in net R, and missing evidence must stay
missing rather than acquire a benign zero.

For example, with 21 outcomes and tail proportion 0.05 the source contracts
select one observation in Jesse and two in P16. This is a static definition
comparison, not an executed numerical result. The existing P16 parameterized
`test_cvar_is_the_mean_of_the_worst_ceil_q_n_outcomes_as_a_loss` includes 21
outcomes; `test_cvar_refuses_an_empty_input` and the CC3 golden preserve the
corresponding refusal and tail-risk controls in the
[`gate tests`](../../../tests/unit/promo/test_promo_gate.py).

**Delivered conclusion:** a qualified Jesse-origin research candidate needs the
original cost/OOS/FM2/PAPER producer verdict and trial identity, not an externally
named CVaR/drawdown field. **OPEN:** actual qualified candidate admission/rollback
and unit/method mismatch controls; no premium feature or runtime adoption.

### TradingAgents: post-demotion timestamps alone do not prove point-in-time evidence

At the reused pin, `_memory_as_of` and the historical context path restrict
memory to information available at the trade date. That offers a concrete
comparison for promotion inputs: an outcome may have been recorded after a
demotion and still be unavailable or immature at the evaluation being replayed.

P16's [`_evidence_rows`](../../../src/trader_domain/promo_gate.py) checks nonempty,
unflagged evidence and recording strictly after the demotion. The
[`DeskRequest`](../../../src/trader_domain/promo_desk.py) has an evaluation
timing and snapshot ID, but these do not themselves prove that each outcome was
mature and available by that time. Inspected LR-T01 post-demotion/replay and
inadmissible-evidence controls retain their narrower purpose.

**Delivered conclusion:** the runtime loader must bind genuine LabGate/PaperGate
source/data identity and outcome availability/maturity to evaluation-as-of,
including replay. Provider agreement or memory exposure cannot supply an
independent sample. **OPEN:** future/unmature outcome refusal and actual producer
association. No agent tool, provider call or external memory authority is added.

### AI Hedge Fund: portfolio proposals remain separate from financial application

The pinned vision separates analyst/alpha proposals, construction/allocation,
master risk and execution/books, and identifies aspirational parts. That
organisation provides a useful boundary comparison; it supplies no evidence that
an analyst consensus or proposed weights may apply exposure directly.

P16's [`live_share_sum` and `within_live_share_bound`](../../../src/trader_domain/promo_alloc.py)
and the exact-sum/boundary controls in the
[`allocation tests`](../../../tests/unit/promo/test_promo_alloc.py) cover share
arithmetic. The module explicitly leaves actual sizing to the original Risk
Engine. A correct share sum alone does not prove planned-loss, notional or open
risk constraints for Champion plus Challenger during handover.

**Delivered conclusion:** Desk verdicts and candidate portfolios remain proposals
until the original audited Store/risk application admits them. Preserve LR-T02
bounds across every supported account rung, including concurrent handover.
**OPEN:** actual financial-consumer and durable-application evidence; no second
risk/portfolio executor, strategy profit result or native result is inferred.

### NautilusTrader: fill-model agreement must precede strategy comparison

The pinned fill-model document makes touch probability, one-tick slippage,
book type, random seed and liquidity consumption explicit. Its default permits
touch fills without probabilistic one-tick slippage; disabled liquidity
consumption can reuse displayed size, and synthetic books have their own
consumption responsibility. Such a replay can differ materially from FM2 even
on the same recorded market observations.

[`NicheMetrics` and `PromotionCase`](../../../src/trader_domain/promo_gate.py)
carry evaluated scalars and rows, but no fill-model/config/seed identity.
The [`desk`](../../../src/trader_domain/promo_desk.py) checks an evidence snapshot
identifier and consistent candidate e-value, not the originating simulation
configuration. The M37/CC3 controls then judge the supplied numbers.

**Delivered conclusion:** original LabGate/PaperGate producer identity must bind
model version, costs/STRESS, data and model configuration; any external
differential report must explain mismatches rather than replacing FM2 evidence.
**OPEN:** identity/mismatch refusal and any actual differential candidate
delivery. No cross-engine parity, engine linkage, language rewrite or native
packaging result is claimed.

### HKUDS: experiment exposure and leaderboard fields cannot certify risk or settlement

The pinned README distinguishes notice exposure, explicit message reads,
treatment variants and mark-to-market scoring. Its metric-refresh source uses
an initial-capital basis and assigns a zero risk-violation count in that report
path. A report field from this path cannot establish the product's actual risk
health, reconciled net-R settlement or availability of an experimental outcome.

P16's [`NicheMetrics`](../../../src/trader_domain/promo_gate.py) carries return
and Sharpe for reporting, while promotion uses deterministic vetoes and evidence
rules. `test_sharpe_and_return_are_carried_and_never_gated`, the M37/CC3 goldens
and the flagged-evidence controls in the
[`gate tests`](../../../tests/unit/promo/test_promo_gate.py) preserve that
distinction at kernel level.

**Delivered conclusion:** exposure/read/variant/rank records stay distinct from
the original mature outcomes; a leaderboard risk count never becomes a healthy
Gate flag. **OPEN:** genuine exposure-to-settlement/producer admission controls
and the missing licence grant. `COPYING_BLOCKED_LICENSE_PENDING` remains; no
copying, derivation or installation is authorized by an idea-level comparison.

## Consumed design findings and remaining acceptance

The comparisons above retain their original source identity. Runtime consumers
were subsequently implemented in09a16ef2de and6b4ff57e61 without importing an
external engine or metric implementation. Their integrated source review is
CLOSED0 and scoped static checks pass; the listed Linux controls remain UNRUN.

| Finding used | Actual implementation and inspected control |
|---|---|
| VectorBT's reporting subset cannot supply the promotion denominator | `paper_source.py` retains the original full forward roster; `test_original_family_keeps_every_candidate_and_refuses_winner_only_roster`. `lab_source.py` separately retains all research trials in `test_actual_publisher_report_scope_and_all_research_trials_survive_consumption`; a research batch never defines the forward family. The Desk's original-family producer remains OPEN. |
| QuantStats/Jesse metric names cannot replace the original verdict | Both source consumers preserve the original status and numerical result. `test_consumption_does_not_repeat_original_gate_or_statistics` and `test_consumption_never_repeats_original_gate_or_champion_vetoes` exercise that boundary. No duplicate veto calculation is added to the Desk. |
| Hummingbot/TradingAgents/HKUDS exposure and reporting do not prove a mature outcome | PAPER inclusion uses original recorded UTC and outcome references, with `test_included_recording_at_or_before_demotion_is_refused`, `test_future_outcome_recording_is_refused_without_using_exchange_trigger_time` and the original FAIL/UNKNOWN controls. Actual settlement, independent sampling and source custody stay with the owning producers. |
| NautilusTrader fill/cost identity cannot be inferred from scalar results | LAB binds the independent original job/S8 context, seal and particular ingest audit in `test_exact_original_batch_trial_event_and_ingest_anchor_are_required` and `test_original_job_source_context_cannot_be_replaced_by_another_data_manifest`. Matched forward family cost/window/fill bindings remain a Desk integration obligation. |
| skfolio/AI Hedge Fund weights do not apply financial authority | The native promotion repository persists original decisions and audit before effects. Its scalar kernel controls are retained. Atomic participant handover, current account capital/risk admission and the actual Risk consumer are still being integrated; no returned portfolio is applied as an authority. |

The remaining actual runtime must establish these facts once, through the
original evidence owners:

- Canonical LabGate/PaperGate artifact and producer identity, candidate/version
  identity, sample/population and ordered outcome association.
- Evidence availability/maturity by evaluation-as-of and strictly after any
  demotion, plus quality/outage exclusions and real settlement status.
- Matched Champion/Challenger window, calendar/sampling, units, estimator,
  cost model/STRESS and fill-model settings; reports cannot redefine these.
- Complete registered eligible-challenger family for the e-BH denominator;
  winning or reporting subsets cannot define it.
- External weight proposals retain solver/fallback/cost provenance; only the
  original risk/Store owner can apply a permitted share with durable audit,
  loss-event hold and real aggregate sizing bounds.

These are input provenance and financial/data controls, not cancelled in-process
self-tamper fences. They do not require a second metrics, trial, risk or
promotion authority. Root and the runtime integration owner received these
findings for their existing implementation work.

Disposition count: **9 scoped REFERENCE_ONLY comparisons delivered; 0 runtime
adoptions; 0 NOT_SELECTED decisions.** Eight inspected grants are identified;
HKUDS's grant remains unresolved. Linux validation, actual consumed producer
and financial paths, candidate admission/rollback, integrated review and any
required release/deployment remain OPEN in [report.md](report.md). This document
does not mark any whole external obligation or Phase 16 GREEN.
