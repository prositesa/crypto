"""Real journal ordering/lifecycle with synthetic channels, never a kernel-auth claim."""

import asyncio
from dataclasses import replace
from pathlib import Path

import pytest

from tests.unit.brain import record_builders as old
from tests.unit.brain.discussion_builders import PACK_REF
from tests.unit.brain.pack_builders import CYCLE
from tests.unit.brain.test_budget import P, policy
from tests.unit.brain.test_runtime import TREE, Channel, hello
from tests.unit.brain.test_wire import call_request
from tests.unit.service import brain_status_fixture as status_data
from tests.unit.service.brain_status_fixture import (
    owned_status_files as owned_status_files,  # noqa: PLC0414 -- Explicit current STATUS fixture, no legacy-positive shortcut.
)
from trader.agent.brain.journal import BrainJournal
from trader.agent.brain.providers_state import provider_state_digest
from trader.agent.brain.runtime import (
    BrainJob,
    BrainRuntime,
    CoreInvocationProducer,
    RuntimeRefusedError,
    Session,
)
from trader.config.secret_scan import brain_output_has_secret
from trader_domain.brain_catalog import Role
from trader_domain.brain_ids import request_id_of
from trader_domain.brain_invocation import InvocationIntent, InvocationKind
from trader_domain.brain_outputs import schema_bytes
from trader_domain.brain_records import (
    AiDispatchRecord,
    AiInvocationRecord,
    AiInvocationRecordV3,
    CandidateRecord,
    CheckpointRecordV2,
    RecordKind,
)
from trader_domain.brain_specs import CLAUDE_SPEC
from trader_domain.brain_wire import (
    BrainInvocationV1,
    BrainInvocationV2,
    CallPurpose,
    LinkVerb,
    request_sha256,
)
from trader_domain.canonical_json import canonical_sha256
from trader_domain.clock import NS_PER_S, ManualClock


def forecast_job() -> BrainJob:
    native = call_request(
        cycle_id=CYCLE,
        request_id=old.FORECAST_REQUEST,
        pack_sha256=old.PACK_SHA,
        pack_ref=PACK_REF,
        deadline_utc_ns=old.AT_NS + 150 * NS_PER_S,
    )
    return BrainJob(P, native, None, None, 0, 0, None, None, InvocationIntent.forecast())


def discussion_job() -> BrainJob:
    row = old.sample_records()[RecordKind.CANDIDATE]
    assert type(row) is CandidateRecord
    assert row.episode_id is not None
    native = call_request(
        cycle_id=row.cycle_id,
        request_id=request_id_of(row.episode_id, Role.BULL, P, 0, round_no=1),
        role=Role.BULL,
        output_schema_id="brain.advisor.v1",
        pack_sha256=old.PACK_SHA,
        pack_ref=row.pack_ref,
        deadline_utc_ns=old.AT_NS + 150 * NS_PER_S,
    )
    return BrainJob(
        P,
        native,
        row.episode_id,
        row.symbol,
        1,
        0,
        None,
        None,
        InvocationIntent(InvocationKind.BULL, probe_only=False),
    )


def dispatch(job: BrainJob, clock: ManualClock) -> AiDispatchRecord:
    native = job.request
    return AiDispatchRecord(
        at_utc_ns=clock.now_utc_ns(),
        request_id=native.request_id,
        cycle_id=native.cycle_id,
        episode_id=job.episode_id,
        symbol=job.symbol,
        provider_id=P,
        account_id=native.account_id,
        model_id=native.model_id,
        role=native.role,
        purpose=native.purpose,
        round_no=job.round_no,
        attempt=job.attempt,
        output_schema_id=native.output_schema_id,
        pack_sha256=native.pack_sha256,
        pack_ref=native.pack_ref,
        prompt_sha256=canonical_sha256((native.system_text, native.user_text)),
        charter_sha256="c" * 64 if native.purpose is CallPurpose.DECISION else None,
        context_ref="core:synthetic",
        context_generation=1,
        context_sha256="d" * 64,
        deadline_utc_ns=native.deadline_utc_ns,
    )


def session(channel: Channel, clock: ManualClock) -> Session:
    return Session(P, 1131, hello(), channel, clock.now_utc_ns())


@pytest.mark.parametrize("kind", ["forecast", "discussion"])
def test_real_scope_and_durable_debit_produce_one_bound_context(tmp_path: Path, kind: str) -> None:
    clock = ManualClock(old.AT_NS)
    with BrainJournal.open(tmp_path, clock, state_digest=provider_state_digest) as journal:
        samples = old.sample_records()
        started = journal.append(samples[RecordKind.CYCLE_STARTED])
        job, scope = forecast_job(), started
        if kind == "discussion":
            job = discussion_job()
            scope = journal.append(samples[RecordKind.CANDIDATE])
        producer = CoreInvocationProducer(journal, clock)
        producer.check(job)
        debit = dispatch(job, clock)
        debit_entry = journal.append(debit)
        result = producer.produce(job, session(Channel(journal), clock), debit)
        assert type(result) is BrainInvocationV2
        assert result.context.scope_record_hash == scope.record_hash
        assert result.context.dispatch_record_hash == debit_entry.record_hash
        assert result.context.expected_charter_sha256 == debit.charter_sha256
        assert result.context.request_sha256 == request_sha256(job.request)
        assert result.context.episode_id == job.episode_id
        assert result.output_schema_json == schema_bytes(job.request.output_schema_id).decode(
            "ascii"
        )
        record = journal.replay()[-1].record
        assert type(record) is AiInvocationRecordV3
        assert record.context == result.context
        assert "user_text" not in record.body()
        assert "schema_json" not in record.body()
        assert type(journal.checkpoint().record) is CheckpointRecordV2
        with pytest.raises(RuntimeRefusedError, match="DURABLE_INVOCATION_DEBIT_REQUIRED"):
            producer.produce(job, session(Channel(journal), clock), debit)
    with BrainJournal.open(tmp_path, clock, state_digest=provider_state_digest) as restored:
        records = [e.record for e in restored.replay() if type(e.record) is AiInvocationRecordV3]
        assert len(records) == 1
        assert records[0].context == result.context
        with pytest.raises(RuntimeRefusedError, match="DURABLE_INVOCATION_DEBIT_REQUIRED"):
            CoreInvocationProducer(restored, clock).produce(
                job, session(Channel(restored), clock), debit
            )


@pytest.mark.parametrize("kind", ["forecast", "discussion"])
def test_names_alone_cannot_create_a_cycle_or_episode(tmp_path: Path, kind: str) -> None:
    clock = ManualClock(old.AT_NS)
    with BrainJournal.open(tmp_path, clock, state_digest=provider_state_digest) as journal:
        producer = CoreInvocationProducer(journal, clock)
        with pytest.raises(RuntimeRefusedError, match=r"DURABLE_(CYCLE|CANDIDATE)_REQUIRED"):
            producer.check(forecast_job() if kind == "forecast" else discussion_job())
        assert journal.replay() == ()


@pytest.mark.parametrize(
    "terminal", [RecordKind.CYCLE_ABORTED, RecordKind.CYCLE_FINISHED, RecordKind.DECISION]
)
def test_closed_scope_cannot_authorize_an_invocation(tmp_path: Path, terminal: RecordKind) -> None:
    clock = ManualClock(old.AT_NS)
    with BrainJournal.open(tmp_path, clock, state_digest=provider_state_digest) as journal:
        samples = old.sample_records()
        journal.append(samples[RecordKind.CYCLE_STARTED])
        job = forecast_job()
        if terminal is RecordKind.DECISION:
            journal.append(samples[RecordKind.CANDIDATE])
            job = discussion_job()
        journal.append(samples[terminal])
        with pytest.raises(RuntimeRefusedError):
            CoreInvocationProducer(journal, clock).check(job)
        assert not any(
            isinstance(e.record, (AiInvocationRecord, AiInvocationRecordV3))
            for e in journal.replay()
        )


def test_existing_debit_cannot_be_bound_to_a_different_native_prompt(tmp_path: Path) -> None:
    clock = ManualClock(old.AT_NS)
    with BrainJournal.open(tmp_path, clock, state_digest=provider_state_digest) as journal:
        journal.append(old.sample_records()[RecordKind.CYCLE_STARTED])
        job = forecast_job()
        debit = dispatch(job, clock)
        journal.append(debit)
        changed = job.request.model_copy(update={"user_text": "A different native prompt"})
        with pytest.raises(RuntimeRefusedError, match="INVOCATION_DEBIT_BINDING_REFUSED"):
            CoreInvocationProducer(journal, clock).produce(
                replace(job, request=changed), session(Channel(journal), clock), debit
            )


def test_production_context_is_fsynced_before_send_and_keeps_budget_rules(
    tmp_path: Path, owned_status_files: Path
) -> None:
    async def run() -> None:
        clock = ManualClock(old.AT_NS)
        directory = tmp_path / "journal"
        directory.mkdir(mode=0o700)
        with BrainJournal.open(directory, clock, state_digest=provider_state_digest) as journal:
            runtime = BrainRuntime(
                journal,
                clock,
                policy(),
                {P: replace(CLAUDE_SPEC, tree_sha256=TREE)},
                {(P, "forecaster"): old.MODEL},
                prompt_guard=lambda _text: False,
                output_guard=brain_output_has_secret,
                charter_hash=None,
            )
            runtime.bind_invocations(CoreInvocationProducer(journal, clock))
            async with status_data.owned_runtime(
                runtime, owned_status_files, tmp_path
            ) as status_owner:
                channel = Channel(journal)
                completed = await status_owner.connect(channel)
                current = completed.session
                await runtime.start()
                job = replace(completed.probe(clock), invocation=InvocationIntent.probe())
                future = runtime.submit(job)
                framed = await asyncio.wait_for(channel.sent.get(), 1)
                assert framed.verb is LinkVerb.CALL_INVOKE
                assert type(framed.body) is BrainInvocationV1
                assert framed.body.request == job.request
                assert framed.body.context.episode_id is None
                assert framed.body.context.probe_only is True
                entries = journal.replay()
                invocation_entries = [e for e in entries if type(e.record) is AiInvocationRecord]
                assert len(invocation_entries) == 1
                assert any(
                    e.record_hash == framed.body.context.dispatch_record_hash
                    and type(e.record) is AiDispatchRecord
                    for e in entries[: entries.index(invocation_entries[0])]
                )
                receipt = runtime.receive(current, completed.answer(clock, job))
                assert receipt is await future
                assert runtime.budget.view(P).hour == 1
                assert runtime.budget.view(P).in_flight == 0
                assert runtime.receive(current, completed.answer(clock, job)) is None
                await runtime.close()

    asyncio.run(run())


def test_bound_runtime_refuses_missing_explicit_intent_before_any_debit(
    tmp_path: Path, owned_status_files: Path
) -> None:
    async def run() -> None:
        clock = ManualClock(old.AT_NS)
        directory = tmp_path / "journal"
        directory.mkdir(mode=0o700)
        with BrainJournal.open(directory, clock, state_digest=provider_state_digest) as journal:
            runtime = BrainRuntime(
                journal,
                clock,
                policy(),
                {P: replace(CLAUDE_SPEC, tree_sha256=TREE)},
                {(P, "forecaster"): old.MODEL},
                prompt_guard=lambda _text: False,
                output_guard=brain_output_has_secret,
                charter_hash=None,
            )
            producer = CoreInvocationProducer(journal, clock)
            runtime.bind_invocations(producer)
            with pytest.raises(RuntimeRefusedError, match="CORE_INVOCATION_OWNER_REQUIRED"):
                runtime.bind_invocations(producer)
            async with status_data.owned_runtime(
                runtime, owned_status_files, tmp_path
            ) as status_owner:
                channel = Channel(journal)
                completed = await status_owner.connect(channel)
                await runtime.start()
                future = runtime.submit(completed.probe(clock))
                with pytest.raises(RuntimeRefusedError, match="EXPLICIT_INVOCATION_REQUIRED"):
                    await asyncio.wait_for(future, 1)
                assert channel.sent.empty()
                assert runtime.budget.view(P).hour == 0
                assert not any(
                    isinstance(e.record, (AiInvocationRecord, AiInvocationRecordV3))
                    for e in journal.replay()
                )
                await runtime.close()

    asyncio.run(run())
