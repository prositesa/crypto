"""Recovered management uses real Risk decisions and ordinary OMS purposes.

Port controls below prove the bounded adapter contract. The separate Desk cases
use the existing real ExecEngine/SimExchange E19 rig, never native/PAPER evidence.
The fixture's entry exists only to seed its venue; the new Desk receives solely
the observed recovered position and its actual working stop.
"""

import asyncio
from collections.abc import Awaitable
from dataclasses import dataclass, field, replace
from decimal import Decimal, localcontext

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.execution.e12_support import KEYS, E12Rig, filled_rig
from tests.unit.risk.input_support import make_spec
from tests.unit.risk.test_recovered_management import (
    BOOT,
    DOMAIN,
    Source,
    make_repository,
)
from tests.unit.risk.test_recovered_management import (
    make_request as raw_request,
)
from trader.execution.protection import (
    MoveOutcome,
    ProtectionDesk,
    RecoveredProtectionBinding,
)
from trader.execution.recovered_account_management import (
    RecoveredAccountManagement,
    RecoveredManagementCurrent,
    RecoveredManagementStatus,
    management_filters,
    management_order,
)
from trader.execution.system import SystemReport, SystemStatus, SystemWrite
from trader.risk.engine import RiskEngine
from trader.risk.memory_store import EvaluationRequest
from trader_domain.clock import NS_PER_MS, ManualClock
from trader_domain.contract_family import ContractFamily
from trader_domain.exec_ids import DispatchKey, DispatchPurpose
from trader_domain.exec_plan import RecoveredProtectionContext, Refusal, plan_protection
from trader_domain.guard_wire import GateEffect, GateEnvelope, GateOrigin
from trader_domain.manage_review import ReviewV2Action
from trader_domain.manage_vocab import ExitCategory
from trader_domain.recovered_management import (
    RecoveredManagementRequest,
    normalize_recovered_review,
)
from trader_domain.recovered_primary import RecoveredAccountPosition, RecoveredAccountProtection
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_ports import GateAnswer
from trader_domain.venue_models import OrderRequest, VenueCapabilities

D = Decimal
HELD_QUANTITY = D(2)


def request_with(
    original: RecoveredManagementRequest, **changes: object
) -> RecoveredManagementRequest:
    """Keep native dataclass inputs when exercising the strict Python constructor."""
    fields = {name: getattr(original, name) for name in RecoveredManagementRequest.model_fields}
    fields.update(changes)
    return RecoveredManagementRequest.model_validate(fields, strict=True)


def make_request(
    *, action: ReviewV2Action = ReviewV2Action.CLOSE, signed_quantity: Decimal = HELD_QUANTITY
) -> RecoveredManagementRequest:
    original = raw_request(action=action, signed_quantity=signed_quantity)
    command = normalize_recovered_review(
        original.position,
        original.action,
        management_filters(make_spec()),
        mark=original.position.position.mark_price,
    )
    return request_with(original, final_command=command)


def current(request: RecoveredManagementRequest) -> RecoveredManagementCurrent:
    native = request.position.position
    return RecoveredManagementCurrent(
        position=request.position,
        evidence_ref=request.scope.evidence_ref,
        boot_id=BOOT,
        time_namespace=DOMAIN,
        spec=make_spec(),
        capabilities=VenueCapabilities(scope=native.scope),
        envelope=GateEnvelope(
            origin=GateOrigin.SYSTEM,
            effect=GateEffect.RISK_REDUCING,
            reference_symbol=native.key.symbol,
            authority_ref=None,
            authority_kind=None,
            declared_stop=request.position.stop_price,
            worst_entry_price=None,
            target_leverage=None,
            margin_type=None,
            ceiling_set_sha256="0" * 64,
            guard_facts_sha256=None,
            facts_seq=None,
            mark_event_ms=None,
            bracket_sha256=None,
        ),
    )


@dataclass
class FreshSource:
    value: RecoveredManagementCurrent
    waits: list[int] = field(default_factory=list)
    after_read: asyncio.Event | None = None
    started: asyncio.Event | None = None

    async def current(
        self, request: RecoveredManagementRequest, *, deadline_ns: int
    ) -> RecoveredManagementCurrent:
        self.waits.append(deadline_ns)
        if self.started is not None:
            self.started.set()
        if self.after_read is not None:
            await self.after_read.wait()
        if self.value.position is not None:
            assert request.position.trade_ref == self.value.position.trade_ref
        return self.value


@dataclass
class Guard:
    refusal: RiskCode | None = None
    calls: int = 0

    def check(
        self, request: RecoveredManagementRequest, actual: RecoveredManagementCurrent
    ) -> RiskCode | None:
        assert actual.evidence_ref == request.scope.evidence_ref
        self.calls += 1
        return self.refusal


@dataclass
class Writer:
    orders: list[tuple[SystemWrite, int, bool, str | None]] = field(default_factory=list)

    async def submit_system(
        self,
        request: SystemWrite,
        *,
        family: ContractFamily,
        envelope: GateEnvelope | None,
        origin: GateOrigin,
        trade_id: str | None,
        safety_exit: bool,
        deadline_ns: int,
    ) -> SystemReport:
        assert family is ContractFamily.CRYPTO_PERPETUAL
        assert isinstance(request, OrderRequest)
        assert envelope is request.envelope
        assert origin is GateOrigin.SYSTEM
        self.orders.append((request, deadline_ns, safety_exit, trade_id))
        return SystemReport(request.dispatch_key, SystemStatus.NOT_SENT)


def approved(request: RecoveredManagementRequest) -> GateAnswer:
    return asyncio.run(RiskEngine(make_repository(), Source()).evaluate_recovered(request))


@pytest.mark.parametrize(
    ("action", "quantity", "purpose", "role"),
    [
        (ReviewV2Action.CLOSE, D(2), "MANAGEMENT_CLOSE", "cls"),
        (ReviewV2Action.REDUCE, D("0.5"), "MANAGEMENT_REDUCE", "red"),
    ],
)
def test_normal_management_does_not_claim_an_emergency_or_entry(
    action: ReviewV2Action, quantity: Decimal, purpose: str, role: str
) -> None:
    request = make_request(action=action)
    order = management_order(request, current(request))
    assert order.quantity == quantity
    assert order.dispatch_key.purpose.value == purpose
    assert order.client_id[:3] == role
    assert order.reduce_only is True
    assert order.side.value == "SELL"
    assert order.envelope is not None
    assert order.envelope.origin is GateOrigin.SYSTEM


def test_reduction_grid_is_exact_under_low_decimal_precision() -> None:
    request = make_request(action=ReviewV2Action.REDUCE, signed_quantity=D("2.123456789"))
    live = current(request)
    with localcontext() as context:
        context.prec = 2
        order = management_order(request, live)
    assert order.quantity == D("0.530")


def test_partial_risk_verdict_never_becomes_a_dust_reduction_or_unreviewed_full_close() -> None:
    original = make_request(action=ReviewV2Action.REDUCE, signed_quantity=D("1.5"))
    advice = replace(original.action, reduce_fraction=D("0.75"))
    actual = current(original)
    spec = actual.spec
    assert spec is not None
    before = spec.model_copy(
        update={"market_step": D("0.1"), "market_min_qty": D("0.1"), "min_notional": D(0)}
    )
    command = normalize_recovered_review(
        original.position,
        advice,
        management_filters(before),
        mark=original.position.position.mark_price,
    )
    assert command is not None
    assert command.action.value == "REDUCE"
    assert command.quantity == D("1.1")
    request = request_with(original, action=advice, final_command=command)
    actual = replace(
        actual,
        spec=before.model_copy(update={"market_min_qty": D(1)}),
    )
    with pytest.raises(ValueError, match="unplaceable remainder"):
        management_order(request, actual)
    source, guard, writer = FreshSource(actual), Guard(), Writer()
    rig = filled_rig(serial=913)
    adapter = RecoveredAccountManagement(
        clock=ManualClock(300, 400), source=source, guard=guard, writer=writer, desk=rig.desk
    )
    repository = make_repository()
    answer = asyncio.run(RiskEngine(repository, Source()).evaluate_recovered(request))
    assert answer.verdict.decision.value == "APPROVED"
    receipt = repository.lookup(EvaluationRequest(request))
    assert receipt is not None
    assert type(receipt.request.intent) is RecoveredManagementRequest
    assert receipt.request.intent.action == advice
    assert receipt.request.intent.final_command == command
    assert len(receipt.records) == 1
    outcome = asyncio.run(adapter.execute(request, answer))
    assert outcome.status is RecoveredManagementStatus.HELD
    assert writer.orders == []


def test_dust_close_is_finalized_and_audited_before_risk_with_original_advice_unchanged() -> None:
    original = make_request(action=ReviewV2Action.REDUCE, signed_quantity=D("1.5"))
    advice = replace(original.action, reduce_fraction=D("0.75"))
    actual = current(original)
    spec = actual.spec
    assert spec is not None
    actual = replace(
        actual,
        spec=spec.model_copy(
            update={"market_step": D("0.1"), "market_min_qty": D(1), "min_notional": D(0)}
        ),
    )
    assert actual.spec is not None
    command = normalize_recovered_review(
        original.position,
        advice,
        management_filters(actual.spec),
        mark=original.position.position.mark_price,
    )
    assert command is not None
    assert command.action.value == "CLOSE"
    assert command.quantity == D("1.5")
    request = request_with(original, action=advice, final_command=command)
    assert request.action.action is ReviewV2Action.REDUCE
    assert request.action.reduce_fraction == D("0.75")
    risk_filters = management_filters(actual.spec)
    risk_source = Source(lambda packet: replace(packet, current_filters=risk_filters))
    repository = make_repository()
    answer = asyncio.run(RiskEngine(repository, risk_source).evaluate_recovered(request))
    assert answer.verdict.decision.value == "APPROVED"
    receipt = repository.lookup(EvaluationRequest(request))
    assert receipt is not None
    assert receipt.request.intent.action == advice
    assert receipt.request.intent.final_command == command
    source, guard, writer = FreshSource(actual), Guard(), Writer()
    rig = filled_rig(serial=915)
    adapter = RecoveredAccountManagement(
        clock=ManualClock(300, 400), source=source, guard=guard, writer=writer, desk=rig.desk
    )
    outcome = asyncio.run(adapter.execute(request, answer))
    assert outcome.status is RecoveredManagementStatus.HANDED_OFF
    assert len(writer.orders) == 1
    order = writer.orders[0][0]
    assert isinstance(order, OrderRequest)
    assert order.quantity == D("1.5")
    assert order.dispatch_key.purpose.value == "MANAGEMENT_CLOSE"


def test_short_recovered_position_buys_only_the_requested_reduction() -> None:
    request = make_request(action=ReviewV2Action.REDUCE, signed_quantity=D(-2))
    order = management_order(request, current(request))
    assert order.side.value == "BUY"
    assert order.quantity == D("0.5")


@pytest.mark.parametrize(
    "fault", ["version", "evidence", "unknown", "boot", "namespace", "spec-binding"]
)
def test_action_rechecks_actual_current_source_after_the_risk_decision(fault: str) -> None:
    request = make_request()
    answer = approved(request)
    actual = current(request)
    if fault == "version":
        actual = replace(actual, position=replace(request.position, state_ver=8))
    elif fault == "evidence":
        actual = replace(actual, evidence_ref="other:evidence")
    elif fault == "unknown":
        actual = replace(actual, position=None, evidence_ref=None)
    elif fault == "boot":
        actual = replace(actual, boot_id="another-boot")
    elif fault == "namespace":
        actual = replace(actual, time_namespace="another-domain")
    else:
        spec = actual.spec
        assert spec is not None
        actual = replace(actual, spec=spec.model_copy(update={"symbol": "ETHUSDT"}))
    source, guard, writer = FreshSource(actual), Guard(), Writer()
    rig = filled_rig(serial=880)
    adapter = RecoveredAccountManagement(
        clock=ManualClock(300, 400), source=source, guard=guard, writer=writer, desk=rig.desk
    )
    outcome = asyncio.run(adapter.execute(request, answer))
    assert outcome.status is RecoveredManagementStatus.HELD
    assert writer.orders == []
    assert guard.calls == 0
    assert source.waits == [10000]


def test_kernel_guard_runs_at_the_action_after_the_durable_risk_decision() -> None:
    request, rig = make_request(), filled_rig(serial=881)
    source, guard, writer = (
        FreshSource(current(request)),
        Guard(RiskCode.KILL_SWITCH_ACTIVE),
        Writer(),
    )
    adapter = RecoveredAccountManagement(
        clock=ManualClock(300, 400), source=source, guard=guard, writer=writer, desk=rig.desk
    )
    outcome = asyncio.run(adapter.execute(request, approved(request)))
    assert outcome.status is RecoveredManagementStatus.HELD
    assert outcome.code is RiskCode.KILL_SWITCH_ACTIVE
    assert guard.calls == 1
    assert writer.orders == []


@pytest.mark.parametrize(
    "action", [ReviewV2Action.CLOSE, ReviewV2Action.REDUCE, ReviewV2Action.TIGHTEN_STOP]
)
def test_non_thesis_advice_with_unknown_original_profile_has_no_source_read_or_write(
    action: ReviewV2Action,
) -> None:
    original = make_request(action=action)
    request = request_with(
        original,
        action=replace(original.action, reason=ExitCategory.PORTFOLIO_RISK),
        final_command=None,
    )
    source, guard, writer = FreshSource(current(request)), Guard(), Writer()
    rig = filled_rig(serial=914)
    adapter = RecoveredAccountManagement(
        clock=ManualClock(300, 400), source=source, guard=guard, writer=writer, desk=rig.desk
    )
    outcome = asyncio.run(adapter.execute(request, approved(request)))
    assert outcome.status is RecoveredManagementStatus.HELD
    assert source.waits == []
    assert writer.orders == []


def test_oms_receives_the_same_original_deadline_and_actual_trade_ref() -> None:
    request, rig = make_request(), filled_rig(serial=882)
    source, guard, writer = FreshSource(current(request)), Guard(), Writer()
    adapter = RecoveredAccountManagement(
        clock=ManualClock(300, 400), source=source, guard=guard, writer=writer, desk=rig.desk
    )
    outcome = asyncio.run(adapter.execute(request, approved(request)))
    assert outcome.status is RecoveredManagementStatus.HANDED_OFF
    assert outcome.report is not None
    assert outcome.report.status is SystemStatus.NOT_SENT
    assert len(writer.orders) == guard.calls == 1
    _, deadline, safety, trade_ref = writer.orders[0]
    assert deadline == 10000
    assert safety is False
    assert trade_ref == request.position.trade_ref


def test_original_full_thesis_close_needs_no_invented_entry_catalog_filters() -> None:
    request, rig = make_request(), filled_rig(serial=916)
    source, guard, writer = FreshSource(replace(current(request), spec=None)), Guard(), Writer()
    adapter = RecoveredAccountManagement(
        clock=ManualClock(300, 400), source=source, guard=guard, writer=writer, desk=rig.desk
    )
    outcome = asyncio.run(adapter.execute(request, approved(request)))
    assert outcome.status is RecoveredManagementStatus.HANDED_OFF
    assert len(writer.orders) == 1
    order = writer.orders[0][0]
    assert isinstance(order, OrderRequest)
    assert order.quantity == D(2)
    assert order.dispatch_key.purpose.value == "MANAGEMENT_CLOSE"
    assert writer.orders[0][1] == 10000
    assert writer.orders[0][2] is False


@pytest.mark.parametrize("action", [ReviewV2Action.REDUCE, ReviewV2Action.TIGHTEN_STOP])
def test_reduction_or_tighten_with_missing_actual_filters_stays_unknown(
    action: ReviewV2Action,
) -> None:
    request, rig = make_request(action=action), filled_rig(serial=917)
    source, guard, writer = FreshSource(replace(current(request), spec=None)), Guard(), Writer()
    adapter = RecoveredAccountManagement(
        clock=ManualClock(300, 400), source=source, guard=guard, writer=writer, desk=rig.desk
    )
    outcome = asyncio.run(adapter.execute(request, approved(request)))
    assert outcome.status is RecoveredManagementStatus.HELD
    assert outcome.code is RiskCode.STATE_NOT_RESTORED
    assert writer.orders == []
    assert guard.calls == 0


def test_unfinalized_historical_advice_retains_risk_unknown_without_a_source_read() -> None:
    request = make_request().model_copy(update={"final_command": None})
    source, guard, writer = FreshSource(current(request)), Guard(), Writer()
    rig = filled_rig(serial=918)
    adapter = RecoveredAccountManagement(
        clock=ManualClock(300, 400), source=source, guard=guard, writer=writer, desk=rig.desk
    )
    outcome = asyncio.run(adapter.execute(request, approved(request)))
    assert outcome.status is RecoveredManagementStatus.HELD
    assert outcome.code is RiskCode.STATE_NOT_RESTORED
    assert source.waits == []
    assert writer.orders == []


def test_mark_and_receipt_motion_alone_do_not_refuse_the_real_reduction() -> None:
    request, rig = make_request(), filled_rig(serial=883)
    value = current(request)
    moved = request.position.position.model_copy(update={"mark_price": D(101), "update_time_ms": 9})
    value = replace(value, position=replace(request.position, position=moved))
    source, guard, writer = FreshSource(value), Guard(), Writer()
    adapter = RecoveredAccountManagement(
        clock=ManualClock(300, 400), source=source, guard=guard, writer=writer, desk=rig.desk
    )
    assert (
        asyncio.run(adapter.execute(request, approved(request))).status
        is RecoveredManagementStatus.HANDED_OFF
    )
    assert len(writer.orders) == 1


def test_expiry_while_actual_source_is_awaited_never_starts_a_new_timeout() -> None:
    request, answer, rig = make_request(), approved(make_request()), filled_rig(serial=887)
    clock = ManualClock(300, 400)

    async def scenario() -> None:
        release, started = asyncio.Event(), asyncio.Event()
        source = FreshSource(current(request), after_read=release, started=started)
        guard, writer = Guard(), Writer()
        adapter = RecoveredAccountManagement(
            clock=clock, source=source, guard=guard, writer=writer, desk=rig.desk
        )
        task = asyncio.create_task(adapter.execute(request, answer))
        try:
            await asyncio.wait_for(started.wait(), FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
            clock.advance_ns(9600)
            release.set()
            outcome = await task
        finally:
            release.set()
            await task
        assert outcome.status is RecoveredManagementStatus.HELD
        assert writer.orders == []
        assert guard.calls == 0
        assert source.waits == [10000]

    asyncio.run(scenario())


async def observed_binding(rig: E12Rig, *, coexistence: bool = True) -> RecoveredProtectionBinding:
    await rig.desk.protect(rig.binding, rig.fills)
    cap = rig.clock.monotonic_ns() + KEYS.replace_max_gap_ms * NS_PER_MS
    read = await rig.venue.positions(rig.binding.trade.key, deadline_ns=cap)
    algos = await rig.venue.working_algos(rig.binding.trade.key, deadline_ns=cap)
    assert read.snapshot is not None
    assert algos.snapshot is not None
    assert len(read.snapshot) == len(algos.snapshot) == 1
    native, stop = read.snapshot[0], algos.snapshot[0]
    recovered = RecoveredAccountPosition(
        trade_ref="trd_" + "0" * 26,
        position=native,
        state_ver=7,
        retired=False,
        stop_price=stop.trigger_price,
        protection=RecoveredAccountProtection(stop, BOOT, rig.clock.monotonic_ns()),
    )
    return RecoveredProtectionBinding(
        position=recovered,
        intent_id="ti_" + "1" * 26,
        spec=rig.binding.spec,
        capabilities=rig.binding.capabilities,
        envelope=rig.binding.envelope,
        liquidation_status=read.liquidation_status,
        coexistence=coexistence,
        replacement_deadline_mono_ns=cap,
    )


def test_actual_e19_recovered_move_places_verifies_then_cancels_without_entry_binding() -> None:
    rig = filled_rig(serial=884)

    async def scenario() -> None:
        binding = await observed_binding(rig)
        old = binding.position.protection
        assert old is not None
        assert binding.position.stop_price is not None
        cap = binding.replacement_deadline_mono_ns
        assert cap is not None
        desk = ProtectionDesk(clock=rig.clock, writer=rig.engine, reads=rig.venue, keys=KEYS)
        assert desk.covers() == ()
        calls = 0

        async def recheck() -> RiskCode | None:
            nonlocal calls
            calls += 1
            return None

        outcome = await desk.move_recovered_stop(
            binding, binding.position.stop_price + D(10), deadline_ns=cap, recheck=recheck
        )
        await desk.drain_recovered_moves()
        assert outcome.applied is True, outcome
        assert outcome.reason is None
        assert calls == 2
        working = await rig.venue.working_algos(rig.binding.trade.key, deadline_ns=cap)
        assert working.snapshot is not None
        assert len(working.snapshot) == 1
        assert working.snapshot[0].trigger_price == binding.position.stop_price + D(10)
        assert working.snapshot[0].client_id != old.order.client_id
        assert rig.executed("submit_algo")[-1] == working.snapshot[0].client_id
        assert rig.executed("cancel_algo")[-1] == old.order.client_id
        assert all(not record.safety_exit for record in rig.rows(DispatchPurpose.CLEANUP))

    asyncio.run(scenario())


@pytest.mark.parametrize("fault", ["unknown-cap", "expired-cap", "no-coexistence", "guard"])
def test_recovered_stop_never_removes_real_cover_without_its_original_cap_and_guard(
    fault: str,
) -> None:
    rig = filled_rig(serial=885)

    async def scenario() -> None:
        binding = await observed_binding(rig, coexistence=fault != "no-coexistence")
        if fault == "unknown-cap":
            binding = replace(binding, replacement_deadline_mono_ns=None)
        elif fault == "expired-cap":
            binding = replace(binding, replacement_deadline_mono_ns=rig.clock.monotonic_ns())
        before = tuple(rig.executed("submit_algo"))
        desk = ProtectionDesk(clock=rig.clock, writer=rig.engine, reads=rig.venue, keys=KEYS)
        cap = rig.clock.monotonic_ns() + KEYS.replace_max_gap_ms * NS_PER_MS

        async def recheck() -> RiskCode | None:
            return RiskCode.KILL_SWITCH_ACTIVE if fault == "guard" else None

        assert binding.position.stop_price is not None
        outcome = await desk.move_recovered_stop(
            binding, binding.position.stop_price + D(10), deadline_ns=cap, recheck=recheck
        )
        await desk.drain_recovered_moves()
        assert outcome.applied is False
        assert tuple(rig.executed("submit_algo")) == before
        assert rig.executed("cancel_algo") == []

    asyncio.run(scenario())


def test_position_centric_planner_needs_no_entry_fills_and_keeps_the_original_cap() -> None:
    rig = filled_rig(serial=886)

    async def scenario() -> None:
        binding = await observed_binding(rig)
        assert binding.position.stop_price is not None
        cap = binding.replacement_deadline_mono_ns
        assert cap is not None
        context = RecoveredProtectionContext(
            recovered=binding.position,
            position=binding.position.position,
            trigger=binding.position.stop_price + D(10),
            revision=0,
            spec=binding.spec,
            dispatch_key=DispatchKey(binding.intent_id, DispatchPurpose.PROTECT_STOP, 0, 0),
            envelope=binding.envelope,
            now_mono_ns=rig.clock.monotonic_ns(),
            position_observed_mono_ns=rig.clock.monotonic_ns(),
            original_deadline_mono_ns=cap,
            liquidation_status=binding.liquidation_status,
        )
        plan = plan_protection(context, (), binding.capabilities)
        assert not isinstance(plan, Refusal)
        assert plan.deadline_mono_ns == cap
        assert plan.take_profits == ()
        assert plan.trailing is None
        assert plan.stop.close_position or plan.stop.reduce_only
        assert isinstance(plan_protection(context, rig.fills, binding.capabilities), Refusal)

    asyncio.run(scenario())


def owner_binding(intent_body: str) -> RecoveredProtectionBinding:
    """Constructor-valid DATA for Task ownership controls; no venue work is claimed."""
    request = make_request(action=ReviewV2Action.TIGHTEN_STOP)
    actual = current(request)
    assert actual.spec is not None
    return RecoveredProtectionBinding(
        position=request.position,
        intent_id="ti_" + intent_body * 26,
        spec=actual.spec,
        capabilities=actual.capabilities,
        envelope=actual.envelope,
        replacement_deadline_mono_ns=8000,
    )


# Keep the ordered race pauses and cleanup in one causal control.
def test_drain_retires_only_its_captured_job_while_a_new_job_is_admitted(  # noqa: PLR0915
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Pause after observing A, admit B, then finish A's actual drain."""
    request = make_request()
    writer = Writer()
    rig = filled_rig(serial=911)
    desk = ProtectionDesk(clock=ManualClock(300, 400), writer=writer, reads=rig.venue, keys=KEYS)
    first, second = owner_binding("1"), owner_binding("2")

    async def scenario() -> None:  # noqa: PLR0915 -- One captured-A/admitted-B race and its cleanup.
        a_started, b_started = asyncio.Event(), asyncio.Event()
        a_release, b_release = asyncio.Event(), asyncio.Event()
        captured, observed, drain_release = asyncio.Event(), asyncio.Event(), asyncio.Event()
        calls: list[str] = []
        original_gather = asyncio.gather
        gather_calls = 0

        async def physical(
            binding: RecoveredProtectionBinding,
            _trigger: Decimal,
            *,
            deadline_ns: int,
            recheck: object,
        ) -> MoveOutcome:
            del recheck
            assert deadline_ns == 10000
            calls.append(binding.intent_id)
            if binding.intent_id == first.intent_id:
                a_started.set()
                await a_release.wait()
            else:
                b_started.set()
                await b_release.wait()
            return MoveOutcome(applied=False, reason="CONTROLLED_PHYSICAL_JOB")

        async def held_gather(
            *awaitables: Awaitable[object], return_exceptions: bool = False
        ) -> list[object]:
            nonlocal gather_calls
            gather_calls += 1
            first_drain = gather_calls == 1
            if first_drain:
                captured.set()
            results: list[object] = await original_gather(
                *awaitables, return_exceptions=return_exceptions
            )
            if first_drain:
                observed.set()
                await drain_release.wait()
            return results

        async def recheck() -> RiskCode | None:
            return None

        owned: list[asyncio.Task[MoveOutcome] | asyncio.Task[None]] = []
        try:
            with monkeypatch.context() as patch:
                patch.setattr(desk, "_move_recovered_stop", physical)
                patch.setattr(asyncio, "gather", held_gather)
                a = asyncio.create_task(
                    desk.move_recovered_stop(first, D(95), deadline_ns=10000, recheck=recheck)
                )
                owned.append(a)
                await asyncio.wait_for(a_started.wait(), FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
                drain = asyncio.create_task(desk.drain_recovered_moves())
                owned.append(drain)
                await asyncio.wait_for(captured.wait(), FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
                a_release.set()
                await a
                await asyncio.wait_for(observed.wait(), FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
                b = asyncio.create_task(
                    desk.move_recovered_stop(second, D(95), deadline_ns=10000, recheck=recheck)
                )
                owned.append(b)
                await asyncio.wait_for(b_started.wait(), FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
                drain_release.set()
                await drain
                duplicate = asyncio.create_task(
                    desk.move_recovered_stop(second, D(95), deadline_ns=10000, recheck=recheck)
                )
                owned.append(duplicate)
                barrier: asyncio.Future[None] = asyncio.get_running_loop().create_future()
                asyncio.get_running_loop().call_soon(barrier.set_result, None)
                await barrier
                assert calls == [first.intent_id, second.intent_id]
                assert writer.orders == []
                b_release.set()
                await original_gather(b, duplicate)
                await desk.drain_recovered_moves()
            assert request.position.trade_ref == first.position.trade_ref

        finally:
            a_release.set()
            b_release.set()
            drain_release.set()
            await original_gather(*owned, return_exceptions=True)
            await desk.drain_recovered_moves()

    asyncio.run(scenario())


@pytest.mark.parametrize("drainer_count", [1, 2])
def test_canceled_observer_retains_late_error_until_drains_observe_and_retire_it(
    monkeypatch: pytest.MonkeyPatch, drainer_count: int
) -> None:
    rig = filled_rig(serial=912)
    desk = ProtectionDesk(clock=ManualClock(300, 400), writer=Writer(), reads=rig.venue, keys=KEYS)
    first, second = owner_binding("1"), owner_binding("2")

    async def scenario() -> None:
        started, release = asyncio.Event(), asyncio.Event()
        failure = RuntimeError("late physical protection failure")

        async def physical(
            binding: RecoveredProtectionBinding,
            _trigger: Decimal,
            *,
            deadline_ns: int,
            recheck: object,
        ) -> MoveOutcome:
            del deadline_ns, recheck
            if binding.intent_id == first.intent_id:
                started.set()
                await release.wait()
                raise failure
            return MoveOutcome(applied=False, reason="NEXT_PHYSICAL_JOB")

        async def recheck() -> RiskCode | None:
            return None

        monkeypatch.setattr(desk, "_move_recovered_stop", physical)
        observer = asyncio.create_task(
            desk.move_recovered_stop(first, D(95), deadline_ns=10000, recheck=recheck)
        )
        drains: list[asyncio.Task[None]] = []
        try:
            await asyncio.wait_for(started.wait(), FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
            observer.cancel()
            with pytest.raises(asyncio.CancelledError):
                await observer
            drains = [
                asyncio.create_task(desk.drain_recovered_moves()) for _ in range(drainer_count)
            ]
            release.set()
            outcomes = await asyncio.gather(*drains, return_exceptions=True)
            for outcome in outcomes:
                assert isinstance(outcome, BaseExceptionGroup)
                assert outcome.exceptions == (failure,)
            # Observing the late failure retires only that completed physical job.
            # A new command remains usable without hiding the original exception.
            next_result = await desk.move_recovered_stop(
                second, D(95), deadline_ns=10000, recheck=recheck
            )
            assert next_result.reason == "NEXT_PHYSICAL_JOB"
            await desk.drain_recovered_moves()

        finally:
            release.set()
            await asyncio.gather(observer, *drains, return_exceptions=True)
            await desk.drain_recovered_moves()

    asyncio.run(scenario())


@pytest.mark.parametrize("physical_error", [False, True])
def test_canceled_recovered_move_collects_original_after_deadline(
    monkeypatch: pytest.MonkeyPatch, physical_error: bool
) -> None:
    rig = filled_rig(serial=913)
    clock = ManualClock(300, 400)
    desk = ProtectionDesk(clock=clock, writer=Writer(), reads=rig.venue, keys=KEYS)
    binding = owner_binding("1")

    async def scenario() -> None:
        entered, release = asyncio.Event(), asyncio.Event()
        calls: list[str] = []
        failure = RuntimeError("original physical move failed")
        result = MoveOutcome(applied=False, reason="ORIGINAL_COMPLETED")

        async def physical(
            original: RecoveredProtectionBinding,
            _trigger: Decimal,
            *,
            deadline_ns: int,
            recheck: object,
        ) -> MoveOutcome:
            del deadline_ns, recheck
            calls.append(original.intent_id)
            entered.set()
            await release.wait()
            if physical_error:
                raise failure
            return result

        async def recheck() -> RiskCode | None:
            return None

        monkeypatch.setattr(desk, "_move_recovered_stop", physical)
        observer = asyncio.create_task(
            desk.move_recovered_stop(binding, D(95), deadline_ns=10000, recheck=recheck)
        )
        try:
            await asyncio.wait_for(entered.wait(), FUNCTIONAL_JOURNAL_WAIT_MS / 1000)
            observer.cancel()
            with pytest.raises(asyncio.CancelledError):
                await observer
            physical_task = desk._recovered_moves[binding.position.trade_ref][1]
            release.set()
            await asyncio.wait((physical_task,))
            clock.advance_ns(10000 - clock.monotonic_ns())
            if physical_error:
                with pytest.raises(RuntimeError) as caught:
                    await desk.move_recovered_stop(
                        binding, D(95), deadline_ns=10000, recheck=recheck
                    )
                assert caught.value is failure
            else:
                assert (
                    await desk.move_recovered_stop(
                        binding, D(95), deadline_ns=10000, recheck=recheck
                    )
                    is result
                )
            assert calls == [binding.intent_id]
        finally:
            release.set()
            await asyncio.gather(observer, return_exceptions=True)
            if physical_error:
                with pytest.raises(BaseExceptionGroup):
                    await desk.drain_recovered_moves()
            else:
                await desk.drain_recovered_moves()

    asyncio.run(scenario())
