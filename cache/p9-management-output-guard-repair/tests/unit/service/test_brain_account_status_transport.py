"""Actual Core STATUS ownership and native-file intent; ordinary DATA peer seam.

Positive paths use the real Admin/account/SID/Journal/ContextPublisher, native
SystemClock and actual tester-owned files. The existing directory-profile fixture
uses the measured tester uid, never fake getuid/stat. Direct attach/_application
calls are explicit listener-policy DATA, not actual uid1001/1131/Root/CLI proof.
A CANCELLED input tests only Core correlation; its future Runner cleanup producer
is not implemented here. No credentials, paid calls or fabricated pending rows.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
from contextlib import asynccontextmanager
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

import pytest
from pydantic import ValidationError

from tests.unit.brain import record_builders as old
from tests.unit.brain.test_admin import action, request
from tests.unit.brain.test_admin_accounts import activate, add, applied, model_base, state_of
from tests.unit.brain.test_budget import P
from tests.unit.brain.test_runtime import TREE, Channel, hello, probe
from tests.unit.service.test_brain_account_context import IdentityData
from tests.unit.service.test_brain_account_context import files as files  # noqa: PLC0414 -- Real tester-owned custody profile, not production UID proof.
from tests.unit.service.test_brain_account_status import status_files as status_files  # noqa: PLC0414 -- Actual status child, same measured-owner fixture.
from trader.agent.brain.journal import BrainJournal
from trader.agent.brain.providers_state import provider_state_digest
from trader.agent.brain.runtime import (
    RUNNER_UID_OF,
    BrainRuntime,
    InstallationHeldError,
    RuntimeRefusedError,
    Session,
    StatusIntent,
)
from trader.config.secret_scan import brain_output_has_secret
from trader.sys.service import brain_account_context as context
from trader.sys.service import brain_admin as admin
from trader.sys.service import server as native
from trader_domain import brain_adminwire as aw
from trader_domain import brain_wire as bw
from trader_domain.brain_catalog import ProviderId, VendorPlan
from trader_domain.brain_records import AdminVerb, AiDispatchRecord, ProviderBookState
from trader_domain.brain_specs import CLAUDE_SPEC, CODEX_SPEC, SPECS
from trader_domain.clock import NS_PER_S, Clock, ManualClock, SystemClock

if TYPE_CHECKING:
    from collections.abc import AsyncIterator
    from pathlib import Path


@dataclass
class InstallationData:
    """Trusted installation-port DATA; no release or native READY proof."""

    clock: Clock
    held: bool = False

    def check(self, _provider: ProviderId) -> None:
        if self.held:
            raise InstallationHeldError


class PublishedChannel(Channel):
    def __init__(self, journal: BrainJournal, root: Path) -> None:
        super().__init__(journal)
        self.root = root
        self.entered = asyncio.Event()
        self.release: asyncio.Event | None = None
        self.publications: list[bytes] = []

    async def send(self, frame: bw.LinkFrame) -> None:
        if frame.verb is bw.LinkVerb.ACCOUNT_CHECK:
            assert type(frame.body) is bw.AccountStatusCheckV1
            path = self.root / "status" / f"{P.value}.json"
            raw = path.read_bytes()
            assert hashlib.sha256(raw).hexdigest() == frame.body.context_sha256
            document = json.loads(raw)
            assert document["operation_id"] == frame.body.operation_id
            assert document["core_signin_session_id"] == frame.body.session_id
            assert document["account_id"] == frame.body.account_id
            assert path.stat().st_nlink == 1
            self.publications.append(raw)
            self.entered.set()
            if self.release is not None:
                await self.release.wait()
        await super().send(frame)


@dataclass
class Pipeline:
    root: Path
    clock: Clock
    journal: BrainJournal
    runtime: BrainRuntime
    publisher: context.AccountContextPublisher
    controller: admin.BrainAdmin
    settings_file: admin.SettingsFile
    current: Session
    account: str
    sid: str
    channel: PublishedChannel
    installation: InstallationData
    check: bw.AccountStatusCheckV1 | None = None

    def event(self, state: bw.SignInState, **changes: object) -> bw.SignInEvent:
        fields: dict[str, object] = {
            "provider_id": P,
            "account_id": self.account,
            "session_id": self.sid,
            "state": state,
            "url": None,
            "user_code": None,
            "needs_paste": False,
            "expires_utc_ns": None,
            "reason": None,
        }
        fields.update(changes)
        return bw.SignInEvent.model_validate(fields, strict=True)

    def verify(self) -> None:
        self.runtime.signin_event(self.current, self.event(bw.SignInState.VERIFYING))

    async def deliver(self) -> bw.AccountStatusCheckV1:
        await self.runtime._flush()
        found = []
        while not self.channel.sent.empty():
            frame = self.channel.sent.get_nowait()
            if frame.verb is bw.LinkVerb.ACCOUNT_CHECK:
                assert type(frame.body) is bw.AccountStatusCheckV1
                found.append(frame.body)
        assert len(found) == 1
        self.check = found[0]
        return self.check

    def report(self, **changes: object) -> bw.AccountStatusReportV1:
        assert self.check is not None
        fields: dict[str, object] = {
            "operation_version": 1,
            "session_id": self.check.session_id,
            "operation_id": self.check.operation_id,
            "context_sha256": self.check.context_sha256,
            "provider_id": P,
            "account_id": self.check.account_id,
            "installed": True,
            "cli_version": self.current.hello.cli_version,
            "tree_sha256": self.current.hello.tree_sha256,
            "version_ok": True,
            "signed_in": True,
            "auth_method": "oauth",
            "reason": None,
            "observed_utc_ns": self.clock.now_utc_ns(),
        }
        fields.update(changes)
        return bw.AccountStatusReportV1.model_validate(fields, strict=True)

    def done(self) -> None:
        self.runtime.signin_event(self.current, self.event(bw.SignInState.DONE_OK))

    async def cancel_and_ack_data(self) -> None:
        self.runtime.signin_cancel(P, self.sid)
        await self.runtime._flush()
        self.runtime.signin_event(
            self.current,
            self.event(bw.SignInState.CANCELLED, reason=bw.BrainReason.CANCELLED.value),
        )


@asynccontextmanager
async def pipeline(
    tmp_path: Path,
    root: Path,
    *,
    bound: bool = True,
    clock: Clock | None = None,
    active_spare: bool = False,
) -> AsyncIterator[Pipeline]:
    selected = SystemClock() if clock is None else clock
    directory = tmp_path / "status-owner-journal"
    directory.mkdir(mode=0o700)
    base = model_base()  # Existing validated HUMAN model DATA, not a model fallback.
    policy, models = admin.snapshot(base)
    with BrainJournal.open(directory, selected, state_digest=provider_state_digest) as journal:
        specs = {
            **SPECS,
            P: replace(CLAUDE_SPEC, tree_sha256=TREE),
            ProviderId.CODEX_CLI: replace(CODEX_SPEC, tree_sha256=TREE),
        }
        runtime = BrainRuntime(
            journal,
            selected,
            policy,
            specs,
            models,
            prompt_guard=lambda _text: False,
            output_guard=brain_output_has_secret,
            charter_hash=None,
        )
        publisher = context.AccountContextPublisher(journal, selected, IdentityData())
        runtime.bind_login_contexts(publisher)
        if bound:
            runtime.bind_status_contexts(publisher)
        installation = InstallationData(
            selected
        )  # Trusted-installation port DATA, no native release proof.
        runtime._bind_installation(installation)
        # PR196: binding holds every provider until its owner resumes the pinned ones; the
        # trusted port DATA resumes them exactly as a same-pin owner sample would.
        pinned = frozenset(
            provider for provider, spec in runtime._specs.items() if spec.tree_sha256 is not None
        )
        runtime._installation_resume(installation, dict(runtime._specs), pinned)
        assert pinned == {P, ProviderId.CODEX_CLI}
        assert runtime._installation_holds == set(specs) - pinned  # Unpinned stay held.
        settings_file = admin.SettingsFile(tmp_path, journal, base)
        try:
            controller = admin.BrainAdmin(base, runtime, settings_file, contexts=publisher)
            channel = PublishedChannel(journal, root)
            current = runtime.attach(RUNNER_UID_OF[P], hello(), channel)
            if active_spare:
                # Real HUMAN setup before the target's add/sign-in. The target
                # remains unactivated at generation0 for its own canary context.
                spare = add(controller)
                activated = applied(activate(controller, spare))
                assert activated.account_id == spare
                assert activated.state == "APPLIED"
            account = add(controller)
            start = applied(controller.handle(action(AdminVerb.SIGNIN_START, account=account)))
            assert start.session_id is not None
            await runtime._flush()
            value = Pipeline(
                root,
                selected,
                journal,
                runtime,
                publisher,
                controller,
                settings_file,
                current,
                account,
                start.session_id,
                channel,
                installation,
            )
            try:
                yield value
            finally:
                cleanup_error = None
                try:
                    await runtime.close()
                except RuntimeRefusedError as error:
                    cleanup_error = error
                if cleanup_error is not None:
                    # Never erase unknown physical work to make a fixture close.
                    assert (
                        (
                            cleanup_error.code == "STATUS_CLEANUP_UNCONFIRMED"
                            and runtime._status_exchanges
                        )
                        or runtime._status_context_failed
                        or runtime._login_context_failed
                    )
        finally:
            settings_file.close()


def test_real_native_clock_intent_is_published_before_one_strict_check(
    status_files: Path, tmp_path: Path
) -> None:
    async def run() -> None:
        async with pipeline(tmp_path, status_files) as value:
            assert isinstance(value.clock, SystemClock)
            value.verify()
            intent = value.runtime.pending_status(value.current, value.sid)
            assert intent is not None
            before = (status_files / "status" / f"{P.value}.json").read_bytes()
            value.verify()
            check = await value.deliver()
            assert (
                check.account_id,
                check.session_id,
                check.operation_id,
                check.context_sha256,
            ) == (value.account, value.sid, intent.operation_id, hashlib.sha256(before).hexdigest())
            assert value.channel.publications == [before]
            value.verify()
            await value.runtime._flush()
            assert value.channel.sent.empty()
            assert (status_files / "status" / f"{P.value}.json").read_bytes() == before
            await value.cancel_and_ack_data()

    asyncio.run(run())


def test_report_then_done_retires_both_real_permits_before_completed_receipt(
    status_files: Path, tmp_path: Path
) -> None:
    async def run() -> None:
        async with pipeline(tmp_path, status_files) as value:
            value.verify()
            await value.deliver()
            with pytest.raises(RuntimeRefusedError, match="STATUS_COMPLETION_UNAVAILABLE"):
                value.done()
            assert value.runtime._status_completed == {}
            report = value.report()
            listener = native.BrainServer(value.runtime, path=tmp_path / "brain.sock", socket_gid=0)
            with pytest.raises(RuntimeRefusedError, match="APPLICATION_CAPABILITY_UNAVAILABLE"):
                listener._application(value.current, value.check)
            listener._application(
                value.current, report
            )  # Actual dispatch, declared listener-policy DATA.
            assert value.runtime._status_completed == {}
            assert state_of(value.runtime, value.account) is ProviderBookState.SIGNING_IN
            value.done()
            assert not (status_files / "status" / f"{P.value}.json").exists()
            assert not (status_files / "login" / f"{P.value}.json").exists()
            completed = value.runtime._completed_status(value.current, value.account)
            assert completed == report
            assert completed is not report
            assert state_of(value.runtime, value.account) is ProviderBookState.CHECKING
            assert value.runtime._canaries == set()
            with pytest.raises(RuntimeRefusedError, match="STATUS_REPORT_REFUSED"):
                value.runtime.account_status(value.current, report)
            with pytest.raises(RuntimeRefusedError):
                value.done()

    asyncio.run(run())


@pytest.mark.parametrize("bound", [False, True])
def test_legacy_report_never_grants_probe_or_forecast_even_without_status_owner(
    status_files: Path, tmp_path: Path, bound: bool
) -> None:
    async def run() -> None:
        async with pipeline(tmp_path, status_files, bound=bound) as value:
            value.runtime.signin_cancel(P, value.sid)
            legacy = bw.ProviderStatusReport(
                provider_id=P,
                account_id=value.account,
                installed=True,
                cli_version=value.current.hello.cli_version,
                tree_sha256=value.current.hello.tree_sha256,
                version_ok=True,
                signed_in=True,
                auth_method="oauth",
                reason=None,
                observed_utc_ns=value.clock.now_utc_ns(),
            )
            value.runtime.status(value.current, legacy)
            assert value.runtime.forecast_routes() == ()
            # No caller-supplied legacy truth can mint the new completed receipt.
            with pytest.raises(RuntimeRefusedError, match="SIGNED_IN_CONTEXT_REQUIRED"):
                value.runtime._completed_status(value.current, value.account)
            done = value.runtime.submit(
                probe(ManualClock(value.clock.now_utc_ns()), account=value.account)
            )
            await value.runtime.start()
            with pytest.raises(RuntimeRefusedError):
                await done
            assert not any(
                type(entry.record) is AiDispatchRecord for entry in value.journal.replay()
            )

    asyncio.run(run())


@pytest.mark.parametrize(
    "fault",
    [
        "session",
        "account",
        "unbound-account",
        "operation",
        "context",
        "version",
        "tree",
        "time",
        "nonce",
    ],
)
def test_foreign_report_bindings_do_not_consume_current_pending_status(
    status_files: Path, tmp_path: Path, fault: str
) -> None:
    async def run() -> None:
        async with pipeline(tmp_path, status_files) as value:
            value.verify()
            await value.deliver()
            changes: dict[str, object] = {}
            if fault == "session":
                changes["session_id"] = "sgn_" + "2" * 26
            elif fault == "account":
                changes["account_id"] = add(value.controller)
            elif fault == "unbound-account":
                changes["account_id"] = None
            elif fault == "operation":
                changes["operation_id"] = "f" * 64
            elif fault == "context":
                changes["context_sha256"] = "f" * 64
            elif fault == "version":
                changes["cli_version"] = "synthetic-other"
            elif fault == "tree":
                changes["tree_sha256"] = "f" * 64
            elif fault == "time":
                changes["observed_utc_ns"] = 0
            else:
                object.__setattr__(value.current.hello, "start_nonce", "f" * 32)
            if fault == "unbound-account":
                # The exact wire schema rejects None before a Runtime call.
                with pytest.raises(ValidationError):
                    value.report(**changes)
            else:
                with pytest.raises(RuntimeRefusedError):
                    value.runtime.account_status(value.current, value.report(**changes))
            assert value.runtime._status_completed == {}
            assert value.runtime._status_exchanges[value.sid].report is None

    asyncio.run(run())


def test_report_before_send_and_duplicate_report_are_refused(
    status_files: Path, tmp_path: Path
) -> None:
    async def run() -> None:
        async with pipeline(tmp_path, status_files) as value:
            value.verify()
            queued = next(
                frame.body
                for _, frame in value.runtime._outbox
                if frame.verb is bw.LinkVerb.ACCOUNT_CHECK
            )
            assert type(queued) is bw.AccountStatusCheckV1
            value.check = queued
            with pytest.raises(RuntimeRefusedError, match="STATUS_REPORT_REFUSED"):
                value.runtime.account_status(value.current, value.report())
            await value.deliver()
            value.runtime.account_status(value.current, value.report())
            with pytest.raises(RuntimeRefusedError, match="STATUS_REPORT_REFUSED"):
                value.runtime.account_status(value.current, value.report())
            value.done()

    asyncio.run(run())


@pytest.mark.parametrize("signed_in", [False, None])
def test_clean_negative_report_cannot_become_done_ok(
    status_files: Path, tmp_path: Path, signed_in: bool | None
) -> None:
    async def run() -> None:
        async with pipeline(tmp_path, status_files) as value:
            value.verify()
            await value.deliver()
            value.runtime.account_status(
                value.current,
                value.report(
                    signed_in=signed_in, auth_method=None, reason=bw.BrainReason.NOT_SIGNED_IN
                ),
            )
            with pytest.raises(RuntimeRefusedError, match="STATUS_COMPLETION_UNAVAILABLE"):
                value.done()
            value.runtime.signin_event(
                value.current,
                value.event(bw.SignInState.FAILED, reason=bw.BrainReason.NOT_SIGNED_IN.value),
            )
            assert value.runtime._status_completed == {}
            assert not value.runtime._status_exchanges

    asyncio.run(run())


def test_unsent_cancel_removes_queue_without_fabricating_cleanup_debt(
    status_files: Path, tmp_path: Path
) -> None:
    async def run() -> None:
        async with pipeline(tmp_path, status_files) as value:
            value.verify()
            value.runtime.signin_cancel(P, value.sid)
            assert not value.runtime._status_exchanges
            assert all(
                frame.verb is not bw.LinkVerb.ACCOUNT_CHECK for _, frame in value.runtime._outbox
            )
            assert not (status_files / "status" / f"{P.value}.json").exists()
            assert not value.channel.publications

    asyncio.run(run())


def test_sending_status_fences_quiescence_and_cancel_requires_exact_ack(
    status_files: Path, tmp_path: Path
) -> None:
    async def run() -> None:
        async with pipeline(tmp_path, status_files) as value:
            value.verify()
            value.channel.release = asyncio.Event()
            flushing = asyncio.create_task(value.runtime._flush())
            async with asyncio.timeout(2):
                await value.channel.entered.wait()
            assert not value.runtime._outbox
            assert (
                value.runtime._installation_quiescent(value.installation, frozenset({P})) is False
            )
            value.runtime.signin_cancel(P, value.sid)
            assert value.sid in value.runtime._status_exchanges
            value.channel.release.set()
            await flushing
            await value.runtime._flush()
            with pytest.raises(RuntimeRefusedError, match="STATUS_CLEANUP_ACK_REFUSED"):
                value.runtime.signin_event(value.current, value.event(bw.SignInState.CANCELLED))
            assert value.sid in value.runtime._status_exchanges
            value.runtime.signin_event(
                value.current,
                value.event(bw.SignInState.CANCELLED, reason=bw.BrainReason.CANCELLED.value),
            )
            assert not value.runtime._status_exchanges
            assert value.runtime._installation_quiescent(value.installation, frozenset({P})) is True
            assert value.runtime._status_completed == {}

    asyncio.run(run())


@pytest.mark.parametrize("cleanup", ["report", "ack"])
def test_cancelled_status_rejects_late_report_done_and_wrong_session_ack(
    status_files: Path, tmp_path: Path, cleanup: str
) -> None:
    async def run() -> None:
        async with pipeline(tmp_path, status_files) as value:
            value.verify()
            await value.deliver()
            path = status_files / "status" / f"{P.value}.json"
            original = path.read_bytes()
            value.runtime.signin_cancel(P, value.sid)
            await value.runtime._flush()
            assert path.read_bytes() == original
            with pytest.raises(RuntimeRefusedError):
                value.done()
            foreign = replace(value.current)
            with pytest.raises(RuntimeRefusedError, match="CURRENT_SESSION_REQUIRED"):
                value.runtime.signin_event(
                    foreign,
                    value.event(bw.SignInState.CANCELLED, reason=bw.BrainReason.CANCELLED.value),
                )
            assert value.sid in value.runtime._status_exchanges
            if cleanup == "report":
                value.runtime.account_status(value.current, value.report())
            else:
                value.runtime.signin_event(
                    value.current,
                    value.event(bw.SignInState.CANCELLED, reason=bw.BrainReason.CANCELLED.value),
                )
            assert value.sid not in value.runtime._status_exchanges
            assert value.sid not in value.runtime._status_pending
            assert not path.exists()
            assert not value.runtime._status_completed
            with pytest.raises(RuntimeRefusedError):
                value.done()

    asyncio.run(run())


def test_eof_fresh_hello_new_sid_and_elapsed_time_never_clear_unknown_work(
    status_files: Path, tmp_path: Path
) -> None:
    async def run() -> None:
        clock = ManualClock(old.AT_NS)
        async with pipeline(tmp_path, status_files, clock=clock) as value:
            value.verify()
            await value.deliver()
            path = status_files / "status" / f"{P.value}.json"
            original = path.read_bytes()
            inode = path.stat().st_ino
            value.runtime.detach(value.current)
            assert path.read_bytes() == original
            assert path.stat().st_ino == inode
            assert not (status_files / "login" / f"{P.value}.json").exists()
            assert value.runtime.available
            assert state_of(value.runtime, value.account) is ProviderBookState.UNAVAILABLE
            assert value.sid in value.runtime._status_exchanges
            fresh = value.runtime.attach(
                RUNNER_UID_OF[P],
                hello().model_copy(update={"start_nonce": "f" * 32}),
                Channel(value.journal),
            )
            clock.advance_ns(1000 * NS_PER_S)
            value.runtime._expire_statuses()
            assert path.read_bytes() == original
            assert path.stat().st_ino == inode
            assert value.sid in value.runtime._status_exchanges
            with pytest.raises(RuntimeRefusedError, match="STATUS_CLEANUP_UNCONFIRMED"):
                value.runtime.check_signin_start(P)
            assert (
                value.runtime._installation_quiescent(value.installation, frozenset({P})) is False
            )
            assert (
                value.runtime._installation_quiescent(
                    value.installation, frozenset({ProviderId.CODEX_CLI})
                )
                is True
            )
            other = value.runtime.attach(
                RUNNER_UID_OF[ProviderId.CODEX_CLI],
                bw.RunnerHello(
                    provider_id=ProviderId.CODEX_CLI,
                    cli_version=CODEX_SPEC.version_pin,
                    tree_sha256=TREE,
                    start_nonce="a" * 32,
                ),
                Channel(value.journal),
            )
            assert value.runtime.check_signin_start(ProviderId.CODEX_CLI) is other
            assert value.runtime.runner_session(P) is fresh

    asyncio.run(run())


@pytest.mark.parametrize("during", ["before-pop", "during-check"])
def test_installation_hold_never_becomes_fake_context_io_corruption(
    status_files: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, during: str
) -> None:
    async def run() -> None:
        async with pipeline(tmp_path, status_files) as value:
            value.verify()
            if during == "before-pop":
                value.installation.held = True
            else:
                actual = value.publisher.check_status

                def hold_after_actual(intent: StatusIntent) -> None:
                    actual(intent)
                    value.installation.held = True

                monkeypatch.setattr(value.publisher, "check_status", hold_after_actual)
            await value.runtime._flush()
            assert value.runtime.available
            assert not value.runtime._status_context_failed
            assert not value.channel.publications
            assert value.runtime._status_completed == {}

    asyncio.run(run())


@pytest.mark.parametrize("which", ["status", "login"])
def test_real_retirement_uncertainty_never_promotes_completed_receipt(
    status_files: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, which: str
) -> None:
    async def run() -> None:
        async with pipeline(tmp_path, status_files) as value:
            value.verify()
            await value.deliver()
            value.runtime.account_status(value.current, value.report())

            def refuse(*_args: object) -> None:
                raise OSError("owned retirement DATA fault")

            with monkeypatch.context() as patch:
                patch.setattr(
                    value.publisher,
                    "retire_status" if which == "status" else "retire_login",
                    refuse,
                )
                with pytest.raises(RuntimeRefusedError, match="RETIREMENT_UNCONFIRMED"):
                    value.done()
            assert not value.runtime._status_completed
            assert not value.runtime.available
            view = value.runtime.signin_view(value.sid)
            assert view is not None
            assert view.state is bw.SignInState.VERIFYING

    asyncio.run(run())


@pytest.mark.parametrize("sent", [False, True])
def test_actual_intent_expiry_never_executes_unsent_or_clears_sent_work(
    status_files: Path, tmp_path: Path, sent: bool
) -> None:
    async def run() -> None:
        clock = ManualClock(old.AT_NS)
        async with pipeline(tmp_path, status_files, clock=clock) as value:
            value.verify()
            intent = value.runtime.pending_status(value.current, value.sid)
            assert intent is not None
            if sent:
                await value.deliver()
            path = status_files / "status" / f"{P.value}.json"
            original = path.read_bytes()
            clock.advance_ns(intent.expires_mono_ns - clock.monotonic_ns())
            await value.runtime._flush()
            view = value.runtime.signin_view(value.sid)
            assert view is not None
            assert view.state is bw.SignInState.EXPIRED
            assert not value.runtime._status_completed
            if sent:
                assert path.read_bytes() == original
                assert value.sid in value.runtime._status_exchanges
                assert len(value.channel.publications) == 1
                value.runtime.signin_event(
                    value.current,
                    value.event(bw.SignInState.CANCELLED, reason=bw.BrainReason.CANCELLED.value),
                )
                assert not value.runtime._status_exchanges
                assert value.sid not in value.runtime._status_pending
                assert not path.exists()
                assert value.runtime.signin_view(value.sid) == view
            else:
                assert not path.exists()
                assert not value.runtime._status_exchanges
                assert not value.channel.publications

    asyncio.run(run())


def test_same_validated_configuration_preserves_disabled_manual_status_preparation(
    status_files: Path, tmp_path: Path
) -> None:
    async def run() -> None:
        async with pipeline(tmp_path, status_files) as value:
            assert P not in value.runtime.settings.enabled
            value.verify()
            pending = value.runtime.pending_status(value.current, value.sid)
            path = status_files / "status" / f"{P.value}.json"
            original, identity = path.read_bytes(), path.stat()
            outbox = tuple(value.runtime._outbox)
            value.runtime.configure(value.runtime.settings, dict(value.runtime._models))
            assert value.runtime.pending_status(value.current, value.sid) is pending
            assert tuple(value.runtime._outbox) == outbox
            assert path.read_bytes() == original
            after = path.stat()
            assert (
                after.st_dev,
                after.st_ino,
                after.st_mode,
                after.st_nlink,
                after.st_size,
                after.st_mtime_ns,
                after.st_ctime_ns,
            ) == (
                identity.st_dev,
                identity.st_ino,
                identity.st_mode,
                identity.st_nlink,
                identity.st_size,
                identity.st_mtime_ns,
                identity.st_ctime_ns,
            )
            await value.deliver()
            await value.cancel_and_ack_data()

    asyncio.run(run())


def test_completed_current_receipt_preserves_real_added_account_probe_and_budget_guards(
    status_files: Path, tmp_path: Path
) -> None:
    async def run() -> None:
        async with pipeline(tmp_path, status_files, active_spare=True) as value:
            value.verify()
            await value.deliver()
            value.runtime.account_status(value.current, value.report())
            value.done()
            enabled = value.controller.handle(
                request(value.settings_file, verb=AdminVerb.PROVIDER_ENABLE, provider=P, changes=())
            )
            assert type(enabled) is aw.AdminStateV2
            assert enabled.state == "APPLIED"
            # Only request-builder UTC DATA is copied into the old pure job helper.
            # The actual runtime, journal and publisher retain the native SystemClock.
            job = probe(ManualClock(value.clock.now_utc_ns()), account=value.account)
            future = value.runtime.submit(job)
            queued = next(row[3] for row in value.runtime._queue if row[3].job == job)
            session, debit, check = value.runtime._prepare(queued)
            assert session is value.current
            assert debit.account_id == value.account
            assert debit.context_generation == 0  # Actual add provenance, no fabricated activation.
            assert check is None
            assert value.runtime._canaries == set()
            assert value.runtime.forecast_routes() == ()
            assert not any(
                type(entry.record) is AiDispatchRecord for entry in value.journal.replay()
            )
            future.cancel()  # No dispatch, paid call, canary execution or result is invented.

    asyncio.run(run())


@pytest.mark.parametrize("fault", ["reason", "expiry", "account"])
def test_cancel_cleanup_ack_requires_exact_current_empty_transient_tuple(
    status_files: Path, tmp_path: Path, fault: str
) -> None:
    async def run() -> None:
        async with pipeline(tmp_path, status_files) as value:
            value.verify()
            await value.deliver()
            value.runtime.signin_cancel(P, value.sid)
            await value.runtime._flush()
            fields: dict[str, object] = {"reason": bw.BrainReason.CANCELLED.value}
            if fault == "reason":
                fields["reason"] = None
            elif fault == "expiry":
                fields["expires_utc_ns"] = value.clock.now_utc_ns() + NS_PER_S
            else:
                fields["account_id"] = add(value.controller)
            with pytest.raises(RuntimeRefusedError, match="STATUS_CLEANUP_ACK_REFUSED"):
                value.runtime.signin_event(
                    value.current, value.event(bw.SignInState.CANCELLED, **fields)
                )
            assert value.sid in value.runtime._status_exchanges
            assert not value.runtime._status_completed
            value.runtime.signin_event(
                value.current,
                value.event(bw.SignInState.CANCELLED, reason=bw.BrainReason.CANCELLED.value),
            )
            assert not value.runtime._status_exchanges

    asyncio.run(run())


@pytest.mark.parametrize(
    "scope", ["same-account", "other-account", "unbound-inventory", "provider-version"]
)
def test_legacy_negative_revocation_is_account_bound_or_actual_provider_code_scoped(
    status_files: Path, tmp_path: Path, scope: str
) -> None:
    async def run() -> None:
        async with pipeline(tmp_path, status_files) as value:
            value.verify()
            await value.deliver()
            value.runtime.account_status(value.current, value.report())
            value.done()
            assert value.runtime._completed_status(value.current, value.account).signed_in is True
            fields = {
                name: getattr(value.report(), name) for name in bw.ProviderStatusReport.model_fields
            }
            fields.update(signed_in=False, auth_method=None, reason=bw.BrainReason.NOT_SIGNED_IN)
            if scope == "other-account":
                fields["account_id"] = add(value.controller)
            elif scope == "unbound-inventory":
                fields.update(account_id=None, signed_in=None)
            elif scope == "provider-version":
                fields.update(version_ok=False, reason=bw.BrainReason.VERSION_MISMATCH)
            value.runtime.status(
                value.current, bw.ProviderStatusReport.model_validate(fields, strict=True)
            )
            if scope in {"same-account", "provider-version"}:
                with pytest.raises(RuntimeRefusedError, match="SIGNED_IN_CONTEXT_REQUIRED"):
                    value.runtime._completed_status(value.current, value.account)
            else:
                # An unbound inventory is no new positive evidence and cannot
                # claim signout of this different account. No account is selected.
                assert (
                    value.runtime._completed_status(value.current, value.account).signed_in is True
                )
            fields.update(
                account_id=value.account,
                signed_in=True,
                version_ok=True,
                auth_method="oauth",
                reason=None,
            )
            value.runtime.status(
                value.current, bw.ProviderStatusReport.model_validate(fields, strict=True)
            )
            if scope in {"same-account", "provider-version"}:
                with pytest.raises(RuntimeRefusedError, match="SIGNED_IN_CONTEXT_REQUIRED"):
                    value.runtime._completed_status(value.current, value.account)
            assert value.runtime.forecast_routes() == ()

    asyncio.run(run())


def test_status_shares_actual_configured_capacity_and_releases_only_owned_ack(
    status_files: Path, tmp_path: Path
) -> None:
    async def run() -> None:
        async with pipeline(tmp_path, status_files) as value:
            configured = value.controller.handle(
                request(
                    value.settings_file,
                    changes=(aw.SettingChangeV2(key="ai.max_concurrent_calls", value=1),),
                )
            )
            assert type(configured) is aw.AdminStateV2
            assert configured.state == "APPLIED"
            assert value.runtime.settings.max_concurrent_calls == 1
            value.verify()
            await value.deliver()
            other_provider = ProviderId.CODEX_CLI
            other_channel = Channel(value.journal)
            other = value.runtime.attach(
                RUNNER_UID_OF[other_provider],
                bw.RunnerHello(
                    provider_id=other_provider,
                    cli_version=CODEX_SPEC.version_pin,
                    tree_sha256=TREE,
                    start_nonce="c" * 32,
                ),
                other_channel,
            )
            other_account = add(value.controller, VendorPlan.CHATGPT_PLUS, other_provider)
            started = applied(
                value.controller.handle(
                    action(
                        AdminVerb.SIGNIN_START,
                        provider=other_provider,
                        account=other_account,
                    )
                )
            )
            assert started.session_id is not None
            other_sid = started.session_id
            await value.runtime._flush()  # The actual DATA peer receives its LOGIN first.
            value.runtime.signin_event(
                other,
                bw.SignInEvent(
                    provider_id=other_provider,
                    account_id=other_account,
                    session_id=other_sid,
                    state=bw.SignInState.VERIFYING,
                    url=None,
                    user_code=None,
                    needs_paste=False,
                    expires_utc_ns=None,
                    reason=None,
                ),
            )
            await value.runtime._flush()
            assert value.runtime._status_active_count() == 1
            assert any(
                owner is other and frame.verb is bw.LinkVerb.ACCOUNT_CHECK
                for owner, frame in value.runtime._outbox
            )
            before = []
            while not other_channel.sent.empty():
                before.append(other_channel.sent.get_nowait())
            assert all(frame.verb is not bw.LinkVerb.ACCOUNT_CHECK for frame in before)
            with pytest.raises(RuntimeRefusedError, match="STATUS_CLEANUP_UNCONFIRMED"):
                value.runtime.check_signin_start(P)
            await value.cancel_and_ack_data()
            await value.runtime._flush()
            delivered = []
            while not other_channel.sent.empty():
                delivered.append(other_channel.sent.get_nowait())
            checks = [frame.body for frame in delivered if frame.verb is bw.LinkVerb.ACCOUNT_CHECK]
            assert len(checks) == 1
            check = checks[0]
            assert type(check) is bw.AccountStatusCheckV1
            assert (
                check.context_sha256
                == hashlib.sha256(
                    (status_files / "status" / f"{other_provider.value}.json").read_bytes()
                ).hexdigest()
            )
            assert value.runtime._status_active_count() == 1
            value.runtime.signin_cancel(other_provider, other_sid)
            await value.runtime._flush()
            value.runtime.signin_event(
                other,
                bw.SignInEvent(
                    provider_id=other_provider,
                    account_id=other_account,
                    session_id=other_sid,
                    state=bw.SignInState.CANCELLED,
                    url=None,
                    user_code=None,
                    needs_paste=False,
                    expires_utc_ns=None,
                    reason=bw.BrainReason.CANCELLED.value,
                ),
            )
            assert not value.runtime._status_exchanges
            assert value.runtime._status_active_count() == 0
            assert value.runtime.available
            assert not value.runtime._status_completed

    asyncio.run(run())


def test_brain_account_status_transport_pins_its_subject_constants() -> None:
    assert ProviderId.CODEX_CLI.value == "codex_cli"
