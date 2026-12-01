"""BT1 strict result rows and literal/independent-process RunSeal witnesses."""

import os
import sys
from decimal import Decimal, localcontext
from typing import Any

import pytest
from pydantic import ValidationError

from tests.support.owned_subprocess import run_owned
from tests.unit.lab import HASH_A, KEY, make_context, make_job, make_report
from trader_domain.lab_records import (
    BacktestTradeRecord,
    ExperimentRecord,
    FillAuditRecord,
    ReportMetric,
    ReportRecord,
    RunSeal,
    TrialRecord,
    parse_record,
)
from trader_domain.lab_spec import RunManifest

# Computed from the fixture's literal canonical JSON using stdlib only, outside product imports.
SEAL_GOLDEN = "f4d32df257f99d4fe1fb3316ca2b89c50643f84f09abb7e554209480f971493f"


def test_all_result_records_round_trip_and_preserve_exact_decimal_text() -> None:
    job = make_job()
    common: dict[str, Any] = {
        "experiment_ref": job.experiment.experiment_ref,
        "trial_ref": job.trial_ref,
        "sequence": 0,
        "context": job.context,
    }
    records = (
        ExperimentRecord(**common, spec_sha256=job.experiment.digest()),
        TrialRecord(**common, job_sha256=job.digest(), outcome="COMPLETED"),
        BacktestTradeRecord(
            **common,
            trade_ref="trade-1",
            key=KEY,
            entry_ns=10,
            exit_ns=20,
            quantity=Decimal("0.1"),
            entry_price=Decimal("100.01"),
            exit_price=Decimal("101.23"),
            gross_pnl_usd=Decimal("0.122"),
            fee_usd=Decimal("0.01"),
            funding_usd=Decimal("0.001"),
            net_pnl_usd=Decimal("0.111"),
        ),
        FillAuditRecord(
            **common,
            trade_ref="trade-1",
            order_ref="order-1",
            key=KEY,
            match_ns=10,
            price=Decimal("100.01"),
            quantity=Decimal("0.1"),
            fill_path="T0-first-next-bar",
            source_event_ref="bar-2",
        ),
        make_report(),
    )
    for record in records:
        assert type(record).from_bytes(record.canonical_bytes()) == record
        assert parse_record(record.canonical_bytes()) == record
        record.require_job(job)
    assert b'"entry_price":"100.01"' in records[2].canonical_bytes()


def test_seal_has_a_literal_golden_and_round_trips() -> None:
    job = make_job()
    seal = RunSeal.build(job, RunManifest.for_job(job), (make_report(),))
    assert seal.sha256 == SEAL_GOLDEN
    assert seal.record_count == 1
    assert RunSeal.from_bytes(seal.canonical_bytes()) == seal
    assert seal.verify(job, RunManifest.for_job(job), (make_report(),))


@pytest.mark.parametrize("seed", ["0", "1", "4242"])
def test_seal_is_invariant_under_python_hash_seed_in_isolated_process(seed: str) -> None:
    job = make_job()
    code = (
        "from trader_domain.lab_spec import JobSpec,RunManifest; "
        "from trader_domain.lab_records import ReportRecord,RunSeal; import sys; "
        "j=JobSpec.from_bytes(sys.argv[1].encode()); "
        "r=ReportRecord.from_bytes(sys.argv[2].encode()); "
        "print(RunSeal.build(j,RunManifest.for_job(j),(r,)).sha256)"
    )
    compile(code, "<isolated-codec>", "exec")
    run = run_owned(
        [
            sys.executable,
            "-I",
            "-c",
            code,
            job.canonical_bytes().decode("ascii"),
            make_report().canonical_bytes().decode("ascii"),
        ],
        encoding="utf-8",
        env={**os.environ, "PYTHONHASHSEED": seed},
    )
    run.check_returncode()
    assert run.stdout.strip() == SEAL_GOLDEN


def test_field_insertion_order_and_ambient_decimal_precision_cannot_change_seal() -> None:
    job = make_job()
    reversed_fields = ReportRecord.model_validate(
        dict(reversed(tuple(make_report().model_dump().items())))
    )
    with localcontext() as context:
        context.prec = 3
        seal = RunSeal.build(job, RunManifest.for_job(job), (reversed_fields,))
    assert seal.sha256 == SEAL_GOLDEN


@pytest.mark.parametrize(
    "changes",
    [
        {"trial_ref": "foreign"},
        {"experiment_ref": "foreign"},
        {"context": make_context().model_copy(update={"data_manifest_hash": "b" * 64})},
    ],
)
def test_seal_rejects_foreign_rows_instead_of_pooling_results(changes: dict[str, Any]) -> None:
    job = make_job()
    record = ReportRecord.model_validate({**make_report().model_dump(), **changes})
    with pytest.raises(ValueError, match="exact job"):
        RunSeal.build(job, RunManifest.for_job(job), (record,))


def test_record_order_and_duplicate_sequence_are_not_implicitly_repaired() -> None:
    job = make_job()
    first = make_report()
    second = ReportRecord.model_validate({**first.model_dump(), "sequence": 1})
    with pytest.raises(ValueError, match="sequence"):
        RunSeal.build(job, RunManifest.for_job(job), (second, first))
    with pytest.raises(ValueError, match="sequence"):
        RunSeal.build(job, RunManifest.for_job(job), (first, first))
    assert RunSeal.build(job, RunManifest.for_job(job), (first, second)).record_count == 2


def test_changed_record_value_changes_seal_and_null_metric_stays_unknown() -> None:
    job = make_job()
    old = RunSeal.build(job, RunManifest.for_job(job), (make_report(),))
    changed = ReportRecord.model_validate(
        {**make_report().model_dump(), "metrics": (ReportMetric(name="expectancy_r", value=None),)}
    )
    assert changed.metrics[0].value is None
    assert not old.verify(job, RunManifest.for_job(job), (changed,))


@pytest.mark.parametrize("value", [0.125, True, Decimal("NaN"), Decimal("Infinity")])
def test_financial_and_statistical_values_never_coerce_float_or_nonfinite(value: Any) -> None:
    with pytest.raises(ValidationError):
        ReportMetric(name="expectancy_r", value=value)


def test_derived_metric_precision_is_preserved_without_an_invented_financial_bound() -> None:
    number = Decimal("0.12345678901234567890123456789012345678901234567890")
    report = ReportRecord.model_validate(
        {
            **make_report().model_dump(),
            "metrics": (ReportMetric(name="expectancy_r", value=number),),
        }
    )
    assert ReportRecord.from_bytes(report.canonical_bytes()).metrics[0].value == number
    assert b"1234567890123456789012345678901234567890123456789" in report.canonical_bytes()


def test_wrong_registered_job_hash_cannot_be_sealed_as_an_experiment_or_trial() -> None:
    job = make_job()
    common: dict[str, Any] = {
        "experiment_ref": job.experiment.experiment_ref,
        "trial_ref": job.trial_ref,
        "sequence": 0,
        "context": job.context,
    }
    for record in (
        ExperimentRecord(**common, spec_sha256=HASH_A),
        TrialRecord(**common, job_sha256=HASH_A, outcome="COMPLETED"),
    ):
        with pytest.raises(ValueError, match=r"pre-registration|exact job"):
            RunSeal.build(job, RunManifest.for_job(job), (record,))


def test_native_float_corruption_cannot_be_serialized_as_exact_metric() -> None:
    corrupt: dict[str, Any] = {"name": "expectancy_r", "value": 0.125}
    broken = make_report().model_copy(
        update={"metrics": (ReportMetric.model_construct(**corrupt),)}
    )
    with pytest.raises((ValueError, TypeError), match=r"serializ|float|expected"):
        broken.canonical_bytes()


def test_seal_format_version_is_exact_integer_one() -> None:
    job = make_job()
    seal = RunSeal.build(job, RunManifest.for_job(job), (make_report(),))
    with pytest.raises(ValidationError):
        RunSeal.model_validate({**seal.model_dump(), "format_version": True})


@pytest.mark.parametrize(
    ("number", "reason"),
    [
        (Decimal("1e5000"), "finite number"),
        (Decimal("1e-5000"), "allocation bound"),
        (Decimal("1." + "2" * 5000), "allocation bound"),
    ],
)
def test_huge_derived_decimal_text_rejects_before_format_allocation(
    number: Decimal, reason: str
) -> None:
    with pytest.raises(ValidationError, match=reason):
        ReportMetric(name="expectancy_r", value=number)
    corrupt: dict[str, Any] = {"name": "expectancy_r", "value": number}
    broken = make_report().model_copy(
        update={"metrics": (ReportMetric.model_construct(**corrupt),)}
    )
    with pytest.raises(ValidationError, match=reason):
        broken.canonical_bytes()


def test_record_union_rejects_unknown_kind_instead_of_generic_success() -> None:
    data = make_report().canonical_bytes().replace(b'"REPORT"', b'"UNKNOWN_RECORD"')
    with pytest.raises(ValidationError, match="union_tag_invalid"):
        parse_record(data)
