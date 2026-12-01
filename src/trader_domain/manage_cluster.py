"""PM-7 cluster facts read from P4's actual book.

The closing K19 amendment removes automatic cluster reduction. A drift requests a
PORTFOLIO_RISK review and permits break-even tightening at +1R; P4 still blocks new entries.
The binding reads P4's cluster use and counts open long positions, never ranks positions,
selects reductions or recalculates the book. Missing book/position/cluster facts stay UNKNOWN.

No I/O, clock read or float.
"""

from collections.abc import Mapping
from dataclasses import dataclass, replace
from decimal import ROUND_HALF_EVEN, Context, Decimal, DivisionByZero, Inexact, InvalidOperation
from enum import StrEnum
from typing import Final

from trader_domain.exchange_models import PositionDirection
from trader_domain.manage_vocab import ManageFacts
from trader_domain.risk_book import BookMetrics, Exposure, ExposureKind
from trader_domain.risk_limits import RiskLimitSet
from trader_domain.venues import InstrumentKey

MEMBER_KEY_SEPARATOR: Final = ":"
"""Between the instrument's text form and the side in ``member_key``."""

_EXACT: Final = Context(
    prec=400, rounding=ROUND_HALF_EVEN, traps=[InvalidOperation, DivisionByZero, Inexact]
)
"""Exact cap multiplication and drift subtraction, unchanged from the P4 binding."""


class ClusterUnknownReason(StrEnum):
    """Why the cluster facts of a position cannot be read from the book."""

    BOOK_UNAVAILABLE = "BOOK_UNAVAILABLE"
    POSITION_NOT_IN_BOOK = "POSITION_NOT_IN_BOOK"
    CLUSTER_NOT_IN_BOOK = "CLUSTER_NOT_IN_BOOK"


@dataclass(frozen=True, slots=True)
class ClusterUnknown:
    """The explicit no-fact result; an unavailable fact never becomes zero exposure."""

    reason: ClusterUnknownReason

    def __post_init__(self) -> None:
        if not isinstance(self.reason, ClusterUnknownReason):
            raise TypeError("the reason is a ClusterUnknownReason")


@dataclass(frozen=True, slots=True, kw_only=True)
class ClusterBinding:
    """One position's P4 cluster, use, cap, excess, drift and count of open long positions."""

    cluster: str
    cluster_longs: int
    cluster_cap_drift: bool
    used: Decimal
    cap: Decimal
    excess: Decimal

    def manage_facts(self, base: ManageFacts) -> ManageFacts:
        """Replace the two cluster facts; all observed market fields stay the caller's."""
        return replace(
            base,
            cluster_longs=self.cluster_longs,
            cluster_cap_drift=self.cluster_cap_drift,
        )


def member_key(instrument: InstrumentKey, side: PositionDirection) -> str:
    """The instrument-and-side key of an actual open position."""
    if not isinstance(instrument, InstrumentKey):
        raise TypeError("a position is named by an InstrumentKey")
    if side not in (PositionDirection.LONG, PositionDirection.SHORT):
        raise ValueError("a position is LONG or SHORT")
    return f"{instrument.text}{MEMBER_KEY_SEPARATOR}{side.value}"


def cluster_cap(metrics: BookMetrics, limits: RiskLimitSet) -> Decimal:
    """The unchanged exact limit of P4's ``LIMIT_CORRELATION`` cap-headroom row."""
    return _EXACT.multiply(limits.max_cluster_risk_fraction, metrics.equity)


def _position_rows(metrics: BookMetrics) -> Mapping[str, tuple[Exposure, ...]]:
    """The POSITION rows of the scope grouped by instrument and side."""
    found: dict[str, list[Exposure]] = {}
    for row in metrics.exposures:
        key = row.key
        if row.kind is ExposureKind.POSITION and key is not None:
            found.setdefault(member_key(key, row.side), []).append(row)
    return {name: tuple(rows) for name, rows in found.items()}


def bind_cluster(
    metrics: BookMetrics | None,
    limits: RiskLimitSet,
    *,
    instrument: InstrumentKey,
    side: PositionDirection,
) -> ClusterBinding | ClusterUnknown:
    """Read actual PM-7 facts without an automatic reduction policy or producer."""
    own_key = member_key(instrument, side)
    if metrics is None:
        return ClusterUnknown(ClusterUnknownReason.BOOK_UNAVAILABLE)
    positions = _position_rows(metrics)
    own = positions.get(own_key)
    if own is None:
        return ClusterUnknown(ClusterUnknownReason.POSITION_NOT_IN_BOOK)
    cluster = own[0].cluster
    used = metrics.clusters.get(cluster)
    if used is None or any(row.cluster != cluster for row in own):
        return ClusterUnknown(ClusterUnknownReason.CLUSTER_NOT_IN_BOOK)
    cap = cluster_cap(metrics, limits)
    excess = _EXACT.subtract(used, cap)
    longs = sum(
        1
        for rows in positions.values()
        if rows[0].cluster == cluster and rows[0].side is PositionDirection.LONG
    )
    return ClusterBinding(
        cluster=cluster,
        cluster_longs=longs,
        cluster_cap_drift=excess > 0,
        used=used,
        cap=cap,
        excess=excess,
    )
