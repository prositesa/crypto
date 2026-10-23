# F19 The final status of a partially filled MARKET order

- Plan lines: `.cache/p5-design/PLAN.md:2004` ("The partial-MARKET final status"), switch PARTIAL_MARKET_FINAL_STATUS `:1260`, O7 `:682`.
- Question: when a MARKET order fills only partly (book exhausted, price-band or other limit), what is its final `X` status: EXPIRED, CANCELED, or FILLED with a smaller quantity?
- Answer: not stated outright.
  - The ORDER_TRADE_UPDATE Expiry Reason list (USD-M and COIN-M) has value 9: "Market order could not be filled completely, remaining quantity is canceled". Because `er` is the "Expiry Reason" field, this implies an EXPIRED terminal state, but no page says "X = EXPIRED" for it.
  - New Order says that with `newOrderRespType=RESULT` "MARKET order: the final FILLED result of the order will be return directly". It does not cover a partial fill.
- Official URLs:
  - https://developers.binance.com/en/docs/products/derivatives-trading-usds-futures/user-data-streams (Expiry Reason)
  - https://developers.binance.com/legacy-docs/derivatives/usds-margined-futures/user-data-streams/Event-Order-Update
  - https://developers.binance.com/legacy-docs/derivatives/usds-margined-futures/trade/rest-api (New Order notes)
- Quoted line: "9: Market order could not be filled completely, remaining quantity is canceled" (Event: Order Update, Expiry Reason)
- Access date: 2026-10-23 (about 10:10 UTC)
- Evidence copies: `raw/usds-futures-user-data-streams.md`; `raw/legacy/um-event-order-update.txt`; `raw/legacy/cm-event-order-update.txt`; `raw/legacy/um-new-order.txt` (line 63).
- Verdict: STILL UNVERIFIED (strong documentary hint: EXPIRED with `er=9`)
- Consequence for the plan: set the PARTIAL_MARKET_FINAL_STATUS default to EXPIRED with `er=9`. O7 already makes EXPIRED with `cum_qty > 0` a terminal partial and releases the unfilled reservation. Still accept CANCELED and EXPIRED_IN_MATCH as terminal, and never wait for FILLED on a partial MARKET.
