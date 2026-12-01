# Step 1b - environment facts, installer decision and lock evidence

STATUS NOTE 2026-10-09 (close-out documentation pass): this file records the first lock. After the user's closing answer D2 (release-age cooldown of 3 days) 11 pins moved to older releases and 2 left the optional ui-shell lock, so the versions below that differ from `docs/evidence/step-1b/pin-moves.md` (PIN MOVED 2026-10-09 per D2: pydantic 2.14.0 to 2.13.5, pydantic-core 2.50.0 to 2.46.5, FastAPI 0.143.0 to 0.142.2, SQLAlchemy 2.1.4 to 2.1.3, pycparser, opentelemetry-api, iniconfig, PySide6 and its three companions; pyside6-pdf and pyside6-webengine left the lock; the ui-shell venv is 671 MB, not 687 MB) are superseded; the current figures are in `report.md` (section 14) and `deps/`. Section 7 below says AR-VP-02 was NOT RUN; it was run later the same day with the user's one allowed download (`ar-vp02-result.md`: PASS on a private runtime, not adopted). The text below is kept as the record of the state when it was written.

Date: 2026-10-09. Author: scaffold engineer (Step 1b). Scope: read-only facts about this PC, the project-local virtual environment, the hash-pinned lock files. No system setting was changed, no system software was installed, no document of `docs/` was edited by this file's author. Everything below was executed on 2026-10-09 unless marked NOT RUN.

## 1. Machine facts (read-only commands)

| Item | Value | How read |
|---|---|---|
| OS | Windows 11 Pro 10.0.26300, 64-bit (AMD64), NTFS volume `C:` | `Get-CimInstance Win32_OperatingSystem`, `Get-Volume` |
| Machine | Acer Nitro AN515-58, Intel Core i9-12900H (14 cores, 20 logical), 31.7 GiB RAM | `Win32_ComputerSystem`, `Win32_Processor` |
| Disk `C:` | used 386,488,766,464 B, free 612,596,539,392 B (about 570 GiB free) | `Get-PSDrive C` |
| Long paths | `LongPathsEnabled` = 0 (registry `HKLM\SYSTEM\CurrentControlSet\Control\FileSystem`). Paths in the tree must stay below 260 characters; the venv and `.cache/` names are short on purpose | registry read |
| ANSI / OEM code page | ACP 1256, OEMCP 720 (Arabic). Culture and UI culture `en-US` | registry `Nls\CodePage`, `Get-Culture` |
| Python default text encoding | `locale.getpreferredencoding(False)` = `cp1256`; `sys.flags.utf8_mode` = 0; file-system encoding `utf-8` | `python -I` |
| `PYTHONUTF8` | NOT SET (confirmed). Therefore `open()` without `encoding=` would use cp1256 | environment |
| `PYTHONIOENCODING` | `utf-8:surrogateescape` in the session that ran these commands (a session setting; the user's own shells may differ). Code and tests must not rely on it | environment |
| Windows Time service | `W32Time` Status Running, StartType Manual. `w32tm /query /status`: Leap Indicator 3 (not synchronized), Source "Local CMOS Clock", Stratum 0, last successful sync unspecified, poll interval 1024 s. `w32tm /query /source` returned "Access is denied (0x80070005)" without elevation (not retried elevated; nothing changed). Differs from `user-decisions.md` of 2026-10-08 ("stopped"): the service now runs but the clock is NOT synchronized to any peer (RT-R06, VP-06, DP E-TIME) | `Get-Service`, `w32tm /query /status` |
| Sleep states | `powercfg /a`: Standby (S3), Hibernate and Fast Startup available; Standby S1, S2 and S0 Low Power Idle not supported by the firmware (so no Modern Standby on this PC; RV-16 still to be probed by VP-05) | `powercfg /a` (first lines) |
| Git | 2.56.0.windows.2; global `core.autocrlf=true` (neutralised in this repository by `.gitattributes`: `* text=auto eol=lf`); user.name `albalawin-stack` | `git --version`, `git config` |
| Other tools | Node v26.5.1; Docker client 29.8.1 (engine state NOT queried; Docker is not a dependency, DP-07); Windows PowerShell 5.1.26100.9444 and Git Bash present; `uv` NOT installed; no global `ruff`/`mypy` | version commands |
| Interpreters | `py -0p`: `-V:3.14 *` = `C:\Python314\python.exe` (default); `-V:3.12` = `C:\Users\NSDAA\AppData\Local\Programs\Python\Python312\python.exe` (not used). `python` on PATH resolves to `C:\Python314\python.exe` (plus the Microsoft Store stub `python3` in WindowsApps) | `py -0p`, `which` |
| System Python 3.14.6 | `Python 3.14.6 (tags/v3.14.6:c63aec6, Jun 10 2026, 10:26:10) [MSC v.1944 64 bit (AMD64)]`; stdlib SQLite 3.50.4 (an affected release, AR-T-04: WARN under the single-writer invariants); `Connection.setconfig` and `Connection.set_authorizer` exist; pip 26.1.2 | `python -VV`, `python -I` |
| System site-packages | C:\Python314 holds 73 unrelated packages (for example `pydantic 2.13.5`, `ccxt`, `anthropic`, `Flask`, `Django`). The project venv is created without `--system-site-packages` and does not see them | `pip list` |
| pip configuration | none: no `pip.ini` in `C:\ProgramData\pip`, `C:\Users\NSDAA\pip`, `%APPDATA%\pip` or the venv; no `PIP_*` environment variable; all runs also use `--isolated`. Index = PyPI default | `pip config list -v` |
| Not queried on purpose | Windows Defender exclusions, firewall rules, Credential Manager (security settings / credentials; out of scope) | |

## 2. Installer decision

pip 26.1.2 (bundled by `python -m venv` from the system Python 3.14.6). Basis: `research/runtime.md` VP-08 names `pip download --only-binary=:all:` and `pip install --dry-run`; RT-D13 says "hash-pinned lock file, install with wheels only (`--only-binary=:all:`)"; ARCHITECTURE AR-T-01 says "venv, hash-pinned wheels-only lock"; SECURITY section 11 says "hash-pinned lock, wheels only, exact pins". None of the documents mentions `uv`, so `uv` was not used and not installed. No release-age cooldown is specified anywhere in the documents (searched for cooldown, release age, exclude-newer: only unrelated strategy and provider cooldowns match), so none was applied. pip 26.1.2 does support `--uploaded-prior-to`; it is an available tool if the user later wants a cooldown policy (see 6).

Flag spellings confirmed on this pip (RV-19 "`--only-binary` flag spelling" and DP-RV02): `--only-binary=:all:` accepted on the command line and as a global option line inside a requirements file; `--require-hashes` accepted both ways; `--dry-run --report <file>` produces a JSON report with the selected wheel URL, sha256 and the wheel's core metadata (including trove classifiers); `--no-deps` accepted together with `--require-hashes`.

## 3. Project virtual environment

`C:/Python314/python.exe -m venv .venv` at `C:/Users/NSDAA/CRYPTO/.venv` (home `C:\Python314`, `include-system-site-packages = false`). Interpreter for every command: `C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe` (CPython 3.14.6). The project itself is installed editable (`pip install --no-build-isolation --no-deps -e .`, setuptools 84.0.0 from the lock as build backend; a `.pth` file points at `src/`, so new sub-packages are picked up automatically).

Lock files (generated by `scripts/lock.py generate`, which asks pip to resolve `pyproject.toml`; nothing is installed during resolution):

| File | Content |
|---|---|
| `requirements.lock` | 37 pins: base set plus every process group except `ui-shell` (what a release ships) |
| `requirements-dev.lock` | 59 pins: the runtime set plus `dev` tools (what the project venv installed) |
| `deps/locks/<group>.lock` | one closure per process group: `core`, `dash`, `shim`, `harness`, `ctl`, `lab`, `ui-shell` (optional PySide6) |
| `deps/lock-manifest.json` | name, version, wheel file name and sha256 of every pin in every lock |
| `deps/release-ages.json` | upload time (UTC) of every locked wheel, read from the PyPI simple index (PEP 691), plus a check that the index sha256 equals the lock sha256. The read was made with `urllib`, not through pip, and is a network use beyond the Step 1b scope law that the user has not ratified (`gates.md` section 11.1, `deps/README.md` "Scope note") |

Every lock file begins with the global options `--only-binary=:all:` and `--require-hashes`; each requirement is `name==version` plus one `--hash=sha256:` for the one wheel of this platform (CPython 3.14, win_amd64). A lock is therefore Windows/cp314 specific by design (the L3 Linux harness is DP-RV19, later). `scripts/lock.py verify` re-checks offline that every line is an exact, hash-pinned wheel requirement; `tests/unit/scaffold/test_lock.py` runs it and rejects ranges, missing or short hashes, md5, URLs, editable lines, duplicates and foreign options.

Installation executed: `python -m pip install --isolated --no-cache-dir --no-deps --disable-pip-version-check -r requirements-dev.lock`. With `--no-cache-dir` every wheel was downloaded fresh and its sha256 was verified by pip against the lock (`--require-hashes`); result: 59 packages installed, exit 0, `pip check`: "No broken requirements found." Installed set = 59 pinned packages + `pip 26.1.2` (from the venv bootstrap, not part of the lock) + `trader-desktop 0.0.0.dev0` (editable).

## 4. Version verification against PyPI metadata

Source: `pip install --dry-run --report` (pip's own read of the index metadata, wheel core metadata with classifiers) and the PEP 691 simple index (upload time and sha256). All pins of DEPLOYMENT_DESKTOP section 2 exist as installable wheels on CPython 3.14 / win_amd64 and were installed:

| Document pin (DP section 2) | Result |
|---|---|
| Pydantic 2.14.0 | pydantic 2.14.0 + pydantic-core 2.50.0 (cp314 wheel). RT PKG-03 "wheels unseen" is closed for this PC |
| SQLAlchemy Core 2.1.4 | 2.1.4 (py3-none-any); `create_engine("sqlite://")` + `select(1)` ran |
| FastAPI 0.143.0, uvicorn 0.54.0, Starlette >= 0.48.0 | 0.143.0, 0.54.0, starlette 1.7.0 (resolver choice; floor met) |
| websockets 17.2 | 17.2 (cp314 win_amd64 wheel) |
| httpx2 2.13.1 | 2.13.1 with httpcore2 2.13.1 |
| mcp 2.3.0 | 2.3.0 with mcp-types 2.3.0; its dependency set (SDK-14) added anyio, jsonschema, opentelemetry-api, pyjwt, python-multipart, sse-starlette, cffi, cryptography, pywin32 |
| pywin32 312 | 312 (cp314 win_amd64); `pywintypes`, `win32api`, `win32cred` import |
| cryptography 50.0.2 | 50.0.2 (`cp311-abi3-win_amd64` wheel installs and imports on 3.14.6, which closes the PKG-13 inference); `ed25519` and `rsa` modules import (no key was generated: credential handling is outside Step 1b) |
| PySide6 6.12.0 (optional) | NOT installed in the project venv. Locked in `deps/locks/ui-shell.lock`; installed and imported in a throwaway venv (`.cache/pyside-throwaway/`, deleted afterwards, 687 MB): `PySide6 6.12.0 Qt 6.12.0 shiboken6 6.12.0`, exit 0 (`deps/pyside6-throwaway-result.txt`). PySide6 6.12.0 pulls `pyside6-webengine` and `pyside6-pdf` 6.12.0.140 (an addition to the "PySide6 6.12.0" pin of the documents) |

Packages for which DP section 2 holds no pin (AR-A-06): chosen as the version pip resolved on 2026-10-09 and now pinned in `pyproject.toml`: alembic 1.20.0 (Alembic import and `create_table`/`add_column` on a STRICT in-memory SQLite table with SQLAlchemy 2.1.4 ran), numpy 2.5.3 (`cp314` wheel), pytest 9.1.1, hypothesis 6.168.5, coverage 7.16.2, pytest-cov 7.1.0, mypy 2.4.0, ruff 0.16.10, import-linter 2.15 (grimp 3.17), setuptools 84.0.0. These choices need to be written into DP section 2 by its owner (the single pin location, GL 4.1).

Packages that pip installed although their Programming Language :: Python :: 3.14 classifier is absent (wheel tags matched, import works): click, colorama, h11, jsonschema-specifications, markdown-it-py, markupsafe, mdurl, mypy-extensions, pluggy, setuptools, sortedcontainers, sse-starlette, truststore. No package failed to install on 3.14.6 and nothing was built from source (`--only-binary=:all:`).

VP-08 import check (`scripts/vp08_import_check.py --dev`, run in the project venv): `all_ok: true` for pydantic, pydantic_core, sqlalchemy, alembic (+config, operations), fastapi, starlette, uvicorn, websockets, httpx2, mcp, pywintypes, win32api, win32cred, cryptography (+ed25519, rsa), numpy and the dev tools. The clean-venv repetition from the lock is the verify agent's job.

## 5. Every installed package (project venv)

Scope "runtime" = in `requirements.lock`. Ages are measured to 2026-10-09 (so "0" = uploaded on 2026-10-08). Pip itself (26.1.2) and the editable project are not in the lock.

| Package | Version | Wheel tag | Uploaded (UTC) | Age on 2026-10-09 (days) | Scope | Process groups |
|---|---|---|---|---|---|---|
| alembic | 1.20.0 | py3-none-any | 2026-09-11 | 27 | runtime | core, dev |
| annotated-doc | 0.0.5 | py3-none-any | 2026-07-28 | 72 | runtime | dash, dev |
| annotated-types | 0.8.0 | py3-none-any | 2026-07-23 | 77 | runtime | core, ctl, dash, dev, harness, lab, shim, ui-shell |
| anyio | 4.15.1 | py3-none-any | 2026-09-05 | 33 | runtime | core, dash, dev, harness, shim |
| ast-serialize | 0.12.1 | cp39-abi3-win_amd64 | 2026-10-03 | 5 | dev only | dev |
| attrs | 26.1.0 | py3-none-any | 2026-03-19 | 203 | runtime | dev, shim |
| cffi | 2.1.1 | cp314-cp314-win_amd64 | 2026-08-03 | 66 | runtime | core, dev, shim |
| click | 8.5.0 | py3-none-any | 2026-08-26 | 43 | runtime | dash, dev, shim |
| colorama | 0.4.6 | py2.py3-none-any | 2022-10-25 | 1444 | dev only | dev |
| coverage | 7.16.2 | cp314-cp314-win_amd64 | 2026-09-27 | 11 | dev only | dev |
| cryptography | 50.0.2 | cp311-abi3-win_amd64 | 2026-09-30 | 8 | runtime | core, dev, shim |
| fastapi | 0.143.0 | py3-none-any | 2026-10-08 | 0 | runtime | dash, dev |
| grimp | 3.17 | cp314-cp314-win_amd64 | 2026-09-04 | 34 | dev only | dev |
| h11 | 0.16.0 | py3-none-any | 2025-04-24 | 532 | runtime | core, dash, dev, harness, shim |
| httpcore2 | 2.13.1 | py3-none-any | 2026-09-23 | 15 | runtime | core, dev, harness, shim |
| httpx2 | 2.13.1 | py3-none-any | 2026-09-23 | 15 | runtime | core, dev, harness, shim |
| hypothesis | 6.168.5 | cp314-cp314-win_amd64 | 2026-10-05 | 3 | dev only | dev |
| idna | 3.20 | py3-none-any | 2026-09-17 | 21 | runtime | core, dash, dev, harness, shim |
| import-linter | 2.15 | py3-none-any | 2026-09-04 | 34 | dev only | dev |
| iniconfig | 2.3.1 | py3-none-any | 2026-10-06 | 2 | dev only | dev |
| jsonschema | 4.26.0 | py3-none-any | 2026-01-07 | 274 | runtime | dev, shim |
| jsonschema-specifications | 2025.9.1 | py3-none-any | 2025-09-08 | 395 | runtime | dev, shim |
| librt | 0.16.0 | cp314-cp314-win_amd64 | 2026-09-29 | 9 | dev only | dev |
| mako | 1.4.3 | py3-none-any | 2026-09-22 | 16 | runtime | core, dev |
| markdown-it-py | 4.2.0 | py3-none-any | 2026-05-07 | 154 | dev only | dev |
| markupsafe | 3.0.4 | cp314-cp314-win_amd64 | 2026-10-02 | 6 | runtime | core, dev |
| mcp | 2.3.0 | py3-none-any | 2026-10-02 | 6 | runtime | dev, shim |
| mcp-types | 2.3.0 | py3-none-any | 2026-10-02 | 6 | runtime | dev, shim |
| mdurl | 0.1.2 | py3-none-any | 2022-08-14 | 1516 | dev only | dev |
| mypy | 2.4.0 | cp314-cp314-win_amd64 | 2026-10-01 | 7 | dev only | dev |
| mypy-extensions | 1.1.0 | py3-none-any | 2025-04-22 | 534 | dev only | dev |
| numpy | 2.5.3 | cp314-cp314-win_amd64 | 2026-09-06 | 32 | runtime | dev, lab |
| opentelemetry-api | 1.45.1 | py3-none-any | 2026-10-06 | 2 | runtime | dash, dev, shim |
| packaging | 26.3 | py3-none-any | 2026-08-04 | 65 | dev only | dev |
| pathspec | 1.1.1 | py3-none-any | 2026-04-27 | 164 | dev only | dev |
| pluggy | 1.6.0 | py3-none-any | 2025-05-15 | 511 | dev only | dev |
| pycparser | 3.1 | py3-none-any | 2026-10-08 | 0 | runtime | core, dev, shim |
| pydantic | 2.14.0 | py3-none-any | 2026-10-08 | 0 | runtime | core, ctl, dash, dev, harness, lab, shim, ui-shell |
| pydantic-core | 2.50.0 | cp314-cp314-win_amd64 | 2026-10-08 | 0 | runtime | core, ctl, dash, dev, harness, lab, shim, ui-shell |
| pygments | 2.21.0 | py3-none-any | 2026-08-17 | 52 | dev only | dev |
| pyjwt | 2.15.1 | py3-none-any | 2026-09-28 | 10 | runtime | dev, shim |
| pytest | 9.1.1 | py3-none-any | 2026-06-19 | 111 | dev only | dev |
| pytest-cov | 7.1.0 | py3-none-any | 2026-03-21 | 201 | dev only | dev |
| python-multipart | 0.0.32 | py3-none-any | 2026-06-04 | 126 | runtime | dev, shim |
| pywin32 | 312 | cp314-cp314-win_amd64 | 2026-06-04 | 126 | runtime | core, dev, harness, shim |
| referencing | 0.37.0 | py3-none-any | 2025-10-13 | 360 | runtime | dev, shim |
| rich | 15.0.0 | py3-none-any | 2026-04-12 | 179 | dev only | dev |
| rpds-py | 2026.9.1 | cp314-cp314-win_amd64 | 2026-10-04 | 4 | runtime | dev, shim |
| ruff | 0.16.10 | py3-none-win_amd64 | 2026-10-01 | 7 | dev only | dev |
| setuptools | 84.0.0 | py3-none-any | 2026-08-08 | 61 | dev only | dev |
| sortedcontainers | 2.4.0 | py2.py3-none-any | 2021-05-16 | 1971 | dev only | dev |
| sqlalchemy | 2.1.4 | cp314-cp314-win_amd64 | 2026-10-07 | 1 | runtime | core, dash, dev |
| sse-starlette | 3.5.0 | py3-none-any | 2026-09-28 | 10 | runtime | dev, shim |
| starlette | 1.7.0 | py3-none-any | 2026-09-23 | 15 | runtime | dash, dev, shim |
| truststore | 0.10.4 | py3-none-any | 2025-08-12 | 422 | runtime | core, dev, harness, shim |
| typing-extensions | 4.16.0 | py3-none-any | 2026-07-02 | 98 | runtime | core, ctl, dash, dev, harness, lab, shim, ui-shell |
| typing-inspection | 0.4.4 | py3-none-any | 2026-08-12 | 57 | runtime | core, ctl, dash, dev, harness, lab, shim, ui-shell |
| uvicorn | 0.54.0 | py3-none-any | 2026-09-25 | 13 | runtime | dash, dev, shim |
| websockets | 17.2 | cp314-cp314-win_amd64 | 2026-10-03 | 5 | runtime | core, dev |
| pyside6 | 6.12.0 | cp310-abi3-win_amd64 | 2026-10-08 | 0 | optional (ui-shell, not in requirements.lock) | ui-shell |
| pyside6-addons | 6.12.0 | cp310-abi3-win_amd64 | 2026-10-08 | 0 | optional (ui-shell, not in requirements.lock) | ui-shell |
| pyside6-essentials | 6.12.0 | cp310-abi3-win_amd64 | 2026-10-08 | 0 | optional (ui-shell, not in requirements.lock) | ui-shell |
| pyside6-pdf | 6.12.0.140 | cp310-abi3-win_amd64 | 2026-10-08 | 0 | optional (ui-shell, not in requirements.lock) | ui-shell |
| pyside6-webengine | 6.12.0.140 | cp310-abi3-win_amd64 | 2026-10-08 | 0 | optional (ui-shell, not in requirements.lock) | ui-shell |
| shiboken6 | 6.12.0 | cp310-abi3-win_amd64 | 2026-10-08 | 0 | optional (ui-shell, not in requirements.lock) | ui-shell |

## 6. Observations for the human reviewer (nothing here changes a document pin)

- Young releases: pydantic 2.14.0, pydantic-core 2.50.0, fastapi 0.143.0 and pycparser 3.1 were uploaded on 2026-10-08 (age 0 days), SQLAlchemy 2.1.4 on 2026-10-07 (1 day), plus PySide6 6.12.0 in the optional group. The documents set the pins (RT-R11 already names the churn risk) and specify no cooldown, so no cooldown was applied. `deps/release-ages.json` has the full list; a policy such as "no wheel younger than N days" can be added to `scripts/lock.py` with pip's `--uploaded-prior-to` if the user wants one.
- The hashes in the lock came from the index at resolution time; the installation re-verified every one of them from a fresh download. They are not a substitute for reviewing a release (SC section 11: a bump is human-approved maintenance).
- The shim closure is 29 pins: `mcp` plus 28 dependencies (SDK-14, RT-R03). `deps/locks/shim.lock` holds exactly that closure (no SQLAlchemy, numpy, fastapi, websockets; asserted by a test).
- pywin32 312 installs `pywin32.pth` and a post-install helper (`Scripts/pywin32_postinstall.exe`); the helper was NOT run and the imports work without it in a venv. Coverage 7.16.2 installs `a1_coverage.pth` (subprocess measurement hook, inert unless `COVERAGE_PROCESS_START` is set).
- `PYTHONIOENCODING=utf-8:surrogateescape` is set in the session that produced this file, `PYTHONUTF8` is not: the test suite was run with `PYTHONUTF8` unset (cp1256 default) and with `PYTHONUTF8=1`.

## 7. NOT RUN (with reason)

| Item | Reason |
|---|---|
| pip-audit, vulnerability database queries | not allowed in Step 1b (scope law) |
| Download of a SQLite DLL, installers, Docker images, models, `apsw` | not allowed in Step 1b without a new explicit yes (AR-VP-02 belongs to the Store engineer; AR-VP-03 only as a PyPI wheel in a throwaway venv, their task) |
| `py install` / Python install manager, `winget` | no system software may be installed |
| Windows Defender exclusions, firewall, Credential Manager inspection | security settings and credentials are out of scope |
| `w32tm /query /source`, `/configuration` | need elevation; only the unprivileged status was read |
| Offline wheelhouse build (`pip download` into a directory) | release packaging is Phase 20; the lock files plus `pip install --no-cache-dir -r` cover Step 1b |
| Linux (WSL2) wheels | L3 is DP-RV19, not part of Step 1b |

## 8. Commands (Windows, from `C:/Users/NSDAA/CRYPTO`)

PowerShell or Git Bash, always with the project interpreter. `PY` = `C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe`.

```text
# tests (strict markers; probes and soaks are deselected by default; use -m probes / -m soak explicitly)
PY -m pytest tests -p no:cacheprovider -q
PY -m pytest tests/unit/config -p no:cacheprovider -q          # one area
PY -m pytest tests -p no:cacheprovider -q --cov --cov-report=term-missing   # coverage (data in .cache/coverage)
# the same with the UTF-8 mode on (PowerShell: $env:PYTHONUTF8 = "1"; Git Bash: PYTHONUTF8=1 PY ...)

# types (strict; per-area cache directory)
PY -m mypy --strict --cache-dir .cache/mypy-<area> src tests scripts tools
PY -m mypy --strict --cache-dir .cache/mypy-<area> src/trader/config tests/unit/config

# lint and format (--no-cache keeps agents from sharing a cache; omit it if you work alone)
PY -m ruff check src tests scripts tools --no-cache
PY -m ruff format src tests scripts tools --no-cache         # --check to only verify

# import boundaries (console script of the venv; the cache directory is a CLI option only)
C:/Users/NSDAA/CRYPTO/.venv/Scripts/lint-imports.exe --cache-dir .cache/import-linter-<area>

# lock files
PY scripts/lock.py verify        # offline
PY scripts/lock.py generate      # asks pip to resolve; the only network use
PY -m pip install --isolated --no-cache-dir --no-deps -r requirements-dev.lock
PY scripts/vp08_import_check.py --dev [--optional]
```

Results of the commands above on the delivered tree are in the scaffold report returned to the orchestrator; a full re-run is the verify agent's gate (`docs/evidence/step-1b/gates.md`).
