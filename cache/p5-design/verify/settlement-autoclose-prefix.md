# P5-P1 verify: the "settlement_autoclose-" prefix on fapi/dapi

- Fact: the "settlement_autoclose-" prefix on fapi/dapi (P5 plan lines 790, 1998; D15).
- Verdict: STILL UNVERIFIED on official documentation (community evidence for USDⓈ-M only).
- Checked: 2026-10-23 by Kimi Code (P5-P1)

## Sources (all fetched/searched 2026-10-23)

- Official changelog https://developers.binance.com/docs/derivatives/change-log (full text searched):
  NO occurrence of "settlement_autoclose".
- Official USDⓈ-M error-code page and trade pages: NO occurrence of the prefix.
- Community evidence (NOT official documentation):
  - Binance Developer Community (Binance's own forum), 2021-08-21,
    https://dev.binance.vision/t/binance-futures-testnet-settlement-autoclose-order-status-feed/5489 :
    a futures TESTNET `ORDER_TRADE_UPDATE` with `"c":"settlement_autoclose-1629504012887"` on a LIMIT IOC
    SELL that closed a position — i.e. the prefix appeared on USDⓈ-M-style user-stream order updates.
  - ccxt source comment (github.com/ccxt/ccxt, pro/binance.py): `"settlement_autoclose-": settlement
    order for delisting or delivery` — matching the plan's reading (delivery or delist settlement).

## Wording

none found on official pages.

## Notes for the P5 plan

- Keep D15's mechanism as designed: classify delivery settlement by contract status
  DELIVERING/DELIVERED plus flat; treat the `settlement_autoclose-` client-id prefix as a HINT only,
  never as the classifier, on either fapi or dapi.
- If this must become VERIFIED, it needs a live observation on the user's own account at a quarterly
  delivery (evidence tag LIVE), or an official support answer; it cannot be settled from public docs.
