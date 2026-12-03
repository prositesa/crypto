"""P5 E13 S9: the RiskState restore and the day-start rebuild across 00:00 UTC (H5-08, D-24).

The outage spans midnight on the exchange-corrected clock: the saved state is of day D, the
restart is on day D+1. Today's day-start equity is rebuilt from the income rows by time window
(the wallet now minus every income row after 00:00, plus the unrealised PnL at 00:00), so a
loss made after 00:00 while core was down counts against today's daily limit instead of
vanishing into a new baseline. Anything that cannot be rebuilt exactly stays UNRESTORED.
"""

import asyncio
from decimal import Decimal
from fractions import Fraction

from trader.recon.recovery import (
    BookFacts,
    IncomeClass,
    RecordBookRestore,
    classify_income,
    day_start_equity,
    restore_book,
)
from trader_domain.contract_family import ContractVenue
from trader_domain.risk_book import RiskScope
from trader_domain.risk_inputs import RealizedResult
from trader_domain.risk_intent import IntentEffect, RiskBook
from trader_domain.risk_state import (
    DAY_NS,
    RiskState,
    StateStatus,
    StateTransition,
    TripKind,
    establish_restored,
    restore_state,
    to_record,
)
from trader_domain.venue_models import VenueIncome, VenueScope
from trader_domain.venues import VenueId

D = Decimal
S = 1_000_000_000
DAY = 20_000
SAVED = (DAY + 1) * DAY_NS - 10 * 60 * S  # 23:50 of day D
RESTART = (DAY + 1) * DAY_NS + 20 * 60 * S  # 00:20 of day D+1
SCOPE = VenueScope(book=RiskBook.LIVE, venue_id=VenueId.BINANCE, segment=ContractVenue.USD_M)


def saved_state(equity: str = "1000") -> RiskState:
    started = RiskState.start(
        book=RiskBook.LIVE,
        scope=RiskScope.of_venue(VenueId.BINANCE),
        equity=D(equity),
        durable=True,
        now_ns=SAVED,
    )
    return establish_restored(
        started, ledger=started.ledger, day=started.day, now_ns=SAVED, reconciled=True
    ).state


def fallback(now: int = RESTART) -> RiskState:
    return RiskState.start(
        book=RiskBook.LIVE,
        scope=RiskScope.of_venue(VenueId.BINANCE),
        equity=D(1000),
        durable=True,
        now_ns=now,
    )


def income(kind: str, amount: str, at_ns: int, tx: str, asset: str = "USDT") -> VenueIncome:
    return VenueIncome(
        scope=SCOPE,
        key=None,
        transaction_id=tx,
        income_type=kind,
        asset=asset,
        amount=D(amount),
        event_time_ms=at_ns // 1_000_000,
    )


MIDNIGHT = (DAY + 1) * DAY_NS
ROWS = (
    income("FUNDING_FEE", "-2", MIDNIGHT - 5 * 60 * S, "f-1"),  # 23:55, before midnight
    income("REALIZED_PNL", "-30", MIDNIGHT + 10 * 60 * S, "p-1"),  # 00:10
    income("COMMISSION", "-1", MIDNIGHT + 10 * 60 * S, "c-1"),
)


def facts(**changes: object) -> BookFacts:
    """Wallet 1000 at the save, flat then; -2 funding before 00:00; at 00:00 the open position
    showed +5; after 00:00 -31 of income and the position now shows -10."""
    fields: dict[str, object] = {
        "corrected_now_ns": RESTART,
        "reconciled": True,
        "equity_asset": "USDT",
        "equity_now": D(957),  # wallet 967 (1000 - 2 - 31) plus unrealised -10
        "unrealized_now": D(-10),
        "unrealized_at_midnight": D(5),
        "income": ROWS,
        "realized_results": (
            RealizedResult(
                event_id="closed-p-1",
                book=RiskBook.LIVE,
                venue=VenueId.BINANCE,
                at_ns=MIDNIGHT + 10 * 60 * S,
                pnl_net=D(-31),
            ),
        ),
    }
    fields.update(changes)
    return BookFacts(**fields)  # type: ignore[arg-type]


def test_the_day_start_is_rebuilt_from_income_by_time_window() -> None:
    assert day_start_equity(facts()) == D(1003)  # wallet 998 at 00:00 plus 5 unrealised


def test_a_midnight_spanning_outage_counts_the_loss_after_midnight() -> None:
    record = to_record(saved_state(), at_utc_ns=SAVED)
    transition = restore_book(
        restore_state(record, fallback=fallback(), now_ns=RESTART), facts=facts()
    )
    state = transition.state
    assert state.status is StateStatus.RESTORED
    assert state.day.day_key == DAY + 1
    assert state.ledger.equity == D(957)
    assert state.day.loss(state.ledger.nav) == Fraction(31, 1003)
    assert not state.blocks(IntentEffect.RISK_REDUCING)


def test_without_the_rebuild_the_book_stays_unrestored() -> None:
    """The midnight marks are not known, or a row after 00:00 cannot be classified, or is in
    another asset: never a guessed baseline (RISK.STATE_NOT_RESTORED for entries)."""
    record = to_record(saved_state(), at_utc_ns=SAVED)
    for changes in (
        {"unrealized_at_midnight": None},
        {"income": (*ROWS, income("SOMETHING_NEW", "-1", MIDNIGHT + S, "u-1"))},
        {"income": (*ROWS, income("REALIZED_PNL", "-1", MIDNIGHT + S, "b-1", asset="BTC"))},
        {"reconciled": False},
        {"realized_results": None},
    ):
        restored = restore_state(record, fallback=fallback(), now_ns=RESTART)
        state = restore_book(restored, facts=facts(**changes)).state
        assert state.status is StateStatus.UNRESTORED, changes
        assert state.blocks(IntentEffect.RISK_INCREASING)
        assert not state.blocks(IntentEffect.RISK_REDUCING)


def test_a_transfer_after_midnight_is_a_flow_not_a_loss() -> None:
    record = to_record(saved_state(), at_utc_ns=SAVED)
    rows = (*ROWS, income("TRANSFER", "100", MIDNIGHT + 5 * 60 * S, "t-1"))
    restored = restore_state(record, fallback=fallback(), now_ns=RESTART)
    state = restore_book(restored, facts=facts(income=rows, equity_now=D(1057))).state
    assert state.status is StateStatus.RESTORED
    assert day_start_equity(facts(income=rows, equity_now=D(1057))) == D(1003)
    assert state.day.loss(state.ledger.nav) == Fraction(31, 1103)


def test_a_same_day_restart_keeps_the_day_and_marks_the_reconciled_equity() -> None:
    record = to_record(saved_state(), at_utc_ns=SAVED)
    same_day = SAVED + 5 * 60 * S
    restored = restore_state(record, fallback=fallback(same_day), now_ns=same_day)
    state = restore_book(
        restored,
        facts=facts(
            corrected_now_ns=same_day, equity_now=D(990), income=ROWS[:1], realized_results=()
        ),
    ).state
    assert state.status is StateStatus.RESTORED
    assert state.day == saved_state().day
    assert state.ledger.equity == D(990)


def test_a_same_timestamp_transfer_is_unitized_once_across_repeated_restore() -> None:
    original = saved_state()
    transfer = income("TRANSFER", "100", SAVED, "FLOW:once")
    current = facts(
        corrected_now_ns=SAVED,
        equity_now=D(1100),
        unrealized_now=D(0),
        income=(transfer,),
        realized_results=(),
    )
    first = restore_book(StateTransition(state=original), facts=current).state
    repeated = restore_book(StateTransition(state=first), facts=current).state
    assert first.flow_ids == ("FLOW:once",)
    assert repeated.ledger.units == first.ledger.units
    assert repeated.day.start_equity == first.day.start_equity == D(1100)
    assert repeated.ledger.drawdown == 0


def test_an_unreadable_record_engages_engine_fault() -> None:
    record = to_record(saved_state(), at_utc_ns=SAVED)
    forged = record.model_copy(update={"state": {**record.state, "book": "PAPER"}})
    restored = restore_state(forged, fallback=fallback(), now_ns=RESTART)
    state = restore_book(restored, facts=facts()).state
    assert state.trip(TripKind.ENGINE_FAULT) is not None
    assert state.blocks(IntentEffect.RISK_INCREASING)


def test_income_types_are_classified_and_special_funding_is_funding() -> None:
    """H-FV1: recon classifies the income type; a type the plan does not name is UNKNOWN."""
    assert classify_income("SPECIAL_FUNDING_FEE") is IncomeClass.FUNDING
    assert classify_income("FUNDING_FEE") is IncomeClass.FUNDING
    assert classify_income("REALIZED_PNL") is IncomeClass.PNL
    assert classify_income("COMMISSION") is IncomeClass.FEE
    assert classify_income("TRANSFER") is IncomeClass.FLOW
    assert classify_income("NEW_KIND") is IncomeClass.UNKNOWN


def test_record_book_restore_commits_the_transition_and_answers_its_status() -> None:
    committed: list[StateTransition] = []
    record = to_record(saved_state(), at_utc_ns=SAVED)

    async def book_facts(now: int) -> BookFacts:
        return facts(corrected_now_ns=now)

    def load(now: int) -> StateTransition:
        return restore_state(record, fallback=fallback(now), now_ns=now)

    restore = RecordBookRestore(load=load, facts=book_facts, commit=committed.append)
    status = asyncio.run(restore.restore(reconciled=True, corrected_now_ns=RESTART))
    assert status is StateStatus.RESTORED
    assert committed[0].state.day.day_key == DAY + 1
    unreconciled = asyncio.run(restore.restore(reconciled=False, corrected_now_ns=RESTART))
    assert unreconciled is StateStatus.UNRESTORED
    empty = RecordBookRestore(load=lambda _now: None, facts=book_facts, commit=committed.append)
    assert asyncio.run(empty.restore(reconciled=True, corrected_now_ns=RESTART)) is (
        StateStatus.UNRESTORED
    )
