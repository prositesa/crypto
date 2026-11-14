"""The venue vocabulary (trader_domain.venues; multi-venue plan .cache/mv-design/PLAN.md, MV0).

The expected tables are written out here from the plan (section 4.1 "Identity" and 4.6), never
read from the module under test: a mutation such as ``venue_of(OKX_SWAP) = BINANCE`` (M0-2) must
disagree with them. The Kraken rows come from the Kraken plan (.cache/kr-design/PLAN.md section
4.1 and task KR0; mutations K0-1, K0-2 and K0-6 must disagree with them), and its risk rows from
task KR1, which replaced the fail-closed placeholders of KR0 (K0-10's placeholder admitted only
UNKNOWN; KR1 admits crypto perpetuals and nothing else, its own goldens are in
tests/unit/risk/test_kraken_rows.py).
"""

import dataclasses
from decimal import Decimal
from enum import Enum
from pathlib import Path
from types import DynamicClassAttribute, FunctionType, MappingProxyType
from typing import Final

import pytest
from hypothesis import given
from hypothesis import strategies as st
from pydantic import BaseModel, ValidationError

from tests.conftest import PROJECT_ROOT
from tests.unit.domain.market_support import IO_ROOTS, imported_modules
from trader_domain import contract_family, risk_inputs, risk_money, venues
from trader_domain.contract_family import (
    ContractFamily,
    ContractVenue,
    QuantityUnit,
    UnderlyingKind,
)
from trader_domain.exchange_models import PositionDirection
from trader_domain.risk_inputs import (
    BracketBasis,
    BracketSource,
    BracketTable,
    BracketTier,
    InstrumentRiskSpec,
    segment_families,
)
from trader_domain.risk_intent import OrderKind
from trader_domain.venue_liquidation import VenueMarginTerms
from trader_domain.venues import (
    BINANCE_SEGMENTS,
    COIN_KEY_MAX_LENGTH,
    INSTRUMENT_KEY_SEPARATOR,
    SEGMENTS_OF,
    VENUE_DESCRIPTORS,
    CoinKey,
    CredentialKind,
    InstrumentKey,
    MarginModel,
    VenueDescriptor,
    VenueId,
    coin_key,
    margin_model_of,
    quantity_unit_of,
    require_binance_segment,
    venue_of,
)

SOURCE: Final = PROJECT_ROOT / "src" / "trader_domain" / "venues.py"
USD_M, COIN_M = ContractVenue.USD_M, ContractVenue.COIN_M
BYBIT_LINEAR, OKX_SWAP = ContractVenue.BYBIT_LINEAR, ContractVenue.OKX_SWAP
KRAKEN_PF: Final = ContractVenue.KRAKEN_PF
CJK_SYMBOLS: Final = ("币安人生USDT", "哈基米USDT")
"""Two USD-M perpetuals named in Chinese (plan ADDENDUM; Binance public archive, 2026-10-16)."""

# The plan's tables, written out (section 4.1).
VENUE_OF: Final = {
    USD_M: VenueId.BINANCE,
    COIN_M: VenueId.BINANCE,
    BYBIT_LINEAR: VenueId.BYBIT,
    OKX_SWAP: VenueId.OKX,
    KRAKEN_PF: VenueId.KRAKEN,
}
UNIT_OF: Final = {
    USD_M: QuantityUnit.BASE,
    COIN_M: QuantityUnit.CONTRACT_INVERSE,
    BYBIT_LINEAR: QuantityUnit.BASE,
    OKX_SWAP: QuantityUnit.CONTRACT_LINEAR,
    KRAKEN_PF: QuantityUnit.BASE,
}
MODEL_OF: Final = {
    USD_M: MarginModel.BINANCE_USDM,
    COIN_M: MarginModel.BINANCE_COINM,
    BYBIT_LINEAR: MarginModel.BYBIT_LINEAR,
    OKX_SWAP: MarginModel.OKX_SWAP,
    KRAKEN_PF: MarginModel.KRAKEN_PF,
}


# --- the enums ---------------------------------------------------------------------------------


def test_the_members_are_the_plans_in_the_plans_order() -> None:
    assert [member.value for member in VenueId] == ["BINANCE", "BYBIT", "OKX", "KRAKEN"]
    assert [member.value for member in CredentialKind] == [
        "KEYPAIR_ED25519",
        "KEYPAIR_RSA2048",
        "HMAC",
        "HMAC_PASSPHRASE",
        "HMAC_SHA512",
    ]
    assert [member.value for member in QuantityUnit] == [
        "BASE",
        "CONTRACT_INVERSE",
        "CONTRACT_LINEAR",
    ]
    assert [member.value for member in MarginModel] == [
        "BINANCE_USDM",
        "BINANCE_COINM",
        "BYBIT_LINEAR",
        "OKX_SWAP",
        "KRAKEN_PF",
    ]
    assert all(member.name == member.value for member in VenueId)
    assert all(member.name == member.value for member in CredentialKind)
    assert all(member.name == member.value for member in MarginModel)


# --- venue_of, SEGMENTS_OF, BINANCE_SEGMENTS ----------------------------------------------------


@pytest.mark.parametrize(("segment", "venue"), sorted(VENUE_OF.items()))
def test_venue_of_names_the_account_of_each_segment(segment: ContractVenue, venue: VenueId) -> None:
    assert venue_of(segment) is venue


def test_segments_of_is_the_inverse_of_venue_of_in_member_order() -> None:
    assert dict(SEGMENTS_OF) == {
        VenueId.BINANCE: (USD_M, COIN_M),
        VenueId.BYBIT: (BYBIT_LINEAR,),
        VenueId.OKX: (OKX_SWAP,),
        VenueId.KRAKEN: (KRAKEN_PF,),
    }
    for venue, segments in SEGMENTS_OF.items():
        assert segments == tuple(s for s in ContractVenue if venue_of(s) is venue)


def test_the_binance_segments_are_usd_m_then_coin_m() -> None:
    assert BINANCE_SEGMENTS == (USD_M, COIN_M)
    assert isinstance(BINANCE_SEGMENTS, tuple)


@pytest.mark.parametrize("value", ["USD_M", None, 1, VenueId.BINANCE, MarginModel.BINANCE_USDM])
def test_a_value_that_is_not_a_segment_is_a_type_error(value: object) -> None:
    for function in (venue_of, margin_model_of, quantity_unit_of, require_binance_segment):
        with pytest.raises(TypeError, match="listing segment"):
            function(value)  # type: ignore[arg-type]


# --- the guard -----------------------------------------------------------------------------------


@pytest.mark.parametrize("segment", [USD_M, COIN_M])
def test_the_guard_returns_a_binance_segment_itself(segment: ContractVenue) -> None:
    assert require_binance_segment(segment) is segment


@pytest.mark.parametrize(
    ("segment", "venue"), [(BYBIT_LINEAR, "BYBIT"), (OKX_SWAP, "OKX"), (KRAKEN_PF, "KRAKEN")]
)
def test_the_guard_refuses_the_segment_of_another_venue_and_names_it(
    segment: ContractVenue, venue: str
) -> None:
    with pytest.raises(ValueError, match=f"{segment.value} belongs to {venue}, not to Binance"):
        require_binance_segment(segment)


# --- units and margin models ------------------------------------------------------------------


@pytest.mark.parametrize(("segment", "unit"), sorted(UNIT_OF.items()))
def test_the_quantity_unit_of_each_segment(segment: ContractVenue, unit: QuantityUnit) -> None:
    assert quantity_unit_of(segment) is unit
    assert venues.quantity_unit_of is contract_family.quantity_unit_of


@pytest.mark.parametrize(("segment", "model"), sorted(MODEL_OF.items()))
def test_the_margin_model_of_each_segment(segment: ContractVenue, model: MarginModel) -> None:
    assert margin_model_of(segment) is model


# --- InstrumentKey -------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("segment", "symbol", "text"),
    [
        (USD_M, "BTCUSDT", "USD_M:BTCUSDT"),
        (COIN_M, "BTCUSD_PERP", "COIN_M:BTCUSD_PERP"),
        (BYBIT_LINEAR, "BTCUSDT", "BYBIT_LINEAR:BTCUSDT"),
        (BYBIT_LINEAR, "SHIB1000USDT", "BYBIT_LINEAR:SHIB1000USDT"),
        (OKX_SWAP, "BTC-USDT-SWAP", "OKX_SWAP:BTC-USDT-SWAP"),
        (KRAKEN_PF, "PF_XBTUSD", "KRAKEN_PF:PF_XBTUSD"),
        (USD_M, "币安人生USDT", "USD_M:币安人生USDT"),
        (USD_M, "哈基米USDT", "USD_M:哈基米USDT"),
    ],
)
def test_the_text_form_of_an_instrument_key_and_its_parse(
    segment: ContractVenue, symbol: str, text: str
) -> None:
    key = InstrumentKey(segment, symbol)
    assert key.text == text == str(key)
    assert InstrumentKey.parse(text) == key
    assert key.venue is VENUE_OF[segment]
    assert INSTRUMENT_KEY_SEPARATOR == ":"


def test_one_symbol_on_two_segments_gives_two_keys() -> None:
    binance = InstrumentKey(USD_M, "BTCUSDT")
    bybit = InstrumentKey(BYBIT_LINEAR, "BTCUSDT")
    assert binance != bybit
    assert len({binance, bybit, InstrumentKey(USD_M, "BTCUSDT")}) == 2
    assert sorted([bybit, binance]) == [bybit, binance]  # BYBIT_LINEAR < USD_M as text
    assert hash(binance) == hash(InstrumentKey(USD_M, "BTCUSDT"))


def test_an_instrument_key_is_frozen() -> None:
    key = InstrumentKey(OKX_SWAP, "BTC-USDT-SWAP")
    with pytest.raises(dataclasses.FrozenInstanceError):
        key.symbol = "ETH-USDT-SWAP"  # type: ignore[misc]


@pytest.mark.parametrize("symbol", ["", "btcusdt", "BTC USDT", "BTCUSDT\n", "A" * 65, 5, None])
def test_an_instrument_key_refuses_a_symbol_that_is_not_one(symbol: object) -> None:
    with pytest.raises(ValueError, match="symbol"):
        InstrumentKey(USD_M, symbol)  # type: ignore[arg-type]


def test_an_instrument_key_refuses_a_segment_that_is_not_one() -> None:
    with pytest.raises(TypeError, match="listing segment"):
        InstrumentKey("USD_M", "BTCUSDT")  # type: ignore[arg-type]


@pytest.mark.parametrize(
    "text", ["USD_MBTCUSDT", "SPOT:BTCUSDT", ":BTCUSDT", "USD_M:", "usd_m:BTCUSDT", "USD_M :BTC"]
)
def test_parse_refuses_a_text_that_is_not_a_key(text: str) -> None:
    with pytest.raises(ValueError, match=r"instrument key|symbol"):
        InstrumentKey.parse(text)


def test_parse_refuses_what_is_not_text() -> None:
    with pytest.raises(TypeError):
        InstrumentKey.parse(b"USD_M:BTCUSDT")  # type: ignore[arg-type]


_SYMBOL_CHARS: Final = st.sampled_from(
    [*"ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-:", "币", "安", "人", "生", "哈", "基", "米", "\u3400"]
)


@given(
    segment=st.sampled_from(list(ContractVenue)),
    chars=st.lists(_SYMBOL_CHARS, min_size=1, max_size=64),
)
def test_the_text_form_round_trips_for_every_segment_and_symbol(
    segment: ContractVenue, chars: list[str]
) -> None:
    key = InstrumentKey(segment, "".join(chars))
    assert InstrumentKey.parse(key.text) == key
    assert key.text.startswith(f"{segment.value}:")


# --- CoinKey -------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "text",
    [
        "BTC",
        "ETH",
        "1000PEPE",
        "SHIB",
        "OKB",
        "币安人生",
        "哈基米",
        "A",
        "Z" * 20,
        "\u3400\u4dbf\u4e00\u9fff",
    ],
)
def test_a_coin_key_accepts_upper_case_ascii_digits_and_cjk_ideographs(text: str) -> None:
    assert coin_key(text) == text


@pytest.mark.parametrize(
    "text",
    [
        "",
        "btc",
        "Btc",
        "BTC-USDT",
        "BTC_USDT",
        "BTC USDT",
        "BTC\n",
        "Z" * 21,
        "\u00c4BC",
        "\uff22\uff34\uff23",
        "\u0411\u0422\u0426",
        "BTC.",
        "\u3105",
        "\u9fb0\u3000",
    ],
)
def test_a_coin_key_refuses_anything_else(text: str) -> None:
    with pytest.raises(ValueError, match="coin key"):
        coin_key(text)


@pytest.mark.parametrize("value", [None, 1, b"BTC", Decimal(1)])
def test_a_coin_key_is_text(value: object) -> None:
    with pytest.raises(ValueError, match="coin key"):
        coin_key(value)  # type: ignore[arg-type]


class _Holder(BaseModel):
    coin: CoinKey


def test_a_coin_key_field_validates_in_a_model() -> None:
    assert _Holder(coin="币安人生").coin == "币安人生"
    with pytest.raises(ValidationError):
        _Holder(coin="btc")
    assert COIN_KEY_MAX_LENGTH == 20


# --- descriptors ---------------------------------------------------------------------------------


def test_the_descriptor_of_each_venue() -> None:
    assert list(VENUE_DESCRIPTORS) == list(VenueId)
    binance, bybit, okx, kraken = (VENUE_DESCRIPTORS[venue] for venue in VenueId)
    assert (binance.display_name, binance.segments, binance.credential_kinds) == (
        "Binance",
        (USD_M, COIN_M),
        (CredentialKind.KEYPAIR_ED25519,),
    )
    assert (bybit.display_name, bybit.segments, bybit.credential_kinds) == (
        "Bybit",
        (BYBIT_LINEAR,),
        (CredentialKind.KEYPAIR_RSA2048, CredentialKind.HMAC),
    )
    assert (okx.display_name, okx.segments, okx.credential_kinds) == (
        "OKX",
        (OKX_SWAP,),
        (CredentialKind.HMAC_PASSPHRASE,),
    )
    # Kraken plan 4.1 and 4.7: an API key with its base64 private key, HMAC-SHA512, the only kind
    assert (kraken.display_name, kraken.segments, kraken.credential_kinds) == (
        "Kraken",
        (KRAKEN_PF,),
        (CredentialKind.HMAC_SHA512,),
    )
    assert CredentialKind.HMAC not in kraken.credential_kinds  # HMAC is HMAC-SHA256 (mutation K0-6)
    assert all(VENUE_DESCRIPTORS[venue].venue is venue for venue in VenueId)


@pytest.mark.parametrize(
    "changes",
    [
        {"segments": (USD_M,)},
        {"segments": (COIN_M, USD_M)},
        {"segments": (USD_M, COIN_M, OKX_SWAP)},
        {"segments": (USD_M, COIN_M, KRAKEN_PF)},
        {"display_name": ""},
        {"display_name": "Bin\nance"},
        {"credential_kinds": ()},
        {"credential_kinds": (CredentialKind.HMAC, CredentialKind.HMAC)},
        {"credential_kinds": ("HMAC",)},
    ],
)
def test_a_descriptor_that_disagrees_with_the_tables_is_refused(changes: dict[str, object]) -> None:
    fields: dict[str, object] = {
        "venue": VenueId.BINANCE,
        "display_name": "Binance",
        "segments": (USD_M, COIN_M),
        "credential_kinds": (CredentialKind.KEYPAIR_ED25519,),
    }
    with pytest.raises(ValueError, match="venue"):
        VenueDescriptor(**{**fields, **changes})  # type: ignore[arg-type]


def test_a_descriptor_names_a_venue() -> None:
    with pytest.raises(TypeError, match="venue"):
        VenueDescriptor("BINANCE", "Binance", (USD_M, COIN_M), (CredentialKind.HMAC,))  # type: ignore[arg-type]


# --- the module ----------------------------------------------------------------------------------


def test_every_exported_name_exists_and_the_segment_words_are_the_same_objects() -> None:
    assert all(hasattr(venues, name) for name in venues.__all__)
    assert venues.ContractVenue is contract_family.ContractVenue
    assert venues.QuantityUnit is contract_family.QuantityUnit


def test_the_module_is_pure_l0() -> None:
    imported = imported_modules(SOURCE)
    roots = {name.split(".")[0] for name in imported}
    assert not roots & IO_ROOTS
    assert "trader" not in roots
    assert {name for name in imported if name.startswith("trader_domain")} == {
        "trader_domain.contract_family",
        "trader_domain.exchange_models",
    }
    text = Path(SOURCE).read_text(encoding="utf-8")
    assert "now_utc_ns" not in text
    assert "monotonic_ns" not in text


# --- the Kraken rows (Kraken plan task KR0) -------------------------------------------------------


def test_the_kraken_segment_is_kraken_s_and_kraken_s_only() -> None:
    """Mutation K0-1 (venue_of(KRAKEN_PF) = BINANCE) and K0-2 (its unit CONTRACT_LINEAR) disagree
    with these; the Binance guard refuses it before anything is read (plan 4.1, MV K1)."""
    assert venue_of(KRAKEN_PF) is VenueId.KRAKEN
    assert SEGMENTS_OF[VenueId.KRAKEN] == (KRAKEN_PF,)
    assert KRAKEN_PF not in BINANCE_SEGMENTS
    assert quantity_unit_of(KRAKEN_PF) is QuantityUnit.BASE
    assert margin_model_of(KRAKEN_PF) is MarginModel.KRAKEN_PF
    assert InstrumentKey(KRAKEN_PF, "PF_XBTUSD").venue is VenueId.KRAKEN
    with pytest.raises(ValueError, match="KRAKEN_PF belongs to KRAKEN, not to Binance"):
        require_binance_segment(KRAKEN_PF)


def test_the_kraken_main_account_rule_is_written_on_its_margin_model() -> None:
    """FV hand-off H-FV9: the Kraken MAIN account is never portfolio-margined, never a Unified
    Wallet, and options are never enabled on it; its margin model says so."""
    doc = " ".join((MarginModel.__doc__ or "").split())
    assert "never a Unified Wallet and never portfolio-margined" in doc
    assert "options are never enabled on it (FV hand-off H-FV9)" in doc
    module = " ".join((venues.__doc__ or "").split())
    assert "never portfolio-margined" in module
    assert "Q-FV-31" in module


def _kraken_table() -> BracketTable:
    """One tier of the LIVE PF_XBTUSD retail margin levels (IM 0.01, MM 0.005; Kraken plan 4.4)."""
    return BracketTable(
        symbol="PF_XBTUSD",
        venue=KRAKEN_PF,
        source=BracketSource.SYNTHETIC_PAPER,
        basis=BracketBasis.NOTIONAL,
        tiers=(
            BracketTier(
                floor=Decimal(0),
                cap=Decimal(1_000_000),
                maint_margin_ratio=Decimal("0.005"),
                cum=Decimal(0),
                max_leverage=50,
            ),
        ),
        as_of_utc_ns=None,
    )


TAKER: Final = VenueMarginTerms(taker_fee_rate=Decimal("0.0005"), extra_margin=Decimal(0))
"""Kraken's published base-tier taker fee, 5.0 bps (plan 4.5), and no added margin."""


def _kraken_estimate(**changes: object) -> risk_money.LiquidationEstimate:
    """The Kraken plan's golden position (4.4): long 0.0006 BTC at 81,871.5, isolated 9.8246 USD;
    KR1 gives it LP about 65,859 (task KR0 had no line for it)."""
    arguments: dict[str, object] = {
        "model": MarginModel.KRAKEN_PF,
        "side": PositionDirection.LONG,
        "quantity": Decimal("0.0006"),
        "entry_price": Decimal("81871.5"),
        "wallet": Decimal("9.8246"),
        "contract_size": None,
        "contract_value": None,
        "tick": Decimal(1),
        "cross": None,
        "venue_terms": TAKER,
    }
    arguments.update(changes)
    return risk_money.liquidation_price(_kraken_table(), **arguments)  # type: ignore[arg-type]


def test_the_kraken_row_is_a_venue_row_with_its_line_since_kr1() -> None:
    assert set(risk_money.PLACEHOLDER_ROWS) == set()
    assert MarginModel.KRAKEN_PF in risk_money.VENUE_ROWS
    estimate = _kraken_estimate()
    assert estimate.status is risk_money.LiquidationStatus.PRICE
    assert estimate.price == Decimal(65860)  # 65,859.59 on the tick of 1, toward the entry
    assert (estimate.tier_index, estimate.iterations) == (0, 1)
    # the row is ISOLATED only: a cross pool is refused, as on the other venue rows
    pool = risk_money.CrossPool(other_maintenance=Decimal(1), other_upnl=Decimal(-1))
    with pytest.raises(ValueError, match="ISOLATED only"):
        _kraken_estimate(cross=pool)


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"contract_size": Decimal(1)}, "has no contract size"),  # linear: no contract size
        ({"contract_value": Decimal(1)}, "has no contract value"),  # one contract is one base unit
        ({"side": PositionDirection.FLAT}, "LONG or SHORT"),
        ({"quantity": Decimal(0)}, "quantity"),
        ({"tick": Decimal(0)}, "tick"),
        # the line needs the taker fee and the added margin (C = margin + extra, m = mmr + f)
        ({"venue_terms": None}, "needs its VenueMarginTerms"),
    ],
)
def test_the_kraken_liquidation_estimate_checks_its_arguments(
    changes: dict[str, object], message: str
) -> None:
    with pytest.raises(ValueError, match=message):
        _kraken_estimate(**changes)


def test_the_kraken_cost_to_open_is_refused_and_its_funding_needs_its_caps() -> None:
    with pytest.raises(ValueError, match="no cost-to-open row for KRAKEN_PF"):
        risk_money.cost_to_open(
            OrderKind.LIMIT,
            PositionDirection.LONG,
            model=MarginModel.KRAKEN_PF,
            quantity=Decimal("0.0006"),
            order_price=Decimal("81871.5"),
            last_price=Decimal("81871.5"),
            mark_price=Decimal("81871.5"),
            leverage=5,
            contract_size=None,
        )
    with pytest.raises(ValueError, match="KRAKEN_PF needs funding caps"):
        risk_money.funding_estimate(
            model=MarginModel.KRAKEN_PF,
            side=PositionDirection.LONG,
            quantity=Decimal("0.0006"),
            mark_price=Decimal("81871.5"),
            rate=Decimal("0.0000191"),
            intervals=24,
            contract_size=None,
            contract_value=None,
            caps=None,
        )


def test_the_other_rows_of_the_margin_arithmetic_are_unchanged() -> None:
    assert dict(risk_money._CONTRACT_TERMS) == {
        MarginModel.BINANCE_USDM: (False, False),
        MarginModel.BINANCE_COINM: (True, False),
        MarginModel.BYBIT_LINEAR: (False, False),
        MarginModel.OKX_SWAP: (False, True),
        MarginModel.KRAKEN_PF: (False, False),
    }
    assert set(risk_money.VENUE_ROWS) == {
        MarginModel.BYBIT_LINEAR,
        MarginModel.OKX_SWAP,
        MarginModel.KRAKEN_PF,
    }


def _kraken_spec(**changes: object) -> InstrumentRiskSpec:
    """A PF_XBTUSD spec as the Kraken adapter will map it (LIVE instruments of 2026-10-16: tick 1,
    contractValueTradePrecision 4, so a step of 0.0001 BTC; maxPositionSize 1,200)."""
    fields: dict[str, object] = {
        "symbol": "PF_XBTUSD",
        "venue": KRAKEN_PF,
        "quantity_unit": QuantityUnit.BASE,
        "family": ContractFamily.UNKNOWN,
        "base_asset": "BTC",
        "quote_asset": "USD",
        "margin_asset": "USD",
        "contract_size": None,
        "contract_value": None,
        "tick": Decimal(1),
        "step": Decimal("0.0001"),
        "min_qty": Decimal("0.0001"),
        "max_qty": Decimal(1200),
        "market_step": Decimal("0.0001"),
        "market_min_qty": Decimal("0.0001"),
        "market_max_qty": Decimal(1200),
        "min_notional": None,
        "percent_price_up": None,
        "percent_price_down": None,
        "market_take_bound": None,
        "trigger_protect": None,
        "liquidation_fee": None,
        "underlying_type": UnderlyingKind.COIN,
        "underlying_sub_types": None,
        "delivery_ms": None,
        "onboard_ms": None,
        "position_control_side": None,
        "status_raw": "TRADING",
        "as_of_utc_ns": 1_792_122_663_489_000_000,
    }
    fields.update(changes)
    return InstrumentRiskSpec(**fields)  # type: ignore[arg-type]


def test_the_kraken_instrument_rule_admits_crypto_perpetuals_only() -> None:
    """Kraken task KR1 (the KR0 placeholder admitted UNKNOWN only): crypto perpetuals and UNKNOWN
    (the user's Q-KR1), no size field, no minimum notional, the minimum quantity is the step, and
    the segment settles in USD."""
    assert segment_families(KRAKEN_PF) == frozenset(
        {ContractFamily.CRYPTO_PERPETUAL, ContractFamily.UNKNOWN}
    )
    rule = risk_inputs._SEGMENT_RULES[KRAKEN_PF]
    assert (rule.contract_size, rule.contract_value, rule.min_notional) == (False, False, False)
    assert (rule.min_qty_is_step, rule.usd_settled) == (True, True)
    spec = _kraken_spec()
    assert spec.venue_id is VenueId.KRAKEN
    assert spec.margin_model is MarginModel.KRAKEN_PF
    assert not spec.is_inverse
    assert _kraken_spec(family=ContractFamily.CRYPTO_PERPETUAL).family is (
        ContractFamily.CRYPTO_PERPETUAL
    )
    for family in ContractFamily:
        if family in {ContractFamily.UNKNOWN, ContractFamily.CRYPTO_PERPETUAL}:
            continue
        with pytest.raises(ValidationError, match="the family does not belong"):
            _kraken_spec(family=family)


def test_only_the_kraken_segment_has_the_step_minimum_and_the_usd_pool() -> None:
    rules = risk_inputs._SEGMENT_RULES
    assert {segment for segment, rule in rules.items() if rule.min_qty_is_step} == {KRAKEN_PF}
    assert {segment for segment, rule in rules.items() if rule.usd_settled} == {KRAKEN_PF}


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"min_notional": Decimal(5)}, "a Kraken perpetual contract has no minimum notional"),
        ({"contract_size": Decimal(1)}, "a Kraken perpetual contract has no contract size"),
        ({"contract_value": Decimal(1)}, "a Kraken perpetual contract has no contract value"),
        ({"quantity_unit": QuantityUnit.CONTRACT_LINEAR}, "the quantity unit"),
        # Kraken task KR1: the minimum quantity is the step (plan 4.4, "size step only")
        ({"min_qty": Decimal("0.0002")}, "minimum quantity is its step"),
        ({"min_qty": Decimal(0)}, "minimum quantity is its step"),
        ({"market_min_qty": Decimal("0.001")}, "minimum quantity is its step"),
    ],
)
def test_a_kraken_spec_carries_no_size_field_and_no_minimum_notional(
    changes: dict[str, object], message: str
) -> None:
    with pytest.raises(ValidationError, match=message):
        _kraken_spec(**changes)


def _segment_code_donor(*_args: object, **_kwargs: object) -> object:
    raise AssertionError("the segment code donor executed")


def test_original_segment_completion_retains_the_public_total_vocabulary() -> None:
    """Pure DATA: these original operations confer no native Source or admission."""
    guard, model = venues._native_segment_operations()
    assert guard is venues.require_binance_segment
    assert model is venues.margin_model_of
    assert {segment: model(segment) for segment in ContractVenue} == MODEL_OF
    for segment in BINANCE_SEGMENTS:
        assert guard(segment) is segment
    for segment in (BYBIT_LINEAR, OKX_SWAP, KRAKEN_PF):
        with pytest.raises(ValueError, match="not to Binance"):
            guard(segment)


@pytest.mark.parametrize(
    "name", ["_segment", "venue_of", "require_binance_segment", "margin_model_of"]
)
@pytest.mark.parametrize("fault", ["alias", "code"])
def test_segment_completion_refuses_changed_originals_before_the_donor(
    monkeypatch: pytest.MonkeyPatch, name: str, fault: str
) -> None:
    """Pure defining-function custody; no Source registry is seeded or copied."""
    current = venues._native_segment_operations
    original = getattr(venues, name)
    assert isinstance(original, FunctionType)
    hits: list[bool] = []

    def donated(*_args: object, **_kwargs: object) -> object:
        hits.append(True)
        raise AssertionError("the segment supplier donor executed")

    with monkeypatch.context() as mutation:
        if fault == "alias":
            mutation.setattr(venues, name, donated)
        else:
            # Same function object; code identity must be authenticated, not names.
            mutation.setattr(
                original,
                "__code__",
                _segment_code_donor.__code__.replace(co_freevars=original.__code__.co_freevars),
            )
        with pytest.raises(ValueError, match=r"^VENUE_ORIGINAL_SEGMENT_SUPPLIER_REQUIRED$"):
            current()
        assert hits == []
    guard, model = current()
    assert guard(USD_M) is USD_M
    assert model(OKX_SWAP) is MarginModel.OKX_SWAP


@pytest.mark.parametrize("name", ["_VENUE_OF_SEGMENT", "_MARGIN_MODELS", "BINANCE_SEGMENTS"])
def test_segment_completion_refuses_equal_replacement_tables_and_restores(
    monkeypatch: pytest.MonkeyPatch, name: str
) -> None:
    current = venues._native_segment_operations
    original = getattr(venues, name)
    replacement = (*original,) if name == "BINANCE_SEGMENTS" else MappingProxyType(dict(original))
    assert replacement == original
    assert replacement is not original
    with monkeypatch.context() as mutation:
        mutation.setattr(venues, name, replacement)
        with pytest.raises(ValueError, match=r"^VENUE_ORIGINAL_SEGMENT_SUPPLIER_REQUIRED$"):
            current()
    assert current()[1](COIN_M) is MarginModel.BINANCE_COINM


@pytest.mark.parametrize("name", ["isinstance", "TypeError", "ValueError"])
def test_segment_completion_refuses_consumed_namespace_alias_before_call(
    monkeypatch: pytest.MonkeyPatch, name: str
) -> None:
    current = venues._native_segment_operations
    hits: list[bool] = []

    def donated(*_args: object, **_kwargs: object) -> object:
        hits.append(True)
        raise AssertionError("the consumed primitive donor executed")

    with monkeypatch.context() as mutation:
        mutation.setattr(venues, name, donated, raising=False)
        with pytest.raises(ValueError, match=r"^VENUE_ORIGINAL_SEGMENT_SUPPLIER_REQUIRED$"):
            current()
        assert hits == []
    assert current()[0](USD_M) is USD_M


@pytest.mark.parametrize("kind", [ContractVenue, VenueId, MarginModel])
def test_segment_completion_refuses_enum_hash_donor_before_table_lookup(
    monkeypatch: pytest.MonkeyPatch, kind: type[Enum]
) -> None:
    current = venues._native_segment_operations
    hits: list[bool] = []

    def donated(_value: object) -> int:
        hits.append(True)
        return 0

    with monkeypatch.context() as mutation:
        mutation.setattr(kind, "__hash__", donated)
        with pytest.raises(ValueError, match=r"^VENUE_ORIGINAL_SEGMENT_SUPPLIER_REQUIRED$"):
            current()
        assert hits == []
    assert current()[1](KRAKEN_PF) is MarginModel.KRAKEN_PF


def test_segment_completion_refuses_value_property_code_and_member_storage_donation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    current = venues._native_segment_operations
    descriptor = next(
        vars(base)["value"] for base in ContractVenue.__mro__ if "value" in vars(base)
    )
    assert isinstance(descriptor, DynamicClassAttribute)
    operation = descriptor.fget
    assert isinstance(operation, FunctionType)
    with monkeypatch.context() as mutation:
        mutation.setattr(
            operation,
            "__code__",
            _segment_code_donor.__code__.replace(co_freevars=operation.__code__.co_freevars),
        )
        with pytest.raises(ValueError, match=r"^VENUE_ORIGINAL_SEGMENT_SUPPLIER_REQUIRED$"):
            current()
    with monkeypatch.context() as mutation:
        mutation.setattr(USD_M, "_value_", "FOREIGN_MEMBER_DATA")
        with pytest.raises(ValueError, match=r"^VENUE_ORIGINAL_SEGMENT_SUPPLIER_REQUIRED$"):
            current()
    assert current()[0](USD_M) is USD_M


def test_segment_completion_refuses_direct_enum_member_alias_donation() -> None:
    current = venues._native_segment_operations
    original = ContractVenue.USD_M
    try:
        type.__setattr__(ContractVenue, "USD_M", COIN_M)
        with pytest.raises(ValueError, match=r"^VENUE_ORIGINAL_SEGMENT_SUPPLIER_REQUIRED$"):
            current()
    finally:
        type.__setattr__(ContractVenue, "USD_M", original)
    assert current()[0](USD_M) is USD_M


def test_segment_completion_checks_actual_enum_descriptor_links_before_foreign_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The actual enum.property dispatch and fget are one consumed descriptor leaf."""
    current = venues._native_segment_operations
    descriptor = next(
        vars(base)["value"] for base in ContractVenue.__mro__ if "value" in vars(base)
    )
    assert isinstance(descriptor, DynamicClassAttribute)
    descriptor_get = vars(type(descriptor))["__get__"]
    assert isinstance(descriptor_get, FunctionType)
    hits: list[bool] = []

    def donated(_value: object) -> object:
        hits.append(True)
        raise AssertionError("the enum value fget donor executed")

    with monkeypatch.context() as mutation:
        mutation.setattr(descriptor, "fget", donated)
        with pytest.raises(ValueError, match=r"^VENUE_ORIGINAL_SEGMENT_SUPPLIER_REQUIRED$"):
            current()[0](BYBIT_LINEAR)
        assert hits == []
    with monkeypatch.context() as mutation:
        mutation.setattr(
            descriptor_get,
            "__code__",
            _segment_code_donor.__code__.replace(co_freevars=descriptor_get.__code__.co_freevars),
        )
        with pytest.raises(ValueError, match=r"^VENUE_ORIGINAL_SEGMENT_SUPPLIER_REQUIRED$"):
            current()[0](BYBIT_LINEAR)
    with pytest.raises(ValueError, match="not to Binance"):
        current()[0](BYBIT_LINEAR)
    assert current()[1](BYBIT_LINEAR) is MarginModel.BYBIT_LINEAR
