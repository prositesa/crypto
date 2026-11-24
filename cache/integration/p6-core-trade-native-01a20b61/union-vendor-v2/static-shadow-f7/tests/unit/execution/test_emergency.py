"""P5 E16 the 7.7 procedures on a fake account (unit parts of RC-FT22, RC-FT25, EX-T02,
EX-T16 and EX-T18): by id only, our LIVE roles only, journal before effect, no resend, no
over-close, leftover protection only after the flat reads, RC-E01.
"""

import asyncio
from decimal import Decimal

import pytest

from tests.unit.control.support import (
    FakeAccount,
    FakeStepJournal,
    FakeStopper,
    cid,
    order,
    position,
)
from trader.execution.emergency import (
    ENTRY_ROLES,
    PROTECTIVE_ROLES,
    EmergencyError,
    EmergencyProcedures,
    ListedOrder,
    ProcedureKind,
    ProcedureStatus,
    ProcedureStep,
    RunRef,
    StepKind,
    StepOutcome,
    own_role,
)
from trader_domain.contract_family import ContractVenue
from trader_domain.exchange_models import OrderKind, PositionSide
from trader_domain.exec_ids import BookLetter, ClientIdRole

USD_M = ContractVenue.USD_M

DEADLINE = 10**18
RUN = RunRef(run_id="run-a", actor="HUMAN")


def _procedures(
    account: FakeAccount,
    journal: FakeStepJournal | None = None,
    stopper: FakeStopper | None = None,
    *,
    attempts: int = 2,
) -> EmergencyProcedures:
    return EmergencyProcedures(
        reads=account,
        actions=account,
        journal=journal if journal is not None else FakeStepJournal(),
        stopper=stopper if stopper is not None else FakeStopper(),
        flat_reads=2,
        max_close_attempts=attempts,
    )


def test_roles_entry_and_protective_sets() -> None:
    assert {role.value for role in ENTRY_ROLES} == {"ent", "add", "rpl", "man"}
    assert {role.value for role in PROTECTIVE_ROLES} == {"stp", "tkp", "trl"}
    assert own_role(None) is None
    assert own_role("web_12345") is None
    assert own_role(f"entL00{1:026d}") == (ClientIdRole.ENT, BookLetter.LIVE)


def test_cancel_orders_touches_only_our_live_entry_types_by_id() -> None:
    account = FakeAccount(
        orders=[
            order(ClientIdRole.ENT, 1),
            order(ClientIdRole.ADD, 2),
            order(ClientIdRole.RPL, 3),
            order(ClientIdRole.MAN, 4),
            order(ClientIdRole.STP, 5),
            order(ClientIdRole.TKP, 6),
            order(ClientIdRole.ENT, 7, book="P"),
            order(None, 8),
            order(ClientIdRole.KFL, 9),
        ]
    )
    report = asyncio.run(_procedures(account).cancel_entries(RUN, deadline_ns=DEADLINE))
    assert [call[2] for call in account.calls] == ["o1", "o2", "o3", "o4"]
    assert {o.order_id for o in account.orders} == {"o5", "o6", "o7", "o8", "o9"}
    assert report.status is ProcedureStatus.COMPLETE
    assert all(step.kind is StepKind.CANCEL_ENTRY for step, _outcome in report.steps)


def test_rc_ft22_emergency_stop_keeps_verified_protection_and_closes_the_rest() -> None:
    stopper = FakeStopper()
    account = FakeAccount(
        orders=[order(ClientIdRole.ENT, 1), order(ClientIdRole.STP, 2, symbol="BTCUSDT")],
        positions=[
            position("BTCUSDT", "900", verified=True),
            position("ETHUSDT", "400", verified=False, side=PositionSide.SHORT),
        ],
    )
    report = asyncio.run(
        _procedures(account, stopper=stopper).emergency_stop(RUN, deadline_ns=DEADLINE)
    )
    assert stopper.stops == ["HUMAN"]
    assert account.calls == [
        ("cancel", "BTCUSDT", "o1"),
        ("close:emg:SHORT", "ETHUSDT", None),
    ]
    assert report.kept_protected == ((USD_M, "BTCUSDT"),)
    assert {o.order_id for o in account.orders} == {"o2"}


def test_ex_t02_close_all_largest_notional_first_then_flat_then_leftovers_by_id() -> None:
    account = FakeAccount(
        orders=[
            order(ClientIdRole.ENT, 1, symbol="SOLUSDT"),
            order(ClientIdRole.STP, 2, symbol="BTCUSDT"),
            order(ClientIdRole.TRL, 3, symbol="ETHUSDT"),
            order(None, 4, symbol="ETHUSDT"),
        ],
        positions=[
            position("ETHUSDT", "400", verified=True),
            position("BTCUSDT", "900", verified=True),
            position("XRPUSDT", "50", verified=False),
        ],
    )
    report = asyncio.run(_procedures(account).close_out(RUN, deadline_ns=DEADLINE))
    assert account.calls == [
        ("cancel", "SOLUSDT", "o1"),
        ("close:kfl:LONG", "BTCUSDT", None),
        ("close:kfl:LONG", "ETHUSDT", None),
        ("close:kfl:LONG", "XRPUSDT", None),
        ("cancel", "BTCUSDT", "o2"),
        ("cancel", "ETHUSDT", "o3"),
    ]
    assert report.flat is True
    assert report.status is ProcedureStatus.COMPLETE
    assert [o.order_id for o in account.orders] == ["o4"]  # the foreign order is never touched


def test_not_flat_keeps_the_protection_and_reports_not_flat() -> None:
    account = FakeAccount(
        orders=[order(ClientIdRole.STP, 2)],
        positions=[position("BTCUSDT", "900", verified=True)],
        fill_closes=False,
    )
    report = asyncio.run(_procedures(account, attempts=2).close_out(RUN, deadline_ns=DEADLINE))
    closes = [call for call in account.calls if call[0].startswith("close")]
    assert len(closes) == 2  # one per attempt, each from a fresh listing, reduce-only
    assert report.flat is False
    assert report.status is ProcedureStatus.NOT_FLAT
    assert not any(call[0] == "cancel" for call in account.calls)
    assert [o.order_id for o in account.orders] == ["o2"]


def test_rc_ft25_a_restart_after_the_send_never_resends_the_close() -> None:
    journal = FakeStepJournal()
    account = FakeAccount(
        orders=[order(ClientIdRole.STP, 2)],
        positions=[position("BTCUSDT", "900", verified=True)],
        raise_on={"close"},
    )
    first = asyncio.run(_procedures(account, journal).close_out(RUN, deadline_ns=DEADLINE))
    assert first.status is ProcedureStatus.UNRESOLVED
    sent = [call for call in account.calls if call[0].startswith("close")]
    assert len(sent) == 1
    # crash: the same run restarts from a fresh listing; the begun close is UNKNOWN, never resent
    account.raise_on = set()
    second = asyncio.run(_procedures(account, journal).close_out(RUN, deadline_ns=DEADLINE))
    assert [call for call in account.calls if call[0].startswith("close")] == sent
    assert second.status is ProcedureStatus.UNRESOLVED
    assert [o.order_id for o in account.orders] == ["o2"]  # protection stays while unresolved


def test_a_crash_between_begin_and_finish_is_unknown_on_restart() -> None:
    journal = FakeStepJournal()
    account = FakeAccount(orders=[order(ClientIdRole.ENT, 1)])
    procedures = _procedures(account, journal)
    step = ProcedureStep(
        run_id=RUN.run_id,
        procedure=ProcedureKind.CANCEL_ENTRIES,
        kind=StepKind.CANCEL_ENTRY,
        book=BookLetter.LIVE,
        segment=USD_M,
        symbol="BTCUSDT",
        order_id="o1",
        client_id=cid(ClientIdRole.ENT, 1),
        store=OrderKind.ORDER,
        quantity=None,
        attempt=1,
    )
    journal.states[step.step_id] = "BEGUN"
    report = asyncio.run(procedures.cancel_entries(RUN, deadline_ns=DEADLINE))
    assert account.calls == []
    assert report.steps[0][1] is StepOutcome.UNKNOWN


def test_a_finished_step_is_not_repeated_by_the_same_run() -> None:
    journal = FakeStepJournal()
    account = FakeAccount(orders=[order(ClientIdRole.ENT, 1)])
    asyncio.run(_procedures(account, journal).cancel_entries(RUN, deadline_ns=DEADLINE))
    account.orders = [order(ClientIdRole.ENT, 1)]
    asyncio.run(_procedures(account, journal).cancel_entries(RUN, deadline_ns=DEADLINE))
    assert len(account.calls) == 1


def test_journal_before_effect_an_unrecordable_step_is_not_sent() -> None:
    account = FakeAccount(
        orders=[order(ClientIdRole.ENT, 1)], positions=[position("BTCUSDT", "9", verified=False)]
    )
    report = asyncio.run(
        _procedures(account, FakeStepJournal(down=True)).emergency_stop(RUN, deadline_ns=DEADLINE)
    )
    assert account.calls == []
    assert {outcome for _step, outcome in report.steps} == {StepOutcome.NOT_SENT}
    assert report.status is ProcedureStatus.UNRESOLVED


def test_an_indeterminate_cancel_is_unknown_and_journal_order_is_begin_then_finish() -> None:
    journal = FakeStepJournal()
    account = FakeAccount(orders=[order(ClientIdRole.ENT, 1)], raise_on={"cancel"})
    report = asyncio.run(_procedures(account, journal).cancel_entries(RUN, deadline_ns=DEADLINE))
    assert report.steps[0][1] is StepOutcome.UNKNOWN
    assert journal.order == ["begin:CANCEL_ENTRY:BTCUSDT", "finish:CANCEL_ENTRY:BTCUSDT"]


def test_rc_e01_protect_all_never_invents_a_stop_level() -> None:
    account = FakeAccount(
        positions=[
            position("BTCUSDT", "900", verified=False),
            position("ETHUSDT", "400", verified=False),
            position("SOLUSDT", "100", verified=True),
        ]
    )
    levels = {(USD_M, "BTCUSDT"): Decimal(61000)}
    report = asyncio.run(
        _procedures(account).protect_all(RUN, stop_levels=levels, deadline_ns=DEADLINE)
    )
    assert account.calls == [
        ("protect:61000:LONG", "BTCUSDT", None),
        ("close:emg:LONG", "ETHUSDT", None),
    ]
    assert report.kept_protected == ((USD_M, "SOLUSDT"),)
    without_db = FakeAccount(positions=[position("BTCUSDT", "900", verified=False)])
    asyncio.run(_procedures(without_db).protect_all(RUN, stop_levels=None, deadline_ns=DEADLINE))
    assert without_db.calls == [("close:emg:LONG", "BTCUSDT", None)]


def test_malformed_listing_and_bounds_are_refused() -> None:
    with pytest.raises(EmergencyError):
        ListedOrder(segment=USD_M, symbol="", order_id="1", client_id=None, store=OrderKind.ORDER)
    with pytest.raises(EmergencyError):
        ListedOrder(
            segment="USD_M",  # type: ignore[arg-type]
            symbol="BTCUSDT",
            order_id="1",
            client_id=None,
            store=OrderKind.ORDER,
        )
    with pytest.raises(EmergencyError):
        position("BTCUSDT", "-1", verified=True)
    with pytest.raises(EmergencyError):
        EmergencyProcedures(
            reads=FakeAccount(),
            actions=FakeAccount(),
            journal=FakeStepJournal(),
            stopper=FakeStopper(),
            flat_reads=0,
            max_close_attempts=1,
        )
    with pytest.raises(EmergencyError):
        RunRef(run_id="", actor="HUMAN")
