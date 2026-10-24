"""KR12 observed settlement/flow composition over the native Phase4 state-event CAS.

No network, host clock or mail transport lives here. The collector supplies original facts;
mail.send is an injected fixed-template port (actual delivery/templates remain KR15/P17).
"""

from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Context, Decimal
from fractions import Fraction
from typing import Literal, Protocol
from types import MappingProxyType

from trader.risk.inputs import RiskCollector
from trader.risk.memory_store import BookSnapshot, MemoryRiskRepository, PreparedStateEvents, StateEventsCommitted
from trader_domain.risk_aggregate import (
    AggregateError,
    SettlementValuation,
    aggregate_valuation,
    pool_equity_agg,
    pool_equity_last,
    settlement_last_price,
    settlement_reading,
)
from trader_domain.risk_book import BookTerms, RiskScope
from trader_domain.risk_inputs import RiskInputs, SettlementPool
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_records import RecordKind, RiskEventRecord, RiskStateRecord
from trader_domain.risk_state import (
    RiskObservation,
    RiskPolicy,
    RiskState,
    StateTransition,
    evaluate_trips,
    TripKind,
    to_record,
)
from trader_domain.settlement import BasisState, SettlementLimits, basis_state, quote_is_fresh
from trader_domain.venues import VenueId


@dataclass(frozen=True, slots=True)
class SettlementFlow:
    """A source-identified isolated wallet flow, not a quote move or a deposited face quantity.

    Before/after rows value the flow at the same instant. An unrealised-PnL or haircut/price
    move mixed with it is refused; its producer must separate those observations.
    """

    book: RiskBook
    flow_id: str
    before: SettlementPool
    after: SettlementPool

    def __post_init__(self) -> None:
        if type(self.book) is not RiskBook or type(self.flow_id) is not str or not 0 < len(self.flow_id) <= 128 or not self.flow_id.isascii() or any(ord(char) < 33 or ord(char) > 126 for char in self.flow_id):
            raise TypeError("a wallet flow has its exact book and nonempty original id")
        for snapshot in (self.before, self.after):
            if type(snapshot) is not SettlementPool:
                raise TypeError("a wallet flow retains its original component snapshots")
            SettlementPool.model_validate(snapshot.model_dump())
        if self.before.as_of_utc_ns > self.after.as_of_utc_ns:
            raise ValueError("a wallet flow's moments are ordered")
        before_loss = Fraction(self.before.margin_equity) - Fraction(self.before.collateral_value)
        after_loss = Fraction(self.after.margin_equity) - Fraction(self.after.collateral_value)
        if before_loss != after_loss:
            raise ValueError("a wallet flow cannot include an unrealised PnL change")
        before = {row.asset: row for row in self.before.currencies}
        for row in self.after.currencies:
            prior = before.get(row.asset)
            if prior is not None and prior.quantity and row.quantity and (
                Fraction(prior.value) / Fraction(prior.quantity) != Fraction(row.value) / Fraction(row.quantity)
                or Fraction(prior.collateral) / Fraction(prior.value) != Fraction(row.collateral) / Fraction(row.value)
            ):
                raise ValueError("separate price/haircut changes from a wallet flow")


@dataclass(frozen=True, slots=True)
class SettlementNotice:
    """Only the fixed KR12 template/condition fields; no arbitrary body or venue URL."""

    template: Literal["KR_BASIS_EXTREME", "KR_FX_UNKNOWN_BLOCK"]
    condition_key: Literal["KRAKEN_BASIS", "KRAKEN_FX_UNKNOWN"]
    fields: Mapping[str, Decimal | int]

    def __post_init__(self) -> None:
        expected = {"KR_BASIS_EXTREME": "KRAKEN_BASIS", "KR_FX_UNKNOWN_BLOCK": "KRAKEN_FX_UNKNOWN"}
        if expected.get(self.template) != self.condition_key:
            raise ValueError("settlement notice names its fixed template and condition")
        allowed = {"p", "p_age_s"} if self.template == "KR_BASIS_EXTREME" else {"p_last", "p_age_s"}
        if self.template == "KR_BASIS_EXTREME":
            allowed |= {prefix+venue.value.lower() for venue in VenueId for prefix in ("usdt_", "usd_")}
            if "p" not in self.fields:
                raise ValueError("EXTREME has its original observed p")
            for venue in VenueId:
                if ("usdt_"+venue.value.lower() in self.fields) != ("usd_"+venue.value.lower() in self.fields):
                    raise ValueError("settlement notice balances are fixed per-venue pairs")
        if set(self.fields)-allowed or type(self.fields.get("p_age_s")) is not int or self.fields["p_age_s"] < 0:
            raise ValueError("settlement notice fields are the exact template fields")
        for key,value in self.fields.items():
            if key != "p_age_s" and (type(value) is not Decimal or not value.is_finite()):
                raise TypeError("settlement notice amounts/prices are exact Decimals")
        object.__setattr__(self,"fields",MappingProxyType(dict(self.fields)))


class SettlementMail(Protocol):
    """Native fixed-template mail.send seam; a fake is sufficient for offline verification."""

    def send(self, notice: SettlementNotice) -> None:
        """Send the URGENT notice; failures remain in the driver's undelivered outbox."""
        ...


@dataclass(frozen=True, slots=True)
class SettlementPublication:
    """Native publication succeeded before any notice is handed to mail.send."""

    committed: StateEventsCommitted
    transitions: tuple[StateTransition, ...]
    notices: tuple[SettlementNotice, ...]


@dataclass(frozen=True, slots=True)
class SettlementFlowAmounts:
    """Explicit purposes, KR PLAN415–418/1554: never substitute one for another.

    R books the adverse approval-equity delta. NAV units use the p_last/par trip-equity
    delta. Therefore stored trip-ledger R minus trip equity need NOT be flow-neutral;
    approval-projection R-E and trip NAV/drawdown have their respective neutrality laws.
    """

    venue_usd: Decimal
    reference_flow: Decimal
    unit_flow: Decimal


def flow_amounts(flow: SettlementFlow, inputs: RiskInputs, limits: SettlementLimits) -> SettlementFlowAmounts:
    """Venue collateral delta, authoritative Fagg for R, and separate trip-NAV unit delta."""
    if flow.book is not inputs.book:
        raise ValueError("a wallet flow belongs to its collected book")
    account = inputs.account(VenueId.KRAKEN)
    if account is None or account.settlement_pool != flow.after:
        raise ValueError("the flow must end at the original collected account snapshot")
    last = settlement_last_price(inputs, limits)
    before = pool_equity_agg(flow.before, inputs.settlement, last, inputs.now_utc_ns // 1_000_000, limits)
    after = pool_equity_agg(flow.after, inputs.settlement, last, inputs.now_utc_ns // 1_000_000, limits)
    exact = Context(prec=400)
    return SettlementFlowAmounts(
        exact.subtract(flow.after.collateral_value, flow.before.collateral_value),
        exact.subtract(after, before),
        exact.subtract(pool_equity_last(flow.after,last),pool_equity_last(flow.before,last)),
    )


def _records(transitions: tuple[StateTransition, ...], now: int, head: str) -> tuple[RiskEventRecord | RiskStateRecord, ...]:
    records: list[RiskEventRecord | RiskStateRecord] = []
    for transition in transitions:
        for event in transition.events:
            record = RiskEventRecord(record_kind=RecordKind.RISK_EVENT, prev_hash=head, at_utc_ns=now, event=event).sealed()
            records.append(record)
            head = record.record_hash
    for transition in transitions:
        state = to_record(transition.state, at_utc_ns=now, prev_hash=head)
        records.append(state)
        head = state.record_hash
    return tuple(records)


class SettlementDriver:
    """One collector/repository/book admission root; state publication uses existing audited CAS."""

    def __init__(self, repository: MemoryRiskRepository, collector: RiskCollector, limits: SettlementLimits, policy: RiskPolicy, mail: SettlementMail) -> None:
        if type(repository) is not MemoryRiskRepository or type(collector) is not RiskCollector:
            raise TypeError("settlement uses the exact native repository and collector")
        if collector._repository is not repository:  # noqa: SLF001 - retain one native composition root
            raise ValueError("settlement collector and publisher must own the same repository")
        if type(limits) is not SettlementLimits or type(policy) is not RiskPolicy:
            raise TypeError("settlement uses the existing exact KR1 limits and native risk policy")
        self._repository, self._collector = repository, collector
        self._limits = SettlementLimits.model_validate(limits.model_dump())
        self._policy = RiskPolicy.model_validate(policy.model_dump())
        self._mail = mail
        self._conditions: dict[RiskBook, tuple[bool, bool]] = {}
        self._undelivered: list[SettlementNotice] = []

    @property
    def undelivered(self) -> tuple[SettlementNotice, ...]:
        """Committed notices that the delivery port refused; never a delivery success claim."""
        return tuple(self._undelivered)

    async def observe(self, book: RiskBook, *, flow: SettlementFlow | None = None) -> SettlementPublication:
        """Read original facts, project both scopes, atomically audit/publish, then notify."""
        async with self._repository.admission(book):
            snapshot = self._repository.read(book)
            if snapshot is None:
                raise AggregateError("settlement book is absent")
            inputs, terms = await self._collector.collect_book(book, snapshot.stamp)
            values = aggregate_valuation(inputs, terms, self._limits, max_state_age_ns=terms.max_account_age_ns)
            reading = settlement_reading(inputs, self._limits)
            venue_flow, whole_flow = (Decimal(0), Decimal(0)) if flow is None else flow_amounts(flow, inputs, self._limits)
            transitions = []
            for state in snapshot.states:
                if state.scope.venue is None:
                    equity, amount = values.trip_equity, whole_flow
                    estimated = values.estimated_account
                elif state.scope.venue is VenueId.KRAKEN:
                    account = inputs.account(VenueId.KRAKEN)
                    if account is None or account.settlement_pool is None:
                        raise AggregateError("Kraken settlement account is absent")
                    equity = min(account.settlement_pool.collateral_value, account.settlement_pool.margin_equity)
                    amount, estimated = venue_flow, not account.reconciled or not 0 <= inputs.now_utc_ns-account.as_of_utc_ns <= terms.max_account_age_ns
                else:
                    continue
                transitions.append(evaluate_trips(state, RiskObservation(now_ns=inputs.now_utc_ns, equity=max(Decimal(0), equity), flow=amount, flow_id=None if flow is None else flow.flow_id, estimated=estimated), self._policy))
            if not any(t.state.scope == RiskScope.aggregate() for t in transitions):
                raise AggregateError("settlement needs its native aggregate state slot")
            batch = tuple(transitions)
            committed = self._repository.commit_state_events(PreparedStateEvents(snapshot.stamp, tuple(t.state for t in batch), _records(batch, inputs.now_utc_ns, snapshot.stamp.audit_head)))
            if type(committed) is not StateEventsCommitted:
                raise AggregateError("settlement publication moved; collect again")
            aggregate = next(t.state for t in batch if t.state.scope.venue is None)
            threshold = Fraction(aggregate.ledger.reference_capital) * (1-Fraction(self._policy.total_loss_fraction))
            stale = not quote_is_fresh(inputs.settlement, inputs.now_utc_ns // 1_000_000, self._limits)
            conditions = (reading.state is BasisState.EXTREME, stale and Fraction(values.approval_equity) <= threshold < Fraction(values.trip_equity))
            previous = self._conditions.get(book, (False, False))
            notices: list[SettlementNotice] = []
            quote = inputs.settlement
            age = inputs.now_utc_ns // 1_000_000 - (0 if quote is None else quote.as_of_ms)
            if conditions[0] and not previous[0] and quote is not None:
                fields: dict[str, Decimal | int] = {"p": quote.usdt_usd, "p_age_s": max(0, age // 1_000)}
                for account in inputs.accounts:
                    quantity = sum((Fraction(row.quantity) for row in account.settlement_pool.currencies if row.asset.value == "USDT"), Fraction(0)) if account.settlement_pool is not None else sum((Fraction(pool.wallet_balance) for pool in account.pools if pool.asset == "USDT"), Fraction(0))
                    from decimal import Context  # noqa: PLC0415 - fixed local exact conversion

                    exact = Context(prec=400)
                    value = exact.divide(Decimal(quantity.numerator), Decimal(quantity.denominator))
                    fields["usdt_" + account.venue_id.value.lower()] = value
                    fields["usd_" + account.venue_id.value.lower()] = exact.multiply(value, quote.usdt_usd)
                notices.append(SettlementNotice("KR_BASIS_EXTREME", "KRAKEN_BASIS", fields))
            if conditions[1] and not previous[1]:
                fields = {"p_age_s": max(0, age // 1_000)}
                last = settlement_last_price(inputs, self._limits)
                if last is not None:
                    fields["p_last"] = last
                notices.append(SettlementNotice("KR_FX_UNKNOWN_BLOCK", "KRAKEN_FX_UNKNOWN", fields))
            self._conditions[book] = conditions
            for notice in notices:
                try:
                    self._mail.send(notice)
                except Exception:  # noqa: BLE001 - publication stands; failed notice remains explicit
                    self._undelivered.append(notice)
            return SettlementPublication(committed, batch, tuple(notices))
