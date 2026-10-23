# I2 TRAILING_STOP_MARKET callbackRate maximum raised from 10 to 20

| Field | Value |
|---|---|
| Verdict | UPDATE (exchange limit changed; the plan's clamp stays valid) |
| Plan line(s) | P10 PLAN:1950, 2262 |
| Plans | P10 = C:/Users/NSDAA/CRYPTO/.cache/p10-design/PLAN.md; P12 = C:/Users/NSDAA/CRYPTO/.cache/p12-design/PLAN.md |
| Access date | 2026-10-23 |
| Lane | D (P10 and P12) |

## Question

Is the exchange maximum callbackRate still 10?

## Answer

No: since the 2026-10-23 change log the maximum is 20 on POST /fapi/v1/algoOrder, the WebSocket algoOrder.place and the Portfolio Margin algo endpoint. P10's clamp to 10 remains a valid, stricter internal bound.

## Sources (official only, unless labelled)

1. https://developers.binance.com/docs/derivatives/change-log
   - Quote (words: 14): "the maximum value of callbackRate for TRAILING_STOP_MARKET orders is updated from 10 to 20"
   - Note: entry 2026-10-23
   - Accessed: 2026-10-23

## What it changes in the plan

P10 PLAN:1950 and the mutation PLAN:2262 may keep 10 as a policy cap; if the cap is meant to equal the exchange maximum, it becomes 20 (read from the docs, not inferred).
