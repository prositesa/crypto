"""Pure protected-policy DATA and real wrong-UID socket refusal; no native role grant.

The synthetic projection decoder is not the fixed native policy publisher/reader.
Native1001/1120 positive composition and actual mounts remain separate acceptance.
"""

from __future__ import annotations

import asyncio
import hashlib
import os
import socket
from typing import TYPE_CHECKING, NoReturn

if TYPE_CHECKING:
    from pathlib import Path
from typing import cast

import pytest

from tests.unit.brain.test_account_operation_wire import completed_data, request_data, result_data
from tests.unit.brain.test_admin import action, owners
from tests.unit.brain.test_journal import admin
from tests.unit.brain.test_runtime import Channel, connect
from tests.unit.service.test_brain_account_context import files as files  # noqa: PLC0414
from tests.unit.service.test_brain_installation import _projection
from trader.agent.brain.accounts import AccountBook
from trader.agent.brain.journal import BrainJournal
from trader.agent.brain.providers_state import provider_state_digest
from trader.agent.brain.runtime import BrainRuntime, RuntimeRefusedError
from trader.config.secret_scan import brain_output_has_secret
from trader.sys.service import brain_account_context as native_files
from trader.sys.service import brain_account_operation as operations
from trader.sys.service import brain_status_rpc as account_rpc
from trader.sys.service.brain import _CoreContextIdentityReader
from trader.sys.service.brain_account_context import AccountContextPublisher
from trader.sys.service.brain_account_operation import AccountOperationOwner
from trader.sys.service.brain_installation import (
    AccountOperationPolicySnapshot,
    InstallationSnapshot,
    InstallationUnavailableError,
    decode_account_operation_policy,
    decode_specs,
)
from trader.sys.service.brain_status_current import CoreStatusCurrentProducer
from trader.sys.service.server import BrainServer
from trader_domain.brain_catalog import ProviderId
from trader_domain.brain_records import (
    GENESIS_HASH,
    AccountOperationRecordV1,
    AdminVerb,
    BrainAdminRecord,
    JournalEntry,
    JournalRecord,
    RecordKind,
    read_entry,
)
from trader_domain.brain_wire import (
    FRAME_HEADER_BYTES,
    AccountOperationHistoryV1,
    AccountOperationLookupCompleteV1,
    AccountOperationLookupReportV1,
    AccountOperationReportV1,
    AccountOperationRequestV1,
    AccountOperationResultV1,
    LinkFrame,
    LinkVerb,
)
from trader_domain.canonical_json import canonical_bytes, canonical_sha256
from trader_domain.clock import ManualClock


def policy_data() -> tuple[dict[str, object], InstallationSnapshot]:
    projection = _projection()
    raw = canonical_bytes(projection) + b"\n"
    snapshot = InstallationSnapshot(
        raw,
        decode_specs(
            raw,
            now_mono_ns=1000000000,
            boot_id=cast("str", projection["boot_id"]),
            time_namespace=cast("str", projection["time_namespace"]),
            max_age_ms=300000,
        ),
    )
    observation = cast("list[dict[str, object]]", projection["observations"])[0]
    row = {
        key: observation[key]
        for key in (
            "provider_id",
            "runner_uid",
            "cli_uid",
            "cli_version",
            "tree_pin_sha256",
            "tree_sha256",
        )
    }
    row.update(
        purposes=["LOGOUT", "REMOVE"],
        account_operation_timeout_ms=30000,
        logout_registration_sha256="1" * 64,
        verifier_registration_sha256="2" * 64,
    )
    policy = {
        "format": "brain.account-operation.policy-body.v1",
        "release": projection["release"],
        "providers": [row],
    }
    return {
        "format": "brain.account-operation.policy.v1",
        "boot_id": projection["boot_id"],
        "time_namespace": projection["time_namespace"],
        "published_mono_ns": 1000000000,
        "installation_projection_sha256": hashlib.sha256(raw).hexdigest(),
        "policy": policy,
        "policy_sha256": canonical_sha256(policy),
    }, snapshot


def test_policy_digest_is_semantic_not_observation_timestamp_authority() -> None:
    value, snapshot = policy_data()
    digest = decode_account_operation_policy(canonical_bytes(value) + b"\n", snapshot)
    value["published_mono_ns"] = 1000000001
    assert decode_account_operation_policy(canonical_bytes(value) + b"\n", snapshot) == digest
    assert value["policy_sha256"] == digest


@pytest.mark.parametrize("timeout", [True, 0, 300001, "30000"])
def test_approved_policy_data_refuses_invalid_budget_even_with_rehashed_body(
    timeout: object,
) -> None:
    value, snapshot = policy_data()
    policy = cast("dict[str, object]", value["policy"])
    row = cast("list[dict[str, object]]", policy["providers"])[0]
    row["account_operation_timeout_ms"] = timeout
    value["policy_sha256"] = canonical_sha256(policy)
    with pytest.raises(InstallationUnavailableError):
        decode_account_operation_policy(canonical_bytes(value) + b"\n", snapshot)


@pytest.mark.parametrize(
    "key", ["cli_version", "tree_sha256", "runner_uid", "verifier_registration_sha256"]
)
def test_rehashed_desired_policy_cannot_replace_observed_identity_or_missing_registration(
    key: str,
) -> None:
    value, snapshot = policy_data()
    policy = cast("dict[str, object]", value["policy"])
    row = cast("list[dict[str, object]]", policy["providers"])[0]
    row[key] = None if key == "verifier_registration_sha256" else "unobserved"
    value["policy_sha256"] = canonical_sha256(policy)
    with pytest.raises((InstallationUnavailableError, ValueError)):
        decode_account_operation_policy(canonical_bytes(value) + b"\n", snapshot)


def test_decoded_result_cannot_complete_through_wrong_native_peer(tmp_path: Path) -> None:
    assert os.geteuid() != 1120  # official runner's tester role; no patched credentials
    with owners(tmp_path) as (_base, clock, journal, runtime, _files, _admin):
        contexts = AccountContextPublisher(journal, clock, _CoreContextIdentityReader())
        owner = AccountOperationOwner(runtime, contexts)
        result = AccountOperationResultV1.model_validate(result_data())
        before = journal.replay()
        left, right = socket.socketpair()
        try:
            with pytest.raises(RuntimeRefusedError, match="ACCOUNT_CONTEXT_UNAVAILABLE"):
                owner.complete(left, result, "a" * 32)
        finally:
            left.close()
            right.close()
        assert journal.replay() == before


@pytest.mark.parametrize("damage", ["foreign-entry", "foreign-device", "old-tip"])
def test_actual_journal_rejects_unowned_human_lineage_before_any_intent_or_context(
    damage: str, tmp_path: Path
) -> None:
    with owners(tmp_path) as (_base, clock, journal, runtime, _files, _admin):
        contexts = AccountContextPublisher(journal, clock, _CoreContextIdentityReader())
        owner = AccountOperationOwner(runtime, contexts)
        owner.recover()
        native = action(AdminVerb.ACCOUNT_SIGNOUT, account="acc_01JABCDEFGHJKMNPQRSTVWXYZ0")
        human = BrainAdminRecord.model_validate(
            {
                **admin(clock).body(),
                "verb": AdminVerb.ACCOUNT_SIGNOUT,
                "device_id": native.device_id,
            },
            strict=True,
        )
        if damage == "foreign-entry":
            ancestor = JournalEntry.seal(GENESIS_HASH, human)
        else:
            ancestor = journal.append(human)
            if damage == "foreign-device":
                native = native.model_copy(update={"device_id": "different-human-device"})
            else:
                journal.append(human)
        before = tuple(entry.line() for entry in journal.replay())
        with pytest.raises(RuntimeRefusedError, match="ACCOUNT_CONTEXT_UNAVAILABLE"):
            owner.prepare(native, ancestor)
        assert tuple(entry.line() for entry in journal.replay()) == before
        assert owner._pending == {}


def test_actual_server_runner_report_data_cannot_create_completion_or_disconnect_owner(
    tmp_path: Path,
) -> None:
    # Existing synthetic runner channel is DATA, not a kernel peer positive witness.
    with owners(tmp_path) as (_base, clock, journal, runtime, _files, _admin):
        session = connect(runtime, Channel(journal))
        contexts = AccountContextPublisher(journal, clock, _CoreContextIdentityReader())
        owner = AccountOperationOwner(runtime, contexts)
        owner.recover()
        runtime.bind_account_operation_retirement(owner)
        server = BrainServer(runtime, path=tmp_path / "brain.sock", socket_gid=os.getegid())
        data = completed_data()
        data["start_nonce"] = session.hello.start_nonce
        report = AccountOperationReportV1(
            account_operation_version=1,
            action="RESULT",
            result=AccountOperationResultV1.model_validate(data),
        )
        before = tuple(entry.line() for entry in journal.replay())
        server._application(session, report)
        assert tuple(entry.line() for entry in journal.replay()) == before
        assert runtime.runner_session(session.provider_id) is session
        assert owner._pending == {}


@pytest.mark.parametrize("stop", ["detach", "close"])
def test_retirement_failure_is_visible_after_original_runtime_cleanup(
    stop: str, tmp_path: Path
) -> None:
    # Fault injection into a retirement-only port: no completion/approval/native identity is faked.
    class FailedRetirement:
        def retire_provider(self, _provider: object) -> None:
            raise OSError("synthetic retirement failure")

        def observe_runner_report(self, _session: object, _report: object) -> None:
            raise AssertionError("unexpected report")

    with owners(tmp_path) as (_base, _clock, journal, runtime, _files, _admin):
        session = connect(runtime, Channel(journal))
        runtime.bind_account_operation_retirement(FailedRetirement())
        if stop == "detach":
            with pytest.raises(
                RuntimeRefusedError, match="ACCOUNT_OPERATION_RETIREMENT_UNCONFIRMED"
            ):
                runtime.detach(session)
        else:
            with pytest.raises(
                ExceptionGroup, match="ACCOUNT_OPERATION_RETIREMENT_UNCONFIRMED"
            ) as failure:
                asyncio.run(runtime.close())
            assert len(failure.value.exceptions) == 1
            assert isinstance(failure.value.exceptions[0], OSError)
        assert runtime._sessions == {}
        assert not runtime.available


def test_optional_empty_policy_preserves_observed_installation_data() -> None:
    value, snapshot = policy_data()
    policy = cast("dict[str, object]", value["policy"])
    policy["providers"] = []
    value["policy_sha256"] = canonical_sha256(policy)
    original = snapshot.data
    assert (
        decode_account_operation_policy(canonical_bytes(value) + b"\n", snapshot)
        == value["policy_sha256"]
    )
    assert snapshot.data == original
    assert snapshot.specs


def test_optional_owner_construction_is_lazy_and_unexpected_policy_errors_are_not_hidden(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def forbidden(*_args: object, **_kwargs: object) -> NoReturn:
        raise AssertionError("unexpected policy producer read")

    monkeypatch.setattr(operations, "account_operation_policy_snapshot", forbidden)
    with owners(tmp_path) as (_base, clock, journal, runtime, _files, _admin):
        contexts = AccountContextPublisher(journal, clock, _CoreContextIdentityReader())
        owner = AccountOperationOwner(runtime, contexts)
        owner.recover()
        assert owner._recovered
        assert owner._pending == {}
        with pytest.raises(AssertionError, match="unexpected policy producer read"):
            owner.budgets.current(ProviderId.CLAUDE_CLI, "LOGOUT")


def test_same_clock_publication_refuses_rollback_from_original_admission(tmp_path: Path) -> None:
    with owners(tmp_path) as (_base, clock, journal, _runtime, _files, _admin):
        contexts = AccountContextPublisher(journal, clock, _CoreContextIdentityReader())
        clock.advance_ns(100)
        admitted = clock.monotonic_ns()
        value: dict[str, object] = {"expires_mono_ns": admitted + 30000000000}
        assert contexts._publication_clock(value, admitted) == admitted
        # Same ManualClock object; inject a backing-clock fault, never another clock/SQL result.
        clock._monotonic_ns = admitted - 1
        try:
            with pytest.raises(RuntimeRefusedError, match="ACCOUNT_CONTEXT_UNAVAILABLE"):
                contexts._publication_clock(value, admitted)
        finally:
            clock._monotonic_ns = admitted
        assert contexts.clock is clock
        assert contexts._publication_clock(value, admitted) == admitted


@pytest.mark.parametrize("changed", ["context-clock", "runtime-clock"])
def test_equal_reading_foreign_clock_cannot_replace_captured_operation_domain(
    changed: str, tmp_path: Path
) -> None:
    with owners(tmp_path) as (_base, clock, journal, runtime, _files, _admin):
        contexts = AccountContextPublisher(journal, clock, _CoreContextIdentityReader())
        owner = AccountOperationOwner(runtime, contexts)
        foreign = ManualClock(clock.now_utc_ns(), clock.monotonic_ns())
        assert foreign is not clock
        assert foreign.monotonic_ns() == clock.monotonic_ns()
        if changed == "context-clock":
            contexts.clock = foreign
        else:
            runtime.clock = foreign
        try:
            with pytest.raises(RuntimeRefusedError, match="ACCOUNT_CONTEXT_UNAVAILABLE"):
                owner.recover()
        finally:
            contexts.clock = clock
            runtime.clock = clock
        owner.recover()
        assert owner._recovered


# These real-file fixtures substitute only the native directory owner profile, as
# the existing file-custody tests do. They never grant production UID1001/Root authority.


def append_human_data(journal: object, record: BrainAdminRecord) -> JournalEntry:

    assert type(journal) is BrainJournal
    book = AccountBook.of(journal)
    return journal.append(
        BrainAdminRecord.model_validate(
            {
                **record.body(),
                "before_sha256": book.digest(),
                "after_sha256": book.with_record(record).digest(),
            },
            strict=True,
        )
    )


def lifecycle_files_data(
    root: Path, clock: ManualClock, journal: object, runtime: object
) -> tuple[AccountOperationOwner, operations._PendingOperation, Path, Path]:

    assert type(journal) is BrainJournal
    assert type(runtime) is BrainRuntime
    category = root / "operations"
    category.mkdir(mode=0o755)
    category.chmod(0o755)
    contexts = AccountContextPublisher(journal, clock, _CoreContextIdentityReader())
    owner = AccountOperationOwner(runtime, contexts)
    owner.recover()
    session = connect(runtime, Channel(journal))
    value = request_data()
    value["start_nonce"] = session.hello.start_nonce
    native = action(AdminVerb.ACCOUNT_SIGNOUT, account=cast("str", value["account_id"]))
    native = native.model_copy(update={"request_id": value["request_id"]})
    addition = append_human_data(
        journal,
        BrainAdminRecord.model_validate(
            {**admin(clock).body(), "verb": AdminVerb.ACCOUNT_ADD}, strict=True
        ),
    )
    human = append_human_data(
        journal,
        BrainAdminRecord.model_validate(
            {
                **admin(clock).body(),
                "verb": AdminVerb.ACCOUNT_SIGNOUT,
                "device_id": native.device_id,
            },
            strict=True,
        ),
    )
    value["admin_record_hash"] = human.record_hash
    value["operation_id"] = canonical_sha256(
        {
            "format": "brain.account-operation.id.v1",
            "purpose": "LOGOUT",
            "provider_id": native.provider_id.value,
            "account_id": native.account_id,
            "request_id": value["request_id"],
            "admin_record_hash": human.record_hash,
            "account_add_record_hash": addition.record_hash,
        }
    )
    context = {"label": "Lifecycle DATA only; cannot be admitted by Root"}
    context_raw = canonical_bytes(context) + b"\n"
    value["context_sha256"] = hashlib.sha256(context_raw).hexdigest()
    intent = journal.append(
        AccountOperationRecordV1.model_validate(
            {
                "at_utc_ns": clock.now_utc_ns(),
                "stage": "INTENT",
                "provider_id": native.provider_id,
                "account_id": native.account_id,
                "purpose": "LOGOUT",
                "request_id": value["request_id"],
                "operation_id": value["operation_id"],
                "admin_record_hash": human.record_hash,
                "account_add_record_hash": addition.record_hash,
                "previous_operation_record_hash": None,
                "context_sha256": None,
                "start_nonce": None,
                "request": None,
                "result": None,
            },
            strict=True,
        )
    )
    value["intent_record_hash"] = intent.record_hash
    publication = journal.append(
        AccountOperationRecordV1.model_validate(
            {
                **intent.record.body(),
                "stage": "PUBLISHED",
                "previous_operation_record_hash": intent.record_hash,
                "context_sha256": value["context_sha256"],
                "start_nonce": session.hello.start_nonce,
                "budget_policy_sha256": "c" * 64,
                "installation_sha256": "d" * 64,
            },
            strict=True,
        )
    )
    value["publication_record_hash"] = publication.record_hash
    request = AccountOperationRequestV1.model_validate(value)
    claim = journal.append(
        AccountOperationRecordV1.model_validate(
            {
                **publication.record.body(),
                "stage": "DISPATCH_CLAIMED",
                "previous_operation_record_hash": publication.record_hash,
                "request": request,
            },
            strict=True,
        )
    )
    witness = (
        canonical_bytes(
            {
                "format": "brain.account-operation.current-witness.v1",
                "request": request.model_dump(mode="json"),
                "stage": "DISPATCH_CLAIMED",
            }
        )
        + b"\n"
    )
    context_path = category / f"context.{native.provider_id.value}.{request.operation_id}.json"
    current_path = category / f"current.{native.provider_id.value}.{request.account_id}.json"
    context_path.write_bytes(context_raw)
    current_path.write_bytes(witness)
    context_path.chmod(0o444)
    current_path.chmod(0o444)
    policy, installed = policy_data()
    pending = operations._PendingOperation(
        action=native,
        admin=human,
        intent=intent,
        account_add_record_hash=addition.record_hash,
        session=session,
        policy=AccountOperationPolicySnapshot(
            canonical_bytes(policy), installed, cast("str", policy["policy_sha256"])
        ),
        context={
            "purpose": "LOGOUT",
            "operation_id": request.operation_id,
            "budget_policy_sha256": "c" * 64,
            "installation_sha256": "d" * 64,
        },
        last_mono_ns=clock.monotonic_ns(),
        last=claim,
        request=request,
        witness=witness,
        claim=claim,
    )
    owner._pending[request.operation_id] = pending
    return owner, pending, context_path, current_path


@pytest.mark.parametrize("relay_fails", [False, True])
def test_native_permits_retire_before_real_journal_io_refusal_and_c_is_attempted(
    files: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, relay_fails: bool
) -> None:

    with owners(tmp_path) as (_base, clock, journal, runtime, _files, _admin):
        owner, pending, context_path, current_path = lifecycle_files_data(
            files, clock, journal, runtime
        )
        before = tuple(e.line() for e in journal.replay())
        attempted: list[LinkFrame] = []
        actual_append = BrainJournal.append

        def broken_append(self: BrainJournal, record: AccountOperationRecordV1) -> JournalEntry:
            if self is journal:
                # The barrier is the actual journal call: files MUST already be gone.
                assert not context_path.exists()
                assert not current_path.exists()
                raise OSError("declared journal IO refusal")
            return actual_append(self, record)

        def relay(_session: object, frame: LinkFrame) -> None:
            attempted.append(frame)
            assert not context_path.exists()
            assert not current_path.exists()
            if relay_fails:
                raise OSError("declared C transport refusal")

        monkeypatch.setattr(BrainJournal, "append", broken_append)
        monkeypatch.setattr(runtime, "_relay", relay)
        assert pending.request is not None
        with pytest.raises(OSError, match="declared"):
            owner.cancel(pending.request.operation_id, "CANCELLED")
        assert pending.revoked
        assert pending.native_retired
        assert not pending.revocation_recorded
        assert tuple(e.line() for e in journal.replay()) == before
        assert len(attempted) == 1
        assert attempted[0].verb is LinkVerb.SIGNOUT
        assert attempted[0].body.model_dump(mode="json")["action"] == "CANCEL"


def test_retirement_retry_is_not_shortcircuited_by_local_revocation(
    files: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with owners(tmp_path) as (_base, clock, journal, runtime, _files, _admin):
        owner, pending, context_path, current_path = lifecycle_files_data(
            files, clock, journal, runtime
        )
        actual = owner.contexts.retire_operation
        calls = 0

        def fail_once(request: AccountOperationRequestV1, *, expected: bytes | None) -> None:
            nonlocal calls
            calls += 1
            if calls == 1:
                raise OSError("declared retirement refusal")
            actual(request, expected=expected)

        monkeypatch.setattr(owner.contexts, "retire_operation", fail_once)
        assert pending.request is not None
        with pytest.raises(OSError, match="declared"):
            owner.cancel(pending.request.operation_id, "CANCELLED")
        assert pending.revoked
        assert not pending.native_retired
        assert context_path.exists()
        assert current_path.exists()
        assert pending.request is not None
        owner.cancel(pending.request.operation_id, "CANCELLED")
        assert calls == 2
        assert getattr(pending, "native_retired")  # noqa: B009 -- Re-read after real mutating call; avoid stale type narrowing.
        assert pending.revocation_recorded
        assert not context_path.exists()
        assert not current_path.exists()
        recorded = journal.replay()[-1].record
        assert type(recorded) is AccountOperationRecordV1
        assert recorded.stage == "REVOKED"


def test_old_retirement_never_deletes_newer_current_and_rejects_read_barrier_swap(
    files: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with owners(tmp_path) as (_base, clock, journal, runtime, _files, _admin):
        owner, pending, context_path, current_path = lifecycle_files_data(
            files, clock, journal, runtime
        )

        old_request = pending.request
        assert old_request is not None
        newer = old_request.model_copy(update={"operation_id": "e" * 64})
        replacement = canonical_bytes({"request": newer.model_dump(mode="json")}) + b"\n"
        current_path.unlink()
        current_path.write_bytes(replacement)
        current_path.chmod(0o444)
        owner.contexts.retire_operation(old_request, expected=pending.witness)
        assert current_path.read_bytes() == replacement
        assert not context_path.exists()
        owner.contexts.check_operation_retired(old_request)
        # Same-operation digest/bytes swap is never accepted as this owner's expected inode.
        original = pending.witness
        assert original is not None
        current_path.unlink()
        current_path.write_bytes(original)
        current_path.chmod(0o444)
        actual = native_files._check_recovery_candidate
        changed = False

        def swap(
            directory: native_files._Directories, candidate: native_files._RecoveryLogin
        ) -> None:
            nonlocal changed
            actual(directory, candidate)
            if not changed and candidate.name.startswith("current."):
                changed = True
                current_path.unlink()
                current_path.write_bytes(replacement)
                current_path.chmod(0o444)

        monkeypatch.setattr(native_files, "_check_recovery_candidate", swap)
        with pytest.raises(RuntimeRefusedError):
            owner.contexts.retire_operation(old_request, expected=original)
        assert changed
        assert current_path.read_bytes() == replacement


@pytest.mark.parametrize("transition", ["switch", "revoke"])
def test_external_transition_retires_native_permit_and_preserves_local_cleanup_on_io_failure(
    transition: str, files: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with owners(tmp_path) as (_base, clock, journal, runtime, _files, _admin):
        owner, pending, context_path, current_path = lifecycle_files_data(
            files, clock, journal, runtime
        )
        runtime.bind_account_operation_retirement(owner)
        assert pending.request is not None
        request = pending.request
        # Existing local canary DATA only; it never authenticates an invocation or Root effect.
        runtime._canaries.add((request.provider_id, request.account_id, "local-test-canary"))
        before = tuple(entry.line() for entry in journal.replay())

        def refused(_self: BrainJournal, _record: object) -> JournalEntry:
            assert not context_path.exists()
            assert not current_path.exists()
            raise OSError("declared journal refusal after native retirement")

        monkeypatch.setattr(BrainJournal, "append", refused)

        def apply_transition() -> None:
            if transition == "switch":
                runtime.account_switched(request.provider_id)
            else:
                runtime.revoke_account_controls(request.provider_id, request.account_id)

        with pytest.raises(RuntimeRefusedError, match="ACCOUNT_OPERATION_RETIREMENT_UNCONFIRMED"):
            apply_transition()
        assert runtime._canaries == set()
        assert not runtime.available
        assert not context_path.exists()
        assert not current_path.exists()
        assert pending.revoked
        assert tuple(entry.line() for entry in journal.replay()) == before


def test_recovery_retires_native_permit_before_unknown_journal_append(
    files: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with owners(tmp_path) as (_base, clock, journal, runtime, _files, _admin):
        owner, _pending, context_path, current_path = lifecycle_files_data(
            files, clock, journal, runtime
        )
        restarted = AccountOperationOwner(runtime, owner.contexts)
        before = tuple(entry.line() for entry in journal.replay())

        def refused(_self: BrainJournal, _record: object) -> JournalEntry:
            assert not context_path.exists()
            assert not current_path.exists()
            raise OSError("declared recovery journal refusal")

        monkeypatch.setattr(BrainJournal, "append", refused)
        with pytest.raises(OSError, match="declared recovery"):
            restarted.recover()
        assert not restarted._recovered
        assert not context_path.exists()
        assert not current_path.exists()
        assert tuple(entry.line() for entry in journal.replay()) == before


def recovered_lookup_data(
    files: Path, clock: ManualClock, journal: BrainJournal, runtime: BrainRuntime
) -> tuple[AccountOperationOwner, AccountOperationHistoryV1]:
    """Actual journal/recovery/files, synthetic custody only; no native1120/Root proof."""
    old, pending, context, current = lifecycle_files_data(files, clock, journal, runtime)
    assert pending.request is not None
    original = pending.request
    old.recover()
    assert not context.exists()
    assert not current.exists()
    restarted = AccountOperationOwner(runtime, old.contexts)
    restarted.recover()
    assert restarted._pending == {}
    return restarted, restarted.history(original.operation_id, "8" * 32)


def lookup_completion_data(history: AccountOperationHistoryV1) -> AccountOperationLookupCompleteV1:
    """Root-like DATA, never a native Root result ownership receipt."""
    value = result_data()
    for key in (
        "provider_id",
        "account_id",
        "purpose",
        "request_id",
        "operation_id",
        "admin_record_hash",
        "intent_record_hash",
        "publication_record_hash",
        "context_sha256",
        "start_nonce",
    ):
        value[key] = getattr(history.request, key)
    value.update(core_dispatch_claim_sha256=history.core_dispatch_claim_sha256)
    terminal = {key: item for key, item in value.items() if key != "root_terminal_sha256"}
    terminal["format"] = "helper.account-operation.exit.v1"
    terminal_hash = canonical_sha256(terminal)
    value["root_terminal_sha256"] = terminal_hash
    result = AccountOperationResultV1.model_validate(value, strict=True)
    return AccountOperationLookupCompleteV1(
        format="brain.account-operation.lookup-complete.request.v1",
        nonce="9" * 32,
        request=history.request,
        core_dispatch_claim_sha256=history.core_dispatch_claim_sha256,
        expected_record_hash=history.record_hash,
        root_claim_sha256=result.root_claim_sha256,
        root_terminal_sha256=terminal_hash,
        result=result,
    )


def test_public_history_after_recovery_reads_original_expired_request_without_pending_or_permit(
    files: Path, tmp_path: Path
) -> None:
    with owners(tmp_path) as (_base, clock, journal, runtime, _settings, _admin):
        owner, history = recovered_lookup_data(files, clock, journal, runtime)
        before = tuple(entry.line() for entry in journal.replay())
        clock.advance_ns(history.request.expires_mono_ns + 1)
        actual = owner.history(history.operation_id, "b" * 32)
        assert actual.request == history.request
        assert actual.record_hash == history.record_hash
        assert actual.stage == "UNKNOWN"
        assert actual.result is None
        assert actual.request.expires_mono_ns < clock.monotonic_ns()
        assert owner._pending == {}
        assert tuple(entry.line() for entry in journal.replay()) == before
        with pytest.raises(RuntimeRefusedError):
            owner.check_provider_idle(actual.request.provider_id)


def test_native_wrong_uid_cannot_append_lookup_metadata(files: Path, tmp_path: Path) -> None:
    with owners(tmp_path) as (_base, clock, journal, runtime, _settings, _admin):
        owner, history = recovered_lookup_data(files, clock, journal, runtime)
        value = lookup_completion_data(history)
        before = tuple(entry.line() for entry in journal.replay())
        left, right = socket.socketpair()
        try:
            assert os.geteuid() != 1120
            with pytest.raises(RuntimeRefusedError):
                owner.complete_lookup(left, value, value.nonce)
        finally:
            left.close()
            right.close()
        assert tuple(entry.line() for entry in journal.replay()) == before


def test_lookup_metadata_append_and_identical_lost_ack_remain_unknown_and_provider_held(
    files: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Matching actual ordinary UID is a declared test seam, not native UID1120 acceptance.
    monkeypatch.setattr(operations, "_ATTESTD_UID", os.geteuid())
    with owners(tmp_path) as (_base, clock, journal, runtime, _settings, _admin):
        owner, history = recovered_lookup_data(files, clock, journal, runtime)
        value = lookup_completion_data(history)
        before = tuple(entry.line() for entry in journal.replay())
        left, right = socket.socketpair()
        try:
            first = owner.complete_lookup(left, value, value.nonce)
            second = owner.complete_lookup(left, value, value.nonce)
        finally:
            left.close()
            right.close()
        after = tuple(entry.line() for entry in journal.replay())
        assert after[:-1] == before
        assert len(after) == len(before) + 1
        assert first.stage == second.stage == "UNKNOWN"
        assert first.state == "COMMITTED"
        assert second.state == "RETAINED_IDENTICAL"
        assert first.record_hash == second.record_hash
        assert first.previous_record_hash == history.record_hash
        assert first.result_sha256 == canonical_sha256(value.result.model_dump(mode="json"))
        assert owner._pending == {}
        assert owner.history(history.operation_id, "c" * 32).result == value.result
        with pytest.raises(RuntimeRefusedError):
            owner.check_provider_idle(history.request.provider_id)
        with pytest.raises(RuntimeRefusedError):
            owner.cancel_request(history.request, "CANCELLED")


@pytest.mark.parametrize("damage", ["anchor", "claim", "request", "terminal-digest"])
def test_lookup_metadata_rejects_foreign_correlations_without_journal_effect(
    damage: str, files: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(operations, "_ATTESTD_UID", os.geteuid())
    with owners(tmp_path) as (_base, clock, journal, runtime, _settings, _admin):
        owner, history = recovered_lookup_data(files, clock, journal, runtime)
        value = lookup_completion_data(history)
        change: dict[str, object] = (
            {"expected_record_hash": "d" * 64}
            if damage == "anchor"
            else {"core_dispatch_claim_sha256": "d" * 64}
            if damage == "claim"
            else {"request": history.request.model_copy(update={"request_id": "foreign"})}
            if damage == "request"
            else {"root_terminal_sha256": "d" * 64}
        )
        damaged = value.model_copy(update=change)
        before = tuple(entry.line() for entry in journal.replay())
        left, right = socket.socketpair()
        try:
            with pytest.raises((RuntimeRefusedError, ValueError)):
                owner.complete_lookup(left, damaged, value.nonce)
        finally:
            left.close()
            right.close()
        assert tuple(entry.line() for entry in journal.replay()) == before
        assert owner._pending == {}


def test_lookup_append_failure_does_not_ack_or_make_unknown_provider_ready(
    files: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(operations, "_ATTESTD_UID", os.geteuid())
    with owners(tmp_path) as (_base, clock, journal, runtime, _settings, _admin):
        owner, history = recovered_lookup_data(files, clock, journal, runtime)
        value = lookup_completion_data(history)
        before = tuple(entry.line() for entry in journal.replay())

        def broken_append(_journal: BrainJournal, _record: object) -> NoReturn:
            raise OSError("declared lookup journal refusal")

        monkeypatch.setattr(BrainJournal, "append", broken_append)
        left, right = socket.socketpair()
        try:
            with pytest.raises(OSError, match="declared lookup journal refusal"):
                owner.complete_lookup(left, value, value.nonce)
        finally:
            left.close()
            right.close()
        assert tuple(entry.line() for entry in journal.replay()) == before
        assert owner._pending == {}
        with pytest.raises(RuntimeRefusedError):
            owner.check_provider_idle(history.request.provider_id)


@pytest.mark.parametrize("allow_data_uid", [False, True])
def test_actual_core_rpc_closed_lookup_dispatch_keeps_native_peer_and_late_unknown_semantics(
    allow_data_uid: bool, files: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with owners(tmp_path) as (_base, clock, journal, runtime, _settings, _admin):
        owner, history = recovered_lookup_data(files, clock, journal, runtime)
        # Recovery already retired the old operation; bind STATUS before any new session.
        runtime.detach(runtime.runner_session(history.request.provider_id))
        runtime.bind_status_contexts(owner.contexts)
        endpoint = account_rpc.StatusCurrentRpc(
            runtime,
            CoreStatusCurrentProducer(runtime, owner.contexts),
            timeout_ms=runtime.settings.frame_timeout_ms,
        )
        endpoint.bind_account_operations(owner)
        left, right = socket.socketpair()
        before = tuple(entry.line() for entry in journal.replay())
        query = canonical_bytes(
            {
                "format": "brain.account-operation.history.request.v1",
                "nonce": "d" * 32,
                "operation_id": history.operation_id,
            }
        )
        try:
            assert os.geteuid() != 1120
            if not allow_data_uid:
                with pytest.raises(ValueError, match="STATUS_CURRENT_RPC_REFUSED"):
                    endpoint._query(query, left)
                assert tuple(entry.line() for entry in journal.replay()) == before
                return
            # Actual AF_UNIX credential is the ordinary tester; no native1120/Core1001 proof.
            monkeypatch.setattr(account_rpc, "_ATTESTD_UID", os.geteuid())
            monkeypatch.setattr(operations, "_ATTESTD_UID", os.geteuid())
            reply = AccountOperationHistoryV1.model_validate_json(
                endpoint._query(query, left)[FRAME_HEADER_BYTES:]
            )
            assert reply.request == history.request
            assert reply.stage == "UNKNOWN"
            assert reply.record_hash == history.record_hash
            assert tuple(entry.line() for entry in journal.replay()) == before
            value = lookup_completion_data(reply)
            received = endpoint._query(canonical_bytes(value.model_dump(mode="json")), left)
            assert b'"stage":"UNKNOWN"' in received
            actual = journal.replay()[-1].record
            assert isinstance(actual, AccountOperationRecordV1)
            assert actual.kind == RecordKind.ACCOUNT_OPERATION
            assert actual.stage == "UNKNOWN"
            assert owner._pending == {}
            with pytest.raises(RuntimeRefusedError):
                owner.check_provider_idle(history.request.provider_id)
        finally:
            left.close()
            right.close()


def test_lookup_budget_checks_the_actual_decode_frontier_not_after_eager_whole_prefix(
    files: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with owners(tmp_path) as (_base, clock, journal, runtime, _settings, _admin):
        owner, history = recovered_lookup_data(files, clock, journal, runtime)
        before = tuple(entry.line() for entry in journal.replay())
        actual_read = read_entry
        decoded: list[int] = []

        def expires_after_actual_decode(line: bytes, *, position: int = 0) -> JournalEntry:
            entry = actual_read(line, position=position)
            decoded.append(position)
            clock.advance_ns(runtime.settings.frame_timeout_ms * 1000000)
            return entry

        monkeypatch.setattr(operations, "read_entry", expires_after_actual_decode)
        with pytest.raises(RuntimeRefusedError, match="ACCOUNT_CONTEXT_UNAVAILABLE"):
            owner.history(history.operation_id, "a" * 32)
        assert decoded == [0]
        assert len(before) > len(decoded)
        assert tuple(entry.line() for entry in journal.replay()) == before
        assert owner._pending == {}


def test_lookup_deadline_after_actual_append_withholds_ack_and_exact_old_cas_is_retained(
    files: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(operations, "_ATTESTD_UID", os.geteuid())
    with owners(tmp_path) as (_base, clock, journal, runtime, _settings, _admin):
        owner, history = recovered_lookup_data(files, clock, journal, runtime)
        value = lookup_completion_data(history)
        before = tuple(entry.line() for entry in journal.replay())
        actual_append = BrainJournal.append

        def expires_after_actual_fsync(native: BrainJournal, record: JournalRecord) -> JournalEntry:
            added = actual_append(native, record)
            clock.advance_ns(runtime.settings.frame_timeout_ms * 1000000)
            return added

        left, right = socket.socketpair()
        try:
            with monkeypatch.context() as patch:
                patch.setattr(BrainJournal, "append", expires_after_actual_fsync)
                with pytest.raises(RuntimeRefusedError, match="ACCOUNT_CONTEXT_UNAVAILABLE"):
                    owner.complete_lookup(left, value, value.nonce)
            persisted = tuple(entry.line() for entry in journal.replay())
            assert persisted[:-1] == before
            assert len(persisted) == len(before) + 1
            ack = owner.complete_lookup(left, value, value.nonce)
        finally:
            left.close()
            right.close()
        assert ack.state == "RETAINED_IDENTICAL"
        assert ack.stage == "UNKNOWN"
        assert tuple(entry.line() for entry in journal.replay()) == persisted
        assert owner._pending == {}
        with pytest.raises(RuntimeRefusedError):
            owner.check_provider_idle(history.request.provider_id)


def test_actual_closed_journal_reopen_and_fresh_core_owner_reconstruct_original_unknown_history(
    files: Path, tmp_path: Path
) -> None:
    with owners(tmp_path) as (_base, clock, journal, runtime, _settings, _admin):
        _old, history = recovered_lookup_data(files, clock, journal, runtime)
        expected = tuple(entry.line() for entry in journal.replay())
        settings, specs, models = runtime.settings, dict(runtime._specs), dict(runtime._models)
    # New actual journal, runtime and operation owner; the original request is only on disk.
    clock.advance_ns(history.request.expires_mono_ns + 1)
    with BrainJournal.open(
        tmp_path / "journal", clock, state_digest=provider_state_digest
    ) as reopened:
        fresh_runtime = BrainRuntime(
            reopened,
            clock,
            settings,
            specs,
            models,
            prompt_guard=lambda _text: False,
            output_guard=brain_output_has_secret,
            charter_hash=None,
        )
        contexts = AccountContextPublisher(reopened, clock, _CoreContextIdentityReader())
        fresh = AccountOperationOwner(fresh_runtime, contexts)
        fresh.recover()
        actual = fresh.history(history.operation_id, "f" * 32)
        assert actual.request == history.request
        assert actual.core_dispatch_claim_sha256 == history.core_dispatch_claim_sha256
        assert actual.record_hash == history.record_hash
        assert actual.stage == "UNKNOWN"
        assert actual.result is None
        assert fresh._pending == {}
        assert fresh._lookups == {}
        assert tuple(entry.line() for entry in reopened.replay()) == expected
        with pytest.raises(RuntimeRefusedError, match="RUNNER_UNAVAILABLE"):
            fresh_runtime.runner_session(history.request.provider_id)


def test_lookup_notification_reuses_original_core_deadline_and_does_not_close_current_session(
    files: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(operations, "_ATTESTD_UID", os.geteuid())
    with owners(tmp_path) as (_base, clock, journal, runtime, _settings, _admin):
        owner, history = recovered_lookup_data(files, clock, journal, runtime)
        runtime.bind_account_operation_retirement(owner)
        native = action(AdminVerb.ACCOUNT_SIGNOUT, account=history.request.account_id)
        native = native.model_copy(update={"request_id": history.request.request_id})
        owner.request_lookup(native)
        session, control, started, deadline = owner._lookups[history.request.provider_id]
        captured = owner._lookups[history.request.provider_id]
        value = lookup_completion_data(history)
        left, right = socket.socketpair()
        try:
            ack = owner.complete_lookup(left, value, value.nonce)
        finally:
            left.close()
            right.close()
        report = AccountOperationLookupReportV1.model_validate(
            {
                **control.model_dump(mode="python"),
                "action": "LOOKUP_RESULT",
                "record_hash": ack.record_hash,
                "stage": "UNKNOWN",
                "result_sha256": ack.result_sha256,
            },
            strict=True,
        )
        before = tuple(entry.line() for entry in journal.replay())
        allowance = deadline - started
        clock.advance_ns(allowance * 3 // 4)
        actual_read = read_entry
        decoded: list[int] = []

        def expires_inside_actual_decode(line: bytes, *, position: int = 0) -> JournalEntry:
            parsed = actual_read(line, position=position)
            decoded.append(position)
            clock.advance_ns(allowance // 2)
            return parsed

        monkeypatch.setattr(operations, "read_entry", expires_inside_actual_decode)
        runtime.account_operation_report(session, report)
        assert decoded == [0]
        assert owner._lookups[history.request.provider_id] is captured
        assert runtime.runner_session(history.request.provider_id) is session
        assert owner._pending == {}
        assert tuple(entry.line() for entry in journal.replay()) == before
