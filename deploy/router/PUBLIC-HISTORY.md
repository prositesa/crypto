# Free public historical data continuation

`scripts/public_market_history.py` is a standalone Linux, standard-library worker.
It makes public GET requests only. No exchange keys, account operations, paid
options-chain archive, LIVE trading or RouterOS change belongs to this worker.

Source delivery is not runtime acceptance or deployment. Root runs the official
Linux qualifier, integrated source review and deployment workflow. The history
helper has not run product tests or a long download on Windows or production.

## Where the history lives

Decisions HISTORY-ON-USB-20261127, HISTORY-FULL-ON-USB-20261127 and
HISTORY-ROLLING-YEARS-20261127, design `HISTORY-DESIGN.md` (Claude 85437152,
2026-11-27, approved by the user with its five recommended answers):

- Every history archive lives on the USB history disk under **`/history/archive`**,
  the `root` of the history config. Nothing of the history is ever written to the
  NVMe; while the disk is absent the history tools write no history anywhere.
  The old root `/data/archive` is retired: `history_move.py` copies and verifies it
  onto the disk, its `final` writes the move receipt that activates the data tools,
  and its `prune-nvme` deletes the verified NVMe copies.
- Program files and the config stay on the NVMe in `/data/recorder`; process locks
  and logs live in the private run directory `/data/recorder/public-market-run`.
- Scope: whole trade history of every listed and delisted **crypto** USDT- and
  USDC-margined perpetual (TradFi perpetuals, coin-margined, dated, spot, margin and
  options contracts are not downloaded). One tool per venue downloads trade history:
  Binance USD-M aggTrades in `public_market_history.py`, Bybit, OKX and Kraken trades
  in `venues.py`. `mirror.py` keeps the Binance USD-M klines, mark prices, funding,
  metrics and book-depth samples; it no longer downloads dated-contract klines or
  mark prices and keeps the files it has.
- Rolling years: when the free space above the floor lasts fewer than
  `rolling.forecast_days` of the steady growth the tools counted (with at least 7
  covered days), or is below `rolling.full_margin_bytes` (20 GB) whatever the
  coverage, `history_move.py roll` deletes the oldest complete calendar year of trade
  files on all four venues together, after writing its ledger row and only when no lab
  hold names that year. It is fully automatic with no notice; the non-trade archives
  are kept for every year.

## The history config

`/data/recorder/history.json` (repository `deploy/router/history.json`, schema 1,
closed keys; every history tool refuses a malformed one):

| Key | Meaning |
|---|---|
| `root` | `/history/archive`, strictly inside `disk.mount` |
| `run_dir` | `/data/recorder/public-market-run` (NVMe program state) |
| `disk` | `mount` `/history`, `marker` `.trader-history-disk`, the disk `uuid`, `min_bytes` 1e12, `separate_from` [`/`, `/data`] |
| `floor` | `{share, extra_bytes}`: floor bytes = `int(share * total) + extra_bytes` against `f_bavail` of the root's filesystem; the history disk uses share 0 and 50 GB |
| `trades.<venue>.from` | `"earliest"` or `"YYYY-MM"`, the first month a trade tool plans (OKX: a UTC+8 month); narrowing never deletes held files |
| `venues.<venue>.enabled` | Bybit, OKX and Kraken switches of `venues.py` (replaces the old `venues.enabled` file) |
| `mbit.<tool>` | optional byte cap of `archive`, `venues`, `mirror`; 0 = none (HISTORY-DAILY-FULLSPEED-20261125) |
| `rolling` | `forecast_days`, `growth_window_days` (7..61: the counters keep 62 days), `full_margin_bytes` (20 GB, at least 1 GB) of `history_move.py roll` |

Every data tool runs the same history-disk guard (`history_guard`, copied verbatim
into each tool) before any write, mkdir or delete under the root, and again before
each new file: the root resolves inside the mount with no symlink, the marker holds
the configured UUID, the filesystem identity matches that UUID, the disk is larger
than `min_bytes` and separate from `/` and `/data`, mount and root belong to the
running user and are not group- or world-writable, and the move receipt
`<root>/manifests/move/receipt.json` is complete. While it fails the tool writes
nothing, logs one line when the verdict changes, re-checks every 5 minutes (`venues.py`
every `SYNC_RETRY_S`) and never exits, so a missing disk never makes its supervisor
restart it. The trade tools never plan a year older than `earliest_trade_year` of
`<root>/manifests/rolling/floor-year.json`.

Growth counters (design change ROLL-GROWTH-COUNTERS): each tool that writes the root
counts, per UTC day, the bytes of the data files it lands and deletes in
`<root>/manifests/growth/<tool>.json`: `archive.json` (`public_market_history.py`),
`venues.json` (`venues.py`) and `mirror.json` (`mirror.py`):

```json
{"schema": 1, "tool": "venues", "updated_ms": 1795564800000,
 "days": {"2026-11-25": {"steady_landed": 0, "steady_deleted": 0,
                         "backfill_landed": 0, "backfill_deleted": 0}}}
```

- What counts: every data file that lands (verified and renamed into place, or
  written whole) and every data file the tool deletes (the daily files of a month
  whose monthly file landed, a held copy a newer version replaced), trade and non-trade
  data alike (venue klines, funding, open interest, instrument snapshots, DVOL pages,
  mirror files). Marks, partial files, manifests, ledgers, registers and state files do
  not count.
- Steady or backfill: a file is steady when the period it covers (the day or month its
  name ends with; OKX names a UTC+8 one, read as UTC; a DVOL page's `end_timestamp`)
  ended within `rolling.growth_window_days` before the UTC day it lands (for a deleted
  file: the day it landed, its mtime); anything older, and a file whose name holds no
  date (a Binance Spark part export), is backfill. A landing is steady only when its
  period also ended after the move receipt's `completed_ms`
  (`manifests/move/receipt.json`): the counters start with the receipt, so the first
  whole-history download, which fetches the newest periods of every symbol first, is
  backfill however recent those periods are. A deletion is backfill when the month of
  the deleted file ended at or before the receipt (its monthly arrived with the move and
  was never counted), so the dailies the move brought along do not pull steady growth
  down. A held copy a re-published file replaces counts as deleted with that landing's
  kind.
- Written atomically (temporary file, fsync, rename) under the guard at the end of
  every pass, whatever ended it, and every 5 minutes while files land; each flush adds
  today's row even when nothing landed, so a pass covers its day. Only the last 62 days
  are kept. A failing guard or write keeps the counts for the next flush; an unreadable
  or malformed file is logged and counted again from now.

`history_move.py roll` reads the three files: steady growth per day is the sum of
`steady_landed - steady_deleted` over the complete UTC days of the last
`rolling.growth_window_days` (today is left out), divided by the days the counters
cover. Backfill bytes never count as growth, whatever failed while they landed, and
roll's own deletions are counted by nobody. A malformed counters file is logged, listed
in `status.json` (`growth_unreadable`) and left out, never a failure. A full disk
always frees a year: below `rolling.full_margin_bytes` above the floor the oldest year
goes even with no counters at all, so the backfill stopped at the floor never waits
for a measurement.

No data tool writes a hold. `<root>/manifests/holds/<name>.json` (`{"schema": 1,
"holder", "kind": "lab", "years": [...], "reason"}`) is for lab and learning jobs only:
a hold naming a year keeps that year until the job deletes it; a hold of another kind
(the old `backfill` kind) or without a year is malformed and fails `roll` (logged in
its ledger). Old `*.lastheld` stamps are not read.

## Supervisor and commands

`/data/recorder/start-public-market.sh` (started by `start-recorder.sh` at every
container start) supervises each history tool in its own session with its own
launcher lock in the run directory. A worker that exits is started again with a
1 to 30 second back-off; the other modes never depend on it. Each supervisor appends
its worker's output to `public-market-run/<mode>.log`. The run directory it passes as
`--run-dir` must be the config's `run_dir`: `history_move.py` reads only the config's,
for its own lock and log and for `mirror.pass.json` and `venues.pass.json`.

| Mode | Worker (`/data/recorder/venv/bin/python -I` ...) |
|---|---|
| `mirror` | `/data/recorder/mirror.py loop --config /data/recorder/history.json --run-dir /data/recorder/public-market-run` |
| `venues` | `/data/recorder/venues.py loop --config /data/recorder/history.json --run-dir /data/recorder/public-market-run` |
| `archive` | `/data/recorder/public_market_history.py loop --config /data/recorder/history.json --run-dir /data/recorder/public-market-run` |
| `reconcile` | `/data/recorder/public_market_reconcile.py loop --config /data/recorder/history.json --run-dir /data/recorder/public-market-run --live-root /data/tape/public-market --output-root /data/tape/public-market` |
| `roll` | `/data/recorder/history_move.py --config /data/recorder/history.json roll`: one step at once whenever its supervisor starts (every container start, a `start` that finds roll down, `reload roll`), then the next step 24 hours after the previous one ended, whatever its exit (status 1 is a real failure, already in the history ledger; BUSY, another history_move command holding its lock, ends with 0). The pause is relative, so the step time drifts |

`reconcile` reads no symbol list (LIVE-DESIGN 9.1): it takes the symbols of the live
Binance files, any number of them, and its coverage from the aggTrades plan v2. A settled
live symbol-day becomes a job only when the plan has its daily or monthly row and does not
block the symbol; the others are counted as `unplanned` or `blocked` in
`progress/reconciliation.json`, never refused, never `WAITING_ARCHIVE` or attention, and
become jobs once the plan lists them. `--max-jobs` (default 1000) bounds the jobs of one
poll whatever the number of symbols. The report stays bounded: per reason a total, the
counts of the newest 50 days and the number of older days; at most 50 processed jobs listed
with a count of the rest (the index keeps everything). The old `--inventory` argument is
refused (exit 2), so the start script and reconcile ship in one release and reload together.

```sh
sh /data/recorder/start-public-market.sh                  # start every supervisor (idempotent)
sh /data/recorder/start-public-market.sh reload MODE      # replace MODE's supervisor, or start one
sh /data/recorder/start-public-market.sh restart archive  # retire only the archive worker
```

`reload MODE` is the deploy restart of the history tools. A running supervisor keeps
its old script text in memory, so only a new supervisor picks up a changed worker
argv. It finds the supervisor that holds the launcher lock by its exact command line
`/bin/sh /data/recorder/start-public-market.sh run MODE` in its own session, sends
SIGTERM through a pidfd (the supervisor stops its worker group and waits for it),
waits up to 60 seconds without any forced kill, starts `run MODE` in a new session
and waits up to 10 seconds for that supervisor to take the launcher lock. It reports
success only for the supervisor it started: when another one takes the lock first (for
example a replacement an earlier reload left waiting, which may run older script
text), it exits 1 with `reload incomplete` and that pid; run it again. With no
supervisor it starts one; a lock held by any other process is refused and nothing is
signalled.
When the old supervisor is still stopping after the 60 seconds (its worker has not
exited yet), the reload still sends no kill: it starts one replacement in a new
session that holds `public-market-run/MODE.takeover.lock` and waits, without a timer,
for the launcher lock, so it takes over the moment the old supervisor exits and the
mode is never left without a supervisor. The reload then waits up to 10 seconds for the
replacement to take one of the two locks: if the old supervisor has exited by then, the
replacement takes over at once and the reload exits 0 with `supervisor running`; if it
holds the takeover lock and waits, the reload exits 1 with `reload incomplete` and the
waiting pid, so the deploy row reports its restart failed (the new script text is not
running yet). A repeated reload while the old supervisor is still stopping sends it one
more SIGTERM, which it ignores, waits the stop wait again and starts no second
replacement.
Run `reload MODE` again after the old supervisor has exited to confirm. A worker that
never exits is never killed; its output is in `public-market-run/MODE.log`. What the
reload starts never depends on its output: when the deploy's ssh connection drops
during the stop wait, it still starts the new supervisor or the waiting replacement.
`restart archive|liquidations` retires only that worker; its supervisor restarts it.

Read-only checks, which touch no disk: each tool's `--help`;
`python -I /data/recorder/<tool> check --config /data/recorder/history.json` for
`mirror.py`, `venues.py`, `public_market_history.py` and `public_market_reconcile.py`;
`python -I /data/recorder/history_move.py --config /data/recorder/history.json check`,
whose `--config` comes before the command.
`history_move.py` keeps its own lock and log (`history-move.lock`,
`history-move.log`) in the run directory as well.

## The Binance plan

Per HISTORY-DESIGN 2.2 and the approved scope, the plan lists the official S3
monthly **and** daily aggTrades folders of USD-M (pagination included; COIN-M and
spot are never listed) and classifies each folder with the keyless USD-M exchange
information, recording that evidence: a crypto perpetual (`contractType`
`PERPETUAL`, USDT or USDC) is planned; dated contracts, `TRADIFI_PERPETUAL` and
other quotes are not; a delisted symbol without a catalogue class is classified by
the best recorded evidence and the rule used is written in the plan, never
silently. A monthly ZIP is selected when published; daily ZIPs only for months
without one. Rows run newest month first across all symbols, limited by
`trades.binance.from` and the rolling-years floor year, so a full disk holds the
newest data. A daily ZIP and its mark are deleted, under the guard, once the
monthly ZIP of that symbol-month is downloaded and verified (sealed
`.public-history.ok.json` mark). The pinned fifty-symbol inventory (`--inventory`)
and the deployment seed plan (`--initial-plan`) no longer apply to this worker.

**PRESERVE-UNPARTITIONED-S3-ARTIFACTS-20261124** preserves the measured Spark
`part-00000-0fae7358-a956-4804-a6d4-1682c07a5127-c000.zip` as a real source archive.
Official S3/HEAD measured **417,496,454 bytes**, ETag
`"f26920d143bf588878fba53f7a2dcc7d-50"`, LastModified
`2023-12-14T17:44:11.000Z`; its official checksum is
`5769ccd982374c3a08dafa279cf3f0a4fcdecd2f14a76aaeb07f770dfccc400c`.
The preserved Linux metadata proof is `DIAG-PUBLIC-S3PARTS-08e1` under the
canonical public-market evidence directory. Content was not inspected, so this
worker claims neither emptiness nor duplication nor any particular month.

The measured Spark UUID filename class is accepted only in the same planned-symbol
USD-M aggTrades scope. Its actual size is included in selected/preflight bytes;
it downloads through the normal official SHA256/CRC/resume path and remains an
immutable ZIP. The plan's `artifacts` index marks it `unpartitioned-spark-part` with
`dated_coverage: false`. `Archive.kind` exposes `monthly`, `daily`, `spark-part` or `unsorted-month`;
`Archive.month` returns `None` for either unpartitioned artifact kind. Only a dated canonical monthly
object suppresses redundant daily downloads. An artifact never supplies dated
coverage and never suppresses daily keys. This preserves all available source
history without an expensive download merely to justify throwing an object away.

Any other unknown ZIP is retained with key/bytes/version/reason in `unresolved`
and its digest, counted in complete listing/capacity totals, and blocks the
downloads of its own symbol only (HISTORY-DESIGN 2.2 per-file isolation). One such
object no longer aborts the remaining symbol/period listings. The listing reports `listed-unresolved` for unknown coverage; nothing is silently excluded.

`loop` is the only download command. It consumes the saved exact plan. Each pass
first syncs up to 25 BTC/ETH DVOL pages per
currency, then works through the plan until 64 ZIPs were downloaded in that pass
(verifying or rechecking existing ZIPs does not count), so neither a large Binance
history nor DVOL starves the other. After completing a plan, the first pass at least
24 hours after its listing re-lists official directories to discover new or
republished objects. An unfinished plan resumes first. Live recording runs
independently, continuously.

**HISTORY-DAILY-FULLSPEED-20261125**: the worker runs at all hours with no artificial
ZIP bandwidth cap. SIGTERM/SIGINT stop it with durable progress, checked between
local hash/CRC reads and each transfer chunk. Mirror and this worker write disjoint
datasets, so no shared mirror lock pauses it. One nonblocking Linux flock in the run
directory, `public-market-run/archive.worker.lock`, owns this worker; it is taken
before the history-disk guard, so a worker waiting for the disk can still be
restarted or reloaded. One ZIP transfer runs at a time. Public requests are spaced at
least one second apart.
HTTP 403/418/429 and transient 5xx use bounded retries and respect numeric/date
`Retry-After`, defaulting to a conservative ten-minute cooldown.

## Capacity and durable immutable files

The free-space floor comes from the history config: `int(share * total) +
extra_bytes` of the root's filesystem, counted against the bytes this user can
use (`f_bavail`); on the history disk that is **50 GB**
(HISTORY-ROLLING-YEARS-20261127). The whole-plan estimate (selected ZIP sizes
minus existing bytes, plus the DVOL forecast) is reported in status, never a
refusal. The floor is rechecked before each ZIP chunk or DVOL page publication;
reaching it ends the pass as `deferred-floor` and the loop retries later. Nothing
is deleted to make room: older trade years leave only through the rolling-years
step of `history_move.py roll`.

Binance files retain their original bucket-key layout under `/history/archive/data/`.
They remain ZIPs. Their official `.CHECKSUM` must name the exact ZIP and contain a
SHA256; full downloaded bytes and all ZIP member CRCs must verify before immutable
publication. This does not extract any CSV onto disk. Existing final paths are
never overwritten, even when Binance republishes a key: a differing official
version causes recheck/refusal with existing bytes preserved.

Owned partials use `<zip>.public-history.part` and an atomic durable `.json`
checkpoint. A checkpoint records source version, expected size/SHA, durable offset
and prefix digest. Restart reads the partial prefix once. Resume requires HTTP 206,
the exact Content-Range, listed total/remaining Content-Length and ETag. A server
that ignores Range cannot truncate a partial. Short bodies, interrupted transfer,
bad digest, CRC failure and rollback remain visible. A crash between data fsync
and checkpoint can retain extra prefix bytes, whose full final SHA must still
verify. A final hardlink published before receipt failure is reverified and only
its matching owned partial hardlink/checkpoint can then be cleaned.

An owned `.public-history.ok.json` receipt binds key/version/SHA to device, inode,
size, mtime and ctime. A later poll reuses this verified receipt when unchanged;
it does not rehash every historical ZIP. Foreign file changes, timestamp rollback,
missing receipts or source-version changes require full SHA/CRC verification.

State and health live in `/history/archive/manifests/public-history/`:

- `aggTrades-plan.json`, `aggTrades-complete.json`: exact listing and completion.
- `dvol-<currency>-1-estimate.json`: coarse coverage, first fine page,
  compressed sample size, projected rows/bytes/request count and uncertainty.
- `dvol-<currency>-1.json`: next end cursor and committed page identity.
- `dvol-<currency>-1-tail.json`: mutable overlap, observed bars, missing
  buckets, original sweep target/cursor and explicitly non-final coverage.
- `status.json`: timestamp, activity, capacity totals, refusal/pause and progress;
  `asof-pass-complete` carries non-final DVOL tail/gap summaries.

This worker does not send alerts itself. AUTOSTART/health monitor integration is
owned by Root and must retain the existing SafeBox-only mail route.

## Deribit public DVOL contract

The official endpoint is
[`public/get_volatility_index_data`](https://docs.deribit.com/api-reference/market-data/public-get_volatility_index_data).
It returns `[timestamp, open, high, low, close]` candles. Its integer
`result.continuation` becomes the **next `end_timestamp`**; null terminates that
requested interval. The worker starts at epoch zero rather than inventing a first
listing date, keeps the original bounded target, rejects nondecreasing cursors,
and resumes backwards until null. The original epoch-zero history pass keeps its
fixed target and resumes its own cursor; it is not replayed for every new job.
The worker stores only the finest official public resolution, `1` second; paths and
checkpoints carry it as `1`. The daily `1D` candle is read only for the estimate below.

Before the first backfill, it walks the small `1D` history to measure actual coarse
coverage and samples one page at the stored resolution. The report projects
request count and compressed bytes with a twofold sample allowance. These are
estimates: coarse earliest coverage does **not** establish the earliest available
one-second candle or a guaranteed size. Disk floor checks continue during actual
pages. The first sampled finest page is reused for its exact request. Saved
compressed pages preserve the public request and response under
`public-dvol/<currency>/1/<start>-<end>.json.gz`. Page publication is
durable before cursor advancement. Recovery uses a published page instead of
making a duplicate request. Changed committed-page metadata triggers full gzip/
SHA recheck; the cursor never advances from a failed publication.

**OBSERVED-DVOL-TAIL-ANCHOR-20261124** is the coordinator's measured correction.
The actual public API rounds an arbitrary `start_timestamp` down to its resolution
bucket. Validation accepts that bucket while rejecting earlier/unrelated rows.
The measured BTC one-second response ended at `1795482251000` although its request
ended at `1795482259114`; a later response filled seven previously absent seconds
before the old requested target. BTC/ETH minute OHLC and ETH current-day close also
changed. Advancing to `old_target + 1` both lost late bars and refused valid rounded
periods.

The first latest page therefore seeds a separate tail at its **latest observed
bucket**, or earliest observed interior hole. Later tail sweeps replay that anchor,
including the current candle, and retain missing buckets until actually observed.
The trailing interval after the latest observed candle stays `pending_after`;
request time is not a completeness frontier. Each sweep freezes its own target,
follows every backwards continuation, and advances `anchor`/`observed_through` only
after the whole valid window reaches null. A missing latest bar in a later partial
answer cannot erase the previously observed frontier. Tail and historical pages
share the same 25-page budget per pass: while the historical backfill is unfinished,
the tail sweep takes half of it (at least one page) and the backfill the rest.

Tail pages are immutable observations under
`public-dvol/<currency>/1/tail/<start>-<target>-<cursor>.json.gz` and keep
request, original response and receive timestamp. A revised OHLC produces a new
as-of sweep file, preserving the original bytes. A crash after page publication
replays that page before committing the tail cursor. The latest/current candle is
retained on the next sweep even when no interior hole remains.

`complete` means pagination of that particular captured interval was exhausted.
It **does not mean upstream finality**, absence of late data or a mathematical
guarantee against future revisions. Tail receipts explicitly set `final: false`
and `revision_coverage`; revisions before the retained anchor are outside that
observation's coverage. The official API documents no finality or lateness bound,
so this worker invents no seconds cap or expensive default multi-year revision
replay. Original raw responses and observed gaps remain available for a later
deliberately scoped revision study.

Binance's official [public data contract](https://github.com/binance/binance-public-data)
documents daily/monthly files, futures aggTrades and per-ZIP `.CHECKSUM`; the S3
listing and actual ZIP transfer still provide the current source sizes/versions.

## Explicit remaining integration work

This source supplies the selected archive inventory, verified ZIP paths and durable
history/DVOL continuation. **Live-stream versus daily-ZIP aggregate-ID and actual
payload comparison/gap reconciliation is not implemented here.** A sealed live
day must be compared with the matching verified official daily archive, missing
IDs recovered from that ZIP, and a truthful verification receipt produced by the
integrating owner. An unavailable current-day archive must never be called
verified. Monthly-only coverage is historical coverage, not proof of a live day's
payload. Deribit live options recording is also a separate authorization and
implementation; DVOL history does not claim that task complete.


Historical measurement of the former pinned fifty-symbol plan: the actual complete pinned50 listing also contains SOLUSDT-aggTrades-2021-03-unsort.zip (76,383,247bytes) in its daily directory. Its valid matching-symbol/month class is retained as unpartitioned-unsorted-month with dated_coverage:false and normal SHA/CRC/resume checks. Other unknown ZIPs still block downloads. The measured72800ZIP listing totals607245020793bytes; after this classification3408 selected ZIPs total306048977828bytes, including493879701unpartitioned source bytes. These selected totals are capacity inputs, not a claim that downloads already completed.
