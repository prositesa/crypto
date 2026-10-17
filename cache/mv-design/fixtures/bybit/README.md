# Bybit V5 public fixtures (LA-MV1)

LIVE captures for MV7 (Bybit public read adapter), MV6 (WS book sync) and MV11 (FakeBybit, read side).
Taken on 2026-10-15 between 23:06:49 and 23:12:21 UTC (2026-10-16 02:06-02:12 local) from the user's Windows
PC, NOT from the router: the task forbade SSH, so the plan's "preferably from the router" was not possible.

How: keyless, unsigned public `GET`s with Python stdlib `urllib` to `https://api.bybit.com` (one to the alternative
origin `https://api.bytick.com`), 29 requests at least 1.1 s apart, then one public WebSocket to
`wss://stream.bybit.com/v5/public/linear` for 58 s with `websockets` 17.2 (already in `.venv`; nothing was
installed), every send at least 1.1 s apart. No account, no key, no signature, no private route.

## Files

| file | bytes | trimmed | source | what it proves |
|---|---|---|---|---|
| `announcements_delistings_l5.json` | 3604 | no | `api.bybit.com/v5/announcements/index?locale=en-US&type=delistings&limit=5` | GET /v5/announcements/index locale=en-US type=delistings limit=5 (MV13): title, description, type{title,key}, tags, url, dateTimestamp, startDateTimestamp, endDateTimestamp, publishTime; total count. |
| `error_instruments_bad_category.json` | 1093 | no | `api.bybit.com/v5/market/instruments-info?category=bogus` | category=bogus: HTTP 200, retCode 10001 'Illegal category', result keeps its list shape (empty). |
| `error_tickers_unknown_symbol.json` | 1118 | no | `api.bybit.com/v5/market/tickers?category=linear&symbol=NOSUCHCOINUSDT` | Unknown symbol: HTTP 200 with retCode 10001 'params error: symbol invalid', result {} (an object, not a list). |
| `error_unknown_path_404.json` | 997 | no | `api.bybit.com/v5/market/nosuchpath?category=linear` | an unknown path answers HTTP 404 with an empty body |
| `funding_history_btcusdt_l10.json` | 2008 | no | `api.bybit.com/v5/market/funding/history?category=linear&symbol=BTCUSDT&limit=10` | GET funding/history limit=10: fundingRate and fundingRateTimestamp, newest first, 8-hour spacing for BTCUSDT. |
| `funding_history_pufferusdt_l10.json` | 2102 | no | `api.bybit.com/v5/market/funding/history?category=linear&symbol=PUFFERUSDT&limit=10` | GET funding/history limit=10 for PUFFERUSDT (fundingInterval 60 in instruments-info): rows spaced 1 hour apart -> the interval is per symbol (mutation M7-2). |
| `index_price_kline_btcusdt_1m_l5.json` | 1494 | no | `api.bybit.com/v5/market/index-price-kline?category=linear&symbol=BTCUSDT&interval=1&limit=5` | GET index-price-kline interval=1 limit=5: same 5-column shape as mark-price-kline. |
| `instruments_linear_all_rules.json` | 93083 | yes | `api.bybit.com/v5/market/instruments-info?category=linear&limit=1000` | the MV7 admission count on the full capture: 798 LinearPerpetual+USDT+Trading rows of 906; symbolType, ST tags, fundingInterval minutes (60/240/480/0) |
| `instruments_linear_all_selected.json` | 24804 | yes | `api.bybit.com/v5/market/instruments-info?category=linear&limit=1000` | full instrument records for every edge the parser meets: USDC perp, futures, multipliers (prefix and suffix), each symbolType, ST tag, 60-min funding, CJK displayName, each marketRegion |
| `instruments_linear_closed_page1_selected.json` | 12849 | yes | `api.bybit.com/v5/market/instruments-info?category=linear&status=Closed&limit=1000` | delisted instruments exist and are queryable: 1019 rows over 2 pages; statuses Closed and PendingOpen; deliveryTime set on delisted perpetuals |
| `instruments_linear_closed_page2_cursor.json` | 19220 | no | `api.bybit.com/v5/market/instruments-info?category=linear&status=Closed&limit=1000&cursor=first%253D10000000AIDOGEUSDT%2526last%253DXRPUSDT-26JUN26` | status=Closed page 2 (cursor from page 1, escaped once more by urlencode as in instruments_linear_page2_cursor.json): the last 19 rows, nextPageCursor EMPTY -> end of list. Real multi-page cursor walk, intact. Fetched about 3.5 minutes after page 1 (a follow-up request). |
| `instruments_linear_delivering.json` | 1155 | no | `api.bybit.com/v5/market/instruments-info?category=linear&status=Delivering&limit=1000` | status=Delivering: empty list at capture time; result.category is the EMPTY string on an empty answer. |
| `instruments_linear_page1_limit3.json` | 4027 | no | `api.bybit.com/v5/market/instruments-info?category=linear&limit=3` | GET instruments-info category=linear limit=3: first page, 3 full records (0GUSDT order = alphabetical), result.nextPageCursor non-empty -> cursor pagination. |
| `instruments_linear_page2_cursor.json` | 4294 | no | `api.bybit.com/v5/market/instruments-info?category=linear&limit=3&cursor=first%253D0GUSDT%2526last%253D1000000MOGUSDT` | Second page fetched with the cursor of page 1 (limit=3): the next 3 symbols; nextPageCursor again non-empty. The cursor as returned already holds percent-escapes (first%3D...%26last%3D...); urllib.urlencode escaped it once more (%253D, see source_url) and Bybit accepted that. Sending it unescaped was not tried. |
| `instruments_linear_prelaunch.json` | 9846 | no | `api.bybit.com/v5/market/instruments-info?category=linear&status=PreLaunch&limit=1000` | status=PreLaunch: the 6 pre-market contracts (isPreListing true, preListingInfo with phases and auction fees). They are ABSENT from the default instruments answer but PRESENT in tickers (curPreListingPhase ContinuousTrading). ANTHROPICUSDT has symbolType stock. |
| `kline_btcusdt_1m_l10.json` | 2030 | no | `api.bybit.com/v5/market/kline?category=linear&symbol=BTCUSDT&interval=1&limit=10` | GET kline interval=1 limit=10: rows [start, open, high, low, close, volume, turnover] as strings, NEWEST FIRST; row 0 is the forming minute. |
| `kline_btcusdt_d_l3.json` | 1421 | no | `api.bybit.com/v5/market/kline?category=linear&symbol=BTCUSDT&interval=D&limit=3` | GET kline interval=D limit=3: daily rows start at 00:00 UTC, newest first. |
| `kline_btcusdt_interval7_empty.json` | 1207 | no | `api.bybit.com/v5/market/kline?category=linear&symbol=BTCUSDT&interval=7` | interval=7 (not a valid interval) is NOT an error: HTTP 200, retCode 0, EMPTY list. A parser must not read an empty list as 'no trading'. |
| `mark_price_kline_btcusdt_1m_l5.json` | 1495 | no | `api.bybit.com/v5/market/mark-price-kline?category=linear&symbol=BTCUSDT&interval=1&limit=5` | GET mark-price-kline interval=1 limit=5: rows [start, open, high, low, close] only (no volume). |
| `open_interest_btcusdt_5min_l5.json` | 1789 | no | `api.bybit.com/v5/market/open-interest?category=linear&symbol=BTCUSDT&intervalTime=5min&limit=5` | GET open-interest intervalTime=5min limit=5: rows {openInterest, singleOpenInterest, timestamp}, newest first, 5 min apart; nextPageCursor non-empty (lastid/lasttime). |
| `orderbook_btcusdt_l50.json` | 3331 | no | `api.bybit.com/v5/market/orderbook?category=linear&symbol=BTCUSDT&limit=50` | GET orderbook limit=50: result {s, b, a, ts, u, seq, cts}; levels [price, size] strings; u is the book update id that the WS deltas continue. |
| `orderbook_rlusdusdt_l50.json` | 2887 | no | `api.bybit.com/v5/market/orderbook?category=linear&symbol=RLUSDUSDT&limit=50` | GET orderbook limit=50 for the thinnest crypto USDT perpetual (RLUSDUSDT, turnover24h 17557.9165). |
| `recent_trade_btcusdt_l20.json` | 5189 | no | `api.bybit.com/v5/market/recent-trade?category=linear&symbol=BTCUSDT&limit=20` | GET recent-trade limit=20: rows {execId, symbol, price, size, side, time, isBlockTrade, isRPITrade, seq}; booleans are JSON booleans, seq a string; newest first. |
| `risk_limit_btcusdt.json` | 7234 | no | `api.bybit.com/v5/market/risk-limit?category=linear&symbol=BTCUSDT` | GET risk-limit symbol=BTCUSDT: 35 tiers {id, symbol, riskLimitValue, maintenanceMargin, initialMargin, isLowestRisk (a NUMBER 1/0), maxLeverage, mmDeduction}; mmDeduction is the EMPTY STRING on tier 1 and a decimal string after; nextPageCursor empty. |
| `risk_limit_rlusdusdt.json` | 6124 | no | `api.bybit.com/v5/market/risk-limit?category=linear&symbol=RLUSDUSDT` | GET risk-limit symbol=RLUSDUSDT: a small-cap table of 30 tiers, same shape (tier 1 mmDeduction empty). |
| `system_status.json` | 1032 | no | `api.bybit.com/v5/system/status` | GET /v5/system/status keyless: retCode 0, result.list EMPTY (no maintenance announced at capture time); retMsg is the empty string here, not 'OK'. |
| `tickers_linear_all_selected.json` | 11581 | yes | `api.bybit.com/v5/market/tickers?category=linear` | bulk tickers shape (912 rows = 906 Trading + 6 pre-market), empty-string conventions, fundingIntervalHour as a string of hours |
| `tickers_linear_btcusdt.json` | 1851 | no | `api.bybit.com/v5/market/tickers?category=linear&symbol=BTCUSDT` | GET tickers category=linear symbol=BTCUSDT: one row, same 32 keys as the bulk answer. |
| `time.json` | 1081 | no | `api.bybit.com/v5/market/time` | server clock shape (timeSecond, timeNano, time); PC clock was 1076 ms AHEAD of Bybit (server minus local midpoint -1075.5 ms) |
| `time_bytick.json` | 1065 | no | `api.bytick.com/v5/market/time` | api.bytick.com (alternative origin) answers keyless, same shape |
| `ws_all_liquidation.json` | 1847 | no | `wss stream.bybit.com/v5/public/linear` | public liquidation frame shape (allLiquidation.{symbol}) |
| `ws_control.json` | 4606 | no | `wss stream.bybit.com/v5/public/linear` | subscribe ack {success, ret_msg, conn_id, req_id, op}; bad topic -> success false 'error:handler not found,topic:...'; app ping -> ret_msg 'pong'; unsubscribe ack |
| `ws_kline_1_btcusdt.json` | 2996 | yes | `wss stream.bybit.com/v5/public/linear` | kline frames; confirm flips true at minute close |
| `ws_orderbook1_btcusdt.json` | 3907 | yes | `wss stream.bybit.com/v5/public/linear` | level-1 book frames are snapshots only; u +1 per frame |
| `ws_orderbook50_btcusdt.json` | 15695 | yes | `wss stream.bybit.com/v5/public/linear` | MV6 Bybit replay: snapshot then deltas, u +1 per frame on 2102 deltas (U-11 evidence), seq increasing, cts present |
| `ws_public_trade_btcusdt.json` | 4619 | yes | `wss stream.bybit.com/v5/public/linear` | public trade frames, batched lists |
| `ws_tickers_btcusdt.json` | 10689 | yes | `wss stream.bybit.com/v5/public/linear` | ticker snapshot then partial deltas (field omission = unchanged) |

JSON total: 275370 bytes in 37 files (budget about 300 KB per venue).

## Facts the files show (LIVE, this capture only)

1. Admission count: 798 rows are LinearPerpetual + USDT + Trading of the 906 that the default
   `instruments-info` answer returns (also 68 USDC perpetuals and 40 USDT LinearFutures). Of the 798,
   symbolType "" 393, innovation 128, stock 213, ETF 57, commodity 4, forex 3, and 52 carry `tags ["ST"]`:
   the plan's 798 still holds 277 non-crypto rows that MV2 maps to family UNKNOWN.
2. The default answer (no `status`) returns Trading rows only and fits one page at `limit=1000`
   (`nextPageCursor` ""). The 6 PreLaunch contracts (`status=PreLaunch`, `isPreListing` true) are missing from it
   but present in bulk tickers (912 rows, `curPreListingPhase` ContinuousTrading). ANTHROPICUSDT is a PreLaunch
   `stock`.
3. Delisted: `status=Closed` returns 1019 rows over 2 cursor pages (1000 + 19): 1014 Closed and 5 PendingOpen
   (stale contracts such as BTC-24MAR23). Every row has a non-zero `deliveryTime`; a delisted perpetual keeps its
   symbol, and its `deliveryTime` is the delisting time (STGUSDT 1791622800000 = 2026-10-10 09:00 UTC). None
   overlaps the Trading list. `status=Delivering` was empty, with `result.category` "" on that empty answer.
   Cursor: `nextPageCursor` comes back percent-escaped (`first%3D...%26last%3D...`). Our urlencode escaped it once
   more (`%253D`) and Bybit still returned the right next page, both for `limit=3` and for the Closed list.
4. `fundingInterval` (minutes) is per symbol: 480 x445, 240 x419, 60 x2 (PUFFERUSDT, RSRUSDT), 0 x40 (futures).
   The PUFFERUSDT funding history is 1 h apart and BTCUSDT 8 h apart. Tickers give `fundingIntervalHour`
   "8"/"4"/"1", and "" for futures.
5. Non-ASCII: no `symbol` is non-ASCII, but 3 `displayName`s are CJK: HAJIMIUSDT 哈基米USDT, LONGXIAUSDT 龙虾USDT,
   NIULAIUSDT 牛来USDT (2026-10-16 non-ASCII addendum: on Bybit the symbol stays ASCII, the display name does not).
6. U-11 evidence: `orderbook.50.BTCUSDT` gave 1 snapshot and 2102 deltas in 58 s. `u` rose by exactly 1 on every
   frame, `seq` strictly increased, and 1552 deltas carried a size "0" (delete). `orderbook.1` (1371 frames, ALL
   type snapshot) also stepped `u` by +1. This is one sample of one symbol, not a proof.
7. Ticker WS deltas carry only the changed fields: 45 distinct key sets in 496 deltas, the most common
   `{ask1Price, ask1Size, symbol}`. A REST tickers row always has the same 32 keys, with "" (never null) for absent
   values.
8. Errors: an unknown symbol gives HTTP 200, retCode 10001 "params error: symbol invalid" and `result {}`. A bad
   category gives 10001 "Illegal category". Kline `interval=7` gives retCode 0 with an EMPTY list (no error). An
   unknown path gives HTTP 404 with an EMPTY body from CloudFront. A bad WS topic gives `success false`,
   "error:handler not found,topic:...".
9. Headers: every answer has `Timenow` and `Traceid`, and every JSON answer except `/v5/market/time` also has
   `Ret_code`. NO `X-Bapi-Limit*` rate headers came back on these public endpoints. The path is CloudFront POP
   JED50-P4 (`x-cld-src: Loc-A`).
10. risk-limit: BTCUSDT has 35 tiers and RLUSDUSDT 30. Tier 1 `mmDeduction` is "" (empty string), and
    `isLowestRisk` is a JSON number.
11. WS: each ack came about 220 ms after its send. `{"op":"ping"}` is answered with `ret_msg "pong"`. The
    handshake went through CloudFront with permessage-deflate (no context takeover). The kline frame that closes a
    minute (`confirm` true) also carries the new minute's candle.

## File format

Every file is one JSON object. `header` holds `source_url`, `params`, `captured_utc`, `http_status`,
`response_headers_subset`, `trimmed` and `note`, plus `local_send_ms`, `local_recv_ms`, `rtt_ms`,
`original_body_bytes` and, for an untrimmed body, `body_vs_wire` (checked: `byte-identical`, or
`identical except insignificant JSON whitespace on the wire`). REST files then hold `body`: the parsed answer as
compact JSON, key order kept, no value edited. WebSocket files hold `frames`, one per line, as
`{"t": local ms, "msg": frame}` (`"dir": "out"` marks a frame we sent). `params` of a WS file is the subscribe
message we sent. Cookies are never kept.

A trimmed list keeps the real envelope and a SUBSET of the rows (rows unedited). `selection_reasons` says why each
row was kept, and `summary` holds counts over ALL rows taken before the trim. The `*_rules.json` files are
PROJECTIONS: every row, but only the listed `columns`. A trimmed WS file keeps a contiguous PREFIX of the frames;
`stats` in its header is computed over every frame of the window.

All times named `t`, `local_*` and `captured_utc` are the PC clock, which ran about 1.1 s AHEAD of the venue
(see `time.json`, `server_minus_local_mid_ms`).

## Gaps and what failed

- Nothing failed: all 29 REST requests answered (28 HTTP 200, plus the deliberate 404), and the WS stayed up for
  the whole 58 s window.
- Not from the router (no SSH allowed), so the router's egress and RTT to Bybit are unproven.
- No rate-limit (10006), 403/IP-ban, region (10009/10024), timestamp (10002) or server (10016) answers.
  Provoking them would break the pacing rule or need a key, so the FakeBybit rows for them must cite the docs.
- `allLiquidation`: only 3 frames (all ETHUSDT) in 58 s; BTC, SOL, XRP and DOGE had none.
- No book reset (a new snapshot mid-stream, or u=1) happened, so MV6's reset path has no live frame.
- The 10-minute WS idle cut was not exercised.
- `status=Delivering` had no rows.
- Bybit has no mark-price REST endpoint in the MV7 table: the mark comes from tickers `markPrice` and from
  `mark-price-kline` (both captured).
- risk-limit for all symbols (no `symbol`, cursor-paginated) was not captured, for size.
- The untrimmed raw captures (about 4.6 MB with every WS frame) stayed in the session scratch directory outside
  the repo; they are not part of these fixtures.
