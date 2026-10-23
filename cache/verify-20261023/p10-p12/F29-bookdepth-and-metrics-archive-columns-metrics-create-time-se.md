# F29 bookDepth and metrics archive columns; metrics create_time semantics

| Field | Value |
|---|---|
| Verdict | STILL UNVERIFIED |
| Plan line(s) | P12 PLAN:618, 1502, 208, 593 |
| Plans | P10 = C:/Users/NSDAA/CRYPTO/.cache/p10-design/PLAN.md; P12 = C:/Users/NSDAA/CRYPTO/.cache/p12-design/PLAN.md |
| Access date | 2026-10-23 |
| Lane | D (P10 and P12) |

## Question

Which columns do the archive bookDepth and metrics files carry, and what does create_time mean?

## Answer

The official binance-public-data README documents columns for klines, trades and aggTrades only; it has no section for bookDepth or metrics. Reading a header needs a file download, which this lane may not do without the user's approval.

## Sources (official only, unless labelled)

1. https://github.com/binance/binance-public-data
   - Note: README searched: no bookDepth or metrics column list
   - Accessed: 2026-10-23

## What it changes in the plan

None; the BT5 header check on the first approved file stays, and so does the create_time + 900 s rule until then.
