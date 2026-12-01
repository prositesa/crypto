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
    from trader.store.connection import WriterConnection
    from trader_domain.clock import Clock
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
