"""Actual read-only Store cuts and bounded payloads; controlled inputs attest no producer."""

from __future__ import annotations

import asyncio
from decimal import Decimal
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.learn import test_learn_rollback as rollback
from tests.unit.learn.runtime import test_gate_runtime as gate_cases
from tests.unit.learn.runtime.test_gate_runtime import owner
from trader.learn.gate.models import (
    FeatureUse,
    GatePolicies,
    MonitorInput,
    RegisterInput,
    run_identity,
)
from trader.learn.gate.runtime import ChangeGate
from trader.learn.view import LearningCenter
from trader.store.audit_db import AuditContext, AuditLog
from trader.store.repos.base import RepositoryError, outbox_pending
from trader.store.repos.learn_training import LearnTrainingRepository
from trader.store.repos.learn_view import MAX_PAGE_BYTES, MAX_ROW_BYTES, LearnViewRepository
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.clock import ManualClock
from trader_domain.learn_admission import AdmissionCandidate, AdmissionScope
from trader_domain.learn_gate import DAY_NS
from trader_domain.learn_queue import QueueEntry
from trader_domain.learn_stage import EvidenceBook, PreRegistration, Stage

if TYPE_CHECKING:
    from trader.learn.gate.models import GateResult
    from trader.learn.view import LearningViewPage
    from trader.store.connection import WriterConnection
    from trader.store.writer_thread import WriterThread

__all__ = ["owner"]


def _deadline(owner: WriterThread) -> int:
    return FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000 + owner.clock.monotonic_ns()


def _page(
    owner: WriterThread,
    *,
    after_run_id: str = "",
    gate_audit_highwater: int | None = None,
    limit: int = 64,
) -> LearningViewPage:
    return asyncio.run(
        LearningCenter(LearnViewRepository(owner)).page(
            deadline_ns=_deadline(owner),
            after_run_id=after_run_id,
            gate_audit_highwater=gate_audit_highwater,
            limit=limit,
        )
    )


def _register(owner: WriterThread, ordinal: int, *, features: int = 0) -> GateResult:
    original = gate_cases.registration()
    policies = GatePolicies(
        **(
            original.policies.model_dump()
            | {
                "trigger_features": tuple(
                    FeatureUse(name=f"actual-fixture-feature-{i:05}", classification="OBSERVED")
                    for i in range(features)
                )
            }
        )
    ).bind()
    lineage = f"original-lineage-{ordinal}"
    prereg = PreRegistration(
        **(
            original.prereg.model_dump()
            | {"lineage_id": lineage, "policy_hash": policies.content_hash}
        )
    )
    scope = AdmissionScope(
        **(original.entry.candidate.scope.model_dump() | {"lineage_id": lineage})
    )
    candidate = AdmissionCandidate(**(original.entry.candidate.model_dump() | {"scope": scope}))
    entry = QueueEntry(
        **(
            original.entry.model_dump()
            | {"candidate": candidate, "proposal_id": "prp_" + str(ordinal).zfill(26)}
        )
    )
    payload = RegisterInput(
        **(original.model_dump() | {"entry": entry, "prereg": prereg, "policies": policies})
    )
    source = gate_cases.original(
        payload,
        input_id=f"original-registration-{ordinal}",
        run_id=run_identity(prereg, payload.variant_ref),
        at_ns=prereg.registered_ns,
        source=EvidenceBook.PAPER,
    )
    gate_cases.persist(owner, source)
    return ChangeGate(LearnTrainingRepository(owner)).consume(
        source.input_id, operation_id=f"original-register-{ordinal}"
    )


def test_original_run_epoch_refs_and_unknown_joins_are_read_without_an_effect(
    owner: WriterThread,
) -> None:
    original = gate_cases.start(owner)
    before = owner.call(lambda writer: AuditLog(writer, owner.clock).head())
    page = _page(owner)
    assert page.scanned_count == 1
    assert len(page.runs) == 1
    view = page.runs[0]
    assert view.run_id == original.run.run_id
    assert view.proposal_id == original.run.proposal_id
    assert view.lineage_id == original.run.prereg.lineage_id
    assert view.variant_ref == original.run.variant_ref
    assert view.stage is Stage.S0_PROPOSED
    assert view.status == "WAITING"
    assert view.preregistration == original.run.prereg
    assert view.prereg_sha256 == original.run.prereg.prereg_hash
    assert view.policy_sha256 == original.run.policies.content_hash
    assert view.entry_sha256 == original.run.entry.digest()
    assert view.result_sha256 == original.digest()
    assert view.epoch == original.epoch
    assert view.epoch_revision == original.epoch_revision
    assert view.epoch_audit == view.audit
    assert view.pending_actions == ()
    assert view.evidence_refs == ()
    assert view.autopsy_ref is None
    assert view.autopsy_reason == "EXACT_AUTOPSY_JOIN_UNAVAILABLE"
    assert view.input_refs[0].input_id == "registered"
    assert view.input_refs[0].source_event_id == "original:registered"
    assert view.input_refs[0].source_sha256 is not None
    (specific,) = owner.call(
        lambda writer: writer.query(
            "SELECT row_hash,ts_utc_ns FROM audit_log WHERE seq=?", (view.audit.sequence,)
        )
    )
    assert (view.audit.row_hash, view.audit.utc_ns) == specific
    assert owner.call(lambda writer: AuditLog(writer, owner.clock).head()) == before


def test_pinned_gate_cut_keeps_original_run_and_epoch_after_a_new_revision(
    owner: WriterThread,
) -> None:
    original = gate_cases.start(owner)
    pinned = _page(owner)
    later = gate_cases.replay(owner, original)
    old = _page(owner, gate_audit_highwater=pinned.gate_audit_highwater)
    current = _page(owner)
    assert old.runs[0].revision == original.run_revision
    assert old.runs[0].epoch == original.epoch
    assert old.runs[0].result_sha256 == original.digest()
    assert current.runs[0].revision == later.run_revision
    assert current.runs[0].epoch == later.epoch
    assert current.gate_audit_highwater > old.gate_audit_highwater


def test_core_utc_can_move_back_without_reordering_the_causal_audit_cut(
    owner: WriterThread,
) -> None:
    original = gate_cases.start(owner)
    first = _page(owner)
    clock = owner.clock
    assert isinstance(clock, ManualClock)
    clock.step_utc_ns(-10)
    second = _page(owner, gate_audit_highwater=first.gate_audit_highwater)
    assert second.captured_core_utc_ns == first.captured_core_utc_ns - 10
    assert second.runs == first.runs
    assert second.runs[0].audit.utc_ns > second.captured_core_utc_ns
    assert second.gate_audit_highwater == first.gate_audit_highwater
    assert second.runs[0].run_id == original.run.run_id


def test_current_adaptation_is_read_from_the_same_writer_separately_from_gate_cut(
    owner: WriterThread,
) -> None:
    from tests.unit.learn.runtime.test_adapt_runtime import seed_component  # noqa: PLC0415 -- Reuse the explicit Writer component, never a fake native Core identity.

    gate_cases.start(owner)
    first = _page(owner)
    manifest = seed_component(owner)
    second = _page(owner, gate_audit_highwater=first.gate_audit_highwater)
    assert first.adaptation_current is not None
    assert first.adaptation_current.manifest is None
    assert second.adaptation_current is not None
    assert second.adaptation_current.manifest == manifest
    assert second.adaptation_current_pointer_audit is not None
    assert second.adaptation_current_pointer_audit.sequence > second.gate_audit_highwater
    assert second.adaptation_current_control_event_audit == second.adaptation_current_pointer_audit
    assert second.runs == first.runs


def test_current_pointer_and_control_audits_remain_specific_after_system_hold(
    owner: WriterThread,
) -> None:
    from tests.unit.learn.runtime.test_adapt_runtime import seed_component  # noqa: PLC0415 -- Actual Writer fixture, never native Core identity.

    manifest = seed_component(owner)
    initial = _page(owner)
    assert initial.adaptation_current is not None
    assert initial.adaptation_current.event_json is not None
    before = loads_strict(initial.adaptation_current.event_json)
    assert isinstance(before, dict)
    control = before["control"]
    assert isinstance(control, dict)
    event = before | {
        "event_id": "chg_" + "1" * 26,
        "sequence": 2,
        "kind": "SAFE_HOLD",
        "control": control | {"safe_holds": ["original-system-control-hold"]},
    }

    def component_control(writer: WriterConnection) -> int:
        # This is the actual audit/event/outbox component of control(), using
        # the same Writer and FULL; it makes no native SYSTEM UID claim.
        with writer.transaction():
            context = AuditContext("SYSTEM", "AdaptActivator")
            audit = AuditLog(writer, owner.clock).append_pending(
                "ADAPT_CONTROL",
                {"adaptation_event": event},
                context,
                input_ref=str(event["event_id"]),
            )
            writer.execute(
                "INSERT INTO learn_adapt_event(event_id,sequence,kind,event_json,audit_seq) "
                "VALUES(?,?,?,?,?)",
                (
                    str(event["event_id"]),
                    2,
                    "SAFE_HOLD",
                    canonical_bytes(event).decode("ascii"),
                    audit.sequence,
                ),
            )
            outbox_pending(writer, owner.clock, context, "ADAPT_CONTROL", event, audit.sequence)
            return audit.sequence

    control_sequence = owner.call(component_control)
    unrelated = owner.call(
        lambda writer: AuditLog(writer, owner.clock).append(
            "UNRELATED_VIEW_CONTROL_TEST", {}, AuditContext("SYSTEM", "unit.unrelated")
        )
    )
    current = _page(owner)
    assert current.adaptation_current is not None
    assert current.adaptation_current.manifest == manifest
    assert current.adaptation_current.config_version == initial.adaptation_current.config_version
    assert current.adaptation_current.event_sequence == 2
    assert current.adaptation_current.event_json == canonical_bytes(event)
    assert current.adaptation_current_pointer_audit == initial.adaptation_current_pointer_audit
    assert current.adaptation_current_control_event_audit is not None
    assert current.adaptation_current_control_event_audit.sequence == control_sequence
    assert control_sequence < unrelated.sequence
    (specific,) = owner.call(
        lambda writer: writer.query(
            "SELECT row_hash,ts_utc_ns FROM audit_log WHERE seq=?", (control_sequence,)
        )
    )
    assert (
        current.adaptation_current_control_event_audit.row_hash,
        current.adaptation_current_control_event_audit.utc_ns,
    ) == specific


def test_oversized_run_yields_metadata_then_cursor_continues_without_loading_its_tree(
    owner: WriterThread,
) -> None:
    large = _register(owner, 1, features=4000)
    small = _register(owner, 2)
    page = _page(owner, limit=1)
    next_page = _page(
        owner,
        limit=1,
        after_run_id=page.next_cursor,
        gate_audit_highwater=page.gate_audit_highwater,
    )
    projected = {row.run_id: row for row in (*page.runs, *next_page.runs)}
    assert set(projected) == {large.run.run_id, small.run.run_id}
    assert projected[large.run.run_id].preregistration is None
    assert "RUN_PAYLOAD_BUDGET" in projected[large.run.run_id].missing_reasons
    assert projected[large.run.run_id].audit.sequence > 0
    assert projected[small.run.run_id].prereg_sha256 == small.run.prereg.prereg_hash
    assert page.has_more
    assert not next_page.has_more
    assert page.scanned_count == next_page.scanned_count == 1


def test_page_budget_stops_before_the_unreturned_raw_row_and_resume_loses_nothing(
    owner: WriterThread,
) -> None:
    expected = {_register(owner, i, features=1000).run.run_id for i in range(1, 13)}
    first = _page(owner)
    assert first.has_more
    assert "PAGE_PAYLOAD_BUDGET" in first.missing_reasons
    assert 0 < len(first.runs) < len(expected)
    seen = {row.run_id for row in first.runs}
    page = first
    while page.has_more:
        resumed = _page(
            owner,
            after_run_id=page.next_cursor,
            gate_audit_highwater=first.gate_audit_highwater,
        )
        assert resumed.next_cursor > page.next_cursor
        assert not seen.intersection(row.run_id for row in resumed.runs)
        assert resumed.source_payload_bytes <= MAX_PAGE_BYTES
        seen.update(row.run_id for row in resumed.runs)
        page = resumed
    assert seen == expected
    assert first.row_payload_budget_bytes == MAX_ROW_BYTES


def test_original_pending_hard_action_and_s3_state_remain_visible(owner: WriterThread) -> None:
    original = gate_cases.probation(owner)
    run = original.run
    source = gate_cases.original(
        MonitorInput(
            kind="MONITOR",
            proposal_id=run.proposal_id,
            variant_ref=run.variant_ref,
            facts=rollback.facts(paired_cs_upper_r=Decimal("-0.01"), cost_ratio=None),
        ),
        input_id="original-hard-view",
        run_id=run.run_id,
        at_ns=gate_cases.PAPER_CUT + DAY_NS,
        source=EvidenceBook.PAPER,
    )
    gate_cases.persist(owner, source)
    actual = ChangeGate(LearnTrainingRepository(owner)).consume(
        source.input_id, operation_id="original-hard-view"
    )
    page = _page(owner)
    view = page.runs[0]
    assert view.stage is Stage.S3_PROBATION
    assert view.status == "ROLLBACK_REQUIRED"
    assert view.rollback == actual.run.rollback
    assert view.pending_actions == actual.run.pending_actions
    assert view.pending_actions
    assert view.pending_actions[0].source_event_id == source.source_event_id
    assert view.pending_actions[0].source_sha256 == source.source_sha256
    assert view.evidence_refs is not None
    assert len(view.evidence_refs) == len(actual.run.evidence)


def test_page_refuses_unbounded_count_and_retains_original_deadline(owner: WriterThread) -> None:
    repo = LearnViewRepository(owner)
    with pytest.raises(RepositoryError, match="LEARN_VIEW_PAGE_REFUSED"):
        repo.page(limit=65, deadline_ns=_deadline(owner))
    with pytest.raises(TimeoutError, match="ORIGINAL_DEADLINE"):
        repo.page(deadline_ns=0)
