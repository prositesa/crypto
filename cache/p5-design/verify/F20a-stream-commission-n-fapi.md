# F20a Stream commission `n` on USD-M: per fill or cumulative

- Plan lines: `.cache/p5-design/PLAN.md:2004` ("whether the stream commission n is per fill or cumulative"), switch N_COMMISSION_SEMANTICS `:1260`, D10 `:882`.
- Question: in a USD-M ORDER_TRADE_UPDATE, is `n` the commission of this one fill (trade) or the order's running total?
- Answer: not stated for USD-M.
  - The USD-M Order Update example comments `n` as "Commission". The STP FAQ example says "Commission, will not push if no commission".
  - In the same payload, `z` is explicitly "Order Filled Accumulated Quantity" and `l` is "Order Last Filled Quantity". `rp` is "Realized Profit of the trade".
  - `n` carries no "accumulated" label, and the COIN-M page calls the same field "Commission of the trade" (F20b). Both point to per fill, but the USD-M text does not say it.
- Official URLs:
  - https://developers.binance.com/legacy-docs/derivatives/usds-margined-futures/user-data-streams/Event-Order-Update
  - https://developers.binance.com/en/docs/products/derivatives-trading-usds-futures/faq/stp-faq
- Quoted line: `"n":"0", // Commission, will not push if no commission` (USD-M STP FAQ, ORDER_TRADE_UPDATE example)
- Access date: 2026-10-23 (about 10:12 UTC)
- Evidence copies: `raw/legacy/um-event-order-update.txt`; `raw/legacy/um-stp-faq.txt` (line 92).
- Verdict: STILL UNVERIFIED
- Consequence for the plan: N_COMMISSION_SEMANTICS stays a switch, with default PER_FILL (consistent with F20b). The stream commission stays provisional and `userTrades.commission` is final (D10). An absent `n` means zero commission ("will not push if no commission").
