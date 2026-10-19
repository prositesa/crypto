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
phase with an explicit acceptance condition; current R10 acceptance is unfinished.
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
