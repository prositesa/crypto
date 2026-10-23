# P17-18 Auto-cancel of a closePosition stop after a TP closes the position

- Plan line(s): .cache/p17-design/PLAN.md :1852
- Plan text: :1852 "Whether a closePosition stop is auto-cancelled after a TP closes the position"
- Question: Does Binance cancel a resting closePosition algo stop when the position is closed by another order?
- Answer: The API documentation is silent. Binance help pages say TP/SL set in the app's position or strategy-order UI is cancelled when the position closes, but that is a UI feature, not the API algo order we place.
- Sources (official; accessed 2026-10-23):
  - https://developers.binance.com/legacy-docs/derivatives/usds-margined-futures/trade/rest-api/New-Algo-Order
    Quote: "Cannot be used with quantity paremeter"
- Date: 2026-10-23
- Verdict: NOT WEB-VERIFIABLE (needs the DR-9-V minimal live drill)
- What it changes in the plan: None; S6 keeps cancelling orphans by id.
