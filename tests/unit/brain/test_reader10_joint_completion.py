"""One actual Cycle/Runtime/Pool/reopen path over public synthetic escaped DATA.

The existing STATUS/account fixture owns its measured unit-file mechanics.
No native runner, real charter custody, provider call or trading effect is proved.
"""

from __future__ import annotations

import asyncio
import hashlib
from dataclasses import replace
from typing import TYPE_CHECKING

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.brain import pack_builders as packs
from tests.unit.brain import record_builders as old
from tests.unit.brain.test_budget import P
from tests.unit.brain.test_hb1_malformed_escape import PUBLIC_CANARIES, escaped_document
from tests.unit.brain.test_reader10_consumer_closure import engine_of, snapshots
from tests.unit.brain.test_runtime import Channel, owner
from tests.unit.service import brain_status_fixture as status_data
from tests.unit.service.brain_status_fixture import owned_status_files as owned_status_files  # noqa: PLC0414 -- Actual opt-in synthetic unit file custody.
from trader.agent.brain.journal import BrainJournal
from trader.agent.brain.pool import ForecastPool
from trader.agent.brain.providers_state import provider_state_digest
from trader.agent.brain.runtime import BrainJob, CoreInvocationProducer
from trader_domain import brain_records as r
from trader_domain.brain_invocation import InvocationIntent
from trader_domain.brain_wire import (
    BrainCallRequest,
    BrainInvocationV1,
    BrainInvocationV2,
    BrainReason,
    CallPurpose,
)
from trader_domain.canonical_json import canonical_bytes, canonical_sha256
from trader_domain.clock import ManualClock

if TYPE_CHECKING:
    from pathlib import Path

WAIT_S = FUNCTIONAL_JOURNAL_WAIT_MS / 1000


def test_actual_escaped_output_keeps_one_terminal_cycle_through_reopen(  # noqa: PLR0915 -- One original call's actual producer and durable recovery witness.
    tmp_path: Path, owned_status_files: Path
) -> None:
    async def run() -> None:  # noqa: PLR0915 -- Preserve one call's complete owned lifetime and immutable journal identity.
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
                probe = await asyncio.wait_for(channel.sent.get(), WAIT_S)
                assert isinstance(probe.body, BrainInvocationV1)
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
                    assert context.expected_charter_sha256 == debit.record.charter_sha256
                    started = next(
                        e for e in journal.replay() if e.record_hash == context.scope_record_hash
                    )
                    assert isinstance(started.record, r.CycleStartedRecordV2)
                    invoked = next(
                        e.record
                        for e in journal.replay()
                        if isinstance(e.record, r.AiInvocationRecordV3)
                        and e.record.request_id == request.request_id
                    )
                    assert invoked.context == context
                    text = escaped_document(PUBLIC_CANARIES[-1], "unterminated_string")
                    native = connected.answer(
                        clock,
                        BrainJob(P, request, None, None, 0, 0, pack, None),
                        output_json=text,
                        output_sha256=hashlib.sha256(text.encode("ascii")).hexdigest(),
                    )
                    receipt = runtime.receive(connected.session, native)
                    assert receipt is not None
                    assert receipt.result == native
                    completed = next(
                        e for e in journal.replay() if e.record_hash == receipt.journal_hash
                    )
                    assert isinstance(completed.record, r.AiCallRecordV4)
                    row = completed.record
                    assert row.dispatch == debit.record
                    assert row.dispatch_record_hash == debit.record_hash
                    assert row.output_sha256 == native.output_sha256
                    assert row.native_result_sha256 == canonical_sha256(
                        native.model_dump(mode="python")
                    )
                    assert row.security_code == "SECRET_IN_OUTPUT"
                    assert "result" not in row.body()
                    assert "check_message" not in row.body()
                    result = await asyncio.wait_for(task, WAIT_S)
                    assert result.state == "COMPLETE"
                    assert not result.prediction_ids
                    finished = next(
                        e
                        for e in journal.replay()
                        if isinstance(e.record, r.CycleFinishedRecord)
                        and e.record.cycle_id == request.cycle_id
                    )
                    assert isinstance(finished.record, r.CycleFinishedRecord)
                    assert finished.record.started_record_hash == started.record_hash
                    assert len(finished.record.requests) == 1
                    outcome = finished.record.requests[0]
                    assert outcome.state is r.CycleRequestState.RESULT_RECORDED
                    assert outcome.result_record_hash == completed.record_hash
                    assert outcome.reason_code == BrainReason.INVALID_OUTPUT.value
                    assert pool.last_refusal is None
                    assert not any(
                        isinstance(e.record, r.PredictionRecord) for e in journal.replay()
                    )
                    debits = [
                        e.record
                        for e in journal.replay()
                        if isinstance(e.record, r.AiDispatchRecord)
                    ]
                    assert len(debits) == 2
                    assert sum(d.purpose is CallPurpose.DECISION for d in debits) == 1
                    assert runtime.budget.view(P).hour == 2
                    assert runtime.budget.view(P).in_flight == 0
                    assert channel.sent.empty()
                    physical = b"".join(
                        p.read_bytes() for p in sorted(directory.glob("brain-*.jsonl"))
                    )
                    assert physical
                    assert canonical_bytes(text) not in physical
                    before = journal.replay()
                    engine.recover()
                    assert journal.replay() == before
                finally:
                    await engine.close()
        with BrainJournal.open(directory, clock, state_digest=provider_state_digest) as restored:
            runtime = owner(restored, clock, charter=True)
            pool = ForecastPool(
                restored, clock, load_pack=lambda _digest: pack, minimum_ok=lambda: 1
            )
            engine = engine_of(runtime, pack, pool)
            before = restored.replay()
            try:
                engine.recover()
                assert restored.replay() == before
                assert completed.record_hash in {e.record_hash for e in before}
                assert finished.record_hash in {e.record_hash for e in before}
                assert runtime.budget.view(P).hour == 2
                assert runtime.budget.view(P).in_flight == 0
                assert runtime.forecast_routes() == ()
            finally:
                await engine.close()
                await runtime.close()

    asyncio.run(run())
