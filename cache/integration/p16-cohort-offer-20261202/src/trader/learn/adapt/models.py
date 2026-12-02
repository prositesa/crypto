"""Typed commands and immutable views of the learning owner's durable state."""

from typing import Annotated

from pydantic import Field, model_validator

from trader_domain.lab_vocab import LabModel, Nanoseconds, Ref
from trader_domain.learn_adapt import AdaptId
from trader_domain.learn_admission import AdmissionScope
from trader_domain.learn_vocab import FreezeMode


class HumanPin(LabModel):
    scope: AdmissionScope
    until_ns: Nanoseconds


class AdaptControl(LabModel):
    """Complete control state recorded in each original adaptation event.

    An absent freeze is unavailable, never OFF. The baseline is an immutable set
    reference; the only active pointer remains config's adapt.active_set.
    """

    freeze: FreezeMode | None
    baseline_set_id: AdaptId | None
    safe_holds: tuple[Ref, ...] = ()
    pins: tuple[HumanPin, ...] = ()

    @model_validator(mode="after")
    def ordered(self) -> "AdaptControl":
        if self.safe_holds != tuple(sorted(set(self.safe_holds))):
            raise ValueError("safe-hold causes occur once in sorted order")
        return self

    @property
    def effective_freeze(self) -> FreezeMode | None:
        if self.freeze is None or self.freeze in (FreezeMode.FULL, FreezeMode.REVERT_TO_BASELINE):
            return self.freeze
        return FreezeMode.HOLD if self.safe_holds else self.freeze


class HumanAdaptCommand(LabModel):
    """Original native ingress must authenticate this exact command before effects."""

    command_id: Ref
    rationale: Annotated[str, Field(strict=True, min_length=1)]
    target_set_id: AdaptId | None = None
    confirmation_ref: Ref | None = None
    change_ref: Ref | None = None
