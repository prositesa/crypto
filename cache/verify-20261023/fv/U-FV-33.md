# U-FV-33: Is there a Kraken API read that shows whether an account is unified or portfolio-margined?

- Plan: C:/Users/NSDAA/CRYPTO/.cache/fv-design/PLAN.md lines 371-372, 1241-1243, 2254 (U-FV-33)
- Verdict: VERIFIED
- Accessed: 2026-10-23

## Question

Is there a Kraken API read that shows whether an account is unified or portfolio-margined?

## Answer

Yes for unified: the authenticated futures WebSocket 'balances' feed carries flex_futures.unified_balances (true/false) and a portfolio_margin_breakdown map. The REST /portfolio-margining/parameters endpoint is pre-prod only and has no account-status field.

## Sources (official; quotes of at most 25 words)

- URL: https://docs.kraken.com/exchange/api-reference/futures-websocket/balances
  - Quote: "True if the user has unified balances enabled, false if not."
  - Source date / kind: developer docs, balances feed (unified_balances); accessed 2026-10-23
- URL: https://docs.kraken.com/api-reference/account-information/get-portfolio-margin-parameters
  - Quote: "Note: This is currently available exclusively in the Kraken pre-prod environments."
  - Source date / kind: developer docs; accessed 2026-10-23

## What it changes in the plan

H-FV9 and the ACCOUNT_MODE item can use a real read: sbox subscribes to the signed futures balances feed (wss futures.kraken.com/ws/v1) and alarms on unified_balances = true or a non-empty portfolio_margin_breakdown on MAIN; his confirmation becomes the fallback only.
