# U-FV-11: Does Bybit charge a settlement fee on USDT expiry (dated) futures: 0.05 % or none?

- Plan: C:/Users/NSDAA/CRYPTO/.cache/fv-design/PLAN.md lines 814, 2232 (U-FV-11)
- Verdict: VERIFIED
- Accessed: 2026-10-23

## Question

Does Bybit charge a settlement fee on USDT expiry (dated) futures: 0.05 % or none?

## Answer

None: LIVE deliveryFeeRate is "0" on all 40 USDT LinearFutures; it is "0.0005" on the 4 InverseFutures. The help FAQ's 0.05 % matches the inverse product.

## Sources (official; quotes of at most 25 words)

- URL: https://api.bybit.com/v5/market/instruments-info?category=linear&limit=1000
  - Quote: "BTCUSDT-25DEC26 LinearFutures deliveryFeeRate "0" (all 40 USDT LinearFutures: "0")"
  - Source date / kind: LIVE keyless read 2026-10-23; accessed 2026-10-23
- URL: https://api.bybit.com/v5/market/instruments-info?category=inverse&limit=1000
  - Quote: "BTCUSDZ26 InverseFutures deliveryFeeRate "0.0005""
  - Source date / kind: LIVE keyless read 2026-10-23; accessed 2026-10-23

## What it changes in the plan

814: keep reading deliveryFeeRate; it gives 0 for USDT dated and 0.0005 for inverse; the 0.0005 fallback applies only when the field is absent.
