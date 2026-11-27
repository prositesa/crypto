# History tools on the USB disk: design (Claude 85437152, 2026-11-27, Revision 1)

Owner: Claude 85437152 (ROUTER-DATA-TOOLS-TAKEOVER-20261127). Read-only design: no code, no commit, no router
change. Decisions it implements (docs/spec/readme-answers.md on origin/main): HISTORY-ALL-SYMBOLS-12M (:2444),
HISTORY-ON-USB-20261127 (:2448), HISTORY-FULL-ON-USB-20261127 (:2460), COIN-M-REMOVED-20261127 (:2436),
FUTURES-ONLY-BUILD-20261127 (:2440), LIQ-PERPETUALS-ONLY-20261127 (:2452), HOT-TAPE-KEPT-20261126 (:2404),
HISTORY-DAILY-FULLSPEED-20261125 (:2340). For ALL-TRADES-ALL-VENUES-20261126 (:2408) and ALL-TRADES-SCOPE-PERPETUALS-
20261126 (:2432) it defines only the history side: the "own verified archive" interface the live prune needs (5) and
reconcile's inventory; the live roll-out itself is a separate design (5.1). Changes against the first version: the
"Revision 1" section at the end.

Path shorthands: `C/` = carrier worktree
`C:/Users/NSDAA/AppData/Local/Temp/claude/5c16bbc29a688ce1/85437152-55c0-479b-ac80-6607b16cd72c/scratchpad/wt-rdc-carrier`
(branch claude/router-data-cleanup-20261127, head 8766287b43); `K/` = `C:/Users/NSDAA/CRYPTO/.cache`.
mirror.py line numbers are those of `K/archive/mirror.py` with CR removed (= the router file, see 0.2). Other line
numbers are carrier lines unless a `K/` path is named.

## 0. What was measured for this design

### 0.1 Code read
`K/archive/mirror.py` (874 lines), `C/scripts/public_market_history.py` (1479), `C/scripts/public_market_reconcile.py`
(1480), `C/deploy/router/venues.py` (3272), `C/deploy/router/start-public-market.sh`, `C/deploy/router/start-recorder.sh`,
`C/deploy/router/autostart-services.sh`, `K/venues/{start,restart}-venues.sh`, `K/recorder/restart-recorder.sh`,
`K/sync-router/manifest.json`, `K/sync-router/public_release_receipts.py`, `C/scripts/sync_state.py` (deploy part,
3252-3410), `C/tests/architecture/test_tripwires.py` (clock allow-list 288-330) and `tests/architecture/rules/sources.py`
(CODE_ROOTS = src, tests, scripts, tools: deploy/router is not scanned),
`K/claude-85437152/usb-history-disk-20261127/copy_archive.py`, the router audit
`K/claude-85437152/router-code-audit-20261127/`, research notes `K/venues/bybit-research.md` and `okx-research.md`,
docs/spec/operations.md (origin/main).

### 0.2 Router, read-only, 2026-11-27 00:16-00:33 UTC and again for Revision 1 (trader@172.31.0.2)
- `df -B1`: `/` and `/data` 983,351,140,352 B, 449.5 GB free; `/history` (/dev/sda) 4,960,386,199,552 B, 30.0 GB used,
  4.68 TB AVAILABLE; inodes on /history 152,621,056 (40,932 used).
- `stat -f /history`: block size 4096, blocks 1,211,031,787, free 1,203,713,645, avail 1,142,662,417. The difference,
  61,051,228 blocks = 250.1 GB, is the ext4 space reserved for root. Every tool runs as uid 1000 (`ps`) and both existing
  floors count f_bavail (public_market_history.py:173-175 through shutil.disk_usage, venues.py:521), so that 250 GB is
  never usable by the tools.
- `/history` mode 0777 trader:trader; `/history/archive` 0755 trader:trader.
- `/history/.trader-history-disk` = `adcca550-41ca-4759-9cad-2a608faec3b5`; `statvfs('/history').f_fsid` =
  `0xec8464ce308f6131`, which equals the ext4 rule (low 8 UUID bytes XOR high 8 bytes, little-endian) computed on the
  laptop for that UUID. So the marker can be bound to the mounted filesystem without root (used in 3.1).
- `st_dev`: /history 2048, / 31, /data 66304.
- Running writers of /data/archive: `venues.py loop` (pid 86), `mirror.py loop` (pid 144, started by start-recorder.sh),
  `public_market_history.py loop --root /data/archive ...` (pid 232 under supervisor pid 164 `start-public-market.sh run
  archive`), `public_market_reconcile.py loop ... --archive-root /data/archive` (pid 237 under pid 165).
- Root lock files of /data/archive: `.lock` holds the STALE pid line `5697` (file dated 2026-10-15; mirror.py never writes
  its pid, mirror.py:841-853), `.loop.lock` empty, `.venues.lock`, `.venues-loop.lock` with pid lines.
- The copy `python -I /history/tools/copy_archive.py` (pid 429) started 22:51:38 UTC; at 00:32:07 it had copied 40,107
  files, 26.6 GiB (6.7 files/s, 4.5 MiB/s, working in `data/futures/um/daily/bookDepth`).
- Router `/data/archive/mirror.py` sha256 `5e604c6382de2ba1f20213342c3a02b9621f55ce387f1041a0ea7aae6129ec7c` = laptop
  `K/archive/mirror.py` with CRLF turned into LF (raw laptop file: `0af13149...`). Router venues.py = `95688068...` (the
  manifest pin).
- DVOL checkpoints hold ABSOLUTE page paths: `dvol-BTC-1.json` last_page `/data/archive/public-dvol/BTC/1/0-1792879934000
  .json.gz`, `dvol-BTC-1-tail.json` last_page `/data/archive/public-dvol/BTC/1/tail/...`.
- Plans: public-history aggTrades plan 3,558 files / 307,140,702,388 B selected (72,950 / 608 GB listed), complete;
  mirror stage1 90,681 rows 63.32 GB (complete 2026-11-26T15:43Z); stage2 314,705 rows 91.5 GB: aggTrades monthly 59.45
  GB (382 files, 30 symbols), open-month daily aggTrades 4.5 GB (750), crash-day aggTrades 13.84 GB (3,015 files, 658
  folders), bookDepth 10.79 GB (24,546), metrics 2.92 GB (286,012, 923 folders); stage2.tsv holds 4,147 aggTrades rows.
  Venue estimates (summaries): Bybit klines 19.76 GB, Kraken klines 10.13, mark 3.05, index 2.32, oi 1.91, OKX candles
  10.48 GB.
- `/data/archive/manifests/kraken-universe.json`: 518 PF_ contracts. Inside the KRAKEN_CRYPTO allow-list (venues.py:243-259)
  449; outside it 25 crypto-category contracts (NFT 7, Real-world assets 5, Stablecoin 5, Interoperability 2, Payment and
  value 2, Social 2, Culture 1, DTF 1) and 44 TradFi ones (xStocks 15, Equities 13, Commodities 6, Forex 5, Pre-IPO 4,
  Indices 1).

### 0.3 Facts from earlier research (cited, not re-measured)
- Bybit `public.bybit.com/trading/<SYM>/<SYM><YYYY-MM-DD>.csv.gz`: 2072 folders, delisted perps present, 72 USDC `...PERP`
  folders, dated and inverse folders too; no checksums; ETag is an MD5 only for single-part uploads (multipart ETags
  `...-N`); Range works (206); header `timestamp,symbol,side,size,price,...` plus a later `RPI` column (seen in only two
  sampled files, 2020-03-25 and 2026-10-14); files appear about 01:10 UTC on D+1; BTCUSDT 2026-10-14 = 62.5 MB
  (`K/venues/bybit-research.md:42-70`). instruments-info `symbolType` mixes TradFi (stock 213, ETF 57, commodity 4,
  forex 3) with crypto (`''`, `innovation`) (bybit-research.md:195-206).
- OKX market-data-history: module 1 = tick trades, 2 = 1m candles, 3 = funding; `instFamilyList=ANY` only for daily;
  named families otherwise (`K/venues/okx-research.md:40-48`); dates of modules 1-3 are UTC+8 days (okx-research.md:26,
  44, 278; venues.py UTC8 :213); allswap trades 312-389 MB/day (:75); data for modules 1-3 on T+2 (:147); every file has
  Content-MD5 and an MD5 ETag (:25, :156-157); old trade files may carry Chinese headers (:286). The all-swap daily
  candle and funding files also hold the coin-margined `-USD-SWAP` rows (15 of 505 instruments, section 2.3). The server
  refuses more than 5 families per call (venues.py:2146-2148, measured in db7782fa0e).
- Sizes given by the coordinator: Binance USD-M whole 1,155 GB (12 months 306 GB); Bybit 12 months about 750 GB
  (USDT 668, USDC 2.5); OKX swaps 12 months 129.5 GB (archive from 2021-10-01, per-family files exist); Kraken 12 months
  7.6 GB (REST executions only). Whole-history sizes of Bybit, OKX, Kraken: still being measured.

## 1. mirror.py into the repo

### 1.1 Path, bytes, history
- Path `deploy/router/mirror.py` (next to venues.py and tape_recorder.py; standalone, stdlib only, `# ruff: noqa: INP001`
  like venues.py:1). Router path `/data/recorder/mirror.py` (all history program files move to /data/recorder, see 3.4).
- Commit 1 imports the router bytes with LF only; its sha256 must be `5e604c63...ec7c` (proves the repo starts from what
  runs). Commit 2: lint/format only (ruff, format, mypy of the pre-gate), no behaviour change. Commit 3+: the changes
  below. `.gitattributes` keeps LF; write with explicit LF on Windows.
- Not brought in: `K/archive/start-mirror.sh` and `tests/test_start_mirror.py` (DEAD, audit_compact.txt:79; nothing calls
  it). After the switch they and `K/archive/` are deleted (NO-ARCHIVES-20261126).

### 1.2 What mirror keeps downloading, what goes
Keeps (Binance USD-M only, unchanged unless stated):
| Dataset | Source row | Note |
|---|---|---|
| monthly 1m klines, every um folder | mirror.py:74 | 'all' filter (see Q2 for dated folders) |
| monthly 1m markPriceKlines | mirror.py:75 | |
| monthly fundingRate | mirror.py:76 | |
| daily 1m klines and markPriceKlines of the current and previous month | mirror.py:85-86, sync 806-813 | dropped once the monthly verifies (drop_daily 310-323) |
| stage 2 daily metrics, every perpetual folder, from 2025-10-01 | stage2_rows 683-684 | tape_recorder.py:20 is only a docstring naming it |
| stage 2 daily bookDepth, 30 symbols, from 2023-01-01 | stage2_rows 682, 666 | selection.book_depth only |

`dest_of` (mirror.py:135-140) accepts a key only when it matches KEY_RE with `um` AND its dataset is one of exactly
these five (klines, markPriceKlines, fundingRate, metrics, bookDepth; klines/markPriceKlines under `1m/`). Every other
key, among them every `aggTrades` key of an old `stage2.tsv` (4,147 rows today) or `stage2.retry`, and every `cm` key,
counts "invalid" and is never fetched, also by a manual `mirror.py fetch 2` (mirror.py:447-448). `drop_daily` runs only
for a verified monthly of klines or markPriceKlines (the datasets mirror owns); it never runs for aggTrades, so it can
never delete public-history's daily zips, `.public-history.ok.json` marks or `.public-history.part(.json)` files that its
`{stem}-[0-3][0-9].zip*` glob would otherwise match (mirror.py:317).

Removed:
| What | Where | Why |
|---|---|---|
| COIN-M monthly klines, markPrice, indexPrice, funding | STAGES mirror.py:78-81 | COIN-M-REMOVED-20261127; 15,531 rows 11.07 GB (audit) |
| COIN-M daily klines, markPrice | mirror.py:87-88 | same |
| `(um\|cm)` in KEY_RE | mirror.py:95 -> `um` only, plus the dataset allow-list above | old cm and aggTrades rows count "invalid" |
| um indexPriceKlines 'dated' row and the 'dated' filter | mirror.py:77, 194 | DEAD: 10 listings "1006 folders, 0 chosen" (audit); dated futures not built |
| top-30 monthly aggTrades and open-month daily aggTrades | stage2_rows 672-681 | trade history has ONE tool (2.2); 798 of these files duplicate public-history (audit) |
| crash-day daily aggTrades of every folder | stage2_rows 685-694, carry-over 780, parts 711-712, CRASH_DAYS 495-499 | same; the whole-history monthly files cover those days; dated-folder crash files are out of scope |
| TOP_N, selection 'top', its validation | 488, 595, 774 | only book_depth stays in use; an old summary's 'top' is ignored, not required |
| first-version summary migration | read_manifest 258-263 | DEAD (ran once 2026-10-15, audit) |
| first-version .ok mark branch | _fetch_one 371-373, read_mark 293 (1-field case) | DEAD (complete scans found no 65-byte marks, audit); a 1-field mark then just causes a safe re-fetch |

Already-downloaded files of removed rows are NOT deleted by mirror (it only deletes dailies after its own verified monthly,
mirror.py:424-425). COIN-M files are deleted by the designed prune (4.2). Existing aggTrades files stay: the Binance trade
tool re-verifies them in place (2.2).

### 1.3 Other mirror changes
- Root from the config file (3.3), default `/history/archive`; the history-disk guard (3.1) before the first write and
  before every file, every mkdir and every delete (drop_daily, manifest/retry/complete writes).
- Free-space floor before each file (mirror has none today; `_fetch_one` writes blindly, mirror.py:364-427): the same rule
  as the other tools, total/10 + 20 GB of the root's filesystem counted on f_bavail (public_market_history.py:172-180,
  venues.py:177-179); below it the file is "deferred", nothing is deleted, the stage is not marked complete.
- Locks `.lock`/`.loop.lock` (mirror.py:841-853) move to the NVMe run directory (3.3); the log goes to stderr (the
  supervisor appends it to `run/mirror.log`) instead of `ROOT/mirror.log` (mirror.py:838).
- Started by the start-public-market.sh supervisor (mode `mirror`, 3.3), no longer by start-recorder.sh (lines 45-62
  deleted). The "fetch 1 when stage1.complete is missing" path stays inside `mirror.py loop`: sync_stage1 already resumes
  an unfinished stage 1 (mirror.py:798-803).
- `mirror.py check`: read-only (parses the config, runs the guard, prints its verdict, exit 0 when code and config are
  sound even if the disk is absent). `--help` exits 0 without touching the disk (today `main` creates ROOT and then reads
  `sys.argv[1]`, mirror.py:837-839).
- Byte cap: `mbit.mirror` = 0 (no cap) by HISTORY-DAILY-FULLSPEED-20261125 ("the existing free public history download
  ... daily at the full available network speed ... preserve endpoint request pacing"); the 15:30 UTC daily schedule
  (mirror.py:91) stays, since it is daily and follows Binance's publication time. The cap stays available as a setting
  and is set only on a measured rise in live gap rows (2.7).

### 1.4 Tests (`tests/unit/scaffold/test_mirror.py`, new)
Port `K/archive/tests/test_mirror.py` and `test_stage2.py` (unittest classes run under pytest; tmp roots under
--basetemp). Drop: first-version summary/mark tests (test_mirror.py:176-190, 277-300, 339-346), top/crash-day/aggTrades
tests (test_stage2.py:198-215 top part, 241-247, 293-309, 447-462 aggTrades swap). Add: no row under data/futures/cm or
any dataset outside the five is ever listed or fetched, including aggTrades rows of an old stage2.tsv and of
stage2.retry (they count "invalid"); drop_daily after a verified monthly of klines deletes only klines dailies and never a
file named `*.public-history.*` or an aggTrades daily in a sibling folder; guard refusals write and delete nothing (each
check of 3.1 failing alone); floor deferral; locks in the run dir; `check` and `--help` touch no disk; drop_daily refuses
when the guard fails.

### 1.5 Manifest entry (new)
`mirror`: src `repo/deploy/router/mirror.py` -> dst `/data/recorder/mirror.py`, mode 0644, test `{python} -I
public_release_receipts.py` (cwd cache/sync-router), after `["/data/recorder/venv/bin/python","-I",
"/data/recorder/mirror.py","--help"]`, restart `["sh","/data/recorder/start-public-market.sh","reload","mirror"]`.

## 2. One trade-history tool per venue

### 2.1 Decision
| Venue | Trade-history tool | Files |
|---|---|---|
| Binance USD-M | public_market_history.py (aggTrades) | `data/futures/um/{monthly,daily}/aggTrades/<SYM>/...zip` (bucket layout) |
| Bybit | venues.py, new dataset `bybit/trades` | `bybit/trades/<SYM>/<SYM><YYYY-MM-DD>.csv.gz` as published |
| OKX | venues.py, new dataset `okx/trades` | `okx/trades/<FAMILY>-SWAP/<listed file name>.zip` as published |
| Kraken | venues.py, new dataset `kraken/trades` | `kraken/trades/<PF_SYM>/<PF_SYM>-trades-<YYYY-MM[-DD]>.csv.gz` (written) |

Why venues.py for Bybit, OKX, Kraken (and not public_market_history.py):
1. venues.py already owns each venue's instrument universe with delisted contracts: Bybit `status=Closed` (venues.py:
   1615-1642), Kraken `?expired=true` (2888-2917) and kept/"gone" OKX instruments (2264-2266), plus the first-candle
   probe that gives each Bybit symbol's first day (1564-1602).
2. It already holds each venue's request rules: Bybit 403 strikes and codes 10006/10018, OKX 50011/50061 and the
   1.5 s listing pace, Kraken 1 request/s with Cloudflare 1015/apiLimitExceeded strikes and `kraken_rps_cap`
   (venues.py:92-108, 162-175, 950-997, 2459-2575). A second tool calling the same hosts would double the rate against one
   limit without coordination and break the strike logic.
3. OKX trades need exactly its archive client: listing API (1822-1842), URL validation (235-239, 1785-1787), MD5 from
   Content-MD5/ETag (1862-1875), zip check (1878-1902), ETag re-check of backfilled files (2029-2087) and per-family
   monthly listing with the measured 5-family limit and families taken from verified candle files (2088-2170).
4. Manifests before download and an fsync'd per-file ledger already give resumability (675-780); one thread per venue
   keeps one venue's backlog from blocking another (3157-3171); the disk reserve guard exists (486-622).
5. public_market_history.py is Binance-only by construction: fixed hosts (public_market_history.py:43), S3 listing
   (346-382), `.CHECKSUM` sha256 (580-589), and the reconcile tool reads its `.public-history.ok.json` marks
   (public_market_reconcile.py:1146-1157). Putting other venues in it would need copies of the universes and pacers (no
   cross-imports between router scripts) and split a venue's history across two tools.

So "one tool per venue" holds: Binance trades only in public_market_history.py (mirror loses every aggTrades row, 1.2);
Bybit/OKX/Kraken trades only in venues.py. Live recorders keep recording live streams (not history files). Not changed:
public_market_recorder.py's `history` mode (REST ratio catch-up) writes the same series files as the live `ratios`
worker in the NVMe tape, so it stays with the tape.

Contract scope for trade history (all four venues), read from the decision text, no question: every listed and delisted
USDT- and USDC-margined PERPETUAL contract of any underlying, crypto or TradFi (HISTORY-FULL-ON-USB-20261127 names only
"coin-margined, dated, spot, margin and options" as not downloaded; TradFi perpetuals are USDT-margined perpetual futures,
kept as built-and-OFF by readme-answers :695-696 and not removed by FUTURES-ONLY-BUILD-20261127). For Kraken the in-scope
type is the PF_ linear perpetual (the project's Kraken analogue in FUTURES-ONLY-BUILD); PI_ inverse and FI_/FF_ dated
contracts are out. BUSD-margined Binance perpetuals are out by the wording ("USDT and USDC"); they are listed in the plan
with that reason. Asset class is recorded per contract (Binance contractType, Bybit symbolType, OKX instFamily/ctType,
Kraken category) so a reader can filter, but never used to exclude.

### 2.2 Binance aggTrades in public_market_history.py
Universe (plan format 2), built once per listing and stored in the plan with its evidence:
1. Folder names from S3 delimiter listings of `data/futures/um/monthly/aggTrades/` and `.../daily/aggTrades/` (common
   prefixes; mirror.py:168-184 shows the pagination). COIN-M (`data/futures/cm`) and spot are never listed.
2. `GET https://fapi.binance.com/fapi/v1/exchangeInfo` (keyless; fapi host added to HOSTS, public_market_history.py:43);
   sha256 and time recorded.
3. Per folder: a name with `_` is a dated contract -> excluded (same rule as mirror.py:683); a name in exchangeInfo is
   included when its contractType is a perpetual type (PERPETUAL and any TradFi perpetual type such as
   TRADIFI_PERPETUAL; every distinct contractType seen is recorded) and `marginAsset`/`quoteAsset` is USDT or USDC; a name
   not in exchangeInfo (delisted) is included only when it ends in USDT or USDC (classified "by name"); BUSD and other
   quotes are excluded with that reason; invalid names (SYMBOL regex, leading `_`) are reported. An unknown contractType
   that is not clearly perpetual or dated is reported in the plan and status (visible, never silently dropped) and
   blocks only its own symbol until the code knows it.
4. Rows: the existing selection per included symbol (a monthly zip when published, dailies only for months without
   one, unpartitioned artifacts kept, public_market_history.py:399-406, 447-452), filtered by the scope (2.6),
   ordered newest month first across all symbols (today `chosen.sort(key=row.key)`, :407) so a narrowed or full disk
   keeps the newest data.

Owner identities (two constants, no rename of the existing one):
- `OWNER = "public-market-history-v1"` stays for every per-file and per-state record whose byte format does not change:
  `.public-history.ok.json` marks (:542, :792), `.public-history.part.json` checkpoints (:618, :640, :733), DVOL state
  (:935, :969-975, :1032, :1136) and status (:1242). So the held marks, the partial downloads `final` keeps (4.2) and the
  DVOL checkpoints stay valid, and reconcile's `HISTORY_OWNER` mark check (public_market_reconcile.py:45, 1151-1155)
  keeps accepting them.
- `PLAN_OWNER = "public-market-history-plan-v2"` only for the plan file (today :410, :459), whose format changes (no
  pinned 50-symbol inventory sha, universe evidence added). A v1 plan found at start is replaced by a fresh v2 listing
  (its rows are a subset). Reconcile reads plans of PLAN_OWNER (5).

Changes needed for scale and the new root:
- `inventory()` (exactly 50 symbols, :154-164), `--inventory` and `--initial-plan` go; the seed
  `/data/recorder/aggTrades-seed-plan.json` and manifest entry `public_aggtrades_seed` are retired by deploy (6.3).
- Capacity: the whole-plan checks in `cycle` (:1355-1363) and `dvol_batch` (:1315-1322) become report-only (status shows
  needed, free, floor and the shortfall); they never raise. The per-chunk check in `copy` (:776) is what stops: it raises
  a distinct FloorReached, the pass ends with status `deferred-floor`, nothing is deleted, and the loop retries after its
  wait. Because rows run newest month first, a disk that cannot hold the whole plan holds its newest months.
- Per-file isolation: a refusal that belongs to one file is recorded and that row is skipped, the pass continues: a
  missing or malformed `.CHECKSUM` (`expected_sha` :580-589), a held file that no longer matches a fresh `.CHECKSUM`
  (`verify` :801-808, for example a same-size re-publication; the held bytes are kept as they are), a size change of a held
  file (`remaining_bytes` :675-676), a preserved-partial refusal (`resume` :630-668), an HTTP 4xx other than 429 for that
  file, an unresolved ZIP (blocks only its own symbol, today any one blocks all :468-472). Each goes to
  `state/aggTrades-refused.json` (key, reason, first and last seen, count) and status.json; refused rows are retried every
  pass; `aggTrades-complete.json` is written only when no row is refused, so "complete" stays honest (nothing silently
  excluded). Pass-wide stops: FloorReached, PausedError, and transport errors or 5xx/429 that outlast the bounded retries
  (:222-261), which mean an outage, not a bad file.
- `mirror_lease` (:1277-1285, used :1292) is removed: after 1.2 mirror and this tool write disjoint datasets, so the
  shared `root/.lock` is no longer needed and history no longer pauses during mirror's nightly sync.
- The worker lock moves from `state/history.lock` on the disk (:1429) to the NVMe run dir (3.3), taken before the guard,
  so a worker waiting for the disk can still be reloaded. `mkdir(root)/mkdir(state)` (:1427-1428) run only after the guard.
- DVOL `last_page` is stored relative to the root; a legacy absolute value is re-based by taking the part from
  `public-dvol/` on. Without this, `check_state` refuses "DVOL checkpoint page escaped archive" (:987-994) after the move
  and, because `cycle` runs DVOL before the ZIPs (:1364), the whole Binance download stops (measured paths in 0.2).
- Re-listing: daily for symbols TRADING in exchangeInfo plus the folder discovery; delisted symbols' listings are
  reused and refreshed monthly (today the full plan is rebuilt 24 h after completion, :1266-1273; for about 1,000
  folders a full re-list costs thousands of requests at 1/s).
- Daily duplicates: today dailies are kept forever after their monthly arrives (PUBLIC-HISTORY.md, "Already stored
  dailies are kept"). For the whole universe that is about one month in twelve of duplicate bytes (about 25 GB per month
  at 306 GB/year). Proposed prune (Q3): delete a daily zip and its mark only after the monthly zip of the same symbol-month
  holds a sealed `.public-history.ok.json` mark, under the guard; reconcile then uses the monthly (it already falls back,
  public_market_reconcile.py:1137).

Verification (unchanged, already strict): official `.CHECKSUM` sha256 naming the exact zip (:580-589), size,
Content-Length, Content-Range, ETag and If-Match (:592-606, 745-757), full ZIP CRC read before publication (:565-577),
link-not-replace publication (:719), stat-bound marks (:786-812). After the move every held file fails `unchanged()`
(the mark binds st_dev/st_ino/ctime, :505-507, 536-551), so each is re-hashed and checked against a fresh `.CHECKSUM`
once (one GET per file at 1/s, about 4,000 files: about 1 h of requests plus about 360 GB read from the USB); a mismatch
is a per-file refusal, never a stop. Marks are written only by this tool.

Resumability (unchanged): durable plan with rows digest, per-file marks, byte-range resume of partials with a durable
prefix digest (:609-668), complete marker per plan.

Rate and bandwidth: one caller, one request per second, Retry-After and bounded retries (:222-261); no byte cap
(HISTORY-DAILY-FULLSPEED-20261125), cap available as a config value (2.7). Each 1 MiB chunk costs a data fsync plus a
checkpoint publication (:769-782); on the USB HDD measure MB/s in the first hour; if fsync bound, checkpoint every 16 MiB
(the resume code already tolerates bytes beyond the durable offset, :660-667) - only after that measurement.

### 2.3 Bybit trades in venues.py
- Universe: bybit_universe (venues.py:1605-1675) widened for the trades plan from `quoteCoin == USDT` (:1619-1624) and the
  USDT-only regex (:225) to `contractType == LinearPerpetual` with settleCoin USDT or USDC (symbols `[A-Z0-9]{1,40}`,
  refusals logged), every symbolType (crypto and TradFi, 2.1); each entry records its settle coin and symbolType. Category
  `linear` only, so inverse (coin-margined) never appears; LinearFutures (dated) are excluded by contractType; spot is never
  asked. The existing klines/funding/OI plans keep their USDT scope ("other history unchanged", HISTORY-ALL-SYMBOLS-12M).
- Plan: one row per symbol-day from `max(first, 2020-03-25)` (BYBIT_EARLIEST :221, the trading archive's first USDT day)
  to min(delisting, yesterday), filtered by scope. `first` comes only from bybit_probe (:1564-1602; its own fallback
  already clamps to BYBIT_EARLIEST); there is NO launchTime fallback, because old contracts carry the 2018-01-01
  placeholder (:223) that would plan about 800 days of 404s. A symbol whose probe returned None is not planned this pass
  (as bybit_plans does, :1683-1684) and is asked again next pass. Key `bybit/trades/<SYM>/<SYM><day>.csv.gz`, url
  `https://public.bybit.com/trading/<SYM>/<SYM><day>.csv.gz` (no listing needed; listing pages have no sizes, research).
- Order: the trades dataset runs last in every Bybit pass (after klines, funding, OI, so those stay current within the
  20 h pass budget, :176); its rows run newest day first across all symbols (not "delisted first", which stays only for
  the existing small datasets, :1677-1680).
- Download: the archive path of venues (transport + sink, download/archive_unit, :1905-2001) generalised with its own
  pacer `bybit-files` (start 2 files/s like OKX files, :168; raised only after a clean measured day), separate from the
  api.bybit.com pacer. Verify: body length = Content-Length; when the ETag is a plain 32-hex MD5, MD5 must match
  (md5_wanted :1862-1875 already ignores `...-N` ETags); full gzip decode; header is one of the forms found by the per-year
  header census (8; today two forms from two samples); first and last data line parse (timestamp seconds with fraction).
  Then a ledger row (bytes, md5, etag, last_modified). A file with an unknown header form or a parse failure is a
  per-file refusal: recorded in `bybit-trades.refused.jsonl` and the pass counts, skipped, retried monthly, never blocking
  other files.
- 404: recorded as `absent` in a separate `bybit-trades.absent.jsonl` (Ledger.compact drops rows without a file,
  :764-770) and counted as a good result (otherwise "missing" keeps the venue never complete, :1353, :1987-1989); absent
  days younger than 10 days are asked again each pass, older ones once a month.
- Re-publication: none observed; measure Last-Modified of a sample of old files in the first run; add an ETag re-check
  like okx_recheck only if old files show new versions.
- Large files: restart from zero today (`part.open("wb")`, :1916). Add HTTP Range resume for files above 256 MiB (Range
  works on public.bybit.com, research) after measuring the largest daily file of the plan.

### 2.4 OKX trades in venues.py
- Families: per month, from that month's verified allswap candle files (okx_families :2088-2108), with the family regex
  widened from `-USDT` (:234) to `-USDT` and `-USDC` (any underlying, X-Perps included); coin-margined `-USD-SWAP` families
  never match, so their trade files are never listed or downloaded (the allswap daily trades file is NOT used because it
  contains coin-margined swaps). okx_universe (:2229-2273) also takes settleCcy USDC (:2243-2248) for the live set.
- Listing: module 1, dateAggrType monthly, at most 5 families per call (:2142-2155), begin = end = month start in UTC+8,
  months from 2021-10 (trade archive start) filtered by scope; complete months only (the open month arrives on T+2 after
  month end, okx-research.md:147; live recording covers it). URL regex (:235-239) gains `trades`; the listed file name
  regex comes from the measured listing (the first run prints it before any download).
- Months are UTC+8 months (okx-research.md:26, 44, 278): the file of month M covers M-01 00:00 UTC+8 = the last day of
  M-1 16:00 UTC up to the last day of M 16:00 UTC. So UTC 16:00-24:00 of each month's last day lies in the NEXT month's
  file; scope and the live-prune interface (5) use that mapping.
- Order: trades last in every OKX pass, newest month first across families.
- Verify: Content-MD5 or MD5 ETag (:1862-1875), one zip member read to the end (CRC), first and last line column count
  and numeric time column via an ArchiveDs whose accepted column layouts come from the per-year header census (8; old
  files may have Chinese headers: check the column count and the time column, not header words). An unknown layout is a
  per-file refusal (recorded, skipped, retried monthly).
- Re-publication: okx_recheck (:2029-2087) covers trades too (HEAD of every kept trades file every 30 days; about 300
  families x 62 months = 18,600 HEADs at 2/s = about 2.6 h a month).
- Pace: listing 1 call per 1.5 s (:167), files one at a time 0.5 s apart (:168). Large monthly files (BTC-USDT can be
  several GB): Range resume as for Bybit, after measuring whether the OKX CDN honours Range.
- Recorded exception to COIN-M-REMOVED-20261127 (default, Q4 confirms): the existing OKX all-swap daily candle and
  funding files that venues keeps (and reads to find families) contain the coin-margined rows (15 of 505 instruments);
  OKX publishes no all-swap file without them. They are kept whole as downloaded for their USDT/USDC content; no
  coin-margined file is ever downloaded on its own and readers drop those rows.

### 2.5 Kraken trades in venues.py
- Universe: kraken_universe (:2875-2977): every PF_ `flexible_futures` contract, live and expired, of ANY category (518
  today, 0.2). The KRAKEN_CRYPTO allow-list (:243-259) keeps limiting only klines_1m and the other existing datasets; the
  trades plan does not use it (it would drop 25 crypto-category and 44 TradFi contracts, 0.2). PI_ (inverse) and FI_/FF_
  (dated) never match KRAKEN_SYMBOL_RE (:242).
- Source: the public market-history executions endpoint the size probe used (futures.kraken.com, history v3
  `/market/<symbol>/executions`, paging by continuation token); its exact parameters and answer shape are taken from that
  probe and pinned in a new `kraken_shape_ok` shape before code depends on them.
- Units: like the other Kraken datasets, one gzip CSV per complete month and per day of the current month, days sealed
  into the month (plan_units :1142-1178), delisted symbols cut at their cut (:2838). A trades reader replaces read_unit's
  strictly-increasing check (:1199-1207: several executions share a millisecond): timestamps non-decreasing, execution
  id unique within the unit, every page continued until the token ends inside [start, end). Each row keeps the execution
  type field as given (so liquidation, assignment, termination and block prints stay distinguishable).
- Pace: the existing Kraken pacer, 1 request/s, strikes and `kraken_rps_cap` (:169-175, :2493-2575); trades run last in
  the Kraken pass, newest month first, so the small datasets stay current.

### 2.6 Scope per venue (a setting the coordinator can narrow)
`/data/recorder/history.json` (3.3) holds `trades.<venue>.from` = `"earliest"` or `"YYYY-MM"` (first month kept; for OKX
a UTC+8 month). Each tool reads only its own section at the start of every pass (no restart needed). Narrowing never
deletes files already held; it only stops planning older months.

Budget (counted on what the tools can actually use): 4,960.4 GB total, minus 250.1 GB ext4 root reserve (0.2; uid 1000
cannot use it), minus the floor total/10 + 20 GB = 516.0 GB: 4,194 GB usable from an empty disk (Q1 offers removing the
reserve, +250 GB, and a smaller floor for this history-only disk). Known so far: Binance whole <= 1,155 GB (307 GB of it
already held), Bybit 12 m ~750, OKX 12 m 129.5, Kraken 12 m 7.6, non-trade history ~95 GB after COIN-M removal plus ~50 GB
venue non-trade data. Growth at the 12-month rates is about 1.2 TB per year.

Default at the switch (fits without guessing): Binance `earliest`; Bybit, OKX, Kraken `2025-12` (12 months): about 2.2 TB,
leaving about 2.0 TB (about 1.7 years of growth). When the running whole-history measurement gives the totals, the
coordinator widens to `earliest` if the sum plus one year of growth fits 4,194 GB, else asks the user
(HISTORY-FULL-ON-USB). Whole-plan estimates are reported, never refusals (2.2); the per-file floor in every tool is the
shared backstop and, with newest-first order in every tool, keeps the newest data when the disk fills; no tool deletes to
make room.

### 2.7 Bandwidth and disk
Line 300 Mbit/s (mirror.py:3). Backfill request pacing dominates: Bybit roughly 580 k daily files at 2/s is about 3-4
days, Binance about 45 k files x 2 requests at 1/s about 1 day, OKX about 2.6 h of files. History has no byte cap
(HISTORY-DAILY-FULLSPEED); `mbit.<tool>` in history.json is available as a setting. During the first backfill day the
coordinator watches the live recorders' gap rows; only a measured rise in live gaps justifies setting a cap. All three
tools write one HDD; measure MB/s and fsync latency in the first hour.

## 3. The /history root

### 3.1 The guard (one function, copied into each standalone tool)
Before ANY write or delete under the root (file, mkdir, manifest, ledger, mark, compact, unlink), and again before each
new file; reconcile runs the read-only part before reading the root:
1. config `root` resolves inside config `disk.mount` (`/history`) with no symlink on the way;
2. `<mount>/.trader-history-disk` is a regular file holding one UUID equal to config `disk.uuid`;
3. `statvfs(mount).f_fsid` equals the ext4 fsid of that UUID (measured equal, 0.2), so a copied marker on another
   filesystem fails; a statvfs that raises is a failure (venues' ReserveGuard, which today lets writing go on when
   statvfs fails, venues.py:505, 520-534, refuses instead);
4. `statvfs(mount)` total > `disk.min_bytes` (1e12; the 128 MB flash fallback can never pass);
5. `st_dev(mount)` differs from `st_dev` of each `disk.separate_from` path (`/`, `/data`), and `st_dev(root) == st_dev(mount)`;
6. mount and root are owned by the running uid and are not group- or world-writable (today /history is 0777, 0.2;
   `history_move.py init` sets it to 0755, 4.2);
7. for the data tools only (mirror, venues, public-history, reconcile), the root is initialised:
   `<root>/manifests/move/receipt.json` exists with status `complete`, root and disk uuid equal to the config. Only
   `history_move.py final` (or `init` for an empty source) writes it. Until then the new tools are installed but inert.
The function reads no clock. Any failure: no write, no delete, no mkdir; the caller logs one line when the verdict changes
(ok -> waiting with the failing check, waiting -> ok), not periodically; the tool waits (public-history and mirror re-check
every 5 min, venues every SYNC_RETRY_S, reconcile every poll) instead of exiting, so the supervisor does not restart it every
30 s (start-public-market.sh:225-256). A write that fails with OSError mid-run (disk pulled) is handled by the existing
per-file failure paths and the guard blocks the next file. Deletion helpers (mirror drop_daily 310-323, venues
drop_dailies 1247-1257, drop_sealed_dailies 1357-1373, Ledger.compact 764-770, the proposed daily prune) call the guard
immediately before unlinking, and compact never writes a ledger that drops rows while the guard fails.
A test asserts the guard function is AST-identical in every copy (6.2), so the copies move together. Because it reads no
clock, its copies in scripts/ (public_market_history.py, public_market_reconcile.py) add no host-clock read for the
architecture scan (test_tripwires.py:288-330).

### 3.2 What stays on the NVMe
Program files and config in `/data/recorder`; process locks and logs in the existing private run dir
`/data/recorder/public-market-run` (start-public-market.sh:14, 28-30). No history data. Recorded interpretation of
HISTORY-ON-USB-20261127 ("without ... writing to the NVMe ... when it is absent"): that sentence protects against history
landing on the NVMe or flash; while the disk is absent the tools write no history anywhere, and the only NVMe writes are
the supervisor's existing lock files and one log line per verdict change (3.1), both program state in the run dir.

### 3.3 Config and supervisor
- `deploy/router/history.json` -> `/data/recorder/history.json` (schema 1): `root` `/history/archive`; `disk` {mount
  `/history`, marker `.trader-history-disk`, uuid `adcca550-...b5`, min_bytes 1e12, separate_from [`/`, `/data`]};
  `floor` {share 0.10, extra_bytes 2e10}; `trades` {binance, bybit, okx, kraken: from}; `venues` {bybit, okx,
  kraken: enabled} (replaces `venues.enabled`, venues.py:192-200); `mbit` {archive 0, venues 0, mirror 0}.
- start-public-market.sh supervises every history worker: modes `mirror` (`mirror.py loop --config C --run-dir R`),
  `venues` (`venues.py loop --config C --run-dir R`), `archive` (`public_market_history.py loop --config C --run-dir R`),
  `reconcile` (args change, section 5). start-venues.sh, restart-venues.sh, venues.enabled and the mirror block of
  start-recorder.sh are retired. The supervisor also restarts a crashed mirror or venues loop, which nothing does today.
- New `reload MODE`: a running supervisor keeps its old script text in memory (the file is replaced by a new inode,
  sync_state.py:3312-3316), so an argv change never reaches it, and today `restart archive` would then refuse because the
  worker argv no longer equals the new expected argv (start-public-market.sh:62-65, 128-136). `reload` checks the
  launcher-lock holder exactly as restart_worker checks the parent (uid, cmdline `/bin/sh SELF run MODE`, own session,
  :128-135), sends SIGTERM through a pidfd (its stop_group TERMs the worker group, :192-199), waits up to 60 s (no kill),
  starts `setsid ... run MODE` and waits up to 10 s for the new launcher lock holder. With no supervisor running it just
  starts one. `restart liquidations` stays.
- The image entrypoint still runs `/data/archive/start-venues.sh` (autostart-services.sh:11); after that file is retired
  the entrypoint prints "service unavailable" and continues (:13-14), the outcome tests already expect in test3
  (tests/support/autostart_boot_trial.py:33-34). Changing the image line waits for the next image build (user's act).
- start-public-market.sh is never installed without the tool versions it starts: it lands only in the switch deploy
  (Deploy B, 4.3), as its first row.

### 3.4 Every hard-coded /data/archive today and its new value
| Where | Today | New |
|---|---|---|
| mirror.py:63 (+ docstring :40) | ROOT default /data/archive | config root /history/archive |
| mirror.py:838, 841, 847, 849 | log and locks under ROOT | stderr; locks in run dir |
| start-recorder.sh:45-62 | starts /data/archive/mirror.py fetch 1 and loop | deleted (supervisor mode mirror) |
| start-public-market.sh:59-60 | resource `archive/manifests/public-history/history.lock` | `$RUN/archive.worker.lock` |
| start-public-market.sh:62-65 | expected argv `--root data/archive --inventory ... --initial-plan ...` | `loop --config $CONFIG --run-dir $RUN` |
| start-public-market.sh:207 | reconcile `--archive-root "$DATA/archive"` | `--config $CONFIG` (root from config) |
| start-public-market.sh:214-215 | archive `--root "$DATA/archive" --inventory --initial-plan` | as row above |
| public_market_history.py:1454 | `--root` default /data/archive | `--config` (root from config) |
| public_market_history.py:1280, 1413, 1429 | root/.lock, state, state/history.lock | no lease; state under root after guard; lock in run dir |
| public_market_history.py:1096, 987-994 | absolute DVOL last_page | relative, legacy re-based |
| public_market_reconcile.py:1408, 1141, 1462 | plan and archive under --archive-root | root from config, plan format 2 |
| venues.py:157 (+ :73-90) | VENUES_ROOT default /data/archive | config root |
| venues.py:198, 614, 3221, 3227, 3242, 3245 | venues.enabled, venues-gaps.jsonl, venues.log, locks under ROOT | config `venues`; gaps under root (guarded); log stderr; locks in run dir |
| K/venues/start-venues.sh:13, restart-venues.sh:23, 191 | ROOT default /data/archive | retired by deploy |
| manifest restart_venues, start_venues, venues_enabled, public_aggtrades_seed | dst /data/archive/..., /data/recorder/aggTrades-seed-plan.json | retire rows (6.3) |
| manifest venues | dst /data/archive/venues.py, after pins that path, restart restart-venues.sh | dst /data/recorder/venues.py, new sha pin, `reload venues`; the old path retired (6.3) |
| autostart-services.sh:11, AUTOSTART.md:34, test_router_autostart_image.py:233 | /data/archive/start-venues.sh | unchanged until the next image (3.3) |
| PUBLIC-HISTORY.md:20-22, 107, 129 | /data/archive commands and paths | /history/archive, config |
| docs/spec/operations.md:39, AGENTS.md "What is on the router" (trader-vps bullet) | /data/archive with mirror.py, venues.py and their scripts | /history/archive, programs in /data/recorder, run dir (shared files: HANDOFF notice first) |
| copy_archive.py:12 | SRC /data/archive | superseded by history_move.py; /history/tools/copy_archive.py retired by deploy (6.3) |
| scripts/linux_gate.py:461 | /data/archive in ROUTER_PROTECTED | no change needed (any-of check, /data/tape etc. remain); optional: add /history |

## 4. Switch-over from /data/archive to /history/archive

### 4.1 Facts that shape it
- copy_archive.py copies `data, bybit, okx, kraken, public-dvol, manifests`, skips `data/futures/cm` (:14-15), skips a file
  with equal size and integer mtime (:51-55), copies to a temp name, fsyncs each file, renames (:56-61); it never hashes and
  never deletes; root files (logs, launchers, venues.enabled) are not copied. Measured pace 6.7 files/s (0.2); the
  archive holds roughly 1.0-1.1 M files (estimate from the manifests: about 405 k mirror zips plus their marks, about
  230 k venue units, ledgers, marks), so the bulk copy takes on the order of 2 days at this pace.
- Writers keep changing /data/archive during the bulk copy: new files, re-published files, temp files, and deletions
  (mirror drop_daily, venues drop_dailies/compact). So a final copy with writers stopped and a hash verification are needed.
- Copied public-history marks no longer match (stat-bound): re-verify, never rewrite (2.2). Mirror marks (sha + LastModified,
  mirror.py:304-307) and venue ledgers (key/bytes/sha256 or md5, venues.py:1228-1244, 1945-1953) survive a copy.
- The deploy test refuses when any path outside `docs/` changed between the qualified head and main HEAD
  (public_release_receipts.py:79-80), and main moves daily. So a qualification is only good for a deploy made right after
  it; no step may depend on a deploy that happens days after its qualification. `sync_state.py deploy --dry-run` runs the
  same test and plan without changing anything (sync_state.py:3385-3386).
- All deploy entries of these files share one test, so a refused test deploys nothing (sync_state.py:3286-3309); a failed
  `after` check stops at that row with earlier rows installed (:3397-3408).
- sync_state deploy can install and roll back a file but cannot remove one (:3312-3322).

### 4.2 The tool: deploy/router/history_move.py (standalone, stdlib, replaces copy_archive.py)
Fixed SRC `/data/archive`, DST from config root; the guard (3.1, items 1-6) before every command; NVMe log in the run dir.
It never removes a program or launcher file (those are retired by deploy, 6.3); it deletes only verified data copies,
copied logs, free lock files and empty folders, in `final` and `prune-nvme` below.
- `init`: sets the mount to 0755 when it is owned by the running uid (refuses otherwise), creates `<root>/manifests/move`.
  With an empty or absent SRC it writes a complete empty receipt (fresh disk).
- `copy`: resumes what copy_archive.py did (same parts, same cm skip, same equal size+mtime rule). Per-file fsync is the
  suspected limit of the measured 6.7 files/s: measure one folder with per-file fsync against one syncfs per 1,000 files or
  1 GB before choosing (no change without that measurement).
- `verify`: for every regular source file of those parts: destination exists, same size, and a digest check: (a) Binance zip
  with a mirror `.ok` mark or `.public-history.ok.json` -> sha256(dst) equals the recorded official sha256; (b) a venue unit
  or OKX file with a ledger row -> sha256 or md5 of dst equals the ledger; (c) anything else -> sha256(src) == sha256(dst).
  Appends one row per file to `<dst>/manifests/move/verify.jsonl` (path, sizes, mtime_ns both sides, method, digest) and
  fsyncs every 1,000 rows or 30 s (a crash loses at most the unsynced tail, which is verified again), so it resumes without
  a million fsyncs on the HDD; writes `verify-receipt.json` (counts, bytes, mismatches, missing, ledger sha256).
- `stop-old`: runs only after Deploy B reported every row deployed (4.3). Stops the two old writers that no deploy restart
  replaces, by their held locks: the mirror loop (`/data/archive/.loop.lock`, exact cmdline
  `/data/recorder/venv/bin/python -I /data/archive/mirror.py loop`) and the venues loop (`.venues-loop.lock`, `.venues.lock`,
  cmdline `... /data/archive/venues.py loop`). Holders come from /proc fd links and exact cmdline, SIGTERM, wait up to 60 s,
  refuse and stop nothing on any mismatch (restart-venues.sh:82-125). The pid-line rule of restart-venues.sh applies to the
  venues locks only: mirror never writes its pid and `.lock` holds the stale `5697` (0.2), so for mirror's locks the pid
  line is ignored. While `/data/archive/.lock` is held (mirror's nightly sync, around 15:30 UTC) stop-old refuses and
  says to retry after the sync, so it never interrupts a sync. Deletes nothing.
- `final`: requires that no process holds any of the four root locks of /data/archive or the old
  `manifests/public-history/history.lock`, and that no old-argv archive or reconcile worker runs; copies again; deletes
  destination-only temp artifacts (`*.part`, `*.tmp`, `.copy-tmp-*`, `.history-*` temp files) that do not exist at the
  source, keeps `*.public-history.part` with its `.json` (the new worker resumes them, public_market_history.py:630-668,
  OWNER unchanged 2.2), verifies the new and changed files, and re-stats every earlier verified file on both sides (size and
  mtime_ns unchanged). A destination file whose source was deleted after its verification is deleted only when it is a
  daily file covered by a verified monthly of the same series (mirror.py:310-323, venues.py:1247-1257 rules); any other
  destination-only file is listed and kept. Receipt status `complete` only with zero missing and zero mismatches; writing
  `<root>/manifests/move/receipt.json` with that status is what activates the new tools (3.1 item 7).
- `prune-nvme --receipt <path>`: refuses unless the receipt is complete; every listed source file still has its verified
  size and mtime_ns; every moved aggTrades zip of the public-history plan carries a new sealed mark written after the
  receipt (its owner read every byte against the official sha256); mirror and venues each finished one pass on
  /history/archive after the receipt with no refusal of a held file (their run-dir logs; their moved files were already
  checked by `verify` against their own recorded digests). This takes about one day (mirror's 15:30 sync, the public-
  history re-seal of about 4,000 files), not the whole backlog: `<venue>.complete` is written only once (venues.py:3149) and
  `aggTrades-complete.json` waits for the whole plan, so neither is used. Then it deletes only the verified source files and
  empty folders, then `/data/archive/data/futures/cm` (COIN-M-REMOVED: "deleted once the downloaders stop fetching it"),
  copies `mirror.log`, `mirror.out`, `venues.log`, `venues.out` and `/history/copy-archive.log` to
  `/history/archive/logs/` (sha256 compared) and deletes the originals, deletes the four root lock files
  (`.lock`, `.loop.lock`, `.venues.lock`, `.venues-loop.lock`) when a non-blocking flock on each succeeds (no holder),
  removes `/data/archive` if empty, and writes `prune-receipt.json`. Anything not verified and not listed above is kept
  and reported.

### 4.3 Order
1. Now: the bulk copy keeps running; old writers keep running on /data/archive.
2. PR-R (shared infrastructure, HANDOFF notice first): `sync_state.py deploy` learns retire entries (6.3) with tests.
3. PR1 (history_move.py, history.json, their tests and manifest rows): qualified, merged, deployed at once (Deploy A:
   `--only history_config history_move`, both new files, restart null; no running process changes).
4. Stop copy_archive.py (pid 429, resumable), `history_move.py init`, `copy`, then `verify` while the old writers still run.
5. PR2 (mirror, public-history, reconcile, venues, start-public-market.sh, start-recorder.sh, history.json if changed,
   retire rows): qualified and merged when `verify` is near its end, outside 15:00-17:00 UTC.
6. Deploy B right after PR2's qualification: first `sync_state.py deploy --dry-run`, which must plan exactly the Deploy B
   rows with no refusal; then the real deploy. Each `reload` replaces the old archive and reconcile supervisors and starts
   new mirror and venues supervisors; all new tools wait inert (3.1 item 7). A refused deploy changes nothing (old writers
   still run): requalify on the new main and repeat 6.
7. `history_move.py stop-old` (old mirror loop, old venues loop), then `history_move.py final` -> receipt complete; the new
   tools start writing within their poll interval.
8. Observe about one day: each tool completes a pass with no refusal; public-history re-seals the copied zips; mirror's
   15:30 sync completes; reconcile publishes; /data/archive unchanged (the receipt's stats).
9. `history_move.py prune-nvme --receipt ...` (the user's decision already orders copy, verify, then delete; no new ask).
10. AGENTS.md "What is on the router" and docs/spec/operations.md updated (shared files, HANDOFF notice first); K/ leftovers
    deleted (6.1).
11. With the measured whole-history totals: widen or keep the scope (2.6), ask the user if it does not fit.

Transitional (until step 7): the old mirror may verify the November monthly aggTrades of its top 30 (around 1-2 December)
and its drop_daily then deletes public-history's November dailies and marks on /data/archive (today's behaviour). This only
causes re-verification work: `final` applies the covered-daily rule to their destination copies and public-history
re-selects or re-downloads; nothing is lost because the monthly holds the same rows.

### 4.4 If something fails
- Deploy B refused (main moved, a test refused): nothing on the router changed; the old writers still run; requalify.
- Deploy B stopped at a row (failed `after` check, rolled back): stop-old is not run; fix forward or revert PR2 and deploy
  the reverted main within the hour (the official path; old launcher contents come back from their manifest sources).
- After Deploy B, before `final`: the new tools are inert, the old mirror and venues may still run; a reboot starts only the
  new supervisors (inert) and no old writer (start-recorder.sh has no mirror block, start-venues.sh is retired), so history
  pauses until `final`; no data is at risk.
- `final` cannot reach complete: the new tools stay inert; fix history_move (a new PR) or revert PR2; /data/archive is intact.
- After `final`: the NVMe copy stays untouched until step 9, so a failed new tool is reverted by deploying a reverted main
  without data loss. A deploy restart failure leaves the file installed and reports "deployed, restart failed"
  (:3360-3363); deploy stops at the first failure (:3397-3408).

## 5. The reconcile tool against the new root
- argv: `--config` (root from config, start-public-market.sh:207); outputs stay in `/data/tape/public-market` (the
  scheduler lives in `output_root/reconciliation`, public_market_reconcile.py:951-959).
- Never writes the USB: today, for a source without a sealed mark, `source_sha` (:348-376) re-hashes it after
  `verification_barrier` (:114-122), which runs public_market_history.py:510-530 and creates and touches a temporary file
  IN the archive folder. After the move every mark is unsealed, so that would write into public-history's folders. New
  rule: reconcile uses a source only when it carries a sealed public-history mark (owner HISTORY_OWNER, unchanged) or its
  own sealed source mark in output_root; otherwise the job is RETRY "awaiting owner verification". It never hashes a history
  file itself and creates no file under the root. The guard's read-only checks (3.1) run before any read of the root.
- Standalone: today it loads the adjacent public_market_history.py at run time (history_helpers :102-111, used by
  verification_barrier :114-122 and loop_cli :1402-1454). It gets its own `read_json`, `utc_ms` (one approved host-clock
  read) and STOP/wait on `STOP.wait(seconds)` (an event wait, not a sleep, so no monotonic read), drops
  verification_barrier, and adds a plan reader: owner PLAN_OWNER, rows digest and totals checked, rows filtered to the
  live inventory's symbols (today dated_archive refuses symbols outside the pinned 50, :903-904; with an all-symbol plan it
  must filter, not refuse). tests/architecture/test_tripwires.py public_clocks gains
  `"scripts/public_market_reconcile.py": {"utc_ms": "time.time_ns reads the host clock"}` (shared test file: HANDOFF
  notice first); without it the architecture leg goes RED.
- Inventory: any non-empty list of unique valid symbols from `market-symbols.json` (not exactly 50, SYMBOL_COUNT :55);
  `--max-jobs` default = number of symbols. The manifest `market_symbols` after-check (exactly 50 `[A-Z0-9]+USDT`) stays
  until the inventory file itself is widened by the live roll-out (5.1), and changes in that same commit.
- Disk absent or root not initialised: guard checks fail -> it prints `WAITING_HISTORY_DISK` and publishes no verdict, so
  no day is recorded as lacking an archive and no live file becomes prunable.
- After the move the sqlite file cache is keyed by path (:1046-1072), so archives are decoded once again (only months
  that overlap live data, small today).
- Night window 21-03 UTC unchanged (:57-58).
- Restart: manifest restart `reload reconcile` (today null, so a deployed reconcile change only took effect at reboot).
- Interface for the live prune rule (ALL-TRADES): a UTC symbol-day has "its own verified archive" when EVERY archive file
  covering that day is verified: Binance - the covering zip has a sealed `.public-history.ok.json`; Bybit - the day file
  has a ledger row; OKX - the UTC+8 month file of that day has a ledger row, and for the last UTC day of a month also the
  next month's file (16:00-24:00 UTC lies there, 2.4); Kraken - the covering unit has a ledger row AND the REST source is
  measured to carry every trade type and field of the live WebSocket rows (tape_recorder.py:32-39 keeps liquidation,
  assignment, termination, block; measurement in 8); until that measurement passes, no live Kraken trade file is pruned on
  the strength of a REST file. With the disk absent nothing is verified, so nothing live is pruned.

### 5.1 Not in this design: the ALL-TRADES live roll-out
Live trade recording of every listed USDT/USDC perpetual on Binance USD-M, Bybit, OKX and Kraken (step 1 one measured day
per venue, then roll-out; storage governor and NVMe free-space floor; stop and ask when the floor comes near) stays on the
NVMe and is a separate design by the same owner. This design only fixes what it may rely on: the interface above, the
reconcile inventory rule, and that history never writes the NVMe.

## 6. Files, tests, manifest, deploy order

### 6.1 Files
Repo, one writer (Claude), three PRs on top of claude/router-data-cleanup-20261127:
- PR-R: scripts/sync_state.py (retire entries, 6.3) and its tests (shared infrastructure: HANDOFF notice first). Fallback if
  it is not accepted: deploy stub contents for start_venues (exit 0 with "retired") and restart_venues (exit 2), and list
  the unmanaged leftovers in prune-receipt.json instead of removing them (then /data/archive is not removed).
- PR1: NEW deploy/router/history_move.py, deploy/router/history.json, tests (test_history_move.py, guard tests for
  history_move).
- PR2: NEW deploy/router/mirror.py; CHANGED scripts/public_market_history.py, scripts/public_market_reconcile.py,
  deploy/router/venues.py, deploy/router/start-public-market.sh, deploy/router/start-recorder.sh,
  deploy/router/PUBLIC-HISTORY.md, tests/architecture/test_tripwires.py (one allow-list row, HANDOFF notice first), their
  tests; docs/HANDOFF.md (claim and progress lines).
- After the switch: docs/spec/operations.md and AGENTS.md (router facts; shared files, HANDOFF notice first).
- `.cache` (sync-state): K/sync-router/manifest.json, K/sync-router/public_release_receipts.py (CONFIG :16 and PAYLOAD :18
  per release: PR1's and PR2's own release proof and payload; the seed plan leaves the payload with PR2),
  K/integration/<release>/qualified-release.json per release (head, four qualifications, review, file hashes; the test
  refuses any code change after qualification and non-main sources, :76-90).
- Deleted after step 9 (NO-ARCHIVES): K/archive/ (mirror.py, start-mirror.sh, tests/), K/venues/{start-venues.sh,
  restart-venues.sh, venues.enabled, venues.py, tests/} (audit_compact.txt:78-79),
  K/claude-85437152/usb-history-disk-20261127/copy_archive.py.
- Router, by deploy: /data/recorder/{mirror.py, venues.py, history.json, history_move.py} new; public_market_history.py,
  public_market_reconcile.py, start-public-market.sh, start-recorder.sh changed; retired program files (6.3). By
  history_move: data, logs and locks only (4.2).

### 6.2 Tests (tests/unit/scaffold unless noted; Linux legs only, never on this Windows host)
- NEW test_mirror.py (1.4).
- NEW test_history_move.py: resume compatibility with copy_archive's size+mtime rule; the three verify methods; batched
  fsync resume (a lost tail is verified again); mismatch and missing keep the receipt incomplete; destination-only temp
  cleanup and covered-daily cleanup, other extras kept; `*.public-history.part` kept; `final` refuses while any root lock is
  held; `init` sets 0755 and refuses a foreign owner; stop-old refuses a foreign holder and signals nothing, ignores the pid
  line of mirror's locks (stale `5697` fixture) but not of the venues locks, refuses while `.lock` is held; prune refuses
  without a complete receipt, with a changed source file, before the public-history re-seal of every moved zip, before one
  clean mirror and venues pass, or when the guard fails; prune deletes only verified files, cm, copied logs and free lock
  files, never outside /data/archive.
- NEW test_history_guard.py: each guard check failing alone refuses and writes nothing, for every tool (mirror,
  public_market_history, venues, reconcile read-only, history_move); statvfs raising refuses (venues ReserveGuard too);
  a 0777 mount refuses; missing or incomplete move receipt keeps the data tools inert; a real positive control on the test
  filesystem using a UUID constructed to match its f_fsid; the guard function is AST-identical in every copy and contains
  no clock call.
- NEW test_venues_trades.py: Bybit URL plan from max(first, 2020-03-25) to delisting, no plan for a probe None and none from a
  2018 placeholder launchTime, every symbolType included, absent ledger and recheck windows, MD5 on single-part ETag vs
  Content-Length on multipart, gzip and every census header form, unknown header form refused per file while the next file
  is fetched; OKX USDT/USDC families from candle files with coin-margined excluded, X-Perp family included, 5-family batches,
  trades URL regex, MD5, ETag recheck, UTC+8 month mapping (the last UTC day of a month needs both files); Kraken every
  category in the trades plan (NFT, Stablecoin, xStocks fixtures) while klines keep the allow-list, pagination, equal
  timestamps with unique ids accepted, duplicate ids refused, month sealing, type field kept; trades last and newest first
  in every venue pass with the small datasets first; USDC settle in the trades plan only; config `venues` replaces
  venues.enabled; locks and log in the run dir.
- CHANGED test_public_market_history.py (49 tests): plan format 2 universe and classification evidence (TradFi perpetual
  type included, BUSD excluded with reason, unknown type visible); PLAN_OWNER for the plan while an OWNER-v1 mark, a kept
  partial download and a DVOL state still load; scope `from`; newest first; a plan larger than the room downloads the
  newest months until the per-chunk floor stops with `deferred-floor`; per-file isolation (missing `.CHECKSUM`, recheck
  mismatch, size change, HTTP 404, unresolved ZIP) records the row, skips it, fetches the next and withholds
  aggTrades-complete; transport outage stops the pass; no mirror lease; run-dir lock; DVOL relative and legacy absolute
  last_page; guard before mkdir; daily prune if Q3 is yes.
- CHANGED test_public_market_reconcile.py and test_public_market_reconcile_loop.py: no import of public_market_history;
  plan format 2 filtered to the live inventory; an OWNER-v1 public-history mark accepted; an unsealed source gives RETRY and
  creates no file under the root (root tree read-only in the test); WAITING_HISTORY_DISK publishes nothing; inventory size N.
- CHANGED tests/architecture/test_tripwires.py: the reconcile utc_ms allow-list row; the scan stays strict otherwise.
- CHANGED test_public_market_startup.py: modes mirror and venues, reload (owned supervisor replaced, foreign holder refused,
  not running -> started), new archive and reconcile argv and resource path, a worker waiting for the disk or the move
  receipt stays alive; a boot after the switch deploy starts only new supervisors and no old writer.
- CHANGED test_venues_fullspeed.py and test_venues_okx_funding_patch.py: config instead of venues.enabled
  (test_venues_fullspeed.py:143, 248), run dir; the ReserveGuard statvfs-failure test now expects refusal.
- CHANGED tests/unit/deploy/test_tape_recorder_restart.py:34 (PUBLIC mode set gains mirror, venues).
- PR-R: sync_state tests for retire entries (planned only when dst exists, refused when its sha differs from the entry's,
  moved into /data/recorder/retired, rollback, purge stage, inventory treats retired as expected-absent).
- Unchanged by design: test_router_autostart_image.py:233, tests/support/autostart_boot_trial.py:33-34 (image untouched).
Gates: pre-gate and focused legs from the import graph through qualify.py on x86 and native A/B (the deploy test requires all
four, public_release_receipts.py:17, 82-83), one integrated review, merge to main, then deploy, for each PR.

### 6.3 Manifest rows
sync_state deploys changed entries in manifest order and stops at the first failure (sync_state.py:3289, 3397-3408).
Retire entry (PR-R): `{"name", "retire": true, "dst", "sha256", "test"}`: planned when dst exists on the router; refused
when the router's sha256 differs from `sha256` (only the known program bytes are retired, never data); the install step
moves dst and any `dst.sync-prev` to `/data/recorder/retired/<name>.<sha12>`; rollback moves them back; a later
`"retire": "purge"` stage removes the retired copy after observation.

Deploy A (PR1):
| # | name | change | src -> dst | after | restart |
|---|---|---|---|---|---|
| 1 | history_config | NEW | repo/deploy/router/history.json -> /data/recorder/history.json | python -I -c: schema 1, root /history/archive, uuid shape | null |
| 2 | history_move | NEW | repo/deploy/router/history_move.py -> /data/recorder/history_move.py | python -I ... --help | null |

Deploy B (PR2), in this order (new programs before the retire rows):
| # | name | change | src -> dst | after | restart |
|---|---|---|---|---|---|
| 3 | start_public_market | content, moved up | (unchanged paths) | sh -n | null |
| 4 | history_config | content if changed | (as 1) | as 1 | null |
| 5 | mirror | NEW | repo/deploy/router/mirror.py -> /data/recorder/mirror.py | python -I ... --help | sh /data/recorder/start-public-market.sh reload mirror |
| 6 | public_market_history | content | (unchanged) | python -I ... --help | sh /data/recorder/start-public-market.sh reload archive |
| 7 | venues | dst | repo/deploy/router/venues.py -> /data/recorder/venues.py | sha pin of the NEW bytes + compile of /data/recorder/venues.py | sh /data/recorder/start-public-market.sh reload venues |
| 8 | public_market_reconcile | content | (unchanged) | python -I ... --help | sh /data/recorder/start-public-market.sh reload reconcile |
| 9 | start_recorder | content | (unchanged) | sh -n | null (no restart: a rerun would start services that already run; it takes effect at the next boot) |
| 10 | start_venues | retire | /data/archive/start-venues.sh | test ! -e | null |
| 11 | restart_venues | retire | /data/archive/restart-venues.sh | test ! -e | null |
| 12 | venues_enabled | retire | /data/archive/venues.enabled | test ! -e | null |
| 13 | venues_archive_copy | retire | /data/archive/venues.py (sha 95688068..., the old manifest pin) | test ! -e | null |
| 14 | mirror_archive_copy | retire | /data/archive/mirror.py (sha 5e604c63...ec7c) | test ! -e | null |
| 15 | public_aggtrades_seed | retire | /data/recorder/aggTrades-seed-plan.json | test ! -e | null |
| 16 | copy_archive_tool | retire | /history/tools/copy_archive.py (its router sha256, measured before PR2) | test ! -e | null |

Retiring rows 10-14 does not stop the running old mirror and venues processes (their code is loaded; mv gives a new path);
stop-old does that (4.2). Unchanged: kraken_key_check, restart_recorder, restart_tape_recorder, xv_tops, xv_replay_frames,
xv_replay, xv_split_replay, market_symbols, public_market_recorder, public_deribit_recorder. All test commands stay
`{python} -I public_release_receipts.py` (cwd cache/sync-router) for repo sources. The tape_recorder and
public_liquidation_recorder restart corrections (no "84"/"10755" arguments: restart_tape_recorder.py:262-264,
start-public-market.sh:164) land with the clean-up carrier's deploy.

### 6.4 Deploy order
Clean-up carrier deploy -> PR-R merged -> PR1 qualified, merged, Deploy A -> history_move init/copy/verify -> PR2 qualified,
merged -> Deploy B (dry run first) -> stop-old -> final -> about one day of observation -> prune-nvme -> shared docs ->
scope widening or user question with measured totals.

## 7. Open questions for the user
- Q1 Fit: with the measured whole-history totals (Bybit/OKX/Kraken still being measured), the room for history on the 5 TB
  disk is 4,194 GB: 4,960 GB minus 250 GB that ext4 reserves for root (the tools run as trader and cannot use it) minus the
  516 GB free-space floor (10 % + 20 GB). Options: (a) keep both; (b) remove the root reserve on this data-only disk
  (`tune2fs -m 0`, his act, +250 GB); (c) lower the floor on this history-only disk (for example 50 GB, +466 GB). Growth is
  about 1.2 TB a year, so the disk also fills over time; what then (second disk, or drop the oldest/least used)? Asked only
  if the totals plus one year of growth do not fit; the decision says to ask before dropping.
- Q2 Dated-contract klines and mark prices in mirror stage 1 (0.65 GB, audit UNSURE): stop new ones and keep the files
  (recommended), or keep downloading?
- Q3 Duplicates: delete a Binance daily aggTrades file once the monthly file of that month is verified (saves about 25 GB a
  month; includes the 13.8 GB of crash-day files of perpetuals), recommended yes?
- Q4 Confirmation: the OKX all-swap candle and funding files that are already downloaded daily also contain coin-margined
  rows (15 of 505 contracts; OKX offers no file without them). Keep them whole and ignore those rows (recommended), or
  replace those datasets by per-family files at a much higher request count?

## 8. Measurements still needed before code depends on them (no guessing)
Whole-history totals of Bybit, OKX, Kraken (running); per-year header census: one Bybit trades file per year 2020-2026 and
one OKX module-1 file per year 2021-2026 (header words, column count, time column) before the format checks are coded;
OKX module-1 monthly per-family file names and Range support (one listing, one file); Kraken executions endpoint
parameters, page size, depth and limits (from the size probe), and one day of REST executions compared with the live
WebSocket trades of the same contracts (count per trade type, ids, fields) before REST files may justify a live prune;
the largest Bybit/OKX file in the plans (for the Range threshold); copy files/s with batched syncfs vs per-file fsync; USB
MB/s and fsync latency under the three writers; venues ledger memory for about 580 k Bybit rows; live gap rows during the
first backfill day.

## Revision 1 (2026-11-27): answers to the independent skeptic
Every finding was checked against the code, the router (read-only) and readme-answers on origin/main. None was rejected
outright; three were accepted with a narrower defect than stated (marked PARTLY).

| # | Verdict | Evidence | What changed |
|---|---|---|---|
| 1 | ACCEPTED | public_release_receipts.py:79-80 refuses any non-docs change since the qualified head; D ran Deploy B days after Deploy A on one qualification, after stop-old had stopped and deleted the old writers | 4.1, 4.3, 4.4, 6.1, 6.4: three PRs, each deployed right after its own qualification; the switch deploy (dry run first) comes BEFORE stop-old; new tools inert until the move receipt (3.1 item 7); a refused deploy changes nothing |
| 2 | ACCEPTED | capacity() raises on the whole plan in cycle :1355-1363 and dvol_batch :1315-1322, run_loop retries every 600 s; per-chunk check exists at :776 | 2.2 capacity bullet, 2.6, tests |
| 2 (venues part) | PARTLY | ReserveGuard returns True on statvfs failure (:520-534), but the guard's statvfs check (3.1 item 3) already blocks that write | made explicit: ReserveGuard refuses too (3.1 item 3), test |
| 3 | ACCEPTED | measured: avail 1,142,662,417 vs free 1,203,713,645 blocks = 250.1 GB root reserve; floors count f_bavail; Q1 said 496, 2.6 said 516 | 0.2, 2.6 (4,194 GB usable), Q1 (516 GB; tune2fs option) |
| 4 | ACCEPTED | one OWNER checked at :459, :542, :640, :733, :969-975; reconcile HISTORY_OWNER :45, :1153 | 2.2 "Owner identities": OWNER v1 kept, new PLAN_OWNER for the plan only; tests |
| 5 | ACCEPTED | verify raises on mismatch :801-808, expected_sha :580-589, fetch_batch has no per-file catch :1288-1310 | 2.2 per-file isolation with a refused list; complete only with zero refused; tests |
| 6 | ACCEPTED | verification_barrier makes a TemporaryFile in path.parent and utimes it (history :510-530, used by reconcile :114-122, 372); CODE_ROOTS includes scripts/, allow-list names only recorder and history helpers | 5: reconcile never self-hashes or writes the root; own utc_ms with one tripwire allow-list row (HANDOFF notice); guard is clock-free and logs on verdict change only (3.1) |
| 7 | ACCEPTED | Deploy A installed start-public-market.sh while the old tools stayed | 3.3 last bullet, 6.3: it lands only in Deploy B, first row |
| 8 | ACCEPTED | sync_state deploy only installs/rolls back (:3312-3322); D's stop-old and prune deleted managed files | PR-R retire entries (shared infra, HANDOFF notice, tests); rows 10-16; history_move deletes only data, copied logs, free locks; stub fallback |
| 9 | ACCEPTED | router kraken-universe: 25 crypto-category + 44 TradFi PF_ outside KRAKEN_CRYPTO; decision text names only coin-margined, dated, spot, margin, options as excluded; readme-answers :695-696 | 2.1 scope paragraph, 2.2 item 3, 2.3, 2.4, 2.5: all USDT/USDC perpetuals incl. TradFi, every Kraken PF_ category; old Q2 and Q6 removed (BUSD out by wording, recorded in the plan). By the same golden rule 8, old Q4 (mirror cap) is answered by HISTORY-DAILY-FULLSPEED: cap 0, schedule kept (1.3) |
| 10 | ACCEPTED | bybit_plans "delisted first" :1677-1680; one thread per venue, 20 h pass budget :176, :3157-3171 | 2.3-2.5: trades last in every venue pass, newest period first across symbols; tests |
| 11 | ACCEPTED | `<venue>.complete` written only when missing :3149; aggTrades-complete needs the whole plan | 4.2 prune precondition: per-file owner verification (public-history re-seal) plus one clean mirror and venues pass, about one day |
| 12 | ACCEPTED | okx-research.md:26, 44, 278; venues UTC8 :213 | 2.4 month mapping, 5 interface (both files for a month's last UTC day), test |
| 13 | ACCEPTED | KEY_RE keeps um aggTrades valid (:95), 4,147 such rows in stage2.tsv; drop_daily glob `{stem}-[0-3][0-9].zip*` (:317) matches public-history files | 1.2 dest_of dataset allow-list and drop_daily scope; 1.4 tests; 4.3 transitional note |
| 14 | ACCEPTED | tape_recorder.py:32-39 keeps every WS trade type | 2.5 type field kept; 5 interface and 8: no live Kraken prune on REST files before a measured type/field comparison |
| 15 | ACCEPTED | okx-research section 2.3: 15 of 505 all-swap instruments coin-margined | 2.4 recorded exception, Q4 confirmation |
| 16 | ACCEPTED | header forms from two Bybit samples, OKX layout from one file | 8 per-year census before coding; unknown form = per-file refusal (2.3, 2.4) |
| 17 | PARTLY | bybit_probe's fallback already clamps to BYBIT_EARLIEST (:1590-1596) and bybit_plans skips a None first (:1683-1684); the defect was D's own "else launchTime" | 2.3: start max(first, 2020-03-25), no launchTime fallback, None not planned |
| 18 | ACCEPTED | router `.lock` = "5697" dated 2026-10-15; mirror never writes a pid; restart-venues.sh refuses on a pid-line mismatch :89-96 | 4.2 stop-old: pid line ignored for mirror's locks, refuses while `.lock` is held (nightly sync); no deletions |
| 19a | ACCEPTED | AGENTS.md trader-vps bullet lists /data/archive with mirror.py, venues.py | 3.4 row, 4.3 step 10 (HANDOFF notice) |
| 19b | ACCEPTED | four root lock files measured | 4.2 prune deletes them when free |
| 19c | ACCEPTED | manifest market_symbols after requires exactly 50 USDT symbols | 5 inventory bullet: changes with the inventory file in the live roll-out |
| 19d | ACCEPTED | D claimed to implement ALL-TRADES but had no live roll-out | header and 5.1: only the history interface here; live roll-out is a separate design |
| 19e | PARTLY | D 3.2 already named the lock files and an hourly log line, but not as an interpretation of the decision | 3.1 and 3.2: log only on verdict change; recorded interpretation |
| 19f | ACCEPTED | verify fsync'd every row | 4.2: fsync every 1,000 rows or 30 s |
| 19g | ACCEPTED | measured /history 0777 | 3.1 item 6, 4.2 `init` sets 0755 |
| 20 | ACCEPTED | listed tests were missing | 6.2 extended (architecture row, owner compatibility, partial fit, isolation, reconcile no-write, Kraken categories, UTC+8, order, boot after the switch deploy, retire) |

## Decision addendum HISTORY-ROLLING-YEARS-20261127 (user 2026-11-27)

1. The free-space floor of the history disk (/history, history only) is 50 GB, not the 10 percent + 20 GB of the NVMe tools; the 250 GB ext4 root reserve stays as measured. Usable space about 4,660 GB.
2. Whole trade history of every crypto USDT/USDC perpetual on all four venues is downloaded (about 3.95 TB measured, minus TradFi), growing about 90 GB a month.
3. Rolling years: when the forecast of free space above the floor falls below 60 days of measured growth, the history tool deletes the OLDEST complete calendar year of TRADE files (Binance aggTrades, Bybit trades, OKX trades, Kraken executions) on ALL venues together, after (a) every lab and learning job registered on that year has finished and its results are stored outside /history, (b) the year's deletion list is written to a ledger first, and (c) a notice is sent to the user. The small non-trade archives (klines, mark/index prices, funding, metrics, book-depth samples) are kept for every year. One year at a time; the next deletion is evaluated again from the measured forecast.
4. Two months before the first rolling deletion is due, the user gets an early notice (MONITOR-ALERT-EARLY), so he can add a disk instead if he wants.
5. Follow-up the same day (user): «كل هذا يتم اوتوماتيكيا بدون ماتنبهني لان مارح اجيب قرص اخر». The rolling deletion is fully automatic with NO notice to the user (no early notice, no deletion notice; he will not add a disk). Items 3(c) and 4 above are cancelled. The ledger row before each deletion stays (internal record, shown read-only in the portal later), and MONITOR-ALERT-EARLY alerts only on a real failure (a deletion or download that fails), never on a planned roll-off.

## Design change ROLL-GROWTH-COUNTERS (Claude 85437152, 2026-11-27, implements HISTORY-ROLLING-YEARS-20261127)

Measured during PR2 review: estimating growth from daily disk-usage samples and hiding backfill with tool holds (and then with durable last-held stamps) is fragile both ways: a hold dropped on a transient failure lets backfill bytes count as growth (early roll-off of a year), and holds or stamps refreshed while nothing downloads keep roll "measuring" for ever at the floor (deadlock). Replaced by:
1. Every tool that writes /history (mirror, public_market_history, venues) keeps per-UTC-day growth counters in <root>/manifests/growth/<tool>.json (schema 1; the last 62 days): steady_landed, steady_deleted, backfill_landed, backfill_deleted bytes. A file is steady when the period it covers ended within rolling.growth_window_days before the day it lands or is deleted, else backfill; a LANDED file is steady only if its period also ended after the move receipt's completed_ms (so the newest-first first download of a venue, whose recent files predate the receipt, is backfill), while deletions use the window only. rolling.growth_window_days is 7..61 (the counters keep 62 days) and rolling.full_margin_bytes at least 1 GB. Written atomically under the guard, at least once per pass and every few minutes while landing.
2. history_move roll: steady growth per day = sum over tools of (steady_landed - steady_deleted) over the last growth_window_days, divided by the days covered. Roll-off of the oldest complete trade year when (a) at least 7 days are covered and the free space above the floor is below forecast_days x growth, or (b) the free space above the floor is below rolling.full_margin_bytes (new, default 20 GB) whatever the coverage: a full disk always frees a year. Its own deletions are not growth. Usage samples stay for status only.
3. Backfill holds and last-held stamps are removed from all tools; holds remain for lab/learning jobs only (kind "lab"). floor-year.json, the ledger first, one year per run, no notice: unchanged.
