"""Builders and a fake read-side adapter for the exchange-core tests.

Every value here is SYNTHETIC: it is shaped like the response structures of research/binance.md
(BX-ORD-05, BX-ALG-07, BX-ACC-06 to 10, BX-FLT-01 and 02, BX-SEC-05) and was typed in by hand. No
number was captured from an exchange, and none is meant to look like a market price.
"""

from decimal import Decimal
from typing import Any

from trader.adapters.base.capabilities import AdapterCapabilities
from trader_domain.clock import (
    ClockOffsetEstimator,
    FakeTimeSource,
    ManualClock,
    OffsetEstimate,
)
from trader_domain.exchange_models import (
    AccountConfig,
    AccountSnapshot,
    AlgoOrder,
    ApiRestrictions,
    ApiTradingStatus,
    Balance,
    BookTicker,
    BookTickers,
    CoinMHoldings,
    CoinMOrder,
    CoinMPosition,
    ExchangeInfo,
    InstrumentSpec,
    Order,
    Position,
    SymbolConfig,
    TradingIndicator,
    WorkingOrders,
)
from trader_domain.outcomes import ClassifiedOutcome, ExchangeReadError, OutcomeClass

# 2026-10-09T00:00:00Z. Tests never read the host clock.
AS_OF_NS = 1_791_504_000 * 1_000_000_000
SYNTHETIC_TIME_MS = 1_791_504_000_000


def order_fields(**overrides: object) -> dict[str, Any]:
    """Valid constructor fields of an ``Order`` (SYNTHETIC)."""
    fields: dict[str, Any] = {
        "symbol": "BTCUSDT",
        "order_id": 1001,
        "client_order_id": "ent-SYNTHETIC0000000000000001",
        "side": "BUY",
        "order_type": "LIMIT",
        "status": "NEW",
        "exchange_status": "NEW",
        "time_in_force": "GTC",
        "position_side": "BOTH",
        "price": "100.50",
        "average_price": "0",
        "original_quantity": "0.010",
        "executed_quantity": "0.004",
        "stop_price": "0",
        "working_type": "CONTRACT_PRICE",
        "reduce_only": False,
        "close_position": False,
        "price_protect": False,
        "good_till_date_ms": 0,
        "created_time_ms": SYNTHETIC_TIME_MS,
        "update_time_ms": SYNTHETIC_TIME_MS + 1,
    }
    fields.update(overrides)
    return fields


def algo_fields(**overrides: object) -> dict[str, Any]:
    """Valid constructor fields of an ``AlgoOrder`` (SYNTHETIC)."""
    fields: dict[str, Any] = {
        "symbol": "BTCUSDT",
        "algo_id": 2001,
        "client_algo_id": "stp-SYNTHETIC0000000000000001",
        "algo_type": "CONDITIONAL",
        "order_type": "STOP_MARKET",
        "status": "NEW",
        "exchange_status": "NEW",
        "side": "SELL",
        "position_side": "BOTH",
        "time_in_force": "GTC",
        "quantity": "0",
        "price": "0",
        "trigger_price": "95.25",
        "working_type": "MARK_PRICE",
        "reduce_only": False,
        "close_position": True,
        "price_protect": False,
        "actual_order_id": None,
        "actual_price": "0",
        "actual_quantity": "0",
        "created_time_ms": SYNTHETIC_TIME_MS,
        "update_time_ms": SYNTHETIC_TIME_MS + 2,
        "trigger_time_ms": None,
    }
    fields.update(overrides)
    return fields


def position_fields(**overrides: object) -> dict[str, Any]:
    """Valid constructor fields of a ``Position`` (SYNTHETIC; a short of 0.5)."""
    fields: dict[str, Any] = {
        "symbol": "ETHUSDT",
        "position_side": "BOTH",
        "position_amount": "-0.500",
        "entry_price": "50.10",
        "mark_price": "50.00",
        "unrealized_pnl": "0.05",
        "liquidation_price": "70.00",
        "notional": "-25.00",
        "margin_asset": "USDT",
        "break_even_price": "50.02",
        "isolated_margin": "2.50",
        "isolated_wallet": "2.45",
        "initial_margin": "2.50",
        "maint_margin": "0.10",
        "position_initial_margin": "2.50",
        "open_order_initial_margin": "0",
        "adl": 2,
        "update_time_ms": SYNTHETIC_TIME_MS,
    }
    fields.update(overrides)
    return fields


def balance_fields(**overrides: object) -> dict[str, Any]:
    """Valid constructor fields of a ``Balance`` (SYNTHETIC)."""
    fields: dict[str, Any] = {
        "asset": "USDT",
        "wallet_balance": "1000.00",
        "available_balance": "900.00",
        "cross_wallet_balance": "1000.00",
        "cross_unrealized_pnl": "-1.25",
        "max_withdraw_amount": "900.00",
        "margin_available": True,
        "update_time_ms": SYNTHETIC_TIME_MS,
    }
    fields.update(overrides)
    return fields


def account_fields(**overrides: object) -> dict[str, Any]:
    """Valid constructor fields of an ``AccountSnapshot`` (SYNTHETIC)."""
    fields: dict[str, Any] = {
        "total_wallet_balance": "1000.00",
        "total_margin_balance": "998.75",
        "available_balance": "900.00",
        "total_unrealized_pnl": "-1.25",
        "balances": (balance_fields(),),
        "update_time_ms": SYNTHETIC_TIME_MS,
        "as_of_utc_ns": AS_OF_NS,
    }
    fields.update(overrides)
    return fields


def account_config_fields(**overrides: object) -> dict[str, Any]:
    """Valid constructor fields of an ``AccountConfig`` (SYNTHETIC)."""
    fields: dict[str, Any] = {
        "fee_tier": 0,
        "can_trade": True,
        "can_deposit": True,
        "can_withdraw": True,
        "dual_side_position": False,
        "multi_assets_margin": False,
        "trade_group_id": -1,
        "update_time_ms": 0,
    }
    fields.update(overrides)
    return fields


def symbol_config_fields(**overrides: object) -> dict[str, Any]:
    """Valid constructor fields of a ``SymbolConfig`` (SYNTHETIC)."""
    fields: dict[str, Any] = {
        "symbol": "BTCUSDT",
        "margin_type": "ISOLATED",
        "leverage": 3,
        "is_auto_add_margin": False,
        "max_notional_value": "1000000",
    }
    fields.update(overrides)
    return fields


def restrictions_fields(**overrides: object) -> dict[str, Any]:
    """Valid constructor fields of an ``ApiRestrictions`` of a clean read-only key (SYNTHETIC)."""
    fields: dict[str, Any] = {
        "ip_restrict": True,
        "create_time_ms": SYNTHETIC_TIME_MS,
        "enable_reading": True,
        "enable_withdrawals": False,
        "enable_internal_transfer": False,
        "permits_universal_transfer": False,
        "enable_futures": True,
        "enable_margin": False,
        "enable_spot_and_margin_trading": False,
        "enable_vanilla_options": False,
        "enable_fix_api_trade": False,
        "enable_portfolio_margin_trading": False,
    }
    fields.update(overrides)
    return fields


def instrument_fields(**overrides: object) -> dict[str, Any]:
    """Valid constructor fields of an ``InstrumentSpec`` (SYNTHETIC; round numbers on purpose)."""
    fields: dict[str, Any] = {
        "symbol": "BTCUSDT",
        "pair": "BTCUSDT",
        "contract_type": "PERPETUAL",
        "status": "TRADING",
        "base_asset": "BTC",
        "quote_asset": "USDT",
        "margin_asset": "USDT",
        "onboard_date_ms": SYNTHETIC_TIME_MS,
        "price_precision": 2,
        "quantity_precision": 3,
        "tick_size": "0.10",
        "min_price": "1",
        "max_price": "1000000",
        "step_size": "0.001",
        "min_quantity": "0.001",
        "max_quantity": "1000",
        "market_step_size": "0.001",
        "market_min_quantity": "0.001",
        "market_max_quantity": "100",
        "min_notional": "5",
        "max_num_orders": 200,
        "percent_price_multiplier_up": "1.05",
        "percent_price_multiplier_down": "0.95",
        "market_take_bound": "0.05",
        "trigger_protect": "0.15",
        "liquidation_fee": "0.0125",
        "order_types": ("LIMIT", "MARKET"),
        "time_in_force_values": ("GTC", "IOC"),
    }
    fields.update(overrides)
    return fields


def make_order(**overrides: object) -> Order:
    """A valid synthetic ``Order``."""
    return Order(**order_fields(**overrides))


def make_algo(**overrides: object) -> AlgoOrder:
    """A valid synthetic ``AlgoOrder``."""
    return AlgoOrder(**algo_fields(**overrides))


def make_position(**overrides: object) -> Position:
    """A valid synthetic ``Position``."""
    return Position(**position_fields(**overrides))


def make_balance(**overrides: object) -> Balance:
    """A valid synthetic ``Balance``."""
    return Balance(**balance_fields(**overrides))


def indicator_fields(**overrides: object) -> dict[str, Any]:
    """Valid constructor fields of a ``TradingIndicator``: not locked, no recovery (SYNTHETIC)."""
    fields: dict[str, Any] = {
        "scope": "BTCUSDT",
        "indicator": "UFR",
        "is_locked": False,
        "planned_recover_time_ms": None,
        "value": "0.05",
        "trigger_value": "0.995",
    }
    fields.update(overrides)
    return fields


def make_indicator(**overrides: object) -> TradingIndicator:
    """A valid synthetic ``TradingIndicator``."""
    return TradingIndicator(**indicator_fields(**overrides))


def make_trading_status(
    *indicators: TradingIndicator, as_of_utc_ns: int = AS_OF_NS
) -> ApiTradingStatus:
    """A synthetic ``apiTradingStatus`` read at ``as_of_utc_ns`` (by default ``AS_OF_NS``)."""
    return ApiTradingStatus(
        indicators=indicators, update_time_ms=SYNTHETIC_TIME_MS, as_of_utc_ns=as_of_utc_ns
    )


def make_instrument(**overrides: object) -> InstrumentSpec:
    """A valid synthetic ``InstrumentSpec``."""
    return InstrumentSpec(**instrument_fields(**overrides))


def book_ticker_fields(**overrides: object) -> dict[str, Any]:
    """Valid constructor fields of a ``BookTicker`` (SYNTHETIC; round numbers on purpose)."""
    fields: dict[str, Any] = {
        "symbol": "BTCUSDT",
        "bid_price": "100.10",
        "bid_quantity": "4.310",
        "ask_price": "100.20",
        "ask_quantity": "9.000",
        "time_ms": SYNTHETIC_TIME_MS,
    }
    fields.update(overrides)
    return fields


def make_book_ticker(**overrides: object) -> BookTicker:
    """A valid synthetic ``BookTicker``."""
    return BookTicker(**book_ticker_fields(**overrides))


def make_book(*symbols: str, time_ms: int = SYNTHETIC_TIME_MS) -> BookTickers:
    """A synthetic live book with one row per symbol, all with the same row time."""
    return BookTickers(
        rows=tuple(make_book_ticker(symbol=symbol, time_ms=time_ms) for symbol in symbols),
        as_of_utc_ns=AS_OF_NS,
    )


def make_coin_m_position(
    symbol: str = "BTCUSD_PERP", amount: str = "0", side: str = "BOTH"
) -> CoinMPosition:
    """A synthetic row of the COIN-M ``positionRisk``: flat unless ``amount`` says otherwise."""
    fields = {"symbol": symbol, "position_side": side, "position_amount": amount}
    return CoinMPosition.model_validate(fields)


def make_coin_m_order(symbol: str = "BTCUSD_PERP", order_id: int = 3001) -> CoinMOrder:
    """A synthetic working order of the COIN-M ``openOrders`` (a one-way account: side BOTH)."""
    fields = {"symbol": symbol, "order_id": order_id, "position_side": "BOTH"}
    return CoinMOrder.model_validate(fields)


def make_coin_m_holdings(
    *, positions: tuple[CoinMPosition, ...] | None = None, orders: tuple[CoinMOrder, ...] = ()
) -> CoinMHoldings:
    """A synthetic COIN-M side. By default it is flat: one flat row and no working order."""
    return CoinMHoldings(
        positions=(make_coin_m_position(),) if positions is None else positions,
        working_orders=orders,
        as_of_utc_ns=AS_OF_NS,
    )


class FakeReadAdapter:
    """A synthetic ``ExchangeAdapter``: canned data, failure injection, a scripted exchange clock.

    It talks to nothing. ``fail`` maps a method name to the outcome class it should raise as an
    ``ExchangeReadError`` (once per entry, then the entry is consumed).
    """

    def __init__(self, clock: ManualClock, time_source: FakeTimeSource) -> None:
        """Create the adapter around a manual clock and a scripted exchange clock."""
        self._clock = clock
        self._time_source = time_source
        self._estimator = ClockOffsetEstimator(clock)
        self.fail: dict[str, OutcomeClass] = {}
        self.calls: list[str] = []
        self.connected = False
        self.working = WorkingOrders(
            normal=(make_order(),),
            algo=(make_algo(),),
            as_of_utc_ns=AS_OF_NS,
        )

    def _enter(self, name: str) -> None:
        self.calls.append(name)
        outcome_class = self.fail.pop(name, None)
        if outcome_class is not None:
            raise ExchangeReadError(name, ClassifiedOutcome(outcome_class, "test:injected"))

    @property
    def capabilities(self) -> AdapterCapabilities:
        """Capabilities of the synthetic venue."""
        return AdapterCapabilities(
            venue="SYNTHETIC",
            algo_orders=True,
            separate_conditional_store=True,
            permission_read=True,
            client_id_rule=r"^[\.A-Z\:/a-z0-9_-]{1,36}$",
        )

    async def connect(self) -> None:
        """Mark connected."""
        self._enter("connect")
        self.connected = True

    async def close(self) -> None:
        """Mark closed."""
        self._enter("close")
        self.connected = False

    async def server_time_ms(self) -> int:
        """The scripted exchange clock, as the estimator's probe."""
        self._enter("server_time_ms")
        return self._time_source.server_time_ms()

    async def server_time_offset(self) -> OffsetEstimate:
        """Run a round of probes and return the estimate."""
        self._enter("server_time_offset")
        report = await self._estimator.measure_round_async(self)
        return report.estimate

    async def exchange_info(self) -> ExchangeInfo:
        """One synthetic instrument."""
        self._enter("exchange_info")
        return ExchangeInfo(
            server_time_ms=SYNTHETIC_TIME_MS,
            symbols=(make_instrument(),),
            as_of_utc_ns=AS_OF_NS,
        )

    async def book_tickers(self) -> BookTickers:
        """One live row for the one synthetic instrument."""
        self._enter("book_tickers")
        return make_book("BTCUSDT")

    async def account_snapshot(self) -> AccountSnapshot:
        """A synthetic account."""
        self._enter("account_snapshot")
        return AccountSnapshot(**account_fields())

    async def balances(self) -> tuple[Balance, ...]:
        """One synthetic balance."""
        self._enter("balances")
        return (make_balance(),)

    async def positions(self) -> tuple[Position, ...]:
        """One synthetic short."""
        self._enter("positions")
        return (make_position(),)

    async def open_orders(self, symbol: str | None = None) -> WorkingOrders:
        """Both stores, optionally narrowed to one symbol."""
        self._enter("open_orders")
        if symbol is None:
            return self.working
        return WorkingOrders(
            normal=tuple(order for order in self.working.normal if order.symbol == symbol),
            algo=tuple(algo for algo in self.working.algo if algo.symbol == symbol),
            symbol_scope=symbol,
            as_of_utc_ns=self.working.as_of_utc_ns,
        )

    async def account_config(self) -> AccountConfig:
        """A one-way, single-asset account."""
        self._enter("account_config")
        return AccountConfig(**account_config_fields())

    async def symbol_config(self, symbol: str | None = None) -> tuple[SymbolConfig, ...]:
        """One isolated symbol."""
        self._enter("symbol_config")
        configs = (SymbolConfig(**symbol_config_fields()),)
        return configs if symbol is None else tuple(c for c in configs if c.symbol == symbol)

    async def api_permissions(self) -> ApiRestrictions:
        """A clean read-only key."""
        self._enter("api_permissions")
        return ApiRestrictions(**restrictions_fields())

    async def api_trading_status(self, symbol: str | None = None) -> ApiTradingStatus:
        """An account with one indicator that is not locked."""
        self._enter("api_trading_status")
        return make_trading_status(make_indicator(scope=symbol or "BTCUSDT"))


def decimal(text: str) -> Decimal:
    """A Decimal from text (keeps the tests free of float literals)."""
    return Decimal(text)
