"""Original Core stage-use publication DATA for a prospective FIRE consumer.

This is neither current-at-entry proof nor financial/book authority. Core owns
its original stage source; PAPER's eventual ENTRY/result belongs to paper.db.
No cross-database atomicity, permission, freshness or missing mode is inferred.
"""

from typing import Annotated, Final, Protocol, Self

from pydantic import Field, StrictStr

from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.lab_vocab import LabModel
from trader_domain.promo_stage import Stage
from trader_domain.promotion_approval import Count, Ref, Sequence, Sha256
from trader_domain.risk_intent import StrategyVersionId

MAX_STAGE_USE_BYTES: Final = 262_144
"""The original P16 stage-assignment document allocation bound, not a policy limit."""


class StageUseSnapshot(LabModel):
    """The ten original StageAssignment09 fields, with no inferred lifecycle grant.

    Legacy FULL_LIVE spelling and every original UTC value are preserved. A
    wall-clock backstep does not rewrite or invalidate an original stage cut.
    """

    version_id: StrategyVersionId
    niche_id: Ref
    stage: Stage
    stage_entered_ns: Count
    revision: Sequence
    current_niche_revision: Sequence
    original_audit_sequence: Sequence
    payload_sha256: Sha256
    prm_record_id: Annotated[StrictStr, Field(pattern=r"^prm_[0-9A-HJKMNP-TV-Z]{26}$")]
    observed_utc_ns: Count

    def canonical_bytes(self) -> bytes:
        raw = canonical_bytes(self.model_dump(mode="python"))
        if not 0 < len(raw) <= MAX_STAGE_USE_BYTES:
            raise ValueError("STAGE_USE_DOCUMENT_SIZE_REFUSED")
        return raw

    @classmethod
    def from_bytes(cls, raw: bytes) -> Self:
        if type(raw) is not bytes or not 0 < len(raw) <= MAX_STAGE_USE_BYTES:
            raise ValueError("STAGE_USE_DOCUMENT_SIZE_REFUSED")
        if canonical_bytes(loads_strict(raw)) != raw:
            raise ValueError("STAGE_USE_CANONICAL_DOCUMENT_REQUIRED")
        result = cls.model_validate_json(raw, strict=True)
        if result.canonical_bytes() != raw:
            raise ValueError("STAGE_USE_DOCUMENT_ROUNDTRIP_REFUSED")
        return result


class StageUseView(Protocol):
    def capture(self, version_id: str) -> StageUseSnapshot | None:
        """No I/O, clock or scheduling: last original publication DATA, otherwise Missing."""
        ...


class MissingStageUseView:
    def capture(self, version_id: str) -> None:
        """An unwired original stage producer has no default mode."""
        del version_id
