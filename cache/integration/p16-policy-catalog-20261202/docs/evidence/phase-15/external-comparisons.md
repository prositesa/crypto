# Phase 15 external-component comparisons

Owner: Root Codex 2a0d / win-naji; comparison subtask `p15_exit_audit`.
Inspected 2026-12-02. Scope: LE12, as amended by SIMPLIFY-LEARNING-20261126
and the external-component decisions in `docs/spec/readme-answers.md`.

These are completed source comparisons, with the remaining empirical deliveries
stated below. They import, copy and install no upstream code. The proposed
disposition is REFERENCE_ONLY for all eleven allocated project rows; no
NOT_SELECTED decision, runtime adoption, performance result or phase acceptance
is inferred. Jesse and its optional Optuna search seam occupy one allocation row.
The single phase remaining-work list is [report.md](report.md).

The product comparison uses P15's preserved six-module source at
`30fe38481f34946e4d5fc0ce7ae871b8abadfdfd`, the r5 ingest repair at
`e0211fdc8b7ea4d28dc8d3aa06acaac3ac4c8bc5`, and P12's source at
`5ee12be746b1a776b00038956accdcc3eeebc965`. P12 source is an unaccepted
dependency, not code delivered or qualified by this document. Existing tests are
named as concrete controls; none was executed for these comparisons.

Primary file bodies and licences were inspected through GitHub's connected
read-only fetch. Links below contain full immutable commit identities. A failed
web-cache fetch was not treated as a missing upstream file: the connected fetch
resolved the pinned skfolio and DuckDB bodies. HKUDS's pinned root LICENSE
actually returned GitHub `404 NOT_FOUND` and remains an unresolved grant.

## Source and licence identities

| Project | Frozen revision and inspected primary paths | Licence disposition for this comparison |
|---|---|---|
| VectorBT | `34b6d5935e3ea3eccd549e2592bc0f455b8045f5`; [portfolio/base.py](https://github.com/polakowo/vectorbt/blob/34b6d5935e3ea3eccd549e2592bc0f455b8045f5/vectorbt/portfolio/base.py), [LICENSE.md](https://github.com/polakowo/vectorbt/blob/34b6d5935e3ea3eccd549e2592bc0f455b8045f5/LICENSE.md) | Apache-2.0 with Commons Clause. Reference analysis only; no unrestricted Apache-only grant or adoption clearance claimed. |
| skfolio | `029ae0bdaf0021fcce34abc2805365edc3a473c1`; [optimization/convex/_base.py](https://github.com/skfolio/skfolio/blob/029ae0bdaf0021fcce34abc2805365edc3a473c1/src/skfolio/optimization/convex/_base.py), [LICENSE](https://github.com/skfolio/skfolio/blob/029ae0bdaf0021fcce34abc2805365edc3a473c1/LICENSE) | BSD-3-Clause; selected source also records Riskfolio-Lib BSD attribution. No source incorporated. |
| TA-Lib Python | `a9ff1b47b3ddbd57274116645d688c0ed677338b`; [README.md](https://github.com/TA-Lib/ta-lib-python/blob/a9ff1b47b3ddbd57274116645d688c0ed677338b/README.md), [LICENSE](https://github.com/TA-Lib/ta-lib-python/blob/a9ff1b47b3ddbd57274116645d688c0ed677338b/LICENSE) | Wrapper BSD-2-Clause verified. This pins the wrapper reference, not a native C distribution, wheel or its transitive notices. |
| DuckDB | `625f75fce87c7b49c0bef7c331bd89a32d1c0d38`; [main/settings.hpp](https://github.com/duckdb/duckdb/blob/625f75fce87c7b49c0bef7c331bd89a32d1c0d38/src/include/duckdb/main/settings.hpp), [LICENSE](https://github.com/duckdb/duckdb/blob/625f75fce87c7b49c0bef7c331bd89a32d1c0d38/LICENSE) | MIT grant and copyright verified; no engine, extension or client incorporated. |
| Freqtrade | `5defb92b6064de80c19c197f7d7668015118f4ba`; [lookahead-analysis.md](https://github.com/freqtrade/freqtrade/blob/5defb92b6064de80c19c197f7d7668015118f4ba/docs/lookahead-analysis.md), [LICENSE](https://github.com/freqtrade/freqtrade/blob/5defb92b6064de80c19c197f7d7668015118f4ba/LICENSE) | GPL-3.0 text verified; source identity reused from P13's recorded comparison, with this separate P15 conclusion. No derivation or linked runtime. |
| Jesse / Optuna | Jesse `54f99227fd801b4b90166fcd5be07ac2828f329e`: [research API](https://github.com/jesse-ai/jesse/blob/54f99227fd801b4b90166fcd5be07ac2828f329e/jesse/research/__init__.py), [metrics.py](https://github.com/jesse-ai/jesse/blob/54f99227fd801b4b90166fcd5be07ac2828f329e/jesse/services/metrics.py), [LICENSE](https://github.com/jesse-ai/jesse/blob/54f99227fd801b4b90166fcd5be07ac2828f329e/LICENSE). Optuna `fa50eea3d543e685319ed259956ce24563f6ac23`: [study.py](https://github.com/optuna/optuna/blob/fa50eea3d543e685319ed259956ce24563f6ac23/optuna/study/study.py), [LICENSE](https://github.com/optuna/optuna/blob/fa50eea3d543e685319ed259956ce24563f6ac23/LICENSE). | Both inspected grants are MIT. Jesse's premium entitlements and every transitive/runtime dependency remain outside this reference disposition. |
| Hummingbot | `2bfaccc48dd49e71a5b6d9b3011808e127dd00cd`; [pure_market_making.pyx](https://github.com/hummingbot/hummingbot/blob/2bfaccc48dd49e71a5b6d9b3011808e127dd00cd/hummingbot/strategy/pure_market_making/pure_market_making.pyx), [twap_executor.py](https://github.com/hummingbot/hummingbot/blob/2bfaccc48dd49e71a5b6d9b3011808e127dd00cd/hummingbot/strategy_v2/executors/twap_executor/twap_executor.py), [LICENSE](https://github.com/hummingbot/hummingbot/blob/2bfaccc48dd49e71a5b6d9b3011808e127dd00cd/LICENSE) | Apache-2.0 verified. No connector, executor, key store or Cython dependency incorporated. |
| TradingAgents | `be952b8eccb49720509af544c6675233bc1f10d0`; [trading_graph.py](https://github.com/TauricResearch/TradingAgents/blob/be952b8eccb49720509af544c6675233bc1f10d0/tradingagents/graph/trading_graph.py), [README.md](https://github.com/TauricResearch/TradingAgents/blob/be952b8eccb49720509af544c6675233bc1f10d0/README.md), [LICENSE](https://github.com/TauricResearch/TradingAgents/blob/be952b8eccb49720509af544c6675233bc1f10d0/LICENSE) | Apache-2.0 verified; graph/provider/tool packages not adopted. |
| AI Hedge Fund | `fc1bf250ead209ae5f02c39c3d0062c4bb554505`; [README.md](https://github.com/virattt/ai-hedge-fund/blob/fc1bf250ead209ae5f02c39c3d0062c4bb554505/README.md), [VISION.md](https://github.com/virattt/ai-hedge-fund/blob/fc1bf250ead209ae5f02c39c3d0062c4bb554505/VISION.md), [LICENSE](https://github.com/virattt/ai-hedge-fund/blob/fc1bf250ead209ae5f02c39c3d0062c4bb554505/LICENSE) | MIT verified; vision text is explicitly partly aspirational. No execution capability or provider/data subscription adopted. |
| NautilusTrader | `27a8e54e7ac3c57d6cbf8891f0283dfbaee97317`; [fill-models.md](https://github.com/nautechsystems/nautilus_trader/blob/27a8e54e7ac3c57d6cbf8891f0283dfbaee97317/docs/concepts/backtesting/fill-models.md), [LICENSE](https://github.com/nautechsystems/nautilus_trader/blob/27a8e54e7ac3c57d6cbf8891f0283dfbaee97317/LICENSE) | LGPL-3.0 text verified; source identity reused from P13, with a separate P15 comparison. No engine linkage or derived code; an adoption would need its own compatible disposition. |
| HKUDS AI-Trader | `d03ff6c056b32ced735adf7c19ed8175adb1c8df`; [README.md](https://github.com/HKUDS/AI-Trader/blob/d03ff6c056b32ced735adf7c19ed8175adb1c8df/README.md). Root [LICENSE](https://github.com/HKUDS/AI-Trader/blob/d03ff6c056b32ced735adf7c19ed8175adb1c8df/LICENSE) returned 404. | **COPYING_BLOCKED_LICENSE_PENDING**. README's MIT badge is not the missing grant. Idea-level comparison delivered; licence obligation OPEN. |

No dependency is installed or added to Core by these rows. Import inspection is
not a frozen transitive dependency qualification: any later adoption must pin its
selected distribution, native files, dependency graph, notices and actual lab
consumer before affected Linux/native checks.

## P15 comparisons and concrete conclusions

### VectorBT: screening cannot shrink the trial census

The pinned `Portfolio` source broadcasts arrays and supplies defaults for missing
parameters; its simulation also maintains cash and fill records. P15 instead
constructs an explicit bounded grid and refuses missing objectives rather than
inventing scores. The useful boundary is therefore a screening export containing
every attempted candidate and its exact identity, followed by P12's original
backtest/ledger; a VectorBT portfolio statistic cannot become a second acceptance
or accounting authority.

Existing product controls are
[`test_lab_retune_grid.py`](../../../tests/unit/domain/test_lab_retune_grid.py)
(`test_k_axes_give_three_to_the_k_candidates`, permutation invariance and missing
J) and [`test_lab_retune_gate.py`](../../../tests/unit/domain/test_lab_retune_gate.py)
(`control_one_outcome_per_candidate_failures_retained`). **Remaining:** no
VectorBT screening export, attempted-grid execution, resource comparison or
survivor-to-detailed-backtest association has been measured. These remain OPEN if
this screening seam supplies the allocated useful delivery; no speed claim is made.

### skfolio: a returned allocation can still carry a solver warning

The pinned convex estimator accounts for turnover relative to previous weights,
exposes fallback trace information, and may return weights while warning that the
solver status is not OPTIMAL. Thus “weights returned” cannot mean a feasible,
converged P15 portfolio candidate. The comparison identifies an explicit adapter
gap: returns/covariance/calendar identity, cost periodicity, solver status and
fallback provenance must accompany candidate weights. P15's current bounded
Decimal parameter grid does not itself supply that portfolio contract.

The existing finite/bounded axis refusals in
[`lab_retune_grid.py`](../../../src/trader_domain/lab_retune_grid.py) and its
direct tests preserve parameter validity; they do not test a solver. **Remaining:**
an actual constrained-weight candidate and infeasible/nonconvergent/fallback
controls through the original Risk/SafeBox consumer are OPEN. No upstream solver
default is silently installed as a user ceiling.

### TA-Lib: warm-up and missing values must retain their meaning

The pinned wrapper documents function-specific lookback, RSI's need for price
changes, a separate unstable-period setting, and NaN propagation which differs
from a rolling mean that later resumes. Consequently a feature comparison must
fix seed/warm-up/unstable-period and missing-data semantics before comparing
candidate performance. Filling those missing observations with zero would create
an apparent signal instead of evidence.

P15's concrete existing control is
`test_a_missing_j_gives_none_for_every_score_that_needs_it` in
[`test_lab_retune_grid.py`](../../../tests/unit/domain/test_lab_retune_grid.py):
incomplete numerical evidence cannot acquire a plateau score. **Remaining:** this
is not an executed indicator oracle. P12's adopted test-only oracle still needs
its exact wrapper/native distribution, notices and numerical/prefix tests; P15's
consumed feature and closed-bar comparison remains OPEN until that evidence is
associated. No runtime TA-Lib import is added here.

### DuckDB: analytical convenience does not establish lab isolation

The pinned settings expose external-state access, community extensions,
autoload/autoinstall controls and thread configuration. External access is
enabled by default there. Therefore a DuckDB-backed research query cannot be
called isolated merely because it is SQL or embedded: selected local immutable
exports, process/network restrictions and actual resource bounds still matter.

P15's [`reduce_study`](../../../src/trader_domain/lab_retune_study.py) is an
in-memory reduction; P12's `lab_ledger.py` and `tests/unit/lab/test_lab_ledger.py`
at the recorded P12 commit retain the full core-owned trial census. A second
analytical database cannot become its writer or certify completeness. The useful
reference conclusion is to keep any future SQL results as identity-bound research
DATA. **Remaining:** no P15 bounded-query consumer or native query/cancellation/
resource measurement exists in this delivery; that analytical seam remains OPEN.

### Freqtrade: an untriggered signal is not a leakage control

The pinned lookahead procedure compares a baseline with separately sliced runs.
Its stated limitation is that signals which never trigger are not verified;
absence of reported bias can therefore miss a faulty path. It also changes wallet,
stake, protection and order-type settings to avoid diagnostic interference, so
its output is not this product's risk or fill acceptance.

For P15, an exercised planted peeking rule and original-coordinate prefix checks
must remain in P12's backtest runner/canary delivery. The current
[`test_lab_retune_study.py`](../../../tests/unit/domain/test_lab_retune_study.py)
control `a_failure_is_carried_and_its_neighbours_are_unscored` preserves the
important downstream consequence: a failed evaluation does not disappear or
improve its neighbours. **Remaining:** the P15 finalist path must consume the
actual P12 leakage result; a source comparison and synthetic reduction cannot
stand in for the planted-edge replay on real klines. That integration is OPEN.

### Jesse / Optuna: best completed trials are not the search population

Jesse's pinned research API exposes backtest, Monte Carlo, ML, significance and
optimization entry points. Its metrics use configurable return annualization;
these summaries are not P15's net-R statistical contract. Optuna exposes all
trial states separately from best-trial selection, and its `tell` contract
distinguishes COMPLETE, FAIL and PRUNED. Exporting only a winning/completed trial
would discard attempts relevant to multiple testing.

The concrete product comparison is P12's `RunEntry`/`trial_count` in
`lab_ledger.py`, where failed and aborted trials count, alongside P15's
`control_one_outcome_per_candidate_failures_retained` in
[`test_lab_retune_gate.py`](../../../tests/unit/domain/test_lab_retune_gate.py).
The useful conclusion is an all-attempts registration/export boundary before any
search result reaches plateau selection. **Remaining:** temporal/nested search
execution, pruning/failure export and final-holdout isolation have not been
demonstrated for a P15 Jesse/Optuna adapter. That empirical delivery remains OPEN.

### Hummingbot: inventory and partial execution belong in the experiment

The pinned market-making implementation adjusts proposals for inventory and can
add transaction costs; its inventory calculation crosses float/Decimal
representations. Its TWAP executor preserves residual exposure from planned,
refreshed and failed orders when stopping. These are concrete research factors,
not permission to treat a failed slice as no exposure.

P15 can represent bounded spread/inventory parameters in
[`RetuneAxis`](../../../src/trader_domain/lab_retune_grid.py); its gate controls
`control_study_cost_multiple_equals_stress_multiple` and
`control_paired_lcb_strictly_above_policy_value` keep evaluation on the declared
stress basis and against status quo. **Remaining:** the actual market-making /
TWAP / admissible hedge study still needs original P12 primitives, adverse
selection, fee/reprice churn, slow/asymmetric fills, inventory limits and recovery
controls. No such execution or incremental-value result is claimed. Those
allocated experiments are OPEN; no connector or execution owner is duplicated.

### TradingAgents: role diversity needs a matched experiment

The pinned graph selects specialist analysts, bounds debate rounds, and applies
an as-of cutoff to resolved memory for historical runs. It makes role roster,
discussion budget and memory availability concrete experiment inputs. Agreement
among roles is therefore not an independent sample count or a verified net edge.

P15's plan/roster identity and
[`test_lab_retune_study.py`](../../../tests/unit/domain/test_lab_retune_study.py)
controls for evaluation-order invariance and result identity provide existing
places to preserve deterministic study facts. They do not yet record an executed
multi-role treatment. **Remaining:** matched-data/call-budget baseline,
single-agent and ablation arms, repeated stochastic runs and shared-error
analysis remain OPEN. Their outputs must use P12's cost/OOS reports and original
trial census. No provider call, agent tool, memory service or performance claim is
introduced by this source comparison.

### AI Hedge Fund: the portfolio vision is not an accepted runtime

The pinned README describes a research proof of concept which does not actually
trade. Its vision separates analyst/alpha models, portfolio construction,
allocation, master risk and execution, while explicitly identifying aspirational
parts. The useful comparison is that role or portfolio proposals remain separate
from financial authority; copying a second risk/execution layer would not fill
P15's missing research evidence.

P15's [`RetuneProposal`](../../../src/trader_domain/lab_retune_gate.py) is DATA,
and `test_the_result_is_frozen_data_without_any_authority_field` in its
[`direct tests`](../../../tests/unit/domain/test_lab_retune_gate.py) records that
boundary. **Remaining:** crypto-adapted portfolio versus baseline/single-role/
ablation studies at matched information and call budgets, with costs, latency and
OOS utility, remain OPEN. A source organisation comparison supplies no measured
incremental value, funds, provider sign-in or execution capability.

### NautilusTrader: differential simulation must fix fill assumptions

The pinned fill-model document makes touched-limit eligibility, one-tick
slippage, random seed and liquidity consumption explicit. Its default permits
touch eligibility without probabilistic one-tick slippage; disabling liquidity
consumption can reuse displayed size across simulated orders. An external replay
with these defaults is therefore not an independent STRESS oracle for P15.

P15 already binds the study and candidate cost multiple to the study design in
[`lab_retune_study.py`](../../../src/trader_domain/lab_retune_study.py) and
[`lab_retune_gate.py`](../../../src/trader_domain/lab_retune_gate.py), with
`a_policy_at_another_stress_is_refused` and cost-basis controls in their tests.
The useful conclusion is to record model/settings/seed alongside the same recorded
inputs and explain fill mismatches before comparing strategies. **Remaining:**
no cross-engine differential replay, numerical parity or native packaging result
is claimed. Any selected differential experiment remains OPEN and cannot replace
the original P12/FM2 execution model.

### HKUDS: exposure and mark-to-market are different evidence events

The pinned README distinguishes experiment notice exposure, explicit message
reads, treatment variants and live mark-to-market leaderboard scoring. This
provides a useful experiment-design comparison: a prompt being exposed is not a
completed treatment, and a marked position is not a closed, reconciled net-R
outcome. P15 must preserve trial population and timing rather than selecting only
leaderboard winners.

The corresponding concrete consumer is P12's registered `TrialKey`, failed /
aborted `RunEntry` and core-owned metrics at the recorded P12 commit, plus P15's
[`ingest_study_result`](../../../src/trader_domain/lab_retune_ingest.py), whose
repaired contract says reported statistics are not authenticated by canonical
reduction. **Remaining:** treatment/exposure/settlement controls and any actual
scoring comparison are OPEN. The pinned root LICENSE returns 404, so copying or
derivation stays blocked; an MIT badge does not close that grant obligation.

## Recorded result and limits

All eleven rows now have a P15-specific design/control conclusion and an immutable
upstream reference. Ten have an inspected source/document body and licence grant;
HKUDS has the inspected pinned README and an unresolved licence grant. This is
source-comparison delivery only: zero runtime adoptions, zero NOT_SELECTED
decisions, zero new Linux/native executions and zero strategy-performance claims.

The empirical rows explicitly left OPEN above must remain in the phase's single
remaining-work list until their applicable useful delivery is proved or the user
amends the scope. This document does not convert the Phase 12 dependency, a
reported statistic, an unexecuted control or a historical diagnostic into P15
acceptance. The integrated phase review must check this association with the
actual final carrier and its evidence.
