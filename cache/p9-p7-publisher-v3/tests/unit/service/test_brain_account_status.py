"""Actual journal/Admin/filesystem STATUS intent; no execution or account proof.

Reused native files have the ACTUAL tester uid/gid under a declared synthetic
directory profile. ManualClock/kernel leaves, authenticated HUMAN requests and
runner channels are unit DATA. No uid/stat is faked, credentials are not opened,
and no Root/Core1001/mount/P0/CLI/STATUS transport acceptance is claimed.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import os
import stat
import sys
from contextlib import contextmanager
from dataclasses import FrozenInstanceError, dataclass
from typing import TYPE_CHECKING

import pytest

from tests.unit.brain.test_admin import action, owners, published_operation, request
from tests.unit.brain.test_admin_accounts import add, applied, code_request
from tests.unit.brain.test_budget import P
from tests.unit.brain.test_runtime import Channel, connect, hello
from tests.unit.config.support import HUMAN, row, valid_bootstrap
from tests.unit.service.test_brain_account_context import IdentityData
from tests.unit.service.test_brain_account_context import files as files  # noqa: PLC0414 -- Reuse actual-file DATA ownership profile; old fixture stays unchanged.
from trader.agent.brain.accounts import AccountBook
from trader.agent.brain.journal import BrainJournal, JournalBrokenError
from trader.agent.brain.providers_state import provider_state_digest
from trader.agent.brain.runtime import (
    BrainRuntime,
    InstallationHeldError,
    RuntimeRefusedError,
    Session,
    StatusContextIOError,
)
from trader.config.keys import PROVIDER_ENABLED_KEYS
from trader.config.settings import build_settings
from trader.sys.service import brain as brain_owner_source
from trader.sys.service import brain_account_context as context
from trader.sys.service import brain_account_operation as operation_source
from trader.sys.service import brain_admin as admin_source
from trader.sys.service.brain_admin import BrainAdmin
from trader_domain import brain_adminwire as aw
from trader_domain.brain_catalog import ProviderId
from trader_domain.brain_records import (
    AccountOperationRecordV1,
    AdminVerb,
    BrainAdminRecord,
    ProviderBookState,
    ProviderStateRecord,
)
from trader_domain.brain_wire import (
    AccountStatusCheckV1,
    LinkVerb,
    ProviderStatusReport,
    SignInEvent,
    SignInState,
)
from trader_domain.clock import NS_PER_S, ManualClock

if TYPE_CHECKING:
    from collections.abc import Iterator
    from pathlib import Path
    from types import FrameType

    from _typeshed import TraceFunction


@pytest.fixture
def status_files(files: Path) -> Path:
    # Production must provision this Core-owned child through IMAGE, never mkdir
    # in the publisher. This actual local directory is explicit fixture DATA.
    child = files / "status"
    child.mkdir(mode=0o755)
    child.chmod(0o755)
    return files


@dataclass
class AdmissionData:
    """Declared installation-check DATA port, never a native trust/ready proof."""

    clock: ManualClock
    held: bool = False

    def check(self, _provider: ProviderId) -> None:
        if self.held:
            raise InstallationHeldError


@dataclass
class Rig:
    root: Path
    clock: ManualClock
    journal: BrainJournal
    runtime: BrainRuntime
    publisher: context.AccountContextPublisher
    controller: BrainAdmin
    current: Session
    account: str
    sid: str
    admission: AdmissionData | None

    @property
    def path(self) -> Path:
        return self.root / "status" / f"{P.value}.json"

    def event(self, state: SignInState, **changes: object) -> SignInEvent:
        data: dict[str, object] = {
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
        data.update(changes)
        return SignInEvent.model_validate(data, strict=True)

    def verify(self) -> None:
        self.runtime.signin_event(self.current, self.event(SignInState.VERIFYING))


@contextmanager
def rig(
    tmp_path: Path,
    root: Path,
    *,
    bound: bool = True,
    retire: bool = True,
    admission: bool = False,
    physical: bool = False,
) -> Iterator[Rig]:
    if physical:
        category = root / "operations"
        category.mkdir(mode=0o755)
        category.chmod(0o755)
    with owners(tmp_path, account_operations=root if physical else None) as (
        base,
        clock,
        journal,
        runtime,
        settings_file,
        _controller,
    ):
        if physical:
            assert bound
            assert not admission
            controller = _controller
            publisher = controller._contexts
            assert type(publisher) is context.AccountContextPublisher
            installed = None
        else:
            publisher = context.AccountContextPublisher(journal, clock, IdentityData())
            runtime.bind_login_contexts(publisher)
            if bound:
                runtime.bind_status_contexts(publisher)
            installed = AdmissionData(clock) if admission else None
            if installed is not None:
                runtime._bind_installation(installed)
                # PR196: binding holds every provider until its owner resumes the pinned ones.
                pinned = frozenset(
                    provider
                    for provider, spec in runtime._specs.items()
                    if spec.tree_sha256 is not None
                )
                runtime._installation_resume(installed, dict(runtime._specs), pinned)
                assert pinned
                assert runtime._installation_holds == set(runtime._specs) - pinned  # Unpinned.
            controller = BrainAdmin(base, runtime, settings_file, contexts=publisher)
        current = connect(runtime, Channel(journal))
        account = add(controller)
        reply = applied(controller.handle(action(AdminVerb.SIGNIN_START, account=account)))
        assert reply.session_id is not None
        value = Rig(
            root,
            clock,
            journal,
            runtime,
            publisher,
            controller,
            current,
            account,
            reply.session_id,
            installed,
        )
        try:
            yield value
        finally:
            if retire:
                try:
                    asyncio.run(runtime.close())
                except RuntimeRefusedError:
                    assert runtime._status_context_failed or runtime._login_context_failed


def snapshot(path: Path) -> tuple[bytes, tuple[int, ...]]:
    data = path.read_bytes()
    native = path.lstat()
    return data, context._file_identity(native)


def test_real_current_verifying_publishes_fresh_status_intent(
    status_files: Path, tmp_path: Path
) -> None:
    with rig(tmp_path, status_files) as value:
        # A real later SIGNIN_CODE and unrelated ACCOUNT_ADD remain legitimate
        # lineage. No blanket "any later provider admin" test is acceptable.
        value.runtime.signin_event(
            value.current,
            value.event(
                SignInState.WAITING_USER,
                url="https://claude.ai/oauth/authorize?synthetic=1",
                needs_paste=True,
            ),
        )
        applied(value.controller.handle(code_request(value.sid, "Synthetic-Code-1234")))
        assert add(value.controller) != value.account
        login = value.root / "login" / f"{P.value}.json"
        old_login = snapshot(login)
        # Actual VERIFYING may arrive after LOGIN's staging window. It does not
        # extend that old permit or fabricate an original Core LOGIN deadline.
        value.clock.advance_ns(301 * NS_PER_S)
        before = value.journal.replay()
        value.verify()
        intent = value.runtime.pending_status(value.current, value.sid)
        assert intent is not None
        raw, identity = snapshot(value.path)
        document = json.loads(raw)
        assert set(document) == {
            "format",
            "purpose",
            "operation_id",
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
        assert document["format"] == "brain.account-status-context.v1"
        assert document["purpose"] == "POST_SIGNIN_STATUS"
        preimage = {
            "format": "brain.post-signin-status-id.v1",
            **{
                name: document[name]
                for name in (
                    "provider_id",
                    "account_id",
                    "core_signin_session_id",
                    "signin_admin_record_hash",
                    "start_nonce",
                )
            },
        }
        canonical = json.dumps(preimage, sort_keys=True, separators=(",", ":")).encode("ascii")
        assert intent.operation_id == hashlib.sha256(canonical).hexdigest()
        assert intent.context_sha256 == hashlib.sha256(raw).hexdigest()
        assert intent.account_id == value.account
        assert intent.start_nonce == value.current.hello.start_nonce
        assert intent.issued_mono_ns == value.clock.monotonic_ns()
        assert intent.expires_mono_ns - intent.issued_mono_ns == 300 * NS_PER_S
        assert stat.S_IMODE(identity[4]) == 0o444
        assert value.path.stat().st_nlink == 1
        assert snapshot(login) == old_login
        assert value.journal.replay() == before
        assert value.runtime._reports == {}
        assert value.runtime._canaries == set()
        checks = [
            (owner, frame)
            for owner, frame in value.runtime._outbox
            if frame.verb is LinkVerb.ACCOUNT_CHECK
        ]
        assert len(checks) == 1
        owner, check = checks[0]
        assert owner is value.current
        assert type(check.body) is AccountStatusCheckV1
        assert type(check.body.operation_version) is int
        assert check.body.model_dump(mode="python") == {
            "operation_version": 1,
            "account_id": value.account,
            "session_id": value.sid,
            "operation_id": intent.operation_id,
            "context_sha256": hashlib.sha256(raw).hexdigest(),
        }
        view = value.runtime.signin_view(value.sid)
        assert view is not None
        assert view.state is SignInState.VERIFYING
        with pytest.raises(FrozenInstanceError):
            intent.expires_mono_ns += 1  # type: ignore[misc]


def test_duplicate_verifying_keeps_original_intent_without_control_frame(
    status_files: Path, tmp_path: Path
) -> None:
    with rig(tmp_path, status_files) as value:
        value.verify()
        first = value.runtime.pending_status(value.current, value.sid)
        native = snapshot(value.path)
        queued = tuple(value.runtime._outbox)
        value.clock.advance_ns(7 * NS_PER_S)
        value.verify()
        assert value.runtime.pending_status(value.current, value.sid) is first
        assert snapshot(value.path) == native
        assert tuple(value.runtime._outbox) == queued


@pytest.mark.parametrize("foreign", ["session", "account", "runner"])
def test_foreign_or_retired_session_cannot_publish_status(
    status_files: Path, tmp_path: Path, foreign: str
) -> None:
    with rig(tmp_path, status_files) as value:
        current, event = value.current, value.event(SignInState.VERIFYING)
        if foreign == "session":
            event = event.model_copy(update={"session_id": "sgn_" + "0" * 26})
        elif foreign == "account":
            event = event.model_copy(update={"account_id": "acc_" + "0" * 26})
        else:
            value.runtime.detach(current)
            value.runtime.attach(
                1131, hello().model_copy(update={"start_nonce": "f" * 32}), Channel(value.journal)
            )
        with pytest.raises(RuntimeRefusedError):
            value.runtime.signin_event(current, event)
        assert not value.path.exists()


@pytest.mark.parametrize("shape", ["url", "code", "paste", "reason", "downgrade"])
def test_verifying_shape_and_late_state_cannot_mint_or_refresh(
    status_files: Path, tmp_path: Path, shape: str
) -> None:
    with rig(tmp_path, status_files) as value:
        if shape == "downgrade":
            value.verify()
            before = snapshot(value.path)
            event = value.event(SignInState.STARTING)
        else:
            before = None
            changes: dict[str, object] = {
                "url": "https://claude.ai/oauth/authorize?synthetic=1",
                "code": "SyntheticCode",
                "paste": True,
                "reason": "CLI_ERROR",
            }
            field = {"code": "user_code", "paste": "needs_paste"}.get(shape, shape)
            event = value.event(SignInState.VERIFYING, **{field: changes[shape]})
        with pytest.raises(RuntimeRefusedError, match="STATUS_SESSION_REFUSED"):
            value.runtime.signin_event(value.current, event)
        assert (snapshot(value.path) if value.path.exists() else None) == before


def test_real_journal_signout_defeats_old_signin_lineage(
    status_files: Path, tmp_path: Path
) -> None:
    with rig(tmp_path, status_files, physical=True) as value:
        reply = value.controller.handle(action(AdminVerb.ACCOUNT_SIGNOUT, account=value.account))
        published_operation(value.controller, reply)
        with pytest.raises(RuntimeRefusedError, match="ACCOUNT_CONTEXT_UNAVAILABLE"):
            value.verify()
        assert not value.path.exists()
        assert value.runtime.available
        assert AccountBook.of(value.journal).account(P, value.account) is not None


@pytest.mark.parametrize("unsafe", ["mode", "hardlink", "symlink", "unknown"])
def test_status_file_requires_actual_protected_custody_and_canonical_bytes(
    status_files: Path, tmp_path: Path, unsafe: str
) -> None:
    with rig(tmp_path, status_files) as value:
        other = value.root / "unowned-by-publisher"
        other.write_bytes(b'{"unknown":"synthetic"}\n')
        other.chmod(0o444)
        if unsafe == "symlink":
            value.path.symlink_to(other)
        elif unsafe == "hardlink":
            os.link(other, value.path)
        else:
            value.path.write_bytes(other.read_bytes())
            value.path.chmod(0o644 if unsafe == "mode" else 0o444)
        original = value.path.lstat()
        payload = value.path.read_bytes()
        with pytest.raises(StatusContextIOError):
            value.verify()
        assert value.path.lstat().st_ino == original.st_ino
        assert value.path.read_bytes() == payload
        assert not value.runtime.available


def test_newer_genuine_status_permit_is_preserved(status_files: Path, tmp_path: Path) -> None:
    with rig(tmp_path, status_files) as value:
        value.verify()
        old = value.runtime.pending_status(value.current, value.sid)
        assert old is not None
        applied(value.controller.handle(action(AdminVerb.SIGNIN_CANCEL, session=value.sid)))
        reply = applied(
            value.controller.handle(action(AdminVerb.SIGNIN_START, account=value.account))
        )
        assert reply.session_id is not None
        assert reply.session_id != value.sid
        value.sid = reply.session_id
        value.verify()
        newer = snapshot(value.path)
        with pytest.raises(StatusContextIOError):
            value.publisher.retire_status(P, old.session_id, old.operation_id, old.context_sha256)
        assert snapshot(value.path) == newer


@pytest.mark.parametrize("end", ["cancel", "detach", "switch", "signout"])
def test_actual_lifecycle_retires_only_its_pending_status_intent(
    status_files: Path, tmp_path: Path, end: str
) -> None:
    with rig(tmp_path, status_files, physical=end == "signout") as value:
        value.verify()
        if end == "cancel":
            applied(value.controller.handle(action(AdminVerb.SIGNIN_CANCEL, session=value.sid)))
        elif end == "detach":
            value.runtime.detach(value.current)
        elif end == "switch":
            value.runtime.account_switched(P)
        else:
            reply = value.controller.handle(
                action(AdminVerb.ACCOUNT_SIGNOUT, account=value.account)
            )
            published_operation(value.controller, reply)
        assert not value.path.exists()
        assert value.sid not in value.runtime._status_pending
        assert value.runtime.available


def test_expiry_retires_without_reissuing_same_session(status_files: Path, tmp_path: Path) -> None:
    with rig(tmp_path, status_files) as value:
        value.verify()
        original = value.runtime.pending_status(value.current, value.sid)
        value.clock.advance_ns(301 * NS_PER_S)
        with pytest.raises(RuntimeRefusedError, match="STATUS_CONTEXT_EXPIRED"):
            value.runtime.pending_status(value.current, value.sid)
        assert not value.path.exists()
        value.verify()
        assert not value.path.exists()
        assert value.runtime._signins[value.sid].status_intent is original


def test_status_retirement_io_debt_keeps_binding_and_still_retires_login(
    status_files: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with rig(tmp_path, status_files) as value:
        value.verify()
        original = snapshot(value.path)
        intent = value.runtime.pending_status(value.current, value.sid)

        def fail_remove(_directories: object, _candidate: object) -> None:
            raise OSError("synthetic owned unlink failure")

        with monkeypatch.context() as patch:
            patch.setattr(context, "_remove_status", fail_remove)
            value.runtime.signin_cancel(P, value.sid)
        assert snapshot(value.path) == original
        assert value.runtime._status_pending[value.sid][1] is intent
        assert not (value.root / "login" / f"{P.value}.json").exists()
        assert not value.runtime.available
        with pytest.raises(RuntimeRefusedError, match="STATUS_CONTEXT_RETIREMENT_UNCONFIRMED"):
            value.runtime.check_context_retirement()


def test_login_retirement_failure_does_not_skip_status_retirement(
    status_files: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with rig(tmp_path, status_files) as value:
        value.verify()

        def fail_login(_provider: ProviderId, _session_id: str) -> None:
            raise OSError("synthetic independent LOGIN retirement failure")

        with monkeypatch.context() as patch:
            patch.setattr(value.publisher, "retire_login", fail_login)
            value.runtime.signin_cancel(P, value.sid)
        assert not value.path.exists()
        assert value.sid not in value.runtime._status_pending
        assert (value.root / "login" / f"{P.value}.json").exists()
        assert not value.runtime.available
        assert value.runtime._login_context_failed


def test_actual_post_publish_io_failure_retains_uncertain_permit(
    status_files: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with rig(tmp_path, status_files) as value:
        native = context._rename_new

        def fail_after_effect(directory: int, source: str, target: str) -> None:
            native(directory, source, target)
            raise OSError("synthetic failure after actual atomic publication")

        with monkeypatch.context() as patch:
            patch.setattr(context, "_rename_new", fail_after_effect)
            with pytest.raises(StatusContextIOError):
                value.verify()
        assert value.path.exists()
        assert value.path.stat().st_nlink == 1
        assert value.runtime._status_pending == {}
        assert not value.runtime.available


@pytest.mark.parametrize("bound", [False, True])
def test_missing_consumer_and_direct_done_ok_never_claim_completion(
    status_files: Path, tmp_path: Path, bound: bool
) -> None:
    with rig(tmp_path, status_files, bound=bound) as value:
        value.verify()
        assert (value.runtime.pending_status(value.current, value.sid) is not None) is bound
        assert value.path.exists() is bound
        with pytest.raises(RuntimeRefusedError, match="STATUS_COMPLETION_UNAVAILABLE"):
            value.runtime.signin_event(value.current, value.event(SignInState.DONE_OK))
        view = value.runtime.signin_view(value.sid)
        assert view is not None
        assert view.state is SignInState.VERIFYING
        assert value.runtime._reports == {}
        assert value.runtime._canaries == set()
        checks = [
            (owner, frame)
            for owner, frame in value.runtime._outbox
            if frame.verb is LinkVerb.ACCOUNT_CHECK
        ]
        assert len(checks) == int(bound)
        if bound:
            intent = value.runtime.pending_status(value.current, value.sid)
            assert intent is not None
            owner, check = checks[0]
            assert owner is value.current
            assert type(check.body) is AccountStatusCheckV1
            assert type(check.body.operation_version) is int
            assert check.body.model_dump(mode="python") == {
                "operation_version": 1,
                "account_id": value.account,
                "session_id": value.sid,
                "operation_id": intent.operation_id,
                "context_sha256": hashlib.sha256(value.path.read_bytes()).hexdigest(),
            }


def test_status_owner_requires_same_actual_journal_and_clock(
    status_files: Path, tmp_path: Path
) -> None:
    with owners(tmp_path) as (_base, clock, journal, runtime, _files, _controller):
        other = context.AccountContextPublisher(journal, ManualClock(1), IdentityData())
        with pytest.raises(RuntimeRefusedError, match="CORE_STATUS_CONTEXT_OWNER_REQUIRED"):
            runtime.bind_status_contexts(other)
        path = tmp_path / "other-journal"
        path.mkdir(mode=0o700)
        with BrainJournal.open(path, clock, state_digest=provider_state_digest) as foreign:
            other = context.AccountContextPublisher(foreign, clock, IdentityData())
            with pytest.raises(RuntimeRefusedError, match="CORE_STATUS_CONTEXT_OWNER_REQUIRED"):
                runtime.bind_status_contexts(other)
        actual = context.AccountContextPublisher(journal, clock, IdentityData())
        runtime.bind_status_contexts(actual)
        assert runtime._status_contexts is actual
        assert list((status_files / "status").iterdir()) == []


def test_distinct_journal_owner_recovers_old_status_without_login_or_current_boot(
    status_files: Path, tmp_path: Path
) -> None:
    # Closing only the actual Journal below is explicit restart DATA, not a
    # SIGKILL/factory/old CLI-cleanup proof. A distinct exclusive owner then opens.
    with rig(tmp_path, status_files, retire=False) as value:
        value.verify()
        current = value.runtime.pending_status(value.current, value.sid)
        assert current is not None
        journal_path = tmp_path / "journal"
        original = snapshot(value.path)
        value.publisher.retire_login(P, value.sid)
    clock = ManualClock(value.clock.now_utc_ns() + 86400 * NS_PER_S)

    class UnavailableIdentity:
        def measure(self) -> context.ContextIdentity:
            raise AssertionError("historical retirement must not need a current kernel measurement")

    with BrainJournal.open(journal_path, clock, state_digest=provider_state_digest) as journal:
        assert journal is not value.journal
        assert snapshot(value.path) == original
        publisher = context.AccountContextPublisher(journal, clock, UnavailableIdentity())
        publisher.recover_statuses()
        assert not value.path.exists()
        assert publisher._sequence == 0
        assert value.runtime._status_pending[value.sid][1] is current


@pytest.mark.parametrize(
    "corrupt",
    ["session", "operation", "lineage", "mode", "bool", "extra", "whitespace", "duplicate"],
)
def test_recovery_preserves_wrong_lineage_or_unsafe_status_permit(
    status_files: Path, tmp_path: Path, corrupt: str
) -> None:
    with rig(tmp_path, status_files, retire=False) as value:
        value.verify()
        document = json.loads(value.path.read_bytes())
        if corrupt == "session":
            document["core_signin_session_id"] = "sgn_" + "0" * 26
        elif corrupt == "operation":
            document["operation_id"] = "f" * 64
        elif corrupt == "lineage":
            document["signin_admin_record_hash"] = "f" * 64
        elif corrupt == "bool":
            document["issued_mono_ns"] = True
        elif corrupt == "extra":
            document["ready"] = True
        if corrupt in {"session", "lineage"}:
            # Keep the closed DATA hash valid so the genuine Journal lineage,
            # not an earlier digest mismatch, is the causal refusing guard.
            preimage = {
                "format": "brain.post-signin-status-id.v1",
                **{
                    name: document[name]
                    for name in (
                        "provider_id",
                        "account_id",
                        "core_signin_session_id",
                        "signin_admin_record_hash",
                        "start_nonce",
                    )
                },
            }
            document["operation_id"] = hashlib.sha256(
                json.dumps(preimage, sort_keys=True, separators=(",", ":")).encode("ascii")
            ).hexdigest()
        if corrupt != "mode":
            value.path.chmod(0o600)
            raw = json.dumps(document, sort_keys=True, separators=(",", ":")).encode("ascii")
            if corrupt == "whitespace":
                raw = json.dumps(document, sort_keys=True, indent=1).encode("ascii")
            elif corrupt == "duplicate":
                raw = raw.replace(b'"purpose":', b'"purpose":"POST_SIGNIN_STATUS","purpose":')
            value.path.write_bytes(raw + b"\n")
            value.path.chmod(0o444)
        else:
            value.path.chmod(0o644)
        original = snapshot(value.path)
    with BrainJournal.open(
        tmp_path / "journal", value.clock, state_digest=provider_state_digest
    ) as journal:
        publisher = context.AccountContextPublisher(journal, value.clock, IdentityData())
        with pytest.raises(StatusContextIOError):
            publisher.recover_statuses()
        assert snapshot(value.path) == original


def test_legacy_report_cannot_restore_prior_facts_while_status_is_pending(
    status_files: Path, tmp_path: Path
) -> None:
    with rig(tmp_path, status_files) as value:
        value.verify()
        report = ProviderStatusReport(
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
        with pytest.raises(RuntimeRefusedError, match="STATUS_OPERATION_REQUIRED"):
            value.runtime.status(value.current, report)
        assert value.runtime._reports == {}
        assert value.runtime._canaries == set()


@pytest.mark.parametrize("stage", ["before-publication", "after-publication"])
def test_transient_installation_hold_preserves_owner_and_exact_compensation(
    status_files: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, stage: str
) -> None:
    with rig(tmp_path, status_files, admission=True) as value:
        installed = value.admission
        assert installed is not None
        if stage == "before-publication":
            installed.held = True
        else:
            publish = context.AccountContextPublisher._publish

            def hold_after_publish(
                publisher: context.AccountContextPublisher,
                category: str,
                name: str,
                document: dict[str, object],
            ) -> context.PublishedContext:
                result = publish(publisher, category, name, document)
                if category == "status":
                    installed.held = True
                return result

            monkeypatch.setattr(context.AccountContextPublisher, "_publish", hold_after_publish)
        with pytest.raises(InstallationHeldError):
            value.verify()
        assert value.runtime.available
        assert value.runtime._status_pending == {}
        assert not value.path.exists()
        assert (value.root / "login" / f"{P.value}.json").exists()
        view = value.runtime._signins[value.sid]
        assert (view.status_intent is not None) is (stage == "after-publication")


def test_recovery_checks_all_fixed_candidates_before_first_unlink(
    status_files: Path, tmp_path: Path
) -> None:
    with rig(tmp_path, status_files, retire=False) as value:
        value.verify()
        original = snapshot(value.path)
        document = json.loads(original[0])
        document["provider_id"] = ProviderId.CODEX_CLI.value
        document["runner_uid"] = 1133
        preimage = {
            "format": "brain.post-signin-status-id.v1",
            **{
                name: document[name]
                for name in (
                    "provider_id",
                    "account_id",
                    "core_signin_session_id",
                    "signin_admin_record_hash",
                    "start_nonce",
                )
            },
        }
        document["operation_id"] = hashlib.sha256(
            json.dumps(preimage, sort_keys=True, separators=(",", ":")).encode("ascii")
        ).hexdigest()
        unknown = value.root / "status" / "codex_cli.json"
        unknown.write_bytes(
            json.dumps(document, sort_keys=True, separators=(",", ":")).encode("ascii") + b"\n"
        )
        unknown.chmod(0o444)
        unknown_before = snapshot(unknown)
    with BrainJournal.open(
        tmp_path / "journal", value.clock, state_digest=provider_state_digest
    ) as journal:
        publisher = context.AccountContextPublisher(journal, value.clock, IdentityData())
        with pytest.raises(StatusContextIOError):
            publisher.recover_statuses()
        assert snapshot(value.path) == original
        assert snapshot(unknown) == unknown_before


def test_already_false_disable_preserves_current_manual_preparation(
    status_files: Path, tmp_path: Path
) -> None:
    with rig(tmp_path, status_files) as value:
        assert P not in value.runtime.settings.enabled
        value.verify()
        pending = value.runtime.pending_status(value.current, value.sid)
        assert pending is not None
        original = snapshot(value.path)
        journal_before = value.journal.replay()
        settings_file = value.controller._files
        generation_before = settings_file.generation
        settings_before = settings_file.current_digest
        reply = value.controller.handle(
            request(
                settings_file,
                verb=AdminVerb.PROVIDER_DISABLE,
                provider=P,
                changes=(),
            )
        )
        assert type(reply) is aw.AdminStateV2
        assert reply.state == "CURRENT"
        assert value.journal.replay() == journal_before
        assert settings_file.generation == generation_before
        assert settings_file.current_digest == settings_before
        assert value.runtime.pending_status(value.current, value.sid) is pending
        assert value.runtime._status_pending[value.sid][1] is pending
        assert snapshot(value.path) == original
        assert value.runtime.available


def test_real_enabled_to_disabled_transition_retires_pending_status(
    status_files: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Existing validated enabled-base DATA pattern. Enabled is configuration,
    # never an account-ready/canary/model or authenticated portal assertion.
    key = PROVIDER_ENABLED_KEYS[list(ProviderId).index(P)]
    base = build_settings(valid_bootstrap(), (row(key, "true", actor=HUMAN),))
    with owners(tmp_path, base) as (_base, clock, journal, runtime, files, _controller):
        publisher = context.AccountContextPublisher(journal, clock, IdentityData())
        runtime.bind_login_contexts(publisher)
        runtime.bind_status_contexts(publisher)
        controller = BrainAdmin(base, runtime, files, contexts=publisher)
        current = connect(runtime, Channel(journal))
        account = add(controller)
        started = applied(controller.handle(action(AdminVerb.SIGNIN_START, account=account)))
        assert started.session_id is not None
        value = Rig(
            status_files,
            clock,
            journal,
            runtime,
            publisher,
            controller,
            current,
            account,
            started.session_id,
            None,
        )
        try:
            assert P in runtime.settings.enabled
            value.verify()
            assert runtime.pending_status(current, value.sid) is not None
            before = journal.replay()
            original_remove = context._remove_status
            removals: list[int] = []

            def journal_before_unlink(
                directories: context._Directories, candidate: context._RecoveryLogin
            ) -> None:
                actual = journal.replay()[len(before) :]
                assert any(
                    type(entry.record) is BrainAdminRecord
                    and entry.record.verb is AdminVerb.PROVIDER_DISABLE
                    and entry.record.provider_id is P
                    for entry in actual
                )
                removals.append(candidate.identity[1])
                original_remove(directories, candidate)

            with monkeypatch.context() as patch:
                patch.setattr(context, "_remove_status", journal_before_unlink)
                reply = controller.handle(
                    request(files, verb=AdminVerb.PROVIDER_DISABLE, provider=P, changes=())
                )
            assert type(reply) is aw.AdminStateV2
            assert reply.state == "APPLIED"
            assert P not in runtime.settings.enabled
            assert len(removals) == 1
            # Preserve the legitimate retirement assertions from the original
            # failed no-op case, now on the actual state transition.
            assert not value.path.exists()
            assert value.sid not in value.runtime._status_pending
            assert value.runtime.available
        finally:
            asyncio.run(runtime.close())


def test_same_validated_configuration_preserves_disabled_manual_preparation(
    status_files: Path, tmp_path: Path
) -> None:
    with rig(tmp_path, status_files) as value:
        assert P not in value.runtime.settings.enabled
        value.verify()
        pending = value.runtime.pending_status(value.current, value.sid)
        assert pending is not None
        original = snapshot(value.path)
        before = value.journal.replay()
        files = value.controller._files
        generation = files.generation
        policy, models = files.preview(files.values)
        assert policy == value.runtime.settings
        value.runtime.configure(policy, models)
        assert value.runtime.pending_status(value.current, value.sid) is pending
        assert value.runtime._status_pending[value.sid][1] is pending
        assert snapshot(value.path) == original
        assert value.journal.replay() == before
        assert files.generation == generation
        assert value.runtime.available


def test_missing_image_provisioned_status_directory_is_held_without_mkdir(
    status_files: Path, tmp_path: Path
) -> None:
    child = status_files / "status"
    child.rmdir()
    with rig(tmp_path, status_files) as value:
        with pytest.raises(RuntimeRefusedError, match="ACCOUNT_CONTEXT_UNAVAILABLE"):
            value.verify()
        assert not child.exists()
        assert value.runtime.available


@pytest.mark.parametrize("change", ["replacement", "domain"])
def test_pending_intent_rechecks_real_file_and_current_domain_without_adoption(
    status_files: Path, tmp_path: Path, change: str
) -> None:
    with rig(tmp_path, status_files) as value:
        value.verify()
        original = snapshot(value.path)
        if change == "replacement":
            temporary = value.root / "other-status"
            temporary.write_bytes(original[0] + b" ")
            temporary.chmod(0o444)
            temporary.replace(value.path)
        else:
            identity = value.publisher._identity
            assert type(identity) is IdentityData
            identity.value = context.ContextIdentity(
                "01234567-0123-4567-89ab-0123456789ab", "time:[333]"
            )
        changed = snapshot(value.path)
        with pytest.raises(RuntimeRefusedError, match="ACCOUNT_CONTEXT_UNAVAILABLE"):
            value.runtime.pending_status(value.current, value.sid)
        assert snapshot(value.path) == changed
        assert value.runtime._reports == {}
        assert value.runtime._canaries == set()


def test_signout_retains_human_intent_before_actual_pending_status_retirement(
    status_files: Path, tmp_path: Path
) -> None:
    """Real journal/files and original publication DATA, without terminal CLI proof."""
    with rig(tmp_path, status_files, physical=True) as value:
        value.verify()
        assert value.runtime.pending_status(value.current, value.sid) is not None
        reply = value.controller.handle(action(AdminVerb.ACCOUNT_SIGNOUT, account=value.account))
        native = published_operation(value.controller, reply)
        owner = value.controller._account_operations
        assert type(owner) is operation_source.AccountOperationOwner
        pending = owner._pending[native.operation_id]
        entries = value.journal.replay()
        publication = next(
            entry for entry in entries if entry.record_hash == native.publication_record_hash
        )
        human_index, intent_index = entries.index(pending.admin), entries.index(pending.intent)
        publication_index = entries.index(publication)
        assert intent_index == human_index + 1
        state_entries = [
            entry
            for entry in entries[intent_index + 1 : publication_index]
            if type(entry.record) is ProviderStateRecord
            and entry.record.provider_id is P
            and entry.record.account_id == value.account
            and entry.record.state is ProviderBookState.SIGN_IN_NEEDED
        ]
        assert len(state_entries) == 1
        assert not pending.revoked
        assert pending.completion is None
        assert pending.session is value.current
        assert owner.current(native, "a" * 32).stage == "PUBLISHED"
        sent = [
            (session, frame)
            for session, frame in value.runtime._outbox
            if frame.verb is LinkVerb.SIGNOUT
        ]
        assert len(sent) == 1
        assert sent[0][0] is value.current
        assert sent[0][1].body is native
        assert not value.path.exists()
        assert not (value.root / "login" / f"{P.value}.json").exists()
        assert value.sid not in value.runtime._status_pending
        assert value.runtime._signins[value.sid].state is SignInState.CANCELLED
        assert value.runtime.available


def test_signout_status_unlink_failure_retains_unknown_without_run(
    status_files: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Actual cleanup uncertainty remains durable DATA, never operation completion."""
    with rig(tmp_path, status_files, physical=True) as value:
        value.verify()
        original = snapshot(value.path)
        status_intent = value.runtime.pending_status(value.current, value.sid)
        assert status_intent is not None
        before = value.journal.replay()

        def fail_remove(_directories: object, _candidate: object) -> None:
            raise OSError("synthetic owned status unlink failure")

        with monkeypatch.context() as patch:
            patch.setattr(context, "_remove_status", fail_remove)
            reply = value.controller.handle(
                action(AdminVerb.ACCOUNT_SIGNOUT, account=value.account)
            )
        assert type(reply) is aw.AdminRefusedV2
        assert reply.code == "RUNNER_UNAVAILABLE"
        appended = value.journal.replay()[len(before) :]
        human = appended[0]
        assert type(human.record) is BrainAdminRecord
        assert human.record.actor == "HUMAN"
        assert human.record.verb is AdminVerb.ACCOUNT_SIGNOUT
        records = [entry for entry in appended if type(entry.record) is AccountOperationRecordV1]
        assert len(records) == 2
        intent, unknown = records
        assert type(intent.record) is AccountOperationRecordV1
        assert type(unknown.record) is AccountOperationRecordV1
        assert [intent.record.stage, unknown.record.stage] == ["INTENT", "UNKNOWN"]
        assert (
            intent.record.admin_record_hash == unknown.record.admin_record_hash == human.record_hash
        )
        assert unknown.record.previous_operation_record_hash == intent.record_hash
        assert intent.record.request is unknown.record.request is None
        assert intent.record.result is unknown.record.result is None
        owner = value.controller._account_operations
        assert type(owner) is operation_source.AccountOperationOwner
        assert owner._pending == {}
        assert owner.contexts.read_operation_current(P, value.account) is None
        assert not any(frame.verb is LinkVerb.SIGNOUT for _session, frame in value.runtime._outbox)
        assert snapshot(value.path) == original
        assert value.runtime._status_pending[value.sid][1] is status_intent
        assert not (value.root / "login" / f"{P.value}.json").exists()
        assert not value.runtime.available
        with pytest.raises(RuntimeRefusedError, match="STATUS_CONTEXT_RETIREMENT_UNCONFIRMED"):
            value.runtime.check_context_retirement()


def test_diagnostic_actual_signout_pending_refusal_origin(
    status_files: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Observe the unchanged original public case; no producer/guard/receipt substitution."""
    code_map = {
        BrainAdmin.handle.__code__: "admin.handle",
        BrainAdmin._action.__code__: "admin.action",
        admin_source.SettingsFile.check.__code__: "settings.check",
        operation_source.AccountOperationOwner.preflight.__code__: "operation.preflight",
        operation_source.AccountOperationOwner.prepare.__code__: "operation.prepare",
        operation_source.AccountOperationOwner.publish.__code__: "operation.publish",
        operation_source._need.__code__: "operation.need",
        BrainRuntime.revoke_account_controls.__code__: "runtime.revoke",
        BrainRuntime._finish_signin.__code__: "runtime.finish_signin",
        BrainRuntime._set_state.__code__: "runtime.set_state",
        BrainRuntime.check_context_retirement.__code__: "runtime.context_retirement",
        brain_owner_source._InstallationOwner.check.__code__: "installation.check",
        context.AccountContextPublisher.read_operation_current.__code__: "context.current",
    }
    exception_classes = {
        RuntimeRefusedError: "RuntimeRefusedError",
        admin_source.SettingsRefusedError: "SettingsRefusedError",
        JournalBrokenError: "JournalBrokenError",
        FileNotFoundError: "FileNotFoundError",
        PermissionError: "PermissionError",
        OSError: "OSError",
        ValueError: "ValueError",
        TypeError: "TypeError",
    }
    events: list[dict[str, object]] = []
    overflow = False
    previous = sys.gettrace()
    if previous is not None:
        raise RuntimeError("DIAGNOSTIC_TRACE_ALREADY_ACTIVE")

    def observe(frame: FrameType, event: str, interpreter_event: object) -> TraceFunction | None:
        nonlocal overflow
        label = code_map.get(frame.f_code)
        if label is None:
            return None
        frame.f_trace_lines = False
        frame.f_trace_opcodes = False
        if label == "operation.need" and event != "exception":
            # Retain this frame's exception callback without logging hot successes.
            return observe
        if event in {"call", "return", "exception"}:
            if len(events) >= 512:
                overflow = True
            else:
                row: dict[str, object] = {"phase": label, "event": event, "line": frame.f_lineno}
                if event == "exception":
                    # Only the interpreter's exception CLASS is observed. Never
                    # inspect its instance/arguments/message or any frame locals.
                    row["exception_class"] = (
                        exception_classes.get(interpreter_event[0], "OTHER")
                        if type(interpreter_event) is tuple and len(interpreter_event) == 3
                        else "UNKNOWN"
                    )
                events.append(row)
        return observe

    try:
        sys.settrace(observe)
        test_actual_lifecycle_retires_only_its_pending_status_intent(
            status_files, tmp_path, "signout"
        )
    finally:
        sys.settrace(previous)
        with capsys.disabled():
            print(  # noqa: T201 -- Fixed source labels/error classes only; preserve the original failure.
                "ACCOUNT-SIGNOUT-PHASE-OBSERVATION "
                + json.dumps(
                    {
                        "format": "brain.account-signout.phase-observer.v1",
                        "diagnostic_only": True,
                        "phase_accepted": False,
                        "overflow_unknown": overflow,
                        "fixed_code_map": {
                            label: {
                                "first_line": code.co_firstlineno,
                                "bytecode_sha256": hashlib.sha256(code.co_code).hexdigest(),
                            }
                            for code, label in code_map.items()
                        },
                        "events": events,
                    },
                    sort_keys=True,
                    separators=(",", ":"),
                ),
                flush=True,
            )
