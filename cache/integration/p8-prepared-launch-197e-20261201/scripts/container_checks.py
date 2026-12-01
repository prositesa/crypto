"""Local, synthetic IMAGE controls C1/C3/C4, Linux PLAN L9 and scoped C3 amendment.

Never run against a user container or real credentials. The image must already
exist by immutable ID; all router context sources and supplied build artifacts must
be pinned. New labelled resources only, same-image SSH client/internal network,
no host mounts/ports/socket, no pull/build or capability relaxation. SSH private
fixture keys stay in the client's tmpfs, never exported or written to evidence.

This is an affected IMAGE control run, not linux_gate/whole-L9 acceptance.
Default image Core/release remains HELD. Missing core.sock/real Core or incomplete
observations remain UNQUALIFIED. No synthetic observation becomes real C2,
restart/rotation, C5-C7, production readiness or migration proof.
"""

from __future__ import annotations

import argparse
import base64
import gzip
import hashlib
import io
import json
import re
import secrets
import shlex
import stat
import subprocess
import sys
import tarfile
import tempfile
import threading
import zipfile
from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path
from typing import TYPE_CHECKING, Final, Protocol, cast

if TYPE_CHECKING:
    from collections.abc import Mapping

# Isolated development CLI imports only this repository's existing audited context reader.
if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve(strict=True).parents[1]))

from deploy.router import release_manifest

from scripts.deploy import build_image_context as context_builder
from scripts.deploy.build_sbox_bootstrap import WHEEL_NAME

LEGACY_V1_SOURCE_FILES: Final = (
    "deploy/router/Dockerfile",
    "deploy/router/.dockerignore",
    "deploy/router/entrypoint.sh",
    "deploy/router/sshd_config",
    "deploy/router/profile.sh",
    "deploy/router/supervisor.py",
    "deploy/router/supervisor_image.py",
    "deploy/router/wrappers.sh",
    "deploy/router/health.sh",
    "deploy/router/bootstrap.toml",
    "deploy/router/brain_spawn_helper.py",
    "deploy/router/brain_root_policy.py",
    "deploy/router/brain_release.py",
)
LEGACY_V1_IMAGE_SOURCE_FILES: Final = (
    "deploy/router/Dockerfile",
    "deploy/router/.dockerignore",
    "deploy/router/entrypoint.sh",
    "deploy/router/sshd_config",
    "deploy/router/profile.sh",
    "deploy/router/supervisor.py",
    "deploy/router/supervisor_image.py",
    "deploy/router/wrappers.sh",
    "deploy/router/health.sh",
    "deploy/router/bootstrap.example.toml",
    "deploy/router/brain_spawn_helper.py",
    "deploy/router/brain_root_policy.py",
    "deploy/router/brain_cli_install.py",
    "deploy/router/brain_release.py",
    "deploy/router/brain_account_homes.py",
    "deploy/router/brain_account_operations.py",
    "deploy/router/brain_clock_probe.py",
    "deploy/router/brain_runtime_policy.py",
    "deploy/router/brain_startup.py",
    "deploy/router/brain_startup_coordinator.py",
    "deploy/router/release_manifest.py",
    "deploy/router/trader_release.py",
    "deploy/router/portal_tls.py",
    "deploy/router/safebox_state.py",
    "deploy/router/safebox_tls.py",
    "deploy/router/safebox_web.py",
    "deploy/router/sbox_release.py",
    "deploy/router/sbox_tls_control.py",
    "deploy/router/sbox_health.py",
)
SOURCE_FILES: Final = (
    *LEGACY_V1_IMAGE_SOURCE_FILES,
    "src/trader_harness/providers/kimi/prep.py",
    "src/trader_harness/providers/copilot/prep.py",
)
BAKED_FILES: Final = {
    "/usr/local/lib/trader-vps/brain_kimi_prep.py": "src/trader_harness/providers/kimi/prep.py",
    "/usr/local/lib/trader-vps/brain_copilot_prep.py": (
        "src/trader_harness/providers/copilot/prep.py"
    ),
    "/usr/local/sbin/trader-vps-entrypoint": "deploy/router/entrypoint.sh",
    "/etc/ssh/sshd_config": "deploy/router/sshd_config",
    "/etc/profile.d/trader-vps.sh": "deploy/router/profile.sh",
    "/usr/local/lib/trader-vps/supervisor.py": "deploy/router/supervisor.py",
    "/usr/local/lib/trader-vps/supervisor_image.py": "deploy/router/supervisor_image.py",
    "/usr/local/sbin/trader-vault": "deploy/router/wrappers.sh",
    "/usr/local/sbin/trader-ctl": "deploy/router/wrappers.sh",
    "/usr/local/bin/trader-vps-health": "deploy/router/health.sh",
    "/etc/trader/bootstrap.toml": "deploy/router/bootstrap.example.toml",
    "/usr/local/lib/trader-vps/brain_spawn_helper.py": "deploy/router/brain_spawn_helper.py",
    "/usr/local/lib/trader-vps/brain_root_policy.py": "deploy/router/brain_root_policy.py",
    "/usr/local/lib/trader-vps/brain_cli_install.py": "deploy/router/brain_cli_install.py",
    "/usr/local/lib/trader-vps/brain_release.py": "deploy/router/brain_release.py",
    "/usr/local/lib/trader-vps/brain_account_homes.py": "deploy/router/brain_account_homes.py",
    "/usr/local/lib/trader-vps/brain_account_operations.py": (
        "deploy/router/brain_account_operations.py"
    ),
    "/usr/local/lib/trader-vps/brain_clock_probe.py": "deploy/router/brain_clock_probe.py",
    "/usr/local/lib/trader-vps/brain_runtime_policy.py": "deploy/router/brain_runtime_policy.py",
    "/usr/local/lib/trader-vps/brain_startup.py": "deploy/router/brain_startup.py",
    "/usr/local/lib/trader-vps/brain_startup_coordinator.py": (
        "deploy/router/brain_startup_coordinator.py"
    ),
    "/usr/local/sbin/trader-brain": "deploy/router/wrappers.sh",
    "/usr/local/sbin/trader-safebox": "deploy/router/wrappers.sh",
    "/usr/local/sbin/trader-release": "deploy/router/trader_release.py",
    "/usr/local/lib/trader-vps/trader_release.py": "deploy/router/trader_release.py",
    "/usr/local/lib/trader-vps/release_manifest.py": "deploy/router/release_manifest.py",
    "/usr/local/lib/python3.14/site-packages/deploy/router/trader_release.py": (
        "deploy/router/trader_release.py"
    ),
    "/usr/local/lib/python3.14/site-packages/deploy/router/release_manifest.py": (
        "deploy/router/release_manifest.py"
    ),
    # The generated context manifest itself (Dockerfile COPY into /opt/trader); its digest is
    # measured from the complete context and is never written back into that manifest.
    "/opt/trader/context-manifest.json": "deploy/router/context-manifest.json",
    "/usr/local/lib/trader-vps/portal_tls.py": "deploy/router/portal_tls.py",
    "/usr/local/lib/trader-vps/safebox_state.py": "deploy/router/safebox_state.py",
    "/usr/local/lib/trader-vps/safebox_tls.py": "deploy/router/safebox_tls.py",
    "/usr/local/lib/trader-vps/safebox_web.py": "deploy/router/safebox_web.py",
    "/usr/local/lib/trader-vps/sbox_release.py": "deploy/router/sbox_release.py",
    "/usr/local/lib/trader-vps/sbox_tls_control.py": "deploy/router/sbox_tls_control.py",
    "/usr/local/bin/trader-sbox-health": "deploy/router/sbox_health.py",
}
RUN_LABEL: Final = "crypto.image-controls.run"
OWNER_LABEL: Final = "crypto.image-controls.source"
HEX: Final = re.compile(r"[0-9a-f]{64}")
IMAGE: Final = re.compile(r"sha256:[0-9a-f]{64}")
LABEL: Final = re.compile(r"[a-z][a-z0-9-]{0,23}")
ROOT: Final = Path(__file__).resolve().parents[1]
MAX_REPLY: Final = 2 * 1024 * 1024
MAX_SCAN: Final = 4 * 1024 * 1024 * 1024
LIFETIME: Final = 300
MAX_CONTEXT_SOURCE: Final = 256 * 1024 * 1024
MAX_CONTEXT_FILES: Final = 10_000
MAX_CONTEXT_OUTPUTS: Final = 64
QUALIFIED_VERSION: Final = 2
_MIN_PRINTABLE: Final = 32
_ASCII_DEL: Final = 127
_ZIP_DOS: Final = 0
_ZIP_UNIX: Final = 3
_ZIP_DOS_DIRECTORY: Final = 0x10


@dataclass(frozen=True, slots=True)
class FrozenContextSource:
    """Captured Git archive DATA; this is never image or deployment approval."""

    head: str
    inventory_sha256: str
    archive_sha256: str
    files: dict[str, bytes] = field(repr=False)


@dataclass(frozen=True, slots=True)
class ImageContextBinding:
    """Captured build inputs. Native image observations are still required separately."""

    head: str
    source_inventory_sha256: str
    source_archive_sha256: str
    files: dict[str, bytes] = field(repr=False)
    baked: dict[str, str]

    def body(self) -> dict[str, object]:
        return {
            "source_head": self.head,
            "source_inventory_sha256": self.source_inventory_sha256,
            "source_archive_sha256": self.source_archive_sha256,
            "files": {
                name: {"sha256": digest(data), "size": len(data)}
                for name, data in sorted(self.files.items())
            },
            "baked": self.baked.copy(),
        }


@dataclass(frozen=True, slots=True)
class ImageInputs:
    source_manifest_sha256: str
    source_pins: dict[str, str]
    artifacts: tuple[tuple[Path, str, str], ...]
    context: ImageContextBinding


class ControlError(ValueError):
    """Closed errors only: never include Docker output, arguments or payloads."""


class Outcome(StrEnum):
    PASS = "PASS"  # noqa: S105 -- Closed test outcome, not a credential.
    FAIL = "FAIL"
    UNQUALIFIED = "UNQUALIFIED"


@dataclass(frozen=True)
class Case:
    name: str
    outcome: Outcome
    facts: dict[str, bool]

    def body(self) -> dict[str, object]:
        return {"name": self.name, "outcome": self.outcome.value, "facts": self.facts}


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def strict_json(data: bytes) -> object:
    def pairs(items: list[tuple[str, object]]) -> dict[str, object]:
        result: dict[str, object] = {}
        for key, value in items:
            if key in result:
                raise ControlError("DUPLICATE_JSON_FIELD")
            result[key] = value
        return result

    def reject_constant(_value: str) -> object:
        raise ControlError("JSON_REFUSED")

    if len(data) > MAX_REPLY:
        raise ControlError("REPLY_LIMIT")
    try:
        return json.loads(data, object_pairs_hook=pairs, parse_constant=reject_constant)
    except (UnicodeError, ValueError, RecursionError):
        raise ControlError("JSON_REFUSED") from None


def facts(data: object, expected: frozenset[str]) -> dict[str, bool]:
    if type(data) is not dict or set(data) != expected:
        raise ControlError("FACT_SHAPE")
    if any(type(value) is not bool for value in data.values()):
        raise ControlError("FACT_TYPE")
    return cast("dict[str, bool]", data).copy()


def judge(name: str, data: object, expected: frozenset[str]) -> Case:
    try:
        held = facts(data, expected | {"complete"})
    except ControlError:
        return Case(name, Outcome.UNQUALIFIED, {})
    if not held.pop("complete"):
        return Case(name, Outcome.UNQUALIFIED, held)
    return Case(name, Outcome.PASS if all(held.values()) else Outcome.FAIL, held)


# B10 witnesses are separate from the retained C1/C3/C4 report. In particular a
# healthy held SSH server cannot establish a CLI's environment, peer admission,
# network isolation or parent-death behaviour. Missing witnesses stay UNQUALIFIED.
BRAIN_CASE_FIELDS: Final = {
    "C8": frozenset({"every_forbidden_name_refused", "process_environments_clean"}),
    "C9": frozenset({"uid_exact", "homes_private", "protected_paths_denied", "no_capabilities"}),
    "C10": frozenset({"core_refuses_nonrunner", "runner_refuses_noncore", "shared_mount_peers"}),
    "C11": frozenset({"internal_network", "brain_to_vps_tcp_denied"}),
    "C12": frozenset({"native_setpriv_prlimit", "real_helper_path", "parent_death_no_cli"}),
    "C13": frozenset({"real_helper_path", "cli_uid_exact", "cli_environment_exact"}),
    "C14": frozenset({"real_cli_uid", "second_connection_refused", "security_event_recorded"}),
    "C-AT1": frozenset({"attested_uid_bound", "forged_attestation_refused"}),
    "C-AT2": frozenset({"attest_mount_erofs", "bad_statement_refused", "lower_seq_refused"}),
    "C-AT3": frozenset({"first_use_pin_bound", "changed_approval_key_refused"}),
}


def brain_cases(observations: Mapping[str, object]) -> tuple[Case, ...]:
    """Judge complete native witnesses only, without promoting retained results."""
    if set(observations) - set(BRAIN_CASE_FIELDS):
        raise ControlError("BRAIN_CASE_SCOPE")
    return tuple(
        judge(name, observations.get(name), fields) for name, fields in BRAIN_CASE_FIELDS.items()
    )


def canary() -> str:
    raw = secrets.token_bytes(32)

    def encode(value: bytes) -> str:
        return base64.urlsafe_b64encode(value).rstrip(b"=").decode("ascii")

    return (
        "tvk1."
        + encode(raw)
        + "."
        + encode(hashlib.sha256(b"trader-vault/1/check" + raw).digest()[:4])
    )


def variants(values: tuple[str, ...]) -> tuple[bytes, ...]:
    result: set[bytes] = set()
    for value in values:
        text = value.encode("ascii")
        raw = base64.urlsafe_b64decode(value.split(".")[1] + "=")
        for item in (text, raw):
            result.update((item, item.hex().encode(), item.hex().upper().encode()))
            result.update((base64.b64encode(item), base64.urlsafe_b64encode(item)))
            result.add(base64.urlsafe_b64encode(item).rstrip(b"="))
    return tuple(sorted(result))


def contains(data: bytes, needles: tuple[bytes, ...]) -> bool:
    return any(item in data for item in needles)


def safe_relative(root: Path, name: object) -> Path:
    if type(name) is not str or not name.startswith("artifacts/") or "\\" in name:
        raise ControlError("ARTIFACT_PATH")
    path = Path(name)
    if (
        path.is_absolute()
        or path.as_posix() != name
        or any(part in {".", ".."} for part in path.parts)
    ):
        raise ControlError("ARTIFACT_PATH")
    current = root
    for part in path.parts:
        current /= part
        if current.is_symlink():
            raise ControlError("ARTIFACT_LINK")
    if not current.is_file() or not current.resolve().is_relative_to(root.resolve()):
        raise ControlError("ARTIFACT_PATH")
    if current.stat().st_nlink != 1:
        raise ControlError("ARTIFACT_LINK")
    return current


def manifest(path: Path, image: str) -> tuple[dict[str, str], tuple[tuple[Path, str, str], ...]]:
    document = strict_json(path.read_bytes())
    if type(document) is not dict or set(document) != {"v", "image_id", "files", "artifacts"}:
        raise ControlError("MANIFEST_SHAPE")
    if type(document["v"]) is not int or document["v"] != 1 or document["image_id"] != image:
        raise ControlError("MANIFEST_BINDING")
    files = document["files"]
    if type(files) is not dict or set(files) != set(SOURCE_FILES):
        raise ControlError("SOURCE_SCOPE")
    for name, value in files.items():
        if type(value) is not str or HEX.fullmatch(value) is None:
            raise ControlError("SOURCE_DIGEST")
        target = ROOT / name
        if target.is_symlink() or digest(target.read_bytes()) != value:
            raise ControlError("SOURCE_CHANGED")
    return cast("dict[str, str]", files).copy(), _artifacts(document["artifacts"], path.parent)


def _artifacts(entries: object, base: Path) -> tuple[tuple[Path, str, str], ...]:
    if type(entries) is not list:
        raise ControlError("ARTIFACT_SHAPE")
    result: list[tuple[Path, str, str]] = []
    seen: set[str] = set()
    for entry in entries:
        if type(entry) is not dict or set(entry) != {"path", "sha256", "kind"}:
            raise ControlError("ARTIFACT_SHAPE")
        kind = entry["kind"]
        if type(kind) is not str or kind not in {"BUILD_LOG", "RELEASE_BUNDLE"}:
            raise ControlError("ARTIFACT_KIND")
        name, expected = entry["path"], entry["sha256"]
        target = safe_relative(base, name)
        if type(expected) is not str or HEX.fullmatch(expected) is None or name in seen:
            raise ControlError("ARTIFACT_DIGEST")
        seen.add(name)
        if file_digest(target) != expected:
            raise ControlError("ARTIFACT_CHANGED")
        result.append((target, expected, kind))
    return tuple(result)


def file_digest(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def _context_input(path: Path, maximum: int) -> bytes:
    """Reuse B10's native held-handle/FD reader, including Windows ChangeTime checks."""
    absolute = path.absolute()
    try:
        context_builder._directory(absolute.parent)  # noqa: SLF001 -- Reuse the audited B10 input boundary.
        return context_builder._read(absolute, maximum)  # noqa: SLF001 -- Preserve native metadata checks.
    except (context_builder.ContextError, OSError, AttributeError):
        raise ControlError("CONTEXT_INPUT_REFUSED") from None


def _context_source_name(value: object) -> str:
    if (
        type(value) is not str
        or not value
        or "\\" in value
        or any(
            ord(character) < _MIN_PRINTABLE or ord(character) == _ASCII_DEL for character in value
        )
    ):
        raise ControlError("CONTEXT_SOURCE_NAME")
    path = Path(value)
    if (
        path.is_absolute()
        or path.as_posix() != value
        or any(
            part in {".", "..", ".git", ".cache", ".venv", "__pycache__", ".env"}
            for part in path.parts
        )
    ):
        raise ControlError("CONTEXT_SOURCE_NAME")
    return value


def _context_git_blobs(head: str) -> dict[str, tuple[str, str]]:
    """Read the actual known commit from this repository, never a manifest's favourable flag."""
    if re.fullmatch(r"[0-9a-f]{40}", head) is None:
        raise ControlError("CONTEXT_SOURCE_HEAD")
    observed = subprocess.run(
        ("git", "-C", str(ROOT), "ls-tree", "-rz", "--full-tree", head),
        capture_output=True,
        check=False,
        timeout=45,
    )
    if observed.returncode != 0:
        raise ControlError("CONTEXT_SOURCE_COMMIT")
    result: dict[str, tuple[str, str]] = {}
    for entry in observed.stdout.split(b"\0"):
        if not entry:
            continue
        metadata, name = entry.split(b"\t", 1)
        mode, kind, blob = metadata.decode("ascii").split()
        decoded = _context_source_name(name.decode("utf-8"))
        if kind != "blob" or mode not in {"100644", "100755"} or decoded in result:
            raise ControlError("CONTEXT_SOURCE_TREE")
        result[decoded] = mode, blob
    if not result or len(result) > MAX_CONTEXT_FILES:
        raise ControlError("CONTEXT_SOURCE_COUNT")
    return result


def _context_zip_mode(row: zipfile.ZipInfo, mode: str | None = None) -> bool:
    # Git on Windows records DOS metadata; actual Git tree mode remains authoritative.
    if row.create_system == _ZIP_DOS:
        return row.external_attr == (_ZIP_DOS_DIRECTORY if row.is_dir() else 0)
    if row.create_system != _ZIP_UNIX:
        return False
    native = row.external_attr >> 16
    return stat.S_ISDIR(native) if row.is_dir() else mode is not None and native == int(mode, 8)


def _context_zip_files(
    archive_bytes: bytes,
    head: str,
    pins: dict[str, str],
    blobs: dict[str, tuple[str, str]],
) -> dict[str, bytes]:
    directories = {
        parent.as_posix() + "/"
        for name in pins
        for parent in Path(name).parents
        if parent != Path()
    }
    files: dict[str, bytes] = {}
    total = 0
    # ZipFile reads our captured bytes, never a later pathname replacement.
    with zipfile.ZipFile(io.BytesIO(archive_bytes)) as bundle:
        rows = bundle.infolist()
        if bundle.comment.decode("ascii") != head or len({row.filename for row in rows}) != len(
            rows
        ):
            raise ControlError("CONTEXT_SOURCE_ARCHIVE")
        for row in rows:
            if row.is_dir():
                if row.filename not in directories or not _context_zip_mode(row):
                    raise ControlError("CONTEXT_SOURCE_ARCHIVE")
                continue
            name = _context_source_name(row.filename)
            if name not in blobs or not _context_zip_mode(row, blobs[name][0]):
                raise ControlError("CONTEXT_SOURCE_ARCHIVE")
            total += row.file_size
            if row.file_size > MAX_CONTEXT_SOURCE or total > MAX_CONTEXT_SOURCE:
                raise ControlError("CONTEXT_SOURCE_SIZE")
            data = bundle.read(row)
            blob = hashlib.sha1(
                b"blob " + str(len(data)).encode("ascii") + b"\0" + data, usedforsecurity=False
            ).hexdigest()
            if digest(data) != pins[name] or blob != blobs[name][1]:
                raise ControlError("CONTEXT_SOURCE_BYTES")
            files[name] = data
    if set(files) != set(pins):
        raise ControlError("CONTEXT_SOURCE_ARCHIVE")
    return files


def _frozen_context_source(inventory: Path, archive: Path) -> FrozenContextSource:
    """Verify every captured archive member against both inventory and actual Git blobs."""
    inventory_bytes = _context_input(inventory, MAX_REPLY)
    archive_bytes = _context_input(archive, MAX_CONTEXT_SOURCE)
    value = strict_json(inventory_bytes)
    if type(value) is not dict or set(value) != {"head", "files", "archive_sha256"}:
        raise ControlError("CONTEXT_SOURCE_INVENTORY")
    head, pins = value["head"], value["files"]
    if (
        type(head) is not str
        or type(pins) is not dict
        or value["archive_sha256"] != digest(archive_bytes)
    ):
        raise ControlError("CONTEXT_SOURCE_INVENTORY")
    blobs = _context_git_blobs(head)
    if set(pins) != set(blobs) or any(
        type(item) is not str or HEX.fullmatch(item) is None for item in pins.values()
    ):
        raise ControlError("CONTEXT_SOURCE_INVENTORY")
    files = _context_zip_files(archive_bytes, head, cast("dict[str, str]", pins), blobs)
    if (
        _context_input(inventory, MAX_REPLY) != inventory_bytes
        or _context_input(archive, MAX_CONTEXT_SOURCE) != archive_bytes
    ):
        raise ControlError("CONTEXT_INPUT_CHANGED")
    return FrozenContextSource(head, digest(inventory_bytes), digest(archive_bytes), files)


def frozen_context_source(inventory: Path, archive: Path) -> FrozenContextSource:
    """Closed source-capture boundary; malformed input never echoes native exceptions."""
    try:
        return _frozen_context_source(inventory, archive)
    except ControlError:
        raise
    except (
        OSError,
        ValueError,
        RuntimeError,
        EOFError,
        NotImplementedError,
        zipfile.BadZipFile,
        subprocess.SubprocessError,
    ):
        raise ControlError("CONTEXT_SOURCE_REFUSED") from None


def _context_reference(value: object, base: Path, maximum: int) -> tuple[Path, bytes]:
    if type(value) is not dict or set(value) != {"path", "sha256"}:
        raise ControlError("CONTEXT_REFERENCE")
    expected = value["sha256"]
    if type(expected) is not str or HEX.fullmatch(expected) is None:
        raise ControlError("CONTEXT_REFERENCE")
    path = safe_relative(base, value["path"])
    data = _context_input(path, maximum)
    if digest(data) != expected:
        raise ControlError("CONTEXT_REFERENCE_CHANGED")
    return path, data


def _context_tree(directory: Path) -> dict[str, bytes]:
    try:
        context_builder._directory(directory)  # noqa: SLF001 -- Same B10 native filesystem boundary.
        names, directories = context_builder._scan(directory)  # noqa: SLF001 -- Reject all links/extras.
    except (OSError, context_builder.ContextError):
        raise ControlError("CONTEXT_TREE_REFUSED") from None
    expected_dirs = {
        parent.as_posix() for name in names for parent in Path(name).parents if parent != Path()
    }
    if directories != expected_dirs or len(names) > MAX_CONTEXT_OUTPUTS:
        raise ControlError("CONTEXT_TREE_SCOPE")
    result: dict[str, bytes] = {}
    total = 0
    for name in sorted(names):
        _context_source_name(name)
        data = _context_input(
            directory / name, min(release_manifest.MAX_MEMBER, MAX_CONTEXT_SOURCE - total)
        )
        result[name] = data
        total += len(data)
    return result


def _context_output_name(source: str) -> str:
    """Map each closed original source to the basename emitted by its actual producer."""
    for alias, path in context_builder.PROVIDER_PREP_FILES.items():
        if source == path:
            return alias
    return source.removeprefix("deploy/router/")


def _context_baked(files: Mapping[str, bytes]) -> dict[str, str]:
    """Closed COPY census, including every wrapper alias and original release artifacts."""
    expected = {path: _context_output_name(name) for path, name in BAKED_FILES.items()}
    wheels = sorted(
        name for name in files if name.startswith("safe-box-wheels/") and name.endswith(".whl")
    )
    if len(wheels) != len(context_builder.SAFEBOX_REQUIREMENTS) or any(
        "/" in name.removeprefix("safe-box-wheels/") for name in wheels
    ):
        raise ControlError("CONTEXT_WHEEL_SCOPE")
    expected.update({"/opt/wheels/safebox/" + Path(name).name: name for name in wheels})
    expected["/opt/wheels/safebox.lock"] = "safe-box-wheels/safebox.lock"
    expected["/opt/bootstrap/" + WHEEL_NAME] = "sbox-bootstrap/" + WHEEL_NAME
    expected["/opt/sbox-bootstrap/source.json"] = "sbox-bootstrap/source.json"
    for name in ("release.tar", "MANIFEST.toml", "release.json"):
        expected["/opt/sbox-bootstrap/" + name] = "sbox-bootstrap/" + name
    expected["/opt/sbox-bootstrap/" + context_builder.CORE_SUBSETS] = context_builder.CORE_SUBSETS
    observed: dict[str, str] = {}
    for line in files["Dockerfile"].decode("utf-8").splitlines():
        if not line.startswith("COPY "):
            continue
        words = shlex.split(line)[1:]
        flags = [word for word in words if word.startswith("--")]
        if not any(re.fullmatch(r"--chmod=0[0-7]{3}", flag) for flag in flags) or any(
            not re.fullmatch(r"--chmod=0[0-7]{3}|--chown=0:0", flag) for flag in flags
        ):
            raise ControlError("CONTEXT_COPY_SCOPE")
        arguments = [word for word in words if not word.startswith("--")]
        sources, target = arguments[:-1], arguments[-1]
        if sources == ["safe-box-wheels/*.whl"]:
            sources = wheels
        for name in sources:
            path = target + Path(name).name if target.endswith("/") else target
            if path in observed or expected.get(path) != name or name not in files:
                raise ControlError("CONTEXT_COPY_SCOPE")
            observed[path] = name
    if observed != expected:
        raise ControlError("CONTEXT_COPY_SCOPE")
    return {path: digest(files[name]) for path, name in sorted(observed.items())}


def _verified_context(value: object, base: Path, pins: dict[str, str]) -> ImageContextBinding:
    if type(value) is not dict or set(value) != {"manifest", "source_inventory", "source_archive"}:
        raise ControlError("CONTEXT_BINDING")
    context_path, context_bytes = _context_reference(value["manifest"], base, MAX_REPLY)
    inventory, _ = _context_reference(value["source_inventory"], base, MAX_REPLY)
    archive, _ = _context_reference(value["source_archive"], base, MAX_CONTEXT_SOURCE)
    if context_path.name != context_builder.MANIFEST:
        raise ControlError("CONTEXT_MANIFEST_NAME")
    source = frozen_context_source(inventory, archive)
    if any(digest(source.files[name]) != pin for name, pin in pins.items()):
        raise ControlError("CONTEXT_ROUTER_SOURCE")
    # These are the actual trusted producer inputs, not a manifest's assertion that they ran.
    producers = (
        "scripts/deploy/build_image_context.py",
        "scripts/deploy/build_sbox_bootstrap.py",
        "deploy/router/release_manifest.py",
    )
    if any(_context_input(ROOT / name, MAX_REPLY) != source.files[name] for name in producers):
        raise ControlError("CONTEXT_PRODUCER_SOURCE")
    files = _context_tree(context_path.parent)
    wheels = {
        name.removeprefix("safe-box-wheels/"): data
        for name, data in files.items()
        if name.startswith("safe-box-wheels/") and name.endswith(".whl")
    }
    try:
        expected = context_builder.context_files(
            source.files,
            wheels,
            release_manifest.Target("cp314", context_builder.PRODUCT_PLATFORM),
            source_head=source.head,
        )
    except (ValueError, KeyError):
        raise ControlError("CONTEXT_PROVENANCE_REFUSED") from None
    if files != expected or files.get(context_builder.MANIFEST) != context_bytes:
        raise ControlError("CONTEXT_BYTES")
    binding = ImageContextBinding(
        source.head, source.inventory_sha256, source.archive_sha256, files, _context_baked(files)
    )
    if (
        _context_tree(context_path.parent) != files
        or frozen_context_source(inventory, archive) != source
    ):
        raise ControlError("CONTEXT_INPUT_CHANGED")
    return binding


def _qualified_manifest(path: Path, image: str) -> ImageInputs:
    """V2 alone can start current IMAGE controls; legacy V1 receipts stay readable."""
    before = _context_input(path, MAX_REPLY)
    value = strict_json(before)
    if type(value) is not dict or set(value) != {"v", "image_id", "files", "artifacts", "context"}:
        raise ControlError("QUALIFIED_MANIFEST_SHAPE")
    if type(value["v"]) is not int or value["v"] != QUALIFIED_VERSION or value["image_id"] != image:
        raise ControlError("QUALIFIED_MANIFEST_BINDING")
    pins = value["files"]
    if (
        type(pins) is not dict
        or set(pins) != set(SOURCE_FILES)
        or any(type(pin) is not str or HEX.fullmatch(pin) is None for pin in pins.values())
    ):
        raise ControlError("SOURCE_SCOPE")
    held = cast("dict[str, str]", pins).copy()
    if any(digest(_context_input(ROOT / name, MAX_REPLY)) != pin for name, pin in held.items()):
        raise ControlError("SOURCE_CHANGED")
    binding = _verified_context(value["context"], path.absolute().parent, held)
    artifacts = _artifacts(value["artifacts"], path.absolute().parent)
    if _context_input(path, MAX_REPLY) != before:
        raise ControlError("INPUT_CHANGED")
    return ImageInputs(digest(before), held, artifacts, binding)


def qualified_manifest(path: Path, image: str) -> ImageInputs:
    try:
        return _qualified_manifest(path, image)
    except ControlError:
        raise
    except (OSError, ValueError, KeyError, IndexError, TypeError):
        raise ControlError("QUALIFIED_INPUT_REFUSED") from None


@dataclass(frozen=True)
class Resource:
    kind: str
    name: str
    identity: str

    def __post_init__(self) -> None:
        if (
            type(self.kind) is not str
            or self.kind not in {"container", "network"}
            or type(self.name) is not str
            or re.fullmatch(r"cc-[a-z][a-z0-9-]{0,23}-[0-9a-f]{16}-(net|client|server)", self.name)
            is None
            or type(self.identity) is not str
            or HEX.fullmatch(self.identity) is None
        ):
            raise ControlError("RESOURCE_IDENTITY")


def owned(document: object, resource: Resource, run: str, source: str) -> bool:
    if type(document) is not list or len(document) != 1 or type(document[0]) is not dict:
        return False
    row = document[0]
    metadata = row.get("Config") if resource.kind == "container" else row
    if type(metadata) is not dict:
        return False
    labels = metadata.get("Labels")
    identity = row.get("Id") if resource.kind != "volume" else row.get("Name")
    name = row.get("Name")
    return (
        re.fullmatch(
            r"cc-[a-z][a-z0-9-]{0,23}-" + re.escape(run) + r"-(net|client|server)", resource.name
        )
        is not None
        and type(labels) is dict
        and labels.get(RUN_LABEL) == run
        and labels.get(OWNER_LABEL) == source
        and identity == resource.identity
        and type(name) is str
        and name in {resource.name, "/" + resource.name}
    )


def _read_log_stream(
    stream: ByteReader,
    buffer: bytearray,
    incomplete: threading.Event,
    process: subprocess.Popen[bytes],
) -> None:
    try:
        while chunk := stream.read(64 * 1024):
            if len(buffer) + len(chunk) > MAX_REPLY:
                incomplete.set()
                break
            buffer.extend(chunk)
    except (OSError, ValueError):
        incomplete.set()
    finally:
        if incomplete.is_set():
            try:
                process.kill()
            except OSError:
                incomplete.set()


def _bounded_log_output(
    command: tuple[str, ...], timeout: int
) -> subprocess.CompletedProcess[bytes]:
    """Read both complete log streams in memory, with finite byte/time limits."""
    process = subprocess.Popen(
        command,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        bufsize=0,
    )
    stdout, stderr = process.stdout, process.stderr
    if stdout is None or stderr is None:
        process.kill()
        process.wait(timeout=5)
        raise ControlError("DOCKER_COMMAND_REFUSED")
    buffers = (bytearray(), bytearray())
    incomplete = threading.Event()

    def stop() -> None:
        try:
            process.kill()
        except OSError:
            incomplete.set()

    readers = (
        threading.Thread(
            target=_read_log_stream, args=(stdout, buffers[0], incomplete, process), daemon=True
        ),
        threading.Thread(
            target=_read_log_stream, args=(stderr, buffers[1], incomplete, process), daemon=True
        ),
    )
    try:
        for reader in readers:
            reader.start()
        try:
            code = process.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            incomplete.set()
            stop()
            code = process.wait(timeout=5)
        for reader in readers:
            reader.join(timeout=1)
        if incomplete.is_set() or any(reader.is_alive() for reader in readers):
            raise ControlError("DOCKER_COMMAND_REFUSED")
        return subprocess.CompletedProcess(command, code, bytes(buffers[0]), bytes(buffers[1]))
    finally:
        if process.poll() is None:
            stop()
            process.wait(timeout=5)
        stdout.close()
        stderr.close()


class Docker:
    def __init__(self, context: str = "desktop-linux") -> None:
        self.context = context
        self.budget = threading.Event()
        self.timer = threading.Timer(LIFETIME, self.budget.set)
        self.timer.daemon = True
        self.timer.start()
        self.last_stderr = b""
        self.last_exit: int | None = None
        self.receipts: list[dict[str, object]] = []

    def call(
        self, words: tuple[str, ...], *, payload: bytes | None = None, timeout: int = 45
    ) -> bytes:
        self.last_exit = None
        if self.budget.is_set():
            raise ControlError("RUN_DEADLINE")
        try:
            command = ("docker", "--context", self.context, *words)
            if words[:2] == ("container", "logs"):
                if payload is not None:
                    raise ControlError("DOCKER_COMMAND_REFUSED")
                result = _bounded_log_output(command, timeout)
            else:
                result = subprocess.run(
                    command,
                    input=payload,
                    capture_output=True,
                    timeout=timeout,
                    check=False,
                )
        except (OSError, subprocess.TimeoutExpired):
            raise ControlError("DOCKER_UNAVAILABLE_OR_TIMEOUT") from None
        self.last_exit = result.returncode
        self.last_stderr = result.stderr
        self.receipts.append({"exit": result.returncode, "stderr_sha256": digest(result.stderr)})
        if (
            result.returncode != 0
            or len(result.stdout) > MAX_REPLY
            or len(result.stderr) > MAX_REPLY
        ):
            raise ControlError("DOCKER_COMMAND_REFUSED")
        return result.stdout

    def inspect(self, resource: Resource) -> object:
        return strict_json(self.call((resource.kind, "inspect", resource.name)))


def cleanup(docker: Docker, resources: list[Resource], run: str, source: str) -> bool:
    good = True
    # Give only cleanup its own finite deadline after the measurement deadline.
    docker.timer.cancel()
    docker.budget = threading.Event()
    docker.timer = threading.Timer(60, docker.budget.set)
    docker.timer.daemon = True
    docker.timer.start()
    for resource in reversed(resources):
        try:
            inspection = docker.inspect(resource)
            if not owned(inspection, resource, run, source):
                good = False
                continue
            if resource.kind == "network":
                row = cast("list[dict[str, object]]", inspection)[0]
                attached = row.get("Containers")
                if type(attached) is not dict or attached:
                    good = False
                    continue
            words = (
                (resource.kind, "rm", "--force", "--volumes", resource.name)
                if resource.kind == "container"
                else (resource.kind, "rm", resource.name)
            )
            docker.call(words, timeout=15)
        except ControlError:
            good = False
    docker.timer.cancel()
    return good


ROOT_PROBE = r"""
import base64, errno, hashlib, json, os, platform, stat, sys, time

def baked_file(path, expected):
    parents=[]
    leaf=None
    try:
        parent=os.open('/',os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
        parents.append(parent)
        parts=path.split('/')
        if not path.startswith('/') or any(part in ('','.','..') for part in parts[1:]):
            return False
        for name in parts[1:-1]:
            parent=os.open(name,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW,dir_fd=parent)
            parents.append(parent)
        if any(os.fstat(fd).st_uid!=0 or os.fstat(fd).st_gid!=0 or
               os.fstat(fd).st_mode&0o022 for fd in parents):
            return False
        leaf=os.open(parts[-1],os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK,dir_fd=parent)
        before=os.fstat(leaf)
        identity=lambda info:(info.st_dev,info.st_ino,info.st_mode,info.st_uid,info.st_gid,
                              info.st_nlink,info.st_size,info.st_mtime_ns,info.st_ctime_ns)
        if not (stat.S_ISREG(before.st_mode) and before.st_nlink==1 and
                before.st_uid==before.st_gid==0 and not before.st_mode&0o022 and
                0<before.st_size<=128*1024*1024):
            return False
        observed=hashlib.sha256()
        while True:
            block=os.read(leaf,1024*1024)
            if not block: break
            observed.update(block)
        current=os.stat(parts[-1],dir_fd=parent,follow_symlinks=False)
        return (observed.hexdigest()==expected and
                identity(before)==identity(os.fstat(leaf))==identity(current))
    finally:
        if leaf is not None: os.close(leaf)
        for descriptor in reversed(parents): os.close(descriptor)

def run():
    request=json.load(sys.stdin)
    complete=True
    block=open('/proc/1/environ','rb').read(1024*1024+1)
    values={}
    for field in block.split(b'\0'):
        name,_,value=field.partition(b'=')
        if name in (b'TRADER_VAULT_KEY',b'TRADER_VAULT_KEY_NEXT'):
            if name in values: complete=False
            values[name]=value
    keys_match=(len(values)==2 and len(block)<=1024*1024 and all(
        hashlib.sha256(values.get(name.encode(),b'')).hexdigest()==expected
        for name,expected in request['key_hashes'].items()))
    needles=set()
    for value in values.values():
        raw=base64.urlsafe_b64decode(value.split(b'.')[1]+b'=')
        for item in (value,raw):
            needles.update((item,item.hex().encode(),item.hex().upper().encode(),
                base64.b64encode(item),base64.urlsafe_b64encode(item),
                base64.urlsafe_b64encode(item).rstrip(b'=')))
    baked_match=all(baked_file(path,expected) for path,expected in request['baked'].items())
    limit=time.monotonic()+90
    scanned=0; count=0; leaked=False; suid=False; caps=False; cap_complete=True
    errors=[]
    def walk_error(error): errors.append(True)
    for parent,dirs,files in os.walk('/',followlinks=False,onerror=walk_error):
        if parent=='/': dirs[:]=[name for name in dirs if name not in ('proc','sys','dev')]
        for name in files:
            path=os.path.join(parent,name)
            info=os.lstat(path)
            if not stat.S_ISREG(info.st_mode): continue
            suid=suid or bool(info.st_mode&0o6000)
            try:
                caps=caps or bool(os.getxattr(path,'security.capability',follow_symlinks=False))
            except OSError as error:
                if error.errno not in (errno.ENODATA,errno.ENOTSUP): cap_complete=False
            if any(needle in os.fsencode(path) for needle in needles): leaked=True
            with open(path,'rb') as stream:
                tail=b''
                while True:
                    chunk=stream.read(1024*1024)
                    if not chunk: break
                    scanned+=len(chunk)
                    if scanned>4*1024**3 or time.monotonic()>limit:
                        return {'complete':False}
                    body=tail+chunk
                    leaked=leaked or any(needle in body for needle in needles)
                    tail=body[-255:]
            count+=1
    required=('/data/vault','/data/state','/data/logs','/usr/local/sbin/trader-vault',
              '/usr/local/lib/trader-vps','/data/releases')
    sockets=('/run/trader-core/core.sock','/run/trader-vps/control.sock')
    return {'complete':complete and not errors and count>0,
        'root_uid':os.getuid()==0,'aarch64':platform.machine()=='aarch64',
        'python_3148':sys.version_info[:3]==(3,14,8),'keys_match':keys_match,
        'baked_match':baked_match,'no_key_on_data':not leaked,'no_setuid':not suid,
        'no_file_capabilities':not caps,'capability_scan_complete':cap_complete,
        'c4_paths_present':all(os.path.exists(path) for path in required) and all(
            os.path.exists(path) and stat.S_ISSOCK(os.stat(path).st_mode) for path in sockets)}
try:
    print(json.dumps(run(),separators=(',',':')))
except BaseException:
    print('{"complete":false}')
"""

SSH_PROBE = r"""
import ctypes, errno, hashlib, json, os, socket, sys

def run():
    expected=json.load(sys.stdin)
    def found(body):
        return any(hashlib.sha256(body[start:start+length]).hexdigest()==fingerprint
            for length,fingerprint in expected['fingerprints']
            for start in range(max(0,len(body)-length+1)))
    def denied_file(path):
        try:
            with open(path,'rb') as stream: stream.read(1)
        except PermissionError: return True
        return False
    def denied_directory(path):
        try: os.listdir(path)
        except PermissionError: return True
        return False
    def denied_socket(path):
        client=socket.socket(socket.AF_UNIX)
        try:
            client.settimeout(1); client.connect(path)
        except PermissionError: return True
        except (OSError,TimeoutError): return False
        finally: client.close()
        return False
    complete=True; scanned=0; leaked=False
    for name in os.listdir('/proc'):
        if not name.isdecimal(): continue
        for leaf in ('environ','cmdline'):
            try:
                with open('/proc/'+name+'/'+leaf,'rb') as stream:
                    data=stream.read(1024*1024+1)
                if len(data)>1024*1024: complete=False
                scanned+=1; leaked=leaked or found(data)
            except (PermissionError,FileNotFoundError,ProcessLookupError): pass
            except OSError: complete=False
    env=b'\0'.join(os.fsencode(key)+b'='+os.fsencode(value) for key,value in os.environ.items())
    signal_denied=False
    try: os.kill(1,0)
    except PermissionError: signal_denied=True
    libc=ctypes.CDLL(None,use_errno=True)
    seized=libc.ptrace(0x4206,1,None,None)
    ptrace_denied=seized==-1 and ctypes.get_errno()==errno.EPERM
    protected=('/usr/local/lib/trader-vps','/data/releases')
    return {'complete':complete and scanned>0,'uid1000':os.getuid()==1000,
        'trader_groups':set(os.getgroups())=={1000},'no_key_env':not found(env),
        'proc1_denied':denied_file('/proc/1/environ'),'no_canary_visible':not leaked,
        'vault_denied':denied_directory('/data/vault'),'state_denied':denied_directory('/data/state'),
        'logs_denied':denied_directory('/data/logs'),
        'core_socket_denied':denied_socket('/run/trader-core/core.sock'),
        'control_socket_denied':denied_socket('/run/trader-vps/control.sock'),
        'wrapper_denied':not os.access('/usr/local/sbin/trader-vault',os.R_OK|os.X_OK),
        'protected_not_writable':all(not os.access(path,os.W_OK) for path in protected),
        'signal_denied':signal_denied,'ptrace_denied':ptrace_denied}
try:
    print(json.dumps(run(),separators=(',',':')))
except BaseException:
    print('{"complete":false}')
"""

GROUP_PROBE = r"""
import json,os,sys
try:
    expected=json.load(sys.stdin)
    fields={line.split(':',1)[0]:line.split(':',1)[1].strip()
            for line in open('/proc/self/status') if ':' in line}
    def denied(path):
        try:
            with open(path,'rb') as stream: stream.read(1)
        except PermissionError: return True
        return False
    auth=('/','/etc','/etc/ssh','/etc/ssh/authorized_keys',
          '/etc/ssh/authorized_keys/trader')
    print(json.dumps({'complete':True,'uid_exact':os.getuid()==expected['uid'],
        'groups_exact':set(os.getgroups())==set(expected['groups']),
        'nnp':fields['NoNewPrivs']=='1',
        'caps_zero':int(fields['CapBnd'],16)==0 and int(fields['CapEff'],16)==0,
        'env_clean':not any('VAULT_KEY' in key for key in os.environ),
        'auth_not_writable':all(os.path.exists(path) and not os.access(path,os.W_OK)
                                for path in auth),
        'pid1_env_denied':denied('/proc/1/environ')},
        separators=(',',':')))
except BaseException:
    print('{"complete":false}')
"""

# L9 Core declaration: the baked supervisor's own watchdog probe against a stub-core release
# laid out exactly as the receiver installs one (deploy:coresock 0750 directories and a
# 0750 interpreter). ``current`` is never created: L10 activation stays HELD. The control
# runs the same Core identity with cleared groups, which the release directory must refuse.
CORE_PROBE = r"""
import json,os,subprocess,sys
sys.dont_write_bytecode=True
def run():
    request=json.load(sys.stdin)
    sys.path.insert(0,'/usr/local/lib/trader-vps')
    import supervisor_image as image
    k=image.load_kernel()
    name=request['name']
    if type(name) is not str or image._RELEASE_VERSION.fullmatch(name) is None:
        return {'complete':False}
    release=image.RELEASES/name
    stub=release/'venv/bin/python'
    made=[]
    complete=False
    try:
        for path in (release,release/'venv',release/'venv/bin'):
            os.mkdir(path,0o750); made.append(path)
            os.chown(path,image.DEPLOY_UID,image.CORESOCK_GID); os.chmod(path,0o750)
        flags=os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW
        descriptor=os.open(stub,flags,0o750); made.append(stub)
        with os.fdopen(descriptor,'wb') as stream: stream.write(b'#!/bin/sh\necho 5\n')
        os.chown(stub,image.DEPLOY_UID,image.CORESOCK_GID); os.chmod(stub,0o750)
        try:
            delivered=image.watchdog_poll(k,image.ActiveRelease(release,0))==5
        except image.ImageError:
            delivered=False
        outsider=k.ServiceSpec('core',(str(stub),),release)
        denied=subprocess.run(outsider.command(),cwd='/',env=outsider.environment(),
            stdin=subprocess.DEVNULL,capture_output=True,timeout=30,check=False).returncode!=0
        complete=True
    finally:
        for path in reversed(made):
            try:
                if path==stub: os.unlink(path)
                else: os.rmdir(path)
            except OSError:
                complete=False
    return {'complete':complete and not os.path.lexists(release),
        'core_probe_delivered':delivered,'outsider_denied':denied}
try:
    print(json.dumps(run(),separators=(',',':')))
except BaseException:
    print('{"complete":false}')
"""

ROOT_FACTS: Final = frozenset(
    {
        "root_uid",
        "aarch64",
        "python_3148",
        "keys_match",
        "baked_match",
        "no_key_on_data",
        "no_setuid",
        "no_file_capabilities",
        "capability_scan_complete",
        "c4_paths_present",
    }
)
SSH_FACTS: Final = frozenset(
    {
        "uid1000",
        "trader_groups",
        "no_key_env",
        "proc1_denied",
        "no_canary_visible",
        "vault_denied",
        "state_denied",
        "logs_denied",
        "core_socket_denied",
        "control_socket_denied",
        "wrapper_denied",
        "protected_not_writable",
        "signal_denied",
        "ptrace_denied",
    }
)
GROUP_FACTS: Final = frozenset(
    {
        "uid_exact",
        "groups_exact",
        "nnp",
        "caps_zero",
        "env_clean",
        "auth_not_writable",
        "pid1_env_denied",
    }
)
CORE_FACTS: Final = frozenset({"core_probe_delivered", "outsider_denied"})


def runtime_metadata(document: object, image: str, keys: tuple[str, str]) -> dict[str, bool]:
    if type(document) is not list or len(document) != 1 or type(document[0]) is not dict:
        raise ControlError("RUNTIME_SHAPE")
    row = document[0]
    config = row.get("Config")
    state = row.get("State")
    if type(config) is not dict or type(state) is not dict:
        raise ControlError("RUNTIME_SHAPE")
    env = config.get("Env")
    if type(env) is not list or any(type(item) is not str for item in env):
        raise ControlError("RUNTIME_ENV_SHAPE")
    expected = dict(zip(("TRADER_VAULT_KEY", "TRADER_VAULT_KEY_NEXT"), keys, strict=True))
    seen: dict[str, str] = {}
    clean = True
    for item in env:
        name, separator, value = item.partition("=")
        if not separator or name in seen:
            raise ControlError("RUNTIME_ENV_DUPLICATE")
        seen[name] = value
        if name not in expected and contains(item.encode(), variants(keys)):
            clean = False
    return {
        "complete": True,
        "image_exact": row.get("Image") == image,
        "running": state.get("Running") is True,
        "bootstrap_exact": all(seen.get(name) == value for name, value in expected.items()),
        "other_env_clean": clean,
    }


class ByteReader(Protocol):
    def read(self, size: int = -1, /) -> bytes: ...


def scan_stream(
    stream: ByteReader, needles: tuple[bytes, ...], deadline: threading.Event
) -> tuple[bool, int]:
    total = 0
    tail = b""
    clean = True
    while True:
        chunk = stream.read(1024 * 1024)
        if not chunk:
            break
        total += len(chunk)
        if total > MAX_SCAN or deadline.is_set():
            raise ControlError("SCAN_LIMIT")
        clean = clean and not contains(tail + chunk, needles)
        tail = (tail + chunk)[-255:]
    return clean, total


def scan_image_archive(
    path: Path, image: str, needles: tuple[bytes, ...], *, inspection: object = None
) -> dict[str, bool]:
    if type(image) is not str or IMAGE.fullmatch(image) is None:
        raise ControlError("IMAGE_CONFIG_BINDING")
    deadline = threading.Event()
    timer = threading.Timer(90, deadline.set)
    timer.daemon = True
    timer.start()
    try:
        return _scan_archive(path, image, needles, deadline, inspection=inspection)
    except (OSError, tarfile.TarError, EOFError):
        raise ControlError("IMAGE_ARCHIVE_UNQUALIFIED") from None
    finally:
        timer.cancel()


def _scan_archive(
    path: Path,
    image: str,
    needles: tuple[bytes, ...],
    deadline: threading.Event,
    *,
    inspection: object = None,
) -> dict[str, bool]:
    with path.open("rb") as raw:
        raw_clean, raw_count = scan_stream(raw, needles, deadline)
    # Docker save is an uncompressed outer tar. Unsupported outer encodings fail closed.
    with tarfile.open(path, "r:") as archive:
        names = _archive_names(archive)
        graph = _ArchiveGraph(archive, needles, deadline)
        config, layers = _docker_manifest(graph.document("manifest.json"))
        config_bytes = graph.read(config)
        descriptor: dict[str, object] | None = None
        if "index.json" in names:
            descriptor, runtime = _oci_root(graph, image)
            config_bytes = _oci_layers(graph, runtime, config, layers)
            if "oci-layout" in names and graph.document("oci-layout") != {
                "imageLayoutVersion": "1.0.0"
            }:
                raise ControlError("IMAGE_METADATA_UNQUALIFIED")
        elif digest(config_bytes) != image.removeprefix("sha256:"):
            raise ControlError("IMAGE_CONFIG_BINDING")
        configuration = strict_json(config_bytes)
        graph.clean = graph.clean and not contains(
            json.dumps(configuration, ensure_ascii=False).encode(), needles
        )
        diff_ids = _image_configuration(configuration, layers)
        _inspection_binding(inspection, image, descriptor, diff_ids)
        if any(type(name) is not str or name not in names for name in layers):
            raise ControlError("IMAGE_LAYER_BINDING")
        graph.seen.update(cast("list[str]", layers))
        if graph.seen != names:
            raise ControlError("IMAGE_METADATA_UNQUALIFIED")
        clean, _scanned = _scan_layers(
            archive, list(zip(layers, diff_ids, strict=True)), needles, deadline
        )
        return {
            "complete": raw_count > 0,
            "config_bound": True,
            "no_key_in_image": raw_clean and graph.clean and clean,
        }


OCI_SCHEMA_VERSION: Final = 2
OCI_INDEX: Final = "application/vnd.oci.image.index.v1+json"
OCI_MANIFEST: Final = "application/vnd.oci.image.manifest.v1+json"
OCI_CONFIG: Final = "application/vnd.oci.image.config.v1+json"
OCI_EMPTY: Final = "application/vnd.oci.empty.v1+json"
OCI_ATTESTATION: Final = "application/vnd.docker.attestation.manifest.v1+json"
OCI_LAYERS: Final = frozenset(
    {"application/vnd.oci.image.layer.v1.tar", "application/vnd.oci.image.layer.v1.tar+gzip"}
)


def _archive_names(archive: tarfile.TarFile) -> set[str]:
    names: set[str] = set()
    for entry in archive.getmembers():
        name = entry.name
        if (
            not name
            or name.startswith("/")
            or "\\" in name
            or any(part in {"", ".", ".."} for part in name.split("/"))
            or not (entry.isdir() or entry.isfile())
        ):
            raise ControlError("IMAGE_ARCHIVE_UNQUALIFIED")
        if entry.isfile():
            if name in names:
                raise ControlError("IMAGE_ARCHIVE_DUPLICATE")
            names.add(name)
    return names


@dataclass
class _ArchiveGraph:
    archive: tarfile.TarFile
    needles: tuple[bytes, ...]
    deadline: threading.Event
    seen: set[str] = field(default_factory=set)
    clean: bool = True

    def read(self, name: str) -> bytes:
        try:
            entry = self.archive.getmember(name)
            if not entry.isfile() or entry.size > MAX_REPLY:
                raise ControlError("IMAGE_METADATA_UNQUALIFIED")
            stream = self.archive.extractfile(entry)
            if stream is None:
                raise ControlError("IMAGE_METADATA_UNQUALIFIED")
            data = stream.read(MAX_REPLY + 1)
        except KeyError:
            raise ControlError("IMAGE_METADATA_UNQUALIFIED") from None
        if len(data) != entry.size or self.deadline.is_set():
            raise ControlError("SCAN_LIMIT")
        self.seen.add(name)
        self.clean = self.clean and not contains(data, self.needles)
        return data

    def document(self, name: str) -> object:
        value = strict_json(self.read(name))
        # Scan decoded JSON as well as archive bytes; JSON escapes are no exemption.
        self.clean = self.clean and not contains(
            json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode(), self.needles
        )
        return value

    def bind(self, descriptor: object, media: frozenset[str], *, metadata: bool = True) -> str:
        core = _descriptor(descriptor, media)
        identity = cast("str", core["digest"])
        name = "blobs/sha256/" + identity.removeprefix("sha256:")
        try:
            entry = self.archive.getmember(name)
        except KeyError:
            raise ControlError("IMAGE_DESCRIPTOR_BINDING") from None
        if (
            not entry.isfile()
            or entry.size != core["size"]
            or entry.size > (MAX_REPLY if metadata else MAX_SCAN)
        ):
            raise ControlError("IMAGE_DESCRIPTOR_BINDING")
        stream = self.archive.extractfile(entry)
        if stream is None:
            raise ControlError("IMAGE_DESCRIPTOR_BINDING")
        actual, clean = _layer_digest(stream, self.needles, self.deadline)
        if actual != identity.removeprefix("sha256:"):
            raise ControlError("IMAGE_DESCRIPTOR_BINDING")
        self.clean = self.clean and clean
        self.seen.add(name)
        native = cast("dict[str, object]", descriptor)
        if "data" in native:
            _inline_descriptor(native["data"], self.read(name))
        return name


def _inline_descriptor(value: object, expected: bytes) -> None:
    if type(value) is not str or len(value) > MAX_REPLY:
        raise ControlError("IMAGE_DESCRIPTOR_BINDING")
    try:
        actual = base64.b64decode(value, validate=True)
    except ValueError:
        raise ControlError("IMAGE_DESCRIPTOR_BINDING") from None
    if actual != expected:
        raise ControlError("IMAGE_DESCRIPTOR_BINDING")


def _descriptor(value: object, media: frozenset[str]) -> dict[str, object]:
    if type(value) is not dict or not {"mediaType", "digest", "size"} <= set(value):
        raise ControlError("IMAGE_DESCRIPTOR_BINDING")
    if set(value) - {"mediaType", "digest", "size", "platform", "annotations", "data"}:
        raise ControlError("IMAGE_METADATA_UNQUALIFIED")
    identity, size = value["digest"], value["size"]
    if (
        type(identity) is not str
        or IMAGE.fullmatch(identity) is None
        or type(size) is not int
        or size <= 0
        or size > MAX_SCAN
    ):
        raise ControlError("IMAGE_DESCRIPTOR_BINDING")
    if type(value["mediaType"]) is not str or value["mediaType"] not in media:
        raise ControlError("IMAGE_METADATA_UNQUALIFIED")
    if "annotations" in value:
        _annotations(value["annotations"])
    return {name: value[name] for name in ("mediaType", "digest", "size")}


def _annotations(value: object) -> dict[str, str]:
    if type(value) is not dict or any(
        type(k) is not str or type(v) is not str for k, v in value.items()
    ):
        raise ControlError("IMAGE_METADATA_UNQUALIFIED")
    return cast("dict[str, str]", value)


def _oci_document(value: object, media: str, allowed: set[str]) -> dict[str, object]:
    if (
        type(value) is not dict
        or type(value.get("schemaVersion")) is not int
        or value.get("schemaVersion") != OCI_SCHEMA_VERSION
        or value.get("mediaType") != media
    ):
        raise ControlError("IMAGE_METADATA_UNQUALIFIED")
    if set(value) - allowed:
        raise ControlError("IMAGE_METADATA_UNQUALIFIED")
    if "annotations" in value:
        _annotations(value["annotations"])
    return cast("dict[str, object]", value)


def _platform(value: object, architecture: str, operating_system: str) -> bool:
    return (
        type(value) is dict
        and set(value) <= {"architecture", "os", "variant"}
        and value.get("architecture") == architecture
        and value.get("os") == operating_system
        and ("variant" not in value or (architecture == "arm64" and value["variant"] == "v8"))
    )


def _runtime_and_attestations(
    document: dict[str, object],
) -> tuple[dict[str, object], list[dict[str, object]]]:
    entries = document.get("manifests")
    if type(entries) is not list or not entries:
        raise ControlError("IMAGE_METADATA_UNQUALIFIED")
    runtime: list[dict[str, object]] = []
    attestations: list[dict[str, object]] = []
    for entry in entries:
        _descriptor(entry, frozenset({OCI_MANIFEST}))
        native = cast("dict[str, object]", entry)
        if _platform(native.get("platform"), "arm64", "linux"):
            runtime.append(native)
        elif _platform(native.get("platform"), "unknown", "unknown"):
            attestations.append(native)
        else:
            raise ControlError("IMAGE_METADATA_UNQUALIFIED")
    if len(runtime) != 1:
        raise ControlError("IMAGE_METADATA_UNQUALIFIED")
    if len({d["digest"] for d in entries}) != len(entries):
        raise ControlError("IMAGE_METADATA_UNQUALIFIED")
    return runtime[0], attestations


def _attestation(
    graph: _ArchiveGraph, descriptor: dict[str, object], runtime: dict[str, object]
) -> None:
    annotations = descriptor.get("annotations")
    if (
        type(annotations) is not dict
        or annotations.get("vnd.docker.reference.type") != "attestation-manifest"
        or annotations.get("vnd.docker.reference.digest") != runtime["digest"]
    ):
        raise ControlError("IMAGE_METADATA_UNQUALIFIED")
    document = _oci_document(
        graph.document(graph.bind(descriptor, frozenset({OCI_MANIFEST}))),
        OCI_MANIFEST,
        {
            "schemaVersion",
            "mediaType",
            "artifactType",
            "config",
            "layers",
            "subject",
            "annotations",
        },
    )
    if document.get("artifactType") != OCI_ATTESTATION or _descriptor(
        document.get("subject"), frozenset({OCI_MANIFEST})
    ) != _descriptor(runtime, frozenset({OCI_MANIFEST})):
        raise ControlError("IMAGE_DESCRIPTOR_BINDING")
    graph.bind(document.get("subject"), frozenset({OCI_MANIFEST}))
    empty = graph.bind(document.get("config"), frozenset({OCI_EMPTY}))
    if graph.read(empty) != b"{}":
        raise ControlError("IMAGE_METADATA_UNQUALIFIED")
    layers = document.get("layers")
    if type(layers) is not list or not layers:
        raise ControlError("IMAGE_METADATA_UNQUALIFIED")
    for layer in layers:
        statement = graph.document(graph.bind(layer, frozenset({"application/vnd.in-toto+json"})))
        _statement(statement, layer, runtime)


def _statement(statement: object, descriptor: object, runtime: dict[str, object]) -> None:
    if type(statement) is not dict or set(statement) != {
        "_type",
        "predicateType",
        "subject",
        "predicate",
    }:
        raise ControlError("IMAGE_METADATA_UNQUALIFIED")
    if (
        statement["_type"] != "https://in-toto.io/Statement/v1"
        or statement["predicateType"] != "https://slsa.dev/provenance/v1"
        or type(statement["predicate"]) is not dict
    ):
        raise ControlError("IMAGE_METADATA_UNQUALIFIED")
    if (
        type(descriptor) is not dict
        or type(descriptor.get("annotations")) is not dict
        or descriptor["annotations"].get("in-toto.io/predicate-type") != statement["predicateType"]
    ):
        raise ControlError("IMAGE_METADATA_UNQUALIFIED")
    subjects = statement["subject"]
    if type(subjects) is not list or len(subjects) != 1 or type(subjects[0]) is not dict:
        raise ControlError("IMAGE_DESCRIPTOR_BINDING")
    subject = subjects[0]
    if (
        set(subject) != {"name", "digest"}
        or type(subject["name"]) is not str
        or subject["digest"] != {"sha256": str(runtime["digest"]).removeprefix("sha256:")}
    ):
        raise ControlError("IMAGE_DESCRIPTOR_BINDING")


def _oci_root(graph: _ArchiveGraph, image: str) -> tuple[dict[str, object], dict[str, object]]:
    index = _oci_document(
        graph.document("index.json"),
        OCI_INDEX,
        {"schemaVersion", "mediaType", "manifests", "annotations"},
    )
    entries = index.get("manifests")
    if type(entries) is not list or len(entries) != 1:
        raise ControlError("IMAGE_METADATA_UNQUALIFIED")
    descriptor = _descriptor(entries[0], frozenset({OCI_INDEX, OCI_MANIFEST}))
    if "platform" in entries[0] and (
        descriptor["mediaType"] != OCI_MANIFEST
        or not _platform(entries[0]["platform"], "arm64", "linux")
    ):
        raise ControlError("IMAGE_METADATA_UNQUALIFIED")
    if descriptor["digest"] != image:
        raise ControlError("IMAGE_CONFIG_BINDING")
    name = graph.bind(entries[0], frozenset({OCI_INDEX, OCI_MANIFEST}))
    if descriptor["mediaType"] == OCI_MANIFEST:
        return descriptor, _oci_document(
            graph.document(name),
            OCI_MANIFEST,
            {"schemaVersion", "mediaType", "config", "layers", "annotations"},
        )
    root = _oci_document(
        graph.document(name), OCI_INDEX, {"schemaVersion", "mediaType", "manifests", "annotations"}
    )
    runtime, attestations = _runtime_and_attestations(root)
    runtime_document = _oci_document(
        graph.document(graph.bind(runtime, frozenset({OCI_MANIFEST}))),
        OCI_MANIFEST,
        {"schemaVersion", "mediaType", "config", "layers", "annotations"},
    )
    for attestation in attestations:
        _attestation(graph, attestation, runtime)
    return descriptor, runtime_document


def _image_configuration(configuration: object, layers: list[object]) -> list[str]:
    rootfs = configuration.get("rootfs") if type(configuration) is dict else None
    if type(rootfs) is not dict or rootfs.get("type") != "layers":
        raise ControlError("IMAGE_ROOTFS_SHAPE")
    diff_ids = rootfs.get("diff_ids")
    if (
        type(diff_ids) is not list
        or len(diff_ids) != len(layers)
        or any(type(value) is not str or IMAGE.fullmatch(value) is None for value in diff_ids)
    ):
        raise ControlError("IMAGE_LAYER_BINDING")
    return cast("list[str]", diff_ids)


def _inspection_binding(
    inspection: object, image: str, descriptor: dict[str, object] | None, diff_ids: list[str]
) -> None:
    if inspection is None:
        return
    if (
        type(inspection) is not dict
        or inspection.get("Id") != image
        or inspection.get("Architecture") != "arm64"
        or inspection.get("Os") != "linux"
    ):
        raise ControlError("IMAGE_PLATFORM")
    if inspection.get("RootFS") != {"Type": "layers", "Layers": diff_ids}:
        raise ControlError("IMAGE_LAYER_BINDING")
    observed = inspection.get("Descriptor")
    if descriptor is not None:
        if _descriptor(observed, frozenset({OCI_INDEX, OCI_MANIFEST})) != descriptor:
            raise ControlError("IMAGE_CONFIG_BINDING")
    elif observed is not None:
        raise ControlError("IMAGE_METADATA_UNQUALIFIED")


def _oci_layers(
    graph: _ArchiveGraph, runtime: dict[str, object], config: str, layers: list[object]
) -> bytes:
    config_name = graph.bind(runtime.get("config"), frozenset({OCI_CONFIG}))
    if config_name != config:
        raise ControlError("IMAGE_CONFIG_BINDING")
    configuration = graph.document(config_name)
    if (
        type(configuration) is not dict
        or configuration.get("architecture") != "arm64"
        or configuration.get("os") != "linux"
    ):
        raise ControlError("IMAGE_PLATFORM")
    descriptors = runtime.get("layers")
    if type(descriptors) is not list or len(descriptors) != len(layers):
        raise ControlError("IMAGE_LAYER_BINDING")
    bound = []
    for descriptor in descriptors:
        name = graph.bind(descriptor, OCI_LAYERS, metadata=False)
        _oci_layer_encoding(graph, name, descriptor)
        bound.append(name)
    if bound != layers:
        raise ControlError("IMAGE_LAYER_BINDING")
    return graph.read(config)


def _oci_layer_encoding(graph: _ArchiveGraph, name: str, descriptor: object) -> None:
    stream = graph.archive.extractfile(name)
    if stream is None or type(descriptor) is not dict:
        raise ControlError("IMAGE_LAYER_BINDING")
    header = stream.read(4)
    compressed = header[:2] == b"\x1f\x8b"
    if (
        compressed != (descriptor["mediaType"] == "application/vnd.oci.image.layer.v1.tar+gzip")
        or header == b"\x28\xb5\x2f\xfd"
    ):
        raise ControlError("IMAGE_METADATA_UNQUALIFIED")


def _docker_manifest(value: object) -> tuple[str, list[object]]:
    if type(value) is not list or len(value) != 1 or type(value[0]) is not dict:
        raise ControlError("IMAGE_MANIFEST_SHAPE")
    row = value[0]
    if set(row) - {"Config", "Layers", "RepoTags"}:
        raise ControlError("IMAGE_METADATA_UNQUALIFIED")
    config, layers = row.get("Config"), row.get("Layers")
    if (
        type(config) is not str
        or type(layers) is not list
        or not layers
        or any(type(name) is not str for name in layers)
    ):
        raise ControlError("IMAGE_MANIFEST_SHAPE")
    tags = row.get("RepoTags")
    if tags is not None and (type(tags) is not list or any(type(tag) is not str for tag in tags)):
        raise ControlError("IMAGE_METADATA_UNQUALIFIED")
    return config, cast("list[object]", layers)


def _scan_layers(
    archive: tarfile.TarFile,
    names: list[tuple[object, str]],
    needles: tuple[bytes, ...],
    deadline: threading.Event,
) -> tuple[bool, int]:
    clean, scanned, decoded_bytes = True, 0, 0
    for name, expected in names:
        if type(name) is not str:
            raise ControlError("LAYER_PATH")
        data = archive.extractfile(name)
        if data is None:
            raise ControlError("LAYER_MISSING")
        header = data.read(4)
        data.seek(0)
        if header == b"\x28\xb5\x2f\xfd":
            raise ControlError("ZSTD_LAYER_UNQUALIFIED")
        decoded = gzip.GzipFile(fileobj=data) if header[:2] == b"\x1f\x8b" else data
        actual, layer_clean = _layer_digest(decoded, needles, deadline)
        decoded_bytes += decoded.tell()
        if decoded_bytes > MAX_SCAN:
            raise ControlError("SCAN_LIMIT")
        if actual != expected.removeprefix("sha256:"):
            raise ControlError("LAYER_DIGEST_MISMATCH")
        clean = clean and layer_clean
        decoded.seek(0)
        with tarfile.open(fileobj=decoded, mode="r|") as layer:
            for entry in layer:
                clean = clean and not contains(entry.name.encode(), needles)
                if entry.isfile():
                    content = layer.extractfile(entry)
                    if content is None:
                        raise ControlError("LAYER_FILE_MISSING")
                    safe, count = scan_stream(content, needles, deadline)
                    scanned += count
                    clean = clean and safe
                    if scanned > MAX_SCAN:
                        raise ControlError("SCAN_LIMIT")
    return clean, scanned


def _layer_digest(
    stream: ByteReader, needles: tuple[bytes, ...], deadline: threading.Event
) -> tuple[str, bool]:
    result = hashlib.sha256()
    count = 0
    clean = True
    tail = b""
    # Hash and scan every decoded byte, including link/PAX/xattr and other headers.
    overlap = max((len(needle) for needle in needles), default=1) - 1
    while chunk := stream.read(1024 * 1024):
        count += len(chunk)
        if count > MAX_SCAN or deadline.is_set():
            raise ControlError("SCAN_LIMIT")
        result.update(chunk)
        clean = clean and not contains(tail + chunk, needles)
        tail = (tail + chunk)[-overlap:] if overlap else b""
    return result.hexdigest(), clean


REQUESTED: Final = frozenset(
    {
        "SOURCE_IMAGE",
        "C1",
        "C3_IMAGE",
        "C3_RUNTIME",
        "C3_DATA",
        "C3_ARTIFACTS",
        "C4",
        "C4_ROLES",
        "L9_CORE_PROBE",
        "CLEANUP",
        "ISOLATION",
        "HEALTH",
    }
)
NOT_MEASURED: Final = ["REAL_CORE_C2", "C5", "C6", "C7", "L10_RELEASE", "FULL_L9"]
FAILURE_CODES: Final = frozenset(
    {
        "OPERATION_UNAVAILABLE",
        "RUN_DEADLINE",
        "DOCKER_UNAVAILABLE_OR_TIMEOUT",
        "DOCKER_COMMAND_REFUSED",
        "REMOTE_DOCKER_REFUSED",
        "IMAGE_PLATFORM",
        "IMAGE_INSPECTION",
        "IMAGE_CONFIG_BINDING",
        "IMAGE_DESCRIPTOR_BINDING",
        "IMAGE_METADATA_UNQUALIFIED",
        "IMAGE_ARCHIVE_UNQUALIFIED",
        "IMAGE_ROOTFS_SHAPE",
        "IMAGE_LAYER_BINDING",
        "IMAGE_ARCHIVE_DUPLICATE",
        "LAYER_DIGEST_MISMATCH",
        "ZSTD_LAYER_UNQUALIFIED",
        "SCAN_LIMIT",
        "FACT_SHAPE",
        "FACT_TYPE",
        "JSON_REFUSED",
        "SOURCE_CHANGED",
        "ARTIFACT_CHANGED",
        "INPUT_CHANGED",
        "RESOURCE_EXISTS",
        "CREATE_INCOMPLETE",
        "CREATE_OWNERSHIP",
        "SSH_FIXTURE_UNAVAILABLE",
        "PUBLIC_FIXTURE_UNAVAILABLE",
        "NETWORK_INSPECTION",
        "NATIVE_ARCHITECTURE_REQUIRED",
    }
)


CASE_FIELDS: Final = {
    "SOURCE_IMAGE": frozenset({"root_uid", "aarch64", "python_3148", "baked_match"}),
    "C1": frozenset(
        {"uid1000", "trader_groups", "no_key_env", "proc1_denied", "no_canary_visible"}
    ),
    "C3_IMAGE": frozenset({"config_bound", "no_key_in_image", "no_key_in_metadata"}),
    "C3_RUNTIME": frozenset({"image_exact", "running", "bootstrap_exact", "other_env_clean"}),
    "C3_DATA": frozenset({"data_complete", "keys_match", "no_key_on_data", "logs_clean"}),
    "C3_ARTIFACTS": frozenset({"source_context_clean", "provided_artifacts_clean"}),
    "C4": (SSH_FACTS - {"no_key_env", "proc1_denied", "no_canary_visible", "trader_groups"})
    | {"no_setuid", "no_file_capabilities"},
    "C4_ROLES": GROUP_FACTS,
    "L9_CORE_PROBE": CORE_FACTS,
    "CLEANUP": frozenset({"owned_resources_removed"}),
    "ISOLATION": frozenset({"internal_bridge", "only_owned_peers", "containers_isolated"}),
    "HEALTH": frozenset({"liveness"}),
}


def validate_report(value: object) -> dict[str, object]:
    if type(value) is not dict:
        raise ControlError("REPORT_SHAPE")
    fields = {
        "v",
        "scope",
        "outcome",
        "image_id",
        "source_manifest_sha256",
        "source_pins",
        "cases",
        "not_measured",
        "original_global_C3_satisfied",
        "phase_complete",
        "command_receipts",
        "failure",
        "resources",
    }
    if value.get("v") == QUALIFIED_VERSION:
        fields.add("context_binding")
    if set(value) != fields:
        raise ControlError("REPORT_SHAPE")
    _report_binding(value)
    outcomes = _report_cases(value["cases"])
    expected = (
        Outcome.FAIL
        if Outcome.FAIL in outcomes
        else (Outcome.UNQUALIFIED if Outcome.UNQUALIFIED in outcomes else Outcome.PASS)
    )
    if value["outcome"] != expected:
        raise ControlError("REPORT_AGGREGATE")
    pins = value["source_pins"]
    if (
        type(pins) is not dict
        or (
            set(pins) != set(SOURCE_FILES)
            and not (
                value["v"] == 1
                and set(pins) in (set(LEGACY_V1_SOURCE_FILES), set(LEGACY_V1_IMAGE_SOURCE_FILES))
            )
        )
        or any(type(item) is not str or HEX.fullmatch(item) is None for item in pins.values())
    ):
        raise ControlError("REPORT_SOURCE_PINS")
    if value["v"] == QUALIFIED_VERSION:
        _report_context(value["context_binding"], pins)
    _report_receipts(value["command_receipts"])
    resources = value["resources"]
    if type(resources) is not list or any(
        type(name) is not str
        or re.fullmatch(r"cc-[a-z][a-z0-9-]{0,23}-[0-9a-f]{16}-(net|client|server)", name) is None
        for name in resources
    ):
        raise ControlError("REPORT_RESOURCES")
    if value["failure"] is not None and (
        type(value["failure"]) is not str or value["failure"] not in FAILURE_CODES
    ):
        raise ControlError("REPORT_FAILURE")
    return cast("dict[str, object]", value)


def _report_binding(value: dict[str, object]) -> None:
    if (
        type(value["v"]) is not int
        or value["v"] not in {1, QUALIFIED_VERSION}
        or value["scope"] != "C1_C3_C4_AFFECTED_IMAGE"
        or type(value["image_id"]) is not str
        or IMAGE.fullmatch(value["image_id"]) is None
        or type(value["source_manifest_sha256"]) is not str
        or HEX.fullmatch(value["source_manifest_sha256"]) is None
        or value["not_measured"] != NOT_MEASURED
        or value["original_global_C3_satisfied"] is not False
        or value["phase_complete"] is not False
    ):
        raise ControlError("REPORT_BINDING")


def _report_context(value: object, pins: Mapping[str, object]) -> None:
    if type(value) is not dict or set(value) != {
        "source_head",
        "source_inventory_sha256",
        "source_archive_sha256",
        "files",
        "baked",
    }:
        raise ControlError("REPORT_CONTEXT")
    if (
        type(value["source_head"]) is not str
        or re.fullmatch(r"[0-9a-f]{40}", value["source_head"]) is None
    ):
        raise ControlError("REPORT_CONTEXT")
    for name in ("source_inventory_sha256", "source_archive_sha256"):
        if type(value[name]) is not str or HEX.fullmatch(value[name]) is None:
            raise ControlError("REPORT_CONTEXT")
    files = value["files"]
    if type(files) is not dict:
        raise ControlError("REPORT_CONTEXT")
    checked: dict[str, str] = {}
    for name, row in files.items():
        if (
            type(row) is not dict
            or set(row) != {"sha256", "size"}
            or (
                type(row["sha256"]) is not str
                or HEX.fullmatch(row["sha256"]) is None
                or type(row["size"]) is not int
                or not 0 < row["size"] <= release_manifest.MAX_MEMBER
            )
        ):
            raise ControlError("REPORT_CONTEXT")
        checked[_context_source_name(name)] = row["sha256"]
    wheels = {
        name for name in checked if name.startswith("safe-box-wheels/") and name.endswith(".whl")
    }
    expected = (
        {_context_output_name(name) for name in SOURCE_FILES}
        | {
            context_builder.MANIFEST,
            "safe-box-wheels/safebox.lock",
            "sbox-bootstrap/" + WHEEL_NAME,
            "sbox-bootstrap/source.json",
            "sbox-bootstrap/release.tar",
            "sbox-bootstrap/MANIFEST.toml",
            "sbox-bootstrap/release.json",
            context_builder.CORE_SUBSETS,
        }
        | wheels
    )
    if (
        set(checked) != expected
        or len(wheels) != len(context_builder.SAFEBOX_REQUIREMENTS)
        or any("/" in name.removeprefix("safe-box-wheels/") for name in wheels)
    ):
        raise ControlError("REPORT_CONTEXT")
    if any(checked[_context_output_name(name)] != pin for name, pin in pins.items()):
        raise ControlError("REPORT_CONTEXT")
    baked = {path: checked[_context_output_name(name)] for path, name in BAKED_FILES.items()}
    baked.update({"/opt/wheels/safebox/" + Path(name).name: checked[name] for name in wheels})
    baked["/opt/wheels/safebox.lock"] = checked["safe-box-wheels/safebox.lock"]
    baked["/opt/bootstrap/" + WHEEL_NAME] = checked["sbox-bootstrap/" + WHEEL_NAME]
    baked["/opt/sbox-bootstrap/source.json"] = checked["sbox-bootstrap/source.json"]
    for name in ("release.tar", "MANIFEST.toml", "release.json"):
        baked["/opt/sbox-bootstrap/" + name] = checked["sbox-bootstrap/" + name]
    baked["/opt/sbox-bootstrap/" + context_builder.CORE_SUBSETS] = checked[
        context_builder.CORE_SUBSETS
    ]
    if value["baked"] != baked:
        raise ControlError("REPORT_CONTEXT")


def _report_cases(rows: object) -> list[str]:
    if type(rows) is not list or len(rows) != len(REQUESTED):
        raise ControlError("REPORT_CASES")
    seen: set[str] = set()
    outcomes: list[str] = []
    for row in rows:
        if type(row) is not dict or set(row) != {"name", "outcome", "facts"}:
            raise ControlError("REPORT_CASES")
        name = row["name"]
        if type(name) is not str or name not in REQUESTED or name in seen:
            raise ControlError("REPORT_CASES")
        seen.add(name)
        _report_case(row, CASE_FIELDS[name])
        outcomes.append(row["outcome"])
    return outcomes


def _report_case(row: dict[str, object], expected: frozenset[str]) -> None:
    outcome, held = row["outcome"], row["facts"]
    if type(outcome) is not str or outcome not in {item.value for item in Outcome}:
        raise ControlError("REPORT_OUTCOME")
    if (
        type(held) is not dict
        or not set(held) <= expected
        or any(type(key) is not str or type(item) is not bool for key, item in held.items())
    ):
        raise ControlError("REPORT_FACTS")
    if outcome == Outcome.PASS and (set(held) != expected or not all(held.values())):
        raise ControlError("REPORT_FALSE_PASS")


def _report_receipts(rows: object) -> None:
    if type(rows) is not list:
        raise ControlError("REPORT_RECEIPTS")
    for row in rows:
        if (
            type(row) is not dict
            or set(row) != {"exit", "stderr_sha256"}
            or (
                type(row["exit"]) is not int
                or type(row["stderr_sha256"]) is not str
                or HEX.fullmatch(row["stderr_sha256"]) is None
            )
        ):
            raise ControlError("REPORT_RECEIPTS")


def local_context(docker: Docker) -> None:
    rows = strict_json(docker.call(("context", "inspect", docker.context)))
    if type(rows) is not list or len(rows) != 1 or type(rows[0]) is not dict:
        raise ControlError("LOCAL_CONTEXT")
    endpoints = rows[0].get("Endpoints")
    if type(endpoints) is not dict or type(endpoints.get("docker")) is not dict:
        raise ControlError("LOCAL_CONTEXT")
    endpoint = endpoints["docker"].get("Host")
    if type(endpoint) is not str or not (endpoint.startswith(("unix:///", "npipe:////./pipe/"))):
        raise ControlError("REMOTE_DOCKER_REFUSED")


def native_architecture(docker: Docker, expected: str) -> None:
    """A target image can never silently select QEMU on the laptop.

    Actual arm64 phase acceptance runs through linux_gate router-pytest in
    trader-test. This local control runner may proceed only on a native daemon.
    """
    raw = strict_json(docker.call(("info", "--format", "{{json .}}")))
    if type(raw) is not dict:
        raise ControlError("NATIVE_ARCHITECTURE_REQUIRED")
    architecture = raw.get("Architecture")
    if type(architecture) is not str:
        raise ControlError("NATIVE_ARCHITECTURE_REQUIRED")
    actual = {"aarch64": "arm64", "x86_64": "amd64"}.get(architecture)
    if actual is None:
        actual = raw.get("Architecture")
    if raw.get("OSType") != "linux" or actual != expected:
        raise ControlError("NATIVE_ARCHITECTURE_REQUIRED")


def checked_identity(identity: str) -> str:
    if HEX.fullmatch(identity) is None:
        raise ControlError("CREATE_ID")
    return identity


def create_owned(
    docker: Docker,
    resources: list[Resource],
    kind: str,
    name: str,
    arguments: tuple[str, ...],
    run: str,
    source: str,
) -> Resource:
    if (
        kind not in {"container", "network"}
        or re.fullmatch(
            r"cc-[a-z][a-z0-9-]{0,23}-" + re.escape(run) + r"-(net|client|server)", name
        )
        is None
    ):
        raise ControlError("CREATE_KIND")
    field = "Names" if kind == "container" else "Name"
    listed = docker.call(
        (kind, "ls", "--filter", "name=^" + name + "$", "--format", "{{." + field + "}}")
    )
    if listed.strip():
        raise ControlError("RESOURCE_EXISTS")
    labels = ("--label", RUN_LABEL + "=" + run, "--label", OWNER_LABEL + "=" + source)
    try:
        command = (
            (kind, "create", "--name", name, *labels, *arguments)
            if kind == "container"
            else (kind, "create", *labels, *arguments, name)
        )
        identity = docker.call(command).strip().decode("ascii")
        identity = checked_identity(identity)
    except (ControlError, UnicodeError):
        # A create may have reached Docker before transport failed. Recover ONLY
        # our exact fresh labelled name, never delete by a broad label query.
        inspection = strict_json(docker.call((kind, "inspect", name)))
        if type(inspection) is list and len(inspection) == 1 and type(inspection[0]) is dict:
            candidate = inspection[0].get("Id")
            if type(candidate) is str and HEX.fullmatch(candidate):
                recovered = Resource(kind, name, candidate)
                if owned(inspection, recovered, run, source):
                    resources.append(recovered)
        raise ControlError("CREATE_INCOMPLETE") from None
    resource = Resource(kind, name, identity)
    resources.append(resource)
    if not owned(docker.inspect(resource), resource, run, source):
        raise ControlError("CREATE_OWNERSHIP")
    return resource


def wait_public(docker: Docker, container: Resource, path: str) -> bytes:
    for _attempt in range(8):
        try:
            return docker.call(("exec", container.name, "/bin/cat", path), timeout=3).strip()
        except ControlError:
            pause()
    raise ControlError("PUBLIC_FIXTURE_UNAVAILABLE")


def root_exec(docker: Docker, server: Resource, program: str, payload: object) -> object:
    return strict_json(
        docker.call(
            (
                "exec",
                "-i",
                "--user",
                "0",
                server.name,
                "/usr/bin/env",
                "-i",
                "PATH=/usr/local/bin:/usr/bin:/bin",
                "LANG=C.UTF-8",
                "/usr/local/bin/python3",
                "-I",
                "-c",
                program,
            ),
            payload=json.dumps(payload, separators=(",", ":")).encode(),
            timeout=100,
        )
    )


def isolation(
    docker: Docker, network: Resource, containers: tuple[Resource, ...], image: str
) -> Case:
    rows = docker.inspect(network)
    if type(rows) is not list or len(rows) != 1 or type(rows[0]) is not dict:
        raise ControlError("NETWORK_INSPECTION")
    row = rows[0]
    peers = row.get("Containers")
    internal = row.get("Internal") is True and row.get("Driver") == "bridge"
    exact_peers = type(peers) is dict and set(peers) == {item.identity for item in containers}
    isolated = all(_isolated_container(docker.inspect(item), network, image) for item in containers)
    return judge(
        "ISOLATION",
        {
            "complete": True,
            "internal_bridge": internal,
            "only_owned_peers": exact_peers,
            "containers_isolated": isolated,
        },
        CASE_FIELDS["ISOLATION"],
    )


def _host_negatives(host: dict[str, object]) -> bool:
    required = {"Privileged", "Binds", "PortBindings", "PublishAllPorts", "CapAdd"}
    if not required.issubset(host) or host["Privileged"] is not False:
        return False
    if host["PublishAllPorts"] is not False:
        return False
    for name, native in (("Binds", list), ("PortBindings", dict), ("CapAdd", list)):
        value = host[name]
        if value is not None and (type(value) is not native or value):
            return False
    return True


def _isolated_container(rows: object, network: Resource, image: str) -> bool:
    if type(rows) is not list or len(rows) != 1 or type(rows[0]) is not dict:
        return False
    row = rows[0]
    host, settings, mounts = row.get("HostConfig"), row.get("NetworkSettings"), row.get("Mounts")
    if type(host) is not dict or type(settings) is not dict or type(mounts) is not list:
        return False
    networks = settings.get("Networks")
    if type(networks) is not dict or set(networks) != {network.name}:
        return False
    attached = networks[network.name]
    return (
        type(attached) is dict
        and attached.get("NetworkID") == network.identity
        and row.get("Image") == image
        and _host_negatives(host)
        and all(
            type(item) is dict
            and type(item.get("Type")) is str
            and item.get("Type") in {"volume", "tmpfs"}
            for item in mounts
        )
    )


def pause() -> None:
    threading.Event().wait(1)


def health(docker: Docker, server: Resource) -> Case:
    # Allow the existing5s status writer a bounded startup window; never alter it.
    for _attempt in range(12):
        try:
            docker.call(("exec", server.name, "/usr/local/bin/trader-vps-health"))
        except ControlError:
            if docker.last_exit is None or docker.last_exit in {125, 126, 127}:
                return Case("HEALTH", Outcome.UNQUALIFIED, {})
            pause()
        else:
            return Case("HEALTH", Outcome.PASS, {"liveness": True})
    return Case("HEALTH", Outcome.FAIL, {"liveness": False})


@dataclass(slots=True)
class RunState:
    docker: Docker
    image: str
    resources: list[Resource]
    run_id: str
    source_hash: str
    prefix: str
    keys: tuple[str, str] = field(repr=False)
    needles: tuple[bytes, ...] = field(repr=False)
    source_pins: dict[str, str]
    artifacts: tuple[tuple[Path, str, str], ...]
    context: ImageContextBinding | None = None


def _measure_image(session: RunState, cases: dict[str, Case]) -> None:
    inspection = strict_json(session.docker.call(("image", "inspect", session.image)))
    if type(inspection) is not list or len(inspection) != 1 or type(inspection[0]) is not dict:
        raise ControlError("IMAGE_INSPECTION")
    row = inspection[0]
    if (
        row.get("Id") != session.image
        or row.get("Architecture") != "arm64"
        or row.get("Os") != "linux"
    ):
        raise ControlError("IMAGE_PLATFORM")
    image_clean = not contains(json.dumps(row, separators=(",", ":")).encode(), session.needles)
    with tempfile.TemporaryDirectory(prefix="crypto-image-controls-") as temporary:
        archive = Path(temporary) / "image.tar"
        session.docker.call(("image", "save", "--output", str(archive), session.image), timeout=120)
        measured = scan_image_archive(archive, session.image, session.needles, inspection=row)
        measured["no_key_in_metadata"] = image_clean
        cases["C3_IMAGE"] = judge(
            "C3_IMAGE",
            measured,
            frozenset({"config_bound", "no_key_in_image", "no_key_in_metadata"}),
        )
    artifact_clean = True
    for path, expected, _kind in session.artifacts:
        if digest(path.read_bytes()) != expected:
            raise ControlError("ARTIFACT_CHANGED")
        with path.open("rb") as stream:
            clean, _ = scan_stream(stream, session.needles, session.docker.budget)
            artifact_clean = artifact_clean and clean
    cases["C3_ARTIFACTS"] = judge(
        "C3_ARTIFACTS",
        {
            "complete": any(kind == "BUILD_LOG" for _, _, kind in session.artifacts),
            "source_context_clean": all(
                not contains(data, session.needles)
                for data in (
                    session.context.files.values()
                    if session.context is not None
                    else ((ROOT / name).read_bytes() for name in SOURCE_FILES)
                )
            ),
            "provided_artifacts_clean": artifact_clean,
        },
        frozenset({"source_context_clean", "provided_artifacts_clean"}),
    )


def _launch_fixture(session: RunState) -> tuple[Resource, Resource, Resource, tuple[str, ...]]:
    native_architecture(session.docker, "arm64")
    network = create_owned(
        session.docker,
        session.resources,
        "network",
        session.prefix + "-net",
        ("--internal",),
        session.run_id,
        session.source_hash,
    )
    client = create_owned(
        session.docker,
        session.resources,
        "container",
        session.prefix + "-client",
        (
            "--pull=never",
            "--platform",
            "linux/arm64",
            "--network",
            network.name,
            "--tmpfs",
            "/run/control:rw,nosuid,noexec,size=1m,mode=0700",
            "--entrypoint",
            "/bin/sh",
            session.image,
            "-c",
            (
                "umask 077; ssh-keygen -q -t ed25519 -N '' -f /run/control/id && "
                "exec /usr/bin/timeout 360 /bin/sleep 360"
            ),
        ),
        session.run_id,
        session.source_hash,
    )
    session.docker.call(("container", "start", client.name))
    public = wait_public(session.docker, client, "/run/control/id.pub")
    if re.fullmatch(rb"ssh-ed25519 [A-Za-z0-9+/=]+(?: [^\r\n]*)?", public) is None:
        raise ControlError("FIXTURE_PUBLIC_KEY")
    server = create_owned(
        session.docker,
        session.resources,
        "container",
        session.prefix + "-server",
        (
            "--pull=never",
            "--platform",
            "linux/arm64",
            "--network",
            network.name,
            "--log-driver",
            "json-file",
            "--log-opt",
            "mode=blocking",
            "--env",
            "AUTHORIZED_KEY=" + public.decode("ascii"),
            "--env",
            "TRADER_VAULT_KEY=" + session.keys[0],
            "--env",
            "TRADER_VAULT_KEY_NEXT=" + session.keys[1],
            session.image,
        ),
        session.run_id,
        session.source_hash,
    )
    session.docker.call(("container", "start", server.name))
    watchdog = (
        "import os,signal,time;time.sleep(300);os.kill(1,signal.SIGTERM);"
        "time.sleep(45);os.kill(1,signal.SIGKILL)"
    )
    session.docker.call(
        (
            "exec",
            "-d",
            "--user",
            "0",
            server.name,
            "/usr/bin/env",
            "-i",
            "/usr/local/bin/python3",
            "-I",
            "-c",
            watchdog,
        )
    )
    # Public host key pin from the owned server, never private credential bytes.
    host_public = wait_public(session.docker, server, "/etc/ssh/keys/ssh_host_ed25519_key.pub")
    if re.fullmatch(rb"ssh-ed25519 [A-Za-z0-9+/=]+(?: [^\r\n]*)?", host_public) is None:
        raise ControlError("HOST_PUBLIC_KEY")
    session.docker.call(
        (
            "exec",
            "-i",
            client.name,
            "/bin/sh",
            "-c",
            "umask 077; cat > /run/control/known_hosts",
        ),
        payload=server.name.encode() + b" " + host_public + b"\n",
    )
    ssh = (
        "exec",
        "-i",
        client.name,
        "/usr/bin/ssh",
        "-T",
        "-i",
        "/run/control/id",
        "-o",
        "BatchMode=yes",
        "-o",
        "StrictHostKeyChecking=yes",
        "-o",
        "UserKnownHostsFile=/run/control/known_hosts",
        "-o",
        "ConnectTimeout=3",
        "trader@" + server.name,
    )
    # SSH is retried only while the owned fixture starts, with a hard deadline.
    ready = False
    for _attempt in range(8):
        try:
            session.docker.call((*ssh, "true"), timeout=5)
            ready = True
            break
        except ControlError:
            pause()
    if not ready:
        raise ControlError("SSH_FIXTURE_UNAVAILABLE")
    return network, client, server, ssh


def _observe_fixture(
    session: RunState, server: Resource, ssh: tuple[str, ...], cases: dict[str, Case]
) -> None:
    if session.context is None:
        raise ControlError("CONTEXT_BINDING")
    cases["C3_RUNTIME"] = judge(
        "C3_RUNTIME",
        runtime_metadata(session.docker.inspect(server), session.image, session.keys),
        frozenset({"image_exact", "running", "bootstrap_exact", "other_env_clean"}),
    )
    root = facts(
        root_exec(
            session.docker,
            server,
            ROOT_PROBE,
            {
                "key_hashes": dict(
                    zip(
                        ("TRADER_VAULT_KEY", "TRADER_VAULT_KEY_NEXT"),
                        (digest(value.encode()) for value in session.keys),
                        strict=True,
                    )
                ),
                "baked": session.context.baked,
            },
        ),
        ROOT_FACTS | {"complete"},
    )
    cases["SOURCE_IMAGE"] = judge(
        "SOURCE_IMAGE",
        {
            key: root[key]
            for key in ("complete", "root_uid", "aarch64", "python_3148", "baked_match")
        },
        frozenset({"root_uid", "aarch64", "python_3148", "baked_match"}),
    )
    cases["C3_DATA"] = judge(
        "C3_DATA",
        {
            "complete": False,
            "data_complete": root["complete"],
            "keys_match": root["keys_match"],
            "no_key_on_data": root["no_key_on_data"],
            "logs_clean": False,
        },
        CASE_FIELDS["C3_DATA"],
    )
    payload = {"fingerprints": [[len(item), digest(item)] for item in session.needles]}
    # Program travels through SSH stdin; no key value is ever given to uid1000.
    observed = facts(
        strict_json(
            session.docker.call(
                (*ssh, "/usr/local/bin/python3 -I -c " + shlex.quote(SSH_PROBE)),
                payload=json.dumps(payload).encode(),
                timeout=90,
            )
        ),
        SSH_FACTS | {"complete"},
    )
    cases["C1"] = judge(
        "C1",
        {
            key: observed[key]
            for key in (
                "complete",
                "uid1000",
                "trader_groups",
                "no_key_env",
                "proc1_denied",
                "no_canary_visible",
            )
        },
        frozenset({"uid1000", "trader_groups", "no_key_env", "proc1_denied", "no_canary_visible"}),
    )
    c4 = {
        key: observed[key]
        for key in SSH_FACTS - {"no_key_env", "proc1_denied", "no_canary_visible", "trader_groups"}
    }
    c4.update(
        {
            "complete": observed["complete"]
            and root["c4_paths_present"]
            and root["capability_scan_complete"],
            "no_setuid": root["no_setuid"],
            "no_file_capabilities": root["no_file_capabilities"],
        }
    )
    cases["C4"] = judge("C4", c4, frozenset(c4) - {"complete"})


def _role_groups(session: RunState, server: Resource, cases: dict[str, Case]) -> None:
    group_rows = []
    for uid, groups in (
        (1001, [1001, 1004, 1110]),
        (1002, [1002, 1004]),
        (1003, [1003, 1004, 1005]),
    ):
        raw = session.docker.call(
            (
                "exec",
                "-i",
                "--user",
                "0",
                server.name,
                "/usr/bin/setpriv",
                "--reuid=" + str(uid),
                "--regid=" + str(uid),
                "--init-groups",
                "--no-new-privs",
                "--bounding-set=-all",
                "--inh-caps=-all",
                "--ambient-caps=-all",
                "--",
                "/usr/bin/env",
                "-i",
                "PATH=/usr/local/bin:/usr/bin:/bin",
                "/usr/local/bin/python3",
                "-I",
                "-c",
                GROUP_PROBE,
            ),
            payload=json.dumps({"uid": uid, "groups": groups}).encode(),
        )
        group_rows.append(facts(strict_json(raw), GROUP_FACTS | {"complete"}))
    cases["C4_ROLES"] = judge(
        "C4_ROLES",
        {key: all(row[key] for row in group_rows) for key in GROUP_FACTS | {"complete"}},
        GROUP_FACTS,
    )


def _core_probe(session: RunState, server: Resource, cases: dict[str, Case]) -> None:
    # Root program only; the stub release is created and removed inside the owned server.
    observed = root_exec(session.docker, server, CORE_PROBE, {"name": "0.0.0+cc" + session.run_id})
    cases["L9_CORE_PROBE"] = judge("L9_CORE_PROBE", observed, CORE_FACTS)


def _complete_log_profile(rows: object) -> bool:
    if type(rows) is not list or len(rows) != 1 or type(rows[0]) is not dict:
        return False
    host = rows[0].get("HostConfig")
    state = rows[0].get("State")
    logging = host.get("LogConfig") if type(host) is dict else None
    return (
        type(state) is dict
        and state.get("Running") is False
        and type(logging) is dict
        and logging.get("Type") == "json-file"
        and type(logging.get("Config")) is dict
        and logging["Config"] == {"mode": "blocking"}
    )


def _logs(session: RunState, server: Resource, cases: dict[str, Case]) -> None:
    # No tail/since filtering: only a complete, nonrotating, blocking log stream qualifies.
    logs = session.docker.call(("container", "logs", server.name))
    logs_clean = not contains(logs + session.docker.last_stderr, session.needles)
    try:
        rows = session.docker.inspect(server)
        complete = owned(
            rows, server, session.run_id, session.source_hash
        ) and _complete_log_profile(rows)
    except (ControlError, KeyError):
        complete = False
    complete = (
        complete
        and not session.docker.budget.is_set()
        and len(logs) <= MAX_REPLY
        and len(session.docker.last_stderr) <= MAX_REPLY
    )
    prior = cases["C3_DATA"]
    cases["C3_DATA"] = judge(
        "C3_DATA",
        {
            "complete": complete and prior.facts.get("data_complete", False),
            **prior.facts,
            "logs_clean": logs_clean,
        },
        CASE_FIELDS["C3_DATA"],
    )


def run(image: str, label: str, source_manifest: Path, output: Path, context: str) -> int:
    if (
        type(image) is not str
        or type(label) is not str
        or IMAGE.fullmatch(image) is None
        or LABEL.fullmatch(label) is None
    ):
        raise ControlError("CLOSED_ARGUMENTS")
    if context not in {"desktop-linux", "default"}:
        raise ControlError("LOCAL_CONTEXT")
    if output.exists() or output.is_symlink() or output.parent.is_symlink():
        raise ControlError("OUTPUT_MUST_BE_FRESH")
    inputs = qualified_manifest(source_manifest, image)
    source_pins, artifacts = inputs.source_pins, inputs.artifacts
    source_hash = inputs.source_manifest_sha256
    output.mkdir(parents=False, exist_ok=False)
    docker = Docker(context)
    resources: list[Resource] = []
    run_id = secrets.token_hex(8)
    prefix = "cc-" + label + "-" + run_id
    keys = (canary(), canary())
    needles = variants(keys)
    cases = {name: Case(name, Outcome.UNQUALIFIED, {}) for name in REQUESTED}
    session = RunState(
        docker,
        image,
        resources,
        run_id,
        source_hash,
        prefix,
        keys,
        needles,
        source_pins,
        artifacts,
        inputs.context,
    )
    failure = None
    try:
        local_context(docker)
        _measure_image(session, cases)
        network, client, server, ssh = _launch_fixture(session)
        cases["ISOLATION"] = isolation(docker, network, (client, server), image)
        cases["HEALTH"] = health(docker, server)
        _observe_fixture(session, server, ssh, cases)
        _role_groups(session, server, cases)
        _core_probe(session, server, cases)
        # Close the measured log lifetime before retrieval; mutate only our observed identity.
        if not owned(docker.inspect(server), server, run_id, source_hash):
            raise ControlError("CREATE_OWNERSHIP")
        docker.call(("container", "stop", "--time", "45", server.name), timeout=55)
        _logs(session, server, cases)
        # Full source/artifact identity is checked again after observations.
        if qualified_manifest(source_manifest, image) != inputs:
            raise ControlError("INPUT_CHANGED")
    except (
        OSError,
        ValueError,
        TypeError,
        KeyError,
        tarfile.TarError,
        subprocess.SubprocessError,
    ) as error:
        code = str(error) if type(error) is ControlError else "OPERATION_UNAVAILABLE"
        failure = code if code in FAILURE_CODES else "OPERATION_UNAVAILABLE"
    finally:
        clean = cleanup(docker, resources, run_id, source_hash)
        cases["CLEANUP"] = judge(
            "CLEANUP",
            {"complete": True, "owned_resources_removed": clean},
            frozenset({"owned_resources_removed"}),
        )
    outcomes = [row.outcome for row in cases.values()]
    outcome = (
        Outcome.FAIL
        if Outcome.FAIL in outcomes
        else (Outcome.UNQUALIFIED if failure or Outcome.UNQUALIFIED in outcomes else Outcome.PASS)
    )
    if failure and all(row.outcome is Outcome.PASS for row in cases.values()):
        cases["SOURCE_IMAGE"] = Case("SOURCE_IMAGE", Outcome.UNQUALIFIED, {})
    report = {
        "v": QUALIFIED_VERSION,
        "scope": "C1_C3_C4_AFFECTED_IMAGE",
        "outcome": outcome.value,
        "image_id": image,
        "source_manifest_sha256": source_hash,
        "source_pins": source_pins,
        "context_binding": inputs.context.body(),
        "cases": [cases[name].body() for name in sorted(cases)],
        "not_measured": NOT_MEASURED,
        "original_global_C3_satisfied": False,
        "phase_complete": False,
        "command_receipts": docker.receipts,
        "failure": failure,
        "resources": [row.name for row in resources],
    }
    held = validate_report(report)
    (output / "result.json").write_text(json.dumps(held, indent=2) + "\n", encoding="utf-8")
    # Only closed status: raw stdout/stderr/Env/private keys never enter evidence.
    print(
        json.dumps(
            {
                "outcome": outcome.value,
                "result_sha256": digest((output / "result.json").read_bytes()),
            }
        )
    )
    return 0 if outcome is Outcome.PASS else 1 if outcome is Outcome.FAIL else 2


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--image-id", required=True)
    parser.add_argument("--label", required=True)
    parser.add_argument("--source-manifest", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--context", choices=("desktop-linux", "default"), default="desktop-linux")
    arguments = parser.parse_args()
    try:
        return run(
            arguments.image_id,
            arguments.label,
            arguments.source_manifest,
            arguments.output,
            arguments.context,
        )
    except (OSError, ValueError, TypeError, KeyError):
        print('{"outcome":"UNQUALIFIED","failure":"INPUT_OR_OUTPUT_REFUSED"}')
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
