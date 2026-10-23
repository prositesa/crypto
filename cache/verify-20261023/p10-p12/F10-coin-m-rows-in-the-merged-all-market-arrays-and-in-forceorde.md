# F10 COIN-M rows in the merged all-market arrays and in forceOrder

| Field | Value |
|---|---|
| Verdict | VERIFIED |
| Plan line(s) | P10 PLAN:2423, 936, 1000 |
| Plans | P10 = C:/Users/NSDAA/CRYPTO/.cache/p10-design/PLAN.md; P12 = C:/Users/NSDAA/CRYPTO/.cache/p12-design/PLAN.md |
| Access date | 2026-10-23 |
| Lane | D (P10 and P12) |

## Question

Do the fstream all-market arrays, including !forceOrder@arr, carry COIN-M rows, distinguished by st?

## Answer

Yes. The CM-UM integration notice (effective 2026-06-30) says both UM and CM symbols are received on the all-market array streams including !forceOrder@arr, !ticker@arr, !miniTicker@arr, !bookTicker and !contractInfo, and that st = 1 is UM and st = 2 is CM; the liquidation stream page lists st and ps as post-migration fields. For !markPrice@arr the notice adds st but does not list it under the merged-array sentence; LIVE already showed st = 2 rows there.

## Sources (official only, unless labelled)

1. https://developers.binance.com/en/docs/products/derivatives-trading-coin-futures/Important-CM-UM-Integration-Notice
   - Quote (words: 8): "both UM and CM symbols will be received"
   - Note: for the !*@arr streams
   - Accessed: 2026-10-23
2. https://developers.binance.com/docs/derivatives/usds-margined-futures/websocket-market-streams/All-Market-Liquidation-Order-Streams
   - Quote (words: 11): "(After CM migration) Symbol type: 1 = UM, 2 = CM"
   - Note: field st
   - Accessed: 2026-10-23

## What it changes in the plan

None; the OP4 decoder goldens (P10 PLAN:1000) and the (st, s, T) dedupe key stand.
