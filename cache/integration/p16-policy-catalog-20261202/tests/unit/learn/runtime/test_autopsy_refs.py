"""Specific committed P1 references; controlled AI DATA does not attest a provider call."""

import asyncio
import hashlib
import sqlite3
from typing import TYPE_CHECKING

import pytest

from tests.unit.learn.runtime.test_autopsy_native import (
    checkpoint,
    deadline,
    next_pass1,
    retained,
)
from tests.unit.learn.runtime.test_gate_runtime import owner
from tests.unit.learn.test_records import clean_facts, policy, training_example
from trader.learn.memory.autopsy_ai import AutopsyDeadlineError, AutopsyProgress
from trader.learn.memory.native_store import NativeAutopsyStore
from trader.learn.memory.refs import OriginalAutopsyStore
from trader.store.audit_db import AuditContext, AuditLog
from trader.store.repos.base import RepositoryError
from trader.store.repos.learn_training import LearnTrainingRepository
from trader.store.writer_thread import WriterThread
from trader_domain.brain_autopsy import AutopsyExampleRef
from trader_domain.learn_autopsy import (
    AutopsyJob,
    CodeVerdict,
    Pass2Request,
    admit_pass2,
)
from trader_domain.learn_records import c1_causes

if TYPE_CHECKING:
    from trader.store.connection import WriterConnection

__all__ = ["owner"]


def test_example_reference_names_only_an_original_eligible_training_row(
    owner: WriterThread,
) -> None:
    repo = LearnTrainingRepository(owner)
    assert repo.autopsy_example_ref(training_example().example_id) is None
    saved = retained(repo)
    assert repo.autopsy_example_ref(saved.example.example_id) == AutopsyExampleRef.of(saved.example)


def test_excluded_original_example_has_no_autopsy_reference(owner: WriterThread) -> None:
    repo = LearnTrainingRepository(owner)
    saved = retained(repo, exclusions=("PAPER_INCOMPLETE",))
    assert repo.autopsy_example_ref(saved.example.example_id) is None
    assert repo.autopsy_pass1_ref(saved.example.example_id, "b" * 64) is None


def test_pass1_reference_binds_specific_checkpoint_audit_not_later_global_head(
    owner: WriterThread,
) -> None:
    async def scenario() -> None:
        repo = LearnTrainingRepository(owner)
        saved = retained(repo)
        budgeted = checkpoint(saved, granted=True)
        first = next_pass1(budgeted, owner)
        assert isinstance(first.record, AutopsyJob)
        assert first.record.pass1 is not None
        pass1 = first.record.pass1
        native = NativeAutopsyStore(repo)
        refs = OriginalAutopsyStore(repo)
        await native.compare_exchange(None, budgeted, deadline_ns=deadline(owner))
        assert (
            await refs.autopsy_pass1_ref(
                saved.example.example_id, pass1.digest(), deadline_ns=deadline(owner)
            )
            is None
        )
        await native.compare_exchange(budgeted, first, deadline_ns=deadline(owner))
        reference = await refs.autopsy_pass1_ref(
            saved.example.example_id, pass1.digest(), deadline_ns=deadline(owner)
        )
        assert reference is not None
        assert reference.checkpoint_revision == 2
        assert reference.checkpoint_sha256 == hashlib.sha256(first.canonical_bytes()).hexdigest()
        assert reference.pass1_record_sha256 == pass1.digest()
        assert reference.blind_input_sha256 == first.subject.blind.digest()
        assert reference.example_sha256 == saved.example.digest()
        (specific,) = owner.call(
            lambda writer: writer.query(
                "SELECT row_hash FROM audit_log WHERE seq=?", (reference.audit_sequence,)
            )
        )
        assert reference.audit_record_hash == specific[0]
        owner.call(
            lambda writer: AuditLog(writer, owner.clock).append(
                "UNRELATED_AUTOPSY_TEST", {}, AuditContext("SYSTEM", "unit.unrelated")
            )
        )
        request = Pass2Request(
            trade_id=saved.example.identity.trade_id,
            pass1_hash=pass1.digest(),
            requested_ns=owner.clock.now_utc_ns(),
            realised_r=saved.example.outcome.net_r,
            code=CodeVerdict(
                c1=c1_causes(clean_facts(), policy()), loss_class=saved.example.outcome.loss_class
            ),
        )
        later = AutopsyProgress(subject=first.subject, record=admit_pass2(first.record, request))
        await native.compare_exchange(first, later, deadline_ns=deadline(owner))
        assert repo.autopsy_capture(saved.example.example_id) == (3, later.canonical_bytes())
        assert (
            await refs.autopsy_pass1_ref(
                saved.example.example_id, pass1.digest(), deadline_ns=deadline(owner)
            )
            == reference
        )
        assert repo.autopsy_pass1_ref(saved.example.example_id, "0" * 64) is None
        assert owner.call(lambda writer: AuditLog(writer, owner.clock).head().sequence) > (
            reference.audit_sequence
        )
        assert await refs.autopsy_example_ref(
            saved.example.example_id, deadline_ns=deadline(owner)
        ) == AutopsyExampleRef.of(saved.example)

    asyncio.run(scenario())


def test_pending_transaction_cannot_ack_even_an_existing_pass1(owner: WriterThread) -> None:
    repo = LearnTrainingRepository(owner)
    saved = retained(repo)
    before = checkpoint(saved, granted=True)
    after = next_pass1(before, owner)
    assert isinstance(after.record, AutopsyJob)
    assert after.record.pass1 is not None
    digest = after.record.pass1.digest()
    native = NativeAutopsyStore(repo)
    asyncio.run(native.compare_exchange(None, before, deadline_ns=deadline(owner)))
    asyncio.run(native.compare_exchange(before, after, deadline_ns=deadline(owner)))

    def pending(writer: "WriterConnection") -> None:
        with writer.transaction():
            with pytest.raises(RepositoryError, match="AUTOPSY_COMMITTED_STATE_REQUIRED"):
                repo.autopsy_example_ref(saved.example.example_id)
            with pytest.raises(RepositoryError, match="AUTOPSY_COMMITTED_STATE_REQUIRED"):
                repo.autopsy_pass1_ref(saved.example.example_id, digest)

    owner.call(pending)
    assert repo.autopsy_pass1_ref(saved.example.example_id, digest) is not None


def test_rolled_back_pass1_has_no_store_ack_and_original_deadline_is_unchanged(
    owner: WriterThread,
) -> None:
    repo = LearnTrainingRepository(owner)
    saved = retained(repo)
    before = checkpoint(saved, granted=True)
    after = next_pass1(before, owner)
    assert isinstance(after.record, AutopsyJob)
    assert after.record.pass1 is not None
    digest = after.record.pass1.digest()
    native = NativeAutopsyStore(repo)
    asyncio.run(native.compare_exchange(None, before, deadline_ns=deadline(owner)))
    owner.call(
        lambda writer: writer.execute(
            "CREATE TEMP TRIGGER original_pass1_rollback BEFORE INSERT ON learn_autopsy_checkpoint "
            "WHEN NEW.revision=2 BEGIN SELECT RAISE(ABORT,'original pass1 rollback'); END"
        )
    )
    try:
        with pytest.raises(sqlite3.IntegrityError, match="original pass1 rollback"):
            asyncio.run(native.compare_exchange(before, after, deadline_ns=deadline(owner)))
        assert repo.autopsy_pass1_ref(saved.example.example_id, digest) is None
    finally:
        owner.call(lambda writer: writer.execute("DROP TRIGGER original_pass1_rollback"))
    asyncio.run(native.compare_exchange(before, after, deadline_ns=deadline(owner)))
    adapter = OriginalAutopsyStore(repo)
    with pytest.raises(AutopsyDeadlineError):
        asyncio.run(adapter.autopsy_pass1_ref(saved.example.example_id, digest, deadline_ns=0))
    assert (
        asyncio.run(
            adapter.autopsy_pass1_ref(saved.example.example_id, digest, deadline_ns=deadline(owner))
        )
        is not None
    )
