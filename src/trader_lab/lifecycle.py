"""Actual finite financial prefixes, kept separate from Core registration/trade binding.

The source walk consumes recorded public-call prefixes and the original Core
fill/income/order/conditional tuples. It adds native posted cash records; it
never recalculates fill PnL, fees, funding, matching or a trade identity. A closed
quantity remains candidate data until Core supplies its verified job/batch and
the actual trade binding. No report or TRADE_COMPLETED event is produced here.
"""

from dataclasses import dataclass, field, replace
from fractions import Fraction

from trader_domain.exchange_models import OrderStatus
from trader_domain.exec_ids import DispatchPurpose, Ownership
from trader_domain.lab_risk_unit import (
    FilledOriginalRiskUnitCandidate,
    filled_original_risk_unit_candidate,
    original_risk_unit_candidate,
)
from trader_domain.lab_spec import JobSpec
from trader_domain.learn_records import ExactRatio
from trader_domain.risk_inputs import InstrumentRiskSpec
from trader_domain.risk_intent import NEW_TRADE, NEW_TRADE_ACTIONS
from trader_domain.venue_core import CoreFill, CoreOrder
from trader_domain.venue_data import core_request_data
from trader_domain.venue_models import OrderRequest
from trader_lab.finance import (
    AcceptedRiskOriginal,
    ReferenceFinanceSnapshot,
    ReferenceFinancialBoundary,
)

_ACTIVE = frozenset({OrderStatus.NEW, OrderStatus.PARTIALLY_FILLED})
_EXCHANGE_CLOSE = frozenset(
    {Ownership.EXCHANGE_LIQUIDATION, Ownership.EXCHANGE_ADL, Ownership.EXCHANGE_SETTLEMENT}
)


@dataclass(frozen=True, slots=True)
class ReferenceEpisodeSource:
    """One actual entry/exit source; trade_ref stays absent when the producer said NEW."""

    accepted: AcceptedRiskOriginal
    entry_order_id: str
    entry_fill_indices: tuple[int, ...]
    exit_fill_indices: tuple[int, ...]
    funding_indices: tuple[int, ...]
    entry_quantity: ExactRatio
    exit_quantity: ExactRatio
    opening_wallet: ExactRatio
    ending_wallet: ExactRatio | None
    first_boundary: int
    last_boundary: int
    trade_ref: str | None
    missing_bindings: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class ReferenceLifecyclePrefix:
    closed: tuple[ReferenceEpisodeSource, ...]
    open_episode: ReferenceEpisodeSource | None
    consumed_boundaries: int
    issues: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class BoundReferenceClosureCandidate:
    """Exact candidate cash/R after real entry+exit, with missing trade binding explicit."""

    source: ReferenceEpisodeSource
    original_risk: FilledOriginalRiskUnitCandidate
    native_cash_change: ExactRatio
    net_r: ExactRatio
    missing_bindings: tuple[str, ...]


@dataclass(slots=True)
class _Episode:
    accepted: AcceptedRiskOriginal
    order: CoreOrder
    first: int
    last: int
    opening_wallet: Fraction
    entries: list[int] = field(default_factory=list)
    exits: list[int] = field(default_factory=list)
    funding: list[int] = field(default_factory=list)
    entry_quantity: Fraction = Fraction(0)
    exit_quantity: Fraction = Fraction(0)
    ending_wallet: Fraction | None = None

    def freeze(self) -> ReferenceEpisodeSource:
        trade_ref: str | None = self.accepted.intent.trade_ref
        missing = []
        if trade_ref == NEW_TRADE:
            trade_ref = None
            missing.append("NATIVE_TRADE_REFERENCE_MISSING")
        if self.order.status in _ACTIVE:
            missing.append("ORIGINAL_ENTRY_REMAINDER_NOT_TERMINAL")
        return ReferenceEpisodeSource(
            self.accepted,
            self.order.order_id,
            tuple(self.entries),
            tuple(self.exits),
            tuple(self.funding),
            ExactRatio.of(self.entry_quantity),
            ExactRatio.of(self.exit_quantity),
            ExactRatio.of(self.opening_wallet),
            None if self.ending_wallet is None else ExactRatio.of(self.ending_wallet),
            self.first,
            self.last,
            trade_ref,
            tuple(missing),
        )


def _posted_cash(fill: CoreFill) -> Fraction:
    return Fraction(fill.realized_pnl) - Fraction(fill.commission)


def _exit_join(snapshot: ReferenceFinanceSnapshot, episode: _Episode, order: CoreOrder) -> bool:
    if not order.request.reduce_only or order.request.side is episode.order.request.side:
        return False
    if order.ownership in _EXCHANGE_CLOSE:
        # This original flat-seeded R account has exactly the one active entry.
        return order.request.key == episode.order.request.key
    protected = any(
        algo.child_order_id == order.order_id
        and algo.request.dispatch_key.intent_id == episode.accepted.intent.intent_id
        and algo.request.key == episode.order.request.key
        for algo in snapshot.engine.algos
    )
    managed = any(
        execution.error_type is None
        and execution.native_order is not None
        and execution.native_order.order_id == order.order_id
        and execution.native_order.request == order.request
<<<<<<< HEAD
        and isinstance(execution.request, OrderRequest)
        and core_request_data(execution.request) == order.request
=======
        and execution.request == order.request
>>>>>>> 8dcc2258f73e7bf6b2123af6ed57e6c930933973
        and execution.decision.produced.state.entry == episode.accepted
        and execution.decision.produced.state.entry_order_id == episode.order.order_id
        and execution.decision.produced.state.profile is snapshot.profile
        and execution.decision.produced.intent.trade_ref
        == execution.decision.produced.state.trade_ref
        for execution in snapshot.management_executions
    )
    return protected or managed


class _MissingBindingError(ValueError):
    pass


@dataclass(slots=True)
class _PrefixWalk:
    snapshot: ReferenceFinanceSnapshot
    closed: list[ReferenceEpisodeSource] = field(default_factory=list)
    active: _Episode | None = None
    fills: int = 0
    incomes: int = 0
    consumed: int = 0
    wallet: Fraction | None = None

    def funding(self, index: int, boundary_index: int) -> Fraction:
        income = self.snapshot.engine.income[index]
        if income.income_type != "FUNDING_FEE" or (self.active is None and income.amount != 0):
            raise _MissingBindingError("FUNDING_POSITION_JOIN_MISSING")
        if self.active is not None:
            self.active.funding.append(index)
            self.active.last = boundary_index
        return Fraction(income.amount)

    def fill(self, index: int, boundary_index: int, posted: Fraction) -> _Episode | None:
        fill = self.snapshot.engine.fills[index]
        order = next(
            (item for item in self.snapshot.engine.orders if item.order_id == fill.order_id), None
        )
        if order is None:
            raise _MissingBindingError("NATIVE_FILL_ORDER_JOIN_MISSING")
        if (
            not order.request.reduce_only
            and order.ownership is Ownership.OWN
            and order.request.dispatch_key.purpose is DispatchPurpose.PRIMARY
        ):
            source = next(
                (
                    item
                    for item in self.snapshot.accepted
                    if item.intent.intent_id == order.request.dispatch_key.intent_id
                ),
                None,
            )
            if source is None or source.intent.action not in NEW_TRADE_ACTIONS:
                raise _MissingBindingError("ORIGINAL_ACCEPTED_ENTRY_MISSING")
            if self.active is None:
                self.active = _Episode(source, order, boundary_index, boundary_index, posted)
            if self.active.order.order_id != order.order_id:
                raise _MissingBindingError("MULTIPLE_ENTRY_EPISODE_BINDING_MISSING")
            self.active.entries.append(index)
            self.active.entry_quantity += Fraction(fill.quantity)
        elif self.active is not None and _exit_join(self.snapshot, self.active, order):
            self.active.exits.append(index)
            self.active.exit_quantity += Fraction(fill.quantity)
            if self.active.exit_quantity > self.active.entry_quantity:
                raise _MissingBindingError("EXIT_EXCEEDS_ACTUAL_ENTRY")
        else:
            raise _MissingBindingError("ORIGINAL_EXIT_PARENT_JOIN_MISSING")
        self.active.last = boundary_index
        if (
            self.active.entries
            and self.active.exits
            and self.active.exit_quantity == self.active.entry_quantity
        ):
            closed, self.active = self.active, None
            closed.ending_wallet = posted + _posted_cash(fill)
            return closed
        return None

    def consume(self, index: int, boundary: ReferenceFinancialBoundary) -> None:
        if boundary.error_type is not None:
            raise _MissingBindingError("FAILED_PUBLIC_FINANCIAL_OPERATION")
        if not self.fills <= boundary.fill_count <= len(
            self.snapshot.engine.fills
        ) or not self.incomes <= boundary.income_count <= len(self.snapshot.engine.income):
            raise _MissingBindingError("FINANCIAL_PREFIX_COUNTS_MISSING")
        if self.wallet is not None and self.wallet != Fraction(boundary.wallet_before):
            raise _MissingBindingError("NATIVE_WALLET_PREFIX_GAP")
        incoming = self.snapshot.engine.income[self.incomes : boundary.income_count]
        if incoming and not (
            boundary.kind == "PUBLIC_EVENT" and boundary.source_event_kind == "FUNDING_SETTLED"
        ):
            raise _MissingBindingError("NATIVE_FUNDING_CALL_ORDER_MISSING")
        prefixes = []
        cursor = self.fills
        for income in incoming:
            prefix = income.fill_count_at_income
            if prefix is None:
                raise _MissingBindingError("NATIVE_FUNDING_FILL_PREFIX_MISSING")
            if not cursor <= prefix <= boundary.fill_count:
                raise _MissingBindingError("NATIVE_FUNDING_FILL_PREFIX_OUTSIDE_CALL")
            prefixes.append(prefix)
            cursor = prefix
        previous = self.active
        if previous is not None:
            self.active = replace(
                previous,
                entries=list(previous.entries),
                exits=list(previous.exits),
                funding=list(previous.funding),
            )
        try:
            self._consume_ordered(index, boundary, tuple(prefixes))
        except _MissingBindingError:
            self.active = previous
            raise

    def _consume_ordered(
        self, index: int, boundary: ReferenceFinancialBoundary, prefixes: tuple[int, ...]
    ) -> None:
        posted, cursor = Fraction(boundary.wallet_before), self.fills
        completed = []
        for income_index, prefix in zip(
            range(self.incomes, boundary.income_count), prefixes, strict=True
        ):
            for fill_index in range(cursor, prefix):
                closed = self.fill(fill_index, index, posted)
                posted += _posted_cash(self.snapshot.engine.fills[fill_index])
                if closed is not None:
                    completed.append(closed)
            cursor = prefix
            posted += self.funding(income_index, index)
        for fill_index in range(cursor, boundary.fill_count):
            closed = self.fill(fill_index, index, posted)
            posted += _posted_cash(self.snapshot.engine.fills[fill_index])
            if closed is not None:
                completed.append(closed)
        quantity = (
            Fraction(0)
            if self.active is None
            else self.active.entry_quantity - self.active.exit_quantity
        )
        if abs(Fraction(boundary.quantity)) != quantity:
            raise _MissingBindingError("NATIVE_POSITION_PREFIX_GAP")
        if posted != Fraction(boundary.wallet_after):
            raise _MissingBindingError("UNJOINED_NATIVE_CASH_CHANGE")
        self.closed.extend(item.freeze() for item in completed)
        self.fills, self.incomes, self.consumed = (
            boundary.fill_count,
            boundary.income_count,
            index + 1,
        )
        self.wallet = posted


def reference_lifecycle_prefix(snapshot: ReferenceFinanceSnapshot) -> ReferenceLifecyclePrefix:
    """Retain completed episodes before an error/unknown tail; no timestamp tie guessing."""
    if snapshot.boundary_limit is None:
        return ReferenceLifecyclePrefix((), None, 0, ("FINANCIAL_TRACE_UNBOUND",))
    walk = _PrefixWalk(snapshot)
    issue: str | None = None
    for index, boundary in enumerate(snapshot.boundaries):
        try:
            walk.consume(index, boundary)
        except _MissingBindingError as error:
            issue = str(error)
            break
    if issue is None and (
        walk.fills != len(snapshot.engine.fills) or walk.incomes != len(snapshot.engine.income)
    ):
        issue = "UNCAPTURED_FINANCIAL_TAIL"
    return ReferenceLifecyclePrefix(
        tuple(walk.closed),
        None if walk.active is None else walk.active.freeze(),
        walk.consumed,
        () if issue is None else (issue,),
    )


def bind_reference_closure_candidate(
    source: ReferenceEpisodeSource,
    snapshot: ReferenceFinanceSnapshot,
    *,
    job: JobSpec,
    batch_id: str,
    instrument: InstrumentRiskSpec,
) -> BoundReferenceClosureCandidate | None:
    """Join original bound job/batch metadata as DATA; this attests no registration."""
    if (
        source.ending_wallet is None
        or not source.exit_fill_indices
        or source.entry_quantity.fraction() != source.exit_quantity.fraction()
    ):
        return None
    original = original_risk_unit_candidate(
        job=job,
        batch_id=batch_id,
        profile=snapshot.profile,
        decision_ns=source.accepted.at_ns,
        intent=source.accepted.intent,
        verdict=source.accepted.verdict,
        approval=source.accepted.approval,
        instrument=instrument,
    )
    risk = filled_original_risk_unit_candidate(
        original, snapshot.engine, order_id=source.entry_order_id
    )
    if (
        risk is None
        or risk.actual_entry_quantity != source.entry_quantity
        or "ORIGINAL_ENTRY_REMAINDER_NOT_TERMINAL" in source.missing_bindings
    ):
        return None
    native = sum(
        (
            _posted_cash(snapshot.engine.fills[index])
            for index in (*source.entry_fill_indices, *source.exit_fill_indices)
        ),
        Fraction(0),
    )
    native += sum(
        (Fraction(snapshot.engine.income[index].amount) for index in source.funding_indices),
        Fraction(0),
    )
    if native != source.ending_wallet.fraction() - source.opening_wallet.fraction():
        raise ValueError("actual closed quantity requires its complete joined native cash ledger")
    return BoundReferenceClosureCandidate(
        source,
        risk,
        ExactRatio.of(native),
        ExactRatio.of(native / risk.risk_unit.fraction()),
        source.missing_bindings,
    )
