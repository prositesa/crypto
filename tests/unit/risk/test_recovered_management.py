"""Recovered Risk decisions use the real memory audit/CAS, without invented entry facts."""

import asyncio
from collections.abc import Callable
from dataclasses import dataclass, replace
from decimal import Decimal

import pytest

from tests.unit.brain.management_builders import management_pack, management_request
from tests.unit.risk.engine_support import entry_case
from tests.unit.risk.fakes import FakeOperatingReader, FixedClock
from tests.unit.risk.input_support import make_spec
from tests.unit.risk.state_support import state
from tests.unit.risk.test_collector import _terms
from tests.unit.risk.test_owned_clock_source import ControlledClock, ControlledSource, _config
from trader.config.keys import RECON_ACCOUNT_MAX_AGE_MS
from trader.risk.engine import MemoryEmergencyJournal, PreviewPacket, RiskEngine
from trader.risk.inputs import RiskCollector
from trader.risk.memory_store import (
    AdmissionStamp,
    EvaluationRequest,
    InvalidCommit,
    MemoryRiskRepository,
    PreparedDecision,
    RecheckRequest,
    _request,
)
from trader.risk.recovered_management import (
    RecoveredRiskPacket,
    RecoveredRiskUnstampedError,
    recovered_answer,
    recovered_check_record,
)
from trader_domain.account_position_freshness import AccountPositionFreshnessSnapshot
from trader_domain.canonical_json import content_id
from trader_domain.contract_family import ContractFamily, ContractVenue, QuantityUnit
from trader_domain.exchange_models import MarginType
from trader_domain.manage_review import ReviewV2Action, ReviewV2Position
from trader_domain.manage_vocab import ExitCategory, ManageAction, ManageFilters
from trader_domain.recovered_management import (
    ManagementOperationHorizonV1,
    RecoveredManagementRequest,
    management_filters_from_spec,
    normalize_recovered_review,
)
from trader_domain.recovered_primary import RecoveredAccountPosition
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_intent import IntentEffect, RiskBook, TradeIntent
from trader_domain.risk_ports import AuditSink, AuditWriteError
from trader_domain.risk_records import GENESIS_HASH, ChainedRecord, RiskCheckRecord, content_hash
from trader_domain.risk_reservations import empty_ledger
from trader_domain.risk_verdict import VerdictDecision
from trader_domain.venue_models import VenuePosition, VenueScope
from trader_domain.venues import InstrumentKey, VenueId

BOOT = "12345678-1234-1234-1234-123456789abc"
DOMAIN = "time:[123]"
FRESHNESS_MONO_ORIGIN_NS = 1_000_000_000_000


def account_max_age_ns() -> int:
    milliseconds = RECON_ACCOUNT_MAX_AGE_MS.default.value
    assert type(milliseconds) is int
    assert milliseconds > 0
    return milliseconds * 1_000_000


def make_account_freshness(
    request: RecoveredManagementRequest, *, monotonic_ns: int
) -> AccountPositionFreshnessSnapshot:
    return AccountPositionFreshnessSnapshot(
        scope=request.position.position.scope,
        trade_ref=request.position.trade_ref,
        state_ver=request.position.state_ver,
        uncertainty_epoch=0,
        receive_boot_id=BOOT,
        time_namespace=DOMAIN,
        position_received_ns=monotonic_ns,
        mode_received_ns=monotonic_ns,
        algo_received_ns=monotonic_ns,
    )


def make_filters() -> ManageFilters:
    return management_filters_from_spec(
        make_spec(
            tick=Decimal("0.1"),
            step=Decimal("0.1"),
            min_qty=Decimal("0.1"),
            market_step=Decimal("0.1"),
            market_min_qty=Decimal("0.1"),
            min_notional=Decimal(0),
        )
    )


def make_request(
    *,
    action: ReviewV2Action = ReviewV2Action.CLOSE,
    signed_quantity: Decimal = Decimal(2),
    book: RiskBook = RiskBook.PAPER,
    horizon: bool = True,
    monotonic_origin_ns: int = 0,
) -> RecoveredManagementRequest:
    original = management_request(management_pack(book=book))
    native = VenuePosition(
        scope=VenueScope(book=book, venue_id=VenueId.BINANCE, segment=ContractVenue.USD_M),
        key=InstrumentKey(ContractVenue.USD_M, "BTCUSDT"),
        family=ContractFamily.CRYPTO_PERPETUAL,
        signed_quantity=signed_quantity,
        qty_unit=QuantityUnit.BASE,
        entry_price=None,
        mark_price=Decimal(100),
        liquidation_price=None,
        leverage=None,
        margin_type=MarginType.CROSSED,
        margin_asset="USDT",
        unrealized_pnl=None,
        update_time_ms=None,
    )
    recovered = RecoveredAccountPosition(
        trade_ref="trd_" + "0" * 26,
        position=native,
        state_ver=7,
        retired=False,
        stop_price=Decimal(90),
    )
    directive = ReviewV2Position(
        recovered.trade_ref,
        recovered.state_ver,
        action,
        Decimal("0.25") if action is ReviewV2Action.REDUCE else None,
        Decimal(95) if action is ReviewV2Action.TIGHTEN_STOP else None,
        None,
        ExitCategory.THESIS_INVALIDATED,
        (),
    )
    request_hash, result_hash = "1" * 64, "4" * 64
    return RecoveredManagementRequest(
        position=recovered,
        action=directive,
        scope=original.scope,
        delivery_ref=content_id(
            "rvd_", {"request_record_hash": request_hash, "result_record_hash": result_hash}
        ),
        request_id=original.request_id,
        request_record_hash=request_hash,
        dispatch_record_hash="2" * 64,
        invocation_record_hash="3" * 64,
        result_record_hash=result_hash,
        final_command=normalize_recovered_review(
            recovered, directive, make_filters(), mark=native.mark_price
        ),
        horizon=ManagementOperationHorizonV1(
            original_request_ref=original.scope.original_request_ref,
            issued_utc_ns=100,
            deadline_utc_ns=original.scope.deadline_utc_ns,
            issued_mono_ns=monotonic_origin_ns + 200,
            deadline_mono_ns=monotonic_origin_ns + 10000,
            boot_id=BOOT,
            time_namespace=DOMAIN,
        )
        if horizon
        else None,
    )


def make_packet(
    request: RecoveredManagementRequest,
    *,
    expected: AdmissionStamp | None = None,
) -> RecoveredRiskPacket:
    command = request.final_command
    freshness = (
        make_account_freshness(request, monotonic_ns=400)
        if command is not None and command.action is ManageAction.TIGHTEN_STOP
        else None
    )
    return RecoveredRiskPacket(
        request=request,
        expected=AdmissionStamp(request.book, 0, GENESIS_HASH) if expected is None else expected,
        current=request.position,
        current_evidence_ref=request.scope.evidence_ref,
        core_utc_ns=300,
        monotonic_ns=400,
        boot_id=BOOT,
        time_namespace=DOMAIN,
        # This is a distinct exchange clock; it must not expire a Core call.
        audit_utc_ns=5_000_000_000,
        current_filters=make_filters(),
        account_freshness=freshness,
        account_max_age_ns=account_max_age_ns(),
        decision_mono_ns=400,
        decision_domain=(BOOT, DOMAIN),
        oldest_scope_receipt_ns=400,
    )


@dataclass
class Source:
    change: Callable[[RecoveredRiskPacket], RecoveredRiskPacket] | None = None
    error: BaseException | None = None
    calls: int = 0

    async def collect(self, intent: TradeIntent, expected: AdmissionStamp) -> PreviewPacket:
        del intent, expected
        raise AssertionError("recovered reduction traversed the entry collector")

    async def collect_recovered(
        self, request: RecoveredManagementRequest, expected: AdmissionStamp
    ) -> RecoveredRiskPacket:
        self.calls += 1
        if self.error is not None:
            raise self.error
        packet = make_packet(request, expected=expected)
        return packet if self.change is None else self.change(packet)


def make_repository(
    *, book: RiskBook = RiskBook.PAPER, audit: AuditSink | None = None
) -> MemoryRiskRepository:
    clock = ControlledClock()
    source = ControlledSource(clock)
    return MemoryRiskRepository(
        states=(state(book=book, durable=book is RiskBook.LIVE),),
        ledgers=(empty_ledger(book),),
        clock_config=_config(clock, source),
        audit_tap=audit,
    )


def account_freshness_packet(packet: RecoveredRiskPacket, fault: str) -> RecoveredRiskPacket:
    """One valid operation; change only the account-observation fact under test."""
    now = FRESHNESS_MONO_ORIGIN_NS + 400
    snapshot = make_account_freshness(packet.request, monotonic_ns=now)
    max_age = account_max_age_ns()
    packet = replace(
        packet,
        monotonic_ns=now,
        decision_mono_ns=now,
        oldest_scope_receipt_ns=now,
        account_freshness=snapshot,
        account_max_age_ns=max_age,
    )
    if fault == "missing-snapshot":
        return replace(packet, account_freshness=None)
    if fault == "missing-max-age":
        return replace(packet, account_max_age_ns=None)
    if fault == "missing-algo":
        snapshot = replace(snapshot, algo_received_ns=None)
    elif fault == "stale-algo":
        snapshot = replace(snapshot, algo_received_ns=now - max_age - 1)
    elif fault == "future-algo":
        snapshot = replace(snapshot, algo_received_ns=now + 1)
    elif fault == "boot":
        snapshot = replace(snapshot, receive_boot_id="87654321-1234-1234-1234-123456789abc")
    elif fault == "namespace":
        snapshot = replace(snapshot, time_namespace="time:[456]")
    elif fault == "scope":
        snapshot = replace(
            snapshot,
            scope=VenueScope(
                book=RiskBook.LIVE, venue_id=VenueId.BINANCE, segment=ContractVenue.USD_M
            ),
        )
    elif fault == "trade-ref":
        snapshot = replace(snapshot, trade_ref="trd_" + "1" * 26)
    elif fault == "state-ver":
        snapshot = replace(snapshot, state_ver=snapshot.state_ver + 1)
    elif fault != "fresh":
        raise ValueError("unknown account freshness case")
    return replace(packet, account_freshness=snapshot)


@pytest.mark.parametrize(
    "action", [ReviewV2Action.TIGHTEN_STOP, ReviewV2Action.CLOSE, ReviewV2Action.REDUCE]
)
@pytest.mark.parametrize(
    "fault",
    [
        "missing-snapshot",
        "missing-max-age",
        "missing-algo",
        "stale-algo",
        "future-algo",
        "boot",
        "namespace",
        "scope",
        "trade-ref",
        "state-ver",
    ],
)
def test_account_algo_freshness_binds_tightening_without_blocking_position_exits(
    action: ReviewV2Action, fault: str
) -> None:
    request = make_request(action=action, monotonic_origin_ns=FRESHNESS_MONO_ORIGIN_NS)
    packet = account_freshness_packet(make_packet(request), fault)
    horizon = request.horizon
    assert horizon is not None
    assert (
        horizon.remaining_ns(
            monotonic_ns=packet.monotonic_ns,
            boot_id=packet.boot_id,
            time_namespace=packet.time_namespace,
        )
        == 9600
    )
    assert packet.current == request.position
    assert packet.current_evidence_ref == request.scope.evidence_ref
    source = Source(lambda original: account_freshness_packet(original, fault))
    answer = asyncio.run(RiskEngine(make_repository(), source).evaluate_recovered(request))
    if fault == "missing-max-age":
        assert answer.verdict.reason_codes == (RiskCode.UNKNOWN_POSITION_STATE,)
    elif action is ReviewV2Action.TIGHTEN_STOP:
        assert answer.verdict.reason_codes == (RiskCode.STATE_NOT_RESTORED,)
    else:
        assert answer.verdict.decision is VerdictDecision.APPROVED


@pytest.mark.parametrize("boundary", ["now", "max-age"])
def test_actual_tightening_accepts_current_algo_receipt_at_inclusive_age_limit(
    boundary: str,
) -> None:
    request = make_request(
        action=ReviewV2Action.TIGHTEN_STOP, monotonic_origin_ns=FRESHNESS_MONO_ORIGIN_NS
    )

    def at_boundary(packet: RecoveredRiskPacket) -> RecoveredRiskPacket:
        packet = account_freshness_packet(packet, "fresh")
        snapshot = packet.account_freshness
        assert snapshot is not None
        age = 0 if boundary == "now" else account_max_age_ns()
        return replace(
            packet,
            account_freshness=replace(snapshot, algo_received_ns=packet.monotonic_ns - age),
        )

    answer = asyncio.run(
        RiskEngine(make_repository(), Source(at_boundary)).evaluate_recovered(request)
    )
    assert answer.verdict.decision is VerdictDecision.APPROVED


@pytest.mark.parametrize("max_age", [0, True])
def test_packet_requires_a_positive_native_account_max_age(max_age: int) -> None:
    request = make_request()
    packet = make_packet(request)
    with pytest.raises(ValueError, match="exact recovered Risk source facts"):
        replace(packet, account_max_age_ns=max_age)


@pytest.mark.parametrize(
    "action", [ReviewV2Action.CLOSE, ReviewV2Action.REDUCE, ReviewV2Action.TIGHTEN_STOP]
)
def test_real_recovered_decision_commits_without_entry_facts_or_lease(
    action: ReviewV2Action, monkeypatch: pytest.MonkeyPatch
) -> None:
    request, repository, source = make_request(action=action), make_repository(), Source()

    def no_admission(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("a recovered reduction took entry admission")

    monkeypatch.setattr(repository, "admission", no_admission)
    before = repository.read(request.book)
    answer = asyncio.run(RiskEngine(repository, source).evaluate_recovered(request))
    receipt = repository.lookup(EvaluationRequest(request))
    assert before is not None
    assert receipt is not None
    assert answer.verdict.decision is VerdictDecision.APPROVED
    assert answer.verdict.effect is IntentEffect.RISK_REDUCING
    assert answer.approval is None
    assert answer.protection_approval is None
    assert answer.verdict.reservation_id is None
    assert receipt.ledger_after == before.ledger
    assert receipt.states_after == before.states
    assert receipt.context is None
    assert receipt.cash is None
    assert len(receipt.records) == source.calls == 1
    record = receipt.records[0]
    assert isinstance(record, RiskCheckRecord)
    assert record.at_utc_ns == 5_000_000_000
    assert "strategy_version_id" not in record.intent
    assert record.intent["request_record_hash"] == "1" * 64
    record.verify()


@pytest.mark.parametrize(
    ("change", "code"),
    [
        (lambda p: replace(p, current=None), RiskCode.UNKNOWN_POSITION_STATE),
        (lambda p: replace(p, current_evidence_ref=None), RiskCode.UNKNOWN_POSITION_STATE),
        (lambda p: replace(p, current_evidence_ref="position:changed"), RiskCode.STALE_INTENT),
        (
            lambda p: replace(p, current=replace(p.request.position, state_ver=8)),
            RiskCode.STALE_INTENT,
        ),
        (
            lambda p: replace(p, core_utc_ns=10000, monotonic_ns=10000, decision_mono_ns=10000),
            RiskCode.STALE_INTENT,
        ),
        (lambda p: replace(p, monotonic_ns=10000, decision_mono_ns=10000), RiskCode.STALE_INTENT),
        (
            lambda p: replace(p, boot_id="87654321-1234-1234-1234-123456789abc"),
            RiskCode.STATE_NOT_RESTORED,
        ),
        (lambda p: replace(p, time_namespace="time:[456]"), RiskCode.STATE_NOT_RESTORED),
    ],
)
def test_current_source_or_original_horizon_cannot_be_replaced_by_review_data(
    change: Callable[[RecoveredRiskPacket], RecoveredRiskPacket], code: RiskCode
) -> None:
    request, repository = make_request(), make_repository()
    answer = asyncio.run(RiskEngine(repository, Source(change)).evaluate_recovered(request))
    assert answer.verdict.decision is VerdictDecision.REJECTED
    assert answer.verdict.reason_codes == (code,)
    assert repository.lookup(EvaluationRequest(request)) is not None


def test_historical_missing_horizon_remains_unknown() -> None:
    request = make_request(horizon=False)
    answer = asyncio.run(RiskEngine(make_repository(), Source()).evaluate_recovered(request))
    assert answer.verdict.reason_codes == (RiskCode.STATE_NOT_RESTORED,)


def test_original_review_without_a_pre_risk_final_command_stays_unknown() -> None:
    request = make_request().model_copy(update={"final_command": None})
    repository = make_repository()
    answer = asyncio.run(RiskEngine(repository, Source()).evaluate_recovered(request))
    assert answer.verdict.reason_codes == (RiskCode.STATE_NOT_RESTORED,)
    receipt = repository.lookup(EvaluationRequest(request))
    assert receipt is not None
    record = receipt.records[0]
    assert type(record) is RiskCheckRecord
    assert "final_command" not in record.intent


def test_risk_records_the_pre_normalized_quantity_with_the_original_review() -> None:
    request, repository = make_request(action=ReviewV2Action.REDUCE), make_repository()
    command = request.final_command
    assert command is not None
    assert command.action is ManageAction.REDUCE
    assert command.quantity == Decimal("0.5")
    assert request.action.reduce_fraction == Decimal("0.25")
    answer = asyncio.run(RiskEngine(repository, Source()).evaluate_recovered(request))
    assert answer.verdict.decision is VerdictDecision.APPROVED
    receipt = repository.lookup(EvaluationRequest(request))
    assert receipt is not None
    assert type(receipt.request.intent) is RecoveredManagementRequest
    assert receipt.request.intent.final_command == command
    assert receipt.request.intent.action == request.action


@pytest.mark.parametrize("action", [ReviewV2Action.REDUCE, ReviewV2Action.TIGHTEN_STOP])
def test_missing_current_filters_cannot_verify_a_partial_or_stop_command(
    action: ReviewV2Action,
) -> None:
    request = make_request(action=action)
    source = Source(lambda packet: replace(packet, current_filters=None))
    answer = asyncio.run(RiskEngine(make_repository(), source).evaluate_recovered(request))
    assert answer.verdict.reason_codes == (RiskCode.STATE_NOT_RESTORED,)


def test_original_full_close_needs_no_entry_filters_or_mark() -> None:
    request = make_request()
    current = replace(
        request.position,
        position=request.position.position.model_copy(update={"mark_price": None}),
    )
    source = Source(lambda packet: replace(packet, current=current, current_filters=None))
    answer = asyncio.run(RiskEngine(make_repository(), source).evaluate_recovered(request))
    assert answer.verdict.decision is VerdictDecision.APPROVED


def test_current_filter_change_refuses_the_command_without_resizing_it() -> None:
    request = make_request(action=ReviewV2Action.REDUCE)
    changed = replace(make_filters(), step=Decimal("0.3"))
    source = Source(lambda packet: replace(packet, current_filters=changed))
    repository = make_repository()
    answer = asyncio.run(RiskEngine(repository, source).evaluate_recovered(request))
    assert answer.verdict.reason_codes == (RiskCode.REDUCE_ONLY_REQUIRED,)
    receipt = repository.lookup(EvaluationRequest(request))
    assert receipt is not None
    assert type(receipt.request.intent) is RecoveredManagementRequest
    assert receipt.request.intent.final_command == request.final_command


def test_risk_does_not_promote_a_partial_command_when_current_remainder_would_be_dust() -> None:
    request = make_request(action=ReviewV2Action.REDUCE, signed_quantity=Decimal("1.5"))
    command = request.final_command
    assert command is not None
    assert command.action is ManageAction.REDUCE
    filters = replace(make_filters(), min_qty=Decimal(1))
    source = Source(lambda packet: replace(packet, current_filters=filters))
    answer = asyncio.run(RiskEngine(make_repository(), source).evaluate_recovered(request))
    assert answer.verdict.reason_codes == (RiskCode.REDUCE_ONLY_REQUIRED,)
    assert request.final_command == command


def test_dust_close_is_fixed_before_risk_and_audits_the_original_reduce_advice() -> None:
    original = make_request(action=ReviewV2Action.REDUCE, signed_quantity=Decimal("1.5"))
    advice = replace(original.action, reduce_fraction=Decimal("0.75"))
    filters = replace(make_filters(), min_qty=Decimal(1))
    command = normalize_recovered_review(
        original.position, advice, filters, mark=original.position.position.mark_price
    )
    assert command is not None
    assert command.action is ManageAction.CLOSE
    assert command.quantity == Decimal("1.5")
    request = original.model_copy(update={"action": advice, "final_command": command})
    source = Source(lambda packet: replace(packet, current_filters=filters))
    repository = make_repository()
    answer = asyncio.run(RiskEngine(repository, source).evaluate_recovered(request))
    assert answer.verdict.decision is VerdictDecision.APPROVED
    receipt = repository.lookup(EvaluationRequest(request))
    assert receipt is not None
    assert type(receipt.request.intent) is RecoveredManagementRequest
    assert receipt.request.intent.action.action is ReviewV2Action.REDUCE
    assert receipt.request.intent.final_command == command


def test_core_utc_backstep_keeps_valid_close_inside_original_native_cap() -> None:
    request, repository = make_request(), make_repository()
    horizon = request.horizon
    assert horizon is not None
    source = Source(
        lambda packet: replace(
            packet,
            core_utc_ns=horizon.issued_utc_ns - 1,
            monotonic_ns=(horizon.issued_mono_ns + horizon.deadline_mono_ns) // 2,
            decision_mono_ns=(horizon.issued_mono_ns + horizon.deadline_mono_ns) // 2,
        )
    )
    answer = asyncio.run(RiskEngine(repository, source).evaluate_recovered(request))
    assert answer.verdict.decision is VerdictDecision.APPROVED
    assert source.calls == 1
    receipt = repository.lookup(EvaluationRequest(request))
    assert receipt is not None
    assert type(receipt.request.intent) is RecoveredManagementRequest
    assert receipt.request.intent.horizon == horizon


@pytest.mark.parametrize("audit_time", [987654, 0])
def test_unsigned_source_packet_gets_actual_collector_stamp_before_risk_audit(
    audit_time: int,
) -> None:
    request, repository = make_request(), make_repository()
    unsigned = replace(make_packet(request), audit_utc_ns=None)
    assert unsigned.audit_utc_ns is None
    source = Source(lambda packet: replace(packet, audit_utc_ns=None))
    case = entry_case()
    clock = FixedClock((audit_time,))
    collector = RiskCollector(
        repository,
        venues={},
        operating=FakeOperatingReader(),
        clock=clock,
        terms=_terms(case[5]),
        offline_limits=case[2],
        recovered_source=source,
    )
    answer = asyncio.run(RiskEngine(repository, collector).evaluate_recovered(request))
    assert answer.verdict.decision is VerdictDecision.APPROVED
    assert clock.reads == source.calls == 1
    receipt = repository.lookup(EvaluationRequest(request))
    assert receipt is not None
    assert receipt.records[0].at_utc_ns == audit_time
    assert receipt.request.intent == request
    assert unsigned.audit_utc_ns is None


def test_unavailable_actual_collector_clock_cannot_be_replaced_with_unread_zero() -> None:
    request, repository = make_request(), make_repository()
    before = repository._capture_root()
    source = Source(lambda packet: replace(packet, audit_utc_ns=None))
    case, clock = entry_case(), FixedClock((None,))
    collector = RiskCollector(
        repository,
        venues={},
        operating=FakeOperatingReader(),
        clock=clock,
        terms=_terms(case[5]),
        offline_limits=case[2],
        recovered_source=source,
    )
    with pytest.raises(RecoveredRiskUnstampedError, match="corrected clock is unavailable"):
        asyncio.run(RiskEngine(repository, collector).evaluate_recovered(request))
    assert repository._capture_root() is before
    assert repository.lookup(EvaluationRequest(request)) is None
    assert clock.reads == source.calls == 1


def test_unsigned_packet_cannot_reach_risk_audit_without_its_collector() -> None:
    request, repository = make_request(), make_repository()
    before = repository._capture_root()
    engine = RiskEngine(repository, Source(lambda packet: replace(packet, audit_utc_ns=None)))
    with pytest.raises(RecoveredRiskUnstampedError, match="collector audit stamp"):
        asyncio.run(engine.evaluate_recovered(request))
    assert repository._capture_root() is before
    assert repository.lookup(EvaluationRequest(request)) is None
    assert engine.audit_failures == 0
    with pytest.raises(RecoveredRiskUnstampedError, match="collector audit stamp"):
        recovered_answer(
            request, replace(make_packet(request), audit_utc_ns=None), engine_version="test"
        )


@pytest.mark.parametrize("action", [ReviewV2Action.HOLD, ReviewV2Action.RE_STUDY])
def test_nonfinancial_reply_does_not_become_a_reducing_order(action: ReviewV2Action) -> None:
    request = make_request(action=action)
    answer = asyncio.run(RiskEngine(make_repository(), Source()).evaluate_recovered(request))
    assert answer.verdict.reason_codes == (RiskCode.STATE_NOT_RESTORED,)


@pytest.mark.parametrize("signed", [Decimal(2), Decimal(-2)])
def test_only_directional_tightening_is_a_reduction(signed: Decimal) -> None:
    request = make_request(action=ReviewV2Action.TIGHTEN_STOP, signed_quantity=signed)
    answer = recovered_answer(request, make_packet(request), engine_version="test")
    assert (answer.verdict.decision is VerdictDecision.APPROVED) is (signed > 0)


def test_recovered_inputs_hash_retains_actual_position_and_separate_clock_readings() -> None:
    request = make_request()
    packet = make_packet(request)
    answer = recovered_answer(request, packet, engine_version="test")
    legacy_packet = replace(
        packet,
        account_max_age_ns=None,
        decision_mono_ns=None,
        decision_domain=None,
        oldest_scope_receipt_ns=None,
    )
    legacy_answer = recovered_answer(request, legacy_packet, engine_version="test")
    assert legacy_answer.verdict.reason_codes == (RiskCode.STATE_NOT_RESTORED,)
    expected_packet = {
        "request": request,
        "expected": {"book": RiskBook.PAPER, "revision": 0, "audit_head": GENESIS_HASH},
        "current": {
            "trade_ref": request.position.trade_ref,
            "position": request.position.position,
            "state_ver": 7,
            "retired": False,
            "stop_price": Decimal(90),
            "protection": None,
        },
        "current_evidence_ref": request.scope.evidence_ref,
        "core_utc_ns": 300,
        "monotonic_ns": 400,
        "boot_id": BOOT,
        "time_namespace": DOMAIN,
        "audit_utc_ns": 5_000_000_000,
        "current_filters": {
            "tick": Decimal("0.1"),
            "step": Decimal("0.1"),
            "min_qty": Decimal("0.1"),
            "min_notional": Decimal(0),
            "contract_size": None,
        },
    }
    assert legacy_answer.verdict.inputs_hash == content_hash(
        {"request": request, "current": expected_packet}
    )
    expected_packet.update(
        account_max_age_ns=account_max_age_ns(),
        decision_mono_ns=400,
        decision_domain=(BOOT, DOMAIN),
        oldest_scope_receipt_ns=400,
    )
    assert answer.verdict.inputs_hash == content_hash(
        {"request": request, "current": expected_packet}
    )
    changed = recovered_answer(
        request, replace(packet, monotonic_ns=401, decision_mono_ns=401), engine_version="test"
    )
    assert changed.verdict.decision is VerdictDecision.APPROVED
    assert changed.verdict.inputs_hash != answer.verdict.inputs_hash


def test_mark_and_observation_time_movement_alone_do_not_refuse() -> None:
    request = make_request()
    current = replace(
        request.position,
        position=request.position.position.model_copy(
            update={"mark_price": Decimal(105), "update_time_ms": 123}
        ),
    )
    source = Source(lambda packet: replace(packet, current=current))
    answer = asyncio.run(RiskEngine(make_repository(), source).evaluate_recovered(request))
    assert answer.verdict.decision is VerdictDecision.APPROVED
    assert source.calls == 1


def test_retry_returns_original_audited_answer_without_collecting_or_renewing() -> None:
    request, repository, source = make_request(), make_repository(), Source()
    engine = RiskEngine(repository, source)
    first = asyncio.run(engine.evaluate_recovered(request))
    source.error = AssertionError("a retry collected facts or renewed a horizon")
    assert asyncio.run(engine.evaluate_recovered(request)) == first
    assert source.calls == 1
    changed = request.model_copy(update={"request_id": "req_" + "1" * 26})
    duplicate = asyncio.run(engine.evaluate_recovered(changed))
    assert RiskCode.DUPLICATE_INTENT in duplicate.verdict.reason_codes
    assert source.calls == 1


def test_legacy_entry_api_does_not_accept_recovered_position_data() -> None:
    request, repository = make_request(), make_repository()
    with pytest.raises(TypeError, match="TradeIntent"):
        asyncio.run(RiskEngine(repository, Source()).evaluate(request))  # type: ignore[arg-type]
    assert repository.lookup(EvaluationRequest(request)) is None


def test_ordinary_source_without_current_recovered_facts_records_a_refusal() -> None:
    class EntryOnlySource:
        async def collect(self, intent: TradeIntent, expected: AdmissionStamp) -> PreviewPacket:
            del intent, expected
            raise AssertionError("a missing recovered source traversed entry collection")

    request, repository = make_request(), make_repository()
    answer = asyncio.run(RiskEngine(repository, EntryOnlySource()).evaluate_recovered(request))
    assert answer.verdict.reason_codes == (RiskCode.CALC_FAILURE,)
    assert repository.lookup(EvaluationRequest(request)) is not None


def test_cancellation_does_not_turn_into_a_committed_refusal() -> None:
    request, repository = make_request(), make_repository()
    with pytest.raises(asyncio.CancelledError):
        asyncio.run(
            RiskEngine(repository, Source(error=asyncio.CancelledError())).evaluate_recovered(
                request
            )
        )
    assert repository.lookup(EvaluationRequest(request)) is None


class RefusingAudit:
    def head_hash(self) -> str:
        return GENESIS_HASH

    def append(self, record: ChainedRecord) -> None:
        del record
        raise AuditWriteError("audit disk unavailable")


def test_inv20_keeps_a_reduction_and_actual_record_in_the_same_emergency_journal() -> None:
    request, journal = make_request(), MemoryEmergencyJournal()
    repository = make_repository(audit=RefusingAudit())
    engine = RiskEngine(repository, Source(), journal=journal)
    answer = asyncio.run(engine.evaluate_recovered(request))
    assert answer.verdict.decision is VerdictDecision.APPROVED
    assert repository.lookup(EvaluationRequest(request)) is None
    assert engine.audit_failures == len(journal.failures) == 1
    failure = journal.failures[0]
    assert failure.intent == request
    assert failure.answer == answer
    assert failure.record is not None
    failure.record.verify()


def test_recovered_request_cannot_be_used_as_an_entry_recheck() -> None:
    request = make_request()
    with pytest.raises(InvalidCommit):
        # Deliberately pass the wrong request kind at the public codec boundary.
        _request(RecheckRequest(request, GENESIS_HASH))  # type: ignore[arg-type]


def test_recovered_unit_cannot_change_risk_state() -> None:
    request, repository = make_request(), make_repository()
    engine = RiskEngine(repository, Source())
    asyncio.run(engine.evaluate_recovered(request))
    receipt = repository.lookup(EvaluationRequest(request))
    assert receipt is not None
    # A novel valid request key, carrying a forbidden state update, must be rejected.
    other = make_request(action=ReviewV2Action.REDUCE)
    packet = make_packet(other, expected=receipt.after)
    answer = recovered_answer(other, packet, engine_version="test")
    record = recovered_check_record(
        other, answer.verdict, prev_hash=receipt.after.audit_head, at_utc_ns=500
    )
    with pytest.raises(InvalidCommit, match="no entry or state effects"):
        repository.commit(
            PreparedDecision(
                EvaluationRequest(other),
                receipt.after,
                answer,
                receipt.states_after,
                (record,),
                None,
                None,
                receipt.ledger_after,
            )
        )


@pytest.mark.parametrize("movement", ["forward-within-mono", "back-after-mono"])
def test_original_recovered_risk_horizon_uses_monotonic_elapsed_time(movement: str) -> None:
    request = make_request(action=ReviewV2Action.CLOSE)
    horizon = request.horizon
    assert horizon is not None

    def moved(packet: RecoveredRiskPacket) -> RecoveredRiskPacket:
        if movement == "forward-within-mono":
            return replace(packet, core_utc_ns=horizon.deadline_utc_ns + 1)
        return replace(
            packet,
            core_utc_ns=horizon.issued_utc_ns,
            monotonic_ns=horizon.deadline_mono_ns,
            decision_mono_ns=horizon.deadline_mono_ns,
        )

    answer = asyncio.run(RiskEngine(make_repository(), Source(moved)).evaluate_recovered(request))
    if movement == "forward-within-mono":
        assert answer.verdict.decision is VerdictDecision.APPROVED
    else:
        assert answer.verdict.reason_codes == (RiskCode.STALE_INTENT,)


@pytest.mark.parametrize(
    ("change", "code"),
    [
        (lambda p: replace(p, decision_mono_ns=None), RiskCode.STATE_NOT_RESTORED),
        (lambda p: replace(p, decision_domain=None), RiskCode.STATE_NOT_RESTORED),
        (
            lambda p: replace(p, decision_domain=(BOOT, "time:[456]")),
            RiskCode.STATE_NOT_RESTORED,
        ),
        (lambda p: replace(p, decision_mono_ns=399), RiskCode.STATE_NOT_RESTORED),
        (lambda p: replace(p, oldest_scope_receipt_ns=None), RiskCode.UNKNOWN_POSITION_STATE),
        (
            lambda p: replace(p, oldest_scope_receipt_ns=0, account_max_age_ns=399),
            RiskCode.UNKNOWN_POSITION_STATE,
        ),
    ],
)
def test_original_decision_requires_current_domain_and_complete_scope_age(
    change: Callable[[RecoveredRiskPacket], RecoveredRiskPacket], code: RiskCode
) -> None:
    request = make_request()
    answer = asyncio.run(RiskEngine(make_repository(), Source(change)).evaluate_recovered(request))
    assert answer.verdict.reason_codes == (code,)


def test_scope_receipt_at_inclusive_age_boundary_remains_usable() -> None:
    request = make_request()
    source = Source(
        lambda packet: replace(packet, oldest_scope_receipt_ns=0, account_max_age_ns=400)
    )
    answer = asyncio.run(RiskEngine(make_repository(), source).evaluate_recovered(request))
    assert answer.verdict.decision is VerdictDecision.APPROVED
