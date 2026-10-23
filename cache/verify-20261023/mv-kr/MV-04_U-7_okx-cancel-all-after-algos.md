# MV-04: Does OKX cancel-all-after also cancel algo (stop) orders?

- Plan: `C:/Users/NSDAA/CRYPTO/.cache/mv-design/PLAN.md` lines :235 (C24), :1472 (switch CAA_CANCELS_ALGOS), :2051 (U-7)
- Accessed: 2026-10-23 (lane D, official sources only; no login, key, account or router action)
- Verdict: **STILL UNVERIFIED**

## Question

When OKX Cancel All After (POST /api/v5/trade/cancel-all-after) triggers, are algo orders (conditional/oco/trigger stops) cancelled too?

## Answer

The official docs do not say. The endpoint cancels 'all pending orders' of order-book symbols; the remark says account-level CAA cancels all pending orders for all order-book trading symbols under the sub-account, and tag-level CAA only tagged pending orders. Algo orders are not mentioned in the CAA text, and the cancel source 20 'Cancel all after triggered' appears in the order (not the algo-order) structures. Nothing settles whether algo stops are cancelled.

## Sources (accessed 2026-10-23)

1. https://www.okx.com/docs-v5/en/#order-book-trading-trade-post-cancel-all-after
   > "Cancel all pending orders after the countdown timeout. Applicable to all trading symbols through order book (except Spread trading)"
   Remark paragraph: account-level CAA cancels 'all pending orders for all order book trading symbols'; no mention of algo orders.

## What it changes in the plan

None: CAA is never wired (C24, Q17, P5 U9). The FakeOKX switch CAA_CANCELS_ALGOS keeps its conservative default.

## Still open / settled by

Only a live test would settle it; not needed because CAA is never wired.
