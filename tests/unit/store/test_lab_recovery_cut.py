"""A captured Core history range survives later registrations and Store restart."""

from dataclasses import replace
from pathlib import Path

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.store.test_lab import lab_owner, outcomes
from tests.unit.store.test_lab_ingest_cut import another_batch
from tests.unit.store.test_lab_registration_source import with_source
from tests.unit.store.test_lab_result_document import audit_head
from trader.store import core_database_settings
from trader.store.audit_db import AuditContext, AuditHead, AuditLog
from trader.store.repos.base import RepositoryError
from trader.store.repos.lab import LabRepository
from trader.store.writer_thread import WriterThread
from trader_domain.clock import ManualClock
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_records import GENESIS_HASH

__all__ = ["lab_owner"]


def test_empty_registration_prefix_stays_empty_after_later_registration(
    lab_owner: WriterThread, clock: ManualClock
) -> None:
    assert GENESIS_HASH == "0000000000000000000000000000000000000000000000000000000000000000"
    repository = LabRepository(lab_owner)
    cut = audit_head(lab_owner, clock)
    assert repository.recovery_boundary_at_cut(through_audit=cut) is None
    registered = repository.register(with_source())
    current = repository.recovery_boundary()
    assert current is not None
    assert current.batch_id == registered.batch_id
    assert repository.recovery_boundary_at_cut(through_audit=cut) is None
    assert (
        repository.recovery_boundary_at_cut(through_audit=AuditHead("core.db", 0, GENESIS_HASH))
        is None
    )


def test_old_finite_history_range_ignores_future_registration_and_survives_reopen(
    lab_owner: WriterThread, data_dir: Path, clock: ManualClock
) -> None:
    repository = LabRepository(lab_owner)
    registered = repository.register(with_source())
    repository.ingest(registered.batch_id, outcomes())
    lab_owner.call(
        lambda writer: AuditLog(writer, clock).append(
            "SYNTHETIC_UNRELATED_HISTORY_COMMIT",
            {"synthetic": True},
            AuditContext("SYSTEM", "test.lab-cut", RiskBook.BACKTEST),
        )
    )
    cut = audit_head(lab_owner, clock)
    boundary = repository.recovery_boundary_at_cut(through_audit=cut)
    assert boundary is not None
    assert boundary.batch_id == registered.batch_id
    assert boundary.audit_sequence < cut.sequence
    page = repository.progress(through=boundary, limit=1)
    assert len(page) == 1
    assert page[0].batch.batch_id == registered.batch_id
    assert repository.progress(after=page[0].cursor, through=boundary, limit=1) == ()
    future = repository.register(another_batch())
    latest = audit_head(lab_owner, clock)
    current = repository.recovery_boundary()
    assert current is not None
    assert current.batch_id == future.batch_id
    assert current.audit_sequence > cut.sequence
    assert repository.recovery_boundary_at_cut(through_audit=latest) == current
    assert repository.recovery_boundary_at_cut(through_audit=cut) == boundary
    assert repository.progress(through=boundary, limit=1) == page
    assert repository.progress(after=page[0].cursor, through=boundary, limit=1) == ()
    assert audit_head(lab_owner, clock) == latest
    lab_owner.close()
    restarted = WriterThread(
        core_database_settings(data_dir, busy_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS), clock
    )
    try:
        restored = LabRepository(restarted)
        assert restored.recovery_boundary_at_cut(through_audit=cut) == boundary
        assert restored.recovery_boundary_at_cut(through_audit=latest) == current
        assert restored.progress(through=boundary, limit=1) == page
        assert restored.progress(after=page[0].cursor, through=boundary, limit=1) == ()
        assert audit_head(restarted, clock) == latest
    finally:
        restarted.close()


@pytest.mark.parametrize("changed", ["hash", "future", "database", "bool_sequence"])
def test_registration_cut_requires_the_original_core_audit_prefix(
    lab_owner: WriterThread, clock: ManualClock, changed: str
) -> None:
    repository = LabRepository(lab_owner)
    repository.register(with_source())
    actual = audit_head(lab_owner, clock)
    cut = {
        "hash": replace(actual, row_hash="0" * 64),
        "future": replace(actual, sequence=actual.sequence + 1),
        "database": replace(actual, database_name="paper.db"),
        "bool_sequence": replace(actual, sequence=True),
    }[changed]
    with pytest.raises(RepositoryError, match="LAB_INGEST_AUDIT_CUT_REFUSED"):
        repository.recovery_boundary_at_cut(through_audit=cut)
    assert (
        repository.recovery_boundary_at_cut(through_audit=actual) == repository.recovery_boundary()
    )
    assert audit_head(lab_owner, clock) == actual
