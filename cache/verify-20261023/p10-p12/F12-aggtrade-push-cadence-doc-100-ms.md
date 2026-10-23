# F12 aggTrade push cadence (DOC 100 ms)

| Field | Value |
|---|---|
| Verdict | VERIFIED (documented 100 ms; the live cadence is measured on the OP5 tape) |
| Plan line(s) | P10 PLAN:2424 |
| Plans | P10 = C:/Users/NSDAA/CRYPTO/.cache/p10-design/PLAN.md; P12 = C:/Users/NSDAA/CRYPTO/.cache/p12-design/PLAN.md |
| Access date | 2026-10-23 |
| Lane | D (P10 and P12) |

## Question

Does the USD-M aggTrade stream aggregate and push every 100 ms?

## Answer

Yes for the documented figure: fills with the same price and taking side are aggregated every 100 ms. The live cadence (LIVE E - T 110-150 ms, n = 119) is ours to measure. The nq field (quantity without RPI orders) exists in the live stream from 2025-12-31.

## Sources (official only, unless labelled)

1. https://developers.binance.com/docs/derivatives/usds-margined-futures/websocket-market-streams/Aggregate-Trade-Streams
   - Quote (words: 12): "aggregated for fills with same price and taking side every 100 milliseconds"
   - Note: seen in the official page's indexed text; the direct fetch returned only the docs shell
   - Accessed: 2026-10-23
2. https://developers.binance.com/docs/derivatives/change-log
   - Quote (words: 11): "Effective on 2025-12-31, field nq will be available in <symbol>@aggTrade stream."
   - Note: entry 2025-12-29
   - Accessed: 2026-10-23

## What it changes in the plan

None.
