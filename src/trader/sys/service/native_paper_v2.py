"""Explicit native T2 queue composition using the original public-source profile load.

This selects model-v2 queue behavior in the existing VenueCore. The measured RTT,
fees, filters, capabilities and ownership checks remain those of the native v1
factory. It supplies neither H6 funding/cost policy nor genuine STRESS2 evidence.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from trader.risk.paper_config import PaperConfigurationUnavailable
from trader.sys.service.paper_profiles import native_usdm_paper_profile
from trader_domain.venue_profile import VenueProfile

if TYPE_CHECKING:
    from trader.admin.ctl.market_source import BinanceMarketSource
    from trader.sys.service.paper_profiles import NativePaperProfileInputs
    from trader_domain.paper_queue import QueuePolicy
    from trader_domain.venues import InstrumentKey


def native_usdm_paper_profile_v2(
    inputs: NativePaperProfileInputs,
    market: BinanceMarketSource,
    key: InstrumentKey,
    *,
    queue_policy: QueuePolicy,
    rtt_max_age_ns: int,
    deadline_ns: int,
) -> VenueProfile:
    """Add an explicit queue policy to the same owned native profile, at the same H.

    The original VenueProfile constructor validates the derived profile identity,
    policy profile and native quantity step. No caller profile, new deadline,
    estimated RTT or queue-factor default can replace the original source load.
    """
    original = native_usdm_paper_profile(
        inputs, market, key, rtt_max_age_ns=rtt_max_age_ns, deadline_ns=deadline_ns
    )
    if queue_policy.ahead_factor != inputs.queue_ahead_factor(deadline_ns=deadline_ns):
        raise PaperConfigurationUnavailable("PAPER_PROFILE_QUEUE_FACTOR_MISMATCH")
    values = dict(original)
    values["profile_id"] = f"NATIVE-PAPER-USD-M-V2:{original.key.symbol}:{queue_policy.profile}"
    values["maker_queue"] = queue_policy
    result = VenueProfile.model_validate(values, strict=True)
    inputs.check_current(deadline_ns=deadline_ns)
    return result
