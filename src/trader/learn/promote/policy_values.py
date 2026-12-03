"""Keep original financial bound aliases separate from shared criterion evidence.

The canonical relative strategy coefficient remains a real H policy value.
Only the two historical actual-account bounds belong to the separately captured
financial owner; they cannot change or stand in for a statistical policy proof.
This projection grants no allocation and changes no original pin reducer.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from trader_domain.promo_alloc import KEY_CAP_CONTROLLED_LIVE, KEY_CAP_FULL_LIVE

if TYPE_CHECKING:
    from collections.abc import Mapping as Mapping  # noqa: PLC0414 -- Preserve the original type-only export.

    from trader_domain.promo_pin import PolicyValue as PolicyValue  # noqa: PLC0414 -- Preserve the original type-only export.

from trader_domain.promotion_policy_values import (
    criterion_policy_values,
)

__all__ = [
    "KEY_CAP_CONTROLLED_LIVE",
    "KEY_CAP_FULL_LIVE",
    "TYPE_CHECKING",
    "annotations",
    "criterion_policy_values",
]
