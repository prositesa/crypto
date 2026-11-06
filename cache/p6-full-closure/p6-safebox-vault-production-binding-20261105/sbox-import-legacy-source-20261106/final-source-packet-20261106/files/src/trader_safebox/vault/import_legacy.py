"""SI9 native Root ciphertext import. This grants no initialization or slot state.

Only the actual admitted Root lease and three owned readonly descriptors reach
this owner. The original FileVault authenticates and publishes; no Core import,
new encryption format, plaintext transfer or constructor approval flag exists.
"""

from __future__ import annotations

import fcntl
import hashlib
import json
import os
import re
import stat
import threading
from contextlib import contextmanager
from pathlib import Path
from typing import TYPE_CHECKING

from trader_safebox.gate.admission import AcceptedConnection
from trader_safebox.vault.errors import VaultExistsError
from trader_safebox.vault.fileformat import MAX_FILE_BYTES
from trader_safebox.vault.filekeys import FileKeys, derive_intake
from trader_safebox.vault.filevault import FileVault
from trader_safebox.vault.vaultkey import KeyIntake

if TYPE_CHECKING:
    from collections.abc import Iterator, Mapping

    from trader_safebox.vault.clock import Clock

SOURCE = "/mnt/oldvault"
TARGET = Path("/data/sb/state")
CONTROL = "/data/sb/root-control/import-legacy"
FORMAT = "sbox.vault.import-legacy.v1"
ATTEMPT = "trader.sbox.vault-import-attempt.v1"
_HEX32 = re.compile(r"[0-9a-f]{32}\Z")
_HEX64 = re.compile(r"[0-9a-f]{64}\Z")
_META_MAX = 65536
_DESCRIPTOR_COUNT = 3
_IDENTITY_FIELDS = 9
_DIRECTORY_MODE = 0o700


class ImportRefusedError(ValueError):
    """Fixed refusal; never a key, payload, native error or completion claim."""


def canonical(value: object) -> bytes:
    return (
        json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False)
        + "\n"
    ).encode("ascii")


def snapshot(info: os.stat_result) -> list[int]:
    return [
        info.st_dev,
        info.st_ino,
        info.st_mode,
        info.st_uid,
        info.st_gid,
        info.st_nlink,
        info.st_size,
        info.st_mtime_ns,
        info.st_ctime_ns,
    ]


def _pairs(values: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for name, value in values:
        if name in result:
            raise ImportRefusedError("import metadata refused")
        result[name] = value
    return result


def _not_integer(_text: str) -> object:
    raise ImportRefusedError("import metadata refused")


def _read(fd: int, limit: int) -> bytes:
    before = os.fstat(fd)
    if not stat.S_ISREG(before.st_mode) or not 0 <= before.st_size <= limit:
        raise ImportRefusedError("import descriptor refused")
    result = bytearray()
    while len(result) <= limit:
        chunk = os.pread(fd, min(65536, limit + 1 - len(result)), len(result))
        if not chunk:
            break
        result.extend(chunk)
    if len(result) != before.st_size or snapshot(before) != snapshot(os.fstat(fd)):
        raise ImportRefusedError("import descriptor changed")
    return bytes(result)


def _birth(pid: int, uid: int) -> int:
    if type(pid) is not int or pid <= 0 or Path(f"/proc/{pid}").stat().st_uid != uid:
        raise ImportRefusedError("import process refused")
    with Path(f"/proc/{pid}/stat").open("rb") as stream:
        data = stream.read(_META_MAX + 1)
    if len(data) > _META_MAX:
        raise ImportRefusedError("import process refused")
    fields = data.rsplit(b")", 1)[1].split()
    if fields[0] in (b"Z", b"X"):
        raise ImportRefusedError("import process refused")
    return int(fields[19])


def _stamp(value: object, *, pid: int, uid: int) -> None:
    if type(value) is not dict or set(value) != {"pid", "start_ticks", "boot_id", "namespace"}:
        raise ImportRefusedError("import process metadata refused")
    if (
        type(value["pid"]) is not int
        or value["pid"] != pid
        or type(value["start_ticks"]) is not int
        or value["start_ticks"] != _birth(pid, uid)
    ):
        raise ImportRefusedError("import process metadata refused")
    with Path("/proc/sys/kernel/random/boot_id").open("rb") as stream:
        boot = stream.read(128)
    if (
        value["boot_id"] != boot.decode("ascii").strip()
        or value["namespace"] != Path("/proc/self/ns/pid").readlink().as_posix()
    ):
        raise ImportRefusedError("import namespace refused")


def _readonly(fd: int, uid: int, mode: int, *, single: bool) -> os.stat_result:
    info = os.fstat(fd)
    flags = fcntl.fcntl(fd, fcntl.F_GETFL)
    if (
        not stat.S_ISREG(info.st_mode)
        or info.st_uid != uid
        or info.st_gid != uid
        or stat.S_IMODE(info.st_mode) != mode
        or flags & os.O_ACCMODE != os.O_RDONLY
        or flags & os.O_PATH
        or (single and info.st_nlink != 1)
    ):
        raise ImportRefusedError("import descriptor refused")
    return info


def _native_runtime() -> None:
    if (
        os.getresuid() != (1010, 1010, 1010)
        or os.getresgid() != (1010, 1010, 1010)
        or os.getgroups()
    ):
        raise ImportRefusedError("import native process refused")
    with Path("/proc/self/status").open("rb") as stream:
        data = stream.read(_META_MAX + 1)
    if len(data) > _META_MAX:
        raise ImportRefusedError("import native process refused")
    rows: dict[bytes, bytes] = {}
    for line in data.splitlines():
        key, separator, value = line.partition(b":")
        if separator:
            if key in rows:
                raise ImportRefusedError("import native process refused")
            rows[key] = value.strip()
    if rows.get(b"NoNewPrivs") != b"1" or any(
        rows.get(name) != b"0000000000000000"
        for name in (b"CapInh", b"CapPrm", b"CapEff", b"CapBnd", b"CapAmb")
    ):
        raise ImportRefusedError("import native process refused")


def _proof(
    lease: AcceptedConnection, payload: Mapping[str, object], descriptors: tuple[int, ...]
) -> tuple[dict[str, object], bytes]:
    if type(lease) is not AcceptedConnection:
        raise ImportRefusedError("native admitted import required")
    _native_runtime()
    lease.require_verb("vault.import_legacy")
    if lease.uid != 0 or lease.pid <= 0 or os.getresuid() != (1010, 1010, 1010):
        raise ImportRefusedError("import native owner refused")
    if (
        set(payload) != {"format", "source", "import_id"}
        or payload["format"] != FORMAT
        or payload["source"] != SOURCE
        or type(payload["import_id"]) is not str
        or _HEX32.fullmatch(payload["import_id"]) is None
        or len(descriptors) != _DESCRIPTOR_COUNT
    ):
        raise ImportRefusedError("import request refused")
    primary, lock, intent = descriptors
    source = _readonly(primary, 1001, 0o600, single=False)
    locked = _readonly(lock, 1001, 0o600, single=True)
    _readonly(intent, 0, 0o400, single=True)
    if (
        not 0 < source.st_size <= MAX_FILE_BYTES
        or locked.st_size != 0
        or not os.fstatvfs(primary).f_flag & os.ST_RDONLY
        or not os.fstatvfs(lock).f_flag & os.ST_RDONLY
        or Path(f"/proc/self/fd/{primary}").readlink().as_posix() != SOURCE + "/vault.tv1"
        or Path(f"/proc/self/fd/{lock}").readlink().as_posix() != SOURCE + "/vault.lock"
    ):
        raise ImportRefusedError("import readonly source refused")
    # Duplicate of the actual source-lock OFD: this real acquisition is not a
    # caller's locked=true claim. No unlock is performed on borrowed ownership.
    fcntl.flock(lock, fcntl.LOCK_SH | fcntl.LOCK_NB)
    raw = _read(intent, _META_MAX)
    value = json.loads(
        raw, object_pairs_hook=_pairs, parse_float=_not_integer, parse_constant=_not_integer
    )
    fields = {
        "format",
        "import_id",
        "attempt_id",
        "intent_sha256",
        "source",
        "target",
        "cipher_sha256",
        "cipher_size",
        "primary",
        "lock",
        "root",
        "daemon",
    }
    if type(value) is not dict or set(value) != fields or canonical(value) != raw:
        raise ImportRefusedError("import intent refused")
    if (
        value["format"] != ATTEMPT
        or value["import_id"] != payload["import_id"]
        or value["source"] != SOURCE
        or value["target"] != str(TARGET)
        or type(value["attempt_id"]) is not str
        or _HEX32.fullmatch(value["attempt_id"]) is None
        or type(value["intent_sha256"]) is not str
        or _HEX64.fullmatch(value["intent_sha256"]) is None
        or type(value["cipher_sha256"]) is not str
        or _HEX64.fullmatch(value["cipher_sha256"]) is None
        or type(value["cipher_size"]) is not int
        or value["cipher_size"] != source.st_size
        or value["primary"] != snapshot(source)
        or value["lock"] != snapshot(locked)
    ):
        raise ImportRefusedError("import intent binding refused")
    for field in ("primary", "lock"):
        numbers = value[field]
        if (
            type(numbers) is not list
            or len(numbers) != _IDENTITY_FIELDS
            or any(type(number) is not int or number < 0 for number in numbers)
        ):
            raise ImportRefusedError("import native identity refused")
    name = (
        CONTROL + "/" + str(value["import_id"]) + "/" + str(value["attempt_id"]) + ".attempt.json"
    )
    if Path(f"/proc/self/fd/{intent}").readlink().as_posix() != name:
        raise ImportRefusedError("import intent path refused")
    _stamp(value["root"], pid=lease.pid, uid=0)
    _stamp(value["daemon"], pid=os.getpid(), uid=1010)
    data = _read(primary, MAX_FILE_BYTES)
    if hashlib.sha256(data).hexdigest() != value["cipher_sha256"]:
        raise ImportRefusedError("import ciphertext differs")
    return value, data


def _retire_stage(
    parent: int,
    directory: int,
    stage: str,
    file_identity: os.stat_result | None,
    stage_identity: os.stat_result | None,
) -> None:
    """Remove only the exact native entries created by this operation."""
    if file_identity is not None and directory >= 0:
        named = os.stat("vault.tv1", dir_fd=directory, follow_symlinks=False)
        if (named.st_dev, named.st_ino) != (file_identity.st_dev, file_identity.st_ino):
            raise ImportRefusedError("import stage changed")
        os.unlink("vault.tv1", dir_fd=directory)
        os.fsync(directory)
    if stage_identity is not None:
        named_dir = os.stat(stage, dir_fd=parent, follow_symlinks=False)
        if (named_dir.st_dev, named_dir.st_ino) != (
            stage_identity.st_dev,
            stage_identity.st_ino,
        ):
            raise ImportRefusedError("import stage changed")
        os.rmdir(stage, dir_fd=parent)
        os.fsync(parent)


@contextmanager
def _stage_ciphertext(proof: Mapping[str, object], image: bytes) -> Iterator[str]:
    """Own the native private stage until all validation/publication leaves it."""
    target_info = TARGET.lstat()
    if (
        not stat.S_ISDIR(target_info.st_mode)
        or TARGET.is_symlink()
        or TARGET.resolve(strict=True) != TARGET
        or (target_info.st_uid, target_info.st_gid) != (1010, 1010)
        or stat.S_IMODE(target_info.st_mode) != _DIRECTORY_MODE
    ):
        raise ImportRefusedError("import target refused")
    parent = os.open(TARGET, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
    stage = ".import-" + str(proof["attempt_id"])
    directory = file = -1
    stage_identity = file_identity = None
    cleanup_failed = False
    try:
        if snapshot(os.fstat(parent)) != snapshot(target_info):
            raise ImportRefusedError("import target changed")
        os.mkdir(stage, 0o700, dir_fd=parent)
        directory = os.open(
            stage, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=parent
        )
        stage_identity = os.fstat(directory)
        file = os.open(
            "vault.tv1",
            os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC,
            0o600,
            dir_fd=directory,
        )
        file_identity = os.fstat(file)
        offset = 0
        while offset < len(image):
            count = os.write(file, image[offset:])
            if count <= 0:
                raise ImportRefusedError("import stage write failed")
            offset += count
        os.fsync(file)
        os.fsync(directory)
        yield str(TARGET / stage)
    finally:
        # Never recursive cleanup or deletion of a replacement/foreign file.
        try:
            _retire_stage(parent, directory, stage, file_identity, stage_identity)
        except (OSError, ValueError):
            cleanup_failed = True
        for fd in (file, directory, parent):
            if fd >= 0:
                try:
                    os.close(fd)
                except OSError:
                    cleanup_failed = True
        if cleanup_failed:
            raise ImportRefusedError("import stage cleanup unconfirmed")


class ImportOwner:
    """Own actual retained intake and jobs; construction is never native authority.

    Derivation is request-local. Original derive() wipes mutable HKDF buffers;
    opaque library AEAD objects have no public wipe API and are only dereferenced.
    The bootstrap owner wipes BOTH original current/NEXT masters after close.
    """

    def __init__(self, intake: KeyIntake, clock: Clock) -> None:
        if type(intake) is not KeyIntake:
            raise ImportRefusedError("import intake refused")
        self._intake: KeyIntake | None = intake
        self._clock = clock
        self._state = threading.Condition()
        self._jobs: set[threading.Thread] = set()
        self._closed = False

    def close(self) -> None:
        with self._state:
            if threading.current_thread() in self._jobs:
                raise ImportRefusedError("import owner self-close refused")
            self._closed = True
            while self._jobs:
                self._state.wait()
            self._intake = None

    def handle(
        self, lease: AcceptedConnection, payload: Mapping[str, object], descriptors: tuple[int, ...]
    ) -> Mapping[str, object]:
        thread = threading.current_thread()
        with self._state:
            if self._closed or self._intake is None or thread in self._jobs:
                raise ImportRefusedError("import owner closed")
            self._jobs.add(thread)
            intake = self._intake
        keys = None
        try:
            value, image = _proof(lease, payload, descriptors)
            keys = derive_intake(intake)
            return self._import(value, image, keys)
        finally:
            keys = None
            del intake
            with self._state:
                self._jobs.remove(thread)
                self._state.notify_all()

    def _import(self, proof: dict[str, object], image: bytes, keys: object) -> Mapping[str, object]:
        if type(keys) is not FileKeys:
            raise ImportRefusedError("import derived keys refused")
        answer = None
        try:
            with _stage_ciphertext(proof, image) as path:
                staged = FileVault.open(
                    path, keys, expected_uid=1010, namespace="trader", clock=self._clock
                )
                staged.check()  # ALL source entries, not merely its authenticated index.
                owner = FileVault(
                    str(TARGET), keys, expected_uid=1010, namespace="trader", clock=self._clock
                )
                result = owner.import_image(image)
                checked = FileVault.open(
                    str(TARGET), keys, expected_uid=1010, namespace="trader", clock=self._clock
                )
                count = checked.check().entry_count
                target = os.open(TARGET / "vault.tv1", os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
                try:
                    _readonly(target, 1010, 0o600, single=False)
                    current = _read(target, MAX_FILE_BYTES)
                    if current != image:
                        raise ImportRefusedError("import target changed")
                    target_identity = snapshot(os.fstat(target))
                finally:
                    os.close(target)
                answer = {
                    "format": "sbox.vault.import-legacy.result.v1",
                    "import_id": proof["import_id"],
                    "attempt_id": proof["attempt_id"],
                    "intent_sha256": proof["intent_sha256"],
                    "status": "IMPORTED" if result.committed else "IDENTICAL",
                    "generation": result.generation,
                    "entry_count": count,
                    "cipher_sha256": hashlib.sha256(image).hexdigest(),
                    "target": target_identity,
                }
        except VaultExistsError:
            answer = {
                "format": "sbox.vault.import-legacy.result.v1",
                "import_id": proof["import_id"],
                "attempt_id": proof["attempt_id"],
                "intent_sha256": proof["intent_sha256"],
                "status": "REFUSED_DIFFERENT",
            }
        if answer is None:
            raise ImportRefusedError("import completion unconfirmed")
        return answer
