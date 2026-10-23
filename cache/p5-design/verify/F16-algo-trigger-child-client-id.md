# F16 The clientOrderId form of the engine order created when an algo order triggers

- Plan lines: `.cache/p5-design/PLAN.md:1999` ("The algo-trigger child clientOrderId form"), switch ALGO_TRIGGER_CLIENT_ID_FORM `:1260`.
- Question: when an algo order triggers and Binance places an order in the matching engine, what is that order's `clientOrderId` (equal to `clientAlgoId`, derived from it, or random)?
- Answer: not documented. The pages define only these identifiers:
  - ALGO_UPDATE: `caid` ("Client Algo Id"), `aid` ("Algo Id") and `ai` ("order id", the engine order id);
  - `ap`, `aq` and `act`, "only display when order is triggered and placed in matching engine";
  - Query Algo Order and Current All Algo Open Orders: `actualOrderId`, `actualPrice`, `actualType` and `actualQty`.

  No page gives the engine order's clientOrderId.
- Official URLs:
  - https://developers.binance.com/legacy-docs/derivatives/usds-margined-futures/trade/rest-api/Query-Algo-Order
  - https://developers.binance.com/legacy-docs/derivatives/usds-margined-futures/user-data-streams/Event-Algo-Order-Update
- Quoted line: `"actualOrderId": "", // "" if not triggered; orderId if triggered` (Query Algo Order, response example)
- Access date: 2026-10-23 (about 10:12 UTC)
- Evidence copies: `raw/legacy/um-query-algo-order.txt`; `raw/legacy/um-event-algo-order-update.txt`; `raw/legacy/um-current-all-algo-open-orders.txt`.
- Verdict: STILL UNVERIFIED
- Consequence for the plan: link a triggered stop to its engine order by `ai` / `actualOrderId` (the numeric orderId), never by the engine order's clientOrderId. Ownership of that engine order comes from the algo row (our `caid`), not from a cid regex. Keep the ALGO_TRIGGER_CLIENT_ID_FORM switch. If the engine order's `c` matches no own prefix, it must still not be classed FOREIGN when its orderId equals a known `actualOrderId`.
