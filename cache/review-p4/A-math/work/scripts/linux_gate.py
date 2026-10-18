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
  lint-imports, lock.py verify) and the FULL pytest suite in leg A (``PYTHONUTF8=0 LC_ALL=C``:
  strict ASCII) and in leg B (``PYTHONUTF8=1 LANG=C.UTF-8 TZ=UTC``: the router's environment).
  Each container snapshots the read-only tree into /work and installs it offline first.
* ``pytest [--leg A|B] [-- args]``, ``tool NAME``  one leg or one tool, without a verdict.
* ``arm64``  the spot check under emulation in the arm64 runner image (the router's base): pip
  check, the VP-08 import check (runtime and dev), ruff check src, ``ARM64_SPOT_TESTS``.
* ``lock --uploaded-prior-to UTC``  resolve the locks natively in the amd64 and the arm64 base
  image (network to PyPI only) and merge them (scripts/lock.py).
* ``run -- CMD``  one command in the runner image WITH network and without any secret (for the
  public market checks of Phase 3).

The transition ledger (scripts/linux_ledger.json, plan section 1): the exact Linux failures of the
tree L1 started from, each with an owner task (L2..L7) and a reason. ``gate`` compares by SET
EQUALITY: a failure that is not in the ledger is RED; a ledger entry that now passes is RED
("delete this entry"); a skip count above its ceiling is RED, and so is a ceiling above the count
(lower it); an entry owned by a task earlier than the label's task is RED. Each pytest entry also
pins HOW its node fails (``fingerprint``: the normalised "E " lines of the failure), so a new
failure inside a listed test is RED, not hidden by the entry (review finding RV-L1-01).

The ledger only shrinks, and the gate enforces it (review findings RV-L1-02 and MUT-1): every
entry must lie in ``LEDGER_BASELINE`` (the frozen L1 capture minus what L1..L5 fixed), with a
count or ceiling at or below the baseline's; an owner moves only to a later task and a fingerprint
is refreshed only with a 'changes' line of the ledger naming it. L7 deletes the ledger and the
baseline, and without a ledger the gate is strict.

A leg is judged only by the report it wrote (review finding RV-L1-03): a pytest step without a
report, with a report whose exit status is not the process's, or with fewer passed tests than
``PASSED_FLOOR`` is RED; the arm64 spot check also refuses any skip.

Every gate run writes ``observed-ledger.json`` (the failures it saw, in ledger form, with their
fingerprints), ``failures.json`` (the normalised lines behind each fingerprint) and
``summary.json`` under ``.cache/linux-gate/<label>/run-NNNN/``. No clock is read here (the clock
rule, GLOSSARY 0.5): the run directory is numbered, and the durations and the start time come
from ``trader_domain.clock`` inside the container.

Exit codes: 0 GREEN, 1 RED, 2 usage error, 3 infrastructure (Docker, image, timeout, no result).

Inside a container the same file runs as ``python -I /src/scripts/linux_gate.py inner ...`` and
pytest loads it as a plugin (``-p scripts.linux_gate``) that records every outcome as JSON.
"""

import argparse
import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import threading
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import IO, Any, Final, Protocol

ROOT: Final = Path(__file__).resolve().parent.parent
DOCKERFILE: Final = ROOT / "scripts" / "linux-runner.Dockerfile"
LEDGER_PATH: Final = ROOT / "scripts" / "linux_ledger.json"
LOG_ROOT: Final = ROOT / ".cache" / "linux-gate"
LOCK_WORK: Final = ROOT / ".cache" / "linux-lock"
IMAGE_LOCKS: Final = ("requirements.lock", "requirements-dev.lock")

EXIT_GREEN: Final = 0
EXIT_RED: Final = 1
EXIT_USAGE: Final = 2
EXIT_INFRA: Final = 3

# --- images -------------------------------------------------------------------------------------
BASE_REPOSITORY: Final = "python:3.14-slim-trixie"
# The pinned manifests of python:3.14-slim-trixie (index sha256:a2b82f3c...). amd64: the approved
# download for the runner (plan section 1); arm64: the base of the router image (deploy/router).
BASE_DIGESTS: Final[Mapping[str, str]] = {
    "amd64": "sha256:cfe2e24a75302a15934d37c2d86412893c0aa934dc3a97cbb439d04c01890ca9",
    "arm64": "sha256:7f47c8ffd4e70e88f7326b68e7df95109597ef66023a1052b7d1ec18390d2604",
}
# The index those two manifests belong to. A container is created from the index with --platform
# (docker cannot address a platform manifest of a local index by its own digest); the index is
# immutable, so it pins exactly the two manifests above.
BASE_INDEX_DIGEST: Final = "sha256:a2b82f3c48559aa0a8446d9af49826b6e2b2016f4cd2afabfe6013ec53729170"
MACHINES: Final[Mapping[str, str]] = {"amd64": "x86_64", "arm64": "aarch64"}
IMAGE_REPOSITORIES: Final[Mapping[str, str]] = {
    "amd64": "trader-linux-test",
    "arm64": "trader-linux-test-arm64",
}
PIP_COMPILE: Final[Mapping[str, str]] = {"amd64": "--compile", "arm64": "--no-compile"}
KEY_LENGTH: Final = 12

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
MEMORY_LIMIT: Final = "4g"
CACHE_VOLUME: Final = "trader-linux-cache"
HYPOTHESIS_VOLUME_PREFIX: Final = "trader-linux-hyp-"
TOOLS_LOCK: Final = "/work/.cache/.linux-gate-tools.lock"
SLOT_COUNT: Final = 3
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
# fingerprint of a listed whole-tree test (the process boundaries) covers every finding, not a
# truncated "N more items" summary (review finding RV-L1-01).
ASSERTION_DETAIL: Final = ("-o", "verbosity_assertions=2")
PYTEST_OK: Final = frozenset({0, 1})  # pytest: all passed / some failed
MYPY_OK: Final = frozenset({0, 1})  # mypy: clean / type errors (2 is a crash or a usage error)
# Fewer passed tests in a gate leg than this means the suite did not run through (review finding
# RV-L1-03: an interpreter that ends with status 0 during collection writes no report at all; a
# conftest that drops a directory passes far fewer). Measured: 15822 passed per leg in the capture
# run of the L5 fix round (.cache/linux-gate/L5-fix/run-0001, with the new baseline tests still
# red there) and more in its final runs. Phase 1-3 tests are never deleted; only L7 removes
# Windows-only tests together with their code, and lowers this with them.
PASSED_FLOOR: Final = 15_800
# The one pytest step of the arm64 spot check; every one of its tests must run (no skip).
SPOT_STEP: Final = "pytest-spot"
# The fixed arm64 spot list (plan L1; later tasks append store, vault, signing, websockets...).
# L2: the Store's file identity, names and volume rules (the router is aarch64). L3: the writer
# lock (flock, CLOEXEC, a killed holder) and the kill faults of the Store. L4: the TLS trust (the
# Debian CA bundle of the arm64 image) and one websockets contract file (reset, flow control).
ARM64_SPOT_TESTS: Final = (
    "tests/unit/risk/test_zz_amath_probe.py::test_probe_hash_of_math_outputs",
    "tests/unit/risk/test_stats.py",
    "tests/unit/risk/test_risk_math_golden.py",
    "tests/unit/risk/test_sizing.py",
    "tests/unit/risk/test_book.py",
)
_UNUSED_ARM64 = (
    "tests/unit/scaffold/test_lock.py",
    "tests/unit/store/test_volume.py",
    "tests/unit/store/test_database_names.py",
    "tests/unit/store/test_database_aliases.py",
    "tests/unit/store/test_writer_lock.py",
    "tests/unit/store/test_fault_kill.py",
    "tests/unit/transport/test_wire_and_tls.py",
    "tests/contract/stream/test_ws_transport_live.py",
)

# --- time budgets (subprocess timeouts; no clock is read by this module) -------------------------
PYTEST_TIMEOUT_S: Final = 3600
TOOLS_TIMEOUT_S: Final = 2400
ARM64_TIMEOUT_S: Final = 5400
RESOLVE_TIMEOUT_S: Final = 5400
BUILD_TIMEOUT_S: Final = 5400
QUICK_TIMEOUT_S: Final = 120
SLOT_WAIT_S: Final = 7200
SLOT_POLL_S: Final = 10
NS_PER_S: Final = 1_000_000_000

# --- ledger -------------------------------------------------------------------------------------
LEDGER_FORMAT: Final = 1
OWNER_TASKS: Final = ("L2", "L3", "L4", "L5", "L6", "L7")
UNOWNED: Final = "UNOWNED"
KINDS: Final = ("collect", "error", "failed")
TAIL_LINES: Final = 40
SKIP_LONGREPR_PARTS: Final = 3

# --- failure fingerprints (review finding RV-L1-01) ---------------------------------------------
# pytest marks the lines of an error with "E" and spaces. The fingerprint of a failure is the
# sha256 of those lines (every non-blank line when it has none), normalised so that the same
# failure gives the same fingerprint in every run: line numbers, object addresses, temporary
# paths and process ids become placeholders.
ERROR_LINE_PREFIX: Final = "E "
FINGERPRINT_SHOWN: Final = 12  # hex digits of a fingerprint shown in a message
FAILURE_LINES_KEPT: Final = 80  # normalised lines of one failure kept in the report
FAILURE_LINE_CHARS: Final = 400  # characters of one kept line
_FINGERPRINT_RE: Final = re.compile(r"[0-9a-f]{64}")
_TEMPORARY_PATH: Final = rf"(?:{re.escape(SCRATCH)}|/tmp|/var/tmp)/[^\s'\"`,;:()\[\]{{}}]*"
_NORMALISERS: Final = (
    (re.compile(r"0x[0-9a-fA-F]+"), "0x?"),
    (re.compile(_TEMPORARY_PATH), "<tmp>"),
    (re.compile(r"\.py:\d+"), ".py:N"),
    (re.compile(r"\bline \d+"), "line N"),
    (re.compile(r"\bpid[=: ]+\d+"), "pid=N"),
)

_LABEL_RE: Final = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
_TASK_RE: Final = re.compile(r"^L(\d+)(?!\d)")
_RUN_RE: Final = re.compile(r"^run-(\d{4,})$")
_MYPY_RE: Final = re.compile(
    r"^(?P<file>[^:\s][^:]*):(?P<line>\d+):(?:\d+:)? error: (?P<message>.*?)"
    r"(?:  \[(?P<code>[a-z0-9-]+)\])?$"
)


class InfraError(Exception):
    """Docker, the image or a container failed; the gate cannot judge the tree."""


class UsageError(Exception):
    """The command line asks for something the gate cannot do."""


# =================================================================================================
# Pure parts (unit-tested in tests/unit/scaffold/test_linux_gate.py)
# =================================================================================================


def image_key(dockerfile: bytes, locks: Sequence[bytes], base_digest: str) -> str:
    """The image tag key: sha256 over the Dockerfile, the locks and the base digest, 12 hex."""
    digest = hashlib.sha256()
    for part in (dockerfile, *locks, base_digest.encode("ascii")):
        digest.update(hashlib.sha256(part).digest())
    return digest.hexdigest()[:KEY_LENGTH]


def image_tag(arch: str, key: str) -> str:
    """``trader-linux-test:<key>`` (amd64) or ``trader-linux-test-arm64:<key>``."""
    return f"{IMAGE_REPOSITORIES[arch]}:{key}"


def base_reference(arch: str) -> str:
    """The pinned base manifest of ``arch`` as a tag@digest reference (the build's FROM)."""
    return f"{BASE_REPOSITORY}@{BASE_DIGESTS[arch]}"


def base_index_reference() -> str:
    """The pinned base index, for ``docker create --platform`` and ``docker pull --platform``."""
    return f"python@{BASE_INDEX_DIGEST}"


def build_args(arch: str, tag: str, key: str, context: Path) -> list[str]:
    """The ``docker build`` argument list of the runner image of ``arch``."""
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
    platform: str = "linux/amd64"
    network: bool = False
    mounts: tuple[Mount, ...] = ()
    env: tuple[tuple[str, str], ...] = ()
    labels: tuple[tuple[str, str], ...] = ()
    user: str = CONTAINER_USER


def create_args(spec: ContainerSpec, name: str) -> list[str]:
    """The ``docker create`` argument list: removed on exit, an init, never pulled, offline
    unless ``spec.network``, uid 1000, ``MEMORY_LIMIT``."""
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


def leg_command(report: str, extra: Sequence[str]) -> list[str]:
    """The pytest command of one leg: the recorder plugin, the basetemp on the ext4 volume, every
    test even when a module fails to import (the ledger lists collection errors), and the whole
    difference of a failed assertion (the fingerprints)."""
    return [
        VENV_PYTHON, "-m", "pytest", "-p", PLUGIN_MODULE, REPORT_OPTION, report,
        f"--basetemp={SCRATCH}/basetemp", "--continue-on-collection-errors", *ASSERTION_DETAIL,
        "-q", *extra,
    ]  # fmt: skip


def child_environment(extra: Mapping[str, str]) -> dict[str, str]:
    """The whole environment of a child process in the container: PATH, HOME and ``extra``."""
    return {"PATH": CONTAINER_PATH, "HOME": CONTAINER_HOME, **extra}


def validate_label(label: str) -> str:
    """A label names a log directory: letters, digits, dot, dash and underscore."""
    if _LABEL_RE.fullmatch(label) is None:
        raise UsageError(f"label {label!r} must match {_LABEL_RE.pattern}")
    return label


def task_number(label: str) -> int | None:
    """The task number of a label such as ``L3`` or ``L3-fix``; None for other labels."""
    match = _TASK_RE.match(label)
    return None if match is None else int(match[1])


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


# --- the ledger ---------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class PytestEntry:
    """A pytest node that fails on Linux today: collected, erroring or failing, in one leg, with
    the fingerprint of how it fails (``fingerprint_of``)."""

    id: str
    kind: str
    leg: str
    owner: str
    reason: str
    fingerprint: str = ""

    @property
    def key(self) -> tuple[str, str, str]:
        """What set equality compares."""
        return (self.id, self.kind, self.leg)


@dataclass(frozen=True, slots=True)
class MypyEntry:
    """``count`` mypy errors in ``file`` with ``code`` whose message starts with ``message``."""

    file: str
    code: str
    message: str
    count: int
    owner: str
    reason: str


@dataclass(frozen=True, slots=True)
class SkipEntry:
    """At most ``ceiling`` skips per leg with exactly this reason."""

    reason: str
    ceiling: int
    owner: str
    why: str


@dataclass(frozen=True, slots=True)
class Ledger:
    """The transition ledger; ``changes`` is its log of what each task changed and why."""

    pytest: tuple[PytestEntry, ...] = ()
    mypy: tuple[MypyEntry, ...] = ()
    skips: tuple[SkipEntry, ...] = ()
    changes: tuple[str, ...] = ()

    def owners(self) -> list[tuple[str, str]]:
        """``(owner, description)`` of every entry."""
        return [
            *((e.owner, f"pytest {e.id} [{e.kind}, leg {e.leg}]") for e in self.pytest),
            *((e.owner, f"mypy {e.file} [{e.code}] {e.message!r}") for e in self.mypy),
            *((e.owner, f"skip {e.reason!r}") for e in self.skips),
        ]


def _text(entry: Mapping[str, object], name: str, problems: list[str], where: str) -> str:
    value = entry.get(name)
    if not isinstance(value, str) or not value.strip():
        problems.append(f"{where}: '{name}' must be a non-empty string")
        return ""
    return value


def _count(entry: Mapping[str, object], name: str, problems: list[str], where: str) -> int:
    value = entry.get(name)
    if not isinstance(value, int) or isinstance(value, bool) or value < 1:
        problems.append(f"{where}: '{name}' must be a positive integer")
        return 0
    return value


def _owner(entry: Mapping[str, object], problems: list[str], where: str) -> str:
    owner = entry.get("owner")
    if owner not in OWNER_TASKS:
        problems.append(f"{where}: owner {owner!r} is not one of {list(OWNER_TASKS)}")
        return ""
    return str(owner)


def _fingerprint(entry: Mapping[str, object], problems: list[str], where: str) -> str:
    value = entry.get("fingerprint")
    if not isinstance(value, str) or _FINGERPRINT_RE.fullmatch(value) is None:
        problems.append(
            f"{where}: 'fingerprint' must be the 64 lowercase hex digits of the failure "
            "(observed-ledger.json of a gate run gives it)"
        )
        return ""
    return value


def _changes(document: Mapping[str, object], problems: list[str]) -> tuple[str, ...]:
    value = document.get("changes", [])
    if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
        problems.append("ledger: 'changes' must be a list of strings")
        return ()
    return tuple(value)


def _entries(document: Mapping[str, object], name: str, problems: list[str]) -> list[Any]:
    value = document.get(name, [])
    if not isinstance(value, list) or not all(isinstance(item, dict) for item in value):
        problems.append(f"ledger: '{name}' must be a list of objects")
        return []
    return value


def _pytest_entries(document: Mapping[str, object], problems: list[str]) -> list[PytestEntry]:
    entries: list[PytestEntry] = []
    for index, item in enumerate(_entries(document, "pytest", problems)):
        where = f"ledger pytest[{index}]"
        kind, leg = item.get("kind"), item.get("leg")
        if kind not in KINDS:
            problems.append(f"{where}: kind {kind!r} is not one of {list(KINDS)}")
        if leg not in LEGS:
            problems.append(f"{where}: leg {leg!r} is not one of {list(LEGS)}")
        entries.append(
            PytestEntry(
                id=_text(item, "id", problems, where),
                kind=str(kind),
                leg=str(leg),
                owner=_owner(item, problems, where),
                reason=_text(item, "reason", problems, where),
                fingerprint=_fingerprint(item, problems, where),
            )
        )
    return entries


def _mypy_entries(document: Mapping[str, object], problems: list[str]) -> list[MypyEntry]:
    entries: list[MypyEntry] = []
    for index, item in enumerate(_entries(document, "mypy", problems)):
        where = f"ledger mypy[{index}]"
        code = item.get("code")
        if not isinstance(code, str):
            problems.append(f"{where}: 'code' must be a string")
        entries.append(
            MypyEntry(
                file=_text(item, "file", problems, where),
                code=str(code),
                message=_text(item, "message", problems, where),
                count=_count(item, "count", problems, where),
                owner=_owner(item, problems, where),
                reason=_text(item, "reason", problems, where),
            )
        )
    return entries


def _skip_entries(document: Mapping[str, object], problems: list[str]) -> list[SkipEntry]:
    entries: list[SkipEntry] = []
    for index, item in enumerate(_entries(document, "skips", problems)):
        where = f"ledger skips[{index}]"
        entries.append(
            SkipEntry(
                reason=_text(item, "reason", problems, where),
                ceiling=_count(item, "ceiling", problems, where),
                owner=_owner(item, problems, where),
                why=_text(item, "why", problems, where),
            )
        )
    return entries


def _duplicates(keys: Iterable[object]) -> list[object]:
    return sorted((key for key, n in Counter(keys).items() if n > 1), key=repr)


def parse_ledger(document: object) -> tuple[Ledger, list[str]]:
    """The ledger and every structural problem of it (an unowned entry, a missing fingerprint
    and a duplicated entry are problems). ``load_ledger`` adds the baseline's problems."""
    if not isinstance(document, dict):
        return Ledger(), ["ledger: the document is not a JSON object"]
    problems: list[str] = []
    if document.get("format") != LEDGER_FORMAT:
        problems.append(f"ledger: 'format' must be {LEDGER_FORMAT}")
    ledger = Ledger(
        pytest=tuple(_pytest_entries(document, problems)),
        mypy=tuple(_mypy_entries(document, problems)),
        skips=tuple(_skip_entries(document, problems)),
        changes=_changes(document, problems),
    )
    mypy_keys = ((e.file, e.code, e.message) for e in ledger.mypy)
    problems += [
        f"ledger: pytest entry {k} is listed twice"
        for k in _duplicates(e.key for e in ledger.pytest)
    ]
    problems += [f"ledger: mypy entry {k} is listed twice" for k in _duplicates(mypy_keys)]
    problems += [
        f"ledger: skip reason {k!r} is listed twice"
        for k in _duplicates(e.reason for e in ledger.skips)
    ]
    return ledger, problems


# --- the frozen baseline (review findings RV-L1-02 and MUT-1) -----------------------------------


@dataclass(frozen=True, slots=True)
class Baseline:
    """What the ledger may still hold. pytest rows ``(node id, kind, leg, owner, fingerprint)``,
    mypy rows ``(file, code, message prefix, count, owner)``, skip rows
    ``(reason, ceiling, owner)``."""

    pytest: tuple[tuple[str, str, str, str, str], ...] = ()
    mypy: tuple[tuple[str, str, str, int, str], ...] = ()
    skips: tuple[tuple[str, int, str], ...] = ()


# The ledger only shrinks (plan section 1). This is the L1 capture
# (.cache/linux-gate/L1/run-0005/observed-ledger.json, HEAD f3d76a2: 38 pytest, 24 mypy and 4 skip
# entries) minus every entry that L1..L5 fixed, frozen with the fingerprint of each failure as the
# L5 fix round measured it (.cache/linux-gate/L5-fix). A ledger entry outside it, a count or a
# ceiling above it, an owner moved to an earlier task, and an owner moved to a later task or a
# fingerprint refreshed without a 'changes' line of the ledger that names it, are problems: the
# gate is RED. tests/unit/scaffold/test_linux_gate.py pins the sha256 of this table, so widening it
# takes three visible edits. L7 deletes it together with the ledger.
_VAULT_TESTS: Final = "tests/unit/vault/test_commands.py::"
_BOUNDARY_TEST: Final = (
    "tests/architecture/test_process_boundaries.py::"
    "test_every_import_respects_the_process_boundaries"
)
# "E   ModuleNotFoundError: No module named 'pywintypes'" (the Windows vault, imported on Linux).
_FP_NO_PYWINTYPES: Final = "4077f6eeaa6cbf2d719b48a06b56bf6d1cea648d223022391537badf6e0f73c1"
# python -m trader.admin.vault fails on that import (the two subprocess tests of the vault).
_FP_VAULT_PIPE: Final = "26afff6cfafc639ab2fc7dc5ff71460ac13a5f7cd7745b55f9d9a97588bf6b88"
_FP_VAULT_USAGE: Final = "b3f2e8145e9a733f7d83bbf17f02de6b7d985296c576a951be5545d60aa4015a"
# Exactly the three IMP-3 findings of windows.py (pywintypes, win32cred, win32crypt), no other.
_FP_BOUNDARY: Final = "035b2369db979e3797d6801c5aa5b580e364a3614a25e266a84d92d2eb1e8e47"
# (node id, kind, owner, fingerprint): each listed in both legs, with the same fingerprint.
_BASELINE_NODES: Final = (
    ("tests/unit/ctl/test_entry.py", "collect", "L6", _FP_NO_PYWINTYPES),
    ("tests/unit/ctl/test_key_model_wiring.py", "collect", "L6", _FP_NO_PYWINTYPES),
    ("tests/unit/ctl/test_market_entry.py", "collect", "L6", _FP_NO_PYWINTYPES),
    (f"{_VAULT_TESTS}test_main_runs_a_command_with_the_pieces_it_composes", "failed", "L6",
     _FP_NO_PYWINTYPES),
    (f"{_VAULT_TESTS}test_main_without_a_terminal_stores_nothing", "failed", "L6",
     _FP_NO_PYWINTYPES),
    (f"{_VAULT_TESTS}test_python_dash_m_refuses_a_secret_from_a_pipe_and_stores_nothing",
     "failed", "L6", _FP_VAULT_PIPE),
    (f"{_VAULT_TESTS}test_python_dash_m_without_arguments_prints_usage_and_exits_2", "failed",
     "L6", _FP_VAULT_USAGE),
    (_BOUNDARY_TEST, "failed", "L7", _FP_BOUNDARY),
)  # fmt: skip
LEDGER_BASELINE: Final = Baseline(
    pytest=tuple(
        (node, kind, leg, owner, fingerprint)
        for node, kind, owner, fingerprint in _BASELINE_NODES
        for leg in LEGS
    ),
    mypy=(
        ("src/trader/admin/vault/console.py", "name-defined", 'Name "msvcrt" is not defined', 1,
         "L6"),
        ("src/trader/admin/vault/console.py", "unreachable", "Statement is unreachable", 1, "L6"),
        ("tests/unit/vault/test_windows_real.py", "unreachable", "Statement is unreachable", 1,
         "L7"),
        ("tests/unit/vault/test_windows_real.py", "unused-ignore",
         'Unused "type: ignore" comment', 3, "L7"),
    ),
    skips=(
        ("needs the Windows APIs", 113, "L7"),
        ("the Windows Credential Manager exists on Windows only", 2, "L7"),
    ),
)  # fmt: skip


def baseline_of(ledger: Ledger) -> Baseline:
    """The baseline that holds exactly ``ledger`` (how a capture is frozen; tests use it)."""
    return Baseline(
        pytest=tuple((e.id, e.kind, e.leg, e.owner, e.fingerprint) for e in ledger.pytest),
        mypy=tuple((e.file, e.code, e.message, e.count, e.owner) for e in ledger.mypy),
        skips=tuple((e.reason, e.ceiling, e.owner) for e in ledger.skips),
    )


def baseline_digest(baseline: Baseline) -> str:
    """sha256 of the baseline in a canonical JSON form (pinned by the tests)."""
    document = {
        "pytest": sorted(list(row) for row in baseline.pytest),
        "mypy": sorted([list(row) for row in baseline.mypy], key=repr),
        "skips": sorted([list(row) for row in baseline.skips], key=repr),
    }
    text = json.dumps(document, sort_keys=True, ensure_ascii=True, separators=(",", ":"))
    return hashlib.sha256(text.encode("ascii")).hexdigest()


def _recorded(changes: Sequence[str], *tokens: str) -> bool:
    """True when one line of ``changes`` names every token."""
    return any(all(token in line for token in tokens) for line in changes)


def _owner_move(
    subject: str, token: str, owner: str, frozen: str, changes: Sequence[str]
) -> list[str]:
    """An owner may only move to a later task, and the move must be recorded in 'changes'."""
    current, before = task_number(owner), task_number(frozen)
    if owner == frozen or current is None or before is None:
        return []  # same owner, or an owner the structural check already refuses
    if current < before:
        earlier = (
            f"ledger: {subject}: owner {owner} is earlier than the baseline's {frozen} (an owner "
            "only moves to a later task)"
        )
        return [earlier]
    if _recorded(changes, token, owner):
        return []
    unrecorded = (
        f"ledger: {subject}: owner moved from {frozen} to {owner} without a 'changes' line that "
        f"names {token!r} and {owner}"
    )
    return [unrecorded]


def _outside(subject: str) -> str:
    return (f"ledger: {subject} is not in the frozen baseline: the ledger only shrinks (fix the "
            "failure; a new one is never listed)")  # fmt: skip


def _pytest_baseline_problems(ledger: Ledger, baseline: Baseline) -> list[str]:
    frozen = {(i, k, leg): (owner, fp) for i, k, leg, owner, fp in baseline.pytest}
    problems: list[str] = []
    for entry in ledger.pytest:
        subject = f"pytest entry {entry.id} [{entry.kind}, leg {entry.leg}]"
        known = frozen.get(entry.key)
        if known is None:
            problems.append(_outside(subject))
            continue
        owner, fingerprint = known
        problems += _owner_move(subject, entry.id, entry.owner, owner, ledger.changes)
        shown = entry.fingerprint[:FINGERPRINT_SHOWN]
        if entry.fingerprint != fingerprint and not _recorded(ledger.changes, entry.id, shown):
            problems.append(
                f"ledger: {subject}: fingerprint {shown} is not the baseline's "
                f"{fingerprint[:FINGERPRINT_SHOWN]} and no 'changes' line names {entry.id} with "
                f"{shown} (refresh a fingerprint only on purpose, with the reason)"
            )
    return problems


def _mypy_baseline_problems(ledger: Ledger, baseline: Baseline) -> list[str]:
    frozen = {(f, c, m): (count, owner) for f, c, m, count, owner in baseline.mypy}
    problems: list[str] = []
    for entry in ledger.mypy:
        subject = f"mypy entry {entry.file} [{entry.code}] {entry.message!r}"
        known = frozen.get((entry.file, entry.code, entry.message))
        if known is None:
            problems.append(_outside(subject))
            continue
        count, owner = known
        if entry.count > count:
            problems.append(f"ledger: {subject}: count {entry.count} is above the baseline's "
                            f"{count}")  # fmt: skip
        problems += _owner_move(subject, entry.file, entry.owner, owner, ledger.changes)
    return problems


def _skip_baseline_problems(ledger: Ledger, baseline: Baseline) -> list[str]:
    frozen = {reason: (ceiling, owner) for reason, ceiling, owner in baseline.skips}
    problems: list[str] = []
    for entry in ledger.skips:
        subject = f"skip entry {entry.reason!r}"
        known = frozen.get(entry.reason)
        if known is None:
            problems.append(_outside(subject))
            continue
        ceiling, owner = known
        if entry.ceiling > ceiling:
            problems.append(f"ledger: {subject}: ceiling {entry.ceiling} is above the baseline's "
                            f"{ceiling}")  # fmt: skip
        problems += _owner_move(subject, entry.reason, entry.owner, owner, ledger.changes)
    return problems


def baseline_problems(ledger: Ledger, baseline: Baseline) -> list[str]:
    """Every way ``ledger`` holds more than ``baseline`` allows (module docstring)."""
    return [
        *_pytest_baseline_problems(ledger, baseline),
        *_mypy_baseline_problems(ledger, baseline),
        *_skip_baseline_problems(ledger, baseline),
    ]


def load_ledger(path: Path, baseline: Baseline | None = None) -> tuple[Ledger, list[str]]:
    """The ledger file and its problems: the structural ones and those against ``baseline``
    (``LEDGER_BASELINE`` when None). A missing file is the empty ledger (the strict gate of L7
    and later)."""
    if not path.is_file():
        return Ledger(), []
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return Ledger(), [f"ledger: {path.name} cannot be read ({exc})"]
    ledger, problems = parse_ledger(document)
    frozen = LEDGER_BASELINE if baseline is None else baseline
    return ledger, [*problems, *baseline_problems(ledger, frozen)]


@dataclass
class Observed:
    """What one gate run saw. ``reports`` holds the pytest report of each leg (None when the leg
    wrote none); ``fingerprints`` and ``failure_lines`` describe each failure."""

    step_exits: dict[str, int] = field(default_factory=dict)
    step_tails: dict[str, str] = field(default_factory=dict)
    mypy_errors: list[MypyError] = field(default_factory=list)
    failures: set[tuple[str, str, str]] = field(default_factory=set)
    skips: dict[str, Counter[str]] = field(default_factory=dict)
    reports: dict[str, Mapping[str, Any] | None] = field(default_factory=dict)
    fingerprints: dict[tuple[str, str, str], str] = field(default_factory=dict)
    failure_lines: dict[tuple[str, str, str], list[str]] = field(default_factory=dict)

    def reported_legs(self) -> list[str]:
        """The legs that wrote a report, in leg order."""
        return [leg for leg in LEGS if isinstance(self.reports.get(leg), Mapping)]


def match_mypy(
    entries: Sequence[MypyEntry], errors: Sequence[MypyError]
) -> tuple[list[MypyError], dict[MypyEntry, int]]:
    """Assign each error to the entry with the longest matching message prefix."""
    counts = dict.fromkeys(entries, 0)
    ordered = sorted(entries, key=lambda entry: (-len(entry.message), entry.file, entry.code))
    unmatched: list[MypyError] = []
    for error in errors:
        for entry in ordered:
            if (
                entry.file == error.file
                and entry.code == error.code
                and error.message.startswith(entry.message)
            ):
                counts[entry] += 1
                break
        else:
            unmatched.append(error)
    return unmatched, counts


def expected_steps() -> list[tuple[str, frozenset[int]]]:
    """Every step a gate run must report and the exit codes it may end with. The setup steps
    and the tools other than mypy must pass outright; mypy and pytest are judged by the ledger."""
    steps = [(f"{c}:{s}", EXIT_ZERO) for c in GATE_CONTAINERS for s in SETUP_STEPS]
    steps += [(s, MYPY_OK if s == "mypy" else EXIT_ZERO) for s in TOOL_STEPS]
    steps += [(f"pytest-{leg}", PYTEST_OK) for leg in LEGS]
    return steps


def _step_findings(observed: Observed) -> list[str]:
    findings: list[str] = []
    for step, allowed in expected_steps():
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
            findings += report_problems(step, code, observed.reports.get(leg), floor=PASSED_FLOOR)
    return findings


def _mypy_findings(ledger: Ledger, observed: Observed) -> list[str]:
    unmatched, counts = match_mypy(ledger.mypy, observed.mypy_errors)
    findings = [
        f"new mypy error {e.file}:{e.line} [{e.code}] {e.message}" for e in sorted(unmatched)
    ]
    for entry, seen in counts.items():
        if seen == 0:
            findings.append(f"mypy entry {entry.file} [{entry.code}] {entry.message!r} now "
                            "passes: delete this entry")  # fmt: skip
        elif seen != entry.count:
            findings.append(f"mypy entry {entry.file} [{entry.code}] {entry.message!r}: the "
                            f"ledger says {entry.count}, the run saw {seen}")  # fmt: skip
    return findings


def _pytest_findings(ledger: Ledger, observed: Observed) -> list[str]:
    """New failures; listed nodes that fail differently (fingerprint); listed nodes that pass in
    a leg that wrote a report (a leg without one is judged by ``_report_findings``)."""
    listed = {entry.key: entry for entry in ledger.pytest}
    reported = set(observed.reported_legs())
    findings = [
        f"new pytest {kind} in leg {leg}: {node}"
        for node, kind, leg in sorted(observed.failures - set(listed))
    ]
    for key, entry in sorted(listed.items()):
        node, kind, leg = key
        if key in observed.failures:
            seen = observed.fingerprints.get(key, "")
            if seen != entry.fingerprint:
                findings.append(
                    f"pytest entry {node} [{kind}, leg {leg}] fails differently now: fingerprint "
                    f"{seen[:FINGERPRINT_SHOWN]}, the ledger says "
                    f"{entry.fingerprint[:FINGERPRINT_SHOWN]} (failures.json of the run shows "
                    "how it fails)"
                )
        elif leg in reported:
            findings.append(
                f"pytest entry {node} [{kind}, leg {leg}] now passes: delete this entry"
            )
    return findings


def _skip_findings(ledger: Ledger, observed: Observed) -> list[str]:
    """Skip counts against the ceilings, in the legs that wrote a report: a count above its
    ceiling, and a ceiling above the largest count (review finding MUT-1: a ceiling follows the
    run exactly, like a pytest entry, so slack never hides new skips), are RED."""
    legs = observed.reported_legs()
    if not legs:
        return []
    findings: list[str] = []
    ceilings = {entry.reason: entry.ceiling for entry in ledger.skips}
    reasons = set(ceilings).union(*(set(observed.skips.get(leg, Counter())) for leg in legs))
    for reason in sorted(reasons):
        ceiling = ceilings.get(reason, 0)
        seen = {leg: observed.skips.get(leg, Counter())[reason] for leg in legs}
        for leg, count in seen.items():
            if count > ceiling:
                findings.append(f"skip {reason!r} in leg {leg}: {count} above the ceiling "
                                f"{ceiling}")  # fmt: skip
        most = max(seen.values())
        if reason in ceilings and most == 0:
            findings.append(f"skip entry {reason!r} now has no skip: delete this entry")
        elif reason in ceilings and most < ceiling:
            findings.append(f"skip entry {reason!r}: the ceiling {ceiling} is above the {most} "
                            f"skips of this run: lower it to {most}")  # fmt: skip
    return findings


def _owner_findings(ledger: Ledger, label: str) -> list[str]:
    task = task_number(label)
    if task is None:
        return []
    return [
        f"{description} is owned by {owner}, a task before {label}: fix it or move it"
        for owner, description in ledger.owners()
        if (number := task_number(owner)) is not None and number < task
    ]


def compare(ledger: Ledger, observed: Observed, label: str) -> tuple[list[str], list[str]]:
    """The RED findings and the notes of one gate run (no finding means GREEN)."""
    notes: list[str] = []
    findings = [
        *_step_findings(observed),
        *_report_findings(observed),
        *_mypy_findings(ledger, observed),
        *_pytest_findings(ledger, observed),
        *_skip_findings(ledger, observed),
        *_owner_findings(ledger, label),
    ]
    if task_number(label) is None and ledger != Ledger():
        notes.append(f"owner order not checked: {label!r} is not a task label (L<n>)")
    return findings, notes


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


def observed_ledger(ledger: Ledger, observed: Observed, about: Mapping[str, str]) -> dict[str, Any]:
    """The failures a run saw in ledger form, with their fingerprints; owners and reasons copied
    where the key matches."""
    known_pytest = {entry.key: entry for entry in ledger.pytest}
    known_skips = {entry.reason: entry for entry in ledger.skips}
    pytest_rows = []
    for node, kind, leg in sorted(observed.failures):
        known = known_pytest.get((node, kind, leg))
        pytest_rows.append(
            {
                "id": node,
                "kind": kind,
                "leg": leg,
                "owner": known.owner if known else UNOWNED,
                "reason": known.reason if known else "",
                "fingerprint": observed.fingerprints.get((node, kind, leg), ""),
            }
        )
    unmatched, counts = match_mypy(ledger.mypy, observed.mypy_errors)
    grouped = Counter((e.file, e.code, e.message) for e in unmatched)
    mypy_rows = [
        {
            "file": e.file,
            "code": e.code,
            "message": e.message,
            "count": n,
            "owner": e.owner,
            "reason": e.reason,
        }
        for e, n in counts.items()
        if n
    ]
    mypy_rows += [
        {"file": f, "code": c, "message": m, "count": n, "owner": UNOWNED, "reason": ""}
        for (f, c, m), n in sorted(grouped.items())
    ]
    reasons = set().union(*(set(counts) for counts in observed.skips.values()))
    skip_rows = []
    for reason in sorted(reasons):
        ceiling = max(observed.skips.get(leg, Counter())[reason] for leg in LEGS)
        known_skip = known_skips.get(reason)
        skip_rows.append(
            {
                "reason": reason,
                "ceiling": ceiling,
                "owner": known_skip.owner if known_skip else UNOWNED,
                "why": known_skip.why if known_skip else "",
            }
        )
    return {
        "format": LEDGER_FORMAT,
        **about,
        "pytest": pytest_rows,
        "mypy": mypy_rows,
        "skips": skip_rows,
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
    carries its fingerprint and the normalised lines behind it (``failure_lines``)."""

    def __init__(self) -> None:
        """Start empty."""
        self.outcomes: Counter[str] = Counter()
        self.failures: list[dict[str, Any]] = []
        self.skips: Counter[str] = Counter()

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
            self.outcomes["skipped"] += 1
            self.skips[skip_reason(getattr(report, "longrepr", ""))] += 1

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
            self.outcomes["skipped"] += 1
            self.skips[skip_reason(getattr(report, "longrepr", ""))] += 1

    def document(self, exit_status: int, deselected: int) -> dict[str, Any]:
        """The report written at the end of the session."""
        return {
            "exit_status": exit_status,
            "outcomes": dict(sorted(self.outcomes.items())),
            "deselected": deselected,
            "failures": self.failures,
            "skips": dict(sorted(self.skips.items())),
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
    0755, modification times kept (the mypy cache depends on them). Only regular files are
    copied; anything else is counted as skipped."""
    files = skipped = 0
    directories: list[tuple[Path, os.stat_result]] = []
    for current, subdirectories, names in source.walk(top_down=True):
        subdirectories[:] = sorted(set(subdirectories) - PRUNED_DIRECTORIES)
        destination = target / current.relative_to(source)
        destination.mkdir(mode=DIRECTORY_MODE, exist_ok=True)
        destination.chmod(DIRECTORY_MODE)
        for name in sorted(names):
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


def _run_captured(command: Sequence[str], environment: Mapping[str, str]) -> tuple[int, str]:
    done = subprocess.run(
        list(command),
        cwd=WORK,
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

    def __init__(self, source: Path) -> None:
        self.source = source
        self.watch = _Stopwatch(source)
        self.steps: dict[str, dict[str, Any]] = {}

    def step(self, name: str, command: Sequence[str], environment: Mapping[str, str]) -> int:
        print(f"===== {name}: {' '.join(command)}", flush=True)
        start = self.watch.now_ns()
        code, output = _run_captured(command, environment)
        self.steps[name] = {"exit": code, "seconds": self.watch.seconds_since(start),
                            "tail": _tail(output)}  # fmt: skip
        if name == "mypy":
            self.steps[name]["errors"] = [
                {"file": e.file, "line": e.line, "code": e.code, "message": e.message}
                for e in parse_mypy(output)
            ]
        return code

    def prepare(self) -> bool:
        """Snapshot and offline editable install; False if either failed."""
        print("===== snapshot", flush=True)
        start = self.watch.now_ns()
        try:
            counts = snapshot(self.source, Path(WORK))
        except OSError as exc:
            self.steps["snapshot"] = {"exit": 1, "seconds": 0.0, "tail": str(exc)}
            return False
        self.steps["snapshot"] = {"exit": 0, "seconds": self.watch.seconds_since(start),
                                  "tail": json.dumps(counts), **counts}  # fmt: skip
        return self.step("install", INSTALL_COMMAND, child_environment(TOOLS_ENVIRONMENT)) == 0

    def tools(self, names: Sequence[str]) -> None:
        """The tool steps, serialised across containers by a flock on the shared cache."""
        import fcntl  # noqa: PLC0415 - Linux only, container only

        with Path(TOOLS_LOCK).open("a", encoding="utf-8") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            for name in names:
                self.step(name, TOOL_COMMANDS[name], child_environment(TOOLS_ENVIRONMENT))

    def pytest(self, leg: str, extra: Sequence[str], step: str = "") -> None:
        """One pytest leg; the plugin's report goes into the result."""
        name = step or f"pytest-{leg}"
        report = Path(SCRATCH) / f"report-{name}.json"
        command = leg_command(str(report), extra)
        print(f"===== {name}: {' '.join(command)}", flush=True)
        start = self.watch.now_ns()
        done = subprocess.run(
            command, cwd=WORK, env=child_environment(LEG_ENVIRONMENTS[leg]), check=False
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
    """The container side of every subcommand."""
    run = _InnerRun(Path(SOURCE_MOUNT))
    if not run.prepare():
        return run.finish()
    if args.mode == "tools":
        run.tools(args.only or TOOL_STEPS)
    elif args.mode == "pytest":
        run.pytest(args.leg, args.rest)
    elif args.mode == "arm64":
        environment = child_environment(TOOLS_ENVIRONMENT)
        run.step("pip-check", (VENV_PYTHON, "-m", "pip", "check"), environment)
        vp08 = (VENV_PYTHON, "-I", "scripts/vp08_import_check.py")
        run.step("vp08-runtime", vp08, environment)
        run.step("vp08-dev", (*vp08, "--dev"), environment)
        run.step("ruff-src", ("ruff", "check", "--no-cache", "src"), environment)
        run.pytest("B", list(ARM64_SPOT_TESTS), step="pytest-spot")
    elif args.mode == "run":
        start = run.watch.now_ns()
        done = subprocess.run(
            args.rest, cwd=WORK, env=child_environment(TOOLS_ENVIRONMENT), check=False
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
    """Build the runner image of ``arch`` unless it exists already; return its tag."""
    tag, key = runner_tag(arch)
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


def _copy_stream(stream: IO[bytes] | None, handle: IO[bytes], *, echo: bool) -> None:
    """Copy a child's output line by line into ``handle`` (and to the terminal if ``echo``)."""
    if stream is None:
        return
    for chunk in iter(stream.readline, b""):
        handle.write(chunk)
        if echo:
            sys.stdout.buffer.write(chunk)
            sys.stdout.buffer.flush()


def run_container(
    spec: ContainerSpec, log: Path, timeout_s: int, *, echo: bool = False
) -> ContainerOutcome:
    """Run one container in a slot; its output goes to ``log`` (and the terminal if ``echo``)."""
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


def git_head(root: Path = ROOT) -> str:
    """The commit of HEAD, read from .git without running git."""
    git = root / ".git"
    try:
        head = (git / "HEAD").read_text(encoding="utf-8").strip()
        if not head.startswith("ref: "):
            return head
        ref = head.removeprefix("ref: ")
        if (git / ref).is_file():
            return (git / ref).read_text(encoding="utf-8").strip()
        for line in (git / "packed-refs").read_text(encoding="utf-8").splitlines():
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


def leg_spec(tag: str, label: str, leg: str, extra: Sequence[str] = ()) -> ContainerSpec:
    """One leg: an anonymous ext4 volume for the basetemp and the leg's Hypothesis volume."""
    return ContainerSpec(
        image=tag,
        command=inner_command("pytest", f"--leg={leg}", rest=extra),
        mounts=(
            source_mount(ROOT),
            Mount(target=SCRATCH),
            Mount(target=HYPOTHESIS_DIRECTORY, source=f"{HYPOTHESIS_VOLUME_PREFIX}{leg}"),
        ),
        labels=_labels(label, f"pytest-{leg}"),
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


def gate_main(label: str) -> int:
    """GATE(label): the tools and both legs against the ledger."""
    ledger, ledger_problems = load_ledger(LEDGER_PATH)
    tag = ensure_image("amd64")
    run_dir = new_run_directory(label)
    print(f"gate {label}: image {tag}, logs {shown(run_dir)}", flush=True)
    jobs = {"tools": (tools_spec(tag, label), TOOLS_TIMEOUT_S)}
    jobs |= {f"pytest-{leg}": (leg_spec(tag, label, leg), PYTEST_TIMEOUT_S) for leg in LEGS}
    outcomes = _run_parallel(jobs, run_dir)
    summary: dict[str, Any] = {
        "label": label,
        "run": run_dir.name,
        "head": git_head(),
        "image": {"tag": tag, "id": _image_id(tag)},
        "locks": {name: _sha256_of(ROOT / name) for name in IMAGE_LOCKS},
        "ledger_sha256": _sha256_of(LEDGER_PATH),
        "baseline_sha256": baseline_digest(LEDGER_BASELINE),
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
    findings, notes = compare(ledger, observed, label)
    findings = ledger_problems + findings
    about = {"label": label, "run": run_dir.name, "head": summary["head"]}
    _write_json(run_dir / "observed-ledger.json", observed_ledger(ledger, observed, about))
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
        print(f"RED {label}: {len(findings)} finding(s) against the ledger; {legs}; {where}")
        return EXIT_RED
    print(f"GREEN {label}: ledger-exact ({len(ledger.pytest)} pytest, {len(ledger.mypy)} mypy, "
          f"{len(ledger.skips)} skip entries); {legs}; {where}")  # fmt: skip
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


def arm64_main(label: str) -> int:
    """The arm64 spot check under emulation."""
    tag = ensure_image("arm64")
    spec = ContainerSpec(
        image=tag,
        command=inner_command("arm64"),
        platform="linux/arm64",
        mounts=(source_mount(ROOT), Mount(target=SCRATCH)),
        labels=_labels(label, "arm64"),
    )
    return _single("arm64", spec, label, ARM64_TIMEOUT_S)


def resolve_spec(arch: str, cutoff: str) -> ContainerSpec:
    """One native resolution in the pinned base image of ``arch``, with network (PyPI)."""
    command = (
        "python", "-I", f"{SOURCE_MOUNT}/scripts/lock.py", "--root", SOURCE_MOUNT, "resolve",
        "--arch", MACHINES[arch], "--hold-from", f"{SOURCE_MOUNT}/requirements-dev.lock",
        "--uploaded-prior-to", cutoff, "--image", BASE_DIGESTS[arch], "--out", "-",
    )  # fmt: skip
    return ContainerSpec(
        image=base_index_reference(),
        command=command,
        platform=f"linux/{arch}",
        network=True,
        mounts=(source_mount(ROOT),),
        env=(("HOME", "/nonexistent"),),
        labels=_labels("lock", f"resolve-{arch}"),
    )


def _resolve_one(arch: str, cutoff: str, run_dir: Path) -> Path:
    name = acquire_slot(resolve_spec(arch, cutoff))
    out = run_dir / f"{MACHINES[arch]}.json"
    try:
        with out.open("wb") as stdout, (run_dir / f"{MACHINES[arch]}.log").open("wb") as stderr:
            done = subprocess.run(
                ["docker", "start", "--attach", name],
                stdout=stdout,
                stderr=stderr,
                check=False,
                timeout=RESOLVE_TIMEOUT_S,
            )
    except BaseException:
        _kill(name)
        raise
    if done.returncode != 0:
        raise InfraError(f"resolve {MACHINES[arch]} failed (exit {done.returncode}); see the log")
    return out


def lock_main(cutoff: str) -> int:
    """Resolve natively on both architectures (in parallel) and merge into the tree."""
    # The amd64 base is the approved download; the arm64 base is the local base of the router image.
    print(f"pulling linux/amd64 of {base_index_reference()} ({BASE_DIGESTS['amd64']})", flush=True)
    pull = ["docker", "pull", "--platform", "linux/amd64", base_index_reference()]
    pulled = _docker(pull, BUILD_TIMEOUT_S)
    if pulled.returncode != 0:
        detail = (pulled.stderr or pulled.stdout).strip().splitlines()[-1:]
        raise InfraError(f"cannot pull linux/amd64 of {base_index_reference()}: {detail}")
    run_dir = new_run_directory("lock", LOCK_WORK)
    paths: dict[str, Path | InfraError] = {}

    def work(arch: str) -> None:
        try:
            paths[arch] = _resolve_one(arch, cutoff, run_dir)
        except InfraError as exc:
            paths[arch] = exc

    threads = [threading.Thread(target=work, args=(arch,)) for arch in BASE_DIGESTS]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    errors = [f"{arch}: {value}" for arch, value in paths.items() if isinstance(value, InfraError)]
    if errors:
        print(f"RED lock: {'; '.join(errors)} ({shown(run_dir)})")
        return EXIT_INFRA
    merge = [sys.executable, "-I", str(ROOT / "scripts" / "lock.py"), "merge"]
    merge += [f"--{MACHINES[arch]}={paths[arch]}" for arch in BASE_DIGESTS]
    done = subprocess.run(merge, check=False, timeout=QUICK_TIMEOUT_S)
    verdict = "GREEN" if done.returncode == 0 else "RED"
    print(f"{verdict} lock: merge and verify exit {done.returncode}; resolutions in "
          f"{shown(run_dir)}")  # fmt: skip
    return EXIT_GREEN if done.returncode == 0 else EXIT_RED


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n", maxsplit=1)[0])
    commands = parser.add_subparsers(dest="command", required=True)
    image = commands.add_parser("image", help="build the runner image if its key changed")
    image.add_argument("--rebuild", action="store_true")
    image.add_argument("--arch", choices=sorted(BASE_DIGESTS), default="amd64")
    gate = commands.add_parser("gate", help="GATE(label): tools and both legs vs the ledger")
    gate.add_argument("--label", required=True)
    pytest_parser = commands.add_parser("pytest", help="one pytest leg, no verdict")
    pytest_parser.add_argument("--leg", choices=LEGS, default="B")
    pytest_parser.add_argument("--label", default="adhoc")
    pytest_parser.add_argument("rest", nargs=argparse.REMAINDER)
    tool = commands.add_parser("tool", help="one tool step (or all)")
    tool.add_argument("name", choices=(*TOOL_STEPS, "all"))
    tool.add_argument("--label", default="adhoc")
    arm64 = commands.add_parser("arm64", help="the arm64 spot check under emulation")
    arm64.add_argument("--label", required=True)
    lock = commands.add_parser("lock", help="resolve on both architectures and merge")
    lock.add_argument("--uploaded-prior-to", required=True, metavar="UTC_INSTANT")
    run = commands.add_parser("run", help="one command with network, no secrets")
    run.add_argument("--label", default="run")
    run.add_argument("rest", nargs=argparse.REMAINDER)
    inner = commands.add_parser("inner", help=argparse.SUPPRESS)
    inner.add_argument("mode", choices=("tools", "pytest", "arm64", "run"))
    inner.add_argument("--only", action="append", choices=TOOL_STEPS)
    inner.add_argument("--leg", choices=LEGS, default="B")
    inner.add_argument("rest", nargs=argparse.REMAINDER)
    return parser


def _rest(values: Sequence[str]) -> list[str]:
    return list(values[1:]) if values[:1] == ["--"] else list(values)


def _dispatch(args: argparse.Namespace) -> int:
    if args.command == "inner":
        args.rest = _rest(args.rest)
        return inner_main(args)
    if args.command == "image":
        ensure_image(args.arch, rebuild=args.rebuild)
        print(f"GREEN image: {runner_tag(args.arch)[0]}")
        return EXIT_GREEN
    if args.command == "lock":
        return lock_main(args.uploaded_prior_to)
    label = validate_label(args.label)
    if args.command == "gate":
        return gate_main(label)
    if args.command == "arm64":
        return arm64_main(label)
    return _dispatch_single(args, label)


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


if __name__ == "__main__":
    raise SystemExit(main())
