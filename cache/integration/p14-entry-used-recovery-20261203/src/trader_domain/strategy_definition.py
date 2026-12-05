"""Stable CODE_RULE content and separate registry identity metadata.

No source discovery, source-file self-verification, ID mint, Store operation or
financial authority lives here. Source pins are explicit caller facts. The
whole-record codec retains metadata; content_bytes hashes only the semantic body.
AI/agent definitions have no implementation in this schema.
"""

from typing import Annotated, Literal, Self

from pydantic import Field, StrictInt, model_validator

from trader_domain.candles import Timeframe
from trader_domain.canonical_json import canonical_bytes, canonical_sha256
from trader_domain.exchange_models import PositionDirection
from trader_domain.lab_vocab import LabModel, Ref
from trader_domain.learn_adapt import ParamSpec, ParamValue, RuleId
from trader_domain.risk_records import Sha256Hex

StrategyId = Annotated[Ref, Field(pattern=r"^[a-z][a-z0-9_]{2,39}$")]


class CodeSourcePin(LabModel):
    path: Ref
    sha256: Sha256Hex

    @model_validator(mode="after")
    def _coordinate(self) -> Self:
        if (
            self.path.startswith("/")
            or "\\" in self.path
            or ":" in self.path
            or any(part in {"", ".", ".."} for part in self.path.split("/"))
        ):
            raise ValueError("source pin path is a canonical relative repository coordinate")
        return self


class CodeRuleDefinition(LabModel):
    """Data for the single registry writer; none of these fields grants admission."""

    strategy_id: StrategyId
    major: Annotated[StrictInt, Field(ge=0)]
    minor: Annotated[StrictInt, Field(ge=0)]
    rule_version_id: RuleId
    change_class: Literal["MAJOR", "MINOR"]
    kind: Literal["CODE_RULE"]
    llm_agent: None
    source_pins: Annotated[tuple[CodeSourcePin, ...], Field(min_length=1)]
    lineage_id: Ref
    side: PositionDirection
    timeframe: Timeframe
    param_specs: tuple[ParamSpec, ...]
    param_values: tuple[ParamValue, ...]
    n_choices: Annotated[tuple[Annotated[StrictInt, Field(gt=0)], ...], Field(min_length=1)]
    operation_refs: Annotated[tuple[Ref, ...], Field(min_length=1)]
    objective_ref: Ref
    setup_ref: Ref
    universe_ref: Ref
    hypothesis_ref: Ref
    risk_plan_ref: Ref
    invalidation_ref: Ref

    @model_validator(mode="after")
    def _semantic_shape(self) -> Self:
        paths = tuple(pin.path for pin in self.source_pins)
        specs = tuple(spec.name for spec in self.param_specs)
        values = tuple(value.name for value in self.param_values)
        if (
            paths != tuple(sorted(set(paths)))
            or specs != tuple(sorted(set(specs)))
            or values != tuple(sorted(set(values)))
            or self.n_choices != tuple(sorted(set(self.n_choices)))
            or self.operation_refs != tuple(sorted(set(self.operation_refs)))
        ):
            raise ValueError("definition coordinates and bindings are unique in canonical order")
        if "n" in specs or set(values) != set(specs) | {"n"}:
            raise ValueError(
                "numeric registrations plus the explicit categorical n bind every selected value"
            )
        selected = {item.name: item.value for item in self.param_values}
        if selected["n"] not in self.n_choices:
            raise ValueError("n must be an explicitly declared categorical choice")
        if any(not spec.contains(selected[spec.name]) for spec in self.param_specs):
            raise ValueError("selected values must satisfy their actual registration bounds/grid")
        return self

    def content_record(self) -> dict[str, object]:
        """Original semantic body; registry IDs/version numbers never enter this hash."""
        return {
            "kind": self.kind,
            "llm_agent": self.llm_agent,
            "source_pins": tuple(pin.model_dump() for pin in self.source_pins),
            "lineage_id": self.lineage_id,
            "side": self.side,
            "timeframe": self.timeframe,
            "param_specs": tuple(spec.model_dump() for spec in self.param_specs),
            "param_values": tuple(value.model_dump() for value in self.param_values),
            "n_choices": self.n_choices,
            "operation_refs": self.operation_refs,
            "objective_ref": self.objective_ref,
            "setup_ref": self.setup_ref,
            "universe_ref": self.universe_ref,
            "hypothesis_ref": self.hypothesis_ref,
            "risk_plan_ref": self.risk_plan_ref,
            "invalidation_ref": self.invalidation_ref,
        }

    def content_bytes(self) -> bytes:
        return canonical_bytes(self.content_record())

    def content_sha256(self) -> str:
        return canonical_sha256(self.content_record())
