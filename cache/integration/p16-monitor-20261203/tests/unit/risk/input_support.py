"""Builders of the risk engine's inputs for the tests (Phase 4, task R3; multi-venue task MV1).

The instrument filters are the exchange's own numbers of the captured BTCUSDT and BTCUSD_PERP rows
of 2026-10-15 (``tests/unit/adapters/binance/data``; the BTCUSDT values are also those of
``tests/unit/domain/market_support.make_record``) and of the captured Bybit BTCUSDT and OKX
BTC-USDT-SWAP rows of the same day (``tests/unit/risk/data``, its README names the source), the
market prices those of the captured BTCUSDT frames of 2026-10-10 (``market_support.book_top`` and
``mark_tick``), and the data-quality verdicts come from the real aggregate builders of
``tests/unit/domain/quality_support.py``. No limit is typed here: limits come from
``support.make_limits`` (the registry defaults). Every builder takes keyword overrides. The
example account is the Binance one (its pools, positions and entries are USD-M).
"""

import json
from decimal import Decimal
from typing import Any, Final

from tests.conftest import PROJECT_ROOT
from tests.unit.domain.market_support import PERPETUAL_DELIVERY_MS, book_top, mark_tick
from tests.unit.domain.quality_support import make_global, symbol_verdict
from tests.unit.risk.support import (
    CLIENT_ORDER_ID,
    CREATED_UTC_NS,
    HASH_A,
    HASH_B,
    HASH_C,
    STRATEGY_VERSION,
    TRADE_ID,
    make_intent,
)
from trader_domain.candles import Timeframe
from trader_domain.clock import NS_PER_S
from trader_domain.contract_family import (
    ContractFamily,
    ContractVenue,
    QuantityUnit,
    UnderlyingKind,
)
from trader_domain.exchange_models import MarginType, PositionDirection
from trader_domain.risk_inputs import (
    DEPTH_BAND_FRACTION,
    AccountModes,
    AccountState,
    DepthSample,
    FeeRates,
    GlobalQuality,
    HeldPosition,
    InstrumentRiskSpec,
    LiquidityFacts,
    LiquiditySource,
    MarketFacts,
    MarkSample,
    OperatingFacts,
    PoolBalance,
    ReconciliationStatus,
    ReservationView,
    RiskInputs,
    SeriesCompleteness,
    SymbolQuality,
    TopSample,
    TradeOutcome,
    VenueAuthorization,
    VenueOperatingFacts,
    VolumeSample,
    WorkingEntry,
    WorkingEntryState,
    depth_sample,
    synthetic_paper_table,
)
from trader_domain.risk_intent import RiskBook
from trader_domain.venues import CredentialKind, InstrumentKey, VenueId

NOW_UTC_NS: Final = CREATED_UTC_NS + NS_PER_S
"""The evaluation moment of the examples: one second after the example intent was created."""
SPEC_AS_OF_UTC_NS: Final = CREATED_UTC_NS - 60 * NS_PER_S
H1_OPEN_MS: Final = 1_791_615_600_000
"""2026-10-10 07:00 UTC: the open of the last closed 1h bar before ``NOW_UTC_NS``."""
FEE_MAKER: Final = Decimal("0.0002")
FEE_TAKER: Final = Decimal("0.0005")
"""The fee example rates of the FAQ (plan section 5: ``paper.fee.*``); inputs, not limits."""
RESERVATION_ID: Final = "rsv-1"
VAU_ID: Final = "vau_01JD0000000000000000000000"
LVA_ID: Final = "lva_01JE0000000000000000000000"
BTC_USD_M: Final = InstrumentKey(ContractVenue.USD_M, "BTCUSDT")
"""The example instrument: the Binance USD-M BTCUSDT perpetual."""
VENUE_ROWS: Final = json.loads(
    (PROJECT_ROOT / "tests" / "unit" / "risk" / "data" / "venue_risk_rows_mv1.json").read_text(
        encoding="utf-8"
    )
)
"""The trimmed Bybit and OKX instrument rows of 2026-10-15 (README beside the file)."""


def spec_fields(**overrides: Any) -> dict[str, Any]:
    """The fields of the BTCUSDT spec of the captured row of 2026-10-15."""
    fields: dict[str, Any] = {
        "symbol": "BTCUSDT",
        "venue": ContractVenue.USD_M,
        "quantity_unit": QuantityUnit.BASE,
        "family": ContractFamily.CRYPTO_PERPETUAL,
        "base_asset": "BTC",
        "quote_asset": "USDT",
        "margin_asset": "USDT",
        "contract_size": None,
        "contract_value": None,
        "tick": Decimal("0.10"),
        "step": Decimal("0.001"),
        "min_qty": Decimal("0.001"),
        "max_qty": Decimal(1000),
        "market_step": Decimal("0.001"),
        "market_min_qty": Decimal("0.001"),
        "market_max_qty": Decimal(120),
        "min_notional": Decimal(50),
        "percent_price_up": Decimal("1.0500"),
        "percent_price_down": Decimal("0.9500"),
        "market_take_bound": Decimal("0.05"),
        "trigger_protect": Decimal("0.0500"),
        "liquidation_fee": Decimal("0.012500"),
        "underlying_type": UnderlyingKind.COIN,
        "underlying_sub_types": ("PoW", "Crypto"),
        "delivery_ms": PERPETUAL_DELIVERY_MS,
        "onboard_ms": 1_567_965_300_000,
        "position_control_side": "NONE",
        "status_raw": "TRADING",
        "as_of_utc_ns": SPEC_AS_OF_UTC_NS,
    }
    fields.update(overrides)
    return fields


def make_spec(**overrides: Any) -> InstrumentRiskSpec:
    """``spec_fields`` validated."""
    return InstrumentRiskSpec(**spec_fields(**overrides))


def make_coin_m_spec(**overrides: Any) -> InstrumentRiskSpec:
    """The BTCUSD_PERP spec of the captured row of 2026-10-15 (contract size 100, margin BTC)."""
    fields = spec_fields(
        symbol="BTCUSD_PERP",
        venue=ContractVenue.COIN_M,
        quantity_unit=QuantityUnit.CONTRACT_INVERSE,
        family=ContractFamily.COIN_M_PERPETUAL,
        quote_asset="USD",
        margin_asset="BTC",
        contract_size=Decimal(100),
        tick=Decimal("0.1"),
        step=Decimal(1),
        min_qty=Decimal(1),
        max_qty=Decimal(1_000_000),
        market_step=Decimal(1),
        market_min_qty=Decimal(1),
        market_max_qty=Decimal(60_000),
        min_notional=None,
        liquidation_fee=Decimal("0.015000"),
        underlying_sub_types=("PoW",),
        onboard_ms=1_597_042_800_000,
        position_control_side=None,
    )
    fields.update(overrides)
    return InstrumentRiskSpec(**fields)


def make_bybit_spec(**overrides: Any) -> InstrumentRiskSpec:
    """The Bybit linear BTCUSDT spec of the captured row of 2026-10-15 (quantity in BTC, a minimum
    notional of 5 USDT); the fields the row does not have are left unknown (None)."""
    row = VENUE_ROWS["bybit_linear"][0]
    lots = row["lotSizeFilter"]
    fields = spec_fields(
        symbol=row["symbol"],
        venue=ContractVenue.BYBIT_LINEAR,
        base_asset=row["baseCoin"],
        quote_asset=row["quoteCoin"],
        margin_asset=row["settleCoin"],
        tick=Decimal(row["priceFilter"]["tickSize"]),
        step=Decimal(lots["qtyStep"]),
        min_qty=Decimal(lots["minOrderQty"]),
        max_qty=Decimal(lots["maxOrderQty"]),
        market_step=Decimal(lots["qtyStep"]),
        market_min_qty=Decimal(lots["minOrderQty"]),
        market_max_qty=Decimal(lots["maxMktOrderQty"]),
        min_notional=Decimal(lots["minNotionalValue"]),
        percent_price_up=None,
        percent_price_down=None,
        market_take_bound=None,
        trigger_protect=None,
        liquidation_fee=None,
        underlying_sub_types=None,
        delivery_ms=None,
        onboard_ms=int(row["launchTime"]),
        position_control_side=None,
        status_raw=row["status"],
    )
    fields.update(overrides)
    return InstrumentRiskSpec(**fields)


def make_okx_spec(**overrides: Any) -> InstrumentRiskSpec:
    """The OKX BTC-USDT-SWAP spec of the captured row of 2026-10-15: quantity in contracts of
    ``ctVal x ctMult`` = 0.01 BTC, no minimum notional (the minimum is ``minSz`` contracts)."""
    row = VENUE_ROWS["okx_swap"][0]
    fields = spec_fields(
        symbol=row["instId"],
        venue=ContractVenue.OKX_SWAP,
        quantity_unit=QuantityUnit.CONTRACT_LINEAR,
        base_asset=row["ctValCcy"],
        quote_asset=row["settleCcy"],
        margin_asset=row["settleCcy"],
        contract_value=Decimal(row["ctVal"]) * Decimal(row["ctMult"]),
        tick=Decimal(row["tickSz"]),
        step=Decimal(row["lotSz"]),
        min_qty=Decimal(row["minSz"]),
        max_qty=Decimal(row["maxLmtSz"]),
        market_step=Decimal(row["lotSz"]),
        market_min_qty=Decimal(row["minSz"]),
        market_max_qty=Decimal(row["maxMktSz"]),
        min_notional=None,
        percent_price_up=None,
        percent_price_down=None,
        market_take_bound=None,
        trigger_protect=None,
        liquidation_fee=None,
        underlying_sub_types=None,
        delivery_ms=None,
        onboard_ms=int(row["listTime"]),
        position_control_side=None,
        status_raw=row["state"],
    )
    fields.update(overrides)
    return InstrumentRiskSpec(**fields)


def make_pool(**overrides: Any) -> PoolBalance:
    """The USDT pool of a paper account of 10,000 USD (``paper.starting_equity_usd``)."""
    fields: dict[str, Any] = {
        "venue": ContractVenue.USD_M,
        "asset": "USDT",
        "wallet_balance": Decimal(10_000),
        "margin_balance": Decimal(10_000),
        "available_balance": Decimal(10_000),
    }
    fields.update(overrides)
    return PoolBalance(**fields)


def make_position(**overrides: Any) -> HeldPosition:
    """An ISOLATED BTCUSDT long of 0.030 at 82,760.00 with its stop at 81,518.60 (plan G15)."""
    fields: dict[str, Any] = {
        "symbol": "BTCUSDT",
        "venue": ContractVenue.USD_M,
        "direction": PositionDirection.LONG,
        "quantity": Decimal("0.030"),
        "entry_price": Decimal("82760.00"),
        "liquidation_price": Decimal("41793.8"),
        "margin_type": MarginType.ISOLATED,
        "leverage": 2,
        "isolated_wallet": Decimal("1241.4"),
        "margin_asset": "USDT",
        "stop_price": Decimal("81518.60"),
        "trade_ref": TRADE_ID,
    }
    fields.update(overrides)
    return HeldPosition(**fields)


def make_working_entry(**overrides: Any) -> WorkingEntry:
    """A resting LIMIT long entry on ETHUSDT."""
    fields: dict[str, Any] = {
        "symbol": "ETHUSDT",
        "venue": ContractVenue.USD_M,
        "direction": PositionDirection.LONG,
        "quantity": Decimal("0.100"),
        "price": Decimal("2500.00"),
        "stop_price": Decimal("2450.00"),
        "client_order_id": CLIENT_ORDER_ID,
        "trade_ref": None,
        "state": WorkingEntryState.WORKING,
    }
    fields.update(overrides)
    return WorkingEntry(**fields)


def make_reservation(**overrides: Any) -> ReservationView:
    """A reservation of the example intent in PAPER, not dispatched yet."""
    fields: dict[str, Any] = {
        "reservation_id": RESERVATION_ID,
        "intent_id": make_intent().intent_id,
        "book": RiskBook.PAPER,
        "symbol": "BTCUSDT",
        "venue": ContractVenue.USD_M,
        "trade_ref": TRADE_ID,
        "direction": PositionDirection.LONG,
        "quantity": Decimal("0.030"),
        "entry_price": Decimal("82760.00"),
        "stop_price": Decimal("81518.60"),
        "margin_asset": "USDT",
        "margin": Decimal("1241.4"),
        "valid_until_utc_ns": NOW_UTC_NS + 5 * NS_PER_S,
        "dispatched": False,
    }
    fields.update(overrides)
    return ReservationView(**fields)


def make_modes(**overrides: Any) -> AccountModes:
    """One-way, single-asset margin, not locked: the modes the engine trades under."""
    fields: dict[str, Any] = {"one_way": True, "single_asset_ok": True, "trading_locked": False}
    fields.update(overrides)
    return AccountModes(**fields)


def make_account(**overrides: Any) -> AccountState:
    """An EPHEMERAL, reconciled, flat paper account of the Binance venue with one USDT pool,
    one-way, single-asset."""
    fields: dict[str, Any] = {
        "as_of_utc_ns": NOW_UTC_NS,
        "venue_id": VenueId.BINANCE,
        "durable": False,
        "reconciled": True,
        "pools": (make_pool(),),
        "positions": (),
        "working_entries": (),
        "modes": make_modes(),
    }
    fields.update(overrides)
    return AccountState(**fields)


def make_operating(**overrides: Any) -> OperatingFacts:
    """Every global operating fact healthy."""
    fields: dict[str, Any] = {
        "as_of_utc_ns": NOW_UTC_NS,
        "ai_available": True,
        "db_ok": True,
        "audit_ok": True,
        "malformed_ai_response": False,
    }
    fields.update(overrides)
    return OperatingFacts(**fields)


def make_venue_operating(**overrides: Any) -> VenueOperatingFacts:
    """Every operating fact of the Binance venue healthy (its live lock has not passed: nothing
    is live in Phase 4)."""
    fields: dict[str, Any] = {
        "as_of_utc_ns": NOW_UTC_NS,
        "venue_id": VenueId.BINANCE,
        "network_down": False,
        "exchange_degraded": False,
        "exchange_inconsistent": False,
        "reconciliation": ReconciliationStatus.CLEAN,
        "unknown_position_symbols": (),
        "clock_usable": True,
        "withdrawal_permission_detected": False,
        "live_lock_passed": False,
    }
    fields.update(overrides)
    return VenueOperatingFacts(**fields)


def make_vau(**overrides: Any) -> VenueAuthorization:
    """A venue authorization of the Binance venue on the example limit-set hash ``HASH_A``."""
    fields: dict[str, Any] = {
        "vau_id": VAU_ID,
        "venue_id": VenueId.BINANCE,
        "lva_id": LVA_ID,
        "account_fingerprint": HASH_B,
        "key_fingerprint": HASH_C,
        "signing_algorithm": CredentialKind.KEYPAIR_ED25519,
        "permissions_hash": HASH_B,
        "limit_set_hash": HASH_A,
        "recon_clean_utc_ns": NOW_UTC_NS - NS_PER_S,
        "drill_evidence_hash": HASH_C,
        "issued_utc_ns": NOW_UTC_NS,
    }
    fields.update(overrides)
    return VenueAuthorization(**fields)


def make_quality(
    symbol: str = "BTCUSDT", venue: ContractVenue = ContractVenue.USD_M
) -> SymbolQuality:
    """The projection of a FRESH symbol verdict of the real builders, at ``NOW_UTC_NS``."""
    verdict = symbol_verdict(global_verdict=make_global())
    projected = SymbolQuality.of(verdict, venue=venue, as_of_utc_ns=NOW_UTC_NS)
    return projected.model_copy(update={"symbol": symbol})


def make_global_quality() -> GlobalQuality:
    """The projection of a FRESH global verdict of the real builders, at ``NOW_UTC_NS``."""
    return GlobalQuality.of(make_global(), as_of_utc_ns=NOW_UTC_NS)


def make_top(**overrides: Any) -> TopSample:
    """The captured BTCUSDT touch of 2026-10-10 08:08:01 (82,784.30 / 82,784.40)."""
    top = book_top()
    fields: dict[str, Any] = {
        "best_bid": top.bid,
        "best_ask": top.ask,
        "as_of_utc_ns": NOW_UTC_NS,
    }
    fields.update(overrides)
    return TopSample(**fields)


def make_depth(symbol: str = "BTCUSDT") -> DepthSample:
    """A depth sample of two levels a side around the captured touch, whole on both sides."""
    top = book_top()
    sample = depth_sample(
        symbol,
        NOW_UTC_NS,
        [(top.bid, top.bid_qty), (top.bid - Decimal(1000), Decimal(3))],
        [(top.ask, top.ask_qty), (top.ask + Decimal(1000), Decimal(3))],
        bids_whole=True,
        asks_whole=True,
        band_fraction=DEPTH_BAND_FRACTION,
        contract_size=None,
        contract_value=None,
    )
    assert sample is not None
    return sample


def make_liquidity(symbol: str = "BTCUSDT", **overrides: Any) -> LiquidityFacts:
    """Measured liquidity of a deep symbol: volume, touch and depth, no price impact."""
    fields: dict[str, Any] = {
        "symbol": symbol,
        "source": LiquiditySource.MARKET_VIEW,
        "volume": VolumeSample(quote_volume_24h=Decimal(9_000_000_000), as_of_utc_ns=NOW_UTC_NS),
        "top": make_top(),
        "depth": make_depth(symbol),
        "impact": None,
    }
    fields.update(overrides)
    return LiquidityFacts(**fields)


def make_series(symbol: str = "BTCUSDT", **overrides: Any) -> SeriesCompleteness:
    """A complete 1h series of 720 closed bars ending with the last closed bar."""
    fields: dict[str, Any] = {
        "symbol": symbol,
        "timeframe": Timeframe.H1,
        "bar_count": 720,
        "first_open_ms": H1_OPEN_MS - 719 * 3_600_000,
        "last_open_ms": H1_OPEN_MS,
        "gap_count": 0,
        "incomplete": False,
        "as_of_utc_ns": NOW_UTC_NS,
    }
    fields.update(overrides)
    return SeriesCompleteness(**fields)


def make_mark(**overrides: Any) -> MarkSample:
    """The captured BTCUSDT mark price frame of 2026-10-10 08:05:57."""
    tick = mark_tick()
    fields: dict[str, Any] = {
        "mark_price": tick.mark,
        "index_price": tick.index,
        "funding_rate": tick.funding_rate,
        "next_funding_ms": tick.next_funding_ms,
        "as_of_utc_ns": NOW_UTC_NS,
    }
    fields.update(overrides)
    return MarkSample(**fields)


def make_market(
    symbol: str = "BTCUSDT", venue: ContractVenue = ContractVenue.USD_M, **overrides: Any
) -> MarketFacts:
    """The market facts of a crypto perpetual: mark, last price, FRESH quality, liquidity, 1h."""
    fields: dict[str, Any] = {
        "symbol": symbol,
        "venue": venue,
        "mark": make_mark(),
        "last_price": book_top().ask,
        "last_price_as_of_utc_ns": NOW_UTC_NS,
        "quality": make_quality(symbol, venue),
        "liquidity": make_liquidity(symbol),
        "series": make_series(symbol),
        "sessions": None,
        "sessions_as_of_utc_ns": None,
        "integrity": None,
    }
    fields.update(overrides)
    return MarketFacts(**fields)


def make_outcome(**overrides: Any) -> TradeOutcome:
    """A closed BTCUSDT long of the example strategy in PAPER that lost one R."""
    fields: dict[str, Any] = {
        "trade_ref": TRADE_ID,
        "book": RiskBook.PAPER,
        "strategy_version_id": STRATEGY_VERSION,
        "symbol": "BTCUSDT",
        "venue": ContractVenue.USD_M,
        "direction": PositionDirection.LONG,
        "quantity": Decimal("0.030"),
        "risk_fraction": Decimal("0.0038"),
        "r_net": Decimal(-1),
        "pnl_net": Decimal("-38.0"),
        "opened_utc_ns": CREATED_UTC_NS - 7200 * NS_PER_S,
        "closed_utc_ns": CREATED_UTC_NS - 3600 * NS_PER_S,
    }
    fields.update(overrides)
    return TradeOutcome(**fields)


def make_fees(symbol: str = "BTCUSDT", venue: ContractVenue = ContractVenue.USD_M) -> FeeRates:
    """The paper fees of ``symbol`` on ``venue`` (the FAQ example rates)."""
    return FeeRates(
        symbol=symbol,
        venue=venue,
        maker_rate=FEE_MAKER,
        taker_rate=FEE_TAKER,
        as_of_utc_ns=NOW_UTC_NS,
    )


def input_fields(**overrides: Any) -> dict[str, Any]:
    """The inputs of an evaluation of the example BTCUSDT intent in PAPER on a flat account of
    the Binance venue (no venue authorization: nothing is live)."""
    table = synthetic_paper_table(BTC_USD_M, ContractFamily.CRYPTO_PERPETUAL)
    assert table is not None
    fields: dict[str, Any] = {
        "book": RiskBook.PAPER,
        "now_utc_ns": NOW_UTC_NS,
        "accounts": (make_account(),),
        "operating": make_operating(),
        "venue_operating": (make_venue_operating(),),
        "venue_authorizations": (),
        "venue_activations": (),
        "coin_mappings": (),
        "global_quality": make_global_quality(),
        "instruments": (make_spec(),),
        "brackets": (table,),
        "fees": (make_fees(),),
        "markets": (make_market(),),
        "reservations": (),
        "outcomes": (),
        "live_authorization": None,
    }
    fields.update(overrides)
    return fields


def make_inputs(**overrides: Any) -> RiskInputs:
    """``input_fields`` validated."""
    return RiskInputs(**input_fields(**overrides))
