# KIMI second-reader evidence: F29 + F30 settled by ACTUAL archive file samples (2026-10-23)

Second reading by Kimi Code (session wd_crypto_32d84ef57596), adding the evidence type lane D
deliberately did not use: lane D wrote "Reading a header needs a file download, which this lane
may not do without the user's approval" (F29) and "The BT5 header check on the first approved
file decides" (F30). The user HAS approved Binance archive downloads (readme-answers row
"Archive downloads approved"; Stage 1 runs on the router), so on 2026-10-23 ~23:55 local Kimi
downloaded three SMALL official public files from data.binance.vision (no key, no login), read
the header row and the first data row, and deleted the files. Nothing else was stored.

## F30 — Do archive aggTrades carry nq? -> VERIFIED: NO nq (as of the sampled schema)

File: https://data.binance.vision/data/futures/um/daily/aggTrades/BTCUSDT/BTCUSDT-aggTrades-2026-01-15.zip
Header:   agg_trade_id,price,quantity,first_trade_id,last_trade_id,transact_time,is_buyer_maker
Row 1:    3054711429,96908.0,0.002,7104597002,7104597002,1768435200049,false

The archive file has NO nq column, although GET /fapi/v1/aggTrades documents nq. The README's
column list (which lane D found too old to prove a negative) is confirmed by the actual file.
Plan impact (P12 PLAN:1503): "the archive uses q, labelled" is now backed by an actual file
header, not only by the README. Sample of 1 symbol/date, UM daily; the BT5 per-file header check
on ingest stays (cheap guard against a future schema change).

## F29 — bookDepth and metrics columns -> VERIFIED; create_time semantics -> STILL UNVERIFIED

File: https://data.binance.vision/data/futures/um/daily/metrics/BTCUSDT/BTCUSDT-metrics-2026-01-15.zip
Header:   create_time,symbol,sum_open_interest,sum_open_interest_value,count_toptrader_long_short_ratio,sum_toptrader_long_short_ratio,count_long_short_ratio,sum_taker_long_short_vol_ratio
Row 1:    2026-01-15 00:00:00,BTCUSDT,96429.5010000000000000,9332582108.0814000000000000,1.01857704,1.68036300,0.87625743,0.92629400

File: https://data.binance.vision/data/futures/um/daily/bookDepth/BTCUSDT/BTCUSDT-bookDepth-2026-01-15.zip
Header:   timestamp,percentage,depth,notional
Row 1:    2026-01-15 00:00:09,-5.00,4761.13500000,452485429.93960000

Columns of both file types are now known from actual files (they are not in the README).
create_time/timestamp are wall-clock strings ("YYYY-MM-DD HH:MM:SS"). Whether the label is the
bucket's START or END is not documented and cannot be inferred from one row -> STILL UNVERIFIED;
the plan's create_time + 900 s rule stays until it is.
