"""Original H6 funding policy selection for the one VenueCore booking path.

P12 PLAN C22/4.4/BT10: BASE uses the recorded funding sign at fundingTime;
STRESS charges the adverse side and never receives. The window width is the
caller's actual lab.funding.boundary_s value in nanoseconds (the planned value
is 15 seconds), not a timing measurement or a second funding calculator.

This leaf selects a time window and a rate. It does not select exposure,
calculate a funding amount, change a wallet, discover a gap or prove that a
supplied maximum covers the preceding 30 days. Those original source facts and
owned exposure history remain with the engine/producer. Missing rate facts
remain UNKNOWN. A window's future endpoint does not make future data available.
"""

from decimal import Decimal
from typing import Literal

from pydantic import TypeAdapter

from trader_domain.exchange_models import Side, to_decimal
from trader_domain.lab_vocab import LabModel, Nanoseconds, RawDecimal, Ref
from trader_domain.paper_queue import QueueProfile

_TIME = TypeAdapter(Nanoseconds)


class FundingWindow(LabModel):
    """Inclusive UTC exposure bounds; not an assertion that any exposure existed."""

    policy_ref: Ref
    profile: QueueProfile
    funding_ns: Nanoseconds
    first_exposure_ns: Nanoseconds
    last_exposure_ns: Nanoseconds

    def contains_ns(self, observation_ns: int) -> bool:
        """Test an actual owned observation time, without asserting its availability."""
        at_ns = _TIME.validate_python(observation_ns)
        return self.first_exposure_ns <= at_ns <= self.last_exposure_ns


class FundingRateSelection(LabModel):
    """The selected sign/maximum only; a known rate is not a booked funding charge."""

    policy_ref: Ref
    profile: QueueProfile
    side: Side
    source: Literal["HISTORY_ROW", "SUPPLIED_GAP_MAX", "UNKNOWN"]
    effective_rate: RawDecimal | None


class FundingPolicy(LabModel):
    """Versioned caller policy, shared by native and matched FM2 consumers."""

    model_version: Ref
    profile: QueueProfile
    boundary_ns: Nanoseconds

    def window(self, funding_ns: int) -> FundingWindow:
        """BASE sees T only; STRESS includes both explicit boundary endpoints."""
        at_ns = _TIME.validate_python(funding_ns)
        width = 0 if self.profile == "BASE" else self.boundary_ns
        return FundingWindow(
            policy_ref=self.model_version,
            profile=self.profile,
            funding_ns=at_ns,
            first_exposure_ns=max(0, at_ns - width),
            last_exposure_ns=at_ns + width,
        )

    def rate_for(
        self,
        side: Side,
        history_rate: Decimal | None,
        *,
        gap_max_abs_rate: Decimal | None,
    ) -> FundingRateSelection:
        """Preserve a BASE row; STRESS or a supplied gap maximum is always adverse.

        A gap maximum is consumed only when the caller has no history row. The
        caller must retain its actual trailing 30 day coverage/source separately.
        No missing fact is changed into zero; an observed exact zero is retained.
        """
        if side not in (Side.BUY, Side.SELL):
            raise ValueError("funding selection needs the actual BUY or SELL exposure")
        source: Literal["HISTORY_ROW", "SUPPLIED_GAP_MAX", "UNKNOWN"]
        selected: Decimal | None
        if history_rate is not None:
            selected = to_decimal(history_rate)
            source = "HISTORY_ROW"
            adverse = self.profile == "STRESS"
        elif gap_max_abs_rate is not None:
            selected = to_decimal(gap_max_abs_rate)
            if selected < 0:
                raise ValueError("a supplied maximum absolute funding rate is nonnegative")
            source, adverse = "SUPPLIED_GAP_MAX", True
        else:
            selected, source, adverse = None, "UNKNOWN", False
        if selected is not None and adverse:
            absolute = selected.copy_abs()
            selected = absolute if side is Side.BUY else absolute.copy_negate()
        return FundingRateSelection(
            policy_ref=self.model_version,
            profile=self.profile,
            side=side,
            source=source,
            effective_rate=selected,
        )
