# تدقيق الأساس التقني للنصائح

الموجود أساس مختبَر لحساب المخاطر والبيانات؛ هذا لا يثبت جاهزية التداول الآلي أو ربحية استراتيجية. لم يُعتمد أي رقم جديد من النصائح.

Checkpoint `12337caf98c1a90d56bc77cd9563af0b4ca930b3`; original896-file snapshot unchanged. Read-only: no tests, installation, router/network or canonical writes. Existing focused proofs retain their narrow scope; fullgate/mutation acceptance belongs to root.

Corrected original meanings:20% is fees/expected profit,70% is API utilization,10M is USD24h volume. The initial shorthand interpretation is preserved in history and is not a user requirement. Other coverage/acceptance is unchanged.

Classification: TESTED_FOUNDATION = implementation + meaningful cited tests, with runtime/integration still outstanding. PARTIAL = material components missing. PLANNED_ONLY = design/placeholders, not functioning system.

## F01 Kill switches, loss limits and drawdown — TESTED_FOUNDATION

Pure state transitions latch daily loss, drawdown, velocity, streak and outage trips; restrict increases while reductions remain allowed, produce events/commands and enforce scoped resume evidence. Key defaults are daily loss .02 and max drawdown .10. These are separate existing defaults; the advice20% number concerns fee/expected-profit ratio, not drawdown.

Phase: Phase4; actual dispatch/recovery Phase5.

Code: [src/trader_domain/risk_state.py:817](C:/Users/NSDAA/CRYPTO/src/trader_domain/risk_state.py:817), [src/trader_domain/risk_state.py:995](C:/Users/NSDAA/CRYPTO/src/trader_domain/risk_state.py:995), [src/trader/config/keys.py:1558](C:/Users/NSDAA/CRYPTO/src/trader/config/keys.py:1558), [src/trader/config/keys.py:1563](C:/Users/NSDAA/CRYPTO/src/trader/config/keys.py:1563).

Test evidence (existing, not rerun): [tests/unit/risk/test_kill_switch.py:69](C:/Users/NSDAA/CRYPTO/tests/unit/risk/test_kill_switch.py:69), [tests/unit/risk/test_kill_switch.py:125](C:/Users/NSDAA/CRYPTO/tests/unit/risk/test_kill_switch.py:125), [tests/unit/risk/test_state.py:199](C:/Users/NSDAA/CRYPTO/tests/unit/risk/test_state.py:199).

Missing acceptance:
- Connect real exchange/equity observations, durable state, dispatch, reconciliation and independent safe-box enforcement.
- Prove venue-side cancellation/flatten/restart/recovery and full phase gates; pure transition tests do not prove a live kill switch.
- Starting key defaults are not a readback of user settings or consent for real money.

## F02 Leverage and liquidation distance — TESTED_FOUNDATION

Actual linear/inverse liquidation and venue-tier calculations exist. choose_leverage finds a feasible bounded leverage without enlarging risk-capped notional. Liquidation distance is max((B+1)*slipped-stop distance,sigma floor,minimum distance,session-open move); B=3 means three stop distances beyond the stop, four from entry. Starting max-leverage key is5, not a blanket2-to5 recommendation.

Phase: Phase4 numerical model; Phase5 exchange execution.

Code: [src/trader_domain/risk_money.py:709](C:/Users/NSDAA/CRYPTO/src/trader_domain/risk_money.py:709), [src/trader_domain/risk_sizing.py:747](C:/Users/NSDAA/CRYPTO/src/trader_domain/risk_sizing.py:747), [src/trader_domain/risk_sizing.py:986](C:/Users/NSDAA/CRYPTO/src/trader_domain/risk_sizing.py:986), [src/trader/config/keys.py:1520](C:/Users/NSDAA/CRYPTO/src/trader/config/keys.py:1520).

Test evidence (existing, not rerun): [tests/unit/risk/test_risk_math_golden.py:615](C:/Users/NSDAA/CRYPTO/tests/unit/risk/test_risk_math_golden.py:615), [tests/unit/risk/test_sizing.py:681](C:/Users/NSDAA/CRYPTO/tests/unit/risk/test_sizing.py:681), [tests/unit/risk/test_sizing.py:766](C:/Users/NSDAA/CRYPTO/tests/unit/risk/test_sizing.py:766).

Missing acceptance:
- Validate current venue maintenance tiers, collateral/margin/mark/funding inputs and real account results for each product.
- Wire safe order submission and verify exchange accepted margin/leverage/protection. A rough5x liquidation rationale is not a guaranteed liquidation level.

## F03 Maker/taker fees, slippage and funding versus net edge — PARTIAL

CostTerms/loss_per_unit include entry/exit fees, adverse funding and stop slippage. Evaluator selects maker entry only for GTX and taker otherwise, takes taker exit and conservative forecast/last/current adverse carry. Sizing counts rebates as zero; a4x round-trip-cost stop floor is stop geometry. AI expected_value_r is recorded metadata, not validated expected net profit. Paper maker.0002/taker.0005 are example defaults, not verified live commission rates.

Phase: Phase4 cost/risk; Phase10/12/13/16 strategy evidence.

Code: [src/trader_domain/risk_money.py:1004](C:/Users/NSDAA/CRYPTO/src/trader_domain/risk_money.py:1004), [src/trader_domain/risk_money.py:1028](C:/Users/NSDAA/CRYPTO/src/trader_domain/risk_money.py:1028), [src/trader_domain/risk_evaluate.py:1625](C:/Users/NSDAA/CRYPTO/src/trader_domain/risk_evaluate.py:1625), [src/trader_domain/risk_evaluate.py:1644](C:/Users/NSDAA/CRYPTO/src/trader_domain/risk_evaluate.py:1644), [src/trader_domain/risk_sizing.py:696](C:/Users/NSDAA/CRYPTO/src/trader_domain/risk_sizing.py:696), [src/trader/config/keys.py:2008](C:/Users/NSDAA/CRYPTO/src/trader/config/keys.py:2008), [src/trader_domain/risk_intent.py:705](C:/Users/NSDAA/CRYPTO/src/trader_domain/risk_intent.py:705).

Test evidence (existing, not rerun): [tests/unit/risk/test_risk_math_golden.py:1184](C:/Users/NSDAA/CRYPTO/tests/unit/risk/test_risk_math_golden.py:1184), [tests/unit/risk/test_risk_math_golden.py:1216](C:/Users/NSDAA/CRYPTO/tests/unit/risk/test_risk_math_golden.py:1216), [tests/unit/risk/test_risk_math_golden.py:1234](C:/Users/NSDAA/CRYPTO/tests/unit/risk/test_risk_math_golden.py:1234), [tests/unit/risk/test_sizing.py:572](C:/Users/NSDAA/CRYPTO/tests/unit/risk/test_sizing.py:572).

Missing acceptance:
- Implement and validate complete execution/fill model, spread, queue/nonfill/adverse-selection, impact, latency, venue-specific fee tiers and realized funding.
- Establish positive net edge from honest out-of-sample, walk-forward and forward evidence. Cost-aware risk bounds alone neither estimate alpha nor prove profitability.
- No universal fee/expected-profit ratio20% or expected-profit2x-cost admission rule has been adopted by this audit. Current4x round-trip-cost rule is only a stop-distance sanity floor.

## F04 Martingale, adding to losing positions and loss chasing — TESTED_FOUNDATION

A price-geometry veto rejects loss-side ADD/averaging down against held/combined entry. Same-instrument loss-window reentry clips risk and quantity to the smallest prior losing trades. Kelly cap decreases immediately and may increase only under its evidence/time/new-high rules; effective sizing multiplies only downward brakes. Raw AI confidence is never sized.

Phase: Phase4; Phase5 order enforcement.

Code: [src/trader_domain/risk_sizing.py:1145](C:/Users/NSDAA/CRYPTO/src/trader_domain/risk_sizing.py:1145), [src/trader_domain/risk_sizing.py:1108](C:/Users/NSDAA/CRYPTO/src/trader_domain/risk_sizing.py:1108), [src/trader_domain/risk_sizing.py:606](C:/Users/NSDAA/CRYPTO/src/trader_domain/risk_sizing.py:606), [src/trader_domain/risk_sizing.py:412](C:/Users/NSDAA/CRYPTO/src/trader_domain/risk_sizing.py:412), [src/trader_domain/risk_intent.py:703](C:/Users/NSDAA/CRYPTO/src/trader_domain/risk_intent.py:703).

Test evidence (existing, not rerun): [tests/unit/risk/test_sizing.py:852](C:/Users/NSDAA/CRYPTO/tests/unit/risk/test_sizing.py:852), [tests/unit/risk/test_sizing.py:821](C:/Users/NSDAA/CRYPTO/tests/unit/risk/test_sizing.py:821), [tests/unit/risk/test_sizing.py:326](C:/Users/NSDAA/CRYPTO/tests/unit/risk/test_sizing.py:326).

Missing acceptance:
- Enforce on real reconciled positions, reservations, outstanding orders and all entry/ADD dispatch paths.
- The implemented loss-side condition is price geometry, not an all-in after-fee/funding unrealized-PnL test.
- No automatic doubling is authorized; the existing same-instrument reentry clip and distinct trip-resume timers have their actual policy semantics. The advice10M number concerns24h volume, not a cooldown.

## F05 Portfolio heat, aggregate coin/cluster/CVaR and stress budgets — TESTED_FOUNDATION

Typed limits include per-trade, open risk, per-coin collateral, cluster, portfolio CVaR and stress bounds. Correlations are estimated conservatively; clusters are rebuilt from the matrix. Opposite exposure does not free stop-risk/cluster budget. Pending/reserved exposure and full multi-account controls exist in tests; this is more precise than an undefined heat percentage. Liquidity gate separately checks fresh24h quote volume against min_quote_volume_24h, whose starting key default is5,000,000 quote units (COIN-M convertedUSD). It also caps notional by measured volume/depth/impact, so a10MUSD volume proposal alone is neither the current key nor proof of executable liquidity.

Phase: Phase4; own exchange facts/dispatch Phase5.

Code: [src/trader_domain/risk_limits.py:261](C:/Users/NSDAA/CRYPTO/src/trader_domain/risk_limits.py:261), [src/trader_domain/risk_limits.py:265](C:/Users/NSDAA/CRYPTO/src/trader_domain/risk_limits.py:265), [src/trader_domain/risk_stats.py:799](C:/Users/NSDAA/CRYPTO/src/trader_domain/risk_stats.py:799), [src/trader_domain/risk_stats.py:896](C:/Users/NSDAA/CRYPTO/src/trader_domain/risk_stats.py:896), [src/trader_domain/risk_stats.py:1234](C:/Users/NSDAA/CRYPTO/src/trader_domain/risk_stats.py:1234), [src/trader_domain/risk_book.py:479](C:/Users/NSDAA/CRYPTO/src/trader_domain/risk_book.py:479), [src/trader/config/keys.py:1651](C:/Users/NSDAA/CRYPTO/src/trader/config/keys.py:1651), [src/trader_domain/risk_evaluate.py:979](C:/Users/NSDAA/CRYPTO/src/trader_domain/risk_evaluate.py:979), [src/trader_domain/risk_evaluate.py:2158](C:/Users/NSDAA/CRYPTO/src/trader_domain/risk_evaluate.py:2158).

Test evidence (existing, not rerun): [tests/unit/risk/test_portfolio_correlation.py:96](C:/Users/NSDAA/CRYPTO/tests/unit/risk/test_portfolio_correlation.py:96), [tests/unit/risk/test_portfolio_correlation.py:125](C:/Users/NSDAA/CRYPTO/tests/unit/risk/test_portfolio_correlation.py:125), [tests/unit/risk/test_engine_execution_caps.py:347](C:/Users/NSDAA/CRYPTO/tests/unit/risk/test_engine_execution_caps.py:347), [tests/unit/risk/test_engine_execution_caps.py:368](C:/Users/NSDAA/CRYPTO/tests/unit/risk/test_engine_execution_caps.py:368).

Missing acceptance:
- Wire full reconciled cross-account/cross-venue holdings, working orders and atomic reservations into production guard facts.
- Complete integration/storage and native/live gates. Model correlation and stress cannot guarantee a bound on real discontinuous loss.
- Do not infer an aggregate-open-unrealized-loss threshold or correlated-position COUNT cap from existing fractional risk budgets. The advice70% number concerns API rate-limit utilization, not portfolio allocation/confidence.

## F06 ATR stops and scenario stress — TESTED_FOUNDATION

Wilder ATR, volatility quality/freshness, FHS scenarios, conservative CVaR and stress loss are implemented as pure calculations. Stop sanity uses max(1.5ATR,4round-trip fees) plus supplied swing geometry. These are risk/model calculations, not an installed stop-order engine or proof of resilience to every crash.

Phase: Phase4; scenario research Phase12.

Code: [src/trader_domain/risk_stats.py:673](C:/Users/NSDAA/CRYPTO/src/trader_domain/risk_stats.py:673), [src/trader_domain/risk_stats.py:1011](C:/Users/NSDAA/CRYPTO/src/trader_domain/risk_stats.py:1011), [src/trader_domain/risk_stats.py:1465](C:/Users/NSDAA/CRYPTO/src/trader_domain/risk_stats.py:1465), [src/trader_domain/risk_sizing.py:709](C:/Users/NSDAA/CRYPTO/src/trader_domain/risk_sizing.py:709).

Test evidence (existing, not rerun): [tests/unit/risk/test_sizing.py:572](C:/Users/NSDAA/CRYPTO/tests/unit/risk/test_sizing.py:572), [tests/unit/risk/test_risk_math_golden.py:1184](C:/Users/NSDAA/CRYPTO/tests/unit/risk/test_risk_math_golden.py:1184).

Missing acceptance:
- Validate real history/data continuity, instrument scaling and missing-tail behavior for operational inputs.
- Run designed historical/crash/cost/latency/forward campaigns in Strategy Lab; preserve model uncertainty rather than treat a scenario as a worst-case guarantee.
- Wire protective venue orders and prove fills/reconciliation during gaps and restarts.

## F07 Market regime detection and calibrated AI — PARTIAL

regime_of v0 has six trendUP/RANGE/DOWN x HIGH/NORMAL volatility buckets. Calibration and weight-snapshot mathematics have leakage/evidence-floor/step-cap tests. This is neither a broad liquidity/funding/correlation/event classifier nor reinforcement learning, and is not an autonomous live strategy controller.

Phase: Phase3 pure types/math; intelligence/opportunities Phase10.

Code: [src/trader_domain/brain_targets.py:242](C:/Users/NSDAA/CRYPTO/src/trader_domain/brain_targets.py:242), [src/trader_domain/brain_pack.py:174](C:/Users/NSDAA/CRYPTO/src/trader_domain/brain_pack.py:174), [src/trader_domain/brain_calibration.py:303](C:/Users/NSDAA/CRYPTO/src/trader_domain/brain_calibration.py:303), [src/trader_domain/brain_weights.py:395](C:/Users/NSDAA/CRYPTO/src/trader_domain/brain_weights.py:395), [src/trader/intel/__init__.py:4](C:/Users/NSDAA/CRYPTO/src/trader/intel/__init__.py:4).

Test evidence (existing, not rerun): [tests/unit/brain/test_targets.py:130](C:/Users/NSDAA/CRYPTO/tests/unit/brain/test_targets.py:130), [tests/unit/brain/test_calibration.py:206](C:/Users/NSDAA/CRYPTO/tests/unit/brain/test_calibration.py:206), [tests/unit/brain/test_weights.py:139](C:/Users/NSDAA/CRYPTO/tests/unit/brain/test_weights.py:139).

Missing acceptance:
- Implement/publish causal feature producers, full intended regime/context classes and strategy routing, with timing/provenance and out-of-sample validation.
- Wire providers, scheduler, calibrated episodes and persisted feedback; prove stale/missing/contradictory inputs fail closed.
- Raw confidence alone is not a calibrated probability or evidence of net returns. The advice70% number concerns API rate-limit utilization; it proposes no new confidence gate.

## F08 Reinforcement learning and automatic parameter learning — PLANNED_ONLY

Current source contains no SB3/RLlib/sklearn/XGBoost/torch training imports and no declared dependencies for them. Learn/LabCtl/Promo package is a phase placeholder. Existing calibrated brain skill/weights and bounded Kelly state are specific mathematical updates, not an RL policy or unrestricted self-optimization.

Phase: Phase12/14/15/16.

Code: [src/trader/learn/__init__.py:4](C:/Users/NSDAA/CRYPTO/src/trader/learn/__init__.py:4), [src/trader_lab/__init__.py:4](C:/Users/NSDAA/CRYPTO/src/trader_lab/__init__.py:4), [pyproject.toml:75](C:/Users/NSDAA/CRYPTO/pyproject.toml:75).

Missing acceptance:
- A separately specified offline experiment could be built in Lab, after validating dependency/runtime/CPU/RAM compatibility. Installation alone does not deliver it.
- Define data/action/reward/transaction model, leakage controls, immutable holdout, baseline comparisons, risk constraints and reproducibility.
- Prove OOS/walk-forward/stress and forward evidence before gated promotion; learner cannot own hard limits or its own acceptance rules.

## F09 Automatic walk-forward, Monte Carlo, shadow/paper and promotion — PLANNED_ONLY

Designs explicitly schedule validation pipeline, Monte Carlo/crash suite, PaperBroker, Shadow engine and PaperGate/promotion. Production Lab, PaperBroker and Learn/Promo packages are placeholders. A documented pipeline and tests of risk replay are not an implemented strategy-selection service.

Phase: Phase12/13/14/15/16.

Code: [src/trader_lab/__init__.py:4](C:/Users/NSDAA/CRYPTO/src/trader_lab/__init__.py:4), [src/trader/adapters/paper/__init__.py:4](C:/Users/NSDAA/CRYPTO/src/trader/adapters/paper/__init__.py:4), [src/trader/learn/__init__.py:4](C:/Users/NSDAA/CRYPTO/src/trader/learn/__init__.py:4), [.cache/p12-design/PLAN.md:1108](C:/Users/NSDAA/CRYPTO/.cache/p12-design/PLAN.md:1108), [.cache/p12-design/PLAN.md:1280](C:/Users/NSDAA/CRYPTO/.cache/p12-design/PLAN.md:1280), [.cache/p12-design/PLAN.md:1293](C:/Users/NSDAA/CRYPTO/.cache/p12-design/PLAN.md:1293).

Missing acceptance:
- Implement chronological train/validation/test, purging/embargo, trial/multiple-testing accounting, sealed OOS results and cost-realistic replay.
- Build and pass Paper/Shadow execution, evidence, calibration and promotion/rollback gates under current amendments.
- Keep current product precedence: do not import an outdated paper-before-live condition from an old plan sentence when later user amendments change the live workflow.

## F10 API budgets, WebSocket transport and reconnect — PARTIAL

Binance read side has shared host weight pools/reserves,429 throttles and418 bans. Stream transport restricts TLS/origin/control APIs. Market-data supervisor implements bounded retries, jitter/backoff, per-host reconnect caps, watchdog/rotation and explicit stale/unknown behavior. It is explicitly PUBLIC READ SIDE ONLY, not order retries or venue protection. Current rate.ip_weight_fraction and rate.order_fraction defaults are.5, not the proposed.70. WeightBudget applies the non-PROTECT cap to a KNOWN live pool; with an unknown pool no cap is enforced, although bans/throttles/counting remain. The order-count share is explicitly a Phase5 consumer.

Phase: Phase2/3 read side; Phase5 trade side.

Code: [src/trader/adapters/binance/budget.py:143](C:/Users/NSDAA/CRYPTO/src/trader/adapters/binance/budget.py:143), [src/trader/adapters/base/transport/ws_transport.py:223](C:/Users/NSDAA/CRYPTO/src/trader/adapters/base/transport/ws_transport.py:223), [src/trader/marketdata/link.py:515](C:/Users/NSDAA/CRYPTO/src/trader/marketdata/link.py:515), [src/trader/marketdata/supervisor.py:16](C:/Users/NSDAA/CRYPTO/src/trader/marketdata/supervisor.py:16), [src/trader/config/keys.py:637](C:/Users/NSDAA/CRYPTO/src/trader/config/keys.py:637), [src/trader/config/keys.py:638](C:/Users/NSDAA/CRYPTO/src/trader/config/keys.py:638), [src/trader/adapters/binance/budget.py:132](C:/Users/NSDAA/CRYPTO/src/trader/adapters/binance/budget.py:132).

Test evidence (existing, not rerun): [tests/unit/binance_market/test_shared_budgets.py:125](C:/Users/NSDAA/CRYPTO/tests/unit/binance_market/test_shared_budgets.py:125), [tests/unit/binance_market/test_shared_budgets.py:150](C:/Users/NSDAA/CRYPTO/tests/unit/binance_market/test_shared_budgets.py:150), [tests/unit/marketdata/test_supervisor_reconnect.py:53](C:/Users/NSDAA/CRYPTO/tests/unit/marketdata/test_supervisor_reconnect.py:53), [tests/unit/marketdata/test_supervisor_reconnect.py:299](C:/Users/NSDAA/CRYPTO/tests/unit/marketdata/test_supervisor_reconnect.py:299), [tests/unit/binance_read/test_budget.py:91](C:/Users/NSDAA/CRYPTO/tests/unit/binance_read/test_budget.py:91), [tests/unit/binance_read/test_budget.py:254](C:/Users/NSDAA/CRYPTO/tests/unit/binance_read/test_budget.py:254).

Missing acceptance:
- Complete future application supervision and production integration; prove live reconnection/rate-limit behavior and venue-specific resource budgets.
- Implement each exchange trading adapter and order budget/protection/reconciliation path independently; public frame recording is not four-venue trading readiness.
- Do not retry indeterminate order writes as if they were idempotent reads.
- Verify unknown venue/host quota sources and safe trade-side order budgets; the current read-side unknown-pool behavior must not be described as enforcing a universal70% utilization ceiling.

## F11 Exchange-side stops, protection and independent approval — PARTIAL

Risk outputs carry stop/protection contracts; independent verifier tests reject malformed management/protection or missing facts. Safe-box wire/boundary skeleton exists. Actual ExecEngine/OMS/Guard and Recon packages are phase placeholders; an approved stop specification does not prove an exchange accepted or retained it.

Phase: Phase4 approvals; Phase5 execution/guard/reconciliation.

Code: [src/trader_domain/risk_intent.py:446](C:/Users/NSDAA/CRYPTO/src/trader_domain/risk_intent.py:446), [src/trader/execution/__init__.py:4](C:/Users/NSDAA/CRYPTO/src/trader/execution/__init__.py:4), [src/trader/recon/__init__.py:4](C:/Users/NSDAA/CRYPTO/src/trader/recon/__init__.py:4), [src/trader_safebox/__init__.py:21](C:/Users/NSDAA/CRYPTO/src/trader_safebox/__init__.py:21).

Test evidence (existing, not rerun): [tests/unit/risk/test_protection_approval.py:120](C:/Users/NSDAA/CRYPTO/tests/unit/risk/test_protection_approval.py:120), [tests/unit/risk/test_protection_approval.py:156](C:/Users/NSDAA/CRYPTO/tests/unit/risk/test_protection_approval.py:156).

Missing acceptance:
- Implement only-authorized order path, sealed own-fact guard, reduce-only/close semantics, precision/limits and idempotent order IDs.
- Place and read back venue-native protective orders, handle rejects/partial fills/gaps/disconnect/restart/manual changes, and reconcile unprotected exposure.
- Pass native integration, failure injection and phase/runtime gates; never report stop safety merely because a dataclass or unit test exists.

## F12 Key vault and secret protection — PARTIAL

Secret wrappers redact output, reject casual copying/pickling and wipe their owned bytearray; scrubber masks registered encodings with documented limits. Existing persistent vault backend is WindowsVault/CredentialManager/DPAPI; InMemoryVault is for tests. Current safe-box package is skeleton/wire/boundaries. No Linux encrypted vault implementation was found. Cryptography dependency is not the Linux service.

Phase: Phase2 legacy foundation; Linux/SafeBox migration LX/Phase5.

Code: [src/trader/admin/vault/vault.py:94](C:/Users/NSDAA/CRYPTO/src/trader/admin/vault/vault.py:94), [src/trader/admin/vault/windows.py:262](C:/Users/NSDAA/CRYPTO/src/trader/admin/vault/windows.py:262), [src/trader/admin/vault/secret.py:40](C:/Users/NSDAA/CRYPTO/src/trader/admin/vault/secret.py:40), [src/trader/admin/vault/scrub.py:67](C:/Users/NSDAA/CRYPTO/src/trader/admin/vault/scrub.py:67), [src/trader_safebox/__init__.py:21](C:/Users/NSDAA/CRYPTO/src/trader_safebox/__init__.py:21), [pyproject.toml:560](C:/Users/NSDAA/CRYPTO/pyproject.toml:560), [docs/spec/RULES-PRECEDENCE.md:46](C:/Users/NSDAA/CRYPTO/docs/spec/RULES-PRECEDENCE.md:46).

Test evidence (existing, not rerun): [tests/unit/vault/test_secret.py:74](C:/Users/NSDAA/CRYPTO/tests/unit/vault/test_secret.py:74), [tests/unit/vault/test_scrub.py:30](C:/Users/NSDAA/CRYPTO/tests/unit/vault/test_scrub.py:30), [tests/unit/vault/test_scrub.py:202](C:/Users/NSDAA/CRYPTO/tests/unit/vault/test_scrub.py:202).

Missing acceptance:
- Replace Windows-only legacy backend per Linux-only amendment, with actual encrypted storage, service/UID isolation, key lifecycle and recovery design.
- Implement safe-box-owned secrets/signing and independent request guard; demonstrate no withdrawal permission and no secret egress across all paths.
- Close outstanding legacy vault verification/type debt and Linux threat-model/native tests. A zeroized Python buffer does not erase all interpreter/OS copies.

## F13 Deterministic risk replay/audit versus operational trading — TESTED_FOUNDATION

Full decision context captures prestate, policy, derived statistics and guard inputs with an externally required hash; isolated-child tests replay stored bytes without clock/derive/fixture access. A pinned literal full-record golden exists. This supports reproducibility, not a live account or profitable strategy. Current fullgate/mutation review is separate and not asserted green by this audit.

Phase: Phase4 R10 context; persistence/wiring R11 and Phase5.

Code: [src/trader_domain/risk_replay.py:432](C:/Users/NSDAA/CRYPTO/src/trader_domain/risk_replay.py:432), [src/trader/execution/__init__.py:4](C:/Users/NSDAA/CRYPTO/src/trader/execution/__init__.py:4).

Test evidence (existing, not rerun): [tests/unit/risk/test_r10_replay_context.py:128](C:/Users/NSDAA/CRYPTO/tests/unit/risk/test_r10_replay_context.py:128), [tests/unit/risk/test_r10_record_golden.py:48](C:/Users/NSDAA/CRYPTO/tests/unit/risk/test_r10_record_golden.py:48).

Missing acceptance:
- Complete persistence/transaction/storage integration, producer provenance and recovery, full authoritative gate and independent primary-oracle review.
- Complete execution, native forward/runtime acceptance and user-consented live package; no current real-money readiness follows from pure replay success.

## Suggested constants remain proposals

| Proposal | Current code and limit |
|---|---|
| Fees at most20% of expected profit | Proposal only; no20% fee/expected-profit admission ratio is implemented or adopted. Cost-aware loss sizing exists, while expected_value_r remains recorded AI metadata; strategy netedge validation remains incomplete. Existing daily-loss.02/drawdown.10 key defaults are separate facts, not the meaning of this20% proposal. |
| 2-5x leverage | Starting max leverage5 is a cap, no blanket minimum2 or fixed trade leverage. Engine searches feasible margin/liquidation bounds; notional never grows because leverage is available. |
| 70% API rate-limit utilization | Proposal only. Current governed IP-weight/order-share defaults are.5. Known live weight pools cap non-PROTECT usage; unknown pools are counted but not capped, while bans/throttles still apply. Order-count governor is a Phase5 consumer. This70% says nothing about confidence or allocation. |
| Minimum10MUSD24h volume | Proposal only, not10-minute cooldown. Current min_quote_volume_24h key default is5,000,000 in pair quote units (COIN-M convertedUSD). Gate checks fresh measured volume and separate spread/depth; sizing uses volume/depth/impact caps.24h turnover alone does not certify fills. Actual stored user settings were not read. |
| Net edge at least2x costs | No universal new2x expected-edge rule. Current4x round-trip fee floor applies to stop distance, not proof of profitable net alpha. Full netedge evidence remains a Lab/forward requirement. |

Source: [docs/spec/RULES-PRECEDENCE.md:33](C:/Users/NSDAA/CRYPTO/docs/spec/RULES-PRECEDENCE.md:33), [docs/spec/RULES-PRECEDENCE.md:31](C:/Users/NSDAA/CRYPTO/docs/spec/RULES-PRECEDENCE.md:31), [docs/spec/RULES-PRECEDENCE.md:45](C:/Users/NSDAA/CRYPTO/docs/spec/RULES-PRECEDENCE.md:45).

## Dependencies

All seven requested library families (SB3, Ray/RLlib, scikit-learn, XGBoost, torch, CCXT, TA-Lib) are absent from9 examined lock files and direct/optional pyproject dependencies; AST import scan of222 tracked source modules finds no imports. NumPy2.5.3 is locked for Lab. Core uses its own adapters/transport with websockets17.2, not CCXT. Cryptography50.0.2 does not imply a Linux vault has been built. No installed-environment or compatibility assertion is made.

A future Lab experiment is possible in principle; dependency/arm64/Python3.14 feasibility, resource budget and data/validation/promotion contracts must be proved before adoption. No library install was requested or performed.

## Existing focused receipts

- .cache/p4-impl/R10/resume-20261019/r10-components-linux-141.xml: 141 cases, 0 failures, 0 errors, 0 skips; SHA256 3f59363fcd94cd309cc2001081fab56c8a00cd408cb84bd322362d794db83251.
- .cache/p4-impl/R10/resume-20261019/fullgate-contract-repairs-first.xml: 256 cases, 0 failures, 0 errors, 0 skips; SHA256 bd2a589c26bf7f0474b20118d78ebbe1390acbfdc1f6e3e9a041d473d686c238.
- .cache/p4-impl/R10/resume-20261019/control-gap-repairs-linux.xml: 120 cases, 0 failures, 0 errors, 0 skips; SHA256 346bce5e131e5b15f8bcc7c90ffe82dfeb798526174153029c7b176d7c3249e7.

Raw advice and external financial/exchange/library claims are parent-owned and separately fact-checked. This audit verifies local implementation and limitations only.
