# F30 Do archive aggTrades carry nq?

| Field | Value |
|---|---|
| Verdict | STILL UNVERIFIED (the README's column list predates nq, and the README says the files equal the REST endpoint, which now documents nq) |
| Plan line(s) | P12 PLAN:1503, 456, 1050, 1369 |
| Plans | P10 = C:/Users/NSDAA/CRYPTO/.cache/p10-design/PLAN.md; P12 = C:/Users/NSDAA/CRYPTO/.cache/p12-design/PLAN.md |
| Access date | 2026-10-23 |
| Lane | D (P10 and P12) |
| Review | corrected 2026-10-23 (lane D review, finding MEDIUM F30; was VERIFIED); original in pre-review/F30-do-archive-aggtrades-carry-nq.md |

## Question

Does the data.binance.vision futures aggTrades file have an nq column?

## Answer

Not established. The official README lists the futures AggTrades columns as aggregate trade id, price, quantity, first and last trade id, timestamp and buyer-is-maker, with no nq. But the same section says the files carry the same data as the /fapi/v1/aggTrades or /dapi/v1/aggTrades endpoints, and the USD-M REST endpoint now documents nq. The README does not mention nq anywhere and its Updates list ends at 2022-08-08, so its column list is older than nq and cannot prove that the archive has no nq. The BT5 header check on the first approved file decides.

## Sources (official only, unless labelled)

1. https://github.com/binance/binance-public-data
   - Quote (words: 15): "The aggTrades files' data is the same as that from /fapi/v1/aggTrades or /dapi/v1/aggTrades API endpoints"
   - Note: futures AggTrades section; its column list has no nq; nq is not mentioned anywhere in the README; its Updates list ends 2022-08-08
   - Accessed: 2026-10-23
2. https://developers.binance.com/docs/derivatives/usds-margined-futures/market-data/rest-api/Compressed-Aggregate-Trades-List
   - Quote (words: 8): "Normal quantity without the trades involving RPI orders"
   - Note: schema description of the nq field of GET /fapi/v1/aggTrades
   - Accessed: 2026-10-23

## What it changes in the plan

Nothing beyond the plan's own wording: P12 PLAN:1503 'the BT5 header check; until then the archive uses q, labelled' stands as written. The earlier lane D impact ('becomes permanent for archive data' / 'archive uses q (labelled) permanently') is withdrawn. P12 PLAN:456, 1050 and 1369 are unchanged.
