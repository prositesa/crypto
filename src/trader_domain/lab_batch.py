"""The original immutable registered batch shared at the process boundary."""

from typing import Annotated, Self

from pydantic import Field, model_validator

from trader_domain.lab_ledger import MAX_GRID_POINTS, Registration, StatisticalPolicy
from trader_domain.lab_spec import JobSpec, RegistrationSource
from trader_domain.lab_vocab import LabModel, Nanoseconds


class RegisteredBatch(LabModel):
    registration: Registration
    jobs: Annotated[tuple[JobSpec, ...], Field(min_length=1, max_length=MAX_GRID_POINTS)]
    policy: StatisticalPolicy
    deadline_utc_ns: Nanoseconds
    source: RegistrationSource | None = Field(default=None, exclude_if=lambda value: value is None)

    @model_validator(mode="after")
    def _registered_context(self) -> Self:
        self.registration.require_jobs(self.jobs)
        if tuple(sorted(self.jobs, key=lambda job: job.trial_ref)) != self.jobs:
            raise ValueError("batch jobs are ordered by registered trial reference")
        if any(job.context != self.jobs[0].context for job in self.jobs):
            raise ValueError("comparative trials share data/code/models/limit set/seed context")
        return self

    @property
    def batch_id(self) -> str:
        return self.digest()
