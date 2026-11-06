"""Actual journal append/replay of separate operation stages; synthetic HUMAN data only."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from pathlib import Path

import pytest
from pydantic import ValidationError

from tests.unit.brain.test_account_operation_wire import request_data, result_data
from tests.unit.brain.test_journal import START_NS, admin, state_digest
from trader.agent.brain.accounts import AccountBook
from trader.agent.brain.journal import BrainJournal, JournalBrokenError
from trader_domain.brain_records import (
    AccountOperationRecordV1,
    AdminVerb,
    BrainAdminRecord,
    JournalEntry,
    read_entry,
)
from trader_domain.brain_wire import AccountOperationRequestV1, AccountOperationResultV1
from trader_domain.canonical_json import canonical_sha256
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
