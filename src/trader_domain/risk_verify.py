"""Independent, fail-closed approval checks (P4 R9 and amendments 8/9; multi-venue MV14b).

This module reads raw account snapshots and the recorded statistics. It does not call the
engine's sizing, exposure, cap, liquidation, CVaR or fence implementations. Fractions are used
for all comparisons; the only shared executable utility is canonical serialization.

With an AGGREGATE scope (``risk_evaluate.AggregateContext``) an approval must also hold in the
AGGREGATE layer, checked here again from the raw facts: every connected venue read, the
AGGREGATE slot and every connected venue's slot restored and no stop that covers the venue, the
C26 pause of the other venues (a withdraw permission not known to be OFF), his switch, the
one-bet rule, the manual lock and the FAST budget, then the P4 portfolio caps over every venue's
rows on ``E_agg`` (the fresh venues' equity; a stale venue's positions and working entries at no
less than ``|N| x s``, rule MV-0). The caps of one instrument or one margin pool stay the venue's
alone.
"""

from __future__ import annotations

from dataclasses import dataclass, fields, replace
from decimal import Context, Decimal
from fractions import Fraction
from hashlib import sha256
from math import ceil, floor, gcd
from typing import TYPE_CHECKING, Protocol

from trader_domain.canonical_json import canonical_sha256
from trader_domain.contract_family import (
    ContractFamily,
    ContractVenue,
    QuantityUnit,
    SessionGroup,
    UnderlyingKind,
)
from trader_domain.exchange_models import MarginType, OrderStatus, PositionDirection, SymbolStatus
from trader_domain.exchange_models import Side as OrderSide
from trader_domain.exec_ids import DispatchKey, DispatchPurpose
from trader_domain.guard_wire import (
    CeilingKey,
    PermissionState,
    VenueSwitchState,
    encode,
)
from trader_domain.market_models import SessionType
from trader_domain.market_quality import DataState, GlobalState
from trader_domain.paper_cash import PaperCashAmount
from trader_domain.paper_config import PaperConfigKeyOrigin, PaperFeeSelection
from trader_domain.risk_ceilings import PaperNativeGuardFacts
from trader_domain.risk_continuation import SliceContinuation
from trader_domain.risk_inputs import (
    BracketBasis,
    BracketSource,
    BracketTable,
    BracketTier,
    CanaryOtherVenues,
    CanarySource,
    CoinMatch,
    GuardSource,
    InstrumentRiskSpec,
    NativeAccountState,
    NativePaperSourceV2,
    PaperPoolBalance,
    PaperWorkingEntry,
    PoolBalance,
    ReconciliationStatus,
    RiskInputs,
    SettlementPool,
    TradeOutcome,
    VenueStateName,
)
from trader_domain.risk_intent import (
    IntentAction,
    IntentEffect,
    IntentOrigin,
    OrderKind,
    RiskBook,
    TradeIntent,
)
from trader_domain.risk_reservations import ReservationEventKind
from trader_domain.risk_sizing import KellyPhase
from trader_domain.risk_state import RiskState, StateStatus
from trader_domain.risk_verdict import VerdictDecision
from trader_domain.settlement import BasisState, SettlementAsset
from trader_domain.venues import MarginModel, VenueId, venue_of

if TYPE_CHECKING:
    from collections.abc import Collection, Mapping, Sequence
    from enum import Enum

    from trader_domain.guard_wire import GuardFacts
    from trader_domain.risk_evaluate import DerivedInputs, EvaluationPolicy
    from trader_domain.risk_inputs import MarketFacts
    from trader_domain.risk_limits import RiskLimitSet
    from trader_domain.risk_ports import GateAnswer
    from trader_domain.venues import InstrumentKey

_ZERO = Fraction(0)
_MONEY = Fraction(1, 100_000_000)
_RATIO = Fraction(1, 1_000_000_000_000)
_STABLE = frozenset({"USDT", "USDC", "USD1", "U"})
_ROOT_CONTEXT = Context(prec=50)
_SHA256_LENGTH = 64


class _HoldingView(Protocol):
    """One of his manual positions or orders: its instrument and its coin."""

    @property
    def key(self) -> InstrumentKey: ...
    @property
    def coin(self) -> str: ...


class _FastUseView(Protocol):
    """What the fast path holds on one venue: its fast trades and its fast loss of the day."""

    @property
    def venue(self) -> VenueId: ...
    @property
    def trades(self) -> int: ...
    @property
    def day_loss_usd(self) -> Decimal: ...


class _FastView(Protocol):
    """The FAST budget across venues: its trade limit, its daily loss cap and each venue's use."""

    @property
    def max_trades(self) -> int: ...
    @property
    def daily_loss_fraction(self) -> Decimal: ...
    @property
    def day_start_equity_usd(self) -> Decimal: ...
    @property
    def uses(self) -> tuple[_FastUseView, ...]: ...


class _AggregatePolicyView(Protocol):
    """The values of the aggregate keys: the one-bet rule, the manual lock and his switches."""

    @property
    def one_venue_per_underlying(self) -> bool: ...
    @property
    def lock_scope(self) -> Enum: ...
    @property
    def trading_enabled(self) -> Mapping[VenueId, bool]: ...


class _AggregateView(Protocol):
    """What this module reads of an AGGREGATE scope (``risk_evaluate.AggregateContext``): raw
    facts only, through their fields; none of the engine's rules is called."""

    @property
    def policy(self) -> _AggregatePolicyView: ...
    @property
    def venues(self) -> tuple[VenueId, ...]: ...
    @property
    def states(self) -> tuple[RiskState, ...]: ...
    @property
    def manual(self) -> tuple[_HoldingView, ...]: ...
    @property
    def fast(self) -> _FastView | None: ...
    @property
    def pause_cleared(self) -> tuple[VenueId, ...]: ...
    @property
    def content_hash(self) -> str: ...


def _require(condition: object) -> None:
    if not condition:
        raise ValueError("independent approval constraint failed")


def _known[T](value: T | None) -> T:
    if value is None:
        raise ValueError("missing independently required fact")
    return value


def _f(value: object) -> Fraction:
    if not isinstance(value, Decimal):
        raise TypeError("a finite exact Decimal is required")
    _require(value.is_finite())
    return Fraction(value)


def _amount(pool: PoolBalance | PaperPoolBalance, value: Decimal | PaperCashAmount) -> Fraction:
    """One exact pool amount, read here: a native PAPER amount keeps its original cash graph."""
    if type(pool) is PaperPoolBalance and type(value) is PaperCashAmount:
        return value.fraction()
    if type(pool) is PoolBalance:
        return _f(value)
    raise TypeError("an exact original native pool amount is required")


def _guard_snapshot_sha256(guard: GuardFacts | PaperNativeGuardFacts) -> str:
    """The guard snapshot hash, computed here: the wire bytes of a GuardFacts; for native PAPER
    the explicit record (version 1, the original source, the per-venue canary), after the facts
    are derived again from that source (a reflectively changed derived fact is refused)."""
    if not isinstance(guard, PaperNativeGuardFacts):
        return sha256(encode(guard)).hexdigest()
    _require(type(guard) is PaperNativeGuardFacts)
    fresh = PaperNativeGuardFacts(guard.source, guard.canary)
    _require(all(getattr(guard, item.name) == getattr(fresh, item.name) for item in fields(guard)))
    canary = (
        None
        if fresh.canary is None
        else {
            venue.value: {item.name: getattr(facts, item.name) for item in fields(facts)}
            for venue, facts in fresh.canary.items()
        }
    )
    return canonical_sha256(
        {"version": fresh.source.version, "source": fresh.source.model_dump(), "canary": canary}
    )


def _up(value: Fraction) -> Fraction:
    return ceil(value / _MONEY) * _MONEY


def _down(value: Fraction) -> Fraction:
    return floor(value / _MONEY) * _MONEY


def _ratio_down(value: Fraction) -> Fraction:
    return floor(value / _RATIO) * _RATIO


def _settlement_fresh(inputs: RiskInputs, policy: EvaluationPolicy) -> bool:
    limits = _known(policy.settlement_limits)
    quote = inputs.settlement
    return (
        quote is not None
        and 0 <= inputs.now_utc_ns // 1_000_000 - quote.as_of_ms <= limits.quote_max_age_ms
    )


def _settlement_factor(
    inputs: RiskInputs, policy: EvaluationPolicy, *, down: bool, last_only: bool = False
) -> Fraction:
    """Independent exact FX factors; no aggregate/evaluator/settlement executable helper."""
    limits = _known(policy.settlement_limits)
    history = _known(inputs.settlement_history)
    _require(history.as_of_utc_ns <= inputs.now_utc_ns)
    quote = inputs.settlement
    fresh = _settlement_fresh(inputs, policy)
    last = history.last_fresh
    price = (
        _f(quote.usdt_usd)
        if fresh and quote is not None
        else (Fraction(1) if last is None else _f(last.usdt_usd))
    )
    if fresh or last_only:
        return min(Fraction(1), 1 / price) if down else max(Fraction(1), 1 / price)
    basis = _f(limits.max_usdt_usd_basis)
    return (
        min(1 / (1 + basis), Fraction(1), 1 / price)
        if down
        else max(1 / (1 - basis), Fraction(1), 1 / price)
    )


def _settlement_equity(
    pool: SettlementPool, inputs: RiskInputs, policy: EvaluationPolicy, *, last_only: bool = False
) -> Fraction:
    usdt, collateral = _ZERO, _ZERO
    for row in pool.currencies:
        if row.asset is SettlementAsset.USDT:
            collateral += _f(row.collateral)
            if row.quantity:
                usdt += _f(row.quantity) * _f(row.collateral) / _f(row.value)
    residual = min(_f(pool.collateral_value), _f(pool.margin_equity)) - collateral
    factor = _settlement_factor(inputs, policy, down=residual >= 0, last_only=last_only)
    return _down(usdt + _down(residual * factor))


def _settlement_state(inputs: RiskInputs, policy: EvaluationPolicy) -> BasisState:
    """Independently replay the native one-level hysteresis from original history."""
    history = _known(inputs.settlement_history)
    limits = _known(policy.settlement_limits)
    _require(history.as_of_utc_ns <= inputs.now_utc_ns)
    if not _settlement_fresh(inputs, policy):
        return BasisState.UNKNOWN
    quote = _known(inputs.settlement)
    distance = abs(1 - _f(quote.usdt_usd))
    extreme, pair = _f(limits.max_usdt_usd_basis), _f(limits.two_leg_max_basis)
    level = (
        BasisState.EXTREME
        if distance >= extreme
        else (BasisState.TWO_LEG_BLOCKED if distance >= pair else BasisState.OK)
    )
    ranks = {BasisState.OK: 0, BasisState.TWO_LEG_BLOCKED: 1, BasisState.EXTREME: 2}
    held = history.held
    _require(held in ranks)
    if ranks[level] >= ranks[held]:
        return level
    half = (extreme if held is BasisState.EXTREME else pair) / 2
    if distance >= half or history.since_ms is None:
        return held
    now_ms = inputs.now_utc_ns // 1_000_000
    _require(history.since_ms <= now_ms)
    if now_ms - history.since_ms < limits.clear_s * 1_000:
        return held
    return BasisState.TWO_LEG_BLOCKED if held is BasisState.EXTREME else BasisState.OK


def _settlement_account_current(
    account: NativeAccountState, inputs: RiskInputs, policy: EvaluationPolicy
) -> bool:
    if (
        not account.reconciled
        or not 0 <= inputs.now_utc_ns - account.as_of_utc_ns <= policy.book_terms.max_account_age_ns
    ):
        return False
    if inputs.book is not RiskBook.LIVE:
        return True
    facts = inputs.activation_of(account.venue_id)
    age = _known(policy.gate_policy).operating_max_age_ns
    return (
        facts is not None
        and facts.state is not VenueStateName.UNKNOWN
        and age is not None
        and 0 <= inputs.now_utc_ns - facts.as_of_utc_ns <= age
    )


def _settlement_plain_equity(
    account: NativeAccountState, inputs: RiskInputs, policy: EvaluationPolicy
) -> Fraction:
    """Native stable/coin pools, independently resolving only original confirmed indexes."""
    indexes: dict[str, tuple[int, Fraction]] = {}
    for market in inputs.markets:
        spec = inputs.instrument(market.key)
        mapping = inputs.coin_mapping(market.key)
        if (
            spec is None
            or market.mark is None
            or mapping is None
            or mapping.match is not CoinMatch.MATCHED
            or mapping.coin is None
        ):
            continue
        if spec.quote_asset not in _STABLE | {"USD"} or mapping.multiplier not in {
            Decimal(10**power) for power in range(7)
        }:
            continue
        price = _f(market.mark.index_price) / _f(mapping.multiplier)
        at = market.mark.as_of_utc_ns
        previous = indexes.get(mapping.coin)
        if previous is None or at > previous[0] or (at == previous[0] and price < previous[1]):
            indexes[mapping.coin] = (at, price)
    equity = _ZERO
    for pool in account.pools:
        amount = min(_amount(pool, pool.wallet_balance), _amount(pool, pool.margin_balance))
        if pool.asset not in _STABLE:
            at, index = indexes[pool.asset]
            _require(0 <= inputs.now_utc_ns - at <= policy.book_terms.max_price_age_ns)
            amount *= index
        equity += _down(amount)
    return equity


def _sign(value: PositionDirection) -> int:
    _require(value in {PositionDirection.LONG, PositionDirection.SHORT})
    return 1 if value is PositionDirection.LONG else -1


def _native_notional(spec: InstrumentRiskSpec, quantity: Fraction, price: Fraction) -> Fraction:
    if spec.quantity_unit is QuantityUnit.CONTRACT_INVERSE:
        _require(spec.contract_size is not None)
        if not (spec.contract_size is not None):
            raise ValueError("missing independently required fact")
        return quantity * _f(spec.contract_size)
    scale = _f(spec.contract_value) if spec.contract_value is not None else Fraction(1)
    return quantity * scale * price


def approval_pool_requirement_usd(  # noqa: PLR0913 - original independent quantity-level facts
    *,
    spec: InstrumentRiskSpec,
    quantity: Decimal,
    entry_price: Decimal,
    side: PositionDirection,
    mark_price: Decimal,
    last_price: Decimal | None,
    nonnegative_taker_fee_rate: Decimal,
    collateral_usd_price: Fraction,
) -> Fraction:
    """The independent verifier's full-quantity opening budget, exactly in USD.

    This exposes its existing arithmetic, including its distinct approved-price
    and quantity-level rounding rules. It grants no source/freshness/approval
    authority. Callers bind the actual same-key originals independently. The
    collateral index is the exact rational retained by the verifier's own index
    selection; it is never inferred from a rounded balance or defaulted.

    Bybit/OKX notional plus fee remains a model budget, not an official cash row.
    A Binance last price is mandatory even for a long, as in the original check.
    """
    if type(spec) is not InstrumentRiskSpec or type(side) is not PositionDirection:
        raise TypeError("exact instrument and position direction are required")
    if type(spec.margin_model) is not MarginModel:
        raise TypeError("an exact margin model is required")
    if type(collateral_usd_price) is not Fraction:
        raise TypeError("an exact collateral index Fraction is required")
    if (
        type(collateral_usd_price.numerator) is not int
        or type(collateral_usd_price.denominator) is not int
    ):
        raise TypeError("collateral index fields must be exact integers")
    _require(collateral_usd_price.numerator > 0 and collateral_usd_price.denominator > 0)
    _require(gcd(collateral_usd_price.numerator, collateral_usd_price.denominator) == 1)
    index = Fraction(collateral_usd_price.numerator, collateral_usd_price.denominator)
    q, price, mark = _f(quantity), _f(entry_price), _f(mark_price)
    fee, sign = _f(nonnegative_taker_fee_rate), _sign(side)
    _require(q > 0 and price > 0 and mark > 0 and fee >= 0)
    n = _native_notional(spec, q, price)
    model = spec.margin_model.value
    if model in {"BINANCE_USDM", "BINANCE_COINM"}:
        last = _f(_known(last_price))
        _require(last > 0)
        assumed = price if sign > 0 else max(price, mark, last * Fraction(2003, 2000))
        if spec.quantity_unit is QuantityUnit.CONTRACT_INVERSE:
            cost = _up(n / min(assumed, mark) + n * max(_ZERO, -sign * (1 / price - 1 / mark)))
            return index * cost + fee * n
        return _up(q * assumed + q * max(_ZERO, -sign * (mark - price))) + fee * q * assumed
    if model in {"BYBIT_LINEAR", "OKX_SWAP"}:
        return n * (1 + fee)
    raise ValueError(f"unsupported pool cost model {model}")


class _RawGates:
    """A second implementation of entry gates, using only the recorded raw facts."""

    def __init__(
        self,
        intent: TradeIntent,
        inputs: RiskInputs,
        limits: RiskLimitSet,
        policy: EvaluationPolicy,
        aggregate: _AggregateView | None = None,
    ) -> None:
        self.intent, self.inputs, self.limits, self.policy = intent, inputs, limits, policy
        self.aggregate = aggregate
        self.gates = _known(policy.gate_policy)
        self.venue = venue_of(intent.venue)

    def _fresh(self, at: int, age: int | None) -> bool:
        return age is not None and age >= 0 and 0 <= self.inputs.now_utc_ns - at <= age

    def _model_fees(self) -> None:
        """Independently check the declared model; no native source permission follows."""
        selection, at = (
            self.policy.paper_fee_selection,
            self.policy.paper_fee_effective_at_utc_ns,
        )
        _require(type(selection) is PaperFeeSelection)
        if selection is None:
            raise ValueError("local fee selection is absent")
        _require(type(selection.source_kind) is str)
        _require(
            str(selection.source_kind) == "PAPER_CONFIGURED_MODEL"
            and selection.book in (RiskBook.PAPER, RiskBook.SIMULATION)
            and selection.book is self.intent.book
            and selection.book is self.inputs.book
            and type(at) is int
            and at >= 0
            and at <= (1 << 63) - 1
            and at <= self.inputs.now_utc_ns
            and self.gates.fee_max_age_ns is None
        )
        _require(
            type(selection.maker_origin) is PaperConfigKeyOrigin
            and type(selection.taker_origin) is PaperConfigKeyOrigin
            and selection.maker_origin.key == "paper.fee.maker_rate"
            and selection.taker_origin.key == "paper.fee.taker_rate"
        )
        maker, taker = _f(selection.maker_rate), _f(selection.taker_rate)
        _require(0 <= maker < 1 and 0 <= taker < 1)
        for row in self.inputs.fees:
            _require(
                row.as_of_utc_ns == at
                and _f(row.maker_rate) == maker
                and _f(row.taker_rate) == taker
            )

    def _operating(self) -> None:
        global_facts = self.inputs.operating
        _require(self._fresh(global_facts.as_of_utc_ns, self.gates.operating_max_age_ns))
        _require(
            global_facts.ai_available is True
            and global_facts.db_ok is True
            and global_facts.audit_ok is True
            and global_facts.malformed_ai_response is False
        )
        # Rule C26: a withdraw permission anywhere pauses every venue; with an AGGREGATE scope
        # his one tap clears the pause of the other venues, never of the venue itself (and
        # ``_aggregate`` also pauses on another venue's permission that is not known OFF).
        cleared = () if self.aggregate is None else self.aggregate.pause_cleared
        _require(
            not any(
                row.withdrawal_permission_detected is True
                and (row.venue_id is self.venue or row.venue_id not in cleared)
                for row in self.inputs.venue_operating
            )
        )
        facts = _known(self.inputs.operating_of(self.venue))
        _require(self._fresh(facts.as_of_utc_ns, self.gates.operating_max_age_ns))
        _require(
            facts.network_down is False
            and facts.exchange_degraded is False
            and facts.exchange_inconsistent is False
            and facts.reconciliation is ReconciliationStatus.CLEAN
            and facts.clock_usable is True
            and facts.withdrawal_permission_detected is False
            and not facts.position_unknown(self.intent.instrument_key)
        )
        account = self.inputs.account(self.venue)
        _require(account is not None)
        if account is None:
            raise ValueError("missing independently required account")
        _require(self._fresh(account.as_of_utc_ns, self.policy.book_terms.max_account_age_ns))
        _require(account.reconciled is True)
        _require(
            account.modes.one_way is True
            and account.modes.single_asset_ok is True
            and account.modes.trading_locked is False
        )
        if self.intent.book is RiskBook.LIVE:
            activation = _known(self.inputs.activation_of(self.venue))
            _require(self._fresh(activation.as_of_utc_ns, self.gates.operating_max_age_ns))
            _require(activation.state is VenueStateName.ACTIVE)

    def _mapping(self, key: InstrumentKey) -> None:
        mapping = _known(self.inputs.coin_mapping(key))
        _require(mapping.key == key and mapping.match is CoinMatch.MATCHED)
        _require(self._fresh(mapping.as_of_ms * 1_000_000, self.gates.instrument_max_age_ns))
        _require(mapping.coin is not None and mapping.reference_symbol is not None)
        _require(_f(mapping.multiplier) in {Fraction(10**power) for power in range(7)})
        spec = _known(self.inputs.instrument(key))
        _require(spec.quantity_unit is not QuantityUnit.CONTRACT_INVERSE or mapping.multiplier == 1)
        if key == self.intent.instrument_key:
            _require(mapping.reference_symbol == self.intent.reference_symbol)

    def _extra_mappings(self) -> None:
        # Mapping-only dependencies must not become entry quality/depth gates.
        keys = {row.key for row in self.inputs.reservations}
        keys.update(row.key for account in self.inputs.accounts for row in account.working_entries)
        assets = {
            pool.asset for account in self.inputs.accounts for pool in account.pools
        } - _STABLE
        selected: dict[str, tuple[int, Fraction, InstrumentKey]] = {}
        for market in self.inputs.markets:
            spec = self.inputs.instrument(market.key)
            mapping = self.inputs.coin_mapping(market.key)
            if (
                spec is None
                or market.mark is None
                or spec.quote_asset not in _STABLE | {"USD"}
                or mapping is None
                or mapping.match is not CoinMatch.MATCHED
                or mapping.coin is None
                or mapping.reference_symbol is None
                or mapping.multiplier not in {Decimal(10**power) for power in range(7)}
                or (spec.quantity_unit is QuantityUnit.CONTRACT_INVERSE and mapping.multiplier != 1)
            ):
                continue
            coin = mapping.coin
            at = market.mark.as_of_utc_ns
            price = _f(market.mark.index_price) / _f(mapping.multiplier)
            old = selected.get(coin)
            if old is None or at > old[0] or (at == old[0] and price < old[1]):
                selected[coin] = (at, price, market.key)
        keys.update(selected[asset][2] for asset in assets if asset in selected)
        for key in keys:
            self._mapping(key)

    def _quality(self) -> None:
        global_quality = self.inputs.global_quality
        maximum = self.policy.method.verdict_max_age_ms * 1_000_000
        _require(self._fresh(global_quality.as_of_utc_ns, maximum))
        _require(global_quality.state in {GlobalState.OK, GlobalState.DEGRADED})
        _require(not global_quality.ntc_codes)
        required = {self.intent.instrument_key}
        for account in self.inputs.accounts:
            required.update(position.key for position in account.positions)
        for key in sorted(required, key=lambda item: (item.segment.value, item.symbol)):
            self._mapping(key)
            # A held symbol's contract facts value its exposure: its spec is as stale-sensitive
            # as the candidate's (hardening H3).
            spec = _known(self.inputs.instrument(key))
            _require(self._fresh(spec.as_of_utc_ns, self.gates.instrument_max_age_ns))
            market = _known(self.inputs.market(key))
            quality = market.quality
            _require(quality.key == key and self._fresh(quality.as_of_utc_ns, maximum))
            _require(
                quality.state in {DataState.FRESH, DataState.QUIET, DataState.LAGGING}
                and quality.excluded is False
                and quality.provisional is False
                and not quality.ntc_codes
            )
            # gate_open is evidence, never an authorization. A fresh independent book
            # sample is still necessary when the aggregate did not judge a local book.
            if quality.book_judged is not True:
                depth = _known(market.liquidity.depth)
                _require(self._fresh(depth.as_of_utc_ns, self.gates.depth_snapshot_max_age_ns))
                # A measured sample only: the lab's proxy never decides on PAPER or LIVE (hand-off
                # H-5), for a held symbol as for the candidate (hardening H3).
                _require(
                    market.liquidity.source.value != "LIQUIDITY_PROXY"
                    or self.intent.book in {RiskBook.BACKTEST, RiskBook.SIMULATION}
                )
                _require(
                    depth.symbol == key.symbol
                    and _f(depth.best_bid) > 0
                    and _f(depth.best_ask) > _f(depth.best_bid)
                )

    def _instrument(self) -> None:
        spec = _known(self.inputs.instrument(self.intent.instrument_key))
        _require(self._fresh(spec.as_of_utc_ns, self.gates.instrument_max_age_ns))
        _require(
            spec.family is not ContractFamily.UNKNOWN
            and spec.family in self.limits.allowed_families
        )
        _require(spec.status is SymbolStatus.TRADING)
        control = spec.position_control_side
        if control not in {None, "NONE"}:
            account = self.inputs.account(self.venue)
            _require(account is not None)
            if account is None:
                raise ValueError("missing independently required account")
            direction = self.intent.entry_direction
            if direction is None:
                direction = next(
                    (row.direction for row in account.positions if row.key == spec.key), None
                )
            if direction is None:
                direction = next(
                    (
                        row.direction
                        for row in account.working_entries
                        if row.key == spec.key and row.client_order_id == self.intent.target_ref
                    ),
                    None,
                )
            _require(
                control in {"LONG", "SHORT"}
                and direction is not None
                and direction.value != control
            )
        if spec.family.is_delivery:
            delivery = _known(spec.delivery_ms)
            _require(
                delivery * 1_000_000 - self.inputs.now_utc_ns
                > self.limits.min_time_to_delivery_s * 1_000_000_000
            )
        rates = _known(self.inputs.fee_rates(spec.key))
        _require(
            (
                self.policy.paper_fee_selection is not None
                or self.policy.paper_fee_effective_at_utc_ns is not None
            )
            or self._fresh(rates.as_of_utc_ns, self.gates.fee_max_age_ns)
        )
        _f(rates.maker_rate)
        _f(rates.taker_rate)
        tables = [
            table
            for table in self.inputs.brackets
            if table.key == spec.key
            and (
                (
                    table.source is BracketSource.SYNTHETIC_PAPER
                    and self.intent.book is not RiskBook.LIVE
                )
                or (
                    table.as_of_utc_ns is not None
                    and self._fresh(table.as_of_utc_ns, self.gates.bracket_max_age_ns)
                )
            )
        ]
        _require(bool(tables))
        market = _known(self.inputs.market(spec.key))
        mark = _known(market.mark)
        _require(self._fresh(mark.as_of_utc_ns, self.policy.book_terms.max_price_age_ns))
        _require(_f(mark.mark_price) > 0 and _f(mark.index_price) > 0)
        if not spec.family.is_delivery:
            _f(mark.funding_rate)
            funding = next((row for row in self.policy.funding if row.key == spec.key), None)
            observed = _known(funding)
            _require(self._fresh(observed.as_of_utc_ns, self.policy.book_terms.max_price_age_ns))
            _f(observed.predicted_rate)
            _f(observed.last_rate)
        # D-17: the schedule belongs to the underlying. Only a crypto coin or index trades
        # around the clock; any other underlying waits for its session whatever the family
        # label says (hardening H3).
        if spec.family is ContractFamily.TRADIFI_PERPETUAL or spec.underlying_type not in {
            UnderlyingKind.COIN,
            UnderlyingKind.INDEX,
        }:
            self._session(spec, market)
        if self.gates.integrity_enabled and self.intent.action is not IntentAction.MOVE_PROTECTION:
            integrity = _known(market.integrity)
            _require(self._fresh(integrity.as_of_utc_ns, self.gates.integrity_max_age_ns))
            _require(integrity.flagged is False)

    def _session(self, spec: InstrumentRiskSpec, market: MarketFacts) -> None:
        _require(spec.session_group is not SessionGroup.NONE)
        _require(self._fresh(_known(market.sessions_as_of_utc_ns), self.gates.schedule_max_age_ns))
        moment = Fraction(self.inputs.now_utc_ns, 1_000_000)
        horizon = moment + self.limits.tradfi_pre_close_cutoff_s * 1000
        relevant = [
            row
            for row in _known(market.sessions)
            if row.end_ms > moment and row.start_ms <= horizon
        ]
        _require(bool(relevant))
        covered = moment
        for index, segment in enumerate(relevant):
            _require(segment.start_ms <= covered if index == 0 else segment.start_ms == covered)
            _require(segment.group is spec.session_group)
            _require(
                segment.session_type
                in {
                    SessionType.PRE_MARKET,
                    SessionType.REGULAR,
                    SessionType.AFTER_MARKET,
                    SessionType.OVERNIGHT,
                }
            )
            covered = Fraction(segment.end_ms)
        # The cutoff itself must still be inside known open coverage. Equality
        # means the next instant is unknown/closed and cannot authorize entry.
        _require(covered > horizon)

    def _guard(self) -> None:
        origin = _known(self.policy.guard_origin)
        guard = self.policy.guard
        _require(guard is not None)
        if guard is None:
            raise ValueError("missing independently required guard")
        _require(origin.book is self.intent.book)
        if type(guard) is PaperNativeGuardFacts:
            _require(
                self.intent.book is RiskBook.PAPER
                and self.inputs.native_paper is not None
                and guard.source == self.inputs.native_paper
                and origin.virtual_account_hash == guard.virtual_account_hash
            )
            _guard_snapshot_sha256(guard)
        else:
            _require(self.inputs.native_paper is None)
        facts = guard.venues[self.venue]
        if self.intent.book is RiskBook.LIVE:
            _require(
                origin.source is GuardSource.SBOX_CLIENT and origin.virtual_account_hash is None
            )
            _require(origin.canary_source is CanarySource.SBOX_LAST)
            _require(self._fresh(guard.as_of_ns, self.policy.max_guard_age_ns))
            _require(guard.live_on is True and facts.venue_switch.state is VenueSwitchState.STARTED)
            own_permission = facts.withdrawal_permission
            _require(own_permission is PermissionState.OFF)
            other_on = any(
                v.withdrawal_permission is PermissionState.ON for v in guard.venues.values()
            )
            # HumanResume has no ON-generation/current-valid attestation. Its mere
            # presence cannot prove an exception applies to the current permission.
            _require(not other_on)
        else:
            _require(
                origin.source is GuardSource.VIRTUAL_ACCOUNT
                and origin.virtual_account_hash is not None
            )
            value = _known(origin.virtual_account_hash)
            _require(
                len(value) == _SHA256_LENGTH
                and all(letter in "0123456789abcdef" for letter in value)
            )
        # Virtual-account latches belong to that book and are mandatory too. Only
        # LIVE's switch, permission and live_on controls are irrelevant virtually.
        _require(
            not guard.halt
            and not guard.total_latch
            and not guard.sbox_unstable
            and not facts.entry_blocked
            and not facts.unrestored
            and not facts.stale
            and not facts.daily_latch
            and (
                facts.drawdown_rest_until_ns is None
                or facts.drawdown_rest_until_ns <= self.inputs.now_utc_ns
            )
        )
        if self.policy.fast:
            _require(not guard.fast_latch_total and not facts.fast_latch)
        canaries = [row.canary for row in guard.venues.values()]
        _require(
            origin.canary_source
            in {CanarySource.SBOX_LAST, CanarySource.CIJ, CanarySource.UNAVAILABLE}
        )
        if any(row.active for row in canaries):
            _require(origin.canary_other_venues is not None)
        for row in canaries:
            if row.active:
                _require(row.evidence_venue is not None and row.risk_cap_fraction is not None)
                _require(0 < _f(row.risk_cap_fraction) <= 1 and row.max_positions_per_venue >= 0)
        if origin.canary_source is CanarySource.UNAVAILABLE:
            _require(
                self.intent.book is not RiskBook.LIVE and all(not row.active for row in canaries)
            )
        if origin.canary_other_venues is CanaryOtherVenues.PAUSE:
            _require(all(not row.active or row.evidence_venue is self.venue for row in canaries))

    def _aggregate(self) -> None:
        """The raw gates of the AGGREGATE layer that need no coin: the scope names this venue and
        reads every connected venue's account (an unread one holds what is unknown), its states
        are of this book, the AGGREGATE slot and every connected venue's slot are present and
        restored (a HUMAN-only stop is kept on the slot of the venue it engaged on), no stop of
        any slot covers this venue (an AGGREGATE-scoped stop covers every venue, a VENUE stop
        only its own: AMENDMENT 7), no other venue's withdraw permission is unknown or ON unless
        he cleared that venue (rule C26), and his switch of this venue is ON."""
        context = self.aggregate
        if context is None:
            return
        venue = self.venue
        _require(venue in context.venues)
        _require({account.venue_id for account in self.inputs.accounts} == set(context.venues))
        _require(all(state.book is self.intent.book for state in context.states))
        slots = {state.scope.venue: state for state in context.states}
        _require(len(slots) == len(context.states))
        for key in (None, *context.venues):
            held = slots.get(key)
            _require(held is not None and held.status is not StateStatus.UNRESTORED)
        others = set(context.venues) | {row.venue_id for row in self.inputs.venue_operating}
        for other in others - set(context.pause_cleared) - {venue}:
            facts = self.inputs.operating_of(other)
            _require(
                facts is not None
                and self._fresh(facts.as_of_utc_ns, self.gates.operating_max_age_ns)
                and facts.withdrawal_permission_detected is False
            )
        _require(
            not any(
                trip.scope.venue is None or trip.scope.venue is venue
                for state in context.states
                for trip in state.trips
            )
        )
        _require(context.policy.trading_enabled[venue] is True)

    def _settlement(self) -> None:
        account = self.inputs.account(VenueId.KRAKEN)
        if account is None or not any(pool.asset == "USD" for pool in account.pools):
            return
        _require(self.policy.settlement_limits is not None)
        state = _settlement_state(self.inputs, self.policy)
        _require(state is self.inputs.settlement_basis)
        if self.venue is VenueId.KRAKEN:
            _require(state in {BasisState.OK, BasisState.TWO_LEG_BLOCKED})
        if self.aggregate is None or _settlement_fresh(self.inputs, self.policy):
            return
        reference = next(
            s.ledger.reference_capital for s in self.aggregate.states if s.scope.venue is None
        )
        total = _f(_known(self.policy.settlement_total_loss_fraction))
        equity = _ZERO
        for account in self.inputs.accounts:
            if not _settlement_account_current(account, self.inputs, self.policy):
                continue
            if account.settlement_pool is not None:
                equity += _settlement_equity(account.settlement_pool, self.inputs, self.policy)
            else:
                equity += _settlement_plain_equity(account, self.inputs, self.policy)
        _require(equity > _f(reference) * (1 - total))

    def run(self) -> None:
        if (
            self.policy.paper_fee_selection is not None
            or self.policy.paper_fee_effective_at_utc_ns is not None
        ):
            self._model_fees()
        self._operating()
        self._extra_mappings()
        self._quality()
        self._instrument()
        self._guard()
        self._aggregate()
        self._settlement()


@dataclass(frozen=True, slots=True)
class _Row:
    key: InstrumentKey
    venue: VenueId
    coin: str
    family: ContractFamily
    sectors: tuple[str, ...]
    cluster: str
    notional: Fraction
    delta: Fraction
    risk: Fraction
    stress: Fraction
    margin: Fraction
    position: bool = False


@dataclass(frozen=True, slots=True, kw_only=True)
class _RawRow:
    spec: InstrumentRiskSpec
    side: PositionDirection
    quantity: Decimal
    price: Fraction
    stop: Decimal | None
    lever: int
    margin: Fraction | None
    isolated: bool
    carried: bool
    position: bool = False
    delta_reference: Decimal | None = None
    unverified: bool = False
    """A stale venue's own row (rule MV-0): its stop cannot be verified, so its risk is at
    least its notional times the stress move."""


@dataclass(frozen=True, slots=True)
class _Candidate:
    """The candidate's terms in the caps (``_Check._candidate``)."""

    n: Fraction
    delta: Fraction
    stress: Fraction
    total_stress: Fraction
    margin: Fraction
    coin: str
    cluster: str
    sectors: tuple[str, ...]


class _Check:
    minimum_query: bool = False

    def __init__(  # noqa: PLR0913 - the six operands, the answer and the AGGREGATE scope
        self,
        intent: TradeIntent,
        inputs: RiskInputs,
        limits: RiskLimitSet,
        state: RiskState,
        derived: DerivedInputs,
        policy: EvaluationPolicy,
        answer: GateAnswer,
        *,
        aggregate: _AggregateView | None = None,
    ) -> None:
        self._configure(intent, inputs, limits, state, derived, policy, answer, aggregate=aggregate)
        approval = _known(answer.approval)
        self.approval = approval
        self.management = False
        self.leverage = approval.target_leverage
        self.provenance = approval.provenance
        self.q = _f(approval.quantity)
        self.price = _f(approval.entry_price)
        self.stop = _f(approval.stop.trigger_price)

    def _configure(  # noqa: PLR0913 - the six operands, the answer and the AGGREGATE scope
        self,
        intent: TradeIntent,
        inputs: RiskInputs,
        limits: RiskLimitSet,
        state: RiskState,
        derived: DerivedInputs,
        policy: EvaluationPolicy,
        answer: GateAnswer,
        *,
        aggregate: _AggregateView | None,
    ) -> None:
        self.intent, self.inputs, self.limits = intent, inputs, limits
        self.state, self.derived, self.policy = state, derived, policy
        self.answer = answer
        self.aggregate = aggregate
        self.aggregate_equity: Fraction | None = None
        self.aggregate_margin = _ZERO
        self.specs = {item.key: item for item in inputs.instruments}
        self.markets = {item.key: item for item in inputs.markets}
        self.fees = {item.key: item for item in inputs.fees}
        self.spec = self.specs[intent.instrument_key]
        self.venue = self.spec.venue_id
        self.mark = self._mark(self.spec.key)
        self.fee = max(_ZERO, _f(self.fees[self.spec.key].taker_rate))
        account = self._account()
        self.equity = _ZERO
        for venue in state.scope.venues:
            own = next((a for a in inputs.accounts if a.venue_id is venue), None)
            _require(own is not None)
            if not (own is not None):
                raise ValueError("missing independently required fact")
            _require(
                own.reconciled
                and self._fresh(own.as_of_utc_ns, policy.book_terms.max_account_age_ns)
            )
            self.equity += sum(
                (
                    _down(
                        self._usd(
                            p.asset,
                            min(
                                _amount(p, p.wallet_balance),
                                _amount(p, p.margin_balance),
                            ),
                            venue=p.venue,
                        )
                    )
                    for p in own.pools
                ),
                _ZERO,
            )
        paying_equity = sum(
            (
                _down(
                    self._usd(
                        p.asset,
                        min(_amount(p, p.wallet_balance), _amount(p, p.margin_balance)),
                        venue=p.venue,
                    )
                )
                for p in account.pools
            ),
            _ZERO,
        )
        self.base = paying_equity
        if intent.book is RiskBook.LIVE and policy.live_stage.value == "CONTROLLED":
            _require(policy.reference_equity is not None)
            if not (policy.reference_equity is not None):
                raise ValueError("missing independently required fact")
            reference = _f(policy.reference_equity)
            _require(reference > 0)
            self.base = min(
                paying_equity, _down(reference * _f(limits.controlled_live_capital_fraction))
            )
        _require(self.base > 0 and self.venue in state.scope.venues)
        self._statistics()

    def _policy_hash(self) -> str:
        """The policy hash a verdict names: the policy's own, or with an AGGREGATE scope the
        hash of it and the scope's content hash together (a verdict judged without the scope,
        or on other AGGREGATE facts, names another)."""
        if self.aggregate is None:
            return self.policy.policy_hash
        return canonical_sha256(
            {"policy_hash": self.policy.policy_hash, "aggregate": self.aggregate.content_hash}
        )

    def _statistics(self) -> None:
        derived, model = self.derived, self.derived.cvar_model
        _require(model.method == self.policy.method)
        _require(derived.scenario_set_hash == model.scenarios.scenario_set_hash)
        if self.spec.family is ContractFamily.TRADIFI_PERPETUAL:
            _require(_f(_known(self.policy.open_move)) >= 0)
        if not self.spec.family.is_delivery:
            _require(self.policy.funding_intervals >= 1)
        _require(
            bool(derived.stress_moves)
            and dict(derived.stress_moves) == dict(self.policy.book_terms.stress_moves)
        )
        wanted = {self.spec.key}
        for account in self.inputs.accounts:
            wanted.update(position.key for position in account.positions)
            wanted.update(entry.key for entry in account.working_entries)
        wanted.update(reservation.key for reservation in self.inputs.reservations)
        for key in wanted:
            estimates = [item for item in derived.instruments if item.key == key]
            _require(len(estimates) == 1)
            estimate = estimates[0].volatility
            _require(
                estimate.quality.value == "OK"
                and _f(estimate.sigma_now) > 0
                and _f(estimate.sigma_ref) > 0
            )
        self._statistics_clusters()

    def _statistics_clusters(self) -> None:
        """Reconstruct connected components without the engine's union-find helper."""
        matrix = self.derived.cvar_model.matrix
        edges: dict[str, set[str]] = {coin: set() for coin in matrix.coins}
        threshold = _f(self.policy.method.cluster_rho)
        for (first, second), correlation in matrix.values.items():
            if _f(correlation) >= threshold:
                edges[first].add(second)
                edges[second].add(first)
        unseen, components = set(edges), set[frozenset[str]]()
        while unseen:
            frontier, component = {min(unseen)}, set[str]()
            while frontier:
                coin = frontier.pop()
                if coin in component:
                    continue
                component.add(coin)
                frontier.update(edges[coin] - component)
            unseen -= component
            components.add(frozenset(component))
        declared = self.policy.book_terms.clusters
        _require(
            len(declared) == len(components)
            and {frozenset(group) for group in declared} == components
        )

    def _account(self) -> NativeAccountState:
        self.indexes: dict[str, tuple[int, Fraction]] = {}
        for market in self.inputs.markets:
            spec = self.specs.get(market.key)
            if spec is None or market.mark is None or spec.quote_asset not in _STABLE | {"USD"}:
                continue
            try:
                coin, multiplier = self._identity(spec)
            except (ValueError, TypeError, ArithmeticError):
                continue
            at = market.mark.as_of_utc_ns
            price = _f(market.mark.index_price) / multiplier
            old = self.indexes.get(coin)
            if old is None or at > old[0] or (at == old[0] and price < old[1]):
                self.indexes[coin] = (at, price)
        account = next(item for item in self.inputs.accounts if item.venue_id is self.venue)
        self.held = next(
            (p for p in account.positions if p.key == self.intent.instrument_key), None
        )
        direction = self.intent.entry_direction
        if direction is None and self.held is not None:
            direction = self.held.direction
        if direction is None:
            working = next(
                entry
                for entry in account.working_entries
                if entry.key == self.intent.instrument_key
                and entry.client_order_id == self.intent.target_ref
            )
            direction = working.direction
        self.direction = direction
        self.side = _sign(direction)
        return account

    def _identity(self, spec: InstrumentRiskSpec) -> tuple[str, Fraction]:
        # Independent of the evaluator/book helpers: original mapping only.
        mapping = _known(self.inputs.coin_mapping(spec.key))
        _require(mapping.match is CoinMatch.MATCHED)
        coin = _known(mapping.coin)
        _require(mapping.reference_symbol is not None)
        multiplier = _f(mapping.multiplier)
        _require(multiplier in {Fraction(10**power) for power in range(7)})
        _require(spec.quantity_unit is not QuantityUnit.CONTRACT_INVERSE or multiplier == 1)
        return coin, multiplier

    def _coin(self, spec: InstrumentRiskSpec) -> str:
        return self._identity(spec)[0]

    def _fresh(self, at: int, age: int | None) -> bool:
        return age is not None and age >= 0 and 0 <= self.inputs.now_utc_ns - at <= age

    def _mark(self, key: InstrumentKey) -> Fraction:
        market = self.markets[key]
        _require(market.mark is not None)
        if not (market.mark is not None):
            raise ValueError("missing independently required fact")
        _require(self._fresh(market.mark.as_of_utc_ns, self.policy.book_terms.max_price_age_ns))
        return _f(market.mark.mark_price)

    def _usd(self, asset: str, amount: Fraction, *, venue: ContractVenue) -> Fraction:
        if asset in _STABLE:
            return amount
        account = self.inputs.account(VenueId.KRAKEN)
        if (
            asset == "USD"
            and venue_of(venue) is VenueId.KRAKEN
            and account is not None
            and account.settlement_pool is not None
        ):
            return amount  # native venue USD; converted separately at AGGREGATE
        at, index = self.indexes[asset]
        _require(self._fresh(at, self.policy.book_terms.max_price_age_ns))
        return amount * index

    @staticmethod
    def _size(spec: InstrumentRiskSpec, quantity: Fraction, price: Fraction) -> Fraction:
        return _native_notional(spec, quantity, price)

    def _cluster(self, coin: str) -> str:
        groups = [group for group in self.policy.book_terms.clusters if coin in group]
        _require(len(groups) == 1)
        return min(groups[0])

    def _row(self, row: _RawRow) -> _Row:
        spec, side, quantity = row.spec, row.side, row.quantity
        price, stop, lever = row.price, row.stop, row.lever
        margin, isolated, carried = row.margin, row.isolated, row.carried
        sign = _sign(side)
        q = _f(quantity)
        n = self._size(spec, q, price)
        fee = max(_ZERO, _f(self.fees[spec.key].taker_rate))
        move = _f(self.policy.book_terms.stress_moves[(self._coin(spec), side)])
        risk = n * move
        if stop is not None and sign * (price - _f(stop)) > 0:
            if spec.quantity_unit is QuantityUnit.CONTRACT_INVERSE:
                risk = n * sign * (price - _f(stop)) / price + n * fee
            else:
                coins = self._size(spec, q, Fraction(1))
                risk = coins * sign * (price - _f(stop)) + coins * _f(stop) * fee
        delta = sign * n
        if spec.quantity_unit is QuantityUnit.CONTRACT_INVERSE:
            # A9 removes the combined COLLATERAL row from ordinary caps. Restore the
            # actual held contract hedge here, without changing its separate measured D_c.
            reference = _f(_known(row.delta_reference)) if carried else price
            delta = (
                sign * n * self._usd(spec.margin_asset, Fraction(1), venue=spec.venue) / reference
            )
        stress = n * (min(move, Fraction(1, lever)) if isolated else move) + fee * n
        if row.unverified:
            risk = max(risk, _up(n) * move)
        sectors = (
            (spec.underlying_type.value,)
            if spec.family is ContractFamily.TRADIFI_PERPETUAL
            else tuple(sorted(set(spec.underlying_sub_types or ()) - {"Crypto"}))
        )
        return _Row(
            spec.key,
            spec.venue_id,
            self._coin(spec),
            spec.family,
            sectors,
            self._cluster(self._coin(spec)),
            _up(n),
            delta,
            _up(risk),
            _up(stress),
            _up(max(_ZERO, n / lever if margin is None else margin)),
            row.position,
        )

    def _duplicates(self) -> tuple[set[str], set[str]]:
        entries = [entry for a in self.inputs.accounts for entry in a.working_entries]
        skip_entries: set[str] = set()
        skip_reservations: set[str] = set()
        for reserve in self.inputs.reservations:
            for entry in entries:
                if (
                    reserve.dispatched
                    and reserve.trade_ref is not None
                    and (entry.key == reserve.key and entry.trade_ref == reserve.trade_ref)
                ):
                    if entry.quantity > reserve.quantity:
                        skip_reservations.add(reserve.reservation_id)
                    else:
                        skip_entries.add(entry.client_order_id)
        return skip_entries, skip_reservations

    def _collateral(self, account: NativeAccountState) -> dict[str, Fraction]:
        collateral: dict[str, Fraction] = {}
        for pool in account.pools:
            if (
                account.venue_id is VenueId.KRAKEN
                and pool.asset == "USD"
                and account.settlement_pool is not None
            ):
                continue
            if pool.asset in _STABLE:
                continue
            coin = _amount(pool, pool.wallet_balance)
            for position in account.positions:
                spec = self.specs[position.key]
                if spec.quantity_unit is QuantityUnit.CONTRACT_INVERSE and (
                    position.venue is pool.venue and position.margin_asset == pool.asset
                ):
                    coin += (
                        _sign(position.direction)
                        * self._size(spec, _f(position.quantity), Fraction(1))
                        / _f(position.entry_price)
                    )
            collateral[pool.asset] = collateral.get(pool.asset, _ZERO) + self._usd(
                pool.asset, coin, venue=pool.venue
            )
        return collateral

    def _rows(
        self, venues: Collection[VenueId] | None = None, stale: Collection[VenueId] = ()
    ) -> tuple[list[_Row], dict[str, Fraction]]:
        """The rows of ``venues`` (default: the venues of the decision's scope); the positions
        and working entries of a ``stale`` venue are unverified (``_RawRow.unverified``)."""
        scope = self.state.scope.venues if venues is None else venues
        if any(
            type(entry) is PaperWorkingEntry and entry.native_order_kind == "MARKET"
            for account in self.inputs.accounts
            if account.venue_id in scope
            for entry in account.working_entries
        ):
            raise ValueError(
                "native PAPER MARKET has no original price for risk-increasing calculation"
            )
        skip_entries, skip_reservations = self._duplicates()
        rows: list[_Row] = []
        collateral: dict[str, Fraction] = {}
        for account in self.inputs.accounts:
            if account.venue_id not in scope:
                continue
            unverified = account.venue_id in stale
            for position in account.positions:
                spec = self.specs[position.key]
                margin = (
                    self._usd(
                        position.margin_asset, _f(position.isolated_wallet), venue=position.venue
                    )
                    if position.isolated_wallet is not None
                    else None
                )
                rows.append(
                    self._row(
                        _RawRow(
                            spec=spec,
                            side=position.direction,
                            quantity=position.quantity,
                            price=self._mark(position.key),
                            stop=_known(_known(self.intent.protection).stop).trigger_price
                            if self._combines_held() and position.key == self.spec.key
                            else position.stop_price,
                            lever=position.leverage,
                            margin=margin,
                            isolated=position.margin_type is MarginType.ISOLATED,
                            carried=spec.quantity_unit is QuantityUnit.CONTRACT_INVERSE,
                            position=True,
                            delta_reference=position.entry_price,
                            unverified=unverified,
                        )
                    )
                )
            for coin, value in self._collateral(account).items():
                collateral[coin] = collateral.get(coin, _ZERO) + value
            rows.extend(
                self._row(
                    _RawRow(
                        spec=self.specs[entry.key],
                        side=entry.direction,
                        quantity=entry.quantity,
                        price=_f(_known(entry.price)),  # an original LIMIT price only
                        stop=entry.stop_price,
                        lever=1,
                        margin=None,
                        isolated=False,
                        carried=False,
                        unverified=unverified,
                    )
                )
                for entry in account.working_entries
                if entry.client_order_id not in skip_entries
            )
        rows.extend(
            self._row(
                _RawRow(
                    spec=self.specs[item.key],
                    side=item.direction,
                    quantity=item.quantity,
                    price=_f(item.entry_price),
                    stop=item.stop_price,
                    lever=1,
                    margin=self._usd(item.margin_asset, _f(item.margin), venue=item.venue),
                    isolated=False,
                    carried=False,
                )
            )
            for item in self.inputs.reservations
            if item.reservation_id not in skip_reservations
            and self.specs[item.key].venue_id in scope
        )
        return rows, collateral

    def _table(self) -> BracketTable:
        rank = {
            BracketSource.SIGNED_READ: 0,
            BracketSource.VENUE_PUBLIC_READ: 1,
            BracketSource.CONTRACT_INFO_PUSH: 2,
            BracketSource.SYNTHETIC_PAPER: 3,
        }
        candidates = [
            t
            for t in self.inputs.brackets
            if t.key == self.spec.key
            and (
                self.intent.book is not RiskBook.LIVE
                or t.source is not BracketSource.SYNTHETIC_PAPER
            )
            and (
                t.source is BracketSource.SYNTHETIC_PAPER
                or (
                    t.as_of_utc_ns is not None
                    and self._fresh(
                        t.as_of_utc_ns, _known(self.policy.gate_policy).bracket_max_age_ns
                    )
                )
            )
        ]
        _require(bool(candidates))
        return min(
            candidates,
            key=lambda t: (t.as_of_utc_ns is None, -(t.as_of_utc_ns or 0), rank[t.source]),
        )

    def _loss(self) -> tuple[Fraction, Fraction, Fraction]:
        spec = self.spec
        rates = self.fees[spec.key]
        _require(self.intent.order_kind is not None)
        entry_fee = max(
            _ZERO,
            _f(
                rates.maker_rate
                if self.intent.time_in_force is not None
                and self.intent.time_in_force.value == "GTX"
                else rates.taker_rate
            ),
        )
        stop_slip = self.declared * _f(self.policy.stop_slippage_bps) / 10000
        exit_price = self.declared - self.side * _f(self.policy.method.slippage_k) * stop_slip
        _require(exit_price > 0)
        phi = _ZERO
        core_rate = _ZERO
        if not spec.family.is_delivery:
            funding = next(item for item in self.policy.funding if item.key == spec.key)
            _require(self._fresh(funding.as_of_utc_ns, self.policy.max_guard_age_ns))
            phi = max(
                _ZERO, self.side * _f(funding.predicted_rate), self.side * _f(funding.last_rate)
            )
            mark = self.markets[spec.key].mark
            _require(mark is not None and mark.funding_rate is not None)
            if not (mark is not None):
                raise ValueError("missing independently required fact")
            if not (mark.funding_rate is not None):
                raise ValueError("missing independently required fact")
            core_rate = max(phi, self.side * _f(mark.funding_rate))
        carry = core_rate * self.policy.funding_intervals
        self.entry_fee, self.carry_rate = entry_fee, carry
        unit_n = self._size(spec, Fraction(1), self.price)
        if spec.quantity_unit is QuantityUnit.CONTRACT_INVERSE:
            loss = unit_n * (
                abs(self.price - exit_price) / self.price + entry_fee + self.fee + carry
            )
        else:
            coins = self._size(spec, Fraction(1), Fraction(1))
            loss = coins * (
                abs(self.price - exit_price)
                + entry_fee * self.price
                + self.fee * exit_price
                + self.price * carry
            )
        next_payment = _up(self._size(spec, self.q, self.mark) * phi)
        _require(unit_n * carry * self.q >= next_payment)
        return (
            _up(loss) if spec.quantity_unit is QuantityUnit.CONTRACT_INVERSE else loss,
            phi,
            next_payment,
        )

    def _brake(self) -> Fraction:
        intent, state, limits, method = self.intent, self.state, self.limits, self.policy.method
        estimate = next(
            item for item in self.derived.instruments if item.key == self.spec.key
        ).volatility
        _require(estimate.sigma_now is not None and estimate.sigma_ref is not None)
        if not (estimate.sigma_now is not None):
            raise ValueError("missing independently required fact")
        if not (estimate.sigma_ref is not None):
            raise ValueError("missing independently required fact")
        vol = max(
            _f(limits.vol_multiplier_floor),
            min(Fraction(1), _ratio_down(_f(estimate.sigma_ref) / _f(estimate.sigma_now))),
        )
        nav = Fraction(state.ledger.nav.numerator, state.ledger.nav.denominator)
        hwm = Fraction(state.ledger.hwm_nav.numerator, state.ledger.hwm_nav.denominator)
        depth = max(_ZERO, 1 - nav / hwm)
        start = _f(method.brake_drawdown_start)
        dd_limit = min(_f(limits.max_drawdown_fraction), _f(state.working.drawdown))
        brake_dd = Fraction(1)
        if depth > start:
            brake_dd = (
                _f(method.brake_drawdown_floor)
                if depth >= dd_limit or dd_limit <= start
                else _ratio_down(
                    1 - (1 - _f(method.brake_drawdown_floor)) * (depth - start) / (dd_limit - start)
                )
            )
        day_start = Fraction(state.day.start_nav.numerator, state.day.start_nav.denominator)
        day_loss = Fraction(1) if day_start <= 0 else max(_ZERO, 1 - nav / day_start)
        daily_limit = min(_f(limits.daily_loss_fraction), _f(state.working.daily_loss))
        _require(depth < dd_limit and day_loss < daily_limit)
        brake_day = (
            _f(method.brake_day_multiplier)
            if day_loss >= _f(method.brake_day_trigger_share) * daily_limit
            else Fraction(1)
        )
        brake_streak = (
            _f(method.brake_streak_multiplier)
            if state.consecutive_losses >= method.brake_streak_losses
            else Fraction(1)
        )
        resume = _f(state.resume_multiplier) if state.resume_remaining else Fraction(1)
        factors = [
            vol,
            brake_dd,
            brake_day,
            brake_streak,
            resume,
            *(_f(item) for item in self.policy.downward_multipliers),
        ]
        if intent.origin is IntentOrigin.AI:
            _require(self.policy.guard is not None and intent.authority_ref is not None)
            if not (self.policy.guard is not None):
                raise ValueError("missing independently required fact")
            if not (intent.authority_ref is not None):
                raise ValueError("missing independently required fact")
            factors.append(
                _f(self.policy.guard.registered_authorities[intent.authority_ref].size_factor)
            )
        market = self.markets[self.spec.key]
        scheduled = (
            self.spec.family is ContractFamily.TRADIFI_PERPETUAL
            or self.spec.underlying_type not in {UnderlyingKind.COIN, UnderlyingKind.INDEX}
        )
        if scheduled and market.sessions is not None:
            now_ms = self.inputs.now_utc_ns // 1_000_000
            transitions = {
                before.end_ms
                for before, after in zip(market.sessions, market.sessions[1:], strict=False)
                if before.session_type != after.session_type
            }
            if any(
                abs(now_ms - edge) <= method.brake_session_window_s * 1000 for edge in transitions
            ):
                factors.append(_f(method.brake_session_multiplier))
        brake = Fraction(1)
        for factor in factors:
            _require(0 <= factor <= 1)
            brake *= factor
        return brake

    def _combines_held(self) -> bool:
        return self.intent.action is IntentAction.ADD

    def _held_entry_relation(self) -> None:
        held = _known(self.held)
        _require(held.trade_ref == self.intent.trade_ref and held.direction is self.direction)

    def _trade_loss(self, unit_loss: Fraction, phi: Fraction) -> Fraction:
        if not self._combines_held():
            return self.q * unit_loss
        quantity, entry = self._guard_geometry()
        slipped = self.declared * (
            1
            - self.side
            * _f(self.policy.method.slippage_k)
            * _f(self.policy.stop_slippage_bps)
            / 10000
        )
        _require(slipped > 0)
        movement = max(_ZERO, self.side * (entry - slipped))
        notional = self._size(self.spec, quantity, entry)
        _require(
            notional * self.carry_rate >= _up(self._size(self.spec, quantity, self.mark) * phi)
        )
        if self.spec.quantity_unit is QuantityUnit.CONTRACT_INVERSE:
            return _up(notional * (movement / entry + self.entry_fee + self.fee + self.carry_rate))
        coins = self._size(self.spec, quantity, Fraction(1))
        return coins * (
            movement + self.entry_fee * entry + self.fee * slipped + entry * self.carry_rate
        )

    def _budget(self, unit_loss: Fraction) -> Fraction:
        intent, state, limits, method = self.intent, self.state, self.limits, self.policy.method
        requested = _f(limits.max_risk_per_trade_fraction)
        if not self.management and not self.minimum_query:
            sizing = _known(intent.sizing)
            requested = _f(sizing.value)
            if sizing.basis.value == "NOTIONAL_FRACTION":
                requested = _ratio_down(
                    requested * unit_loss / self._size(self.spec, Fraction(1), self.price)
                )
        bucket = next(
            (
                item.state
                for item in state.kelly
                if item.strategy_version_id == intent.strategy_version_id
            ),
            None,
        )
        kelly = min(_f(limits.initial_risk_fraction), _f(limits.max_risk_per_trade_fraction))
        if bucket is not None:
            if bucket.phase is KellyPhase.NO_EDGE and intent.book is RiskBook.LIVE:
                raise ValueError("no live Kelly edge")
            kelly = _f(bucket.cap)
        cap = min(
            requested,
            kelly,
            _f(limits.max_risk_per_trade_fraction),
            _f(state.working.risk_per_trade),
        )
        cap = _ratio_down(cap * self._brake())
        losses: list[TradeOutcome] = []
        for item in sorted(
            (o for o in self.inputs.outcomes if o.key == intent.instrument_key),
            key=lambda o: (o.closed_utc_ns, o.trade_ref),
        ):
            if item.r_net >= 0:
                losses = []
            elif (
                0
                <= self.inputs.now_utc_ns - item.closed_utc_ns
                < method.martingale_window_s * 1_000_000_000
            ):
                losses.append(item)
        if losses:
            _require(self.q <= min(_f(o.quantity) for o in losses))
            cap = min(cap, *(_f(o.risk_fraction) for o in losses))
        return cap * self.base

    def _liquidity(self) -> None:
        facts = self.markets[self.spec.key].liquidity
        _require(facts.volume is not None and facts.depth is not None and facts.top is not None)
        if not (facts.volume is not None):
            raise ValueError("missing independently required fact")
        if not (facts.depth is not None):
            raise ValueError("missing independently required fact")
        if not (facts.top is not None):
            raise ValueError("missing independently required fact")
        _require(
            self._fresh(facts.volume.as_of_utc_ns, self.policy.book_terms.max_price_age_ns)
            and self._fresh(facts.depth.as_of_utc_ns, self.policy.book_terms.max_price_age_ns)
            and self._fresh(facts.top.as_of_utc_ns, self.policy.book_terms.max_price_age_ns)
        )
        _require(
            facts.source.value != "LIQUIDITY_PROXY"
            or self.intent.book in {RiskBook.BACKTEST, RiskBook.SIMULATION}
        )
        size = self._size(self.spec, self.q, self.price)
        volume = _f(facts.volume.quote_volume_24h)
        _require(volume >= _f(self.limits.min_quote_volume_24h))
        _require(size <= _f(self.limits.max_notional_share_of_volume_24h) * volume)
        depth = _f(facts.depth.ask_notional if self.side > 0 else facts.depth.bid_notional)
        _require(size <= _f(self.limits.max_notional_share_of_depth) * depth)
        if facts.impact is not None and self._fresh(
            facts.impact.as_of_utc_ns, self.policy.book_terms.max_price_age_ns
        ):
            _require(
                _f(facts.impact.fraction_per_million_notional) * size / 1_000_000
                <= _f(self.policy.entry_slippage_bps) / 10000
            )
        estimate = next(item for item in self.derived.instruments if item.key == self.spec.key)
        _require(estimate.atr.atr is not None and estimate.atr.quality.value == "OK")
        if not (estimate.atr.atr is not None):
            raise ValueError("missing independently required fact")
        rates = self.fees[self.spec.key]
        costs = (
            max(
                _ZERO,
                _f(
                    rates.maker_rate
                    if self.intent.time_in_force is not None
                    and self.intent.time_in_force.value == "GTX"
                    else rates.taker_rate
                ),
            )
            + self.fee
        )
        if self.management:
            costs = self.fee
        distance = abs(self.price - self.declared) / self.price
        _require(
            distance
            >= max(
                _f(self.policy.method.stop_min_atr_multiple) * _f(estimate.atr.atr) / self.price,
                _f(self.policy.method.stop_min_cost_multiple) * costs,
            )
        )
        if self.policy.swing_price is not None:
            _require(self.side * (_f(self.policy.swing_price) - self.declared) > 0)

    def _cvar(self, exposures: Mapping[str, Fraction]) -> Fraction:
        model = self.derived.cvar_model
        scenarios, matrix, method = model.scenarios, model.matrix, model.method
        _require(method.cvar_alpha == Decimal("0.975"))
        _require(all(not value or coin in scenarios.sigmas for coin, value in exposures.items()))
        long = {c: n for c, n in exposures.items() if c in scenarios.coins}
        losses = [
            -sum(
                (
                    long.get(coin, _ZERO) * _f(row[index])
                    for index, coin in enumerate(scenarios.coins)
                ),
                _ZERO,
            )
            for row in scenarios.moves
        ]
        _require(bool(losses) or not any(long.values()))
        tail = _ZERO
        if losses:
            count = max(1, ceil((1 - _f(method.cvar_alpha)) * len(losses)))
            tail = sum(sorted(losses, reverse=True)[:count], _ZERO) / count
        scaled = {c: abs(n) * _f(scenarios.sigmas[c]) for c, n in long.items() if n}
        var = _ZERO
        for first, amount in scaled.items():
            for second, other in scaled.items():
                rho = (
                    Fraction(1)
                    if first == second
                    else _f(matrix.values[(first, second) if first < second else (second, first)])
                )
                var += amount * other * rho
        root = _ROOT_CONTEXT.sqrt(
            _ROOT_CONTEXT.divide(Decimal(var.numerator), Decimal(var.denominator))
        )
        multiplier = _f(method.cvar_tail_multiplier) * Fraction(11689, 5000)
        addon = (
            sum(
                (
                    abs(n) * _f(scenarios.sigmas[c])
                    for c, n in exposures.items()
                    if c in scenarios.short_history
                ),
                _ZERO,
            )
            * multiplier
        )
        return _up(max(tail, Fraction(root) * multiplier) + addon)

    def _candidate(self) -> _Candidate:
        """The candidate's own terms in every cap: notional, delta, stress, margin and its coin,
        cluster and sectors."""
        n = self._size(self.spec, self.q, self.price)
        delta = self.side * n
        if self.spec.quantity_unit is QuantityUnit.CONTRACT_INVERSE:
            reference = _f(_known(self.held).entry_price) if self.management else self.price
            delta *= (
                self._usd(self.spec.margin_asset, Fraction(1), venue=self.spec.venue) / reference
            )
        coin = self._coin(self.spec)
        move = _f(self.policy.book_terms.stress_moves[(coin, self.direction)])
        stress = n * min(move, Fraction(1, self.leverage)) + self.fee * n
        total_stress = stress if self.management else n * min(move, Fraction(1)) + self.fee * n
        margin = n / self.leverage
        if self.management:
            held = _known(self.held)
            margin = self._usd(held.margin_asset, _f(held.isolated_wallet), venue=held.venue)
        sectors = (
            (self.spec.underlying_type.value,)
            if self.spec.family is ContractFamily.TRADIFI_PERPETUAL
            else tuple(sorted(set(self.spec.underlying_sub_types or ()) - {"Crypto"}))
        )
        return _Candidate(
            n, delta, stress, total_stress, margin, coin, self._cluster(coin), sectors
        )

    def _portfolio(
        self, rows: Sequence[_Row], unit: _Candidate, loss: Fraction, equity: Fraction
    ) -> None:
        """The P4 portfolio caps on ``equity`` over ``rows`` with the candidate: the underlying,
        family, gross, net, open-risk, cluster, sector, total-stress, margin and count caps and
        the portfolio CVaR. The VENUE layer judges them on ``E_v``, the AGGREGATE layer on
        ``E_agg`` over every venue's rows."""
        limit = self.limits
        coin = [r for r in rows if r.coin == unit.coin]
        _require(
            sum((r.notional for r in coin), _ZERO) + unit.n
            <= _f(limit.max_underlying_notional_fraction) * equity
        )
        family = next(item for item in limit.families if item.family is self.spec.family)
        _require(
            sum((r.risk for r in rows if r.family is self.spec.family), _ZERO) + loss
            <= _f(family.max_risk_fraction) * equity
        )
        _require(
            sum((r.notional for r in rows), _ZERO) + unit.n
            <= _f(limit.max_gross_exposure_fraction) * equity
        )
        _require(
            abs(sum((r.delta for r in rows), _ZERO) + unit.delta)
            <= _f(limit.max_net_exposure_fraction) * equity
        )
        _require(
            sum((r.risk for r in rows), _ZERO) + loss <= _f(limit.max_open_risk_fraction) * equity
        )
        _require(
            sum((r.risk for r in rows if r.cluster == unit.cluster), _ZERO) + loss
            <= _f(limit.max_cluster_risk_fraction) * equity
        )
        for sector in unit.sectors:
            _require(
                sum((r.risk for r in rows if sector in r.sectors), _ZERO) + loss
                <= _f(limit.max_sector_risk_fraction) * equity
            )
        _require(
            sum((r.stress for r in rows), _ZERO) + unit.total_stress
            <= _f(limit.max_stress_loss_fraction) * equity
        )
        _require(
            sum((r.margin for r in rows), _ZERO) + unit.margin
            <= _f(limit.max_margin_fraction) * equity
        )
        _require(len({r.key for r in rows} | {self.spec.key}) <= limit.max_open_positions)
        exposure: dict[str, Fraction] = {}
        for row in rows:
            exposure[row.coin] = exposure.get(row.coin, _ZERO) + row.delta
        exposure[unit.coin] = exposure.get(unit.coin, _ZERO) + unit.delta
        _require(self._cvar(exposure) <= _f(limit.max_portfolio_cvar_fraction) * equity)

    def _ordinary(
        self, rows: Sequence[_Row], collateral: Mapping[str, Fraction], loss: Fraction
    ) -> None:
        unit = self._candidate()
        same = [r for r in rows if r.key == self.spec.key]
        limit = self.limits
        _require(
            sum((r.notional for r in same), _ZERO) + unit.n
            <= _f(limit.max_position_notional_fraction) * self.base
        )
        self._portfolio(rows, unit, loss, self.equity)
        _require(
            sum((r.stress for r in same), _ZERO) + unit.stress
            <= _f(limit.max_position_stress_fraction) * self.equity
        )
        own_collateral = collateral.get(unit.coin, _ZERO)
        if not self.management and own_collateral * unit.delta > 0:
            _require(
                abs(own_collateral + unit.delta)
                <= _f(limit.max_coin_collateral_fraction) * self.equity
            )
        if not self.management:
            self._pool()

    def _venue_fresh(self, account: NativeAccountState) -> bool:
        """Rule MV-0: a venue is fresh when its account is reconciled and no older than the
        account age (never from the future) and, on a LIVE book, its activation facts are known,
        not UNKNOWN, and no older than the operating age."""
        if not (
            account.reconciled
            and self._fresh(account.as_of_utc_ns, self.policy.book_terms.max_account_age_ns)
        ):
            return False
        if self.inputs.book is not RiskBook.LIVE:
            return True
        facts = self.inputs.activation_of(account.venue_id)
        age = _known(self.policy.gate_policy).operating_max_age_ns
        return (
            facts is not None
            and facts.state is not VenueStateName.UNKNOWN
            and self._fresh(facts.as_of_utc_ns, age)
        )

    def _aggregate_rules(self, unit: _Candidate) -> None:
        """The coin rules of the AGGREGATE layer: the one-bet rule (no position, working entry or
        reservation of the coin on ANOTHER venue, whatever its side), the manual lock (no manual
        trade of his on the coin, or on the instrument with the SYMBOL scope, unless this intent
        is his own) and the FAST budget across venues (a fast entry needs a known budget with
        trade and loss room left)."""
        context = _known(self.aggregate)
        policy = context.policy
        if policy.one_venue_per_underlying:
            held = {row.key for account in self.inputs.accounts for row in account.positions}
            held.update(
                row.key for account in self.inputs.accounts for row in account.working_entries
            )
            held.update(row.key for row in self.inputs.reservations)
            _require(
                not any(
                    self.specs[key].venue_id is not self.venue
                    and self._coin(self.specs[key]) == unit.coin
                    for key in held
                )
            )
        if self.intent.origin is not IntentOrigin.MANUAL:
            symbol = policy.lock_scope.value == "SYMBOL"
            _require(
                not any(
                    item.key == self.spec.key if symbol else item.coin == unit.coin
                    for item in context.manual
                )
            )
        if self.policy.fast:
            fast = _known(context.fast)
            _require(sum(use.trades for use in fast.uses) < fast.max_trades)
            _require(
                sum((_f(use.day_loss_usd) for use in fast.uses), _ZERO)
                < _f(fast.daily_loss_fraction) * _f(fast.day_start_equity_usd)
            )

    def _aggregate_book(self, loss: Fraction) -> None:
        """The AGGREGATE layer of an approval: its coin rules, then the portfolio caps over every
        venue's rows on ``E_agg``, the summed equity of the fresh venues (rule MV-0: a stale
        venue adds none, while its own rows count, unverified). The candidate's venue is fresh.
        A protection move leaves its held position out, as on the venue."""
        if self.aggregate is None:
            return
        unit = self._candidate()
        self._aggregate_rules(unit)
        fresh: set[VenueId] = set()
        equity = _ZERO
        for account in self.inputs.accounts:
            if self._venue_fresh(account):
                fresh.add(account.venue_id)
                if account.settlement_pool is not None:
                    equity += _settlement_equity(account.settlement_pool, self.inputs, self.policy)
                    continue
                equity += sum(
                    (
                        _down(
                            self._usd(
                                p.asset,
                                min(
                                    _amount(p, p.wallet_balance),
                                    _amount(p, p.margin_balance),
                                ),
                                venue=p.venue,
                            )
                        )
                        for p in account.pools
                    ),
                    _ZERO,
                )
        _require(self.venue in fresh and equity > 0)
        venues = {account.venue_id for account in self.inputs.accounts}
        rows, _ = self._rows(venues, venues - fresh)
        factor = None
        settlement_account = self.inputs.account(VenueId.KRAKEN)
        if settlement_account is not None and any(
            pool.asset == "USD" for pool in settlement_account.pools
        ):
            factor = _settlement_factor(self.inputs, self.policy, down=False)
            rows = [
                replace(
                    row,
                    notional=_up(abs(row.notional) * factor) * (-1 if row.notional < 0 else 1),
                    delta=_up(abs(row.delta) * factor) * (-1 if row.delta < 0 else 1),
                    risk=_up(abs(row.risk) * factor) * (-1 if row.risk < 0 else 1),
                    stress=_up(abs(row.stress) * factor) * (-1 if row.stress < 0 else 1),
                    margin=_up(abs(row.margin) * factor) * (-1 if row.margin < 0 else 1),
                )
                if row.venue is VenueId.KRAKEN
                else row
                for row in rows
            ]
            if self.venue is VenueId.KRAKEN:
                unit = replace(
                    unit,
                    **{
                        name: getattr(unit, name) * factor
                        for name in ("n", "delta", "stress", "total_stress", "margin")
                    },
                )
                loss *= factor
        if self.management:
            rows = [row for row in rows if not (row.position and row.key == self.spec.key)]
        self._portfolio(rows, unit, loss, equity)
        self.aggregate_equity = equity
        self.aggregate_margin = sum((row.margin for row in rows), _ZERO)

    def _pool(self) -> None:
        account = next(a for a in self.inputs.accounts if a.venue_id is self.venue)
        pool = next(
            p
            for p in account.pools
            if p.venue is self.spec.venue and p.asset == self.spec.margin_asset
        )
        available = self._usd(pool.asset, _amount(pool, pool.available_balance), venue=pool.venue)
        for reserve in self.inputs.reservations:
            if (
                not reserve.dispatched
                and reserve.venue is self.spec.venue
                and reserve.margin_asset == pool.asset
            ):
                available -= self._usd(pool.asset, _f(reserve.margin), venue=pool.venue)
        model = self.spec.margin_model.value
        market = self.markets[self.spec.key]
        if model in {"BINANCE_USDM", "BINANCE_COINM"}:
            _require(market.last_price is not None and market.last_price_as_of_utc_ns is not None)
            if not (market.last_price is not None):
                raise ValueError("missing independently required fact")
            if not (market.last_price_as_of_utc_ns is not None):
                raise ValueError("missing independently required fact")
            _require(
                self._fresh(market.last_price_as_of_utc_ns, self.policy.book_terms.max_price_age_ns)
            )
        amount = approval_pool_requirement_usd(
            spec=self.spec,
            quantity=self.approval.quantity,
            entry_price=_known(self.approval.entry_price),
            side=PositionDirection.LONG if self.side > 0 else PositionDirection.SHORT,
            mark_price=_known(market.mark).mark_price,
            last_price=market.last_price,
            nonnegative_taker_fee_rate=max(self.fees[self.spec.key].taker_rate, Decimal(0)),
            collateral_usd_price=self._usd(pool.asset, Fraction(1), venue=pool.venue),
        )
        _require(amount <= available)

    def _liquidation_line(self, tier: BracketTier, wallet: Fraction) -> tuple[Fraction, Fraction]:
        rate, collateral = _f(tier.maint_margin_ratio), wallet + _f(tier.cum)
        if self.spec.margin_model in {MarginModel.BYBIT_LINEAR, MarginModel.OKX_SWAP}:
            terms = _known(self.policy.venue_terms)
            if self.spec.margin_model is MarginModel.OKX_SWAP:
                _require(tier.cum == 0)
                rate += _f(terms.taker_fee_rate)
                collateral = wallet + _f(terms.extra_margin)
            else:
                collateral += _f(terms.extra_margin) / (1 - self.side * _f(terms.taker_fee_rate))
        return rate, collateral

    def _liquidation(
        self,
        table: BracketTable,
        quantity: Fraction,
        entry: Fraction,
        leverage: int,
        wallet_override: Fraction | None = None,
    ) -> bool:
        inverse = self.spec.quantity_unit is QuantityUnit.CONTRACT_INVERSE
        scale = (
            _f(self.spec.contract_value) if self.spec.contract_value is not None else Fraction(1)
        )
        cs = _f(self.spec.contract_size) if self.spec.contract_size is not None else Fraction(1)
        size = quantity * cs / entry if inverse else quantity * scale * entry
        wallet = _down(size / leverage)
        if wallet_override is not None:
            wallet = wallet_override
        for tier in table.tiers:
            rate, collateral = self._liquidation_line(tier, wallet)
            if inverse:
                denominator = quantity * cs / entry + self.side * collateral
                if denominator <= 0:
                    return self.side < 0
                root = quantity * cs * (1 + self.side * rate) / denominator
            else:
                denominator = quantity * scale * (1 - self.side * rate)
                if denominator <= 0:
                    return False
                numerator = quantity * scale * entry - self.side * collateral
                if numerator <= 0:
                    return self.side > 0
                root = numerator / denominator
            basis = (
                self._size(self.spec, quantity, root)
                if table.basis is BracketBasis.NOTIONAL
                else (quantity * cs / root if inverse else quantity)
            )
            if not _f(tier.floor) <= basis < _f(tier.cap):
                continue
            tick = _f(self.spec.tick)
            rounded = (ceil(root / tick) if self.side > 0 else floor(root / tick)) * tick
            estimate = next(item for item in self.derived.instruments if item.key == self.spec.key)
            _require(estimate.volatility.sigma_now is not None)
            if not (estimate.volatility.sigma_now is not None):
                raise ValueError("missing independently required fact")
            reference = self.price if self.management else entry
            slipped_stop = self.declared * (
                1
                - self.side
                * _f(self.policy.method.slippage_k)
                * _f(self.policy.stop_slippage_bps)
                / 10000
            )
            _require(slipped_stop > 0)
            requirement = max(
                (1 + _f(self.limits.min_liq_buffer_ratio))
                * self.side
                * (reference - slipped_stop)
                / reference,
                _f(self.limits.min_liq_sigma_multiple) * _f(estimate.volatility.sigma_now),
                _f(self.limits.min_liq_distance_fraction),
                _f(_known(self.policy.open_move))
                if self.spec.family is ContractFamily.TRADIFI_PERPETUAL
                else _ZERO,
            )
            return (
                self.side * (self.stop - rounded) > 0
                and self.side * (reference - rounded) / reference >= requirement
            )
        return False

    def _authorization(self) -> None:
        if self.intent.book is RiskBook.LIVE:
            live = _known(self.inputs.live_authorization)
            authorization = next(
                item for item in self.inputs.venue_authorizations if item.venue_id is self.venue
            )
            operating = next(
                item for item in self.inputs.venue_operating if item.venue_id is self.venue
            )
            _require(operating.live_lock_passed is True)
            _require(
                authorization.lva_id == live.confirmation_id
                and authorization.limit_set_hash
                == live.limit_set_hash
                == _known(self.policy.ceiling).sha256
            )

    def _shape(self) -> None:
        intent, approval, verdict, spec = self.intent, self.approval, self.answer.verdict, self.spec
        _require(verdict.decision in {VerdictDecision.APPROVED, VerdictDecision.APPROVED_CLIPPED})
        _require(verdict.effect is IntentEffect.RISK_INCREASING and not verdict.dry_run)
        _require(
            not self.state.trips
            and not self.state.day.latched
            and self.state.status is not StateStatus.UNRESTORED
        )
        _require(intent.book is self.inputs.book and intent.book is self.state.book)
        _require(
            approval.intent_id == intent.intent_id
            and approval.book is intent.book
            and approval.key == intent.instrument_key
        )
        _require(approval.side is (OrderSide.BUY if self.side > 0 else OrderSide.SELL))
        approval.verify()
        _require(
            approval.verdict_hash == verdict.verdict_hash
            and verdict.inputs_hash == canonical_sha256(self.inputs.model_dump())
        )
        _require(
            verdict.limit_set_hash == self.limits.content_hash
            and approval.limit_set_hash == self.limits.content_hash
        )
        _require(verdict.derived_hash == self.derived.derived_hash and not self.policy.gate_codes)
        _require(verdict.policy_hash == self._policy_hash())
        _require(
            approval.quantity == verdict.approved_quantity
            and approval.target_leverage == verdict.effective_leverage
        )
        _require(
            approval.target_margin_type is MarginType.ISOLATED
            and MarginType.ISOLATED in self.limits.allowed_margin_types
        )
        _require(intent.margin_type_pref in {None, MarginType.ISOLATED})
        _require(spec.family in self.limits.allowed_families)
        _require(approval.family is spec.family and approval.margin_asset == spec.margin_asset)
        self._authorization()
        self._price_shape()

    def _price_shape(self) -> None:
        intent, approval, spec = self.intent, self.approval, self.spec
        _require(approval.order_kind is OrderKind.LIMIT and self.price > 0 and self.q > 0)
        _require(approval.quantity_step == spec.step and approval.price_tick == spec.tick)
        _require(self.q / _f(spec.step) == floor(self.q / _f(spec.step)))
        _require(self.price / _f(spec.tick) == floor(self.price / _f(spec.tick)))
        _require(self.stop / _f(spec.tick) == floor(self.stop / _f(spec.tick)))
        _require(_f(spec.min_qty) <= self.q <= _f(spec.max_qty))
        if intent.order_kind is OrderKind.MARKET:
            _require(_f(spec.market_min_qty) <= self.q <= _f(spec.market_max_qty))
            _require(self.q / _f(spec.market_step) == floor(self.q / _f(spec.market_step)))
            # entry_cap_bps: the policy's entry slippage and his class-H
            # exec.entry.max_slippage_bps of the family (P4 AMENDMENT 8, R9), whichever is lower.
            cap = _f(self.policy.entry_slippage_bps)
            ceiling = self.policy.ceiling
            if ceiling is not None:
                cap = min(cap, _f(ceiling.max_slippage_bps[spec.family]))
            bound = self.mark * (1 + self.side * cap / 10000)
            _require(self.side * (self.price - bound) <= 0)
        else:
            _require(intent.entry_price is not None and self.price == _f(intent.entry_price))
        _require(
            self.side * (self.price - self.stop) > 0 and self.side * (self.mark - self.stop) > 0
        )
        if spec.percent_price_up is not None and spec.percent_price_down is not None:
            _require(
                self.mark * _f(spec.percent_price_down)
                <= self.price
                <= self.mark * _f(spec.percent_price_up)
            )
        if spec.min_notional is not None:
            _require(
                self._size(
                    spec, self.q, self.mark if intent.order_kind is OrderKind.MARKET else self.price
                )
                >= _f(spec.min_notional)
            )
        _require(0 <= self.inputs.now_utc_ns - intent.created_utc_ns <= self.policy.intent_ttl_ns)
        _require(
            approval.valid_until_utc_ns == self.inputs.now_utc_ns + self.policy.verdict_max_age_ns
        )
        _require(intent.protection is not None and intent.protection.stop is not None)
        if not (intent.protection is not None):
            raise ValueError("missing independently required fact")
        if not (intent.protection.stop is not None):
            raise ValueError("missing independently required fact")
        declared = _f(intent.protection.stop.trigger_price)
        _require(self.side * (self.stop - declared) >= 0)
        self.declared = declared
        self._liquidity()

    def _minimum_quantity(self) -> None:
        """Independently require the least positive legal native quantity."""
        spec, intent = self.spec, self.intent
        step = _f(spec.step)
        lower = _f(spec.min_qty)
        if intent.order_kind is OrderKind.MARKET:
            other = _f(spec.market_step)
            numerator = step.numerator * other.numerator // gcd(step.numerator, other.numerator)
            step = Fraction(numerator, gcd(step.denominator, other.denominator))
            lower = max(lower, _f(spec.market_min_qty))
        if spec.min_notional is not None:
            price = self.mark if intent.order_kind is OrderKind.MARKET else self.price
            unit = _native_notional(spec, Fraction(1), price)
            lower = max(lower, _f(spec.min_notional) / unit)
        _require(self.q == max(1, ceil(lower / step)) * step)

    def _sole_pending(self) -> None:
        """RK-46 with RK-S4a, independently (H1): an ADD or a widening is judged as the held
        position plus itself, so nothing else of the symbol may be working or reserved; a
        replacement adds to no position and its target is the symbol's one working entry."""
        key, action = self.intent.instrument_key, self.intent.action
        account = next(item for item in self.inputs.accounts if item.venue_id is self.venue)
        working = [entry.client_order_id for entry in account.working_entries if entry.key == key]
        _require(not any(item.key == key for item in self.inputs.reservations))
        if action is IntentAction.REPLACE_ENTRY:
            _require(self.held is None and working == [self.intent.target_ref])
        elif self.management or action is IntentAction.ADD:
            _require(not working)

    def run(self) -> None:
        self._shape()
        self._sole_pending()
        if self.minimum_query:
            self._minimum_quantity()
        intent, approval, verdict, spec = self.intent, self.approval, self.answer.verdict, self.spec
        unit_loss, phi, next_payment = self._loss()
        loss = self.q * unit_loss
        _require(self._trade_loss(unit_loss, phi) <= self._budget(unit_loss))
        notional = self._size(spec, self.q, self.price)
        _require(
            verdict.approved_notional_usd is not None
            and verdict.approved_notional_fraction is not None
        )
        if not (verdict.approved_notional_usd is not None):
            raise ValueError("missing independently required fact")
        if not (verdict.approved_notional_fraction is not None):
            raise ValueError("missing independently required fact")
        _require(
            _f(verdict.approved_notional_usd) >= notional
            and _f(verdict.approved_notional_fraction) >= notional / self.base
        )
        rows, collateral = self._rows()
        self._ordinary(rows, collateral, loss)
        self._aggregate_book(loss)
        table = self._table()
        held_q, combined = _ZERO, self.price
        if self._combines_held():
            _require(self.held is not None)
            if not (self.held is not None):
                raise ValueError("missing independently required fact")
            self._held_entry_relation()
            _require(approval.target_leverage == self.held.leverage)
            held_q = _f(self.held.quantity)
            old = _f(self.held.entry_price)
            combined = (
                (held_q + self.q) / (held_q / old + self.q / self.price)
                if spec.quantity_unit is QuantityUnit.CONTRACT_INVERSE
                else (held_q * old + self.q * self.price) / (held_q + self.q)
            )
            if intent.action is IntentAction.ADD:
                _require(
                    self.side * (self.mark - old) >= 0
                    and self.side * (self.price - old) >= 0
                    and self.side * (self.mark - combined) >= 0
                )
        total_q = held_q + self.q
        basis = (
            self._size(spec, total_q, combined)
            if table.basis is BracketBasis.NOTIONAL
            else (
                self._size(spec, total_q, Fraction(1)) / combined
                if spec.quantity_unit is QuantityUnit.CONTRACT_INVERSE
                else total_q
            )
        )
        tier = next(t for t in table.tiers if _f(t.floor) <= basis < _f(t.cap))
        family = next(item for item in self.limits.families if item.family is spec.family)
        _require(
            approval.target_leverage
            <= min(
                self.limits.max_leverage,
                family.max_leverage,
                tier.max_leverage,
                intent.leverage_request or self.limits.max_leverage,
            )
        )
        wallet_override = None
        if self._combines_held():
            held = _known(self.held)
            margin = self._size(spec, self.q, self.price)
            if spec.quantity_unit is QuantityUnit.CONTRACT_INVERSE:
                margin /= self.price
            wallet_override = _f(held.isolated_wallet) + _down(margin / self.leverage)
        _require(self._liquidation(table, total_q, combined, self.leverage, wallet_override))
        self._fences(phi, next_payment)
        if not self._combines_held():
            self._lowest(table, total_q, combined, rows)

    def _lowest(
        self, table: BracketTable, quantity: Fraction, entry: Fraction, rows: Sequence[_Row]
    ) -> None:
        n = self._size(self.spec, self.q, self.price)
        margin_used = sum((row.margin for row in rows), _ZERO)
        held_stress = sum((row.stress for row in rows if row.key == self.spec.key), _ZERO)
        move = _f(self.policy.book_terms.stress_moves[(self._coin(self.spec), self.direction)])
        guard, ceiling = self.policy.guard, self.policy.ceiling
        if not (guard is not None):
            raise ValueError("missing independently required fact")
        if not (ceiling is not None):
            raise ValueError("missing independently required fact")
        for lever in range(1, self.leverage):
            try:
                self._guard_bound_tier(_f(ceiling.f_v[self.venue]), lever)
            except (ValueError, StopIteration):
                continue
            if margin_used + n / lever > _f(self.limits.max_margin_fraction) * self.equity:
                continue
            whole = self.aggregate_equity
            if (
                whole is not None
                and self.aggregate_margin + n / lever > _f(self.limits.max_margin_fraction) * whole
            ):
                continue
            if (
                held_stress + n * min(move, Fraction(1, lever)) + self.fee * n
                > _f(self.limits.max_position_stress_fraction) * self.equity
            ):
                continue
            if guard.gap_budget_on and n / lever + 2 * _f(
                ceiling.f_v[self.venue]
            ) * n + self.reserved_gap > _down(
                _f(guard.headroom_gap_usd) * (1 - _f(self.policy.fence_margin))
            ):
                continue
            _require(not self._liquidation(table, quantity, entry, lever))

    def _old_coin_stops(
        self, account: NativeAccountState, pool: PoolBalance | PaperPoolBalance
    ) -> list[Fraction]:
        guard = self.policy.guard
        _require(guard is not None)
        if guard is None:
            raise ValueError("missing independently required guard")
        facts = guard.venues.get(account.venue_id)
        before: list[Fraction] = []
        for position in account.positions:
            spec = self.specs[position.key]
            if (
                position.venue is not pool.venue
                or position.margin_asset != pool.asset
                or position.direction is not PositionDirection.LONG
                or spec.quantity_unit is not QuantityUnit.CONTRACT_INVERSE
            ):
                continue
            _require(facts is not None)
            if not (facts is not None):
                raise ValueError("missing independently required fact")
            fact = next(item for item in facts.positions if item.symbol == position.symbol)
            stop = fact.s_star if fact.whole_cover else position.liquidation_price
            _require(stop is not None)
            if not (stop is not None):
                raise ValueError("missing independently required fact")
            before.append(_f(stop))
        for entry in account.working_entries:
            spec = self.specs[entry.key]
            if (
                entry.venue is pool.venue
                and spec.margin_asset == pool.asset
                and entry.direction is PositionDirection.LONG
                and spec.quantity_unit is QuantityUnit.CONTRACT_INVERSE
            ):
                _require(entry.stop_price is not None)
                if not (entry.stop_price is not None):
                    raise ValueError("missing independently required fact")
                before.append(_f(entry.stop_price))
        return before

    def _coin_reserve(self, allowance: Fraction) -> Fraction:
        """Extra coin-wallet revaluation K_p, once per pool, for unpublished long stops."""
        guard = self.policy.guard
        if not (guard is not None):
            raise ValueError("missing independently required fact")
        result = _ZERO
        for account in self.inputs.accounts:
            for pool in account.pools:
                if pool.asset in _STABLE:
                    continue
                before = self._old_coin_stops(account, pool)
                pending: list[Fraction] = []
                for item in self.inputs.reservations:
                    spec = self.specs[item.key]
                    if (
                        item.venue is pool.venue
                        and item.margin_asset == pool.asset
                        and item.direction is PositionDirection.LONG
                        and spec.quantity_unit is QuantityUnit.CONTRACT_INVERSE
                    ):
                        (before if item.dispatched else pending).append(_f(item.stop_price))
                if (
                    self.spec.venue is pool.venue
                    and self.spec.margin_asset == pool.asset
                    and self.direction is PositionDirection.LONG
                    and self.spec.quantity_unit is QuantityUnit.CONTRACT_INVERSE
                ):
                    pending.append(self.declared)
                if not pending:
                    continue
                index = self._usd(pool.asset, Fraction(1), venue=pool.venue)
                old = max(_ZERO, index - min(before)) if before else _ZERO
                after = max(_ZERO, index - min([*before, *pending]))
                wallet = _amount(pool, pool.wallet_balance)
                _require(wallet >= 0)
                result += _up(wallet * max(_ZERO, after - old) * (1 + allowance))
        return result

    def _guard_snapshot(self) -> None:
        policy = self.policy
        guard, ceiling, bound = policy.guard, policy.ceiling, policy.guard_leverage
        _require(guard is not None and ceiling is not None and bound is not None)
        if not (guard is not None):
            raise ValueError("missing independently required fact")
        if not (ceiling is not None):
            raise ValueError("missing independently required fact")
        if not (bound is not None):
            raise ValueError("missing independently required fact")
        _require(self._fresh(guard.as_of_ns, policy.max_guard_age_ns))
        _require(
            self._fresh(bound.as_of_utc_ns, policy.max_guard_age_ns) and bound.key == self.spec.key
        )
        _require(bound.bracket_sha256 == canonical_sha256(self._table().model_dump()))
        facts = guard.venues[self.venue]
        _require(self.spec.family in ceiling.allowed_families)
        margin_mode = ceiling.values[CeilingKey.MARGIN_MODE]
        _require(not isinstance(margin_mode, Decimal))
        if isinstance(margin_mode, Decimal):
            raise TypeError("invalid margin mode")
        _require(margin_mode.value == "ISOLATED")
        provenance = self.provenance
        _require(provenance is not None)
        if not (provenance is not None):
            raise ValueError("missing independently required fact")
        _require(
            provenance.origin is self.intent.origin
            and provenance.reference_symbol == self.intent.reference_symbol
        )
        _require(provenance.ceiling_set_sha256 == ceiling.sha256 == guard.ceiling_set_sha256)
        _require(provenance.guard_snapshot_sha256 == _guard_snapshot_sha256(guard))
        _require(
            provenance.guard_facts_seq == guard.facts_seq
            and provenance.bracket_sha256 == bound.bracket_sha256
        )
        market = self.markets[self.spec.key]
        if not (market.mark is not None):
            raise ValueError("missing independently required fact")
        _require(provenance.mark_event_ms == market.mark.as_of_utc_ns // 1_000_000)
        _require(
            _f(provenance.worst_entry_price) == self.price
            and _f(provenance.declared_stop) == self.declared
        )
        _require(
            provenance.authority_ref == self.intent.authority_ref
            and provenance.authority_kind == self.intent.authority_kind
        )
        self.guard, self.ceiling, self.bound, self.guard_facts = guard, ceiling, bound, facts

    def _authority(self) -> None:
        policy, guard = self.policy, self.guard
        if self.intent.origin is IntentOrigin.AI:
            _require(
                self.intent.authority_ref is not None and self.intent.authority_kind is not None
            )
            if not (self.intent.authority_ref is not None):
                raise ValueError("missing independently required fact")
            # Hand-off H-5, re-read here: the lab's assumed arming only in BACKTEST and SIMULATION.
            _require(
                self.intent.authority_kind is not None
                and (
                    self.intent.authority_kind.value != "LAB_ASSUMED_ARMED"
                    or self.intent.book in {RiskBook.BACKTEST, RiskBook.SIMULATION}
                )
            )
            authority = guard.registered_authorities[self.intent.authority_ref]
            # The registry holds the arming the lab assumes as an ARMING.
            _require(
                self.intent.authority_kind is not None
                and authority.kind.value
                == (
                    "ARMING"
                    if self.intent.authority_kind.value == "LAB_ASSUMED_ARMED"
                    else self.intent.authority_kind.value
                )
            )
            _require(self.intent.authority_valid_until_utc_ns == authority.valid_until_utc_ns)
            _require(
                self.intent.created_utc_ns
                < authority.valid_until_utc_ns - policy.authority_margin_ns
            )
            _require(
                self.inputs.now_utc_ns < authority.valid_until_utc_ns - policy.authority_margin_ns
            )
            _require(
                self.venue not in authority.exclude_venues
                and self.intent.reference_symbol not in authority.excluded_symbols
            )
            _require(
                self.intent.reference_symbol in authority.symbols
                or self.spec.family in authority.families
            )
            _require(any(side.value == self.direction.value for side in authority.sides))
            scope = self.intent.authority_scope
            _require(scope is not None)
            if not (scope is not None):
                raise ValueError("missing independently required fact")
            _require(
                self.intent.reference_symbol not in scope.excluded_symbols
                and self.direction in scope.sides
            )
            _require(
                self.intent.reference_symbol in scope.symbols
                or self.spec.family in scope.families
                or any(
                    self.intent.reference_symbol in cluster.symbols for cluster in scope.clusters
                )
            )
            expanded = set(scope.symbols) | {
                symbol for cluster in scope.clusters for symbol in cluster.symbols
            }
            _require(
                expanded == set(authority.symbols)
                and set(scope.families) == set(authority.families)
                and set(scope.excluded_symbols) == set(authority.excluded_symbols)
                and {side.value for side in scope.sides} == {side.value for side in authority.sides}
            )

    def _guard_trade(
        self, phi: Fraction, next_payment: Fraction
    ) -> tuple[Fraction, Fraction, Fraction, Fraction, Fraction, Fraction]:
        ceiling, facts = self.ceiling, self.guard_facts
        fee = _f(ceiling.f_v[self.venue])
        slip = _f(ceiling.slippage_allowance)
        n = self._size(self.spec, self.q, self.price)
        legs = [(self.q, self.price)]
        if self._combines_held():
            if not (self.held is not None):
                raise ValueError("missing independently required fact")
            legs.insert(0, (_f(self.held.quantity), _f(self.held.entry_price)))
        w = _ZERO
        for q, price in legs:
            if self.spec.quantity_unit is QuantityUnit.CONTRACT_INVERSE:
                w += self._size(self.spec, q, price) * (
                    abs(price - self.declared) / min(price, self.declared) + 2 * fee + slip
                )
            else:
                coins = self._size(self.spec, q, Fraction(1))
                w += coins * (
                    abs(price - self.declared)
                    + fee * (price + self.declared)
                    + slip * self.declared
                )
        w = _up(w)
        if self._combines_held():
            if not (self.held is not None):
                raise ValueError("missing independently required fact")
            next_payment += _up(self._size(self.spec, _f(self.held.quantity), self.mark) * phi)
        r_value = ceiling.values[CeilingKey.RISK_PER_TRADE]
        _require(isinstance(r_value, Decimal))
        if not (isinstance(r_value, Decimal)):
            raise TypeError("invalid risk ceiling")
        r = _f(r_value)
        r = min(r, _f(facts.steps.risk_per_trade))
        if facts.canary.active:
            _require(facts.canary.risk_cap_fraction is not None)
            if not (facts.canary.risk_cap_fraction is not None):
                raise ValueError("missing independently required fact")
            r = min(r, _f(facts.canary.risk_cap_fraction))
        return w, next_payment, fee, slip, n, r

    def _guard_reserves(self, slip: Fraction) -> None:
        policy, ceiling = self.policy, self.ceiling
        reserved = _ZERO
        reserved_gap = _ZERO
        reserved_keys: set[InstrumentKey] = set()
        for item in self.inputs.reservations:
            if item.dispatched:
                continue
            spec = self.specs[item.key]
            item_fee = _f(ceiling.f_v[spec.venue_id])
            iq, ip, stop = _f(item.quantity), _f(item.entry_price), _f(item.stop_price)
            face = self._size(spec, iq, ip)
            if spec.quantity_unit is QuantityUnit.CONTRACT_INVERSE:
                rw = face * (abs(ip - stop) / min(ip, stop) + 2 * item_fee + slip)
            else:
                rw = self._size(spec, iq, Fraction(1)) * (
                    abs(ip - stop) + item_fee * (ip + stop) + slip * stop
                )
            reserved += _up(rw)
            if not spec.family.is_delivery:
                funding = next(sample for sample in policy.funding if sample.key == item.key)
                _require(self._fresh(funding.as_of_utc_ns, policy.max_guard_age_ns))
                rate = max(
                    _ZERO,
                    _sign(item.direction) * _f(funding.predicted_rate),
                    _sign(item.direction) * _f(funding.last_rate),
                )
                reserved += _up(self._size(spec, iq, self._mark(item.key)) * rate)
            reserved_gap += (
                self._usd(item.margin_asset, _f(item.margin), venue=item.venue)
                + 2 * item_fee * face
            )
            reserved_keys.add(item.key)
        self.reserved, self.reserved_gap, self.reserved_keys = reserved, reserved_gap, reserved_keys

    def _guard_headrooms(
        self, w: Fraction, next_payment: Fraction, r: Fraction, slip: Fraction
    ) -> None:
        policy, guard, facts = self.policy, self.guard, self.guard_facts
        reserved = self.reserved
        factor = 1 - _f(policy.fence_margin)
        _require(w + next_payment <= _down(r * _f(facts.equity_guard_usd) * factor - reserved))
        increment = fast = w + next_payment
        if self._combines_held():
            existing = next(p for p in facts.positions if p.symbol == self.spec.symbol)
            old_loss = max(_ZERO, -_f(existing.x_pos_usd))
            funding = max(_ZERO, next_payment - _f(existing.f_next_usd))
            increment = max(_ZERO, w - old_loss) + funding
            # G10 counts the X_pos of fast positions only, which these facts do not name: no
            # credit of the held loss against the fast budget.
            fast = w + funding
        _require(
            increment + self._coin_reserve(slip)
            <= _down(
                min(
                    _f(facts.headroom_daily_usd),
                    _f(facts.headroom_drawdown_usd),
                    _f(guard.headroom_total_usd),
                )
                * factor
                - reserved
            )
        )
        if policy.fast:
            _require(
                fast
                <= _down(
                    min(_f(facts.headroom_fast_usd), _f(guard.headroom_fast_total_usd)) * factor
                    - reserved
                )
            )
        self._guard_counts()

    def _guard_counts(self) -> None:
        published = {p.key for account in self.inputs.accounts for p in account.positions}
        published.update(
            entry.key for account in self.inputs.accounts for entry in account.working_entries
        )
        own_new = self.reserved_keys - published
        addition = int(not self.management and self.spec.key not in published | self.reserved_keys)
        _require(
            self.guard.open_count + len(own_new) + addition
            <= min(self.guard.open_count_max, int(self.ceiling.values[CeilingKey.OPEN_POSITIONS]))
        )
        facts = self.guard_facts
        if facts.canary.active:
            known = sum(1 for key in published if self.specs[key].venue_id is self.venue)
            pending = sum(1 for key in own_new if self.specs[key].venue_id is self.venue)
            lower = max(known, len(facts.positions) + facts.pending_entries)
            _require(lower + pending + addition <= facts.canary.max_positions_per_venue)

    def _guard_geometry(self) -> tuple[Fraction, Fraction]:
        quantity, price = self.q, self.price
        if self._combines_held():
            held = _known(self.held)
            old_q, old_p = _f(held.quantity), _f(held.entry_price)
            quantity += old_q
            price = (
                quantity / (old_q / old_p + self.q / self.price)
                if self.spec.quantity_unit is QuantityUnit.CONTRACT_INVERSE
                else (old_q * old_p + self.q * self.price) / quantity
            )
        return quantity, price

    def _guard_bound_tier(self, fee: Fraction, leverage: int) -> None:
        table = self._table()
        quantity, price = self._guard_geometry()
        basis = quantity
        if table.basis is BracketBasis.NOTIONAL:
            basis = self._size(self.spec, quantity, price) * (1 + Fraction(1, leverage))
        elif self.spec.quantity_unit is QuantityUnit.CONTRACT_INVERSE:
            basis = (
                self._size(self.spec, quantity, Fraction(1)) / price * (1 + Fraction(1, leverage))
            )
        tier = next(t for t in table.tiers if _f(t.floor) <= basis < _f(t.cap))
        close_fee = fee if self.spec.margin_model is MarginModel.OKX_SWAP else _ZERO
        minimum = max(
            _f(self.ceiling.m_min), Fraction(1, 200), _f(tier.maint_margin_ratio) + close_fee
        )
        _require(_f(self.bound.m_eff) >= minimum and leverage <= tier.max_leverage)

    def _guard_leverage(self, n: Fraction, fee: Fraction) -> None:
        policy = self.policy
        guard, ceiling, bound = self.guard, self.ceiling, self.bound
        reserved_gap = self.reserved_gap
        factor = 1 - _f(policy.fence_margin)
        if self.management or self._combines_held():
            _require(self.guard_facts.leverage_in_force.get(self.spec.symbol) == self.leverage)
        self._guard_bound_tier(fee, self.leverage)
        _, price = self._guard_geometry()
        buffer = max(
            _f(self.limits.min_liq_buffer_ratio), _f(ceiling.values[CeilingKey.LIQ_BUFFER_MULT])
        )
        distance = (1 + buffer) * abs(price - self.declared) / price
        _require(_f(bound.m_eff) >= max(_f(ceiling.m_min), Fraction(1, 200)) and distance < 1)
        maximum = floor((1 - distance) / (distance + _f(bound.m_eff)))
        _require(
            self.leverage
            <= min(maximum, bound.max_leverage, int(ceiling.values[CeilingKey.LEVERAGE]), 50)
        )
        if guard.gap_budget_on:
            _require(
                n / self.leverage + 2 * fee * n + reserved_gap
                <= _down(_f(guard.headroom_gap_usd) * factor)
            )

    def _fences(self, phi: Fraction, next_payment: Fraction) -> None:
        self._guard_snapshot()
        self._authority()
        w, next_payment, fee, slip, n, r = self._guard_trade(phi, next_payment)
        self._guard_reserves(slip)
        self._guard_headrooms(w, next_payment, r, slip)
        self._guard_leverage(n, fee)


class _ProtectionCheck(_Check):
    """Check a full held position after a widening, with no synthetic entry order."""

    def __init__(  # noqa: PLR0913 - the six operands, the answer and the AGGREGATE scope
        self,
        intent: TradeIntent,
        inputs: RiskInputs,
        limits: RiskLimitSet,
        state: RiskState,
        derived: DerivedInputs,
        policy: EvaluationPolicy,
        answer: GateAnswer,
        *,
        aggregate: _AggregateView | None = None,
    ) -> None:
        self._configure(intent, inputs, limits, state, derived, policy, answer, aggregate=aggregate)
        self.protection = _known(answer.protection_approval)
        self.management = True
        self.q = _f(self.protection.held_quantity)
        self.price = self.mark
        self.stop = _f(self.protection.stop.trigger_price)
        self.declared = _f(_known(_known(intent.protection).stop).trigger_price)
        self.leverage = self.protection.held_leverage
        self.provenance = self.protection.provenance

    def _management_shape(self) -> None:
        intent, verdict, protection = self.intent, self.answer.verdict, self.protection
        held = _known(self.held)
        _require(
            intent.action is IntentAction.MOVE_PROTECTION
            and verdict.management_action is intent.action
        )
        _require(
            verdict.decision is VerdictDecision.APPROVED
            and not verdict.dry_run
            and verdict.effect is IntentEffect.RISK_INCREASING
        )
        _require(
            not self.state.trips
            and not self.state.day.latched
            and self.state.status is not StateStatus.UNRESTORED
        )
        _require(intent.book is self.inputs.book and intent.book is self.state.book)
        _require(held.trade_ref == intent.trade_ref == protection.trade_ref)
        _require(
            protection.intent_id == intent.intent_id
            and protection.book is intent.book
            and protection.venue is intent.venue
            and protection.symbol == intent.symbol
        )
        _require(
            protection.position_side is held.direction and protection.held_quantity == held.quantity
        )
        _require(
            protection.held_leverage == held.leverage
            and protection.held_margin_type is held.margin_type
        )
        _require(protection.margin_asset == held.margin_asset == self.spec.margin_asset)
        _require(protection.family is self.spec.family)
        _require(held.margin_type is MarginType.ISOLATED and held.isolated_wallet is not None)
        _require(
            MarginType.ISOLATED in self.limits.allowed_margin_types
            and self.spec.family in self.limits.allowed_families
        )
        protection.verify()
        _require(
            protection.verdict_hash == verdict.verdict_hash
            and protection.inputs_hash
            == verdict.inputs_hash
            == canonical_sha256(self.inputs.model_dump())
        )
        _require(protection.limit_set_hash == verdict.limit_set_hash == self.limits.content_hash)
        _require(
            verdict.policy_hash == self._policy_hash()
            and verdict.derived_hash == self.derived.derived_hash
            and not self.policy.gate_codes
        )
        _require(
            verdict.approved_quantity == held.quantity
            and verdict.effective_leverage == held.leverage
        )
        _require(
            protection.valid_until_utc_ns == self.inputs.now_utc_ns + self.policy.verdict_max_age_ns
        )
        _require(0 <= self.inputs.now_utc_ns - intent.created_utc_ns <= self.policy.intent_ttl_ns)
        _require(self.side * (self.mark - self.stop) > 0)
        old_stop = _f(held.stop_price)
        _require(self.side * (self.declared - old_stop) < 0)
        stop = _known(_known(intent.protection).stop)
        raw = _f(stop.trigger_price)
        tick = _f(self.spec.tick)
        expected = (ceil(raw / tick) if self.side > 0 else floor(raw / tick)) * tick
        _require(self.stop == expected and self.protection.price_tick == self.spec.tick)
        _require(self.protection.quantity_step == self.spec.step)
        self._authorization()
        self._liquidity()

    def _management_loss(self) -> tuple[Fraction, Fraction, Fraction]:
        stop_slip = self.declared * _f(self.policy.stop_slippage_bps) / 10000
        exit_price = self.declared - self.side * _f(self.policy.method.slippage_k) * stop_slip
        _require(exit_price > 0)
        phi, own_rate = _ZERO, _ZERO
        if not self.spec.family.is_delivery:
            funding = next(item for item in self.policy.funding if item.key == self.spec.key)
            _require(self._fresh(funding.as_of_utc_ns, self.policy.max_guard_age_ns))
            phi = max(
                _ZERO, self.side * _f(funding.predicted_rate), self.side * _f(funding.last_rate)
            )
            mark = _known(self.markets[self.spec.key].mark)
            own_rate = max(phi, self.side * _f(mark.funding_rate))
        carry = own_rate * self.policy.funding_intervals
        notional = self._size(self.spec, self.q, self.mark)
        if self.spec.quantity_unit is QuantityUnit.CONTRACT_INVERSE:
            loss = _up(notional * (abs(self.mark - exit_price) / self.mark + self.fee + carry))
        else:
            coins = self._size(self.spec, self.q, Fraction(1))
            loss = coins * (abs(self.mark - exit_price) + self.fee * exit_price + self.mark * carry)
        next_payment = _up(notional * phi)
        _require(notional * carry >= next_payment)
        return loss, phi, next_payment

    def _guard_trade(
        self, phi: Fraction, next_payment: Fraction
    ) -> tuple[Fraction, Fraction, Fraction, Fraction, Fraction, Fraction]:
        held = _known(self.held)
        price = _f(held.entry_price)
        fee, slip = _f(self.ceiling.f_v[self.venue]), _f(self.ceiling.slippage_allowance)
        _require(phi >= 0)
        if self.spec.quantity_unit is QuantityUnit.CONTRACT_INVERSE:
            loss = self._size(self.spec, self.q, price) * (
                abs(price - self.declared) / min(price, self.declared) + 2 * fee + slip
            )
        else:
            loss = self._size(self.spec, self.q, Fraction(1)) * (
                abs(price - self.declared) + fee * (price + self.declared) + slip * self.declared
            )
        r = min(
            _f(self.ceiling.values[CeilingKey.RISK_PER_TRADE]),
            _f(self.guard_facts.steps.risk_per_trade),
        )
        if self.guard_facts.canary.active:
            r = min(r, _f(self.guard_facts.canary.risk_cap_fraction))
        return _up(loss), next_payment, fee, slip, _ZERO, r

    def _guard_headrooms(
        self, w: Fraction, next_payment: Fraction, r: Fraction, slip: Fraction
    ) -> None:
        facts, guard = self.guard_facts, self.guard
        factor = 1 - _f(self.policy.fence_margin)
        _require(w + next_payment <= _down(r * _f(facts.equity_guard_usd) * factor - self.reserved))
        old = next(item for item in facts.positions if item.symbol == self.spec.symbol)
        old_loss = max(_ZERO, -_f(old.x_pos_usd))
        funding = max(_ZERO, next_payment - _f(old.f_next_usd))
        increase = max(_ZERO, w - old_loss) + funding
        headroom = min(
            _f(facts.headroom_daily_usd),
            _f(facts.headroom_drawdown_usd),
            _f(guard.headroom_total_usd),
        )
        _require(increase + self._coin_reserve(slip) <= _down(headroom * factor - self.reserved))
        if self.policy.fast:
            _require(
                w + funding
                <= _down(
                    min(_f(facts.headroom_fast_usd), _f(guard.headroom_fast_total_usd)) * factor
                    - self.reserved
                )
            )
        self._guard_counts()

    def run(self) -> None:
        self._management_shape()
        self._sole_pending()
        held = _known(self.held)
        loss, phi, next_payment = self._management_loss()
        _require(loss <= self._budget(loss / self.q))
        rows, collateral = self._rows()
        remaining = [row for row in rows if not (row.position and row.key == self.spec.key)]
        self._ordinary(remaining, collateral, loss)
        self._aggregate_book(loss)
        family = next(item for item in self.limits.families if item.family is self.spec.family)
        _require(self.leverage <= min(self.limits.max_leverage, family.max_leverage))
        _require(
            self._liquidation(
                self._table(), self.q, _f(held.entry_price), self.leverage, _f(held.isolated_wallet)
            )
        )
        self._fences(phi, next_payment)


class _SliceContinuationCheck(_Check):
    """A second derivation of a genuine PAPER parent's terminal shares and unsent risk."""

    def __init__(  # noqa: PLR0913 - original approval operands and explicit parent DATA
        self,
        intent: TradeIntent,
        inputs: RiskInputs,
        limits: RiskLimitSet,
        state: RiskState,
        derived: DerivedInputs,
        policy: EvaluationPolicy,
        answer: GateAnswer,
        *,
        continuation: SliceContinuation,
        aggregate: _AggregateView | None = None,
    ) -> None:
        super().__init__(
            intent, inputs, limits, state, derived, policy, answer, aggregate=aggregate
        )
        self._bind_parent(continuation)

    def _bind_parent(  # noqa: PLR0915 - bind the independent raw parent/order/ledger relationship
        self, continuation: SliceContinuation
    ) -> None:
        _require(type(continuation) is SliceContinuation and type(continuation.key) is DispatchKey)
        key, intent = continuation.key, self.intent
        _require(
            intent.book is RiskBook.PAPER
            and intent.action in {IntentAction.ENTER_LONG, IntentAction.ENTER_SHORT}
            and intent.order_kind is OrderKind.LIMIT
            and intent.time_in_force is not None
            and intent.time_in_force.value == "GTX"
            and key.intent_id == intent.intent_id
            and key.purpose is DispatchPurpose.PRIMARY
            and key.attempt == 0
            and key.slice > 0
        )
        source = self.inputs.native_paper
        _require(type(source) is NativePaperSourceV2 and source.recheck is None)
        if not isinstance(source, NativePaperSourceV2):
            raise TypeError("original native PAPER source required")
        parent = _known(continuation.prior.approval)
        parent.verify()
        _require(
            continuation.prior.protection_approval is None
            and not continuation.prior.verdict.dry_run
            and continuation.prior.verdict.effect is IntentEffect.RISK_INCREASING
            and continuation.prior.verdict.decision
            in {VerdictDecision.APPROVED, VerdictDecision.APPROVED_CLIPPED}
            and parent.verdict_hash == continuation.prior.verdict.verdict_hash
            and parent.inputs_hash == continuation.prior.verdict.inputs_hash
            and parent.quantity == continuation.prior.verdict.approved_quantity
            and parent.reservation_id == continuation.prior.verdict.reservation_id
            and parent.book is RiskBook.PAPER
            and parent.intent_id == intent.intent_id
            and parent.key == intent.instrument_key
            and parent.order_kind is OrderKind.LIMIT
            and parent.time_in_force is self.approval.time_in_force
            and parent.time_in_force.value == "GTX"
            and parent.quantity_step == self.spec.step
            and parent.price_tick == self.spec.tick
            and parent.reservation_id is not None
            and parent.reservation_id == self.approval.reservation_id
            and parent.limit_set_hash == self.limits.content_hash
            and parent.side is self.approval.side
            and parent.target_leverage == self.approval.target_leverage
            and parent.entry_price == self.approval.entry_price == intent.entry_price
            and parent.stop == self.approval.stop
        )
        original_items = [
            item
            for item in source.evaluation_ledger.items
            if item.spec.original.reservation_id == parent.reservation_id
        ]
        _require(len(original_items) == 1)
        item = original_items[0]
        original, binding = item.spec.original, _known(item.binding)
        _require(not item.conflicts and item.expired_at_ns is None)
        _require(
            original.book is RiskBook.PAPER
            and original.intent_id == intent.intent_id
            and original.key == intent.instrument_key
            and original.direction is self.direction
            and original.quantity == parent.quantity
            and original.entry_price == parent.entry_price
            and original.margin_asset == parent.margin_asset
            and original.stop_price == _known(parent.provenance).declared_stop
            and original.stop_price == _known(_known(intent.protection).stop).trigger_price
            and original.valid_until_utc_ns == parent.valid_until_utc_ns
            and not original.dispatched
            and binding.book is RiskBook.PAPER
            and binding.key == original.key
            and binding.trade_ref == original.trade_ref
        )
        _require(
            not any(
                event.kind in {ReservationEventKind.END, ReservationEventKind.UNKNOWN}
                for event in item.events
            )
        )
        _require(
            all(
                not other.conflicts
                and not any(event.kind is ReservationEventKind.UNKNOWN for event in other.events)
                and (
                    other.binding is None
                    or other.expired_at_ns is not None
                    or (
                        any(event.kind is ReservationEventKind.TERMINAL for event in other.events)
                        and (
                            not any(
                                event.kind is ReservationEventKind.SLICE for event in other.events
                            )
                            or any(event.kind is ReservationEventKind.END for event in other.events)
                        )
                    )
                )
                for other in source.evaluation_ledger.items
                if other.spec.original.reservation_id != original.reservation_id
            )
        )
        shares = [event for event in item.events if event.kind is ReservationEventKind.SLICE]
        _require(len(shares) == key.slice and len(shares) > 0)
        _require(shares[0].binding == binding)
        ids = [event.binding.client_order_id for event in shares]
        _require(len(set(ids)) == len(ids))
        _require(
            all(
                event.binding.client_order_id in ids
                for event in item.events
                if event.kind in {ReservationEventKind.FILL, ReservationEventKind.TERMINAL}
            )
        )
        self._reservation_id = _known(parent.reservation_id)
        self._trade_ref = original.trade_ref
        consumed, executed = _ZERO, _ZERO
        cut, _ = source.economic_source.validated_originals()
        records = [
            record
            for state in cut.states
            for record in state.engines
            if record.profile.key == original.key
        ]
        _require(len(records) == 1)
        record = records[0]
        orders = {order.request.client_id: order for order in record.orders}
        _require(len(orders) == len(record.orders))
        _require(
            all(
                order.request.dispatch_key.intent_id != intent.intent_id
                or order.request.dispatch_key.purpose is not DispatchPurpose.PRIMARY
                or order.request.client_id in ids
                for order in record.orders
            )
        )
        for index, share in enumerate(shares):
            units = _known(share.units)
            _require(
                units > 0
                and share.binding.book is RiskBook.PAPER
                and share.binding.key == original.key
                and share.binding.trade_ref == binding.trade_ref
            )
            terminal = [
                event
                for event in item.events
                if event.kind is ReservationEventKind.TERMINAL and event.binding == share.binding
            ]
            _require(bool(terminal))
            terminal_units = _known(terminal[0].units)
            _require(
                0 <= terminal_units <= units
                and all(event.units == terminal_units for event in terminal)
            )
            fill_units = sum(
                (
                    _known(event.units)
                    for event in item.events
                    if event.kind is ReservationEventKind.FILL and event.binding == share.binding
                ),
                _ZERO,
            )
            _require(0 <= fill_units <= terminal_units)
            order = orders.get(share.binding.client_order_id)
            if order is None:
                _require(terminal_units == 0)
            else:
                request = order.request
                _require(
                    request.dispatch_key
                    == DispatchKey(intent.intent_id, DispatchPurpose.PRIMARY, 0, index)
                    and request.key == original.key
                    and request.scope.book is RiskBook.PAPER
                    and not request.reduce_only
                    and request.quantity == units
                    and request.price == parent.entry_price
                    and request.tif is not None
                    and request.tif.value == "GTX"
                    and request.side.value == parent.side.value
                    and order.status
                    in {
                        OrderStatus.FILLED,
                        OrderStatus.CANCELED,
                        OrderStatus.EXPIRED,
                        OrderStatus.REJECTED,
                    }
                    and all(
                        fill.order_id == order.order_id and fill.quantity > 0
                        for fill in order.fills
                    )
                    and sum((_f(fill.quantity) for fill in order.fills), _ZERO) == terminal_units
                )
            consumed += units
            executed += terminal_units
        _require(consumed <= _f(original.quantity) and self.q == _f(original.quantity) - consumed)
        _require(self.q > 0 and _f(record.quantity) == self.side * executed)
        if executed:
            held = _known(self.held)
            _require(
                _f(held.quantity) == executed
                and held.direction is self.direction
                and held.trade_ref == original.trade_ref
                and held.leverage == parent.target_leverage
                and held.margin_type is parent.target_margin_type
                and held.margin_asset == parent.margin_asset
                and held.stop_price is not None
                and self.side * (_f(held.stop_price) - _f(parent.stop.trigger_price)) >= 0
            )
        else:
            _require(self.held is None)

    def _combines_held(self) -> bool:
        return self.held is not None

    def _held_entry_relation(self) -> None:
        held = _known(self.held)
        _require(held.trade_ref == self._trade_ref and held.direction is self.direction)

    def _duplicates(self) -> tuple[set[str], set[str]]:
        entries, reservations = super()._duplicates()
        reservations.add(self._reservation_id)
        return entries, reservations

    def _sole_pending(self) -> None:
        account = _known(self.inputs.account(self.venue))
        _require(not any(entry.key == self.spec.key for entry in account.working_entries))
        same = [item for item in self.inputs.reservations if item.key == self.spec.key]
        _require(
            len(same) == 1 and same[0].reservation_id == self._reservation_id and same[0].dispatched
        )


class _MinimumCheck(_Check):
    """Independent query context; ordinary executable verification stays default."""

    minimum_query = True


def verify_approval(  # noqa: PLR0913 - the six operands, the answer and the AGGREGATE scope
    intent: TradeIntent,
    inputs: RiskInputs,
    limits: RiskLimitSet,
    state: RiskState,
    derived: DerivedInputs,
    policy: EvaluationPolicy,
    answer: GateAnswer,
    *,
    aggregate: _AggregateView | None = None,
) -> bool:
    """Recompute every approval constraint independently; unknown facts and faults refuse.

    Call this with the internal executable candidate before removing its approval for a dry
    run. Public dry-run/rejected/reducing answers are not executable candidates to verify.
    With ``aggregate`` (the decision's AGGREGATE scope) the approval must also hold in the
    AGGREGATE layer (module docstring).
    """
    try:
        if answer.verdict.effect is not IntentEffect.RISK_INCREASING:
            return False
        inputs = inputs.canonical_snapshot()
        _RawGates(intent, inputs, limits, policy, aggregate).run()
        report = _known(answer.verdict.gates)
        _require(report.open and not report.codes)
        if answer.protection_approval is not None:
            _ProtectionCheck(
                intent, inputs, limits, state, derived, policy, answer, aggregate=aggregate
            ).run()
        else:
            _Check(
                intent, inputs, limits, state, derived, policy, answer, aggregate=aggregate
            ).run()
    except (ArithmeticError, ValueError, TypeError, KeyError, AttributeError, StopIteration):
        return False
    return True


def verify_slice_continuation(  # noqa: PLR0913 - same approval operands plus original parent DATA
    intent: TradeIntent,
    inputs: RiskInputs,
    limits: RiskLimitSet,
    state: RiskState,
    derived: DerivedInputs,
    policy: EvaluationPolicy,
    answer: GateAnswer,
    *,
    continuation: SliceContinuation,
    aggregate: _AggregateView | None = None,
) -> bool:
    """Independently check PAPER's exact unsent parent remainder; no LIVE/dispatch authority."""
    try:
        if answer.verdict.effect is not IntentEffect.RISK_INCREASING:
            return False
        inputs = inputs.canonical_snapshot()
        _RawGates(intent, inputs, limits, policy, aggregate).run()
        report = _known(answer.verdict.gates)
        _require(report.open and not report.codes and answer.protection_approval is None)
        _SliceContinuationCheck(
            intent,
            inputs,
            limits,
            state,
            derived,
            policy,
            answer,
            continuation=continuation,
            aggregate=aggregate,
        ).run()
    except (ArithmeticError, ValueError, TypeError, KeyError, AttributeError, StopIteration):
        return False
    return True


def verify_minimum_approval(  # noqa: PLR0913 - the six operands, the answer and the scope
    intent: TradeIntent,
    inputs: RiskInputs,
    limits: RiskLimitSet,
    state: RiskState,
    derived: DerivedInputs,
    policy: EvaluationPolicy,
    answer: GateAnswer,
    *,
    aggregate: _AggregateView | None = None,
) -> bool:
    """Independently check an internal minimum-query candidate; not commit authority.

    The caller must strip the candidate before returning a feasibility preview.
    Ordinary executable verification deliberately retains original-request budgets.
    With ``aggregate`` the candidate must also hold in the AGGREGATE layer.
    """
    try:
        if intent.action not in {IntentAction.ENTER_LONG, IntentAction.ENTER_SHORT}:
            return False
        if answer.verdict.effect is not IntentEffect.RISK_INCREASING:
            return False
        inputs = inputs.canonical_snapshot()
        _RawGates(intent, inputs, limits, policy, aggregate).run()
        report = _known(answer.verdict.gates)
        _require(report.open and not report.codes and answer.protection_approval is None)
        _MinimumCheck(
            intent, inputs, limits, state, derived, policy, answer, aggregate=aggregate
        ).run()
    except (ArithmeticError, ValueError, TypeError, KeyError, AttributeError, StopIteration):
        return False
    return True
