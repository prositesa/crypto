"""SYSTEM codec MODEL controls and real native unissued-work refusal.

MODEL uses original P4 calculation/strict wire producers, never native approval,
actor issuance or a physical SYSTEM FULL. Genuine issued SYSTEM/setting outcome
controls follow the actual supplier union; no readiness is inferred here.
"""

from __future__ import annotations

import asyncio
from dataclasses import replace
from hashlib import sha256
from typing import TYPE_CHECKING, cast

import pytest

from tests.unit.risk import test_native_paper_prepared_entry as prepared_cases
from tests.unit.risk.test_native_paper_entry_kernel import _entry_data
from trader.adapters.binance.trade_endpoints import WRITE_TABLE
from trader.execution.engine import request_id
from trader.risk.native_paper import encode_paper_root
from trader.store.audit_db import AuditIntegrityError, AuditLog
from trader.store.repos.base import RepositoryConflictError
from trader.store.repos.paper import PaperRepository
from trader.store.repos.paper_risk import (
    PaperRiskEvent,
    PaperRiskPublication,
    _native_system_journal_value,
    _next_machine,
    _PaperMachineState,
)
from trader_domain.binance_write import build_write_request
from trader_domain.canonical_json import canonical_bytes
from trader_domain.exec_ids import DispatchKey, DispatchPurpose
from trader_domain.exec_journal import DispatchRecord
from trader_domain.exec_machine import LocalAction, LocalEvidence
from trader_domain.exec_plan import _native_paper_setting_envelope
from trader_domain.guard_wire import GateEffect, encode
from trader_domain.paper_financial import decode_financial, encode_financial
from trader_domain.risk_records import plain_object
from trader_domain.risk_replay import DecisionContextV3
from trader_domain.venue_models import SettingRequest
from trader_domain.venue_write_binding import WriteOperation

if TYPE_CHECKING:
    from trader.risk.native_paper import NativePaperWork
    from trader_domain.paper_financial import PaperFinancialCut

financial_case = prepared_cases.financial_case
__all__ = ["financial_case"]


def _model_setting() -> tuple[
    PaperRiskPublication, PaperFinancialCut, DispatchRecord, dict[str, object]
]:
    root, known, primary, _event, source, _parent = _entry_data()
    assert known.context is not None
    context = DecisionContextV3.from_bytes(
        known.context.context_bytes, expected_context_hash=known.context.context_hash
    )
    original = context.payload.decision
    approval = known.answer.approval
    assert approval is not None
    key = DispatchKey(approval.intent_id, DispatchPurpose.SETTING_LEVERAGE, 0, 0)
    request = SettingRequest(
        scope=primary.scope,
        key=primary.instrument,
        dispatch_key=key,
        leverage=approval.target_leverage,
        margin_type=None,
    )
    envelope = replace(
        _native_paper_setting_envelope()(approval),
        effect=GateEffect.SETTING,
        target_leverage=request.leverage,
        margin_type=None,
        declared_stop=None,
        worst_entry_price=None,
    )
    row = next(
        r
        for r in WRITE_TABLE
        if r.operation is WriteOperation.LEVERAGE and r.segment is request.scope.segment
    )
    wire = build_write_request(
        WriteOperation.LEVERAGE,
        request,
        endpoint_id=row.endpoint_id,
        request_id=request_id(key),
        client_id=request_id(key),
        envelope=envelope,
    )
    raw = encode(wire)
    record = DispatchRecord(
        key=key,
        scope=request.scope,
        instrument=request.key,
        family=approval.family,
        kind=None,
        client_id=None,
        canonical_request=raw,
        request_hash=sha256(raw).hexdigest(),
        side=None,
        quantity=None,
        reduce_only=False,
        origin=envelope.origin,
        trade_id=None,
        safety_exit=False,
        journal_source="DB",
        recv_window_ms=primary.recv_window_ms,
        horizon_local_ns=primary.horizon_local_ns,
        gate_request_sha256=sha256(raw).hexdigest(),
        tx2_boot_id=primary.tx2_boot_id,
        sign_ts_ms=None,
    )
    cut = decode_financial(source.economic_source.cut_json.encode("ascii"))
    root_bytes = encode_paper_root(root)
    genesis = PaperRiskEvent(
        format="trader.paper-risk-publication.v2",
        operation="GENESIS",
        parent_publication_id=None,
        policy_sha256=cut.policy_sha256,
        economic_event_id=source.economic_event_id,
        economic_audit_sequence=source.economic_audit_sequence,
        economic_cut_sha256=sha256(encode_financial(cut)).hexdigest(),
        risk_codec="ROOT",
        risk_json=root_bytes.decode("ascii"),
        risk_payload_sha256=sha256(root_bytes).hexdigest(),
        risk_audit_sequences=(),
        dispatch_previous_sha256=None,
        dispatch_json=None,
        effects={},
        order_previous_sha256=None,
        order_json=None,
        order_evidence_json=None,
        plan_origin_json=None,
    )
    current = PaperRiskPublication("b" * 64, 1, genesis, _PaperMachineState())
    origin: dict[str, object] = {
        "format": "trader.native-setting-origin.v1",
        "phase": "TX1",
        "intent_json": canonical_bytes(plain_object(original.intent)).decode("ascii"),
        "answer_json": canonical_bytes(plain_object(known.answer)).decode("ascii"),
        "inputs_json": canonical_bytes(plain_object(original.inputs)).decode("ascii"),
        "limits_json": canonical_bytes(plain_object(original.limits)).decode("ascii"),
        "request_json": canonical_bytes(plain_object(request)).decode("ascii"),
        "record_json": canonical_bytes(record.body()).decode("ascii"),
        "outcome_json": None,
    }
    return current, cut, record, origin


def _phase(origin: dict[str, object], phase: str, record: DispatchRecord) -> str:
    return canonical_bytes(
        origin | {"phase": phase, "record_json": canonical_bytes(record.body()).decode("ascii")}
    ).decode("ascii")


def _advance(current: PaperRiskPublication, value: PaperRiskEvent) -> PaperRiskPublication:
    return PaperRiskPublication(
        sha256(value.to_bytes()).hexdigest(),
        current.audit_sequence + 1,
        value,
        _next_machine(value, current.machine),
    )


def test_model_system_tx1_replays_created_without_order_or_h1_step() -> None:
    current, cut, record, origin = _model_setting()
    value = _native_system_journal_value(
        current, cut, record, None, origin_json=_phase(origin, "TX1", record)
    )
    after = _advance(current, value)
    assert after.machine.dispatch_states == ((record.key, "CREATED"),)
    assert after.machine.orders == ()
    assert value.risk_codec == "UNCHANGED"
    assert value.risk_json is None
    assert value.risk_audit_sequences == ()
    assert value.order_json is None
    assert value.order_previous_sha256 is None
    assert PaperRiskEvent.from_bytes(value.to_bytes()) == value
    assert current.machine.dispatches == ()


def test_model_system_tx2_reuses_original_local_evidence_and_no_order() -> None:
    current, cut, record, origin = _model_setting()
    created = _advance(
        current,
        _native_system_journal_value(
            current, cut, record, None, origin_json=_phase(origin, "TX1", record)
        ),
    )
    signed = replace(record, sign_ts_ms=1)
    evidence = LocalEvidence(LocalAction.TX2_COMMITTED, 1, 1, record.horizon_local_ns)
    value = _native_system_journal_value(
        created, cut, signed, evidence, origin_json=_phase(origin, "TX2", signed)
    )
    after = _advance(created, value)
    assert after.machine.dispatch_states == ((record.key, "SENT"),)
    assert after.machine.orders == ()
    assert value.risk_codec == "UNCHANGED"
    assert value.risk_json is None
    assert dict(created.machine.dispatch_states)[record.key] == "CREATED"
    assert PaperRiskEvent.from_bytes(value.to_bytes()) == value


@pytest.mark.parametrize("action", [LocalAction.NOT_SENT, LocalAction.RESTART_NO_TX2])
def test_model_system_o2_never_releases_a_primary_reservation(action: LocalAction) -> None:
    current, cut, record, origin = _model_setting()
    created = _advance(
        current,
        _native_system_journal_value(
            current, cut, record, None, origin_json=_phase(origin, "TX1", record)
        ),
    )
    value = _native_system_journal_value(
        created, cut, record, LocalEvidence(action, 1), origin_json=_phase(origin, "O2", record)
    )
    after = _advance(created, value)
    assert after.machine.dispatch_states == ((record.key, "NOT_SENT"),)
    assert after.machine.orders == ()
    assert value.risk_json is None
    assert value.risk_audit_sequences == ()
    assert value.effects == {}


def test_model_system_o2_cannot_rearm_an_original_sent_dispatch() -> None:
    current, cut, record, origin = _model_setting()
    created = _advance(
        current,
        _native_system_journal_value(
            current, cut, record, None, origin_json=_phase(origin, "TX1", record)
        ),
    )
    signed = replace(record, sign_ts_ms=1)
    sent = _advance(
        created,
        _native_system_journal_value(
            created,
            cut,
            signed,
            LocalEvidence(LocalAction.TX2_COMMITTED, 1, 1, record.horizon_local_ns),
            origin_json=_phase(origin, "TX2", signed),
        ),
    )
    with pytest.raises(AuditIntegrityError, match="PAPER_NATIVE_O2_FROM_STATE_REFUSED"):
        _native_system_journal_value(
            sent,
            cut,
            signed,
            LocalEvidence(LocalAction.NOT_SENT, 2),
            origin_json=_phase(origin, "O2", signed),
        )
    assert sent.machine.dispatch_states == ((record.key, "SENT"),)


def test_model_system_refuses_missing_original_setting_origin() -> None:
    current, cut, record, _origin = _model_setting()
    with pytest.raises(RepositoryConflictError, match="PAPER_SYSTEM_ORIGINAL_NO_ORDER_REQUIRED"):
        _native_system_journal_value(current, cut, record, None, origin_json=None)
    assert current.machine.dispatches == ()


def test_model_system_cannot_borrow_a_primary_order_row() -> None:
    current, cut, record, origin = _model_setting()
    corrupted = replace(
        current,
        machine=replace(
            current.machine,
            orders=((record.key, "{}"),),
        ),
    )
    with pytest.raises(RepositoryConflictError, match="PAPER_SYSTEM_CANNOT_BORROW_PRIMARY_ORDER"):
        _native_system_journal_value(
            corrupted, cut, record, None, origin_json=_phase(origin, "TX1", record)
        )
    assert current.machine.orders == ()


def test_real_native_store_refuses_unissued_system_before_donor_fields(
    financial_case: prepared_cases._FinancialCase,
) -> None:
    calls = 0

    class Donor:
        @property
        def _owner(self) -> object:
            nonlocal calls
            calls += 1
            raise AssertionError("unissued owner getter ran")

    async def scenario() -> None:
        async with prepared_cases._native_case(financial_case) as (
            runtime,
            repository,
            _risk,
            _intent,
        ):
            paper = runtime._paper
            assert type(paper) is PaperRepository
            before = await asyncio.to_thread(
                paper.owner.call, lambda w: AuditLog(w, paper.owner.clock).verify()
            )
            with pytest.raises(
                RepositoryConflictError, match="PAPER_SYSTEM_ORIGINAL_WORK_REQUIRED"
            ):
                await asyncio.to_thread(
                    paper._publish_native_system, cast("NativePaperWork", Donor())
                )
            after = await asyncio.to_thread(
                paper.owner.call, lambda w: AuditLog(w, paper.owner.clock).verify()
            )
            assert after == before
            assert calls == 0
            assert repository.machine_snapshot().dispatches == ()
            assert not paper._native_commits

    asyncio.run(scenario())
