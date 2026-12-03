"""Borrow accepted original decisions for the existing PAPER execution owner.

This caller neither interprets triggers nor chooses identity, venue, size or a
deadline. The actual plan/intent producer must supply those facts, including
entry TTL and hold semantics, before it is bound here. Missing composition is a
visible HOLD. Risk and durable PRIMARY deduplication remain with the original
bootstrap/Intake/ExecEngine; this owner keeps no consumed-id registry.
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable
from dataclasses import dataclass
from typing import TYPE_CHECKING

from trader.agent.brain.decision_evidence import OriginalDecisionEvidenceReader
from trader.agent.brain.runtime import BrainRuntime
from trader_domain.brain_entry_terms import PreparedBrainEntry
from trader_domain.brain_outputs import DecisionV1
from trader_domain.brain_records import (
    AiCallRecord,
    AiCallRecordV3,
    DecisionRecord,
    DecisionRecordV2,
    DecisionRecordV3,
    JournalEntry,
    RiskRefRecordV1,
)
from trader_domain.risk_intent import AuthorityKind, IntentOrigin, RiskBook, TradeIntent


@dataclass(frozen=True, slots=True)
class BrainIntentPreparationHeld:
    """A concrete preparation absence; it creates neither an intent nor Risk verdict."""

    reason: str
    used_weights: UsedWeightsBundleV1 | None = None


if TYPE_CHECKING:
    from collections.abc import Callable

    from trader.agent.brain.journal import BrainJournal
    from trader.sys.service.execution_bootstrap import ProductionExecutionBootstrap
    from trader.sys.service.paper_brain_authority import BrainOrderAuthorities
    from trader.sys.service.tool_intake import ToolSubmission
    from trader_domain.brain_entry_terms import CapturedEntryTerms
    from trader_domain.brain_outputs import DecisionV2
    from trader_domain.brain_pack import EvidencePack
    from trader_domain.brain_used_weights import UsedWeightsBundleV1
    from trader_domain.clock import Clock
    from trader_domain.risk_ports import RiskGate
    from trader_domain.risk_verdict import RiskVerdict

    # A trusted composition port, not a permission/trigger boolean or a mapper
    # default. The producer must retain its original cap across replay.
    type IntentPreparation = (
        PreparedBrainEntry | tuple[TradeIntent, int] | BrainIntentPreparationHeld | None
    )
    type IntentPreparer = Callable[
        [DecisionV2, JournalEntry, JournalEntry, EvidencePack],
        IntentPreparation | Awaitable[IntentPreparation],
    ]
    type PreviewPreparer = Callable[
        [DecisionV1, JournalEntry, JournalEntry, EvidencePack], tuple[TradeIntent, int] | None
    ]
    type AcceptedEntry = tuple[DecisionV2, JournalEntry, JournalEntry]


@dataclass(frozen=True, slots=True)
class BrainRiskPreview:
    """Borrow existing RiskGate and the actual Core preview preparer, not a new gate."""

    gate: RiskGate
    prepare: PreviewPreparer


@dataclass(frozen=True, slots=True)
class BrainOrderAttempt:
    """Observed DATA only; a missing verdict/report grants no financial authority."""

    decision_record_hash: str
    intent: TradeIntent | None
    submission: ToolSubmission | None
    reason: str | None
    risk_reference: JournalEntry | None = None
    entry_terms: CapturedEntryTerms | None = None
    used_weights: UsedWeightsBundleV1 | None = None


class BrainOrderConsumer:
    """One caller-owned pass; the service's existing task supplies its lifetime."""

    def __init__(  # noqa: PLR0913 -- Explicit injection borrows the SAME existing reader without another parser/store.
        self,
        journal: BrainJournal,
        clock: Clock,
        *,
        authorities: BrainOrderAuthorities,
        load_pack: Callable[[str], EvidencePack | None],
        bootstrap: ProductionExecutionBootstrap | None = None,
        prepare: IntentPreparer | None = None,
        preview: BrainRiskPreview | None = None,
        original_evidence: OriginalDecisionEvidenceReader | None = None,
    ) -> None:
        self._journal, self._clock = journal, clock
        self._authority_owner, self._load_pack = authorities, load_pack
        self._authorities = authorities.for_book(RiskBook.PAPER)
        self._original_evidence = (
            OriginalDecisionEvidenceReader(journal, load_pack)
            if original_evidence is None
            else original_evidence
        )
        self._preview_gate = None if preview is None else preview.gate
        self._prepare_preview = None if preview is None else preview.prepare
        self._bootstrap, self._prepare = bootstrap, prepare
        self.changed = asyncio.Event()
        self._closed = self._running = False
        self._last_run: tuple[BrainOrderAttempt, ...] = ()

    def require_service_binding(
        self, journal: BrainJournal, clock: Clock, authorities: BrainOrderAuthorities | None
    ) -> None:
        """The actual service borrows this same journal/clock/authority owner once."""
        if (
            journal is not self._journal
            or clock is not self._clock
            or authorities is not self._authority_owner
            or self._closed
        ):
            raise RuntimeError("BRAIN_ORDER_SERVICE_OWNER_MISMATCH")

    @property
    def last_run(self) -> tuple[BrainOrderAttempt, ...]:
        return self._last_run

    def notify(self, entry: JournalEntry) -> None:
        """Wake a reread only; the notification itself is not accepted authority."""
        if not self._closed and isinstance(
            entry.record, DecisionRecord | DecisionRecordV2 | DecisionRecordV3
        ):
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
            entries = self._journal.replay()
            references: dict[str, JournalEntry] = {}
            for entry in entries:
                if isinstance(entry.record, RiskRefRecordV1):
                    references.setdefault(entry.record.decision_record_hash, entry)
            for entry in entries:
                if self._is_closed():
                    break
                if isinstance(entry.record, DecisionRecord | DecisionRecordV2 | DecisionRecordV3):
                    result.append(await self._entry(entry, references.get(entry.record_hash)))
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

    async def _intent(  # noqa: PLR0911 -- Preserve legacy tuple and original prepared/held carriers through the same checks.
        self, accepted: AcceptedEntry, pack: EvidencePack
    ) -> (
        PreparedBrainEntry
        | tuple[TradeIntent, int, str, CapturedEntryTerms | None]
        | BrainIntentPreparationHeld
        | str
    ):
        answer, decision_entry, final_entry = accepted
        decision = decision_entry.record
        if not isinstance(decision, DecisionRecordV2 | DecisionRecordV3):
            raise TypeError("BRAIN_ORDER_DECISION_REQUIRED")
        prepare = self._prepare
        if prepare is None:
            return "BRAIN_INTENT_INPUTS_UNAVAILABLE"
        prepared = prepare(answer, decision_entry, final_entry, pack)
        if isinstance(prepared, Awaitable):
            prepared = await prepared
        if prepared is None:
            return "BRAIN_INTENT_INPUTS_UNAVAILABLE"
        if isinstance(prepared, BrainIntentPreparationHeld):
            return prepared

        def held(reason: str) -> BrainIntentPreparationHeld | str:
            return (
                BrainIntentPreparationHeld(reason, prepared.used_weights)
                if isinstance(prepared, PreparedBrainEntry)
                else reason
            )

        entry_terms = prepared.entry_terms if isinstance(prepared, PreparedBrainEntry) else None
        if isinstance(prepared, PreparedBrainEntry):
            intent, deadline = prepared.intent, prepared.deadline_ns
            if (
                entry_terms is None
                or entry_terms.decision_id != decision.decision_id
                or entry_terms.entry_expires_mono_ns is None
                or entry_terms.boot_id is None
                or entry_terms.time_namespace is None
                or entry_terms.dispatch_deadline_mono_ns != deadline
                or deadline > entry_terms.entry_expires_mono_ns
            ):
                return held("BRAIN_ORIGINAL_ENTRY_HORIZON_UNAVAILABLE")
        else:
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
            return held("BRAIN_INTENT_DECISION_BINDING_REFUSED")
        reason = self._intent_refusal(intent, deadline)
        if reason is not None:
            return held(reason)
        return (
            prepared
            if isinstance(prepared, PreparedBrainEntry)
            else (intent, deadline, decision.decision_id, entry_terms)
        )

    def _intent_refusal(self, intent: TradeIntent, deadline: int) -> str | None:
        if intent.expected_value_r is None:
            return "BRAIN_CORE_NET_EV_UNAVAILABLE"
        if type(deadline) is not int or deadline <= self._clock.monotonic_ns():
            return "BRAIN_INTENT_ORIGINAL_DEADLINE_UNAVAILABLE"
        return None

    def _append_risk(
        self, original: JournalEntry, final: JournalEntry, intent: TradeIntent, verdict: RiskVerdict
    ) -> JournalEntry:
        # Actual append return means completed fsync. A failure remains visible;
        # a notification/future/digest never substitutes for this result.
        return self._journal.append(
            RiskRefRecordV1.of(
                intent,
                verdict,
                decision_record_hash=original.record_hash,
                final_call_record_hash=final.record_hash,
                at_utc_ns=self._clock.now_utc_ns(),
            )
        )

    async def _paper_result(
        self,
        original: JournalEntry,
        final: JournalEntry,
        intent: TradeIntent,
        deadline: int,
        bootstrap: ProductionExecutionBootstrap,
        entry_terms: CapturedEntryTerms | None = None,
        used_weights: UsedWeightsBundleV1 | None = None,
    ) -> BrainOrderAttempt:
        if entry_terms is not None or used_weights is not None:
            # The existing financial receiver has not yet accepted this typed
            # transports. Preserve BOTH the SAME original horizon and bundle
            # before any effect; no configured relative TTL or bare hash fallback.
            return BrainOrderAttempt(
                original.record_hash,
                intent,
                None,
                "BRAIN_ENTRY_HORIZON_FORWARDING_UNAVAILABLE"
                if entry_terms is not None
                else "BRAIN_ENTRY_USED_WEIGHTS_FORWARDING_UNAVAILABLE",
                entry_terms=entry_terms,
                used_weights=used_weights,
            )
        submission = await bootstrap.submit_tool(intent, deadline_ns=deadline)
        verdict = submission.verdict
        if verdict is None:
            return BrainOrderAttempt(
                original.record_hash, intent, submission, "BRAIN_RISK_VERDICT_UNAVAILABLE"
            )
        reference = self._append_risk(original, final, intent, verdict)
        return BrainOrderAttempt(original.record_hash, intent, submission, None, reference)

    async def _preview_result(
        self,
        original: JournalEntry,
        final: JournalEntry,
        intent: TradeIntent,
        gate: RiskGate,
    ) -> BrainOrderAttempt:
        answer = await gate.dry_run(intent)
        if not answer.verdict.dry_run:
            raise RuntimeError("BRAIN_ORIGINAL_DRY_RUN_REQUIRED")
        reference = self._append_risk(original, final, intent, answer.verdict)
        return BrainOrderAttempt(original.record_hash, intent, None, None, reference)

    def _original_early(
        self, original: JournalEntry
    ) -> tuple[DecisionV1, JournalEntry, EvidencePack] | str:
        record = original.record
        if not isinstance(record, DecisionRecordV3) or record.final_origin is not None:
            return "BRAIN_ACCEPTED_ENTRY_UNAVAILABLE"
        evidence = self._original_evidence.get(original.record_hash, decision_id=record.decision_id)
        if evidence is None:
            return "BRAIN_ORIGINAL_EARLY_EVIDENCE_UNAVAILABLE"
        answer = evidence.answer
        if not isinstance(answer, DecisionV1):
            return "BRAIN_EARLY_FINAL_V1_UNAVAILABLE"
        return answer, evidence.final_call, evidence.pack

    def _preview_intent(
        self,
        original: JournalEntry,
        answer: DecisionV1,
        final: JournalEntry,
        pack: EvidencePack,
    ) -> tuple[TradeIntent, int] | str:
        record = original.record
        prepare = self._prepare_preview
        if prepare is None or not isinstance(record, DecisionRecordV3):
            return "BRAIN_CURRENT_BOOK_DRY_RUN_UNAVAILABLE"
        prepared = prepare(answer, original, final, pack)
        if prepared is None:
            return "BRAIN_PREVIEW_INPUTS_UNAVAILABLE"
        intent, deadline = prepared
        if (
            intent.origin is not IntentOrigin.AI
            or intent.decision_id != record.decision_id
            or intent.reference_symbol != answer.symbol
            or intent.action.value != answer.action.value
            or any(
                value is not None
                for value in (
                    intent.authority_ref,
                    intent.authority_kind,
                    intent.authority_scope,
                    intent.authority_valid_until_utc_ns,
                )
            )
            or deadline <= self._clock.monotonic_ns()
        ):
            return "BRAIN_ORIGINAL_EARLY_INTENT_UNAVAILABLE"
        return intent, deadline

    async def _early(self, original: JournalEntry) -> BrainOrderAttempt:
        def held(reason: str) -> BrainOrderAttempt:
            return BrainOrderAttempt(original.record_hash, None, None, reason)

        found = self._original_early(original)
        if isinstance(found, str):
            return held(found)
        answer, final, pack = found
        if not answer.is_entry:
            return held("BRAIN_NO_TRADE")
        gate = self._preview_gate
        if gate is None:
            return held("BRAIN_CURRENT_BOOK_DRY_RUN_UNAVAILABLE")
        prepared = self._preview_intent(original, answer, final, pack)
        if isinstance(prepared, str):
            return held(prepared)
        intent, _deadline = prepared
        if self._is_closed():
            return held("BRAIN_ORDER_CONSUMER_CLOSED")
        task = asyncio.create_task(self._preview_result(original, final, intent, gate))
        await BrainRuntime._join_cleanup(task)  # noqa: SLF001 -- Same retained original borrower contract.
        return task.result()

    async def _paper(self, original: JournalEntry) -> BrainOrderAttempt:  # noqa: PLR0911 -- Keep original authority/deadline refusals and retain complete carriers.
        def held(
            reason: str,
            intent: TradeIntent | None = None,
            entry_terms: CapturedEntryTerms | None = None,
            used_weights: UsedWeightsBundleV1 | None = None,
        ) -> BrainOrderAttempt:
            return BrainOrderAttempt(
                original.record_hash,
                intent,
                None,
                reason,
                entry_terms=entry_terms,
                used_weights=used_weights,
            )

        found = self._original(original)
        if isinstance(found, str):
            return held(found)
        accepted, pack = found
        prepared = await self._intent(accepted, pack)
        if isinstance(prepared, str):
            return held(prepared)
        if isinstance(prepared, BrainIntentPreparationHeld):
            return held(prepared.reason, used_weights=prepared.used_weights)
        used_weights = prepared.used_weights if isinstance(prepared, PreparedBrainEntry) else None
        entry_terms: CapturedEntryTerms | None
        if isinstance(prepared, PreparedBrainEntry):
            intent, deadline, entry_terms = (
                prepared.intent,
                prepared.deadline_ns,
                prepared.entry_terms,
            )
            decision_id = entry_terms.decision_id
        else:
            intent, deadline, decision_id, entry_terms = prepared
        bootstrap = self._bootstrap
        if bootstrap is None:
            return held("BRAIN_PAPER_EXECUTION_UNAVAILABLE", intent, entry_terms, used_weights)
        if self._is_closed():
            return held("BRAIN_ORDER_CONSUMER_CLOSED", intent, entry_terms, used_weights)
        if self._authorities.accepted_entry(decision_id) != accepted:
            return held("BRAIN_ACCEPTED_ENTRY_CHANGED", intent, entry_terms, used_weights)
        # ONE original submit returns the SAME latest/rechecked actual verdict.
        # There is no preliminary evaluation/reservation or parallel order path.
        task = asyncio.create_task(
            self._paper_result(
                original, accepted[2], intent, deadline, bootstrap, entry_terms, used_weights
            )
        )
        await BrainRuntime._join_cleanup(task)  # noqa: SLF001 -- Existing retained borrower cancellation/error semantics.
        return task.result()

    async def _entry(
        self, original: JournalEntry, reference: JournalEntry | None
    ) -> BrainOrderAttempt:
        if reference is not None:
            return BrainOrderAttempt(
                original.record_hash, None, None, "BRAIN_RISK_REFERENCE_REPLAY", reference
            )
        if isinstance(original.record, DecisionRecord):
            return BrainOrderAttempt(
                original.record_hash, None, None, "BRAIN_ORIGINAL_EARLY_EVIDENCE_UNAVAILABLE"
            )
        if isinstance(original.record, DecisionRecordV3) and original.record.final_origin is None:
            return await self._early(original)
        return await self._paper(original)
