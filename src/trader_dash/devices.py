"""L12 persistent portal device lifecycle over actual Linux private file custody.

The retained L0 kernel owns policy; private modules keep only digests and exact
file identities. Issuing/exchanging codes authenticates no external operator.
Portal-only socket, HTTPS request/TLS/Core adapters and production composition
remain absent. Ordinary-uid owned stores are Linux mechanics DATA, not uid1002
approval. Fixed-path production factories require the actual portal uid/gid.
"""

from __future__ import annotations

import hmac
import os
import sys
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import TYPE_CHECKING, Final, Self

from trader_dash._device_files import (
    _STATE_NAME,
    CustodyBusyError,
    CustodyHeldError,
    _DeviceFiles,
)
from trader_dash._device_sources import _native_sources, _SourceChangedError
from trader_dash._device_state import (
    _csrf_digest,
    _Device,
    _digest,
    _integer,
    _require,
    _Snapshot,
    _State,
)
from trader_domain.clock import NS_PER_MS
from trader_domain.portal_devices import (
    DEFAULT_DEVICE_POLICY,
    DEVICE_TOKEN_BYTES,
    MAX_MS,
    PAIR_CODE_BYTES,
    DevicePolicy,
    DeviceRecord,
    DeviceStatus,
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
    from collections.abc import Callable

    from trader_domain.clock import Clock

__all__ = (
    "PORTAL_UID",
    "CustodyBusyError",
    "CustodyHeldError",
    "DeviceCredentials",
    "DeviceCustody",
    "DeviceLimitRefusedError",
    "IssuedPairing",
    "PairingRefusedError",
    "create_portal_devices",
    "open_portal_devices",
)

PORTAL_UID: Final = 1002


_PRODUCTION_DIRECTORY: Final = Path("/data/portal")


_NATIVE_RANDOM: Final = os.urandom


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


class DeviceCustody(_DeviceFiles):
    """Current hash-only persistent lifecycle owner; no external operator authority."""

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

    def _now(self) -> int:
        sources = self._sources
        sources.check(self._clock, self._random_bytes)
        try:
            value = sources.read_clock()
        except BaseException as error:
            self._after_source_call(sources, error)
            raise
        self._after_source_call(sources, None)
        _require(condition=type(value) is int and value >= 0)
        now = _integer(value // NS_PER_MS)
        _require(condition=self._last_ms is None or now >= self._last_ms)
        self._last_ms = now
        return now

    def _random(self, count: int) -> bytes:
        sources = self._sources
        sources.check(self._clock, self._random_bytes)
        try:
            raw = sources.read_random(count)
        except BaseException as error:
            self._after_source_call(sources, error)
            raise
        self._after_source_call(sources, None)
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


def _production(clock: Clock) -> None:
    if (
        sys.platform != "linux"
        or os.getresuid() != (PORTAL_UID,) * 3
        or os.getresgid() != (PORTAL_UID,) * 3
    ):
        raise CustodyHeldError("PORTAL_UID_1002_REQUIRED")
    try:
        _native_sources(clock, _NATIVE_RANDOM)
    except _SourceChangedError:
        raise CustodyHeldError("PORTAL_NATIVE_SOURCES_REQUIRED") from None


def create_portal_devices(
    clock: Clock, policy: DevicePolicy = DEFAULT_DEVICE_POLICY
) -> DeviceCustody:
    """Native fixed-path initialization; this method authenticates no deploy operator."""
    _production(clock)
    return DeviceCustody.create_owned(_PRODUCTION_DIRECTORY, clock, policy)


def open_portal_devices(
    clock: Clock, policy: DevicePolicy = DEFAULT_DEVICE_POLICY
) -> DeviceCustody:
    """Native fixed-path existing-state open; HTTP/pair-socket composition is absent."""
    _production(clock)
    return DeviceCustody.open_owned(_PRODUCTION_DIRECTORY, clock, policy)
