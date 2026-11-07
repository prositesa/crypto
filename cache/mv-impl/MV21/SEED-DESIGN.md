# MV21 / MV-0: the durable seed of each venue's last RECONCILED account (Claude 85437152, 2026-11-07)

Branch `claude/p5-mv21-seed-store`, cut from `origin/claude/p5-mv21-registry` a55bbaed7 (PR145,
the MV21 library slice). Owner: Claude 85437152 (MV21, user decision 2026-11-06). This step opens
no PR; the app.py wiring is Codex's (E17) and is listed in section 7. Revised the same day after
the independent review of 9de64d57a (verdict ACCEPT_WITH_FIXES; disposition in section 10).

## 1. Plan lines

- `.cache/mv-design/PLAN.md` (sha256 c3cc2d539ea3...74024619) rule MV-0, lines 351-355: a venue
  whose reconciled snapshot is stale or whose state is UNKNOWN "still counts its exposure in
  full, at the last reconciled quantities"; task MV21, lines 1632-1657 (mutation M21-3 "an
  UNKNOWN venue's exposure dropped"; "Venue I/O never blocks core's loop"; "kill -9 at each
  state").
- `.cache/mv-impl/MV21/DESIGN.md` section 7, "Deferred": "durable seed/persist store of the last
  reconciled account (Claude; candidate existing facility account_snapshot 0001_core.sql:640 +
  position; non-blocking persist; product kill -9 witness)".
- The library ports already on PR145: `RetainedAccountReader(seed=Mapping[RiskBook,
  AccountState], persist=Callable[[RiskBook, AccountState], None])` and `VenueSpec.seed/persist`;
  `persist` is called synchronously from `Recon._project` (recon.py:1689) on core's loop.

## 2. Chosen home: `exchange_cursor` (0001_core.sql:746). No migration

The candidate `account_snapshot` (0001_core.sql:640) + `position` (:474) does NOT fit:

| what the seed needs | account_snapshot + position |
|---|---|
| every book the reader holds (RetainedAccountReader is keyed by RiskBook; Recon runs PAPER lanes too, recon.py:162-165) | both tables `CHECK (book IN ('LIVE'))`: a PAPER seed is refused |
| the WHOLE AccountState (pools, positions, working_entries, modes, settlement_pool, durable, reconciled, as_of) | account_snapshot holds one pool's wallet/available/unrealized/fees; position one row per symbol; no working entries, account modes, Kraken settlement pool or reconciled/durable flags. A lossy rebuild changes the exposure the seed counts: the M21-3 defect itself |
| the newest account per (venue, book), read in O(1) at start | account_snapshot is append-only (`account_snapshot_no_update`) with no index on (book, venue_id, ts): "newest" is a scan that grows with history; position is a current mirror with no snapshot link and no delete (a closed position stays as a qty-0 row), so the pools and positions of one account are not one versioned record |
| one owner | both are exchange mirrors the E3/P4 portfolio producers will own; writing them from the seed path makes two writers of one fact |

`exchange_cursor` fits with no schema change:

- `book` CHECK allows all four books; `venue_id` names the venue; `venue` (NOT NULL and a segment
  of venue_id by the row check) is the venue's FIRST listing segment `SEGMENTS_OF[venue][0]` (an
  account spans every segment of its venue; the column only satisfies the segment check);
  `symbol` NULL (an account is not per symbol).
- `cursor_id` (PRIMARY KEY) = `RECONCILED_ACCOUNT:<book>:<venue>`: exactly one row per (book,
  venue), whatever the format; the start reads each by primary key, independent of history size.
- `kind` = `RECONCILED_ACCOUNT_V1`: the FORMAT version of `cursor_value` (section 2a).
  Namespace: every seed `cursor_id` and `kind` starts with `RECONCILED_ACCOUNT`; the comment at
  `exchange_cursor` in `repos/base.py` GENERIC_WRITE_TABLES says so, so a future reader of
  exchange read cursors (E13 userTrades, `.cache/p5-design/PLAN.md`:906, ARCHITECTURE AR-S-24)
  selects by kind, never by (book, venue_id, venue) alone. No such reader exists today.
- `cursor_value` = the canonical JSON (`risk_records.canonical_json`, the one encoder) of the whole
  `AccountState`; decoded with `canonical_json.loads_strict` + `AccountState.model_validate`, and
  it must re-encode to the same bytes (checked on every read and before every write).
  `covered_until_ms` = `as_of_utc_ns // NS_PER_MS` (the exchange moment the reconciled account
  covers: what a cursor means).
- Mutable with revision CAS (`revision`; no `no_update` trigger): each newer account REPLACES the
  row (revision + 1), so the table keeps one row per key, never a history. Rows cannot be deleted
  (`exchange_cursor` no-delete trigger).
- `exchange_cursor` is in `GENERIC_WRITE_TABLES` (repos/base.py), an observation/mirror table
  with no state machine and no dedicated writer; no product code reads or writes it today (only
  base.py and models.py name it). Every seed write checks `generic_table(row)`, so if a dedicated
  owner of the table appears later the seed write fails closed instead of silently sharing it.
- Every write is "audit before effect" in ONE FULL transaction with the existing helpers
  (`insert_pending` / `replace_pending`, `AuditLog.append_pending`): actions
  `ACCOUNT_SEED_INSERT` / `ACCOUNT_SEED_REPLACE`, context `AuditContext("SYSTEM",
  "recon.account_seed", book)`. The read is `load_row(..., verify_effect=True)`: a seed whose
  bytes differ from its audited effect hash is refused (`MATERIALIZED_EFFECT_CHANGED`), never
  served.

### 2a. Format version, migration and recovery

- A V1 text loads only when it re-encodes to the same bytes under the current `AccountState`. So
  ANY change of how `AccountState` or its rows (PoolBalance, HeldPosition, WorkingEntry,
  AccountModes, SettlementPool) serialize, an added field without `exclude_if` included, would
  make every stored V1 seed unreadable: the start fails closed on every boot, and the first
  persist latches FAILED because `stage_seed` checks the prior row first.
- Guard: `tests/unit/store/data/account_seed_v1.json` holds seed texts written by this format
  (one account per venue: a position each, a Binance working entry and its modes, Kraken's
  settlement pool). `test_the_golden_v1_seeds_still_load_byte_for_byte` requires each to load,
  to re-encode to the same bytes and to store as `RECONCILED_ACCOUNT_V1`. A model change that
  breaks the format fails that unit test, not a production start. The fixture is never edited or
  regenerated.
- Rule: a change of AccountState serialization ships an audited seed migration in the same
  change: a new kind (`RECONCILED_ACCOUNT_V2`), its decoder in `account_seed._FORMATS` beside a
  decoder for every older kind still stored (the V1 decoder then translates old text into the new
  model), and its own golden fixture. The next persist of each key REPLACES the row with the new
  kind (an audited `ACCOUNT_SEED_REPLACE`). A seed of a kind this source does not know is refused
  with its own reason (`ACCOUNT_SEED_FORMAT_UNKNOWN`), at load and before any write over it.
- Recovery of a damaged seed row (effect hash changed, undecodable, unknown kind): the start
  fails closed (HALTED, as AR-FM-07 requires for any damaged Store row). The operator recovery is
  the one the architecture names for that case: AR-FM-07 "restore last verified backup", run
  while core is stopped (SW-5 `ctl restore`; that tool is not built yet). The venue's next FULL
  read then writes a fresh seed. This store adds no other way to discard a seed: a seed is a
  safety fact (the exposure of a venue that may be UNKNOWN), and discarding one needs the
  authenticated operator path, not a code path.

### 2b. Cost: audit rows per seed and the book-wide audit scans

- Each committed seed adds ONE audit row of its book, whose payload carries the account text once
  (0.6-1.1 KB for the golden accounts; more with many positions or entries) plus two hashes.
- Rate: a seed is written per FULL reconciliation read whose account is newer
  (`Recon._project` runs only on `read.full`). FULL reads are periodic, `recon.periodic_full_s` =
  900 s (96 a day per (venue, book)), plus event-driven ones (account events of the listed
  reasons, config and margin-call events, stream gaps, network probes). At the periodic rate with
  four venues: 384 seed audit rows a day in the LIVE book, about 140,000 a year; PAPER lanes add
  as many in their book. The as_of changes on every FULL read, so equal-bytes skipping
  (`stage_seed` returns False) does not reduce this in practice.
- Readers that walk a book's whole audit history: the ownership read
  (`repos/execution.py` `_ownership_history`, `SELECT seq,action FROM audit_log WHERE book=?`)
  parses every payload of the book. It caches its projection per writer connection, so after the
  first ownership read of a start it only reads rows newer than its cache; the seed rows cost one
  payload parse each on that FIRST (cold) read, and that read runs on the writer thread inside a
  FULL transaction. A cold writer also verifies the whole audit chain (`AuditLog.verify`), all
  books, seeds included. Both costs are linear in the rows.
- Measured (`test_the_seed_read_path_at_production_size_with_a_real_clock`, real clock): after a
  restart, the cold ownership scan of the LIVE book over the production-size history (800 seed
  audit rows of the LIVE book among 3,800 LIVE rows and 6,200 rows in all) stays below
  `SCAN_BOUND_NS` (10 s; a per-row re-read would take minutes) and finds no order or position
  history in the seed rows. A year of seeds was NOT built in the unit test: at the linear rate,
  the cold scan of a year of LIVE seeds is about 37 times this history's 3,800 LIVE rows. If that
  start-up cost matters, the options are an index or kind filter in the ownership scan (owner of
  execution.py) or a lower seed rate (write only when exposure-relevant fields change); neither is
  done here, because MV-0 asks for the newest reconciled account.

## 3. Code (new files; no forbidden file touched)

- NEW `src/trader/store/repos/account_seed.py`: `seed_cursor_id`, `seed_text`, `seed_account`,
  `_FORMATS` (decoder per kind), `stage_seed(writer, clock, book, account)` (inside the caller's
  transaction), `write_seed(...)` (one transaction around it; refuses an account OLDER than the
  stored one, `ACCOUNT_SEED_OLDER_THAN_STORED`; equal bytes write nothing), `read_seed(handle,
  clock, book, venue)`, and `AccountSeedStore` (sections 4-6).
- `src/trader/store/repos/base.py`: a comment at `exchange_cursor` in GENERIC_WRITE_TABLES (the
  seed namespace). No behaviour change.
- `src/trader/sys/venues/registry.py` (PR145 file, mine): docstrings of `RetainedAccountReader`
  and `VenueSpec` name the store. No behaviour change.
- Tests: NEW `tests/unit/store/test_account_seed.py` and its golden fixture
  `tests/unit/store/data/account_seed_v1.json`, NEW `tests/unit/sys/venues/test_seed_kill.py`
  + `mv21_seed_child.py`; `tests/unit/sys/venues/test_mv21_mutations.py` gains four mutations;
  `tests/unit/sys/venues/mv21_support.py` gains a `persist` factory and `ledger_directory`
  (defaults unchanged, existing tests untouched).

## 4. Hand-off to the single writer, coalescing

`AccountSeedStore(owner: WriterThread, *, books: frozenset[RiskBook], on_failure)`:

- `persist(book, account)` is the `VenueSpec.persist` port. It runs on core's loop and NEVER
  touches SQLite or waits: it checks the types, ignores a book outside `books` (an account of a
  book that does not outlive the process, D-01), drops an account strictly OLDER than the newest
  one it already holds for that key (pending, being written or committed; an equal `as_of`
  replaces, as `_retain` does), puts it in `pending[(venue, book)]` (a newer account REPLACES a
  pending one: coalescing) and, when no drain task runs, creates ONE drain task with
  `loop.create_task` (scheduling only).
- The drain task takes one pending key at a time and awaits `owner.run(write_seed ...)`:
  `WriterThread.run` is `loop.run_in_executor` on the Store's ONE writer thread, so the SQLite
  work and the FULL fsync happen there while the loop only awaits. Accounts that arrive meanwhile
  collapse into `pending`; when the write returns, the key's committed account is recorded and
  the next pending key is written. Only the newest account per key is ever written.
- The mutation M21-BL installs a persist that writes in place (`owner.call`); its check, with the
  writer held busy, sees persist and the loop blocked.

## 5. Failure model (fail closed, never a silent success) and the residual window

- A write counts as durable ONLY when `owner.run` returned (the transaction committed).
- Any exception of a write (WriterClosedError, RepositoryError/RepositoryConflictError,
  AuditIntegrityError, MigrationError, StoreError, anything else, or the drain task cancelled
  while a write was in flight) LATCHES the store FAILED: the account goes back to `pending` (still
  not durable), no further write is attempted, `on_failure(AccountSeedError)` is called ONCE (the
  service maps it to HALTED, as every Store refusal: store/errors.py "The core maps them to
  HALTED"), `failure` holds it, and `flush()` / `close()` raise `AccountSeedError`. `persist`
  keeps coalescing (the newest unwritten account stays in `pending`). A persist after `close()`
  is a failure too (`ACCOUNT_SEED_CLOSED`), never dropped silently.
- What `persist` raises: it never raises for a reconciled `AccountState` on core's loop (a
  failed write latches, a persist after close is a failure). A WIRING fault raises ValueError
  into its caller, `Recon._project`, after the reader has already retained the account: an
  argument that is not a RiskBook / AccountState or an unreconciled account
  (`ACCOUNT_SEED_REFUSED`), no running loop (`ACCOUNT_SEED_LOOP_REQUIRED`), or a loop other than
  the first persist's (`ACCOUNT_SEED_LOOP_REFUSED`). A correctly wired RetainedAccountReader
  sends none of these; a wiring fault is meant to be loud.
- `on_failure` is REQUIRED (no default): a composition cannot forget the failure path.
- `flush(timeout_ms=...)` waits (bounded; a positive int, the Store's "native positive writer wait
  bound") until nothing is pending or being written; a timeout raises
  `AccountSeedError("ACCOUNT_SEED_FLUSH_TIMEOUT")` (the write may still commit later, as with
  WriterThread.call's bound: it is just not reported committed).
- Residual window (not covered by this store): what survives a kill is the newest COMMITTED seed.
  An account handed to persist but not yet committed at the kill (pending, or its write in
  flight) is lost, and the restart serves the previous committed one. If that lost account was
  the first FULL read to show a newly opened or increased position, an UNKNOWN venue counts the
  older quantities after the restart until its first FULL read: for that window it is the M21-3
  outcome. The plan's rule "Venue I/O never blocks core's loop" makes a non-blocking hand-off
  required, so the window is inherent; it lasts one writer latency (one write in flight and one
  pending account per key), and an orderly stop closes it (`close` flushes). The system's own
  orders, fills and reservations are journaled in core.db by their own owners and survive the
  kill independently; whether the start counts them for an UNKNOWN venue is the risk/restore
  path's matter, not claimed here. The kill tests state the window as it is ("keeps the committed
  seed"). This is for the integrated MV21 review to accept or to close under its owner.

## 6. Seed load at start

`await store.load(venues, timeout_ms=...)` reads every (venue, book in `books`) by primary key on
the writer thread (`owner.run(read_seed ...)`) BEFORE the registry is built and returns
`{venue: {book: AccountState}}` for `VenueSpec(seed=...)`. ONE deadline, `timeout_ms`, bounds the
WHOLE load (all its reads, one after the other), not each read. Any read, decode or verification
failure raises `AccountSeedError("ACCOUNT_SEED_READ_FAILED:<venue>:<book>")` and a load past its
deadline `ACCOUNT_SEED_READ_TIMEOUT:<venue>:<book>` (the key being read): a damaged seed fails
the start closed instead of turning into "no seed". Only a load that read every key records its
seeds as committed (an older account is never written over them). A missing row is no seed
(first start).

## 7. What the service must wire later (app.py is Codex's, E17)

In `run_service`, after the Core writer is open and before `build_registry`:

```
seeds = AccountSeedStore(runtime.core_writer, books=durable_books, on_failure=<halt: Store refusal>)
seeded = await seeds.load(connected_venues, timeout_ms=<registered writer wait>)
VenueSpec(..., seed=seeded.get(venue, {}), persist=seeds.persist)
...
owned.push_async_callback(seeds.close, timeout_ms=...)  # after VenueStart.close, before the
                                                        # runtime's writer closes
```

`durable_books` is the set of `VenueStartPorts.durable_books`. The service surfaces
`seeds.failure` in its status. No config key is invented: the wait bound is the service's
registered writer wait (exec.journal.db_timeout_ms today), and it bounds the whole load (all
venues and books), so it is sized for the whole load, not one read. `on_failure` may run
synchronously inside `persist`, so inside `Recon._project`: it must only latch or schedule the
halt and must not call back into Recon or VenueStart synchronously.

## 8. Tests

- Unit (real Store, tmp core.db): round trip of every venue's account (working entry, modes), one
  row per key with revision CAS, equal bytes no write, older refused, PAPER book, tampered row
  refused at load (effect hash), foreign kind refused, unknown seed format refused at load and
  before a write (`ACCOUNT_SEED_FORMAT_UNKNOWN`; a failed load records nothing committed), golden
  V1 texts load byte for byte, failure latched and reported once (writer closed), persist after
  close, flush bound, coalescing (writer held busy: only the first and the newest of ten
  accounts written), loop never blocked while the writer is held, one deadline for the whole load
  (a slow stand-in writer), production-size read paths with a real clock (the seed load and the
  cold ownership scan, section 2b).
- Product kill -9 witness (`mv21_seed_child.py`, real Store in the child): (a) COMMITTED: the child
  runs the real `VenueStart` over the four file-backed venues with `persist=store.persist`,
  flushes, and is SIGKILLed; (b) IN_FLIGHT: after (a) the child persists a newer Bybit account and
  is SIGKILLed INSIDE that write's transaction. The parent reopens core.db (audit chain verified),
  loads the seeds and restarts with Bybit stuck: Bybit is UNKNOWN and its exposure counts in full
  (book exposures / coin holdings) at the committed quantities; the half-written seed never
  appears.
- Mutations (tests/hardening/h2/mutants.py): M21-3S-P persist drops the account; M21-3S-L load
  drops the stored seed; M21-3 (PR145's port mutant) against the store-backed restart check;
  M21-BL a persist that writes in place on the writer (blocks core's loop).
- Rules: FUNCTIONAL_JOURNAL_WAIT_MS bounds every functional wait on the writer; no product code
  moved or renamed; no parametrize name `request`.

## 9. Evidence

- 9de64d57a (reviewed): commits 7672e144f (store, tests), 9de64d57a (in-process checks open
  core.db under tmp_path). Legs MV21S-A-9de64d57a GREEN 2228 passed (875.2 s) and
  MV21S-B-9de64d57a GREEN 2228 passed (825.0 s), scope tests/unit/sys/venues tests/unit/store
  tests/architecture (logs beside this file).
- Review fixes (section 10): commit 2cb6df9c7, pushed as a fast-forward to
  origin/claude/p5-mv21-seed-store (9de64d57a..2cb6df9c7). ruff check, ruff format --check and
  mypy --strict clean on the changed files (the canonical .venv tools run from the worktree).
  Legs MV21S-A-2cb6df9c7 GREEN 2231 passed (891.1 s) and MV21S-B-2cb6df9c7 GREEN 2231 passed
  (891.2 s), same scope plus `--durations=25` (the three new tests; the production-size test,
  history build, seed load and cold ownership scan together, took 7.52 s on leg A). Logs beside
  this file.
- Not run (not asked of these steps): full gate, router arm64 legs. The service wiring (section
  7) is Codex's E17 work; MV21 acceptance still needs it.

## 10. Review of 9de64d57a (ACCEPT_WITH_FIXES): disposition

| finding | disposition |
|---|---|
| MEDIUM no format version; a model change breaks every stored seed; no recovery | FIXED: kind `RECONCILED_ACCOUNT_V1` names the format, decoder per kind (`_FORMATS`), unknown kind refused with its own reason; golden V1 fixture test; migration rule and operator recovery in section 2a and the module docstring |
| LOW docstring claimed more than survives a kill | FIXED: module docstring and section 5 state the residual window (newest COMMITTED seed survives; a handed-off but uncommitted account does not) |
| LOW "persist never raises" was unconditional | FIXED (narrowed): never raises for a reconciled AccountState on core's loop; wiring faults raise ValueError (persist docstring, section 5). Kept loud on purpose: routing a wiring fault through `_fail` would hide a composition error behind a generic halt |
| LOW load timeout applied per read | FIXED: one `asyncio.timeout` around the whole load; nothing recorded committed on failure; test with a slow stand-in writer; section 6/7 |
| LOW ownership history read path not measured with seed rows | FIXED: the production-size test now restarts the writer and times the cold `_ownership_history` scan over the seed history with a real clock; rate and effect in section 2b |
| INFO exchange_cursor has two meanings | FIXED: namespace comment at `exchange_cursor` in GENERIC_WRITE_TABLES; section 2 |
| INFO on_failure runs inside persist | FIXED: class docstring and section 7 |
| INFO design note and leg logs only in the worktree | FIXED: copied to C:/Users/NSDAA/CRYPTO/.cache/mv-impl/MV21/ |
