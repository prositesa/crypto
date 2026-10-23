# U-FV-24: Kraken spot margin leverage: WebSocket maximum 5 versus REST 10?

- Plan: C:/Users/NSDAA/CRYPTO/.cache/fv-design/PLAN.md lines 2245 (U-FV-24)
- Verdict: STILL UNVERIFIED
- Accessed: 2026-10-23

## Question

Kraken spot margin leverage: WebSocket maximum 5 versus REST 10?

## Answer

The conflict is confirmed, not resolved: WS v2 add_order says maximum leverage 5; LIVE AssetPairs XBTUSD lists leverage 2..10.

## Sources (official; quotes of at most 25 words)

- URL: https://docs.kraken.com/api/docs/websocket-v2/add_order
  - Quote: "Funds the order on margin using the maximum leverage for the pair (maximum is leverage of 5)."
  - Source date / kind: developer docs; accessed 2026-10-23
- URL: https://api.kraken.com/0/public/AssetPairs?pair=XBTUSD
  - Quote: "leverage_buy [2,3,4,5,6,7,8,9,10]"
  - Source date / kind: LIVE keyless read 2026-10-23; accessed 2026-10-23

## What it changes in the plan

None (REST only; Kraken margin stays refused, cross-scope).
