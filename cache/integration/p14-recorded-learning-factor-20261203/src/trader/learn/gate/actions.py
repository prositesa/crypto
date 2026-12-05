"""Shared pending-action semantics for original MINOR and MAJOR source owners.

These are DATA reducers. They open no writer, acknowledge no effect and grant
no source authority. A missing source is explicit and never an observed CLEAR.
"""

from typing import Annotated, Literal

from pydantic import Field

from trader.learn.gate.models import PendingGateAction
from trader_domain.lab_vocab import LabModel, Nanoseconds, Ref
from trader_domain.learn_rollback import RollbackAction, RollbackDecision
from trader_domain.risk_records import Sha256Hex

type MonitorStatus = Literal["ROLLBACK_REQUIRED", "SAFE_HOLD", "WAITING"]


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


def monitor_action_key(decision: RollbackDecision) -> tuple[object, ...]:
    """The original ChangeGate action identity; measurements never replace its source."""
    return (
        decision.component_action,
        decision.rollback_refs,
        decision.revert_refs,
        decision.raise_cost_model,
        decision.pause_clock,
    )


def monitor_status(decision: RollbackDecision) -> MonitorStatus:
    """Preserve the original effect-before-missing-before-clear priority."""
    return (
        "ROLLBACK_REQUIRED"
        if decision.component_action is not RollbackAction.NONE
        or decision.rollback_refs
        or decision.revert_refs
        or decision.raise_cost_model
        else "SAFE_HOLD"
        if decision.missing or decision.pause_clock
        else "WAITING"
    )


def action_from_observation(observation: MonitorObservation) -> PendingGateAction | None:
    """Use the existing pending record only when the original decision needs an effect."""
    if monitor_status(observation.decision) != "ROLLBACK_REQUIRED":
        return None
    return PendingGateAction(
        input_id=observation.input_id,
        source_event_id=observation.source_event_id,
        source_sha256=observation.source_sha256,
        recorded_ns=observation.recorded_ns,
        decision=observation.decision,
    )


def merge_pending_actions(
    current: tuple[PendingGateAction, ...], candidate: PendingGateAction | None
) -> tuple[PendingGateAction, ...]:
    """Retain original source/order until the actual effect owner acknowledges it.

    CLEAR, missing data and repeated observations never consume pending work.
    Deduplication stays within the original component/change, as in each GateRun.
    This reducer performs no effect and cannot manufacture an ACK.
    """
    if candidate is None or monitor_status(candidate.decision) != "ROLLBACK_REQUIRED":
        return current
    if any(
        item.decision.change_ref == candidate.decision.change_ref
        and monitor_action_key(item.decision) == monitor_action_key(candidate.decision)
        for item in current
    ):
        return current
    return (*current, candidate)
