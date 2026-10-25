"""L6 nonce acceptance witness: one real create and exactly10000 public stores.

Synthetic data only. Native execution is separately authorized by ROOT on the
sealed e137 source/image; this file is cache evidence, never product code.
The nonce oracle uses literal physical framing and authenticated JSON, not the
product's header/index/entry decoders. INDEX and ENTRY are separate key domains.
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import shutil
import stat
import struct
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Final, NoReturn

from trader.admin.vault import fileformat, filevault, secret, vaultkey
from trader.admin.vault.fileformat import FileKeys, Subkeys, derive
from trader.admin.vault.filevault import FileVault, VaultState
from trader.admin.vault.secret import Secret
from trader.admin.vault.vaultkey import VaultKey
from trader_domain import clock as clock_module
from trader_domain.clock import SystemClock

if TYPE_CHECKING:
    from types import ModuleType

SOURCE_HEAD: Final = "e137094339d4f6484b0c5abc1e84dca97831483a"
WRITES: Final = 10000
_UID: Final = 1000
_NAMESPACE: Final = "trader-test-l6-nonce"
_NAME: Final = "nonce_probe"
_MOUNT: Final = Path("/src")
_WORK: Final = Path("/work")
_SCRATCH: Final = Path("/scratch")
_HEADER: Final = struct.Struct(">8sHHHH16sQQ12sI")
_HEADER_BYTES: Final = 64
_NONCE_BYTES: Final = 12
_TAG_BYTES: Final = 16
_B64_NONCE_CHARS: Final = 16
_FILE_BOUND: Final = 1024 * 1024
_PRIVATE_MODE: Final = 0o700
_FILE_MODE: Final = 0o600
_B64URL: Final = frozenset("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_")
_SOURCE_PINS: Final[dict[str, str]] = {
    "src/trader/admin/vault/__init__.py": (
        "ecb368dd86d080368900614795be01f0af65599dd4e3e184e28ce5bbda6e5ea9"
    ),
    "src/trader/admin/vault/errors.py": (
        "86d558afded7f668ec0f49d782692fe92404e755a27187b89aae5d03a96a09fa"
    ),
    "src/trader/admin/vault/fileformat.py": (
        "48eda4f4afbaaaaf020c23d116e4dfc1d52984cbdcf2196dabaca0a001487da7"
    ),
    "src/trader/admin/vault/filevault.py": (
        "3886a60386080440b1b811069155b10de4c3d1e9cdbe44d6a5da86fd8cd5b331"
    ),
    "src/trader/admin/vault/scrub.py": (
        "a73beb637655a9f95dcbf6a3f2e12255c12fe86e46b4351fa0ae5cce1f074c63"
    ),
    "src/trader/admin/vault/secret.py": (
        "b71f7d32873aca6211ca2ec94947bcaaabd1217305448b383cbd69f510c27165"
    ),
    "src/trader/admin/vault/vault.py": (
        "04fd47406983ad57d35058dc75bfa6a8c6a837ebe393edbbf2e5cc7eb23be39d"
    ),
    "src/trader/admin/vault/vaultkey.py": (
        "6fb50dbb3e0b1733e9d353be7e07abfdc97f2ca358304e407919e362b2d99cde"
    ),
    "src/trader/config/secret_scan.py": (
        "4349f01e4eb533c8c8638f1c76830387d7c603c3785db8ea4dd92dbc9f654134"
    ),
    "src/trader_domain/clock.py": (
        "4991e63c6277ee19d5a5f71933912b364fe5d3057e9bfcdad61e5fda6ea5d7a0"
    ),
}


class WitnessError(Exception):
    """A fixed assertion code, never a key/nonce/value/foreign error message."""

    def __init__(self, rule: str) -> None:
        super().__init__(rule)
        self.rule = rule


def _require(condition: object, rule: str) -> None:
    if condition is not True:
        raise WitnessError(rule)


@dataclass
class Progress:
    stage: str = "PREFLIGHT"
    writes_returned: int = 0
    physical_generations_checked: int = 0
    authenticated_indexes: int = 0
    public_readback: bool = False


@dataclass
class Nonces:
    index: set[bytes] = field(default_factory=set)
    entry: set[bytes] = field(default_factory=set)
    previous_raw: bytes | None = None


def _source_binding() -> None:
    for relative, expected in _SOURCE_PINS.items():
        for root in (_MOUNT, _WORK):
            path = root / relative
            _require(stat.S_ISREG(path.lstat().st_mode), "SOURCE_NOT_REGULAR")
            _require(hashlib.sha256(path.read_bytes()).hexdigest() == expected, "SOURCE_PIN")
    modules: tuple[tuple[ModuleType, str], ...] = (
        (fileformat, "src/trader/admin/vault/fileformat.py"),
        (filevault, "src/trader/admin/vault/filevault.py"),
        (secret, "src/trader/admin/vault/secret.py"),
        (vaultkey, "src/trader/admin/vault/vaultkey.py"),
        (clock_module, "src/trader_domain/clock.py"),
    )
    for module, relative in modules:
        _require(module.__file__ is not None, "MODULE_ORIGIN_ABSENT")
        _require(
            Path(str(module.__file__)).resolve() == (_WORK / relative).resolve(), "MODULE_ORIGIN"
        )


def _private_directory(path: Path) -> None:
    info = path.lstat()
    _require(stat.S_ISDIR(info.st_mode), "PRIVATE_NOT_DIRECTORY")
    _require(info.st_uid == _UID, "PRIVATE_OWNER")
    _require(stat.S_IMODE(info.st_mode) == _PRIVATE_MODE, "PRIVATE_MODE")


def _preflight() -> None:
    _require(sys.platform == "linux", "LINUX_REQUIRED")
    _require(os.getuid() == _UID and os.geteuid() == _UID, "UID1000_REQUIRED")
    _require(sys.flags.optimize == 0, "NO_OPTIMIZATION")
    _require(_HEADER.size == _HEADER_BYTES, "INDEPENDENT_HEADER_SIZE")
    for path in (Path("/"), _SCRATCH):
        info = path.lstat()
        expected_uid = 0 if path == Path("/") else _UID
        _require(stat.S_ISDIR(info.st_mode), "SCRATCH_ANCESTOR_NOT_DIRECTORY")
        _require(info.st_uid == expected_uid, "SCRATCH_ANCESTOR_OWNER")
        _require(not info.st_mode & 0o022, "SCRATCH_ANCESTOR_WRITABLE")
    _source_binding()


def _read_current(directory: Path) -> bytes:
    _private_directory(directory)
    descriptor = os.open(directory / "vault.tv1", os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        info = os.fstat(descriptor)
        _require(stat.S_ISREG(info.st_mode) and info.st_nlink >= 1, "PUBLISHED_FILE_KIND")
        _require(info.st_uid == _UID, "PUBLISHED_FILE_OWNER")
        _require(stat.S_IMODE(info.st_mode) == _FILE_MODE, "PUBLISHED_FILE_MODE")
        _require(_HEADER_BYTES + _TAG_BYTES <= info.st_size <= _FILE_BOUND, "PUBLISHED_FILE_SIZE")
        with os.fdopen(descriptor, "rb", closefd=False) as stream:
            data = stream.read(_FILE_BOUND + 1)
        _require(len(data) == info.st_size, "PHYSICAL_READ_SIZE")
        return data
    finally:
        os.close(descriptor)


def _unique_pairs(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        _require(key not in result, "DUPLICATE_INDEX_JSON_KEY")
        result[key] = value
    return result


def _no_float_or_constant(_value: str) -> NoReturn:
    raise WitnessError("NONINTEGER_INDEX_JSON_NUMBER")


def _nonce_text(value: object) -> bytes:
    _require(type(value) is str, "ENTRY_NONCE_TEXT")
    if not isinstance(value, str):
        raise WitnessError("ENTRY_NONCE_TEXT")
    _require(
        len(value) == _B64_NONCE_CHARS and all(ch in _B64URL for ch in value),
        "ENTRY_NONCE_BASE64URL",
    )
    decoded = base64.b64decode(value.encode("utf-8"), altchars=b"-_", validate=True)
    _require(len(decoded) == _NONCE_BYTES, "ENTRY_NONCE_LENGTH")
    canonical = base64.urlsafe_b64encode(decoded).rstrip(b"=").decode("utf-8")
    _require(canonical == value, "ENTRY_NONCE_CANONICAL")
    return decoded


def _entry_nonce(plain: bytes, *, expect_entry: bool) -> bytes | None:
    value: object = json.loads(
        plain.decode("utf-8"),
        object_pairs_hook=_unique_pairs,
        parse_float=_no_float_or_constant,
        parse_constant=_no_float_or_constant,
    )
    if not isinstance(value, dict):
        raise WitnessError("INDEX_JSON_OBJECT")
    _require(set(value) == {"schema", "namespace", "entries"}, "INDEX_JSON_FIELDS")
    _require(type(value["schema"]) is int and value["schema"] == 1, "INDEX_JSON_SCHEMA")
    _require(value["namespace"] == _NAMESPACE, "INDEX_JSON_NAMESPACE")
    entries = value["entries"]
    if not isinstance(entries, list):
        raise WitnessError("INDEX_JSON_ENTRIES")
    _require(len(entries) == int(expect_entry), "INDEX_ENTRY_COUNT")
    if not expect_entry:
        return None
    entry = entries[0]
    if not isinstance(entry, dict):
        raise WitnessError("ENTRY_JSON_OBJECT")
    _require(
        set(entry) == {"name", "created_utc_ns", "updated_utc_ns", "nonce", "sealed"},
        "ENTRY_JSON_FIELDS",
    )
    _require(entry["name"] == _NAME, "ENTRY_JSON_NAME")
    for field_name in ("created_utc_ns", "updated_utc_ns"):
        timestamp = entry[field_name]
        _require(type(timestamp) is int and timestamp >= 0, "ENTRY_JSON_TIMESTAMP")
    _require(type(entry["sealed"]) is str and bool(entry["sealed"]), "ENTRY_CIPHERTEXT_PRESENT")
    return _nonce_text(entry["nonce"])


def _observe(
    directory: Path, current: Subkeys, generation: int, progress: Progress, nonces: Nonces
) -> None:
    data = _read_current(directory)
    header, body = data[:_HEADER_BYTES], data[_HEADER_BYTES:]
    magic, version, aead, kdf, flags, key_id, actual_generation, written_ns, nonce, body_len = (
        _HEADER.unpack_from(header)
    )
    _require((magic, version, aead, kdf, flags) == (b"TRDVAULT", 1, 1, 1, 0), "RAW_HEADER_FORMAT")
    _require(actual_generation == generation, "RAW_GENERATION")
    _require(key_id == current.key_id, "RAW_KEY_ID")
    _require(type(written_ns) is int and written_ns >= 0, "RAW_WRITTEN_TIMESTAMP")
    _require(nonce == header[48:60] and len(nonce) == _NONCE_BYTES, "RAW_INDEX_NONCE_OFFSET")
    _require(body_len == len(body) and body_len >= _TAG_BYTES, "RAW_BODY_LENGTH")
    _require(nonce not in nonces.index, "INDEX_NONCE_REUSED")
    _require(nonces.previous_raw is None or data != nonces.previous_raw, "PHYSICAL_FILE_UNCHANGED")
    # Native opaque AEAD owner only; no product framing/index/entry decoder is used.
    plain = current.index.decrypt(nonce, body, header)
    entry_nonce = _entry_nonce(plain, expect_entry=generation > 1)
    if entry_nonce is not None:
        _require(entry_nonce not in nonces.entry, "ENTRY_NONCE_REUSED")
        nonces.entry.add(entry_nonce)
    nonces.index.add(nonce)
    nonces.previous_raw = data
    progress.physical_generations_checked += 1
    progress.authenticated_indexes += 1


def _value(number: int) -> bytes:
    return b"synthetic-l6-nonce-value-" + number.to_bytes(8, "big")


def _check_managed_modes(directory: Path) -> None:
    _private_directory(directory)
    paths_per_inode: dict[tuple[int, int], int] = {}
    links_per_inode: dict[tuple[int, int], int] = {}
    for path in directory.rglob("*"):
        info = path.lstat()
        _require(info.st_uid == _UID, "MANAGED_OWNER")
        if stat.S_ISDIR(info.st_mode):
            _require(stat.S_IMODE(info.st_mode) == _PRIVATE_MODE, "MANAGED_DIRECTORY_MODE")
        else:
            _require(stat.S_ISREG(info.st_mode) and info.st_nlink >= 1, "MANAGED_FILE_KIND")
            _require(stat.S_IMODE(info.st_mode) == _FILE_MODE, "MANAGED_FILE_MODE")
            identity = info.st_dev, info.st_ino
            paths_per_inode[identity] = paths_per_inode.get(identity, 0) + 1
            if identity in links_per_inode:
                _require(links_per_inode[identity] == info.st_nlink, "MANAGED_LINK_SNAPSHOT")
            links_per_inode[identity] = info.st_nlink
    _require(paths_per_inode == links_per_inode, "UNACCOUNTED_EXTERNAL_HARDLINK")


def _exercise(progress: Progress) -> dict[str, object]:
    _preflight()
    clock = SystemClock()
    start = clock.monotonic_ns()
    nonces = Nonces()
    base = Path(tempfile.mkdtemp(prefix="l6-nonce-10000-", dir=_SCRATCH))
    try:
        _private_directory(base)
        directory = base / "vault"
        directory.mkdir(mode=_PRIVATE_MODE)
        _private_directory(directory)
        progress.stage = "DERIVE_SYNTHETIC_CURRENT"
        with VaultKey(bytes(range(32))) as master:
            current = derive(master)
        keys = FileKeys(current=current, next=None, problems=())
        _require(current.index is not current.entry, "SEPARATE_KEY_DOMAIN_OWNERS")
        progress.stage = "PUBLIC_CREATE"
        vault = FileVault.create(
            str(directory), keys, expected_uid=_UID, namespace=_NAMESPACE, clock=clock
        )
        _require(vault.generation() == 1 and vault.names() == (), "PUBLIC_INITIAL_GENERATION")
        _observe(directory, current, 1, progress, nonces)
        progress.stage = "PUBLIC_STORE_AND_RAW_OBSERVATION"
        for number in range(1, WRITES + 1):
            with Secret(_value(number)) as payload:
                vault.store(_NAME, payload)
            progress.writes_returned += 1
            _observe(directory, current, number + 1, progress, nonces)
        progress.stage = "FINAL_PUBLIC_REOPEN_READBACK"
        reopened = FileVault.open(
            str(directory), keys, expected_uid=_UID, namespace=_NAMESPACE, clock=clock
        )
        _require(reopened.generation() == WRITES + 1, "PUBLIC_FINAL_GENERATION")
        _require(reopened.names() == (_NAME,) and reopened.exists(_NAME), "PUBLIC_FINAL_NAMES")
        with reopened.fetch(_NAME) as fetched, fetched.view() as view:
            _require(view == _value(WRITES), "PUBLIC_FINAL_VALUE")
        progress.public_readback = True
        health = reopened.status()
        _require(health.state is VaultState.OPEN and health.entry_count == 1, "PUBLIC_FINAL_OPEN")
        _require(health.generation == WRITES + 1, "PUBLIC_FINAL_HEALTH_GENERATION")
        _require(_read_current(directory) == nonces.previous_raw, "PUBLIC_REOPEN_CHANGED_FILE")
        _check_managed_modes(directory)
        _require(len(nonces.index) == WRITES + 1, "INDEX_NONCE_COUNT")
        _require(len(nonces.entry) == WRITES, "ENTRY_NONCE_COUNT")
        _require(progress.physical_generations_checked == WRITES + 1, "RAW_OBSERVATION_COUNT")
        _source_binding()
    finally:
        shutil.rmtree(base)
    progress.stage = "COMPLETE"
    return {
        "status": "L6_NONCE_10000_PASS",
        "source_head": SOURCE_HEAD,
        "writes_returned": progress.writes_returned,
        "generations_checked": progress.physical_generations_checked,
        "authenticated_indexes": progress.authenticated_indexes,
        "first_generation": 1,
        "last_generation": WRITES + 1,
        "index_unique_nonces": len(nonces.index),
        "entry_unique_nonces": len(nonces.entry),
        "cross_domain_nonce_equality": "permitted; separate INDEX/ENTRY key domains",
        "public_reopen_readback": progress.public_readback,
        "scratch_private_cleanup": not base.exists(),
        "elapsed_ns": clock.monotonic_ns() - start,
        "actual_uid": os.getuid(),
        "source_pins_before_after": True,
    }


def main() -> int:
    progress = Progress()
    failed = False
    failure_type = ""
    failure_rule = ""
    result: dict[str, object] = {}
    try:
        result = _exercise(progress)
    except BaseException as error:  # noqa: BLE001 -- suppress traceback/locals; fixed metadata only.
        failed = True
        failure_type = type(error).__name__
        failure_rule = error.rule if isinstance(error, WitnessError) else "NATIVE_FAILURE"
    if failed:
        result = {
            "status": "L6_NONCE_10000_FAIL",
            "source_head": SOURCE_HEAD,
            "stage": progress.stage,
            "writes_returned": progress.writes_returned,
            "generations_checked": progress.physical_generations_checked,
            "authenticated_indexes": progress.authenticated_indexes,
            "failure_type": failure_type,
            "failure_rule": failure_rule,
            "accepted": False,
        }
    sys.stdout.write(json.dumps(result, sort_keys=True) + "\n")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
