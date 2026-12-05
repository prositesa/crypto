"""Read projections of original PAPER training rows, without a new return series.

The legacy temporal API retains its existing UTC comparisons. The audit-cut
projection preserves the original PAPER-close and Core-recording clocks without
using either as causal membership. trigger_event_t stays on its exchange clock.
Stored quality remains a snapshot; acceptance rechecks the original PAPER source.
"""

from typing import Literal

from pydantic import Field, StrictBool, StrictInt, StrictStr

from trader_domain.canonical_json import loads_strict
from trader_domain.lab_vocab import INT64_MAX, LabModel, Nanoseconds, Ref
from trader_domain.learn_records import (
    ExactRatio,
    LearningRecordDecimal,
    TrainingExample,
    TrainingOrigin,
)
from trader_domain.paper_results import PaperResultQuality
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_records import Sha256Hex
from trader_domain.venue_models import Text
from trader_domain.venues import InstrumentKey, VenueId


class PaperObservationCut(LabModel):
    event_id: Text
    sequence: StrictInt = Field(ge=1)
    revision: StrictInt = Field(ge=1)


class PaperObservation(LabModel):
    """One original trade observation, retaining native labels, clocks and provenance."""

    schema_version: Literal[1] = 1
    example_id: Ref
    trade_id: Ref
    trade_intent_id: Ref | None = None
    decision_id: Ref | None = None
    book: Literal[RiskBook.PAPER] = RiskBook.PAPER
    venue: VenueId
    key: InstrumentKey
    origin: TrainingOrigin
    lineage_id: Ref | None
    plan_id: Ref | None
    plan_family_id: Ref | None
    rule_version: Ref | None
    cluster_id: Ref
    cost_model_version: Ref
    trigger_event_t: Nanoseconds
    net_r: LearningRecordDecimal | None
    # Retain the original observed ledger ratio beside the legacy display field.
    net_r_exact: ExactRatio | None = Field(default=None, exclude_if=lambda value: value is None)
    source_event_id: Text
    source_sha256: Sha256Hex
    recorded_ns: Nanoseconds
    closed_utc_ns: Nanoseconds
    paper_cut: PaperObservationCut
    quality: PaperResultQuality
    quality_flags: tuple[Ref, ...]
    exclusions: tuple[Ref, ...]
    # This BASE-only source cannot attest a genuine 2x-cost rerun. An actual stress supplier
    # gets its own reviewed source binding; no metadata or arithmetic upgrades this row.
    stress_net_r_2x: None = None
    stress_source_ref: None = None


class AuditedPaperObservation(LabModel):
    """Original training provenance around unchanged legacy observation bytes."""

    observation: PaperObservation
    core_training_audit_sequence: StrictInt = Field(ge=1, le=INT64_MAX)
    strategy_version_id: Ref | None


class PaperObservationPage(LabModel):
    """Filtered observations with the original raw page's resumable bounded cut.

    ``has_more=False`` exhausts this training-table cut only. It attests neither
    complete PAPER history nor the availability of a genuine stress result.
    """

    observations: tuple[PaperObservation, ...]
    next_cursor: StrictStr
    has_more: StrictBool
    scanned_count: StrictInt = Field(ge=0)
    as_of_ns: Nanoseconds
    training_audit_highwater: StrictInt = Field(ge=0)


def _cut(quality_json: bytes, closed_utc_ns: int) -> PaperObservationCut | None:
    try:
        proof = loads_strict(quality_json)
    except (TypeError, ValueError):
        return None
    if (
        not isinstance(proof, dict)
        or proof.get("quality") != PaperResultQuality.COMPLETE.value
        or proof.get("coverage_complete") is not True
        or proof.get("unreplayed_gaps") != []
        or type(proof.get("closed_utc_ns")) is not int
        or proof.get("closed_utc_ns") != closed_utc_ns
    ):
        return None
    event_id, sequence, revision = (
        proof.get("event_id"),
        proof.get("sequence"),
        proof.get("revision"),
    )
    if (
        type(event_id) is not str
        or not event_id
        or type(sequence) is not int
        or sequence < 1
        or type(revision) is not int
        or revision < 1
    ):
        return None
    return PaperObservationCut(event_id=event_id, sequence=sequence, revision=revision)


def project_paper_observation(  # noqa: PLR0913 -- Original stored columns stay explicit.
    example: TrainingExample,
    *,
    source_event_id: str,
    source_sha256: str,
    recorded_ns: int,
    closed_utc_ns: int,
    quality_json: bytes,
    exclusions: tuple[str, ...],
    as_of_ns: int,
) -> PaperObservation | None:
    """Legacy UTC-cut projection; its existing temporal comparisons stay unchanged."""
    if type(as_of_ns) is not int or as_of_ns < 0:
        raise ValueError("observation cuts are explicit native Core UTC nanoseconds")
    return _paper_observation(
        example,
        source_event_id=source_event_id,
        source_sha256=source_sha256,
        recorded_ns=recorded_ns,
        closed_utc_ns=closed_utc_ns,
        quality_json=quality_json,
        exclusions=exclusions,
        as_of_ns=as_of_ns,
    )


def _paper_observation(  # noqa: PLR0913 -- Original stored columns stay explicit.
    example: TrainingExample,
    *,
    source_event_id: str,
    source_sha256: str,
    recorded_ns: int,
    closed_utc_ns: int,
    quality_json: bytes,
    exclusions: tuple[str, ...],
    as_of_ns: int | None,
) -> PaperObservation | None:
    """Project an existing eligible row only; this function reads no database or clock."""
    timestamps = (
        (recorded_ns, closed_utc_ns) if as_of_ns is None else (as_of_ns, recorded_ns, closed_utc_ns)
    )
    for timestamp in timestamps:
        if type(timestamp) is not int or timestamp < 0:
            raise ValueError(
                "original observation UTC timestamps are required"
                if as_of_ns is None
                else "observation cuts are explicit native Core UTC nanoseconds"
            )
    identity = example.identity
    if (
        identity.book is not RiskBook.PAPER
        or identity.origin is TrainingOrigin.MANUAL
        or exclusions
        or example.outcome.excluded_from_learning
        or (
            as_of_ns is not None
            and (recorded_ns > as_of_ns or closed_utc_ns > as_of_ns or closed_utc_ns > recorded_ns)
        )
    ):
        return None
    cut = _cut(quality_json, closed_utc_ns)
    if cut is None:
        return None
    return PaperObservation(
        example_id=example.example_id,
        trade_id=identity.trade_id,
        trade_intent_id=identity.trade_intent_id,
        decision_id=identity.decision_id,
        venue=identity.venue,
        key=identity.key,
        origin=identity.origin,
        lineage_id=identity.lineage_id,
        plan_id=identity.plan_id,
        plan_family_id=identity.plan_family_id,
        rule_version=identity.rule_version,
        cluster_id=identity.cluster_id,
        cost_model_version=identity.cost_model_version,
        trigger_event_t=example.timing.trigger_event_t,
        net_r=example.outcome.net_r,
        net_r_exact=example.outcome.shortfall.observed_net_r,
        source_event_id=source_event_id,
        source_sha256=source_sha256,
        recorded_ns=recorded_ns,
        closed_utc_ns=closed_utc_ns,
        paper_cut=cut,
        quality=PaperResultQuality.COMPLETE,
        quality_flags=example.outcome.quality_flags,
        exclusions=exclusions,
    )


def project_paper_observation_at_audit_cut(  # noqa: PLR0913 -- Original stored source fields stay explicit.
    example: TrainingExample,
    *,
    core_training_audit_sequence: int,
    source_event_id: str,
    source_sha256: str,
    recorded_ns: int,
    closed_utc_ns: int,
    quality_json: bytes,
    exclusions: tuple[str, ...],
) -> AuditedPaperObservation | None:
    """Project verified Core membership without ordering the two original UTC clocks.

    The Store reader establishes the specific Core cut and this original row's
    audit sequence. These projected DATA fields grant no LAB or current quality
    authority; the original PAPER source still supplies the acceptance recheck.
    """
    if (
        type(core_training_audit_sequence) is not int
        or not 1 <= core_training_audit_sequence <= INT64_MAX
    ):
        raise ValueError("original Core training audit sequence required")
    observation = _paper_observation(
        example,
        source_event_id=source_event_id,
        source_sha256=source_sha256,
        recorded_ns=recorded_ns,
        closed_utc_ns=closed_utc_ns,
        quality_json=quality_json,
        exclusions=exclusions,
        as_of_ns=None,
    )
    if observation is None:
        return None
    return AuditedPaperObservation(
        observation=observation,
        core_training_audit_sequence=core_training_audit_sequence,
        strategy_version_id=example.identity.strategy_version_id,
    )
