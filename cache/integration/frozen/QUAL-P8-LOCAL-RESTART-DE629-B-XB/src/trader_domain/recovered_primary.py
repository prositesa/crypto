"""Exchange evidence for a lost PRIMARY. A recovered execution grants no order authority."""

from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal
from fractions import Fraction
from typing import TYPE_CHECKING, Annotated, Literal

from pydantic import Field

from trader_domain.canonical_json import CROCKFORD_ALPHABET, loads_strict
from trader_domain.contract_family import ContractVenue, QuantityUnit, quantity_unit_of
from trader_domain.exchange_models import (
    AlgoStatus,
    OrderStatus,
    PositionSide,
    Side,
    TimeInForce,
    WorkingType,
)
from trader_domain.exec_ids import ClientIdRole, Ownership, classify_client_id
from trader_domain.risk_intent import RiskBook
from trader_domain.venue_models import (
    AlgoType,
    ConfigKind,
    VenueAlgo,
    VenueFill,
    VenueOrder,
    VenuePosition,
)
from trader_domain.venues import VenueId, require_binance_segment

if TYPE_CHECKING:
    from trader_domain.recon_model import CapturedRead, ReadSet, SegmentReads
    from trader_domain.venues import InstrumentKey


class PrimaryRecoveryError(ValueError):
    """The original venue observations cannot establish this open exposure."""


@dataclass(frozen=True, slots=True)
class RecoveredAccountProtection:
    """A venue STOP observed at an actual Core receipt, not an initial-risk fact."""

    order: VenueAlgo
    receive_boot_id: str
    received_mono_ns: int

    def __post_init__(self) -> None:
        if (
            type(self.order) is not VenueAlgo
            or type(self.receive_boot_id) is not str
            or not self.receive_boot_id
            or type(self.received_mono_ns) is not int
            or self.received_mono_ns < 0
        ):
            raise PrimaryRecoveryError("RECOVERY_ACCOUNT_PROTECTION_INVALID")

    def covers(self, position: VenuePosition) -> bool:
        if position.scope.venue_id is not VenueId.BINANCE:
            return False
        require_binance_segment(position.scope.segment)
        order = self.order
        return (
            position.signed_quantity != 0
            and position.scope.segment is ContractVenue.USD_M
            and (order.scope, order.key, order.family)
            == (position.scope, position.key, position.family)
            and order.side is (Side.SELL if position.signed_quantity > 0 else Side.BUY)
            and order.position_side is PositionSide.BOTH
            and order.algo_type is AlgoType.STOP_MARKET
            and order.status is AlgoStatus.NEW
            and order.working_type is WorkingType.MARK_PRICE
            and order.tif is TimeInForce.GTC
            and order.good_till_date_ms is None
            and order.price_protect is False
            and order.child_order_id is None
            and order.empty_child_id_observed is True
            and order.trigger_price is not None
            and order.trigger_price > 0
            and (
                order.close_position is True
                or (
                    order.reduce_only is True
                    and order.quantity is not None
                    and order.quantity >= abs(position.signed_quantity)
                )
            )
        )

    def semantic_key(self) -> tuple[object, ...]:
        """Only a change to the actual protection, not receipt or exchange update time."""
        order = self.order
        return order.algo_id, order.side, order.trigger_price, order.quantity, order.close_position


@dataclass(frozen=True, slots=True)
class RecoveredAccountPosition:
    """Durable account-position identity; it makes no claim about a lost entry intent.

    The Store version tracks position and observed protection changes, not mark
    movement or receipt time. It is not yet a complete P11 review version: target,
    deadline and trail producers must be integrated before a review can use it.
    Historical entry details remain unknown until established by native producers.
    """

    trade_ref: str
    position: VenuePosition
    state_ver: int
    retired: bool
    stop_price: Decimal | None = None
    protection: Annotated[
        RecoveredAccountProtection | None, Field(exclude_if=lambda value: value is None)
    ] = None

    def __post_init__(self) -> None:
        protection: object = self.protection
        retired: object = self.retired
        if (
            type(self.trade_ref) is not str
            or re.fullmatch(rf"trd_[{CROCKFORD_ALPHABET}]{{26}}", self.trade_ref) is None
            or type(self.position) is not VenuePosition
            or type(self.state_ver) is not int
            or self.state_ver < 0
            or type(retired) is not bool
            or retired != (self.position.signed_quantity == 0)
            or (
                protection is not None
                and (
                    type(protection) is not RecoveredAccountProtection
                    or not protection.covers(self.position)
                    or self.stop_price != protection.order.trigger_price
                )
            )
            or (
                self.stop_price is not None
                and (
                    type(self.stop_price) is not Decimal
                    or not self.stop_price.is_finite()
                    or self.stop_price <= 0
                )
            )
        ):
            raise PrimaryRecoveryError("RECOVERY_ACCOUNT_POSITION_INVALID")


@dataclass(frozen=True, slots=True)
class RecoveredWorkingStop:
    row: VenueAlgo
    original_response: str

    def __post_init__(self) -> None:
        stop = self.row
        raw = loads_strict(self.original_response.encode("utf8"))
        if (
            type(stop) is not VenueAlgo
            or stop.client_id is None
            or classify_client_id(stop.client_id) is not Ownership.OWN
            or not stop.client_id.startswith(ClientIdRole.GPS.value)
            or type(raw) is not dict
            or type(raw.get("algoId")) not in (str, int)
            or str(raw["algoId"]) != stop.algo_id
            or raw.get("clientAlgoId") != stop.client_id
            or raw.get("symbol") != stop.key.symbol
            or raw.get("side") != stop.side.value
            or raw.get("orderType") != stop.algo_type.value
            or raw.get("positionSide") != PositionSide.BOTH.value
            or raw.get("workingType") != WorkingType.MARK_PRICE.value
            or type(raw.get("triggerPrice")) is not str
            or raw.get("closePosition") is not stop.close_position
            or raw.get("reduceOnly") is not stop.reduce_only
            or raw.get("priceProtect") is not False
            or stop.algo_type is not AlgoType.STOP_MARKET
            or stop.status is not AlgoStatus.NEW
            or stop.price_protect is not False
            or stop.position_side is not PositionSide.BOTH
            or stop.working_type is not WorkingType.MARK_PRICE
            or stop.child_order_id is not None
            or stop.trigger_price is None
            or stop.trigger_price <= 0
        ):
            raise PrimaryRecoveryError("RECOVERY_ORIGINAL_WORKING_GUARD_STOP_REQUIRED")
        if Fraction(raw["triggerPrice"]) != stop.trigger_price:
            raise PrimaryRecoveryError("RECOVERY_ORIGINAL_WORKING_GUARD_STOP_REQUIRED")

    def covers(self, position: VenuePosition) -> bool:
        row = self.row
        if (row.scope, row.key, row.family) != (position.scope, position.key, position.family):
            return False
        if (
            row.trigger_price is None
            or position.mark_price is None
            or position.signed_quantity == 0
        ):
            return False
        long = position.signed_quantity > 0
        liquidation = position.liquidation_price
        return (
            row.side is (Side.SELL if long else Side.BUY)
            and (
                row.trigger_price < position.mark_price
                if long
                else row.trigger_price > position.mark_price
            )
            and (
                not liquidation
                or (row.trigger_price > liquidation if long else row.trigger_price < liquidation)
            )
            and (
                row.close_position is True
                or (
                    row.reduce_only is True
                    and row.quantity is not None
                    and row.quantity >= abs(position.signed_quantity)
                )
            )
        )

    def observed(self, read: ReadSet) -> bool:
        packet = read.segment(self.row.scope)
        captured = None if packet is None else packet.algos
        if (
            captured is None
            or not captured.complete
            or not captured.result.outcome.data_trustworthy
        ):
            return False
        return self.row in (captured.result.snapshot or ())


@dataclass(frozen=True, slots=True)
class RecoveredPrimary:
    order: VenueOrder
    fills: tuple[VenueFill, ...]
    position: VenuePosition
    original_response: str | None
    working_stop: Annotated[
        RecoveredWorkingStop | None, Field(exclude_if=lambda value: value is None)
    ] = None
    origin: Annotated[
        Literal["ORIGINAL_PRIMARY", "RECOVERED_ACCOUNT"],
        Field(exclude_if=lambda value: value == "ORIGINAL_PRIMARY"),
    ] = "ORIGINAL_PRIMARY"

    def __post_init__(self) -> None:
        if (
            type(self.order) is not VenueOrder
            or type(self.position) is not VenuePosition
            or type(self.fills) is not tuple
            or any(type(fill) is not VenueFill for fill in self.fills)
        ):
            raise PrimaryRecoveryError("RECOVERY_EXACT_NATIVE_MODELS_REQUIRED")
        order = self.order
        origin: object = self.origin
        if origin == "RECOVERED_ACCOUNT":
            if self.original_response is not None:
                raise PrimaryRecoveryError("RECOVERY_ACCOUNT_MUST_NOT_CLAIM_SENT")
            if self.working_stop is not None and not self.working_stop.covers(self.position):
                raise PrimaryRecoveryError("RECOVERY_WORKING_STOP_DOES_NOT_COVER")
            return
        if origin != "ORIGINAL_PRIMARY" or type(self.original_response) is not str:
            raise PrimaryRecoveryError("RECOVERY_ORIGINAL_SENT_RESPONSE_REQUIRED")
        raw = loads_strict(self.original_response.encode("utf-8"))
        if (
            type(raw) is not dict
            or type(raw.get("orderId")) not in (str, int)
            or str(raw["orderId"]) != order.order_id
            or raw.get("clientOrderId") != order.client_id
            or raw.get("symbol") != order.key.symbol
            or raw.get("side") != order.side.value
            or raw.get("reduceOnly") is not False
            or type(raw.get("origQty")) is not str
        ):
            raise PrimaryRecoveryError("RECOVERY_ORIGINAL_SENT_RESPONSE_DIFFERS")
        if Fraction(raw["origQty"]) != order.quantity:
            raise PrimaryRecoveryError("RECOVERY_ORIGINAL_SENT_QUANTITY_DIFFERS")
        if self.working_stop is not None and not self.working_stop.covers(self.position):
            raise PrimaryRecoveryError("RECOVERY_WORKING_STOP_DOES_NOT_COVER")


def _complete[T](captured: CapturedRead[T] | None) -> T:
    if (
        captured is None
        or not captured.complete
        or not captured.result.outcome.data_trustworthy
        or captured.result.snapshot is None
    ):
        raise PrimaryRecoveryError("RECOVERY_COMPLETE_ORIGINAL_VENUE_READS_REQUIRED")
    return captured.result.snapshot


def _one_way_packet(read: ReadSet, key: InstrumentKey) -> SegmentReads:
    if read.book is not RiskBook.LIVE or not read.full:
        raise PrimaryRecoveryError("RECOVERY_NATIVE_ONE_WAY_FULL_REQUIRED")
    packets = tuple(item for item in read.segments if item.scope.segment is key.segment)
    if len(packets) != 1:
        raise PrimaryRecoveryError("RECOVERY_SCOPE_UNAVAILABLE")
    packet = packets[0]
    mode = _complete(packet.position_mode)
    if (
        len(mode) != 1
        or mode[0].scope != packet.scope
        or mode[0].kind is not ConfigKind.POSITION_MODE
        or mode[0].dual_side_position is not False
    ):
        raise PrimaryRecoveryError("RECOVERY_NATIVE_ONE_WAY_FULL_REQUIRED")
    return packet


def recover_primary(
    read: ReadSet,
    key: InstrumentKey,
    client_id: str,
    original_response: str,
    previous: RecoveredPrimary | None = None,
) -> RecoveredPrimary:
    """Join one isolated primary order, all its venue executions and the exact current inventory."""
    return _recover(read, key, client_id, original_response, previous, account_origin=False)


def recover_account(
    read: ReadSet,
    key: InstrumentKey,
    order_id: str,
    previous: RecoveredPrimary | None = None,
) -> RecoveredPrimary:
    """Join a dedicated account's original position, orders and fills without inventing SENT."""
    return _recover(read, key, order_id, None, previous, account_origin=True)


def _recover(
    read: ReadSet,
    key: InstrumentKey,
    identity: str,
    original_response: str | None,
    previous: RecoveredPrimary | None,
    *,
    account_origin: bool,
) -> RecoveredPrimary:
    packet = _one_way_packet(read, key)
    if not account_origin and (
        classify_client_id(identity) is not Ownership.OWN
        or not identity.startswith(ClientIdRole.ENT.value)
    ):
        raise PrimaryRecoveryError("RECOVERY_ORIGINAL_ENTRY_REQUIRED")
    orders = tuple(
        item
        for item in _complete(packet.all_orders)
        if item.key == key
        and (item.order_id == identity if account_origin else item.client_id == identity)
    )
    positions = tuple(item for item in _complete(packet.positions) if item.key == key)
    if len(orders) != 1 or len(positions) != 1:
        raise PrimaryRecoveryError("RECOVERY_ORDER_POSITION_IDENTITY_AMBIGUOUS")
    order, position = orders[0], positions[0]
    if (
        (not account_origin and order.ownership is not Ownership.OWN)
        or order.reduce_only is not False
        or order.status
        not in {
            OrderStatus.FILLED,
            OrderStatus.PARTIALLY_FILLED,
            OrderStatus.CANCELED,
            OrderStatus.EXPIRED,
            OrderStatus.EXPIRED_IN_MATCH,
        }
        or order.scope != packet.scope
        or position.scope != packet.scope
        or position.family is not order.family
        or not position.entry_price
        or not order.average_price
        or order.executed_quantity <= 0
    ):
        raise PrimaryRecoveryError("RECOVERY_ORIGINAL_OPEN_EXPOSURE_REQUIRED")
    working = tuple(
        row for row in _complete(packet.orders) if row.key == key and row.order_id == order.order_id
    )
    if working != ((order,) if order.status is OrderStatus.PARTIALLY_FILLED else ()):
        raise PrimaryRecoveryError("RECOVERY_RESTING_REMAINDER_CHANGED")
    fills = tuple(
        sorted(
            (row for row in _complete(packet.fills) if row.key == key),
            key=lambda row: (row.event_time_ms, row.trade_id),
        )
    )
    if previous is not None:
        existing = {row.trade_id: row for row in previous.fills}
        if (
            previous.order.order_id != order.order_id
            or previous.order.scope != packet.scope
            or previous.order.key != key
            or previous.order.client_id != order.client_id
            or previous.original_response != original_response
            or (previous.origin == "RECOVERED_ACCOUNT") != account_origin
            or any(row.trade_id in existing and existing[row.trade_id] != row for row in fills)
        ):
            raise PrimaryRecoveryError("RECOVERY_PRIOR_NATIVE_EXECUTION_CHANGED")
        prior_only = (
            row
            for row in previous.fills
            if not any(row.trade_id == seen.trade_id for seen in fills)
        )
        fills = tuple(
            sorted((*fills, *prior_only), key=lambda row: (row.event_time_ms, row.trade_id))
        )
    if (
        not fills
        or len({row.trade_id for row in fills}) != len(fills)
        or any(
            row.order_id != order.order_id
            or row.client_id != order.client_id
            or row.scope != packet.scope
            or (not account_origin and row.ownership is not Ownership.OWN)
            or row.side is not order.side
            or row.commission is None
            or row.commission_asset is None
            or row.realized_pnl is None
            for row in fills
        )
    ):
        raise PrimaryRecoveryError("RECOVERY_NATIVE_EXECUTION_IDENTITY_AMBIGUOUS")
    quantity = sum((Fraction(row.quantity) for row in fills), Fraction(0))
    if quantity_unit_of(key.segment) is QuantityUnit.CONTRACT_INVERSE:
        inverse_cost = sum(
            (Fraction(row.quantity) / Fraction(row.price) for row in fills), Fraction(0)
        )
        average = quantity / inverse_cost
    else:
        cost = sum((Fraction(row.quantity) * Fraction(row.price) for row in fills), Fraction(0))
        average = cost / quantity
    if (
        quantity != order.executed_quantity
        or quantity * (1 if order.side is Side.BUY else -1) != position.signed_quantity
        or average != Fraction(order.average_price)
        or average != Fraction(position.entry_price)
    ):
        raise PrimaryRecoveryError("RECOVERY_NATIVE_FILL_INVENTORY_DIFFERS")
    return RecoveredPrimary(
        order,
        fills,
        position,
        original_response,
        origin="RECOVERED_ACCOUNT" if account_origin else "ORIGINAL_PRIMARY",
    )
