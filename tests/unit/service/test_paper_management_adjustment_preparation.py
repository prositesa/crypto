"""Actual factory TIGHTEN preparation FULL, stopped before any new stop effect.

The review is declared domain DATA. The original entry/fill/profile, Core
Pending, Risk result, native owners and preparation Writer run unchanged.
This control grants no TIGHTEN execution, native or phase acceptance credit.
"""

from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
from typing import TYPE_CHECKING, cast

import pytest

from tests.unit.service import test_paper_management_origin as origin_cases
from trader.positions.manager import DispatchState
from trader.store.audit_db import AuditLog
from trader.store.repos.paper import PaperRepository
from trader.store.repos.paper_protection import PAPER_PROTECTION_ADJUSTMENT_PREPARATION_V1
from trader.sys.service import paper_financial_source as financial_source
from trader.sys.service import paper_protection_records as records_module
from trader.sys.service import paper_protection_source as protection_source
from trader.sys.service.management_execution import NativePaperManagementExecution
from trader_domain.canonical_json import canonical_bytes
from trader_domain.clock import NS_PER_MS
from trader_domain.exec_ids import DispatchKey, DispatchPurpose
from trader_domain.exec_machine import TradeAction, TradeCommandEvidence, trade_step
from trader_domain.manage_vocab import (
    ExitCategory,
    ManageAction,
    ManageReason,
    ReviewDirective,
)
from trader_domain.paper_protection import (
    stop_adjustment_preparation,
    stop_adjustment_preparation_bytes,
)
from trader_domain.risk_records import RiskCheckRecord, canonical_json
from trader_domain.risk_verdict import VerdictDecision

if TYPE_CHECKING:
    from pathlib import Path

    from tests.unit.service import native_paper_market_peer as market_peer
    from trader.execution.protection import ProtectionDesk
    from trader.positions.manager import ManagementRecord
    from trader.risk.memory_store import DecisionReceipt
    from trader.store.audit_db import AuditHead
    from trader.store.connection import WriterConnection
    from trader.store.repos.events import OutboxEvent
    from trader.store.repos.paper_protection import PaperProtectionOrigin
    from trader.sys.service.management_runtime import (
        NativeManagementAdmission,
        NativeManagementJournalOwner,
    )
    from trader_domain.exec_journal import DispatchRecord
    from trader_domain.manage_vocab import ManageFacts
    from trader_domain.management_command import ManagementRequest
    from trader_domain.paper_ports import PaperSaved
    from trader_domain.paper_protection import PaperStopAdjustmentPreparation
    from trader_domain.risk_ports import GateAnswer

crossing_peer = origin_cases.crossing_peer
__all__ = ["crossing_peer"]


class _AfterPreparationError(RuntimeError):
    """Stop after genuine preparation retention, before the old service action guard."""


@dataclass(frozen=True)
class _Readback:
    preparation: tuple[OutboxEvent, PaperStopAdjustmentPreparation] | None
    audit: AuditHead
    saved: PaperSaved | None
    dispatches: tuple[tuple[DispatchKey, str], ...]


def _declared_review(record: ManagementRecord, facts: ManageFacts) -> ReviewDirective:
    """Explicit domain DATA; no P9 delivery or model-call authority is claimed."""
    stop = record.state.stop + record.trade.filters.tick
    assert record.state.stop < stop < facts.mark
    return ReviewDirective(
        action=ManageAction.TIGHTEN_STOP,
        category=ExitCategory.THESIS_INVALIDATED,
        state_ver=record.state.state_ver,
        stop=stop,
        reduce_fraction=None,
    )


async def _read_preparation(
    paper: PaperRepository, command: ManagementRequest, *, deadline_ns: int
) -> _Readback:
    def read(writer: WriterConnection) -> _Readback:
        prepared = PaperRepository._read_native_management_adjustment(
            paper, writer, command, deadline_ns=deadline_ns
        )
        publication = paper._risk_publication
        assert publication is not None
        return _Readback(
            prepared,
            AuditLog(writer, paper.owner.clock).head(),
            paper._financial_saved,
            publication.machine.dispatches,
        )

    return cast("_Readback", await paper.owner.run(read))


def test_actual_tighten_preparation_full_retains_first_cap_without_new_stop(  # noqa: PLR0915 -- One original financial lifetime and retained preparation proof.
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    crossing_peer: market_peer._CrossingPeer,
    capfd: pytest.CaptureFixture[str],
) -> None:
    risks: list[tuple[ManagementRequest, DecisionReceipt]] = []
    preparations: list[tuple[OutboxEvent, PaperStopAdjustmentPreparation]] = []
    original_begin = protection_source.begin_stage

    def observe_risk(
        command: ManagementRequest, answer: GateAnswer, receipt: DecisionReceipt
    ) -> None:
        assert command.step.action is ManageAction.TIGHTEN_STOP
        assert command.step.reason is ManageReason.REVIEW_TIGHTEN
        assert command.operation_horizon is not None
        assert answer.verdict.decision is VerdictDecision.APPROVED, answer.verdict
        assert receipt.answer == answer
        check = receipt.records[-1]
        assert isinstance(check, RiskCheckRecord)
        check.verify()
        assert canonical_json(check.intent) == canonical_json(command.intent)
        risks.append((command, receipt))

    async def begin_stage(  # noqa: PLR0913, PLR0915 -- Preserve the real stage constructor and first-FULL/duplicate/status lifetime.
        binding: protection_source._ProtectionBinding,
        origin: PaperProtectionOrigin,
        desk: ProtectionDesk,
        *,
        deadline_ns: int,
        verify_deadline_ms: int,
        management_core: NativeManagementJournalOwner | None = None,
        management_admission: NativeManagementAdmission | None = None,
        journal_deadline_ns: int | None = None,
    ) -> protection_source._ProtectionStage:
        stage = await original_begin(
            binding,
            origin,
            desk,
            deadline_ns=deadline_ns,
            verify_deadline_ms=verify_deadline_ms,
            management_core=management_core,
            management_admission=management_admission,
            journal_deadline_ns=journal_deadline_ns,
        )
        command = stage.origin.management_command
        if command is None or command.step.action is not ManageAction.TIGHTEN_STOP:
            return stage
        assert len(risks) == 1
        assert risks[0][0] == command
        assert command.step.stop is not None
        horizon = command.operation_horizon
        assert horizon is not None
        cover = stage.cover
        assert cover is not None
        assert desk.cover(cover.trade.trade_id) is cover
        lock = desk._locks.get(cover.trade.trade_id)
        assert lock is None or not lock.locked()
        before, old_algo = cover.trade, cover.algo
        assert old_algo is not None
        original_cover = records_module.cover_bytes(cover)
        admission = stage.management_admission
        assert admission is not None
        assert admission._command == command
        bound = stage.journal_deadline_ns
        assert bound is not None
        scope = financial_source._CHECK_SOURCE(binding.source).bound[0]
        paper = financial_source._paper(scope)
        initial = await _read_preparation(paper, command, deadline_ns=bound)
        assert initial.preparation is None
        assert initial.saved is not None
        key = DispatchKey(command.intent.intent_id, DispatchPurpose.PROTECT_STOP, 0, 0)
        assert binding.records.record(key) is None
        # Only the actual Desk clock and registered replacement gap are used.
        # The original native stop remains installed throughout preparation.
        from trader.execution.protection import _stop_probe  # noqa: PLC0415 -- The same existing Desk probe, never a manufactured native request.

        evidence = TradeCommandEvidence(
            TradeAction.ADJUST,
            _stop_probe(old_algo.request, command.step.stop),
            desk._now(),
            None,
        )
        moved = trade_step(before, evidence)[0]
        window = desk._now() + desk._keys.replace_max_gap_ms * NS_PER_MS
        cap = await binding.records.checkpoint_adjustment(
            desk, before, evidence, moved, deadline_ns=window
        )
        first = await _read_preparation(paper, command, deadline_ns=bound)
        assert first.preparation is not None
        event, prepared = first.preparation
        assert event.kind == PAPER_PROTECTION_ADJUSTMENT_PREPARATION_V1
        assert first.audit.sequence == initial.audit.sequence + 1
        assert event.audit_sequence == first.audit.sequence
        encoded = stop_adjustment_preparation_bytes(prepared)
        assert canonical_bytes(event.payload) == encoded
        assert stop_adjustment_preparation(encoded) == prepared
        assert prepared.management_command == command
        assert prepared.before_cover_json.encode("ascii") == original_cover
        assert (prepared.before, prepared.evidence, prepared.moved) == (before, evidence, moved)
        assert prepared.management_risk_check == stage.origin.management_risk_check
        assert prepared.core_record_ref == admission._reference
        assert prepared.core_record_revision == admission._record.revision
        assert prepared.core_record_sha256 == sha256(admission._document).hexdigest()
        assert prepared.boot_id == horizon.boot_id == admission._measured.boot_id
        assert (
            prepared.time_namespace == horizon.time_namespace == admission._measured.time_namespace
        )
        assert prepared.replace_max_gap_ms == desk._keys.replace_max_gap_ms
        assert prepared.window_deadline_mono_ns == window
        assert prepared.replacement_deadline_mono_ns == cap == min(horizon.deadline_mono_ns, window)
        assert horizon.issued_mono_ns <= prepared.prepared_mono_ns < cap
        assert first.saved == initial.saved
        assert first.dispatches == initial.dispatches
        assert records_module.cover_bytes(cover) == original_cover
        assert cover.trade is before
        assert cover.algo is old_algo
        assert binding.records.record(key) is None
        duplicate_cap = await binding.records.checkpoint_adjustment(
            desk, before, evidence, moved, deadline_ns=window
        )
        duplicate = await _read_preparation(paper, command, deadline_ns=bound)
        assert duplicate_cap == cap
        assert duplicate.preparation == first.preparation
        assert duplicate.audit == first.audit
        assert duplicate.saved == initial.saved
        assert duplicate.dispatches == initial.dispatches
        assert records_module.cover_bytes(cover) == original_cover
        assert binding.records.record(key) is None
        operation_id = binding.economic.venue._dispatch_id(key)
        state, sequence, record, saved = cast(
            "tuple[str | None, int, DispatchRecord | None, PaperSaved | None]",
            await paper.owner.run(
                lambda writer: PaperRepository._read_native_management_status(
                    paper, writer, command, operation_id, deadline_ns=bound
                )
            ),
        )
        assert (state, sequence, record, saved) == ("PREPARED", event.audit_sequence, None, None)
        execution = admission._runtime._manager._execution
        assert type(execution) is NativePaperManagementExecution
        assert execution._core is stage.management_core
        assert execution._protection._owner.desk is desk
        progress = await execution._status(command, bound)
        assert progress.state is DispatchState.UNKNOWN
        assert progress.sequence == event.audit_sequence
        assert progress.cumulative_filled == 0
        preparations.append(first.preparation)
        raise _AfterPreparationError("actual stop preparation FULL retained before native movement")

    monkeypatch.setattr(protection_source, "begin_stage", begin_stage)
    with pytest.raises(_AfterPreparationError, match="actual stop preparation FULL retained"):
        origin_cases._run_original_ai_management(
            tmp_path,
            monkeypatch,
            crossing_peer,
            capfd,
            declared_review_signal=_declared_review,
            tighten_submit_probe=observe_risk,
        )
    assert len(risks) == 1
    assert len(preparations) == 1
