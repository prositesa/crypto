"""Borrow accepted original decisions for the existing PAPER execution owner.

This caller neither interprets triggers nor chooses identity, venue, size or a
deadline. The actual plan/intent producer must supply those facts, including
entry TTL and hold semantics, before it is bound here. Missing composition is a
visible HOLD. Risk and durable PRIMARY deduplication remain with the original
bootstrap/Intake/ExecEngine; this owner keeps no consumed-id registry.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from typing import TYPE_CHECKING

from trader.agent.brain.runtime import BrainRuntime
from trader_domain.brain_records import (
    AiCallRecord,
    AiCallRecordV3,
    DecisionRecordV2,
    DecisionRecordV3,
    JournalEntry,
)
from trader_domain.risk_intent import AuthorityKind, IntentOrigin, RiskBook, TradeIntent

if TYPE_CHECKING:
    from collections.abc import Callable

    from trader.agent.brain.journal import BrainJournal
    from trader.sys.service.execution_bootstrap import ProductionExecutionBootstrap
    from trader.sys.service.paper_brain_authority import BookBrainAuthorities
    from trader.sys.service.tool_intake import ToolSubmission
    from trader_domain.brain_outputs import DecisionV2
    from trader_domain.brain_pack import EvidencePack
    from trader_domain.clock import Clock

    # A trusted composition port, not a permission/trigger boolean or a mapper
    # default. The producer must retain its original cap across replay.
    type IntentPreparer = Callable[
        [DecisionV2, JournalEntry, JournalEntry, EvidencePack], tuple[TradeIntent, int] | None
    ]
    type AcceptedEntry = tuple[DecisionV2, JournalEntry, JournalEntry]


@dataclass(frozen=True, slots=True)
class BrainOrderAttempt:
    """Observed DATA only; a missing verdict/report grants no financial authority."""

    decision_record_hash: str
    intent: TradeIntent | None
    submission: ToolSubmission | None
    reason: str | None


class BrainOrderConsumer:
    """One caller-owned pass; the service's existing task supplies its lifetime."""

    def __init__(
        self,
        journal: BrainJournal,
        clock: Clock,
        *,
        authorities: BookBrainAuthorities,
        load_pack: Callable[[str], EvidencePack | None],
        bootstrap: ProductionExecutionBootstrap | None = None,
        prepare: IntentPreparer | None = None,
    ) -> None:
        self._journal, self._clock = journal, clock
        self._authorities, self._load_pack = authorities, load_pack
        self._bootstrap, self._prepare = bootstrap, prepare
        self.changed = asyncio.Event()
        self._closed = self._running = False
        self._last_run: tuple[BrainOrderAttempt, ...] = ()

    @property
    def last_run(self) -> tuple[BrainOrderAttempt, ...]:
        return self._last_run

    def notify(self, entry: JournalEntry) -> None:
        """Wake a reread only; the notification itself is not accepted authority."""
        if not self._closed and isinstance(entry.record, DecisionRecordV2 | DecisionRecordV3):
            self.changed.set()

    def close(self) -> None:
        """Seal admission before the same owning task is cancelled and joined."""
        self._closed = True
        self.changed.set()

    def _is_closed(self) -> bool:
        # Admission may close while the caller awaits an original PAPER operation.
        return self._closed

    async def advance(self) -> tuple[BrainOrderAttempt, ...]:
        if self._is_closed():
            return ()
        if self._running:
            raise RuntimeError("BRAIN_ORDER_PASS_BUSY")
        self._running = True
        self.changed.clear()
        try:
            result: list[BrainOrderAttempt] = []
            for entry in self._journal.replay():
                if self._is_closed():
                    break
                if isinstance(entry.record, DecisionRecordV2 | DecisionRecordV3):
                    result.append(await self._entry(entry))
            self._last_run = tuple(result)
            return self._last_run
        finally:
            self._running = False

    def _original(self, original: JournalEntry) -> tuple[AcceptedEntry, EvidencePack] | str:
        decision = original.record
        if not isinstance(decision, DecisionRecordV2 | DecisionRecordV3):
            raise TypeError("BRAIN_ORDER_DECISION_REQUIRED")
        accepted = self._authorities.accepted_entry(decision.decision_id)
        if accepted is None:
            return "BRAIN_ACCEPTED_ENTRY_UNAVAILABLE"
        answer, decision_entry, final_entry = accepted
        final = final_entry.record
        if decision_entry != original or not isinstance(final, AiCallRecord | AiCallRecordV3):
            return "BRAIN_ORDER_ORIGINAL_JOIN_UNAVAILABLE"
        pack = None if final.pack_sha256 is None else self._load_pack(final.pack_sha256)
        if pack is None or (pack.content_sha256(), pack.pack_ref) != (
            final.pack_sha256,
            answer.pack_hash,
        ):
            return "BRAIN_ORDER_ORIGINAL_PACK_UNAVAILABLE"
        return accepted, pack

    def _intent(
        self, accepted: AcceptedEntry, pack: EvidencePack
    ) -> tuple[TradeIntent, int, str] | str:
        answer, decision_entry, final_entry = accepted
        decision = decision_entry.record
        if not isinstance(decision, DecisionRecordV2 | DecisionRecordV3):
            raise TypeError("BRAIN_ORDER_DECISION_REQUIRED")
        prepare = self._prepare
        if prepare is None:
            return "BRAIN_INTENT_INPUTS_UNAVAILABLE"
        prepared = prepare(answer, decision_entry, final_entry, pack)
        if prepared is None:
            return "BRAIN_INTENT_INPUTS_UNAVAILABLE"
        intent, deadline = prepared
        if (
            intent.book is not RiskBook.PAPER
            or intent.origin is not IntentOrigin.AI
            or intent.decision_id != decision.decision_id
            or intent.authority_ref != decision.decision_id
            or intent.authority_kind is not AuthorityKind.PLAN
            or intent.reference_symbol != answer.symbol
            or intent.action.value != answer.action.value
        ):
            return "BRAIN_INTENT_DECISION_BINDING_REFUSED"
        if type(deadline) is not int or deadline <= self._clock.monotonic_ns():
            return "BRAIN_INTENT_ORIGINAL_DEADLINE_UNAVAILABLE"
        return intent, deadline, decision.decision_id

    async def _entry(self, original: JournalEntry) -> BrainOrderAttempt:
        def held(reason: str, intent: TradeIntent | None = None) -> BrainOrderAttempt:
            return BrainOrderAttempt(original.record_hash, intent, None, reason)

        found = self._original(original)
        if isinstance(found, str):
            return held(found)
        accepted, pack = found
        prepared = self._intent(accepted, pack)
        if isinstance(prepared, str):
            return held(prepared)
        intent, deadline, decision_id = prepared
        bootstrap = self._bootstrap
        if bootstrap is None:
            return held("BRAIN_PAPER_EXECUTION_UNAVAILABLE", intent)
        if self._is_closed():
            return held("BRAIN_ORDER_CONSUMER_CLOSED", intent)
        if self._authorities.accepted_entry(decision_id) != accepted:
            return held("BRAIN_ACCEPTED_ENTRY_CHANGED", intent)
        # Exactly one original submission returns its SAME latest/rechecked
        # verdict. No preceding evaluate/reservation or parallel execution path.
        task = asyncio.create_task(bootstrap.submit_tool(intent, deadline_ns=deadline))
        await BrainRuntime._join_cleanup(task)  # noqa: SLF001 -- Existing retained borrower cancellation/error semantics, no worker or queue.
        submission = task.result()
        return BrainOrderAttempt(original.record_hash, intent, submission, None)
