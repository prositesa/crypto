"""L12 Linux device custody, without an HTTP or external-operator authenticator.

The retained L0 kernel owns pairing/lockout/device policy. This adapter keeps its
hash-only state under an actual private directory, serializes it with flock and
rechecks the held descriptors against their current names on every consumption.
Issuing/exchanging a code here does not authenticate the caller of a future pair
socket or HTTPS route. Those adapters and the production service remain absent.

``create_owned``/``open_owned`` exercise Linux mechanics as the actual process
owner; they are not production peer proof. The fixed-path production factories
add the actual uid/gid1002 requirement. They never accept a caller's uid claim.
"""

from __future__ import annotations

import fcntl
import hashlib
import hmac
import json
import os
import stat
import sys
import threading
from contextlib import contextmanager
from dataclasses import asdict, dataclass, field, replace
from pathlib import Path
from typing import TYPE_CHECKING, Final, Self, cast

from trader_domain.canonical_json import loads_strict
from trader_domain.clock import NS_PER_MS
from trader_domain.portal_devices import (
    DEFAULT_DEVICE_POLICY,
    DEVICE_TOKEN_BYTES,
    MAX_MS,
    PAIR_CODE_BYTES,
    DevicePolicy,
    DeviceRecord,
    DeviceStatus,
    PairingState,
    PairOutcome,
    admit_new_device,
    attempt,
    code_digest,
    device_status,
    device_token_from_bytes,
    issue_pairing,
    pair_code_from_bytes,
    token_digest,
)

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator
    from types import TracebackType

    from trader_domain.clock import Clock

PORTAL_UID: Final = 1002
_PRODUCTION_DIRECTORY: Final = Path("/data/portal")
_DIRECTORY_MODE: Final = 0o700
_FILE_MODE: Final = 0o600
_STATE_NAME: Final = "devices.json"
_LOCK_NAME: Final = "devices.lock"
_NEXT_NAME: Final = "devices.next"
_VERSION: Final = 1
_STATE_BYTES: Final = 1_048_576
"""Engineering input bound, not a replacement for the retained device policy."""
_READ_BYTES: Final = 65_536
_DIGEST_LENGTH: Final = 64
_HEX: Final = frozenset("0123456789abcdef")
_NATIVE_RANDOM: Final = os.urandom
_STATE_FIELDS: Final = frozenset({"version", "revision", "policy", "pairing", "devices"})
_PAIR_FIELDS: Final = frozenset(
    {"code_digest", "issued_ms", "consumed", "failures", "lockout_until_ms"}
)
_DEVICE_FIELDS: Final = frozenset(
    {"token_digest", "paired_ms", "last_seen_ms", "revoked", "csrf_digest"}
)
_POLICY_FIELDS: Final = frozenset(
    {
        "pair_code_ttl_ms",
        "pair_max_failures",
        "pair_lockout_ms",
        "device_idle_ms",
        "device_max_ms",
        "max_devices",
    }
)


class CustodyHeldError(RuntimeError):
    """No custody/authentication result may be used; error text has no raw material."""


class CustodyBusyError(CustodyHeldError):
    """Another actual custody operation owns the lock; no operation was attempted."""


class PairingRefusedError(RuntimeError):
    """A retained-kernel refusal, or no issued code; never the presented code."""

    def __init__(self, outcome: PairOutcome | None) -> None:
        self.outcome = outcome
        super().__init__("PAIR_UNAVAILABLE" if outcome is None else outcome.value)


class DeviceLimitRefusedError(RuntimeError):
    """The retained admission cap refused a device; no existing device was evicted."""


@dataclass(frozen=True, slots=True)
class IssuedPairing:
    """Immediate private reply only; it authenticates no external operator."""

    code: str = field(repr=False)
    issued_ms: int
    expires_ms: int


@dataclass(frozen=True, slots=True)
class DeviceCredentials:
    """Immediate private pairing reply; only digests enter durable state."""

    token: str = field(repr=False)
    csrf: str = field(repr=False)


@dataclass(frozen=True, slots=True)
class _Device:
    record: DeviceRecord
    csrf_digest: str


@dataclass(frozen=True, slots=True)
class _State:
    revision: int
    policy: DevicePolicy
    pairing: PairingState | None
    devices: tuple[_Device, ...]


@dataclass(frozen=True, slots=True)
class _Snapshot:
    state: _State
    identity: tuple[int, ...]


@dataclass(frozen=True, slots=True)
class _Anchor:
    path: Path
    descriptor: int
    identity: tuple[int, ...]


def _require(*, condition: bool) -> None:
    if not condition:
        raise ValueError("CUSTODY_INVARIANT")


def _mapping(value: object, names: frozenset[str]) -> dict[str, object]:
    _require(condition=type(value) is dict)
    result = cast("dict[str, object]", value)
    _require(condition=set(result) == names)
    return result


def _integer(value: object) -> int:
    _require(condition=type(value) is int)
    result = cast("int", value)
    _require(condition=0 <= result <= MAX_MS)
    return result


def _flag(value: object) -> bool:
    _require(condition=type(value) is bool)
    return cast("bool", value)


def _digest(value: object) -> str:
    _require(condition=type(value) is str)
    result = cast("str", value)
    _require(condition=len(result) == _DIGEST_LENGTH and set(result) <= _HEX)
    return result


def _policy(value: object) -> DevicePolicy:
    row = _mapping(value, _POLICY_FIELDS)
    return DevicePolicy(
        pair_code_ttl_ms=_integer(row["pair_code_ttl_ms"]),
        pair_max_failures=_integer(row["pair_max_failures"]),
        pair_lockout_ms=_integer(row["pair_lockout_ms"]),
        device_idle_ms=_integer(row["device_idle_ms"]),
        device_max_ms=_integer(row["device_max_ms"]),
        max_devices=_integer(row["max_devices"]),
    )


def _pairing(value: object) -> PairingState | None:
    if value is None:
        return None
    row = _mapping(value, _PAIR_FIELDS)
    return PairingState(
        code_digest=_digest(row["code_digest"]),
        issued_ms=_integer(row["issued_ms"]),
        consumed=_flag(row["consumed"]),
        failures=_integer(row["failures"]),
        lockout_until_ms=_integer(row["lockout_until_ms"]),
    )


def _device(value: object) -> _Device:
    row = _mapping(value, _DEVICE_FIELDS)
    return _Device(
        DeviceRecord(
            token_digest=_digest(row["token_digest"]),
            paired_ms=_integer(row["paired_ms"]),
            last_seen_ms=_integer(row["last_seen_ms"]),
            revoked=_flag(row["revoked"]),
        ),
        _digest(row["csrf_digest"]),
    )


def _decode(raw: bytes) -> _State:
    _require(condition=0 < len(raw) <= _STATE_BYTES)
    row = _mapping(loads_strict(raw), _STATE_FIELDS)
    _require(condition=type(row["version"]) is int and row["version"] == _VERSION)
    values = row["devices"]
    _require(condition=type(values) is list)
    devices = tuple(_device(value) for value in cast("list[object]", values))
    _require(condition=len({device.record.token_digest for device in devices}) == len(devices))
    return _State(
        _integer(row["revision"]), _policy(row["policy"]), _pairing(row["pairing"]), devices
    )


def _encode(state: _State) -> bytes:
    document = {
        "version": _VERSION,
        "revision": state.revision,
        "policy": asdict(state.policy),
        "pairing": None if state.pairing is None else asdict(state.pairing),
        "devices": [
            {**asdict(device.record), "csrf_digest": device.csrf_digest} for device in state.devices
        ],
    }
    return (json.dumps(document, sort_keys=True, separators=(",", ":")) + "\n").encode("utf-8")


def _directory_identity(info: os.stat_result) -> tuple[int, ...]:
    _require(condition=stat.S_ISDIR(info.st_mode))
    return info.st_dev, info.st_ino, info.st_mode, info.st_uid, info.st_gid


def _file_identity(info: os.stat_result, uid: int, gid: int) -> tuple[int, ...]:
    _require(
        condition=stat.S_ISREG(info.st_mode)
        and stat.S_IMODE(info.st_mode) == _FILE_MODE
        and info.st_nlink == 1
        and (info.st_uid, info.st_gid) == (uid, gid)
        and info.st_size <= _STATE_BYTES
    )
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


def _directory_flags() -> int:
    return os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC | os.O_NONBLOCK


def _read_flags() -> int:
    return os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC | os.O_NONBLOCK


def _anchors(directory: object) -> tuple[_Anchor, ...]:
    if not isinstance(directory, Path):
        raise ValueError("CUSTODY_PATH_REQUIRED")
    _require(condition=directory.is_absolute() and ".." not in directory.parts)
    result: list[_Anchor] = []
    descriptors: list[int] = []
    try:
        path = Path("/")
        opened = os.open(path, _directory_flags())
        descriptors.append(opened)
        result.append(_Anchor(path, opened, _directory_identity(os.fstat(opened))))
        for part in directory.parts[1:]:
            opened = os.open(part, _directory_flags(), dir_fd=result[-1].descriptor)
            descriptors.append(opened)
            path /= part
            result.append(_Anchor(path, opened, _directory_identity(os.fstat(opened))))
        return tuple(result)
    except BaseException as error:
        _close_failed_open(tuple(reversed(descriptors)), error)
        raise


def _close_failed_open(descriptors: tuple[int, ...], original: BaseException) -> None:
    for descriptor in descriptors:
        try:
            os.close(descriptor)
        except OSError:
            original.add_note("CUSTODY_FAILED_OPEN_CLOSE_HOLD")


def _close_original(descriptor: int, identity: tuple[int, ...]) -> bool:
    try:
        info = os.fstat(descriptor)
        _require(condition=(info.st_dev, info.st_ino) == identity[:2])
        os.close(descriptor)
    except (OSError, ValueError):
        return False
    return True


def _read_all(descriptor: int) -> bytes:
    chunks: list[bytes] = []
    remaining = _STATE_BYTES + 1
    while remaining:
        raw = os.read(descriptor, min(remaining, _READ_BYTES))
        if not raw:
            break
        chunks.append(raw)
        remaining -= len(raw)
    result = b"".join(chunks)
    _require(condition=len(result) <= _STATE_BYTES)
    return result


def _write_all(descriptor: int, raw: bytes) -> None:
    offset = 0
    while offset < len(raw):
        written = os.write(descriptor, raw[offset:])
        _require(condition=written > 0)
        offset += written


def _csrf_digest(token: str) -> str:
    # Same canonical opaque encoding as a device token, a separate digest domain.
    token_digest(token)
    return hashlib.sha256(b"portal.csrf.v1\x00" + token.encode("ascii")).hexdigest()


class DeviceCustody:
    """Hash-only persistent owner; possession checks are always current file reads."""

    def __init__(
        self,
        directory: Path,
        clock: Clock,
        policy: DevicePolicy,
        random_bytes: Callable[[int], bytes],
        *,
        create_lock: bool,
    ) -> None:
        if sys.platform != "linux":
            raise CustodyHeldError("LINUX_CUSTODY_REQUIRED")
        self._uids, self._gids = os.getresuid(), os.getresgid()
        self._uid, self._gid = os.geteuid(), os.getegid()
        _require(condition=self._uids == (self._uid,) * 3 and self._gids == (self._gid,) * 3)
        _require(condition=type(policy) is DevicePolicy)
        self._policy = _policy(asdict(policy))
        self._clock, self._random_bytes = clock, random_bytes
        self._last_ms: int | None = None
        self._mutex = threading.Lock()
        self._closed = self._failed = False
        self._anchors = _anchors(directory)
        self._root = self._anchors[-1].descriptor
        self._lock = -1
        try:
            info = os.fstat(self._root)
            _require(
                condition=(info.st_uid, info.st_gid) == (self._uid, self._gid)
                and stat.S_IMODE(info.st_mode) == _DIRECTORY_MODE
            )
            flags = os.O_RDWR | os.O_NOFOLLOW | os.O_CLOEXEC | os.O_NONBLOCK
            if create_lock:
                flags |= os.O_CREAT | os.O_EXCL
            self._lock = os.open(_LOCK_NAME, flags, _FILE_MODE, dir_fd=self._root)
            if create_lock:
                os.fchmod(self._lock, _FILE_MODE)
                os.fsync(self._lock)
                os.fsync(self._root)
            self._lock_identity = self._file(os.fstat(self._lock))
            _require(condition=os.fstat(self._lock).st_size == 0)
            self._current()
        except BaseException as error:
            opened = (self._lock,) if self._lock >= 0 else ()
            _close_failed_open(
                (*opened, *(anchor.descriptor for anchor in reversed(self._anchors))), error
            )
            raise

    @classmethod
    def _owned(
        cls,
        directory: Path,
        clock: Clock,
        policy: DevicePolicy,
        random_bytes: Callable[[int], bytes],
        *,
        create_lock: bool,
    ) -> DeviceCustody:
        try:
            return cls(directory, clock, policy, random_bytes, create_lock=create_lock)
        except (OSError, ValueError, TypeError):
            raise CustodyHeldError("CUSTODY_OPEN_HOLD") from None

    @classmethod
    def create_owned(
        cls,
        directory: Path,
        clock: Clock,
        policy: DevicePolicy = DEFAULT_DEVICE_POLICY,
        *,
        random_bytes: Callable[[int], bytes] = _NATIVE_RANDOM,
    ) -> DeviceCustody:
        """Initialize once in an existing private directory, as the real current uid.

        A prior lock, state or interrupted temporary file refuses initialization;
        this is not recovery and never resets a previous code or global lockout.
        """
        store = cls._owned(directory, clock, policy, random_bytes, create_lock=True)
        return cls._finish(store, fresh=True)

    @classmethod
    def open_owned(
        cls,
        directory: Path,
        clock: Clock,
        policy: DevicePolicy = DEFAULT_DEVICE_POLICY,
        *,
        random_bytes: Callable[[int], bytes] = _NATIVE_RANDOM,
    ) -> DeviceCustody:
        """Open existing exact custody; a missing state is never an empty database."""
        store = cls._owned(directory, clock, policy, random_bytes, create_lock=False)
        return cls._finish(store, fresh=False)

    def _finish(self, *, fresh: bool) -> Self:
        try:
            with self._guard():
                if fresh:
                    self._absent(_STATE_NAME)
                    self._commit(None, _State(0, self._policy, None, ()))
                else:
                    self._load()
        except BaseException as error:
            self._close_after_error(error)
            raise
        else:
            return self

    def _file(self, info: os.stat_result) -> tuple[int, ...]:
        return _file_identity(info, self._uid, self._gid)

    def _current(self) -> None:
        if self._closed or self._failed:
            raise CustodyHeldError("CUSTODY_HELD_OR_CLOSED")
        _require(condition=os.getresuid() == self._uids and os.getresgid() == self._gids)
        for anchor in self._anchors:
            _require(
                condition=_directory_identity(os.fstat(anchor.descriptor))
                == _directory_identity(anchor.path.lstat())
                == anchor.identity
            )
        _require(
            condition=self._file(os.fstat(self._lock))
            == self._file(os.stat(_LOCK_NAME, dir_fd=self._root, follow_symlinks=False))
            == self._lock_identity
        )

    @contextmanager
    def _guard(self) -> Iterator[None]:
        if not self._mutex.acquire(blocking=False):
            raise CustodyBusyError("CUSTODY_BUSY")
        locked = False
        try:
            self._current()
            try:
                fcntl.flock(self._lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                raise CustodyBusyError("CUSTODY_BUSY") from None
            locked = True
            self._current()
            self._absent(_NEXT_NAME)
            yield
            self._current()
        except CustodyBusyError:
            raise
        except (OSError, ValueError, TypeError):
            self._failed = True
            raise CustodyHeldError("CUSTODY_HOLD") from None
        finally:
            active = sys.exception()
            try:
                if locked:
                    _require(condition=self._file(os.fstat(self._lock)) == self._lock_identity)
                    fcntl.flock(self._lock, fcntl.LOCK_UN)
            except (OSError, ValueError, CustodyHeldError):
                self._failed = True
                if active is None:
                    raise CustodyHeldError("CUSTODY_RELEASE_HOLD") from None
            finally:
                self._mutex.release()

    def _absent(self, name: str) -> None:
        try:
            os.stat(name, dir_fd=self._root, follow_symlinks=False)
        except FileNotFoundError:
            return
        raise ValueError("CUSTODY_UNEXPECTED_FILE")

    def _load(self) -> _Snapshot:
        self._current()
        descriptor = os.open(_STATE_NAME, _read_flags(), dir_fd=self._root)
        try:
            identity = self._file(os.fstat(descriptor))
            raw = _read_all(descriptor)
            _require(
                condition=self._file(os.fstat(descriptor))
                == self._file(os.stat(_STATE_NAME, dir_fd=self._root, follow_symlinks=False))
                == identity
            )
            state = _decode(raw)
            _require(condition=state.policy == self._policy and _encode(state) == raw)
            self._current()
            return _Snapshot(state, identity)
        finally:
            os.close(descriptor)

    def _target(self, snapshot: _Snapshot | None) -> None:
        if snapshot is None:
            self._absent(_STATE_NAME)
        else:
            _require(
                condition=self._file(os.stat(_STATE_NAME, dir_fd=self._root, follow_symlinks=False))
                == snapshot.identity
            )

    def _commit(self, snapshot: _Snapshot | None, state: _State) -> None:
        raw = _encode(state)
        _require(condition=_decode(raw) == state)
        self._current()
        self._target(snapshot)
        descriptor = os.open(
            _NEXT_NAME,
            os.O_RDWR | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC | os.O_NONBLOCK,
            _FILE_MODE,
            dir_fd=self._root,
        )
        try:
            os.fchmod(descriptor, _FILE_MODE)
            self._file(os.fstat(descriptor))
            _write_all(descriptor, raw)
            os.fsync(descriptor)
            identity = self._file(os.fstat(descriptor))
            os.lseek(descriptor, 0, os.SEEK_SET)
            _require(condition=_read_all(descriptor) == raw)
            _require(
                condition=self._file(os.fstat(descriptor))
                == self._file(os.stat(_NEXT_NAME, dir_fd=self._root, follow_symlinks=False))
                == identity
            )
            self._current()
            self._target(snapshot)
            os.replace(_NEXT_NAME, _STATE_NAME, src_dir_fd=self._root, dst_dir_fd=self._root)
            _require(
                condition=self._file(os.fstat(descriptor))
                == self._file(os.stat(_STATE_NAME, dir_fd=self._root, follow_symlinks=False))
            )
            os.fsync(self._root)
            self._current()
        finally:
            os.close(descriptor)

    def _now(self) -> int:
        value = self._clock.now_utc_ns()
        _require(condition=type(value) is int and value >= 0)
        now = _integer(value // NS_PER_MS)
        _require(condition=self._last_ms is None or now >= self._last_ms)
        self._last_ms = now
        return now

    def _random(self, count: int) -> bytes:
        raw = self._random_bytes(count)
        _require(condition=type(raw) is bytes and len(raw) == count)
        return raw

    @staticmethod
    def _next(state: _State) -> _State:
        return replace(state, revision=_integer(state.revision + 1))

    def issue_pairing(self) -> IssuedPairing:
        """Create a private one-use code; external operator authentication is absent."""
        with self._guard():
            snapshot = self._load()
            now = self._now()
            code = pair_code_from_bytes(self._random(PAIR_CODE_BYTES))
            pairing = issue_pairing(code_digest(code), now, snapshot.state.pairing)
            self._commit(snapshot, replace(self._next(snapshot.state), pairing=pairing))
            return IssuedPairing(code, now, min(now + self._policy.pair_code_ttl_ms, MAX_MS))

    def _pair_state(self, snapshot: _Snapshot, presented: object, now: int) -> _State:
        previous = snapshot.state.pairing
        if previous is None:
            raise PairingRefusedError(None)
        result = attempt(previous, presented, now, self._policy)
        state = replace(self._next(snapshot.state), pairing=result.state)
        if result.outcome is not PairOutcome.ACCEPTED:
            if result.state != previous:
                self._commit(snapshot, state)
            raise PairingRefusedError(result.outcome)
        return state

    def pair(self, presented: object) -> DeviceCredentials:
        """Exchange one code once; the caller's route/operator is not authenticated here."""
        with self._guard():
            snapshot = self._load()
            now = self._now()
            state = self._pair_state(snapshot, presented, now)
            count = sum(
                device_status(device.record, now, self._policy) is DeviceStatus.ACTIVE
                for device in state.devices
            )
            if not admit_new_device(count, self._policy):
                # A correct one-use code is consumed even when no device can be
                # admitted. It cannot become a second grant after later revocation.
                self._commit(snapshot, state)
                raise DeviceLimitRefusedError("DEVICE_LIMIT")
            token = device_token_from_bytes(self._random(DEVICE_TOKEN_BYTES))
            csrf = device_token_from_bytes(self._random(DEVICE_TOKEN_BYTES))
            digest = token_digest(token)
            _require(
                condition=all(device.record.token_digest != digest for device in state.devices)
            )
            device = _Device(DeviceRecord(digest, now, now), _csrf_digest(csrf))
            self._commit(snapshot, replace(state, devices=(*state.devices, device)))
            return DeviceCredentials(token, csrf)

    def _active(self, state: _State, digest: str, now: int) -> _Device | None:
        for device in state.devices:
            if hmac.compare_digest(device.record.token_digest, digest):
                return (
                    device
                    if device_status(device.record, now, self._policy) is DeviceStatus.ACTIVE
                    else None
                )
        return None

    def lookup(self, token: str) -> DeviceRecord | None:
        """Current possession/lifecycle lookup; never a cached paired or READY flag."""
        try:
            digest = token_digest(token)
        except ValueError:
            return None
        with self._guard():
            found = self._active(self._load().state, digest, self._now())
            return None if found is None else found.record

    def check_csrf(self, token: str, presented: str) -> bool:
        """Current device-bound hash comparison; HTTP Host/Origin admission is separate."""
        try:
            digest, csrf = token_digest(token), _csrf_digest(presented)
        except ValueError:
            return False
        with self._guard():
            found = self._active(self._load().state, digest, self._now())
            return found is not None and hmac.compare_digest(found.csrf_digest, csrf)

    def seen(self, token: str) -> DeviceRecord | None:
        """Refresh an active device only after the calling adapter admits its request."""
        try:
            digest = token_digest(token)
        except ValueError:
            return None
        with self._guard():
            snapshot = self._load()
            now = self._now()
            found = self._active(snapshot.state, digest, now)
            if found is None:
                return None
            record = replace(found.record, last_seen_ms=now)
            changed = replace(found, record=record)
            devices = tuple(
                changed if device is found else device for device in snapshot.state.devices
            )
            self._commit(snapshot, replace(self._next(snapshot.state), devices=devices))
            return record

    def rotate_csrf(self, token: str) -> str | None:
        """Replace a current device's hash and return raw material only to its private caller."""
        try:
            digest = token_digest(token)
        except ValueError:
            return None
        with self._guard():
            snapshot = self._load()
            found = self._active(snapshot.state, digest, self._now())
            if found is None:
                return None
            csrf = device_token_from_bytes(self._random(DEVICE_TOKEN_BYTES))
            changed = replace(found, csrf_digest=_csrf_digest(csrf))
            devices = tuple(
                changed if device is found else device for device in snapshot.state.devices
            )
            self._commit(snapshot, replace(self._next(snapshot.state), devices=devices))
            return csrf

    def revoke(self, digest: str) -> bool:
        """Persist revocation; operator authentication and SSE cancellation belong to adapters."""
        try:
            digest = _digest(digest)
        except ValueError:
            return False
        with self._guard():
            snapshot = self._load()
            devices = tuple(
                replace(device, record=replace(device.record, revoked=True))
                if hmac.compare_digest(device.record.token_digest, digest)
                else device
                for device in snapshot.state.devices
            )
            if devices == snapshot.state.devices:
                return False
            self._commit(snapshot, replace(self._next(snapshot.state), devices=devices))
            return True

    def records(self) -> tuple[DeviceRecord, ...]:
        """Current digest-only inventory; it grants no request or operator authority."""
        with self._guard():
            return tuple(device.record for device in self._load().state.devices)

    def revision(self) -> int:
        """Current durable lifecycle signal for a later SSE owner; no polling task is started."""
        with self._guard():
            return self._load().state.revision

    def close(self) -> None:
        """Close only this object's original descriptors; never remove persistent files."""
        if self._closed:
            return
        if not self._mutex.acquire(blocking=False):
            raise CustodyBusyError("CUSTODY_BUSY")
        try:
            self._closed = True
            failure = False
            originals = (
                (self._lock, self._lock_identity),
                *((a.descriptor, a.identity) for a in reversed(self._anchors)),
            )
            for descriptor, identity in originals:
                failure = not _close_original(descriptor, identity) or failure
            if failure:
                raise CustodyHeldError("CUSTODY_CLOSE_HOLD")
        finally:
            self._mutex.release()

    def _close_after_error(self, original: BaseException) -> None:
        try:
            self.close()
        except CustodyHeldError:
            original.add_note("CUSTODY_CLOSE_HOLD")

    def __enter__(self) -> Self:
        self._current()
        return self

    def __exit__(
        self,
        _kind: type[BaseException] | None,
        error: BaseException | None,
        _traceback: TracebackType | None,
    ) -> None:
        if error is None:
            self.close()
        else:
            self._close_after_error(error)


def _production() -> None:
    if (
        sys.platform != "linux"
        or os.getresuid() != (PORTAL_UID,) * 3
        or os.getresgid() != (PORTAL_UID,) * 3
    ):
        raise CustodyHeldError("PORTAL_UID_1002_REQUIRED")


def create_portal_devices(
    clock: Clock, policy: DevicePolicy = DEFAULT_DEVICE_POLICY
) -> DeviceCustody:
    """Native fixed-path initialization; this method authenticates no deploy operator."""
    _production()
    return DeviceCustody.create_owned(_PRODUCTION_DIRECTORY, clock, policy)


def open_portal_devices(
    clock: Clock, policy: DevicePolicy = DEFAULT_DEVICE_POLICY
) -> DeviceCustody:
    """Native fixed-path existing-state open; HTTP/pair-socket composition is absent."""
    _production()
    return DeviceCustody.open_owned(_PRODUCTION_DIRECTORY, clock, policy)
