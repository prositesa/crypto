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
from typing import TYPE_CHECKING, Final, Protocol, Self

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
from trader_domain.ollama_settings_session import SettingsPairingEnvelope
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
from trader_domain.promotion_pairing import NativePairingSnapshot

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
    "PromotionRevocationTicket",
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


@dataclass(frozen=True, slots=True)
class PromotionRevocationTicket:
    """Original durable pending revision; DATA only, never a drain acknowledgement."""

    device_digest: str
    custody_revision: int
    changed: bool


class OriginalPromotionDrain(Protocol):
    def require_drained(self, ticket: PromotionRevocationTicket) -> None:
        """Re-enter the actual native Core ACK exchange, never a browser/boolean grant."""
        ...


@dataclass(frozen=True, slots=True)
class PromotionRotationTicket:
    """Original pending cutoff; no raw CSRF or successful drain is represented."""

    device_digest: str
    custody_revision: int


class OriginalRotationDrain(Protocol):
    def require_drained(self, ticket: PromotionRotationTicket) -> None:
        """Local completed-ACK/deadline recheck only; no I/O or renewed deadline.

        Custody calls this again inside its original guard at the write cut.
        Native exchange and cleanup must already be physically complete.
        """
        ...


class DeviceCustody(_DeviceFiles):
    """Current hash-only persistent lifecycle owner; no external operator authority."""

    @property
    def clock(self) -> Clock:
        """The original owner's clock, not a caller-supplied freshness verdict."""
        self._current()
        return self._clock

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
            if snapshot.state.promotion_current_source:
                ticket = self._begin_promotion_rotation(snapshot, digest)
                if ticket is not None:
                    raise CustodyHeldError("PROMOTION_ROTATION_DRAIN_REQUIRED")
                return None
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

    def enable_promotion_current_source(self) -> None:
        """Explicit original issuer composition only; never enabled by a POST."""
        with self._guard():
            snapshot = self._load()
            if not snapshot.state.promotion_fencing:
                raise CustodyHeldError("PROMOTION_REVOCATION_ADAPTER_REQUIRED")
            if not snapshot.state.promotion_current_source:
                self._commit(
                    snapshot, replace(self._next(snapshot.state), promotion_current_source=True)
                )

    def promotion_pairing(self, token: str) -> NativePairingSnapshot | None:
        """Read the original immutable lifetime fields; DATA until native binding."""
        try:
            digest = token_digest(token)
        except ValueError:
            return None
        with self._guard():
            snapshot = self._load()
            now = self._now()
            found = self._active(snapshot.state, digest, now)
            if (
                not snapshot.state.promotion_current_source
                or found is None
                or found.promotion_rotation_revision is not None
            ):
                return None
            return NativePairingSnapshot(
                record=found.record,
                policy=snapshot.state.policy,
                custody_revision=snapshot.state.revision,
                observed_ms=now,
            )

    def settings_pairing(self, token: str) -> SettingsPairingEnvelope | None:
        """Original device facts for SETTINGS only, never a PROMO admission.

        The existing reducing adapter must already own revocation and rotation.
        Its persistent mode/debt is shared by every original custody object.
        The actual HTTP issuer separately authenticates this same POST and binds
        these facts to Core's one nonce/body/session before any FULL.
        """
        try:
            digest = token_digest(token)
        except ValueError:
            return None
        with self._guard():
            snapshot = self._load()
            now = self._now()
            found = self._active(snapshot.state, digest, now)
            if (
                not snapshot.state.promotion_fencing
                or not snapshot.state.promotion_current_source
                or found is None
                or found.promotion_rotation_revision is not None
            ):
                return None
            return SettingsPairingEnvelope(
                purpose="SETTINGS",
                method="POST",
                record=found.record,
                policy=snapshot.state.policy,
                custody_revision=snapshot.state.revision,
                observed_ms=now,
            )

    def _begin_promotion_rotation(
        self, snapshot: _Snapshot, digest: str
    ) -> PromotionRotationTicket | None:
        if not snapshot.state.promotion_current_source:
            raise CustodyHeldError("PROMOTION_CURRENT_SOURCE_REQUIRED")
        found = self._active(snapshot.state, digest, self._now())
        if found is None:
            return None
        revision = found.promotion_rotation_revision
        if revision is None:
            state = self._next(snapshot.state)
            revision = state.revision
            changed = replace(found, promotion_rotation_revision=revision)
            devices = tuple(changed if device is found else device for device in state.devices)
            self._commit(snapshot, replace(state, devices=devices))
        return PromotionRotationTicket(digest, revision)

    def begin_promotion_rotation(self, token: str) -> PromotionRotationTicket | None:
        try:
            digest = token_digest(token)
        except ValueError:
            return None
        with self._guard():
            return self._begin_promotion_rotation(self._load(), digest)

    def finish_promotion_rotation(
        self, token: str, ticket: PromotionRotationTicket, source: OriginalRotationDrain
    ) -> str:
        source.require_drained(ticket)  # Native I/O has already ended, outside the file guard.
        digest = token_digest(token)
        with self._guard():
            snapshot = self._load()
            found = self._active(snapshot.state, digest, self._now())
            if (
                not snapshot.state.promotion_current_source
                or found is None
                or digest != ticket.device_digest
                or found.promotion_rotation_revision != ticket.custody_revision
            ):
                raise CustodyHeldError("PROMOTION_ROTATION_SOURCE_CHANGED")
            # Generate only after ACK and original current-device recheck. Raw
            # material is never retained in a ticket, pending file or native frame.
            csrf = device_token_from_bytes(self._random(DEVICE_TOKEN_BYTES))
            changed = replace(
                found, csrf_digest=_csrf_digest(csrf), promotion_rotation_revision=None
            )
            devices = tuple(
                changed if device is found else device for device in snapshot.state.devices
            )
            source.require_drained(ticket)  # Local live ACK/deadline check at the actual write cut.
            self._commit(snapshot, replace(self._next(snapshot.state), devices=devices))
            return csrf

    def pending_promotion_rotations(self) -> tuple[PromotionRotationTicket, ...]:
        with self._guard():
            return tuple(
                PromotionRotationTicket(
                    device.record.token_digest, device.promotion_rotation_revision
                )
                for device in self._load().state.devices
                if device.promotion_rotation_revision is not None
            )

    def revoke(self, digest: str) -> bool:
        """Persist the block; fenced custody never returns success before native drain.

        Every original synchronous entry shares the durable mode/debt, including
        objects opened before another process enabled it. Async adapters finish
        the pending ticket outside this file guard. Legacy v1 custody is unchanged.
        """
        try:
            digest = _digest(digest)
        except ValueError:
            return False
        with self._guard():
            snapshot = self._load()
            if snapshot.state.promotion_fencing:
                ticket = self._begin_promotion_revocation(snapshot, digest)
                if ticket is not None:
                    raise CustodyHeldError("PROMOTION_REVOCATION_DRAIN_REQUIRED")
                return False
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

    def enable_promotion_fencing(self) -> None:
        """One-way original custody mode, persisted before a native PROMO issuer is used."""
        with self._guard():
            snapshot = self._load()
            if snapshot.state.promotion_fencing:
                return
            state = self._next(snapshot.state)
            devices = tuple(
                replace(device, promotion_revocation_revision=state.revision)
                if device.record.revoked
                else device
                for device in state.devices
            )
            self._commit(snapshot, replace(state, devices=devices, promotion_fencing=True))

    def _begin_promotion_revocation(
        self, snapshot: _Snapshot, digest: str
    ) -> PromotionRevocationTicket | None:
        for device in snapshot.state.devices:
            if not hmac.compare_digest(device.record.token_digest, digest):
                continue
            if device.record.revoked:
                revision = device.promotion_revocation_revision
                return (
                    None
                    if revision is None
                    else PromotionRevocationTicket(digest, revision, changed=False)
                )
            state = self._next(snapshot.state)
            changed = replace(
                device,
                record=replace(device.record, revoked=True),
                promotion_revocation_revision=state.revision,
                promotion_rotation_revision=None,
            )
            devices = tuple(
                changed if existing is device else existing for existing in state.devices
            )
            self._commit(snapshot, replace(state, devices=devices))
            return PromotionRevocationTicket(digest, state.revision, changed=True)
        return None

    def begin_promotion_revocation(self, digest: str) -> PromotionRevocationTicket | None:
        digest = _digest(digest)
        with self._guard():
            snapshot = self._load()
            if not snapshot.state.promotion_fencing:
                raise CustodyHeldError("PROMOTION_FENCING_REQUIRED")
            return self._begin_promotion_revocation(snapshot, digest)

    def finish_promotion_revocation(
        self, ticket: PromotionRevocationTicket, source: OriginalPromotionDrain
    ) -> bool:
        # Native transport/peer/deadline checks happen before the custody lock.
        source.require_drained(ticket)
        digest = _digest(ticket.device_digest)
        with self._guard():
            snapshot = self._load()
            found = next(
                (
                    device
                    for device in snapshot.state.devices
                    if hmac.compare_digest(device.record.token_digest, digest)
                ),
                None,
            )
            if not snapshot.state.promotion_fencing or found is None or not found.record.revoked:
                raise CustodyHeldError("PROMOTION_REVOCATION_SOURCE_CHANGED")
            if found.promotion_revocation_revision is None:
                return False  # Another actual ACK already finished this same monotone block.
            if found.promotion_revocation_revision != ticket.custody_revision:
                raise CustodyHeldError("PROMOTION_REVOCATION_SOURCE_CHANGED")
            cleared = replace(found, promotion_revocation_revision=None)
            devices = tuple(
                cleared if device is found else device for device in snapshot.state.devices
            )
            self._commit(snapshot, replace(self._next(snapshot.state), devices=devices))
        return ticket.changed

    def pending_promotion_revocations(self) -> tuple[PromotionRevocationTicket, ...]:
        """Durable visible debt, including after native custody reopen."""
        with self._guard():
            return tuple(
                PromotionRevocationTicket(
                    device.record.token_digest, device.promotion_revocation_revision, changed=False
                )
                for device in self._load().state.devices
                if device.promotion_revocation_revision is not None
            )

    def promotion_fencing_enabled(self) -> bool:
        with self._guard():
            return self._load().state.promotion_fencing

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
