"""KR12 observed settlement/flow composition over the native Phase4 state-event CAS.

No network, host clock or mail transport lives here. The collector supplies original facts;
mail.send is an injected fixed-template port (actual delivery/templates remain KR15/P17).
"""

from collections.abc import Mapping
from dataclasses import dataclass, replace
from decimal import Context, Decimal
from fractions import Fraction
from types import MappingProxyType
from typing import Literal, Protocol

from trader.risk.inputs import RiskCollector
from trader.risk.memory_store import (
    BookSnapshot,
    NativeRiskRepository,
    PreparedStateEvents,
    StateEventsCommitted,
    is_native_repository,
)
from trader_domain.market_quality import GlobalState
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
from trader_domain.risk_inputs import RiskInputs, SettlementPool, pool_fraction
from trader_domain.risk_intent import RiskBook
from trader_domain.risk_records import RecordKind, RiskEventRecord, RiskStateRecord
from trader_domain.risk_state import (
    RiskObservation,
    RiskPolicy,
    RiskState,
    StateTransition,
    TripKind,
    evaluate_trips,
    mark_pre_flow_equity,
    to_record,
)
from trader_domain.settlement import BasisState, SettlementLimits, basis_state, quote_is_fresh
from trader_domain.venues import VenueId

_MAX_FLOW_ID = 128
_ASCII_FIRST = 33
_ASCII_LAST = 126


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
        if (
            type(self.book) is not RiskBook
            or type(self.flow_id) is not str
            or not 0 < len(self.flow_id) <= _MAX_FLOW_ID
            or not self.flow_id.isascii()
            or any(ord(char) < _ASCII_FIRST or ord(char) > _ASCII_LAST for char in self.flow_id)
        ):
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
            if (
                prior is not None
                and prior.quantity
                and row.quantity
                and (
                    Fraction(prior.value) / Fraction(prior.quantity)
                    != Fraction(row.value) / Fraction(row.quantity)
                    or Fraction(prior.collateral) / Fraction(prior.value)
                    != Fraction(row.collateral) / Fraction(row.value)
                )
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
            allowed |= {
                prefix + venue.value.lower() for venue in VenueId for prefix in ("usdt_", "usd_")
            }
            if "p" not in self.fields:
                raise ValueError("EXTREME has its original observed p")
            for venue in VenueId:
                if ("usdt_" + venue.value.lower() in self.fields) != (
                    "usd_" + venue.value.lower() in self.fields
                ):
                    raise ValueError("settlement notice balances are fixed per-venue pairs")
        if (
            set(self.fields) - allowed
            or type(self.fields.get("p_age_s")) is not int
            or self.fields["p_age_s"] < 0
        ):
            raise ValueError("settlement notice fields are the exact template fields")
        for key, value in self.fields.items():
            if key != "p_age_s" and (type(value) is not Decimal or not value.is_finite()):
                raise TypeError("settlement notice amounts/prices are exact Decimals")
        object.__setattr__(self, "fields", MappingProxyType(dict(self.fields)))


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
    """Explicit purposes, KR PLAN415-418/1554: never substitute one for another.

    R books the adverse approval-equity delta. NAV units use the p_last/par trip-equity
    delta. Therefore stored trip-ledger R minus trip equity need NOT be flow-neutral;
    approval-projection R-E and trip NAV/drawdown have their respective neutrality laws.
    """

    venue_usd: Decimal
    reference_flow: Decimal
    unit_flow: Decimal


def flow_amounts(
    flow: SettlementFlow, inputs: RiskInputs, limits: SettlementLimits
) -> SettlementFlowAmounts:
    """Venue collateral delta, authoritative Fagg for R, and separate trip-NAV unit delta."""
    if flow.book is not inputs.book:
        raise ValueError("a wallet flow belongs to its collected book")
    account = inputs.account(VenueId.KRAKEN)
    if account is None or account.settlement_pool != flow.after:
        raise ValueError("the flow must end at the original collected account snapshot")
    last = settlement_last_price(inputs, limits)
    before = pool_equity_agg(
        flow.before, inputs.settlement, last, inputs.now_utc_ns // 1_000_000, limits
    )
    after = pool_equity_agg(
        flow.after, inputs.settlement, last, inputs.now_utc_ns // 1_000_000, limits
    )
    exact = Context(prec=400)
    return SettlementFlowAmounts(
        exact.subtract(flow.after.collateral_value, flow.before.collateral_value),
        exact.subtract(after, before),
        exact.subtract(pool_equity_last(flow.after, last), pool_equity_last(flow.before, last)),
    )


def _records(
    transitions: tuple[StateTransition, ...], now: int, head: str
) -> tuple[RiskEventRecord | RiskStateRecord, ...]:
    records: list[RiskEventRecord | RiskStateRecord] = []
    for transition in transitions:
        for event in transition.events:
            record = RiskEventRecord(
                record_kind=RecordKind.RISK_EVENT, prev_hash=head, at_utc_ns=now, event=event
            ).sealed()
            records.append(record)
            head = record.record_hash
    for transition in transitions:
        state = to_record(transition.state, at_utc_ns=now, prev_hash=head)
        records.append(state)
        head = state.record_hash
    return tuple(records)


class SettlementDriver:
    """One collector/repository/book admission root; state publication uses existing audited CAS."""

    def __init__(
        self,
        repository: NativeRiskRepository,
        collector: RiskCollector,
        limits: SettlementLimits,
        policy: RiskPolicy,
        mail: SettlementMail,
    ) -> None:
        if not is_native_repository(repository) or type(collector) is not RiskCollector:
            raise TypeError("settlement uses the exact native repository and collector")
        if collector._repository is not repository:  # noqa: SLF001 - retain one native composition root
            raise ValueError("settlement collector and publisher must own the same repository")
        if type(limits) is not SettlementLimits or type(policy) is not RiskPolicy:
            raise TypeError("settlement uses the existing exact KR1 limits and native risk policy")
        self._repository, self._collector = repository, collector
        self._venues = tuple(collector._venues)  # noqa: SLF001 - original connected native read ports
        self._publish_state = repository.commit_state_events
        self._limits = SettlementLimits.model_validate(limits.model_dump())
        self._policy = RiskPolicy.model_validate(policy.model_dump())
        configured = collector._terms  # noqa: SLF001 - retained native settings of this collector
        if (
            configured.settlement_limits != limits
            or configured.settlement_total_loss_fraction != policy.total_loss_fraction
        ):
            raise ValueError(
                "settlement observer and entry collector use the same effective policy"
            )
        if configured.gate_policy is None or configured.gate_policy.operating_max_age_ns is None:
            raise ValueError("settlement observer needs the explicit native venue-state age")
        self._state_age_ns = configured.gate_policy.operating_max_age_ns
        self._mail = mail
        self._conditions: dict[RiskBook, tuple[bool, bool]] = {}
        self._undelivered: list[SettlementNotice] = []

    @property
    def undelivered(self) -> tuple[SettlementNotice, ...]:
        """Committed notices that the delivery port refused; never a delivery success claim."""
        return tuple(self._undelivered)

    def _fx_inputs(self, inputs: RiskInputs) -> RiskInputs:
        if inputs.settlement_history is not None:
            return inputs
        # FX notices still serve him with no Kraken key. These temporary observation facts
        # never enter an old no-USD decision packet/hash (collector deliberately omits them).
        source = self._collector.settlement_view(inputs.book)
        if source is None or source.history is None:
            raise AggregateError("settlement observations are unavailable")
        history = source.history
        reading = basis_state(
            source.quote,
            inputs.now_utc_ns // 1_000_000,
            self._limits,
            history.held,
            history.since_ms,
        )
        return RiskInputs.model_validate(
            {
                **inputs.model_dump(),
                "settlement": source.quote,
                "basis": reading.state,
                "settlement_history": history,
            }
        )

    def _observation(  # noqa: PLR0913 - the two explicitly distinct flow purposes are named
        self,
        state: RiskState,
        inputs: RiskInputs,
        terms: BookTerms,
        *,
        equity: Decimal,
        unit_flow: Decimal,
        reference_flow: Decimal | None,
        flow_id: str | None,
        estimated: bool,
    ) -> RiskObservation:
        # This driver owns settlement equity, not a brain/exchange/reconciliation resume.
        # Retain all other held conditions and histories; unknown resume discussion delays.
        held = tuple(
            trip.kind
            for trip in state.trips
            if trip.condition_holds
            and trip.kind
            not in {
                TripKind.TOTAL_LOSS,
                TripKind.DRAWDOWN,
                TripKind.DAILY_LOSS,
                TripKind.LOSS_VELOCITY,
                TripKind.CONSECUTIVE_LOSSES,
                TripKind.ENGINE_FAULT,
            }
        )
        covered = tuple(
            account for account in inputs.accounts if state.scope.covers(account.venue_id)
        )
        reconciled = (
            not estimated
            and bool(covered)
            and all(
                account.reconciled
                and 0 <= inputs.now_utc_ns - account.as_of_utc_ns <= terms.max_account_age_ns
                for account in covered
            )
        )
        return RiskObservation(
            now_ns=inputs.now_utc_ns,
            equity=max(Decimal(0), equity),
            flow=unit_flow,
            reference_flow=reference_flow,
            flow_id=flow_id,
            estimated=estimated,
            positions_open=any(account.positions for account in covered),
            data_bad=state.outage_started_ns is not None
            or inputs.global_quality.state not in {GlobalState.OK, GlobalState.DEGRADED},
            no_brain=inputs.operating.ai_available is not True or TripKind.AI_FAULT in held,
            exchange_fault=TripKind.EXCHANGE_FAULT in held,
            active_conditions=held,
            outcomes=inputs.outcomes,
            # None is UNKNOWN: this read adds no closed result to the day (as before), never a
            # claim that none closed. No collector supplies RiskInputs.realized_results yet.
            realized_results=() if inputs.realized_results is None else inputs.realized_results,
            reconciled=reconciled,
            # This owner may automatically release a fresh drawdown. Fault/reconciliation/
            # liquidation own-check flags remain absent: a settlement read proves none of them.
            brain_delay=False,
            clock_usable=True,
        )

    def _transitions(
        self,
        snapshot: BookSnapshot,
        inputs: RiskInputs,
        terms: BookTerms,
        values: SettlementValuation,
        flow: SettlementFlow | None,
    ) -> tuple[StateTransition, ...]:
        amounts = (
            SettlementFlowAmounts(Decimal(0), Decimal(0), Decimal(0))
            if flow is None
            else flow_amounts(flow, inputs, self._limits)
        )
        result = []
        for stored in snapshot.states:
            state = stored
            if state.scope.venue is None:
                equity, unit, reference, estimated = (
                    values.trip_equity,
                    amounts.unit_flow,
                    amounts.reference_flow,
                    values.estimated_account,
                )
            elif state.scope.venue is VenueId.KRAKEN:
                account = inputs.account(VenueId.KRAKEN)
                if account is None or account.settlement_pool is None:
                    raise AggregateError("Kraken settlement account is absent")
                equity = min(
                    account.settlement_pool.collateral_value, account.settlement_pool.margin_equity
                )
                unit, reference = amounts.venue_usd, amounts.venue_usd
                estimated = (
                    not account.reconciled
                    or not 0 <= inputs.now_utc_ns - account.as_of_utc_ns <= terms.max_account_age_ns
                )
            else:
                continue
            if flow is not None and flow.flow_id not in state.flow_ids:
                before = max(Decimal(0), Context(prec=400).subtract(equity, unit))
                # First mark pre-flow equity at the current valuation. Then native flow changes
                # only the units/reference specified, so a quote move is never a capital flow.
                state = mark_pre_flow_equity(state, before, estimated=estimated)
            observation = self._observation(
                state,
                inputs,
                terms,
                equity=equity,
                unit_flow=unit,
                reference_flow=None if flow is None else reference,
                flow_id=None if flow is None else flow.flow_id,
                estimated=estimated,
            )
            result.append(evaluate_trips(state, observation, self._policy))
        if not any(item.state.scope == RiskScope.aggregate() for item in result):
            raise AggregateError("settlement needs its native aggregate state slot")
        return tuple(result)

    def _extreme_fields(self, inputs: RiskInputs, age: int) -> dict[str, Decimal | int]:
        quote = inputs.settlement
        if quote is None:
            raise AggregateError("EXTREME notice has its original quote")
        fields: dict[str, Decimal | int] = {"p": quote.usdt_usd, "p_age_s": age}
        exact = Context(prec=400)
        for account in inputs.accounts:
            if account.settlement_pool is not None:
                quantity = sum(
                    (
                        Fraction(row.quantity)
                        for row in account.settlement_pool.currencies
                        if row.asset.value == "USDT"
                    ),
                    Fraction(0),
                )
            else:
                quantity = sum(
                    (
                        pool_fraction(pool, "wallet_balance")
                        for pool in account.pools
                        if pool.asset == "USDT"
                    ),
                    Fraction(0),
                )
            value = exact.divide(Decimal(quantity.numerator), Decimal(quantity.denominator))
            fields["usdt_" + account.venue_id.value.lower()] = value
            fields["usd_" + account.venue_id.value.lower()] = exact.multiply(value, quote.usdt_usd)
        return fields

    def _notices(
        self, inputs: RiskInputs, values: SettlementValuation, aggregate: RiskState
    ) -> tuple[SettlementNotice, ...]:
        reading = settlement_reading(inputs, self._limits)
        threshold = Fraction(aggregate.ledger.reference_capital) * (
            1 - Fraction(self._policy.total_loss_fraction)
        )
        stale = not quote_is_fresh(inputs.settlement, inputs.now_utc_ns // 1_000_000, self._limits)
        conditions = (
            reading.state is BasisState.EXTREME,
            not values.estimated_account
            and stale
            and Fraction(values.approval_equity) <= threshold < Fraction(values.trip_equity),
        )
        previous = self._conditions.get(inputs.book, (False, False))
        quote = inputs.settlement
        age = max(
            0, (inputs.now_utc_ns // 1_000_000 - (0 if quote is None else quote.as_of_ms)) // 1_000
        )
        result = []
        if conditions[0] and not previous[0]:
            result.append(
                SettlementNotice(
                    "KR_BASIS_EXTREME", "KRAKEN_BASIS", self._extreme_fields(inputs, age)
                )
            )
        if conditions[1] and not previous[1]:
            fields: dict[str, Decimal | int] = {"p_age_s": age}
            last = settlement_last_price(inputs, self._limits)
            if last is not None:
                fields["p_last"] = last
            result.append(SettlementNotice("KR_FX_UNKNOWN_BLOCK", "KRAKEN_FX_UNKNOWN", fields))
        self._conditions[inputs.book] = conditions
        return tuple(result)

    async def observe(
        self, book: RiskBook, *, flow: SettlementFlow | None = None
    ) -> SettlementPublication:
        """Original collection -> native audit/CAS -> notice; no donated state publication."""
        async with self._repository.admission(book):
            snapshot = self._repository.read(book)
            if snapshot is None:
                raise AggregateError("settlement book is absent")
            original, terms = await self._collector.collect_book(book, snapshot.stamp)
            inputs = self._fx_inputs(original)
            values = aggregate_valuation(
                inputs, terms, self._limits, max_state_age_ns=self._state_age_ns
            )
            expected = set(self._venues) | {
                state.scope.venue for state in snapshot.states if state.scope.venue is not None
            }
            if not expected <= {account.venue_id for account in inputs.accounts}:
                # An absent original account is not a proved loss or reconciled flat book.
                # Keep the partial mark explicitly estimated; never synthesize its equity.
                values = replace(values, estimated_account=True)
            batch = self._transitions(snapshot, inputs, terms, values, flow)
            unit = PreparedStateEvents(
                snapshot.stamp,
                tuple(t.state for t in batch),
                _records(batch, inputs.now_utc_ns, snapshot.stamp.audit_head),
            )
            committed = self._publish_state(unit)
            if type(committed) is not StateEventsCommitted:
                raise AggregateError("settlement publication moved; collect again")
            aggregate = next(t.state for t in batch if t.state.scope.venue is None)
            notices = self._notices(inputs, values, aggregate)
            for notice in notices:
                try:
                    self._mail.send(notice)
                except Exception:  # noqa: BLE001 - publication stands, keep failed notice explicit
                    self._undelivered.append(notice)
            return SettlementPublication(committed, batch, notices)
