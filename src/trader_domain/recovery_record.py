"""Versioned recovery-observation DATA, without a recovery producer or publication authority.

``power=None`` means unread. A present PowerStartEvidence can itself report an
UNKNOWN restart or crash count. ``outage=None`` means no original outage record
was supplied; known-empty event/position tuples remain distinct from None.

The producer supplies both opaque identifiers. Neither identifier, this codec,
nor an encoded observation proves a native FULL, readiness or permission to resume.
The caller supplies its existing byte bound; this module defines no policy cap.
"""

from dataclasses import dataclass
from typing import Final, cast

from pydantic import TypeAdapter

from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.outage_model import OutageRecord
from trader_domain.power_evidence import PowerStartEvidence

RECOVERY_OBSERVATION_VERSION: Final = 1


class RecoveryRecordError(ValueError):
    """The observation is malformed, lossy, inconsistent or outside the caller's bound."""


def _identifier(value: str, name: str) -> None:
    if type(value) is not str or not value or "\x00" in value:
        raise ValueError(f"{name} must be nonempty native text without NUL")


@dataclass(frozen=True, slots=True, kw_only=True)
class RecoveryObservation:
    """Immutable supplied facts; optional publication_id is association metadata only."""

    recovery_id: str
    power: PowerStartEvidence | None
    outage: OutageRecord | None = None
    publication_id: str | None = None
    v: int = RECOVERY_OBSERVATION_VERSION

    def __post_init__(self) -> None:
        if type(self.v) is not int or self.v != RECOVERY_OBSERVATION_VERSION:
            raise ValueError("unsupported recovery observation version")
        _identifier(self.recovery_id, "recovery_id")
        if self.publication_id is not None:
            _identifier(self.publication_id, "publication_id")
        if self.power is not None and not isinstance(self.power, PowerStartEvidence):
            raise TypeError("power must be PowerStartEvidence or None")
        if self.outage is None:
            return
        if not isinstance(self.outage, OutageRecord):
            raise TypeError("outage must be OutageRecord or None")
        if self.power is None or not self.power.restart.known:
            raise ValueError("an outage record needs matching known power restart data")
        restart = self.power.restart
        if self.outage.boot_class != restart.boot_class or self.outage.window != restart.window:
            raise ValueError("outage boot class and window differ from power restart data")


_OBSERVATION: Final[TypeAdapter[RecoveryObservation]] = TypeAdapter(RecoveryObservation)


def _bound(max_bytes: int) -> int:
    if type(max_bytes) is not int or max_bytes <= 0:
        raise RecoveryRecordError("max_bytes must be a positive native integer")
    return max_bytes


def recovery_observation_payload(value: RecoveryObservation) -> dict[str, object]:
    """Supply owned DATA to the original audit/outbox encoder, without re-decoding it."""
    # Python mode retains original Decimal/enum values for the one canonical encoder.
    return cast(
        "dict[str, object]", _OBSERVATION.dump_python(value, mode="python", warnings="error")
    )


def _canonical(value: RecoveryObservation) -> bytes:
    return canonical_bytes(recovery_observation_payload(value))


def _require_same_encoding(expected: bytes, actual: bytes) -> None:
    if actual != expected:
        raise ValueError("recovery observation is noncanonical or changes during decoding")


def _checked(data: bytes) -> RecoveryObservation:
    try:
        loads_strict(data)
        value = _OBSERVATION.validate_json(data, strict=True)
        # Original dataclass/model constructors validate nested DATA. Comparing the
        # complete canonical form also refuses dropped extras or silent coercion.
        _require_same_encoding(data, _canonical(value))
    except (TypeError, ValueError) as error:
        raise RecoveryRecordError("invalid recovery observation") from error
    return value


def encode_recovery_observation(value: RecoveryObservation, *, max_bytes: int) -> bytes:
    """Encode checked supplied DATA within the caller's explicit positive byte bound."""
    limit = _bound(max_bytes)
    try:
        data = _canonical(value)
    except (TypeError, ValueError) as error:
        raise RecoveryRecordError("invalid recovery observation") from error
    if not 0 < len(data) <= limit:
        raise RecoveryRecordError("recovery observation exceeds max_bytes")
    return data


def decode_recovery_observation(data: bytes, *, max_bytes: int) -> RecoveryObservation:
    """Bound bytes before strict parsing; refuse any lossy or noncanonical representation."""
    limit = _bound(max_bytes)
    if type(data) is not bytes:
        raise RecoveryRecordError("recovery observation must be bytes")
    if not 0 < len(data) <= limit:
        raise RecoveryRecordError("recovery observation exceeds max_bytes")
    return _checked(data)
