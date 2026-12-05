"""Hash-pinned, wheels-only, multi-architecture Linux lock files: resolver, merger, verifier.

Policy sources: SECURITY.md section 11 ("hash-pinned lock, wheels only, exact pins"),
runtime.md RT-D13 and VP-08, ARCHITECTURE.md AR-T-01. The installer is pip (the
documents name no other tool; ``uv`` is not mentioned anywhere).

The product is Linux only (user decision of 2026-10-15, readme-answers "Windows dropped"): the
runtime is a linux/arm64 container on the user's router and the tests run in a linux/amd64
container on the laptop (scripts/linux_gate.py). One lock file serves both architectures: a
compiled package lists the hash of its x86_64 wheel and of its aarch64 wheel, a pure package the
hash of its one wheel. pip's ``--require-hashes`` accepts any listed hash and keeps only the
candidates that match one, so each architecture installs its own wheel.

``resolve --arch {x86_64,aarch64}`` asks pip to resolve (``install --dry-run --report``,
``--only-binary=:all:``, so a missing cp314 wheel fails loudly instead of compiling) the direct
requirements of ``pyproject.toml`` and prints one resolution document (JSON) on stdout. It refuses
to run anywhere but on Linux, on the named machine, with glibc 2.41 (Debian 13, the pinned base
image of both containers): a resolution on Windows would evaluate the win32 markers. It runs
inside the pinned base image of each architecture (``scripts/linux_gate.py lock``), the only
network use being pip talking to the package index. ``--hold-from <lock>`` turns the versions of
that lock into constraints for EVERY resolution, so a re-lock moves no version; the resolved
(name, version) sets must then equal the current lock files minus the names that exist only on
Windows (``DROPPED_ON_LINUX``), otherwise the resolution stops with the difference.

``merge`` combines the two resolutions (offline) into:

* ``requirements.lock``       union of the base set and every process group
* ``requirements-dev.lock``   the union plus the ``dev`` tools (what the test venv installs)
* ``deps/locks/<group>.lock`` one closure per process group (the shim environment is small)
* ``deps/lock-manifest.json`` name, version and every wheel (file name, sha256, architecture)
  of every pin, and the ``targets`` table (image digest, Python, pip, glibc per architecture)

It fails closed when the two architectures disagree on a (name, version) set or when a package
has a binary wheel on one architecture and a pure one on the other.

``verify`` is fully offline and checks:

* every lock file is a wheels-only, exact, hash-pinned requirements file, and one package has one
  version and one hash set across all of them;
* every requirement of ``pyproject.toml`` (base set, every group, and the ``[build-system]``
  requirements) is an exact ``name==version`` pin, and the build backend equals the ``dev`` pin
  (SECURITY.md section 11; review findings F11 and SWSC-06);
* ``deps/lock-manifest.json`` lists exactly the lock files with exactly their versions and hash
  sets, names both target architectures, and every wheel is a Linux wheel this project can run
  (``check_linux_wheels``);
* no Windows-only distribution (``WINDOWS_ONLY_NAMES``) appears anywhere.

For one human-approved existing pure-wheel bump, ``resolve --hold-from`` accepts one
``--change-pin NAME==VERSION --change-pin-sha256 SHA256``. Every other version and hash,
and the complete per-group dependency closure, remain fixed. Native resolution on both
architectures is still required; no resolution evidence is synthesized by this option.

``resolve --uploaded-prior-to <UTC instant>`` hands a release-age cutoff to pip (a wheel uploaded
later is not considered) and ``merge`` records it in the manifest. The user adopted a release-age
cooldown of 3 days on 2026-10-09 (``deps/release-policy.json``, SWSC-05, closing answer D2). For
the Linux re-lock the user approved on 2026-10-15 (decision D1 of the Linux port: read the upload
times of the new Linux wheels from the PyPI JSON index) the reference date moved to the index read
date 2026-10-15, so the cutoff is ``2026-10-12T00:00:00Z``, with every version held.

Run (``linux_gate.py lock`` runs the two resolutions in the pinned base images and the merge)::

    python -I scripts/linux_gate.py lock
    python -I scripts/lock.py verify
"""

import argparse
import json
import platform
import re
import subprocess
import sys
import tempfile
import tomllib
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path, PurePosixPath
from typing import Any
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parent.parent

# The named CPU-only torch wheel page supplements PyPI without making the rest
# of the PyTorch package index a resolver for unrelated distributions. Installers
# pass this same page explicitly because pip --isolated ignores environment config.
LAB_CPU_WHEEL_LINKS = "https://download.pytorch.org/whl/cpu/torch/"


@dataclass(frozen=True, slots=True)
class Layout:
    """Where the inputs and outputs of the lock tooling live, below one project root."""

    root: Path

    @property
    def pyproject(self) -> Path:
        """The project file whose requirements are locked."""
        return self.root / "pyproject.toml"

    @property
    def runtime_lock(self) -> Path:
        """The union of the base set and every process group."""
        return self.root / "requirements.lock"

    @property
    def dev_lock(self) -> Path:
        """The runtime union plus the dev tools."""
        return self.root / "requirements-dev.lock"

    @property
    def group_lock_dir(self) -> Path:
        """One lock file per process group."""
        return self.root / "deps" / "locks"

    @property
    def manifest(self) -> Path:
        """The manifest of every pin and wheel."""
        return self.root / "deps" / "lock-manifest.json"

    def lock_files(self) -> list[Path]:
        """Every lock file the merger writes."""
        return [self.runtime_lock, self.dev_lock, *sorted(self.group_lock_dir.glob("*.lock"))]

    def key_of(self, path: Path) -> str:
        """The manifest key of a lock file: its path relative to the root, with ``/``."""
        return path.relative_to(self.root).as_posix()


DEFAULT_LAYOUT = Layout(ROOT)
PYPROJECT = DEFAULT_LAYOUT.pyproject
RUNTIME_LOCK = DEFAULT_LAYOUT.runtime_lock
DEV_LOCK = DEFAULT_LAYOUT.dev_lock
GROUP_LOCK_DIR = DEFAULT_LAYOUT.group_lock_dir
MANIFEST = DEFAULT_LAYOUT.manifest
RUNTIME_KEY = "requirements.lock"
DEV_KEY = "requirements-dev.lock"

DEV_GROUP = "dev"

# The two target architectures (platform.machine() spelling) and the one glibc of both containers.
ARCHES = ("x86_64", "aarch64")
ANY_ARCH = "any"
ARCH_ORDER = (ANY_ARCH, *ARCHES)
TARGET_SYSTEM = "Linux"
TARGET_LIBC = ("glibc", "2.41")
TARGET_PYTHON_PREFIX = "3.14."
# The highest glibc minor version a manylinux_2_M wheel may require (glibc 2.41 of Debian 13).
MAX_GLIBC_MINOR = 41
# The newest CPython minor version an abi3 wheel may name (cp3N-abi3 runs on 3.N and later).
MAX_ABI3_MINOR = 14
# Legacy manylinux names and the glibc minor version each stands for (PEP 600).
LEGACY_MANYLINUX = {"manylinux2014": 17, "manylinux2010": 12, "manylinux1": 5}
# Distributions that exist for Windows only. They are refused in pyproject.toml, in a resolution and
# in a lock file: the product is Linux only (readme-answers "Windows dropped", 2026-10-15).
WINDOWS_ONLY_NAMES = frozenset({"pywin32", "pywin32-ctypes", "pypiwin32"})
# The names that leave the locks with the move to Linux (L1, decisions of 2026-10-15): pywin32
# (Windows only), colorama (pulled in by a win32 marker of pytest only) and the PySide6 family of
# the dropped ui-shell group (the GUI toolkit follows the dashboard decision: amendment of M§61 in
# RULES-PRECEDENCE.md). A re-lock with --hold-from must give exactly the current sets minus these.
DROPPED_ON_LINUX = frozenset(
    {"pywin32", "colorama", "pyside6", "pyside6-essentials", "pyside6-addons", "shiboken6"}
)

SHA256_HEX_LENGTH = 64
# PEP 427: name-version[-build]-pythontag-abitag-platformtag.whl has five or six parts.
WHEEL_NAME_PARTS = (5, 6)
GLOBAL_OPTIONS = ("--only-binary=:all:", "--require-hashes")
HEADER_LINES = (
    "# GENERATED by scripts/lock.py. Do not edit by hand; change pyproject.toml and regenerate.",
    "# Wheels only, every requirement exactly pinned and hash-pinned (SECURITY.md section 11).",
    "# Targets: CPython 3.14 on Linux with glibc 2.41 (Debian 13), x86_64 and aarch64; resolved",
    "# natively on each architecture and merged (scripts/lock.py resolve, merge). A compiled",
    "# package lists one hash per architecture; pip installs the wheel of its own architecture.",
    "# Install: python -m pip install --no-cache-dir --no-deps -r <this file>",
    "# (--require-hashes and --only-binary=:all: are also set inside this file.)",
)
RESOLUTION_FORMAT = 1
TARGET_FIELDS = ("image", "python", "pip", "glibc")

_NAME_RE = re.compile(r"[-_.]+")
_PIN_RE = re.compile(
    r"^(?P<name>[A-Za-z0-9][A-Za-z0-9._-]*)==(?P<version>[A-Za-z0-9][A-Za-z0-9._+!-]*)"
    r"(?P<hashes>(?:\s+--hash=sha256:[0-9a-f]{64})+)$"
)
_HASH_RE = re.compile(r"--hash=sha256:([0-9a-f]+)")
_SHA256_RE = re.compile(r"[0-9a-f]{64}")
# A requirement of pyproject.toml: a name, "==" and a version, nothing else (no extras, no
# environment marker, no range, no URL). Anything richer needs a human decision first.
_EXACT_REQUIREMENT_RE = re.compile(
    r"^(?P<name>[A-Za-z0-9][A-Za-z0-9._-]*)==(?P<version>[A-Za-z0-9][A-Za-z0-9._+!-]*)$"
)
# The cutoff given to pip: an absolute UTC instant, so that a regeneration is reproducible (a
# relative duration such as P14D would move with the day it is run).
_CUTOFF_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")
_MANYLINUX_RE = re.compile(r"^manylinux_2_(?P<minor>\d+)_(?P<arch>[a-z0-9_]+)$")
_LEGACY_RE = re.compile(r"^(?P<policy>manylinux(?:2014|2010|1))_(?P<arch>[a-z0-9_]+)$")
_CPYTHON_RE = re.compile(r"^cp3(?P<minor>\d+)$")
UPLOADED_PRIOR_TO_KEY = "uploaded_prior_to"


class LockError(Exception):
    """A lock file or a resolution is not acceptable."""


def canonical(name: str) -> str:
    """PEP 503 normalised project name."""
    return _NAME_RE.sub("-", name).lower()


@dataclass(frozen=True, slots=True)
class Pin:
    """One resolved wheel."""

    name: str
    version: str
    filename: str
    sha256: str
    requires_python: str | None
    py314_classifier: bool


@dataclass(frozen=True, slots=True)
class Wheel:
    """One wheel file of a locked package and the architecture it installs on."""

    filename: str
    sha256: str
    arch: str


@dataclass(frozen=True, slots=True)
class LockedPackage:
    """One exact pin of a lock file with every wheel it may install (one per architecture)."""

    name: str
    version: str
    wheels: tuple[Wheel, ...]


@dataclass(frozen=True, slots=True)
class PinChangeRequest:
    """Untrusted CLI maintenance selection; validation remains inside the native resolver."""

    pins: Sequence[str]
    sha256: str | None


@dataclass(frozen=True, slots=True)
class PinChange:
    """One human-approved existing pin and the exact wheel allowed to replace it."""

    name: str
    previous: str
    version: str
    sha256: str


@dataclass(frozen=True, slots=True)
class WheelTags:
    """The parts of a wheel file name (PEP 427, compressed tag sets split at the dots)."""

    name: str
    version: str
    pythons: frozenset[str]
    abis: frozenset[str]
    platforms: tuple[str, ...]


def parse_wheel_name(filename: str) -> WheelTags:
    """Split ``filename`` into its name, version and tag sets; LockError if it is not a wheel."""
    if not filename.endswith(".whl"):
        raise LockError(f"{filename!r} is not a wheel")
    parts = filename.removesuffix(".whl").split("-")
    if len(parts) not in WHEEL_NAME_PARTS:
        raise LockError(f"{filename!r} is not a PEP 427 wheel name")
    python, abi, platform_tag = parts[-3:]
    return WheelTags(
        name=canonical(parts[0]),
        version=parts[1],
        pythons=frozenset(python.split(".")),
        abis=frozenset(abi.split(".")),
        platforms=tuple(platform_tag.split(".")),
    )


def _abi_problem(tags: WheelTags) -> str | None:
    """None when the interpreter and ABI tags run on CPython 3.14. Everything else is refused,
    a free-threaded ``cp314t`` ABI included (it matches none of the three accepted forms)."""
    if tags.abis == {"cp314"} and tags.pythons == {"cp314"}:
        return None
    if tags.abis == {"abi3"}:
        minors = [_CPYTHON_RE.fullmatch(python) for python in tags.pythons]
        if minors and all(m is not None and int(m["minor"]) <= MAX_ABI3_MINOR for m in minors):
            return None
        return f"an abi3 wheel for {sorted(tags.pythons)}"
    if tags.abis == {"none"} and "py3" in tags.pythons:
        return None
    return f"interpreter {sorted(tags.pythons)} with ABI {sorted(tags.abis)}"


def _platform_arch(platform_tag: str) -> str | None:
    """The architecture a platform tag allows, or None if this project cannot run the wheel."""
    if platform_tag == ANY_ARCH:
        return ANY_ARCH
    match = _MANYLINUX_RE.fullmatch(platform_tag)
    if match is not None:
        minor, arch = int(match["minor"]), match["arch"]
    else:
        legacy = _LEGACY_RE.fullmatch(platform_tag)
        if legacy is None:
            return None
        minor, arch = LEGACY_MANYLINUX[legacy["policy"]], legacy["arch"]
    return arch if arch in ARCHES and minor <= MAX_GLIBC_MINOR else None


def wheel_problems(filename: str) -> list[str]:
    """Why ``filename`` is not a Linux wheel for CPython 3.14 on glibc 2.41 (empty if it is)."""
    try:
        tags = parse_wheel_name(filename)
    except LockError as exc:
        return [str(exc)]
    problems: list[str] = []
    abi = _abi_problem(tags)
    if abi is not None:
        problems.append(f"{filename}: {abi}")
    arches = {_platform_arch(tag) for tag in tags.platforms}
    if None in arches:
        refused = [tag for tag in tags.platforms if _platform_arch(tag) is None]
        problems.append(f"{filename}: platform {refused} is not any or manylinux <= 2.41 for "
                        f"{' or '.join(ARCHES)}")  # fmt: skip
    elif len(arches) != 1 or (ANY_ARCH in arches and len(tags.platforms) != 1):
        problems.append(f"{filename}: platform tags {list(tags.platforms)} mix architectures")
    return problems


def wheel_arch(filename: str) -> str:
    """The architecture a Linux wheel installs on (``any``, ``x86_64`` or ``aarch64``)."""
    problems = wheel_problems(filename)
    if problems:
        raise LockError("; ".join(problems))
    arches = {_platform_arch(tag) for tag in parse_wheel_name(filename).platforms}
    (arch,) = arches
    if arch is None:  # pragma: no cover - excluded by wheel_problems above
        raise LockError(f"{filename}: no architecture")
    return arch


def _wheel_pin(item: Mapping[str, Any]) -> Pin:
    meta = item["metadata"]
    info = item["download_info"]
    url = str(info["url"])
    filename = PurePosixPath(urlsplit(url).path).name
    if not filename.endswith(".whl"):
        raise LockError(f"{meta['name']} {meta['version']}: not a wheel ({filename})")
    sha256 = str(info["archive_info"]["hashes"]["sha256"])
    if len(sha256) != SHA256_HEX_LENGTH:
        raise LockError(f"{filename}: unexpected sha256 length")
    classifiers = [str(c) for c in meta.get("classifier", [])]
    return Pin(
        name=canonical(str(meta["name"])),
        version=str(meta["version"]),
        filename=filename,
        sha256=sha256,
        requires_python=meta.get("requires_python"),
        py314_classifier="Programming Language :: Python :: 3.14" in classifiers,
    )


def parse_cutoff(text: str) -> str:
    """Validate a release-age cutoff: an absolute UTC instant such as ``2026-09-25T00:00:00Z``."""
    if _CUTOFF_RE.fullmatch(text) is None:
        raise LockError(f"cutoff must look like 2026-09-25T00:00:00Z (UTC, absolute), got {text!r}")
    try:
        datetime.fromisoformat(text)
    except ValueError as exc:
        raise LockError(f"cutoff is not a real date and time: {text!r}") from exc
    return text


def platform_problems(system: str, machine: str, libc: tuple[str, str], arch: str) -> list[str]:
    """Why a resolution for ``arch`` must not run on this interpreter (empty when it may).

    The values are parameters (``platform.system()``, ``platform.machine()``,
    ``platform.libc_ver()``) so that a test can show the refusal off Linux.
    """
    problems: list[str] = []
    if arch not in ARCHES:
        problems.append(f"unknown architecture {arch!r} (expected one of {list(ARCHES)})")
    if system != TARGET_SYSTEM:
        problems.append(f"resolve runs on Linux only, this is {system!r}: a resolution elsewhere "
                        "evaluates other environment markers")  # fmt: skip
    if machine != arch:
        problems.append(f"resolve --arch {arch} must run on that machine, this is {machine!r}")
    if tuple(libc) != TARGET_LIBC:
        problems.append(f"resolve needs glibc {TARGET_LIBC[1]} (Debian 13), this is {libc!r}")
    return problems


def resolve_command(
    python: Path,
    requirements_file: Path,
    report: Path,
    *,
    constraints_file: Path | None = None,
    uploaded_prior_to: str | None = None,
) -> list[str]:
    """The pip command line of one resolution (separate so that a test can read it)."""
    cmd = [
        str(python),
        "-m",
        "pip",
        "install",
        "--isolated",
        "--no-cache-dir",
        "--dry-run",
        "--ignore-installed",
        "--only-binary=:all:",
        "--disable-pip-version-check",
        "--no-input",
        "--quiet",
        "--report",
        str(report),
        "-r",
        str(requirements_file),
    ]
    if constraints_file is not None:
        cmd += ["-c", str(constraints_file)]
    if uploaded_prior_to is not None:
        cmd += ["--uploaded-prior-to", parse_cutoff(uploaded_prior_to)]
    cmd += ["--find-links", LAB_CPU_WHEEL_LINKS]
    return cmd


def windows_only_in(names: Sequence[str]) -> list[str]:
    """The Windows-only distributions among ``names`` (canonical names, sorted)."""
    return sorted({canonical(name) for name in names} & WINDOWS_ONLY_NAMES)


def resolve(
    python: Path,
    requirements: Sequence[str],
    constraints: Mapping[str, str] | None = None,
    uploaded_prior_to: str | None = None,
) -> dict[str, Pin]:
    """Resolve ``requirements`` with pip, wheels only, nothing installed."""
    with tempfile.TemporaryDirectory(prefix="lock-") as tmp:
        tmpdir = Path(tmp)
        req_file = tmpdir / "requirements.in"
        req_file.write_text("\n".join(sorted(set(requirements))) + "\n", encoding="utf-8")
        report = tmpdir / "report.json"
        cons_file: Path | None = None
        if constraints:
            cons_file = tmpdir / "constraints.txt"
            cons_file.write_text(
                "\n".join(f"{n}=={v}" for n, v in sorted(constraints.items())) + "\n",
                encoding="utf-8",
            )
        cmd = resolve_command(
            python,
            req_file,
            report,
            constraints_file=cons_file,
            uploaded_prior_to=uploaded_prior_to,
        )
        done = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", check=False)
        if done.returncode != 0:
            raise LockError(f"pip could not resolve {sorted(set(requirements))}:\n{done.stderr}")
        data = json.loads(report.read_text(encoding="utf-8"))
    pins = [_wheel_pin(item) for item in data["install"]]
    refused = windows_only_in([pin.name for pin in pins])
    if refused:
        raise LockError(f"the resolution contains Windows-only distributions {refused}")
    return {p.name: p for p in pins}


def read_groups(pyproject: Path = PYPROJECT) -> tuple[list[str], dict[str, list[str]]]:
    """Return (base requirements, optional groups) from pyproject.toml."""
    with pyproject.open("rb") as handle:
        project = tomllib.load(handle)["project"]
    return list(project["dependencies"]), {
        k: list(v) for k, v in project["optional-dependencies"].items()
    }


def _wheel_sort_key(wheel: Wheel) -> tuple[int, str]:
    rank = ARCH_ORDER.index(wheel.arch) if wheel.arch in ARCH_ORDER else len(ARCH_ORDER)
    return rank, wheel.filename


def render_lock(
    packages: Mapping[str, LockedPackage], groups_of: Mapping[str, Sequence[str]]
) -> str:
    """Render packages as a hash-pinned requirements file (deterministic order).

    One comment line and one ``--hash`` line per wheel, in the order any, x86_64, aarch64.
    """
    lines = [*HEADER_LINES, *GLOBAL_OPTIONS, ""]
    for name in sorted(packages):
        package = packages[name]
        wheels = sorted(package.wheels, key=_wheel_sort_key)
        via = ", ".join(sorted(groups_of.get(name, ())))
        for wheel in wheels:
            note = f"{wheel.arch}; groups: {via}" if via else wheel.arch
            lines.append(f"# {wheel.filename}  ({note})")
        lines.append(f"{package.name}=={package.version} \\")
        hashes = [f"    --hash=sha256:{wheel.sha256}" for wheel in wheels]
        lines += [f"{line} \\" for line in hashes[:-1]]
        lines.append(hashes[-1])
    return "\n".join(lines) + "\n"


def parse_lock(text: str) -> dict[str, tuple[str, tuple[str, ...]]]:
    """Parse and validate a lock file. Raises LockError on anything that is not a hash pin.

    Returns {canonical name: (version, hashes)}.
    """
    logical: list[str] = []
    pending = ""
    for raw in text.splitlines():
        stripped = raw.strip()
        if not pending and (not stripped or stripped.startswith("#")):
            continue
        if stripped.endswith("\\"):
            pending += stripped[:-1].rstrip() + " "
            continue
        logical.append((pending + stripped).strip())
        pending = ""
    if pending:
        raise LockError("lock file ends inside a line continuation")
    options = [line for line in logical if line.startswith("-")]
    requirements = [line for line in logical if not line.startswith("-")]
    if sorted(options) != sorted(GLOBAL_OPTIONS):
        raise LockError(f"global options must be exactly {GLOBAL_OPTIONS}, found {options}")
    result: dict[str, tuple[str, tuple[str, ...]]] = {}
    for line in requirements:
        match = _PIN_RE.match(line)
        if match is None:
            raise LockError(f"not an exact, hash-pinned requirement: {line!r}")
        name = canonical(match["name"])
        if name in result:
            raise LockError(f"duplicate requirement: {name}")
        hashes = tuple(_HASH_RE.findall(match["hashes"]))
        if any(len(h) != SHA256_HEX_LENGTH for h in hashes):
            raise LockError(f"bad sha256 length for {name}")
        if len(set(hashes)) != len(hashes):
            raise LockError(f"duplicate hash for {name}")
        result[name] = (match["version"], hashes)
    if not result:
        raise LockError("lock file contains no requirements")
    return result


def _closure_groups(group_pins: Mapping[str, Mapping[str, Pin]]) -> dict[str, list[str]]:
    groups_of: dict[str, list[str]] = {}
    for group, pins in group_pins.items():
        for name in pins:
            groups_of.setdefault(name, []).append(group)
    return groups_of


def _pin_rows(pins: Mapping[str, Pin]) -> dict[str, dict[str, str]]:
    return {
        name: {"version": pin.version, "wheel": pin.filename, "sha256": pin.sha256}
        for name, pin in sorted(pins.items())
    }


def _versions_of_lock(path: Path) -> dict[str, str]:
    return {name: version for name, (version, _) in parse_lock(path.read_text("utf-8")).items()}


def expected_set_problems(
    key: str, resolved: Mapping[str, str], current: Mapping[str, str]
) -> list[str]:
    """Differences between a held resolution and the current lock minus ``DROPPED_ON_LINUX``.

    ``resolved`` and ``current`` map canonical names to versions. Any difference (a new Linux-only
    dependency, a version that moved, a package that vanished) stops the re-lock for a human.
    """
    expected = {name: version for name, version in current.items() if name not in DROPPED_ON_LINUX}
    problems = [
        f"{key}: {name} {resolved[name]} is new (not in the current lock): a new dependency "
        "needs a human decision"
        for name in sorted(set(resolved) - set(expected))
    ]
    problems += [
        f"{key}: {name} {expected[name]} is missing from the resolution"
        for name in sorted(set(expected) - set(resolved))
    ]
    problems += [
        f"{key}: {name} moved from {expected[name]} to {resolved[name]}"
        for name in sorted(set(expected) & set(resolved))
        if expected[name] != resolved[name]
    ]
    return problems


def _pin_change(
    pins: Sequence[str], sha256: str | None, held: Mapping[str, str]
) -> PinChange | None:
    if not pins and sha256 is None:
        return None
    if len(pins) != 1 or sha256 is None or _SHA256_RE.fullmatch(sha256) is None:
        raise LockError("maintenance requires exactly one --change-pin and its --change-pin-sha256")
    match = _EXACT_REQUIREMENT_RE.fullmatch(pins[0])
    if match is None:
        raise LockError("--change-pin must be one exact name==version")
    name, version = canonical(match["name"]), match["version"]
    if name not in held or name in DROPPED_ON_LINUX:
        raise LockError("--change-pin must name an existing Linux pin in --hold-from")
    if held[name] == version:
        raise LockError("--change-pin must change the existing version")
    return PinChange(name, held[name], version, sha256)


def _maintenance_problems(
    key: str, pins: Mapping[str, Mapping[str, str]], current: Path, change: PinChange
) -> list[str]:
    """Keep the whole closure and every other wheel; permit only the declared pin and hash."""
    original = parse_lock(current.read_text(encoding="utf-8"))
    expected = {name: version for name, (version, _) in original.items()}
    problems: list[str] = []
    if change.name in expected:
        if expected[change.name] != change.previous:
            problems.append(f"{key}: maintenance pin disagrees with --hold-from")
        expected[change.name] = change.version
    problems += expected_set_problems(key, {n: p["version"] for n, p in pins.items()}, expected)
    for name in sorted(set(pins) & set(original)):
        allowed = (change.sha256,) if name == change.name else original[name][1]
        if pins[name]["sha256"] not in allowed:
            problems.append(f"{key}: {name} resolved an unapproved wheel hash")
        if name == change.name and wheel_arch(pins[name]["wheel"]) != ANY_ARCH:
            problems.append(f"{key}: single-pin maintenance requires a pure wheel")
    return problems


def _held_constraints(
    hold_from: Path | None, change_request: PinChangeRequest | None
) -> tuple[dict[str, str], PinChange | None]:
    if hold_from is None:
        if change_request is not None:
            raise LockError("pin maintenance requires --hold-from")
        return {}, None
    held = _versions_of_lock(hold_from)
    constraints = {name: v for name, v in held.items() if name not in WINDOWS_ONLY_NAMES}
    if change_request is None:
        return constraints, None
    change = _pin_change(change_request.pins, change_request.sha256, held)
    if change is None:
        raise LockError("maintenance requires exactly one --change-pin and its --change-pin-sha256")
    constraints[change.name] = change.version
    return constraints, change


def _pip_version(python: Path) -> str:
    done = subprocess.run(
        [str(python), "-m", "pip", "--version"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    match = re.match(r"pip (\S+) ", done.stdout)
    if done.returncode != 0 or match is None:
        raise LockError(f"cannot read the pip version: {done.stdout!r} {done.stderr!r}")
    return match[1]


def _lab_extension_problems(
    key: str,
    pins: Mapping[str, Mapping[str, str]],
    current: Path,
    *,
    lab_key: str,
    lab_names: set[str],
    held: Mapping[str, tuple[str, tuple[str, ...]]],
) -> list[str]:
    """Allow an additive LAB closure while keeping all existing wheels and groups.

    A new LAB dependency may already be in the held runtime/dev closure. Its old
    hash still applies. Packages outside LAB and the two unions cannot be added,
    removed, bumped or replaced as a side effect of this extension.
    """
    old = parse_lock(current.read_text(encoding="utf-8"))
    old = {name: row for name, row in old.items() if name not in WINDOWS_ONLY_NAMES}
    problems = [
        f"{key}: LAB extension removed existing pin {name}" for name in sorted(set(old) - set(pins))
    ]
    problems.extend(
        f"{key}: LAB extension added {name} outside the LAB closure"
        for name in sorted(set(pins) - set(old))
        if key not in {RUNTIME_KEY, DEV_KEY, lab_key} or name not in lab_names
    )
    for name, row in pins.items():
        previous = old.get(name, held.get(name))
        if previous is not None and (
            row["version"] != previous[0] or row["sha256"] not in previous[1]
        ):
            problems.append(f"{key}: LAB extension changed existing version/wheel for {name}")
    return problems


def _held_resolution_problems(
    layout: Layout,
    hold_from: Path,
    resolutions: Mapping[str, Mapping[str, Any]],
    change: PinChange | None,
    extend_group: str | None,
) -> list[str]:
    found: list[str] = []
    lab_key = layout.key_of(layout.group_lock_dir / "lab.lock")
    held = parse_lock(hold_from.read_text(encoding="utf-8"))
    for key, resolution in resolutions.items():
        current = layout.root / key
        if not current.is_file():
            found.append(f"{key}: no current lock file to hold against")
            continue
        if extend_group == "lab":
            found += _lab_extension_problems(
                key,
                resolution["pins"],
                current,
                lab_key=lab_key,
                lab_names=set(resolutions[lab_key]["pins"]),
                held=held,
            )
        elif change is None:
            resolved = {name: row["version"] for name, row in resolution["pins"].items()}
            found += expected_set_problems(key, resolved, _versions_of_lock(current))
        else:
            found += _maintenance_problems(key, resolution["pins"], current, change)
    return found


def _resolve_all(
    python: Path, layout: Layout, constraints: Mapping[str, str], cutoff: str | None
) -> dict[str, dict[str, Any]]:
    """Every resolution of one architecture, keyed like the manifest."""
    base, extras = read_groups(layout.pyproject)
    every = [*base, *(r for reqs in extras.values() for r in reqs)]
    refused = windows_only_in([r.split("==")[0] for r in every])
    if refused:
        raise LockError(f"pyproject.toml requires Windows-only distributions {refused}")
    process_groups = {g: reqs for g, reqs in extras.items() if g != DEV_GROUP}
    union_reqs = [*base, *(r for reqs in process_groups.values() for r in reqs)]
    union = resolve(python, union_reqs, constraints, cutoff)
    per_group = {
        group: resolve(python, [*base, *reqs], constraints, cutoff)
        for group, reqs in process_groups.items()
    }
    dev = resolve(python, [*union_reqs, *extras[DEV_GROUP]], constraints, cutoff)
    # A pin shared between two resolutions must be the identical wheel.
    for label, pins in (*per_group.items(), (DEV_GROUP, dev)):
        for name, pin in pins.items():
            other = union.get(name)
            if other is not None and other != pin:
                raise LockError(f"{label}: {name} differs from the union resolution")
    resolutions: dict[str, dict[str, Any]] = {
        RUNTIME_KEY: {"pins": _pin_rows(union), "groups_of": _closure_groups(per_group)},
        DEV_KEY: {"pins": _pin_rows(dev), "groups_of": _closure_groups({**per_group, "dev": dev})},
    }
    for group, pins in per_group.items():
        key = layout.key_of(layout.group_lock_dir / f"{group}.lock")
        resolutions[key] = {"pins": _pin_rows(pins), "groups_of": {n: [group] for n in pins}}
    return resolutions


def resolve_arch(  # noqa: PLR0913 -- Preserve the existing resolver API and add one scoped LAB mode.
    arch: str,
    *,
    layout: Layout = DEFAULT_LAYOUT,
    python: Path = Path(sys.executable),
    hold_from: Path | None = None,
    uploaded_prior_to: str | None = None,
    image: str = "",
    change_pin: PinChangeRequest | None = None,
    extend_group: str | None = None,
) -> dict[str, Any]:
    """Resolve every lock of one architecture natively; return the resolution document."""
    if uploaded_prior_to is not None:
        parse_cutoff(uploaded_prior_to)  # refuse a bad cutoff before any network use
    problems = platform_problems(platform.system(), platform.machine(), platform.libc_ver(), arch)
    if not platform.python_version().startswith(TARGET_PYTHON_PREFIX):
        problems.append(f"resolve needs CPython 3.14, this is {platform.python_version()}")
    if problems:
        raise LockError("; ".join(problems))
    if extend_group is not None and (
        extend_group != "lab" or hold_from is None or change_pin is not None
    ):
        raise LockError("--extend-group lab requires --hold-from and excludes --change-pin")
    constraints, change = _held_constraints(hold_from, change_pin)
    resolutions = _resolve_all(python, layout, constraints, uploaded_prior_to)
    if hold_from is not None:
        found = _held_resolution_problems(layout, hold_from, resolutions, change, extend_group)
        if found:
            raise LockError("STOP, the held resolution differs:\n" + "\n".join(found))
    document: dict[str, Any] = {
        "format": RESOLUTION_FORMAT,
        "arch": arch,
        "python": platform.python_version(),
        "pip": _pip_version(python),
        "glibc": platform.libc_ver()[1],
        "image": image,
        UPLOADED_PRIOR_TO_KEY: uploaded_prior_to,
        "hold_from": None if hold_from is None else hold_from.name,
        "locks": resolutions,
    }
    if change is not None:
        document["pin_change"] = {
            "name": change.name,
            "from": change.previous,
            "to": change.version,
            "sha256": change.sha256,
        }
    if extend_group is not None:
        document["group_extension"] = {"group": extend_group}
    document["wheel_sources"] = [LAB_CPU_WHEEL_LINKS]
    return document


def _load_resolution(path: Path, arch: str) -> dict[str, Any]:
    document = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(document, dict) or document.get("format") != RESOLUTION_FORMAT:
        raise LockError(f"{path}: not a resolution document of format {RESOLUTION_FORMAT}")
    if document.get("arch") != arch:
        raise LockError(f"{path}: is the resolution of {document.get('arch')!r}, not {arch!r}")
    return document


def _merge_package(name: str, rows: Mapping[str, Mapping[str, str]]) -> LockedPackage:
    """One package from its per-architecture rows; fail closed on any disagreement."""
    versions = {row["version"] for row in rows.values()}
    if len(versions) != 1:
        raise LockError(f"{name}: the architectures resolved different versions {sorted(versions)}")
    wheels: dict[str, Wheel] = {}
    for arch, row in rows.items():
        found = wheel_arch(row["wheel"])
        tags = parse_wheel_name(row["wheel"])
        if tags.name != name or tags.version not in versions:
            raise LockError(f"{name}: {row['wheel']} is not a wheel of this pin")
        if found not in {arch, ANY_ARCH}:
            raise LockError(f"{name}: {row['wheel']} does not install on {arch}")
        wheels[row["wheel"]] = Wheel(row["wheel"], row["sha256"], found)
    arches = sorted(wheel.arch for wheel in wheels.values())
    if arches not in ([ANY_ARCH], sorted(ARCHES)):
        raise LockError(f"{name}: wheels {sorted(wheels)} are neither one pure wheel nor one "
                        "wheel per architecture")  # fmt: skip
    if len({wheel.sha256 for wheel in wheels.values()}) != len(wheels):
        raise LockError(f"{name}: two wheel files share one sha256")
    return LockedPackage(name, versions.pop(), tuple(sorted(wheels.values(), key=_wheel_sort_key)))


def merge_resolutions(
    documents: Mapping[str, Mapping[str, Any]],
) -> tuple[dict[str, dict[str, LockedPackage]], dict[str, dict[str, list[str]]]]:
    """Merge the per-architecture resolutions into packages per lock key and the group notes."""
    keys = {arch: set(doc["locks"]) for arch, doc in documents.items()}
    if len({frozenset(k) for k in keys.values()}) != 1:
        raise LockError(f"the architectures resolved different lock files: {keys}")
    problems: list[str] = []
    merged: dict[str, dict[str, LockedPackage]] = {}
    groups: dict[str, dict[str, list[str]]] = {}
    for key in sorted(next(iter(keys.values()))):
        per_arch = {arch: doc["locks"][key] for arch, doc in documents.items()}
        name_sets: dict[str, set[str]] = {arch: set(res["pins"]) for arch, res in per_arch.items()}
        everywhere = set.intersection(*name_sets.values())
        for arch, names in name_sets.items():
            problems += [f"{key}: {n} only on {arch}" for n in sorted(names - everywhere)]
        group_notes = [res["groups_of"] for res in per_arch.values()]
        if any(note != group_notes[0] for note in group_notes):
            problems.append(f"{key}: the architectures disagree on the group notes")
        if problems:
            continue
        merged[key] = {
            name: _merge_package(name, {a: res["pins"][name] for a, res in per_arch.items()})
            for name in sorted(name_sets[ARCHES[0]])
        }
        groups[key] = {n: list(g) for n, g in group_notes[0].items()}
    if problems:
        raise LockError("the architectures disagree (fail closed):\n" + "\n".join(problems))
    return merged, groups


def _targets(documents: Mapping[str, Mapping[str, Any]]) -> dict[str, dict[str, str]]:
    changes = [
        ("pin_change" in document, document.get("pin_change")) for document in documents.values()
    ]
    if any(change != changes[0] for change in changes):
        raise LockError("the architectures disagree on the declared maintenance pin")
    targets = {arch: {f: str(doc[f]) for f in TARGET_FIELDS} for arch, doc in documents.items()}
    cutoffs = {doc.get(UPLOADED_PRIOR_TO_KEY) for doc in documents.values()}
    pythons = {target["python"] for target in targets.values()}
    pips = {target["pip"] for target in targets.values()}
    if len(cutoffs) != 1 or len(pythons) != 1 or len(pips) != 1:
        raise LockError(f"the resolutions differ: cutoff {cutoffs}, Python {pythons}, pip {pips}")
    return targets


def _declared_pin_change(document: object) -> PinChange:
    if not isinstance(document, dict) or set(document) != {"name", "from", "to", "sha256"}:
        raise LockError("maintenance declaration needs exactly name, from, to and sha256")
    if not all(isinstance(value, str) for value in document.values()):
        raise LockError("maintenance declaration fields must be strings")
    name, previous, version, digest = (document[k] for k in ("name", "from", "to", "sha256"))
    if canonical(name) != name or name in DROPPED_ON_LINUX:
        raise LockError("maintenance declaration needs a canonical Linux name")
    if any(_EXACT_REQUIREMENT_RE.fullmatch(f"{name}=={v}") is None for v in (previous, version)):
        raise LockError("maintenance declaration needs exact versions")
    if previous == version or _SHA256_RE.fullmatch(digest) is None:
        raise LockError("maintenance declaration needs a changed version and exact sha256")
    return PinChange(name, previous, version, digest)


def _pin_change_binding(document: object, locks: Mapping[str, object]) -> list[str]:
    """Join maintenance provenance to actual generated/manifest rows, never equality alone."""
    try:
        change = _declared_pin_change(document)
    except LockError as exc:
        return [str(exc)]
    matches = [
        (key, row)
        for key, rows in locks.items()
        if isinstance(rows, list)
        for row in rows
        if isinstance(row, dict) and row.get("name") == change.name
    ]
    if not matches:
        return ["maintenance declaration target is absent from all locks"]
    problems: list[str] = []
    expected = {
        "wheel": f"{change.name.replace('-', '_')}-{change.version}-py3-none-any.whl",
        "sha256": change.sha256,
        "arch": ANY_ARCH,
    }
    for key, row in matches:
        if row.get("version") != change.version or row.get("wheels") != [expected]:
            problems.append(
                f"{key}: maintenance declaration differs from the actual pure-wheel pin"
            )
    return problems


def _resolution_additions(documents: Mapping[str, Mapping[str, Any]]) -> dict[str, object]:
    additions: dict[str, object] = {}
    for field in ("group_extension", "wheel_sources"):
        declarations = [documents[arch].get(field) for arch in ARCHES]
        if any(value != declarations[0] for value in declarations[1:]):
            raise LockError(f"the resolutions differ: {field}")
        if declarations[0] is not None:
            additions[field] = declarations[0]
    if "group_extension" in additions and additions["group_extension"] != {"group": "lab"}:
        raise LockError("unsupported dependency group extension")
    if "wheel_sources" in additions and additions["wheel_sources"] != [LAB_CPU_WHEEL_LINKS]:
        raise LockError("unsupported wheel source")
    return additions


def merge(layout: Layout, resolution_paths: Mapping[str, Path]) -> list[str]:
    """Write the lock files and the manifest from one resolution per architecture.

    Returns the lock keys written. Refuses when a group lock file in the tree has no resolution
    (its group left pyproject.toml): such a file is removed by a person, not by the merger.
    """
    if set(resolution_paths) != set(ARCHES):
        raise LockError(f"merge needs one resolution per architecture {list(ARCHES)}")
    documents = {arch: _load_resolution(path, arch) for arch, path in resolution_paths.items()}
    additions = _resolution_additions(documents)
    targets = _targets(documents)
    merged, groups = merge_resolutions(documents)
    rows = {key: _manifest_rows(packages) for key, packages in merged.items()}
    if "pin_change" in documents[ARCHES[0]]:
        problems = _pin_change_binding(documents[ARCHES[0]]["pin_change"], rows)
        if problems:
            raise LockError("; ".join(problems))
    present = [layout.key_of(path) for path in sorted(layout.group_lock_dir.glob("*.lock"))]
    stale = [key for key in present if key not in merged]
    if stale:
        raise LockError(f"lock files without a resolution (remove them first): {stale}")
    layout.group_lock_dir.mkdir(parents=True, exist_ok=True)
    for key, packages in merged.items():
        (layout.root / key).write_text(
            render_lock(packages, groups[key]), encoding="utf-8", newline="\n"
        )
    manifest: dict[str, Any] = {
        "tool": "scripts/lock.py",
        "installer": "pip",
        "targets": targets,
        **additions,
    }
    if "pin_change" in documents[ARCHES[0]]:
        manifest["pin_change"] = documents[ARCHES[0]]["pin_change"]
    cutoff = documents[ARCHES[0]].get(UPLOADED_PRIOR_TO_KEY)
    if cutoff is not None:
        manifest[UPLOADED_PRIOR_TO_KEY] = parse_cutoff(str(cutoff))
    manifest["locks"] = rows
    layout.manifest.write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    return sorted(merged)


def _manifest_rows(packages: Mapping[str, LockedPackage]) -> list[dict[str, Any]]:
    return [
        {
            "name": package.name,
            "version": package.version,
            "wheels": [
                {"wheel": wheel.filename, "sha256": wheel.sha256, "arch": wheel.arch}
                for wheel in package.wheels
            ],
        }
        for _, package in sorted(packages.items())
    ]


def young_wheels(wheels: Sequence[Mapping[str, Any]], reference: str, min_days: int) -> set[str]:
    """``name==version`` of every wheel uploaded less than ``min_days`` days before ``reference``.

    ``wheels`` are the rows of ``deps/release-ages.json`` (``name``, ``version``,
    ``upload_time``; one row per wheel file); ``reference`` is a date such as ``2026-10-15`` and
    ages are measured from 00:00 UTC of that day. A row without a readable upload time counts as
    young (fail closed).
    """
    start = datetime.fromisoformat(f"{reference}T00:00:00+00:00")
    limit = timedelta(days=min_days)
    young: set[str] = set()
    for row in wheels:
        label = f"{row['name']}=={row['version']}"
        uploaded = row.get("upload_time")
        if not isinstance(uploaded, str) or start - datetime.fromisoformat(uploaded) < limit:
            young.add(label)
    return young


def all_lock_files() -> list[Path]:
    """Every lock file of the project root."""
    return DEFAULT_LAYOUT.lock_files()


def requirements_of(pyproject: Path = PYPROJECT) -> list[tuple[str, str]]:
    """``(where, requirement)`` of every requirement of pyproject.toml, build backend included."""
    with pyproject.open("rb") as handle:
        document = tomllib.load(handle)
    project = document.get("project", {})
    found = [("[project] dependencies", r) for r in project.get("dependencies", [])]
    for group, requirements in project.get("optional-dependencies", {}).items():
        found += [(f"[project.optional-dependencies] {group}", r) for r in requirements]
    found += [
        ("[build-system] requires", r) for r in document.get("build-system", {}).get("requires", [])
    ]
    return found


def check_pyproject(pyproject: Path = PYPROJECT) -> list[str]:
    """Every requirement is an exact ``name==version`` pin and the build backend is the dev pin.

    SECURITY.md section 11 asks for exact pins. The lock files cannot enforce that for the
    sources they are generated from: a range in pyproject.toml would let a regeneration move a
    package without any edit, and ``pip install .`` would fetch an unpinned build backend. A
    Windows-only distribution is refused as well (the product is Linux only).
    """
    try:
        found = requirements_of(pyproject)
        with pyproject.open("rb") as handle:
            document = tomllib.load(handle)
    except (OSError, tomllib.TOMLDecodeError) as exc:
        return [f"{pyproject.name}: cannot be read ({exc})"]
    problems = [
        f"{where}: {requirement!r} is not an exact name==version pin"
        for where, requirement in found
        if _EXACT_REQUIREMENT_RE.fullmatch(requirement) is None
    ]
    problems += [
        f"{where}: {requirement!r} is a Windows-only distribution (the product is Linux only)"
        for where, requirement in found
        if windows_only_in([requirement.split("==")[0].strip()])
    ]
    backend = document.get("build-system", {}).get("requires", [])
    if not backend:
        problems.append("[build-system] requires is empty: the build backend would be unpinned")
    dev = document.get("project", {}).get("optional-dependencies", {}).get(DEV_GROUP, [])
    problems += [
        f"[build-system] requires {requirement!r} is not the same pin as in the {DEV_GROUP} group"
        for requirement in backend
        if requirement not in dev
    ]
    return problems


def _wheel_row_problems(key: str, name: str, version: str, wheels: object) -> list[str]:
    """The wheels of one manifest row: well formed, of this pin, one per arch or one pure."""
    where = f"lock-manifest.json: {key}: {name}"
    if not isinstance(wheels, list) or not wheels:
        return [f"{where} has no list of wheels"]
    problems: list[str] = []
    arches: list[str] = []
    for wheel in wheels:
        if not isinstance(wheel, Mapping) or not all(
            isinstance(wheel.get(field), str) for field in ("wheel", "sha256", "arch")
        ):
            problems.append(f"{where} has a malformed wheel entry")
            continue
        filename = str(wheel["wheel"])
        try:
            tags = parse_wheel_name(filename)
        except LockError:
            problems.append(f"{where} wheel {filename!r} is not its wheel")
            continue
        if tags.name != name or tags.version != version:
            problems.append(f"{where} wheel {filename!r} is not its wheel")
        found = wheel_problems(filename)
        problems += [f"{where}: {problem}" for problem in found]
        if not found and wheel_arch(filename) != wheel["arch"]:
            problems.append(f"{where} wheel {filename!r} is not for arch {wheel['arch']!r}")
        arches.append(str(wheel["arch"]))
    if sorted(arches) not in ([ANY_ARCH], sorted(ARCHES)):
        problems.append(f"{where} has wheels for {sorted(arches)}: expected one pure wheel or "
                        f"exactly one wheel each for {' and '.join(ARCHES)}")  # fmt: skip
    return problems


def check_linux_wheels(locks: Mapping[str, object]) -> list[str]:
    """Every wheel of every manifest row is a Linux wheel this project can run.

    Allowed: interpreter and ABI ``cp314``/``cp314``, ``cp3N``/``abi3`` with N <= 14,
    ``py3``/``none``; platform ``any`` or ``manylinux_2_M`` with M <= 41 (or a legacy manylinux
    name) for exactly one of x86_64 and aarch64. Refused: every other platform (``win_*``,
    ``macosx_*``, ``musllinux_*``, a bare ``linux_*``, ``armv7l`` ...), a free-threaded ABI, and a
    Windows-only distribution. Each package has one ``any`` wheel or exactly one x86_64 and one
    aarch64 wheel.
    """
    problems: list[str] = []
    for key, rows in sorted(locks.items()):
        if not isinstance(rows, list):
            problems.append(f"lock-manifest.json: {key} is not a list of rows")
            continue
        for row in rows:
            if not isinstance(row, Mapping):
                problems.append(f"lock-manifest.json: {key} has a malformed row")
                continue
            name = canonical(str(row.get("name")))
            if name in WINDOWS_ONLY_NAMES:
                problems.append(f"lock-manifest.json: {key}: {name} is a Windows-only distribution")
            problems += _wheel_row_problems(key, name, str(row.get("version")), row.get("wheels"))
    return problems


def _manifest_problems_of_lock(key: str, lock: Path, rows: object) -> list[str]:
    """Compare the manifest rows of one lock file with the lock file itself (hash SETS)."""
    try:
        pins = parse_lock(lock.read_text(encoding="utf-8"))
    except (LockError, OSError):
        return []  # reported by the lock file checks
    if not isinstance(rows, list):
        return [f"lock-manifest.json: {key} is not a list of rows"]
    problems: list[str] = []
    by_name: dict[str, Mapping[str, Any]] = {}
    for row in rows:
        name = canonical(str(row.get("name")) if isinstance(row, Mapping) else "")
        if not isinstance(row, Mapping) or name in by_name:
            problems.append(f"lock-manifest.json: {key} has a malformed or duplicate row")
            continue
        by_name[name] = row
    for name in sorted(set(pins) ^ set(by_name)):
        where = "only in the lock file" if name in pins else "only in the manifest"
        problems.append(f"lock-manifest.json: {key}: {name} is {where}")
    for name in sorted(set(pins) & set(by_name)):
        version, hashes = pins[name]
        row = by_name[name]
        wheels = row.get("wheels")
        listed = (
            [str(w.get("sha256")) for w in wheels if isinstance(w, Mapping)]
            if isinstance(wheels, list)
            else []
        )
        if row.get("version") != version:
            problems.append(f"lock-manifest.json: {key}: {name} version differs from the lock")
        if sorted(hashes) != sorted(listed) or not all(_SHA256_RE.fullmatch(h) for h in listed):
            problems.append(f"lock-manifest.json: {key}: {name} sha256 set differs from the lock")
    return problems


def _target_problems(targets: object) -> list[str]:
    if not isinstance(targets, Mapping) or set(targets) != set(ARCHES):
        return [f"lock-manifest.json: 'targets' must name exactly {list(ARCHES)}"]
    problems: list[str] = []
    for arch in ARCHES:
        target = targets[arch]
        if not isinstance(target, Mapping) or not all(
            isinstance(target.get(field), str) and target.get(field) for field in TARGET_FIELDS
        ):
            problems.append(f"lock-manifest.json: targets.{arch} needs {list(TARGET_FIELDS)}")
        elif target["glibc"] != TARGET_LIBC[1]:
            problems.append(f"lock-manifest.json: targets.{arch} is not glibc {TARGET_LIBC[1]}")
    return problems


def check_manifest(manifest_path: Path, lock_files: Mapping[str, Path]) -> list[str]:
    """The manifest lists exactly the lock files, with exactly their versions and hash sets.

    ``lock_files`` maps the manifest key (the path relative to the project root, with ``/``) to
    the lock file. The manifest is evidence for a reviewer; a wrong hash in it would mislead one
    while every lock file stays valid (mutation L2 of the Step 1b review). It also names the two
    target architectures and every wheel is checked with ``check_linux_wheels``.
    """
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return [f"{manifest_path.name}: cannot be read ({exc})"]
    locks = manifest.get("locks") if isinstance(manifest, dict) else None
    if not isinstance(locks, dict):
        return [f"{manifest_path.name}: has no 'locks' table"]
    problems: list[str] = _target_problems(manifest.get("targets"))
    if "pin_change" in manifest:
        problems += _pin_change_binding(manifest["pin_change"], locks)
    if UPLOADED_PRIOR_TO_KEY in manifest:
        try:
            parse_cutoff(str(manifest[UPLOADED_PRIOR_TO_KEY]))
        except LockError as exc:
            problems.append(f"lock-manifest.json: {UPLOADED_PRIOR_TO_KEY}: {exc}")
    for key in sorted(set(locks) ^ set(lock_files)):
        what = "a lock file that does not exist" if key in locks else "no entry for this lock file"
        problems.append(f"lock-manifest.json: {key}: {what}")
    for key in sorted(set(locks) & set(lock_files)):
        problems += _manifest_problems_of_lock(key, lock_files[key], locks[key])
    problems += check_linux_wheels(locks)
    return problems


def verify(layout: Layout = DEFAULT_LAYOUT) -> list[str]:
    """Offline checks of every lock file. Returns problems (empty means acceptable)."""
    problems: list[str] = []
    parsed: dict[Path, dict[str, tuple[str, tuple[str, ...]]]] = {}
    for path in layout.lock_files():
        if not path.is_file():
            problems.append(f"missing: {layout.key_of(path)}")
            continue
        try:
            parsed[path] = parse_lock(path.read_text(encoding="utf-8"))
        except LockError as exc:
            problems.append(f"{layout.key_of(path)}: {exc}")
    # one version and one hash set per package across all lock files, and nothing Windows-only
    seen: dict[str, tuple[str, frozenset[str], Path]] = {}
    for path, entries in parsed.items():
        for name, (version, hashes) in entries.items():
            prior = seen.setdefault(name, (version, frozenset(hashes), path))
            if prior[:2] != (version, frozenset(hashes)):
                problems.append(f"{name}: {path.name} disagrees with {prior[2].name}")
        problems += [
            f"{layout.key_of(path)}: {name} is a Windows-only distribution"
            for name in windows_only_in(list(entries))
        ]
    problems += check_pyproject(layout.pyproject)
    problems += check_manifest(
        layout.manifest, {layout.key_of(path): path for path in layout.lock_files()}
    )
    return problems


def _resolve_main(args: argparse.Namespace, layout: Layout) -> int:
    change = (
        PinChangeRequest(tuple(args.change_pin), args.change_pin_sha256)
        if args.change_pin or args.change_pin_sha256 is not None
        else None
    )
    document = resolve_arch(
        args.arch,
        layout=layout,
        python=args.python,
        hold_from=args.hold_from,
        uploaded_prior_to=args.uploaded_prior_to,
        image=args.image,
        change_pin=change,
        extend_group=args.extend_group,
    )
    text = json.dumps(document, indent=1, sort_keys=True) + "\n"
    if args.out == "-":
        sys.stdout.write(text)
    else:
        Path(args.out).write_text(text, encoding="utf-8", newline="\n")
    counts = {key: len(res["pins"]) for key, res in document["locks"].items()}
    print(f"resolved for {args.arch}: {counts}", file=sys.stderr)
    return 0


def _report(problems: Sequence[str]) -> int:
    for problem in problems:
        print(f"PROBLEM: {problem}", file=sys.stderr)
    if not problems:
        print("lock files: OK")
    return 1 if problems else 0


def main(argv: Sequence[str] | None = None) -> int:
    """Command line entry point."""
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n", maxsplit=1)[0])
    parser.add_argument("--root", type=Path, default=ROOT, help="project root (default: this tree)")
    commands = parser.add_subparsers(dest="command", required=True)
    resolve_parser = commands.add_parser("resolve", help="resolve natively for one architecture")
    resolve_parser.add_argument("--arch", required=True, choices=ARCHES)
    resolve_parser.add_argument("--python", type=Path, default=Path(sys.executable))
    resolve_parser.add_argument("--hold-from", type=Path, help="hold the versions of this lock")
    resolve_parser.add_argument(
        "--extend-group",
        choices=("lab",),
        help="add only the LAB dependency closure while preserving every existing pin/hash",
    )
    resolve_parser.add_argument(
        "--change-pin",
        action="append",
        default=[],
        help="one human-approved existing name==version; requires --hold-from and exact wheel hash",
    )
    resolve_parser.add_argument(
        "--change-pin-sha256", help="sha256 of the only wheel allowed for --change-pin"
    )
    resolve_parser.add_argument(
        "--uploaded-prior-to",
        metavar="UTC_INSTANT",
        help="pip ignores wheels uploaded after this UTC instant (example: 2026-09-25T00:00:00Z)",
    )
    resolve_parser.add_argument("--image", default="", help="digest of the image it runs in")
    resolve_parser.add_argument("--out", default="-", help="resolution document ('-': stdout)")
    merge_parser = commands.add_parser("merge", help="write the locks from both resolutions")
    for arch in ARCHES:
        merge_parser.add_argument(f"--{arch}", type=Path, required=True, dest=arch)
    commands.add_parser("verify", help="offline checks of every lock file")
    args = parser.parse_args(argv)
    layout = Layout(args.root.resolve())
    try:
        if args.command == "resolve":
            return _resolve_main(args, layout)
        if args.command == "merge":
            written = merge(layout, {arch: getattr(args, arch) for arch in ARCHES})
            print(f"wrote {', '.join(written)} and {layout.key_of(layout.manifest)}")
        return _report(verify(layout))
    except LockError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
