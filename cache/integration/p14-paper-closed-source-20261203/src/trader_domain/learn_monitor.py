"""Shared monitor DATA and pending effects, without a source or effect authority."""

from typing import Annotated

from pydantic import Field

from trader_domain.lab_vocab import LabModel, Nanoseconds, Ref
from trader_domain.learn_rollback import RollbackDecision
from trader_domain.risk_records import Sha256Hex


class PendingGateAction(LabModel):
    """An unacknowledged measured effect and the original immutable input that requested it."""

    input_id: Ref
    source_event_id: Ref
    source_sha256: Sha256Hex
    recorded_ns: Nanoseconds
    decision: RollbackDecision


class MonitorObservation(LabModel):
    """A source owner's original decision and input coordinates, not an effect ACK."""

    input_id: Ref
    source_event_id: Ref
    source_sha256: Sha256Hex
    recorded_ns: Nanoseconds
    decision: RollbackDecision


class MonitorUnavailable(LabModel):
    """Missing native inputs; no event, zero timestamp or clear decision is invented."""

    missing_sources: Annotated[tuple[Ref, ...], Field(min_length=1)]


type MonitorObservationResult = MonitorObservation | MonitorUnavailable
