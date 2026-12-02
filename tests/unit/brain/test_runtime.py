"""B7 real queue/journal consumption; synthetic channels do not prove kernel authentication."""

import asyncio
import hashlib
import json
from collections.abc import Callable
from contextlib import AsyncExitStack
from dataclasses import replace
from pathlib import Path

import pytest
from pydantic import ValidationError

from tests.unit.brain import pack_builders as packs
from tests.unit.brain import record_builders as old
from tests.unit.brain.pack_builders import ACCOUNT
from tests.unit.brain.test_budget import P, debit, enabled, policy
from tests.unit.service import brain_status_fixture as status_data
from tests.unit.service.brain_status_fixture import owned_status_files as owned_status_files  # noqa: PLC0414 -- Opt-in actual-file custody fixture; shared defaults are unchanged.
from trader.agent.brain.journal import BrainJournal
from trader.agent.brain.providers_state import provider_state_digest
from trader.agent.brain.runtime import BrainJob, BrainRuntime, RuntimeRefusedError, Session
from trader.config.secret_scan import brain_output_has_secret
from trader_domain.brain_catalog import Role
from trader_domain.brain_outputs import Parsed
from trader_domain.brain_records import (
    AdminVerb,
    AiCallRecord,
    AiDispatchRecord,
    BrainAdminRecord,
    ProviderBookState,
    SecurityEventRecord,
    SwitchReason,
)
from trader_domain.brain_specs import CLAUDE_SPEC
from trader_domain.brain_wire import (
    BrainCallRequest,
    BrainCallResult,
    BrainReason,
    CallOutcome,
    CallPurpose,
    LinkFrame,
    LinkVerb,
    ProviderStatusReport,
    RunnerHello,
)
from trader_domain.clock import NS_PER_S, ManualClock

TREE = hashlib.sha256(b"synthetic unit release, never installed").hexdigest()


class Channel:
    def __init__(self, journal: BrainJournal, *, fail: bool = False) -> None:
        self.sent: asyncio.Queue[LinkFrame] = asyncio.Queue()
        self.journal, self.fail = journal, fail

    async def send(self, frame: LinkFrame) -> None:
        if frame.verb in {LinkVerb.PROBE_CANARY, LinkVerb.CALL_REQUEST}:
            assert type(frame.body) is BrainCallRequest
            assert any(
                type(e.record) is AiDispatchRecord and e.record.request_id == frame.body.request_id
                for e in self.journal.replay()
            )
        if self.fail:
            raise OSError("synthetic uncertain delivery")
        self.sent.put_nowait(frame)


def activation(journal: BrainJournal, clock: ManualClock, account: str = ACCOUNT) -> None:
    journal.append(
        BrainAdminRecord(
            at_utc_ns=clock.now_utc_ns(),
            verb=AdminVerb.ACCOUNT_ACTIVATE,
            actor="HUMAN",
            device_id="synthetic-device",
            provider_id=P,
            account_id=account,
            before_sha256="a" * 64,
            after_sha256="b" * 64,
            terms_status=None,
            switch_reason=SwitchReason.OTHER,
            code_chars=None,
        )
    )


def hello() -> RunnerHello:
    return RunnerHello(
        provider_id=P,
        cli_version="2.1.292",
        tree_sha256=TREE,
        start_nonce="0123456789abcdef0123456789abcdef",
    )


def connect(runtime: BrainRuntime, channel: Channel, account: str = ACCOUNT) -> Session:
    session = runtime.attach(1131, hello(), channel)
    runtime.status(
        session,
        ProviderStatusReport(
            provider_id=P,
            account_id=account,
            installed=True,
            cli_version="2.1.292",
            tree_sha256=TREE,
            version_ok=True,
            signed_in=True,
            auth_method="oauth",
            reason=None,
            observed_utc_ns=runtime.clock.now_utc_ns(),
        ),
    )
    return session


def owner(
    journal: BrainJournal,
    clock: ManualClock,
    *,
    charter: bool = False,
    output_guard: Callable[[str], bool] | None = brain_output_has_secret,
) -> BrainRuntime:
    return BrainRuntime(
        journal,
        clock,
        policy(),
        {P: replace(CLAUDE_SPEC, tree_sha256=TREE)},
        {(P, "forecaster"): old.MODEL},
        prompt_guard=lambda _text: False,
        output_guard=output_guard,
        charter_hash=(lambda: "c" * 64) if charter else None,
    )


def probe(clock: ManualClock, index: int = 0, account: str = ACCOUNT) -> BrainJob:
    row = debit(clock, index)
    native = BrainCallRequest(
        request_id=row.request_id,
        cycle_id=row.cycle_id,
        role=Role.FORECASTER,
        purpose=CallPurpose.PROBE,
        output_schema_id="brain.canary.v1",
        pack_sha256=None,
        pack_ref=None,
        system_text="",
        user_text="Return the fixed Core echo",
        model_id=old.MODEL,
        account_id=account,
        deadline_utc_ns=row.deadline_utc_ns,
    )
    return BrainJob(P, native, None, None, 0, 0, None, "unit-echo")


def answer(clock: ManualClock, job: BrainJob, **changes: object) -> BrainCallResult:
    text = json.dumps({"ok": True, "echo": "unit-echo"})
    fields: dict[str, object] = {
        "request_id": job.request.request_id,
        "account_id": job.request.account_id,
        "output_json": text,
        "output_sha256": hashlib.sha256(text.encode()).hexdigest(),
        "model_reported": old.MODEL,
        "started_utc_ns": clock.now_utc_ns(),
        "received_utc_ns": clock.now_utc_ns(),
        "latency_ms": 0,
    }
    fields.update(changes)
    return old.call_result(**fields)


def test_real_dispatch_completion_and_duplicate_result_consume_once(
    tmp_path: Path, owned_status_files: Path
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
                channel = Channel(journal)
                connected = await owner_data.connect(channel)
                session = connected.session
                probe = connected.probe
                answer = connected.answer
                await runtime.start()
                job = probe(clock)
                future = runtime.submit(job)
                frame = await asyncio.wait_for(channel.sent.get(), 1)
                assert frame.verb is LinkVerb.PROBE_CANARY
                assert frame.body == job.request
                receipt = runtime.receive(session, answer(clock, job))
                assert receipt is await future
                assert receipt is not None
                assert receipt.parsed is None
                assert runtime.budget.view(P).hour == 1
                assert runtime.budget.view(P).in_flight == 0
                state = runtime.book.state_record(P, connected.account)
                assert state is not None
                assert state.state is ProviderBookState.OK
                assert runtime.receive(session, answer(clock, job)) is None
                assert len([e for e in journal.replay() if type(e.record) is AiCallRecord]) == 1
                assert type(journal.replay()[-1].record) is SecurityEventRecord
                await runtime.close()

    asyncio.run(run())


def test_production_missing_tree_refuses_hello_and_duplicate_uid_is_not_a_second_runner(
    tmp_path: Path,
) -> None:
    clock = ManualClock(old.AT_NS)
    with BrainJournal.open(tmp_path, clock, state_digest=provider_state_digest) as journal:
        runtime = BrainRuntime(
            journal,
            clock,
            policy(),
            {P: CLAUDE_SPEC},
            {},
            prompt_guard=lambda _t: False,
            output_guard=brain_output_has_secret,
            charter_hash=None,
        )
        with pytest.raises(RuntimeRefusedError, match="PINNED_RELEASE_REQUIRED"):
            runtime.attach(1131, hello(), Channel(journal))
        runtime = owner(journal, clock)
        channel = Channel(journal)
        first = runtime.attach(1131, hello(), channel)
        with pytest.raises(RuntimeRefusedError, match="PEER_REFUSED"):
            runtime.attach(1131, hello(), channel)
        with pytest.raises(RuntimeRefusedError, match="PEER_REFUSED"):
            runtime.attach(1101, hello(), channel)
        runtime.detach(first)
        assert runtime.attach(1131, hello(), channel) is not first


@pytest.mark.parametrize(
    "changed", ["unknown_auth", "no_activation", "wrong_model", "missing_charter"]
)
def test_missing_owner_context_never_debits_or_sends(
    tmp_path: Path, owned_status_files: Path, changed: str
) -> None:
    async def run() -> None:
        clock = ManualClock(old.AT_NS)
        directory = tmp_path / "journal"
        directory.mkdir(mode=0o700)
        with BrainJournal.open(directory, clock, state_digest=provider_state_digest) as journal:
            if changed in {"unknown_auth", "no_activation"}:
                enabled(journal, clock)
                if changed != "no_activation":
                    activation(journal, clock)
            runtime = owner(journal, clock)
            async with AsyncExitStack() as setup_stack:
                channel = Channel(journal)
                connected = None
                if changed in {"wrong_model", "missing_charter"}:
                    owner_data = await setup_stack.enter_async_context(
                        status_data.owned_runtime(runtime, owned_status_files, tmp_path)
                    )
                    connected = await owner_data.connect(channel)
                    session = connected.session
                    job = connected.probe(clock)
                else:
                    session = connect(runtime, channel)
                    job = probe(clock)
                if changed == "unknown_auth":
                    runtime.status(
                        session,
                        ProviderStatusReport(
                            provider_id=P,
                            account_id=ACCOUNT,
                            installed=True,
                            cli_version="2.1.292",
                            tree_sha256=TREE,
                            version_ok=True,
                            signed_in=None,
                            auth_method=None,
                            reason=None,
                            observed_utc_ns=clock.now_utc_ns(),
                        ),
                    )
                if changed == "wrong_model":
                    fields = {
                        name: getattr(job.request, name) for name in BrainCallRequest.model_fields
                    }
                    fields["model_id"] = "claude-opus-4-5"
                    job = replace(job, request=BrainCallRequest.model_validate(fields, strict=True))
                if changed == "missing_charter":
                    pack = packs.evidence_pack()
                    native = packs.call_request(pack)
                    fields = {name: getattr(native, name) for name in BrainCallRequest.model_fields}
                    fields["deadline_utc_ns"] = clock.now_utc_ns() + 10 * NS_PER_S
                    assert connected is not None
                    fields["account_id"] = connected.account
                    job = BrainJob(
                        P,
                        BrainCallRequest.model_validate(fields, strict=True),
                        None,
                        None,
                        0,
                        0,
                        pack,
                        None,
                    )
                await runtime.start()
                future = runtime.submit(job)
                with pytest.raises(RuntimeRefusedError) as denied:
                    await asyncio.wait_for(future, 1)
                if changed == "wrong_model":
                    assert denied.value.code == "CONFIGURED_MODEL_REQUIRED"
                elif changed == "missing_charter":
                    assert denied.value.code == "CHARTER_OWNER_UNAVAILABLE"
                assert channel.sent.empty()
                assert runtime.budget.view(P).hour == 0
                await runtime.close()

    asyncio.run(run())


def test_cancel_before_dispatch_is_removed_without_debit_and_uncertain_delivery_keeps_slot(
    tmp_path: Path,
    owned_status_files: Path,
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
                channel = Channel(journal)
                connected = await owner_data.connect(channel)
                probe = connected.probe
                channel.fail = True  # Inject uncertainty only after genuine LOGIN/STATUS setup.
                canceled = probe(clock)
                first = runtime.submit(canceled)
                await runtime.cancel(canceled.request.request_id)
                with pytest.raises(RuntimeRefusedError, match="CANCEL_REQUESTED"):
                    await first
                await runtime.start()
                job = probe(clock, 1)
                future = runtime.submit(job)
                with pytest.raises(RuntimeRefusedError, match="DELIVERY_UNCERTAIN"):
                    await asyncio.wait_for(future, 1)
                assert runtime.budget.view(P).hour == runtime.budget.view(P).in_flight == 1
                rows = [e.record for e in journal.replay() if type(e.record) is AiDispatchRecord]
                assert len(rows) == 1
                assert rows[0].request_id == job.request.request_id
                channel.fail = False
                await runtime.close()
                assert runtime.budget.view(P).in_flight == 1

    asyncio.run(run())


@pytest.mark.parametrize(
    "tamper", ["account", "model_reported", "cli_version", "future_time", "nested_usage"]
)
def test_result_binding_and_forged_nested_native_are_not_consumed(
    tmp_path: Path, owned_status_files: Path, tamper: str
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
                channel = Channel(journal)
                connected = await owner_data.connect(channel)
                session = connected.session
                probe = connected.probe
                answer = connected.answer
                await runtime.start()
                job = probe(clock)
                future = runtime.submit(job)
                await asyncio.wait_for(channel.sent.get(), 1)
                changes: dict[str, object] = {}
                if tamper == "account":
                    changes["account_id"] = "acc_01JABCDEFGHJKMNPQRSTVWXYZ1"
                elif tamper == "model_reported":
                    changes["model_reported"] = "claude-opus-4-5"
                elif tamper == "cli_version":
                    changes["cli_version"] = "9.9.9"
                elif tamper == "future_time":
                    changes["received_utc_ns"] = clock.now_utc_ns() + 1
                result = answer(clock, job, **changes)
                if tamper == "nested_usage":
                    object.__setattr__(result.usage, "input_tokens", True)
                    with pytest.raises(ValidationError):
                        runtime.receive(session, result)
                else:
                    assert runtime.receive(session, result) is None
                assert not future.done()
                assert runtime.budget.view(P).in_flight == 1
                assert not any(type(e.record) is AiCallRecord for e in journal.replay())
                await runtime.close()
                with pytest.raises(RuntimeRefusedError):
                    await future

    asyncio.run(run())


def test_probe_then_decision_reuses_outputcheck_parser_and_journals_semantic_result(
    tmp_path: Path,
    owned_status_files: Path,
) -> None:
    async def run() -> None:
        clock = ManualClock(old.AT_NS)
        directory = tmp_path / "journal"
        directory.mkdir(mode=0o700)
        with BrainJournal.open(directory, clock, state_digest=provider_state_digest) as journal:
            runtime = owner(journal, clock, charter=True)
            async with status_data.owned_runtime(
                runtime, owned_status_files, tmp_path
            ) as owner_data:
                channel = Channel(journal)
                connected = await owner_data.connect(channel)
                session = connected.session
                probe = connected.probe
                answer = connected.answer
                await runtime.start()
                canary = probe(clock)
                accepted = runtime.submit(canary)
                await asyncio.wait_for(channel.sent.get(), 1)
                runtime.receive(session, answer(clock, canary))
                await accepted
                pack = packs.evidence_pack()
                native = packs.call_request(pack)
                fields = {name: getattr(native, name) for name in BrainCallRequest.model_fields}
                fields["deadline_utc_ns"] = clock.now_utc_ns() + 10 * NS_PER_S
                fields["account_id"] = connected.account
                job = BrainJob(
                    P,
                    BrainCallRequest.model_validate(fields, strict=True),
                    None,
                    None,
                    0,
                    0,
                    pack,
                    None,
                )
                future = runtime.submit(job)
                frame = await asyncio.wait_for(channel.sent.get(), 1)
                assert frame.verb is LinkVerb.CALL_REQUEST
                text = json.dumps(packs.forecast_answer(pack))
                runtime.receive(
                    session,
                    answer(
                        clock,
                        job,
                        output_json=text,
                        output_sha256=hashlib.sha256(text.encode()).hexdigest(),
                    ),
                )
                receipt = await future
                assert type(receipt.parsed) is Parsed
                assert journal.replay()[-1].record_hash == receipt.journal_hash
                assert runtime.budget.view(P).hour == 2
                await runtime.close()

    asyncio.run(run())


def test_three_native_cli_faults_enter_measured_cooldown_without_account_switch(
    tmp_path: Path,
    owned_status_files: Path,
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
                channel = Channel(journal)
                connected = await owner_data.connect(channel)
                session = connected.session
                probe = connected.probe
                answer = connected.answer
                await runtime.start()
                for index in range(3):
                    job = probe(clock, index)
                    future = runtime.submit(job)
                    await asyncio.wait_for(channel.sent.get(), 1)
                    runtime.receive(
                        session,
                        answer(
                            clock,
                            job,
                            outcome=CallOutcome.ABSTAIN,
                            reason=BrainReason.CLI_ERROR,
                            output_json=None,
                            output_sha256=None,
                        ),
                    )
                    await future
                state = runtime.book.state_record(P, connected.account)
                assert state is not None
                assert state.state is ProviderBookState.ERROR
                assert state.consecutive_faults == 3
                assert state.until_utc_ns == clock.now_utc_ns() + 900 * NS_PER_S
                assert (
                    len(
                        [
                            e
                            for e in journal.replay()
                            if type(e.record) is BrainAdminRecord
                            and e.record.verb is AdminVerb.ACCOUNT_ACTIVATE
                        ]
                    )
                    == 1
                )
                await runtime.close()

    asyncio.run(run())
