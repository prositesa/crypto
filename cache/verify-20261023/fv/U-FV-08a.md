# U-FV-08a: What price triggers a Binance spot STOP_LOSS?

- Plan: C:/Users/NSDAA/CRYPTO/.cache/fv-design/PLAN.md lines 1000, 2229 (U-FV-8)
- Verdict: VERIFIED
- Accessed: 2026-10-23

## Question

What price triggers a Binance spot STOP_LOSS?

## Answer

A trade (last traded price) reaching the stopPrice; the OCO rules state the order against the Last Traded Price.

## Sources (official; quotes of at most 25 words)

- URL: https://developers.binance.com/docs/binance-spot-api-docs/faqs/trailing-stop-faq
  - Quote: "When a trade is equal to, or surpasses, the stopPrice the order starts tracking price changes immediately"
  - Source date / kind: developer docs; accessed 2026-10-23
- URL: https://developers.binance.com/docs/binance-spot-api-docs/rest-api/trading-endpoints
  - Quote: "LIMIT_MAKER/TAKE_PROFIT_LIMIT price > Last Traded Price > STOP_LOSS/STOP_LOSS_LIMIT stopPrice"
  - Source date / kind: developer docs, OCO rules; accessed 2026-10-23

## What it changes in the plan

None; line 1000 ('spot triggers on last price') is confirmed; D-SPOT3 still records it.
