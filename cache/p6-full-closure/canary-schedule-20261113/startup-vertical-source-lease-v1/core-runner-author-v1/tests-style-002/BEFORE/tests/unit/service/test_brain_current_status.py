"""Real Core owners/Journal/Admin/files, with explicit installation/peer DATA leaves.

No SIGNIN, native peer approval, Root claim, credential read or CLI execution is
invented. Typed reports/channels are DATA, not production cleanup attestations.
"""

from __future__ import annotations

import asyncio
import hashlib
from contextlib import asynccontextmanager
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING, cast

import pytest

from tests.unit.brain import record_builders as old
from tests.unit.brain.test_runtime import Channel
from tests.unit.service import brain_status_fixture as status_data
from tests.unit.service.brain_status_fixture import owned_status_files as owned_status_files  # noqa: PLC0414 -- Existing actual-file DATA ownership fixture, unchanged defaults.
from tests.unit.service.canary_status_fixture import P, TREE, _base, action, applied
from tests.unit.service.test_brain_installation import _projection
from trader.agent.brain.accounts import AccountBook
from trader.agent.brain.journal import BrainJournal
from trader.agent.brain.providers_state import provider_state_digest
from trader.agent.brain.runtime import BrainRuntime, CoreInvocationProducer, RuntimeRefusedError
from trader.config.secret_scan import looks_like_secret
from trader.sys.service import brain
from trader.sys.service import brain_installation as reader
from trader.sys.service.server import BrainServer
from trader.sys.service.brain_status_listener import BrainStatusListener
from trader.sys.service.brain_account_context import AccountContextPublisher
from trader.sys.service.brain_admin import BrainAdmin, SettingsFile, snapshot
from trader.sys.service.brain_current_status import CurrentStatusOwner
from trader.sys.service.brain_canary import HumanCanaryOwner
from trader.sys.service.brain_canary_schedule import AutomaticCanaryOwner
from tests.unit.service.test_brain_installation_factory import Log
from trader.sys.service.brain_status_current import (
    CoreStatusCurrentProducer,
    StatusCurrentUnavailableError,
)
from trader.sys.service.brain_status_query import StatusCurrentQuery
from trader_domain import brain_adminwire as aw
from trader_domain.brain_ids import current_status_operation_id_of
from trader_domain.brain_records import AdminVerb, AiCallRecord, AiDispatchRecord, BrainAdminRecord
from trader_domain.brain_specs import CODEX_SPEC
from trader_domain.brain_wire import (
    AccountStatusCheckV2,
    AccountStatusReportV2,
    BrainReason,
    LinkVerb,
    RunnerHello,
)
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.clock import NS_PER_S, ManualClock

if TYPE_CHECKING:
    from collections.abc import AsyncIterator
    from pathlib import Path

    from trader.agent.brain.runtime import Session


class InstallationData:
    """Retain original guarded-reader codec; only its native IO leaves are DATA."""

    def __init__(self, path: Path, clock: ManualClock, patch: pytest.MonkeyPatch) -> None:
        self.path, self.clock = path, clock
        self.value = _projection()
        kernel = status_data._IdentityData().measure()
        self.value.update(boot_id=kernel.boot_id, time_namespace=kernel.time_namespace)
        row = next(
            r
            for r in cast("list[dict[str, object]]", self.value["observations"])
            if r["provider_id"] == P.value
        )
        row.update(tree_sha256=TREE, tree_pin_sha256=TREE)
        self.value["observations"] = [row]
        self.refresh()
        mount = path.with_suffix(".mountinfo")
        mount.write_bytes(b"1 2 0:3 / /run/trader-brain-installed ro - tmpfs none ro\n")
        patch.setattr(reader, "MOUNTINFO", mount)
        patch.setattr(reader, "_boot_id", lambda: kernel.boot_id)
        patch.setattr(reader, "_time_namespace", lambda: kernel.time_namespace)
        patch.setattr(reader, "_protected_projection", path.read_bytes)

    def refresh(self) -> None:
        self.value["published_mono_ns"] = self.clock.monotonic_ns()
        for row in cast("list[dict[str, object]]", self.value["observations"]):
            row["measured_mono_ns"] = self.clock.monotonic_ns()
        self.path.write_bytes(canonical_bytes(self.value) + b"\n")

    def change_release(self) -> None:
        cast("dict[str, object]", self.value["release"])["seq"] = 8
        for row in cast("list[dict[str, object]]", self.value["observations"]):
            row["seq"] = 8
        self.refresh()


@dataclass
class StartupData:
    clock: ManualClock
    journal: BrainJournal
    runtime: BrainRuntime
    files: SettingsFile
    admin: BrainAdmin
    contexts: AccountContextPublisher
    producer: CoreStatusCurrentProducer
    owner: CurrentStatusOwner
    channel: Channel
    session: Session
    account: str
    installation: InstallationData
    root: Path
    listener: BrainStatusListener
    server: BrainServer

    @property
    def path(self) -> Path:
        return self.root / "status" / f"{P.value}.json"

    async def check(self) -> AccountStatusCheckV2:
        self.owner.notify_startup(self.session)
        async with asyncio.timeout(2):
            frame = await self.channel.sent.get()
        assert frame.verb is LinkVerb.ACCOUNT_CHECK
        assert type(frame.body) is AccountStatusCheckV2
        return frame.body

    def report(self, check: AccountStatusCheckV2, **changed: object) -> AccountStatusReportV2:
        fields = {
            "operation_version": 2,
            "operation_id": check.operation_id,
            "context_sha256": check.context_sha256,
            "provider_id": P,
            "account_id": self.account,
            "installed": True,
            "cli_version": self.session.hello.cli_version,
            "tree_sha256": self.session.hello.tree_sha256,
            "version_ok": True,
            "signed_in": True,
            "auth_method": "chatgpt",
            "reason": None,
            "observed_utc_ns": self.clock.now_utc_ns(),
        }
        return AccountStatusReportV2.model_validate({**fields, **changed}, strict=True)


@asynccontextmanager
async def startup_data(
    tmp_path: Path,
    root: Path,
    patch: pytest.MonkeyPatch,
    *,
    activated: bool = True,
    cleanup_debt: bool = False,
) -> AsyncIterator[StartupData]:
    clock = ManualClock(old.AT_NS, NS_PER_S)
    journal_dir, settings_dir = tmp_path / "startup-journal", tmp_path / "startup-settings"
    journal_dir.mkdir(mode=0o700)
    settings_dir.mkdir(mode=0o700)
    base = _base(model_set=True)
    policy, models = snapshot(base)
    with BrainJournal.open(journal_dir, clock, state_digest=provider_state_digest) as journal:
        runtime = BrainRuntime(
            journal,
            clock,
            policy,
            {P: replace(CODEX_SPEC, tree_sha256=TREE)},
            models,
            prompt_guard=looks_like_secret,
            charter_hash=None,
        )
        contexts = AccountContextPublisher(journal, clock, status_data._IdentityData())
        runtime.bind_login_contexts(contexts)
        runtime.bind_status_contexts(contexts)
        files = SettingsFile(settings_dir, journal, base)
        admin = BrainAdmin(base, runtime, files, contexts=contexts)
        account = applied(admin.handle(action(AdminVerb.ACCOUNT_ADD))).account_id
        assert account is not None
        if activated:
            applied(admin.handle(action(AdminVerb.ACCOUNT_ACTIVATE, account=account)))
        enabled = admin.handle(
            aw.AdminWriteV2(
                v=2,
                request_id="startup-HUMAN-enable-DATA",
                verb=AdminVerb.PROVIDER_ENABLE,
                device_id="synthetic-human-device",
                provider_id=P,
                if_settings_sha256=files.current_digest,
                changes=(),
            )
        )
        assert type(enabled) is aw.AdminStateV2 and enabled.state == "APPLIED"
        invocation = CoreInvocationProducer(journal, clock, publisher=contexts)
        runtime.bind_invocations(invocation)
        listener = BrainStatusListener(runtime, contexts, timeout_ms=1000)
        producer = listener.producer
        server = BrainServer(runtime, path=tmp_path / "startup-brain.sock", socket_gid=0)
        owner = brain._bind_current_status(server, files, contexts, listener)
        channel = Channel(journal)
        session = runtime.attach(
            1133,
            RunnerHello(
                provider_id=P,
                cli_version=CODEX_SPEC.version_pin,
                tree_sha256=TREE,
                start_nonce="0123456789abcdef0123456789abcdef",
            ),
            channel,
        )
        installation = InstallationData(tmp_path / "startup-installation-DATA.json", clock, patch)
        await runtime.start()
        owner.start()
        try:
            yield StartupData(
                clock,
                journal,
                runtime,
                files,
                admin,
                contexts,
                producer,
                owner,
                channel,
                session,
                account,
                installation,
                root,
                listener,
                server,
            )
        finally:
            owner.begin_close()
            try:
                if cleanup_debt:
                    with pytest.raises(RuntimeRefusedError, match="STATUS_CLEANUP_UNCONFIRMED"):
                        await runtime.close()
                else:
                    await runtime.close()
            finally:
                files.close()


def test_original_constructor_and_completed_startup_have_no_signin_or_paid_side_effect(
    tmp_path: Path,
    owned_status_files: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def run() -> None:
        async with startup_data(tmp_path, owned_status_files, monkeypatch) as value:
            before = value.journal.replay()
            check = await value.check()
            intent = value.runtime.pending_current_status(value.session, check.operation_id)
            assert intent is not None
            operation = intent.operation
            active = AccountBook.of(value.journal).current(P, value.clock.now_utc_ns())
            assert active is not None and active.generation >= 1
            assert (operation.activation_record_hash, operation.context_generation) == (
                active.record_hash,
                active.generation,
            )
            assert check.operation_id == current_status_operation_id_of(operation)
            assert hashlib.sha256(value.path.read_bytes()).hexdigest() == check.context_sha256
            assert not value.runtime._signins and not value.runtime._status_pending
            report = value.report(check)
            value.runtime.account_current_status(value.session, report)
            result = value.runtime._completed_status(value.session, value.account)
            assert type(result) is AccountStatusReportV2 and result == report
            assert not value.path.exists() and not value.runtime._current_status_exchanges
            assert not value.runtime._canaries
            assert value.journal.replay() == before
            assert not any(
                type(entry.record) in {AiCallRecord, AiDispatchRecord} for entry in before
            )
            assert not any(
                type(entry.record) is BrainAdminRecord
                and entry.record.verb is AdminVerb.SIGNIN_START
                for entry in before
            )

    asyncio.run(run())


def test_completed_receipt_survives_original_window_and_same_stable_observation_refresh(
    tmp_path: Path,
    owned_status_files: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def run() -> None:
        async with startup_data(tmp_path, owned_status_files, monkeypatch) as value:
            check = await value.check()
            value.runtime.account_current_status(value.session, value.report(check))
            receipt = value.runtime._status_completed[P, value.account]
            value.clock.advance_ns(301 * NS_PER_S)
            value.installation.refresh()
            value.owner.notify_startup(value.session)
            await value.runtime._flush()
            assert value.runtime._status_completed[P, value.account] is receipt
            assert (
                value.runtime._completed_status(value.session, value.account).operation_id
                == check.operation_id
            )
            assert value.channel.sent.empty() and not value.path.exists()
            assert len(value.owner._attempts) == 1

    asyncio.run(run())


def test_changed_approved_release_refuses_completed_receipt_even_with_same_hello_tree(
    tmp_path: Path,
    owned_status_files: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def run() -> None:
        async with startup_data(tmp_path, owned_status_files, monkeypatch) as value:
            check = await value.check()
            value.runtime.account_current_status(value.session, value.report(check))
            value.installation.change_release()
            with pytest.raises(RuntimeRefusedError, match="SIGNED_IN_CONTEXT_REQUIRED"):
                value.runtime._completed_status(value.session, value.account)
            assert value.channel.sent.empty() and not value.path.exists()

    asyncio.run(run())


def test_current_rpc_pairs_exact_twenty_fields_and_original_observed_bytes(
    tmp_path: Path,
    owned_status_files: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def run() -> None:
        async with startup_data(tmp_path, owned_status_files, monkeypatch) as value:
            check = await value.check()
            request_body = {
                "format": "brain.status-current.request.v2",
                "provider_id": P.value,
                "start_nonce": value.session.hello.start_nonce,
                "nonce": "a" * 32,
                "check": check.model_dump(mode="json"),
            }
            reply = StatusCurrentQuery(value.runtime, value.producer).query(
                canonical_bytes(request_body)
            )
            assert int.from_bytes(reply[:4], "big") == len(reply[4:]) <= 4096
            body = cast("dict[str, object]", loads_strict(reply[4:]))
            assert set(body) == {"format", "nonce", "identity"}
            identity = cast("dict[str, object]", body["identity"])
            assert len(identity) == 20 and "session_id" not in identity
            assert (
                identity["installation_sha256"]
                == identity["observed_installation_sha256"]
                == hashlib.sha256(value.installation.path.read_bytes()).hexdigest()
            )
            assert (
                identity["purpose"] == "STARTUP" and identity["operation_id"] == check.operation_id
            )
            assert identity["release"] == value.installation.value["release"]
            value.runtime.account_current_status(value.session, value.report(check))

    asyncio.run(run())


@pytest.mark.parametrize(
    "changed", ["operation", "context", "account", "version", "tree", "future"]
)
def test_mismatched_report_refuses_then_original_clean_report_completes(
    tmp_path: Path,
    owned_status_files: Path,
    monkeypatch: pytest.MonkeyPatch,
    changed: str,
) -> None:
    async def run() -> None:
        async with startup_data(tmp_path, owned_status_files, monkeypatch) as value:
            check = await value.check()
            choices: dict[str, dict[str, object]] = {
                "operation": {"operation_id": "f" * 64},
                "context": {"context_sha256": "e" * 64},
                "account": {"account_id": "acc_" + "0" * 26},
                "version": {"cli_version": "999.0.0"},
                "tree": {"tree_sha256": "e" * 64},
                "future": {"observed_utc_ns": value.clock.now_utc_ns() + 1},
            }
            fields = choices[changed]
            before = value.path.read_bytes()
            with pytest.raises(RuntimeRefusedError):
                value.runtime.account_current_status(value.session, value.report(check, **fields))
            assert value.path.read_bytes() == before and not value.runtime._status_completed
            value.runtime.account_current_status(value.session, value.report(check))
            assert (
                value.runtime._completed_status(value.session, value.account).operation_id
                == check.operation_id
            )

    asyncio.run(run())


@pytest.mark.parametrize("reason", [None, BrainReason.NOT_SIGNED_IN])
def test_negative_clean_report_retires_permit_without_grant_or_new_window(
    tmp_path: Path,
    owned_status_files: Path,
    monkeypatch: pytest.MonkeyPatch,
    reason: BrainReason | None,
) -> None:
    async def run() -> None:
        async with startup_data(tmp_path, owned_status_files, monkeypatch) as value:
            check = await value.check()
            value.runtime.account_current_status(
                value.session, value.report(check, signed_in=False, auth_method=None, reason=reason)
            )
            value.owner.notify_startup(value.session)
            await value.runtime._flush()
            assert not value.path.exists() and not value.runtime._status_completed
            assert not value.runtime._current_status_exchanges and value.channel.sent.empty()
            assert len(value.owner._attempts) == 1 and not value.runtime._canaries

    asyncio.run(run())


def test_expired_sent_operation_retains_debt_until_actual_correlated_report_only(
    tmp_path: Path,
    owned_status_files: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def run() -> None:
        async with startup_data(tmp_path, owned_status_files, monkeypatch) as value:
            check = await value.check()
            original = value.path.read_bytes()
            value.clock.advance_ns(301 * NS_PER_S)
            value.installation.refresh()
            value.runtime._expire_statuses()
            assert value.path.read_bytes() == original and value.runtime._status_busy(P)
            value.owner.notify_startup(value.session)
            await value.runtime._flush()
            assert value.channel.sent.empty() and len(value.owner._attempts) == 1
            value.runtime.account_current_status(value.session, value.report(check))
            assert not value.runtime._status_busy(P) and not value.path.exists()
            assert not value.runtime._status_completed and not value.runtime._canaries

    asyncio.run(run())


def test_no_effective_human_activation_never_publishes_or_constructs_signin(
    tmp_path: Path,
    owned_status_files: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def run() -> None:
        async with startup_data(
            tmp_path, owned_status_files, monkeypatch, activated=False
        ) as value:
            value.owner.notify_startup(value.session)
            await value.runtime._flush()
            assert value.channel.sent.empty() and not value.path.exists()
            assert not value.runtime._signins and not value.owner._attempts
            assert not value.runtime._current_status_pending

    asyncio.run(run())


@pytest.mark.parametrize("target", ["runtime_method", "producer_method", "owner_pointer"])
def test_changed_actual_owner_refuses_before_substituted_operation_then_restores_healthy(
    tmp_path: Path,
    owned_status_files: Path,
    monkeypatch: pytest.MonkeyPatch,
    target: str,
) -> None:
    async def run() -> None:
        async with startup_data(tmp_path, owned_status_files, monkeypatch) as value:
            calls: list[str] = []
            original = BrainRuntime.runner_session

            def substituted(_runtime: BrainRuntime) -> object:
                calls.append("getter")
                return original.__get__(_runtime, BrainRuntime)

            with monkeypatch.context() as changed:
                if target == "runtime_method":
                    changed.setattr(BrainRuntime, "runner_session", property(substituted))
                elif target == "producer_method":
                    changed.setattr(
                        value.producer, "prepare_startup", lambda _session: calls.append("producer")
                    )
                else:
                    changed.setattr(value.runtime, "_current_status_owner", object())
                with pytest.raises(RuntimeRefusedError):
                    value.owner.notify_startup(value.session)
                assert calls == [] and not value.path.exists() and value.channel.sent.empty()
                assert not value.runtime._current_status_pending
            check = await value.check()
            value.runtime.account_current_status(value.session, value.report(check))
            assert (
                value.runtime._completed_status(value.session, value.account).operation_id
                == check.operation_id
            )

    asyncio.run(run())


def test_same_nonce_reconnect_does_not_mint_a_second_attempt_or_restore_a_receipt(
    tmp_path: Path,
    owned_status_files: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def run() -> None:
        async with startup_data(tmp_path, owned_status_files, monkeypatch) as value:
            check = await value.check()
            value.runtime.account_current_status(value.session, value.report(check))
            value.runtime.detach(value.session)
            second = value.runtime.attach(1133, value.session.hello, value.channel)
            value.owner.notify_startup(second)
            await value.runtime._flush()
            assert len(value.owner._attempts) == 1 and value.channel.sent.empty()
            assert not value.path.exists() and not value.runtime._status_completed
            assert not value.runtime._signins

    asyncio.run(run())


def test_copied_seed_or_intent_cannot_become_original_producer_proof(
    tmp_path: Path,
    owned_status_files: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def run() -> None:
        async with startup_data(tmp_path, owned_status_files, monkeypatch) as value:
            seed = value.producer.prepare_startup(value.session)
            with pytest.raises(StatusCurrentUnavailableError):
                value.producer.revalidate_seed(replace(seed))
            check = await value.check()
            intent = value.runtime.pending_current_status(value.session, check.operation_id)
            assert intent is not None
            with pytest.raises(StatusCurrentUnavailableError):
                value.producer.check_startup_intent(value.session, replace(intent))
            assert value.runtime.pending_current_status(value.session, check.operation_id) is intent
            value.runtime.account_current_status(value.session, value.report(check))

    asyncio.run(run())


def _service(value: StartupData) -> brain.BrainService:
    invocation = value.runtime._invocations
    assert invocation is not None
    human = HumanCanaryOwner(value.runtime, value.files, value.contexts, invocation)
    schedule = AutomaticCanaryOwner(human)
    value.admin.bind_canary(human)
    value.admin.bind_canary_event(schedule.event)
    return brain.BrainService(
        value.runtime,
        value.server,
        value.journal,
        Log(),
        admin=value.admin,
        settings_file=value.files,
        status_listener=value.listener,
        canary_owner=human,
        canary_schedule=schedule,
        current_status_owner=value.owner,
    )


@pytest.mark.parametrize("automatic_primary", [True, False])
def test_real_service_preserves_primary_while_current_and_existing_cleanup_all_run(
    tmp_path: Path,
    owned_status_files: Path,
    monkeypatch: pytest.MonkeyPatch,
    automatic_primary: bool,
) -> None:
    async def run() -> None:
        async with startup_data(tmp_path, owned_status_files, monkeypatch) as value:
            service = _service(value)
            primary, current_error, cleanup_error = (
                LookupError("automatic DATA primary"),
                OSError("current DATA secondary"),
                ValueError("old DATA cleanup"),
            )
            seen: list[str] = []
            original_runtime, original_server, original_journal = (
                BrainRuntime.close,
                BrainServer.close,
                BrainJournal.close,
            )

            async def close_automatic(_owner: AutomaticCanaryOwner) -> None:
                seen.append("automatic")
                if automatic_primary:
                    raise primary

            async def close_current(_owner: CurrentStatusOwner) -> None:
                seen.append("current")
                raise current_error

            async def close_runtime(runtime: BrainRuntime) -> None:
                seen.append("runtime")
                await original_runtime(runtime)
                raise cleanup_error

            async def close_server(server: BrainServer) -> None:
                seen.append("server")
                await original_server(server)

            def close_journal(journal: BrainJournal) -> None:
                seen.append("journal")
                original_journal(journal)

            with monkeypatch.context() as changed:
                changed.setattr(AutomaticCanaryOwner, "close", close_automatic)
                changed.setattr(CurrentStatusOwner, "close", close_current)
                changed.setattr(BrainRuntime, "close", close_runtime)
                changed.setattr(BrainServer, "close", close_server)
                changed.setattr(BrainJournal, "close", close_journal)
                with pytest.raises((LookupError, OSError)) as raised:
                    await service.close()
            assert raised.value is (primary if automatic_primary else current_error)
            assert current_error.__cause__ is cleanup_error
            if automatic_primary:
                assert primary.__cause__ is current_error
            assert seen == ["automatic", "current", "runtime", "server", "journal"]
            assert value.owner._closed and value.runtime._closed and value.server.closing

    asyncio.run(run())


def test_original_service_start_primary_is_retained_when_current_close_also_fails(
    tmp_path: Path,
    owned_status_files: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def run() -> None:
        async with startup_data(tmp_path, owned_status_files, monkeypatch) as value:
            service = _service(value)
            primary, cleanup = LookupError("startup DATA primary"), OSError("current DATA cleanup")
            seen: list[str] = []

            async def start_listener(_listener: BrainStatusListener) -> None:
                seen.append("listener-start")
                raise primary

            async def close_current(_owner: CurrentStatusOwner) -> None:
                seen.append("current-close")
                raise cleanup

            with monkeypatch.context() as changed:
                changed.setattr(BrainStatusListener, "start", start_listener)
                changed.setattr(CurrentStatusOwner, "close", close_current)
                with pytest.raises(LookupError) as raised:
                    await service.start()
            assert raised.value is primary and primary.__cause__ is cleanup
            assert seen == ["listener-start", "current-close"]
            assert service._closed and value.runtime._closed and value.server.closing

    asyncio.run(run())


def test_actual_factory_disposal_keeps_primary_and_attempts_journal_after_files_failure(
    tmp_path: Path,
    owned_status_files: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def run() -> None:
        async with startup_data(tmp_path, owned_status_files, monkeypatch) as value:
            # Dispose a separate real, empty original Journal/SettingsFile pair;
            # the running fixture owners are not substituted or reused as ready.
            directory, settings = tmp_path / "factory-journal", tmp_path / "factory-settings"
            directory.mkdir(mode=0o700)
            settings.mkdir(mode=0o700)
            journal = BrainJournal.open(directory, value.clock, state_digest=provider_state_digest)
            files = SettingsFile(settings, journal, _base(model_set=True))
            primary, cleanup = LookupError("factory DATA primary"), OSError("files DATA cleanup")
            original_files, original_journal = SettingsFile.close, BrainJournal.close
            seen: list[str] = []

            def close_files(owner: SettingsFile) -> None:
                seen.append("files")
                original_files(owner)
                raise cleanup

            def close_journal(owner: BrainJournal) -> None:
                seen.append("journal")
                original_journal(owner)

            with monkeypatch.context() as changed:
                changed.setattr(SettingsFile, "close", close_files)
                changed.setattr(BrainJournal, "close", close_journal)
                with pytest.raises(LookupError) as raised:
                    brain._dispose_failed_factory(None, files, journal, primary)
            assert raised.value is primary and primary.__cause__ is cleanup
            assert seen == ["files", "journal"]

    asyncio.run(run())
