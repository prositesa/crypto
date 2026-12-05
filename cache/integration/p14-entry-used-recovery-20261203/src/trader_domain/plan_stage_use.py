"""Optional original stage-use DATA retained with one prospective conditional FIRE.

The context copies existing Core coordinates before the single intent constructor.
Neither a snapshot nor its absence grants, rejects or proves current trading stage.
The original PAPER writer owns financial admission and any managed-entry recheck.
"""

from typing import TYPE_CHECKING, Self

from pydantic import StrictInt, model_validator

from trader_domain.lab_vocab import LabModel, Ref
from trader_domain.plan_intent import Nonnegative, PlanIntentIds
from trader_domain.promotion_mode import StageUseSnapshot
from trader_domain.venues import InstrumentKey

if TYPE_CHECKING:
    from trader_domain.promotion_mode import StageUseView


class FireUseContext(LabModel):
    """Actual registered IDs, event sequence, listed instrument and original FIRE time."""

    plan_id: Ref
    fire_seq: StrictInt
    ids: PlanIntentIds
    instrument: InstrumentKey
    fire_utc_ns: Nonnegative


class PlanStageUse(LabModel):
    """One original stage publication bound as DATA to its actual FIRE coordinates."""

    context: FireUseContext
    snapshot: StageUseSnapshot

    @model_validator(mode="after")
    def _version(self) -> Self:
        if self.snapshot.version_id != self.context.ids.strategy_version_id:
            raise ValueError("stage-use source must match the actual registered strategy version")
        return self


def capture_plan_stage_use(
    view: "StageUseView | None", *, context: FireUseContext
) -> PlanStageUse | None:
    """Capture an optional immutable reference; no clock, I/O, authority or fallback mode."""
    if view is None:
        return None
    snapshot = view.capture(context.ids.strategy_version_id)
    return None if snapshot is None else PlanStageUse(context=context, snapshot=snapshot)
