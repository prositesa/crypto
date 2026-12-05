"""The actual lab origin is read once under the admitted caller's FULL and lease."""

from collections.abc import Callable
from pathlib import Path

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.store import test_lab as lab_fixtures
from trader.store import core_database_settings
from trader.store.audit_db import AuditLog
from trader.store.connection import WriterConnection
from trader.store.repos import lab as lab_module
from trader.store.repos.base import RepositoryError
from trader.store.repos.lab import LabRepository, LabTrialOrigin
from trader.store.writer_thread import WriterThread
from trader_domain.clock import NS_PER_MS, ManualClock
from trader_domain.lab_records import LabRecord

lab_migration = lab_fixtures.lab_migration
lab_owner = lab_fixtures.lab_owner
BYTE_ALLOCATION = 1024 * 1024
RECORD_ALLOCATION = 64


def _deadline(clock: ManualClock) -> int:
    return clock.monotonic_ns() + FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS


def _pending(
    repository: LabRepository,
    writer: WriterConnection,
    batch_id: str,
    trial_ref: str,
    deadline: int,
) -> LabTrialOrigin:
    return repository.origin_for_pending(
        writer,
        batch_id,
        trial_ref,
        max_records=RECORD_ALLOCATION,
        max_bytes=BYTE_ALLOCATION,
        deadline_ns=deadline,
    )


def test_pending_preserves_original_bytes_audit_and_caller_read_lease(
    lab_owner: WriterThread, clock: ManualClock
) -> None:
    repository, registered = LabRepository(lab_owner), lab_fixtures.batch()
    repository.register(registered)
    repository.ingest(registered.batch_id, lab_fixtures.outcomes())
    originals = tuple(
        repository.origin_for(
            registered.batch_id,
            job.trial_ref,
            max_records=RECORD_ALLOCATION,
            max_bytes=BYTE_ALLOCATION,
        )
        for job in registered.jobs
    )
    observed: list[int] = []

    def operation(writer: WriterConnection) -> tuple[LabTrialOrigin, ...]:
        with writer.transaction(), writer.read_budget(lambda: observed.append(1)):
            lease = writer._active_read_budget()
            head = AuditLog(writer, clock).head()
            result = tuple(
                _pending(repository, writer, registered.batch_id, job.trial_ref, _deadline(clock))
                for job in registered.jobs
            )
            assert writer._active_read_budget() is lease
            assert writer.transaction_active
            assert AuditLog(writer, clock).head() == head
            return result

    assert lab_owner.call(operation) == originals
    assert observed


def test_pending_never_opens_another_owner_job(
    lab_owner: WriterThread, clock: ManualClock, monkeypatch: pytest.MonkeyPatch
) -> None:
    repository, registered = LabRepository(lab_owner), lab_fixtures.batch()
    repository.register(registered)
    repository.ingest(registered.batch_id, lab_fixtures.outcomes())

    def operation(writer: WriterConnection) -> LabTrialOrigin:
        def unexpected_job(*_args: object, **_kwargs: object) -> None:
            raise AssertionError("same-FULL read attempted another owner job")

        with monkeypatch.context() as patch, writer.transaction():
            patch.setattr(lab_owner, "call", unexpected_job)
            return _pending(
                repository,
                writer,
                registered.batch_id,
                registered.jobs[0].trial_ref,
                _deadline(clock),
            )

    assert lab_owner.call(operation).outcome == lab_fixtures.outcomes()[0]


def test_pending_requires_actual_owner_transaction_and_original_deadline(
    lab_owner: WriterThread, clock: ManualClock
) -> None:
    repository, registered = LabRepository(lab_owner), lab_fixtures.batch()

    def operation(writer: WriterConnection) -> None:
        with pytest.raises(RepositoryError, match="CALLER_FULL_TRANSACTION_REQUIRED"):
            _pending(
                repository,
                writer,
                registered.batch_id,
                registered.jobs[0].trial_ref,
                _deadline(clock),
            )
        with writer.transaction(), pytest.raises(TimeoutError, match="ORIGINAL_DEADLINE_ENDED"):
            _pending(
                repository,
                writer,
                registered.batch_id,
                registered.jobs[0].trial_ref,
                clock.monotonic_ns(),
            )

    lab_owner.call(operation)


def test_deadline_after_original_record_decode_is_observed_before_return(
    lab_owner: WriterThread, clock: ManualClock, monkeypatch: pytest.MonkeyPatch
) -> None:
    repository, registered = LabRepository(lab_owner), lab_fixtures.batch()
    repository.register(registered)
    repository.ingest(registered.batch_id, lab_fixtures.outcomes())
    original = lab_module._origin_records
    deadline = _deadline(clock)

    def after_decode(
        writer: WriterConnection,
        batch_id: str,
        job_sha256: str,
        *,
        max_records: int,
        max_bytes: int,
        check_budget: Callable[[], None],
    ) -> tuple[LabRecord, ...]:
        records = original(
            writer,
            batch_id,
            job_sha256,
            max_records=max_records,
            max_bytes=max_bytes,
            check_budget=check_budget,
        )
        clock.advance_ns(FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS)
        return records

    monkeypatch.setattr(lab_module, "_origin_records", after_decode)

    def operation(writer: WriterConnection) -> None:
        with writer.transaction(), pytest.raises(TimeoutError, match="ORIGINAL_DEADLINE_ENDED"):
            _pending(
                repository, writer, registered.batch_id, registered.jobs[0].trial_ref, deadline
            )

    lab_owner.call(operation)
    assert clock.monotonic_ns() >= deadline


def test_pending_read_rolls_back_with_outer_transaction_and_survives_reopen(
    lab_owner: WriterThread, data_dir: Path, clock: ManualClock
) -> None:
    repository, registered = LabRepository(lab_owner), lab_fixtures.batch()
    repository.register(registered)
    repository.ingest(registered.batch_id, lab_fixtures.outcomes())
    original = repository.origin_for(
        registered.batch_id,
        registered.jobs[0].trial_ref,
        max_records=RECORD_ALLOCATION,
        max_bytes=BYTE_ALLOCATION,
    )

    class RollbackError(Exception):
        pass

    def operation(writer: WriterConnection) -> None:
        with writer.transaction():
            assert (
                _pending(
                    repository,
                    writer,
                    registered.batch_id,
                    registered.jobs[0].trial_ref,
                    _deadline(clock),
                )
                == original
            )
            raise RollbackError

    with pytest.raises(RollbackError):
        lab_owner.call(operation)
    lab_owner.close()
    reopened = WriterThread(
        core_database_settings(data_dir, busy_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS), clock
    )
    try:
        recovered = LabRepository(reopened)

        def read(writer: WriterConnection) -> LabTrialOrigin:
            with writer.transaction():
                return _pending(
                    recovered,
                    writer,
                    registered.batch_id,
                    registered.jobs[0].trial_ref,
                    _deadline(clock),
                )

        assert reopened.call(read) == original
    finally:
        reopened.close()
