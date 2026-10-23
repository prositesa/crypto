# P17-17 A closePosition STOP_MARKET algo order while flat

- Plan line(s): .cache/p17-design/PLAN.md :1851 (with :378, :1499)
- Plan text: :1851 "Whether Binance accepts a closePosition STOP_MARKET algo order while flat"
- Question: Does Binance accept a closePosition=true STOP_MARKET algo order when the account has no position in the symbol?
- Answer: The official New Algo Order page documents closePosition (Close-All with STOP_MARKET or TAKE_PROFIT_MARKET; closes the whole position when triggered; not with quantity or reduceOnly) but says nothing about placing it while flat.
- Sources (official; accessed 2026-10-23):
  - https://developers.binance.com/legacy-docs/derivatives/usds-margined-futures/trade/rest-api/New-Algo-Order
    Quote: "If triggered，close all current long position( if SELL) or current short position( if BUY)."
- Date: 2026-10-23
- Verdict: NOT WEB-VERIFIABLE (needs the DR-9-V minimal live drill)
- What it changes in the plan: None.
