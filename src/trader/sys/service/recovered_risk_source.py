"""Current recovered-account facts for the native reducing Risk path.

Only the actual Store Writer supplies this snapshot. Missing current mode or
position evidence is unknown and cannot grant execution authority.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from trader.risk.inputs import CollectorUnavailable
from trader.store.audit_db import AuditLog
from trader.store.repos.primary_recovery import (
    _has_account_mode_evidence,
    account_position_evidence_ref,
    account_position_freshness_snapshot,
    recovered_account_positions,
)

if TYPE_CHECKING:
    from trader.risk.memory_store import AdmissionStamp
    from trader.risk.recovered_management import RecoveredRiskPacket
    from trader.store.connection import WriterConnection
    from trader.sys.service.brain_account_context import ContextIdentityReader
    from trader.sys.service.recon_runtime import NativeLocalStateSource
    from trader_domain.account_position_freshness import AccountPositionFreshnessSnapshot
    from trader_domain.clock import Clock
    from trader_domain.recovered_management import RecoveredManagementRequest
    from trader_domain.recovered_primary import RecoveredAccountPosition
    from trader_domain.venue_models import VenueScope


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


def read_fresh_recovered_risk_snapshot(
    writer: WriterConnection,
    clock: Clock,
    trade_ref: str,
    scope_refs: tuple[str, ...],
    observation_domain: tuple[str, str],
    max_age_ms: int,
) -> tuple[
    RecoveredAccountPosition | None,
    str | None,
    tuple[int, ...],
    AccountPositionFreshnessSnapshot | None,
]:
    """Retain original read times so the worker can recheck at its final stamp."""
    current, evidence = read_recovered_risk_snapshot(writer, clock, trade_ref, scope_refs)
    audit = AuditLog(writer, clock)
    selected = None if current is None else account_position_freshness_snapshot(audit, trade_ref)
    if current is None or evidence is None:
        return current, None, (), selected
    now = clock.monotonic_ns()
    if type(now) is not int or now < 0 or type(max_age_ms) is not int or max_age_ms <= 0:
        return current, None, (), selected
    original_times: list[int] = []
    for ref in scope_refs:
        snapshot = selected if ref == trade_ref else account_position_freshness_snapshot(audit, ref)
        if snapshot is None or (snapshot.receive_boot_id, snapshot.time_namespace) != (
            observation_domain
        ):
            return current, None, (), selected
        if snapshot.position_received_ns is None or snapshot.mode_received_ns is None:
            return current, None, (), selected
        if any(
            age < 0 or age > max_age_ms * 1_000_000
            for age in (now - snapshot.position_received_ns, now - snapshot.mode_received_ns)
        ):
            return current, None, (), selected
        original_times.extend((snapshot.position_received_ns, snapshot.mode_received_ns))
    return current, evidence, tuple(original_times), selected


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


class NativeRecoveredScopeRouter:
    """Route a recovered request to its original native account scope."""

    def __init__(self) -> None:
        self._routes: dict[VenueScope, NativeRecoveredRiskSource] = {}
        self._closed = False

    def bind(self, scope: VenueScope, source: NativeRecoveredRiskSource) -> None:
        if self._closed or scope in self._routes:
            raise CollectorUnavailable("native recovered scope is unavailable or already bound")
        self._routes[scope] = source

    async def collect_recovered(
        self, request: RecoveredManagementRequest, expected: AdmissionStamp
    ) -> RecoveredRiskPacket:
        source = None if self._closed else self._routes.get(request.position.position.scope)
        if source is None:
            raise CollectorUnavailable("no native recovered position source for this scope")
        return await source.collect_recovered(request, expected)

    def close(self) -> None:
        self._closed = True
        self._routes.clear()
