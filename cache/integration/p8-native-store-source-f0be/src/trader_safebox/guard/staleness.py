"""Time, freshness and stale venues: the corrected clock (PLAT-20), G3's freshness limits and
the GV-0 terms of a stale or UNRESTORED venue.

Owner document: .cache/si-design/PLAN.md section 4.5 (GR-1 "Clock" PLAT-20: every guard timer
    and every persisted timestamp comparison uses the exchange-corrected UTC, and sbox refuses
    step.request, latch clears and approvals while |local - exchange| > 1 s or while any stored
    timestamp lies in the future; G3's freshness limits, QR-19 and QR2-19; rule GV-0 "Stale or
    UNRESTORED venues in cross-venue sums", QR-14 and QR2-18), section 6.D (KRAKEN:
    MARGIN_VIEW_MAX_AGE_S 30, the FX latch, the Unified Wallet rule) and task SI1 (the public name
    gv0_terms; "no I/O and no clock read (time is an input)").
Filled in: task SI1 of the SAFE BOX plan (the pure guard kernel).

The guard never reads a clock: ``CorrectedClock`` carries both readings, taken by sbox. The
freshness decision returns the refusal code (race kind) or None; the keyless re-read of a stale
mark (QR2-19 "else one keyless GET of the mark before refusing") is sbox's I/O, not this module's.

Pure: no I/O, no clock read, no import outside the standard library and this package.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal
from fractions import Fraction
from types import MappingProxyType
from typing import Final

from trader_safebox.codes import GuardCode
from trader_safebox.guard.money import GuardInputError, down, nonnegative, up, whole
from trader_safebox.wire import Venue

NS_PER_MS: Final = 1_000_000
CLOCK_TOLERANCE_NS: Final = 1_000_000_000
"""PLAT-20: steps, latch clears and approvals are refused while |local - exchange| > 1 s."""
EQUITY_EXPOSED_MS: Final = 10_000
EQUITY_FLAT_MS: Final = 120_000
PROTECT_MS: Final = 30_000
MARK_MS: Final = 3_000
MARK_QUIET_GRACE_MS: Final = 2_000
FUNDING_MS: Final = 120_000
STREAM_HEARTBEAT_MS: Final = 5_000
KRAKEN_MARGIN_VIEW_MS: Final = 30_000
"""G3 freshness limits (si 4.5 G3; 6.D MARGIN_VIEW_MAX_AGE_S 30)."""
QUIET_INTERVAL_MS: Final[Mapping[Venue, int]] = MappingProxyType({Venue.OKX: 10_000})
"""A venue's documented quiet interval of an unchanged mark on a healthy channel (QR2-19, E35:
OKX 10 s, so the limit is 12 s). Venues not listed have none: their mark limit is 3 s."""


@dataclass(frozen=True, slots=True, kw_only=True)
class CorrectedClock:
    """The local and the exchange-corrected UTC readings, in ns, taken together by sbox."""

    local_ns: int
    exchange_ns: int

    def __post_init__(self) -> None:
        whole(self.local_ns, "local_ns")
        whole(self.exchange_ns, "exchange_ns")

    @property
    def now_ns(self) -> int:
        """The time every guard rule uses: the exchange-corrected UTC (PLAT-20)."""
        return self.exchange_ns

    def trusted(self, *stored_ns: int | None) -> bool:
        """True when |local - exchange| <= 1 s and no stored timestamp lies in the future."""
        if abs(self.local_ns - self.exchange_ns) > CLOCK_TOLERANCE_NS:
            return False
        return all(stamp is None or stamp <= self.exchange_ns for stamp in stored_ns)


@dataclass(frozen=True, slots=True, kw_only=True)
class MarkAge:
    """The guard's own mark of one symbol: its age and the health of its subscription."""

    age_ms: int
    healthy: bool


def mark_fresh(venue: Venue, mark: MarkAge) -> bool:
    """G3 mark freshness: at most 3 s old, or, while its subscription is healthy (a frame or pong
    within 3 s and no sequence gap), within the venue's quiet interval plus 2 s (QR2-19)."""
    age = whole(mark.age_ms, "mark age")
    if age <= MARK_MS:
        return True
    quiet = QUIET_INTERVAL_MS.get(venue)
    return mark.healthy and quiet is not None and age <= quiet + MARK_QUIET_GRACE_MS


@dataclass(frozen=True, slots=True, kw_only=True)
class VenueFreshness:
    """The ages G3 reads for one venue and one request symbol (ms; None = never read).

    ``stream_ok``: freshness may come from the private stream while its heartbeat is at most 5 s
    old and no sequence gap is open; sbox folds that into the ages it reports here.
    """

    equity_age_ms: int | None
    positions_age_ms: int | None
    protect_age_ms: int | None
    exposed: bool
    mark: MarkAge | None
    funding_age_ms: int | None
    needs_funding: bool
    unrestored: bool
    journal_writable: bool
    kraken_margin_view_age_ms: int | None


def _older(age: int | None, limit: int) -> bool:
    return age is None or whole(age, "age") > limit


def freshness_refusal(venue: Venue, fresh: VenueFreshness) -> GuardCode | None:
    """G3's freshness part for a RISK_INCREASING request on ``venue`` (race kind), or None."""
    if fresh.unrestored:
        return GuardCode.UNRESTORED
    equity_limit = EQUITY_EXPOSED_MS if fresh.exposed else EQUITY_FLAT_MS
    stale = (
        not fresh.journal_writable
        or _older(fresh.equity_age_ms, equity_limit)
        or _older(fresh.positions_age_ms, equity_limit)
        or (fresh.exposed and _older(fresh.protect_age_ms, PROTECT_MS))
        or fresh.mark is None
        or not mark_fresh(venue, fresh.mark)
        or (fresh.needs_funding and _older(fresh.funding_age_ms, FUNDING_MS))
        or (
            venue is Venue.KRAKEN and _older(fresh.kraken_margin_view_age_ms, KRAKEN_MARGIN_VIEW_MS)
        )
    )
    return GuardCode.VIEW_STALE if stale else None


# ---------------------------------------------------------------------------------------------
# GV-0: stale or UNRESTORED venues in cross-venue sums
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class VenueSnapshot:
    """What sbox journals at each fresh read of a venue (GV-0 rule 2).

    ``at_risk_usd`` is A_v computed at the snapshot mark, a included.
    """

    equity_usd: Decimal
    day_start_usd: Decimal
    reference_usd: Decimal
    at_risk_usd: Decimal
    open_pairs: int
    fast_used_usd: Decimal
    as_of_ns: int


@dataclass(frozen=True, slots=True, kw_only=True)
class SignedSince:
    """What sbox signed for a venue since its snapshot: W of every entry, W of the ARMING
    entries, and the distinct new (venue, symbol) pairs they opened."""

    w_usd: Decimal
    arming_w_usd: Decimal
    new_pairs: int


@dataclass(frozen=True, slots=True, kw_only=True)
class FreshTerms:
    """A fresh venue's own terms."""

    equity_usd: Decimal
    day_start_usd: Decimal
    reference_usd: Decimal
    at_risk_usd: Decimal
    open_pairs: int
    fast_used_usd: Decimal
    estimated: bool


@dataclass(frozen=True, slots=True, kw_only=True)
class Gv0Terms:
    """A venue's contribution to the cross-venue sums.

    ``equity_usd`` enters sum E_v; ``at_risk_usd`` enters sum A_v (0 for a stale venue, whose
    E_v^snap - A_v^snap - W_since is carried whole in ``equity_usd``); ``reference_usd`` enters R;
    ``day_start_usd`` enters G10's sum E_v^day (0 for a stale venue, rule 5); ``open_pairs`` and
    ``fast_used_usd`` enter G8 and G10; ``estimated`` marks an estimate (rule 6: never trips);
    ``without_snapshot`` marks rule 4 (counted 0 in sum R_v; the total latch cannot fire).
    """

    equity_usd: Decimal
    at_risk_usd: Decimal
    reference_usd: Decimal
    day_start_usd: Decimal
    open_pairs: int
    fast_used_usd: Decimal
    estimated: bool
    without_snapshot: bool


def gv0_terms(
    *,
    fresh: FreshTerms | None,
    snapshot: VenueSnapshot | None,
    since: SignedSince,
    journal_pairs: int,
) -> Gv0Terms:
    """GV-0 rules 3 and 4.

    Fresh: the venue's own terms. Stale with a snapshot: E^snap - A^snap (never mixed with the
    live mark) minus W of every entry signed since; it counts 0 in sum A_v; its count is the
    snapshot's plus the new pairs; its F_used the snapshot's plus the ARMING W since. No
    snapshot (UNRESTORED and unreachable): 0 in sum E_v, sum E_v^day AND sum R_v (QR2-18), the
    count of every position the journal shows open plus its pending entries (``journal_pairs``).
    """
    if fresh is not None:
        return Gv0Terms(
            equity_usd=fresh.equity_usd,
            at_risk_usd=fresh.at_risk_usd,
            reference_usd=fresh.reference_usd,
            day_start_usd=fresh.day_start_usd,
            open_pairs=whole(fresh.open_pairs, "open_pairs"),
            fast_used_usd=fresh.fast_used_usd,
            estimated=fresh.estimated,
            without_snapshot=False,
        )
    if snapshot is None:
        return Gv0Terms(
            equity_usd=Decimal(0),
            at_risk_usd=Decimal(0),
            reference_usd=Decimal(0),
            day_start_usd=Decimal(0),
            open_pairs=whole(journal_pairs, "journal_pairs"),
            fast_used_usd=Decimal(0),
            estimated=True,
            without_snapshot=True,
        )
    w_since = nonnegative(since.w_usd, "w_since")
    contribution = Fraction(snapshot.equity_usd) - Fraction(snapshot.at_risk_usd) - w_since
    return Gv0Terms(
        equity_usd=down(contribution),
        at_risk_usd=Decimal(0),
        reference_usd=snapshot.reference_usd,
        day_start_usd=Decimal(0),
        open_pairs=whole(snapshot.open_pairs, "open_pairs") + whole(since.new_pairs, "new_pairs"),
        fast_used_usd=up(
            nonnegative(snapshot.fast_used_usd, "fast_used")
            + nonnegative(since.arming_w_usd, "arming_w")
        ),
        estimated=True,
        without_snapshot=False,
    )


def any_estimated(terms: tuple[Gv0Terms, ...]) -> bool:
    """GV-0 rule 6: a total or fast-total condition built on any estimate never trips."""
    return any(term.estimated for term in terms)


def as_ms(duration_ns: int) -> int:
    """A non-negative duration in ns, in whole ms (rounded up)."""
    return -(-whole(duration_ns, "duration_ns") // NS_PER_MS)


def check_basis(basis: Decimal) -> Decimal:
    """USDT_USD_BASIS_B as a validated Decimal in (0, 1)."""
    value = nonnegative(basis, "basis")
    if not 0 < value < 1:
        raise GuardInputError("USDT_USD_BASIS_B must lie in (0, 1)")
    return basis
