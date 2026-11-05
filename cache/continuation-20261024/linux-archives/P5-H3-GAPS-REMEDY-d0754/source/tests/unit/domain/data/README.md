# Captured order book sequences (Phase 3, task T4)

These files are CAPTURED public Binance Futures data, not SYNTHETIC. They were recorded on Saturday
2026-10-10 between 08:08 and 08:25 UTC from the user's PC by the Phase 3 design investigators
(public WebSocket `depth` streams and public `GET /fapi/v1/depth` / `GET /dapi/v1/depth`; no key,
nothing signed). The unedited captures live in the git-ignored scratch directory
`.cache/design/` (plan Appendix E); tests never read that path, only these trimmed copies.

Each `ob_<case>.json` is one JSON object:

| key | content |
|---|---|
| `case`, `symbol`, `stream` | the case name, the exchange symbol and the stream name that carried the events |
| `requested_limit` | the `limit` of the REST request that produced `snapshot` (a trimmed snapshot is stored as the limit it is equal to) |
| `source` | the capture file(s) and the event range the copy was taken from |
| `snapshot` | the REST depth body: `lastUpdateId`, `E`, `T`, `bids`, `asks` (price and quantity strings, best first) |
| `snapshot_after_events` | how many of `events` had ARRIVED when the snapshot response arrived (they are the events that must stay buffered) |
| `events` | the `data` object of each `depthUpdate` frame in arrival order (`e`, `E`, `T`, `s`, `U`, `u`, `pu`, `b`, `a`, and `ps`, `st` where the capture kept them) |
| `next_snapshot`, `next_snapshot_covers_events` | only `xauusdt_chain`: a later snapshot (top 100 levels per side) that equals the book after the first `next_snapshot_covers_events` events |

Trimming rules: a window of events around the snapshot, and snapshots cut to the best N levels per
side where the test needs no more (a snapshot cut to its best N levels is exactly what the exchange
answers for `limit=N`). Events are never edited. Total size about 250 KB.

| file | what it proves | join of snapshot and first event |
|---|---|---|
| `ob_btcusdt_straddle.json` | USD-M perpetual; the full 1000-level snapshot (known depth is only about 16 bps from the touch); the snapshot response arrived BEFORE the joining event | `U < L < u` (L inside the event) |
| `ob_btcusdt_261225_equal_end.json` | quarterly delivery contract; top-100 snapshot | `u == L` (the Spot form finds no event) |
| `ob_xauusdt_chain.json` | TradFi perpetual; a whole minute (285 events) from a top-500 snapshot to a later top-100 snapshot; the book must equal that snapshot | `U < L < u`, and the later snapshot has `u == L` |
| `ob_nvdausdt_equal_end.json` | TradFi equity perpetual; the joining event was already buffered when the snapshot arrived | `u == L` |
| `ob_naverusdt_single_id.json` | KR equity perpetual; fewer levels than the limit (112 bids, 204 asks), so both sides are known entirely | `U == u == L` |
| `ob_btcusd_perp_coinm.json` | COIN-M perpetual (stream `dstream`, snapshot `dapi`); quantities are integer contracts | `U < L < u` |
| `ob_lgelectronicsusdt_prev_id.json` | quiet TradFi symbol on `@depth@500ms`; the snapshot response arrived before any event; NO event covers the snapshot id | `pu == L` and `U > L` |

Capture details (UTC): `btcusdt_straddle`, `btcusdt_261225_equal_end` and `xauusdt_chain` come from
the order book run `w7` (08:13:24, `fstream /public/stream`, snapshots at about +5 s and +62 s);
`nvdausdt_equal_end` and `naverusdt_single_id` from the run `c2` (08:08:00); `btcusd_perp_coinm`
from the run `c3` (08:09:37, `dstream`); `lgelectronicsusdt_prev_id` from the data quality run `c8`
(08:24, whose script kept `E`, `T`, `U`, `u`, `pu`, `b` and `a` of each frame, not `ps` and `st`).

Facts the tests rest on (all LIVE 2026-10-10, see the Phase 3 plan decision D2): the chain `pu ==
previous u` held for every event of every case; `U == previous u + 1` held for about 1 event in
2000; the snapshot id equalled an event's `u` in 5 of 8 snapshots; a quiet symbol joined through
`pu == L` with no covering event.

# Captured exchangeInfo rows (Phase 3, task T5)

`exchange_rows_fapi.json` and `exchange_rows_dapi.json` are CAPTURED public Binance Futures data, not
SYNTHETIC: the `exchangeInfo` bodies of `GET /fapi/v1/exchangeInfo` (USD-M, 924 symbols) and
`GET /dapi/v1/exchangeInfo` (COIN-M, 30 symbols) that the Phase 3 design investigators fetched on
Saturday 2026-10-10 at about 08:10 UTC from the user's PC (no key, nothing signed). The unedited bodies live
in the git-ignored scratch directory `.cache/design/architect-module-plan/` (`fapi_exchange_info.json`,
`dapi_exchange_info.json`, plan Appendix E); tests never read that path, only these trimmed copies.

Each file is one JSON object:

| key | content |
|---|---|
| `label`, `captured_utc`, `source` | `fapi` or `dapi`, the capture time, the scratch file the copy was taken from |
| `rows` | EVERY symbol of the host (924, 30) with the classification fields only, as the exchange sent them: `symbol`, `pair`, `contractType`, `status` (fapi) or `contractStatus` (dapi), `underlyingType`, `baseAsset`, `quoteAsset`, `marginAsset` |
| `full_rows` | a chosen part (35 USD-M rows, all 30 COIN-M rows) with more fields: `deliveryDate`, `onboardDate`, `contractSize` (dapi) and the four filters the model reads (`PRICE_FILTER`, `LOT_SIZE`, `MIN_NOTIONAL`, `PERCENT_PRICE`), unedited |

The 35 USD-M `full_rows` are the first symbol of every distinct (contract type, underlying type,
status, quote asset) combination, plus the symbols the tests name: BTCUSDT, ETHUSDT, BTCUSDC, ETHBTC,
BTCUSD1, ETHUSD1, BTCU, ETHU, the three INDEX perpetuals (DEFIUSDT, BTCDOMUSDT, ALLUSDT), GAIBUSDT
(PENDING_TRADING), LGELECTRONICSUSDT (17 characters), CSOPSKHYNIX2LUSDT, XAUUSDT, NVDAUSDT, NAVERUSDT,
SPCXUSD1, the four quarterlies and the five Chinese-named symbols.

Facts the tests rest on (LIVE 2026-10-10, plan task T5): USD-M PERPETUAL 703 (568 TRADING, 134
SETTLING, 1 PENDING_TRADING; underlying COIN 700, INDEX 3), TRADIFI_PERPETUAL 217 (EQUITY 179,
HK_EQUITY 15, COMMODITY 8, KR_EQUITY 8, PREMARKET 4, CN_EQUITY 2, FX 1), four quarterlies; COIN-M 20
PERPETUAL and 10 quarterlies (`contractSize` 100 for BTC, 10 for the rest); the quote and margin asset
of the 568 TRADING perpetuals is USDT 525, USDC 38, USD1 2, U 2, BTC 1; every symbol equals its `pair`
except the delivery contracts and the COIN-M perpetuals.

# Captured kline pages (Phase 3, task T6)

The `klines_<case>.json` files are CAPTURED public Binance Futures data, not SYNTHETIC: the bodies of
public `GET /fapi/v1/klines`, `GET /fapi/v1/premiumIndexKlines` and `GET /dapi/v1/klines` that the
Phase 3 design investigators fetched on Saturday 2026-10-10 between 08:00 and 08:15 UTC from the
user's PC (no key, nothing signed). The unedited bodies live in the git-ignored scratch directory
`.cache/design/` (plan Appendix E); tests never read that path, only these copies. Rows are copied
unedited and untrimmed (the largest page is 499 rows, 65 KB; total about 95 KB).

Each file is one JSON object:

| key | content |
|---|---|
| `case`, `symbol`, `venue`, `endpoint`, `interval`, `kind` | the case name, the exchange symbol, `fapi` or `dapi`, the endpoint, the interval text and the price series (`TRADE` or `PREMIUM`) |
| `query`, `fetched_utc` | the request (`limit` where the request had one) and the second at which the answer arrived (the `Date` header of the response, or the capture time of the file) |
| `source` | the scratch file the copy was taken from |
| `rows` | the REST rows exactly as the exchange sent them: `[openTime, open, high, low, close, volume, closeTime, quoteVolume, trades, takerBuyBase, takerBuyQuote, ignore]` |

| file | what it proves |
|---|---|
| `klines_btcusdt_1m.json` | USD-M perpetual, 499 rows of 1m from 23:42 on 10-09 to 08:00 on 10-10 (limit 499, fetched 08:00:31): contiguous open times; the LAST row (opens 08:00:00, closes 08:00:59.999) is the forming bar; two complete 4h buckets and partial 1d buckets |
| `klines_xauusdt_1h.json` | TradFi perpetual, 99 rows of 1h (fetched 08:04:02): contiguous, the last row (08:00) is forming; every open time is on the hour |
| `klines_premium_xauusdt_1h.json` | `premiumIndexKlines`, 101 rows of 1h (fetched 08:04:01): the prices are premium rates and many are NEGATIVE; volumes are 0 |
| `klines_netusdt_1m_flat.json`, `klines_usdbrlusdt_1m_flat.json` | USD-M, 15 rows of 1m each (captured about 08:04:22): a quiet symbol still has a bar every minute, a flat zero-volume bar whose four prices equal the previous close |
| `klines_btcusd_perp_1m_coinm.json` | COIN-M perpetual, 3 rows of 1m (limit 3, fetched 08:03:57): the volume (slot 5) is in contracts, the quote volume (slot 7) in coin; the last row is forming |
| `klines_btcusd_260925_1d_expired.json` | COIN-M expired delivery contract, 2 rows of 1d (limit 2, fetched 08:14:18): the daily bars of 2026-09-24 and 2026-09-25 open at 00:00 UTC |

Facts the tests rest on (LIVE 2026-10-10, plan task T6 and decision D1): `closeTime` is `openTime +
interval - 1` ms in every row; every minute has a bar; an unbounded answer ends in the forming bar;
1m, 1h and 1d bars open on the epoch grid. UNVERIFIED on the wire (no captured sample, MARKET_INTELLIGENCE
MI-P01): that 3m and 4h bars open on the epoch grid.

# Bybit and OKX instrument rows (multi-venue plan, task MV0)

`venue_instruments_mv0.json` holds TRIMMED copies of the LA-MV1 captures of 2026-10-15 (keyless,
unsigned public `GET`s from the user's PC, 23:06-23:10 UTC; the unedited answers are
`.cache/mv-design/fixtures/<source>`, which tests never read). Each row names its `source` file and
keeps only the fields the MV0 tests use, values unedited: OKX `GET /api/v5/public/instruments
?instType=SWAP` (BTC-USDT-SWAP from `okx/instruments_swap_btc.json`; ETH, PEPE and YFI from
`okx/instruments_swap_all_selected.json`: `ctVal` 0.1, 10000000 and 0.0001, the extremes) and Bybit
`GET /v5/market/instruments-info?category=linear` (BTCUSDT and SHIB1000USDT, a suffix multiplier,
from `bybit/instruments_linear_all_selected.json`). `.cache/mv-impl/MV0/trim_fixtures.py` wrote it.
What they prove (tests/unit/domain/test_contract_segments.py): an OKX quantity is a number of
contracts of `ctVal x ctMult` coin (`ctMult` is 1 on every row), so its notional is quantity x
contract value x price; a Bybit linear quantity is in the base coin.
