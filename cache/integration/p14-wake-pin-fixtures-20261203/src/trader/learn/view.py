"""LearningCenter's bounded read projection of original GATE and current adaptation DATA."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from trader.learn.gate.models import EpochState, GateResult, GateRun
from trader.learn.memory.native_store import original_deadline, original_owner_job
from trader.store.audit_db import AuditIntegrityError
from trader.store.repos.learn_view import MAX_PAGE_BYTES, MAX_ROW_BYTES, MAX_ROWS
from trader_domain.learn_stage import ProbationVerdict

if TYPE_CHECKING:
    from trader.learn.gate.models import PendingGateAction
    from trader.store.repos.learn_adapt import AdaptSnapshot
    from trader.store.repos.learn_view import (
        LearningAuditRef,
        LearningInputRef,
        LearnViewRepository,
        StoredLearningRun,
    )
    from trader_domain.learn_admission import AdmissionVerdict
    from trader_domain.learn_rollback import RollbackDecision
    from trader_domain.learn_stage import PreRegistration, Stage, StageState


@dataclass(frozen=True, slots=True)
class LearningEvidenceRef:
    stage: str
    source: str
    evidence_sha256: str
    verdict_sha256: str
    reason_codes: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class LearningRunView:
    run_id: str
    revision: int
    proposal_id: str | None
    lineage_id: str | None
    variant_ref: str | None
    stage: Stage | str | None
    status: str | None
    before_sha256: str | None
    stage_state: StageState | None
    audit: LearningAuditRef
    preregistration: PreRegistration | None
    prereg_sha256: str | None
    policy_sha256: str | None
    entry_sha256: str | None
    operation_id: str | None
    result_sha256: str | None
    input_refs: tuple[LearningInputRef, ...]
    evidence_refs: tuple[LearningEvidenceRef, ...] | None
    epoch: EpochState | None
    epoch_key: str | None
    epoch_revision: int | None
    epoch_audit: LearningAuditRef | None
    window_close_ns: int | None
    pending_actions: tuple[PendingGateAction, ...] | None
    probation: ProbationVerdict | None
    rollback: RollbackDecision | None
    admission: AdmissionVerdict | None
    original_reason_codes: tuple[str, ...]
    missing_reasons: tuple[str, ...]
    # No original example/P1 key is stored on GateRun. A lineage match would
    # invent this causal join, so the read projection deliberately leaves it absent.
    autopsy_ref: None = None
    autopsy_reason: str = "EXACT_AUTOPSY_JOIN_UNAVAILABLE"


@dataclass(frozen=True, slots=True)
class LearningViewPage:
    runs: tuple[LearningRunView, ...]
    next_cursor: str
    has_more: bool
    scanned_count: int
    gate_audit_highwater: int
    captured_core_utc_ns: int
    adaptation_current: AdaptSnapshot | None
    adaptation_current_pointer_audit: LearningAuditRef | None
    adaptation_current_control_event_audit: LearningAuditRef | None
    missing_reasons: tuple[str, ...]
    source_payload_bytes: int
    row_payload_budget_bytes: int = MAX_ROW_BYTES
    page_payload_budget_bytes: int = MAX_PAGE_BYTES


def _original_reason_codes(run: GateRun) -> tuple[str, ...]:
    reasons = {
        reason.value
        for verdict in (run.study, run.paper, run.admission)
        if verdict is not None
        for reason in verdict.refusals
    }
    reasons.update(reason.value for item in run.evidence for reason in item.verdict.refusals)
    return tuple(sorted(reasons))


def _project(row: StoredLearningRun) -> LearningRunView:
    run = None if row.run_json is None else GateRun.from_bytes(row.run_json)
    epoch = None if row.epoch_json is None else EpochState.from_bytes(row.epoch_json)
    result = None if row.result_json is None else GateResult.from_bytes(row.result_json)
    if run is not None and (
        run.run_id != row.run_id
        or run.proposal_id != row.proposal_id
        or run.prereg.lineage_id != row.lineage_id
        or run.variant_ref != row.variant_ref
    ):
        raise AuditIntegrityError("LEARN_VIEW_ORIGINAL_RUN_PROJECTION_MISMATCH")
    if result is not None and (result.run != run or result.run_revision != row.revision):
        raise AuditIntegrityError("LEARN_VIEW_ORIGINAL_RESULT_PROJECTION_MISMATCH")
    if epoch is not None and (run is None or epoch.lineage_id != run.prereg.lineage_id):
        raise AuditIntegrityError("LEARN_VIEW_ORIGINAL_EPOCH_PROJECTION_MISMATCH")
    reasons = list(row.reasons)
    if result is None:
        reasons.append("ORIGINAL_GATE_RESULT_UNAVAILABLE")
    if run is None:
        reasons.append("ORIGINAL_RUN_DETAILS_UNAVAILABLE")
    elif len(row.inputs) != len(run.input_ids):
        reasons.append("ORIGINAL_INPUT_REFS_UNAVAILABLE")
    if any(
        item.source_event_id is None or item.source_sha256 is None or item.original_refs is None
        for item in row.inputs
    ):
        reasons.append("ORIGINAL_INPUT_DETAILS_UNAVAILABLE")
    if epoch is None:
        reasons.append("ORIGINAL_EPOCH_UNAVAILABLE")
    evidence = None
    probation = None
    original_reasons: tuple[str, ...] = ()
    if run is not None:
        evidence = tuple(
            LearningEvidenceRef(
                item.verdict.stage,
                item.source.value,
                item.digest(),
                item.verdict.digest(),
                tuple(reason.value for reason in item.verdict.refusals),
            )
            for item in run.evidence
        )
        original_reasons = _original_reason_codes(run)
        if run.status == "REFUSED" and not original_reasons:
            reasons.append("REFUSAL_DETAILS_NOT_STORED")
        probation = next(
            (
                item.verdict
                for item in reversed(run.evidence)
                if isinstance(item.verdict, ProbationVerdict)
            ),
            None,
        )
    return LearningRunView(
        run_id=row.run_id,
        revision=row.revision,
        proposal_id=row.proposal_id,
        lineage_id=row.lineage_id,
        variant_ref=row.variant_ref,
        stage=row.stage if run is None else run.stage.stage,
        status=row.status if run is None else run.status,
        before_sha256=None if run is None else run.before_hash,
        stage_state=None if run is None else run.stage,
        audit=row.audit,
        preregistration=None if run is None else run.prereg,
        prereg_sha256=None if run is None else run.prereg.prereg_hash,
        policy_sha256=None if run is None else run.policies.content_hash,
        entry_sha256=None if run is None else run.entry.digest(),
        operation_id=None if result is None else result.operation_id,
        result_sha256=None if result is None else result.digest(),
        input_refs=row.inputs,
        evidence_refs=evidence,
        epoch=epoch,
        epoch_key=row.epoch_key,
        epoch_revision=row.epoch_revision,
        epoch_audit=row.epoch_audit,
        window_close_ns=None if run is None else run.window_close_ns,
        pending_actions=None if run is None else run.pending_actions,
        probation=probation,
        rollback=None if run is None else run.rollback,
        admission=None if run is None else run.admission,
        original_reason_codes=original_reasons,
        missing_reasons=tuple(sorted(set(reasons))),
    )


class LearningCenter:
    """Read original status/stage, without inventing acceptance or executable rule authority.

    Manual training rows are never joined into this automated GATE view. Any
    exclusions and refusals remain those of the original stored gate verdicts.
    The adaptation snapshot is current at this Writer call, independently of
    the caller's possibly historical gate audit cut.
    """

    def __init__(self, repository: LearnViewRepository) -> None:
        self.repository = repository

    async def page(
        self,
        *,
        deadline_ns: int,
        after_run_id: str = "",
        gate_audit_highwater: int | None = None,
        limit: int = MAX_ROWS,
    ) -> LearningViewPage:
        original = await original_owner_job(
            self.repository.owner,
            self.repository.clock,
            lambda: self.repository.page(
                deadline_ns=deadline_ns,
                after_run_id=after_run_id,
                gate_audit_highwater=gate_audit_highwater,
                limit=limit,
            ),
            deadline_ns=deadline_ns,
        )
        rows = []
        for row in original.rows:
            original_deadline(self.repository.clock, deadline_ns)
            rows.append(_project(row))
            original_deadline(self.repository.clock, deadline_ns)
        result = LearningViewPage(
            runs=tuple(rows),
            next_cursor=original.next_cursor,
            has_more=original.has_more,
            scanned_count=original.scanned_count,
            gate_audit_highwater=original.gate_audit_highwater,
            captured_core_utc_ns=original.captured_core_utc_ns,
            adaptation_current=original.adaptation_current,
            adaptation_current_pointer_audit=original.adaptation_current_pointer_audit,
            adaptation_current_control_event_audit=original.adaptation_current_control_event_audit,
            missing_reasons=original.reasons,
            source_payload_bytes=original.payload_bytes,
        )
        original_deadline(self.repository.clock, deadline_ns)
        return result
