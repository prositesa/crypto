"""The guard's funding view: phi_s, F_next and when B3 judges (SI6).

Owner document: .cache/si-design/PLAN.md section 4.5 (GR-1 "Notation": phi_s = max(0, side x
    predicted, side x last), QR2-01; "B3 FUNDING_GUARD": at T_f - 300 s, T_f - 120 s for funding
    intervals of 1 h or less; KRAKEN, CONTINUOUS_HOURLY, also at each hourly publication and on
    every guard margin-view refresh while a Kraken position is open), section 6.D (B3, F_next
    from relative_funding_rate and relative_funding_rate_prediction) and task SI6 (funding.py).
Filled in: task SI6 of the SAFE BOX plan.

Pure: the rows come from ``market.MarketBook``; time is an input.
"""

from dataclasses import dataclass
from decimal import Decimal
from fractions import Fraction
from typing import Final

from trader_safebox.guard.accounting import adverse_rate_exact, f_next
from trader_safebox.guard.market import HOUR_MS, FundingRow
from trader_safebox.guard.money import Side
from trader_safebox.wire import Venue

B3_LEAD_MS: Final = 300_000
B3_SHORT_LEAD_MS: Final = 120_000
"""B3 runs at T_f - 300 s, or T_f - 120 s for funding intervals of 1 h or less."""


def phi(side: Side, row: FundingRow) -> Fraction:
    """phi_s from the guard's own funding view (the side applied to each rate first)."""
    return adverse_rate_exact(side, row.predicted, row.last)


def next_payment_usd(side: Side, notional_usd: Decimal, row: FundingRow) -> Decimal:
    """F_next of one position: notional x phi_s, rounded up (KRAKEN: hourly relative rates)."""
    return f_next(side=side, notional_usd=notional_usd, predicted=row.predicted, last=row.last)


def b3_judge_ms(row: FundingRow) -> int:
    """When B3 judges the payment at T_f (exchange ms)."""
    lead = B3_SHORT_LEAD_MS if row.interval_ms <= HOUR_MS else B3_LEAD_MS
    return row.next_funding_ms - lead


@dataclass(slots=True)
class B3Clock:
    """Per (venue, symbol): whether B3 is due now, once per payment and, on Kraken, once per
    hourly publication and per margin-view refresh while a position is open."""

    _judged: dict[tuple[Venue, str], int]
    _published: dict[tuple[Venue, str], int]

    @classmethod
    def empty(cls) -> "B3Clock":
        return cls(_judged={}, _published={})

    def due(  # noqa: PLR0913 - the row, the clock and the Kraken refresh flag
        self,
        venue: Venue,
        symbol: str,
        row: FundingRow,
        now_ms: int,
        *,
        kraken_margin_refresh: bool = False,
    ) -> bool:
        key = (venue, symbol)
        if venue is Venue.KRAKEN:
            published = row.published_ms
            if published is not None and self._published.get(key) != published:
                self._published[key] = published
                return True
            if kraken_margin_refresh:
                return True
        start = b3_judge_ms(row)
        if start <= now_ms < row.next_funding_ms and self._judged.get(key) != row.next_funding_ms:
            self._judged[key] = row.next_funding_ms
            return True
        return False
