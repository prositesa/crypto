"""Recovery DATA on the original Core audit/outbox; no financial or resume authority."""

from collections.abc import Callable

from trader.store.audit_db import AuditContext, AuditLog
from trader.store.connection import WriterConnection
from trader.store.repos.base import outbox_pending
from trader.store.snapshots import DurabilityFailure
from trader.sys.power.recovery_record import RecoveryObservation, recovery_observation_payload
from trader_domain.clock import Clock
from trader_domain.risk_intent import RiskBook

RECOVERY_OBSERVATION_KIND = "RECOVERY_OBSERVATION"


def publish_recovery_observation(
    writer: WriterConnection,
    clock: Clock,
    value: RecoveryObservation,
    *,
    check: Callable[[], None],
    before_write: Callable[[], None],
) -> str:
    """Append metadata FULL on the already owned Core writer with one absolute check.

    The original retained recovery caller supplies the actual STATE publication
    association. This operation installs no Risk root or S11/entry/protection fact.
    A completed commit remains named if independent progress retirement fails.
    """
    context = AuditContext("Core", "recovery", RiskBook.PAPER)
    payload = recovery_observation_payload(value)
    completed: str | None = None
    try:
        with writer.core_recovery_metadata(check, durability=DurabilityFailure()):
            check()
            before_write()
            with writer.transaction():
                check()
                head = AuditLog(writer, clock).append_pending(
                    RECOVERY_OBSERVATION_KIND, payload, context
                )
                check()
                event_id = outbox_pending(
                    writer, clock, context, RECOVERY_OBSERVATION_KIND, payload, head.sequence
                )
                check()
            completed = event_id
    except BaseException as error:
        if completed is not None:
            error.add_note("recovery metadata FULL completed: " + completed)
        raise
    return event_id
