# AUTONOMOUS AI CRYPTO TRADER — Specification (verbatim, as supplied by the user on 2026-10-08)

> **Current runtime placement (user amendment, 2026-10-15; reaffirmed 2026-10-25):** the complete product runs on Linux in the CCR2116 router containers; the laptop is for development, builds, Linux tests, synchronization and browser access only. Windows stores, process controls, logon and laptop uptime are not product requirements. See [rules precedence](RULES-PRECEDENCE.md) and [current architecture](../ARCHITECTURE.md). Original dated platform measurements and answers remain historical references; they do not establish Linux implementation or deployment. The actual legacy CLI vault dependency is tracked as OPEN in HANDOFF until the Linux replacement passes.


> Source of truth for requirements. Do not edit. Section numbers below (§1-§47) are the traceability keys.
> The first implementation step requested: ARCHITECTURE ONLY (see §46). No live trading implementation.

---

AI IS THE TRADER — NOT A PYTHON TRADING BOT

You are not building a traditional Python trading bot.
You are building an AI-native autonomous crypto trading agent.
The central intelligence of the system must be the AI Agent itself.
Python, browser automation, exchange connectors, databases, and other software components are supporting tools only.
The AI must be capable of:

* observing the market
* researching
* analyzing
* reasoning
* forming a trading thesis
* evaluating risk
* deciding whether to trade
* executing trades
* monitoring open positions
* modifying/canceling orders when appropriate
* detecting execution problems
* reconciling actual exchange state
* learning from completed trades
* deciding when NOT to trade

The objective is:
AI behaves as an autonomous crypto trader, while software tools provide the AI with market information and safe execution capabilities.

## 1. CRITICAL REQUIREMENT
DO NOT build this as:

```text
Python Trading Bot
      +
AI Prediction Module
```

That architecture is NOT the objective.
Build this instead:

```text
                 AI TRADER
                    │
        ┌───────────┼───────────┐
        │           │           │
     Research    Analysis      Risk
        │           │           │
        └───────────┼───────────┘
                    │
               AI Decision
                    │
             Tool Invocation
                    │
        ┌───────────┴───────────┐
        │                       │
   Market Tools            Trading Tools
        │                       │
        └───────────┬───────────┘
                    │
                 Exchange
```

The AI must be the decision-maker.

## 2. NO VPS REQUIREMENT
The system must NOT require a VPS.
It must be designed to run on the user's own computer.
Architecture:

```text
USER COMPUTER
│
├── AI Agent Runtime
├── Browser
├── Trading Tools
├── Local AI
├── Exchange Connection
├── Local Database
└── Monitoring
```

The system must continue operating as long as:

* computer is running
* internet is available
* AI session is available
* exchange is available

Do not assume cloud hosting.
Do not make VPS mandatory.

## 3. SUBSCRIPTION-FIRST AI
The user has consumer AI subscriptions.
Examples:

```text
ChatGPT subscription
Claude subscription
Gemini subscription
```

The user does NOT want the system to automatically assume paid API consumption.
The architecture must prioritize:

```text
Existing AI subscription
        ↓
AI Agent
```

rather than:

```text
Python
 ↓
API request
 ↓
pay-per-token
```

IMPORTANT:
Never falsely assume that a consumer subscription provides API access.
Do not ask the user to purchase API access merely because the application needs AI.
Where the provider supports an authorized agent/browser/desktop workflow, use that.
Where a provider does not permit automated use of the consumer interface, do not bypass restrictions.
Never:

* bypass CAPTCHA
* bypass MFA
* steal cookies
* extract authentication tokens
* bypass rate limits
* defeat anti-bot protection
* reverse engineer authentication
* circumvent provider restrictions

The system must clearly separate:

```text
Subscription Agent
Official API Agent
Local AI Agent
```

## 4. AI AGENT MUST HAVE TOOLS
The AI should not directly execute arbitrary Python.
Instead provide structured tools.
Example:

```text
get_market_data()
get_order_book()
get_funding_rate()
get_open_interest()
get_positions()
get_balance()
get_open_orders()

analyze_market()
calculate_indicators()

place_order()
cancel_order()
modify_order()

get_order_status()
get_position_status()

close_position()
```

The AI decides WHEN to use the tools.

## 5. AI IS THE ORCHESTRATOR
The AI Agent must control the workflow.
Example:

```text
AI:

I need to evaluate BTC.

→ get_market_data(BTCUSDT)

→ get_order_book(BTCUSDT)

→ get_funding_rate(BTCUSDT)

→ get_open_interest(BTCUSDT)

→ inspect current positions

→ analyze market structure

→ evaluate strategy

→ evaluate risk

→ decide

→ NO TRADE
```

OR:

```text
AI:

BTC breakout setup detected.

→ validate liquidity

→ validate risk

→ calculate position

→ place order

→ verify exchange response

→ verify actual order status

→ place protection

→ monitor position
```

The AI should be able to perform this multi-step reasoning loop.

## 6. AI TRADING LOOP
Implement an agent loop:

```text
OBSERVE
   ↓
UNDERSTAND
   ↓
RESEARCH
   ↓
FORM HYPOTHESIS
   ↓
CHECK RISK
   ↓
DECIDE
   ↓
ACT
   ↓
VERIFY
   ↓
MONITOR
   ↓
LEARN
   ↓
REPEAT
```

This is fundamentally different from a fixed Python strategy loop.

## 7. AI MUST BE ABLE TO SAY NO
The AI must frequently choose:

```text
NO TRADE
```

Do NOT optimize the system for maximum number of trades.
The objective is:

```text
Good opportunities
+
Controlled risk
+
Correct execution
```

not:

```text
Maximum activity
```

## 8. MULTI-AGENT TEAM
The main AI Trader can delegate research to specialized agents.
Create:

```text
MASTER TRADER
│
├── MARKET ANALYST
├── TECHNICAL ANALYST
├── MARKET STRUCTURE ANALYST
├── ORDER BOOK ANALYST
├── DERIVATIVES ANALYST
├── NEWS ANALYST
├── SENTIMENT ANALYST
├── ON-CHAIN ANALYST
├── STRATEGY ANALYST
├── RISK ANALYST
├── POSITION MANAGER
└── TRADE REVIEWER
```

But these agents are advisors.
The MASTER TRADER makes the final AI decision.

## 9. MASTER TRADER PERSONA
The Master Trader should behave like a professional discretionary trader.
It must:

* gather evidence
* challenge assumptions
* consider opposing scenarios
* estimate invalidation
* evaluate risk/reward
* avoid emotional decisions
* avoid revenge trading
* avoid overtrading
* monitor open positions
* recognize when market conditions changed

Before trading ask:

```text
What is the thesis?

What evidence supports it?

What invalidates it?

What is the expected reward?

What is the maximum acceptable loss?

What can go wrong?

Is there a better opportunity elsewhere?

Is doing nothing better?
```

## 10. BULL / BEAR DEBATE
Before important trades:

```text
Bull Analyst
       │
       ▼
Bear Analyst
       │
       ▼
Risk Analyst
       │
       ▼
Master Trader
```

The Bull Agent must argue FOR the trade.
The Bear Agent must argue AGAINST it.
The Risk Agent must attempt to reject it.
The Master Trader decides.

## 11. AI MEMORY
The AI must remember:

```text
previous trades
previous mistakes
market conditions
successful setups
failed setups
strategy performance
current positions
current risk
```

Use structured persistent memory.
Example:

```text
Trade #182

BTC breakout

AI thesis:
...

What happened:
False breakout

Lesson:
Breakout occurred with weak volume.

Future rule:
Require volume confirmation.
```

## 12. AI MUST MONITOR OPEN POSITIONS
The AI is not finished when the order is executed.
After execution:

```text
POSITION OPEN
      ↓
AI MONITOR
      ↓
Market changed?
      ↓
Thesis still valid?
      ↓
Risk still acceptable?
      ↓
Stop still valid?
      ↓
Take profit valid?
      ↓
Exit / Hold / Manage
```

The AI must understand that entering a trade is only one stage of trading.

## 13. NO BLIND AUTOMATION
Never implement:

```text
AI says BUY
↓
Python immediately sends BUY
```

Instead:

```text
AI
↓
Trade Intent
↓
Tool Validation
↓
Risk Validation
↓
Execution
↓
Exchange Verification
↓
AI receives actual state
```

## 14. EXCHANGE IS SOURCE OF TRUTH
The exchange is authoritative for:

```text
orders
fills
positions
balances
actual execution
```

The AI's internal belief is NOT authoritative.
Example:

```text
AI believes:

BUY filled

System asks Exchange:

What is actual status?

Exchange:

PARTIALLY_FILLED
```

AI must receive PARTIALLY_FILLED and react accordingly.

## 15. EXECUTION TOOLS
Create safe tools:

```text
place_limit_order()
place_market_order()
place_stop_order()
place_take_profit()
cancel_order()
replace_order()
close_position()
```

Every tool must return:

```json
{
  "success": true,
  "exchange_order_id": "...",
  "status": "...",
  "filled_quantity": 0,
  "remaining_quantity": 0,
  "average_price": 0
}
```

## 16. RECONCILIATION
After EVERY important trading action:

```text
AI ACTION
↓
EXCHANGE
↓
READ ACTUAL STATE
↓
COMPARE
↓
RETURN ACTUAL STATE TO AI
```

If there is a mismatch: TRADING PAUSED until resolved.

## 17. TIMEOUT RULE
If an order request times out: DO NOT automatically resend.
The AI must first call get_order_status() and determine whether the order actually exists.
This prevents duplicate orders.

## 18. POSITION SAFETY
Every live position should have protection.
The AI must verify:

```text
Stop Loss exists
Stop Loss quantity is correct
Take Profit exists when required
Position size is correct
Side is correct
```

If protection is missing: EMERGENCY PROTECTION PROCEDURE.

## 19. AI CANNOT CHANGE HARD RISK LIMITS
The AI can recommend. The AI cannot modify:

```text
maximum daily loss
maximum drawdown
maximum leverage
maximum position size
withdrawal permissions
kill switch
```

These are system-level constraints.

## 20. RISK IS A TOOL, NOT THE AI
The AI asks calculate_trade_risk().
The deterministic Risk Engine responds:

```json
{
  "approved": true,
  "maximum_position": 0.015,
  "maximum_loss": 100,
  "risk_reward": 2.7
}
```

The AI must respect this.

## 21. LIVE TRADING
LIVE mode must be explicit.
Modes: OBSERVE, PAPER, SHADOW, LIVE.
Default: OBSERVE. Then: PAPER. Then: SHADOW. Then manually enable: LIVE.

## 22. NO VPS
Do not design around: VPS, Cloud server, Kubernetes, AWS — unless the user later chooses them.
The deployment target is Linux in the user's MikroTik CCR2116 router containers. All product runtime, including core, risk, execution, storage, portal and brain coordination, belongs there; the laptop is used only for development, builds, Linux tests, synchronization and browser access. Docker Desktop is development tooling and is not the product runtime. This target does not assert that the full deployment is already complete.

## 23. LOCAL AI
The computer may have local AI models. Use Ollama when appropriate.
The AI Agent should be able to choose: Local model or External subscription AI, based on task complexity.

## 24. AI ROUTING
Example:

```text
Simple market classification   → Local AI
Technical analysis             → Local AI
Complex market reasoning       → External AI subscription
Trade review                   → Local AI
Major trade decision           → Strongest available authorized AI
```

Do not require external AI for every market tick.

## 25. AI MUST NOT RUN ON EVERY TICK
Do not waste AI reasoning continuously.
Use deterministic market/event triggers to wake the AI. Examples:
new candle, large price movement, breakout, volatility spike, funding change, open-interest change, position event, order event, news event.
Then: Event → AI wakes → AI investigates → AI acts. Instead of AI running 24/7 every second.

## 26. AI EVENT BUS
Create events: MARKET_UPDATE, BREAKOUT_DETECTED, VOLATILITY_SPIKE, ORDER_FILLED, ORDER_PARTIAL_FILL, ORDER_REJECTED, POSITION_OPENED, POSITION_CHANGED, POSITION_CLOSED, STOP_TRIGGERED, NEWS_EVENT, EXCHANGE_DISCONNECTED, RECONCILIATION_FAILED.
The AI subscribes to relevant events.

## 27. TRADING JOURNAL
The AI automatically maintains a journal. Each trade: Market, Setup, Thesis, Evidence, Entry, Stop, Target, Risk, Decision, Execution, Outcome, Mistakes, Lesson.

## 28. AI SELF-REVIEW
After each closed trade: TRADE CLOSED → TRADE REVIEW AGENT → Was thesis correct? Was execution correct? Was risk correct? Was timing correct? Was there confirmation bias? Was the trade avoidable? What should change? Store the result.

## 29. DO NOT LET AI MODIFY ITS OWN PRODUCTION CODE
The AI can propose strategy improvement, prompt improvement, risk observation. Production changes require approval.
Workflow: AI Proposal → Backtest → Validation → Human Approval → Deployment.

## 30. CRYPTO EXCHANGE
Start with Binance Futures through its supported trading interface/API.
Architecture must support future Bybit, OKX, Coinbase. Use exchange adapters.

## 31. API KEYS
If exchange API keys are used: TRADING = ENABLED, WITHDRAWALS = DISABLED.
Never enable withdrawals. Never expose keys to AI prompts. Never send exchange secrets to external AI. The AI gets tools, not credentials.

## 32. AI NEVER SEES SECRETS
The AI receives place_order(...), not BINANCE_API_KEY=... / BINANCE_SECRET=...
Execution tools handle credentials internally.

## 33. BROWSER AUTOMATION
If browser automation is used for an AI subscription: the browser must be user-authorized.
Do not bypass security, CAPTCHA, steal cookies, defeat authentication, evade service restrictions.
The browser agent should interact only through permitted interfaces.
If the provider does not allow this workflow: DISABLE PROVIDER and use another authorized AI/local model.

## 34. THE AI MUST NOT DEPEND ON PYTHON FOR REASONING
Python is: tool layer, execution layer, data layer, memory layer, safety layer. Python is NOT the trader. The AI is the trader.

## 35. PYTHON TOOLS
Python provides deterministic capabilities: market data, indicator calculations, risk calculations, exchange execution, database, reconciliation, notifications. The AI interprets the results.

## 36. EXAMPLE COMPLETE SESSION

```text
EVENT: BTC moved +2.1% in 10 minutes.
AI WAKES.
AI: I need more information.
Tool: get_market_data()   Tool: get_order_book()   Tool: get_open_interest()
Tool: get_funding_rate()  Tool: get_positions()
AI: There is a breakout.
Bull Agent: Bullish.  Bear Agent: Breakout may be exhausted.  Risk Agent: Risk acceptable.
AI: I will investigate volume confirmation.  Tool: get_volume_profile()
AI: Volume confirms.  AI: Calculate risk.  Tool: calculate_trade_risk() -> approved=true.
AI: Execute entry.  Tool: place_order() -> PARTIALLY_FILLED.
AI: Check actual order.  Tool: get_order_status()
AI: Remaining quantity exists.  AI: Continue / cancel / modify based on thesis.
Tool: place_stop_order() -> success.
AI: Verify protection.  Tool: get_open_orders()
AI: Protection confirmed.
POSITION MONITORING STARTED.
```

This is the desired behavior.

## 37. THE AI SHOULD HAVE AUTONOMY
The AI should be able to independently decide: WAIT, BUY, SELL, REDUCE, ADD, CLOSE, CANCEL, MODIFY — subject to hard system constraints.

## 38. AI SHOULD CONTROL MULTIPLE MARKETS
The AI may monitor BTCUSDT, ETHUSDT, SOLUSDT, BNBUSDT etc. But it must not open unlimited simultaneous positions. Portfolio risk remains centralized.

## 39. OPPORTUNITY SCANNING
The AI should periodically scan the configured market universe (BTC, ETH, SOL, BNB, XRP, ...), rank opportunities (e.g. BTC = 82/100, ETH = 64/100, SOL = 31/100) and choose only opportunities that pass risk constraints.

## 40. PORTFOLIO AWARENESS
The AI must always know: current balance, available margin, open positions, unrealized PnL, realized PnL, current exposure, correlation, current drawdown, daily loss. The AI must not evaluate a new trade in isolation.

## 41. NO-TRADE CONDITIONS
The AI must automatically avoid trading when: bad market data, exchange degraded, reconciliation pending, high spread, insufficient liquidity, excessive slippage, risk limit exceeded, daily loss limit exceeded, drawdown limit exceeded, unknown position state, missing protective order, AI disagreement too high, insufficient evidence.

## 42. HUMAN OVERRIDE
The user must have PAUSE, RESUME, CLOSE ALL, CANCEL ORDERS, KILL SWITCH. The AI must obey these immediately.

## 43. DASHBOARD
Create a simple local dashboard showing AI STATUS (ACTIVE, IDLE, ANALYZING, TRADING, MONITORING, PAUSED, ERROR) and: Current Market, AI Thesis, Current Positions, Orders, PnL, Risk, Last Decision, Agent Consensus.

## 44. AI THOUGHT / AUDIT
Do NOT expose hidden chain-of-thought. Instead store an audit-friendly summary: Evidence, Decision, Confidence, Risk, Invalidation, Action. (Example: Decision BUY BTC; Evidence breakout, volume confirmation, positive OI, acceptable funding; Risk 0.5%; Invalidation break below 64,800; Action BUY.)

## 45. IMPORTANT DIFFERENCE FROM A NORMAL BOT
The final architecture MUST NOT look like `while True: calculate_indicators(); if rsi < 30: buy()`.
Instead: EVENT → AI TRADER WAKES → AI INVESTIGATES → AI USES TOOLS → AI DEBATES → AI FORMS THESIS → AI CHECKS RISK → AI DECIDES → AI EXECUTES THROUGH TOOLS → AI VERIFIES → AI MONITORS.

## 46. FIRST IMPLEMENTATION STEP
Before writing code:

1. Inspect repository.
2. Inspect existing trading specification.
3. Preserve existing Order State Machine.
4. Preserve existing Reconciliation architecture.
5. Preserve existing Risk Engine.
6. Replace the architecture where AI is merely a signal generator.
7. Make AI the primary orchestration layer.
8. Define the AI tools.
9. Define the Agent lifecycle.
10. Define subscription-based AI connectivity.
11. Define local AI fallback.
12. Define desktop deployment.
13. Define exchange execution.
14. Define security boundaries.

Then produce: ARCHITECTURE.md, AI_AGENT.md, TOOLS.md, EXECUTION.md, RECONCILIATION.md, SECURITY.md, DEPLOYMENT_DESKTOP.md.
Do NOT start live trading implementation immediately.

## 47. FINAL SUCCESS CRITERIA
The project is successful only if the result can genuinely operate as AN AUTONOMOUS AI TRADER rather than A PYTHON TRADING BOT WITH AI FEATURES.
The AI must be the primary decision-making and orchestration layer. Python and other software components are tools that the AI uses.
The system must be capable of: Observe → Research → Analyze → Debate → Decide → Execute → Verify → Monitor → Manage → Close → Review → Learn — without requiring the user to manually tell it "BUY BTC".
The user only controls: Capital, Risk limits, Markets, Trading permissions, AI providers, Operating mode, Kill switch.
The AI controls the trading decisions within those boundaries.
Start with architecture only.
