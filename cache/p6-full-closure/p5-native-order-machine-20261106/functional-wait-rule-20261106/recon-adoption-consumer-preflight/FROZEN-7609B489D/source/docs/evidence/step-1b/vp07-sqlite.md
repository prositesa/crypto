# Step 1b - VP-07: the SQLite release of this interpreter, measured, recorded and graded

STATUS NOTE 2026-10-09 (close-out documentation pass): the measurement below is unchanged and still true for the project `.venv` and `C:/Python314` (SQLite 3.50.4, grade WARN). Section 6 says AR-VP-02 was NOT RUN; it was run later the same day with the user's one allowed download and PASSED on a private runtime with SQLite 3.53.4 (the literal VP-07 command prints 3.53.4 there and the Store grades PASS), NOT adopted (`ar-vp02-result.md`).

Date: 2026-10-09. Author: storage engineer (Step 1b). Scope: read-only measurement of the SQLite engine behind `import sqlite3` in the project interpreter, plus the graded record the `Store` produces from it. No network was used for anything in this file. Exit key of AR-P-01: `vp07_recorded`.

## 1. What VP-07 asks and how it is read

`research/runtime.md` VP-07: `python -I -c "import sqlite3; print(sqlite3.sqlite_version)"` is at least 3.51.3 or in the 3.50.7 / 3.44.6 backport lines; check that `Connection.setconfig` and the authorizer API exist in 3.14 (resolves RV-13 and RV-14). `ARCHITECTURE.md` AR-RV-01 reads VP-07 for this project as "a recorded and graded measurement" (AR-D-07), not as a pass only on a fixed release, because this PC's Python bundles an affected release (AR-T-04, RD-Q-47: WARN with the single-writer invariants enforced and tested).

Result: **the measurement is recorded (this file), the release is graded WARN `WAL_RESET_EXPOSURE`, and all five single-writer invariants are verified or build-verified. `vp07_recorded` = true.** The literal VP-07 condition "fixed release" is NOT met on this PC; that is the documented, accepted state, not a pass.

## 2. Measurements (2026-10-09, executed)

All commands ran with `C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe` unless stated. Raw output of the runner: `.cache/store-probe/vp07_result.json` (untracked scratch; produced by `.cache/store-probe/evidence_vp07.py`, which calls `trader.store.collect_runtime_facts()` and a real `Store`).

### 2.1 The literal VP-07 command

| Interpreter | `python -I -c "import sqlite3; print(sqlite3.sqlite_version)"` |
|---|---|
| project venv (`.venv`, CPython 3.14.6) | `3.50.4` |
| system Python (`C:/Python314/python.exe`, 3.14.6) | `3.50.4` |

3.50.4 is in the 3.50 line below the backport 3.50.7: an affected release (WAL-reset bug, present in 3.7.0 through 3.51.2). It agrees with AR-T-04 (measured 2026-10-09 by the architecture pass).

### 2.2 Engine facts and the APIs the Store needs (`collect_runtime_facts()`)

| Fact | Value |
|---|---|
| `sqlite3.sqlite_version` | 3.50.4 |
| `sqlite_source_id()` | `2025-07-30 19:33:53 4d8adfb30e03f9cf27f800a2c1ba3c48fb4ca1b08b0f5ed59a4d5ecbf45e20a3` |
| DB-API `sqlite3.threadsafety` | 3 (serialized); compile option `THREADSAFE=1` |
| `Connection.setconfig` / `getconfig` / `set_authorizer` exist | yes / yes / yes (RV-14 closed for 3.14.6) |
| `SQLITE_DBCONFIG_DEFENSIVE` set to on, read back | on (round trip works) |
| `SQLITE_DBCONFIG_TRUSTED_SCHEMA` set to off, read back | off (round trip works) |
| An authorizer returning `SQLITE_DENY` stops a statement | yes (`SQLITE_AUTH`) |
| STRICT tables accepted (needs 3.37.0, DB-08) | yes |
| compile options | 43 reported; `DEFAULT_WAL_AUTOCHECKPOINT=1000`, `DEFAULT_SYNCHRONOUS=2`, `DEFAULT_WAL_SYNCHRONOUS=2`, `ENABLE_MATH_FUNCTIONS`, `ENABLE_FTS5`, `OMIT_AUTOINIT`, `THREADSAFE=1`, `MUTEX_W32` |

Consequence for the code: `DEFENSIVE` on and `TRUSTED_SCHEMA` off are applied to every Store connection (DB-06) and read back; a missing API refuses the open (`SQLITE_API_MISSING`).

### 2.3 Where the engine lives (read-only file facts, nothing changed, nothing downloaded)

| File | Size | SHA-256 | Version / signature |
|---|---|---|---|
| `C:\Python314\DLLs\sqlite3.dll` | 1,584,864 bytes | `3557565665E608CD24726730E52690A131EFCB0E2D5090337B2E05FB89D49C76` | FileVersion 3.50.4.0, Authenticode Valid, written 2026-06-10 |
| `C:\Python314\DLLs\_sqlite3.pyd` | 132,832 bytes | `B0C4EDFF6D60F300373EC929AB915F95EE601BF167E04D28E4E9E28A8E536FE0` | FileVersion 3.14.6, Authenticode Valid |

`_sqlite3.pyd` contains the import name `sqlite3.dll`. The engine is therefore a separate DLL beside the extension module, which is the layout AR-VP-02 would have to replace (see `ar-vp-experiments.md` section 5). That CPython's 3.14 branch pins `sqlite-3.50.4.0` in `PCbuild/get_externals.bat` is taken from AR-T-04 (read 2026-10-09 by the architecture pass); it was NOT re-read in this step (no network).

## 3. The recorded grade (a real `Store`, `core.db` + `market.db` writers, one reader)

`Store.grade()` returned (JSON form of `SqliteGradeRecord.to_audit_payload()`, host clock):

| Field | Value |
|---|---|
| version | `3.50.4` |
| grade | **WARN** |
| label | `WAL_RESET_EXPOSURE` (GL 1.10, DP-HC01) |
| fixed_release | false |
| planned_writers_per_file | 1 |
| ts_utc_ns | 1791538194265600200 (2026-10-09T09:29:54Z) |
| reason | SQLite 3.50.4 is an affected release (WAL-reset bug, fixed in 3.51.3, 3.50.7 and 3.44.6); all single-writer invariants verified |

| Invariant | Status | Evidence in the record |
|---|---|---|
| SW-1 | VERIFIED | 2 read-write connections, at most one per file, each bound to its OS-level writer lock (re-probed through a second handle), pragmas read back |
| SW-2 | VERIFIED | 1 read-only connection: `mode=ro`, `query_only` on, the authorizer refuses `wal_checkpoint` (probed) |
| SW-3 | BUILD_VERIFIED | the Store has no second read-write opener; test `test_single_writer.py::test_only_the_store_opens_databases` |
| SW-4 | BUILD_VERIFIED | `trader_shim`, `trader_harness`, `trader_lab` import no database module; test `test_single_writer.py::test_satellite_packages_import_no_database_module` (and the import-linter contract "SW-4" of the boundary agent) |
| SW-5 | VERIFIED | every writer lock of the process is held; a maintenance tool cannot take it while core runs |

Pragmas read back on the `core.db` writer: `journal_mode=wal`, `synchronous=2` (FULL), `foreign_keys=1`, `busy_timeout=5000`, `wal_autocheckpoint=1000`, `trusted_schema=0`. `market.db` is `synchronous=1` (NORMAL). The values are those of GL 1.10 and `runtime.md` 9.2.

Honest limits of this record:

* SW-3 and SW-4 cannot be re-checked by a running process. The runtime marks them `BUILD_VERIFIED` on the strength of the named CI tests; if those tests were not run for the build in use, the WARN is only as good as that assumption. The grade function treats `BUILD_VERIFIED` as verified (AR-D-07 "Enforcement": a CI test plus a start-time check of core's own handles).
* "Each start writes the measured version and the grade to `audit_log`" (AR-D-07): the audit chain does not exist in Step 1b. The Store returns the record (`Store.latest_grade`, `SqliteGradeRecord.to_audit_payload()`); the `Audit` writer of a later phase stores it. NOT DONE here.
* RV-13 stays open for later 3.14.x builds (another build may bundle another release); the Store re-measures at every start, so the record is per start.

## 4. Grade table, executed (`tests/unit/store/test_grade.py`, 100 tests)

The expected values below are written from AR-D-07; the property tests use an independent oracle (component-wise comparison) and 4 properties (fixed set, full grade table over all statuses and planned writer counts, parse round trip, patch monotonicity inside the 3.50 and 3.44 lines).

| Release | Fixed? | Grade with all invariants verified |
|---|---|---|
| 3.50.4, 3.50.6 | no | WARN |
| 3.50.7, 3.50.8 | yes (3.50 backport) | PASS |
| 3.51.0, 3.51.2 | no | WARN |
| 3.51.3, 3.52.0, 3.53.4, 4.0.0 | yes | PASS |
| 3.44.5 | no | WARN |
| 3.44.6, 3.44.7 | yes (3.44 backport) | PASS |
| 3.45.0, 3.46.1, 3.49.9, 3.43.9, 3.37.0, 3.7.0 | no | WARN |
| unreadable (`None`, empty, `garbage`, `3.50`, `v3.50.4`, non-ASCII digits) | | BLOCKER |

Also tested: an affected release with one invariant UNVERIFIED or VIOLATED (each of SW-1..SW-5) is BLOCKER; with a second writer or checkpointer planned it is BLOCKER; on a fixed release neither matters (PASS); an incomplete, duplicated or unknown invariant report is BLOCKER; `BUILD_VERIFIED` counts as verified.

Two additions beyond the AR-D-07 table, both fail-closed and recorded here as deviations:

1. A release below 3.37.0 is refused with `SQLITE_TOO_OLD` (the schema is STRICT, DB-08). It is not a grade row; it is a separate refusal before anything is opened.
2. Unparsable versions include ones `int()` would accept (non-ASCII digits); only `[0-9]` components are read.

## 5. Executable form

| Test | What it proves |
|---|---|
| `test_vp07.py::test_vp07_literal_command_prints_the_version_the_store_measures` | the literal VP-07 command, run in a `-I` subprocess, equals what the Store measures |
| `test_vp07.py::test_vp07_apis_the_store_needs_exist`, `..._dbconfig_and_authorizer_actually_work` | RV-14: APIs exist and work |
| `test_vp07.py::test_vp07_the_recorded_grade_follows_the_measured_release` | PASS on a fixed release, WARN otherwise, with the label and the invariant statuses, timestamp from the injected clock |
| `test_grade.py` | the table above |
| `test_opener.py` (unreadable version, planned second writer, lost lock, too-old release, wal refused) | the BLOCKER rows end to end: the open is refused, nothing stays open, the writer lock is given back |

Repeat: `C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe -m pytest tests/unit/store/test_grade.py tests/unit/store/test_vp07.py -p no:cacheprovider -q` (passes with `PYTHONUTF8` unset and with `PYTHONUTF8=1`). This pytest form is the only repeatable one from a clean checkout: the runner `.cache/store-probe/evidence_vp07.py` and its raw output `vp07_result.json` are git-ignored scratch and are not in the repository (review finding F10); the recorded run above is a result of one execution on this PC.

## 6. NOT RUN

| Item | Reason |
|---|---|
| Re-reading CPython's `PCbuild/get_externals.bat` or sqlite.org `wal.html` | no network in Step 1b beyond PyPI wheels; AR-T-04 / AR-D-07 values were taken as written |
| Any SQLite other than the stdlib one as the graded engine | AR-VP-02 (DLL download) NOT RUN, AR-VP-03 (apsw) was measured but is not adopted (`ar-vp-experiments.md`) |
| Writing the grade to `audit_log` | no audit chain exists in Step 1b |
