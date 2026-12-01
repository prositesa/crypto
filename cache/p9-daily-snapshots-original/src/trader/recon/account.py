"""P5 E13 AccountReader (H5-04): the risk engine's account, from reconciled state only.

Owner documents: .cache/p5-design/PLAN.md E13 ("AccountReader (H5-04) from reconciled state.
Staleness beyond recon.account_max_age_ms gives CALC_FAILURE upstream"), P4 hand-off H5-04 and
the L0 port ``trader_domain.risk_ports.AccountReader``.

The account is ``recon_model.build_account_state`` of the latest FULL read (Codex's projection:
every native exposure, foreign positions included (D3: "Risk counts it through AccountReader"),
never a zero wallet, entry or leverage default). This reader only keeps that projection with the
monotonic moment its read completed and answers None when there is none, when the projection
could not be built, or when it is older than ``recon.account_max_age_ms``: the engine reads None
as a failed input and answers CALC_FAILURE for an entry (never an old account).
"""

from dataclasses import dataclass
from typing import Final

from trader_domain.clock import NS_PER_MS, Clock
from trader_domain.recon_model import AccountProjection
from trader_domain.risk_inputs import AccountState
from trader_domain.risk_intent import RiskBook
from trader_domain.venues import VenueId

DEFAULT_MAX_AGE_MS: Final = 10_000


@dataclass(frozen=True, slots=True)
class _Held:
    projection: AccountProjection
    observed_mono_ns: int


class ReconAccountReader:
    """``AccountReader`` over the reconciled projections of every (book, venue)."""

    def __init__(self, *, clock: Clock, max_age_ms: int = DEFAULT_MAX_AGE_MS) -> None:
        if type(max_age_ms) is not int or max_age_ms <= 0:
            raise ValueError("RECON_ACCOUNT_AGE_REFUSED")
        self._clock = clock
        self._max_age_ns = max_age_ms * NS_PER_MS
        self._held: dict[tuple[RiskBook, VenueId], _Held] = {}

    def update(
        self,
        book: RiskBook,
        venue: VenueId,
        projection: AccountProjection,
        observed_mono_ns: int,
    ) -> None:
        """A newer projection replaces the held one; an older one never does."""
        if type(projection) is not AccountProjection or type(observed_mono_ns) is not int:
            raise ValueError("RECON_ACCOUNT_PROJECTION_REFUSED")
        current = self._held.get((book, venue))
        if current is not None and current.observed_mono_ns > observed_mono_ns:
            return
        self._held[(book, venue)] = _Held(projection, observed_mono_ns)

    def forget(self, book: RiskBook, venue: VenueId) -> None:
        """The latest read could not be projected: no account until the next one can."""
        self._held.pop((book, venue), None)

    def age_ns(self, book: RiskBook, venue: VenueId) -> int | None:
        held = self._held.get((book, venue))
        if held is None:
            return None
        return max(0, self._clock.monotonic_ns() - held.observed_mono_ns)

    def missing(self, book: RiskBook, venue: VenueId) -> tuple[str, ...]:
        """Why the projection has no account (the projection's own missing-fact names)."""
        held = self._held.get((book, venue))
        return ("NO_RECONCILED_READ",) if held is None else held.projection.missing

    def account(self, book: RiskBook, venue: VenueId) -> AccountState | None:
        held = self._held.get((book, venue))
        if held is None or held.projection.account is None:
            return None
        if self._clock.monotonic_ns() - held.observed_mono_ns > self._max_age_ns:
            return None  # stale beyond recon.account_max_age_ms: CALC_FAILURE upstream
        return held.projection.account


__all__ = ("DEFAULT_MAX_AGE_MS", "ReconAccountReader")
