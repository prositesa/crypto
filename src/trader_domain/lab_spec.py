"""P12 BT1 pre-registration and job identities; existing rules are referenced by hash.

No strategy/rule/parameter grammar, sampler, promotion gate or authority is defined here.
A hash references supplied evidence; it does not prove that the evidence was executed.
"""

from typing import Annotated, Self

from pydantic import Field, model_validator

from trader_domain.lab_vocab import (
    CodeVersion,
    LabModel,
    ModelVersions,
    Nanoseconds,
    Origin,
    Ref,
    ResultContext,
    Seed,
)
from trader_domain.risk_records import Sha256Hex
from trader_domain.source_document import (
    MAX_REGISTRATION_SOURCE_BYTES as MAX_REGISTRATION_SOURCE_BYTES,  # noqa: PLC0414 -- Preserve the original public import for strict consumers.
)
from trader_domain.source_document import (
    RegistrationSource as RegistrationSource,  # noqa: PLC0414 -- Re-export the one original type; no second DTO.
)


class TimeWindow(LabModel):
    start_ns: Nanoseconds
    end_ns: Nanoseconds

    @model_validator(mode="after")
    def _ordered(self) -> Self:
        if self.start_ns >= self.end_ns:
            raise ValueError("experiment window is nonempty and half open")
        return self


class ExperimentSpec(LabModel):
    experiment_ref: Ref
    hypothesis: Ref
    rule_spec_sha256: Sha256Hex
    param_spec_sha256: Sha256Hex
    grid_sha256: Sha256Hex
    universe_rule_sha256: Sha256Hex
    window: TimeWindow
    split_plan_sha256: Sha256Hex
    models: ModelVersions
    seeds: tuple[Seed, ...]
    success_keys: tuple[Ref, ...]
    origin: Origin

    @model_validator(mode="after")
    def _preregistered_values(self) -> Self:
        if not self.seeds or tuple(sorted(dict.fromkeys(self.seeds))) != self.seeds:
            raise ValueError("pre-registered seeds occur once in numeric order")
        if (
            not self.success_keys
            or tuple(sorted(dict.fromkeys(self.success_keys))) != self.success_keys
        ):
            raise ValueError("pre-registered success keys occur once in lexical order")
        return self


class JobSpec(LabModel):
    experiment: ExperimentSpec
    trial_ref: Ref
    parameters_sha256: Sha256Hex
    shard: Annotated[Nanoseconds, Field(ge=0)]
    context: ResultContext

    @model_validator(mode="after")
    def _experiment_binding(self) -> Self:
        if (
            self.context.models != self.experiment.models
            or self.context.seed not in self.experiment.seeds
        ):
            raise ValueError("job model versions and seed match its pre-registration")
        return self


class RunManifest(LabModel):
    job_sha256: Sha256Hex
    data_manifest_hash: Sha256Hex
    code_version: CodeVersion
    models: ModelVersions
    seeds: tuple[Seed, ...]

    @classmethod
    def for_job(cls, job: JobSpec) -> Self:
        """Bind actual explicit caller inputs; never synthesize a host/source version."""
        return cls(
            job_sha256=job.digest(),
            data_manifest_hash=job.context.data_manifest_hash,
            code_version=job.context.code_version,
            models=job.context.models,
            seeds=(job.context.seed,),
        )

    def require_job(self, job: JobSpec) -> None:
        if self != RunManifest.for_job(job):
            raise ValueError("run manifest must match the exact job/data/code/model/seed inputs")
