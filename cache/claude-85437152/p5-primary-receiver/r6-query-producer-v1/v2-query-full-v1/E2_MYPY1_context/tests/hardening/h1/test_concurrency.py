"""P5 H1 concurrency: twenty identical intents, interleaved restarts, a manual and an AI racing.

Owner document: .cache/p5-design/PLAN.md H1 ("concurrency (20 identical intents, interleaved
restarts)"; "a manual and an AI intent racing on one symbol"). Written by an adversary who did
not write the engine.

The real ExecEngine, IntentIntake, dispatcher and E2 publisher over the E10 SimExchange and the
in-memory sink (tests/unit/execution/e11_support: MemoryJournal is the DbJournal CAS model that
survives a restart). Every race is deterministic: ``HoldingPlans`` holds the first submit between
its duplicate check and its TX1 while every other submit is scheduled, then lets it go. The
venue's request log is the oracle: one POST and one executed order per intent, never two orders
on one symbol from two owners.

The scenario functions (no fixture) are also the killers of tests/hardening/h1/test_mutations.py.
"""

import asyncio
from typing import Final

import pytest

from tests.hardening.h1.support import (
    YIELDS,
    HoldingPlans,
    RowOccupancy,
    ai_entry,
    exposures,
    posts,
    sim_rig,
    turns_until,
)
from tests.unit.execution.e11_support import AnsweringGate, sim_entry
from trader.execution.engine import ExecStatus, ExecutionReport
from trader.execution.intake import IntentIntake
from trader_domain.exec_ids import DispatchKey, DispatchPurpose
from trader_domain.risk_codes import RiskCode
from trader_domain.risk_intent import IntentOrigin, TradeIntent

COPIES: Final = 20
RESTARTS: Final = 5
SERIAL_TWENTY: Final = 7101
SERIAL_RESTARTS: Final = 7102
SERIAL_MANUAL: Final = 7103
SERIAL_AI: Final = 7104
SENT_STATUSES: Final = frozenset({ExecStatus.RECORDED, ExecStatus.UNKNOWN_OUTCOME})


def key_of(intent: TradeIntent) -> DispatchKey:
    return DispatchKey(intent.intent_id, DispatchPurpose.PRIMARY, 0, 0)


def _reports(results: list[ExecutionReport | BaseException]) -> list[ExecutionReport]:
    """Every result is a report: an exception (a journal conflict of a second TX1) is a lost
    duplicate guard, never an acceptable answer."""
    assert all(type(item) is ExecutionReport for item in results), results
    return [item for item in results if type(item) is ExecutionReport]


# --- twenty identical intents ------------------------------------------------------------


def twenty_identical_intents_in_flight_together() -> None:
    """Twenty submits of one intent while the first is between its duplicate check and TX1."""
    rig = sim_rig()
    intent = sim_entry(SERIAL_TWENTY)[0]
    engine = rig.engine()

    async def race() -> tuple[list[ExecutionReport | BaseException], HoldingPlans]:
        answered = await rig.intake.evaluate(intent, rig.occupancy.occupied(intent))
        assert answered.answer is not None
        plans = HoldingPlans(engine._plans)
        engine._plans = plans
        deadline = rig.deadline()
        tasks = [
            asyncio.create_task(engine.submit(intent, deadline_ns=deadline)) for _ in range(COPIES)
        ]
        await turns_until(plans.reached)
        for _ in range(YIELDS):
            await asyncio.sleep(0)
        plans.release.set()
        return list(await asyncio.gather(*tasks, return_exceptions=True)), plans

    results, plans = asyncio.run(race())
    reports = _reports(results)
    first = [report for report in reports if report.status is not ExecStatus.DUPLICATE]
    duplicates = [report for report in reports if report.status is ExecStatus.DUPLICATE]
    assert len(first) == 1
    assert first[0].status in SENT_STATUSES
    assert [report.code for report in duplicates] == [RiskCode.DUPLICATE_INTENT] * (COPIES - 1)
    record = rig.sink.record(key_of(intent))
    assert record is not None
    assert posts(rig.venue, record.client_id) == 1
    assert exposures(rig.venue, key_of(intent)) == 1
    assert len(rig.venue.log) == 1
    assert plans.calls == 1  # no duplicate reached the plan, TX1 or the venue
    assert rig.admission is not None
    assert rig.admission.admits == [intent.intent_id]


def test_twenty_identical_intents_in_flight_together_give_one_post() -> None:
    twenty_identical_intents_in_flight_together()


def twenty_identical_intents_across_interleaved_restarts() -> None:
    """Five engine instances over one sink (a supervisor restart keeps the kernel boot, a host
    reboot does not), four concurrent copies each, the restart scan before every first submit."""
    rig = sim_rig()
    intent = sim_entry(SERIAL_RESTARTS)[0]
    key = key_of(intent)
    reports: list[ExecutionReport] = []
    admits: list[str] = []
    o2: list[tuple[DispatchKey, str | None]] = []

    async def round_of(round_index: int) -> None:
        engine = rig.engine(reboot=round_index % 2 == 1)
        for report in await engine.resume():
            # A row that left CREATED stays SENT for reconciliation: never re-sent or O2'd here.
            assert report.status is not ExecStatus.NOT_SENT
        if round_index == 0:
            answered = await rig.intake.evaluate(intent, rig.occupancy.occupied(intent))
            assert answered.answer is not None
        plans = HoldingPlans(engine._plans)
        engine._plans = plans
        if round_index:
            plans.release.set()  # a later instance must never reach the plan at all
        deadline = rig.deadline()
        tasks = [
            asyncio.create_task(engine.submit(intent, deadline_ns=deadline))
            for _ in range(COPIES // RESTARTS)
        ]
        if not round_index:
            await turns_until(plans.reached)
            for _ in range(YIELDS):
                await asyncio.sleep(0)
            plans.release.set()
        reports.extend(_reports(list(await asyncio.gather(*tasks, return_exceptions=True))))
        assert rig.admission is not None
        assert rig.publisher is not None
        admits.extend(rig.admission.admits)
        o2.extend(rig.publisher.o2_states)

    for index in range(RESTARTS):
        asyncio.run(round_of(index))
    assert len(reports) == COPIES
    assert [report.status for report in reports[1:]] == [ExecStatus.DUPLICATE] * (COPIES - 1)
    assert reports[0].status in SENT_STATUSES
    record = rig.sink.record(key)
    assert record is not None
    assert posts(rig.venue, record.client_id) == 1
    assert exposures(rig.venue, key) == 1
    assert admits == [intent.intent_id]
    assert all(state == "CREATED" for _key, state in o2)


def test_twenty_identical_intents_across_interleaved_restarts_give_one_post() -> None:
    twenty_identical_intents_across_interleaved_restarts()


# --- a manual and an AI intent racing on one symbol -----------------------------------------


def manual_and_ai_racing(winner: IntentOrigin) -> None:
    """Both intents answered while the symbol is free, then submitted together: the winner is
    held before its TX1 while the loser runs. The loser is refused by ownership (the manual
    symbol lock, or one-way netting) with no row and no venue write."""
    manual = sim_entry(SERIAL_MANUAL)[0]
    ai, ai_approved, ai_answer = ai_entry(SERIAL_AI)
    assert manual.instrument_key == ai.instrument_key
    first, second = (manual, ai) if winner is IntentOrigin.MANUAL else (ai, manual)
    expected = (
        RiskCode.SYMBOL_LOCKED_MANUAL
        if winner is IntentOrigin.MANUAL
        else RiskCode.POSITION_CONFLICT
    )
    rig = sim_rig()
    rig.occupancy = RowOccupancy(rig.sink)
    rig.intake = IntentIntake(AnsweringGate({ai.intent_id: ai_answer}))
    engine = rig.engine()
    assert rig.admission is not None
    rig.admission.override[ai.intent_id] = ai_approved

    async def race() -> tuple[list[ExecutionReport | BaseException], HoldingPlans]:
        for intent in (first, second):
            answered = await rig.intake.evaluate(intent, rig.occupancy.occupied(intent))
            assert answered.answer is not None  # the symbol was free for both
        plans = HoldingPlans(engine._plans)
        engine._plans = plans
        deadline = rig.deadline()
        held = asyncio.create_task(engine.submit(first, deadline_ns=deadline))
        await turns_until(plans.reached)
        racing = asyncio.create_task(engine.submit(second, deadline_ns=deadline))
        for _ in range(YIELDS):
            await asyncio.sleep(0)
        plans.release.set()
        return list(await asyncio.gather(held, racing, return_exceptions=True)), plans

    results, plans = asyncio.run(race())
    won, lost = _reports(results)
    assert won.status in SENT_STATUSES
    assert (lost.status, lost.code) == (ExecStatus.REFUSED, expected)
    assert rig.sink.record(key_of(second)) is None
    winning = rig.sink.record(key_of(first))
    assert winning is not None
    assert winning.origin.value == winner.value
    assert posts(rig.venue, winning.client_id) == 1
    assert len(rig.venue.log) == 1  # one order on the symbol, from one owner
    assert plans.calls == 1
    assert rig.admission.admits == [first.intent_id]


@pytest.mark.parametrize("winner", [IntentOrigin.MANUAL, IntentOrigin.AI], ids=["manual", "ai"])
def test_a_manual_and_an_ai_intent_racing_on_one_symbol_give_one_order(
    winner: IntentOrigin,
) -> None:
    manual_and_ai_racing(winner)
