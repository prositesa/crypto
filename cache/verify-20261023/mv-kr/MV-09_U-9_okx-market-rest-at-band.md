# MV-09: OKX market order at the price-limit band: does the unfilled rest stay?

- Plan: `C:/Users/NSDAA/CRYPTO/.cache/mv-design/PLAN.md` lines :1472 (switch MARKET_REST_AT_BAND), :1559, :2053 (U-9)
- Accessed: 2026-10-23 (lane D, official sources only; no login, key, account or router action)
- Verdict: **VERIFIED**

## Question

On OKX perpetual swaps, if a market order cannot fully fill within the price limit, does the unfilled rest stay on the book?

## Answer

Yes for expiry and perpetual futures: the Help Center says the market order follows the limit-order price-limit rules and may remain open when liquidity is insufficient; the system re-prices any unfilled open market order every 0.5 s until filled, for up to 10 minutes (for spot and margin the unfilled amount is cancelled at once). The API docs say a SWAP market order is placed at the most aggressive price the price-limit mechanism allows, and optimal_limit_ioc cancels any unfilled portion at once.

## Sources (accessed 2026-10-23)

1. https://www.okx.com/en-us/help/x-basic-order-types (page: updated Aug 18, 2026; section 'Price limit for expiry and perpetual futures')
   > "it is possible that the market order may not be filled when there is insufficient liquidity in the orderbook and will remain open."
   Next paragraph: the price limit of an unfilled open market order is updated every 0.5 s until filled, up to 10 minutes.
2. https://www.okx.com/docs-v5/en/#order-book-trading-trade-post-place-order (ordType optimal_limit_ioc)
   > "Any unfilled portion is immediately cancelled (IOC). Applicable only to Expiry Futures and Perpetual Futures."

## What it changes in the plan

MARKET_REST_AT_BAND default: the rest STAYS open (re-priced, up to 10 minutes). FakeOKX should model that; emergency closes stay optimal_limit_ioc (documented to cancel the rest); a plain market order is never used for OKX swap closes, and recon must expect a resting market remainder for up to 10 minutes if one is ever sent. D5 stays an observation.

## Still open / settled by

D5 close behaviour (observation only).
