# Free public historical data continuation

`scripts/public_market_history.py` is a standalone Linux, standard-library worker.
It makes public GET requests only. No exchange keys, account operations, paid
options-chain archive, LIVE trading or RouterOS change belongs to this worker.

Source delivery is not runtime acceptance or deployment. Root runs the official
Linux qualifier, integrated source review and deployment workflow. The history
helper has not run product tests or a long download on Windows or production.

## Inputs and commands

Use the **same existing file** that pins the live recorder's fifty symbols.
Never invoke `select` again for history or use the older size-ranked 396 GB
estimate as a measurement of the current volume-ranked inventory.

```sh
python -I /data/recorder/public_market_history.py list \
  --inventory /data/recorder/market-symbols.json --root /data/archive
python -I /data/recorder/public_market_history.py loop \
  --inventory /data/recorder/market-symbols.json --root /data/archive
```

The official startup passes `--initial-plan /data/recorder/aggTrades-seed-plan.json`.
This immutable deployment seed is the already validated saved50 plan,632517 bytes,
SHA256 `112ec8c62d2436410a4711fe983d6c9ae66fcbd7a488473cb2f226265009f2c5`.
Only when the working plan is absent does the worker validate/reclassify the seed
offline and durably adopt it. An existing working plan always wins; a missing or
invalid explicitly configured seed refuses instead of silently re-listing50 symbols.
The seed stays unchanged. The evolving working plan under `manifests/public-history`
is never a source-managed deploy file, so a later deployment cannot roll it back.

The deploy self-check is metadata-only and works outside the heavy window:

```sh
python -I /data/recorder/public_market_history.py check-plan \
  --inventory /data/recorder/market-symbols.json \
  --initial-plan /data/recorder/aggTrades-seed-plan.json
```

It validates the existing plan schema/pinned inventory, makes no provider request,
and creates no archive state or lock. Normal history resumes the working plan and
performs a fresh listing only under the existing completed-plan/24-hour policy.

`list` measures the complete official S3 monthly **and** daily aggTrades
directories for all pinned symbols, including pagination, before any ZIP fetch.
The durable plan records the inventory file's SHA256, every selected key/size/
LastModified/ETag, row digest, aggregate bytes and bytes per symbol. It also records
all listed bytes separately. Select a monthly ZIP when published; use all listed
daily ZIPs only for months without a monthly ZIP. Already stored dailies are kept.
The plan therefore provides full available coverage without downloading duplicate
daily copies of already available monthly data.

**PRESERVE-UNPARTITIONED-S3-ARTIFACTS-20261124** preserves the measured Spark
`part-00000-0fae7358-a956-4804-a6d4-1682c07a5127-c000.zip` as a real source archive.
Official S3/HEAD measured **417,496,454 bytes**, ETag
`"f26920d143bf588878fba53f7a2dcc7d-50"`, LastModified
`2023-12-14T17:44:11.000Z`; its official checksum is
`5769ccd982374c3a08dafa279cf3f0a4fcdecd2f14a76aaeb07f770dfccc400c`.
The preserved Linux metadata proof is `DIAG-PUBLIC-S3PARTS-08e1` under the
canonical public-market evidence directory. Content was not inspected, so this
worker claims neither emptiness nor duplication nor any particular month.

The measured Spark UUID filename class is accepted only in the same pinned-symbol
USD-M aggTrades scope. Its actual size is included in selected/preflight bytes;
it downloads through the normal official SHA256/CRC/resume path and remains an
immutable ZIP. The plan's `artifacts` index marks it `unpartitioned-spark-part` with
`dated_coverage: false`. `Archive.kind` exposes `monthly`, `daily`, `spark-part` or `unsorted-month`;
`Archive.month` returns `None` for either unpartitioned artifact kind. Only a dated canonical monthly
object suppresses redundant daily downloads. An artifact never supplies dated
coverage and never suppresses daily keys. This preserves all available source
history without an expensive download merely to justify throwing an object away.

Any other unknown ZIP is retained with key/bytes/version/reason in `unresolved`
and its digest, counted in complete listing/capacity totals, and blocks `fetch`.
One such object no longer aborts the remaining symbol/period listings. `list`
reports `listed-unresolved` for unknown coverage; nothing is silently excluded.

`fetch` consumes the saved exact plan, and refuses a missing or changed inventory
or plan. `dvol` continues only BTC/ETH DVOL. `loop` alternates up to 25 DVOL pages
per currency with one new/rechecked ZIP, so a large Binance history cannot starve
DVOL. After completing a plan, the next night at least 24 hours after its listing
re-lists official directories to discover new or republished objects. An unfinished
plan resumes first. Live recording runs independently, continuously.

Every command except metadata `list` enforces the heavy window **21:00–03:00 UTC**
(00:00–06:00 Riyadh), including local hash/CRC reads and each transfer chunk.
SIGTERM/SIGINT leave durable progress. `fetch`/`dvol` return cleanly when paused;
the loop waits and resumes next night. One nonblocking Linux flock owns this
worker's archive state. One ZIP transfer runs at a time, default **8 Mbit/s**;
`--bytes-per-second` can lower the rate. Public requests are spaced at least one
second apart. HTTP 403/418/429 and transient 5xx use bounded retries and respect
numeric/date `Retry-After`, defaulting to a conservative ten-minute cooldown.

## Capacity and durable immutable files

Preflight uses actual listed **selected** ZIP sizes minus existing bytes, plus
the measured DVOL sample forecast. It requires free bytes after the work to stay
above **10% of that same filesystem's total capacity + 20,000,000,000 bytes**.
The same floor is rechecked before each ZIP write or DVOL page publication.
Insufficient capacity produces a visible refusal and preserves history. No user
history, dailies, foreign partial files or archives are evicted. Root must report
the actual estimate and obtain the user's capacity decision if it does not fit.

Binance files retain their original bucket-key layout under `/data/archive/data/`.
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

State and health live in `/data/archive/manifests/public-history/`:

- `aggTrades-plan.json`, `aggTrades-complete.json`: exact listing and completion.
- `dvol-<currency>-<resolution>-estimate.json`: coarse coverage, first fine page,
  compressed sample size, projected rows/bytes/request count and uncertainty.
- `dvol-<currency>-<resolution>.json`: next end cursor and committed page identity.
- `dvol-<currency>-<resolution>-tail.json`: mutable overlap, observed bars, missing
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
Resolution defaults to the finest official public `1`
second. Supported alternatives are `60`, `3600`, `43200` and `1D`; paths and
checkpoints keep each resolution separate.

Before a long CLI backfill, it walks the small `1D` history to measure actual coarse
coverage and samples one page at the requested resolution. The report projects
request count and compressed bytes with a twofold sample allowance. These are
estimates: coarse earliest coverage does **not** establish the earliest available
one-second candle or a guaranteed size. Disk floor checks continue during actual
pages. The first sampled finest page is reused for its exact request. Saved
compressed pages preserve the public request and response under
`public-dvol/<currency>/<resolution>/<start>-<end>.json.gz`. Page publication is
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
share the same `max_pages` budget; a one-page budget alternates them durably.

Tail pages are immutable observations under
`public-dvol/<currency>/<resolution>/tail/<start>-<target>-<cursor>.json.gz` and keep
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


The actual complete pinned50 listing also contains SOLUSDT-aggTrades-2021-03-unsort.zip (76,383,247bytes) in its daily directory. Its valid matching-symbol/month class is retained as unpartitioned-unsorted-month with dated_coverage:false and normal SHA/CRC/resume checks. Other unknown ZIPs still block fetch. reclassify_plan/load_plan can promote only newly recognized artifacts in an already validated saved listing, preserving its listing time/totals and an exact raw hash-named snapshot; no full50 network replay is needed. The measured72800ZIP listing totals607245020793bytes; after this classification3408 selected ZIPs total306048977828bytes, including493879701unpartitioned source bytes. These selected totals are capacity inputs, not a claim that downloads already completed.
