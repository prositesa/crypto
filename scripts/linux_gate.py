"""Linux gate: the project's checks in a pinned Linux container (task L1 of the Linux port).

The product is Linux only (user decision of 2026-10-15); the laptop is only the development
screen. This script runs on the laptop with the plain stdlib interpreter and drives Docker through
subprocess argument lists (no shell, so no MSYS path mangling)::

    C:/Python314/python.exe -I scripts/linux_gate.py gate --label L2

Subcommands (host side):

* ``image [--rebuild]``  build the runner image ``trader-linux-test:<key>`` when its key changed:
  the pinned python:3.14-slim-trixie linux/amd64 manifest, git, a uid 1000 user and a venv with
  both hash-pinned locks (scripts/linux-runner.Dockerfile; pip check must be clean).
* ``gate --label L``  the gate of a task. Three containers run in parallel (each takes one of the
  host's ``SLOT_COUNT`` slots): the tools (ruff check, ruff format --check, mypy --strict,
  lint-imports, lock.py verify), the FULL pytest suite in leg B (``PYTHONUTF8=1 LANG=C.UTF-8
  TZ=UTC``: the router's environment) and, in leg A (``PYTHONUTF8=0 LC_ALL=C``: strict ASCII, an
  environment production never uses), only the fixed encoding/file-I/O subset ``LEG_A_TESTS``
  (user decision LEGENDARY-HOME-ROUTER-20261120; the static ENC rules of tests/architecture
  already force an explicit UTF-8 on every text open, decode and text subprocess). Each leg is
  judged as strictly as before, with its own passed-test floor (``LEG_FLOORS``).
  Each container snapshots the read-only tree into /work and installs it offline first.
  With ``--serial``, the SAME tools and legs run one at a time, in tools/A/B order;
  the jobs, timeouts and strict verdict are unchanged. Parallel remains the default.
* ``pytest [--leg A|B] [-- args]``, ``tool NAME``  one leg or one tool, without a verdict.
* ``run -- CMD``  one command in the runner image WITH network and without any secret (for the
  public market checks of Phase 3).

The router target (user decision of 2026-10-29, readme-answers "Tests on the router itself, never
emulated"): the laptop never runs an emulated arm64 container again. The target-hardware runs go
to a throwaway TEST container on the router (aarch64, Debian 13, Python 3.14, without any product
data) over the Windows OpenSSH build; the laptop's native linux/amd64 Docker legs above stay as
they are. ``--target`` chooses the container from the closed selector ``ROUTER_TEST_TARGETS``:
``test`` (the default, so every command without it means what it meant before: ``trader-test``
at ``ROUTER_TEST_HOST``, or ``test_host`` and ``test_port`` in the deploy manifest), ``test2``
(``trader-test2`` at root@172.31.0.4) or ``test3`` (``trader-test3`` at root@172.31.0.5); no
other host, port or environment variable names a target (``router_target``). All three run the
TEST-ONLY image trader-test 0.1.3 (scripts/router_test_image.py: trader-vps 0.1.2 whose sshd also
lets root in by key), and the runner logs in there as root (user decision of 2026-10-31: root for
the test UID helper, so that every test, the UID-peer tests included, runs on the router). The
product container is never a target: before every run the laptop asks the target for its host
name, its login uid and its product data (``target_command``) and refuses one that does not
answer the chosen target's OWN host name, did not let root in or holds any path of
``ROUTER_PROTECTED``; the router side checks the same again, against the target the job names,
before it takes the lock (``this_target_problems``).

* ``router-pytest --leg A|B [--label L] [--target T] [-- args]``  one leg on the router with the
  same environment, report plugin and strict judging as the Docker leg. Only node ids under tests/
  and ``-k``, ``-m``, ``-x``, ``-q``, ``-v`` are accepted (``validate_router_pytest_args``): an
  option such as ``--basetemp`` or ``-p`` could point pytest outside the run's directory.
* ``router-gate --label L [--target T]``  both legs of the gate on the router, one after the
  other: leg A on ``LEG_A_TESTS``, then leg B on the FULL suite (``LEG_SELECTIONS``), each judged
  with its floor of ``LEG_FLOORS``. ``router-pytest`` and ``pytest`` run exactly the selection
  they are given (the full suite when none).
* ``arm64 --label L [--target T]``  the arm64 spot check, now native on the router: pip check, the
  VP-08 import check (runtime and dev), ruff check src, ``ARM64_SPOT_TESTS``.
* ``lock``  withdrawn: its aarch64 resolution ran in an emulated container.

A router run packs the tracked and untracked files git does not ignore (no secret-named file) into
``/data/test-runs/<label>-<utc>/``, installs the hash-pinned locks into a venv cached per lock
under ``/data/test-venv/<sha256>/`` (reused while its marker matches), one run at a time (a flock
under /data/test-runs whose record names the run's process group; a record under a free flock is
stale only when that group has no process left), under ``ionice -c 2 -n 7`` and ``nice -n 10``.
Each test container has its own /data, so its own lock and venv cache, and the laptop holds no
lock of its own: two runs on one target meet at that target's lock (``router_lock``), runs on two
targets never share one.
Each leg (and the spot check) gets a fresh tree unpacked from the pack (its own Hypothesis
database) and its own short private directory ``/data/s/<part>`` (its basetemp and reports, HOME
and TMPDIR; ``router_paths``) on the test container's local disk: under the run directory, whose
name holds the label, a socket in a test's tmp_path overran the 108 bytes of sun_path (unix(7);
the first run as root failed 13 tests with "AF_UNIX path too long" for that alone), and the
image's /scratch lies on the container's own overlay layer, where the store refuses every
database (VOLUME_NOT_LOCAL_DISK: 345 failures and 26 errors of one run for that alone). There
is no jail: the test container holds no product data and its own memory limit bounds a run (the
user-namespace jail of the first runs inside trader-vps made every root-owned path read as the
overflow uid 65534, and about 370 vault tests failed with VaultPermissionError for that alone).
``result.json`` is copied back and the run directory removed on success, failure and Ctrl-C:
``router-clean`` stops the run's process group (TERM, then KILL) before it removes the directory,
and every run removes the directories that earlier runs left once they are older than any run can
be (``sweep_runs``). Every remote command is built from the validated label or run name and fixed
paths only, with the system PATH (``remote_command``); the pytest arguments travel inside the
pack, never on a command line.

Root does only this on the router: the target check, the runner's own tree (unpacked as root:
uid 1000 cannot change its files), the lock, removing what earlier runs and a killed UID broker
left, making each part's private directory for uid 1000 in the root-owned /data/s
(``make_private``; ``router-clean`` removes them again while no run holds the lock,
``clean_scratch``), and the UID broker of each part: as in a Docker leg (``uid_fixture_spec``),
each part's inner run starts under scripts/linux_uid_peer_fixture.py, whose root broker serves
the UID-peer tests while the inner run itself is uid 1000 without any group. Everything else, the
run directory, the venv build and every test, runs as uid 1000 without any supplementary group
(``mkrun_command`` through setpriv, ``drop_to_tester``: router-inner keeps root only as its saved
uid, for ``regain_root`` in the child that starts a part's broker).

Router legs are NOT the Docker legs (do not read a router GREEN as a Docker GREEN or the other
way round): the broker's control directory /scratch/si5-uid-fixture lies in the test image's
root-owned /scratch, not in a fresh volume (router-inner removes one a killed broker left, under
the lock); a part's basetemp is /data/s/<part>/basetemp on the local disk (ext4 on the NVMe; the
Docker leg's /scratch/basetemp is an ext4 volume), at most a few bytes longer than the Docker
leg's and, like it, independent of the label; the container has its network interface
where a Docker leg has none; the memory limit is the container's (memory-max 6 GiB), not
``MEMORY_LIMIT`` per leg; git-ignored files are never sent (the Docker snapshot copies the whole
working tree); the Hypothesis database starts empty in every run. No limit is relaxed and no skip
is allowed to hide these differences.

L7 strict policy: every pytest failure or collection/setup/teardown error and every mypy error
is RED. No transition exception, owner move or known-failure baseline is read. The explicit
non-Windows skip allowset of the Docker gate (``ALLOWED_NONWINDOWS_SKIPS``) approves one exact
reason for exact node ids only: the router-target-only SafeBox latency acceptance
(``ROUTER_ONLY_TESTS``, si-design PLAN 4.4), which runs only where the router run's one marker
``ROUTER_TARGET_VARIABLE`` is set and is judged there, since a router run allows no skip
(``ROUTER_ALLOWED_SKIPS``). Every other skip is RED. Nonzero diagnostic exits without matching
diagnostics are also RED, while the containers still collect all diagnostics.

A leg is judged only by the report it wrote (review finding RV-L1-03): a pytest step without a
report, with a report whose exit status is not the process's, or with fewer passed tests than
its leg's floor of ``LEG_FLOORS`` (``PASSED_FLOOR`` for the full leg B, ``LEG_A_PASSED_FLOOR``
for leg A's subset) is RED (a single leg with a narrowed selection needs one passed test); the
arm64 spot check also refuses any skip.

Every gate run writes ``observed-results.json`` (actual failure, mypy and skip observations),
``failures.json`` (the normalised lines behind each fingerprint) and
``summary.json`` under ``.cache/linux-gate/<label>/run-NNNN/``. No clock is read here (the clock
rule, GLOSSARY 0.5): the run directory is numbered, and the durations and the start time come
from ``trader_domain.clock`` inside the container.

Exit codes: 0 GREEN, 1 RED, 2 usage error, 3 infrastructure (Docker, image, timeout, no result).

Inside a container the same file runs as ``python -I /src/scripts/linux_gate.py inner ...`` and
pytest loads it as a plugin (``-p scripts.linux_gate``) that records every outcome as JSON.
"""

import argparse
import base64
import builtins
import fnmatch
import gzip
import hashlib
import importlib.util
import io
import json
import os
import re
import secrets
import select
import shlex
import shutil
import signal
import socket
import stat
import subprocess
import sys
import tarfile
import tempfile
import threading
import time
import zipfile
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from contextlib import suppress
from dataclasses import dataclass, field, replace
from datetime import datetime
from pathlib import Path, PurePath
from types import MappingProxyType, ModuleType
from typing import IO, Any, Final, Literal, Protocol, Self, cast, overload

ROOT: Final = Path(__file__).resolve().parent.parent
DOCKERFILE: Final = ROOT / "scripts" / "linux-runner.Dockerfile"
LOG_ROOT: Final = ROOT / ".cache" / "linux-gate"
IMAGE_LOCKS: Final = ("requirements.lock", "requirements-dev.lock")

EXIT_GREEN: Final = 0
EXIT_RED: Final = 1
EXIT_USAGE: Final = 2
EXIT_INFRA: Final = 3

# --- images -------------------------------------------------------------------------------------
BASE_REPOSITORY: Final = "python:3.14-slim-trixie"
# The pinned manifests of python:3.14-slim-trixie (index sha256:a2b82f3c...). amd64: the approved
# download for the runner (plan section 1); arm64: the base of the router image (deploy/router),
# kept as the aarch64 target of deps/lock-manifest.json. No arm64 image is built or run here any
# more (user decision of 2026-10-29): the arm64 runs go to the router itself.
BASE_DIGESTS: Final[Mapping[str, str]] = {
    "amd64": "sha256:cfe2e24a75302a15934d37c2d86412893c0aa934dc3a97cbb439d04c01890ca9",
    "arm64": "sha256:7f47c8ffd4e70e88f7326b68e7df95109597ef66023a1052b7d1ec18390d2604",
}
# The laptop's own architecture: the only platform a container of this script may have.
NATIVE_PLATFORM: Final = "linux/amd64"
IMAGE_REPOSITORIES: Final[Mapping[str, str]] = {"amd64": "trader-linux-test"}
PIP_COMPILE: Final[Mapping[str, str]] = {"amd64": "--compile"}
KEY_LENGTH: Final = 12
EMULATION_WITHDRAWN: Final = (
    "the laptop never runs an emulated arm64 container (user decision of 2026-10-29, "
    "readme-answers 'Tests on the router itself, never emulated'); arm64 runs go to the router"
)

# --- the container ------------------------------------------------------------------------------
SOURCE_MOUNT: Final = "/src"
WORK: Final = "/work"
WORK_CACHE: Final = "/work/.cache"
# The per-container scratch volume (ext4): the pytest basetemp and the reports. It lies OUTSIDE
# the snapshot /work, because test_layout.py walks the tree and must never see test files there.
SCRATCH: Final = "/scratch"
HYPOTHESIS_DIRECTORY: Final = "/work/.cache/hypothesis"
VENV_PYTHON: Final = "/opt/venv/bin/python"
CONTAINER_HOME: Final = "/home/tester"
CONTAINER_PATH: Final = "/opt/venv/bin:/usr/local/bin:/usr/local/sbin:/usr/sbin:/usr/bin:/sbin:/bin"
CONTAINER_USER: Final = "1000:1000"
CONTAINER_UID: Final = 1000
# The test-only native UID broker of the UID-peer tests, around every Docker leg and every part of
# a router job; it may live this much longer than the leg's budget.
FIXTURE_SCRIPT: Final = "scripts/linux_uid_peer_fixture.py"
FIXTURE_GRACE_S: Final = 30
MEMORY_LIMIT: Final = "4g"
CACHE_VOLUME: Final = "trader-linux-cache"
HYPOTHESIS_VOLUME_PREFIX: Final = "trader-linux-hyp-"
TOOLS_LOCK: Final = "/work/.cache/.linux-gate-tools.lock"
# Six slots (2026-10-23): the laptop's Docker has 20 CPUs and 16.6 GB; a gate takes three, so
# focused runs and mutation drivers no longer queue behind it. Verdicts do not depend on it.
SLOT_COUNT: Final = 6
SLOT_PREFIX: Final = "trader-linux-slot-"
LABEL_KEY: Final = "trader.linux-gate"
RESULT_MARKER: Final = "LINUX-GATE-RESULT "

# The snapshot of the tree: the directories test_layout.py calls generated (GENERATED_DIRECTORIES)
# plus the caches of the tools; pruned at directory level (the .cache walk would be huge).
TOOL_CACHE_DIRECTORIES: Final = frozenset({".mypy_cache", ".ruff_cache"})
PRUNED_DIRECTORIES: Final = frozenset(
    {
        ".git",
        ".venv",
        ".cache",
        "_wf",
        ".pytest_cache",
        ".hypothesis",
        ".import_linter_cache",
        "__pycache__",
        *TOOL_CACHE_DIRECTORIES,
    }
)
FILE_MODE: Final = 0o644
DIRECTORY_MODE: Final = 0o755

# --- legs and steps -----------------------------------------------------------------------------
LEGS: Final = ("A", "B")
LEG_ENVIRONMENTS: Final[Mapping[str, Mapping[str, str]]] = {
    "A": {"PYTHONUTF8": "0", "LC_ALL": "C"},
    "B": {"PYTHONUTF8": "1", "LANG": "C.UTF-8", "TZ": "UTC"},
}
# What leg A runs in the gate and on the router (user decision LEGENDARY-HOME-ROUTER-20261120: the
# FULL suite runs only in leg B, the router's real environment; leg A's strict ASCII locale is never
# used in production, so it keeps only the tests whose subject depends on the process locale).
# Chosen by these tests' own subject, not by size: tests/architecture (the ENC rules: every text
# open, decode and text subprocess names UTF-8, statically, over the whole tree); the config
# sources' own no-implicit-encoding rule; the bootstrap loader in and out of UTF-8 mode
# (``-X utf8=0`` reads the locale's encoding: ASCII only here); the two CLI entries run with
# PYTHONUTF8 removed (their stdout/stderr take the locale's encoding); a non-ASCII database name
# under an ASCII file-system encoding (refused, never a crashing kernel call); non-ASCII file names
# through git and the sync state (surrogates under an ASCII locale); the scanner goldens (law L7:
# the same decision hashes in every leg). Pure codecs with an explicit encoding do not depend on
# the locale and run in leg B only. Every entry is a node id ``validate_router_pytest_args``
# accepts, so the router runs the same list.
LEG_A_TESTS: Final = (
    "tests/architecture",
    "tests/unit/config/test_static_rules.py",
    "tests/unit/config/test_bootstrap.py",
    "tests/unit/ctl/test_entry.py",
    "tests/unit/ctl/test_market_entry.py",
    "tests/unit/store/test_database_names.py",
    "tests/unit/scaffold/test_sync_state.py::test_byte_exact_round_trip_through_the_state",
    "tests/unit/scanner/test_scanner_goldens.py",
)
# The pytest selection of each leg of a gate (``gate``, ``router-gate``): () is the whole suite.
LEG_SELECTIONS: Final[Mapping[str, tuple[str, ...]]] = MappingProxyType({"A": LEG_A_TESTS, "B": ()})
TOOLS_ENVIRONMENT: Final = LEG_ENVIRONMENTS["B"]
TOOL_COMMANDS: Final[Mapping[str, tuple[str, ...]]] = {
    "ruff-check": ("ruff", "check", "."),
    "ruff-format": ("ruff", "format", "--check", "."),
    "mypy": ("mypy", "--strict"),
    "lint-imports": ("lint-imports", "--cache-dir", ".cache/import-linter-linux"),
    "lock-verify": ("python", "-I", "scripts/lock.py", "verify"),
}
TOOL_STEPS: Final = tuple(TOOL_COMMANDS)
SETUP_STEPS: Final = ("snapshot", "install")
# The plan's step list (section 1): every container snapshots and installs, then one runs the
# tools and the other two run the legs.
GATE_STEPS: Final = (*SETUP_STEPS, *TOOL_STEPS, *(f"pytest-{leg}" for leg in LEGS))
GATE_CONTAINERS: Final = ("tools", *(f"pytest-{leg}" for leg in LEGS))
EXIT_ZERO: Final = frozenset({0})
INSTALL_COMMAND: Final = (
    VENV_PYTHON, "-m", "pip", "install", "--isolated", "--no-index", "--no-deps",
    "--no-build-isolation", "--disable-pip-version-check", "--quiet", "-e", WORK,
)  # fmt: skip
PLUGIN_MODULE: Final = "scripts.linux_gate"
REPORT_OPTION: Final = "--linux-gate-report"
# A failed assertion prints its whole difference (pytest >= 8: verbosity_assertions), so that the
# fingerprint of a whole-tree failure (the process boundaries) covers every finding, not a
# truncated "N more items" summary (review finding RV-L1-01).
ASSERTION_DETAIL: Final = ("-o", "verbosity_assertions=2")
# A failed test prints a short traceback: pytest's default long style renders the repr of every
# frame's call arguments (repr_args > saferepr), and over a native runtime's object graph that
# rendering alone outlived the 2-minute pytest timeout and left trader-test unreachable until the
# user restarted it (NATIVE-PATH-77cd0022-B and DIAG-NATIVE-COMMIT3-bdff535d-B, 2026-11-21). The
# short style keeps the "E" lines the fingerprints are made of; a router caller cannot pass --tb
# (validate_router_pytest_args), so every leg gets it here.
SHORT_TRACEBACK: Final = "--tb=short"
PYTEST_OK: Final = frozenset({0, 1})  # pytest: all passed / some failed
MYPY_OK: Final = frozenset({0, 1})  # mypy: clean / type errors (2 is a crash or a usage error)
# Fewer passed tests in a full leg (leg B) than this means the suite did not run through (review
# finding RV-L1-03: an interpreter that ends with status 0 during collection writes no report at
# all; a conftest that drops a directory passes far fewer). Measured: 15822 passed per leg in the
# capture run of the L5 fix round (.cache/linux-gate/L5-fix/run-0001, with the new baseline tests
# still red there) and more in its final runs. L7 retires only Windows-specific cases and ports
# their portable laws; the fixed floor is not lowered by that retirement.
PASSED_FLOOR: Final = 15_800
# The same proof for leg A's subset ``LEG_A_TESTS``. Measured: 1902 passed in 412 s (pytest) on
# origin/main b39226ad9 (.cache/linux-gate/LEGA-SUBSET-b39226ad/run-0001, a diagnostic run of the
# list, 2026-11-20); the floor leaves room for about 50 retired cases.
LEG_A_PASSED_FLOOR: Final = 1_850
LEG_FLOORS: Final[Mapping[str, int]] = MappingProxyType(
    {"A": LEG_A_PASSED_FLOOR, "B": PASSED_FLOOR}
)
# The one pytest step of the arm64 spot check; every one of its tests must run (no skip).
SPOT_STEP: Final = "pytest-spot"
# The fixed arm64 spot list (plan L1; later tasks append store, vault, signing, websockets...).
# L2: the Store's file identity, names and volume rules (the router is aarch64). L3: the writer
# lock (flock, CLOEXEC, a killed holder) and the kill faults of the Store. L4: the TLS trust (the
# Debian CA bundle of the arm64 image) and one websockets contract file (reset, flow control).
ARM64_SPOT_TESTS: Final = (
    "tests/unit/scaffold/test_lock.py",
    "tests/unit/store/test_volume.py",
    "tests/unit/store/test_database_names.py",
    "tests/unit/store/test_database_aliases.py",
    "tests/unit/store/test_writer_lock.py",
    "tests/unit/store/test_fault_kill.py",
    "tests/unit/transport/test_wire_and_tls.py",
    "tests/contract/stream/test_ws_transport_live.py",
    "tests/unit/risk/test_risk_math_golden.py",
    "tests/unit/risk/test_risk_math_properties.py",
    "tests/unit/risk/test_determinism.py",
    "tests/safebox/test_guard_rules.py",
    "tests/safebox/frozen/test_guard_properties.py",
    "tests/unit/vault/test_linux_vault_vectors.py",
    "tests/unit/vault/test_file_vault_io.py",
    "tests/unit/vault/test_linux_cli.py",
    "tests/unit/transport/test_signing_rsa.py",
    "tests/unit/vault/test_process_guard.py",
    "tests/safebox/vault/test_atomic_file_replace.py",
    "tests/safebox/vault/test_authenticated_payload.py",
    "tests/safebox/vault/test_composition.py",
    "tests/safebox/vault/test_entry_payload.py",
    "tests/safebox/vault/test_file_header.py",
    "tests/safebox/vault/test_file_vault_read.py",
    "tests/safebox/vault/test_held_index_auth.py",
    "tests/safebox/vault/test_index_codec.py",
    "tests/safebox/vault/test_key_intake.py",
    "tests/safebox/vault/test_masker_floor.py",
    "tests/safebox/vault/test_names.py",
    "tests/safebox/vault/test_portable_contract.py",
    "tests/safebox/vault/test_scrub.py",
    "tests/safebox/vault/test_secret.py",
    "tests/safebox/vault/test_secret_scan.py",
    "tests/safebox/vault/test_shared_kat.py",
    "tests/safebox/vault/test_subkeys.py",
    "tests/safebox/vault/test_vault_contract.py",
    "tests/safebox/vault/test_vault_key.py",
    "tests/safebox/vault/test_writer_runtime.py",
    "tests/safebox/vault/test_keys.py",
    "tests/safebox/sign/test_binance.py",
    "tests/safebox/sign/test_bybit.py",
    "tests/safebox/sign/test_custody.py",
    "tests/safebox/sign/test_kraken.py",
    "tests/safebox/sign/test_okx.py",
    "tests/safebox/sign/test_wsauth.py",
    "tests/safebox/vault/test_atomic_batch.py",
    "tests/safebox/vault/test_intake.py",
    "tests/unit/execution/test_journal_sink_contract.py",
    "tests/unit/execution/test_ejournal.py",
    "tests/unit/execution/test_ej_replay.py",
    "tests/unit/store/test_e4_journal.py",
    "tests/unit/store/test_risk_publication.py",
    "tests/unit/execution/test_native_tx1.py",
    "tests/unit/execution/test_native_oms_outcome.py",
    "tests/unit/execution/test_dispatch_runtime.py",
    "tests/unit/transport/test_sbox_client.py",
    "tests/unit/adapters/binance/test_trade_face.py",
)

# --- time budgets (subprocess timeouts; no clock is read by this module) -------------------------
# A whole leg took 3093-3365 s on its own (gates P4-R11-B2/B3) and was killed at 3600 s when other
# slots were busy (P4-R11 run-0001, 2026-10-23). With the Phase 5 suite both legs reached 86 % at
# 7200 s beside another gate (PR20-foundation-90ab47820 run-0001, 2026-10-30): 3 h then.
# With trains 5 and 6 both legs reached 87 % at 10800 s while still progressing (TRAIN5R3-4fcbadb36
# run-0001; TRAIN6C-ffcb3e0c8, started on an idle machine, 87 % at 9960 s; 2026-11-07). The user set
# every long budget to 6 h that day so gates stop being cut off as the suite grows: a whole leg, a
# router ARM64 run and the wait for a free slot. Short steps (tools, builds, venv) keep theirs.
PYTEST_TIMEOUT_S: Final = 21600
TOOLS_TIMEOUT_S: Final = 2400
ARM64_TIMEOUT_S: Final = 21600
BUILD_TIMEOUT_S: Final = 5400
QUICK_TIMEOUT_S: Final = 120
SLOT_WAIT_S: Final = 21600
SLOT_POLL_S: Final = 10
NS_PER_S: Final = 1_000_000_000

# --- the router (user decision of 2026-10-29: target-hardware runs on the router itself) ---------
# The runs go to a throwaway test container (trader-test, user 2026-10-30, by default), never to
# the product container trader-vps: the default's host comes from ``test_host``/``test_port`` of
# the deploy manifest of scripts/sync_state.py when it names them (the manifest's ``host`` is the
# product container and is never read here), and every run first checks the target's own host
# name and that it holds no product data (``target_command``, ``this_target_problems``). It logs
# in as root (user decision of 2026-10-31; the TEST-ONLY image trader-test 0.1.3 lets root in by
# key) for the UID broker of each part; everything else runs as ``ROUTER_UID`` without any group.
ROUTER_MANIFEST: Final = ROOT / ".cache" / "sync-router" / "manifest.json"
ROUTER_TEST_HOST: Final = "root@172.31.0.3"
ROUTER_TEST_HOSTNAME: Final = "trader-test"
# The closed target selector (Root's release of 2026-11-09: the user creates two more TEST-ONLY
# containers from the same image trader-test 0.1.3). Each value names one fixed root login and
# the host name that container must answer, on the laptop (``check_target``) and on the router
# (``this_target_problems``). No other host, port, spelling, alias or environment variable names a
# target (Root, 2026-11-09): the deploy manifest's test_host/test_port, when present, must equal the
# default's literal login and port exactly (``router_target``) and move nothing.
ROUTER_DEFAULT_TARGET: Final = "test"
ROUTER_TEST_TARGETS: Final[Mapping[str, tuple[str, str]]] = MappingProxyType(
    {
        ROUTER_DEFAULT_TARGET: (ROUTER_TEST_HOST, ROUTER_TEST_HOSTNAME),
        "test2": ("root@172.31.0.4", "trader-test2"),
        "test3": ("root@172.31.0.5", "trader-test3"),
    }
)
# The product container trader-vps: never a target, whatever a manifest names (its host name and
# its product data are refused by the target check as well).
ROUTER_PRODUCT_HOSTS: Final = frozenset({"172.31.0.2", "trader-vps"})
# The one exact marker of a router run: ``router_paths`` gives every child of a part's inner run on
# a test container this variable with this value (``child_environment``); a Docker leg's
# environment is built whole from CONTAINER_PATHS and never has it. ``on_router_target`` reads it.
# Its value is the same on every test container: all run the one image, and the marker says that
# this is a router run, not which container it is (the run's summary names that, ``target_record``).
ROUTER_TARGET_VARIABLE: Final = "LINUX_GATE_TARGET"
ROUTER_TARGET_VALUE: Final = ROUTER_TEST_HOSTNAME
ROUTER_DEFAULT_PORT: Final = 22
TARGET_MARKER: Final = "LINUX-GATE-TARGET "
TARGET_REFUSED: Final = "LINUX-GATE-TARGET-REFUSED "
MAX_PORT: Final = 65535
ROUTER_PYTHON: Final = "/usr/local/bin/python3.14"
ROUTER_MACHINE: Final = "aarch64"
ROUTER_LOGIN_UID: Final = 0  # root: the login, router-inner's start and each part's UID broker
ROUTER_UID: Final = 1000  # the tests, the venv build, the run directory and the parts' trees
ROUTER_NICE: Final = 10
# Best effort, lowest priority: the product's disk work goes first (util-linux ionice).
ROUTER_IONICE: Final = ("ionice", "-c", "2", "-n", "7")
# Root runs a command as ROUTER_UID: real and effective uid and gid, no supplementary group.
AS_TESTER: Final = (
    "setpriv", f"--reuid={ROUTER_UID}", f"--regid={ROUTER_UID}", "--clear-groups", "--",
)  # fmt: skip
# The directories a router run writes, and the test image's root-owned directory where the UID
# broker of a part keeps its control socket (scripts/linux_uid_peer_fixture.CONTROL_DIR; a unit
# test keeps the two equal; a socket needs no local disk, a database does).
ROUTER_RUNS: Final = "/data/test-runs"
ROUTER_VENVS: Final = "/data/test-venv"
ROUTER_SCRATCH: Final = "/scratch"
# The parts' private directories: root's own directory on the test container's local disk (/data,
# ext4 on the NVMe; /scratch lies on the container's overlay layer, where the store refuses every
# database: VOLUME_NOT_LOCAL_DISK). /data is uid 1000's, so root removes what is there and makes it
# afresh under the lock (``prepare_private``) and works in it only through a descriptor.
ROUTER_PRIVATE: Final = "/data/s"
ROUTER_PRIVATE_MODE: Final = 0o755
ROUTER_CONTROL: Final = "si5-uid-fixture"
# The product data: a target where any of these exists is the product container and is refused.
ROUTER_PROTECTED: Final = (
    "/data/tape", "/data/archive", "/data/recorder", "/data/ollama", "/data/selftest",
)  # fmt: skip
ROUTER_SYSTEM_PATH: Final = "/usr/local/bin:/usr/local/sbin:/usr/sbin:/usr/bin:/sbin:/bin"
ROUTER_LOCK_NAME: Final = ".runner.lock"
ROUTER_PACK: Final = "router-pack.tar.gz"
ROUTER_JOB: Final = "job.json"
ROUTER_RESULT: Final = "result.json"
ROUTER_OWNER: Final = "owner.json"  # the process group of the run (router-clean stops it)
ROUTER_FETCHED: Final = "router-result.json"
ROUTER_JOB_SCHEMA: Final = "linux-gate-router-job-v1"
VENV_MARKER: Final = ".trader-test-venv.json"
VENV_SCHEMA: Final = "linux-gate-router-venv-v1"
# The jobs a router run can do: one leg, the spot check, both legs. Each leg and the spot check is
# a part with its own fresh tree; the inner run of a part runs mode pytest (a leg) or arm64.
ROUTER_MODES: Final = ("pytest", "arm64", "legs", "dependency-resolve")
SPOT_PART: Final = "spot"
ROUTER_PARTS: Final = (*LEGS, SPOT_PART)
# The setup of a router run (the runner's unpacked snapshot, the cached venv) and of each part
# (its fresh tree, the editable install); a part's step is "<step>-<part>".
ROUTER_SETUP: Final = ("snapshot", "venv")
PART_SETUP: Final = ("tree", "install")
SPOT_STEPS: Final = ("pip-check", "vp08-runtime", "vp08-dev", "ruff-src", "pytest-spot")
ROUTER_BUSY_EXIT: Final = 75  # EX_TEMPFAIL: another run holds the router lock
SSH_TRANSPORT_EXIT: Final = 255  # OpenSSH lost transport; never a native test verdict.
BUSY_MARKER: Final = "LINUX-GATE-ROUTER-BUSY "
VENV_BUILD_TIMEOUT_S: Final = 2400
ROUTER_TRANSFER_TIMEOUT_S: Final = 600
ROUTER_KILL_GRACE_S: Final = 60
ROUTER_STOP_GRACE_S: Final = 10  # router-clean: TERM, this long, then KILL
ROUTER_MARGIN_S: Final = 300
# The remote budget of each job (coreutils timeout on the router); the host waits a margin longer.
ROUTER_BUDGETS: Final[Mapping[str, int]] = {
    "pytest": VENV_BUILD_TIMEOUT_S + PYTEST_TIMEOUT_S,
    "arm64": VENV_BUILD_TIMEOUT_S + ARM64_TIMEOUT_S,
    "legs": VENV_BUILD_TIMEOUT_S + 2 * PYTEST_TIMEOUT_S,
    "dependency-resolve": 660,
}
# A run directory this much older than a new run (by the router times in their names) belongs to
# no live run: its budget, the kill grace, the upload and a margin are over.
ROUTER_SWEEP_AGE_S: Final = (
    max(ROUTER_BUDGETS.values()) + ROUTER_KILL_GRACE_S + ROUTER_TRANSFER_TIMEOUT_S + ROUTER_MARGIN_S
)
# The only pytest arguments a router run takes besides node ids under tests/ (review finding: an
# option such as --basetemp, -p, -c, -o or --rootdir could point pytest at the product data).
ROUTER_PYTEST_FLAGS: Final = frozenset({"-x", "-q", "-v", "-rP"})
ROUTER_PYTEST_VALUED: Final = frozenset({"-k", "-m"})
# A part's private directory is ``ROUTER_PRIVATE/<part>`` (root makes it for ROUTER_UID under the
# lock, ``make_private``): its basetemp and reports, and these directories, its HOME and
# TMPDIR. A short path that does not hold the label: a socket in a test's tmp_path must fit the
# 108 bytes of sun_path (unix(7)) as it does in a Docker leg (/scratch/basetemp).
PART_TMP: Final = "tmp"
PART_DIRECTORIES: Final = ("home", PART_TMP)
STAT_PGRP: Final = 2  # /proc/<pid>/stat after the command name: state ppid pgrp ...
STAT_STARTTIME: Final = 19  # ... starttime (field 22)
# Copies of scripts/sync_state.py (scripts do not import each other at run time; a unit test keeps
# them equal): the Windows OpenSSH lookup (only that build reaches the Windows ssh-agent that holds
# the router key), the ssh options, the host form and the secret-name rules of .gitignore.
WINDOWS_OPENSSH_DIR: Final = ("System32", "OpenSSH")
SYSTEM_ROOT_NAMES: Final = ("SystemRoot", "SYSTEMROOT")
SSH_CONNECT_TIMEOUT_S: Final = 8
SSH_OPTIONS: Final = (
    "-o", "BatchMode=yes", "-o", f"ConnectTimeout={SSH_CONNECT_TIMEOUT_S}",
    "-o", "StrictHostKeyChecking=accept-new",
    "-o", "ServerAliveInterval=30", "-o", "ServerAliveCountMax=6",
)  # fmt: skip
HOST_RE: Final = re.compile(r"^(?:[A-Za-z0-9_][A-Za-z0-9._-]*@)?[A-Za-z0-9][A-Za-z0-9._-]*$")
SECRET_DIRS: Final = frozenset({"secrets", "secret"})
SECRET_NAMES: Final = (
    ".env", ".env.*", "*.env", "*.pem", "*.key", "*.p8", "*.p12", "*.pfx", "*.der", "*.crt",
    "*.cer", "*.jks", "*.kdbx", "id_rsa*", "id_ed25519*", "id_ecdsa*", "*.ppk",
    "credentials*.json", "auth.json", "token*.json", "*.token", "*.secret", "*.keystore",
    "*secret*.[jtyic]*", "*api_key*.[jtyic]*", "*api-key*.[jtyic]*", "*apikey*.[jtyic]*",
    "*password*.[jtyic]*", "*passwd*.[jtyic]*", "*credential*.[jtyic]*", "token.[jtyic]*",
    "tokens.[jtyic]*", "bootstrap.toml",
)  # fmt: skip
PACK_UID: Final = 1000

# --- strict observation policy -----------------------------------------------------------------
# Router-target-only acceptance tests. si-design PLAN 4.4 sets "Latency targets on the router";
# the user decided that target-hardware tests run on the router itself (readme-answers 2026-10-29
# "Tests on the router itself, never emulated") and set the SafeBox gate's p99 target to 5 ms
# there (readme-answers 2026-10-31 "SafeBox gate latency target p99 raised to 5 ms"; p99.9 stays
# 6 ms). The laptop Docker legs measure the laptop's Docker disk instead (its journal write(2)
# stalls 5-22 ms), so these exact tests skip there with this one exact reason, and only there:
# a router run allows no skip at all (``ROUTER_ALLOWED_SKIPS``) and must run and pass them.
ROUTER_ONLY_REASON: Final = (
    "router-target only: the SafeBox SI5 latency acceptance (si-design PLAN 4.4) is judged on "
    "trader-test, not on a laptop Docker leg"
)
ROUTER_ONLY_TESTS: Final = frozenset(
    {"tests/safebox/gate/test_si5c_system.py::test_the_gate_adds_at_most_5_ms_p99_and_6_ms_p999"}
)
# The strict allowset of the Docker gate: an approved reason and the exact node ids it may skip.
ALLOWED_NONWINDOWS_SKIPS: Final[Mapping[str, frozenset[str]]] = MappingProxyType(
    {ROUTER_ONLY_REASON: ROUTER_ONLY_TESTS}
)
# A router run (router-pytest, router-gate) allows no skip: the router-only tests are judged there.
ROUTER_ALLOWED_SKIPS: Final[Mapping[str, frozenset[str]]] = MappingProxyType({})
TAIL_LINES: Final = 40
SKIP_LONGREPR_PARTS: Final = 3

# --- failure fingerprints (review finding RV-L1-01) ---------------------------------------------
# pytest marks the lines of an error with "E" and spaces. The fingerprint of a failure is the
# sha256 of those lines (every non-blank line when it has none), normalised so that the same
# failure gives the same fingerprint in every run: line numbers, object addresses, temporary
# paths and process ids become placeholders.
ERROR_LINE_PREFIX: Final = "E "
FAILURE_LINES_KEPT: Final = 80  # normalised lines of one failure kept in the report
FAILURE_LINE_CHARS: Final = 400  # characters of one kept line
_TEMPORARY_PATH: Final = (
    rf"(?:{re.escape(SCRATCH)}|{re.escape(ROUTER_PRIVATE)}|{re.escape(ROUTER_RUNS)}|/tmp|/var/tmp)"
    rf"/[^\s'\"`,;:()\[\]{{}}]*"
)
_NORMALISERS: Final = (
    (re.compile(r"0x[0-9a-fA-F]+"), "0x?"),
    (re.compile(_TEMPORARY_PATH), "<tmp>"),
    (re.compile(r"\.py:\d+"), ".py:N"),
    (re.compile(r"\bline \d+"), "line N"),
    (re.compile(r"\bpid[=: ]+\d+"), "pid=N"),
)

_LABEL_RE: Final = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
_RUN_RE: Final = re.compile(r"^run-(\d{4,})$")
# A router run directory: the label and the router's UTC time of its creation.
_ROUTER_RUN_RE: Final = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}-\d{8}T\d{6}Z$")
_RUN_STAMP_CHARS: Final = len("20261029T101500Z")
_VENV_KEY_RE: Final = re.compile(r"^[0-9a-f]{64}$")
# A node id of a router run: a path under tests/ (no dot segment, no absolute path) and an
# optional "::" selector.
_NODE_PATH_RE: Final = re.compile(r"^tests(?:/[A-Za-z0-9_][A-Za-z0-9_.-]*)*/?$")
_MYPY_RE: Final = re.compile(
    r"^(?P<file>[^:\s][^:]*):(?P<line>\d+):(?:\d+:)? error: (?P<message>.*?)"
    r"(?:  \[(?P<code>[a-z0-9-]+)\])?$"
)


class InfraError(Exception):
    """Docker, the image or a container failed; the gate cannot judge the tree."""


class UsageError(Exception):
    """The command line asks for something the gate cannot do."""


class RouterBusyError(Exception):
    """Another router run holds the lock under ROUTER_RUNS (one run at a time)."""

    def __init__(self, holder: Mapping[str, Any]) -> None:
        """Remember the record of the holder (its run name and process id)."""
        super().__init__(f"another router test run holds the lock: {holder.get('run', '?')}")
        self.holder = dict(holder)


# =================================================================================================
# Pure parts (unit-tested in tests/unit/scaffold/test_linux_gate.py)
# =================================================================================================


def image_key(dockerfile: bytes, locks: Sequence[bytes], base_digest: str) -> str:
    """The image tag key: sha256 over the Dockerfile, the locks and the base digest, 12 hex."""
    digest = hashlib.sha256()
    for part in (dockerfile, *locks, base_digest.encode("ascii")):
        digest.update(hashlib.sha256(part).digest())
    return digest.hexdigest()[:KEY_LENGTH]


def native_arch(arch: str) -> str:
    """``arch`` when this laptop runs it natively (amd64); any other one would be emulated."""
    if arch not in IMAGE_REPOSITORIES:
        raise UsageError(f"no {arch} image: {EMULATION_WITHDRAWN}")
    return arch


def image_tag(arch: str, key: str) -> str:
    """``trader-linux-test:<key>`` (amd64, the only image)."""
    return f"{IMAGE_REPOSITORIES[native_arch(arch)]}:{key}"


def base_reference(arch: str) -> str:
    """The pinned base manifest of ``arch`` as a tag@digest reference (the build's FROM)."""
    return f"{BASE_REPOSITORY}@{BASE_DIGESTS[arch]}"


def build_args(arch: str, tag: str, key: str, context: Path) -> list[str]:
    """The ``docker build`` argument list of the runner image of ``arch`` (amd64 only)."""
    native_arch(arch)
    return [
        "docker", "build", "--platform", f"linux/{arch}", "--progress=plain",
        "--build-arg", f"BASE={base_reference(arch)}",
        "--build-arg", f"PIP_COMPILE={PIP_COMPILE[arch]}",
        "--label", f"{LABEL_KEY}.key={key}",
        "--tag", tag, "--file", str(context / "Dockerfile"), str(context),
    ]  # fmt: skip


@dataclass(frozen=True, slots=True)
class Mount:
    """One mount of a container: a bind of a host path, a named volume or an anonymous volume."""

    target: str
    source: str = ""
    kind: str = "volume"
    readonly: bool = False

    def option(self) -> str:
        """The ``--mount`` value."""
        parts = [f"type={self.kind}"]
        if self.source:
            parts.append(f"source={self.source}")
        parts.append(f"target={self.target}")
        if self.readonly:
            parts.append("readonly")
        return ",".join(parts)


@dataclass(frozen=True, slots=True)
class ContainerSpec:
    """Everything ``docker create`` needs for one container of the gate."""

    image: str
    command: tuple[str, ...]
    platform: str = NATIVE_PLATFORM
    network: bool = False
    mounts: tuple[Mount, ...] = ()
    env: tuple[tuple[str, str], ...] = ()
    labels: tuple[tuple[str, str], ...] = ()
    user: str = CONTAINER_USER


def create_args(spec: ContainerSpec, name: str, *, auto_remove: bool = True) -> list[str]:
    """The original default argv; retained leases defer removal until owned cleanup.

    An init, never pulled, offline unless requested, uid 1000, bounded memory and
    the native platform remain unchanged in both ownership modes.
    """
    if spec.platform != NATIVE_PLATFORM:
        raise UsageError(f"no {spec.platform} container: {EMULATION_WITHDRAWN}")
    args = [
        "docker", "create", "--name", name, "--init", "--pull=never",
        "--platform", spec.platform, "--network", "bridge" if spec.network else "none",
        "--user", spec.user, "--memory", MEMORY_LIMIT, "--workdir", WORK,
    ]  # fmt: skip
    if auto_remove:
        args.insert(4, "--rm")
    for key, value in spec.labels:
        args += ["--label", f"{key}={value}"]
    for mount in spec.mounts:
        args += ["--mount", mount.option()]
    for key, value in spec.env:
        args += ["--env", f"{key}={value}"]
    return [*args, spec.image, *spec.command]


def source_mount(root: Path) -> Mount:
    """The tree, read-only, at /src."""
    return Mount(target=SOURCE_MOUNT, source=str(root), kind="bind", readonly=True)


def inner_command(mode: str, *options: str, rest: Sequence[str] = ()) -> tuple[str, ...]:
    """This script inside the runner image. The options come BEFORE the mode: everything after
    the mode is the remainder (a pytest argument list or a command)."""
    script = f"{SOURCE_MOUNT}/scripts/linux_gate.py"
    return (VENV_PYTHON, "-I", script, "inner", *options, mode, "--", *rest)


@dataclass(frozen=True, slots=True)
class InnerPaths:
    """Where an inner run reads the tree, works, keeps its scratch, finds its venv and what
    environment its children get. ``copy``: snapshot ``source`` into ``work`` first (the
    container); the router run unpacked its snapshot already. ``tmp``: the TMPDIR of the
    children ("" = the container's own /tmp). ``target``: the value of ``ROUTER_TARGET_VARIABLE``
    the children get ("" = none: a Docker leg)."""

    source: Path
    work: str
    scratch: str
    python: str
    home: str
    path: str
    copy: bool = True
    tmp: str = ""
    target: str = ""


CONTAINER_PATHS: Final = InnerPaths(
    Path(SOURCE_MOUNT), WORK, SCRATCH, VENV_PYTHON, CONTAINER_HOME, CONTAINER_PATH
)


def validate_run(run: str) -> str:
    """A router run directory name: ``<label>-<YYYYMMDDTHHMMSSZ>``."""
    if _ROUTER_RUN_RE.fullmatch(run) is None:
        raise UsageError(f"router run {run!r} must match {_ROUTER_RUN_RE.pattern}")
    return run


ROOT_ROLE_RUNS: Final = "/scratch/linux-gate-installed-role"
_ROOT_ROLE_RUN_RE: Final = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}--role-[0-9a-f]{32}$")


def validate_root_role_run(run: str) -> str:
    """Only the closed installed-role courier uses a nonce-named protected directory."""
    if _ROOT_ROLE_RUN_RE.fullmatch(run) is None:
        raise UsageError("invalid installed-role run name")
    return run


def validate_venv_key(key: str) -> str:
    """A cached venv is named by 64 hex digits (``venv_key``)."""
    if _VENV_KEY_RE.fullmatch(key) is None:
        raise UsageError(f"venv key {key!r} must be 64 lowercase hex digits")
    return key


def validate_part(part: str) -> str:
    """A part of a router run: a leg or the spot check."""
    if part not in ROUTER_PARTS:
        raise UsageError(f"router part {part!r} must be one of {list(ROUTER_PARTS)}")
    return part


def validate_target(name: object) -> str:
    """A router target: one value of the closed selector ``ROUTER_TEST_TARGETS``, nothing else."""
    if type(name) is not str or name not in ROUTER_TEST_TARGETS:
        raise UsageError(f"router target {name!r} must be one of {list(ROUTER_TEST_TARGETS)}")
    return name


def target_hostname(name: object) -> str:
    """The host name the test container of target ``name`` must answer (its own, fixed)."""
    return ROUTER_TEST_TARGETS[validate_target(name)][1]


def router_paths(run: str, key: str, part: str) -> InnerPaths:
    """The paths of the inner run of one part on the router: its fresh tree in the part's own
    directory of the run directory, its private directory ``/data/s/<part>`` on the local disk
    (its basetemp and reports, HOME and TMPDIR: no path a test makes depends on the label), the
    cached venv and the router run's marker (``ROUTER_TARGET_VARIABLE``)."""
    base = f"{ROUTER_RUNS}/{validate_run(run)}/{validate_part(part)}"
    private = f"{ROUTER_PRIVATE}/{part}"
    venv = f"{ROUTER_VENVS}/{validate_venv_key(key)}"
    return InnerPaths(
        source=Path(f"{base}/work"),
        work=f"{base}/work",
        scratch=private,
        python=f"{venv}/bin/python",
        home=f"{private}/home",
        path=f"{venv}/bin:{ROUTER_SYSTEM_PATH}",
        copy=False,
        tmp=f"{private}/{PART_TMP}",
        target=ROUTER_TARGET_VALUE,
    )


def install_command(paths: InnerPaths = CONTAINER_PATHS) -> tuple[str, ...]:
    """``INSTALL_COMMAND`` with the venv and the work tree of ``paths``."""
    return (paths.python, *INSTALL_COMMAND[1:-1], paths.work)


def leg_command(
    report: str, extra: Sequence[str], *, python: str = VENV_PYTHON, scratch: str = SCRATCH
) -> list[str]:
    """The pytest command of one leg: the recorder plugin, the basetemp on the ext4 volume, every
    test even when a module fails to import (collection errors are always RED), the whole
    difference of a failed assertion (the fingerprints) and a short traceback (no argument reprs,
    ``SHORT_TRACEBACK``)."""
    return [
        python, "-m", "pytest", "-p", PLUGIN_MODULE, REPORT_OPTION, report,
        f"--basetemp={scratch}/basetemp", "--continue-on-collection-errors", *ASSERTION_DETAIL,
        SHORT_TRACEBACK, "-q", *extra,
    ]  # fmt: skip


def child_environment(
    extra: Mapping[str, str], *, paths: InnerPaths = CONTAINER_PATHS
) -> dict[str, str]:
    """The whole environment of a child process of an inner run: PATH, HOME, TMPDIR and the
    router run's marker (the router) and ``extra``."""
    tmp = {"TMPDIR": paths.tmp} if paths.tmp else {}
    target = {ROUTER_TARGET_VARIABLE: paths.target} if paths.target else {}
    return {"PATH": paths.path, "HOME": paths.home, **tmp, **target, **extra}


def on_router_target(environment: Mapping[str, str]) -> bool:
    """Whether ``environment`` is a router run's (its one exact marker ``ROUTER_TARGET_VARIABLE``
    = ``ROUTER_TARGET_VALUE``): the router-only tests (``ROUTER_ONLY_TESTS``) run only then."""
    return environment.get(ROUTER_TARGET_VARIABLE) == ROUTER_TARGET_VALUE


def validate_label(label: str) -> str:
    """A label names a log directory: letters, digits, dot, dash and underscore."""
    if _LABEL_RE.fullmatch(label) is None:
        raise UsageError(f"label {label!r} must match {_LABEL_RE.pattern}")
    return label


def find_result(output: str) -> dict[str, Any] | None:
    """The result document an inner run printed last, or None."""
    for line in reversed(output.splitlines()):
        if line.startswith(RESULT_MARKER):
            loaded = json.loads(line.removeprefix(RESULT_MARKER))
            return loaded if isinstance(loaded, dict) else None
    return None


@dataclass(frozen=True, slots=True, order=True)
class MypyError:
    """One ``error:`` line of mypy."""

    file: str
    line: int
    code: str
    message: str


def parse_mypy(output: str) -> list[MypyError]:
    """Every error line of mypy's output (notes and the summary line are not errors)."""
    errors: list[MypyError] = []
    for raw in output.splitlines():
        match = _MYPY_RE.match(raw.strip())
        if match is not None:
            errors.append(
                MypyError(
                    file=match["file"].replace("\\", "/"),
                    line=int(match["line"]),
                    code=match["code"] or "",
                    message=match["message"],
                )
            )
    return errors


def skip_reason(longrepr: object) -> str:
    """The reason of a skip report (pytest gives ``(path, lineno, reason)``)."""
    if isinstance(longrepr, tuple) and len(longrepr) == SKIP_LONGREPR_PARTS:
        reason = str(longrepr[2])
    else:
        reason = str(longrepr)
    return reason.removeprefix("Skipped: ")


def _normalised(line: str) -> str:
    for pattern, placeholder in _NORMALISERS:
        line = pattern.sub(placeholder, line)
    return line.rstrip()


def failure_lines(text: str) -> list[str]:
    """The normalised lines of a failure report: its "E " lines, or every non-blank line when
    it has none (a failure without a traceback)."""
    lines = [line for line in text.splitlines() if line.startswith(ERROR_LINE_PREFIX)]
    if not lines:
        lines = [line for line in text.splitlines() if line.strip()]
    return [_normalised(line) for line in lines]


def fingerprint_of(lines: Sequence[str]) -> str:
    """The fingerprint of a failure: sha256 of its normalised lines, 64 hex digits."""
    text = "\n".join(lines)
    return hashlib.sha256(text.encode("utf-8", errors="backslashreplace")).hexdigest()


def combined_fingerprint(fingerprints: Sequence[str]) -> str:
    """One fingerprint for a node that failed in several phases with the same kind (a setup and
    a teardown error): the fingerprint itself when there is one, else one over the sorted set."""
    if len(fingerprints) == 1:
        return fingerprints[0]
    return fingerprint_of(sorted(fingerprints))


@dataclass
class Observed:
    """What one gate run saw. ``reports`` holds the pytest report of each leg (None when the leg
    wrote none); ``fingerprints`` and ``failure_lines`` describe each failure; ``skip_ids`` the
    node ids each skip reason skipped, by leg."""

    step_exits: dict[str, int] = field(default_factory=dict)
    step_tails: dict[str, str] = field(default_factory=dict)
    mypy_errors: list[MypyError] = field(default_factory=list)
    failures: set[tuple[str, str, str]] = field(default_factory=set)
    skips: dict[str, Counter[str]] = field(default_factory=dict)
    skip_ids: dict[str, dict[str, list[str]]] = field(default_factory=dict)
    reports: dict[str, Mapping[str, Any] | None] = field(default_factory=dict)
    fingerprints: dict[tuple[str, str, str], str] = field(default_factory=dict)
    failure_lines: dict[tuple[str, str, str], list[str]] = field(default_factory=dict)

    def reported_legs(self) -> list[str]:
        """The legs that wrote a report, in leg order."""
        return [leg for leg in LEGS if isinstance(self.reports.get(leg), Mapping)]


def expected_steps() -> list[tuple[str, frozenset[int]]]:
    """Every step a gate run must report and the exit codes it may end with. The setup steps
    and tools must pass outright; mypy/pytest may finish their diagnostic collection before the
    strict comparison rejects every reported error or nonzero exit without diagnostics."""
    steps = [(f"{c}:{s}", EXIT_ZERO) for c in GATE_CONTAINERS for s in SETUP_STEPS]
    steps += [(s, MYPY_OK if s == "mypy" else EXIT_ZERO) for s in TOOL_STEPS]
    steps += [(f"pytest-{leg}", PYTEST_OK) for leg in LEGS]
    return steps


def _step_findings(
    observed: Observed, expected: Sequence[tuple[str, frozenset[int]]] | None = None
) -> list[str]:
    findings: list[str] = []
    for step, allowed in expected_steps() if expected is None else expected:
        code = observed.step_exits.get(step)
        if code is None:
            findings.append(f"step {step} did not run")
        elif code not in allowed:
            tail = observed.step_tails.get(step, "").strip().splitlines()[-1:]
            findings.append(f"step {step} failed with exit {code}{': ' + tail[0] if tail else ''}")
    return findings


def report_problems(step: str, code: int, report: object, *, floor: int) -> list[str]:
    """Why the pytest report of ``step`` (which ended with ``code``) does not prove that its
    tests ran: no report, a report whose exit status is not the process's (the run was cut
    short after it was written), or fewer than ``floor`` passed tests."""
    if not isinstance(report, Mapping):
        return [f"step {step} wrote no pytest report (exit {code}): its tests were not judged"]
    problems: list[str] = []
    status = report.get("exit_status")
    if status != code:
        problems.append(f"step {step}: the pytest report says exit status {status}, the process "
                        f"ended with {code}")  # fmt: skip
    outcomes = report.get("outcomes")
    passed = outcomes.get("passed", 0) if isinstance(outcomes, Mapping) else 0
    if not isinstance(passed, int) or passed < floor:
        problems.append(f"step {step} passed {passed} tests, fewer than {floor}: the suite did "
                        "not run through")  # fmt: skip
    return problems


def _report_findings(observed: Observed) -> list[str]:
    findings: list[str] = []
    for leg in LEGS:
        step = f"pytest-{leg}"
        code = observed.step_exits.get(step)
        if code is not None:  # a step that did not run is a finding of its own
            report = observed.reports.get(leg)
            findings += report_problems(step, code, report, floor=LEG_FLOORS[leg])
    return findings


def _mypy_findings(observed: Observed) -> list[str]:
    findings = [
        f"new mypy error {e.file}:{e.line} [{e.code}] {e.message}"
        for e in sorted(observed.mypy_errors)
    ]
    if observed.step_exits.get("mypy") == 1 and not observed.mypy_errors:
        findings.append("step mypy failed with exit 1 without error diagnostics")
    return findings


def _pytest_findings(observed: Observed) -> list[str]:
    findings = [
        f"new pytest {kind} in leg {leg}: {node}" for node, kind, leg in sorted(observed.failures)
    ]
    for leg in LEGS:
        has_failure = any(found_leg == leg for _node, _kind, found_leg in observed.failures)
        if observed.step_exits.get(f"pytest-{leg}") == 1 and not has_failure:
            findings.append(f"step pytest-{leg} failed with exit 1 without failure diagnostics")
        report = observed.reports.get(leg)
        outcomes = report.get("outcomes") if isinstance(report, Mapping) else None
        if not isinstance(outcomes, Mapping):
            continue
        for kind in ("failed", "error", "collect"):
            count = outcomes.get(kind, 0)
            if type(count) is not int or count < 0:
                findings.append(f"pytest-{leg}: invalid {kind} outcome count {count!r}")
            elif count and not any(k == kind and side == leg for _n, k, side in observed.failures):
                findings.append(
                    f"pytest-{leg} reports {count} {kind} outcomes without failure diagnostics"
                )
    return findings


def _approval_findings(
    leg: str, reason: str, count: int, ids: Sequence[str], allowed: Mapping[str, frozenset[str]]
) -> list[str]:
    """Why ``count`` skips with ``reason`` (of the tests ``ids``) are not approved by
    ``allowed``: an unlisted reason, skips that do not each name one distinct test, or a test the
    reason does not list."""
    tests = allowed.get(reason)
    if tests is None:
        return [f"skip {reason!r} in leg {leg}: {count} unapproved skips"]
    findings: list[str] = []
    if len(ids) != count or len(set(ids)) != count:
        findings.append(f"skip {reason!r} in leg {leg}: {count} skips name {len(set(ids))} "
                        "distinct tests")  # fmt: skip
    stray = sorted(set(ids) - tests)
    if stray:
        findings.append(f"skip {reason!r} in leg {leg}: not approved for {', '.join(stray)}")
    return findings


def _skip_findings(
    observed: Observed, allowed: Mapping[str, frozenset[str]] = ALLOWED_NONWINDOWS_SKIPS
) -> list[str]:
    """No unreviewed skip is accepted: a skip passes only when ``allowed`` lists its exact reason
    and every test it skipped (the Docker gate: ``ALLOWED_NONWINDOWS_SKIPS``; a router run:
    ``ROUTER_ALLOWED_SKIPS``, none)."""
    findings: list[str] = []
    for leg in observed.reported_legs():
        counts = observed.skips.get(leg, Counter())
        named = observed.skip_ids.get(leg, {})
        accounted = 0
        for reason, count in sorted(counts.items()):
            if type(count) is not int or count < 0:
                findings.append(f"skip {reason!r} in leg {leg}: invalid count {count!r}")
                continue
            accounted += count
            if count:
                findings += _approval_findings(leg, reason, count, named.get(reason, []), allowed)
        report = observed.reports[leg]
        outcomes = report.get("outcomes") if isinstance(report, Mapping) else None
        if isinstance(outcomes, Mapping):
            skipped = outcomes.get("skipped", 0)
            if type(skipped) is not int or skipped < 0:
                findings.append(f"pytest-{leg}: invalid skipped outcome count {skipped!r}")
            elif skipped > accounted:
                findings.append(
                    f"pytest-{leg}: {skipped - accounted} skipped outcomes have no reason"
                )
            if outcomes.get("xfailed", 0):
                findings.append(f"pytest-{leg}: expected-failure skips have no approved reason")
    return findings


def compare(observed: Observed) -> tuple[list[str], list[str]]:
    """Strict RED findings and the stable notes field; no exceptions are loaded or matched."""
    return [
        *_step_findings(observed),
        *_report_findings(observed),
        *_mypy_findings(observed),
        *_pytest_findings(observed),
        *_skip_findings(observed),
    ], []


def router_expected_steps(legs: Sequence[str]) -> list[tuple[str, frozenset[int]]]:
    """Every step a router run of ``legs`` must report (named as ``observe`` names them for the
    one ``router`` result) and the exit codes it may end with: the run's setup, then each leg's
    own setup (its fresh tree, the install) and the leg."""
    steps = [(f"router:{s}" if s in SETUP_STEPS else s, EXIT_ZERO) for s in ROUTER_SETUP]
    for leg in legs:
        steps += [(f"{s}-{leg}", EXIT_ZERO) for s in PART_SETUP]
        steps.append((f"pytest-{leg}", PYTEST_OK))
    return steps


def router_leg_findings(
    steps: Mapping[str, Mapping[str, Any]], floors: Mapping[str, int]
) -> list[str]:
    """The strict findings of a router run of the legs of ``floors`` (in its order), by the gate's
    own rules: a missing or failed step, a report that does not prove its tests ran (fewer passed
    than the leg's floor), every failure, error and collection error, and every skip
    (``ROUTER_ALLOWED_SKIPS`` is empty: the router-only tests must run here)."""
    legs = tuple(floors)
    observed = observe({"router": {"steps": steps}})
    findings = _step_findings(observed, router_expected_steps(legs))
    for leg in legs:
        code = observed.step_exits.get(f"pytest-{leg}")
        if code is not None:
            findings += report_problems(
                f"pytest-{leg}", code, observed.reports.get(leg), floor=floors[leg]
            )
    skips = _skip_findings(observed, ROUTER_ALLOWED_SKIPS)
    return [*findings, *_pytest_findings(observed), *skips]


def failure_evidence(observed: Observed) -> list[dict[str, Any]]:
    """Each failure of the run with its fingerprint and the normalised lines behind it."""
    return [
        {
            "id": node,
            "kind": kind,
            "leg": leg,
            "fingerprint": observed.fingerprints.get((node, kind, leg), ""),
            "lines": observed.failure_lines.get((node, kind, leg), []),
        }
        for node, kind, leg in sorted(observed.failures)
    ]


def observed_results(observed: Observed, about: Mapping[str, str]) -> dict[str, Any]:
    """Actual observations only: diagnostic data never grants permission to ignore a finding."""
    return {
        **about,
        "schema": "linux-gate-observed-v1",
        "pytest": failure_evidence(observed),
        "mypy": [
            {"file": error.file, "line": error.line, "code": error.code, "message": error.message}
            for error in sorted(observed.mypy_errors)
        ],
        "skips": {
            leg: dict(sorted(counts.items())) for leg, counts in sorted(observed.skips.items())
        },
        "skip_ids": {
            leg: dict(sorted(named.items())) for leg, named in sorted(observed.skip_ids.items())
        },
        "step_exits": dict(sorted(observed.step_exits.items())),
    }


def _observe_leg(observed: Observed, leg: str, report: object) -> None:
    """Fold one leg's pytest report (None when the leg wrote none) into ``observed``."""
    if not isinstance(report, Mapping):
        observed.reports[leg] = None
        return
    observed.reports[leg] = report
    fingerprints: dict[tuple[str, str, str], list[str]] = {}
    for failure in report.get("failures", []):
        key = (str(failure["id"]), str(failure["kind"]), leg)
        observed.failures.add(key)
        fingerprints.setdefault(key, []).append(str(failure.get("fingerprint", "")))
        observed.failure_lines.setdefault(key, []).extend(failure.get("lines", []))
    for key, found in fingerprints.items():
        observed.fingerprints[key] = combined_fingerprint(found)
    observed.skips[leg] = Counter(report.get("skips", {}))
    named = report.get("skip_ids", {})
    observed.skip_ids[leg] = {
        str(reason): [str(node) for node in ids]
        for reason, ids in (named.items() if isinstance(named, Mapping) else ())
        if isinstance(ids, list)
    }


def observe(results: Mapping[str, Mapping[str, Any]]) -> Observed:
    """Fold the result documents of the tools container and the two leg containers together."""
    observed = Observed()
    for container, result in results.items():
        for step, outcome in result.get("steps", {}).items():
            name = f"{container}:{step}" if step in SETUP_STEPS else step
            observed.step_exits[name] = int(outcome.get("exit", -1))
            observed.step_tails[name] = str(outcome.get("tail", ""))
            if step == "mypy":
                observed.mypy_errors = [MypyError(**error) for error in outcome.get("errors", [])]
            if step.startswith("pytest-"):
                _observe_leg(observed, step.removeprefix("pytest-"), outcome.get("report"))
    return observed


# =================================================================================================
# The pytest plugin (loaded with -p scripts.linux_gate inside the container)
# =================================================================================================


class PytestRecorder:
    """Every outcome of one pytest session, by node id, as a JSON-ready document. Each failure
    carries its fingerprint and the normalised lines behind it (``failure_lines``); each skip
    reason the node ids it skipped (``skip_ids``: the allowset approves exact tests only)."""

    def __init__(self) -> None:
        """Start empty."""
        self.outcomes: Counter[str] = Counter()
        self.failures: list[dict[str, Any]] = []
        self.skips: Counter[str] = Counter()
        self.skip_ids: dict[str, list[str]] = {}

    def _skip(self, report: object) -> None:
        self.outcomes["skipped"] += 1
        reason = skip_reason(getattr(report, "longrepr", ""))
        self.skips[reason] += 1
        self.skip_ids.setdefault(reason, []).append(str(getattr(report, "nodeid", "")))

    def _failure(self, report: object, kind: str) -> None:
        lines = failure_lines(str(getattr(report, "longreprtext", "") or ""))
        self.failures.append(
            {
                "id": str(getattr(report, "nodeid", "")),
                "kind": kind,
                "fingerprint": fingerprint_of(lines),
                "lines": [line[:FAILURE_LINE_CHARS] for line in lines[:FAILURE_LINES_KEPT]],
            }
        )

    def collect_report(self, report: object) -> None:
        """A collector's report: a failure is a collection error, a skip skips a whole module."""
        outcome = str(getattr(report, "outcome", ""))
        if outcome == "failed":
            self.outcomes["collect"] += 1
            self._failure(report, "collect")
        elif outcome == "skipped":
            self._skip(report)

    def test_report(self, report: object) -> None:
        """One phase (setup, call, teardown) of one test."""
        when = str(getattr(report, "when", ""))
        outcome = str(getattr(report, "outcome", ""))
        expected_failure = hasattr(report, "wasxfail")
        if outcome == "passed" and when == "call":
            self.outcomes["xpassed" if expected_failure else "passed"] += 1
        elif outcome == "failed":
            kind = "failed" if when == "call" else "error"
            self.outcomes[kind] += 1
            self._failure(report, kind)
        elif outcome == "skipped" and expected_failure:
            self.outcomes["xfailed"] += 1
        elif outcome == "skipped":
            self._skip(report)

    def document(self, exit_status: int, deselected: int) -> dict[str, Any]:
        """The report written at the end of the session."""
        return {
            "exit_status": exit_status,
            "outcomes": dict(sorted(self.outcomes.items())),
            "deselected": deselected,
            "failures": self.failures,
            "skips": dict(sorted(self.skips.items())),
            "skip_ids": {reason: sorted(ids) for reason, ids in sorted(self.skip_ids.items())},
        }


@dataclass
class _PluginState:
    path: Path | None = None
    recorder: PytestRecorder = field(default_factory=PytestRecorder)
    deselected: int = 0


_PLUGIN: Final = _PluginState()


class _Parser(Protocol):
    def addoption(self, *names: str, **attrs: object) -> None: ...


class _Config(Protocol):
    def getoption(self, name: str) -> object: ...


def pytest_addoption(parser: _Parser) -> None:
    """Register the report path option (pytest hook)."""
    parser.addoption(REPORT_OPTION, default=None, help="linux_gate: write the outcomes as JSON")


def pytest_configure(config: _Config) -> None:
    """Remember where the report goes; without the option the plugin records nothing."""
    path = config.getoption("linux_gate_report")
    _PLUGIN.path = Path(str(path)) if path else None


def pytest_collectreport(report: object) -> None:
    """Record a collection error or a skipped module (pytest hook)."""
    if _PLUGIN.path is not None:
        _PLUGIN.recorder.collect_report(report)


def pytest_runtest_logreport(report: object) -> None:
    """Record one test phase (pytest hook)."""
    if _PLUGIN.path is not None:
        _PLUGIN.recorder.test_report(report)


def pytest_deselected(items: Sequence[object]) -> None:
    """Count deselected tests (pytest hook)."""
    _PLUGIN.deselected += len(items)


def pytest_sessionfinish(session: object, exitstatus: int) -> None:
    """Write the report (pytest hook)."""
    del session
    if _PLUGIN.path is not None:
        document = _PLUGIN.recorder.document(int(exitstatus), _PLUGIN.deselected)
        _PLUGIN.path.write_text(json.dumps(document, indent=1) + "\n", encoding="utf-8")


# =================================================================================================
# Inside the container
# =================================================================================================


class _Stopwatch:
    """Durations and the start time from trader_domain.clock, the one module that reads the host
    clock (GLOSSARY 0.5). Imported from the read-only tree; runs only inside the container."""

    def __init__(self, source: Path) -> None:
        sys.path.insert(0, str(source / "src"))
        from trader_domain.clock import SystemClock  # noqa: PLC0415 - container only

        self._clock = SystemClock()
        self.started_utc = self._clock.now_utc().isoformat()

    def now_ns(self) -> int:
        """A monotonic reading."""
        return self._clock.monotonic_ns()

    def seconds_since(self, start_ns: int) -> float:
        """Seconds since ``start_ns``, rounded to 0.1 s."""
        return round((self._clock.monotonic_ns() - start_ns) / NS_PER_S, 1)


def snapshot(source: Path, target: Path) -> dict[str, int]:
    """Copy the tree into ``target``: pruned directories left out, files 0644, directories
    0755, modification times kept (the mypy cache depends on them). Secret directories are
    pruned before descent; the shared router name policy runs before file path access.
    Only regular public files are copied; refused names and nonregular files count as skipped."""
    files = skipped = 0
    directories: list[tuple[Path, os.stat_result]] = []
    for current, subdirectories, names in source.walk(top_down=True):
        subdirectories[:] = sorted(
            name
            for name in set(subdirectories) - PRUNED_DIRECTORIES
            if name.lower() not in SECRET_DIRS
        )
        destination = target / current.relative_to(source)
        destination.mkdir(mode=DIRECTORY_MODE, exist_ok=True)
        destination.chmod(DIRECTORY_MODE)
        for name in sorted(names):
            if snapshot_refusal("/".join((*current.relative_to(source).parts, name))) is not None:
                skipped += 1
                continue
            path = current / name
            status = path.lstat()
            if not stat.S_ISREG(status.st_mode):
                skipped += 1
                continue
            copy = destination / name
            copy.write_bytes(path.read_bytes())
            copy.chmod(FILE_MODE)
            os.utime(copy, ns=(status.st_atime_ns, status.st_mtime_ns))
            files += 1
        directories.append((destination, current.stat()))
    for directory, status in reversed(directories):
        os.utime(directory, ns=(status.st_atime_ns, status.st_mtime_ns))
    return {"files": files, "directories": len(directories), "skipped": skipped}


def _tail(text: str) -> str:
    return "\n".join(text.splitlines()[-TAIL_LINES:])


def _run_captured(
    command: Sequence[str], environment: Mapping[str, str], cwd: str = WORK
) -> tuple[int, str]:
    done = subprocess.run(
        list(command),
        cwd=cwd,
        env=dict(environment),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    output = done.stdout + done.stderr
    print(output, end="" if output.endswith("\n") or not output else "\n", flush=True)
    return done.returncode, output


class _InnerRun:
    """The steps of one container and its result document."""

    def __init__(self, paths: InnerPaths = CONTAINER_PATHS) -> None:
        self.paths = paths
        self.source = paths.source
        self.watch = _Stopwatch(paths.source)
        self.steps: dict[str, dict[str, Any]] = {}

    def environment(self, extra: Mapping[str, str]) -> dict[str, str]:
        """The environment of a child of this run."""
        return child_environment(extra, paths=self.paths)

    def step(self, name: str, command: Sequence[str], environment: Mapping[str, str]) -> int:
        print(f"===== {name}: {' '.join(command)}", flush=True)
        start = self.watch.now_ns()
        code, output = _run_captured(command, environment, self.paths.work)
        self.steps[name] = {"exit": code, "seconds": self.watch.seconds_since(start),
                            "tail": _tail(output)}  # fmt: skip
        if name == "mypy":
            self.steps[name]["errors"] = [
                {"file": e.file, "line": e.line, "code": e.code, "message": e.message}
                for e in parse_mypy(output)
            ]
        return code

    def prepare(self) -> bool:
        """Snapshot (the container; the router run unpacked its snapshot already) and offline
        editable install; False if either failed."""
        if self.paths.copy:
            print("===== snapshot", flush=True)
            start = self.watch.now_ns()
            try:
                counts = snapshot(self.source, Path(self.paths.work))
            except OSError as exc:
                self.steps["snapshot"] = {"exit": 1, "seconds": 0.0, "tail": str(exc)}
                return False
            self.steps["snapshot"] = {"exit": 0, "seconds": self.watch.seconds_since(start),
                                      "tail": json.dumps(counts), **counts}  # fmt: skip
        install = install_command(self.paths)
        return self.step("install", install, self.environment(TOOLS_ENVIRONMENT)) == 0

    def tools(self, names: Sequence[str]) -> None:
        """The tool steps, serialised across containers by a flock on the shared cache."""
        import fcntl  # noqa: PLC0415 - Linux only, container only

        with Path(TOOLS_LOCK).open("a", encoding="utf-8") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            for name in names:
                self.step(name, TOOL_COMMANDS[name], self.environment(TOOLS_ENVIRONMENT))

    def pytest(self, leg: str, extra: Sequence[str], step: str = "") -> None:
        """One pytest leg; the plugin's report goes into the result."""
        name = step or f"pytest-{leg}"
        report = Path(self.paths.scratch) / f"report-{name}.json"
        command = leg_command(
            str(report), extra, python=self.paths.python, scratch=self.paths.scratch
        )
        print(f"===== {name}: {' '.join(command)}", flush=True)
        start = self.watch.now_ns()
        done = subprocess.run(
            command, cwd=self.paths.work, env=self.environment(LEG_ENVIRONMENTS[leg]), check=False
        )
        loaded = json.loads(report.read_text(encoding="utf-8")) if report.is_file() else None
        self.steps[name] = {"exit": done.returncode, "seconds": self.watch.seconds_since(start),
                            "tail": "" if loaded else "no report was written",
                            "report": loaded}  # fmt: skip

    def finish(self) -> int:
        """Print the result document as the last line; the exit code of the container.

        The line break first: a child that ended in the middle of a line (pytest's progress dots,
        then ``os._exit``) would otherwise glue the result to its output, and the host would find
        no result line at all (review finding RV-L1-03)."""
        import resource  # noqa: PLC0415 - Linux only, container only

        usage = resource.getrusage(resource.RUSAGE_CHILDREN)
        result = {
            "started_utc": self.watch.started_utc,
            "machine": os.uname().machine,
            "python": sys.version.split()[0],
            "max_rss_kib": usage.ru_maxrss,
            "steps": self.steps,
        }
        print("\n" + RESULT_MARKER + json.dumps(result), flush=True)
        failed = any(step.get("exit") not in {0, None} for step in self.steps.values())
        return EXIT_RED if failed else EXIT_GREEN


def inner_main(args: argparse.Namespace) -> int:
    """The container side of every subcommand, and the inner run of one part of a router job."""
    router = args.router_run is not None
    if router != (args.venv is not None):
        raise UsageError("inner: --router-run and --venv go together")
    if router and args.mode not in {"pytest", "arm64"}:
        raise UsageError(f"inner: mode {args.mode} does not run on the router")
    if router:
        part = args.leg if args.mode == "pytest" else SPOT_PART
        paths = router_paths(args.router_run, args.venv, part)
        validate_router_pytest_args(args.rest)
    else:
        paths = CONTAINER_PATHS
    run = _InnerRun(paths)
    if not run.prepare():
        return run.finish()
    if args.mode == "tools":
        run.tools(args.only or TOOL_STEPS)
    elif args.mode == "pytest":
        run.pytest(args.leg, args.rest)
    elif args.mode == "arm64":
        environment = run.environment(TOOLS_ENVIRONMENT)
        run.step("pip-check", (paths.python, "-m", "pip", "check"), environment)
        vp08 = (paths.python, "-I", "scripts/vp08_import_check.py")
        run.step("vp08-runtime", vp08, environment)
        run.step("vp08-dev", (*vp08, "--dev"), environment)
        run.step("ruff-src", ("ruff", "check", "--no-cache", "src"), environment)
        run.pytest("B", list(ARM64_SPOT_TESTS), step=SPOT_STEP)
    elif args.mode == "run":
        start = run.watch.now_ns()
        done = subprocess.run(
            args.rest, cwd=paths.work, env=run.environment(TOOLS_ENVIRONMENT), check=False
        )
        run.steps["run"] = {"exit": done.returncode, "seconds": run.watch.seconds_since(start),
                            "tail": ""}  # fmt: skip
    return run.finish()


# =================================================================================================
# The host side
# =================================================================================================


def _docker(
    args: Sequence[str], timeout_s: float = QUICK_TIMEOUT_S
) -> subprocess.CompletedProcess[str]:
    try:
        return subprocess.run(
            list(args),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
            timeout=timeout_s,
        )
    except FileNotFoundError as exc:
        raise InfraError("docker is not on PATH (Docker Desktop must be running)") from exc
    except subprocess.TimeoutExpired as exc:
        raise InfraError(f"docker {' '.join(args[1:3])} did not answer in {timeout_s} s") from exc


def _image_exists(reference: str) -> bool:
    return _docker(["docker", "image", "inspect", "--format", "{{.Id}}", reference]).returncode == 0


def _image_id(reference: str) -> str:
    done = _docker(["docker", "image", "inspect", "--format", "{{.Id}}", reference])
    return done.stdout.strip() if done.returncode == 0 else ""


def runner_tag(arch: str, root: Path = ROOT) -> tuple[str, str]:
    """The tag and the key of the runner image the tree asks for."""
    locks = [(root / name).read_bytes() for name in IMAGE_LOCKS]
    key = image_key((root / DOCKERFILE.relative_to(ROOT)).read_bytes(), locks, BASE_DIGESTS[arch])
    return image_tag(arch, key), key


def ensure_image(arch: str, *, rebuild: bool = False) -> str:
    """Build the runner image of ``arch`` (amd64 only) unless it exists already; return its tag."""
    tag, key = runner_tag(native_arch(arch))
    if not rebuild and _image_exists(tag):
        return tag
    log = LOG_ROOT / "image" / f"{arch}-{key}.log"
    log.parent.mkdir(parents=True, exist_ok=True)
    print(f"building {tag} (log {shown(log)})", flush=True)
    with tempfile.TemporaryDirectory(prefix="linux-runner-") as tmp:
        context = Path(tmp)
        shutil.copyfile(DOCKERFILE, context / "Dockerfile")
        for name in IMAGE_LOCKS:
            shutil.copyfile(ROOT / name, context / name)
        with log.open("wb") as handle:
            try:
                done = subprocess.run(
                    build_args(arch, tag, key, context),
                    stdout=handle,
                    stderr=subprocess.STDOUT,
                    check=False,
                    timeout=BUILD_TIMEOUT_S,
                )
            except subprocess.TimeoutExpired as exc:
                message = f"the build of {tag} took longer than {BUILD_TIMEOUT_S} s"
                raise InfraError(message) from exc
    if done.returncode != 0:
        raise InfraError(f"the build of {tag} failed (exit {done.returncode}); see {log}")
    print(f"built {tag} {_image_id(tag)}", flush=True)
    return tag


def _slot_name(index: int) -> str:
    return f"{SLOT_PREFIX}{index}"


def _remove_if_stale(name: str, seen: dict[str, str]) -> None:
    """A slot container that was created but never started (or exited and was not removed) on
    two polls in a row is left over from a killed run: remove it."""
    done = _docker(["docker", "inspect", "--format", "{{.State.Status}} {{.Id}}", name])
    status, _, ident = done.stdout.strip().partition(" ")
    if done.returncode != 0 or status not in {"created", "exited", "dead"}:
        seen.pop(name, None)
        return
    if seen.get(name) == ident:
        _docker(["docker", "rm", "--force", name])
        seen.pop(name, None)
    else:
        seen[name] = ident


@dataclass(frozen=True, slots=True)
class _ContainerLease:
    name: str
    container_id: str


@overload
def acquire_slot(spec: ContainerSpec, *, retained: Literal[False] = False) -> str: ...


@overload
def acquire_slot(spec: ContainerSpec, *, retained: Literal[True]) -> _ContainerLease: ...


def acquire_slot(spec: ContainerSpec, *, retained: bool = False) -> str | _ContainerLease:
    """Acquire the original slot; production keeps its actual created instance until cleanup."""
    seen: dict[str, str] = {}
    deadline = _container_now() + SLOT_WAIT_S
    announced = False
    pause = threading.Event()
    while True:
        for index in range(SLOT_COUNT):
            name = _slot_name(index)
            done = _container_call(create_args(spec, name, auto_remove=not retained), deadline)
            if done.returncode == 0:
                ident = done.stdout.strip()
                if re.fullmatch(r"[0-9a-f]{64}", ident) is None:
                    raise InfraError("docker create returned no actual container ID; custody held")
                return _ContainerLease(name, ident) if retained else name
            if "already in use" not in done.stderr:
                raise InfraError(f"docker create failed: {done.stderr.strip()}")
            if not retained:
                _remove_if_stale(name, seen)
        remaining = deadline - _container_now()
        if remaining <= 0:
            raise InfraError(f"no free slot of {SLOT_COUNT} after {SLOT_WAIT_S} s")
        if not announced:
            print("all slots are busy (other gates are running); waiting", flush=True)
            announced = True
        pause.wait(min(SLOT_POLL_S, remaining))


@dataclass
class ContainerOutcome:
    """How one container ended and what it printed; old constructor fields stay intact."""

    name: str
    exit_code: int
    log: Path
    result: dict[str, Any] | None
    timed_out: bool = False
    container_id: str | None = None
    retired: bool | None = None


@dataclass(slots=True)
class _ContainerCapture:
    lease: _ContainerLease
    log: Path
    processing_deadline: float
    cleanup_deadline: float
    process: subprocess.Popen[bytes] | None = None
    timer: threading.Timer | None = None
    handle: IO[bytes] | None = None
    exit_code: int | None = None
    result: dict[str, Any] | None = None
    result_complete: bool = False
    result_span: tuple[int, int] | None = None
    spool_size: int | None = None
    timed_out: bool = False
    retired: bool = False
    client_forced: bool = False
    output_complete: bool = False
    output_failure: BaseException | None = None
    original: BaseException | None = None
    failures: list[BaseException] = field(default_factory=list)
    stop_failures: list[BaseException] = field(default_factory=list)
    physical: list[dict[str, Any]] = field(default_factory=list)


class ContainerOwnershipError(InfraError):
    """Retain the actual instance, completed output and unresolved local/physical custody."""

    def __init__(self, capture: _ContainerCapture) -> None:
        self.capture = capture
        kinds = "; ".join(
            f"{type(error).__name__}: {str(error)[:384]}" for error in capture.failures
        )
        original = "" if capture.original is None else type(capture.original).__name__
        super().__init__(
            f"container {capture.lease.container_id} ownership/capture unproven "
            f"(client={None if capture.process is None else capture.process.pid}; "
            f"original={original}; cleanup={kinds}; log={capture.log})"
        )


def _container_now() -> float:
    # Tool process-control clock; never a product import or a market-fact timestamp.
    return time.monotonic()  # noqa: TID251 -- Same host clock used by threading.Timer.


def _container_remaining(deadline: float) -> float:
    remaining = deadline - _container_now()
    if remaining <= 0:
        raise InfraError("original container operation deadline expired; custody held")
    return remaining


def _container_call(args: Sequence[str], deadline: float) -> subprocess.CompletedProcess[str]:
    return _docker(args, timeout_s=min(QUICK_TIMEOUT_S, _container_remaining(deadline)))


def _container_observe(
    capture: _ContainerCapture, args: Sequence[str]
) -> subprocess.CompletedProcess[str]:
    row: dict[str, Any] = {"operation": args[1], "id": capture.lease.container_id}
    try:
        done = _container_call(args, capture.cleanup_deadline)
    except BaseException as error:  # Preserve the actual bounded operation failure.
        row.update(failure=type(error).__name__, detail=str(error)[:1024])
        capture.physical.append(row)
        raise
    row.update(exit=done.returncode, stdout=done.stdout[:1024], stderr=done.stderr[:1024])
    capture.physical.append(row)
    return done


def _container_note(handle: IO[bytes], capture: _ContainerCapture, stage: str) -> None:
    row = {
        "stage": stage,
        "name": capture.lease.name,
        "id": capture.lease.container_id,
        "processing_deadline": capture.processing_deadline,
        "cleanup_deadline": capture.cleanup_deadline,
        "client_pid": None if capture.process is None else capture.process.pid,
        "client_exit": capture.exit_code,
        "timed_out": capture.timed_out,
        "retired": capture.retired,
        "output_complete": capture.output_complete,
        "result_complete": capture.result_complete,
        "result_span": capture.result_span,
        "spool_size": capture.spool_size,
        "client_forced": capture.client_forced,
        "physical": capture.physical,
        "errors": [
            {"kind": type(error).__name__, "detail": str(error)[:384]} for error in capture.failures
        ],
        "stop_errors": [
            {"kind": type(error).__name__, "detail": str(error)[:384]}
            for error in capture.stop_failures
        ],
    }
    handle.write(b"LINUX-GATE-CONTAINER " + json.dumps(row, sort_keys=True).encode("ascii") + b"\n")
    handle.flush()


def _container_reap_client(capture: _ContainerCapture) -> bool:
    process = capture.process
    if process is None:
        return True
    try:
        if process.poll() is None:
            process.wait(
                timeout=min(QUICK_TIMEOUT_S, _container_remaining(capture.cleanup_deadline))
            )
    except BaseException as error:  # noqa: BLE001 -- Retain actual cleanup interruption.
        capture.failures.append(error)
        try:
            if process.poll() is None:
                capture.client_forced = True
                process.kill()  # This exact owned local client, never a discovered PID/name.
            process.wait(
                timeout=min(QUICK_TIMEOUT_S, max(0.0, capture.cleanup_deadline - _container_now()))
            )
        except BaseException as failure:  # noqa: BLE001 -- Keep kill/reap debt with the first cause.
            capture.failures.append(failure)
    try:
        capture.exit_code = process.poll()
    except BaseException as error:  # noqa: BLE001 -- An unreadable client is not retirement proof.
        capture.failures.append(error)
        return False
    return capture.exit_code is not None


def _container_join_timer(capture: _ContainerCapture) -> bool:
    timer = capture.timer
    if timer is None:
        return True
    try:
        timer.cancel()
        if timer.is_alive():
            timer.join(timeout=min(QUICK_TIMEOUT_S, _container_remaining(capture.cleanup_deadline)))
        if timer.is_alive():
            capture.failures.append(InfraError("original container timer is not retired"))
            return False
    except BaseException as error:  # noqa: BLE001 -- Keep the same timer and interruption debt.
        capture.failures.append(error)
        return False
    return True


def _container_terminal_id(capture: _ContainerCapture, *, release: bool = True) -> None:
    ident = capture.lease.container_id
    command = ["docker", "inspect", "--format", "{{.Id}} {{.State.Running}} {{.State.Pid}}", ident]
    state = _container_observe(capture, command)
    if state.returncode:
        raise InfraError(f"owned container inspect exit {state.returncode}: {state.stderr[:512]}")
    try:
        actual_id, running, pid = state.stdout.strip().split()
    except ValueError as error:
        raise InfraError("actual retained container terminal identity is unproven") from error
    if (
        actual_id != ident
        or running not in {"true", "false"}
        or not pid.isdigit()
        or (running == "false" and pid != "0")
        or (running == "true" and int(pid) <= 0)
    ):
        raise InfraError("actual retained container terminal identity is unproven")
    if running == "true":
        stopped = _container_observe(capture, ["docker", "kill", ident])
        if stopped.returncode:
            raise InfraError(
                f"owned container stop exit {stopped.returncode}: {stopped.stderr[:512]}"
            )
        ended = _container_observe(capture, ["docker", "wait", ident])
        if ended.returncode or not ended.stdout.strip().isdigit():
            raise InfraError(
                f"owned container wait exit {ended.returncode}: "
                f"{ended.stdout[:128]} {ended.stderr[:512]}"
            )
        state = _container_observe(capture, command)
        if state.returncode or state.stdout.strip().split() != [ident, "false", "0"]:
            raise InfraError("owned container is not physically terminal")
        capture.output_complete = False
        raise InfraError("client ended before its container; stopped owned ID, output custody held")
    if not release:
        return  # Quiesce only; incomplete local/output custody keeps this slot reserved.
    removed = _container_observe(capture, ["docker", "rm", "--volumes", ident])
    if removed.returncode or removed.stdout.strip() != ident:
        raise InfraError(
            f"owned container/anonymous-volume removal exit {removed.returncode}: "
            f"{removed.stdout[:128]} {removed.stderr[:512]}"
        )
    gone = _container_observe(
        capture,
        ["docker", "ps", "-a", "--no-trunc", "--filter", f"id={ident}", "--format", "{{.ID}}"],
    )
    if gone.returncode or gone.stdout.strip():
        raise InfraError(
            f"owned container ID query exit {gone.returncode}: "
            f"{gone.stdout[:128]} {gone.stderr[:512]}"
        )
    capture.retired = True


def _kill(name: str) -> None:
    _docker(["docker", "kill", name])


def _echo_output(chunk: bytes) -> bool:
    """A disconnected observer must not interrupt the original job or its saved log."""
    try:
        sys.stdout.buffer.write(chunk)
        sys.stdout.buffer.flush()
    except BrokenPipeError:
        return False
    return True


def _copy_stream(stream: IO[bytes] | None, handle: IO[bytes], *, echo: bool) -> None:
    """Copy a child's output line by line into ``handle`` (and to the terminal if ``echo``)."""
    if stream is None:
        return
    for chunk in iter(stream.readline, b""):
        handle.write(chunk)
        if echo:
            echo = _echo_output(chunk)


def _container_execute(
    capture: _ContainerCapture, handle: IO[bytes], stop_container: Callable[[], None]
) -> None:
    def on_timeout() -> None:
        capture.timed_out = True
        stop_container()

    capture.process = subprocess.Popen(
        ["docker", "start", "--attach", capture.lease.container_id],
        stdout=handle,
        stderr=subprocess.STDOUT,
    )
    capture.timer = threading.Timer(
        max(0.0, capture.processing_deadline - _container_now()), on_timeout
    )
    capture.timer.start()
    try:
        capture.exit_code = capture.process.wait(
            timeout=max(0.0, capture.processing_deadline - _container_now())
        )
        if _container_now() >= capture.processing_deadline:
            capture.timed_out = True
            stop_container()
    except subprocess.TimeoutExpired:
        capture.timed_out = True
        stop_container()


def _container_cancel_timer(capture: _ContainerCapture) -> None:
    if capture.timer is None:
        return
    try:
        capture.timer.cancel()
    except BaseException as error:  # noqa: BLE001 -- Continue the same cleanup after interruption.
        capture.failures.append(error)


def _container_finish(capture: _ContainerCapture, handle: IO[bytes] | None) -> None:
    _container_cancel_timer(capture)
    client_reaped = _container_reap_client(capture)
    timer_retired = _container_join_timer(capture)
    if handle is not None:
        try:
            if client_reaped:
                _container_note(handle, capture, "client_retired")
        except BaseException as error:  # noqa: BLE001 -- Completed DATA and publication debt coexist.
            capture.output_failure = error
            capture.failures.append(error)
        finally:
            try:
                handle.close()
            except BaseException as error:  # noqa: BLE001 -- Failed spool close keeps custody held.
                capture.output_failure = error
                capture.failures.append(error)
            if handle.closed:
                capture.handle = None
    capture.output_complete = (
        client_reaped
        and capture.handle is None
        and not capture.client_forced
        and capture.output_failure is None
    )
    capture_complete = capture.output_complete or capture.process is None
    if timer_retired:
        try:
            _container_terminal_id(
                capture,
                release=client_reaped and capture.handle is None and capture_complete,
            )
        except BaseException as error:  # noqa: BLE001 -- Retain actual physical cleanup debt.
            capture.failures.append(error)
    if client_reaped and capture.handle is None:
        try:
            with capture.log.open("ab") as retired_log:
                _container_note(retired_log, capture, "retired" if capture.retired else "held")
        except BaseException as error:  # noqa: BLE001 -- Metadata error remains visible after retirement.
            capture.failures.append(error)


def _container_cleanup(capture: _ContainerCapture, handle: IO[bytes] | None) -> None:
    try:
        _container_finish(capture, handle)
    except BaseException as error:  # noqa: BLE001 -- Original error and unexpected cleanup coexist.
        capture.failures.append(error)
        if handle is not None:
            try:
                handle.close()
            except BaseException as failure:  # noqa: BLE001 -- Keep actual close debt.
                capture.failures.append(failure)
            if handle.closed:
                capture.handle = None


def _container_result_span(
    stream: IO[bytes], capture: _ContainerCapture, size: int
) -> tuple[int, int] | None:
    """Locate the last printed result with fixed-size reads, without copying whole lines/logs."""
    marker = RESULT_MARKER.encode("ascii")
    prefix = b""
    line_start = 0
    position = 0
    span: tuple[int, int] | None = None
    while position < size:
        _container_remaining(capture.cleanup_deadline)
        block = stream.readline(min(65536, size - position))
        if not block:
            raise InfraError("closed container spool ended before its observed size")
        position += len(block)
        _container_remaining(capture.cleanup_deadline)
        if len(prefix) < len(marker):
            prefix += block[: len(marker) - len(prefix)]
        if block.endswith(b"\n") or position == size:
            if prefix == marker:
                span = (line_start + len(marker), position)
            line_start, prefix = position, b""
    return span


def _container_load_result(capture: _ContainerCapture) -> None:
    _container_remaining(capture.cleanup_deadline)
    with capture.log.open("rb") as output:
        before = os.fstat(output.fileno())
        if not stat.S_ISREG(before.st_mode):
            raise InfraError("container spool is not a closed regular file")
        capture.spool_size = before.st_size
        capture.result_span = _container_result_span(output, capture, before.st_size)
        if capture.result_span is None:
            return
        start, end = capture.result_span
        if not 0 <= start <= end <= before.st_size:
            raise InfraError("container result span exceeds its observed spool")
        output.seek(start)
        record = bytearray()
        while len(record) < end - start:
            _container_remaining(capture.cleanup_deadline)
            block = output.read(min(65536, end - start - len(record)))
            if not block:
                raise InfraError("container result span ended before its observed bound")
            record.extend(block)
            _container_remaining(capture.cleanup_deadline)
        after = os.fstat(output.fileno())
        if (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns) != (
            after.st_dev,
            after.st_ino,
            after.st_size,
            after.st_mtime_ns,
        ):
            raise InfraError("closed container spool changed during result capture")
    _container_remaining(capture.cleanup_deadline)
    loaded = json.loads(record)
    capture.result = loaded if isinstance(loaded, dict) else None
    capture.result_complete = isinstance(loaded, dict)
    _container_remaining(capture.cleanup_deadline)


def _container_read_result(capture: _ContainerCapture) -> None:
    """Post-retirement capture, with original H and the complete spool retained.

    The old arbitrary-dict ABI has no fixed JSON allocation bound. The measured
    last span alone is decoded after retirement; stdlib decode is not hard-preemptible.
    Its completed value is retained before the expired-H recheck.
    """
    if not capture.retired:
        return
    try:
        _container_load_result(capture)
    except BaseException as error:  # noqa: BLE001 -- Retired fact and capture debt coexist.
        capture.output_failure = error
        capture.failures.append(error)
        if not isinstance(error, Exception) and capture.original is None:
            capture.original = error


def _container_error_capture(error: BaseException) -> _ContainerCapture | None:
    """The retained resource handle from the SAME original exception, never supplied IDs."""
    if isinstance(error, ContainerOwnershipError):
        return error.capture
    captured = getattr(error, "_linux_gate_container_capture", None)
    return captured if isinstance(captured, _ContainerCapture) else None


def _container_echo_pointer(capture: _ContainerCapture) -> None:
    """Echo only the retained log pointer; observer failure cannot erase original cancellation."""
    try:
        _echo_output(f"container output retained at {capture.log}\n".encode())
    except BaseException as error:  # noqa: BLE001 -- Observer failure and actual completion coexist.
        capture.failures.append(error)
        if not isinstance(error, Exception) and capture.original is None:
            capture.original = error


def run_container(
    spec: ContainerSpec, log: Path, timeout_s: int, *, echo: bool = False
) -> ContainerOutcome:
    """One retained slot/ID, original log spool and fixed processing/cleanup horizons."""
    spec = _e18_docker_spec(spec, log)
    lease = acquire_slot(spec, retained=True)
    processing_deadline = _container_now() + timeout_s
    capture = _ContainerCapture(
        lease, log, processing_deadline, processing_deadline + QUICK_TIMEOUT_S
    )
    stop_lock = threading.Lock()
    stop_started = False

    def stop_container() -> None:
        nonlocal stop_started
        try:
            with stop_lock:
                if stop_started:
                    return
                stop_started = True
            done = _container_observe(capture, ["docker", "kill", lease.container_id])
            if done.returncode:
                capture.stop_failures.append(
                    InfraError(f"owned container stop exit {done.returncode}: {done.stderr[:512]}")
                )
        except BaseException as error:  # noqa: BLE001 -- Retain timer/interrupt stop failure.
            capture.stop_failures.append(error)

    handle: IO[bytes] | None = None
    try:
        handle = log.open("wb")
        capture.handle = handle
        _container_note(handle, capture, "created")
        _container_execute(capture, handle, stop_container)
    except BaseException as error:  # noqa: BLE001 -- Original cancellation survives physical cleanup.
        capture.original = error
        stop_container()
    finally:
        _container_cleanup(capture, handle)
    _container_read_result(capture)
    if echo:
        _container_echo_pointer(capture)
    if capture.original is not None:
        capture.original.__dict__["_linux_gate_container_capture"] = capture
        capture.original.add_note(
            f"owned container {lease.container_id}: retired={capture.retired}; "
            f"result_complete={capture.result_complete}; full output retained at {log}"
        )
        raise capture.original
    if capture.process is not None and not capture.result_complete and not capture.failures:
        capture.failures.append(
            InfraError("container result capture is incomplete; full spool retained")
        )
    if not capture.retired or capture.failures:
        raise ContainerOwnershipError(capture)
    if capture.exit_code is None:
        capture.failures.append(InfraError("actual Docker client exit is unproven"))
        raise ContainerOwnershipError(capture)
    return ContainerOutcome(
        lease.name,
        capture.exit_code,
        log,
        capture.result,
        timed_out=capture.timed_out,
        container_id=lease.container_id,
        retired=True,
    )


def _git_dirs(root: Path) -> tuple[Path, Path]:
    """The git directory holding HEAD and the common directory holding refs.

    In a linked worktree ``.git`` is a file ``gitdir: <path>``; that directory names the common
    one in ``commondir``. A ``.git`` file of any other form raises OSError (the caller reports
    "unknown")."""
    git = root / ".git"
    if not git.is_file():
        return git, git
    text = git.read_text(encoding="utf-8").strip()
    if not text.startswith("gitdir: "):
        raise OSError("a .git file without a gitdir line")
    gitdir = Path(text.removeprefix("gitdir: "))
    gitdir = gitdir if gitdir.is_absolute() else root / gitdir
    marker = gitdir / "commondir"
    if not marker.is_file():
        return gitdir, gitdir
    common = Path(marker.read_text(encoding="utf-8").strip())
    return gitdir, common if common.is_absolute() else gitdir / common


def git_head(root: Path = ROOT) -> str:
    """The commit of HEAD, read from .git without running git (a linked worktree included)."""
    try:
        gitdir, common = _git_dirs(root)
        head = (gitdir / "HEAD").read_text(encoding="utf-8").strip()
        if not head.startswith("ref: "):
            return head
        ref = head.removeprefix("ref: ")
        if (common / ref).is_file():
            return (common / ref).read_text(encoding="utf-8").strip()
        for line in (common / "packed-refs").read_text(encoding="utf-8").splitlines():
            sha, _, name = line.partition(" ")
            if name == ref:
                return sha
    except OSError:
        return "unknown"
    return "unknown"


def shown(path: Path) -> str:
    """``path`` relative to the project root when it lies inside it (for messages)."""
    return path.relative_to(ROOT).as_posix() if path.is_relative_to(ROOT) else str(path)


def _sha256_of(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else ""


def new_run_directory(label: str, root: Path | None = None) -> Path:
    """``<root>/<label>/run-NNNN`` (root: LOG_ROOT), the next free number (no clock is read)."""
    base = (root or LOG_ROOT) / label
    base.mkdir(parents=True, exist_ok=True)
    numbers = [int(m[1]) for p in base.iterdir() if (m := _RUN_RE.fullmatch(p.name))]
    number = max(numbers, default=0) + 1
    while True:
        candidate = base / f"run-{number:04d}"
        try:
            candidate.mkdir()
        except FileExistsError:
            number += 1
            continue
        return candidate


def _labels(label: str, step: str) -> tuple[tuple[str, str], ...]:
    return ((LABEL_KEY, "1"), (f"{LABEL_KEY}.label", label), (f"{LABEL_KEY}.step", step))


def tools_spec(tag: str, label: str, only: Sequence[str] = ()) -> ContainerSpec:
    """The tools container: the shared named cache volume at /work/.cache."""
    return ContainerSpec(
        image=tag,
        command=inner_command("tools", *(f"--only={name}" for name in only)),
        mounts=(source_mount(ROOT), Mount(target=WORK_CACHE, source=CACHE_VOLUME)),
        labels=_labels(label, "tools"),
    )


def uid_fixture_spec(spec: ContainerSpec, timeout_s: int) -> ContainerSpec:
    """Test-only native UID broker; original inner argv/env runs irrevocably as1000."""
    command = (
        ROUTER_PYTHON,
        "-I",
        f"{SOURCE_MOUNT}/{FIXTURE_SCRIPT}",
        f"--lifetime={timeout_s + FIXTURE_GRACE_S}",
        "--",
        *spec.command,
    )
    return replace(spec, command=command, user="0:0")


def leg_spec(tag: str, label: str, leg: str, extra: Sequence[str] = ()) -> ContainerSpec:
    """One leg: an anonymous ext4 volume for the basetemp and the leg's Hypothesis volume."""
    return uid_fixture_spec(
        ContainerSpec(
            image=tag,
            command=inner_command("pytest", f"--leg={leg}", rest=extra),
            mounts=(
                source_mount(ROOT),
                Mount(target=SCRATCH),
                Mount(target=HYPOTHESIS_DIRECTORY, source=f"{HYPOTHESIS_VOLUME_PREFIX}{leg}"),
            ),
            labels=_labels(label, f"pytest-{leg}"),
        ),
        PYTEST_TIMEOUT_S,
    )


def _run_parallel(
    jobs: Mapping[str, tuple[ContainerSpec, int]], run_dir: Path
) -> dict[str, ContainerOutcome | InfraError]:
    outcomes: dict[str, ContainerOutcome | InfraError] = {}

    def work(job: str, spec: ContainerSpec, timeout_s: int) -> None:
        try:
            outcomes[job] = run_container(spec, run_dir / f"{job}.log", timeout_s)
        except InfraError as exc:
            outcomes[job] = exc

    threads = [
        threading.Thread(target=work, args=(job, spec, timeout), name=job)
        for job, (spec, timeout) in jobs.items()
    ]
    for thread in threads:
        thread.start()
        print(f"started {thread.name}", flush=True)
    for thread in threads:
        thread.join()
    return outcomes


def _run_serial(
    jobs: Mapping[str, tuple[ContainerSpec, int]], run_dir: Path
) -> dict[str, ContainerOutcome | InfraError]:
    """Retain every original job/outcome, joining one complete job before the next."""
    outcomes: dict[str, ContainerOutcome | InfraError] = {}
    for job, spec_timeout in jobs.items():
        outcomes.update(_run_parallel({job: spec_timeout}, run_dir))
    return outcomes


def _infra_problems(outcomes: Mapping[str, ContainerOutcome | InfraError]) -> list[str]:
    problems: list[str] = []
    for job, outcome in sorted(outcomes.items()):
        if isinstance(outcome, InfraError):
            problems.append(f"{job}: {outcome}")
        elif outcome.timed_out:
            problems.append(f"{job}: timed out and was killed ({outcome.log})")
        elif outcome.result is None:
            problems.append(f"{job}: no result line (exit {outcome.exit_code}; {outcome.log})")
    return problems


def _counts(results: Mapping[str, Mapping[str, Any]]) -> dict[str, Any]:
    counts: dict[str, Any] = {}
    for result in results.values():
        for step, outcome in result.get("steps", {}).items():
            report = outcome.get("report")
            if isinstance(report, dict):
                counts[step] = report.get("outcomes", {})
    return counts


def _write_json(path: Path, document: Mapping[str, Any]) -> None:
    path.write_text(json.dumps(document, indent=1, sort_keys=False) + "\n", encoding="utf-8")


def skip_policy(allowed: Mapping[str, frozenset[str]]) -> dict[str, Any]:
    """The policy a summary records: strict, and each approved skip reason with its exact tests."""
    approved = {reason: sorted(tests) for reason, tests in sorted(allowed.items())}
    return {"mode": "strict", "allowed_nonwindows_skips": approved}


def gate_jobs(tag: str, label: str) -> dict[str, tuple[ContainerSpec, int]]:
    """The containers of a gate run with their timeouts, in tools/A/B order: the tools, then each
    leg on its selection of ``LEG_SELECTIONS`` (leg A: ``LEG_A_TESTS``; leg B: the full suite)."""
    jobs = {"tools": (tools_spec(tag, label), TOOLS_TIMEOUT_S)}
    jobs |= {
        f"pytest-{leg}": (leg_spec(tag, label, leg, LEG_SELECTIONS[leg]), PYTEST_TIMEOUT_S)
        for leg in LEGS
    }
    return jobs


def gate_main(label: str, *, serial: bool = False) -> int:
    """GATE(label): strict tools, the full suite in leg B and ``LEG_A_TESTS`` in leg A, with no
    known-failure exceptions."""
    tag = ensure_image("amd64")
    run_dir = new_run_directory(label)
    print(f"gate {label}: image {tag}, logs {shown(run_dir)}", flush=True)
    jobs = gate_jobs(tag, label)
    outcomes = (_run_serial if serial else _run_parallel)(jobs, run_dir)
    summary: dict[str, Any] = {
        "label": label,
        "run": run_dir.name,
        "head": git_head(),
        "image": {"tag": tag, "id": _image_id(tag)},
        "locks": {name: _sha256_of(ROOT / name) for name in IMAGE_LOCKS},
        "policy": skip_policy(ALLOWED_NONWINDOWS_SKIPS),
        "schedule": "serial" if serial else "parallel",
        "job_order": list(jobs),
        "selections": {leg: list(LEG_SELECTIONS[leg]) for leg in LEGS},  # []: the whole suite
        "floors": dict(LEG_FLOORS),
    }
    infra = _infra_problems(outcomes)
    results = {
        job: outcome.result
        for job, outcome in outcomes.items()
        if isinstance(outcome, ContainerOutcome) and outcome.result is not None
    }
    summary["containers"] = {
        job: {key: value for key, value in result.items() if key != "steps"}
        | {"durations": {s: o.get("seconds") for s, o in result.get("steps", {}).items()}}
        for job, result in results.items()
    }
    summary["counts"] = _counts(results)
    if infra:
        summary |= {"verdict": "INFRA", "findings": infra}
        _write_json(run_dir / "summary.json", summary)
        for problem in infra:
            print(f"  - {problem}")
        print(f"RED {label}: infrastructure failure, the gate could not judge the tree "
              f"({shown(run_dir)})")  # fmt: skip
        return EXIT_INFRA
    observed = observe(results)
    findings, notes = compare(observed)
    about = {"label": label, "run": run_dir.name, "head": summary["head"]}
    _write_json(run_dir / "observed-results.json", observed_results(observed, about))
    _write_json(run_dir / "failures.json", {**about, "failures": failure_evidence(observed)})
    verdict = "RED" if findings else "GREEN"
    summary |= {"verdict": verdict, "findings": findings, "notes": notes}
    _write_json(run_dir / "summary.json", summary)
    for note in notes:
        print(f"  note: {note}")
    for finding in findings:
        print(f"  - {finding}")
    legs = "; ".join(f"{step} {dict(counts)}" for step, counts in summary["counts"].items())
    where = shown(run_dir)
    if findings:
        print(f"RED {label}: {len(findings)} strict finding(s); {legs}; {where}")
        return EXIT_RED
    print(f"GREEN {label}: strict checks passed; {legs}; {where}")
    return EXIT_GREEN


def single_findings(steps: Mapping[str, Mapping[str, Any]]) -> list[str]:
    """The RED findings of a single container (arm64, one leg, the tools): a failed step, a
    pytest failure, a pytest step whose report does not prove its tests ran (``report_problems``,
    at least one passed test), and any skip in the arm64 spot check (every spot test must run on
    the router's architecture; review finding RV-L1-03)."""
    findings = [f"step {s} failed with exit {o.get('exit')}" for s, o in steps.items()
                if o.get("exit") != 0]  # fmt: skip
    for name, outcome in steps.items():
        if not name.startswith("pytest-"):
            continue
        report = outcome.get("report")
        findings += report_problems(name, int(outcome.get("exit", -1)), report, floor=1)
        if not isinstance(report, Mapping):
            continue
        findings += [f"{f['kind']}: {f['id']}" for f in report.get("failures", [])]
        if name == SPOT_STEP and report.get("skips"):
            findings.append(f"step {name} skipped tests {dict(report['skips'])}: every spot test "
                            "must run on arm64")  # fmt: skip
    return findings


def _single(job: str, spec: ContainerSpec, label: str, timeout_s: int) -> int:
    run_dir = new_run_directory(label)
    outcome = run_container(spec, run_dir / f"{job}.log", timeout_s, echo=True)
    problems = _infra_problems({job: outcome})
    if problems:
        print(f"RED {label}: {problems[0]}")
        return EXIT_INFRA
    result = outcome.result or {}
    findings = single_findings(result.get("steps", {}))
    verdict = "RED" if findings else "GREEN"
    document = {"label": label, "head": git_head(), "verdict": verdict, "findings": findings}
    _write_json(run_dir / "summary.json", {**document, **result})
    for finding in findings:
        print(f"  - {finding}")
    if findings:
        print(f"RED {label}: {job}: {len(findings)} finding(s)")
        return EXIT_RED
    print(f"GREEN {label}: {job}")
    return EXIT_GREEN


# =================================================================================================
# The router runner (user decision of 2026-10-29: target-hardware runs on the router, no emulation)
# =================================================================================================


DEPENDENCY_MODE: Final = "dependency-resolve"
DEPENDENCY_PLAN: Final = "dependency-resolve.json"
DEPENDENCY_TIMEOUT_S: Final = 660  # Existing AnyIO outer resolver budget, unchanged.
DEPENDENCY_OUTPUT_LIMIT: Final = 1048576
DEPENDENCY_PLAN_LIMIT: Final = 65536
DEPENDENCY_CONTAINER_TMP: Final = "/tmp"  # noqa: S108 -- Private scratch of this fresh Docker container, never a host path.
DEPENDENCY_INPUTS: Final = (
    "scripts/linux_gate.py",
    "scripts/lock.py",
    "pyproject.toml",
    "requirements.lock",
    "requirements-dev.lock",
    "deps/locks/core.lock",
    "deps/locks/dash.lock",
    "deps/locks/shim.lock",
    "deps/locks/harness.lock",
    "deps/locks/ctl.lock",
    "deps/locks/lab.lock",
)
DEPENDENCY_PLAN_FIELDS: Final = frozenset(
    ["arch", "cutoff", "format", "image", "inputs", "names", "source_head", "source_tree", "target"]
)
DEPENDENCY_QUALIFICATION: Final = "BUILD_DATA_ONLY"
DEPENDENCY_CPU_SOURCE: Final = "https://download.pytorch.org/whl/cpu/torch/"
_DEPENDENCY_RESOLVER_PROGRAM: Final = r'''
import base64, hashlib, json, os, platform, select, signal, stat
import subprocess, sys, time
LIMIT = 1048576
RESOLVE_SECONDS = 600.0
GRACE_SECONDS = 5.0
def require(ok, word):
    if not ok:
        raise ValueError(word)

INPUT_NAMES = ('scripts/linux_gate.py',
 'scripts/lock.py',
 'pyproject.toml',
 'requirements.lock',
 'requirements-dev.lock',
 'deps/locks/core.lock',
 'deps/locks/dash.lock',
 'deps/locks/shim.lock',
 'deps/locks/harness.lock',
 'deps/locks/ctl.lock',
 'deps/locks/lab.lock')
PLAN_FIELDS = {'arch',
 'cutoff',
 'format',
 'image',
 'inputs',
 'names',
 'source_head',
 'source_tree',
 'target'}

def process_members(pgid):
    """Finite stat-only census of this original process group; never read any environ/cmdline."""
    result = []
    with os.scandir("/proc") as entries:
        all_names = []
        for entry in entries:
            require(len(all_names) < 4096, "PROCESS_CENSUS_OVERFLOW_HOLD")
            all_names.append(entry.name)
    for name in all_names:
        if not name.isdecimal():
            continue
        try:
            with open("/proc/" + name + "/stat", encoding="ascii") as stream:
                raw = stream.read(4096)
        except FileNotFoundError:
            continue
        fields = raw[raw.rfind(")") + 2:].split()
        if len(fields) > 3 and fields[0] not in {"Z", "X"} and fields[2] == str(pgid):
            require(fields[3] == str(pgid), "OWN_SESSION_GROUP_JOIN_FAILED")
            result.append(int(name))
    return result

def drain_owned(process, pidfd, timeout, buffers):
    readers = {process.stdout.fileno(): "stdout", process.stderr.fileno(): "stderr"}
    end = time.monotonic() + timeout
    overflow = False
    terminal = False
    while time.monotonic() < end:
        watched = ([pidfd] if not terminal else []) + list(readers)
        if not watched:
            return not overflow, True
        ready, _, _ = select.select(watched, [], [], max(0.0, end-time.monotonic()))
        for fd in ready:
            if fd == pidfd:
                terminal = True
                continue
            raw = os.read(fd, 65536)
            if not raw:
                readers.pop(fd)
                continue
            key = readers[fd]
            room = max(0, LIMIT - len(buffers[key]))
            buffers[key].extend(raw[:room])
            if len(raw) > room:
                overflow = True
                buffers["overflow"] = True
        if overflow or (terminal and not readers):
            return not overflow, not readers
    return False, not readers

def retire_owned(process, pidfd, buffers, report):
    """Only this unreaped Popen session; no supplied PID and no stale/age ownership."""
    require(not report.get("retirement_attempted"), "OWN_RETIREMENT_ALREADY_ATTEMPTED")
    require(report.get("session_verified") is True and report.get("pid") == process.pid
            and report.get("pgid") == process.pid and pidfd is not None,
            "ORIGINAL_VERIFIED_SESSION_REQUIRED")
    report["retirement_attempted"] = True
    for sig in (signal.SIGTERM, signal.SIGKILL):
        require(process.returncode is None, "LEADER_REAPED_BEFORE_GROUP_RETIREMENT")
        if not process_members(process.pid):
            break
        try:
            os.killpg(process.pid, sig)
        except ProcessLookupError:
            pass
        end = time.monotonic() + GRACE_SECONDS
        while process_members(process.pid) and time.monotonic() < end:
            if pidfd is not None:
                drain_owned(process, pidfd, min(0.05, max(0.0, end-time.monotonic())), buffers)
            time.sleep(min(0.02, max(0.0, end-time.monotonic())))
    require(not process_members(process.pid), "OWN_GROUP_STILL_LIVE_HOLD")
    report["group_empty"] = True
    if pidfd is not None:
        ready, _, _ = select.select([pidfd], [], [], 0)
        require(bool(ready), "OWN_LEADER_NOT_TERMINAL_HOLD")
    report["exit"] = process.wait(timeout=0)
    report["reaped"] = True


def read_inputs(root, plan):
    require(set(plan['inputs']) == set(plan['names']), 'DEPENDENCY_INPUT_SET_CHANGED')
    result = {}
    for name in plan['names']:
        require(name in INPUT_NAMES, 'DEPENDENCY_INPUT_NAME_REFUSED')
        path = root + '/' + name
        descriptor = os.open(path, os.O_RDONLY | os.O_CLOEXEC | os.O_NOFOLLOW | os.O_NONBLOCK)
        try:
            before = os.fstat(descriptor)
            require(stat.S_ISREG(before.st_mode) and before.st_size <= LIMIT,
                    'DEPENDENCY_INPUT_NOT_BOUNDED_REGULAR')
            raw = os.read(descriptor, LIMIT + 1)
            require(len(raw) == before.st_size and not os.read(descriptor, 1),
                    'DEPENDENCY_INPUT_SIZE_CHANGED')
            after = os.fstat(descriptor)
            require((before.st_dev,before.st_ino,before.st_size,before.st_mtime_ns)
                    == (after.st_dev,after.st_ino,after.st_size,after.st_mtime_ns),
                    'DEPENDENCY_INPUT_CHANGED')
            result[name] = hashlib.sha256(raw).hexdigest()
        finally:
            os.close(descriptor)
    require(result == plan['inputs'], 'DEPENDENCY_INPUT_HASH_CHANGED')
    return result

def cancelled(number, frame):
    raise KeyboardInterrupt('dependency resolution cancelled')

def owned(command, environment, root, report):
    process = subprocess.Popen(command, cwd=root, env=environment,
                               stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                               stderr=subprocess.PIPE, start_new_session=True)
    pidfd = None
    eof = False
    buffers = {'stdout':bytearray(), 'stderr':bytearray()}
    state = report['resolver'] = {'pid':process.pid, 'pgid':process.pid,
              'reaped':False,'group_empty':False,'bounded':False,'pipes_eof':False,
              'pipes_closed':False,'pidfd_closed':False}
    try:
        require(os.getpgid(process.pid) == process.pid and os.getsid(process.pid) == process.pid,
                'OWN_SESSION_REQUIRED')
        state['session_verified'] = True
        pidfd = os.pidfd_open(process.pid)
        ok, eof = drain_owned(process, pidfd, RESOLVE_SECONDS, buffers)
        state['bounded'] = ok
        if process_members(process.pid):
            ok = False
        if not ok:
            retire_owned(process, pidfd, buffers, state)
        if not eof:
            _, eof = drain_owned(process, pidfd, GRACE_SECONDS, buffers)
        require(not process_members(process.pid), 'OWN_GROUP_STILL_LIVE_HOLD')
        state['group_empty'] = True
        require(select.select([pidfd],[],[],0)[0], 'OWN_LEADER_NOT_TERMINAL_HOLD')
        if not state['reaped']:
            state['exit'] = process.wait(timeout=0)
            state['reaped'] = True
        require(ok and eof and process.returncode == 0, 'DEPENDENCY_RESOLUTION_FAILED')
    finally:
        if not state['reaped'] and not state.get('retirement_attempted'):
            try:
                if pidfd is None and state.get('session_verified') is True:
                    # The exact unreaped Popen/session still owns this numeric group.
                    # Establish the same real kernel handle before the sole retirement.
                    pidfd = os.pidfd_open(process.pid)
                retire_owned(process, pidfd, buffers, state)
            except BaseException as failure:
                state['retirement_failure'] = type(failure).__name__
        if state['reaped'] and not eof and pidfd is not None:
            try:
                _, eof = drain_owned(process, pidfd, GRACE_SECONDS, buffers)
            except BaseException as failure:
                state['pipe_eof_failure'] = type(failure).__name__
        state['stdout_b64'] = base64.b64encode(buffers['stdout']).decode('ascii')
        state['stderr_b64'] = base64.b64encode(buffers['stderr']).decode('ascii')
        state['stdout_sha256'] = hashlib.sha256(buffers['stdout']).hexdigest()
        state['stderr_sha256'] = hashlib.sha256(buffers['stderr']).hexdigest()
        state['output_limit_hit'] = bool(buffers.get('overflow'))
        state['pipes_eof'] = eof
        closed = []
        for stream in (process.stdout,process.stderr):
            try:
                stream.close()
                closed.append(True)
            except BaseException as failure:
                state['pipe_close_failure'] = type(failure).__name__
        state['pipes_closed'] = len(closed) == 2
        if pidfd is not None:
            try:
                os.close(pidfd)
                state['pidfd_closed'] = True
            except BaseException as failure:
                state['pidfd_close_failure'] = type(failure).__name__

def native_owned(command, environment, root, report, keep_fds):
    # This child belongs to the ORIGINAL official router group. Only its outer
    # owner may retire that whole group; this inner process never signals itself.
    require(keep_fds and all(type(fd) is int and fd >= 0 for fd in keep_fds),
            'ORIGINAL_ROUTER_LOCK_DESCRIPTOR_REQUIRED')
    for descriptor in keep_fds:
        require(stat.S_ISREG(os.fstat(descriptor).st_mode), 'ORIGINAL_ROUTER_LOCK_TYPE_REQUIRED')
    group, session = os.getpgrp(), os.getsid(0)
    process = subprocess.Popen(command, cwd=root, env=environment,
                               stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                               stderr=subprocess.PIPE, pass_fds=tuple(keep_fds))
    state = report['resolver'] = {
        'pid':process.pid, 'pgid':group, 'sid':session,
        'custody':'ORIGINAL_ROUTER_GROUP', 'reaped':False, 'group_empty':False,
        'bounded':False, 'pipes_eof':False, 'pipes_closed':False, 'pidfd_closed':False,
        'requires_outer_cleanup':True,
    }
    pidfd = None
    eof = False
    buffers = {'stdout':bytearray(), 'stderr':bytearray()}
    try:
        require(os.getpgid(process.pid) == group and os.getsid(process.pid) == session,
                'ORIGINAL_ROUTER_SESSION_REQUIRED')
        state['session_verified'] = True
        pidfd = os.pidfd_open(process.pid)
        ok, eof = drain_owned(process, pidfd, RESOLVE_SECONDS, buffers)
        state['bounded'] = ok
        if select.select([pidfd],[],[],0)[0]:
            state['exit'] = process.wait(timeout=0)
            state['reaped'] = True
        require(ok and eof and state['reaped'] and state['exit'] == 0,
                'DEPENDENCY_RESOLUTION_FAILED')
    finally:
        state['stdout_b64'] = base64.b64encode(buffers['stdout']).decode('ascii')
        state['stderr_b64'] = base64.b64encode(buffers['stderr']).decode('ascii')
        state['stdout_sha256'] = hashlib.sha256(buffers['stdout']).hexdigest()
        state['stderr_sha256'] = hashlib.sha256(buffers['stderr']).hexdigest()
        state['output_limit_hit'] = bool(buffers.get('overflow'))
        state['pipes_eof'] = eof
        closed = []
        for stream in (process.stdout,process.stderr):
            try:
                stream.close()
                closed.append(True)
            except BaseException as failure:
                state['pipe_close_failure'] = type(failure).__name__
        state['pipes_closed'] = len(closed) == 2
        if pidfd is not None:
            try:
                os.close(pidfd)
                state['pidfd_closed'] = True
            except BaseException as failure:
                state['pidfd_close_failure'] = type(failure).__name__

def main():
    require(len(sys.argv) == 6, 'DEPENDENCY_FIXED_ARGV_REQUIRED')
    root, temporary, raw, kept, marker = sys.argv[1:]
    require(len(kept) <= 4096, 'DEPENDENCY_DESCRIPTOR_BOUND_EXCEEDED')
    keep_fds = json.loads(kept)
    require(type(keep_fds) is list, 'DEPENDENCY_DESCRIPTOR_LIST_REQUIRED')
    require(len(raw) <= 65536, 'DEPENDENCY_PLAN_BOUND_EXCEEDED')
    plan = json.loads(raw)
    report = {'format':'linux-gate.dependency-resolve.v1','qualification':'BUILD_DATA_ONLY',
              'pytest_leg_accepted':False,'phase_accepted':False,'plan':plan,
              'complete':False,'source_unchanged':False,'steps':{}}
    failure = None
    previous = signal.signal(signal.SIGTERM,cancelled)
    try:
        require(set(plan) == PLAN_FIELDS, 'DEPENDENCY_PLAN_FIELDS_REFUSED')
        require(set(plan['names']) == set(INPUT_NAMES) and len(plan['names']) == len(INPUT_NAMES),
                'DEPENDENCY_INPUT_SET_CHANGED')
        if os.geteuid() == 0:
            os.setgroups([])
            os.setresgid(1000,1000,1000)
            os.setresuid(1000,1000,1000)
        require(os.getresuid() == (1000,1000,1000) and os.getresgid() == (1000,1000,1000),
                'DEPENDENCY_TESTER_IDENTITY_REQUIRED')
        runtime = {'system':platform.system().lower(),'machine':platform.machine(),
                   'python':platform.python_version(),'glibc':platform.libc_ver()[1],
                   'python_executable':sys.executable}
        report['runtime'] = runtime
        require(runtime['system'] == 'linux' and runtime['machine'] == plan['arch']
                and sys.version_info[:2] == (3,14) and platform.libc_ver() == ('glibc','2.41'),
                'DEPENDENCY_ACTUAL_NATIVE_RUNTIME_REQUIRED')
        read_inputs(root,plan)
        command = [sys.executable,'-I','-B',root+'/scripts/lock.py','--root',root,'resolve',
                   '--arch',plan['arch'],'--python',sys.executable,
                   '--hold-from',root+'/requirements-dev.lock','--extend-group','lab',
                   '--uploaded-prior-to',plan['cutoff'],'--image',plan['image'],'--out','-']
        report['command'] = command
        environment = {'PATH':'/usr/local/bin:/usr/bin:/bin','HOME':temporary,
                       'TMPDIR':temporary,'LANG':'C.UTF-8','PYTHONDONTWRITEBYTECODE':'1'}
        if plan['target'] == 'x86':
            require(not keep_fds, 'DEPENDENCY_X86_HAS_NO_ROUTER_LOCK')
            owned(command,environment,root,report)
        else:
            native_owned(command,environment,root,report,keep_fds)
    except BaseException as error:
        failure = error
        report['failure'] = type(error).__name__
        report['detail'] = str(error)[:1024]
    finally:
        try:
            read_inputs(root,plan)
            report['source_unchanged'] = True
        except BaseException as error:
            report['source_failure'] = type(error).__name__
        state = report.get('resolver',{})
        captured = all(state.get(k) is True for k in
                       ('session_verified','reaped','pipes_eof','pipes_closed','pidfd_closed'))
        report['capture_complete'] = captured and report['source_unchanged']
        report['complete'] = (report['capture_complete'] and state.get('group_empty') is True
                              and plan.get('target') == 'x86')
        code = 0 if failure is None and report['capture_complete'] else 1
        report['steps']['dependency-resolve'] = {'exit':code}
        signal.signal(signal.SIGTERM,previous)
        print(marker+json.dumps(report,sort_keys=True,separators=(',',':')),flush=True)
    if isinstance(failure,(KeyboardInterrupt,SystemExit)):
        raise failure
    return code
if __name__ == '__main__':
    raise SystemExit(main())
'''


def _dependency_request(image: str, cutoff: str, *, native: bool) -> None:
    prefix = "routeros-config-sha256:" if native else "sha256:"
    if re.fullmatch(re.escape(prefix) + r"[0-9a-f]{64}", image) is None:
        raise UsageError("dependency resolver needs the explicit qualified runtime identity")
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z", cutoff) is None:
        raise UsageError("dependency resolver needs an explicit UTC upload cutoff")
    try:
        datetime.strptime(cutoff, "%Y-%m-%dT%H:%M:%S%z")
    except ValueError as error:
        raise UsageError("dependency resolver upload cutoff is invalid") from error


def _dependency_public_source() -> tuple[str, str, tuple[tuple[str, str, str], ...]]:
    """Reuse the official immutable Git reader for this fixed public input closure."""
    head = _role_git_bytes("rev-parse", "--verify", "HEAD").decode("ascii").strip()
    tree = _role_git_bytes("rev-parse", "--verify", head + "^{tree}").decode("ascii").strip()
    if not all(re.fullmatch(r"[0-9a-f]{40}", value) for value in (head, tree)):
        raise InfraError("dependency source needs the actual Git head/tree")
    names = ("--", *DEPENDENCY_INPUTS)
    modified = _role_git_bytes("diff-files", "--name-only", "-z", *names)
    ignored = _role_git_bytes(
        "ls-files", "--cached", "--ignored", "--exclude-standard", "-z", *names
    )
    if modified or ignored:
        raise InfraError("dependency public inputs must be clean and eligible")
    public: dict[str, tuple[str, str]] = {}
    for row in _role_git_bytes("ls-tree", "--full-tree", "-r", "-z", head, *names).split(b"\0"):
        if row:
            metadata, name = row.decode("ascii").split("\t", 1)
            mode, kind, oid = metadata.split()
            if kind != "blob" or mode not in {"100644", "100755"}:
                raise InfraError("dependency public inputs must be regular Git blobs")
            public[name] = (mode, oid)
    index: dict[str, tuple[str, str]] = {}
    for row in _role_git_bytes("ls-files", "--stage", "-z", *names).split(b"\0"):
        if row:
            metadata, name = row.decode("ascii").split("\t", 1)
            mode, oid, stage = metadata.split()
            if stage != "0":
                raise InfraError("dependency public input conflict must be preserved")
            index[name] = (mode, oid)
    if set(public) != set(DEPENDENCY_INPUTS) or index != public:
        raise InfraError("dependency requires its complete unchanged committed public inputs")
    rows = tuple((name, *public[name]) for name in DEPENDENCY_INPUTS)
    return head, tree, rows


def _dependency_capture(
    image: str, cutoff: str, target: str
) -> tuple[dict[str, bytes], dict[str, Any]]:
    _dependency_request(image, cutoff, native=target != "x86")
    before = _dependency_public_source()
    head, tree, rows = before
    source = {}
    for name, _mode, oid in rows:
        raw = _role_git_bytes("cat-file", "blob", oid)
        blob = b"blob " + str(len(raw)).encode("ascii") + b"\0" + raw
        if (
            len(raw) > DEPENDENCY_OUTPUT_LIMIT
            or hashlib.sha1(blob, usedforsecurity=False).hexdigest() != oid
        ):
            raise InfraError("dependency immutable public input differs or exceeds its bound")
        source[name] = raw
    if _dependency_public_source() != before:
        raise InfraError("dependency immutable Git source changed during capture")
    plan = {
        "format": "linux-gate.dependency-plan.v1",
        "source_head": head,
        "source_tree": tree,
        "arch": "x86_64" if target == "x86" else "aarch64",
        "target": target,
        "image": image,
        "cutoff": cutoff,
        "names": list(DEPENDENCY_INPUTS),
        "inputs": {name: hashlib.sha256(source[name]).hexdigest() for name in DEPENDENCY_INPUTS},
    }
    return source, plan


def _dependency_materialize(
    directory: Path, source: Mapping[str, bytes], plan: Mapping[str, Any]
) -> None:
    for name, raw in source.items():
        leaf = directory.joinpath(*name.split("/"))
        leaf.parent.mkdir(parents=True, exist_ok=True)
        with leaf.open("xb") as output:
            output.write(raw)
    with (directory / DEPENDENCY_PLAN).open("xb") as output:
        output.write(_role_canonical(plan))


def _dependency_argv(
    root: PurePath,
    temporary: PurePath,
    plan: Mapping[str, Any],
    python: str,
    *,
    keep_fds: Sequence[int] = (),
) -> list[str]:
    compile(_DEPENDENCY_RESOLVER_PROGRAM, "<dependency resolver owned child>", "exec")
    return [
        python,
        "-I",
        "-B",
        "-c",
        _DEPENDENCY_RESOLVER_PROGRAM,
        root.as_posix(),
        temporary.as_posix(),
        json.dumps(plan, sort_keys=True, separators=(",", ":")),
        json.dumps(list(keep_fds)),
        RESULT_MARKER,
    ]


def dependency_resolution_bytes(result: Mapping[str, Any]) -> bytes:
    state = result.get("resolver", {})
    if type(state) is not dict or type(state.get("stdout_b64")) is not str:
        raise ValueError("dependency resolver stdout unavailable")
    raw = base64.b64decode(state["stdout_b64"], validate=True)
    if len(raw) > DEPENDENCY_OUTPUT_LIMIT or hashlib.sha256(raw).hexdigest() != state.get(
        "stdout_sha256"
    ):
        raise ValueError("dependency resolver captured bytes differ")
    return raw


def dependency_findings(
    result: Mapping[str, Any], plan: Mapping[str, Any] | None = None
) -> list[str]:
    try:
        actual = result["plan"]
        if (
            type(actual) is not dict
            or set(actual) != DEPENDENCY_PLAN_FIELDS
            or actual.get("format") != "linux-gate.dependency-plan.v1"
            or (plan is not None and actual != dict(plan))
        ):
            return ["dependency source/target plan differs"]
        runtime, state = result["runtime"], result["resolver"]
        if (
            type(runtime) is not dict
            or type(state) is not dict
            or (
                actual["target"] != "x86"
                and (
                    type(result.get("child_exit")) is not int
                    or result["child_exit"] != 0
                    or result.get("outer_owned_cleanup") is not True
                    or state.get("custody") != "ORIGINAL_ROUTER_GROUP"
                    or state.get("requires_outer_cleanup") is not False
                    or type(state.get("pgid")) is not int
                    or state["pgid"] <= 1
                    or state["pgid"] != result.get("router", {}).get("owner", {}).get("pgid")
                )
            )
        ):
            return ["dependency original child identity/custody/outer cleanup is unproven"]
        if (
            result.get("format") != "linux-gate.dependency-resolve.v1"
            or result.get("qualification") != DEPENDENCY_QUALIFICATION
            or result.get("pytest_leg_accepted") is not False
            or result.get("phase_accepted") is not False
            or result.get("complete") is not True
            or result.get("source_unchanged") is not True
            or any(
                state.get(k) is not True
                for k in (
                    "session_verified",
                    "reaped",
                    "group_empty",
                    "pipes_eof",
                    "pipes_closed",
                    "pidfd_closed",
                )
            )
            or state.get("output_limit_hit") is not False
            or type(state.get("exit")) is not int
            or state["exit"] != 0
            or result.get("failure")
        ):
            return ["dependency original child/source completion is unproven"]
        document = json.loads(dependency_resolution_bytes(result))
        expected = {
            "requirements.lock",
            "requirements-dev.lock",
            *(f"deps/locks/{n}.lock" for n in ("core", "dash", "shim", "harness", "ctl", "lab")),
        }
        if (
            type(document) is not dict
            or runtime.get("system") != "linux"
            or runtime.get("machine") != actual["arch"]
            or not re.fullmatch(r"3\.14\.\d+", runtime.get("python", ""))
            or runtime.get("glibc") != "2.41"
            or document.get("format") != 1
            or document.get("arch") != actual["arch"]
            or document.get("python") != runtime["python"]
            or document.get("glibc") != runtime["glibc"]
            or document.get("image") != actual["image"]
            or document.get("uploaded_prior_to") != actual["cutoff"]
            or document.get("group_extension") != {"group": "lab"}
            or document.get("wheel_sources") != [DEPENDENCY_CPU_SOURCE]
            or "pin_change" in document
            or set(document.get("locks", {})) != expected
        ):
            return ["dependency resolution is not the actual native additive LAB result"]
        return []  # noqa: TRY300 -- Complete validation stays in one closed result boundary.
    except (AttributeError, KeyError, TypeError, ValueError):
        return ["dependency bounded original result is malformed"]


def _dependency_router_job(
    base: Path,
    work: Path,
    job: "RouterJob",
    child: "ChildRunner",
    keep_fds: Sequence[int],
    steps: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    raw = (work / DEPENDENCY_PLAN).read_bytes()
    if len(raw) > DEPENDENCY_PLAN_LIMIT:
        raise InfraError("dependency plan exceeds its bound")
    plan = json.loads(raw)
    if (plan.get("target"), plan.get("image"), plan.get("cutoff")) != (
        job.target,
        job.dependency_image,
        job.dependency_cutoff,
    ):
        raise InfraError("dependency original job/plan differs")
    environment = {
        "PATH": ROUTER_SYSTEM_PATH,
        "HOME": str(base / "home"),
        "TMPDIR": str(base / "tmp"),
        "LANG": "C.UTF-8",
    }
    code, result, tail = child(
        _dependency_argv(work, base / "tmp", plan, ROUTER_PYTHON, keep_fds=keep_fds),
        environment,
        base,
        keep_fds,
    )
    if result is None:
        return {
            "steps": {**steps, DEPENDENCY_MODE: {"exit": code or EXIT_INFRA, "tail": tail}},
            "complete": False,
        }
    result["child_exit"] = code
    owner = _read_json_object(base / ROUTER_OWNER)
    state = result.get("resolver", {})
    if state.get("pgid") != owner.get("pgid"):
        result["capture_complete"] = False
        result["failure"] = "DEPENDENCY_ORIGINAL_ROUTER_GROUP_CHANGED"
    return {
        **result,
        "steps": {**steps, **result.get("steps", {})},
        "complete": False,
        "router": {"run": base.name, "owner": owner},
    }


def _dependency_pack(
    staging: Path, pack: Path, label: str, job: "RouterJob"
) -> tuple[dict[str, Any], dict[str, Any]]:
    source, plan = _dependency_capture(job.dependency_image, job.dependency_cutoff, job.target)
    public = staging / "dependency-inputs"
    public.mkdir(mode=0o700)
    _dependency_materialize(public, source, plan)
    document = job_document(label, job, venv=venv_key(public))
    counts = write_pack(public, [*DEPENDENCY_INPUTS, DEPENDENCY_PLAN], pack, document)
    return {**counts, "dependency_plan": plan}, document


def _dependency_x86_document(
    label: str,
    plan: Mapping[str, Any],
    public: Path,
    outcome: ContainerOutcome | None,
    captured: _ContainerCapture | None,
    failure: BaseException | None,
    *,
    input_removed: bool,
) -> dict[str, Any]:
    result: dict[str, Any] = {}
    ident: str | None = None
    name: str | None = None
    actual_exit: int | None = None
    removed, timed_out = False, False
    if captured is not None:
        result = captured.result or {}
        ident, name = captured.lease.container_id, captured.lease.name
        actual_exit, timed_out, removed = captured.exit_code, captured.timed_out, captured.retired
    elif outcome is not None:
        result = outcome.result or {}
        ident, name = outcome.container_id, outcome.name
        actual_exit, timed_out = outcome.exit_code, outcome.timed_out
        removed = bool(ident) and outcome.retired is True
    problems = dependency_findings(result, plan)
    if not removed:
        problems.append("dependency original x86 container retirement is unproven")
    if failure is not None:
        problems.append(f"{type(failure).__name__}: {str(failure)[:512]}")
    if actual_exit is None or actual_exit != 0 or timed_out:
        problems.append("dependency x86 container did not complete successfully")
    return {
        **result,
        "head": plan["source_head"],
        "label": label,
        "verdict": "RED" if problems else "GREEN",
        "findings": problems,
        "qualification": DEPENDENCY_QUALIFICATION,
        "pytest_leg_accepted": False,
        "phase_accepted": False,
        "container": {"name": name, "id": ident, "exit": actual_exit, "removed": removed},
        "input_directory": {"path": str(public), "retained": not input_removed},
        "original_error": None
        if failure is None
        else {"kind": type(failure).__name__, "detail": str(failure)[:512]},
    }


def _dependency_x86_resolution(run_dir: Path, outcome: ContainerOutcome | None) -> None:
    result = outcome.result if outcome is not None else None
    if result is None:
        raise InfraError("dependency result absent after actual completion")
    with (run_dir / "resolution.json").open("xb") as output:
        output.write(dependency_resolution_bytes(result))


def dependency_x86_main(label: str, image: str, cutoff: str) -> int:
    source, plan = _dependency_capture(image, cutoff, "x86")
    observed = _docker(
        ["docker", "image", "inspect", "--format", "{{.Id}} {{.Os}} {{.Architecture}}", image]
    )
    if observed.returncode or observed.stdout.strip() != f"{image} linux amd64":
        raise InfraError("dependency resolver requires the actual qualified Linux x86 image")
    run_dir = new_run_directory(label)
    _write_json(run_dir / "dependency-plan.json", plan)
    public_owner = tempfile.TemporaryDirectory(prefix="linux-gate-dependency-", delete=False)
    public = Path(public_owner.name)
    outcome: ContainerOutcome | None = None
    captured: _ContainerCapture | None = None
    failure: BaseException | None = None
    input_removed = False
    try:
        # Durable run metadata before materialisation/create: even pre-birth failure has a pointer.
        initial = _dependency_x86_document(
            label, plan, public, None, None, None, input_removed=False
        )
        initial.update(verdict="UNKNOWN", stage="INPUT_OWNED_BEFORE_CONTAINER_BIRTH")
        _write_json(run_dir / "summary.json", initial)
        _dependency_materialize(public, source, plan)
        spec = ContainerSpec(
            image=image,
            command=tuple(
                _dependency_argv(
                    Path("/input"), Path(DEPENDENCY_CONTAINER_TMP), plan, CONTAINER_PATHS.python
                )
            ),
            network=True,
            mounts=(Mount("/input", str(public), "bind", readonly=True),),
            labels=_labels(label, DEPENDENCY_MODE),
        )
        outcome = run_container(
            spec, run_dir / "dependency-resolve.log", DEPENDENCY_TIMEOUT_S, echo=True
        )
    except BaseException as error:  # noqa: BLE001 -- Publish the original exception's actual custody.
        failure, captured = error, _container_error_capture(error)
    finally:
        if (captured is not None and captured.retired) or (
            outcome is not None and outcome.container_id is not None and outcome.retired is True
        ):
            try:
                public_owner.cleanup()
                input_removed = True
            except BaseException as error:  # noqa: BLE001 -- Cleanup debt cannot erase first cause.
                if failure is None:
                    failure = error
                else:
                    failure.add_note(
                        f"input directory cleanup failed: {type(error).__name__}: {error}"
                    )
    document = _dependency_x86_document(
        label, plan, public, outcome, captured, failure, input_removed=input_removed
    )
    try:
        if document["verdict"] == "GREEN":
            _dependency_x86_resolution(run_dir, outcome)
        _write_json(run_dir / "summary.json", {**document, "stage": "CONTAINER_ATTEMPT_ENDED"})
    except BaseException as error:  # noqa: BLE001 -- Keep actual source pointer and primary error.
        if failure is None:
            failure = error
        else:
            failure.add_note(f"result publication failed: {type(error).__name__}: {error}")
    if failure is not None and not isinstance(failure, ContainerOwnershipError):
        failure.add_note(
            f"dependency input directory {public}; retained={not input_removed}; "
            f"actual retirement={document['container']['removed']}; "
            f"receipt={run_dir / 'summary.json'}"
        )
        raise failure
    print(f"{document['verdict']} {label}: dependency-resolve BUILD_DATA_ONLY; {shown(run_dir)}")
    return EXIT_RED if document["verdict"] != "GREEN" else EXIT_GREEN


@dataclass(frozen=True, slots=True)
class RouterJob:
    """What one router run does: ``pytest`` (one leg with ``args``), ``arm64`` (the spot check)
    or ``legs`` (both legs of the gate, one after the other: ``parts``), and on which test
    container (``target``, one value of ``ROUTER_TEST_TARGETS``; the router side checks its own
    host name against it)."""

    mode: str
    leg: str = ""
    args: tuple[str, ...] = ()
    root_control: str = ""
    target: str = ROUTER_DEFAULT_TARGET
    dependency_image: str = ""
    dependency_cutoff: str = ""

    def __post_init__(self) -> None:
        """Refuse a job the router runner cannot do."""
        validate_target(self.target)
        if self.mode not in ROUTER_MODES:
            raise UsageError(f"router job {self.mode!r} must be one of {list(ROUTER_MODES)}")
        if self.mode == "pytest" and self.leg not in LEGS:
            raise UsageError(f"a router pytest job needs a leg of {list(LEGS)}")
        if self.mode != "pytest" and (self.leg or self.args):
            raise UsageError(f"the router job {self.mode} takes no leg and no pytest arguments")
        if self.mode == DEPENDENCY_MODE:
            if self.target != "test5" or self.root_control:
                raise UsageError("dependency build accepts only the assigned closed test5 job")
            _dependency_request(self.dependency_image, self.dependency_cutoff, native=True)
        elif self.dependency_image or self.dependency_cutoff:
            raise UsageError("dependency inputs belong only to the dependency build job")
        validate_router_pytest_args(self.args)
        if self.root_control and (
            self.root_control
            not in {
                "si9-fd3",
                "sbox-installed-role",
                "sbox-installed-metadata",
                "sbox-installed-gate-read",
                "sbox-installed-gate-write",
            }
            or self.mode != "pytest"
            or self.args
        ):
            raise UsageError("Root control accepts only a closed case, without pytest args")

    @property
    def step(self) -> str:
        """The name of the job in logs: ``pytest-A``, ``pytest-B``, ``arm64`` or ``legs``."""
        if self.root_control in {
            "sbox-installed-role",
            "sbox-installed-metadata",
            "sbox-installed-gate-read",
            "sbox-installed-gate-write",
        }:
            return "root-control-" + self.root_control
        return f"pytest-{self.leg}" if self.mode == "pytest" else self.mode

    @property
    def legs(self) -> tuple[str, ...]:
        """The legs the job runs (none for the spot check)."""
        if self.mode == "legs":
            return LEGS
        return (self.leg,) if self.mode == "pytest" else ()

    @property
    def floors(self) -> Mapping[str, int]:
        """The passed-test floor of each leg the job runs, in leg order: ``LEG_FLOORS`` for
        ``legs`` (the gate's selections), ``PASSED_FLOOR`` for one leg with the full selection and
        one for a narrowed one (as the Docker leg's ``pytest`` subcommand); none for the spot
        check (``single_findings`` asks one passed test of it)."""
        if self.mode == "legs":
            return LEG_FLOORS
        return dict.fromkeys(self.legs, 1 if self.args else PASSED_FLOOR)

    def parts(self) -> list[tuple[str, Self]]:
        """The parts of the job, each with the job its inner run does: one per leg (``legs`` runs
        A on ``LEG_A_TESTS`` and then B on the full suite, ``LEG_SELECTIONS``, each in its own
        fresh tree) or the spot check."""
        if self.mode == "legs":
            return [
                (leg, replace(self, mode="pytest", leg=leg, args=LEG_SELECTIONS[leg]))
                for leg in LEGS
            ]
        return [(self.leg if self.mode == "pytest" else SPOT_PART, self)]


def validate_router_pytest_args(args: Sequence[object]) -> tuple[str, ...]:
    """The pytest arguments of a router run: node ids under tests/ and ``-k``/``-m`` (with a value
    that is no option) and ``-x``, ``-q``, ``-v``, ``-rP``; everything else is refused (for example,
    ``--basetemp=/data/tape`` would make pytest delete the product data)."""
    checked: list[str] = []
    expect_value = False
    for arg in args:
        if not isinstance(arg, str) or not arg.isprintable() or not arg:
            raise UsageError(f"router pytest argument {arg!r} is not a printable string")
        if expect_value:
            if arg.startswith("-"):
                raise UsageError(f"router pytest option {checked[-1]} needs a value, not {arg!r}")
            expect_value = False
        elif arg in ROUTER_PYTEST_VALUED:
            expect_value = True
        elif arg not in ROUTER_PYTEST_FLAGS:
            path, selector, rest = arg.partition("::")
            if _NODE_PATH_RE.fullmatch(path) is None or (selector and not rest):
                allowed = sorted(ROUTER_PYTEST_FLAGS | ROUTER_PYTEST_VALUED)
                raise UsageError(
                    f"router pytest argument {arg!r} is refused: only node ids under tests/ and "
                    f"{allowed} are accepted"
                )
        checked.append(arg)
    if expect_value:
        raise UsageError(f"router pytest option {checked[-1]} needs a value")
    return tuple(checked)


def venv_key(root: Path) -> str:
    """The cache key of the router venv: sha256 over the sha256 of each lock (``IMAGE_LOCKS``)."""
    digest = hashlib.sha256()
    for name in IMAGE_LOCKS:
        digest.update(hashlib.sha256((root / name).read_bytes()).digest())
    return digest.hexdigest()


def job_document(label: str, job: RouterJob, *, venv: str) -> dict[str, Any]:
    """The job of a router run as it travels inside the pack (never on a command line);
    ``write_pack`` adds the file count. A job on the default target carries no ``target`` (its
    document stays what it was before the selector)."""
    return {
        "schema": ROUTER_JOB_SCHEMA,
        "label": validate_label(label),
        "mode": job.mode,
        "leg": job.leg,
        "args": list(job.args),
        "venv": validate_venv_key(venv),
        **({"root_control": job.root_control} if job.root_control else {}),
        **({"target": job.target} if job.target != ROUTER_DEFAULT_TARGET else {}),
        **(
            {"dependency_image": job.dependency_image, "dependency_cutoff": job.dependency_cutoff}
            if job.mode == DEPENDENCY_MODE
            else {}
        ),
    }


def load_job(path: Path) -> tuple[RouterJob, int, str]:
    """The job document of a router run, validated: the job, its file count and its venv key."""
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise UsageError(f"the job document {path} cannot be read: {exc}") from exc
    return _loaded_job(document, path)


# --- the router side (runs there with /usr/local/bin/python3.14, stdlib only) --------------------


def _read_json_object(path: Path) -> dict[str, Any]:
    try:
        loaded = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return loaded if isinstance(loaded, dict) else {}


def venv_marker(key: str, python: str) -> dict[str, str]:
    """The marker of a complete router venv: its key, the interpreter and its version."""
    return {"schema": VENV_SCHEMA, "key": key, "interpreter": ROUTER_PYTHON, "python": python}


def venv_build_commands(target: Path, locks: Path) -> list[list[str]]:
    """The build of a router venv exactly as the runner image builds its venv
    (scripts/linux-runner.Dockerfile): the runtime lock, pip check, the dev lock, pip check;
    hash-pinned wheels only (``--require-hashes`` and ``--only-binary=:all:`` are also set inside
    the locks, which list the aarch64 wheel of every compiled package), no resolver."""
    python = str(target / "bin" / "python")
    install = [
        python, "-m", "pip", "install", "--isolated", "--no-cache-dir", "--no-deps",
        "--require-hashes", "--disable-pip-version-check", "--compile", "-r",
    ]  # fmt: skip
    commands = [[ROUTER_PYTHON, "-m", "venv", str(target)]]
    for name in IMAGE_LOCKS:
        commands += [[*install, str(locks / name)], [python, "-m", "pip", "check"]]
    return commands


VenvBuilder = Callable[[Path], tuple[int, str]]


def ensure_venv(venvs: Path, key: str, python: str, build: VenvBuilder) -> dict[str, Any]:
    """The cached venv of ``key`` under ``venvs``, as a step of the run.

    It is reused only when its marker matches (key, interpreter, Python version). The marker is
    published last, by an atomic rename of a temporary file, so a cut build never leaves a venv
    in use: the next run finds no matching marker, removes what the cut build left and builds
    again. The venv itself is built at its final path because a venv cannot be renamed (pip
    writes the absolute interpreter path into every console script it installs)."""
    target = venvs / validate_venv_key(key)
    marker = target / VENV_MARKER
    expected = venv_marker(key, python)
    if _read_json_object(marker) == expected:
        return {"exit": 0, "key": key, "reused": True, "tail": f"reused {target}"}
    if target.exists():
        shutil.rmtree(target)
    venvs.mkdir(parents=True, exist_ok=True)
    code, output = build(target)
    if code != 0:
        shutil.rmtree(target, ignore_errors=True)
        return {"exit": code, "key": key, "reused": False, "tail": _tail(output)}
    staged = target / f"{VENV_MARKER}.tmp"
    staged.write_text(json.dumps(expected) + "\n", encoding="utf-8")
    staged.replace(marker)
    return {"exit": 0, "key": key, "reused": False, "tail": _tail(output)}


def _build_venv(target: Path, locks: Path, environment: Mapping[str, str]) -> tuple[int, str]:
    output: list[str] = []
    for command in venv_build_commands(target, locks):
        print(f"===== venv: {' '.join(command)}", flush=True)
        try:
            done = subprocess.run(
                command,
                env=dict(environment),
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                check=False,
                timeout=VENV_BUILD_TIMEOUT_S,
            )
        except subprocess.TimeoutExpired:
            output.append(f"{' '.join(command[:4])} did not end in {VENV_BUILD_TIMEOUT_S} s")
            return EXIT_RED, "\n".join(output)
        output.append(done.stdout + done.stderr)
        if done.returncode != 0:
            return done.returncode, "\n".join(output)
    return EXIT_GREEN, "\n".join(output)


def _lock_record(fd: int) -> dict[str, Any]:
    try:
        loaded = json.loads(os.pread(fd, 4096, 0) or b"{}")
    except ValueError:
        return {}
    return loaded if isinstance(loaded, dict) else {}


# --- the process group of a run (router-clean stops it; the lock and the sweep respect it) -------


def _stat_fields(pid: int) -> list[str] | None:
    """The fields of /proc/<pid>/stat after the command name; None when there is no such process
    or it has ended (a zombie)."""
    try:
        text = Path(f"/proc/{pid}/stat").read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    fields = text[text.rfind(")") + 2 :].split()
    return fields if len(fields) > STAT_STARTTIME and fields[0] not in {"Z", "X"} else None


def process_start(pid: int) -> int | None:
    """The start time of a live process (clock ticks since boot; no clock is read), or None."""
    fields = _stat_fields(pid)
    return int(fields[STAT_STARTTIME]) if fields else None


def group_members(pgid: int) -> list[int]:
    """The live processes of the process group ``pgid``."""
    members: list[int] = []
    for entry in Path("/proc").iterdir():
        if entry.name.isdigit():
            fields = _stat_fields(int(entry.name))
            if fields and fields[STAT_PGRP] == str(pgid):
                members.append(int(entry.name))
    return members


def owner_record() -> dict[str, int]:
    """The process group of this run: its id and its leader's start time (on the router the
    coreutils ``timeout`` of the start command leads the group of the whole run)."""
    pgid = os.getpgrp()
    return {"pgid": pgid, "leader_start": process_start(pgid) or 0}


def group_alive(record: Mapping[str, Any]) -> bool:
    """Whether the process group a record names still has a live process. A leader with another
    start time means the id went to a new process after the whole group had ended (an id stays
    taken while any process of its group lives)."""
    pgid, start = record.get("pgid"), record.get("leader_start")
    if type(pgid) is not int or pgid <= 1 or type(start) is not int:
        return False
    leader = process_start(pgid)
    if leader is not None and leader != start:
        return False
    return bool(group_members(pgid))


def _wait_gone(pids: Sequence[int], grace_s: int) -> None:
    """Wait on pidfds (no clock, no sleep) until the processes ended or none ended for
    ``grace_s``."""
    poller = select.poll()
    fds: list[int] = []
    try:
        for pid in pids:
            try:
                fds.append(os.pidfd_open(pid))
            except OSError:  # already gone
                continue
            poller.register(fds[-1], select.POLLIN)
        waiting = len(fds)
        while waiting:
            ready = poller.poll(grace_s * 1000)
            if not ready:
                return
            for fd, _event in ready:
                poller.unregister(fd)
                waiting -= 1
    finally:
        for fd in fds:
            os.close(fd)


def stop_group(record: Mapping[str, Any], grace_s: int = ROUTER_STOP_GRACE_S) -> bool:
    """Stop the process group a record names while it lives: TERM, up to ``grace_s``, then KILL.
    True when it had processes."""
    if not group_alive(record):
        return False
    pgid = int(record["pgid"])
    for signal_number in (signal.SIGTERM, signal.SIGKILL):
        members = group_members(pgid)
        if not members:
            break
        try:
            os.killpg(pgid, signal_number)
        except ProcessLookupError:
            break
        _wait_gone(members, grace_s)
    return True


ROOT_ROLE_FENCE: Final = "uncertainty.json"
ROOT_ROLE_MODE: Final = 0o700
ROOT_ROLE_FILE_MODE: Final = 0o444
ROOT_ROLE_RECORD_LIMIT: Final = 4096


class _RootRoleScope:
    """Read-only native custody of the fixed protected nonce namespace."""

    def __init__(self, run: str) -> None:
        validate_root_role_run(run)
        self.run = run
        self.fds: list[int] = []
        self.edges: list[tuple[int, str, int]] = []
        self.directory: int | None = None
        try:
            current = os.open("/", os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
            self.fds.append(current)
            for name in (None, "scratch", "linux-gate-installed-role", run):
                if name is not None:
                    try:
                        child = os.open(
                            name,
                            os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC,
                            dir_fd=current,
                        )
                    except FileNotFoundError:
                        if name == "scratch":
                            raise InfraError("installed-role native ancestor is absent") from None
                        self.verify()
                        return  # Genuine absence under already verified, held Root ancestors.
                    self.fds.append(child)
                    self.edges.append((current, name, child))
                    current = child
                self.check_directory(current, private=name in ("linux-gate-installed-role", run))
            self.directory = current
            self.verify()
        except BaseException:
            self.close()
            raise

    @staticmethod
    def check_directory(fd: int, *, private: bool) -> None:
        meta = os.fstat(fd)
        if (
            not stat.S_ISDIR(meta.st_mode)
            or (meta.st_uid, meta.st_gid) != (0, 0)
            or meta.st_mode & 0o022
        ):
            raise InfraError("installed-role native ancestor is unsafe")
        if private and stat.S_IMODE(meta.st_mode) != ROOT_ROLE_MODE:
            raise InfraError("installed-role private ancestor mode is unsafe")

    def verify(self) -> None:
        if not self.fds:
            raise InfraError("installed-role ancestor scope is retired")
        self.check_directory(self.fds[0], private=False)
        for parent, name, child in self.edges:
            self.check_directory(child, private=name in ("linux-gate-installed-role", self.run))
            before = os.fstat(child)
            after = os.stat(name, dir_fd=parent, follow_symlinks=False)
            fields = ("st_dev", "st_ino", "st_mode", "st_uid", "st_gid")
            if any(getattr(before, key) != getattr(after, key) for key in fields):
                raise InfraError("installed-role native ancestor changed")

    def close(self) -> None:
        closing, self.fds = self.fds, []
        self.directory = None
        failure: OSError | None = None
        for fd in reversed(closing):
            try:
                os.close(fd)
            except OSError as error:
                failure = failure or error
        if failure is not None:
            raise InfraError("installed-role ancestor retirement is unconfirmed") from failure


def _root_role_remove_marker(
    directory: int,
    fd: int,
    identity: tuple[int, ...],
    raw: bytes,
) -> None:
    """Conditional owned-file retirement only; this primitive grants no Root admission."""
    current = os.stat(ROOT_ROLE_FENCE, dir_fd=directory, follow_symlinks=False)
    fields = (
        "st_dev",
        "st_ino",
        "st_mode",
        "st_uid",
        "st_gid",
        "st_nlink",
        "st_size",
        "st_mtime_ns",
        "st_ctime_ns",
    )
    if (
        tuple(getattr(current, field) for field in fields) != identity
        or tuple(getattr(os.fstat(fd), field) for field in fields) != identity
        or os.pread(fd, len(raw) + 1, 0) != raw
    ):
        raise InfraError("installed-role uncertainty marker changed before retirement")
    os.unlink(ROOT_ROLE_FENCE, dir_fd=directory)
    os.fsync(directory)


class _RootRoleFence:
    """One native Root marker, owned before effects and never cleared by a report bool."""

    def __init__(self, scope: _RootRoleScope, run: str) -> None:
        if os.getresuid() != (0, 0, 0) or scope.directory is None or scope.run != run:
            raise InfraError("installed-role Root marker requires native custody")
        scope.verify()
        self.fd = -1
        self.run = validate_root_role_run(run)
        self.identity: tuple[int, ...] | None = None
        self.raw = _role_canonical({"format": "linux-gate.role-uncertainty.v1", "run": self.run})
        complete = False
        try:
            self.fd = os.open(
                ROOT_ROLE_FENCE,
                os.O_RDWR | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC,
                0o444,
                dir_fd=scope.directory,
            )
            remaining = memoryview(self.raw)
            while remaining:
                written = os.write(self.fd, remaining)
                if written <= 0:
                    raise InfraError("installed-role uncertainty marker write refused")
                remaining = remaining[written:]
            os.fchmod(self.fd, 0o444)
            os.fsync(self.fd)
            os.fsync(scope.directory)
            meta = os.fstat(self.fd)
            if (
                not stat.S_ISREG(meta.st_mode)
                or (meta.st_uid, meta.st_gid) != (0, 0)
                or meta.st_nlink != 1
                or stat.S_IMODE(meta.st_mode) != ROOT_ROLE_FILE_MODE
            ):
                raise InfraError("installed-role uncertainty marker custody refused")
            self.identity = self.stat_identity(meta)
            self.verify(scope)
            complete = True
        finally:
            if not complete:
                self.close()  # A published/partial marker remains present and BUSY.

    @staticmethod
    def stat_identity(meta: os.stat_result) -> tuple[int, ...]:
        return (
            meta.st_dev,
            meta.st_ino,
            meta.st_mode,
            meta.st_uid,
            meta.st_gid,
            meta.st_nlink,
            meta.st_size,
            meta.st_mtime_ns,
            meta.st_ctime_ns,
        )

    def verify(self, scope: _RootRoleScope) -> None:
        if self.fd < 0 or self.identity is None or scope.directory is None:
            raise InfraError("installed-role uncertainty marker is not owned")
        scope.verify()
        meta = os.stat(ROOT_ROLE_FENCE, dir_fd=scope.directory, follow_symlinks=False)
        if (
            self.stat_identity(meta) != self.identity
            or self.stat_identity(os.fstat(self.fd)) != self.identity
            or os.pread(self.fd, len(self.raw) + 1, 0) != self.raw
        ):
            raise InfraError("installed-role uncertainty marker changed")

    def retire(  # noqa: C901, PLR0912 -- Exact original prefix/owner retirement plus fixed Gate DATA proof.
        self, scope: _RootRoleScope, *, metadata: bool = False, gate_read: bool = False
    ) -> None:
        self.verify(scope)
        try:
            os.waitid(os.P_ALL, 0, os.WEXITED | os.WNOHANG | os.WNOWAIT)
        except ChildProcessError:
            pass
        else:
            raise InfraError("installed-role descendants are not proven retired")
        for raw in (
            "/usr/local/lib/trader-vps",
            "/opt/wheels",
            "/opt/bootstrap",
            "/opt/sbox-bootstrap",
            "/run/sbox-local",
            "/run/trader-image-control",
        ):
            try:
                Path(raw).lstat()
            except FileNotFoundError:
                continue
            raise InfraError("installed-role global prefixes are not proven retired")
        if gate_read:
            if scope.directory is None:
                raise InfraError("installed Gate scope retired")
            _root_role_module()._role_gate_data().prove_restored(scope.directory)  # noqa: SLF001 -- Same protected finished DATA helper; no Portal framework.
            try:
                Path("/run/trader-sbox").lstat()
            except FileNotFoundError:
                pass
            else:
                raise InfraError("installed Gate prefix is not proven retired")
        if metadata or gate_read:
            try:
                Path("/run/trader-sbox-channel").lstat()
            except FileNotFoundError:
                pass
            else:
                raise InfraError("installed metadata prefix is not proven retired")
        self.verify(scope)
        if scope.directory is None:
            raise InfraError("installed-role namespace is retired")
        if self.identity is None or scope.run != self.run:
            raise InfraError("installed-role uncertainty marker context changed")
        _root_role_remove_marker(scope.directory, self.fd, self.identity, self.raw)

    def close(self) -> None:
        closing, self.fd = self.fd, -1
        if closing >= 0:
            os.close(closing)


def _root_role_uncertain(record: Mapping[str, Any]) -> bool:
    """The closed nonce fence never treats unsafe or unreadable state as absence."""
    run = record.get("run")
    if type(run) is not str or _ROOT_ROLE_RUN_RE.fullmatch(run) is None:
        return False
    scope: _RootRoleScope | None = None
    uncertain = False
    try:
        scope = _RootRoleScope(run)
        if scope.directory is not None:
            try:
                os.stat(ROOT_ROLE_FENCE, dir_fd=scope.directory, follow_symlinks=False)
            except FileNotFoundError:
                pass
            else:
                uncertain = True  # Present markers, valid OR malformed, always remain BUSY.
        scope.verify()
    except (OSError, InfraError):
        uncertain = True
    finally:
        if scope is not None:
            try:
                scope.close()
            except (OSError, InfraError):
                uncertain = True
    return uncertain


@dataclass(frozen=True, slots=True)
class RouterLock:
    """One run at a time on the router: a flock on ``ROUTER_LOCK_NAME`` under the runs directory,
    held for the life of the run (the inner run of each part inherits it), with the holder's
    record (run name, process id, process group) inside. The kernel drops a flock when its last
    holder dies; a record found under a free flock is a stale lock (a killed or cut run) only when
    its process group has no live process left (otherwise the router is still busy); ``stale``
    names that run."""

    fd: int
    stale: str = ""

    @classmethod
    def acquire(cls, runs: Path, run: str) -> Self:
        """Take the lock for ``run``; raise ``RouterBusyError`` while another run holds it or its
        processes still run."""
        import fcntl  # noqa: PLC0415 - Linux only, router only

        fd = os.open(runs / ROUTER_LOCK_NAME, os.O_RDWR | os.O_CREAT | os.O_CLOEXEC, 0o600)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            holder = _lock_record(fd)
            os.close(fd)
            raise RouterBusyError(holder) from None
        previous = _lock_record(fd)
        if _root_role_uncertain(previous) or group_alive(previous):
            os.close(fd)  # drops the flock again
            raise RouterBusyError(previous)
        os.ftruncate(fd, 0)
        record = {"run": run, "pid": os.getpid(), **owner_record()}
        os.pwrite(fd, json.dumps(record).encode("ascii"), 0)
        os.fsync(fd)
        stale = previous.get("run")
        return cls(fd, stale if isinstance(stale, str) else "")

    def release(self) -> None:
        """Clear the record and drop the flock: a finished run leaves no stale lock."""
        import fcntl  # noqa: PLC0415 - Linux only, router only

        os.ftruncate(self.fd, 0)
        fcntl.flock(self.fd, fcntl.LOCK_UN)
        os.close(self.fd)


def _router_job_release(lock: RouterLock, job: RouterJob) -> None:
    if job.mode == DEPENDENCY_MODE:
        # Keep the actual original PGID record until the whole group is retired.
        # Closing this owner does not LOCK_UN an inherited child's same lock.
        os.close(lock.fd)
    else:
        lock.release()


def _router_job_completed(job: RouterJob, result: Mapping[str, Any]) -> bool:
    if job.mode == DEPENDENCY_MODE:
        return result.get("capture_complete") is True
    return bool(result["complete"])


def _root_role_release(lock: RouterLock, run: str) -> None:
    """An unresolved marker keeps its original record after the native flock is released."""
    import fcntl  # noqa: PLC0415 - governed native Linux only

    if not _root_role_uncertain({"run": validate_root_role_run(run)}):
        lock.release()
        return
    failure: OSError | None = None
    try:
        fcntl.flock(lock.fd, fcntl.LOCK_UN)
    except OSError as error:
        failure = error
    try:
        os.close(lock.fd)
    except OSError as error:
        failure = failure or error
    if failure is not None:
        raise InfraError("installed-role unresolved lock retirement failed") from failure


def remove_stale_run(runs: Path, stale: str, own: str) -> bool:
    """Remove the run directory a dead lock holder left: only a valid run name directly under
    ``runs``, never the run that broke the lock."""
    if not stale or stale == own or _ROUTER_RUN_RE.fullmatch(stale) is None:
        return False
    shutil.rmtree(runs / stale, ignore_errors=True)
    return True


def run_stamp(run: str) -> datetime:
    """The router's UTC time of a run's creation, read from its name (no clock is read)."""
    stamp = validate_run(run)[-_RUN_STAMP_CHARS:]
    return datetime.strptime(f"{stamp}+0000", "%Y%m%dT%H%M%SZ%z")


def sweep_runs(runs: Path, own: str) -> list[str]:
    """Remove the run directories earlier runs left behind (a laptop that crashed or lost the
    router, a mkrun whose answer was lost): valid run names directly under ``runs``, at least
    ``ROUTER_SWEEP_AGE_S`` older than ``own`` by their names and without a live process group;
    never ``own``, never anything else."""
    now = run_stamp(own)
    removed: list[str] = []
    for entry in sorted(runs.iterdir()):
        name = entry.name
        if name == own or _ROUTER_RUN_RE.fullmatch(name) is None:
            continue
        if entry.is_symlink() or not entry.is_dir():
            continue
        try:
            age = (now - run_stamp(name)).total_seconds()
        except ValueError:  # not a real date
            continue
        if age < ROUTER_SWEEP_AGE_S or group_alive(_read_json_object(entry / ROUTER_OWNER)):
            continue
        shutil.rmtree(entry, ignore_errors=True)
        removed.append(name)
    return removed


def check_unpacked(work: Path, files: int) -> dict[str, Any]:
    """The snapshot step of a router run: the unpacked tree holds exactly the ``files`` regular
    files of the pack and nothing else."""
    found = other = 0
    for current, _subdirectories, names in work.walk():
        for name in names:
            if stat.S_ISREG((current / name).lstat().st_mode):
                found += 1
            else:
                other += 1
    ok = found == files and other == 0
    tail = f"unpacked {found} files and {other} other entries; the pack has {files} files"
    return {"exit": 0 if ok else 1, "tail": tail, "files": found, "skipped": other}


def unpack_part(base: Path, part: str, files: int, private: Path) -> dict[str, Any]:
    """The ``tree`` step of a part: a fresh tree from the run's pack in ``<run>/<part>/work`` (no
    leftover of another leg, so its own Hypothesis database under .cache) and HOME and tmp in the
    part's private directory ``<private>/<part>``, which root made empty for it
    (``make_private``)."""
    target = base / validate_part(part)
    try:
        target.mkdir(mode=0o700)
        with tarfile.open(base / ROUTER_PACK) as archive:
            members = [m for m in archive.getmembers() if m.name.split("/")[0] == "work"]
            archive.extractall(target, members=members, filter="data")
        for name in PART_DIRECTORIES:
            (private / part / name).mkdir(mode=0o700)
    except (OSError, tarfile.TarError) as exc:
        return {"exit": 1, "tail": f"the tree of part {part} could not be made: {exc}"}
    return check_unpacked(target / "work", files)


# --- the target: the test container, never the product container ------------------------------


def target_problems(
    hostname: str,
    present: Sequence[str],
    uid: str | None = None,
    *,
    expected: str = ROUTER_TEST_HOSTNAME,
) -> list[str]:
    """Why a target is not the chosen test container (empty when it is): its host name must be
    ``expected``, the chosen target's own (``target_hostname``; ``ROUTER_TEST_HOSTNAME`` for the
    default), the login (``uid`` as the target printed it, when the laptop asks) must be root,
    and no product data (``ROUTER_PROTECTED``; ``present`` names what exists there) may
    exist."""
    if expected not in {name for _host, name in ROUTER_TEST_TARGETS.values()}:
        raise UsageError(f"{expected!r} is not the host name of a router target")
    problems = []
    if hostname != expected:
        problems.append(f"its host name is {hostname!r}, not {expected!r}")
    if uid is not None and uid != str(ROUTER_LOGIN_UID):
        problems.append(
            f"it logged in as uid {uid or '?'}, not root: the runner logs in as root to the "
            "TEST-ONLY image trader-test 0.1.3 (scripts/router_test_image.py), whose sshd lets "
            "root in by key"
        )
    problems += [f"{path} exists there (product data)" for path in present]
    return problems


def this_target_problems(expected: str = ROUTER_TEST_HOSTNAME) -> list[str]:
    """``target_problems`` of the machine this runs on (the router side, before the lock), against
    the host name of the target the job names (``expected``)."""
    present = [path for path in ROUTER_PROTECTED if os.path.lexists(path)]
    return target_problems(socket.gethostname(), present, expected=expected)


# --- root on the router: only what needs it ----------------------------------------------------


def scratch_problem(scratch: Path, owner: int) -> str:
    """Why ``scratch`` cannot hold the UID broker's control directory (empty when it can): it
    must be a real directory of ``owner`` (root on the router) that no one else may write, so
    uid 1000 can neither plant nor replace the broker's socket. The image trader-test 0.1.3 has
    it; an older image of trader-test has none."""
    try:
        status = scratch.lstat()
    except OSError:
        return f"{scratch} does not exist: trader-test does not run the image trader-test 0.1.3"
    if not stat.S_ISDIR(status.st_mode) or status.st_uid != owner or status.st_mode & 0o022:
        return f"{scratch} is not a directory of uid {owner} that only it may write"
    return ""


def _remove_entry(path: Path) -> bool:
    """Remove ``path`` when it exists: a real directory with all it holds (``shutil.rmtree``
    follows no link inside), anything else, a link included, by itself. True when there was
    one."""
    if not os.path.lexists(path):
        return False
    if path.is_dir() and not path.is_symlink():
        shutil.rmtree(path)
    else:
        path.unlink()
    return True


def remove_stale_control(scratch: Path) -> bool:
    """Remove the control directory a killed UID broker left (``ROUTER_CONTROL``; a broker removes
    its own on every stop but SIGKILL). Called only under the lock, after the lock found no live
    process of an earlier run, so no broker is using it. True when there was one."""
    return _remove_entry(scratch / ROUTER_CONTROL)


def make_private(private: Path, parts: Sequence[str], owner: int) -> None:
    """Root, under the lock, where nothing is (``prepare_private`` removed what was): ``private``
    (``ROUTER_PRIVATE``) of root, mode ``ROUTER_PRIVATE_MODE``, and in it each part's fresh,
    empty private directory ``<private>/<part>`` (``router_paths``: its basetemp and reports,
    HOME and TMPDIR) of ``owner`` (uid 1000), mode 0700. /data is uid 1000's, so root opens
    ``private`` without following a link, checks it is the directory it just made and makes the
    parts only through that descriptor: a link planted in /data is never followed, and in
    ``private`` only root may write, so uid 1000 can neither plant nor replace a part's
    directory."""
    names = [validate_part(part) for part in parts]
    private.mkdir(mode=0o700)
    fd = os.open(private, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        status = os.fstat(fd)
        if status.st_uid != os.geteuid() or stat.S_IMODE(status.st_mode) & 0o077:
            raise InfraError(f"{private} is not the directory root just made for the parts")
        os.fchmod(fd, ROUTER_PRIVATE_MODE)
        for name in names:
            os.mkdir(name, mode=0o700, dir_fd=fd)
            os.chown(name, owner, owner, dir_fd=fd, follow_symlinks=False)
    finally:
        os.close(fd)


def prepare_private(private: Path, job: RouterJob, owner: int) -> None:
    """Root, under the lock, after the lock found no live process of an earlier run (so no part
    is using one): remove what an earlier run left at ``private`` (all of it; a link by itself,
    never followed), then make a fresh private directory for each part of ``job``
    (``make_private``)."""
    if _remove_entry(private):
        print(f"removed {private}, which an earlier run left", flush=True)
    make_private(private, [part for part, _part_job in job.parts()], owner)


def clean_scratch(
    runs: Path, scratch: Path, private: Path, run: str, *, e18_run: str = ""
) -> list[str]:
    """``router-clean``: remove what runs leave (all of ``private``, the parts' private
    directories, and a killed UID broker's control directory in the root-owned /scratch; a link
    is removed, never followed) while no run holds the lock, which it takes for that (a stale
    lock is broken and its run directory removed, as router-inner does); while a run holds it,
    they are that run's own and stay (the next run removes what is left). The paths removed."""
    try:
        lock = RouterLock.acquire(runs, run)
    except (RouterBusyError, OSError):
        return []
    try:
        remove_stale_run(runs, lock.stale, run)
        if e18_run:
            _e18_stale_prefix(e18_run)
        left = (private, scratch / ROUTER_CONTROL)
        return [str(path) for path in left if _remove_entry(path)]
    finally:
        lock.release()


def give_pack(pack: Path, uid: int) -> None:
    """Give the uploaded pack (scp wrote it as root) to ``uid``, who unpacks each part's tree
    from it: a regular file only, never through a link."""
    if not stat.S_ISREG(pack.lstat().st_mode):
        raise InfraError(f"{pack} is not a regular file")
    os.chown(pack, uid, uid, follow_symlinks=False)
    pack.chmod(0o600)


def drop_to_tester(uid: int) -> None:
    """The rest of router-inner runs as ``uid``: real and effective uid and gid, no supplementary
    group; root stays only as the saved uid and gid. Every program it starts runs as ``uid``
    alone (execve sets the saved ids to the effective ones, and a process whose ids are all
    non-zero keeps no capability), except the child that starts a part's UID broker
    (``regain_root``). uid 1000 cannot trace router-inner: its permitted capabilities are not
    the tracer's, and changing its effective ids made it non-dumpable."""
    os.setgroups([])
    os.setresgid(uid, uid, ROUTER_LOGIN_UID)
    os.setresuid(uid, uid, ROUTER_LOGIN_UID)
    expected = (uid, uid, ROUTER_LOGIN_UID)
    if os.getresuid() != expected or os.getresgid() != expected or os.getgroups():
        raise InfraError(f"router-inner could not run as uid {uid} without any group")


def regain_root() -> None:
    """In the child that starts a part's UID broker, between fork and exec: root again, from the
    saved ids ``drop_to_tester`` kept. scripts/linux_uid_peer_fixture.py then starts its broker
    and drops the part's inner run to uid 1000 without any group for good."""
    os.setresgid(ROUTER_LOGIN_UID, ROUTER_LOGIN_UID, ROUTER_LOGIN_UID)
    os.setresuid(ROUTER_LOGIN_UID, ROUTER_LOGIN_UID, ROUTER_LOGIN_UID)


# --- one router job ----------------------------------------------------------------------------


def router_child_argv(run: str, key: str, job: RouterJob, part: str) -> list[str]:
    """The inner run of one part in the cached venv (no shell: the pytest arguments are argv
    elements)."""
    paths = router_paths(run, key, part)
    leg = [f"--leg={job.leg}"] if job.mode == "pytest" else []
    return [
        paths.python, "-I", f"{paths.work}/scripts/linux_gate.py", "inner",
        f"--router-run={run}", f"--venv={key}", *leg, job.mode, "--", *job.args,
    ]  # fmt: skip


def router_part_argv(run: str, key: str, job: RouterJob, part: str) -> list[str]:
    """A part's inner run under its own UID broker, as a Docker leg (``uid_fixture_spec``): the
    router's root-owned Python runs scripts/linux_uid_peer_fixture.py from the runner's tree
    (unpacked by root), which starts the broker, drops to uid 1000 without any group for good and
    runs ``router_child_argv``. The broker lives the part's budget plus ``FIXTURE_GRACE_S``."""
    budget = PYTEST_TIMEOUT_S if job.mode == "pytest" else ARM64_TIMEOUT_S
    fixture = f"{ROUTER_RUNS}/{validate_run(run)}/work/{FIXTURE_SCRIPT}"
    if job.mode == "pytest" and _e18_selected(job.args):
        fixture = E18_PREFIX + "/inputs/code/" + FIXTURE_SCRIPT
    return [
        ROUTER_PYTHON, "-I", fixture, f"--lifetime={budget + FIXTURE_GRACE_S}", "--",
        *router_child_argv(run, key, job, part),
    ]  # fmt: skip


ChildRunner = Callable[
    [Sequence[str], Mapping[str, str], Path, Sequence[int]], tuple[int, dict[str, Any] | None, str]
]


def _run_child(
    argv: Sequence[str], environment: Mapping[str, str], cwd: Path, keep_fds: Sequence[int]
) -> tuple[int, dict[str, Any] | None, str]:
    """Run one part (``router_part_argv``; ``keep_fds``: the lock, inherited) as root again for its
    UID broker (``regain_root``), echo its output and keep its result line (printed again, merged)
    and the tail of its output."""
    process = subprocess.Popen(
        list(argv),
        cwd=cwd,
        env=dict(environment),
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        pass_fds=tuple(keep_fds),
        preexec_fn=regain_root,  # noqa: PLW1509 - router-inner has one thread; setres[gu]id only
    )
    last = b""
    tail: list[bytes] = []
    marker = RESULT_MARKER.encode("ascii")
    echo = True
    failure: BaseException | None = None
    try:
        if process.stdout is not None:
            for line in iter(process.stdout.readline, b""):
                if line.startswith(marker):
                    last = line
                    continue
                tail = [*tail[1 - TAIL_LINES :], line]
                if echo:
                    echo = _echo_output(line)
    except BaseException as error:  # noqa: BLE001 -- Preserve the original interruption for rethrow.
        failure = error
    finally:
        try:
            if process.stdout is not None:
                process.stdout.close()
        except BaseException as error:  # noqa: BLE001 -- Attach close failures without losing the primary.
            if failure is None:
                failure = error
            else:
                failure.add_note(f"secondary child pipe close: {type(error).__name__}: {error}")
    if failure is not None:
        raise failure
    code = process.wait()  # Explicit cancellation still reaches the original owner cleanup.
    text = b"".join(tail).decode("utf-8", errors="replace")
    try:
        return code, find_result(last.decode("utf-8", errors="replace")), text
    except ValueError:
        return code, None, text


def _run_parts(
    base: Path,
    job: RouterJob,
    files: int,
    key: str,
    *,
    private: Path,
    child: ChildRunner,
    keep_fds: Sequence[int],
) -> dict[str, Any]:
    """Each part of the job in its own fresh tree: the part's inner run in the cached venv under
    its own UID broker (``router_part_argv``), from the part's directory, with the part's
    environment (its HOME and TMPDIR in its private directory under ``private``); their steps (a
    part's setup step named ``<step>-<part>``) and whether every part reported a result."""
    steps: dict[str, dict[str, Any]] = {}
    complete = True
    about: dict[str, Any] = {}
    for part, part_job in job.parts():
        steps[f"tree-{part}"] = unpack_part(base, part, files, private)
        if steps[f"tree-{part}"]["exit"] != 0:
            complete = False
            continue
        argv = router_part_argv(base.name, key, part_job, part)
        environment = child_environment({}, paths=router_paths(base.name, key, part))
        code, inner, tail = child(argv, environment, base / part, keep_fds)
        if inner is None:
            failure = tail or "the inner run printed no result"
            steps[f"inner-{part}"] = {"exit": code or EXIT_RED, "tail": failure}
            complete = False
            continue
        for name, outcome in inner.get("steps", {}).items():
            steps[f"{name}-{part}" if name in PART_SETUP else name] = outcome
        fields = {name: value for name, value in inner.items() if name != "steps"}
        rss = max(about.get("max_rss_kib", 0), fields.get("max_rss_kib", 0))
        about = {**fields, **about, "max_rss_kib": rss}
    return {**about, "steps": steps, "complete": complete}


def _router_job(  # noqa: PLR0913 -- Preserve original ports plus the fixed protected work path.
    base: Path,
    loaded: tuple[RouterJob, int, str],
    *,
    venvs: Path,
    private: Path,
    build: Callable[[Path, Path, Mapping[str, str]], tuple[int, str]],
    child: ChildRunner,
    keep_fds: Sequence[int] = (),
    protected_work: Path | None = None,
) -> dict[str, Any]:
    job, files, key = loaded
    work = protected_work if protected_work is not None else base / "work"
    for name in ("home", "tmp"):
        (base / name).mkdir(mode=0o700, exist_ok=True)
    steps: dict[str, dict[str, Any]] = {"snapshot": check_unpacked(work, files)}
    result: dict[str, Any] = {"steps": steps, "complete": False, "router": {"run": base.name}}
    if steps["snapshot"]["exit"] != 0:
        return result
    if job.root_control:
        return {
            **_router_root_control(base, job, files, child, keep_fds, steps),
            "router": result["router"],
        }
    if job.mode == DEPENDENCY_MODE:
        return _dependency_router_job(base, work, job, child, keep_fds, steps)
    if venv_key(work) != key:
        steps["venv"] = {"exit": 1, "tail": "the locks of the snapshot do not give the job's key"}
        return result
    environment = {"PATH": ROUTER_SYSTEM_PATH, "HOME": str(base / "home"), "LANG": "C.UTF-8",
                   "TMPDIR": str(base / "tmp")}  # fmt: skip
    python = sys.version.split()[0]
    steps["venv"] = ensure_venv(venvs, key, python, lambda target: build(target, work, environment))
    if steps["venv"]["exit"] != 0:
        return result
    parts = _run_parts(base, job, files, key, private=private, child=child, keep_fds=keep_fds)
    return {**parts, "steps": {**steps, **parts["steps"]}, "router": result["router"]}


@dataclass(frozen=True, slots=True)
class RouterSide:
    """Where router-inner works and who it is: the router's own paths and ids by default; the
    tests give their own directories and uid, and fakes for the venv build, the parts, the target
    check and the drop to the test uid."""

    runs: Path = Path(ROUTER_RUNS)
    venvs: Path = Path(ROUTER_VENVS)
    scratch: Path = Path(ROUTER_SCRATCH)
    private: Path = Path(ROUTER_PRIVATE)
    uid: int = ROUTER_LOGIN_UID  # router-inner starts as this uid (root on the router)
    tester: int = ROUTER_UID  # and goes on as this one
    build: Callable[[Path, Path, Mapping[str, str]], tuple[int, str]] = _build_venv
    child: ChildRunner = _run_child
    target: Callable[[str], list[str]] = this_target_problems  # given the expected host name
    drop: Callable[[int], None] = drop_to_tester


def router_inner_main(
    run: str,
    side: RouterSide | None = None,
    *,
    e18_inputs: tuple[dict[str, bytes], dict[str, bytes], bytes] | None = None,
) -> int:
    """The router side of a router job (``router-inner --run R``), started as root by the
    router's own Python under ionice and nice: read the job (it names the target the laptop aimed
    at), refuse any machine but that test container (``target`` with the target's own host name,
    ``target_hostname``) and a test container without the image's root-owned /scratch
    (``scratch_problem``), record the run's process group, take the lock (refused while another
    run holds it or its processes still run; a stale lock is broken and its run directory
    removed), remove the run directories earlier runs left and the control directory a killed UID
    broker left, make each part's private directory for uid 1000 in /data/s on the local disk
    (``prepare_private``), give the pack to uid 1000 and go on as uid 1000
    (``drop_to_tester``): check the unpacked snapshot, make or reuse the cached venv, run each
    part in its own fresh tree under its own UID broker, write ``result.json`` and print its
    result line."""
    side = side or RouterSide()
    base = side.runs / validate_run(run)
    if os.getuid() != side.uid:
        print(f"router-inner starts as uid {side.uid} (root: the UID broker of each part needs "
              f"it), this is uid {os.getuid()}", flush=True)  # fmt: skip
        return EXIT_INFRA
    loaded = (
        _loaded_job(json.loads(e18_inputs[2]))
        if e18_inputs is not None
        else load_job(base / ROUTER_JOB)
    )  # a read only: nothing is made before the checks
    problem = scratch_problem(side.scratch, side.uid)
    refused = [*side.target(target_hostname(loaded[0].target)), *([problem] if problem else [])]
    if refused:
        print(TARGET_REFUSED + "; ".join(refused), flush=True)
        return EXIT_INFRA
    _write_json(base / ROUTER_OWNER, owner_record())
    try:
        lock = RouterLock.acquire(side.runs, run)
    except RouterBusyError as busy:
        print(BUSY_MARKER + json.dumps(busy.holder), flush=True)
        return ROUTER_BUSY_EXIT
    capsule = None
    try:
        if remove_stale_run(side.runs, lock.stale, run):
            print(f"broke the stale lock of run {lock.stale}; removed its directory", flush=True)
        swept = sweep_runs(side.runs, run)
        if swept:
            print(f"removed run directories earlier runs left: {', '.join(swept)}", flush=True)
        if remove_stale_control(side.scratch):
            print(f"removed {side.scratch / ROUTER_CONTROL}, which a killed UID broker left",
                  flush=True)  # fmt: skip
        if e18_inputs is not None:
            if lock.stale:
                _e18_stale_prefix(lock.stale)
            source, wheels, _captured_job = e18_inputs
            capsule = _e18_module().e18_prepare(source, wheels, ROUTER_BUDGETS[loaded[0].mode], run)
        prepare_private(side.private, loaded[0], side.tester)
        give_pack(base / ROUTER_PACK, side.tester)
        side.drop(side.tester)
        result = _router_job(
            base, loaded, venvs=side.venvs, private=side.private, build=side.build,
            child=side.child, keep_fds=(lock.fd,),
            protected_work=Path(E18_PREFIX) / "inputs/code" if capsule is not None else None,
        )  # fmt: skip
        result["router"] |= {"stale_lock": lock.stale, "swept": swept}
    finally:
        try:
            if capsule is not None:
                regain_root()
                try:
                    capsule.close()
                finally:
                    side.drop(side.tester)
        finally:
            _router_job_release(lock, loaded[0])
    _write_json(base / ROUTER_RESULT, result)
    with suppress(BrokenPipeError):
        print("\n" + RESULT_MARKER + json.dumps(result), flush=True)
    return EXIT_GREEN if _router_job_completed(loaded[0], result) else EXIT_INFRA


def router_clean_main(  # noqa: PLR0913 -- Original cleanup ports plus exact expected transport owner/job.
    run: str,
    *,
    runs: Path | None = None,
    scratch: Path | None = None,
    private: Path | None = None,
    grace_s: int = ROUTER_STOP_GRACE_S,
    e18: bool = False,
    expected_owner: Mapping[str, int] | None = None,
    expected_job_sha256: str = "",
) -> int:
    """``router-clean``: stop what still runs of a run (its process group, ``stop_group``), then
    remove its directory and, while no run holds the lock, what runs left in /data/s and /scratch
    (``clean_scratch``). The laptop calls it after every run: on success, on failure, after
    Ctrl-C or a lost connection (ssh runs without a terminal, so nothing else would stop it)."""
    runs = runs or Path(ROUTER_RUNS)
    scratch = scratch or Path(ROUTER_SCRATCH)
    private = private or Path(ROUTER_PRIVATE)
    base = runs / validate_run(run)
    if expected_owner is not None:
        current = _read_json_object(base / ROUTER_OWNER)
        if (
            set(expected_owner) != {"pgid", "leader_start"}
            or any(type(v) is not int or v <= 0 for v in expected_owner.values())
            or expected_owner["pgid"] <= 1
            or current != dict(expected_owner)
            or group_alive(current)
            or re.fullmatch(r"[0-9a-f]{64}", expected_job_sha256) is None
            or hashlib.sha256((base / ROUTER_JOB).read_bytes()).hexdigest() != expected_job_sha256
        ):
            print("original transport completion owner/job is foreign, changing or active")
            return EXIT_INFRA
    original_owner = _read_json_object(base / ROUTER_OWNER)
    if stop_group(original_owner, grace_s):
        print(f"stopped the processes of run {run}", flush=True)
    if group_alive(original_owner):
        print("original owned router group remains live; preserved its run directory", flush=True)
        return EXIT_INFRA
    shutil.rmtree(base, ignore_errors=True)
    removed = (
        clean_scratch(runs, scratch, private, run, e18_run=run)
        if e18
        else clean_scratch(runs, scratch, private, run)
    )
    if removed:
        print(f"removed what runs left: {', '.join(removed)}", flush=True)
    if e18 and Path(E18_PREFIX).exists():
        owner = json.loads(_e18_module()._role_source_data(Path(E18_PREFIX) / "owner.json"))  # noqa: SLF001 -- Existing protected resource reader.
        if owner == {"format": "si5-e18-inputs.v1", "run": run}:
            print("E18 owned input prefix retirement is unconfirmed", flush=True)
            return EXIT_INFRA
    if base.exists():
        print(f"{base} could not be removed", flush=True)
        return EXIT_INFRA
    return EXIT_GREEN


# --- the laptop side ----------------------------------------------------------------------------


def openssh_tool(
    name: str, *, windows: bool | None = None, environ: Mapping[str, str] | None = None
) -> str:
    """``ssh`` or ``scp`` to run: on Windows the System32 OpenSSH build when it exists (a copy of
    scripts/sync_state.openssh_tool; only that build reaches the Windows ssh-agent)."""
    if not (os.name == "nt" if windows is None else windows):
        return name
    environment = os.environ if environ is None else environ
    for variable in SYSTEM_ROOT_NAMES:
        root = environment.get(variable)
        if root:
            candidate = Path(root).joinpath(*WINDOWS_OPENSSH_DIR, f"{name}.exe")
            if candidate.is_file():
                return str(candidate)
    return name


def _address(host: str) -> str:
    """The host part of ``user@host`` (host names compare without case)."""
    return host.rpartition("@")[2].lower()


@dataclass(frozen=True, slots=True)
class RouterTarget:
    """Where the router runs go: ``user@host``, the SSH port, the key file ("" = the agent) and the
    target's name in the closed selector ``ROUTER_TEST_TARGETS``, whose host name the container
    must answer (``hostname``). Every target is exactly its fixed literal root login on port 22
    (Root, 2026-11-09): no other host, port, case, spelling or DNS alias is authority, and no
    target is the product container (``ROUTER_PRODUCT_HOSTS``)."""

    host: str = ROUTER_TEST_HOST
    port: int = ROUTER_DEFAULT_PORT
    identity: str = ""
    name: str = ROUTER_DEFAULT_TARGET

    def __post_init__(self) -> None:
        """Refuse a target outside the closed selector, on the product container or not literal."""
        literal = ROUTER_TEST_TARGETS[validate_target(self.name)][0]
        if not isinstance(self.host, str):
            raise UsageError(f"router target {self.name} needs its literal login {literal}")
        if _address(self.host) in ROUTER_PRODUCT_HOSTS:
            raise UsageError(f"{self.host} is the product container: it is never a test target")
        if self.host != literal or type(self.port) is not int or self.port != ROUTER_DEFAULT_PORT:
            raise UsageError(
                f"router target {self.name} is exactly {literal} on port {ROUTER_DEFAULT_PORT}, "
                f"never {self.host!r} on port {self.port!r}"
            )

    @property
    def hostname(self) -> str:
        """The host name this target's test container must answer."""
        return target_hostname(self.name)


def router_target(
    manifest: Path = ROUTER_MANIFEST,
    home: Path | None = None,
    *,
    name: str = ROUTER_DEFAULT_TARGET,
) -> RouterTarget:
    """The test container of target ``name`` (``ROUTER_TEST_TARGETS``) with the shared
    ``identity`` of the deploy manifest of scripts/sync_state.py. Every target is its fixed
    literal root login on port 22. The manifest's ``test_host`` and ``test_port``, when present,
    are exact assertions of the DEFAULT container only (``ROUTER_TEST_HOST``, port 22), checked
    for every selector value: any other value (another host, port, spelling, alias or type) is
    refused, never followed, and a valid default assertion never refuses test2 or test3. The
    manifest's ``host`` (the product container) is never read. An invalid manifest is refused."""
    name = validate_target(name)
    try:
        document = json.loads(manifest.read_text(encoding="utf-8"))
    except FileNotFoundError:
        document = {}
    except (OSError, ValueError) as exc:
        raise InfraError(f"the router manifest {shown(manifest)} cannot be read: {exc}") from exc
    if not isinstance(document, dict):
        raise InfraError(f"the router manifest {shown(manifest)} is not an object")
    for key, literal in (("test_host", ROUTER_TEST_HOST), ("test_port", ROUTER_DEFAULT_PORT)):
        if key in document and (
            type(document[key]) is not type(literal) or document[key] != literal
        ):
            raise InfraError(
                f"the router manifest {shown(manifest)} names {key} {document[key]!r}; only the "
                f"fixed default {literal!r} is accepted there, and it moves no target"
            )
    host, port = ROUTER_TEST_TARGETS[name][0], ROUTER_DEFAULT_PORT
    identity = document.get("identity", "")
    if not isinstance(identity, str):
        raise InfraError("the router manifest's identity is not a path")
    if identity.startswith("~/"):
        identity = str((home or Path.home()).joinpath(*identity[2:].split("/")))
    return RouterTarget(host, port, identity, name)


def router_lock(target: RouterTarget) -> str:
    """Where the one-run-at-a-time lock of ``target`` lives: ``ROUTER_LOCK_NAME`` under
    ``ROUTER_RUNS`` in that test container's own /data (``RouterLock``; its venv cache under
    ``ROUTER_VENVS`` is its own as well). The laptop holds no lock of its own: two runs on one
    target meet at this one lock (the second is refused as busy), runs on two targets never share
    one (their literal addresses differ, and the default may not take another's)."""
    return f"{target.host}:{ROUTER_RUNS}/{ROUTER_LOCK_NAME}"


def target_record(target: RouterTarget) -> dict[str, str]:
    """The target a run went to, as its summary names it: the selector value, the host name its
    container answered (``check_target`` refuses any other), its login and its lock."""
    return {
        "name": target.name,
        "hostname": target.hostname,
        "host": target.host,
        "lock": router_lock(target),
    }


def target_note(target: RouterTarget) -> str:
    """The target in a verdict line (the receipt keeps those lines)."""
    return f"target {target.name} ({target.hostname} at {target.host})"


def _identity_options(target: RouterTarget) -> list[str]:
    return ["-i", target.identity] if target.identity else []


def ssh_argv(target: RouterTarget, tool: str, command: str) -> list[str]:
    """``ssh`` with the key, the port and the batch options; ``--`` ends the options."""
    return [
        tool, *_identity_options(target), "-p", str(target.port), *SSH_OPTIONS, "--",
        target.host, command,
    ]  # fmt: skip


def scp_argv(target: RouterTarget, tool: str, source: str, destination: str) -> list[str]:
    """``scp`` with the key, the port and the batch options. The local side is always
    ``./<name>`` in the working directory of the call: a drive letter is never read as a host."""
    return [
        tool, *_identity_options(target), "-P", str(target.port), *SSH_OPTIONS, "--",
        source, destination,
    ]  # fmt: skip


def remote_command(command: str) -> str:
    """``command`` with the system PATH (``ROUTER_SYSTEM_PATH``): root never runs a program from a
    directory another user may write, whatever PATH the login gave (``RouterLink.remote``)."""
    return f"export PATH={ROUTER_SYSTEM_PATH} && {command}"


def target_command() -> str:
    """Print ``TARGET_MARKER``, the target's host name, the uid of the login and every path of
    ``ROUTER_PROTECTED`` that exists there, on one line (fixed text; it creates nothing)."""
    paths = " ".join(ROUTER_PROTECTED)
    return (
        f"printf '%s%s %s' '{TARGET_MARKER}' \"$(uname -n)\" \"$(id -u)\"; for p in {paths}; do "
        f'if [ -e "$p" ] || [ -L "$p" ]; then printf \' %s\' "$p"; fi; done; printf \'\\n\''
    )


def target_answer_problems(
    code: int, output: str, *, expected: str = ROUTER_TEST_HOSTNAME
) -> list[str]:
    """Why the answer to ``target_command`` does not show the chosen test container (host name
    ``expected``) with a root login (empty when it does): its last marker line names the host, the
    login's uid and the product data present (ssh's own notices may come before or after it)."""
    if code == 0:
        for line in reversed(output.splitlines()):
            if line.startswith(TARGET_MARKER):
                fields = line.removeprefix(TARGET_MARKER).split()
                host, uid = [*fields, "", ""][:2]
                return target_problems(host, fields[2:], uid, expected=expected)
    return [f"it did not answer the target check (exit {code}): {_tail(output)[-300:]}"]


_ROLE_REUSE_HEAD: Final = "9d6c2484cb98eb67ac12de05b250352c95a39416"
_ROLE_PACKET_SHA: Final = "fda22f010203f5829cf5565b52506453b43ad1f044007bedb24552d2f0ec9fdd"
_ROLE_REUSE_INPUT_COUNT: Final = 156
_ROLE_ARM_WHEELS: Final = {
    "cffi-2.1.1-cp314-cp314-manylinux2014_aarch64.manylinux_2_17_aarch64.whl": (
        "58acb8ab8e295e6c5ea12f888cbb13cf21511ef2a3303a23f4325c29d17fe5c1"
    ),
    "cryptography-50.0.2-cp311-abi3-manylinux_2_34_aarch64.whl": (
        "87e9ce85beb6b328ba370cc6e6aea483c92617b4c95b1d33a49297eb662bfb04"
    ),
    "pycparser-3.0-py3-none-any.whl": (
        "b727414169a36b7d524c1c3e31839a521725078d7b2ff038656844266160a992"
    ),
    "websockets-17.2-cp314-cp314-manylinux2014_aarch64"
    ".manylinux_2_17_aarch64.manylinux_2_28_aarch64.whl": (
        "c63ff5a21f26bd0e6a8464b53fadbe174825c8718ac14180df45665eaacdb6af"
    ),
}


def _role_git_bytes(*arguments: str) -> bytes:
    """Host-side immutable Git inputs only; never used by the privileged native case."""
    try:
        return subprocess.run(
            ["git", "-C", str(ROOT), *arguments],
            check=True,
            capture_output=True,
        ).stdout
    except (OSError, subprocess.CalledProcessError) as error:
        raise InfraError("installed-role Git input unavailable") from error


def _role_host_artifact(path: Path, limit: int) -> bytes:
    """Known public fixture files only; refuse links and changing local artifact bytes."""
    if sys.platform == "win32":
        reader, head = _role_windows_artifact_reader()
        try:
            reader._directory(path.parent)  # noqa: SLF001 - exact captured B10 input guard
            data = reader._read(path, limit)  # noqa: SLF001 - exact captured B10 native reader
        except (OSError, ValueError) as error:
            raise InfraError("installed-role artifact identity refused") from error
        if not data:
            raise InfraError("installed-role artifact identity refused")
        if _role_git_bytes("rev-parse", "HEAD").decode("ascii").strip() != head:
            raise InfraError("installed-role reader Git identity changed")
        return cast("bytes", data)
    before = path.lstat()
    if not stat.S_ISREG(before.st_mode) or before.st_nlink != 1 or not 0 < before.st_size <= limit:
        raise InfraError("installed-role artifact identity refused")
    fields = ("st_dev", "st_ino", "st_mode", "st_nlink", "st_size", "st_mtime_ns", "st_ctime_ns")
    with path.open("rb") as stream:
        # Compare the opened object BEFORE reading; a swapped leaf is not its old artifact.
        opened = os.fstat(stream.fileno())
        if any(getattr(before, key) != getattr(opened, key) for key in fields):
            raise InfraError("installed-role artifact changed before capture")
        data = stream.read(limit + 1)
        after = os.fstat(stream.fileno())
    current = path.lstat()
    if len(data) != before.st_size or any(
        getattr(before, key) != getattr(state, key) for state in (after, current) for key in fields
    ):
        raise InfraError("installed-role artifact changed during capture")
    return data


def _role_reused_artifacts(source: Mapping[str, bytes], cache: Path) -> dict[str, bytes]:
    """Reuse the reviewed actual producer, without rebuild, resolution or native retest.

    All 153 package inputs plus the builder, verifier and lock must still equal
    the original immutable producer commit. A future package change refuses this
    fixed retained cohort instead of laundering an old wheel onto new source.
    """
    inputs = {name for name in source if name.startswith("src/trader_safebox/")} | {
        "scripts/deploy/build_sbox_bootstrap.py",
        "deploy/router/release_manifest.py",
        "deps/locks/safebox.lock",
    }
    if len(inputs) != _ROLE_REUSE_INPUT_COUNT:
        raise InfraError("installed-role retained producer input cohort changed")
    for name in sorted(inputs):
        if source.get(name) != _role_git_bytes("show", _ROLE_REUSE_HEAD + ":" + name):
            raise InfraError("installed-role retained producer input changed")
    packet = cache / "p6-full-closure/sbox-role-installed-cohort-20261106/packet-9d6-actual-v1"
    raw = _role_host_artifact(packet / "ARTIFACT_PACKET.json", 2 * 1024 * 1024)
    if hashlib.sha256(raw).hexdigest() != _ROLE_PACKET_SHA:
        raise InfraError("installed-role retained producer record changed")
    record = json.loads(raw)
    artifacts: dict[str, bytes] = {}
    for name in ("safebox.lock", "source.json", "trader_safebox_bootstrap-0-py3-none-any.whl"):
        data = _role_host_artifact(packet / name, 32 * 1024 * 1024)
        row = record["files"][name]
        if len(data) != row["size"] or hashlib.sha256(data).hexdigest() != row["sha256"]:
            raise InfraError("installed-role retained producer artifact changed")
        artifacts[name] = data
    if artifacts["safebox.lock"] != source["deps/locks/safebox.lock"]:
        raise InfraError("installed-role native dependency lock changed")
    wheels = (
        cache
        / "p6-full-closure/image-context-v1/actual-arm-context-7b556-metadata32/safe-box-wheels"
    )
    for name, digest in _ROLE_ARM_WHEELS.items():
        data = _role_host_artifact(wheels / name, 32 * 1024 * 1024)
        if (
            hashlib.sha256(data).hexdigest() != digest
            or digest.encode("ascii") not in artifacts["safebox.lock"]
        ):
            raise InfraError("installed-role retained ARM wheel changed")
        artifacts[name] = data
    return artifacts


def _role_packet_files(
    record: Mapping[str, Any], packet: Path, source: Mapping[str, bytes], *, metadata: bool = False
) -> dict[str, bytes]:
    expected_names = {"safebox.lock", "source.json", "trader_safebox_bootstrap-0-py3-none-any.whl"}
    expected_names.update(_ROLE_ARM_WHEELS)
    if metadata:
        expected_names.add("core-builder-subsets.json")
    rows = record["files"]
    if type(rows) is not dict or set(rows) != expected_names:
        raise InfraError("installed-role current producer flat payload refused")
    artifacts: dict[str, bytes] = {}
    for name in sorted(expected_names):
        row = rows[name]
        if (
            type(row) is not dict
            or set(row) != {"sha256", "size"}
            or type(row["size"]) is not int
            or row["size"] <= 0
            or type(row["sha256"]) is not str
            or re.fullmatch(r"[0-9a-f]{64}", row["sha256"]) is None
        ):
            raise InfraError("installed-role current artifact row refused")
        data = _role_host_artifact(packet / name, 32 * 1024 * 1024)
        if len(data) != row["size"] or hashlib.sha256(data).hexdigest() != row["sha256"]:
            raise InfraError("installed-role current artifact bytes changed")
        artifacts[name] = data
    if artifacts["safebox.lock"] != source["deps/locks/safebox.lock"]:
        raise InfraError("installed-role current dependency lock changed")
    return artifacts


_ROLE_HELPER_IMPORTS: Final = {
    "scripts/deploy/build_image_context.py": (
        "_role_context_reader",
        frozenset(
            {
                "__future__",
                "argparse",
                "ast",
                "ctypes",
                "ctypes._layout",
                "errno",
                "json",
                "os",
                "re",
                "shutil",
                "stat",
                "sys",
                "tempfile",
                "pathlib",
                "typing",
                "collections.abc",
                "msvcrt",
            }
        ),
    ),
    "scripts/deploy/build_sbox_bootstrap.py": (
        "_role_pure_builder",
        frozenset(
            {
                "__future__",
                "base64",
                "collections.abc",
                "csv",
                "hashlib",
                "io",
                "json",
                "typing",
                "zipfile",
            }
        ),
    ),
    "deploy/router/release_manifest.py": (
        "_role_wheel_verifier",
        frozenset(
            {
                "__future__",
                "base64",
                "collections.abc",
                "csv",
                "dataclasses",
                "datetime",
                "email.message",
                "email.parser",
                "hashlib",
                "io",
                "itertools",
                "json",
                "re",
                "stat",
                "typing",
                "zipfile",
                "zlib",
            }
        ),
    ),
}


def _role_captured_helper(
    relative: str, data: bytes, *, dependencies: Mapping[str, ModuleType] | None = None
) -> ModuleType:
    """Execute the already captured helper bytes, never a path or timestamp pyc.

    The audited helpers have only this fixed stdlib or captured dependency closure. This is
    execution provenance, not a sandbox or permission to execute caller code.
    """
    if relative not in _ROLE_HELPER_IMPORTS or type(data) is not bytes:
        raise InfraError("installed-role captured helper refused")
    name, imports = _ROLE_HELPER_IMPORTS[relative]
    logical_name = "<captured:" + relative + ">"
    code = compile(data, logical_name, "exec", dont_inherit=True)
    module = ModuleType(name)
    module.__file__ = logical_name
    module.__package__ = "_role_captured"

    def owned_import(
        imported: str,
        namespace: dict[str, Any] | None = None,
        local_namespace: dict[str, Any] | None = None,
        fromlist: Sequence[str] = (),
        level: int = 0,
    ) -> ModuleType:
        if relative == "scripts/deploy/build_image_context.py" and not level:
            if imported == "deploy.router" and tuple(fromlist) == ("release_manifest",):
                if dependencies is None or set(dependencies) != {
                    "deploy.router.release_manifest",
                    "scripts.deploy.build_sbox_bootstrap",
                }:
                    raise InfraError("installed-role captured helper dependency refused")
                package = ModuleType("_role_captured_router")
                package.__dict__["release_manifest"] = dependencies[
                    "deploy.router.release_manifest"
                ]
                return package
            if imported == "scripts.deploy.build_sbox_bootstrap" and tuple(fromlist) == (
                "WHEEL_NAME",
                "distribution",
            ):
                if dependencies is None or set(dependencies) != {
                    "deploy.router.release_manifest",
                    "scripts.deploy.build_sbox_bootstrap",
                }:
                    raise InfraError("installed-role captured helper dependency refused")
                return dependencies[imported]
        if level or imported not in imports:
            raise InfraError("installed-role captured helper dependency refused")
        return builtins.__import__(imported, namespace, local_namespace, fromlist, level)

    module.__dict__["__builtins__"] = {**vars(builtins), "__import__": owned_import}
    registered = name in sys.modules
    previous = sys.modules.get(name)
    sys.modules[name] = module  # dataclasses resolves only this exact fresh namespace.
    try:
        exec(code, module.__dict__)  # noqa: S102 - exact captured audited helper bytes only
    finally:
        if registered:
            sys.modules[name] = cast("ModuleType", previous)
        else:
            sys.modules.pop(name, None)
    return module


def _role_windows_artifact_reader() -> tuple[ModuleType, str]:
    """Fresh committed B10 reader and its exact captured two-module dependency closure."""
    head = _role_git_bytes("rev-parse", "HEAD").decode("ascii").strip()
    if re.fullmatch(r"[0-9a-f]{40}", head) is None:
        raise InfraError("installed-role reader Git identity refused")
    relatives = (
        "scripts/deploy/build_sbox_bootstrap.py",
        "deploy/router/release_manifest.py",
        "scripts/deploy/build_image_context.py",
    )
    captured = {name: _role_git_bytes("show", head + ":" + name) for name in relatives}
    builder = _role_captured_helper(relatives[0], captured[relatives[0]])
    verifier = _role_captured_helper(relatives[1], captured[relatives[1]])
    reader = _role_captured_helper(
        relatives[2],
        captured[relatives[2]],
        dependencies={
            "scripts.deploy.build_sbox_bootstrap": builder,
            "deploy.router.release_manifest": verifier,
        },
    )
    if _role_git_bytes("rev-parse", "HEAD").decode("ascii").strip() != head:
        raise InfraError("installed-role reader Git identity changed")
    return reader, head


def _role_verify_distributions(source: Mapping[str, bytes], artifacts: Mapping[str, bytes]) -> None:
    # Only these two captured, audited, data-only modules may validate distributions.
    builder = _role_captured_helper(
        "scripts/deploy/build_sbox_bootstrap.py", source["scripts/deploy/build_sbox_bootstrap.py"]
    )
    verifier = _role_captured_helper(
        "deploy/router/release_manifest.py", source["deploy/router/release_manifest.py"]
    )
    wheel, census = builder.distribution(source)
    pure = "trader_safebox_bootstrap-0-py3-none-any.whl"
    if artifacts[pure] != wheel or artifacts["source.json"] != census:
        raise InfraError("installed-role pure distribution differs from captured source")
    target = verifier.Target("cp314", "manylinux_2_41_aarch64")
    for name in (pure, *_ROLE_ARM_WHEELS):
        verifier.inspect_wheel(name, artifacts[name], target)
    for name, digest in _ROLE_ARM_WHEELS.items():
        if (
            hashlib.sha256(artifacts[name]).hexdigest() != digest
            or digest.encode("ascii") not in artifacts["safebox.lock"]
        ):
            raise InfraError("installed-role retained ARM dependency changed")


def _role_record_pairs(items: list[tuple[str, Any]]) -> dict[str, Any]:
    record: dict[str, Any] = {}
    for key, value in items:
        if key in record:
            raise InfraError("installed-role duplicate producer field refused")
        record[key] = value
    return record


def _role_metadata_artifact(source: Mapping[str, bytes]) -> bytes:
    """Invoke only the actual captured original public DATA builder and dependencies."""
    builder = _role_captured_helper(
        "scripts/deploy/build_sbox_bootstrap.py", source["scripts/deploy/build_sbox_bootstrap.py"]
    )
    verifier = _role_captured_helper(
        "deploy/router/release_manifest.py", source["deploy/router/release_manifest.py"]
    )
    context = _role_captured_helper(
        "scripts/deploy/build_image_context.py",
        source["scripts/deploy/build_image_context.py"],
        dependencies={
            "scripts.deploy.build_sbox_bootstrap": builder,
            "deploy.router.release_manifest": verifier,
        },
    )
    result = context.core_builder_subsets(source)
    if type(result) is not bytes:
        raise InfraError("installed metadata original builder result refused")
    return result


def _role_fresh_artifacts(  # noqa: C901, PLR0912 -- Closed original packet plus fixed metadata extension.
    source: Mapping[str, bytes], cache: Path, *, metadata: bool = False, packet: Path | None = None
) -> dict[str, bytes]:
    """Validate fixed current producer DATA; no installation or approval is inferred."""
    if packet is None:
        packet = cache / (
            "p6-full-closure/sbox-role-installed-cohort-20261106/"
            + ("packet-arm-metadata-current-v1" if metadata else "packet-arm-namespace-current-v1")
        )
    raw = _role_host_artifact(packet / "ARTIFACT_PACKET.json", 2 * 1024 * 1024)
    record = json.loads(raw, object_pairs_hook=_role_record_pairs)
    keys = {
        "format",
        "source_head",
        "source_zip_sha256",
        "source_inventory_sha256",
        "source_files",
        "inputs",
        "target",
        "files",
    }
    if (
        type(record) is not dict
        or set(record) != keys
        or record["format"] != "trader.sbox-role-artifacts.v2"
        or record["target"] != {"python": "cp314", "platform": "manylinux_2_41_aarch64"}
    ):
        raise InfraError("installed-role current producer grammar refused")
    head = _role_git_bytes("rev-parse", "HEAD").decode("ascii").strip()
    archive = _role_git_bytes("archive", "--format=zip", head)
    original: dict[str, bytes] = {}
    with zipfile.ZipFile(io.BytesIO(archive)) as frozen:
        for member in frozen.infolist():
            if member.is_dir():
                continue
            name = member.filename
            if (
                name in original
                or name.startswith("/")
                or "\\" in name
                or any(part in {"", ".", ".."} for part in name.split("/"))
                or stat.S_ISLNK(member.external_attr >> 16)
            ):
                raise InfraError("installed-role original source archive refused")
            original[name] = frozen.read(member)
    captured = {name: data for name, data in original.items() if snapshot_refusal(name) is None}
    if captured != source:
        raise InfraError("installed-role current source is not the exact committed snapshot")
    inventory = {
        "head": head,
        "files": {name: hashlib.sha256(data).hexdigest() for name, data in original.items()},
        "archive_sha256": hashlib.sha256(archive).hexdigest(),
    }
    inventory_sha = hashlib.sha256(json.dumps(inventory, indent=2).encode("utf-8")).hexdigest()
    if (
        record["source_head"] != head
        or record["source_zip_sha256"] != inventory["archive_sha256"]
        or record["source_inventory_sha256"] != inventory_sha
        or type(record["source_files"]) is not int
        or record["source_files"] != len(original)
    ):
        raise InfraError("installed-role current producer source binding refused")
    names = {name for name in source if name.startswith("src/trader_safebox/")} | {
        "scripts/deploy/build_sbox_bootstrap.py",
        "deploy/router/release_manifest.py",
        "deps/locks/safebox.lock",
    }
    if metadata:
        names.update(
            {
                "scripts/deploy/build_image_context.py",
                *[
                    "src/trader/adapters/" + venue + "/trade_endpoints.py"
                    for venue in ("binance", "bybit", "okx")
                ],
            }
        )
    inputs = {name: hashlib.sha256(source[name]).hexdigest() for name in sorted(names)}
    if record["inputs"] != inputs:
        raise InfraError("installed-role current producer input census refused")
    artifacts = _role_packet_files(record, packet, source, metadata=metadata)
    _role_verify_distributions(
        source,
        {name: data for name, data in artifacts.items() if name != "core-builder-subsets.json"},
    )
    if metadata:
        expected = _role_metadata_artifact(source)
        if artifacts["core-builder-subsets.json"] != expected:
            raise InfraError("installed metadata original builder output changed")
    if _role_host_artifact(packet / "ARTIFACT_PACKET.json", 2 * 1024 * 1024) != raw:
        raise InfraError("installed-role current producer record changed")
    if _role_packet_files(record, packet, source, metadata=metadata) != artifacts:
        raise InfraError("installed-role current artifact cohort changed")
    return artifacts


def _role_gate_current_packet(source: Mapping[str, bytes], cache: Path) -> Path:
    """Actual current builder verification binds raw82 bytes to this exact source.

    The raw build's head stays82da in its immutable origin. Only after ORIGINAL
    distribution/source/ARM/metadata validation on the actual current snapshot is
    a NEW current-producer record published. The original admission guard below
    still requires exact current HEAD, complete archive, inventory and inputs.
    """
    raw = cache / "integration/p5-current-sbox-bootstrap-20261126/raw-build-82da06"
    origin_raw = _role_host_artifact(raw / "build-result.json", 2 * 1024 * 1024)
    origin = json.loads(origin_raw, object_pairs_hook=_role_record_pairs)
    if origin.get("head") != "82da06718ec5bebda3b52beab6e2b6b924910e08":
        raise InfraError("Gate raw producer origin changed")
    names = {
        "safebox.lock",
        "source.json",
        "trader_safebox_bootstrap-0-py3-none-any.whl",
        "core-builder-subsets.json",
        *_ROLE_ARM_WHEELS,
    }
    if type(origin.get("artifacts")) is not dict or set(origin["artifacts"]) != names:
        raise InfraError("Gate raw producer artifact cohort changed")
    artifacts: dict[str, bytes] = {}
    for name in sorted(names):
        data = _role_host_artifact(raw / name, 32 * 1024 * 1024)
        row = origin["artifacts"][name]
        if len(data) != row["bytes"] or hashlib.sha256(data).hexdigest() != row["sha256"]:
            raise InfraError("Gate raw producer bytes changed")
        artifacts[name] = data
    # This invokes the captured public ORIGINAL builder on current source.
    _role_verify_distributions(
        source,
        {name: data for name, data in artifacts.items() if name != "core-builder-subsets.json"},
    )
    if artifacts["safebox.lock"] != source["deps/locks/safebox.lock"] or artifacts[
        "core-builder-subsets.json"
    ] != _role_metadata_artifact(source):
        raise InfraError("Gate raw outputs differ from actual current builders")
    head = _role_git_bytes("rev-parse", "HEAD").decode("ascii").strip()
    archive = _role_git_bytes("archive", "--format=zip", head)
    with zipfile.ZipFile(io.BytesIO(archive)) as frozen:
        original = {
            member.filename: frozen.read(member)
            for member in frozen.infolist()
            if not member.is_dir()
        }
    if {name: data for name, data in original.items() if snapshot_refusal(name) is None} != source:
        raise InfraError("Gate current producer source is not the committed snapshot")
    inventory = {
        "head": head,
        "files": {name: hashlib.sha256(data).hexdigest() for name, data in original.items()},
        "archive_sha256": hashlib.sha256(archive).hexdigest(),
    }
    inputs = {name for name in source if name.startswith("src/trader_safebox/")} | {
        "scripts/deploy/build_sbox_bootstrap.py",
        "deploy/router/release_manifest.py",
        "deps/locks/safebox.lock",
        "scripts/deploy/build_image_context.py",
        *[
            "src/trader/adapters/" + venue + "/trade_endpoints.py"
            for venue in ("binance", "bybit", "okx")
        ],
    }
    record = {
        "format": "trader.sbox-role-artifacts.v2",
        "source_head": head,
        "source_zip_sha256": inventory["archive_sha256"],
        "source_inventory_sha256": hashlib.sha256(
            json.dumps(inventory, indent=2).encode("utf-8")
        ).hexdigest(),
        "source_files": len(original),
        "inputs": {name: hashlib.sha256(source[name]).hexdigest() for name in sorted(inputs)},
        "target": {"python": "cp314", "platform": "manylinux_2_41_aarch64"},
        "files": {
            name: {"sha256": hashlib.sha256(data).hexdigest(), "size": len(data)}
            for name, data in sorted(artifacts.items())
        },
    }
    packet = (
        cache / "integration/p5-current-sbox-bootstrap-20261126" / ("validated-current-" + head)
    )
    if packet.exists():
        if _role_host_artifact(packet / "ARTIFACT_PACKET.json", 2 * 1024 * 1024) != _role_canonical(
            record
        ):
            raise InfraError("Gate existing current producer record differs")
        return packet  # Original admission re-reads and verifies every byte.
    packet.mkdir(parents=True)
    for name, data in artifacts.items():
        (packet / name).write_bytes(data)
    (packet / "RAW-ORIGIN.json").write_bytes(origin_raw)
    (packet / "ARTIFACT_PACKET.json").write_bytes(_role_canonical(record))
    return packet


def _role_pack_inputs(pack: Path) -> tuple[dict[str, bytes], dict[str, bytes]]:
    """Capture only the exact existing governed pack, including its separate job document."""
    rows: dict[str, bytes] = {}
    directories: set[str] = set()
    with tarfile.open(pack, "r:gz") as archive:
        for member in archive:
            name = member.name
            if (
                name in rows
                or name in directories
                or not name.isascii()
                or "\\" in name
                or any(part in {"", ".", ".."} for part in name.split("/"))
                or member.linkname
                or member.issparse()
            ):
                raise InfraError("installed-role source pack identity refused")
            if member.isdir():
                directories.add(name)
                continue
            if name != ROUTER_JOB and (
                not name.startswith("work/")
                or snapshot_refusal(name.removeprefix("work/")) is not None
            ):
                raise InfraError("installed-role source pack path refused")
            if not member.isfile() or member.size > 32 * 1024 * 1024:
                raise InfraError("installed-role source pack type refused")
            stream = archive.extractfile(member)
            if stream is None:
                raise InfraError("installed-role source pack missing bytes")
            with stream:
                data = stream.read(member.size + 1)
            if len(data) != member.size:
                raise InfraError("installed-role source pack length refused")
            rows[name] = data
    expected = {
        "/".join(name.split("/")[:i]) for name in rows for i in range(1, len(name.split("/")))
    }
    if directories != expected or ROUTER_JOB not in rows:
        raise InfraError("installed-role source pack directory closure refused")
    source = {
        name.removeprefix("work/"): data for name, data in rows.items() if name.startswith("work/")
    }
    if len(source) + 1 != len(rows) or not source:
        raise InfraError("installed-role source pack closure refused")
    return source, rows


def _role_canonical(document: Mapping[str, Any]) -> bytes:
    return json.dumps(document, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode(
        "ascii"
    )


def _role_prepare_courier(
    staging: Path,
    pack: Path,
    cache: Path,
    *,
    metadata: bool = False,
    gate_read: bool = False,
    gate_write: bool = False,
) -> dict[str, Any]:
    """Fixed source/payload DATA; original builder verification, no install or approval."""
    source, rows = _role_pack_inputs(pack)
    artifacts = (
        _role_fresh_artifacts(
            source, cache, metadata=True, packet=_role_gate_current_packet(source, cache)
        )
        if gate_read or gate_write
        else (
            _role_fresh_artifacts(source, cache, metadata=True)
            if metadata
            else _role_fresh_artifacts(source, cache)
        )
    )
    payload = staging / "payload.tar.gz"
    with (
        payload.open("xb") as raw,
        gzip.GzipFile(fileobj=raw, mode="wb", mtime=0) as zipped,
        tarfile.open(fileobj=zipped, mode="w", format=tarfile.PAX_FORMAT) as archive,
    ):
        for name, data in sorted(artifacts.items()):
            member = _tar_member(name, size=len(data))
            member.mode = 0o444
            archive.addfile(member, io.BytesIO(data))
    source_sha = {name: hashlib.sha256(data).hexdigest() for name, data in sorted(source.items())}
    artifact_rows = {
        name: {"sha256": hashlib.sha256(data).hexdigest(), "size": len(data)}
        for name, data in sorted(artifacts.items())
    }
    pack_sha = hashlib.sha256(pack.read_bytes()).hexdigest()
    head = _role_git_bytes("rev-parse", "HEAD").decode("ascii").strip()
    if re.fullmatch(r"[0-9a-f]{40}", head) is None:
        raise InfraError("installed-role actual Git identity refused")
    document = {
        "format": "linux-gate.sbox-gate-write-payload.v1"
        if gate_write
        else "linux-gate.sbox-gate-read-payload.v1"
        if gate_read or gate_write
        else (
            "linux-gate.sbox-metadata-payload.v1" if metadata else "linux-gate.sbox-role-payload.v1"
        ),
        "head": head,
        "source_archive_sha256": pack_sha,
        "source_files": source_sha,
        "source_sha256": hashlib.sha256(_role_canonical(source_sha)).hexdigest(),
        "artifacts": artifact_rows,
    }
    manifest = _role_canonical(document)
    (staging / "role-payload.json").write_bytes(manifest)
    binding = {
        "format": "linux-gate.role-bootstrap-binding.v1",
        "source": {
            name: {"sha256": hashlib.sha256(data).hexdigest(), "size": len(data)}
            for name, data in sorted(rows.items())
        },
        "payload": artifact_rows,
        "pack_sha256": pack_sha,
        "payload_sha256": hashlib.sha256(payload.read_bytes()).hexdigest(),
        "role_manifest_sha256": hashlib.sha256(manifest).hexdigest(),
    }
    encoded = _role_canonical(binding)
    (staging / "binding.json").write_bytes(encoded)
    # This is provenance/count DATA, not tests passed, Root birth or release authority.
    return {
        "binding_sha256": hashlib.sha256(encoded).hexdigest(),
        "source_pack_sha256": pack_sha,
        "payload_pack_sha256": binding["payload_sha256"],
        "source_files": len(source),
        "sidecar_files": len(artifacts),
        "current_producer": {
            "format": "trader.sbox-role-artifacts.v2",
            "source_head": head,
            "input_files": sum(name.startswith("src/trader_safebox/") for name in source)
            + (7 if metadata or gate_read or gate_write else 3),
        },
        "retained_arm_wheel_sha256": dict(_ROLE_ARM_WHEELS),
        "head": head,
        "source_sha256": document["source_sha256"],
        "package_files": sum(name.startswith("src/trader_safebox/") for name in source),
    }


_ROOT_ROLE_MKRUN: Final = r"""
import json, os, re, stat, sys
run = sys.argv[1]
if os.getuid() != 0 or os.getgid() != 0:
    raise SystemExit("ROOT_ROLE_STAGING_REFUSED")
if re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}--role-[0-9a-f]{32}", run) is None:
    raise SystemExit("ROOT_ROLE_STAGING_REFUSED")
flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
owned = []
try:
    parent = os.open("/", flags)
    owned.append(parent)
    for name in (None, "scratch", "linux-gate-installed-role"):
        if name is not None:
            if name == "linux-gate-installed-role":
                try:
                    os.mkdir(name, 0o700, dir_fd=parent)
                except FileExistsError:
                    pass
            child = os.open(name, flags, dir_fd=parent)
            owned.append(child)
            before = os.fstat(child)
            path = os.stat(name, dir_fd=parent, follow_symlinks=False)
            if (before.st_dev, before.st_ino) != (path.st_dev, path.st_ino):
                raise SystemExit("ROOT_ROLE_STAGING_REFUSED")
            parent = child
        meta = os.fstat(parent)
        if not stat.S_ISDIR(meta.st_mode) or meta.st_uid != 0 or meta.st_gid != 0:
            raise SystemExit("ROOT_ROLE_STAGING_REFUSED")
        if stat.S_IMODE(meta.st_mode) & 0o022:
            raise SystemExit("ROOT_ROLE_STAGING_REFUSED")
        if name == "linux-gate-installed-role" and stat.S_IMODE(meta.st_mode) != 0o700:
            raise SystemExit("ROOT_ROLE_STAGING_REFUSED")
    os.mkdir(run, 0o700, dir_fd=parent)
    child = os.open(run, flags, dir_fd=parent)
    owned.append(child)
    meta = os.fstat(child)
    path = os.stat(run, dir_fd=parent, follow_symlinks=False)
    if (meta.st_dev, meta.st_ino) != (path.st_dev, path.st_ino):
        raise SystemExit("ROOT_ROLE_STAGING_REFUSED")
    if (meta.st_uid, meta.st_gid, stat.S_IMODE(meta.st_mode)) != (0, 0, 0o700):
        raise SystemExit("ROOT_ROLE_STAGING_REFUSED")
    document = {"format": "linux-gate.role-staging.v1", "run": run,
                "dev": meta.st_dev, "ino": meta.st_ino}
    raw = json.dumps(document, sort_keys=True, separators=(",", ":")).encode("ascii")
    record = os.open("staging.json", os.O_WRONLY | os.O_CREAT | os.O_EXCL |
                     os.O_NOFOLLOW | os.O_CLOEXEC, 0o444, dir_fd=child)
    owned.append(record)
    remaining = memoryview(raw)
    while remaining:
        count = os.write(record, remaining)
        if count <= 0:
            raise SystemExit("ROOT_ROLE_STAGING_REFUSED")
        remaining = remaining[count:]
    os.fchmod(record, 0o444)
    os.fsync(record)
    os.fsync(child)
    os.fsync(parent)
    print(raw.decode("ascii"))
finally:
    failed = False
    for fd in reversed(owned):
        try:
            os.close(fd)
        except OSError:
            failed = True
    if failed:
        raise SystemExit("ROOT_ROLE_STAGING_FD_RETIREMENT_UNCONFIRMED")
"""


_ROOT_NATIVE_NAMESPACE_SOURCE: Final = r'''
def _native_namespace_view():
    """Fixed native self view. Metadata only; outer Root/birth/boot checks remain mandatory."""
    import ctypes
    import errno
    import os
    import re
    import stat

    held = []
    directories = []
    proc_magic, ns_magic = 0x9FA0, 0x6E736673

    def refuse():
        raise ValueError("NATIVE_NAMESPACE_VIEW_REFUSED")

    def identity(meta):
        return (meta.st_dev, meta.st_ino, meta.st_mode, meta.st_uid, meta.st_gid)

    def filesystem(fd, expected):
        library = ctypes.CDLL(None, use_errno=True)
        storage = ctypes.create_string_buffer(256)
        if (ctypes.sizeof(ctypes.c_long) != 8
                or library.fstatfs(fd, ctypes.byref(storage)) != 0
                or ctypes.c_long.from_buffer(storage).value != expected):
            refuse()

    def directory(name, parent=None):
        flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
        fd = os.open(name, flags) if parent is None else os.open(name, flags, dir_fd=parent)
        held.append(fd)
        filesystem(fd, proc_magic)
        before = os.fstat(fd)
        named = os.stat(name, follow_symlinks=False) if parent is None else os.stat(
            name, dir_fd=parent, follow_symlinks=False)
        if not stat.S_ISDIR(before.st_mode) or identity(before) != identity(named):
            refuse()
        directories.append((fd, name, parent, identity(before)))
        return fd

    def check_directories():
        for fd, name, parent, expected in directories:
            named = os.stat(name, follow_symlinks=False) if parent is None else os.stat(
                name, dir_fd=parent, follow_symlinks=False)
            if identity(os.fstat(fd)) != expected or identity(named) != expected:
                refuse()

    def link_identity(parent, name):
        before = os.stat(name, dir_fd=parent, follow_symlinks=False)
        if not stat.S_ISLNK(before.st_mode):
            refuse()
        fd = os.open(name, os.O_RDONLY | os.O_CLOEXEC, dir_fd=parent)
        held.append(fd)
        filesystem(fd, ns_magic)
        native = os.fstat(fd)
        if not stat.S_ISREG(native.st_mode) or native.st_dev < 0 or native.st_ino <= 0:
            refuse()
        named = os.stat(name, dir_fd=parent)
        if ((native.st_dev, native.st_ino) != (named.st_dev, named.st_ino)
                or identity(before) != identity(os.stat(name, dir_fd=parent, follow_symlinks=False))
                or identity(native) != identity(os.fstat(fd))):
            refuse()
        return {"dev": native.st_dev, "ino": native.st_ino}

    def missing(parent, name):
        try:
            os.stat(name, dir_fd=parent, follow_symlinks=False)
        except FileNotFoundError as error:
            if error.errno != errno.ENOENT:
                raise
            return True
        return False

    def offsets(parent):
        fd = os.open("timens_offsets", os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC |
                     os.O_NONBLOCK, dir_fd=parent)
        held.append(fd)
        filesystem(fd, proc_magic)
        before = os.fstat(fd)
        if not stat.S_ISREG(before.st_mode) or before.st_nlink != 1:
            refuse()
        raw = bytearray()
        while len(raw) <= 4096:
            piece = os.read(fd, min(4097 - len(raw), 4096))
            if not piece:
                break
            raw.extend(piece)
        if (len(raw) > 4096 or identity(before) != identity(os.fstat(fd))
                or identity(before) != identity(os.stat("timens_offsets", dir_fd=parent,
                                                        follow_symlinks=False))):
            refuse()
        result = {}
        for line in raw.decode("ascii").splitlines():
            parts = line.split()
            if (len(parts) != 3 or parts[0] not in {"monotonic", "boottime"}
                    or parts[0] in result or re.fullmatch(r"-?(?:0|[1-9][0-9]*)", parts[1]) is None
                    or re.fullmatch(r"(?:0|[1-9][0-9]*)", parts[2]) is None):
                refuse()
            seconds, nanoseconds = int(parts[1]), int(parts[2])
            if not 0 <= nanoseconds < 1000000000:
                refuse()
            result[parts[0]] = {"seconds": seconds, "nanoseconds": nanoseconds}
        if set(result) != {"monotonic", "boottime"}:
            refuse()
        return result

    try:
        proc = directory("/proc")
        process = directory(str(os.getpid()), proc)
        ns = directory("ns", process)
        mandatory = {name: link_identity(ns, name) for name in ("pid", "user", "mnt")}
        absent = (missing(ns, "time"), missing(ns, "time_for_children"),
                  missing(process, "timens_offsets"))
        if all(absent):
            time_view = {"state": "LSTAT_ABSENT", "paths": ["ns/time", "ns/time_for_children",
                                                            "timens_offsets"]}
        elif any(absent):
            refuse()
        else:
            current, children = link_identity(ns, "time"), link_identity(ns, "time_for_children")
            if current != children:
                refuse()
            time_view = {"state": "OBSERVED", "time": current, "time_for_children": children,
                         "offsets": offsets(process)}
        check_directories()
        if mandatory != {name: link_identity(ns, name) for name in ("pid", "user", "mnt")}:
            refuse()
        final_absent = (missing(ns, "time"), missing(ns, "time_for_children"),
                        missing(process, "timens_offsets"))
        if final_absent != absent:
            refuse()
        if not any(absent):
            if (time_view["time"] != link_identity(ns, "time")
                    or time_view["time_for_children"] != link_identity(ns, "time_for_children")
                    or time_view["offsets"] != offsets(process)):
                refuse()
        check_directories()
        result = {"format": "linux-gate.native-namespace-view.v1", "mandatory": mandatory,
                  "time_interface": time_view}
    finally:
        failure = None
        for fd in reversed(held):
            try:
                os.close(fd)
            except OSError as error:
                failure = failure or error
        if failure is not None:
            raise ValueError("NATIVE_NAMESPACE_FD_RETIREMENT_UNCONFIRMED") from failure
    return result
'''


def _root_role_native_namespaces() -> dict[str, Any]:
    """One exact stdlib observer, shared with both trusted standalone couriers."""
    scope: dict[str, Any] = {}
    exec(  # noqa: S102 - fixed stdlib observer literal, identical in trusted standalone couriers
        compile(_ROOT_NATIVE_NAMESPACE_SOURCE, "<linux-gate.native-namespace-view.v1>", "exec"),
        scope,
    )
    return cast("dict[str, Any]", scope["_native_namespace_view"]())


_ROOT_ROLE_START: Final = (
    _ROOT_NATIVE_NAMESPACE_SOURCE
    + r"""
import hashlib, io, json, os, re, select, stat, sys, tarfile, time
run, binding_sha, expected_dev, expected_ino = sys.argv[1:]
if not expected_dev.isdecimal() or not expected_ino.isdecimal():
    raise SystemExit("ROOT_ROLE_SOURCE_REFUSED")
expected_identity = (int(expected_dev), int(expected_ino))
if os.getresuid() != (0, 0, 0) or os.getresgid() != (0, 0, 0):
    raise SystemExit("ROOT_ROLE_SOURCE_REFUSED")
if sys.version_info[:3] != (3, 14, 8):
    raise SystemExit("ROOT_ROLE_SOURCE_REFUSED")
if re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}--role-[0-9a-f]{32}", run) is None:
    raise SystemExit("ROOT_ROLE_SOURCE_REFUSED")
if re.fullmatch(r"[0-9a-f]{64}", binding_sha) is None:
    raise SystemExit("ROOT_ROLE_SOURCE_REFUSED")
# Own native process/session identity, never a caller-supplied process group.
if os.getpgrp() != os.getpid():
    os.setsid()
if os.getpgrp() != os.getpid() or os.getsid(0) != os.getpid():
    raise SystemExit("ROOT_ROLE_PROCESS_OWNER_REFUSED")
try:
    os.fstat(3)
except OSError as error:
    if error.errno != 9:
        raise
else:
    raise SystemExit("ROOT_ROLE_TIMER_DESCRIPTOR_REFUSED")
owned = []
flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC

def refuse():
    raise SystemExit("ROOT_ROLE_SOURCE_REFUSED")

def check_timer():
    if select.select([3], [], [], 0)[0]:
        refuse()

def close_owned(fd):
    owned.remove(fd)
    os.close(fd)

def pairs(items):
    result = {}
    for name, value in items:
        if name in result:
            refuse()
        result[name] = value
    return result

def identity(meta):
    return (meta.st_dev, meta.st_ino, meta.st_mode, meta.st_uid, meta.st_gid,
            meta.st_nlink, meta.st_size, meta.st_mtime_ns, meta.st_ctime_ns)

def read(parent, name, limit, immutable=False):
    fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC | os.O_NONBLOCK,
                 dir_fd=parent)
    owned.append(fd)
    before = os.fstat(fd)
    if not stat.S_ISREG(before.st_mode) or before.st_uid != 0 or before.st_gid != 0:
        refuse()
    if before.st_nlink != 1 or before.st_mode & 0o022 or not 0 < before.st_size <= limit:
        refuse()
    if immutable:
        os.fchmod(fd, 0o444)
        before = os.fstat(fd)
    chunks = []
    size = 0
    while chunk := os.read(fd, 65536):
        check_timer()
        size += len(chunk)
        if size > before.st_size:
            refuse()
        chunks.append(chunk)
    if size != before.st_size or identity(os.fstat(fd)) != identity(before):
        refuse()
    if identity(os.stat(name, dir_fd=parent, follow_symlinks=False)) != identity(before):
        refuse()
    close_owned(fd)
    return b"".join(chunks)

def path_ok(name):
    return (type(name) is str and name.isascii() and name and "\\" not in name
            and all(part not in ("", ".", "..") for part in name.split("/"))
            and all(ord(char) >= 32 and ord(char) < 127 for char in name))

def rows_ok(rows):
    if type(rows) is not dict or not rows or len(rows) > 20000:
        refuse()
    for name, row in rows.items():
        if not path_ok(name) or type(row) is not dict or set(row) != {"size", "sha256"}:
            refuse()
        if type(row["size"]) is not int or not 0 <= row["size"] <= 33554432:
            refuse()
        if type(row["sha256"]) is not str or re.fullmatch(r"[0-9a-f]{64}", row["sha256"]) is None:
            refuse()

def unpack(parent, target, packed, rows, mode):
    # No extract/extractall: every path, type, length and byte digest is closed.
    rows_ok(rows)
    expected_dirs = {"/".join(name.split("/")[:i]) for name in rows
                     for i in range(1, len(name.split("/")))}
    with tarfile.open(fileobj=io.BytesIO(packed), mode="r:gz") as archive:
        members = archive.getmembers()
        names = [member.name for member in members]
        if len(names) != len(set(names)) or set(names) != set(rows) | expected_dirs:
            refuse()
        for member in members:
            if member.name in expected_dirs:
                if not member.isdir():
                    refuse()
            elif not member.isfile() or member.size != rows[member.name]["size"]:
                refuse()
            if member.linkname or member.issparse():
                refuse()
        check_timer()
        os.mkdir(target, 0o700, dir_fd=parent)
        root = os.open(target, flags, dir_fd=parent)
        owned.append(root)
        for name in sorted(expected_dirs, key=lambda value: (value.count("/"), value)):
            current = root
            for part in name.split("/"):
                try:
                    os.mkdir(part, 0o700, dir_fd=current)
                except FileExistsError:
                    pass
                previous = current
                current = os.open(part, flags, dir_fd=current)
                owned.append(current)
                if previous != root:
                    close_owned(previous)
            close_owned(current)
        for member in members:
            if member.name in expected_dirs:
                continue
            check_timer()
            current = root
            parts = member.name.split("/")
            for part in parts[:-1]:
                previous = current
                current = os.open(part, flags, dir_fd=current)
                owned.append(current)
                if previous != root:
                    close_owned(previous)
            source = archive.extractfile(member)
            if source is None:
                refuse()
            with source:
                data = source.read(member.size + 1)
            if (len(data) != member.size
                    or hashlib.sha256(data).hexdigest() != rows[member.name]["sha256"]):
                refuse()
            fd = os.open(parts[-1], os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW |
                         os.O_CLOEXEC, mode, dir_fd=current)
            owned.append(fd)
            left = memoryview(data)
            while left:
                written = os.write(fd, left)
                if written <= 0:
                    refuse()
                left = left[written:]
            os.fchmod(fd, mode)
            os.fsync(fd)
            close_owned(fd)
            if current != root:
                close_owned(current)
        os.fsync(root)
        close_owned(root)
try:
    timer = os.timerfd_create(time.CLOCK_MONOTONIC, flags=os.TFD_CLOEXEC | os.TFD_NONBLOCK)
    owned.append(timer)
    if timer != 3:
        refuse()
    os.timerfd_settime_ns(timer, initial=180000000000, interval=0)
    parent = os.open("/", flags)
    owned.append(parent)
    for name in (None, "scratch", "linux-gate-installed-role", run):
        if name is not None:
            child = os.open(name, flags, dir_fd=parent)
            owned.append(child)
            before = os.fstat(child)
            after = os.stat(name, dir_fd=parent, follow_symlinks=False)
            if (before.st_dev, before.st_ino) != (after.st_dev, after.st_ino):
                refuse()
            parent = child
        meta = os.fstat(parent)
        if (not stat.S_ISDIR(meta.st_mode) or meta.st_uid != 0 or meta.st_gid != 0
                or meta.st_mode & 0o022):
            refuse()
        if name in ("linux-gate-installed-role", run) and stat.S_IMODE(meta.st_mode) != 0o700:
            refuse()
    actual = os.fstat(parent)
    if (actual.st_dev, actual.st_ino) != expected_identity:
        refuse()
    stage = json.loads(read(parent, "staging.json", 4096), object_pairs_hook=pairs)
    if type(stage) is not dict or set(stage) != {"format", "run", "dev", "ino"}:
        refuse()
    if stage["format"] != "linux-gate.role-staging.v1" or stage["run"] != run:
        refuse()
    if type(stage["dev"]) is not int or type(stage["ino"]) is not int:
        refuse()
    if (stage["dev"], stage["ino"]) != expected_identity:
        refuse()
    # This is the actual initial process, and exec preserves this native identity.
    with open("/proc/self/stat", encoding="ascii") as proc:
        fields = proc.read(4096).rpartition(") ")[2].split()
    if len(fields) <= 19 or not fields[19].isdecimal() or int(fields[19]) <= 0:
        refuse()
    with open("/proc/sys/kernel/random/boot_id", encoding="ascii") as proc:
        boot_id = proc.read(128).strip()
    if re.fullmatch(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", boot_id) is None:
        refuse()
    native_owner = {
        "format": "linux-gate.role-bootstrap-owner.v1", "run": run,
        "dev": actual.st_dev, "ino": actual.st_ino,
        "pid": os.getpid(), "pgid": os.getpgrp(), "session": os.getsid(0),
        "start_ticks": int(fields[19]), "boot_id": boot_id,
        "namespaces": _native_namespace_view(),
    }
    encoded_owner = json.dumps(native_owner, sort_keys=True, separators=(",", ":")).encode("ascii")
    owner_fd = os.open("bootstrap-owner.json", os.O_WRONLY | os.O_CREAT | os.O_EXCL |
                       os.O_NOFOLLOW | os.O_CLOEXEC, 0o444, dir_fd=parent)
    owned.append(owner_fd)
    left = memoryview(encoded_owner)
    while left:
        check_timer()
        written = os.write(owner_fd, left)
        if written <= 0:
            refuse()
        left = left[written:]
    os.fchmod(owner_fd, 0o444)
    os.fsync(owner_fd)
    os.fsync(parent)
    close_owned(owner_fd)
    raw = read(parent, "binding.json", 4194304)
    if hashlib.sha256(raw).hexdigest() != binding_sha:
        refuse()
    binding = json.loads(raw, object_pairs_hook=pairs)
    fields = {"format", "source", "payload", "pack_sha256", "payload_sha256",
              "role_manifest_sha256"}
    if type(binding) is not dict or set(binding) != fields:
        refuse()
    if binding["format"] != "linux-gate.role-bootstrap-binding.v1":
        refuse()
    role_manifest = read(parent, "role-payload.json", 2097152, immutable=True)
    if hashlib.sha256(role_manifest).hexdigest() != binding["role_manifest_sha256"]:
        refuse()
    source_pack = read(parent, "snapshot.tar.gz", 268435456)
    payload_pack = read(parent, "payload.tar.gz", 134217728)
    if hashlib.sha256(source_pack).hexdigest() != binding["pack_sha256"]:
        refuse()
    if hashlib.sha256(payload_pack).hexdigest() != binding["payload_sha256"]:
        refuse()
    unpack(parent, "source", source_pack, binding["source"], 0o644)
    unpack(parent, "payload", payload_pack, binding["payload"], 0o444)
    # The fixed invocation cannot run a caller-supplied command, module or descriptor.
    os.chdir("/scratch/linux-gate-installed-role/" + run + "/source")
    remaining = []
    for fd in reversed(owned):
        if fd != timer:
            try:
                os.close(fd)
            except OSError:
                remaining.append(fd)
    owned = [timer]
    if remaining:
        refuse()
    check_timer()
    os.set_inheritable(timer, True)
    os.execve(sys.executable, (sys.executable, "-I", "-B", "work/scripts/linux_gate.py",
                              "router-role-inner", "--run", run),
              {"PATH": "/usr/local/bin:/usr/bin:/bin", "LANG": "C.UTF-8", "HOME": "/"})
finally:
    failed = False
    for fd in reversed(owned):
        try:
            os.close(fd)
        except OSError:
            failed = True
    if failed:
        raise SystemExit("ROOT_ROLE_SOURCE_FD_RETIREMENT_UNCONFIRMED")
"""
)


_ROOT_ROLE_CLEAN: Final = (
    _ROOT_NATIVE_NAMESPACE_SOURCE
    + r"""
import hashlib, json, os, re, select, stat, sys, time
run, dev, ino, census_sha = sys.argv[1:]
if (os.getresuid() != (0, 0, 0) or os.getresgid() != (0, 0, 0)
        or sys.version_info[:3] != (3, 14, 8)):
    raise SystemExit("ROOT_ROLE_CLEANUP_UNCONFIRMED")
if re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}--role-[0-9a-f]{32}", run) is None:
    raise SystemExit("ROOT_ROLE_CLEANUP_UNCONFIRMED")
if not dev.isdecimal() or not ino.isdecimal() or re.fullmatch(r"[0-9a-f]{64}", census_sha) is None:
    raise SystemExit("ROOT_ROLE_CLEANUP_UNCONFIRMED")
expected_root = (int(dev), int(ino))
owned = []
flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC

def refuse():
    raise SystemExit("ROOT_ROLE_CLEANUP_UNCONFIRMED")

def identity(meta):
    return (meta.st_dev, meta.st_ino, meta.st_mode, meta.st_uid, meta.st_gid,
            meta.st_nlink, meta.st_size, meta.st_mtime_ns, meta.st_ctime_ns)

def pairs(items):
    result = {}
    for name, value in items:
        if name in result:
            refuse()
        result[name] = value
    return result

def canonical(body):
    return json.dumps(body, sort_keys=True, separators=(",", ":")).encode("ascii")

def close_owned(fd):
    owned.remove(fd)
    os.close(fd)

def active():
    if select.select([timer], [], [], 0)[0]:
        refuse()

def read_file(parent, name, limit):
    fd = os.open(name, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW | os.O_CLOEXEC,
                 dir_fd=parent)
    owned.append(fd)
    before = os.fstat(fd)
    if (not stat.S_ISREG(before.st_mode) or (before.st_uid, before.st_gid) != (0, 0)
            or before.st_nlink != 1 or stat.S_IMODE(before.st_mode) != 0o444
            or not 0 < before.st_size <= limit):
        refuse()
    data = bytearray()
    while chunk := os.read(fd, min(65536, limit + 1 - len(data))):
        active()
        data.extend(chunk)
        if len(data) > before.st_size:
            refuse()
    if len(data) != before.st_size or identity(os.fstat(fd)) != identity(before):
        refuse()
    if identity(os.stat(name, dir_fd=parent, follow_symlinks=False)) != identity(before):
        refuse()
    close_owned(fd)
    return bytes(data)

def require_retired_owner(parent):
    # Candidate owner.json absence says NOTHING about the trusted initial process.
    raw = read_file(parent, "bootstrap-owner.json", 4096)
    body = json.loads(raw, object_pairs_hook=pairs)
    keys = {"format", "run", "dev", "ino", "pid", "pgid", "session", "start_ticks",
            "boot_id", "namespaces"}
    if type(body) is not dict or set(body) != keys or raw != canonical(body):
        refuse()
    if body["format"] != "linux-gate.role-bootstrap-owner.v1" or body["run"] != run:
        refuse()
    for key in ("dev", "ino", "pid", "pgid", "session", "start_ticks"):
        if type(body[key]) is not int or body[key] < (0 if key == "dev" else 1):
            refuse()
    if (body["dev"], body["ino"]) != expected_root:
        refuse()
    if not body["pid"] == body["pgid"] == body["session"] or body["pid"] == os.getpid():
        refuse()
    with open("/proc/sys/kernel/random/boot_id", encoding="ascii") as stream:
        boot = stream.read(128).strip()
    if body["boot_id"] != boot:
        refuse()
    namespaces = _native_namespace_view()
    if (type(body["namespaces"]) is not dict
            or canonical(body["namespaces"]) != canonical(namespaces)):
        refuse()
    try:
        pidfd = os.pidfd_open(body["pid"])
    except ProcessLookupError:
        return  # No old process can be signalled. Success census is still mandatory.
    owned.append(pidfd)
    if not select.select([pidfd], [], [], 0)[0]:
        refuse()  # Metadata-only retirement must NEVER stop a live/unknown owner.
    close_owned(pidfd)

def capture(directory, prefix=""):
    result = {}
    for name in sorted(os.listdir(directory)):
        active()
        if not prefix and name == "namespace-census.json":
            continue
        relative = prefix + name
        meta = os.stat(name, dir_fd=directory, follow_symlinks=False)
        if (meta.st_uid, meta.st_gid) != (0, 0):
            refuse()
        link = None
        if stat.S_ISDIR(meta.st_mode):
            fd = os.open(name, flags, dir_fd=directory)
            owned.append(fd)
            if identity(os.fstat(fd)) != identity(meta):
                refuse()
            result.update(capture(fd, relative + "/"))
            close_owned(fd)
        elif stat.S_ISLNK(meta.st_mode):
            if meta.st_nlink != 1:
                refuse()
            link = os.readlink(name, dir_fd=directory)
        elif not stat.S_ISREG(meta.st_mode) or meta.st_nlink != 1:
            refuse()
        if identity(os.stat(name, dir_fd=directory, follow_symlinks=False)) != identity(meta):
            refuse()
        result[relative] = {"stat": list(identity(meta)), "link": link}
    return result

try:
    timer = os.timerfd_create(time.CLOCK_MONOTONIC, flags=os.TFD_CLOEXEC | os.TFD_NONBLOCK)
    owned.append(timer)
    os.timerfd_settime_ns(timer, initial=2000000000, interval=0)
    current = os.open("/", flags)
    owned.append(current)
    parent = -1
    for name in (None, "scratch", "linux-gate-installed-role", run):
        if name is not None:
            parent = current
            current = os.open(name, flags, dir_fd=parent)
            owned.append(current)
            before = os.fstat(current)
            named = os.stat(name, dir_fd=parent, follow_symlinks=False)
            if (before.st_dev, before.st_ino) != (named.st_dev, named.st_ino):
                refuse()
        meta = os.fstat(current)
        if (not stat.S_ISDIR(meta.st_mode) or (meta.st_uid, meta.st_gid) != (0, 0)
                or meta.st_mode & 0o022):
            refuse()
        if name in ("linux-gate-installed-role", run) and stat.S_IMODE(meta.st_mode) != 0o700:
            refuse()
    if (meta.st_dev, meta.st_ino) != expected_root:
        refuse()
    base = current
    require_retired_owner(base)
    try:
        os.stat("uncertainty.json", dir_fd=base, follow_symlinks=False)
    except FileNotFoundError:
        pass
    else:
        refuse()  # Valid, malformed and partial markers all preserve the complete namespace.
    census_identity = identity(os.stat("namespace-census.json", dir_fd=base, follow_symlinks=False))
    raw = read_file(base, "namespace-census.json", 16777216)
    if (identity(os.stat("namespace-census.json", dir_fd=base, follow_symlinks=False))
            != census_identity):
        refuse()
    if hashlib.sha256(raw).hexdigest() != census_sha:
        refuse()
    census = json.loads(raw, object_pairs_hook=pairs)
    if (type(census) is not dict or set(census) != {"format", "run", "dev", "ino", "entries"}
            or census["format"] != "linux-gate.role-namespace-census.v1" or census["run"] != run
            or type(census["dev"]) is not int or type(census["ino"]) is not int
            or (census["dev"], census["ino"]) != expected_root or raw != canonical(census)):
        refuse()
    expected = census["entries"]
    if type(expected) is not dict or not expected or len(expected) > 20000:
        refuse()
    for name, row in expected.items():
        if (type(name) is not str or "\\" in name
                or any(part in ("", ".", "..") for part in name.split("/"))
                or type(row) is not dict or set(row) != {"stat", "link"}
                or type(row["stat"]) is not list or len(row["stat"]) != 9
                or any(type(value) is not int for value in row["stat"])
                or (row["link"] is not None and type(row["link"]) is not str)):
            refuse()
    if capture(base) != expected:
        refuse()  # Whole preflight before the first unlink; foreign entries remain untouched.
    for relative in sorted(expected, key=lambda value: (-value.count("/"), value)):
        active()
        parts = relative.split("/")
        directory = base
        intermediate = []
        try:
            for part in parts[:-1]:
                directory = os.open(part, flags, dir_fd=directory)
                owned.append(directory)
                intermediate.append(directory)
            before = expected[relative]["stat"]
            after = identity(os.stat(parts[-1], dir_fd=directory, follow_symlinks=False))
            if stat.S_ISDIR(before[2]):
                if tuple(before[:5]) != after[:5]:
                    refuse()
                os.rmdir(parts[-1], dir_fd=directory)
            else:
                if tuple(before) != after:
                    refuse()
                os.unlink(parts[-1], dir_fd=directory)
        finally:
            for fd in reversed(intermediate):
                close_owned(fd)
    if (identity(os.stat("namespace-census.json", dir_fd=base, follow_symlinks=False))
            != census_identity):
        refuse()
    os.unlink("namespace-census.json", dir_fd=base)
    os.fsync(base)
    named = os.stat(run, dir_fd=parent, follow_symlinks=False)
    if (named.st_dev, named.st_ino) != expected_root:
        refuse()
    os.rmdir(run, dir_fd=parent)
    os.fsync(parent)
    print("ROOT-ROLE-NAMESPACE-REMOVED")
finally:
    failed = False
    for fd in reversed(owned):
        try:
            os.close(fd)
        except OSError:
            failed = True
    if failed:
        raise SystemExit("ROOT_ROLE_CLEANUP_FD_RETIREMENT_UNCONFIRMED")
"""
)


def root_role_clean_command(run: str, dev: int, ino: int, census_sha256: str) -> str:
    if type(dev) is not int or type(ino) is not int or dev < 0 or ino <= 0:
        raise UsageError("invalid installed-role creation identity")
    if re.fullmatch(r"[0-9a-f]{64}", census_sha256) is None:
        raise UsageError("invalid installed-role census hash")
    return shlex.join(
        (
            "exec",
            ROUTER_PYTHON,
            "-I",
            "-S",
            "-B",
            "-c",
            _ROOT_ROLE_CLEAN,
            validate_root_role_run(run),
            str(dev),
            str(ino),
            census_sha256,
        )
    )


def root_role_start_command(run: str, binding_sha256: str, dev: int, ino: int) -> str:
    """Only pinned courier bytes and the actual native creation identity reach Root."""
    if re.fullmatch(r"[0-9a-f]{64}", binding_sha256) is None:
        raise UsageError("invalid installed-role binding hash")
    if type(dev) is not int or type(ino) is not int or dev < 0 or ino <= 0:
        raise UsageError("invalid installed-role creation identity")
    return shlex.join(
        (
            "exec",
            ROUTER_PYTHON,
            "-I",
            "-S",
            "-B",
            "-c",
            _ROOT_ROLE_START,
            validate_root_role_run(run),
            binding_sha256,
            str(dev),
            str(ino),
        )
    )


def root_role_mkrun_command(run: str) -> str:
    """Trusted fixed system-Python staging, before any uploaded candidate is executed.

    A failed or interrupted creation is retained for explicit ownership-qualified recovery;
    neither an existing run nor a foreign ancestor is adopted or deleted here.
    """
    return shlex.join(
        (
            "exec",
            ROUTER_PYTHON,
            "-I",
            "-S",
            "-B",
            "-c",
            _ROOT_ROLE_MKRUN,
            validate_root_role_run(run),
        )
    )


def mkrun_command(label: str) -> str:
    """Create ``ROUTER_RUNS/<label>-<router UTC>`` (private, as uid 1000 without any group:
    ``AS_TESTER``) and print its name."""
    label = validate_label(label)
    script = (
        f"umask 077 && mkdir -p {ROUTER_RUNS} && stamp=$(date -u +%Y%m%dT%H%M%SZ) && "
        f'mkdir {ROUTER_RUNS}/{label}-$stamp && printf "%s\\n" {label}-$stamp'
    )
    return f"exec {' '.join(AS_TESTER)} sh -c {shlex.quote(script)}"


def start_command(run: str, mode: str, *, e18_sha: str = "") -> str:
    """Unpack the runner's tree as root (the login), so uid 1000 cannot change the files root
    runs (router-inner, each part's UID broker); the pack stays: each part unpacks its own fresh
    tree from it as uid 1000. Then run ``router-inner`` with the router's Python, under coreutils
    ``timeout`` (the job's budget; it leads the process group of the whole run), ``ionice`` and
    ``nice -n 10``; the job itself is in the pack."""
    if e18_sha:
        return _e18_command(run, e18_sha, "start", mode)
    base = f"{ROUTER_RUNS}/{validate_run(run)}"
    if mode not in ROUTER_BUDGETS:
        raise UsageError(f"router job {mode!r} must be one of {list(ROUTER_MODES)}")
    budget = ROUTER_BUDGETS[mode]
    return (
        f"cd {base} && tar --no-same-owner -xzf {ROUTER_PACK} && "
        f"exec timeout -k {ROUTER_KILL_GRACE_S} {budget} {' '.join(ROUTER_IONICE)} "
        f"nice -n {ROUTER_NICE} {ROUTER_PYTHON} -I {base}/work/scripts/linux_gate.py "
        f"router-inner --run {run}"
    )


def clean_command(
    run: str, *, expected_owner: Mapping[str, int] | None = None, expected_job_sha256: str = ""
) -> str:
    """Stop what still runs of the run and remove its directory (``router-clean``; on success, on
    failure and after Ctrl-C); a run that never unpacked its tree has no process to stop."""
    base = f"{ROUTER_RUNS}/{validate_run(run)}"
    script = f"{base}/work/scripts/linux_gate.py"
    if expected_owner is not None:
        if (
            set(expected_owner) != {"pgid", "leader_start"}
            or any(type(v) is not int or v <= 0 for v in expected_owner.values())
            or expected_owner["pgid"] <= 1
            or re.fullmatch(r"[0-9a-f]{64}", expected_job_sha256) is None
        ):
            raise UsageError("invalid original completion owner/job")
        return (
            f"exec {ROUTER_PYTHON} -I {script} router-clean --run {run} "
            f"--owner-pgid {expected_owner['pgid']} --owner-start {expected_owner['leader_start']} "
            f"--job-sha256 {expected_job_sha256}"
        )
    return (
        f"if [ -f {script} ]; then exec {ROUTER_PYTHON} -I {script} router-clean --run {run}; "
        f"else rm -rf -- {base}; fi"
    )


class RouterRunner(Protocol):
    """Runs one ssh or scp command: its exit code and its output. With ``log`` the output is
    streamed into that file and echoed."""

    def __call__(
        self, argv: Sequence[str], *, cwd: Path, timeout_s: int, log: Path | None = None
    ) -> tuple[int, str]: ...


def _router_process(
    argv: Sequence[str], *, cwd: Path, timeout_s: int, log: Path | None = None
) -> tuple[int, str]:
    try:
        if log is None:
            done = subprocess.run(
                list(argv),
                cwd=cwd,
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                check=False,
                timeout=timeout_s,
            )
            return done.returncode, done.stdout + done.stderr
        timed_out = threading.Event()
        with log.open("wb") as handle:
            process = subprocess.Popen(
                list(argv),
                cwd=cwd,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
            )

            def on_timeout() -> None:
                timed_out.set()
                process.kill()

            timer = threading.Timer(timeout_s, on_timeout)
            timer.start()
            try:
                _copy_stream(process.stdout, handle, echo=True)
                code = process.wait()
            finally:
                timer.cancel()
    except FileNotFoundError as exc:
        raise InfraError(f"{argv[0]} was not found (the Windows OpenSSH client)") from exc
    except subprocess.TimeoutExpired as exc:
        raise InfraError(f"{Path(argv[0]).name} did not end in {timeout_s} s") from exc
    if timed_out.is_set():
        raise InfraError(f"the router run did not end in {timeout_s} s and was cut")
    return code, log.read_text(encoding="utf-8", errors="replace")


@dataclass(frozen=True, slots=True)
class RouterLink:
    """The router, the two OpenSSH programs and the runner that starts them."""

    target: RouterTarget
    ssh: str
    scp: str
    runner: RouterRunner

    @classmethod
    def default(cls, name: str = ROUTER_DEFAULT_TARGET) -> Self:
        """The test container of target ``name`` (``router_target``) through the Windows OpenSSH
        build."""
        return cls(
            router_target(name=name), openssh_tool("ssh"), openssh_tool("scp"), _router_process
        )

    def remote(
        self, command: str, *, cwd: Path, timeout_s: int = QUICK_TIMEOUT_S, log: Path | None = None
    ) -> tuple[int, str]:
        """Run one remote command (built from validated parts only) with the system PATH."""
        argv = ssh_argv(self.target, self.ssh, remote_command(command))
        return self.runner(argv, cwd=cwd, timeout_s=timeout_s, log=log)

    def copy(self, source: str, destination: str, *, cwd: Path) -> tuple[int, str]:
        """Copy one file to or from the router."""
        argv = scp_argv(self.target, self.scp, source, destination)
        return self.runner(argv, cwd=cwd, timeout_s=ROUTER_TRANSFER_TIMEOUT_S)


def snapshot_files(root: Path) -> list[str]:
    """The files of the router snapshot: the tracked files and the untracked ones git does not
    ignore (as the Docker snapshot copies the working tree), without any tracked file git
    ignores. An ignored file is never sent (it may hold a secret)."""

    def listed(*options: str) -> set[str]:
        try:
            done = subprocess.run(
                ["git", "-C", str(root), "ls-files", "-z", *options],
                capture_output=True,
                check=False,
                timeout=QUICK_TIMEOUT_S,
            )
        except (FileNotFoundError, subprocess.TimeoutExpired) as exc:
            raise InfraError(f"git ls-files did not answer: {exc}") from exc
        if done.returncode != 0:
            raise InfraError(f"git ls-files failed: {done.stderr.decode(errors='replace')}")
        return {name for name in done.stdout.decode("utf-8", "surrogateescape").split("\0") if name}

    shown_files = listed("--cached", "--others", "--exclude-standard")
    return sorted(shown_files - listed("--cached", "--ignored", "--exclude-standard"))


def snapshot_refusal(name: str) -> str | None:
    """Why a tracked file stays out of the router snapshot, or None: an unsafe path, a directory
    the container snapshot prunes, a secret directory, or a secret file name (the .gitignore rules
    scripts/sync_state.py applies)."""
    parts = name.split("/")
    if name.startswith("/") or "\\" in name or any(part in {"", ".", ".."} for part in parts):
        return "unsafe path"
    if any(part in PRUNED_DIRECTORIES for part in parts[:-1]):
        return "pruned directory"
    if any(part.lower() in SECRET_DIRS for part in parts[:-1]):
        return "secret directory"
    if any(fnmatch.fnmatchcase(parts[-1].lower(), pattern) for pattern in SECRET_NAMES):
        return "secret name"
    return None


def _tar_member(
    name: str, *, size: int = 0, mtime: int = 0, directory: bool = False
) -> tarfile.TarInfo:
    info = tarfile.TarInfo(name)
    info.type = tarfile.DIRTYPE if directory else tarfile.REGTYPE
    info.mode = DIRECTORY_MODE if directory else FILE_MODE
    info.size, info.mtime = size, mtime
    info.uid = info.gid = PACK_UID
    return info


def write_pack(
    root: Path, names: Sequence[str], pack: Path, job: Mapping[str, Any]
) -> dict[str, Any]:
    """The router snapshot as a tar.gz: ``work/<name>`` for every tracked regular file that
    ``snapshot_refusal`` lets through (files 0644, directories 0755, modification times kept, as
    the container snapshot), and ``job.json`` (the job with its file count) beside ``work``.
    No clock is read (the gzip header's time is 0)."""
    chosen: list[tuple[str, bytes, int]] = []
    refused: Counter[str] = Counter()
    skipped = 0
    for name in names:
        reason = snapshot_refusal(name)
        if reason is not None:
            refused[reason] += 1
            continue
        path = root / name
        try:
            status = path.lstat()
            if not stat.S_ISREG(status.st_mode):
                skipped += 1
                continue
            chosen.append((name, path.read_bytes(), int(status.st_mtime)))
        except FileNotFoundError:  # tracked, deleted in the working tree
            skipped += 1
    directories = sorted({"/".join(n.split("/")[:i]) for n, _, _ in chosen
                          for i in range(1, n.count("/") + 1)})  # fmt: skip
    document = json.dumps({**job, "files": len(chosen)}, indent=1).encode("utf-8")
    with (
        pack.open("wb") as raw,
        gzip.GzipFile(fileobj=raw, mode="wb", mtime=0) as zipped,
        tarfile.open(fileobj=zipped, mode="w", format=tarfile.PAX_FORMAT) as archive,
    ):
        for directory in ("work", *(f"work/{d}" for d in directories)):
            archive.addfile(_tar_member(directory, directory=True))
        for name, data, mtime in chosen:
            archive.addfile(
                _tar_member(f"work/{name}", size=len(data), mtime=mtime), io.BytesIO(data)
            )
        archive.addfile(_tar_member(ROUTER_JOB, size=len(document)), io.BytesIO(document))
    return {"files": len(chosen), "directories": len(directories) + 1, "skipped": skipped,
            "refused": dict(sorted(refused.items()))}  # fmt: skip


def check_target(link: RouterLink, cwd: Path) -> None:
    """Refuse the target unless it is the link's test container, answering that target's own host
    name (``target_command``): before every run, before anything is created there."""
    code, output = link.remote(target_command(), cwd=cwd)
    problems = target_answer_problems(code, output, expected=link.target.hostname)
    if problems:
        raise InfraError(
            f"refused target {link.target.host}: it is not the test container "
            f"{link.target.hostname} ({'; '.join(problems)}); the product container is never a "
            "test target"
        )


def check_link(link: RouterLink, job: RouterJob) -> None:
    """Refuse a link aimed at another test container than the one the job names (the router side
    checks its host name against the job's target)."""
    if link.target.name != job.target:
        raise UsageError(
            f"the router link goes to target {link.target.name}, the job names {job.target}"
        )


def _make_run(link: RouterLink, label: str, cwd: Path) -> str:
    """Create the run directory; its name is the line the router printed (ssh's own notices,
    such as a newly added host key, may come before or after it)."""
    code, output = link.remote(mkrun_command(label), cwd=cwd)
    lines = [line.strip() for line in output.strip().splitlines()]
    named = [r for r in lines if _ROUTER_RUN_RE.fullmatch(r) and r.startswith(f"{label}-")]
    run = named[-1] if named else ""
    if code != 0 or not run:
        detail = lines[-1] if lines else "no output"
        raise InfraError(
            f"cannot create a run directory under {ROUTER_RUNS} (exit {code}: {detail})"
        )
    return run


def _busy_holder(output: str) -> str:
    for line in reversed(output.splitlines()):
        if line.startswith(BUSY_MARKER):
            try:
                holder = json.loads(line.removeprefix(BUSY_MARKER))
            except ValueError:
                break
            return str(holder.get("run", "?")) if isinstance(holder, dict) else "?"
    return "?"


def _fetch_result(link: RouterLink, run: str, run_dir: Path, output: str) -> dict[str, Any] | None:
    """``result.json`` copied back from the run directory; the printed result line otherwise."""
    source = f"{link.target.host}:{ROUTER_RUNS}/{run}/{ROUTER_RESULT}"
    code, _ = link.copy(source, f"./{ROUTER_FETCHED}", cwd=run_dir)
    fetched = _read_json_object(run_dir / ROUTER_FETCHED) if code == 0 else {}
    if fetched:
        return fetched
    try:
        return find_result(output)
    except ValueError:
        return None


def _clean(
    link: RouterLink,
    run: str,
    cwd: Path,
    *,
    e18_sha: str = "",
    e18_unstarted: bool = False,
    expected_owner: Mapping[str, int] | None = None,
    expected_job_sha256: str = "",
) -> bool:
    try:
        code, output = link.remote(
            (
                _e18_prestart_clean_command(run)
                if e18_unstarted
                else _e18_command(run, e18_sha, "clean")
                if e18_sha
                else clean_command(
                    run, expected_owner=expected_owner, expected_job_sha256=expected_job_sha256
                )
            ),
            cwd=cwd,
        )
    except InfraError as exc:
        code, output = EXIT_INFRA, str(exc)
    if code != 0:
        print(f"warning: {ROUTER_RUNS}/{run} was not removed (exit {code}): {_tail(output)}")
    return code == 0


def _transport_completion_owner(
    link: RouterLink,
    run: str,
    run_dir: Path,
    result: Mapping[str, Any] | None,
    document: Mapping[str, Any],
    files: int,
) -> tuple[dict[str, int], str] | None:
    """One original-run capture, never polling or restarting the original native deadline."""
    if (
        not result
        or result.get("complete") is not True
        or result.get("machine") != ROUTER_MACHINE
        or result.get("router", {}).get("run") != run
    ):
        return None
    for name in (ROUTER_JOB, ROUTER_OWNER):
        code, _ = link.copy(
            f"{link.target.host}:{ROUTER_RUNS}/{run}/{name}", f"./transport-{name}", cwd=run_dir
        )
        if code:
            return None
    job_path = run_dir / ("transport-" + ROUTER_JOB)
    captured = _read_json_object(job_path)
    owner = _read_json_object(run_dir / ("transport-" + ROUTER_OWNER))
    if captured != {**document, "files": files}:
        return None
    try:
        _loaded_job(captured, job_path)
    except UsageError:
        return None
    if (
        set(owner) != {"pgid", "leader_start"}
        or any(type(v) is not int or v <= 0 for v in owner.values())
        or owner["pgid"] <= 1
    ):
        return None
    return cast("dict[str, int]", owner), hashlib.sha256(job_path.read_bytes()).hexdigest()


def _router_run(  # noqa: C901, PLR0912, PLR0915 -- One original launch/fetch/owned retirement lifetime.
    link: RouterLink, label: str, job: RouterJob, run_dir: Path
) -> tuple[str, dict[str, Any] | None, bool, dict[str, Any]]:
    """Check, pack, launch once and fetch the original result. Ordinary completion and explicit
    cancellation use owned cleanup; unresolved network/deadline loss preserves the original run.
    Return its name, judged result, removal proof and pack counts. A run directory whose name
    never came back is removed by a later run (``sweep_runs``)."""
    check_link(link, job)
    with tempfile.TemporaryDirectory(prefix="linux-gate-router-") as tmp:
        staging = Path(tmp)
        check_target(link, staging)
        if job.mode == DEPENDENCY_MODE:
            counts, document = _dependency_pack(staging, staging / ROUTER_PACK, label, job)
        else:
            document = job_document(label, job, venv=venv_key(ROOT))
            counts = write_pack(ROOT, snapshot_files(ROOT), staging / ROUTER_PACK, document)
        e18 = not job.root_control and any(
            part.mode == "pytest" and _e18_selected(part.args) for _name, part in job.parts()
        )
        inputs = _e18_courier(staging, staging / ROUTER_PACK, "aarch64") if e18 else {}
        if inputs:
            _write_json(run_dir / "e18-inputs.json", inputs)
        run = ""
        removed = False
        courier_uploaded = False
        preserve = False
        completion_owner: dict[str, int] | None = None
        completion_job_sha256 = ""
        try:
            run = _make_run(link, label, staging)
            print(f"router {label}: {link.target.host}:{ROUTER_RUNS}/{run}, {counts['files']} "
                  f"files, job {job.step}, {target_note(link.target)}, logs {shown(run_dir)}",
                  flush=True)  # fmt: skip
            if inputs:
                code, _output = link.copy(
                    "./payload.tar.gz",
                    f"{link.target.host}:/run/si5-e18-input-{run}.tar.gz",
                    cwd=staging,
                )
                if code != 0:
                    raise InfraError("E18 Root-only input upload failed")
                courier_uploaded = True
            destination = f"{link.target.host}:{ROUTER_RUNS}/{run}/{ROUTER_PACK}"
            code, output = link.copy(f"./{ROUTER_PACK}", destination, cwd=staging)
            if code != 0:
                raise InfraError(
                    f"the upload of the snapshot failed (exit {code}): {_tail(output)}"
                )
            log = run_dir / f"router-{job.step}.log"
            timeout_s = ROUTER_BUDGETS[job.mode] + ROUTER_MARGIN_S
            try:
                code, output = link.remote(
                    (
                        start_command(run, job.mode, e18_sha=str(inputs["sha256"]))
                        if inputs
                        else start_command(run, job.mode)
                    ),
                    cwd=staging,
                    timeout_s=timeout_s,
                    log=log,
                )
            except InfraError as error:
                preserve = True
                # Preserve any actual bytes that can be fetched, without assigning success
                # to an exception whose original timeout/exit is not available here.
                try:
                    _fetch_result(link, run, run_dir, "")
                except (KeyboardInterrupt, SystemExit):
                    preserve = False  # Explicit cancellation still retires our original run.
                    raise
                except BaseException as fetch_error:  # noqa: BLE001 -- Attach fetch failure then rethrow the original transport error.
                    error.add_note(
                        f"original-run result fetch: {type(fetch_error).__name__}: {fetch_error}"
                    )
                raise
            if code == ROUTER_BUSY_EXIT:
                raise InfraError(
                    f"the router is busy: run {_busy_holder(output)} holds "
                    f"{router_lock(link.target)}; one test run at a time on each test "
                    "container, start again when it has ended or choose another --target"
                )
            preserve = code in (SSH_TRANSPORT_EXIT, 124, 137)
            result = _fetch_result(link, run, run_dir, output)
            if preserve:
                observed = (
                    _transport_completion_owner(
                        link, run, run_dir, result, document, counts["files"]
                    )
                    if code == SSH_TRANSPORT_EXIT and not inputs
                    else None
                )
                _write_json(
                    run_dir / "transport.json",
                    {
                        "ssh_exit": code,
                        "original_run": run,
                        "target": target_record(link.target),
                        "result_captured": result is not None,
                        "matched_original_completion": observed is not None,
                        "automatic_wait_or_relaunch": False,
                    },
                )
                if observed is not None:
                    completion_owner, completion_job_sha256 = observed
                    preserve = False  # guarded cleanup still requires this owner inactive.
                else:
                    result = None  # Any captured bytes remain DATA, not a judged completion.
        except (KeyboardInterrupt, SystemExit):
            preserve = False  # User cancellation is not a network-disconnect disposition.
            raise
        finally:
            if run and not preserve:
                removed = (
                    _clean(
                        link,
                        run,
                        staging,
                        e18_sha=str(inputs["sha256"]),
                        e18_unstarted=not courier_uploaded,
                    )
                    if inputs
                    else _clean(
                        link,
                        run,
                        staging,
                        expected_owner=completion_owner,
                        expected_job_sha256=completion_job_sha256,
                    )
                )
            elif run:
                _echo_output(
                    (
                        f"warning: original run {ROUTER_RUNS}/{run} preserved; "
                        "completion is unproven\n"
                    ).encode()
                )
            else:
                print(f"warning: no run name came back; a later run removes what is left under "
                      f"{ROUTER_RUNS}", flush=True)  # fmt: skip
    if completion_owner is not None and not removed:
        result = None  # Failed terminal/ownership retirement never becomes a judged completion.
    if job.mode == DEPENDENCY_MODE and result is not None:
        state = result.get("resolver", {})
        state["group_empty"] = removed
        state["requires_outer_cleanup"] = not removed
        result["outer_owned_cleanup"] = removed
        result["complete"] = result.get("capture_complete") is True and removed
    return run, result, removed, {**counts, **({"e18_inputs": inputs} if inputs else {})}


class _InstalledRoleControl(Protocol):
    def _role_gate_data(self) -> Any: ...  # noqa: ANN401 -- Same dynamically loaded stdlib resource helper.

    def run_installed_role(
        self,
        *,
        metadata: bool = False,
        gate_read: bool = False,
        gate_write: bool = False,
        app_python: Path | None = None,
    ) -> dict[str, Any]: ...


def _root_role_cache() -> Path:
    common = Path(
        _role_git_bytes("rev-parse", "--path-format=absolute", "--git-common-dir")
        .decode("utf-8")
        .strip()
    ).resolve()
    if common.name != ".git" or not (common / "objects").is_dir():
        raise InfraError("installed-role canonical cache owner is unavailable")
    return common.parent / ".cache"


def _root_role_stage_reply(output: str, run: str) -> dict[str, Any]:
    candidates = [line for line in output.splitlines() if line.startswith("{")]
    if len(candidates) != 1:
        raise InfraError("installed-role native creation receipt missing")
    body = json.loads(candidates[0])
    if (
        not isinstance(body, dict)
        or set(body) != {"format", "run", "dev", "ino"}
        or body["format"] != "linux-gate.role-staging.v1"
        or body["run"] != run
        or type(body["dev"]) is not int
        or body["dev"] < 0
        or type(body["ino"]) is not int
        or body["ino"] <= 0
        or candidates[0].encode("ascii") != _role_canonical(body)
    ):
        raise InfraError("installed-role native creation receipt refused")
    return body


def _root_role_upload(link: RouterLink, staging: Path, run: str) -> None:
    for local, remote in (
        (ROUTER_PACK, "snapshot.tar.gz"),
        ("payload.tar.gz", "payload.tar.gz"),
        ("binding.json", "binding.json"),
        ("role-payload.json", "role-payload.json"),
    ):
        code, _output = link.copy(
            "./" + local,
            f"{link.target.host}:{ROOT_ROLE_RUNS}/{run}/{remote}",
            cwd=staging,
        )
        if code != 0:
            raise InfraError("installed-role courier upload failed")


def _root_role_fetch(link: RouterLink, run: str, run_dir: Path) -> dict[str, Any]:
    for name in (ROUTER_RESULT, "namespace-census.json"):
        code, _output = link.copy(
            f"{link.target.host}:{ROOT_ROLE_RUNS}/{run}/{name}",
            "./" + name,
            cwd=run_dir,
        )
        if code != 0:
            raise InfraError("installed-role protected result fetch failed")
    result = _read_json_object(run_dir / ROUTER_RESULT)
    if not result:
        raise InfraError("installed-role protected result is malformed")
    return result


def _root_role_host_cleanup(
    link: RouterLink,
    run: str,
    creation: Mapping[str, Any],
    run_dir: Path,
) -> bool:
    census = run_dir / "namespace-census.json"
    digest = hashlib.sha256(census.read_bytes()).hexdigest() if census.is_file() else "0" * 64
    try:
        check_target(link, run_dir)
        code, output = link.remote(
            root_role_clean_command(run, creation["dev"], creation["ino"], digest),
            cwd=run_dir,
            log=run_dir / "root-role-cleanup.log",
        )
    except (OSError, InfraError):
        return False
    return code == 0 and output.splitlines().count("ROOT-ROLE-NAMESPACE-REMOVED") == 1


def _router_role_run(
    link: RouterLink,
    label: str,
    job: RouterJob,
    run_dir: Path,
) -> tuple[str, dict[str, Any] | None, bool, dict[str, Any]]:
    check_link(link, job)
    staging = run_dir / "courier"
    staging.mkdir()
    check_target(link, staging)
    pack = staging / ROUTER_PACK
    counts = write_pack(
        ROOT, snapshot_files(ROOT), pack, job_document(label, job, venv=venv_key(ROOT))
    )
    inputs = (
        _role_prepare_courier(staging, pack, _root_role_cache(), gate_write=True)
        if job.root_control == "sbox-installed-gate-write"
        else _role_prepare_courier(staging, pack, _root_role_cache(), gate_read=True)
        if job.root_control == "sbox-installed-gate-read"
        else _role_prepare_courier(staging, pack, _root_role_cache(), metadata=True)
        if job.root_control == "sbox-installed-metadata"
        else _role_prepare_courier(staging, pack, _root_role_cache())
    )
    source, _rows = _role_pack_inputs(pack)
    before_head = _role_git_bytes("rev-parse", "HEAD")
    before_index = _role_git_bytes("ls-files", "--stage", "-z")
    before_names = tuple(snapshot_files(ROOT))
    run = validate_root_role_run(validate_label(label) + "--role-" + secrets.token_hex(16))
    creation: dict[str, Any] = {}
    result: dict[str, Any] | None = None
    removed = False
    try:
        code, output = link.remote(root_role_mkrun_command(run), cwd=staging)
        if code != 0:
            raise InfraError("installed-role protected directory creation failed")
        creation = _root_role_stage_reply(output, run)
        _write_json(run_dir / "creation.json", creation)
        _root_role_upload(link, staging, run)
        code, _output = link.remote(
            root_role_start_command(
                run, inputs["binding_sha256"], creation["dev"], creation["ino"]
            ),
            cwd=staging,
            timeout_s=180 + ROUTER_MARGIN_S,
            log=run_dir / "root-role.log",
        )
        if code != 0:
            raise InfraError("installed-role native control failed")
        result = _root_role_fetch(link, run, run_dir)
    finally:
        cleanup_failure: OSError | InfraError | None = None
        if creation:
            try:
                removed = _root_role_host_cleanup(link, run, creation, run_dir)
            except (OSError, InfraError) as error:
                cleanup_failure = error
        after = {name: (ROOT / name).read_bytes() for name in source}
        held = (
            after == source
            and tuple(snapshot_files(ROOT)) == before_names
            and _role_git_bytes("ls-files", "--stage", "-z") == before_index
            and _role_git_bytes("rev-parse", "HEAD") == before_head
            and hashlib.sha256(pack.read_bytes()).hexdigest() == inputs["source_pack_sha256"]
        )
        _write_json(
            run_dir / "source-guard.json",
            {
                "held": held,
                "head": inputs["head"],
                "source_pack_sha256": inputs["source_pack_sha256"],
                "inputs": inputs,
            },
        )
        if not held:
            raise InfraError("installed-role input source changed")
        if cleanup_failure is not None:
            raise InfraError(
                "installed-role namespace retirement is unconfirmed"
            ) from cleanup_failure
    return run, result, removed, {**counts, "role_inputs": inputs}


def _root_role_module() -> _InstalledRoleControl:
    path = ROOT / "scripts/linux_si9_root_control.py"
    name = "_governed_installed_role_control"
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise InfraError("installed-role protected control is unavailable")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return cast("_InstalledRoleControl", module)


def _root_role_boot_id(raw: str) -> str:
    """Parse native boot DATA with the original ASCII/strip grammar."""
    if not raw.isascii():
        raise InfraError("installed-role initial native owner binding refused")
    return raw.strip()


def _root_role_initial_owner(directory: int, run: str) -> dict[str, Any]:
    fd = os.open(
        "bootstrap-owner.json", os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=directory
    )
    try:
        before = os.fstat(fd)
        if (
            not stat.S_ISREG(before.st_mode)
            or (before.st_uid, before.st_gid) != (0, 0)
            or before.st_nlink != 1
            or stat.S_IMODE(before.st_mode) != ROOT_ROLE_FILE_MODE
            or not 0 < before.st_size <= ROOT_ROLE_RECORD_LIMIT
        ):
            raise InfraError("installed-role initial owner custody refused")
        raw = os.read(fd, ROOT_ROLE_RECORD_LIMIT + 1)
        if len(raw) != before.st_size or _RootRoleFence.stat_identity(
            os.fstat(fd)
        ) != _RootRoleFence.stat_identity(before):
            raise InfraError("installed-role initial owner changed")
        named = os.stat("bootstrap-owner.json", dir_fd=directory, follow_symlinks=False)
        if _RootRoleFence.stat_identity(named) != _RootRoleFence.stat_identity(before):
            raise InfraError("installed-role initial owner was replaced")
    finally:
        os.close(fd)
    body = json.loads(raw)
    actual = os.fstat(directory)
    expected = {
        "format": "linux-gate.role-bootstrap-owner.v1",
        "run": run,
        "dev": actual.st_dev,
        "ino": actual.st_ino,
        "pid": os.getpid(),
        "pgid": os.getpgrp(),
        "session": os.getsid(0),
        "start_ticks": process_start(os.getpid()),
        "boot_id": _root_role_boot_id(
            Path("/proc/sys/kernel/random/boot_id").read_text(encoding="utf-8")
        ),
        "namespaces": _root_role_native_namespaces(),
    }
    if (
        expected["start_ticks"] is None
        or not isinstance(body, dict)
        or raw != _role_canonical(body)
        or _role_canonical(body) != _role_canonical(expected)
    ):
        raise InfraError("installed-role initial native owner binding refused")
    return body


def _root_role_publish_owner(directory: int, run: str) -> None:
    owner = {"run": run, "pid": os.getpid(), **owner_record()}
    raw = _role_canonical(owner)
    fd = os.open(
        "owner.json",
        os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC,
        0o444,
        dir_fd=directory,
    )
    try:
        left = memoryview(raw)
        while left:
            count = os.write(fd, left)
            if count <= 0:
                raise InfraError("installed-role owner publication refused")
            left = left[count:]
        os.fchmod(fd, 0o444)
        os.fsync(fd)
        os.fsync(directory)
    finally:
        os.close(fd)


def _root_role_inner_retire(
    fence: _RootRoleFence | None,
    lock: RouterLock | None,
    scope: _RootRoleScope,
    run: str,
) -> None:
    failure: OSError | InfraError | None = None
    if fence is not None:
        try:
            fence.close()
        except OSError as error:
            failure = error
    if lock is not None:
        try:
            _root_role_release(lock, run)
        except (OSError, InfraError) as error:
            failure = failure or error
    try:
        scope.close()
    except (OSError, InfraError) as error:
        failure = failure or error
    try:
        os.close(3)
    except OSError as error:
        failure = failure or error
    if failure is not None:
        raise InfraError("installed-role final retirement is unconfirmed") from failure


def _root_role_capture_namespace(directory: int, prefix: str = "") -> dict[str, dict[str, Any]]:
    entries: dict[str, dict[str, Any]] = {}
    for name in sorted(os.listdir(directory)):
        if not prefix and name == "namespace-census.json":
            raise InfraError("installed-role namespace census already exists")
        relative = prefix + name
        meta = os.stat(name, dir_fd=directory, follow_symlinks=False)
        if (meta.st_uid, meta.st_gid) != (0, 0):
            raise InfraError("installed-role namespace contains foreign ownership")
        link: str | None = None
        if stat.S_ISDIR(meta.st_mode):
            fd = os.open(
                name,
                os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC,
                dir_fd=directory,
            )
            try:
                if _RootRoleFence.stat_identity(os.fstat(fd)) != _RootRoleFence.stat_identity(meta):
                    raise InfraError("installed-role namespace directory changed")
                entries.update(_root_role_capture_namespace(fd, relative + "/"))
            finally:
                os.close(fd)
        elif stat.S_ISLNK(meta.st_mode):
            if meta.st_nlink != 1:
                raise InfraError("installed-role namespace link count refused")
            link = os.readlink(name, dir_fd=directory)
        elif not stat.S_ISREG(meta.st_mode) or meta.st_nlink != 1:
            raise InfraError("installed-role namespace has unexpected native entries")
        if _RootRoleFence.stat_identity(
            os.stat(name, dir_fd=directory, follow_symlinks=False)
        ) != _RootRoleFence.stat_identity(meta):
            raise InfraError("installed-role namespace changed during capture")
        entries[relative] = {"stat": _RootRoleFence.stat_identity(meta), "link": link}
    return entries


def _root_role_namespace_census(run: str) -> bytes:
    """Capture native identities only after the successful case retired all descendants."""
    scope = _RootRoleScope(run)
    try:
        if scope.directory is None or _root_role_uncertain({"run": run}):
            raise InfraError("installed-role namespace retirement is uncertain")
        try:
            os.waitid(os.P_ALL, 0, os.WEXITED | os.WNOHANG | os.WNOWAIT)
        except ChildProcessError:
            pass
        else:
            raise InfraError("installed-role namespace still has descendants")
        entries = _root_role_capture_namespace(scope.directory)
        scope.verify()
        meta = os.fstat(scope.directory)
        return _role_canonical(
            {
                "format": "linux-gate.role-namespace-census.v1",
                "run": run,
                "dev": meta.st_dev,
                "ino": meta.st_ino,
                "entries": entries,
            }
        )
    finally:
        scope.close()


def _root_role_cached_app(key: str) -> Path:
    """Only reuse the original complete official App venv; never build/install."""
    if venv_key(ROOT) != key:
        raise InfraError("Gate App venv key differs from the actual source locks")
    home = Path(ROUTER_VENVS) / validate_venv_key(key)
    if _read_json_object(home / VENV_MARKER) != venv_marker(key, sys.version.split()[0]):
        raise InfraError("Gate requires the existing complete official cached App venv")
    python = home / "bin/python"
    if not python.is_file() or not os.access(python, os.X_OK):
        raise InfraError("Gate cached App interpreter is unavailable")
    return python


def router_role_inner_main(run: str) -> int:  # noqa: PLR0915 -- Original single native owner lifecycle with fixed Gate selection.
    """Only the protected initial bootstrap can reach this fixed stdlib Root purpose."""
    run = validate_root_role_run(run)
    base = Path(ROOT_ROLE_RUNS) / run
    if base / "source/work" != ROOT or os.getresuid() != (0, 0, 0):
        raise InfraError("installed-role initial source custody refused")
    job, files, _key = load_job(base / "source" / ROUTER_JOB)  # a read: it names the target
    if (
        job.root_control
        not in {
            "sbox-installed-role",
            "sbox-installed-metadata",
            "sbox-installed-gate-read",
            "sbox-installed-gate-write",
        }
        or job.mode != "pytest"
        or job.args
    ):
        raise InfraError("installed-role closed job refused")
    if problems := this_target_problems(target_hostname(job.target)):
        raise InfraError("installed-role target refused: " + "; ".join(problems))
    if os.getpgrp() != os.getpid() or not process_start(os.getpid()):
        raise InfraError("installed-role native process owner refused")
    scope = _RootRoleScope(run)
    lock: RouterLock | None = None
    fence: _RootRoleFence | None = None
    result: dict[str, Any] = {}
    try:
        if scope.directory is None:
            raise InfraError("installed-role protected run is absent")
        _root_role_initial_owner(scope.directory, run)
        _root_role_publish_owner(scope.directory, run)
        lock = RouterLock.acquire(Path(ROUTER_RUNS), run)
        fence = _RootRoleFence(scope, run)  # BEFORE any child or global-prefix effect.
        module = _root_role_module()
        pins = {
            name: hashlib.sha256((ROOT / "scripts" / name).read_bytes()).hexdigest()
            for name in ("linux_gate.py", "linux_si9_root_control.py")
        }
        report = (
            module.run_installed_role(gate_write=True, app_python=_root_role_cached_app(_key))
            if job.root_control == "sbox-installed-gate-write"
            else module.run_installed_role(gate_read=True, app_python=_root_role_cached_app(_key))
            if job.root_control == "sbox-installed-gate-read"
            else module.run_installed_role(metadata=True)
            if job.root_control == "sbox-installed-metadata"
            else module.run_installed_role()
        )
        if job.root_control in {"sbox-installed-gate-read", "sbox-installed-gate-write"}:
            fence.retire(scope, gate_read=True)
        elif job.root_control == "sbox-installed-metadata":
            fence.retire(scope, metadata=True)
        else:
            fence.retire(scope)  # Original native ECHILD and fixed prefix absence.
        result = {
            "machine": os.uname().machine,
            "root_control": report,
            "root_control_source": pins,
            "complete": True,
            "steps": {
                "snapshot": {"exit": 0, "files": files},
                "root-control": {"exit": 0},
                "snapshot-after": {"exit": 0, "files": files},
            },
            "router": {"run": run, "stale_lock": lock.stale},
        }
    finally:
        _root_role_inner_retire(fence, lock, scope, run)
    _write_json(base / ROUTER_RESULT, result)
    encoded_census = _root_role_namespace_census(run)
    fd = os.open(
        base / "namespace-census.json",
        os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC,
        ROOT_ROLE_FILE_MODE,
    )
    try:
        left = memoryview(encoded_census)
        while left:
            written = os.write(fd, left)
            if written <= 0:
                raise InfraError("installed-role namespace census write refused")
            left = left[written:]
        os.fchmod(fd, ROOT_ROLE_FILE_MODE)
        os.fsync(fd)
    finally:
        os.close(fd)
    print(RESULT_MARKER + json.dumps(result), flush=True)
    return EXIT_GREEN


def _router_root_control(
    base: Path,
    job: RouterJob,
    files: int,
    child: ChildRunner,
    keep_fds: Sequence[int],
    steps: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    """Root executes only the fixed initial snapshot entry; never the cached venv."""
    work = base / "work"
    names = ("linux_si9_root_control.py", "linux_gate.py")
    pins = {
        name: hashlib.sha256((work / "scripts" / name).read_bytes()).hexdigest() for name in names
    }
    argv = [ROUTER_PYTHON, "-I", str(work / "scripts/linux_si9_root_control.py"), job.root_control]
    environment = {"PATH": ROUTER_SYSTEM_PATH, "LANG": "C.UTF-8"}
    code, report, tail = child(argv, environment, base, keep_fds)
    steps["root-control"] = {"exit": code, "tail": tail}
    after = check_unpacked(work, files)
    steps["snapshot-after"] = after
    return {
        "machine": os.uname().machine,
        "steps": steps,
        "root_control": (report or {}).get("root_control"),
        "root_control_source": pins,
        "complete": code == 0 and report is not None and after.get("exit") == 0,
    }


def root_control_findings(result: Mapping[str, Any]) -> list[str]:  # noqa: PLR0911 - closed grammar
    """A separate finite native-control grammar, never a pytest/JUnit result."""
    failure = ["the closed SI9 Root control did not provide exact native evidence"]
    steps = result.get("steps")
    if not isinstance(steps, dict) or set(steps) != {"snapshot", "root-control", "snapshot-after"}:
        return failure
    if any(
        type(step.get("exit")) is not int or step["exit"] != 0
        for step in steps.values()
        if isinstance(step, dict)
    ):
        return failure
    if any(not isinstance(step, dict) for step in steps.values()):
        return failure
    report = result.get("root_control")
    if not isinstance(report, dict) or set(report) != {
        "format",
        "case",
        "source",
        "root_uid",
        "child",
        "wait_status",
        "reaped",
        "fifo_writer_closed",
        "child_pid",
        "python_version",
    }:
        return failure
    pins = result.get("root_control_source")
    if (
        not isinstance(pins, dict)
        or set(pins) != {"linux_si9_root_control.py", "linux_gate.py"}
        or any(
            not isinstance(v, str) or re.fullmatch(r"[0-9a-f]{64}", v) is None
            for v in pins.values()
        )
    ):
        return failure
    try:
        expected_source = {
            name: hashlib.sha256((ROOT / "scripts" / name).read_bytes()).hexdigest()
            for name in pins
        }
    except OSError:
        return failure
    if pins != expected_source:
        return failure
    pid = report.get("child_pid")
    if type(pid) is not int or pid <= 0:
        return failure
    expected_child = {
        "pid": pid,
        "uid": [1010] * 3,
        "gid": [1010] * 3,
        "groups": [],
        "caps": dict.fromkeys(("CapInh", "CapPrm", "CapEff", "CapBnd", "CapAmb"), 0),
        "nnp": 1,
        "fd3_fifo": True,
        "fd3_uid": 1010,
        "fd3_gid": 1010,
        "fd3_mode": 0o600,
        "fd3_nlink": 1,
        "kat_in_environment": False,
        "kat_in_argv": False,
        "vault_key_environment_present": False,
        "kat_sha256": hashlib.sha256(b"SI9 public FIFO known-answer fixture v1\n").hexdigest(),
    }
    expected = {
        "format": "linux-gate.root-control.si9-fd3.v1",
        "case": "si9-fd3",
        "source": pins,
        "root_uid": [0] * 3,
        "python_version": "3.14.8",
        "child": expected_child,
        "child_pid": pid,
        "wait_status": 0,
        "reaped": True,
        "fifo_writer_closed": True,
    }
    # Canonical JSON equality distinguishes bool from int; Python dict equality does not.
    matches = json.dumps(report, sort_keys=True) == json.dumps(expected, sort_keys=True)
    return [] if matches else failure


# Actual original external DATA-window receipt grammar constants.
DATA_ENTRY_LIMIT = 256
NAMESPACE_ID_FIELDS = 2


def _role_gate_valid_data_window(value: object) -> bool:  # noqa: C901, PLR0911, PLR0912 -- Fail closed on each external receipt field.
    """External receipt grammar only; DATA decoding establishes no live native fact."""
    if type(value) is not dict or set(value) != {
        "before",
        "after",
        "ownership_window_applied",
        "entries_preserved",
        "restored",
        "ctime_changed",
    }:
        return False
    if value["entries_preserved"] is not True or value["restored"] is not True:
        return False
    before, after = value["before"], value["after"]
    if type(before) is not dict or set(before) != {
        "stat",
        "disposition",
        "xattr_names",
        "entry_count",
        "entry_metadata_sha256",
        "reader_witness",
    }:
        return False
    first = before["stat"]
    fields = {"dev", "ino", "uid", "gid", "mode", "ctime_ns"}
    for row in (first, after):
        if type(row) is not dict or set(row) != fields:
            return False
        if any(type(number) is not int or number < 0 for number in row.values()):
            return False
    if any(first[key] != after[key] for key in fields - {"ctime_ns"}):
        return False
    disposition = before["disposition"]
    states = {
        "ROOT_SAFE": (0, 0, stat.S_IFDIR | 0o755),
        "LEGACY": (1000, 1000, stat.S_IFDIR | 0o750),
    }
    if type(disposition) is not str or disposition not in states:
        return False
    if (first["uid"], first["gid"], first["mode"]) != states[disposition]:
        return False
    if value["ownership_window_applied"] is not (disposition == "LEGACY"):
        return False
    if value["ctime_changed"] is not (first["ctime_ns"] != after["ctime_ns"]):
        return False
    if type(before["xattr_names"]) is not list or before["xattr_names"]:
        return False
    if type(before["entry_count"]) is not int or not 0 <= before["entry_count"] <= DATA_ENTRY_LIMIT:
        return False
    pin = before["entry_metadata_sha256"]
    if type(pin) is not str or re.fullmatch(r"[0-9a-f]{64}", pin) is None:
        return False
    reader = before["reader_witness"]
    if reader is None:
        return True
    if type(reader) is not dict or set(reader) != {
        "pid",
        "start_ticks",
        "uid",
        "gid",
        "groups",
        "nnp",
        "session_owned",
        "caps",
        "namespaces",
    }:
        return False
    if any(type(reader[key]) is not int or reader[key] <= 0 for key in ("pid", "start_ticks")):
        return False
    if reader["uid"] != [1000] * 4 or reader["gid"] != [1000] * 4 or reader["groups"] != []:
        return False
    if type(reader["nnp"]) is not int or reader["nnp"] != 1 or reader["session_owned"] is not True:
        return False
    caps = reader["caps"]
    if type(caps) is not dict or set(caps) != {"CapInh", "CapPrm", "CapEff", "CapBnd", "CapAmb"}:
        return False
    if any(type(number) is not int or number != 0 for number in caps.values()):
        return False
    namespaces = reader["namespaces"]
    if type(namespaces) is not dict or set(namespaces) != {
        "user",
        "mnt",
        "pid",
        "net",
        "ipc",
        "uts",
        "cgroup",
    }:
        return False
    return all(
        type(row) is list
        and len(row) == NAMESPACE_ID_FIELDS
        and all(type(number) is int and number >= 0 for number in row)
        for row in namespaces.values()
    )


def root_role_findings(  # noqa: C901, PLR0911, PLR0912 -- Original strict grammar plus distinct Gate DATA receipt.
    result: Mapping[str, Any],
    inputs: Mapping[str, Any],
    *,
    metadata: bool = False,
    gate_read: bool = False,
    gate_write: bool = False,
) -> list[str]:
    """DATA grammar only; native Source/image/transport custody remains separately required."""
    failure = ["the closed installed ARM control did not provide exact native component evidence"]
    report = result.get("root_control")
    if not isinstance(report, dict) or result.get("complete") is not True:
        return failure
    pid = report.get("root_pid")
    if type(pid) is not int or pid <= 0:
        return failure
    if any(
        type(inputs.get(name)) is not str or re.fullmatch(pattern, inputs[name]) is None
        for name, pattern in (("head", r"[0-9a-f]{40}"), ("source_sha256", r"[0-9a-f]{64}"))
    ):
        return failure
    expected = {
        "format": "linux-gate.root-control.sbox-installed-role.v1",
        "case": "sbox-installed-role",
        "root_uid": [0, 0, 0],
        "root_gid": [0, 0, 0],
        "root_pid": pid,
        "machine": "aarch64",
        "python_version": "3.14.8",
        "source_head": inputs.get("head"),
        "source_sha256": inputs.get("source_sha256"),
        "source_files": inputs.get("source_files"),
        "package_files": inputs.get("package_files"),
        "payload_files": 7,
        "oracle_ast_sha256": "07a7a861a418065e879f5a7c1c8f50dcc9a96dff03025d51a324c12ea3911de3",
        "oracle_assertions": 18,
        "oracle_wait_status": 0,
        "source_before_after_held": True,
        "cleanup": "COMPLETE",
        "removed_prefixes": [
            "/run/trader-image-control",
            "/run/sbox-local",
            "/opt/sbox-bootstrap",
            "/opt/bootstrap",
            "/opt/wheels",
            "/usr/local/lib/trader-vps",
        ],
        "runtime_fixture_precreated": True,
        "product_runtime_creation_accepted": False,
        "slot_or_initialization_accepted": False,
        "final_arm_image_accepted": False,
    }
    if metadata:
        expected.update(
            format="linux-gate.root-control.sbox-installed-metadata.v1",
            case="sbox-installed-metadata",
            payload_files=8,
            oracle_ast_sha256="c85cfddc36f2186cb0f9efe60008c1cbf85cc9c6ed5a179d2ab13b8000d0e538",
            oracle_assertions=15,
        )
        expected["removed_prefixes"] = [
            "/run/trader-sbox-channel",
            "/run/trader-image-control",
            "/run/sbox-local",
            "/opt/sbox-bootstrap",
            "/opt/bootstrap",
            "/opt/wheels",
            "/usr/local/lib/trader-vps",
        ]
    if gate_read or gate_write:
        if not _role_gate_valid_data_window(report.get("data_window")):
            return failure
        expected["data_window"] = report["data_window"]
        expected.update(
            format="linux-gate.root-control.sbox-installed-gate-read.v1",
            case="sbox-installed-gate-read",
            payload_files=8,
        )
        for name in ("oracle_ast_sha256", "oracle_assertions", "oracle_wait_status"):
            expected.pop(name)
        expected["gate_read"] = {
            "server": {"mode": "serve", "uid": [1010] * 3, "gid": [1010] * 3},
            "ordinary": {"mode": "ordinary", "uid": [1000] * 3, "policy_read": "REFUSED"},
            "core": {
                "mode": "core",
                "uid": [1001] * 3,
                "outcome": "NOT_READY",
                "reason": "KEY_MISSING",
                "wrong_purpose": "REFUSED_BEFORE_FRAME_SEND",
            },
            "revoked": {"mode": "revoked", "uid": [1001] * 3, "policy_read": "REFUSED"},
        }
        expected["removed_prefixes"] = [
            "/run/trader-sbox",
            "/run/trader-sbox-channel",
            "/run/trader-image-control",
            "/run/sbox-local",
            "/opt/sbox-bootstrap",
            "/opt/bootstrap",
            "/opt/wheels",
            "/usr/local/lib/trader-vps",
        ]
    if gate_write:
        expected.update(
            format="linux-gate.root-control.sbox-installed-gate-write.v1",
            case="sbox-installed-gate-write",
        )
        expected.pop("gate_read")
        expected["gate_write"] = {
            "server": {"mode": "serve-keyed", "uid": [1010] * 3, "gid": [1010] * 3},
            "core": {
                "mode": "core-keyed",
                "uid": [1001] * 3,
                "positive": "SENT_200",
                "software_lock": "SBOX_SOFTWARE_LOCK_MISSING",
                "attacks": {
                    "envelope": "GUARD.ALLOWLIST",
                    "smuggled_auth": "GUARD.ALLOWLIST",
                    "write_as_read": "GUARD.ALLOWLIST",
                    "noncanonical_unicode": "CLOSED_NONCANONICAL",
                    "oversize": "CLOSED_FRAME_CAP",
                },
                "vault_read": "EACCES",
                "process_canary": "ABSENT",
            },
            "ordinary": {
                "mode": "uid-negative",
                "uid": [1000] * 3,
                "socket": "CLOSED_AT_ACCEPT",
                "vault_read": "EACCES",
                "process_canary": "ABSENT",
            },
            "adversary": {
                "mode": "uid-negative",
                "uid": [1012] * 3,
                "socket": "CLOSED_AT_ACCEPT",
                "vault_read": "EACCES",
                "process_canary": "ABSENT",
            },
            "complete": {
                "mode": "complete-keyed",
                "posts": 1,
                "signed": "VERIFIED",
                "time": "PROBED",
                "journal": "SENT",
                "audit": "VERIFIED",
                "forbidden_uids": [1000, 1012],
                "canary": "ABSENT",
            },
        }
    if _role_canonical(report) != _role_canonical(expected):
        return failure
    steps = result.get("steps")
    if not isinstance(steps, dict) or set(steps) != {"snapshot", "root-control", "snapshot-after"}:
        return failure
    if any(
        not isinstance(value, dict) or type(value.get("exit")) is not int or value["exit"] != 0
        for value in steps.values()
    ):
        return failure
    pins = result.get("root_control_source")
    expected_pins = {
        name: hashlib.sha256((ROOT / "scripts" / name).read_bytes()).hexdigest()
        for name in ("linux_gate.py", "linux_si9_root_control.py")
    }
    if pins != expected_pins or result.get("machine") != ROUTER_MACHINE:
        return failure
    for name in ("source_files", "package_files"):
        if type(inputs.get(name)) is not int or inputs[name] <= 0:
            return failure
    return []


def router_findings(job: RouterJob, result: Mapping[str, Any]) -> list[str]:
    """The strict findings of a complete router run: it must have run on aarch64; the spot check
    is judged as before (any skip is RED), the legs by the gate's rules with ``job.floors``."""
    steps = result.get("steps", {})
    findings: list[str] = []
    if result.get("machine") != ROUTER_MACHINE:
        findings.append(f"the run reports machine {result.get('machine')!r}, not "
                        f"{ROUTER_MACHINE}: it did not run on the router")  # fmt: skip
    if job.root_control:
        return findings + root_control_findings(result)
    if job.mode == "arm64":
        expected = (*ROUTER_SETUP, *(f"{s}-{SPOT_PART}" for s in PART_SETUP), *SPOT_STEPS)
        findings += [f"step {name} did not run" for name in expected if name not in steps]
        return findings + single_findings(steps)
    return findings + router_leg_findings(steps, job.floors)


def router_role_main(label: str, job: RouterJob, link: RouterLink | None = None) -> int:
    """A finite component report, never an accepted pytest leg or full phase."""
    link = link or RouterLink.default(job.target)
    run_dir = new_run_directory(validate_label(label), _root_role_cache() / "linux-gate")
    try:
        run, result, removed, counts = _router_role_run(link, label, job, run_dir)
    except (OSError, ValueError, InfraError) as error:
        _write_json(
            run_dir / "summary.json",
            {
                "verdict": "INFRA",
                "qualification": "UNQUALIFIED",
                "error_class": type(error).__name__,
                "native_case": job.root_control,
                "pytest_leg_accepted": False,
                "phase_accepted": False,
                "head": git_head(),
                "target": target_record(link.target),
            },
        )
        return EXIT_INFRA
    findings = root_role_findings(
        result or {},
        counts["role_inputs"],
        metadata=job.root_control == "sbox-installed-metadata",
        gate_read=job.root_control == "sbox-installed-gate-read",
        gate_write=job.root_control == "sbox-installed-gate-write",
    )
    if not removed:
        findings.append("the owned namespace was not proven retired")
    verdict = "RED" if findings else "GREEN"
    _write_json(
        run_dir / "summary.json",
        {
            **(result or {}),
            "verdict": verdict,
            "qualification": "UNQUALIFIED"
            if findings
            else (
                "NATIVE_GATE_KEYED_WRITE_COMPONENT_ONLY"
                if job.root_control == "sbox-installed-gate-write"
                else "NATIVE_GATE_READ_PREREQUISITE_ONLY"
                if job.root_control == "sbox-installed-gate-read"
                else "INSTALLED_ARM_METADATA_COMPONENT_ONLY"
                if job.root_control == "sbox-installed-metadata"
                else "INSTALLED_ARM_MAINTENANCE_COMPONENT_ONLY"
            ),
            "findings": findings,
            "pack": counts,
            "run": str(Path(ROOT_ROLE_RUNS) / run),
            "target": target_record(link.target),
            "namespace_removed": removed,
            "pytest_leg_accepted": False,
            "phase_accepted": False,
        },
    )
    print(
        f"{verdict} {label}: {job.root_control} component only; {shown(run_dir)}; "
        f"{target_note(link.target)}"
    )
    return EXIT_RED if findings else EXIT_GREEN


def router_main(label: str, job: RouterJob, link: RouterLink | None = None) -> int:
    """One router job: run it (``_router_run``) and judge its result strictly."""
    if job.root_control in {
        "sbox-installed-role",
        "sbox-installed-metadata",
        "sbox-installed-gate-read",
        "sbox-installed-gate-write",
    }:
        return router_role_main(label, job, link)
    link = link or RouterLink.default(job.target)
    run_dir = new_run_directory(label)
    run, result, removed, counts = _router_run(link, label, job, run_dir)
    side = (result or {}).get("router", {})  # the router's own notes: stale lock, swept runs
    summary: dict[str, Any] = {
        **(result or {}),
        "label": label,
        "head": git_head(),
        "job": {
            "mode": job.mode,
            "leg": job.leg,
            "args": list(job.args),
            "selections": {leg: list(part.args) for leg, part in job.parts() if part.legs},
            "floors": dict(job.floors),
            **({"root_control": job.root_control} if job.root_control else {}),
        },
        "router": {
            **side,
            "host": link.target.host,
            "run": f"{ROUTER_RUNS}/{run}",
            "removed": removed,
        },
        "target": target_record(link.target),
        "pack": counts,
        "policy": skip_policy(ROUTER_ALLOWED_SKIPS),
    }
    if result is None or not result.get("complete"):
        steps = (result or {}).get("steps", {})
        problems = [f"step {s} failed with exit {o.get('exit')}: {str(o.get('tail', ''))[-300:]}"
                    for s, o in steps.items() if o.get("exit") != 0] or [
            "no result came back from the router"]  # fmt: skip
        _write_json(run_dir / "summary.json", {**summary, "verdict": "INFRA", "findings": problems})
        for problem in problems:
            print(f"  - {problem}")
        print(
            f"RED {label}: router {job.step}: the run could not be judged ({shown(run_dir)}); "
            f"{target_note(link.target)}"
        )
        return EXIT_INFRA
    if job.mode == DEPENDENCY_MODE:
        findings = dependency_findings(result, counts.get("dependency_plan"))
        if not removed:
            findings.append("dependency original native namespace retirement is unproven")
        if not findings:
            with (run_dir / "resolution.json").open("xb") as output:
                output.write(dependency_resolution_bytes(result))
        verdict = "RED" if findings else "GREEN"
        _write_json(
            run_dir / "summary.json",
            {
                **summary,
                "verdict": verdict,
                "findings": findings,
                "qualification": DEPENDENCY_QUALIFICATION,
                "pytest_leg_accepted": False,
                "phase_accepted": False,
            },
        )
        print(f"{verdict} {label}: dependency-resolve BUILD_DATA_ONLY; {shown(run_dir)}")
        return EXIT_RED if findings else EXIT_GREEN
    findings = router_findings(job, result)
    if job.mode != "arm64" and not job.root_control:
        observed = observe({"router": {"steps": result.get("steps", {})}})
        about = {"label": label, "run": run_dir.name, "head": summary["head"]}
        _write_json(run_dir / "observed-results.json", observed_results(observed, about))
        _write_json(run_dir / "failures.json", {**about, "failures": failure_evidence(observed)})
    verdict = "RED" if findings else "GREEN"
    _write_json(run_dir / "summary.json", {**summary, "verdict": verdict, "findings": findings})
    for finding in findings:
        print(f"  - {finding}")
    counted = "; ".join(f"{step} {dict(c)}" for step, c in _counts({"router": result}).items())
    where = f"{shown(run_dir)}; {target_note(link.target)}"
    if findings:
        print(
            f"RED {label}: router {job.step}: {len(findings)} strict finding(s); {counted}; {where}"
        )
        return EXIT_RED
    print(f"GREEN {label}: router {job.step}: strict checks passed; {counted}; {where}")
    return EXIT_GREEN


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n", maxsplit=1)[0])
    commands = parser.add_subparsers(dest="command", required=True)
    dependency = commands.add_parser(
        DEPENDENCY_MODE, help="actual native additive LAB resolution; BUILD_DATA_ONLY"
    )
    dependency.add_argument("--label", required=True)
    dependency.add_argument("--target", choices=("x86", "test5"), default="x86")
    dependency.add_argument("--image", required=True)
    dependency.add_argument("--uploaded-prior-to", required=True)
    image = commands.add_parser("image", help="build the runner image if its key changed")
    image.add_argument("--rebuild", action="store_true")
    image.add_argument("--arch", choices=sorted(IMAGE_REPOSITORIES), default="amd64")
    gate = commands.add_parser(
        "gate", help="GATE(label): strict tools, the full suite in leg B and LEG_A_TESTS in leg A"
    )
    gate.add_argument("--label", required=True)
    gate.add_argument(
        "--serial", action="store_true", help="run the tools and both pytest legs sequentially"
    )
    pytest_parser = commands.add_parser("pytest", help="one pytest leg, no verdict")
    pytest_parser.add_argument("--leg", choices=LEGS, default="B")
    pytest_parser.add_argument("--label", default="adhoc")
    pytest_parser.add_argument("rest", nargs=argparse.REMAINDER)
    tool = commands.add_parser("tool", help="one tool step (or all)")
    tool.add_argument("name", choices=(*TOOL_STEPS, "all"))
    tool.add_argument("--label", default="adhoc")
    arm64 = commands.add_parser("arm64", help="the arm64 spot check, natively on the router")
    arm64.add_argument("--label", required=True)
    router_pytest = commands.add_parser("router-pytest", help="one pytest leg on the router")
    router_pytest.add_argument("--leg", choices=LEGS, required=True)
    router_pytest.add_argument("--label", default="adhoc")
    router_pytest.add_argument(
        "--root-control",
        choices=(
            "si9-fd3",
            "sbox-installed-role",
            "sbox-installed-metadata",
            "sbox-installed-gate-read",
            "sbox-installed-gate-write",
        ),
        default="",
    )
    router_pytest.add_argument("rest", nargs=argparse.REMAINDER)
    router_gate = commands.add_parser(
        "router-gate", help="the gate's two legs on the router (leg B: the full suite)"
    )
    router_gate.add_argument("--label", required=True)
    for router_parser in (arm64, router_pytest, router_gate):
        router_parser.add_argument(
            "--target",
            choices=tuple(ROUTER_TEST_TARGETS),
            default=ROUTER_DEFAULT_TARGET,
            help="the test container: test (trader-test, the default), test2 or test3",
        )
    lock = commands.add_parser("lock", help="withdrawn: its aarch64 resolution was emulated")
    lock.add_argument("--uploaded-prior-to", metavar="UTC_INSTANT")
    run = commands.add_parser("run", help="one command with network, no secrets")
    run.add_argument("--label", default="run")
    run.add_argument("rest", nargs=argparse.REMAINDER)
    inner = commands.add_parser("inner", help=argparse.SUPPRESS)
    inner.add_argument("mode", choices=("tools", "pytest", "arm64", "run"))
    inner.add_argument("--only", action="append", choices=TOOL_STEPS)
    inner.add_argument("--leg", choices=LEGS, default="B")
    inner.add_argument("--router-run")
    inner.add_argument("--venv")
    inner.add_argument("rest", nargs=argparse.REMAINDER)
    for name in ("router-inner", "router-clean", "router-role-inner"):
        router_side = commands.add_parser(name, help=argparse.SUPPRESS)
        router_side.add_argument("--run", required=True)
        if name == "router-clean":
            router_side.add_argument("--owner-pgid", type=int)
            router_side.add_argument("--owner-start", type=int)
            router_side.add_argument("--job-sha256", default="")
    return parser


# The subcommands that run on the router itself (started by the laptop's remote commands only).
ROUTER_SIDE: Final[Mapping[str, Callable[[argparse.Namespace], int]]] = {
    "router-inner": lambda args: router_inner_main(args.run),
    "router-clean": lambda args: router_clean_main(
        args.run,
        expected_owner=(
            {"pgid": args.owner_pgid, "leader_start": args.owner_start}
            if args.owner_pgid is not None or args.owner_start is not None or args.job_sha256
            else None
        ),
        expected_job_sha256=args.job_sha256,
    ),
    "router-role-inner": lambda args: router_role_inner_main(args.run),
}


def _rest(values: Sequence[str]) -> list[str]:
    return list(values[1:]) if values[:1] == ["--"] else list(values)


def _dispatch(args: argparse.Namespace) -> int:  # noqa: PLR0911 -- Seven closed CLI operations.
    if args.command == "inner":
        args.rest = _rest(args.rest)
        return inner_main(args)
    if args.command in ROUTER_SIDE:
        return ROUTER_SIDE[args.command](args)
    if args.command == "image":
        ensure_image(args.arch, rebuild=args.rebuild)
        print(f"GREEN image: {runner_tag(args.arch)[0]}")
        return EXIT_GREEN
    if args.command == "lock":
        raise UsageError(
            f"lock is withdrawn: its aarch64 resolution ran in an emulated container, and "
            f"{EMULATION_WITHDRAWN}; the locks in the tree stay as they are"
        )
    label = validate_label(args.label)
    if args.command == DEPENDENCY_MODE and args.target == "x86":
        return dependency_x86_main(label, args.image, args.uploaded_prior_to)
    if args.command == "gate":
        return gate_main(label, serial=True) if args.serial else gate_main(label)
    job = _router_job_of(args)
    if job is not None:
        return router_main(label, job)
    return _dispatch_single(args, label)


def _router_job_of(args: argparse.Namespace) -> RouterJob | None:
    """The router job of a router subcommand (``arm64`` is the spot check on the router), on the
    test container ``--target`` names (the default when it names none)."""
    target = getattr(args, "target", ROUTER_DEFAULT_TARGET)
    if args.command == DEPENDENCY_MODE:
        return RouterJob(
            DEPENDENCY_MODE,
            target=target,
            dependency_image=args.image,
            dependency_cutoff=args.uploaded_prior_to,
        )
    if args.command == "arm64":
        return RouterJob("arm64", target=target)
    if args.command == "router-pytest":
        return RouterJob(
            "pytest", args.leg, tuple(_rest(args.rest)), getattr(args, "root_control", ""), target
        )
    if args.command == "router-gate":
        return RouterJob("legs", target=target)
    return None


def _dispatch_single(args: argparse.Namespace, label: str) -> int:
    tag = ensure_image("amd64")
    if args.command == "pytest":
        spec = leg_spec(tag, label, args.leg, _rest(args.rest))
        return _single(f"pytest-{args.leg}", spec, label, PYTEST_TIMEOUT_S)
    if args.command == "tool":
        names = TOOL_STEPS if args.name == "all" else (args.name,)
        return _single("tools", tools_spec(tag, label, names), label, TOOLS_TIMEOUT_S)
    command = _rest(args.rest)
    if not command:
        raise UsageError("run needs a command after --")
    spec = ContainerSpec(
        image=tag,
        command=inner_command("run", rest=command),
        network=True,
        mounts=(source_mount(ROOT), Mount(target=SCRATCH)),
        labels=_labels(label, "run"),
    )
    return _single("run", spec, label, PYTEST_TIMEOUT_S)


def main(argv: Sequence[str] | None = None) -> int:
    """Command line entry point."""
    args = _parser().parse_args(argv)
    try:
        return _dispatch(args)
    except UsageError as exc:
        print(f"usage: {exc}", file=sys.stderr)
        return EXIT_USAGE
    except InfraError as exc:
        print(f"RED infrastructure: {exc}")
        return EXIT_INFRA


E18_TEST: Final = "tests/integration/service/test_socket_linux.py"
E18_NODE: Final = E18_TEST + "::test_real_uid1000_reaches_core_owned_tool_but_not_core_socket"
E18_WRAPPER_HEAD_FIELDS: Final = 5
E18_INPUT_MOUNT: Final = "/run/si5-e18-input"
E18_PREFIX: Final = "/run/si5-e18-tool-fixture"


def _e18_selected(args: Sequence[str]) -> bool:
    """Resource preparation only; never a change to collection, scope or acceptance."""
    paths: list[str] = []
    value = False
    for argument in args:
        if value:
            value = False
        elif argument in ROUTER_PYTEST_VALUED:
            value = True
        elif argument.startswith("tests"):
            paths.append(argument.rstrip("/"))
    return not paths or any(
        path == E18_NODE
        or ("::" not in path and (path == E18_TEST or E18_TEST.startswith(path + "/")))
        for path in paths
    )


def _e18_courier(staging: Path, pack: Path, arch: str) -> dict[str, Any]:
    """Current governed source plus exact locked public wheel DATA, no cache execution."""
    source, packed = _role_pack_inputs(pack)
    manifest = json.loads(source["deps/lock-manifest.json"])
    packages = manifest["locks"]["deps/locks/core.lock"]
    rows = [
        wheel
        for package in packages
        for wheel in package["wheels"]
        if wheel["arch"] in {arch, "any"}
    ]
    if len(rows) != len(packages):
        raise InfraError("E18 exact Core wheel architecture closure refused")
    directory = _root_role_cache() / "p5-e18-native-uid-proof-20261126/core-wheels" / arch
    wheels: dict[str, bytes] = {}
    for row in rows:
        name = row["wheel"]
        if "/" in name or "\\" in name or not name.endswith(".whl"):
            raise InfraError("E18 fixed wheel name refused")
        data = _role_host_artifact(directory / name, 32 * 1024 * 1024)
        if (
            hashlib.sha256(data).hexdigest() != row["sha256"]
            or ("--hash=sha256:" + row["sha256"]).encode("ascii")
            not in source["deps/locks/core.lock"]
        ):
            raise InfraError("E18 approved locked wheel bytes unavailable")
        wheels[name] = data
    payload = staging / "payload.tar.gz"
    with (
        payload.open("xb") as output,
        gzip.GzipFile(fileobj=output, mode="wb", mtime=0) as zipped,
        tarfile.open(fileobj=zipped, mode="w") as archive,
    ):
        files = {
            **{"source/" + name: data for name, data in source.items()},
            **{"wheels/" + name: data for name, data in wheels.items()},
            "job.json": packed[ROUTER_JOB],
        }
        for name, data in sorted(files.items()):
            archive.addfile(_tar_member(name, size=len(data)), io.BytesIO(data))
    digest = _sha256_of(payload)
    (staging / "payload.sha256").write_text(digest + "\n", encoding="utf-8")
    evidence = {
        "purpose": "original C4/E18 input custody only, not native or phase acceptance",
        "sha256": digest,
        "arch": arch,
        "source_pack_sha256": _sha256_of(pack),
        "core_lock_sha256": hashlib.sha256(source["deps/locks/core.lock"]).hexdigest(),
        "wheels": {row["wheel"]: row["sha256"] for row in rows},
    }
    _write_json(staging / "inputs.json", evidence)
    return evidence


def _e18_docker_spec(spec: ContainerSpec, log: Path) -> ContainerSpec:
    if (
        len(spec.command) < E18_WRAPPER_HEAD_FIELDS
        or spec.command[2] != f"{SOURCE_MOUNT}/{FIXTURE_SCRIPT}"
    ):
        return spec
    original = spec.command[5:]
    if "pytest" not in original:
        return spec
    tail = original[original.index("pytest") + 1 :]
    if not _e18_selected(tail):
        return spec
    staging = log.parent / (log.stem + "-e18-inputs")
    staging.mkdir()
    pack = staging / ROUTER_PACK
    write_pack(ROOT, snapshot_files(ROOT), pack, {"purpose": "e18-docker-source"})
    _e18_courier(staging, pack, "x86_64")
    return replace(
        spec,
        mounts=(
            *spec.mounts,
            Mount(target=E18_INPUT_MOUNT, source=str(staging), kind="bind", readonly=True),
        ),
    )


def _e18_module() -> ModuleType:
    # Both callers load these exact bytes from the official readonly/captured source first.
    return sys.modules["_governed_e18_control"]


def _e18_stale_prefix(expected_run: str) -> bool:
    prefix = Path(E18_PREFIX)
    if not prefix.exists() and not prefix.is_symlink():
        return False
    meta = prefix.lstat()
    if (
        not expected_run
        or not stat.S_ISDIR(meta.st_mode)
        or (meta.st_uid, meta.st_gid) != (0, 0)
        or meta.st_mode & 0o022
    ):
        raise InfraError("E18 foreign or active input prefix refused")
    owner = json.loads(_e18_module()._role_source_data(prefix / "owner.json"))  # noqa: SLF001 -- Existing protected Root resource reader.
    if owner != {"format": "si5-e18-inputs.v1", "run": expected_run}:
        raise InfraError("E18 prefix does not belong to the retired run")
    # Caller holds RouterLock after its original real process-group retirement proof.
    return _remove_entry(prefix)


_E18_INPUT_BOOTSTRAP: Final = r"""
import hashlib, importlib.util, io, os, re, stat, sys, tarfile
from pathlib import Path
run, expected, operation = sys.argv[1:]
if (
    re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}-\d{8}T\d{6}Z", run) is None
    or re.fullmatch(r"[0-9a-f]{64}", expected) is None
    or operation not in {"start", "clean"}
):
    raise SystemExit("E18_FIXED_INPUT_REFUSED")
path = Path('/run') / ('si5-e18-input-' + run + '.tar.gz')
fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
try:
    before = os.fstat(fd)
    if (
        not stat.S_ISREG(before.st_mode)
        or (before.st_uid, before.st_gid) != (0,0)
        or before.st_nlink != 1
        or before.st_mode & 0o022
        or not 0 < before.st_size <= 512*1024*1024
    ):
        raise SystemExit("E18_ROOT_INPUT_REFUSED")
    os.fchmod(fd,0o600)
    with os.fdopen(os.dup(fd),'rb') as stream:
        raw = stream.read(before.st_size+1)
    current = os.fstat(fd)
    named = path.lstat()
    if (
        len(raw) != before.st_size
        or (
            before.st_dev,before.st_ino,before.st_size,before.st_mtime_ns
        ) != (
            current.st_dev,current.st_ino,current.st_size,current.st_mtime_ns
        )
        or (current.st_dev,current.st_ino) != (named.st_dev,named.st_ino)
        or hashlib.sha256(raw).hexdigest() != expected
    ):
        raise SystemExit("E18_CAPTURE_CHANGED")
    with tarfile.open(fileobj=io.BytesIO(raw),mode='r:gz') as archive:
        member = archive.getmember('source/scripts/linux_si9_root_control.py')
        if not member.isfile() or member.size > 32*1024*1024:
            raise SystemExit("E18_HELPER_REFUSED")
        with archive.extractfile(member) as stream:
            helper = stream.read(member.size+1)
    def load(name,data,file):
        import types
        module=types.ModuleType(name)
        module.__file__=file
        sys.modules[name]=module
        exec(compile(data,file,'exec'),module.__dict__)
        return module
    root='/run/si5-e18-tool-fixture/inputs/code/'
    control=load('_governed_e18_control',helper,root+'scripts/linux_si9_root_control.py')
    source,wheels,job=control.e18_courier(raw)
    gate=load('_governed_e18_gate',source['scripts/linux_gate.py'],root+'scripts/linux_gate.py')
    if operation == 'start':
        code=gate.router_inner_main(run,e18_inputs=(source,wheels,job))
    else:
        code=gate.router_clean_main(run,e18=True)
        if code == 0:
            now=path.lstat()
            if (now.st_dev,now.st_ino) != (before.st_dev,before.st_ino):
                raise SystemExit("E18_INPUT_RETIREMENT_REFUSED")
            path.unlink()
    raise SystemExit(code)
finally:
    os.close(fd)
"""


def _e18_command(run: str, digest: str, operation: str, mode: str = "pytest") -> str:
    validate_run(run)
    if re.fullmatch(r"[0-9a-f]{64}", digest) is None or operation not in {"start", "clean"}:
        raise UsageError("E18 fixed input binding refused")
    argv = [ROUTER_PYTHON, "-I", "-S", "-B", "-c", _E18_INPUT_BOOTSTRAP, run, digest, operation]
    if operation == "start":
        if mode not in ROUTER_BUDGETS:
            raise UsageError("E18 unknown existing router mode")
        argv = [
            "timeout",
            "-k",
            str(ROUTER_KILL_GRACE_S),
            str(ROUTER_BUDGETS[mode]),
            *ROUTER_IONICE,
            "nice",
            "-n",
            str(ROUTER_NICE),
            *argv,
        ]
    return "exec " + shlex.join(argv)


def _loaded_job(
    document: object, path: Path = Path("<captured E18 job>")
) -> tuple[RouterJob, int, str]:
    if not isinstance(document, dict) or document.get("schema") != ROUTER_JOB_SCHEMA:
        raise UsageError(f"{path} is not a {ROUTER_JOB_SCHEMA} document")
    args, files = document.get("args"), document.get("files")
    if not isinstance(args, list) or type(files) is not int or files < 1:
        raise UsageError(f"{path}: the pytest arguments or the file count are invalid")
    root_control = document.get("root_control", "")
    if not isinstance(root_control, str):
        raise UsageError("invalid Root control")
    target = validate_target(document.get("target", ROUTER_DEFAULT_TARGET))
    job = RouterJob(
        str(document.get("mode")),
        str(document.get("leg")),
        tuple(args),
        root_control,
        target,
        dependency_image=document.get("dependency_image", ""),
        dependency_cutoff=document.get("dependency_cutoff", ""),
    )
    return job, files, validate_venv_key(str(document.get("venv")))


# One closed cleanup before any native program starts. Uploaded bytes are never consumed here.
_E18_PRESTART_CLEAN: Final = r"""
import os, re, stat, sys
run = sys.argv[1]
if re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}-\d{8}T\d{6}Z", run) is None:
    raise SystemExit("E18_PRESTART_RUN_REFUSED")
if os.getresuid() != (0,0,0) or os.getresgid() != (0,0,0):
    raise SystemExit("E18_PRESTART_ROOT_REFUSED")
flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
fds = []
try:
    parent = os.open('/run', flags)
    fds.append(parent)
    info = os.fstat(parent)
    if (info.st_uid,info.st_gid) != (0,0) or info.st_mode & 0o022:
        raise SystemExit("E18_PRESTART_PARENT_REFUSED")
    leaf = 'si5-e18-input-' + run + '.tar.gz'
    try:
        fd = os.open(leaf, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW | os.O_CLOEXEC,
                     dir_fd=parent)
    except FileNotFoundError:
        pass
    else:
        fds.append(fd)
        info = os.fstat(fd)
        named = os.stat(leaf,dir_fd=parent,follow_symlinks=False)
        if (not stat.S_ISREG(info.st_mode) or (info.st_uid,info.st_gid) != (0,0)
                or info.st_nlink != 1 or info.st_mode & 0o022
                or (info.st_dev,info.st_ino) != (named.st_dev,named.st_ino)):
            raise SystemExit("E18_PRESTART_INPUT_REFUSED")
        os.unlink(leaf,dir_fd=parent)
    # The courier is attempted BEFORE the snapshot upload, so this owned run must be empty.
    # Held parents/no-follow and rmdir refuse links, replacements and unexpected contents.
    data = os.open('/data', flags)
    fds.append(data)
    runs = os.open('test-runs', flags, dir_fd=data)
    fds.append(runs)
    try:
        directory = os.open(run, flags, dir_fd=runs)
    except FileNotFoundError:
        pass
    else:
        fds.append(directory)
        info = os.fstat(directory)
        named = os.stat(run,dir_fd=runs,follow_symlinks=False)
        if ((info.st_uid,info.st_gid,stat.S_IMODE(info.st_mode)) != (1000,1000,0o700)
                or (info.st_dev,info.st_ino) != (named.st_dev,named.st_ino)):
            raise SystemExit("E18_PRESTART_DIRECTORY_REFUSED")
        os.rmdir(run,dir_fd=runs)
finally:
    # Ambiguous numeric closes are never retried; attempt every independently owned FD.
    failure = None
    for fd in reversed(fds):
        try:
            os.close(fd)
        except OSError as error:
            failure = failure or error
    if failure is not None:
        raise failure
"""


def _e18_prestart_clean_command(run: str) -> str:
    """Exact Root courier leaf plus empty owned run only; no uploaded code or new public API."""
    validate_run(run)
    return "exec " + shlex.join((ROUTER_PYTHON, "-I", "-S", "-B", "-c", _E18_PRESTART_CLEAN, run))


if __name__ == "__main__":
    raise SystemExit(main())
