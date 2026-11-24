# IMAGE standalone namespace; no Core or SafeBox package import.
# ruff: noqa: INP001
"""Root0 publication of the genuine ADV-12 pin table /data/sb/trust/pins.json (SI9 init step 0).

Owner documents: ROOT_SI9_KEY_OWNER_ABI_ACK a17c8d43 (Q4, Q7-Q10), supplement 1c5aa56b
"C5_complete_pins" (the existing canonical format 1 PinTable, no new envelope).

Only the explicit ``trader-safebox init`` client calls ``publish_pins``, as its step 0 and
before INIT_BASIS/INIT_INTENT: an unpublishable table writes neither. Inputs:

- sbgk: this start's actual DERIVE result (``adv12_keyowner.ensure_identity`` without
  generation), which already equals the immutable /data/sb/trust/sbgk.identity record.
- bench: the workshop Root's published /data/si-out/bench.identity on the planned si-out
  transport, read-only here. Under the current PA-1 identical uid maps it must be native Root
  custody: root:root 0444, single link, in root-owned directories without group/other write,
  on a read-only mount. A mapped 65534 owner (PA-2 content-only) is NOT provenance and HOLDs; a
  missing real bench identity HOLDs the init (never a fake, local or sbox-generated key).

The table is exactly the existing canonical format 1 bytes (sorted keys, compact, ASCII, NO
trailing LF): {"format":1,"pins":{"bench":{...},"sbgk":{...}},"seq":1}, both keys 64 lowerhex,
nonzero and distinct. It is published once as a root 0400 single-link record with no replace;
an identical existing table is a no-op, a different one freezes and stays byte-identical. Key
mode (PA-2) HOLDs: no row is appended, no seq bumped, no PA-2 offer counted (Q9).
"""

from __future__ import annotations

import json
import os
import stat
import sys
from contextlib import suppress
from pathlib import Path
from typing import TYPE_CHECKING, Any, Final

if TYPE_CHECKING:
    from types import ModuleType

ROOT_UID = 0
OVERFLOW_UID: Final = 65534
SI_OUT = Path("/data/si-out")
BENCH_IDENTITY: Final = "bench.identity"
PINS: Final = "pins.json"
PINS_LIMIT: Final = 16384
FIRST_SEQ: Final = 1
EXPORT_MODE: Final = 0o444
RECORD_MODE: Final = 0o400
TRUST_MODE: Final = 0o700

HELD_OPERATOR: Final = "HELD_PINS_OPERATOR_REFUSED"
HELD_KEY_MODE: Final = "HELD_KEY_MODE_UNQUALIFIED"
MISSING_BENCH: Final = "MISSING_BENCH_IDENTITY"
HELD_BENCH_PA2: Final = "HELD_BENCH_PA2_UNQUALIFIED"
HELD_BENCH_TRANSPORT: Final = "HELD_BENCH_TRANSPORT_REFUSED"
HELD_BENCH_CUSTODY: Final = "HELD_BENCH_CUSTODY_REFUSED"
HELD_PINS_DIFFER: Final = "HELD_PINS_DIFFER"
HELD_PINS_REFUSED: Final = "HELD_PINS_REFUSED"
FROZEN_KEY_CHANGED: Final = "FROZEN_KEY_CHANGED"
WORDS: Final = frozenset(
    {
        HELD_OPERATOR,
        HELD_KEY_MODE,
        MISSING_BENCH,
        HELD_BENCH_PA2,
        HELD_BENCH_TRANSPORT,
        HELD_BENCH_CUSTODY,
        HELD_PINS_DIFFER,
        HELD_PINS_REFUSED,
        FROZEN_KEY_CHANGED,
    }
)


class PinsHold(Exception):  # noqa: N818 -- A fixed HOLD word, not a programming error.
    """One fixed HOLD/FROZEN word; never a key, path or native error."""

    def __init__(self, word: str) -> None:
        if word not in WORDS:
            word = HELD_PINS_REFUSED
        super().__init__(word)
        self.word = word


def _key(value: object) -> bool:
    return (
        type(value) is str
        and len(value) == 64  # noqa: PLR2004 -- raw32 Ed25519 public, lowercase hex.
        and all(character in "0123456789abcdef" for character in value)
        and value != "0" * 64
    )


def pins_bytes(sbgk: str, bench: str, seq: int = FIRST_SEQ) -> bytes:
    """The exact canonical format 1 table of the two genuine ADV-12 rows (no trailing LF)."""
    if not _key(sbgk) or not _key(bench) or sbgk == bench or type(seq) is not int or seq < 0:
        raise PinsHold(HELD_PINS_REFUSED)
    table = {
        "format": 1,
        "pins": {
            "bench": {"container": "trader-workshop", "key": bench},
            "sbgk": {"container": "trader-sbox", "key": sbgk},
        },
        "seq": seq,
    }
    raw = json.dumps(
        table, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False
    ).encode("ascii")
    if len(raw) > PINS_LIMIT:
        raise PinsHold(HELD_PINS_REFUSED)
    return raw


def _snapshot(info: os.stat_result) -> tuple[int, ...]:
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


def _readonly(descriptor: int) -> bool:
    """The si-out reader mount is read-only in this container (Q4)."""
    return bool(os.fstatvfs(descriptor).f_flag & os.ST_RDONLY)


def _root_directory(parent: int | None, name: str | Path) -> int:
    """A root-owned directory without group/other write (no replace-capable writer)."""
    fd = os.open(name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=parent)
    info = os.fstat(fd)
    named = os.stat(name, dir_fd=parent, follow_symlinks=False)
    if (
        not stat.S_ISDIR(info.st_mode)
        or (info.st_uid, info.st_gid) != (ROOT_UID, ROOT_UID)
        or info.st_mode & 0o022
        or (info.st_dev, info.st_ino) != (named.st_dev, named.st_ino)
    ):
        os.close(fd)
        if OVERFLOW_UID in (info.st_uid, info.st_gid):
            raise PinsHold(HELD_BENCH_PA2)
        raise PinsHold(HELD_BENCH_TRANSPORT)
    return fd


def read_bench_identity(keyowner: ModuleType) -> str:
    """The workshop Root's published bench identity (PA-1 native Root custody only), else HOLD."""
    owned: list[int] = []
    try:
        return _bench(keyowner, owned)
    except OSError:
        raise PinsHold(HELD_BENCH_TRANSPORT) from None
    finally:
        for descriptor in reversed(owned):
            os.close(descriptor)


def _bench(keyowner: ModuleType, owned: list[int]) -> str:
    try:
        parent = _root_directory(None, SI_OUT.parent)
        owned.append(parent)
        directory = _root_directory(parent, SI_OUT.name)
        owned.append(directory)
    except FileNotFoundError:
        raise PinsHold(MISSING_BENCH) from None
    if not _readonly(directory):
        raise PinsHold(HELD_BENCH_TRANSPORT)
    raw = _bench_record(directory, keyowner.IDENTITY_LIMIT)
    try:
        return str(keyowner.parse_identity(raw, keyowner.owner("bench")))
    except keyowner.KeyOwnerHold:
        raise PinsHold(HELD_BENCH_CUSTODY) from None


def _bench_record(directory: int, limit: int) -> bytes:
    try:
        fd = os.open(
            BENCH_IDENTITY,
            os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC,
            dir_fd=directory,
        )
    except FileNotFoundError:
        raise PinsHold(MISSING_BENCH) from None
    try:
        info = os.fstat(fd)
        if OVERFLOW_UID in (info.st_uid, info.st_gid):
            raise PinsHold(HELD_BENCH_PA2)  # content-only, no native Root publisher identity
        if (
            not stat.S_ISREG(info.st_mode)
            or (info.st_uid, info.st_gid) != (ROOT_UID, ROOT_UID)
            or stat.S_IMODE(info.st_mode) != EXPORT_MODE
            or info.st_nlink != 1
            or not 0 < info.st_size <= limit
            or _snapshot(info)
            != _snapshot(os.stat(BENCH_IDENTITY, dir_fd=directory, follow_symlinks=False))
        ):
            raise PinsHold(HELD_BENCH_CUSTODY)
        raw = os.pread(fd, limit + 1, 0)
        if len(raw) != info.st_size or _snapshot(os.fstat(fd)) != _snapshot(info):
            raise PinsHold(HELD_BENCH_CUSTODY)
        return raw
    finally:
        os.close(fd)


def _existing(state: ModuleType, trust: int) -> bytes | None:
    try:
        fd = state._regular(trust, PINS, ROOT_UID, RECORD_MODE, single=True)  # noqa: SLF001 -- Same IMAGE owner.
    except FileNotFoundError:
        return None
    try:
        return bytes(state._read(fd, PINS_LIMIT))  # noqa: SLF001
    finally:
        os.close(fd)


def _compare(state: ModuleType, existing: bytes, raw: bytes, keys: dict[str, str]) -> None:
    """An existing table must be byte-identical; it is never replaced, appended or re-sequenced."""
    if existing == raw:
        return
    try:
        pins = state.parse_init_pins(existing)
    except ValueError:
        raise PinsHold(HELD_PINS_DIFFER) from None
    if {peer: pins[peer][1] for peer in keys} != keys:
        raise PinsHold(FROZEN_KEY_CHANGED)
    raise PinsHold(HELD_PINS_DIFFER)


def _publish(state: ModuleType, raw: bytes, keys: dict[str, str]) -> None:
    owned: list[int] = []
    try:
        mount = state._directory(state.MOUNT, ROOT_UID, 0o755)  # noqa: SLF001
        owned.append(mount)
        trust = state._existing_directory(mount, "trust", ROOT_UID, TRUST_MODE)  # noqa: SLF001
        owned.append(trust)
        existing = _existing(state, trust)
        if existing is None:
            with suppress(OSError, ValueError):
                state._immutable(trust, PINS, raw)  # noqa: SLF001 -- root 0400, no replace.
            existing = _existing(state, trust)  # a concurrent publication must be equal too
            if existing is None:
                raise PinsHold(HELD_PINS_REFUSED)
        _compare(state, existing, raw, keys)
        if _existing(state, trust) != raw:
            raise PinsHold(HELD_PINS_REFUSED)
    finally:
        for descriptor in reversed(owned):
            os.close(descriptor)


def publish_pins(
    k: Any,  # noqa: ANN401 -- Native kernel object handed to the sbgk owner probe.
    *,
    state: ModuleType,
    keyowner: ModuleType,
    peer_auth: str = "uid",
) -> bytes:
    """Explicit init step 0: publish (or hold the identical) genuine table; return its bytes.

    Any HOLD/FROZEN raises ``PinsHold`` (or the owner's ``KeyOwnerHold``) before INIT_BASIS or
    INIT_INTENT exist; the caller writes nothing else then.
    """
    if (
        sys.platform != "linux"
        or os.getresuid() != (0, 0, 0)
        or os.getresgid() != (0, 0, 0)
        or peer_auth not in {"uid", "key"}
    ):
        raise PinsHold(HELD_OPERATOR)
    if peer_auth != "uid":
        raise PinsHold(HELD_KEY_MODE)  # Q9: key mode needs every genuine PA-2 row first
    state._state_mount()  # noqa: SLF001 -- Exactly one read-write /data/sb before any IO.
    sbgk = keyowner.ensure_identity(k, state, "sbgk", generate=False)
    bench = read_bench_identity(keyowner)
    raw = pins_bytes(sbgk, bench)
    try:
        state.parse_init_pins(raw)  # the same closed complete parser the init holds
        _publish(state, raw, {"sbgk": sbgk, "bench": bench})
    except (OSError, ValueError):
        raise PinsHold(HELD_PINS_REFUSED) from None
    return raw
