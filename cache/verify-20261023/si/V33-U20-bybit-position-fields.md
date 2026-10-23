# V33: Bybit position fields and margin mode

- Plan: C:/Users/NSDAA/CRYPTO/.cache/si-design/PLAN.md
- Plan line(s): 3393
- Unverified item: U20
- Access date: 2026-10-23

## Question
Bybit equivalents for the guard view (position list fields, leverage, margin mode).

## Answer
GET /v5/position/list returns size, side, avgPrice, positionValue, leverage, markPrice, liqPrice (real for isolated), positionIM, positionMM, bustPrice, positionBalance, tpslMode and more. tradeMode is deprecated and always 0; the margin mode is read from Get Account Info.

## Sources (official, accessed 2026-10-23)
- https://bybit-exchange.github.io/docs/v5/position : "always 0, check Get Account Info to know the margin mode"

## Verdict
VERIFIED

## What it changes in the plan
No correction. SI6 and FakeBybit should take the margin mode from account info, never from tradeMode.
