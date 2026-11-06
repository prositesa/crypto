"""Actual journal append/replay of separate operation stages; synthetic HUMAN data only."""

from __future__ import annotations

import os
import socket
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from pathlib import Path

import pytest
from pydantic import ValidationError

from tests.unit.brain.test_account_operation_current_rpc import (
    lifecycle_files_data,
    lookup_completion_data,
    recovered_lookup_data,
)
from tests.unit.brain.test_account_operation_wire import request_data, result_data
from tests.unit.brain.test_admin import action, owners
from tests.unit.brain.test_journal import START_NS, admin, state_digest
from tests.unit.service.test_brain_account_context import files as files  # noqa: PLC0414
from trader.agent.brain.accounts import AccountBook
from trader.agent.brain.journal import BrainJournal, JournalBrokenError
from trader.agent.brain.runtime import RuntimeRefusedError
from trader.sys.service import brain_account_operation as operations
from trader.sys.service.brain_admin import BrainAdmin
from trader_domain.brain_adminwire import AdminActionStateV2
from trader_domain.brain_catalog import VendorPlan
from trader_domain.brain_records import (
    AccountOperationRecordV1,
    AdminVerb,
    BrainAdminRecord,
    JournalEntry,
    SwitchReason,
    read_entry,
)
from trader_domain.brain_wire import AccountOperationRequestV1, AccountOperationResultV1
from trader_domain.canonical_json import canonical_bytes, canonical_sha256
from trader_domain.clock import ManualClock


def intent_data(at: int, ancestor: str) -> dict[str, object]:
    request = request_data()
    return {
        "at_utc_ns": at,
        "stage": "INTENT",
        "provider_id": request["provider_id"],
        "account_id": request["account_id"],
        "purpose": "LOGOUT",
        "request_id": request["request_id"],
        "operation_id": request["operation_id"],
        "admin_record_hash": ancestor,
        "account_add_record_hash": "a" * 64,
        "previous_operation_record_hash": None,
        "context_sha256": None,
        "start_nonce": None,
        "request": None,
        "result": None,
    }


def test_publication_hash_is_obtained_after_real_append_and_human_record_is_unchanged(
    tmp_path: Path,
) -> None:
    path = tmp_path / "journal"
    path.mkdir(mode=0o700)
    clock = ManualClock(START_NS)
    with BrainJournal.open(path, clock, state_digest=state_digest) as journal:
        human = admin(clock).model_copy(update={"verb": AdminVerb.ACCOUNT_SIGNOUT})
        human = BrainAdminRecord.model_validate(human.body(), strict=True)
        original = human.body()
        ancestor = journal.append(human)
        intent = journal.append(
            AccountOperationRecordV1.model_validate(
                intent_data(clock.now_utc_ns(), ancestor.record_hash)
            )
        )
        publication = journal.append(
            AccountOperationRecordV1.model_validate(
                {
                    **intent.record.body(),
                    "stage": "PUBLISHED",
                    "previous_operation_record_hash": intent.record_hash,
                    "context_sha256": "5" * 64,
                    "start_nonce": "6" * 32,
                },
                strict=True,
            )
        )
        assert isinstance(publication.record, AccountOperationRecordV1)
        assert publication.record.request is None
        request = AccountOperationRequestV1.model_validate(
            {
                **request_data(),
                "admin_record_hash": ancestor.record_hash,
                "intent_record_hash": intent.record_hash,
                "publication_record_hash": publication.record_hash,
            }
        )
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
        journal.checkpoint()
        lines = tuple(entry.line() for entry in journal.replay())
        assert ancestor.record.body() == original
        assert "request_id" not in ancestor.record.body()
        assert isinstance(claim.record, AccountOperationRecordV1)
        assert claim.record.request == request
    with BrainJournal.open(path, clock, state_digest=state_digest) as reopened:
        assert tuple(entry.line() for entry in reopened.replay()) == lines
        assert all(type(read_entry(entry.line())) is JournalEntry for entry in reopened.replay())


@pytest.mark.parametrize("stage", ["PUBLISHED", "DISPATCH_CLAIMED", "TERMINAL"])
def test_missing_stage_predecessor_or_evidence_is_not_journalable(
    stage: str, tmp_path: Path
) -> None:
    path = tmp_path / "journal"
    path.mkdir(mode=0o700)
    clock = ManualClock(START_NS)
    with BrainJournal.open(path, clock, state_digest=state_digest) as journal:
        original = journal.replay()
        data = {**intent_data(clock.now_utc_ns(), "b" * 64), "stage": stage}
        with pytest.raises(ValidationError):
            AccountOperationRecordV1.model_validate(data)
        # Unsafe constructor cannot bypass the real journal's native revalidation.
        unsafe = AccountOperationRecordV1.model_validate(
            intent_data(clock.now_utc_ns(), "b" * 64)
        ).model_copy(update={"stage": stage})
        with pytest.raises(ValueError, match="native brain journal record"):
            journal.append(unsafe)
        assert journal.replay() == original


def _human_remove(journal: BrainJournal, clock: ManualClock) -> BrainAdminRecord:
    book = AccountBook.of(journal)
    candidate = BrainAdminRecord.model_validate(
        {**admin(clock).body(), "verb": AdminVerb.ACCOUNT_REMOVE}, strict=True
    )
    return BrainAdminRecord.model_validate(
        {
            **candidate.body(),
            "before_sha256": book.digest(),
            "after_sha256": book.with_record(candidate).digest(),
        },
        strict=True,
    )


def _known_not_started_remove_prefix(
    journal: BrainJournal, clock: ManualClock, damage: str = "none"
) -> JournalEntry:
    """Synthetic lifecycle DATA over real journal IO; NOT a native Root/UID1120 proof."""
    addition = journal.append(
        BrainAdminRecord.model_validate(
            {**admin(clock).body(), "verb": AdminVerb.ACCOUNT_ADD}, strict=True
        )
    )
    removed = journal.append(_human_remove(journal, clock))
    if damage == "ordinary-duplicate":
        return removed
    ancestor = addition.record_hash if damage == "foreign-human" else removed.record_hash
    request = request_data()
    request["purpose"] = "REMOVE"
    request["admin_record_hash"] = ancestor
    operation = canonical_sha256(
        {
            "format": "brain.account-operation.id.v1",
            "purpose": "REMOVE",
            "provider_id": request["provider_id"],
            "account_id": request["account_id"],
            "request_id": request["request_id"],
            "admin_record_hash": ancestor,
            "account_add_record_hash": addition.record_hash,
        }
    )
    intent = journal.append(
        AccountOperationRecordV1.model_validate(
            {
                **intent_data(clock.now_utc_ns(), ancestor),
                "purpose": "REMOVE",
                "operation_id": operation,
                "account_add_record_hash": addition.record_hash,
            }
        )
    )
    publication = journal.append(
        AccountOperationRecordV1.model_validate(
            {
                **intent.record.body(),
                "stage": "PUBLISHED",
                "previous_operation_record_hash": intent.record_hash,
                "context_sha256": "5" * 64,
                "start_nonce": "6" * 32,
                "budget_policy_sha256": "c" * 64,
                "installation_sha256": "d" * 64,
            }
        )
    )
    request.update(
        operation_id=operation,
        intent_record_hash=intent.record_hash,
        publication_record_hash=publication.record_hash,
    )
    native = AccountOperationRequestV1.model_validate(request)
    claim = journal.append(
        AccountOperationRecordV1.model_validate(
            {
                **publication.record.body(),
                "stage": "DISPATCH_CLAIMED",
                "previous_operation_record_hash": publication.record_hash,
                "request": native,
            }
        )
    )
    if damage == "no-terminal":
        return removed
    outcome = result_data()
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
        outcome[key] = getattr(native, key)
    outcome["core_dispatch_claim_sha256"] = (
        "f" * 64 if damage == "wrong-claim" else claim.record_hash
    )
    outcome["reason"] = "ACCOUNT_BUSY"
    stage = "TERMINAL"
    if damage == "unknown":
        outcome.update(disposition="UNKNOWN", reason="EFFECT_UNKNOWN")
        stage = "UNKNOWN"
    elif damage == "possible-effect":
        outcome.update(cleanup="COMPLETE", effect="UNKNOWN", reason="ROOT_IO_REFUSED")
    result = AccountOperationResultV1.model_validate(outcome)
    journal.append(
        AccountOperationRecordV1.model_validate(
            {
                **claim.record.body(),
                "stage": stage,
                "result": result,
                "previous_operation_record_hash": publication.record_hash
                if damage == "wrong-predecessor"
                else claim.record_hash,
            }
        )
    )
    return removed


def test_explicit_new_human_remove_preserves_tombstone_after_known_not_started_prefix(
    tmp_path: Path,
) -> None:
    """Causal composed baseline uses NEW operation codec with OLD accounts module.

    Calls only original AccountBook APIs, so an old-account failure is the actual
    duplicate-remove refusal, never unknown-kind decode or a missing new method.
    This is projection DATA/real journal evidence, not native actuation approval.
    """
    path = tmp_path / "journal"
    path.mkdir(mode=0o700)
    clock = ManualClock(START_NS)
    with BrainJournal.open(path, clock, state_digest=state_digest) as journal:
        original_remove = _known_not_started_remove_prefix(journal, clock)
        before = tuple(entry.line() for entry in journal.replay())
        book = AccountBook.of(journal)
        assert isinstance(original_remove.record, BrainAdminRecord)
        account = original_remove.record.account_id
        provider = original_remove.record.provider_id
        assert account is not None
        assert provider is not None
        tombstone = book.account(provider, account)
        assert tombstone is not None
        assert tombstone.removed_utc_ns is not None
        clock.advance_ns(1)
        candidate = _human_remove(journal, clock)
        assert candidate.before_sha256 == candidate.after_sha256 == book.digest()
        retry = journal.append(candidate)
        after = AccountBook.of(journal)
        assert after.account(provider, account) == tombstone
        assert after.digest() == book.digest()
        assert retry.record_hash != original_remove.record_hash
        assert tuple(entry.line() for entry in journal.replay())[: len(before)] == before
        # This new HUMAN consumes eligibility. No third remove reuses old approval.
        with pytest.raises(JournalBrokenError):
            _human_remove(journal, clock)


@pytest.mark.parametrize(
    "damage",
    [
        "ordinary-duplicate",
        "no-terminal",
        "unknown",
        "possible-effect",
        "wrong-claim",
        "foreign-human",
        "wrong-predecessor",
    ],
)
def test_removed_account_retry_never_accepts_missing_or_forged_completion_prefix(
    damage: str, tmp_path: Path
) -> None:
    path = tmp_path / "journal"
    path.mkdir(mode=0o700)
    clock = ManualClock(START_NS)
    with BrainJournal.open(path, clock, state_digest=state_digest) as journal:
        _known_not_started_remove_prefix(journal, clock, damage)
        before = tuple(entry.line() for entry in journal.replay())
        with pytest.raises(JournalBrokenError):
            _human_remove(journal, clock)
        assert tuple(entry.line() for entry in journal.replay()) == before


@pytest.mark.parametrize(
    "verb",
    [
        AdminVerb.ACCOUNT_REMOVE,
        AdminVerb.ACCOUNT_SIGNOUT,
        AdminVerb.ACCOUNT_ACTIVATE,
        AdminVerb.SIGNIN_START,
    ],
)
def test_different_account_provider_busy_refuses_before_any_human_effect(
    verb: AdminVerb, files: Path, tmp_path: Path
) -> None:

    with owners(tmp_path) as (base, clock, journal, runtime, settings_file, initial_controller):
        added = initial_controller.handle(
            action(AdminVerb.ACCOUNT_ADD, plan=VendorPlan.CLAUDE_TEAM)
        )
        assert type(added) is AdminActionStateV2
        other = added.account_id
        assert other is not None
        owner, pending, context_path, current_path = lifecycle_files_data(
            files, clock, journal, runtime
        )
        runtime.bind_account_operation_retirement(owner)
        controller = BrainAdmin(base, runtime, settings_file, contexts=owner.contexts)
        controller.bind_account_operations(owner)
        before = tuple(entry.line() for entry in journal.replay())
        book = AccountBook.of(journal)
        target_before = book.account(pending.action.provider_id, other)
        assert target_before is not None
        assert target_before.removed_utc_ns is None
        request = action(
            verb,
            account=other,
            reason=SwitchReason.OTHER if verb is AdminVerb.ACCOUNT_ACTIVATE else None,
        )
        with pytest.raises(RuntimeRefusedError, match="ACCOUNT_CONTEXT_UNAVAILABLE"):
            controller._action(request)
        assert tuple(entry.line() for entry in journal.replay()) == before
        assert AccountBook.of(journal).digest() == book.digest()
        assert AccountBook.of(journal).account(request.provider_id, other) == book.account(
            request.provider_id, other
        )
        assert pending.request is not None
        assert owner._pending[pending.request.operation_id] is pending
        assert context_path.exists()
        assert current_path.read_bytes() == pending.witness
        assert list(runtime._outbox) == []


def test_durable_unknown_provider_debt_survives_empty_local_pending(
    files: Path, tmp_path: Path
) -> None:

    with owners(tmp_path) as (_base, clock, journal, runtime, _files, _admin):
        owner, pending, _context_path, _current_path = lifecycle_files_data(
            files, clock, journal, runtime
        )
        journal.append(
            AccountOperationRecordV1.model_validate(
                {
                    **pending.last.record.body(),
                    "stage": "UNKNOWN",
                    "result": None,
                    "previous_operation_record_hash": pending.last.record_hash,
                },
                strict=True,
            )
        )
        owner._pending.clear()  # Simulate no adopted runtime graph, not a cleanup receipt.
        before = tuple(entry.line() for entry in journal.replay())
        with pytest.raises(RuntimeRefusedError, match="ACCOUNT_CONTEXT_UNAVAILABLE"):
            owner.check_provider_idle(pending.action.provider_id)
        assert tuple(entry.line() for entry in journal.replay()) == before


@pytest.mark.parametrize("damage", ["none", "unknown", "wrong-request", "old-admitted-current"])
def test_late_cancel_retained_lookup_requires_exact_closed_prefix_and_native_absence(
    damage: str, files: Path, tmp_path: Path
) -> None:

    with owners(tmp_path) as (_base, clock, journal, runtime, _files, _admin):
        owner, pending, context_path, current_path = lifecycle_files_data(
            files, clock, journal, runtime
        )
        request = pending.request
        assert request is not None
        assert pending.claim is not None
        outcome = result_data()
        for key in AccountOperationRequestV1.model_fields.keys() - {
            "action",
            "account_operation_version",
            "boot_id",
            "time_namespace",
            "issued_mono_ns",
            "expires_mono_ns",
        }:
            outcome[key] = getattr(request, key)
        outcome["core_dispatch_claim_sha256"] = pending.claim.record_hash
        stage = "TERMINAL"
        if damage == "unknown":
            outcome.update(disposition="UNKNOWN", reason="EFFECT_UNKNOWN")
            stage = "UNKNOWN"
        result = AccountOperationResultV1.model_validate(outcome)
        terminal = journal.append(
            AccountOperationRecordV1.model_validate(
                {
                    **pending.last.record.body(),
                    "stage": stage,
                    "result": result,
                    "previous_operation_record_hash": pending.last.record_hash,
                },
                strict=True,
            )
        )
        # Explicit file retirement DATA uses the real guarded inode operation, not a boolean.
        owner.contexts.retire_operation(request, expected=pending.witness)
        owner._pending.clear()
        assert not context_path.exists()
        assert not current_path.exists()
        newer = request.model_copy(update={"operation_id": "e" * 64})
        current_bytes = canonical_bytes({"request": newer.model_dump(mode="json")}) + b"\n"
        if damage == "old-admitted-current":
            assert pending.witness is not None
            current_bytes = pending.witness
        current_path.write_bytes(current_bytes)
        current_path.chmod(0o444)
        before = tuple(entry.line() for entry in journal.replay())
        selected = (
            request.model_copy(update={"start_nonce": "0" * 32})
            if damage == "wrong-request"
            else request
        )
        if damage == "none":
            assert owner.cancel_request(selected, "CANCELLED") is True
            owner.check_provider_idle(request.provider_id)
            assert owner._closed_terminal(request) == terminal
        else:
            with pytest.raises(RuntimeRefusedError, match="ACCOUNT_CONTEXT_UNAVAILABLE"):
                owner.cancel_request(selected, "CANCELLED")
        assert current_path.read_bytes() == current_bytes
        assert tuple(entry.line() for entry in journal.replay()) == before
        assert owner._pending == {}
        assert list(runtime._outbox) == []


@pytest.mark.parametrize("damage", ["predecessor", "account-add"])
def test_lookup_history_requires_actual_full_operation_links_not_only_valid_global_hashes(
    damage: str, files: Path, tmp_path: Path
) -> None:
    with owners(tmp_path) as (_base, clock, journal, runtime, _settings, _admin):
        owner, history = recovered_lookup_data(files, clock, journal, runtime)
        previous = journal.replay()[-1]
        assert isinstance(previous.record, AccountOperationRecordV1)
        value = {**previous.record.body(), "previous_operation_record_hash": previous.record_hash}
        value[
            "previous_operation_record_hash"
            if damage == "predecessor"
            else "account_add_record_hash"
        ] = "e" * 64
        added = journal.append(AccountOperationRecordV1.model_validate(value, strict=True))
        # Real public append/replay accepts a canonical chain; lifecycle identity still refuses.
        assert read_entry(added.line()) == added
        before = tuple(entry.line() for entry in journal.replay())
        with pytest.raises(RuntimeRefusedError):
            owner.history(history.operation_id, "f" * 32)
        assert tuple(entry.line() for entry in journal.replay()) == before
        assert owner._pending == {}


def test_lookup_stale_cas_cannot_overwrite_newer_actual_unknown_history(
    files: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(operations, "_ATTESTD_UID", os.geteuid())
    with owners(tmp_path) as (_base, clock, journal, runtime, _settings, _admin):
        owner, history = recovered_lookup_data(files, clock, journal, runtime)
        value = lookup_completion_data(history)
        previous = journal.replay()[-1]
        assert isinstance(previous.record, AccountOperationRecordV1)
        newer = journal.append(
            AccountOperationRecordV1.model_validate(
                {**previous.record.body(), "previous_operation_record_hash": previous.record_hash},
                strict=True,
            )
        )
        before = tuple(entry.line() for entry in journal.replay())
        left, right = socket.socketpair()
        try:
            with pytest.raises(RuntimeRefusedError):
                owner.complete_lookup(left, value, value.nonce)
        finally:
            left.close()
            right.close()
        assert owner.history(history.operation_id, "d" * 32).record_hash == newer.record_hash
        assert tuple(entry.line() for entry in journal.replay()) == before
        assert owner._pending == {}


def test_remove_late_not_started_metadata_never_grants_a_tombstone_retry(
    files: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from trader.sys.service.brain import _CoreContextIdentityReader  # noqa: PLC0415 -- Same native-file DATA fixture.
    from trader.sys.service.brain_account_context import AccountContextPublisher  # noqa: PLC0415 -- Same native-file DATA fixture.
    from trader.sys.service.brain_account_operation import AccountOperationOwner  # noqa: PLC0415 -- Actual public journal reader.

    monkeypatch.setattr(operations, "_ATTESTD_UID", os.geteuid())
    with owners(tmp_path) as (_base, clock, journal, runtime, _settings, _admin):
        category = files / "operations"
        category.mkdir(mode=0o755)
        category.chmod(0o755)
        addition = journal.append(
            BrainAdminRecord.model_validate(
                {**admin(clock).body(), "verb": AdminVerb.ACCOUNT_ADD}, strict=True
            )
        )
        human = journal.append(
            BrainAdminRecord.model_validate(
                {**admin(clock).body(), "verb": AdminVerb.ACCOUNT_REMOVE}, strict=True
            )
        )
        value = request_data()
        value.update(purpose="REMOVE", admin_record_hash=human.record_hash)
        value["operation_id"] = canonical_sha256(
            {
                "format": "brain.account-operation.id.v1",
                "purpose": "REMOVE",
                "provider_id": value["provider_id"],
                "account_id": value["account_id"],
                "request_id": value["request_id"],
                "admin_record_hash": human.record_hash,
                "account_add_record_hash": addition.record_hash,
            }
        )
        intent = journal.append(
            AccountOperationRecordV1.model_validate(
                {
                    "at_utc_ns": clock.now_utc_ns(),
                    "stage": "INTENT",
                    "provider_id": value["provider_id"],
                    "account_id": value["account_id"],
                    "purpose": "REMOVE",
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
                    "start_nonce": value["start_nonce"],
                    "budget_policy_sha256": "c" * 64,
                    "installation_sha256": "d" * 64,
                },
                strict=True,
            )
        )
        value["publication_record_hash"] = publication.record_hash
        request = AccountOperationRequestV1.model_validate(value, strict=True)
        journal.append(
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
        owner = AccountOperationOwner(
            runtime, AccountContextPublisher(journal, clock, _CoreContextIdentityReader())
        )
        owner.recover()
        history = owner.history(request.operation_id, "f" * 32)
        completion = lookup_completion_data(history)
        before = tuple(entry.line() for entry in journal.replay())
        left, right = socket.socketpair()
        try:
            ack = owner.complete_lookup(left, completion, completion.nonce)
        finally:
            left.close()
            right.close()
        assert ack.stage == "UNKNOWN"
        assert tuple(entry.line() for entry in journal.replay())[:-1] == before
        book = AccountBook.of(journal)
        row = book.account(request.provider_id, request.account_id)
        assert row is not None
        assert row.removed_utc_ns is not None
        assert book.remove_retry_completion(request.provider_id, request.account_id) is None
        assert owner._pending == {}
        with pytest.raises(RuntimeRefusedError):
            owner.check_provider_idle(request.provider_id)


@pytest.mark.parametrize("reason", ["CANCELLED", "DEADLINE", "SESSION_ENDED", "ACCOUNT_REVOKED"])
def test_restart_after_revocation_preserves_unknown_debt_without_replaying(
    reason: str, files: Path, tmp_path: Path
) -> None:
    """Real journal and guarded files; synthetic HUMAN data is not Root admission."""
    with owners(tmp_path) as (_base, clock, journal, runtime, _settings, _admin):
        owner, pending, context_path, current_path = lifecycle_files_data(
            files, clock, journal, runtime
        )
        request = pending.request
        assert request is not None
        owner.cancel(request.operation_id, reason)
        original = journal.replay()[-1]
        assert isinstance(original.record, AccountOperationRecordV1)
        assert original.record.stage == "REVOKED"
        assert original.record.reason == reason
        assert original.record.context_retirement == "UNCONFIRMED"
        assert not context_path.exists()
        assert not current_path.exists()
        before = tuple(entry.line() for entry in journal.replay())
        before_outbox = tuple(runtime._outbox)
        before_accounts = AccountBook.of(journal).digest()
        recovered = operations.AccountOperationOwner(runtime, owner.contexts)
        recovered.recover()
        after = journal.replay()
        assert tuple(entry.line() for entry in after[:-1]) == before
        assert len(after) == len(before) + 1
        latest = after[-1]
        assert isinstance(latest.record, AccountOperationRecordV1)
        assert latest.record.stage == "UNKNOWN"
        assert latest.record.reason is None
        assert latest.record.context_retirement is None
        assert latest.record.result is None
        assert latest.record.request == request
        assert latest.record.previous_operation_record_hash == original.record_hash
        assert read_entry(original.line()) == original
        assert read_entry(latest.line()) == latest
        assert recovered._pending == {}
        assert tuple(runtime._outbox) == before_outbox
        assert AccountBook.of(journal).digest() == before_accounts
        assert not context_path.exists()
        assert not current_path.exists()
        with pytest.raises(RuntimeRefusedError, match="ACCOUNT_CONTEXT_UNAVAILABLE"):
            recovered.check_provider_idle(request.provider_id)
        stable = tuple(entry.line() for entry in journal.replay())
        recovered.recover()
        assert tuple(entry.line() for entry in journal.replay()) == stable
        assert tuple(runtime._outbox) == before_outbox
        assert recovered._pending == {}


@pytest.mark.parametrize("reason", ["EFFECT_UNKNOWN", "ROOT_IO_REFUSED"])
def test_claimed_not_started_unknown_persists_debt_without_account_effects(
    reason: str, files: Path, tmp_path: Path
) -> None:
    """Real journal/classifier with declared result DATA; no native Root admission."""
    with owners(tmp_path) as (_base, clock, journal, runtime, _settings, _admin):
        owner, pending, _context, _current = lifecycle_files_data(files, clock, journal, runtime)
        request = pending.request
        assert request is not None
        assert pending.claim is not None
        value = result_data()
        for name in (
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
            value[name] = getattr(request, name)
        value.update(
            core_dispatch_claim_sha256=pending.claim.record_hash,
            disposition="UNKNOWN",
            effect="UNKNOWN",
            cleanup="NOT_STARTED",
            reason=reason,
            root_claim_id="a" * 32,
            root_claim_sha256="b" * 64,
            root_terminal_sha256="c" * 64,
            home_custody_sha256="d" * 64,
        )
        result = AccountOperationResultV1.model_validate(value)
        assert not owner.clean_terminal(result)
        before = tuple(entry.line() for entry in journal.replay())
        account_before = AccountBook.of(journal).digest()
        outbox_before = tuple(runtime._outbox)
        entry = journal.append(
            AccountOperationRecordV1.model_validate(
                {
                    **pending.last.record.body(),
                    "stage": "UNKNOWN",
                    "result": result,
                    "previous_operation_record_hash": pending.last.record_hash,
                },
                strict=True,
            )
        )
        assert read_entry(entry.line()) == entry
        # Retained lookup must refuse a still-admitted native context, even for UNKNOWN.
        with pytest.raises(RuntimeRefusedError, match="ACCOUNT_CONTEXT_UNAVAILABLE"):
            owner.history(request.operation_id, "f" * 32)
        owner.contexts.retire_operation(request, expected=pending.witness)
        assert not _context.exists()
        assert not _current.exists()
        history = owner.history(request.operation_id, "f" * 32)
        assert history.record_hash == entry.record_hash
        assert history.result == result
        assert tuple(row.line() for row in journal.replay())[:-1] == before
        assert AccountBook.of(journal).digest() == account_before
        assert tuple(runtime._outbox) == outbox_before
        assert (
            AccountBook.of(journal).remove_retry_completion(request.provider_id, request.account_id)
            is None
        )
        owner._pending.clear()  # Restart has no adopted graph, not a cleanup receipt.
        stable = tuple(row.line() for row in journal.replay())
        with pytest.raises(RuntimeRefusedError, match="ACCOUNT_CONTEXT_UNAVAILABLE"):
            owner.check_provider_idle(request.provider_id)
        assert tuple(row.line() for row in journal.replay()) == stable
        assert owner._pending == {}
