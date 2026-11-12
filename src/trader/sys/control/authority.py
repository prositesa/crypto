"""P5 E16 AuthorityState: the LiveAuthorization (lva_) and the VenueAuthorization (vau_).

C-37 and D-15: there is no live_authorized column. AuthorityState takes no Store; it is built in
memory with ``live_authorized`` false in every process, and only this module sets it true.
AMENDMENT 3: the lva_ RECORD is durable (an audit history row, hash bound, so a forged or edited
record fails its hash), and after a restart it is re-activated only when the E13 start recovery
passed (``restore``); ``live_authorized`` itself is never persisted. AMENDMENT 4 (C12): the lva_
is GLOBAL consent and the vau_ is per venue; an account or key change voids only that venue's
vau_. AMENDMENT 5: core mints the lva_ from the safe box's consent record (``consent_id``), the
press carried the fresh package hash, and the record binds consent_id instead of a limit set.

Granting authority writes the audit row FIRST; an audit failure grants nothing. Removing authority
(a void, STOP LIVE, the emergency stop) takes effect FIRST, in memory, and is audited after; when
the audit cannot be written the row goes to the safety fallback and the lva_ is voided for the
audit failure as well, so STOP LIVE works with core.db unwritable (the safety exit). Keys: none,
authority is state, not configuration.

A void is DURABLE (AMENDMENT 3: only his new GO LIVE press clears it). Every control row carries
``at_utc_ns`` and a void row names the voided lva_ and its consent_id. ``restore`` and ``go_live``
read the rows back from BOTH sinks (the core.db audit and the EmergencyJournal fallback) and refuse
an lva_ or a consent that a void, STOP LIVE, emergency-stop or emergency-mode row names, or that
such a row (or any fallback row: the audit was unwritable then) follows in time. An unreadable or
malformed history refuses as well (fail closed). ``restore`` also requires the record's
consent_id to be the safe box's current consent.

The actual GO_LIVE audit companion binds a verified native fallback LOG prefix.
Restore requires that committed own grant and refuses a later global reducing audit
row or any later fallback row independently of UTC. A fallback venue note remains
conservatively held because its native audit failed. A new HUMAN grant may bind an
older prefix. Legacy/missing/replaced prefixes never receive an inferred binding.
"""

import re
from collections.abc import Iterable, Mapping
from contextlib import AbstractContextManager
from dataclasses import dataclass
from enum import StrEnum
from threading import RLock
from typing import Final, Protocol, cast

from trader.sys.control.golive_package import (
    GoLiveLocked,
    GoLivePackage,
    press_blockers,
)
from trader_domain.canonical_json import canonical_sha256, content_id
from trader_domain.clock import Clock
from trader_domain.venues import VenueId

_TOKEN: Final = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,95}")
_SHA256: Final = re.compile(r"[0-9a-f]{64}")
_LVA: Final = "lva_"
_VAU: Final = "vau_"


class AuthorityError(ValueError):
    """Malformed authority data; nothing is granted from it."""


class AuthorityRefusedError(RuntimeError):
    """A grant was refused; the state is unchanged and ``reason`` says why."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


class ControlAction(StrEnum):
    """The audit action of every control step (E16: an audit row for every control action)."""

    GO_LIVE = "control.go_live"
    LIVE_RESUME = "control.live_resume"
    LVA_VOID = "control.lva_void"
    VAU_MINT = "control.vau_mint"
    VAU_VOID = "control.vau_void"
    STOP_LIVE = "control.stop_live"
    USER_STOP_TRIP = "control.user_stop_trip"
    EMERGENCY_STOP = "control.emergency_stop"
    EMERGENCY_CLOSE_ALL = "control.emergency_close_all"
    EMERGENCY_CANCEL_ENTRIES = "control.emergency_cancel_entries"
    EMERGENCY_MODE = "control.emergency_mode"


class VoidReason(StrEnum):
    """What voids an authorization (E16, AMENDMENTS 3 to 5)."""

    STOP_LIVE = "STOP_LIVE"
    EMERGENCY_STOP = "EMERGENCY_STOP"
    ACCOUNT_CHANGED = "ACCOUNT_CHANGED"
    KEY_CHANGED = "KEY_CHANGED"
    WITHDRAW_EVENT = "WITHDRAW_EVENT"
    WITHDRAWALS_ENABLED = "WITHDRAWALS_ENABLED"
    DB_FAILURE = "DB_FAILURE"
    AUDIT_FAILURE = "AUDIT_FAILURE"
    UNATTESTED_CEILING = "UNATTESTED_CEILING"
    TOTAL_LOSS_STOP = "TOTAL_LOSS_STOP"


# C12: an account or key change voids that venue's vau_ only; every other reason voids the lva_.
VENUE_VOID_REASONS: Final = frozenset({VoidReason.ACCOUNT_CHANGED, VoidReason.KEY_CHANGED})

# The control rows that end LIVE consent; read back from both sinks by restore and go_live.
VOIDING_ACTIONS: Final = frozenset(
    {
        ControlAction.LVA_VOID.value,
        ControlAction.STOP_LIVE.value,
        ControlAction.EMERGENCY_STOP.value,
        ControlAction.EMERGENCY_MODE.value,
    }
)
_PREFIX_GLOBAL_ACTIONS: Final = VOIDING_ACTIONS | {
    ControlAction.USER_STOP_TRIP.value,
    ControlAction.EMERGENCY_CLOSE_ALL.value,
    ControlAction.EMERGENCY_CANCEL_ENTRIES.value,
}
AT_FIELD: Final = "at_utc_ns"
_ROW_FIELDS: Final = 2

type ControlRow = tuple[str, Mapping[str, object]]


class ControlAudit(Protocol):
    """The audit log (core.db) as a port: ``append`` raises when the row is not written;
    ``control_rows`` reads the durable control rows back (raises when unreadable)."""

    def append(self, action: str, payload: Mapping[str, object], actor: str) -> None: ...

    def control_rows(self) -> Iterable[ControlRow]: ...


class SafetyFallback(Protocol):
    """Where a risk-reducing control step is noted when the audit cannot be written (the
    EmergencyJournal); ``control_rows`` reads those notes back (raises when unreadable)."""

    def note(self, action: str, payload: Mapping[str, object], actor: str) -> None: ...

    def control_rows(self) -> Iterable[ControlRow]: ...


class _PrefixFallback(SafetyFallback, Protocol):
    """Optional grant-only capability. Reduction-only original ports stay valid."""

    def prefix_snapshot(self) -> Mapping[str, object]: ...

    def prefix_suffix(self, prefix: Mapping[str, object]) -> Iterable[ControlRow]: ...

    def prefix_guard(self, prefix: Mapping[str, object]) -> AbstractContextManager[None]: ...


def _token(value: object, name: str) -> str:
    if type(value) is not str or _TOKEN.fullmatch(value) is None:
        raise AuthorityError(f"{name} must be a short ASCII token")
    return value


def _sha(value: object, name: str) -> str:
    if type(value) is not str or _SHA256.fullmatch(value) is None:
        raise AuthorityError(f"{name} must be a lower-case SHA-256 hex digest")
    return value


def _time(value: object, name: str) -> int:
    if type(value) is not int or value < 0:
        raise AuthorityError(f"{name} must be a native non-negative int")
    return value


@dataclass(frozen=True, slots=True, kw_only=True)
class ConsentRecord:
    """The safe box's GO LIVE consent as core reads it (AMENDMENT 5)."""

    consent_id: str
    package_sha256: str
    ceiling_set_sha256: str
    pressed_utc_ns: int

    def __post_init__(self) -> None:
        _token(self.consent_id, "consent_id")
        _sha(self.package_sha256, "package_sha256")
        _sha(self.ceiling_set_sha256, "ceiling_set_sha256")
        _time(self.pressed_utc_ns, "pressed_utc_ns")


def _lva_body(consent_id: str, package_sha256: str, minted_utc_ns: int) -> dict[str, object]:
    return {
        "v": 1,
        "consent_id": consent_id,
        "package_sha256": package_sha256,
        "minted_utc_ns": minted_utc_ns,
    }


@dataclass(frozen=True, slots=True, kw_only=True)
class LiveAuthorization:
    """The global lva_: binds the consent and the displayed package hash; hash-checked."""

    lva_id: str
    consent_id: str
    package_sha256: str
    minted_utc_ns: int
    record_sha256: str

    def __post_init__(self) -> None:
        _token(self.consent_id, "consent_id")
        _sha(self.package_sha256, "package_sha256")
        _time(self.minted_utc_ns, "minted_utc_ns")
        body = _lva_body(self.consent_id, self.package_sha256, self.minted_utc_ns)
        if self.lva_id != content_id(_LVA, body):
            raise AuthorityError("lva_ id does not match its record")
        if self.record_sha256 != canonical_sha256({**body, "lva_id": self.lva_id}):
            raise AuthorityError("lva_ record hash mismatch")

    def payload(self) -> dict[str, object]:
        """The audit-history fields of this record (no secret, no key id)."""
        return {
            "lva_id": self.lva_id,
            "consent_id": self.consent_id,
            "package_sha256": self.package_sha256,
            "minted_utc_ns": self.minted_utc_ns,
            "record_sha256": self.record_sha256,
        }


def _mint_lva(consent: ConsentRecord, minted_utc_ns: int) -> LiveAuthorization:
    body = _lva_body(consent.consent_id, consent.package_sha256, minted_utc_ns)
    lva_id = content_id(_LVA, body)
    return LiveAuthorization(
        lva_id=lva_id,
        consent_id=consent.consent_id,
        package_sha256=consent.package_sha256,
        minted_utc_ns=minted_utc_ns,
        record_sha256=canonical_sha256({**body, "lva_id": lva_id}),
    )


def _vau_body(
    venue: VenueId, account: str, key: str, baseline: str, minted_utc_ns: int
) -> dict[str, object]:
    return {
        "v": 1,
        "venue": venue.value,
        "account_fingerprint": account,
        "key_fingerprint": key,
        "baseline_sha256": baseline,
        "minted_utc_ns": minted_utc_ns,
    }


@dataclass(frozen=True, slots=True, kw_only=True)
class VenueAuthorization:
    """The per-venue vau_ (C12): the venue's account and key fingerprints and sbox baseline."""

    vau_id: str
    venue: VenueId
    account_fingerprint: str
    key_fingerprint: str
    baseline_sha256: str
    minted_utc_ns: int
    record_sha256: str

    def __post_init__(self) -> None:
        if type(self.venue) is not VenueId:
            raise AuthorityError("venue must be a VenueId")
        _sha(self.account_fingerprint, "account_fingerprint")
        _sha(self.key_fingerprint, "key_fingerprint")
        _sha(self.baseline_sha256, "baseline_sha256")
        _time(self.minted_utc_ns, "minted_utc_ns")
        body = _vau_body(
            self.venue,
            self.account_fingerprint,
            self.key_fingerprint,
            self.baseline_sha256,
            self.minted_utc_ns,
        )
        if self.vau_id != content_id(_VAU, body):
            raise AuthorityError("vau_ id does not match its record")
        if self.record_sha256 != canonical_sha256({**body, "vau_id": self.vau_id}):
            raise AuthorityError("vau_ record hash mismatch")

    def payload(self) -> dict[str, object]:
        return {
            "vau_id": self.vau_id,
            "venue": self.venue.value,
            "account_fingerprint": self.account_fingerprint,
            "key_fingerprint": self.key_fingerprint,
            "baseline_sha256": self.baseline_sha256,
            "minted_utc_ns": self.minted_utc_ns,
            "record_sha256": self.record_sha256,
        }


@dataclass(frozen=True, slots=True, kw_only=True)
class VenueIdentity:
    """What sbox's key.activate reports for one venue (its VENUE_ACCOUNT baseline)."""

    venue: VenueId
    account_fingerprint: str
    key_fingerprint: str
    baseline_sha256: str

    def __post_init__(self) -> None:
        if type(self.venue) is not VenueId:
            raise AuthorityError("venue must be a VenueId")
        _sha(self.account_fingerprint, "account_fingerprint")
        _sha(self.key_fingerprint, "key_fingerprint")
        _sha(self.baseline_sha256, "baseline_sha256")


@dataclass(frozen=True, slots=True, kw_only=True)
class AuditOutcome:
    """Where a risk-reducing control row went; the step took effect either way."""

    audited: bool
    fallback_noted: bool


@dataclass(frozen=True, slots=True, kw_only=True)
class VoidReceipt:
    """The receipt of a void: what was voided and where its row was recorded."""

    reason: VoidReason
    lva_id: str | None
    venue: VenueId | None
    vau_id: str | None
    outcome: AuditOutcome


class AuthorityState:
    """Memory-only authority of this process; ``live_authorized`` starts false (D-15)."""

    def __init__(self, *, audit: ControlAudit, fallback: SafetyFallback, clock: Clock) -> None:
        if any(port is None for port in (audit, fallback, clock)):
            raise AuthorityError("AuthorityState needs its audit, fallback and clock ports")
        self._lifetime_lock, self._ended = RLock(), False
        # RAM-only synchronization, not a durable generation or permission witness.
        self._decision_lock, self._reduction_revision = RLock(), 0
        self._audit = audit
        self._fallback = fallback
        self._clock = clock
        self._live_authorized = False
        self._lva: LiveAuthorization | None = None
        self._vau: dict[VenueId, VenueAuthorization] = {}
        self._voided: set[str] = set()
        self._voided_consents: set[str] = set()
        self._stop_live = False
        self._emergency = False

    def end_lifetime(self) -> None:
        """Permanent RAM-only end for this instance; does not void durable consent.

        Serializes whole grants with cooperating threads. An in-flight audit may
        finish before this returns; no later RAM grant/restore can revive us.
        Lock wait is not syscall preemption; actual audit ports own their bounds.
        """
        with self._lifetime_lock:
            self._ended = True
            self._live_authorized = False
            self._lva = None
            self._vau.clear()

    def _require_lifetime(self) -> None:
        if self._ended:
            raise AuthorityRefusedError("AUTHORITY_LIFETIME_ENDED")

    def _lifetime_has_ended(self) -> bool:
        """Recheck after an audit port may have re-entered end_lifetime."""
        return self._ended

    # ----- reads ------------------------------------------------------------------------------

    def status_nowait(self) -> tuple[bool, bool, bool] | None:
        """Observe this original owner's flags without waiting behind a grant.

        These are metadata, not consent or execution authority. Existing getter
        semantics stay intact; the actual RLock is reentrant on this same thread.
        """
        if not self._lifetime_lock.acquire(blocking=False):
            return None
        try:
            return self.live_authorized, self.stop_live_active, self.emergency_active
        finally:
            self._lifetime_lock.release()

    @property
    def live_authorized(self) -> bool:
        with self._lifetime_lock:
            if self._ended:
                return False
            return self._live_authorized and self._lva is not None

    @property
    def lva(self) -> LiveAuthorization | None:
        with self._lifetime_lock:
            if self._ended:
                return None
            return self._lva if self.live_authorized else None

    @property
    def stop_live_active(self) -> bool:
        return self._stop_live

    @property
    def emergency_active(self) -> bool:
        return self._emergency

    def venue_authorized(self, venue: VenueId) -> bool:
        with self._lifetime_lock:
            if self._ended:
                return False
            return type(venue) is VenueId and venue in self._vau

    def vau(self, venue: VenueId) -> VenueAuthorization | None:
        with self._lifetime_lock:
            if self._ended:
                return None
            return self._vau.get(venue)

    # ----- grants: audit row FIRST ------------------------------------------------------------

    def _grant(self, action: ControlAction, payload: Mapping[str, object], actor: str) -> None:
        _token(actor, "actor")
        try:
            self._audit.append(action.value, payload, actor)
        except Exception as error:
            raise AuthorityRefusedError("AUDIT_FAILED") from error

    def _require_reduction_revision(self, observed: int) -> None:
        """Under the short decision lock: an actual intervening reduction only refuses."""
        if observed != self._reduction_revision:
            raise AuthorityRefusedError("CONTROL_REDUCED_DURING_GRANT")

    @property
    def _prefix_fallback(self) -> _PrefixFallback:
        # Typing only, never a custody/permission proof. Missing actual methods raise
        # inside the fail-closed grant/restore boundaries; reductions do not call this.
        return cast("_PrefixFallback", self._fallback)

    def _own_grant_prefix(self, record: LiveAuthorization) -> Mapping[str, object]:
        """Read the exact committed own GO_LIVE companion, never a supplied witness."""
        found: Mapping[str, object] | None = None
        for row in self._audit.control_rows():
            if type(row) is not tuple or len(row) != _ROW_FIELDS:
                raise AuthorityError("CONTROL_GRANT_HISTORY_REFUSED")
            action, payload = row
            if type(action) is not str or not isinstance(payload, Mapping):
                raise AuthorityError("CONTROL_GRANT_HISTORY_REFUSED")
            if action == ControlAction.GO_LIVE and payload.get("lva_id") == record.lva_id:
                prefix = payload.get("fallback_prefix")
                if (
                    not isinstance(prefix, Mapping)
                    or (found is not None and found != prefix)
                    or dict(payload) != {**record.payload(), "fallback_prefix": prefix}
                ):
                    raise AuthorityError("CONTROL_GRANT_PREFIX_REQUIRED")
                found = prefix
            elif found is not None and action in _PREFIX_GLOBAL_ACTIONS:
                raise AuthorityError("CONTROL_GRANT_VOIDED")
        if found is None:
            raise AuthorityError("CONTROL_GRANT_PREFIX_REQUIRED")
        # Every fallback suffix means a failed/unavailable audit, including a
        # venue note. Preserve that original conservative global refusal.
        if tuple(self._prefix_fallback.prefix_suffix(found)):
            raise AuthorityError("CONTROL_GRANT_VOIDED")
        return found

    def go_live(
        self, *, consent: ConsentRecord, package: GoLivePackage | GoLiveLocked, actor: str
    ) -> LiveAuthorization:
        """Mint the lva_ from sbox's consent on the fresh package; audit first, then grant."""
        with self._lifetime_lock:
            with self._decision_lock:
                reduction_revision = self._reduction_revision
            self._require_lifetime()
            if type(package) is GoLiveLocked:
                raise AuthorityRefusedError("LIVE_LOCKED")
            if type(package) is not GoLivePackage or type(consent) is not ConsentRecord:
                raise AuthorityRefusedError("GO_LIVE_INPUT_REFUSED")
            blockers = press_blockers(package)
            if blockers:
                raise AuthorityRefusedError(blockers[0].value)
            if consent.package_sha256 != package.sha256:
                raise AuthorityRefusedError("PACKAGE_NOT_FRESH")
            if consent.ceiling_set_sha256 != package.ceiling_set_sha256:
                raise AuthorityRefusedError("CEILING_SET_MISMATCH")
            try:
                prefix = self._prefix_fallback.prefix_snapshot()
            except Exception as error:
                raise AuthorityRefusedError("CONTROL_PREFIX_UNAVAILABLE") from error
            if consent.consent_id in self._voided_consents or self._durable_void(
                since_utc_ns=consent.pressed_utc_ns, consent_id=consent.consent_id, lva_id=None
            ):
                raise AuthorityRefusedError("CONSENT_VOIDED")
            record = _mint_lva(consent, self._clock.now_utc_ns())
            if record.lva_id in self._voided:
                raise AuthorityRefusedError("LVA_ALREADY_VOIDED")
            self._require_lifetime()
            self._grant(
                ControlAction.GO_LIVE, {**record.payload(), "fallback_prefix": dict(prefix)}, actor
            )
            try:
                if self._own_grant_prefix(record) != prefix:
                    raise AuthorityError("CONTROL_GRANT_PREFIX_CHANGED")  # noqa: TRY301 -- Fail closed inside grant boundary.
                with self._prefix_fallback.prefix_guard(prefix), self._decision_lock:
                    self._require_lifetime()
                    self._require_reduction_revision(reduction_revision)
                    self._lva = record
                    self._live_authorized = True
                    self._stop_live = False
                    self._emergency = False
            except AuthorityRefusedError:
                raise
            except Exception as error:
                raise AuthorityRefusedError("CONTROL_PREFIX_UNAVAILABLE") from error
            return record

    def restore(  # noqa: PLR0911 -- Independent original and durable-prefix fail-closed checks.
        self,
        record: LiveAuthorization,
        *,
        recovery_passed: bool,
        current_consent_id: str | None,
        actor: str = "SYSTEM",
    ) -> bool:
        """AMENDMENT 3: re-activate a durable lva_ only after the E13 start recovery passed,
        only for the safe box's current consent, and never once a durable void follows it.
        A closed instance returns False without validating or restoring the record."""
        with self._lifetime_lock:
            with self._decision_lock:
                reduction_revision = self._reduction_revision
            if self._ended:
                return False
            if type(record) is not LiveAuthorization:
                raise AuthorityError("record must be a LiveAuthorization")
            LiveAuthorization.__post_init__(record)
            if (
                recovery_passed is not True
                or record.lva_id in self._voided
                or record.consent_id in self._voided_consents
                or self._stop_live
                or self._emergency
                or type(current_consent_id) is not str
                or current_consent_id != record.consent_id
            ):
                return False
            if self._durable_void(
                since_utc_ns=record.minted_utc_ns,
                consent_id=record.consent_id,
                lva_id=record.lva_id,
            ):
                return False
            try:
                self._own_grant_prefix(record)
                current_prefix = self._prefix_fallback.prefix_snapshot()
            except Exception:  # noqa: BLE001 -- Unknown own grant/prefix never restores authority.
                return False
            if self._lifetime_has_ended():
                return False
            self._grant(ControlAction.LIVE_RESUME, record.payload(), actor)
            try:
                self._own_grant_prefix(record)
                with self._prefix_fallback.prefix_guard(current_prefix), self._decision_lock:
                    if self._lifetime_has_ended():
                        return False
                    self._require_reduction_revision(reduction_revision)
                    self._lva = record
                    self._live_authorized = True
            except Exception:  # noqa: BLE001 -- Changed prefix/retirement cannot grant.
                return False
            return True

    def mint_venue(self, identity: VenueIdentity, *, actor: str = "SYSTEM") -> VenueAuthorization:
        """C12: SYSTEM mints the venue's vau_ after its gates pass; audit first."""
        with self._lifetime_lock:
            self._require_lifetime()
            if type(identity) is not VenueIdentity:
                raise AuthorityError("identity must be a VenueIdentity")
            minted = self._clock.now_utc_ns()
            body = _vau_body(
                identity.venue,
                identity.account_fingerprint,
                identity.key_fingerprint,
                identity.baseline_sha256,
                minted,
            )
            vau_id = content_id(_VAU, body)
            record = VenueAuthorization(
                vau_id=vau_id,
                venue=identity.venue,
                account_fingerprint=identity.account_fingerprint,
                key_fingerprint=identity.key_fingerprint,
                baseline_sha256=identity.baseline_sha256,
                minted_utc_ns=minted,
                record_sha256=canonical_sha256({**body, "vau_id": vau_id}),
            )
            self._require_lifetime()
            self._grant(ControlAction.VAU_MINT, record.payload(), actor)
            self._require_lifetime()
            self._vau[identity.venue] = record
            return record

    # ----- the durable history ---------------------------------------------------------------

    def _history_utc_ns(self) -> int:
        observed = self._clock.now_utc_ns()
        if type(observed) is not int or observed < 0:
            raise AuthorityError("CONTROL_HISTORY_CLOCK_REFUSED")
        return observed

    @staticmethod
    def _history_time_refused(payload: Mapping[str, object], observed_utc_ns: int) -> bool:
        """A readable historical note is not permission across an ambiguous UTC step.

        Ordinary grant rows have no at_utc_ns and keep their original semantics.
        The caller supplies only rows read from this owner's actual durable sinks.
        """
        if AT_FIELD not in payload:
            return False
        at = payload[AT_FIELD]
        return type(at) is not int or not 0 <= at <= observed_utc_ns

    def _durable_void(  # noqa: PLR0911 -- Separate original and temporal fail-closed refusal checks.
        self, *, since_utc_ns: int, consent_id: str, lva_id: str | None
    ) -> bool:
        """True when a durable row ends this consent (or lva_); fail closed on any doubt."""
        try:
            sources = (
                (False, tuple(self._audit.control_rows())),
                (True, tuple(self._fallback.control_rows())),
            )
            observed_utc_ns = self._history_utc_ns()
        except Exception:  # noqa: BLE001 - an unreadable history never restores LIVE
            return True
        for fallback, rows in sources:
            for row in rows:
                if type(row) is not tuple or len(row) != _ROW_FIELDS:
                    return True
                action, payload = row
                if type(action) is not str or not isinstance(payload, Mapping):
                    return True
                if self._history_time_refused(payload, observed_utc_ns):
                    return True
                voiding = action in VOIDING_ACTIONS
                if voiding and (
                    payload.get("consent_id") == consent_id
                    or (lva_id is not None and payload.get("lva_id") == lva_id)
                ):
                    return True
                if voiding or fallback:
                    at = payload.get(AT_FIELD)
                    if type(at) is not int or at >= since_utc_ns:
                        return True
        return False

    # ----- removals: effect FIRST, audit after ------------------------------------------------

    def _drop_lva(self) -> LiveAuthorization | None:
        with self._decision_lock:
            self._reduction_revision += 1
            self._live_authorized = False
            old = self._lva
            self._lva = None
            if old is None:
                return None
            self._voided.add(old.lva_id)
            self._voided_consents.add(old.consent_id)
            return old

    def record_reducing(
        self, action: ControlAction, payload: Mapping[str, object], actor: str
    ) -> AuditOutcome:
        """Audit a risk-reducing step that already took effect; never undoes it. Every row is
        stamped with ``at_utc_ns`` so a later restore can order it against an lva_."""
        _token(actor, "actor")
        if action.value in _PREFIX_GLOBAL_ACTIONS:
            with self._decision_lock:
                self._reduction_revision += 1
        payload = {**payload, AT_FIELD: self._clock.now_utc_ns()}
        try:
            self._audit.append(action.value, payload, actor)
        except Exception:  # noqa: BLE001 - the safety exit continues with core.db unwritable
            self._drop_lva()
            try:
                self._fallback.note(action.value, payload, actor)
            except Exception:  # noqa: BLE001 - both sinks down: the step still stands
                return AuditOutcome(audited=False, fallback_noted=False)
            return AuditOutcome(audited=False, fallback_noted=True)
        return AuditOutcome(audited=True, fallback_noted=False)

    def void(self, reason: VoidReason, *, actor: str, venue: VenueId | None = None) -> VoidReceipt:
        """Void the lva_ (or, for C12 reasons, the venue's vau_) at once, then audit."""
        if type(reason) is not VoidReason:
            raise AuthorityError("reason must be a VoidReason")
        _token(actor, "actor")
        if reason in VENUE_VOID_REASONS:
            if type(venue) is not VenueId:
                raise AuthorityError("an account or key change names its venue")
            dropped = self._vau.pop(venue, None)
            vau_id = None if dropped is None else dropped.vau_id
            payload: dict[str, object] = {
                "reason": reason.value,
                "venue": venue.value,
                "vau_id": vau_id,
            }
            outcome = self.record_reducing(ControlAction.VAU_VOID, payload, actor)
            return VoidReceipt(
                reason=reason, lva_id=None, venue=venue, vau_id=vau_id, outcome=outcome
            )
        with self._decision_lock:
            if reason is VoidReason.STOP_LIVE:
                self._stop_live = True
            elif reason is VoidReason.EMERGENCY_STOP:
                self._stop_live = True
                self._emergency = True
            lost = self._drop_lva()
        lva_id = None if lost is None else lost.lva_id
        payload = {
            "reason": reason.value,
            "lva_id": lva_id,
            "consent_id": None if lost is None else lost.consent_id,
        }
        outcome = self.record_reducing(ControlAction.LVA_VOID, payload, actor)
        return VoidReceipt(reason=reason, lva_id=lva_id, venue=None, vau_id=None, outcome=outcome)

    def check_ceilings(
        self,
        *,
        ceiling_view_sha256: str | None,
        guard_ceiling_set_sha256: str | None,
        consent_ceiling_set_sha256: str | None,
    ) -> bool:
        """AMENDMENT 5 condition (3): all three hashes present and equal.

        Only an UNATTESTED change voids a held lva_: the CeilingView hash and the consent's
        current hash are both present and differ, and the guard does not attest the view either.
        A missing hash (a GuardFacts or sbox outage) or a guard/consent lag during his Save (the
        guard already shows the view's hash) only fails the condition; his Save never voids.
        """
        attested = (
            ceiling_view_sha256 is not None
            and ceiling_view_sha256 == guard_ceiling_set_sha256 == consent_ceiling_set_sha256
        )
        unattested = (
            ceiling_view_sha256 is not None
            and consent_ceiling_set_sha256 is not None
            and ceiling_view_sha256 not in {consent_ceiling_set_sha256, guard_ceiling_set_sha256}
        )
        if unattested and self.live_authorized:
            self.void(VoidReason.UNATTESTED_CEILING, actor="SYSTEM")
        return attested
