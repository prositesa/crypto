# F35 Historical brackets, filters and fee schedules are not published

| Field | Value |
|---|---|
| Verdict | VERIFIED |
| Plan line(s) | P12 PLAN:1509, 854, 484 |
| Plans | P10 = C:/Users/NSDAA/CRYPTO/.cache/p10-design/PLAN.md; P12 = C:/Users/NSDAA/CRYPTO/.cache/p12-design/PLAN.md |
| Access date | 2026-10-23 |
| Lane | D (P10 and P12) |

## Question

Does Binance publish point-in-time leverage brackets, filters or fee schedules?

## Answer

No official historical source found. The public archive README lists klines, trades and aggTrades datasets only; GET /fapi/v1/leverageBracket is a signed USER_DATA endpoint with no time-range parameter, so even today's brackets need a key. exchangeInfo and the fee page are current-state only.

## Sources (official only, unless labelled)

1. https://developers.binance.com/docs/derivatives/usds-margined-futures/account/rest-api/Notional-and-Leverage-Brackets
   - Quote (words: 15): "This is a signed endpoint and a signature must be included in the request parameters."
   - Note: GET /fapi/v1/leverageBracket
   - Accessed: 2026-10-23
2. https://github.com/binance/binance-public-data
   - Note: dataset list: klines, trades, aggTrades; nothing on brackets, filters or fees
   - Accessed: 2026-10-23

## What it changes in the plan

P12 BT4's 'brackets where public' (PLAN:854) yields no fapi brackets on a keyless path; brackets come only from the P5 signed read (PLAN:1241). FILTERS_CURRENT labelling stays.
