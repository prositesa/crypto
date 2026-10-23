# F09 forceOrder snapshot: "latest" (stream page) against "largest" (change log 2026-04-10)

| Field | Value |
|---|---|
| Verdict | STILL UNVERIFIED |
| Plan line(s) | P10 PLAN:2422; P12 PLAN:80, 1498 |
| Plans | P10 = C:/Users/NSDAA/CRYPTO/.cache/p10-design/PLAN.md; P12 = C:/Users/NSDAA/CRYPTO/.cache/p12-design/PLAN.md |
| Access date | 2026-10-23 |
| Lane | D (P10 and P12) |

## Question

Within each 1000 ms, does the liquidation stream push the latest or the largest liquidation per symbol?

## Answer

The conflict described in the plans is real and still present on 2026-10-23: both the USD-M and COIN-M liquidation stream pages say 'latest', while the change log of 2026-04-10 says the text was changed to 'largest'. No official document resolves it.

## Sources (official only, unless labelled)

1. https://developers.binance.com/docs/derivatives/usds-margined-futures/websocket-market-streams/All-Market-Liquidation-Order-Streams
   - Quote (words: 16): "For each symbol，only the latest one liquidation order within 1000ms will be pushed as the snapshot."
   - Note: same sentence on the COIN-M page
   - Accessed: 2026-10-23
2. https://developers.binance.com/docs/derivatives/change-log
   - Quote (words: 16): "changed "only the latest one liquidation order" to "only the largest one liquidation order" within 1000ms"
   - Note: entry 2026-04-10, effective 2026-04-14
   - Accessed: 2026-10-23

## What it changes in the plan

None; the stream stays a SAMPLE either way and the tape count/size test before V6 thresholds remains the settling step.
