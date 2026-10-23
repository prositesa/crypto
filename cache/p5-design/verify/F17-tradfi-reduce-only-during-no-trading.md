# F17 Reduce-only acceptance on TradFi perpetuals during NO_TRADING

- Plan lines: `.cache/p5-design/PLAN.md:2001` ("reduce-only acceptance during NO_TRADING"), D16 `:888`.
- Question: while the underlying market of a TradFi perpetual is NO_TRADING (weekend, holiday, closed session), does Binance still accept orders on the perpetual, in particular reduce-only closes and resting protective stops?
- Answer: yes, the perpetual keeps trading. Official Binance pages say:
  - TradFi Perps trade 24 hours a day, 7 days a week.
  - On weekends and holidays trading on the underlying exchange halts entirely, while the perpetual continues.
  - The index is smoothed (Orderbook EWMA mode), with its movement limited while closed.

  No page mentions a close-only, reduce-only or no-order restriction during closures. In the developer docs, NO_TRADING (in `GET /fapi/v1/tradingSchedule` and the tradingSession stream) is a session type of the underlying market, not a trading status of the perpetual. The general symbol risk-control codes (-4105, -4106, -4107 reduce-only states) can still apply to any symbol at any time.
- Official URLs:
  - https://www.binance.com/en/academy/articles/how-to-trade-stock-perpetual-contracts-on-binance (updated 2026-04-23)
  - https://developers.binance.com/en/docs/llms-full.txt (the official full-text export; section "Futures (USDⓈ-M) REST API", `GET /fapi/v1/tradingSchedule`; copy in `raw/llms-full-excerpts/usds-futures-rest-api-section.txt`)
- Quoted line: "TradFi Perps trade continuously, 24 hours a day, seven days a week." (Binance Academy, How to Trade Stock Perpetual Contracts on Binance)
- Access date: 2026-10-23 (about 10:20 UTC; binance.com read with WebFetch, because direct download returns a bot challenge)
- Evidence copies: no raw copy of the academy page (bot challenge); `raw/llms-full-excerpts/usds-futures-rest-api-section.txt` (Trading Schedule).
- Verdict: VERIFIED (orders, reduce-only included, are not documented as restricted during the underlying NO_TRADING; the perpetual trades 24/7). Not probed with an order.
- Consequence for the plan: D16 stands. Silence and a frozen or smoothed index during NO_TRADING are not faults, and protective stops rest and stay valid. Blocking entries in closed sessions is the program's own policy (P4 D-17), not an exchange rule. Reduce-only closes and emergency closes are not blocked by session in P5. The gap risk at reopen stays a P4 stress input.
