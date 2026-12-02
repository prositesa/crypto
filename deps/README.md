# deps/ - lock evidence

Everything here is generated or recorded evidence for the hash-pinned, wheels-only dependency set
(SECURITY.md section 11, runtime.md RT-D13 and VP-08, ARCHITECTURE.md AR-T-01). The lock files used for
installation are `requirements.lock` and `requirements-dev.lock` at the project root (ARCHITECTURE.md
section 6); the files below are their per-process subsets and their evidence.

**Linux only since 2026-10-15.** The user dropped Windows entirely (readme-answers "Windows dropped"):
the program runs in Linux arm64 containers on the router. Development checks run in Linux x86_64
on the laptop and target-hardware checks run natively in governed trader-test
(`scripts/linux_gate.py`); Windows is a development/build/test/sync host and browser client. Every lock is a multi-architecture Linux lock: a compiled package
lists the hash of its manylinux x86_64 wheel and of its manylinux aarch64 wheel, a pure package the hash of
its one wheel; pip's `--require-hashes` accepts any listed hash and keeps only the candidates that match
one, so each architecture installs its own wheel. The targets are CPython 3.14.8 with glibc 2.41 (Debian 13)
and pip 26.2.1, the actual qualified native runtime/image identities in the `targets` table of
`lock-manifest.json`. The original 2026-10-15 re-lock used pinned Docker manifests for both architectures. `pywin32`, `colorama` (pulled in only by a win32 marker of pytest) and the optional
`ui-shell` group (the PySide6 family) left the locks in that re-lock; no other version moved.

| Path | What it is |
|---|---|
| `locks/<group>.lock` | hash-pinned closure of one process group of `pyproject.toml`: `core`, `dash`, `shim`, `harness`, `ctl`, `lab`. Install one into a separate venv to get that process's smaller environment |
| `lock-manifest.json` | name, version and every wheel (file name, sha256, architecture `any`, `x86_64` or `aarch64`) of every pin of every lock file, and the `targets` table (base image digest, Python, pip and glibc per architecture). `scripts/lock.py verify` compares it with the lock files (the hash SETS must be equal; a wrong hash here fails the check) and checks every wheel tag (`check_linux_wheels`) |
| `release-ages.json` | upload time (UTC) of every locked wheel FILE from the PyPI simple index (PEP 691), whether it is yanked, and whether the index sha256 equals the lock sha256, with the origin of the data in the file itself. **Its origin is a scope exception that the user ratified on 2026-10-09 (closing answer D1) and approved again in advance for the Linux re-lock on 2026-10-15 (Linux port decision D1/D2), see "Scope note" below.** The lock tooling itself reads no timestamps |
| `release-policy.json` | the release-age cooldown: **3 days, adopted by the user on 2026-10-09 (closing answer D2)**, the cutoff handed to pip, and the list of wheels younger than the cooldown (empty): see "Release age" below |
| `pyside6-throwaway-result.txt` | history only: the result of installing the former `locks/ui-shell.lock` into a throwaway venv on Windows (Step 1b). The `ui-shell` group and its lock left on 2026-10-15 |

Re-lock and verify. `scripts/linux_gate.py lock` is withdrawn because its ARM resolution used
emulation. Resolutions must run on their actual architecture: Linux x86_64 on the development host
and aarch64 in the governed test container on the router. Both use CPython 3.14 and glibc 2.41.
The coordinator allocates the native test window and records source and runtime identities.
`scripts/lock.py resolve` talks to the package index through pip; merge and verify are offline.

```text
C:/Python314/python.exe -I scripts/lock.py verify
```

Run `scripts/lock.py resolve --arch x86_64|aarch64 --hold-from requirements-dev.lock` on each
actual architecture: `resolve` refuses to run anywhere but on Linux, on the named machine, with glibc 2.41 (a resolution
on Windows would evaluate the win32 markers), and `--hold-from` turns the versions of that lock into
constraints for EVERY resolution, so a re-lock moves no version. The resolved (name, version) sets must
equal the current locks minus the names that exist only on Windows, otherwise `resolve` stops and prints
the difference (a new Linux-only dependency is a human decision). `merge` then writes the locks and the
manifest and fails closed when the two architectures disagree on a set, or when a package has a binary
wheel on one architecture and a pure one on the other.

For one human-approved existing pure-wheel pin, add `--change-pin NAME==VERSION` and
`--change-pin-sha256 SHA256` to both native resolutions. Repeated pins, new names, unchanged versions,
missing hashes and calls without `--hold-from` are refused. The resolver constrains every other
version, checks the unchanged dependency closure and preserves every other wheel hash. The requested
version and exact hash must appear wherever the old pin appeared. Both resolution documents must name
the same change; the merger carries that provenance into the manifest. This mechanism does not grant
maintenance approval or replace native resolution, release-age checks, review or tests.

`deps/locks/safebox.lock` remains the separately generated SI0 four-pin subset described in its own
header. It is not a pyproject group. A re-lock prepares the ordinary group outputs separately, then
re-copies that subset and its manifest row only after verifying the same four runtime pins. An AnyIO
update must leave this file and its SafeBox manifest inputs byte-identical.

## Install the project (the only supported way)

Everything that runs comes from a hash-pinned lock; only the project itself is installed from its
source, and with nothing resolved. The Linux runner image (`scripts/linux-runner.Dockerfile`, built only by
`scripts/linux_gate.py image`) does exactly this, as uid 1000 in `/opt/venv`:

```text
python -m venv /opt/venv
/opt/venv/bin/python -m pip install --isolated --no-cache-dir --no-deps --require-hashes -r requirements.lock
/opt/venv/bin/python -m pip check
/opt/venv/bin/python -m pip install --isolated --no-cache-dir --no-deps --require-hashes -r requirements-dev.lock
/opt/venv/bin/python -m pip check
/opt/venv/bin/python -m pip install --isolated --no-index --no-deps --no-build-isolation -e /work
```

The `pip install -r` lines are the hashed ones (`--require-hashes` and `--only-binary=:all:` are also inside
the locks). The last line installs this project (an editable `.pth` to `src/`) offline at the start of every
gate container: `--no-deps` because the lock already holds every dependency, `--no-build-isolation` because
an isolated build would fetch the build backend (`setuptools`) from the index WITHOUT a hash, whereas the
locked `setuptools` is already in the venv. The router receives the program later as hash-verified release
bundles built from the same locks (plan task L10).

Do NOT run `pip install .`, `pip install -e .` without those two flags, `pip install -e .[dev]`,
`pip install <name>` or `pip install -r pyproject.toml`-style variants: each of them resolves from
`pyproject.toml` or the index and so bypasses the hash lock. Nothing prevents it technically; the
protection is this paragraph and the exact pins that `scripts/lock.py verify` enforces. `pip` itself
(26.2.1 in both base images; the `targets` table) comes from the image and is not in the lock.

## Pins

A direct dependency is added or bumped by editing `pyproject.toml` and re-locking. An existing
transitive pure-wheel pin may use the single-pin maintenance selection above. A bump is
human-approved maintenance (SECURITY.md section 11). Every requirement of `pyproject.toml` is an exact
`name==version` pin, the `[build-system]` requirement included, and the build backend equals the
`setuptools` pin of the `dev` group; `scripts/lock.py verify` (and so `test_lock.py`) fails on a range,
an extra, a marker, a URL or a Windows-only distribution (review findings F11 and SWSC-06).

Starlette is the one place where the documents state a floor instead of a pin: DEPLOYMENT_DESKTOP.md
section 2 says "Starlette >= 0.48.0". `pyproject.toml` pins `starlette==1.7.0`, the version the
resolver chose for FastAPI 0.143.0 and that FastAPI 0.142.2 (the D2 re-lock) accepts unchanged; it is a
major version above the floor, meets it and is older than the 3 day cooldown (2026-09-23). Changing
the pin is a bump like any other. The document should name the exact version at its next amendment
(the D2 amendment of DEPLOYMENT_DESKTOP.md section 2 changed four version numbers and left the Starlette
row alone).

After a re-lock, update the pin tables of DEPLOYMENT_DESKTOP.md section 2 (the single pin location, GL 4.1);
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
user answer; the file's `provenance` says so.

**Read 3, 2026-10-15, approved by the user in advance** (Linux port decision D1/D2, readme-answers
"Linux port decisions D1-D5": reading package upload times from the official PyPI JSON index, the
cooldown reference moved to the read date, every version held). A third throwaway script
(`.cache/linux-l1/ages_linux.py`, not part of the tree) sent 15 requests, one per project with a new
manylinux wheel file, and recorded the 30 new files (x86_64 and aarch64 of the 15 compiled pins); the 21
records of the Windows wheels, `pywin32`, `colorama` and the PySide6 family were dropped; the records of the
pure wheels (the same files on every platform) are those of reads 1 and 2. The file now holds one record
per wheel FILE. No tool of the tree reads the index: `scripts/lock.py` still talks to the network only
through pip. Whether a reader belongs in `scripts/` (and so in the scope law of a later step) is not
decided; until it is, a future re-lock needs the same kind of ad hoc read to refresh the records (the
ratchet below fails when a record is missing).

## Release age (closing answer D2, review finding SWSC-05)

A hash proves that a file is the one that was locked; it does not prove that a first-day release is a
good one. **The user adopted a release-age cooldown of 3 days on 2026-10-09.** Every lock file (the dev
and runtime locks, the six process groups and the then optional `ui-shell` group) was regenerated with
the cutoff `2026-10-06T00:00:00Z`: the reference date `2026-10-09` at 00:00 UTC minus 3 days. pip ignores
every wheel uploaded at or after the cutoff and the manifest records it (`uploaded_prior_to`). The re-lock
moved 11 pins and removed 2 (`pin-moves.md` in `docs/evidence/step-1b/` lists each one with its release
dates). Four of the moved pins are pins that DEPLOYMENT_DESKTOP.md section 2 named: pydantic 2.14.0 to
2.13.5, FastAPI 0.143.0 to 0.142.2, SQLAlchemy 2.1.4 to 2.1.3, PySide6 6.12.0 to 6.11.2. `pyproject.toml`
pins them exactly (the resolver cannot keep an exact pin that the cutoff hides).

**The Linux re-lock of 2026-10-15** followed the documented procedure (Option B of the Linux design,
decision D1/D2): the reference date moved to the date of the index read, `2026-10-15`, so the cutoff is
`2026-10-12T00:00:00Z`, with every version held by `--hold-from`. No pin moved. No locked wheel file is
younger than 3 days: the youngest, the manylinux x86_64 wheel of hypothesis 6.168.5 (dev), was uploaded
2026-10-05T23:24Z, before the old cutoff as well.

**Approved AnyIO maintenance (2026-11-12):** only AnyIO4.15.1->4.16.0 moves in six locks.
Actual Linux x86_64 and trader-test aarch64 resolutions agree. Retained metadata sets reference
2026-11-12/cutoff2026-11-09, with the3-day minimum unchanged. The official pure wheel uploaded
2026-11-01 is old enough; other71 records and56 package versions/hashes are retained.
Runtime/gate/review/release acceptance remains open.

`release-policy.json` records the decision (`accepted_by_user` true, `accepted_on`, `min_release_age_days`
3, `uploaded_prior_to`, `age_reference_date`) and is a ratchet: `test_lock.py` fails when a locked wheel file
is younger than `min_release_age_days` (counted from `release-ages.json` at 00:00 UTC of
`age_reference_date`), when the list `young_pins` (now empty) differs from the wheels that are, when
`release-ages.json` has no record with the locked hash for a wheel file, or when the cutoff of the manifest
is not the reference date minus the minimum age or hides a recorded upload time. To move the cooldown or the
reference date later: read the index for the new wheel files, set the new reference date and cutoff
together, re-lock, and rerun the whole verification; a bump is human-approved maintenance (SECURITY.md
section 11).

## Known gaps

* `pip` is not locked (see above); it is the pip of the pinned base images (26.2.1).
* Target-hardware tests and ARM dependency resolution run natively in trader-test through
  the governed source/identity/lock workflow. Emulated ARM tests are prohibited.
  Full runtime/final-train/release qualification remains open.

Full environment facts of Step 1b and the table of the packages installed then: `docs/evidence/step-1b/environment.md`.
