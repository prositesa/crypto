# U-FV-32: Do Binance's 'pay spot fees / margin interest with BNB' toggles exist in the SAPI, and can they be read?

- Plan: C:/Users/NSDAA/CRYPTO/.cache/fv-design/PLAN.md lines 688-692, 2194, 2253 (U-FV-32)
- Verdict: VERIFIED
- Accessed: 2026-10-23

## Question

Do Binance's 'pay spot fees / margin interest with BNB' toggles exist in the SAPI, and can they be read?

## Answer

Yes: POST /sapi/v1/bnbBurn (spotBNBBurn, interestBNBBurn; signed) toggles them and GET /sapi/v1/bnbBurn returns the status (changelog 2020-11-10).

## Sources (official; quotes of at most 25 words)

- URL: https://developers.binance.com/docs/wallet/asset/Toggle-BNB-Burn-On-Spot-Trade-And-Margin-Interest
  - Quote: "Determines whether to use BNB to pay for margin loan's interest"
  - Source date / kind: developer docs (interestBNBBurn); accessed 2026-10-23
- URL: https://developers.binance.com/docs/margin_trading/change-log
  - Quote: "GET /sapi/v1/bnbBurn to get BNB Burn status."
  - Source date / kind: changelog entry 2020-11-10; accessed 2026-10-23

## What it changes in the plan

The fact is no longer reviewer-only: sbox's ACCOUNT_MODE read is GET /sapi/v1/bnbBurn (signed, read-only); the allow-list must refuse POST /sapi/v1/bnbBurn.
