# F03 Where COIN-M algo order updates arrive (ALGO_UPDATE on dstream?)

- Plan lines: `.cache/p5-design/PLAN.md:164` ("no ALGO_UPDATE on dstream, so COIN-M protection is polled"), `:1997` ("the ALGO_UPDATE delivery"), `:1355` (COIN-M stream URL).
- Question: does a COIN-M algo (conditional) order produce an `ALGO_UPDATE` (or any event) on the COIN-M user data stream, and on which URL?
- Answer: not documented.
  - The COIN-M User Data Streams page lists only these events: MARGIN_CALL, ACCOUNT_UPDATE, ORDER_TRADE_UPDATE, ACCOUNT_CONFIG_UPDATE, STRATEGY_UPDATE, GRID_UPDATE (deprecated) and listenKeyExpired. There is no ALGO_UPDATE.
  - Every ALGO_UPDATE entry in the derivatives change log (2025-11-06, 2025-12-10, 2026-04-14, 2026-08-07, 2026-08-21) names USD-M or Portfolio Margin, never COIN-M.
  - The COIN-M stream URL is confirmed as `wss://dstream.binance.com/ws/<listenKey>`, with no `/private` route.
  - After a trigger, the order placed in the matching engine is an ordinary order, so it should appear as ORDER_TRADE_UPDATE. That is an inference: no page says it.
- Official URLs:
  - https://developers.binance.com/en/docs/products/derivatives-trading-coin-futures/user-data-streams
  - https://developers.binance.com/en/docs/products/caas/user-data-streams (routing table)
  - https://developers.binance.com/en/docs/products/derivatives-trading-coin-futures/change-log
- Quoted line: "COIN-M has no routed paths; its user data stream is a bare `/ws/<listenKey>`." (CAAS User Data Streams page)
- Access date: 2026-10-23 (about 10:05 UTC)
- Evidence copies: `raw/coin-futures-user-data-streams.md`; `raw/llms-full-excerpts/caas-user-data-streams.txt`; `raw/legacy/cm-user-data-streams.txt`; `raw/coin-futures-change-log.md`.
- Verdict: STILL UNVERIFIED (no official page says where COIN-M algo updates arrive; their absence from the COIN-M event list was re-confirmed)
- Consequence for the plan: no change. Keep polling COIN-M protection with `recon.poll_s.coinm_algo = 10` per symbol with a position. Treat any DAPI ALGO_UPDATE that does arrive as a hint only. The stream URL rows at `:1354-1355` are re-confirmed.
