# OKX public market history: research notes

Written 2026-10-16 by the OKX data investigator (workflow subagent). Scope: 1-minute OHLCV for USDT linear perpetuals (listed and delisted), funding history, open interest. The data is used only to check patterns found on Binance. No account, no key, no trading.

Evidence tags:
- **[LIVE]**: measured by me on 2026-10-15 between about 20:56 and 21:15 UTC with keyless GETs from the user's Windows PC. About 50 small API calls plus 3 sample files; the largest sample was 3.7 MB. Raw responses and headers are in `.cache/venues/okx-evidence/`, and the probe scripts are there too.
- **[DOC]**: taken from the official page named in the line.
- **[UNVERIFIED]**: an inference or a claim I could not check.

Official sources used:
- API v5 docs: https://www.okx.com/docs-v5/en/. I fetched the full page and read the sections for "Get historical market data", "GET / Candlesticks", "GET / Candlesticks history", "Get funding rate history", "Get open interest", "Get contract open interest history", "Get instruments", "Rate Limits" and "Error codes".
- Historical data page: https://www.okx.com/historical-data. The address https://www.okx.com/data-download returns 404.
- OKX API Agreement: https://www.okx.com/help/okx-api-agreement (published 2026-03-26, last updated 2026-07-28).
- OKX Terms of Service: https://www.okx.com/help/terms-of-service (last updated 2026-09-17).

---

## 1. Summary

- OKX has an **official JSON listing API for its bulk archive**: `GET https://www.okx.com/api/v5/public/market-data-history`. Each call returns the exact download URL, file name and size of every archive file in a date window, so no HTML has to be scraped. [DOC][LIVE]
- One call with `instFamilyList=ANY` returns **one file per day that holds the 1-minute candles of every perpetual swap**: `allswap-candlesticks-YYYY-MM-DD.zip`. The same works for funding with `allswap-fundingrates-YYYY-MM-DD.zip`. [LIVE]
- **The archive includes delisted contracts.** In the 2021-09-01 file, 49 of the 109 `*-USDT-SWAP` names are not listed today. 34 of them carry an `#OLD#<ms>` suffix. [LIVE]
- **Coverage starts on 2021-09-01** (UTC+8) for both candles and funding. The website still advertises later start dates (candles "from July 2023", funding "from March 2022"). The API listing is the one to trust. [LIVE] vs [DOC historical-data page]
- **Total size:** about 9.8 GB of zip files for the full archive from 2021-09-01 to 2026-10-14 (1,870 daily files). The last 3 years are about 7.2 GB. Each new day adds about 10–11 MB of candles and about 15 KB of funding. [LIVE estimate]
- **Integrity:** each file has HTTP `Content-MD5` (base64 MD5) and `ETag` (hex MD5) headers. Both matched the MD5 of the downloaded body on all 3 sample files. [LIVE]
- **Day boundaries are UTC+8, not UTC**, both for file days and for the API date parameters. [DOC][LIVE]
- **Open interest has no archive.** OKX keeps only daily open interest since 2024-01-01, plus the latest 1,440 points for intraday periods. Finer history has to be collected from now on. [DOC][LIVE]
- **Terms:** private personal non-commercial use for one's own trading research fits the licence. Redistribution, publication, any third-party or commercial use, and excessive automated load are prohibited. See section 8.

---

## 2. Bulk archive (primary source)

### 2.1 Listing API (stable, JSON, no scraping)

`GET https://www.okx.com/api/v5/public/market-data-history` [DOC "Get historical market data"]

- Rate limit is **5 requests per 2 s per IP**. [DOC]
- Parameters:
  - `module`: `1` = tick trades, `2` = **1-minute candles**, `3` = **funding rate**, `4`/`5`/`6` = order books, `11` = borrowing rate.
  - `instType=SWAP`
  - `instFamilyList`: either `ANY` or up to 10 families such as `BTC-USDT`.
  - `dateAggrType`: `daily` or `monthly`.
  - `begin` and `end`: millisecond timestamps, both inclusive. Only the date part counts, and **the date is computed in UTC+8 for modules 1, 2, 3 and 11**.
- The window can be at most **10 days for daily** and **10 months for monthly**. When more files exist, the newest ones (those closest to `end`) are returned first. [DOC]
- `ANY` works **only with daily**, and only for modules 1, 2, 3 and 11. For module 3, daily works only with `ANY`; monthly needs named families. [DOC]
  - [LIVE] module 3 with `ANY` and monthly returned an empty list.
  - [LIVE] module 3 with `BTC-USDT` and monthly returned 10 files.
- Response fields are `details[].groupDetails[]` with `{dateTs, filename, sizeMB, url}`. `sizeMB` is rounded to 2 decimals, and small files show `"0"`. When nothing exists, `details` is `[]` and `code` is `"0"` (an empty list is not an error). [DOC][LIVE]
- Measured response time was 0.3–1.5 s, and responses were 0.1–2.5 KB. [LIVE]

Exact calls I used [LIVE]:

```
# all perpetuals, 1m candles, daily files (window ≤ 10 days, UTC+8 dates)
GET /api/v5/public/market-data-history?module=2&instType=SWAP&instFamilyList=ANY&dateAggrType=daily&begin=1791820800000&end=1791993600000
 -> allswap-candlesticks-2026-10-14.zip (10.36 MB), allswap-candlesticks-2026-10-13.zip (10.84 MB)
    url = https://static.okx.com/cdn/okex/traderecords/candlesticks/daily/20261014/allswap-candlesticks-2026-10-14.zip?v=1001

# all perpetuals, funding, daily
GET /api/v5/public/market-data-history?module=3&instType=SWAP&instFamilyList=ANY&dateAggrType=daily&begin=1791820800000&end=1791907200000
 -> https://static.okx.com/cdn/okex/traderecords/swaprates/daily/20261014/allswap-fundingrates-2026-10-14.zip?v=1001

# one family, monthly (works for delisted families too, e.g. ANC-USDT 2021-09..2022-05)
GET /api/v5/public/market-data-history?module=2&instType=SWAP&instFamilyList=BTC-USDT&dateAggrType=monthly&begin=1764518400000&end=1790697600000
 -> https://static.okx.com/cdn/okex/traderecords/candlesticks/monthly/202609/BTC-USDT-SWAP-candlesticks-2026-09.zip?v=1001  (1.2 MB)
```

URL patterns observed [LIVE]:

| Data | Daily (all swaps) | Monthly (per instrument) |
|---|---|---|
| 1m candles | `https://static.okx.com/cdn/okex/traderecords/candlesticks/daily/YYYYMMDD/allswap-candlesticks-YYYY-MM-DD.zip` | `.../candlesticks/monthly/YYYYMM/<INST>-candlesticks-YYYY-MM.zip` |
| Funding | `.../swaprates/daily/YYYYMMDD/allswap-fundingrates-YYYY-MM-DD.zip` | `<INST>-fundingrates-YYYY-MM.zip` (month folder name not fetched; take the URL from the API) |
| Trades | `.../trades/daily/YYYYMMDD/allswap-trades-YYYY-MM-DD.zip` (312–389 MB/day) | – |

- The API returns URLs ending in `?v=1001`. The file also loads without it: a HEAD request without `?v` returned 200 [LIVE]. **Use the URL exactly as the API returns it.**
- There is **no bucket or directory listing**. `GET .../candlesticks/daily/20210901/` returns 404 `NoSuchKey`. Hosting is Alibaba OSS behind CloudFront. [LIVE]

### 2.2 File format [LIVE: three samples]

Each file is a zip holding one CSV with the same base name.

**Candles** (both daily `allswap` files and monthly per-instrument files):

```
instrument_name,open,high,low,close,vol,vol_ccy,vol_quote,open_time,confirm
BTC-USDT-SWAP,78542.2,78568.2,78510.5,78531.4,5186.29,51.8629,4073173.5933,1788192000000,1     (2026-09 monthly)
1INCH-USD-SWAP#OLD#1744099803570,3.120999999999999996,...,319,None,None,1630425600000,1     (2021-09-01 daily)
```

- `open_time` is the minute open time in epoch milliseconds (UTC). `vol` is in contracts, `vol_ccy` in base coin, `vol_quote` in USDT.
- The 2021-09-01 file covers `open_time` from 1630425600000 (2021-08-31 16:00 UTC) to 1630511940000. That is **one UTC+8 day**.
- The 2021-09-01 file holds 150 instruments and 216,000 rows: **every instrument has exactly 1,440 rows**. 7.4 % of rows have `vol=0`, so quiet minutes are filled in. All rows have `confirm=1`.
- Old files carry binary-float noise such as `47415.400000000001455192`, and `vol_ccy`/`vol_quote` are `None`. The 2026-09 file has clean decimals and both volume fields filled.
  - When the volume fields switch from `None` to real values is **[UNVERIFIED]**. It is somewhere between 2021-09 and 2026-09.
- **Archive and REST agree.** The first 3 minutes of BTC-USDT-SWAP on 2021-09-01 have the same OHLC and `vol` in the archive and in REST `history-candles`, once the float noise is rounded. REST also fills `volCcy` and `volCcyQuote` for those bars.
- Compression is about 7.9× for old files (3.67 MB zip, 29.0 MB CSV) and about 3.1× for new ones (1.26 MB zip, 3.92 MB CSV).

**Funding:**

```
instrument_name,funding_rate,funding_time
BTC-USDT-SWAP,0.0000484206016569,1791907200000
```

- The 2026-10-14 file has 2,144 rows for 500 instruments, with 3, 6 or 8 rows per day each, so the funding interval varies by contract.
- The values match REST `funding-rate-history` `realizedRate` (which equals `fundingRate`) exactly for BTC-USDT-SWAP on that day. [LIVE]

### 2.3 Delisted symbols / survivorship [LIVE]

The `allswap` daily file contains every swap that existed that day, including contracts delisted since.

On 2021-09-01:
- 109 names match `*-USDT-SWAP*`. 49 of them are absent from today's `GET /api/v5/public/instruments?instType=SWAP`.
- Examples without a suffix: `ANC-USDT-SWAP`, `BNT-USDT-SWAP`, `BTM-USDT-SWAP`, `BZZ-USDT-SWAP`, `CONV-USDT-SWAP`, `CVC-USDT-SWAP`, `BTTOLD-USDT-SWAP`.

The suffix `#OLD#<ms>` appears on 34 names, for example `ANT-USDT-SWAP#OLD#1716451253696` (2024-05-23) and `CQT-USDT-SWAP#OLD#1661587270062` (2022-08-27).
- The number looks like the delist or rename time. **[UNVERIFIED]**: this is inferred, not documented.
- Some of these bases are live again as **new** contracts: DASH, ENJ, ZEC and ZEN all appear as `X-USDT-SWAP#OLD#…` and also as live `X-USDT-SWAP`.
- So the full `instrument_name` string, suffix included, must be the series key. Never join an `#OLD#` series to the live contract of the same name.

Per-family monthly listing also works for delisted families. ANC-USDT returned 9 monthly files, 2021-09 to 2022-05. [LIVE]

The live instrument endpoint only lists live contracts. It returned 505 SWAP instruments [LIVE]:
- 489 USDT linear: `instCategory` 1 = crypto (286), 3 = stocks (194), 4 = commodities (9).
- 15 USD inverse.
- 1 pre-open.

`allswap` files mix all of these, so filter by name `-USDT-SWAP`. To keep crypto only, use live `instCategory=1`. The category of delisted names is not published. **[UNVERIFIED]**: that all stock and commodity perps are recent listings.

### 2.4 Coverage and gaps [LIVE]

- **Candles, daily `ANY`:** the first file is `allswap-candlesticks-2021-09-01.zip`. Nothing exists for 2021-08-27..31 or for 2020-01-01..03.
  - All 13 sampled 10-day windows (2021-09 → 2026-10) were complete, with 10 of 10 days present.
  - A full gap scan is **[UNVERIFIED]**. The downloader's first listing pass will produce it as a side effect.
- **Candles, BTC-USDT monthly:** files exist from 2021-09 onward. Nothing exists for 2019 or 2020.
- **Funding:**
  - Daily `ANY` files exist for 2021-09-01..2021-09-30.
  - **Daily is empty for 2021-10-01..2022-01-11** (and possibly later). Monthly BTC-USDT funding is also missing 2021-10, 2021-11 and 2021-12, then present from 2022-01.
  - So there is a **true gap from 2021-10 to 2021-12 in every form**. For 2022-01 until daily resumes, use monthly per-family files.
  - The exact date daily resumes is **[UNVERIFIED]**. The website says "March 2022".
- **Backfill rewrites files.** The docs say "Historical data backfill is currently in progress" [DOC]. Old files are regenerated: `allswap-candlesticks-2021-09-01.zip` has `Last-Modified: Sat, 31 Jan 2026`. Keep ETags and re-check them.

### 2.5 Publication delay

- [DOC] "Most data for modules 1, 2, 3, 11 is typically available on T+2."
- [LIVE] `allswap-candlesticks-2026-10-14.zip` (UTC+8 day ending 2026-10-14 16:00 UTC) has `Last-Modified: Wed, 14 Oct 2026 23:04:46 GMT`, about **7 h after the UTC+8 day closes**. The funding file was published at 23:04:51 GMT.
- At 20:56 UTC on 2026-10-15, the 2026-10-14 file was listed and the 2026-10-15 file was not, as expected.
- Monthly `BTC-USDT-SWAP-candlesticks-2026-09.zip` was published 2026-10-01 03:10 GMT, about 11 h after month end.
- Plan for about 23:05 UTC on the same UTC date as the UTC+8 day's end, with T+2 as the worst case.

### 2.6 Checksums [LIVE]

- No checksum sidecar files are published.
- Every file response carries `Content-MD5` (base64 MD5), `ETag` (uppercase hex MD5) and `x-oss-hash-crc64ecma`.
- I checked 3 of 3 sample files: `md5(body)` equalled both `Content-MD5` and `ETag`.
  - `fund-2026-10-14`: `2E99C92D…D375`
  - `cand-2021-09-01`: `A3FDA69B…1149`
  - `BTC 2026-09`: `F4125FC9…3D88`
- `Content-Length` is present and `Accept-Ranges: bytes` is supported.
- Measured throughput for one stream was **5.9 MB/s** (3.67 MB in 0.62 s, CloudFront POP `JED50`). This was from the user's PC; the router was not measured.

---

## 3. REST endpoints (fallback and live edge)

All are public, keyless and rate-limited per IP. A rate-limit hit returns `code 50011`, with HTTP 429 or 200 [DOC Error codes]. No rate-limit headers are returned [LIVE: none seen].

| Purpose | Endpoint | Max `limit` | Limit [DOC] | Depth |
|---|---|---|---|---|
| 1m candles, recent | `GET /api/v5/market/candles?instId=X-USDT-SWAP&bar=1m&limit=300` | 300 | 40 req/2 s, IP | latest 1,440 bars only [DOC] |
| 1m candles, history | `GET /api/v5/market/history-candles?instId=X-USDT-SWAP&bar=1m&limit=300&after=<ms>` | **300** [DOC][LIVE: 300 rows returned] | **20 req/2 s, IP** | from listing for **live** instruments. BTC-USDT-SWAP returns data on 2019-12-22, nothing for `after=2019-12-01`; it was listed 2019-11-12 [LIVE]. **Delisted instruments: `51001 Instrument ID … doesn't exist`** (ANC-USDT-SWAP) [LIVE] |
| Funding history | `GET /api/v5/public/funding-rate-history?instId=X-USDT-SWAP&limit=400&after=<fundingTime>` | 400 | 10 req/2 s, IP + instId | **3 months only** [DOC]. Live: 283 rows back to 2026-07-13; `after=2024-01-01` gives empty |
| OI snapshot, all swaps | `GET /api/v5/public/open-interest?instType=SWAP` | – | 20 req/2 s, IP + instId | now only; 504 rows, 69 KB per call [LIVE] |
| OI history | `GET /api/v5/rubik/stat/contracts/open-interest-history?instId=X-USDT-SWAP&period=1D&limit=100&end=<ms>` | 100 | 10 req/2 s, IP + instId | `1D` back to 2024-01-01 [DOC][LIVE: row at 2023-12-31 16:00 UTC]. `5m` and `1H`: only the latest 1,440 entries; older `end` returns empty [LIVE] |
| Instrument list (live only) | `GET /api/v5/public/instruments?instType=SWAP` | – | 20 req/2 s, IP + instType | 505 rows, 543 KB [LIVE] |

Pagination for candles: `after=<ts>` returns bars **older** than ts, newest first. To walk backwards, pass the oldest `ts` from the previous page as `after`. `before=<ts>` returns newer bars. [DOC]

REST row format: `[ts,o,h,l,c,vol,volCcy,volCcyQuote,confirm]`. The newest bar may have `confirm=0` (still forming) [LIVE], so drop it.

Volume quirk:
- The BTC-USDT-SWAP bar at 2019-12-31 23:59 has `vol=169` and `volCcy=0.0169`, a ratio of 0.0001. Today `ctVal` is 0.01, and on 2020-12-31 the ratio is 0.01 [LIVE].
- So either the contract size changed or old values are inconsistent **[UNVERIFIED]**.
- Prefer `vol_quote`/`volCcyQuote` over `vol × ctVal`. `ctVal` of delisted contracts is not available from any endpoint I found **[UNVERIFIED that none exists]**.

---

## 4. Size and request estimates (1m candles, USDT linear perpetuals)

Method:
- File sizes come from 13 listing windows, each 2–10 days: 2021-09, 2022-03, 2022-09, 2023-03, 2023-10, 2024-03, 2024-09, 2025-03, 2025-09, 2026-03, 2026-06, 2026-09 and 2026-10 [LIVE].
- Average zip MB per day in those windows: 3.47, 3.65, 3.05, 3.08, 3.64, 5.79, 5.10, 7.14, 6.48, 7.02, 8.73, 9.22, 10.60.
- These were integrated piecewise-linearly over every day.

| Scope | Files | Zip size | CSV if unzipped | Requests |
|---|---|---|---|---|
| **Archive, full** (2021-09-01 → 2026-10-14) | 1,870 candle + ~1,780 funding (+ ~30 monthly funding for Jan–Feb 2022) | **≈ 9.8 GB** candles + < 30 MB funding | ≈ 35–75 GB (do not unzip to disk) | ≈ 187 + ~180 listing calls + ≈ 3,700 file GETs ≈ **4,100** |
| **Archive, last 3 years** (2023-10-15 → 2026-10-14) | 1,096 + 1,096 | **≈ 7.2 GB** | ≈ 25–45 GB | ≈ 220 listing + 2,192 GETs ≈ **2,400** |
| **REST, full** (live instruments only, from `listTime`) | – | ≈ 37 GB JSON (88 B/bar) | – | 425 M bars / 300 ≈ **1.42 M requests**; 39 h at the 10 req/s maximum, ≈ 98 h at a polite 4 req/s. **Excludes delisted** |
| **REST, last 3 years** (live only) | – | ≈ 27 GB JSON | – | 313 M bars / 300 ≈ **1.04 M requests**; 29 h max, ≈ 72 h polite |
| **Daily increment** | 1 candle + 1 funding file + 2 listing calls | **≈ 10–11 MB** candles (10.36 and 10.84 MB measured) + ≈ 15 KB funding; growth ≈ 3.9 GB/year at today's size | ≈ 30–35 MB | 4 |
| Daily increment via REST | – | ≈ 62 MB JSON | – | 489 × 1,440 / 300 ≈ 2,350 requests (+ funding) |

Notes on these estimates:
- The archive figures include all swaps (USD inverse and stock perps too), because the file cannot be filtered before download. USDT linear rows were 73 % of the 2021-09-01 file and are ≈ 97 % of live instruments now.
- Bandwidth: 9.8 GB at 4 MB/s (≈ 32 Mbit/s) takes ≈ 41 min. At 2 MB/s it takes ≈ 1.4 h. Either is negligible next to the 300 Mbit/s line.
- Optional open-interest collection: snapshot `public/open-interest?instType=SWAP` every 5 min. That is 288 calls a day at 69 KB each ≈ 20 MB/day raw, or ≈ 3–4 MB/day gzipped [estimate]. A one-time `1D` backfill since 2024-01 costs ≈ 489 × 11 ≈ 5,400 calls.

---

## 5. Recommendation

### PRIMARY: official daily `allswap` archive, discovered through the listing API

1. **List.** Loop `begin`/`end` in 10-day windows, computing dates in **UTC+8**, from 2021-09-01 to today:
   ```
   https://www.okx.com/api/v5/public/market-data-history?module=2&instType=SWAP&instFamilyList=ANY&dateAggrType=daily&begin=<ms>&end=<ms>
   https://www.okx.com/api/v5/public/market-data-history?module=3&instType=SWAP&instFamilyList=ANY&dateAggrType=daily&begin=<ms>&end=<ms>
   ```
   Treat `code!="0"` as an error. Treat `details==[]` as "no file for these days" and record it in a gaps list.
2. **Download** each `url` exactly as returned.
   - Write to a temp file, then compute MD5 and compare it with the `Content-MD5` header (base64). Rename into place only when they match.
   - Store `filename, url, bytes, content_md5, etag, last_modified, fetched_at` in a `manifest.jsonl`.
   - Keep the original zips unmodified as the source of truth. Suggested layout:
     - `/data/archive/okx/candles_1m/daily/allswap-candlesticks-YYYY-MM-DD.zip`
     - `/data/archive/okx/funding/daily/allswap-fundingrates-YYYY-MM-DD.zip`
     - `/data/archive/okx/funding/monthly/<INST>-fundingrates-YYYY-MM.zip`
     - `/data/archive/okx/manifest.jsonl`
3. **Funding gap patch.** For 2022-01 until daily `ANY` resumes, call module 3 `monthly` with `instFamilyList` set to the families seen in that period's candle files, 10 per call.
   - Family = name without `-SWAP` and without the `#OLD#…` suffix. **[UNVERIFIED]**: how `#OLD#` families are addressed in that parameter.
   - Accept that 2021-10..2021-12 funding does not exist in the archive.
4. **Parsing** happens later and off the router's critical path; the stdlib modules `zipfile` and `csv` are enough.
   - Filter `instrument_name` with `^[A-Z0-9]+-USDT-SWAP(#OLD#\d+)?$`.
   - Key series by the full name.
   - Parse prices with `Decimal`, or round to 12 significant digits, to strip float noise.
   - Treat `None` as missing.
   - Split by `open_time`, never by file name, because files are UTC+8 days.
5. **Automatic update.** Run a timer twice a day, at 00:30 UTC and 12:30 UTC.
   - Each run re-lists the **last 10 days** for modules 2 and 3 and downloads any file missing from the manifest. This makes it idempotent and self-healing after downtime of up to 10 days. A longer outage triggers the full walk from step 1.
   - Once a month, send a HEAD to every manifest file at 1 per second (≈ 31 min) and re-download any whose `ETag` changed. Backfill rewrites are real, as section 2.4 shows.
6. **Pacing.**
   - Listing API: at most **1 call per 1.5 s**, one at a time (the documented limit is 2.5/s).
   - Files: **one download at a time**, throttled to **4 MB/s (≈ 32 Mbit/s)**, with a 0.5 s pause between files. Together with the Binance mirror at 100 Mbit/s and a Bybit job of similar size, this leaves the 300 Mbit/s line well below saturation.
   - On `50011`, HTTP 429 or 5xx, back off exponentially (10 s, 20 s, 40 s and up to 10 min, with jitter) and retry up to 6 times.
   - On `NoSuchKey`/404 for a URL the API listed, retry next run and log it.
   - Send a fixed User-Agent that names the tool.
   - Do not run parallel connections against `static.okx.com`.

### FALLBACK: REST `history-candles`, live instruments only

Use this in three cases: an archive day is missing or corrupt for a still-listed contract; history before 2021-09-01 is wanted (it will be survivorship-biased, live contracts only); or the newest 1–2 days are needed before archive publication.

```
GET https://www.okx.com/api/v5/market/history-candles?instId=<X>-USDT-SWAP&bar=1m&limit=300&after=<oldest ts of previous page>
```

- Pace at **≤ 4 requests/s** in a single stream (the documented limit is 10/s).
- Same backoff as above.
- Drop the row with `confirm=0`.
- Stop when `data==[]`.
- Delisted instruments cannot be fetched this way.

For funding: before archive publication, use `funding-rate-history?instId=…&limit=400`, which covers 3 months.

For open interest, collect from now on:
- Every 5 min: `GET https://www.okx.com/api/v5/public/open-interest?instType=SWAP` (1 call, all swaps).
- To repair gaps of up to 5 days: `rubik/stat/contracts/open-interest-history?period=5m`.
- One-time daily backfill since 2024-01-01: `period=1D`.

Raw tick trades (`module=1`, `allswap-trades-*.zip`, 312–389 MB/day) are **not needed**, because a 1-minute candle archive exists.

---

## 6. Gotchas for the implementer

1. **UTC+8 everywhere** in the archive: file days, API `begin`/`end`, and `dateRangeStart`/`dataTs`. Order-book modules use UTC+0. [DOC] Binance files are UTC days.
2. A `#OLD#<ms>` suffix marks old or delisted contracts. A live contract with the same base name is a different contract.
3. Old files contain binary-float noise in prices, and `vol_ccy`/`vol_quote` are `None`.
4. Zero-volume minutes are present as rows. Check how OHLC is filled for those before comparing returns with Binance.
5. The archive mixes USD inverse, stock and commodity perpetuals with crypto, so filter.
6. Files get regenerated (backfill). Use ETag-based re-check.
7. Each listing window is at most 10 days (daily) or 10 months (monthly). `ANY` works only with daily.
8. The website's coverage statements lag the API.
9. The docs warn that old **trade** files may have Chinese column headers. This does not matter for candles.
10. `ctVal` of delisted contracts is unknown, so use `vol_quote` where present.

---

## 7. What is unverified

- A full day-by-day gap list for candles from 2021-09-01 to today. Only 13 windows were sampled, all complete.
- The exact date daily `ANY` funding files resume in 2022.
- The month in which `vol_ccy`/`vol_quote` stop being `None` in the archive.
- What the `#OLD#<ms>` number means exactly.
- Whether `instFamilyList` accepts `#OLD#` families.
- Whether the rubik open-interest history works for delisted instruments. It probably does not.
- Router-side download speed. Only PC-side speed was measured, at 5.9 MB/s.
- The size estimates between sampled windows, which were interpolated.

---

## 8. Terms of use

OKX API Agreement, https://www.okx.com/help/okx-api-agreement (last updated 2026-07-28), which supplements the OKX ToS:
- **§1.8** defines Market Data to include candles, funding, open interest and trade history, whether obtained "with or without authentication" from public endpoints.
- **§3(a)** says public endpoints remain subject to the Agreement.
- **§9.2:** a revocable, non-transferable licence to use the API services solely for **your own internal purposes**.
- **§9.4:** Market Data may be used **only for your own personal, non-commercial trading purposes**. The section forbids:
  - resale, redistribution, publication or display to any third party, even free, without written consent;
  - building a competing data product, price feed or analytics platform;
  - training ML models that are intended to be commercialised or made available to third parties;
  - automated extraction at a rate or scale beyond what personal trading reasonably needs, or that puts unreasonable load on OKX;
  - circumventing rate limits or other technical measures.
- §9.4 applies equally to people without an OKX account.

OKX Terms of Service (last updated 2026-09-17), **§8.1**: a limited licence, with no copying, distributing, publishing or exploiting of the services beyond permitted purposes.

**Verdict:** private personal research to confirm the user's own trading patterns, with the data kept on the user's router and never shared, is **within the licence** ("own personal, non-commercial trading purposes").

Conditions:
- Do not redistribute or publish the data or derived datasets.
- Do not offer anything built on it to others (signals or a service).
- Stay within the documented rate limits; the pacing above is well under them.
- Using OKX's official bulk-download channel instead of millions of REST calls also best fits the "reasonable scale and load" clause.
- If the project ever becomes commercial or serves third parties, this data must be removed or licensed.

This is my reading of the documents, not legal advice.
