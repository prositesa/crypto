"""B10 deterministic offline Docker context DATA, never a build/install/deploy tool.

Only a verified frozen tracked inventory, the reviewed router allowlist, and the
four existing hash-locked SafeBox wheels enter the output. A snapshot is not
release approval or image/target acceptance. No Git metadata is needed inside it.
"""

from __future__ import annotations

import argparse
import ctypes
import errno
import json
import os
import re
import shutil
import stat
import sys
import tempfile
from pathlib import Path
from typing import TYPE_CHECKING, Final, cast

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

# Isolated -I CLI loads only fixed modules beside this script's own repository.
if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve(strict=True).parents[2]))

from deploy.router import release_manifest as rm

from scripts.deploy.build_sbox_bootstrap import WHEEL_NAME, distribution

SAFEBOX_LOCK: Final = "deps/locks/safebox.lock"
PRODUCT_PLATFORM: Final = "manylinux_2_41_aarch64"
SAFEBOX_LOCK_SHA256 = "3543514eb79cd5cc7a8631efc1b71f93b0e33c3cee69e63886ca13f76944f98d"
SAFEBOX_REQUIREMENTS: Final = (
    ("cffi", "2.1.1", None),
    ("cryptography", "50.0.2", None),
    ("pycparser", "3.0", None),
    ("websockets", "17.2", None),
)
ROUTER_FILES: Final = (
    ".dockerignore",
    "Dockerfile",
    "bootstrap.toml",
    "brain_account_homes.py",
    "brain_account_operations.py",
    "brain_clock_probe.py",
    "brain_release.py",
    "brain_root_policy.py",
    "brain_runtime_policy.py",
    "brain_spawn_helper.py",
    "brain_startup.py",
    "brain_startup_coordinator.py",
    "entrypoint.sh",
    "health.sh",
    "profile.sh",
    "release_manifest.py",
    "safebox_state.py",
    "sshd_config",
    "supervisor.py",
    "supervisor_image.py",
    "wrappers.sh",
)
MANIFEST: Final = "context-manifest.json"
MAX_SOURCE_FILES: Final = 10_000
MAX_SOURCE_BYTES: Final = 256 * 1024 * 1024
_DENIED: Final = frozenset({".git", ".cache", ".venv", "_wf", "__pycache__", ".env"})
_COMMIT: Final = re.compile(r"[0-9a-f]{40}")
_SHA256: Final = re.compile(r"[0-9a-f]{64}")
_FILE_MODE: Final = 0o644
_REPARSE_POINT: Final = 0x400
_AT_FDCWD: Final = -100
_RENAME_NOREPLACE: Final = 1
_FILETIME_UNIX_EPOCH: Final = 116_444_736_000_000_000
_FILETIME_NS: Final = 100
_STAT_SIZE: Final = 4

type WindowsBasic = tuple[int, int, int, int]
type WindowsIdentity = tuple[tuple[int, ...], WindowsBasic]


class ContextError(ValueError):
    """Fixed refusal, without input bytes, absolute paths or foreign exceptions."""


def _canonical(value: object) -> bytes:
    return (
        json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True) + "\n"
    ).encode("ascii")


def _source_name(name: str) -> str:
    rm.zip_path(name)
    if name.endswith("/") or any(part in _DENIED for part in name.split("/")):
        raise ContextError("frozen source path refused")
    return name


def _source_pins(source: Mapping[str, bytes]) -> dict[str, str]:
    if not source or len(source) > MAX_SOURCE_FILES:
        raise ContextError("frozen source count refused")
    pins: dict[str, str] = {}
    total = 0
    for name, data in sorted(source.items()):
        _source_name(name)
        if type(data) is not bytes:
            raise ContextError("frozen source bytes required")
        total += len(data)
        if len(data) > rm.MAX_MEMBER or total > MAX_SOURCE_BYTES:
            raise ContextError("frozen source size refused")
        pins[name] = rm.digest(data)
    return pins


def _locked_wheels(lock: bytes, wheels: Mapping[str, bytes], target: rm.Target) -> None:
    if type(target) is not rm.Target:
        raise ContextError("native image target required")
    target.__post_init__()
    if target.platform != PRODUCT_PLATFORM:
        raise ContextError("CCR2116 ARM product target required")
    if rm.digest(lock) != SAFEBOX_LOCK_SHA256:
        raise ContextError("unapproved SafeBox lock refused")
    requirements = rm.parse_lock(lock)
    expected = {name: version for name, version, _extra in SAFEBOX_REQUIREMENTS}
    if {row.name: row.version for row in requirements} != expected:
        raise ContextError("exact four SafeBox dependencies required")
    rm.require_runtime_pins(SAFEBOX_REQUIREMENTS, requirements)
    if len(wheels) != len(expected):
        raise ContextError("exact four SafeBox wheels required")
    selected: set[str] = set()
    rows = {row.name: row for row in requirements}
    for name, data in sorted(wheels.items()):
        if type(data) is not bytes or not 0 < len(data) <= rm.MAX_MEMBER:
            raise ContextError("wheel bytes or size refused")
        info = rm.inspect_wheel(name, data, target)
        pin = rows.get(info.distribution)
        if (
            pin is None
            or info.distribution in selected
            or info.version != pin.version
            or rm.digest(data) not in pin.hashes
        ):
            raise ContextError("wheel identity or locked hash refused")
        selected.add(info.distribution)
    if selected != set(expected):
        raise ContextError("SafeBox wheel closure incomplete")


def context_files(
    source: Mapping[str, bytes], wheels: Mapping[str, bytes], target: rm.Target, *, source_head: str
) -> dict[str, bytes]:
    """Pure verified-context byte assembly; supplied synthetic DATA is not project approval."""
    if type(source_head) is not str or _COMMIT.fullmatch(source_head) is None:
        raise ContextError("frozen source identity required")
    held_source, held_wheels = dict(source), dict(wheels)
    pins = _source_pins(held_source)
    required = {"deploy/router/" + name for name in ROUTER_FILES} | {
        SAFEBOX_LOCK,
        "scripts/deploy/build_sbox_bootstrap.py",
    }
    if not required <= set(held_source):
        raise ContextError("tracked router input or SafeBox lock missing")
    lock = held_source[SAFEBOX_LOCK]
    _locked_wheels(lock, held_wheels, target)
    output = {name: held_source["deploy/router/" + name] for name in ROUTER_FILES}
    output["safe-box-wheels/safebox.lock"] = lock
    for name, data in sorted(held_wheels.items()):
        output["safe-box-wheels/" + name] = data
    bootstrap, census = distribution(held_source)
    output["sbox-bootstrap/" + WHEEL_NAME] = bootstrap
    output["sbox-bootstrap/source.json"] = census
    output[MANIFEST] = _canonical(
        {
            "format": "trader.image-context.v1",
            "target": {"python": target.python, "platform": target.platform},
            "source": {
                "head": source_head,
                "inventory_sha256": rm.digest(_canonical(pins)),
                "files": len(pins),
            },
            "lock_sha256": rm.digest(lock),
            "files": {
                name: {"sha256": rm.digest(data), "size": len(data)}
                for name, data in sorted(output.items())
            },
        }
    )
    return dict(sorted(output.items()))


def _reparse(info: os.stat_result) -> bool:
    return bool(getattr(info, "st_file_attributes", 0) & _REPARSE_POINT) or bool(
        getattr(info, "st_reparse_tag", 0)
    )


def _directory(path: Path) -> Path:
    absolute = path.absolute()
    if absolute.resolve(strict=True) != absolute:
        raise ContextError("canonical input directory required")
    for parent in (*reversed(absolute.parents), absolute):
        info = parent.lstat()
        if not stat.S_ISDIR(info.st_mode) or _reparse(info):
            raise ContextError("directory link or special entry refused")
    return absolute


def _identity(info: os.stat_result) -> tuple[int, ...]:
    return (
        info.st_dev,
        info.st_ino,
        info.st_mode,
        info.st_nlink,
        info.st_size,
        info.st_mtime_ns,
        info.st_ctime_ns,
    )


def _open_read(path: Path) -> int:
    if sys.platform == "win32":
        import msvcrt  # noqa: PLC0415 - Windows tooling only, never product runtime.

        library = ctypes.WinDLL("kernel32", use_last_error=True)
        create = library.CreateFileW
        create.argtypes = [
            ctypes.c_wchar_p,
            ctypes.c_uint32,
            ctypes.c_uint32,
            ctypes.c_void_p,
            ctypes.c_uint32,
            ctypes.c_uint32,
            ctypes.c_void_p,
        ]
        create.restype = ctypes.c_void_p
        handle = create(str(path), 0x80000000, 1, None, 3, 0x00200000, None)
        if handle in (None, ctypes.c_void_p(-1).value):
            raise ContextError("frozen input open refused")
        try:
            descriptor = msvcrt.open_osfhandle(handle, os.O_RDONLY | os.O_BINARY)
        except OSError:
            close = library.CloseHandle
            close.argtypes, close.restype = [ctypes.c_void_p], ctypes.c_int
            close(handle)
            raise
    else:
        descriptor = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW | os.O_CLOEXEC)
    return descriptor


def _read_posix(path: Path, maximum: int) -> bytes:
    before = path.lstat()
    if (
        not stat.S_ISREG(before.st_mode)
        or before.st_nlink != 1
        or _reparse(before)
        or not 0 <= before.st_size <= maximum
    ):
        raise ContextError("regular frozen input required")
    descriptor = _open_read(path)
    try:
        if _identity(before) != _identity(os.fstat(descriptor)):
            raise ContextError("frozen input identity changed")
        chunks: list[bytes] = []
        remaining = before.st_size
        while remaining:
            chunk = os.read(descriptor, min(1024 * 1024, remaining))
            if not chunk:
                raise ContextError("frozen input truncated")
            chunks.append(chunk)
            remaining -= len(chunk)
        if _identity(before) != _identity(os.fstat(descriptor)) or _identity(before) != _identity(
            path.lstat()
        ):
            raise ContextError("frozen input changed while reading")
        return b"".join(chunks)
    finally:
        os.close(descriptor)


class _FileBasicInfo(ctypes.Structure):
    """Native FILE_BASIC_INFO: creation/access/write/change FILETIMEs and attributes."""

    _fields_ = (
        ("creation", ctypes.c_int64),
        ("access", ctypes.c_int64),
        ("write", ctypes.c_int64),
        ("change", ctypes.c_int64),
        ("attributes", ctypes.c_uint32),
    )


def _windows_basic(descriptor: int) -> WindowsBasic:
    if sys.platform == "win32":
        import msvcrt  # noqa: PLC0415 - Windows build tooling only.

        query = ctypes.WinDLL("kernel32", use_last_error=True).GetFileInformationByHandleEx
        query.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p, ctypes.c_uint32]
        query.restype = ctypes.c_int
        result = _FileBasicInfo()
        if not query(
            msvcrt.get_osfhandle(descriptor), 0, ctypes.byref(result), ctypes.sizeof(result)
        ):
            raise ContextError("native Windows metadata unavailable")
        return int(result.creation), int(result.write), int(result.change), int(result.attributes)
    else:  # noqa: RET505 - retain explicit platform branches for strict checking on both hosts.
        raise ContextError("native Windows metadata unavailable")


def _windows_stat(info: os.stat_result, maximum: int) -> tuple[int, ...]:
    birth = getattr(info, "st_birthtime_ns", None)
    attributes = getattr(info, "st_file_attributes", None)
    tag = getattr(info, "st_reparse_tag", None)
    if (
        not stat.S_ISREG(info.st_mode)
        or info.st_nlink != 1
        or _reparse(info)
        or not 0 <= info.st_size <= maximum
        or type(birth) is not int
        or type(attributes) is not int
        or type(tag) is not int
        or tag != 0
    ):
        raise ContextError("complete regular Windows input required")
    # CPython path/FD st_ctime meanings differ on Windows. Native ChangeTime
    # below preserves real metadata-change detection; birth and write also bind.
    return (
        info.st_dev,
        info.st_ino,
        info.st_mode,
        info.st_nlink,
        info.st_size,
        info.st_mtime_ns,
        birth,
        attributes,
        tag,
    )


def _windows_metadata(info: os.stat_result, basic: WindowsBasic, maximum: int) -> WindowsIdentity:
    identity = _windows_stat(info, maximum)
    creation, written, changed, attributes = basic
    if (
        any(type(value) is not int for value in basic)
        or min(creation, written, changed) <= 0
        or attributes != getattr(info, "st_file_attributes", None)
        or (creation - _FILETIME_UNIX_EPOCH) * _FILETIME_NS
        != getattr(info, "st_birthtime_ns", None)
        or (written - _FILETIME_UNIX_EPOCH) * _FILETIME_NS != info.st_mtime_ns
    ):
        raise ContextError("native Windows metadata correlation refused")
    return identity, basic


def _windows_identity(descriptor: int, maximum: int) -> WindowsIdentity:
    before = os.fstat(descriptor)
    basic = _windows_basic(descriptor)
    after = os.fstat(descriptor)
    if _windows_stat(before, maximum) != _windows_stat(after, maximum) or basic != _windows_basic(
        descriptor
    ):
        raise ContextError("Windows handle changed during metadata query")
    return _windows_metadata(after, basic, maximum)


def _windows_path_identity(path: Path, maximum: int) -> WindowsIdentity:
    before = _windows_stat(path.lstat(), maximum)
    descriptor = _open_read(path)
    try:
        identity = _windows_identity(descriptor, maximum)
        if before != identity[0] or before != _windows_stat(path.lstat(), maximum):
            raise ContextError("Windows path and handle identity differ")
        return identity
    finally:
        os.close(descriptor)


def _read_windows(path: Path, maximum: int) -> bytes:
    path_before = _windows_stat(path.lstat(), maximum)
    descriptor = _open_read(path)
    try:
        # Hold this share-READ-only handle through correlation AND the read.
        # A separate snapshot handle must never be closed and reopened for data.
        before = _windows_identity(descriptor, maximum)
        if path_before != before[0] or before != _windows_path_identity(path, maximum):
            raise ContextError("Windows frozen input identity changed")
        chunks: list[bytes] = []
        remaining = before[0][_STAT_SIZE]
        while remaining:
            chunk = os.read(descriptor, min(1024 * 1024, remaining))
            if not chunk:
                raise ContextError("Windows frozen input truncated")
            chunks.append(chunk)
            remaining -= len(chunk)
        if before != _windows_identity(descriptor, maximum) or before != _windows_path_identity(
            path, maximum
        ):
            raise ContextError("Windows frozen input changed while reading")
        return b"".join(chunks)
    finally:
        os.close(descriptor)


def _read(path: Path, maximum: int) -> bytes:
    if sys.platform == "win32":
        reader = _read_windows
    else:
        reader = _read_posix
    return reader(path, maximum)


def _scan(root: Path) -> tuple[set[str], set[str]]:
    files, directories = set(), set()
    pending = [root]
    while pending:
        directory = pending.pop()
        with os.scandir(directory) as entries:
            for entry in entries:
                path = Path(entry.path)
                # Windows DirEntry metadata may omit nlink/identity. Read the
                # complete current no-follow stat, never infer absent fields.
                info = path.lstat()
                name = path.relative_to(root).as_posix()
                if _reparse(info) or stat.S_ISLNK(info.st_mode):
                    raise ContextError("input link refused")
                if stat.S_ISDIR(info.st_mode):
                    directories.add(name)
                    pending.append(path)
                elif stat.S_ISREG(info.st_mode) and info.st_nlink == 1:
                    files.add(name)
                else:
                    raise ContextError("input special file refused")
                if len(files) + len(directories) > 2 * MAX_SOURCE_FILES:
                    raise ContextError("input inventory size refused")
    return files, directories


def _source(directory: Path, inventory: bytes) -> tuple[str, dict[str, bytes]]:
    value = rm.json_object(inventory, rm.MAX_LOCK)
    if (
        set(value) not in ({"head", "files"}, {"head", "files", "archive_sha256"})
        or type(value["files"]) is not dict
    ):
        raise ContextError("frozen tracked inventory required")
    head, pins = value["head"], cast("dict[str, object]", value["files"])
    if (
        type(head) is not str
        or _COMMIT.fullmatch(head) is None
        or not pins
        or len(pins) > MAX_SOURCE_FILES
    ):
        raise ContextError("frozen tracked inventory identity refused")
    if "archive_sha256" in value and (
        type(value["archive_sha256"]) is not str
        or _SHA256.fullmatch(value["archive_sha256"]) is None
    ):
        raise ContextError("frozen archive digest refused")
    expected_dirs: set[str] = set()
    for name, expected in pins.items():
        _source_name(name)
        if type(expected) is not str or _SHA256.fullmatch(expected) is None:
            raise ContextError("frozen source pin refused")
        expected_dirs.update(parent.as_posix() for parent in Path(name).parents if parent != Path())
    actual, directories = _scan(directory)
    if actual != set(pins) or directories != expected_dirs:
        raise ContextError("frozen source extra or missing entry")
    source: dict[str, bytes] = {}
    total = 0
    for name in sorted(pins):
        data = _read(directory / name, min(rm.MAX_MEMBER, MAX_SOURCE_BYTES - total))
        if rm.digest(data) != pins[name]:
            raise ContextError("frozen source digest mismatch")
        source[name] = data
        total += len(data)
    _source_pins(source)
    return head, source


def _wheels(directory: Path) -> dict[str, bytes]:
    files, directories = _scan(directory)
    if (
        directories
        or len(files) != len(SAFEBOX_REQUIREMENTS)
        or any(not name.endswith(".whl") or "/" in name for name in files)
    ):
        raise ContextError("flat exact wheelhouse required")
    return {name: _read(directory / name, rm.MAX_MEMBER) for name in sorted(files)}


def _write(stage: Path, files: Mapping[str, bytes]) -> None:
    for name, data in files.items():
        target = stage / name
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("xb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        target.chmod(_FILE_MODE)


def _rename_new(stage: Path, destination: Path) -> None:
    if os.name == "nt":
        stage.rename(destination)  # Windows refuses any existing destination.
        return
    library = ctypes.CDLL(None, use_errno=True)
    rename = library.renameat2
    rename.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint]
    rename.restype = ctypes.c_int
    if rename(
        _AT_FDCWD, os.fsencode(stage), _AT_FDCWD, os.fsencode(destination), _RENAME_NOREPLACE
    ):
        if ctypes.get_errno() == errno.EEXIST:
            raise ContextError("new output directory required")
        raise ContextError("atomic context publication refused")


def _cleanup(stage: Path, parent: Path, identity: tuple[int, int]) -> None:
    absolute = stage.resolve(strict=True)
    info = stage.lstat()
    if (
        absolute.parent != parent
        or absolute != stage
        or not stat.S_ISDIR(info.st_mode)
        or _reparse(info)
        or (info.st_dev, info.st_ino) != identity
    ):
        raise ContextError("owned staging cleanup refused")
    # On Windows resolve and check the exact absolute owned target before recursive removal.
    shutil.rmtree(absolute)


def build_context(
    source: Path, inventory: Path, wheelhouse: Path, destination: Path, target: rm.Target
) -> Path:
    """Materialize only a new context; compare all frozen inputs before AND after copying."""
    source, wheelhouse = _directory(source), _directory(wheelhouse)
    parent = _directory(destination.absolute().parent)
    parent_info = parent.lstat()
    parent_identity = parent_info.st_dev, parent_info.st_ino
    destination = parent / destination.name
    if destination.is_relative_to(source) or destination.is_relative_to(wheelhouse):
        raise ContextError("output must be outside frozen inputs")
    if destination.exists() or destination.is_symlink():
        raise ContextError("new output directory required")
    _directory(inventory.absolute().parent)
    inventory = inventory.absolute()
    before_inventory = _read(inventory, rm.MAX_LOCK)
    head, before_source = _source(source, before_inventory)
    before_wheels = _wheels(wheelhouse)
    files = context_files(before_source, before_wheels, target, source_head=head)
    stage = Path(tempfile.mkdtemp(prefix="." + destination.name + ".stage-", dir=parent))
    info = stage.lstat()
    identity = info.st_dev, info.st_ino
    published = False
    try:
        _write(stage, files)
        if (
            _read(inventory, rm.MAX_LOCK) != before_inventory
            or _source(source, before_inventory) != (head, before_source)
            or _wheels(wheelhouse) != before_wheels
        ):
            raise ContextError("frozen inputs changed during context copy")
        current_parent = _directory(parent).lstat()
        if (current_parent.st_dev, current_parent.st_ino) != parent_identity:
            raise ContextError("output parent changed")
        staged_files, staged_dirs = _scan(stage)
        expected_dirs = {p.as_posix() for name in files for p in Path(name).parents if p != Path()}
        if (
            staged_files != set(files)
            or staged_dirs != expected_dirs
            or any(_read(stage / name, rm.MAX_MEMBER) != data for name, data in files.items())
        ):
            raise ContextError("written context differs from verified bytes")
        _rename_new(stage, destination)
        published = True
        return destination
    finally:
        if not published:
            _cleanup(stage, parent, identity)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--inventory", type=Path, required=True)
    parser.add_argument("--wheelhouse", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--platform", choices=(PRODUCT_PLATFORM,), required=True)
    args = parser.parse_args(argv)
    try:
        result = build_context(
            args.source,
            args.inventory,
            args.wheelhouse,
            args.output,
            rm.Target("cp314", args.platform),
        )
    except (ContextError, rm.BundleError, OSError, AttributeError):
        sys.stderr.write("image context refused\n")
        return 2
    sys.stdout.write(str(result) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
