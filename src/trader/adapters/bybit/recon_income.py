"""Bybit UTA ledger facts, normalized once for the existing native income port.

Sources: https://bybit-exchange.github.io/docs/v5/account/transaction-log and
https://bybit-exchange.github.io/docs/v5/enum#typeuta-translog . Field selection
and cursor-based ledger integration adapt CCXT 4.5.94's MIT Bybit.fetch_ledger /
parse_ledger_entry (commit b5c816c9e3e4aadb089584fc02080b96a52cf15a); integration
keeps the native SafeBox signer, exact Decimal fields and native income policy.

The venue documents change = cashFlow + funding - fee. USDC SETTLEMENT combines
funding and session PnL, so it is never represented as funding alone. Unknown
types/products/bonus effects keep an unclassified income row, not guessed PnL.
"""

from collections.abc import Mapping
from decimal import Context, Decimal, localcontext

from trader.adapters.base.read_parse import (
    ReadShapeError,
    decimal,
    optional_text,
    required_decimal,
    required_millis,
    required_text,
)
from trader_domain.exchange_models import DECIMAL_MAX_DIGITS
from trader_domain.venue_models import VenueIncome, VenueScope
from trader_domain.venues import InstrumentKey

_ARITHMETIC = Context(prec=2 * DECIMAL_MAX_DIGITS + 20)
SETTLEMENT_CURRENCIES = ("USDT", "USDC")


def _trade_components(
    row: Mapping[str, object], kind: str, change: Decimal
) -> tuple[tuple[str, Decimal], ...]:
    cash = required_decimal(row, "cashFlow")
    fee = required_decimal(row, "fee")
    funding = decimal(row, "funding")
    if funding is None:
        # The documented TRADE example has funding=""; SETTLEMENT must report it.
        if kind != "TRADE":
            raise ReadShapeError("funding")
        funding = Decimal(0)
    with localcontext(_ARITHMETIC):
        if change != cash + funding - fee:
            raise ReadShapeError("change")
        components = (("REALIZED_PNL", cash), ("FUNDING_FEE", funding), ("COMMISSION", -fee))
    nonzero = tuple(component for component in components if component[1] != 0)
    if nonzero:
        return nonzero
    return (("FUNDING_FEE" if kind == "SETTLEMENT" else "REALIZED_PNL", change),)


def transaction_income(
    scope: VenueScope,
    row: Mapping[str, object],
    *,
    currency: str,
    start_ms: int,
    end_ms: int,
) -> tuple[VenueIncome, ...]:
    """One ledger row, with components whose sum is its actual signed change."""
    identity = required_text(row, "id")
    kind = required_text(row, "type")
    asset = required_text(row, "currency")
    timestamp = required_millis(row, "transactionTime")
    change = required_decimal(row, "change")
    if asset != currency or asset not in SETTLEMENT_CURRENCIES:
        raise ReadShapeError("currency")
    if not start_ms <= timestamp <= end_ms:
        raise ReadShapeError("transactionTime")
    category = optional_text(row, "category")
    symbol = optional_text(row, "symbol")
    symbol_asset = (
        "USDT"
        if symbol and symbol.endswith("USDT")
        else "USDC"
        if symbol and symbol.endswith("PERP")
        else None
    )
    key = (
        InstrumentKey(scope.segment, symbol)
        if category == "linear" and symbol and symbol_asset == asset
        else None
    )

    def record(income_type: str, amount: Decimal) -> VenueIncome:
        return VenueIncome(
            scope=scope,
            key=key,
            transaction_id=identity,
            income_type=income_type,
            asset=asset,
            amount=amount,
            event_time_ms=timestamp,
        )

    bonus = decimal(row, "bonusChange")
    if category not in {None, "linear"} or (bonus is not None and bonus != 0):
        return (record(f"BYBIT_UNCLASSIFIED:{kind}", change),)
    if kind in {"TRADE", "SETTLEMENT"}:
        if category != "linear" or key is None:
            return (record(f"BYBIT_UNCLASSIFIED:{kind}", change),)
        return tuple(
            record(label, amount) for label, amount in _trade_components(row, kind, change)
        )
    if kind in {"TRANSFER_IN", "TRANSFER_OUT"}:
        cash = required_decimal(row, "cashFlow")
        if change != cash or any(
            decimal(row, name) not in {None, Decimal(0)} for name in ("fee", "funding")
        ):
            return (record(f"BYBIT_UNCLASSIFIED:{kind}", change),)
        if (kind == "TRANSFER_IN" and cash < 0) or (kind == "TRANSFER_OUT" and cash > 0):
            raise ReadShapeError("transfer_direction")
        return (record("TRANSFER", change),)
    # Unknown classifications remain visible to recovery.classify_income -> UNKNOWN.
    label = "FEE_RETURN" if kind == "FEE_REFUND" else f"BYBIT_UNCLASSIFIED:{kind}"
    return (record(label, change),)
