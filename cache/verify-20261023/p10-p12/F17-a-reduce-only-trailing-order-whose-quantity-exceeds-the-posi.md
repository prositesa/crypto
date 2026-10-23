# F17 A reduce-only trailing order whose quantity exceeds the position after partial TPs

| Field | Value |
|---|---|
| Verdict | STILL UNVERIFIED |
| Plan line(s) | P10 PLAN:2428 |
| Plans | P10 = C:/Users/NSDAA/CRYPTO/.cache/p10-design/PLAN.md; P12 = C:/Users/NSDAA/CRYPTO/.cache/p12-design/PLAN.md |
| Access date | 2026-10-23 |
| Lane | D (P10 and P12) |

## Question

What happens to a reduce-only TRAILING_STOP_MARKET whose quantity exceeds the remaining position at trigger?

## Answer

Not documented for the trigger moment. The failed-orders FAQ says a reduce-only order opposite to the position whose size exceeds it and fails the margin check may be rejected, that lower-priority reduce-only limit orders can be cancelled, and that market and stop-market reduce-only orders have the highest priority.

## Sources (official only, unless labelled)

1. https://www.binance.com/en/support/faq/summary-of-failed-orders-in-binance-futures-360039707291
   - Quote (words: 20): "The order is in the opposite direction and the order size exceeds the open position and fails the margin check;"
   - Note: updated 2026-04-07
   - Accessed: 2026-10-23

## What it changes in the plan

None; OP16's SimExchange should model reject-or-clip as a parameter until the P5 probe decides.
