# U-FV-04b: Which Binance API-key flag covers Stocks and Convert?

- Plan: C:/Users/NSDAA/CRYPTO/.cache/fv-design/PLAN.md lines 2194-2195, 2225 (U-FV-4)
- Verdict: NOT WEB-VERIFIABLE (needs the first signed read with the flag off, FV5)
- Accessed: 2026-10-23

## Question

Which Binance API-key flag covers Stocks and Convert?

## Answer

Not named on any official page: the Stocks quick-start says only 'Enable Trading'; the Convert pages give the security type TRADE without naming the flag.

## Sources (official; quotes of at most 25 words)

- URL: https://developers.binance.com/en/docs/products/stocks/quick-start
  - Quote: "An API key + secret with Enable Trading permission for the endpoints that require TRADE authority"
  - Source date / kind: developer docs; accessed 2026-10-23
- URL: https://developers.binance.com/docs/convert/trade/Send-quote-request
  - Quote: "This is a signed endpoint and a signature must be included in the request parameters."
  - Source date / kind: developer docs (no flag named); accessed 2026-10-23

## What it changes in the plan

None; rows 2194-2195 keep their UNVERIFIED flag until FV5.
