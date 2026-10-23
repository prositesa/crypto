# P17-34 The ACCOUNT_UPDATE field list (no liquidation price)

- Plan line(s): .cache/p17-design/PLAN.md :1885
- Plan text: :1885 "The ACCOUNT_UPDATE field list (no liquidation price as recalled)"
- Question: Which position fields does the USD-M Futures ACCOUNT_UPDATE event carry; is there a liquidation price?
- Answer: Top level e, E, T and a (m reason, B balances: a, wb, cw, bc; P positions: s, pa, ep, bep, cr, up, mt, iw, ps). There is no liquidation price. The REST position read GET /fapi/v3/positionRisk does return liquidationPrice.
- Sources (official; accessed 2026-10-23):
  - https://developers.binance.com/legacy-docs/derivatives/usds-margined-futures/user-data-streams/Event-Balance-and-Position-Update
    Quote: ""bep":"0", // breakeven price"
  - https://developers.binance.com/legacy-docs/derivatives/usds-margined-futures/trade/rest-api/Position-Information-V3
    Quote: ""liquidationPrice": "0", // liquidation price"
- Date: 2026-10-23
- Verdict: VERIFIED
- What it changes in the plan: FN3: the event parser must not expect a liquidation price; the portal takes it from positionRisk (within its request weight) or computes it.
