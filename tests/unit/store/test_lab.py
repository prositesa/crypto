"""BT8 actual FULL Store transactions, restart recovery and durable-before-spool ordering."""

from asyncio import CancelledError
from collections.abc import Iterator
from pathlib import Path

import pytest

from tests.unit.lab.test_lab_ledger import delivery, jobs, policy, registration
from trader.learn.lab.jobs import LabCoordinator
from trader.store import core_database_settings
from trader.store import migrate as migrate_module
from trader.store.audit_db import AuditLog
from trader.store.repos.base import RepositoryConflictError, RepositoryError
from trader.store.repos.lab import LabRepository, RegisteredBatch
from trader.store.writer_thread import WriterThread
from trader_domain.clock import ManualClock
from trader_domain.lab_ledger import FailedTrial, ResearchImport, TrialDelivery, trial_key


@pytest.fixture(autouse=True)
def lab_migration(monkeypatch: pytest.MonkeyPatch) -> None:
    # Root integrates this bounded registry row on the carrier; keep the source lease untouched.
    prior = migrate_module._MIGRATIONS["core.db"]
    if not any(name == "0006_lab.sql" for _, name in prior):
        monkeypatch.setitem(migrate_module._MIGRATIONS, "core.db", (*prior, (6, "0006_lab.sql")))


@pytest.fixture
def lab_owner(data_dir: Path, clock: ManualClock) -> Iterator[WriterThread]:
    owner = WriterThread(core_database_settings(data_dir, busy_timeout_ms=500), clock)
    try:
        yield owner
    finally:
        owner.close()


def batch() -> RegisteredBatch:
    return RegisteredBatch(
        registration=registration(),
        jobs=jobs(),
        policy=policy(),
        deadline_utc_ns=9_000_000_000_000_000_000,
    )


class Spool:
    def __init__(self, repo: LabRepository) -> None:
        self.repo = repo
        self.published: list[str] = []
        self.retired: list[str] = []
        self.refuse_retirement = False

    def stage(self, registered: RegisteredBatch) -> None:
        # Observe the actual committed database before the first file write is possible.
        assert any(p.batch == registered for p in self.repo.progress())
        if registered.batch_id not in self.published:
            self.published.append(registered.batch_id)

    def retire(self, batch_id: str) -> None:
        assert any(
            p.result is not None for p in self.repo.progress() if p.batch.batch_id == batch_id
        )
        if self.refuse_retirement:
            raise OSError("synthetic spool retirement failure")
        if batch_id not in self.retired:
            self.retired.append(batch_id)


def outcomes() -> tuple[TrialDelivery | FailedTrial, ...]:
    first, second = jobs()
    return (delivery(first), FailedTrial(job=second, outcome="FAILED", reason="synthetic failure"))


def test_preregistration_commits_before_spooling_and_has_no_update_delete_api(
    lab_owner: WriterThread,
) -> None:
    repo = LabRepository(lab_owner)
    spool = Spool(repo)
    coordinator = LabCoordinator(repo, spool)
    registered = coordinator.start(batch())
    assert spool.published == [registered.batch_id]
    assert repo.progress()[0].stages == ("SPOOLED",)
    assert not hasattr(repo, "update")
    assert not hasattr(repo, "delete")
    assert repo.register(batch()) == registered
    assert len(repo.progress()) == 1
    wrong = batch().registration.model_copy(
        update={
            "experiment": batch().registration.experiment.model_copy(
                update={"hypothesis": "changed hypothesis"}
            )
        }
    )
    bad = RegisteredBatch(
        registration=wrong,
        jobs=jobs(wrong),
        policy=policy(),
        deadline_utc_ns=batch().deadline_utc_ns,
    )
    with pytest.raises(RepositoryConflictError, match="REGISTRATION_ID_CONFLICT"):
        repo.register(bad)


def test_inside_transaction_failure_rolls_back_result_audit_trials_then_restart_sees_nothing(
    lab_owner: WriterThread,
    data_dir: Path,
    clock: ManualClock,
) -> None:
    repo = LabRepository(lab_owner)
    registered = repo.register(batch())
    before_audit = lab_owner.call(lambda writer: AuditLog(writer, clock).head())

    def fail() -> None:
        raise RuntimeError("synthetic ingest rollback")

    with pytest.raises(RuntimeError, match="ingest rollback"):
        repo.ingest(registered.batch_id, outcomes(), before_commit=fail)
    assert repo.trial_keys() == ()
    assert repo.progress()[0].result is None
    assert lab_owner.call(lambda writer: AuditLog(writer, clock).head()) == before_audit
    lab_owner.close()
    restarted = WriterThread(core_database_settings(data_dir, busy_timeout_ms=500), clock)
    try:
        recovered = LabRepository(restarted)
        assert recovered.trial_keys() == ()
        assert recovered.progress()[0].result is None
        assert recovered.ingest(registered.batch_id, outcomes()).global_trial_count == 2
    finally:
        restarted.close()


def test_after_commit_failure_before_done_and_retirement_recovers_once(
    lab_owner: WriterThread,
    data_dir: Path,
    clock: ManualClock,
) -> None:
    repo = LabRepository(lab_owner)
    spool = Spool(repo)
    coordinator = LabCoordinator(repo, spool)
    registered = coordinator.start(batch())

    def fail() -> None:
        raise RuntimeError("synthetic post-commit crash")

    with pytest.raises(RuntimeError, match="post-commit crash"):
        coordinator.finish(registered.batch_id, outcomes(), after_commit=fail)
    committed = repo.progress()[0].result
    assert committed is not None
    assert committed.global_trial_count == 2
    assert repo.progress()[0].stages == ("SPOOLED",)
    assert spool.retired == []
    lab_owner.close()
    restarted = WriterThread(core_database_settings(data_dir, busy_timeout_ms=500), clock)
    try:
        recovered = LabRepository(restarted)
        fresh_spool = Spool(recovered)
        current = LabCoordinator(recovered, fresh_spool)
        assert current.recover() == (committed,)
        assert fresh_spool.retired == [registered.batch_id]
        assert recovered.progress()[0].stages == ("SPOOLED", "DONE", "RETIRED")
        audit = restarted.call(lambda writer: AuditLog(writer, clock).head())
        assert recovered.ingest(registered.batch_id, outcomes()) == committed
        assert current.recover() == ()
        assert restarted.call(lambda writer: AuditLog(writer, clock).head()) == audit
        assert len(recovered.trial_keys()) == 2
    finally:
        restarted.close()


def test_unregistered_missing_grid_and_changed_committed_output_are_refused(
    lab_owner: WriterThread,
) -> None:
    repo = LabRepository(lab_owner)
    with pytest.raises(RepositoryError, match="UNREGISTERED_BATCH"):
        repo.ingest("a" * 64, outcomes())
    registered = repo.register(batch())
    with pytest.raises(ValueError, match="exact registered grid"):
        repo.ingest(registered.batch_id, (outcomes()[0],))
    assert repo.trial_keys() == ()
    repo.ingest(registered.batch_id, outcomes())
    first, second = jobs()
    with pytest.raises(RepositoryConflictError, match="COMMITTED_OUTCOME_CONFLICT"):
        repo.ingest(
            registered.batch_id,
            (
                delivery(first),
                FailedTrial(job=second, outcome="ABORTED", reason="different terminal"),
            ),
        )


def test_retirement_failure_keeps_done_result_and_retry_is_idempotent(
    lab_owner: WriterThread,
) -> None:
    repo = LabRepository(lab_owner)
    spool = Spool(repo)
    coordinator = LabCoordinator(repo, spool)
    registered = coordinator.start(batch())
    spool.refuse_retirement = True
    with pytest.raises(OSError, match="retirement failure"):
        coordinator.finish(registered.batch_id, outcomes())
    progress = repo.progress()[0]
    assert progress.result is not None
    assert progress.stages == ("SPOOLED", "DONE")
    spool.refuse_retirement = False
    assert coordinator.recover() == (progress.result,)
    assert repo.progress()[0].stages[-1] == "RETIRED"


def test_research_and_failed_trials_are_in_full_durable_n(lab_owner: WriterThread) -> None:
    repo = LabRepository(lab_owner)
    first, _ = jobs()
    for index in range(3):
        imported = ResearchImport(
            trial=trial_key(first).model_copy(update={"parameters_sha256": f"{index:064x}"}),
            research_ref=f"research-{index}",
            evidence_sha256="a" * 64,
        )
        assert repo.import_research(imported) == index + 1
        assert repo.import_research(imported) == index + 1
    registered = repo.register(batch())
    result = repo.ingest(registered.batch_id, outcomes())
    assert result.global_trial_count == 5
    assert all(metric.family_trials == 5 for metric in result.metrics)
    assert result.metrics[1].dsr_global is None
    assert len(repo.trial_keys()) == 5


def test_cancel_after_commit_keeps_result_and_finishes_owned_cleanup(
    lab_owner: WriterThread,
) -> None:
    repo = LabRepository(lab_owner)
    spool = Spool(repo)
    coordinator = LabCoordinator(repo, spool)
    registered = coordinator.start(batch())

    def cancel() -> None:
        raise CancelledError

    with pytest.raises(CancelledError):
        coordinator.finish(registered.batch_id, outcomes(), after_commit=cancel)
    progress = repo.get(registered.batch_id)
    assert progress.result is not None
    assert progress.stages[-1] == "RETIRED"
    assert spool.retired == [registered.batch_id]
    previous = list(spool.published)
    coordinator.start(batch())
    assert spool.published == previous
