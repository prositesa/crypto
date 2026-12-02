"""P12 BT1 exact canonical result rows and streaming RunSeal v1 (pure L0).

The seal covers the job, declared data/code/model/seeds and ordered result lines, not host
completion times. It is reproducibility/integrity data, not an authenticated delivery proof.
Money uses the existing ExactDecimal/decimal_text canonical path; no float statistics.
"""

import hashlib
from collections.abc import Iterable
from typing import Annotated, Literal, Self

from pydantic import Field, StrictInt, TypeAdapter, model_validator

from trader_domain.canonical_json import loads_strict
from trader_domain.lab_financial_document import LabFinancialEpisodeDocument
from trader_domain.lab_spec import JobSpec, RunManifest
from trader_domain.lab_vocab import (
    LabModel,
    Nanoseconds,
    RawDecimal,
    RecordDecimal,
    Ref,
    ResultContext,
)
from trader_domain.risk_records import Sha256Hex
from trader_domain.venues import InstrumentKey


class _ResultRecord(LabModel):
    experiment_ref: Ref
    trial_ref: Ref
    sequence: Nanoseconds
    context: ResultContext

    def require_job(self, job: JobSpec) -> None:
        if (
            self.experiment_ref != job.experiment.experiment_ref
            or self.trial_ref != job.trial_ref
            or self.context != job.context
        ):
            raise ValueError("result row belongs to the exact job and S8 input context")


class ExperimentRecord(_ResultRecord):
    kind: Literal["EXPERIMENT"] = "EXPERIMENT"
    spec_sha256: Sha256Hex

    def require_job(self, job: JobSpec) -> None:
        super().require_job(job)
        if self.spec_sha256 != job.experiment.digest():
            raise ValueError("experiment record references its actual pre-registration")


class TrialRecord(_ResultRecord):
    kind: Literal["TRIAL"] = "TRIAL"
    job_sha256: Sha256Hex
    outcome: Literal["COMPLETED", "INSUFFICIENT_DATA", "REJECTED"]

    def require_job(self, job: JobSpec) -> None:
        super().require_job(job)
        if self.job_sha256 != job.digest():
            raise ValueError("trial record references its exact job")


class BacktestTradeRecord(_ResultRecord):
    kind: Literal["BACKTEST_TRADE"] = "BACKTEST_TRADE"
    trade_ref: Ref
    key: InstrumentKey
    entry_ns: Nanoseconds
    exit_ns: Nanoseconds
    quantity: Annotated[RawDecimal, Field(gt=0)]
    entry_price: Annotated[RawDecimal, Field(gt=0)]
    exit_price: Annotated[RawDecimal, Field(gt=0)]
    gross_pnl_usd: RecordDecimal
    fee_usd: RecordDecimal
    funding_usd: RecordDecimal
    net_pnl_usd: RecordDecimal

    @model_validator(mode="after")
    def _trade_interval(self) -> Self:
        InstrumentKey(self.key.segment, self.key.symbol)
        if self.entry_ns > self.exit_ns:
            raise ValueError("a backtest trade cannot exit before entry")
        return self


class ReportMetric(LabModel):
    name: Ref
    value: RecordDecimal | None


class ReportRecord(_ResultRecord):
    kind: Literal["REPORT"] = "REPORT"
    trade_count: Nanoseconds
    metrics: tuple[ReportMetric, ...]

    @model_validator(mode="after")
    def _metric_identity(self) -> Self:
        names = tuple(metric.name for metric in self.metrics)
        if tuple(sorted(dict.fromkeys(names))) != names:
            raise ValueError("report metrics are distinct and ordered by name; missing stays null")
        return self


class FillAuditRecord(_ResultRecord):
    kind: Literal["FILL_AUDIT"] = "FILL_AUDIT"
    trade_ref: Ref
    order_ref: Ref
    key: InstrumentKey
    match_ns: Nanoseconds
    price: Annotated[RawDecimal, Field(gt=0)]
    quantity: Annotated[RawDecimal, Field(gt=0)]
    fill_path: Ref
    source_event_ref: Ref


class FinancialEpisodeRecord(_ResultRecord):
    """Original closed-episode DATA on the existing seal; no report/trade authority."""

    kind: Literal["FINANCIAL_EPISODE"] = "FINANCIAL_EPISODE"
    document: LabFinancialEpisodeDocument

    def require_job(self, job: JobSpec) -> None:
        super().require_job(job)
        if self.document.job != job:
            raise ValueError("financial episode document belongs to the exact sealed job")


type LabRecord = (
    ExperimentRecord
    | TrialRecord
    | BacktestTradeRecord
    | ReportRecord
    | FillAuditRecord
    | FinancialEpisodeRecord
)


class RunSeal(LabModel):
    format_version: Annotated[StrictInt, Field(ge=1, le=1)] = 1
    job_sha256: Sha256Hex
    sha256: Sha256Hex
    record_count: Nanoseconds

    @classmethod
    def build(cls, job: JobSpec, manifest: RunManifest, records: Iterable[LabRecord]) -> Self:
        manifest.require_job(job)
        digest = hashlib.sha256(b"lab-runseal-v1\n")
        digest.update(job.canonical_bytes() + b"\n")
        digest.update(manifest.canonical_bytes() + b"\n")
        count = 0
        previous = -1
        for record in records:
            record.require_job(job)
            if record.sequence <= previous:
                raise ValueError("sealed result rows have distinct increasing sequence numbers")
            digest.update(record.canonical_bytes() + b"\n")
            previous = record.sequence
            count += 1
        return cls(job_sha256=job.digest(), sha256=digest.hexdigest(), record_count=count)

    def verify(self, job: JobSpec, manifest: RunManifest, records: Iterable[LabRecord]) -> bool:
        return self == RunSeal.build(job, manifest, records)


_RECORD_ADAPTER: TypeAdapter[LabRecord] = TypeAdapter(
    Annotated[LabRecord, Field(discriminator="kind")]
)


def parse_record(data: bytes) -> LabRecord:
    """Decode explicit record kinds; no fallback to a successful/generic row."""
    loads_strict(data)
    return _RECORD_ADAPTER.validate_json(data, strict=True)
