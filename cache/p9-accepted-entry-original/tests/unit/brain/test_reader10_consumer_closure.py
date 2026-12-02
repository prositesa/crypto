"""Real Runtime/Cycle completions, plus explicitly external V3 recovery DATA.

STATUS, HUMAN account setup, nonce and dispatch/result hashes below come from
their actual Core owners over declared unit ports. No native runner, paid call,
production charter or ordinary V3 writer authority is supplied by these tests.
"""

from __future__ import annotations

import asyncio
import hashlib
from dataclasses import replace
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.brain import pack_builders as packs
from tests.unit.brain import record_builders as old
from tests.unit.brain.discussion_builders import calibration as calibration_data
from tests.unit.brain.discussion_builders import weights
from tests.unit.brain.test_budget import P
from tests.unit.brain.test_cycle import policy, prepare
from tests.unit.brain.test_reader10_union import ordinary_samples
from tests.unit.brain.test_runtime import Channel, owner
from tests.unit.service import brain_status_fixture as status_data
from tests.unit.service.brain_status_fixture import owned_status_files as owned_status_files  # noqa: PLC0414 -- Actual opt-in unit file custody.
from trader.agent.brain.cycle import BrainCycleEngine
from trader.agent.brain.journal import BrainJournal
from trader.agent.brain.pack import PackBuild
from trader.agent.brain.pool import ForecastPool
from trader.agent.brain.providers_state import provider_state_digest
from trader.agent.brain.runtime import BrainJob, BrainRuntime, CoreInvocationProducer
from trader_domain import brain_records as r
from trader_domain.brain_calibration import CalibrationSnapshot
from trader_domain.brain_catalog import Role
from trader_domain.brain_invocation import InvocationIntent
from trader_domain.brain_outputs import ForecastV1
from trader_domain.brain_weights import WeightSnapshot
from trader_domain.brain_wire import BrainCallRequest, BrainInvocationV1, BrainInvocationV2
from trader_domain.canonical_json import canonical_bytes
from trader_domain.clock import NS_PER_S, ManualClock

if TYPE_CHECKING:
    from pathlib import Path

    from trader_domain.brain_pack import EvidencePack

WAIT_S = FUNCTIONAL_JOURNAL_WAIT_MS / 1000


def snapshots(journal: BrainJournal) -> None:
    """Declared learning snapshot DATA; no learned/native calibration claim."""
    weight_fields = weights().model_dump(mode="python")
    weight_fields["members"] = tuple(
        {**row.model_dump(mode="python"), "model_id": old.MODEL} for row in weights().members
    )
    weight = WeightSnapshot.model_validate(weight_fields, strict=True)
    calibration_fields = calibration_data().model_dump(mode="python")
    calibration_fields["cells"] = tuple(
        {
            **row.model_dump(mode="python"),
            "cell": {**row.cell.model_dump(mode="python"), "model_id": old.MODEL},
        }
        for row in calibration_data().cells
    )
    calibration = CalibrationSnapshot.model_validate(calibration_fields, strict=True)
    journal.append(
        r.WeightSnapshotRecord(
            at_utc_ns=old.AT_NS, snapshot=weight, snapshot_sha256=weight.sha256()
        )
    )
    journal.append(
        r.CalibrationSnapshotRecord(
            at_utc_ns=old.AT_NS, snapshot=calibration, snapshot_sha256=calibration.sha256()
        )
    )


def engine_of(
    runtime: BrainRuntime, pack: EvidencePack, pool: ForecastPool | None = None
) -> BrainCycleEngine:
    return BrainCycleEngine(
        runtime,
        runtime.clock,
        build_pack=lambda _cut, _symbols: PackBuild(pack, ()),
        exchange_ms=lambda: pack.as_of_exch_ms,
        policy=lambda: replace(policy(), horizons_s=(3600,)),
        prepare=prepare,
        pool=pool,
    )


@pytest.mark.parametrize("secret", [False, True])
def test_actual_runtime_completion_is_terminal_for_cycle_pool_and_restart(  # noqa: PLR0915 -- One original dispatch/completion/reopen lifetime witness.
    tmp_path: Path, owned_status_files: Path, secret: bool
) -> None:
    async def run() -> None:  # noqa: PLR0915 -- Keep the same original call and journal through its owned cleanup/reopen.
        clock = ManualClock(old.AT_NS)
        directory = tmp_path / "journal"
        directory.mkdir(mode=0o700)
        pack = packs.evidence_pack(as_of_ms=packs.AS_OF_MS + 20_000)
        with BrainJournal.open(directory, clock, state_digest=provider_state_digest) as journal:
            snapshots(journal)
            runtime = owner(journal, clock, charter=True)
            async with status_data.owned_runtime(runtime, owned_status_files, tmp_path) as status:
                runtime.bind_invocations(
                    CoreInvocationProducer(journal, clock, publisher=status.publisher)
                )
                channel = Channel(journal)
                connected = await status.connect(channel)
                await runtime.start()
                canary = replace(connected.probe(clock), invocation=InvocationIntent.probe())
                ready = runtime.submit(canary)
                probe_frame = await asyncio.wait_for(channel.sent.get(), WAIT_S)
                assert isinstance(probe_frame.body, BrainInvocationV1)
                runtime.receive(connected.session, connected.answer(clock, canary))
                await asyncio.wait_for(ready, WAIT_S)
                assert len(runtime.forecast_routes()) == 1
                pool = ForecastPool(
                    journal, clock, load_pack=lambda _digest: pack, minimum_ok=lambda: 1
                )
                engine = engine_of(runtime, pack, pool)
                task = asyncio.create_task(engine.run_boundary(packs.AS_OF_MS))
                try:
                    frame = await asyncio.wait_for(channel.sent.get(), WAIT_S)
                    assert isinstance(frame.body, BrainInvocationV2)
                    request, context = frame.body.request, frame.body.context
                    assert isinstance(request, BrainCallRequest)
                    assert context.start_nonce == connected.session.hello.start_nonce
                    debit = next(
                        e for e in journal.replay() if e.record_hash == context.dispatch_record_hash
                    )
                    assert isinstance(debit.record, r.AiDispatchRecord)
                    assert debit.record.request_id == request.request_id
                    assert context.expected_charter_sha256 == debit.record.charter_sha256
                    invoked = next(
                        e.record
                        for e in journal.replay()
                        if isinstance(e.record, r.AiInvocationRecordV3)
                        and e.record.context == context
                    )
                    assert invoked.context.scope_record_hash == context.scope_record_hash
                    job = BrainJob(P, request, None, None, 0, 0, pack, None)
                    document = packs.forecast_answer(pack)
                    if secret:
                        document["provider_note"] = "tvk1.union-public-synthetic"
                    text = canonical_bytes(document).decode("ascii")
                    receipt = runtime.receive(
                        connected.session,
                        connected.answer(
                            clock,
                            job,
                            output_json=text,
                            output_sha256=hashlib.sha256(text.encode("ascii")).hexdigest(),
                        ),
                    )
                    assert receipt is not None
                    actual = next(
                        e for e in journal.replay() if e.record_hash == receipt.journal_hash
                    )
                    assert isinstance(actual.record, r.AiCallRecordV4 if secret else r.AiCallRecord)
                    if isinstance(actual.record, r.AiCallRecordV4):
                        assert actual.record.dispatch == debit.record
                        assert actual.record.dispatch_record_hash == debit.record_hash
                    result = await asyncio.wait_for(task, WAIT_S)
                    assert result.state == "COMPLETE"
                    terminal = next(
                        e.record
                        for e in journal.replay()
                        if isinstance(e.record, r.CycleFinishedRecord)
                        and e.record.cycle_id == request.cycle_id
                    )
                    assert len(terminal.requests) == 1
                    assert terminal.requests[0].state is r.CycleRequestState.RESULT_RECORDED
                    assert terminal.requests[0].result_record_hash == actual.record_hash
                    assert len(result.prediction_ids) == (0 if secret else 2)
                    assert pool.last_refusal is None
                    assert runtime.budget.view(P).hour == 2
                    assert runtime.budget.view(P).in_flight == 0
                    assert channel.sent.empty()
                    before = journal.replay()
                    engine.recover()
                    assert journal.replay() == before
                finally:
                    await engine.close()
        with BrainJournal.open(directory, clock, state_digest=provider_state_digest) as restored:
            runtime = owner(restored, clock, charter=True)
            replay_pool = ForecastPool(
                restored, clock, load_pack=lambda _digest: pack, minimum_ok=lambda: 1
            )
            engine = engine_of(runtime, pack, replay_pool)
            before = restored.replay()
            try:
                engine.recover()
                assert restored.replay() == before
                assert runtime.budget.view(P).hour == 2
                assert runtime.budget.view(P).in_flight == 0
                assert runtime.forecast_routes() == ()
            finally:
                await engine.close()
                await runtime.close()

    asyncio.run(run())


def timed_history(journal: BrainJournal, *, closed: bool, corrupt: bool = False) -> str:
    """Strict external V3 DATA installed through real journal append, not a producer proof."""
    samples = old.sample_records()
    given = ordinary_samples(samples)
    pack = packs.evidence_pack()
    start_template = given[r.RecordKind.CYCLE_STARTED, 3]
    assert isinstance(start_template, r.CycleStartedRecordV3)
    plan_template = given[r.RecordKind.AI_CALL_PLANNED, 1]
    assert isinstance(plan_template, r.AiCallPlannedRecord)
    original_policy = r.CyclePolicySnapshotV1.model_validate(
        {**start_template.original_cycle_policy.model_dump(mode="python"), "horizons_s": (3600,)},
        strict=True,
    )
    start = r.CycleStartedRecordV3.model_validate(
        {
            **start_template.body(),
            "providers": (plan_template.provider_id,) if closed else start_template.providers,
            "horizons_s": (3600,),
            "original_cycle_policy": original_policy,
        },
        strict=True,
    )
    snapshots(journal)
    opened = journal.append(start)
    if not closed:
        return start.cycle_id
    plan = r.AiCallPlannedRecord.model_validate(
        {**plan_template.body(), "started_record_hash": opened.record_hash}, strict=True
    )
    planned = journal.append(plan)
    debit_template = given[r.RecordKind.AI_DISPATCH, 3]
    assert isinstance(debit_template, r.AiDispatchRecordV3)
    debit = r.AiDispatchRecordV3.model_validate(
        {
            **debit_template.body(),
            "prompt_sha256": plan.prompt_sha256,
            "deadline_utc_ns": plan.request.deadline_utc_ns,
            "planned_record_hash": planned.record_hash,
        },
        strict=True,
    )
    dispatched = journal.append(debit)
    call_template = given[r.RecordKind.AI_CALL, 3]
    assert isinstance(call_template, r.AiCallRecordV3)
    native = call_template.result.model_dump(mode="python")
    native.update(started_utc_ns=old.AT_NS, received_utc_ns=old.AT_NS, latency_ms=0)
    call = r.AiCallRecordV3.model_validate(
        {
            **call_template.body(),
            "prompt_sha256": plan.prompt_sha256,
            "deadline_utc_ns": plan.request.deadline_utc_ns,
            "result": native,
            "dispatch_record_hash": old.OTHER_SHA if corrupt else dispatched.record_hash,
        },
        strict=True,
    )
    completed = journal.append(call)
    assert call.result.output_json is not None
    answer = ForecastV1.model_validate_json(call.result.output_json)
    assert call.received.exchange_ms is not None
    scope = r.ForecastCall(
        start.cycle_id,
        call.request_id,
        debit.provider_id,
        debit.account_id,
        debit.model_id,
        Role.FORECASTER,
        pack.pack_ref,
        pack.as_of_exch_ms,
        call.received.exchange_ms,
    )
    predictions = [
        journal.append(r.PredictionRecord.of_row(row, scope, at_utc_ns=old.AT_NS)).record
        for row in answer.forecasts
    ]
    journal.append(
        r.CycleFinishedRecord(
            at_utc_ns=old.AT_NS,
            cycle_id=start.cycle_id,
            started_record_hash=opened.record_hash,
            pack_sha256=pack.content_sha256(),
            state=r.CycleFinishState.COMPLETE,
            requests=(
                r.CycleRequestFinish(
                    provider_id=debit.provider_id,
                    request_id=call.request_id,
                    attempt=0,
                    state=r.CycleRequestState.RESULT_RECORDED,
                    result_record_hash=completed.record_hash,
                    reason_code=None,
                ),
            ),
            prediction_ids=tuple(
                sorted(
                    row.prediction_id for row in predictions if isinstance(row, r.PredictionRecord)
                )
            ),
        )
    )
    return start.cycle_id


def test_real_reopen_recovers_an_open_v3_cycle_once_without_dispatch(tmp_path: Path) -> None:
    async def run() -> None:
        clock = ManualClock(old.AT_NS, NS_PER_S)
        with BrainJournal.open(tmp_path, clock, state_digest=provider_state_digest) as journal:
            cycle = timed_history(journal, closed=False)
        with BrainJournal.open(tmp_path, clock, state_digest=provider_state_digest) as restored:
            runtime = owner(restored, clock, charter=True)
            engine = engine_of(runtime, packs.evidence_pack())
            try:
                engine.recover()
                aborted = [
                    e.record
                    for e in restored.replay()
                    if isinstance(e.record, r.CycleAbortedRecord)
                ]
                assert len(aborted) == 1
                assert aborted[0].cycle_id == cycle
                assert aborted[0].reason is r.AbortReason.CRASH
                before = restored.replay()
                engine.recover()
                assert restored.replay() == before
                assert not any(isinstance(e.record, r.AiDispatchRecordV3) for e in before)
            finally:
                await engine.close()
                await runtime.close()

    asyncio.run(run())


@pytest.mark.parametrize("corrupt", [False, True])
def test_real_reopen_reads_closed_v3_history_with_exact_original_hash_join(
    tmp_path: Path, corrupt: bool
) -> None:
    clock = ManualClock(old.AT_NS, NS_PER_S)
    with BrainJournal.open(tmp_path, clock, state_digest=provider_state_digest) as journal:
        cycle = timed_history(journal, closed=True, corrupt=corrupt)
    with BrainJournal.open(tmp_path, clock, state_digest=provider_state_digest) as restored:
        pool = ForecastPool(
            restored, clock, load_pack=lambda _digest: packs.evidence_pack(), minimum_ok=lambda: 1
        )
        before = restored.replay()
        result = pool.persist(cycle)
        if corrupt:
            assert result.reason == "POOL_CALL_BINDING_REFUSED"
            assert not result.record_hashes
            assert restored.replay() == before
        else:
            assert result.reason is None
            assert len(result.record_hashes) == 2
            once = restored.replay()
            assert pool.persist(cycle).record_hashes == result.record_hashes
            assert restored.replay() == once

            async def recover() -> None:
                runtime = owner(restored, clock, charter=True)
                engine = engine_of(runtime, packs.evidence_pack(), pool)
                try:
                    engine.recover()
                    assert restored.replay() == once
                finally:
                    await engine.close()
                    await runtime.close()

            asyncio.run(recover())
