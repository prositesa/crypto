# U-FV-30: Does Binance COIN-M (dstream) need the routed /public, /market, /private URLs like USD-M fstream?

- Plan: C:/Users/NSDAA/CRYPTO/.cache/fv-design/PLAN.md lines 2251 (U-FV-30), 171 (K-FV17)
- Verdict: VERIFIED
- Accessed: 2026-10-23

## Question

Does Binance COIN-M (dstream) need the routed /public, /market, /private URLs like USD-M fstream?

## Answer

No: the COIN-M stream pages still give wss://dstream.binance.com with /ws and /stream paths, and the derivatives changelog has no COIN-M routed-path or decommission entry (the 2026-03-05 URL PATH entry is USD-M only).

## Sources (official; quotes of at most 25 words)

- URL: https://developers.binance.com/docs/derivatives/coin-margined-futures/websocket-market-streams
  - Quote: "wss://dstream.binance.com/ws/{symbol}@aggTrade"
  - Source date / kind: developer docs; accessed 2026-10-23
- URL: https://developers.binance.com/docs/derivatives/change-log
  - Quote: "Added URL PATH section to all websocket market stream pages."
  - Source date / kind: changelog entry 2026-03-05 (USD-M section); accessed 2026-10-23

## What it changes in the plan

H-FV2's remaining dstream check can be closed (re-read the page at build time).
