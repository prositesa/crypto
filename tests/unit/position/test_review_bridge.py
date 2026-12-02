"""OP17 L0 review bridge: ReviewDue -> ReviewV1 bytes -> reply_of -> ReviewApplySink ->
PositionManager.handle(REVIEW), with the mutants that turn each control RED (lesson 81).

Every control is a plain function that runs the real subject on a concrete input and asserts
the actual result; its mutant test runs the SAME body against one in-test mutant of the bridge
and expects an AssertionError. The producer, store, clock and ports are in-process test
doubles; all values are SYNTHETIC. Nothing here is a real brain reply, a provider call, a native
run or phase acceptance.
"""

import asyncio
import json
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from decimal import Decimal

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.position.support import FILL_NS, HOUR_NS, make_facts
from tests.unit.position.test_manager_runtime import _Execution, _runtime, _trade
from tests.unit.position.test_review_due import INTERVAL_NS, OTHER_TRADE, TIMEOUT_NS, _Clock, _Store
from tests.unit.risk.support import TRADE_ID
from trader.plans import review_bridge as rb
from trader.plans.review import (
    EVENT_DEDUPE_NS,
    PreparedReview,
    ReviewBatch,
    ReviewDelivery,
    ReviewDue,
    ReviewedPosition,
    ReviewPosition,
    ReviewPurpose,
    ReviewReply,
    ReviewWake,
)
from trader.plans.review_bridge import ReviewApplySink, ReviewIntake, reply_of, review_index_of
from trader.positions.manager import (
    EventKind,
    ExecutionAvailability,
    ManagementEvent,
    ManagementRecord,
    PositionManager,
)
from trader_domain.canonical_json import content_id
from trader_domain.exchange_models import PositionDirection
from trader_domain.manage_eval import start_state
from trader_domain.manage_review import (
    PackedPosition,
    ReviewAnswer,
    ReviewPackIndex,
    ReviewRefusal,
    ReviewV1,
    ValidatedReview,
    validate_review,
)
from trader_domain.manage_vocab import (
    ExitCategory,
    ManageAction,
    ReviewDirective,
    ReviewOutcome,
)
from trader_domain.risk_intent import IntentAction, RiskBook
from trader_domain.risk_money import FundingModel

D = Decimal
Mutant = Callable[[pytest.MonkeyPatch], None]
Reply = Callable[[ReviewBatch, PreparedReview], bytes]

UNIT_BATCH = "rvb_unit"
UNIT_PACK = "pck:unit"
UNIT_DEADLINE = FILL_NS + HOUR_NS + TIMEOUT_NS


# ---------------------------------------------------------------------------------------------
# Doubles and builders
# ---------------------------------------------------------------------------------------------


def _row(
    action: str = "HOLD",
    *,
    fraction: str = "0",
    stop: str = "NONE",
    callback: str = "NONE",
    reason: str = "THESIS_INVALIDATED",
    trade_ref: str = TRADE_ID,
) -> dict[str, object]:
    return {
        "trade_ref": trade_ref,
        "action": action,
        "reduce_fraction": fraction,
        "stop_price": stop,
        "trail_callback_pct": callback,
        "reason": reason,
        "data_used": ["mkt_01"],
    }


def _review_bytes(pack_ref: str, *rows: dict[str, object], schema: str = "review.v1") -> bytes:
    document = {"schema": schema, "pack_ref": pack_ref, "positions": list(rows)}
    return json.dumps(document).encode("utf-8")


def _answering(*rows: dict[str, object]) -> Reply:
    """A provider that answers the pack it was asked about."""

    def reply(_batch: ReviewBatch, prepared: PreparedReview) -> bytes:
        return _review_bytes(prepared.pack_ref, *rows)

    return reply


class _Producer:
    """Builds the identities, the actual pack index and canned ReviewV1 bytes per call."""

    def __init__(self, reply: Reply) -> None:
        self.reply = reply
        self.prepared: list[PreparedReview] = []
        self.replies: list[ReviewReply | None] = []

    def prepare(self, batch: ReviewBatch) -> PreparedReview:
        prepared = PreparedReview(
            batch_ref=batch.batch_ref,
            request_ref="req:" + batch.batch_ref,
            pack_ref="pck:" + batch.batch_ref,
            pack_sha256="c" * 64,
            deadline_ns=batch.deadline_ns,
        )
        self.prepared.append(prepared)
        return prepared

    async def call(self, batch: ReviewBatch, prepared: PreparedReview) -> ReviewReply | None:
        index = review_index_of(batch, prepared.pack_ref)
        reply = reply_of(prepared, index, self.reply(batch, prepared))
        self.replies.append(reply)
        return reply


class _ManagerPort:
    """Test-only apply port over the real OP16 PositionManager.handle(REVIEW)."""

    def __init__(self, manager: PositionManager, *, clock: _Clock, mark: str) -> None:
        self.manager = manager
        self.clock = clock
        self.mark = mark
        self.sequence = 0
        self.calls: list[tuple[str, RiskBook, ReviewedPosition]] = []
        self.records: dict[str, ManagementRecord] = {}

    async def current_state_ver(
        self, book: RiskBook, trade_ref: str, *, deadline_ns: int
    ) -> int | None:
        if self.clock.now >= deadline_ns:
            raise TimeoutError("review state read deadline reached")
        record = self.manager.snapshot(trade_ref)
        if book is not RiskBook.PAPER or record.closed:
            return None
        return record.state.state_ver

    async def applied(self, delivery_ref: str, *, deadline_ns: int) -> bool:
        if self.clock.now >= deadline_ns:
            raise TimeoutError("review delivery read deadline reached")
        return delivery_ref in self.records

    async def apply(
        self,
        delivery_ref: str,
        book: RiskBook,
        answer: ReviewedPosition,
        *,
        deadline_ns: int,
    ) -> ReviewIntake:
        if delivery_ref in self.records:
            return ReviewIntake.DUPLICATE
        if self.clock.now >= deadline_ns:
            return ReviewIntake.LATE
        record = self.manager.snapshot(answer.trade_ref)
        if (
            book is not RiskBook.PAPER
            or record.closed
            or record.state.state_ver != answer.state_ver
        ):
            return ReviewIntake.STALE_VERSION
        self.calls.append((delivery_ref, book, answer))
        self.sequence += 1
        event = ManagementEvent(
            trade_ref=answer.trade_ref,
            sequence=self.sequence,
            event_ref=delivery_ref,
            kind=EventKind.REVIEW,
            expected_state_ver=answer.state_ver,
            facts=make_facts(mark=D(self.mark)),
            availability=ExecutionAvailability.ACTIVE,
            review=answer.directive,
        )
        self.records[delivery_ref] = await self.manager.handle(event)
        return ReviewIntake.APPLIED


@dataclass
class _Run:
    queue: ReviewDue
    clock: _Clock
    store: _Store
    producer: _Producer
    port: _ManagerPort
    sink: ReviewApplySink
    manager: PositionManager
    execution: _Execution
    batches: list[ReviewBatch | None] = field(default_factory=list)

    def deliveries(self) -> list[ReviewDelivery]:
        """Every delivery ReviewDue journalled, in order, without repeats."""
        seen: dict[str, ReviewDelivery] = {}
        for state in self.store.history:
            for delivery in state.deliveries:
                seen.setdefault(delivery.delivery_ref, delivery)
        return list(seen.values())

    def alert_reasons(self) -> list[str]:
        return [a.reason for a in self.queue.snapshot().alerts]


async def _path(reply: Reply, *, mark: str = "100", cycles: int = 1) -> _Run:
    """Open the trade, observe it in the queue, run ``cycles`` reviews through the bridge."""
    manager, _, _, execution, _ = _runtime()
    record = await manager.open(_trade())
    clock, store = _Clock(), _Store()
    queue = ReviewDue(
        clock=clock, store=store, interval_ns=INTERVAL_NS, max_per_day=24, timeout_ns=TIMEOUT_NS
    )
    port = _ManagerPort(manager, clock=clock, mark=mark)
    run = _Run(
        queue=queue,
        clock=clock,
        store=store,
        producer=_Producer(reply),
        port=port,
        sink=ReviewApplySink(clock=clock, port=port),
        manager=manager,
        execution=execution,
    )
    position = ReviewPosition(
        book=RiskBook.PAPER,
        trade_ref=TRADE_ID,
        key=record.trade.entry.instrument_key,
        profile=record.trade.profile,
        funding_model=FundingModel.DISCRETE,
        state=record.state,
        fast_entry=True,
        closed=False,
    )
    await queue.observe(position, sequence=0)
    for cycle in range(cycles):
        if cycle:
            clock.now += EVENT_DEDUPE_NS
            await queue.notice(RiskBook.PAPER, TRADE_ID, ReviewWake.REGIME_FLIP, sequence=cycle)
        run.batches.append(await queue.run_once(run.producer, run.sink))
    return run


class _FakePort:
    """Sink-only port: a settable current version and a durable-looking applied set."""

    def __init__(self, version: int | None, *, clock: _Clock | None = None) -> None:
        self.version = version
        self.clock = _Clock() if clock is None else clock
        self.calls: list[str] = []
        self.refs: set[str] = set()

    async def current_state_ver(
        self, book: RiskBook, trade_ref: str, *, deadline_ns: int
    ) -> int | None:
        assert book is RiskBook.PAPER
        assert trade_ref == TRADE_ID
        if self.clock.now >= deadline_ns:
            raise TimeoutError("review state read deadline reached")
        return self.version

    async def applied(self, delivery_ref: str, *, deadline_ns: int) -> bool:
        if self.clock.now >= deadline_ns:
            raise TimeoutError("review delivery read deadline reached")
        return delivery_ref in self.refs

    async def apply(
        self,
        delivery_ref: str,
        book: RiskBook,
        answer: ReviewedPosition,
        *,
        deadline_ns: int,
    ) -> ReviewIntake:
        assert book is RiskBook.PAPER
        assert answer.trade_ref == TRADE_ID
        if delivery_ref in self.refs:
            return ReviewIntake.DUPLICATE
        if self.version != answer.state_ver:
            return ReviewIntake.STALE_VERSION
        if self.clock.now >= deadline_ns:
            return ReviewIntake.LATE
        self.calls.append(delivery_ref)
        self.refs.add(delivery_ref)
        return ReviewIntake.APPLIED


class _WaitingPort(_FakePort):
    """One external apply paused before its atomic fixture admission."""

    def __init__(self) -> None:
        super().__init__(0)
        self.entered = asyncio.Event()
        self.release = asyncio.Event()

    async def apply(
        self,
        delivery_ref: str,
        book: RiskBook,
        answer: ReviewedPosition,
        *,
        deadline_ns: int,
    ) -> ReviewIntake:
        self.entered.set()
        await self.release.wait()
        return await super().apply(delivery_ref, book, answer, deadline_ns=deadline_ns)


def _unit_prepared(pack_ref: str = UNIT_PACK, batch_ref: str = UNIT_BATCH) -> PreparedReview:
    return PreparedReview(
        batch_ref=batch_ref,
        request_ref="req:" + batch_ref,
        pack_ref=pack_ref,
        pack_sha256="c" * 64,
        deadline_ns=UNIT_DEADLINE,
    )


def _unit_delivery(*, state_ver: int = 0, ref_batch: str = UNIT_BATCH) -> ReviewDelivery:
    answer = ReviewedPosition(
        trade_ref=TRADE_ID,
        state_ver=state_ver,
        directive=ReviewDirective(
            action=None,
            category=ExitCategory.THESIS_INVALIDATED,
            state_ver=state_ver,
            stop=None,
            reduce_fraction=None,
        ),
    )
    ref = content_id("rvd_", {"batch": ref_batch, "trade": TRADE_ID, "state_ver": state_ver})
    return ReviewDelivery(
        delivery_ref=ref, book=RiskBook.PAPER, prepared=_unit_prepared(), answer=answer
    )


def _unit_index(pack_ref: str = UNIT_PACK) -> ReviewPackIndex:
    return ReviewPackIndex(pack_ref, {TRADE_ID: PackedPosition(0, PositionDirection.LONG, D(98))})


async def _intake(sink: ReviewApplySink, delivery: ReviewDelivery) -> ReviewIntake:
    return await sink.intake(delivery)


# ---------------------------------------------------------------------------------------------
# Controls (each returns normally on the original bridge)
# ---------------------------------------------------------------------------------------------


def check_index_reads_the_captured_state() -> None:
    """review_index_of packs state_ver, side and the stop IN FORCE, not the entry stop."""
    trade = _trade()
    state = replace(start_state(trade.profile, fill_ns=FILL_NS), stop=D("99.00"), state_ver=4)
    position = ReviewPosition(
        book=RiskBook.PAPER,
        trade_ref=TRADE_ID,
        key=trade.entry.instrument_key,
        profile=trade.profile,
        funding_model=FundingModel.DISCRETE,
        state=state,
        fast_entry=False,
        closed=False,
    )
    batch = ReviewBatch(
        batch_ref=UNIT_BATCH,
        book=RiskBook.PAPER,
        positions=(position,),
        wake_reasons=((ReviewWake.PERIODIC,),),
        purpose=ReviewPurpose.MANAGE,
        created_ns=FILL_NS,
        deadline_ns=UNIT_DEADLINE,
    )
    index = review_index_of(batch, UNIT_PACK)
    assert index.pack_ref == UNIT_PACK
    assert dict(index.positions) == {
        TRADE_ID: PackedPosition(4, PositionDirection.LONG, D("99.00"))
    }


def check_widening_reply_never_moves_the_stop() -> None:
    """M10-41 through the whole path: a looser TIGHTEN_STOP is no answer, nothing is applied."""

    async def scenario() -> None:
        run = await _path(_answering(_row("TIGHTEN_STOP", stop="97.00")), mark="102.5")
        assert run.producer.replies == [None]
        assert run.port.calls == []
        assert run.execution.calls == []
        snapshot = run.manager.snapshot(TRADE_ID)
        assert snapshot.state.stop == D(98)
        assert snapshot.decision is None
        assert run.alert_reasons() == ["NO_REVIEW_REPLY"]

    asyncio.run(scenario())


def check_old_pack_reply_is_ignored() -> None:
    """M10-42: the second review gets a reply naming the FIRST pack; it is never applied."""
    packs: list[str] = []

    def reply(_batch: ReviewBatch, prepared: PreparedReview) -> bytes:
        packs.append(prepared.pack_ref)
        if len(packs) == 1:
            return _review_bytes(prepared.pack_ref, _row())
        return _review_bytes(packs[0], _row("CLOSE"))

    async def scenario() -> None:
        run = await _path(reply, cycles=2)
        assert len(packs) == 2
        assert packs[0] != packs[1]
        assert run.producer.replies[0] is not None
        assert run.producer.replies[1] is None
        assert [call[2].directive.action for call in run.port.calls] == [None]
        assert all(c.intent.action is not IntentAction.CLOSE for c in run.execution.calls)
        assert run.alert_reasons() == ["NO_REVIEW_REPLY"]

    asyncio.run(scenario())


def check_index_of_another_pack_raises() -> None:
    """prepared.pack_ref must equal index.pack_ref, even when the reply matches the index."""
    data = _review_bytes("pck:old", _row("CLOSE"))
    accepted = reply_of(_unit_prepared("pck:old"), _unit_index("pck:old"), data)
    assert accepted is not None
    refused: ValueError | None = None
    reply: ReviewReply | None = None
    try:
        reply = reply_of(_unit_prepared(UNIT_PACK), _unit_index("pck:old"), data)
    except ValueError as error:
        refused = error
    assert refused is not None, f"a reply bound through another pack's index: {reply}"
    assert "pack index" in str(refused)


def check_hold_keeps_code_exits_running() -> None:
    """HOLD reaches the merge as no action: the code's own break-even move still goes out."""

    async def scenario() -> None:
        run = await _path(_answering(_row()), mark="102.5")
        assert [call[2].directive.action for call in run.port.calls] == [None]
        record = next(iter(run.port.records.values()))
        assert record.decision is not None
        assert record.decision.review is ReviewOutcome.APPLIED
        assert [c.intent.action for c in run.execution.calls] == [IntentAction.MOVE_PROTECTION]
        assert run.execution.calls[0].step.stop == D("100.27")
        assert run.alert_reasons() == []

    asyncio.run(scenario())


def check_close_thesis_invalidated_goes_through_merge() -> None:
    """A CLOSE with THESIS_INVALIDATED is applied by manage_merge and dispatched as CLOSE."""

    async def scenario() -> None:
        run = await _path(_answering(_row("CLOSE")))
        deliveries = run.deliveries()
        assert len(deliveries) == 1
        assert [call[0] for call in run.port.calls] == [deliveries[0].delivery_ref]
        record = run.port.records[deliveries[0].delivery_ref]
        assert record.decision is not None
        assert record.decision.review is ReviewOutcome.APPLIED
        assert [c.intent.action for c in run.execution.calls] == [IntentAction.CLOSE]
        assert run.execution.calls[0].step.category is ExitCategory.THESIS_INVALIDATED

    asyncio.run(scenario())


def check_redelivery_is_a_no_op() -> None:
    """The journalled delivery delivered again (after a lost acknowledgement) has no effect."""

    async def scenario() -> None:
        run = await _path(_answering(_row("CLOSE")))
        delivery = run.deliveries()[0]
        assert await _intake(run.sink, delivery) is ReviewIntake.DUPLICATE
        await run.sink.deliver(delivery)
        assert len(run.port.calls) == 1
        assert len(run.execution.calls) == 1

    asyncio.run(scenario())


def check_sink_rechecks_the_version() -> None:
    """A delivery for version 0 is not applied once the position is at 1 or closed."""

    async def scenario() -> None:
        clock = _Clock()
        for version, expected in [
            (1, ReviewIntake.STALE_VERSION),
            (None, ReviewIntake.STALE_VERSION),
            (0, ReviewIntake.APPLIED),
        ]:
            port = _FakePort(version)
            sink = ReviewApplySink(clock=clock, port=port)
            assert await _intake(sink, _unit_delivery()) is expected
            assert len(port.calls) == (expected is ReviewIntake.APPLIED)

    asyncio.run(scenario())


def check_sink_rechecks_the_deadline() -> None:
    """At the prepared deadline the delivery is LATE; one nanosecond before it applies."""

    async def scenario() -> None:
        for now, expected in [
            (UNIT_DEADLINE, ReviewIntake.LATE),
            (UNIT_DEADLINE - 1, ReviewIntake.APPLIED),
        ]:
            clock = _Clock()
            clock.now = now
            port = _FakePort(0)
            sink = ReviewApplySink(clock=clock, port=port)
            assert await _intake(sink, _unit_delivery()) is expected
            assert len(port.calls) == (expected is ReviewIntake.APPLIED)

    asyncio.run(scenario())


def check_sink_refuses_an_unbound_delivery_ref() -> None:
    """A delivery_ref of another batch does not bind this delivery."""

    async def scenario() -> None:
        port = _FakePort(0)
        sink = ReviewApplySink(clock=_Clock(), port=port)
        assert await _intake(sink, _unit_delivery(ref_batch="rvb_other")) is (
            ReviewIntake.UNBOUND_REF
        )
        assert port.calls == []

    asyncio.run(scenario())


REFUSED_REPLIES: dict[str, bytes] = {
    "widening": _review_bytes(UNIT_PACK, _row("TIGHTEN_STOP", stop="98.00")),
    "stale_pack": _review_bytes("pck:older", _row()),
    "unknown_trade": _review_bytes(UNIT_PACK, _row(trade_ref="trd_01JZ0000000000000000000000")),
    "code_only": _review_bytes(UNIT_PACK, _row("SET_TRAIL", callback="1")),
    "schema": _review_bytes(UNIT_PACK, _row(), schema="review.v2"),
    "add": _review_bytes(UNIT_PACK, _row("ADD")),
    "not_json": b"{not json",
}


def check_refused_reply_is_no_answer(name: str) -> None:
    """Every refusal of the parser or the validator is ``None`` (HOLD), never a reply."""
    assert reply_of(_unit_prepared(), _unit_index(), REFUSED_REPLIES[name]) is None
    accepted = reply_of(_unit_prepared(), _unit_index(), _review_bytes(UNIT_PACK, _row()))
    assert accepted is not None
    assert [a.trade_ref for a in accepted.answers] == [TRADE_ID]


# ---------------------------------------------------------------------------------------------
# Mutants of the bridge
# ---------------------------------------------------------------------------------------------


def _unchecked(reply: ReviewV1, index: ReviewPackIndex) -> ValidatedReview | ReviewRefusal:
    """A validator that maps every position without the pack, trade, widening checks."""
    answers = tuple(
        ReviewAnswer(
            p.trade_ref,
            ReviewDirective(
                action=None if p.action.value == "HOLD" else ManageAction(p.action.value),
                category=p.reason,
                state_ver=index.positions[p.trade_ref].state_ver,
                stop=p.stop_price,
                reduce_fraction=p.reduce_fraction,
            ),
        )
        for p in reply.positions
    )
    return ValidatedReview(pack_ref=reply.pack_ref, answers=answers)


def _pack_blind(reply: ReviewV1, index: ReviewPackIndex) -> ValidatedReview | ReviewRefusal:
    return validate_review(reply, ReviewPackIndex(reply.pack_ref, index.positions))


def _hold_as_close(answer: ReviewAnswer) -> ReviewedPosition:
    directive = answer.directive
    if directive.action is None:
        directive = replace(directive, action=ManageAction.CLOSE)
    return ReviewedPosition(
        trade_ref=answer.trade_ref, state_ver=directive.state_ver, directive=directive
    )


def _action_dropped(answer: ReviewAnswer) -> ReviewedPosition:
    directive = replace(answer.directive, action=None, stop=None, reduce_fraction=None)
    return ReviewedPosition(
        trade_ref=answer.trade_ref, state_ver=directive.state_ver, directive=directive
    )


def _refusal_as_empty(monkeypatch: pytest.MonkeyPatch) -> None:
    """A bridge that reads any refusal as an empty (answer-less) reply instead of None."""
    parsed, validated = rb._parsed, rb._validated

    def parse(data: bytes) -> ReviewV1 | ReviewRefusal:
        result = parsed(data)
        return ReviewV1(UNIT_PACK, ()) if isinstance(result, ReviewRefusal) else result

    def validate(reply: ReviewV1, index: ReviewPackIndex) -> ValidatedReview | ReviewRefusal:
        result = validated(reply, index)
        if isinstance(result, ReviewRefusal):
            return ValidatedReview(pack_ref=index.pack_ref, answers=())
        return result

    monkeypatch.setattr(rb, "_parsed", parse)
    monkeypatch.setattr(rb, "_validated", validate)


def _set(name: str, value: object) -> Mutant:
    def apply(monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(rb, name, value)

    return apply


def _entry_stop(monkeypatch: pytest.MonkeyPatch) -> None:
    def packed(position: ReviewPosition) -> PackedPosition:
        return PackedPosition(
            position.state.state_ver, position.profile.side, position.profile.stop
        )

    monkeypatch.setattr(rb, "_packed", packed)


CONTROLS: dict[str, tuple[Callable[[], None], Mutant]] = {
    "index_state": (check_index_reads_the_captured_state, _entry_stop),
    "widening": (check_widening_reply_never_moves_the_stop, _set("_validated", _unchecked)),
    "old_pack": (check_old_pack_reply_is_ignored, _set("_validated", _pack_blind)),
    "pack_equality": (
        check_index_of_another_pack_raises,
        _set("_same_pack", lambda _prepared, _index: True),
    ),
    "hold": (check_hold_keeps_code_exits_running, _set("_reviewed", _hold_as_close)),
    "close": (
        check_close_thesis_invalidated_goes_through_merge,
        _set("_reviewed", _action_dropped),
    ),
    "delivery_ref": (
        check_sink_refuses_an_unbound_delivery_ref,
        _set("_delivery_ref_of", lambda delivery: delivery.delivery_ref),
    ),
}


# ---------------------------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------------------------


@pytest.mark.parametrize("name", sorted(CONTROLS))
def test_control_holds(name: str) -> None:
    CONTROLS[name][0]()


def test_redelivery_is_a_no_op() -> None:
    check_redelivery_is_a_no_op()


def test_sink_and_owner_recheck_the_current_version() -> None:
    check_sink_rechecks_the_version()


def test_sink_and_owner_recheck_the_prepared_deadline() -> None:
    check_sink_rechecks_the_deadline()


@pytest.mark.parametrize("name", sorted(CONTROLS))
def test_mutant_turns_its_control_red(name: str, monkeypatch: pytest.MonkeyPatch) -> None:
    control, mutant = CONTROLS[name]
    mutant(monkeypatch)
    with pytest.raises(AssertionError):
        control()


@pytest.mark.parametrize("name", sorted(REFUSED_REPLIES))
def test_refused_reply_is_no_answer(name: str) -> None:
    check_refused_reply_is_no_answer(name)


@pytest.mark.parametrize("name", sorted(REFUSED_REPLIES))
def test_refusal_read_as_empty_reply_turns_the_refusal_control_red(
    name: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    _refusal_as_empty(monkeypatch)
    with pytest.raises(AssertionError):
        check_refused_reply_is_no_answer(name)


def test_reply_maps_each_answer_to_its_captured_version() -> None:
    index = ReviewPackIndex(UNIT_PACK, {TRADE_ID: PackedPosition(7, PositionDirection.LONG, D(98))})
    reply = reply_of(
        _unit_prepared(), index, _review_bytes(UNIT_PACK, _row("REDUCE", fraction="0.5"))
    )
    assert reply is not None
    assert reply.prepared == _unit_prepared()
    (answer,) = reply.answers
    assert answer.trade_ref == TRADE_ID
    assert answer.state_ver == 7
    assert answer.directive.state_ver == 7
    assert answer.directive.action is ManageAction.REDUCE
    assert answer.directive.reduce_fraction == D("0.5")


def test_non_native_inputs_are_type_errors() -> None:
    with pytest.raises(TypeError, match="must be bytes"):
        reply_of(_unit_prepared(), _unit_index(), bytearray(b"{}"))  # type: ignore[arg-type]
    with pytest.raises(TypeError, match="native ReviewBatch"):
        review_index_of(object(), UNIT_PACK)  # type: ignore[arg-type]

    async def scenario() -> None:
        sink = ReviewApplySink(clock=_Clock(), port=_FakePort(0))
        with pytest.raises(TypeError, match="native ReviewDelivery"):
            await sink.deliver(object())  # type: ignore[arg-type]

    asyncio.run(scenario())


def test_queue_journals_the_delivery_reference_the_sink_recomputes() -> None:
    """ReviewDue's own delivery_ref is what the sink binds (no UNBOUND_REF on the real path)."""

    async def scenario() -> None:
        run = await _path(_answering(_row()))
        (delivery,) = run.deliveries()
        assert rb._delivery_ref_of(delivery) == delivery.delivery_ref
        assert list(run.port.records) == [delivery.delivery_ref]

    asyncio.run(scenario())


def test_waiting_for_one_apply_does_not_block_an_unrelated_trade() -> None:
    """A paused external apply leaves another trade free to reach its own apply port."""

    async def scenario() -> None:
        entered: asyncio.Queue[str] = asyncio.Queue()
        release = asyncio.Event()

        class Port(_FakePort):
            async def current_state_ver(
                self, book: RiskBook, trade_ref: str, *, deadline_ns: int
            ) -> int | None:
                assert book is RiskBook.PAPER
                assert trade_ref in {TRADE_ID, OTHER_TRADE}
                if self.clock.now >= deadline_ns:
                    raise TimeoutError("review state read deadline reached")
                return self.version

            async def apply(
                self,
                delivery_ref: str,
                book: RiskBook,
                answer: ReviewedPosition,
                *,
                deadline_ns: int,
            ) -> ReviewIntake:
                assert book is RiskBook.PAPER
                assert deadline_ns == UNIT_DEADLINE
                if answer.trade_ref == TRADE_ID:
                    entered.put_nowait("first_apply_waiting")
                    await release.wait()
                else:
                    assert answer.trade_ref == OTHER_TRADE
                    entered.put_nowait("unrelated_apply")
                self.calls.append(delivery_ref)
                self.refs.add(delivery_ref)
                return ReviewIntake.APPLIED

        port = Port(0)
        sink = ReviewApplySink(clock=_Clock(), port=port)
        first = _unit_delivery()
        other = replace(
            first,
            answer=replace(first.answer, trade_ref=OTHER_TRADE),
            delivery_ref=content_id(
                "rvd_", {"batch": UNIT_BATCH, "trade": OTHER_TRADE, "state_ver": 0}
            ),
        )
        async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
            async with asyncio.TaskGroup() as tasks:
                first_task = tasks.create_task(sink.intake(first))
                try:
                    assert await entered.get() == "first_apply_waiting"
                    other_task = tasks.create_task(sink.intake(other))
                    assert await entered.get() == "unrelated_apply"
                    assert await other_task is ReviewIntake.APPLIED
                    assert other.delivery_ref in port.refs
                    assert not first_task.done()
                finally:
                    release.set()
            assert first_task.result() is ReviewIntake.APPLIED

    asyncio.run(scenario())


@pytest.mark.parametrize("at_deadline", [False, True])
def test_apply_admission_receives_and_enforces_the_original_prepared_deadline(
    at_deadline: bool,
) -> None:
    """The owner receives the immutable deadline and checks it after its own external wait."""

    async def scenario() -> None:
        entered = asyncio.Event()
        release = asyncio.Event()
        clock = _Clock()
        received: list[int] = []

        class Port(_FakePort):
            async def apply(
                self,
                delivery_ref: str,
                book: RiskBook,
                answer: ReviewedPosition,
                *,
                deadline_ns: int,
            ) -> ReviewIntake:
                received.append(deadline_ns)
                entered.set()
                await release.wait()
                if clock.now >= deadline_ns:
                    return ReviewIntake.LATE
                return await super().apply(delivery_ref, book, answer, deadline_ns=deadline_ns)

        port = Port(0, clock=clock)
        sink = ReviewApplySink(clock=clock, port=port)
        delivery = _unit_delivery()
        original_deadline = delivery.prepared.deadline_ns
        assert original_deadline is not None
        async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
            async with asyncio.TaskGroup() as tasks:
                apply_task = tasks.create_task(sink.intake(delivery))
                try:
                    await entered.wait()
                    clock.now = original_deadline if at_deadline else original_deadline - 1
                finally:
                    release.set()
            expected = ReviewIntake.LATE if at_deadline else ReviewIntake.APPLIED
            assert apply_task.result() is expected
        assert port.calls == ([] if at_deadline else [delivery.delivery_ref])
        assert received == [original_deadline]

    asyncio.run(scenario())


def test_concurrent_redelivery_joins_one_owned_apply() -> None:
    async def scenario() -> None:
        port = _WaitingPort()
        sink = ReviewApplySink(clock=_Clock(), port=port)
        delivery = _unit_delivery()
        joined = asyncio.Event()

        async def redeliver() -> ReviewIntake:
            joined.set()
            return await sink.intake(delivery)

        async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
            async with asyncio.TaskGroup() as tasks:
                owner = tasks.create_task(sink.intake(delivery))
                try:
                    await port.entered.wait()
                    follower = tasks.create_task(redeliver())
                    await joined.wait()
                    assert port.calls == []
                finally:
                    port.release.set()
            assert owner.result() is ReviewIntake.APPLIED
            assert follower.result() is ReviewIntake.DUPLICATE
        assert port.calls == [delivery.delivery_ref]
        assert not sink._pending

    asyncio.run(scenario())


def test_cancellation_drains_the_owned_apply_and_retains_its_committed_result() -> None:
    async def scenario() -> None:
        port = _WaitingPort()
        sink = ReviewApplySink(clock=_Clock(), port=port)
        delivery = _unit_delivery()
        async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
            async with asyncio.TaskGroup() as tasks:
                owner = tasks.create_task(sink.intake(delivery))
                try:
                    await port.entered.wait()
                    owner.cancel()
                finally:
                    port.release.set()
                with pytest.raises(asyncio.CancelledError):
                    await owner
            assert port.calls == [delivery.delivery_ref]
            assert await sink.intake(delivery) is ReviewIntake.DUPLICATE
        assert not sink._pending

    asyncio.run(scenario())


def test_reentrant_apply_cannot_wait_for_its_own_delivery() -> None:
    async def scenario() -> None:
        delivery = _unit_delivery()

        class Port(_FakePort):
            async def apply(
                self,
                delivery_ref: str,
                book: RiskBook,
                answer: ReviewedPosition,
                *,
                deadline_ns: int,
            ) -> ReviewIntake:
                assert (delivery_ref, book, answer, deadline_ns) == (
                    delivery.delivery_ref,
                    delivery.book,
                    delivery.answer,
                    delivery.prepared.deadline_ns,
                )
                return await sink.intake(delivery)

        sink = ReviewApplySink(clock=_Clock(), port=Port(0))
        async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
            with pytest.raises(RuntimeError, match="cannot await its own delivery"):
                await sink.intake(delivery)
        assert not sink._pending

    asyncio.run(scenario())


@pytest.mark.parametrize("stage", ["applied", "current_state_ver"])
@pytest.mark.parametrize("at_deadline", [False, True])
def test_preliminary_reads_receive_and_enforce_the_original_deadline(
    stage: str, at_deadline: bool
) -> None:
    """Each read owns the prepared deadline, including its admission after an external wait."""

    async def scenario() -> None:
        clock = _Clock()
        entered = asyncio.Event()
        release = asyncio.Event()
        seen: dict[str, int] = {}
        admitted: list[str] = []

        async def read_admission(name: str, deadline_ns: int) -> None:
            seen[name] = deadline_ns
            if name == stage:
                entered.set()
                await release.wait()
            if clock.now >= deadline_ns:
                raise TimeoutError("the preliminary read reached its original review deadline")
            admitted.append(name)

        class Port(_FakePort):
            async def applied(self, delivery_ref: str, *, deadline_ns: int) -> bool:
                await read_admission("applied", deadline_ns)
                return delivery_ref in self.refs

            async def current_state_ver(
                self, book: RiskBook, trade_ref: str, *, deadline_ns: int
            ) -> int | None:
                assert book is RiskBook.PAPER
                assert trade_ref == TRADE_ID
                await read_admission("current_state_ver", deadline_ns)
                return self.version

        delivery = _unit_delivery()
        original_deadline = delivery.prepared.deadline_ns
        assert original_deadline is not None
        port = Port(0, clock=clock)
        sink = ReviewApplySink(clock=clock, port=port)
        async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
            async with asyncio.TaskGroup() as tasks:
                intake = tasks.create_task(sink.intake(delivery))
                try:
                    await entered.wait()
                    clock.now = original_deadline if at_deadline else original_deadline - 1
                finally:
                    release.set()
            expected = ReviewIntake.LATE if at_deadline else ReviewIntake.APPLIED
            assert intake.result() is expected
        expected_reads = [] if at_deadline and stage == "applied" else ["applied"]
        if not at_deadline:
            expected_reads.append("current_state_ver")
        assert admitted == expected_reads
        expected_names = {"applied", "current_state_ver"}
        if at_deadline and stage == "applied":
            expected_names.remove("current_state_ver")
        assert seen == dict.fromkeys(expected_names, original_deadline)
        assert port.calls == ([] if at_deadline else [delivery.delivery_ref])

    asyncio.run(scenario())


@pytest.mark.parametrize("stage", ["applied", "current_state_ver"])
def test_a_read_timeout_before_the_prepared_deadline_remains_visible(stage: str) -> None:
    async def scenario() -> None:
        clock = _Clock()

        class Port(_FakePort):
            async def applied(self, delivery_ref: str, *, deadline_ns: int) -> bool:
                assert deadline_ns == UNIT_DEADLINE
                if stage == "applied":
                    raise TimeoutError("transport failed before the review deadline")
                return await super().applied(delivery_ref, deadline_ns=deadline_ns)

            async def current_state_ver(
                self, book: RiskBook, trade_ref: str, *, deadline_ns: int
            ) -> int | None:
                assert deadline_ns == UNIT_DEADLINE
                if stage == "current_state_ver":
                    raise TimeoutError("transport failed before the review deadline")
                return await super().current_state_ver(book, trade_ref, deadline_ns=deadline_ns)

        port = Port(0, clock=clock)
        sink = ReviewApplySink(clock=clock, port=port)
        async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
            with pytest.raises(TimeoutError, match="transport failed before the review deadline"):
                await sink.intake(_unit_delivery())
        assert port.calls == []
        assert not sink._pending

    asyncio.run(scenario())


@pytest.mark.parametrize("stage", ["applied", "current_state_ver"])
def test_cancelled_intake_drains_a_read_at_the_original_deadline(stage: str) -> None:
    async def scenario() -> None:
        clock = _Clock()
        entered = asyncio.Event()
        release = asyncio.Event()
        read_deadlines: list[int] = []

        async def read(name: str, deadline_ns: int) -> None:
            read_deadlines.append(deadline_ns)
            if name == stage:
                entered.set()
                await release.wait()
            if clock.now >= deadline_ns:
                raise TimeoutError("the read finished at its original review deadline")

        class Port(_FakePort):
            async def applied(self, delivery_ref: str, *, deadline_ns: int) -> bool:
                await read("applied", deadline_ns)
                return delivery_ref in self.refs

            async def current_state_ver(
                self, book: RiskBook, trade_ref: str, *, deadline_ns: int
            ) -> int | None:
                assert book is RiskBook.PAPER
                assert trade_ref == TRADE_ID
                await read("current_state_ver", deadline_ns)
                return self.version

        port = Port(0, clock=clock)
        sink = ReviewApplySink(clock=clock, port=port)
        delivery = _unit_delivery()
        original_deadline = delivery.prepared.deadline_ns
        assert original_deadline is not None
        async with asyncio.timeout(FUNCTIONAL_JOURNAL_WAIT_MS / 1000):
            async with asyncio.TaskGroup() as tasks:
                intake = tasks.create_task(sink.intake(delivery))
                try:
                    await entered.wait()
                    intake.cancel()
                    clock.now = original_deadline
                finally:
                    release.set()
                with pytest.raises(asyncio.CancelledError):
                    await intake
        assert read_deadlines
        assert set(read_deadlines) == {original_deadline}
        assert port.calls == []
        assert not sink._pending

    asyncio.run(scenario())
