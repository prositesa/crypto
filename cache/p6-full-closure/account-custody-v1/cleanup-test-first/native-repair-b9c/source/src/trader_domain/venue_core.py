"""Pure deterministic fill, isolated margin and funding model (P5 E10, section8).

The caller supplies the clock, full profile and market observations. Every record
is versioned UNCALIBRATED. No network, database, signing, token issuance, random
fill probability or host clock is involved. The liquidation model is explicitly
an isolated SYNTHETIC_PAPER approximation, not an exchange risk engine.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, replace
from decimal import Context, Decimal, localcontext
from typing import Final, Literal

from trader_domain.clock import NS_PER_MS, Clock
from trader_domain.contract_family import QuantityUnit
from trader_domain.exchange_models import (
    DECIMAL_MAX_DIGITS,
    DECIMAL_MAX_EXPONENT,
    AlgoStatus,
    OrderStatus,
    Side,
    TimeInForce,
)
from trader_domain.exec_ids import Ownership
from trader_domain.risk_inputs import BracketBasis
from trader_domain.risk_intent import OrderKind, RiskBook, WorkingType
from trader_domain.venue_models import AlgoRequest, AlgoType, CapabilityStatus, OrderRequest
from trader_domain.venue_profile import VenueProfile

_ZERO: Final = Decimal(0)
_ONE: Final = Decimal(1)
# Engineering precision covers the native 40 coefficient digits/30 adjusted exponent;
# arithmetic always runs in this local context, independent of the ambient one.
_MATH: Final = Context(prec=400)
_ACTIVE: Final = frozenset({OrderStatus.NEW, OrderStatus.PARTIALLY_FILLED})
LiquidationReason = Literal["SYNTHETIC_COMPUTED_BOUNDARY", "SYNTHETIC_FUNDING_BANKRUPTCY"]
LiquidationPriceSource = Literal["COMPUTED_BOUNDARY", "INJECTED_OBSERVED_MARK"]


def _money(value: Decimal, *, positive: bool = False) -> None:
    if type(value) is not Decimal or not value.is_finite() or (positive and value <= 0):
        raise ValueError("a finite native Decimal is required")
    if len(value.as_tuple().digits) > DECIMAL_MAX_DIGITS or (
        value and abs(value.adjusted()) > DECIMAL_MAX_EXPONENT
    ):
        raise ValueError("financial input exceeds native supported range")


def _time(value: int) -> None:
    if type(value) is not int or value < 0:
        raise ValueError("time is native nonnegative integer nanoseconds")


class VenueRefusal(ValueError):  # noqa: N818 - a venue answer, kept a ValueError for callers
    """A refusal that carries the native venue code a real exchange gives for it.

    -4116 a client id still in use, -2011 a target that is no longer working, -5025 an amend
    of a non-LIMIT order, -5027 an amend that changes nothing. It stays a ValueError so every
    existing caller that treats a refused request as a local refusal keeps working.
    """

    def __init__(self, code: int, message: str) -> None:
        super().__init__(message)
        self.code = code


@dataclass(frozen=True, slots=True)
class LiquidityLevel:
    price: Decimal
    quantity: Decimal

    def __post_init__(self) -> None:
        _money(self.price, positive=True)
        _money(self.quantity, positive=True)


@dataclass(frozen=True, slots=True)
class MarketFrame:
    sequence: int
    utc_ns: int
    mark_price: Decimal
    contract_price: Decimal
    bids: tuple[LiquidityLevel, ...]
    asks: tuple[LiquidityLevel, ...]

    def __post_init__(self) -> None:
        _time(self.sequence)
        _time(self.utc_ns)
        _money(self.mark_price, positive=True)
        _money(self.contract_price, positive=True)
        for side, reverse in ((self.bids, True), (self.asks, False)):
            if type(side) is not tuple or any(type(row) is not LiquidityLevel for row in side):
                raise TypeError("book sides are immutable native liquidity levels")
            prices = tuple(row.price for row in side)
            if prices != tuple(sorted(set(prices), reverse=reverse)):
                raise ValueError("book levels are unique and correctly ordered")
        if self.bids and self.asks and self.bids[0].price >= self.asks[0].price:
            raise ValueError("a book must not be crossed or locked")


@dataclass(frozen=True, slots=True)
class CoreFill:
    order_id: str
    quantity: Decimal
    price: Decimal
    maker: bool
    commission: Decimal
    realized_pnl: Decimal
    utc_ns: int
    liquidation: bool
    adl: bool = False
    model_version: Literal[1] = 1
    calibration: Literal["UNCALIBRATED"] = "UNCALIBRATED"

    liquidation_reason: LiquidationReason | None = None
    liquidation_price_source: LiquidationPriceSource | None = None


@dataclass(frozen=True, slots=True)
class CoreOrder:
    order_id: str
    request: OrderRequest
    status: OrderStatus
    fills: tuple[CoreFill, ...]
    ready_ns: int
    updated_ns: int
    resting: bool
    expiry_reason: str | None
    rejection_code: int | None
    ownership: Ownership = Ownership.OWN
    model_version: Literal[1] = 1
    calibration: Literal["UNCALIBRATED"] = "UNCALIBRATED"

    @property
    def executed_quantity(self) -> Decimal:
        with localcontext(_MATH):
            return sum((row.quantity for row in self.fills), _ZERO)

    def average_price(self, *, inverse: bool) -> Decimal | None:
        if not self.fills:
            return None
        with localcontext(_MATH):
            quantity = self.executed_quantity
            if inverse:
                return quantity / sum((row.quantity / row.price for row in self.fills), _ZERO)
            return sum((row.quantity * row.price for row in self.fills), _ZERO) / quantity


@dataclass(frozen=True, slots=True)
class CoreAlgo:
    algo_id: str
    request: AlgoRequest
    status: AlgoStatus
    child_order_id: str | None
    extreme: Decimal | None
    activated: bool
    updated_ns: int
    model_version: Literal[1] = 1
    calibration: Literal["UNCALIBRATED"] = "UNCALIBRATED"


@dataclass(frozen=True, slots=True)
class CoreIncome:
    transaction_id: str
    amount: Decimal
    utc_ns: int
    income_type: str
    model_version: Literal[1] = 1
    calibration: Literal["UNCALIBRATED"] = "UNCALIBRATED"


class VenueCore:
    """One isolated instrument; shared engine for Sim and the later Paper adapter."""

    def __init__(
        self,
        profile: VenueProfile,
        clock: Clock,
        *,
        wallet: Decimal,
        isolated_collateral: Decimal,
        leverage: int,
        closed_client_id_reusable: bool = False,
    ) -> None:
        if type(profile) is not VenueProfile:
            raise TypeError("profile must be the native immutable data contract")
        if type(closed_client_id_reusable) is not bool:
            raise TypeError("the client id reuse switch is an explicit native boolean")
        self.profile = VenueProfile.model_validate(profile, strict=True)
        if profile.capabilities.scope.book not in {
            RiskBook.SIMULATION,
            RiskBook.BACKTEST,
            RiskBook.PAPER,
        }:
            raise ValueError("an uncalibrated synthetic engine never operates a LIVE book")
        _money(wallet, positive=True)
        _money(isolated_collateral, positive=True)
        if (
            isolated_collateral > wallet
            or type(leverage) is not int
            or not 1 <= leverage <= profile.brackets.tiers[0].max_leverage
        ):
            raise ValueError("explicit collateral must be funded and leverage positive")
        self.clock = clock
        self.wallet = wallet
        self.collateral = isolated_collateral
        self.leverage = leverage
        self.quantity = _ZERO
        self.entry_price: Decimal | None = None
        self.frame: MarketFrame | None = None
        self.orders: dict[str, CoreOrder] = {}
        self.algos: dict[str, CoreAlgo] = {}
        self.income: list[CoreIncome] = []
        self.fills: list[CoreFill] = []
        self._budget: dict[tuple[Side, Decimal], Decimal] = {}
        self._funding_ids: set[str] = set()
        self._serial = 0
        self._last_time = self._now()
        # Same switch as FakeBinance: False refuses every earlier own id with -4116; True
        # refuses only an id whose order is still working, so a resend after a terminal
        # order executes again (a duplicate-order defect stays visible).
        self.closed_client_id_reusable = closed_client_id_reusable
        self._trigger_refusals: set[str] = set()

    def _now(self) -> int:
        value = self.clock.now_utc_ns()
        _time(value)
        return value

    @property
    def inverse(self) -> bool:
        return self.profile.qty_unit is QuantityUnit.CONTRACT_INVERSE

    def _identity(self, prefix: str) -> str:
        self._serial += 1
        return f"{prefix}-{self.profile.key.text}-{self._serial}"

    def notional(self, quantity: Decimal, price: Decimal) -> Decimal:
        with localcontext(_MATH):
            units = abs(quantity) * self.profile.contract_value
            return units if self.inverse else units * price

    def margin_value(self, quantity: Decimal, price: Decimal) -> Decimal:
        with localcontext(_MATH):
            notional = self.notional(quantity, price)
            return notional / price if self.inverse else notional

    def unrealized(self, price: Decimal) -> Decimal:
        if not self.quantity or self.entry_price is None:
            return _ZERO
        with localcontext(_MATH):
            if self.inverse:
                return (
                    self.quantity * self.profile.contract_value * (1 / self.entry_price - 1 / price)
                )
            return self.quantity * self.profile.contract_value * (price - self.entry_price)

    def maintenance(self, price: Decimal) -> Decimal:
        with localcontext(_MATH):
            table = self.profile.brackets
            size = (
                self.notional(self.quantity, price)
                if table.basis is BracketBasis.NOTIONAL
                else abs(self.quantity)
            )
            tier = next((tier for tier in table.tiers if tier.floor <= size < tier.cap), None)
            if tier is None and size >= table.tiers[-1].cap:
                # As P4 liquidation_price: a size that a mark move carries at or above the last
                # cap is measured on the last tier; the table never refuses an open position.
                tier = table.tiers[-1]
            if tier is None:
                raise ValueError("position exceeds the explicitly supplied bracket table")
            amount = max(
                _ZERO, self.notional(self.quantity, price) * tier.maint_margin_ratio - tier.cum
            )
            return amount / price if self.inverse else amount

    def liquidation_price(self) -> Decimal | None:
        if not self.quantity or self.entry_price is None:
            return None
        with localcontext(_MATH):
            magnitude = abs(self.quantity) * self.profile.contract_value
            sign = _ONE if self.quantity > 0 else -_ONE
            for tier in self.profile.brackets.tiers:
                rate, cum = tier.maint_margin_ratio, tier.cum
                if self.inverse:
                    denominator = self.collateral + sign * magnitude / self.entry_price
                    if not denominator:
                        continue
                    price = (sign * magnitude + magnitude * rate - cum) / denominator
                else:
                    denominator = magnitude * (sign - rate)
                    price = (
                        sign * magnitude * self.entry_price - self.collateral - cum
                    ) / denominator
                if price <= 0:
                    continue
                size = (
                    self.notional(self.quantity, price)
                    if self.profile.brackets.basis is BracketBasis.NOTIONAL
                    else abs(self.quantity)
                )
                if tier.floor <= size < tier.cap:
                    return price
            return None

    def _check_request(self, request: OrderRequest) -> None:
        if (
            type(request) is not OrderRequest
            or request.key != self.profile.key
            or request.scope != self.profile.capabilities.scope
        ):
            raise ValueError(
                "the native order must match the explicit profile scope and instrument"
            )
        p = self.profile
        with localcontext(_MATH):
            if (
                not p.minimum_quantity <= request.quantity <= p.maximum_quantity
                or request.quantity % p.quantity_step
            ):
                raise ValueError("quantity violates the explicit native filters")
            if request.price is not None and request.price % p.price_tick:
                raise ValueError("limit price violates the explicit tick")
            if self.inverse and request.quantity % 1:
                raise ValueError("inverse quantities are integer contracts")
        if request.tif is TimeInForce.GTD and not p.capabilities.gtd:
            raise ValueError("GTD is not supported by the supplied profile")
        if request.tif is TimeInForce.GTX and p.capabilities.post_only_tif is not TimeInForce.GTX:
            raise ValueError("post-only is not supported by the supplied profile")

    def accept(self, request: OrderRequest) -> CoreOrder:
        if type(request) is not OrderRequest:
            raise TypeError("order requires its exact native request model")
        request = OrderRequest.model_validate(request, strict=True)
        self._check_request(request)
        if any(
            row.request.client_id == request.client_id
            and (row.status in _ACTIVE or not self.closed_client_id_reusable)
            for row in self.own_orders()
        ):
            raise VenueRefusal(-4116, "duplicate client id never re-executes")
        now = self._now()
        row = CoreOrder(
            self._identity("SIM"),
            request,
            OrderStatus.NEW,
            (),
            now + self.profile.latency_ns,
            now,
            resting=False,
            expiry_reason=None,
            rejection_code=None,
        )
        self.orders[row.order_id] = row
        self.advance()
        return self.orders[row.order_id]

    def own_orders(self) -> tuple[CoreOrder, ...]:
        """Orders this account sent; exchange liquidation/ADL rows never answer a client id."""
        return tuple(row for row in self.orders.values() if row.ownership is Ownership.OWN)

    def cancel(self, order_id: str) -> CoreOrder:
        row = self.orders[order_id]
        if row.status in _ACTIVE:
            row = replace(row, status=OrderStatus.CANCELED, updated_ns=self._now())
            self.orders[order_id] = row
        return row

    def _post_only_crosses(self, request: OrderRequest) -> bool:
        frame = self.frame
        if frame is None or request.tif is not TimeInForce.GTX or request.price is None:
            return False
        side = frame.asks if request.side is Side.BUY else frame.bids
        if not side:
            return False
        best = side[0].price
        return best <= request.price if request.side is Side.BUY else best >= request.price

    def revise(
        self, order_id: str, *, quantity: Decimal | None, price: Decimal | None
    ) -> CoreOrder:
        row = self.orders[order_id]
        if row.status not in _ACTIVE:
            raise VenueRefusal(-2011, "only a working order can be amended")
        if row.request.order_type is not OrderKind.LIMIT:
            raise VenueRefusal(-5025, "only a working LIMIT can be amended")
        data = {name: getattr(row.request, name) for name in OrderRequest.model_fields}
        if quantity is not None:
            data["quantity"] = quantity
        if price is not None:
            data["price"] = price
        request = OrderRequest.model_validate(data, strict=True)
        self._check_request(request)
        if (request.quantity, request.price) == (row.request.quantity, row.request.price):
            raise VenueRefusal(-5027, "an amend must change quantity or price")
        now = self._now()
        if request.quantity <= row.executed_quantity or self._post_only_crosses(request):
            # Binance modify: a new quantity at or below the executed one, or a GTX price
            # that would execute at once, cancels the working order (FakeBinance _modify).
            row = replace(row, request=request, status=OrderStatus.CANCELED, updated_ns=now)
            self.orders[order_id] = row
            return row
        row = replace(
            row,
            request=request,
            ready_ns=now + self.profile.latency_ns,
            # A post-only order checked at the amend never takes later: it rests as maker.
            resting=request.tif is TimeInForce.GTX,
            updated_ns=now,
        )
        self.orders[order_id] = row
        self.advance()
        return self.orders[order_id]

    def _reducible(self, request: OrderRequest) -> Decimal:
        if not request.reduce_only:
            return request.quantity
        if not self.quantity or (request.side is Side.BUY) == (self.quantity > 0):
            return _ZERO
        return min(request.quantity, abs(self.quantity))

    def _plan(self, row: CoreOrder) -> list[tuple[Decimal, Decimal, bool]]:
        frame = self.frame
        if frame is None:
            return []
        request = row.request
        side = frame.asks if request.side is Side.BUY else frame.bids
        remaining = min(request.quantity - row.executed_quantity, self._reducible(request))
        plan: list[tuple[Decimal, Decimal, bool]] = []
        with localcontext(_MATH):
            low = frame.mark_price * (1 - self.profile.market_take_bound)
            high = frame.mark_price * (1 + self.profile.market_take_bound)
            for level in side:
                if request.order_type is OrderKind.MARKET and not low <= level.price <= high:
                    continue
                if request.price is not None:
                    crosses = (
                        level.price <= request.price
                        if request.side is Side.BUY
                        else level.price >= request.price
                    )
                    if row.resting:
                        crosses = (
                            level.price < request.price
                            if request.side is Side.BUY
                            else level.price > request.price
                        )
                    if not crosses:
                        break
                amount = min(remaining, self._budget.get((request.side, level.price), _ZERO))
                if amount:
                    plan.append((level.price, amount, row.resting))
                    remaining -= amount
                if remaining == 0:
                    break
        return plan

    def _booking(
        self, signed: Decimal, price: Decimal, fee: Decimal
    ) -> tuple[Decimal, Decimal | None, Decimal]:
        old, entry = self.quantity, self.entry_price
        with localcontext(_MATH):
            new = old + signed
            realized = _ZERO
            if old and entry is not None and old * signed < 0:
                closed = min(abs(old), abs(signed))
                sign = _ONE if old > 0 else -_ONE
                realized = (
                    sign
                    * closed
                    * self.profile.contract_value
                    * ((1 / entry - 1 / price) if self.inverse else (price - entry))
                )
            if not new:
                new_entry = None
            elif not old or old * new < 0:
                new_entry = price
            elif old * signed > 0 and entry is not None:
                new_entry = (
                    (abs(old) + abs(signed)) / (abs(old) / entry + abs(signed) / price)
                    if self.inverse
                    else (abs(old) * entry + abs(signed) * price) / abs(new)
                )
            else:
                new_entry = entry
            return new, new_entry, realized - fee

    def _fill(
        self,
        row: CoreOrder,
        price: Decimal,
        quantity: Decimal,
        *,
        maker: bool,
        liquidation: bool = False,
        liquidation_reason: LiquidationReason | None = None,
        liquidation_price_source: LiquidationPriceSource | None = None,
    ) -> CoreOrder:
        with localcontext(_MATH):
            fee = self.margin_value(quantity, price) * (
                self.profile.liquidation_fee
                if liquidation
                else (self.profile.maker_fee if maker else self.profile.taker_fee)
            )
            signed = quantity if row.request.side is Side.BUY else -quantity
            new, entry, change = self._booking(signed, price, fee)
            realized = change + fee
            self.quantity, self.entry_price = new, entry
            self.wallet += change
            self.collateral += change
            fill = CoreFill(
                row.order_id,
                quantity,
                price,
                maker,
                fee,
                realized,
                self._now(),
                liquidation,
                liquidation_reason=liquidation_reason,
                liquidation_price_source=liquidation_price_source,
            )
            self.fills.append(fill)
            row = replace(
                row,
                fills=(*row.fills, fill),
                updated_ns=self._now(),
                ownership=Ownership.EXCHANGE_LIQUIDATION if liquidation else row.ownership,
            )
            status = (
                OrderStatus.FILLED
                if row.executed_quantity == row.request.quantity
                else OrderStatus.PARTIALLY_FILLED
            )
            return replace(row, status=status)

    def _initial_refusal(self, row: CoreOrder, best: Decimal | None) -> CoreOrder | None:
        request, now = row.request, self._now()
        frame = self.frame
        if frame is None:
            return None
        with localcontext(_MATH):
            if not row.resting and best is not None:
                if (
                    request.tif is TimeInForce.GTX
                    and request.price is not None
                    and (
                        best <= request.price if request.side is Side.BUY else best >= request.price
                    )
                ):
                    return replace(
                        row, status=OrderStatus.REJECTED, rejection_code=-5022, updated_ns=now
                    )
                if (
                    request.order_type is OrderKind.MARKET
                    and not frame.mark_price * self.profile.percent_price_down
                    <= best
                    <= frame.mark_price * self.profile.percent_price_up
                ):
                    return replace(
                        row, status=OrderStatus.REJECTED, rejection_code=-4131, updated_ns=now
                    )
            if request.reduce_only and not self._reducible(request):
                return replace(
                    row, status=OrderStatus.EXPIRED, expiry_reason="REDUCE_ONLY", updated_ns=now
                )
        return None

    def _execute(self, row: CoreOrder) -> CoreOrder:
        frame = self.frame
        if frame is None:
            return row
        request = row.request
        now = self._now()
        side = frame.asks if request.side is Side.BUY else frame.bids
        with localcontext(_MATH):
            best = side[0].price if side else None
            refusal = self._initial_refusal(row, best)
            if refusal is not None:
                return refusal
            plan = self._plan(row)
            available = sum((quantity for _, quantity, _ in plan), _ZERO)
            if (
                request.tif is TimeInForce.FOK
                and available != request.quantity - row.executed_quantity
            ):
                return replace(
                    row, status=OrderStatus.REJECTED, rejection_code=-5021, updated_ns=now
                )
            # Preflight the whole proposed fill before consuming liquidity or changing state.
            original = self.quantity, self.entry_price, self.wallet, self.collateral
            valid = True
            try:
                for level_price, amount, maker in plan:
                    price = request.price if maker and request.price is not None else level_price
                    fee = self.margin_value(amount, price) * (
                        self.profile.maker_fee if maker else self.profile.taker_fee
                    )
                    signed = amount if request.side is Side.BUY else -amount
                    before_quantity = self.quantity
                    new, entry, change = self._booking(signed, price, fee)
                    self.quantity, self.entry_price = new, entry
                    self.wallet += change
                    self.collateral += change
                    size = (
                        self.notional(new, price)
                        if self.profile.brackets.basis is BracketBasis.NOTIONAL
                        else abs(new)
                    )
                    tier = next(
                        (
                            tier
                            for tier in self.profile.brackets.tiers
                            if tier.floor <= size < tier.cap
                        ),
                        None,
                    )
                    increases = (
                        before_quantity == 0
                        or before_quantity * new < 0
                        or new.copy_abs() > before_quantity.copy_abs()
                    )
                    if new and (
                        tier is None
                        or (
                            increases
                            and (
                                self.leverage > tier.max_leverage
                                or self.margin_value(new, price) / self.leverage > self.collateral
                                or self.wallet < 0
                            )
                        )
                    ):
                        valid = False
                        break
            finally:
                self.quantity, self.entry_price, self.wallet, self.collateral = original
            reference = request.price if request.price is not None else best
            if not valid or (
                reference is not None
                and self.notional(request.quantity, reference) < self.profile.minimum_notional
                and not request.reduce_only
            ):
                return replace(
                    row, status=OrderStatus.REJECTED, rejection_code=-2019, updated_ns=now
                )
            for level_price, amount, maker in plan:
                price = request.price if maker and request.price is not None else level_price
                row = self._fill(row, price, amount, maker=maker)
                self._budget[(request.side, level_price)] -= amount
            if row.status is not OrderStatus.FILLED and (
                request.order_type is OrderKind.MARKET
                or request.tif in {TimeInForce.IOC, TimeInForce.FOK}
            ):
                return replace(
                    row,
                    status=OrderStatus.EXPIRED,
                    expiry_reason="9"
                    if request.order_type is OrderKind.MARKET
                    else "IOC_REMAINDER",
                    updated_ns=now,
                )
            return replace(row, resting=True)

    def conditional(self, request: AlgoRequest) -> CoreAlgo:
        if type(request) is not AlgoRequest:
            raise TypeError("conditional requires its exact native request model")
        request = AlgoRequest.model_validate(request, strict=True)
        if (
            type(request) is not AlgoRequest
            or request.key != self.profile.key
            or request.scope != self.profile.capabilities.scope
        ):
            raise ValueError("conditional scope and instrument must match")
        if request.working_type is not WorkingType.MARK_PRICE:
            raise ValueError("the specified synthetic trigger is MARK_PRICE")
        caps = self.profile.capabilities
        if not caps.algo_params_verified or (
            request.close_position and caps.close_position_stop is not CapabilityStatus.VERIFIED
        ):
            raise ValueError(
                "conditional parameters and close-position capability must be verified"
            )
        if request.tif is TimeInForce.GTD and not caps.gtd:
            raise ValueError("conditional GTD is not supported by the supplied profile")
        if request.tif is TimeInForce.GTX and caps.post_only_tif is not TimeInForce.GTX:
            raise ValueError("conditional post-only is not supported by the supplied profile")
        if any(
            row.request.client_id == request.client_id and row.status is AlgoStatus.NEW
            for row in self.algos.values()
        ):
            # FakeBinance _place_algo: only a working conditional holds its client algo id.
            raise VenueRefusal(-4116, "duplicate conditional id never re-executes")
        row = CoreAlgo(
            self._identity("ALGO"),
            request,
            AlgoStatus.NEW,
            None,
            None,
            activated=False,
            updated_ns=self._now(),
        )
        self.algos[row.algo_id] = row
        self.advance()
        return self.algos[row.algo_id]

    def cancel_conditional(self, algo_id: str) -> CoreAlgo:
        row = self.algos[algo_id]
        if row.status is AlgoStatus.NEW:
            row = replace(row, status=AlgoStatus.CANCELED, updated_ns=self._now())
            self.algos[algo_id] = row
        return row

    def refuse_when_triggered(self, algo_id: str) -> None:
        """Scripted fault: this working conditional is REJECTED when it triggers (no child)."""
        if self.algos[algo_id].status is not AlgoStatus.NEW:
            raise ValueError("only a working conditional can be refused at its trigger")
        self._trigger_refusals.add(algo_id)

    def _triggered(self, row: CoreAlgo, mark: Decimal) -> tuple[CoreAlgo, bool]:
        request = row.request
        buy = request.side is Side.BUY
        triggered = False
        with localcontext(_MATH):
            if request.algo_type is AlgoType.TRAILING_STOP_MARKET:
                activation = request.activation_price
                active = (
                    row.activated
                    or activation is None
                    or (mark <= activation if buy else mark >= activation)
                )
                if active:
                    extreme = (
                        mark
                        if row.extreme is None
                        else (min(row.extreme, mark) if buy else max(row.extreme, mark))
                    )
                    callback = request.callback_rate
                    if callback is None:
                        raise ValueError("trailing callback is required")
                    triggered = (
                        mark >= extreme * (1 + callback / 100)
                        if buy
                        else mark <= extreme * (1 - callback / 100)
                    )
                    row = replace(row, extreme=extreme, activated=True, updated_ns=self._now())
            elif request.trigger_price is not None:
                stop = request.algo_type in {AlgoType.STOP, AlgoType.STOP_MARKET}
                triggered = (
                    (mark >= request.trigger_price if buy else mark <= request.trigger_price)
                    if stop
                    else (mark <= request.trigger_price if buy else mark >= request.trigger_price)
                )
        return row, triggered

    def _triggers(self) -> None:
        if self.frame is None:
            return
        now, mark = self._now(), self.frame.mark_price
        for identity, original in tuple(self.algos.items()):
            request = original.request
            if original.status is not AlgoStatus.NEW:
                continue
            if (
                request.good_till_date_ms is not None
                and now // NS_PER_MS >= request.good_till_date_ms
            ):
                self.algos[identity] = replace(original, status=AlgoStatus.EXPIRED, updated_ns=now)
                continue
            row, triggered = self._triggered(original, mark)
            self.algos[identity] = row
            if not triggered:
                continue
            if request.price_protect:
                with localcontext(_MATH):
                    if (
                        abs(mark - self.frame.contract_price) / self.frame.contract_price
                        > self.profile.trigger_protect
                    ):
                        continue
            if identity in self._trigger_refusals:
                self._trigger_refusals.discard(identity)
                self.algos[identity] = replace(row, status=AlgoStatus.REJECTED, updated_ns=now)
                continue
            quantity = self.quantity.copy_abs() if request.close_position else request.quantity
            if quantity is None or not quantity:
                self.algos[identity] = replace(row, status=AlgoStatus.EXPIRED, updated_ns=now)
                continue
            limit = request.limit_price is not None
            try:
                child = OrderRequest(
                    scope=request.scope,
                    key=request.key,
                    dispatch_key=request.dispatch_key,
                    envelope=request.envelope,
                    client_id=request.client_id,
                    side=request.side,
                    stp=request.stp,
                    resp_type=request.resp_type,
                    order_type=OrderKind.LIMIT if limit else OrderKind.MARKET,
                    quantity=quantity,
                    price=request.limit_price,
                    tif=request.tif,
                    good_till_date_ms=request.good_till_date_ms,
                    reduce_only=True,
                )
                accepted = self.accept(child)
            except ValueError:
                # FakeBinance _activate: a refused child placement (its client id still in
                # use, a filter) leaves the conditional REJECTED; the frame still applies.
                self.algos[identity] = replace(row, status=AlgoStatus.REJECTED, updated_ns=now)
                continue
            self.algos[identity] = replace(
                row, status=AlgoStatus.TRIGGERED, child_order_id=accepted.order_id, updated_ns=now
            )

    def advance(self) -> None:
        now = self._now()
        if now < self._last_time:
            raise ValueError("synthetic exchange time cannot move backwards")
        self._last_time = now
        for identity, row in tuple(self.orders.items()):
            if row.status not in _ACTIVE:
                continue
            expiry = row.request.good_till_date_ms
            if expiry is not None and now // NS_PER_MS >= expiry:
                self.orders[identity] = replace(
                    row, status=OrderStatus.CANCELED, expiry_reason="GTD", updated_ns=now
                )
            elif row.ready_ns <= now:
                self.orders[identity] = self._execute(row)

    def observe(self, frame: MarketFrame) -> None:
        if type(frame) is not MarketFrame or frame.utc_ns != self._now():
            raise ValueError("a frame must describe the injected clock's exact current instant")
        if self.frame is not None and frame.sequence <= self.frame.sequence:
            raise ValueError("book updates must advance; one update cannot refill its budget")
        # A frame applies whole or not at all: a refusal while it is applied (a synthetic table
        # with no liquidation boundary) restores the previous frame, budget and every record.
        with self._atomic():
            self.frame = frame
            self._budget = {
                (side, row.price): row.quantity
                for side, levels in ((Side.BUY, frame.asks), (Side.SELL, frame.bids))
                for row in levels
            }
            self._check_liquidation()
            self._triggers()
            self.advance()

    @contextmanager
    def _atomic(self) -> Iterator[None]:
        scalars = (
            self.quantity,
            self.entry_price,
            self.wallet,
            self.collateral,
            self.leverage,
            self.frame,
            self._serial,
            self._last_time,
        )
        orders, algos = (self.orders.copy(), self.algos.copy())
        fills, income = (self.fills[:], self.income[:])
        funding_ids, budget = (self._funding_ids.copy(), self._budget.copy())
        refusals = self._trigger_refusals.copy()
        committed = False
        try:
            yield
            committed = True
        finally:
            if not committed:
                (
                    self.quantity,
                    self.entry_price,
                    self.wallet,
                    self.collateral,
                    self.leverage,
                    self.frame,
                    self._serial,
                    self._last_time,
                ) = scalars
                self.orders.clear()
                self.orders.update(orders)
                self.algos.clear()
                self.algos.update(algos)
                self.fills[:] = fills
                self.income[:] = income
                self._funding_ids.clear()
                self._funding_ids.update(funding_ids)
                self._budget = budget
                self._trigger_refusals.clear()
                self._trigger_refusals.update(refusals)

    def _check_liquidation(self, *, funding: bool = False) -> None:
        if self.frame is None:
            return
        frame = self.frame
        with localcontext(_MATH):
            if self.quantity and self.collateral + self.unrealized(
                frame.mark_price
            ) <= self.maintenance(frame.mark_price):
                boundary = self.liquidation_price()
                if boundary is not None:
                    # P5 section8: the computed boundary remains the normal price.
                    self._liquidate(
                        boundary,
                        reason="SYNTHETIC_COMPUTED_BOUNDARY",
                        price_source="COMPUTED_BOUNDARY",
                    )
                elif funding:
                    # Explicit user expansion: funding insolvency with no positive
                    # boundary executes at the injected observed mark. It is an
                    # UNCALIBRATED synthetic bankruptcy, never exchange-verified.
                    self._liquidate(
                        frame.mark_price,
                        reason="SYNTHETIC_FUNDING_BANKRUPTCY",
                        price_source="INJECTED_OBSERVED_MARK",
                    )
                else:
                    raise ValueError(
                        "no positive liquidation boundary in the supplied synthetic table"
                    )

    def _liquidate(
        self, price: Decimal, *, reason: LiquidationReason, price_source: LiquidationPriceSource
    ) -> None:
        for identity in tuple(self.orders):
            self.cancel(identity)
        for identity in tuple(self.algos):
            self.cancel_conditional(identity)
        prefix = (
            "autoclose-PAPER-funding-bankruptcy-UNCALIBRATED"
            if reason == "SYNTHETIC_FUNDING_BANKRUPTCY"
            else "autoclose-PAPER"
        )
        row = self._close_row(self.quantity.copy_abs(), prefix, Ownership.EXCHANGE_LIQUIDATION)
        self.orders[row.order_id] = self._fill(
            row,
            price,
            self.quantity.copy_abs(),
            maker=False,
            liquidation=True,
            liquidation_reason=reason,
            liquidation_price_source=price_source,
        )

    def _close_row(self, quantity: Decimal, prefix: str, ownership: Ownership) -> CoreOrder:
        # The request is only a typed template (key, scope, dispatch data); the row is owned by
        # the exchange, so own_orders() and every client-id lookup never return it.
        source = next((row.request for row in reversed(tuple(self.orders.values()))), None)
        if source is None:
            raise ValueError("an open simulated position must have a recorded originating order")
        data = {name: getattr(source, name) for name in OrderRequest.model_fields}
        data.update(
            side=Side.SELL if self.quantity > 0 else Side.BUY,
            order_type=OrderKind.MARKET,
            quantity=quantity,
            price=None,
            tif=None,
            good_till_date_ms=None,
            reduce_only=True,
        )
        request = OrderRequest.model_validate(data, strict=True)
        identity = self._identity(prefix)
        return CoreOrder(
            identity,
            request,
            OrderStatus.NEW,
            (),
            self._now(),
            self._now(),
            resting=False,
            expiry_reason=None,
            rejection_code=None,
            ownership=ownership,
        )

    def delever(self, quantity: Decimal, price: Decimal, commission: Decimal) -> CoreOrder:
        """Explicit SIM ADL native fill: never approximate or invent an ADL event."""
        if self.profile.capabilities.scope.book not in {RiskBook.SIMULATION, RiskBook.BACKTEST}:
            raise ValueError("ADL injection belongs only to the explicit virtual simulator")
        _money(quantity, positive=True)
        _money(price, positive=True)
        _money(commission)
        if (
            not self.quantity
            or quantity > self.quantity.copy_abs()
            or (self.inverse and quantity != quantity.to_integral_value())
        ):
            raise ValueError("ADL can only reduce an existing native position")
        with localcontext(_MATH):
            if quantity % self.profile.quantity_step:
                raise ValueError("ADL quantity must follow the explicit native step")
        row = self._close_row(quantity, "adl-SIM", Ownership.EXCHANGE_ADL)
        with localcontext(_MATH):
            signed = -quantity if self.quantity > 0 else quantity
            new, entry, change = self._booking(signed, price, commission)
            self.quantity, self.entry_price = new, entry
            self.wallet += change
            self.collateral += change
            fill = CoreFill(
                row.order_id,
                quantity,
                price,
                maker=False,
                commission=commission,
                realized_pnl=change + commission,
                utc_ns=self._now(),
                liquidation=False,
                adl=True,
            )
        self.fills.append(fill)
        result = replace(
            row, status=OrderStatus.FILLED, fills=(fill,), ownership=Ownership.EXCHANGE_ADL
        )
        self.orders[row.order_id] = result
        return result

    @contextmanager
    def funding_transaction(self) -> Iterator[None]:
        """Atomic funding and its synthetic close, including caller native recording."""
        scalars = (
            self.quantity,
            self.entry_price,
            self.wallet,
            self.collateral,
            self._serial,
            self._last_time,
        )
        orders, algos = (self.orders.copy(), self.algos.copy())
        fills, income = (self.fills[:], self.income[:])
        funding_ids, budget = (self._funding_ids.copy(), self._budget.copy())
        committed = False
        try:
            yield
            committed = True
        finally:
            if not committed:
                (
                    self.quantity,
                    self.entry_price,
                    self.wallet,
                    self.collateral,
                    self._serial,
                    self._last_time,
                ) = scalars
                self.orders.clear()
                self.orders.update(orders)
                self.algos.clear()
                self.algos.update(algos)
                self.fills[:] = fills
                self.income[:] = income
                self._funding_ids.clear()
                self._funding_ids.update(funding_ids)
                self._budget.clear()
                self._budget.update(budget)

    def funding(self, transaction_id: str, rate: Decimal, *, utc_ns: int) -> CoreIncome:
        _money(rate)
        _time(utc_ns)
        if type(transaction_id) is not str or not transaction_id or utc_ns != self._now():
            raise ValueError("funding needs an explicit id at the injected current instant")
        if transaction_id in self._funding_ids:
            raise ValueError("a funding transaction cannot be booked twice")
        if self.frame is None:
            raise ValueError("funding needs an explicit mark observation")
        with self.funding_transaction():
            with localcontext(_MATH):
                signed_value = self.margin_value(self.quantity, self.frame.mark_price) * (
                    _ONE if self.quantity >= 0 else -_ONE
                )
                amount = -signed_value * rate
                self.wallet += amount
                self.collateral += amount
            row = CoreIncome(transaction_id, amount, utc_ns, "FUNDING_FEE")
            self._funding_ids.add(transaction_id)
            self.income.append(row)
            self._check_liquidation(funding=True)
            return row
