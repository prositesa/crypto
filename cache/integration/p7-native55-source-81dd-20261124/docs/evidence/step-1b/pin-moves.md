# Pin moves of the release-age re-lock (Step 1b closing answer D2)

Date: 2026-10-09. Author: supply-chain engineer. Every number below comes from a command executed on this PC on 2026-10-09 (the PC's clock read 13:30Z when the work began; that clock is not synchronised, report S8) or from `deps/release-ages.json`. Status words: PASSED, NOT_RUN.

## 1. Decision and method

* Decision (user, `spec/readme-answers.md`, "Step 1b closing answers"): D1 the one-off PyPI index read is RATIFIED and `deps/release-ages.json` is kept; D2 a release-age cooldown of 3 days, `release-policy.json` with `accepted_by_user` true and cutoff 3 days.
* Cutoff: `2026-10-06T00:00:00Z`, which is the reference date 2026-10-09 at 00:00 UTC minus 3 days (the convention of `scripts/lock.py young_wheels` and of the ratchet test). The re-lock ran at about 13:31Z on 2026-10-09, so every locked wheel was in fact about 13.5 hours older than computed. A wheel uploaded on 2026-10-06 between 00:00Z and 13:31Z was already 3 days old at run time but is not eligible under this cutoff; none of the pins above was in that window (iniconfig 2.3.1, uploaded 2026-10-06T22:48Z, and opentelemetry-api 1.45.1, uploaded 2026-10-06T17:32Z, were younger than 3 days at run time as well).
* The four direct pins that the cutoff hides were edited in `pyproject.toml` (every requirement there is an exact `name==version` pin, so the resolver cannot move them by itself): `pydantic==2.13.5`, `SQLAlchemy==2.1.3` (base set and `core` and `dash` groups), `fastapi==0.142.2`, `PySide6==6.11.2`. The new numbers are those chosen by pip for the unpinned name with the same cutoff, that is the newest release at least 3 days old (`pip install --dry-run --uploaded-prior-to 2026-10-06T00:00:00Z <name>`, wheels only, win_amd64, CPython 3.14.6).
* Command: `C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe scripts/lock.py generate --uploaded-prior-to 2026-10-06T00:00:00Z`: exit 0, 53 s, then its own `verify`: "lock files: OK". It rewrote `requirements.lock`, `requirements-dev.lock`, the seven `deps/locks/*.lock` and `deps/lock-manifest.json` (which now carries `"uploaded_prior_to": "2026-10-06T00:00:00Z"`).
* Result: distinct packages 65 before, 63 after. `requirements.lock` 37 pins before and after, `requirements-dev.lock` 59 before and after. 11 pins moved to an older release, 2 pins left (they exist only in the metadata of PySide6 6.12.0), 0 pins were added.
* No locked wheel is younger than 3 days now. The youngest are hypothesis 6.168.5 (dev, uploaded 2026-10-05T23:25Z, 3.02 days old at the reference instant), rpds-py 2026.9.1 (2026-10-04T16:30Z), websockets 17.2 (2026-10-03T14:54Z), ast-serialize 0.12.1 (2026-10-03T12:24Z) and SQLAlchemy 2.1.3 (2026-10-03T02:49Z). 52 of the 63 records are unchanged from the first index read; 11 were added by a second read (11 index requests, `deps/release-ages.json` "provenance").

## 2. Every pin that moved or left

Dates are upload times (UTC) from `deps/release-ages.json`. "Locks" names the lock files that hold the pin (runtime = `requirements.lock`, dev = `requirements-dev.lock`, the rest are `deps/locks/<name>.lock`). "Named by a document" is YES when a document in `docs/` outside the Step 1b evidence names that version.

| Pin | Old version (uploaded) | New version (uploaded) | Locks | Named by a document |
|---|---|---|---|---|
| pydantic | 2.14.0 (2026-10-08 14:34Z) | 2.13.5 (2026-08-28 14:03Z) | all 9: runtime, dev, core, ctl, dash, harness, lab, shim, ui-shell | **YES** (section 3) |
| fastapi | 0.143.0 (2026-10-08 12:29Z) | 0.142.2 (2026-09-30 09:51Z) | runtime, dev, dash | **YES** (section 3) |
| sqlalchemy | 2.1.4 (2026-10-07 18:22Z) | 2.1.3 (2026-10-03 02:49Z) | runtime, dev, core, dash | **YES** (section 3) |
| pyside6 | 6.12.0 (2026-10-08 09:11Z) | 6.11.2 (2026-08-18 06:37Z) | ui-shell | **YES** (section 3) |
| pydantic-core | 2.50.0 (2026-10-08 14:28Z) | 2.46.5 (2026-08-28 09:59Z) | all 9 (required by pydantic) | no (follows pydantic) |
| pycparser | 3.1 (2026-10-08 12:26Z) | 3.0 (2026-01-21 14:26Z) | runtime, dev, core, shim (required by cffi) | no |
| opentelemetry-api | 1.45.1 (2026-10-06 17:32Z) | 1.45.0 (2026-09-25 12:32Z) | runtime, dev, dash, shim (required by fastapi and mcp) | no; research/runtime.md line 160 names only the floor "opentelemetry-api>=1.28", which 1.45.0 meets |
| iniconfig | 2.3.1 (2026-10-06 22:48Z) | 2.3.0 (2025-10-18 21:55Z) | dev (required by pytest) | no |
| pyside6-addons | 6.12.0 (2026-10-08 09:08Z) | 6.11.2 (2026-08-18 06:36Z) | ui-shell | no (follows PySide6) |
| pyside6-essentials | 6.12.0 (2026-10-08 09:10Z) | 6.11.2 (2026-08-18 06:36Z) | ui-shell | no (follows PySide6) |
| shiboken6 | 6.12.0 (2026-10-08 09:10Z) | 6.11.2 (2026-08-18 06:37Z) | ui-shell | no (follows PySide6) |
| pyside6-pdf | 6.12.0.140 (2026-10-08 09:07Z) | LEFT the lock | ui-shell | no |
| pyside6-webengine | 6.12.0.140 (2026-10-08 09:06Z) | LEFT the lock | ui-shell | no |

Per lock file (pins before and after, moved, left): requirements.lock 37 to 37, 6 moved (fastapi, opentelemetry-api, pycparser, pydantic, pydantic-core, sqlalchemy); requirements-dev.lock 59 to 59, 7 moved (those six and iniconfig); core 20 to 20, 4 moved; ctl 5 to 5, 2 moved; dash 15 to 15, 5 moved; harness 12 to 12, 2 moved; lab 6 to 6, 2 moved; shim 29 to 29, 4 moved; ui-shell 11 to 9, 6 moved and 2 left. The six runtime pins match the "about 6" of the closing answer.

Why two PySide6 pins left: the meta package PySide6 6.12.0 depends on `pyside6-pdf` and `pyside6-webengine` as separate wheels; PySide6 6.11.2 does not. The ui-shell lock therefore has 9 pins instead of 11 and the clean venv built from it is 671 MB installed (the earlier lock: 687 MB); the three wheels PySide6 6.11.2, PySide6-Addons 6.11.2 (168.2 MB download) and PySide6-Essentials 6.11.2 (76.9 MB) are still the large meta-package set, so the open question about PySide6-Essentials only (report section 11, item 6, deviation D4) is unchanged. I did not inspect the Addons wheel for QtWebEngine.

## 3. Pins that a document names (the documents can be amended)

In each case the version the document names was uploaded less than 3 days before the reference instant, so the newest release at least 3 days old was taken.

| Pin | Document version | Taken | Why this one | Where the documents name the old version |
|---|---|---|---|---|
| Pydantic | 2.14.0 (2026-10-08) | 2.13.5 (2026-08-28) | 2.14.0 is the only newer release; 2.13.5 is the newest older one. mcp 2.3.0 asks for pydantic>=2.12, met; `pip check` clean; the PyPI metadata lists Python 3.14 | DEPLOYMENT_DESKTOP.md section 2 (AMENDED); research/runtime.md PKG-03 (line 540) and RT-R11 (line 585) (not amended: a research record of 2026-10-08) |
| FastAPI | 0.143.0 (2026-10-08) | 0.142.2 (2026-09-30) | 0.142.3 and 0.142.4 exist too, but pip refuses them under the cutoff 2026-10-06 and 2026-10-07 and accepts them under 2026-10-08, so they were uploaded between 2026-10-07 00:00Z and 2026-10-08 00:00Z (younger than the cutoff); 0.142.2 is the newest older one. It works with the pinned Starlette 1.7.0; the metadata lists Python 3.14 | DEPLOYMENT_DESKTOP.md section 2 (AMENDED); research/runtime.md PKG-04 (line 541) (not amended) |
| SQLAlchemy (Core) | 2.1.4 (2026-10-07) | 2.1.3 (2026-10-03) | 2.1.4 is the only newer release; the metadata lists Python 3.14 | DEPLOYMENT_DESKTOP.md section 2 (AMENDED); GLOSSARY.md D-17 row (line 119: "SQLAlchemy 2.1.4 lists Python 3.14 (PyPI extract 2026-10-08)") and G-RV-01 (line 1338); README.md G-RV-01 (line 342) (not amended) |
| PySide6 | 6.12.0 (2026-10-08) | 6.11.2 (2026-08-18) | 6.12.0 is the only newer release; the metadata lists Python 3.14 (requires >=3.10,<3.15) | DEPLOYMENT_DESKTOP.md section 2 (AMENDED, table row and the DP-02 sentence in the Technology paragraph); GLOSSARY.md line 105 (D-03 note: "PyPI project page shows 6.12.0 (2026-10-08)") and G-RV-01 (line 1338); README.md G-RV-01 (line 342) (not amended) |

What was amended in the documents by this pass (the minimum that keeps the project's own cross-check `test_locked_versions_equal_the_pins_of_deployment_desktop_section_2` true, GL 4.1 "this table is the single pin location"): DEPLOYMENT_DESKTOP.md only. Section 2: the introduction line of the Stack table, the rows "Runtime, web", "Data" and "Optional / excluded", the PySide6 sentence of DP-02, and one new row in "Amendments 2026-10-09". Nothing else in any document was changed.

CLOSED 2026-10-09 by the Step 1b close-out documentation pass: the documents listed below were amended with the label "PIN MOVED 2026-10-09 per D2" (GLOSSARY D-03, D-17 and G-RV-01; README G-RV-01; `research/runtime.md` PKG-03, PKG-04 and RT-R11, each keeping the dated observation and adding the moved pin; DEPLOYMENT_DESKTOP section 2 now labels each moved row; ARCHITECTURE section 7 names no pin and carries a note), each with a row in its Amendments section. The Step 1b evidence files in the last bullet were left as the record of the earlier lock and got a dated status note (`environment.md`) or `report.md` section 14. The list below is kept as written, as the record of what was open when this file was made.

Not amended, for the documents step:

* GLOSSARY.md line 105 (D-03, PySide6 "6.12.0 (2026-10-08)" is what the PyPI page showed that day, so the sentence is a dated observation; decide whether to keep it as history), line 119 (D-17, same kind of dated observation for SQLAlchemy), line 1338 (G-RV-01: "PySide6 6.12.0 and SQLAlchemy 2.1.4 install and import on Python 3.14.6"; VP-08 now shows 6.11.2 and 2.1.3 doing so, see `vp08-d2/`).
* README.md line 342 (G-RV-01, same wording).
* research/runtime.md lines 540, 541 and 585 (PKG-03 pydantic 2.14.0, PKG-04 fastapi 0.143.0, RT-R11 "pydantic 2.14.0 dated today").
* The Step 1b evidence files that record the state of the earlier lock and were left as they were: `report.md` (D2 reads "open", counts of 28 young wheels), `gates.md`, `environment.md` (pins of the first lock, PySide6 6.12.0, 687 MB), `ar-vp-experiments.md` (SQLAlchemy 2.1.4), `vp08-import-report-dev.json`, `-runtime.json`, `-ui-shell.json` (versions of the first lock; the ui-shell one is the HAND-RUN file). The new VP-08 outputs are in `vp08-d2/`.
* Statements that the user decisions D1 and D2 are open: `report.md` section 0 item 3, sections 5, 8, 11 and 12; `gates.md` sections 7 and 11.

## 4. Pins named by a document that did NOT move

All other pins of DEPLOYMENT_DESKTOP.md section 2 were uploaded before the cutoff and stay: uvicorn 0.54.0 (2026-09-25), Starlette 1.7.0 (2026-09-23, the document only names the floor ">= 0.48.0"), websockets 17.2 (2026-10-03), httpx2 2.13.1, mcp 2.3.0 (2026-10-02), pywin32 312, cryptography 50.0.2 (2026-09-30), alembic 1.20.0, numpy 2.5.3, pytest 9.1.1, hypothesis 6.168.5 (2026-10-05), coverage 7.16.2, pytest-cov 7.1.0, mypy 2.4.0 (2026-10-01), ruff 0.16.10 (2026-10-01), import-linter 2.15, setuptools 84.0.0. The 14-day proposal of the review would have moved 15 runtime pins; 3 days moved 6.

## 5. Checks after the move (all executed on 2026-10-09)

See the final message of the pass for the exact counts; the files are `vp08-d2/*.json` (import checks) and the `deps/` files. Summary: `scripts/lock.py verify` OK; the project venv `.venv` was recreated (`C:/Python314/python.exe -m venv --clear .venv`) and filled from `requirements-dev.lock` (59 wheels, `--require-hashes`, wheels only) plus the project (`--no-build-isolation --no-deps -e .`), installed set equal to the lock; ruff, ruff format, mypy --strict and import-linter clean; pytest 2463 passed and 1 skipped with PYTHONUTF8 unset (cp1256) and with PYTHONUTF8=1; one throwaway clean venv per other lock (runtime, six process groups, ui-shell) installed and imported.

## 6. Network use in this pass

* pip against PyPI (index and wheel files): 4 resolutions of the unpinned names to find the new versions; 1 `generate` run (9 resolutions); 4 `pip index versions`; 12 dry-run resolutions of `fastapi==0.142.2/3/4` under four cutoffs; installs of wheels with hashes into `.venv` (59 wheels) and into 9 throwaway venvs (runtime 37, shim 29, harness 12, ctl 5, lab 6, dash 15, core 20, ui-shell 9; every download a `.whl`, no sdist).
* urllib: 11 GET requests to `https://pypi.org/simple/<name>/` (index metadata, D1), 13:32:38Z to 13:32:45Z, script `.cache/lockwork/ages_refresh.py` (git-ignored, not part of the tree).
* No other host, no download other than PyPI wheels, no SQLite DLL (AR-VP-02 is a separate step), no Binance or provider traffic.

## 7. Repeat

```
PY = C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe
PY scripts/lock.py generate --uploaded-prior-to 2026-10-06T00:00:00Z   # network: PyPI via pip; edits locks and manifest
PY scripts/lock.py verify                                              # offline
```
