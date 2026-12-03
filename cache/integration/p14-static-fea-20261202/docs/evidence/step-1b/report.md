# Step 1b - verification report (full text; the file could not be written, see the end of section 0)

Date: 2026-10-09. Author: step reporter. Scope: the Step 1b gates of ARCHITECTURE.md AR-P-01, checked against the tree as it stands now. Every number comes from a command executed on this PC in this pass, or is labelled as taken from an earlier record. Status words: PASSED (the condition as written was executed and held), PARTIAL, NOT_RUN (with the reason), FAILED. Nothing here is a user decision. The user has not reviewed Step 1b; under RD-Q-01 nothing after Step 1b starts without a separate explicit approval.

**CLOSING UPDATE 2026-10-09 (read first).** Sections 0 to 13 below are the report as it was written BEFORE the user's closing answers (D1, D2, AR-VP-02, RD-Q-53) and are kept unchanged so that the history stays readable. Where they say that D1 or D2 is open, that AR-VP-02 was NOT_RUN, that a document is not yet amended, or give a count of tests, locks or wheels that the re-lock changed, **section 14 supersedes them**; the table in 14.4 lists every such statement. Current state in one line: Step 1b is BUILT, every executed gate held, and it AWAITS THE USER'S APPROVAL (`user_approval`).

## 0. Verdict

**Step 1b is NOT complete.** Nothing that was executed failed, but the phase cannot be closed:

1. Exit key `user_approval` is NOT_RUN: the user has not reviewed Step 1b (RD-Q-01, M§85). This is the user's action, not a defect.
2. Exit key `docs_updated` is PARTIAL: all 13 owner documents carry an "Amendments 2026-10-09" section, but README RD-S-01 and RD-S-09 still read "in progress", user decisions the documents name are open (section 11), and two Markdown table rows are malformed (D13).
3. One scope-law deviation is open and needs the user: the one-off read of the PyPI index by `urllib` (65 requests) that produced `deps/release-ages.json`. Disclosed, harmless in content, NOT RATIFIED (D1).
4. The relayed review summary gives counts only (2 critical, 11 major, 28 minor), not which finding ids are critical, so I cannot name the two. Every fix result touching a safety property was re-verified (section 7). If either critical finding is among the open items of sections 8 and 11, the verdict is "not complete" for that reason too.
5. Report delivery: the Write tool refused to create `docs/evidence/step-1b/report.md`. I did not write it elsewhere or by another route. This text is the report; the file does not exist.

What held, fresh, on one tree (fingerprint in section 1): ruff check and format clean; mypy --strict clean (138 files); import-linter 10 contracts kept, 0 broken; pytest 2461 passed, 1 skipped, 0 failed with PYTHONUTF8 unset (cp1256) and with PYTHONUTF8=1; the same toolchain and suite inside a clean venv built from the hash-pinned lock; 23 of 23 independent mutations killed; evidence keys vp07_recorded, ar_vp01_pass, vp08_pass, boundary_test, single_writer_test and regression_green PASSED as scoped in section 5. The project's own `evaluate_phase_exit(1, results)` agrees (consistency check only): with docs_updated and user_approval recorded as not passed it returns passed=False, failed=('docs_updated','user_approval'); passed=True only if all eight are true.

## 1. Scope, method, environment

* Scope law: packages, hash-pinned lock, configuration schema and loader, Store opener with single-writer guard, tooling, tests. Forbidden: Binance or AI-provider network code, credential or secret handling, trading or order logic, provider CLIs, installer, dashboard, learning, strategy. Only network use allowed: PyPI wheels, hash-pinned, into a project-local venv (RD-Q-01).
* This pass changed no product file and wrote nothing under docs/. Tree fingerprint (196 files in src, tests, scripts, tools, config, deps, docs and the root files; SHA-256 over path and content) was `7ba89b34ee78f7de` before the first command and after the last: no other agent changed the tree while this pass ran.
* Machine: Windows 11 Pro 10.0.26300, NTFS, CPython 3.14.6 (`C:/Python314`, project venv `.venv`), stdlib SQLite 3.50.4, pip 26.1.2. PYTHONUTF8 unset; locale.getpreferredencoding(False) = cp1256; LongPathsEnabled = 0. `PY` = C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe.
* Network use in this pass: pip only, PyPI wheels, `--require-hashes --only-binary=:all:` (inside every lock), `--isolated --no-cache-dir --no-deps`. Installs: dev lock (59 wheels), runtime lock, six process-group locks, the optional ui-shell lock (11 wheels), and two `--dry-run` downloads of one 69 kB wheel for the hash negative test. No urllib, no index queries of my own. The throwaway venvs and the scratch tree copy were deleted at the end; logs and scripts remain in `.cache/reporter/`.

## 2. Manifest of deliverables against the tree

| Deliverable | Where | Status |
|---|---|---|
| Packages, src layout | src/trader (43 files, 5347 lines), trader_domain (2), trader_harness (7), trader_shim, trader_ctl, trader_dash, trader_lab (1 each); 56 .py under src; py.typed in each root | PRESENT. Seven import roots. Everything outside trader/config, trader/store and trader_domain is docstring-only (checked with ast: no other statement in any of those files) |
| Configuration schema and loader | src/trader/config/ 14 files, 2921 lines: registry, keys (47 registered keys), settings, bootstrap, rows, posture, phase_gate, consistency, deferred (77 documented-but-unregistered keys), secret_scan, errors, export, vocab; bootstrap.example.toml; config/settings/defaults.export.toml (generated documentation only) | PRESENT. No gate result is configuration (SWSC-02): the registry holds only phase.live_requires in the phase. namespace |
| Store opener, single-writer guard | src/trader/store/ 12 files, 2319 lines: store, connection, writer_lock, database_file (canonical identity), authorizer (reader deny-by-default, writer deny-list), grade (AR-D-07 table), runtime_facts, settings, volume, constants, errors | PRESENT. No schema, repository, migration, audit chain or backup (later phases) |
| Helpers | src/trader_domain/clock.py (the only host-clock reader; SystemClock, ManualClock) | PRESENT, 9 tests |
| Hash-pinned locks | requirements.lock (37 pins), requirements-dev.lock (59), deps/locks/{core,dash,shim,harness,ctl,lab,ui-shell}.lock, deps/lock-manifest.json, scripts/lock.py | PRESENT. One --hash=sha256 per pin; --only-binary=:all: and --require-hashes inside each file; no index URL, VCS or URL requirement |
| Tooling config | pyproject.toml (404 lines: ruff, mypy strict, pytest, coverage, 10 import-linter contracts), .gitignore, .gitattributes, .editorconfig | PRESENT; 168 files checked, no CRLF, no NUL bytes in .py |
| Scripts | scripts/lock.py, scripts/vp08_import_check.py; tools/ holds README.md and __init__.py by design | PRESENT |
| Tests | tests/ 78 files; 2462 collected | PRESENT. tests/contract, integration, probes, security, sim, soak hold only __init__.py (later phases) |
| Evidence | docs/evidence/step-1b/: gates.md, environment.md, vp07-sqlite.md, ar-vp-experiments.md, config-deferred-keys-and-bounds.md, three vp08-import-report-*.json | PRESENT. gates.md sections 1 to 10 predate the review fixes; its counts (1569 tests, 123 files, 76 files analysed, six noqa in src) are superseded by this report |
| Lock evidence | deps/README.md, release-ages.json (NOT RATIFIED), release-policy.json (PROPOSED) | PRESENT |
| Documents | 13 owner documents, each with "Amendments 2026-10-09" (counted) | PRESENT, see docs_updated |

## 3. Test counts by area (fresh)

Default addopts select -m "not probes and not soak"; 0 tests deselected. Identical counts in three per-area runs.

| Area | Passed | Failed | Skipped | NOT RUN |
|---|---|---|---|---|
| tests/architecture (import contracts 47, process boundaries 19, tripwires 11) | 77 | 0 | 0 | |
| tests/unit/boundary (7 files, static rules with planted violations) | 327 | 0 | 0 | |
| tests/unit/config (12 test files) | 1382 | 0 | 0 | |
| tests/unit/domain (clock) | 9 | 0 | 0 | |
| tests/unit/scaffold (layout 70, lock 84, hypothesis 10, tooling 13) | 177 | 0 | 0 | |
| tests/unit/store (19 test files) | 489 | 0 | 1 | |
| tests/contract, integration, probes, security, sim, soak | 0 | 0 | 0 | empty by design (later phases) |
| **Total** | **2461** | **0** | **1** | |

The one skip: tests/unit/store/test_database_aliases.py::test_resolve_refuses_a_real_file_symlink_where_this_account_may_make_one (the account lacks the symlink privilege). A real junction and a hard link are tested; a real file symlink is not exercised here.

Suite runs in this pass, all 2461 passed and 1 skipped: PYTHONUTF8 unset twice (75.5 s, 77.1 s); PYTHONUTF8=1 (74.5 s); HYPOTHESIS_PROFILE=gate (84.7 s); -X dev (77.8 s); -X warn_default_encoding with EncodingWarning shown, twice (the second log searched: zero EncodingWarning; the instrument was shown to work on a bare open()); --cov (73.3 s); inside the clean venv (76.5 s). Seed sweep: --hypothesis-seed 1 to 10 over test_properties.py, test_store_properties.py, test_grade.py: 222 passed each.

Coverage of src (branch): 2009 statements, 20 missed, 504 branches, 10 partial, **98.8 %**. Not 100 %: config/export.py 97.3 % (the __main__ guard), store/connection.py 94.9 %, store/runtime_facts.py 85.0 %, store/store.py 99.5 %, store/volume.py 93.9 %, store/writer_lock.py 98.2 %; 50 files at 100 %. Coverage is not the safety argument; the mutation checks of section 7 are.

## 4. Static analysis (fresh)

| Check | Command | Result |
|---|---|---|
| Lint | PY -m ruff check src tests scripts tools --no-cache (ruff 0.16.10) | All checks passed |
| Format | PY -m ruff format --check ... | 139 files already formatted (138 .py + tools/README.md) |
| Types | PY -m mypy --strict --cache-dir .cache/mypy-reporter src tests scripts tools (mypy 2.4.0, cold cache) | Success: no issues found in 138 source files |
| Imports | .venv/Scripts/lint-imports.exe --cache-dir .cache/import-linter-reporter | 79 files, 176 dependencies; 10 kept, 0 broken (AR-R-01, AR-R-01-IND, AR-D-01-L0, SW-4, AR-B-01-NOCRED, AR-R-01-ENG, AR-R-01-SQL, AR-B-01-VAULT, AR-D-01-ACYC, AR-T-NOKEYRING) |
| Lock | PY scripts/lock.py verify (offline) | lock files: OK |
| pip check | .venv and every clean venv | No broken requirements found |
| Python 3.13 rule | ast.parse(feature_version=(3,13)) over 138 files | all parse; NOT executed on 3.13 (no interpreter) |
| Suppressions | grep | 8 targeted noqa in src (ARG001 x2, ARG002 x2 in store/authorizer.py; FBT003 x2 in store/connection.py; S105 in store/grade.py; BLE001 in store/store.py), each with a reason; none for TID251, PLW1514, PLR2004, DTZ in src (a test enforces that set). 48 lines in the tree mention noqa, mostly rule fixtures and docstrings. 10 type: ignore[code] in tests, 0 in src |
| Code rules, own ast scan | host-clock calls outside trader_domain/clock.py; eval, exec, compile, __import__, os.system; text open/read_text/write_text without encoding=; sleep calls | none of each |

## 5. Gates of AR-P-01

AR-P-01: deliverables "packages, lock file, configuration schema, helpers, Store opener with the single-writer guard"; tests "cross-check; VP-07 recorded and graded, AR-VP-01, AR-VP-02 (NOT RUN in Step 1b), VP-08; boundary test; single-writer test"; exit keys vp07_recorded, ar_vp01_pass, vp08_pass, boundary_test, single_writer_test; AR-P-00 adds regression_green, docs_updated, user_approval. Step 1b records these as phase_gate row identifiers, not class H configuration keys (SWSC-02, recorded departure D6).

| Gate | Status | Evidence |
|---|---|---|
| Deliverable: packages | PASSED | Section 2; test_layout.py (70 tests) compares ARCHITECTURE section 6 with the tree |
| Deliverable: hash-pinned lock file | PASSED | lock.py verify OK; dev-lock install into a clean venv exit 0, 59 wheels, every download a .whl; installed set equals the lock (59 pinned, 0 extra, 0 missing, 0 version differences, plus pip and the project); negative test: one hash digit changed -> pip "THESE PACKAGES DO NOT MATCH THE HASHES", exit 1; genuine hash -> "Would install idna-3.20", exit 0 |
| Deliverable: configuration schema and loader | PASSED | 14 modules, 47 keys, 1382 tests; defaults equal the user answers (isolation L1, providers disabled, live_authorized_at_start false, first-run stage OBSERVE, phase.live_requires 19, no demo) |
| Deliverable: helpers | PASSED | trader_domain.clock, 9 tests, the only host-clock read |
| Deliverable: Store opener with single-writer guard | PASSED | 12 modules, 490 tests; smoke in the minimal core venv (section 6) |
| Exit key vp07_recorded | PASSED | `PY -I -c "import sqlite3; print(sqlite3.sqlite_version)"` prints 3.50.4 in the project venv and C:/Python314; Store.grade() returns WARN WAL_RESET_EXPOSURE (3.50.4 is below the 3.50.7 backport); test_vp07.py 9 and test_grade.py 100 passed. Honest reading: the literal VP-07 condition "a fixed release" is NOT met on this PC; the measurement is recorded and graded as AR-D-07 and AR-RV-01 define. The grade is returned by the Store, not written to audit_log (no audit chain exists) |
| Exit key ar_vp01_pass | PASSED | test_ar_vp01.py 9 passed; evidence runner .cache/store-probe/evidence_ar_vp01.py re-run now (git-ignored scratch): 8 mode=ro handles (4 checkpoint modes, with and without query_only): main file and WAL hash unchanged in all, each still reads 200 rows, each attempt ends with disk I/O error after about 1.45 to 1.51 s; 8 at once: files unchanged; contrast: a read-write handle with query_only changed the main file; reader sees each of 5 commits and a snapshot stays at 205 while 3 more land; the last read-only handle leaves WAL and -shm byte-identical; a failed read-only checkpoint stalled the writer's slowest commit by 1499 ms. Consequence in code: deny-by-default authorizer on every read-only handle |
| Exit key vp08_pass | PASSED | Clean venvs from the locks on CPython 3.14.6, every install exit 0, pip check clean: dev lock (59) + project editable: 28 of 28 imports (vp08_import_check.py --dev, all_ok true); runtime lock (37): 20 of 20; six process-group locks: imports ok (section 6); optional ui-shell lock (11 wheels, 687 MB): installed, pip check clean, 3 of 3 imports ok using the project's own vp08_import_check functions (this output carries platform, executable and sqlite fields, which the earlier hand-run evidence file lacks). The whole toolchain and suite were repeated inside the dev-lock venv with the numbers of sections 3 and 4. The committed docs/evidence/step-1b/vp08-import-report-ui-shell.json still carries the HAND-RUN label; I did not replace it |
| Exit key boundary_test | PASSED | import-linter 10 kept; tests/architecture 77 passed (documented contract set is exactly this set; each contract has a violating fixture that breaks exactly that contract; satellites load no core, peer, database or credential library of their own; tripwires for clock, encoding, money, scope law, docstring-only later packages, import-time side effects); tests/unit/boundary 327 passed; mutations B1 to B4 killed. 10 documented rules cannot be written yet and are listed with their phase in NOT_YET_ENFORCED |
| Exit key single_writer_test | PASSED | test_single_writer.py 34, test_writer_lock.py 30, test_database_aliases.py 41 (1 skipped), test_fault_kill.py 5 (real TerminateProcess of the real interpreter), test_writer_guard.py 62, test_pragma_guards.py 13 passed; SW-1, SW-2, SW-5 VERIFIED, SW-3 and SW-4 BUILD_VERIFIED (only as good as the CI tests behind them); mutations S1 to S7 killed. Not repeated: the earlier "25 rounds x 8 concurrent starts" scratch experiment |
| Exit key regression_green | PASSED | Sections 3 and 4: nine suite runs in seven configurations on one PC, one tree, all green. Not a claim that every test is stable: the safety review reported one flaky test (SWSC-03, fixed); 10 seeds and 2 nested seeds found nothing, which does not prove it gone |
| Exit key docs_updated | PARTIAL | 13 of 13 documents have an Amendments 2026-10-09 section; UNDECIDED-FIRST-LIVE is defined in GL 0.2 and applied in 10 documents; AR-R-02 and the section 6 listing exist; README section 7.1 alignment table exists. Open: README RD-S-01 and RD-S-09 read "in progress"; user decisions of section 11 are open; two table rows with an unescaped pipe (D13); gates.md sections 1 to 10 stale. Completeness and fidelity of the amendments were not judged here |
| Exit key user_approval | NOT_RUN | The user has not reviewed Step 1b |
| Test: cross-check | PARTIAL | Executable code-versus-document checks passed (lock versus DEPLOYMENT_DESKTOP section 2 pins, example and export versus registry, registry versus GL 2.14 both ways, deferred keys versus EXECUTION s13, DP s6 and SC 14.2, ARCHITECTURE section 6 versus the tree). A full document-versus-document cross-check is not a Step 1b program and was not run |
| Test: AR-VP-02 | NOT_RUN | Needs the sqlite.org sqlite3.dll, a download RD-Q-01 does not allow without a new explicit yes; replacing the system Python's DLL would also change installed software. Grade stays WARN (RD-Q-47) |
| Test: AR-VP-03 (not an exit key) | NOT_RUN in this pass | Measured earlier by another agent (ar-vp-experiments.md section 6: apsw 3.53.4.0 bundles SQLite 3.53.4, grade PASS, authorizer and DBCONFIG work, no usable DB-API module for SQLAlchemy Core, 55 bundled extra binaries). Not repeated, not adopted |

## 6. Clean-venv installs and imports (fresh)

Method: `C:/Python314/python.exe -m venv <dir>` (no system site-packages); `pip install --isolated --no-cache-dir --no-deps --disable-pip-version-check -r <lock>`; `pip check`; import check under `python -I`.

| Venv | Lock | Install / pip check | Imports |
|---|---|---|---|
| dev | requirements-dev.lock (59) + project editable (--no-build-isolation --no-deps) | exit 0 (1 min 50 s) / clean | 28 of 28; toolchain and suite as in sections 3 and 4 |
| runtime | requirements.lock (37) | exit 0 / clean | 20 of 20, all_ok true |
| shim | shim.lock (29) | exit 0 / clean | trader_shim and trader_domain load none of trader, SQLAlchemy, Alembic, numpy, FastAPI, websockets, pytest, hypothesis, sqlite3; importing mcp then loads cryptography and httpx2 (S1) |
| harness | harness.lock (12) | exit 0 / clean | trader_harness, trader_domain, httpx2, pywintypes; no trader, SQLAlchemy, numpy, sqlite3, cryptography |
| ctl | ctl.lock (5) | exit 0 / clean | trader_ctl, trader_domain |
| lab | lab.lock (6) | exit 0 / clean | trader_lab, trader_domain, numpy |
| dash | dash.lock (15) | exit 0 / clean | trader_dash, trader_domain, FastAPI, Starlette, uvicorn, SQLAlchemy; no trader, cryptography, win32cred, numpy |
| core | core.lock (20) | exit 0 / clean | trader, trader.config, trader.store, trader_domain, SQLAlchemy, Alembic, httpx2, websockets, cryptography, win32cred; no satellite, numpy, FastAPI. Store smoke without pytest: writer opened, STRICT table written, reader read 1 row, grade WARN with SW-1 VERIFIED, SW-2 VERIFIED, SW-3 BUILD_VERIFIED, SW-4 BUILD_VERIFIED, SW-5 VERIFIED; second Store writer on the same file refused with WriterLockHeldError; reader wal_checkpoint refused with ReadOnlyViolationError |
| ui-shell (optional) | ui-shell.lock (11) | exit 0, 11 wheels / clean | 3 of 3 (PySide6, PySide6.QtCore, shiboken6, all 6.12.0) |

Two honest notes. (1) My first hash negative test was vacuous: pip said "Requirement already satisfied" for the package already in that venv and never checked the hash. I repeated it with --ignore-installed (a real download); that is the result quoted in section 5. (2) My first shim check exited 1 because my own expectation was too strict (I had listed cryptography and httpx2 as forbidden); mcp 2.3.0 requires httpx2, pyjwt[crypto] (hence cryptography) and pywin32. That is a fact about the third-party closure (S1), not a defect of project code.

## 7. Review summary and verification of the fix results

Relayed summary: 2 critical, 11 major, 28 minor; severity per id not relayed. No finding was rejected outright. Partial departures: SWSC-06 (PySide6-Essentials not pinned, left for Phase 17), SWSC-15 (no restart call site exists in Step 1b, so documentation plus a pass-through test only), SWSC-05 (a ratchet instead of a re-lock), DA-01 (marker defined, decision not made), DA-11 (a PROPOSED reading; RD-Q-52 open).

Independent mutation spot checks, run in this pass on a scratch copy of the tree (imports verified to resolve to the copy; baseline of the selected tests unmutated: 978 passed, 1 skipped). Each mutation alone, named tests run, original restored. Spot checks, not a mutation score.

| Id | Mutation | Result | First failing test |
|---|---|---|---|
| S1 | database file with two names (NTFS hard link) no longer refused at open | KILLED | test_a_hard_link_to_a_database_held_by_another_store_cannot_become_a_second_writer |
| S2 | MAX_PATH boundary off by one | KILLED | test_the_longest_accepted_path_is_one_below_the_boundary_and_the_next_is_refused |
| S3 | writer authorizer lets load_extension through | KILLED | test_the_writer_authorizer_denies_what_would_step_around_sw1[load_extension] |
| S4 | 3.50.4 treated as a fixed release | KILLED | test_fixed_release_set_matches_the_documents[3.50.4-False] |
| S5 | lock probe: EACCES no longer contention | KILLED | test_second_lock_object_is_refused_even_in_the_same_process |
| S6 | DBCONFIG_DEFENSIVE off on the writer | KILLED | test_a_live_writer_that_lost_its_hardening_is_reported |
| S7 | open_writer no longer enforces the grade | KILLED | test_affected_release_with_a_second_writer_planned_is_a_blocker_and_leaves_nothing_open |
| C1 | phase exit passes on any truthy result | KILLED | test_only_the_boolean_true_passes_never_a_truthy_stand_in[1] |
| C2 | live lock accepts live_requires below 19 | KILLED | test_a_lock_height_below_the_decision_or_above_the_roadmap_never_opens[-1] |
| C3 | secret-scan depth bound 8 changed to 9 | KILLED | test_the_deepest_accepted_tree_has_exactly_the_limit_of_containers |
| C4 | ConfigIssue stores a secret-shaped key unredacted | KILLED | test_an_issue_never_stores_prints_or_reprs_a_secret_shaped_key |
| C5 | live_authorized_at_start true | KILLED | test_code_constants_equal_the_decisions |
| C6 | first-run stage SHADOW instead of OBSERVE | KILLED | test_code_constants_equal_the_decisions |
| K1 | pyproject: starlette back to a range | KILLED | test_repository_lock_files_verify |
| K2 | pyproject: build backend unpinned | KILLED | test_repository_lock_files_verify |
| K3 | lock-manifest.json: one sha256 changed | KILLED | test_repository_lock_files_verify |
| K4 | requirements.lock: one hash changed | KILLED | test_repository_lock_files_verify |
| K5 | .gitignore no longer ignores *.secret | KILLED | test_git_ignores_every_secret_key_and_runtime_file_name |
| K6 | DEPLOYMENT_DESKTOP pin table names a wrong ruff version | KILLED | test_locked_versions_equal_the_pins_of_deployment_desktop_section_2 |
| B1 | import socket added in a core module | KILLED | test_step_1b_scope_law_holds_in_src |
| B2 | time.time() outside the clock module | KILLED | test_no_host_clock_read_outside_the_clock_module |
| B3 | a satellite imports the process core | KILLED | test_the_real_tree_keeps_every_contract |
| B4 | SW-4 import-linter contract removed | KILLED | test_contracts_are_exactly_the_documented_set |

23 of 23 killed. Of the nine mutants that survived the safety review (F6, F18, W1, W2, W3, W11, L2, L4, L5), I replayed W3 (S2), L2 (K3), L4 and L5 (K1, K2): killed. W1, W2, W11, F6, F18 were NOT replayed; they rest on the fix agents' records (.cache/fix-store/mutation-results-all.txt, 49 store mutants).

| Area | Fix results (from the fix agents) | Checked here |
|---|---|---|
| boundary | F1 flaky type oracle (test-side fix, key unchanged); F12 unbounded waits (bounded reader threads, ProcessHandle, dispose rewritten) | named tests exist and pass (test_properties.py, test_support_bounded_waits.py 10, test_child_watchdog.py 10); seeds 1 to 10 green; suite never hung. Remaining: 8 subprocess.run calls without timeout= (D10) |
| store | F2/SWSC-01 alias bypass of the writer lock; F3 six untested branches; F7/SWSC-07 error translation; SWSC-08 writer authorizer; SWSC-14 mutants; SWSC-15 restart contract (partly) | code read (database_file.py, authorizer.py); 41+62+30+15+13 tests green; S1 to S7 killed. SWSC-15 stays a documented contract until a restart or emergency path exists |
| docs | F4, F5, F10, SWSC-13, DA-01 to DA-12 | marker and Amendments counts; test_documented_names.py 49 and test_layout.py 70 green; table scan over docs/ (508 tables, 2 rows with an unescaped pipe in a code span, no odd fences, no CRLF). Fidelity of each DA fix not judged |
| config | SWSC-02, SWSC-09, F8/SWSC-10, SWSC-11, F6, F13 | registry holds only phase.live_requires in the phase. namespace; DEFERRED_KEYS 77 rows; MAX_TREE_DEPTH 8; C1 to C4 killed; 1382 tests green |
| scaffold | F9 (disclosed, not ratified), F11, SWSC-03, SWSC-04, SWSC-05, SWSC-06 (partly), SWSC-12, SWSC-16 | starlette==1.7.0 exact; K1 to K5 killed; lock verify OK; 25 entries in the dev Hypothesis example database replay on dev runs |

## 8. Deviations and technical debt

Deviations (each needs the user unless marked recorded):
* **D1 (open):** deps/release-ages.json was produced by a throwaway script (.cache/lockwork/ages.py) that sent 65 urllib GET requests to the PyPI simple index. That is index metadata, not a package install, so it exceeded the scope law. The file says "NOT RATIFIED"; no tool in the tree reads the index. The user ratifies it, or deps/release-ages.json, deps/release-policy.json and the release-age tests are deleted.
* **D2 (open):** no release-age cooldown. 28 of 65 locked wheels are younger than 14 days on 2026-10-09 (10 younger than 1 day, 4 of them runtime); most are pins the documents name (pydantic 2.14.0, FastAPI 0.143.0, SQLAlchemy 2.1.4, PySide6 6.12.0). release-policy.json records 14 days as PROPOSED, accepted_by_user false; a ratchet test stops further young pins. lock.py generate --uploaded-prior-to exists and is tested but was not run (it would change document pins).
* D3 (recorded): pyproject pins starlette==1.7.0; DEPLOYMENT_DESKTOP section 2 says ">= 0.48.0". The pin meets the floor; the document should name it at its next amendment.
* D4 (recorded, Phase 17): the ui-shell lock follows the pin "PySide6 6.12.0" and installs 687 MB including pyside6-webengine (Chromium) and pyside6-pdf; PySide6-Essentials would suffice for a tray shell.
* D5 (recorded): Config lives in src/trader/config/, not sys/ (AR-R-02).
* D6 (recorded): AR-P-00 exit "keys" are phase_gate row identifiers, not class H config keys (SWSC-02).
* D7 (recorded): 13 engineering bounds EB-01..EB-13 are accepted constants without a document source; a test checks each row names a live constant, none scans for further unsourced constants.
* D8 (recorded): the writer authorizer leaves foreign_keys, busy_timeout and trusted_schema setters allowed; drift is caught by verify_handles and the open-time read-back.

Technical debt:
* D9: Store.grade() returns a record, not written to audit_log (no audit chain). SW-3 and SW-4 are BUILD_VERIFIED only.
* D10: 8 subprocess.run calls without timeout= (scripts/lock.py; tests/architecture/rules/linter.py, test_process_boundaries.py, tests/unit/config/test_bootstrap.py, test_export_and_scan.py, tests/unit/scaffold/test_tooling.py x2, tests/unit/store/test_vp07.py). faulthandler_timeout = 120 only dumps stacks; no pytest-timeout (a new dependency needs a lock change and human-approved maintenance).
* D11: gates.md sections 1 to 10 are stale (test count, file counts, noqa count).
* D12: NOT_YET_ENFORCED holds 10 documented rules that cannot be written yet, each with an owning phase.
* D13: two Markdown table rows have a pipe inside a code span without escaping, so a GFM renderer splits the cell: docs/evidence/step-1b/gates.md line 129 and docs/research/runtime.md line 386 (predates Step 1b). Not edited here.
* D14: .cache/hypothesis/examples (dev profile) keeps 25 stored examples; a stored failing example would replay on every dev run until fixed or deleted.
* D15: every file is untracked; git reports "your current branch 'main' does not have any commits yet". Nothing was committed, so there is no history to diff or roll back to.

## 9. Security observations

* S1 (environment, not a rule violation): the shim environment (documented as holding no secrets and no database) contains cryptography, pywin32, pyjwt and httpx2, all resolved from mcp 2.3.0 (pip: mcp requires httpx2, pyjwt[crypto], pywin32). trader_shim imports none of them (AR-B-01-NOCRED kept; they load only when mcp is imported). The "small shim environment" of RT-D13 is small in what the project imports, not in what is installed. Worth a look at Phase 6 or 7.
* S2 (Phase 17): the reader authorizer lives in trader.store, which satellites may not import (AR-R-01). dash, ctl and lab would open mode=ro databases with plain sqlite3 and no authorizer unless each carries its own. AR-VP-01 measured the cost: a refused read-only checkpoint ends with disk I/O error after about 1.5 s and stalled the writer's slowest commit by 1499 ms. The documents have no home for a shared read-only opener (trader_domain may not import sqlite3, contract SW-4).
* S3: the hash lock binds only when the documented command is used. Nothing technical stops pip install ., pip install <name> or pip install -e .[dev]; the protection is deps/README.md and the exact pins lock.py verify enforces. pip 26.1.2 itself (from ensurepip) is not in the lock.
* S4: a hash proves identity, not that a day-old release is sound (D2). pip-audit and vulnerability-database queries were NOT RUN (not allowed in Step 1b).
* S5: no secret in the tree. Own scan over 196 files outside .git, .venv, .cache, _wf (PEM headers, AWS, sk-, GitHub, Slack, Google, JWT shapes, credential-like assignments): 6 matches, all deliberate fakes in the secret-scanner tests (test_bootstrap.py:525, test_export_and_scan.py:127,139,140, test_loader_fail_closed.py:395, test_secret_names_and_depth.py:42). No .env, *.pem, *.key, *.db, *.writer-lock, bootstrap.toml, credentials*, token*, log or jsonl file outside .venv, .git, .cache. git check-ignore confirms .env, core.db, secrets.json, core.writer-lock, .cache, .venv, _wf/x are ignored.
* S6: network-client imports (socket, ssl, urllib, http, httpx, requests, aiohttp, websockets, ftplib, smtplib, asyncio, webbrowser, uvicorn, fastapi, starlette, mcp) in src, tests, tools: none. scripts/lock.py imports urllib.parse.urlsplit (parses only) and subprocess (runs pip). store/volume.py imports ctypes for GetDriveTypeW. No trading, provider, installer, dashboard or learning code; the 16 later-phase files under src/trader and the satellites are docstring-only.
* S7: Windows alias coverage (trailing dot or space, ::$DATA, 8.3 names, device names, junction, hard link) is tested on this NTFS volume only; a real file symlink is not exercised on this account. Removable and network volumes are refused by volume.py; that branch is not covered.
* S8: the Windows Time service on this PC is not synchronised (environment.md). No Step 1b code depends on wall-clock accuracy; Phase 2 signed requests will.
* S9: the user's recorded GO LIVE choices (isolation L1, no second factor, real money from the first run) are later-phase decisions; no Step 1b code handles keys, so none is exercised.

## 10. What was NOT done, and why

| Item | Status | Reason |
|---|---|---|
| AR-VP-02 (sqlite.org sqlite3.dll) | NOT_RUN | a download RD-Q-01 does not allow without a new explicit yes |
| AR-VP-03 re-run (apsw) | NOT_RUN | measured earlier by another agent; not repeated; not adopted |
| pip-audit, vulnerability-database queries | NOT_RUN | a network use that is not a package install |
| PyPI metadata re-query (release ages) | NOT_RUN | same; the first read is itself D1 |
| lock.py generate, --uploaded-prior-to against the real index | NOT_RUN | would change locks and document pins; needs the user (D2) |
| Hypothesis profiles ci (500 random) and thorough (10000) | NOT_RUN in this pass | not an exit condition; dev, gate and seeds 1 to 10 ran; fix agents ran ci over config and grade tests and thorough over the type property alone |
| Any run on Python 3.13 | NOT_RUN | no 3.13 interpreter; source parses as 3.13 syntax only |
| The "25 rounds x 8 concurrent starts" experiment | NOT_RUN in this pass | the scratch script is outside the tree; the pytest forms ran |
| WAL-reset bug itself, power-loss durability, antivirus load, other Windows builds or volumes | NOT_RUN | outside Step 1b; never reproduced |
| Grade written to audit_log | NOT_DONE | no audit chain exists |
| Full document-versus-document cross-check; judging completeness of the 2026-10-09 amendments | NOT_RUN | not a Step 1b program |
| Probe, soak, SIM, contract, security suites | NOT_RUN | directories are empty; later phases |
| Mutation replay of W1, W2, W11, F6, F18 | NOT_RUN | rest on the fix agents' records |
| git commit | NOT_DONE | not allowed unless the user asks |
| Writing docs/evidence/step-1b/report.md | NOT_DONE | the Write tool refused; content delivered in this response |

## 11. User actions needed before Phase 2 (asked in English, as requested)

1. Do you approve Step 1b as reported? This is the exit key user_approval. If yes, Phase 2 still needs its own separate approval (RD-Q-01).
2. D1: may the one-off read of the PyPI index (65 requests, release dates only, deps/release-ages.json) stay as a ratified exception? If not, that file, deps/release-policy.json and their tests are deleted.
3. D2: do you want a release-age cooldown? If yes, which cutoff (14 days would move 15 runtime pins that the documents name; 3 days would move 6; none is the current state)? If you accept the young pins, say so and release-policy.json records it.
4. RD-Q-47 / AR-VP-02: may I download the sqlite.org sqlite3.dll to try for grade PASS, or do you accept grade WARN on this PC through Phases 1 to 18? The apsw route also reaches PASS (3.53.4) but needs a second driver backend and an adapter (no DB-API module).
5. RD-Q-53 (gates Phase 2): without a demo account the Phase 2 and Phase 5 exit gates (BX-PROBE-14 and 15, armed stop, dead-man switch) cannot be tested as written. AR-DEMO-01 and AR-DEMO-02 propose they stop being gates and stay UNPROVEN. Do you accept that, and its consequence for Phase 2?
6. PySide6 (can wait for Phase 17): should the optional shell use PySide6-Essentials instead of the 687 MB meta package?
7. Later-phase questions (README RD-Q-48 to RD-Q-57): RD-Q-48/49 (which evidence preconditions of the first GO LIVE remain without a staged allocation; one or two live rungs; AI-set live share below 1.00), RD-Q-50 (optional L2/L3 isolation), RD-Q-51 (monitoring depth for the whole universe), RD-Q-52 (may the AI remove symbols), RD-Q-54 (data sources beyond your three groups), RD-Q-55 (GO LIVE from ctl only), RD-Q-56 (typed confirmation to loosen a class H setting), RD-Q-57 (remove the Telegram and e-mail specification).
8. Do you want Step 1b committed to git? The repository has no commits.
9. Your PC's settings (I will not change them): synchronise the Windows clock before Phase 2 talks to Binance. Optional: grant the symlink privilege (Developer Mode) so the one skipped test can run.

## 12. Recommended next step

1. Read sections 0, 5, 8 and 11; answer questions 1 to 5.
2. After your answers, close out Step 1b in the documents: README RD-S-01, RD-S-09 and the Phase 1 roadmap row; record the answers to D1 and D2; replace or retire gates.md sections 1 to 10 and vp08-import-report-ui-shell.json (this pass produced a scripted ui-shell report that could replace the hand-run one) so one set of numbers exists.
3. Do not start Phase 2 before RD-Q-53 is answered; Phase 2 is PROPOSED until then.
4. If you want grade PASS before Phase 19, decide question 4 first; it changes the Store backend plan.

## 13. Repeat

```
PY = C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe
PY scripts/lock.py verify
PY -m ruff check src tests scripts tools --no-cache ; PY -m ruff format --check src tests scripts tools --no-cache
PY -m mypy --strict --cache-dir .cache/mypy-reporter src tests scripts tools
.venv/Scripts/lint-imports.exe --cache-dir .cache/import-linter-reporter
PY -m pytest -p no:cacheprovider -q            # PYTHONUTF8 unset; repeat with PYTHONUTF8=1
HYPOTHESIS_PROFILE=gate PY -m pytest -p no:cacheprovider -q
PY -X dev -m pytest -p no:cacheprovider -q
PY -X warn_default_encoding -m pytest -p no:cacheprovider -q -W default::EncodingWarning -o filterwarnings=
PY -m pytest -p no:cacheprovider -q --cov --cov-report=term-missing:skip-covered
# clean venv (network for PyPI wheels only):
C:/Python314/python.exe -m venv .cache/reporter/clean-venv
.cache/reporter/clean-venv/Scripts/python.exe -m pip install --isolated --no-cache-dir --no-deps --disable-pip-version-check -r requirements-dev.lock
.cache/reporter/clean-venv/Scripts/python.exe -m pip install --isolated --no-cache-dir --no-deps --no-build-isolation --disable-pip-version-check -e .
.cache/reporter/clean-venv/Scripts/python.exe -I scripts/vp08_import_check.py --dev
```

Scratch tools of this pass (fingerprint.py, scope_scan.py, mutate.py, group_check.py, manifest.py, freeze_vs_lock.py, doc_integrity.py) and logs are under C:/Users/NSDAA/CRYPTO/.cache/reporter/ (git-ignored, not part of the tree); only the pytest and tool forms above are repeatable from a clean checkout.

## 14. Closing update (2026-10-09, after the user's closing answers)

Author: documentation engineer of the Step 1b close-out. Inputs: the user's closing answers (`docs/spec/readme-answers.md`, last table), the supply-chain engineer's record (`pin-moves.md`, `vp08-d2/`), the storage engineer's record (`ar-vp02-result.md`) and the tree as it stands after the documentation pass. Status words as in section 0. This section is the one place where the figures after the re-lock live; `gates.md` points here.

### 14.1 Verdict now

* **Step 1b is BUILT. Every gate that was executed held** (section 5, unchanged in substance): the five exit keys `vp07_recorded`, `ar_vp01_pass`, `vp08_pass`, `boundary_test`, `single_writer_test` and `regression_green` are PASSED as scoped in section 5; the literal VP-07 condition "a fixed release" is still NOT met by the project `.venv` and `C:/Python314` (SQLite 3.50.4, grade WARN) and is met only inside the private runtime of AR-VP-02, which is not adopted.
* **`user_approval` is NOT given.** It is the user's action. Phase 2 needs its own separate approval (RD-Q-01, RD-S-02).
* **`docs_updated`: the items that section 0 item 2 and the row of section 5 listed as open are closed** by the documentation pass (14.5): README RD-S-01, RD-S-09 and the Phase 1 row; the two malformed table rows; the stale sections of `gates.md`; the documents that named a moved pin; RD-Q-53 recorded. Completeness and fidelity of all the amendments in the 13 documents were not judged, as in section 5, so this section does not claim PASSED for `docs_updated` beyond those items.
* D1 (section 0 item 3) is CLOSED: ratified. D2 is CLOSED: cooldown of 3 days adopted and applied. The relayed review counts (section 0 item 4) are unchanged. The report file exists (section 0 item 5 described an earlier state).

### 14.2 What the user decided (closing answers) and what became of it

| Item | Answer (2026-10-09) | State now |
|---|---|---|
| D1, one-off read of the PyPI index (65 requests, release dates only) | RATIFIED; keep `deps/release-ages.json` | `scope_status` of the file reads RATIFIED 2026-10-09. The re-lock read the index once more for 11 wheels (11 requests, same kind). The scope law of Step 1b now names two exceptions to the download rule, both the user's (README RD-S-04) |
| D2, release-age cooldown | 3 days | `deps/release-policy.json` ADOPTED (`accepted_by_user` true, `young_pins` empty). `scripts/lock.py generate --uploaded-prior-to 2026-10-06T00:00:00Z` ran (exit 0, own verify OK): 11 pins moved to older releases, 2 pins left the ui-shell lock, 0 added; 63 distinct packages (65 before). Six runtime pins moved, matching the user's "about 6". Four pins named by the documents moved: Pydantic 2.14.0 to 2.13.5, FastAPI 0.143.0 to 0.142.2, SQLAlchemy 2.1.4 to 2.1.3, PySide6 6.12.0 to 6.11.2. No locked wheel is younger than 3 days (youngest: hypothesis 6.168.5, uploaded 2026-10-05T23:25Z). Full list: `pin-moves.md` |
| AR-VP-02, the one sqlite.org download | YES, this one download only | RAN and PASSED on a private runtime: SQLite 3.53.4, the Store grades PASS there; the stock Python and the `.venv` stay at 3.50.4, WARN; the whole suite passes on it; NOT adopted; embeddable package and install-manager layouts NOT RUN (`ar-vp02-result.md`). Adoption is the user's follow-up RD-Q-58 |
| RD-Q-53, gates that need a Binance demo account | Accepted ("we said remove the demo, trading will be direct") | ARCHITECTURE AR-DEMO-01 and AR-DEMO-02 are DECIDED, the Phase 2 and Phase 5 rows (README section 6, AR-P-02, AR-P-05) lose the label PROPOSED; the facts the demo-based gates would prove stay UNPROVEN and are printed in the GO LIVE package (new line 7 of GL 1.4 and SECURITY 7.2); the software live lock of RD-Q-03 stands. Reading adopted and flagged for the user: BX-PROBE-14 and BX-PROBE-15 keep the recorded-answer rule with a waiver only by a named `user_approval` row, because the question named that consequence and the user accepted it as asked (ARCHITECTURE AR-DEMO-02 says what changes if the user meant otherwise) |

### 14.3 Figures after the re-lock (the one set)

Executed by the documentation pass on the final tree (after all edits to `docs/`), with `PY` = `C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe`:

| Check | Command | Result |
|---|---|---|
| Lock | `PY scripts/lock.py verify` | lock files: OK (offline) |
| Lint | `PY -m ruff check src tests scripts tools --no-cache` | All checks passed |
| Format | `PY -m ruff format --check src tests scripts tools --no-cache` | 139 files already formatted |
| Types | `PY -m mypy --strict --cache-dir .cache/mypy-closeout src tests scripts tools` (cold cache) | Success: no issues found in 138 source files |
| Imports | `.venv/Scripts/lint-imports.exe --cache-dir .cache/import-linter-closeout` | 10 contracts kept, 0 broken |
| Environment | `PY -m pip check --disable-pip-version-check` | No broken requirements found |
| Tests | `PY -m pytest -p no:cacheprovider -q` with `PYTHONUTF8` unset (cp1256) | 2463 passed, 1 skipped, 0 failed (120 s; run again after the last edit of `docs/`: 2463 passed, 1 skipped, 131 s) |
| Tests | the same with `PYTHONUTF8=1` | 2463 passed, 1 skipped, 0 failed (130 s) |
| Documents | table scan over `docs/` (script `.cache/reporter/doc_integrity.py`, git-ignored): rows whose cell count differs from their header, odd code fences, CRLF | 532 tables in 28 files; 0 rows with a different cell count; 0 odd fences; 0 CRLF (the scan reported 2 rows before the pass; run again after the last edit of this section) |

The one skip is unchanged: `tests/unit/store/test_database_aliases.py:385`, the account lacks the symlink privilege. The count moved from 2461 (sections 3 and 5) to 2463 because the re-lock pass changed `tests/unit/scaffold/test_lock.py`: the documented pins were updated, the assertions that encoded the pending state (NOT RATIFIED, PROPOSED) were replaced by adopted-state tests, and 4 tests were added (adopted cooldown, ratified origin, no locked wheel younger than the minimum, cutoff equal to the reference date minus the minimum age). No other test was changed and none weakened (record of the supply-chain engineer, not re-audited here).

Locks after the re-lock (`pin-moves.md`; `scripts/lock.py verify` is the check): `requirements.lock` 37 pins, `requirements-dev.lock` 59, `deps/locks/` core 20, ctl 5, dash 15, harness 12, lab 6, shim 29, ui-shell 9 (was 11); `deps/lock-manifest.json` carries `uploaded_prior_to` 2026-10-06T00:00:00Z.

Taken from the supply-chain engineer's record and NOT re-executed by the documentation pass: the recreation of `.venv` from `requirements-dev.lock` (59 wheels, installed set equal to the lock, 0 extra, 0 missing, 0 version differences); the clean venvs per lock under `vp08-d2/` (all installs exit 0, wheels only, `pip check` clean): runtime 37 pins with 20 of 20 imports, shim 29, harness 12, ctl 5, lab 6, dash 15, core 20 (store smoke: grade WARN, second writer refused), ui-shell 9 pins with 3 of 3 imports (671 MB installed, was 687 MB), and the dev import check in the rebuilt `.venv` 28 of 28. The shim check first exited 1 because the copied checker was too strict; it was corrected and rerun (`vp08-d2/install-summary.txt`).

NOT repeated after the re-lock, so their figures in sections 3 and 7 stand as measured before it: the `gate` Hypothesis profile run, `-X dev`, `-X warn_default_encoding`, the coverage run (98.8 %), the seed sweep, the suite inside a clean dev venv, the 23 independent mutation checks. Nothing suggests they changed; none was run.

### 14.4 Statements of sections 0 to 13 that this section supersedes

| Where | The statement then | Now |
|---|---|---|
| Section 0, verdict items 2 and 3; section 5 rows `docs_updated` and D1 | `docs_updated` PARTIAL with RD-S-01 and RD-S-09 "in progress", two malformed rows; D1 open and NOT RATIFIED | The listed items are closed (14.1, 14.5); D1 ratified |
| Section 0, "What held" and sections 3, 5 | pytest 2461 passed, 1 skipped | 2463 passed, 1 skipped (14.3) |
| Section 2 | locks of 37, 59 and the group locks, ui-shell optional lock of 11 wheels | ui-shell lock 9 pins; the rest as listed (14.3) |
| Section 5, rows "Test: AR-VP-02" and "Exit key vp07_recorded" | AR-VP-02 NOT_RUN, grade stays WARN | AR-VP-02 RAN: PASS on a private runtime, not adopted; the project `.venv` stays WARN |
| Section 6, ui-shell row; section 5 row `vp08_pass` | ui-shell lock 11 wheels, 687 MB, PySide6 6.12.0; the committed `vp08-import-report-ui-shell.json` is HAND-RUN | `vp08-d2/ui-shell.json` is the scripted report of the re-lock (PySide6 6.11.2, 9 pins, 671 MB); the three older `vp08-import-report-*.json` files are the record of the first lock and were kept |
| Section 8, D1 and D2 | open | CLOSED: D1 ratified; D2 3 days adopted and applied |
| Section 8, D3 | pyproject pins `starlette==1.7.0`, the document says ">= 0.48.0" | CLOSED: DEPLOYMENT_DESKTOP section 2 names the locked pin beside the floor |
| Section 8, D4 | ui-shell lock 687 MB with pyside6-webengine and pyside6-pdf | The lock follows PySide6 6.11.2: 9 pins and 671 MB, the two extra wheels are gone; PySide6 6.11.2, PySide6-Addons 6.11.2 (168.2 MB download) and PySide6-Essentials 6.11.2 (76.9 MB) are still the large meta-package set, so the question about PySide6-Essentials only (section 11 item 6) is unchanged; the Addons wheel was not inspected for QtWebEngine |
| Section 8, D11 | `gates.md` sections 1 to 10 stale | CLOSED: retired, replaced by a pointer to this report |
| Section 8, D13 | two malformed table rows (`gates.md` line 129, `research/runtime.md` line 386) | CLOSED: the `gates.md` row went with its retired section, the `runtime.md` row has its pipes escaped; the table scan reports none |
| Section 8, other items | D5 to D10, D12, D14, D15 | UNCHANGED (D15: still no commit) |
| Section 9, S4 | a hash proves identity, not that a day-old release is sound (D2) | The cooldown of 3 days narrows it and does not close it; `pip-audit` and vulnerability-database queries were still not run |
| Section 10 | NOT_RUN: AR-VP-02, "PyPI metadata re-query", `lock.py generate --uploaded-prior-to` against the real index | AR-VP-02 RAN; the metadata read and the `generate` run were done under the ratified D1/D2. Still NOT_RUN or NOT_DONE: the embeddable package and install-manager layouts, `pip-audit`, Python 3.13, the 25-round concurrent-start experiment, mutation replay of W1, W2, W11, F6, F18, git commit |
| Section 11 | the questions asked of the user | answered below (14.6) |
| Section 12 | recommended next step 1 to 4 | steps 1 to 3 done by the user's answers (questions 1 to 5 of section 11) and the documents are closed out; step 4 (AR-VP-02) done, adoption open |
| `gates.md` | sections 1 to 10 with the figures of the Verify phase | retired; this report is the one set of numbers |

### 14.5 What the documentation pass edited

Documents (each with a row in its own "Amendments 2026-10-09" section, labelled; names are append-only, so old text was annotated in place and not deleted):

* Pins, label "PIN MOVED 2026-10-09 per D2": `DEPLOYMENT_DESKTOP.md` section 2 (each moved row, the DP-02 sentence, an Amendments row; the Starlette entry names the locked pin, D3); `GLOSSARY.md` (D-03, D-17, G-RV-01); `README.md` (G-RV-01); `research/runtime.md` (PKG-03, PKG-04, RT-R11, a new Amendments section); `ARCHITECTURE.md` section 7 (a note, because the table names no pin; AR-T-03, AR-RV-01, AR-A-06 closed). Every other document was searched for the old versions (2.14.0, 0.143, 2.1.4, 6.12.0, pydantic-core, pycparser, opentelemetry, iniconfig): no other mention exists outside the Step 1b evidence files, which record the first lock.
* RD-Q-53 accepted: `ARCHITECTURE.md` (AR-D-04, AR-DEMO-01, AR-DEMO-02, AR-P-02, AR-P-05, AR-UR-03: DECIDED); `README.md` (section 6 intro, Phase 2 and Phase 5 rows, RD-L-03, RD-L-05, RD-L-08, RD-A-11, RD-RV-01, RD-RV-02, 7.1 alignment table, Arabic summary); `GLOSSARY.md` (1.4 package line 7, open conflict C2); `SECURITY.md` (7.2 line 7, SC-X09, SC-RV-02, SC-C5); `EXECUTION.md` (EX-R11, open item 5); `RECONCILIATION.md` (open item 4); `TOOLS.md` (RV-TL-06); `research/binance.md` (Amendments note). The software live lock of RD-Q-03, the recorded-answer rule of BX-PROBE-14 and BX-PROBE-15 and every other non-negotiable the user did not change were not touched.
* Step 1b state: `README.md` RD-S-01, RD-S-04, RD-S-09, new RD-S-11, the Phase 1 roadmap row, RD-L-11, RD-RV-03, the answers rows (RD-Q-01, RD-Q-47, new rows D1, D2, AR-VP-02, RD-Q-53), new follow-up RD-Q-58 (adoption of the private SQLite runtime), the Arabic summary; `ARCHITECTURE.md` header, AR-D-05, AR-T-04, AR-D-07, AR-P-01, AR-RV-07, the open-questions status and Q-AR-06; `SECURITY.md` section 11 (new row "Release age", the cooldown, the ratified exception, the rule for a non-PyPI binary).
* Evidence: `gates.md` (sections 1 to 10 retired, section 11 annotated, a close-out round section); this section 14 and the banner above section 0; dated status notes at the top of `environment.md`, `ar-vp-experiments.md`, `vp07-sqlite.md`; closing notes in `ar-vp02-result.md` (section 10) and `pin-moves.md` (section 3). `spec/readme-answers.md` was not touched: it is the user's record.
* Not edited: `AI_PROVIDERS.md`, `AI_AGENT.md`, `RISK_PORTFOLIO.md`, `MARKET_INTELLIGENCE.md`, `LEARNING_RESEARCH.md` (no pin, no RD-Q-53 text, no AR-VP-02 text in them).

Checks run on the final tree: the table scan and the suite of 14.3 (it includes the tests that read documents: `test_layout.py` reads ARCHITECTURE section 6, `test_lock.py` compares DEPLOYMENT_DESKTOP section 2 with the lock, `test_documented_names.py` compares GL 2.14, `test_deferred_keys.py` reads the Amendments sections of EXECUTION and DEPLOYMENT_DESKTOP).

### 14.6 Section 11 of this report: where each question stands

| Item of section 11 | State |
|---|---|
| 1 Approve Step 1b as reported | OPEN: waits for the user (`user_approval`) |
| 2 D1 | ANSWERED: ratified |
| 3 D2 | ANSWERED: 3 days |
| 4 RD-Q-47 / AR-VP-02 | ANSWERED: yes to the one download; the experiment PASSED; adoption OPEN as RD-Q-58 |
| 5 RD-Q-53 | ANSWERED: accepted |
| 6 PySide6-Essentials instead of the meta package | OPEN (can wait for Phase 17); the lock is 671 MB with PySide6 6.11.2 |
| 7 RD-Q-48 to RD-Q-52, RD-Q-54 to RD-Q-57 | OPEN, not decided anywhere in the documents |
| 8 Commit Step 1b to git | OPEN: the repository still has no commit; nothing was committed |
| 9 PC settings (synchronise the Windows clock before Phase 2; optionally the symlink privilege) | OPEN, for the user; nothing was changed |

### 14.7 What is NOT done

* No approval of Step 1b exists; nothing of Phase 2 was started. No git commit was made.
* AR-VP-02 is not adopted: no runtime build tool, no pin record for the DLL, no check of its hash, no `scripts/lock.py` coverage, no DEPLOYMENT_DESKTOP or SECURITY pin row for a non-PyPI binary, no audit record of the engine source id (all listed in `ar-vp02-result.md` section 8). The default of RD-Q-47 ("require PASS before Phase 19 unlocks GO LIVE") is recorded as accepted and is Phase 19 work; no Step 1b code enforces it.
* The interpretation of RD-Q-53 for BX-PROBE-14 and BX-PROBE-15 (14.2) is the documentation engineer's reading and needs the user's word if it is wrong.
* The completeness and fidelity of the amendments across the 13 documents were not judged. The open later-phase questions RD-Q-48 to RD-Q-52 and RD-Q-54 to RD-Q-58 are not decided and no document was written to decide them.
* The independent re-runs listed in 14.3 as not repeated.

<!-- Written by the main assistant from the step reporter's returned text; the reporter subagent was refused permission to write this file. Section 14 and the banner above section 0 were added by the Step 1b close-out documentation pass. -->

## 15. Closing update 2026-10-09: the step reporter's fresh verification

Author: step reporter of the close-out. The task text named this section "14"; section 14 already exists (written by the documentation pass), so this one is numbered 15 to keep the references "14.x" unambiguous. Status words as in section 0. Unlike section 14.3, which took part of its figures from the engineers' records, **every figure below comes from a command that this pass executed on this PC on 2026-10-09 (PC clock 14:53Z to 15:30Z, not synchronised, S8) on the tree as it stands**, or is labelled otherwise. `PY` = `C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe`. Scratch scripts and logs of this pass: `C:/Users/NSDAA/CRYPTO/.cache/closing/` (git-ignored, not part of the tree); the throwaway venvs of this pass were deleted at the end.

### 15.1 Verdict in one place

**Step 1b is COMPLETE PENDING USER APPROVAL.** Every gate that can be executed was executed fresh and held; nothing failed. What stays outside that sentence: `user_approval` (the user's action, NOT given), the open later-phase questions (15.9), the limits of 15.10 (fidelity of the amendments not judged, the identity of the two critical review findings unknown to the reporter, AR-VP-02 not adopted) and the NOT RUN list. This is not a claim that Phase 2 may start: it needs its own separate approval (RD-Q-01, RD-S-02).

### 15.2 Method, scope law, network, deviations of this pass

* Tree: 209 files (src, tests, scripts, tools, config, deps, docs and the root files; SHA-256 over path and content; `.cache/reporter/fingerprint.py`) had fingerprint `a0ad3aeee549be5c` before the first command and after the last one: this pass changed nothing in the tree before it wrote this section, and no other agent changed it while it ran. `git status` still lists every file as untracked; there is no commit (D15).
* Network use, complete: pip against PyPI (index and wheel files) for nine clean venvs from the locks, 192 wheels (dev 59, runtime 37, shim 29, harness 12, ctl 5, lab 6, dash 15, core 20, ui-shell 9), every download a `.whl` (zero sdist or archive lines in any install log), plus two `--dry-run` downloads of one small wheel (the hash negative test). No urllib, no index query of my own, no sqlite.org traffic (the AR-VP-02 download is not repeated; its recorded hashes were re-checked offline), no Binance or provider host.
* Deviations from the task text, each small: (1) clean venvs were created with `C:/Python314/python.exe -m venv` (the documented command of `deps/README.md`; the base interpreter of `.venv`) and the AR-VP-02 checks ran on the private venv `.cache/venv-private`, not on `.venv`; everything else used `PY`. (2) My first `freeze_vs_lock` call passed a relative interpreter path and crashed in all nine venvs (my script error, not a product fault); I repeated it with absolute paths and quote only that result. (3) The scratch group checker `group_check.py` of the previous reporter still forbids `cryptography` and `httpx2` in the shim group and exited 1; this is the known S1 expectation error (section 6, second note), so I ran a corrected check (15.4). (4) Section number 15 instead of 14 (above).

### 15.3 Fresh counts

| Check | Command (from `C:/Users/NSDAA/CRYPTO`) | Result |
|---|---|---|
| Lock | `PY scripts/lock.py verify` | lock files: OK (offline) |
| Lint | `PY -m ruff check src tests scripts tools --no-cache` (ruff 0.16.10) | All checks passed |
| Format | `PY -m ruff format --check src tests scripts tools --no-cache` | 139 files already formatted |
| Types | `PY -m mypy --strict --cache-dir .cache/mypy-closing-reporter src tests scripts tools` (mypy 2.4.0, cold cache) | Success: no issues found in 138 source files |
| Imports | `.venv/Scripts/lint-imports.exe --cache-dir .cache/import-linter-closing-reporter` | 79 files, 176 dependencies; 10 contracts kept, 0 broken |
| Environment | `PY -m pip check --disable-pip-version-check` | No broken requirements found; installed set equals `requirements-dev.lock`: 59 pinned, 0 missing, 0 version differences, 0 extra besides pip 26.1.2 and the project |
| Tests, `PYTHONUTF8` unset (cp1256) | `PY -m pytest -p no:cacheprovider -q` | 2463 passed, 1 skipped, 0 failed (140.3 s) |
| Tests, `PYTHONUTF8=1` | same | 2463 passed, 1 skipped, 0 failed (134.5 s) |
| Tests, Hypothesis profile `gate` | `HYPOTHESIS_PROFILE=gate PY -m pytest ...` | 2463 passed, 1 skipped (170.4 s) |
| Tests, `-X dev` | `PY -X dev -m pytest ...` | 2463 passed, 1 skipped (142.6 s) |
| Tests, `-X warn_default_encoding` | `PY -X warn_default_encoding -m pytest ... -W default::EncodingWarning -o filterwarnings=` | 2463 passed, 1 skipped; 0 EncodingWarning lines in the log (132.9 s); the same flags print the warning for a bare `open()` (the instrument works) |
| Tests with coverage | `PY -m pytest ... --cov --cov-report=term-missing:skip-covered` | 2463 passed, 1 skipped; src branch coverage 98.8 % (2009 statements, 20 missed, 504 branches, 10 partial), the same figures as section 3 (133.0 s) |
| Tests in a clean venv | the dev-lock venv of 15.4, `python -m pytest ...` | 2463 passed, 1 skipped (144.8 s) |
| Tests on the private SQLite runtime | `.cache/venv-private`, SQLite 3.53.4 (15.6) | 2463 passed, 1 skipped (138.7 s) |
| Documents | `PY -I .cache/reporter/doc_integrity.py` | 28 files, 532 tables, 0 rows with a wrong cell count, 0 odd code fences, 0 CRLF |
| Mutation replay | `PY .cache/reporter/mutate.py` on a scratch copy (baseline 980 passed, 1 skipped) | 23 of 23 KILLED: S1 to S7, C1 to C6, K1 to K6, B1 to B4; K1 to K4 are caught by `test_repository_lock_files_verify`, K6 by `test_locked_versions_equal_the_pins_of_deployment_desktop_section_2` |

By area (identical in the `PYTHONUTF8` unset and `=1` junit files): tests/architecture 77; tests/unit/boundary 327; tests/unit/config 1382; tests/unit/domain 9; tests/unit/scaffold 179 (layout 70, lock 86, hypothesis 10, tooling 13; section 3 had 177 with lock 84); tests/unit/store 489 passed and 1 skipped. Total 2463 passed, 1 skipped, 0 failed; the empty directories (contract, integration, probes, security, sim, soak) hold nothing by design. The one skip is unchanged: `tests/unit/store/test_database_aliases.py:385`, the account lacks the symlink privilege. After this section was appended (the only file of the tree that changed during the pass; fingerprint `469780846b7f3759`) the tests that read documents were run again (`tests/unit/scaffold`, `test_deferred_keys.py`, `test_documented_names.py`, `test_engineering_bounds.py`): 509 passed, and the table scan over `docs/` reports 538 tables, 0 wrong rows. The full suite was not repeated after the append; no test reads this report.

### 15.4 Clean venvs: hash-pinned install and import on CPython 3.14.6

Method as section 6: `C:/Python314/python.exe -m venv <dir>`; `pip install --isolated --no-cache-dir --no-deps --disable-pip-version-check -r <lock>` (the flags `--require-hashes` and `--only-binary=:all:` are inside every lock); `pip check`; installed set compared with the lock; imports under `python -I`. Every venv reports Python 3.14.6. Every install exited 0, every download was a wheel, every `pip check` was clean, and in every venv the installed set equals the lock (0 missing, 0 version differences, 0 extra besides pip 26.1.2 and, in the dev venv, the project).

| Venv | Lock (pins) | Install | Imports |
|---|---|---|---|
| dev | `requirements-dev.lock` (59) + project (`--no-build-isolation --no-deps -e .`) | exit 0, 128 s, project install exit 0, `pip check` clean after both | `scripts/vp08_import_check.py --dev`: 28 of 28, `all_ok` true |
| runtime | `requirements.lock` (37) | exit 0, 53 s | `scripts/vp08_import_check.py`: 20 of 20, `all_ok` true (pydantic 2.13.5, pydantic-core 2.46.5, SQLAlchemy 2.1.3, fastapi 0.142.2, starlette 1.7.0 among them) |
| shim | `deps/locks/shim.lock` (29) | exit 0, 38 s | corrected check passes: `trader_shim` and `trader_domain` alone load none of trader, SQLAlchemy, Alembic, numpy, FastAPI, websockets, pytest, hypothesis, cryptography, win32cred, httpx2, sqlite3; importing `mcp` afterwards loads `cryptography` and `httpx2` (its own closure, S1; AR-B-01-NOCRED is about project imports) |
| harness | `harness.lock` (12) | exit 0, 23 s | trader_harness, trader_domain, httpx2, pywintypes; none of the forbidden loaded |
| ctl | `ctl.lock` (5) | exit 0, 8 s | trader_ctl, trader_domain; none of the forbidden loaded |
| lab | `lab.lock` (6) | exit 0, 22 s | trader_lab, trader_domain, numpy; none of the forbidden loaded |
| dash | `dash.lock` (15) | exit 0, 28 s | trader_dash, trader_domain, FastAPI, Starlette, uvicorn, SQLAlchemy; none of the forbidden loaded |
| core | `core.lock` (20) | exit 0, 46 s | trader, trader.config, trader.store, trader_domain, SQLAlchemy, Alembic, httpx2, websockets, cryptography, win32cred; 47 registered keys; Store smoke without pytest: reader read 1 row, grade WARN (SQLite 3.50.4), SW-1, SW-2, SW-5 VERIFIED, SW-3, SW-4 BUILD_VERIFIED, a second writer refused (`WriterLockHeldError`), a reader `wal_checkpoint` refused (`ReadOnlyViolationError`) |
| ui-shell (optional) | `ui-shell.lock` (9) | exit 0, 32 s, 671 MB installed | PySide6, PySide6.QtCore, shiboken6, all 6.11.2: 3 of 3, `all_ok` true (the project's own `vp08_import_check` functions) |

Hash negative test, repeated with real downloads (`--ignore-installed --dry-run`, one-pin lock files made from `annotated-doc==0.0.5` of `requirements.lock`): the lock with the first hex digit of the hash changed ended with "THESE PACKAGES DO NOT MATCH THE HASHES FROM THE REQUIREMENTS FILE", exit 1; the genuine one printed "Would install annotated-doc-0.0.5", exit 0. The check can fail.

### 15.5 Cooldown outcome (D2, 3 days)

Independent check (`.cache/closing/age_check.py`, offline; it parses all nine lock files and compares each pin and hash with `deps/release-ages.json`):

| Fact | Result |
|---|---|
| Policy | `deps/release-policy.json`: `min_release_age_days` 3, `uploaded_prior_to` 2026-10-06T00:00:00Z, `age_reference_date` 2026-10-09, `accepted_by_user` true, `accepted_on` 2026-10-09, `young_pins` empty. `deps/lock-manifest.json`: `uploaded_prior_to` 2026-10-06T00:00:00Z, Python 3.14.6 |
| Locks | pins per lock: runtime 37, dev 59, core 20, ctl 5, dash 15, harness 12, lab 6, shim 29, ui-shell 9; exactly one hash per pin; 63 distinct packages, each at one version in every lock that holds it (the first lock had 65, per `pin-moves.md`) |
| Age records | 63 records for 63 locked wheels, every record matched to the locked hash (`index_sha256_matches_lock` true for all), none unused, none yanked |
| Younger than 3 days | **none.** Every locked wheel was uploaded before 2026-10-06T00:00:00Z. The youngest is hypothesis 6.168.5, uploaded 2026-10-05T23:25Z: 3.02 days old at the reference instant (2026-10-09 00:00Z), about 3.6 days at this pass's clock reading |
| Pins moved | present at the new version in the locks: pydantic 2.13.5, pydantic-core 2.46.5, fastapi 0.142.2, sqlalchemy 2.1.3, pyside6, pyside6-addons, pyside6-essentials and shiboken6 6.11.2, pycparser 3.0, opentelemetry-api 1.45.0, iniconfig 2.3.0 (11 pins); `pyside6-pdf` and `pyside6-webengine` are absent (2 left); no pin added |
| Evidence | `docs/evidence/step-1b/pin-moves.md` (each pin with old and new version and upload dates), `vp08-d2/*.json` (the engineers' import reports of the new locks), `deps/release-ages.json`, this section |

What this check does not show: the old pin versions and the count "11 moved, 2 left, 65 to 63" rest on `pin-moves.md`, because the locks were regenerated in place and there is no commit or backup of the earlier lock (D15); only the end state is verified here. The upload times are those PyPI reported to the ratified reads of 2026-10-09; I did not query PyPI again.

### 15.6 AR-VP-02 outcome

AR-VP-02 RAN under the user's one allowed download and **reached grade PASS on a private runtime; it is NOT adopted.** Re-checked here, offline, from the files kept in the project:

| Check | Result |
|---|---|
| The one download | `.cache/sqlite-dll/sqlite-dll-win-x64-3530400.zip`, 1,370,147 bytes (SQLite 3.53.4); SHA3-256 `deddee963c810d1eeac3ce5e15c7c41da21a1c54d7a39cf54fbf577d2f50de3a` equals the value that `ar-vp02-result.md` section 3.1 quotes from the download page (I did not re-read sqlite.org); two members only (`sqlite3.dll`, `sqlite3.def`), `testzip` clean |
| The DLL in use | SHA-256 `ab57d0437795ecc757cb693f32ea224173fa9856594d95cfa6b5033e645cd1ec` for the extracted file and for `.cache/private-runtime/DLLs/sqlite3.dll` (identical); the stock `C:/Python314/DLLs/sqlite3.dll` still has the SHA-256 that begins `3557565665e608cd`, the value recorded before the build: the system Python is untouched |
| Literal VP-07 command `python -I -c "import sqlite3; print(sqlite3.sqlite_version)"` | private runtime base 3.53.4; private venv 3.53.4; project `.venv` 3.50.4; `C:/Python314` 3.50.4 |
| Store grade, same runner on both (real `Store`: writer, reader, `grade()`) | private venv: **PASS**, label none, `fixed_release` true; project `.venv`: WARN, label `WAL_RESET_EXPOSURE`, `fixed_release` false. SW-1, SW-2, SW-5 VERIFIED and SW-3, SW-4 BUILD_VERIFIED on both; on both a second writer is refused (`WriterLockHeldError`) and a reader checkpoint is refused (`ReadOnlyViolationError`) |
| Suite on the private venv | 2463 passed, 1 skipped, 0 failed; the venv's installed set equals `requirements-dev.lock` (59 pinned, 0 missing, 0 version differences, 0 extra besides pip and the project) |
| Lock files, `pyproject.toml`, code, tests | unchanged by AR-VP-02 (`lock.py verify` OK; fingerprint unchanged) |

Not re-run by me: the PE and compile-option inspection, the AR-VP-01 measurement on 3.53.4, the mixed-engine WAL test, the preload probe (all in `ar-vp02-result.md`, taken as the storage engineer's record). The literal VP-07 condition "a fixed release" is met only inside the private runtime; the project `.venv` stays at 3.50.4 and WARN. Open risks of adoption are unchanged (`ar-vp02-result.md` section 8.3): the sqlite.org DLL is unsigned, its hash comes from the same site, its compile options differ, the runtime copy is frozen at CPython 3.14.6. The embeddable package and the install-manager layouts are NOT RUN. Adoption is the user's follow-up RD-Q-58.

### 15.7 Decisions recorded, and the documents

| Item | State | Checked here |
|---|---|---|
| D1, one-off PyPI index read | RATIFIED 2026-10-09 | `deps/release-ages.json` `scope_status` reads RATIFIED 2026-10-09; `spec/readme-answers.md` last table row D1. Note: the answer names 65 requests; the re-lock added a second read of 11 requests of the same kind (76 in all, `provenance` of the file), covered by the close-out task text and not named in the user's answer. The user may want to confirm it |
| D2, cooldown 3 days | ADOPTED and applied | 15.5 |
| AR-VP-02, one sqlite.org download | RAN, PASS on a private runtime, not adopted | 15.6 |
| RD-Q-53, no demo account | ACCEPTED ("we said remove the demo, trading will be direct") | ARCHITECTURE AR-DEMO-01 reads DECIDED 2026-10-09; README row RD-Q-53 reads ACCEPTED; the demo-based facts stay UNPROVEN and are printed in the GO LIVE package; the software live lock of RD-Q-03 is not touched. The reading for BX-PROBE-14 and BX-PROBE-15 (recorded answer, waiver only by a named `user_approval` row) is the documentation engineer's and needs the user's word if it is wrong (14.2) |

Documents amended (as reported in 14.5; the checks below are presence and mechanical checks, not a judgement of wording): 15 files carry an "Amendments 2026-10-09" heading (the 13 owner documents, `research/runtime.md`, `research/binance.md`); the label "PIN MOVED 2026-10-09" occurred 28 times in 11 files before this section was added; README holds RD-S-01, RD-S-09 (BUILT, verification passed as reported, awaiting approval), the new RD-S-11 and the follow-up RD-Q-58; SECURITY section 11 has the row "Release age"; the table scan is clean (15.3); `test_lock.py` compares DEPLOYMENT_DESKTOP section 2 with the locks and passes, and the replay of mutation K6 shows that it fails when the table is wrong. A scan of `docs/` for the old versions (2.14.0, 0.143.0, 2.1.4, 6.12.0, pydantic-core 2.50, pycparser 3.1, opentelemetry-api 1.45.1, iniconfig 2.3.1) found 62 lines; 6 have no label word within three lines, all of them in Step 1b evidence files that record the first lock (`environment.md` 4 lines, `ar-vp-experiments.md` 1, and the original ui-shell row of this report's section 6, superseded by 14.4); outside `docs/evidence/` none. The scan is a heuristic.

### 15.8 Other observations of this pass

* The user's answer D2 expects "about 6 runtime pins named by the documents" to move. Six runtime pins did move, but only three of them are named by the documents (pydantic, FastAPI, SQLAlchemy); the other three are transitive (pydantic-core, pycparser, opentelemetry-api). The fourth document-named pin, PySide6, is in the optional ui-shell lock. The work matches the count, not the qualifier; I report it so that the user can see it.
* Older releases are what the cooldown buys: the moved pins are older than the versions the documents named, so they may lack fixes of the newer ones. `pip-audit` and vulnerability-database queries were not run (S4 stands).
* The committed `vp08-import-report-*.json` files record the first lock and were kept (14.4). My own clean-venv reports are scratch under `.cache/closing/venvs/` (git-ignored).

### 15.9 Remaining open items

1. **`user_approval`**: the user has not approved Step 1b. Phase 2 needs its own separate approval.
2. **RD-Q-58**: adopt the private SQLite runtime (a), adopt it at a later phase (b), or keep WARN and drop the requirement of PASS before GO LIVE (c). The accepted default of RD-Q-47 ("require PASS before Phase 19") is Phase 19 work; no Step 1b code enforces it.
3. Optional PySide6 shell: Essentials only instead of the meta package (can wait for Phase 17). The lock is 671 MB with PySide6 6.11.2; I did not inspect the Addons wheel for QtWebEngine.
4. Later-phase questions RD-Q-48 to RD-Q-52 and RD-Q-54 to RD-Q-57 (and RD-Q-58 above): not decided in any document.
5. Git: the repository has no commit; nothing was committed (D15).
6. The user's PC (not changed): synchronise the Windows clock before Phase 2 talks to Binance; optionally grant the symlink privilege so the one skipped test can run.
7. Recorded debts unchanged: D5 to D10, D12, D14, D15 (section 8, 14.4).
8. The reading of RD-Q-53 for BX-PROBE-14 and BX-PROBE-15 (15.7).

### 15.10 What is NOT done, and what the verdict does not say

* NOT RUN, unchanged: the embeddable package and install-manager layouts of AR-VP-02; Smart App Control ON, WDAC, AppLocker with a rule; `pip-audit` and vulnerability-database queries; any run on Python 3.13; the "25 rounds x 8 concurrent starts" experiment; AR-VP-03 (`apsw`) re-run; the WAL-reset bug itself, power-loss durability, antivirus load, other Windows builds or volumes; probe, soak, SIM, contract and security suites (empty directories); the mutation replay of W1, W2, W11, F6, F18 (the 23 mutations above are the ones the reporter owns; those five rest on the fix agents' records); the AR-VP-01 raw measurement runner (`test_ar_vp01.py` ran inside every suite run, on both engines).
* Not judged: completeness and fidelity of the amendments across the documents; a full document-versus-document cross-check (the row "Test: cross-check" of section 5 stays PARTIAL as scoped there: the executable code-versus-document checks all passed).
* Not known to the reporter: which findings of the review were the 2 critical ones (section 0 item 4, unchanged). Every fix result touching a safety property was re-verified in section 7, and the mutations above still die.
* The verdict "COMPLETE PENDING USER APPROVAL" reads the cross-check row and `docs_updated` as scoped in sections 5 and 14.1. If either is read as a blocker, the verdict falls back to "not complete".
* No commit, no approval, nothing of Phase 2 started.

### 15.11 The gate table of section 5, updated

Only the rows whose facts changed carry new text; "unchanged" means the statement of section 5 holds and its figure was re-measured here where a figure exists.

| Gate | Status now | Evidence now (this pass) |
|---|---|---|
| Deliverable: packages | PASSED, unchanged | `test_layout.py` 70 passed; 138 `.py` files pass ruff, mypy --strict |
| Deliverable: hash-pinned lock file | PASSED | `lock.py verify` OK; re-locked with the 3-day cutoff (15.5); dev-lock install into a clean venv exit 0, 59 wheels, installed set equals the lock; hash negative test repeated (15.4) |
| Deliverable: configuration schema and loader | PASSED, unchanged | 1382 config tests passed; 47 keys |
| Deliverable: helpers | PASSED, unchanged | 9 tests |
| Deliverable: Store opener with single-writer guard | PASSED, unchanged | 489 passed + 1 skipped; core venv smoke (15.4) |
| Exit key vp07_recorded | PASSED as scoped; NEW fact | project `.venv` and `C:/Python314`: 3.50.4, grade WARN `WAL_RESET_EXPOSURE` (as section 5); private runtime: 3.53.4, grade PASS (15.6), not adopted |
| Exit key ar_vp01_pass | PASSED, unchanged | `test_ar_vp01.py` green in every suite run; raw runner not re-run (15.10) |
| Exit key vp08_pass | PASSED | clean venvs of 15.4 on the re-locked pins: dev 28 of 28, runtime 20 of 20, six process groups, ui-shell 9 pins 3 of 3, every install exit 0, `pip check` clean |
| Exit key boundary_test | PASSED | 10 contracts kept, 0 broken; architecture 77, boundary 327; B1 to B4 replayed: killed |
| Exit key single_writer_test | PASSED | 489 store tests; S1 to S7 replayed: killed |
| Exit key regression_green | PASSED | 2463 passed, 1 skipped, 0 failed in eight suite runs (six configurations on `.venv`, one in a clean dev venv, one on the private SQLite runtime, 15.6) on one tree (15.3); not a claim that every test is stable |
| Exit key docs_updated | PASSED as scoped, fidelity NOT judged (was PARTIAL) | the items section 5 listed as open are closed (14.1, 14.5, 15.7); zero malformed table rows; completeness and fidelity of the amendments were not judged |
| Exit key user_approval | NOT_RUN, unchanged | the user has not approved Step 1b |
| Test: cross-check | PARTIAL, unchanged | executable cross-checks pass, including `test_lock.py` against DEPLOYMENT_DESKTOP section 2 after the pin moves |
| Test: AR-VP-02 | RAN: PASS on a private runtime, not adopted (was NOT_RUN) | 15.6 |
| Test: AR-VP-03 | NOT_RUN in this pass, unchanged | measured earlier, not adopted |

### 15.12 Repeat

```
PY = C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe
bash .cache/closing/run_toolchain.sh      # lock verify, ruff, mypy --strict, lint-imports, pip check, pytest with PYTHONUTF8 unset and =1
bash .cache/closing/run_clean_venvs.sh    # network: PyPI wheels only; eight venvs from the locks, pip check, imports
bash .cache/closing/run_extra.sh          # ui-shell venv, hash negative test, suite in the clean dev venv and in the private venv
bash .cache/closing/run_more.sh           # gate profile, -X dev, -X warn_default_encoding, coverage, 23-mutation replay
PY -I .cache/closing/age_check.py         # offline cooldown check of all locks
```

Only the pytest, ruff, mypy, import-linter and `lock.py` forms are repeatable from a clean checkout; the scripts above are scratch and git-ignored.

<!-- Section 15 was written by the Step 1b close-out step reporter after running the verification of 15.3 to 15.6 on the tree with fingerprint a0ad3aeee549be5c. -->

