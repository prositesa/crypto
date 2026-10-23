# U-FV-35b: What are the Binance listen-token lifetimes and renewal rules (margin listenToken, options listenKey)?

- Plan: C:/Users/NSDAA/CRYPTO/.cache/fv-design/PLAN.md lines 1100, 1111, 2256 (U-FV-35)
- Verdict: VERIFIED
- Accessed: 2026-10-23

## Question

What are the Binance listen-token lifetimes and renewal rules (margin listenToken, options listenKey)?

## Answer

Margin: POST /sapi/v1/userListenToken, default and maximum validity 24 h, renewed by creating a new token before expiry and resubscribing. Options: POST /eapi/v1/listenKey, stream closes after 60 minutes without a keepalive (PUT).

## Sources (official; quotes of at most 25 words)

- URL: https://developers.binance.com/docs/margin_trading/trade-data-stream/Listen-Token-Websocket-API
  - Quote: "Default and maximum validity are both 24 hours."
  - Source date / kind: developer docs; accessed 2026-10-23
- URL: https://developers.binance.com/docs/derivatives/options-trading/user-data-streams/Start-User-Data-Stream
  - Quote: "The stream will close after 60 minutes unless a keepalive is sent."
  - Source date / kind: developer docs; accessed 2026-10-23

## What it changes in the plan

None; 1100/1111 are confirmed (renew well inside 24 h and 60 min).
