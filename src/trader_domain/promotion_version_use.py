"""Native version-use and restrictive effect DATA shared by Core and PAPER Risk.

A request describes an actual original TradeIntent; it grants no use or financial
permission. Core must join its native registration/stage and publish an assignment.
An effect is acknowledged only by the original Risk publication that applied it.
No stage transition, recovery, strike counter or numeric risk recipe lives here.
"""

from decimal import Decimal
from typing import Annotated, Literal, Self

from pydantic import Field, model_validator

from trader_domain.canonical_json import content_id
from trader_domain.lab_vocab import LabModel
from trader_domain.learn_adapt import STATE_FACTOR, RuleState
from trader_domain.learn_monitor import PendingGateAction
from trader_domain.learn_rollback import RollbackAction
from trader_domain.promotion_approval import Count, Ref, Sequence, Sha256
from trader_domain.promotion_mode import StageUseSnapshot
from trader_domain.risk_intent import (
    NEW_TRADE_ACTIONS,
    IntentOrigin,
    RiskBook,
    StrategyVersionId,
    TradeIntent,
)
from trader_domain.venues import VenueId, venue_of

# The complete closed book/account scope, not a guessed deployment inventory.
MAX_VERSION_USE_TARGETS = len(RiskBook) * len(VenueId)


class VersionUseKey(LabModel):
    version_id: StrategyVersionId
    niche_id: Ref
    book: RiskBook
    venue: VenueId

    @property
    def assignment_id(self) -> str:
        return content_id("pvu_", self.model_dump(mode="python"))


class VersionUseRequest(LabModel):
    """The original prospective risk-increasing intent, never an admission receipt."""

    intent: TradeIntent
    niche_id: Ref

    @model_validator(mode="after")
    def _managed_use(self) -> Self:
        if self.intent.origin is IntentOrigin.MANUAL:
            raise ValueError("VERSION_USE_MANUAL_ORIGIN_NOT_MANAGED")
        if self.intent.action not in NEW_TRADE_ACTIONS:
            raise ValueError("VERSION_USE_ORIGINAL_INCREASING_INTENT_REQUIRED")
        return self

    @property
    def key(self) -> VersionUseKey:
        return VersionUseKey(
            version_id=self.intent.strategy_version_id,
            niche_id=self.niche_id,
            book=self.intent.book,
            venue=venue_of(self.intent.venue),
        )


class VersionUseRegistration(LabModel):
    """Original Core assignment payload, before its own audit coordinates exist."""

    kind: Literal["PROMOTION_VERSION_USE_V1"] = "PROMOTION_VERSION_USE_V1"
    request: VersionUseRequest
    stage_source: StageUseSnapshot
    strategy_audit_sequence: Sequence
    strategy_payload_sha256: Sha256
    strategy_content_sha256: Sha256

    @model_validator(mode="after")
    def _same_registered_version(self) -> Self:
        if (self.stage_source.version_id, self.stage_source.niche_id) != (
            self.request.key.version_id,
            self.request.key.niche_id,
        ):
            raise ValueError("VERSION_USE_ORIGINAL_STAGE_SCOPE_MISMATCH")
        return self

    @property
    def assignment_id(self) -> str:
        return self.request.key.assignment_id


class VersionUseReference(LabModel):
    """Specific original Core assignment ACK, not a self-hash or current-use grant."""

    key: VersionUseKey
    audit_sequence: Sequence
    payload_sha256: Sha256

    @property
    def assignment_id(self) -> str:
        return self.key.assignment_id


class VersionEffectIntent(LabModel):
    """Core retains this target and original pending action before native effect."""

    kind: Literal["PROMOTION_VERSION_EFFECT_V1"] = "PROMOTION_VERSION_EFFECT_V1"
    assignment: VersionUseReference
    pending: PendingGateAction
    promotion_operation_id: Ref
    policy_packet_sha256: Sha256
    expected_revision: Sequence
    expected_niche_revision: Sequence
    previous_effect_id: Ref | None

    @model_validator(mode="after")
    def _component_action(self) -> Self:
        if self.pending.decision.component_action not in (
            RollbackAction.OFF,
            RollbackAction.THROTTLE,
        ):
            raise ValueError("VERSION_EFFECT_ORIGINAL_RESTRICTION_REQUIRED")
        return self

    @property
    def effect_id(self) -> str:
        return content_id("pve_", self.model_dump(mode="python"))

    @property
    def target_state(self) -> RuleState:
        return (
            RuleState.OFF
            if self.pending.decision.component_action is RollbackAction.OFF
            else RuleState.THROTTLED
        )

    @property
    def factor(self) -> Decimal:
        """The existing shared native state factor, never a new financial fraction."""
        return STATE_FACTOR[self.target_state]


class VersionUseProjection(LabModel):
    """One native assigned scope and its retained restrictive intent, if any.

    Absence of a restriction is not proof of a baseline, permission or fresh Risk.
    The actual current Risk consumer still owns all of those original checks.
    """

    assignment: VersionUseReference
    restriction: VersionEffectIntent | None

    @model_validator(mode="after")
    def _same_target(self) -> Self:
        if self.restriction is not None and self.restriction.assignment != self.assignment:
            raise ValueError("VERSION_USE_RESTRICTION_TARGET_MISMATCH")
        return self


class PaperVersionEffectReceipt(LabModel):
    """Actual original PAPER publication metadata; it is never a LIVE receipt."""

    namespace: Literal["paper.db"] = "paper.db"
    effect_id: Ref
    assignment: VersionUseReference
    publication_sequence: Sequence
    publication_id: Ref
    risk_revision: Count
    risk_audit_head: Sha256
    risk_root_sha256: Sha256
    projection_sha256: Sha256


VersionUseProjections = Annotated[
    tuple[VersionUseProjection, ...], Field(max_length=MAX_VERSION_USE_TARGETS)
]
