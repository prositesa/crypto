# F20b Stream commission `n` on COIN-M: per fill or cumulative

- Plan lines: `.cache/p5-design/PLAN.md:2004`, switch N_COMMISSION_SEMANTICS `:1260`, D10 `:882`.
- Question: in a COIN-M ORDER_TRADE_UPDATE, is `n` the commission of this fill or the order's running total?
- Answer: per trade (per fill). The COIN-M Order Update payload comments say "Commission of the trade" for `n`, and "Commission Asset of the trade" for `N` (the coin on COIN-M).
- Official URL: https://developers.binance.com/legacy-docs/derivatives/coin-margined-futures/user-data-streams/Event-Order-Update
- Quoted line: "Commission of the trade, will not push if no commission" (COIN-M Event: Order Update, comment on `n`)
- Access date: 2026-10-23 (about 10:12 UTC)
- Evidence copies: `raw/legacy/cm-event-order-update.txt` (line 144).
- Verdict: VERIFIED (for dapi)
- Consequence for the plan: on DAPI, N_COMMISSION_SEMANTICS = PER_FILL is documented. Sum `n` over fills for the provisional total; `userTrades` stays final (D10). The commission asset is the margin coin (BTC for BTCUSD_PERP).
