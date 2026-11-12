"""Position management (L0): the PM-7 cluster facts of one open position, read from the P4 book.

Owner document: the Phase 10-11 plan of 2026-10-15 (.cache/p10-design/PLAN.md), task OP15, rule
    PM-7 ("on POSITION_UPDATED and at each 1h close, read P4 BookMetrics"; a cluster-cap drift
    gives a PORTFOLIO_RISK review and break-even at +1R; the automatic reduction only with
    ``manage.cluster.auto_reduce``, default false, Q7) and property PP-9 (every P4 limit holds
    after any action); the Phase 4 plan, task R7 (``risk_book.BookMetrics``, the cluster cap
    ``risk.limits.max_cluster_risk_fraction`` of ``cap_headroom``, code ``LIMIT_CORRELATION``).
Filled in: Phase 11 (AR-P-11), task OP15: the binding ``manage_eval`` names as not bound yet
    ("P4 BookMetrics (PM-7 reads the cluster facts as values)").

What is here: ``bind_cluster`` turns the P4 values of one scope into the three PM-7 fields of
``ManageFacts`` for one open position. Nothing of P4 is computed again:

* the cluster of the position is the ``cluster`` of its POSITION rows in ``BookMetrics.exposures``
  (``BookTerms.cluster_of``, set by ``book_exposures``);
* what the cluster uses is ``BookMetrics.clusters[cluster]`` (the P4 sum over EVERY row of the
  cluster: positions, working entries, reservations and collateral);
* the cap is the limit of ``cap_headroom``'s ``LIMIT_CORRELATION`` row, the same two P4 values in
  the same expression: ``RiskLimitSet.max_cluster_risk_fraction x BookMetrics.equity`` (P4 has no
  function that returns this cap without a candidate; the tests pin the equality against the
  real ``cap_headroom`` row);
* ``cluster_cap_drift`` is "used above the cap" with no candidate added (``cap_headroom`` admits a
  candidate while ``used + q x unit <= cap``, so a book exactly AT its cap has not drifted);
* ``cluster_longs`` counts the open LONG positions of the cluster, this one included (one per
  instrument and side; a COLLATERAL row, a working entry and a reservation are not positions);
* the members of the automatic reduction are the cluster's open positions of either side with a
  risk above zero whose price exposure P4 carries in their own rows (``ClusterMember``: the key
  ``member_key``, the remaining R the caller knows, the P4 risk of its POSITION rows as the
  contribution), and the share of this position is the one ``manage_eval.cluster_reduce_plan``
  gives for the excess ``used - cap``. Reducing such a member lowers the cluster's use by the
  reduced part of its contribution: its own rows are the only rows of the book it changes.

Decisions taken here (each only withholds an action, none adds one):

* What is not known is said, never counted as zero: no book (the caller's ``book_exposures``
  raised, for example a coin of no cluster: ``STATS_UNAVAILABLE``), no POSITION row of this
  position in the scope, or a cluster the metrics do not carry give a ``ClusterUnknown`` with its
  reason, and no ``ManageFacts`` can be made of it.
* The remaining R of a trade is management state, not a P4 value: the caller passes it per
  ``member_key``. With ``auto_reduce`` and a drift, a member whose remaining R is missing makes
  the ORDER of the reduction unknown: no share is given to anybody (``unranked`` names the
  members) and the drift still asks for the review and the break-even.
* A position row with a risk of zero cannot lower the cluster's use and is no member; it is
  still counted in ``cluster_longs``.
* A COIN-M (inverse) position is no member (``linked`` names it): P4 carries its price exposure
  in the COLLATERAL row of its coin pool (its POSITION row has ``delta`` 0 while its ``notional``
  is not 0), whose coin delta ``W + sum(side x N x CS / EP)`` changes when it is reduced. Its
  POSITION risk is therefore not what its reduction takes off the cluster: reducing a short that
  hedges the pool's coins RAISES the use (a 0.05 BTC pool with a 50-contract short uses 250 USD;
  closed, 1,500). Such a position still gets the review and the break-even of a drift, never a
  share.
* The automatic reduction plans only what it can finish: it reduces no COLLATERAL,
  WORKING_ENTRY or RESERVATION row and no linked position, so when the members' contributions
  together (``reducible``) are below the excess, no share is given to anybody (``withheld``
  NOT_COVERABLE) instead of closing every member and staying above the cap.
* Without ``auto_reduce`` the plan is empty by ``cluster_reduce_plan`` itself, so
  ``cluster_reduce`` is ``None`` (PM-7: review and break-even only).

No I/O, no clock read, no float.
"""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, replace
from decimal import ROUND_HALF_EVEN, Context, Decimal, DivisionByZero, Inexact, InvalidOperation
from enum import StrEnum
from typing import Final

from trader_domain.exchange_models import PositionDirection
from trader_domain.manage_eval import cluster_reduce_plan
from trader_domain.manage_vocab import ClusterMember, ManageFacts
from trader_domain.risk_book import BookMetrics, Exposure, ExposureKind
from trader_domain.risk_limits import RiskLimitSet
from trader_domain.venues import InstrumentKey

MEMBER_KEY_SEPARATOR: Final = ":"
"""Between the instrument's text form and the side in ``member_key``."""

_EXACT: Final = Context(
    prec=400, rounding=ROUND_HALF_EVEN, traps=[InvalidOperation, DivisionByZero, Inexact]
)
"""Sums and products of decimals (traps ``Inexact``: each is exact)."""


class ReduceWithheld(StrEnum):
    """Why a drifted cluster gives no member a share of the automatic reduction."""

    UNRANKED_MEMBER = "UNRANKED_MEMBER"
    """A member's remaining R is missing, so the order of the reduction is unknown."""
    NOT_COVERABLE = "NOT_COVERABLE"
    """The members' contributions together are below the excess: reducing every one of them
    would still leave the cluster above its cap."""


class ClusterUnknownReason(StrEnum):
    """Why the cluster facts of a position cannot be read from the book."""

    BOOK_UNAVAILABLE = "BOOK_UNAVAILABLE"
    """No metrics: the P4 book could not be formed (``BookError``), so nothing is known."""
    POSITION_NOT_IN_BOOK = "POSITION_NOT_IN_BOOK"
    """The scope's rows hold no POSITION of this instrument and side."""
    CLUSTER_NOT_IN_BOOK = "CLUSTER_NOT_IN_BOOK"
    """The metrics carry no sum for the cluster of the position's rows."""


@dataclass(frozen=True, slots=True)
class ClusterUnknown:
    """The explicit no-fact result: the PM-7 fields are NOT known (never a zero exposure)."""

    reason: ClusterUnknownReason

    def __post_init__(self) -> None:
        """A reason of the enumeration."""
        if not isinstance(self.reason, ClusterUnknownReason):
            raise TypeError("the reason is a ClusterUnknownReason")


@dataclass(frozen=True, slots=True, kw_only=True)
class ClusterBinding:
    """The PM-7 facts of one position, read from one ``BookMetrics``.

    ``cluster`` is the label of its cluster; ``used`` the P4 sum of the cluster and ``cap`` its
    cap, both in USD (``cap`` exact, not rounded); ``excess`` is ``used - cap`` (above zero
    exactly when ``cluster_cap_drift``); ``members`` the positions the automatic reduction may
    reduce, in key order; ``unranked`` the members left out because their remaining R is
    missing; ``linked`` the positions of the cluster whose price exposure P4 carries in a
    COLLATERAL row (never members); ``reducible`` the sum of the members' contributions;
    ``withheld`` why a drift gives no share (``None`` without a drift or when the members can
    cover it); ``cluster_reduce`` the share of THIS position the reduction asks for, else
    ``None``.
    """

    cluster: str
    cluster_longs: int
    cluster_cap_drift: bool
    used: Decimal
    cap: Decimal
    excess: Decimal
    members: tuple[ClusterMember, ...]
    unranked: tuple[str, ...]
    linked: tuple[str, ...]
    reducible: Decimal
    withheld: ReduceWithheld | None
    cluster_reduce: Decimal | None

    def manage_facts(self, base: ManageFacts) -> ManageFacts:
        """``base`` with its three cluster fields replaced by these (every other field, the BTC
        shock included, stays the caller's)."""
        return replace(
            base,
            cluster_longs=self.cluster_longs,
            cluster_cap_drift=self.cluster_cap_drift,
            cluster_reduce=self.cluster_reduce,
        )


def member_key(instrument: InstrumentKey, side: PositionDirection) -> str:
    """The key of one open position in a cluster: ``<SEGMENT>:<SYMBOL>:<SIDE>`` (the two sides of
    a hedge-mode instrument are two positions).

    Raises:
        TypeError: not an instrument key.
        ValueError: a side that is not LONG or SHORT.
    """
    if not isinstance(instrument, InstrumentKey):
        raise TypeError("a position is named by an InstrumentKey")
    if side not in (PositionDirection.LONG, PositionDirection.SHORT):
        raise ValueError("a position is LONG or SHORT")
    return f"{instrument.text}{MEMBER_KEY_SEPARATOR}{side.value}"


def cluster_cap(metrics: BookMetrics, limits: RiskLimitSet) -> Decimal:
    """The cluster cap of the scope in USD, exact: the limit of ``cap_headroom``'s
    ``LIMIT_CORRELATION`` row before its rounding (``max_cluster_risk_fraction x equity``)."""
    return _EXACT.multiply(limits.max_cluster_risk_fraction, metrics.equity)


def _position_rows(metrics: BookMetrics) -> Mapping[str, tuple[Exposure, ...]]:
    """The POSITION rows of the scope by ``member_key``."""
    found: dict[str, list[Exposure]] = {}
    for row in metrics.exposures:
        key = row.key
        if row.kind is ExposureKind.POSITION and key is not None:
            found.setdefault(member_key(key, row.side), []).append(row)
    return {name: tuple(rows) for name, rows in found.items()}


def _collateral_linked(rows: tuple[Exposure, ...]) -> bool:
    """True when P4 does not carry the price exposure of these POSITION rows in the rows
    themselves (a COIN-M position: ``delta`` 0, its exposure is in the pool's COLLATERAL row)."""
    return any(row.delta != row.notional for row in rows)


def _sum(values: Iterable[Decimal]) -> Decimal:
    total = Decimal(0)
    for value in values:
        total = _EXACT.add(total, value)
    return total


def _risk(rows: tuple[Exposure, ...]) -> Decimal:
    return _sum(row.risk for row in rows)


def bind_cluster(
    metrics: BookMetrics | None,
    limits: RiskLimitSet,
    *,
    instrument: InstrumentKey,
    side: PositionDirection,
    remaining_r: Mapping[str, Decimal],
    auto_reduce: bool,
) -> ClusterBinding | ClusterUnknown:
    """PM-7: the cluster facts of the open position ``instrument`` / ``side`` in the book
    ``metrics`` (``None``: the book could not be formed) under ``limits``.

    ``remaining_r`` holds the remaining R of the cluster's open positions by ``member_key``
    (other keys are ignored); ``auto_reduce`` is ``manage.cluster.auto_reduce`` (Q7).

    Raises:
        TypeError: ``auto_reduce`` is not a bool, or the key or the side is malformed.
        ValueError: a remaining R that is not a finite decimal (``ClusterMember``).
    """
    if not isinstance(auto_reduce, bool):
        raise TypeError("auto_reduce is a bool")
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
    in_cluster = {name: rows for name, rows in positions.items() if rows[0].cluster == cluster}
    longs = sum(1 for rows in in_cluster.values() if rows[0].side is PositionDirection.LONG)
    members: list[ClusterMember] = []
    unranked: list[str] = []
    linked: list[str] = []
    for name in sorted(in_cluster):
        if _collateral_linked(in_cluster[name]):
            linked.append(name)
            continue
        contribution = _risk(in_cluster[name])
        if contribution <= 0:
            continue
        if name not in remaining_r:
            unranked.append(name)
            continue
        members.append(
            ClusterMember(key=name, remaining_r=remaining_r[name], contribution=contribution)
        )
    reducible = _sum(member.contribution for member in members)
    drift = excess > 0
    withheld = None
    if drift and unranked:
        withheld = ReduceWithheld.UNRANKED_MEMBER
    elif drift and reducible < excess:
        withheld = ReduceWithheld.NOT_COVERABLE
    share = None
    if drift and withheld is None:
        plan = dict(cluster_reduce_plan(members, excess, auto_reduce=auto_reduce))
        share = plan.get(own_key)
    return ClusterBinding(
        cluster=cluster,
        cluster_longs=longs,
        cluster_cap_drift=drift,
        used=used,
        cap=cap,
        excess=excess,
        members=tuple(members),
        unranked=tuple(unranked),
        linked=tuple(linked),
        reducible=reducible,
        withheld=withheld,
        cluster_reduce=share,
    )
