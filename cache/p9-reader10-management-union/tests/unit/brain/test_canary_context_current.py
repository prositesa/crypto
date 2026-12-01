"""Core canary completion after genuine STATUS, with declared runner-input DATA.

The actual journal, queue, debit and protected STATUS-file owners run here.
Synthetic channel/report/result inputs do not prove a CLI or native Root peer.
"""

import asyncio
import hashlib
from dataclasses import replace
from pathlib import Path

import pytest

from tests.unit.brain import record_builders as old
from tests.unit.brain.test_budget import P
from tests.unit.brain.test_runtime import Channel, owner
from tests.unit.service import brain_status_fixture as status_data
from tests.unit.service.brain_status_fixture import (
    owned_status_files as owned_status_files,  # noqa: PLC0414 -- Explicit actual-file STATUS custody fixture, no shared-default mutation.
)
from trader.agent.brain.journal import BrainJournal
from trader.agent.brain.providers_state import provider_state_digest
from trader.agent.brain.runtime import (
    BrainJob,
    BrainRuntime,
    CoreInvocationProducer,
    RuntimeRefusedError,
)
from trader_domain.brain_catalog import ProviderId
from trader_domain.brain_invocation import InvocationIntent, InvocationKind
from trader_domain.brain_records import (
    AiCallRecord,
    AiDispatchRecord,
    AiInvocationRecord,
    ProviderBookState,
)
from trader_domain.brain_wire import (
    BrainCallResult,
    BrainInvocationV1,
    BrainReason,
    CallOutcome,
    LinkFrame,
    LinkVerb,
    ProviderStatusReport,
)
from trader_domain.clock import NS_PER_S, ManualClock


def _original_dispatch(
    runtime: BrainRuntime, journal: BrainJournal, job: BrainJob, frame: LinkFrame, account: str
) -> tuple[
    tuple[AiDispatchRecord, ...], tuple[AiInvocationRecord, ...], tuple[ProviderId, str, str]
]:
    assert frame.verb is LinkVerb.CALL_INVOKE
    assert type(frame.body) is BrainInvocationV1
    assert frame.body.request == job.request
    assert frame.body.context.kind is InvocationKind.PROBE
    assert frame.body.context.probe_only
    dispatches = tuple(
        entry.record for entry in journal.replay() if type(entry.record) is AiDispatchRecord
    )
    assert len(dispatches) == 1
    assert dispatches[0].context_generation > 0
    invocations = tuple(
        entry.record for entry in journal.replay() if type(entry.record) is AiInvocationRecord
    )
    assert len(invocations) == 1
    assert invocations[0].context == frame.body.context
    assert runtime.budget.view(P).hour == runtime.budget.view(P).in_flight == 1
    canary = (P, account, job.request.model_id)
    assert canary not in runtime._canaries
    state = runtime.book.state_record(P, account)
    assert state is not None
    assert state.state is ProviderBookState.CHECKING
    return dispatches, invocations, canary


@pytest.mark.parametrize("revoked", [False, True])
def test_original_canary_completion_cannot_restore_a_revoked_status(
    tmp_path: Path, owned_status_files: Path, revoked: bool
) -> None:
    async def run() -> None:
        clock = ManualClock(old.AT_NS)
        directory = tmp_path / "journal"
        directory.mkdir(mode=0o700)
        with BrainJournal.open(directory, clock, state_digest=provider_state_digest) as journal:
            runtime = owner(journal, clock)
            async with status_data.owned_runtime(
                runtime, owned_status_files, tmp_path
            ) as owner_data:
                runtime.bind_invocations(
                    CoreInvocationProducer(journal, clock, publisher=owner_data.publisher)
                )
                channel = Channel(journal)
                connected = await owner_data.connect(channel)
                session = connected.session
                await runtime.start()
                job = replace(connected.probe(clock), invocation=InvocationIntent.probe())
                future = runtime.submit(job)
                async with asyncio.timeout(2):
                    frame = await channel.sent.get()
                dispatches, invocations, canary = _original_dispatch(
                    runtime, journal, job, frame, connected.account
                )

                if revoked:
                    runtime.status(
                        session,
                        ProviderStatusReport(
                            provider_id=P,
                            account_id=connected.account,
                            installed=True,
                            cli_version=session.hello.cli_version,
                            tree_sha256=session.hello.tree_sha256,
                            version_ok=True,
                            signed_in=False,
                            auth_method=None,
                            reason=BrainReason.NOT_SIGNED_IN,
                            observed_utc_ns=clock.now_utc_ns(),
                        ),
                    )
                    with pytest.raises(RuntimeRefusedError, match="SIGNED_IN_CONTEXT_REQUIRED"):
                        runtime._completed_status(session, connected.account)
                    assert canary not in runtime._canaries

                result = connected.answer(clock, job)
                assert result.received_utc_ns <= job.request.deadline_utc_ns
                receipt = runtime.receive(session, result)
                assert receipt is not None
                assert receipt is await future
                assert receipt.result == result
                assert receipt.parsed is None
                # Revocation is no refund or fabricated result: consume this exact
                # original completion and retain its sole durable debit/call record.
                assert runtime.budget.view(P).hour == 1
                assert runtime.budget.view(P).in_flight == 0
                assert job.request.request_id not in runtime._pending
                assert (
                    tuple(
                        entry.record
                        for entry in journal.replay()
                        if type(entry.record) is AiDispatchRecord
                    )
                    == dispatches
                )
                assert (
                    tuple(
                        entry.record
                        for entry in journal.replay()
                        if type(entry.record) is AiInvocationRecord
                    )
                    == invocations
                )
                calls = tuple(
                    entry.record for entry in journal.replay() if type(entry.record) is AiCallRecord
                )
                assert len(calls) == 1
                assert calls[0].result == result
                assert channel.sent.empty()
                final_state = runtime.book.state_record(P, connected.account)
                assert final_state is not None
                if revoked:
                    assert canary not in runtime._canaries
                    assert final_state.state is ProviderBookState.CHECKING
                else:
                    assert canary in runtime._canaries
                    assert final_state.state is ProviderBookState.OK

    asyncio.run(run())


async def _successful_original_probe(
    runtime: BrainRuntime,
    journal: BrainJournal,
    clock: ManualClock,
    connected: status_data.CompletedData,
    channel: Channel,
) -> tuple[BrainJob, BrainCallResult, tuple[ProviderId, str, str]]:
    job = replace(connected.probe(clock), invocation=InvocationIntent.probe())
    future = runtime.submit(job)
    async with asyncio.timeout(2):
        frame = await channel.sent.get()
    _dispatches, _invocations, canary = _original_dispatch(
        runtime, journal, job, frame, connected.account
    )
    result = connected.answer(clock, job)
    receipt = runtime.receive(connected.session, result)
    assert receipt is not None
    assert receipt is await future
    assert receipt.result == result
    assert canary in runtime._canaries
    state = runtime.book.state_record(P, connected.account)
    assert state is not None
    assert state.state is ProviderBookState.OK
    return job, result, canary


def _two_original_completions(
    runtime: BrainRuntime,
    journal: BrainJournal,
    channel: Channel,
    first_job: BrainJob,
    first_result: BrainCallResult,
    second_job: BrainJob,
    second_result: BrainCallResult,
) -> None:
    assert runtime.budget.view(P).hour == 2
    assert runtime.budget.view(P).in_flight == 0
    assert first_job.request.request_id not in runtime._pending
    assert second_job.request.request_id not in runtime._pending
    dispatches = tuple(
        entry.record for entry in journal.replay() if type(entry.record) is AiDispatchRecord
    )
    assert len(dispatches) == 2
    assert tuple(row.request_id for row in dispatches) == (
        first_job.request.request_id,
        second_job.request.request_id,
    )
    invocations = tuple(
        entry.record for entry in journal.replay() if type(entry.record) is AiInvocationRecord
    )
    assert len(invocations) == 2
    assert tuple(row.request_id for row in invocations) == (
        first_job.request.request_id,
        second_job.request.request_id,
    )
    calls = tuple(entry.record for entry in journal.replay() if type(entry.record) is AiCallRecord)
    assert len(calls) == 2
    assert tuple(row.result for row in calls) == (first_result, second_result)
    assert channel.sent.empty()


@pytest.mark.parametrize("valid_second", [False, True])
def test_new_canary_withdraws_the_previous_grant_until_its_own_valid_completion(
    tmp_path: Path, owned_status_files: Path, valid_second: bool
) -> None:
    async def run() -> None:
        clock = ManualClock(old.AT_NS)
        directory = tmp_path / "journal"
        directory.mkdir(mode=0o700)
        with BrainJournal.open(directory, clock, state_digest=provider_state_digest) as journal:
            runtime = owner(journal, clock)
            async with status_data.owned_runtime(
                runtime, owned_status_files, tmp_path
            ) as owner_data:
                runtime.bind_invocations(
                    CoreInvocationProducer(journal, clock, publisher=owner_data.publisher)
                )
                channel = Channel(journal)
                connected = await owner_data.connect(channel)
                await runtime.start()
                first_job, first_result, canary = await _successful_original_probe(
                    runtime, journal, clock, connected, channel
                )
                clock.advance_ns(runtime.settings.budget(P).min_gap_s * NS_PER_S + 1)
                second_job = replace(connected.probe(clock, 1), invocation=InvocationIntent.probe())
                assert second_job.request.request_id != first_job.request.request_id
                future = runtime.submit(second_job)
                async with asyncio.timeout(2):
                    frame = await channel.sent.get()
                assert frame.verb is LinkVerb.CALL_INVOKE
                assert type(frame.body) is BrainInvocationV1
                assert frame.body.request == second_job.request
                assert frame.body.context.kind is InvocationKind.PROBE
                assert frame.body.context.probe_only
                # Capture, then finish the exact original call before judging
                # whether an older successful probe survived this new dispatch.
                old_grant_in_flight = canary in runtime._canaries
                second_result = connected.answer(clock, second_job)
                if not valid_second:
                    wrong_echo = '{"ok":true,"echo":"wrong-echo"}'
                    second_result = connected.answer(
                        clock,
                        second_job,
                        output_json=wrong_echo,
                        output_sha256=hashlib.sha256(wrong_echo.encode("utf-8")).hexdigest(),
                    )
                assert second_result.outcome is CallOutcome.OK
                assert second_result.reason is None
                receipt = runtime.receive(connected.session, second_result)
                assert receipt is not None
                assert receipt is await future
                assert receipt.result == second_result
                _two_original_completions(
                    runtime, journal, channel, first_job, first_result, second_job, second_result
                )
                state = runtime.book.state_record(P, connected.account)
                assert state is not None
                assert not old_grant_in_flight
                if valid_second:
                    assert canary in runtime._canaries
                    assert state.state is ProviderBookState.OK
                else:
                    assert canary not in runtime._canaries
                    assert state.state is ProviderBookState.CHECKING

    asyncio.run(run())
