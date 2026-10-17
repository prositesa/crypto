# Bybit public market history: research notes (2026-10-15/16)

Purpose: get Bybit's public history for USDT linear perpetuals and keep it updated, ONLY to check whether
patterns found on Binance also hold on another venue. No account, no key, no trading.

Evidence tags: **[LIVE hh:mm]** = measured by me from this PC on 2026-10-15 (UTC time shown; CloudFront
POP `JED50`, so the egress is the user's line in Saudi Arabia), **[DOC url]** = official Bybit documentation,
**[UNVERIFIED]** = inference or not measured. About 45 keyless requests in total, at most 1 per second.

---

## 0. Answer in one paragraph

Bybit publishes **no bulk archive of 1-minute trade-price candles for perpetuals**. Its official download
products for contracts are tick trades, order book, index-price klines and premium-index klines
([LIVE 21:07] `list-products` on the official history-data page). The way to get 1m OHLCV is the
**public REST API `GET /v5/market/kline`**. It needs no key and returns up to 1000 rows per call. It
serves **delisted symbols too**: tested on BTTUSDT (2022), LUNAUSDT (2022), 1000000VINUUSDT (2024) and
10000COQUSDT (2025). It goes back to each contract's first minute (BTCUSDT 2020-03-25 10:36 UTC).
The symbol universe comes from `instruments-info`: `status=Trading` gives the live contracts and
`status=Closed` gives the delisted ones. Funding and open interest come from two more public endpoints,
each limited to 200 rows per call. The whole crypto history (832 USDT perps, about 915 M one-minute rows)
needs about 0.92 M requests. That is about 26 h at 10 req/s, about 31 GB on the wire and about 15–20 GB
on disk as gzip CSV. A daily update needs about 2 k requests and about 15 MB.
**Fallback:** the daily tick-trade files on `public.bybit.com/trading/`, turned into 1m bars locally.
I checked that this rebuilds the REST candles exactly, but it is about 50–100 times heavier.

---

## 1. Official sources found

| Source | What it is | Use for us |
|---|---|---|
| `https://public.bybit.com/` | Official public file host (S3 behind CloudFront). Static HTML listing pages. [LIVE 20:56] | Tick trades (fallback only) |
| `https://www.bybit.com/en/derivative-activity/history-data` | Official "Historical data download" page (JS app). It downloads files from `public.bybit.com` [LIVE 21:07] | Confirms what is published. Its backend can't be used from a script (see 1.3) |
| `https://api.bybit.com/v5/market/*` (alternative host `api.bytick.com`) | Official public REST market data. Keyless [DOC https://bybit-exchange.github.io/docs/v5/guide] | **Primary**: candles, funding, OI, symbol list |

### 1.1 `public.bybit.com`: what is there [LIVE 20:56–21:00]

The root has 5 folders: `trading/`, `kline_for_metatrader4/`, `premium_index/`, `spot_index/`, `spot/`.

- **`trading/<SYMBOL>/<SYMBOL><YYYY-MM-DD>.csv.gz`**: daily tick trades of derivatives.
  - The `trading/` listing has 2072 symbol folders. 1111 of them are names ending in `USDT`: 798 live
    USDT perps plus 313 not live. Of those 313, 311 are delisted (`status=Closed`) and 6 are pre-market
    (`PreLaunch`). Four closed perps have no folder: BITUSDT, LAYERUSDT, LITENTRYUSDT and MONPROUSDT.
    **So delisted symbols are present.** The rest of the listing is 576 USDT dated futures
    (`BTCUSDT-27DEC24` style), 72 USDC `…PERP`, and inverse contracts (`…USD`, `BTCUSDH25`, …).
  - Coverage: BTCUSDT runs from `BTCUSDT2020-03-25.csv.gz` to `BTCUSDT2026-10-14.csv.gz` (2395 files).
    The delisted 1000000VINUUSDT runs from 2023-11-28 to 2024-02-06 (71 files).
  - Format: gzip CSV. HTTP `Content-Type: text/csv` but the bytes are gzip, with no `Content-Encoding`.
    The header is
    `timestamp,symbol,side,size,price,tickDirection,trdMatchID,grossValue,homeNotional,foreignNotional`
    and recent files add a trailing **`RPI`** column ([LIVE 21:01] the 2026-10-14 file has it, the
    2020-03-25 file does not). `timestamp` is epoch **seconds** with a fraction. The official page's
    field table says "ms", which is wrong. The same table marks `grossValue`, `homeNotional` and
    `foreignNotional` as "Invalid data" ([LIVE 21:08] history-data dialog). `side` is the taker side.
  - Row order is not stable: the 2020 file is mostly newest-first and the 2026 file oldest-first.
    Sort by timestamp.
  - Sizes (HTTP HEAD `Content-Length`, 2026-10-14) [LIVE 21:05]: BTCUSDT 62.5 MB, ETHUSDT 65.2 MB,
    SOLUSDT 17.7 MB, DOGEUSDT 11.3 MB, 0GUSDT 0.66 MB, ZORAUSDT 0.58 MB, ZRXUSDT 0.23 MB.
    BTCUSDT 2020-03-25 was 121 KB.
  - Publication: the daily file for day D appears at about **01:07–01:10 UTC on D+1**. Evidence: the
    `Last-Modified` of `BTCUSDT2026-10-14` is 2026-10-15 01:09:46 and of `1000000VINUUSDT2024-02-05` is
    2024-02-06 01:07:25. The `trading/` index page is rebuilt at about 01:13 UTC and the root index at
    about 02:06 UTC (their `Last-Modified`). CloudFront served the index pages with `Age: 570`, so the
    CDN caches them for minutes [LIVE].
  - **Checksums: none published.** The ETag is the MD5 only for single-part uploads: the 2020-03-25 sample
    has md5 `2bcba5ed0de8182dc4114f5c57f7e07b`, equal to its ETag [LIVE 21:01]. Large files have
    multipart ETags (`"926a…90aa-8"`), which are not an MD5. For those, check `Content-Length` plus a full
    gzip decode.
  - Range requests work (`206`) [LIVE 21:01].
- **`kline_for_metatrader4/<SYM>/<YYYY>/<SYM>_<1|5|15|30|60>_<from>_<to>.csv.gz`**: monthly OHLC files.
  **Not usable.** Only 23 USDT symbols are there. The series is stale: BTCUSDT has 2024-01 to 2024-11,
  then 2025-01 only (December 2024 is missing), and the last file was written on 2025-02-03 [LIVE 20:59].
- **`premium_index/`**: 10 inverse `…USD` symbols only [LIVE 20:58]. **`spot_index/`** and **`spot/`**
  are out of scope.

**Listing without fragile scraping:** S3 list queries are not exposed. `?list-type=2&prefix=…` returns the
same static `index.html` [LIVE 20:57]. `/robots.txt` returns 404 NoSuchKey. The listing pages are
machine-generated "Directory listing for /…" pages with one `<li><a href="NAME">NAME</a></li>` per entry
and **no sizes or dates**. They are regular enough to parse with a single regex on `href="…"`.
A more robust approach is to avoid listing entirely. Take the symbols and their lifetimes from REST
`instruments-info` (§2.5), build the URLs as `trading/<SYM>/<SYM><date>.csv.gz` for each day of each
symbol's life, and treat a 404 as "no file".

### 1.2 Official history-data page (what Bybit says it publishes) [LIVE 21:07]

`GET https://www.bybit.com/x-api/quote/public/support/download/list-products` (called by the page) lists
these products:
- `trade`: spot, contract, option
- `premium_index_kline`: contract, daily
- `index_price_kline`: contract, daily
- `orderbook`: spot, contract, option, daily
- `mark_kline`: **option only**

There is **no last-price kline product, no funding product and no open-interest product.** The page also
says "The data is updated daily at 00:00 (World Standard Time)".

### 1.3 The page's file-list API is browser-only

`/x-api/quote/public/support/download/list-files?bizType=contract&productId=trade&symbols=BTCUSDT&interval=daily&periods=&startDay=2026-10-13&endDay=2026-10-14`
returns `{filename, size, url}` with `url = https://public.bybit.com/trading/...` when called from a real
browser [LIVE 21:08]. With `curl` it returns **HTTP 403 Access Denied (Akamai)** [LIVE 21:08]. It is also
undocumented. **Do not use it from the router.** It only confirms that the official page serves the same
`public.bybit.com` files.

---

## 2. REST API (primary method)

Base URL: `https://api.bybit.com`. `https://api.bytick.com` is documented as an equivalent mainnet host
and returned 200 [LIVE 21:13] [DOC https://bybit-exchange.github.io/docs/v5/guide]. All the calls below
are keyless GETs. "IP addresses located in the US or Mainland China are restricted" (403) [DOC guide].
From this PC all calls returned 200.
**[UNVERIFIED] The router's own egress IP has not been tested (no SSH). Make one test call from the router
first.**

### 2.1 Rate limit [DOC https://bybit-exchange.github.io/docs/v5/rate-limit]

- "600 requests within a 5-second window per IP" (= 120 req/s), applied to all traffic to `api.bybit.com`.
- When the limit is exceeded the API returns **HTTP 403 "access too frequent"**. The docs say to stop all
  sessions and "wait for at least 10 minutes"; the ban lifts automatically.
- Public responses carry no `X-Bapi-Limit-*` headers [LIVE 20:57], so the client must pace itself.
- Latency per call from here: 0.3–0.6 s for a 1000-row kline page, up to 1.1 s with gzip [LIVE].

### 2.2 1-minute candles: `GET /v5/market/kline` [DOC https://bybit-exchange.github.io/docs/v5/market/kline]

- Parameters:
  - `category=linear`
  - `symbol=BTCUSDT`
  - `interval=1`
  - `start` and `end` in ms
  - `limit` in [1, 1000], default 200. `limit=2000` is silently cut to 1000 [LIVE 21:00].
- Rows are `[startTime, open, high, low, close, volume(base), turnover(quote)]`, all strings,
  **newest first** ("Sort in reverse by startTime").
- **Delisted symbols work** [LIVE 21:01, 21:06]: 1000000VINUUSDT (delisted 2024-02-06), 10000COQUSDT
  (2025-10-06), LUNAUSDT 2022-05-10 and BTTUSDT 2022-02-13 each returned 1000 rows. An unknown symbol
  returns `retCode 10001 "params error: Symbol Is Invalid"`.
- **Depth:** BTCUSDT's first candle is 2020-03-25 10:36 UTC, and that matches the first trade in the
  archive (10:36:12) [LIVE 21:00]. Older symbols carry a placeholder `launchTime` of 2018-01-01, so their
  first candle has to be probed. Found [LIVE 21:11]:

  | Symbol | First 1m candle (UTC) |
  |---|---|
  | BCHUSDT | 2020-12-14 06:51 |
  | LINKUSDT | 2020-10-21 09:29 |
  | LTCUSDT | 2020-10-21 09:27 |
  | XTZUSDT | 2020-10-21 09:30 |

- With only `start`, the call returns the first 1000 rows from `start` onward. Use explicit
  `start=T, end=T+999*60000` windows.
- **Minutes with no trades are present as flat, zero-volume rows**, so every page holds exactly 1000 rows.
  The first BTCUSDT page had 362 no-trade minutes [LIVE].
- The newest row is the **still-open** minute (38 s old when queried [LIVE 21:06]); drop it. Docs: close
  "Is the last traded price when the candle is not closed".
- **Candle convention (differs from Binance):** Bybit's open is the previous minute's close.
  - I rebuilt bars from the 2020-03-25 trade file and compared them with REST [LIVE 21:13].
  - Volume was identical in 442/442 traded minutes, and every trade fell inside [low, high].
  - OHLC was identical in 432/442 minutes under the rule "open = previous close, high/low include that open".
  - In the other 10, several trades share the last timestamp, so tie order decides the close.
  - Binance opens on the first trade. **Compare the venues with close-to-close returns**, not open-based ones.
- No trade count and **no taker-buy volume** (Binance klines have both). A pattern that needs taker flow
  needs the trade files (`side` column).
- gzip: send `Accept-Encoding: gzip`. A page shrinks from 63 KB to 36 KB (`content-encoding: gzip`)
  [LIVE 21:00]. Python's `urllib` does not decompress by itself, so call `gzip.decompress`.
- Related endpoints have the same shape (4 price fields, no volume) and go back to 2020-03-25 [LIVE 20:59]:
  `/v5/market/mark-price-kline`, `/v5/market/index-price-kline`, `/v5/market/premium-index-price-kline`.

### 2.3 Funding: `GET /v5/market/funding/history` [DOC https://bybit-exchange.github.io/docs/v5/market/history-fund-rate]

- `limit` in [1, 200], default 200.
- "Passing only `startTime` returns an error". To page back, pass `endTime` only and move it to just
  before the oldest row returned.
- Rows: `{symbol, fundingRate, fundingRateTimestamp}`, newest first [LIVE].
- BTCUSDT funding goes back to 2020-03-25 16:00 [LIVE 20:58]. It works for delisted symbols:
  1000000VINUUSDT to 2024-02-06 08:00, LUNAUSDT to 2022-05-13 00:00 [LIVE].
- **The funding interval varies by symbol.** `fundingInterval` in instruments-info today: 480 min
  for 416 symbols, 240 for 380 and 60 for 2 [LIVE]. Use the timestamps in the data, not a fixed 8 h grid.

### 2.4 Open interest: `GET /v5/market/open-interest` [DOC https://bybit-exchange.github.io/docs/v5/market/open-interest]

- `intervalTime` ∈ {5min, 15min, 30min, 1h, 4h, 1d}. `limit` in [1, 200], default 50.
  `startTime`, `endTime` and `cursor` are all available.
- Rows: `openInterest` ("sum of both sides"), `singleOpenInterest` ("single side") and `timestamp`,
  newest first [LIVE]. **Binance OI is single-sided, so compare against `singleOpenInterest`.**
  [UNVERIFIED that Binance's figure matches this definition exactly.]
- Depth: BTCUSDT 1d OI starts on **2020-08-05**. 5-minute data was present on 2022-01-01. Delisted LUNAUSDT
  1h and VINU 5min both returned rows [LIVE 20:59, 21:06].
- Extra (not requested): `/v5/market/account-ratio` (long/short ratio) returned 500 rows at 5 min [LIVE].

### 2.5 Symbol universe: `GET /v5/market/instruments-info` [DOC https://bybit-exchange.github.io/docs/v5/market/instrument, enum https://bybit-exchange.github.io/docs/v5/enum]

- `category=linear&limit=1000`, paginated with `cursor`. With no `status`, it returns Trading + PendingOpen.
- **`status=Closed` returns the delisted contracts.** This is in the status enum but not in the parameter
  text. LIVE 20:57: 1019 rows over 2 pages:
  - 311 USDT perps
  - 432 USDT futures
  - 259 USDC futures
  - 17 USDC perps
- For perpetuals, `deliveryTime` is the delisting time. The 311 closed USDT perps were delisted between
  2022-02-14 and 2026-10-10. `status=PreLaunch` returns 6 pre-market USDT contracts.
- Live set (LIVE 20:57): 906 linear contracts, of which **798 are USDT `LinearPerpetual`**.
- **`symbolType` mixes TradFi with crypto** in the live USDT perps: '' 393, `innovation` 128, `stock` 213,
  `ETF` 57, `commodity` 4, `forex` 3. **Crypto only = `symbolType` in {'', 'innovation'}: 521 live and
  311 closed.**
- The live/closed lists match the `trading/` folders (§1.1). There are no delistings before 2022 in either
  source.

---

## 3. Size and request estimates (1m candles)

Method: one row per minute from first candle (or `launchTime`) to `deliveryTime` (or now), with
1000 rows per request.
- Wire size uses 34 KB per gzip page (measured: ETHUSDT 2024 page, 35.8 KB).
- Disk size uses about 20 B per row as gzip CSV. Measured 11.3 B (BTCUSDT 2020, sparse) and 19.2 B
  (VINU 2024).
- Plain CSV is about 47–65 B per row.

| Scope | Symbols | Rows | Kline requests | Wire | Disk (csv.gz) | Funding req | OI 1h req | OI 5min req |
|---|---|---|---|---|---|---|---|---|
| Full history, crypto, live+delisted | 832 | 915 M | 915,097 | ~31 GB | ~15–18 GB | 15,276 | 76,648 | 915,097 |
| Last 3 years (from 2023-10-16), crypto | 819 | 727 M | 727,685 | ~25 GB | ~12–15 GB | 12,809 | 61,015 | 727,685 |
| Full, crypto delisted only | 311 | 250 M | 249,745 | 8.5 GB | ~5 GB | 4,338 | 20,963 | — |
| TradFi perps (stock/ETF/…), if wanted | 277 | 34 M | 34,508 | 1.2 GB | 0.7 GB | 516 | 2,989 | — |
| All USDT perps (incl. TradFi), full | 1109 | 949 M | 949,605 | 32 GB | ~19 GB | 15,792 | — | — |

- **Time** at 10 req/s: candles (full, crypto) ≈ 25.4 h; with funding and 1h OI (1.007 M requests)
  ≈ 28 h. Using 5min OI instead of 1h (1.85 M requests) takes about 51 h.
- **Bandwidth:** 10 pages/s × 34 KB ≈ 2.7 Mbit/s, which is negligible next to the 300 Mbit/s line and the
  100 Mbit/s Binance mirror.
- **Daily increment** (521 live crypto perps):
  - 750 k rows ≈ 15 MB on disk
  - 2 kline requests per symbol per day (1440 rows) ≈ 1,042
  - funding ≈ 521 and 1h OI ≈ 521
  - total ≈ 2.1 k requests ≈ 4 min at 10 req/s
  - With TradFi: 798 symbols, about 3.2 k requests.
- **[UNVERIFIED, rough]** The fallback via trade files would be about 0.5–1 GB per day at today's
  activity, so a full-history tick archive is likely 0.5–1.5 TB. That exceeds the free 860 GB once the
  Binance mirror is counted. Process it as a stream (download, aggregate, delete); never keep it.

---

## 4. Terms of use

- The terms page served to this PC (`https://www.bybit.com/en/legal/terms-of-service/terms-of-service`)
  is the **BVAPO (Bybit Virtual Asset Platform Operator, Abu Dhabi, CMA-licensed) General Terms**, "Last
  Updated: 13 October 2026". The PDF is
  `https://www.bybit.com/common-static/compliance/legal/BYBIT/f0f52b6de9c58f9b1f2ebf6696994e7c.pdf`
  [LIVE 21:05]. The preamble says that visiting or using the site or services means agreeing to the terms.
- Relevant clauses (paraphrased):
  - **6.3(k)** forbids robots or other automatic devices to download, data-mine or scrape the Platform or
    its contents.
  - **40.1**: the information sent over the Platform stays Bybit's property.
  - **40.4(a)**: no reproducing or derivative works of data provided through the Platform.
  - **40.4(e)**: no commercial use.
- I found **no separate licence** for `public.bybit.com` files or for API market data, and no explicit
  "personal research use allowed" wording.
- On the other side, Bybit publishes keyless REST endpoints with per-IP limits documented for programmatic
  use, and an official "Historical data download" page that serves these files.
- **My reading (not legal advice):** private, non-commercial research use through the official API and the
  official download host, inside the documented rate limits, is the use these channels exist for. The risk
  is low as long as the data is **not redistributed, sold or published** and the website itself
  (`www.bybit.com/x-api/…`) is **not** scraped. Personal research use is **not explicitly granted**; the
  user should accept that knowingly.

---

## 5. Recommendation

### Method: REST v5, stdlib only, `/data/archive/bybit/...`

1. **Universe** (daily, 4 requests): `GET /v5/market/instruments-info?category=linear&limit=1000` with
   `status` unset, `status=Closed` and `status=PreLaunch`, following `cursor`.
   - Keep `contractType=LinearPerpetual`, `quoteCoin=USDT` and `symbolType ∈ {'', 'innovation'}`.
     Optionally keep a TradFi flag instead of dropping those symbols.
   - Store the raw JSON per day under `/data/archive/bybit/meta/instruments/<date>-<status>.json`.
     Delistings and renames are then reproducible.
2. **Candles:** `GET https://api.bybit.com/v5/market/kline?category=linear&symbol=<S>&interval=1&start=<T>&end=<T+59 940 000>&limit=1000`.
   - Walk T forward from the symbol's first minute in 1000-minute steps. For the first minute: probe with
     `start=1514764800000&limit=1` when `launchTime` < 2020-03-25 (placeholder), otherwise start at
     `launchTime`.
   - Stop at `deliveryTime` for closed symbols, or at the last fully closed minute.
   - Reverse each page to ascending order. Drop rows ≥ the current minute.
   - Write `/data/archive/bybit/klines/1m/<S>/<S>-1m-<YYYY-MM>.csv.gz` with columns
     `open_time_ms,open,high,low,close,volume,turnover`. Seal a month once it is complete; keep the
     current month as `<S>-1m-<YYYY-MM-DD>.csv.gz` daily files, the same idea as the Binance mirror.
   - Resume from the last row on disk. Validation: 1440 rows per full day, strictly increasing timestamps,
     and open = previous close.
3. **Funding:** `GET /v5/market/funding/history?category=linear&symbol=<S>&endTime=<E>&limit=200`.
   Page backwards by setting E to the oldest timestamp minus 1, until fewer than 200 rows come back or E
   falls before launch. Store one file per symbol: `/data/archive/bybit/funding/<S>.csv.gz`.
4. **Open interest:** `GET /v5/market/open-interest?category=linear&symbol=<S>&intervalTime=1h&startTime=<T>&endTime=<T+199h>&limit=200`
   for the backfill (about 77 k requests). Run 5min (`T+199×5min`, about 915 k requests) only if a pattern
   needs Binance-like 5-minute OI. Keep both `openInterest` and `singleOpenInterest`.
5. **Order:** delisted symbols first (they never change, about 250 k requests), then live symbols. If time
   matters, the last 3 years go first. History starts no earlier than 2020-03.
6. **Daily update** at 00:20 UTC: refresh the universe; fetch the previous UTC day for every live symbol
   (2 kline requests), the newest funding page and the newest OI page. For a newly delisted symbol, fetch
   up to `deliveryTime` and seal it.
7. **Pacing:**
   - One global token bucket at **10 req/s** (1/12 of the documented 120 req/s per IP), at most 4
     keep-alive connections, `Accept-Encoding: gzip`, a fixed `User-Agent`.
   - On **HTTP 403**, stop everything for **15 minutes** (the docs say at least 10).
   - On `retCode 10006` or 429, back off exponentially. On 5xx or timeout, retry up to 5 times with backoff.
   - Treat `retCode ≠ 0` as an error. Never write a partial page.
   - Never run two instances (flock, same as `mirror.py`).

### Fallback: tick trades from `public.bybit.com` → local 1m bars

- URL: `https://public.bybit.com/trading/<S>/<S><YYYY-MM-DD>.csv.gz`, for each day from the first to the
  last day of the symbol's life, taken from §5.1 (folders exist for delisted symbols). New days arrive at
  about 01:10 UTC on D+1, so sync at 02:30 UTC like the Binance mirror.
- Integrity: compare against `Content-Length` from HEAD, then a full gzip decode. For non-multipart ETags
  (no `-N` suffix), also check the MD5.
- Bars: sort by `timestamp` (seconds), set open = previous close, take high/low over that open plus the
  trades, close = last trade, volume = Σ`size`, turnover = Σ`price×size`. This matched REST exactly except
  for ties (§2.2).
- Use the fallback only if REST becomes unavailable from the router (geo-block, or delisted symbols removed
  from REST), or if taker-side volume is needed. Pacing: 2–4 parallel downloads with the same 100 Mbit/s
  style cap as the Binance mirror, streamed and deleted after aggregation.
- **[UNVERIFIED]** whether REST candles include the trades flagged `RPI=1` (Retail Price Improvement) in
  the new column. Check one recent day before relying on either source for volume.

### Not to use

- `kline_for_metatrader4/`: 23 symbols, stopped in January 2025.
- `premium_index/`: inverse only.
- `www.bybit.com/x-api/...`: browser-only (Akamai 403) and undocumented.
- Any third-party mirror.

---

## 6. Open items / unverified

- The router's egress IP has not been tested against `api.bybit.com`. The US/China restriction is
  documented; this PC (Saudi line, JED POP) works.
- Exact on-disk size per row across all symbols. 15–20 B/row is an extrapolation from 2 samples.
- The trade-file archive total size (only 9 files measured).
- Whether the open-interest history of every symbol starts at its launch. The docs say "The upper limit
  time you can query is the launch time of the symbol"; only BTCUSDT (2020-08-05 at 1d) and 2 delisted
  symbols were sampled.
- Symbol mapping to Binance (multipliers such as `10000…`, `1000000…`). Match on `baseCoin`, the
  multiplier and the price level; not checked per symbol.
- Whether Bybit candles have gaps during exchange maintenance; only 1 day was checked.
- `RPI` trades in candles (see above).
