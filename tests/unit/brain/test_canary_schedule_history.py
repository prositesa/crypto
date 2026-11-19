"""Native original canary producers qualify sources; no fabricated accepted verdicts.

Wrong-scope jobs below are explicit DATA submitted through the original runtime.
Their genuine native result is a past fact, never provenance or restored Ready.
"""

import asyncio
from dataclasses import replace
from pathlib import Path

import pytest

from tests.unit.service import canary_status_fixture as data
from tests.unit.service import test_brain_canary_backoff as timers
from tests.unit.service import test_brain_canary_schedule as original_schedule
from tests.unit.service.brain_status_fixture import (
    owned_status_files as owned_status_files,  # noqa: PLC0414 -- Existing protected-file custody DATA.
)
from trader.agent.brain.canary_history import CanaryHistory
from trader.agent.brain.canary_schedule_history import CanaryScheduleHistory
from trader.agent.brain.journal import BrainJournal, JournalBrokenError
from trader.agent.brain.providers_state import provider_state_digest
from trader_domain.brain_canary_schedule import (
    IDLE_NS,
    CanaryTrigger,
    backoff_ns,
    scheduled_canary_scope_id_of,
)
from trader_domain.brain_catalog import Role
from trader_domain.brain_ids import request_id_of
from trader_domain.brain_records import (
    AiCallRecord,
    AiDispatchRecord,
    AiInvocationRecord,
    CanaryVerdict,
    CanaryVerdictRecordV1,
)
from trader_domain.brain_wire import BrainInvocationV1
from trader_domain.clock import ManualClock


def test_actual_scheduled_verdict_keeps_old_unknown_source_and_adds_native_prefix_proof(
    tmp_path: Path, owned_status_files: Path
) -> None:
    async def run() -> None:
        async with (
            data.rig(tmp_path, owned_status_files) as rig,
            timers.automatic(rig) as (owner, waiter),
        ):
            first = await timers.frame(rig)
            await timers.complete(rig, owner, first, correct=False)
            initial = CanaryScheduleHistory(rig.journal)
            assert len(initial.attempts) == 1
            due = initial.backoff(data.P)
            assert due is not None
            waiter.advance(backoff_ns(1))
            second = await timers.frame(rig)
            assert type(second.body) is BrainInvocationV1
            assert second.body.request.cycle_id == due.scope_id
            await timers.complete(rig, owner, second)
            timers.accounting(rig, 2)
            old = CanaryHistory(rig.journal).snapshot()
            assert len(old) == 2
            assert old[1].source is None
            projected = CanaryScheduleHistory(rig.journal)
            assert len(projected.attempts) == 2
            assert projected.attempts[1].source == projected.attempts[0].dispatch
            assert projected.attempts[1].fact == old[1]
            assert projected.backoff(data.P) is None
            for attempt in projected.attempts:
                assert attempt.fact is not None
                record = attempt.fact.entry.record
                assert type(record) is CanaryVerdictRecordV1
                assert record.dispatch_record_hash == attempt.dispatch.record_hash
                assert type(attempt.invocation.record) is AiInvocationRecord
                assert (
                    attempt.invocation.record.context.dispatch_record_hash
                    == attempt.dispatch.record_hash
                )
            assert projected.consumed(data.P, due.scope_id)

    asyncio.run(run())


@pytest.mark.parametrize("case", ["foreign", "accepted_parent", "early_backoff", "early_idle"])
def test_real_native_acceptance_of_unrecognized_or_ineligible_source_never_resets_chain(
    tmp_path: Path, owned_status_files: Path, case: str
) -> None:
    async def run() -> None:
        async with (
            data.rig(tmp_path, owned_status_files) as rig,
            timers.automatic(rig) as (owner, _waiter),
        ):
            sent = await timers.frame(rig)
            await timers.complete(rig, owner, sent, correct=case == "accepted_parent")
            original = owner._calls[data.P].job
            first_debit = next(
                e for e in rig.journal.replay() if type(e.record) is AiDispatchRecord
            )
            tag = CanaryTrigger.IDLE24H if case == "early_idle" else CanaryTrigger.BACKOFF
            source_hash = "0" * 64 if case == "foreign" else first_debit.record_hash
            if case == "early_idle":
                source_hash = [
                    entry.record_hash
                    for entry in rig.journal.replay()
                    if type(entry.record) is AiCallRecord
                ][-1]
            scope = scheduled_canary_scope_id_of(tag, source_hash)
            request = type(original.request).model_validate(
                {
                    **original.request.model_dump(mode="python"),
                    "cycle_id": scope,
                    "request_id": request_id_of(scope, Role.FORECASTER, data.P, 0),
                },
                strict=True,
            )
            # Explicit wrong source DATA, while actual old STATUS/model/producer
            # and native terminal/currentness behavior are unchanged.
            future = rig.runtime.submit(replace(original, request=request))
            malformed_source_frame = await timers.frame(rig)
            assert type(malformed_source_frame.body) is BrainInvocationV1
            answer = original_schedule._answer(rig, owner, malformed_source_frame)
            receipt = rig.runtime.receive(rig.session, answer)
            assert receipt is await future
            await timers.settled()
            timers.accounting(rig, 2)
            native = CanaryHistory(rig.journal).snapshot()
            assert len(native) == 2
            assert native[1].source is None
            verdict = native[1].entry.record
            assert type(verdict) is CanaryVerdictRecordV1
            assert verdict.verdict is CanaryVerdict.ACCEPTED_CURRENT
            projected = CanaryScheduleHistory(rig.journal)
            assert len(projected.attempts) == 1
            if case == "accepted_parent":
                assert projected.backoff(data.P) is None
            else:
                held = projected.backoff(data.P)
                assert held is not None
                assert held.source == first_debit
            assert rig.channel.sent.empty()

    asyncio.run(run())


def test_reopen_and_dayroll_reconstruct_scheduled_facts_without_new_calls_or_permission(
    tmp_path: Path, owned_status_files: Path
) -> None:
    async def run() -> tuple[str, str, int, ManualClock]:
        async with (
            data.rig(tmp_path, owned_status_files) as rig,
            timers.automatic(rig) as (owner, waiter),
        ):
            await timers.complete(rig, owner, await timers.frame(rig))
            waiter.advance(IDLE_NS)
            await timers.complete(rig, owner, await timers.frame(rig), correct=False)
            projected = CanaryScheduleHistory(rig.journal)
            assert len(projected.attempts) == 2
            due = projected.backoff(data.P)
            assert due is not None
            return rig.journal.tip, due.source.record_hash, due.due_utc_ns, rig.clock

    tip, source_hash, due, clock = asyncio.run(run())
    with BrainJournal.open(
        tmp_path / "journal", clock, state_digest=provider_state_digest
    ) as journal:
        before = journal.tip
        history = CanaryScheduleHistory(journal)
        source = history.backoff(data.P)
        assert source is not None
        assert source.source.record_hash == source_hash
        assert source.due_utc_ns == due
        assert journal.tip == before == tip
        assert len([e for e in journal.replay() if type(e.record) is AiDispatchRecord]) == 2
        assert len([e for e in journal.replay() if type(e.record) is AiCallRecord]) == 2
        assert not hasattr(history, "ready")
        assert not hasattr(history, "status")
    with pytest.raises(JournalBrokenError):
        CanaryScheduleHistory(journal)


def test_projection_rejects_foreign_or_closed_journal_without_repair(tmp_path: Path) -> None:
    with pytest.raises(JournalBrokenError):
        CanaryScheduleHistory(object())  # type: ignore[arg-type]
    clock = ManualClock(1_800_000_000_000_000_000)
    folder = tmp_path / "empty-native-journal"
    folder.mkdir(mode=0o700)
    with BrainJournal.open(folder, clock, state_digest=provider_state_digest) as journal:
        before = journal.tip
        projection = CanaryScheduleHistory(journal)
        assert projection.backoff(data.P) is None
        assert projection.idle(data.P, "acc_" + "0" * 26) is None
        assert not projection.attempts
        assert journal.tip == before
    with pytest.raises(JournalBrokenError):
        CanaryScheduleHistory(journal)


def test_canary_schedule_history_pins_its_subject_constants() -> None:
    assert CanaryTrigger.BACKOFF.value == "BACKOFF"
    assert CanaryTrigger.IDLE24H.value == "IDLE24H"
