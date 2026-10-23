# F30 Do archive aggTrades carry nq?

| Field | Value |
|---|---|
| Verdict | VERIFIED |
| Plan line(s) | P12 PLAN:1503, 456, 1050, 1369 |
| Plans | P10 = C:/Users/NSDAA/CRYPTO/.cache/p10-design/PLAN.md; P12 = C:/Users/NSDAA/CRYPTO/.cache/p12-design/PLAN.md |
| Access date | 2026-10-23 |
| Lane | D (P10 and P12) |

## Question

Does the data.binance.vision futures aggTrades file have an nq column?

## Answer

No, per the official README: futures aggTrades columns are aggregate trade id, price, quantity, first and last trade id, timestamp and buyer-is-maker. nq exists only in the live stream (from 2025-12-31, F12).

## Sources (official only, unless labelled)

1. https://github.com/binance/binance-public-data
   - Quote (words: 14): "Aggregate tradeId, Price, Quantity, First tradeId, Last tradeId, Timestamp, Was the buyer the maker"
   - Note: futures AggTrades column names
   - Accessed: 2026-10-23

## What it changes in the plan

P12 PLAN:1503 'until then the archive uses q, labelled' becomes permanent for archive data; the BT5 header check only confirms the parser.
