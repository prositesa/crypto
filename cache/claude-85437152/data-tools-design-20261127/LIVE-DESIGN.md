# Live trade recording on every venue: design (Claude 85437152, 2026-11-27)

Owner: Claude 85437152 (ROUTER-DATA-TOOLS-TAKEOVER-20261127). Read-only design: no code, no commit, no router change.
Decisions it implements (docs/spec/readme-answers.md on origin/main): ALL-TRADES-ALL-VENUES-20261126 (:2406),
ALL-TRADES-SCOPE-PERPETUALS-20261126 (:2430), COIN-M-REMOVED-20261127 (:2434), FUTURES-ONLY-BUILD-20261127 (:2438),
HOT-TAPE-KEPT-20261126 (:2402), HISTORY-ON-USB-20261127 (:2446), LIQ-PERPETUALS-ONLY-20261127 (:2450),
AGGTRADES-LIVE-STREAM-20261124, PUBLIC-RECORDER-RAW-CLOCK-20261124, and the binding plan text ADDENDUM
ALL-TRADES-ALL-VENUES and ADDENDUM PHASE-1-4-GAPS item 5 of `K/p10-design/PLAN.md` (:3178-3190). Companion of
`HISTORY-DESIGN.md` in this folder (history on /history); where the two touch the same file this design says so.

Path shorthands: `C/` = carrier worktree
`C:/Users/NSDAA/AppData/Local/Temp/claude/5c16bbc29a688ce1/85437152-55c0-479b-ac80-6607b16cd72c/scratchpad/wt-rdc-carrier`
(branch claude/router-data-cleanup-20261127, head 8766287b43); `K/` = `C:/Users/NSDAA/CRYPTO/.cache`. Line numbers are carrier
lines unless a `K/` path is named. "Recorder" = `C/scripts/public_market_recorder.py`, "reconcile" =
`C/scripts/public_market_reconcile.py`, "start script" = `C/deploy/router/start-public-market.sh`.

## 0. What was measured for this design

### 0.1 Code read
Recorder (1003 lines), reconcile (1480), `public_liquidation_recorder.py` (743), `public_deribit_recorder.py` (731),
`public_market_history.py` (inventory/clock parts), `deploy/router/tape_recorder.py` (Kraken trade part, reserve guard),
start script (259), `deploy/router/PUBLIC-MARKET.md`, `K/recorder/xv_tops.py` (subscriptions only),
`C/scripts/sync_state.py` deploy part (:3273-3408, SSH_TIMEOUT_S :131), `K/sync-router/manifest.json`,
`K/sync-router/public_release_receipts.py`, `C/tests/architecture/test_tripwires.py` (:288-330),
`C/tests/architecture/rules/sources.py` (:12), the live tests under `C/tests/unit/scaffold`, `K/p10-design/PLAN.md` (:3023,
:3178-3198), `K/learning-design/PLAN.md` (:1749 storage governor), docs/spec/operations.md (origin/main).

### 0.2 Router, read-only, 2026-11-27 01:33-01:38 UTC (trader@172.31.0.2)
- `/data` 983,351,140,352 B; free 441,404,833,792 B at 01:35:10 and 441,301,897,216 B at 01:37:40 (used +102,936,576 B in
  150 s while the history downloads, the archive copy reader and the night reconcile ran; not a live-only rate).
  Floor of the existing guards = total/10 + 20 GB = 118.3 GB, so 323.0 GB above the floor now. `/history` 4.68 TB free.
- Live Binance top-50 receive-day folders (`du -sb`): 2026-11-24 378,530,258 (partial day), 2026-11-25 855,743,652,
  2026-11-26 734,200,462. `progress/streams/` holds `binance.json` and `bybit.json` only. Other tapes: futures_data 5.22 GB,
  kraken 0.63 GB, funding 0.40 GB (totals since October).
- Processes (CPU %, RSS): reconcile loop 63.5 %, 79.6 MB (night window); `public_market_recorder.py live` 9.8 %, 241.6 MB;
  ratios 1.7 %, history 3.6 %; deribit 0.9 %; tape_recorder 2.3 %; four xv_tops workers 7.5-23.8 %. Load average 5.08 on 14
  visible CPUs. The running ratios/history workers still carry `--inventory` (old supervisor text, see 12).
- Reconcile index `reconciliation/index-sealed-ctime-v2.sqlite` = 1,926,774,784 B after three live days of 50 symbols.

### 0.3 Public catalogues, 2026-11-27, read from the laptop (keyless GETs; script
`.../scratchpad/livecat_probe.py`, output `.../scratchpad/livecat/probe.json`)
| Venue | Endpoint | Crypto perpetuals in scope | Other perpetuals seen |
|---|---|---|---|
| Binance USD-M | /fapi/v1/exchangeInfo | 563 = PERPETUAL USDT TRADING 522 + USDC TRADING 40 + PENDING_TRADING 1 (marginAsset = quoteAsset) | TRADIFI_PERPETUAL 249 (USDT); USD1 3, U 2, BTC 1; SETTLING 136 |
| Bybit | /v5/market/instruments-info?category=linear | 584 = LinearPerpetual Trading, settleCoin USDT (symbolType '' 406, innovation 110) + USDC 68 (`...PERP`) | stock 250, ETF 64, commodity 4, forex 4; LinearFutures 40 |
| OKX | /api/v5/public/instruments?instType=SWAP | 289 = linear live USDT instCategory 1 (no USDC swap listed today) | instCategory 3: 241, 4: 9; inverse 15 |
| Kraken | /derivatives/api/v3/instruments | 155 of 196 PF_ (by category) | xStocks 15, Equities 13, Commodities 6, Forex 3, Pre-IPO 3, Indices 1 |
Bybit subscription text: the recorder's CURRENT Bybit filter (USDT LinearPerpetual Trading, every symbolType) selects 838
symbols, `len(json.dumps(args))` = 20,162 against `WS_ARGS_LIMIT = 21_000` (recorder :55, check :914-920): about 35 more
listings and today's Bybit taker recording stops (live() raises and retries every 60 s, :922-924). Crypto USDT+USDC = 14,042.
OKX: one subscribe request for all 539 linear USDT swaps = 29,597 bytes (limit 64 KB); crypto only about 16 KB.

### 0.4 Official limits re-checked today
Binance USD-M Connect page: 1024 streams per connection, 10 incoming messages per second (exceeding disconnects), 24 h
connection lifetime, server ping every 3 min, pong within 10 min; no documented limit on params per SUBSCRIBE or URL
length. Kraken trade feed page: "Derivatives WebSocket is being deprecated ... until 1 March 2027"; replacement: the
Unified WebSocket. OKX (overview part of the docs page): 3 connection requests per second per IP, 480
subscribe/unsubscribe/login requests per connection per hour, 64 KB per request, disconnect after 30 s without data.
Not re-read (taken from the review, to be measured in step 1): Bybit "args" > 21,000 characters refused and 500 new
connections per 5 min; OKX `trades` aggregates (has `count`), `trades-all` (business URL) one trade per push.

## 1. Scope per venue (target)
| Venue | Recorded by | Stream | Scope (default before Q-L1) | Today |
|---|---|---|---|---|
| Binance USD-M | recorder, worker `live-binance` | aggTrade on `wss://fstream.binance.com/market/stream` | every crypto USDT/USDC PERPETUAL, status TRADING or PENDING_TRADING (563) | pinned 50 |
| Bybit | recorder, worker `live-bybit` | publicTrade on `wss://stream.bybit.com/v5/public/linear` | raw trades: crypto USDT/USDC LinearPerpetual, Trading or PreLaunch (584); taker buckets: unchanged scope | 5-min taker buckets only, 838 USDT symbols |
| OKX | recorder, worker `live-okx` | `trades-all` on `wss://ws.okx.com:443/ws/v5/business` | crypto linear USDT/USDC SWAP, state live or preopen (289) | none |
| Kraken | tape_recorder (unchanged owner) | trade feed on `wss://futures.kraken.com/ws/v1` | every live PF_ (196) as today; narrowed only by Q-L1 | every PF_ |
Never recorded live: coin-margined (Binance COIN-M, Bybit inverse, OKX `-USD-SWAP`, Kraken PI_), dated futures (Binance
CURRENT/NEXT_QUARTER, Bybit LinearFutures, OKX FUTURES, Kraken FI_/FF_), spot, margin, options. Classes (crypto vs TradFi)
are the setting `classes` per venue (6); crypto means: Binance `contractType == PERPETUAL` (TRADIFI_PERPETUAL is its own
type), Bybit `symbolType` '' or `innovation`, OKX `instCategory` "1", Kraken a category outside the TradFi set above. The
Bybit taker buckets keep today's scope (USDT LinearPerpetual Trading of every symbolType) so no existing recording shrinks
before the user answers Q-L1; the connection subscribes the union and the raw writer filters by its own scope.
Kraken trades are NOT added to the recorder (tape_recorder.py :32-36 already records every PF_ trade).

## 2. Process layout
- One worker process per venue, all in the existing file `scripts/public_market_recorder.py`:
  `public_market_recorder.py live --venue binance|bybit|okx --root /data/tape/public-market --config /data/recorder/live.json`.
  Reasons: a CPU-bound venue cannot starve another (one GIL each); a crash or reconnect storm stays in its venue; the
  existing Journal, publication, compaction and gap code are reused; NO new scripts/ file, so no new clock-tripwire row
  (tests/architecture scans `scripts/`, rules/sources.py:12) and no new PAYLOAD path for code.
- The combined `live` mode (one TaskGroup for Binance and Bybit, :909-928) is removed; its lock `.live.lock` is replaced by
  `.live-binance.lock`, `.live-bybit.lock`, `.live-okx.lock` (take_lock :931-939 names the lock after the mode).
- `ratios` and `history` stay as they are (Bybit ratios keep `bybit_symbols`, USDT only; the live catalogue is a new function,
  so widening live never widens ratios).
- Inside each worker: one catalogue task (3), N connection tasks (4), one shared `StreamBatch` per area (trades, gaps,
  catalogue) and one compactor (5.4). A venue whose state is `off` keeps its process alive and idle (it re-reads the settings
  every 60 s), so the supervisor and `reload` treat every venue alike. Binance's frame filter `data.get("s") in symbols`
  (:862) becomes a set lookup (563 entries).

## 3. Catalogues and their refresh (review finding 7)
| Venue | Source (keyless) | In scope | Removed when |
|---|---|---|---|
| Binance | `GET https://fapi.binance.com/fapi/v1/exchangeInfo` (weight 1; host added to the closed HOSTS set, :40-43) | rule of section 1 | symbol absent or status not TRADING/PENDING_TRADING |
| Bybit | instruments-info linear, cursor pages (as bybit_symbols :297-319) | rule of section 1 | absent or status not Trading/PreLaunch |
| OKX | `/api/v5/public/instruments?instType=SWAP` | rule of section 1 | absent or state not live/preopen |
- Read at start, then every `catalogue_refresh_s` (default 300). A new symbol is subscribed ON THE OPEN connection that the
  assignment (4.2) gives it (Binance SUBSCRIBE, Bybit `op: subscribe`, OKX `op: subscribe`); no reconnect, no gap. A gone
  symbol is unsubscribed the same way. PENDING_TRADING / PreLaunch / preopen are included so the first trades of a new
  listing are recorded (pump hunting on new coins).
- A failed or malformed refresh keeps the last good set (never shrinks on error). A refresh that removes more than
  `max_drop_fraction` (default 0.10) of the set at once is not applied; it is logged and retried at the next refresh.
- Each applied change is journaled: area `catalogue/<venue>` rows `{added, removed, assignment digest, source sha256}`, and
  `progress/catalogue/<venue>.json` holds the current set and assignment (one writer: that venue's worker).
- Kraken (tape_recorder): KRAKEN_INSTRUMENTS_EVERY_S 3600 -> 300 (tape_recorder.py:1043, used :1353); its diff-subscribe on
  the open connection already exists (KrakenTrades.update/subscribe :1206-1240). 12 REST calls an hour against a public budget
  of 2 per second.

## 4. Connections within the official limits (review findings 8, 14)

### 4.1 Per venue
| Venue | Official limit (0.4) | Design | Setting (default) |
|---|---|---|---|
| Binance | 1024 streams, 10 msgs/s incoming, 24 h life | `?streams=` carries the first batch (as today :831); the rest by SUBSCRIBE messages paced at most 5 per second (half the limit; pings/pongs share it); a connection is ready when every batch is acknowledged (`{"result":null,"id":n}`); an error answer is a refusal, logged, connection reopened | `streams_per_connection` 250 (hard max 1024), `subscribe_batch` 200 |
| Bybit | 21,000 characters of args per connection | split so each connection's args JSON stays under the setting; heartbeat ping every 20 s (HEARTBEAT_S :56) | `args_chars_per_connection` 15000 |
| OKX | 64 KB per request, 480 requests/h, 3 connects/s/IP, 30 s idle cut | one business connection; subscribe requests under 60 KB each; text `ping` after 25 s without a frame (as xv_tops); at most 1 connect per second from this worker (xv_tops and the liquidation recorder share the IP) | `requests_per_hour` 400 |
Default 250 gives Binance three connections for 563 streams: the multi-connection paths (assignment, per-connection progress,
staggered rotation) are exercised on the first day, and one dropped connection loses at most 250 symbols. The working cap
is changed only on the step-1 measurement (receive lag per connection, 7.1).

### 4.2 Stable assignment
A symbol keeps its connection key (`c00`, `c01`, ...) for the life of the process and across restarts (stored in
`progress/catalogue/<venue>.json`). A new symbol goes to the connection with the most room below its cap; when none has
room a new connection is opened. Removing symbols never moves others. A full re-split happens only when the settings cap
changes (logged, one reconnect per affected connection with gap rows).

### 4.3 Binance 24 h rotation without a daily gap
Each Binance connection opens a successor with the same stream set at `rotate_after_s` (default 82,800 = 23 h) plus
`index x 1800 s`, so the connections never rotate together. The old connection is closed once the successor has every
batch acknowledged and has delivered its first frame, then `overlap_s` (default 30, at most 300) more. During the overlap
frames of both are deduplicated by `(symbol, aggregate id a)` in a bounded recent-id window (the TakerBuckets pattern,
ID_WINDOW 100,000, :53, :762-767); outside an overlap every frame is written as received (today's behaviour). If the
successor fails, the old connection runs until Binance cuts it; that cut is an ordinary reconnect with a gap row.
Bybit and OKX have no documented lifetime: no rotation.

### 4.4 Reconnect pacing
Per connection: exponential backoff 1 -> 60 s (today :896-897) plus a random 0-1 s jitter; per worker at most one connection
attempt per second. A refusal answer (Bybit `success: false`, OKX `event: error`, Binance error id) reconnects with backoff
and is logged with its code.

## 5. Storage layout, progress and gaps

### 5.1 Areas (all under `/data/tape/public-market`, the NVMe, HISTORY-ON-USB)
- `trades/binance/<receive day>/` unchanged names (`<sha256>.jsonl.gz` chunks, `sealed.jsonl.gz` after compaction), shared by
  all Binance connections, so reconcile's reader (live_files :847-880, receive_day_files :883-892) keeps working.
- `trades/bybit/<receive day>/` NEW raw rows, `trades/okx/<receive day>/` NEW; same names and compaction.
- Rows stay `{"ts": receive ms, "data": raw message}` (StreamBatch :514-525).
- `ratios/bybit/taker_observed/<SYM>/5min` unchanged.

### 5.2 Bybit raw trades from the same connection (finding 9)
Today raw rows are skipped when `takers` is set (:877-878). New: every publicTrade frame of a symbol in the raw scope is
appended to `trades/bybit`, and every frame of a symbol in the taker scope goes through TakerBuckets.observe, from the ONE
subscription. A test asserts the fake server receives each `publicTrade.<SYM>` topic exactly once.

### 5.3 Per-connection progress and gap rows (finding 14)
- Progress: `progress/streams/<venue>/<conn>.json` `{"latest_ms", "symbols", "symbols_sha256", "opened_ms"}`, one writer each.
  The legacy `progress/streams/<venue>.json` (:815) is read once as the first gap start for every connection of that venue
  that has no file yet, then never written again (not deleted).
- Gap rows (area `gaps/<venue>`, unchanged) gain `conn`, `symbols_sha256` and the connection's symbol list, so a reader
  knows which symbols a gap covers; a rotation without loss writes none.
- Status, hourly: `progress/streams/<venue>/status.json`: messages, raw bytes received, rows and compressed bytes published,
  CPU seconds (`/proc/self/stat`), max RSS, receive lag `ts - exchange event time` p50/p99 per connection, reconnects, gaps.

### 5.4 Compaction
StreamCompactor and compact_stream_day (:614-726) take the venue (today the path is fixed to `trades/binance`, :618, :670):
one compactor per worker for its own `trades/<venue>`. Nothing else changes in compaction.

## 6. Settings file `deploy/router/live.json` -> `/data/recorder/live.json`
```
{"schema": 1,
 "catalogue_refresh_s": 300, "max_drop_fraction": 0.10,
 "binance": {"state": "pinned", "classes": ["crypto"], "streams_per_connection": 250, "subscribe_batch": 200,
             "rotate_after_s": 82800, "overlap_s": 30},
 "bybit":   {"raw": "off", "classes": ["crypto"], "args_chars_per_connection": 15000},
 "okx":     {"state": "off", "classes": ["crypto"], "requests_per_hour": 400},
 "storage": {"warn_days": 60},
 "prune":   {"binance": {"enabled": false, "min_age_days": 7}}}
```
- States: Binance `pinned` (today's 50 from `/data/recorder/market-symbols.json`, inventory() :229-240 kept for this state
  only) | `measure` | `on` (catalogue scope). Bybit `raw` and OKX `state`: `off` | `measure` | `on`. Bybit taker buckets
  always run. `measure` = catalogue scope until the end of the first complete UTC day after the change, then the worker writes
  `progress/measure/<venue>-<day>.json` (from 5.3 status) and returns to its previous scope (Binance `pinned`, others idle)
  until the settings say `on`. Existing recording never pauses during a measurement.
- Workers re-read the file every 60 s (no restart for a settings change); an invalid file keeps the last valid one and logs.
  Reconcile reads only `prune` (10). Closed keys and value ranges are validated by `public_market_recorder.py check-config`.
- Light settings changes (review finding 5): `public_release_receipts.py` gains a "settings class": after qualification a
  change of `deploy/router/live.json` (and HISTORY-DESIGN's `deploy/router/history.json`) alone is accepted when the file
  passes the deploy test's own stdlib structural check (the test runs on Windows, where the recorder cannot run: it imports
  fcntl and refuses non-POSIX) and every code file still has its qualified sha256; the manifest `after` then runs the real
  `check-config` on the router. Any other change still needs a new qualification. So a flip from `measure` to `on` costs a
  deploy, not four qualification legs.

## 7. Step 1: one measured day per venue, then roll-out
### 7.1 What is measured (per venue, from status and the sealed day)
Compressed bytes of the sealed day, rows, messages/s (mean, max hour), CPU % of one core, max RSS, network bytes, receive lag
p50/p99 per connection, reconnects, gap seconds; for Binance also the reconcile cost of that day (9.3); for OKX the number
of trades per `trades-all` push and, at T+2, the trade ids of five instruments for one hour against the OKX tick archive.
### 7.2 Order
1. OKX `measure` and Bybit `raw: measure` together, right after the deploy (neither depends on reconcile; per-process
   counters keep their numbers apart; Bybit adds no network, it already receives these frames).
2. Binance `measure` only after reconcile R1 (9.1) runs on the router (otherwise every day is refused, finding 2).
3. Kraken: already recorded; its day size is measured from `kraken/trades` files (no new recording).
### 7.3 Gate for `on` (owner Claude decides; each value is recorded in HANDOFF with the measurement file)
(a) storage forecast (8) at least `warn_days` with this venue on; (b) no hour with receive lag p99 above 5 s or a growing lag
trend, and no disconnect caused by the server for slow reading; (c) CPU of the worker below 50 % of one core in every hour;
(d) Binance: reconcile finished the measured day's jobs within one night window, or its backlog shrank night over night;
(e) OKX: one trade per push and archive ids match (if not: switch the setting to `trades` and remeasure). If (a) fails the
owner stops the roll-out and asks the user (ALL-TRADES); (b)-(e) failing means a measured repair first, never a guess.

## 8. Storage floor and who stops (review finding 11)
- There is no storage governor in code (the learning plan's LE-SG, `K/learning-design/PLAN.md:1749`, comes later). The interim
  guards stay: Journal refuses below total/10 + 20 GB (:165-167), tape_recorder pauses at +20 GB and resumes at +30 GB
  (:266-279). A refusal deletes nothing.
- Measured behaviour at the floor (code read): the flush in the stream's except handler re-raises (:893), stream() exits,
  the worker exits and its supervisor retries every <= 30 s (start script :251-256); rows held in RAM are lost and the loss
  is written as a gap from the last saved progress when space returns. Kept as is (no file is lost or deleted); the status
  file (5.3) shows `FLOOR` so the cause is visible.
- Forecast: each worker writes `progress/storage/<venue>.json` (its published bytes per closed day, the filesystem's free
  bytes); `public_market_recorder.py storage-report` (read-only) sums them with the other tapes' measured growth and prints
  days left to the floor. The owner runs it at every session start while the roll-out is open (one HANDOFF line when it
  changes) and asks the user before it falls below `warn_days` (60); MONITOR-ALERT-EARLY reads the same files later.
- Numbers today (0.2): 323.0 GB above the floor. Not measured yet, so only a range: from the top-50 days (0.73-0.86 GB) and
  the archive ratios, all venues together about 5-8 GB a day, i.e. 40-65 days now; the HISTORY move (HISTORY-DESIGN 4) frees
  about 413 GB, then about 90-150 days without any prune. The real figure comes from 7.1.

## 9. Reconcile changes (review findings 2, 12; HISTORY-DESIGN section 5 is amended here)
### 9.1 R1: any number of symbols (same release as Binance widening, deployed before Binance `measure`)
- Drop `SYMBOL_COUNT` (:55), the Scheduler's "SAME pinned fifty" check (:943-949), the "live payload outside the SAME pinned
  inventory" refusal (:1039-1040), the pinned-inventory refusal of dated_archive (:903-905), the inventory-change refusal
  (:1414-1419) and `--inventory` (:1463). Symbols must still match the SYMBOL grammar (:61).
- Coverage comes from the plan: a (symbol, business day) job exists when the history plan has its covering archive row. A
  live symbol without a plan row is counted per day as `unplanned` in `progress/reconciliation.json` (visible, never
  refused); it becomes a job when HISTORY plan v2 lists it. This supersedes HISTORY-DESIGN 5 bullet "Inventory: any
  non-empty list ... from market-symbols.json": reconcile reads no inventory file at all.
- `--max-jobs` default 1000 (was 50, :1466).
### 9.2 Standalone and disk guard
As HISTORY-DESIGN 5: no load of public_market_history.py (history_helpers :102-111), plan-v2 reader, read-only guard,
`WAITING_HISTORY_DISK` publishes nothing when /history is absent or wrong.
### 9.3 Scale (new measured concern)
At 50 symbols the night loop runs at 63.5 % CPU and the index is 1.93 GB after three days (0.2); every changed live file is
decoded row by row into a temporary `records.sqlite` (:1339-1343) and each job loads its archive into a temporary
`join.sqlite` (:713-722), both on the NVMe and both checked by capacity() (:257-260). With about 3x the rows and 11x the
jobs, step 1 measures, on the first full-width day: peak temporary bytes, wall time, index growth. If a poll cannot finish
inside 21-03 UTC or its temporary bytes would cross the floor (capacity() then pauses it forever), R2 lands before Binance
`on`: decode a sealed day once into per-symbol temporary gzip runs and reconcile one symbol at a time. Slowness alone loses
no data: live files are kept until 10 allows otherwise.
### 9.4 Output placement
Reconcile outputs (receipts, `missing` rows taken from the archive, `issues`, index) are the live side: they verify and
complete live symbol-days (AGGTRADES-LIVE-STREAM: "the daily archive file then verifies the recorded day and fills any
gap"); they stay in `/data/tape/public-market/reconciliation` (start script :205-208). They are not downloaded archives, so
HISTORY-ON-USB does not move them; reconcile only reads /history.

## 10. Prune of Binance live day files (review finding 10)
- Unit: one sealed receive-day file `trades/binance/<day>/sealed.jsonl.gz` (every symbol of that day; per-symbol files would
  multiply the 86,400 one-second chunks a day by about 560 and are not built).
- Runs inside the reconcile loop (it owns the index and holds `scheduler.lock`), only when `prune.binance.enabled` is true
  (default false; see Q-L2), after each poll. A file is pruned only when ALL hold:
  1. the history-disk guard passes (HISTORY-DESIGN 3.1: root inside `/history`, marker uuid, f_fsid, size > 1e12, separate
     st_dev) and `--archive-root` is inside that mount (so nothing is pruned before the history move);
  2. its receive day is older than `min_age_days` (7) and the file's stat equals the indexed stat;
  3. for EVERY (symbol, business day) group of the file in the index `members` table (receive-day crossover groups
     included): a job receipt with status MATCHED or FILLED that lists this file with the same stat, whose archive mark
     `.public-history.ok.json` is sealed and stat-bound on /history (no MISMATCH, REVIEW_REQUIRED, unplanned or missing job);
  4. nothing else is touched.
  Then, in order: one fsync'd ledger row in `reconciliation/pruned/binance/<day>.json` (path, size, sha256, groups with their
  receipt names), every job of those groups set to PRUNED in the index (final: reconcile never runs it again, so it cannot
  re-run a pruned day as "everything missing" and copy the whole archive day to the NVMe), unlink, directory fsync. A crash
  between ledger and unlink is finished on the next pass after re-checking 1-3.
- Not pruned in this design: Bybit and OKX live files (no reconcile against their archives exists yet; they are the only
  copy), Kraken live files (small: the whole 12-month REST history measures 7.6 GB), reconcile outputs.
- Archive availability differs (Binance D+1, Bybit about 01:10 UTC on D+1, OKX monthly files after month end + 2 days, Kraken
  REST only); only Binance is in scope now.

## 11. Cross-imports removed (review finding 4), step L0
- Today public_liquidation_recorder.py loads the recorder file and uses `now_ms`, `monotonic_s`, `Journal`, `PublicHTTP._get`
  (:717-728); public_deribit_recorder.py uses `now_ms`, `monotonic_s`, `Journal` (:707-716). Their tests import
  `scripts.public_market_recorder` too, so the pre-gate import graph does select them when the recorder changes; the real
  gap is at run time: a deployed recorder changes both services at their next start, with no restart and no release of theirs.
- L0 (own PR, no behaviour change): each of the two files gets its own copy of `fsync_directory`, `durable_directory`,
  `publish_bytes`, `Journal`, its closed-host GET and the two clock helpers; a test asserts these copies are AST-identical to
  the recorder's; `tests/architecture/test_tripwires.py` public_clocks (:296-305) gains a row per file (each helper exactly its
  one native read, as for the existing two). This extends PUBLIC-RECORDER-RAW-CLOCK to two existing archival workers (Q-L3;
  PLAN item 5 already requires the extension for new worker files). Restart: `restart liquidations` (fix the stray "10755",
  HISTORY row 10) and `reload deribit`.
- Fallback if Q-L3 is refused: keep the import, freeze the shared names with a contract test in test_public_market_recorder.py,
  and add `liquidations` and `deribit` to the recorder's reload list (14.3).

## 12. Start script (review finding 3)
- Modes: `live-binance`, `live-bybit`, `live-okx` replace `live` (:154, :172, :216-218); retired set {`live`}.
- `reload MODE...` (extends HISTORY-DESIGN 3.3 from one mode to several): for each listed active mode, check the launcher-lock
  holder exactly like restart_worker checks the parent (uid, cmdline `/bin/sh SELF run MODE`, own session, :128-135); SIGTERM
  all of them through pidfds at once (each stop_group TERMs its worker group, :192-199), wait at most 60 s for all, start
  `setsid ... run MODE` for each, wait at most 10 s for the new holders. Total under 75 s, inside sync_state's 120 s per
  router call (SSH_TIMEOUT_S :131); a sequential version could reach 6 x 70 s. A mode in the retired set is stopped and not
  started (no-op when not running). A foreign holder or unknown mode is refused before any signal. With no supervisor
  running the mode is just started. Reload replaces the supervisor too, so an argv change reaches it (the running ratios and
  history supervisors still pass `--inventory`, 0.2; a worker-only restart would be refused by the argv check :130).
- Worker argv and lock per mode (used by reload's checks and the tests):
  | Mode | Worker argv after `python -I` | Resource lock |
  |---|---|---|
  | live-binance / live-bybit / live-okx | `$RECORDER/public_market_recorder.py live --venue V --root $DATA/tape/public-market --config $RECORDER/live.json` | `$DATA/tape/public-market/.live-V.lock` |
  | reconcile | `... loop --live-root ... --archive-root (HISTORY) --output-root $DATA/tape/public-market --live-config $RECORDER/live.json` | `reconciliation/scheduler.lock` |
- `restart archive|liquidations` stays.

## 13. Kraken and Core
- Kraken: only 3 (refresh 300 s) changes now. The Derivatives WebSocket ends on 1 March 2027 (0.4): a separate task (one
  measured probe of the Unified WebSocket trade channel, then a tape_recorder change) is added to the HANDOFF board now with
  that date; nothing changes before its measurement. Kraken's TradFi PF_ (41) stay recorded until Q-L1.
- Core hot aggTrade (HOT-TAPE-KEPT, PLAN :3180): when Binance is `on`, one HANDOFF line TO CODEX: "the standalone recorder
  covers every crypto Binance USD-M perpetual since <day>; per PLAN :3180 core no longer tapes hot aggTrade". No edit of
  Phase 10 files.

## 14. Files, tests, manifest, deploy

### 14.1 Files (one writer: Claude)
- L0 PR: scripts/public_liquidation_recorder.py, scripts/public_deribit_recorder.py, tests/architecture/test_tripwires.py
  (announce in HANDOFF first), their tests.
- Live PR: scripts/public_market_recorder.py, scripts/public_market_reconcile.py (on top of the HISTORY reconcile change: same
  file, the HISTORY PR merges first), deploy/router/start-public-market.sh (same: on top of HISTORY's reload), NEW
  deploy/router/live.json, deploy/router/tape_recorder.py (refresh constant), deploy/router/PUBLIC-MARKET.md, tests.
- `.cache`: K/sync-router/manifest.json, K/sync-router/public_release_receipts.py (PAYLOAD :18 gains deploy/router/live.json;
  CONFIG :16 to the new release; the settings class), K/integration/<release>/qualified-release.json with four GREEN
  qualifications and a CLOSED review. The clean-up carrier itself changes PAYLOAD files, so its own deploy already needs a new
  release file (finding 5).

### 14.2 Tests (Linux legs only; never on this Windows host)
- test_public_market_recorder.py: catalogue builders on response-shaped fixtures of the four endpoints (TRADIFI excluded,
  PENDING_TRADING kept, marginAsset = quoteAsset, Bybit symbolType classes and `...PERP`, OKX instCategory/settleCcy); refresh
  subscribes a new listing on the open connection with no reconnect and no gap, keeps the old set on error, refuses a large
  drop; split at the limits (563 -> 3 x <= 250 and never > 1024; Bybit args per connection < setting; OKX requests < 60 KB and
  <= requests_per_hour); stable assignment; per-connection progress and gap rows, legacy progress as first gap start;
  Binance rotation against a fake server that cuts at N s: no gap row, no duplicate aggregate id; failed successor -> ordinary
  gap; OKX idle ping and trades-all parsing; Bybit one subscription feeds raw rows and taker buckets; states pinned/measure/on/
  off with the end-of-day return and the 60 s re-read; check-config refusals; storage-report; the floor path keeps files.
- test_public_market_recorder_recovery.py: compaction of `trades/bybit` and `trades/okx` like Binance.
- test_public_market_startup.py: MODES (:37) updated; `reload` of several modes in parallel inside 75 s; retired `live`
  stopped and not started; foreign holder and unknown mode refused before signals; the test at :1021-1032 (restart live
  refused) rewritten for the new set.
- test_public_market_reconcile.py / _loop.py: 563-symbol live fixture; unplanned symbols counted, not refused; no `--inventory`;
  prune: each condition of 10 failing alone deletes nothing (guard absent, marker or fsid wrong, young day, changed stat,
  missing/MISMATCH/unplanned group, crossover group without receipt), ledger before unlink, PRUNED jobs never re-run, crash
  between ledger and unlink completes safely.
- test_public_liquidation_recorder.py / test_public_deribit_recorder.py: no import of the recorder; AST identity of the copies.
- tests/architecture/test_tripwires.py: the two new clock rows (L0).
- test_tape_kraken.py: instrument refresh 300 s.
- Deploy test: settings class accepted only for the listed settings file with valid structure and unchanged code hashes.

### 14.3 Manifest rows
| name | change | src -> dst | after | restart |
|---|---|---|---|---|
| live_config | NEW | repo/deploy/router/live.json -> /data/recorder/live.json | `python -I -c` stdlib JSON check (schema 1, closed keys) | null |
| start_public_market | content | unchanged | sh -n | null |
| public_market_recorder | content | unchanged | `--selftest`, then `check-config /data/recorder/live.json` | `sh /data/recorder/start-public-market.sh reload live live-binance live-bybit live-okx ratios history` |
| public_market_reconcile | content | unchanged | --help | `... reload reconcile` (HISTORY row 7) |
| public_liquidation_recorder | content (L0) | unchanged | --help | `... restart liquidations` |
| public_deribit_recorder | content (L0) | unchanged | --help | `... reload deribit` |
| tape_recorder | content | unchanged | --help | `python -I /data/recorder/restart_tape_recorder.py` (HISTORY row 9) |
| market_symbols | REMOVED later | - | - | - |
Every new dst sits in the existing /data/recorder (the deploy tool only scp's to `<dst>.sync-new` and moves it, sync_state.py
:3313-3322; it creates no directory and deletes nothing, finding 6). Data directories are created by the workers
(durable_directory :99-121). `market-symbols.json` is retired only after Binance is `on` and the reconcile R1 and HISTORY
plan v2 are running (nothing reads it then): its manifest entry is removed and the file with its `.sync-prev` is added to
history_move's `stop-old` retirement list (HISTORY-DESIGN 4.2), the one designed and tested file-retirement step.

### 14.4 Deploy order (merged with HISTORY-DESIGN 6.4)
1. Clean-up carrier deploy (with its new release file).
2. L0 deploy; check both services resume (restart liquidations, reload deribit).
3. HISTORY code PR then Live PR merged; one release file covers both (one set of four qualifications, rule REUSE).
4. Live deploy: live_config, start_public_market, public_market_recorder (reload starts the three venue workers: Binance
   `pinned`, Bybit taker as today, OKX off), tape_recorder. Check the gap rows of the switch (seconds).
5. Settings flip: OKX `measure`, Bybit raw `measure` (7.2-1). Gate 7.3, then `on`.
6. HISTORY Deploy A/B as planned; Deploy B reloads reconcile with R1 (and 9.2).
7. Settings flip: Binance `measure`; gate 7.3 incl. 9.3; R2 first if needed; then `on`; HANDOFF line to Codex (13).
8. After the HISTORY prune-nvme and one week of Binance `on`: retire market-symbols.json (14.3). Prune stays off until Q-L2.

## 15. Open questions for the user
- Q-L1 (same as HISTORY Q2, asked once): live trades of TradFi perpetuals too (Binance 249, Bybit 322, OKX 250 stock/commodity
  swaps; Kraken's 41 TradFi PF_ are recorded today), or crypto only (recommended: crypto only; Kraken's TradFi recording then
  stops for new days, files kept)?
- Q-L2: when the storage forecast falls below 60 days, may the program prune Binance live day files whose every symbol-day
  is verified against the official Binance archive on the USB disk, oldest first (the archive keeps every trade; the live
  receive time of those days is lost)? Recommended: yes; otherwise it stops and asks you then.
- Q-L3 (may be settled by the coordinator under PLAN item 5): extend the archival receive-clock allowance to the
  liquidation and Deribit recorders so each runs on its own file (recommended), or keep them loading the trade recorder?

## 16. Measurements still needed before code depends on them (no guessing)
The step-1 day per venue (7.1); Binance: acceptance of SUBSCRIBE batches of 200 on the `/market/stream` route and the URL
first batch; OKX: trades vs trades-all per push and against the archive; Bybit: raw JSON bytes per day versus its csv.gz
archive; reconcile at full width (9.3); daily growth of the other tapes (futures_data, kraken, funding) for the forecast.

## Revision 1 (2026-11-27, after the independent review)
This is the first written version: the review found no file (finding 1, correct) and checked the code against the decisions
instead. Every finding was verified against the carrier code, the decisions and the official pages; dispositions:
1. Missing file: CONFIRMED; this file.
2. Reconcile refuses symbols outside the pinned 50 (:943-949, :1039-1040, :1414-1419; plus :903-905): CONFIRMED; 9.1 R1 lands
   before Binance `measure` (7.2, 14.4); HISTORY-DESIGN 5's inventory bullet superseded.
3. No `restart live`; recorder restart null; restart takes only archive|liquidations (:163-166): CONFIRMED; 12 (multi-mode
   parallel reload under the measured 120 s SSH limit) and the manifest row of 14.3.
4. Hidden cross-imports (:717-728, :707-716): CONFIRMED at run time; one part CORRECTED: their tests import
   `scripts.public_market_recorder`, so the import graph does select them; 11 removes the imports (L0), fallback stated.
5. Closed PAYLOAD / CONFIG / docs-only rule (:16-18, :79-80): CONFIRMED; 14.1, plus the settings class of 6 so scope flips do
   not need four new legs.
6. Deploy tool cannot mkdir/delete/migrate (:3313-3322): CONFIRMED; no new directory needed (14.3); retirement through
   history_move's tested step.
7. Bybit catalogue read once (:913) and stream() never returns (:884-897); Binance static; Kraken hourly: CONFIRMED; 3.
8. Official limits: Binance and Kraken re-read and CONFIRMED (0.4); OKX connection limits CONFIRMED; trades-all one trade per
   push kept as a measurement (7.1). 4.1-4.3 apply them; 4.3 removes the daily 24 h gap.
9. Duplicate streams: CONFIRMED (:877-878; tape_recorder :32-36; xv_tops subscribes book tops only, no trades); 1, 5.2, 13.
10. Prune vs layout: CONFIRMED; 10 prunes whole receive-day files only when every symbol-day group is covered, Binance only,
    behind the /history guard; added the PRUNED job state (without it reconcile would re-run a pruned day and copy the whole
    archive day back to the NVMe). Nuance: OKX archives here are monthly (verify after month end + 2 days).
11. No storage governor: CONFIRMED; 8 names who stops (the program refuses, the owner forecasts and asks) and the measured
    floor behaviour (worker exits and retries, nothing deleted). Figures updated to 441.3 GB free / 323.0 GB above floor.
12. Reconcile output placement: CONFIRMED as an open classification; 9.4 classifies it as live (NVMe), reads /history only.
13. Clock-tripwire rows: CONFIRMED; no new scripts/ worker for live (2), two rows for L0 (11).
14. One progress file and gap area per venue (:812-817): CONFIRMED; 5.3.
15. Scope filters (:229-240, :308-309, :317; tape_recorder :1020, :1151): CONFIRMED and measured (0.3); 1, 3, Q-L1.
None rejected. Found while verifying (not in the review): the current Bybit subscription is at 20,162 of 21,000 characters
(0.3); reconcile's temporary decode scales with full width (9.3, possible R2); a sequential multi-mode reload would exceed the
120 s deploy call (12); the running ratios/history supervisors still pass `--inventory`, so only a supervisor reload reaches
them (12); TradFi counts per venue (0.3); Kraken's sunset date confirmed on the official page (13).
Changes to HISTORY-DESIGN implied here: 3.3 `reload` takes several modes in parallel; 5 reconcile reads no inventory and
`--max-jobs` 1000; 6.3 gains the rows of 14.3; 6.4 order merged as 14.4.
