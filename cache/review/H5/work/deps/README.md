# deps/ - lock evidence

Everything here is generated or recorded evidence for the hash-pinned, wheels-only dependency set
(SECURITY.md section 11, runtime.md RT-D13 and VP-08, ARCHITECTURE.md AR-T-01). The lock files used for
installation are `requirements.lock` and `requirements-dev.lock` at the project root (ARCHITECTURE.md
section 6); the files below are their per-process subsets and their evidence.

| Path | What it is |
|---|---|
| `locks/<group>.lock` | hash-pinned closure of one process group of `pyproject.toml`: `core`, `dash`, `shim`, `harness`, `ctl`, `lab`, and the optional `ui-shell` (PySide6). Install one into a separate venv to get that process's smaller environment |
| `lock-manifest.json` | name, version, wheel file name and sha256 of every pin of every lock file. `scripts/lock.py verify` compares it with the lock files (a wrong hash here fails the check) |
| `release-ages.json` | upload time (UTC) of every locked wheel from the PyPI simple index (PEP 691), whether it is yanked, and whether the index sha256 equals the lock sha256, with the origin of the data in the file itself. **Its origin is a scope exception that the user ratified on 2026-10-09 (closing answer D1), see "Scope note" below.** The lock generator itself reads no timestamps |
| `release-policy.json` | the release-age cooldown: **3 days, adopted by the user on 2026-10-09 (closing answer D2)**, the cutoff handed to pip, and the list of wheels younger than the cooldown (empty): see "Release age" below |
| `pyside6-throwaway-result.txt` | result of installing `locks/ui-shell.lock` into a throwaway venv and importing PySide6 (the venv was deleted). It is the result for the lock BEFORE the cooldown (PySide6 6.12.0); the result for the current lock is `docs/evidence/step-1b/vp08-d2/ui-shell.json` |

Regenerate, verify and install. Network use, command by command (PyPI is the only host, and only through pip): `generate` resolves against the package index and uses the network; `verify` is fully offline; the `pip install` line downloads the pinned wheels from PyPI and uses the network too (every file is checked against its hash, wheels only: both options are also set inside the lock files):

```text
C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe scripts/lock.py generate --uploaded-prior-to 2026-10-06T00:00:00Z
C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe scripts/lock.py verify
C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe -m pip install --isolated --no-cache-dir --no-deps -r requirements-dev.lock
```

## Install the project (the only supported way)

Everything that runs comes from a hash-pinned lock; only the project itself is installed from its
source, and with nothing resolved. `PY` is the venv interpreter, `C:/Users/NSDAA/CRYPTO/.venv/Scripts/python.exe`:

```text
C:/Python314/python.exe -m venv .venv
PY -m pip install --isolated --no-cache-dir --no-deps --disable-pip-version-check -r requirements-dev.lock
PY -m pip install --isolated --no-cache-dir --no-deps --no-build-isolation --disable-pip-version-check -e .
```

The first `pip install` line is the hashed one (`--require-hashes` and `--only-binary=:all:` are inside
the lock). The second installs this project (an editable `.pth` to `src/`): `--no-deps` because the
lock already holds every dependency, `--no-build-isolation` because an isolated build would fetch the
build backend (`setuptools`) from the index WITHOUT a hash, whereas the locked `setuptools` is already
in the venv. The same install, without the `--isolated`, `--no-cache-dir` and
`--disable-pip-version-check` flags, was run on 2026-10-09 by the verify pass
(`docs/evidence/step-1b/gates.md` section 4); the full line above was run as a pip `--dry-run`
(offline, nothing installed) while fixing review finding SWSC-06.

Do NOT run `pip install .`, `pip install -e .` without those two flags, `pip install -e .[dev]`,
`pip install <name>` or `pip install -r pyproject.toml`-style variants: each of them resolves from
`pyproject.toml` or the index and so bypasses the hash lock. Nothing prevents it technically; the
protection is this paragraph and the exact pins that `scripts/lock.py verify` enforces. `pip`
itself (26.1.2, recorded in DEPLOYMENT_DESKTOP.md section 2) comes from the venv bootstrap and is not
in the lock.

## Pins

A dependency is added or bumped only by editing `pyproject.toml` and regenerating; a bump is
human-approved maintenance (SECURITY.md section 11). Every requirement of `pyproject.toml` is an exact
`name==version` pin, the `[build-system]` requirement included, and the build backend equals the
`setuptools` pin of the `dev` group; `scripts/lock.py verify` (and so `test_lock.py`) fails on a range,
an extra, a marker or a URL (review findings F11 and SWSC-06).

Starlette is the one place where the documents state a floor instead of a pin: DEPLOYMENT_DESKTOP.md
section 2 says "Starlette >= 0.48.0". `pyproject.toml` pins `starlette==1.7.0`, the version the
resolver chose for FastAPI 0.143.0 and that FastAPI 0.142.2 (the D2 re-lock) accepts unchanged; it is a
major version above the floor, meets it and is older than the 3 day cooldown (2026-09-23). Changing
the pin is a bump like any other. The document should name the exact version at its next amendment
(the D2 amendment of DEPLOYMENT_DESKTOP.md section 2 changed four version numbers and left the Starlette
row alone).

After a regeneration, update the pin tables of DEPLOYMENT_DESKTOP.md section 2 (the single pin location, GL 4.1);
`tests/unit/scaffold/test_lock.py` fails when the document and the lock disagree.

## Scope note: network use that was not a package install

The Step 1b scope law allows one network use: installing wheels from PyPI. `release-ages.json` was
produced differently: a throwaway script (`.cache/lockwork/ages.py`, git-ignored, not part of the tree)
sent 65 HTTP GET requests with `urllib` to `https://pypi.org/simple/<name>/` (PEP 691 JSON), one per
locked wheel, to read upload times. That is index metadata, not a package install, so it went beyond
the scope law (review findings F9 and SWSC-04, deviation D1). A scan of every script under `.cache/` for
network clients found no other one (`gates.md` section 11).

**The user ratified it on 2026-10-09** (Step 1b closing answer D1: the one-off read of the PyPI index is
RATIFIED and `release-ages.json` is kept; the file says `RATIFIED 2026-10-09` in `scope_status`). What
is ratified is the use: public release metadata (upload time, yanked flag, file hash) of the exact
wheels that are locked. For the re-lock of the cooldown (closing answer D2) a second throwaway script
(`.cache/lockwork/ages_refresh.py`, also not part of the tree) read the index for the 11 wheels that
entered the locks, 11 requests between 13:32:38Z and 13:32:45Z on 2026-10-09, and dropped the 13 records of
wheels that left them. That second read happened under the close-out task text, not under a separate
user answer; the file's `provenance` says so. No tool of the tree reads the index: `scripts/lock.py`
still talks to the network only through pip. Whether a reader belongs in `scripts/` (and so in the scope
law of a later step) is not decided; until it is, a future regeneration needs the same kind of ad hoc
read to refresh the records (the ratchet below fails when a record is missing).

## Release age (closing answer D2, review finding SWSC-05)

A hash proves that a file is the one that was locked; it does not prove that a first-day release is a
good one. **The user adopted a release-age cooldown of 3 days on 2026-10-09.** Every lock file (the dev
and runtime locks, the six process groups and the optional `ui-shell` group) was regenerated with

```text
PY scripts/lock.py generate --uploaded-prior-to 2026-10-06T00:00:00Z
```

The cutoff is an absolute instant (a regeneration is reproducible; a relative duration would move with
the day it is run): the reference date `2026-10-09` at 00:00 UTC minus 3 days. pip ignores every wheel
uploaded at or after it and the manifest records it (`uploaded_prior_to`). The re-lock moved 11 pins and
removed 2 (`pin-moves.md` in `docs/evidence/step-1b/` lists each one with its release dates). Before it,
on 2026-10-09, 13 wheels were younger than 3 days (6 in the runtime lock) and 28 younger than 14 days.
Now no locked wheel is younger than 3 days: the youngest, hypothesis 6.168.5 (dev), was uploaded
2026-10-05T23:25Z.

Four of the moved pins are pins that DEPLOYMENT_DESKTOP.md section 2 named (the newest release of
2026-10-08 was younger than 3 days): pydantic 2.14.0 to 2.13.5, FastAPI 0.143.0 to 0.142.2,
SQLAlchemy 2.1.4 to 2.1.3, PySide6 6.12.0 to 6.11.2. `pyproject.toml` pins them exactly (the resolver
cannot keep an exact pin that the cutoff hides); the section 2 table was amended to the new numbers.

`release-policy.json` records the decision (`accepted_by_user` true, `accepted_on`, `min_release_age_days`
3, `uploaded_prior_to`) and is a ratchet: `test_lock.py` fails when a locked wheel is younger than
`min_release_age_days` (counted from `release-ages.json` at 00:00 UTC of `age_reference_date`), when the
list `young_pins` (now empty) differs from the wheels that are, when `release-ages.json` has no record with
the locked hash for a wheel, or when the cutoff of the manifest is not the reference date minus the
minimum age or hides a recorded upload time. To move the cooldown or the reference date later:
read the index for the new wheels, set the new reference date and cutoff together, regenerate, and
rerun the whole verification; a bump is human-approved maintenance (SECURITY.md section 11).

## Known gaps

* The optional `ui-shell` lock contains `pyside6-addons` with `pyside6-webengine` (Chromium) and
  `pyside6-pdf` (687 MB installed) because the documents pin the meta package "PySide6 6.12.0".
  A tray and toast shell needs `PySide6-Essentials` only. Choosing it changes a package that
  ARCHITECTURE.md AR-T-11 and DEPLOYMENT_DESKTOP.md name, so it was left for Phase 17, when the shell
  is designed (review finding SWSC-06, part not applied).
* The locks are single-platform (CPython 3.14, win_amd64). `pip` is not locked (see above).

Full environment facts and the table of installed packages: `docs/evidence/step-1b/environment.md`.
