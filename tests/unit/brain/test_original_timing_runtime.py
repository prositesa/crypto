"""Actual queue/debit/result/journal with declared timing DATA; no native authority."""

from __future__ import annotations

import asyncio
import hashlib
import json
from contextlib import asynccontextmanager, suppress
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.brain import pack_builders as packs
from tests.unit.brain import record_builders as old
from tests.unit.brain.test_budget import P, policy
from tests.unit.brain.test_runtime import TREE
from tests.unit.service import brain_status_fixture as status_data
from tests.unit.service.brain_status_fixture import owned_status_files as owned_status_files  # noqa: PLC0414 -- Existing opt-in real-file custody setup.
from trader.agent.brain.journal import BrainJournal
from trader.agent.brain.prompts import CompiledBrainCall, compile_forecast_call
from trader.agent.brain.providers_state import provider_state_digest
from trader.agent.brain.runtime import (
    BrainJob,
    BrainRuntime,
    CoreInvocationProducer,
    RuntimeRefusedError,
)
from trader.agent.brain.timing import deadline_at_exchange, deadline_within
from trader.config.secret_scan import brain_output_has_secret, looks_like_prompt_secret
from trader_domain.brain_context import prepare_grounded_context
from trader_domain.brain_invocation import (
    CALL_EXPORT_MAX_LIFETIME_NS,
    InvocationIntent,
    read_call_export,
)
from trader_domain.brain_outputs import Abstain, Parsed, SchemaMode
from trader_domain.brain_records import (
    AiCallPlannedRecord,
    AiCallRecordV3,
    AiDispatchRecord,
    AiDispatchRecordV3,
    AiInvocationRecordV3,
    CheckStatus,
    CyclePolicySnapshotV1,
    CycleStartedRecordV3,
    ExchangeTimingV1,
)
from trader_domain.brain_specs import CLAUDE_SPEC
from trader_domain.brain_wire import (
    BrainCallRequest,
    BrainInvocationV2,
    BrainReason,
    LinkFrame,
    LinkVerb,
    raw_call_bytes,
    request_sha256,
)
from trader_domain.clock import (
    NS_PER_MS,
    ClockOffsetPolicy,
    ClockOffsetSnapshot,
    ManualClock,
    OffsetSample,
)
from trader_domain.clock_service import OwnedExchangeObservation
from trader_domain.venues import VenueId

if TYPE_CHECKING:
    from collections.abc import AsyncIterator
    from pathlib import Path

WAIT_S = FUNCTIONAL_JOURNAL_WAIT_MS / 1000


@dataclass
class Observations:
    clock: ManualClock
    offset_ns: int = 0
    unavailable: bool = False

    def observe(self) -> OwnedExchangeObservation:
        utc, mono = self.clock.now_utc_ns(), self.clock.monotonic_ns()
        sample = OffsetSample(self.offset_ns, 0, 0, utc, mono, (utc + self.offset_ns) // NS_PER_MS)
        snapshot = ClockOffsetSnapshot(
            policy=ClockOffsetPolicy(),
            samples=() if self.unavailable else (sample,),
            invalidated=self.unavailable,
        )
        return OwnedExchangeObservation(
            VenueId.BINANCE, snapshot.project(host_utc_ns=utc, monotonic_ns=mono)
        )


class Channel:
    def __init__(self, journal: BrainJournal) -> None:
        self.journal = journal
        self.sent: asyncio.Queue[LinkFrame] = asyncio.Queue()

    async def send(self, frame: LinkFrame) -> None:
        if frame.verb in {LinkVerb.PROBE_CANARY, LinkVerb.CALL_REQUEST}:
            assert isinstance(frame.body, BrainCallRequest)
            assert any(
                isinstance(entry.record, (AiDispatchRecord, AiDispatchRecordV3))
                and entry.record.request_id == frame.body.request_id
                for entry in self.journal.replay()
            )
        self.sent.put_nowait(frame)


async def frame_before_terminal[T](
    sent: asyncio.Queue[LinkFrame], terminal: asyncio.Future[T]
) -> LinkFrame:
    """Retain a producer's first refusal and always retire this queue waiter."""
    waiting = asyncio.create_task(sent.get())
    try:
        done, _ = await asyncio.wait(
            (waiting, terminal), timeout=WAIT_S, return_when=asyncio.FIRST_COMPLETED
        )
        if terminal in done:
            outcome = terminal.result()
            pytest.fail(f"producer finished before its physical frame: {outcome!r}")
        assert waiting in done, "producer yielded neither a physical frame nor a terminal result"
        return waiting.result()
    finally:
        if not waiting.done():
            waiting.cancel()
            with suppress(asyncio.CancelledError):
                await waiting


@dataclass
class Rig:
    runtime: BrainRuntime
    journal: BrainJournal
    clock: ManualClock
    channel: Channel
    connected: status_data.CompletedData
    observations: Observations

    def compiled(self) -> tuple[CompiledBrainCall, BrainJob]:
        pack = packs.evidence_pack()
        route = self.runtime.forecast_routes()[0]
        origin = self.runtime.observe_timing()
        end = packs.AS_OF_MS + 630_000  # Actual declared unit policy below: offset30+duration600.
        deadline = deadline_at_exchange(origin, end)
        start = self.journal.append(
            CycleStartedRecordV3(
                at_utc_ns=self.clock.now_utc_ns(),
                cycle_id=packs.CYCLE,
                boundary_exch_ms=packs.AS_OF_MS,
                pack_sha256=pack.content_sha256(),
                pack_ref=pack.pack_ref,
                symbols=tuple(sorted(row.symbol for row in pack.symbols)),
                providers=(P,),
                horizons_s=(3600, 14400),
                pool_min_ok=1,
                started=origin,
                forecast_deadline=deadline,
                original_cycle_policy=CyclePolicySnapshotV1(
                    enabled=True,
                    symbols=tuple(sorted(row.symbol for row in pack.symbols)),
                    cycle_offset_s=30,
                    forecast_deadline_s=600,
                    horizons_s=(3600, 14400),
                    max_repair=1,
                ),
            )
        )
        compiled = compile_forecast_call(
            route, packs.CYCLE, pack, deadline.deadline_utc_ns, 0, None
        )
        plan = compiled.plan(
            provider_id=P,
            episode_id=None,
            symbol=None,
            round_no=0,
            attempt=0,
            started_record_hash=start.record_hash,
            episode_opened_record_hash=None,
            original_deadline=deadline,
            at_utc_ns=self.clock.now_utc_ns(),
        )
        return compiled, BrainJob(P, plan.request, None, None, 0, 0, pack, None, plan=plan)


@asynccontextmanager
async def ready(
    tmp_path: Path,
    context_root: Path,
    *,
    native_invocations: bool = False,
    clock: ManualClock | None = None,
) -> AsyncIterator[Rig]:
    clock = ManualClock(old.AT_NS) if clock is None else clock
    directory = tmp_path / "journal"
    directory.mkdir(mode=0o700)
    with BrainJournal.open(directory, clock, state_digest=provider_state_digest) as journal:
        runtime = BrainRuntime(
            journal,
            clock,
            policy(),
            {P: replace(CLAUDE_SPEC, tree_sha256=TREE)},
            {(P, "forecaster"): old.MODEL},
            prompt_guard=looks_like_prompt_secret,
            output_guard=brain_output_has_secret,
            charter_hash=lambda: "c" * 64,
        )
        observations = Observations(clock)
        runtime.bind_timing_observer(observations.observe)
        async with status_data.owned_runtime(runtime, context_root, tmp_path) as owner:
            if native_invocations:
                runtime.bind_invocations(
                    CoreInvocationProducer(journal, clock, publisher=owner.publisher)
                )
            channel = Channel(journal)
            connected = await owner.connect(channel)
            try:
                await runtime.start()
                probe = connected.probe(clock)
                if native_invocations:
                    probe = replace(probe, invocation=InvocationIntent.probe())
                future = runtime.submit(probe)
                await frame_before_terminal(channel.sent, future)
                receipt = runtime.receive(connected.session, connected.answer(clock, probe))
                assert receipt is await asyncio.wait_for(future, WAIT_S)
                yield Rig(runtime, journal, clock, channel, connected, observations)
            finally:
                await runtime.close()


@pytest.mark.parametrize("receipt", ["on_time", "late_exchange", "unavailable"])
def test_original_plan_debit_core_receipt_and_result_remain_one_durable_chain(
    tmp_path: Path, owned_status_files: Path, receipt: str
) -> None:
    async def run() -> None:
        async with ready(tmp_path, owned_status_files) as rig:
            _compiled, job = rig.compiled()
            future = rig.runtime.submit(job)
            planned = [e for e in rig.journal.replay() if isinstance(e.record, AiCallPlannedRecord)]
            assert len(planned) == 1  # Already fsynced before any event-loop admission.
            assert rig.runtime.budget.view(P).hour == 1
            await frame_before_terminal(rig.channel.sent, future)
            debit = next(
                e for e in rig.journal.replay() if isinstance(e.record, AiDispatchRecordV3)
            )
            assert isinstance(debit.record, AiDispatchRecordV3)
            assert debit.record.planned_record_hash == planned[0].record_hash
            assert job.plan is not None
            assert job.pack is not None
            if receipt == "late_exchange":
                rig.observations.offset_ns = (
                    job.plan.original_deadline.deadline_exch_ms * NS_PER_MS
                    - rig.clock.now_utc_ns()
                    + NS_PER_MS
                )
            rig.observations.unavailable = receipt == "unavailable"
            expected = rig.runtime.observe_timing()
            text = json.dumps(packs.forecast_answer(job.pack))
            native = rig.connected.answer(
                rig.clock,
                job,
                output_json=text,
                output_sha256=hashlib.sha256(text.encode()).hexdigest(),
            )
            answer = rig.runtime.receive(rig.connected.session, native)
            assert answer is await asyncio.wait_for(future, WAIT_S)
            assert answer is not None
            call = next(e for e in rig.journal.replay() if e.record_hash == answer.journal_hash)
            assert isinstance(call.record, AiCallRecordV3)
            assert call.record.dispatch_record_hash == debit.record_hash
            assert call.record.received == expected
            assert call.record.result == native
            if receipt == "on_time":
                assert isinstance(answer.parsed, Parsed)
            else:
                assert isinstance(answer.parsed, Abstain)
                expected_reason = (
                    BrainReason.LATE if receipt == "late_exchange" else BrainReason.STALE_RESPONSE
                )
                assert answer.parsed.reason is expected_reason
                assert call.record.check is CheckStatus.ABSTAIN
            assert rig.runtime.budget.view(P).hour == 2
            assert rig.runtime.budget.view(P).in_flight == 0
            with pytest.raises(RuntimeRefusedError, match="PLANNED_REQUEST_ALREADY_EXISTS"):
                rig.runtime.submit(job)

    asyncio.run(run())


def test_original_v3_dispatch_publishes_the_actual_native_call_export(  # noqa: PLR0915 -- Original assertions and real Cycle lifetime stay together.
    tmp_path: Path, owned_status_files: Path
) -> None:
    """Real journal/export mechanics over declared keyless unit DATA, not native custody."""
    from tests.unit.brain.test_original_window_consumers import _original_native_chain  # noqa: PLC0415 -- Avoid the existing fixture module's import cycle.
    from tests.unit.brain.test_original_window_producer import BracketClock, cycle  # noqa: PLC0415 -- Same original factory; no fabricated saved window.

    async def run() -> None:  # noqa: PLR0915 -- The same original journal/export assertions stay within their owned Cycle lifetime.
        async with ready(
            tmp_path, owned_status_files, native_invocations=True, clock=BracketClock(old.AT_NS)
        ) as rig:
            engine, _policy = cycle(rig)
            engine.bind_original_timing()
            task = asyncio.create_task(engine.run_boundary(packs.AS_OF_MS))
            try:
                frame = await frame_before_terminal(rig.channel.sent, task)
                assert frame.verb is LinkVerb.CALL_INVOKE_V2
                assert isinstance(frame.body, BrainInvocationV2)
                _start, original_plan, _window = _original_native_chain(rig, frame.body)
                pack = packs.evidence_pack()
                job = BrainJob(
                    P,
                    original_plan.request,
                    None,
                    None,
                    0,
                    0,
                    pack,
                    None,
                    InvocationIntent.forecast(),
                    plan=original_plan,
                )
                future = rig.runtime._pending[job.request.request_id].queued.future
                assert frame.body.request == job.request
                entries = rig.journal.replay()
                debit = next(
                    entry
                    for entry in entries
                    if isinstance(entry.record, AiDispatchRecordV3)
                    and entry.record.request_id == job.request.request_id
                )
                invocation = next(
                    entry
                    for entry in entries
                    if isinstance(entry.record, AiInvocationRecordV3)
                    and entry.record.request_id == job.request.request_id
                )
                assert isinstance(debit.record, AiDispatchRecordV3)
                assert isinstance(invocation.record, AiInvocationRecordV3)
                assert invocation.record.context == frame.body.context
                assert frame.body.context.dispatch_record_hash == debit.record_hash
                assert frame.body.context.expected_charter_sha256 == debit.record.charter_sha256
                assert job.plan is not None
                planned = next(
                    entry
                    for entry in entries
                    if entry.record_hash == debit.record.planned_record_hash
                )
                assert planned.record == job.plan
                assert entries.index(planned) < entries.index(debit) < entries.index(invocation)
                payload_sha = hashlib.sha256(raw_call_bytes(frame.body)).hexdigest()
                name = f"{frame.body.context.call_id}.{payload_sha}.json"
                raw = (owned_status_files / "calls" / name).read_bytes()
                document = read_call_export(raw)
                publication = rig.runtime._pending[job.request.request_id].publication
                assert publication is not None
                assert publication.context_ref == f"calls/{name}"
                assert publication.context_sha256 == hashlib.sha256(raw).hexdigest()
                assert (
                    document["call_payload_sha256"]
                    == publication.call_payload_sha256
                    == payload_sha
                )
                assert (
                    document["dispatch_record_hash"],
                    document["invocation_record_hash"],
                    document["request_sha256"],
                    document["start_nonce"],
                    document["runner_uid"],
                    document["provider_id"],
                    document["account_id"],
                ) == (
                    debit.record_hash,
                    invocation.record_hash,
                    request_sha256(job.request),
                    rig.connected.session.hello.start_nonce,
                    rig.connected.session.peer_uid,
                    job.provider_id.value,
                    job.request.account_id,
                )
                assert document["boot_id"] == publication.boot_id
                assert document["time_namespace"] == publication.time_namespace
                assert (
                    document["issued_mono_ns"]
                    == publication.issued_mono_ns
                    == rig.clock.monotonic_ns()
                )
                expected_cap = min(
                    CALL_EXPORT_MAX_LIFETIME_NS,
                    job.request.deadline_utc_ns - rig.clock.now_utc_ns(),
                )
                assert publication.expires_mono_ns == publication.issued_mono_ns + expected_cap
                assert document["expires_mono_ns"] == publication.expires_mono_ns
                assert job.pack is not None
                text = json.dumps(packs.forecast_answer(job.pack))
                result = rig.connected.answer(
                    rig.clock,
                    job,
                    output_json=text,
                    output_sha256=hashlib.sha256(text.encode()).hexdigest(),
                )
                receipt = rig.runtime.receive(rig.connected.session, result)
                assert receipt is await asyncio.wait_for(future, WAIT_S)
                assert receipt is not None
                assert isinstance(receipt.parsed, Parsed)
                assert rig.runtime.budget.view(P).hour == 2
                assert rig.runtime.budget.view(P).in_flight == 0
                assert (await asyncio.wait_for(task, WAIT_S)).state == "COMPLETE"
            finally:
                try:
                    if not task.done():
                        task.cancel()
                        with suppress(asyncio.CancelledError):
                            await task
                    else:
                        task.result()
                finally:
                    await engine.close()

    asyncio.run(run())


def test_prompt_guard_precedes_raw_plan_journal_append(
    tmp_path: Path, owned_status_files: Path
) -> None:
    async def run() -> None:
        async with ready(tmp_path, owned_status_files) as rig:
            compiled, job = rig.compiled()
            assert job.pack is not None
            assert job.plan is not None
            fields = job.request.model_dump(mode="python")
            fields["user_text"] += "\nSynthetic forbidden input: /data/vault/canary"
            request = BrainCallRequest.model_validate(fields, strict=True)
            altered = replace(
                compiled,
                prepared=prepare_grounded_context(
                    P,
                    request,
                    job.pack,
                    mode=SchemaMode.NATIVE,
                    symbol=None,
                ),
            )
            plan = altered.plan(
                provider_id=P,
                episode_id=None,
                symbol=None,
                round_no=0,
                attempt=0,
                started_record_hash=job.plan.started_record_hash,
                episode_opened_record_hash=None,
                original_deadline=job.plan.original_deadline,
                at_utc_ns=rig.clock.now_utc_ns(),
            )
            with pytest.raises(RuntimeRefusedError, match="PROMPT_REFUSED"):
                rig.runtime.submit(replace(job, request=request, plan=plan))
            assert not any(isinstance(e.record, AiCallPlannedRecord) for e in rig.journal.replay())
            assert all(b"/data/vault" not in e.line() for e in rig.journal.replay())
            assert rig.runtime.budget.view(P).hour == 1
            assert rig.channel.sent.empty()

    asyncio.run(run())


def test_deadline_projection_drops_no_submillisecond_time_and_never_renews() -> None:
    clock = ManualClock(old.AT_NS + 987_654)
    observations = Observations(clock, offset_ns=123_456)
    point = ExchangeTimingV1.from_owned(observations.observe())
    end = packs.AS_OF_MS + 630_000
    original = deadline_at_exchange(point, end)
    assert original.deadline_utc_ns + observations.offset_ns == end * NS_PER_MS
    earlier = deadline_within(original, end - 1000)
    assert earlier.origin == original.origin
    assert earlier.deadline_utc_ns == original.deadline_utc_ns - 1000 * NS_PER_MS
    with pytest.raises(ValueError, match="ORIGINAL_DEADLINE_EXTENSION_REFUSED"):
        deadline_within(original, end + 1)
