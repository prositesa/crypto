"""Original financial DATA survives FULL ingestion and reopening, without gate scores.

The market/registration inputs are synthetic. Native entry, funding, exit and
cash/R come from the existing public-finance fixture. The explicit trial stays
INSUFFICIENT_DATA; this control supplies no eligible strategy-result producer.
"""

from pathlib import Path

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.lab.test_financial_document import references
from tests.unit.lab.test_lab_ledger import policy
from tests.unit.lab.test_reference_lifecycle import closed_source
from tests.unit.store.test_lab import batch
from trader.store import core_database_settings
from trader.store.repos.lab import LabRepository, RegisteredBatch
from trader.store.writer_thread import WriterThread
from trader_domain.clock import ManualClock
from trader_domain.lab_ledger import GridPoint, Registration, TrialDelivery
from trader_domain.lab_records import (
    FinancialEpisodeRecord,
    LabRecord,
    ReportRecord,
    RunSeal,
    TrialRecord,
)
from trader_domain.lab_spec import RunManifest
from trader_domain.latency_model import Profile
from trader_lab.financial_document import financial_episode_document, financial_episode_record
from trader_lab.lifecycle import bind_reference_closure_candidate, reference_lifecycle_prefix

ORIGIN_BYTES = 1024 * 1024


def test_original_financial_records_survive_full_retirement_marker_and_store_reopen(
    data_dir: Path, clock: ManualClock
) -> None:
    job, instrument, snapshots = closed_source()
    registered = RegisteredBatch(
        registration=Registration(
            experiment=job.experiment,
            grid=(GridPoint(trial_ref=job.trial_ref, parameters_sha256=job.parameters_sha256),),
        ),
        jobs=(job,),
        policy=policy(),
        deadline_utc_ns=batch().deadline_utc_ns,
    )
    documents = []
    for snapshot in snapshots:
        prefix = reference_lifecycle_prefix(snapshot)
        assert not prefix.issues
        for source in prefix.closed:
            closure = bind_reference_closure_candidate(
                source,
                snapshot,
                job=job,
                batch_id=registered.batch_id,
                instrument=instrument,
            )
            assert closure is not None
            documents.append(financial_episode_document(job, closure, snapshot, references()))
    assert documents
    trial = TrialRecord(
        experiment_ref=job.experiment.experiment_ref,
        trial_ref=job.trial_ref,
        context=job.context,
        sequence=0,
        job_sha256=job.digest(),
        outcome="INSUFFICIENT_DATA",
    )
    report = ReportRecord(
        experiment_ref=job.experiment.experiment_ref,
        trial_ref=job.trial_ref,
        context=job.context,
        sequence=1,
        trade_count=sum(document.profile is Profile.STRESS for document in documents),
        metrics=(),
    )
    financial = tuple(
        financial_episode_record(document, sequence=index)
        for index, document in enumerate(documents, start=2)
    )
    records: tuple[LabRecord, ...] = (trial, report, *financial)
    manifest = RunManifest.for_job(job)
    delivery = TrialDelivery(
        job=job,
        manifest=manifest,
        records=records,
        seal=RunSeal.build(job, manifest, records),
    )
    settings = core_database_settings(data_dir, busy_timeout_ms=FUNCTIONAL_JOURNAL_WAIT_MS)
    owner = WriterThread(settings, clock)
    try:
        repository = LabRepository(owner)
        repository.register(registered)
        result = repository.ingest(registered.batch_id, (delivery,))
        assert all(metric.dsr_global is None and metric.pbo is None for metric in result.metrics)
        repository.stage(registered.batch_id, "DONE")
        repository.stage(registered.batch_id, "RETIRED")
        original = repository.origin_for(
            registered.batch_id,
            job.trial_ref,
            max_records=32,
            max_bytes=ORIGIN_BYTES,
        )
    finally:
        owner.close()

    reopened = WriterThread(settings, clock)
    try:
        repository = LabRepository(reopened)
        restored = repository.origin_for(
            registered.batch_id,
            job.trial_ref,
            max_records=32,
            max_bytes=ORIGIN_BYTES,
        )
        assert restored == original
        assert isinstance(restored.outcome, TrialDelivery)
        assert restored.outcome.seal == delivery.seal
        assert restored.outcome.seal.verify(job, manifest, restored.outcome.records)
        retained = tuple(
            record
            for record in restored.outcome.records
            if isinstance(record, FinancialEpisodeRecord)
        )
        assert tuple(record.canonical_bytes() for record in retained) == tuple(
            record.canonical_bytes() for record in financial
        )
        assert all(record.document.batch_id == registered.batch_id for record in retained)
        assert restored.outcome.records[0] == trial
        assert restored.outcome.records[1] == report
        assert repository.get(registered.batch_id).result == result
        receipt = repository.ingest_at_cut(registered.batch_id, through_audit=restored.ingest_audit)
        assert receipt is not None
        assert receipt.result == result
        assert receipt.ingest_audit == restored.ingest_audit
    finally:
        reopened.close()
