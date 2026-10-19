"""The venue vocabulary (trader_domain.venues; multi-venue plan .cache/mv-design/PLAN.md, MV0).

The expected tables are written out here from the plan (section 4.1 "Identity" and 4.6), never
read from the module under test: a mutation such as ``venue_of(OKX_SWAP) = BINANCE`` (M0-2) must
disagree with them.
"""

import dataclasses
from decimal import Decimal
from pathlib import Path
from typing import Final

import pytest
from hypothesis import given
from hypothesis import strategies as st
from pydantic import BaseModel, ValidationError

from tests.conftest import PROJECT_ROOT
from tests.unit.domain.market_support import IO_ROOTS, imported_modules
from trader_domain import contract_family, venues
from trader_domain.contract_family import ContractVenue, QuantityUnit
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
CJK_SYMBOLS: Final = ("币安人生USDT", "哈基米USDT")
"""Two USD-M perpetuals named in Chinese (plan ADDENDUM; Binance public archive, 2026-10-16)."""

# The plan's tables, written out (section 4.1).
VENUE_OF: Final = {
    USD_M: VenueId.BINANCE,
    COIN_M: VenueId.BINANCE,
    BYBIT_LINEAR: VenueId.BYBIT,
    OKX_SWAP: VenueId.OKX,
}
UNIT_OF: Final = {
    USD_M: QuantityUnit.BASE,
    COIN_M: QuantityUnit.CONTRACT_INVERSE,
    BYBIT_LINEAR: QuantityUnit.BASE,
    OKX_SWAP: QuantityUnit.CONTRACT_LINEAR,
}
MODEL_OF: Final = {
    USD_M: MarginModel.BINANCE_USDM,
    COIN_M: MarginModel.BINANCE_COINM,
    BYBIT_LINEAR: MarginModel.BYBIT_LINEAR,
    OKX_SWAP: MarginModel.OKX_SWAP,
}


# --- the enums ---------------------------------------------------------------------------------


def test_the_members_are_the_plans_in_the_plans_order() -> None:
    assert [member.value for member in VenueId] == ["BINANCE", "BYBIT", "OKX"]
    assert [member.value for member in CredentialKind] == [
        "KEYPAIR_ED25519",
        "KEYPAIR_RSA2048",
        "HMAC",
        "HMAC_PASSPHRASE",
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
    ]
    assert all(member.name == member.value for member in VenueId)


# --- venue_of, SEGMENTS_OF, BINANCE_SEGMENTS ----------------------------------------------------


@pytest.mark.parametrize(("segment", "venue"), sorted(VENUE_OF.items()))
def test_venue_of_names_the_account_of_each_segment(segment: ContractVenue, venue: VenueId) -> None:
    assert venue_of(segment) is venue


def test_segments_of_is_the_inverse_of_venue_of_in_member_order() -> None:
    assert dict(SEGMENTS_OF) == {
        VenueId.BINANCE: (USD_M, COIN_M),
        VenueId.BYBIT: (BYBIT_LINEAR,),
        VenueId.OKX: (OKX_SWAP,),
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


@pytest.mark.parametrize(("segment", "venue"), [(BYBIT_LINEAR, "BYBIT"), (OKX_SWAP, "OKX")])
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
    binance, bybit, okx = (VENUE_DESCRIPTORS[venue] for venue in VenueId)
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
    assert all(VENUE_DESCRIPTORS[venue].venue is venue for venue in VenueId)


@pytest.mark.parametrize(
    "changes",
    [
        {"segments": (USD_M,)},
        {"segments": (COIN_M, USD_M)},
        {"segments": (USD_M, COIN_M, OKX_SWAP)},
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
