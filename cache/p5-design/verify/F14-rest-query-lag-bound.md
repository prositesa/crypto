# F14 A bound on the REST query lag after an accept (RC-A12)

- Plan lines: `.cache/p5-design/PLAN.md:1995` ("The REST query lag bound after an accept (RC-A12)"), O17 ABSENT rule `:692`, fault QUERY_LAG `:1259`.
- Question: does Binance publish a maximum delay between an accepted order and its visibility through REST queries (GET order, openOrders)?
- Answer: no bound is published. The USD-M and COIN-M User Data Streams pages (current and legacy) say only that RESTful endpoints may be delayed when markets are volatile. They recommend reading orders and positions from the WebSocket user data stream first. Separately, they state a per-connection ordering guarantee: messages of the same event type on one connection are strictly ordered by `T` and `E`.
- Official URLs:
  - https://developers.binance.com/en/docs/products/derivatives-trading-usds-futures/user-data-streams
  - https://developers.binance.com/en/docs/products/derivatives-trading-coin-futures/user-data-streams
- Quoted line: "RESTful endpoints may experience query delays under volatile market conditions" (User Data Streams, Connect)
- Access date: 2026-10-23 (about 10:05 UTC)
- Evidence copies: `raw/usds-futures-user-data-streams.md`; `raw/legacy/um-user-data-streams.txt`; `raw/legacy/cm-user-data-streams.txt`.
- Verdict: STILL UNVERIFIED (that a lag exists is documented; its size is not)
- Consequence for the plan: no change. ABSENT still requires the horizon plus settle window, two `-2013` reads at least 1 s apart, and the cross-reads (O17). QUERY_LAG stays in the fault plan. The documented ordering (strict per event type per connection) matches BX-STR-04's "ordered within a type only".
