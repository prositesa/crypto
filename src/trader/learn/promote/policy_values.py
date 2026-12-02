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
    from collections.abc import Mapping

    from trader_domain.promo_pin import PolicyValue


def criterion_policy_values(values: Mapping[str, PolicyValue]) -> dict[str, PolicyValue]:
    return {
        key: value
        for key, value in values.items()
        if key not in (KEY_CAP_CONTROLLED_LIVE, KEY_CAP_FULL_LIVE)
    }
