# U-FV-20: In which currency do OKX X-Perps settle?

- Plan: C:/Users/NSDAA/CRYPTO/.cache/fv-design/PLAN.md lines 2241 (U-FV-20)
- Verdict: VERIFIED
- Accessed: 2026-10-23

## Question

In which currency do OKX X-Perps settle?

## Answer

X-Perps are USD-margined (USD_UM) FUTURES (LIVE: 248 rows with ruleType xperp, settleCcy USD, e.g. BTC-USD_UM_XPERP-310404); for USD_UM the settlement and margin currency is USDⓈ = the account's settleCcy (USD, USDC or USDG). The spec page says they are cash settled.

## Sources (official; quotes of at most 25 words)

- URL: https://www.okx.com/docs-v5/en/
  - Quote: "USDⓈ represents USD and multiple USD stable coins, like USDC, USDG."
  - Source date / kind: API docs, contract naming note; accessed 2026-10-23
- URL: https://www.okx.com/api/v5/public/instruments?instType=FUTURES
  - Quote: ""instId":"BTC-USD_UM_XPERP-310404","settleCcy":"USD","ruleType":"xperp""
  - Source date / kind: LIVE keyless read 2026-10-23; accessed 2026-10-23
- URL: https://www.okx.com/help/x-perps-contract-specifications
  - Quote: "The Contracts are cash settled."
  - Source date / kind: help center, updated 2026-10-22/23; accessed 2026-10-23

## What it changes in the plan

None; the USDⓈ pool rule (816-817) is the right rule; the pool currency is his settleCcy choice.
