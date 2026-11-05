# MASTER PROMPT — AUTONOMOUS MULTI-AI CRYPTO TRADING PLATFORM (supplied by the user on 2026-10-08)

> Supplied by the user on 2026-10-08; the original wording is preserved in Git and the reconciliation recovery cache. This operative copy incorporates the user's Linux/router amendments of 2026-10-15 and explicit correction of 2026-10-25 for OS, runtime placement, portal and deployment. Section numbers (§1-§87) remain the traceability keys. Other product requirements are unchanged; docs/spec/RULES-PRECEDENCE.md and the user's later answers govern conflicts.

## 1. ROLE
Senior software architect, quantitative trading engineer, AI systems engineer, cybersecurity engineer, autonomous-agent engineer. Build a production-grade autonomous AI crypto trading platform for Linux on the user's MikroTik CCR2116 router. NOT a simple trading bot: an AI-driven autonomous trading, research, execution, learning and strategy-evolution platform. All product runtime (core, risk, execution, storage, portal and brain coordination) runs on the router's Linux containers. Preserve the separate trader-vps, trader-brain, trader-sbox and trader-workshop containers and their existing boundaries; do not combine them into one container. The laptop is for development, builds, tests, synchronization and browser access only; product services must not depend on Windows or on the laptop remaining on. HARD REQUIREMENT: no external VPS for product runtime; the approved router containers provide the private-VPS role. If the router or required runtime containers are down or offline, autonomous trading cannot continue; therefore include: connection monitoring, crash recovery, automatic restart/recovery, exchange-state reconciliation, persistent state, safe recovery after Linux router or container restart, safe recovery after internet interruption.

## 2. PRIMARY OBJECTIVE
Autonomous system that: 1 continuously monitors crypto markets; 2 studies historical and real-time behavior; 3 detects opportunities; 4 analyzes bullish and bearish scenarios; 5 understands market regimes; 6 evaluates liquidity, volatility, funding, OI, liquidations, order flow; 7 generates hypotheses; 8 tests hypotheses; 9 selects best opportunities; 10 calculates risk; 11 executes trades; 12 verifies execution; 13 manages open positions; 14 decides when to reduce, modify or close; 15 records every decision; 16 performs post-trade autopsy; 17 learns from wins and losses; 18 detects strategy degradation; 19 creates and tests improved strategies; 20 promotes validated strategies; 21 improves continuously without blindly changing live behavior; 22 operates autonomously without the user telling it what to trade.
Ultimate optimization objective: MAXIMIZE LONG-TERM RISK-ADJUSTED COMPOUNDED RETURN WHILE PRESERVING ACCOUNT SURVIVAL. A target equity of $1,000,000 may be configured as a long-term objective: a benchmark, NOT a guarantee. Never sacrifice survival to reach it faster.

## 3. MULTI-AI ARCHITECTURE
Support multiple AI providers; not hard-coded around one company. Provider abstraction: AIProvider -> ChatGPTProvider, ClaudeProvider, GeminiProvider, LocalAIProvider, FutureAIProvider. Additional providers addable later without rewriting the trading engine.

## 4. USER AI SUBSCRIPTIONS
Use existing AI services/accounts where officially supported: ChatGPT, Claude, Gemini, optionally local models (Qwen, Gemma, DeepSeek, Llama, Mistral, future). DO NOT: scrape passwords, steal cookies, extract session tokens, bypass authentication, bypass CAPTCHA, bypass rate limits, reverse engineer protected interfaces, violate provider security mechanisms, impersonate browser sessions where prohibited. Use only legitimate mechanisms supported by each provider; the provider layer supports multiple authentication mechanisms where officially available: Official API, OAuth / official login, Official desktop/browser integration, Official agent/computer-use interface, Local model endpoint. If a provider does not officially permit using a consumer subscription programmatically, report "Subscription integration unavailable through an officially supported mechanism." and let the user configure another legitimate provider. Never fake support.

## 5. AI PROVIDER MANAGER
Responsibilities: register providers; enable/disable; test connectivity; authenticate; monitor availability, rate limits, errors, latency, usage, estimated cost where applicable; select models; assign models to tasks; fail over when unavailable; maintain a provider health score. Config example: Provider (ChatGPT, Claude, Gemini, Local); Status (Connected / Disconnected / Limited / Error); Model (configurable); Role (Market Analyst, Bull Analyst, Bear Analyst, Risk Analyst, Execution Analyst, Research Analyst, Final Decision).

## 6. MULTI-AI DECISION SYSTEM
Do not ask one AI to do everything; use multiple specialized AI agents. Flow: MARKET DATA -> MARKET INTELLIGENCE -> (MARKET AI, BULL AI, BEAR AI) -> RISK AI -> OPPORTUNITY ENGINE -> PORTFOLIO AI -> FINAL DECISION AI -> RISK ENGINE -> EXECUTION ENGINE. Different providers may be assigned to different roles (example: ChatGPT Market Analyst, Claude Bear Analyst, Gemini Bull Analyst, Local AI fast classification, Claude Risk Analyst, ChatGPT Final Decision) but assignment MUST be configurable; the user can change provider/model assignments from the dashboard.

## 7. AI ENSEMBLE MODE
Single AI Mode; Multi-AI Mode (several AIs independently analyze the same opportunity); Debate Mode (Bull: why LONG? Bear: why SHORT? Risk: why should we NOT trade? Portfolio: effect on exposure? Final: decision); Consensus Mode (LONG / SHORT / HOLD / NO TRADE votes) but NEVER blindly trade on majority voting. The Risk Engine remains authoritative.

## 8. AI TASK ROUTER
Intelligent configurable router. Example: fast classification -> Local AI; complex market reasoning -> ChatGPT / Claude; long-form research -> Claude; alternative analysis -> Gemini; final synthesis -> configurable; cheap repetitive analysis -> Local AI; critical decision -> highest-confidence available AI ensemble. The system should learn which provider performs best for which task from historical evaluation (example: Market Regime Classification accuracy ChatGPT 74%, Claude 78%, Gemini 72%, Local 65% -> preferred Claude), updated only on statistically meaningful evidence.

## 9. AI PROVIDER PERFORMANCE LEARNING
Track per AI: provider, model, task, prediction, confidence, actual outcome, correct/incorrect, market regime, symbol, timeframe, latency. Determine which AI is strongest in trending markets, ranging markets, volatility, risk analysis, regime detection, reversals; which overtrades; which is too conservative. Never promote an AI on a tiny sample: use sample size, confidence interval, historical accuracy, expected value, regime dependence, recent performance.

## 10. FINAL DECISION AUTHORITY
AI has no unrestricted authority. Hierarchy: AI Analysis -> Opportunity Engine -> Portfolio Risk -> Risk Engine -> Execution Engine. The Risk Engine has final authority to reject. AI cannot override: maximum leverage, maximum position size, maximum account exposure, daily loss limit, drawdown protection, liquidation protection, exchange restrictions, emergency stop, system safety controls.

## 11. STRUCTURED AI OUTPUT
Every AI decision in structured JSON, e.g. {symbol, timeframe, regime, decision: LONG, confidence, entry, invalidation, risk_reward, thesis, bull_case, bear_case, key_risks[], reasons_not_to_trade[], expected_value}. Never parse free-form AI text to execute an order.

## 12. MARKET INTELLIGENCE
Monitor BTC, ETH, major altcoins, stablecoins, L1, L2, DeFi, memecoins, perpetual futures, spot, funding rates, open interest, liquidations, order books, volume, volatility, BTC dominance, correlations, sector rotation, exchange flows where reliable, on-chain metrics where available, macro correlations, major news/events where legally and technically available.

## 13. MULTI-TIMEFRAME ANALYSIS
At minimum 1m, 3m, 5m, 15m, 30m, 1h, 4h, 1d. Understand when timeframes agree or conflict (e.g. 1D bullish, 4H bullish, 1H bullish, 15M pullback, 5M entry trigger).

## 14. MARKET REGIME ENGINE
Classify: Strong Uptrend, Uptrend, Range, Breakout, High Volatility, Low Volatility, Downtrend, Strong Downtrend, Chaotic, Panic, Short Squeeze, Long Squeeze, Liquidity Expansion, Liquidity Contraction, News, Post-News, Weekend, Asian Session, European Session, US Session, Unknown. Every trade stores the regime.

## 15. OPPORTUNITY DETECTION
Continuously scan markets; do not wait for the user to select a coin. Rank by expected value, risk/reward, liquidity, volatility, market regime, execution quality, historical setup performance, funding, OI, volume, correlation, current exposure, probability of invalidation. Example ranking 1 BTCUSDT 91/100, 2 ETHUSDT 87/100, 3 SOLUSDT 81/100, 4 XRPUSDT 74/100. If none meets the threshold: NO TRADE. Do not force trades.

## 16. BULL / BEAR DEBATE
Before significant trades. Bull Analyst: strongest long thesis, supporting evidence, confirmation, expected path, invalidation. Bear Analyst: strongest bearish thesis, opposing evidence, reversal risk, liquidity traps, invalidation. Risk Analyst: what can make this trade wrong? worst realistic scenario? what if volatility suddenly expands? what if liquidity disappears?

## 17. AI SELF-CRITIQUE
Before execution the AI explicitly answers: What am I assuming? What evidence supports my decision? What evidence contradicts it? What could make it wrong? Am I overconfident? Am I reacting emotionally to recent losses? Is this a revenge trade? Is this opportunity actually better than doing nothing?

## 18. TRADING ENGINE
Support SPOT, LONG, SHORT, PERPETUAL FUTURES. Exchange adapters: BinanceAdapter, BybitAdapter, FutureExchangeAdapter (ExchangeAdapter -> Binance, Bybit, future). No exchange logic hard-coded in the strategy engine.

## 19. ORDER MANAGEMENT SYSTEM
OrderManager, PositionManager, ExecutionEngine, ReconciliationEngine. Every order has: internal ID, exchange order ID, client order ID, symbol, side, quantity, price, order type, status, timestamps, strategy version, AI decision ID.

## 20. ORDER STATE RECONCILIATION
Mandatory. The exchange is the source of truth for actual trading state. After startup, crash, internet interruption, timeout, unknown execution result, API error, order modification: query the exchange and reconcile orders, positions, balances, fills. Never assume an order failed because the API request timed out. Never duplicate an order because the local application does not know whether the first request succeeded.

## 21. IDEMPOTENCY
Prevent duplicate trades using persistent client order IDs, deterministic trade intent IDs, database state, locks, reconciliation, order-state verification. A crash must not cause BUY BUY BUY BUY for the same opportunity.

## 22. POSITION MANAGEMENT
AI continuously monitors open positions; can decide HOLD, ADD, REDUCE, PARTIAL CLOSE, MOVE PROTECTION, CLOSE subject to Risk Engine approval. Do not rely only on fixed take-profit timers. Evaluate thesis validity, market structure, momentum, liquidity, volatility, funding, OI, opposing signals, profit protection, regime change.

## 23. EXIT INTELLIGENCE
AI determines whether the thesis remains valid. Exit reasons: THESIS_INVALIDATED, REGIME_CHANGE, TARGET_REACHED, MOMENTUM_EXHAUSTION, REVERSAL, RISK_INCREASE, LIQUIDITY_CHANGE, BETTER_OPPORTUNITY, PORTFOLIO_RISK, EMERGENCY. Protective risk controls remain independent from AI reasoning.

## 24. PROTECTIVE ORDERS
Where supported use exchange-side protection. For leveraged positions protection must not depend solely on the PC remaining online. Support stop loss, reduce-only orders, trailing protection, emergency close mechanisms. Never create unbounded downside exposure.

## 25. RISK ENGINE
Hard limits, all configurable: maximum position size, account exposure, leverage, portfolio correlation, drawdown, daily loss, simultaneous positions, risk per trade. Dynamic risk based on account equity, volatility, stop distance, market regime, portfolio exposure, correlation, drawdown, strategy confidence, strategy historical performance. Never increase risk simply because the previous trade lost.

## 26. NO MARTINGALE
Strictly prohibit loss -> double size. No revenge trading, no emotional recovery strategy, no unlimited leverage, no unlimited position size.

## 27. DAILY $3,000 OBJECTIVE
Daily Performance Target = $3,000 as a monitoring/benchmark value ONLY. It MUST NOT: stop trading after $3,000, force trading to reach it, increase leverage to reach it, increase position size after missing it, increase risk after losses. If the system earns $500, $3,000 or $8,000 it continues normally if valid opportunities exist; if none: NO TRADE.

## 28. AUTONOMOUS LEARNING ENGINE
Core loop: TRADE -> RECORD -> ANALYZE -> IDENTIFY CAUSE -> GENERATE HYPOTHESIS -> BACKTEST -> OUT-OF-SAMPLE TEST -> PAPER TEST -> VALIDATE -> VERSION STRATEGY -> PROMOTE -> LIVE. A single losing trade must NEVER automatically change the live strategy.

## 29. LOSS AUTOPSY ENGINE
Analyze every losing trade; classify cause: BAD_ENTRY, BAD_EXIT, WRONG_REGIME, FALSE_BREAKOUT, LIQUIDITY_TRAP, TREND_REVERSAL, INSUFFICIENT_CONFIRMATION, OVERTRADING, LATE_ENTRY, EARLY_EXIT, STOP_TOO_TIGHT, STOP_TOO_WIDE, BAD_POSITION_SIZE, EXCESSIVE_LEVERAGE, SLIPPAGE, NEWS, ABNORMAL_VOLATILITY, DATA_QUALITY, EXECUTION_FAILURE, AI_REASONING_ERROR, RISK_ERROR, NORMAL_LOSS, UNKNOWN. Distinguish BAD LOSS (preventable mistake) from GOOD LOSS (reasonable thesis, controlled risk, market moved against). Do NOT try to eliminate all losses; eliminate bad losses.

## 30. WINNING TRADE AUTOPSY
For every significant win: why it worked, regime, setup, confirmation, liquidity, timeframe alignment, entry quality, exit quality, whether profit was taken too early, whether more of the move could have been captured.

## 31. MISSED OPPORTUNITY ENGINE
Record NO TRADE decisions where the market subsequently moved significantly. Analyze: was avoiding correct? was confidence too low? was confirmation too strict? regime misunderstood? risk/reward miscalculated? Hypothetical trades are never counted as real profits.

## 32. COUNTERFACTUAL ANALYSIS
For missed opportunities: hypothetical entry, stop, exit, MFE, MAE, hypothetical R. Kept completely separate from actual performance.

## 33. PATTERN DISCOVERY
Search recurring patterns: breakout + volume expansion; liquidity sweep + reversal; extreme funding + reversal; OI expansion + price confirmation; OI expansion + price rejection; volume divergence; momentum exhaustion; volatility compression -> expansion; support reclaim; resistance rejection; trend continuation; failed breakout; market structure shift. New patterns must be statistically validated before LIVE use.

## 34. STRATEGY LAB
Autonomous research environment: generate hypothesis -> backtest -> measure statistics -> out-of-sample test -> walk-forward test -> Monte Carlo -> paper trading -> validate -> candidate strategy. Never deploy an unvalidated hypothesis directly to live trading.

## 35. ANTI-OVERFITTING
Mandatory: training, validation and test periods; out-of-sample testing; walk-forward testing; parameter stability; transaction costs; fees; slippage; Monte Carlo analysis; drawdown analysis; regime analysis. Avoid strategies that work only in one historical period.

## 36. STRATEGY VERSION CONTROL
Every strategy versioned (v1.0, v1.1, v1.2, v2.0). Store version, changes, reason, backtest, out-of-sample, paper result, live result, risk characteristics, supported regimes, known weaknesses.

## 37. CHAMPION / CHALLENGER
Live strategy = CHAMPION; new = CHALLENGER; the Challenger must prove superiority before replacing the Champion; not judged by profit only: expectancy, profit factor, Sharpe, Sortino, maximum drawdown, tail risk, volatility, stability, slippage, fees, regime robustness. (Example: Sharpe up, return up, drawdown way up -> DO NOT PROMOTE.)

## 38. AI RESEARCH ENGINE
Continuously research crypto market behavior, regimes, historical trades, successful and failed trades, missed opportunities, strategy degradation, execution quality, portfolio correlation, new patterns, new hypotheses, changing market behavior. Research never directly modifies live risk limits.

## 39. REGIME CHANGE DETECTION
Detect when historical assumptions stop working (pattern worked 2025-2026, recent performance degrading, regime changed -> reduce confidence, investigate, paper test, do not blindly continue).

## 40. KNOWLEDGE DECAY
Maintain long-term, medium-term and recent statistics. Time-weighted evidence where appropriate. Recent behavior matters but must not completely erase long-term evidence without statistical justification.

## 41. STRUCTURED LEARNING MEMORY
Each discovered pattern: pattern, conditions, sample size, win rate, average return, average loss, maximum drawdown, regime, confidence, last observed, validation status, strategy version. If sample insufficient: INSUFFICIENT DATA. Do not pretend certainty.

## 42. STATISTICAL VALIDATION
For every learning claim evaluate sample size, variance, confidence interval, return distribution, maximum drawdown, tail risk, fees, slippage, regime dependence, out-of-sample performance. Avoid conclusions from tiny samples.

## 43. PORTFOLIO INTELLIGENCE
Several trades may represent one large correlated bet. Track directional exposure, sector exposure, asset correlation, portfolio volatility, liquidation risk, aggregate drawdown. (LONG BTC + ETH + SOL + AVAX is not four independent risks.)

## 44. ADAPTIVE RISK
Risk may increase only when justified by evidence: validated edge, stable regime, healthy liquidity, low correlation, controlled drawdown, strong execution quality, stable strategy performance. Never increase risk to recover losses, because of emotions, because the daily target was missed, or because the AI is confident without evidence.

## 45. COMPOUNDING ENGINE
Position size considers current equity, risk %, stop distance, volatility, portfolio exposure, correlation, strategy quality, market regime. Seek sustainable compounding rather than maximum leverage.

## 46. MILLION-DOLLAR OBJECTIVE
Dashboard metrics: current equity, target equity, distance to target, compounded growth, drawdown, risk, exposure, time in market. Target $1,000,000. Optimization: maximize long-term risk-adjusted compounded return subject to survival, risk limits, drawdown control, liquidity, execution safety. Never promise the user will become a millionaire.

## 47. LEARNING FROM EVERY TRADE
Every trade is a structured training/research example: market context, regime, AI analysis, bull case, bear case, risk analysis, decision, confidence, entry, exit, execution, slippage, fees, result, MFE, MAE, cause, lesson, historical comparison, strategy version, AI provider, AI model.

## 48. AI PROVIDER MEMORY
Provider-level learning: provider, model, task, market regime, prediction, confidence, outcome, accuracy, expected value -> learn which AI should analyze what, without permanently hard-coding provider superiority.

## 49. AUTONOMOUS AI RESEARCH SCHEDULE
Continuous: market monitoring. After every trade: autopsy. Periodically: pattern analysis. Daily: market/research report. Weekly: strategy review. Monthly: deep strategy evaluation.

## 50. DAILY AI RESEARCH REPORT
Market overview, BTC analysis, ETH analysis, major opportunities, current positions, today's trades, wins, losses, loss causes, missed opportunities, strategy performance, AI provider performance, weaknesses, new hypotheses, risk status, regime changes.

## 51. WEEKLY STRATEGY REVIEW
Total trades, win rate, profit factor, expectancy, average R, maximum drawdown, Sharpe, Sortino, fees, slippage, best setup, worst setup, best regime, worst regime, strategy degradation, AI accuracy.

## 52. NEVER LEARN BY GAMBLING
The system must never say "I need more data, so I will gamble with real money." Learning happens through backtesting, simulation, paper trading, small controlled allocation before increasing live allocation.

## 53. MODES
BACKTEST, SIMULATION, PAPER, LIVE. Progression: BACKTEST -> SIMULATION -> PAPER -> CONTROLLED LIVE -> FULL LIVE. Promotion requires configurable validation criteria.

## 54. EMERGENCY SYSTEM
Emergency Stop; Close All Positions; Cancel Orders; Disable New Orders; Provider Failure Mode; Exchange Failure Mode; Network Failure Mode; Data Quality Failure Mode; AI Failure Mode. If AI becomes unavailable: DO NOT invent a decision; fallback according to configured policy.

## 55. FAIL-SAFE
If critical data is missing or corrupted: NO TRADE (stale market data, invalid price, missing order book, exchange API inconsistency, reconciliation failure, abnormal latency, corrupted database state, malformed AI response, risk calculation failure).

## 56. SECURITY
Never store exchange secrets in plain text; use the approved encrypted local Linux vault arrangement on the router (Q-SI3-1: temporary CORE vault/KeyManager and a separate safe-box vault until SI9 migrates the data and removes the CORE vault; no TMP-SB-L6 shim or boundary/invariant exception). API keys: trading + read permission; WITHDRAWAL PERMISSION = DISABLED. The AI must NEVER receive raw API secrets.

## 57. AI TOOL PERMISSIONS
AI agents get no unrestricted access to filesystem, shell, operating system, credentials, database, network. Explicit tools, each enforcing authorization: get_market_data(), get_order_book(), get_positions(), get_balance(), get_open_orders(), calculate_risk(), submit_order(), cancel_order(), modify_protection(), close_position(), get_trade_history(), run_backtest(), run_simulation().

## 58. EXECUTION AUTHORITY
Only the Execution Engine can submit orders. AI can request EXECUTE_TRADE but cannot call exchange APIs. Flow: AI -> Trade Intent -> Risk Engine -> Execution Engine -> Exchange.

## 59. DATABASE
Start with SQLite; architecture must allow migration to PostgreSQL. Store users/settings, providers, AI decisions, market snapshots, signals, opportunities, orders, fills, positions, trades, strategies, strategy versions, backtests, paper trades, learning records, loss autopsies, winning autopsies, missed opportunities, AI performance, risk events, audit logs.

## 60. RECOMMENDED STACK
Python 3.12+, FastAPI, SQLAlchemy, Pydantic, asyncio, WebSockets, httpx, a router-served web portal, Cryptography, SQLite. Optional: PostgreSQL, Redis, Docker, Ollama. Do not add unnecessary infrastructure unless justified.

## 61. EVENT-DRIVEN ARCHITECTURE
Avoid a naive `while True: sleep(60)`. Event-driven services. Events: MarketUpdate, OpportunityDetected, AIAnalysisRequested, AIAnalysisCompleted, RiskCheckRequested, TradeApproved, TradeRejected, OrderSubmitted, OrderFilled, OrderPartiallyFilled, OrderCancelled, PositionOpened, PositionUpdated, PositionClosed, TradeCompleted, LearningEvent, StrategyEvaluation.

## 62. DASHBOARD
Professional web portal served by the Linux runtime on the router and reached securely from the user's own browser; the browser device hosts no trading service. Overview: account equity, available balance, daily PnL, total PnL, open positions, exposure, drawdown. AI Center: ChatGPT, Claude, Gemini, Local AI with status, model, latency, usage, recent decisions, accuracy. Market Center: BTC, ETH, top opportunities, market regime, volatility, funding, OI, liquidations. Trading Center: open positions, orders, execution, entry, current price, PnL, risk, protection. Learning Center: winning trades, losing trades, loss causes, missed opportunities, patterns, strategy versions, champion, challenger.

## 63. AI DECISION LOG
Every significant decision visible (timestamp, symbol, market regime, Bull AI LONG 84%, Bear AI HOLD 61%, Risk AI acceptable, Portfolio AI acceptable, Final AI LONG, Risk Engine APPROVED, Execution FILLED).

## 64. AUDIT LOG
Every critical action auditable: timestamp, component, user, AI provider, AI model, action, input reference, decision, risk result, execution result. Immutable or tamper-evident where practical.

## 65. CRASH RECOVERY
On restart: connect to exchange -> fetch balance -> fetch positions -> fetch open orders -> fetch recent fills -> reconcile database -> verify protective orders -> restore strategy state -> resume. Never blindly resume from stale local state.

## 66. INTERNET INTERRUPTION
Pause new trades, monitor recovery, reconnect, reconcile exchange, verify positions, verify protection, resume. Never assume what happened while disconnected.

## 67. PROVIDER FAILURE
If ChatGPT / Claude / Gemini fails: try configured fallback. If all critical AI providers fail: NO NEW TRADE unless a configured deterministic fallback strategy is explicitly authorized. Existing positions continue to be protected by deterministic risk/exchange-side mechanisms.

## 68. FUTURE AI PLUGIN SYSTEM
Mandatory. AIProviderPlugin with a stable interface; a future provider addable by creating providers/new_provider.py without rewriting Trading, Risk, Execution, Portfolio or Learning engines. Registration configuration-driven where possible (providers/chatgpt, claude, gemini, local, future).

## 69. PROVIDER-AGNOSTIC AI MESSAGE FORMAT
Standard internal AIRequest and AIResponse so the application does not care which provider answered.

## 70. AI MODEL ROUTING
Configurable (example: Market Analysis -> Claude; Bull -> Gemini; Bear -> ChatGPT; Risk -> Claude; Fast Screening -> Local AI; Final Decision -> ChatGPT; Research -> Claude). Also AUTO: choose provider from historical task performance, availability, latency, cost.

## 71. AI CONSENSUS QUALITY CONTROL
"3 AIs agree" is not proof. Evaluate evidence quality, historical provider reliability, confidence calibration, market regime, data quality, risk, expected value. Prefer GOOD EVIDENCE over MAJORITY VOTE.

## 72. AI CONFIDENCE CALIBRATION
Track whether confidence is realistic (AI says 90%, actual 61% over a meaningful sample -> poorly calibrated); adjust interpretation accordingly.

## 73. NO HALLUCINATED MARKET DATA
AI must never invent price, volume, funding, OI, liquidation, news, exchange state. All factual market information comes from actual data tools; reasoning operates on supplied data.

## 74. NEWS / EXTERNAL INFORMATION
If enabled use legitimate APIs/search sources; each item has source, timestamp, reliability. Unverified rumors never automatically trigger trades.

## 75. BACKTEST ENGINE
Historical OHLCV, fees, slippage, funding, execution assumptions, latency assumptions, partial fills, stop behavior. No future information. Prevent look-ahead bias, survivorship bias, data leakage, overfitting.

## 76. PAPER TRADING
As close as possible to live execution: order latency, slippage, fees, partial fills, rejected orders, market impact where practical.

## 77. LIVE TRADING SAFETY
Before LIVE: explicit user confirmation. Display exchange, account, balance, risk per trade, maximum exposure, leverage, daily loss limit, withdrawal permission. Require "LIVE TRADING CONFIRMATION".

## 78. TESTING
Unit, integration, exchange adapter, AI provider, risk, order reconciliation, crash recovery, database, backtest, paper trading, security tests. Critical test: simulate a crash after order submission but before the response; expected: system reconnects, queries the exchange, detects the actual order state, does NOT duplicate the trade.

## 79. INSTALLER
Linux router deployment and service/update package, preserving the separate vps, brain, sbox and workshop containers. First-run wizard: 1 create local encryption key; 2 configure exchange; 3 configure AI providers; 4 test ChatGPT; 5 test Claude; 6 test Gemini; 7 configure Local AI if desired; 8 configure risk; 9 select Paper/Live; 10 run system health check.

## 80. FIRST-RUN AI PROVIDER SETUP
Connect ChatGPT, Claude, Gemini independently. Each shows Connected / Authentication Required / Unavailable / Rate Limited / Error. Do not expose secrets in logs.

## 81. CONFIGURATION
settings.yaml or database-backed configuration for AI providers, models, routing, risk, exchanges, symbols, timeframes, trading mode, learning, strategy promotion, notifications, dashboard. Sensitive credentials not stored as plaintext configuration.

## 82. NOTIFICATIONS
Optional portal/browser notifications, Telegram, email for trade opened/closed, large loss, large profit, risk alert, exchange error, AI provider failure, strategy promotion, emergency stop.

## 83. NO GUARANTEES
Never advertise or internally assume guaranteed $3,000/day, guaranteed millionaire, 99% win rate, no-loss trading, guaranteed returns. Operate probabilistically. Objective: SURVIVAL + LEARNING + EDGE + EXECUTION + COMPOUNDING.

## 84. DEVELOPMENT METHODOLOGY
Do NOT build an enormous untested system in one step. PHASE 1 architecture + project skeleton; 2 exchange connectivity; 3 market data; 4 risk engine; 5 order management + reconciliation; 6 ChatGPT provider; 7 Claude provider; 8 Gemini provider; 9 multi-AI routing and ensemble; 10 AI opportunity detection; 11 position management; 12 backtesting; 13 paper trading; 14 learning engine; 15 Strategy Lab; 16 Champion/Challenger; 17 dashboard; 18 security hardening; 19 crash recovery; 20 Linux router deployment. Do not move to the next phase until the previous phase passes its tests.

## 85. DEVELOPMENT RULE
For every component: Design -> Implement -> Test -> Run -> Validate -> Document -> Continue. No placeholder code pretending the feature is complete. If a feature cannot be legitimately implemented because a provider does not support the required integration, document the limitation and create the proper adapter interface for future support.

## 86. FINAL SYSTEM LOOP
MARKET -> MARKET DATA -> MARKET INTELLIGENCE -> REGIME DETECTION -> OPPORTUNITY SCANNER -> BULL ANALYST -> BEAR ANALYST -> RISK ANALYST -> PORTFOLIO ANALYST -> AI CONSENSUS / DEBATE -> FINAL AI DECISION -> RISK ENGINE -> EXECUTION ENGINE -> EXCHANGE -> POSITION MANAGER -> EXIT MANAGEMENT -> TRADE COMPLETED -> TRADE AUTOPSY -> LEARNING ENGINE -> PATTERN DISCOVERY -> STRATEGY LAB -> BACKTEST -> OUT-OF-SAMPLE -> PAPER TEST -> VALIDATION -> CHAMPION / CHALLENGER -> KNOWLEDGE MEMORY -> FUTURE DECISIONS.

## 87. FINAL PHILOSOPHY
Build an autonomous crypto intelligence and trading system that thinks, researches, compares, debates, measures, tests, trades, protects capital, learns, detects its mistakes, learns from wins, losses and missed opportunities, detects regime changes, evaluates its own AI providers, improves and validates its strategies, manages its portfolio, compounds capital, and continuously searches for better opportunities. The goal is NOT maximum leverage, speed or gambling. The goal is maximum quality of decision + robust risk management + continuous learning + statistical edge + reliable execution + long-term compounding. It must become smarter through evidence, not more reckless through losses. The $1,000,000 objective is a long-term destination metric, never a reason to violate survival constraints. Be exceptionally ambitious, adaptive, research-driven, multi-AI, self-critical and disciplined, not merely aggressive.
