"""The scope rules of the multi-venue build (.cache/mv-design/PLAN.md, task MV0, check K5).

Before MV0 the tripwires let Bybit and OKX through in parts: the bare hosts api.bybit.com,
openapi.okx.com and www.okx.com escaped the host rule, and api/v5/trade/order,
api/v5/trade/order-algo, v5/position/set-leverage, api/v5/account/set-leverage,
v5/asset/withdraw/create and the Bybit trade WebSocket method order.create were not caught at all.
One snippet per host, path and name below must now be flagged by its rule (SCOPE-URL for a host,
SCOPE-STREAM for a path, a method or a write name), and the reads that share a path with a write
must be flagged too, so that only an exact grant of the task that owns them can let them in. The
look-alike reads must stay clean.

The mutation review of MV0 (finding MUT-MV-01) then ran the rules over the 142 "POST /api/v5/..."
paths of the saved OKX doc copy: 117 were flagged by no rule (sub-account transfers, fiat
withdrawals, convert, loans, spread and bot orders, API key changes). The rule over the two V5 APIs
now DENIES BY DEFAULT: every path is a SCOPE-STREAM finding unless it is in a named read group or is
a named read endpoint (``VENUE_READ_GROUPS``, ``VENUE_READS``, pinned below). Each of the 142 paths
(tests/unit/boundary/data, README there) must be flagged, and so must any path outside the read
tables (a property; no Bybit doc copy exists in .cache, so the Bybit side rests on it).
"""

from pathlib import Path
from typing import Final

import pytest
from hypothesis import given
from hypothesis import strategies as st

from tests.architecture.rules.scope import (
    LATER_PHASE_CLASSES,
    VENUE_READ_GROUPS,
    VENUE_READS,
    scan_scope_law,
    venue_path_denied,
)
from tests.architecture.rules.scope_mv import MV_GRANTS, MV_PACKAGES, MV_PLAN
from tests.architecture.rules.sources import rules_of, scan_text

DATA: Final = Path(__file__).resolve().parent / "data"
OKX_DOC_POST_PATHS: Final = tuple(
    DATA.joinpath("okx_v5_post_paths.txt").read_text(encoding="utf-8").split()
)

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
    # the other named reads and read groups of the default-deny rule (finding MUT-MV-01)
    "/v5/market/tickers?category=linear",
    "/v5/announcements/index",
    "/v5/system/status",
    "/v5/account/info",
    "/v5/public/linear",
    "/api/v5/public/time",
    "/api/v5/support/announcements",
    "/api/v5/system/status",
    "/api/v5/account/config",
    "/api/v5/asset/balances",
    "/ws/v5/public",
    "v5",  # a bare version word is not a path
    "uuid-v5",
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
    assert {"trader.adapters.bybit", "trader.adapters.okx", "trader.sys.venues"} == MV_PACKAGES
    assert MV_PLAN == ".cache/mv-design/PLAN.md"


_OKX_TABLE = "src/trader/adapters/okx/trade_endpoints.py"
_OKX_FACE = "src/trader/adapters/okx/trade_face.py"


def test_mv8_adds_only_two_exact_public_origin_grants_and_mv18_its_exact_face_rows() -> None:
    """The MV8 grant cannot spill into endpoints, credentials or a different port; task MV18 adds
    exactly its trade face's rows (written out literally here)."""
    rows = [row for row in MV_GRANTS if row.path.startswith("src/trader/adapters/okx/")]
    assert [(row.path, row.rule, row.detail) for row in rows] == [
        ("src/trader/adapters/okx/settings.py", "SCOPE-URL", "literal 'https://openapi.okx.com'"),
        ("src/trader/adapters/okx/settings.py", "SCOPE-URL", "literal 'wss://ws.okx.com:443'"),
        (_OKX_TABLE, "SCOPE-STREAM", "literal 'POST'"),
        (_OKX_TABLE, "SCOPE-STREAM", "literal '/api/v5/trade/order'"),
        (_OKX_TABLE, "SCOPE-STREAM", "literal '/api/v5/trade/cancel-order'"),
        (_OKX_TABLE, "SCOPE-STREAM", "literal '/api/v5/trade/order-algo'"),
        (_OKX_TABLE, "SCOPE-STREAM", "literal '/api/v5/trade/cancel-algos'"),
        (_OKX_TABLE, "SCOPE-STREAM", "literal '/api/v5/account/set-leverage'"),
        (_OKX_FACE, "SCOPE-LATER", "class OkxTradeFace"),
        (_OKX_FACE, "SCOPE-TRADE", "defines submit_order"),
        (_OKX_FACE, "SCOPE-TRADE", "defines cancel_order"),
        (_OKX_FACE, "SCOPE-TRADE", "defines amend_order"),
        (_OKX_FACE, "SCOPE-TRADE", "defines set_leverage"),
        (_OKX_FACE, "SCOPE-TRADE", "defines set_margin_type"),
    ]
    assert all(MV_PLAN in row.document and "MV8" in row.document for row in rows[:2])
    assert all(MV_PLAN in row.document and "MV18" in row.document for row in rows[2:])


# --- default deny over the two V5 APIs (finding MUT-MV-01) -------------------------------------

REVIEW_EXAMPLES: Final = (
    "/api/v5/asset/subaccount/transfer",
    "/api/v5/fiat/create-withdrawal",
    "/api/v5/asset/cancel-withdrawal",
    "/api/v5/asset/convert/trade",
    "/api/v5/trade/easy-convert",
    "/api/v5/sprd/order",
    "/api/v5/finance/flexible-loan/borrow",
    "/api/v5/account/spot-manual-borrow-repay",
    "/api/v5/users/subaccount/modify-apikey",
    "/api/v5/account/set-auto-loan",
    "/api/v5/account/move-positions",
    "/api/v5/tradingBot/grid/order-algo",
    "/api/v5/tradingBot/signal/order-algo",
)


def test_the_okx_doc_post_list_is_the_captured_one() -> None:
    assert len(OKX_DOC_POST_PATHS) == 142
    assert list(OKX_DOC_POST_PATHS) == sorted(set(OKX_DOC_POST_PATHS))
    assert all(path.startswith("/api/v5/") for path in OKX_DOC_POST_PATHS)
    assert set(REVIEW_EXAMPLES) <= set(OKX_DOC_POST_PATHS)


@pytest.mark.parametrize("path", OKX_DOC_POST_PATHS)
def test_every_post_path_of_the_okx_doc_copy_is_a_stream_finding(path: str) -> None:
    assert rules_of(scan_text(scan_scope_law, f"PATH = {path!r}\n")) == {"SCOPE-STREAM"}
    bare = path.lstrip("/").upper()
    assert rules_of(scan_text(scan_scope_law, f"PATH = {bare!r}\n")) == {"SCOPE-STREAM"}
    url = f"https://www.okx.com{path}?instId=BTC-USDT-SWAP"
    assert "SCOPE-STREAM" in rules_of(scan_text(scan_scope_law, f"URL = {url!r}\n"))


@pytest.mark.parametrize(
    "path",
    [
        "/api/v5",  # a base path a write could be glued onto
        "/api/v5/",
        "/v5",
        "/v5/",
        "/ws/v5",
        "/ws/v5/business/x",  # MV5 grants the exact business route only, nothing under it
        "/ws/v5/private",
        "/v5/trade",  # the Bybit order-entry WebSocket
        "/v5/market/../order/create",
        "/api/v5/public/../trade/order",
        "/api/v5/account/balance/../../trade/order",
        "/api/v5/account/balance-extra",
        "/v5/position/list/extra",
        "/v5/account/subtypes",  # a read, but not listed: the task that needs it lists it
        "/v5/asset/exchange/convert-execute",
        "/v5/spot-margin-trade/set-leverage",
        "/v5/crypto-loan/borrow",
        "/v5/user/create-sub-api",
        "/v5/user/update-api",
    ],
)
def test_a_base_path_a_traversal_and_any_unlisted_path_are_stream_findings(path: str) -> None:
    assert venue_path_denied(path)
    assert rules_of(scan_text(scan_scope_law, f"PATH = {path!r}\n")) == {"SCOPE-STREAM"}


_SEGMENT: Final = st.from_regex(r"[a-z][a-z0-9-]{0,15}", fullmatch=True)


@given(prefix=st.sampled_from(sorted(VENUE_READ_GROUPS)), group=_SEGMENT, name=_SEGMENT)
def test_any_path_outside_the_read_tables_is_denied(prefix: str, group: str, name: str) -> None:
    path = f"/{prefix}v5/{group}/{name}"
    listed = group in VENUE_READ_GROUPS[prefix] or f"{group}/{name}" in VENUE_READS[prefix]
    assert venue_path_denied(path) is not listed
    assert venue_path_denied(path.upper()) is not listed


def test_the_read_tables_are_exactly_the_reviewed_ones() -> None:
    """A row is added only by the task of the plan that names that read (plan law 9)."""
    assert dict(VENUE_READ_GROUPS) == {
        "": {"market", "public"},
        "api/": {"public", "market", "support"},
        "ws/": {"public"},
    }
    assert dict(VENUE_READS) == {
        "": {
            "announcements/index",
            "system/status",
            "position/list",
            "account/wallet-balance",
            "account/transaction-log",
            "account/fee-rate",
            "account/info",
            "user/query-api",
        },
        "api/": {
            "system/status",
            "account/balance",
            "account/positions",
            "account/config",
            "account/trade-fee",
            "account/bills",
            "account/bills-archive",
            "trade/orders-pending",
            "trade/orders-history",
            "trade/orders-history-archive",
            "trade/orders-algo-pending",
            "trade/orders-algo-history",
            "trade/fills",
            "trade/fills-history",
            "asset/balances",
        },
        "ws/": {"business"},
    }
    okx_posts = {path.removeprefix("/api/v5/") for path in OKX_DOC_POST_PATHS}
    assert VENUE_READS["api/"].isdisjoint(okx_posts)
    assert not {path.split("/", 1)[0] for path in okx_posts} & VENUE_READ_GROUPS["api/"]
    with pytest.raises(TypeError):
        VENUE_READS["api/"] = frozenset({"trade/order"})  # type: ignore[index]
