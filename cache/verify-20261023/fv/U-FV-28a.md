# U-FV-28a: Do all legs of one expiry settle at ONE venue price (Bybit, OKX, Binance)?

- Plan: C:/Users/NSDAA/CRYPTO/.cache/fv-design/PLAN.md lines 2249 (U-FV-28)
- Verdict: VERIFIED
- Accessed: 2026-10-23

## Question

Do all legs of one expiry settle at ONE venue price (Bybit, OKX, Binance)?

## Answer

Yes in the public settlement records: Bybit BTC 23OCT26 all symbols 81706.82549082; OKX BTC-USD 20 expiries, each one px; Binance BTCUSDT 261023 one realStrikePrice (81711.749), 261022 one (82268.62).

## Sources (official; quotes of at most 25 words)

- URL: https://api.bybit.com/v5/market/delivery-price?category=option&baseCoin=BTC&limit=200
  - Quote: "deliveryPrice 81706.82549082 for every 23OCT26 symbol (counted)"
  - Source date / kind: LIVE keyless read 2026-10-23; accessed 2026-10-23
- URL: https://www.okx.com/api/v5/public/delivery-exercise-history?instType=OPTION&instFamily=BTC-USD&limit=20
  - Quote: "20 expiries, max distinct px per expiry = 1 (counted)"
  - Source date / kind: LIVE keyless read 2026-10-23; accessed 2026-10-23
- URL: https://eapi.binance.com/eapi/v1/exerciseHistory?underlying=BTCUSDT&limit=100
  - Quote: "261023: realStrikePrice 81711.749 for all symbols (counted)"
  - Source date / kind: LIVE keyless read 2026-10-23; accessed 2026-10-23

## What it changes in the plan

For these three venues the D-OPT2 evidence exists in public records; the plan owner may lift the T - 7,200 s close rule for them after D-OPT2 confirms on his account.
