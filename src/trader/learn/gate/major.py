"""Candidate source decoder for the shared MAJOR rollback inputs; no runtime producer.

These strict documents are an adapter contract to return to the actual P14 source
owner. Bytes, references and hashes remain DATA: that owner must join them to its
original native audit, current version, observation clock and immutable deadline.
This module opens nothing and owns no monitor, timer, queue, state or effect ACK.
"""

import hashlib
import re
from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal
from typing import Annotated, Final, Literal

from pydantic import Field

from trader_domain.lab_vocab import LabModel, Nanoseconds, Ref
from trader_domain.learn_rollback import (
    MajorCondition,
    MajorCoverage,
    MajorDurationFact,
    MajorExecutionFact,
    MajorFacts,
    MajorPolicy,
    MajorProtectionFact,
    MajorSource,
    ProbationFacts,
    RollbackDecision,
    RollbackPolicy,
    rollback_triggers,
)

MAX_MAJOR_SOURCE_BYTES: Final = 262_144
MAX_MAJOR_SOURCES: Final = 4
_HASH: Final = re.compile(r"[0-9a-f]{64}")
_POLICY_KEYS: Final = (
    "promo.demote.exec_incidents.window_days",
    "promo.demote.aal.max_hours",
    "promo.demote.dq.max_hours",
)


class ProtectionInput(LabModel):
    kind: Literal["PROTECTION"]
    condition: MajorCondition


class ExecutionInput(LabModel):
    kind: Literal["EXECUTION"]
    coverage: MajorCoverage
    window_start_ns: Nanoseconds | None
    window_end_ns: Nanoseconds | None
    last_incident_ns: Nanoseconds | None


class QuorumInput(LabModel):
    kind: Literal["ROLE_QUORUM"]
    condition: MajorCondition
    since_ns: Nanoseconds | None


class DataQualityInput(LabModel):
    kind: Literal["DATA_QUALITY"]
    condition: MajorCondition
    since_ns: Nanoseconds | None


type MajorPayload = Annotated[
    ProtectionInput | ExecutionInput | QuorumInput | DataQualityInput,
    Field(discriminator="kind"),
]


class MajorDocument(LabModel):
    schema_version: Literal[1]
    clock_domain: Literal["CORE_UTC_NS"]
    source_ref: Ref
    change_ref: Ref
    version_ref: Ref
    observed_ns: Nanoseconds
    available_ns: Nanoseconds
    payload: MajorPayload


@dataclass(frozen=True, slots=True)
class OriginalMajorSource:
    """The independent identity/hash and public bytes supplied by the actual source owner."""

    source_ref: str
    source_sha256: str
    document: bytes

    def __post_init__(self) -> None:
        if type(self.document) is not bytes or not 0 < len(self.document) <= MAX_MAJOR_SOURCE_BYTES:
            raise ValueError("MAJOR_ORIGINAL_SOURCE_SIZE_REFUSED")
        if type(self.source_sha256) is not str or _HASH.fullmatch(self.source_sha256) is None:
            raise ValueError("MAJOR_ORIGINAL_SOURCE_HASH_REFUSED")
        if type(self.source_ref) is not str or not self.source_ref:
            raise ValueError("MAJOR_ORIGINAL_SOURCE_REF_REQUIRED")


def major_policy_from_values(values: Mapping[str, object], *, policy_hash: str) -> MajorPolicy:
    """Read only the actual effective/pinned values; a missing key has no fallback."""
    result: list[Decimal] = []
    for key in _POLICY_KEYS:
        value = values.get(key)
        if type(value) is not Decimal:
            raise ValueError(f"SYS.POLICY_INCOMPLETE: {key}")
        result.append(value)
    return MajorPolicy(policy_hash, *result)


def _decode(original: OriginalMajorSource) -> tuple[MajorSource, MajorPayload]:
    if hashlib.sha256(original.document).hexdigest() != original.source_sha256:
        raise ValueError("MAJOR_ORIGINAL_SOURCE_HASH_MISMATCH")
    document = MajorDocument.from_bytes(original.document)
    if document.source_ref != original.source_ref:
        raise ValueError("MAJOR_ORIGINAL_SOURCE_REF_MISMATCH")
    if document.canonical_bytes() != original.document:
        raise ValueError("MAJOR_ORIGINAL_SOURCE_CANONICAL_REQUIRED")
    return (
        MajorSource(
            original.source_ref,
            original.source_sha256,
            document.change_ref,
            document.version_ref,
            document.observed_ns,
            document.available_ns,
        ),
        document.payload,
    )


def read_major_facts(
    originals: tuple[OriginalMajorSource, ...],
    *,
    change_ref: str,
    version_ref: str,
    as_of_ns: int,
) -> MajorFacts:
    """Decode once; absent sources stay None. CORE_UTC_NS is a required wire unit.

    The native owner must supply actual converted observed/available/as_of cuts
    from the original Core UTC timeline. A label alone grants no conversion or
    freshness evidence; an unavailable conversion stays UNKNOWN before here.
    """
    if type(originals) is not tuple or len(originals) > MAX_MAJOR_SOURCES:
        raise ValueError("MAJOR_ORIGINAL_SOURCE_ROSTER_REFUSED")
    protection: MajorProtectionFact | None = None
    execution: MajorExecutionFact | None = None
    quorum: MajorDurationFact | None = None
    data_quality: MajorDurationFact | None = None
    kinds: set[str] = set()
    references: set[str] = set()
    for original in originals:
        if type(original) is not OriginalMajorSource:
            raise TypeError("MAJOR_ORIGINAL_SOURCE_RECORD_REQUIRED")
        source, payload = _decode(original)
        if payload.kind in kinds or original.source_ref in references:
            raise ValueError("MAJOR_ORIGINAL_SOURCE_DUPLICATE")
        kinds.add(payload.kind)
        references.add(original.source_ref)
        if isinstance(payload, ProtectionInput):
            protection = MajorProtectionFact(source, payload.condition)
        elif isinstance(payload, ExecutionInput):
            execution = MajorExecutionFact(
                source,
                payload.coverage,
                payload.window_start_ns,
                payload.window_end_ns,
                payload.last_incident_ns,
            )
        elif isinstance(payload, QuorumInput):
            quorum = MajorDurationFact(source, payload.condition, payload.since_ns)
        else:
            data_quality = MajorDurationFact(source, payload.condition, payload.since_ns)
    return MajorFacts(
        change_ref, version_ref, as_of_ns, protection, execution, quorum, data_quality
    )


def evaluate_major(
    facts: ProbationFacts,
    *,
    originals: tuple[OriginalMajorSource, ...],
    version_ref: str,
    as_of_ns: int,
    policy: RollbackPolicy,
    major_policy: MajorPolicy,
) -> RollbackDecision:
    """Feed the same RB reducer; the actual owner persists/ACKs its result once."""
    major = read_major_facts(
        originals, change_ref=facts.change_ref, version_ref=version_ref, as_of_ns=as_of_ns
    )
    return rollback_triggers(facts, policy=policy, major=major, major_policy=major_policy)
