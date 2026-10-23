# F14 COIN-M 5m statistics endpoints (paths, parameters, history depth) and COIN-M open-interest history

| Field | Value |
|---|---|
| Verdict | VERIFIED |
| Plan line(s) | P10 PLAN:1037; P12 PLAN:850, 1519 |
| Plans | P10 = C:/Users/NSDAA/CRYPTO/.cache/p10-design/PLAN.md; P12 = C:/Users/NSDAA/CRYPTO/.cache/p12-design/PLAN.md |
| Access date | 2026-10-23 |
| Lane | D (P10 and P12) |

## Question

Which dapi endpoints give COIN-M 5m open interest, taker volume and basis, with which parameters and how much history?

## Answer

On https://dapi.binance.com: GET /futures/data/openInterestHist (pair and period required; contractType optional, omitted = aggregated over contract types); GET /futures/data/takerBuySellVol (pair, contractType ALL/CURRENT_QUARTER/NEXT_QUARTER/PERPETUAL and period required; there is no COIN-M 'takerlongshortRatio'); GET /futures/data/basis (pair, contractType PERPETUAL/CURRENT_QUARTER/NEXT_QUARTER, period required). Periods 5m to 1d; limit default 30, max 500; only the latest 30 days. Each costs IP weight 1 (see incidental I1). The 2026-08-14 change log renamed symbol to pair on these endpoints.

## Sources (official only, unless labelled)

1. https://developers.binance.com/docs/derivatives/coin-margined-futures/market-data/rest-api/Open-Interest-Statistics
   - Quote (words: 19): "Only the data of the latest 30 days is available. If omitted, returns aggregated data across all contract types."
   - Note: IP Weight 1; the second sentence describes contractType
   - Accessed: 2026-10-23
2. https://developers.binance.com/docs/derivatives/coin-margined-futures/market-data/rest-api/Taker-Buy-Sell-Volume
   - Note: path /futures/data/takerBuySellVol (current page; its body did not render in the fetch)
   - Accessed: 2026-10-23
3. https://developers.binance.com/legacy-docs/derivatives/coin-margined-futures/market-data/rest-api/Taker-Buy-Sell-Volume
   - Quote (words: 10): "Only the data of the latest 30 days is available."
   - Note: request weight 1; pair, contractType (ALL, CURRENT_QUARTER, NEXT_QUARTER, PERPETUAL) and period mandatory; limit default 30, max 500
   - Accessed: 2026-10-23
4. https://developers.binance.com/docs/derivatives/coin-margined-futures/market-data/rest-api/Basis
   - Note: IP weight 1; pair, contractType and period required; latest 30 days
   - Accessed: 2026-10-23

## What it changes in the plan

P12 BT4 (PLAN:850) and P10 PLAN:1037 can name the endpoints: COIN-M taker data comes from takerBuySellVol with pair + contractType, not takerlongshortRatio with symbol. The weight differs from the plan: see I1.
