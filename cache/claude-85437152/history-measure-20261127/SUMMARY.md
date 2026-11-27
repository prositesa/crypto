SUMMARY.md was not written: the harness refuses report files from subagents. Its full text is below instead. Raw answers, parsed results and the script are all in `C:/Users/NSDAA/AppData/Local/Temp/claude/5c16bbc29a688ce1/85437152-55c0-479b-ac80-6607b16cd72c/scratchpad/history-measure/`. Short paths below are relative to that folder.

# History-tool measurements for HISTORY-DESIGN.md section 8 (2026-11-27, 07:40-07:48 UTC)

## How the measurement was made
- **Access:** laptop only, keyless public GET and HEAD, User-Agent `history-measure/1.0`, no cookies sent.
- **Pacing:** at least 1.2 s between requests to one host, 2.0 s for www.okx.com. This is measured in `raw/requests.jsonl`.
- **Byte limits:** file bodies were read only by HTTP Range, at most 64 KiB per request. No read was cut short.
- **Totals:** 124 requests, 7.05 MB.

| host | requests |
|---|---|
| public.bybit.com | 30 HEAD and 50 range GET |
| www.okx.com | 12 listing calls |
| static.okx.com | 9 HEAD and 20 range GET |
| futures.kraken.com | 3 calls |

- **Files:**
  - The script is `tools/measure.py`, with phases bybit, bybit2, okx, okx2, okxbig and kraken.
  - Parsed results are in `results-{bybit,bybit2,okx,okx2,okxbig,kraken}.json`.
  - Raw bodies and the request log are under `raw/`; `raw/bybit-prefix-analysis.txt` holds the per-file Bybit prefix analysis.
  - The Cloudflare `__cf_bm` Set-Cookie values are redacted in the log.
- **Labels:** earlier evidence reused without re-measuring is marked PRIOR. Anything not measured is marked NOT MEASURED.

## 1. Bybit trading archive `https://public.bybit.com/trading/<SYM>/<SYM><YYYY-MM-DD>.csv.gz`

The server is AmazonS3 behind CloudFront. Content-Type is `text/csv`, and the body is gzip with no Content-Encoding header. Every sampled file returned status 200.

**Range support**
- No Accept-Ranges header on either HEAD or GET.
- Range is still honoured. `bytes=0-65535` returned 206 with `Content-Range: bytes 0-65535/<total>` on 50 of 50 requests.

**ETag forms**
- Small files have a lowercase 32-hex ETag. This covers every sample of 1,597,065 B or less, and all XTZUSDT and BTCPERP samples.
- Larger files have a multipart ETag `<32hex>-N`:

| file size (B) | parts |
|---|---|
| 9,858,717 | 2 |
| 13,251,214 | 2 |
| 27,958,686 | 4 |
| 68,105,926 | 9 |
| 76,978,396 | 10 |

- These counts fit 8 MiB parts, but the part size is inferred, not measured.
- Whether the whole-file MD5 matches the ETag: NOT MEASURED, because no whole file was downloaded.

**Last-Modified and gzip header**
- Last-Modified falls on D+1 between 01:02 and 01:47 UTC for every sample, with one exception. BTCUSDT 2020-03-25 shows `Tue, 28 Jul 2020 01:45:29 GMT`.
- No re-publication was seen.
- The gzip header carries the original file name `<SYM><day>.csv`.
- The gzip mtime is the upload time up to 2021. From 2022 it is the last trade time, about 23:59:5x on day D.
- Line ends are LF, there is no BOM, and the text is ASCII.

**Census:** the first 64 KiB of each file, about 1,500-2,000 decompressed rows.

| symbol | days | HEAD Content-Length (B) |
|---|---|---|
| BTCUSDT | 2020-03-25, 2020-12-15, 2021-06-15, 2022-06-15, 2023-06-15, 2024-06-15, 2025-06-15, 2026-06-15, 2026-11-26 | 121,118 / 1,597,065 / 9,858,717 / 76,978,396 / 27,958,686 / 13,251,214 / 27,553,362 / 68,105,926 / 68,050,268 |
| BTCPERP (USDC) | 2023-06-15, 2024-06-15, 2025-06-15, 2026-11-26 | 369,968 / 157,840 / 352,167 / 822,763 |
| XTZUSDT (small alt) | 2020-12-15, 2021-06-15, 2022-06-15, 2023-06-15, 2024-06-15, 2025-06-15, 2026-11-26 | 217,390 / 464,260 / 1,008,504 / 569,623 / 593,381 / 620,700 / 343,976 |

BTCPERP has no 2020-2022 samples because the earliest USDC perpetual day is 2023-05-29 (PRIOR, `venue-sizes/bybit_summary.json`).

**Distinct header forms: exactly two.**
- B1 has 10 columns: `timestamp,symbol,side,size,price,tickDirection,trdMatchID,grossValue,homeNotional,foreignNotional`
- B2 is B1 plus `,RPI`, 11 columns, with values `0` and `1`.
- A bisection on BTCUSDT found the switch: 2025-04-02 is the last B1 day and 2025-04-03 the first B2 day.
- XTZUSDT and BTCPERP agree at yearly resolution.
- Whether every symbol switched on 2025-04-03: NOT MEASURED.

**Time column and row eras.** The time column is column 0, `timestamp`, in epoch SECONDS. The row layout went through three eras, found by bisection on BTCUSDT; XTZUSDT agrees yearly.

| era | row order | timestamp form |
|---|---|---|
| up to 2021-12-06 | DESCENDING (first row about 23:59:59) | seconds with 1-4 fraction digits, trailing zeros trimmed |
| 2021-12-07 .. 2022-12-20 | ascending | INTEGER seconds only |
| from 2022-12-21 | ascending | seconds with up to 4 fraction digits; a few rows have no fraction (2 of 1,824 and 7 of 1,605 in two samples) |

- A parser must therefore accept `^\d{10}(\.\d{1,4})?$` in every era.
- An order check must allow descending files up to 2021-12-06.
- grossValue is in scientific notation from 2021-12-07.
- side is `Buy` or `Sell`, and prices keep trailing zeros.
- The last data line of any file: NOT MEASURED, because it needs the whole gzip stream.

## 2. OKX market-data-history, module 1 (tick trades)

**How venues lists it** (`wt-rdc-carrier/deploy/router/venues.py`)
- `okx_funding_patch` (:2141-2163) calls `GET https://www.okx.com/api/v5/public/market-data-history`.
- Its parameters are module, `instType=SWAP`, `instFamilyList` with at most 5 families, `dateAggrType=monthly`, and `begin=end=utc8_ms(month start)`.
- `okx_parse_listing` (:1790-1819) parses the rows.
- `OKX_URL_RE` (:235-239) allows only `candlesticks|swaprates`, so it needs `trades` added.

**Listing calls.** Six calls with `module=1` and `instFamilyList=BTC-USDT,ETH-USDT,BTC-USDC,ETH-USDC,SOL-USDT`. All returned 200 with code `"0"`. Sizes are sizeMB:

| month (UTC+8) | files and sizeMB |
|---|---|
| 2021-10 | BTC-USDT 101.34, ETH-USDT 132.71, SOL-USDT 94.5 (no USDC) |
| 2022-10 | BTC-USDT 85.36, BTC-USDC 1.16, ETH-USDT 181.8, ETH-USDC 1.27, SOL-USDT 12.98 |
| 2023-10 | BTC-USDT 125.96, BTC-USDC 2.04, ETH-USDT 117.63, ETH-USDC 2.05, SOL-USDT 80.73 |
| 2024-10 | BTC-USDT 256.31, BTC-USDC 7.34, ETH-USDT 252.68, ETH-USDC 4.05, SOL-USDT 182.32 |
| 2025-10 | BTC-USDT 557.41, BTC-USDC 14.01, ETH-USDT 1114.87, ETH-USDC 17.09, SOL-USDT 462.89 |
| 2026-10 | BTC-USDT 402.35, ETH-USDT 591.17, SOL-USDT 174.02 (no USDC) |

**Answer shape**
- `data[]` holds {dateAggrType, totalSizeMB, ts, details[]}.
- `details[]` holds {ccy, dateRangeEnd, dateRangeStart, groupSizeMB, instFamily, instId, instType, groupDetails[]}.
- `groupDetails[]` holds {dateTs, filename, sizeMB, url}.
- dateTs is the month start in UTC+8, for example 1633017600000 = 2021-09-30T16:00Z.

**File names and URLs**
- The URL form is `https://static.okx.com/cdn/okex/traderecords/trades/monthly/<YYYYMM>/<FAMILY>-SWAP-trades-<YYYY-MM>.zip?v=1001`. Every URL seen carries `?v=1001`.
- Two regexes matched all 145 listed names and URLs:
  - name: `([A-Z0-9]{1,30}-USD[TC])-SWAP-trades-(\d{4}-\d{2})\.zip`
  - URL: `https://static\.okx\.com/cdn/okex/traderecords/trades/monthly/(\d{6})/([A-Za-z0-9._-]+)(?:\?v=\d{1,6})?`
- The URL's file name equals the listed `filename`.

**Extra listings beyond the requested six**
- Six 10-month window calls covered 2021-11..2026-09 for BTC-USDT and ETH-USDT. They returned 20, 20, 20, 20, 20 and 18 files.
- Together with the six calls above, that gives all 61 months from 2021-10 to 2026-10: 17,329.2 MiB for BTC-USDT and 25,559.1 MiB for ETH-USDT.

**CDN behaviour** (static.okx.com, Server Tengine, CloudFront)
- HEAD returns 200 with `Accept-Ranges: bytes`.
- Range IS honoured: `bytes=0-65535` and `bytes=-65536` returned 206 on 20 of 20 requests.
- Every file has a base64 Content-MD5. The ETag is the same MD5 in uppercase hex, checked on 2 files. venues `md5_wanted` (:1862-1875) accepts both.
- sizeMB is MiB: Content-Length / 2^20 matched sizeMB on all 9 HEADs.
- OKX re-publishes old files. Every sampled old file has a 2026 Last-Modified, for example:
  - BTC-USDT 2021-10: 2026-02-10
  - BTC-USDT 2024-10 and 2025-10: 2026-11-09

**Zip structure.** I read head and tail for 4 files (BTC-USDT 2021-10, 2025-10 and 2026-10, and BTC-USDC 2024-10) and the head only for 12 more BTC-USDT months.
- Each zip has 1 member, `<FAMILY>-SWAP-trades-<YYYY-MM>.csv`, compressed with deflate. There is no data descriptor and no comment.
- Members up to about 1.2 GB uncompressed have version 20 and no extra field.
- Members above 2^31 B have version 45 and a ZIP64 extra field (0x0001) in both the local and central headers. These are BTC-USDT 2024-10 (2,371,859,789 B), 2026-10 (4,286,002,135 B) and 2025-10 (5,508,072,535 B, above 4 GiB).
- None of them has ZIP64 end records.
- The size at which the ZIP64 extra starts: NOT MEASURED.

**CSV layout:** English headers, UTF-8 without BOM, CRLF line ends.
- O1 has 6 columns: `instrument_name,trade_id,side,price,size,created_time`. It runs up to 2024-09.
- O2 is O1 plus `,source` (values 0 and 1), 7 columns. It starts in 2024-10 (bisected) and also appears in BTC-USDC 2024-10.
- The time column is index 5, `created_time`, in epoch milliseconds, in both forms.
- side is uppercase `BUY`/`SELL` up to 2022-07 and lowercase from 2022-08 (bisected).
- BTC-USDT 2021-10 lists every trade twice: in its first 64 KiB there are 12,333 rows but only 6,167 distinct trade_id, one BUY and one SELL row per id. From 2021-11 each id appears once (bisected).
  - Only the prefix was measured. The whole 2021-10 file, and the daily and allswap files, are NOT MEASURED.
- Within each prefix, created_time and trade_id never decrease.
- A first row can fall before the UTC+8 month start: 2022-08 starts 5.265 s before it and 2022-10 starts 0.39 s before. Overlap at month end with the next file: NOT MEASURED.
- No Chinese headers appeared in the 13 sampled monthly files. Daily and allswap trade files were not sampled.

## 3. Kraken Futures executions history

**Earlier probe (PRIOR).** Its scripts are in the session scratchpad, not in `.cache`:
- `scratchpad/venue-sizes/kraken/calib.py`
- `scratchpad/krakenpf/{sample,probe3,probe4}.py`
- results in workflow journals `wf_faa89a7d-9a3` and `wf_45b26ead-149`

What that probe found:
- Endpoint: `https://futures.kraken.com/api/history/v3/market/{SYMBOL}/executions?since={ms}&before={ms}&sort=asc&count=1000&continuation_token={token}`
- Pages hold a fixed 1,000 executions; probe4 had tried count=5000.
- The whole history is about 699,350 requests, the last 12 months about 243,921.
- Kraken's rate-limit guide puts no cost budget on public endpoints, so Cloudflare is the only limit.
- About 808 B of raw JSON per execution, and about 108 KB of gzip per page on the wire.

**Measured now for PF_XBTUSD.** All three calls returned 200 application/json, chunked, with no rate-limit headers.

| call | parameters | answer |
|---|---|---|
| 1 | `since=1795564800000&before=1795568400000&sort=asc&count=1000` | `len` 1000, 1000 elements, 2026-11-25T00:00:00.640Z..00:10:23.249Z, header `Is-Truncated: true` |
| 2 | same plus `continuation_token=<token from call 1>` | 1000 elements, starting at exactly call 1's last ms, 0 uid overlap; echoes header `Continuation-Token` |
| 3 | `since=1514764800000&sort=asc&count=1000` | first execution 2022-03-23T10:03:53.450Z, which matches the first trade-count day 2022-03-23 (PRIOR, `krakenpf/counts.json`) |

**Answer shape**
- The body is `{len, elements[], continuationToken}`.
- The body `continuationToken` equals the header `Next-Continuation-Token`. The token is base64 of `<ms>/<number>`, for example `1795565423249/640127238449`.
- Each element has `uid`, an int `timestamp`, and `event.Execution`. The element timestamp equals the execution timestamp in all 3,000 rows.
- `event.Execution.execution` has uid, timestamp, quantity, price, markPrice, limitFilled (bool), usdValue, makerOrder and takerOrder.
- Each order has {uid, tradeable, direction, quantity, timestamp, limitPrice, orderType, reduceOnly, lastUpdateTimestamp}.
- `takerReducedQuantity` was an empty string in all 3,000 rows.
- Numbers are strings, except timestamps.
- Within a page, timestamps never decrease and execution uids are unique.

**No `executionType` field exists.** The only marker of the trade type is the order's `orderType`:
- maker orders: Post, Limit
- taker orders: Market, IoC, Limit, FillOrKill, PartialLiquidation
- PartialLiquidation appeared on 29 takers in call 2, all with `reduceOnly: true`.
- Names for full liquidation, assignment, termination and block trades: NOT MEASURED.

**Not measured:**
- the default count and sort, and whether a count above 1000 is accepted
- whether `before` is exclusive
- the camelCase `continuationToken=` query used by sample.py (`continuation_token=` is confirmed to work)
- REST against live WebSocket trades, which needs the router's live recorder

## 4. Largest files seen (HEAD Content-Length)

**Bybit daily** (10 candidate HEADs)

| day | BTCUSDT (B) | ETHUSDT (B) |
|---|---|---|
| 2021-05-19 | 17,336,408 | 11,182,164 |
| 2022-11-09 | 95,229,207 | 76,752,294 |
| 2024-08-05 | 259,486,312 | 232,887,540 |
| 2025-10-10 | 297,938,570 | 269,516,028 |
| 2026-02-05 | 388,711,626 | 324,410,240 |

- The largest seen is `https://public.bybit.com/trading/BTCUSDT/BTCUSDT2026-02-05.csv.gz` at 388,711,626 B.
- PRIOR: ETHUSDT's largest day over 2025-11..2026-10 was 324,410,240 B on 2026-02-05 (`venue-sizes/bybit_calib_days.json`).
- The largest file in the whole plan: NOT MEASURED.

**OKX monthly** (all 145 listed files)
- The largest seen is `https://static.okx.com/cdn/okex/traderecords/trades/monthly/202602/ETH-USDT-SWAP-trades-2026-02.zip?v=1001` at 1,378,457,097 B (listed 1314.6 MiB).
- Next is ETH-USDT 2025-10 at 1,169,021,035 B.
- BTC-USDT's largest month is 2026-02 at 919.44 MiB (listing only, no HEAD).
- Other families outside the six sampled months: NOT MEASURED.

**Two facts that change the design's verify checks (2.3, 2.4):**
- **Bybit:** files up to 2021-12-06 are in descending order, and 2021-12-07..2022-12-20 have integer-second timestamps.
- **OKX:** there are 6- and 7-column layouts, and the BTC-USDT 2021-10 file lists each trade twice.