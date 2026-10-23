# U-FV-14: What price triggers a Bybit spot TP/SL or conditional order?

- Plan: C:/Users/NSDAA/CRYPTO/.cache/fv-design/PLAN.md lines 1001, 2235 (U-FV-14)
- Verdict: VERIFIED
- Accessed: 2026-10-23

## Question

What price triggers a Bybit spot TP/SL or conditional order?

## Answer

The last traded price; the API's triggerBy selector is valid only for linear and inverse.

## Sources (official; quotes of at most 25 words)

- URL: https://bybit-exchange.github.io/docs/v5/order/create-order
  - Quote: "Trigger price type, Conditional order param for Perps & Futures. ... Valid for linear & inverse."
  - Source date / kind: developer docs (triggerBy); accessed 2026-10-23
- URL: https://www.bybit.com/en/help-center/article/Introduction-to-Take-Profit-and-Stop-Loss-Spot-Trading
  - Quote: "a limit order will be placed once the Last Traded Price reaches the preset trigger price"
  - Source date / kind: help center, last updated 2026-10-08; accessed 2026-10-23

## What it changes in the plan

1001: spot trigger kind = last price (no selector); D-SPOT3 still records it.
