# F13 Publication lag of openInterestHist and the other 5m statistics

| Field | Value |
|---|---|
| Verdict | NOT WEB-VERIFIABLE (needs BT4 first_seen_ns / OP5 poll timestamps) |
| Plan line(s) | P10 PLAN:2425; P12 PLAN:1501, 206 |
| Plans | P10 = C:/Users/NSDAA/CRYPTO/.cache/p10-design/PLAN.md; P12 = C:/Users/NSDAA/CRYPTO/.cache/p12-design/PLAN.md |
| Access date | 2026-10-23 |
| Lane | D (P10 and P12) |

## Question

How long after the period end is a 5m statistics row published?

## Answer

Binance publishes no lag figure. The USD-M page adds two facts the poller needs: a period with no trades has no row and is never backfilled, and only the latest month is available (COIN-M: latest 30 days).

## Sources (official only, unless labelled)

1. https://developers.binance.com/docs/derivatives/usds-margined-futures/market-data/rest-api/Open-Interest-Statistics
   - Quote (words: 24): "A period with no trades has no record and is omitted from the response. Only the data of the latest 1 month is available."
   - Accessed: 2026-10-23

## What it changes in the plan

None to the 900 s rule; the gap logger must treat a missing 5m row in a no-trade period as expected, not as a recorder gap.
