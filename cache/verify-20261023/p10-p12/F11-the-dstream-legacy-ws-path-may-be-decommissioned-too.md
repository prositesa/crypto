# F11 The dstream legacy /ws path may be decommissioned too

| Field | Value |
|---|---|
| Verdict | CONTRADICTED |
| Plan line(s) | P12 PLAN:1497, 846, 849 |
| Plans | P10 = C:/Users/NSDAA/CRYPTO/.cache/p10-design/PLAN.md; P12 = C:/Users/NSDAA/CRYPTO/.cache/p12-design/PLAN.md |
| Access date | 2026-10-23 |
| Lane | D (P10 and P12) |

## Question

Was the COIN-M dstream /ws path decommissioned along with the USD-M legacy URLs?

## Answer

No, as documented on 2026-10-23. The decommission notice names only wss://fstream.binance.com/ws and /stream. The COIN-M stream pages still give wss://dstream.binance.com/ws/... and /stream?streams=... with no /public or /market routed path, and no change-log entry announces a dstream decommission. The CM-UM notice says dstream and fstream deliver the same merged content. Corrected fact: dstream /ws is the documented live path, it has no routed path, and its all-market arrays duplicate fstream /market.

## Sources (official only, unless labelled)

1. https://developers.binance.com/docs/derivatives/coin-margined-futures/websocket-market-streams/All-Market-Liquidation-Order-Streams
   - Quote (words: 1): "wss://dstream.binance.com/ws/{symbol}@forceOrder"
   - Note: raw-stream URL pattern on the COIN-M page; no URL PATH section
   - Accessed: 2026-10-23
2. https://developers.binance.com/docs/derivatives/usds-margined-futures/websocket-market-streams/Important-WebSocket-Change-Notice
   - Quote (words: 7): "Legacy URLs will remain available until 2026-04-23."
   - Note: the notice names fstream only
   - Accessed: 2026-10-23
3. https://developers.binance.com/en/docs/products/derivatives-trading-coin-futures/Important-CM-UM-Integration-Notice
   - Quote (words: 12): "both fstream and dstream deliver the same merged UM + CM content."
   - Accessed: 2026-10-23

## Corrected fact

as documented on 2026-10-23, dstream /ws (and /stream) is NOT decommissioned: Binance's decommission notice covers fstream only, the COIN-M pages still give wss://dstream.binance.com/ws/... with no routed /public or /market path, and dstream's all-market arrays carry the same merged UM+CM content as fstream /market.

## What it changes in the plan

Task text to change (P12): PLAN:1497 (the row and 'BT4 uses the routed paths') and BT4 PLAN:846 ('plus the dapi liquidation stream on its routed path': dstream has no routed path; its documented path is /ws or /stream) and PLAN:849 ('from both hosts, deduped': both hosts carry the same merged array, so one fstream /market subscription suffices, as in P10 P0-2 PLAN:660 and PLAN:431; a dstream /ws subscription is only an optional redundant copy). The router tape (F08) remains the live confirmation.
