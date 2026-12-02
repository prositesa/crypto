"""P12 BT1 pre-registration and job identities; existing rules are referenced by hash.

No strategy/rule/parameter grammar, sampler, promotion gate or authority is defined here.
A hash references supplied evidence; it does not prove that the evidence was executed.
"""

import hashlib
from typing import Annotated, Self

from pydantic import Field, StrictStr, model_validator

from trader_domain.canonical_json import canonical_bytes, loads_strict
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

MAX_REGISTRATION_SOURCE_BYTES = 1_048_576
"""Allocation bound for an original registration document, independent of its schema."""


class RegistrationSource(LabModel):
    """Original canonical source retained with a batch; the hash is a corruption reference."""

    kind: Ref
    ref: Ref
    document_json: Annotated[
        StrictStr, Field(min_length=1, max_length=MAX_REGISTRATION_SOURCE_BYTES)
    ]
    sha256: Sha256Hex

    @model_validator(mode="after")
    def _canonical_document(self) -> Self:
        data = self.document_json.encode("utf-8")
        if len(data) > MAX_REGISTRATION_SOURCE_BYTES:
            raise ValueError("registration source exceeds its byte allocation")
        if canonical_bytes(loads_strict(data)) != data:
            raise ValueError("registration source must retain canonical JSON bytes")
        if hashlib.sha256(data).hexdigest() != self.sha256:
            raise ValueError("registration source content reference does not match")
        return self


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
