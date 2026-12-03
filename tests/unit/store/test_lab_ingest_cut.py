"""Original FULL Core ingest history at an audit cut, including late completion.

Synthetic sealed trials test original receipt custody and visibility, not strategy merit.
"""

from dataclasses import replace
from pathlib import Path
from typing import NoReturn

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.lab.test_lab_ledger import delivery, jobs
from tests.unit.store.test_lab import lab_owner, outcomes
from tests.unit.store.test_lab_registration_source import with_source
from tests.unit.store.test_lab_result_document import audit_head, document
from trader.store import core_database_settings
from trader.store.audit_db import AuditContext, AuditHead, AuditLog
from trader.store.repos import lab as lab_module
from trader.store.repos.base import RepositoryError
from trader.store.repos.lab import LabRepository, RegisteredBatch
from trader.store.writer_thread import WriterThread
from trader_domain.clock import ManualClock
from trader_domain.lab_ledger import FailedTrial, GridPoint, Registration
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_records import GENESIS_HASH

__all__ = ["lab_owner"]


def another_batch() -> RegisteredBatch:
    original = with_source()
    registration = Registration(
        experiment=original.registration.experiment.model_copy(
            update={"experiment_ref": "synthetic-history-later-registration"}
        ),
        grid=(
            GridPoint(trial_ref="trial-0001", parameters_sha256="e" * 64),
            GridPoint(trial_ref="trial-0002", parameters_sha256="f" * 64),
        ),
    )
    return RegisteredBatch(
        registration=registration,
        jobs=jobs(registration),
        policy=original.policy,
        deadline_utc_ns=original.deadline_utc_ns,
    )


def no_recalculation(*_args: object, **_kwargs: object) -> NoReturn:
    pytest.fail("historical receipt read must not run present-day metrics, gates or ingest")


def test_late_completion_is_hidden_at_old_cut_and_original_receipt_survives_later_history(
    lab_owner: WriterThread,
    data_dir: Path,
    clock: ManualClock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repository = LabRepository(lab_owner)
    earlier = repository.register(with_source())
    registration_cursor = repository.recovery_boundary()
    assert registration_cursor is not None
    later = repository.register(another_batch())
    later_result = repository.ingest(later.batch_id, tuple(delivery(job) for job in later.jobs))
    old_cut = audit_head(lab_owner, clock)
    assert repository.ingest_at_cut(earlier.batch_id, through_audit=old_cut) is None
    visible = repository.ingest_at_cut(later.batch_id, through_audit=old_cut)
    assert visible is not None
    assert visible.result == later_result
    clock.advance_ns(1)
    original_utc = clock.now_utc_ns()
    original = repository.ingest(earlier.batch_id, outcomes(), result_document=document(earlier))
    original_anchor = audit_head(lab_owner, clock)
    # Enumeration is still registration order; it must not confer visibility at old_cut.
    assert repository.progress(through=registration_cursor)[0].result == original
    assert repository.ingest_at_cut(earlier.batch_id, through_audit=old_cut) is None
    receipt = repository.ingest_at_cut(earlier.batch_id, through_audit=original_anchor)
    assert receipt is not None
    assert receipt.result.canonical_bytes() == original.canonical_bytes()
    assert receipt.ingest_audit == original_anchor
    assert receipt.ingested_utc_ns == original_utc
    payload = lab_owner.call(
        lambda writer: AuditLog(writer, clock).payload(original_anchor.sequence)
    )
    assert receipt.outcomes_sha256 == payload["outcomes_sha256"]
    repository.stage(earlier.batch_id, "DONE")
    repository.stage(earlier.batch_id, "RETIRED")
    clock.advance_ns(1)
    lab_owner.call(
        lambda writer: AuditLog(writer, clock).append(
            "SYNTHETIC_UNRELATED_COMMIT",
            {"synthetic": True},
            AuditContext("SYSTEM", "test.lab-history", RiskBook.BACKTEST),
        )
    )
    latest = audit_head(lab_owner, clock)
    assert latest.sequence > original_anchor.sequence
    for name in ("core_metrics_with_pbo", "core_report", "ingest_verdict", "trial_statistics"):
        monkeypatch.setattr(lab_module, name, no_recalculation)
    assert repository.ingest_at_cut(earlier.batch_id, through_audit=latest) == receipt
    assert repository.ingest_at_cut(earlier.batch_id, through_audit=old_cut) is None
    assert audit_head(lab_owner, clock) == latest
    lab_owner.close()
    restarted = WriterThread(
        core_database_settings(data_dir, busy_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS), clock
    )
    try:
        history = LabRepository(restarted)
        assert history.ingest_at_cut(earlier.batch_id, through_audit=old_cut) is None
        assert history.ingest_at_cut(earlier.batch_id, through_audit=original_anchor) == receipt
        assert history.ingest_at_cut(earlier.batch_id, through_audit=latest) == receipt
        assert audit_head(restarted, clock) == latest
    finally:
        restarted.close()


def test_genesis_and_registered_but_uncommitted_batch_have_no_ingest_receipt(
    lab_owner: WriterThread,
    clock: ManualClock,
) -> None:
    repository = LabRepository(lab_owner)
    registered = repository.register(with_source())
    cut = audit_head(lab_owner, clock)
    assert repository.ingest_at_cut(registered.batch_id, through_audit=cut) is None
    repository.ingest(registered.batch_id, outcomes())
    assert repository.ingest_at_cut(registered.batch_id, through_audit=cut) is None
    assert GENESIS_HASH == "0000000000000000000000000000000000000000000000000000000000000000"
    assert (
        repository.ingest_at_cut(
            registered.batch_id, through_audit=AuditHead("core.db", 0, GENESIS_HASH)
        )
        is None
    )
    assert repository.ingest_at_cut("0" * 64, through_audit=cut) is None


@pytest.mark.parametrize("changed", ["hash", "future", "database", "bool_sequence"])
def test_cut_must_be_an_actual_prefix_of_this_core_audit(
    lab_owner: WriterThread,
    clock: ManualClock,
    changed: str,
) -> None:
    repository = LabRepository(lab_owner)
    registered = repository.register(with_source())
    original = repository.ingest(registered.batch_id, outcomes())
    actual = audit_head(lab_owner, clock)
    cut = {
        "hash": replace(actual, row_hash="0" * 64),
        "future": replace(actual, sequence=actual.sequence + 1),
        "database": replace(actual, database_name="paper.db"),
        "bool_sequence": replace(actual, sequence=True),
    }[changed]
    with pytest.raises(RepositoryError, match="LAB_INGEST_AUDIT_CUT_REFUSED"):
        repository.ingest_at_cut(registered.batch_id, through_audit=cut)
    assert repository.get(registered.batch_id).result == original
    assert audit_head(lab_owner, clock) == actual


def test_failed_or_aborted_batch_returns_the_original_outcome_without_metrics_replacement(
    lab_owner: WriterThread,
    clock: ManualClock,
) -> None:
    repository = LabRepository(lab_owner)
    registered = repository.register(with_source())
    terminal = tuple(
        FailedTrial(job=job, outcome="ABORTED", reason="original stop") for job in registered.jobs
    )
    original = repository.ingest(registered.batch_id, terminal)
    cut = audit_head(lab_owner, clock)
    receipt = repository.ingest_at_cut(registered.batch_id, through_audit=cut)
    assert receipt is not None
    assert receipt.result == original
    assert receipt.result.completed == 0
    assert receipt.result.failed == len(terminal)
    assert receipt.ingest_audit == cut
