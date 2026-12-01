"""Current recovered-account facts for the native reducing Risk path.

Only the actual Store Writer supplies this snapshot. Missing current mode or
position evidence is unknown and cannot grant execution authority.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from trader.store.audit_db import AuditLog
from trader.store.repos.primary_recovery import (
    _has_account_mode_evidence,
    account_position_evidence_ref,
    recovered_account_positions,
)

if TYPE_CHECKING:
    from trader.risk.memory_store import AdmissionStamp
    from trader.risk.recovered_management import RecoveredRiskPacket
    from trader.store.connection import WriterConnection
    from trader.sys.service.brain_account_context import ContextIdentityReader
    from trader.sys.service.recon_runtime import NativeLocalStateSource
    from trader_domain.clock import Clock
    from trader_domain.recovered_management import RecoveredManagementRequest
    from trader_domain.recovered_primary import RecoveredAccountPosition


def read_recovered_risk_snapshot(
    writer: WriterConnection,
    clock: Clock,
    trade_ref: str,
    scope_refs: tuple[str, ...],
) -> tuple[RecoveredAccountPosition | None, str | None]:
    """Read the selected active position and the complete original scope anchor."""
    audit = AuditLog(writer, clock)
    active = {row.trade_ref: row for row in recovered_account_positions(audit)}
    current = active.get(trade_ref)
    if current is None:
        return None, None
    if any(
        ref not in active or not _has_account_mode_evidence(audit, active[ref])
        for ref in scope_refs
    ):
        return current, None
    return current, account_position_evidence_ref(audit, scope_refs)


class NativeRecoveredRiskSource:
    """The existing Risk collector's port, bound to the original retained owner."""

    def __init__(
        self,
        *,
        owner: NativeLocalStateSource,
        identity: ContextIdentityReader | None,
    ) -> None:
        self._owner, self._identity = owner, identity

    async def collect_recovered(
        self, request: RecoveredManagementRequest, expected: AdmissionStamp
    ) -> RecoveredRiskPacket:
        return await self._owner.collect_recovered_risk(request, expected, identity=self._identity)
