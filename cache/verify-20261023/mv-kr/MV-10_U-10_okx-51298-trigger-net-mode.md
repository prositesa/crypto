# MV-10: OKX 51298: trigger orders in net mode

- Plan: `C:/Users/NSDAA/CRYPTO/.cache/mv-design/PLAN.md` lines :1472 (switch TRIGGER_IN_NET_MODE (51298)), :2054 (U-10)
- Accessed: 2026-10-23 (lane D, official sources only; no login, key, account or router action)
- Verdict: **VERIFIED**

## Question

Are OKX trigger algo orders unavailable in net mode for swaps (error 51298)?

## Answer

Yes, documented: the REST error-code table (trade class) lists 51298 (HTTP 200) for trigger orders in the net mode of expiry and perpetual futures. The code was added in the changelog of 2021-10-18 and is still listed on 2026-10-23. Place algo order distinguishes ordType conditional (one-way stop) from trigger (trigger order).

## Sources (accessed 2026-10-23)

1. https://www.okx.com/docs-v5/en/#error-code-rest-api (error code 51298)
   > "Trigger orders are not available in the net mode of Expiry Futures and Perpetual Futures"
2. https://www.okx.com/docs-v5/log_en/ (changelog entry dated 2021-10-18)
   > "Trigger orders are not available in the net mode of futures and perpetual swaps"
   Same code 51298.

## What it changes in the plan

None. Plan stops use ordType conditional and plan triggers are held by the program (P10); TRIGGER_IN_NET_MODE defaults to 'not available'.

## Still open / settled by

Nothing.
