# Phase 17 external-component comparisons

Owner: Root Codex 01a23748 / comparison helper p17_reconcile / win-naji.
Inspected 2026-12-02. The remaining-work list is [report.md](report.md).

This is completed source analysis and an explicit consumer checklist. It runs no
upstream code or product tests and grants no phase, numerical, licence, browser,
native or deployment acceptance. REFERENCE_ONLY means the comparison below is
the useful delivery; it does not mean NOT_SELECTED or an installed framework.

## Allocation and source boundary

The direct P17 allocations in `docs/spec/readme-answers.md` are OpenMausBot
(B11/FN8), QuantStats (reports), APScheduler (conditional schedule status),
Lightweight Charts (market/chart consumers), Jesse (LE14b/research views) and
HKUDS AI-Trader (LE14b/FN research views). The P17 plan's closing external-component
amendments also name DuckDB/skfolio/VectorBT **outputs** as report inputs. Those
three supplier seams are listed separately below; that wording does not allocate
their engines, optimisers or new runtime installations to the portal.

Other projects in the seventeen-project allocation have no direct P17 row:
CCXT, Cryptofeed, TA-Lib, Freqtrade, Hummingbot, TradingAgents, AI Hedge Fund and
NautilusTrader. Their actual phase owners retain their obligations. React and
TypeScript are separately approved P17 build dependencies, rather than additional
projects in that seventeen-project count.

Product comparisons use committed P17 source `ce2e53746fd3009d15ed6749fc5a2c55e4b930af`
and the explicitly identified supplier commits below. Frontend files are a
separate in-progress delivery: paths and package pins do not imply a successful
build or accepted runtime consumer. No supplier branch is copied into P17 by
this comparison.

## Frozen primary sources and licence disposition

| Project | Inspected immutable source | Licence/dependency disposition |
|---|---|---|
| Lightweight Charts | Version 5.3.0; annotated tag `3ace79a29e65292119683d241d1b09b910b2d341` resolves to commit `0bad38a070220e6315aa779bb80483fe97cf6d1b`. [LICENSE](https://github.com/tradingview/lightweight-charts/blob/0bad38a070220e6315aa779bb80483fe97cf6d1b/LICENSE), [NOTICE](https://github.com/tradingview/lightweight-charts/blob/0bad38a070220e6315aa779bb80483fe97cf6d1b/NOTICE), [README](https://github.com/tradingview/lightweight-charts/blob/0bad38a070220e6315aa779bb80483fe97cf6d1b/README.md), [package.json](https://github.com/tradingview/lightweight-charts/blob/0bad38a070220e6315aa779bb80483fe97cf6d1b/package.json). NOTICE blob `37971d0b7b5ec7110b759e73301c8fede45db174`. | Apache-2.0 plus its actual attribution notice and visible TradingView link. README identifies incorporated tslib under BSD Zero Clause; package.json declares runtime `fancy-canvas` 2.1.0. The selected distribution, those notices and the locked dependency graph need to travel with the actual built assets. |
| OpenMausBot | Existing pin `5e3b992220cb04b02590ab338f5ebd6e8fef81c0`; [PlanUsage.tsx](https://github.com/milind-soni/OpenMausBot/blob/5e3b992220cb04b02590ab338f5ebd6e8fef81c0/src/components/PlanUsage.tsx), [usage.ts](https://github.com/milind-soni/OpenMausBot/blob/5e3b992220cb04b02590ab338f5ebd6e8fef81c0/src/lib/usage.ts), [LICENSE](https://github.com/milind-soni/OpenMausBot/blob/5e3b992220cb04b02590ab338f5ebd6e8fef81c0/LICENSE), [NOTICE](https://github.com/milind-soni/OpenMausBot/blob/5e3b992220cb04b02590ab338f5ebd6e8fef81c0/NOTICE). PlanUsage blob `ec012947d6e4fec41efaed537362b5ec32ab25a9`. | Root Apache-2.0 and its NOTICE do not grant the separate enterprise licence. No source, branding, enterprise module, Electron/server, credential store or dependency is incorporated. This is an interaction/meaning comparison. |
| QuantStats | Existing P13/P14 pin `d1a214fb906e76f974f45cdccf923b601c67a756`; [reports.py](https://github.com/ranaroussi/quantstats/blob/d1a214fb906e76f974f45cdccf923b601c67a756/quantstats/reports.py), [utils.py](https://github.com/ranaroussi/quantstats/blob/d1a214fb906e76f974f45cdccf923b601c67a756/quantstats/utils.py), [LICENSE.txt](https://github.com/ranaroussi/quantstats/blob/d1a214fb906e76f974f45cdccf923b601c67a756/LICENSE.txt). Reports blob `b0176c7fc8aa17876d5fbe8cd22b5853b092fb59`; licence blob `d645695673349e3947e8e5ae42332d0ac3164cd7`. | Apache-2.0 verified. Reuse the P13 manifest's dependency analysis: numpy/pandas/scipy/matplotlib/seaborn/tabulate/yfinance/dateutil are not added to Core or the browser. No report generator, HTML template or numerical module is imported. |
| APScheduler | Existing P14 stable-3.11.3 comparison pin `4308ec95b94069f5dbdddb6c60fb792dfc8c40a4`; [userguide.rst](https://github.com/agronholm/apscheduler/blob/4308ec95b94069f5dbdddb6c60fb792dfc8c40a4/docs/userguide.rst), [LICENSE.txt](https://github.com/agronholm/apscheduler/blob/4308ec95b94069f5dbdddb6c60fb792dfc8c40a4/LICENSE.txt). Guide blob `5db29820c8103c33878c1be43f16a64cfc12981d`; licence blob `07806f8af9dd3253ebdb5710b67e73124aea4941`. | MIT verified; no scheduler, job store, executor or transitive dependency is installed. This is a stable-v3 reference, with no v4-prerelease assumption. |
| Jesse | Existing P13/P14/P15 pin `54f99227fd801b4b90166fcd5be07ac2828f329e`; [live_chart_service.py](https://github.com/jesse-ai/jesse/blob/54f99227fd801b4b90166fcd5be07ac2828f329e/jesse/services/live_chart_service.py), [closed_trade_service.py](https://github.com/jesse-ai/jesse/blob/54f99227fd801b4b90166fcd5be07ac2828f329e/jesse/services/closed_trade_service.py), [charts.py](https://github.com/jesse-ai/jesse/blob/54f99227fd801b4b90166fcd5be07ac2828f329e/jesse/services/charts.py), [LICENSE](https://github.com/jesse-ai/jesse/blob/54f99227fd801b4b90166fcd5be07ac2828f329e/LICENSE). Live-chart blob `66e80bd564e56ee3c0c097d2e50f4e92ad99c343`; licence blob `436d9edffaf3dbcb9099c02d82370a21a130da46`. | MIT source grant verified. No premium entitlement, chart asset, second dashboard, persistence engine or Python/native dependency is adopted. P13's pinned requirements analysis remains a reference, not platform qualification. |
| HKUDS AI-Trader | Existing P14/P15 pin `d03ff6c056b32ced735adf7c19ed8175adb1c8df`; [README](https://github.com/HKUDS/AI-Trader/blob/d03ff6c056b32ced735adf7c19ed8175adb1c8df/README.md), [research/README.md](https://github.com/HKUDS/AI-Trader/blob/d03ff6c056b32ced735adf7c19ed8175adb1c8df/research/README.md). Research README blob `2da7c20fb2217ed8e663e680714979e7635edd3f`. | **COPYING_BLOCKED_LICENSE_PENDING**: the exact pinned root LICENSE request returned GitHub `404 NOT_FOUND` again. The README badge is not a verified grant; no conclusion is drawn about an uninspected grant elsewhere. Idea-level comparison only, with no copied code/assets, translated implementation, external service or dependency. |

The OpenMausBot canonical cache under
`.cache/external-components-20261107/current-phase56/p6-openmausbot/upstream`
was reused. Its actual LICENSE SHA-256 is
`cfc7749b96f63bd31c3c42b5c471bf756814053e847c10f3eb003417bc523d30`
and NOTICE is
`57fb71dc08142c7c01fb4143d3411ad38f94393fc3f465b267c9246862cd24f4`,
matching `UPSTREAM_PRIMARY_SOURCE_MANIFEST.json`. Missing selected source bodies
were read through the primary GitHub repository at the exact revisions above;
no upstream executable was run or installed for these comparisons.

## P17 comparisons and concrete useful delivery

### Lightweight Charts: renderer adoption remains an actual delivery

The allocated gap is a local candle/price/volume/fill-marker renderer, while the
existing display kernels have no browser chart renderer. The selected 5.3.0 npm
distribution is pinned in `frontend/portal/package-lock.json` with integrity
`sha512-w16fu2/FteUkIJdgc9G2tOCKs1fwFSqnqF8+kMgHGv0uGIfcfpEJhziSaQbML1yrkbeg4nQXV3msjmhBzhLNhw==`.
The upstream tag-to-commit association above identifies the inspected source;
it does not by itself prove distribution/build provenance or native acceptance.

The useful existing boundary is
[`portal_candle_reads.py`](../../../src/trader_domain/portal_candle_reads.py):
the chart first consumes CandleStore, caches only closed pages, and keeps its
bounded browsing sub-cap beneath the existing DATA budget. Its concrete controls
include `check_store_first_charges_nothing`, `check_open_page_refetched` and
`check_rate_capped_never_queues` in
[`test_portal_candle_reads.py`](../../../tests/unit/domain/test_portal_candle_reads.py).
The chart adapter must consume that owner rather than opening another exchange
stream or letting a renderer fetch its own history.

Disposition: **ADOPTED, DELIVERY/QUALIFICATION OPEN**. The frontend owner holds
`frontend/portal/src/Chart.tsx` and the actual static notice/build work. Required
remaining proof is its real consumer, retained Apache/NOTICE/tslib/fancy-canvas
licences and attribution link, built-asset hashes, current malformed/stale/time
ordering/reconnect/marker controls, mobile/RTL/keyboard accessibility and bounded
large-history/browser/router measurements. No chart acceptance is claimed here.

### OpenMausBot: missing usage is a state, not a zero meter

The pinned `PlanUsage` distinguishes unavailable quota windows and absent reset
times from measured percentages. It shows a missing-report state instead of
inventing a remaining allowance. That is a useful comparison for our provider
tiles. Its dynamic inline meter width is unsuitable for our exact CSP and is
not copied; its polling/refresh/provider-account machinery is not an authority
supplier for this product.

Our actual provider mapping is
[`brain_status.py`](../../../src/trader_domain/brain_status.py): the provider book
supplies status, a status probe alone never proves Connected, and unknown CLI
text is never guessed to mean quota or sign-in. Concrete controls in
[`test_brain_status.py`](../../../tests/unit/brain/test_brain_status.py) are
`test_a_probe_alone_never_shows_connected` and
`test_an_unknown_text_is_an_error_never_a_guessed_limit_or_sign_in`.
The P17 conclusion is to keep quota percentage, reset moment, sign-in and
availability as separate authenticated facts; absent quota/reset remains UNKNOWN
and confers no account/tool/trading right.

Disposition: **REFERENCE_ONLY; source comparison complete**. Actual B11/FN8
browser binding and its missing/reset/stale visual controls remain P17 delivery
work; this comparison does not upgrade the earlier P6 provider evidence.

### QuantStats: a tearsheet's cleaned curve is not evidence completeness

At the pinned source, `reports.html` defaults to 252 periods/year and date
matching, drops missing returns in that mode, and aligns comparison starts by
nonzero observations. A string benchmark initiates a yfinance download.
`_prepare_returns` preserves missing observations, but benchmark preparation can
backfill its calendar and replace missing calculated returns with zero. Therefore
even one library's report paths have distinct missing-data semantics.

Our existing P17
[`portal_account.py`](../../../src/trader_domain/portal_account.py) separates
display benchmarks from account/risk facts and uses each scope's actual UTC
day-start equity. The controls
`test_benchmark_venue_and_total_use_their_own_real_day_start_equity` and
`test_benchmark_missing_or_zero_equity_has_no_percentage` in
[`test_portal_account.py`](../../../tests/unit/domain/test_portal_account.py)
prevent a displayed total from becoming an average of venue percentages or an
unknown denominator from becoming zero performance.

The supplier report comparison is against P12 source
`a17bf2110ee4343be407260fae2f18ab9a751ca2`: `lab_report.build_report` keeps typed
STRESS/base/display metrics and missing external values. Its existing controls
are `test_missing_external_value_stays_null_never_a_default` and
`test_no_episode_leaves_evidence_null_never_zero` in `tests/unit/lab/test_lab_report.py`.
Those supplier tests were read, not executed or accepted by P17.

Disposition: **REFERENCE_ONLY; source comparison complete**. No new numerical
gap justifies installing QuantStats in the portal. FN11/LE14b must display actual
qualified report records with sampling/calendar/cash-flow/fee/funding and
quality exclusions visible. It must neither embed upstream raw HTML nor download
a benchmark, fill a gap to imply continuity, or turn report scores into promotion
acceptance. Actual report endpoint/rendering/producer acceptance remains OPEN.

### APScheduler: a future trigger is not a successful report

The stable-v3 guide separates trigger, job store, executor and execution event.
Pausing clears the next-run time; persistent startup requires an explicit job ID
and replacement to avoid duplicates. Misfire grace and coalescing can skip or
combine missed invocations, and a nonwaiting shutdown does not cancel running
work. A next-run field, or its absence, therefore cannot say whether a required
report completed, failed, is paused, or never had a producer.

P14 source `462a5050f0966baa0729d65650ab0591c6947a79` has pure
`learn_report.report_window`/report builders. The module explicitly schedules,
persists and delivers nothing. Its `test_a_window_is_half_open_at_the_cut` and
`test_input_order_never_changes_the_report_bytes` provide useful report-boundary
controls, not scheduler-install evidence. The existing runtime
[`Timers`](../../../src/trader/bus/timers.py) and
[`test_due_timers_come_out_in_deadline_then_arm_order_exactly_once`](../../../tests/unit/bus/test_timers.py)
already own monotonic timer behavior; the portal adds no second trading clock.

Disposition: **REFERENCE_ONLY; conditional status comparison complete**.
Show schedule status only when its actual phase owner supplies a qualified
producer, retaining job/window identity, paused/running/missed/error state,
last **durable** result and source age separately from next trigger. Without
that producer the portal reports unavailable/UNKNOWN, rather than manufacturing
an APScheduler installation or success. Actual runtime scheduling is an upstream
dependency, not fulfilled by the pure report calendar.

### Jesse: explanation views need journal identity and real chronology

The pinned live-chart service keys a chart by session, exchange, symbol and
timeframe, filters executed orders to those with execution times, and merges
stored/current series by timestamp. Its closed-trade service converts cumulative
fill quantity into incremental records instead of appending the cumulative total
again. These are useful explanation-view identity and duplicate-display concerns.
However, `charts._calculate_equity_curve` fabricates one-day spacing if supplied
timestamps are absent or length-mismatched. That fallback is unsuitable for our
known-at-time evidence and must not be adopted.

Our existing [`portal_stream.py`](../../../src/trader_domain/portal_stream.py)
retains stream ordering/epoch semantics; `check_seq_order` and
`check_resume_never_replays` in
[`test_portal_stream.py`](../../../tests/unit/domain/test_portal_stream.py)
are concrete display-stream controls. P12's pinned `replay_facts.py` and
`tests/unit/lab/test_replay_facts.py` add the explicit
`test_a_1m_bar_is_served_from_its_available_ns_never_at_its_close_ms` and
`test_served_answers_are_prefix_invariant` controls. Those supplier controls
demonstrate the required distinction between a candle timestamp and its actual
availability; their execution/acceptance is not claimed by this document.

Disposition: **REFERENCE_ONLY; source comparison complete**. The completed
conclusion for LE14b is to join each explanation to the original journal IDs,
venue/symbol/book, experiment/seed/model/data/source lineage and actual
availability coordinate. Fill markers deduplicate by journal/fill identity;
entry/exit reasons and protection lines come from accepted records. No synthetic
calendar, second accounting engine or premium chart capability supplies evidence.
Actual explanation DTO, accepted producer and chart integration remain OPEN.

### HKUDS AI-Trader: experiment identity and evaluation time stay explicit

The pinned research README separates backend exports from downstream analysis
and figure generation, with experiment/variant/date/market filters. It also
describes anonymized output and redaction. This is an idea-level comparison;
it does not establish that its exports meet our secret isolation, trading,
statistics or permission contracts. The repository's external platform,
PostgreSQL choice, agent integration and copy-trading paths are not adopted.

The useful P17 conclusion is a research-view contract that shows experiment and
variant identity, evaluation/availability time, source/model/data lineage and
research versus admitted state. Slow analysis workers publish bounded records;
the UI reads existing AdminApi/journal projections and cannot launch an external
agent platform or turn a scoreboard into a real-money result. P12's typed
`lab_report.EpisodeOutcome` and its
`test_rows_of_another_model_version_set_are_pooled_evidence` control provide an
existing lineage comparison; P17's LIVE-only account admission and pre-key
empty-card controls keep research output away from the user's money cards.

Disposition: **REFERENCE_ONLY, idea-level comparison complete;
COPYING_BLOCKED_LICENSE_PENDING**. The missing grant is explicitly retained;
no licensed code/asset adoption or full licence closure is claimed. Actual
LE14b experiment/status rendering and the original producer remain OPEN. Any
future copying needs verified grant/scope before source work.

## Named analytical-output supplier seams

| Output named by the P17 plan | P17 comparison/delivery boundary | Remaining proof |
|---|---|---|
| DuckDB | Display identity-bound immutable analytical exports through the existing report/API owner. Do not install a browser SQL engine or make an analytics database the financial writer. Reuse P14/P15's pinned source/licence comparisons rather than repeat an unaffected database campaign. | The selected query/export and accepted producer have not been supplied to P17; bounds, cancellation, source identity and missing/error rendering remain required if used. |
| skfolio | Show candidate weights, solver/fallback/infeasible state and source/calendar identity as research facts. Returned weights do not imply original Risk/SafeBox feasibility or promotion. Reuse P15's `029ae0bdaf0021fcce34abc2805365edc3a473c1` comparison and BSD-3-Clause disposition. | Actual accepted output schema/producer, provenance and nonconvergent/fallback display controls. No solver import or optimisation acceptance is claimed. |
| VectorBT | Show the original full trial census and candidate lineage, including failed/pruned work; an upstream screened portfolio summary does not become this product's fills or admission score. Reuse P15's `34b6d5935e3ea3eccd549e2592bc0f455b8045f5` comparison and Apache-2.0 plus Commons Clause disposition. | Actual accepted screening/export producer and all-attempts association; no framework, synthetic fill engine or unrestricted licence grant is implied. |

Supplier evidence: canonical
`.cache/integration/p13-resume-20261202/external-comparisons.json`,
`.cache/integration/p14-evidence-20261202/external-reference-comparisons.json`,
and `docs/evidence/phase-15/external-comparisons.md` on the P15 owner branch.
These retain their original scopes and do not close P17 consumer acceptance.

## Honest exit state

Direct project rows: one selected adoption with delivery/qualification OPEN,
five completed bounded REFERENCE_ONLY comparisons, zero NOT_SELECTED decisions.
HKUDS's grant remains unverified and copying blocked. The three named downstream
output seams remain explicit producer/consumer dependencies. No library was
installed by this comparison; the frontend owner's separately selected build
dependencies are recorded without claiming their qualification.

No numerical, pytest, mutation, browser, native, deployment, measured-performance
or phase-exit result is produced here. The integrated phase review must associate
the actual final consumer source and evidence, resolve every applicable OPEN
delivery/permission/producer item, and retain the original qualified suppliers'
scope before accepting Phase 17.
