# Step 1b - AR-VP-02: a private runtime with the official sqlite.org `sqlite3.dll`

Date: 2026-10-09. Author: storage engineer (Step 1b close-out). Question: `ARCHITECTURE.md` AR-RV-07 (AR-VP-02), AR-D-07 "Routes to PASS" (b), AR-T-04, Q-AR-06; `README.md` RD-Q-47. Earlier record: `ar-vp-experiments.md` section 5 (NOT RUN) and section 6 (AR-VP-03, the `apsw` route, measured and not adopted). Machine: this PC (Windows 11 Pro 10.0.26300, NTFS `C:`), CPython 3.14.6, traditional installer layout in `C:\Python314`.

## 1. Result at a glance

| Item | Result |
|---|---|
| Authority | The user's closing answer of 2026-10-09 (`spec/readme-answers.md`, last table): "AR-VP-02 ... YES, this one download only". Official site over HTTPS, published hash verified, file kept inside the project, private runtime for grade PASS, any other download means NOT RUN |
| The one download | **DONE.** `https://www.sqlite.org/2026/sqlite-dll-win-x64-3530400.zip`, 1,370,147 bytes, SQLite 3.53.4. SHA3-256 equals the value the download page publishes. Section 3 |
| Private runtime | **BUILT without any further download** (section 5). It imports `sqlite3` and reports **3.53.4**; the sqlite.org DLL is the file the process actually loaded. The system Python was not touched (hashes and timestamps identical before and after) |
| Store grade on the private runtime | **PASS** (version 3.53.4, `fixed_release` true, label none, reason "SQLite 3.53.4 carries the WAL-reset fix; invariants not needed"). On the project `.venv` the same runner still gives WARN `WAL_RESET_EXPOSURE` (control run). Section 6.3 |
| Existing tests on the private runtime | `tests/unit/store`: 489 passed, 1 skipped (the symlink-privilege skip, as before), also with `PYTHONUTF8=1`. VP-07 + single-writer + AR-VP-01 + grade files: 152 passed. Whole suite: **2463 passed, 1 skipped, 0 failed** (same counts as on `.venv`). Section 7 |
| Can the project adopt it? | **Yes, technically, with no change to Store code, to `pyproject.toml` or to any PyPI lock file.** It adds a project-owned runtime directory, one more pinned artifact that is not a PyPI wheel (unsigned), and a changed install story. Section 8. **Not adopted in this pass** |
| NOT RUN | The embeddable package, the Python install manager (MSIX or `%LOCALAPPDATA%` layout), Smart App Control in the ON state, a stress test of mixed engine releases, any run on another PC. Section 9 |

The literal VP-07 condition ("a fixed release") is met **only inside the private runtime**. `.venv` and `C:\Python314` still report 3.50.4 (WARN). The documents (`report.md`, `gates.md`, `ar-vp-experiments.md`, `vp07-sqlite.md`, `ARCHITECTURE.md`, `README.md`) still say "AR-VP-02 NOT RUN"; they are listed in section 10 and were not amended in this pass.

## 2. Network use in this pass (complete list)

| # | What | Host | Size | Allowed by |
|---|---|---|---|---|
| 1 | `GET https://www.sqlite.org/download.html` (read as a page; saved outside the project, in the session scratch directory; the relevant rows are quoted in section 3) | www.sqlite.org | 19,324 bytes | task text (1), the AR-VP-02 yes |
| 2 | `GET https://www.sqlite.org/2026/sqlite-dll-win-x64-3530400.zip` (curl, `--proto =https`, TLS 1.2 or later, `--max-redirs 0`, `--max-filesize 3000000`) | www.sqlite.org | 1,370,147 bytes | the AR-VP-02 yes: the ONE download |
| 3 | `pip install --isolated --no-cache-dir --no-deps --disable-pip-version-check -r requirements-dev.lock` into the new venv `.cache/venv-private`: 59 wheels, wheels only, every file hash-checked (the flags are inside the lock) | the PyPI index and its file host (pip's own requests; the host names were not logged here) | not measured (the venv is 263 MB installed) | RD-Q-01 (PyPI wheels into a project-local venv) |

Nothing else: the editable install of the project ran with `--no-build-isolation --no-deps` and fetched nothing; `venv` creation used the `ensurepip` wheel bundled in the Python Lib folder; the embeddable package and `py install` were not touched. No Binance, provider or other host was contacted.

## 3. The release, the published data, the download

### 3.1 What the download page published (read 2026-10-09 13:55 UTC; `Last-Modified: Fri, 11 Sep 2026 11:09:53 GMT`)

The page offers one release line, **3.53.4** ("Precompiled Binaries for Windows": ARM64, x64, x86 DLLs and tools). There was no choice among releases. 3.53.4 is above the patched series (fixed in 3.51.3, backports 3.50.7 and 3.44.6, AR-D-07), so it is a fixed release. The machine-readable block at the bottom of the page gives, for the x64 DLL:

```text
PRODUCT,3.53.4,2026/sqlite-dll-win-x64-3530400.zip,1370147,deddee963c810d1eeac3ce5e15c7c41da21a1c54d7a39cf54fbf577d2f50de3a
```

The visible row says "DLL for Windows x64, SQLite version 3.53.4", 1.31 MiB, SHA3-256 `deddee96...2f50de3a` (same value). The link target is built by the page's script (`d391('a12','2026/sqlite-dll-win-x64-3530400.zip')`), so the URL is the page host plus that relative path. Platform check: the PC is AMD64, the interpreter is 64-bit.

### 3.2 Downloaded file, verified before anything was extracted

Location: `C:\Users\NSDAA\CRYPTO\.cache\sqlite-dll\` (a new, empty directory; git-ignored). Response: `HTTP/1.1 200 OK`, `Content-length: 1370147`, `Last-Modified: Fri, 11 Sep 2026 11:09:53 GMT` (kept in `download-headers.txt`).

| Check | Result |
|---|---|
| Size | 1,370,147 bytes = the published size |
| SHA3-256 (Python `hashlib`, run with `-I`) | `deddee963c810d1eeac3ce5e15c7c41da21a1c54d7a39cf54fbf577d2f50de3a` = the published value |
| SHA-256 of the archive (computed here, for the project's own pin record) | `8b959b7eff4a81f6a62fc3468f9273e5cfe78d4a927e62215aed231b654fb104` |
| Members | exactly two: `sqlite3.dll` (3,285,504 bytes, dated 2026-07-25 02:33:08) and `sqlite3.def` (8,722 bytes); the extraction code refuses any other name; `testzip()` clean |
| Extracted to | `.cache/sqlite-dll/extracted/` (a second new, empty directory), by reading each member and writing it under a fixed name (no path from the archive is used) |
| SHA-256 of the extracted DLL | `ab57d0437795ecc757cb693f32ea224173fa9856594d95cfa6b5033e645cd1ec` (`sqlite3.def`: `a93b7867cc1fdb4e1dd0d4eef727cf910fe9f2bb6cd612d933744add1fa7f11b`) |
| Negative test | one bit flipped in a copy of the archive: the check printed `HASH OR SIZE MISMATCH - not extracting`, exit 1, nothing extracted. The check can fail |

What the hash does and does not prove: the hash and the file are published by the same site over HTTPS. It protects against corruption and transport errors; it does not protect against a compromise of sqlite.org itself. One independent cross-check exists: the DLL reports `sqlite_source_id()` = `2026-07-24 19:02:57 bf7c7f30031888f4e796e429ab3978879485813aaca6f641c7b33e4e09459bcc`, identical to the source id of the SQLite 3.53.4 that the PyPI `apsw` 3.53.4.0 wheel bundles (`ar-vp-experiments.md` section 6; raw `.cache/apsw-throwaway/apsw_result.json`). Two channels, one source check-in; that says nothing about whether the binary bytes are equal.

### 3.3 The DLL as a file

| Fact | Value |
|---|---|
| Machine | `0x8664` (x64), PE32+ |
| Authenticode | **NOT SIGNED** (certificate table size 0; `Get-AuthenticodeSignature`: NotSigned). The system `sqlite3.dll` of CPython is signed by the Python Software Foundation |
| Version resource | FileVersion and ProductVersion 3.53.4, company "SQLite Development Team" |
| Imports | `kernel32.dll` only (138 functions), no `vcruntime140`, no CRT DLL: the C runtime is linked in |
| Exports | 378 names; the stock DLL exports 287; nothing the stock DLL exports is missing; 91 more (session, changegroup, rbu, preupdate hook, column metadata, carray ...) |
| Does it satisfy CPython's extension module? | `_sqlite3.pyd` imports 87 functions from `sqlite3.dll`; **0 are missing** from the new DLL |
| Mark-of-the-Web | none (curl does not write a `Zone.Identifier` stream) |

Compile options (`PRAGMA compile_options`), stock 43 versus sqlite.org 52. Only in stock: `COMPILER=msvc-1944`, `ENABLE_FTS4`, `MAX_TRIGGER_DEPTH=1000`, `OMIT_AUTOINIT`. Only in sqlite.org: `COMPILER=msvc-1939`, `MAX_TRIGGER_DEPTH=100`, `ENABLE_BYTECODE_VTAB`, `ENABLE_CARRAY`, `ENABLE_COLUMN_METADATA`, `ENABLE_DBPAGE_VTAB`, `ENABLE_DBSTAT_VTAB`, `ENABLE_GEOPOLY`, `ENABLE_PERCENTILE`, `ENABLE_PREUPDATE_HOOK`, `ENABLE_RBU`, `ENABLE_SESSION`, `ENABLE_STMTVTAB`. Identical and relevant to the Store: `THREADSAFE=1`, `MUTEX_W32`, `DEFAULT_SYNCHRONOUS=2`, `DEFAULT_WAL_SYNCHRONOUS=2`, `DEFAULT_WAL_AUTOCHECKPOINT=1000`, `ENABLE_FTS5`, `ENABLE_MATH_FUNCTIONS`, `ENABLE_RTREE`, `SYSTEM_MALLOC`, `TEMP_STORE=1`, `DEFAULT_FILE_FORMAT=4`. `ENABLE_FTS3` is present on both (FTS4 is part of the FTS3 module; the lone label difference was not examined further). The Store uses none of the extra features. The larger SQL surface (session, rbu, geopoly ...) is reachable only by SQL the code itself executes; the Store keeps `DEFENSIVE` on, `TRUSTED_SCHEMA` off and the deny-by-default authorizers.

## 4. The system Python was not modified

Hashes, sizes and modification times of `C:\Python314\python.exe`, `python314.dll`, `DLLs\sqlite3.dll` and `DLLs\_sqlite3.pyd` were recorded before the download and again at the end (`baseline.py` output compared with `diff`): identical. The newest modification time under `C:\Python314` is 2026-07-31 13:38:49. All reads of `C:\Python314` were reads or copies out of it. No registry value, environment variable, PATH entry, Windows setting or service was written. (Smart App Control and AppLocker were only read, section 9.)

## 5. The private runtime

### 5.1 How it was built (no download; `build_private_runtime.py`, run with `-I`)

Destination `C:\Users\NSDAA\CRYPTO\.cache\private-runtime\` (new directory; the script refuses to run if it exists and asserts it is inside the project and not under `C:\Python314`).

| Copied from `C:\Python314` | Left out |
|---|---|
| `python.exe`, `pythonw.exe`, `python314.dll`, `python3.dll`, `vcruntime140.dll`, `vcruntime140_1.dll`, `LICENSE.txt`; the whole `DLLs\` folder (17 MB); `Lib\` (the standard library, `Lib\venv\scripts\nt\venvlauncher.exe` and the bundled pip wheel for `ensurepip` included) | `Lib\test` (37 MB), `Lib\site-packages` (system pip), `Lib\idlelib`, `Lib\turtledemo`, every `__pycache__`; `Doc`, `tcl`, `include`, `libs`, `Scripts` |

642 files, 39,951,053 bytes. After the copy every file was hashed against its source: 0 differences. Then **one** file was replaced, `private-runtime\DLLs\sqlite3.dll` (old SHA-256 `3557565665e608cd...`, new `ab57d04377...` = the verified DLL). A later re-hash of the whole private tree against the system tree shows exactly one difference: `DLLs\sqlite3.dll`. The Authenticode signatures of the copied `python.exe`, `pythonw.exe`, `python314.dll`, `python3.dll`, `_sqlite3.pyd` and the Microsoft `vcruntime140.dll` are still Valid; only the replaced DLL is NotSigned.

### 5.2 It really uses the new DLL

`private-runtime\python.exe -I probe_basic.py`:

| Fact | Private runtime | System Python (control) |
|---|---|---|
| `sys.prefix` | `C:\Users\NSDAA\CRYPTO\.cache\private-runtime` | `C:\Python314` |
| `sys.path` | `private-runtime\python314.zip`, `DLLs`, `Lib`, the root; no path under `C:\Python314` | the system paths |
| `_sqlite3.__file__` | `private-runtime\DLLs\_sqlite3.pyd` | `C:\Python314\DLLs\_sqlite3.pyd` |
| `GetModuleFileNameW` of the loaded `sqlite3.dll` (before `import sqlite3`: not loaded) | `private-runtime\DLLs\sqlite3.dll` | `C:\Python314\DLLs\sqlite3.dll` |
| `sqlite3.sqlite_version` | **3.53.4** | 3.50.4 |
| `sqlite_source_id()` | `2026-07-24 19:02:57 bf7c7f30...459bcc` | `2025-07-30 19:33:53 4d8adfb3...e20a3` |
| `sqlite3.threadsafety` | 3 | 3 |

No `PYTHONHOME`, no `PYTHONPATH` (both are unset in this session), no `_pth` file and no registry entry was needed: CPython found its home from the location of `python.exe` (the `Lib\os.py` landmark). The pyd's dependency `sqlite3.dll` was resolved in the directory of the pyd (observed: the loaded module path is the private `DLLs\sqlite3.dll`), which is why a copied `DLLs\` folder with one replaced file is enough.

### 5.3 A project venv on top of it (so the tests can run)

* `private-runtime\python.exe -m venv .cache\venv-private`: 9.9 s, no network (`pyvenv.cfg`: `home = ...\.cache\private-runtime`).
* Hashed install of `requirements-dev.lock` (wheels only), 1 min 57 s, then `pip install --isolated --no-cache-dir --no-deps --no-build-isolation --disable-pip-version-check -e .` as in `deps/README.md`. `pip check`: no broken requirements.
* `pip freeze --all` of the new venv is **identical** to the freeze of the project `.venv` (59 locked packages + the project + pip). The lock files therefore describe both environments; none was changed (`scripts/lock.py verify`: "lock files: OK").
* `.cache\venv-private\Scripts\pythonw.exe` (what the Task Scheduler entry of DEPLOYMENT_DESKTOP section 8 would start) imports `sqlite3` 3.53.4 and reports `base_prefix` = the private runtime.
* Sizes: runtime 40 MB, venv 263 MB, download folder 4.7 MB.

## 6. Measurements on the private runtime

Runner: `.cache/ar-vp02/evidence_ar_vp02.py` (throwaway, git-ignored, as for the other probes); raw output `result_private.json`; the same runner on the project `.venv` is `result_control_main_venv.json`.

### 6.1 The literal VP-07 command (`python -I -c "import sqlite3; print(sqlite3.sqlite_version)"`)

| Interpreter | Output |
|---|---|
| private venv `.cache\venv-private` | **3.53.4** |
| private runtime base `.cache\private-runtime\python.exe` | **3.53.4** |
| project venv `.venv` | 3.50.4 |
| system Python `C:/Python314` | 3.50.4 |

### 6.2 AR-RV-07 conditions for AR-VP-02, one by one

| Condition | Result |
|---|---|
| SHA3-256 checked | yes (section 3.2) |
| `import sqlite3` | yes, 3.53.4 |
| WAL | `PRAGMA journal_mode=WAL` returns `wal`; the `core.db` writer reads back `journal_mode=wal`, `synchronous=2`, `foreign_keys=1`, `busy_timeout=5000`, `wal_autocheckpoint=1000`, `trusted_schema=0` |
| STRICT | accepted; `INSERT 'not a number'` into an `INTEGER` column of a STRICT table fails with `IntegrityError` (code 3091, `SQLITE_CONSTRAINT_DATATYPE`) |
| authorizer | a callback returning `SQLITE_DENY` stops a statement with `SQLITE_AUTH` (`authorizer_denies` true) |
| `setconfig` | `SQLITE_DBCONFIG_DEFENSIVE` on and `TRUSTED_SCHEMA` off round-trip (`collect_runtime_facts()`: all of `has_setconfig`, `has_getconfig`, `has_set_authorizer`, `defensive_round_trip`, `trusted_schema_round_trip`, `strict_tables_supported` true) |
| SQLAlchemy Core smoke test | SQLAlchemy 2.1.3 `create_engine("sqlite:///...")` (dialect `sqlite`, driver `pysqlite`): `dbapi.sqlite_version` 3.53.4, WAL, a STRICT table, two rows inserted and read back. The Store does not use SQLAlchemy yet; this is the stdlib driver path, which works unchanged (unlike `apsw`, which has no DB-API module) |
| JSON, FTS5, math functions | `json_extract` works, an FTS5 virtual table matches, `sqrt` works |
| install-manager layout against the embeddable package | **NOT RUN** (section 9) |

### 6.3 The Store opener grades it PASS

A real `Store`: `core.db` and `market.db` writers, one `mode=ro` reader on `core.db`, then `grade()`:

| Field | Private runtime | `.venv` (control, same runner) |
|---|---|---|
| version | 3.53.4 | 3.50.4 |
| grade | **PASS** | WARN |
| label | none | `WAL_RESET_EXPOSURE` |
| fixed_release | true | false |
| reason | "SQLite 3.53.4 carries the WAL-reset fix; invariants not needed" | affected release, all invariants verified |
| SW-1 / SW-2 / SW-5 | VERIFIED (2 writers, 1 reader; the reader's authorizer refuses `wal_checkpoint`) | same |
| SW-3 / SW-4 | BUILD_VERIFIED | same |

Also on the private runtime: a second `Store` opening `core.db` for writing is refused with `WriterLockHeldError`; the reader's `PRAGMA wal_checkpoint(TRUNCATE)` is refused with `ReadOnlyViolationError` before the engine acts; the writer's `PASSIVE` checkpoint returned busy 0, 202 of 202 frames; the reader saw all 200 rows. The Store needed no change: it measures `sqlite3.sqlite_version` at every start (AR-D-07). The same single-writer behaviour holds on both engines.

### 6.4 AR-VP-01 on the new engine (raw `sqlite3`, no Store code)

| Question | 3.53.4 (private) | 3.50.4 (control) |
|---|---|---|
| `mode=ro` + `query_only` handle runs `wal_checkpoint(TRUNCATE)` | `OperationalError: disk I/O error` (code 778, `SQLITE_IOERR_WRITE`) after 1.48 s; main file (4096 bytes) and WAL (41,232 bytes) unchanged by hash; the handle still reads 200 rows | same error, 1.46 s, files unchanged |
| read-write handle with only `query_only=ON` runs the same | result (0, 0, 0): the main file grew to 32,768 bytes and the WAL was truncated to 0 | same |

So the AR-VP-01 conclusions (SW-2 needs `mode=ro` plus the authorizer; a refused read-only checkpoint costs about 1.5 s) hold on 3.53.4 as well; `test_ar_vp01.py` pins them and passes.

### 6.5 Two extras, measured because the install story depends on them

* **Mixed engines on one WAL file** (`mixed_version.py`, two processes): a writer on 3.53.4 with rows only in the `-wal` file read by a `mode=ro` process on 3.50.4: 100 rows, then 150 after the writer committed more, `integrity_check` ok; and the reverse (writer 3.50.4, reader 3.53.4): 100 then 150, ok. Basic reads only, no stress test, no concurrent writers. It means a `dash` or `ctl` process left on the stock Python can still read what a `core` on the private runtime writes; it does not make that a good design (section 8).
* **Preload instead of a private runtime** (`preload_probe.py`, in memory only, nothing on disk changed): in the stock interpreters (`C:\Python314` and `.venv`), `ctypes.WinDLL(r"...\sqlite3.dll")` called **before** `import sqlite3` makes the stock `_sqlite3.pyd` bind to that already-loaded module by name: `sqlite3.sqlite_version` = 3.53.4 and `GetModuleFileNameW("sqlite3.dll")` = the file under `.cache\sqlite-dll\extracted`. Called **after** the import it changes nothing (3.50.4). This is a loader behaviour, order-dependent (the first import of `sqlite3` by anything, a test plugin included, wins) and not adopted or recommended here; it is recorded because it would avoid copying Python. The Store's own measurement stays truthful either way, since it reads the version of the engine that is really bound.

## 7. Existing tests under the private runtime

All with `.cache\venv-private\Scripts\python.exe -m pytest ... -p no:cacheprovider`. A scratch plugin (`arvp02_header.py`) printed, in the pytest header of the verbose run: executable = the private venv python, `base_prefix` = the private runtime, `sqlite_version` 3.53.4, `sqlite3.dll loaded from ...\private-runtime\DLLs\sqlite3.dll`.

| Run | Result |
|---|---|
| `test_vp07.py` (9), `test_single_writer.py` (34), `test_ar_vp01.py` (9), `test_grade.py` (100) | 152 passed, 0 failed (verbose, `.cache/ar-vp02/pytest_key_private.txt`) |
| `tests/unit/store` | 489 passed, 1 skipped, in 38 s; again with `PYTHONUTF8=1`: 489 passed, 1 skipped, 37 s. The skip is the unchanged symlink-privilege skip (`test_database_aliases.py:385`) |
| `tests` (whole suite) | **2463 passed, 1 skipped**, 0 failed, 2 min 11 s (`pytest_full_private.txt`); the same counts as on `.venv` (2463 / 1) |

No test was changed, none weakened, no product code was touched. The tests that name 3.50.4 monkeypatch the measured version themselves (`test_database_aliases.py`, `test_fail_closed_paths.py`, `test_opener.py`) or are version-dynamic (`test_vp07.py`), which is why the suite is green on both engines. Not run on the private runtime: `ruff`, `mypy --strict`, `import-linter` (they do not depend on the SQLite engine).

## 8. Can the project adopt the private runtime? (analysis only, nothing adopted)

**Verdict: yes, it works on this PC and the Store grades PASS; adopting it is an install-story and supply-chain decision, not a code change.** README RD-Q-47 / Q-AR-06 (default, accepted through "ALL OTHER RD-Q"): "in Phase 1b try AR-VP-02; if it passes, adopt it and require PASS before Phase 19 unlocks GO LIVE". The attempt has now passed on this PC, so that branch is reached. This pass did not adopt and did not change any requirement; the decision to adopt (and to require PASS before GO LIVE) is open for the user or the next step.

### 8.1 What it would change in the install story

1. **A project-owned runtime directory** (for example `<app>\runtime\py314-sqlite\`, one per release like the venv) built at install time, offline, from the installed Python 3.14.6 by the steps of section 5.1, with `DLLs\sqlite3.dll` taken from the release artifact and its SHA-256 checked before it is copied. Today: `C:/Python314/python.exe -m venv .venv`. Adopted: `runtime\py314-sqlite\python.exe -m venv .venv`, then the two unchanged hashed `pip install` lines of `deps/README.md`. A small tool for the copy and the check does not exist and was not written (product scope).
2. The venv's `pyvenv.cfg` holds an absolute `home =`; the runtime and the venv are created in place by the installer and not moved afterwards. `pythonw.exe` of the Task Scheduler entries is still the venv's, which starts the private base interpreter (a launcher plus a child process, as with any venv today).
3. **Which processes need it**: every process that opens a SQLite file: `core` (read-write, the only writer), `dash` and `ctl` (read-only openers). Processes that never open a database (`shim`, `harness`, `lab` workers: SW-4) and the optional UI shell can stay on the stock Python; the second Windows user B at L2 needs no private runtime. Mixed releases on one WAL file read correctly in the basic test of section 6.5, but one engine for all openers keeps the "which release am I on" question to one answer.
4. **The DLL in the release artifact**: a 3.3 MB file beside the wheelhouse, no download at install time. The runtime copy costs about 40 MB per copy. The venv builds offline (DEPLOYMENT_DESKTOP, release artifact paragraph) as before.
5. **Python updates**: the copy is frozen at 3.14.6. A later CPython security release reaches the application only when the installer rebuilds the runtime from the new interpreter and re-applies the DLL. The documents say "3.14.x"; adopting this means naming the micro version the runtime is built from (the file set copied must match one CPython build: `python314.dll`, the stdlib and `_sqlite3.pyd` come from the same installation).

### 8.2 What it would change in the lock files and pins

* **`requirements.lock`, `requirements-dev.lock`, `deps/locks/*.lock`, `lock-manifest.json`, `release-ages.json`, `release-policy.json`, `pyproject.toml`: no change.** The same 59 wheels install and the freeze equals the `.venv` freeze (section 5.3).
* **A new kind of pin that `scripts/lock.py` does not cover** (it handles PyPI wheels only): the sqlite.org archive and the DLL. A record such as `deps/` file with the URL, version 3.53.4, size, SHA3-256 and SHA-256 of the archive, SHA-256 of the DLL, the `sqlite_source_id`, "unsigned", the date read, and the cooldown fact (the DLL is dated 2026-07-25, 76 days old; the 3-day cooldown of closing answer D2 is met). A check of that record (a script or a test) would also be new; it was not written.
* **Documents**: DEPLOYMENT_DESKTOP section 2 pin table (the single pin location, GL 4.1) gets a row for the SQLite engine; SECURITY section 11 gets a row for a binary that is not a PyPI wheel, unsigned, hash-pinned, bump = human-approved maintenance; ARCHITECTURE AR-T-04 / AR-D-07 / AR-P-01 / Q-AR-06 and README RD-Q-47 / RD-RV-03 change from "NOT RUN" to this result; DP-HC01 and GL 1.10 keep their graded wording (PASS then applies to the private runtime only).
* **Code (not done, only noted)**: the Store needs none. Two optional hardenings for the audit record, because a version string alone does not say which file answered: record `sqlite_source_id` and the path or hash of the loaded `sqlite3.dll` next to the grade, and a test or preflight that a configured private runtime's DLL hash equals the pinned one.

### 8.3 Risks and costs, as measured or as known limits

| Point | Status |
|---|---|
| The sqlite.org DLL is **unsigned**; every other runtime binary is signed. Smart App Control is OFF on this PC and no AppLocker rule exists (section 9), so it loads here. On a PC with Smart App Control ON or a WDAC/AppLocker policy an unsigned DLL may be refused | NOT TESTED where it matters; would fail closed (the import fails, no start) |
| The hash is a same-site hash (section 3.2) | residual risk, partly cross-checked by the source id |
| Different compile options (section 3.3): 9 more features, `MAX_TRIGGER_DEPTH` 100, no `OMIT_AUTOINIT` | none used by the Store; no test failed |
| Update burden: SQLite releases often; each bump is a new download, hash, full test run, human approval; CPython updates need a runtime rebuild (8.1 item 5) | process cost, no technical block |
| Install complexity grows: a copy step, a hash check, a venv on a private base. The install manager's own layout was not tested (section 9) | open |
| The 1.5 s stall of a refused read-only checkpoint (AR-VP-01) stays on 3.53.4; the Store's authorizer is still required | unchanged by this route |

### 8.4 The other route, for comparison

`apsw` 3.53.4.0 (AR-VP-03) also reaches PASS, but needs a second driver backend, an adapter without a DB-API module and a 55-file binary bundle. The private runtime keeps the stdlib driver, SQLAlchemy and every existing test as they are. On this evidence the private runtime is the smaller change.

## 9. NOT RUN and not shown

| Item | Reason |
|---|---|
| The embeddable package (`python-3.14.x-embed-amd64.zip`, `py install 3.14-embed`) and the "install-manager layout against the embeddable package" of AR-RV-07 | a second download (python.org or the Microsoft Store); the task allows exactly one |
| The Python install manager layouts (`%LOCALAPPDATA%\Python\...`, MSIX under `WindowsApps`) | this PC has the traditional installer in `C:\Python314`; the install manager is not installed and installing software is out of scope. Whether the same file set can be copied from an MSIX install (protected folder) is unknown. That the python.org build in the manager has the same `DLLs`/`Lib` layout is an expectation, not a measurement |
| Smart App Control ON, WDAC, AppLocker with a rule, antivirus behaviour on the unsigned DLL | read-only here: `VerifiedAndReputablePolicyState` = 0 (off), `Get-AppLockerPolicy -Effective` shows 0 rule collections; enabling or changing any of these is a system setting. The registry values were read, nothing was written |
| Capture of the TLS certificate chain of www.sqlite.org | not recorded; curl verified the certificate with the system store and the transfer succeeded |
| A stress or crash test of two engine releases sharing one WAL, and a test of the WAL-reset bug itself | outside Step 1b, as for AR-VP-01 |
| Another PC, another Windows build, a non-NTFS volume | one machine only |
| Any change to documents, locks, `pyproject.toml`, tests or `src/` | not part of the task; listed in section 10 |
| `ruff`, `mypy --strict`, `import-linter` on the private runtime | engine-independent; not repeated |
| Any git commit | none made (the repository has no commit) |

## 10. Files, repeat, and what still says "NOT RUN"

Kept (all git-ignored under `.cache/`, none in the tree): `.cache/sqlite-dll/` (archive, headers, `extracted/`), `.cache/private-runtime/`, `.cache/venv-private/`, and `.cache/ar-vp02/` (scripts `build_private_runtime.py`, `verify_zip.py`, `pe_inspect.py`, `probe_basic.py`, `preload_probe.py`, `mixed_version.py`, `evidence_ar_vp02.py`, `arvp02_header.py`; raw outputs `result_*.json`, `pytest_*.txt`, `*_out.txt`, `private-runtime-manifest.json`). They are scratch evidence of one run on this PC, not part of a checkout; the venv (263 MB) can be deleted without losing the evidence file.

Repeat, in order (the download is the only step that needs the network; the DLL hash is the one of section 3.2):

```text
PROJ = C:/Users/NSDAA/CRYPTO        PY = PROJ/.venv/Scripts/python.exe
curl --fail --proto =https --tlsv1.2 --max-redirs 0 -o PROJ/.cache/sqlite-dll/sqlite-dll-win-x64-3530400.zip https://www.sqlite.org/2026/sqlite-dll-win-x64-3530400.zip
PY -I PROJ/.cache/ar-vp02/verify_zip.py PROJ/.cache/sqlite-dll/sqlite-dll-win-x64-3530400.zip PROJ/.cache/sqlite-dll/extracted
PY -I PROJ/.cache/ar-vp02/build_private_runtime.py                                  # offline
PROJ/.cache/private-runtime/python.exe -m venv PROJ/.cache/venv-private             # offline
PROJ/.cache/venv-private/Scripts/python.exe -m pip install --isolated --no-cache-dir --no-deps --disable-pip-version-check -r requirements-dev.lock
PROJ/.cache/venv-private/Scripts/python.exe -m pip install --isolated --no-cache-dir --no-deps --no-build-isolation --disable-pip-version-check -e .
PROJ/.cache/venv-private/Scripts/python.exe -I PROJ/.cache/ar-vp02/evidence_ar_vp02.py
PROJ/.cache/venv-private/Scripts/python.exe -m pytest tests -p no:cacheprovider -q
```

The pytest line is the only form that survives in a checkout once the private runtime exists; the scripts need the paths above.

Documents that still say AR-VP-02 is NOT RUN or that the grade is WARN only (lines as of this pass), to be amended in the documents step (not amended here): `ARCHITECTURE.md` 234, 262, 266, 334, 478, 482, 491, 499; `README.md` 12, 17, 194, 208, 360, 372, 404, 513, 521; `evidence/step-1b/report.md` 77, 95, 195, 216; `gates.md` 16, 27, 63, 74, 180; `environment.md` 158; `ar-vp-experiments.md` 1, 8, 130-140, 183; `vp07-sqlite.md` 9, 47, 118; `pin-moves.md` 71 (true for that pass, no change needed); `DEPLOYMENT_DESKTOP.md` 274 (DP-HC01) and `GLOSSARY.md` 430 (GL 1.10) describe the grade and stay correct for the stock Python.

AMENDED 2026-10-09 by the Step 1b close-out documentation pass (after this record was written; line numbers above are those of this pass and moved): `ARCHITECTURE.md` (AR-T-04, AR-D-07 routes, AR-P-01, AR-RV-07, the open-questions status and Q-AR-06, new Amendments rows), `README.md` (RD-S-04, RD-S-09, new RD-S-11, RD-L-11, the Phase 1 row, RD-RV-03, the answers rows RD-Q-01 and RD-Q-47, new follow-up RD-Q-58, the Arabic summary), `DEPLOYMENT_DESKTOP.md` (an Amendments row), and, as dated status notes at the top, `environment.md`, `ar-vp-experiments.md` and `vp07-sqlite.md`. `report.md` carries the closing update in its section 14 and keeps its original text. The adoption decision itself is NOT made: it is the user's follow-up RD-Q-58.

## 11. Deviations and judgement calls of this pass

1. The pip install of the dev lock into `.cache/venv-private` (59 wheels from PyPI) is outside the literal text of task point (2) ("without any further download") but inside the allowed network use (1) of the task and RD-Q-01; it is how the existing tests can run under the private runtime. The runtime itself was built with no network.
2. Extras beyond the task text, all in memory or read-only: the PE import/export comparison, the mixed-release WAL test, the preload measurement, the `pythonw.exe` check, the Smart App Control and AppLocker reads, the tamper test of the hash check.
3. `Lib\test`, `Lib\site-packages`, `idlelib`, `turtledemo` and `__pycache__` were left out of the private copy; everything else of `Lib` and `DLLs` was copied. A venv, pip (from the bundled wheel), the whole test suite and SQLAlchemy work without the omitted folders.
4. The download page was saved outside the project (session scratch directory), not in `.cache/sqlite-dll/`; the task allowed one archive there and nothing else. The page's rows are quoted in section 3.1.
5. The pip invocation added `--disable-pip-version-check` to the hashed install line (the line in `deps/README.md` does not carry it on its first command) so that pip made no extra request to the index.
