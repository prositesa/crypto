# F08 Deployed recorder = repo copy; router liquidations/um empty and cm holding merged events

| Field | Value |
|---|---|
| Verdict | NOT WEB-VERIFIABLE (needs `ls -la /data/tape/liquidations/*` on the router, a labelled user command, P0-2 / Q1) |
| Plan line(s) | P10 PLAN:2421; P12 PLAN:88, 1496 |
| Plans | P10 = C:/Users/NSDAA/CRYPTO/.cache/p10-design/PLAN.md; P12 = C:/Users/NSDAA/CRYPTO/.cache/p12-design/PLAN.md |
| Access date | 2026-10-23 |
| Lane | D (P10 and P12) |

## Question

Is the deployed recorder the repo copy, is its USD-M liquidation file empty, and does cm/ hold merged USD-M events?

## Answer

Only a look at /data/tape on the router settles it. The official documents make the hypothesis consistent: since 2026-04-23 the legacy fstream /ws path carries only /public streams and liquidations are a /market stream, so wss://fstream.binance.com/ws/!forceOrder@arr is expected to be silent; after the CM-UM integration dstream delivers the same merged UM+CM all-market arrays, so cm/ is expected to hold USD-M events too.

## Sources (official only, unless labelled)

1. https://developers.binance.com/docs/derivatives/usds-margined-futures/websocket-market-streams/Important-WebSocket-Change-Notice
   - Quote (words: 16): "Legacy URLs will remain available until 2026-04-23. Channels under /market and /private will stop pushing data."
   - Note: the notice lists liquidations under Market
   - Accessed: 2026-10-23
2. https://developers.binance.com/en/docs/products/derivatives-trading-coin-futures/Important-CM-UM-Integration-Notice
   - Quote (words: 12): "both fstream and dstream deliver the same merged UM + CM content."
   - Accessed: 2026-10-23

## What it changes in the plan

None; P0-2 (P10 PLAN:660) stays as written.
