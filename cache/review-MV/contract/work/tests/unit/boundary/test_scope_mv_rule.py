"""The scope rules of the multi-venue build (.cache/mv-design/PLAN.md, task MV0, check K5).

Before MV0 the tripwires let Bybit and OKX through in parts: the bare hosts api.bybit.com,
openapi.okx.com and www.okx.com escaped the host rule, and api/v5/trade/order,
api/v5/trade/order-algo, v5/position/set-leverage, api/v5/account/set-leverage,
v5/asset/withdraw/create and the Bybit trade WebSocket method order.create were not caught at all.
One snippet per host, path and name below must now be flagged by its rule (SCOPE-URL for a host,
SCOPE-STREAM for a path, a method or a write name), and the reads that share a path with a write
must be flagged too, so that only an exact grant of the task that owns them can let them in. The
look-alike reads must stay clean.
"""

import pytest

from tests.architecture.rules.scope import LATER_PHASE_CLASSES, scan_scope_law
from tests.architecture.rules.scope_mv import MV_PACKAGES, MV_PLAN
from tests.architecture.rules.sources import rules_of, scan_text

HOSTS = [
    "api.bybit.com",
    "api.bytick.com",
    "stream.bybit.com",
    "openapi.okx.com",
    "www.okx.com",
    "ws.okx.com",
]
BYBIT_WRITE_PATHS = [
    "/v5/order/create",
    "/v5/order/amend",
    "/v5/order/cancel",
    "/v5/order/cancel-all",
    "/v5/order/create-batch",
    "/v5/position/set-leverage",
    "/v5/position/switch-mode",
    "/v5/position/switch-isolated",
    "/v5/position/trading-stop",
    "/v5/position/set-auto-add-margin",
    "/v5/position/add-margin",
    "/v5/position/set-tpsl-mode",
    "/v5/account/set-margin-mode",
    "/v5/account/upgrade-to-uta",
    "/v5/account/set-collateral-switch",
    "/v5/account/set-hedging-mode",
    "/v5/asset/transfer/inter-transfer",
    "/v5/asset/withdraw/create",
]
OKX_WRITE_PATHS = [
    "/api/v5/trade/order",
    "/api/v5/trade/batch-orders",
    "/api/v5/trade/cancel-order",
    "/api/v5/trade/cancel-batch-orders",
    "/api/v5/trade/amend-order",
    "/api/v5/trade/amend-batch-orders",
    "/api/v5/trade/close-position",
    "/api/v5/trade/order-algo",
    "/api/v5/trade/cancel-algos",
    "/api/v5/trade/amend-algos",
    "/api/v5/trade/mass-cancel",
    "/api/v5/trade/cancel-all-after",
    "/api/v5/account/set-leverage",
    "/api/v5/account/set-position-mode",
    "/api/v5/account/set-account-level",
    "/api/v5/account/position/margin-balance",
    "/api/v5/account/set-isolated-mode",
    "/api/v5/asset/transfer",
    "/api/v5/asset/withdrawal",
]
# Reads that share a path (or its prefix) with a write: flagged, so each needs an exact grant.
READS_NEEDING_A_GRANT = [
    "/v5/order/realtime",
    "/v5/order/history",
    "/api/v5/trade/order",  # GET order details is the same path as POST place order
]
WS_METHODS = ["order.create", "order.amend", "order.create-batch", "order.amend-batch",
              "order.cancel-batch"]  # fmt: skip
WRITE_NAMES = [
    "cancel-all",
    "mass-cancel",
    "cancel-all-after",
    "disconnected-cancel-all",
    "create-batch",
    "batch-orders",
]
# Reads of the two venues that no rule may catch.
CLEAN_READS = [
    "/v5/market/instruments-info",
    "/v5/market/tickers",
    "/v5/position/list",
    "/v5/account/wallet-balance",
    "/v5/account/fee-rate",
    "/v5/user/query-api",
    "/api/v5/public/instruments",
    "/api/v5/market/books",
    "/api/v5/trade/orders-pending",
    "/api/v5/trade/orders-history",
    "/api/v5/trade/orders-algo-pending",
    "/api/v5/trade/fills",
    "/api/v5/account/balance",
    "/api/v5/account/positions",
    "/api/v5/account/trade-fee",
    "order.book",
    "orderbook.50",
]


@pytest.mark.parametrize("host", HOSTS)
def test_every_venue_host_is_a_url_finding(host: str) -> None:
    assert rules_of(scan_text(scan_scope_law, f"HOST = {host!r}\n")) == {"SCOPE-URL"}


@pytest.mark.parametrize("path", BYBIT_WRITE_PATHS + OKX_WRITE_PATHS + READS_NEEDING_A_GRANT)
def test_every_venue_write_path_and_every_read_on_a_write_path_is_a_stream_finding(
    path: str,
) -> None:
    assert rules_of(scan_text(scan_scope_law, f"PATH = {path!r}\n")) == {"SCOPE-STREAM"}
    # without the leading slash, inside a longer token and in upper case it is still found
    assert rules_of(scan_text(scan_scope_law, f"PATH = {path.lstrip('/').upper()!r}\n")) == {
        "SCOPE-STREAM"
    }


@pytest.mark.parametrize("method", WS_METHODS)
def test_every_trade_websocket_method_is_a_stream_finding(method: str) -> None:
    assert rules_of(scan_text(scan_scope_law, f"OP = {method!r}\n")) == {"SCOPE-STREAM"}


@pytest.mark.parametrize("name", WRITE_NAMES)
def test_every_bulk_or_batch_write_name_is_a_stream_finding(name: str) -> None:
    assert rules_of(scan_text(scan_scope_law, f"NAME = {name!r}\n")) == {"SCOPE-STREAM"}


@pytest.mark.parametrize("path", CLEAN_READS)
def test_the_reads_of_the_two_venues_stay_clean(path: str) -> None:
    assert scan_text(scan_scope_law, f"PATH = {path!r}\n") == []


@pytest.mark.parametrize(
    "name",
    [
        "VenueRouter",
        "VenueRegistry",
        "VenueSupervisor",
        "LinearVenueHub",
        "BybitTradeFace",
        "OkxTradeFace",
        "TwoLegCoordinator",
        "VenueEventReader",
    ],
)
def test_the_classes_of_later_multi_venue_tasks_are_reserved(name: str) -> None:
    assert name in LATER_PHASE_CLASSES
    assert rules_of(scan_text(scan_scope_law, f"class {name}: ...\n")) == {"SCOPE-LATER"}


def test_the_multi_venue_table_names_the_two_packages_and_its_plan() -> None:
    assert {"trader.adapters.bybit", "trader.adapters.okx"} == MV_PACKAGES
    assert MV_PLAN == ".cache/mv-design/PLAN.md"
