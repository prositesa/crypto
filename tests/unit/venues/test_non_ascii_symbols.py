"""Symbols named in Chinese: accepted or refused by name, never dropped (plan ADDENDUM, task MV0).

Binance lists USD-M perpetuals whose symbols are Chinese words (its public archive, 2026-10-16:
``币安人生USDT`` and ``哈基米USDT``, among 62 archive files). The multi-venue plan's ADDENDUM asks
every symbol type, pattern and table either to ACCEPT them (upper case ASCII letters and digits,
underscore and the CJK ideographs U+3400-U+4DBF and U+4E00-U+9FFF; stream names lower-case only the
ASCII part; URLs percent-encode the symbol) or to REFUSE them with a named reason code and a test.

MV0 decided: ACCEPT for market data, the scanner and every venue key (the existing liquidity limits
of the risk engine decide whether one is ever traded). The one place that refuses them is the
configuration key ``universe.active_set`` (pattern EB-06 ``^[A-Z0-9]{3,20}$``, a pinned key of the
registry that MV0 may not change; plan law 9): the loader refuses such a row with the reason code
``SYS.CONFIG_INVALID`` and names the key. Every expected value here is written out or computed by
an independent oracle (``str.encode``), never by the code under test.
"""

import json
from decimal import Decimal
from typing import Final

import pytest
from pydantic import TypeAdapter

from tests.unit.config.support import GOVERNOR, Justification, row, valid_bootstrap
from tests.unit.domain.market_support import make_record
from trader.adapters.base.transport.encoding import encode_query
from trader.adapters.binance.market_client import _checked_symbol
from trader.adapters.binance.stream_names import BinanceStreamCatalog
from trader.admin.ctl.preflight import StatusOptions
from trader.config import ConfigError, IssueKind, build_settings
from trader.config import keys as k
from trader_domain.contract_family import ContractFamily, ContractVenue
from trader_domain.exchange_models import Asset, Symbol
from trader_domain.venues import InstrumentKey, coin_key

NAMES: Final = ("币安人生USDT", "哈基米USDT")
BASES: Final = ("币安人生", "哈基米")
CASES: Final = list(zip(NAMES, BASES, strict=True))
GOOD_A: Final[Justification] = {
    "rationale": "narrow the set to the Chinese-named perpetuals",
    "evidence_refs": ("tc:1",),
}


def percent_encoded(text: str) -> str:
    """The RFC 3986 form of ``text``: unreserved ASCII kept, every other byte of UTF-8 as %XX."""
    return "".join(
        char if char.isascii() and (char.isalnum() or char in "-._~") else
        "".join(f"%{byte:02X}" for byte in char.encode("utf-8"))
        for char in text
    )  # fmt: skip


# --- accepted: the types of L0 -------------------------------------------------------------------


@pytest.mark.parametrize(("name", "base"), CASES)
def test_the_symbol_and_asset_types_accept_both_names(name: str, base: str) -> None:
    assert TypeAdapter(Symbol).validate_python(name) == name
    assert TypeAdapter(Asset).validate_python(base) == base


@pytest.mark.parametrize(("name", "base"), CASES)
def test_a_chinese_named_perpetual_is_classified_by_the_exchanges_words(
    name: str, base: str
) -> None:
    record = make_record(symbol=name, pair=name, base_asset=base)
    assert record.family is ContractFamily.CRYPTO_PERPETUAL
    assert record.notional(Decimal("0.5"), Decimal(100)) == Decimal(50)


@pytest.mark.parametrize(("name", "base"), CASES)
def test_the_instrument_key_and_the_coin_key_accept_both_names(name: str, base: str) -> None:
    key = InstrumentKey(ContractVenue.USD_M, name)
    assert key.text == f"USD_M:{name}"
    assert InstrumentKey.parse(key.text) == key
    assert coin_key(base) == base


# --- accepted: the Binance adapter and the command line -------------------------------------------


@pytest.mark.parametrize("name", NAMES)
def test_the_market_client_accepts_both_names_and_the_query_percent_encodes_them(name: str) -> None:
    assert _checked_symbol(name) == name
    assert encode_query([("symbol", name)]) == f"symbol={percent_encoded(name)}"
    assert encode_query([("symbol", "币安人生USDT")]) == (
        "symbol=%E5%B8%81%E5%AE%89%E4%BA%BA%E7%94%9FUSDT"
    )


def test_a_stream_name_lower_cases_only_the_ascii_part() -> None:
    catalog = BinanceStreamCatalog()
    assert catalog.build_book_ticker("币安人生USDT") == "币安人生usdt@bookTicker"
    assert catalog.build_book_ticker("哈基米USDT") == "哈基米usdt@bookTicker"


def test_the_status_preflight_options_accept_both_names() -> None:
    # The signed ctl ``exchange status`` retired with the Core vault (P6R-08); its options model
    # remains the typed reader of a traded-symbol scope.
    assert StatusOptions(symbols=NAMES).symbols == NAMES


# --- refused, by name: the configuration key universe.active_set ---------------------------------


@pytest.mark.parametrize("name", NAMES)
def test_the_active_set_key_refuses_both_names_with_a_named_reason(name: str) -> None:
    value = json.dumps([name], ensure_ascii=False)
    with pytest.raises(ConfigError) as caught:
        build_settings(
            valid_bootstrap(), [row(k.UNIVERSE_ACTIVE_SET, value, actor=GOVERNOR, **GOOD_A)]
        )
    error = caught.value
    assert error.kinds == {IssueKind.INVALID_VALUE}
    keys = {issue.key for issue in error.issues}
    assert "universe.active_set" in keys
    assert all(key.startswith("universe.active_set") for key in keys)  # the key, or its element
    assert error.reason_codes == ("SYS.CONFIG_INVALID",)
    assert name not in str(error)  # the detail never echoes the value


def test_the_active_set_key_still_takes_an_ascii_symbol() -> None:
    """The refusal above is the pattern's, not the row's: the same row with BTCUSDT is taken."""
    settings = build_settings(
        valid_bootstrap(),
        [row(k.UNIVERSE_ACTIVE_SET, '["BTCUSDT"]', actor=GOVERNOR, **GOOD_A)],
    )
    assert settings.get(k.UNIVERSE_ACTIVE_SET) == ("BTCUSDT",)
