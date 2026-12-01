"""Position management (L0): one ``ManageFacts`` of one open position, assembled from an explicit
market observation and the two Phase 4 bindings (PM-1 liquidation, PM-7 cluster), and the
recompute of the liquidation facts after a funding settlement (mutation M10-43).

Owner document: the Phase 10-11 plan of 2026-10-15 (.cache/p10-design/PLAN.md), task OP15 (PM-1
    "P4's liquidation function is injected; no second product formula", PM-6, PM-7 "on
    POSITION_UPDATED and at each 1h close, read P4 BookMetrics", mutation M10-43 "no liquidation
    recompute after funding") and task OP16 "Events consumed" (the funding countdown, BTC state,
    POSITION_*, fills); the funding note F18 of that plan's verification section (STILL
    UNVERIFIED: whether a venue debits funding from the isolated wallet is measured, never
    assumed).
Filled in: Phase 11 (AR-P-11), task OP15: the assembler the bindings ``manage_liquidation`` and
    ``manage_cluster`` leave to their caller.

What is assembled, and from what (nothing is computed again here):

* the market fields (``now_ns``, ``mark``, ``atr``, ``spread``, ``cost_rt``, ``bar_closed``, the
  invalidation readings, the funding facts, the session close, the BTC shock, ``entry_working``)
  are the caller's ``MarketObservation``, copied unchanged;
* the liquidation facts are ``manage_liquidation.liquidation_reading`` of the position's
  ``MarginInputs`` (Phase 4's ``risk_money.liquidation_price``, ISOLATED);
* the three cluster fields are ``manage_cluster.bind_cluster(...).manage_facts`` of the P4
  ``BookMetrics`` and ``RiskLimitSet`` of ``BookInputs``.

Fail closed (each only withholds facts, none adds an action):

* An ISOLATED futures position whose reading has no price (NONE, IMMEDIATE, CALC_FAILURE), or
  whose cluster binding is a ``ClusterUnknown``, gives a ``FactsUnknown`` naming every reason, and
  NO ``ManageFacts``: ``liquidation=None`` never stands in for a liquidation that is not known.
  The reading travels with the result, so the caller of an IMMEDIATE reading sees it
  (``FactsUnknown.immediate``) and acts on it itself (``manage_liquidation`` docstring).
* Every position is a derivatives position with a venue liquidation: each ``ContractVenue``
  segment an ``InstrumentKey`` can name (USD-M, COIN-M, Bybit linear, OKX swap, Kraken PF) is a
  futures or perpetual segment. Its margin is ``MarginInputs``, always; nothing else (``None``, a
  "cash" marker) is accepted, so no caller lacking the margin inputs gets facts without
  liquidation. The ``FactsUnknown`` above is the only result that has no liquidation facts.
* The margin inputs, the side and the instrument must name one position: a side that is not the
  margin's, or a bracket table of another symbol or segment, raises.

The recompute after funding (M10-43): ``funding_recomputed`` applies
``manage_liquidation.liquidation_after_funding`` with the MEASURED change of the isolated wallet
(negative when the position paid; zero when the venue took the funding from elsewhere) and
assembles from that fresh reading; it returns the settled margin inputs, which are the ones in
force for every later evaluation. The reading of before the settlement is never reused.

No I/O, no clock read, no float.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum
from types import MappingProxyType
from typing import Final

from trader_domain.exchange_models import PositionDirection
from trader_domain.manage_cluster import (
    ClusterBinding,
    ClusterUnknown,
    ClusterUnknownReason,
    bind_cluster,
)
from trader_domain.manage_liquidation import (
    LiquidationReading,
    MarginInputs,
    liquidation_after_funding,
    liquidation_reading,
    with_liquidation,
)
from trader_domain.manage_vocab import (
    ContinuousFundingFacts,
    FundingFacts,
    InvalidationReading,
    ManageFacts,
)
from trader_domain.risk_book import BookMetrics
from trader_domain.risk_limits import RiskLimitSet
from trader_domain.risk_money import LiquidationStatus
from trader_domain.venues import InstrumentKey


class FactsUnknownReason(StrEnum):
    """Why no ``ManageFacts`` can be assembled for a position, in report order."""

    LIQUIDATION_NONE = "LIQUIDATION_NONE"
    """Phase 4 found no price at which the isolated position is liquidated (``NONE``)."""
    LIQUIDATION_IMMEDIATE = "LIQUIDATION_IMMEDIATE"
    """Phase 4 found the position under maintenance at every price (``IMMEDIATE``)."""
    LIQUIDATION_CALC_FAILURE = "LIQUIDATION_CALC_FAILURE"
    """Phase 4 could not estimate the price (``CALC_FAILURE``)."""
    CLUSTER_BOOK_UNAVAILABLE = "CLUSTER_BOOK_UNAVAILABLE"
    """``ClusterUnknownReason.BOOK_UNAVAILABLE``: no P4 book."""
    CLUSTER_POSITION_NOT_IN_BOOK = "CLUSTER_POSITION_NOT_IN_BOOK"
    """``ClusterUnknownReason.POSITION_NOT_IN_BOOK``."""
    CLUSTER_NOT_IN_BOOK = "CLUSTER_NOT_IN_BOOK"
    """``ClusterUnknownReason.CLUSTER_NOT_IN_BOOK``."""


LIQUIDATION_REASON: Final = MappingProxyType(
    {
        LiquidationStatus.NONE: FactsUnknownReason.LIQUIDATION_NONE,
        LiquidationStatus.IMMEDIATE: FactsUnknownReason.LIQUIDATION_IMMEDIATE,
        LiquidationStatus.CALC_FAILURE: FactsUnknownReason.LIQUIDATION_CALC_FAILURE,
    }
)
"""The reason of each Phase 4 status that carries no price (PRICE has none: it gives facts)."""

CLUSTER_REASON: Final = MappingProxyType(
    {
        ClusterUnknownReason.BOOK_UNAVAILABLE: FactsUnknownReason.CLUSTER_BOOK_UNAVAILABLE,
        ClusterUnknownReason.POSITION_NOT_IN_BOOK: FactsUnknownReason.CLUSTER_POSITION_NOT_IN_BOOK,
        ClusterUnknownReason.CLUSTER_NOT_IN_BOOK: FactsUnknownReason.CLUSTER_NOT_IN_BOOK,
    }
)
"""The reason of each ``ClusterUnknownReason``, one to one."""

_ORDER: Final = tuple(FactsUnknownReason)


@dataclass(frozen=True, slots=True, kw_only=True)
class MarketObservation:
    """The market fields of one evaluation, observed by the caller on the exchange-corrected
    clock; each is the ``ManageFacts`` field of the same name and is checked there."""

    now_ns: int
    mark: Decimal
    atr: Decimal
    spread: Decimal
    cost_rt: Decimal
    bar_closed: bool
    invalidation: tuple[InvalidationReading, ...]
    funding: FundingFacts | ContinuousFundingFacts | None
    session_close_ns: int | None
    session_close_weekend: bool
    btc_shock_down: bool
    entry_working: bool


@dataclass(frozen=True, slots=True, kw_only=True)
class BookInputs:
    """What PM-7 reads: the P4 ``metrics`` of the scope (``None``: the book could not be formed),
    the P4 ``limits``, the remaining R of the cluster's open positions by
    ``manage_cluster.member_key`` and ``manage.cluster.auto_reduce``."""

    metrics: BookMetrics | None
    limits: RiskLimitSet
    remaining_r: Mapping[str, Decimal]
    auto_reduce: bool

    def __post_init__(self) -> None:
        """Native types; the remaining R copied into a read-only mapping."""
        metrics: object = self.metrics
        if metrics is not None and not isinstance(metrics, BookMetrics):
            raise TypeError("the book metrics are P4 BookMetrics or None")
        limits: object = self.limits
        if not isinstance(limits, RiskLimitSet):
            raise TypeError("the limits are a P4 RiskLimitSet")
        remaining: object = self.remaining_r
        if not isinstance(remaining, Mapping):
            raise TypeError("the remaining R is a mapping by member key")
        if not isinstance(self.auto_reduce, bool):
            raise TypeError("auto_reduce is a bool")
        object.__setattr__(self, "remaining_r", MappingProxyType(dict(self.remaining_r)))


@dataclass(frozen=True, slots=True, kw_only=True)
class FactsUnknown:
    """The explicit no-fact result: no ``ManageFacts`` exists for the position.

    ``reasons`` names every missing input, in ``FactsUnknownReason`` order, at least one;
    ``liquidation`` is the Phase 4 reading made (always one: every position has margin inputs)
    and ``cluster`` the cluster result (a ``ClusterUnknown`` or the binding that was read)."""

    reasons: tuple[FactsUnknownReason, ...]
    liquidation: LiquidationReading
    cluster: ClusterBinding | ClusterUnknown

    def __post_init__(self) -> None:
        """At least one known reason, each once, in order; the reading that was made."""
        reasons: object = self.reasons
        if not isinstance(reasons, tuple) or not reasons:
            raise ValueError("an unknown result names at least one reason")
        for reason in self.reasons:
            if not isinstance(reason, FactsUnknownReason):
                raise TypeError("a reason is a FactsUnknownReason")
        if list(self.reasons) != sorted(set(self.reasons), key=_ORDER.index):
            raise ValueError("the reasons are unique and in FactsUnknownReason order")
        liquidation: object = self.liquidation
        if not isinstance(liquidation, LiquidationReading):
            raise TypeError("an unknown result carries the LiquidationReading that was made")

    @property
    def immediate(self) -> bool:
        """True when Phase 4 found the position under maintenance at every price: the caller acts
        on this itself (no PM-1 facts exist for it)."""
        return self.liquidation.immediate


@dataclass(frozen=True, slots=True, kw_only=True)
class FundingAssembly:
    """What a funding settlement leaves: the margin ``inputs`` in force after it and the facts (or
    the unknown) assembled from the fresh reading of those inputs."""

    inputs: MarginInputs
    facts: ManageFacts | FactsUnknown


def _check_position(
    instrument: InstrumentKey, side: PositionDirection, margin: MarginInputs
) -> None:
    if not isinstance(instrument, InstrumentKey):
        raise TypeError("a position is named by an InstrumentKey")
    if side not in (PositionDirection.LONG, PositionDirection.SHORT):
        raise ValueError("a position is LONG or SHORT")
    margin_object: object = margin
    if not isinstance(margin_object, MarginInputs):
        raise TypeError(
            "every position is a derivatives position with a venue liquidation: its margin is"
            " MarginInputs"
        )
    if margin.side is not side:
        raise ValueError("the margin inputs belong to the other side")
    if margin.table.symbol != instrument.symbol or margin.table.venue is not instrument.segment:
        raise ValueError("the bracket table belongs to another instrument")


def _base(observation: MarketObservation) -> ManageFacts:
    """The observation as facts, with no cluster and no liquidation yet (never returned)."""
    if not isinstance(observation, MarketObservation):
        raise TypeError("the observation is a MarketObservation")
    return ManageFacts(
        now_ns=observation.now_ns,
        mark=observation.mark,
        atr=observation.atr,
        spread=observation.spread,
        cost_rt=observation.cost_rt,
        bar_closed=observation.bar_closed,
        invalidation=observation.invalidation,
        funding=observation.funding,
        session_close_ns=observation.session_close_ns,
        session_close_weekend=observation.session_close_weekend,
        btc_shock_down=observation.btc_shock_down,
        cluster_longs=0,
        cluster_cap_drift=False,
        cluster_reduce=None,
        liquidation=None,
        entry_working=observation.entry_working,
    )


def _assemble(
    observation: MarketObservation,
    *,
    instrument: InstrumentKey,
    side: PositionDirection,
    reading: LiquidationReading,
    book: BookInputs,
) -> ManageFacts | FactsUnknown:
    """The facts of ``reading`` and the cluster binding of ``book``, or the unknown naming what
    is missing."""
    if not isinstance(book, BookInputs):
        raise TypeError("the book inputs are BookInputs")
    base = _base(observation)
    cluster = bind_cluster(
        book.metrics,
        book.limits,
        instrument=instrument,
        side=side,
        remaining_r=book.remaining_r,
        auto_reduce=book.auto_reduce,
    )
    if reading.facts is None or isinstance(cluster, ClusterUnknown):
        reasons: list[FactsUnknownReason] = []
        if reading.facts is None:
            reasons.append(LIQUIDATION_REASON[reading.estimate.status])
        if isinstance(cluster, ClusterUnknown):
            reasons.append(CLUSTER_REASON[cluster.reason])
        return FactsUnknown(reasons=tuple(reasons), liquidation=reading, cluster=cluster)
    return with_liquidation(cluster.manage_facts(base), reading)


def assemble_facts(
    observation: MarketObservation,
    *,
    instrument: InstrumentKey,
    side: PositionDirection,
    margin: MarginInputs,
    book: BookInputs,
) -> ManageFacts | FactsUnknown:
    """One evaluation's facts of the open position ``instrument`` / ``side``: the observation,
    PM-1's liquidation facts of ``margin`` (Phase 4's price) and PM-7's cluster facts of ``book``;
    a ``FactsUnknown`` when either binding has no facts.

    Raises:
        TypeError: an argument of the wrong type (a margin that is not ``MarginInputs``, ``None``
            included: no position is without a venue liquidation).
        ValueError: the margin inputs name another side or instrument; a field ``ManageFacts`` or
            Phase 4 refuses.
    """
    _check_position(instrument, side, margin)
    return _assemble(
        observation,
        instrument=instrument,
        side=side,
        reading=liquidation_reading(margin),
        book=book,
    )


def funding_recomputed(
    observation: MarketObservation,
    *,
    instrument: InstrumentKey,
    side: PositionDirection,
    margin: MarginInputs,
    wallet_delta: Decimal,
    book: BookInputs,
) -> FundingAssembly:
    """M10-43: the facts after a funding settlement moved the isolated wallet by the measured
    ``wallet_delta``, assembled from the liquidation facts Phase 4 computes again from the settled
    wallet, with the settled margin inputs the caller keeps from now on.

    Raises:
        TypeError: as ``assemble_facts``.
        ValueError: as ``assemble_facts``; ``wallet_delta`` not a finite Decimal.
    """
    if not isinstance(margin, MarginInputs):
        raise TypeError("a funding settlement moves the isolated wallet of MarginInputs")
    _check_position(instrument, side, margin)
    settled = liquidation_after_funding(margin, wallet_delta=wallet_delta)
    facts = _assemble(
        observation, instrument=instrument, side=side, reading=settled.reading, book=book
    )
    return FundingAssembly(inputs=settled.inputs, facts=facts)
