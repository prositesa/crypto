"""Original P12 declarations consumed by the bounded finance path."""

from typing import Annotated, Literal

from pydantic import Field

from trader_domain.lab_spec import JobSpec
from trader_domain.lab_vocab import LabModel, Nanoseconds, RawDecimal, Ref, ResultContext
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
