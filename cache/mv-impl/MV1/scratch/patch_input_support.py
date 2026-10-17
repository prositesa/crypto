"""MV1 scratch: update tests/unit/risk/input_support.py (exact replacements, LF kept)."""

from pathlib import Path

p = Path("tests/unit/risk/input_support.py")
s = p.read_bytes().decode("utf-8")
reps = [
    (
        '''"""Builders of the risk engine's inputs for the tests (Phase 4, task R3).

The instrument filters are the exchange's own numbers of the captured BTCUSDT and BTCUSD_PERP rows
of 2026-10-15 (``tests/unit/adapters/binance/data``; the BTCUSDT values are also those of
``tests/unit/domain/market_support.make_record``), the market prices those of the captured BTCUSDT
frames of 2026-10-10 (``market_support.book_top`` and ``mark_tick``), and the data-quality
verdicts come from the real aggregate builders of ``tests/unit/domain/quality_support.py``. No
limit is typed here: limits come from ``support.make_limits`` (the registry defaults). Every
builder takes keyword overrides.
"""

from decimal import Decimal
from typing import Any, Final
''',
        '''"""Builders of the risk engine's inputs for the tests (Phase 4, task R3; multi-venue task MV1).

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
''',
    ),
    (
        """from tests.unit.domain.market_support import PERPETUAL_DELIVERY_MS, book_top, mark_tick
from tests.unit.domain.quality_support import make_global, symbol_verdict
from tests.unit.risk.support import (
    CLIENT_ORDER_ID,
    CREATED_UTC_NS,
    STRATEGY_VERSION,
    TRADE_ID,
    make_intent,
)
from trader_domain.candles import Timeframe
from trader_domain.clock import NS_PER_S
from trader_domain.contract_family import ContractFamily, ContractVenue, UnderlyingKind
from trader_domain.exchange_models import MarginType, PositionDirection
from trader_domain.risk_inputs import (
    DEPTH_BAND_FRACTION,
    AccountState,
""",
        """from tests.conftest import PROJECT_ROOT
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
""",
    ),
    (
        """    TradeOutcome,
    VolumeSample,
    WorkingEntry,
    WorkingEntryState,
    depth_sample,
    synthetic_paper_table,
)
from trader_domain.risk_intent import RiskBook
""",
        """    TradeOutcome,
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
""",
    ),
    (
        """RESERVATION_ID: Final = "rsv-1"
""",
        '''RESERVATION_ID: Final = "rsv-1"
VAU_ID: Final = "vau_01JD0000000000000000000000"
LVA_ID: Final = "lva_01JE0000000000000000000000"
BTC_USD_M: Final = InstrumentKey(ContractVenue.USD_M, "BTCUSDT")
"""The example instrument: the Binance USD-M BTCUSDT perpetual."""
VENUE_ROWS: Final = json.loads(
    (PROJECT_ROOT / "tests" / "unit" / "risk" / "data" / "venue_risk_rows_mv1.json").read_text(
        encoding="ascii"
    )
)
"""The trimmed Bybit and OKX instrument rows of 2026-10-15 (README beside the file)."""
''',
    ),
    (
        """        "symbol": "BTCUSDT",
        "venue": ContractVenue.USD_M,
        "family": ContractFamily.CRYPTO_PERPETUAL,
        "base_asset": "BTC",
        "quote_asset": "USDT",
        "margin_asset": "USDT",
        "contract_size": None,
        "tick": Decimal("0.10"),""",
        """        "symbol": "BTCUSDT",
        "venue": ContractVenue.USD_M,
        "quantity_unit": QuantityUnit.BASE,
        "family": ContractFamily.CRYPTO_PERPETUAL,
        "base_asset": "BTC",
        "quote_asset": "USDT",
        "margin_asset": "USDT",
        "contract_size": None,
        "contract_value": None,
        "tick": Decimal("0.10"),""",
    ),
    (
        """        symbol="BTCUSD_PERP",
        venue=ContractVenue.COIN_M,
        family=ContractFamily.COIN_M_PERPETUAL,""",
        """        symbol="BTCUSD_PERP",
        venue=ContractVenue.COIN_M,
        quantity_unit=QuantityUnit.CONTRACT_INVERSE,
        family=ContractFamily.COIN_M_PERPETUAL,""",
    ),
    (
        """    fields.update(overrides)
    return InstrumentRiskSpec(**fields)


def make_pool(**overrides: Any) -> PoolBalance:""",
        '''    fields.update(overrides)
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


def make_pool(**overrides: Any) -> PoolBalance:''',
    ),
    (
        """        "symbol": "BTCUSDT",
        "venue": ContractVenue.USD_M,
        "direction": PositionDirection.LONG,
        "quantity": Decimal("0.030"),
        "entry_price": Decimal("82760.00"),
        "stop_price": Decimal("81518.60"),
        "margin_asset": "USDT",""",
        """        "symbol": "BTCUSDT",
        "venue": ContractVenue.USD_M,
        "trade_ref": TRADE_ID,
        "direction": PositionDirection.LONG,
        "quantity": Decimal("0.030"),
        "entry_price": Decimal("82760.00"),
        "stop_price": Decimal("81518.60"),
        "margin_asset": "USDT",""",
    ),
    (
        '''def make_account(**overrides: Any) -> AccountState:
    """An EPHEMERAL, reconciled, flat paper account with one USDT pool, one-way, single-asset."""
    fields: dict[str, Any] = {
        "as_of_utc_ns": NOW_UTC_NS,
        "durable": False,
        "reconciled": True,
        "pools": (make_pool(),),
        "positions": (),
        "working_entries": (),
        "multi_assets": False,
        "dual_side": False,
        "api_trading_locked": False,
    }
    fields.update(overrides)
    return AccountState(**fields)


def make_operating(**overrides: Any) -> OperatingFacts:
    """Every operating fact healthy (the live lock has not passed: nothing is live in Phase 4)."""
    fields: dict[str, Any] = {
        "as_of_utc_ns": NOW_UTC_NS,
        "ai_available": True,
        "network_down": False,
        "exchange_degraded": False,
        "exchange_inconsistent": False,
        "reconciliation": ReconciliationStatus.CLEAN,
        "unknown_position_symbols": (),
        "clock_usable": True,
        "db_ok": True,
        "audit_ok": True,
        "withdrawal_permission_detected": False,
        "malformed_ai_response": False,
        "live_lock_passed": False,
    }
    fields.update(overrides)
    return OperatingFacts(**fields)


def make_quality(symbol: str = "BTCUSDT") -> SymbolQuality:
    """The projection of a FRESH symbol verdict of the real builders, at ``NOW_UTC_NS``."""
    verdict = symbol_verdict(global_verdict=make_global())
    projected = SymbolQuality.of(verdict, as_of_utc_ns=NOW_UTC_NS)
    return projected.model_copy(update={"symbol": symbol})''',
        '''def make_modes(**overrides: Any) -> AccountModes:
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
    return projected.model_copy(update={"symbol": symbol})''',
    ),
    (
        """        band_fraction=DEPTH_BAND_FRACTION,
        contract_size=None,
    )
    assert sample is not None
    return sample""",
        """        band_fraction=DEPTH_BAND_FRACTION,
        contract_size=None,
        contract_value=None,
    )
    assert sample is not None
    return sample""",
    ),
    (
        '''def make_market(symbol: str = "BTCUSDT", **overrides: Any) -> MarketFacts:
    """The market facts of a crypto perpetual: mark, last price, FRESH quality, liquidity, 1h."""
    fields: dict[str, Any] = {
        "symbol": symbol,
        "mark": make_mark(),
        "last_price": book_top().ask,
        "last_price_as_of_utc_ns": NOW_UTC_NS,
        "quality": make_quality(symbol),''',
        '''def make_market(
    symbol: str = "BTCUSDT", venue: ContractVenue = ContractVenue.USD_M, **overrides: Any
) -> MarketFacts:
    """The market facts of a crypto perpetual: mark, last price, FRESH quality, liquidity, 1h."""
    fields: dict[str, Any] = {
        "symbol": symbol,
        "venue": venue,
        "mark": make_mark(),
        "last_price": book_top().ask,
        "last_price_as_of_utc_ns": NOW_UTC_NS,
        "quality": make_quality(symbol, venue),''',
    ),
    (
        """        "strategy_version_id": STRATEGY_VERSION,
        "symbol": "BTCUSDT",
        "direction": PositionDirection.LONG,""",
        """        "strategy_version_id": STRATEGY_VERSION,
        "symbol": "BTCUSDT",
        "venue": ContractVenue.USD_M,
        "direction": PositionDirection.LONG,""",
    ),
    (
        '''def make_fees(symbol: str = "BTCUSDT") -> FeeRates:
    """The paper fees of ``symbol`` (the FAQ example rates)."""
    return FeeRates(
        symbol=symbol, maker_rate=FEE_MAKER, taker_rate=FEE_TAKER, as_of_utc_ns=NOW_UTC_NS
    )


def input_fields(**overrides: Any) -> dict[str, Any]:
    """The inputs of an evaluation of the example BTCUSDT intent in PAPER on a flat account."""
    table = synthetic_paper_table("BTCUSDT", ContractFamily.CRYPTO_PERPETUAL)
    assert table is not None
    fields: dict[str, Any] = {
        "book": RiskBook.PAPER,
        "now_utc_ns": NOW_UTC_NS,
        "account": make_account(),
        "operating": make_operating(),
        "global_quality": make_global_quality(),''',
        '''def make_fees(symbol: str = "BTCUSDT", venue: ContractVenue = ContractVenue.USD_M) -> FeeRates:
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
        "global_quality": make_global_quality(),''',
    ),
]
for old, new in reps:
    assert s.count(old) == 1, old[:70]
    s = s.replace(old, new)
p.write_bytes(s.encode("utf-8"))
print("ok")
