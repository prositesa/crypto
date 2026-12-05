# Captured REST market answers (Phase 3, task T8)

These files are CAPTURED public Binance Futures data, not SYNTHETIC: the bodies of public, unsigned
`GET` requests to `fapi.binance.com` (USD-M) and `dapi.binance.com` (COIN-M) that the Phase 3 design
investigators made on Saturday 2026-10-10 between 07:59 and 08:30 UTC from the user's PC (no key,
nothing signed). The unedited bodies live in the git-ignored scratch directory `.cache/design/`
(plan Appendix E: `usdm-rest/out`, `coinm/out`, `coinm/dapi_exchangeInfo.json`); tests never read
that path, only these trimmed copies. A JSON file is the compact JSON text of the body (a trimmed
body is a subset of its rows, no value is edited); the HTML file is the byte-for-byte body.

| file | source (under `.cache/design/`) | content |
|---|---|---|
| `exchange_info_fapi.json` | `usdm-rest/out/02_exchangeInfo.json` | the real top-level keys (`timezone`, a FROZEN `serverTime`, `futuresType`, `rateLimits`, `exchangeFilters`, `assets`) and 35 of the 924 symbols with every key and filter (`permissionSets`, `maxMoveOrderLimit`, `POSITION_RISK_CONTROL` included). The 35 are the ones `tests/unit/domain/data/exchange_rows_fapi.json` names as `full_rows`: BTCUSDT, ETHUSDT, BTCUSDC, ETHBTC, BTCUSD1, ETHUSD1, BTCU, ETHU, the three INDEX perpetuals, GAIBUSDT (PENDING_TRADING), LGELECTRONICSUSDT (17 characters), XAUUSDT, NVDAUSDT, NAVERUSDT, SPCXUSD1, a SETTLING perpetual, the four quarterlies, the five Chinese-named symbols and one symbol of each other (type, underlying, status, quote) combination |
| `exchange_info_dapi.json` | `coinm/dapi_exchangeInfo.json` | the whole COIN-M answer, 30 symbols: `contractStatus`, `contractSize`, no `MIN_NOTIONAL` filter, 20 perpetuals and 10 quarterlies |
| `depth_btcusdt_l100.json` | `usdm-rest/out/16_depth_btc_l100_m1.json` | `GET /fapi/v1/depth?symbol=BTCUSDT&limit=100` |
| `depth_naverusdt_thin_l1000.json` | `live-shapes` run `c2` via `tests/unit/domain/data/ob_naverusdt_single_id.json` | a THIN book asked with `limit=1000`: 112 bids and 204 asks (both sides known entirely) |
| `depth_btcusd_perp_l5.json` | `coinm/out/36_CM_depth.json` | `GET /dapi/v1/depth?symbol=BTCUSD_PERP&limit=5`: the body adds `symbol` and `pair`; quantities are integer contracts |
| `depth_btcusd_260925_expired.json` | `coinm/out/54_expired_depth.json` | an EXPIRED delivery contract: HTTP 200 with empty `bids` and `asks` |
| `depth_btcusdt_261225_l5.json` | `usdm-rest/out/26_depth_btcq_l5.json` | a quarterly, `limit=5` |
| `klines_btcusdt_1m_last40.json` | `usdm-rest/out/05_klines_btc_1m_l499.json` (fetched 08:00:31 UTC) | the LAST 40 of 499 rows of `GET /fapi/v1/klines?symbol=BTCUSDT&interval=1m&limit=499`; the last row opens 08:00:00 (1791619200000) and closes 08:00:59.999, so it is the FORMING bar |
| `klines_btcusd_perp_1m_l3.json` | `coinm/out/12_klines_perp.json` | `GET /dapi/v1/klines?symbol=BTCUSD_PERP&interval=1m&limit=3`: volumes are contracts, quote volumes are coin |
| `klines_btcusd_260925_1d_expired.json` | `coinm/out/55_expired_klines.json` | two daily bars of an expired delivery contract |
| `klines_error_invalid_symbol.json` | `coinm/out/13_klines_pairname.json` | the body (HTTP 400, code -1121) that `dapi` klines answers when `pair=BTCUSD` is sent instead of `symbol` |
| `book_tickers_fapi.json` | `usdm-rest/out/31_bookTicker_all.json` | 15 of the 791 rows of the all-symbol `bookTicker`, with `lastUpdateId`: BTCUSDT, ETHUSDT, BTCUSDC, TradFi and quarterly rows, the five Chinese-named symbols and the two EXPIRED `*_260925` rows (one with a zero bid and the ask 89550.0, one all zero) |
| `book_tickers_dapi.json` | `coinm/out/08_bookTicker_all.json` | the whole COIN-M answer, 35 rows including three expired `*_260925` rows with zero prices; every row has `pair` |
| `premium_index_fapi.json` | `usdm-rest/out/30_premIdx_all.json` | 12 of the 927 rows of the all-symbol `premiumIndex`: perpetuals, the quarterlies (`nextFundingTime` 0, rate 0), a TradFi row, a Chinese-named row, `PUFFERUSDT` (`estimatedSettlePrice` 0) and three GHOST rows that are no longer listed: EOSUSDT, FRONTUSDT, MATICUSDT |
| `premium_index_fapi_single.json` | `usdm-rest/out/34_premIdx_btc.json` | `GET /fapi/v1/premiumIndex?symbol=BTCUSDT`: an OBJECT on `fapi` |
| `premium_index_dapi.json` | `coinm/out/10_premiumIndex_all.json` | the whole COIN-M answer, 30 rows with `pair` |
| `premium_index_dapi_single.json` | `coinm/out/27_premiumIndex_sym.json` | `GET /dapi/v1/premiumIndex?symbol=BTCUSD_PERP`: an ARRAY of one row on `dapi` |
| `trading_schedule.json` | `usdm-rest/out/43_tradingSchedule.json` | the whole `GET /fapi/v1/tradingSchedule` answer: `updateTime` (21 minutes before the fetch) and the sessions of EQUITY, COMMODITY, KR_EQUITY, HK_EQUITY, CN_EQUITY and FX, 147 sessions |
| `server_time.json` | `coinm/out/01_time.json` | `{"serverTime": ...}` |
| `html_404_cloudfront.html` | `usdm-rest/out/59_allForceOrders_public.json` | what a REMOVED path answers: HTTP 404 with a CloudFront HTML page (`GET /fapi/v1/allForceOrders`, 1434 bytes after decoding) |

Total size about 130 KB (the plan limit for the fixtures of one task is about 300 KB).

Facts the tests rest on (all LIVE 2026-10-10, plan decisions D12 and D20 to D23): the `lastUpdateId`
of a `bookTicker` row is the update id of the stream; an expired delivery contract stays in the bulk
`bookTicker` (zero prices) and answers `depth` with HTTP 200 and empty sides; `premiumIndex` of all
symbols returns 927 rows for 924 listed USD-M symbols; the body `serverTime` of `exchangeInfo` is a
frozen stamp; a single-symbol `premiumIndex` is an object on `fapi` and an array on `dapi`; the
`dapi` klines parameter is `symbol` (`pair` answers -1121).
