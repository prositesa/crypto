# Step 1b - AR-VP-01, AR-VP-02, AR-VP-03 (SQLite single-writer reading and the two routes to PASS)

STATUS NOTE 2026-10-09 (close-out documentation pass): AR-VP-02, marked NOT RUN below (the summary table and section 5), was RUN later the same day after the user's closing answer allowed the one sqlite.org download. Result: PASS on a private runtime with SQLite 3.53.4 (the Store grades PASS there; the project `.venv` and `C:/Python314` stay at 3.50.4, grade WARN); NOT adopted; the embeddable package and the install-manager layouts were not tested. The record is `ar-vp02-result.md`; the text below is kept as it stood. SQLAlchemy 2.1.4 named in section 6 was PIN MOVED 2026-10-09 per D2 to 2.1.3 (`pin-moves.md`); the apsw measurement itself is unchanged.

Date: 2026-10-09. Author: storage engineer (Step 1b). Source questions: `ARCHITECTURE.md` AR-RV-07, AR-D-07, AR-T-04, `README.md` RD-RV-03 and RD-Q-47. Machine: this PC (Windows 11 Pro 10.0.26300, NTFS `C:`), CPython 3.14.6, stdlib SQLite 3.50.4.

| Item | Result |
|---|---|
| **AR-VP-01** (a `mode=ro` + `query_only` connection cannot checkpoint or change the main file, and still reads while the writer commits) | **PASS** as written, measured. Two findings change how SW-2 is implemented (section 3.9). `ar_vp01_pass` = true |
| **AR-VP-02** (private runtime with the sqlite.org `sqlite3.dll`) | **NOT RUN.** The DLL is a download that RD-Q-01 does not allow. Grade stays WARN (RD-Q-47) |
| **AR-VP-03** (`apsw` route) | **Measured** in a throwaway venv from a hash-pinned PyPI wheel; not added to the project. Reaches grade PASS on its own bundled SQLite 3.53.4 but is not a drop-in (section 6). Not adopted in Step 1b |

Everything below was executed on 2026-10-09 unless it says NOT RUN. Scratch runners and raw JSON: `.cache/store-probe/` and `.cache/apsw-throwaway/` (git-ignored). The executable form of AR-VP-01 is `tests/unit/store/test_ar_vp01.py` (9 tests, lab helpers in `ar_vp01_lab.py`), `test_reader.py`, `test_fault_kill.py` and `test_single_writer.py`.

## 1. Method (AR-VP-01)

* "Writer": a plain `sqlite3` connection (no Store code, so the result is about SQLite and not about our wrapper) with `journal_mode=WAL` and `wal_autocheckpoint=0`, 200 rows of 100 bytes committed in one transaction. The committed rows therefore live only in the `-wal` file (main file 4096 bytes, WAL 41,232 bytes).
* "Reader": `file:///...?mode=ro` with `PRAGMA query_only=ON` (and, as a variant, without it). It then runs `PRAGMA wal_checkpoint(PASSIVE|FULL|RESTART|TRUNCATE)`.
* Before and after every attempt: SHA-256 and size of the main file and of the `-wal` file. A change of the hash of either file counts as "changed".
* Contrast: a read-write connection with `query_only=ON`.
* Same experiment again on a second SQLite (3.53.4 bundled in apsw, section 6).

## 2. Results at a glance

| Question | Measured answer |
|---|---|
| Can a `mode=ro` (+ `query_only`) handle change the main file? | **No.** 8 handles (4 modes x with/without `query_only`), sequentially and 8 at once: main file hash `5c9dec1886cc01f5...` (4096 bytes) and WAL (41,232 bytes) identical before and after, every time |
| Can it checkpoint? | **No**, but it does not refuse cleanly: SQLite answers `SQLITE_IOERR_WRITE` ("disk I/O error") after about 1.46 s, or, when another handle is attempting the same, `(busy=1, -1, -1)` at once. The handle keeps reading afterwards (200 rows) |
| Does `query_only` alone stop a checkpoint? | **No.** A read-write handle with `query_only=ON` checkpointed and changed the main file (4096 -> 32,768 bytes) and `TRUNCATE` emptied the WAL (41,232 -> 0). Only `mode=ro` stops it |
| Does it read while the writer commits? | **Yes.** After each of 5 commits the reader saw the new count (201..205); a read snapshot stayed at 205 while 3 more commits landed, the writer was never blocked, and the next read after `COMMIT` saw 208 |
| Does closing the last read-only handle damage the WAL? | **No.** Writer closed without checkpoint (`NO_CKPT_ON_CLOSE`), one `mode=ro` open/read/close: main file and WAL byte-identical (WAL hash `41573f54395e5fcc...`, 41,232 bytes), `-shm` still present |
| Does the failed attempt hinder the writer? | **Yes, once, for about 1.5 s** (section 3.7), without error or loss. This is why the Store never lets a read-only handle issue `wal_checkpoint` |

## 3. AR-VP-01 measurements in detail

### 3.1 Read-only handles, one at a time (fresh database each, 200 rows in the WAL)

| Handle | Checkpoint mode | Outcome | Seconds | Main changed | WAL changed | Reader still reads | Writer `PASSIVE` checkpoint afterwards (busy, log, done) |
|---|---|---|---|---|---|---|---|
| `mode=ro` + `query_only` | PASSIVE | `OperationalError SQLITE_IOERR_WRITE` | 1.47 | no | no | 200 | (0, 11, 11) |
| `mode=ro` + `query_only` | FULL | same | 1.47 | no | no | 200 | (0, 11, 11) |
| `mode=ro` + `query_only` | RESTART | same | 1.46 | no | no | 200 | (0, 11, 11) |
| `mode=ro` + `query_only` | TRUNCATE | same | 1.46 | no | no | 200 | (0, 11, 11) |
| `mode=ro` | PASSIVE | same | 1.47 | no | no | 200 | (0, 11, 11) |
| `mode=ro` | FULL | same | 1.48 | no | no | 200 | (0, 11, 11) |
| `mode=ro` | RESTART | same | 1.51 | no | no | 200 | (0, 11, 11) |
| `mode=ro` | TRUNCATE | same | 1.48 | no | no | 200 | (0, 11, 11) |

`journal_mode=DELETE` from a read-only handle fails with `SQLITE_IOERR_LOCK`; an `INSERT` fails with `SQLITE_READONLY` ("attempt to write a readonly database") at once (probe `p2.py`).

### 3.2 Contrast: read-write handle with `query_only=ON`

| Mode | Result row | Main file | WAL |
|---|---|---|---|
| PASSIVE | (0, 10, 10) | changed, 4096 -> 32,768 bytes (`5c9dec1886cc01f5` -> `c5695804dda4d7d4`) | unchanged (41,232) |
| FULL | (0, 10, 10) | changed, same hash | unchanged |
| RESTART | (0, 10, 10) | changed, same hash | unchanged |
| TRUNCATE | (0, 0, 0) | changed, same hash | **truncated to 0 bytes** |

`test_ar_vp01_query_only_alone_does_not_stop_a_checkpoint` pins this: if a future SQLite changes it, the test fails and SW-2 must be re-read.

### 3.3 Eight read-only handles at once (threads, one database)

Files unchanged. Seven handles answered `(1, -1, -1)` (busy) in 0.01 s, one answered `SQLITE_IOERR_WRITE` after 1.46 s. Which handle gets which answer varies from run to run; the test accepts the family "an error, or busy/zero frames" and asserts what matters, that the files do not change and every handle still reads 200 rows.

### 3.4 Reads while the writer commits

Counts seen by a `mode=ro` + `query_only` reader after each of 5 writer commits: 201, 202, 203, 204, 205. With a read transaction open (`BEGIN`), 3 more commits: the snapshot still reads 205; the writer's `PASSIVE` checkpoint then does part of the work (busy 0, log 18, done 15) because the open snapshot pins the rest; after the reader's `COMMIT` it reads 208. Readers and the writer do not block each other (DB-01).

### 3.5 Last read-only handle after a writer that left the WAL behind

Writer closed with `SQLITE_DBCONFIG_NO_CKPT_ON_CLOSE` (WAL and `-shm` stay). One `mode=ro` handle opened, read 200 rows, closed. Before and after: main `5c9dec1886cc01f5` (4096), WAL `41573f54395e5fcc` (41,232): identical. The WAL was neither checkpointed away nor deleted.

### 3.6 A writer killed for real (helper process, `TerminateProcess` on the real interpreter)

(`test_fault_kill.py`; numbers from `.cache/store-probe/evidence_crash.py`.) The helper opens `core.db` through the Store, commits three rows and leaves a fourth in an open transaction.

| Moment | Observation |
|---|---|
| alive | WAL 20,632 bytes, main 4096 bytes, lock record `{"pid":38252,...}` |
| after kill | WAL still there (20,632 bytes, hash `20cb11ac2f9e059a`), `-shm` still there, lock record still there (stale) |
| one `mode=ro` open through the Store, read, close | rows `committed-0..2` returned (recovered from the WAL by a read-only handle), uncommitted row absent; main hash `5c9dec1886cc01f5` and WAL hash `20cb11ac2f9e059a` unchanged; WAL not deleted |
| next writer open (no waiting) | succeeded; `previous_exit_unclean` = true, previous holder pid 38252; 3 rows; `PRAGMA integrity_check` = ok; grade WARN |
| after clean close | `core.db` and the blank `core.db.writer-lock` only (WAL and `-shm` removed by the last connection) |

### 3.7 A failed read-only checkpoint while the writer commits

Five repetitions (`evidence_stall.py`): the writer commits in a tight loop while a `mode=ro` + `query_only` handle in another thread runs `wal_checkpoint(TRUNCATE)`.

| Run | Attempt (s) | Writer commits ok | Errors | Rows found / expected | `integrity_check` | Median commit | Slowest commit |
|---|---|---|---|---|---|---|---|
| 1 | 4.09 | 991 | 0 | 1191 / 1191 | ok | 2.2 ms | **1487 ms** |
| 2 | 4.33 | 983 | 0 | 1183 / 1183 | ok | 2.3 ms | **1472 ms** |
| 3 | 6.94 | 2262 | 0 | 2462 / 2462 | ok | 2.4 ms | 16 ms |
| 4 | 4.24 | 931 | 0 | 1131 / 1131 | ok | 2.4 ms | **1520 ms** |
| 5 | 1.59 | 37 | 0 | 237 / 237 | ok | 2.4 ms | **1483 ms** |

In four of five runs exactly one writer commit stalled for about 1.5 s (the engine's retry loop on the failed write), nothing was lost and the database stayed sound. The WAL-reset bug needs two connections that write or checkpoint at the same instant (AR-D-07); a stray checkpoint attempt from a reader is exactly such an attempt, which the experiment shows is not free. Whether it could ever reach the bug was NOT tested (it would need the bug's timing window and is outside Step 1b).

### 3.8 SW-3: how a backup may read the source through a read-only handle

| Handle | `VACUUM INTO 'copy.db'` | `Connection.backup()` |
|---|---|---|
| `mode=ro` | ok (200 rows copied) | ok (200 rows) |
| `mode=ro` + `query_only` | `SQLITE_READONLY` | ok (200 rows) |

So a backup (a later phase, DP section 9) must use the online backup API on the read-only handle, or `VACUUM INTO` on the writer or on a `mode=ro` handle without `query_only`. The read-only authorizer of the Store refuses `VACUUM` and `ATTACH` on purpose; the backup API is not SQL and is not affected. Pinned by `test_ar_vp01_sw3_backup_sources`.

### 3.9 What AR-VP-01 changes in the code

1. **`mode=ro` is mandatory for every non-writer opener**; `query_only` is an addition, never a substitute (3.2).
2. **The Store adds a deny-by-default authorizer to every read-only handle** (`trader/store/authorizer.py`): a `wal_checkpoint` is refused before the engine acts, with `ReadOnlyViolationError`, instead of costing 1.4 s, answering `disk I/O error` and possibly stalling the writer (3.1, 3.7). `Store.verify_handles()` probes that refusal at start for every reader (SW-2).
3. The writer is the only handle with a `checkpoint()` method.
4. Reading `PRAGMA journal_mode` is allowed on a reader; setting it is not. A reader refuses a database that is not in WAL mode (`PRAGMA_MISMATCH`).

AR-VP-01 does not prove the WAL-reset bug unreachable; it supports the design reading of AR-D-07 ("the bug cannot be reached while exactly one connection per database file ever writes or checkpoints") for the read-only side. The exclusivity of the write side rests on the writer lock (section 4).

## 4. The writer lock on Windows (SW-1, SW-5), measured

`trader/store/writer_lock.py` locks one byte of `<database>.writer-lock` with `msvcrt.locking`.

| Measurement | Result |
|---|---|
| second acquire while held, same process, new file handle | refused (`PermissionError`, errno 13); the lock belongs to the handle. After the first closes: acquirable |
| second acquire while a live other process holds it | refused with the holder's pid read from the record |
| killed holder, then immediate non-waiting acquire, waiting on the dead **interpreter's** process object (200 repetitions) | acquired on the first attempt 200 of 200 |
| killed holder, killing only the venv launcher `python.exe` (the interpreter that holds the lock is a child with another pid) | first attempt succeeded 143 of 200; the rest needed 2 to 6 attempts (milliseconds). The interpreter was still dying (inference: the launcher's job object ends it asynchronously); this is not the OS releasing locks late |
| `acquire(wait_for_dead_holder=True)` against a live holder | refused after 9.05 s (the C runtime's ten attempts, one second apart); against a dead holder it returned at once |

Consequences: stale lock files never block a start; the Store needs no cleanup code; the tests terminate the real interpreter by pid (reported by the helper) and wait on its process object instead of sleeping. `wait_for_dead_holder` is kept as the documented defence for the Win32 caveat ("the time it takes to unlock depends upon available system resources"); the default is to refuse at once (the Task Scheduler restart interval of 60 s, `runtime.restart.interval_s`, covers it in production).

**Linux port (task L3, 2026-10-15).** The product is Linux only since 2026-10-15; the table above is the Windows history. `writer_lock.py` now takes `fcntl.flock(LOCK_EX | LOCK_NB)` on the whole sidecar, the sibling of the database file, opened `O_RDWR | O_CREAT | O_NOFOLLOW | O_CLOEXEC` with mode 0600; `verify_still_held` opens the sidecar only (read-only, never the database file) and first checks that it is still the locked file. The kernel releases a `flock` lock with the last descriptor of its open file description, which is part of a killed holder's death and happens before the death is reported. Never `lockf` or `F_SETLK`: those locks belong to the process, so a second writer object of the same process would be granted and any close of a descriptor of the file drops them. `wait_for_dead_holder` is ten attempts one second apart on an injected waiter (no sleep). The helper processes are killed with SIGKILL and awaited through a pidfd. Evidence: `tests/unit/store/test_writer_lock.py` (a second handle of the same process is refused; `/proc/locks` lists exactly one FLOCK WRITE on the sidecar; closing another descriptor of the sidecar keeps the lock against another process; SIGKILL of the holder frees it at once; a child started with every inheritable descriptor holds nothing; bounded waits), `test_single_writer.py` and `test_fault_kill.py`, in both legs of the Linux gate; the mutation checks of the task's handoff.

## 5. AR-VP-02 - private runtime with the sqlite.org `sqlite3.dll`: **NOT RUN**

Reason: it needs the file `sqlite-dll-win-x64-*.zip` from sqlite.org (published SHA3-256, ARCHITECTURE AR-D-07). That is a download other than a PyPI wheel; RD-Q-01 allows nothing else in Step 1b without a new explicit yes (README RD-Q-47: "the Phase 1b attempt of AR-VP-02 is NOT RUN"). Replacing the DLL of the system Python would also be a change to installed software, which the scope law forbids. Nothing was downloaded, no Python was copied or modified.

What was read (local, read-only) so that a later run can start from facts:

* The engine is a separate file: `C:\Python314\DLLs\sqlite3.dll`, 1,584,864 bytes, FileVersion 3.50.4.0, Authenticode valid, SHA-256 `3557565665E608CD24726730E52690A131EFCB0E2D5090337B2E05FB89D49C76`. `C:\Python314\DLLs\_sqlite3.pyd` (132,832 bytes) holds the import name `sqlite3.dll` (details in `vp07-sqlite.md` section 2.3).
* So the replacement would be: a private copy of the runtime (venv home or embeddable package) whose `sqlite3.dll` is the sqlite.org build, after checking the published hash; then `import sqlite3`, WAL, STRICT, authorizer, `setconfig`, a SQLAlchemy Core smoke test, and the install-manager layout question. None of that was done.
* The Store already needs no change for it: it measures `sqlite3.sqlite_version` at every start and would grade PASS on 3.51.3 or later.

Open decision for the user (needs a new explicit yes): download the DLL for this one experiment, yes or no (README RD-Q-47 branch "if it passes, require PASS before GO LIVE").

## 6. AR-VP-03 - `apsw` route: measured in a throwaway venv

**What was installed and where.** A throwaway virtual environment `C:/Users/NSDAA/CRYPTO/.cache/apsw-throwaway/venv` (created with `C:/Python314/python.exe -m venv`, no system site-packages) and nothing else. The project environment, `pyproject.toml` and both lock files were not touched. Install command: `python -I -m pip install --isolated --no-cache-dir --no-deps --disable-pip-version-check -r requirements-throwaway.txt` with `--only-binary=:all:` and `--require-hashes` in the file:

| Wheel (PyPI) | Size | SHA-256 enforced by pip |
|---|---|---|
| `apsw-3.53.4.0-cp314-cp314-win_amd64.whl` | 3.3 MB | `13bd0c01cada861ce9cd4a09ff36c5a245185477c5fe6ce52d266c46e69f76e5` (the digest PyPI's index advertised in `pip install --dry-run --report`; pip verified the downloaded file against it) |
| `sqlalchemy-2.1.4-cp314-cp314-win_amd64.whl` | 2.4 MB | `080f8d853aac5bb5620f0ae6f46527397cf18dce0ec2b478b478469ef3cae2c4` (the project's own lock entry) |
| `typing_extensions-4.16.0-py3-none-any.whl` | 45 kB | `481caa481374e813c1b176ada14e97f1f67a4539ce9cfeb3f350d78d6370c2e8` (the project's own lock entry) |

The version 3.53.4.0 is the one ARCHITECTURE AR-D-07 names. Measurements ran with `python -I measure_apsw.py` inside that venv (raw: `.cache/apsw-throwaway/apsw_result.json`).

| Question (AR-RV-07) | Measured answer |
|---|---|
| Does the cp314 wheel bundle SQLite? Which version? | **Yes**: `apsw.using_amalgamation` is true, the engine is compiled into `apsw/__init__.cp314-win_amd64.pyd` (2,454,528 bytes). `apsw.sqlite_lib_version()` = **3.53.4** (source id `2026-07-24 19:02:57 bf7c7f30...`), while the stdlib `sqlite3` of the same interpreter is 3.50.4. 3.53.4 >= 3.51.3: **grade PASS** under AR-D-07 without needing the invariants |
| Authorizer? | Yes: `Connection.authorizer = callback` (also `set_authorizer`); a callback returning `SQLITE_DENY` makes a statement fail with `apsw.AuthError: not authorized` |
| DBCONFIG? | Yes: `Connection.config(apsw.SQLITE_DBCONFIG_DEFENSIVE, 1)` reads back 1, `config(apsw.SQLITE_DBCONFIG_TRUSTED_SCHEMA, 0)` reads back 0 |
| WAL, pragmas, STRICT? | Yes: `Connection.pragma("journal_mode", "wal")` = `wal`; STRICT tables work |
| AR-VP-01 on this newer engine | Same result as 3.50.4: `mode=ro` + `query_only`, four checkpoint modes: `IOError: disk I/O error` after 1.43 to 1.47 s, main file and WAL unchanged, handle still reads 200 rows. Read-write + `query_only` `TRUNCATE`: main file changed, WAL 41,232 -> 0 bytes. So SW-2 needs `mode=ro` and the authorizer there too |
| SQLAlchemy Core through its DB-API module? | **No usable DB-API module.** `apsw` has no `apilevel`, `paramstyle`, `threadsafety` or `connect`, and 3.53.4.0 ships no `apsw.dbapi`; SQLAlchemy 2.1.4 has no apsw dialect (`sqlalchemy.dialects.sqlite.apsw` is not importable, the dialect registry has none). `create_engine("sqlite:///x.db", module=apsw)` fails with `AttributeError: 'APSWModule' object has no attribute 'paramstyle'`. Using Core with apsw would need our own DB-API adapter or a third-party dialect; neither was built or measured |
| What else is in the wheel? | `apsw/sqlite_extra_binaries/` with 55 files (38 DLLs of loadable SQLite extensions, 16 `sqlite3_*.exe` command-line tools and a README, 2.5 MB) next to the Python files. None was executed or loaded. A supply-chain point for SECURITY section 11 |

**Reading.** The apsw route gives a PASS grade on its own, newer engine, but it is not drop-in: the Store (`connection.py`, `runtime_facts.py`, the authorizer, errors) is written against stdlib `sqlite3`; adopting apsw means a second driver backend behind the repository interface, a Core adapter (no DB-API), a new C-extension dependency with bundled executables in the `core` lock group, and a human-approved addition (SC section 11). The grade function, the writer lock, the invariants and the tests of the lock/grade do not change. Not added to `pyproject.toml`, the locks, or any import. The throwaway venv is deleted at the end of the step; the requirements file, the report and the raw results stay in `.cache/apsw-throwaway/`.

## 7. Repeat

What a clean checkout can repeat (review findings F10 and SWSC-13): only the pytest forms. They re-assert the pass conditions of AR-VP-01 and of the Store behaviour, not every number printed above (the 1.4 s retry, the contrast case of a read-write handle with `query_only`, the byte counts and hashes of sections 3.1 to 3.8 are not asserted by any test).

```text
PY = C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe
PY -m pytest tests/unit/store -p no:cacheprovider -q                    # the Store tests (the count grows with the tree)
PY -m pytest tests/unit/store/test_ar_vp01.py -p no:cacheprovider -q    # AR-VP-01 only
```

What a clean checkout cannot repeat: the scratch runners `.cache/store-probe/evidence_ar_vp01.py` (the section 3.1 to 3.8 numbers), `evidence_stall.py` (section 3.7), `evidence_crash.py` (section 3.6) and `evidence_vp07.py` (`vp07-sqlite.md`), and the apsw measurements of section 6 (`.cache/apsw-throwaway/`, the venv is deleted). They sit under `.cache/`, which is git-ignored, so they are not part of the repository and are not carried by a checkout. They were not moved into `tools/` because `tools/` is empty in Step 1b by its own README (the first probe runners arrive with Phase 2). The numbers above are therefore recorded results of one run on this PC, reproducible only by someone who re-writes those runners from the sections above.

## 8. What is NOT shown

* Nothing was measured on a different Windows version, an SSD other than this PC's, a network or removable volume (the Store refuses those, `volume.py`), or under antivirus load. The 1.4 s retry of a failed read-only write is the SQLite Windows VFS behaviour observed here; its exact length is not asserted by any test.
* The WAL-reset bug itself was not reproduced; AR-VP-01 only measures what a read-only handle can and cannot do.
* Power-loss durability of `synchronous=FULL` on this SSD (DB-10) was not tested.
* AR-VP-02: NOT RUN (section 5). The apsw SQLAlchemy question is answered only as far as "no DB-API module, no dialect".
