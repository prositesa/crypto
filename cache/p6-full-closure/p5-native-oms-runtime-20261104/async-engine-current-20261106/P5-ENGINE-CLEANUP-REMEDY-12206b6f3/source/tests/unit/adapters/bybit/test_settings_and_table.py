"""The Bybit settings and read table (task MV7 ``settings.py``, ``endpoints.py``), scope pins.

The scope pins run the REAL scanner of tests/architecture/rules/scope.py over the package: the only
findings it may hold are the three SCOPE-URL rows of the production origins in ``settings.py``
(plan MV7: "These are the ONLY SCOPE-URL grants"), and no path of the read table is denied by the
V5 rule (every row is a listed public read).
"""

import ast
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from tests.architecture.rules.scope import scan_scope_law, venue_path_denied
from tests.architecture.rules.scope_mv import MV_GRANTS, MV_PLAN
from tests.architecture.rules.sources import label_of, parse_source, python_files
from tests.conftest import PROJECT_ROOT
from tests.unit.adapters.bybit.support import DATA_DIR, README, START_UTC_NS
from trader.adapters.bybit.budget import IP_BAN_S, IP_POOL_REQUESTS, IP_POOL_WINDOW_S
from trader.adapters.bybit.endpoints import (
    KLINE_INTERVALS,
    READ_ENDPOINTS,
    READ_PATHS,
    TIMEFRAME_OF_INTERVAL,
    BybitCategory,
    RateClass,
    ReadEndpoint,
    ResponseCap,
    is_listed,
)
from trader.adapters.bybit.settings import (
    ALTERNATIVE_REST_ORIGIN,
    DEFAULT_BULK_MAX_RESPONSE_BYTES,
    PRODUCTION_REST_ORIGIN,
    PRODUCTION_STREAM_ORIGIN,
    TIME_MAX_RESPONSE_BYTES,
    BybitReadSettings,
)
from trader_domain.candles import TIMEFRAMES
from trader_domain.clock import ManualClock
from trader_domain.stream_seam import StreamRoute

PACKAGE = PROJECT_ROOT / "src" / "trader" / "adapters" / "bybit"
SETTINGS_LABEL = "src/trader/adapters/bybit/settings.py"
PLAN_READS = {
    "/v5/market/time",
    "/v5/market/instruments-info",
    "/v5/market/tickers",
    "/v5/market/orderbook",
    "/v5/market/kline",
    "/v5/market/mark-price-kline",
    "/v5/market/index-price-kline",
    "/v5/market/funding/history",
    "/v5/market/open-interest",
    "/v5/market/risk-limit",
    "/v5/market/recent-trade",
    "/v5/system/status",
}
"""The twelve reads of the plan's MV7 endpoints line, verbatim."""


# --- settings ----------------------------------------------------------------------------------


def test_the_production_origins_are_the_plans() -> None:
    assert PRODUCTION_REST_ORIGIN == "https://api.bybit.com"
    assert ALTERNATIVE_REST_ORIGIN == "https://api.bytick.com"
    assert PRODUCTION_STREAM_ORIGIN == "wss://stream.bybit.com"
    settings = BybitReadSettings()
    assert (settings.rest_origin, settings.stream_origin, settings.category) == (
        PRODUCTION_REST_ORIGIN,
        PRODUCTION_STREAM_ORIGIN,
        BybitCategory.LINEAR,
    )
    target = settings.stream_target()
    assert (target.route, target.url) == (
        StreamRoute.BYBIT_LINEAR_PUBLIC,
        "wss://stream.bybit.com/v5/public/linear",
    )


def test_the_alternative_origin_is_chosen_by_the_settings_only() -> None:
    settings = BybitReadSettings(rest_origin=ALTERNATIVE_REST_ORIGIN)
    assert settings.origins() == {ALTERNATIVE_REST_ORIGIN}
    transport = settings.transport_settings()
    assert transport.allowed_origins == {ALTERNATIVE_REST_ORIGIN}
    assert transport.max_response_bytes == DEFAULT_BULK_MAX_RESPONSE_BYTES
    assert not transport.allow_plaintext_loopback


def test_origins_are_normalised_and_a_bad_one_is_refused() -> None:
    assert (
        BybitReadSettings(rest_origin="HTTPS://API.BYBIT.COM:443/").rest_origin
        == PRODUCTION_REST_ORIGIN
    )
    cases: tuple[tuple[str, Any], ...] = (
        ("rest_origin", "https://api.bybit.com/v5"),
        ("rest_origin", "ftp://api.bybit.com"),
        ("stream_origin", "https://stream.bybit.com"),
        ("stream_origin", "wss://stream.bybit.com/v5/public/linear"),
    )
    for field, value in cases:
        with pytest.raises(ValidationError):
            BybitReadSettings(**{field: value})


def test_the_pool_can_only_be_configured_more_strictly_than_the_document() -> None:
    settings = BybitReadSettings()
    assert (settings.ip_requests_per_window, settings.ip_window_s, settings.ip_ban_s) == (
        IP_POOL_REQUESTS,
        IP_POOL_WINDOW_S,
        IP_BAN_S,
    )
    stricter_cases: tuple[tuple[str, Any], ...] = (
        ("ip_requests_per_window", IP_POOL_REQUESTS + 1),
        ("ip_window_s", IP_POOL_WINDOW_S - 1),
        ("ip_ban_s", IP_BAN_S - 1),
        ("product_share", 1.5),
        ("product_share", float("nan")),
    )
    for field, value in stricter_cases:
        with pytest.raises(ValidationError):
            BybitReadSettings(**{field: value})
    stricter = BybitReadSettings(ip_requests_per_window=100, product_share=0.25)
    snapshot = stricter.request_budget(ManualClock(START_UTC_NS)).snapshot()
    assert (snapshot.requests_per_window, snapshot.cap_non_protect) == (100, 25)


def test_the_response_caps_follow_the_kind_of_answer() -> None:
    settings = BybitReadSettings()
    assert settings.response_cap(ResponseCap.TIME) == TIME_MAX_RESPONSE_BYTES
    assert settings.response_cap(ResponseCap.BULK) == DEFAULT_BULK_MAX_RESPONSE_BYTES
    assert settings.response_cap(ResponseCap.ORDINARY) == settings.max_response_bytes
    assert settings.response_cap(ResponseCap.BULK) > 849_838  # the LIVE instruments page


def test_deadlines_are_ordered() -> None:
    with pytest.raises(ValidationError, match="total_ms"):
        BybitReadSettings(total_ms=1_000, read_ms=2_000)


# --- the read table -----------------------------------------------------------------------------


def test_the_table_is_exactly_the_plans_twelve_reads() -> None:
    assert READ_PATHS == PLAN_READS
    assert len(READ_ENDPOINTS) == 12


def test_every_row_is_an_unsigned_public_read_of_the_ip_pool() -> None:
    for endpoint in READ_ENDPOINTS.values():
        assert not endpoint.signed
        assert endpoint.rate_class is RateClass.IP_POOL
        assert endpoint.required <= endpoint.params
        assert is_listed(endpoint)


def test_no_path_of_the_table_is_denied_by_the_v5_scope_rule() -> None:
    """The V5 read groups (``market``) and the exact read ``system/status`` hold every row: MV7
    needed no new venue-read grant in tests/architecture/rules/scope.py."""
    for path in READ_PATHS:
        assert not venue_path_denied(path), path
        assert not venue_path_denied(f"{PRODUCTION_REST_ORIGIN}{path}"), path


def test_a_signed_row_or_a_free_path_cannot_be_built() -> None:
    with pytest.raises(ValueError, match="signed"):
        ReadEndpoint(
            "x", "/v5/market/time", frozenset(), frozenset(), ResponseCap.TIME, "s", signed=True
        )
    for path in (
        "/v5/",
        "/v5/market/../order",
        "/v5/market/time?x=1",
        "/api/v5/market/time",
        "v5/market/time",
    ):
        with pytest.raises(ValueError, match="V5 path"):
            ReadEndpoint("x", path, frozenset(), frozenset(), ResponseCap.TIME, "s")


def test_the_kline_intervals_are_total_over_the_timeframes_and_invertible() -> None:
    assert set(KLINE_INTERVALS) == set(TIMEFRAMES)
    assert {frame: TIMEFRAME_OF_INTERVAL[text] for frame, text in KLINE_INTERVALS.items()} == {
        frame: frame for frame in TIMEFRAMES
    }
    assert "7" not in TIMEFRAME_OF_INTERVAL


# --- scope pins ---------------------------------------------------------------------------------


_TABLE_LABEL = "src/trader/adapters/bybit/trade_endpoints.py"
_FACE_LABEL = "src/trader/adapters/bybit/trade_face.py"
_MV17_ROWS = [
    (_TABLE_LABEL, "SCOPE-STREAM", "literal 'POST'"),
    (_TABLE_LABEL, "SCOPE-STREAM", "literal '/v5/order/create'"),
    (_TABLE_LABEL, "SCOPE-STREAM", "literal '/v5/order/cancel'"),
    (_TABLE_LABEL, "SCOPE-STREAM", "literal '/v5/position/trading-stop'"),
    (_TABLE_LABEL, "SCOPE-STREAM", "literal '/v5/position/set-leverage'"),
    ("src/trader/adapters/bybit/recon_reads.py", "SCOPE-STREAM", "literal '/v5/order/realtime'"),
    ("src/trader/adapters/bybit/recon_reads.py", "SCOPE-STREAM", "literal '/v5/order/history'"),
    ("src/trader/adapters/bybit/recon_reads.py", "SCOPE-STREAM", "literal '/v5/execution/list'"),
    (_FACE_LABEL, "SCOPE-LATER", "class BybitTradeFace"),
    (_FACE_LABEL, "SCOPE-TRADE", "defines submit_order"),
    (_FACE_LABEL, "SCOPE-TRADE", "defines cancel_order"),
    (_FACE_LABEL, "SCOPE-TRADE", "defines amend_order"),
    (_FACE_LABEL, "SCOPE-TRADE", "defines set_leverage"),
    (_FACE_LABEL, "SCOPE-TRADE", "defines set_margin_type"),
]
"""Task MV17's exact rows (the keyless trade face and its write table), written out literally."""


def test_the_only_scope_findings_of_the_package_are_the_origins_and_the_mv17_face() -> None:
    """Plan MV7: the settings.py SCOPE-URL rows; plan MV17: the trade face's exact rows. Anything
    else the scanner finds here (another write path, a private topic, a host, a network import)
    fails this test."""
    findings = []
    for path in python_files("src/trader/adapters/bybit"):
        findings += scan_scope_law(parse_source(path.read_bytes(), label_of(path)), label_of(path))
    # One row per distinct finding: a table literal (POST, a shared path) occurs on several rows.
    assert sorted({(finding.path, finding.rule, finding.detail) for finding in findings}) == sorted(
        [
            (SETTINGS_LABEL, "SCOPE-URL", "literal 'https://api.bybit.com'"),
            (SETTINGS_LABEL, "SCOPE-URL", "literal 'https://api.bytick.com'"),
            (SETTINGS_LABEL, "SCOPE-URL", "literal 'wss://stream.bybit.com'"),
            *_MV17_ROWS,
        ]
    )


def test_mv_grants_gain_exactly_the_origin_rows_and_the_mv17_rows() -> None:
    """Plan MV7 acceptance: "MV_GRANTS gains exactly the settings.py SCOPE-URL rows, pinned"; plan
    MV17 adds exactly the trade face's rows ("SCOPE-TRADE defines in trade_face.py; SCOPE-STREAM
    literals ...; exact rows, pinned"). A later task that grants this package a row adds it here."""
    rows = [grant for grant in MV_GRANTS if grant.path.startswith("src/trader/adapters/bybit/")]
    assert [(grant.path, grant.rule, grant.detail) for grant in rows] == [
        (SETTINGS_LABEL, "SCOPE-URL", "literal 'https://api.bybit.com'"),
        (SETTINGS_LABEL, "SCOPE-URL", "literal 'https://api.bytick.com'"),
        (SETTINGS_LABEL, "SCOPE-URL", "literal 'wss://stream.bybit.com'"),
        *_MV17_ROWS,
    ]
    assert all(MV_PLAN in grant.document and "MV7" in grant.document for grant in rows[:3])
    assert all(MV_PLAN in grant.document and "MV17" in grant.document for grant in rows[3:])


def test_the_package_never_imports_a_signer_a_vault_or_another_venue() -> None:
    forbidden = (
        "trader.adapters.binance",
        "trader.adapters.okx",
        "trader.adapters.kraken",
        "trader.adapters.base.transport.signing",
        "trader.adapters.base.transport.request_signer",
        "trader.adapters.base.transport.hmac_key",
        "trader.adapters.base.transport.secret",
        "trader.admin",
        "trader_safebox",
    )
    for path in sorted(PACKAGE.glob("*.py")):
        tree = ast.parse(path.read_bytes())
        modules = [
            node.module or "" for node in ast.walk(tree) if isinstance(node, ast.ImportFrom)
        ] + [
            alias.name
            for node in ast.walk(tree)
            if isinstance(node, ast.Import)
            for alias in node.names
        ]
        assert not [name for name in modules if name.startswith(forbidden)], path.name


# --- the fixtures -------------------------------------------------------------------------------


def test_every_fixture_is_named_in_the_readme_and_the_budget_holds() -> None:
    text = README.read_text(encoding="utf-8")
    files = sorted(path.name for path in DATA_DIR.iterdir() if path.suffix == ".json")
    assert len(files) == 36
    assert [name for name in files if f"`{name}`" not in text] == []
    assert sum((DATA_DIR / name).stat().st_size for name in files) <= 300_000
    assert {path.name for path in Path(DATA_DIR).iterdir()} == {*files, "README.md"}
