# F18 Whether self-trade prevention (STP) acts on a triggered algo order

- Plan lines: `.cache/p5-design/PLAN.md:220` (C-21 "Whether STP acts on a triggered algo order is UNVERIFIED"), `:2003`, `:1324`.
- Question: does the `selfTradePreventionMode` sent with an algo (conditional) order apply to the order placed in the matching engine after the trigger?
- Answer: yes, by the documentation.
  - The USD-M STP FAQ lists STOP, TAKE_PROFIT, STOP_MARKET, TAKE_PROFIT_MARKET and TRAILING_STOP_MARKET among the types that support STP when timeInForce is GTC, IOC or GTD. It adds that STP has no effect for FOK or GTX.
  - New Algo Order takes `selfTradePreventionMode` and says it "is only effective when timeInForce set to IOC or GTC or GTD". The algo `timeInForce` defaults to GTC.
  - ALGO_UPDATE carries `V` ("STP mode").
  - Two differences from plain orders: the algo STP default is NONE, while New Order defaults to EXPIRE_MAKER; and Modify resets STP to NONE.
- Official URLs:
  - https://developers.binance.com/en/docs/products/derivatives-trading-usds-futures/faq/stp-faq
  - https://developers.binance.com/legacy-docs/derivatives/usds-margined-futures/trade/rest-api/New-Algo-Order
  - https://developers.binance.com/legacy-docs/derivatives/usds-margined-futures/user-data-streams/Event-Algo-Order-Update
- Quoted line: "all supports STP when Time in force(timeInForce) set to GTC/ IOC/ GTD" (STP FAQ, "What order types support STP?")
- Access date: 2026-10-23 (about 10:12 UTC)
- Evidence copies: `raw/legacy/um-stp-faq.txt` (line 54); `raw/llms-full-excerpts/usds-futures-stp-faq.txt`; `raw/legacy/um-new-algo-order.txt`.
- Verdict: VERIFIED (by documentation; the STP FAQ predates the 2025-12-09 Algo Service move, but the post-move New Algo Order page states the same rule; never probed with orders)
- Consequence for the plan: C-21 stands and now rests on a documented basis. Send `selfTradePreventionMode` explicitly on every algo order, with protective stops at EXPIRE_MAKER: the algo default NONE would let a stop trade against his own resting order. Give protective algo orders GTC (the default), because STP is void under FOK or GTX. Never amend a protective order (amend resets STP).
