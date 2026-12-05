"""Frozen rollback/MAJOR policy DATA; no native publisher or policy authority.

The native configuration/source owner is still required to publish and verify
the original snapshots named here. Constructing this packet establishes neither
their existence nor HUMAN provenance. Until that source join exists, its native
source remains unavailable; hashes and references do not release HOLD.
"""

from collections.abc import Mapping
from dataclasses import replace
from decimal import Decimal
from hashlib import sha256
from typing import Annotated, Final, Literal, Self, cast

from pydantic import Field, StrictInt, TypeAdapter, field_serializer, model_validator

from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.lab_vocab import INT64_MAX, LabModel, Ref
from trader_domain.learn_rollback import MajorPolicy, RollbackPolicy
from trader_domain.risk_records import Sha256Hex

_POLICY_KEYS: Final = (
    "promo.demote.exec_incidents.window_days",
    "promo.demote.aal.max_hours",
    "promo.demote.dq.max_hours",
)


def major_policy_from_values(values: Mapping[str, object], *, policy_hash: str) -> MajorPolicy:
    """Read only the actual effective/pinned values; a missing key has no fallback."""
    result: list[Decimal] = []
    for key in _POLICY_KEYS:
        value = values.get(key)
        if type(value) is not Decimal:
            raise ValueError(f"SYS.POLICY_INCOMPLETE: {key}")
        result.append(value)
    return MajorPolicy(policy_hash, *result)


MAX_MONITOR_POLICY_SOURCES: Final = 32
"""Engineering allocation cap for provenance references, not a policy threshold."""

_ROLLBACK = TypeAdapter(RollbackPolicy)
_MAJOR = TypeAdapter(MajorPolicy)


class MonitorPolicySourceRef(LabModel):
    """Original snapshot coordinates supplied by its actual native publisher."""

    source_ref: Ref
    source_sha256: Sha256Hex
    database_name: Literal["core.db"]
    audit_sequence: Annotated[StrictInt, Field(ge=1, le=INT64_MAX)]
    audit_record_hash: Sha256Hex
    source_revision: Annotated[StrictInt, Field(ge=0, le=INT64_MAX)] | None


class MonitorPolicyGateRef(LabModel):
    """DATA projection of the three original GateRunRef coordinates, without a grant."""

    run_id: Sha256Hex
    revision: Annotated[StrictInt, Field(ge=1, le=INT64_MAX)]
    state_hash: Sha256Hex


def _sources(sources: tuple[MonitorPolicySourceRef, ...]) -> None:
    if not 1 <= len(sources) <= MAX_MONITOR_POLICY_SOURCES:
        raise ValueError("MONITOR_POLICY_SOURCE_COUNT_REFUSED")
    refs = tuple(source.source_ref for source in sources)
    if refs != tuple(sorted(set(refs))):
        raise ValueError("MONITOR_POLICY_SOURCES_MUST_BE_DISTINCT_SORTED")


def _content(
    rollback: RollbackPolicy,
    major: MajorPolicy,
    sources: tuple[MonitorPolicySourceRef, ...],
    legacy_gate_ref: MonitorPolicyGateRef | None,
) -> bytes:
    # JSON-mode serialization preserves original Decimal text and quantum. Hash
    # fields are excluded before binding either policy, avoiding a self-reference.
    rollback_fields = _ROLLBACK.dump_python(rollback, mode="json", warnings="error")
    major_fields = _MAJOR.dump_python(major, mode="json", warnings="error")
    rollback_fields.pop("policy_hash")
    major_fields.pop("policy_hash")
    return canonical_bytes(
        {
            "rollback": rollback_fields,
            "major": major_fields,
            "sources": tuple(source.model_dump(mode="json") for source in sources),
            "legacy_gate_ref": (
                None if legacy_gate_ref is None else legacy_gate_ref.model_dump(mode="json")
            ),
        }
    )


class MonitorPolicyPacket(LabModel):
    """The exact pair and its source pin; neither a native receipt nor a current grant.

    content_sha256 names the policy/source preimage, excluding both policy_hash
    fields. The canonical wire additionally retains those bound hash fields.
    """

    rollback: RollbackPolicy
    major: MajorPolicy
    sources: Annotated[
        tuple[MonitorPolicySourceRef, ...],
        Field(min_length=1, max_length=MAX_MONITOR_POLICY_SOURCES),
    ]
    legacy_gate_ref: MonitorPolicyGateRef | None
    content_sha256: Sha256Hex

    # Parent LabModels dump Python values through plain_object. Keep the original
    # JSON Decimal strings there too, before that parent can normalize their quantum.
    @field_serializer("rollback", when_used="always")
    def _rollback_json(self, value: RollbackPolicy) -> dict[str, object]:
        return cast(
            "dict[str, object]", _ROLLBACK.dump_python(value, mode="json", warnings="error")
        )

    @field_serializer("major", when_used="always")
    def _major_json(self, value: MajorPolicy) -> dict[str, object]:
        return cast("dict[str, object]", _MAJOR.dump_python(value, mode="json", warnings="error"))

    @model_validator(mode="after")
    def _binding(self) -> Self:
        _sources(self.sources)
        digest = sha256(
            _content(self.rollback, self.major, self.sources, self.legacy_gate_ref)
        ).hexdigest()
        if (
            self.content_sha256 != digest
            or self.rollback.policy_hash != digest
            or self.major.policy_hash != digest
        ):
            raise ValueError("MONITOR_POLICY_CONTENT_BINDING_MISMATCH")
        return self

    def canonical_bytes(self) -> bytes:
        """Canonical owned DATA, retaining Decimal representation; wire I/O uses its byte bound."""
        return _wire(self)


_PACKET = TypeAdapter(MonitorPolicyPacket)


def _wire(packet: MonitorPolicyPacket) -> bytes:
    return canonical_bytes(_PACKET.dump_python(packet, mode="json", warnings="error"))


def freeze_monitor_policy(
    rollback: RollbackPolicy,
    major: MajorPolicy,
    *,
    sources: tuple[MonitorPolicySourceRef, ...],
    legacy_gate_ref: MonitorPolicyGateRef | None = None,
) -> MonitorPolicyPacket:
    """Bind required caller-owned values without changing originals or supplying defaults."""
    _sources(sources)
    digest = sha256(_content(rollback, major, sources, legacy_gate_ref)).hexdigest()
    return MonitorPolicyPacket(
        rollback=replace(rollback, policy_hash=digest),
        major=replace(major, policy_hash=digest),
        sources=sources,
        legacy_gate_ref=legacy_gate_ref,
        content_sha256=digest,
    )


def _byte_bound(max_bytes: int) -> None:
    if type(max_bytes) is not int or max_bytes <= 0:
        raise ValueError("MONITOR_POLICY_EXPLICIT_POSITIVE_BYTE_BOUND_REQUIRED")


def encode_monitor_policy(packet: MonitorPolicyPacket, *, max_bytes: int) -> bytes:
    """Encode validated owned DATA with the caller's explicit allocation bound."""
    _byte_bound(max_bytes)
    raw = _wire(packet)
    if len(raw) > max_bytes:
        raise ValueError("MONITOR_POLICY_WIRE_EXCEEDS_BYTE_BOUND")
    return raw


def decode_monitor_policy(raw: bytes, *, max_bytes: int) -> MonitorPolicyPacket:
    """Validate one bounded external packet using the original strict JSON/type codecs."""
    _byte_bound(max_bytes)
    if type(raw) is not bytes or not 0 < len(raw) <= max_bytes:
        raise ValueError("MONITOR_POLICY_BOUNDED_BYTES_REQUIRED")
    if canonical_bytes(loads_strict(raw)) != raw:
        raise ValueError("MONITOR_POLICY_CANONICAL_WIRE_REQUIRED")
    packet = _PACKET.validate_json(raw, strict=True)
    # External numeric JSON must retain the original Decimal string form, not
    # merely decode to an equal numeric value. This serializes, not revalidates.
    if encode_monitor_policy(packet, max_bytes=max_bytes) != raw:
        raise ValueError("MONITOR_POLICY_ORIGINAL_WIRE_FIELDS_REQUIRED")
    return packet
