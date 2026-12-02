"""Real journal/filesystem mechanics with explicitly synthetic composition seams.

ManualClock/boot-domain readings and native channels are unit DATA. The file
fixture substitutes a directory owner profile using the ACTUAL test uid/gid;
getuid/stat/fsync are not faked. It proves file custody and mutation mechanics,
not production uid1001/root ancestry/a real mount/P0/attestd/HOME or identity.
Cross-boundary imports below are independent wire oracles in tests only.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import os
import stat
from dataclasses import replace
from typing import TYPE_CHECKING

import pytest

from tests.unit.brain import record_builders as old
from tests.unit.brain.test_budget import P
from tests.unit.brain.test_invocation_runtime import (
    discussion_job,
    dispatch,
    forecast_job,
    session,
)
from tests.unit.brain.test_runtime import Channel, connect, owner, probe
from tests.unit.service import brain_status_fixture as status_data
from tests.unit.service.brain_status_fixture import owned_status_files as owned_status_files  # noqa: PLC0414 -- Explicit opt-in current-STATUS fixture.
from trader.agent.brain import journal as journal_module
from trader.agent.brain.accounts import signin_session_id_of
from trader.agent.brain.journal import BrainJournal
from trader.agent.brain.providers_state import provider_state_digest
from trader.agent.brain.runtime import CoreInvocationProducer, RuntimeRefusedError
from trader.sys.service import brain_account_context as context
from trader_domain.brain_invocation import InvocationIntent
from trader_domain.brain_records import (
    GENESIS_HASH,
    AdminVerb,
    AiDispatchRecord,
    AiInvocationRecord,
    AiInvocationRecordV3,
    BrainAdminRecord,
    JournalEntry,
    RecordKind,
)
from trader_domain.brain_wire import (
    BrainInvocationV2,
    CallPurpose,
    LinkVerb,
    NativeBrainInvocation,
    SignInEvent,
    SignInStart,
    SignInState,
)
from trader_domain.clock import NS_PER_S, Clock, ManualClock
from trader_harness.supervisor import attest_client as runner_oracle
from trader_safebox.attestd import protocol as safebox_oracle

if TYPE_CHECKING:
    from pathlib import Path

    from trader.agent.brain.runtime import BrainRuntime, Session
    from trader_domain.brain_catalog import ProviderId

_IDENTITY = context.ContextIdentity("01234567-0123-4567-89ab-0123456789ab", "kernel-global")
_FIELDS = {
    "format",
    "call_id",
    "call_payload_sha256",
    "provider_id",
    "runner_uid",
    "account_id",
    "kind",
    "model",
    "episode_id",
    "boot_id",
    "time_namespace",
    "issued_mono_ns",
    "expires_mono_ns",
    "start_nonce",
    "request_sha256",
    "dispatch_record_hash",
    "invocation_record_hash",
}
_LOGIN_FIELDS = {
    "format",
    "provider_id",
    "runner_uid",
    "account_id",
    "core_signin_session_id",
    "account_add_record_hash",
    "signin_admin_record_hash",
    "boot_id",
    "time_namespace",
    "issued_mono_ns",
    "expires_mono_ns",
    "start_nonce",
}


class IdentityData:
    def __init__(self) -> None:
        self.value = _IDENTITY

    def measure(self) -> context.ContextIdentity:
        return self.value


class FileDirectories(context._Directories):
    """Actual native files, synthetic directory profile; no production admission."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self.fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
        self.stamp = context._directory_identity(os.fstat(self.fd))
        self.check()

    def check(self) -> None:
        held, current = os.fstat(self.fd), self.path.lstat()
        context._directory(held, os.geteuid(), exact=True)
        assert held.st_gid == os.getegid() == os.geteuid(), "unit requires same uid/gid"
        context._require(
            condition=context._directory_identity(held)
            == context._directory_identity(current)
            == self.stamp
        )

    def close(self) -> None:
        os.close(self.fd)


@pytest.fixture
def files(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    root = tmp_path / "synthetic-context-mount"
    root.mkdir(mode=0o755)
    for name in ("calls", "login"):
        (root / name).mkdir(mode=0o755)
        (root / name).chmod(0o755)
    monkeypatch.setattr(context, "_CORE_UID", os.geteuid())
    monkeypatch.setattr(context, "_Directories", lambda category: FileDirectories(root / category))
    return root


def produced(
    journal: BrainJournal, clock: ManualClock, *, discussion: bool = False, deadline_s: int = 150
) -> NativeBrainInvocation:
    records = old.sample_records()
    journal.append(records[RecordKind.CYCLE_STARTED])
    job = forecast_job()
    if discussion:
        journal.append(records[RecordKind.CANDIDATE])
        job = discussion_job()
    job = replace(
        job,
        request=job.request.model_copy(
            update={
                "deadline_utc_ns": clock.now_utc_ns() + deadline_s * NS_PER_S,
            }
        ),
    )
    debit = dispatch(job, clock)
    journal.append(debit)
    return CoreInvocationProducer(journal, clock).produce(
        job, session(Channel(journal), clock), debit
    )


def lineage(journal: BrainJournal) -> tuple[JournalEntry, JournalEntry]:
    entries = journal.replay()
    dispatched = next(entry for entry in entries if type(entry.record) is AiDispatchRecord)
    assert isinstance(dispatched.record, AiDispatchRecord)
    expected = (
        AiInvocationRecord
        if dispatched.record.purpose is CallPurpose.PROBE
        else AiInvocationRecordV3
    )
    invoked = next(
        entry
        for entry in entries
        if isinstance(entry.record, (AiInvocationRecord, AiInvocationRecordV3))
        and type(entry.record) is expected
        and entry.record.request_id == dispatched.record.request_id
    )
    return dispatched, invoked


def login_lineage(
    journal: BrainJournal,
    clock: ManualClock,
    *,
    rollover: bool = False,
) -> tuple[SignInStart, Session, JournalEntry, JournalEntry, str]:
    job = forecast_job()
    add = journal.append(
        BrainAdminRecord(
            at_utc_ns=clock.now_utc_ns(),
            verb=AdminVerb.ACCOUNT_ADD,
            actor="HUMAN",
            device_id="synthetic-unit-device",
            provider_id=P,
            account_id=job.request.account_id,
            before_sha256=GENESIS_HASH,
            after_sha256="b" * 64,
            terms_status=None,
            switch_reason=None,
            code_chars=None,
        )
    )
    mint_tip = journal.tip
    start = SignInStart(
        account_id=job.request.account_id,
        session_id=signin_session_id_of(P, job.request.account_id, mint_tip),
    )
    if rollover:
        clock.advance_ns(86400 * NS_PER_S)
    admin = journal.append(
        BrainAdminRecord(
            at_utc_ns=clock.now_utc_ns(),
            verb=AdminVerb.SIGNIN_START,
            actor="HUMAN",
            device_id="synthetic-unit-device",
            provider_id=P,
            account_id=start.account_id,
            before_sha256="b" * 64,
            after_sha256="c" * 64,
            terms_status=None,
            switch_reason=None,
            code_chars=None,
        )
    )
    return start, session(Channel(journal), clock), add, admin, mint_tip


@pytest.mark.parametrize("discussion", [False, True])
def test_raw6_matches_actual_runner_and_safebox_oracles(tmp_path: Path, discussion: bool) -> None:
    """The existing decision fixtures agree with both independent V2 wire oracles."""
    clock = ManualClock(old.AT_NS)
    with BrainJournal.open(tmp_path, clock, state_digest=provider_state_digest) as journal:
        frame = produced(journal, clock, discussion=discussion)
        assert isinstance(frame, BrainInvocationV2)
        debit, _ = lineage(journal)
        assert isinstance(debit.record, AiDispatchRecord)
        expected_charter = "c" * 64  # The original dispatch fixture's DECISION input.
        assert debit.record.charter_sha256 == expected_charter
        native = frame.context
        assert native.expected_charter_sha256 == expected_charter
        vocab = runner_oracle.CallKind if discussion else runner_oracle.RunKind
        explicit = runner_oracle.CallContext(
            provider_id=native.provider_id,
            runner_uid=native.runner_uid,
            call_id=native.call_id,
            episode_id=native.episode_id,
            kind=vocab(native.kind.value),
            request=frame.request,
            schema_json=frame.output_schema_json,
            probe_only=native.probe_only,
            expected_charter_sha256=expected_charter,
        )
        actual = context.raw_call_bytes(frame)
        assert actual == runner_oracle.encode_call_payload(explicit, frame.request)
        assert actual == safebox_oracle.encode_call(safebox_oracle.decode_call(actual))
        assert not actual.endswith(b"\n")
        payload = json.loads(actual)
        assert payload["version"] == "2"
        assert payload["expected_charter_sha256"] == expected_charter
        assert set(payload) == {
            "call_id",
            "episode_id",
            "kind",
            "role",
            "model",
            "body",
            "version",
            "expected_charter_sha256",
        }


def test_hook_observes_real_fsync_and_recovered_invocation_before_return(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    clock = ManualClock(old.AT_NS)
    phases: list[str] = []
    sync = journal_module._sync

    def observed_sync(fd: int) -> None:
        sync(fd)
        phases.append("actual-fsync")

    monkeypatch.setattr(journal_module, "_sync", observed_sync)
    with BrainJournal.open(tmp_path, clock, state_digest=provider_state_digest) as journal:
        journal.append(old.sample_records()[RecordKind.CYCLE_STARTED])
        job = forecast_job()
        debit = dispatch(job, clock)
        debit_entry = journal.append(debit)

        class Publisher:
            def __init__(self) -> None:
                self.clock = clock

            def publish_invocation(
                self,
                frame: NativeBrainInvocation,
                dispatch_entry: JournalEntry,
                invocation: JournalEntry,
            ) -> None:
                assert phases[-1] == "actual-fsync"
                assert dispatch_entry == debit_entry
                assert journal.replay()[-1] == invocation
                assert type(invocation.record) is AiInvocationRecordV3
                assert isinstance(frame, BrainInvocationV2)
                assert frame.context.expected_charter_sha256 == debit.charter_sha256
                assert invocation.record.context == frame.context
                phases.append("published-after-fsync")

        CoreInvocationProducer(journal, clock, publisher=Publisher()).produce(
            job,
            session(Channel(journal), clock),
            debit,
        )
        assert phases[-1] == "published-after-fsync"
    with BrainJournal.open(tmp_path, clock, state_digest=provider_state_digest) as reopened:
        assert type(reopened.replay()[-1].record) is AiInvocationRecordV3


def test_runtime_publication_refusal_sends_nothing_and_keeps_durable_debit(
    tmp_path: Path, owned_status_files: Path
) -> None:
    async def scenario() -> None:
        clock = ManualClock(old.AT_NS)
        directory = tmp_path / "journal"
        directory.mkdir(mode=0o700)
        with BrainJournal.open(directory, clock, state_digest=provider_state_digest) as journal:
            runtime = owner(journal, clock)

            async with status_data.owned_runtime(
                runtime, owned_status_files, tmp_path
            ) as status_owner:

                class Refuser:
                    def __init__(self) -> None:
                        self.clock = clock

                    def publish_invocation(
                        self,
                        frame: NativeBrainInvocation,
                        dispatch_entry: JournalEntry,
                        invocation: JournalEntry,
                    ) -> None:
                        assert frame.context.dispatch_record_hash == dispatch_entry.record_hash
                        assert invocation in journal.replay()
                        raise RuntimeRefusedError("synthetic-publication-failure")

                producer = CoreInvocationProducer(journal, clock, publisher=Refuser())
                runtime.bind_invocations(producer)
                channel = Channel(journal)
                completed = await status_owner.connect(channel)
                current = completed.session
                await runtime.start()
                job = replace(
                    probe(clock, account=completed.account), invocation=InvocationIntent.probe()
                )
                future = runtime.submit(job)
                with pytest.raises(RuntimeRefusedError, match="DELIVERY_UNCERTAIN"):
                    await asyncio.wait_for(future, 1)
                assert channel.sent.empty()
                assert runtime.budget.view(P).hour == 1
                assert runtime.budget.view(P).in_flight == 1
                assert (
                    len([e for e in journal.replay() if type(e.record) is AiInvocationRecord]) == 1
                )
                debit = lineage(journal)[0].record
                assert type(debit) is AiDispatchRecord
                with pytest.raises(RuntimeRefusedError, match="DURABLE_INVOCATION_DEBIT_REQUIRED"):
                    producer.produce(job, current, debit)
                await runtime.close()

    asyncio.run(scenario())


def test_call_publishes_closed_metadata_and_replay_preserves_original(
    files: Path, tmp_path: Path
) -> None:
    clock = ManualClock(old.AT_NS, 123)
    journal_path = tmp_path / "journal"
    journal_path.mkdir(mode=0o700)
    with BrainJournal.open(journal_path, clock, state_digest=provider_state_digest) as journal:
        frame = produced(journal, clock)
        publisher = context.AccountContextPublisher(journal, clock, IdentityData())
        publisher.publish_invocation(frame, *lineage(journal))
        targets = list((files / "calls").iterdir())
        assert len(targets) == 1
        data = targets[0].read_bytes()
        value = json.loads(data)
        assert set(value) == _FIELDS
        assert (
            value["call_payload_sha256"]
            == hashlib.sha256(context.raw_call_bytes(frame)).hexdigest()
        )
        assert value["episode_id"] is None
        assert value["expires_mono_ns"] - value["issued_mono_ns"] == 150 * NS_PER_S
        assert targets[0].name == f"{frame.context.call_id}.{value['call_payload_sha256']}.json"
        assert stat.S_IMODE(targets[0].lstat().st_mode) == 0o444
        assert targets[0].lstat().st_nlink == 1
        assert data.endswith(b"\n")
        assert data.isascii()
        assert b"system_text" not in data
        assert b"schema_json" not in data
        with pytest.raises(RuntimeRefusedError, match="ACCOUNT_CONTEXT_UNAVAILABLE"):
            publisher.publish_invocation(frame, *lineage(journal))
        assert targets[0].read_bytes() == data


@pytest.mark.parametrize("case", ["expiry", "future", "foreign", "schema", "kind"])
def test_stale_foreign_or_changed_composite_never_publishes(
    files: Path,
    tmp_path: Path,
    case: str,
) -> None:
    clock = ManualClock(old.AT_NS)
    journal_path = tmp_path / "journal"
    journal_path.mkdir(mode=0o700)
    with BrainJournal.open(journal_path, clock, state_digest=provider_state_digest) as journal:
        frame = produced(journal, clock)
        debit, invocation = lineage(journal)
        if case == "expiry":
            clock.advance_ns(151 * NS_PER_S)
        elif case == "future":
            clock.step_utc_ns(-NS_PER_S)
        elif case == "foreign":
            invocation = JournalEntry.seal("d" * 64, invocation.record)
        elif case == "schema":
            frame = frame.model_copy(update={"output_schema_json": "{}"})
        else:
            frame = frame.model_copy(
                update={"context": frame.context.model_copy(update={"kind": "FINAL"})}
            )
        publisher = context.AccountContextPublisher(journal, clock, IdentityData())
        with pytest.raises(RuntimeRefusedError, match="ACCOUNT_CONTEXT_UNAVAILABLE"):
            publisher.publish_invocation(frame, debit, invocation)
        assert list((files / "calls").iterdir()) == []


@pytest.mark.parametrize("case", ["symlink", "hardlink", "writable", "fifo"])
def test_real_unsafe_existing_target_is_preserved_and_refused(
    files: Path,
    tmp_path: Path,
    case: str,
) -> None:
    clock = ManualClock(old.AT_NS)
    journal_path = tmp_path / "journal"
    journal_path.mkdir(mode=0o700)
    with BrainJournal.open(journal_path, clock, state_digest=provider_state_digest) as journal:
        frame = produced(journal, clock)
        digest = hashlib.sha256(context.raw_call_bytes(frame)).hexdigest()
        target = files / "calls" / f"{frame.context.call_id}.{digest}.json"
        if case == "symlink":
            original = files / "untouched-data"
            original.write_bytes(b"untouched")
            target.symlink_to(original)
        elif case == "fifo":
            os.mkfifo(target)
        else:
            target.write_bytes(b"untouched")
            target.chmod(0o444 if case == "hardlink" else 0o644)
            if case == "hardlink":
                os.link(target, files / "other-link")
        stamp = target.lstat()
        with pytest.raises(RuntimeRefusedError, match="ACCOUNT_CONTEXT_UNAVAILABLE"):
            context.AccountContextPublisher(journal, clock, IdentityData()).publish_invocation(
                frame,
                *lineage(journal),
            )
        assert context._file_identity(target.lstat()) == context._file_identity(stamp)
        assert list(target.parent.glob(".account.*")) == []


def test_real_directory_replacement_between_write_and_publish_refuses(
    files: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    clock = ManualClock(old.AT_NS)
    journal_path = tmp_path / "journal"
    journal_path.mkdir(mode=0o700)
    original_write = context._write_all

    def replace_parent(fd: int, data: bytes) -> None:
        original_write(fd, data)
        (files / "calls").rename(files / "retained-original-calls")
        (files / "calls").mkdir(mode=0o755)

    with BrainJournal.open(journal_path, clock, state_digest=provider_state_digest) as journal:
        frame = produced(journal, clock)
        monkeypatch.setattr(context, "_write_all", replace_parent)
        with pytest.raises(RuntimeRefusedError, match="ACCOUNT_CONTEXT_UNAVAILABLE"):
            context.AccountContextPublisher(journal, clock, IdentityData()).publish_invocation(
                frame,
                *lineage(journal),
            )
        assert list((files / "calls").iterdir()) == []
        assert list((files / "retained-original-calls").iterdir()) == []


@pytest.mark.parametrize("rollover", [False, True])
def test_login_real_journal_prefix_and_staging_permit_then_exact_retirement(
    files: Path,
    tmp_path: Path,
    rollover: bool,
) -> None:
    clock = ManualClock(old.AT_NS, 123)
    journal_path = tmp_path / "journal"
    journal_path.mkdir(mode=0o700)
    with BrainJournal.open(journal_path, clock, state_digest=provider_state_digest) as journal:
        start, current, add, admin, mint = login_lineage(journal, clock, rollover=rollover)
        publisher = context.AccountContextPublisher(journal, clock, IdentityData())
        receipt = publisher.publish_login(start, current, add, admin, mint_tip=mint)
        path = files / receipt.context_ref
        data = path.read_bytes()
        value = json.loads(data)
        assert set(value) == _LOGIN_FIELDS
        assert value["expires_mono_ns"] - value["issued_mono_ns"] == 300 * NS_PER_S
        assert value["account_add_record_hash"] == add.record_hash
        assert value["signin_admin_record_hash"] == admin.record_hash
        assert receipt.context_sha256 == hashlib.sha256(data).hexdigest()
        with pytest.raises(RuntimeRefusedError, match="ACCOUNT_CONTEXT_UNAVAILABLE"):
            publisher.retire_login(P, "sgn_" + "0" * 26)
        assert path.read_bytes() == data
        # A refused foreign retirement latches publication, but exact cleanup is still available.
        publisher.retire_login(P, start.session_id)
        assert not path.exists()
        publisher.retire_login(P, start.session_id)


def test_login_mint_prefix_rejects_intervening_human_record(files: Path, tmp_path: Path) -> None:
    clock = ManualClock(old.AT_NS)
    journal_path = tmp_path / "journal"
    journal_path.mkdir(mode=0o700)
    with BrainJournal.open(journal_path, clock, state_digest=provider_state_digest) as journal:
        start, current, add, admin, _mint = login_lineage(journal, clock)
        earlier = add.prev_hash
        forged = start.model_copy(
            update={
                "session_id": signin_session_id_of(P, start.account_id, earlier),
            }
        )
        with pytest.raises(RuntimeRefusedError, match="ACCOUNT_CONTEXT_UNAVAILABLE"):
            context.AccountContextPublisher(journal, clock, IdentityData()).publish_login(
                forged,
                current,
                add,
                admin,
                mint_tip=earlier,
            )
        assert list((files / "login").iterdir()) == []


class Retirer:
    def __init__(self, clock: Clock, *, fail: bool) -> None:
        self.clock, self.fail = clock, fail
        self.calls: list[tuple[ProviderId, str]] = []

    def retire_login(self, provider: ProviderId, core_signin_session_id: str) -> None:
        self.calls.append((provider, core_signin_session_id))
        if self.fail:
            raise OSError("synthetic-retirement-failure")


def login_runtime(
    journal: BrainJournal,
    clock: ManualClock,
    retirer: Retirer,
) -> tuple[BrainRuntime, Channel, Session, SignInStart]:
    runtime = owner(journal, clock)
    runtime.bind_login_contexts(retirer)
    channel = Channel(journal)
    current = connect(runtime, channel)
    start = SignInStart(
        session_id=signin_session_id_of(P, forecast_job().request.account_id, journal.tip),
        account_id=forecast_job().request.account_id,
    )
    runtime.signin_start(start.session_id, P, start.account_id)
    return runtime, channel, current, start


@pytest.mark.parametrize("event", ["cancel", "terminal", "detach", "close"])
@pytest.mark.parametrize("fail", [False, True])
def test_retirement_failure_never_discards_actual_cancel_detach_or_close(
    tmp_path: Path,
    event: str,
    fail: bool,
) -> None:
    async def scenario() -> None:
        clock = ManualClock(old.AT_NS)
        with BrainJournal.open(tmp_path, clock, state_digest=provider_state_digest) as journal:
            retirer = Retirer(clock, fail=fail)
            runtime, channel, current, start = login_runtime(journal, clock, retirer)
            if event == "cancel":
                await runtime._flush()
                runtime.signin_cancel(P, start.session_id)
                await runtime._flush()
                frames = [channel.sent.get_nowait(), channel.sent.get_nowait()]
                assert [frame.verb for frame in frames] == [
                    LinkVerb.SIGNIN_START,
                    LinkVerb.SIGNIN_CANCEL,
                ]
            elif event == "terminal":
                runtime.signin_event(
                    current,
                    SignInEvent(
                        session_id=start.session_id,
                        provider_id=P,
                        account_id=start.account_id,
                        state=SignInState.CANCELLED,
                        url=None,
                        user_code=None,
                        needs_paste=False,
                        expires_utc_ns=None,
                        reason=None,
                    ),
                )
                view = runtime.signin_view(start.session_id)
                assert view is not None
                assert view.state is SignInState.CANCELLED
            elif event == "detach":
                runtime.detach(current)
                assert runtime.signin_view(start.session_id) is None
                assert not runtime._sessions
                assert not runtime._outbox
            elif fail:
                with pytest.raises(
                    RuntimeRefusedError, match="LOGIN_CONTEXT_RETIREMENT_UNCONFIRMED"
                ):
                    await runtime.close()
            else:
                await runtime.close()
            assert retirer.calls == [(P, start.session_id)]
            if fail:
                assert not runtime.available
                with pytest.raises(
                    RuntimeRefusedError, match="LOGIN_CONTEXT_RETIREMENT_UNCONFIRMED"
                ):
                    runtime.check_context_retirement()
            else:
                runtime.check_context_retirement()
            if event == "close":
                assert not runtime._sessions
                assert not runtime._signins
                assert runtime._closed
            elif fail:
                with pytest.raises(
                    RuntimeRefusedError, match="LOGIN_CONTEXT_RETIREMENT_UNCONFIRMED"
                ):
                    await runtime.close()
            else:
                await runtime.close()

    asyncio.run(scenario())


def test_different_clock_is_refused_before_any_bind_or_effect(tmp_path: Path) -> None:
    clock, other = ManualClock(old.AT_NS), ManualClock(old.AT_NS)
    with BrainJournal.open(tmp_path, clock, state_digest=provider_state_digest) as journal:
        publisher = context.AccountContextPublisher(journal, other, IdentityData())
        with pytest.raises(RuntimeRefusedError, match="CORE_INVOCATION_OWNER_REQUIRED"):
            CoreInvocationProducer(journal, clock, publisher=publisher)
        with pytest.raises(RuntimeRefusedError, match="CORE_LOGIN_CONTEXT_OWNER_REQUIRED"):
            owner(journal, clock).bind_login_contexts(Retirer(other, fail=False))
        assert journal.replay() == ()


@pytest.mark.parametrize("failure", ["file", "directory"])
def test_actual_context_fsync_failure_latches_without_replacing_durable_identity(
    files: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    failure: str,
) -> None:
    clock = ManualClock(old.AT_NS)
    journal_path = tmp_path / "journal"
    journal_path.mkdir(mode=0o700)
    with BrainJournal.open(journal_path, clock, state_digest=provider_state_digest) as journal:
        frame = produced(journal, clock)
        entries = journal.replay()
        publisher = context.AccountContextPublisher(journal, clock, IdentityData())
        original = os.fsync
        refused: list[int] = []

        def fail_sync(fd: int) -> None:
            if stat.S_ISDIR(os.fstat(fd).st_mode) == (failure == "directory"):
                refused.append(fd)
                raise OSError("synthetic-durable-write-failure")
            original(fd)

        monkeypatch.setattr(os, "fsync", fail_sync)
        with pytest.raises(RuntimeRefusedError, match="ACCOUNT_CONTEXT_UNAVAILABLE"):
            publisher.publish_invocation(frame, *lineage(journal))
        assert refused
        assert journal.replay() == entries
        assert list((files / "calls").glob(".account.*")) == []
        targets = list((files / "calls").glob("cal_*.json"))
        assert len(targets) == (1 if failure == "directory" else 0)
        with pytest.raises(RuntimeRefusedError, match="ACCOUNT_CONTEXT_UNAVAILABLE"):
            publisher.publish_invocation(frame, *lineage(journal))
        assert list((files / "calls").glob("cal_*.json")) == targets


@pytest.mark.parametrize("changed", ["boot", "time-domain"])
def test_identity_change_during_actual_write_is_not_published(
    files: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    changed: str,
) -> None:
    clock = ManualClock(old.AT_NS)
    journal_path = tmp_path / "journal"
    journal_path.mkdir(mode=0o700)
    identity = IdentityData()
    original = context._write_all

    def change_identity(fd: int, data: bytes) -> None:
        original(fd, data)
        identity.value = context.ContextIdentity(
            "11234567-0123-4567-89ab-0123456789ab" if changed == "boot" else _IDENTITY.boot_id,
            "time:[123]" if changed == "time-domain" else _IDENTITY.time_namespace,
        )

    with BrainJournal.open(journal_path, clock, state_digest=provider_state_digest) as journal:
        frame = produced(journal, clock)
        monkeypatch.setattr(context, "_write_all", change_identity)
        with pytest.raises(RuntimeRefusedError, match="ACCOUNT_CONTEXT_UNAVAILABLE"):
            context.AccountContextPublisher(journal, clock, identity).publish_invocation(
                frame,
                *lineage(journal),
            )
        assert list((files / "calls").iterdir()) == []


@pytest.mark.parametrize(("deadline_s", "expected_s"), [(10, 10), (600, 300)])
def test_call_deadline_and_staging_cap_both_narrow_actual_window(
    files: Path,
    tmp_path: Path,
    deadline_s: int,
    expected_s: int,
) -> None:
    clock = ManualClock(old.AT_NS, 42)
    journal_path = tmp_path / "journal"
    journal_path.mkdir(mode=0o700)
    with BrainJournal.open(journal_path, clock, state_digest=provider_state_digest) as journal:
        frame = produced(journal, clock, deadline_s=deadline_s)
        context.AccountContextPublisher(journal, clock, IdentityData()).publish_invocation(
            frame,
            *lineage(journal),
        )
        data = json.loads(next((files / "calls").iterdir()).read_bytes())
        assert data["issued_mono_ns"] == 42
        assert data["expires_mono_ns"] == 42 + expected_s * NS_PER_S


def test_retired_foreign_runner_never_retires_current_permit(tmp_path: Path) -> None:
    async def scenario() -> None:
        clock = ManualClock(old.AT_NS)
        with BrainJournal.open(tmp_path, clock, state_digest=provider_state_digest) as journal:
            retirer = Retirer(clock, fail=False)
            runtime, _channel, current, start = login_runtime(journal, clock, retirer)
            foreign = replace(current, channel=Channel(journal))
            runtime.detach(foreign)
            assert retirer.calls == []
            assert runtime.runner_session(P) is current
            assert runtime.signin_view(start.session_id) is not None
            await runtime.close()
            assert retirer.calls == [(P, start.session_id)]

    asyncio.run(scenario())


@pytest.mark.parametrize("mode", ["ro", "missing", "duplicate", "malformed"])
def test_mountinfo_data_requires_exact_single_writable_mount(mode: str) -> None:
    row = "1 2 0:3 / /run/trader-brain-context rw,nosuid - tmpfs tmpfs rw\n"
    if mode == "ro":
        row = row.replace("rw", "ro")
    elif mode == "missing":
        row = row.replace("/run/trader-brain-context", "/run/unrelated")
    elif mode == "duplicate":
        row += row
    else:
        row = "bad data\n"
    with pytest.raises(RuntimeRefusedError, match="ACCOUNT_CONTEXT_UNAVAILABLE"):
        context._writable_mount(row.encode("ascii"))


def test_actual_wrong_uid_fails_before_any_protected_path_open(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    if os.getuid() == os.geteuid() == 1001:
        pytest.skip("negative requires the actual test uid to differ from Core")
    touched: list[object] = []

    def unexpected_open(*args: object, **kwargs: object) -> int:
        touched.extend((args, kwargs))
        raise AssertionError("wrong uid reached protected paths")

    monkeypatch.setattr(os, "open", unexpected_open)
    with pytest.raises(RuntimeRefusedError, match="ACCOUNT_CONTEXT_UNAVAILABLE"):
        context._Directories("calls")
    assert touched == []
