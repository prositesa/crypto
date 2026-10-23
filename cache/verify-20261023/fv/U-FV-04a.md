# U-FV-04a: Which Binance API-key flag covers Algo orders?

- Plan: C:/Users/NSDAA/CRYPTO/.cache/fv-design/PLAN.md lines 2225 (U-FV-4)
- Verdict: VERIFIED
- Accessed: 2026-10-23

## Question

Which Binance API-key flag covers Algo orders?

## Answer

Spot algo (VP/TWAP on api.binance.com) needs the Spot Trading permission; futures algo needs Futures Trading Permission (classic account) or Portfolio Margin Trading Permission.

## Sources (official; quotes of at most 25 words)

- URL: https://developers.binance.com/docs/algo/spot-algo/Time-Weighted-Average-Price-New-Order
  - Quote: "You need to enable the Spot Trading permission for the API key requesting this endpoint."
  - Source date / kind: developer docs (spot algo page); accessed 2026-10-23
- URL: https://developers.binance.com/docs/algo/future-algo/Time-Weighted-Average-Price-New-Order
  - Quote: "Futures Trading Permission — for Classic Trading Account mode"
  - Source date / kind: developer docs (futures algo page); accessed 2026-10-23

## What it changes in the plan

The key flags cannot block algo: enableFutures (already ON) opens futures algo and the spot flag opens spot algo. The sbox allow-list refusal of /sapi/v1/algo/* by name is the only barrier and must stay.
