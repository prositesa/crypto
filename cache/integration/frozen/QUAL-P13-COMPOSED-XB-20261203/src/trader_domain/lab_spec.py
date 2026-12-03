"""Original P12 declarations consumed by the bounded finance path."""

from typing import Annotated, Self

from pydantic import Field, model_validator

from trader_domain.lab_vocab import (
    LabModel,
    ModelVersions,
    Nanoseconds,
    Origin,
    Ref,
    ResultContext,
    Seed,
)
from trader_domain.risk_records import Sha256Hex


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
