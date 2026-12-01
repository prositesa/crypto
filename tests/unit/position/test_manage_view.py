"""OP18: the Trading Center management-state rows (``trader_domain.manage_view``) projected from
real OP16 journal records (``trader.positions.view.position_row``) and a real OP17 queue state
(``trader.plans.review_view.review_rows``).

The records come from the real ``PositionManager`` driven through the in-memory doubles of
test_manager_runtime, the queue state from the real ``ReviewDue`` driven through the doubles of
test_review_due (both used read-only). Goldens: a fresh trade; a trade after a confirmed
break-even stop and a partial reduction, with its open order; a closed trade; an inverse COIN-M
trade; a Guard-owned (EMERGENCY) record; a review state with a pending batch, a missed book and an
alert.

Controls (lesson 81): each is a plain function that runs the real projection on a concrete input
and compares the actual output; ``MUTANTS`` maps each control to an in-test mutant of its subject
under which the SAME control body fails with its pinned message. All values are SYNTHETIC; nothing
here is a served view, a ctl verb, a native run or phase acceptance.
"""

import asyncio
import re
from collections.abc import Callable
from dataclasses import replace
from decimal import Decimal
from fractions import Fraction
from typing import Any, cast

import pytest

from tests.unit.position.support import FILL_NS, HOLD_NS, HOUR_NS, make_filters, make_profile
from tests.unit.position.test_manager_runtime import _event, _runtime, _trade
from tests.unit.position.test_review_due import INTERVAL_NS as REVIEW_INTERVAL_NS
from tests.unit.position.test_review_due import OTHER_TRADE, TIMEOUT_NS, _position, _queue
from tests.unit.risk.support import TRADE_ID
from trader.plans import review_view as rv
from trader.plans.review import ReviewPurpose, ReviewQueueState, ReviewWake
from trader.positions import view
from trader.positions.manager import (
    DispatchState,
    EventKind,
    ExecutionAvailability,
    ExecutionProgress,
    ManagedTrade,
    ManagementRecord,
)
from trader_domain import manage_view as mv
from trader_domain.contract_family import ContractVenue
from trader_domain.exchange_models import PositionDirection
from trader_domain.manage_view import (
    ManagedPositionRow,
    ManagementOrderRow,
    PnlUnit,
    ReviewAlertRow,
    ReviewBatchRow,
    ReviewBookRow,
    ReviewPositionRow,
)
from trader_domain.manage_vocab import (
    ExitCategory,
    ExitProfile,
    ManageAction,
    ManageFilters,
    ManageReason,
    ReviewDirective,
    TrailSpec,
)
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_money import inverse_pnl, linear_pnl

D = Decimal
MARK = D("102.5")
"""The observed mark of ``_event()``: +1.25 R on the standard long (entry 100.00, stop 98.00)."""
CAP = 1
"""The daily review cap of the review golden (``_queue(cap=1)``)."""
SAMPLE_INTENT_ID = "ti_00000000000000000000000000"

# ---------------------------------------------------------------------------------------------
# Real records and the real queue state (async scenarios run from sync builders: lesson 41)
# ---------------------------------------------------------------------------------------------


async def _fresh_scenario() -> ManagementRecord:
    manager = _runtime()[0]
    return await manager.open(_trade())


async def _partial_scenario() -> ManagementRecord:
    """The break-even stop 100.27 confirmed, then a review REDUCE of 0.3 (3 units) of which 2 have
    filled: 8 remain and the reduction is still open (ACKNOWLEDGED)."""
    manager, _, _, execution, _ = _runtime()
    await manager.open(_trade())
    await manager.handle(_event())
    await manager.progress(
        TRADE_ID,
        ExecutionProgress(
            intent_id=execution.calls[0].intent.intent_id,
            sequence=1,
            state=DispatchState.COMPLETED,
            confirmed_stop=D("100.27"),
        ),
    )
    review = ReviewDirective(
        action=ManageAction.REDUCE,
        category=ExitCategory.THESIS_INVALIDATED,
        state_ver=1,
        stop=None,
        reduce_fraction=D("0.3"),
    )
    event = replace(_event(sequence=1, mark="102", version=1), kind=EventKind.REVIEW, review=review)
    await manager.handle(event)
    return await manager.progress(
        TRADE_ID,
        ExecutionProgress(
            intent_id=execution.calls[1].intent.intent_id,
            sequence=1,
            state=DispatchState.ACKNOWLEDGED,
            cumulative_filled=D(2),
        ),
    )


async def _closed_scenario() -> ManagementRecord:
    """The hard time stop closes all 10 units."""
    manager, clock, _, execution, _ = _runtime()
    await manager.open(_trade())
    clock.now = FILL_NS + HOLD_NS
    await manager.handle(_event(kind=EventKind.DEADLINE, mark="100"))
    return await manager.progress(
        TRADE_ID,
        ExecutionProgress(
            intent_id=execution.calls[0].intent.intent_id,
            sequence=1,
            state=DispatchState.COMPLETED,
            cumulative_filled=D(10),
        ),
    )


def _inverse_trade() -> ManagedTrade:
    """The standard long routed to the COIN-M BTCUSD_PERP: 10 contracts of 100 USD."""
    trade = _trade()
    entry = trade.entry.model_copy(update={"venue": ContractVenue.COIN_M, "symbol": "BTCUSD_PERP"})
    return replace(
        trade,
        entry=entry,
        profile=make_profile(quantity=D(10), trail=TrailSpec(exchange_trail=False)),
        filters=make_filters(contract_size=D(100), step=D(1), min_qty=D(1), min_notional=D(0)),
    )


async def _inverse_scenario() -> ManagementRecord:
    manager = _runtime()[0]
    return await manager.open(_inverse_trade())


async def _emergency_scenario() -> ManagementRecord:
    """A missing protection hands the symbol to Guard: no decision, no order."""
    manager = _runtime()[0]
    await manager.open(_trade())
    return await manager.handle(_event(kind=EventKind.PROTECTION_MISSING))


async def _two_orders_scenario() -> ManagementRecord:
    """The break-even stop and the one exchange trailing order, both acknowledged only."""
    manager = _runtime()[0]
    await manager.open(replace(_trade(), profile=make_profile()))
    return await manager.handle(_event())


async def _review_scenario() -> ReviewQueueState:
    """Two FAST books under a cap of 1: LIVE reserves the day's unit and its call is lost (the
    batch stays pending, prepared); PAPER then misses its cycle on the quota (alert, missed)."""
    queue, _, _, producer, sink = _queue(cap=CAP)
    await queue.observe(_position(), sequence=0)
    await queue.observe(_position(book=RiskBook.LIVE, trade_ref=OTHER_TRADE), sequence=1)
    producer.lost = True
    with pytest.raises(OSError, match="provider reply lost"):
        await queue.run_once(producer, sink)
    assert await queue.run_once(producer, sink) is None
    return queue.snapshot()


def _fresh() -> ManagementRecord:
    return asyncio.run(_fresh_scenario())


def _partial() -> ManagementRecord:
    return asyncio.run(_partial_scenario())


def _closed() -> ManagementRecord:
    return asyncio.run(_closed_scenario())


def _inverse() -> ManagementRecord:
    return asyncio.run(_inverse_scenario())


def _emergency() -> ManagementRecord:
    return asyncio.run(_emergency_scenario())


def _two_orders() -> ManagementRecord:
    return asyncio.run(_two_orders_scenario())


def _review_state() -> ReviewQueueState:
    return asyncio.run(_review_scenario())


def _fresh_row(**changes: Any) -> ManagedPositionRow:
    """The expected row of the fresh standard long (``_trade()``), field by field."""
    base = ManagedPositionRow(
        trade_ref=TRADE_ID,
        book=RiskBook.PAPER,
        venue=ContractVenue.USD_M,
        symbol="BTCUSDT",
        side=PositionDirection.LONG,
        entry_price=D("100.00"),
        entry_stop=D("98.00"),
        entry_quantity=D("10.000"),
        remaining_quantity=D("10.000"),
        stop=D("98.00"),
        exchange_trail_placed=False,
        best_mark=D("100.00"),
        best_at_ns=FILL_NS,
        best_r=Fraction(0),
        worst_mark=D("100.00"),
        worst_at_ns=FILL_NS,
        worst_r=Fraction(0),
        hard_deadline_ns=FILL_NS + HOLD_NS,
        state_ver=0,
        availability="ACTIVE",
        wind_down=False,
        closed=False,
        risk_usd=Fraction(20),
        orders=(),
    )
    return replace(base, **changes)


def _order_sample() -> ManagementOrderRow:
    return ManagementOrderRow(
        intent_id=SAMPLE_INTENT_ID,
        action=ManageAction.REDUCE,
        reason=ManageReason.REVIEW_INVALIDATED,
        dispatch_state="ACKNOWLEDGED",
        state_ver=1,
        cumulative_filled=D(2),
        created_ns=FILL_NS + HOUR_NS,
    )


def _batch_sample() -> ReviewBatchRow:
    return ReviewBatchRow(
        batch_ref="rvb_sample", purpose="MANAGE", deadline_ns=FILL_NS + HOUR_NS, prepared=True
    )


def _position_sample() -> ReviewPositionRow:
    return ReviewPositionRow(
        book=RiskBook.PAPER,
        trade_ref=TRADE_ID,
        last_review_ns=FILL_NS,
        wakes=(),
        cadence_due_ns=FILL_NS + REVIEW_INTERVAL_NS,
    )


def _refusal(record: ManagementRecord) -> str | None:
    """The ValueError text ``position_row`` refuses ``record`` with, ``None`` when it projects."""
    try:
        view.position_row(record)
    except ValueError as error:
        return str(error)
    return None


# ---------------------------------------------------------------------------------------------
# Goldens
# ---------------------------------------------------------------------------------------------


def test_golden_fresh_trade_without_and_with_an_observed_mark() -> None:
    record = _fresh()
    assert view.position_row(record) == _fresh_row()
    assert view.position_row(record, mark=MARK) == _fresh_row(
        current_price=MARK, current_r=Fraction(5, 4), unrealised_pnl=D(25), pnl_unit=PnlUnit.QUOTE
    )
    assert linear_pnl(PositionDirection.LONG, D("10.000"), D("100.00"), MARK) == D(25)


def test_golden_confirmed_break_even_partial_reduction_and_its_open_order() -> None:
    record = _partial()
    assert len(record.completed_ids) == 1
    assert len(record.pending) == 1
    order = ManagementOrderRow(
        intent_id=record.pending[0].command.intent.intent_id,
        action=ManageAction.REDUCE,
        reason=ManageReason.REVIEW_INVALIDATED,
        dispatch_state="ACKNOWLEDGED",
        state_ver=1,
        cumulative_filled=D(2),
        created_ns=FILL_NS + HOUR_NS,
    )
    expected = _fresh_row(
        remaining_quantity=D(8),
        stop=D("100.27"),
        best_mark=MARK,
        best_at_ns=FILL_NS + HOUR_NS,
        best_r=Fraction(5, 4),
        state_ver=2,
        risk_usd=Fraction(16),
        orders=(order,),
    )
    assert view.position_row(record) == expected
    assert view.position_row(record, mark=D(101)) == replace(
        expected,
        current_price=D(101),
        current_r=Fraction(1, 2),
        unrealised_pnl=D(8),
        pnl_unit=PnlUnit.QUOTE,
    )


def test_golden_closed_trade_shows_nothing_remaining_and_no_risk() -> None:
    record = _closed()
    assert record.closed
    assert record.state.quantity == D(10)  # OP15's last open state is kept in the journal
    assert view.position_row(record) == _fresh_row(
        remaining_quantity=D(0), closed=True, state_ver=1, risk_usd=Fraction(0)
    )


def test_golden_inverse_coin_m_trade_in_contracts_with_its_pnl_in_coin() -> None:
    record = _inverse()
    expected = _fresh_row(
        venue=ContractVenue.COIN_M,
        symbol="BTCUSD_PERP",
        entry_quantity=D(10),
        remaining_quantity=D(10),
        risk_usd=Fraction(1000, 49),  # 10 x 100 USD x 2 / min(100, 98)
    )
    assert view.position_row(record) == expected
    assert view.position_row(record, mark=MARK) == replace(
        expected,
        current_price=MARK,
        current_r=Fraction(5, 4),
        unrealised_pnl=D("0.24390243"),  # 1000 x (1/100 - 1/102.5) = 10/41 BTC, cut at 1E-8
        pnl_unit=PnlUnit.COIN,
    )


def test_golden_guard_owned_record_shows_emergency_and_no_order() -> None:
    record = _emergency()
    assert record.decision is None
    assert view.position_row(record) == _fresh_row(
        best_mark=MARK,
        best_at_ns=FILL_NS + HOUR_NS,
        best_r=Fraction(5, 4),
        availability="EMERGENCY",
    )


def test_open_orders_keep_their_journal_order_and_an_ack_moves_no_stop() -> None:
    record = _two_orders()
    row = view.position_row(record)
    assert [(order.action, order.reason, order.dispatch_state) for order in row.orders] == [
        (ManageAction.TIGHTEN_STOP, ManageReason.BREAK_EVEN, "ACKNOWLEDGED"),
        (ManageAction.ADD_TRAIL, ManageReason.TRAIL_ADDED, "ACKNOWLEDGED"),
    ]
    assert tuple(order.intent_id for order in row.orders) == tuple(
        pending.command.intent.intent_id for pending in record.pending
    )
    assert row.stop == D("98.00")
    assert not row.exchange_trail_placed


def test_golden_review_state_with_a_pending_batch_a_missed_book_and_an_alert() -> None:
    state = _review_state()
    live_ref = state.pending[0].batch.batch_ref
    paper_ref = state.alerts[0].batch_ref
    assert live_ref != paper_ref
    books, positions = rv.review_rows(state, max_per_day=CAP, interval_ns=REVIEW_INTERVAL_NS)
    assert books == (
        ReviewBookRow(
            book=RiskBook.LIVE,
            reserved_today=1,
            max_per_day=CAP,
            batches=(
                ReviewBatchRow(
                    batch_ref=live_ref,
                    purpose="FAST_REVIEW",
                    deadline_ns=FILL_NS + HOUR_NS + TIMEOUT_NS,
                    prepared=True,
                ),
            ),
            missed=False,
            alerts=(),
        ),
        ReviewBookRow(
            book=RiskBook.PAPER,
            reserved_today=1,
            max_per_day=CAP,
            batches=(),
            missed=True,
            alerts=(ReviewAlertRow(reason="REVIEW_QUOTA", batch_ref=paper_ref),),
        ),
    )
    assert positions == (
        ReviewPositionRow(
            book=RiskBook.LIVE,
            trade_ref=OTHER_TRADE,
            last_review_ns=FILL_NS + HOUR_NS,
            wakes=(),
            cadence_due_ns=FILL_NS + HOUR_NS + REVIEW_INTERVAL_NS,
        ),
        ReviewPositionRow(
            book=RiskBook.PAPER,
            trade_ref=TRADE_ID,
            last_review_ns=FILL_NS,
            wakes=("FIRST_FILL",),
            cadence_due_ns=FILL_NS + REVIEW_INTERVAL_NS,
        ),
    )


def test_the_prepared_deadline_is_in_force_and_an_unprepared_batch_keeps_its_own() -> None:
    state = _review_state()
    item = state.pending[0]
    assert item.prepared is not None
    earlier = replace(item, prepared=replace(item.prepared, deadline_ns=item.batch.deadline_ns - 1))
    unprepared = replace(item, prepared=None)
    cases = (
        (earlier, item.batch.deadline_ns - 1, True),
        (unprepared, item.batch.deadline_ns, False),
    )
    for pending, deadline, prepared in cases:
        books, _ = rv.review_rows(
            replace(state, pending=(pending,)), max_per_day=CAP, interval_ns=REVIEW_INTERVAL_NS
        )
        assert books[0].batches == (
            ReviewBatchRow(
                batch_ref=item.batch.batch_ref,
                purpose="FAST_REVIEW",
                deadline_ns=deadline,
                prepared=prepared,
            ),
        )


# ---------------------------------------------------------------------------------------------
# Refusals (the operation is chosen outside pytest.raises; only the target call is inside)
# ---------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"availability": "PAUSED"}, r"execution availability"),
        ({"closed": True}, r"zero exactly when"),
        ({"remaining_quantity": D(0)}, r"zero exactly when"),
        ({"remaining_quantity": D(11)}, r"more than the entry"),
        ({"current_price": MARK}, r"come together"),
        ({"unrealised_pnl": D(25), "pnl_unit": PnlUnit.QUOTE}, r"come together"),
        ({"entry_stop": D(101)}, r"loss side"),
        ({"trade_ref": "NEW"}, r"actual trade"),
        ({"orders": (_order_sample(), _order_sample())}, r"listed once"),
    ],
)
def test_a_malformed_position_row_is_refused(changes: dict[str, Any], message: str) -> None:
    base = _fresh_row()
    with pytest.raises(ValueError, match=message):
        replace(base, **changes)


@pytest.mark.parametrize(
    ("build", "message"),
    [
        (lambda: replace(_order_sample(), dispatch_state="SENT"), r"dispatch state"),
        (lambda: replace(_batch_sample(), purpose="SCAN"), r"review purpose"),
        (lambda: replace(_position_sample(), wakes=("MFE", "FIRST_FILL")), r"in their order"),
        (lambda: replace(_position_sample(), wakes=("NAP",)), r"in their order"),
        (lambda: replace(_position_sample(), cadence_due_ns=FILL_NS), r"falls due after"),
        (lambda: replace(_position_sample(), book=RiskBook.BACKTEST), r"PAPER or LIVE"),
    ],
)
def test_a_malformed_order_or_review_row_is_refused(
    build: Callable[[], object], message: str
) -> None:
    with pytest.raises(ValueError, match=message):
        build()


@pytest.mark.parametrize("mark", [D(0), D(-1), D("NaN"), cast("Decimal", 102.5)])
def test_position_row_refuses_a_mark_that_is_not_an_observed_price(mark: Decimal) -> None:
    record = _fresh()
    with pytest.raises(ValueError, match=r"observed mark"):
        view.position_row(record, mark=mark)


@pytest.mark.parametrize("state", [DispatchState.COMPLETED, DispatchState.REJECTED])
def test_position_row_refuses_terminal_dispatches_in_pending_orders(state: DispatchState) -> None:
    record = _two_orders()
    pending = replace(record.pending[0], state=state)
    contradictory = replace(record, pending=(pending,))
    with pytest.raises(ValueError, match=r"terminal.*open order"):
        view.position_row(contradictory)


@pytest.mark.parametrize("state", [DispatchState.COMPLETED, DispatchState.REJECTED])
def test_open_order_row_refuses_terminal_dispatch_states(state: DispatchState) -> None:
    sample = _order_sample()
    with pytest.raises(ValueError, match=r"terminal.*open order"):
        replace(sample, dispatch_state=state.value)


def test_not_sent_pending_order_remains_visible_until_recovery_proves_its_status() -> None:
    record = _two_orders()
    pending = replace(record.pending[0], state=DispatchState.NOT_SENT)
    retained = replace(record, pending=(pending,))
    order = view.position_row(retained).orders[0]
    assert order.intent_id == pending.command.intent.intent_id
    assert order.dispatch_state == "NOT_SENT"
    assert order.cumulative_filled == D(0)
    assert replace(_order_sample(), dispatch_state="NOT_SENT").dispatch_state == "NOT_SENT"


@pytest.mark.parametrize("mark", [None, MARK])
def test_position_row_refuses_a_contract_size_before_projecting_any_price(mark: Decimal | None) -> None:
    record = _fresh()
    trade = replace(record.trade, filters=replace(record.trade.filters, contract_size=D(100)))
    unsupported = replace(record, trade=trade)
    with pytest.raises(ValueError, match=r"linear.*contract size"):
        view.position_row(unsupported, mark=mark)


@pytest.mark.parametrize("book", tuple(RiskBook))
def test_review_row_book_domain_matches_the_actual_review_position(book: RiskBook) -> None:
    sample = _position_sample()
    book_row = ReviewBookRow(
        book=RiskBook.PAPER,
        reserved_today=0,
        max_per_day=CAP,
        batches=(),
        missed=False,
        alerts=(),
    )
    if book in mv.REVIEW_BOOKS:
        assert _position(book=book).book is book
        assert replace(sample, book=book).book is book
        assert replace(book_row, book=book).book is book
    else:
        with pytest.raises(ValueError, match=r"PAPER/LIVE"):
            _position(book=book)
        with pytest.raises(ValueError, match=r"PAPER or LIVE"):
            replace(sample, book=book)
        with pytest.raises(ValueError, match=r"PAPER or LIVE"):
            replace(book_row, book=book)


def test_projections_refuse_a_foreign_input_and_nonpositive_settings() -> None:
    foreign_record = cast("ManagementRecord", object())
    foreign_state = cast("ReviewQueueState", object())
    state = _review_state()
    with pytest.raises(TypeError, match=r"native ManagementRecord"):
        view.position_row(foreign_record)
    with pytest.raises(TypeError, match=r"native ReviewQueueState"):
        rv.review_rows(foreign_state, max_per_day=CAP, interval_ns=REVIEW_INTERVAL_NS)
    with pytest.raises(ValueError, match=r"positive native ints"):
        rv.review_rows(state, max_per_day=0, interval_ns=REVIEW_INTERVAL_NS)
    with pytest.raises(ValueError, match=r"positive native ints"):
        rv.review_rows(state, max_per_day=CAP, interval_ns=0)


# ---------------------------------------------------------------------------------------------
# Controls, each with its pinned message
# ---------------------------------------------------------------------------------------------

STOP_FROM_STATE = "the stop in force is the journalled state's stop, not the frozen entry stop"
NO_MARK_NO_PNL = "without an observed mark a row has no price, R or PnL"
INVERSE_PNL = "an inverse trade's PnL is P4's inverse_pnl, in its coin"
NO_COMPLETED_ORDER = "a completed id is never listed as an open order"
DISPATCH_SET = "the L0 dispatch states are exactly DispatchState's values"
AVAILABILITY_SET = "the L0 availabilities are exactly ExecutionAvailability's values"
PURPOSE_SET = "the L0 review purposes are exactly ReviewPurpose's values"
WAKE_SET = "the L0 review wakes are exactly ReviewWake's values"
REVIEW_ORDER = "review rows are ordered by book and trade, whatever the journal order"


def check_stop_from_state() -> None:
    record = _partial()
    assert record.trade.profile.stop == D("98.00")
    row = view.position_row(record)
    actual = (row.stop, row.entry_stop)
    assert actual == (record.state.stop, D("98.00")) == (D("100.27"), D("98.00")), STOP_FROM_STATE


def check_no_mark_no_pnl() -> None:
    for build in (_fresh, _partial, _closed, _inverse, _emergency):
        row = view.position_row(build())
        current = (row.current_price, row.current_r, row.unrealised_pnl, row.pnl_unit)
        assert current == (None, None, None, None), NO_MARK_NO_PNL


def check_inverse_pnl_in_coin() -> None:
    row = view.position_row(_inverse(), mark=MARK)
    p4 = inverse_pnl(PositionDirection.LONG, D(10), D(100), D("100.00"), MARK)
    actual = (row.unrealised_pnl, row.pnl_unit)
    assert actual == (p4, PnlUnit.COIN) == (D("0.24390243"), PnlUnit.COIN), INVERSE_PNL


def check_no_completed_order() -> None:
    record = _partial()
    listed = tuple(order.intent_id for order in view.position_row(record).orders)
    pending = tuple(item.command.intent.intent_id for item in record.pending)
    assert listed == pending, NO_COMPLETED_ORDER
    assert not set(listed) & set(record.completed_ids), NO_COMPLETED_ORDER
    contradictory = replace(record, completed_ids=(*record.completed_ids, *pending))
    assert _refusal(contradictory) == "a completed id is never an open order", NO_COMPLETED_ORDER


def check_dispatch_states() -> None:
    assert tuple(state.value for state in DispatchState) == mv.DISPATCH_STATES, DISPATCH_SET
    for state in DispatchState:
        row = replace(_order_sample(), dispatch_state=state.value)
        assert row.dispatch_state == state.value, DISPATCH_SET


def check_availabilities() -> None:
    values = tuple(availability.value for availability in ExecutionAvailability)
    assert values == mv.EXECUTION_AVAILABILITIES, AVAILABILITY_SET
    for value in values:
        assert replace(_fresh_row(), availability=value).availability == value, AVAILABILITY_SET


def check_review_purposes() -> None:
    assert tuple(purpose.value for purpose in ReviewPurpose) == mv.REVIEW_PURPOSES, PURPOSE_SET
    for purpose in ReviewPurpose:
        assert replace(_batch_sample(), purpose=purpose.value).purpose == purpose.value, PURPOSE_SET


def check_review_wakes() -> None:
    assert tuple(wake.value for wake in ReviewWake) == mv.REVIEW_WAKES, WAKE_SET
    every = replace(_position_sample(), wakes=tuple(wake.value for wake in ReviewWake))
    assert every.wakes == mv.REVIEW_WAKES, WAKE_SET


def check_review_order() -> None:
    state = _review_state()
    rows = rv.review_rows(state, max_per_day=CAP, interval_ns=REVIEW_INTERVAL_NS)
    shuffled = replace(state, slots=tuple(reversed(state.slots)))
    again = rv.review_rows(shuffled, max_per_day=CAP, interval_ns=REVIEW_INTERVAL_NS)
    assert again == rows, REVIEW_ORDER
    keys = [(row.book.value, row.trade_ref) for row in rows[1]]
    assert keys == [("LIVE", OTHER_TRADE), ("PAPER", TRADE_ID)], REVIEW_ORDER
    assert [row.book for row in rows[0]] == [RiskBook.LIVE, RiskBook.PAPER], REVIEW_ORDER


CONTROLS: dict[str, tuple[Callable[[], None], str]] = {
    "stop_from_state": (check_stop_from_state, STOP_FROM_STATE),
    "no_mark_no_pnl": (check_no_mark_no_pnl, NO_MARK_NO_PNL),
    "inverse_pnl_in_coin": (check_inverse_pnl_in_coin, INVERSE_PNL),
    "no_completed_order": (check_no_completed_order, NO_COMPLETED_ORDER),
    "dispatch_states": (check_dispatch_states, DISPATCH_SET),
    "availabilities": (check_availabilities, AVAILABILITY_SET),
    "review_purposes": (check_review_purposes, PURPOSE_SET),
    "review_wakes": (check_review_wakes, WAKE_SET),
    "review_order": (check_review_order, REVIEW_ORDER),
}


@pytest.mark.parametrize("name", sorted(CONTROLS))
def test_control(name: str) -> None:
    CONTROLS[name][0]()


# ---------------------------------------------------------------------------------------------
# One mutant per control
# ---------------------------------------------------------------------------------------------

Mutant = Callable[[pytest.MonkeyPatch], None]


def _stop_from_profile(monkeypatch: pytest.MonkeyPatch) -> None:
    """The row's stop read from the frozen profile instead of the journalled state."""
    original = view.position_row

    def mutant(record: ManagementRecord, *, mark: Decimal | None = None) -> ManagedPositionRow:
        return replace(original(record, mark=mark), stop=record.trade.profile.stop)

    monkeypatch.setattr(view, "position_row", mutant)


def _invented_mark(monkeypatch: pytest.MonkeyPatch) -> None:
    """A missing mark replaced by the best mark the state remembers (a PnL nobody observed)."""
    original = view.position_row

    def mutant(record: ManagementRecord, *, mark: Decimal | None = None) -> ManagedPositionRow:
        return original(record, mark=record.state.best_mark if mark is None else mark)

    monkeypatch.setattr(view, "position_row", mutant)


def _linear_everywhere(monkeypatch: pytest.MonkeyPatch) -> None:
    """The contract size ignored: P4's linear PnL for every trade."""

    def linear(
        profile: ExitProfile, _filters: ManageFilters, quantity: Decimal, mark: Decimal
    ) -> tuple[Decimal, PnlUnit]:
        return linear_pnl(profile.side, quantity, profile.entry_price, mark), PnlUnit.QUOTE

    monkeypatch.setattr(view, "_unrealised", linear)


def _completed_listed(monkeypatch: pytest.MonkeyPatch) -> None:
    """Every pending entry listed, without the completed-id check."""

    def lax(record: ManagementRecord) -> tuple[ManagementOrderRow, ...]:
        return tuple(view._order_row(pending) for pending in record.pending)

    monkeypatch.setattr(view, "_order_rows", lax)


def _dropped(name: str) -> Mutant:
    """The L0 closed set ``name`` loses its last member."""

    def apply(monkeypatch: pytest.MonkeyPatch) -> None:
        values: tuple[str, ...] = getattr(mv, name)
        monkeypatch.setattr(mv, name, values[:-1])

    return apply


def _unsorted(monkeypatch: pytest.MonkeyPatch) -> None:
    """The rows left in the journal's (or a set's) order."""
    monkeypatch.setattr(rv, "sorted", lambda rows, **_ignored: list(rows), raising=False)


MUTANTS: dict[str, Mutant] = {
    "stop_from_state": _stop_from_profile,
    "no_mark_no_pnl": _invented_mark,
    "inverse_pnl_in_coin": _linear_everywhere,
    "no_completed_order": _completed_listed,
    "dispatch_states": _dropped("DISPATCH_STATES"),
    "availabilities": _dropped("EXECUTION_AVAILABILITIES"),
    "review_purposes": _dropped("REVIEW_PURPOSES"),
    "review_wakes": _dropped("REVIEW_WAKES"),
    "review_order": _unsorted,
}


def test_every_control_has_its_mutant() -> None:
    assert set(MUTANTS) == set(CONTROLS)


@pytest.mark.parametrize("name", sorted(CONTROLS))
def test_each_mutant_turns_its_control_red(name: str, monkeypatch: pytest.MonkeyPatch) -> None:
    control, message = CONTROLS[name]
    MUTANTS[name](monkeypatch)
    with pytest.raises(AssertionError, match=re.escape(message)):
        control()
