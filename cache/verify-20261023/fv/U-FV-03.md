# U-FV-03: Is there a dedicated Binance options demo (testnet) host?

- Plan: C:/Users/NSDAA/CRYPTO/.cache/fv-design/PLAN.md lines 2224 (U-FV-3)
- Verdict: VERIFIED
- Accessed: 2026-10-23

## Question

Is there a dedicated Binance options demo (testnet) host?

## Answer

Yes: the options General Info page names https://demo-fapi.binance.com as the options testnet REST base (shared demo-fapi host) and demo-fstream /public, /market, /private for WebSocket.

## Sources (official; quotes of at most 25 words)

- URL: https://developers.binance.com/docs/derivatives/options-trading/general-info
  - Quote: "The REST base url for testnet is https://demo-fapi.binance.com ... users can use this API key directly for testnet options trading."
  - Source date / kind: developer docs; accessed 2026-10-23

## What it changes in the plan

None (drills stay on the real account, MV Q21). FV13 fixtures may record from demo-fapi; the research doubt that the host 'looks copied' is answered.
