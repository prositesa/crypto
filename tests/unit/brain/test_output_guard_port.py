"""Same Core detector composition; actual journal/STATUS/invocation unit DATA.

No native UID, mount, provider, charter, clock or financial authority is claimed.
The callback is the existing detector, not a scanner copy or an allow-by-default
test port. Missing/broken composition retains uncertainty and prevents raw persistence.
"""

from __future__ import annotations

import asyncio
import hashlib
from dataclasses import replace
from typing import TYPE_CHECKING, cast

import pytest

from tests.unit.brain import pack_builders
from tests.unit.brain import record_builders as old
from tests.unit.brain.test_management_completion_io import expired_actual
from tests.unit.brain.test_management_completion_receipt import (
    bracket_clock_data as bracket_clock_data,  # noqa: PLC0414 -- Existing live bracket unit clock port.
)
from tests.unit.brain.test_management_runtime import WAIT_S, management_job, management_runtime
from tests.unit.brain.test_management_slot_publication import IdentityData
from tests.unit.brain.test_runtime import Channel, owner
from tests.unit.service import brain_status_fixture as status_data
from tests.unit.service.brain_status_fixture import (
    owned_status_files as owned_status_files,  # noqa: PLC0414 -- Existing actual-file DATA fixture.
)
from trader.agent.brain.journal import BrainJournal
from trader.agent.brain.management import ManagementReviewResults
from trader.agent.brain.providers_state import provider_state_digest
from trader.agent.brain.runtime import BrainJob, CoreInvocationProducer, RuntimeRefusedError
from trader.config.secret_scan import brain_output_has_secret
from trader.sys.service.brain_account_context import AccountContextPublisher
from trader_domain.brain_invocation import InvocationIntent
from trader_domain.brain_records import AiCallRecord, AiCallRecordV4, AiDispatchRecord
from trader_domain.brain_wire import BrainCallRequest, BrainInvocationV1, LinkVerb
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.clock import ManualClock

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

    from trader_domain.brain_invocation import InvocationPublication
    from trader_domain.brain_records import JournalEntry


@pytest.mark.parametrize("scope", ["probe", "entry", "management"])
def test_missing_guard_holds_before_original_queue_and_debit(
    tmp_path: Path, owned_status_files: Path, scope: str
) -> None:
    async def run() -> None:
        clock = ManualClock(old.AT_NS)
        directory = tmp_path / "journal"
        directory.mkdir(mode=0o700)
        with BrainJournal.open(directory, clock, state_digest=provider_state_digest) as journal:
            runtime = owner(journal, clock, output_guard=None)
            async with status_data.owned_runtime(runtime, owned_status_files, tmp_path) as supplied:
                runtime.bind_invocations(
                    CoreInvocationProducer(journal, clock, publisher=supplied.publisher)
                )
                channel = Channel(journal)
                connected = await supplied.connect(channel)
                await runtime.start()
                before = journal.replay()
                job = replace(connected.probe(clock), invocation=InvocationIntent.probe())
                if scope == "entry":
                    # Validated caller DATA only: no cycle/charter admission is
                    # claimed before this missing composition boundary.
                    pack = pack_builders.evidence_pack()
                    request = pack_builders.call_request(pack)
                    request = BrainCallRequest.model_validate(
                        {**request.model_dump(mode="python"), "account_id": connected.account},
                        strict=True,
                    )
                    job = BrainJob(job.provider_id, request, None, None, 0, 0, pack, None)
                elif scope == "management":
                    job = management_job(clock, connected.account)
                submit = (
                    runtime.submit_management_review_job
                    if scope == "management"
                    else runtime.submit
                )
                with pytest.raises(RuntimeRefusedError, match="OUTPUT_GUARD_UNAVAILABLE"):
                    submit(job)
                assert journal.replay() == before
                assert not runtime._queue
                assert not runtime._pending
                assert channel.sent.empty()
                assert runtime.forecast_routes() == ()
                assert not [e for e in before if isinstance(e.record, AiDispatchRecord)]

    asyncio.run(run())


def test_non_callable_output_guard_is_not_a_core_capability(tmp_path: Path) -> None:
    clock = ManualClock(old.AT_NS)
    tmp_path.chmod(0o700)
    with BrainJournal.open(tmp_path, clock, state_digest=provider_state_digest) as journal:
        before = journal.replay()
        with pytest.raises(RuntimeRefusedError, match="CORE_OWNER_REQUIRED"):
            owner(journal, clock, output_guard=cast("Callable[[str], bool]", object()))
        assert journal.replay() == before


@pytest.mark.parametrize("secret", [False, True])
def test_real_detector_callback_preserves_probe_completion_and_raw_free_refusal(
    tmp_path: Path, owned_status_files: Path, secret: bool
) -> None:
    async def run() -> None:
        clock = ManualClock(old.AT_NS)
        directory = tmp_path / "journal"
        directory.mkdir(mode=0o700)
        with BrainJournal.open(directory, clock, state_digest=provider_state_digest) as journal:
            runtime = owner(journal, clock)
            async with status_data.owned_runtime(runtime, owned_status_files, tmp_path) as supplied:
                runtime.bind_invocations(
                    CoreInvocationProducer(journal, clock, publisher=supplied.publisher)
                )
                channel = Channel(journal)
                connected = await supplied.connect(channel)
                await runtime.start()
                job = replace(connected.probe(clock), invocation=InvocationIntent.probe())
                future = runtime.submit(job)
                frame = await asyncio.wait_for(channel.sent.get(), WAIT_S)
                assert frame.verb is LinkVerb.CALL_INVOKE
                assert isinstance(frame.body, BrainInvocationV1)
                native = connected.answer(clock, job)
                token = "tvk1.output-guard-public-synthetic"
                if secret:
                    assert native.output_json is not None
                    document = loads_strict(native.output_json.encode("utf-8"))
                    assert isinstance(document, dict)
                    text = canonical_bytes({**document, "provider_note": token}).decode("ascii")
                    native = connected.answer(
                        clock,
                        job,
                        output_json=text,
                        output_sha256=hashlib.sha256(text.encode("utf-8")).hexdigest(),
                    )
                original = native.model_dump_json()
                received = runtime.receive(connected.session, native)
                assert received is await asyncio.wait_for(future, WAIT_S)
                assert received is not None
                assert native.model_dump_json() == original
                completed = next(
                    e.record for e in journal.replay() if e.record_hash == received.journal_hash
                )
                assert isinstance(completed, AiCallRecordV4 if secret else AiCallRecord)
                assert runtime.budget.view(job.provider_id).hour == 1
                assert runtime.budget.view(job.provider_id).in_flight == 0
                if secret:
                    assert token.encode("ascii") not in b"".join(e.line() for e in journal.replay())
                    assert runtime.forecast_routes() == ()
                assert channel.sent.empty()

    asyncio.run(run())


@pytest.mark.parametrize("fault", ["raises", "nonbool"])
def test_broken_retained_guard_does_not_persist_output_or_forget_the_original_debit(
    tmp_path: Path, owned_status_files: Path, fault: str
) -> None:
    async def run() -> None:
        failed = False

        def actual_guard(text: str) -> bool:
            if failed:
                if fault == "raises":
                    raise OSError("declared output guard unavailable")
                return cast("bool", None)
            return brain_output_has_secret(text)

        clock = ManualClock(old.AT_NS)
        directory = tmp_path / "journal"
        directory.mkdir(mode=0o700)
        with BrainJournal.open(directory, clock, state_digest=provider_state_digest) as journal:
            runtime = owner(journal, clock, output_guard=actual_guard)
            async with status_data.owned_runtime(runtime, owned_status_files, tmp_path) as supplied:
                runtime.bind_invocations(
                    CoreInvocationProducer(journal, clock, publisher=supplied.publisher)
                )
                channel = Channel(journal)
                connected = await supplied.connect(channel)
                await runtime.start()
                job = replace(connected.probe(clock), invocation=InvocationIntent.probe())
                future = runtime.submit(job)
                await asyncio.wait_for(channel.sent.get(), WAIT_S)
                native = connected.answer(clock, job)
                before = journal.replay()
                failed = True
                try:
                    expected = OSError if fault == "raises" else RuntimeRefusedError
                    with pytest.raises(
                        expected,
                        match=r"declared output guard unavailable|OUTPUT_GUARD_UNAVAILABLE",
                    ):
                        runtime.receive(connected.session, native)
                    assert journal.replay() == before
                    assert not future.done()
                    assert job.request.request_id in runtime._pending
                    assert runtime.budget.view(job.provider_id).hour == 1
                    assert runtime.budget.view(job.provider_id).in_flight == 1
                    assert not [
                        e for e in before if isinstance(e.record, (AiCallRecord, AiCallRecordV4))
                    ]
                finally:
                    failed = False
                    future.cancel()
                    await runtime.cancel(job.request.request_id)

    asyncio.run(run())


@pytest.mark.parametrize("fault", ["missing", "raises", "nonbool"])
def test_recovered_guard_refusal_keeps_raw_output_out_and_read_only_history(
    tmp_path: Path, owned_status_files: Path, monkeypatch: pytest.MonkeyPatch, fault: str
) -> None:
    async def run() -> None:
        async with management_runtime(tmp_path, owned_status_files) as rig:
            job, native, prefix = await expired_actual(rig)
            clock, uid, hello = (
                rig.clock,
                rig.connected.session.peer_uid,
                rig.connected.session.hello,
            )
        with BrainJournal.open(
            tmp_path / "journal", clock, state_digest=provider_state_digest
        ) as journal:

            def unavailable_guard(_text: str) -> bool:
                if fault == "raises":
                    raise OSError("declared output guard unavailable")
                return cast("bool", None)

            runtime = owner(
                journal, clock, output_guard=None if fault == "missing" else unavailable_guard
            )
            publisher = AccountContextPublisher(journal, clock, IdentityData())
            runtime.bind_invocations(CoreInvocationProducer(journal, clock, publisher=publisher))
            channel = Channel(journal)
            session = runtime.attach(uid, hello, channel)
            reads: list[tuple[JournalEntry, JournalEntry, JournalEntry]] = []
            original_read = publisher.read_original_call_export

            def observed_read(
                original: JournalEntry, dispatched: JournalEntry, invoked: JournalEntry
            ) -> InvocationPublication | None:
                reads.append((original, dispatched, invoked))
                return original_read(original, dispatched, invoked)

            monkeypatch.setattr(publisher, "read_original_call_export", observed_read)
            before = journal.replay()
            try:
                expected = OSError if fault == "raises" else RuntimeRefusedError
                with pytest.raises(
                    expected, match=r"OUTPUT_GUARD_UNAVAILABLE|declared output guard unavailable"
                ):
                    await runtime.receive_completion(session, native)
                assert reads == ([] if fault == "missing" else [prefix])
                assert journal.replay() == before
                assert runtime.management_review_submission(job.request.request_id) == prefix[0]
                assert ManagementReviewResults(journal).pending() == ()
                assert channel.sent.empty()
                assert not runtime._canaries
            finally:
                await runtime.close()

    asyncio.run(run())
