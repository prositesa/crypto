# U-FV-27: What units do the venues use for option Greeks?

- Plan: C:/Users/NSDAA/CRYPTO/.cache/fv-design/PLAN.md lines 834, 2248 (U-FV-27)
- Verdict: STILL UNVERIFIED
- Accessed: 2026-10-23

## Question

What units do the venues use for option Greeks?

## Answer

Only OKX states units (BS Greeks in dollars, PA Greeks in coins). Bybit tickers and Binance mark give bare names. Kraken's ticker greeks are documented as available only in pre-prod environments.

## Sources (official; quotes of at most 25 words)

- URL: https://www.okx.com/docs-v5/en/
  - Quote: "deltaBS String delta: Black-Scholes Greeks in dollars, only applicable to OPTION deltaPA String delta: Greeks in coins"
  - Source date / kind: API docs, positions; accessed 2026-10-23
- URL: https://bybit-exchange.github.io/docs/v5/market/tickers
  - Quote: "delta: Delta ... vega: Vega ... theta: Theta (no unit stated)"
  - Source date / kind: developer docs; accessed 2026-10-23
- URL: https://developers.binance.com/docs/derivatives/options-trading/market-data/Option-Mark-Price
  - Quote: "delta ... theta ... gamma ... vega (no unit stated)"
  - Source date / kind: developer docs; accessed 2026-10-23
- URL: https://docs.kraken.com/api/docs/futures-api/trading/get-tickers
  - Quote: "currently available exclusively in the Kraken pre-prod environments"
  - Source date / kind: developer docs, OptionGreeks; accessed 2026-10-23

## What it changes in the plan

FV12 fixtures and the numerical cross-check stay. NEW: Kraken production tickers may carry no greeks, so FV16 must compute Kraken greeks from mark IV (or treat them as absent); the 8.1 table cell 'tickers (markIv, greeks)' for Kraken (1101) needs that caveat.
