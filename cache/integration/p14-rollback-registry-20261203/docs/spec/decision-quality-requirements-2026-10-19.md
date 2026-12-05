# Decision-quality requirements (user amendment,2026-10-19)

طلب المستخدم إدخال جميع البنود الناقصة في البرمجة، ودمج المكرر وفحص التعارضات.
هذه وثيقة متطلبات وتتبع؛ وجود البند هنا لا يعني أن تنفيذه اكتمل أو نُشر على الراوتر.

The source is the user's numbered list in the existing conversation. The English
rows below are normalized summaries, not verbatim quotations. Original numbering
is retained: there is no supplied36;179 numbered groups cover1–180, and the first
nine groups contain several independently testable obligations. Item10 states the
user's suggested priorities. Never fill the absent number with an invented rule.

## Binding implementation boundaries

- All product runtime, state and dashboard remain on the home CCR2116 Linux
  container. The canonical laptop checkout is development/test/sync preservation.
- The deterministic Risk Engine and user hard limits remain authoritative. AI
  confidence, provider/role weighting, regimes, healthy performance and experiments
  cannot bypass a veto, raise a hard ceiling or authorize a trade. Learned policies
  may tighten activity within the approved envelope; every change is versioned and
  audited. Advisory Risk opinions are distinct from the independent Risk Engine.
- Critical missing, stale, broken or unauthenticated required data means no risk
  increase. Missing optional evidence may reduce conviction only where the validated
  policy expressly allows it. Incomplete-data tests do not authorize guessing.
- Entry, ADD and risk-increasing changes require their applicable gates. Emergency
  reduction, cancellation and protective actions keep their existing safety paths;
  self-critique and unavailable analytical evidence must not block necessary safety.
- Confidence must identify its meaning, horizon, sample support and calibration
  evidence. An AI's self-reported number is not a measured probability. Unavailable
  evidence remains unavailable; no invented funding/OI/liquidation/news facts.
- Returns and promotion use net fees, spread/slippage and funding with explicit
  benchmarks, units, horizon and uncertainty. Avoid double-counting costs.
  Counterfactuals are labeled simulations with execution assumptions and unknowns,
  never asserted historical fills or hindsight evidence of certain profit.
- New strategies and micro-experiments start in Lab/PAPER or a no-money shadow
  comparison. Live capital requires the existing statistical gates, explicit LIVE
  authorization, reconciliation, protection and risk budgets. The request grants no
  permission to learn by gambling. A Challenger must satisfy the added return AND
  drawdown requirement as well as existing promotion gates, with robust validation.
- Growth/protection/aggressive/economical are policy postures inside approved limits.
  Research-only and shadow-policy comparison do not create new execution book modes
  or mix Backtest, Simulation, Paper and Live results. Research-only submits no orders.
- Cooling, clustered-loss stops, resource budgets and hourly/weekday maps require
  documented strategy-specific settings and representative evidence. Examples in the
  request are not selected constants. A mandatory global delay cannot make a stale
  signal eligible or postpone an urgent protective response.
- Provider weighting retains mandatory roles, available official integrations and
  honest missing-provider status. No reweighting can manufacture consensus or replace
  a required independent risk check. The final decision records material dissent.
- Circuit breakers and orderly withdrawal must preserve exchange-side protection,
  reconcile fills/rejects/partial orders, obey order ownership and use tested recovery.
  Reducing weaker positions first is conditional on execution safety and actual risk.
- Continuous review is product behavior on the router, not a new chat automation.
  Tests, original unfavorable receipts and policy history remain retained. Added
  complexity needs demonstrated net benefit or measurable resilience improvement.

## Evidence and sequencing

Status is being audited against actual files and tests in the SAME existing claim.
No row is accepted solely because a plan mentions it. Existing complete checks are
reused when their bytes and scope still apply. Missing behavior enters its owning
phase with an explicit acceptance condition. R10 was accepted at665bbc6e;
R11 remains in progress, with the current source/evidence checkpoint in HANDOFF.
The integration audit must retain partial subrequirements rather than label an entire
group complete after finding one related field. Cross-references preserve every
number when duplicate ideas share a mechanism.

The requested priority is net-cost/funding evaluation; execution/slippage; regime;
retrievable lessons; resilience/circuit breakers; correlation allocation; promotion.
Current verified bottlenecks and unfinished phase gates remain first, consistent with
item180. A requirements registry or documentation change is not executable behavior.

## Numbered requirements

| Original item | Normalized required behavior |
| --- | --- |
| 1 | Each decision has measurable confidence, primary reasons and explicit assumptions; mandatory pre-entry self-critique checks data sufficiency, bias and opposing scenario; retain the alternative decision; refuse critical missing data; expose and use Bull/Bear/Risk/Portfolio disagreement. |
| 2 | Stronger spike/gap/broken-book/fake-update filtering; regimes cover trend, volatility, liquidity, correlation and liquidation pressure; explicitly weighted volume/flow/derivatives/funding/open-interest confirmation; continuously score source quality and downweight weak sources; per-symbol24h liquidity map. |
| 3 | Measure actual versus expected slippage per trade; defer/cancel entry after sudden spread/depth deterioration; choose Market/Limit/IOC by current conditions; treat rejects/exchange latency as risk; realistic Paper/Lab fees, funding, slippage and partial rejects. |
| 4 | Correlation-aware risk allocation; survival sizing after loss runs; risk-adjusted return, maximum drawdown, time-under-water and funding-drag evaluation; explicit aggregate risk budget; moderate-growth versus capital-protection posture driven by performance/regime. |
| 5 | Honest autopsy of recurring errors and missed opportunities; retrieve similar lessons before final entry; require after-cost/funding walk-forward edge for promotion; Champion/Challenger must improve return and drawdown; store falsified hypotheses. |
| 6 | Separate Backtest/Paper/Live results; expectancy, profit factor, Sharpe/Sortino, drawdown, recovery and after-cost/funding edge dashboard; reject/downweight strategies below minimum net expectancy; test stability across regimes and reject lucky-window promotion. |
| 7 | Survive internet interruption, client sleep and data delay while protecting positions; continuously expose data/connection/position/protection health; circuit breakers for extreme volatility, broken data, repeated errors and liquidations; quickly detect unprotected positions; explicit tested emergency paths. |
| 8 | Diverse opportunity candidates; research current liquidation/funding-chase/thin-liquidity failure patterns; systematic Lab experiments before promotion; controlled policy A/B instead of random changes. |
| 9 | Explain entry, size and exit after execution; dashboard confidence/regime/risk/slippage/funding/linked lessons; audit every policy/limit change and later outcome; clean manual stop/reduce/cancel without state corruption. |
| 10 | Suggested execution priority: net-cost/funding evaluation; execution/slippage; regime detection; mandatory reusable lessons; circuit breakers/resilience; correlation allocation; stricter Champion/Challenger promotion. |
| 11 | Choose the best execution window within a signal; avoid imminent high-impact events absent demonstrated event edge; learn24h timing performance per strategy from liquidity/volatility. |
| 12 | Do not treat correlated trades as independent; calculate effective correlation-adjusted risk; reduce size for common direction/factor concentration. |
| 13 | Separate short-hours/days market memory from long event/funding-pattern memory; retrieve comparable historical states and outcomes. |
| 14 | Reject cosmetic confidence with poor data, edge consumed by fees/funding/slippage, or high randomness; record every refusal and reason for learning. |
| 15 | Bear must attack the thesis with strong counterarguments before entry; failed adversarial review leads to NO_TRADE or smaller permitted size. |
| 16 | Quantify uncertainty; high uncertainty reduces size, waits for confirmation or returns NO_TRADE. |
| 17 | Separate directional, mean-reversion, liquidity/execution, event/news, statistical and funding edge classes with distinct rules and evaluation. |
| 18 | Layered partial targets, protection, momentum-expiry, regime and funding exits; learn whether early exits helped or lost opportunity. |
| 19 | Conservative dynamic allocation rises only after stable performance, falls quickly after deterioration and retains a growth ceiling. |
| 20 | Detect behavioral drift such as excessive trading, unusual sizes or new loss patterns; alert/reduce activity. |
| 21 | Allocate only a very small risk slice to new micro-experiments; retain the rest for validated policies; gradual promotion requires observed success. |
| 22 | Immediate per-trade decision/execution/slippage/funding/plan review plus deeper grouped review; lessons become future rules or warnings. |
| 23 | Use multiple officially available model providers; detect provider deterioration or changed behavior and reduce dependence. |
| 24 | Predefine partial/full stops for data decay, rejects, slippage drift, repeated logic errors and extreme liquidations; stop proactively. |
| 25 | Operating priority is survival first, honest measurement second, growth third; reject improvements that violate that order. |
| 26 | Size reflects signal quality, current liquidity and expected slippage, always inside hard limits. |
| 27 | Manage trade sequences: tighten entry/reduce size after loss runs; prevent excessive size/confidence after win runs; three losses is an example, not a chosen constant. |
| 28 | Detect noisy directionless24h conditions; reduce/stop activity; distinguish useful volatility from randomness. |
| 29 | Numerically price uncertainty into size and the minimum required expected edge. |
| 30 | Monitor continuing net expectancy after costs/funding; reduce allocation or review a decaying edge. |
| 31 | Evaluate entry and continued holding separately; exit when the thesis disappears or funding destroys viability. |
| 32 | Before entry include fees, expected funding, expected slippage and opportunity cost; refuse insufficient net edge. |
| 33 | Prevent rapid arbitrary re-entry after a loss; allow only on materially changed conditions. |
| 34 | Classify entry, exit, execution and data errors separately, with distinct remedies. |
| 35 | Regime selects trend-only or range-only strategies; prohibit mismatched tools without evidence. |
| 37 | Stress promotion candidates against price gaps, vanished liquidity, funding shocks, loss runs and liquidation waves. |
| 38 | After NO_TRADE or exit, record counterfactual opposite-action outcomes without risking capital, for bias-aware learning. |
| 39 | Start with permitted base conviction; add only after further independent confirmations, rather than one-shot concentration. |
| 40 | Increase caution after unusually strong performance; prevent post-profit overconfidence. |
| 41 | Composite visible health covers data, execution, edge, behavior and risk; low health activates defensive posture. |
| 42 | Identify anomalous/nonrepresentative/noisy periods unsuitable for policy learning; prevent harmful updates from them. |
| 43 | Accumulate confirmations over time and multiple timeframes before declaring a signal mature. |
| 44 | Per-symbol dynamic24h liquidity cost affects entry rejection and sizing. |
| 45 | Detect structural breaks; temporarily suspend stale strategies and require reassessment. |
| 46 | Maintain a live opposing scenario for each open trade; prepare exit when it outweighs the hold thesis. |
| 47 | Separate market-beta returns from genuine alpha; reduce strategies dependent only on a rising market. |
| 48 | Context-specific memories for trend, volatility, liquidation, funding and weak-liquidity regimes. |
| 49 | Measure both forgone winners and losses avoided by refusals; balance overcaution and greed from data. |
| 50 | Funding exposure affects entry and continued holding; reduce/exit when funding is no longer viable. |
| 51 | Detect revenge trading, profit chasing and unjustified size increases; impose temporary cooling. |
| 52 | Evaluate early/late entry and exit timing per strategy and improve systematically. |
| 53 | Seek genuinely low-correlated strategies/symbols and independent edge sources. |
| 54 | Reject policies fragile to realistic delayed information, including minutes of delay. |
| 55 | Promotion proceeds Lab, sufficient Paper, very small qualified Live, then evidence-based expansion; explicit kill criteria at every stage. |
| 56 | Detect AI-provider risk/refusal/confidence behavioral drift; downweight or tighten acceptance. |
| 57 | Evaluate directional, liquidity, funding, correlation, execution and data risk together. |
| 58 | Orderly withdrawal reduces size, closes weaker positions first, retains protection and then stops. |
| 59 | Compare deployed policy with a no-money shadow policy before replacing it. |
| 60 | Every complexity increase must demonstrate net-cost improvement; remove additions without benefit. |
| 61 | Periodically assess liquidity, funding, upcoming events and allowed risk; set aggressive/normal/defensive posture within hard limits. |
| 62 | Bound decision/model/data resource consumption; resource exhaustion or excess low-quality decisions triggers economical activity with higher selectivity. |
| 63 | Detect synchronized signals caused by one common factor; avoid fake diversification. |
| 64 | Each signal has a lifetime; delay or changed context invalidates stale opportunities before execution. |
| 65 | Immediately review discipline after major moves, liquidation or funding changes and retain event-linked lessons. |
| 66 | Explicit aggregate open unrealized-loss ceiling triggers orderly reduction, even if individual positions are within their stops. |
| 67 | Distinguish planned gains from lucky news/liquidation windfalls; lucky gains are weak promotion evidence. |
| 68 | Require demonstrated improvement before admitting a new rule/model; reject unsupported complexity. |
| 69 | Persistent slippage deterioration signals execution/market risk and triggers smaller size, different order style or less activity. |
| 70 | Per-symbol behavior profile records movement, misleading signals, levels, liquidations and funding for decisions. |
| 71 | Test policies under deliberately incomplete data; avoid dependence on perfect data while refusing critically missing inputs. |
| 72 | Time-based exit frees capital when expected movement fails to arrive within its strategy window. |
| 73 | Measure both hesitation-related missed opportunities and premature weak entries; calibrate thresholds from evidence. |
| 74 | Do not rapidly scale a newly successful strategy; exceptional early success requires additional observation. |
| 75 | Monitor poor repeated final decisions that disregard Risk/Bear; adjust advisory weighting/consensus without overriding hard Risk veto. |
| 76 | Map historical weak contexts such as poor liquidity, extreme funding/volatility/correlation and major events; tighten/reduce accordingly. |
| 77 | Methodical portfolio risk rebalancing corrects drift without uncontrolled position growth. |
| 78 | Track each open trade hypothesis; immediately review a falsified premise even before stop price. |
| 79 | Separate research-only operation collects/tests without trading after losses or unexplained markets. |
| 80 | Keep only improvements that improve net performance, reduce failure probability or stabilize behavior; prefer few effective ideas. |
| 81 | Per-symbol historically weak-liquidity hours require smaller size/stricter entry; expand only as depth/execution stability improves. |
| 82 | Detect rapidly disappearing/repeated bait liquidity and reduce reliance on unreliable displayed depth. |
| 83 | Hold decisions account for imminent funding, event and violent-move risk separately from entry. |
| 84 | Temporarily suspend a repeatedly losing scenario; three-to-five repeats is an example, not a fixed production threshold. |
| 85 | Match order aggressiveness/speed to signal urgency and liquidity; avoid unnecessary aggressive execution. |
| 86 | Cap the number of correlated positions even when every individual trade meets its limit. |
| 87 | Evaluate whether partial exits improve total return; learn scale-out policy rather than blindly fixing it. |
| 88 | Continuously compare Paper versus Live slippage/reject/funding/timing behavior; reduce/recalibrate material divergence. |
| 89 | Cancel/modify stale pending orders after their decision context changes. |
| 90 | Per-trade execution-quality score covers price, latency, slippage and plan compliance; repeated poor execution lowers symbol/order-style confidence. |
| 91 | Explicit gap/jump/liquidation rules determine stop handling and full thesis reassessment. |
| 92 | Require stronger net edge and less activity when volatility, thin liquidity, funding or liquidations make mistakes costlier. |
| 93 | Record near-entry opportunities blocked by one condition and evaluate whether the filter saved losses or missed winners. |
| 94 | After a configurable win sequence apply stricter size/entry review; prevent inflated confidence. |
| 95 | Prioritize symbols with demonstrated system skill; downweight or safely test weaker ones. |
| 96 | Regularly simulate data outages, order delay, mass rejects, violent moves and funding jumps; measure orderly emergency behavior. |
| 97 | Respect simultaneous short/medium temporal risk budgets, including recent24–72h consumption. |
| 98 | ADD requires stricter admission than initial entry for losing or winning positions; never compound a bad trade into catastrophe. |
| 99 | Continuously score health of the original trade reason; missing rationale favors exit even if price has not hit a stop. |
| 100 | Periodic honest operational review states successes, drift, next controlled changes and frozen policies. |
| 101 | Before holding through the next funding event, assess its expected cost versus edge; reduce/exit/refuse when costly. |
| 102 | Detect funding-chase price moves driven by extreme funding and avoid blindly following the crowd. |
| 103 | Per-symbol hourly liquidity/depth map drives size and entry conditions. |
| 104 | Use price/open-interest expansion or contraction as confirming/refuting context. |
| 105 | Early accelerating liquidation pressure raises caution, reduces size or defers entry. |
| 106 | Recently listed symbols receive smaller size, stricter admission and longer observation until mature. |
| 107 | Keep directional and funding strategies distinct with separate rules and performance attribution. |
| 108 | Extreme volatility automatically reduces aggregate allowed exposure inside hard limits. |
| 109 | Track cumulative position funding versus achieved price return and revisit superficially profitable but net-losing holds. |
| 110 | Measure stress correlation, not just calm averages; allocate for correlated downside. |
| 111 | Sudden spread widening has explicit wait/IOC/cancel rules based on order safety and validity. |
| 112 | Immediate post-liquidation-wave autopsy assesses discipline, slippage and poor signals. |
| 113 | Cap the speed of exposure growth on any symbol despite strong recent performance. |
| 114 | Separate strategy performance in calm and violent regimes; reject unrepresentative promotion. |
| 115 | Use reliable executable-depth measures rather than blindly trusting immediately cancellable displayed orders. |
| 116 | For longer holds account for several upcoming funding cycles, with explicit uncertainty. |
| 117 | Detect excessive low-quality signals during noise and reduce activity. |
| 118 | Stress strategies on historical extreme positive/negative funding before promotion. |
| 119 | Attribute signal quality separately from execution quality so each failure receives the correct remedy. |
| 120 | Data, protection, restraint and review operate continuously24/7 without relying on a daily market close. |
| 121 | After liquidation, require stronger evidence before treating the first rebound as reversal; reduce false-recovery entries. |
| 122 | Treat persistent positive/negative funding as explicit thesis context or reduce prolonged exposure. |
| 123 | Evaluate signals net of expected slippage, spread and near funding; reject weak net opportunities early. |
| 124 | Pending orders have maximum lifetimes tied to signal and liquidity; cancel expired context. |
| 125 | After listing/index/structural news changes, closely monitor the symbol and do not assume old behavior remains valid. |
| 126 | Track volatility risk independently from directional notional exposure. |
| 127 | Rapid repricing has explicit ADD/protection-only/temporary-freeze rules. |
| 128 | Backtest validation includes realistic outages and data gaps; do not trust idealized clean histories alone. |
| 129 | Detect crowded ideas/directions/symbols and increase caution against correlated liquidation risk. |
| 130 | Use event-aware entry/holding/size policies before, during and after high-impact news without blindly chasing it. |
| 131 | Review stagnant positions consuming time/funding/attention with a criterion separate from stop/target. |
| 132 | Poor initial execution immediately tightens ADD admission. |
| 133 | Detect persistent portfolio dependence on one or two leader symbols despite nominal symbol variety. |
| 134 | Simulate emergency exit with all symbols adverse and collapsed depth; measure exit time, cost and orderly recovery. |
| 135 | Match holding horizon to persistent versus short violent moves. |
| 136 | Repeated thesis failures downweight/freeze the strategy even if superficial rules still pass. |
| 137 | Weight confirmations by source/factor independence and discount duplicated information. |
| 138 | Low-relative-volume symbols have lower exposure ceilings and stricter execution constraints. |
| 139 | Rank strategies by realized net funding-adjusted quality, rather than pre-funding return. |
| 140 | No scaling of size/symbols/strategies during noisy or unstable performance; require evidence of stability. |
| 141 | Detect strong price movement unsupported by volume, sustained flow or reliable depth; refuse/reduce hollow signals. |
| 142 | Treat simultaneous proximity to liquidation across positions as portfolio risk; reduce aggregate size/defer entry. |
| 143 | Directional entry against strong funding needs sufficient additional net edge or refusal. |
| 144 | Repeated slippage/reject/latency problems trigger temporary less-aggressive execution, independently from signal count. |
| 145 | Reassess formerly profitable positions that now consume funding/time without progress; past gains do not justify indefinite holding. |
| 146 | Funding jumps trigger explicit temporary entry/holding shock rules. |
| 147 | Measure each symbol's contribution to aggregate drawdown and downweight/review persistently negative contributors. |
| 148 | Prevent contradictory entry/exit/hedge pending orders on a symbol; reconcile the intended state before submitting more. |
| 149 | Stress near-one correlation to expose fragile diversification before promotion. |
| 150 | Temporarily downweight exhausted repetitive signals after recent failure/weakening until statistically justified recovery. |
| 151 | Separate directional admission from sizing; valid direction can still require small size due to liquidity/funding/correlation. |
| 152 | Monitor realized versus expected volatility and reassess stops, size and holding on material persistent divergence. |
| 153 | For closely spaced funding events evaluate cumulative expected cost across the near sequence. |
| 154 | Flag strategies dependent on a narrow single regime and constrain their general portfolio allocation. |
| 155 | Evidence-based partial exits may secure risk while retaining a still-valid incompletely realized thesis. |
| 156 | Include capital efficiency and forgone cleaner opportunities when reviewing long stagnant holds. |
| 157 | Repeated broken local structures require stricter entry and fewer unverified technical assumptions. |
| 158 | Evaluate crypto weekday/weekend stability separately without overgeneralizing a favorable subset. |
| 159 | Early alert on same-direction/common-factor concentration before losses materialize. |
| 160 | Do not grow size/add symbols/activate strategies during noise, unexplained drawdown or poor execution; expand only under demonstrated stability. |
| 161 | After a crash require persistent volume/flow/structure confirmation before treating the first rebound as recovery. |
| 162 | Audit trading concentrated in a few hours for real edge versus operational/time bias. |
| 163 | Model portfolio liquidation-chain risk when several positions have similar small liquidation distance. |
| 164 | Weak/opposing order flow lowers conviction or refuses a technical entry. |
| 165 | Isolate lucky execution-window effects from genuine thesis quality before promotion. |
| 166 | Signals should survive sufficient distinct observations before entry; minimum evidence/lifetime is strategy-specific, not a new guessed global delay. |
| 167 | Detect systematically premature profitable exits and adjust validated holding policy rather than celebrating all gains. |
| 168 | Symbols with unstable spreads have stricter entry/exit execution constraints and lower size ceilings. |
| 169 | Explicitly reconcile conflicting short/medium horizon theses on the same underlying before orders. |
| 170 | Measure strategy capital employed and holding time relative to achieved net return. |
| 171 | Persistent thinning depth or wider spread during a position raises protection priority. |
| 172 | ADD far from original thesis entry region needs a new independent rationale rather than disguising price chasing. |
| 173 | Attribute loss-avoidance skill separately from profitable-opportunity capture; expansion depends on demonstrated source of value. |
| 174 | Excess clustered major decisions can trigger evidence-based temporary cooling to avoid correlated errors. |
| 175 | Downweight symbols with good Paper results but persistently poor real fills/rejects/funding. |
| 176 | Expected funding cost grows with holding horizon; longer horizons require sufficient net edge. |
| 177 | Measure common-factor concentration such as broad market risk, dollar liquidity and sector, beyond symbol names. |
| 178 | Stress stop-distance realism under sharp moves and gaps before accepting a policy. |
| 179 | Rare opportunities with insufficient samples receive conservative confidence/size; rarity is not quality evidence. |
| 180 | Fix the actual data/execution/concentration/funding bottleneck before increasing signals or activity. |

## Implementation audit and acceptance map

اكتمل فحص179مجموعة مرقمة:113جزئية،57في الخطط فقط،9فجوات محددة، ولا مجموعة
مقبولة بالكامل من طرف إلى طرف. الجزئي يعني وجود مكونات عاملة، ولا يعني اكتمال
التحكم والتكامل والقياس والنشر. لا تُعاد كتابة المكونات الصحيحة لمجرد تكرار الطلب.

تحديث المتابعة2026-10-19: طلب المستخدم التأكد من دمج القائمة والنصائح الإضافية.
القائمة كاملة محفوظة ومربوطة بالكود والخطط وشروط القبول أدناه؛ هذا لا يحول البنود
الجزئية إلى مكتملة. بعد التدقيق أُنجز R10، ثم أُضيف منطق حجز محافظ ومراجع اختيارية
لأدلة القرار ضمن R11. إعادة الحساب من السجل وربط التطبيق والتخزين ما زالت قيد العمل.
تفاصيل الفحوص والبصمات في HANDOFF؛ أعداد التدقيق أعلاه تصف لقطة التدقيق الأصلية.

النصائح الإضافية لها13محورًا تأسيسيًا و21محور بيانات/استراتيجية و26ادعاء مفحوصًا
في `.cache/p4-impl/user-advice-20261019/`، مع مراجعة مستقلة. تُستخدم نتائجها داخل
المراحل نفسها؛ لا تنشئ قائمة قواعد منفصلة أو شروط مخاطرة مكررة. المكونات الرياضية
وجامعات البيانات الخام ليست دليلًا على اكتمال التعلم أو التنفيذ أو الترقية الآلية.
قصص الأرباح غير المثبتة وتفضيل RL المطلق لا تصبح قواعد تشغيل، وفحص Polymarket
لا يغيّر نطاق العقود الآجلة المعتمد. أمثلة الرسوم والحجم والرافعة لا تصبح ثوابت جديدة.

Three immutable read audits cover every supplied number exactly once. Full component
findings, explicit test scope, snapshot hashes and every reference remain in the SAME
project at `.cache/p4-impl/user-improvements-20261019/integration-audit.json` and its
three source audits (mirrored by `sync-state:cache/`). Related numbers below include
overlapping subrequirements; they are not permission to discard distinct obligations.
References name the original hashed audit snapshot. Existing tests were read, not
rerun for this audit; R10 repair receipts are separate. No new feature acceptance or
runtime deployment is claimed by this table.

Independent review found28 irrelevant Kelly citations in14 learning rows of the
original121–180 audit. Explicit `merged-reference-corrections.json` excludes those
from accepted evidence; the canonical integration audit applies this errata and
preserves raw snapshot references/original rows. Initial bytes remain in `history/`.
No requirement, status, phase or acceptance condition changed. Source existence and
valid line numbers alone never establish that a reference implements a feature.


### Concrete reconciliation and missing contracts

| Items | Finding and required integration |
| --- | --- |
|1,15,75|Historical audit: pure quorum permits FINAL+RISK+only one BULL/BEAR; the omitted counted PORTFOLIO votes were repaired in the finite2026-10-21 component below. C22 and the broader semantic integration debt remain. Required critique fields alone do not enforce semantic sufficiency/bias review or retain an alternative. Amend the brain/decision pipeline explicitly: independent opposition, all material dissent and the alternative must be bound to the actual decision/evidence. Missing required review prevents new risk; deterministic Risk veto remains final.|
|66|The new aggregate OPEN unrealized-loss reduction ceiling conflicts with the earlier cancellation of aggregate market-loss trips (Amendment7). Design a separately governed open-loss policy with an explicit configurable activation value and safety/reconciliation path. Do not silently resurrect cancelled daily/drawdown/consecutive/velocity trips or invent the value. The new requested behavior remains unfinished.|
|86|Global position count and cluster exposure/open-risk caps exist; a separate correlated-cluster POSITION COUNT policy does not. Specify its grouping/count/limit and test it independently of notional caps.|
|95,147|The existing planned m_symbol is execution-only. Skill ranking and drawdown-contributor review need explicit separate attribution/validated allocation contracts, rather than changing that metric's meaning or feeding raw recent PnL directly into live sizing.|
|67,94,97,113|Specific absent contracts: luck/windfall discount; win-sequence caution; simultaneous rolling temporal budgets; per-symbol exposure-growth speed. Select and validate the policy/units/thresholds in the owning phase. Existing loss/daily caps are not proof of these features.|
|162,170,174|Specific absent contracts: narrow-hour edge versus operational availability bias; capital-time efficiency accounting; evidence-based cooling after clustered correlated decisions. Define causal samples/units and release conditions; protection continues during entry cooling.|
|21,55,59,79|Use Lab/PAPER/no-money comparison first and preserve existing staged LIVE qualification. Research-only is an outer no-order posture; shadow policy is a comparison, not a new execution book or a waiver to gamble.|
|71,128,54|Test gaps, optional omissions and delay realistically; critical insufficiency still refuses risk increases. Passing degraded-data research never authorizes invented current facts.|
|27,84,94,97,166|Example counts,24–72h windows and observation timing are not selected global constants. Define evidence-driven/versioned strategy policies within hard limits; never delay urgent reduction/protection or revive a stale signal.|
|98,132,172|Stricter ADD admission preserves existing no-martingale and price-loss-side ADD constraints: the mark cannot be strictly on the loss side of combined or held entry, and the ADD price cannot be strictly on the loss side of held entry; equality is allowed. This describes price geometry, not every possible fee-inclusive negative PnL. Independent new-risk checks remain; the request does not permit averaging down.|
|60,68,80,180|One shared change-control rule: added complexity needs demonstrable net-cost performance, resilience or stability benefit. Trading-policy promotion also retains the stricter return AND drawdown requirement. Fix observed bottlenecks before increasing activity.|

### Shared mechanisms, preserving distinct scenarios

| Mechanism | Closely related requested items |
| --- | --- |
|Full cost/funding and continued-hold viability|3,11,14,30–32,44,50,83,92,101–102,109,116,118,122–123,139,143,145–146,153,176|
|Hourly liquidity, execution context and symbol profiles|2,11,44,70,76,81–82,85,103–106,111,115,124–125,138,158,162,168|
|Thesis, holding, time and partial-exit review|18,31,46,52,58,72,78,83,87,91,99,109,116,127,131,145,152–153,155–156,167,171,176,178|
|Correlation/factor concentration and constrained size|4,12,19,26–27,39–40,53,57,63,66,77,86,94,97–98,108,110,113,126,129,133,138,140,142,147,149,151,159–160,163,172,174,177|
|Lessons, alternative actions, attribution and validation|5–6,8,13,21–22,34,37–38,42,47–49,54–55,59–60,65,67–68,73–75,80,88,93,95,100,112,114,118–119,128,134,136,139,149,154,158,165,170,173,175,179|
|Regimes, structural changes and false-recovery evidence|2,17,28,35,45,48,76,102,105,107,114,121,125,135,150,154,157,161,164|
|Safety, health, provider drift and disciplined resource use|7,20,23–25,41,45,51,56,58,61–62,69,79,96,108,117,120,127,140,144,146,150,160,171,174,180|

The suggested priorities from item10 apply within dependencies and existing phase
gates. Implement one shared mechanism with tests for every distinct scenario rather
than180 disconnected rules. Phase4 supplies numeric limits and admission; Phase5
execution/reconciliation; Phase9 decision/evidence; Phase10 market intelligence;
Phase11 holding; Phases12–13 realistic Lab/Paper; Phases14–16 learning/attribution/
validation/promotion; Phase17 honest presentation; Phase19 operational recovery.
Existing approved early brain/learning kernels remain foundations, not completed
runtime integration. R10 is accepted; R11/application integration and the recorded
router performance debt remain open. Acceptance of a phase is not completion of
every numbered requirement owned partly by that phase.

### Every original item: current state and missing acceptance

| Item | State | Owning phases | Related items | Acceptance still required |
| --- | --- | --- | --- | --- |
| 1 | جزئي | 4; 9; 10; 14; 17 | 14; 15; 16; 29; 46; 56; 75; 137; 166; 179 | Real pipeline must reject unsupported required evidence, retain an alternative and all material Bull/Bear/Risk/Portfolio dissent (counted Portfolio retention repaired in the finite2026-10-21 component; runtime binding remains), use calibrated versus raw confidence honestly, and keep urgent protection available. |
| 2 | جزئي | 3; 4; 10; 14 | 28; 44; 76; 82; 103; 104; 105; 115; 137; 141; 164 | Fault/capture replays must prove causal fake/gap detection, full regimes and independent-factor weighting, honest source reliability and a map affecting entry/size without stale-data credit. |
| 3 | جزئي | 4; 5; 12; 13; 14 | 69; 85; 88; 89; 90; 111; 123; 144 | Bind planned reference, arrival and fills; reconcile partial/rejects and demonstrate wait/cancel behavior plus emergency exits. Paper-vs-wire differential must use realistic costs/funding/latency. |
| 4 | جزئي | 4; 14; 16; 17 | 12; 19; 27; 53; 57; 61; 63; 66; 97; 108; 110; 126; 147; 177 | Portfolio integration must preserve correlation stress budgets, reduce after deterioration and show net risk-adjusted/drawdown-duration/funding metrics; posture never raises hard ceilings. |
| 5 | مخطط فقط | 12; 14; 15; 16 | 22; 34; 38; 49; 55; 60; 65; 67; 68; 112; 119; 165; 173 | Retrieve causal comparable lessons before decisions, retain failed hypotheses and held-out net walk-forward evidence. Paired promotion must improve return AND drawdown; retain lucky-window refusals. |
| 6 | جزئي | 4; 12; 13; 14; 16; 17 | 30; 47; 55; 67; 88; 114; 139; 154; 158; 165 | Never mix book results; signed fee/funding/slippage goldens must produce correct net metrics and reject low-edge/single-lucky-regime promotion. |
| 7 | جزئي | 3; 4; 5; 19; 17 | 24; 41; 58; 91; 96; 120; 134; 171 | Real-kill/outage/router-restart tests must reconcile exchange truth, avoid duplicate orders, detect unprotected partial fills and retain exchange stops while refusing new risk. |
| 8 | مخطط فقط | 10; 12; 14; 15; 16 | 17; 21; 37; 55; 59; 68; 102; 118 | Versioned liquidation/funding/thin-liquidity hypotheses need reproducible Lab and paired no-money/Paper holdout tests with costs and retained failures before promotion. |
| 9 | جزئي | 4; 5; 11; 14; 17 | 22; 34; 41; 58; 90; 100; 119 | Fill-linked entry/size/exit reasons and policy outcomes must roundtrip. Manual operations under partials/restart must preserve ownership/protection and never corrupt state. |
| 10 | مخطط فقط | 4; 5; 10; 14; 16 | 180 | Track cost, execution, regime, lessons, resilience, correlation and promotion with owning gates, while first resolving actual current bottlenecks. |
| 11 | جزئي | 10; 11; 14 | 44; 52; 81; 85; 103; 130; 162; 166 | Causal event/liquidity replay must choose a still-valid window and disclose unavailable event evidence; held-out after-cost benefit required, no hindsight. |
| 12 | جزئي | 4; 10 | 4; 53; 63; 86; 110; 133; 159; 177 | Current-input portfolio integration must clip/reject correlated entries, resist hedge/alias/missing-rho credit and surface common-factor concentration before dispatch. |
| 13 | مخطط فقط | 14 | 48; 65; 70; 76 | Fixed fixtures must retrieve causal comparable short/long lessons with age/validation/provenance; no future outcome leakage. |
| 14 | جزئي | 3; 4; 9; 10; 14 | 1; 16; 29; 32; 92; 123; 179 | High raw confidence with bad required data or negative net edge must reject with stable reasons; refusal outcomes feed labeled learning without hypothetical-profit credit. |
| 15 | جزئي | 9; 10 | 1; 46; 75; 164 | Applicable risk-increasing entry requires real Bear attack or explicit NO_TRADE/validated clip; retain dissent and preserve emergency protection when analytics are absent. |
| 16 | جزئي | 4; 9; 10 | 1; 14; 29; 179 | Same thesis with poorer evidence must wait/refuse or only reduce size. Missing uncertainty must remain unavailable, never a fabricated confidence. |
| 17 | مخطط فقط | 10; 12; 14; 15 | 8; 35; 53; 107 | Versioned class registry needs distinct causal rules/costs/horizons and separated net attribution; reject invalid cross-class reuse. |
| 18 | جزئي | 4; 5; 11; 14 | 31; 39; 46; 50; 52; 72; 78; 83; 87; 99; 131; 155; 167 | Actual partial/TP replay must conserve quantity, never widen stops, preserve urgent exits and compare causal net hold-vs-exit outcomes. |
| 19 | جزئي | 4; 14; 16 | 4; 21; 27; 40; 74; 94; 113; 140; 160 | Runtime sequence must prove evidence-only bounded increases, immediate deterioration decreases and no capacity/hard-limit breach across restart/concurrency. |
| 20 | جزئي | 4; 14 | 24; 27; 40; 51; 56; 75; 94; 117; 136; 150 | Causal excessive-trading/size/new-loss traces must trigger validated auditable downshift, without treating ordinary recent profit as evidence of edge. |
| 21 | جزئي | 4; 12; 13; 15; 16 | 8; 19; 55; 59; 74 | Separate no-money experiments; later explicitly authorized tiny LIVE sleeves must preserve aggregate limits. Stage kill criteria and observed success precede expansion. |
| 22 | مخطط فقط | 5; 14 | 5; 9; 34; 65; 100; 112; 119 | Partial/close/funding fixtures must emit linked immediate review then grouped evidence; distinguish signal/execution/data causes and retrieve only validated causal lessons. |
| 23 | جزئي | 6; 7; 8; 9; 14 | 56; 75 | Official integrations must fail over honestly with required-role/quota/health evidence; planted provider deterioration reduces dependence without invented answers or consensus. |
| 24 | جزئي | 3; 4; 5; 19 | 7; 20; 41; 58; 69; 91; 96; 120; 144; 146 | Fault sequences must show early partial/full stops, protection/reduction availability, actual reconciliation and evidence-gated resume; retain bad outcomes. |
| 25 | جزئي | 4; 5; 14; 16 | 60; 68; 80; 180 | All future allocation/learning/execution changes preserve hard limits and honest unavailable evidence; reject profitable-looking changes that weaken survival or measurement. |
| 26 | جزئي | 4; 10 | 16; 29; 44; 57; 92; 138; 151; 168 | Worse executable depth/impact/evidence must never raise size; current hard ceilings and source-freshness gates bound every approved quantity. |
| 27 | جزئي | 4; 14 | 4; 19; 20; 33; 40; 51; 94 | Loss/win sequences tighten under documented policy, including net funding loss/breakeven/book isolation and restart. No guessed three-loss constant. |
| 28 | جزئي | 9; 10; 14 | 2; 35; 42; 117; 140; 160 | Out-of-sample noisy versus useful-volatility histories must drive lower activity causally; do not equate volatility with randomness. |
| 29 | جزئي | 4; 9; 10 | 1; 14; 16; 26; 92; 179 | Holding market/cost fixed, worse uncertainty support must lower size or raise edge requirement/wait/refuse; disclose horizon/sample support and never size raw confidence. |
| 30 | جزئي | 4; 14; 16 | 6; 45; 136; 139; 147; 150 | Realized net outcome stream must lower allocation on decaying edge, survive restart and require independent validation to restore. |
| 31 | جزئي | 4; 11 | 18; 46; 50; 78; 83; 99; 101; 131; 145 | Open-position replay must reevaluate hold viability independently of entry and produce bounded exits while preserving exchange-side protection. |
| 32 | جزئي | 4; 5; 10; 12 | 3; 14; 29; 50; 101; 116; 123; 143; 153; 176 | Signed fee/funding/slippage goldens must reject gross-positive/net-negative entries, avoid double-counted spread/cost and disclose opportunity-cost horizon/assumptions. |
| 33 | جزئي | 4; 10 | 27; 51; 84; 150 | Unchanged post-loss thesis/context must wait/refuse under versioned policy; genuinely changed context qualifies only within freshness/no-martingale limits. |
| 34 | جزئي | 4; 5; 14 | 5; 9; 22; 90; 119 | Equal-PnL counterexamples with different causes must receive different evidenced remedies; unknown causality remains unknown. |
| 35 | جزئي | 9; 10; 15 | 17; 28; 45; 76; 114; 154 | Trend/range strategies run only in validated regimes; UNKNOWN/unsupported regimes refuse new risk unless a versioned evidence-backed exception qualifies. |
| 37 | جزئي | 4; 12; 15; 16 | 8; 54; 55; 96; 118; 128; 134; 149; 178 | Retain held-out net candidate results across gap/depth/funding/loss-run/liquidation stresses and reject fragility; never change limits to turn RED into GREEN. |
| 38 | جزئي | 9; 14 | 5; 49; 73; 93; 173 | Record causal foregone actions with stated costs/fills/unknown or void history; simulations never count as real PnL or certain historical fills. |
| 39 | جزئي | 4; 10; 11 | 18; 43; 98; 113; 155; 172 | ADD requires fresh independent rationale, current budget/authority; duplicate evidence cannot increase conviction; preserve quantity and no-averaging-down through partials. |
| 40 | جزئي | 4; 14 | 19; 20; 27; 51; 74; 94; 113 | Lucky windfalls/win streaks cannot rapidly scale size; documented evidence selects caution without guessed win counts or delaying safety exits. |
| 41 | جزئي | 3; 4; 5; 14; 17 | 7; 20; 24; 57; 100; 120 | Composite health must expose age/unknowns, prevent healthy averages masking critical failures and prove defensive activity under bad health. |
| 42 | جزئي | 3; 9; 12; 14 | 28; 37; 54; 67; 114; 128; 158 | Training/promotion must separately flag/evaluate noisy/nonrepresentative windows; exclusions cannot cherry-pick losses or erase unfavorable regimes. |
| 43 | جزئي | 3; 9; 10 | 11; 39; 64; 137; 141; 161; 164; 166 | Duplicate/out-of-order/forming-bar replay must enforce causal independent configured confirmations, signal expiry and no guessed global delay. |
| 44 | جزئي | 3; 4; 10; 14 | 2; 11; 26; 81; 103; 138; 168 | Current depth plus causal per-symbol hour map must affect refusal/size; missing/stale maps explicit, old liquid hours cannot authorize current thin conditions. |
| 45 | جزئي | 9; 10; 14 | 20; 30; 35; 56; 125; 136; 150 | Planted structural break must causally suspend/downweight old policy, retain history and require independent reassessment/Paper evidence to reactivate. |
| 46 | جزئي | 9; 11 | 1; 15; 18; 31; 78; 99 | Update opposing scenario with current sourced evidence and prepare safe exit when dominant; absent analysis never blocks mandatory protection/reduction. |
| 47 | جزئي | 4; 12; 14; 16 | 6; 53; 67; 114; 139; 165; 173 | Benchmark-matched net returns must distinguish rising-market luck from alpha and reduce dependent allocation without removing real economic provenance from hashes. |
| 48 | مخطط فقط | 14 | 13; 65; 70; 76 | Fixed contexts retrieve distinct relevant age/validation/source-linked lessons; future/irrelevant/unvalidated memory cannot qualify as entry evidence. |
| 49 | جزئي | 9; 14 | 38; 73; 93; 173 | Refusal corpus must show both missed wins and avoided losses with uncertain execution/cost assumptions and held-out bias-aware updates; no simulated real-profit credit. |
| 50 | جزئي | 4; 11 | 18; 31; 32; 83; 101; 109; 116; 122; 143; 145; 146; 153; 176 | Signed upcoming/accrued funding across horizon must trigger validated reduce/exit on gross-positive net-costly holds while protective orders remain. |
| 51 | جزئي | 4; 10; 14 | 20; 27; 33; 40; 94; 174 | Unjustified size/frequency escalation after wins/losses triggers documented cooling/downshift with honest cause and no guessed constant; safety reductions remain available. |
| 52 | مخطط فقط | 11; 14 | 11; 18; 22; 72; 87; 131; 156; 162; 167; 170 | Compare causal timing alternatives under identical fees/funding/fill assumptions, separate lucky execution windows and require held-out net improvement with safe stop/exit invariants. |
| 53 | جزئي | 4; 10; 15; 16 | 4; 12; 17; 63; 110; 133; 149; 154; 177 | Independence evidence survives stress/crowding and symbol-alias traps; all sleeves stay within CVaR/capacity/hard limits. |
| 54 | جزئي | 3; 4; 9; 12; 16 | 37; 42; 64; 71; 96; 128 | Time-shift real availability by realistic seconds/minutes without future leakage; reject fragile policies rather than fake-freshen timestamps. |
| 55 | جزئي | 4; 12; 13; 15; 16 | 5; 6; 8; 21; 37; 59; 74; 88; 96 | Durably bind stages to current validated net evidence and kill criteria; expansion requires observed success and existing LIVE authorization; failed stages never self-promote. |
| 56 | جزئي | 9; 14 | 1; 20; 23; 45; 75 | Controlled provider behavior shift causes evidence-based downweight/tighter admission, preserving mandatory roles and deterministic Risk veto. |
| 57 | جزئي | 4; 5; 10; 11 | 4; 12; 26; 41; 50; 126; 142; 151; 163; 177 | Single current pipeline snapshot combines all risks without stale/mismatched producer credit; adverse change cannot raise allowed exposure and dispatch is independently verified. |
| 58 | جزئي | 4; 5; 11; 19 | 7; 9; 24; 96; 134 | Adverse portfolio/partials/rejects/restart must withdraw in execution-safe risk-reducing order, retain/verify protection and never double-close/flip. Weakest-first is conditional on actual safety. |
| 59 | مخطط فقط | 13; 14; 16 | 8; 21; 55; 68; 88 | Same-time current/challenger traces share availability/cost/fill assumptions, submit no real orders and require robust net/drawdown evidence before versioned replacement. |
| 60 | مخطط فقط | 12; 14; 15; 16 | 25; 68; 80; 180 | Paired held-out tests must attribute net improvement or measured resilience/stability benefit, retain negatives and safely retire ineffective additions without removing protection. |
| 61 | جزئي | 4; 10; 11; 14 | 4; 19; 41; 57; 108 | Version posture inputs, cadence, transitions and hysteresis; replay simultaneous liquidity/event/funding deterioration and recovery without raising any hard cap. |
| 62 | جزئي | 6; 7; 8; 9; 10 | 28; 117; 180 | Measure model/data/CPU budgets and quality depletion end to end; prove exhausted budgets cause bounded scheduling without disabling data, protection, reconciliation or emergency work. |
| 63 | جزئي | 4; 10; 14 | 12; 53; 86; 133; 137; 159; 177 | Add factor/source lineage and time-coincident signal grouping; test many symbols repeating one cause versus independently sourced edges, including cross-venue same-coin cases. |
| 64 | جزئي | 5; 10 | 43; 89; 124; 166 | Prove expiry at exact boundary, changed context before send, delayed execution, restart and backward time; invalidation must cancel pending entry without removing protection. |
| 65 | مخطط فقط | 11; 14; 17 | 22; 100; 112 | Record event IDs/time, decision/execution evidence and causal uncertainty; test event-triggered review, restart idempotency and lesson retrieval rather than only scheduled reports. |
| 66 | فجوة محددة | 4; 5; 11 | 4; 58; 97; 108; 142 | Resolve explicit policy authority, scope, loss base, valuation/freshness, activation threshold and release rules; implement durable ordered reduce-only commands, preserving stops, with mixed-venue/stale-mark/partial-failure tests. |
| 67 | فجوة محددة | 14; 15; 16 | 42; 47; 119; 165; 173 | Define pre-event thesis versus ex-post windfall evidence without lookahead; demonstrate that favorable shock-only profits cannot satisfy promotion, while valid event strategies retain honest attribution. |
| 68 | مخطط فقط | 14; 15; 16 | 5; 55; 60; 80 | Execute independent after-cost paired out-of-sample and forward tests; reject cosmetic complexity and improved return accompanied by unacceptable drawdown/stability. |
| 69 | مخطط فقط | 5; 13; 14 | 3; 24; 88; 90; 144; 175; 180 | Compare expected versus actual fills with fees, reject/latency conditions and minimum evidence; show persistent deterioration reduces admission/size or changes a validated style and recovers only through evidence. |
| 70 | مخطط فقط | 10; 14 | 2; 13; 48; 95; 103; 125 | Persist source-labelled/time-valid symbol features and outcomes; distinguish insufficient samples and structural/listing changes; prove relevant profiles are retrieved before a decision. |
| 71 | جزئي | 3; 4; 12; 13; 15 | 54; 128 | Test genuine missing/delayed histories and execution facts through Lab/Paper, with positive controls for optional degradation and negative controls proving critical-source absence never approves. |
| 72 | مخطط فقط | 11; 14 | 18; 131; 145; 156; 170 | Implement strategy-bound fill-time deadlines/progress criteria; test restart/outage/partial fills/exact deadline and safe close without widening a stop or extending a locked horizon. |
| 73 | مخطط فقط | 14; 15 | 49; 52; 93; 173 | Record decision-time candidate and refusal reason before future outcomes; compare avoided losses/missed gains and weak early entries under identical costs, without survivorship or lookahead bias. |
| 74 | جزئي | 4; 14; 16 | 19; 21; 40; 55; 94; 140; 160; 179 | Connect qualified strategy/version evidence to durable probation/rate-limited sizing; prove a short lucky run cannot accelerate promotion and losses reset permitted expansion as policy requires. |
| 75 | جزئي | 7; 8; 9; 14 | 1; 15; 23; 56 | Retain dissent and final rationale, compare repeated outcomes with calibrated evidence and adjust only advisory weights/approved consensus parameters; test unchanged authoritative RiskEngine veto. |
| 76 | جزئي | 4; 10; 14 | 35; 48; 114; 154 | Build causal context cells with minimum evidence, missing-state handling and downside validation; demonstrate timely tightening across regime change without favorable-window promotion. |
| 77 | جزئي | 4; 11 | 4; 86; 108; 110; 159; 177 | Detect mark/correlation drift and test stable prioritized reductions, partial fills and restart; demonstrate no rebalance adds unapproved exposure or loses protection. |
| 78 | مخطط فقط | 11; 14 | 31; 46; 99; 136 | Bind thesis/evidence/predicates at entry; replay falsification before price stop, missing evidence, repeated events and restart; test safe review/close without rewriting history. |
| 79 | جزئي | 4; 10; 12; 13; 14 | 8; 24; 45; 59; 84; 96 | Implement an audited entry-pause/research workflow using permitted books/modes; test no order dispatch or fake PnL, continued live protection/reconciliation and policy-controlled recovery. |
| 80 | مخطط فقط | 14; 15; 16 | 5; 55; 60; 68; 180 | Compare simpler versus enhanced policies on identical after-cost evidence; reject unsupported complexity, adverse failure probability or stability regressions even with higher headline return. |
| 81 | جزئي | 4; 10; 14 | 11; 44; 70; 103; 138; 162 | Construct causal hourly/day-of-week liquidity/fill profiles with sufficient samples; test thin-hour tightening and restrained recovery without confusing a 24h volume total with executable current depth. |
| 82 | جزئي | 3; 4; 10 | 2; 115; 141 | Measure quote persistence/cancellation versus trades from genuine synchronized observations; stress rapidly canceled depth and distinguish true shortage, censored coverage, missing data and uncertain manipulation. |
| 83 | جزئي | 4; 11 | 31; 50; 101; 109; 116; 122; 145; 153; 176 | Compare causal next-event/funding costs and current thesis separately for HOLD versus entry; test imminent event, changed horizon, missed review, stale inputs and safe reduction. |
| 84 | مخطط فقط | 10; 14 | 27; 30; 45; 79; 136; 150 | Version scenario identity, dependence-adjusted evidence, freeze trigger/release/cooldown; replay repeat losses versus a single isolated loss and prove recovery cannot be forced by the model. |
| 85 | جزئي | 4; 5; 10 | 3; 11; 111; 168 | Test urgency/window versus fresh spread/depth, bounded IOC/FOK/GTX behavior, partial fills/rejects and actual slippage; ensure dispatch never increases approved quantity. |
| 86 | جزئي | 4; 11 | 12; 53; 63; 77; 133; 159; 177 | Define user-governed correlated count scope, pending/reserved position counting, cross-venue identity and exact equality; test several individually small correlated positions that pass exposure caps but exceed the new count. |
| 87 | جزئي | 4; 11; 14 | 18; 155; 167 | Compare causal, paired full-trade after-fee/funding outcomes for alternative scale-outs, including all legs, remaining protection and opportunity cost; validate before changing strategy policy. |
| 88 | مخطط فقط | 5; 13; 14 | 3; 55; 69; 90; 144; 175 | Pair comparable books under a versioned realistic fill model; measure funding, rejects, delays and slip differences; test detection/reduction/recalibration with genuine live fills and no pooled balances. |
| 89 | جزئي | 4; 5; 10 | 64; 124; 148 | Test stale context/expiry while resting, cancel-fill races, partial fill plus cancellation, reconnect/restart and duplicate requests; preserve reservations/reconciliation and protect any filled portion. |
| 90 | مخطط فقط | 5; 13; 14 | 3; 34; 69; 88; 119; 144; 175 | Specify score units, causal reference price, delay/slip decomposition, plan compliance and missing fills; validate repeated deterioration reduces only the relevant symbol/style without conflating bad alpha with bad execution. |
| 91 | جزئي | 3; 4; 5; 11 | 7; 24; 37; 96; 178 | Replay gapped prices, vanished depth, liquidation proximity and unavailable network into actual protective order/reconciliation paths; measure survival behavior and post-event thesis invalidation, including failed/partial exits. |
| 92 | جزئي | 4; 10; 14 | 14; 16; 26; 29; 32; 57; 117; 123; 143; 151 | Combine causal fill/funding/liquidation uncertainty with a validated net-edge gate; test higher costs cannot enlarge size or improve admission and noisy high-volatility states reduce activity. |
| 93 | مخطط فقط | 14; 15 | 38; 49; 73; 173 | Record the candidate and single blocking condition before outcome; use matched causal alternative fills/costs and report avoided losses versus missed wins without selecting only attractive near-misses. |
| 94 | فجوة محددة | 4; 10; 14 | 27; 40; 51; 74 | Define sequence identity across partial exits/strategies and a user-governed review trigger/release; test many lucky wins cannot increase risk or induce a profit target chase, with legitimate stable success as a control. |
| 95 | مخطط فقط | 10; 14 | 70; 81; 147; 175 | Define minimum independent after-cost symbol evidence, shrinkage and cold-start handling; validate ranking/downweights without overfitting rare lucky symbols or silently allowing weak-symbol live exploration. |
| 96 | جزئي | 3; 4; 5; 12; 13; 19 | 7; 24; 37; 91; 128; 134; 178 | Run versioned deterministic delay/reject/outage/gap/funding shocks plus recovery; measure no duplicates/unprotected positions, bounded reductions and exact ledger/restart consistency. |
| 97 | فجوة محددة | 4; 11 | 4; 27; 66; 108 | Specify what is consumed (realized loss/open risk/reservations), rolling windows, release/clock rules, scope and user-owned ceilings; test all simultaneous limits bind independently at boundaries and survive restart. |
| 98 | جزئي | 4; 5; 10; 11 | 26; 39; 51; 132; 172 | Integrate fresh independent ADD rationale and stricter strategy guards with actual held fills/protection; test winners, losers, inverse families, pending/reserved ADDs and no double spend through execution. |
| 99 | مخطط فقط | 11; 14 | 31; 46; 78; 136 | Bind original causal rationale at entry and specify fresh contradiction/missing-evidence handling; validate prompt review/exit before stop with stale/unknown facts, restart and no hindsight rewriting. |
| 100 | مخطط فقط | 14; 17 | 9; 22; 65; 120; 180 | Generate replayable audit-linked reports with data coverage, failures, drift, exact deployed versions, approved changes and unaccepted debt; prove no success claim conceals failed gates or unsupported evidence. |
| 101 | جزئي | 4; 11 | 31; 50; 83; 109; 116; 122; 143; 145; 153; 176 | Integrate actual next funding schedule, expected adverse cost and still-valid hold edge; test both sides/signs, just-before/equal funding time, stale schedule and valid reduce/close handling. |
| 102 | مخطط فقط | 10; 12; 14; 15 | 2; 8; 70; 104; 118; 129; 143; 146 | Replay genuine extreme positive/negative funding with price/OI/flow context, distinguish persistent trend from crowding and prove no lookahead or automatic reversal assumption. |
| 103 | جزئي | 3; 4; 10; 14 | 2; 11; 44; 70; 81; 138; 162 | Measure executable depth/slip by symbol/hour with incomplete-data confidence, regime and venue/family identity; prove only historical observations available at decision time affect size/admission. |
| 104 | مخطط فقط | 10; 12; 14 | 2; 57; 70; 102 | Validate fresh source-labelled OI change against price/volume, both confirming and contradicting cases, missing/stale polls and clock/interval mismatches; demonstrate causal decisions under honest uncertainty. |
| 105 | مخطط فقط | 10; 11; 12 | 2; 7; 24; 91; 92; 112; 121; 129; 161 | Use genuine time-bounded sampled events with gap/source coverage; test accelerating versus stable flow, stale/censored samples, safe de-risk actions and false recovery bounces. |
| 106 | جزئي | 4; 10; 14 | 125; 179 | Add exact new-listing age boundary controls at Risk gate and versioned maturity/size policy; test missing onboard time, tiny samples, stable mature positives and no age-based bypass of poor liquidity. |
| 107 | مخطط فقط | 10; 12; 14; 15 | 17; 118; 139 | Separate strategy IDs/rules/horizons, net fees/funding outcomes and correlated risk; test that funding receipts cannot conceal directional loss and directional evidence does not qualify a funding strategy. |
| 108 | جزئي | 4; 11 | 4; 19; 57; 61; 77; 97; 126 | Define causal volatility shock policy, aggregate working-budget reduction and ordered open-position reduction; prove high volatility never increases quantity and protective/recovery paths remain safe. |
| 109 | جزئي | 4; 11; 14 | 31; 50; 83; 101; 122; 139; 145; 176 | Reconcile actual paid/received funding and fees across partials, inverse/linear families and holding duration; flag price-positive/net-negative holds and demonstrate safe evidence-based review/reduction. |
| 110 | جزئي | 4; 12; 15 | 12; 53; 63; 149; 177 | Add regime-conditioned/joint adverse correlation stress or explicit near-one scenarios; test a calm-diversified basket whose assets fall together, missing histories and no hedge-credit escape. |
| 111 | جزئي | 4; 5; 10 | 3; 24; 69; 85; 168; 171 | Test abrupt spread widening before send and while pending, stale signal after waiting, partial cancel/fill races and bounded IOC execution, with separate emergency-exit behavior. |
| 112 | مخطط فقط | 11; 14 | 22; 65; 91; 105; 121; 161 | Join wave/source coverage with affected trades/decisions and actual fills, preserve unknown causes, and test immediate review plus deduplicated restart-safe lessons. |
| 113 | فجوة محددة | 4; 10; 14 | 19; 39; 40; 51; 74; 140; 160 | Define user-governed growth-rate units/window, count pending/reserved/newly filled exposure and cross-venue same-coin identity; test rapid small ADDs cannot evade the rate bound and valid reductions never consume an entry allowance. |
| 114 | مخطط فقط | 10; 12; 14; 16 | 6; 35; 48; 76; 154; 158 | Report net outcomes/drawdown/tails and effective sample counts per causal regime; deny narrow favorable-window promotion and test regime transition/UNKNOWN evidence conservatively. |
| 115 | جزئي | 3; 4; 5; 10 | 2; 82; 141; 168 | Replay depth that disappears before arrival, partial fills and censored snapshots; calibrate executable-size bounds with causal real fills and reject unavailable/deceptive-depth certainty. |
| 116 | جزئي | 4; 11 | 50; 83; 101; 109; 153; 176 | Bind hold horizon to genuine current venue schedules and test several rates/events, schedule changes, adverse-rate uncertainty and stale next funding; require sufficient net edge throughout the horizon. |
| 117 | جزئي | 7; 8; 9; 10; 14 | 28; 62; 92; 150 | Define quality/noise denominator and independent signal episodes; prove many repeated weak signals trigger less decision work/exposure while safety/data tasks and rare genuine opportunities remain bounded and available. |
| 118 | مخطط فقط | 12; 14; 15; 16 | 37; 102; 107; 139; 146 | Replay genuine stress periods with both rate signs, venue schedules, price/flow shocks, costs and position-side asymmetry; require out-of-sample survival/net robustness before promotion. |
| 119 | مخطط فقط | 5; 13; 14 | 34; 67; 90; 165; 173; 180 | Prove a quantity-weighted exact net-return decomposition across partial/multi-TP/inverse legs, reliable timestamps and missing execution facts; use controls where good signals have bad fills and bad signals receive lucky fills. |
| 120 | جزئي | 3; 5; 11; 14; 17; 19 | 7; 100 | Run integrated Linux service outage/restart/reconcile/protection/review tests and meaningful continuous acceptance; keep actual instrument sessions separate from crypto24/7 and make daily reports independent of active safety loops. |
| 121 | مخطط فقط | 10; 11; 12; 13; 15 | 65; 91; 105; 112; 161 | Replay first-bounce failures versus sustained independent flow/volume/structure recovery, with no look-ahead and no forced reversal trade. |
| 122 | جزئي | 4; 10; 11; 12 | 50; 101; 109; 143; 176 | Both funding signs and sides; duration changes adverse carry monotonically; stale/missing schedule refuses; HOLD/REDUCE/NO_TRADE reasons audited. |
| 123 | جزئي | 4; 5; 10; 12; 13 | 1; 3; 14; 32; 92 | A positive gross opportunity with negative all-in net edge is refused before submission; positive control survives; no fee/rebate or favorable funding invented. |
| 124 | جزئي | 5; 10; 11 | 64; 89 | Expired context cancels unfilled quantity once; fill-before-cancel is reconciled/protected; restart retains expiry; signal/liquidity invalidation checked before dispatch. |
| 125 | جزئي | 3; 4; 10; 14; 15 | 45; 106 | A listing/index/spec-change fixture invalidates stale context and enters review; new listing is not assigned an invented mature history or automatically resumed. |
| 126 | جزئي | 4; 10; 11; 17 | 57; 108; 152 | Same directional notional at different volatility yields different risk exposure/caps; no hedged-delta cancellation of volatility risk; runtime aggregation verified. |
| 127 | جزئي | 4; 5; 10; 11 | 65; 91; 98 | Repricing fixtures deny unsafe ADD while timely protection and valid reductions still pass; recovery depends on fresh qualified context, not elapsed delay alone. |
| 128 | جزئي | 3; 5; 12; 13; 19 | 37; 54; 71; 96 | Run identical strategy histories with dropped data, disconnections, delayed orders and partial history; no trades on critical gaps, no invented fills, recovery outcome measured. |
| 129 | جزئي | 4; 10; 12; 15 | 12; 63; 102; 110; 159; 177 | Different symbols driven by one crowded factor consume one aggregate budget; crowd signal is source-labelled and cannot be inferred from unavailable liquidation data. |
| 130 | مخطط فقط | 10; 11; 12; 13; 15 | 11; 76; 83 | Verified scheduled/unscheduled event, timestamp/freshness and post-news transition controls; rumor-only evidence never triggers entry; event-edge OOS after costs. |
| 131 | مخطط فقط | 11; 14; 15 | 31; 72; 145; 156 | Without stop/target crossing, an aged stagnant thesis is reviewed using holding costs and remaining edge; productive long trend positive retained. |
| 132 | جزئي | 4; 5; 11; 14 | 69; 90; 144; 175 | Poor first-fill price/latency/reject outcome tightens ADD for that exposure; healthy control remains permitted under caps; reduction/protection cannot be blocked. |
| 133 | جزئي | 4; 10; 14; 16; 17 | 12; 47; 53; 63; 159; 177 | A multi-symbol book with one/two leader-driven returns is identified despite nominal variety; genuinely independent control remains distinct; causal attribution uncertainty visible. |
| 134 | جزئي | 4; 5; 12; 13; 19 | 37; 58; 96; 178 | Adverse correlated shock plus vanishing depth, rejects and disconnect/restart measures time/cost/residual exposure and protected orderly recovery; no fabricated fills. |
| 135 | مخطط فقط | 10; 11; 12; 14; 15 | 17; 35; 72; 154 | Same strategy across persistent and burst regimes validates distinct holding policy OOS; insufficient regime evidence refuses expansion rather than guessing a timer. |
| 136 | مخطط فقط | 10; 14; 15; 16 | 30; 45; 84; 150 | Independent thesis-failure observations lower/freeze only the responsible lineage after sufficient evidence; one normal loss cannot rewrite policy; release uses fresh evidence. |
| 137 | جزئي | 9; 10; 14 | 2; 43; 53; 63; 166 | Duplicate syndicated/source-derived evidence cannot raise effective evidence count or conviction; distinct source/factor control can; Risk veto unchanged. |
| 138 | جزئي | 4; 5; 10 | 26; 44; 81; 103; 168 | Same signal with lower executable relative liquidity cannot receive greater size/aggression; test missing/stale samples, venue-specific depth and safe reduction exemption. |
| 139 | مخطط فقط | 12; 13; 14; 15; 16; 17 | 5; 6; 30; 109; 170 | Two equal gross-return strategies reverse ranking under actual fees/funding; partial fills/time boundaries aggregate exactly; Backtest/Paper/Live remain separate. |
| 140 | جزئي | 4; 14; 16 | 19; 25; 55; 74; 160 | Noise, unexplained drawdown or unstable fills cannot increase any allocation dimension; stable validated control may advance only through promotion gates. |
| 141 | مخطط فقط | 10; 12; 13; 15 | 2; 82; 104; 115; 164 | Strong unsupported price move yields lower/refused conviction; same move with persistent reliable independent volume/flow/depth is a control; spoof SAMPLE remains labelled. |
| 142 | جزئي | 4; 10; 11; 12 | 105; 163 | Several positions near liquidation cause portfolio-level defer/reduce even without individual stop breaches; cross-pool/venue/inverse obligations counted once. |
| 143 | جزئي | 4; 10; 11; 12 | 32; 50; 92; 101; 122; 176 | Mirror long/short and positive/negative funding cases; adverse funding raises required net edge monotonically; favorable funding never removes hard risk or cash reserves. |
| 144 | مخطط فقط | 5; 13; 14 | 24; 69; 85; 90; 119; 132; 175 | Same valid signal stream with worsening execution shifts size/style/activity downward; signal count held constant; favorable execution does not loosen user slippage ceiling. |
| 145 | مخطط فقط | 11; 14; 15 | 31; 72; 109; 131; 156 | A previously winning position now flat after funding/time costs receives a new thesis review; past profits cannot finance wider risk or indefinite time extension. |
| 146 | جزئي | 4; 10; 11; 12 | 65; 96; 101; 118 | Jump across a true venue schedule recomputes costs, invalidates stale entry context and reviews hold; repeated event is idempotent, recovery source fresh. |
| 147 | فجوة محددة | 14; 16; 17 | 4; 95; 133 | Known synthetic multi-symbol equity path reconciles symbol contributions to total drawdown; correlated effects/interaction assigned explicitly; no PnL-target leakage or automatic risk increase. |
| 148 | مخطط فقط | 5; 11 | 89; 169 | Fill/cancel/amend races, unknown outcome and restart preserve one intended exposure; never place a second leg/order before resolving existing state; protection survives. |
| 149 | جزئي | 4; 12; 15; 16 | 37; 53; 110 | Force market/strategy correlations near one, require all-gross adverse budget and promotion failure for fragile diversification; independent control still evaluated OOS. |
| 150 | مخطط فقط | 10; 14; 15; 16 | 30; 45; 84; 136 | Repeated information is not counted as independent observations; exhausted lineage is downweighted; restoration uses fresh post-freeze evidence, not a timer alone. |
| 151 | جزئي | 4; 9; 10; 11 | 16; 26; 29; 57 | One unchanged direction/thesis produces smaller/refused quantity under worse funding/liquidity/correlation; no candidate bypass of Risk or submission without a fresh approval. |
| 152 | جزئي | 4; 10; 11; 14 | 57; 108; 126 | Injected volatility residuals trigger only after defined persistent evidence; separate model-error/regime cases; stop changes require Risk and cannot widen hard risk. |
| 153 | جزئي | 4; 10; 11; 12 | 101; 116; 176 | Uneven venue funding schedules/rate changes and exact endpoint boundaries aggregate without double count; unknown later rates explicitly uncertain, never assumed constant with false certainty. |
| 154 | مخطط فقط | 12; 14; 15; 16 | 6; 35; 47; 114 | Strategy strong only in one narrow regime is flagged and allocation constrained; chronological disjoint regime holdouts and sufficient effective samples prevent lucky promotion. |
| 155 | جزئي | 4; 5; 11; 14; 15 | 18; 87 | After-cost matched policy trials compare full/partial hold, remaining thesis and exact quantity coverage under partial fills; no partial can open/increase risk. |
| 156 | مخطط فقط | 11; 14; 15 | 31; 72; 131; 145; 170 | Holding review compares remaining net edge/capital-time against qualified alternative after switching costs; no churn based on hypothetical future returns. |
| 157 | مخطط فقط | 10; 14; 15 | 45; 84; 136; 150 | Repeated independent failed break/reclaim events reduce affected setup conviction; pivot confirmation is causal; normal-loss cases do not ban a sound structure automatically. |
| 158 | مخطط فقط | 12; 14; 15; 16 | 6; 35; 114; 162 | Pre-registered disjoint weekday/weekend and multiple-regime validation uses effective samples, cost differences and multiplicity control; no favorable subset cherry-picking. |
| 159 | جزئي | 4; 10; 11; 17 | 12; 63; 86; 129; 133; 177 | Rising same-factor exposure triggers alert/defer before PnL loss, counts pending reservations and cross-venue same coin once, and never grants hedge credit merely from opposite side. |
| 160 | جزئي | 4; 14; 16 | 19; 25; 55; 74; 140 | Noise, unexplained drawdown and poor execution each independently veto expansion; evidence-based release preserves every user risk limit and phase lock. |
| 161 | مخطط فقط | 10; 11; 12; 13; 15 | 65; 91; 105; 112; 121 | No entry on first dead-cat bounce; persistent causal confirmation positive, renewed-low negative, source/timestamp integrity and after-cost OOS validation. |
| 162 | فجوة محددة | 12; 14; 15; 16 | 11; 52; 81; 103; 158; 165 | Compare trading and nontrading exposure opportunity sets by UTC/session with latency/availability matched; chronological holdout and multiple-hours selection correction; no hindsight hour mining. |
| 163 | جزئي | 4; 10; 11; 12 | 105; 142 | Several similarly small liquidation buffers plus correlated gap/depth shock cause aggregate defer/reduce; all collateral/venue obligations reconciled; no invented liquidation samples. |
| 164 | مخطط فقط | 10; 12; 13; 15 | 2; 104; 115; 137; 141 | Technical trigger held fixed while independently observed taker/OFI changes side; conviction cannot increase under opposing flow; SAMPLE/proxy/unavailable facts labelled. |
| 165 | مخطط فقط | 12; 13; 14; 15; 16 | 52; 67; 119; 139; 162 | Same thesis outcomes under matched realistic fill windows/costs separate alpha from shortfall luck; net return plus downside robustness must improve out of sample. |
| 166 | مخطط فقط | 10; 12; 13; 15 | 2; 39; 43; 137 | Repeated same event/candle/source does not mature a signal; genuinely distinct causal observations do; signal expires when context changes before maturity. |
| 167 | مخطط فقط | 11; 14; 15; 16 | 18; 52; 87; 155 | Compare realized net exit to causally attainable alternatives with cost/stop survival, separate luck, keep hypothetical PnL separate, require fresh OOS/forward evidence before policy change. |
| 168 | جزئي | 4; 5; 10; 11 | 3; 26; 44; 81; 111; 138; 171 | Identical current spread but unstable recent path cannot be treated as equally executable; size lowers or entry waits; emergency/protective exits cannot be indefinitely blocked by spread limits. |
| 169 | مخطط فقط | 5; 9; 10; 11 | 17; 46; 148 | Opposing plans on one underlying resolve identity/horizon/authority/pending state before order; no accidental hedge or duplicated entry; no relaxation of existing one-coin/aggregate caps. |
| 170 | فجوة محددة | 14; 16; 17 | 4; 72; 139; 156 | Golden partially filled/overlapping exposures integrate capital-time exactly, attribute all funding/fees, compare net result without treating idle time as exposure or rewarding leverage. |
| 171 | جزئي | 3; 4; 10; 11 | 7; 24; 83; 111; 168 | Held depth deteriorates without stop touch: management/protection is prioritized independently of entry scanner; stale data denies ADD, not valid safe reduction. |
| 172 | جزئي | 4; 10; 11; 14 | 33; 39; 51; 98 | An otherwise admissible profitable ADD outside original region is denied without fresh separate rationale; validated new thesis positive; no stale authority reuse or changed-risk bypass. |
| 173 | مخطط فقط | 12; 14; 15; 16 | 38; 49; 73; 93 | NO_TRADE outcomes include both avoided losses and forgone net winners using predeclared windows; never count hypothetical PnL as realized and never promote on selected survivors. |
| 174 | فجوة محددة | 9; 10; 14 | 20; 24; 51; 62; 75; 117 | Correlated decisions in a short causal window trigger a measured temporary new-risk pause; unrelated/protective decisions remain available; calibrated release and audit trail required. |
| 175 | مخطط فقط | 5; 13; 14; 16 | 69; 88; 90; 95; 132; 144 | Comparable own Paper/Live fills with different cost/reject/funding outcomes reduce the responsible symbol/style confidence; never infer live quality from Paper alone or mix book PnL. |
| 176 | جزئي | 4; 10; 11; 12 | 50; 101; 109; 116; 122; 143; 153 | Same path/thesis with longer horizon and more adverse settlements cannot become cheaper or require less edge; actual schedules and uncertain future rates explicit. |
| 177 | جزئي | 4; 10; 14; 16 | 12; 47; 53; 63; 110; 129; 133; 159 | Synthetic same-factor different-symbol portfolios reveal concentration; missing/unreliable macro facts labelled unavailable, no fabricated dollar-liquidity series; allocations retain all gross limits. |
| 178 | جزئي | 4; 5; 12; 13; 15 | 37; 91; 96; 134 | Gap through stop fills at first genuinely executable price with latency/depth/cost/partial/reject assumptions; tests preserve liquidation/protection safety and no ideal stop-price guarantee. |
| 179 | جزئي | 4; 10; 14; 15; 16 | 16; 21; 29; 55; 74 | Few correlated observations give insufficient data/conservative size, not high quality; independent effective sample and validated uncertainty needed before expansion. |
| 180 | مخطط فقط | 5; 10; 14; 15; 16 | 10; 25; 34; 60; 80; 119 | Inject one bottleneck at a time with signal quality constant; identify the actual cause and verify targeted remedy, no extra signals or expanded risk as a substitute; revalidate net benefit. |


## 2026-10-21 — Verified complexity, operating-risk and economic-remedy amendment

طلب المستخدم فحص قائمة العيوب والإصلاحات وتطبيق الصحيح على المبني وما سيُبنى،
ثم أكد: «احنا مانبي شي على ويندوز الا التطوير فقط كل شي على لينكس».
هذه متابعة للمتطلبات السابقة في الملف نفسه، وليست مسارًا أو نظام صلاحيات جديدًا.
كل بند إصلاح في الأقسام الأربعة محفوظ أدناه؛ يتشارك المكرر آلية واحدة وشروط قبول
محددة. لا يعني تسجيل الإصلاح أن الخدمات المستقبلية صارت منفذة.

### Corrections that govern all25 remedies

- Product services, persistent state, dashboard, scheduling, protection and execution
  run on Linux on the CCR2116. Windows is development only. Developer Git/sync and
  assistant coordination are not dependencies of live trading. Test loss of the laptop
  separately from loss of the router, exchange connectivity and required runtime data.
  A stopped router cannot run a local emergency action: confirmed exchange-side
  protection, external outage notification and tested reconciliation/recovery matter.
- Actual legacy WindowsVault and its composition roots still exist in
  src/trader/admin/vault/windows.py, src/trader/admin/vault/__main__.py and
  src/trader/admin/ctl/entry.py. Their replacement belongs to the existing safe-box/P5
  and Linux L6/L7 work. They are an explicit migration blocker, not an approved Windows
  product. Do not ship a Windows fallback or substitute an in-memory production vault.
- AI/GOVERN does not own or loosen human hard limits. Existing actual loader restrictions
  remain. Adaptive policy can tighten within approved limits; consensus, winning runs
  and a high confidence score never bypass the deterministic Risk Engine.
- L1/L2/L3 and added second-factor gates were voided by RULES-PRECEDENCE. The external
  advice does not reinstate them or add another manual GO LIVE approval. Preserve the
  user's one audited GO LIVE press, displayed facts, approved bounded automatic ladder,
  existing development gates and actual exchange-protection requirements.
- A rejection count or inactivity is not proof of a bad filter. Never impose a minimum
  trade quota or loosen mandatory data/risk/protection rules to obtain samples. Compare
  missed winners AND avoided losses over the same predeclared available universe, with
  queue/nonfill/partial-fill/cost assumptions, trial history and chronological held-out
  evaluation. Hypothetical fills and profits remain labeled simulations.
- Accounting separates net trading PnL from fully loaded operating profit. Actual fill
  prices already embody execution effects: implementation shortfall is a separately
  explained attribution, not a second subtraction of the same spread/slippage. Funding
  is signed paid/received; fees/rebates, subscriptions, compute and conversion/allocation
  policies are explicit. Unobserved charges/quota remain unavailable, not zero.
- A daily health report complements continuous/event-driven safety. Critical unknown
  data, order or protection state blocks risk increases; urgent protective reductions
  and reconciliation retain their independent paths. Report cadence cannot delay them.
- Preserve M49: continuous monitoring, after-trade autopsy, periodic pattern analysis,
  daily report, weekly strategy review and monthly deep evaluation. The supplied2–4week,
 90-day and quarterly suggestions are development/business review horizons, not guessed
  trading limits or proof of edge. Ninety days and a calendar quarter are different.
- New layers need a necessary product obligation, demonstrated failure or measured
  economic/resilience benefit. Use the smallest end-to-end slice and existing contracts;
  reuse completed checks when inputs/scope still match. A safety unit test need not prove
  a market hypothesis; an economic strategy needs independent market evidence. Keep the
  engineering verification and economic scorecards separate, with unfavorable results.
- Do not force every loss into one cause. Retain supported primary/secondary/unknown
  explanations, confidence and evidence; measured funding/fees/shortfall do not prove
  the signal or model caused the remainder. Disabling a failing strategy can be fast;
  enabling/re-enabling or expanding it still needs the original validated policy.

### Every supplied remedy and its existing owner

The scope of these rows is corrective implementation work, not feature acceptance.
The20 deduplicated mechanisms,52 explicit current/historical source references,31 source-file pins and124 related
original requirement IDs are retained in the existing shared cache at
.cache/p4-impl/R11/resume-20261019/user-risk-complexity-current-audit-v1/.
The25 exact remedy aliases are mapped by remedy-alias-mapping-v2.json; its D01–D20
mechanism IDs are a separate namespace from the user's D11–D16 remedy rows.
No original179 requirement is deleted or re-counted complete by this follow-up.

| Remedy | Checked repair and acceptance boundary | Existing owning work |
| --- | --- | --- |
| A1 — تعقيد البناء | Keep current bounded guard slice; actual minimal Portfolio defect is repaired. Require a necessary product obligation, demonstrated failure or measured economic/resilience benefit; use the smallest adequate contract. | Current claimed R11 slice; later each owning phase |
| A2 — البيئة والصحة والطوارئ | Windows is development ONLY; Linux product owns health/state/emergency. Test laptop/sync absence separately from real exchange outage, preserving protection. | Linux deployment/P5 Exec-Guard-Recon; development sync separately |
| A3 — الوصول المبكر للقيمة | Deliver a usable narrow read-side/status/scorecard with explicit unavailable fields and debt, not claim end-to-end trading or add analysis scaffolding indefinitely. | P17 reporting plus existing component checkpoints; P14 Learn future |
| B1 — الربحية ومعايير الاستمرار | Separate technical pass from net risk-adjusted evidence. Predeclare benchmark/uncertainty and business review/stop criteria; no guarantee, forced trade floor or invented PnL threshold. | P12/13 validation, P16 Promo, P17 reporting |
| B2 — GO LIVE والأوامر المعلقة | Reject advice resurrecting L1/L2 or second confirmation. Preserve ONE audited GO LIVE press and displayed facts. Local entry TTL does not imply exchange GTD cancellation; cancel owned entry IDs, reconcile fills and protect before release. | P5 order lifecycle+P20 Linux+existing human authority |
| B3 — فئات الأعطال وإجراءاتها | For concrete failure map actual detector, stale/unknown state, deterministic safe action and operator escalation; demonstrate one vertical scenario rather than a second abstract failure taxonomy. | P5 Guard/Recon, P17 operational view, P20 recovery |
| B4 — تدهور مزودي AI | Use current pure version/fallback/weights with real provider execution, honest incompatible/unavailable state and mandatory-role NO_DECISION; preserve deterministic Risk. | P6/7 provider runtime, P9 routing, P11 decision |
| B5 — ضغط السوق والتذبذب | Reuse actual correlation/CVaR/volatility caps, finish reconciled exposure+working/pending inputs, and stress gaps/depth/funding. Missing macro facts stay unavailable; no new factor-data assumption. | P4 current math/input integration; P12 stress validation |
| B6 — الصحة التقنية مقابل الجدوى | Report tool/test success separately from strategy net evidence. Evaluate all rejected and accepted opportunities under matched availability/costs without dropping hard safety filters. | P12/13 honest model, P14 counterfactuals, P16 promotion |
| C1 — التمويل والانزلاق وطول الاحتفاظ | Attribute paid fees/funding/slippage and capital-time to real fills; review continuation against horizon/net edge and protect existing position while reducing safely. Do not impose a universal time exit without validated policy. | P5 actual ledger/position manager; P11 management; P14 attribution |
| C2 — سرعة التعطيل والتكيف | Fast disable must work without AI; promote only validated after-cost/drawdown improvement through existing stages. Shadow is no-money comparison in PAPER, not a new execution book. | P5 emergency and P12-16 validation/promotion |
| C3 — جودة Evidence Pack | Finish genuine original-source context and freshness/authentication; preserve unavailable mandatory facts, independent samples, horizon and calibration. Typed critique text does not prove semantic quality. | P3 actual source quality, current R11 custody, P10/11 semantic evidence |
| C4 — تكلفة AI والتشغيل | Report actual model calls/latency/quota/spend separately from trading fees/net PnL, then total operating economics. Subscription headroom is not reliably readable; no paid API route or guessed quota. Safety work keeps priority. | P6/7 runtime Budget, P17 report, P14 attribution |
| C5 — الإفراط في الرفض | Keep pre-outcome candidate/blocker and label both avoided losses and forgone net winners, unknown/unfilled included. Expose costs/coverage and held-out bias-aware results, never simulated realized profit. | P14 rejected-decision ledger plus P17 dashboard |
| C6 — التركيز العاملي | Demonstrate same-factor different-symbol/venue exposures with missing-rho conservative credit, adverse gaps and pending limits. Distinct cluster count/open-loss policies remain separately governed gaps. | P4 aggregate input/math; P12 stress |
| C7 — جودة التنفيذ | Use causal decision/arrival/fill prices and real depth/partials/rejects; cancel only owned entry IDs, protect filled quantity and preserve UNKNOWN reservation. Diagnose execution separately from bad thesis. | P5 execution lifecycle+Recon, P14 attribution |
| C8 — الثقة بعد النجاح وتخفيف الحدود | Raw confidence/recent PnL cannot raise hard limits. Existing sizing brakes stay downward; new increase/slew policy needs explicit evidence/settings and implementation acceptance in its existing owning phase, not a new guessed growth constant. | Existing user hard limits; P4 adaptive sizing; P16 validated promotion |
| C9 — تشخيص الخسارة | Use actual fill/evidence-linked primary+secondary+unknown causes with uncertainty; top5 is a display selection, not five mandatory causes or forced single label. No normal-loss blame or one-trade live-policy rewrite. | P14 autopsy, P17 report |
| C10 — مراجعة الاستمرار دون ربح | Use explicit review windows/net benchmarks and evidence to continue, simplify, retire or stop new risk. Do not promise eventual profitability, force trades, keep adding features indefinitely or alter hard limits to make metrics pass. | P17 scorecard/business review, P12-16 validation/promotion |
| D11 — الكمال المؤجل | Produce a bounded real Linux-operable slice with visible health/recovery and limitations; no falsely accepted full trading service, no parallel authority contracts or indefinite architecture-only loop. | Current claimed R11 slice then P5/P17/P20 dependency order |
| D12 — بطاقة القياس المبكرة | First scorecard can be read-only: accepted tests versus runtime, source coverage, hypothetical/real separate, net performance/costs and current debt. No synthetic fills/strategy edge or cross-book pooled balances. | P17 reporting over actual P12/13/14 evidence |
| D13 — تعليمات المشغّل | One concise operational view: what may run, what blocks increases, ownership of stop/reduce/cancel, unknown positions, escalation/recovery and preserved protection. Not a new permission layer or second GO LIVE approval. | Existing P17 portal+P5 safety/reconciliation+P20 Linux |
| D14 — حسم الأدوار وحفظ الاعتراض | Reuse finite Portfolio-retention repair. Keep advisory debate distinct from deterministic Risk; no valid RiskEngine veto can be outweighed. Current C22 not silently expanded; later semantic opposition/alternative remains explicit debt. | Existing pure discussion fixed now; later P9/11 agent integration |
| D15 — تكلفة الفرصة والبديل الأبسط | Predeclare baseline(s), capital/time/risk/cost/horizon and compare net outcomes over requested quarterly window, not hindsight-best survivor or raw gross return. Baseline comparison grants no new spot/trading scope or guaranteed return. | P12-16 validation and P17 economic reporting |
| D16 — التعلم من السوق مقابل التوثيق | A plan/schema/test pass is not a market hypothesis result. Freeze falsifiable hypothesis and causal cost/fill assumptions, run no-money validated experiment and retain unfavorable results before changing live behavior. | P12/13 actual historical/PAPER experiments; P14-16 evidence/version/promotion |

The visible priority extract supplies3–12: health; loss/refusal attribution;
funding/slippage/holding; factor concentration; provider drift; fast disable; shadow;
weekly scorecard; AI cost budget;90-day business review. Its absent1/2 are not invented;
the full25 remedies above remain covered. Apply these priorities within phase
prerequisites, without postponing an actual safety defect or duplicating a mechanism.

### Concrete existing repair and honest remaining work

The actual discussion outcome omitted valid PORTFOLIO advice from votes/audit.
The minimal repair retains every eligible same-pack/symbol advisor using the existing
counting and canonical ordering, with no new record, role, gate or authority layer.
Original-source regression:4 real failures. Repaired component:249 development tests
on Windows and249 on the locked Linux/Python3.14.8 image; Ruff/format/strict typing on
both changed files pass. Raw RED and results are retained under
.cache/p4-impl/user-advice-20261021/. Full current-tree run0002 at55cd8ce3 is RED:
23451 pass in each leg, with an additional leg-A fake-server thread teardown error.
The original3collect/5failed/115skipped/6mypy debt remains unchanged. An isolated retry
of that original transport test passes; it does not erase RED. The concrete test-server
shutdown race is being repaired in two existing test-only paths before the next gate.

Quorum still requires FINAL+RISK+one BULL/BEAR under existing C22. PORTFOLIO cannot fill
that missing side seat or grant/relieve a Risk veto; invalid/foreign/refused/abstaining
answers remain excluded. This fixes the lost-vote component, not full semantic critique,
independent opposition, alternative decisions, provider runtime or calibrated edge.
Other rows stay partial/planned with the concrete acceptance cases above.

Immediate sequence: finish this finite repair's current-tree Linux gate; review the
existing unadopted R11 guard candidates for necessary scope and duplicated code before
adoption; finish R11 source/reconciliation prerequisites. Then P5 supplies actual owned
order dispatch, partial-fill protection, entry cancel/reconcile and verified recovery.
Provider, learning/Lab/promotion and reporting changes remain in their existing phases.
The guard draft, a requirements table and a successful pure test do not make them live.

For pending orders, local reservation expiry is not venue cancellation. Binance's
current GTD requires a time more than600seconds ahead and warns of delayed auto-cancel
in extreme conditions. Use venue-specific supported behavior, track requested versus
confirmed cancellation and late fills, and cancel only owned expired entries; a blanket
cancel-all can remove valid protection. Reconcile before releasing financial exposure.
Do not assume a uniform atomic attached-stop primitive across the four exchanges.

Early usable scorecards must disclose data coverage, current protection/unknown state,
accepted/rejected candidates with reasons, actual fill quality, signed costs, separate
Backtest/PAPER/LIVE results, after-cost expectancy/drawdown/recovery uncertainty and
operating spend. Missing runtime observations must be marked unavailable. Compare with
simple reproducible same-data/same-cost/no-trade baselines at comparable capital/time
and risk; do not choose the hindsight-best benchmark or promise a monthly return.

The short operator view should state current mode, what blocks new risk, whether
protection/reconciliation is healthy, which safe stop/reduce/cancel actions are available
and what action is actually needed from the user. Preserve existing automatic-resume
versus human-required-stop decisions in readme-answers; this adds no recurring approval.

### Primary-source verification

[CFTC's risk advisory](https://www.cftc.gov/LearnAndProtect/AdvisoriesAndArticles/understand_risks_of_virtual_currency.html)
supports the leverage/no-guaranteed-return correction. Engineering practice on testing,
monitoring and quick disabling is consistent with
[FINRA15-09](https://www.finra.org/rules-guidance/notices/15-09), cited as engineering
reference rather than an assertion of US regulatory applicability to this project.
Deployment-context AI monitoring and deactivation are supported by
[NIST AI RMF](https://airc.nist.gov/airmf-resources/airmf/5-sec-core/).
Selection risk from repeated backtests is explained in the original
[Bailey et al. paper](https://www.davidhbailey.com/dhbpapers/backtest-prob.pdf).
Pending-order constraints were checked against
[Binance's current trade API](https://developers.binance.com/en/docs/catalog/core-trading-derivatives-trading-usd-s-m-futures/api/rest-api/trade).
These sources support risk reduction and honest validation; none proves this system
has profitable edge or that a particular threshold/cadence is optimal.


## 2026-10-21 — Compounding risks and real-money-first clarification

المستخدم أضاف البنود الاثني عشر عن المركّب، ثم أكد: «انسى موضوع الفلوس الحقيقيه
قرارنا من البدايه go live بفلوس حقيقيه لكن البتقي عليه الكلام».
GO LIVE بمال حقيقي من البداية قرار مقصود؛ وصفه في الرد السابق بأنه غير مطابق
للقرارات كان خطأ. يستمر إصلاح بقية المخاطر على المبني وما سيُبنى في المسار نفسه.

No new paper waiting period, mandatory small-capital pilot, second factor or extra
manual launch approval is introduced. The existing one audited GO LIVE press, build
completion/tests, displayed facts, human hard limits, bounded preauthorized automatic
allocation policy and exchange-protection requirements remain under the established
precedence. This clarification does not silently rewrite the existing allocation policy
or authorize placing an order now. The existing small-account full-available-balance exception remains; this is the capital base under all risk limits, not an instruction to commit all equity to one position. Internal test modes and parallel shadow comparisons
remain engineering tools; they are not a new paid or time-based launch prerequisite.

### Twelve supplied risks, one existing implementation path

These are additional acceptance cases for the existing179 requirements and the25
remedy aliases above. They do not add another architecture, scoreboard or permissions
system. Existing partial/planned status remains unless an actual component is accepted.

| User item | Corrected response and measurable acceptance | Existing owning work |
| --- | --- | --- |
| Cmp1 — no proven compounded edge | Technical correctness cannot establish durable net growth. Keep chronological out-of-sample and distinct LIVE evidence, effective independent sample/uncertainty, trial history and same-cost benchmarks; negative or insufficient evidence stays visible. | P12/13 validation, P14 learning, P16 promotion, P17 reporting |
| Cmp2 — deep drawdown | Finish reconciled aggregate/current/pending exposure and deterministic limits, gap/liquidation/depth/funding stress and recovery tests. Report drawdown, time underwater and loss tails; a stop or configured limit is not a guaranteed maximum fill loss. | P4 limits, P5 execution/recovery, P12 stress, P17 reporting |
| Cmp3 — first real capital | First GO LIVE uses real money by the user's explicit choice. Do not turn this critique into a mandatory paper interval, new pilot allocation or second factor. Preserve existing authorization/allocation policy and verify owned entry/partial-fill protection, cancellation and reconciliation; disclose any unproven venue behavior. | Existing user decisions; P5 protection; P20 launch |
| Cmp4 — decaying edge | Disable a failing strategy promptly using the existing deterministic policy; disabling does not depend on a ready replacement. A challenger can stay in shadow until validated; NO_TRADE is valid while none qualifies, with protection maintained. | P5 stop path, P12-16 validation/learning/promotion |
| Cmp5 — all costs | Separate net trading PnL from fully loaded operating economics, with signed actual funding, fees/rebates and allocated AI/compute costs. Preserve realistic execution costs without double subtraction. Missed hypothetical gains are counterfactual evidence, not booked losses. | P5 ledger, P12/13 models, P14 attribution, P17 report |
| Cmp6 — concentrated factors | Aggregate the same underlying bet across symbols and venues, gross as well as net exposure, pending orders and stressed co-movement. Missing/unstable factor evidence cannot be reported as diversification; correlation alone does not replace exposure limits. | P4 portfolio inputs/limits, P5 recon, P12 stress |
| Cmp7 — protective paralysis | Compare accepted/rejected candidates under the same predeclared information, execution and cost assumptions, including avoided losses and nonfills. Review soft thresholds only with held-out evidence. No trade quota or hard-safety relaxation to create growth or a sample. | P11 decisions, P12/13 validation, P14 counterfactuals, P16 promotion |
| Cmp8 — capacity at larger equity | Small-size edge and larger-size capacity are separate claims. Test proposed order size against contemporaneous depth, participation, impact, fill/latency/partial/cancel behavior and liquidation stress, then compare net results at each supported size. Increasing equity alone cannot force proportional order growth. Report capacity as unknown beyond observed/model-validated support; do not extrapolate fixed bps to a million. | P4 liquidity caps, P5 execution, P12 size stress, P16 allocation |
| Cmp9 — years of operation | Demonstrate Linux-only health/recovery, durable owned order/position reconciliation, key/provider/API failure handling and restoration; distinguish laptop loss from router/venue outage. Exchange-side protection and external outage notification cover cases a stopped router cannot act on. Long runtime cannot prove absence of rare failures. | P5 persistence/recon, P6/7 providers, P17 health, P20 recovery |
| Cmp10 — human decisions | Reuse versioned, audited human limits, existing freeze/stop/resume rules and evidence for changes. Winning streaks cannot authorize AI to loosen human limits; poor outcomes require diagnosis, not an automatic conclusion that the strategy is dead or sound. No extra recurring human launch step. | Existing human authority; P4 limits, P14 learning, P17 controls |
| Cmp11 — the million | The million is a display/ambition benchmark, not an obligation, return promise or deadline. Funding, withdrawals and a goal display do not count as strategy profit or evidence of compounding. | P17 presentation and P12/16 economic evidence |
| Cmp12 — economically slow technical success | Evaluate realized net growth, drawdown/capital-time and fully loaded costs against predeclared comparable simple/no-trade benchmarks and the operator's explicit business constraints. Continuation/reduction/redesign decisions use actual evidence; no invented minimum return, maximum waiting time or forced trade count. | P12/13 validation, P16 review, P17 economic scorecard |

Capacity is already adopted in readme-answers (the strategy edge-versus-cost capacity estimate). Current risk_evaluate.py has fresh volume/depth and supplied linear-impact caps; those operands are not a measured size/regime capacity curve. Finish that existing requirement instead of adding a second capacity mechanism.

### Compounding belongs in the same economic scorecard

Keep trade expectancy, realized net equity growth and fully loaded economic profit
separate. Cash-flow-adjusted period returns may be chained as product(1+r_t)-1;
external funding/withdrawals are not trading return. State the time basis, valuation,
fee/funding/operating-cost allocation and data gaps. Geometric growth requires valid
positive wealth factors; ruin or nonpositive wealth is terminal/undefined for logarithmic
growth, not an invitation to continue a fabricated growth curve. Do not annualize a
short or unrepresentative sample as a promise or infer multi-year edge from a test gate.

Arithmetic illustrations, not forecasts: +20% then -20% leaves -4%; a20% drawdown needs
25% recovery, a50% drawdown needs100%, and an80% drawdown needs400% (d/(1-d)). This
explains why positive average returns alone do not establish positive compound growth.
Capacity evidence must retain size, regime and liquidity conditions; balances such as
5,000,200,000 or1,000,000 are examples, not adopted thresholds. Continue the existing
M49 reviews and bounded automatic allocation policy; this adds no arbitrary waiting gate.

Primary evidence complements the sources above: [SEC Investor.gov's fee bulletin](https://www.investor.gov/introduction-investing/general-resources/news-alerts/alerts-bulletins/investor-bulletins/updated)
explains how ongoing costs reduce capital available to compound. The original
[Almgren–Chriss liquidation research](https://www.smallake.kr/wp-content/uploads/2016/03/optliq.pdf)
models the tradeoff between impact, execution urgency and risk under explicit assumptions;
it supports treating capacity separately, not a universal formula for crypto fills.
Neither source validates this system's edge, a particular capital size or a future return.


### 2026-10-21 — Condensed follow-up and mandatory e-mail

The user's latest twelve-topic list reuses the existing remedies, with no new architecture:
1→Cmp1/Cmp11;2→Cmp2; the unnumbered no-2FA/resting-entry/off-device-alert sentence→B2/A2/B3/Cmp3/Cmp9;
4→Cmp2/Cmp3/C7;5→Cmp5/C1/C4;6→Cmp4/C2;7→Cmp6/C6;8→Cmp8;
9→Cmp7/C5/Cmp12;10→Cmp9/A2;11→Cmp10/C8/D13;12→Cmp11/Cmp12.
The unnumbered sentence is not silently assigned a missing number. Original Cmp12
business viability remains; no guarantee, trade quota, arbitrary return target or new
launch gate follows from this restatement.

The user explicitly reaffirmed: «ايوه تنبيهات ايميل لابد منها». E-MAIL is mandatory
in the completed Linux product and supersedes the earlier Telegram proposal and
RD-Q-44 PC-only restriction. Current source has no SMTP/Telegram notification sender;
safe-box egress allowance and deferred heartbeat/configuration keys are foundations,
not delivery. Existing three notification-key source strings and SECURITY's old PC-only
wording are stale provenance; correct them without turning on an unconfigured channel,
changing key schemas/defaults, adding another consent gate or claiming a sender exists.
The existing P17/safe-box path must verify configured critical notices, visible failure,
bounded retry and independent off-router outage detection. Queued/provider-accepted/
delivery-confirmed or unknown states stay distinct; never claim guaranteed inbox arrival.
Email is not an external tamper-proof audit anchor. No secret enters a notification.
Do not wait for e-mail success before urgent protective action. This audit sends no mail
and creates no external account; actual setup/delivery remains explicit unfinished work.


### Later 2026-10-21 — Residual items16–38 and measured comparison

The user supplied only16–38 in this follow-up. Preserve those23 references without
inventing1–15 or declaring the shared original179 requirements complete. They reuse:
16→Cmp2/B2/C7;17→Cmp3/B2/C7;18→Cmp10/C8;19→Cmp5/C1/C7;
20→Cmp6/B5/C6;21→Cmp4/C2;22→Cmp1/C3;23→A1/D11/D16;
24→B4/C4/Cmp9;25→A2/B3/Cmp9;26→Cmp1/B1/B6/D16;
27→Cmp1/Cmp11/Cmp12/B1;28→Cmp2/B5/C6;29→Cmp5/C4;
30→Cmp12/C10/D15;31→Cmp8/C7/B5;32→Cmp7/C5/B6;
33→Cmp10/C8/D13;34→Cmp11;35→A3/D11/A1;
36→D12/B1/B6/Cmp1/Cmp12;37→D16/A1/A3;38→A1/A2/D11/D13/D16.
The same phase owners and acceptance boundaries above apply; exact original requirement
references and source pins are in latest-residual16-38-alias-review-v2.json in the existing
user-advice cache. A requirements mapping is not proof that the runtime feature exists.

Item18 does not prohibit delegated learning. Within human ceilings, the bot may
AUTOMATICALLY adjust its working limits and rule parameters through the already
approved measured evidence, validation, small steps/cooldowns, rollback, audit and user
freeze policy. A proposed number alone never activates a change. Human-only
risk.limits/promo ownership and actual AI/SYSTEM loader refusals stay intact; no new
human confirmation is required for each permitted adjustment. The prior cache D18
"tighten only" shorthand describes hard-ceiling authority and current downward brakes;
it must not override the user's later delegated working-policy amendments.

Items17 and25 retain explicit unknown/protection-confirmation intervals, late/partial
fills, exchange-side protection and independently verified off-router e-mail/outage
notification. A local stop, a queue entry or a delivery promise cannot substitute for
observed state. Items35–38 use existing narrow operational deliverables, separate
engineering/economic scorecards, one clear next step and honest unfinished gates;
no added layer or compulsory trading activity follows from their restatement.

The user's Freqtrade/Hummingbot comparison is a set of hypotheses to measure, not an
accepted claim that this project is smarter. Official [Freqtrade backtesting](https://www.freqtrade.io/en/stable/backtesting/)
and [Hyperopt](https://www.freqtrade.io/en/stable/hyperopt/) document reusable research
capabilities, while its [lookahead analysis](https://www.freqtrade.io/en/stable/lookahead-analysis/)
helps detect one class of research leakage. Official [Hummingbot strategies](https://hummingbot.org/strategies/)
and [connectors](https://hummingbot.org/connectors/) document reusable strategy/execution
components and venue connections. Their scope is broader than one slogan; neither
those features nor our additional roles prove superior reliability, net profit or edge.

Existing P12–17 work should reuse reproducible experiment/search history and compare
matched available data, fill/cost assumptions, capital/risk, out-of-sample results and
time/cost to obtain evidence. P5 should verify owned order/partial-fill/cancel/protection/
restart behavior against explicit invariants. Evaluate suitable mature tools before
rebuilding a component, including integration/maintenance costs and license compatibility;
this is not an installation, code-copy, new dependency or framework replacement decision.
Stop counts, brain counts, document volume and technical GREEN are not superiority metrics.


### 2026-10-21 — Verified implementation checkpoint after the risk audit

The 25 remedies, 12 compounding topics and residual items16–38 above are mapped
to the existing requirements. Their mapping is not implementation acceptance. The
original 179-item assessment remains a historical assessment; this checkpoint does
not recalculate it or close all requirements.

The changes now present in source are bounded:

- Ensemble outcomes retain eligible Portfolio advice in the discussion record,
  without changing decision quorum, veto authority or trade action.
- The native offline PAPER/SIM initial guard profile is attached to its original
  owned account and configuration. It checks source identity and currentness,
  retains the original human ceilings and validates the existing numeric/tolerance
  representation. It does not supply LIVE admission or the complete 18P policy.
- Notification provenance in the registry, committed defaults example and SECURITY
  now reflects mandatory e-mail. Defaults and their values stay unchanged until
  configuration exists. This corrects the stale provenance noted above; it does
  not implement a sender, confirm delivery or detect a dead router externally.
- The transport test server now joins the acceptor before collecting workers for
  shutdown. Its regression demonstrates the former late-worker race. This fixes
  the test infrastructure, without claiming a production execution improvement.
- The existing safe-box manifest now contains the four approved changed FILE
  hashes. No invariant, PIN, dependency lock or risk limit was altered.

The authoritative full Linux gate USER-RISK-DISSENT/run-0008 at revision
72cd73388b5e62567d435903a814b14b41c4ad87 is GREEN against the unchanged known-debt
ledger: each leg has 23,583 passed, five known failures, three known collection
errors and 115 known skips. Mypy has six known diagnostics in four ledger entries;
other tool steps pass. There are no new findings or deselected tests. All 948
tracked files match the actual prelaunch freeze after the gate. The prior RED
run-0006 and its evidence remain intact; the two derived-asset repairs also passed
the focused 105-test Linux selection, including both original fixed seeds.

GREEN here establishes the tested revision against that ledger. It does not mean
all tests pass, Linux migration is complete, R11 is complete, ENTRY/LIVE is ready,
all remedies are implemented, or economic edge has been demonstrated. The current
guard is an offline component, not a newly required PAPER waiting stage before
the user-authorized first real-money GO LIVE.

Remaining work includes native Stage A acquisition and complete R11 integration,
the effective 18P policy, genuine fee evidence, durable owned order/protection
reconciliation, the Linux vault/entry migration, configured e-mail and independent
off-router outage detection, and the economic/capacity/provider measures mapped
above. A genuine MarketHub-only sibling guard currentness/publication control is
still untested; broader thread/ABA/signing and durability claims remain open.
The cached Stage A proposal is a recommended next implementation slice, not code
already adopted and not a second configuration DTO.

For future changes to wire files or configuration source metadata, include the
existing frozen-manifest and generated-defaults checks in the focused selection
before launching a long full gate. This reuses existing checks and adds no gate
framework. Current test evidence and exact publication records live in the
existing R11/user-advice cache and HANDOFF.


## 2026-10-22 — Practical evidence, roles, learning and calibration follow-up

This continues the existing179 requirements and phase owners; no group is re-counted complete. The latest user request adds the following explicit acceptance cases and priorities. Current source/plan distinctions below include the bounded R11 components accepted through main95036 and the same-task continuation at10e9b9ed. Cache candidates do not establish runtime acceptance.

| Requested work | Existing owner and current evidence | Required completion evidence |
| --- | --- | --- |
| Grounded, role-relevant Evidence Pack; better flow/funding/OI/news/macro features with less noise | Existing B2/B8, market intelligence and requirements1–3/14/71/128. Current sealed pack has price/book/mark/funding/session/quality/bars/statistics/regime; OI/order flow/news/macro are not current pack fields. B2 already validates citations/echoed pack/symbols/prices. The native quality producer and canonical grounding/context are adopted bounded components; UTC-dependent source routing and the actual B8 application pipeline remain incomplete. | Real acquisition with provenance, units, as-of times and missing/stale/source rules; no future information; material observed numbers linked to visible sections. Derived recommendations must identify their derivation/assumptions, rather than fabricate observations. Role-specific views keep shared market facts consistent. Exact role-visible bytes including SelfReview/sections/context must be recorded separately from common market pack SHA. |
| Stronger independent Risk opinion, focused Bull/Bear disagreements, concrete self-critique, FINAL explanation of entry over NO_TRADE | Existing B4/B8/B9 and requirements1/14–16/75. Output schemas already contain rationale, objections, citation fields, dissent and self_critique. Role-card candidate revision3 is independently reviewed prose only. | Runtime supplies actual prior-round answers and retains material disagreement; a first-round analyst cannot invent an unseen peer opinion. ENTER rationale presents the strongest legitimate NO_TRADE case and why supported entry is preferable. NO_TRADE explains the failed evidence/feasibility requirement without invented plans or missed profit. Structured checks and independent Risk remain authoritative; nonempty prose is not proof of semantic quality. |
| Anti-FOMO/revenge/win-run bias; mandatory assumptions/risks; consistent output style and paired prompt comparison | Existing B8/B9, user-owned charter and requirements1/8/27/40. Six role cards plus common instructions prepared; same-data evaluation contract prepared, no benchmark performed. | Compare declared variants on identical eligible as-of inputs and fixed model/context/cost assumptions. Keep all malformed/late/unavailable/ABSTAIN/NO_TRADE outcomes. Time-separated labels/tuning/evaluation and proper forecast/net-cost metrics; no cherry-picked wins, synthetic-profit claim or changing charter authority. Account for remembered later events in retrospective model replay. |
| Every completed trade reviewed, including winners; specific lessons retrieved for similar situations; prevent recurrence through validated controls | Existing C1/LE4/LE11/LE13, requirements5/13/22/34/38/48–49/73. SelfReview.lessons fields exist, but actual AutopsyRunner/MemoryBook/lesson validation/retrieval and activation owners are absent. | Original decision/execution/outcome lineage; distinguish data/entry/exit/execution errors and luck. Validate lessons with representative evidence and expiry/contradictions; retrieve relevant lessons without injecting untrusted instructions. Add deterministic control for an identified defect and a meaningful regression. No promise that a stochastic market error can never recur, and no automatic LIVE rule from a prose lesson. |
| STRONG-qualified FINAL and RISK, lighter screening, provider diversity, measured task routing | Existing B5/B7/B8/B13–15 and requirement23. Current catalog has provider/plan/family restrictions and local-role rules, but no implemented STRONG quality profile. Fake transport candidate supports all8 IDs hypothetically, with no current readiness claim. | Explicit versioned per-role capability qualification from measured evidence/configuration, not provider prestige. Maintain independent roles, mandatory quorum/diversity and plan/entitlement restrictions. Unavailable strong-qualified roles stay unavailable; never silently downgrade FINAL/RISK or invent READY. No subscription, paid API or real model action is performed by this request alone. |
| Calibrate reported confidence against resolved outcomes and similar conditions; reject misleading high-confidence risk increases | Existing B3/brain_scoring, LE0–4 and requirements1/14/16/29/179. Power calibration, Brier/logloss/ECE and correlation-adjusted sample support exist as pure kernels; trusted ScoreBook/recorder/map activation do not. | Join original model/CLI/role/target/horizon cohort records to labels actually available at decision time, using an explicit proven clock relation. Reuse current support/gain/prior/identity rules and report uncertainty. A raw model number is not a calibrated probability; insufficient data stays insufficient. Any rejection/downweighting is a separately validated policy within human limits, not an invented threshold or a bad-win-rate shortcut. Forecast class accuracy is not trade profitability. |
| Stronger Opportunity Engine, operational Autopsy/Lessons and Champion/Challenger | Existing opportunity/learning/promotion phases and requirements5–6/8/10/17. Existing plans and kernels do not establish an operating end-to-end loop. | Representative candidate selection, causal attribution, net fees/spread/slippage/signed funding and capacity/stress evidence. Challenger must satisfy existing promotion criteria including return AND drawdown, protected shadow comparison, versioning and rollback. Never promote from the evaluation set used to choose the variant. |
| Fine-tuning/custom models, quantitative support, order flow/microstructure research | Existing research/Lab/learning/data phases; long-term work explicitly retained, not hidden behind the prompt improvements. | Authorized datasets and compute, reproducible temporal evaluation, costs/latency/capacity and incremental out-of-sample value over current baselines. No paid training, data subscription or unsupported live data feature is activated here. |

Shared limits remain: deterministic risk and human ceilings, original launch decision,
Linux runtime and existing gates. Code GREEN, a valid output schema or a persuasive
explanation is not measured economic edge. Do not add a mandatory PAPER waiting
period, a minimum trade count or a new approval cycle.
