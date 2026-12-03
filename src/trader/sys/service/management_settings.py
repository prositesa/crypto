"""P11 policy values from the caller's actual immutable Settings snapshot.

This is configuration DATA, not a generation observer or execution capability.
The production entry factory must capture and recheck the original configuration
generation before freezing the actual first-fill profile. This adapter neither
supplies that generation nor falls back to defaults when its Settings is absent.
Existing trades recover their saved profile rather than rereading these values.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal

from trader.config.keys import (
    MANAGE_BE_R,
    MANAGE_BTC_SHOCK_BE,
    MANAGE_FUNDING_TAU_S,
    MANAGE_REVIEW_INTERVAL_S,
    MANAGE_REVIEW_MAX_PER_DAY,
    MANAGE_TRADFI_WEEKEND_HOLD,
    MANAGE_TRAIL_ACTIVATE_R,
    MANAGE_TRAIL_M,
)
from trader.config.settings import Settings
from trader_domain.clock import NS_PER_S
from trader_domain.learn_adapt import ParamValue
from trader_domain.manage_params import (
    KEY_TRAIL_MIN_INTERVAL_S,
    MANAGE_FIXED_NUMBERS,
    checked_values,
)


@dataclass(frozen=True, slots=True, kw_only=True)
class ManagementSettings:
    """Frozen profile inputs and the independent current review queue settings."""

    parameter_values: tuple[ParamValue, ...]
    tradfi_weekend_hold: bool
    btc_shock_be: bool
    review_interval_ns: int
    review_max_per_day: int

    @property
    def fixed_numbers(self) -> Mapping[str, Decimal]:
        """Seven L0 default-only policies, never editable or phantom Settings keys."""
        return MANAGE_FIXED_NUMBERS

    @property
    def stop_interval_ns(self) -> int:
        """The existing fixed whole-second trailing interval in nanoseconds."""
        return int(MANAGE_FIXED_NUMBERS[KEY_TRAIL_MIN_INTERVAL_S]) * NS_PER_S


def management_settings(settings: Settings) -> ManagementSettings:
    """Compile the supplied validated snapshot, without I/O or current-source claims."""
    values = (
        ParamValue(name=MANAGE_BE_R.name, value=settings.get(MANAGE_BE_R)),
        ParamValue(
            name=MANAGE_FUNDING_TAU_S.name,
            value=Decimal(settings.get(MANAGE_FUNDING_TAU_S)),
        ),
        ParamValue(name=MANAGE_TRAIL_ACTIVATE_R.name, value=settings.get(MANAGE_TRAIL_ACTIVATE_R)),
        ParamValue(name=MANAGE_TRAIL_M.name, value=settings.get(MANAGE_TRAIL_M)),
    )
    checked_values(values)
    return ManagementSettings(
        parameter_values=values,
        tradfi_weekend_hold=settings.get(MANAGE_TRADFI_WEEKEND_HOLD),
        btc_shock_be=settings.get(MANAGE_BTC_SHOCK_BE),
        review_interval_ns=settings.get(MANAGE_REVIEW_INTERVAL_S) * NS_PER_S,
        review_max_per_day=settings.get(MANAGE_REVIEW_MAX_PER_DAY),
    )
