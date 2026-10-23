# U-FV-08b: What is the Binance spot minimum notional (BTCUSDT)?

- Plan: C:/Users/NSDAA/CRYPTO/.cache/fv-design/PLAN.md lines 1073, 2229 (U-FV-8)
- Verdict: VERIFIED
- Accessed: 2026-10-23

## Question

What is the Binance spot minimum notional (BTCUSDT)?

## Answer

5 USDT, applied to market orders too (NOTIONAL filter). Other pairs are read per pair by FV13.

## Sources (official; quotes of at most 25 words)

- URL: https://api.binance.com/api/v3/exchangeInfo?symbol=BTCUSDT
  - Quote: ""filterType":"NOTIONAL","minNotional":"5.00000000","applyMinToMarket":true"
  - Source date / kind: LIVE keyless read 2026-10-23; accessed 2026-10-23

## What it changes in the plan

None; line 1073 is confirmed for BTCUSDT.
