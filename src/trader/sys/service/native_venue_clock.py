"""Adapt the original durable Binance clock owner to venue startup."""

from trader.admin.ctl.clock_service import DurableBinanceClockBundle
from trader_domain.clock import Clock, ClockOffsetPolicy, ClockOffsetState, OffsetEstimate
from trader_domain.venues import VenueId


class NativeVenueClockGate:
    """Venue startup projects and refreshes the same Store-owned exchange clock."""

    def __init__(self, bundle: DurableBinanceClockBundle, clock: Clock) -> None:
        if (
            type(bundle) is not DurableBinanceClockBundle
            or bundle._clock is not clock  # noqa: SLF001 -- Retain the actual bundle clock.
            or bundle.service.source is not VenueId.BINANCE
        ):
            raise ValueError("NATIVE_VENUE_CLOCK_OWNER_REQUIRED")
        self._bundle, self._clock, self._service = bundle, clock, bundle.service

    def _current(self) -> None:
        if (
            self._bundle._clock is not self._clock  # noqa: SLF001 -- Same owner throughout startup.
            or self._bundle.service is not self._service
            or self._service.source is not VenueId.BINANCE
        ):
            raise ValueError("NATIVE_VENUE_CLOCK_OWNER_CHANGED")

    @property
    def venue(self) -> VenueId:
        self._current()
        return VenueId.BINANCE

    @property
    def clock(self) -> Clock:
        self._current()
        return self._clock

    @property
    def policy(self) -> ClockOffsetPolicy:
        self._current()
        return self._service.policy

    async def round(self) -> OffsetEstimate:
        self._current()
        result = await self._service.refresh_round()
        self._current()
        return result.estimate

    def estimate(self) -> OffsetEstimate:
        self._current()
        return self._service.estimate()

    def usable(self) -> bool:
        return self.estimate().usable_for_signing

    def skew(self) -> bool:
        return self.estimate().state is ClockOffsetState.NO_TRADE

    def wall_step(self) -> None:
        self._current()
        self._service.invalidate()
