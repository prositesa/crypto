# PROOF: second audit row per PAPER commit after be0d82ef9 (test_delta_storage bounded work)

Claude 85437152, 2026-11-07. Task released by Root 13:21 (HANDOFF "ANSWER 2026-11-07 13:21 AST TO CLAUDE").

Location note: the isolated worktree agent's file tools refuse the canonical
`C:/Users/NSDAA/CRYPTO/.cache/...`, so this file lives in the worktree cache
`C:/Users/NSDAA/CRYPTO/.claude/worktrees/wf_d074d50c-3cb-1/.cache/claude-85437152/delta-storage-20261107/`.
The probe evidence (logs, receipt, probe, summarizer) was also copied by shell into the
canonical `C:/Users/NSDAA/CRYPTO/.cache/claude-85437152/delta-storage-20261107/`; move this
file there.

## Verdict

ORACLE REQUALIFIED, no product change. The second `audit_rows` of one commit is exactly
`NativeAuditPrefix.authored()` (called from `AuditLog.append_pending`): ONE point read of all
21 columns of the commit's OWN new row (`seq = prior head + 1`), re-checked by the unchanged
`_checked_row` algorithm and chained to the prefix's prior verified head. The other one is the
original replay verification of that same row (the old oracle's 1). Both are constant at every
history size measured (8, 24, 48, 96, 160 revisions; the test samples 24 and 96). With the
prefix switched off by its own `invalidate()` the measured work is identical, statement for
statement, to the pre-be0d82ef9 tree. No other hashed read exists. The only other statements
be0d82ef9 adds per commit are the prefix's owned controls: one `PRAGMA data_version` per
prefix step and one hash-column point read per `publish()` (one per owned writer job; constant),
now accounted exactly in the test.

The original base RED is retained: E17P-BASE-A-9b2e9134d (receipt PROVEN_CLEAN_AND_UNCHANGED,
fingerprint d0307735, `samples[0]['commit'] == {'events': 1, 'decoded': 1, 'audit_rows': 2}`).
This focused repair claims no GREEN gate and no merge.

## Sources and identities

| What | Identity |
|---|---|
| Base | origin/claude/train-20261107d 021342f9c (train 6d = 9b2e9134d + PR148), tree c9fe37ebe27ecd61a8cde82010715418a3c6aa05; store/paper sources identical to 9b2e9134d |
| Fix branch | claude/p5-delta-storage-audit ed4fc8d80 (tests/unit/paper/test_delta_storage.py only), tree cbc64bb486f1c677f35e1f57ecb1ead89d72fe47 |
| Before tree | b7dbbfc08 = be0d82ef9^ (`git archive`, tree c03d46a5f2b1f9c636a0cf966a99ce46bf247c7f, 2165 tracked files + the probe = snapshot 2166). No paper/repo/venue source differs between b7dbbfc08 and 021342f9c; the store differences are be0d82ef9 itself (audit_db, connection, reader_thread, writer_thread), 604802c97 (publish after the outer job), 84245dea3 (risk_publication) and unrelated account_seed/admin/base |
| Probe (never committed) | probe_test_zz_probe_delta_audit.py, sha256 3e3892cbece324cfeec2a348280680c9318d44b5b82989d907e5e55a2284bee2 |
| HEAD probe | PROBE-DSA-HEAD-021342f9c GREEN (2 passed: on, off), pytest-B.log sha256 7773b3d908e5b70d3a85edb37b37d1caeed2ec386f2814ab1e3f59e3a699207b; receipt IDENTITY_UNPROVEN only because the probe file was deliberately untracked (status shows exactly `?? tests/unit/paper/test_zz_probe_delta_audit.py`) |
| Before probe | PROBE-DSA-BEFORE-b7dbbfc08 GREEN (2 passed: the probe AND the original test with its old oracle `audit_rows 1`), pytest-B.log sha256 3154b39337221a7818a14827f10130e6d364af75eecf085b90ed7789e7f2fde6; run by the archive's own scripts/linux_gate.py (an archive has no .git, so no receipt; identity = the archive above) |

`python -I summarize_probe.py <pytest-B.log>` reprints every table below from the logs.

## Instrumentation (probe)

Per sample: the test's own `Work` counters, plus wrappers on `WriterConnection.query/execute/
executemany`, `ReaderConnection.query/open` (every audit_log statement, its parameters, rows
returned, seq of full rows, thread and the trader call chain), a wrapper on `audit_db._body`
(caller and seq of every hashed row) and a native `sqlite3` trace callback on the writer
connection (every statement SQLite itself executed, bound values expanded). The sample is the
test's exact sequence: history to the target, the measured `latest/genesis/operation/batches`
reads, then one `_market(r)` (one commit) measured. Arms: `before` (b7dbbfc08), `on` (HEAD),
`off` (HEAD, `r.owner._audit_prefix.invalidate()` right after the rig opens: the product's own
off path, the same call every failed owned control makes).

## Result: one commit, every arm, every history size

N = prior audit head (= revision), N+1 = the commit's new row. Identical shapes and counts at
8, 24, 48, 96 and 160 revisions (checkpoints 3, 5, 7, 13, 20).

| # | Writer job / step | Statement | Rows | Hashed | before | off | on |
|---|---|---|---|---|---|---|---|
| 1 | job 1: venue `_genesis` -> `latest` -> `_sync` -> `verify_new` | `SELECT row_hash FROM audit_log WHERE seq=N` | 1 | - | x | x | x |
| 2 | same, `_verify_after` | `SELECT <21 cols> FROM audit_log WHERE seq>N ORDER BY seq LIMIT 256` | 0 | - | x | x | x |
| 3 | job 1 end: `NativeAuditPrefix.publish` | `PRAGMA data_version`; `SELECT row_hash,prev_hash FROM audit_log WHERE seq=N` | 1 | - | | | x |
| 4 | job 2: commit `_commit_pending` -> `_sync` | `SELECT row_hash ... seq=N`; `SELECT <21> ... seq>N LIMIT 256` | 1; 0 | - | x | x | x |
| 5 | `append_pending` -> `head()` | `SELECT seq,row_hash FROM audit_log ORDER BY seq DESC LIMIT 1` | 1 | - | x | x | x |
| 6 | `append_pending` | `INSERT INTO audit_log(<21>) VALUES(N+1, ...)` (+3 BEFORE INSERT trigger programs: audit_gap_free, audit_database_identity, audit_paper_book) | - | - | x | x | x |
| 7 | `append_pending` -> `NativeAuditPrefix.authored` | `PRAGMA data_version`; `SELECT <21 cols> FROM audit_log WHERE seq=N+1` | 1 (seq N+1) | **row N+1** | | | x |
| 8 | job 2 end: `publish` | `PRAGMA data_version`; `SELECT row_hash,prev_hash ... seq=N+1` | 1 | - | | | x |
| 9 | job 3: venue `_install` -> `operation(GENESIS)` -> `_sync` -> `verify_new` | `SELECT row_hash ... seq=N`; `SELECT <21> ... seq>N LIMIT 256`; `... seq>N+1` | 1; 1 (seq N+1); 0 | **row N+1** | x | x | x |
| 10 | same `_consume` -> `read_events` | `SELECT payload_json FROM audit_log WHERE seq=N+1` | 1 | - | x | x | x |
| 11 | job 3 end: `publish` | `PRAGMA data_version`; `SELECT row_hash,prev_hash ... seq=N+1` | 1 | - | | | x |

Totals per commit (identical at every history size):

| | before | off | on |
|---|---|---|---|
| `Work` commit counts | events 1, decoded 1, audit_rows 1 | events 1, decoded 1, audit_rows 1 | events 1, decoded 1, **audit_rows 2** |
| hashed rows (verifier, seq) | (replay `_verify_after` via `verify_new`, N+1) | (replay, N+1) | (authored, N+1), (replay, N+1) |
| audit_log statements, Python level | 10 | 10 | 14 (+1 authored full-row read, +3 publish anchor reads) |
| audit_log statements, native trace | 13 | 13 | 17 (the INSERT appears 4x in every arm: statement + 3 trigger programs) |
| all writer statements | 32 | 32 | 40 (+4 `PRAGMA data_version`, +4 audit reads above) |
| reader connections opened / reader statements | 0 / 0 | 0 / 0 | 0 / 0 |
| prefix after the commit | n/a | available False; owns writer, observer owned, epoch unchanged | available True; committed = authored = verified head = N+1 |

The measured reads before the commit are equal in all arms at every size (latest `{}`, genesis
`{}`, recent decoded 1 with payloads 4..8, batch decoded 3 with payloads 6..10, all within the
checkpoint-gap bounds). Python-level and native traces agree statement for statement (the
native extra 3 are the trigger programs of the one INSERT, identical in all arms). No reader
snapshot runs inside the measured commit, so reader-side `verify_new`/`observe` add nothing
here. Foreign-key probes of `REFERENCES audit_log(seq)` (outbox and mirror inserts) are native
primary-key lookups, unchanged since before be0d82ef9.

## Which row, which columns, why

- Row: exactly `self._authored.sequence + 1`, which equals the row this `append_pending` just
  inserted (the prefix's authored head tracks every append on its owned writer; probe:
  `seqs == [N+1]`, one row, at every size).
- Columns: all 21 `_FIELDS`, i.e. the full row as SQLite stored it.
- Check: the unchanged per-row algorithm `AuditLog._checked_row` (seq continuity, database
  name, `prev_hash` link to the prefix's prior verified head, `ts_ns == ts_utc_ns`, canonical
  payload and payload hash, full row-hash recomputation), after re-checking the owned controls
  (`audit_observer_owned`, schema epoch, `PRAGMA data_version`).
- Why: `publish()` (after the owned writer job, outside the transaction) turns `_authored` into
  the committed prefix head plus its `prev_hash`; `offer()` hands that pair to the actual reader
  snapshot as its verified anchor, so a reader re-verifies only the anchor row and what follows
  instead of the whole chain. Without `authored()` the prefix would only have the replay's
  `_VERIFIED_HEADS`, which this flow advances only one job later and which writer paths with no
  following replay (risk publication, outbox acknowledgements, admin writes) never advance;
  readers would then fall back to full `verify()`. Root's condition forbids removing it, and
  the proof shows no reason to.
- Why the replay hashes the same row again: `_VERIFIED_HEADS` (the replay's own work bound,
  "verified in full order by this writer") is deliberately not fed from the in-transaction
  authored candidate; the two verifiers keep separate trust. That hash is the original
  oracle's 1, unchanged.

## Disposition

Root's conditions for requalification hold: the second read is precisely the single next-row
prefix authentication, constant across all sampled history (and beyond: 8..160), no other
hashed read, measured work not growing. The exact-count oracle is requalified; the product is
untouched (no audit_db.py / writer_thread.py edit, so no PROPOSED_DELTAS for Root).

Test change (ed4fc8d80, tests/unit/paper/test_delta_storage.py only):
- `Work` keeps its exact `counts` (all other tests' work sets unchanged) and adds a separate
  causal account: verifier and seq of every hashed row (`authored` vs `replay`), calls of each
  prefix step (`authored`, `publish`, `observe`) and every statement those steps issue. The
  wrappers never raise (the product swallows errors in prefix steps).
- The test runs two rigs: prefix on, and prefix off via its own `invalidate()`. Each keeps every
  original bound: latest/genesis `{}`, recent decoded 1 and payloads <= gap, batch decoded 3 and
  payloads <= gap + 2, only decoded/payloads in reads, `samples[0] == samples[1]` (24 vs 96).
- Per commit, both arms: `authored` 1 call, `publish` 3 calls. On: hashed rows
  `[("authored", N+1), ("replay", N+1)]` and prefix statements exactly publish(data_version,
  anchor N), authored(data_version, full row N+1), publish(data_version, anchor N+1) x2. Off:
  hashed `[("replay", N+1)]`, no prefix statement. Owned controls (owns writer, observer owned,
  schema epoch unchanged, data_version unchanged) hold in both arms, `available` equals the arm,
  and with the prefix on the published head equals the actual audit head N+1.
- Across arms: off commit `{audit_rows: 1, events: 1, decoded: 1}` (the old oracle), on commit
  `{audit_rows: 2, events: 1, decoded: 1}`, every other sampled and per-target read count equal.

Not proposed as part of this repair (a separate design decision under the audit_db/Writer lease,
not a regression fix): letting `authored()` also advance `_VERIFIED_HEADS` would drop the
replay's second hash of the same row, but it merges the replay's committed-order trust bound
with an in-transaction candidate; nothing in this proof requires it.

## Checks on ed4fc8d80

- ruff check, ruff format --check, mypy --strict (project config, worktree src): clean.
- Docker legs, scope tests/unit/paper + tests/unit/store (lesson 17: the only changed module is
  this test file, imported by no other module; tests/unit/store added as the package of the
  instrumented audit_db/connection classes):
  - DSA-A-ed4fc8d80: GREEN, 1090 passed (pytest-A 319 s), receipt PROVEN_CLEAN_AND_UNCHANGED
    (.cache/integration/receipts/DSA-A-ed4fc8d80.json).
  - DSA-B-ed4fc8d80: GREEN, 1090 passed (pytest-B 304 s), receipt PROVEN_CLEAN_AND_UNCHANGED
    (.cache/integration/receipts/DSA-B-ed4fc8d80.json).
  - Docker snapshot 2213 files = 2211 tracked + the linked worktree's `.git` pointer file and
    `.claude/settings.local.json` (the known fixed offset).
- Two legs used of the allowed three; the two probe runs were diagnostic only.
- Not done here and still required: the whole TRAIN6D gate stays RED on the original test
  (retained); a successor train carrying ed4fc8d80, its full gate and router legs, and the
  batch review decide acceptance. No GREEN or merge claim from this focused repair.
