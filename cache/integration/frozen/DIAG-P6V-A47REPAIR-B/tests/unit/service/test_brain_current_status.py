"""Real Core owners/Journal/Admin/files, with explicit installation/peer DATA leaves.

No SIGNIN, native peer approval, Root claim, credential read or CLI execution is
invented. Typed reports/channels are DATA, not production cleanup attestations.
"""

from __future__ import annotations

import asyncio
import gc
import hashlib
import os
import socket
import sys
import weakref
from contextlib import asynccontextmanager
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING, cast

import pytest

from tests.unit.brain import record_builders as old
from tests.unit.brain.test_account_operation_current_rpc import policy_data
from tests.unit.brain.test_account_operation_wire import result_data
from tests.unit.brain.test_admin import published_operation
from tests.unit.brain.test_runtime import Channel
from tests.unit.service import brain_status_fixture as status_data
from tests.unit.service import test_brain_installation_factory as factory_data
from tests.unit.service.brain_status_fixture import owned_status_files as owned_status_files  # noqa: PLC0414 -- Existing actual-file DATA ownership fixture, unchanged defaults.
from tests.unit.service.canary_status_fixture import MODEL, TREE, P, _base, action, applied
from tests.unit.service.test_brain_installation import _projection
from tests.unit.service.test_brain_installation_factory import Log
from trader.agent.brain.accounts import AccountBook
from trader.agent.brain.journal import BrainJournal
from trader.agent.brain.providers_state import provider_state_digest
from trader.agent.brain.runtime import (
    AccountOperationHeldError,
    BrainRuntime,
    CoreInvocationProducer,
    RuntimeRefusedError,
)
from trader.config.secret_scan import looks_like_secret
from trader.sys.service import brain
from trader.sys.service import brain_account_operation as operation_source
from trader.sys.service import brain_installation as reader
from trader.sys.service.brain_account_context import AccountContextPublisher
from trader.sys.service.brain_admin import BrainAdmin, SettingsFile, snapshot
from trader.sys.service.brain_canary import HumanCanaryOwner
from trader.sys.service.brain_canary_schedule import AutomaticCanaryOwner
from trader.sys.service.brain_current_status import CurrentStatusOwner
from trader.sys.service.brain_status_current import (
    CoreStatusCurrentProducer,
    StatusCurrentUnavailableError,
)
from trader.sys.service.brain_status_listener import BrainStatusListener
from trader.sys.service.brain_status_query import StatusCurrentQuery
from trader.sys.service.server import BrainServer
from trader_domain import brain_adminwire as aw
from trader_domain.brain_catalog import UID_OF, ProviderId, VendorPlan
from trader_domain.brain_ids import current_status_operation_id_of
from trader_domain.brain_records import (
    AdminVerb,
    AiCallRecord,
    AiDispatchRecord,
    BrainAdminRecord,
    InstallationObservationRecordV1,
)
from trader_domain.brain_specs import AGY_SPEC, CODEX_SPEC, SPECS, ProviderSpec, StatusParser
from trader_domain.brain_wire import (
    AccountOperationReportV1,
    AccountOperationRequestV1,
    AccountOperationResultV1,
    AccountStatusCheckV1,
    AccountStatusCheckV2,
    AccountStatusReportV1,
    AccountStatusReportV2,
    BrainInvocationV1,
    BrainReason,
    LinkFrame,
    LinkVerb,
    RunnerHello,
    SignInEvent,
    SignInState,
)
from trader_domain.canonical_json import canonical_bytes, canonical_sha256, loads_strict
from trader_domain.clock import NS_PER_S, ManualClock
from trader_harness.supervisor import account_control as runner_current

if TYPE_CHECKING:
    from collections.abc import AsyncIterator
    from pathlib import Path
    from types import FrameType
    from typing import Literal

    from trader.agent.brain.runtime import Session


class InstallationData:
    """Retain original guarded-reader codec; only its native IO leaves are DATA."""

    def __init__(
        self,
        path: Path,
        clock: ManualClock,
        patch: pytest.MonkeyPatch,
        *,
        spec_data: ProviderSpec | None = None,
        initial_release_data: dict[str, object] | None = None,
    ) -> None:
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
        if spec_data is not None:
            assert spec_data == replace(AGY_SPEC, tree_sha256=TREE)
            row.update(
                provider_id=spec_data.provider.value,
                runner_uid=UID_OF[spec_data.provider] + 30,
                cli_uid=UID_OF[spec_data.provider],
                cli_version=spec_data.version_pin,
            )
        if initial_release_data is not None:
            assert type(initial_release_data) is dict
            assert (
                initial_release_data.keys()
                == cast("dict[str, object]", self.value["release"]).keys()
            )
            self.value["release"] = dict(initial_release_data)
            row.update(initial_release_data)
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
        return self.root / "status" / f"{self.session.provider_id.value}.json"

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
            "provider_id": self.session.provider_id,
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


def _enable_startup_provider(
    admin: BrainAdmin,
    runtime: BrainRuntime,
    files: SettingsFile,
    *,
    activated: bool,
    provider: ProviderId = P,
) -> None:
    enabled = admin.handle(
        aw.AdminWriteV2(
            v=2,
            request_id="startup-HUMAN-enable-DATA",
            verb=AdminVerb.PROVIDER_ENABLE,
            device_id="synthetic-human-device",
            provider_id=provider,
            if_settings_sha256=files.current_digest,
            changes=(),
        )
    )
    if activated:
        assert type(enabled) is aw.AdminStateV2
        assert enabled.state == "APPLIED"
    else:
        # Genuine HUMAN enable refuses without an active account. These
        # controls measure joint absent prerequisites, not activation alone.
        assert type(enabled) is aw.AdminRefusedV2
        assert enabled.code == "TERMS_RECORD_REQUIRED"
        assert provider not in runtime.settings.enabled
        assert AccountBook.of(runtime.journal).current(provider, runtime.clock.now_utc_ns()) is None


def _startup_account_data(
    admin: BrainAdmin, files: SettingsFile, provider: ProviderId, *, activated: bool
) -> str:
    add = action(AdminVerb.ACCOUNT_ADD)
    if provider is ProviderId.AGY_CLI:
        # Original compiled unsupported profile, with genuine HUMAN prerequisites.
        roles = admin.handle(
            aw.AdminWriteV2(
                v=2,
                request_id="startup-AGY-role-DATA",
                verb=AdminVerb.ROLES_SET,
                device_id="synthetic-human-device",
                provider_id=provider,
                if_settings_sha256=files.current_digest,
                changes=(
                    aw.SettingChangeV2(
                        key="provider.agy_cli.models.forecaster", value="gemini-3-pro"
                    ),
                ),
            )
        )
        assert type(roles) is aw.AdminStateV2
        assert roles.state == "APPLIED"
        add = add.model_copy(update={"provider_id": provider, "plan": VendorPlan.GEMINI_AI_PRO})
    account = applied(admin.handle(add)).account_id
    assert account is not None
    if activated:
        activate = action(AdminVerb.ACCOUNT_ACTIVATE, account=account)
        if provider is not P:
            activate = activate.model_copy(update={"provider_id": provider})
        applied(admin.handle(activate))
    return account


async def _native_history_data(
    runtime: BrainRuntime,
    server: BrainServer,
    contexts: AccountContextPublisher,
) -> brain._InstallationOwner:
    native_owner = brain._bind_installation_owner(runtime, server, Log())
    operations = operation_source.AccountOperationOwner(runtime, contexts)
    runtime.bind_account_operation_retirement(operations)
    operations.recover()
    restored = await native_owner.refresh()
    assert restored  # Native mechanics with ordinary UID/reader DATA, not role approval.
    return native_owner


@asynccontextmanager
async def startup_data(
    tmp_path: Path,
    root: Path,
    patch: pytest.MonkeyPatch,
    *,
    activated: bool = True,
    cleanup_debt: bool = False,
    spec_data: ProviderSpec | None = None,
    initial_release_data: dict[str, object] | None = None,
) -> AsyncIterator[StartupData]:
    clock = ManualClock(old.AT_NS, NS_PER_S)
    journal_dir, settings_dir = tmp_path / "startup-journal", tmp_path / "startup-settings"
    journal_dir.mkdir(mode=0o700)
    settings_dir.mkdir(mode=0o700)
    base = _base(model_set=True)
    spec = replace(CODEX_SPEC, tree_sha256=TREE) if spec_data is None else spec_data
    provider = spec.provider
    policy, models = snapshot(base)
    with BrainJournal.open(journal_dir, clock, state_digest=provider_state_digest) as journal:
        runtime = BrainRuntime(
            journal,
            clock,
            policy,
            {
                **{provider: replace(spec, tree_sha256=None) for provider, spec in SPECS.items()},
                provider: spec,
            },
            models,
            prompt_guard=looks_like_secret,
            charter_hash=None,
        )
        contexts = AccountContextPublisher(journal, clock, status_data._IdentityData())
        runtime.bind_login_contexts(contexts)
        runtime.bind_status_contexts(contexts)
        files = SettingsFile(settings_dir, journal, base)
        admin = BrainAdmin(base, runtime, files, contexts=contexts)
        account = _startup_account_data(admin, files, provider, activated=activated)
        _enable_startup_provider(admin, runtime, files, activated=activated, provider=provider)
        invocation = CoreInvocationProducer(journal, clock, publisher=contexts)
        runtime.bind_invocations(invocation)
        listener = BrainStatusListener(runtime, contexts, timeout_ms=1000)
        producer = listener.producer
        server = BrainServer(runtime, path=tmp_path / "brain.sock", socket_gid=0)
        installation = InstallationData(
            tmp_path / "startup-installation-DATA.json",
            clock,
            patch,
            spec_data=spec_data,
            initial_release_data=initial_release_data,
        )
        native_owner = await _native_history_data(runtime, server, contexts)
        history = native_owner._history
        assert history is not None
        owner = brain._bind_current_status(server, files, contexts, listener, history)
        channel = Channel(journal)
        session = runtime.attach(
            UID_OF[provider] + 30,
            RunnerHello(
                provider_id=provider,
                cli_version=spec.version_pin,
                tree_sha256=TREE,
                start_nonce="0123456789abcdef0123456789abcdef",
            ),
            channel,
        )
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
            native_owner.begin_close()
            # This rig never starts native owner tasks or a BrainServer listener;
            # direct Runtime Channel DATA is not physical retirement/cohort proof.
            try:
                if cleanup_debt:
                    with pytest.raises(
                        RuntimeRefusedError,
                        match=r"STATUS_(?:CLEANUP|CONTEXT_RETIREMENT)_UNCONFIRMED",
                    ):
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
            assert active is not None
            assert active.generation >= 1
            assert (operation.activation_record_hash, operation.context_generation) == (
                active.record_hash,
                active.generation,
            )
            assert check.operation_id == current_status_operation_id_of(operation)
            assert hashlib.sha256(value.path.read_bytes()).hexdigest() == check.context_sha256
            assert not value.runtime._signins
            assert not value.runtime._status_pending
            report = value.report(check)
            value.runtime.account_current_status(value.session, report)
            result = value.runtime._completed_status(value.session, value.account)
            assert type(result) is AccountStatusReportV2
            assert result == report
            assert not value.path.exists()
            assert not value.runtime._current_status_exchanges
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
            assert value.channel.sent.empty()
            assert not value.path.exists()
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
            with pytest.raises(RuntimeRefusedError, match=r"^INSTALLATION_UNAVAILABLE$"):
                value.runtime._completed_status(value.session, value.account)
            assert value.channel.sent.empty()
            assert not value.path.exists()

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
            assert len(identity) == 20
            assert "session_id" not in identity
            assert (
                identity["installation_sha256"]
                == identity["observed_installation_sha256"]
                == hashlib.sha256(value.installation.path.read_bytes()).hexdigest()
            )
            assert identity["purpose"] == "STARTUP"
            assert identity["operation_id"] == check.operation_id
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
            assert value.path.read_bytes() == before
            assert not value.runtime._status_completed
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
            assert not value.path.exists()
            assert not value.runtime._status_completed
            assert not value.runtime._current_status_exchanges
            assert value.channel.sent.empty()
            assert len(value.owner._attempts) == 1
            assert not value.runtime._canaries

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
            assert value.path.read_bytes() == original
            assert value.runtime._status_busy(P)
            value.owner.notify_startup(value.session)
            await value.runtime._flush()
            assert value.channel.sent.empty()
            assert len(value.owner._attempts) == 1
            value.runtime.account_current_status(value.session, value.report(check))
            assert not value.runtime._status_busy(P)
            assert not value.path.exists()
            assert not value.runtime._status_completed
            assert not value.runtime._canaries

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
            assert value.channel.sent.empty()
            assert not value.path.exists()
            assert not value.runtime._signins
            assert not value.owner._attempts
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
                    changed.setitem(
                        vars(value.producer),
                        "prepare_startup",
                        lambda _session: calls.append("producer"),
                    )
                else:
                    changed.setattr(value.runtime, "_current_status_owner", object())
                with pytest.raises(RuntimeRefusedError):
                    value.owner.notify_startup(value.session)
                assert calls == []
                assert not value.path.exists()
                assert value.channel.sent.empty()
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
            assert len(value.owner._attempts) == 1
            assert value.channel.sent.empty()
            assert not value.path.exists()
            assert not value.runtime._status_completed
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
            assert value.owner._closed
            assert value.runtime._closed
            assert value.server.closing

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
            assert raised.value is primary
            assert primary.__cause__ is cleanup
            assert seen == ["listener-start", "current-close"]
            assert service._closed
            assert value.runtime._closed
            assert value.server.closing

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
            assert raised.value is primary
            assert primary.__cause__ is cleanup
            assert seen == ["files", "journal"]

    asyncio.run(run())


@pytest.mark.parametrize("helper", ["_owner", "_startup_selection", "_observe_startup"])
@pytest.mark.parametrize("mutation", ["property", "delete"])
def test_defining_producer_helpers_are_checked_before_resolution_and_restore_healthy(
    tmp_path: Path,
    owned_status_files: Path,
    monkeypatch: pytest.MonkeyPatch,
    helper: str,
    mutation: str,
) -> None:
    async def run() -> None:
        async with startup_data(tmp_path, owned_status_files, monkeypatch) as value:
            original = getattr(CoreStatusCurrentProducer, helper)
            calls: list[str] = []

            def getter(producer: CoreStatusCurrentProducer) -> object:
                calls.append(helper)
                return original.__get__(producer, CoreStatusCurrentProducer)

            before = value.journal.replay()
            with monkeypatch.context() as changed:
                if mutation == "property":
                    changed.setattr(CoreStatusCurrentProducer, helper, property(getter))
                else:
                    changed.delattr(CoreStatusCurrentProducer, helper)
                with pytest.raises(RuntimeRefusedError, match="CURRENT_STATUS_OWNER_REQUIRED"):
                    value.owner.notify_startup(value.session)
                assert calls == []
                assert not value.path.exists()
                assert value.channel.sent.empty()
                assert value.journal.replay() == before
                assert not value.runtime._current_status_pending
            check = await value.check()
            value.runtime.account_current_status(value.session, value.report(check))
            assert (
                value.runtime._completed_status(value.session, value.account).operation_id
                == check.operation_id
            )

    asyncio.run(run())


def test_queued_permit_cleanup_unknown_primary_still_runs_original_runtime_cleanup(
    tmp_path: Path,
    owned_status_files: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def run() -> None:
        async with startup_data(
            tmp_path, owned_status_files, monkeypatch, cleanup_debt=True
        ) as value:
            value.owner.notify_startup(value.session)  # No await: actual frame is still queued.
            assert value.path.exists()
            task = value.runtime._task
            assert task is not None
            original = os.fsync
            status_stamp = (value.path.parent.stat().st_dev, value.path.parent.stat().st_ino)
            primary = LookupError("synthetic unexpected status fsync failure")
            hits: list[tuple[int, int]] = []

            def fail_status_directory(descriptor: int) -> None:
                info = os.fstat(descriptor)
                stamp = info.st_dev, info.st_ino
                if stamp == status_stamp:
                    hits.append(stamp)
                    raise primary
                original(descriptor)

            with monkeypatch.context() as changed:
                changed.setattr(os, "fsync", fail_status_directory)
                with pytest.raises(LookupError) as raised:
                    await value.runtime.close()
            assert raised.value is primary
            assert hits == [status_stamp]
            assert task.done()
            assert value.runtime._task is None
            assert value.runtime._closed
            assert not value.runtime._sessions
            assert not value.runtime._outbox
            assert value.runtime._current_status_exchanges
            assert value.runtime._status_context_failed
            assert value.channel.sent.empty()
            assert not value.runtime._status_completed

    asyncio.run(run())


def test_genuine_current_receipt_is_held_by_old_timer_then_real_signin_gets_one_probe(
    tmp_path: Path,
    owned_status_files: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def run() -> None:
        async with startup_data(tmp_path, owned_status_files, monkeypatch) as value:
            current = await value.check()
            value.runtime.account_current_status(value.session, value.report(current))
            invocation = value.runtime._invocations
            assert invocation is not None
            human = HumanCanaryOwner(value.runtime, value.files, value.contexts, invocation)
            value.admin.bind_canary(human)
            human.start()
            schedule = AutomaticCanaryOwner(human)
            value.admin.bind_canary_event(schedule.event)
            observed = asyncio.Event()
            defining = AutomaticCanaryOwner.consume.__code__
            previous_profile = sys.getprofile()

            def profile(
                frame: FrameType,
                event: Literal["call", "return", "c_call", "c_return", "c_exception"],
                arg: object,
            ) -> None:
                # The observer reads exact code/self only, forwards the original
                # profiler, and neither changes owner state nor supplies facts.
                if previous_profile is not None:
                    previous_profile(frame, event, arg)
                if (
                    event == "return"
                    and frame.f_code is defining
                    and frame.f_locals.get("self") is schedule
                ):
                    observed.set()

            sys.setprofile(profile)
            try:
                schedule.start()
                async with asyncio.timeout(2):
                    await observed.wait()
                assert schedule._task is not None
                assert not schedule._task.done()
                assert not value.runtime._signins
                assert not value.channel.sent.qsize()
                assert not any(
                    type(row.record) is AiDispatchRecord for row in value.journal.replay()
                )
                await _old_signin_probe(value, schedule, observed)
            finally:
                sys.setprofile(previous_profile)
                schedule.begin_close()
                await schedule.close()
                human.close()

    asyncio.run(run())


async def _old_signin_probe(
    value: StartupData, schedule: AutomaticCanaryOwner, observed: asyncio.Event
) -> None:
    # No relabelled current receipt: actual HUMAN SIGNIN produces
    # the original SID family, whose original budgeted path remains.
    reply = applied(value.admin.handle(action(AdminVerb.SIGNIN_START, account=value.account)))
    sid = reply.session_id
    assert sid is not None
    async with asyncio.timeout(2):
        start = await value.channel.sent.get()
    assert start.verb is LinkVerb.SIGNIN_START

    def event(state: SignInState) -> SignInEvent:
        return SignInEvent(
            session_id=sid,
            provider_id=P,
            account_id=value.account,
            state=state,
            url=None,
            user_code=None,
            needs_paste=False,
            expires_utc_ns=None,
            reason=None,
        )

    value.runtime.signin_event(value.session, event(SignInState.VERIFYING))
    async with asyncio.timeout(2):
        status = await value.channel.sent.get()
    assert type(status.body) is AccountStatusCheckV1
    old_check = status.body
    value.runtime.account_status(
        value.session,
        AccountStatusReportV1(
            operation_version=1,
            session_id=sid,
            operation_id=old_check.operation_id,
            context_sha256=old_check.context_sha256,
            provider_id=P,
            account_id=value.account,
            installed=True,
            cli_version=CODEX_SPEC.version_pin,
            tree_sha256=TREE,
            version_ok=True,
            signed_in=True,
            auth_method="chatgpt",
            reason=None,
            observed_utc_ns=value.clock.now_utc_ns(),
        ),
    )
    value.runtime.signin_event(value.session, event(SignInState.DONE_OK))
    async with asyncio.timeout(2):
        call = await value.channel.sent.get()
    assert call.verb is LinkVerb.CALL_INVOKE
    assert type(call.body) is BrainInvocationV1
    job = schedule._calls[P].job
    output = canonical_bytes({"ok": True, "echo": job.probe_echo}).decode("ascii")
    result = old.call_result(
        request_id=call.body.request.request_id,
        provider_id=P,
        account_id=value.account,
        model=MODEL,
        model_reported=MODEL,
        cli_version=CODEX_SPEC.version_pin,
        output_json=output,
        output_sha256=hashlib.sha256(output.encode("ascii")).hexdigest(),
        started_utc_ns=value.clock.now_utc_ns(),
        received_utc_ns=value.clock.now_utc_ns(),
        latency_ms=0,
    )
    observed.clear()
    assert value.runtime.receive(value.session, result) is not None
    async with asyncio.timeout(2):
        await observed.wait()
    assert sum(type(row.record) is AiDispatchRecord for row in value.journal.replay()) == 1
    assert sum(type(row.record) is AiCallRecord for row in value.journal.replay()) == 1
    assert value.channel.sent.empty()
    assert not value.runtime._pending
    assert not value.path.exists()


def test_unknown_send_failure_latches_admission_but_actual_late_report_retires_debt_only(
    tmp_path: Path,
    owned_status_files: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def run() -> None:
        async with startup_data(tmp_path, owned_status_files, monkeypatch) as value:
            value.owner.notify_startup(value.session)
            operation_id, row = next(iter(value.runtime._current_status_exchanges.items()))
            primary = LookupError("synthetic unexpected native send failure")
            sends: list[str] = []

            async def send(_frame: LinkFrame) -> None:
                sends.append(operation_id)
                raise primary

            with monkeypatch.context() as changed:
                changed.setattr(value.channel, "send", send)
                with pytest.raises(LookupError) as raised:
                    await value.runtime._flush()
            assert raised.value is primary
            assert sends == [operation_id]
            assert value.runtime._broken
            assert not value.runtime.available
            assert value.runtime._status_busy(P)
            assert value.runtime._current_status_exchanges[operation_id] is row
            assert value.path.exists()
            current = AccountStatusCheckV2(
                operation_version=2,
                account_id=row.intent.account_id,
                operation_id=operation_id,
                context_sha256=row.intent.context_sha256,
            )
            value.runtime.account_current_status(value.session, value.report(current))
            assert not value.runtime._status_busy(P)
            assert not value.path.exists()
            assert not value.runtime._status_completed
            assert not value.runtime._canaries
            assert value.runtime._broken
            assert value.channel.sent.empty()

    asyncio.run(run())


@pytest.mark.parametrize("fault", ["raise", "bool", "overflow"])
def test_actual_clock_failure_before_admission_cannot_leave_partial_rows_or_retry(
    tmp_path: Path,
    owned_status_files: Path,
    monkeypatch: pytest.MonkeyPatch,
    fault: str,
) -> None:
    async def run() -> None:
        async with startup_data(tmp_path, owned_status_files, monkeypatch) as value:
            original = ManualClock.now_utc_ns
            defining = BrainRuntime.admit_current_status.__code__
            primary = LookupError("synthetic last admission UTC failure")
            observed: list[tuple[int, int]] = []

            def failing(clock: ManualClock) -> int:
                if clock is value.clock and sys._getframe(1).f_code is defining:
                    observed.append(
                        (
                            len(value.runtime._current_status_pending),
                            len(value.runtime._current_status_exchanges),
                        )
                    )
                    if fault == "raise":
                        raise primary
                    return True if fault == "bool" else 2**63
                return original(clock)

            with monkeypatch.context() as changed:
                changed.setattr(ManualClock, "now_utc_ns", failing)
                with pytest.raises((LookupError, RuntimeRefusedError)) as raised:
                    value.owner.notify_startup(value.session)
            if fault == "raise":
                assert raised.value is primary
            else:
                assert type(raised.value) is RuntimeRefusedError
                assert raised.value.code == "CURRENT_STATUS_CLOCK_REFUSED"
            assert observed == [(0, 0)]
            assert not value.runtime._current_status_pending
            assert not value.runtime._current_status_exchanges
            assert not value.runtime._outbox
            assert not value.path.exists()
            value.owner.notify_startup(value.session)
            await value.runtime._flush()
            assert value.channel.sent.empty()
            assert len(value.owner._attempts) == 1
            # A fresh original native-session nonce is a different source; the
            # failed source itself stays consumed and its window is not renewed.
            value.runtime.detach(value.session)
            newer = value.runtime.attach(
                1133,
                value.session.hello.model_copy(update={"start_nonce": "f" * 32}),
                value.channel,
            )
            value.owner.notify_startup(newer)
            async with asyncio.timeout(2):
                sent = await value.channel.sent.get()
            assert type(sent.body) is AccountStatusCheckV2
            value.runtime.account_current_status(newer, value.report(sent.body))
            assert (
                value.runtime._completed_status(newer, value.account).operation_id
                == sent.body.operation_id
            )

    asyncio.run(run())


def test_unpublished_hold_reconnects_retain_only_latest_notification_per_provider(
    tmp_path: Path,
    owned_status_files: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def run() -> None:
        async with startup_data(
            tmp_path, owned_status_files, monkeypatch, activated=False
        ) as value:
            value.owner.notify_startup(value.session)
            current = value.session
            channels: list[weakref.ReferenceType[Channel]] = []
            channel: Channel | None = None
            for _index in range(12):
                value.runtime.detach(current)
                channel = Channel(value.journal)
                channels.append(weakref.ref(channel))
                current = value.runtime.attach(1133, value.session.hello, channel)
                value.owner.notify_startup(current)
            del channel
            gc.collect()
            assert value.owner._notified == {P: current}
            assert value.owner._waiting == {P: current}
            assert all(reference() is None for reference in channels[:-1])
            assert channels[-1]() is current.channel
            assert not value.owner._attempts
            assert not value.runtime._current_status_pending
            assert not value.runtime._current_status_exchanges
            assert value.channel.sent.empty()
            assert not value.path.exists()

    asyncio.run(run())


def _factory_installation_data(
    path: Path,
    clock: ManualClock,
    patch: pytest.MonkeyPatch,
) -> InstallationData:
    data = InstallationData(path / "factory-installation-DATA.json", clock, patch)
    value = _projection()
    kernel = status_data._IdentityData().measure()
    value.update(boot_id=kernel.boot_id, time_namespace=kernel.time_namespace)
    provider = factory_data._P
    row = next(
        row
        for row in cast("list[dict[str, object]]", value["observations"])
        if row["provider_id"] == provider.value
    )
    row.update(
        tree_sha256=factory_data._OBSERVED_TREE,
        tree_pin_sha256=factory_data._OBSERVED_TREE,
        cli_version=SPECS[provider].version_pin,
    )
    value["observations"] = [row]
    data.value = value
    data.refresh()
    # Original reader/codec stays in both factory and live installation owner.
    # Only native boot/domain/projection custody leaves are synthetic DATA.
    patch.setattr(brain, "installation_boot_id", lambda: kernel.boot_id)
    patch.setattr(brain, "installation_clock_domain", lambda: kernel.time_namespace)
    return data


def _factory_retained_permit(service: brain.BrainService, root: Path) -> bytes:
    admin = service.admin
    owner = service._current_status_owner
    assert type(admin) is BrainAdmin
    assert type(owner) is CurrentStatusOwner
    assert service._status_listener is not None
    assert owner.producer is service._status_listener.producer
    account = status_data._applied(
        admin.handle(status_data._action(AdminVerb.ACCOUNT_ADD))
    ).account_id
    assert account is not None
    status_data._applied(
        admin.handle(status_data._action(AdminVerb.ACCOUNT_ACTIVATE, account=account))
    )
    enabled = admin.handle(
        aw.AdminWriteV2(
            v=2,
            request_id="factory-startup-enable-DATA",
            verb=AdminVerb.PROVIDER_ENABLE,
            device_id="synthetic-human-device",
            provider_id=factory_data._P,
            if_settings_sha256=owner.files.current_digest,
            changes=(),
        )
    )
    assert type(enabled) is aw.AdminStateV2
    assert enabled.state == "APPLIED"
    channel = Channel(service.runtime.journal)
    session = service.runtime.attach(1131, factory_data._hello(), channel)
    try:
        seed = owner.producer.prepare_startup(session)
        owner.producer.revalidate_seed(seed)
        # Retain the real publication-before-admission crash window: no task, send,
        # report, cleanup ACK or launch is fabricated. Normal runtime maps stay empty.
        intent = owner.contexts.publish_current_status(
            session, seed.operation, seed.installation_sha256
        )
        path = root / "status" / f"{factory_data._P.value}.json"
        raw = path.read_bytes()
        assert hashlib.sha256(raw).hexdigest() == intent.context_sha256
        assert not service.runtime._current_status_pending
        assert not service.runtime._current_status_exchanges
        assert channel.sent.empty()
    finally:
        # Direct Channel DATA is never a native BrainServer registry connection.
        service.runtime.detach(session)
    assert path.read_bytes() == raw
    assert not service.runtime._sessions
    return raw


def test_actual_factory_restart_recovers_retained_current_permit_without_restoring_authority(
    tmp_path: Path,
    owned_status_files: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def run() -> None:
        settings = factory_data._settings(tmp_path, monkeypatch)
        clock = ManualClock(old.AT_NS, NS_PER_S)
        _factory_installation_data(tmp_path, clock, monkeypatch)
        first = brain.production_brain(settings, clock, Log())
        try:
            raw = _factory_retained_permit(first, owned_status_files)
            entries = first.runtime.journal.replay()
        finally:
            await first.close()
        path = owned_status_files / "status" / f"{factory_data._P.value}.json"
        assert path.read_bytes() == raw
        second = brain.production_brain(settings, clock, Log())
        try:
            # Actual factory invocation, not a direct recover_statuses unit call.
            assert not path.exists()
            replayed = second.runtime.journal.replay()
            assert replayed[: len(entries)] == entries
            original_facts = tuple(
                entry for entry in entries if type(entry.record) is InstallationObservationRecordV1
            )
            assert len(original_facts) == 1
            original = original_facts[0]
            assert type(original.record) is InstallationObservationRecordV1
            assert original.record.stage == "ACCEPTED"
            assert tuple(
                entry
                for entry in replayed
                if type(entry.record) is not InstallationObservationRecordV1
            ) == tuple(
                entry
                for entry in entries
                if type(entry.record) is not InstallationObservationRecordV1
            )
            assert tuple(entry.record for entry in replayed) == (
                *(entry.record for entry in entries),
                InstallationObservationRecordV1(
                    at_utc_ns=clock.now_utc_ns(),
                    provider_id=factory_data._P,
                    stage="RETIRED",
                    source_json=None,
                    source_sha256=None,
                    previous_accepted_record_hash=None,
                    accepted_record_hash=original.record_hash,
                ),
                InstallationObservationRecordV1(
                    at_utc_ns=clock.now_utc_ns(),
                    provider_id=factory_data._P,
                    stage="ACCEPTED",
                    source_json=original.record.source_json,
                    source_sha256=original.record.source_sha256,
                    previous_accepted_record_hash=original.record_hash,
                    accepted_record_hash=None,
                ),
            )
            assert not second.runtime._status_completed
            assert not second.runtime._current_status_pending
            assert not second.runtime._current_status_exchanges
            assert not second.runtime._signins
            assert not second.runtime._outbox
            owner = second._current_status_owner
            assert type(owner) is CurrentStatusOwner
            assert second._status_listener is not None
            assert owner.producer is second._status_listener.producer
            assert not owner._attempts
        finally:
            await second.close()

    asyncio.run(run())


def current_denial_query(value: StartupData, raw: bytes) -> bytes:
    """Actual Core query over original owners; native RPC peer is a separate fence."""
    return StatusCurrentQuery(value.runtime, value.producer).query(raw)


def retire_current_from_native(
    value: StartupData,
    check: AccountStatusCheckV2,
    encoded_reply: bytes,
    stdout: bytes,
    stderr: bytes,
) -> AccountStatusReportV2:
    """Join original Runner output/refusal mapping and the Core consumer.

    The caller owns real fixture terminal/EOF/FD proof for output, or verifies
    no Root grant/descriptor for pre-start refusal. These bytes and ordinary
    UID/profile leaves do not prove production roles or authentication.
    """
    row = runner_current.decode_current_status(encoded_reply, check, value.session.hello)
    if row["type"] == "account.status.output":
        assert row["stdout_sha256"] == hashlib.sha256(stdout).hexdigest()
        assert row["stderr_sha256"] == hashlib.sha256(stderr).hexdigest()
    else:
        assert row["type"] == "account.status.refused"
        assert stdout == b""
        assert stderr == b""
        assert runner_current.read_output(row, []) == (stdout, stderr)
    native = runner_current.AccountStatusClient(
        value.session.hello,
        value.runtime._specs[P],
        value.clock,
        frame_timeout_ms=1000,
        cancel_timeout_ms=1000,
    )
    report = runner_current.AccountStatusClient._current_report(native, row, stdout, stderr, check)
    value.runtime.account_current_status(value.session, report)
    return report


def install_forward_then_raise(
    value: StartupData,
    patch: pytest.MonkeyPatch,
    after_started: asyncio.Event,
) -> LookupError:
    """Forward original frame, then fail only after actual helper-start observation."""
    original = value.channel.send
    primary = LookupError("synthetic Core send failed after genuine forward")

    async def forward(frame: LinkFrame) -> None:
        await original(frame)
        await after_started.wait()
        raise primary

    patch.setattr(value.channel, "send", forward)
    return primary


async def observe_forward_failure(value: StartupData, primary: LookupError) -> None:
    """Observe the original pump outcome; never detach/clear it or relabel phase."""
    task = value.runtime._task
    assert task is not None
    async with asyncio.timeout(2):
        with pytest.raises(LookupError) as raised:
            await task
    assert raised.value is primary
    assert value.runtime._broken
    assert not value.runtime.available
    row = next(iter(value.runtime._current_status_exchanges.values()))
    assert row.phase.value == "UNKNOWN"
    assert row.session is value.session
    assert value.runtime._sessions[P] is value.session
    assert value.session.channel is value.channel


def _current_request(value: StartupData, check: AccountStatusCheckV2) -> dict[str, object]:
    return {
        "format": "brain.status-current.request.v2",
        "provider_id": P.value,
        "start_nonce": value.session.hello.start_nonce,
        "nonce": "a" * 32,
        "check": check.model_dump(mode="json", warnings="error"),
    }


@pytest.mark.parametrize("cause", ["revoke", "forward_unknown"])
def test_real_current_revocation_or_forward_failure_classifies_denial_then_debt_only_report(
    tmp_path: Path,
    owned_status_files: Path,
    monkeypatch: pytest.MonkeyPatch,
    cause: str,
) -> None:
    async def run() -> None:
        async with startup_data(tmp_path, owned_status_files, monkeypatch) as value:
            if cause == "forward_unknown":
                started = asyncio.Event()
                primary = install_forward_then_raise(value, monkeypatch, started)
                check = await value.check()
                # This standalone Core control observes original dispatch first.
                # The paired SafeBox helper fixture sets this only at actual start.
                started.set()
                await observe_forward_failure(value, primary)
            else:
                check = await value.check()
                value.runtime.revoke_current_statuses(P, value.account)
            request_body = _current_request(value, check)
            frame = current_denial_query(value, canonical_bytes(request_body))
            assert int.from_bytes(frame[:4], "big") == len(frame[4:]) <= 4096
            denied = cast("dict[str, object]", loads_strict(frame[4:]))
            assert denied == {
                "format": "brain.status-current.denied.v2",
                "nonce": "a" * 32,
                "provider_id": P.value,
                "start_nonce": value.session.hello.start_nonce,
                "check": check.model_dump(mode="json", warnings="error"),
            }
            assert value.runtime._status_busy(P)
            assert value.path.exists()
            assert not value.runtime._status_completed
            # Typed report input DATA retires only the known Core debt. Actual
            # SafeBox terminal/EOF/close debt is measured in its paired fixture.
            value.runtime.account_current_status(
                value.session,
                value.report(check, signed_in=None, auth_method=None, reason=BrainReason.CANCELLED),
            )
            assert not value.runtime._status_busy(P)
            assert not value.path.exists()
            assert not value.runtime._status_completed
            with pytest.raises((RuntimeRefusedError, ValueError)):
                current_denial_query(value, canonical_bytes(request_body))

    asyncio.run(run())


@pytest.mark.parametrize(
    "changed",
    [
        "nonce",
        "start_nonce",
        "provider",
        "operation",
        "context",
        "account",
        "unknown",
        "native_version_bool",
    ],
)
def test_current_denial_never_authenticates_wrong_or_mixed_request_fields(
    tmp_path: Path,
    owned_status_files: Path,
    monkeypatch: pytest.MonkeyPatch,
    changed: str,
) -> None:
    async def run() -> None:
        async with startup_data(tmp_path, owned_status_files, monkeypatch) as value:
            check = await value.check()
            value.runtime.revoke_current_statuses(P, value.account)
            body = _current_request(value, check)
            if changed == "nonce":
                body["nonce"] = "Z" * 32
            elif changed == "start_nonce":
                body["start_nonce"] = "f" * 32
            elif changed == "provider":
                body["provider_id"] = "claude_cli"
            elif changed == "unknown":
                body["future"] = None
            else:
                choices: dict[str, dict[str, object]] = {
                    "operation": {"operation_id": "f" * 64},
                    "context": {"context_sha256": "f" * 64},
                    "account": {"account_id": "acc_" + "0" * 26},
                    "native_version_bool": {"operation_version": True},
                }
                changes = choices[changed]
                body["check"] = {**check.model_dump(mode="json"), **changes}
            with pytest.raises((RuntimeRefusedError, ValueError)):
                current_denial_query(value, canonical_bytes(body))
            valid = current_denial_query(value, canonical_bytes(_current_request(value, check)))
            assert b"brain.status-current.denied.v2" in valid
            value.runtime.account_current_status(value.session, value.report(check))
            assert not value.runtime._status_completed

    asyncio.run(run())


@pytest.mark.parametrize("corruption", ["missing_pending", "copied_intent", "foreign_exchange"])
def test_denial_requires_both_original_correlated_native_owner_records(
    tmp_path: Path,
    owned_status_files: Path,
    monkeypatch: pytest.MonkeyPatch,
    corruption: str,
) -> None:
    async def run() -> None:
        async with startup_data(tmp_path, owned_status_files, monkeypatch) as value:
            check = await value.check()
            value.runtime.revoke_current_statuses(P, value.account)
            pending = value.runtime._current_status_pending[check.operation_id]
            row = value.runtime._current_status_exchanges[check.operation_id]
            if corruption == "missing_pending":
                del value.runtime._current_status_pending[check.operation_id]
            elif corruption == "copied_intent":
                value.runtime._current_status_pending[check.operation_id] = (
                    value.session,
                    replace(pending[1]),
                )
            else:
                exchanges: dict[str, object] = vars(value.runtime)["_current_status_exchanges"]
                monkeypatch.setitem(exchanges, check.operation_id, object())
            try:
                with pytest.raises((RuntimeRefusedError, ValueError)):
                    current_denial_query(value, canonical_bytes(_current_request(value, check)))
            finally:
                value.runtime._current_status_pending[check.operation_id] = pending
                value.runtime._current_status_exchanges[check.operation_id] = row
            assert b"brain.status-current.denied.v2" in current_denial_query(
                value, canonical_bytes(_current_request(value, check))
            )
            value.runtime.account_current_status(value.session, value.report(check))
            assert not value.runtime._status_completed

    asyncio.run(run())


def test_denial_cannot_adopt_unknown_old_session_after_same_nonce_reconnect(
    tmp_path: Path,
    owned_status_files: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def run() -> None:
        async with startup_data(
            tmp_path, owned_status_files, monkeypatch, cleanup_debt=True
        ) as value:
            check = await value.check()
            value.runtime.revoke_current_statuses(P, value.account)
            original = value.runtime._current_status_exchanges[check.operation_id]
            value.runtime.detach(value.session)
            newer = value.runtime.attach(1133, value.session.hello, value.channel)
            assert newer is not value.session
            with pytest.raises((RuntimeRefusedError, ValueError)):
                current_denial_query(value, canonical_bytes(_current_request(value, check)))
            assert value.runtime._current_status_exchanges[check.operation_id] is original
            assert original.session is value.session
            assert original.phase.value == "UNKNOWN"
            assert value.runtime._status_busy(P)
            assert not value.runtime._status_completed

    asyncio.run(run())


@pytest.mark.parametrize("target", ["runtime", "producer"])
def test_denial_defining_classifier_substitution_cannot_supply_a_native_intent(
    tmp_path: Path,
    owned_status_files: Path,
    monkeypatch: pytest.MonkeyPatch,
    target: str,
) -> None:
    async def run() -> None:
        async with startup_data(tmp_path, owned_status_files, monkeypatch) as value:
            check = await value.check()
            value.runtime.revoke_current_statuses(P, value.account)
            intent = value.runtime._current_status_pending[check.operation_id][1]
            calls: list[str] = []

            def substituted(*_args: object) -> object:
                calls.append(target)
                return intent

            with monkeypatch.context() as changed:
                if target == "runtime":
                    changed.setattr(BrainRuntime, "current_status_denied", substituted)
                else:
                    changed.setattr(CoreStatusCurrentProducer, "denied_startup", substituted)
                with pytest.raises(ValueError, match=r"^STATUS_CURRENT_RPC_REFUSED$"):
                    current_denial_query(value, canonical_bytes(_current_request(value, check)))
                assert calls == []
                assert value.path.exists()
            assert b"brain.status-current.denied.v2" in current_denial_query(
                value, canonical_bytes(_current_request(value, check))
            )
            value.runtime.account_current_status(value.session, value.report(check))
            assert not value.runtime._status_completed

    asyncio.run(run())


@pytest.mark.parametrize("positive", [False, True])
def test_retired_obsolete_source_proofs_do_not_accumulate_old_session_channels(
    tmp_path: Path,
    owned_status_files: Path,
    monkeypatch: pytest.MonkeyPatch,
    positive: bool,
) -> None:
    async def run() -> None:
        async with startup_data(tmp_path, owned_status_files, monkeypatch) as value:
            current, channel = value.session, value.channel
            references: list[weakref.ReferenceType[Channel]] = []
            for index in range(5):
                value.owner.notify_startup(current)
                async with asyncio.timeout(2):
                    frame = await channel.sent.get()
                assert type(frame.body) is AccountStatusCheckV2
                assert len(value.producer._startup_bound) == 1
                report = value.report(
                    frame.body, signed_in=positive, auth_method="chatgpt" if positive else None
                )
                value.runtime.account_current_status(current, report)
                if positive:
                    assert len(value.producer._startup_bound) == 1
                    assert value.runtime._completed_status(current, value.account) == report
                else:
                    assert not value.producer._startup_bound
                    assert not value.runtime._status_completed
                value.owner.notify_startup(current)
                await value.runtime._flush()
                assert channel.sent.empty()
                assert len(value.owner._attempts) == index + 1
                if index != 4:
                    value.runtime.detach(current)
                    channel = Channel(value.journal)
                    references.append(weakref.ref(channel))
                    current = value.runtime.attach(
                        1133,
                        value.session.hello.model_copy(update={"start_nonce": f"{index + 1:032x}"}),
                        channel,
                    )
            gc.collect()
            assert all(reference() is None for reference in references[:-1])
            assert len(value.producer._startup_prepared) == 1
            assert len(value.owner._notified) == 1
            assert len(value.owner._attempts) == 5
            # Original tombstone still prevents same-source reconstruction after
            # genuine retirement/detach, without keeping its obsolete byte proof.
            value.runtime.detach(current)
            duplicate_channel = Channel(value.journal)
            duplicate = value.runtime.attach(1133, current.hello, duplicate_channel)
            value.owner.notify_startup(duplicate)
            await value.runtime._flush()
            assert duplicate_channel.sent.empty()
            assert not value.producer._startup_bound
            assert len(value.owner._attempts) == 5
            assert not value.runtime._status_completed

    asyncio.run(run())


def test_pruning_retains_original_outstanding_unknown_until_actual_correlated_retirement(
    tmp_path: Path,
    owned_status_files: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def run() -> None:
        async with startup_data(tmp_path, owned_status_files, monkeypatch) as value:
            started = asyncio.Event()
            primary = install_forward_then_raise(value, monkeypatch, started)
            check = await value.check()
            started.set()
            await observe_forward_failure(value, primary)
            proof = value.producer._startup_bound[check.operation_id]
            raw = proof.seed.observed_data
            value.producer.prune_retired()
            assert value.producer._startup_bound[check.operation_id] is proof
            assert proof.seed.observed_data is raw
            assert value.runtime._status_busy(P)
            assert len(value.owner._attempts) == 1
            value.runtime.account_current_status(value.session, value.report(check))
            assert check.operation_id not in value.producer._startup_bound
            assert not value.runtime._status_busy(P)
            assert len(value.owner._attempts) == 1
            assert not value.runtime._status_completed

    asyncio.run(run())


def _operation_policy_for_factory(data: InstallationData, patch: pytest.MonkeyPatch) -> None:
    value, _template = policy_data()
    body = cast("dict[str, object]", value["policy"])
    observed = cast("list[dict[str, object]]", data.value["observations"])[0]
    budget = cast("list[dict[str, object]]", body["providers"])[0]
    for name in (
        "provider_id",
        "runner_uid",
        "cli_uid",
        "cli_version",
        "tree_pin_sha256",
        "tree_sha256",
    ):
        budget[name] = observed[name]
    body["release"] = data.value["release"]
    value.update(
        boot_id=data.value["boot_id"],
        time_namespace=data.value["time_namespace"],
        published_mono_ns=data.clock.monotonic_ns(),
        installation_projection_sha256=hashlib.sha256(data.path.read_bytes()).hexdigest(),
        policy_sha256=canonical_sha256(body),
    )
    path = data.path.with_suffix(".operation-policy-DATA")
    path.write_bytes(canonical_bytes(value) + b"\n")
    patch.setattr(reader, "_protected_account_policy", path.read_bytes)


def _factory_human_accounts(service: brain.BrainService) -> tuple[str, str]:
    admin = service.admin
    owner = service._current_status_owner
    assert type(admin) is BrainAdmin
    assert type(owner) is CurrentStatusOwner
    current = status_data._applied(
        admin.handle(status_data._action(AdminVerb.ACCOUNT_ADD))
    ).account_id
    assert current is not None
    status_data._applied(
        admin.handle(status_data._action(AdminVerb.ACCOUNT_ACTIVATE, account=current))
    )
    spare = status_data._applied(
        admin.handle(
            status_data._action(AdminVerb.ACCOUNT_ADD).model_copy(
                update={"request_id": "spare-actual-HUMAN-DATA"}
            )
        )
    ).account_id
    assert spare is not None
    enabled = admin.handle(
        aw.AdminWriteV2(
            v=2,
            request_id="known-business-enable-DATA",
            verb=AdminVerb.PROVIDER_ENABLE,
            device_id="synthetic-human-device",
            provider_id=factory_data._P,
            if_settings_sha256=owner.files.current_digest,
            changes=(),
        )
    )
    assert type(enabled) is aw.AdminStateV2
    assert enabled.state == "APPLIED"
    return current, spare


def _complete_genuine_no_start(
    owner: operation_source.AccountOperationOwner,
    request: AccountOperationRequestV1,
    patch: pytest.MonkeyPatch,
) -> AccountOperationReportV1:
    claim = owner.claim(request, "c" * 32)
    fields = result_data()
    for name in tuple(fields):
        if name in AccountOperationRequestV1.model_fields:
            fields[name] = getattr(request, name)
    fields["core_dispatch_claim_sha256"] = claim.core_dispatch_claim_sha256
    result = AccountOperationResultV1.model_validate(fields, strict=True)
    assert owner.clean_terminal(result)
    # Actual SO_PEERCRED measured on a real socketpair. Expected role is tester
    # DATA only; no UID1120/Root/CLI acceptance or physical launch is claimed.
    with patch.context() as role_data:
        role_data.setattr(operation_source, "_ATTESTD_UID", os.geteuid())
        left, right = socket.socketpair()
        try:
            ack = owner.complete(left, result, "d" * 32)
        finally:
            left.close()
            right.close()
    assert ack.state == "COMMITTED"
    return AccountOperationReportV1(account_operation_version=1, action="RESULT", result=result)


def _account_business_factory_data(
    tmp_path: Path, root: Path, patch: pytest.MonkeyPatch
) -> tuple[brain.BrainService, ManualClock]:
    settings = factory_data._settings(tmp_path, patch)
    clock = ManualClock(old.AT_NS, NS_PER_S)
    data = _factory_installation_data(tmp_path, clock, patch)
    _operation_policy_for_factory(data, patch)
    category = root / "operations"
    category.mkdir(mode=0o755)
    category.chmod(0o755)
    return brain.production_brain(settings, clock, Log()), clock


def test_genuine_account_business_holds_unpaid_startup_until_clean_terminal_runner_notification(
    tmp_path: Path,
    owned_status_files: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def run() -> None:
        service, clock = _account_business_factory_data(tmp_path, owned_status_files, monkeypatch)
        session = None
        try:
            current, spare = _factory_human_accounts(service)
            admin, status = service.admin, service._current_status_owner
            operation = service.runtime._account_operation_retirement
            assert type(admin) is BrainAdmin
            assert type(status) is CurrentStatusOwner
            assert type(operation) is operation_source.AccountOperationOwner
            channel = Channel(service.runtime.journal)
            session = service.runtime.attach(1131, factory_data._hello(), channel)
            await service.runtime.start()
            status.start()
            reply = admin.handle(
                status_data._action(AdminVerb.ACCOUNT_SIGNOUT, account=spare).model_copy(
                    update={"request_id": "known-spare-logout-DATA"}
                )
            )
            request = published_operation(admin, reply)
            async with asyncio.timeout(2):
                forwarded = await channel.sent.get()
            assert forwarded.body == request
            before = AccountBook.of(service.runtime.journal).current(
                factory_data._P, clock.now_utc_ns()
            )
            status.notify_startup(session)
            assert not status._attempts
            assert not service.runtime._current_status_pending
            assert not (owned_status_files / "status" / f"{factory_data._P.value}.json").exists()
            assert service.runtime.available
            with pytest.raises(AccountOperationHeldError):
                operation.check_provider_idle(factory_data._P)
            report = _complete_genuine_no_start(operation, request, monkeypatch)
            assert not operation._pending
            assert not status._attempts
            service.runtime.account_operation_report(session, report)
            async with asyncio.timeout(2):
                sent = await channel.sent.get()
            assert type(sent.body) is AccountStatusCheckV2
            assert sent.body.account_id == current
            assert len(status._attempts) == 1
            assert (
                AccountBook.of(service.runtime.journal).current(factory_data._P, clock.now_utc_ns())
                == before
            )
            service.runtime.account_current_status(
                session,
                AccountStatusReportV2(
                    operation_version=2,
                    operation_id=sent.body.operation_id,
                    context_sha256=sent.body.context_sha256,
                    provider_id=factory_data._P,
                    account_id=current,
                    installed=True,
                    cli_version=session.hello.cli_version,
                    tree_sha256=session.hello.tree_sha256,
                    version_ok=True,
                    signed_in=True,
                    auth_method="oauth",
                    reason=None,
                    observed_utc_ns=clock.now_utc_ns(),
                ),
            )
            assert (
                service.runtime._completed_status(session, current).operation_id
                == sent.body.operation_id
            )
            assert not service.runtime._canaries
        finally:
            try:
                if session is not None:
                    service.runtime.detach(session)
            finally:
                await service.close()

    asyncio.run(run())


def test_unknown_account_owner_proof_failure_is_never_converted_to_business_hold(
    tmp_path: Path,
    owned_status_files: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def run() -> None:
        async with startup_data(tmp_path, owned_status_files, monkeypatch) as value:
            unrecovered = operation_source.AccountOperationOwner(value.runtime, value.contexts)
            with pytest.raises(AccountOperationHeldError):
                unrecovered.check_provider_idle(P)  # Separate actual unbound constructor state.
            operation = value.runtime._account_operation_retirement
            assert type(operation) is operation_source.AccountOperationOwner
            assert operation is not unrecovered
            # Native baseline preparation already recovered the sole bound owner.
            # Genuine pending-business idleFalse is measured by the adjacent lifecycle control.
            assert value.runtime.current_status_idle(value.session) is True
            with monkeypatch.context() as changed:
                changed.setattr(operation.budgets, "_clock", object())
                with pytest.raises(RuntimeRefusedError) as raised:
                    value.runtime.current_status_idle(value.session)
                assert type(raised.value) is RuntimeRefusedError
                assert raised.value.code == "ACCOUNT_CONTEXT_UNAVAILABLE"
            primary = LookupError("synthetic unknown original owner journal failure")

            def failed(_provider: object) -> None:
                raise primary

            with monkeypatch.context() as changed:
                changed.setattr(operation, "check_provider_idle", failed)
                with pytest.raises(LookupError) as raised_unknown:
                    value.runtime.current_status_idle(value.session)
                assert raised_unknown.value is primary
            assert not value.owner._attempts
            assert not value.path.exists()

    asyncio.run(run())


def test_installed_human_active_but_unsupported_status_capability_never_reserves_or_publishes(
    tmp_path: Path,
    owned_status_files: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def run() -> None:
        unsupported = replace(AGY_SPEC, tree_sha256=TREE)
        assert unsupported.status_argv is None
        assert unsupported.status_parser is StatusParser.NONE
        async with startup_data(
            tmp_path, owned_status_files, monkeypatch, spec_data=unsupported
        ) as value:
            before = value.journal.replay()
            assert value.session.provider_id is ProviderId.AGY_CLI
            active = AccountBook.of(value.journal).current(
                value.session.provider_id, value.clock.now_utc_ns()
            )
            assert active is not None
            assert active.generation >= 1
            value.owner.notify_startup(value.session)
            await value.runtime._flush()
            assert value.runtime.available
            assert not value.runtime._broken
            assert not value.owner._attempts
            assert not value.producer._startup_prepared
            assert not value.runtime._current_status_pending
            assert not value.runtime._current_status_exchanges
            assert not value.path.exists()
            assert value.channel.sent.empty()
            assert value.journal.replay() == before

    asyncio.run(run())


def test_unknown_original_account_report_observer_failure_propagates_without_wake(
    tmp_path: Path,
    owned_status_files: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def run() -> None:
        async with startup_data(tmp_path, owned_status_files, monkeypatch) as value:
            operation = value.runtime._account_operation_retirement
            assert type(operation) is operation_source.AccountOperationOwner
            check = await value.check()  # Actual original pump reached its native wait.
            assert not value.runtime._wake.is_set()
            fields = result_data()
            fields.update(
                provider_id=P, account_id=value.account, start_nonce=value.session.hello.start_nonce
            )
            report = AccountOperationReportV1(
                account_operation_version=1,
                action="RESULT",
                result=AccountOperationResultV1.model_validate(fields, strict=True),
            )
            primary = LookupError("synthetic unknown original report observer failure")

            def observer(_session: object, _report: object) -> None:
                raise primary

            with monkeypatch.context() as changed:
                changed.setattr(operation, "observe_runner_report", observer)
                with pytest.raises(LookupError) as raised:
                    value.runtime.account_operation_report(value.session, report)
                assert raised.value is primary
                assert not value.runtime._wake.is_set()
            # The original known-foreign notification may wake but grants no
            # business/STATUS/paid authority; the source consumer rereads owners.
            value.runtime.account_operation_report(value.session, report)
            assert value.runtime._wake.is_set()
            assert len(value.owner._attempts) == 1
            value.runtime.account_current_status(value.session, value.report(check))
            assert not value.runtime._canaries

    asyncio.run(run())


def test_brain_current_status_pins_its_subject_constants() -> None:
    assert BrainReason.NOT_SIGNED_IN.value == "PROV.NOT_SIGNED_IN"
