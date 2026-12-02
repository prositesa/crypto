"""Operational identity for the effect of one original recorded PROMO approval.

This DATA identifier grants nothing. The Core desk still needs the original
HUMAN artifact, current assessment/revisions, unchanged displayed content and
all current financial/authority checks. The original completed HOLD is never
rewritten or replayed as an effect.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from trader_domain.canonical_json import content_id

if TYPE_CHECKING:
    from trader_domain.promotion_approval import ApprovalReceipt


def approved_effect_operation_id(receipt: ApprovalReceipt) -> str:
    return content_id("pae_", receipt.model_dump(mode="python"))
