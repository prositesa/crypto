"""One native signed UID GET, without Spot trading or neighboring account paths."""

import pytest

from trader_safebox import venues
from trader_safebox.venues import AllowlistRefusedError, Kind, Reason
from trader_safebox.wire import Venue

_ROW = "BN-R-ACCOUNT-UID"
_PATH = "/api/v3/account"
_HOST = "api.binance.com"


@pytest.mark.parametrize("target", [_ROW, _PATH])
def test_original_builder_admits_exact_uid_get_and_documented_weight(target: str) -> None:
    request = venues.build_read(
        Venue.BINANCE, "USD_M", target, {"omitZeroBalances": "true"}, host=_HOST
    )
    assert (request.method, request.host, request.path, request.kind, request.weight) == (
        "GET",
        _HOST,
        _PATH,
        Kind.READ,
        20,
    )
    assert request.body == b""


def test_read_row_cannot_be_used_by_write_builder() -> None:
    with pytest.raises(AllowlistRefusedError) as caught:
        venues.build(Venue.BINANCE, "USD_M", _ROW, {})
    assert caught.value.reason is Reason.WRONG_KIND


@pytest.mark.parametrize("method", ["POST", "PUT", "PATCH", "DELETE"])
def test_uid_path_is_get_only(method: str) -> None:
    assert not venues.read_allowed(Venue.BINANCE, method, _PATH)


@pytest.mark.parametrize(
    "path",
    [
        "/api/v3/account/commission",
        "/api/v3/account/extra",
        "/api/v3/accountExtra",
        "/api/v3/order",
        "/api/v3/openOrders",
    ],
)
def test_neighbor_and_spot_paths_remain_unavailable(path: str) -> None:
    with pytest.raises(AllowlistRefusedError):
        venues.build_read(Venue.BINANCE, "USD_M", path, {}, host=_HOST)
    assert not venues.read_allowed(Venue.BINANCE, "GET", path)


def test_spot_segment_stays_not_built_and_uid_alias_retains_host_scope() -> None:
    with pytest.raises(AllowlistRefusedError) as caught:
        venues.build_read(Venue.BINANCE, "BINANCE_SPOT", _ROW, {}, host=_HOST)
    assert caught.value.reason is Reason.NOT_BUILT
    with pytest.raises(AllowlistRefusedError):
        venues.build_read(Venue.BINANCE, "COIN_M", _ROW, {}, host=_HOST)
    with pytest.raises(AllowlistRefusedError):
        venues.build_read(Venue.BINANCE, "USD_M", _ROW, {}, host="fapi.binance.com")
