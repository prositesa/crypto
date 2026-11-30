"""USDC perpetual GET compatibility never opens a WRITE or another product."""

import json
from collections.abc import Mapping

import pytest

from tests.safebox.allowlist_samples import SAMPLES
from trader_safebox.venues import (
    AllowList,
    AllowlistDataError,
    AllowlistRefusedError,
    Reason,
    build,
    build_read,
    table,
)
from trader_safebox.venues.common import Kind, read_document
from trader_safebox.wire import Venue

SEGMENT = "BYBIT_LINEAR"
PATH = "/v5/order/history"
USDC = {"category": "linear", "symbol": "BTCPERP"}


def _document() -> dict[str, object]:
    document: object = json.loads(json.dumps(read_document(Venue.BYBIT)))
    assert isinstance(document, dict)
    return document


def _table(document: Mapping[str, object]) -> AllowList:
    return AllowList.from_document(Venue.BYBIT, document, table(Venue.BYBIT).encoder)


@pytest.mark.parametrize("target", [PATH, "/v5/execution/list", "BY-R-QUERY-API"])
def test_usdc_perpetual_read_builds_through_the_real_get_builder(target: str) -> None:
    request = build_read(Venue.BYBIT, SEGMENT, target, USDC)
    assert request.method == "GET"
    assert request.kind is Kind.READ
    assert request.segment == SEGMENT
    assert request.host == "api.bybit.com"
    assert request.query == "category=linear&symbol=BTCPERP"
    assert request.body == b""
    assert request.weight == 1


@pytest.mark.parametrize(
    ("segment", "params"),
    [
        (SEGMENT, {"category": "linear", "symbol": "BTCUSDT-25DEC26"}),
        (SEGMENT, {"category": "inverse", "symbol": "BTCUSD"}),
        (SEGMENT, {"category": "spot", "symbol": "BTCUSDC"}),
        (SEGMENT, {"category": "option", "symbol": "BTC-25DEC26-100000-C"}),
        ("BYBIT_LINEAR_USDC", USDC),
        ("BYBIT_LINEAR_DATED", USDC),
        ("BYBIT_SPOT", USDC),
        ("USD_M", USDC),
    ],
)
def test_wrong_scope_or_non_perpetual_product_is_still_not_built(
    segment: str, params: dict[str, str]
) -> None:
    with pytest.raises(AllowlistRefusedError) as caught:
        build_read(Venue.BYBIT, segment, PATH, params)
    assert caught.value.reason is Reason.NOT_BUILT


def test_usdc_perpetual_write_stays_refused_without_changing_any_write_row() -> None:
    params = dict(SAMPLES[Venue.BYBIT]["BY-ORDER-CREATE"]) | {"symbol": "BTCPERP"}
    with pytest.raises(AllowlistRefusedError) as caught:
        build(Venue.BYBIT, SEGMENT, "BY-ORDER-CREATE", params)
    assert caught.value.reason is Reason.NOT_BUILT


def test_an_exact_non_get_read_does_not_apply_get_product_aliases() -> None:
    document = _document()
    rows = document["rows"]
    assert isinstance(rows, list)
    for row in rows:
        assert isinstance(row, dict)
        if row["id"] == "BY-R-QUERY-API":
            row["method"] = "POST"
            # Synthetic non-GET READ row: do not repurpose the real /user/
            # path, whose non-GET methods are categorically denied.
            row["path"] = "/v5/account/info"
            row["params"] = {
                "category": {"type": "enum", "values": ["linear"], "required": True},
                "symbol": {"type": "pattern", "pattern": "^[A-Z]+PERP$", "required": True},
            }
    with pytest.raises(AllowlistRefusedError) as caught:
        _table(document).build_read(SEGMENT, "BY-R-QUERY-API", USDC)
    assert caught.value.reason is Reason.NOT_BUILT


def test_legacy_documents_without_the_optional_alias_preserve_the_old_product_refusal() -> None:
    document = _document()
    del document["read_product_aliases"]
    with pytest.raises(AllowlistRefusedError) as caught:
        _table(document).build_read(SEGMENT, PATH, USDC)
    assert caught.value.reason is Reason.NOT_BUILT
    assert all(
        not table(venue).read_product_aliases for venue in (Venue.BINANCE, Venue.OKX, Venue.KRAKEN)
    )


def test_existing_usdt_reads_and_every_write_keep_identical_canonical_requests() -> None:
    document = _document()
    del document["read_product_aliases"]
    legacy, current = _table(document), table(Venue.BYBIT)
    params = {"category": "linear", "symbol": "BTCUSDT"}
    assert current.build_read(SEGMENT, PATH, params) == legacy.build_read(SEGMENT, PATH, params)
    for row_id, sample in SAMPLES[Venue.BYBIT].items():
        assert current.build(SEGMENT, row_id, sample) == legacy.build(SEGMENT, row_id, sample)


@pytest.mark.parametrize(
    "aliases",
    [
        [],
        {"UNKNOWN": SEGMENT},
        {"BYBIT_LINEAR_USDC": "UNKNOWN"},
        {"BYBIT_LINEAR_USDC": "BYBIT_LINEAR_USDC"},
        {"BYBIT_LINEAR_USDC": SEGMENT, SEGMENT: "BYBIT_LINEAR_USDC"},
        {"BYBIT_LINEAR_USDC": "BYBIT_LINEAR_DATED"},
        {"BYBIT_SPOT": SEGMENT},
    ],
)
def test_malformed_or_cross_product_aliases_fail_the_entire_table(aliases: object) -> None:
    document = _document()
    document["read_product_aliases"] = aliases
    with pytest.raises(AllowlistDataError, match="read_product_aliases"):
        _table(document)


def test_an_alias_never_licenses_an_unlicensed_target() -> None:
    document = _document()
    rows = document["rows"]
    assert isinstance(rows, list)
    for row in rows:
        assert isinstance(row, dict)
        row["licensed"] = False
    with pytest.raises(AllowlistDataError, match="built licensed target"):
        _table(document)


def test_unknown_extra_document_fields_are_still_refused() -> None:
    document = _document()
    document["read_product_fallback"] = {"BYBIT_SPOT": SEGMENT}
    with pytest.raises(AllowlistDataError, match="document"):
        _table(document)
