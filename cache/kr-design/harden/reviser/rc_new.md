### 6.4 Router changes (lead actions LA-KR5 to LA-KR7; Docker tests first, as for venues.py)

Interim reserve guard (every writer of RC-KR2, RC-KR3 and RC-KR4, until the learning plan's storage-governor task lands): before opening a new day file or unit file, the writer reads os.statvfs("/data"). When free space falls below 10 % of the filesystem + 20 GB (the SAFE BOX threshold, si-design :1076), it stops raw writes, writes one gap row {reason: "disk_reserve"} and logs ERROR once an hour; it resumes by itself above 10 % + 30 GB. No writer ever deletes a file by age; deletion is the storage governor's job (readme :169). Today none of tape_recorder.py, venues.py or mirror.py checks free space, and on ENOSPC record_stream loops on reconnect while poll_books and poll_depth die silently under gather(return_exceptions=True).

**RC-KR1. kraken_key_check.py.** Draft: .cache/kr-design/integration/kraken_key_check.py, reviewed in full (K13); deployed copy: .cache/okx-check/kraken_key_check.py (built under LA-KR5). Every change below is applied to BOTH, with tests in tests/test_kraken_key_check.py.

Changes before deploying:
1. The PnL lines. When the PnL currency is not USD, print "the program sets it to USD once while the account is flat; or set it yourself in Kraken Pro" and do NOT mark NOT READY (KC6). Also print which signed path form worked, as it does now (it settles U-KR-2).
2. Keep "run alone in its own window". The old nonce note is dropped: the check runs with a separate check key, which is never the trading key (4.7).
3. The check key (Kraken shows a private key once; a Full Access key must not wait weeks for the safe-box page):
   - accept a key with General API Read Only or Full Access, Withdrawal API No Access, and IP restriction exactly 84.8.101.215. General API No Access stays NOT READY;
   - judge_key (deployed :424-426): READ_ONLY passes, with the NOTE "this is a check key; the trading key is made at connect time";
   - NEW_KEY names the check-key settings;
   - finish() (deployed :288-289): the READY line becomes "READY. The account and the IP binding fit the bot. Delete this key in Kraken now. Make the trading key (General API Full Access, Withdrawal API No Access, IP 84.8.101.215) only when the safe-box page says Kraken is ready to connect, and paste it straight into that page." The same line is printed when a Full Access key was used. "Keep the key" never appears;
   - judge_ip (deployed :383-387): the unbound fix line adds "delete this key now";
   - tests: test_general_must_be_full_access becomes READ_ONLY passes and NO_ACCESS fails; a test that the READY text never contains "Keep".
4. Read order (DOC check-v3-api-key: a 401 means "key not found or signature invalid"):
   - read GET /derivatives/api/v3/accounts first (the documented Authent form);
   - then v3/check in the FULL form, then SHORT, then a third form with no Nonce header;
   - if accounts returns 200 and every v3/check form returns 401, print "key and IP accepted; the key-check endpoint's signing form is unknown, tell the lead (U-KR-2)" and mark NOT READY for the lead, not as a key problem;
   - read the union of allowedCidrBlocks and the legacy allowedCidrBlock: a legacy value outside the set is NOT READY.
5. Prompt and parse safety:
   - before the first prompt: if not (sys.stdin.isatty() and sys.stdout.isatty()), print "run this in an interactive SSH window (ssh -t); nothing was asked" and exit 2. Also set warnings.simplefilter("error", getpass.GetPassWarning), so a fallback aborts instead of echoing (DOC docs.python.org getpass: without a terminal it reads stdin WITH echo);
   - guard every response parse: a non-JSON or non-object body becomes {"result":"error","error":"HTTP <status>, not JSON"};
   - HTTP 403 and 429 get their own line: "Kraken's network edge refused this IP for a while; the key is not at fault; try again in 10 minutes";
   - test: run with stdin from a pipe and assert exit 2 and no echo.
6. Print "this check cannot see the Unified Wallet setting; confirm in Kraken Pro, Settings > Account > Trading platform, that it is off; the program checks it again at connect" (U-KR-27; the REST /accounts schema has no mode field).
7. The line check stays as built: the tool checks its own egress through 1.1.1.1/cdn-cgi/trace and prints "this line is not the fixed IP" when it differs from 84.8.101.215.

Deploy as /home/trader/kraken_key_check.py with --selftest. It sends signed GETs only, uses hidden prompts and prints nothing secret. Validity: while trader-vps leaves through the relay (today). If the split-egress decision moves trader-vps to the home line, its refused-fix text points at the KR19 safe-box check, and the file is removed in the same kit.

**RC-KR2. .cache/venues/venues.py: Kraken added (governed by /data/archive/venues.enabled).**

Code:
- VENUES = ("bybit", "okx", "kraken");
- KRAKEN_API = "https://futures.kraken.com";
- KRAKEN_RPS = float(env VENUES_KRAKEN_RPS, "1"); KRAKEN_WORKERS = 1. The lead raises VENUES_KRAKEN_RPS to 2 only after a clean first 24 h (no 429, 1015 or 403 in the log, U-KR-12). Any refusal in a run writes kraken_rps_cap = 1 into the archive's own state, which caps every later run at 1 (KC17);
- an Api object for Kraken with a wrapper, because three answer shapes exist:
  - charts {candles, more_candles};
  - analytics {result: {timestamp, data, more}, errors};
  - REST {result, ...} with the four error shapes;
- strikes, as the deployed venues.py implements them (:54-56, :158-161, :1622-1663): HTTP 429 or 403 whatever the body, a Cloudflare 1015 page whatever the HTTP status (1015 arrives inside an HTTP 429 page), and apiLimitExceeded. None is retried with backoff. The first pauses every Kraken request of the run for 600 s; a second in a row stops Kraken until the next run. The strike rule stops the archive, never the product;
- KRAKEN_SYMBOL_RE = r"PF_[A-Z0-9]{1,30}USD";
- safe_path, parse_args and USAGE accept kraken;
- start-venues.sh: `case bybit|okx|kraken`;
- funding_1h is the FIRST dataset of every Kraken stage (U-KR-14: its window may roll daily). It makes one call per symbol per run, caches the rows in memory for that run, and slices every unit (month and day files) of that symbol from the cache; requests use Accept-Encoding gzip (the endpoint returns the whole served history, about 1 MB, on every call, LIVE planner/fr_v3h.json);
- venues.py writes its pid into .venues-loop.lock (loop). A fetch or sync writes its pid into .venues.lock after taking the flock, truncating the file first, so a stop step can read the pids as it does for the recorder;
- each venue's sync pass stops taking new files after SYNC_BUDGET_S = 20 h, and the next day's sync takes the rest. A Kraken first fetch that ended incomplete (a strike stop, U-KR-12) then never delays the Bybit and OKX daily syncs by more than one day;
- the interim reserve guard (6.4 head).

Universe:
- GET /derivatives/api/v3/instruments, plus ?expired=true (delisted PF_ kept);
- daily snapshots to kraken/instruments/ALL/;
- crypto by the 13-category allow-list.

Datasets (gzip CSV per symbol, with the Bybit month and day sealing rules):

| Dataset | Source | Scope | Columns |
|---|---|---|---|
| funding_1h (first) | /derivatives/api/v3/historical-funding-rates?symbol= (one call per symbol per run, cached; every unit sliced from it) | every PF_ | funding_time_ms, funding_rate_abs, funding_rate_rel |
| klines_1m | /api/charts/v1/trade/{sym}/1m?from&to (2,000 a call; follow more_candles) | every crypto PF_, live from openingDate; delisted ones in stage 2, cut at the last funding row + 1 h, else the last minute with volume > 0 | open_time_ms, open, high, low, close, volume |
| mark_1m, index_1m | /api/charts/v1/{mark,spot}/{sym}/1m | top 40 by 24 h volume, plus the index of PF_USDTUSD and PF_USDCUSD | open_time_ms, open, high, low, close |
| oi_5m | /api/charts/v1/analytics/{sym}/open-interest?since&interval=300 (2,000 buckets a call; an empty window with more=true steps since forward by 2,000 × interval) | every crypto PF_, from 2023-03-07 | timestamp_ms, oi_open, oi_high, oi_low, oi_close |
| liqvol_1m, liqvol_1h | /api/charts/v1/analytics/{sym}/liquidation-volume, intervals 60 and 3600 | 1m for the top 40, 1h for the rest; every crypto PF_ at 1m from the first sync on | timestamp_ms, liquidation_volume |

Time units: analytics timestamps are SECONDS except funding (ms). The fetcher writes ms everywhere.

- Optional, off by default: public executions for the top 5 inside hours whose liquidation volume is in the top 1 % (sided liquidation history). A few thousand calls.
- Schedule: the daily 16:00 UTC loop, with the others (Kraken days are UTC). The stage-1 and stage-2 bulk fetches never run while Kraken is TRADING (they finish before launch); only the daily run overlaps live trading.
- Size (COMPUTED or ESTIMATE):
  - stage 1 (live): about 250k calls (klines about 125k, mark and index about 65k, liqvol 1m about 32k, oi about 25k);
  - stage 2 (delisted): up to about 115k calls;
  - pace: about 86k calls in the first 24 h at 1 req/s, the rest at 2 req/s if raised: about 63 h in all (about 101 h if it stays at 1 req/s);
  - about 8-11 GB of gzip on disk, plus about 0.2 GB of funding rows once;
  - daily: about 740 calls (about 6-12 min), about 25-35 MB stored, plus about 0.2 GB of raw funding download (207 × about 1 MB; less with gzip on the wire).
- Terms: Kraken's Global Terms §8 allow use "for your own benefit"; §9 forbids bots and scrapers on "Our Content". Kraken's own API docs publish a historical-data guide for paginated collection "for backtesting and research". This is the same class of risk he accepted for Bybit (readme :174 adopts the Kraken archive): personal research only, no redistribution, a gentle pace. The switch is venues.enabled.
- Tests: tests/test_kraken.py with fakes. Cases: the three answer shapes, paging, the empty-window step, the time units, the delisted cut, strikes (a fake 429 with a 1015 HTML body stops the archive at once, with no backoff retry), the rps cap after a refusal, the funding cache (one call per symbol per run), the pid lines in both lock files, SYNC_BUDGET_S, the reserve guard on a fake statvfs, safe_path.

**RC-KR3. .cache/recorder/tape_recorder.py: Kraken streams.**
- One WebSocket to wss://futures.kraken.com/ws/v1:
  - feed trade for every live PF_ (all 207, so non-crypto liquidations are recorded too), the list refreshed hourly from /instruments, new listings subscribed on the open socket;
  - ping every 30 s (the keepalive mechanism is settled by LA-KR1 (c));
  - record_stream(name, url_of, stop, folder=ROOT/"liquidations", subscribe=None, ready=lambda m: True). The Binance calls keep the defaults and stay byte-identical. For Kraken:
    - folder ROOT/"kraken"/"trades", gaps in ROOT/"kraken"/"trades-gaps";
    - a gap closes at the first message whose feed is trade or trade_snapshot (the first frame is {"event":"info"}, LIVE ws_errors_and_book_sol.json);
    - every (re)subscribe re-delivers up to 100 past trades per product (trade_snapshot); a per-product gap row {product, from, to} is written only when that product's trade_snapshot does not reach back to its last recorded trade time;
    - a sender task sends subscribe and unsubscribe for the hourly listing diff on the open socket (the public recorder socket, not the sbox relay);
    - analysis de-duplicates by trade uid.
  - Stored as /data/tape/kraken/trades/YYYY-MM-DD.jsonl, one {"rt", "m"} row per message, gzipped daily by the existing DayFiles path.
  - Every trade type is kept. Types other than fill (liquidation, partialLiquidation, "partial liquidation", assignment, termination, block) are the Kraken counterpart of !forceOrder@arr, with the taker side and EVERY print, not one a second.
- REST /derivatives/api/v3/tickers every 60 s to /data/tape/kraken/tickers/: mark, index, bid and ask, funding absolute, relative and predicted, OI, 24 h volume, and the PF_USDTUSD index (the USDT/USD history).
- REST /instruments/status every 5 min, writing changes only, to /data/tape/kraken/status/.
- REST /orderbook (full depth, trimmed to 20 levels per side) for the 13 Kraken-floor coins every 30 min, evenly spaced, to /data/tape/kraken/depth/.
- Funding snapshots of the other venues, for SL-C8 and SL-C11 evidence, to /data/tape/funding/{bn,by,ok}/:
  - Binance /fapi/v1/premiumIndex (weight 10);
  - Bybit /v5/market/tickers?category=linear;
  - OKX /api/v5/public/funding-rate?instId=ANY;
  - aligned to UTC multiples of 300 s, plus extra snapshots at T − 300, T − 120, T + 30 and T + 120 s around each venue's next settlement time T (taken from the previous snapshot): about 4 extra calls per venue per settlement. SL-C11 needs exactly those instants; a free-running 300 s timer lands anywhere within ±150 s of them.
- Kraken REST in the recorder uses its KrakenRest class: 403/429, 1015 or apiLimitExceeded pause all of the recorder's Kraken REST calls for max(600 s, Retry-After); the refusal is logged for the lead, never read by core.
- No age prune; the interim reserve guard (6.4 head).
- ESTIMATE: trades 25-60 MB a day gzip; tickers about 46 MB a day; depth about 5 MB; funding about 60 MB plus the settlement-time extras.

**RC-KR4. .cache/recorder/xv_tops.py: the cross-venue top-of-book recorder (new, in the recorder process family). ONE PROCESS PER VENUE: xv_tops.py --venue binance|bybit|okx|kraken.**
- Processes:
  - each has its own flock /data/tape/.xv-<venue>.lock; start-recorder.sh starts the four in a loop, each unless its lock is held;
  - each writes /data/tape/xv/<venue>/YYYY-MM-DD.jsonl, with its own gzip and gap rows;
  - rt_ns comes from the same CLOCK_REALTIME in every process, so the files join by rt_ns; a slow venue can no longer delay another venue's rt_ns;
  - the start price check stays cross-venue: each process makes the 4 public REST GETs (16 GETs per restart in all);
  - every websockets.connect passes compression=None, on all four venues (P10 AMENDMENT 1: deflate adds 40-70 % CPU per message; readme :153: traffic is not a constraint). The connect log line of Sec-WebSocket-Extensions must show none.
- Coins: the 13 Kraken-floor coins (BTC, ETH, ZEC, SOL, XRP, NEAR, HYPE, DOGE, STRK, LINK, BNB, TAO, ADA), mapped by an FX-free name table with a price check at start (ratios within 2 % after the 1000x units).
- Streams:
  - Binance <sym>@bookTicker for the 13 coins on ONE combined connection wss://fstream.binance.com/public/stream?streams=<a>@bookTicker/<b>@bookTicker/... Use the /public route only. Never /market (bookTicker is acknowledged there and silent, LIVE 2026-10-10, stream_names.py ROUTE_RULES, BX-ENV-02) and never the legacy /ws or /stream. This is the URL already built in xv_tops.BINANCE_WS;
  - Bybit orderbook.1.<sym> on wss://stream.bybit.com/v5/public/linear;
  - OKX bbo-tbt on wss://ws.okx.com:443/ws/v5/public (never 8443);
  - Kraken book for the 13 PF_ (a local book with seq checks; top extracted). The best price is kept without an O(depth) rescan when the best level is removed: a heapq per side with lazy deletion, stdlib only;
  - the kraken process also subscribes feed ticker for PF_USDTUSD and writes {venue: "kraken", symbol: "PF_USDTUSD", index, rt_ns} at most once a second; no REST.
- Rows, one JSON object per line (UTC days of rt), gzipped daily, NO age prune:
  - top {venue, symbol, bid, ask, bid_qty, ask_qty, exchange_ts, rt_ns}:
    - written only when (bid, ask, bid_qty, ask_qty) changed, at most once per 100 ms per (venue, symbol);
    - the first change is written at once; later changes inside the 100 ms are merged, and the latest is written when the 100 ms end, with its own rt_ns;
  - gap {gap: venue, symbol: null for the whole venue or one symbol, from, to, why, rt_ns}:
    - why start: from the last record of the previous run (last_record_ms) to the venue's first data;
    - why reconnect: from the last frame of the lost connection to the first data of the next one;
    - why seq: a Kraken book seq jump, from that book's last good frame to its new snapshot;
    - why silent: a venue with zero top rows in a 10-minute window;
    - why disk_reserve: the interim reserve guard;
    - a gap still open at a clean stop is written with to = the stop time;
    - after a gap, the next top of each symbol it covers is written even if unchanged;
  - lag, every 10 s per process: {"lag": venue, "loop_p99_ms", "loop_max_ms", "frames", "cpu_s" from /proc/self/stat, and per symbol p50/p99 of (rt_ns/1e6 − exchange_ts)}; loop delay = how late a 10 ms asyncio sleeper wakes.
- Reading rule for the Lab (the SL-C10 arm A kill count, the SL-C7 Kraken arm, SL-C12 replays):
  - a top row's state holds until the next top row of that (venue, symbol);
  - the state is UNKNOWN inside any gap row that covers it, and after a gap until that symbol's first new top row (Binance bookTicker sends no snapshot on subscribe);
  - an executable gap is counted only over time when both books' states are known and both venues' exchange_ts lie within 250 ms of each other;
  - the SL-C7, SL-C10 and SL-C12 analyses FLAG (never drop) 10 s windows with loop_p99 > 50 ms and report the flagged share of every cascade event; a venue whose windows are flagged in a cascade has its lead-lag result for that event marked UNRELIABLE;
  - the live freshness gates (SL-C10 "fresher than 250 ms", SL-C12 "at most 250 ms old") are KR10's XvSnapshot rules, not the tape's.
- Storage (readme :169; learning plan amendment 2026-10-16 (3)): the folder is RAW HIGH-VOLUME tape under the storage governor, with drop rank LAST among raw streams (it is the only T2 source):
  - near the 10 % free reserve the governor first recompresses old days (stdlib lzma, preset 9);
  - then it may delete the OLDEST raw xv days, and only those whose 1 s summary exists and was read back;
  - a daily job (nice 19, in the recorder process family) writes /data/tape/xv-1s/YYYY-MM-DD.jsonl.gz from each finished day: one row per (second, venue, coin) with the last bid, ask, bid_qty and ask_qty; the max bid and min ask in the second, so the executable-gap extremes survive; the row count; the age of the freshest book at the second's end; the gap rows. Summaries are never deleted;
  - until the governor exists, xv_tops.py deletes nothing and runs the interim reserve guard.
- Code changes to the existing draft (.cache/recorder/xv_tops.py, written 2026-10-16 08:48): remove KEEP_DAYS and the prune() call in the minute loop (:82, :262-280, :929) and update the docstring (:45-47); split main() into one venue per process; add compression=None, the lag rows, the heap book and the PF_USDTUSD ticker row. In tests/test_xv_tops.py replace test_prune_keeps_ninety_days and the KEEP_DAYS pin (:143) with a "never deletes by age" test and a reserve-guard test.
- ESTIMATE:
  - stored about 0.3-0.5 GB a day gzip (about 110-180 GB a year; the 1 s summaries about 15-25 GB a year);
  - CPU about 0.25-0.4 core quiet in total (about 3,000-4,000 messages a second: LIVE Kraken BTC 599/s and ETH 255/s; Binance BTC 153/s, SOL 90/s, DOGE 37/s; Bybit level 1 and OKX bbo-tbt at most 100/s per symbol by doc; about 70-85 µs each with P10 AMENDMENT 1's receive and JSON cost plus book and conflation). In a cascade, about 4x on Binance and Kraken with Bybit and OKX capped at 1,300/s each: about 10,000-13,000 msg/s, about 0.85-1.1 core in total, at most about 0.6 core in the kraken process;
  - INBOUND traffic about 20-60 GB a day (LIVE: 194 KB/s for two Kraken books plus trades is already about 17 GB a day), at most about 6 Mbit/s on average against his 300 Mbit/s line with no monthly cap (readme :153); while trader-vps leaves through the relay, about 0.6-1.8 TB a month of Oracle's free 10 TB outbound (static-ip RECOMMENDATION :7, :353); measured on the first day.
- Tests (in .cache/recorder/tests): fakes for the four venues; a book seq gap leading to a resubscribe and a seq gap row; conflation with the trailing write of a merged change; start, reconnect and seq gap rows; open gaps written at stop; the forced top after a gap; the flock per venue; no file ever deleted by age; the reserve guard; (a) the Binance URL is taken from xv_tops.BINANCE_WS and its path starts with /public/stream; (b) the Binance fake acknowledges a bookTicker subscription on /market and then sends nothing, and pushes frames only on /public, so a wrong-route build writes zero Binance top rows and the test fails; (c) a static check that every bookTicker or depth name in xv_tops.py is paired with /public, and that /market appears only in tape_recorder.py for forceOrder; a replay where the best Kraken level is removed 10,000 times on a book of 3,000 levels, checked against a brute-force top; compression=None on every connect.
- Acceptance on the router: LA-KR7 (QEMU cannot time arm64, P10 K6, and .cache/recorder is outside linux_gate).

=====================================================================================================
