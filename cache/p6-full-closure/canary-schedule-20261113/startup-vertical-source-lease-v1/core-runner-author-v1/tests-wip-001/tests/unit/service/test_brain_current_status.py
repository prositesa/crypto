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
from tests.unit.service.canary_status_fixture import MODEL, P, TREE, _base, action, applied
from tests.unit.service.test_brain_installation import _projection
from trader.agent.brain.accounts import AccountBook
from trader.agent.brain.journal import BrainJournal
from trader.agent.brain.providers_state import provider_state_digest
from trader.agent.brain.runtime import BrainRuntime, RuntimeRefusedError
from trader.config.secret_scan import looks_like_secret
from trader.sys.service import brain_installation as reader
from trader.sys.service.brain_account_context import AccountContextPublisher
from trader.sys.service.brain_admin import BrainAdmin, SettingsFile, snapshot
from trader.sys.service.brain_current_status import CurrentStatusOwner
from trader.sys.service.brain_status_current import CoreStatusCurrentProducer, StatusCurrentUnavailableError
from trader.sys.service.brain_status_query import StatusCurrentQuery
from trader_domain import brain_adminwire as aw
from trader_domain.brain_ids import current_status_operation_id_of
from trader_domain.brain_records import AdminVerb, AiCallRecord, AiDispatchRecord, BrainAdminRecord
from trader_domain.brain_specs import CODEX_SPEC
from trader_domain.brain_wire import AccountStatusCheckV2, AccountStatusReportV2, BrainReason, LinkFrame, LinkVerb, RunnerHello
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
        row = next(r for r in cast("list[dict[str, object]]", self.value["observations"]) if r["provider_id"] == P.value)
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
            "operation_version": 2, "operation_id": check.operation_id,
            "context_sha256": check.context_sha256, "provider_id": P,
            "account_id": self.account, "installed": True,
            "cli_version": self.session.hello.cli_version,
            "tree_sha256": self.session.hello.tree_sha256,
            "version_ok": True, "signed_in": True, "auth_method": "chatgpt",
            "reason": None, "observed_utc_ns": self.clock.now_utc_ns(),
        }
        return AccountStatusReportV2.model_validate({**fields, **changed}, strict=True)


@asynccontextmanager
async def startup_data(
    tmp_path: Path, root: Path, patch: pytest.MonkeyPatch, *, activated: bool = True,
    cleanup_debt: bool = False,
) -> AsyncIterator[StartupData]:
    clock = ManualClock(old.AT_NS, NS_PER_S)
    journal_dir, settings_dir = tmp_path / "startup-journal", tmp_path / "startup-settings"
    journal_dir.mkdir(mode=0o700)
    settings_dir.mkdir(mode=0o700)
    base = _base(model_set=True)
    policy, models = snapshot(base)
    with BrainJournal.open(journal_dir, clock, state_digest=provider_state_digest) as journal:
        runtime = BrainRuntime(journal, clock, policy, {P: replace(CODEX_SPEC, tree_sha256=TREE)}, models, prompt_guard=looks_like_secret, charter_hash=None)
        contexts = AccountContextPublisher(journal, clock, status_data._IdentityData())
        runtime.bind_login_contexts(contexts)
        runtime.bind_status_contexts(contexts)
        files = SettingsFile(settings_dir, journal, base)
        admin = BrainAdmin(base, runtime, files, contexts=contexts)
        account = applied(admin.handle(action(AdminVerb.ACCOUNT_ADD))).account_id
        assert account is not None
        if activated:
            applied(admin.handle(action(AdminVerb.ACCOUNT_ACTIVATE, account=account)))
        enabled = admin.handle(aw.AdminWriteV2(v=2, request_id="startup-HUMAN-enable-DATA", verb=AdminVerb.PROVIDER_ENABLE, device_id="synthetic-human-device", provider_id=P, if_settings_sha256=files.current_digest, changes=()))
        assert type(enabled) is aw.AdminStateV2 and enabled.state == "APPLIED"
        producer = CoreStatusCurrentProducer(runtime, contexts)
        owner = CurrentStatusOwner(runtime, files, contexts, producer)
        channel = Channel(journal)
        session = runtime.attach(1133, RunnerHello(provider_id=P, cli_version=CODEX_SPEC.version_pin, tree_sha256=TREE, start_nonce="0123456789abcdef0123456789abcdef"), channel)
        installation = InstallationData(tmp_path / "startup-installation-DATA.json", clock, patch)
        await runtime.start()
        owner.start()
        try:
            yield StartupData(clock, journal, runtime, files, admin, contexts, producer, owner, channel, session, account, installation, root)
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
    tmp_path: Path, owned_status_files: Path, monkeypatch: pytest.MonkeyPatch,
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
            assert (operation.activation_record_hash, operation.context_generation) == (active.record_hash, active.generation)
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
            assert not any(type(entry.record) in {AiCallRecord, AiDispatchRecord} for entry in before)
            assert not any(type(entry.record) is BrainAdminRecord and entry.record.verb is AdminVerb.SIGNIN_START for entry in before)
    asyncio.run(run())


def test_completed_receipt_survives_original_window_and_same_stable_observation_refresh(
    tmp_path: Path, owned_status_files: Path, monkeypatch: pytest.MonkeyPatch,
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
            assert value.runtime._completed_status(value.session, value.account).operation_id == check.operation_id
            assert value.channel.sent.empty() and not value.path.exists()
            assert len(value.owner._attempts) == 1
    asyncio.run(run())


def test_changed_approved_release_refuses_completed_receipt_even_with_same_hello_tree(
    tmp_path: Path, owned_status_files: Path, monkeypatch: pytest.MonkeyPatch,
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
    tmp_path: Path, owned_status_files: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def run() -> None:
        async with startup_data(tmp_path, owned_status_files, monkeypatch) as value:
            check = await value.check()
            request_body = {"format": "brain.status-current.request.v2", "provider_id": P.value, "start_nonce": value.session.hello.start_nonce, "nonce": "a" * 32, "check": check.model_dump(mode="json")}
            reply = StatusCurrentQuery(value.runtime, value.producer).query(canonical_bytes(request_body))
            assert int.from_bytes(reply[:4], "big") == len(reply[4:]) <= 4096
            body = cast("dict[str, object]", loads_strict(reply[4:]))
            assert set(body) == {"format", "nonce", "identity"}
            identity = cast("dict[str, object]", body["identity"])
            assert len(identity) == 20 and "session_id" not in identity
            assert identity["installation_sha256"] == identity["observed_installation_sha256"] == hashlib.sha256(value.installation.path.read_bytes()).hexdigest()
            assert identity["purpose"] == "STARTUP" and identity["operation_id"] == check.operation_id
            assert identity["release"] == value.installation.value["release"]
            value.runtime.account_current_status(value.session, value.report(check))
    asyncio.run(run())


@pytest.mark.parametrize("changed", ["operation", "context", "account", "version", "tree", "future"])
def test_mismatched_report_refuses_then_original_clean_report_completes(
    tmp_path: Path, owned_status_files: Path, monkeypatch: pytest.MonkeyPatch, changed: str,
) -> None:
    async def run() -> None:
        async with startup_data(tmp_path, owned_status_files, monkeypatch) as value:
            check = await value.check()
            fields: dict[str, object] = {
                "operation": {"operation_id": "f" * 64}, "context": {"context_sha256": "e" * 64},
                "account": {"account_id": "acc_" + "0" * 26}, "version": {"cli_version": "999.0.0"},
                "tree": {"tree_sha256": "e" * 64}, "future": {"observed_utc_ns": value.clock.now_utc_ns() + 1},
            }[changed]
            before = value.path.read_bytes()
            with pytest.raises(RuntimeRefusedError):
                value.runtime.account_current_status(value.session, value.report(check, **fields))
            assert value.path.read_bytes() == before and not value.runtime._status_completed
            value.runtime.account_current_status(value.session, value.report(check))
            assert value.runtime._completed_status(value.session, value.account).operation_id == check.operation_id
    asyncio.run(run())


@pytest.mark.parametrize("reason", [None, BrainReason.SIGNIN_REQUIRED])
def test_negative_clean_report_retires_permit_without_grant_or_new_window(
    tmp_path: Path, owned_status_files: Path, monkeypatch: pytest.MonkeyPatch, reason: BrainReason | None,
) -> None:
    async def run() -> None:
        async with startup_data(tmp_path, owned_status_files, monkeypatch) as value:
            check = await value.check()
            value.runtime.account_current_status(value.session, value.report(check, signed_in=False, auth_method=None, reason=reason))
            value.owner.notify_startup(value.session)
            await value.runtime._flush()
            assert not value.path.exists() and not value.runtime._status_completed
            assert not value.runtime._current_status_exchanges and value.channel.sent.empty()
            assert len(value.owner._attempts) == 1 and not value.runtime._canaries
    asyncio.run(run())


def test_expired_sent_operation_retains_debt_until_actual_correlated_report_only(
    tmp_path: Path, owned_status_files: Path, monkeypatch: pytest.MonkeyPatch,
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
    tmp_path: Path, owned_status_files: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def run() -> None:
        async with startup_data(tmp_path, owned_status_files, monkeypatch, activated=False) as value:
            value.owner.notify_startup(value.session)
            await value.runtime._flush()
            assert value.channel.sent.empty() and not value.path.exists()
            assert not value.runtime._signins and not value.owner._attempts
            assert not value.runtime._current_status_pending
    asyncio.run(run())
