"""Real Core queue/journal/pack/cycle path with synthetic channels, no provider/auth proof."""

from __future__ import annotations

import asyncio
import hashlib
import json
from dataclasses import replace
from typing import TYPE_CHECKING

import pytest

from tests.unit.brain import pack_builders as packs
from tests.unit.brain import record_builders as old
from tests.unit.brain.test_budget import P
from tests.unit.brain.test_runtime import Channel, answer, owner, probe
from tests.unit.service import brain_status_fixture as status_data
from trader.agent.brain.cycle import BrainCycleEngine, CyclePolicy, CycleRefusedError
from trader.agent.brain.journal import BrainJournal
from trader.agent.brain.pack import PackBuild, PackSkip
from trader.agent.brain.providers_state import provider_state_digest
from trader.agent.brain.runtime import BrainJob, BrainRuntime, Session
from trader_domain.brain_catalog import Role
from trader_domain.brain_context import prepare_grounded_context
from trader_domain.brain_ids import request_id_of
from trader_domain.brain_outputs import SchemaMode
from trader_domain.brain_records import (
    AbortReason,
    AiCallRecord,
    AiDispatchRecord,
    CycleAbortedRecord,
    CycleFinishedRecord,
    CycleFinishState,
    CycleRequestFinish,
    CycleRequestState,
    CycleStartedRecord,
    PredictionRecord,
)
from trader_domain.brain_wire import BrainCallRequest
from trader_domain.clock import ManualClock

if TYPE_CHECKING:
    from pathlib import Path

    from trader.agent.brain.routing import ForecastRoute
    from trader_domain.brain_context import PreparedGroundedContext
    from trader_domain.brain_pack import EvidencePack


def policy() -> CyclePolicy:
    return CyclePolicy(
        enabled=True,
        symbols=("BTCUSDT", "ETHUSDT"),
        cycle_offset_s=20,
        forecast_deadline_s=300,
        horizons_s=(3600, 14400),
        max_repair=1,
    )


def prepare(
    route: ForecastRoute,
    cycle_id: str,
    pack: EvidencePack,
    deadline_utc_ns: int,
    attempt: int,
    repair_message: str | None,
) -> PreparedGroundedContext:
    assert attempt == 0
    assert repair_message is None
    native = packs.call_request(pack)
    fields = {name: getattr(native, name) for name in BrainCallRequest.model_fields}
    fields.update(
        deadline_utc_ns=deadline_utc_ns,
        account_id=route.account_id,
        model_id=route.model_id,
        cycle_id=cycle_id,
    )
    return prepare_grounded_context(
        route.provider_id,
        BrainCallRequest.model_validate(fields, strict=True),
        pack,
        mode=SchemaMode.NATIVE,
        symbol=None,
    )


async def activate_probe(
    runtime: BrainRuntime,
    channel: Channel,
    session: Session,
    clock: ManualClock,
    *,
    completed: status_data.CompletedData | None = None,
) -> None:
    await runtime.start()
    canary = probe(clock) if completed is None else completed.probe(clock)
    future = runtime.submit(canary)
    await asyncio.wait_for(channel.sent.get(), 1)
    runtime.receive(
        session, answer(clock, canary) if completed is None else completed.answer(clock, canary)
    )
    await future


@pytest.mark.parametrize("bad", ["offset", "deadline", "symbols", "horizons", "bool"])
def test_cycle_policy_rejects_native_invalid_inputs(bad: str) -> None:
    supplied = policy()
    field: str
    value: object
    if bad == "offset":
        field, value = "cycle_offset_s", 4
    elif bad == "deadline":
        field, value = "forecast_deadline_s", 601
    elif bad == "symbols":
        field, value = "symbols", ("BTCUSDT", "BTCUSDT")
    elif bad == "horizons":
        field, value = "horizons_s", (3600, 900)
    else:
        field, value = "enabled", 1
    object.__setattr__(supplied, field, value)
    with pytest.raises(CycleRefusedError):
        replace(supplied)


def test_cycle_forecast_uses_one_pack_actual_journal_consume_once_and_replay(
    tmp_path: Path,
) -> None:
    async def run() -> None:
        clock = ManualClock(old.AT_NS)
        directory = tmp_path / "journal"
        directory.mkdir(mode=0o700)
        with BrainJournal.open(directory, clock, state_digest=provider_state_digest) as journal:
            runtime = owner(journal, clock, charter=True)
            with pytest.MonkeyPatch.context() as patch:
                root = status_data.provision_owned_status_files(tmp_path, patch)
                async with status_data.owned_runtime(runtime, root, tmp_path) as owner_data:
                    channel = Channel(journal)
                    session, answer = (
                        (connected := await owner_data.connect(channel)).session,
                        connected.answer,
                    )
                    await activate_probe(runtime, channel, session, clock, completed=connected)
                    routes = runtime.forecast_routes()
                    assert len(routes) == 1
                    assert routes[0].provider_id is P
                    pack = packs.evidence_pack(as_of_ms=packs.AS_OF_MS + 20_000)
                    builds = []

                    def build(cut: int, symbols: tuple[str, ...]) -> PackBuild:
                        builds.append((cut, symbols))
                        return PackBuild(pack, ())

                    engine = BrainCycleEngine(
                        runtime,
                        clock,
                        build_pack=build,
                        exchange_ms=lambda: pack.as_of_exch_ms,
                        policy=policy,
                        prepare=prepare,
                    )
                    task = asyncio.create_task(engine.run_boundary(packs.AS_OF_MS))
                    frame = await asyncio.wait_for(channel.sent.get(), 1)
                    assert type(frame.body) is BrainCallRequest
                    job = BrainJob(P, frame.body, None, None, 0, 0, pack, None)
                    raw = json.dumps(packs.forecast_answer(pack))
                    receipt = runtime.receive(
                        session,
                        answer(
                            clock,
                            job,
                            output_json=raw,
                            output_sha256=hashlib.sha256(raw.encode()).hexdigest(),
                        ),
                    )
                    assert receipt is not None
                    result = await asyncio.wait_for(task, 1)
                    assert result.state == "COMPLETE"
                    assert len(result.prediction_ids) == 2
                    records = [entry.record for entry in journal.replay()]
                    terminal = records[-1]
                    assert type(terminal) is CycleFinishedRecord
                    assert terminal.state is CycleFinishState.COMPLETE
                    assert terminal.requests[0].result_record_hash == receipt.journal_hash
                    predictions = [r for r in records if type(r) is PredictionRecord]
                    assert len(predictions) == 2
                    assert {p.request_id for p in predictions} == {frame.body.request_id}
                    assert {p.pack_ref for p in predictions} == {pack.pack_ref}
                    assert len(builds) == 1
                    before = journal.replay()
                    assert (await engine.run_boundary(packs.AS_OF_MS)).state == "ALREADY_RECORDED"
                    assert journal.replay() == before
                    assert runtime.receive(session, answer(clock, job)) is None
                    assert (
                        not runtime.forecast_routes()
                    )  # durable DECISION cadence, not test READY.
                    engine.recover()
                    assert not any(type(e.record) is CycleAbortedRecord for e in journal.replay())
                    await engine.close()
                    await runtime.close()

    asyncio.run(run())


@pytest.mark.parametrize("missing", ["preparer", "charter", "canary", "horizon900"])
def test_missing_capabilities_never_fabricate_dispatch_or_provider_abstain(
    tmp_path: Path, missing: str
) -> None:
    async def run() -> None:
        clock = ManualClock(old.AT_NS)
        directory = tmp_path / "journal"
        directory.mkdir(mode=0o700)
        with BrainJournal.open(directory, clock, state_digest=provider_state_digest) as journal:
            runtime = owner(journal, clock, charter=missing != "charter")
            with pytest.MonkeyPatch.context() as patch:
                root = status_data.provision_owned_status_files(tmp_path, patch)
                async with status_data.owned_runtime(runtime, root, tmp_path) as owner_data:
                    channel = Channel(journal)
                    connected = await owner_data.connect(channel)
                    session = connected.session
                    answer = connected.answer
                    probe = connected.probe
                    await runtime.start()
                    if missing != "canary":
                        canary = probe(clock)
                        future = runtime.submit(canary)
                        await asyncio.wait_for(channel.sent.get(), 1)
                        runtime.receive(session, answer(clock, canary))
                        await future
                    baseline = journal.replay()
                    builds = []

                    def build(cut: int, _symbols: tuple[str, ...]) -> PackBuild:
                        builds.append(cut)
                        return PackBuild(None, (PackSkip("BTCUSDT", "MISSING"),))

                    selected = (
                        replace(policy(), horizons_s=(900,))
                        if missing == "horizon900"
                        else policy()
                    )
                    engine = BrainCycleEngine(
                        runtime,
                        clock,
                        build_pack=build,
                        exchange_ms=lambda: packs.AS_OF_MS,
                        policy=lambda: selected,
                        prepare=None if missing == "preparer" else prepare,
                    )
                    if missing == "horizon900":
                        with pytest.raises(CycleRefusedError, match="HORIZON_CAPABILITY"):
                            await engine.run_boundary(packs.AS_OF_MS)
                    else:
                        assert (
                            await engine.run_boundary(packs.AS_OF_MS)
                        ).state == "CAPABILITY_UNAVAILABLE"
                    assert not builds
                    assert channel.sent.empty()
                    assert not any(
                        type(e.record) in {AiCallRecord, AiDispatchRecord, PredictionRecord}
                        for e in journal.replay()[len(baseline) :]
                    )
                    await engine.close()
                    await runtime.close()

    asyncio.run(run())


def test_shutdown_joins_owned_requests_retains_uncertainty_without_refund(tmp_path: Path) -> None:
    async def run() -> None:
        clock = ManualClock(old.AT_NS)
        directory = tmp_path / "journal"
        directory.mkdir(mode=0o700)
        with BrainJournal.open(directory, clock, state_digest=provider_state_digest) as journal:
            runtime = owner(journal, clock, charter=True)
            with pytest.MonkeyPatch.context() as patch:
                root = status_data.provision_owned_status_files(tmp_path, patch)
                async with status_data.owned_runtime(runtime, root, tmp_path) as owner_data:
                    channel = Channel(journal)
                    connected = await owner_data.connect(channel)
                    session = connected.session
                    await activate_probe(runtime, channel, session, clock, completed=connected)
                    pack = packs.evidence_pack(as_of_ms=packs.AS_OF_MS + 20_000)
                    engine = BrainCycleEngine(
                        runtime,
                        clock,
                        build_pack=lambda _cut, _symbols: PackBuild(pack, ()),
                        exchange_ms=lambda: pack.as_of_exch_ms,
                        policy=policy,
                        prepare=prepare,
                    )
                    task = asyncio.create_task(engine.run_boundary(packs.AS_OF_MS))
                    await asyncio.wait_for(channel.sent.get(), 1)
                    await engine.close()
                    with pytest.raises(asyncio.CancelledError):
                        await task
                    terminal = journal.replay()[-1].record
                    assert type(terminal) is CycleFinishedRecord
                    assert terminal.state is CycleFinishState.INCOMPLETE
                    assert terminal.requests[0].state is CycleRequestState.DELIVERY_UNKNOWN
                    assert not terminal.prediction_ids
                    assert runtime.budget.view(P).hour == 2
                    assert not any(type(e.record) is PredictionRecord for e in journal.replay())
                    await runtime.close()

    asyncio.run(run())


def test_open_cycle_recovers_as_crash_without_repeating_a_call(tmp_path: Path) -> None:
    async def run() -> None:
        clock = ManualClock(old.AT_NS)
        with BrainJournal.open(tmp_path, clock, state_digest=provider_state_digest) as journal:
            runtime = owner(journal, clock)
            pack = packs.evidence_pack()
            journal.append(
                CycleStartedRecord(
                    at_utc_ns=clock.now_utc_ns(),
                    cycle_id=packs.CYCLE,
                    boundary_exch_ms=packs.AS_OF_MS,
                    pack_sha256=pack.content_sha256(),
                    pack_ref=pack.pack_ref,
                    symbols=("BTCUSDT", "ETHUSDT"),
                    providers=(P,),
                )
            )
            engine = BrainCycleEngine(
                runtime,
                clock,
                build_pack=lambda _c, _s: PackBuild(pack, ()),
                exchange_ms=lambda: packs.AS_OF_MS,
                policy=policy,
                prepare=None,
            )
            engine.recover()
            first = journal.replay()
            assert type(first[-1].record) is CycleAbortedRecord
            assert first[-1].record.reason is AbortReason.CRASH
            engine.recover()
            assert journal.replay() == first
            assert (await engine.run_boundary(packs.AS_OF_MS)).state == "ALREADY_RECORDED"
            assert not any(type(e.record) is AiDispatchRecord for e in journal.replay())
            await engine.close()
            await runtime.close()

    asyncio.run(run())


@pytest.mark.parametrize("tamper", ["start_hash", "pack", "result_hash"])
def test_replay_refuses_terminal_references_without_actual_bound_prefix(
    tmp_path: Path, tamper: str
) -> None:
    clock = ManualClock(old.AT_NS)
    with BrainJournal.open(tmp_path, clock, state_digest=provider_state_digest) as journal:
        runtime = owner(journal, clock)
        pack = packs.evidence_pack()
        start = journal.append(
            CycleStartedRecord(
                at_utc_ns=clock.now_utc_ns(),
                cycle_id=packs.CYCLE,
                boundary_exch_ms=packs.AS_OF_MS,
                pack_sha256=pack.content_sha256(),
                pack_ref=pack.pack_ref,
                symbols=("BTCUSDT", "ETHUSDT"),
                providers=(P,),
            )
        )
        outcome = CycleRequestFinish(
            provider_id=P,
            request_id=request_id_of(packs.CYCLE, Role.FORECASTER, P, 0),
            attempt=0,
            state=CycleRequestState.RESULT_RECORDED
            if tamper == "result_hash"
            else CycleRequestState.LOCAL_REFUSAL,
            result_record_hash="f" * 64 if tamper == "result_hash" else None,
            reason_code="CORE.REFUSED",
        )
        journal.append(
            CycleFinishedRecord(
                at_utc_ns=clock.now_utc_ns(),
                cycle_id=packs.CYCLE,
                started_record_hash="e" * 64 if tamper == "start_hash" else start.record_hash,
                pack_sha256="d" * 64 if tamper == "pack" else pack.content_sha256(),
                state=CycleFinishState.COMPLETE,
                requests=(outcome,),
                prediction_ids=(),
            )
        )
        engine = BrainCycleEngine(
            runtime,
            clock,
            build_pack=lambda _c, _s: PackBuild(pack, ()),
            exchange_ms=lambda: packs.AS_OF_MS,
            policy=policy,
            prepare=None,
        )
        before = journal.replay()
        with pytest.raises(CycleRefusedError, match="TERMINAL_BINDING"):
            engine.recover()
        assert journal.replay() == before


@pytest.mark.parametrize("delta", [19_999, 320_001])
def test_actual_cycle_exchange_window_refuses_before_or_after_deadline(
    tmp_path: Path, delta: int
) -> None:
    async def run() -> None:
        clock = ManualClock(old.AT_NS)
        directory = tmp_path / "journal"
        directory.mkdir(mode=0o700)
        with BrainJournal.open(directory, clock, state_digest=provider_state_digest) as journal:
            runtime = owner(journal, clock, charter=True)
            with pytest.MonkeyPatch.context() as patch:
                root = status_data.provision_owned_status_files(tmp_path, patch)
                async with status_data.owned_runtime(runtime, root, tmp_path) as owner_data:
                    channel = Channel(journal)
                    connected = await owner_data.connect(channel)
                    session = connected.session
                    await activate_probe(runtime, channel, session, clock, completed=connected)
                    assert runtime.forecast_routes()
                    builds = []

                    def build(cut: int, _symbols: tuple[str, ...]) -> PackBuild:
                        builds.append(cut)
                        return PackBuild(None, ())

                    engine = BrainCycleEngine(
                        runtime,
                        clock,
                        build_pack=build,
                        exchange_ms=lambda: packs.AS_OF_MS + delta,
                        policy=policy,
                        prepare=prepare,
                    )
                    before = journal.replay()
                    with pytest.raises(CycleRefusedError, match="EXCHANGE_WINDOW"):
                        await engine.run_boundary(packs.AS_OF_MS)
                    assert not builds
                    assert journal.replay() == before
                    assert channel.sent.empty()
                    await engine.close()
                    await runtime.close()

    asyncio.run(run())
