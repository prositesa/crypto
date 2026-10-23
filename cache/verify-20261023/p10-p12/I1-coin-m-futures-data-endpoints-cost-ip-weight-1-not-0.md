# I1 COIN-M /futures/data endpoints cost IP weight 1, not 0

| Field | Value |
|---|---|
| Verdict | CONTRADICTED for P12 PLAN:850, 1434 (they say weight 0); VERIFIED / resolved for P10 PLAN:1037 (its 'as documented' value is now known: weight 1) |
| Plan line(s) | P10 PLAN:1037; P12 PLAN:850, 1434 |
| Plans | P10 = C:/Users/NSDAA/CRYPTO/.cache/p10-design/PLAN.md; P12 = C:/Users/NSDAA/CRYPTO/.cache/p12-design/PLAN.md |
| Access date | 2026-10-23 |
| Lane | D (P10 and P12) |
| Review | corrected 2026-10-23 (lane D review, finding MEDIUM I1); original in pre-review/I1-coin-m-futures-data-endpoints-cost-ip-weight-1-not-0.md |

## Question

Are the COIN-M futures-data endpoints weight 0 like the USD-M ones?

## Answer

No. The COIN-M openInterestHist, takerBuySellVol and basis pages show weight 1. The USD-M openInterestHist, globalLongShortAccountRatio, takerlongshortRatio and basis pages show weight 0; the note 'IP rate limit 1000 requests/5min' appears on USD-M openInterestHist, globalLongShortAccountRatio and (legacy page) takerlongshortRatio, and not on basis. The COIN-M pages state no 1000-per-5-min note. Corrected fact: COIN-M polls cost 1 IP weight each on dapi. The COIN-M general-info page says limits are per IP and each response reports the used weight; it does not say whether dapi and fapi share one limit, so the poller reads dapi's own used-weight header.

## Sources (official only, unless labelled)

1. https://developers.binance.com/docs/derivatives/coin-margined-futures/market-data/rest-api/Open-Interest-Statistics
   - Note: IP Weight 1 on GET /futures/data/openInterestHist (dapi); pair and period required, contractType optional; latest 30 days
   - Accessed: 2026-10-23
2. https://developers.binance.com/docs/derivatives/coin-margined-futures/market-data/rest-api/Basis
   - Note: IP weight 1 on GET /futures/data/basis (dapi)
   - Accessed: 2026-10-23
3. https://developers.binance.com/legacy-docs/derivatives/coin-margined-futures/market-data/rest-api/Taker-Buy-Sell-Volume
   - Note: request weight 1 on GET /futures/data/takerBuySellVol (dapi)
   - Accessed: 2026-10-23
4. https://developers.binance.com/docs/derivatives/usds-margined-futures/market-data/rest-api/Open-Interest-Statistics
   - Quote (words: 5): "IP rate limit 1000 requests/5min"
   - Note: USD-M openInterestHist, IP weight 0
   - Accessed: 2026-10-23
5. https://developers.binance.com/docs/derivatives/usds-margined-futures/market-data/rest-api/Long-Short-Ratio
   - Note: USD-M GET /futures/data/globalLongShortAccountRatio, IP weight 0, with the same 1000-requests-per-5-min note
   - Accessed: 2026-10-23
6. https://developers.binance.com/legacy-docs/derivatives/usds-margined-futures/market-data/rest-api/Taker-BuySell-Volume
   - Note: USD-M GET /futures/data/takerlongshortRatio, weight 0; its notes give the same IP rate limit of 1000 requests per 5 min
   - Accessed: 2026-10-23
7. https://developers.binance.com/docs/derivatives/usds-margined-futures/market-data/rest-api/Basis
   - Note: USD-M GET /futures/data/basis, IP weight 0, no 1000-per-5-min note
   - Accessed: 2026-10-23
8. https://developers.binance.com/docs/derivatives/coin-margined-futures/general-info
   - Note: limits are per IP; each response carries X-MBX-USED-WEIGHT-(intervalNum)(intervalLetter); dapi/fapi sharing is not stated
   - Accessed: 2026-10-23

## Corrected fact

the COIN-M /futures/data endpoints on dapi (openInterestHist, takerBuySellVol, basis) cost IP weight 1 per request; the USD-M ones are weight 0, and the 'IP rate limit 1000 requests/5min' note appears on USD-M openInterestHist, globalLongShortAccountRatio and (legacy page) takerlongshortRatio, not on basis.

## What it changes in the plan

P12 (contradicted): PLAN:850 'Weight-0 endpoints' holds for USD-M only (COIN-M weight 1) and PLAN:1434 'weight 0' likewise for the COIN-M share. P10 (not contradicted): PLAN:1037 'dapi equivalents | as documented | where the documentation lists them' makes no weight claim; the documented value is IP weight 1 per request, read from dapi's own used-weight header. Load is small (30 COIN-M rows), but the dapi weight count must include them.

Also observed (outside the review findings; no plan change): P10 PLAN:1035 gives USD-M basis 'same' (shares 1000 per 5 min); the USD-M basis page carries no such note, so the plan's budget is merely conservative there.
