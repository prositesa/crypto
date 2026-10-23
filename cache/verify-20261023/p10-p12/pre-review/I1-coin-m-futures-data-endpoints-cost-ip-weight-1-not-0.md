# I1 COIN-M /futures/data endpoints cost IP weight 1, not 0

| Field | Value |
|---|---|
| Verdict | CONTRADICTED |
| Plan line(s) | P10 PLAN:1037; P12 PLAN:850, 1434 |
| Plans | P10 = C:/Users/NSDAA/CRYPTO/.cache/p10-design/PLAN.md; P12 = C:/Users/NSDAA/CRYPTO/.cache/p12-design/PLAN.md |
| Access date | 2026-10-23 |
| Lane | D (P10 and P12) |

## Question

Are the COIN-M futures-data endpoints weight 0 like the USD-M ones?

## Answer

No. The COIN-M openInterestHist, takerBuySellVol and basis pages show weight 1 (USD-M openInterestHist and basis show 0, with 'IP rate limit 1000 requests/5min' on USD-M openInterestHist). The COIN-M pages state no 1000-per-5-min note. Corrected fact: COIN-M polls count 1 IP weight each against the dapi IP limit.

## Sources (official only, unless labelled)

1. https://developers.binance.com/docs/derivatives/coin-margined-futures/market-data/rest-api/Open-Interest-Statistics
   - Note: IP Weight 1 on GET /futures/data/openInterestHist (dapi)
   - Accessed: 2026-10-23
2. https://developers.binance.com/docs/derivatives/coin-margined-futures/market-data/rest-api/Basis
   - Note: IP weight 1 on GET /futures/data/basis (dapi)
   - Accessed: 2026-10-23
3. https://developers.binance.com/legacy-docs/derivatives/coin-margined-futures/market-data/rest-api/Taker-Buy-Sell-Volume
   - Note: request weight 1 on GET /futures/data/takerBuySellVol (dapi)
   - Accessed: 2026-10-23
4. https://developers.binance.com/docs/derivatives/usds-margined-futures/market-data/rest-api/Open-Interest-Statistics
   - Quote (words: 5): "IP rate limit 1000 requests/5min"
   - Note: USD-M, IP weight 0
   - Accessed: 2026-10-23

## Corrected fact

the COIN-M /futures/data endpoints on dapi (openInterestHist, takerBuySellVol, basis) cost IP weight 1 per request; only the USD-M ones are weight 0, and the '1000 requests/5min' note is documented for USD-M openInterestHist only.

## What it changes in the plan

Task text to change: P12 PLAN:850 'Weight-0 endpoints' (true for USD-M only; COIN-M weight 1) and PLAN:1434; P10 PLAN:1037 'dapi equivalents | as documented' = weight 1. Load is small (30 COIN-M rows), but the dapi weight counter must include them.
