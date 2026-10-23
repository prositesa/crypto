# F28 Exchange-internal algo trigger latency (50 / 3000 ms)

| Field | Value |
|---|---|
| Verdict | NOT WEB-VERIFIABLE (needs CONTROLLED LIVE stop fills against their timestamps) |
| Plan line(s) | P12 PLAN:429, 1507 |
| Plans | P10 = C:/Users/NSDAA/CRYPTO/.cache/p10-design/PLAN.md; P12 = C:/Users/NSDAA/CRYPTO/.cache/p12-design/PLAN.md |
| Access date | 2026-10-23 |
| Lane | D (P10 and P12) |

## Question

How long does Binance take from the trigger condition to the order reaching the matching engine?

## Answer

Binance publishes no figure; the migration notice only promised no latency increase.

## Sources (official only, unless labelled)

1. https://developers.binance.com/docs/derivatives/change-log
   - Quote (words: 9): "There should be no latency increase in order triggering."
   - Note: entry 2025-11-06
   - Accessed: 2026-10-23

## What it changes in the plan

None.
