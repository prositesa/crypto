"""Concrete auxiliary ENTRY-used receiver; financial success/debt stays with its publisher."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from trader.store.repos.learn_entry import LearnEntryRepository, StoredEntryUsed
    from trader_domain.exec_journal import DispatchRecord
    from trader_domain.risk_intent import TradeIntent
    from trader_domain.risk_records import RiskCheckRecord
    from trader_domain.risk_verdict import ApprovedOrderIntent, RiskVerdict


class EntryUsedReceiver:
    """Consume original post-FULL operands without another Risk evaluation or cache.

    This auxiliary operation may fail after a financial commit. Its original
    publisher retains that result/error as debt; no exception is a Risk refusal.
    """

    def __init__(self, repository: LearnEntryRepository) -> None:
        self.repository = repository

    async def retain(
        self,
        *,
        intent: TradeIntent,
        verdict: RiskVerdict,
        approval: ApprovedOrderIntent,
        risk_record: RiskCheckRecord,
        dispatch: DispatchRecord,
        origin_json: bytes,
        deadline_ns: int,
    ) -> StoredEntryUsed:
        return await self.repository.retain(
            intent=intent,
            verdict=verdict,
            approval=approval,
            risk_record=risk_record,
            dispatch=dispatch,
            origin_json=origin_json,
            deadline_ns=deadline_ns,
        )
