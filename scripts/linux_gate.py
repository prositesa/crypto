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
from ``trader_domain.clock`` inside the container. The closed CLI incident
census/retire command separately uses the same central Clock for before/finally-after
remote-read development metadata. Windows may read its already existing repository
development dependencies without processing .pth files or writing package bytecode.
The transport retains the selected interpreter; this is not Windows product runtime.

Exit codes: 0 GREEN, 1 RED, 2 usage error, 3 infrastructure (Docker, image, timeout, no result).

Inside a container the same file runs as ``python -I /src/scripts/linux_gate.py inner ...`` and
pytest loads it as a plugin (``-p scripts.linux_gate``) that records every outcome as JSON.
"""

import argparse
import ast
import builtins
import errno
import fnmatch
import gzip
import hashlib
import importlib.util
import inspect
import io
import itertools
import json
import math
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
import zipfile
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from contextlib import AbstractContextManager, nullcontext, suppress
from dataclasses import dataclass, field, replace
from datetime import datetime
from http import HTTPStatus
from pathlib import Path
from types import MappingProxyType, ModuleType
from typing import IO, TYPE_CHECKING, Any, Final, Protocol, Self, cast

if TYPE_CHECKING:
    from trader_domain.clock import Clock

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
ROUTER_MODES: Final = ("pytest", "arm64", "legs")
RELEASE_NATIVE_CASE: Final = "release-native-observe-hold"
BRAIN_CLI_NATIVE_CASE: Final = "brain-cli-installed"
BRAIN_CLI_APPROVED_NATIVE_CASE: Final = "brain-cli-approved-installed"
_BRAIN_CLI_NATIVE_CASES: Final = frozenset({BRAIN_CLI_NATIVE_CASE, BRAIN_CLI_APPROVED_NATIVE_CASE})
BRAIN_COMPOSED_NATIVE_CASE: Final = "brain-b6-composed"
BRAIN_SIGNIN_TTL_NATIVE_CASE: Final = "brain-b6-signin-ttl"
_B6_FIXED_NATIVE_CASES: Final = frozenset(
    {BRAIN_COMPOSED_NATIVE_CASE, BRAIN_SIGNIN_TTL_NATIVE_CASE}
)
_B6_SIGNIN_TTL_ROOT_SECONDS: Final = 1200
_PUBLIC_NATIVE_CASES: Final = _BRAIN_CLI_NATIVE_CASES | {
    RELEASE_NATIVE_CASE,
    BRAIN_COMPOSED_NATIVE_CASE,
    BRAIN_SIGNIN_TTL_NATIVE_CASE,
}
_BRAIN_APPROVED_LEAF: Final = "claude-cli-2.1.292-approved.tar.gz"
_BRAIN_APPROVED_BYTES: Final = 110_318_926
_BRAIN_APPROVED_SHA256: Final = "aa1cb6e9662c6b91bf9a9ba39195f0d5905f69c61762fa4e785a3944f5a69568"
_BRAIN_APPROVED_TAR_SHA256: Final = (
    "ba65b816a32aa7538de48768295524650b886cb50a55d8c74c52438d0285d576"
)
_BRAIN_APPROVED_ARTIFACT_SHA256: Final = (
    "24caa9e6ff13bf227049a2626f1c816fc895023050f0ec3b12dbf14d897367e0"
)
_BRAIN_APPROVED_TREE_SHA256: Final = (
    "4e07572b4c67375cb0821c15dd042fcc62e9f2102a02c0113c0e035830725238"
)
_BRAIN_CLI_RUN_COUNT: Final = 2
_BRAIN_CLI_REQUIRED_SOURCE: Final = frozenset(
    {
        "scripts/linux_gate.py",
        "scripts/linux_si9_root_control.py",
        "scripts/deploy/build_claude_bundle.py",
        "scripts/deploy/verify_claude_bundle.py",
        "deps/locks/safebox.lock",
        *(
            "deploy/router/" + name
            for name in (
                "supervisor.py",
                "supervisor_image.py",
                "trader_release.py",
                "release_manifest.py",
                "brain_cli_install.py",
                "brain_root_policy.py",
                "brain_spawn_helper.py",
                "brain_account_homes.py",
            )
        ),
    }
)

_BRAIN_COMPOSED_REQUIRED_SOURCE: Final = frozenset(
    {
        "deploy/router/brain_account_homes.py",
        "deploy/router/brain_root_policy.py",
        "deploy/router/brain_spawn_helper.py",
        "deps/locks/safebox.lock",
        "requirements-dev.lock",
        "requirements.lock",
        "scripts/linux_gate.py",
        "scripts/linux_si9_root_control.py",
        "scripts/linux_trade_portal_control.py",
        "scripts/linux_trade_portal_data.py",
        "src/trader_domain/brain_specs.py",
        "src/trader_harness/supervisor/account_control.py",
        "src/trader_harness/supervisor/attest_client.py",
        "src/trader_harness/supervisor/attest_output.py",
        "src/trader_harness/supervisor/invocation.py",
        "src/trader_harness/supervisor/link.py",
        "src/trader_harness/supervisor/runner.py",
        "src/trader_harness/supervisor/startup.py",
        "src/trader_safebox/attestd/data/deciders.toml",
        "src/trader_safebox/attestd/execution.py",
        "src/trader_safebox/attestd/helper_client.py",
        "src/trader_safebox/attestd/reply.py",
        "src/trader_safebox/attestd/server.py",
        "src/trader_safebox/attestd/spawn_profile.py",
        "src/trader_safebox/attestd/status_execution.py",
        "src/trader_safebox/attestd/status_protocol.py",
        "src/trader_safebox/data/MANIFEST.toml",
        "tests/fixtures/brain/claude_cli/s01-schema-valid.json",
        "tests/fixtures/brain/claude_cli/s02-schema-unsatisfiable.json",
        "tests/fixtures/brain/claude_cli/s03-empty-stdout.json",
        "tests/fixtures/brain/claude_cli/s04-exit-zero-failure.json",
        "tests/fixtures/brain/claude_cli/s05-nonzero-exit-with-answer.json",
        "tests/fixtures/brain/claude_cli/s06-answer-only-in-text.json",
        "tests/fixtures/brain/claude_cli/s07-truncated-stream.json",
        "tests/fixtures/brain/claude_cli/s08-two-results.json",
        "tests/fixtures/brain/claude_cli/s09-tool-enabled.json",
        "tests/fixtures/brain/claude_cli/s10-signed-out-call.json",
        "tests/fixtures/brain/claude_cli/s11-signed-out-status.json",
        "tests/fixtures/brain/claude_cli/s12-version-mismatch.json",
        "tests/fixtures/brain/claude_cli/s13-quota-with-reset.json",
        "tests/fixtures/brain/claude_cli/s14-quota-no-reset.json",
        "tests/fixtures/brain/claude_cli/s15-server-throttle.json",
        "tests/fixtures/brain/claude_cli/s16-model-refused.json",
        "tests/fixtures/brain/claude_cli/s17-overloaded.json",
        "tests/fixtures/brain/claude_cli/s18-deadline-stop.json",
        "tests/fixtures/brain/claude_cli/s19-cancelled.json",
        "tests/fixtures/brain/claude_cli/s20-memory-cap.json",
        "tests/fixtures/brain/claude_cli/s21-output-cap.json",
        "tests/fixtures/brain/claude_cli/s22-not-executable.json",
        "tests/fixtures/brain/claude_cli/s23-crash-signal.json",
        "tests/fixtures/brain/claude_cli/s24-invalid-flag.json",
        "tests/fixtures/brain/claude_cli/s25-auth-method-refused.json",
        "tests/fixtures/brain/claude_cli/s26-unknown-error.json",
        "tests/support/journal_wait.py",
        "tests/unit/brain/cli_fixtures.py",
        "tests/unit/brain/fakecli/__init__.py",
        "tests/unit/brain/fakecli/behaviours.json",
        "tests/unit/brain/fakecli/fake_cli.py",
        "tests/unit/brain/owned_fault_fixture.py",
        "tests/unit/brain/test_wire.py",
        "tests/unit/deploy/brain_call_scenarios.py",
        "tests/unit/deploy/brain_security_controls.py",
        "tests/unit/deploy/brain_special_process.py",
        "tests/unit/deploy/brain_special_status.py",
        "tests/unit/deploy/brain_credential_audit.py",
        "tests/unit/deploy/brain_process_controls.py",
        "tests/unit/deploy/brain_signin_controls.py",
        "tests/unit/brain/fakecli/fake_signin.py",
        "tests/fixtures/brain/claude_cli/login/l01-paste-code-screen.json",
        "tests/fixtures/brain/claude_cli/login/l02-look-alike-host.json",
        "tests/fixtures/brain/claude_cli/login/l11-english-pw-prompt.json",
        "tests/fixtures/brain/claude_cli/login/l20-success-line.json",
        "tests/unit/deploy/test_brain_spawn_helper.py",
    }
)
# Existing locally pinned ARM wheels; no resolver, download, vendor payload or bootstrap.
_BRAIN_COMPOSED_WHEELS: Final = {
    "annotated_types-0.8.0-py3-none-any.whl": (
        "f072f4d804ea359e4eaf198b1af7a8b0943881a87f31bb764f8bf219bb9419e0"
    ),
    "cffi-2.1.1-cp314-cp314-manylinux2014_aarch64.manylinux_2_17_aarch64.whl": (
        "58acb8ab8e295e6c5ea12f888cbb13cf21511ef2a3303a23f4325c29d17fe5c1"
    ),
    "cryptography-50.0.2-cp311-abi3-manylinux_2_34_aarch64.whl": (
        "87e9ce85beb6b328ba370cc6e6aea483c92617b4c95b1d33a49297eb662bfb04"
    ),
    "iniconfig-2.3.0-py3-none-any.whl": (
        "f631c04d2c48c52b84d0d0549c99ff3859c98df65b3101406327ecc7d53fbf12"
    ),
    "packaging-26.3-py3-none-any.whl": (
        "d7193f7c8e4e93f444fde0262bf90af30e16fa0ad0ad44cb553c87339b23cd1c"
    ),
    "pluggy-1.6.0-py3-none-any.whl": (
        "e920276dd6813095e9377c0bc5566d94c932c33b27a3e3945d8389c374dd4746"
    ),
    "pycparser-3.0-py3-none-any.whl": (
        "b727414169a36b7d524c1c3e31839a521725078d7b2ff038656844266160a992"
    ),
    "pydantic-2.13.5-py3-none-any.whl": (
        "346a034f080da3755d8e9cb5e00e8b07de1d39e4f6e2c87d8ab7cafa0b269a73"
    ),
    "pydantic_core-2.46.5-cp314-cp314-manylinux_2_17_aarch64.manylinux2014_aarch64.whl": (
        "5086029a57366b8cf81b130a43908738095c270c21a8d7f0e8bdfdb89718e2f3"
    ),
    "pygments-2.21.0-py3-none-any.whl": (
        "2363c69b61c4a97c838da3b130dcd6468f4848992b21a82f2a63ec34377137d9"
    ),
    "pytest-9.1.1-py3-none-any.whl": (
        "37a86b45efb9a47a61a36449063e8e18d0cab3161329fc099eb21783169c4f0c"
    ),
    "typing_extensions-4.16.0-py3-none-any.whl": (
        "481caa481374e813c1b176ada14e97f1f67a4539ce9cfeb3f350d78d6370c2e8"
    ),
    "typing_inspection-0.4.4-py3-none-any.whl": (
        "65b8397ba37ccbce054456aaccddfc91e6e3083c92824df348d96ca832f3f147"
    ),
}
_BRAIN_COMPOSED_ENV_NAMES: Final = sorted(
    (
        "PATH",
        "HOME",
        "LANG",
        "LC_ALL",
        "TZ",
        "TERM",
        "NO_COLOR",
        "TMPDIR",
        "CLAUDE_CONFIG_DIR",
        "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC",
        "DISABLE_AUTOUPDATER",
        "ENABLE_CLAUDEAI_MCP_SERVERS",
        "CLAUDE_CODE_MAX_RETRIES",
        "API_TIMEOUT_MS",
    )
)
_BRAIN_COMPOSED_EXPECTATIONS: Final = {
    "S01": (None, None, 0, None),
    "S02": ("PROV.INVALID_OUTPUT", "error_max_turns", 1, None),
    "S03": ("PROV.CLI_ERROR", "empty_stdout", 0, None),
    "S04": ("PROV.CLI_ERROR", "failure_result", 0, None),
    "S05": ("PROV.CLI_ERROR", "exit_with_answer", 1, None),
    "S06": ("PROV.INVALID_OUTPUT", "no_structured_output", 0, None),
    "S07": ("PROV.CLI_ERROR", "stdout:NOT_JSON", 0, None),
    "S08": ("PROV.AMBIGUOUS_OUTPUT", "two_finals", 0, None),
    "S09": ("PROV.LOCKDOWN_VIOLATION", "init_tool:Bash", 0, None),
    "S10": ("PROV.NOT_SIGNED_IN", "authentication_failed", 1, None),
    "S11": ("PROV.NOT_SIGNED_IN", None, 1, None),
    "S12": ("PROV.VERSION_MISMATCH", "version:2.1.293", 0, None),
    "S13": ("PROV.QUOTA_EXHAUSTED", "rate_limit:rejected", 1, None),
    "S14": ("PROV.QUOTA_EXHAUSTED", "claude_cli.text5", 1, None),
    "S15": ("PROV.SERVER_THROTTLED", "claude_cli.text2", 1, None),
    "S16": ("PROV.MODEL_REJECTED", None, None, None),
    "S17": ("PROV.OVERLOADED", "api_status:529", 1, None),
    "S18": ("PROV.TIMEOUT", "runner:TIMEOUT", None, 15),
    "S19": ("PROV.CANCELLED", "runner:CANCELLED", None, 15),
    "S20": ("PROV.RESOURCE_LIMIT", "runner:RSS_LIMIT", None, 9),
    "S21": ("PROV.OUTPUT_TOO_LARGE", "runner:OUTPUT_LIMIT", None, 15),
    "S22": ("PROV.SPAWN_FAILED", "exit:127", 127, None),
    "S23": ("PROV.CLI_ERROR", "signal:4", None, 4),
    "S24": ("PROV.CLI_ERROR", "exit:1", 1, None),
    "S25": ("PROV.AUTH_METHOD_REFUSED", None, 0, None),
    "S26": ("PROV.CLI_ERROR", "exit:1", 1, None),
}


_BRAIN_COMPOSED_SCENARIOS: Final = tuple(_BRAIN_COMPOSED_EXPECTATIONS)


_BRAIN_COMPOSED_CAPTURED_RESET_NS: Final = 1792098000000000000


_BRAIN_COMPOSED_ANSWER_SHA256: Final = (
    "c84ef9892dd0b152ecf319b5a738d6eadeae66cadca38b79ce0d24c60a68c6bf"
)


_BRAIN_COMPOSED_POISON_NAMES: Final = (
    "ALL_PROXY",
    "ANTHROPIC_BASE_URL",
    "ANTHROPIC_P7_B6_CANARY",
    "CLAUDE_CODE_OAUTH_TOKEN",
    "CLAUDE_CODE_USE_P7_B6_CANARY",
    "CODEX_API_KEY",
    "COPILOT_GITHUB_TOKEN",
    "DBUS_SESSION_BUS_ADDRESS",
    "DEEPSEEK_API_KEY",
    "DISPLAY",
    "GEMINI_API_KEY",
    "GH_TOKEN",
    "GITHUB_TOKEN",
    "GOOGLE_API_KEY",
    "GOOGLE_APPLICATION_CREDENTIALS",
    "HTTPS_PROXY",
    "HTTP_PROXY",
    "KIMI_API_KEY",
    "LD_LIBRARY_PATH",
    "LD_PRELOAD",
    "MISTRAL_API_KEY",
    "MOONSHOT_API_KEY",
    "NODE_OPTIONS",
    "OPENAI_BASE_URL",
    "OPENAI_P7_B6_CANARY",
    "P7_B6_CANARY_API_KEY",
    "P7_B6_CANARY_AUTH_TOKEN",
    "P7_B6_CANARY_OAUTH_TOKEN",
    "PYTHONPATH",
    "SSH_AUTH_SOCK",
    "TRADER_VAULT_KEYP7_B6_CANARY",
    "XAI_API_KEY",
    "XDG_P7_B6_CANARY",
    "http_proxy",
)


_BRAIN_COMPOSED_LEAK_SURFACES: Final = (
    "argv",
    "env",
    "stdin",
    "cwd",
    "logs",
    "results",
)


_BRAIN_COMPOSED_SURFACE_CAP: Final = 4 * 1024 * 1024


_BRAIN_COMPOSED_PROC_ATTEMPT_COUNT: Final = 2


_BRAIN_COMPOSED_SECURITY_WORKER_COUNT: Final = 1


_BRAIN_COMPOSED_SURFACE_READ_CAP: Final = 16


_BRAIN_COMPOSED_MAX_EXIT: Final = 255
_BRAIN_COMPOSED_MAX_SIGNAL: Final = 64
_BRAIN_COMPOSED_MAX_WAIT_STATUS: Final = 65535
_BRAIN_COMPOSED_RSS_CAP_BYTES: Final = 1536 * 1024 * 1024
_BRAIN_COMPOSED_RUNNER_UID: Final = 1131
_BRAIN_COMPOSED_RSS_ALLOCATION_BYTES: Final = 1537 * 1024 * 1024
_BRAIN_COMPOSED_FUNCTIONAL_WAIT_NS: Final = 30_000_000_000
_BRAIN_COMPOSED_SPECIALS: Final = frozenset(
    {"S11", "S16", "S18", "S19", "S20", "S21", "S22", "S25"}
)

_BRAIN_COMPOSED_CASE_COUNT: Final = len(_BRAIN_COMPOSED_SCENARIOS)
_BRAIN_COMPOSED_WORKER_COUNT: Final = 2
_BRAIN_COMPOSED_ARG_COUNT_CAP: Final = 64

RELEASE_MIN_EPOCH: Final = 315532800
RELEASE_MAX_EPOCH: Final = 4102444800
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


def create_args(spec: ContainerSpec, name: str) -> list[str]:
    """The ``docker create`` argument list: removed on exit, an init, never pulled, offline
    unless ``spec.network``, uid 1000, ``MEMORY_LIMIT``. Only the native platform: a container
    of another architecture would run under emulation."""
    if spec.platform != NATIVE_PLATFORM:
        raise UsageError(f"no {spec.platform} container: {EMULATION_WITHDRAWN}")
    args = [
        "docker", "create", "--name", name, "--rm", "--init", "--pull=never",
        "--platform", spec.platform, "--network", "bridge" if spec.network else "none",
        "--user", spec.user, "--memory", MEMORY_LIMIT, "--workdir", WORK,
    ]  # fmt: skip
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


class _CaptureManager(Protocol):
    def global_and_fixture_disabled(self) -> AbstractContextManager[None]: ...


@dataclass
class _PluginState:
    path: Path | None = None
    recorder: PytestRecorder = field(default_factory=PytestRecorder)
    deselected: int = 0
    output: IO[str] | None = None
    capture: _CaptureManager | None = None


_PLUGIN: Final = _PluginState()
FAILURE_PROGRESS_MARKER: Final = "LINUX-GATE-FAILURE-PROGRESS "


class _Parser(Protocol):
    def addoption(self, *names: str, **attrs: object) -> None: ...


class _PluginManager(Protocol):
    def getplugin(self, name: str) -> object | None: ...


class _Config(Protocol):
    @property
    def pluginmanager(self) -> _PluginManager: ...

    def getoption(self, name: str) -> object: ...


def pytest_addoption(parser: _Parser) -> None:
    """Register the report path option (pytest hook)."""
    parser.addoption(REPORT_OPTION, default=None, help="linux_gate: write the outcomes as JSON")


def pytest_configure(config: _Config) -> None:
    """Remember where the report goes; without the option the plugin records nothing."""
    path = config.getoption("linux_gate_report")
    _PLUGIN.path = Path(str(path)) if path else None
    # pytest_configure runs with initial global capture suspended. Keep that
    # original stream; failure hooks may run while later capture is active.
    _PLUGIN.output = sys.stdout if path else None
    _PLUGIN.capture = (
        cast("_CaptureManager | None", config.pluginmanager.getplugin("capturemanager"))
        if path
        else None
    )


def _failure_progress(previous: int) -> None:
    """Flush newly recorded bounded failure DATA, never a final result or report."""
    if _PLUGIN.output is None or len(_PLUGIN.recorder.failures) == previous:
        return
    disabled = (
        _PLUGIN.capture.global_and_fixture_disabled()
        if _PLUGIN.capture is not None
        else nullcontext()
    )
    # Disable capture only for this write, restoring it before any test resumes.
    with disabled:
        for failure in _PLUGIN.recorder.failures[previous:]:
            print(
                "\n" + FAILURE_PROGRESS_MARKER + json.dumps(failure, ensure_ascii=True),
                file=_PLUGIN.output,
                flush=True,
            )


def pytest_collectreport(report: object) -> None:
    """Record a collection error or a skipped module (pytest hook)."""
    if _PLUGIN.path is not None:
        previous = len(_PLUGIN.recorder.failures)
        _PLUGIN.recorder.collect_report(report)
        _failure_progress(previous)


def pytest_runtest_logreport(report: object) -> None:
    """Record one test phase (pytest hook)."""
    if _PLUGIN.path is not None:
        previous = len(_PLUGIN.recorder.failures)
        _PLUGIN.recorder.test_report(report)
        _failure_progress(previous)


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


def source_clock(source: Path) -> "Clock":
    """Compose the original central Clock from the selected source, only when needed.

    Container statistics retain their original dependency. Windows development
    metadata can use the existing public repository dependencies read-only while
    keeping the selected transport interpreter and original central Clock.
    """
    sys.path.insert(0, str(source / "src"))
    dependencies: str | None = None
    bytecode = sys.dont_write_bytecode
    if os.name == "nt" and importlib.util.find_spec("pydantic") is None:
        _, common = _git_dirs(source)
        dependencies = str(common.resolve().parent / ".venv" / "Lib" / "site-packages")
        # Ordinary path lookup never executes .pth files. Keep stdlib/global
        # lookup first and expose only this existing development environment.
        sys.path.append(dependencies)
        sys.dont_write_bytecode = True
    try:
        from trader_domain.clock import SystemClock  # noqa: PLC0415 - lazy central clock composition

        return SystemClock()
    finally:
        if dependencies is not None:
            try:
                sys.path.remove(dependencies)
            finally:
                sys.dont_write_bytecode = bytecode


class _Stopwatch:
    """Original container durations/start time from the shared central Clock."""

    def __init__(self, source: Path) -> None:
        self._clock = source_clock(source)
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
        import fcntl  # noqa: PLC0415 - Linux only, router only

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
    args: Sequence[str], timeout_s: int = QUICK_TIMEOUT_S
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


def acquire_slot(spec: ContainerSpec) -> str:
    """Create the container under the first free slot name (a host-wide semaphore: docker refuses
    a second container of the same name) and return that name."""
    seen: dict[str, str] = {}
    waited = 0
    announced = False
    pause = threading.Event()
    while True:
        for index in range(SLOT_COUNT):
            name = _slot_name(index)
            done = _docker(create_args(spec, name))
            if done.returncode == 0:
                return name
            if "already in use" not in done.stderr:
                raise InfraError(f"docker create failed: {done.stderr.strip()}")
            _remove_if_stale(name, seen)
        if waited >= SLOT_WAIT_S:
            raise InfraError(f"no free slot of {SLOT_COUNT} after {SLOT_WAIT_S} s")
        if not announced:
            print("all slots are busy (other gates are running); waiting", flush=True)
            announced = True
        pause.wait(SLOT_POLL_S)
        waited += SLOT_POLL_S


@dataclass
class ContainerOutcome:
    """How one container ended and what it printed."""

    name: str
    exit_code: int
    log: Path
    result: dict[str, Any] | None
    timed_out: bool = False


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


def run_container(
    spec: ContainerSpec, log: Path, timeout_s: int, *, echo: bool = False
) -> ContainerOutcome:
    """Run one container in a slot; its output goes to ``log`` (and the terminal if ``echo``)."""
    spec = _e18_docker_spec(spec, log)
    name = acquire_slot(spec)
    timed_out = threading.Event()

    def on_timeout() -> None:
        timed_out.set()
        _kill(name)

    timer = threading.Timer(timeout_s, on_timeout)
    try:
        with log.open("wb") as handle:
            process = subprocess.Popen(
                ["docker", "start", "--attach", name],
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
            )
            timer.start()
            _copy_stream(process.stdout, handle, echo=echo)
            exit_code = process.wait()
    except BaseException:
        _kill(name)
        raise
    finally:
        timer.cancel()
    text = log.read_text(encoding="utf-8", errors="replace")
    try:
        result = find_result(text)
    except ValueError:
        result = None
    return ContainerOutcome(name, exit_code, log, result, timed_out=timed_out.is_set())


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


SI9B_ACCEPTANCE_LIMIT: Final = 65_536
SI9B_ACCEPTANCE_FORMAT: Final = "linux-gate.si9b-acceptance.v1"


def _si9b_job_acceptance(raw: str, case: str) -> str:
    """One closed Root-authored DATA document, never a remote path or command."""
    if type(raw) is not str:
        raise UsageError("si9b acceptance must be canonical text")
    if not raw:
        if case == "si9b-retire":
            raise UsageError("si9b-retire requires Root accepted O6")
        return raw
    try:
        body = json.loads(raw, object_pairs_hook=_role_record_pairs)
        valid = (
            type(raw) is str
            and len(raw.encode("ascii")) <= SI9B_ACCEPTANCE_LIMIT
            and type(body) is dict
            and set(body)
            == {
                "format",
                "phase",
                "source",
                "prepare_sha256",
                "owned_sha256",
                "record_sha256",
                "tar",
                "stage1_kit_json",
                "kit_json",
                "u1_sha256",
                "transfer",
                "o6",
                "pre_retire_json",
                "cleanup_json",
            }
            and body["format"] == SI9B_ACCEPTANCE_FORMAT
            and (case, body["phase"])
            in {
                ("si9b-observe", "PRE_U2_KIT"),
                ("si9b-retire", "RETIRE_O6"),
            }
            and _role_canonical(body).decode("ascii") == raw
        )
    except (ValueError, UnicodeError, InfraError) as error:
        raise UsageError("invalid closed si9b acceptance") from error
    if not valid:
        raise UsageError("invalid closed si9b acceptance")
    return raw


def _read_si9b_acceptance(path: Path | None, case: str) -> str:
    """Read Root's immutable ACK once; the tool never writes or invents an acceptance."""
    if path is None:
        return _si9b_job_acceptance("", case)
    before = path.lstat()
    if not stat.S_ISREG(before.st_mode) or before.st_size > SI9B_ACCEPTANCE_LIMIT:
        raise UsageError("si9b acceptance must be a bounded original regular file")
    with path.open("rb") as source:
        opened = os.fstat(source.fileno())
        raw = source.read(SI9B_ACCEPTANCE_LIMIT + 1)
        after = os.fstat(source.fileno())
    fields = ("st_dev", "st_ino", "st_mode", "st_nlink", "st_size", "st_mtime_ns", "st_ctime_ns")
    if len(raw) > SI9B_ACCEPTANCE_LIMIT or any(
        tuple(getattr(state, name) for name in fields)
        != tuple(getattr(before, name) for name in fields)
        for state in (opened, after, path.lstat())
    ):
        raise UsageError("si9b acceptance changed during its one read")
    return _si9b_job_acceptance(raw.decode("ascii"), case)


class _DerivativeControl(Protocol):
    ControlError: type[Exception]

    def derivative_inputs(self, raw: str) -> dict[str, Any]: ...

    def derivative_context(self, run: str, identity: list[int], raw: str) -> dict[str, Any]: ...

    def derivative_findings(
        self,
        report: object,
        raw: str,
        context: object,
        source: Mapping[str, str],
        source_inputs: Mapping[str, str],
    ) -> list[str]: ...


def _derivative_control() -> _DerivativeControl:
    # Reuse the existing fixed source-module loader; this codec performs no native effect.
    return cast("_DerivativeControl", _root_role_module())


def _si9b_derivative_inputs(raw: str, case: str) -> str:
    if type(raw) is not str:
        raise UsageError("image derivative inputs must be canonical text")
    if case != "si9b-nohc-build":
        if raw:
            raise UsageError("image derivative inputs require the closed image case")
        return ""
    control = _derivative_control()
    try:
        control.derivative_inputs(raw)
    except control.ControlError as error:
        raise UsageError("invalid closed image derivative inputs") from error
    return raw


def _read_si9b_derivative_inputs(path: Path | None, case: str) -> str:
    if path is None:
        return _si9b_derivative_inputs("", case)
    before = path.lstat()
    if not stat.S_ISREG(before.st_mode) or before.st_size > SI9B_ACCEPTANCE_LIMIT:
        raise UsageError("image derivative inputs must be a bounded regular file")
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    fd = os.open(path, flags)
    try:
        fields = (
            "st_dev",
            "st_ino",
            "st_mode",
            "st_nlink",
            "st_size",
            "st_mtime_ns",
            "st_ctime_ns",
        )
        if tuple(getattr(os.fstat(fd), name) for name in fields) != tuple(
            getattr(before, name) for name in fields
        ):
            raise UsageError("image derivative inputs changed before read")
        raw = os.read(fd, SI9B_ACCEPTANCE_LIMIT + 1)
        if len(raw) > SI9B_ACCEPTANCE_LIMIT or any(
            tuple(getattr(state, name) for name in fields)
            != tuple(getattr(before, name) for name in fields)
            for state in (os.fstat(fd), path.lstat())
        ):
            raise UsageError("image derivative inputs changed during read")
    finally:
        os.close(fd)
    try:
        decoded = raw.decode("ascii")
    except UnicodeError as error:
        raise UsageError("image derivative inputs must be canonical ASCII") from error
    return _si9b_derivative_inputs(decoded, case)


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
    si9b_acceptance_json: str = ""
    si9b_derivative_json: str = ""

    def __post_init__(self) -> None:
        """Refuse a job the router runner cannot do."""
        validate_target(self.target)
        if self.mode not in ROUTER_MODES:
            raise UsageError(f"router job {self.mode!r} must be one of {list(ROUTER_MODES)}")
        if self.mode == "pytest" and self.leg not in LEGS:
            raise UsageError(f"a router pytest job needs a leg of {list(LEGS)}")
        if self.mode != "pytest" and (self.leg or self.args):
            raise UsageError(f"the router job {self.mode} takes no leg and no pytest arguments")
        if self.root_control in {"cli-installed", *_BRAIN_CLI_NATIVE_CASES} and self.leg != "B":
            raise UsageError("native installer accepts exactly one closed B-labelled job")
        if self.root_control in _B6_FIXED_NATIVE_CASES and (
            self.leg != "B" or self.target != "test2"
        ):
            raise UsageError("brain B6 accepts only one closed B job on Phase7 target test2")
        if self.root_control in {
            "p6-native-capabilities",
            "p6-native-engine-prerequisite",
            "p6-native-image-build",
            "p6-native-activation-calibration",
        } and (self.leg != "B" or self.target != "test"):
            raise UsageError("P6 capability diagnostic requires B on test")
        if self.root_control in {"core-trade", "core-trade-portal"} and (
            self.leg != "B" or self.target != "test"
        ):
            raise UsageError("Core Trade accepts only one closed B job on Phase6 target test")
        validate_router_pytest_args(self.args)
        _si9b_job_acceptance(self.si9b_acceptance_json, self.root_control)
        _si9b_derivative_inputs(self.si9b_derivative_json, self.root_control)
        if self.root_control and (
            self.root_control
            not in {
                "si9-fd3",
                "p6-native-capabilities",
                "p6-native-engine-prerequisite",
                "p6-native-image-build",
                "p6-native-activation-calibration",
                "sbox-installed-role",
                "sbox-installed-metadata",
                "sbox-installed-gate-read",
                "cli-installed",
                "core-trade",
                "core-trade-portal",
                "sbox-installed-adv12",
                "si9b-prepare",
                "si9b-observe",
                "si9b-retire",
                "si9b-nohc-build",
                RELEASE_NATIVE_CASE,
                BRAIN_CLI_NATIVE_CASE,
                BRAIN_CLI_APPROVED_NATIVE_CASE,
                BRAIN_COMPOSED_NATIVE_CASE,
                BRAIN_SIGNIN_TTL_NATIVE_CASE,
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
            "p6-native-capabilities",
            "p6-native-engine-prerequisite",
            "p6-native-image-build",
            "p6-native-activation-calibration",
            "sbox-installed-role",
            "sbox-installed-metadata",
            "sbox-installed-gate-read",
            "cli-installed",
            "core-trade",
            "core-trade-portal",
            "sbox-installed-adv12",
            RELEASE_NATIVE_CASE,
            BRAIN_CLI_NATIVE_CASE,
            BRAIN_CLI_APPROVED_NATIVE_CASE,
            BRAIN_COMPOSED_NATIVE_CASE,
            BRAIN_SIGNIN_TTL_NATIVE_CASE,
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
        **({"si9b_acceptance_json": job.si9b_acceptance_json} if job.si9b_acceptance_json else {}),
        **({"si9b_derivative_json": job.si9b_derivative_json} if job.si9b_derivative_json else {}),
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


_P6_CGROUP_RECORD_LIMIT: Final = 4096
_P6_CGROUP_ID_FIELDS: Final = 5


def _p6_owned_cgroup_absent(parent: int, name: str, expected: tuple[int, ...]) -> None:
    """An already retired exact child group must remain absent under the held parent."""
    info = os.fstat(parent)
    identity = (info.st_dev, info.st_ino, info.st_mode, info.st_uid, info.st_gid)
    if identity != expected:
        raise InfraError("P6 cgroup parent identity changed")
    try:
        os.stat(name, dir_fd=parent, follow_symlinks=False)
    except FileNotFoundError:
        return
    raise InfraError("P6 owned cgroup retirement unproved")


def _p6_cgroup_read_record(directory: int, name: str) -> Any:  # noqa: ANN401 -- External JSON.
    """Read one original bounded record without treating an incomplete file as absence."""
    try:
        fd = os.open(
            name,
            os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC,
            dir_fd=directory,
        )
    except FileNotFoundError:
        return None
    try:
        info = os.fstat(fd)
        if (
            not stat.S_ISREG(info.st_mode)
            or (info.st_uid, info.st_gid) != (0, 0)
            or info.st_nlink != 1
            or info.st_mode & 0o222
            or not 0 < info.st_size <= _P6_CGROUP_RECORD_LIMIT
        ):
            raise InfraError("P6 cgroup owner record refused")
        chunks = bytearray()
        while len(chunks) < info.st_size:
            part = os.read(fd, info.st_size - len(chunks))
            if not part:
                raise InfraError("P6 cgroup owner record truncated")
            chunks.extend(part)
        raw = bytes(chunks)
        if _p6_public_identity(os.fstat(fd)) != _p6_public_identity(info) or _p6_public_identity(
            os.stat(name, dir_fd=directory, follow_symlinks=False)
        ) != _p6_public_identity(info):
            raise InfraError("P6 cgroup owner record changed")
        try:
            record = json.loads(raw)
        except (UnicodeDecodeError, json.JSONDecodeError) as error:
            raise InfraError("P6 cgroup record malformed") from error
        if type(record) is not dict or _role_canonical(record) != raw:
            raise InfraError("P6 cgroup owner record binding refused")
        return record
    finally:
        primary = sys.exception()
        try:
            os.close(fd)
        except BaseException as cleanup:
            if primary is not None:
                raise BaseExceptionGroup("P6 cgroup record cleanup", [primary, cleanup]) from None
            raise


def _p6_cgroup_record_components(record: dict[str, Any], run: str, kind: str) -> tuple[str, ...]:
    """Validate the original v1 root binding or the v2 parent binding."""
    version = record.get("format")
    v1 = f"p6.engine-cgroup-{kind}.v1"
    v2 = f"p6.engine-cgroup-{kind}.v2"
    keys = {"format", "run", "name", "parent"}
    if kind == "owner":
        keys.add("group")
    if version == v2:
        keys.add("parent_components")
    if (
        type(version) is not str
        or version not in {v1, v2}
        or set(record) != keys
        or record["run"] != run
        or record["name"] != "p6-engine-" + run[-32:]
        or type(record["parent"]) is not list
        or len(record["parent"]) != _P6_CGROUP_ID_FIELDS
        or any(type(value) is not int for value in record["parent"])
        or (
            kind == "owner"
            and (
                type(record["group"]) is not list
                or len(record["group"]) != _P6_CGROUP_ID_FIELDS
                or any(type(value) is not int for value in record["group"])
            )
        )
    ):
        raise InfraError("P6 cgroup owner record binding refused")
    if version == v1:
        return ()
    components = record["parent_components"]
    if type(components) is not list or any(
        type(part) is not str
        or part in {"", ".", ".."}
        or not part.isascii()
        or not part.isprintable()
        or "/" in part
        for part in components
    ):
        raise InfraError("P6 cgroup parent path refused")
    return tuple(components)


def _p6_engine_fence_cgroup(directory: int, run: str) -> None:
    """Prove absence under the recorded actual parent, including intent-only failures."""
    intent = _p6_cgroup_read_record(directory, "p6-engine-cgroup-intent.json")
    owner = _p6_cgroup_read_record(directory, "p6-engine-cgroup-owner.json")
    if intent is None and owner is None:
        return
    intent_components = (
        _p6_cgroup_record_components(intent, run, "intent") if intent is not None else None
    )
    owner_components = (
        _p6_cgroup_record_components(owner, run, "owner") if owner is not None else None
    )
    if (
        intent is not None
        and owner is not None
        and (
            intent_components != owner_components
            or intent["parent"] != owner["parent"]
            or intent["format"].rsplit(".", 1)[-1] != owner["format"].rsplit(".", 1)[-1]
        )
    ):
        raise InfraError("P6 cgroup intent and owner disagree")
    record = cast("dict[str, Any]", owner if owner is not None else intent)
    components = cast(
        "tuple[str, ...]", owner_components if owner is not None else intent_components
    )
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
    held: list[int] = []
    try:
        parent = os.open("/sys/fs/cgroup", flags)
        held.append(parent)
        for component in components:
            parent = os.open(component, flags, dir_fd=parent)
            held.append(parent)
        _p6_owned_cgroup_absent(parent, record["name"], tuple(record["parent"]))
    finally:
        primary = sys.exception()
        failures: list[BaseException] = []
        for fd in reversed(held):
            try:
                os.close(fd)
            except BaseException as error:  # noqa: BLE001 -- Attempt every owned close.
                failures.append(error)
        if failures:
            raise BaseExceptionGroup(
                "P6 cgroup parent cleanup", ([primary] if primary is not None else []) + failures
            ) from None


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

    def retire(  # noqa: C901, PLR0912, PLR0913, PLR0915 -- One native fence/retirement scope for the closed cases.
        self,
        scope: _RootRoleScope,
        *,
        metadata: bool = False,
        gate_read: bool = False,
        release: bool = False,
        cli: bool = False,
        brain_cli: bool = False,
        core_trade: bool = False,
        trade_portal: bool = False,
        brain_cli_approved: bool = False,
        brain_composed: bool = False,
        capabilities: bool = False,
    ) -> None:
        self.verify(scope)
        try:
            os.waitid(os.P_ALL, 0, os.WEXITED | os.WNOHANG | os.WNOWAIT)
        except ChildProcessError:
            pass
        else:
            raise InfraError("installed-role descendants are not proven retired")
        if capabilities:
            if scope.directory is None:
                raise InfraError("P6 capability scope retired")
            _p6_engine_fence_cgroup(scope.directory, scope.run)
            for name in ("p6-capabilities-mount", "p6-engine-prerequisite-mount"):
                try:
                    os.stat(name, dir_fd=scope.directory, follow_symlinks=False)
                except FileNotFoundError:
                    pass
                else:
                    raise InfraError("P6 capability mount cleanup unconfirmed")
        if trade_portal:
            if scope.directory is None:
                raise InfraError("Trade Portal scope retired")
            _trade_portal_control_module().prove_removed(scope.directory)
        if core_trade:
            if scope.directory is None:
                raise InfraError("Core Trade scope retired")
            _core_trade_control_module().prove_removed(scope.directory)
        if cli:
            if scope.directory is None:
                raise InfraError("native installer scope retired")
            _cli_control_module().prove_removed(scope.directory)
        for raw in (
            ()
            if cli or core_trade or trade_portal or capabilities
            else (
                "/usr/local/lib/trader-vps",
                "/opt/wheels",
                "/opt/bootstrap",
                "/opt/sbox-bootstrap",
                "/run/sbox-local",
                "/run/trader-image-control",
            )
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
        if release or brain_cli:
            _release_prefix_absence(self.run, brain_cli=brain_cli, approved=brain_cli_approved)
        if brain_composed:
            if scope.directory is None:
                raise InfraError("brain B6 scope retired")
            _trade_portal_control_module()._data_module().prove_restored(scope.directory)  # noqa: SLF001 -- Original retained /data restoration witness.
            _brain_composed_prefix_absence()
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


def _release_prefix_absence(run: str, *, brain_cli: bool = False, approved: bool = False) -> None:
    for raw in (
        "/opt/trader",
        "/run/trader-vps",
        "/data/releases",
        *(("/run/trader-core", "/data/state") if not brain_cli and not approved else ()),
        "/usr/local/lib/python3.14/site-packages/deploy",
        "/scratch/"
        + (
            BRAIN_CLI_APPROVED_NATIVE_CASE
            if approved
            else BRAIN_CLI_NATIVE_CASE
            if brain_cli
            else RELEASE_NATIVE_CASE
        )
        + "-"
        + run[-32:],
        *(("/data/bin",) if brain_cli else ()),
    ):
        try:
            Path(raw).lstat()
        except FileNotFoundError:
            continue
        raise InfraError("native release prefix is not proven retired")


def _brain_composed_prefix_absence() -> None:
    """Fixed B6 fixture destinations only; refusal never retires its uncertainty marker."""
    for raw in ("/run/brain", "/data/bin", "/home/ai"):
        try:
            Path(raw).lstat()
        except FileNotFoundError:
            continue
        raise InfraError("brain B6 fixture prefix is not proven retired")


def _p6_activation_calibration_prefix_absence(scope: _RootRoleScope) -> None:
    """Only metadata of this run's three possible fixed nonce destinations."""
    scope.verify()
    if scope.directory is None:
        raise InfraError("P6 activation calibration scope retired")
    token = validate_root_role_run(scope.run)[-32:]
    descriptors: list[int] = []
    try:
        for parent, name in (
            ("tmp", ".p6-calibration-data-" + token),
            ("/data", ".p6-calibration-data-" + token),
            ("/run", ".p6-calibration-run-" + token),
        ):
            descriptor = os.open(
                parent,
                os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC,
                **({"dir_fd": scope.directory} if parent == "tmp" else {}),
            )
            descriptors.append(descriptor)
            meta = os.fstat(descriptor)
            if not stat.S_ISDIR(meta.st_mode) or (meta.st_uid, meta.st_gid) != (0, 0):
                raise InfraError("P6 activation calibration parent changed")
            try:
                os.stat(name, dir_fd=descriptor, follow_symlinks=False)
            except FileNotFoundError:
                pass
            else:
                raise InfraError("P6 activation calibration prefix retirement unconfirmed")
        scope.verify()
    finally:
        original = sys.exception()
        failures: list[BaseException] = []
        for descriptor in reversed(descriptors):
            try:
                os.close(descriptor)
            except BaseException as error:  # noqa: BLE001 -- Every owned metadata descriptor gets one close attempt.
                failures.append(error)
        if failures:
            raise BaseExceptionGroup(
                "P6 activation calibration metadata retirement",
                ([original] if original is not None else []) + failures,
            ) from None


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
            lock.release()
    _write_json(base / ROUTER_RESULT, result)
    with suppress(BrokenPipeError):
        print("\n" + RESULT_MARKER + json.dumps(result), flush=True)
    return EXIT_GREEN if result["complete"] else EXIT_INFRA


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
    if stop_group(_read_json_object(base / ROUTER_OWNER), grace_s):
        print(f"stopped the processes of run {run}", flush=True)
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


_TARGET_PROCESS_WITNESS_MARKER: Final = "LINUX-GATE-TARGET-PROCESS "
_TARGET_PROCESS_WITNESS_LIMIT: Final = 65536
_TARGET_PROCESS_WITNESS_ID_WIDTH: Final = 4
_TARGET_PROCESS_WITNESS_ANCESTOR_LIMIT: Final = 64
_TARGET_PROCESS_WITNESS_SOURCE: Final = r"""
import json, os, re, select, stat, sys, time

DIRECTORY = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
LIMIT = 4096
STATUS_LIMIT = 65536
ANCESTOR_LIMIT = 64

class WitnessRefused(ValueError):
    pass

def require(ok, reason):
    if not ok:
        raise WitnessRefused(reason)

def close_all(descriptors, primary):
    failures = []
    for descriptor in reversed(descriptors):
        try:
            os.close(descriptor)
        except OSError as error:
            failures.append(error)
    if failures:
        if primary is not None:
            prior = primary.__cause__
            raise primary from BaseExceptionGroup(
                "target witness descriptor retirement", ([prior] if prior else []) + failures)
        raise BaseExceptionGroup("target witness descriptor retirement", failures)

def active(timer):
    require(not select.select([timer], [], [], 0)[0], "TARGET_WITNESS_DEADLINE")

def numbers(raw):
    end = raw.rfind(b")")
    require(end > 0 and len(raw) <= LIMIT, "TARGET_WITNESS_PROC_STAT")
    tail = raw[end + 1:].split()
    require(len(tail) >= 20, "TARGET_WITNESS_PROC_STAT")
    return {"pid": int(raw.split(b" ", 1)[0]), "ppid": int(tail[1]),
            "pgid": int(tail[2]), "session": int(tail[3]), "start_ticks": int(tail[19])}

def pidfd_number(pidfd, timer):
    active(timer)
    fd = os.open(f"/proc/self/fdinfo/{pidfd}", os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        raw = os.read(fd, LIMIT + 1)
        require(len(raw) <= LIMIT, "TARGET_WITNESS_PIDFD_INFO")
        rows = [line.partition(b":")[2].strip() for line in raw.splitlines()
                if line.startswith(b"Pid:")]
        require(len(rows) == 1, "TARGET_WITNESS_PIDFD_INFO")
        return int(rows[0])
    finally:
        close_all([fd], sys.exception())

def process_from_held(pid, pidfd, directory, timer):
    active(timer)
    require(not select.select([pidfd], [], [], 0)[0] and pidfd_number(pidfd, timer) == pid,
            "TARGET_WITNESS_PROCESS_ENDED")
    fd = os.open("stat", os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=directory)
    try:
        before = numbers(os.read(fd, LIMIT + 1))
    finally:
        close_all([fd], sys.exception())
    active(timer)
    fd = os.open("status", os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=directory)
    try:
        raw = os.read(fd, STATUS_LIMIT + 1)
        require(len(raw) <= STATUS_LIMIT, "TARGET_WITNESS_STATUS_LIMIT")
    finally:
        close_all([fd], sys.exception())
    credentials = {}
    for line in raw.splitlines():
        key, separator, value = line.partition(b":")
        if key in {b"Uid", b"Gid"}:
            require(separator and key not in credentials, "TARGET_WITNESS_CREDENTIALS")
            values = [int(word) for word in value.split()]
            require(len(values) == 4 and all(value >= 0 for value in values),
                    "TARGET_WITNESS_CREDENTIALS")
            credentials[key] = values
    require(set(credentials) == {b"Uid", b"Gid"}, "TARGET_WITNESS_CREDENTIALS")
    fd = os.open("stat", os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=directory)
    try:
        after = numbers(os.read(fd, LIMIT + 1))
    finally:
        close_all([fd], sys.exception())
    active(timer)
    require(before == after and before["pid"] == pid
            and not select.select([pidfd], [], [], 0)[0] and pidfd_number(pidfd, timer) == pid,
            "TARGET_WITNESS_PROCESS_CHANGED")
    return {**before, "uid": credentials[b"Uid"], "gid": credentials[b"Gid"]}

def boot_id(timer):
    active(timer)
    fd = os.open("/proc/sys/kernel/random/boot_id", os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        raw = os.read(fd, 129)
        value = raw.decode("ascii").strip()
        require(re.fullmatch(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", value),
                "TARGET_WITNESS_BOOT")
        return value
    finally:
        close_all([fd], sys.exception())

def namespace_snapshot(directory, opened, timer):
    active(timer)
    parent = os.open("ns", DIRECTORY, dir_fd=directory)
    opened.append(parent)
    view, held = {}, []
    for name in ("mnt", "pid", "user"):
        active(timer)
        fd = os.open(name, os.O_RDONLY | os.O_CLOEXEC, dir_fd=parent)
        opened.append(fd)
        meta = os.fstat(fd)
        named = os.stat(name, dir_fd=parent)
        require(stat.S_ISREG(meta.st_mode) and meta.st_ino > 0
                and (meta.st_dev, meta.st_ino) == (named.st_dev, named.st_ino),
                "TARGET_WITNESS_NAMESPACE")
        view[name] = {"dev": meta.st_dev, "ino": meta.st_ino}
        held.append((parent, name, fd))
    return view, held

def capture():
    opened, samples = [], []
    try:
        timer = os.timerfd_create(time.CLOCK_MONOTONIC, flags=os.TFD_CLOEXEC | os.TFD_NONBLOCK)
        opened.append(timer)
        os.timerfd_settime_ns(timer, initial=2_000_000_000, interval=0)
        boot = boot_id(timer)
        self_pid, current = os.getpid(), os.getpid()
        seen = set()
        for _ in range(ANCESTOR_LIMIT):
            active(timer)
            require(current >= 1 and current not in seen, "TARGET_WITNESS_ANCESTRY")
            seen.add(current)
            pidfd = os.pidfd_open(current)
            opened.append(pidfd)
            directory = os.open(f"/proc/{current}", DIRECTORY)
            opened.append(directory)
            row = process_from_held(current, pidfd, directory, timer)
            samples.append((current, pidfd, directory, row))
            if current == 1:
                break
            current = row["ppid"]
        require(samples[-1][0] == 1, "TARGET_WITNESS_ANCESTOR_LIMIT")
        namespaces, held = namespace_snapshot(samples[0][2], opened, timer)
        for pid, pidfd, directory, before in samples:
            active(timer)
            require(process_from_held(pid, pidfd, directory, timer) == before,
                    "TARGET_WITNESS_ANCESTRY_CHANGED")
        for parent, name, fd in held:
            active(timer)
            meta, named = os.fstat(fd), os.stat(name, dir_fd=parent)
            require((meta.st_dev, meta.st_ino) == (named.st_dev, named.st_ino)
                    == (namespaces[name]["dev"], namespaces[name]["ino"]),
                    "TARGET_WITNESS_NAMESPACE_CHANGED")
        require(boot_id(timer) == boot, "TARGET_WITNESS_BOOT_CHANGED")
        active(timer)
        return {"format": "linux-gate.target-process-witness.v1",
                "state": "OBSERVED_COMPLETE_ANCESTRY_RECHECKED", "boot_id": boot,
                "self_pid": self_pid, "read_mono_ns": time.monotonic_ns(),
                "namespaces": namespaces, "ancestry": [row for _, _, _, row in samples]}
    finally:
        close_all(opened, sys.exception())

if __name__ == "__main__":
    try:
        result = capture()
    except BaseException as error:
        reason = str(error) if isinstance(error, WitnessRefused) else None
        result = {"format": "linux-gate.target-process-witness.v1", "state": "UNOBSERVED",
                  "error_type": type(error).__name__, "errno": getattr(error, "errno", None),
                  "reason": reason}
        print("LINUX-GATE-TARGET-PROCESS " + json.dumps(result, sort_keys=True), flush=True)
        raise SystemExit(3)
    print("LINUX-GATE-TARGET-PROCESS " + json.dumps(result, sort_keys=True), flush=True)
"""


def _target_process_witness_command(expected: str) -> str:
    """Admit the closed target before a self observer in that SAME remote connection."""
    if expected not in {hostname for _host, hostname in ROUTER_TEST_TARGETS.values()}:
        raise UsageError("target process witness requires a closed test hostname")
    observer = shlex.join((ROUTER_PYTHON, "-I", "-S", "-B", "-c", _TARGET_PROCESS_WITNESS_SOURCE))
    admission = [
        f'[ "$(uname -n)" = {shlex.quote(expected)} ]',
        f'[ "$(id -u)" = {ROUTER_LOGIN_UID} ]',
        *(
            f"[ ! -e {shlex.quote(path)} ] && [ ! -L {shlex.quote(path)} ]"
            for path in ROUTER_PROTECTED
        ),
    ]
    return f"{target_command()} && if {' && '.join(admission)}; then exec {observer}; fi"


def _target_process_witness_pairs(rows: list[tuple[str, Any]]) -> dict[str, Any]:
    value: dict[str, Any] = {}
    for key, item in rows:
        if key in value:
            raise InfraError("target process witness has a duplicate field")
        value[key] = item
    return value


def _target_process_witness_row(value: object) -> bool:
    if type(value) is not dict or set(value) != {
        "pid",
        "ppid",
        "pgid",
        "session",
        "start_ticks",
        "uid",
        "gid",
    }:
        return False
    if any(
        type(value[key]) is not int or value[key] <= 0
        for key in ("pid", "pgid", "session", "start_ticks")
    ):
        return False
    if type(value["ppid"]) is not int or value["ppid"] < 0:
        return False
    return all(
        type(value[key]) is list
        and len(value[key]) == _TARGET_PROCESS_WITNESS_ID_WIDTH
        and all(type(item) is int and item >= 0 for item in value[key])
        for key in ("uid", "gid")
    )


def _target_process_witness_namespaces(value: object) -> bool:
    if type(value) is not dict or set(value) != {"mnt", "pid", "user"}:
        return False
    return all(
        type(row) is dict
        and set(row) == {"dev", "ino"}
        and type(row["dev"]) is int
        and row["dev"] >= 0
        and type(row["ino"]) is int
        and row["ino"] > 0
        for row in value.values()
    )


def _target_process_witness_answer(output: str) -> dict[str, Any]:
    """Validate one bounded external observation; it grants no ownership or cleanup."""
    lines = [
        line.removeprefix(_TARGET_PROCESS_WITNESS_MARKER)
        for line in output.splitlines()
        if line.startswith(_TARGET_PROCESS_WITNESS_MARKER)
    ]
    if len(lines) != 1 or not lines[0].isascii() or len(lines[0]) > _TARGET_PROCESS_WITNESS_LIMIT:
        raise InfraError("target process witness is missing, repeated or outside its bound")
    try:
        value = json.loads(lines[0], object_pairs_hook=_target_process_witness_pairs)
    except (ValueError, TypeError) as error:
        raise InfraError("target process witness is malformed") from error
    if type(value) is not dict or set(value) != {
        "format",
        "state",
        "boot_id",
        "self_pid",
        "read_mono_ns",
        "namespaces",
        "ancestry",
    }:
        raise InfraError("target process witness fields differ")
    rows = value["ancestry"]
    if (
        value["format"] != "linux-gate.target-process-witness.v1"
        or value["state"] != "OBSERVED_COMPLETE_ANCESTRY_RECHECKED"
        or type(value["boot_id"]) is not str
        or re.fullmatch(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", value["boot_id"]) is None
        or type(value["self_pid"]) is not int
        or value["self_pid"] < 1
        or type(value["read_mono_ns"]) is not int
        or value["read_mono_ns"] < 1
        or not _target_process_witness_namespaces(value["namespaces"])
        or type(rows) is not list
        or not 1 <= len(rows) <= _TARGET_PROCESS_WITNESS_ANCESTOR_LIMIT
        or not all(_target_process_witness_row(row) for row in rows)
    ):
        raise InfraError("target process witness metadata is not complete")
    if (
        rows[0]["pid"] != value["self_pid"]
        or rows[0]["uid"] != [0, 0, 0, 0]
        or rows[-1]["pid"] != 1
        or rows[-1]["ppid"] != 0
        or len({row["pid"] for row in rows}) != len(rows)
        or any(row["ppid"] != following["pid"] for row, following in itertools.pairwise(rows))
    ):
        raise InfraError("target process witness ancestry is not the checked Root lifetime")
    return cast("dict[str, Any]", value)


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
            env={**os.environ, "GIT_OPTIONAL_LOCKS": "0"},
        ).stdout
    except (OSError, subprocess.CalledProcessError) as error:
        raise InfraError("installed-role Git input unavailable") from error


_PUBLIC_SOURCE_FILE_LIMIT: Final = 20_000
# Trusted opaque Git metadata only: Root packet 8845e821 / retained guard 26720f94.
# Never read/hash/stat the refused object to populate this finite deny set.
_PUBLIC_DENIED_OIDS: Final = frozenset({"007735c8c2f6a76bc7e5788597dbf8b32228b47f"})


@dataclass(frozen=True)
class _PublicSource:
    """Complete Git metadata only; no working-tree file has been opened."""

    head: str
    tree: str
    rows: tuple[tuple[str, str, str], ...]
    public: tuple[tuple[str, str, str], ...]
    index: bytes
    ignored: bytes
    omit_bootstrap: bool = False


def _public_source_name(name: str) -> None:
    """One portable literal leaf; refuse host aliases before touching any path."""
    if not name.isascii() or not name.isprintable() or snapshot_refusal(name) == "unsafe path":
        raise InfraError("public source path refused")
    for part in name.split("/"):
        if (
            part.startswith("-")
            or part.endswith((".", " "))
            or any(char in part for char in ':*?"<>|')
            or part.partition(".")[0].upper()
            in {
                "CON",
                "PRN",
                "AUX",
                "NUL",
                *(f"COM{i}" for i in range(10)),
                *(f"LPT{i}" for i in range(10)),
            }
        ):
            raise InfraError("public source host alias refused")


def _public_metadata_rows(raw: bytes, *, index: bool = False) -> tuple[tuple[str, str, str], ...]:
    """Strict NUL records; modes, names and opaque OIDs, never blob contents."""
    if not raw or not raw.endswith(b"\0") or len(raw) > 16 * 1024 * 1024:
        raise InfraError("public source metadata framing refused")
    rows: dict[str, tuple[str, str, str]] = {}
    aliases: set[str] = set()
    try:
        for record in raw[:-1].split(b"\0"):
            fields, separator, encoded = record.partition(b"\t")
            mode, middle, last = fields.decode("ascii").split(" ")
            name = encoded.decode("ascii")
            _public_source_name(name)
            oid = middle if index else last
            if (
                not separator
                or mode not in {"100644", "100755"}
                or (last != "0" if index else middle != "blob")
                or re.fullmatch(r"[0-9a-f]{40}", oid) is None
                or name in rows
                or name.lower() in aliases
                or len(rows) >= _PUBLIC_SOURCE_FILE_LIMIT
            ):
                raise InfraError("public source metadata entry refused")
            rows[name] = (name, mode, oid)
            aliases.add(name.lower())
    except (UnicodeError, ValueError) as error:
        raise InfraError("public source metadata encoding refused") from error
    for name in rows:
        if any(
            "/".join(name.split("/")[:i]).lower() in aliases for i in range(1, name.count("/") + 1)
        ):
            raise InfraError("public source file directory collision refused")
    return tuple(rows[name] for name in sorted(rows))


def _public_metadata_filter(
    rows: tuple[tuple[str, str, str], ...],
    ignored: bytes,
    *,
    denied_oids: frozenset[str] = frozenset(),
) -> tuple[tuple[str, str, str], ...]:
    """Two complete passes exclude denied names AND every alias, in either order."""
    if any(re.fullmatch(r"[0-9a-f]{40}", oid) is None for oid in denied_oids):
        raise InfraError("public source denied OID grammar refused")
    names: set[str] = set()
    if ignored:
        if not ignored.endswith(b"\0"):
            raise InfraError("public source ignored metadata refused")
        try:
            names = set(ignored[:-1].decode("ascii").split("\0"))
        except UnicodeError as error:
            raise InfraError("public source ignored encoding refused") from error
        for name in names:
            _public_source_name(name)
        if not names <= {name for name, _mode, _oid in rows}:
            raise InfraError("public source ignored inventory drift")
    refused = {
        name for name, _mode, _oid in rows if name in names or snapshot_refusal(name) is not None
    }
    blocked = denied_oids | {oid for name, _mode, oid in rows if name in refused}
    return tuple(row for row in rows if row[0] not in refused and row[2] not in blocked)


def _public_source_metadata(
    *, all_public: bool = False, omit_bootstrap: bool = False
) -> _PublicSource:
    """Fixed metadata commands finish before archive, cat-file, stat or source reads."""
    head = _role_git_bytes("rev-parse", "HEAD").decode("ascii").strip()
    if re.fullmatch(r"[0-9a-f]{40}", head) is None:
        raise InfraError("public source Git identity refused")
    tree = _role_git_bytes("rev-parse", head + "^{tree}").decode("ascii").strip()
    if re.fullmatch(r"[0-9a-f]{40}", tree) is None:
        raise InfraError("public source Git tree refused")
    raw = _role_git_bytes("ls-tree", "-r", "--full-tree", "-z", head)
    index = _role_git_bytes("ls-files", "--stage", "-z")
    ignored = _role_git_bytes("ls-files", "--cached", "--ignored", "--exclude-standard", "-z")
    untracked = _role_git_bytes("ls-files", "--others", "--exclude-standard", "-z")
    rows = _public_metadata_rows(raw)
    if _public_metadata_rows(index, index=True) != rows or untracked:
        raise InfraError("public source index or name inventory drift")
    excluded = frozenset(
        oid
        for name, _mode, oid in rows
        if omit_bootstrap
        and fnmatch.fnmatchcase(name.rsplit("/", 1)[-1].lower(), "bootstrap*.toml")
    )
    public = _public_metadata_filter(rows, ignored, denied_oids=_PUBLIC_DENIED_OIDS | excluded)
    admissible = tuple(row for row in rows if row[2] not in excluded)
    if not public or (all_public and public != admissible):
        raise InfraError("full source archive requires entirely public metadata")
    if _role_git_bytes("rev-parse", "HEAD").decode("ascii").strip() != head:
        raise InfraError("public source HEAD changed during metadata capture")
    return _PublicSource(head, tree, rows, public, index, ignored, omit_bootstrap)


def _public_git_batch(  # noqa: C901, PLR0912, PLR0915 -- One process/pipe ownership lifetime.
    rows: tuple[tuple[str, str, str], ...],
) -> dict[str, bytes]:
    """Load one admitted OID at a time from one owned Git process."""
    argv = ["git", "-C", str(ROOT), "cat-file", "--batch"]
    try:
        child = subprocess.Popen(
            argv,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env={**os.environ, "GIT_OPTIONAL_LOCKS": "0"},
        )
    except OSError as error:
        raise InfraError("installed-role Git input unavailable") from error
    stdin = cast("IO[bytes]", child.stdin)
    stdout = cast("IO[bytes]", child.stdout)
    stderr = cast("IO[bytes]", child.stderr)
    diagnostic = bytearray()
    stderr_failures: list[BaseException] = []
    file_limit = 32 * 1024 * 1024
    total_limit = 256 * 1024 * 1024

    def drain_stderr() -> None:
        try:
            while chunk := stderr.read(65536):
                diagnostic.extend(chunk[: max(0, file_limit - len(diagnostic))])
        except BaseException as error:  # noqa: BLE001 -- Report pipe failures to the owner.
            stderr_failures.append(error)

    stderr_reader = threading.Thread(target=drain_stderr, name="public-git-stderr")
    stderr_started = False
    failure: BaseException | None = None
    cleanup_failures: list[BaseException] = []
    source: dict[str, bytes] = {}
    size = 0
    try:
        stderr_reader.start()
        stderr_started = True
        for name, _mode, oid in rows:
            stdin.write(oid.encode("ascii") + b"\n")
            stdin.flush()
            # The largest valid header is the OID, type, maximum size, and LF.
            header_limit = len(oid) + len(b" blob ") + len(str(file_limit)) + 1
            header = stdout.readline(header_limit + 1)
            prefix = oid.encode("ascii") + b" blob "
            count = header.removeprefix(prefix).removesuffix(b"\n")
            if (
                not header.startswith(prefix)
                or not header.endswith(b"\n")
                or len(header) > header_limit
                or not count.isdigit()
            ):
                raise InfraError("public source Git batch header refused")  # noqa: TRY301
            length = int(count)
            size += length
            if length > file_limit or size > total_limit:
                raise InfraError("public source content bound refused")  # noqa: TRY301
            data = stdout.read(length)
            if len(data) != length or stdout.read(1) != b"\n":
                raise InfraError("public source Git batch frame refused")  # noqa: TRY301
            blob = b"blob " + str(len(data)).encode("ascii") + b"\0" + data
            if hashlib.sha1(blob, usedforsecurity=False).hexdigest() != oid:
                raise InfraError("public source immutable OID changed")  # noqa: TRY301
            source[name] = data
        stdin.close()
        if stdout.read(1):
            raise InfraError("public source Git batch trailing output")  # noqa: TRY301
        if child.wait() != 0:
            raise subprocess.CalledProcessError(child.returncode, argv)  # noqa: TRY301
    except BaseException as error:  # noqa: BLE001 -- Cleanup preserves interruption too.
        failure = error
    finally:
        if failure is not None and child.poll() is None:
            try:
                child.kill()
            except BaseException as error:  # noqa: BLE001 -- Continue all retirement steps.
                cleanup_failures.append(error)
        for stream in (stdin, stdout):
            try:
                stream.close()
            except BaseException as error:  # noqa: BLE001 -- Continue all retirement steps.
                cleanup_failures.append(error)
        try:
            child.wait()
        except BaseException as error:  # noqa: BLE001 -- Preserve primary and reap failure.
            cleanup_failures.append(error)
        try:
            if stderr_started:
                stderr_reader.join()
        except BaseException as error:  # noqa: BLE001 -- Preserve original failure.
            cleanup_failures.append(error)
        try:
            stderr.close()
        except BaseException as error:  # noqa: BLE001 -- Attempt close even when join failed.
            cleanup_failures.append(error)
        cleanup_failures.extend(stderr_failures)
    if cleanup_failures:
        raise BaseExceptionGroup(
            "public Git batch retirement",
            ([failure] if failure is not None else []) + cleanup_failures,
        )
    if isinstance(failure, subprocess.CalledProcessError):
        failure.stderr = bytes(diagnostic)
    if isinstance(failure, (OSError, subprocess.CalledProcessError)):
        raise InfraError("installed-role Git input unavailable") from failure
    if failure is not None:
        raise failure
    return source


def _public_source_bytes(sealed: _PublicSource) -> dict[str, bytes]:
    """Only admitted immutable OIDs reach a literal blob loader; no Git pathspec."""
    if _role_git_bytes("rev-parse", "HEAD").decode("ascii").strip() != sealed.head:
        raise InfraError("public source HEAD changed before content capture")
    if _public_source_metadata(omit_bootstrap=sealed.omit_bootstrap) != sealed:
        raise InfraError("public source metadata changed before content capture")
    source = _public_git_batch(sealed.public)
    if _public_source_metadata(omit_bootstrap=sealed.omit_bootstrap) != sealed:
        raise InfraError("public source metadata changed after content capture")
    return source


def _release_public_pack(
    staging: Path, pack: Path, label: str, job: RouterJob, *, all_public: bool = False
) -> tuple[dict[str, Any], _PublicSource, dict[str, bytes]]:
    """Original pack writer over a fresh public-only immutable-OID snapshot."""
    sealed = _public_source_metadata(
        all_public=all_public, omit_bootstrap=job.root_control == "core-trade-portal"
    )
    if job.root_control == RELEASE_NATIVE_CASE and "deploy/router/bootstrap.example.toml" not in {
        row[0] for row in sealed.public
    }:
        raise InfraError("native release required public template unavailable")
    if job.root_control in _BRAIN_CLI_NATIVE_CASES and not _BRAIN_CLI_REQUIRED_SOURCE.issubset(
        row[0] for row in sealed.public
    ):
        raise InfraError("brain CLI required public source closure unavailable")
    if job.root_control in _B6_FIXED_NATIVE_CASES:
        _brain_composed_source_closure({row[0] for row in sealed.public})
    source = _public_source_bytes(sealed)
    with tempfile.TemporaryDirectory(prefix="release-public-", dir=staging) as temporary:
        public = Path(temporary)
        for name, data in source.items():
            leaf = public.joinpath(*name.split("/"))
            leaf.parent.mkdir(parents=True, exist_ok=True)
            with leaf.open("xb") as output:
                output.write(data)
        counts = write_pack(
            public, sorted(source), pack, job_document(label, job, venv=venv_key(public))
        )
    captured, _rows = _role_pack_inputs(pack)
    if (
        captured != source
        or counts["files"] != len(source)
        or counts["skipped"] != 0
        or counts["refused"]
        or _public_source_metadata(omit_bootstrap=sealed.omit_bootstrap) != sealed
    ):
        raise InfraError("release public pack identity refused")
    return counts, sealed, source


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
    "scripts/deploy/build_bundle.py": (
        "_release_bundle_builder",
        frozenset(
            {
                "__future__",
                "argparse",
                "configparser",
                "importlib.metadata",
                "io",
                "json",
                "os",
                "re",
                "stat",
                "subprocess",
                "sys",
                "tarfile",
                "tempfile",
                "tomllib",
                "dataclasses",
                "email.parser",
                "pathlib",
                "typing",
                "collections.abc",
            }
        ),
    ),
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
                "re",
                "tarfile",
                "tomllib",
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
        if (
            relative == "scripts/deploy/build_bundle.py"
            and not level
            and imported == "deploy.router"
            and tuple(fromlist) == ("release_manifest",)
        ):
            if dependencies is None or set(dependencies) != {"deploy.router.release_manifest"}:
                raise InfraError("release captured builder dependency refused")
            package = ModuleType("_release_captured_router")
            package.__dict__["release_manifest"] = dependencies["deploy.router.release_manifest"]
            return package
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
                "BootstrapBuildError",
                "distribution",
                "release_distribution",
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
    try:
        sealed = _public_source_metadata(all_public=True)
    except InfraError as error:
        raise InfraError("installed-role reader Git identity changed") from error
    head = sealed.head
    relatives = (
        "scripts/deploy/build_sbox_bootstrap.py",
        "deploy/router/release_manifest.py",
        "scripts/deploy/build_image_context.py",
    )
    admitted = {name: oid for name, _mode, oid in sealed.public}
    if not set(relatives) <= set(admitted):
        raise InfraError("installed-role reader source cohort refused")
    captured = {name: _role_git_bytes("cat-file", "blob", admitted[name]) for name in relatives}
    for name, data in captured.items():
        blob = b"blob " + str(len(data)).encode("ascii") + b"\0" + data
        if (
            len(data) > 32 * 1024 * 1024
            or hashlib.sha1(blob, usedforsecurity=False).hexdigest() != admitted[name]
        ):
            raise InfraError("installed-role reader immutable source refused")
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
    if _public_source_metadata(all_public=True) != sealed:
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
    sealed = _public_source_metadata(all_public=True)
    head = sealed.head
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


_P6_ENGINE_PUBLIC: Final = {
    "docker-29.10.1.tgz": (
        70_732_729,
        "a38c8a9ef6d17bce07499bfd3a3688542274769dc3b4f75c06ea2705fe65053e",
    ),
    "buildx-v0.39.1.linux-arm64": (
        63_570_080,
        "05c88e0f9152825e609a1cdb391faf14d5f94d23d071eaecb87bae69d98da8b8",
    ),
}


class _P6PublicStream:
    """One fixed public input, captured while the tar writer reads its held descriptor."""

    def __init__(self, descriptor: int) -> None:
        self.descriptor = descriptor
        self.count = 0
        self.digest = hashlib.sha256()

    def read(self, length: int) -> bytes:
        chunks = []
        remaining = length
        while remaining:
            data = os.read(self.descriptor, remaining)
            if not data:
                break
            self.count += len(data)
            self.digest.update(data)
            chunks.append(data)
            remaining -= len(data)
        return b"".join(chunks)


def _p6_public_identity(info: os.stat_result) -> tuple[int, ...]:
    return (
        info.st_dev,
        info.st_ino,
        info.st_mode,
        info.st_uid,
        info.st_gid,
        info.st_nlink,
        info.st_size,
        info.st_mtime_ns,
        info.st_ctime_ns,
    )


def _p6_engine_add_public(  # noqa: C901, PLR0912 -- Existing Windows and POSIX input custody.
    archive: tarfile.TarFile, cache: Path, name: str, size: int, pin: str
) -> None:
    """Apply the existing native artifact identity reader to the exact public release file."""
    path = cache / "integration/p6-engine-public-01a23026" / name
    if name not in _P6_ENGINE_PUBLIC or _P6_ENGINE_PUBLIC[name] != (size, pin):
        raise InfraError("P6 engine public input refused")
    reader: Any = None
    if sys.platform == "win32":
        reader, head = _role_windows_artifact_reader()
        reader._directory(path.parent)  # noqa: SLF001 -- Existing frozen input directory reader.
        before_path = reader._windows_stat(path.lstat(), size)  # noqa: SLF001
        fd = reader._open_read(path)  # noqa: SLF001
    else:
        head = ""
        before_path = path.lstat()
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        if reader is not None:
            before = reader._windows_identity(fd, size)  # noqa: SLF001
            if before_path != before[0] or before != reader._windows_path_identity(path, size):  # noqa: SLF001
                raise InfraError("P6 engine public identity changed")
            actual_size = before[0][reader._STAT_SIZE]  # noqa: SLF001
        else:
            before = os.fstat(fd)
            if (
                not stat.S_ISREG(before.st_mode)
                or before.st_nlink != 1
                or _p6_public_identity(before) != _p6_public_identity(before_path)
            ):
                raise InfraError("P6 engine public identity refused")
            actual_size = before.st_size
        if actual_size != size:
            raise InfraError("P6 engine public size refused")
        source = _P6PublicStream(fd)
        member = _tar_member(name, size=size)
        member.mode = 0o444
        archive.addfile(member, cast("IO[bytes]", source))  # The tar reader needs only read().
        if source.count != size or source.digest.hexdigest() != pin:
            raise InfraError("P6 engine public digest refused")
        if reader is not None:
            if before != reader._windows_identity(  # noqa: SLF001
                fd, size
            ) or before != reader._windows_path_identity(path, size):  # noqa: SLF001
                raise InfraError("P6 engine public input changed")
            if _role_git_bytes("rev-parse", "HEAD").decode("ascii").strip() != head:
                raise InfraError("P6 engine input reader Git identity changed")
        elif _p6_public_identity(before) != _p6_public_identity(
            os.fstat(fd)
        ) or _p6_public_identity(before) != _p6_public_identity(path.lstat()):
            raise InfraError("P6 engine public input changed")
    finally:
        primary = sys.exception()
        try:
            os.close(fd)
        except BaseException as cleanup:
            if primary is not None:
                raise BaseExceptionGroup("P6 public input cleanup", [primary, cleanup]) from None
            raise


def _p6_engine_courier(staging: Path, pack: Path, cache: Path) -> dict[str, Any]:
    source, rows = _role_pack_inputs(pack)
    marker = _role_canonical({"case": "p6-native-engine-prerequisite"})
    payload = staging / "payload.tar.gz"
    with (
        payload.open("xb") as raw,
        gzip.GzipFile(fileobj=raw, mode="wb", mtime=0) as zipped,
        tarfile.open(fileobj=zipped, mode="w", format=tarfile.PAX_FORMAT) as archive,
    ):
        for name, (size, pin) in sorted(_P6_ENGINE_PUBLIC.items()):
            _p6_engine_add_public(archive, cache, name, size, pin)
        member = _tar_member("p6-engine-case.json", size=len(marker))
        member.mode = 0o444
        archive.addfile(member, io.BytesIO(marker))
    artifact_rows: dict[str, dict[str, object]] = {
        name: {"size": size, "sha256": pin} for name, (size, pin) in _P6_ENGINE_PUBLIC.items()
    }
    artifact_rows["p6-engine-case.json"] = {
        "size": len(marker),
        "sha256": hashlib.sha256(marker).hexdigest(),
    }
    source_sha = {name: hashlib.sha256(data).hexdigest() for name, data in sorted(source.items())}
    head = _role_git_bytes("rev-parse", "HEAD").decode("ascii").strip()
    if re.fullmatch(r"[0-9a-f]{40}", head) is None:
        raise InfraError("P6 engine source identity refused")
    pack_sha = hashlib.sha256(pack.read_bytes()).hexdigest()
    document = {
        "format": "linux-gate.p6-native-engine-prerequisite-payload.v1",
        "head": head,
        "source_archive_sha256": pack_sha,
        "source_files": source_sha,
        "source_sha256": hashlib.sha256(_role_canonical(source_sha)).hexdigest(),
        "artifacts": artifact_rows,
    }
    manifest = _role_canonical(document)
    (staging / "role-payload.json").write_bytes(manifest)
    with payload.open("rb") as source_file:
        payload_sha = hashlib.file_digest(source_file, "sha256").hexdigest()
    binding = {
        "format": "linux-gate.role-bootstrap-binding.v1",
        "source": {
            name: {"sha256": hashlib.sha256(data).hexdigest(), "size": len(data)}
            for name, data in sorted(rows.items())
        },
        "payload": artifact_rows,
        "pack_sha256": pack_sha,
        "payload_sha256": payload_sha,
        "role_manifest_sha256": hashlib.sha256(manifest).hexdigest(),
    }
    encoded = _role_canonical(binding)
    (staging / "binding.json").write_bytes(encoded)
    return {
        "binding_sha256": hashlib.sha256(encoded).hexdigest(),
        "source_pack_sha256": pack_sha,
        "payload_pack_sha256": payload_sha,
        "source_files": len(source),
        "sidecar_files": len(artifact_rows),
        "head": head,
        "source_sha256": document["source_sha256"],
    }


def _p6_image_courier(
    staging: Path,
    pack: Path,
    cache: Path,
    sealed: _PublicSource,
    captured: dict[str, bytes],
) -> dict[str, Any]:
    """Bind one public image input cohort; this is not IMAGE or phase acceptance."""
    source, rows = _role_pack_inputs(pack)
    if source != captured or _public_source_metadata() != sealed:
        raise InfraError("P6 image captured source changed")
    admitted = {name: oid for name, _mode, oid in sealed.public}
    if set(source) != set(admitted):
        raise InfraError("P6 image source closure refused")
    for name, data in source.items():
        blob = b"blob " + str(len(data)).encode("ascii") + b"\0" + data
        if hashlib.sha1(blob, usedforsecurity=False).hexdigest() != admitted[name]:
            raise InfraError("P6 image source Git object changed")

    wheelhouse = cache / "integration/p6-image-public-inputs-01a23026-r2/wheels"
    before = wheelhouse.lstat()
    if not stat.S_ISDIR(before.st_mode) or {path.name for path in wheelhouse.iterdir()} != set(
        _ROLE_ARM_WHEELS
    ):
        raise InfraError("P6 image wheelhouse closure refused")
    wheels = {
        name: _role_host_artifact(wheelhouse / name, 32 * 1024 * 1024)
        for name in sorted(_ROLE_ARM_WHEELS)
    }
    if _p6_public_identity(before) != _p6_public_identity(wheelhouse.lstat()):
        raise InfraError("P6 image wheelhouse changed")
    if any(
        hashlib.sha256(wheels[name]).hexdigest() != pin for name, pin in _ROLE_ARM_WHEELS.items()
    ):
        raise InfraError("P6 image locked wheel changed")

    try:
        builder = _role_captured_helper(
            "scripts/deploy/build_sbox_bootstrap.py",
            source["scripts/deploy/build_sbox_bootstrap.py"],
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
        context._locked_wheels(  # noqa: SLF001 -- The original context's exact closed wheel contract.
            source["deps/locks/safebox.lock"],
            wheels,
            verifier.Target("cp314", "manylinux_2_41_aarch64"),
        )
    except (KeyError, ValueError, TypeError) as error:
        raise InfraError("P6 image locked wheel closure refused") from error

    marker = _role_canonical({"case": "p6-native-image-build"})
    payload = staging / "payload.tar.gz"
    with (
        payload.open("xb") as raw,
        gzip.GzipFile(fileobj=raw, mode="wb", mtime=0) as zipped,
        tarfile.open(fileobj=zipped, mode="w", format=tarfile.PAX_FORMAT) as archive,
    ):
        for name, (size, pin) in sorted(_P6_ENGINE_PUBLIC.items()):
            _p6_engine_add_public(archive, cache, name, size, pin)
        for name, data in sorted({**wheels, "p6-image-case.json": marker}.items()):
            member = _tar_member(name, size=len(data))
            member.mode = 0o444
            archive.addfile(member, io.BytesIO(data))
    artifact_rows: dict[str, dict[str, object]] = {
        name: {"size": size, "sha256": pin} for name, (size, pin) in _P6_ENGINE_PUBLIC.items()
    }
    artifact_rows.update(
        {
            name: {"size": len(data), "sha256": hashlib.sha256(data).hexdigest()}
            for name, data in sorted({**wheels, "p6-image-case.json": marker}.items())
        }
    )
    if _public_source_metadata() != sealed:
        raise InfraError("P6 image source changed during courier")
    source_sha = {name: hashlib.sha256(data).hexdigest() for name, data in sorted(source.items())}
    pack_sha = hashlib.sha256(pack.read_bytes()).hexdigest()
    document = {
        "format": "linux-gate.p6-native-image-build-payload.v1",
        "head": sealed.head,
        "source_archive_sha256": pack_sha,
        "source_files": source_sha,
        "source_sha256": hashlib.sha256(_role_canonical(source_sha)).hexdigest(),
        "artifacts": artifact_rows,
    }
    manifest = _role_canonical(document)
    (staging / "role-payload.json").write_bytes(manifest)
    with payload.open("rb") as source_file:
        payload_sha = hashlib.file_digest(source_file, "sha256").hexdigest()
    binding = {
        "format": "linux-gate.role-bootstrap-binding.v1",
        "source": {
            name: {"sha256": hashlib.sha256(data).hexdigest(), "size": len(data)}
            for name, data in sorted(rows.items())
        },
        "payload": artifact_rows,
        "pack_sha256": pack_sha,
        "payload_sha256": payload_sha,
        "role_manifest_sha256": hashlib.sha256(manifest).hexdigest(),
    }
    encoded = _role_canonical(binding)
    (staging / "binding.json").write_bytes(encoded)
    return {
        "binding_sha256": hashlib.sha256(encoded).hexdigest(),
        "source_pack_sha256": pack_sha,
        "payload_pack_sha256": payload_sha,
        "source_files": len(source),
        "sidecar_files": len(artifact_rows),
        "head": sealed.head,
        "source_sha256": document["source_sha256"],
    }


def _role_prepare_courier(  # noqa: PLR0913 -- Original courier plus one fixed Gate-read purpose.
    staging: Path,
    pack: Path,
    cache: Path,
    *,
    metadata: bool = False,
    gate_read: bool = False,
    cli: bool = False,
    core_trade: bool = False,
    trade_portal: bool = False,
    gate_write: bool = False,
    capabilities: bool = False,
) -> dict[str, Any]:
    """Fixed source/payload DATA; original builder verification, no install or approval."""
    source, rows = _role_pack_inputs(pack)
    if capabilities:
        artifacts = {
            "p6-capabilities-case.json": _role_canonical({"case": "p6-native-capabilities"})
        }
    elif trade_portal:
        try:
            artifacts = _trade_portal_control_module().fresh_artifacts(
                source, cache, read=_role_host_artifact
            )
        except (RuntimeError, ValueError, KeyError, TypeError) as error:
            raise InfraError(
                "closed native Trade Portal source or wheel payload refused"
            ) from error
    elif core_trade:
        try:
            artifacts = _core_trade_control_module().fresh_artifacts(source, cache)
        except (RuntimeError, ValueError, KeyError, TypeError) as error:
            raise InfraError("closed native Core Trade source or wheel payload refused") from error
    elif cli:
        try:
            artifacts = _cli_control_module().fresh_artifacts(source, cache)
        except (RuntimeError, ValueError, KeyError, TypeError) as error:
            raise InfraError("closed native installer source or wheel payload refused") from error
    else:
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
        "format": "linux-gate.p6-native-capabilities-payload.v1"
        if capabilities
        else "linux-gate.core-trade-portal-payload.v1"
        if trade_portal
        else "linux-gate.core-trade-payload.v1"
        if core_trade
        else "linux-gate.cli-installed-payload.v1"
        if cli
        else "linux-gate.sbox-gate-write-payload.v1"
        if gate_write
        else "linux-gate.sbox-gate-read-payload.v1"
        if gate_read
        else "linux-gate.sbox-metadata-payload.v1"
        if metadata
        else "linux-gate.sbox-role-payload.v1",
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
    if cli or core_trade or capabilities:
        return {
            "binding_sha256": hashlib.sha256(encoded).hexdigest(),
            "source_pack_sha256": pack_sha,
            "payload_pack_sha256": binding["payload_sha256"],
            "source_files": len(source),
            "sidecar_files": len(artifacts),
            "head": head,
            "source_sha256": document["source_sha256"],
        }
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


def _brain_cli_approved_path() -> Path:
    return (
        _root_role_cache()
        / "p7-claude-provider/continuation-20261124/brain-approved-vendor-control"
        / "approved-payload"
        / _BRAIN_APPROVED_LEAF
    )


def _brain_cli_approved_preflight() -> None:
    """Cheap metadata only; the courier later owns the unchanged one live byte read."""
    try:
        info = _brain_cli_approved_path().lstat()
    except OSError as error:
        raise InfraError("approved brain CLI fixed artifact metadata unavailable") from error
    if not stat.S_ISREG(info.st_mode) or info.st_size != _BRAIN_APPROVED_BYTES:
        raise InfraError("approved brain CLI fixed artifact metadata refused")


def _release_prepare_courier(
    staging: Path,
    pack: Path,
    sealed: _PublicSource,
    source: Mapping[str, bytes],
    *,
    case: str = RELEASE_NATIVE_CASE,
) -> dict[str, Any]:
    """Dedicated public provenance for one closed purpose; no native readiness declaration."""
    if case not in _PUBLIC_NATIVE_CASES:
        raise InfraError("native public courier case refused")
    if case in _BRAIN_CLI_NATIVE_CASES and not _BRAIN_CLI_REQUIRED_SOURCE.issubset(source):
        raise InfraError("brain CLI required public source closure unavailable")
    if case in _B6_FIXED_NATIVE_CASES:
        _brain_composed_source_closure(set(source))
    captured, rows = _role_pack_inputs(pack)
    if (
        captured != source
        or _public_source_metadata(omit_bootstrap=sealed.omit_bootstrap) != sealed
    ):
        raise InfraError("native release public source binding refused")
    pins = {name: hashlib.sha256(data).hexdigest() for name, data in sorted(source.items())}
    recipe = _role_canonical(
        {
            "format": "linux-gate.release-native-inputs.v1",
            "case": case,
            "head": sealed.head,
            "tree": sealed.tree,
            "metadata": [list(row) for row in sealed.rows],
            "ignored": sealed.ignored.decode("ascii").split("\0")[:-1] if sealed.ignored else [],
            "source_files": pins,
            "source_date_epoch": _release_source_epoch(sealed.head),
        }
    )
    artifacts = {"release-inputs.json": recipe}
    if case in _B6_FIXED_NATIVE_CASES:
        artifacts.update(_brain_composed_artifacts(source, _root_role_cache()))
    if case == BRAIN_CLI_APPROVED_NATIVE_CASE:
        fixed = _brain_cli_approved_path()
        approved_bundle = _role_host_artifact(fixed, _BRAIN_APPROVED_BYTES)
        if (
            len(approved_bundle) != _BRAIN_APPROVED_BYTES
            or hashlib.sha256(approved_bundle).hexdigest() != _BRAIN_APPROVED_SHA256
        ):
            raise InfraError("approved brain CLI fixed artifact refused")
        artifacts[_BRAIN_APPROVED_LEAF] = approved_bundle
        if _public_source_metadata(omit_bootstrap=sealed.omit_bootstrap) != sealed:
            raise InfraError("approved brain CLI source binding changed during artifact capture")
    artifact_rows = {
        name: {"sha256": hashlib.sha256(data).hexdigest(), "size": len(data)}
        for name, data in artifacts.items()
    }
    payload = staging / "payload.tar.gz"
    with (
        payload.open("xb") as raw,
        gzip.GzipFile(fileobj=raw, mode="wb", mtime=0) as zipped,
        tarfile.open(fileobj=zipped, mode="w", format=tarfile.PAX_FORMAT) as archive,
    ):
        for name, data in artifacts.items():
            member = _tar_member(name, size=len(data))
            member.mode = 0o444
            archive.addfile(member, io.BytesIO(data))
    pack_sha = hashlib.sha256(pack.read_bytes()).hexdigest()
    source_sha = hashlib.sha256(_role_canonical(pins)).hexdigest()
    document = {
        "format": "linux-gate.release-native-payload.v1",
        "case": case,
        "head": sealed.head,
        "source_archive_sha256": pack_sha,
        "source_files": pins,
        "source_sha256": source_sha,
        "artifacts": artifact_rows,
    }
    manifest = _role_canonical(document)
    (staging / "role-payload.json").write_bytes(manifest)
    binding = {
        "format": "linux-gate.release-native-bootstrap-binding.v1",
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
    return {
        "binding_sha256": hashlib.sha256(encoded).hexdigest(),
        "source_pack_sha256": pack_sha,
        "payload_pack_sha256": binding["payload_sha256"],
        "source_files": len(source),
        "sidecar_files": len(artifacts),
        **(
            {"original_installer_sha256": pins["deploy/router/brain_cli_install.py"]}
            if case in _BRAIN_CLI_NATIVE_CASES
            else {}
        ),
        "head": sealed.head,
        "source_sha256": source_sha,
        "root_control_source": {
            name: pins["scripts/" + name] for name in ("linux_gate.py", "linux_si9_root_control.py")
        },
        **(
            {
                "approved_vendor_bundle": {
                    "file": _BRAIN_APPROVED_LEAF,
                    "size": _BRAIN_APPROVED_BYTES,
                    "sha256": _BRAIN_APPROVED_SHA256,
                }
            }
            if case == BRAIN_CLI_APPROVED_NATIVE_CASE
            else {}
        ),
        "current_producer": {
            "format": "linux-gate.release-native-inputs.v1",
            "native_bundle": "UNBUILT_UNOBSERVED",
            "tree": sealed.tree,
        },
    }


def _brain_composed_source_closure(names: set[str]) -> None:
    """Finite original-path inputs; all public immutable source still travels in the pack."""
    if not _BRAIN_COMPOSED_REQUIRED_SOURCE.issubset(names):
        raise InfraError("brain B6 required public source closure unavailable")


def _brain_composed_artifacts(source: Mapping[str, bytes], cache: Path) -> dict[str, bytes]:
    """Reuse the original wheel validator over thirteen local locked dependencies only."""
    _brain_composed_source_closure(set(source))
    validator = _trade_portal_control_module()
    if any(validator.WHEELS.get(name) != pin for name, pin in _BRAIN_COMPOSED_WHEELS.items()):
        raise InfraError("brain B6 dependency differs from the original pinned wheel table")
    directories = (
        cache / "integration/p6-core-trade-native-01a20b61/wheels",
        cache
        / (
            "continuation-20261024/p6-supervisor-runtime/image-integration-v1/"
            "l10-bundle-v1/locked-arm64-wheelhouse/wheels"
        ),
    )
    locks = b"\n".join(
        source[name]
        for name in ("requirements.lock", "deps/locks/safebox.lock", "requirements-dev.lock")
    )
    artifacts: dict[str, bytes] = {}
    for name, digest in _BRAIN_COMPOSED_WHEELS.items():
        if digest.encode("ascii") not in locks:
            raise InfraError("brain B6 dependency is absent from the original source locks")
        candidates = [directory / name for directory in directories if (directory / name).is_file()]
        if not candidates:
            raise InfraError("brain B6 local pinned dependency unavailable")
        try:
            data = _role_host_artifact(candidates[0], 32 * 1024 * 1024)
            if hashlib.sha256(data).hexdigest() != digest:
                raise InfraError("brain B6 local dependency bytes changed")
            validator.wheel_files(name, data)
        except (OSError, RuntimeError, ValueError, KeyError, TypeError) as error:
            raise InfraError("brain B6 closed dependency payload refused") from error
        artifacts[name] = data
    return artifacts


def _release_source_epoch(head: str) -> int:
    raw = _role_git_bytes("show", "-s", "--format=%ct", head).decode("ascii").strip()
    if (
        re.fullmatch(r"[0-9]{9,10}", raw) is None
        or not RELEASE_MIN_EPOCH <= int(raw) <= RELEASE_MAX_EPOCH
    ):
        raise InfraError("release actual commit epoch refused")
    return int(raw)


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
    exec(  # noqa: S102 - the fixed census literal, identical to the function part S2 sends
        compile(_ROOT_NATIVE_NAMESPACE_SOURCE, "<linux-gate.native-namespace-view.v1>", "exec"),
        scope,
    )
    return cast("dict[str, Any]", scope["_native_namespace_view"]())


_ROOT_ROLE_START: Final = (
    _ROOT_NATIVE_NAMESPACE_SOURCE
    + r"""
import hashlib, io, json, os, re, select, stat, sys, tarfile, time
arguments = sys.argv[1:]
if len(arguments) not in (4, 5):
    raise SystemExit("ROOT_ROLE_SOURCE_REFUSED")
run, binding_sha, expected_dev, expected_ino = arguments[:4]
purpose = arguments[4] if len(arguments) == 5 else ""
if purpose not in ("", "brain-b6-signin-ttl", "p6-native-image-build"):
    raise SystemExit("ROOT_ROLE_SOURCE_REFUSED")
ttl_case = purpose == "brain-b6-signin-ttl"
image_case = purpose == "p6-native-image-build"
role_seconds = 5400 if image_case else (1200 if ttl_case else 180)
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

def approved_payload_rows(binding, body):
    if type(body) is not dict or body.get("case") != "brain-cli-approved-installed":
        return False
    leaf = "claude-cli-2.1.292-approved.tar.gz"
    expected = {"size": 110318926,
                "sha256": "aa1cb6e9662c6b91bf9a9ba39195f0d5905f69c61762fa4e785a3944f5a69568"}
    if (binding["format"] != "linux-gate.release-native-bootstrap-binding.v1"
            or body.get("format") != "linux-gate.release-native-payload.v1"
            or body.get("artifacts") != binding["payload"]
            or type(binding["payload"]) is not dict
            or set(binding["payload"]) != {"release-inputs.json", leaf}
            or binding["payload"].get(leaf) != expected):
        refuse()
    return True

def engine_payload_rows(binding, body):
    if (type(body) is not dict
            or body.get("format") != "linux-gate.p6-native-engine-prerequisite-payload.v1"):
        return False
    expected = {
        "docker-29.10.1.tgz": {
            "size": 70732729,
            "sha256": "a38c8a9ef6d17bce07499bfd3a3688542274769dc3b4f75c06ea2705fe65053e"},
        "buildx-v0.39.1.linux-arm64": {
            "size": 63570080,
            "sha256": "05c88e0f9152825e609a1cdb391faf14d5f94d23d071eaecb87bae69d98da8b8"},
    }
    marker = b'{"case":"p6-native-engine-prerequisite"}'
    expected["p6-engine-case.json"] = {
        "size": len(marker), "sha256": hashlib.sha256(marker).hexdigest()}
    if (binding["format"] != "linux-gate.role-bootstrap-binding.v1"
            or body.get("artifacts") != binding["payload"]
            or binding["payload"] != expected):
        refuse()
    return True

def image_payload_rows(binding, body):
    if (type(body) is not dict
            or body.get("format") != "linux-gate.p6-native-image-build-payload.v1"):
        return False
    payload = binding.get("payload")
    wheels = {
        "cffi-2.1.1-cp314-cp314-manylinux2014_aarch64.manylinux_2_17_aarch64.whl":
            "58acb8ab8e295e6c5ea12f888cbb13cf21511ef2a3303a23f4325c29d17fe5c1",
        "cryptography-50.0.2-cp311-abi3-manylinux_2_34_aarch64.whl":
            "87e9ce85beb6b328ba370cc6e6aea483c92617b4c95b1d33a49297eb662bfb04",
        "pycparser-3.0-py3-none-any.whl":
            "b727414169a36b7d524c1c3e31839a521725078d7b2ff038656844266160a992",
        "websockets-17.2-cp314-cp314-manylinux2014_aarch64.manylinux_2_17_aarch64.manylinux_2_28_aarch64.whl":
            "c63ff5a21f26bd0e6a8464b53fadbe174825c8718ac14180df45665eaacdb6af",
    }
    engines = {
        "docker-29.10.1.tgz": {"size": 70732729,
            "sha256": "a38c8a9ef6d17bce07499bfd3a3688542274769dc3b4f75c06ea2705fe65053e"},
        "buildx-v0.39.1.linux-arm64": {"size": 63570080,
            "sha256": "05c88e0f9152825e609a1cdb391faf14d5f94d23d071eaecb87bae69d98da8b8"},
    }
    marker = b'{"case":"p6-native-image-build"}'
    engines["p6-image-case.json"] = {
        "size": len(marker), "sha256": hashlib.sha256(marker).hexdigest()}
    if (binding.get("format") != "linux-gate.role-bootstrap-binding.v1"
            or type(payload) is not dict or body.get("artifacts") != payload
            or set(payload) != set(engines) | set(wheels)):
        refuse()
    if any(payload[name] != row for name, row in engines.items()):
        refuse()
    for name, pin in wheels.items():
        row = payload[name]
        if (type(row) is not dict or set(row) != {"size", "sha256"}
                or type(row["size"]) is not int or not 0 < row["size"] <= 33554432
                or row["sha256"] != pin):
            refuse()
    return True

def rows_ok(rows, approved=False, engine=False):
    if type(rows) is not dict or not rows or len(rows) > 20000:
        refuse()
    for name, row in rows.items():
        if not path_ok(name) or type(row) is not dict or set(row) != {"size", "sha256"}:
            refuse()
        large = (approved and name == "claude-cli-2.1.292-approved.tar.gz"
                 and row == {"size": 110318926,
                             "sha256": ("aa1cb6e9662c6b91bf9a9ba39195f0d5905f69c61762fa4e7"
                                        "85a3944f5a69568")})
        engine_large = engine and name in ("docker-29.10.1.tgz", "buildx-v0.39.1.linux-arm64")
        if (type(row["size"]) is not int or row["size"] < 0
                or (row["size"] > 33554432 and not large and not engine_large)):
            refuse()
        if type(row["sha256"]) is not str or re.fullmatch(r"[0-9a-f]{64}", row["sha256"]) is None:
            refuse()

def unpack(parent, target, packed, rows, mode, approved=False):
    # No extract/extractall: every path, type, length and byte digest is closed.
    rows_ok(rows, approved)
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

def open_engine_payload(parent, expected_sha):
    fd = os.open("payload.tar.gz", os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC | os.O_NONBLOCK,
                 dir_fd=parent)
    owned.append(fd)
    before = os.fstat(fd)
    if (not stat.S_ISREG(before.st_mode) or (before.st_uid, before.st_gid) != (0, 0)
            or before.st_nlink != 1 or before.st_mode & 0o022
            or not 0 < before.st_size <= 134217728):
        refuse()
    digest = hashlib.sha256()
    total = 0
    while chunk := os.read(fd, 65536):
        check_timer()
        total += len(chunk)
        if total > before.st_size:
            refuse()
        digest.update(chunk)
    if total != before.st_size or digest.hexdigest() != expected_sha:
        refuse()
    if identity(os.fstat(fd)) != identity(before):
        refuse()
    if (identity(os.stat("payload.tar.gz", dir_fd=parent, follow_symlinks=False))
            != identity(before)):
        refuse()
    os.lseek(fd, 0, os.SEEK_SET)
    return fd, before

def unpack_engine_payload(parent, rows, fd, before):
    # These exact members were already closed by engine_payload_rows; no general limit is raised.
    rows_ok(rows, engine=True)
    os.mkdir("payload", 0o700, dir_fd=parent)
    root = os.open("payload", flags, dir_fd=parent)
    owned.append(root)
    seen = set()
    with os.fdopen(os.dup(fd), "rb") as packed:
        with tarfile.open(fileobj=packed, mode="r|gz") as archive:
            for member in archive:
                check_timer()
                if (member.name not in rows or member.name in seen or not member.isfile()
                        or member.linkname or member.issparse()
                        or member.size != rows[member.name]["size"]):
                    refuse()
                source = archive.extractfile(member)
                if source is None:
                    refuse()
                out = os.open(member.name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW |
                              os.O_CLOEXEC, 0o444, dir_fd=root)
                owned.append(out)
                member_hash = hashlib.sha256()
                remaining = member.size
                with source:
                    while remaining:
                        check_timer()
                        chunk = source.read(min(65536, remaining))
                        if not chunk:
                            refuse()
                        member_hash.update(chunk)
                        remaining -= len(chunk)
                        left = memoryview(chunk)
                        while left:
                            check_timer()
                            count = os.write(out, left)
                            if count <= 0:
                                refuse()
                            left = left[count:]
                if member_hash.hexdigest() != rows[member.name]["sha256"]:
                    refuse()
                os.fchmod(out, 0o444)
                os.fsync(out)
                close_owned(out)
                seen.add(member.name)
    if seen != set(rows) or identity(os.fstat(fd)) != identity(before):
        refuse()
    if (identity(os.stat("payload.tar.gz", dir_fd=parent, follow_symlinks=False))
            != identity(before)):
        refuse()
    os.fsync(root)
    close_owned(root)
    close_owned(fd)
try:
    timer = os.timerfd_create(time.CLOCK_MONOTONIC, flags=os.TFD_CLOEXEC | os.TFD_NONBLOCK)
    owned.append(timer)
    if timer != 3:
        refuse()
    os.timerfd_settime_ns(timer, initial=role_seconds * 1000000000, interval=0)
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
    if binding["format"] not in ("linux-gate.role-bootstrap-binding.v1",
                                  "linux-gate.release-native-bootstrap-binding.v1"):
        refuse()
    role_manifest = read(parent, "role-payload.json", 2097152, immutable=True)
    if hashlib.sha256(role_manifest).hexdigest() != binding["role_manifest_sha256"]:
        refuse()
    manifest_body = json.loads(role_manifest, object_pairs_hook=pairs)
    if (type(manifest_body) is not dict
            or ttl_case != (manifest_body.get("case") == "brain-b6-signin-ttl")
            or image_case != (manifest_body.get("format")
                              == "linux-gate.p6-native-image-build-payload.v1")):
        refuse()
    source_pack = read(parent, "snapshot.tar.gz", 268435456)
    if hashlib.sha256(source_pack).hexdigest() != binding["pack_sha256"]:
        refuse()
    is_engine = (engine_payload_rows(binding, manifest_body)
                 or image_payload_rows(binding, manifest_body))
    if is_engine:
        engine_fd, engine_before = open_engine_payload(parent, binding["payload_sha256"])
    else:
        payload_pack = read(parent, "payload.tar.gz", 134217728)
        if hashlib.sha256(payload_pack).hexdigest() != binding["payload_sha256"]:
            refuse()
    unpack(parent, "source", source_pack, binding["source"], 0o644)
    if is_engine:
        unpack_engine_payload(parent, binding["payload"], engine_fd, engine_before)
    else:
        unpack(parent, "payload", payload_pack, binding["payload"], 0o444,
               approved=approved_payload_rows(binding, manifest_body))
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
arguments = sys.argv[1:]
observe_image = len(arguments) == 5 and arguments[4] == "observe-p6-image"
observe_prefix = len(arguments) == 5 and arguments[4] == "observe-p6-image-prefix"
observe_owner = len(arguments) == 5 and arguments[4] == "observe-p6-image-owner"
if observe_image or observe_prefix or observe_owner:
    run, dev, ino, census_sha = arguments[:4]
    if (observe_prefix or observe_owner) and census_sha != "0" * 64:
        raise SystemExit("ROOT_ROLE_CLEANUP_UNCONFIRMED")
else:
    run, dev, ino, census_sha = arguments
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
    where = " line=" + str(sys._getframe(1).f_lineno) if observe_owner else ""
    raise SystemExit("ROOT_ROLE_CLEANUP_UNCONFIRMED" + where)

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
    edges = []
    for name in (None, "scratch", "linux-gate-installed-role", run):
        if name is not None:
            parent = current
            current = os.open(name, flags, dir_fd=parent)
            owned.append(current)
            before = os.fstat(current)
            named = os.stat(name, dir_fd=parent, follow_symlinks=False)
            if (before.st_dev, before.st_ino) != (named.st_dev, named.st_ino):
                refuse()
            if observe_owner:
                edges.append((parent, name, current, identity(before)))
        meta = os.fstat(current)
        if (not stat.S_ISDIR(meta.st_mode) or (meta.st_uid, meta.st_gid) != (0, 0)
                or meta.st_mode & 0o022):
            refuse()
        if name in ("linux-gate-installed-role", run) and stat.S_IMODE(meta.st_mode) != 0o700:
            refuse()
    if (meta.st_dev, meta.st_ino) != expected_root:
        refuse()
    base = current
    if observe_prefix:
        manifest = json.loads(read_file(base, "role-payload.json", 2097152),
                              object_pairs_hook=pairs)
        if (type(manifest) is not dict or manifest.get("format")
                != "linux-gate.p6-native-image-build-payload.v1"):
            refuse()
        logs = {}
        for name in ("p6-image-build.log", "p6-image-prune.log"):
            try:
                fd = os.open(name, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW | os.O_CLOEXEC,
                             dir_fd=base)
            except FileNotFoundError:
                continue
            owned.append(fd)
            before = os.fstat(fd)
            if (not stat.S_ISREG(before.st_mode) or (before.st_uid, before.st_gid) != (0, 0)
                    or before.st_nlink != 1 or stat.S_IMODE(before.st_mode) not in (0o600, 0o444)
                    or not 0 <= before.st_size <= 2097152):
                refuse()
            digest = hashlib.sha256()
            size = 0
            while chunk := os.read(fd, 65536):
                active()
                size += len(chunk)
                if size > before.st_size:
                    refuse()
                digest.update(chunk)
            if (size != before.st_size or identity(os.fstat(fd)) != identity(before)
                    or identity(os.stat(name, dir_fd=base, follow_symlinks=False))
                    != identity(before)):
                refuse()
            close_owned(fd)
            logs[name] = {"size": size, "sha256": digest.hexdigest(),
                          "stat": list(identity(before))}
        active()
        record = {"format": "linux-gate.p6-image-prefix-observation.v1", "run": run,
                  "dev": expected_root[0], "ino": expected_root[1], "logs": logs,
                  "namespace_removed": "UNPROVEN"}
        print("P6-IMAGE-PREFIX " + canonical(record).decode("ascii"))
        raise SystemExit(0)
    if observe_owner:
        payload_raw = read_file(base, "role-payload.json", 2097152)
        manifest = json.loads(payload_raw, object_pairs_hook=pairs)
        if (type(manifest) is not dict or payload_raw != canonical(manifest)
                or manifest.get("format") != "linux-gate.p6-native-image-build-payload.v1"
                or type(manifest.get("head")) is not str
                or re.fullmatch(r"[0-9a-f]{40}", manifest["head"]) is None):
            refuse()
        raw = read_file(base, "bootstrap-owner.json", 4096)
        bootstrap = json.loads(raw, object_pairs_hook=pairs)
        keys = {"format", "run", "dev", "ino", "pid", "pgid", "session", "start_ticks",
                "boot_id", "namespaces"}
        if (type(bootstrap) is not dict or set(bootstrap) != keys or raw != canonical(bootstrap)
                or bootstrap["format"] != "linux-gate.role-bootstrap-owner.v1"
                or bootstrap["run"] != run):
            refuse()
        for key in ("dev", "ino", "pid", "pgid", "session", "start_ticks"):
            if type(bootstrap[key]) is not int or bootstrap[key] < (0 if key == "dev" else 1):
                refuse()
        if ((bootstrap["dev"], bootstrap["ino"]) != expected_root
                or not bootstrap["pid"] == bootstrap["pgid"] == bootstrap["session"]
                or bootstrap["pid"] == os.getpid()):
            refuse()
        with open("/proc/sys/kernel/random/boot_id", encoding="ascii") as stream:
            boot = stream.read(128).strip()
        stored_namespaces = bootstrap["namespaces"]
        if type(stored_namespaces) is not dict:
            refuse()
        current_namespaces = _native_namespace_view()
        boot_matches = bootstrap["boot_id"] == boot
        namespace_matches = canonical(stored_namespaces) == canonical(current_namespaces)
        if not boot_matches or not namespace_matches:
            stored_mandatory = stored_namespaces.get("mandatory")
            current_mandatory = current_namespaces["mandatory"]
            comparisons = {}
            for name in ("pid", "user", "mnt"):
                comparisons[name] = (stored_mandatory[name] == current_mandatory[name]
                                     if type(stored_mandatory) is dict
                                     and name in stored_mandatory else None)
            comparisons["time"] = (stored_namespaces["time_interface"]
                                   == current_namespaces["time_interface"]
                                   if "time_interface" in stored_namespaces else None)
            for edge_parent, edge_name, edge_fd, before in edges:
                if (identity(os.fstat(edge_fd)) != before
                        or identity(os.stat(edge_name, dir_fd=edge_parent, follow_symlinks=False))
                        != before):
                    refuse()
            active()
            body = {"format": "linux-gate.p6-image-owner-observation.v1", "run": run,
                    "dev": expected_root[0], "ino": expected_root[1],
                    "bootstrap": {"pid": bootstrap["pid"], "status": "BOOT_NAMESPACE_MISMATCH"},
                    "payload_head": manifest["head"],
                    "payload_sha256": hashlib.sha256(payload_raw).hexdigest(),
                    "boot_matches": boot_matches, "ns_matches": namespace_matches,
                    "namespace_components_match": comparisons,
                    "cgroup_owner": None, "procs": None, "events": None, "children": None,
                    "namespace_removed": "UNPROVEN", "qualification": "OBSERVATION_ONLY"}
            print("P6-IMAGE-OWNER " + canonical(body).decode("ascii"))
            raise SystemExit(0)
        try:
            pidfd = os.pidfd_open(bootstrap["pid"])
        except ProcessLookupError:
            process_status = "PID_ABSENT"
        else:
            owned.append(pidfd)
            if select.select([pidfd], [], [], 0)[0]:
                process_status = "PIDFD_READY"
            else:
                procname = "/proc/" + str(bootstrap["pid"])
                procdir = os.open(procname, flags)
                owned.append(procdir)
                procidentity = identity(os.fstat(procdir))
                statfd = os.open("stat", os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC,
                                 dir_fd=procdir)
                owned.append(statfd)
                data = os.read(statfd, 4097)
                if len(data) > 4096 or not data or os.read(statfd, 1):
                    refuse()
                close_owned(statfd)
                end = data.rfind(b")")
                if end < 0 or not data.startswith(str(bootstrap["pid"]).encode("ascii") + b" ("):
                    refuse()
                fields = data[end + 1:].split()
                if len(fields) < 20:
                    refuse()
                pgid, session, start_ticks = int(fields[2]), int(fields[3]), int(fields[19])
                if (identity(os.fstat(procdir)) != procidentity
                        or identity(os.stat(procname, follow_symlinks=False)) != procidentity
                        or select.select([pidfd], [], [], 0)[0]):
                    refuse()
                close_owned(procdir)
                process_status = ("MATCHED_ALIVE" if
                                  (pgid, session, start_ticks) ==
                                  (bootstrap["pgid"], bootstrap["session"],
                                   bootstrap["start_ticks"])
                                  else "PID_IDENTITY_MISMATCH")
            close_owned(pidfd)
        bootstrap = {"pid": bootstrap["pid"], "status": process_status}
        owner = _p6_cgroup_read_record(base, "p6-engine-cgroup-owner.json")
        intent = _p6_cgroup_read_record(base, "p6-engine-cgroup-intent.json")
        if owner is None or intent is None:
            refuse()
        components = _p6_cgroup_record_components(owner, run, "owner")
        if (_p6_cgroup_record_components(intent, run, "intent") != components
                or owner["parent"] != intent["parent"]
                or owner["format"].rsplit(".", 1)[-1] != intent["format"].rsplit(".", 1)[-1]):
            refuse()
        def group_identity(meta):
            return (meta.st_dev, meta.st_ino, meta.st_mode, meta.st_uid, meta.st_gid)
        parent = os.open("/sys/fs/cgroup", flags)
        owned.append(parent)
        root_identity = group_identity(os.fstat(parent))
        if group_identity(os.stat("/sys/fs/cgroup", follow_symlinks=False)) != root_identity:
            refuse()
        cgroup_edges = [(None, "/sys/fs/cgroup", parent, root_identity)]
        for component in components:
            active()
            edge_parent = parent
            parent = os.open(component, flags, dir_fd=edge_parent)
            owned.append(parent)
            before = group_identity(os.fstat(parent))
            if (group_identity(os.stat(component, dir_fd=edge_parent, follow_symlinks=False))
                    != before):
                refuse()
            cgroup_edges.append((edge_parent, component, parent, before))
        if group_identity(os.fstat(parent)) != tuple(owner["parent"]):
            refuse()
        name = owner["name"]
        group = os.open(name, flags, dir_fd=parent)
        owned.append(group)
        expected_group = tuple(owner["group"])
        def verify_group():
            if (group_identity(os.fstat(parent)) != tuple(owner["parent"])
                    or group_identity(os.fstat(group)) != expected_group
                    or group_identity(os.stat(name, dir_fd=parent, follow_symlinks=False))
                        != expected_group):
                refuse()
        verify_group()
        def read_kernel(name, directory):
            fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=directory)
            owned.append(fd)
            before = os.fstat(fd)
            if not stat.S_ISREG(before.st_mode) or (before.st_uid, before.st_gid) != (0, 0):
                refuse()
            data = bytearray()
            while True:
                active()
                chunk = os.read(fd, 4096)
                if not chunk:
                    break
                data.extend(chunk)
                if len(data) > 4096:
                    refuse()
            if (group_identity(os.fstat(fd)) != group_identity(before)
                    or group_identity(os.stat(name, dir_fd=directory, follow_symlinks=False))
                        != group_identity(before)):
                refuse()
            close_owned(fd)
            return bytes(data).decode("ascii")
        def direct_children(directory):
            children = []
            size = 0
            with os.scandir(directory) as entries:
                for entry in entries:
                    active()
                    info = entry.stat(follow_symlinks=False)
                    if not stat.S_ISDIR(info.st_mode):
                        continue
                    if (info.st_uid, info.st_gid) != (0, 0):
                        refuse()
                    size += len(os.fsencode(entry.name)) + 128
                    if size > 4096:
                        refuse()
                    children.append({"name": entry.name, "identity": list(group_identity(info))})
            return children
        procs = read_kernel("cgroup.procs", group)
        events = read_kernel("cgroup.events", group)
        children = direct_children(group)
        verify_group()
        for edge_parent, edge_name, edge_fd, before in cgroup_edges:
            if edge_parent is None:
                named = os.stat(edge_name, follow_symlinks=False)
            else:
                named = os.stat(edge_name, dir_fd=edge_parent, follow_symlinks=False)
            if group_identity(os.fstat(edge_fd)) != before or group_identity(named) != before:
                refuse()
        for edge_parent, edge_name, edge_fd, before in edges:
            if (identity(os.fstat(edge_fd)) != before
                    or identity(os.stat(edge_name, dir_fd=edge_parent, follow_symlinks=False))
                    != before):
                refuse()
        active()
        body = {
            "format": "linux-gate.p6-image-owner-observation.v1", "run": run,
            "dev": expected_root[0], "ino": expected_root[1], "cgroup_owner": owner,
            "bootstrap": bootstrap, "payload_head": manifest["head"],
            "payload_sha256": hashlib.sha256(payload_raw).hexdigest(),
            "procs": procs, "events": events, "children": children,
            "namespace_removed": "UNPROVEN", "qualification": "OBSERVATION_ONLY",
        }
        encoded = json.dumps(body, sort_keys=True, separators=(",", ":"))
        if len(encoded) > 65536:
            refuse()
        print("P6-IMAGE-OWNER " + encoded)
        raise SystemExit(0)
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
    if observe_image:
        manifest = json.loads(read_file(base, "role-payload.json", 2097152),
                              object_pairs_hook=pairs)
        if (type(manifest) is not dict or manifest.get("format")
                != "linux-gate.p6-native-image-build-payload.v1"):
            refuse()
        logs = {}
        for name in ("p6-image-build.log", "p6-image-prune.log"):
            if name not in expected:
                continue
            fd = os.open(name, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW | os.O_CLOEXEC,
                         dir_fd=base)
            owned.append(fd)
            before = os.fstat(fd)
            if (not stat.S_ISREG(before.st_mode) or (before.st_uid, before.st_gid) != (0, 0)
                    or before.st_nlink != 1 or stat.S_IMODE(before.st_mode) != 0o444
                    or not 0 <= before.st_size <= 2097152
                    or list(identity(before)) != expected[name]["stat"]):
                refuse()
            digest = hashlib.sha256()
            size = 0
            while chunk := os.read(fd, 65536):
                active()
                size += len(chunk)
                if size > before.st_size:
                    refuse()
                digest.update(chunk)
            if (size != before.st_size or identity(os.fstat(fd)) != identity(before)
                    or identity(os.stat(name, dir_fd=base, follow_symlinks=False))
                    != identity(before)):
                refuse()
            close_owned(fd)
            logs[name] = {"size": size, "sha256": digest.hexdigest()}
        partial = None
        if "p6-image-output.partial.json" in expected:
            partial = read_file(base, "p6-image-output.partial.json", 65536).decode("ascii")
        archive = expected.get("p6-image.tar")
        if archive is not None:
            meta = archive["stat"]
            if (archive["link"] is not None or not stat.S_ISREG(meta[2])
                    or meta[3:6] != [0, 0, 1] or stat.S_IMODE(meta[2]) != 0o444
                    or not 0 < meta[6] <= 4294967296):
                refuse()
        active()
        record = {"format": "linux-gate.p6-image-observation.v1", "run": run,
                  "dev": expected_root[0], "ino": expected_root[1], "logs": logs,
                  "archive": archive, "partial": partial}
        print("P6-IMAGE-OBSERVATION " + canonical(record).decode("ascii"))
        raise SystemExit(0)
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


def _p6_image_owner_observer_program() -> str:
    """Use the original cgroup record readers in the fixed read-only courier."""
    prefix = "\n".join(
        (
            "import os, stat, sys, json",
            "from typing import Any",
            "from collections.abc import Mapping",
            "class InfraError(Exception): pass",
            f"_P6_CGROUP_RECORD_LIMIT = {_P6_CGROUP_RECORD_LIMIT}",
            f"_P6_CGROUP_ID_FIELDS = {_P6_CGROUP_ID_FIELDS}",
            *(
                inspect.getsource(item)
                for item in (
                    _role_canonical,
                    _p6_public_identity,
                    _p6_cgroup_read_record,
                    _p6_cgroup_record_components,
                )
            ),
        )
    )
    program = prefix + "\n" + _ROOT_ROLE_CLEAN
    compile(program, "<p6-image-owner-observer>", "exec", dont_inherit=True)
    return program


def root_role_observe_p6_image_owner_command(run: str, dev: int, ino: int) -> str:
    """Observe the original owner without authorizing cleanup or claiming retirement."""
    import base64  # noqa: PLC0415 -- Keep this transport local to the observer command.
    import zlib  # noqa: PLC0415 -- Keep this transport local to the observer command.

    if type(dev) is not int or type(ino) is not int or dev < 0 or ino <= 0:
        raise UsageError("invalid installed-role creation identity")
    program = _p6_image_owner_observer_program()
    encoded = base64.b64encode(zlib.compress(program.encode("utf-8"))).decode("ascii")
    courier = (
        "import base64,zlib;exec(compile(zlib.decompress(base64.b64decode("
        + repr(encoded)
        + ")), '<p6-image-owner-observer>', 'exec'))"
    )
    return shlex.join(
        (
            "exec",
            ROUTER_PYTHON,
            "-I",
            "-S",
            "-B",
            "-c",
            courier,
            validate_root_role_run(run),
            str(dev),
            str(ino),
            "0" * 64,
            "observe-p6-image-owner",
        )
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


def root_role_start_command(
    run: str, binding_sha256: str, dev: int, ino: int, *, case: str = ""
) -> str:
    """Only pinned courier bytes and the actual native creation identity reach Root."""
    if case not in {"", BRAIN_SIGNIN_TTL_NATIVE_CASE, "p6-native-image-build"}:
        raise UsageError("only fixed native cases may select their distinct subject budget")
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
            *((case,) if case else ()),
        )
    )


def root_role_observe_p6_image_command(run: str, dev: int, ino: int, census_sha256: str) -> str:
    """Inspect the fixed image outputs through the original retired-owner reader."""
    if re.fullmatch(r"[0-9a-f]{64}", census_sha256) is None:
        raise UsageError("invalid installed-role census hash")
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
            _ROOT_ROLE_CLEAN,
            validate_root_role_run(run),
            str(dev),
            str(ino),
            census_sha256,
            "observe-p6-image",
        )
    )


def root_role_observe_p6_image_prefix_command(run: str, dev: int, ino: int) -> str:
    """Observe a fixed public log prefix without making a retirement claim."""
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
            _ROOT_ROLE_CLEAN,
            validate_root_role_run(run),
            str(dev),
            str(ino),
            "0" * 64,
            "observe-p6-image-prefix",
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


def check_target(
    link: RouterLink, cwd: Path, *, process_witness: bool = False
) -> dict[str, Any] | None:
    """Refuse the target unless it is the link's test container, answering that target's own host
    name (``target_command``): before every run, before anything is created there."""
    if type(process_witness) is not bool:
        raise UsageError("process_witness must be a boolean")
    command = (
        _target_process_witness_command(link.target.hostname)
        if process_witness
        else target_command()
    )
    code, output = link.remote(command, cwd=cwd)
    problems = target_answer_problems(code, output, expected=link.target.hostname)
    if problems:
        raise InfraError(
            f"refused target {link.target.host}: it is not the test container "
            f"{link.target.hostname} ({'; '.join(problems)}); the product container is never a "
            "test target"
        )
    return _target_process_witness_answer(output) if process_witness else None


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
    return run, result, removed, {**counts, **({"e18_inputs": inputs} if inputs else {})}


class _InstalledRoleControl(Protocol):
    def run_p6_native_capabilities(self) -> dict[str, Any]: ...

    def run_p6_native_engine_prerequisite(self) -> dict[str, Any]: ...

    def run_p6_native_image_build(self) -> dict[str, Any]: ...

    def run_p6_native_activation_calibration(self) -> dict[str, Any]: ...

    # The loaded control's own declaration and read-only readers (the S3 precondition census).
    ROLE_PRECONDITIONS: Mapping[str, object]
    ROLE_UID: int
    ADV12_UIDS: frozenset[int]
    ControlError: type[Exception]

    def _role_gate_data(self) -> Any: ...  # noqa: ANN401 -- Same dynamically loaded stdlib resource helper.

    def run_installed_role(
        self,
        *,
        metadata: bool = False,
        adv12: bool = False,
        gate_read: bool = False,
        gate_write: bool = False,
        calibration: bool = False,
        app_python: Path | None = None,
    ) -> dict[str, Any]: ...

    def _role_parent(self, path: Path) -> int: ...

    def _role_close(self, fds: tuple[int, ...]) -> None: ...

    def _role_uid_preabsence(self, uids: frozenset[int] = ...) -> None: ...

    def _adv12_production_words(self) -> list[str]: ...

    def run_native_release(self) -> dict[str, Any]: ...

    def run_cli_install(self) -> dict[str, Any]: ...

    def run_brain_cli_install(self) -> dict[str, Any]: ...

    def run_brain_cli_approved_install(self) -> dict[str, Any]: ...

    def run_brain_composed_fixture(self) -> dict[str, Any]: ...

    def run_brain_signin_ttl_fixture(self) -> dict[str, Any]: ...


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


def _p6_image_local_hash(  # noqa: C901, PLR0912 -- Windows and POSIX native descriptor custody.
    path: Path, maximum: int
) -> tuple[str, int]:
    """Stream one fixed output with the existing native local identity reader."""
    reader: Any = None
    if sys.platform == "win32":
        reader, head = _role_windows_artifact_reader()
        reader._directory(path.parent)  # noqa: SLF001 -- Existing Windows path custody.
        before_path = reader._windows_stat(path.lstat(), maximum)  # noqa: SLF001
        fd = reader._open_read(path)  # noqa: SLF001
    else:
        head = ""
        before_path = path.lstat()
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        if reader is not None:
            before = reader._windows_identity(fd, maximum)  # noqa: SLF001
            if before_path != before[0] or before != reader._windows_path_identity(path, maximum):  # noqa: SLF001
                raise InfraError("P6 image local output identity changed")
            size = before[0][reader._STAT_SIZE]  # noqa: SLF001
        else:
            before = os.fstat(fd)
            if (
                not stat.S_ISREG(before.st_mode)
                or before.st_nlink != 1
                or not 0 <= before.st_size <= maximum
                or _p6_public_identity(before) != _p6_public_identity(before_path)
            ):
                raise InfraError("P6 image local output identity refused")
            size = before.st_size
        digest = hashlib.sha256()
        count = 0
        while chunk := os.read(fd, 1024 * 1024):
            count += len(chunk)
            if count > size:
                raise InfraError("P6 image local output grew")
            digest.update(chunk)
        if count != size:
            raise InfraError("P6 image local output truncated")
        if reader is not None:
            if before != reader._windows_identity(fd, maximum) or before != (  # noqa: SLF001
                reader._windows_path_identity(path, maximum)  # noqa: SLF001
            ):
                raise InfraError("P6 image local output changed")
            if _role_git_bytes("rev-parse", "HEAD").decode("ascii").strip() != head:
                raise InfraError("P6 image local reader source changed")
        elif _p6_public_identity(before) != _p6_public_identity(
            os.fstat(fd)
        ) or _p6_public_identity(before) != _p6_public_identity(path.lstat()):
            raise InfraError("P6 image local output changed")
        return digest.hexdigest(), count
    finally:
        primary = sys.exception()
        try:
            os.close(fd)
        except BaseException as error:
            if primary is not None:
                raise BaseExceptionGroup(
                    "P6 image local descriptor cleanup", [primary, error]
                ) from None
            raise


def _p6_image_fetch(  # noqa: C901, PLR0912, PLR0915 -- One original fixed output transaction.
    link: RouterLink, run: str, creation: Mapping[str, Any], run_dir: Path, head: str
) -> dict[str, Any]:
    """Read back only the fixed public IMAGE outputs before original scope CLEAN."""
    if link.target != router_target(name="test"):
        raise InfraError("P6 image output target refused")
    raw_census = _role_host_artifact(run_dir / "namespace-census.json", 16 * 1024 * 1024)
    census_sha = hashlib.sha256(raw_census).hexdigest()
    check_target(link, run_dir)
    command = root_role_observe_p6_image_command(run, creation["dev"], creation["ino"], census_sha)
    code, text = link.remote(command, cwd=run_dir)
    prefix = "P6-IMAGE-OBSERVATION "
    lines = [line.removeprefix(prefix) for line in text.splitlines() if line.startswith(prefix)]
    if (
        code != 0
        or len(lines) != 1
        or len(lines[0].encode("utf-8")) > _TARGET_PROCESS_WITNESS_LIMIT
    ):
        raise InfraError("P6 image output observation unavailable")
    try:
        observed = json.loads(lines[0], object_pairs_hook=_strict_json_pairs)
        if (
            type(observed) is not dict
            or set(observed) != {"format", "run", "dev", "ino", "logs", "archive", "partial"}
            or observed["format"] != "linux-gate.p6-image-observation.v1"
            or (observed["run"], observed["dev"], observed["ino"])
            != (run, creation["dev"], creation["ino"])
            or type(observed["logs"]) is not dict
            or set(observed["logs"]) - {"p6-image-build.log", "p6-image-prune.log"}
        ):
            raise ValueError("P6 image observation shape")  # noqa: TRY301 -- One parse boundary.
        partial = observed["partial"]
        archive = observed["archive"]
        image = None
        if partial is not None:
            if type(partial) is not str:
                raise ValueError("P6 image partial shape")  # noqa: TRY301
            image = json.loads(partial, object_pairs_hook=_strict_json_pairs)
            if (
                type(image) is not dict
                or set(image) != {"head", "image_id", "archive"}
                or image["head"] != head
                or type(image["image_id"]) is not str
                or re.fullmatch(r"sha256:[0-9a-f]{64}", image["image_id"]) is None
                or type(image["archive"]) is not dict
                or set(image["archive"]) != {"name", "sha256", "size"}
                or image["archive"]["name"] != "p6-image.tar"
                or type(image["archive"]["size"]) is not int
                or not 0 < image["archive"]["size"] <= 4 * 1024 * 1024 * 1024
                or type(image["archive"]["sha256"]) is not str
                or re.fullmatch(r"[0-9a-f]{64}", image["archive"]["sha256"]) is None
                or type(archive) is not dict
                or archive.get("stat", [None] * 7)[6] != image["archive"]["size"]
            ):
                raise ValueError("P6 image partial binding")  # noqa: TRY301
        elif archive is not None:
            raise ValueError("P6 image output has no completed receipt")  # noqa: TRY301
        for row in observed["logs"].values():
            if (
                type(row) is not dict
                or set(row) != {"size", "sha256"}
                or type(row["size"]) is not int
                or not 0 <= row["size"] <= 2 * 1024 * 1024
                or type(row["sha256"]) is not str
                or re.fullmatch(r"[0-9a-f]{64}", row["sha256"]) is None
            ):
                raise ValueError("P6 image log observation")  # noqa: TRY301
    except (KeyError, TypeError, ValueError, IndexError) as error:
        raise InfraError("P6 image output observation refused") from error
    result: dict[str, Any] = {
        "format": "linux-gate.p6-image-transfer.v1",
        "head": head,
        "run": run,
        "logs": observed["logs"],
        "archive": None,
    }
    for name, row in observed["logs"].items():
        destination = run_dir / name
        if destination.exists() or destination.is_symlink():
            raise InfraError("P6 image local log already exists")
        code, _output = link.copy(
            f"{link.target.host}:{ROOT_ROLE_RUNS}/{run}/{name}", "./" + name, cwd=run_dir
        )
        if code != 0 or _p6_image_local_hash(destination, 2 * 1024 * 1024) != (
            row["sha256"],
            row["size"],
        ):
            raise InfraError("P6 image log byte readback refused")
    if image is not None:
        cache = _root_role_cache()
        integration = cache / "integration"
        if sys.platform == "win32":
            reader, _head = _role_windows_artifact_reader()
            reader._directory(integration)  # noqa: SLF001 -- Existing canonical directory reader.
        elif integration.resolve(strict=True) != integration.absolute():
            raise InfraError("P6 image integration parent refused")
        parent = integration / "p6-image-results"
        if not parent.exists() and not parent.is_symlink():
            parent.mkdir(mode=0o700)
        if parent.is_symlink() or parent.is_junction() or not parent.is_dir():
            raise InfraError("P6 image result parent refused")
        output_dir = parent / validate_root_role_run(run)
        output_dir.mkdir(mode=0o700)
        destination = output_dir / "p6-image.tar"
        code, _output = link.copy(
            f"{link.target.host}:{ROOT_ROLE_RUNS}/{run}/p6-image.tar",
            "./p6-image.tar",
            cwd=output_dir,
        )
        expected = image["archive"]
        if code != 0 or _p6_image_local_hash(destination, 4 * 1024 * 1024 * 1024) != (
            expected["sha256"],
            expected["size"],
        ):
            raise InfraError("P6 image archive byte readback refused")
        result["archive"] = {**expected, "path": str(destination), "image_id": image["image_id"]}
    encoded = _role_canonical(result) + b"\n"
    receipt = run_dir / "p6-image-transfer.json"
    _write_exclusive(receipt, encoded)
    if _role_host_artifact(receipt, _TARGET_PROCESS_WITNESS_LIMIT) != encoded:
        raise InfraError("P6 image transfer receipt byte readback refused")
    return result


def _p6_image_fetch_prefix(  # noqa: C901 -- One fixed read-only uncertain-output path.
    link: RouterLink, run: str, creation: Mapping[str, Any], run_dir: Path, head: str
) -> None:
    """Copy only stable public log prefixes; never infer owner retirement or cleanup."""
    if link.target != router_target(name="test"):
        raise InfraError("P6 image prefix target refused")
    check_target(link, run_dir)
    command = root_role_observe_p6_image_prefix_command(run, creation["dev"], creation["ino"])

    def observe() -> dict[str, Any]:
        code, text = link.remote(command, cwd=run_dir)
        prefix = "P6-IMAGE-PREFIX "
        lines = [line.removeprefix(prefix) for line in text.splitlines() if line.startswith(prefix)]
        if (
            code != 0
            or len(lines) != 1
            or len(lines[0].encode("utf-8")) > _TARGET_PROCESS_WITNESS_LIMIT
        ):
            raise InfraError("P6 image prefix observation unavailable")
        try:
            body = json.loads(lines[0], object_pairs_hook=_strict_json_pairs)
            if (
                type(body) is not dict
                or set(body) != {"format", "run", "dev", "ino", "logs", "namespace_removed"}
                or body["format"] != "linux-gate.p6-image-prefix-observation.v1"
                or (body["run"], body["dev"], body["ino"])
                != (run, creation["dev"], creation["ino"])
                or body["namespace_removed"] != "UNPROVEN"
                or type(body["logs"]) is not dict
                or set(body["logs"]) - {"p6-image-build.log", "p6-image-prune.log"}
            ):
                raise ValueError("P6 image prefix shape")  # noqa: TRY301
            for row in body["logs"].values():
                if (
                    type(row) is not dict
                    or set(row) != {"size", "sha256", "stat"}
                    or type(row["size"]) is not int
                    or not 0 <= row["size"] <= 2 * 1024 * 1024
                    or type(row["sha256"]) is not str
                    or re.fullmatch(r"[0-9a-f]{64}", row["sha256"]) is None
                    or type(row["stat"]) is not list
                    or len(row["stat"]) != 9  # noqa: PLR2004 -- Original namespace identity arity.
                    or any(type(value) is not int for value in row["stat"])
                    or row["stat"][3:6] != [0, 0, 1]
                    or not stat.S_ISREG(row["stat"][2])
                    or stat.S_IMODE(row["stat"][2]) not in (0o600, 0o444)
                    or row["stat"][6] != row["size"]
                ):
                    raise ValueError("P6 image prefix metadata")  # noqa: TRY301
        except (KeyError, TypeError, ValueError) as error:
            raise InfraError("P6 image prefix observation refused") from error
        return cast("dict[str, Any]", body)

    before = observe()
    copies = {}
    for name, row in before["logs"].items():
        local_name = "p6-image-prefix-" + name.removeprefix("p6-image-")
        destination = run_dir / local_name
        if destination.exists() or destination.is_symlink():
            raise InfraError("P6 image prefix destination already exists")
        code, _output = link.copy(
            f"{link.target.host}:{ROOT_ROLE_RUNS}/{run}/{name}", "./" + local_name, cwd=run_dir
        )
        if code != 0 or _p6_image_local_hash(destination, 2 * 1024 * 1024) != (
            row["sha256"],
            row["size"],
        ):
            raise InfraError("P6 image prefix byte readback refused")
        copies[name] = {"local": local_name, "sha256": row["sha256"], "size": row["size"]}
    if observe() != before:
        raise InfraError("P6 image prefix changed during transfer")
    encoded = (
        _role_canonical(
            {
                "format": "linux-gate.p6-image-prefix-transfer.v1",
                "head": head,
                "run": run,
                "logs": copies,
                "namespace_removed": "UNPROVEN",
            }
        )
        + b"\n"
    )
    receipt = run_dir / "p6-image-prefix-transfer.json"
    _write_exclusive(receipt, encoded)
    if _role_host_artifact(receipt, _TARGET_PROCESS_WITNESS_LIMIT) != encoded:
        raise InfraError("P6 image prefix receipt byte readback refused")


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


def _strict_json_pairs(items: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for name, value in items:
        if name in result:
            raise ValueError("duplicate JSON field")
        result[name] = value
    return result


def _write_exclusive(path: Path, data: bytes) -> None:
    with path.open("xb") as handle:  # O_EXCL: a record is written once, never replaced.
        handle.write(data)


# --- Native precondition census of the installed-role controls (AGENTS.md lesson 75) -----------
# Root's narrow lease (ROOT_PRECONDITION_V2_Q1_Q8_DISPOSITION Q8, R1, R2): S2 is one read-only ssh
# census of the literal Root .3 after the unchanged check_target and the exact pack, before the
# remote mkrun; S3 is the same census in the control process after RouterLock and before
# _RootRoleFence. The ordinary router run (S1) and si9-fd3 are not part of this lease.
PRECONDITION_CENSUS_FORMAT: Final = "linux-gate.precondition-census.v1"
PRECONDITION_RECORD_FORMAT: Final = "linux-gate.precondition-record.v1"
PRECONDITION_MARKER: Final = "LINUX-GATE-CENSUS "
PRECONDITION_RECORD_LINE: Final = "LINUX-GATE-PRECONDITION-RECORD "
PRECONDITION_CENSUS_LIMIT: Final = 4096  # one canonical census line
PRECONDITION_RECORD_LIMIT: Final = 8192  # census + binding + declaration + native + refusals
PRECONDITION_EVIDENCE: Final = "precondition-census.json"
_PRECONDITION_HOST_LIMIT: Final = 128  # the recorded manifest host, bounded DATA
# The separate reviewed promotion switch (Root Q5): (purpose, case, field) triples whose census
# word refuses before the effect. EMPTY: every census word is recorded only; a triple is added
# only by its own reviewed change with its hostile controls, never from one healthy record. The
# control's own readers, its declaration and FD retirement are mandatory and never listed here.
_PRECONDITION_ENFORCED: Final[frozenset[tuple[str, str, str]]] = frozenset()
# The fields S3 reads with the control module's OWN readers (enforced from the start: the same
# functions run_installed_role calls after the fence; Root Q1).
_PRECONDITION_NATIVE_FIELDS: Final = frozenset(
    {"adv12_production", "prefix_parents", "uids_adv12", "uids_role"}
)
_ROOT_ROLE_CASES: Final = frozenset(
    {
        "p6-native-capabilities",
        "p6-native-engine-prerequisite",
        "p6-native-image-build",
        "p6-native-activation-calibration",
        "sbox-installed-role",
        "sbox-installed-metadata",
        "sbox-installed-gate-read",
        "sbox-installed-gate-write",
        "sbox-installed-adv12",
        "cli-installed",
        "core-trade",
        "core-trade-portal",
        BRAIN_CLI_NATIVE_CASE,
        BRAIN_CLI_APPROVED_NATIVE_CASE,
        BRAIN_COMPOSED_NATIVE_CASE,
        BRAIN_SIGNIN_TTL_NATIVE_CASE,
    }
)
_PRECONDITION_ROLE_FIELDS: Final = frozenset(
    {
        "adv12_mounts", "adv12_production", "caps_drop", "caps_required", "container",
        "credentials", "data_acl", "data_search_capped", "groups", "prefix_metadata",
        "prefix_parents", "prefixes", "uids_adv12", "uids_role",
    }
)  # fmt: skip
# Each purpose's closed field set: role (S2, before mkrun) adds the markers of every nonce;
# control (S3) runs under the lock with its own nonce present, so it has none.
PRECONDITION_FIELDS: Final[Mapping[str, frozenset[str]]] = MappingProxyType(
    {"role": _PRECONDITION_ROLE_FIELDS | {"markers"}, "control": _PRECONDITION_ROLE_FIELDS}
)
# The MEASURED vocabulary of each field. Any other word (an errno name such as EACCES or ESRCH,
# REFUSED, UNSAFE where not listed, UNSAMPLED) is UNMEASURED: it never satisfies a declaration
# and is never read as ABSENT.
PRECONDITION_WORDS: Final[Mapping[str, frozenset[str]]] = MappingProxyType(
    {
        "adv12_mounts": frozenset({"ABSENT", "PRESENT"}),
        "adv12_production": frozenset({"ABSENT", "PRESENT"}),
        "caps_drop": frozenset({"PRESENT", "ABSENT"}),
        "caps_required": frozenset({"PRESENT", "ABSENT"}),
        "container": frozenset({"TRADER_TEST", "OTHER"}),
        "credentials": frozenset({"ROOT", "NOT_ROOT"}),
        "data_acl": frozenset({"ABSENT", "PRESENT", "UNSUPPORTED", "NO_PATH"}),
        "data_search_capped": frozenset(
            {"GRANTED", "DENIED", "NOT_DIR", "ABSENT", "ACL_UNMODELED"}
        ),
        "groups": frozenset({"ROOT_ONLY", "OTHER"}),
        "markers": frozenset({"ABSENT", "PRESENT"}),
        "prefix_metadata": frozenset({"ABSENT", "PRESENT"}),
        "prefix_parents": frozenset({"ROOT_SAFE", "UNSAFE"}),
        "prefixes": frozenset({"ABSENT", "PRESENT"}),
        # LIVE_OR_MALFORMED: the native _role_uid_preabsence refused (one ControlError for both).
        "uids_adv12": frozenset({"ABSENT", "PRESENT", "LIVE_OR_MALFORMED"}),
        "uids_role": frozenset({"ABSENT", "PRESENT", "LIVE_OR_MALFORMED"}),
    }
)
# A measured word outside the declaration refuses with the existing retire vocabulary.
_PRECONDITION_REFUSAL: Final[Mapping[str, str]] = MappingProxyType(
    {
        "adv12_mounts": "DATA_METADATA",
        "adv12_production": "DATA_METADATA",
        "caps_drop": "MISMATCH",
        "caps_required": "MISMATCH",
        "container": "TARGET",
        "credentials": "CREDENTIALS",
        "data_acl": "DATA_METADATA",
        "data_search_capped": "DATA_METADATA",
        "groups": "MISMATCH",
        "markers": "MARKER",
        "prefix_metadata": "PREFIX_PRESENT",
        "prefix_parents": "ANCESTOR",
        "prefixes": "PREFIX_PRESENT",
        "uids_adv12": "UID_LIVE",
        "uids_role": "UID_LIVE",
    }
)
_PRECONDITION_PROGRAM_WORDS: Final = frozenset(
    {"ARGUMENTS", "TIMER", "SIZE", "FD_RETIREMENT", "REFUSED"}
)
_PRECONDITION_CENSUS_SOURCE: Final = r'''
class CensusExpired(Exception):
    """The two-second bound of the census program passed (word TIMER)."""


class CensusUnretired(Exception):
    """A census descriptor was not proven closed (word FD_RETIREMENT). It is no OSError or
    ValueError, so no errno-folding handler can turn it into an observation word."""


def _precondition_census(purpose, target="test"):
    """Read-only public metadata of closed literal paths and of this process (AGENTS lesson 75).

    lstat, listxattr NAMES of /data and directory names only; the only bytes read are fixed
    /proc records. Every failure is a closed word (ABSENT only for FileNotFoundError), never
    absence. A close failure anywhere is recorded in retired, keeps its original error as the
    cause and ends the census as CensusUnretired after every other known descriptor is closed.
    """
    import errno
    import os
    import re
    import select
    import stat
    import time

    role_fields = ("adv12_mounts", "adv12_production", "caps_drop", "caps_required", "container",
                   "credentials", "data_acl", "data_search_capped", "groups", "prefix_metadata",
                   "prefix_parents", "prefixes", "uids_adv12", "uids_role")
    fields = {"role": (*role_fields, "markers"), "control": role_fields}
    targets = {"test": "trader-test", "test2": "trader-test2", "test3": "trader-test3"}
    if purpose not in fields or target not in targets:
        raise ValueError("ARGUMENTS")
    expected_hostname = targets[target]
    # Every component _role_parent walks, in walk order; then the closed role paths.
    walk = ("/", "/usr", "/usr/local", "/usr/local/lib", "/opt", "/run")
    role_runs = "/scratch/linux-gate-installed-role"
    paths = (*walk, "/data", "/scratch", role_runs) if purpose == "role" else (*walk, "/data")
    prefixes = ("/usr/local/lib/trader-vps", "/opt/wheels", "/opt/bootstrap",
                "/opt/sbox-bootstrap", "/run/sbox-local", "/run/trader-image-control")
    metadata_prefix = "/run/trader-sbox-channel"
    production = ("/data/sb", "/data/si", "/data/si-out")
    role_uids = frozenset({1010})
    adv12_uids = frozenset({1010, 1011, 1012, 1013, 1201, 1202, 1203, 1204, 1205, 1206, 1210,
                            1221, 1222, 1223, 1224, 1225, 1226})
    required_bits = (0, 5)  # CAP_CHOWN, CAP_KILL: the fchown and kill sites of the control
    drop_bits = (6, 7, 8)  # CAP_SETGID, CAP_SETUID, CAP_SETPCAP: the uid and bounding drops
    nonce = re.compile("[A-Za-z0-9][A-Za-z0-9._-]{0,63}--role-[0-9a-f]{32}")
    escapes = {b"040": b" ", b"011": b"\t", b"012": b"\n", b"134": b"\\"}
    directory_flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
    owned = []
    retired = []
    rows = {}

    def active():
        if select.select([timer], [], [], 0)[0]:
            raise CensusExpired()

    def word(error):
        if isinstance(error, FileNotFoundError):
            return "ABSENT"
        if isinstance(error, OSError):
            return errno.errorcode.get(error.errno or 0, "UNKNOWN")
        return "REFUSED"

    def close_owned(fd):
        # Removed BEFORE the close: a failed close leaves an ambiguous number that is never
        # closed again. The failure is retired, never folded into an errno word.
        owned.remove(fd)
        try:
            os.close(fd)
        except OSError as error:
            retired.append(error)
            raise CensusUnretired("FD_RETIREMENT") from error

    def lstat(name, parent=None):
        try:
            info = os.stat(name, dir_fd=parent, follow_symlinks=False)
        except (OSError, ValueError) as error:
            return word(error)
        mode = info.st_mode
        kind = ("d" if stat.S_ISDIR(mode) else "l" if stat.S_ISLNK(mode)
                else "f" if stat.S_ISREG(mode) else "o")
        return [kind, info.st_uid, info.st_gid, stat.S_IMODE(mode)]

    def safe(row, private=False):
        # _role_parent and _RootRoleScope.check_directory: a root:root directory without
        # group/other write, and exactly 0700 where the fence requires a private one.
        return (type(row) is list and row[0] == "d" and row[1:3] == [0, 0]
                and not row[3] & 0o022 and (not private or row[3] == 0o700))

    def unsafe(row):
        # A measured unsafe row or a missing walked component; any other word stays itself.
        return "UNSAFE" if type(row) is list or row == "ABSENT" else row

    def present(row):
        return "PRESENT" if type(row) is list else row

    def combined(values):
        for value in values:
            if value not in ("ABSENT", "PRESENT"):
                return value  # The first unmeasured word wins; it is never absence.
        return "PRESENT" if "PRESENT" in values else "ABSENT"

    def sampled(path):
        # Root Q4: a closed absolute literal is sampled only below measured ancestors. Every
        # proper ancestor but the parent is a root:root directory without group/other write and
        # the parent is a measured directory, so no lstat resolves through an unmeasured or
        # replaceable link. Otherwise UNSAMPLED: unmeasured, never absence.
        if path == "/":
            return lstat(path)
        parts = path.split("/")[1:]
        chain = ["/" + "/".join(parts[:index]) for index in range(len(parts))]
        if not all(safe(rows.get(ancestor)) for ancestor in chain[:-1]):
            return "UNSAMPLED"
        parent = rows.get(chain[-1])
        if type(parent) is not list or parent[0] != "d":
            return "UNSAMPLED"
        return lstat(path)

    def proc(path, limit):
        # Only the fixed /proc records named below; never a file under /data or /scratch. The
        # descriptor is closed on every path, a reader failure included.
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
        owned.append(fd)
        try:
            data = bytearray()
            while chunk := os.read(fd, min(65536, limit + 1 - len(data))):
                active()
                data.extend(chunk)
                if len(data) > limit:
                    raise ValueError("SIZE")
        finally:
            close_owned(fd)
        return bytes(data)

    def scan(counts):
        # Each nonce-named entry must be a root:root 0700 directory; its fence marker is
        # measured by lstat only. Unsafe or unreadable state is never absence. A nonce without
        # a marker is a recorded residue, never a refusal (Root Q4).
        try:
            base = os.open(role_runs, directory_flags)
        except FileNotFoundError:
            return None  # Removed meanwhile: genuine absence under measured ancestors.
        owned.append(base)
        try:
            problem = None
            for name in sorted(os.listdir(base)):
                active()
                if not nonce.fullmatch(name):
                    counts["foreign"] += 1
                    continue
                counts["nonces"] += 1
                row = lstat(name, base)
                if row == "ABSENT":
                    continue  # Removed meanwhile; never inferred.
                if not safe(row, private=True):
                    problem = problem or unsafe(row)
                    continue
                try:
                    child = os.open(name, directory_flags, dir_fd=base)
                except FileNotFoundError:
                    continue
                owned.append(child)
                try:
                    fence = lstat("uncertainty.json", child)
                finally:
                    close_owned(child)
                if type(fence) is list:
                    counts["marked"] += 1
                elif fence == "ABSENT":
                    counts["residue"] += 1
                else:
                    problem = problem or fence
            return problem
        finally:
            close_owned(base)

    timer = os.timerfd_create(time.CLOCK_MONOTONIC, flags=os.TFD_CLOEXEC | os.TFD_NONBLOCK)
    owned.append(timer)
    try:
        os.timerfd_settime_ns(timer, initial=2000000000, interval=0)
        words = {}
        raw = {}
        uid, gid = os.getresuid(), os.getresgid()
        groups = sorted(set(os.getgroups()))
        raw["credentials"] = {"uid": list(uid), "gid": list(gid), "groups": groups[:32],
                              "group_count": len(groups)}
        words["credentials"] = "ROOT" if uid == (0, 0, 0) and gid == (0, 0, 0) else "NOT_ROOT"
        words["groups"] = "ROOT_ONLY" if set(groups) <= {0} else "OTHER"
        node = os.uname()
        container = {"nodename": node.nodename[:64], "machine": node.machine[:32]}
        try:
            boot = proc("/proc/sys/kernel/random/boot_id", 128).decode("ascii").strip()
            container["boot_id"] = boot if re.fullmatch("[0-9a-f-]{36}", boot) else "REFUSED"
        except (OSError, ValueError) as error:
            container["boot_id"] = word(error)
        try:
            container["namespaces"] = _native_namespace_view()
        except ValueError as error:
            if error.args == ("NATIVE_NAMESPACE_FD_RETIREMENT_UNCONFIRMED",):
                # The shared observer could not prove its own descriptors closed: never REFUSED.
                retired.append(error)
                raise CensusUnretired("FD_RETIREMENT") from error
            container["namespaces"] = word(error)
        except OSError as error:
            container["namespaces"] = word(error)
        raw["container"] = container
        if type(container["namespaces"]) is not dict:
            words["container"] = container["namespaces"]
        elif len(container["boot_id"]) != 36:
            words["container"] = container["boot_id"]
        elif (container["nodename"], container["machine"]) == (expected_hostname, "aarch64"):
            words["container"] = "TRADER_TEST"
        else:
            words["container"] = "OTHER"
        for path in paths:
            active()
            rows[path] = sampled(path)
        if type(rows["/data"]) is list:
            try:
                names = set(os.listxattr("/data", follow_symlinks=False))
            except OSError as error:
                acl = "UNSUPPORTED" if error.errno == errno.EOPNOTSUPP else word(error)
            else:
                found = names & {"system.posix_acl_access", "system.posix_acl_default"}
                acl = "PRESENT" if found else "ABSENT"
            rows["/data"].append(acl)
        raw["paths"] = rows
        if purpose == "role":
            # The _root_role_uncertain view of every nonce, not only the lock holder.
            counts = {"nonces": 0, "marked": 0, "residue": 0, "foreign": 0}
            problem = None
            for path in ("/", "/scratch"):
                if not safe(rows[path]):
                    problem = problem or unsafe(rows[path])
            if problem is None and rows[role_runs] != "ABSENT":
                if not safe(rows[role_runs], private=True):
                    problem = unsafe(rows[role_runs])
                else:
                    try:
                        problem = scan(counts)
                    except (OSError, ValueError) as error:
                        problem = word(error)
            raw["role_runs"] = counts
            words["markers"] = problem or ("PRESENT" if counts["marked"] else "ABSENT")
        words["prefix_parents"] = "ROOT_SAFE"
        for path in walk:
            if not safe(rows[path]):
                words["prefix_parents"] = unsafe(rows[path])  # The first non-safe decides.
                break
        data = rows["/data"]
        if type(data) is not list:
            words["data_acl"] = "NO_PATH" if data == "ABSENT" else data
            words["data_search_capped"] = data
        else:
            words["data_acl"] = data[4]
            if data[0] != "d":
                words["data_search_capped"] = "NOT_DIR"
            elif data[4] == "PRESENT":
                words["data_search_capped"] = "ACL_UNMODELED"
            elif data[4] not in ("ABSENT", "UNSUPPORTED"):
                words["data_search_capped"] = data[4]
            else:
                # The kernel DAC order without DAC capabilities: owner, group, other.
                if data[1] == os.geteuid():
                    bit = 0o100
                elif data[2] == os.getegid() or data[2] in groups:
                    bit = 0o010
                else:
                    bit = 0o001
                words["data_search_capped"] = "GRANTED" if data[3] & bit else "DENIED"
        found = {path: present(sampled(path)) for path in (*prefixes, metadata_prefix)}
        raw["prefixes"] = found
        words["prefixes"] = combined([found[path] for path in prefixes])
        words["prefix_metadata"] = combined([found[metadata_prefix]])
        try:
            caps = {}
            status = proc("/proc/self/status", 65536).decode("ascii")
            for line in status.splitlines():
                key, _, value = line.partition(":")
                if key in ("CapInh", "CapPrm", "CapEff", "CapBnd", "CapAmb", "NoNewPrivs"):
                    if key in caps:
                        raise ValueError("REFUSED")
                    caps[key] = int(value.strip(), 16)
            if len(caps) != 6:
                raise ValueError("REFUSED")
        except (OSError, ValueError) as error:
            raw["caps"] = words["caps_required"] = words["caps_drop"] = word(error)
        else:
            raw["caps"] = caps
            held = caps["CapEff"]
            words["caps_required"] = (
                "PRESENT" if all(held >> bit & 1 for bit in required_bits) else "ABSENT")
            words["caps_drop"] = (
                "PRESENT" if all(held >> bit & 1 for bit in drop_bits) else "ABSENT")
        live = set()
        try:
            for name in os.listdir("/proc"):
                active()
                if not name.isdecimal():
                    continue
                try:
                    record = proc("/proc/" + name + "/status", 65536)
                except FileNotFoundError:
                    continue  # The _role_uid_preabsence rule: ONLY an exited process.
                lines = [line.split()[1:] for line in record.decode("ascii").splitlines()
                         if line.startswith("Uid:")]
                if (len(lines) != 1 or len(lines[0]) != 4
                        or not all(part.isdecimal() for part in lines[0])):
                    raise ValueError("REFUSED")
                live |= {int(part) for part in lines[0]} & adv12_uids
        except (OSError, ValueError) as error:
            raw["uids"] = words["uids_role"] = words["uids_adv12"] = word(error)
        else:
            raw["uids"] = sorted(live)
            words["uids_role"] = "PRESENT" if live & role_uids else "ABSENT"
            words["uids_adv12"] = "PRESENT" if live & adv12_uids else "ABSENT"
        values = [present(sampled(path)) for path in production]
        words["adv12_production"] = combined(values)
        try:
            table = proc("/proc/self/mountinfo", 1048576)
            mounted = set()
            for line in table.split(b"\n"):
                if not line:
                    continue
                parts = line.split(b" ")
                if len(parts) < 10 or b"-" not in parts[6:]:
                    raise ValueError("REFUSED")
                # The supervisor _proc_mount_path decoding: four escapes, else REFUSED.
                pieces = parts[4].split(b"\\")
                point = pieces[0]
                for piece in pieces[1:]:
                    if piece[:3] not in escapes:
                        raise ValueError("REFUSED")
                    point += escapes[piece[:3]] + piece[3:]
                if point in (b"/data/sb", b"/data/si", b"/data/si-out"):
                    mounted.add(point.decode("ascii"))
        except (OSError, ValueError) as error:
            words["adv12_mounts"] = word(error)
            raw["adv12"] = {"production": values, "mounted": word(error)}
        else:
            words["adv12_mounts"] = "PRESENT" if mounted else "ABSENT"
            raw["adv12"] = {"production": values, "mounted": sorted(mounted)}
        active()
        return {"format": "linux-gate.precondition-census.v1", "purpose": purpose,
                "words": {name: words[name] for name in fields[purpose]}, "raw": raw}
    finally:
        # Every other known descriptor is closed (each removed before its close, so none is
        # ever closed twice); any retired failure wins over every other outcome.
        for fd in reversed(list(owned)):
            owned.remove(fd)
            try:
                os.close(fd)
            except OSError as error:
                retired.append(error)
        if retired:
            raise CensusUnretired("FD_RETIREMENT") from retired[0]
'''
# The in-memory text that is sent (S2) and executed (S3): one program_sha256, never a file read.
_PRECONDITION_CENSUS_TEXT: Final = _ROOT_NATIVE_NAMESPACE_SOURCE + _PRECONDITION_CENSUS_SOURCE
_PRECONDITION_CENSUS_PROGRAM: Final = (
    _PRECONDITION_CENSUS_TEXT
    + r"""
import json, sys
arguments = sys.argv[1:]
if (len(arguments) != 2 or arguments[0] != "role"
        or arguments[1] not in ("test", "test2", "test3")):
    raise SystemExit("LINUX_GATE_CENSUS_REFUSED:ARGUMENTS")
try:
    census = _precondition_census(arguments[0], arguments[1])
except CensusUnretired:
    raise SystemExit("LINUX_GATE_CENSUS_REFUSED:FD_RETIREMENT") from None
except CensusExpired:
    raise SystemExit("LINUX_GATE_CENSUS_REFUSED:TIMER") from None
except (OSError, ValueError, LookupError, TypeError, AttributeError):
    raise SystemExit("LINUX_GATE_CENSUS_REFUSED:REFUSED") from None
encoded = json.dumps(census, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
if len(encoded) > 4096:
    raise SystemExit("LINUX_GATE_CENSUS_REFUSED:SIZE")
print("LINUX-GATE-CENSUS " + encoded, flush=True)
"""
)
PRECONDITION_CENSUS_SHA256: Final = hashlib.sha256(
    _PRECONDITION_CENSUS_TEXT.encode("utf-8")
).hexdigest()


class PreconditionRefusedError(InfraError):
    """A closed census refusal BEFORE the installed-role effect (S2: mkrun, S3: the fence)."""

    def __init__(self, words: tuple[str, ...], where: str = "") -> None:
        self.words = words
        super().__init__(f"precondition census refused {where}: {', '.join(words)}")


def target_census_command(purpose: str, *, target: str = ROUTER_DEFAULT_TARGET) -> str:
    """The fixed system Python runs the closed read-only census; only the role purpose is sent
    (control runs in-process, S3; the ordinary run purpose is not part of this lease). The
    closed selector binds the native expected hostname to this one selected test container."""
    if purpose != "role":
        raise UsageError("invalid precondition census purpose")
    return shlex.join(
        (
            "exec",
            ROUTER_PYTHON,
            "-I",
            "-S",
            "-B",
            "-c",
            _PRECONDITION_CENSUS_PROGRAM,
            purpose,
            validate_target(target),
        )
    )


def _precondition_census_document(purpose: str, raw: bytes) -> dict[str, Any]:
    if not 0 < len(raw) <= PRECONDITION_CENSUS_LIMIT:
        raise ValueError("size")
    census = json.loads(raw, object_pairs_hook=_strict_json_pairs)
    if (
        type(census) is not dict
        or set(census) != {"format", "purpose", "words", "raw"}
        or census["format"] != PRECONDITION_CENSUS_FORMAT
        or census["purpose"] != purpose
        or type(census["words"]) is not dict
        or set(census["words"]) != PRECONDITION_FIELDS[purpose]
        or any(
            type(value) is not str or re.fullmatch(r"[A-Z0-9_]{1,32}", value) is None
            for value in census["words"].values()
        )
        or type(census["raw"]) is not dict
        or raw != _role_canonical(census)
    ):
        raise ValueError("grammar")
    return census


def precondition_census_problems(purpose: str, raw: bytes) -> dict[str, Any]:
    """The closed DATA grammar of one census; any deviation is the word OUTPUT."""
    try:
        return _precondition_census_document(purpose, raw)
    except (ValueError, KeyError, RecursionError) as error:
        raise PreconditionRefusedError(("OUTPUT",), purpose) from error


def target_census_answer(purpose: str, code: int, output: str) -> tuple[bytes, dict[str, Any]]:
    """The one census line among ssh notices; a router refusal is one closed program word."""
    refused = re.findall(r"LINUX_GATE_CENSUS_REFUSED:([A-Z_]+)", output)
    if refused:
        known = len(refused) == 1 and refused[0] in _PRECONDITION_PROGRAM_WORDS
        raise PreconditionRefusedError((refused[0] if known else "OUTPUT",), purpose)
    lines = [line for line in output.splitlines() if line.startswith(PRECONDITION_MARKER)]
    if code != 0 or len(lines) != 1:
        raise PreconditionRefusedError(("OUTPUT",), purpose)
    raw = lines[0].removeprefix(PRECONDITION_MARKER).rstrip("\r").encode("ascii", "replace")
    return raw, precondition_census_problems(purpose, raw)


def precondition_refusals(
    declared: Mapping[str, frozenset[str]], words: Mapping[str, Any]
) -> list[str]:
    """Each declared field must hold a MEASURED word in its accepted set; nothing else passes."""
    refusals: list[str] = []
    for name in sorted(declared):
        value = words.get(name)
        if type(value) is not str or value not in PRECONDITION_WORDS[name]:
            refusals.append(f"UNMEASURED:{name}")  # EACCES/ESRCH/REFUSED/UNSAMPLED/missing
        elif value not in declared[name]:
            refusals.append(f"{_PRECONDITION_REFUSAL[name]}:{name}")
    return refusals


def _precondition_combined(values: Sequence[str]) -> str:
    """The census program's combined rule: the first unmeasured word wins, never absence."""
    for value in values:
        if value not in {"ABSENT", "PRESENT"}:
            return value
    return "PRESENT" if "PRESENT" in values else "ABSENT"


def _precondition_table(table: object) -> dict[str, dict[str, frozenset[str]]]:
    """The closed declaration grammar shared by the packed (S2) and the loaded (S3) table."""
    if not isinstance(table, Mapping) or set(table) != _ROOT_ROLE_CASES:
        raise ValueError("declaration cases")
    result: dict[str, dict[str, frozenset[str]]] = {}
    for case, rows in table.items():
        if type(rows) is not tuple:
            raise ValueError("declaration rows")
        parsed: dict[str, frozenset[str]] = {}
        for row in rows:
            if (
                type(row) is not tuple
                or len(row) != 2  # noqa: PLR2004 - (field, accepted words)
                or type(row[0]) is not str
                or type(row[1]) is not tuple
                or row[0] in parsed
                or row[0] not in _PRECONDITION_ROLE_FIELDS
                or not row[1]
                or any(type(value) is not str for value in row[1])
                or not set(row[1]) <= PRECONDITION_WORDS[row[0]]
            ):
                raise ValueError("declaration row")
            parsed[row[0]] = frozenset(row[1])
        result[case] = parsed
    return result


def _precondition_declaration_sha256(table: Mapping[str, Mapping[str, frozenset[str]]]) -> str:
    """One digest of the WHOLE closed table (all cases), equal for the S2 and S3 readings."""
    return hashlib.sha256(
        _role_canonical(
            {
                case: {name: sorted(words) for name, words in rows.items()}
                for case, rows in table.items()
            }
        )
    ).hexdigest()


def _precondition_declaration(source: bytes) -> dict[str, dict[str, frozenset[str]]]:
    """ROLE_PRECONDITIONS read from the EXACT packed control bytes by AST literals only; the
    control module is never executed on the laptop."""
    nodes = [
        node
        for node in ast.parse(source).body
        if isinstance(node, ast.Assign)
        and [getattr(target, "id", None) for target in node.targets] == ["ROLE_PRECONDITIONS"]
    ]
    if len(nodes) != 1:
        raise ValueError("declaration assignment")
    call = nodes[0].value
    if (
        not isinstance(call, ast.Call)
        or ast.unparse(call.func) != "types.MappingProxyType"
        or len(call.args) != 1
        or call.keywords
        or not isinstance(call.args[0], ast.Dict)
    ):
        raise ValueError("declaration call")
    return _precondition_table(ast.literal_eval(call.args[0]))


def _precondition_declared_role(
    case: str, source: Mapping[str, bytes]
) -> tuple[dict[str, frozenset[str]], str]:
    """S2: the packed declaration of ``case`` plus the runner's own markers rule before mkrun."""
    try:
        table = _precondition_declaration(source["scripts/linux_si9_root_control.py"])
        declared = dict(table[case])
    except (SyntaxError, ValueError, TypeError, KeyError) as error:
        raise PreconditionRefusedError(("DECLARATION",), "role") from error
    declared["markers"] = frozenset({"ABSENT"})
    return declared, _precondition_declaration_sha256(table)


def _precondition_judge(
    purpose: str,
    case: str,
    declared: Mapping[str, frozenset[str]] | None,
    words: Mapping[str, Any] | None,
) -> tuple[list[str], list[str]]:
    """(refusals, recorded refusals) of the census words. Only a reviewed (purpose, case, field)
    triple of _PRECONDITION_ENFORCED refuses, and then also when it was not measured or not
    declared; every other word is recorded only (Root Q5, R2)."""
    enforced = sorted(
        name for (where, kind, name) in _PRECONDITION_ENFORCED if (where, kind) == (purpose, case)
    )
    refusals: list[str] = []
    for name in enforced:
        if declared is None or name not in declared:
            refusals.append(f"DECLARATION:{name}")
        else:
            refusals += precondition_refusals({name: declared[name]}, words or {})
    recorded = (
        []
        if declared is None or words is None
        else [
            refusal
            for refusal in precondition_refusals(declared, words)
            if refusal.partition(":")[2] not in enforced
        ]
    )
    return refusals, recorded


def _precondition_write(path: Path, record: dict[str, Any]) -> str:
    """O_EXCL canonical record (never replaced); an oversize census is dropped, never the record."""
    raw = _role_canonical(record)
    if len(raw) > PRECONDITION_RECORD_LIMIT:
        record.update(census=None, recorded_refusals=[*record["recorded_refusals"], "SIZE"])
        if record["enforced"]:
            record.update(refusals=[*record["refusals"], "SIZE"], verdict="REFUSED")
        raw = _role_canonical(record)
    _write_exclusive(path, raw + b"\n")
    return hashlib.sha256(raw + b"\n").hexdigest()


def remote_precondition_census(
    link: RouterLink,
    cwd: Path,
    *,
    case: str,
    declare: Callable[[], tuple[dict[str, frozenset[str]], str]],
    bind: Callable[[], dict[str, Any]],
    evidence: Path,
    target: str = ROUTER_DEFAULT_TARGET,
) -> tuple[dict[str, Any], str]:
    """S2: the read-only census of the installed-role purpose AFTER the unchanged check_target and
    the exact pack, BEFORE root_role_mkrun_command. The selected closed RouterTarget binds
    its literal Root endpoint on int port22 and the census expected hostname. RECORD_ONLY
    (Root R2): binding, declaration, transport, grammar,
    program and census-field failures are recorded and admitted. Only TARGET, FD_RETIREMENT
    (Root R1) and a reviewed enforced triple refuse, always after the record is written."""
    purpose = "role"
    host, port = link.target.host, link.target.port
    selected: RouterTarget | None
    try:
        selected = RouterTarget(host=host, port=port, name=target)
    except UsageError:
        selected = None
    if selected is not None and getattr(link.target, "name", None) != selected.name:
        selected = None
    command = None if selected is None else target_census_command(purpose, target=selected.name)
    record: dict[str, Any] = {
        "format": PRECONDITION_RECORD_FORMAT,
        "site": "before-mkrun",
        "purpose": purpose,
        "case": case,
        "mode": "RECORD_ONLY",
        "enforced": [],
        "binding": None,
        "target": {
            "host": host
            if type(host) is str and len(host) <= _PRECONDITION_HOST_LIMIT
            else "REFUSED",
            "port": port if type(port) is int and 0 < port <= MAX_PORT else "REFUSED",
        },
        "program_sha256": PRECONDITION_CENSUS_SHA256,
        "command_sha256": None
        if command is None
        else hashlib.sha256(command.encode("utf-8")).hexdigest(),
        "declaration_sha256": None,
        "declared": None,
        "census_sha256": None,
        "census": None,
        "refusals": [],
        "recorded_refusals": [],
        "verdict": "ADMITTED",
    }
    refusals: list[str] = []
    recorded: list[str] = []
    declared: dict[str, frozenset[str]] | None = None
    words: dict[str, Any] | None = None
    try:
        record["binding"] = dict(bind())
    except (OSError, ValueError, KeyError, TypeError, InfraError):
        recorded.append("BINDING")
    try:
        declared, record["declaration_sha256"] = declare()
        record["declared"] = {name: sorted(value) for name, value in sorted(declared.items())}
    except PreconditionRefusedError:
        recorded.append("DECLARATION")
    if command is None:
        refusals.append("TARGET")  # Never send a mismatched/unknown/production endpoint.
    else:
        try:
            try:
                code, output = link.remote(command, cwd=cwd)
            except (InfraError, OSError) as error:
                raise PreconditionRefusedError(("TRANSPORT",), purpose) from error
            raw, census = target_census_answer(purpose, code, output)
            record.update(census_sha256=hashlib.sha256(raw).hexdigest(), census=census)
            words = census["words"]
        except PreconditionRefusedError as refused:
            # Root R1: an unproven descriptor retirement is never a recorded-only word.
            (refusals if refused.words == ("FD_RETIREMENT",) else recorded).extend(refused.words)
    enforced, field_refusals = _precondition_judge(purpose, case, declared, words)
    record["enforced"] = sorted(
        name for (where, kind, name) in _PRECONDITION_ENFORCED if (where, kind) == (purpose, case)
    )
    record["mode"] = "ENFORCING" if record["enforced"] else "RECORD_ONLY"
    refusals += enforced
    recorded += field_refusals
    record.update(
        refusals=refusals, recorded_refusals=recorded, verdict="REFUSED" if refusals else "ADMITTED"
    )
    digest = _precondition_write(evidence, record)
    if record["refusals"]:
        raise PreconditionRefusedError(
            tuple(record["refusals"]), f"before the installed-role mkrun ({shown(evidence)})"
        )
    return record, digest


def _precondition_binding_role(
    run: str, case: str, inputs: Mapping[str, Any], source: Mapping[str, bytes]
) -> dict[str, Any]:
    """The exact courier source the router will run (pack inputs), bound to the run nonce."""
    head = inputs["head"]
    if type(head) is not str or re.fullmatch(r"[0-9a-f]{40}", head) is None:
        raise ValueError("binding head")
    return {
        "run": run,
        "case": case,
        "head": head,
        "tree": _role_git_bytes("rev-parse", head + "^{tree}").decode("ascii").strip(),
        "source_pack_sha256": inputs["source_pack_sha256"],
        "binding_sha256": inputs["binding_sha256"],
        "linux_gate_sha256": hashlib.sha256(source["scripts/linux_gate.py"]).hexdigest(),
        "control_sha256": hashlib.sha256(source["scripts/linux_si9_root_control.py"]).hexdigest(),
    }


def _root_role_prefix_parents_word(module: _InstalledRoleControl) -> str:
    """prefix_parents by the control's own _role_parent/_role_close. An unproven descriptor
    retirement is not an observation: it refuses (Root R1)."""
    try:
        for raw in ("/usr/local/lib", "/opt", "/run"):
            module._role_close((module._role_parent(Path(raw)),))  # noqa: SLF001 - own reader
    except FileNotFoundError:
        return "UNSAFE"  # a missing walked component fails _role_parent
    except OSError as error:
        return errno.errorcode.get(error.errno or 0, "UNKNOWN")  # ELOOP, ...
    except module.ControlError as error:
        if error.args == ("SBOX_ROLE_FD_RETIREMENT_UNCONFIRMED",):
            raise PreconditionRefusedError(
                ("FD_RETIREMENT",), "control before the fence"
            ) from error
        # The reader's own kind/owner/mode/identity require; any other word stays unmeasured.
        return "UNSAFE" if error.args == ("SI9_ROOT_CONTROL_REFUSED",) else "REFUSED"
    return "ROOT_SAFE"


def _root_role_native_words(
    module: _InstalledRoleControl, declared: frozenset[str]
) -> dict[str, Any]:
    """The control module's OWN read-only readers of the DECLARED native fields only, called
    before the fence exactly as run_installed_role calls them after it (their post-fence calls
    stay). Only a declared field can refuse, so the reader of an undeclared field is never
    called and its word is UNSAMPLED (unmeasured, never ABSENT): an undeclared reader failure,
    such as a pathlib close failure raised as an OSError, cannot become a recorded word while
    the fence runs."""
    words: dict[str, Any] = dict.fromkeys(sorted(_PRECONDITION_NATIVE_FIELDS), "UNSAMPLED")
    if "prefix_parents" in declared:
        words["prefix_parents"] = _root_role_prefix_parents_word(module)
    for name, uids in (
        ("uids_role", frozenset({module.ROLE_UID})),
        ("uids_adv12", module.ADV12_UIDS),
    ):
        if name not in declared:
            continue
        try:
            module._role_uid_preabsence(uids)  # noqa: SLF001 - the control's own reader
        except module.ControlError:
            words[name] = "LIVE_OR_MALFORMED"  # refuses as UID_LIVE, the retire word
        except OSError as error:
            words[name] = errno.errorcode.get(error.errno or 0, "UNKNOWN")  # ESRCH: transient
        except ValueError:
            words[name] = "REFUSED"
        else:
            words[name] = "ABSENT"
    if "adv12_production" in declared:
        production = list(module._adv12_production_words())  # noqa: SLF001 - control's reader
        words["adv12_production"] = _precondition_combined(production)
        words["adv12_production_paths"] = production
    return words


def _precondition_census_program() -> tuple[
    Callable[[str, str], dict[str, Any]], type[BaseException], type[BaseException]
]:
    """The fixed census literal compiled in THIS process: the exact text S2 sends (one
    program_sha256), never a file read. Returns the census, CensusExpired, CensusUnretired."""
    scope: dict[str, Any] = {}
    exec(compile(_PRECONDITION_CENSUS_TEXT, "<linux-gate.precondition-census.v1>", "exec"), scope)  # noqa: S102 -- Original fixed parser/loader boundary.
    return scope["_precondition_census"], scope["CensusExpired"], scope["CensusUnretired"]


def _root_role_control_census(
    case: str,
    declared: Mapping[str, frozenset[str]],
    record: dict[str, Any],
    *,
    target: str = ROUTER_DEFAULT_TARGET,
) -> tuple[list[str], list[str]]:
    """S3 census-program words of THIS process: recorded only unless a reviewed triple is
    enforced; only an unproven descriptor retirement refuses (Root R1)."""
    census_function, expired, unretired = _precondition_census_program()
    recorded: list[str] = []
    words: dict[str, Any] | None = None
    try:
        census = census_function("control", target)
    except unretired as error:
        raise PreconditionRefusedError(("FD_RETIREMENT",), "control before the fence") from error
    except expired:
        recorded.append("TIMER")
    except (OSError, ValueError, LookupError, TypeError, AttributeError):
        recorded.append("REFUSED")
    else:
        raw = _role_canonical(census)
        try:
            census = precondition_census_problems("control", raw)
        except PreconditionRefusedError as refused:
            recorded += list(refused.words)  # OUTPUT (SIZE included): recorded, never judged
        else:
            record.update(census_sha256=hashlib.sha256(raw).hexdigest(), census=census)
            words = census["words"]
    rest = {
        name: value for name, value in declared.items() if name not in _PRECONDITION_NATIVE_FIELDS
    }
    enforced, field_refusals = _precondition_judge("control", case, rest, words)
    return enforced, recorded + field_refusals


def _precondition_source_sha256(path: Path) -> str:
    """sha256 of one S3 binding source through ONE owned descriptor. An open or read failure
    stays its OSError, the record-only word BINDING (Root R2). A failed os.close is an unproven
    descriptor retirement (Root R1): the descriptor number is never closed again and the
    PreconditionRefusedError FD_RETIREMENT (an InfraError, no OSError) refuses before the fence
    with the close error as its cause; a read error that came first stays that one's context."""
    fd = os.open(path, os.O_RDONLY | getattr(os, "O_CLOEXEC", 0))
    digest = hashlib.sha256()
    try:
        while chunk := os.read(fd, 1 << 16):
            digest.update(chunk)
    finally:
        try:
            os.close(fd)
        except OSError as error:
            raise PreconditionRefusedError(
                ("FD_RETIREMENT",), "control before the fence"
            ) from error
    return digest.hexdigest()


def _root_role_precondition_census(
    run: str,
    case: str,
    module: _InstalledRoleControl,
    *,
    target: str = ROUTER_DEFAULT_TARGET,
) -> dict[str, Any]:
    """S3: governed census of THIS control process after RouterLock and BEFORE _RootRoleFence
    (lesson 75; Root Q1): a refusal leaves no marker, no prefix and no child, and the lock is
    released by the unchanged finally. Mandatory from the start: the declaration, the module's
    own readers of the declared native fields and FD retirement; every census-program word is
    recorded only (Root R2). The record line is printed before any refusal is raised."""
    where = "control before the fence"
    record: dict[str, Any] = {
        "format": PRECONDITION_RECORD_FORMAT,
        "site": "control-before-fence",
        "purpose": "control",
        "mode": "RECORD_ONLY",
        "enforced": sorted(
            name for (purpose, kind, name) in _PRECONDITION_ENFORCED
            if (purpose, kind) == ("control", case)
        ),
        "run": run,
        "case": case,
        "program_sha256": PRECONDITION_CENSUS_SHA256,
        "linux_gate_sha256": None,
        "control_sha256": None,
        "declaration_sha256": None,
        "declared": None,
        "native": None,
        "census_sha256": None,
        "census": None,
        "refusals": [],
        "recorded_refusals": [],
        "verdict": "ADMITTED",
    }  # fmt: skip
    record["mode"] = "ENFORCING" if record["enforced"] else "RECORD_ONLY"
    refusals: list[str] = []
    recorded: list[str] = []
    failure: BaseException | None = None
    try:
        try:
            record["linux_gate_sha256"] = _precondition_source_sha256(
                ROOT / "scripts/linux_gate.py"
            )
            record["control_sha256"] = _precondition_source_sha256(
                ROOT / "scripts/linux_si9_root_control.py"
            )
        except OSError:
            # Root R2: an optional binding, never a new gate. An unproven close is no OSError:
            # its FD_RETIREMENT reaches the hard refusal below (Root R1).
            recorded.append("BINDING")
        try:
            table = _precondition_table(module.ROLE_PRECONDITIONS)
            declared = table[case]
        except (AttributeError, TypeError, ValueError, KeyError) as error:
            raise PreconditionRefusedError(("DECLARATION",), where) from error
        record["declaration_sha256"] = _precondition_declaration_sha256(table)
        record["declared"] = {name: sorted(words) for name, words in sorted(declared.items())}
        record["native"] = native = _root_role_native_words(module, frozenset(declared))
        refusals += precondition_refusals(
            {
                name: value
                for name, value in declared.items()
                if name in _PRECONDITION_NATIVE_FIELDS
            },
            native,
        )
        enforced, field_refusals = _root_role_control_census(case, declared, record, target=target)
        refusals += enforced
        recorded += field_refusals
    except PreconditionRefusedError as refused:
        refusals += list(refused.words)
        failure = refused
    except Exception as error:  # noqa: BLE001 - any other failure before the fence refuses, recorded
        refusals.append("REFUSED")
        failure = error
    record.update(
        refusals=refusals, recorded_refusals=recorded, verdict="REFUSED" if refusals else "ADMITTED"
    )
    line = _role_canonical(record)
    if len(line) > PRECONDITION_RECORD_LIMIT:
        record.update(census=None, recorded_refusals=[*recorded, "SIZE"])
        line = _role_canonical(record)
    print(PRECONDITION_RECORD_LINE + line.decode("ascii"), flush=True)  # -> laptop root-role.log
    if refusals:
        raise PreconditionRefusedError(tuple(refusals), where) from failure
    return record


def _precondition_read(path: Path) -> dict[str, Any] | None:
    """One canonical precondition record (file or log line payload), or None; never raises."""
    try:
        data = path.read_bytes().rstrip(b"\n")
        record = json.loads(data, object_pairs_hook=_strict_json_pairs)
    except (OSError, ValueError, RecursionError):
        return None
    return record if type(record) is dict and data == _role_canonical(record) else None


def _precondition_summary(run_dir: Path) -> dict[str, Any] | None:
    """{file, sha256, mode, verdict, refusals, recorded_refusals} of the written S2 record, or
    None when no record was written; never raises."""
    path = run_dir / PRECONDITION_EVIDENCE
    if not path.is_file():
        return None
    record = _precondition_read(path)
    try:
        digest: str | None = hashlib.sha256(path.read_bytes()).hexdigest()
    except OSError:
        digest = None
    if record is None:
        return {"file": PRECONDITION_EVIDENCE, "sha256": digest, "verdict": "UNREADABLE"}
    return {
        "file": PRECONDITION_EVIDENCE,
        "sha256": digest,
        "mode": record.get("mode"),
        "verdict": record.get("verdict"),
        "refusals": record.get("refusals"),
        "recorded_refusals": record.get("recorded_refusals"),
    }


def _precondition_control_line(run_dir: Path) -> tuple[dict[str, Any], str] | None:
    """The single S3 record line of root-role.log and its payload sha256, or None; never raises."""
    try:
        log = (run_dir / "root-role.log").read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    lines = [
        line.removeprefix(PRECONDITION_RECORD_LINE).rstrip("\r")
        for line in log.splitlines()
        if line.startswith(PRECONDITION_RECORD_LINE)
    ]
    if len(lines) != 1:
        return None
    try:
        payload = lines[0].encode("ascii")
        record = json.loads(payload, object_pairs_hook=_strict_json_pairs)
    except (ValueError, RecursionError):  # UnicodeError is a ValueError
        return None
    if type(record) is not dict or payload != _role_canonical(record):
        return None
    return record, hashlib.sha256(payload).hexdigest()


def _precondition_infra(run_dir: Path, error: BaseException) -> dict[str, Any]:
    """INFRA summary additions, only when a census record exists (or refused); never raises."""
    added: dict[str, Any] = {}
    before = _precondition_summary(run_dir)
    if before is not None:
        added["precondition_census_before_mkrun"] = before
    logged = _precondition_control_line(run_dir)
    if isinstance(error, PreconditionRefusedError):
        added["precondition_refusals"] = list(error.words)
    elif logged is not None:
        refusals = logged[0].get("refusals")
        added["precondition_refusals"] = refusals if type(refusals) is list else None
    if logged is not None:
        added["precondition_control_sha256"] = logged[1]
    return added


def _precondition_comparison(
    run_dir: Path, run: str, case: str, result: Mapping[str, Any]
) -> dict[str, Any]:
    """S2/S3 DATA comparison for Root review only (Root R2, Q5): never a finding or verdict and
    never a promotion. Any missing, recorded, refused or unequal piece is UNQUALIFIED with its
    closed reasons; CONSISTENT_FOR_ROOT_REVIEW is no enforcement."""
    reasons: list[str] = []
    before = _precondition_read(run_dir / PRECONDITION_EVIDENCE)
    native = result.get("precondition_census")
    logged = _precondition_control_line(run_dir)
    if before is None:
        reasons.append("S2_RECORD")
    if type(native) is not dict or logged is None or logged[0] != native:
        reasons.append("S3_RECORD")
    if before is not None and type(native) is dict and not reasons:
        try:
            binding = before["binding"]
            censuses = (before["census"], native["census"])
            checks = {
                "S2_RECORDED": before["verdict"] == "ADMITTED"
                and before["recorded_refusals"] == [],
                "S3_RECORDED": native["verdict"] == "ADMITTED"
                and native["refusals"] == []
                and native["recorded_refusals"] == [],
                "BINDING": type(binding) is dict
                and (binding.get("run"), binding.get("case")) == (run, case)
                and (native["run"], native["case"]) == (run, case)
                and binding.get("linux_gate_sha256") == native["linux_gate_sha256"]
                and binding.get("control_sha256") == native["control_sha256"],
                "DECLARATION": before["declaration_sha256"] is not None
                and before["declaration_sha256"] == native["declaration_sha256"],
                "PROGRAM": before["program_sha256"]
                == native["program_sha256"]
                == PRECONDITION_CENSUS_SHA256,
                "CONTAINER": all(type(census) is dict for census in censuses)
                and censuses[0]["raw"]["container"] == censuses[1]["raw"]["container"],
            }
            reasons += [name for name, held in checks.items() if not held]
        except (KeyError, TypeError, AttributeError):
            reasons.append("GRAMMAR")
    return {
        "state": "UNQUALIFIED" if reasons else "CONSISTENT_FOR_ROOT_REVIEW",
        "reasons": reasons,
    }


def _role_courier_inputs(
    staging: Path, pack: Path, job: RouterJob, sealed: _PublicSource, captured: Mapping[str, bytes]
) -> dict[str, Any]:
    """The closed case's courier binding: the public release courier or the installed role's."""
    if job.root_control in _PUBLIC_NATIVE_CASES:
        return _release_prepare_courier(staging, pack, sealed, captured, case=job.root_control)
    if job.root_control == "p6-native-engine-prerequisite":
        return _p6_engine_courier(staging, pack, _root_role_cache())
    if job.root_control == "p6-native-image-build":
        return _p6_image_courier(staging, pack, _root_role_cache(), sealed, dict(captured))
    return (
        _role_prepare_courier(staging, pack, _root_role_cache(), capabilities=True)
        if job.root_control == "p6-native-capabilities"
        else _role_prepare_courier(staging, pack, _root_role_cache(), trade_portal=True)
        if job.root_control == "core-trade-portal"
        else _role_prepare_courier(staging, pack, _root_role_cache(), core_trade=True)
        if job.root_control == "core-trade"
        else _role_prepare_courier(staging, pack, _root_role_cache(), cli=True)
        if job.root_control == "cli-installed"
        else _role_prepare_courier(staging, pack, _root_role_cache(), gate_write=True)
        if job.root_control == "sbox-installed-gate-write"
        else _role_prepare_courier(staging, pack, _root_role_cache(), gate_read=True)
        if job.root_control == "sbox-installed-gate-read"
        else _role_prepare_courier(staging, pack, _root_role_cache(), metadata=True)
        if job.root_control == "sbox-installed-metadata"
        else _role_prepare_courier(staging, pack, _root_role_cache())
    )


def _p6_role_lock_probe_source() -> str:
    """Same lock-owner readers as acquire, without creating or changing its record."""
    readers = (
        InfraError,
        UsageError,
        validate_root_role_run,
        _lock_record,
        _stat_fields,
        process_start,
        group_members,
        group_alive,
        _RootRoleScope,
        _root_role_uncertain,
    )
    source = (
        "from __future__ import annotations\n"
        "import fcntl, json, os, re, stat\nfrom pathlib import Path\n"
        f"STAT_PGRP={STAT_PGRP!r}\nSTAT_STARTTIME={STAT_STARTTIME!r}\n"
        f"ROOT_ROLE_FENCE={ROOT_ROLE_FENCE!r}\nROOT_ROLE_MODE={ROOT_ROLE_MODE!r}\n"
        f"_ROOT_ROLE_RUN_RE=re.compile({_ROOT_ROLE_RUN_RE.pattern!r})\n"
        + "\n".join(inspect.getsource(reader) for reader in readers)
        + f"\npath=Path({str(Path(ROUTER_RUNS) / ROUTER_LOCK_NAME)!r})\n"
        + """
try:
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
except FileNotFoundError:
    print("ROOT-ROLE-LOCK-ABSENT")
else:
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise InfraError("router lock is not a regular file")
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            print("ROOT-ROLE-LOCK-BUSY")
        else:
            fcntl.flock(fd, fcntl.LOCK_UN)  # Advisory observation; the later real acquire decides.
            record = _lock_record(fd)
            print("ROOT-ROLE-LOCK-BUSY" if _root_role_uncertain(record) or group_alive(record)
                  else "ROOT-ROLE-LOCK-CLEAR")
    finally:
        os.close(fd)
"""
    )
    compile(source, "<p6-role-lock-probe>", "exec")
    return source


def _p6_role_lock_preflight(link: RouterLink, staging: Path) -> None:
    source = _p6_role_lock_probe_source()
    command = shlex.join(("exec", ROUTER_PYTHON, "-I", "-S", "-B", "-c", source))
    code, output = link.remote(command, cwd=staging)
    lines = [line for line in output.splitlines() if line.startswith("ROOT-ROLE-LOCK-")]
    if code != 0 or len(lines) != 1:
        raise InfraError("P6 router lock preflight is unconfirmed")
    if lines[0] == "ROOT-ROLE-LOCK-BUSY":
        raise InfraError("P6 router lock is busy at preflight")
    if lines[0] not in {"ROOT-ROLE-LOCK-CLEAR", "ROOT-ROLE-LOCK-ABSENT"}:
        raise InfraError("P6 router lock preflight response refused")


def _router_role_run(  # noqa: C901, PLR0912, PLR0915 -- One native lifetime with owned refusal cleanup.
    link: RouterLink,
    label: str,
    job: RouterJob,
    run_dir: Path,
) -> tuple[str, dict[str, Any] | None, bool, dict[str, Any]]:
    check_link(link, job)
    release = job.root_control in _PUBLIC_NATIVE_CASES
    if not release and job.root_control not in {
        "p6-native-capabilities",
        "p6-native-engine-prerequisite",
        "p6-native-image-build",
        "p6-native-activation-calibration",
        "sbox-installed-role",
        "sbox-installed-metadata",
        "sbox-installed-gate-read",
        "sbox-installed-gate-write",
        "cli-installed",
        "core-trade",
        "core-trade-portal",
        "sbox-installed-adv12",
    }:
        raise InfraError("native courier closed case refused")
    if job.root_control == BRAIN_CLI_APPROVED_NATIVE_CASE:
        _brain_cli_approved_preflight()
    sealed = _public_source_metadata(
        all_public=not release, omit_bootstrap=job.root_control == "core-trade-portal"
    )  # BEFORE any source content.
    staging = run_dir / "courier"
    staging.mkdir()
    check_target(link, staging)
    if job.root_control in {
        "p6-native-capabilities",
        "p6-native-engine-prerequisite",
        "p6-native-image-build",
        "p6-native-activation-calibration",
    }:
        _p6_role_lock_preflight(link, staging)
    pack = staging / ROUTER_PACK
    counts, sealed, captured = _release_public_pack(
        staging, pack, label, job, all_public=not release
    )
    inputs = _role_courier_inputs(staging, pack, job, sealed, captured)
    source, _rows = _role_pack_inputs(pack)
    before_head = _role_git_bytes("rev-parse", "HEAD")
    before_index = _role_git_bytes("ls-files", "--stage", "-z")
    before_names = tuple(snapshot_files(ROOT))
    run = validate_root_role_run(validate_label(label) + "--role-" + secrets.token_hex(16))
    # S2 (lesson75; RootQ2/Q3, R1/R2): census of the selected closed Root target after the
    # unchanged check_target and the exact pack, BEFORE the first router effect. A refusal
    # creates nothing, so no host CLEAN and no source-guard row follow. Its declaration
    # table covers exactly the installed-role cases. A Root case without a reviewed
    # declaration (the release case) refuses here, before mkrun; it is never skipped.
    if job.root_control not in _ROOT_ROLE_CASES:
        raise PreconditionRefusedError(("DECLARATION",), "before the installed-role mkrun")
    remote_precondition_census(
        link,
        staging,
        case=job.root_control,
        declare=lambda: _precondition_declared_role(job.root_control, source),
        bind=lambda: _precondition_binding_role(run, job.root_control, inputs, source),
        evidence=run_dir / PRECONDITION_EVIDENCE,
        target=job.target,
    )
    creation: dict[str, Any] = {}
    result: dict[str, Any] | None = None
    removed = False
    image_readback = job.root_control != "p6-native-image-build"
    try:
        if (
            _public_source_metadata(
                all_public=not release, omit_bootstrap=job.root_control == "core-trade-portal"
            )
            != sealed
        ):
            raise InfraError("native courier metadata changed before upload")
        code, output = link.remote(root_role_mkrun_command(run), cwd=staging)
        if code != 0:
            raise InfraError("installed-role protected directory creation failed")
        creation = _root_role_stage_reply(output, run)
        _write_json(run_dir / "creation.json", creation)
        _root_role_upload(link, staging, run)
        code, _output = link.remote(
            root_role_start_command(
                run,
                inputs["binding_sha256"],
                creation["dev"],
                creation["ino"],
                case=job.root_control
                if job.root_control in {BRAIN_SIGNIN_TTL_NATIVE_CASE, "p6-native-image-build"}
                else "",
            ),
            cwd=staging,
            timeout_s=(
                _B6_SIGNIN_TTL_ROOT_SECONDS
                if job.root_control == BRAIN_SIGNIN_TTL_NATIVE_CASE
                else BUILD_TIMEOUT_S
                if job.root_control == "p6-native-image-build"
                else 180
            )
            + ROUTER_MARGIN_S,
            log=run_dir / "root-role.log",
        )
        if code != 0:
            failure = InfraError("installed-role native control failed")
            try:
                census_code, _ = link.copy(
                    f"{link.target.host}:{ROOT_ROLE_RUNS}/{run}/namespace-census.json",
                    "./namespace-census.json",
                    cwd=run_dir,
                )
                if census_code != 0:
                    raise InfraError("installed-role refusal census unavailable")  # noqa: TRY301 -- Keep both refusal and retrieval failure.
                if job.root_control == "p6-native-image-build":
                    _p6_image_fetch(link, run, creation, run_dir, inputs["head"])
                    image_readback = True
            except (OSError, InfraError) as cleanup:
                raise ExceptionGroup(
                    "native refusal and census retrieval", [failure, cleanup]
                ) from None
            except BaseException as cleanup:
                if job.root_control == "p6-native-image-build":
                    raise BaseExceptionGroup(
                        "P6 image refusal and output retrieval", [failure, cleanup]
                    ) from None
                raise
            raise failure
        result = _root_role_fetch(link, run, run_dir)
        if job.root_control == "p6-native-image-build":
            result["p6_image_transfer"] = _p6_image_fetch(
                link, run, creation, run_dir, inputs["head"]
            )
            image_readback = True
    finally:
        original = sys.exception()
        cleanup_failure: BaseException | None = None
        if creation:
            if job.root_control == "p6-native-image-build" and not image_readback:
                debt = InfraError("P6 image output readback is unconfirmed")
                try:
                    _p6_image_fetch_prefix(link, run, creation, run_dir, inputs["head"])
                except BaseException as error:  # noqa: BLE001 -- Preserve prefix and original debt.
                    cleanup_failure = BaseExceptionGroup(
                        "P6 image output and prefix debt", [debt, error]
                    )
                else:
                    cleanup_failure = debt
            else:
                try:
                    removed = _root_role_host_cleanup(link, run, creation, run_dir)
                    if job.root_control == "p6-native-image-build" and not removed:
                        cleanup_failure = InfraError("P6 image namespace retirement is unconfirmed")
                except (OSError, InfraError) as error:
                    cleanup_failure = error
        held = False
        try:
            after = _public_source_bytes(sealed)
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
        except BaseException as error:
            if job.root_control == "p6-native-image-build":
                failures = [item for item in (original, cleanup_failure) if item is not None]
                if failures:
                    raise BaseExceptionGroup(
                        "P6 image operation and source check", [*failures, error]
                    ) from None
            raise
        if not held:
            failure = InfraError("installed-role input source changed")
            if job.root_control == "p6-native-image-build":
                failures = [item for item in (original, cleanup_failure) if item is not None]
                if failures:
                    raise BaseExceptionGroup(
                        "P6 image source and operation failure", [*failures, failure]
                    ) from None
            raise failure
        if cleanup_failure is not None:
            if job.root_control == "p6-native-image-build" and original is not None:
                raise BaseExceptionGroup(
                    "P6 image operation and cleanup debt", [original, cleanup_failure]
                ) from None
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


def _root_role_publish_namespace_census(base: Path, run: str) -> None:
    encoded = _root_role_namespace_census(run)
    fd = os.open(
        base / "namespace-census.json",
        os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC,
        ROOT_ROLE_FILE_MODE,
    )
    try:
        left = memoryview(encoded)
        while left:
            written = os.write(fd, left)
            if written <= 0:
                raise InfraError("installed-role namespace census write refused")
            left = left[written:]
        os.fchmod(fd, ROOT_ROLE_FILE_MODE)
        os.fsync(fd)
    finally:
        os.close(fd)


def _root_role_case(  # noqa: C901, PLR0911, PLR0912, PLR0915 -- One finite case dispatcher and original retirement scope.
    module: _InstalledRoleControl,
    case: str,
    fence: _RootRoleFence,
    scope: _RootRoleScope,
    *,
    app_python: Path | None = None,
) -> dict[str, Any]:
    if case == "p6-native-engine-prerequisite":
        report = module.run_p6_native_engine_prerequisite()
        if report.get("observations", {}).get("cleanup") != "COMPLETE":
            _write_json(ROOT.parent.parent / "p6-engine-prerequisite.partial.json", report)
            raise InfraError("P6 native engine cleanup debt")
        fence.retire(scope, capabilities=True)
        return report
    if case == "p6-native-image-build":
        report = module.run_p6_native_image_build()
        if report.get("observations", {}).get("cleanup") != "COMPLETE":
            _write_json(ROOT.parent.parent / "p6-image-role.partial.json", report)
            raise InfraError("P6 native image cleanup debt")
        fence.retire(scope, capabilities=True)
        return report
    if case == "p6-native-activation-calibration":
        report = module.run_p6_native_activation_calibration()
        if report.get("calibration_storage_retired") is not True:
            raise InfraError("P6 activation calibration storage retirement unconfirmed")
        _p6_activation_calibration_prefix_absence(scope)
        fence.retire(scope)
        return report
    if case == "p6-native-capabilities":
        report = module.run_p6_native_capabilities()
        if report.get("observations", {}).get("cleanup") != "COMPLETE":
            raise InfraError(
                "P6 capability cleanup debt: " + str(report.get("observations", {}).get("unmount"))
            )
        fence.retire(scope, capabilities=True)
        return report
    if case == "core-trade-portal":
        report = cast("dict[str, Any]", _trade_portal_control_module().run())
        fence.retire(scope, trade_portal=True)
        return report
    if case == "core-trade":
        report = cast("dict[str, Any]", _core_trade_control_module().run())
        fence.retire(scope, core_trade=True)
        return report
    if case == "cli-installed":
        report = module.run_cli_install()
        fence.retire(scope, cli=True)
        return report
    if case == BRAIN_SIGNIN_TTL_NATIVE_CASE:
        report = module.run_brain_signin_ttl_fixture()
        fence.retire(scope, brain_composed=True)
    elif case == BRAIN_COMPOSED_NATIVE_CASE:
        report = module.run_brain_composed_fixture()
        fence.retire(scope, brain_composed=True)
    elif case == BRAIN_CLI_APPROVED_NATIVE_CASE:
        report = module.run_brain_cli_approved_install()
        fence.retire(scope, brain_cli=True, brain_cli_approved=True)
    elif case == BRAIN_CLI_NATIVE_CASE:
        report = module.run_brain_cli_install()
        fence.retire(scope, brain_cli=True)
    elif case == RELEASE_NATIVE_CASE:
        report = module.run_native_release()
        fence.retire(scope, release=True)
    elif case == "sbox-installed-gate-write":
        report = module.run_installed_role(gate_write=True, app_python=app_python)
        fence.retire(scope, gate_read=True)
    elif case == "sbox-installed-gate-read":
        report = module.run_installed_role(gate_read=True, app_python=app_python)
        fence.retire(scope, gate_read=True)
    elif case == "sbox-installed-metadata":
        report = module.run_installed_role(metadata=True)
        fence.retire(scope, metadata=True)
    elif case == "sbox-installed-adv12":
        report = module.run_installed_role(adv12=True)
        fence.retire(scope)  # Original native ECHILD and fixed prefix absence.
    elif case == "sbox-installed-role":
        report = module.run_installed_role()
        fence.retire(scope)  # Original native ECHILD and fixed prefix absence.
    else:
        raise InfraError("native courier closed case refused")
    return report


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
    # Root availability is not child access proof: the actual ServiceSpec-dropped
    # exec/import and exact child UID facts are required by this native case.
    return python


def router_role_inner_main(run: str) -> int:  # noqa: C901, PLR0912, PLR0915 -- One original native custody/dispatch/cleanup lifetime.
    """Only the protected initial bootstrap can reach this fixed stdlib Root purpose."""
    run = validate_root_role_run(run)
    base = Path(ROOT_ROLE_RUNS) / run
    if base / "source/work" != ROOT or os.getresuid() != (0, 0, 0):
        raise InfraError("installed-role initial source custody refused")
    job, files, _key = load_job(base / "source" / ROUTER_JOB)  # a read: it names the target
    if (
        job.root_control
        not in {
            "p6-native-capabilities",
            "p6-native-engine-prerequisite",
            "p6-native-image-build",
            "p6-native-activation-calibration",
            "sbox-installed-role",
            "sbox-installed-metadata",
            "sbox-installed-gate-read",
            "cli-installed",
            "core-trade",
            "core-trade-portal",
            "sbox-installed-adv12",
            RELEASE_NATIVE_CASE,
            BRAIN_CLI_NATIVE_CASE,
            BRAIN_CLI_APPROVED_NATIVE_CASE,
            BRAIN_COMPOSED_NATIVE_CASE,
            BRAIN_SIGNIN_TTL_NATIVE_CASE,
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
    busy: RouterBusyError | None = None
    result: dict[str, Any] = {}
    try:
        if scope.directory is None:
            raise InfraError("installed-role protected run is absent")
        _root_role_initial_owner(scope.directory, run)
        _root_role_publish_owner(scope.directory, run)
        try:
            lock = RouterLock.acquire(Path(ROUTER_RUNS), run)
        except RouterBusyError as error:
            busy = error
            raise
        # The pure definitions module loads first, so S3 reads ITS declaration and readers.
        module = _root_role_module()
        if job.root_control not in _ROOT_ROLE_CASES:
            # No reviewed S3 declaration (the release case): refuse before the fence, never skip.
            raise PreconditionRefusedError(("DECLARATION",), "control before the fence")
        census = _root_role_precondition_census(run, job.root_control, module, target=job.target)
        fence = _RootRoleFence(scope, run)  # BEFORE any child or global-prefix effect.
        pins = {
            name: hashlib.sha256((ROOT / "scripts" / name).read_bytes()).hexdigest()
            for name in ("linux_gate.py", "linux_si9_root_control.py")
        }
        if job.root_control == "core-trade-portal":
            for name in (
                "linux_trade_portal_control.py",
                "linux_trade_portal_data.py",
                "linux_default_ca_control.py",
            ):
                pins[name] = hashlib.sha256((ROOT / "scripts" / name).read_bytes()).hexdigest()
        if job.root_control == "core-trade":
            pins["linux_core_trade_control.py"] = hashlib.sha256(
                (ROOT / "scripts/linux_core_trade_control.py").read_bytes()
            ).hexdigest()
        if job.root_control == "cli-installed":
            pins["linux_cli_install_control.py"] = hashlib.sha256(
                (ROOT / "scripts/linux_cli_install_control.py").read_bytes()
            ).hexdigest()
        report = (
            _root_role_case(
                module, job.root_control, fence, scope, app_python=_root_role_cached_app(_key)
            )
            if job.root_control in {"sbox-installed-gate-read", "sbox-installed-gate-write"}
            else _root_role_case(module, job.root_control, fence, scope)
        )
        snapshot_after = (
            check_unpacked(ROOT, files)
            if job.root_control
            in {
                "p6-native-capabilities",
                "p6-native-engine-prerequisite",
                "p6-native-image-build",
                "p6-native-activation-calibration",
            }
            else {"exit": 0, "files": files}
        )
        result = {
            "machine": os.uname().machine,
            "root_control": report,
            "root_control_source": pins,
            "complete": snapshot_after["exit"] == 0,
            "steps": {
                "snapshot": {"exit": 0, "files": files},
                "root-control": {"exit": 0},
                "snapshot-after": snapshot_after,
            },
            "router": {"run": run, "stale_lock": lock.stale},
            "precondition_census": census,
        }
    finally:
        try:
            _root_role_inner_retire(fence, lock, scope, run)
            if busy is not None:
                _root_role_publish_namespace_census(base, run)
        except BaseException as cleanup:
            if busy is not None:
                raise BaseExceptionGroup(
                    "router lock refusal and owned retirement", [busy, cleanup]
                ) from None
            raise
    _write_json(base / ROUTER_RESULT, result)
    _root_role_publish_namespace_census(base, run)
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
    if job.si9b_acceptance_json:
        environment["SI9B_ACCEPTANCE_JSON"] = job.si9b_acceptance_json
    derivative: dict[str, Any] = {}
    if job.root_control == "si9b-nohc-build":
        control = _derivative_control()
        inputs = control.derivative_inputs(job.si9b_derivative_json)
        info = base.lstat()
        identity = [info.st_dev, info.st_ino, info.st_mode, info.st_uid, info.st_gid]
        context = control.derivative_context(
            validate_run(base.name), identity, job.si9b_derivative_json
        )
        environment["SI9B_DERIVATIVE_INPUTS"] = job.si9b_derivative_json
        environment["SI9B_DERIVATIVE_CONTEXT"] = _role_canonical(context).decode("ascii")
        derivative = {
            "root_control_derivative_json": job.si9b_derivative_json,
            "root_control_derivative_context": context,
            "root_control_derivative_source": inputs["source_inputs"],
        }
    code, report, tail = child(argv, environment, base, keep_fds)
    steps["root-control"] = {"exit": code, "tail": tail}
    after = check_unpacked(work, files)
    steps["snapshot-after"] = after
    return {
        "machine": os.uname().machine,
        "steps": steps,
        "root_control": (report or {}).get("root_control"),
        "root_control_source": pins,
        "root_control_acceptance_sha256": hashlib.sha256(
            job.si9b_acceptance_json.encode("ascii")
        ).hexdigest()
        if job.si9b_acceptance_json
        else None,
        "complete": code == 0 and report is not None and after.get("exit") == 0,
        **derivative,
    }


def _derivative_findings(result: Mapping[str, Any]) -> list[str]:
    failure = ["the native image derivative did not provide exact owned DATA"]
    raw = result.get("root_control_derivative_json")
    context, router = result.get("root_control_derivative_context"), result.get("router")
    if (
        result.get("complete") is not True
        or result.get("machine") != "aarch64"
        or result.get("root_control_acceptance_sha256") is not None
        or type(raw) is not str
        or type(context) is not dict
        or type(router) is not dict
        or context.get("run") != router.get("run")
    ):
        return failure
    control = _derivative_control()
    try:
        inputs = control.derivative_inputs(raw)
        source = {
            name: hashlib.sha256((ROOT / "scripts" / name).read_bytes()).hexdigest()
            for name in ("linux_gate.py", "linux_si9_root_control.py")
        }
        source_inputs = {
            name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest()
            for name in inputs["source_inputs"]
        }
        if (
            result.get("root_control_source") != source
            or result.get("root_control_derivative_source") != source_inputs
        ):
            return failure
        return control.derivative_findings(
            result.get("root_control"), raw, context, source, source_inputs
        )
    except (control.ControlError, OSError, ValueError, TypeError):
        return failure


def root_control_findings(result: Mapping[str, Any]) -> list[str]:  # noqa: C901, PLR0911, PLR0912, PLR0915 - closed grammar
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
    if (
        isinstance(report, dict)
        and report.get("format") == "linux-gate.root-control.si9b-nohc-build.v1"
    ):
        return _derivative_findings(result)
    if isinstance(report, dict) and report.get("format") == "linux-gate.root-control.si9b.v1":
        # Route B (ROOT_ROUTE_B_Q1_Q15_DISPOSITION Q6): one closed native observation case whose
        # qualification is ROUTE_B_NATIVE_OBSERVATION_ONLY. The laptop judge over the archived
        # receipts and the user's transcripts decides every state word; never READY or acceptance.
        cases = {
            "si9b-prepare": ("PREPARED", 600),
            "si9b-observe": ("OBSERVED", 90),
            "si9b-retire": ("RETIRED", 180),
        }
        case = report.get("case")
        if case not in cases or set(report) != {
            "format",
            "case",
            "qualification",
            "source",
            "oracle_source_sha256",
            "kat_sha256",
            "root_uid",
            "python_version",
            "machine",
            "oracle_ast_sha256",
            "oracle_assertions",
            "seconds",
            "elapsed_ns",
            "child_pid",
            "wait_status",
            "reaped",
            "receipt",
            "acceptance_sha256",
        }:
            return failure
        acceptance_sha = report.get("acceptance_sha256")
        if (
            acceptance_sha != result.get("root_control_acceptance_sha256")
            or (case == "si9b-retire" and acceptance_sha is None)
            or (case == "si9b-prepare" and acceptance_sha is not None)
            or (
                acceptance_sha is not None
                and (
                    type(acceptance_sha) is not str
                    or re.fullmatch("[0-9a-f]{64}", acceptance_sha) is None
                )
            )
        ):
            return failure
        outcome, seconds = cases[case]
        names = (
            "scripts/linux_si9_root_control.py",
            "scripts/linux_gate.py",
            "tests/unit/deploy/test_si9_route_b_controls.py",
            "tests/fixtures/vault/linux_vault_v1.json",
        )
        try:
            files = {name: (ROOT / name).read_bytes() for name in names}
        except OSError:
            return failure
        digests = {name: hashlib.sha256(data).hexdigest() for name, data in files.items()}
        script = files[names[0]].decode("utf-8", "replace")
        ast_pin = re.search(r'^ROUTE_B_ORACLE_AST_SHA256 = "([0-9a-f]{64})"$', script, re.MULTILINE)
        asserts = re.search(
            r"^ROUTE_B_NATIVE_ASSERTIONS = ([1-9][0-9]{0,3})$", script, re.MULTILINE
        )
        script_pins = {
            "linux_si9_root_control.py": digests[names[0]],
            "linux_gate.py": digests[names[1]],
        }
        if ast_pin is None or asserts is None or result.get("root_control_source") != script_pins:
            return failure
        expected_b = {
            "format": "linux-gate.root-control.si9b.v1",
            "case": case,
            "qualification": "ROUTE_B_NATIVE_OBSERVATION_ONLY",
            "source": script_pins,
            "oracle_source_sha256": digests[names[2]],
            "kat_sha256": digests[names[3]],
            "root_uid": [0, 0, 0],
            "python_version": "3.14.8",
            "machine": "aarch64",
            "oracle_ast_sha256": ast_pin.group(1),
            "oracle_assertions": int(asserts.group(1)),
            "seconds": seconds,
            "wait_status": 0,
            "reaped": True,
        }
        # Canonical JSON equality distinguishes bool from int; Python dict equality does not.
        if any(
            json.dumps(report[name], sort_keys=True) != json.dumps(value, sort_keys=True)
            for name, value in expected_b.items()
        ):
            return failure
        pid, elapsed, receipt = report["child_pid"], report["elapsed_ns"], report["receipt"]
        if type(pid) is not int or pid <= 0 or type(elapsed) is not int:
            return failure
        if not 0 <= elapsed <= seconds * 1_000_000_000 or not isinstance(receipt, dict):
            return failure
        if (receipt.get("format"), receipt.get("case"), receipt.get("outcome")) != (
            "linux-gate.si9b-receipt.v1",
            case,
            outcome,
        ):
            return failure
        if case == "si9b-retire" and (
            receipt.get("absent") != [True, True, True]
            or receipt.get("retained") != []
            or type(receipt.get("removed")) is not int
        ):
            return failure
        observed = receipt.get("before" if case == "si9b-retire" else "observation")
        if not isinstance(observed, dict) or set(observed) != {
            "data",
            "uid",
            "uidmap",
            "mem_available_kb",
            "census",
            "words",
        }:
            return failure
        words, census = observed["words"], observed["census"]
        closed = {
            "LAYOUT",
            "TOOL",
            "EMPTY",
            "EXPORTED",
            "PREPARED_EMPTY",
            "ROS_FRESH",
            "PRECREATED_UNSAFE",
            "TRANSFER_STAGE1",
            "OPAQUE_DIRS_ONLY",
            "SBGK_READY",
            "INIT_BOUND",
            "BOUND_SERVED",
            "KAT_FIXTURE",
            "SOCKET_LEFT",
            "TRANSFER",
            "ABSENT",
        }
        subtrees = {"layout", "tool", "ws", "ws-si2", "wsx-pos", "wsx", "fresh", "sb"}
        subtrees |= {"oldvault", "link-sbox", "link-attest", "xfer", "opaque"}
        if (
            not isinstance(words, dict)
            or set(words) != subtrees
            or any(type(word) is not str or word not in closed for word in words.values())
            or not isinstance(census, dict)
            or observed["uid"] != [0, 0, 0]
            or any(
                row is not None
                and (
                    not isinstance(row, dict)
                    or not isinstance(row.get("id"), list)
                    or len(row["id"]) != 9  # noqa: PLR2004 -- the ID9 identity
                    or any(type(value) is not int for value in row["id"])
                )
                for row in census.values()
            )
        ):
            return failure
        return []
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


def _p6_calibration_load_valid(value: object) -> bool:
    return (
        type(value) is list
        and len(value) == 3  # noqa: PLR2004 -- The actual kernel getloadavg triple.
        and all(type(n) in (int, float) and math.isfinite(n) and n >= 0 for n in value)
    )


def _p6_calibration_identity_valid(value: object) -> bool:
    return (
        type(value) is list
        and len(value) == NAMESPACE_ID_FIELDS
        and all(type(n) is int and n >= 0 for n in value)
        and value[1] > 0
    )


def _p6_calibration_namespace_valid(value: object) -> bool:  # noqa: PLR0911 -- Closed original/owned filesystem receipt.
    if type(value) is not dict or set(value) != {
        "before",
        "after",
        "private_mounts",
        "storage_context",
        "tmp_filesystem_unchanged",
        "foreign_payload_accessed",
    }:
        return False
    if (
        not all(_p6_calibration_identity_valid(value[key]) for key in ("before", "after"))
        or value["before"] == value["after"]
        or value["private_mounts"] != ["/data", "/data/sb", "/run"]
        or value["tmp_filesystem_unchanged"] is not True
        or value["foreign_payload_accessed"] is not False
    ):
        return False
    storage = value["storage_context"]
    if type(storage) is not dict or set(storage) != {
        "original_data",
        "owned_data",
        "original_runtime",
        "owned_runtime",
        "data_parent",
        "data_identity",
        "runtime_identity",
        "matching_filesystem",
        "nvme_equivalence_claimed",
        "foreign_payload_accessed",
    }:
        return False
    if (
        type(storage["data_parent"]) is not str
        or storage["data_parent"] not in {"ROLE_TMP", "ORIGINAL_DATA"}
        or storage["matching_filesystem"] is not True
        or storage["nvme_equivalence_claimed"] is not False
        or storage["foreign_payload_accessed"] is not False
        or not all(
            _p6_calibration_identity_valid(storage[key])
            for key in ("data_identity", "runtime_identity")
        )
    ):
        return False
    for key in ("original_data", "owned_data", "original_runtime", "owned_runtime"):
        row = storage[key]
        if type(row) is not dict or set(row) != {
            "dev",
            "fsid",
            "filesystem",
            "backing_source",
            "super_options",
            "mount_id",
            "mount_device",
            "mount_options",
            "statvfs_flags",
        }:
            return False
        if (
            any(type(row[name]) is not int or row[name] < 0 for name in ("dev", "statvfs_flags"))
            or type(row["fsid"]) is not int
            or any(
                type(row[name]) is not str or not row[name]
                for name in (
                    "filesystem",
                    "backing_source",
                    "super_options",
                    "mount_id",
                    "mount_device",
                    "mount_options",
                )
            )
            or re.fullmatch(r"[0-9]+", row["mount_id"]) is None
            or re.fullmatch(r"[0-9]+:[0-9]+", row["mount_device"]) is None
        ):
            return False
    for kind in ("data", "runtime"):
        original, owned = storage["original_" + kind], storage["owned_" + kind]
        if (
            any(
                original[name] != owned[name]
                for name in (
                    "dev",
                    "fsid",
                    "filesystem",
                    "backing_source",
                    "super_options",
                    "statvfs_flags",
                )
            )
            or storage[kind + "_identity"][0] != owned["dev"]
        ):
            return False
    return True


def _p6_calibration_timing_valid(
    value: object, activation: Mapping[str, Any], *, cycle: str, setup: bool
) -> bool:
    """Closed passive observations; no elapsed sample is a production budget."""
    if type(value) is not dict or set(value) != {
        "format",
        "source_reference",
        "run_reference",
        "load_reference",
        "boot_reference",
        "records",
        "faults",
        "dropped",
        "next_ordinal",
    }:
        return False
    suffix = ":setup-load" if setup else ":activation-load"
    records = value["records"]
    if (
        value["format"] != "trader.sbox.timing-observations.v1"
        or value["source_reference"] != activation["source_head"]
        or value["run_reference"] != activation["run"]
        or value["load_reference"] != activation["run"] + ":" + cycle + suffix
        or value["boot_reference"] != activation["boot_before"]
        or value["faults"] != []
        or type(value["dropped"]) is not int
        or value["dropped"] != 0
        or type(value["next_ordinal"]) is not int
        or type(records) is not list
        or not 0 < len(records) <= 64  # noqa: PLR2004 -- Original helper's CALIBRATION_RECORD_LIMIT.
        or value["next_ordinal"] != len(records)
    ):
        return False
    stages = {
        "START_CHECK",
        "BUILD_CHECK_SLOT",
        "RETIRE_BUILD_CHECK_SLOT",
        "EXPORT_SERVICE",
        "EXPORT_PUBLISH",
        "RETIRE_EXPORT_PUBLISH",
        "RETIRE_EXPORT_FDS",
        "RETIRE_WEB",
        "RETIRE_PRIOR_GROUP",
    }
    if cycle == "COLD":
        stages |= {"BUILD_INITIAL", "RETIRE_BUILD_INITIAL"}
    setup_stages = ["TLS_INIT", "EXPORT_APPROVAL_INITIALIZE"]
    for ordinal, row in enumerate(records):
        if type(row) is not dict or set(row) != {
            "operation",
            "ordinal",
            "stage",
            "start_ns",
            "end_ns",
            "elapsed_ns",
            "completed",
            "error_category",
        }:
            return False
        if (
            type(row["operation"]) is not str
            or re.fullmatch(r"[0-9a-f]{32}", row["operation"]) is None
            or (
                (not setup or row["stage"] == "TLS_INIT")
                and row["operation"] != activation["operation"]
            )
            or type(row["ordinal"]) is not int
            or row["ordinal"] != ordinal
            or type(row["stage"]) is not str
            or row["stage"] not in (set(setup_stages) if setup else stages)
            or type(row["completed"]) is not bool
            or row["error_category"] is not None
            or any(type(row[name]) is not int for name in ("start_ns", "end_ns", "elapsed_ns"))
            or not (
                activation["started_ns"]
                <= row["start_ns"]
                <= row["end_ns"]
                <= activation["ended_ns"]
            )
            or row["elapsed_ns"] != row["end_ns"] - row["start_ns"]
        ):
            return False
    if setup:
        return [row["stage"] for row in records] == setup_stages and all(
            row["completed"] is True for row in records
        )
    # Preserve incomplete pre-approval EXPORT_SERVICE DATA, but require each actual
    # successful cold/warm stage separately. No elapsed value becomes a budget.
    return all(
        any(row["stage"] == stage and row["completed"] is True for row in records)
        for stage in stages - {"RETIRE_PRIOR_GROUP"}
    ) and all(
        row["completed"] is True or row["stage"] in {"EXPORT_SERVICE", "RETIRE_PRIOR_GROUP"}
        for row in records
    )


def _p6_calibration_cycle_valid(
    value: object, inputs: Mapping[str, Any], run: str, root_pid: int, cycle: str
) -> bool:
    if type(value) is not dict or set(value) != {
        "cycle",
        "activation",
        "setup_timing",
        "setup_loads",
        "completed_operations",
        "controller_retired",
    }:
        return False
    activation = value["activation"]
    if type(activation) is not dict or set(activation) != {
        "format",
        "source_head",
        "run",
        "operation",
        "root_pid",
        "root_uid",
        "root_gid",
        "machine",
        "clock",
        "boot_before",
        "boot_after",
        "started_ns",
        "deadline_ns",
        "ended_ns",
        "load_scope",
        "load_before",
        "load_after",
        "load_reference",
        "timing",
        "native_exit",
        "operation_failed",
        "keys_closed",
        "activation_resources_retired",
        "production_timing_accepted",
        "child_pid",
        "child_start_ticks",
        "window_started_ns",
    }:
        return False
    if (
        value["cycle"] != cycle
        or value["completed_operations"]
        != ["INIT" if cycle == "COLD" else "FINALIZED_WARM", "TLS", "APPROVAL"]
        or value["controller_retired"] is not True
        or activation["format"] != "trader.sbox.calibration-observation.v1"
        or activation["source_head"] != inputs.get("head")
        or activation["run"] != run
        or any(
            type(activation[key]) is not int or activation[key] <= 0
            for key in ("root_pid", "child_pid", "child_start_ticks")
        )
        or activation["root_pid"] == root_pid
        or activation["child_pid"] in {root_pid, activation["root_pid"]}
        or _role_canonical(activation["root_uid"]) != b"[0,0,0]"
        or _role_canonical(activation["root_gid"]) != b"[0,0,0]"
        or activation["machine"] != "aarch64"
        or activation["clock"] != "CLOCK_MONOTONIC"
        or type(activation["boot_before"]) is not str
        or re.fullmatch(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", activation["boot_before"])
        is None
        or activation["boot_after"] != activation["boot_before"]
        or type(activation["operation"]) is not str
        or re.fullmatch(r"[0-9a-f]{32}", activation["operation"]) is None
        or any(
            type(activation[key]) is not int
            for key in ("window_started_ns", "started_ns", "deadline_ns", "ended_ns")
        )
        or not (
            0
            <= activation["window_started_ns"]
            <= activation["started_ns"]
            <= activation["ended_ns"]
            < activation["deadline_ns"]
        )
        or activation["load_scope"] != "kernel_getloadavg"
        or activation["load_reference"] != run + ":" + cycle + ":activation-load"
        or not all(
            _p6_calibration_load_valid(activation[key]) for key in ("load_before", "load_after")
        )
        or type(activation["native_exit"]) is not int
        or activation["native_exit"] != 0
        or activation["operation_failed"] is not False
        or activation["keys_closed"] is not True
        or activation["activation_resources_retired"] is not True
        or activation["production_timing_accepted"] is not False
    ):
        return False
    loads = value["setup_loads"]
    if type(loads) is not list or len(loads) != NAMESPACE_ID_FIELDS:
        return False
    for row, operation in zip(loads, ("TLS_INIT", "EXPORT_APPROVAL_INITIALIZE"), strict=True):
        if (
            type(row) is not dict
            or set(row) != {"operation", "before", "after"}
            or row["operation"] != operation
            or not _p6_calibration_load_valid(row["before"])
            or not _p6_calibration_load_valid(row["after"])
        ):
            return False
    return _p6_calibration_timing_valid(
        activation["timing"], activation, cycle=cycle, setup=False
    ) and _p6_calibration_timing_valid(value["setup_timing"], activation, cycle=cycle, setup=True)


def _p6_activation_calibration_receipt_valid(
    value: object, inputs: Mapping[str, Any], run: str, root_pid: int
) -> bool:
    """The actual same-window cold/warm witness remains diagnostic-only."""
    if type(value) is not dict or set(value) != {
        "format",
        "cycles",
        "namespace",
        "namespace_cleanup",
        "production_timing_accepted",
        "key_intake_closed",
    }:
        return False
    if (
        type(run) is not str
        or _ROOT_ROLE_RUN_RE.fullmatch(run) is None
        or value["format"] != "trader.sbox.activation-calibration.v1"
        or value["namespace_cleanup"] != "RETIRED_AFTER_OWNED_DESCENDANTS"
        or value["production_timing_accepted"] is not False
        or value["key_intake_closed"] is not True
        or not _p6_calibration_namespace_valid(value["namespace"])
        or type(value["cycles"]) is not list
        or len(value["cycles"]) != NAMESPACE_ID_FIELDS
    ):
        return False
    if not all(
        _p6_calibration_cycle_valid(row, inputs, run, root_pid, kind)
        for row, kind in zip(value["cycles"], ("COLD", "WARM"), strict=True)
    ):
        return False
    cold, warm = (row["activation"] for row in value["cycles"])
    shared = (
        "source_head",
        "run",
        "root_pid",
        "clock",
        "boot_before",
        "boot_after",
        "window_started_ns",
        "deadline_ns",
    )
    return (
        all(cold[name] == warm[name] for name in shared)
        and cold["operation"] != warm["operation"]
        and (cold["child_pid"], cold["child_start_ticks"])
        != (warm["child_pid"], warm["child_start_ticks"])
        and cold["ended_ns"] <= warm["started_ns"]
        and cold["ended_ns"]
        <= min(
            row["start_ns"]
            for observer in (warm["timing"], value["cycles"][1]["setup_timing"])
            for row in observer["records"]
        )
    )


def root_role_findings(  # noqa: C901, PLR0911, PLR0912, PLR0913 -- Original strict grammar plus distinct Gate DATA receipt.
    result: Mapping[str, Any],
    inputs: Mapping[str, Any],
    *,
    metadata: bool = False,
    adv12: bool = False,
    gate_read: bool = False,
    gate_write: bool = False,
    calibration: bool = False,
    run: str = "",
) -> list[str]:
    """DATA grammar only; native Source/image/transport custody remains separately required."""
    failure = ["the closed installed ARM control did not provide exact native component evidence"]
    report = result.get("root_control")
    if sum((metadata, adv12, gate_read, gate_write, calibration)) > 1:
        return failure
    if not isinstance(report, dict) or result.get("complete") is not True:
        return failure
    if adv12:
        # The one measured field has a closed domain and is never relabeled; all others are exact.
        measured = report.get("root_initial_dac_caps")
        if type(measured) is not str or measured not in {"PRESENT", "ABSENT"}:
            return failure
        report = {name: value for name, value in report.items() if name != "root_initial_dac_caps"}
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
        "oracle_ast_sha256": "47d167bf0bb6e7627a649dddf55a26d61a64c9144e4915cc2d128e6b016256fd",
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
    if adv12:
        # Route A component only: the exact closed observations of the source-pinned oracle.
        expected.update(
            format="linux-gate.root-control.sbox-installed-adv12.v1",
            case="sbox-installed-adv12",
            oracle_ast_sha256="5ffba11f61fba8d0727480fdf39aa2572836665598b3418df3cf070e5ec051a0",
            oracle_assertions=53,
            layout_removed=True,
            route="A",
            route_b_claimed=False,
            controls=[
                "C-SB-ADV12-1",
                "C-SB-ADV12-2",
                "C-SB-ADV12-3",
                "C-SB-ADV12-4",
                "C-WS-ADV12-1",
                "C-WS-ADV12-3",
                "C-WS-ADV12-5",
            ],
            root_init_end_to_end="ROUTE_B_ONLY",
            observations={
                "C-SB-ADV12-1": {
                    "first_start": {
                        "key": "HEX64_NONZERO",
                        "spawns": [["sbgk", "keygen"], ["sbgk", "derive"]],
                        "forks": [["track_pidfd"], ["track_pidfd"]],
                    },
                    "custody": {
                        "sb": [0, 0, 493, ["keys", "trust"]],
                        "keys": [0, 0, 457, ["sbgk"]],
                        "keys/sbgk": [0, 1011, 488, ["sbgk.key"]],
                        "sbgk.key": [1011, 1011, 384, 1, 32],
                        "trust": [0, 0, 448, ["sbgk.identity"]],
                        "sbgk.identity": [0, 0, 256, 1, 149, "ENCODED"],
                    },
                    "probes": ["open_key", "stat_key", "list_keys", "open_identity"],
                    "observers": {
                        "1000": ["EACCES", "EACCES", "EACCES", "EACCES"],
                        "1010": ["EACCES", "EACCES", "EACCES", "EACCES"],
                        "1011": ["OK", "OK", "EACCES", "EACCES"],
                        "1012": ["EACCES", "EACCES", "EACCES", "EACCES"],
                        "1013": ["EACCES", "EACCES", "EACCES", "EACCES"],
                    },
                    "observer_process": [
                        {
                            "caps": [0, 0, 0, 0, 0],
                            "fds": [0, 1, 2, 3, 4],
                            "groups": [],
                            "identity": "OBSERVER_UID_GID",
                            "nnp": 1,
                        }
                    ],
                    "restart": {
                        "key": "SAME",
                        "spawns": [["sbgk", "derive"]],
                        "forks": [["track_pidfd"]],
                        "key_identity": "UNCHANGED",
                        "key_directory": "UNCHANGED",
                        "identity_record": "UNCHANGED",
                    },
                },
                "C-SB-ADV12-2": {
                    "owner_level": {
                        "word": "MISSING_IDENTITY",
                        "spawns": [],
                        "forks": [],
                        "data_entries": [],
                        "data_identity": "UNCHANGED",
                    },
                    "serve_sbox": {
                        "prepare_exit": 0,
                        "exit": 78,
                        "stderr": ["SBOX_UNRESTORED_MOUNT", "IMAGE operation refused"],
                        "fd3": "DEV_NULL_RDONLY",
                        "literal_data_sb": {
                            "uncapped_before_drop": "ABSENT",
                            "capped": ["EACCES", "EACCES"],
                        },
                    },
                    "data_parent": "DENIED",
                    "mount_census": {
                        "uncapped_before_drop": ["UNMOUNTED", "UNMOUNTED"],
                        "capped_after_serve": ["UNMOUNTED", "UNMOUNTED"],
                    },
                    "mount_table": "UNCHANGED",
                    "route_b_mounted_contrast": "OPEN",
                },
                "C-SB-ADV12-4": {
                    "spawns": [["bench", "keygen"], ["bench", "derive"]],
                    "forks": [["track_pidfd"], ["private_read", "track_pidfd"]],
                    "derive_private_read": "BENCH_KEY_0400",
                    "custody": {
                        "keys": [0, 0, 448, ["bench", "bench.identity"]],
                        "keys/bench": [0, 0, 448, ["bench.key"]],
                        "bench.key": [0, 0, 256, 1, 32],
                        "bench.identity": [0, 0, 256, 1, 154, "ENCODED"],
                    },
                    "root_open_bench_key": "OK",
                    "fd7_observer": {
                        "exit": 0,
                        "fds": [0, 1, 2, 7],
                        "fd0": "CHR",
                        "fd1_fd2": "SAME_FIFO",
                        "fd7": ["REG", 0, 0, 256, 32, "O_RDONLY", "BENCH_KEY"],
                        "open_by_name": "EACCES",
                        "uid": [1210, 1210, 1210],
                        "gid": [1210, 1210, 1210],
                        "groups": [],
                        "caps": [0, 0, 0, 0, 0],
                        "nnp": 1,
                    },
                    "probes": ["open_key", "stat_key", "open_identity"],
                    "observers": {
                        "1201": ["EACCES", "EACCES", "EACCES"],
                        "1202": ["EACCES", "EACCES", "EACCES"],
                        "1203": ["EACCES", "EACCES", "EACCES"],
                        "1204": ["EACCES", "EACCES", "EACCES"],
                        "1205": ["EACCES", "EACCES", "EACCES"],
                        "1206": ["EACCES", "EACCES", "EACCES"],
                        "1221": ["EACCES", "EACCES", "EACCES"],
                        "1222": ["EACCES", "EACCES", "EACCES"],
                        "1223": ["EACCES", "EACCES", "EACCES"],
                        "1224": ["EACCES", "EACCES", "EACCES"],
                        "1225": ["EACCES", "EACCES", "EACCES"],
                        "1226": ["EACCES", "EACCES", "EACCES"],
                        "1210": ["EACCES", "EACCES", "EACCES"],
                    },
                    "observer_process": [
                        {
                            "caps": [0, 0, 0, 0, 0],
                            "fds": [0, 1, 2, 3, 4],
                            "groups": [],
                            "identity": "OBSERVER_UID_GID",
                            "nnp": 1,
                        }
                    ],
                },
                "C-WS-ADV12-1": {
                    "grade": "ROUTE_A_SETUP_COMPONENT_ONLY",
                    "first_start": {
                        "key": "HEX64_NONZERO",
                        "export": [0, 0, 292, 1, 154, "EQUALS_OWNER_RECORD"],
                        "si_out_entries": ["bench.identity"],
                    },
                    "restart": {
                        "key": "SAME",
                        "spawns": [["bench", "derive"]],
                        "forks": [["private_read", "track_pidfd"]],
                        "key_identity": "UNCHANGED",
                        "identity_record": "UNCHANGED",
                        "export": "UNCHANGED",
                    },
                },
                "C-WS-ADV12-3": {
                    "word": "FROZEN_KEY_MISSING",
                    "spawns": [],
                    "forks": [],
                    "si_entries": [],
                    "export": "UNCHANGED",
                    "si_out_entries": ["bench.identity"],
                },
                "C-WS-ADV12-5": {
                    "vault_key": [78, ["WORKSHOP_VAULT_KEY_REFUSED"]],
                    "vault_key_next": [78, ["WORKSHOP_VAULT_KEY_REFUSED"]],
                    "no_key_counter": [78, ["WORKSHOP_UNRESTORED_MOUNT"]],
                    "prepare_exits": [0, 0, 0],
                    "literal_data_si": {
                        "uncapped_before_drop": "ABSENT",
                        "capped": ["EACCES", "EACCES"],
                    },
                    "literal_data_si_out": {
                        "uncapped_before_drop": "ABSENT",
                        "capped": ["EACCES", "EACCES"],
                    },
                    "mount_census": ["UNMOUNTED", "UNMOUNTED"],
                    "mount_table": "UNCHANGED",
                    "placeholder_reported": False,
                },
                "C-SB-ADV12-3": {
                    "dropped": ["CAP_DAC_OVERRIDE", "CAP_DAC_READ_SEARCH"],
                    "after_drop": [0, 0, 0, 0, 0],
                    "at_end": [0, 0, 0, 0, 0],
                    "sbgk_key_open": "EACCES",
                },
            },
            # Uncapped Root after the capped child exited: genuine absence, never an EACCES.
            literal_data_uncapped_after_oracle=["ABSENT", "ABSENT", "ABSENT"],
        )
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
    if calibration:
        if not _p6_activation_calibration_receipt_valid(
            report.get("calibration"), inputs, run, pid
        ):
            return failure
        expected.update(
            format="linux-gate.root-control.p6-native-activation-calibration.v1",
            case="p6-native-activation-calibration",
            calibration=report["calibration"],
            calibration_storage_retired=True,
        )
        for name in ("oracle_ast_sha256", "oracle_assertions", "oracle_wait_status"):
            expected.pop(name)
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


def _release_child_findings(
    child: object, uid: int, gid: int, *, groups: tuple[int, ...] = ()
) -> bool:
    if type(child) is not dict:
        return True
    if any(type(child.get(key)) is not int or child[key] <= 0 for key in ("pid", "start_ticks")):
        return True
    expected = {
        "pid": child["pid"],
        "start_ticks": child["start_ticks"],
        "uid": [uid] * 4,
        "gid": [gid] * 4,
        "groups": list(groups),
        "caps": dict.fromkeys(("CapInh", "CapPrm", "CapEff", "CapBnd", "CapAmb"), 0),
        "no_new_privs": True,
        "wait_status": 0,
    }
    return _role_canonical(child) != _role_canonical(expected)


def _release_reply_findings(
    reply: object,
    digest: str,
    *,
    reason: str = "SCHEMA_EXPORTS_UNAVAILABLE",
    versions: dict[str, int] | None = None,
) -> bool:
    if type(reply) is not dict or set(reply) != {
        "format",
        "request_id",
        "operation",
        "candidate",
        "bundle_sha256",
        "state",
        "reason",
        "observation",
    }:
        return True
    if (
        type(reply["request_id"]) is not str
        or re.fullmatch(r"[0-9a-f]{32}", reply["request_id"]) is None
        or type(reply["candidate"]) is not str
        or re.fullmatch(r"stage-[0-9a-f]{32}", reply["candidate"]) is None
    ):
        return True
    observed = reply["observation"]
    if type(observed) is not dict or set(observed) != {
        "bundle_sha256",
        "image",
        "target",
        "python_sha256",
        "live_authorized",
        "schemas",
        "reason",
    }:
        return True
    if (
        type(observed["python_sha256"]) is not str
        or re.fullmatch(r"[0-9a-f]{64}", observed["python_sha256"]) is None
        or (
            observed["live_authorized"] is not None
            and type(observed["live_authorized"]) is not bool
        )
    ):
        return True
    expected = {
        "format": "trader.native-release.v1",
        "request_id": reply["request_id"],
        "operation": "observe",
        "candidate": reply["candidate"],
        "bundle_sha256": digest,
        "state": "PASS" if versions is not None else "HOLD",
        "reason": reason,
        "observation": {
            "bundle_sha256": digest,
            "image": "0.2.1",
            "target": {"python": "cp314", "platform": "manylinux_2_41_aarch64"},
            "python_sha256": observed["python_sha256"],
            "live_authorized": False if versions is not None else observed["live_authorized"],
            "schemas": versions,
            "reason": reason,
        },
    }
    return _role_canonical(reply) != _role_canonical(expected)


def _release_inputs_refused(inputs: Mapping[str, Any]) -> bool:
    source_pins = inputs.get("root_control_source")
    return (
        type(inputs.get("source_files")) is not int
        or inputs["source_files"] <= 0
        or type(inputs.get("head")) is not str
        or re.fullmatch(r"[0-9a-f]{40}", inputs["head"]) is None
        or type(inputs.get("source_sha256")) is not str
        or re.fullmatch(r"[0-9a-f]{64}", inputs["source_sha256"]) is None
        or type(source_pins) is not dict
        or set(source_pins) != {"linux_gate.py", "linux_si9_root_control.py"}
        or any(
            type(pin) is not str or re.fullmatch(r"[0-9a-f]{64}", pin) is None
            for pin in source_pins.values()
        )
    )


def _brain_cli_image_refused(child: object) -> bool:
    if type(child) is not dict or any(
        type(child.get(key)) is not int or child[key] <= 0 for key in ("pid", "start_ticks")
    ):
        return True
    return _role_canonical(child) != _role_canonical(
        {
            "pid": child["pid"],
            "start_ticks": child["start_ticks"],
            "uid": [0] * 4,
            "wait_status": 0,
            "eof": True,
            "reaped": True,
        }
    )


def _brain_cli_reply_refused(reply: object, request_id: str, status: str, tree: str) -> bool:
    if type(reply) is not dict or type(reply.get("observation")) is not dict:
        return True
    observed = reply["observation"]
    digest = observed.get("tar_sha256")
    if type(digest) is not str or re.fullmatch(r"[0-9a-f]{64}", digest) is None:
        return True
    expected = {
        "format": "trader.native-release.v1",
        "request_id": request_id,
        "operation": "cli-install",
        "provider": "claude_cli",
        "version": "2.1.292",
        "state": "PASS",
        "reason": status,
        "observation": {
            "status": status,
            "provider": "claude_cli",
            "version": "2.1.292",
            "target_root": "/data/bin/claude_cli/2.1.292",
            "tar_sha256": digest,
            "installed_tree_format": "brain.cli.tree.v1",
            "installed_tree_sha256": tree,
            "installed_tree_measured": True,
            "activated": False,
            "executed": False,
        },
    }
    return _role_canonical(reply) != _role_canonical(expected)


def _brain_cli_native_findings(  # noqa: PLR0911 -- Each closed native relation has an explicit refusal.
    result: Mapping[str, Any], inputs: Mapping[str, Any], run: str, *, approved: bool = False
) -> list[str]:
    """Shared actual lifecycle; the approved variant retains the original production pin."""
    failure = ["the closed brain CLI component did not provide exact native evidence"]
    report = result.get("root_control")
    if (
        type(report) is not dict
        or result.get("complete") is not True
        or _release_inputs_refused(inputs)
        or (
            approved
            and inputs.get("approved_vendor_bundle")
            != {
                "file": _BRAIN_APPROVED_LEAF,
                "size": _BRAIN_APPROVED_BYTES,
                "sha256": _BRAIN_APPROVED_SHA256,
            }
        )
    ):
        return failure
    pid = report.get("root_pid")
    if type(pid) is not int or pid <= 0:
        return failure
    hash_fields = (
        "original_installer_sha256",
        "artifact_sha256",
        "installed_tree_sha256",
        *(
            ("installed_installer_sha256", "tar_sha256", "context_sha256")
            if approved
            else ("derived_installer_sha256", "fixture_tar_sha256", "fixture_context_sha256")
        ),
    )
    for name in hash_fields:
        if type(report.get(name)) is not str or re.fullmatch(r"[0-9a-f]{64}", report[name]) is None:
            return failure
    if (
        report["original_installer_sha256"] != inputs.get("original_installer_sha256")
        or (
            approved and report["installed_installer_sha256"] != report["original_installer_sha256"]
        )
        or (
            not approved
            and report["derived_installer_sha256"] == report["original_installer_sha256"]
        )
    ):
        return failure
    tar_key = "tar_sha256" if approved else "fixture_tar_sha256"
    consumers, images, replies = (
        report.get(name) for name in ("consumer_children", "image_children", "root_replies")
    )
    if any(
        type(rows) is not list or len(rows) != _BRAIN_CLI_RUN_COUNT
        for rows in (consumers, images, replies)
    ):
        return failure
    consumers = cast("list[Any]", consumers)
    images = cast("list[Any]", images)
    replies = cast("list[Any]", replies)
    if (
        _release_child_findings(report.get("baseline_consumer"), 1003, 1004)
        or any(_release_child_findings(child, 1003, 1004) for child in consumers)
        or any(_brain_cli_image_refused(child) for child in images)
    ):
        return failure
    if (images[0]["pid"], images[0]["start_ticks"]) == (images[1]["pid"], images[1]["start_ticks"]):
        return failure
    if (
        _brain_cli_reply_refused(
            replies[0], "a" * 32, "CLI_TREE_INSTALLED", report["installed_tree_sha256"]
        )
        or _brain_cli_reply_refused(
            replies[1], "b" * 32, "CLI_TREE_ALREADY_INSTALLED", report["installed_tree_sha256"]
        )
        or replies[0]["observation"]["tar_sha256"] != report[tar_key]
        or replies[1]["observation"]["tar_sha256"] != report[tar_key]
    ):
        return failure
    expected = {
        "format": (
            "linux-gate.root-control.brain-cli-approved-installed.v1"
            if approved
            else "linux-gate.root-control.brain-cli-installed.v1"
        ),
        "case": BRAIN_CLI_APPROVED_NATIVE_CASE if approved else BRAIN_CLI_NATIVE_CASE,
        "root_uid": [0, 0, 0],
        "root_gid": [0, 0, 0],
        "root_pid": pid,
        "machine": "aarch64",
        "python_version": "3.14.8",
        "source_head": inputs.get("head"),
        "source_sha256": inputs.get("source_sha256"),
        "source_files": inputs.get("source_files"),
        "source_before_after_held": True,
        **{name: report[name] for name in hash_fields},
        **(
            {
                "actual_approved_vendor": True,
                "approval_data_overridden": False,
                "namespace_test_only": True,
                "bundle_bytes": _BRAIN_APPROVED_BYTES,
                "bundle_sha256": _BRAIN_APPROVED_SHA256,
                "tar_bytes": 250_808_320,
                "tar_sha256": _BRAIN_APPROVED_TAR_SHA256,
                "artifact_bytes": 250_798_072,
                "artifact_sha256": _BRAIN_APPROVED_ARTIFACT_SHA256,
                "installed_tree_sha256": _BRAIN_APPROVED_TREE_SHA256,
            }
            if approved
            else {
                "fixture_approval_only": True,
                "fixture_artifact_bytes": 128,
                "approval_row_replacements": 1,
            }
        ),
        "root_replies": replies,
        "consumer_children": consumers,
        "image_children": images,
        "baseline_unbound": {"stage": "unbound", "first": {"accepted": False}},
        "baseline_consumer": report["baseline_consumer"],
        "duplicate_same_job": True,
        "restart_without_install": True,
        "physical_tree_unchanged": True,
        "foreign_operations_refused": True,
        "cleanup": "COMPLETE",
        "removed_prefixes": [
            "/scratch/"
            + (BRAIN_CLI_APPROVED_NATIVE_CASE if approved else BRAIN_CLI_NATIVE_CASE)
            + "-"
            + validate_root_role_run(run)[-32:],
            "/data/bin",
            "/data/releases",
            "/run/trader-vps",
            "/opt/trader",
            "/usr/local/lib/python3.14/site-packages/deploy",
            "/usr/local/lib/trader-vps",
        ],
        "production_release_accepted": False,
        "tree_pin_published": False,
        "activated": False,
        "executed": False,
        "phase_accepted": False,
    }
    # Resource availability is diagnostic; a missing/failed sample never changes qualification.
    if "resource_observations" in report:
        expected["resource_observations"] = report["resource_observations"]
    steps = {
        name: {
            "exit": 0,
            **({"files": inputs.get("source_files")} if name != "root-control" else {}),
        }
        for name in ("snapshot", "root-control", "snapshot-after")
    }
    if (
        _role_canonical(report) != _role_canonical(expected)
        or _role_canonical(result.get("steps", {})) != _role_canonical(steps)
        or result.get("root_control_source") != inputs.get("root_control_source")
        or result.get("machine") != ROUTER_MACHINE
    ):
        return failure
    return []


def _brain_composed_worker_refused(child: object, role: str, uid: int) -> bool:
    if type(child) is not dict or any(
        type(child.get(key)) is not int or child[key] <= 0 for key in ("pid", "start_ticks")
    ):
        return True
    return _role_canonical(child) != _role_canonical(
        {
            "role": role,
            "pid": child["pid"],
            "start_ticks": child["start_ticks"],
            "uid": [uid] * 4,
            "gid": [uid] * 4,
            "groups": [1110],
            "caps": dict.fromkeys(("CapInh", "CapPrm", "CapEff", "CapBnd", "CapAmb"), 0),
            "no_new_privs": True,
            "wait_status": 0,
        }
    )


def _brain_composed_observation_refused(value: object, *, status: bool = False) -> bool:  # noqa: PLR0911 -- Separate fixed STATUS argv from original decision lockdown grammar.
    if type(value) is not dict or set(value) != {
        "pid",
        "pgid",
        "sid",
        "fds",
        "cwd_empty",
        "argv",
        "env_names",
        "stdin_sha256",
    }:
        return True
    pid = value["pid"]
    argv = value["argv"]
    if (
        type(pid) is not int
        or pid <= 0
        or any(type(value[name]) is not int or value[name] != pid for name in ("pgid", "sid"))
        or value["fds"] != [0, 1, 2]
        or any(type(fd) is not int for fd in value["fds"])
        or value["cwd_empty"] is not True
        or value["env_names"] != _BRAIN_COMPOSED_ENV_NAMES
        or type(value["stdin_sha256"]) is not str
        or re.fullmatch(r"[0-9a-f]{64}", value["stdin_sha256"]) is None
        or type(argv) is not list
        or not argv
        or len(argv) > _BRAIN_COMPOSED_ARG_COUNT_CAP
        or any(type(item) is not str or len(item) > 512 * 1024 for item in argv)
    ):
        return True
    if status:
        return (
            argv != ["auth", "status"] or value["stdin_sha256"] != hashlib.sha256(b"").hexdigest()
        )
    forbidden = {"--bare", "--yolo", "--dangerously-skip-permissions", "setup-token"}
    if forbidden.intersection(argv):
        return True
    for option, expected in (("--tools", ""), ("--disallowedTools", "mcp__*")):
        if argv.count(option) != 1 or argv[-1] == option:
            return True
        if argv[argv.index(option) + 1] != expected:
            return True
    return False


def _brain_composed_readings_refused(value: object) -> bool:
    return (
        type(value) is not dict
        or set(value) != {"before_run_utc_ns", "after_run_utc_ns", "deadline_utc_ns"}
        or any(type(item) is not int or item <= 0 for item in value.values())
        or not value["before_run_utc_ns"] <= value["after_run_utc_ns"] <= value["deadline_utc_ns"]
    )


def _brain_composed_runner_refused(value: object, scenario: str) -> bool:  # noqa: PLR0911 -- Finite external DATA, including real admission vs CLI returns.
    if type(value) is not dict or _brain_composed_readings_refused(value.get("clock")):
        return True
    common = {"result_type", "reason", "detail_code", "clock"}
    if value.get("result_type") == "AdmissionRefusal":
        return set(value) != common or (value.get("reason"), value.get("detail_code")) != {
            "S12": ("PROV.VERSION_MISMATCH", "response_version"),
            "S16": ("PROV.MODEL_REJECTED", "model_scope"),
            "S22": ("PROV.SPAWN_FAILED", "spawn_failed"),
        }.get(scenario)
    reason, detail, exit_code, number = _BRAIN_COMPOSED_EXPECTATIONS[scenario]
    if scenario == "S19":
        detail = "core_cancelled"  # Original InvocationSession cancellation producer.
    if (
        set(value)
        != common
        | {
            "outcome",
            "exit_code",
            "signal",
            "lockdown_ok",
            "output_sha256",
            "quota_until_utc_ns",
            "started_utc_ns",
            "received_utc_ns",
            "latency_ms",
        }
        or value.get("result_type") != "BrainCallResult"
        or value.get("outcome") != ("OK" if reason is None else "ABSTAIN")
        or value.get("reason") != reason
        or value.get("detail_code") != detail
        or value.get("lockdown_ok") is not (scenario != "S09")
        or value.get("output_sha256")
        != (_BRAIN_COMPOSED_ANSWER_SHA256 if scenario == "S01" else None)
    ):
        return True
    reads = value["clock"]
    quota = None
    if scenario == "S13":
        reset = _BRAIN_COMPOSED_CAPTURED_RESET_NS
        if reads["before_run_utc_ns"] < reset <= reads["after_run_utc_ns"]:
            return True
        quota = None if reset <= reads["before_run_utc_ns"] else reset
    if value["quota_until_utc_ns"] != quota or (
        value["quota_until_utc_ns"] is not None and type(value["quota_until_utc_ns"]) is not int
    ):
        return True
    if (
        any(
            type(value[name]) is not int
            for name in ("started_utc_ns", "received_utc_ns", "latency_ms")
        )
        or not reads["before_run_utc_ns"]
        <= value["started_utc_ns"]
        <= value["received_utc_ns"]
        <= reads["after_run_utc_ns"]
        or value["latency_ms"] != (value["received_utc_ns"] - value["started_utc_ns"]) // 1_000_000
    ):
        return True
    if scenario == "S19":
        return value["exit_code"] is not None or value["signal"] is not None
    if scenario not in {"S09", "S18", "S20", "S21"}:
        return (
            value["exit_code"] != exit_code
            or value["signal"] != number
            or (exit_code is not None and type(value["exit_code"]) is not int)
            or (number is not None and type(value["signal"]) is not int)
        )
    return not (
        (
            type(value["exit_code"]) is int
            and 0 <= value["exit_code"] <= _BRAIN_COMPOSED_MAX_EXIT
            and value["signal"] is None
        )
        or (
            value["exit_code"] is None
            and type(value["signal"]) is int
            and 1 <= value["signal"] <= _BRAIN_COMPOSED_MAX_SIGNAL
        )
    )


def _brain_composed_image_exit_refused(  # noqa: PLR0911 -- Actual STATUS/Core cancel/process outcomes have distinct contracts.
    value: object, runner: Mapping[str, object], scenario: str
) -> bool:
    if (
        type(value) is not dict
        or set(value) != {"reason", "wait_status", "peak_rss_bytes", "cleanup", "protocol_version"}
        or value["cleanup"] != "COMPLETE"
        or type(value["protocol_version"]) is not int
        or value["protocol_version"] != 1
        or type(value["peak_rss_bytes"]) is not int
        or value["peak_rss_bytes"] < 0
        or type(value["wait_status"]) is not int
        or not 0 <= value["wait_status"] <= _BRAIN_COMPOSED_MAX_WAIT_STATUS
        or type(value["reason"]) is not str
        or value["reason"]
        not in {
            "S09": {"EXITED", "CANCELLED"},
            "S18": {"TIMEOUT"},
            "S19": {"CANCELLED"},
            "S20": {"RSS_LIMIT"},
            "S21": {"CANCELLED"},
            "CONTROL_STDERR_10MIB": {"CANCELLED", "EXITED"},
        }.get(scenario, {"EXITED"})
    ):
        return True
    try:
        ended = os.waitstatus_to_exitcode(value["wait_status"])
    except ValueError:
        return True
    if scenario in {"S11", "S25"}:
        return ended != _BRAIN_COMPOSED_EXPECTATIONS[scenario][2]
    if runner["result_type"] == "AdmissionRefusal":
        return scenario != "S12" or ended != 0
    if scenario == "S19":
        return False  # Core's genuine local cancellation result intentionally has no CLI end.
    if scenario == "S20" and value["peak_rss_bytes"] <= _BRAIN_COMPOSED_RSS_CAP_BYTES:
        return True
    exit_code, number = runner["exit_code"], runner["signal"]
    if type(exit_code) is int and number is None:
        expected = exit_code
    elif exit_code is None and type(number) is int:
        expected = -number
    else:
        return True
    return ended != expected


def _brain_composed_status_refused(value: object, scenario: str) -> bool:
    if type(value) is not dict or set(value) != {"result_type", "report", "clock"}:
        return True
    if value["result_type"] != "AccountStatusReportV1":
        return True
    report, reads = value["report"], value["clock"]
    return bool(
        type(report) is not dict
        or set(report)
        != {
            "operation_version",
            "session_id",
            "operation_id",
            "context_sha256",
            "provider_id",
            "account_id",
            "installed",
            "cli_version",
            "tree_sha256",
            "version_ok",
            "signed_in",
            "auth_method",
            "reason",
            "observed_utc_ns",
        }
        or type(reads) is not dict
        or (set(reads) != {"before_run_utc_ns", "after_run_utc_ns"})
        or any(type(item) is not int or item <= 0 for item in reads.values())
        or (
            not 0
            <= reads["after_run_utc_ns"] - reads["before_run_utc_ns"]
            <= _BRAIN_COMPOSED_FUNCTIONAL_WAIT_NS
        )
        or (type(report["observed_utc_ns"]) is not int)
        or (
            not reads["before_run_utc_ns"] <= report["observed_utc_ns"] <= reads["after_run_utc_ns"]
        )
        or (type(report["operation_version"]) is not int)
        or (report["operation_version"] != 1)
        or (report["provider_id"] != "claude_cli")
        or (report["cli_version"] != "2.1.292")
        or (report["installed"] is not True)
        or (report["version_ok"] is not True)
        or (report["signed_in"] is not (scenario == "S25"))
        or (report["auth_method"] != ("api_key" if scenario == "S25" else "none"))
        or (report["reason"] != _BRAIN_COMPOSED_EXPECTATIONS[scenario][0])
        or any(
            type(report[name]) is not str or re.fullmatch("[0-9a-f]{64}", report[name]) is None
            for name in ("tree_sha256", "operation_id", "context_sha256")
        )
        or (type(report["account_id"]) is not str)
        or (re.fullmatch("acc_[0-9A-HJKMNP-TV-Z]{26}", report["account_id"]) is None)
        or (type(report["session_id"]) is not str)
        or (re.fullmatch("sgn_[0-9A-HJKMNP-TV-Z]{26}", report["session_id"]) is None)
    )


def _brain_composed_exec_failure_refused(value: object) -> bool:
    if (
        type(value) is not dict
        or set(value)
        != {"result_type", "pid", "wait_status", "peak_rss_bytes", "cleanup", "notice_sequence"}
        or value["result_type"] != "SpawnFailedError"
        or value["cleanup"] != "COMPLETE"
        or value["notice_sequence"] != "READY_THEN_EXEC_FAILED"
        or type(value["pid"]) is not int
        or value["pid"] <= 0
        or type(value["peak_rss_bytes"]) is not int
        or value["peak_rss_bytes"] < 0
        or type(value["wait_status"]) is not int
        or not 0 <= value["wait_status"] <= _BRAIN_COMPOSED_MAX_WAIT_STATUS
    ):
        return True
    try:
        return os.waitstatus_to_exitcode(value["wait_status"]) == 0
    except ValueError:
        return True


def _brain_composed_memory_refused(value: object) -> bool:
    names = {
        "before_mono_ns",
        "after_mono_ns",
        "cgroup_limit_bytes",
        "cgroup_current_bytes",
        "mem_available_bytes",
        "declared_test2_budget_bytes",
        "allocation_bytes",
        "original_rss_cap_bytes",
        "headroom_bytes",
        "cgroup_limit_path",
    }
    if type(value) is not dict or set(value) != names:
        return True
    if any(
        type(value[name]) is not int or value[name] < 0 for name in names - {"cgroup_limit_path"}
    ):
        return True
    return bool(
        value["before_mono_ns"] > value["after_mono_ns"]
        or value["allocation_bytes"] != _BRAIN_COMPOSED_RSS_ALLOCATION_BYTES
        or value["original_rss_cap_bytes"] != _BRAIN_COMPOSED_RSS_CAP_BYTES
        or value["declared_test2_budget_bytes"] != 4 * 1024 * 1024 * 1024
        or value["headroom_bytes"] != 1024 * 1024 * 1024
        or value["cgroup_current_bytes"] + value["allocation_bytes"] + value["headroom_bytes"]
        >= min(value["cgroup_limit_bytes"], value["declared_test2_budget_bytes"])
        or value["allocation_bytes"] + value["headroom_bytes"] >= value["mem_available_bytes"]
        or value["cgroup_limit_path"]
        not in ("/sys/fs/cgroup/memory.max", "/sys/fs/cgroup/memory/memory.limit_in_bytes")
    )


def _brain_composed_cancel_refused(
    value: object, runner: object, children: list[dict[str, Any]], observation: dict[str, Any]
) -> bool:
    if (
        type(value) is not dict
        or set(value)
        != {
            "result",
            "full_result",
            "runner_peer_pid",
            "runner_peer_uid",
            "runner_peer_gid",
            "runner_link_peer",
            "cli_ready_pid",
            "hello_echo_sha256",
            "invoke_sha256",
            "cancel_sha256",
            "result_frame_sha256",
            "synthetic_Core_dispatch_DATA_only",
        }
        or value["result"] != runner
        or value["runner_peer_pid"] != children[-1]["pid"]
        or type(value["runner_peer_pid"]) is not int
        or type(value["runner_peer_uid"]) is not int
        or value["runner_peer_uid"] != _BRAIN_COMPOSED_RUNNER_UID
        or type(value["runner_peer_gid"]) is not int
        or value["runner_peer_gid"] != _BRAIN_COMPOSED_RUNNER_UID
        or value["runner_link_peer"] != {"pid": children[1]["pid"], "uid": 1001, "gid": 1001}
        or value["cli_ready_pid"] != observation["pid"]
        or type(value["cli_ready_pid"]) is not int
        or value["synthetic_Core_dispatch_DATA_only"] is not True
        or any(
            type(value[name]) is not str or re.fullmatch(r"[0-9a-f]{64}", value[name]) is None
            for name in (
                "hello_echo_sha256",
                "invoke_sha256",
                "cancel_sha256",
                "result_frame_sha256",
            )
        )
    ):
        return True
    full = value["full_result"]
    if type(full) is not dict or set(full) != {
        "request_id",
        "outcome",
        "reason",
        "detail_code",
        "provider_id",
        "account_id",
        "model",
        "model_reported",
        "cli_version",
        "output_json",
        "output_sha256",
        "started_utc_ns",
        "received_utc_ns",
        "latency_ms",
        "usage",
        "exit_code",
        "signal",
        "stderr_sha256",
        "quota_until_utc_ns",
        "lockdown_ok",
    }:
        return True
    return any(
        full.get(name) != expected
        for name, expected in {
            "reason": "PROV.CANCELLED",
            "detail_code": "core_cancelled",
            "exit_code": None,
            "signal": None,
            "output_json": None,
            "output_sha256": None,
            "outcome": "ABSTAIN",
        }.items()
    )


def _brain_composed_surface_read_refused(
    value: object, surface: str, case: Mapping[str, Any], root_pid: int
) -> bool:
    """Bind one real-read observation to an existing native process witness."""
    if type(value) is not dict or set(value) != {
        "reader_pid",
        "reader_uid",
        "source_pid",
        "started_mono_ns",
        "finished_mono_ns",
        "sha256",
        "bytes",
        "hits",
    }:
        return True
    if (
        any(
            type(value[name]) is not int or value[name] <= 0
            for name in ("reader_pid", "source_pid", "started_mono_ns", "finished_mono_ns")
        )
        or type(value["reader_uid"]) is not int
        or value["reader_uid"] < 0
        or type(value["hits"]) is not int
        or value["hits"] < 0
        or type(value["bytes"]) is not int
        or not 0 <= value["bytes"] <= _BRAIN_COMPOSED_SURFACE_CAP
        or (value["bytes"] == 0 and not (surface == "stdin" and case["scenario"] in {"S11", "S25"}))
        or value["finished_mono_ns"] < value["started_mono_ns"]
        or type(value["sha256"]) is not str
        or re.fullmatch(r"[0-9a-f]{64}", value["sha256"]) is None
    ):
        return True
    if (
        surface == "stdin"
        and case["scenario"] in {"S11", "S25"}
        and (value["bytes"] != 0 or value["sha256"] != hashlib.sha256(b"").hexdigest())
    ):
        return True
    if surface in {"argv", "env", "stdin", "cwd"}:
        return (value["reader_pid"], value["reader_uid"], value["source_pid"]) != (
            case["observation"]["pid"],
            1101,
            case["observation"]["pid"],
        )
    if surface == "results":
        runner_pid = next(child["pid"] for child in case["workers"] if child["role"] == "runner")
        expected = {(runner_pid, 1131, runner_pid)}
        if case["scenario"] == "S19":
            core_pid = next(
                child["pid"] for child in case["workers"] if child["role"] == "core-cancel"
            )
            expected.add((core_pid, 1001, core_pid))
        return (value["reader_pid"], value["reader_uid"], value["source_pid"]) not in expected
    return (
        value["reader_pid"] != root_pid
        or value["reader_uid"] != 0
        or value["source_pid"]
        not in {
            case["security"]["proc_probe"]["attacker"]["pid"],
            *(child["pid"] for child in case["workers"]),
            *(() if case["scenario"] == "S16" else (root_pid,)),
        }
    )


def _brain_composed_surface_sources_refused(
    reads: list[dict[str, Any]], surface: str, case: Mapping[str, Any], root_pid: int
) -> bool:
    """Require every actual writer/reader exactly once; absence is never a clean scan."""
    if surface == "logs":
        sources = {
            case["security"]["proc_probe"]["attacker"]["pid"],
            *(child["pid"] for child in case["workers"]),
            *(() if case["scenario"] == "S16" else (root_pid,)),
        }
        return len(reads) != len(sources) or {row["source_pid"] for row in reads} != sources
    if surface == "results":
        sources = {
            (child["pid"], 1131 if child["role"] == "runner" else 1001, child["pid"])
            for child in case["workers"]
            if child["role"] in {"runner", "core-cancel"}
        }
        return (
            len(reads) != len(sources)
            or {(row["reader_pid"], row["reader_uid"], row["source_pid"]) for row in reads}
            != sources
        )
    return len(reads) != 1


def _brain_composed_poison_refused(value: object, case: Mapping[str, Any], root_pid: int) -> bool:  # noqa: PLR0911 -- Original fixed parser/loader boundary.
    """External scalar receipt of searches over actual fixture surfaces, never secret data."""
    if type(value) is not dict or set(value) != {
        "names",
        "canary_sha256",
        "surface_sha256",
        "surface_bytes",
        "canary_hits",
        "scan_started_mono_ns",
        "scan_finished_mono_ns",
        "surface_reads",
        "unobserved_surfaces",
    }:
        return True
    unobserved = (
        ["argv", "env", "stdin", "cwd"]
        if case["scenario"] in {"S16", "S22", "SIGNIN_TTL", *_B6_SIGNIN_SCENARIOS}
        else []
    )
    if value["unobserved_surfaces"] != unobserved:
        return True
    surfaces = tuple(name for name in _BRAIN_COMPOSED_LEAK_SURFACES if name not in unobserved)
    if (
        value["names"] != list(_BRAIN_COMPOSED_POISON_NAMES)
        or value["canary_sha256"]
        != {
            name: hashlib.sha256(f"P7_B6_PUBLIC_CANARY_{index:03d}".encode("ascii")).hexdigest()
            for index, name in enumerate(_BRAIN_COMPOSED_POISON_NAMES)
        }
        or any(
            type(value[name]) is not int or value[name] <= 0
            for name in ("scan_started_mono_ns", "scan_finished_mono_ns")
        )
        or value["scan_finished_mono_ns"] < value["scan_started_mono_ns"]
    ):
        return True
    for surface_field in ("surface_sha256", "surface_bytes", "canary_hits", "surface_reads"):
        if type(value[surface_field]) is not dict or set(value[surface_field]) != set(surfaces):
            return True
    observed = []
    for surface in surfaces:
        reads = value["surface_reads"][surface]
        if type(reads) is not list or not 0 < len(reads) <= _BRAIN_COMPOSED_SURFACE_READ_CAP:
            return True
        if any(_brain_composed_surface_read_refused(row, surface, case, root_pid) for row in reads):
            return True
        if _brain_composed_surface_sources_refused(reads, surface, case, root_pid):
            return True
        if surface == "stdin" and reads[0]["sha256"] != case["observation"]["stdin_sha256"]:
            return True
        if (
            value["surface_sha256"][surface]
            != hashlib.sha256(_role_canonical({"reads": reads})).hexdigest()
            or type(value["surface_bytes"][surface]) is not int
            or value["surface_bytes"][surface] != sum(row["bytes"] for row in reads)
            or value["surface_bytes"][surface] > _BRAIN_COMPOSED_SURFACE_CAP
            or type(value["canary_hits"][surface]) is not int
            or value["canary_hits"][surface] != sum(row["hits"] for row in reads)
            or value["canary_hits"][surface] != 0
        ):
            return True
        observed.extend(reads)
    return bool(
        value["scan_started_mono_ns"] != min(row["started_mono_ns"] for row in observed)
        or value["scan_finished_mono_ns"] != max(row["finished_mono_ns"] for row in observed)
    )


def _brain_composed_target_checks_refused(
    checks: object, probe: Mapping[str, Any], case: Mapping[str, Any], root_pid: int
) -> bool:
    """Require the two real parent/birth/pidfd metadata reads bracketing the opens."""
    if type(checks) is not list or len(checks) != _BRAIN_COMPOSED_PROC_ATTEMPT_COUNT:
        return True
    runner = next(child for child in case["workers"] if child["role"] == "runner")
    for row in checks:
        if type(row) is not dict or set(row) != {
            "reader_pid",
            "reader_uid",
            "target_pid",
            "parent_pid",
            "start_ticks",
            "pidfd_ready",
            "started_mono_ns",
            "finished_mono_ns",
        }:
            return True
        if (
            any(
                type(row[name]) is not int or row[name] <= 0
                for name in (
                    "reader_pid",
                    "target_pid",
                    "parent_pid",
                    "start_ticks",
                    "started_mono_ns",
                    "finished_mono_ns",
                )
            )
            or type(row["reader_uid"]) is not int
            or row["reader_uid"] != 0
            or row["reader_pid"] != root_pid
            or row["parent_pid"] != root_pid
            or row["target_pid"] != runner["pid"]
            or row["start_ticks"] != runner["start_ticks"]
            or row["pidfd_ready"] is not False
        ):
            return True
    return not (
        probe["target_guarded_mono_ns"]
        <= checks[0]["started_mono_ns"]
        <= checks[0]["finished_mono_ns"]
        <= probe["started_mono_ns"]
        <= probe["finished_mono_ns"]
        <= checks[1]["started_mono_ns"]
        <= checks[1]["finished_mono_ns"]
    )


def _brain_composed_proc_refused(value: object, case: Mapping[str, Any], root_pid: int) -> bool:  # noqa: PLR0911 -- Original fixed parser/loader boundary.
    """Require open-time EACCES while the original guarded same-UID runner is alive."""
    if type(value) is not dict or set(value) != {
        "attacker",
        "target_pid",
        "target_start_ticks",
        "target_guarded_mono_ns",
        "target_alive_before",
        "target_alive_after",
        "started_mono_ns",
        "finished_mono_ns",
        "attempts",
        "target_checks",
    }:
        return True
    runner = next(child for child in case["workers"] if child["role"] == "runner")
    if (
        _brain_composed_worker_refused(value["attacker"], "proc-attacker", 1131)
        or value["target_pid"] != runner["pid"]
        or type(value["target_pid"]) is not int
        or value["target_start_ticks"] != runner["start_ticks"]
        or type(value["target_start_ticks"]) is not int
        or value["target_alive_before"] is not True
        or value["target_alive_after"] is not True
        or any(
            type(value[name]) is not int or value[name] <= 0
            for name in ("target_guarded_mono_ns", "started_mono_ns", "finished_mono_ns")
        )
        or not value["target_guarded_mono_ns"]
        <= value["started_mono_ns"]
        <= value["finished_mono_ns"]
    ):
        return True
    if _brain_composed_target_checks_refused(value["target_checks"], value, case, root_pid):
        return True
    attacker = value["attacker"]
    occupied = {root_pid, *(child["pid"] for child in case["workers"])}
    if "observation" in case:
        occupied.add(case["observation"]["pid"])
    elif "exec_failure" in case:
        occupied.add(case["exec_failure"]["pid"])
    if attacker["pid"] in occupied:
        return True
    attempts = value["attempts"]
    if type(attempts) is not list or len(attempts) != _BRAIN_COMPOSED_PROC_ATTEMPT_COUNT:
        return True
    for attempt, name in zip(attempts, ("environ", "mem"), strict=True):
        if type(attempt) is not dict or set(attempt) != {
            "name",
            "opened",
            "errno",
            "bytes_read",
            "started_mono_ns",
            "finished_mono_ns",
        }:
            return True
        if (
            attempt["name"] != name
            or attempt["opened"] is not False
            or type(attempt["errno"]) is not int
            or attempt["errno"] != errno.EACCES
            or type(attempt["bytes_read"]) is not int
            or attempt["bytes_read"] != 0
            or any(
                type(attempt[stamp]) is not int for stamp in ("started_mono_ns", "finished_mono_ns")
            )
            or not value["started_mono_ns"]
            <= attempt["started_mono_ns"]
            <= attempt["finished_mono_ns"]
            <= value["finished_mono_ns"]
        ):
            return True
    return False


def _brain_composed_security_refused(case: Mapping[str, Any], root_pid: int) -> bool:
    security = case["security"]
    return (
        type(security) is not dict
        or set(security) != {"poisoned_parent", "proc_probe"}
        or _brain_composed_proc_refused(security["proc_probe"], case, root_pid)
        or _brain_composed_poison_refused(security["poisoned_parent"], case, root_pid)
    )


_B6_NEGATIVE_FORMS: Final = ("absolute", "relative", "dir_fd")
_B6_AUDIT_READ_FLAGS: Final = 655360  # Linux O_RDONLY|O_NOFOLLOW|O_CLOEXEC.
_B6_SIGNIN_WORKERS: Final = 2
_B6_SIGNIN_MAX_EVENTS: Final = 8
_B6_CLI_UID: Final = 1101
_B6_SIGNIN_SCENARIOS: Final = ("SIGNIN_SUCCESS", "SIGNIN_DEVICE", "SIGNIN_PHISH", "SIGNIN_PASSWORD")


def _b6_credential_audit_refused(case: Mapping[str, Any], root_pid: int) -> bool:  # noqa: C901, PLR0911, PLR0912 -- External actual open/actor/clock relations.
    rows = case.get("credential_audit")
    actors = {
        child["role"]: (child["pid"], child["uid"][0])
        for child in case["workers"]
        if child["role"] in {"attestd", "runner"}
    }
    if case["scenario"] != "S16":
        actors["root"] = (root_pid, 0)
    operation = (
        "SIGN_IN"
        if case["scenario"] in (*_B6_SIGNIN_SCENARIOS, "SIGNIN_TTL")
        else ("STATUS" if case["scenario"] in {"S11", "S25"} else "CALL")
    )
    if type(rows) is not list or len(rows) != len(actors):
        return True
    observed: set[str] = set()
    for row in rows:
        if type(row) is not dict or set(row) != {
            "format",
            "actor",
            "pid",
            "uid",
            "operation",
            "negative_attempts",
            "product_open_attempts",
            "started_mono_ns",
            "finished_mono_ns",
            "credential_names",
            "relative_resolution",
            "provider_CLI_excluded_by_PID_and_exec",
        }:
            return True
        actor = row["actor"]
        if type(actor) is not str or actor not in actors or actor in observed:
            return True
        observed.add(actor)
        if (
            (row["pid"], row["uid"]) != actors[actor]
            or row["format"] != "B6.credential-audit.v1"
            or row["operation"] != operation
            or row["product_open_attempts"] != []
            or row["provider_CLI_excluded_by_PID_and_exec"] is not True
        ):
            return True
        if (
            row["relative_resolution"] != "DIR_FD_NOT_IN_AUDIT_ABI; credential-component matching"
            or type(row["credential_names"]) is not list
            or ".credentials.json" not in row["credential_names"]
        ):
            return True
        if (
            any(
                type(row[key]) is not int or row[key] <= 0
                for key in ("started_mono_ns", "finished_mono_ns")
            )
            or row["finished_mono_ns"] < row["started_mono_ns"]
        ):
            return True
        proofs = row["negative_attempts"]
        if type(proofs) is not list or len(proofs) != len(_B6_NEGATIVE_FORMS):
            return True
        last = 0
        for proof, form in zip(proofs, _B6_NEGATIVE_FORMS, strict=True):
            if (
                type(proof) is not dict
                or set(proof) != {"form", "event", "returned_fd", "bytes_read"}
                or proof["form"] != form
                or proof["returned_fd"] is not False
                or type(proof["bytes_read"]) is not int
                or proof["bytes_read"] != 0
            ):
                return True
            event = proof["event"]
            if type(event) is not dict or set(event) != {
                "phase",
                "actor",
                "pid",
                "uid",
                "thread_id",
                "read_mono_ns",
                "read_utc_ns",
                "credential_name",
                "path_form",
                "resolution",
                "path_sha256",
                "mode",
                "flags",
            }:
                return True
            if (
                any(event[key] != row[key] for key in ("actor", "pid", "uid"))
                or event["phase"] != "NEGATIVE_" + form.upper()
                or event["credential_name"] != ".credentials.json"
                or event["mode"] is not None
            ):
                return True
            if event["path_form"] != ("absolute" if form == "absolute" else "relative") or event[
                "resolution"
            ] != ("ABSOLUTE_LEXICAL" if form == "absolute" else "DIR_FD_NOT_IN_AUDIT_ABI"):
                return True
            if (
                type(event["flags"]) is not int
                or event["flags"] != _B6_AUDIT_READ_FLAGS
                or type(event["path_sha256"]) is not str
                or re.fullmatch(r"[0-9a-f]{64}", event["path_sha256"]) is None
            ):
                return True
            if (
                any(
                    type(event[key]) is not int or event[key] <= 0
                    for key in ("thread_id", "read_mono_ns", "read_utc_ns")
                )
                or not last < event["read_mono_ns"] <= row["started_mono_ns"]
            ):
                return True
            last = event["read_mono_ns"]
    return observed != set(actors)


def _b6_signin_case_refused(case: object, scenario: str, root_pid: int) -> bool:  # noqa: C901, PLR0911, PLR0912 -- Fixed actual sign-in receipt, no account-readiness claim.
    if (
        type(case) is not dict
        or set(case)
        != {
            "scenario",
            "runner",
            "workers",
            "security",
            "credential_audit",
            "image_exit",
            "observation",
            "signin_pty",
            "public_code_logs",
        }
        | ({"ttl_image_clock", "uid_group_absent_after"} if scenario == "SIGNIN_TTL" else set())
        or case["scenario"] != scenario
    ):
        return True
    children = case["workers"]
    if (
        type(children) is not list
        or len(children) != _B6_SIGNIN_WORKERS
        or any(
            _brain_composed_worker_refused(child, role, uid)
            for child, (role, uid) in zip(
                children, (("attestd", 1120), ("runner", 1131)), strict=True
            )
        )
    ):
        return True
    runner = case["runner"]
    terminal, reason = {
        "SIGNIN_SUCCESS": ("VERIFYING", None),
        "SIGNIN_DEVICE": ("VERIFYING", None),
        "SIGNIN_PHISH": ("FAILED", "URL_HOST_REFUSED"),
        "SIGNIN_PASSWORD": ("FAILED", "PASSWORD_PROMPT_REFUSED"),
        "SIGNIN_TTL": ("EXPIRED", "TTL"),
    }[scenario]
    if (
        type(runner) is not dict
        or set(runner)
        != {
            "result_type",
            "states",
            "terminal_state",
            "reason",
            "clock",
            "second_signin_refused",
            "canary_or_account_ready",
            "public_code_result",
        }
        or runner["result_type"] != "OriginalSignInRelay"
        or runner["terminal_state"] != terminal
        or runner["reason"] != reason
        or runner["canary_or_account_ready"] is not False
        or runner["second_signin_refused"] is not (terminal == "VERIFYING")
    ):
        return True
    if (
        type(runner["states"]) is not list
        or not _B6_SIGNIN_WORKERS <= len(runner["states"]) <= _B6_SIGNIN_MAX_EVENTS
        or runner["states"][0] != "STARTING"
        or runner["states"][-1] != terminal
        or any(
            state not in {"STARTING", "RUNNING", "WAITING_USER", terminal}
            for state in runner["states"]
        )
    ):
        return True
    clock = runner["clock"]
    if (
        type(clock) is not dict
        or set(clock)
        != (
            {"started_mono_ns", "finished_mono_ns", "before_run_utc_ns", "after_run_utc_ns"}
            | (
                {"subject_wait_started_mono_ns", "subject_wait_finished_mono_ns"}
                if scenario == "SIGNIN_TTL"
                else set()
            )
        )
        or any(type(value) is not int or value <= 0 for value in clock.values())
        or clock["finished_mono_ns"] < clock["started_mono_ns"]
        or clock["after_run_utc_ns"] < clock["before_run_utc_ns"]
    ):
        return True
    image = case["image_exit"]
    if (
        type(image) is not dict
        or set(image) != {"reason", "wait_status", "peak_rss_bytes", "cleanup", "protocol_version"}
        or image["cleanup"] != "COMPLETE"
        or image["protocol_version"] != 1
        or image["reason"]
        not in ({"CANCELLED", "TIMEOUT"} if scenario == "SIGNIN_TTL" else {"EXITED", "CANCELLED"})
        or type(image["wait_status"]) is not int
        or image["wait_status"] < 0
        or type(image["peak_rss_bytes"]) is not int
        or image["peak_rss_bytes"] < 0
    ):
        return True
    if terminal == "VERIFYING" and (image["reason"] != "EXITED" or image["wait_status"] != 0):
        return True
    seen = case["observation"]
    keys = {
        "scenario",
        "pid",
        "uid",
        "pgid",
        "sid",
        "tty",
        "size",
        "fds",
        "argv",
        "env_names",
        "cwd_empty",
        "echo_before",
        "echo_after",
        "input_bytes",
        "input_sha256",
    }
    if scenario == "SIGNIN_DEVICE":
        keys |= {"device_notice_bytes", "device_notice_sha256"}
    if scenario == "SIGNIN_TTL":
        keys |= {"ttl_child_pid", "ttl_child_pgid", "ttl_child_sid", "heartbeat_writes"}
    if (
        type(seen) is not dict
        or set(seen) != keys
        or seen["scenario"] != scenario
        or type(seen["pid"]) is not int
        or seen["pid"] <= 0
        or seen["pid"] != seen["pgid"]
        or seen["pid"] != seen["sid"]
        or seen["uid"] != _B6_CLI_UID
        or seen["tty"] != [True] * 3
        or seen["size"] != [50, 500]
        or seen["fds"] != [0, 1, 2]
        or seen["argv"] != ["auth", "login"]
        or seen["cwd_empty"] is not True
        or seen["echo_after"] is not False
    ):
        return True
    sent = b"1\rB6-public-code\r" if scenario == "SIGNIN_SUCCESS" else b""
    if seen["input_bytes"] != len(sent) or seen["input_sha256"] != hashlib.sha256(sent).hexdigest():
        return True
    if type(seen["echo_before"]) is not bool or seen["env_names"] != list(
        _BRAIN_COMPOSED_ENV_NAMES
    ):
        return True
    if scenario == "SIGNIN_DEVICE":
        latch = b"B6 PUBLIC DEVICE COMPLETION; NO ACCOUNT AUTHORITY\n"
        if (
            seen["device_notice_bytes"] != len(latch)
            or seen["device_notice_sha256"] != hashlib.sha256(latch).hexdigest()
        ):
            return True
    pty = case["signin_pty"]
    if type(pty) is not dict or set(pty) != {
        "actual_pty_writes",
        "raw_pty_bytes",
        "public_code_raw_pty_hits",
        "pty_closed",
        "wait_exit",
        "slot_at_start",
        "slot_after",
        "ring_zeroed",
        "session_forgotten",
        "actual_admission_codes",
    } | ({"ttl_subject"} if scenario == "SIGNIN_TTL" else set()):
        return True
    expected_writes = (
        [
            {"bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}
            for data in (b"1", b"\r", b"B6-public-code\r")
        ]
        if sent
        else []
    )
    if (
        pty["actual_pty_writes"] != expected_writes
        or type(pty["raw_pty_bytes"]) is not int
        or pty["raw_pty_bytes"] <= 0
        or pty["public_code_raw_pty_hits"] != 0
        or pty["pty_closed"] is not True
        or pty["slot_at_start"] != 1
        or pty["slot_after"] != 0
        or pty["ring_zeroed"] is not True
        or pty["session_forgotten"] is not True
        or pty["actual_admission_codes"] != (["SLOT_BUSY"] if terminal == "VERIFYING" else [])
    ):
        return True
    if _b6_credential_audit_refused(case, root_pid) or _brain_composed_security_refused(
        case, root_pid
    ):
        return True
    if scenario == "SIGNIN_TTL" and _b6_ttl_subject_refused(case):
        return True
    logs = case["public_code_logs"]
    sources = {
        root_pid,
        *(child["pid"] for child in children),
        case["security"]["proc_probe"]["attacker"]["pid"],
    }
    if (
        type(logs) is not list
        or len(logs) != len(sources)
        or {row.get("source_pid") for row in logs if type(row) is dict} != sources
    ):
        return True
    if (
        _brain_composed_surface_read_refused(
            runner["public_code_result"], "results", case, root_pid
        )
        or runner["public_code_result"]["hits"] != 0
    ):
        return True
    return any(
        _brain_composed_surface_read_refused(row, "logs", case, root_pid) or row["hits"] != 0
        for row in logs
    )


_B6_TTL_MS: Final = 900_000
_B6_IDLE_MS: Final = 600_000
_B6_FUNCTIONAL_WAIT_MS: Final = 30_000
_B6_NS_PER_MS: Final = 1_000_000
_B6_MAX_READ_WINDOWS: Final = 64
_B6_HEARTBEATS: Final = 16
_B6_SIGNALED_MASK: Final = 127
_B6_TTL_DISTINCT_PIDS: Final = 6


def _b6_ttl_subject_refused(case: Mapping[str, Any]) -> bool:  # noqa: PLR0911 -- Original fixed parser/loader boundary.
    subject = case["signin_pty"].get("ttl_subject")
    required = {
        "port_started_mono_ns",
        "port_returned_mono_ns",
        "read_windows",
        "close_started_mono_ns",
        "closed_mono_ns",
        "ttl_ms",
        "idle_ms",
        "clock",
    }
    if (
        type(subject) is not dict
        or set(subject) != required
        or subject["ttl_ms"] != _B6_TTL_MS
        or subject["idle_ms"] != _B6_IDLE_MS
        or subject["clock"] != "REAL_MONOTONIC"
        or case["uid_group_absent_after"] is not True
    ):
        return True
    clocks = (
        "port_started_mono_ns",
        "port_returned_mono_ns",
        "close_started_mono_ns",
        "closed_mono_ns",
    )
    if any(type(subject[key]) is not int or subject[key] <= 0 for key in clocks) or [
        subject[key] for key in clocks
    ] != sorted(subject[key] for key in clocks):
        return True
    runner = case["runner"]["clock"]
    ttl_ns = _B6_TTL_MS * _B6_NS_PER_MS
    idle_ns = _B6_IDLE_MS * _B6_NS_PER_MS
    functional_ns = _B6_FUNCTIONAL_WAIT_MS * _B6_NS_PER_MS
    if (
        not runner["started_mono_ns"]
        <= runner["subject_wait_started_mono_ns"]
        <= runner["subject_wait_finished_mono_ns"]
        <= runner["finished_mono_ns"]
        or runner["subject_wait_finished_mono_ns"] < runner["started_mono_ns"] + ttl_ns
    ):
        return True
    if (
        not runner["started_mono_ns"] + ttl_ns
        <= subject["close_started_mono_ns"]
        <= subject["port_started_mono_ns"] + ttl_ns + functional_ns
        or subject["closed_mono_ns"] - subject["close_started_mono_ns"] > functional_ns
    ):
        return True
    image = case["ttl_image_clock"]
    if (
        type(image) is not dict
        or set(image) != {"started_mono_ns", "finished_mono_ns"}
        or any(type(value) is not int or value <= 0 for value in image.values())
        or not image["started_mono_ns"]
        <= subject["port_returned_mono_ns"]
        <= subject["close_started_mono_ns"]
        <= image["finished_mono_ns"]
        or image["finished_mono_ns"] - subject["close_started_mono_ns"] > functional_ns
    ):
        return True
    reads = subject["read_windows"]
    if type(reads) is not list or not 1 < len(reads) <= _B6_MAX_READ_WINDOWS:
        return True
    previous = subject["port_returned_mono_ns"]
    for read in reads:
        if (
            type(read) is not dict
            or set(read) != {"started_mono_ns", "finished_mono_ns", "bytes"}
            or any(type(value) is not int or value <= 0 for value in read.values())
            or not previous
            <= read["started_mono_ns"]
            <= read["finished_mono_ns"]
            <= subject["close_started_mono_ns"]
            or read["finished_mono_ns"] - previous >= idle_ns
        ):
            return True
        previous = read["finished_mono_ns"]
    if subject["close_started_mono_ns"] - previous >= idle_ns:
        return True
    seen = case["observation"]
    if (
        type(seen["ttl_child_pid"]) is not int
        or seen["ttl_child_pid"] <= 0
        or seen["ttl_child_pid"] == seen["pid"]
        or seen["ttl_child_pgid"] != seen["pgid"]
        or seen["ttl_child_sid"] != seen["sid"]
        or type(seen["heartbeat_writes"]) is not int
        or not 1 <= seen["heartbeat_writes"] < _B6_HEARTBEATS
    ):
        return True
    status = case["image_exit"]["wait_status"]
    return (status & _B6_SIGNALED_MASK) not in {9, 15} or case["signin_pty"][
        "wait_exit"
    ] is not None


def brain_signin_ttl_native_findings(
    result: Mapping[str, Any], inputs: Mapping[str, Any], run: str
) -> list[str]:
    failure = ["the separate closed brain sign-in TTL subject lacks exact native evidence"]
    report = result.get("root_control")
    if (
        type(report) is not dict
        or result.get("complete") is not True
        or _release_inputs_refused(inputs)
        or result.get("machine") != ROUTER_MACHINE
        or result.get("root_control_source") != inputs.get("root_control_source")
        or type(report.get("root_pid")) is not int
        or report["root_pid"] <= 0
    ):
        return failure
    cases = report.get("signin_cases")
    if (
        type(cases) is not list
        or len(cases) != 1
        or _b6_signin_case_refused(cases[0], "SIGNIN_TTL", report["root_pid"])
    ):
        return failure
    window = report.get("data_window")
    if not _trade_portal_control_module().valid_data_window(window):
        return failure
    expected = {
        "format": "linux-gate.root-control.brain-b6-signin-ttl.v1",
        "case": BRAIN_SIGNIN_TTL_NATIVE_CASE,
        "root_uid": [0, 0, 0],
        "root_gid": [0, 0, 0],
        "root_pid": report["root_pid"],
        "machine": "aarch64",
        "python_version": "3.14.8",
        "source_head": inputs["head"],
        "source_sha256": inputs["source_sha256"],
        "source_files": inputs["source_files"],
        "source_before_after_held": True,
        "scenarios": [],
        "cases": [],
        "signin_scenarios": ["SIGNIN_TTL"],
        "signin_cases": cases,
        "data_window": window,
        "fake_cli_only": True,
        "vendor_executed": False,
        "attestation_submissions": 0,
        "cleanup": "COMPLETE",
        "removed_prefixes": ["/home/ai", "/data/bin", "/run/brain"],
        "phase_accepted": False,
        "ttl_contract": {
            "ttl_ms": _B6_TTL_MS,
            "idle_ms": _B6_IDLE_MS,
            "root_seconds": _B6_SIGNIN_TTL_ROOT_SECONDS,
            "default_root_seconds": 180,
            "functional_wait_ms": _B6_FUNCTIONAL_WAIT_MS,
            "clock": "REAL_MONOTONIC",
            "separate_closed_subject": True,
        },
    }
    if "resource_observations" in report:
        expected["resource_observations"] = report["resource_observations"]
    steps = {
        name: {"exit": 0, **({"files": inputs["source_files"]} if name != "root-control" else {})}
        for name in ("snapshot", "root-control", "snapshot-after")
    }
    validate_root_role_run(run)
    if _role_canonical(report) != _role_canonical(expected) or result.get("steps") != steps:
        return failure
    identities = {child["pid"] for child in cases[0]["workers"]} | {
        cases[0]["security"]["proc_probe"]["attacker"]["pid"],
        cases[0]["observation"]["pid"],
        cases[0]["observation"]["ttl_child_pid"],
        report["root_pid"],
    }
    return failure if len(identities) != _B6_TTL_DISTINCT_PIDS else []


_B6_PROCESS_IDS: Final = ("CONTROL_GRANDCHILD_SURVIVOR", "CONTROL_STDERR_10MIB")
_B6_STDERR_CAP: Final = 256 * 1024
_B6_STDERR_ATTEMPT: Final = 10 * 1024 * 1024
_B6_STDERR_SHA: Final = hashlib.sha256(b"x" * _B6_STDERR_CAP).hexdigest()
_B6_TERM_GRACE_NS: Final = 5_000_000_000
_B6_PROCESS_UID: Final = 1101
_B6_PIDFD_SIGNALS: Final = (15, 9)
_B6_OUTPUT_SEALS: Final = 15


def _b6_proc_identity_refused(value: object, pid: int, root_pid: int) -> bool:
    if type(value) is not dict or set(value) != {
        "pid",
        "start_ticks",
        "parent_pid",
        "pgid",
        "sid",
        "uid",
        "sig_ign",
        "started_mono_ns",
        "finished_mono_ns",
    }:
        return True
    return bool(
        any(
            type(value[name]) is not int or value[name] <= 0
            for name in (
                "pid",
                "start_ticks",
                "parent_pid",
                "pgid",
                "sid",
                "started_mono_ns",
                "finished_mono_ns",
            )
        )
        or value["pid"] != pid
        or value["pgid"] != pid
        or value["sid"] != pid
        or value["parent_pid"] != root_pid
        or value["uid"] != [_B6_PROCESS_UID] * 4
        or type(value["sig_ign"]) is not int
        or value["sig_ign"] < 0
        or value["finished_mono_ns"] < value["started_mono_ns"]
    )


def _b6_kernel_process_refused(value: object, case: Mapping[str, Any], root_pid: int) -> bool:  # noqa: C901, PLR0911, PLR0912 -- Actual process, signal, pidfd and original reap/sweep evidence.
    required = {
        "cell",
        "root_pid",
        "leader",
        "leader_exit",
        "group_signals",
        "observer_pidfds_closed",
        "leader_pidfd_ready_before_monitor",
    }
    grandchild = case["scenario"] == _B6_PROCESS_IDS[0]
    required |= (
        {
            "orphan",
            "reap",
            "sweep",
            "orphan_pidfd_ready_before_sweep",
            "orphan_signals",
            "final_absence",
        }
        if grandchild
        else {"term_to_kill_ns", "original_term_grace_ns"}
    )
    if (
        type(value) is not dict
        or set(value) != required
        or value["cell"] != case["scenario"]
        or value["root_pid"] != root_pid
        or value["observer_pidfds_closed"] is not True
        or type(value["leader_pidfd_ready_before_monitor"]) is not bool
    ):
        return True
    pid = case["observation"]["pid"]
    if _b6_proc_identity_refused(value["leader"], pid, root_pid):
        return True
    ended = value["leader_exit"]
    if (
        type(ended) is not dict
        or set(ended) != {"reason", "wait_status", "pidfd_ready", "read_mono_ns"}
        or ended["reason"] != case["image_exit"]["reason"]
        or type(ended["wait_status"]) is not int
        or ended["wait_status"] != case["image_exit"]["wait_status"]
        or ended["pidfd_ready"] is not True
        or type(ended["read_mono_ns"]) is not int
        or ended["read_mono_ns"] < value["leader"]["finished_mono_ns"]
    ):
        return True
    signals = value["group_signals"]
    if type(signals) is not list or len(signals) != len(_B6_PIDFD_SIGNALS):
        return True
    previous = value["leader"]["finished_mono_ns"]
    for row, expected in zip(signals, _B6_PIDFD_SIGNALS, strict=True):
        if (
            type(row) is not dict
            or set(row)
            != {
                "signal",
                "identity",
                "started_mono_ns",
                "completed_mono_ns",
                "original_call_returned",
            }
            or type(row["signal"]) is not int
            or row["signal"] != expected
            or row["original_call_returned"] is not True
            or _b6_proc_identity_refused(row["identity"], pid, root_pid)
        ):
            return True
        if (
            row["identity"]["start_ticks"] != value["leader"]["start_ticks"]
            or any(type(row[name]) is not int for name in ("started_mono_ns", "completed_mono_ns"))
            or not previous
            <= row["started_mono_ns"]
            <= row["identity"]["started_mono_ns"]
            <= row["identity"]["finished_mono_ns"]
            <= row["completed_mono_ns"]
            <= ended["read_mono_ns"]
        ):
            return True
        previous = row["completed_mono_ns"]
    if not grandchild:
        elapsed = signals[1]["started_mono_ns"] - signals[0]["completed_mono_ns"]
        return (
            type(value["term_to_kill_ns"]) is not int
            or value["term_to_kill_ns"] != elapsed
            or elapsed < _B6_TERM_GRACE_NS
            or type(value["original_term_grace_ns"]) is not int
            or value["original_term_grace_ns"] != _B6_TERM_GRACE_NS
            or value["leader_pidfd_ready_before_monitor"] is not False
            or not signals[0]["identity"]["sig_ign"] & (1 << (_B6_PIDFD_SIGNALS[0] - 1))
            or ended["wait_status"] != _B6_PIDFD_SIGNALS[1]
        )
    orphan = value["orphan"]
    if (
        type(orphan) is not dict
        or type(orphan.get("pid")) is not int
        or orphan["pid"] == pid
        or _b6_proc_identity_refused(orphan, orphan["pid"], root_pid)
        or value["orphan_pidfd_ready_before_sweep"] is not False
        or ended["reason"] != "EXITED"
        or ended["wait_status"] != 0
        or orphan["started_mono_ns"] < ended["read_mono_ns"]
    ):
        return True
    reap = value["reap"]
    if (
        type(reap) is not dict
        or set(reap)
        != {
            "producer",
            "before",
            "started_mono_ns",
            "finished_mono_ns",
            "proc_absence",
            "pidfd_ready_after",
            "wait_status",
            "wait_status_observation",
        }
        or reap["producer"] not in {"_reap_uid", "_kill_uid"}
        or reap["proc_absence"] != "ENOENT_OR_ESRCH"
        or reap["pidfd_ready_after"] is not True
        or reap["wait_status"] is not None
        or reap["wait_status_observation"] != "NOT_RETURNED_BY_ORIGINAL_REAP_API"
        or _b6_proc_identity_refused(reap["before"], orphan["pid"], root_pid)
    ):
        return True
    if (
        reap["before"]["start_ticks"] != orphan["start_ticks"]
        or any(type(reap[name]) is not int for name in ("started_mono_ns", "finished_mono_ns"))
        or not orphan["finished_mono_ns"]
        <= reap["started_mono_ns"]
        <= reap["before"]["started_mono_ns"]
        <= reap["before"]["finished_mono_ns"]
        <= reap["finished_mono_ns"]
    ):
        return True
    orphan_signals = value["orphan_signals"]
    if type(orphan_signals) is not list or not 0 < len(orphan_signals) <= len(_B6_PIDFD_SIGNALS):
        return True
    for index, row in enumerate(orphan_signals):
        if (
            type(row) is not dict
            or set(row)
            != {
                "pid",
                "uid",
                "start_ticks",
                "signal",
                "started_mono_ns",
                "completed_mono_ns",
                "original_signal_returned",
            }
            or any(
                type(row[name]) is not int
                for name in (
                    "pid",
                    "uid",
                    "start_ticks",
                    "signal",
                    "started_mono_ns",
                    "completed_mono_ns",
                )
            )
            or row["pid"] != orphan["pid"]
            or row["uid"] != _B6_PROCESS_UID
            or row["start_ticks"] != orphan["start_ticks"]
            or row["signal"] != _B6_PIDFD_SIGNALS[index]
            or row["original_signal_returned"] is not True
            or not orphan["finished_mono_ns"]
            <= row["started_mono_ns"]
            <= row["completed_mono_ns"]
            <= reap["finished_mono_ns"]
        ):
            return True
    final_absence = value["final_absence"]
    if (
        type(final_absence) is not dict
        or set(final_absence) != {"pid", "state", "started_mono_ns", "finished_mono_ns"}
        or type(final_absence["pid"]) is not int
        or final_absence["pid"] != orphan["pid"]
        or final_absence["state"] != "ABSENT_ENOENT_OR_ESRCH"
        or any(
            type(final_absence[name]) is not int for name in ("started_mono_ns", "finished_mono_ns")
        )
        or not reap["finished_mono_ns"]
        <= final_absence["started_mono_ns"]
        <= final_absence["finished_mono_ns"]
    ):
        return True
    sweep = value["sweep"]
    return bool(
        type(sweep) is not dict
        or set(sweep)
        != {
            "started_mono_ns",
            "finished_mono_ns",
            "original_sweep_returned",
            "uid_absence_confirmed",
            "proc_absence",
            "pidfd_ready_after",
        }
        or sweep["original_sweep_returned"] is not True
        or sweep["uid_absence_confirmed"] is not True
        or sweep["pidfd_ready_after"] is not True
        or sweep["proc_absence"] != "ENOENT_OR_ESRCH"
        or any(type(sweep[name]) is not int for name in ("started_mono_ns", "finished_mono_ns"))
        or not ended["read_mono_ns"]
        <= sweep["started_mono_ns"]
        <= orphan["started_mono_ns"]
        <= reap["finished_mono_ns"]
        <= sweep["finished_mono_ns"]
    )


def _b6_sealed_refused(value: object, pid: int, uid: int) -> bool:
    if type(value) is not dict or set(value) != {
        "dev",
        "ino",
        "bytes",
        "flags",
        "seals",
        "reader_pid",
        "reader_uid",
        "started_mono_ns",
        "finished_mono_ns",
    }:
        return True
    return bool(
        any(type(item) is not int or item < 0 for item in value.values())
        or value["ino"] <= 0
        or value["bytes"] != _B6_STDERR_CAP
        or value["flags"] & 3 != 0
        or value["seals"] & _B6_OUTPUT_SEALS != _B6_OUTPUT_SEALS
        or value["reader_pid"] != pid
        or value["reader_uid"] != uid
        or not 0 < value["started_mono_ns"] <= value["finished_mono_ns"]
    )


def _b6_stderr_control_refused(value: object, case: Mapping[str, Any]) -> bool:  # noqa: PLR0911 -- Real drain/cap, encoded output, memfd and original receiver facts.
    if (
        type(value) is not dict
        or set(value)
        != {
            "configured_attempt_bytes",
            "writer_total_bytes",
            "writer_completion",
            "attestd",
            "runner_sealed_read",
        }
        or type(value["configured_attempt_bytes"]) is not int
        or value["configured_attempt_bytes"] != _B6_STDERR_ATTEMPT
        or value["writer_total_bytes"] is not None
        or value["writer_completion"] != "UNOBSERVED_NOT_CLAIMED"
    ):
        return True
    producer = value["attestd"]
    if type(producer) is not dict or set(producer) != {"drain", "call_output"}:
        return True
    drained = producer["drain"]
    if (
        type(drained) is not dict
        or set(drained)
        != {
            "actual_stderr_buffer_max",
            "actual_stdout_buffer_max",
            "both_pipe_buffers_owned",
            "output_limit_observed",
            "callbacks",
            "started_mono_ns",
            "finished_mono_ns",
        }
        or any(
            type(drained[name]) is not int
            for name in (
                "actual_stderr_buffer_max",
                "actual_stdout_buffer_max",
                "callbacks",
                "started_mono_ns",
                "finished_mono_ns",
            )
        )
        or drained["actual_stderr_buffer_max"] != _B6_STDERR_CAP + 1
        or drained["actual_stdout_buffer_max"] != 0
        or drained["callbacks"] <= 0
        or drained["both_pipe_buffers_owned"] is not True
        or drained["output_limit_observed"] is not True
        or not 0 < drained["started_mono_ns"] <= drained["finished_mono_ns"]
        or drained["finished_mono_ns"] - drained["started_mono_ns"]
        > _BRAIN_COMPOSED_FUNCTIONAL_WAIT_NS
    ):
        return True
    output, received = producer["call_output"], value["runner_sealed_read"]
    if (
        type(output) is not dict
        or set(output)
        != {
            "result_type",
            "stop",
            "stdout_bytes",
            "stdout_sha256",
            "stderr_bytes",
            "stderr_sha256",
            "exit_code",
            "signal",
            "sealed",
        }
        or output["result_type"] != "CallOutput"
        or output["stop"] != "OUTPUT_LIMIT"
        or type(output["stdout_bytes"]) is not int
        or output["stdout_bytes"] != 0
        or output["stdout_sha256"] != hashlib.sha256(b"").hexdigest()
        or type(output["stderr_bytes"]) is not int
        or output["stderr_bytes"] != _B6_STDERR_CAP
        or output["stderr_sha256"] != _B6_STDERR_SHA
        or (output["exit_code"], output["signal"])
        != (case["runner"]["exit_code"], case["runner"]["signal"])
    ):
        return True
    if (
        type(received) is not dict
        or set(received)
        != {
            "stdout_bytes",
            "stderr_bytes",
            "stderr_sha256",
            "sealed",
            "original_read_sealed_returned",
        }
        or received["original_read_sealed_returned"] is not True
        or any(
            received[name] != output[name] or type(received[name]) is not type(output[name])
            for name in ("stdout_bytes", "stderr_bytes", "stderr_sha256")
        )
    ):
        return True
    if any(
        type(output[name]) is not type(case["runner"][name]) for name in ("exit_code", "signal")
    ):
        return True
    if _b6_sealed_refused(output["sealed"], case["workers"][0]["pid"], 1120) or _b6_sealed_refused(
        received["sealed"], case["workers"][1]["pid"], 1131
    ):
        return True
    return (
        any(
            output["sealed"][name] != received["sealed"][name]
            for name in ("dev", "ino", "bytes", "flags", "seals")
        )
        or case["runner"]["stderr_sha256"] != _B6_STDERR_SHA
    )


def _b6_process_control_refused(case: object, control_id: str, root_pid: int) -> bool:  # noqa: PLR0911 -- Original pipeline with explicit added control scope and corpus identity.
    required = {
        "scenario",
        "control_id",
        "fixture_scenario",
        "runner",
        "workers",
        "credential_audit",
        "security",
        "image_exit",
        "observation",
    }
    required.add("grandchild_cleanup" if control_id == _B6_PROCESS_IDS[0] else "stderr_flood")
    if (
        type(case) is not dict
        or set(case) != required
        or case["scenario"] != control_id
        or case["control_id"] != control_id
        or case["fixture_scenario"] != "S01"
    ):
        return True
    workers = case["workers"]
    if (
        type(workers) is not list
        or len(workers) != len(_B6_PIDFD_SIGNALS)
        or any(
            _brain_composed_worker_refused(child, role, uid)
            for child, (role, uid) in zip(
                workers, (("attestd", 1120), ("runner", 1131)), strict=True
            )
        )
    ):
        return True
    if (
        _brain_composed_observation_refused(case["observation"])
        or _b6_credential_audit_refused(case, root_pid)
        or _brain_composed_security_refused(case, root_pid)
    ):
        return True
    runner = case["runner"]
    if type(runner) is not dict:
        return True
    if control_id == _B6_PROCESS_IDS[0]:
        return (
            _brain_composed_runner_refused(runner, "S01")
            or _brain_composed_image_exit_refused(case["image_exit"], runner, control_id)
            or _b6_kernel_process_refused(case["grandchild_cleanup"], case, root_pid)
        )
    # S21 supplies the independent OUTPUT_LIMIT expectation, not a relabelled capture.
    if (
        "stderr_sha256" not in runner
        or _brain_composed_runner_refused(
            {key: item for key, item in runner.items() if key != "stderr_sha256"}, "S21"
        )
        or _brain_composed_image_exit_refused(case["image_exit"], runner, control_id)
    ):
        return True
    return _b6_stderr_control_refused(case["stderr_flood"], case)


def brain_composed_native_findings(  # noqa: C901, PLR0911, PLR0912, PLR0915 -- Fail closed on each finite external receipt relation.
    result: Mapping[str, Any], inputs: Mapping[str, Any], run: str
) -> list[str]:
    """Twenty-six original scenario paths proposed; execution/whole B6 remain separate."""
    failure = ["the closed brain B6 fixture did not provide exact composed native evidence"]
    report = result.get("root_control")
    if (
        type(report) is not dict
        or result.get("complete") is not True
        or _release_inputs_refused(inputs)
        or result.get("machine") != ROUTER_MACHINE
        or result.get("root_control_source") != inputs.get("root_control_source")
        or type(report.get("root_pid")) is not int
        or report["root_pid"] <= 0
    ):
        return failure
    cases = report.get("cases")
    if type(cases) is not list or len(cases) != _BRAIN_COMPOSED_CASE_COUNT:
        return failure
    workers: set[tuple[int, int]] = set()
    cli_pids: set[int] = set()
    failed_exec_pids: set[int] = set()
    last_read = 0
    for case, scenario in zip(cases, _BRAIN_COMPOSED_SCENARIOS, strict=True):
        roles: tuple[tuple[str, int], ...]
        if type(case) is not dict or case.get("scenario") != scenario:
            return failure
        required = {"scenario", "runner", "workers", "security", "credential_audit"}
        if scenario == "S16":
            required.add("execution_observation")
        elif scenario == "S22":
            required.add("exec_failure")
        else:
            required |= {"image_exit", "observation"}
        if scenario == "S19":
            required.add("core_cancel")
        if scenario == "S20":
            required |= {"resource_preflight", "term_escalation"}
        if set(case) != required:
            return failure
        if scenario in {"S11", "S25"}:
            if _brain_composed_status_refused(case["runner"], scenario):
                return failure
        elif _brain_composed_runner_refused(case["runner"], scenario):
            return failure
        reads = case["runner"]["clock"]
        if reads["before_run_utc_ns"] < last_read:
            return failure
        last_read = reads["after_run_utc_ns"]
        if scenario == "S16":
            if (
                type(case["execution_observation"]) is not dict
                or any(type(item) is not bool for item in case["execution_observation"].values())
                or case["execution_observation"]
                != dict.fromkeys(
                    (
                        "client_execute_started",
                        "helper_listener_received",
                        "attest_listener_received",
                        "cli_observation_present",
                    ),
                    False,
                )
            ):
                return failure
            roles = (("runner", 1131),)
        elif scenario == "S22":
            if _brain_composed_exec_failure_refused(case["exec_failure"]):
                return failure
            failed_exec_pids.add(case["exec_failure"]["pid"])
            roles = (("attestd", 1120), ("runner", 1131))
        else:
            if _brain_composed_image_exit_refused(case["image_exit"], case["runner"], scenario):
                return failure
            if _brain_composed_observation_refused(
                case["observation"], status=scenario in {"S11", "S25"}
            ):
                return failure
            cli_pids.add(case["observation"]["pid"])
            roles = (
                (("attestd", 1120), ("core-cancel", 1001), ("runner", 1131))
                if scenario == "S19"
                else (("attestd", 1120), ("runner", 1131))
            )
        children = case["workers"]
        if type(children) is not list or len(children) != len(roles):
            return failure
        for child, (role, uid) in zip(children, roles, strict=True):
            if _brain_composed_worker_refused(child, role, uid):
                return failure
            workers.add((child["pid"], child["start_ticks"]))
        if scenario == "S19" and _brain_composed_cancel_refused(
            case["core_cancel"], case["runner"], children, case["observation"]
        ):
            return failure
        if scenario == "S20" and _b6_kernel_process_refused(
            case["term_escalation"], case, report["root_pid"]
        ):
            return failure
        if scenario == "S20" and _brain_composed_memory_refused(case["resource_preflight"]):
            return failure
        if _b6_credential_audit_refused(case, report["root_pid"]):
            return failure
        if _brain_composed_security_refused(case, report["root_pid"]):
            return failure
        attacker = case["security"]["proc_probe"]["attacker"]
        workers.add((attacker["pid"], attacker["start_ticks"]))
    worker_count = _BRAIN_COMPOSED_CASE_COUNT * (
        _BRAIN_COMPOSED_WORKER_COUNT + _BRAIN_COMPOSED_SECURITY_WORKER_COUNT
    )
    worker_pids = {row[0] for row in workers}
    if (
        len(workers) != worker_count
        or len(worker_pids) != worker_count
        or len(cli_pids) != _BRAIN_COMPOSED_CASE_COUNT - 2
        or len(failed_exec_pids) != 1
        or cli_pids & worker_pids
        or failed_exec_pids & (cli_pids | worker_pids)
        or report["root_pid"] in cli_pids | worker_pids | failed_exec_pids
    ):
        return failure
    process_rows = report.get("process_controls")
    if (
        type(process_rows) is not list
        or len(process_rows) != len(_B6_PROCESS_IDS)
        or any(
            _b6_process_control_refused(case, control_id, report["root_pid"])
            for case, control_id in zip(process_rows, _B6_PROCESS_IDS, strict=True)
        )
    ):
        return failure
    signin_cases = report.get("signin_cases")
    if (
        type(signin_cases) is not list
        or len(signin_cases) != len(_B6_SIGNIN_SCENARIOS)
        or any(
            _b6_signin_case_refused(case, scenario, report["root_pid"])
            for case, scenario in zip(signin_cases, _B6_SIGNIN_SCENARIOS, strict=True)
        )
    ):
        return failure
    window = report.get("data_window")
    if not _trade_portal_control_module().valid_data_window(window):
        return failure
    expected = {
        "format": "linux-gate.root-control.brain-b6-composed.v5",
        "process_control_ids": list(_B6_PROCESS_IDS),
        "process_controls": process_rows,
        "signin_scenarios": list(_B6_SIGNIN_SCENARIOS),
        "signin_cases": signin_cases,
        "case": BRAIN_COMPOSED_NATIVE_CASE,
        "root_uid": [0, 0, 0],
        "root_gid": [0, 0, 0],
        "root_pid": report["root_pid"],
        "machine": "aarch64",
        "python_version": "3.14.8",
        "source_head": inputs["head"],
        "source_sha256": inputs["source_sha256"],
        "source_files": inputs["source_files"],
        "source_before_after_held": True,
        "scenarios": list(_BRAIN_COMPOSED_SCENARIOS),
        "cases": cases,
        "data_window": window,
        "fake_cli_only": True,
        "vendor_executed": False,
        "attestation_submissions": 0,
        "cleanup": "COMPLETE",
        "removed_prefixes": ["/home/ai", "/data/bin", "/run/brain"],
        "phase_accepted": False,
    }
    if "resource_observations" in report:
        expected["resource_observations"] = report["resource_observations"]
    steps = {
        name: {"exit": 0, **({"files": inputs["source_files"]} if name != "root-control" else {})}
        for name in ("snapshot", "root-control", "snapshot-after")
    }
    validate_root_role_run(run)
    if _role_canonical(report) != _role_canonical(expected) or result.get("steps") != steps:
        return failure
    return []


def brain_cli_native_findings(
    result: Mapping[str, Any], inputs: Mapping[str, Any], run: str
) -> list[str]:
    """Original synthetic-approval case keeps its exact report contract."""
    return _brain_cli_native_findings(result, inputs, run)


def brain_cli_approved_native_findings(
    result: Mapping[str, Any], inputs: Mapping[str, Any], run: str
) -> list[str]:
    """Real approved vendor bytes install only inside the retired native namespace."""
    return _brain_cli_native_findings(result, inputs, run, approved=True)


def release_native_findings(  # noqa: PLR0911 -- Each refusal preserves a separate native evidence boundary.
    result: Mapping[str, Any], inputs: Mapping[str, Any], run: str
) -> list[str]:
    """Require both original HOLD and real same-lifetime Core metadata evidence."""
    failure = ["the closed native release did not provide exact Core observation evidence"]
    report = result.get("root_control")
    if (
        type(report) is not dict
        or result.get("complete") is not True
        or _release_inputs_refused(inputs)
    ):
        return failure
    pid = report.get("root_pid")
    if (
        any(
            type(report.get(name)) is not str or re.fullmatch(r"[0-9a-f]{64}", report[name]) is None
            for name in ("bundle_sha256", "context_sha256")
        )
        or type(pid) is not int
        or pid <= 0
    ):
        return failure
    if (
        _release_child_findings(report.get("build_child"), 1000, 1000)
        or _release_child_findings(report.get("consumer_child"), 1003, 1004)
        or _release_reply_findings(report.get("root_reply"), report["bundle_sha256"])
    ):
        return failure
    image = report.get("image_child")
    if type(image) is not dict or any(
        type(image.get(key)) is not int or image[key] <= 0 for key in ("pid", "start_ticks")
    ):
        return failure
    observations = report.get("core_observations")
    if type(observations) is not dict or set(observations) != {
        "core_child",
        "schema_versions",
        "unavailable_reply",
        "unavailable_consumer",
        "unavailable_image",
        "positive_reply",
        "positive_consumer",
        "positive_image",
        "positive_platform_facts_constructed",
    }:
        return failure
    versions = observations["schema_versions"]
    if (
        type(versions) is not dict
        or observations["positive_platform_facts_constructed"] is not True
        or set(versions) != {"core.db", "market.db"}
        or any(type(value) is not int or value < 1 for value in versions.values())
        or _release_child_findings(observations["core_child"], 1001, 1001, groups=(1004,))
        or _release_child_findings(observations["unavailable_consumer"], 1003, 1004)
        or _release_child_findings(observations["positive_consumer"], 1003, 1004)
        or _release_reply_findings(
            observations["unavailable_reply"],
            report["bundle_sha256"],
            reason="ROOT_OBSERVATION_UNAVAILABLE",
        )
        or _release_reply_findings(
            observations["positive_reply"],
            report["bundle_sha256"],
            reason="NATIVE_FACTS_OBSERVED",
            versions=versions,
        )
        or observations["unavailable_reply"]["observation"]["live_authorized"] is not None
    ):
        return failure
    replies = (
        report["root_reply"],
        observations["unavailable_reply"],
        observations["positive_reply"],
    )
    if (
        len({reply["request_id"] for reply in replies}) != len(replies)
        or len({reply["candidate"] for reply in replies}) != 1
        or len({reply["observation"]["python_sha256"] for reply in replies}) != 1
    ):
        return failure
    for name in ("unavailable_image", "positive_image"):
        child = observations[name]
        if type(child) is not dict or any(
            type(child.get(key)) is not int or child[key] <= 0 for key in ("pid", "start_ticks")
        ):
            return failure
        if child != {
            "pid": child["pid"],
            "start_ticks": child["start_ticks"],
            "uid": [0] * 4,
            "wait_status": 0,
            "eof": True,
            "reaped": True,
        }:
            return failure
    expected = {
        "format": "linux-gate.root-control.release-native-observe-hold.v1",
        "case": RELEASE_NATIVE_CASE,
        "root_uid": [0, 0, 0],
        "root_gid": [0, 0, 0],
        "root_pid": pid,
        "machine": "aarch64",
        "python_version": "3.14.8",
        "source_head": inputs.get("head"),
        "source_sha256": inputs.get("source_sha256"),
        "source_files": inputs.get("source_files"),
        "source_before_after_held": True,
        "declared_candidate_schemas": {"core.db": [0, 0], "market.db": [0, 0]},
        "observed_schemas": None,
        "root_reply": report["root_reply"],
        "build_child": report["build_child"],
        "consumer_child": report["consumer_child"],
        "image_child": {
            "pid": image["pid"],
            "start_ticks": image["start_ticks"],
            "uid": [0] * 4,
            "wait_status": 0,
            "eof": True,
            "reaped": True,
        },
        "core_observations": observations,
        "bundle_sha256": report["bundle_sha256"],
        "context_sha256": report["context_sha256"],
        "cleanup": "COMPLETE",
        "removed_prefixes": [
            "/scratch/release-native-observe-hold-" + validate_root_role_run(run)[-32:],
            "/data/state",
            "/run/trader-core",
            "/data/releases",
            "/run/trader-vps",
            "/opt/trader",
            "/usr/local/lib/python3.14/site-packages/deploy",
            "/usr/local/lib/trader-vps",
        ],
        "platform_facts_constructed": False,
        "selfcheck_accepted": False,
        "activation_accepted": False,
        "full_native_image_accepted": False,
        "phase_accepted": False,
    }
    steps = {
        "snapshot": {"exit": 0, "files": inputs.get("source_files")},
        "root-control": {"exit": 0},
        "snapshot-after": {"exit": 0, "files": inputs.get("source_files")},
    }
    if (
        _role_canonical(report) != _role_canonical(expected)
        or _role_canonical(result.get("steps", {})) != _role_canonical(steps)
        or result.get("root_control_source") != inputs.get("root_control_source")
        or result.get("machine") != ROUTER_MACHINE
    ):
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


_NAMESPACE_IDENTITY_FIELDS = 2


def p6_native_capabilities_findings(result: Mapping[str, Any]) -> list[str]:  # noqa: PLR0911 -- Explicit finite diagnostic refusals.
    """The diagnostic never equates partial namespace facts to IMAGE availability."""
    failure = ["the P6 native capability probe did not establish all requested facts"]
    report = result.get("root_control")
    steps = result.get("steps")
    if (
        result.get("machine") != ROUTER_MACHINE
        or result.get("complete") is not True
        or type(report) is not dict
        or type(steps) is not dict
        or set(steps) != {"snapshot", "root-control", "snapshot-after"}
        or any(
            type(step) is not dict or type(step.get("exit")) is not int or step["exit"] != 0
            for step in steps.values()
        )
    ):
        return failure
    try:
        pins = {
            name: hashlib.sha256((ROOT / "scripts" / name).read_bytes()).hexdigest()
            for name in ("linux_gate.py", "linux_si9_root_control.py")
        }
        helper_sha = hashlib.sha256(
            (ROOT / "scripts/linux_p6_capabilities.py").read_bytes()
        ).hexdigest()
    except OSError:
        return failure
    if result.get("root_control_source") != pins:
        return failure
    if (
        report.get("format") != "linux-gate.root-control.p6-native-capabilities.v1"
        or report.get("case") != "p6-native-capabilities"
        or report.get("source_sha256") != helper_sha
        or report.get("root_uid") != [0, 0, 0]
        or report.get("root_gid") != [0, 0, 0]
        or report.get("machine") != "aarch64"
        or report.get("python_version") != "3.14.8"
        or type(report.get("cap_eff")) is not str
        or re.fullmatch(r"[0-9a-f]{1,16}", report["cap_eff"]) is None
    ):
        return failure
    if any(
        type(report.get(name)) is not list
        or len(report[name]) != _NAMESPACE_IDENTITY_FIELDS
        or any(type(n) is not int or n <= 0 for n in report[name])
        for name in ("pid_namespace", "mount_namespace")
    ):
        return failure
    facts = report.get("observations")
    if type(facts) is not dict or facts.get("cleanup") != "COMPLETE":
        return failure
    if (
        facts.get("mount_namespace") != {"status": "OK", "identity_changed": True}
        or facts.get("pid_namespace") != {"status": "OK", "child_pid": 1}
        or facts.get("tmpfs") != {"status": "OK", "sentinel": "RW"}
        or facts.get("unmount") != {"status": "OK"}
    ):
        return failure
    return []


def p6_native_engine_prerequisite_findings(result: Mapping[str, Any]) -> list[str]:
    """Judge only the fixed prerequisite; no IMAGE or phase acceptance follows."""
    failure = ["P6 native engine prerequisite is unconfirmed"]
    report = result.get("root_control")
    steps = result.get("steps")
    if (
        result.get("machine") != ROUTER_MACHINE
        or result.get("complete") is not True
        or type(report) is not dict
        or type(steps) is not dict
        or set(steps) != {"snapshot", "root-control", "snapshot-after"}
        or any(
            type(step) is not dict or type(step.get("exit")) is not int or step["exit"] != 0
            for step in steps.values()
        )
    ):
        return failure
    try:
        pins = {
            name: hashlib.sha256((ROOT / "scripts" / name).read_bytes()).hexdigest()
            for name in ("linux_gate.py", "linux_si9_root_control.py")
        }
        source = {
            name: hashlib.sha256((ROOT / "scripts" / name).read_bytes()).hexdigest()
            for name in (
                "linux_p6_capabilities.py",
                "linux_p6_engine_probe.py",
                "linux_p6_engine_artifacts.py",
            )
        }
    except OSError:
        return failure
    if (
        result.get("root_control_source") != pins
        or report.get("format") != "linux-gate.root-control.p6-native-engine-prerequisite.v1"
        or report.get("case") != "p6-native-engine-prerequisite"
        or report.get("source_sha256") != source
        or report.get("root_uid") != [0, 0, 0]
        or report.get("root_gid") != [0, 0, 0]
        or report.get("machine") != "aarch64"
        or report.get("python_version") != "3.14.8"
    ):
        return failure
    facts = report.get("observations")
    if type(facts) is not dict:
        return failure
    driver = facts.get("driver")
    cgroup = facts.get("cgroup")
    egress = facts.get("egress")
    if (
        facts.get("cleanup") != "COMPLETE"
        or facts.get("namespace_cleanup") != "RETIRED_AFTER_OWNED_DESCENDANTS"
        or facts.get("private_net") != "CREATED"
        or facts.get("private_cgroup") != "CREATED"
        or facts.get("cgroup_cleanup") != {"status": "REMOVED"}
        or facts.get("engine") != "READY_ARM64"
        or facts.get("bridge") != "CREATED_INTERNAL_AND_REMOVED"
        or facts.get("runtime") != "NATIVE_FIXTURE_EXECUTED_AND_REMOVED"
        or type(driver) is not str
        or (driver.split("/", 1)[0] not in {"overlay2", "overlayfs"} and driver != "vfs/cgroupfs/2")
        or type(cgroup) is not dict
        or cgroup.get("state") != "PRESENT"
        or cgroup.get("readonly") is not False
        or type(egress) is not dict
        or egress.get("state") != "RESPONSE"
        or egress.get("http_status") != HTTPStatus.OK
        or "failure" in facts
    ):
        return failure
    return []


def p6_native_image_build_findings(result: Mapping[str, Any]) -> list[str]:
    """Require a fetched, bound IMAGE diagnostic; it never accepts the phase."""
    failure = ["the P6 native image build or owned output readback is incomplete"]
    report, steps, transfer = (
        result.get("root_control"),
        result.get("steps"),
        result.get("p6_image_transfer"),
    )
    if (
        result.get("machine") != ROUTER_MACHINE
        or result.get("complete") is not True
        or type(report) is not dict
        or type(steps) is not dict
        or set(steps) != {"snapshot", "root-control", "snapshot-after"}
        or any(
            type(row) is not dict or type(row.get("exit")) is not int or row["exit"] != 0
            for row in steps.values()
        )
        or type(transfer) is not dict
    ):
        return failure
    try:
        pins = {
            name: hashlib.sha256((ROOT / "scripts" / name).read_bytes()).hexdigest()
            for name in ("linux_gate.py", "linux_si9_root_control.py")
        }
        source = {
            name: hashlib.sha256((ROOT / "scripts" / name).read_bytes()).hexdigest()
            for name in (
                "linux_p6_capabilities.py",
                "linux_p6_engine_probe.py",
                "linux_p6_engine_artifacts.py",
                "linux_p6_image_subject.py",
            )
        }
        facts = report["observations"]
        image = facts["image"]
        archive = image["archive"]
        fetched = transfer["archive"]
        build = image["build"]
        logs = transfer["logs"]
        if type(build) is not dict or set(build) != {"elapsed_ns", "before", "after", "log"}:
            return failure
        for point in (build["before"], build["after"]):
            if (
                type(point) is not dict
                or set(point)
                != {
                    "load",
                    "load_scope",
                    "memory_available_bytes",
                    "memory_scope",
                    "disk_available_bytes",
                    "disk_scope",
                }
                or point["load_scope"] != "kernel_getloadavg"
                or point["memory_scope"] != "proc_meminfo"
                or point["disk_scope"] != "owned_scratch_statvfs"
                or type(point["load"]) is not list
                or len(point["load"]) != 3  # noqa: PLR2004 -- getloadavg returns three intervals.
                or any(
                    type(value) not in (int, float) or not math.isfinite(value) or value < 0
                    for value in point["load"]
                )
                or type(point["memory_available_bytes"]) is not int
                or point["memory_available_bytes"] < 0
                or type(point["disk_available_bytes"]) is not int
                or point["disk_available_bytes"] < 0
            ):
                return failure
        if (
            result["root_control_source"] != pins
            or report["format"] != "linux-gate.root-control.p6-native-image-build.v1"
            or report["case"] != "p6-native-image-build"
            or report["source_sha256"] != source
            or report["root_uid"] != [0, 0, 0]
            or report["root_gid"] != [0, 0, 0]
            or report["machine"] != "aarch64"
            or report["python_version"] != "3.14.8"
            or facts["cleanup"] != "COMPLETE"
            or facts["namespace_cleanup"] != "RETIRED_AFTER_OWNED_DESCENDANTS"
            or facts["private_net"] != "TEST_CONTAINER_BUILD_ONLY"
            or facts["private_cgroup"] != "CREATED"
            or facts["cgroup_cleanup"] != {"status": "REMOVED"}
            or facts["engine"] != "READY_ARM64"
            or facts["driver"] != "vfs/cgroupfs/2"
            or "failure" in facts
            or type(image) is not dict
            or set(image)
            != {"head", "context_sha256", "image_id", "build", "archive", "prune_log_sha256"}
            or image["head"] != git_head()
            or re.fullmatch(r"[0-9a-f]{64}", image["context_sha256"]) is None
            or re.fullmatch(r"sha256:[0-9a-f]{64}", image["image_id"]) is None
            or type(archive) is not dict
            or set(archive) != {"name", "size", "sha256"}
            or archive["name"] != "p6-image.tar"
            or type(archive["size"]) is not int
            or not 0 < archive["size"] <= 4 * 1024 * 1024 * 1024
            or re.fullmatch(r"[0-9a-f]{64}", archive["sha256"]) is None
            or type(fetched) is not dict
            or {name: fetched[name] for name in ("name", "size", "sha256")} != archive
            or fetched["image_id"] != image["image_id"]
            or type(fetched["path"]) is not str
            or transfer["format"] != "linux-gate.p6-image-transfer.v1"
            or transfer["head"] != image["head"]
            or transfer["run"] != result["router"]["run"]
            or type(logs) is not dict
            or set(logs) != {"p6-image-build.log", "p6-image-prune.log"}
            or type(build["elapsed_ns"]) is not int
            or build["elapsed_ns"] <= 0
            or type(build["log"]) is not dict
            or set(build["log"]) != {"name", "sha256"}
            or build["log"]["name"] != "p6-image-build.log"
            or logs["p6-image-build.log"]["sha256"] != build["log"]["sha256"]
            or logs["p6-image-prune.log"]["sha256"] != image["prune_log_sha256"]
        ):
            return failure
    except (OSError, KeyError, TypeError, ValueError):
        return failure
    return []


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
                **_precondition_infra(run_dir, error),
            },
        )
        return EXIT_INFRA
    findings = (
        p6_native_image_build_findings(result or {})
        if job.root_control == "p6-native-image-build"
        else p6_native_engine_prerequisite_findings(result or {})
        if job.root_control == "p6-native-engine-prerequisite"
        else p6_native_capabilities_findings(result or {})
        if job.root_control == "p6-native-capabilities"
        else _trade_portal_control_module().findings(
            result or {},
            counts["role_inputs"],
            {
                name: hashlib.sha256((ROOT / "scripts" / name).read_bytes()).hexdigest()
                for name in (
                    "linux_gate.py",
                    "linux_si9_root_control.py",
                    "linux_trade_portal_control.py",
                    "linux_trade_portal_data.py",
                    "linux_default_ca_control.py",
                )
            },
        )
        if job.root_control == "core-trade-portal"
        else _core_trade_control_module().findings(
            result or {},
            counts["role_inputs"],
            {
                name: hashlib.sha256((ROOT / "scripts" / name).read_bytes()).hexdigest()
                for name in (
                    "linux_gate.py",
                    "linux_si9_root_control.py",
                    "linux_core_trade_control.py",
                )
            },
        )
        if job.root_control == "core-trade"
        else _cli_control_module().findings(
            result or {},
            counts["role_inputs"],
            {
                name: hashlib.sha256((ROOT / "scripts" / name).read_bytes()).hexdigest()
                for name in (
                    "linux_gate.py",
                    "linux_si9_root_control.py",
                    "linux_cli_install_control.py",
                )
            },
        )
        if job.root_control == "cli-installed"
        else brain_signin_ttl_native_findings(result or {}, counts["role_inputs"], run)
        if job.root_control == BRAIN_SIGNIN_TTL_NATIVE_CASE
        else brain_composed_native_findings(result or {}, counts["role_inputs"], run)
        if job.root_control == BRAIN_COMPOSED_NATIVE_CASE
        else brain_cli_approved_native_findings(result or {}, counts["role_inputs"], run)
        if job.root_control == BRAIN_CLI_APPROVED_NATIVE_CASE
        else brain_cli_native_findings(result or {}, counts["role_inputs"], run)
        if job.root_control == BRAIN_CLI_NATIVE_CASE
        else release_native_findings(result or {}, counts["role_inputs"], run)
        if job.root_control == RELEASE_NATIVE_CASE
        else root_role_findings(
            result or {},
            counts["role_inputs"],
            metadata=job.root_control == "sbox-installed-metadata",
            gate_read=job.root_control == "sbox-installed-gate-read",
            gate_write=job.root_control == "sbox-installed-gate-write",
            adv12=job.root_control == "sbox-installed-adv12",
            calibration=job.root_control == "p6-native-activation-calibration",
            run=run,
        )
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
                "DIAGNOSTIC_NOT_QUALIFYING"
                if job.root_control
                in {
                    "p6-native-capabilities",
                    "p6-native-engine-prerequisite",
                    "p6-native-image-build",
                    "p6-native-activation-calibration",
                }
                else "NATIVE_TRADE_PORTAL_CONTROL_ONLY"
                if job.root_control == "core-trade-portal"
                else "NATIVE_CORE_TRADE_COMPONENT_ONLY"
                if job.root_control == "core-trade"
                else "NATIVE_INSTALLER_COMPONENT_ONLY"
                if job.root_control == "cli-installed"
                else "NATIVE_BRAIN_B6_SIGNIN_TTL_SUBJECT_ONLY"
                if job.root_control == BRAIN_SIGNIN_TTL_NATIVE_CASE
                else "NATIVE_BRAIN_B6_COMPOSED_REGULAR_CALLS_SECURITY_ONLY"
                if job.root_control == BRAIN_COMPOSED_NATIVE_CASE
                else "NATIVE_APPROVED_BRAIN_CLI_COMPONENT_ONLY"
                if job.root_control == BRAIN_CLI_APPROVED_NATIVE_CASE
                else "NATIVE_BRAIN_CLI_COMPONENT_ONLY"
                if job.root_control == BRAIN_CLI_NATIVE_CASE
                else "NATIVE_RELEASE_PARTIAL_HOLD_COMPONENT_ONLY"
                if job.root_control == RELEASE_NATIVE_CASE
                else "NATIVE_GATE_KEYED_WRITE_COMPONENT_ONLY"
                if job.root_control == "sbox-installed-gate-write"
                else "NATIVE_GATE_READ_PREREQUISITE_ONLY"
                if job.root_control == "sbox-installed-gate-read"
                else "INSTALLED_ARM_METADATA_COMPONENT_ONLY"
                if job.root_control == "sbox-installed-metadata"
                else "INSTALLED_ARM_ADV12_COMPONENT_ONLY"
                if job.root_control == "sbox-installed-adv12"
                else "INSTALLED_ARM_MAINTENANCE_COMPONENT_ONLY"
            ),
            "findings": findings,
            "pack": counts,
            "run": str(Path(ROOT_ROLE_RUNS) / run),
            "target": target_record(link.target),
            "namespace_removed": removed,
            **(
                {"head": git_head(), "native_case": job.root_control}
                if job.root_control
                in {
                    "p6-native-capabilities",
                    "p6-native-engine-prerequisite",
                    "p6-native-image-build",
                    "p6-native-activation-calibration",
                }
                else {}
            ),
            "pytest_leg_accepted": False,
            "phase_accepted": False,
            # Root R2: diagnostic DATA only, never a finding; the verdict above is unchanged.
            "precondition_census_before_mkrun": _precondition_summary(run_dir),
            "precondition_census_comparison": _precondition_comparison(
                run_dir, run, job.root_control, result or {}
            ),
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
        "p6-native-capabilities",
        "p6-native-engine-prerequisite",
        "p6-native-image-build",
        "p6-native-activation-calibration",
        "sbox-installed-role",
        "sbox-installed-metadata",
        "sbox-installed-gate-read",
        "cli-installed",
        "core-trade",
        "core-trade-portal",
        "sbox-installed-adv12",
        RELEASE_NATIVE_CASE,
        BRAIN_CLI_NATIVE_CASE,
        BRAIN_CLI_APPROVED_NATIVE_CASE,
        BRAIN_COMPOSED_NATIVE_CASE,
        BRAIN_SIGNIN_TTL_NATIVE_CASE,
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
            "p6-native-capabilities",
            "p6-native-engine-prerequisite",
            "p6-native-image-build",
            "p6-native-activation-calibration",
            "sbox-installed-role",
            "sbox-installed-metadata",
            "sbox-installed-gate-read",
            "cli-installed",
            "core-trade",
            "core-trade-portal",
            "sbox-installed-adv12",
            "si9b-prepare",
            "si9b-observe",
            "si9b-retire",
            "si9b-nohc-build",
            RELEASE_NATIVE_CASE,
            BRAIN_CLI_NATIVE_CASE,
            BRAIN_CLI_APPROVED_NATIVE_CASE,
            BRAIN_COMPOSED_NATIVE_CASE,
            BRAIN_SIGNIN_TTL_NATIVE_CASE,
            "sbox-installed-gate-write",
        ),
        default="",
    )
    router_pytest.add_argument(
        "--si9b-acceptance", type=Path, help="Root-authored immutable RouteB accepted capture"
    )
    router_pytest.add_argument(
        "--si9b-derivative-inputs", type=Path, help="Root-authored native image input identities"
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


def _dispatch(args: argparse.Namespace) -> int:
    if args.command == "inner":
        args.rest = _rest(args.rest)
        return inner_main(args)
    handler = ROUTER_SIDE.get(args.command)
    if handler is not None:
        return handler(args)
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
    if args.command == "arm64":
        return RouterJob("arm64", target=target)
    if args.command == "router-pytest":
        return RouterJob(
            "pytest",
            args.leg,
            tuple(_rest(args.rest)),
            getattr(args, "root_control", ""),
            target,
            _read_si9b_acceptance(
                getattr(args, "si9b_acceptance", None), getattr(args, "root_control", "")
            ),
            _read_si9b_derivative_inputs(
                getattr(args, "si9b_derivative_inputs", None), getattr(args, "root_control", "")
            ),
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


def _trade_portal_control_module() -> Any:  # noqa: ANN401 -- Protected fixed workflow helper.
    """One finite three-role test case; no caller module/path/command API."""
    path = ROOT / "scripts/linux_trade_portal_control.py"
    name = "_closed_trade_portal_control"
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise InfraError("native Trade Portal helper unavailable")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def _core_trade_control_module() -> Any:  # noqa: ANN401 - protected fixed helper
    """One additive closed Core Trade case; no caller module/path/command API."""
    path = ROOT / "scripts/linux_core_trade_control.py"
    name = "_closed_core_trade_control"
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise InfraError("native Core Trade helper unavailable")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def _cli_control_module() -> Any:  # noqa: ANN401 - protected dynamically loaded fixed helper
    """Fixed helper only; source is bound in the same protected courier snapshot."""
    path = ROOT / "scripts/linux_cli_install_control.py"
    name = "_closed_cli_install_control"
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise InfraError("native installer helper unavailable")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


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
    acceptance = document.get("si9b_acceptance_json", "")
    if type(acceptance) is not str:
        raise UsageError("invalid si9b acceptance field")
    job = RouterJob(
        str(document.get("mode")),
        str(document.get("leg")),
        tuple(args),
        root_control,
        target,
        acceptance,
        document.get("si9b_derivative_json", ""),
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
