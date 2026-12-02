"""Original account observation times in their measured Core clock domain."""

from dataclasses import dataclass

from trader_domain.venue_models import VenueScope


@dataclass(frozen=True, slots=True)
class AccountPositionFreshnessSnapshot:
    """Original account read times and the Core domain that observed them."""

    scope: VenueScope
    trade_ref: str
    state_ver: int
    uncertainty_epoch: int
    receive_boot_id: str
    time_namespace: str
    position_received_ns: int | None
    mode_received_ns: int | None
    algo_received_ns: int | None
