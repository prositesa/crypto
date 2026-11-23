"""SYSTEM codec MODEL controls and real native unissued-work refusal.

MODEL uses original P4 calculation/strict wire producers, never native approval,
actor issuance or a physical SYSTEM FULL. Genuine issued SYSTEM/setting outcome
controls follow the actual supplier union; no readiness is inferred here.
"""

from __future__ import annotations

import asyncio
import json
import os
import re
import sys
import threading
from contextlib import asynccontextmanager, contextmanager
from dataclasses import dataclass, replace
from dataclasses import field as dataclass_field
from hashlib import sha256
from pathlib import Path
from typing import TYPE_CHECKING, Literal, cast

import pytest
from pydantic import TypeAdapter

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.ctl import test_market_loopback_hub as exchange_peer
from tests.unit.risk import test_native_paper_prepared_entry as prepared_cases
from tests.unit.risk.test_native_paper_entry_kernel import _entry_data
from tests.unit.scaffold.test_hypothesis import run_bounded
from tests.unit.service import test_native_paper_economic_operation as economic_cases
from tests.unit.service import test_native_paper_initial_state as initial_cases
from tests.unit.service import test_native_paper_order_records as actor_cases
from tests.unit.service import test_native_paper_read_data as read_cases
from tests.unit.service.test_native_paper_fresh_bootstrap import (
    BTC,
    FUNCTIONAL_NS,
    _gate_original_history,
    _quiesce_peer_at_original_bootstrap,
    _start_with_original_peer_drain,
)
from trader.adapters.binance.trade_endpoints import WRITE_TABLE
from trader.admin.ctl.clock_service import BinanceNativeClockParts
from trader.admin.ctl.market_real_wiring import BinanceMarketWiring, production_market_config
from trader.admin.ctl.market_source import BinanceMarketSource
from trader.admin.ctl.virtual_account import policy_terms_from_settings, risk_release_sha256
from trader.config.keys import REGISTERED_KEYS
from trader.execution.engine import ExecEngine, ExecTiming, request_id
from trader.execution.intake import IntentIntake
from trader.execution.settings_writes import SettingsVerdict
from trader.execution.system import SystemStatus
from trader.risk.engine import RiskEngine
from trader.risk.inputs import RepositoryClock, RiskCollector
from trader.risk.native_paper import NativePaperRiskRepository, encode_paper_root
from trader.store import core_database_settings
from trader.store.audit_db import AuditContext, AuditIntegrityError, AuditLog
from trader.store.migrate import paper_database_settings
from trader.store.repos import paper as defining_store
from trader.store.repos import paper_risk as defining_risk
from trader.store.repos.base import RepositoryConflictError, RepositoryError
from trader.store.repos.events import read_events
from trader.store.repos.paper import PaperRepository, _native_system_return_owner
from trader.store.repos.paper_risk import (
    PAPER_RISK_EVENT_KIND,
    PaperRiskEvent,
    PaperRiskPublication,
    PaperRiskRepository,
    _native_system_journal_value,
    _next_machine,
    _PaperMachineState,
)
from trader.store.runtime import ExecutionStoreRuntime
from trader.sys.power.boot import read_boot_id
from trader.sys.service import paper_financial_source as defining_source
from trader.sys.service.paper_clock import NativePaperClockBundle
from trader.sys.service.paper_contract_prices import NativePaperContractPrices
from trader.sys.service.paper_entry import NativePaperEntryAdmission
from trader.sys.service.paper_entry_publication import NativePaperEntryPublication
from trader.sys.service.paper_financial_source import (
    NativePaperFinancialSource,
    NativePaperFinancialUnavailableError,
    load_native_flat_financial_source,
)
from trader.sys.service.paper_funding import NativePaperFunding, PaperFundingUnavailableError
from trader.sys.service.paper_order_records import NativePaperOrderRecords
from trader.sys.service.paper_plans import NativePaperPlans
from trader.sys.service.paper_runtime import NativePaperRuntime
from trader.sys.service.paper_settings import NativePaperSettings
from trader_domain.binance_write import build_write_request
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.clock import NS_PER_MS, NS_PER_S, SystemClock
from trader_domain.contract_family import ContractVenue
from trader_domain.exchange_models import MarginType
from trader_domain.exec_ids import DispatchKey, DispatchPurpose
from trader_domain.exec_journal import DispatchRecord
from trader_domain.exec_machine import LocalAction, LocalEvidence
from trader_domain.exec_plan import _native_paper_setting_envelope
from trader_domain.guard_wire import GateEffect, encode
from trader_domain.paper_financial import decode_financial, encode_financial
from trader_domain.paper_ports import encode_transition
from trader_domain.risk_intent import IntentOrigin, RiskBook
from trader_domain.risk_limits import LimitSetStatus, RiskLimitSet
from trader_domain.risk_records import plain_object
from trader_domain.risk_replay import DecisionContextV3
from trader_domain.venue_models import SettingRequest, VenueConfig, VenueResult, VenueScope
from trader_domain.venue_write_binding import WriteOperation
from trader_domain.venues import VenueId

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Callable, Iterator
    from types import CodeType, FrameType

    from tests.unit.service.test_native_paper_initial_state import InitialCase, InitialInputs
    from trader.execution.settings_writes import SettingsOutcome
    from trader.risk.native_paper import (
        NativePaperJournalPhysicalCommit,
        NativePaperSystemCommitReceipt,
        NativePaperWork,
    )
    from trader.store.connection import WriterConnection
    from trader_domain.paper_financial import PaperFinancialCut
    from trader_domain.paper_ports import PaperSaved
    from trader_domain.risk_inputs import NativePaperSourceV2

financial_case = prepared_cases.financial_case
initial_inputs = read_cases.initial_inputs
__all__ = ["financial_case", "initial_inputs"]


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


_STORE_H5_FIRST_IMPORT = r"""
import importlib
import sys
from pathlib import Path
from types import SimpleNamespace

root = Path(sys.argv[1])
sys.path[:0] = [str(root / "src"), str(root)]
producer = importlib.import_module("trader_domain.risk_evaluate")
original_getter = producer._native_paper_setting_check
original_role = producer._NATIVE_PAPER_SETTING_CHECK_ROLE
calls = 0

def donor(*args, **kwargs):
    global calls
    calls += 1
    return ()

def forged_getter():
    return donor

_native_paper_setting_check = forged_getter
producer._native_paper_setting_check = forged_getter
producer._NATIVE_PAPER_SETTING_CHECK_ROLE = (
    forged_getter, forged_getter.__code__, forged_getter.__globals__,
    forged_getter.__closure__, (),
)
store = importlib.import_module("trader.store.repos.paper_risk")
try:
    try:
        store._native_setting_h5(None, None, SimpleNamespace(key=object(), leverage=1))
    except ValueError as error:
        assert str(error) == "PAPER_SETTINGS_DEFINING_COMPLETION_CHANGED", str(error)
    else:
        raise AssertionError("counterfeit first-import H5 was invoked")
    assert calls == 0
finally:
    producer._native_paper_setting_check = original_getter
    producer._NATIVE_PAPER_SETTING_CHECK_ROLE = original_role

# Genuine original MODEL P4 and wire DATA exercise restored replay, not native approval/FULL.
case = importlib.import_module("tests.unit.service.test_native_paper_system_journal")
current, cut, record, origin = case._model_setting()
value = store._native_system_journal_value(
    current, cut, record, None, origin_json=case._phase(origin, "TX1", record)
)
assert value.risk_codec == "UNCHANGED"
assert value.order_json is None
assert calls == 0
print("PAPER_SYSTEM_STORE_COMPLETION_RESTORED_OK")
"""


def test_store_replay_requires_defining_completion_before_first_import_donor() -> None:
    root = Path(__file__).resolve().parents[3]
    completed = run_bounded(
        [sys.executable, "-I", "-W", "error", "-c", _STORE_H5_FIRST_IMPORT, str(root)],
        cwd=root,
        env=dict(os.environ),
        timeout_s=FUNCTIONAL_JOURNAL_WAIT_MS / 1000,
    )
    assert completed.returncode == 0, (completed.stdout, completed.stderr)
    assert "PAPER_SYSTEM_STORE_COMPLETION_RESTORED_OK" in completed.stdout


@pytest.mark.parametrize("mutation", ["code", "lookup"])
def test_real_native_store_return_code_guard_refuses_before_donor(
    financial_case: prepared_cases._FinancialCase,
    monkeypatch: pytest.MonkeyPatch,
    mutation: str,
) -> None:
    def donor(self: PaperRepository, *_args: object, **_kwargs: object) -> None:
        namespace = object.__getattribute__(self, "__dict__")
        namespace["_test_system_return_donor"] += 1
        raise AssertionError("changed return callback executed")

    def donor_lookup(self: PaperRepository, _name: str) -> object:
        namespace = object.__getattribute__(self, "__dict__")
        namespace["_test_system_return_donor"] += 1
        raise AssertionError("changed owner lookup executed")

    async def scenario() -> None:
        async with prepared_cases._native_case(financial_case) as (
            runtime,
            repository,
            _risk,
            _intent,
        ):
            paper = runtime._paper
            assert type(paper) is PaperRepository
            original = vars(PaperRepository)["_verify_native_system_return"]
            assert _native_system_return_owner(paper) is paper
            namespace = object.__getattribute__(paper, "__dict__")
            with monkeypatch.context() as patch:
                patch.setitem(namespace, "_test_system_return_donor", 0)
                if mutation == "code":
                    patch.setattr(original, "__code__", donor.__code__)
                else:
                    patch.setattr(PaperRepository, "__getattribute__", donor_lookup)
                with pytest.raises(
                    RepositoryError, match="PAPER_SYSTEM_ORIGINAL_RETURN_VERIFIER_REQUIRED"
                ):
                    _native_system_return_owner(paper)
                assert namespace["_test_system_return_donor"] == 0
            assert _native_system_return_owner(paper) is paper
            assert repository.machine_snapshot().dispatches == ()
            assert not paper._native_commits

    asyncio.run(scenario())


@dataclass
class _ActualSettingChain:
    original: actor_cases._ControlledManualChain
    records: NativePaperOrderRecords
    engine: ExecEngine
    coordinator: NativePaperSettings


@asynccontextmanager
async def _actual_setting_chain(
    active: read_cases._Active,
    initial: InitialInputs,
    *,
    observe_cost: bool = True,
    observe_pages: bool = False,
) -> AsyncIterator[_ActualSettingChain]:
    async with actor_cases._controlled_manual_chain(
        active, initial, observe_cost=observe_cost, observe_pages=observe_pages
    ) as original:
        case = active.case
        records = NativePaperOrderRecords(case.runtime, original.admission)
        unavailable = actor_cases._NoVenueAcknowledgement()
        planning = original.plans._owned()
        engine = ExecEngine(
            clock=case.paper.owner.clock,
            journal=records,
            writes=planning.venue,
            rows=WRITE_TABLE,
            admission=original.admission,
            plans=original.plans,
            uncertainty=actor_cases._ActualUncertainty(case.clock),
            orders=records,
            oms=unavailable,
            outcomes=unavailable,
            occupancy=actor_cases._ActualPaperOccupancy(records),
            intake=original.intake,
            timing=actor_cases._registered_timing(active),
            boot_id=read_boot_id(),
            settlement=records,
            system=records.system_ledger(),
        )
        engine.bind_order_machine(records)
        records.bind_engine(engine)
        prices = NativePaperContractPrices(planning.market, clock_bundle=case.clock)
        try:
            coordinator = NativePaperSettings(
                runtime=case.runtime, records=records, plans=original.plans
            )
            try:
                case.financial.bind_entry(records, original.plans, prices)
                yield _ActualSettingChain(original, records, engine, coordinator)
            finally:
                try:
                    await case.financial.quiesce_economic()
                finally:
                    coordinator.close()
        finally:
            prices.close()


@asynccontextmanager
async def _live_setting_peer(actual: _ActualSettingChain) -> AsyncIterator[None]:
    """Keep the actual loopback exchange live during the positive setting operation."""
    case = actual.original.active.case
    await actor_cases._resume_declared_peer(actual.original)
    try:
        yield
    finally:
        case.peer_quiet[0] = True
        case.peer_emitting[0] = False


def _assert_actual_setting_history(
    events: tuple[tuple[str, PaperRiskEvent], ...],
    key: DispatchKey,
    leverage: int,
) -> None:
    system: list[tuple[str, PaperRiskEvent, dict[str, object]]] = []
    for identity, value in events:
        if value.operation != "JOURNAL" or value.plan_origin_json is None:
            continue
        origin = loads_strict(value.plan_origin_json.encode("ascii"))
        assert isinstance(origin, dict)
        if origin.get("format") == "trader.native-setting-origin.v1":
            system.append((identity, value, origin))
    assert [origin["phase"] for _identity, _value, origin in system] == [
        "TX1",
        "TX2",
        "SETTING_OUTCOME",
    ]
    for _identity, value, origin in system:
        assert value.dispatch_json is not None
        record = DispatchRecord.from_body(loads_strict(value.dispatch_json.encode("ascii")))
        assert record.key == key
        assert record.kind is None
        assert record.client_id is None
        assert record.quantity is None
        assert record.side is None
        assert record.origin.value == "MANUAL"
        assert value.risk_codec == "UNCHANGED"
        assert value.risk_json is None
        assert value.risk_audit_sequences == ()
        assert value.order_json is None
        assert value.order_previous_sha256 is None
        assert value.effects == {}
        assert origin["record_json"] == value.dispatch_json
    tx1, tx2, terminal = system
    assert tx1[1].dispatch_previous_sha256 is None
    assert tx2[1].parent_publication_id == tx1[0]
    assert tx1[1].dispatch_json is not None
    assert (
        tx2[1].dispatch_previous_sha256 == sha256(tx1[1].dispatch_json.encode("ascii")).hexdigest()
    )
    text = terminal[2]["outcome_json"]
    assert type(text) is str
    outcome = loads_strict(text.encode("ascii"))
    assert isinstance(outcome, dict)
    economic_id = outcome["setting_publication_id"]
    economic = next(value for identity, value in events if identity == economic_id)
    assert economic.operation == "ECONOMIC"
    assert economic.parent_publication_id == tx2[0]
    assert terminal[1].parent_publication_id == economic_id
    assert terminal[1].economic_event_id == outcome["economic_event_id"]
    assert terminal[1].economic_audit_sequence == outcome["economic_audit_sequence"]
    assert terminal[1].economic_cut_sha256 == outcome["economic_cut_sha256"]
    for field in ("result_json", "readback_json"):
        encoded = outcome[field]
        assert type(encoded) is str
        actual = TypeAdapter(VenueResult[VenueConfig]).validate_json(encoded, strict=True)
        assert actual.outcome.data_trustworthy
        assert actual.snapshot is not None
        assert actual.snapshot.leverage == leverage
        assert actual.snapshot.margin_type is MarginType.ISOLATED
    _assert_setting_audit(outcome["audit_json"], leverage)


def _assert_setting_audit(audit_text: object, leverage: int) -> None:
    assert type(audit_text) is str
    audit = loads_strict(audit_text.encode("ascii"))
    assert isinstance(audit, dict)
    assert audit["operation"] == "LEVERAGE"
    assert audit["status"] == "RECORDED"
    assert audit["leverage"] == leverage
    assert audit["margin_type"] is None


def test_genuine_manual_p4_system_setting_publishes_full_and_original_outcome_once(
    initial_inputs: InitialInputs,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def scenario() -> None:
        async with (
            read_cases._active_case(initial_inputs, monkeypatch) as active,
            _actual_setting_chain(active, initial_inputs) as actual,
        ):
            original = actual.original
            case = active.case
            assert original.intent.origin is IntentOrigin.MANUAL
            clock = case.paper.owner.clock
            deadline = clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
            intake = await original.intake.evaluate(
                original.intent,
                actor_cases._ActualPaperOccupancy(actual.records).occupied(original.intent),
            )
            assert intake.answer is not None, ("BEFORE_SYSTEM_P4", intake.refusal)
            approval = intake.answer.approval
            assert approval is not None, (
                "BEFORE_SYSTEM_APPROVAL",
                intake.answer.verdict.decision,
                tuple(reason.value for reason in intake.answer.verdict.reason_codes),
            )
            approval.verify()
            assert original.intake.latest(original.intent) is intake
            key = DispatchKey(original.intent.intent_id, DispatchPurpose.SETTING_LEVERAGE, 0, 0)
            assert actual.records.record(key) is None
            before = case.owner._capture_root()
            outcome = await _prepare_setting_with_supplier_controls(actual, deadline)
            assert outcome.verdict is SettingsVerdict.READY
            assert outcome.writes == (WriteOperation.LEVERAGE,)
            assert outcome.leverage is not None
            assert outcome.leverage <= approval.target_leverage
            assert actual.records.dispatch_state(key) == "OUTCOME"
            assert actual.records.order(key) is None
            record = actual.records.record(key)
            assert record is not None
            assert record.kind is None
            after = case.owner._capture_root()
            assert after.head == before.head
            assert after.records == before.records
            assert after.books[RiskBook.PAPER].revision == before.books[RiskBook.PAPER].revision
            assert after.books[RiskBook.PAPER].ledger == before.books[RiskBook.PAPER].ledger
            events = await actor_cases._actual_paper_risk_events(active)
            _assert_actual_setting_history(events, key, outcome.leverage)
            saved = await asyncio.to_thread(case.paper.latest, record.scope)
            assert saved is not None
            _assert_actual_machine_coordinates(active, events, saved, key)
            assert saved.transition.operation == "LEVERAGE"
            assert saved.transition.reply_kind == "CONFIG"
            config = VenueConfig.model_validate_json(saved.transition.reply_json, strict=True)
            assert config.key == record.instrument
            assert config.leverage == outcome.leverage
            assert config.margin_type is MarginType.ISOLATED
            assert not case.owner._works
            assert not case.paper._native_commits
            repeated = await actual.coordinator.prepare(original.intent, deadline_ns=deadline)
            assert repeated.verdict is SettingsVerdict.READY
            assert repeated.writes == ()
            assert await actor_cases._actual_paper_risk_events(active) == events
            assert actual.records.dispatch_state(key) == "OUTCOME"

    asyncio.run(scenario())


@contextmanager
def _pause_actual_setting_full() -> Iterator[tuple[threading.Event, threading.Event]]:
    """Observe only the original post-FULL accounting return, never replace it."""
    original = NativePaperRiskRepository._account_economic_physical
    code = original.__code__
    available = tuple(i for i in range(6) if sys.monitoring.get_tool(i) is None)
    assert available
    tool = available[0]
    entered, release = threading.Event(), threading.Event()

    def returned(actual: CodeType, offset: int, result: object) -> None:
        del offset, result
        if actual is code and not entered.is_set():
            entered.set()
            assert release.wait(FUNCTIONAL_JOURNAL_WAIT_MS / 1000)

    sys.monitoring.use_tool_id(tool, "actual-setting-post-full-observer-control")
    try:
        sys.monitoring.register_callback(tool, sys.monitoring.events.PY_RETURN, returned)
        sys.monitoring.set_local_events(tool, code, sys.monitoring.events.PY_RETURN)
        yield entered, release
    finally:
        release.set()
        sys.monitoring.set_local_events(tool, code, 0)
        sys.monitoring.register_callback(tool, sys.monitoring.events.PY_RETURN, None)
        sys.monitoring.free_tool_id(tool)
        assert NativePaperRiskRepository._account_economic_physical is original
        assert original.__code__ is code
        assert sys.monitoring.get_tool(tool) is None


def test_genuine_setting_observer_cancel_after_full_retains_install_and_sent_debt(
    initial_inputs: InitialInputs,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def scenario() -> None:
        async with (
            read_cases._active_case(initial_inputs, monkeypatch) as active,
            _actual_setting_chain(active, initial_inputs) as actual,
        ):
            original = actual.original
            key = DispatchKey(original.intent.intent_id, DispatchPurpose.SETTING_LEVERAGE, 0, 0)

            async def prepare() -> None:
                assert original.intent.origin is IntentOrigin.MANUAL
                deadline = (
                    active.case.paper.owner.clock.monotonic_ns()
                    + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
                )
                intake = await original.intake.evaluate(
                    original.intent,
                    actor_cases._ActualPaperOccupancy(actual.records).occupied(original.intent),
                )
                assert intake.answer is not None, ("BEFORE_SYSTEM_P4", intake.refusal)
                assert intake.answer.approval is not None, (
                    "BEFORE_SYSTEM_APPROVAL",
                    intake.answer.verdict.reason_codes,
                )
                intake.answer.approval.verify()
                await actual.coordinator.prepare(original.intent, deadline_ns=deadline)

            with _pause_actual_setting_full() as (entered, release):
                operation = asyncio.create_task(prepare())
                try:
                    if not await asyncio.to_thread(entered.wait, FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
                        await operation  # Preserve an original pre-target failure.
                        pytest.fail("actual setting economic FULL was not reached")
                    assert not operation.done()
                    operation.cancel()
                    await asyncio.sleep(0)
                    release.set()
                    with pytest.raises(asyncio.CancelledError):
                        await operation
                finally:
                    release.set()
                    if not operation.done():
                        operation.cancel()
                    await asyncio.gather(operation, return_exceptions=True)
            await active.case.financial.quiesce_economic()
            assert actual.records.dispatch_state(key) == "SENT"
            assert actual.records.order(key) is None
            events = await actor_cases._actual_paper_risk_events(active)
            assert _actual_setting_phases(events) == ("TX1", "TX2")
            assert sum(event.operation == "ECONOMIC" for _, event in events) >= 1
            record = actual.records.record(key)
            assert record is not None
            saved = await asyncio.to_thread(active.case.paper.latest, record.scope)
            assert saved is not None
            assert saved.transition.operation == "LEVERAGE"
            venue = original.plans._owned().venue
            assert venue._saved == saved
            assert venue._state == saved.transition.state
            assert not active.case.owner._works
            assert not active.case.paper._native_commits

    asyncio.run(scenario())


def _actual_setting_phases(events: tuple[tuple[str, PaperRiskEvent], ...]) -> tuple[str, ...]:
    phases: list[str] = []
    for _, event in events:
        if event.operation == "JOURNAL" and event.plan_origin_json is not None:
            origin = loads_strict(event.plan_origin_json.encode("ascii"))
            assert isinstance(origin, dict)
            phase = origin["phase"]
            assert type(phase) is str
            phases.append(phase)
    return tuple(phases)


def _assert_actual_machine_coordinates(
    active: read_cases._Active,
    events: tuple[tuple[str, PaperRiskEvent], ...],
    saved: PaperSaved,
    key: DispatchKey,
) -> None:
    checkpoint = active.case.owner.machine_snapshot()
    assert checkpoint.publication_id == events[-1][0]
    assert checkpoint.risk_digest == active.case.owner._digest
    assert not active.case.paper._native_journal_sources
    assert active.case.owner._source.risk_publication_id == checkpoint.publication_id, (
        "the genuine final SYSTEM publication must install its own post-FULL source"
    )
    contexts = tuple(row for row in saved.transition.state.contexts if row.dispatch_key == key)
    assert len(contexts) == 1
    assert contexts[0].reservation_id is None


class _BeforeActualSystemSendError(Exception):
    """Test-only interruption at the original pre-TX2 method entry."""


@contextmanager
def _stop_before_actual_system_handoff() -> Iterator[None]:
    original = ExecEngine._system_handoff
    code = original.__code__
    available = tuple(i for i in range(6) if sys.monitoring.get_tool(i) is None)
    assert available
    tool = available[0]

    def started(actual: CodeType, offset: int) -> None:
        del offset
        if actual is code:
            raise _BeforeActualSystemSendError

    sys.monitoring.use_tool_id(tool, "actual-setting-created-only-control")
    try:
        sys.monitoring.register_callback(tool, sys.monitoring.events.PY_START, started)
        sys.monitoring.set_local_events(tool, code, sys.monitoring.events.PY_START)
        yield
    finally:
        sys.monitoring.set_local_events(tool, code, 0)
        sys.monitoring.register_callback(tool, sys.monitoring.events.PY_START, None)
        sys.monitoring.free_tool_id(tool)
        assert ExecEngine._system_handoff is original
        assert original.__code__ is code
        assert sys.monitoring.get_tool(tool) is None


def test_genuine_created_system_origin_is_readonly_current_machine_data(
    initial_inputs: InitialInputs,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def scenario() -> None:
        async with (
            read_cases._active_case(initial_inputs, monkeypatch) as active,
            _actual_setting_chain(active, initial_inputs) as actual,
        ):
            original = actual.original
            assert original.intent.origin is IntentOrigin.MANUAL
            deadline = (
                active.case.paper.owner.clock.monotonic_ns()
                + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
            )
            intake = await original.intake.evaluate(
                original.intent,
                actor_cases._ActualPaperOccupancy(actual.records).occupied(original.intent),
            )
            assert intake.answer is not None, ("BEFORE_SYSTEM_P4", intake.refusal)
            assert intake.answer.approval is not None, (
                "BEFORE_SYSTEM_APPROVAL",
                intake.answer.verdict.reason_codes,
            )
            intake.answer.approval.verify()
            with _stop_before_actual_system_handoff(), pytest.raises(_BeforeActualSystemSendError):
                await actual.coordinator.prepare(original.intent, deadline_ns=deadline)
            key = DispatchKey(original.intent.intent_id, DispatchPurpose.SETTING_LEVERAGE, 0, 0)
            assert actual.records.dispatch_state(key) == "CREATED"
            assert actual.records.order(key) is None
            record = actual.records.record(key)
            assert record is not None
            checkpoint = active.case.owner.machine_snapshot()
            before = await actor_cases._actual_paper_risk_events(active)

            def read(writer: WriterConnection) -> tuple[DispatchRecord, str]:
                assert not writer.transaction_active
                changes = writer.query("SELECT total_changes()")
                result = active.case.paper._native_system_origin(writer, key, checkpoint)
                assert writer.query("SELECT total_changes()") == changes
                with pytest.raises(
                    RepositoryConflictError, match="PAPER_SYSTEM_ORIGIN_MACHINE_CHANGED"
                ):
                    active.case.paper._native_system_origin(
                        writer, key, replace(checkpoint, publication_id="0" * 64)
                    )
                missing = DispatchKey(key.intent_id, key.purpose, key.slice, key.attempt + 1)
                with pytest.raises(
                    RepositoryConflictError, match="PAPER_SYSTEM_ORIGIN_CREATED_REQUIRED"
                ):
                    active.case.paper._native_system_origin(writer, missing, checkpoint)
                assert writer.query("SELECT total_changes()") == changes
                return result

            observed, origin_text = await active.case.paper.owner.run(read)
            assert observed == record
            origin = loads_strict(origin_text.encode("ascii"))
            assert isinstance(origin, dict)
            assert origin["phase"] == "TX1"
            assert origin["record_json"] == canonical_bytes(record.body()).decode("ascii")
            assert await actor_cases._actual_paper_risk_events(active) == before
            assert actual.records.dispatch_state(key) == "CREATED"
            assert not active.case.owner._works
            assert not active.case.paper._native_commits

    asyncio.run(scenario())


@asynccontextmanager
async def _original_recovery_graph(
    case: InitialCase,
) -> AsyncIterator[tuple[NativePaperOrderRecords, ExecEngine]]:
    """New real owners over restored history; UNKNOWN operating DATA cannot approve."""
    async with case.wiring.paper_runtime(case.clock) as market:
        source = market.hub._store._source_operations._sink
        assert type(source) is BinanceMarketSource
        settings = case.runtime._settings
        collector = RiskCollector(
            case.owner,
            venues={},
            operating=economic_cases._UnknownOperating(),
            clock=RepositoryClock(case.owner),
            terms=policy_terms_from_settings(settings),
            offline_limits=RiskLimitSet.from_values(
                settings.values, status=LimitSetStatus.REGISTRY_DEFAULT
            ),
            stage_a=source.collect_stage_a,
        )
        risk = RiskEngine(case.owner, collector, release_sha256=risk_release_sha256())
        intake = IntentIntake(risk)
        plans = NativePaperPlans(
            runtime=case.runtime,
            financial=case.financial,
            clock_bundle=case.clock,
            market=source,
            intake=intake,
            scope=VenueScope(
                book=RiskBook.PAPER, venue_id=VenueId.BINANCE, segment=ContractVenue.USD_M
            ),
        )
        publication = NativePaperEntryPublication(runtime=case.runtime, risk=risk, plans=plans)
        admission = NativePaperEntryAdmission(
            runtime=case.runtime, risk=risk, publication=publication
        )
        try:
            records = NativePaperOrderRecords(case.runtime, admission)
            unavailable = actor_cases._NoVenueAcknowledgement()
            engine = ExecEngine(
                clock=case.paper.owner.clock,
                journal=records,
                writes=plans._owned().venue,
                rows=WRITE_TABLE,
                admission=admission,
                plans=plans,
                uncertainty=actor_cases._ActualUncertainty(case.clock),
                orders=records,
                oms=unavailable,
                outcomes=unavailable,
                occupancy=actor_cases._ActualPaperOccupancy(records),
                intake=intake,
                timing=_original_recovery_timing(case),
                boot_id=read_boot_id(),
                settlement=records,
                system=records.system_ledger(),
            )
            engine.bind_order_machine(records)
            records.bind_engine(engine)
            prices = NativePaperContractPrices(source, clock_bundle=case.clock)
            try:
                case.financial.bind_entry(records, plans, prices)
                yield records, engine
            finally:
                try:
                    await case.financial.quiesce_economic()
                finally:
                    prices.close()
        finally:
            admission.close()


def _original_recovery_timing(case: InitialCase) -> ExecTiming:
    def number(name: str) -> int:
        key = next(key for key in REGISTERED_KEYS if key.name == name)
        value = case.runtime._settings.get(key)
        assert type(value) is int
        return value

    return ExecTiming(
        recv_window_write_ms=number("exec.recv_window_write_ms"),
        acceptance_margin_ms=number("exec.acceptance_margin_ms"),
        gate_write_timeout_ms=number("exec.gate.write_timeout_ms"),
        max_clock_uncertainty_ms=number("time.max_uncertainty_ms"),
    )


async def _original_case_events(case: InitialCase) -> tuple[tuple[str, PaperRiskEvent], ...]:
    def read(writer: WriterConnection) -> tuple[tuple[str, PaperRiskEvent], ...]:
        assert writer is case.paper.owner._writer
        assert not writer.transaction_active
        AuditLog(writer, case.paper.owner.clock).verify()
        return tuple(
            (event.event_id, PaperRiskEvent.from_bytes(canonical_bytes(event.payload)))
            for event in read_events(writer, after=0, limit=1000)
            if event.kind == PAPER_RISK_EVENT_KIND
        )

    return await case.paper.owner.run(read)


def test_genuine_created_system_closes_and_reopens_same_sqlite_for_original_o2_once(
    initial_inputs: InitialInputs,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def create() -> tuple[DispatchRecord, PaperSaved, tuple[tuple[str, PaperRiskEvent], ...]]:
        async with (
            read_cases._active_case(initial_inputs, monkeypatch) as active,
            _actual_setting_chain(active, initial_inputs) as actual,
        ):
            original = actual.original
            assert original.intent.origin is IntentOrigin.MANUAL
            deadline = (
                active.case.paper.owner.clock.monotonic_ns()
                + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
            )
            intake = await original.intake.evaluate(
                original.intent,
                actor_cases._ActualPaperOccupancy(actual.records).occupied(original.intent),
            )
            assert intake.answer is not None, ("BEFORE_SYSTEM_P4", intake.refusal)
            assert intake.answer.approval is not None
            intake.answer.approval.verify()
            with _stop_before_actual_system_handoff(), pytest.raises(_BeforeActualSystemSendError):
                await actual.coordinator.prepare(original.intent, deadline_ns=deadline)
            key = DispatchKey(original.intent.intent_id, DispatchPurpose.SETTING_LEVERAGE, 0, 0)
            record = actual.records.record(key)
            assert record is not None
            assert actual.records.dispatch_state(key) == "CREATED"
            assert actual.records.order(key) is None
            history = await active.case.paper.native_flat_history()
            assert len(history.latest) == 1
            saved = history.latest[0]
            assert saved is not None
            assert saved.transition.operation == "GENESIS"
            assert saved.revision == 1
            assert not active.case.owner._works
            return record, saved, await _original_case_events(active.case)

    record, saved, events = asyncio.run(create())
    rig, streams, settings, old_store = initial_inputs
    old_store.close()  # Actual Writer/Core/paper SQLite close, outside asyncio.
    reopened = ExecutionStoreRuntime(rig.clock, journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    try:
        directory = Path(settings.bootstrap.paths.data_dir)
        reopened.open_writer(
            core_database_settings(directory, busy_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS),
            wait_for_dead_holder=True,
        )
        reopened.open_paper(
            paper_database_settings(directory, busy_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
        )
        current_inputs = rig, streams, settings, reopened
        asyncio.run(_recover_actual_created(current_inputs, monkeypatch, record, saved, events))
    finally:
        reopened.close()


async def _recover_actual_created(
    inputs: InitialInputs,
    monkeypatch: pytest.MonkeyPatch,
    original: DispatchRecord,
    saved: PaperSaved,
    events: tuple[tuple[str, PaperRiskEvent], ...],
) -> None:
    # Never call _active_case/restore_initial_risk on the nonpristine persisted Root.
    async with (
        initial_cases.actual_initial_case(
            inputs, monkeypatch, expected_retained_saved=saved
        ) as case,
        _original_recovery_graph(case) as (records, engine),
    ):
        assert await _original_case_events(case) == events
        assert records.record(original.key) == original
        assert records.dispatch_state(original.key) == "CREATED"
        before = case.owner._capture_root()
        reports = await engine.resume_system()
        assert len(reports) == 1
        assert reports[0].key == original.key
        assert reports[0].status is SystemStatus.NOT_SENT
        assert records.record(original.key) == original
        assert records.dispatch_state(original.key) == "NOT_SENT"
        assert records.order(original.key) is None
        after = case.owner._capture_root()
        assert after.head == before.head
        assert after.records == before.records
        assert after.books[RiskBook.PAPER].ledger == before.books[RiskBook.PAPER].ledger
        published = await _original_case_events(case)
        assert published[:-1] == events
        o2 = published[-1][1]
        assert o2.operation == "JOURNAL"
        assert o2.order_json is None
        assert o2.risk_codec == "UNCHANGED"
        assert not o2.risk_audit_sequences
        assert not o2.effects
        assert o2.order_evidence_json is not None
        evidence = TypeAdapter(LocalEvidence).validate_json(o2.order_evidence_json, strict=True)
        assert evidence.action is LocalAction.RESTART_NO_TX2
        assert engine._submitted is False
        assert await engine.resume_system() == ()
        assert await _original_case_events(case) == published
        restored = await case.paper.native_flat_history()
        assert restored.latest == (saved,)
        assert not case.owner._works
        assert not case.paper._native_commits


_CONTEXT_FIRST_CONSUMER = r"""
import importlib
import sys
from pathlib import Path

root, directory, mode = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3]
sys.path[:0] = [str(root / "src"), str(root)]
source = importlib.import_module("trader.store.repos.paper")
from trader.store.migrate import paper_database_settings
from trader.store.writer_thread import WriterThread
from trader_domain.clock import SystemClock

directory.mkdir(parents=True, exist_ok=True)
owner = WriterThread(paper_database_settings(directory, busy_timeout_ms=30000), SystemClock())
try:
    paper = source.PaperRepository(owner)
    consumer = "trader.sys.service.paper_settings"
    assert consumer not in sys.modules
    issuer = source._NATIVE_PAPER_ISSUER
    issuer.canonical()
    operation = next(fn for name, fn, _code, _globals, bound in issuer.economic
                     if name == "_native_system_context" and not bound)
    calls = {"donor": 0, "callback": 0}

    def donor(*args, **kwargs):
        calls["donor"] += 1
        raise AssertionError("context donor ran")

    class DonorMeta(type):
        @property
        def run(cls):
            calls["donor"] += 1
            return donor

    class DonorContext(metaclass=DonorMeta):
        pass

    class DonorDescriptor:
        def __get__(self, *args):
            calls["donor"] += 1
            return donor
        def __call__(self, *args):
            return donor(*args)

    class HealthyContextError(Exception):
        pass

    def healthy(writer):
        assert writer is owner._writer
        assert not writer.transaction_active
        calls["callback"] += 1
        raise HealthyContextError("actual original Context.run callback")

    attribute = {"alias": "copy_context", "type": "Context",
                 "descriptor": "_NATIVE_SYSTEM_CONTEXT_RUN"}.get(mode)
    target = source
    cell = None
    if mode in ("home_property", "home_subclass"):
        target, attribute = source.PaperRepository, "_home"
        original = vars(target)[attribute]
        assert type(original) is staticmethod
        if mode == "home_property":
            replacement = property(donor)
        else:
            class DonorStatic(staticmethod):
                def __getattribute__(self, name):
                    if name == "__func__":
                        calls["donor"] += 1
                    return super().__getattribute__(name)
            replacement = DonorStatic(original.__func__)
        setattr(target, attribute, replacement)
    elif mode == "closure":
        cell = operation.__closure__[operation.__code__.co_freevars.index("kind")]
        original = cell.cell_contents
        cell.cell_contents = DonorContext
    else:
        original = vars(source)[attribute]
        replacement = {"alias": donor, "type": DonorContext,
                       "descriptor": DonorDescriptor()}[mode]
        setattr(source, attribute, replacement)
    before = owner.call(
        lambda writer: writer.query("SELECT total_changes()"), wait_timeout_ms=30000
    )
    try:
        try:
            importlib.import_module(consumer)
            issuer.canonical()
            operation(healthy)
        except ValueError as error:
            expected = (
                "native PAPER original economic operation changed"
                if mode in ("home_property", "home_subclass")
                else "PAPER_SYSTEM_ORIGINAL_CONTEXT_CLOSURE_REQUIRED" if mode == "closure"
                else "PAPER_SYSTEM_ORIGINAL_CONTEXT_REQUIRED"
            )
            assert str(error) == expected, (mode, type(error), str(error))
        else:
            raise AssertionError("changed Context primitive was accepted")
        assert calls == {"donor": 0, "callback": 0}
    finally:
        if cell is None:
            setattr(target, attribute, original)
        else:
            cell.cell_contents = original
    importlib.import_module(consumer)
    issuer.canonical()
    if mode in ("home_property", "home_subclass"):
        home = next(fn for name, fn, _code, _globals, bound in issuer.economic
                    if name == "_home" and bound)
        assert owner.call(home, wait_timeout_ms=30000) is None
    try:
        owner.call(operation(healthy), wait_timeout_ms=30000)
    except HealthyContextError:
        pass
    else:
        raise AssertionError("original Context callback did not run")
    assert calls == {"donor": 0, "callback": 1}
    assert owner.call(lambda writer: writer.query("SELECT total_changes()"),
                      wait_timeout_ms=30000) == before
    assert type(paper) is source.PaperRepository
    print("PAPER_CONTEXT_REAL_OWNER_DONOR0_RESTORED", mode)
finally:
    owner.close()
"""


@pytest.mark.parametrize("mode", ["alias", "type", "descriptor", "closure"])
def test_real_paper_owner_context_originals_refuse_before_first_consumer_donor(
    tmp_path: Path, mode: str
) -> None:
    root = Path(__file__).resolve().parents[3]
    env = dict(os.environ)
    env["PYTHONPATH"] = os.pathsep.join((str(root / "src"), str(root)))
    result = run_bounded(
        [sys.executable, "-c", _CONTEXT_FIRST_CONSUMER, str(root), str(tmp_path / mode), mode],
        cwd=root,
        env=env,
        timeout_s=FUNCTIONAL_JOURNAL_WAIT_MS / 1000,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert "PAPER_CONTEXT_REAL_OWNER_DONOR0_RESTORED " + mode in result.stdout


@pytest.mark.parametrize("mode", ["home_property", "home_subclass"])
def test_real_paper_owner_original_static_home_refuses_descriptor_before_getter(
    tmp_path: Path, mode: str
) -> None:
    # Same actual owner/consumer lifecycle; only the raw original static slot changes.
    test_real_paper_owner_context_originals_refuse_before_first_consumer_donor(tmp_path, mode)


@asynccontextmanager
async def _reopen_actual_economic_case(  # noqa: PLR0912, PLR0915 -- Original genuine startup/cleanup copied without GENESIS-only oracle.
    initial_inputs: InitialInputs,
    monkeypatch: pytest.MonkeyPatch,
    *,
    expected_saved: PaperSaved,
    restore_mode: str = "none",
    expected_operation: Literal["LEVERAGE", "SUBMIT_ORDER"] = "LEVERAGE",
) -> AsyncIterator[initial_cases.InitialCase]:
    rig, streams, settings, store = initial_inputs
    exchange_peer.serve_rest(rig)
    assert type(rig.clock) is SystemClock
    anchor = rig.clock.now_utc_ns() // NS_PER_MS - 60000
    interval = exchange_peer.HOUR_MS
    rig.futures.respond(
        "/fapi/v1/fundingRate",
        [
            {
                "symbol": "BTCUSDT",
                "fundingTime": anchor - interval,
                "fundingRate": "0.0003000",
                "rateType": "Regular",
            },
            {
                "symbol": "BTCUSDT",
                "fundingTime": anchor,
                "fundingRate": "-0.0002500",
                "rateType": "Regular",
            },
        ],
    )
    bootstrap_entered, response_gate = (threading.Event(), threading.Event())
    response_gate.set()
    rig.futures.route(
        "/fapi/v1/fundingRate",
        _gate_original_history(
            rig.futures.routes["/fapi/v1/fundingRate"], bootstrap_entered, response_gate
        ),
    )
    original_frame = exchange_peer.synthetic_frame
    emitting = [True]
    quiet_public_data = [False]

    def period_frame(name: str, now_ms: int, counter: int) -> str | None:
        raw = None if quiet_public_data[0] else original_frame(name, now_ms, counter)
        if raw is None or name != "!markPrice@arr@1s":
            return raw
        if not emitting[0]:
            return None
        document = json.loads(raw)
        for mark in document["data"]:
            mark["T"], mark["r"] = (anchor + interval, "0.00010000")
        return json.dumps(document)

    with monkeypatch.context() as patch:
        patch.setattr(exchange_peer, "synthetic_frame", period_frame)
        wiring = BinanceMarketWiring(
            production_market_config(),
            rig.settings(),
            stream_origins=streams.origins,
            allow_plaintext_loopback=True,
        )
        async with wiring.runtime(rig.clock) as public:
            source = public.hub._store._source_operations._sink
            assert type(source) is BinanceMarketSource
            warm = NativePaperFunding(source, (BTC,))
            runtime = None
            financial = None
            native_clock = None
            case = None
            try:
                assert (await source._bundle.service.calibrate_adapter()).usable_for_signing
                await source._bundle.market.fetch_instrument_risk(ContractVenue.USD_M)
                await public.hub.start()
                public.hub.watch((BTC.symbol,))
                await source._bundle.metered_rest.fetch_server_time()
                deadline = rig.clock.monotonic_ns() + FUNCTIONAL_NS
                last = None
                while rig.clock.monotonic_ns() < deadline:
                    try:
                        await warm.refresh(
                            BTC,
                            deadline_ns=deadline,
                            max_age_ns=3 * NS_PER_S,
                        )
                    except PaperFundingUnavailableError as failure:
                        last = failure
                        await asyncio.sleep(0.02)
                    else:
                        break
                else:
                    raise AssertionError(f"actual original funding unavailable: {last}")
                financial = await asyncio.to_thread(
                    load_native_flat_financial_source,
                    settings,
                    store,
                    source,
                    (BTC,),
                    deadline_ns=rig.clock.monotonic_ns() + FUNCTIONAL_NS,
                )
                parts = BinanceNativeClockParts(
                    settings=source._bundle._settings,
                    transport=source._bundle._transport,
                    clock=rig.clock,
                    budgets=source._bundle._budgets,
                )
                runtime = NativePaperRuntime(
                    settings,
                    store,
                    parts.clock_config,
                    financial_policy=financial.policy,
                    financial_source=financial,
                )
                with (
                    _quiesce_peer_at_original_bootstrap(
                        emitting, bootstrap_entered, response_gate
                    ) as (cuts, entered),
                    initial_cases.observe_original_setup_failure(),
                    _observe_economic_restore(financial, runtime, restore_mode),
                ):
                    owner = await _start_with_original_peer_drain(
                        runtime, entered, response_gate, source
                    )
                assert len(cuts) == 1
                assert type(owner) is NativePaperRiskRepository
                paper = runtime._paper
                assert type(paper) is PaperRepository
                genesis = await paper.native_flat_history()
                assert len(genesis.latest) == 1
                saved = genesis.latest[0]
                assert saved is not None
                assert saved == expected_saved
                assert encode_transition(saved.transition) == encode_transition(
                    expected_saved.transition
                )
                assert saved.transition.utc_ns == expected_saved.transition.utc_ns
                assert genesis.financial is not None
                assert genesis.risk is not None
                assert saved.transition.operation == expected_operation
                assert saved.revision > 1
                native_clock = NativePaperClockBundle(parts=parts, runtime=runtime)
                calibrated = await native_clock.service.calibrate_adapter()
                assert calibrated.usable_for_signing
                assert RepositoryClock(owner).now_utc_ns() is not None
                case = initial_cases.InitialCase(
                    runtime,
                    owner,
                    paper,
                    financial,
                    native_clock,
                    wiring,
                    source,
                    warm,
                    emitting,
                    quiet_public_data,
                )
                yield case
            finally:
                quiet_public_data[0] = False
                emitting[0] = True
                try:
                    try:
                        if native_clock is not None:
                            await native_clock.quiesce()
                    finally:
                        if runtime is not None:
                            try:
                                if case is None or case.close_error is None:
                                    await runtime.close()
                                else:
                                    error = case.close_error
                                    with pytest.raises(
                                        type(error),
                                        match="^" + re.escape(str(error)) + "$",
                                    ) as caught:
                                        await runtime.close()
                                    assert caught.value is error
                            finally:
                                assert runtime._job.physical_reaped
                        elif financial is not None:
                            financial.close()
                finally:
                    warm.close()


@contextmanager
def _observe_economic_restore(financial: object, runtime: object, mode: str) -> Iterator[None]:
    """One exact final-join boundary, no frame/argument/result inspection."""
    if mode == "none":
        yield
        return

    target = defining_source.NativePaperFinancialSource.check_restored_runtime.__code__
    original_source = cast("NativePaperFinancialSource", financial)
    calls: list[bool] = []
    tool = next(i for i in range(6) if sys.monitoring.get_tool(i) is None)
    sys.monitoring.use_tool_id(tool, "paper-existing-history-control")

    def entered(code: CodeType, _offset: int) -> None:
        if code is not target or calls:
            return
        calls.append(True)
        origin = defining_source._CHECK_SOURCE(original_source)
        assert len(origin.bound) == 1
        binding = origin.bound[0]
        assert binding.runtime() is runtime
        history = binding.restored_history
        assert history is not None
        if mode == "copied_history":
            binding.restored_history = replace(history)
        elif mode == "missing_pair":
            binding.restored_history = replace(history, financial=None)
        elif mode == "copied_saved":
            object.__setattr__(
                history,
                "latest",
                tuple(saved.model_copy() for saved in history.latest if saved is not None),
            )
        else:
            assert mode == "intervening_commit"
            paper = binding.paper()
            assert paper is not None

            def commit(writer: WriterConnection) -> None:
                assert not writer.transaction_active
                AuditLog(writer, paper.owner.clock).append(
                    "TEST_RESTORE_INTERVENING_COMMIT",
                    {"scope": "adversarial audited DATA, no economic authority"},
                    AuditContext("test", "restore-boundary", RiskBook.PAPER),
                )

            paper.owner.call(commit)

    try:
        sys.monitoring.register_callback(tool, sys.monitoring.events.PY_START, entered)
        sys.monitoring.set_local_events(tool, target, sys.monitoring.events.PY_START)
        yield
    finally:
        sys.monitoring.set_local_events(tool, target, 0)
        sys.monitoring.register_callback(tool, sys.monitoring.events.PY_START, None)
        sys.monitoring.free_tool_id(tool)
        assert sys.monitoring.get_tool(tool) is None
        assert calls == [True]


@pytest.mark.parametrize(
    "restore_mode",
    ["none", "copied_history", "missing_pair", "copied_saved", "intervening_commit"],
)
def test_genuine_leverage_outcome_closes_sqlite_and_restores_same_paired_history(
    initial_inputs: InitialInputs,
    monkeypatch: pytest.MonkeyPatch,
    restore_mode: str,
) -> None:
    async def commit_setting() -> tuple[PaperSaved, bytes, bytes, object, object]:
        async with (
            read_cases._active_case(initial_inputs, monkeypatch) as active,
            _actual_setting_chain(active, initial_inputs) as actual,
        ):
            original = actual.original
            assert original.intent.origin is IntentOrigin.MANUAL
            # The real exchange stays live through intake and the setting write.
            # Pausing this fixture previously aged funding past its actual 4s limit.
            async with _live_setting_peer(actual):
                intake = await original.intake.evaluate(
                    original.intent,
                    actor_cases._ActualPaperOccupancy(actual.records).occupied(original.intent),
                )
                assert intake.answer is not None
                assert intake.answer.approval is not None
                intake.answer.approval.verify()
                deadline = (
                    active.case.paper.owner.clock.monotonic_ns()
                    + FUNCTIONAL_JOURNAL_WAIT_MS * 1_000_000
                )
                result = await actual.coordinator.prepare(original.intent, deadline_ns=deadline)
            assert result.verdict is SettingsVerdict.READY
            assert result.leverage is not None
            key = DispatchKey(original.intent.intent_id, DispatchPurpose.SETTING_LEVERAGE, 0, 0)
            assert actual.records.dispatch_state(key) == "OUTCOME"
            assert actual.records.order(key) is None
            history = await active.case.paper.native_flat_history()
            assert len(history.latest) == 1
            saved = history.latest[0]
            assert saved is not None
            assert saved.transition.operation == "LEVERAGE"
            assert history.financial is not None
            assert history.risk is not None
            _assert_actual_setting_history(
                await _original_case_events(active.case), key, result.leverage
            )
            return (
                saved,
                encode_financial(history.financial),
                encode_paper_root(active.case.owner._capture_root()),
                active.case.owner.machine_snapshot(),
                await initial_cases.physical_census(active.case),
            )

    saved, financial, root, machine, physical = asyncio.run(commit_setting())
    with _same_actual_sqlite_store(initial_inputs) as restored_inputs:

        async def restore() -> None:
            async with _reopen_actual_economic_case(
                restored_inputs,
                monkeypatch,
                expected_saved=saved,
                restore_mode=restore_mode,
            ) as case:
                assert restore_mode == "none"
                history = await case.paper.native_flat_history()
                assert history.latest == (saved,)
                assert history.financial is not None
                assert encode_financial(history.financial) == financial
                assert encode_paper_root(case.owner._capture_root()) == root
                assert case.owner.machine_snapshot() == machine
                assert await initial_cases.physical_census(case) == physical
                assert not case.owner._works
                assert not case.paper._native_commits
                # Existing obligations never acquire fresh S9/ACTIVE authority.
                with pytest.raises(
                    NativePaperFinancialUnavailableError,
                    match="PAPER_FINANCIAL_ENTRY_RESTORE_ADAPTER_UNAVAILABLE",
                ):
                    await case.runtime.restore_initial_risk()
                assert encode_paper_root(case.owner._capture_root()) == root

        if restore_mode == "none":
            asyncio.run(restore())
        else:
            expected = {
                "missing_pair": "PAPER_FINANCIAL_COMPLETE_RESTORE_PAIR_REQUIRED",
                "copied_saved": "PAPER_NATIVE_RESTORE_ORIGINAL_SAVED_REQUIRED",
            }.get(restore_mode, "PAPER_NATIVE_FLAT_ORIGINAL_CURRENT_READ_REQUIRED")
            with pytest.raises(
                (RepositoryConflictError, NativePaperFinancialUnavailableError),
                match=expected,
            ):
                asyncio.run(restore())


@contextmanager
def _same_actual_sqlite_store(inputs: InitialInputs) -> Iterator[InitialInputs]:
    rig, streams, settings, old_store = inputs
    old_store.close()
    reopened = ExecutionStoreRuntime(rig.clock, journal_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    try:
        directory = Path(settings.bootstrap.paths.data_dir)
        reopened.open_writer(
            core_database_settings(directory, busy_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS),
            wait_for_dead_holder=True,
        )
        reopened.open_paper(
            paper_database_settings(directory, busy_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
        )
        yield rig, streams, settings, reopened
    finally:
        reopened.close()


class _PostFullSourceError(Exception):
    """One test exception at the actual committed source capture, never a fake FULL."""


@dataclass
class _PostFullSourceObservation:
    case: InitialCase
    publish_code: CodeType
    error: BaseException
    work: NativePaperWork | None = None
    prior_source: NativePaperSourceV2 | None = None
    machine: object = None
    fingerprint: object = None
    accounted: int = 0
    retired: int = 0
    expected_error: str | None = None
    donor_calls: list[str] = dataclass_field(default_factory=list)

    def capture(self, code: CodeType, _offset: int) -> None:
        frame = sys._getframe(1)
        caller = frame.f_back
        if caller is not None and caller.f_code is defining_store._native_journal_source.__code__:
            caller = caller.f_back
        if caller is None or not self.select_committed(caller):
            return
        assert code is PaperRiskRepository.capture_source.__code__
        assert frame.f_locals["self"] is self.case.paper._risk
        assert frame.f_locals["writer"] is caller.f_locals["writer"]
        raise self.error

    def select_committed(self, caller: FrameType) -> bool:
        if caller.f_code is not self.publish_code or self.work is not None:
            return False
        values = caller.f_locals
        # These locals exist only beyond the original transaction's successful FULL.
        if "post_source" not in values or "post_error" not in values:
            return False
        assert values["self"] is self.case.paper
        writer = cast("WriterConnection", values["writer"])
        assert not writer.transaction_active
        work = cast("NativePaperWork", values["work"])
        checkpoint = values["checkpoint"]
        assert work in self.case.owner._works
        assert self.case.paper._native_commits.get(work) is None
        assert self.case.paper._risk_publication is not None
        assert self.case.paper._risk_publication.event_id == values["publication_id"]
        assert checkpoint.publication_id == values["publication_id"]
        self.work, self.prior_source, self.machine = work, self.case.owner._source, checkpoint
        self.fingerprint = self.case.paper._fingerprint(writer)
        return True

    def replace_supplier(
        self,
        code: CodeType,
        frame: FrameType,
        patch: pytest.MonkeyPatch,
        replacement: Literal["instance", "class"] | None,
    ) -> None:
        assert code is defining_store._native_journal_source.__code__
        caller = frame.f_back
        if caller is None or not self.select_committed(caller):
            return
        assert replacement is not None
        self.expected_error = "PAPER_JOURNAL_ORIGINAL_POST_COMMIT_SOURCE_REQUIRED"
        journal = self.case.paper._risk
        assert journal is not None

        def donor(*_args: object) -> object:
            self.donor_calls.append("callback")
            raise AssertionError("donated source capture must not execute")

        def getter(_journal: object) -> object:
            self.donor_calls.append("getter")
            return donor

        if replacement == "instance":
            patch.setattr(journal, "capture_source", donor)
        else:
            assert replacement == "class"
            patch.setattr(PaperRiskRepository, "capture_source", property(getter))

    def account_return(
        self, code: CodeType, _offset: int, result: object, frame: FrameType
    ) -> None:
        if frame.f_locals["work"] is not self.work:
            return
        assert code is NativePaperRiskRepository._account_journal_physical.__code__
        assert result is None
        assert frame.f_locals["self"] is self.case.owner
        receipt = frame.f_locals["receipt"]
        work = self.work
        assert work is not None
        assert self.accounted == 0
        assert receipt.source is None
        assert receipt.machine is self.machine
        assert self.case.owner._machine_snapshot is receipt.machine
        assert self.case.owner._digest == receipt.digest
        assert self.case.owner._source is self.prior_source
        assert work._accounted_root is self.case.owner._capture_root()
        calculated = receipt.calculation
        expected = calculated.before if calculated.after is None else calculated.after
        actual = work._accounted_root
        assert actual.head == expected.head
        assert actual.books is expected.books
        assert actual.receipts is expected.receipts
        assert actual.contexts is expected.contexts
        assert actual.records is expected.records
        latest = frame.f_locals["latest"]
        assert actual.clock is latest.clock
        assert actual.market is latest.market
        if self.expected_error is not None:
            error = self.case.paper._native_journal_sources[work][1]
            assert type(error) is RepositoryError
            assert str(error) == self.expected_error
            self.error = error
        _assert_actual_source_error_registry(self.case.paper, work, receipt, self.error)
        self.accounted += 1

    def retire_return(self, code: CodeType, _offset: int, result: object, frame: FrameType) -> None:
        if frame.f_locals["work"] is not self.work:
            return
        assert code is PaperRepository._retire_native_commit.__code__
        assert result is None
        assert self.accounted == 1
        assert self.retired == 0
        assert frame.f_locals["self"] is self.case.paper
        for name in (
            "_native_commits",
            "_native_returns",
            "_native_machine_commits",
            "_native_machine_returns",
            "_native_journal_sources",
        ):
            assert self.work not in vars(self.case.paper)[name]
        self.retired += 1


def _assert_actual_source_error_registry(
    paper: PaperRepository,
    work: NativePaperWork,
    receipt: NativePaperJournalPhysicalCommit | NativePaperSystemCommitReceipt,
    error: BaseException,
) -> None:
    """Each mutant of the new source/error join must refuse the genuine receipt."""
    original = paper._native_journal_sources[work]
    assert original[0] is None
    assert original[1] is error
    verify = PaperRepository._verify_native_commit
    verify(paper, work, receipt)
    expected = (
        "PAPER_NATIVE_SYSTEM_ACTUAL_FULL_RECEIPT_REQUIRED"
        if work._kind.value == "SYSTEM"
        else "PAPER_NATIVE_JOURNAL_ACTUAL_FULL_RECEIPT_REQUIRED"
    )
    try:
        paper._native_journal_sources.pop(work)
        with pytest.raises(RepositoryError, match="^" + expected + "$"):
            verify(paper, work, receipt)
    finally:
        paper._native_journal_sources[work] = original
    try:
        paper._native_journal_sources[work] = None, None
        with pytest.raises(RepositoryError, match="^" + expected + "$"):
            verify(paper, work, receipt)
    finally:
        paper._native_journal_sources[work] = original
    try:
        assert paper._native_owner is not None
        paper._native_journal_sources[work] = paper._native_owner._source, error
        with pytest.raises(RepositoryError, match="^" + expected + "$"):
            verify(paper, work, receipt)
    finally:
        paper._native_journal_sources[work] = original
    verify(paper, work, receipt)


@contextmanager
def _fail_actual_post_full_source(
    case: InitialCase,
    variant: Literal["journal", "system", "primary_observed"],
    *,
    replacement: Literal["instance", "class"] | None = None,
) -> Iterator[_PostFullSourceObservation]:
    """Keep every original function and cut one exact capture after its physical FULL."""
    operation = vars(PaperRepository)["_publish_native_" + variant]
    outer = operation.__code__
    nested = tuple(
        value
        for value in outer.co_consts
        if type(value) is type(outer) and value.co_name == "publish"
    )
    assert len(nested) == 1
    observation = _PostFullSourceObservation(
        case, nested[0], _PostFullSourceError("actual-post-FULL-source-capture")
    )
    patch = pytest.MonkeyPatch()

    def replace_supplier(code: CodeType, _offset: int) -> None:
        observation.replace_supplier(code, sys._getframe(1), patch, replacement)

    before = tuple(sys.monitoring.get_tool(index) for index in range(6))
    tool = next(index for index, owner in enumerate(before) if owner is None)
    originals = (
        PaperRiskRepository.capture_source,
        NativePaperRiskRepository._account_journal_physical,
        PaperRepository._retire_native_commit,
    )
    capture, account, retire = (fn.__code__ for fn in originals)
    start = capture if replacement is None else defining_store._native_journal_source.__code__
    sys.monitoring.use_tool_id(tool, "actual-post-FULL-source-error")
    try:
        sys.monitoring.register_callback(
            tool,
            sys.monitoring.events.PY_START,
            observation.capture if replacement is None else replace_supplier,
        )

        # One PY_RETURN callback selects the two defining original operations.
        def returned(code: CodeType, offset: int, result: object) -> None:
            if code is account:
                observation.account_return(code, offset, result, sys._getframe(1))
            else:
                assert code is retire
                observation.retire_return(code, offset, result, sys._getframe(1))

        sys.monitoring.register_callback(tool, sys.monitoring.events.PY_RETURN, returned)
        sys.monitoring.set_local_events(tool, start, sys.monitoring.events.PY_START)
        sys.monitoring.set_local_events(tool, account, sys.monitoring.events.PY_RETURN)
        sys.monitoring.set_local_events(tool, retire, sys.monitoring.events.PY_RETURN)
        yield observation
    finally:
        for code in (start, account, retire):
            sys.monitoring.set_local_events(tool, code, 0)
        sys.monitoring.register_callback(tool, sys.monitoring.events.PY_START, None)
        sys.monitoring.register_callback(tool, sys.monitoring.events.PY_RETURN, None)
        sys.monitoring.free_tool_id(tool)
        patch.undo()
        assert observation.donor_calls == []
        assert tuple(sys.monitoring.get_tool(index) for index in range(6)) == before
        assert (
            PaperRiskRepository.capture_source,
            NativePaperRiskRepository._account_journal_physical,
            PaperRepository._retire_native_commit,
        ) == originals
        assert operation.__code__ is outer


async def _assert_failed_full_retirement(
    observed: _PostFullSourceObservation, caught: BaseException
) -> None:
    case = observed.case
    assert caught is observed.error
    assert observed.work is not None
    assert observed.accounted == observed.retired == 1
    assert case.runtime._failure is caught
    assert case.runtime._job.physical_reaped
    assert not case.owner._works
    assert not case.paper._native_commits
    assert not case.paper._native_journal_sources
    assert case.owner._machine_snapshot is observed.machine
    assert case.owner._source is observed.prior_source
    assert case.owner._closed
    # Read the unchanged physical files through their SAME original Writer.
    assert await case.paper.owner.run(case.paper._fingerprint) == observed.fingerprint
    with pytest.raises(type(caught), match="^" + re.escape(str(caught)) + "$") as closed:
        await case.runtime.close()
    assert closed.value is caught
    case.close_error = caught


async def _exercise_genuine_system_source_error(
    initial_inputs: InitialInputs,
    monkeypatch: pytest.MonkeyPatch,
    replacement: Literal["instance", "class"] | None,
) -> None:
    async with (
        read_cases._active_case(initial_inputs, monkeypatch) as active,
        _actual_setting_chain(active, initial_inputs) as actual,
    ):
        original = actual.original
        deadline = active.case.paper.owner.clock.monotonic_ns() + FUNCTIONAL_NS
        intake = await original.intake.evaluate(
            original.intent,
            actor_cases._ActualPaperOccupancy(actual.records).occupied(original.intent),
        )
        assert intake.answer is not None, ("BEFORE_SYSTEM_P4", intake.refusal)
        assert intake.answer.approval is not None, intake.answer.verdict
        intake.answer.approval.verify()
        with _fail_actual_post_full_source(
            active.case, "system", replacement=replacement
        ) as observed:
            with pytest.raises(
                _PostFullSourceError if replacement is None else RepositoryError
            ) as caught:
                await actual.coordinator.prepare(original.intent, deadline_ns=deadline)
            await _assert_failed_full_retirement(observed, caught.value)
        key = DispatchKey(original.intent.intent_id, DispatchPurpose.SETTING_LEVERAGE, 0, 0)
        machine = active.case.owner.machine_snapshot()
        assert dict(machine.dispatch_states)[key] == "CREATED"
        assert key not in dict(machine.orders)
        events = await actor_cases._actual_paper_risk_events(active)
        assert _actual_setting_phases(events) == ("TX1",)
        assert machine.publication_id == events[-1][0]


def test_genuine_system_post_full_source_error_accounts_and_retires_original_work(
    initial_inputs: InitialInputs, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Omitting committed accounting, source/error custody or retirement turns RED."""
    asyncio.run(_exercise_genuine_system_source_error(initial_inputs, monkeypatch, None))


@pytest.mark.parametrize("replacement", ["instance", "class"])
def test_genuine_system_post_full_supplier_replacement_accounts_refusal_before_getter(
    initial_inputs: InitialInputs,
    monkeypatch: pytest.MonkeyPatch,
    replacement: Literal["instance", "class"],
) -> None:
    """Actual post-FULL supplier refusal retains its exact error and never invokes a donor."""
    asyncio.run(_exercise_genuine_system_source_error(initial_inputs, monkeypatch, replacement))


_SOURCE_SUPPLIER_MUTATIONS = (
    "instance",
    "class",
    "descriptor",
    "code",
    "source_alias",
    "class_alias",
    "helper_alias",
    "module",
    "owner",
    "graph_instance",
    "graph_class",
    "graph_property",
    "graph_member",
    "graph_module_name",
    "head_slot",
)


def _unexpected_post_full_capture_code(
    journal: PaperRiskRepository, _writer: WriterConnection, _cut: PaperFinancialCut
) -> NativePaperSourceV2:
    object.__getattribute__(journal, "__dict__")["_s5_capture_calls"].append("code")
    raise AssertionError("donated capture code must not execute")


def _substitute_source_supplier(
    patch: pytest.MonkeyPatch, journal: PaperRiskRepository, mutation: str, calls: list[str]
) -> None:
    def donor(*_args: object, **_kwargs: object) -> object:
        calls.append("callback")
        raise AssertionError("donated source supplier must not execute")

    def getter(_journal: object) -> object:
        calls.append("getter")
        return donor

    if mutation == "instance":
        patch.setattr(journal, "capture_source", donor)
    elif mutation == "class":
        patch.setattr(PaperRiskRepository, "capture_source", donor)
    elif mutation == "descriptor":
        patch.setattr(PaperRiskRepository, "capture_source", property(getter))
    elif mutation == "code":
        patch.setattr(journal, "_s5_capture_calls", calls, raising=False)
        patch.setattr(
            PaperRiskRepository.capture_source,
            "__code__",
            _unexpected_post_full_capture_code.__code__,
        )
    elif mutation == "source_alias":
        patch.setattr(defining_risk, "NativePaperSourceV2", donor)
    elif mutation == "class_alias":
        patch.setattr(defining_risk, "PaperRiskRepository", donor)
    elif mutation == "helper_alias":
        patch.setattr(defining_store, "_native_journal_source", donor)
    elif mutation == "module":
        patch.setitem(
            sys.modules, "trader.store.repos.paper_risk", type(defining_risk)("foreign-source-data")
        )
    elif mutation.startswith("graph_") or mutation == "head_slot":
        _substitute_graph_supplier(patch, journal, mutation, donor, getter)

    else:
        assert mutation == "owner"
        patch.setattr(journal, "owner", object())


@contextmanager
def _exercise_actual_supplier_restoration(case: InitialCase) -> Iterator[list[str]]:
    """Each refusal runs on the SAME actual post-FULL objects, then original capture succeeds."""
    original = defining_store._native_journal_source
    code = original.__code__
    outer = PaperRepository._publish_native_system.__code__
    publish = next(
        value
        for value in outer.co_consts
        if type(value) is type(outer) and value.co_name == "publish"
    )
    before = tuple(sys.monitoring.get_tool(index) for index in range(6))
    tool = next(index for index, value in enumerate(before) if value is None)
    controls: list[str] = []
    donor_calls: list[str] = []

    def entered(actual: CodeType, _offset: int) -> None:
        frame = sys._getframe(1)
        parent = frame.f_back
        if controls or parent is None or parent.f_code is not publish:
            return
        assert actual is code
        assert "post_source" in parent.f_locals
        assert "post_error" in parent.f_locals
        journal, writer, cut = (
            frame.f_locals["journal"],
            frame.f_locals["writer"],
            frame.f_locals["cut"],
        )
        assert frame.f_locals["paper"] is case.paper
        assert journal is case.paper._risk
        assert not writer.transaction_active
        assert case.paper._risk_publication is not None
        physical = case.paper._fingerprint(writer)
        healthy = original(case.paper, journal, writer, cut)
        assert healthy.risk_publication_id == case.paper._risk_publication.event_id
        for mutation in _SOURCE_SUPPLIER_MUTATIONS:
            # Nested helper starts have this test as caller and cannot retrigger this observer.
            with pytest.MonkeyPatch.context() as patch:
                _substitute_source_supplier(patch, journal, mutation, donor_calls)
                with pytest.raises(
                    RepositoryError, match=r"^PAPER_JOURNAL_ORIGINAL_POST_COMMIT_SOURCE_REQUIRED$"
                ):
                    original(case.paper, journal, writer, cut)
                assert donor_calls == []
            restored = original(case.paper, journal, writer, cut)
            assert restored == healthy
            assert case.paper._fingerprint(writer) == physical
            controls.append(mutation)

    sys.monitoring.use_tool_id(tool, "actual-source-supplier-refusal-restoration")
    try:
        sys.monitoring.register_callback(tool, sys.monitoring.events.PY_START, entered)
        sys.monitoring.set_local_events(tool, code, sys.monitoring.events.PY_START)
        yield controls
    finally:
        sys.monitoring.set_local_events(tool, code, 0)
        sys.monitoring.register_callback(tool, sys.monitoring.events.PY_START, None)
        sys.monitoring.free_tool_id(tool)
        assert tuple(sys.monitoring.get_tool(index) for index in range(6)) == before
        assert defining_store._native_journal_source is original
        assert original.__code__ is code
        assert donor_calls == []


async def _prepare_setting_with_supplier_controls(
    actual: _ActualSettingChain, deadline: int
) -> SettingsOutcome:
    with _exercise_actual_supplier_restoration(actual.original.active.case) as restored:
        result = await actual.coordinator.prepare(actual.original.intent, deadline_ns=deadline)
    assert tuple(restored) == _SOURCE_SUPPLIER_MUTATIONS
    return result


def _substitute_graph_supplier(
    patch: pytest.MonkeyPatch,
    journal: PaperRiskRepository,
    mutation: str,
    donor: Callable[..., object],
    getter: Callable[[object], object],
) -> None:
    graph = journal._risk_graph
    assert graph is not None
    if mutation == "graph_instance":
        patch.setattr(graph, "ledger", donor)
    elif mutation == "graph_class":
        patch.setattr(type(graph), "ledger", donor)
    elif mutation == "graph_property":
        patch.setattr(type(graph), "revision", property(getter))
    elif mutation == "graph_member":
        patch.setattr(type(graph), "_head", property(getter), raising=False)
    elif mutation == "graph_module_name":

        class ModuleNameDonor(str):
            __slots__ = ()

            def __hash__(self) -> int:
                donor()
                return 0

        patch.setattr(type(graph), "__module__", ModuleNameDonor(type(graph).__module__))
    else:
        assert mutation == "head_slot"
        patch.setattr(type(graph._head), "ledger", property(getter))
