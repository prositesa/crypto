"""The canonical LE2 ParamSpec and ParamValue needed by original entry DATA.

Only these original definitions are in this bounded prerequisite. Adaptation,
publication and learning execution remain with their original owners.
"""

from decimal import Decimal
from fractions import Fraction
from typing import Annotated, Self

from pydantic import Field, StrictBool, model_validator

from trader_domain.lab_vocab import LabModel, Ref
from trader_domain.learn_records import LearningRawDecimal
from trader_domain.learn_vocab import Direction


class ParamSpec(LabModel):
    """The ONE common numeric spec; existing strategy/trigger grammar is unchanged."""

    name: Ref
    lo: LearningRawDecimal
    hi: LearningRawDecimal
    grid_step: Annotated[LearningRawDecimal, Field(gt=0)]
    default: LearningRawDecimal
    direction_when_raised: Direction
    frequency_proxy: StrictBool

    @model_validator(mode="after")
    def _grid(self) -> Self:
        if self.lo > self.hi or not self.contains(self.default):
            raise ValueError("ParamSpec bounds/default are on the declared grid")
        if self.direction_when_raised is Direction.MIXED:
            raise ValueError("one numeric parameter has a single registered direction")
        return self

    def contains(self, value: Decimal) -> bool:
        checked = ParamValue(name=self.name, value=value)
        return (
            self.lo <= checked.value <= self.hi
            and (
                (Fraction(checked.value) - Fraction(self.lo)) / Fraction(self.grid_step)
            ).denominator
            == 1
        )


class ParamValue(LabModel):
    name: Ref
    value: LearningRawDecimal
