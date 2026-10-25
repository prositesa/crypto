"""Phase 2 scope law: this package can read and nothing else.

FORBIDDEN in Phase 2 (task law, AR-D-04): any code or constant that places, cancels or modifies an
order or changes an account setting, any listenKey or user-stream code, any secret handling of its
own. The live lock stays: nothing here may be able to send an order.

What these tests are, and are not. They are static tripwires plus a check of the public surface;
they prove that no write path, write method or stream name exists in the package source and that
the endpoint table equals the documented read list. They do not prove behaviour of a future
change; they make a careless one fail. The scanner is itself tested on bad snippets so that a
scanner that stopped finding things would be noticed.
"""

import ast
import importlib
import inspect
import pkgutil
from collections.abc import Iterator
from pathlib import Path
from types import MappingProxyType

import pytest

import trader.adapters.binance as binance_package
from tests.unit.binance_read import fixtures
from tests.unit.binance_read.rig import scripted_rig
from trader.adapters.base import (
    READ_METHODS,
    ExchangeAdapter,
    ReadOnlyAdapterView,
    prove_read_only,
    public_surface,
    write_names,
)
from trader.adapters.base.transport import HttpMethod
from trader.adapters.binance import BinanceAdapter
from trader.adapters.binance.budget import Lane
from trader.adapters.binance.endpoints import READ_ENDPOINTS, HostKind
from trader.adapters.binance.market_endpoints import MARKET_ENDPOINTS
from trader.adapters.binance.market_endpoints import MARKET_PATHS as MARKET_PATHS_OF_THE_MODULE

PACKAGE_DIRECTORY = Path(inspect.getfile(binance_package)).parent

# The complete list of paths Phase 2 may read (research/binance.md 4.2, typed here on purpose).
PHASE_2_PATHS = frozenset(
    {
        "/fapi/v1/time",  # BX-TIME-03
        "/fapi/v1/exchangeInfo",  # BX-FLT-01
        "/fapi/v1/ticker/bookTicker",  # BX section 4.2 (the live cross-check of the listing)
        "/fapi/v3/account",  # BX-ACC-07
        "/fapi/v3/balance",  # BX-ACC-07
        "/fapi/v3/positionRisk",  # BX-ACC-06
        "/fapi/v1/openOrders",  # BX-DC-06
        "/fapi/v1/openAlgoOrders",  # BX-ALG-11
        "/fapi/v1/accountConfig",  # BX-ACC-10
        "/fapi/v1/symbolConfig",  # BX-ACC-03
        "/fapi/v1/apiTradingStatus",  # BX-ACC-10 (trading locks, BX-DC-13)
        "/fapi/v1/positionSide/dual",  # BX-ACC-01 (GET only)
        "/fapi/v1/multiAssetsMargin",  # BX-ACC-02 (GET only)
        "/fapi/v1/commissionRate",  # BX-ACC-11
        "/sapi/v1/account/apiRestrictions",  # BX-SEC-05
        "/dapi/v1/positionRisk",  # BX-ACC-01, BX-DC-13 (COIN-M side flat; COIN_M host)
        "/dapi/v1/openOrders",  # BX-ACC-01, BX-DC-13 (COIN-M side flat; COIN_M host)
    }
)
# The complete list of PUBLIC market-data paths of Phase 3 (plan task T8, Appendix B), typed here on
# purpose and independently of the market table. Three of them are Phase 2 paths used again.
MARKET_PATHS = frozenset(
    {
        "/fapi/v1/time",  # BX-TIME-03 (also Phase 2)
        "/fapi/v1/exchangeInfo",  # BX-FLT-01 (also Phase 2)
        "/dapi/v1/exchangeInfo",  # COIN-M listing
        "/fapi/v1/depth",  # depth snapshot for the local book
        "/dapi/v1/depth",
        "/fapi/v1/klines",  # history bootstrap and the bar-close fallback
        "/dapi/v1/klines",
        "/fapi/v1/ticker/bookTicker",  # the 60 s reconcile (also Phase 2)
        "/dapi/v1/ticker/bookTicker",
        "/fapi/v1/premiumIndex",  # fallback when the mark heartbeat is dead
        "/dapi/v1/premiumIndex",
        "/dapi/v1/fundingRate",
        "/fapi/v1/tradingSchedule",  # TradFi sessions
    }
)
ALLOWED_PATHS = PHASE_2_PATHS | MARKET_PATHS
"""Every path the package source may name: the Phase 2 table and the Phase 3 market table."""
API_PREFIXES = ("/fapi/", "/sapi/", "/api/", "/dapi/", "/papi/", "/futures/", "/ws")
FORBIDDEN_METHOD_TEXTS = frozenset({"POST", "PUT", "DELETE", "PATCH"})
FORBIDDEN_NAME_PARTS = (
    "listenkey",
    "listen_key",
    "userdatastream",
    "user_data_stream",
    "countdowncancel",
    "newclientorderid",
    "neworderresptype",
    "reduceonly=",
)
# Paths that write or open streams, for the explicit list in the failure message of the scanner.
KNOWN_WRITE_PATHS = (
    "/fapi/v1/order",
    "/fapi/v1/order/test",
    "/fapi/v1/batchOrders",
    "/fapi/v1/algoOrder",
    "/fapi/v1/algoOpenOrders",
    "/fapi/v1/allOpenOrders",
    "/fapi/v1/leverage",
    "/fapi/v1/marginType",
    "/fapi/v1/positionMargin",
    "/fapi/v1/listenKey",
    "/fapi/v1/countdownCancelAll",
    "/fapi/v1/feeBurn",
    "/fapi/v1/stock/contract",
    "/sapi/v1/capital/withdraw/apply",
    "/sapi/v1/asset/transfer",
)

PROTOCOL_PUBLIC_NAMES = frozenset(READ_METHODS) | {"capabilities"}
EXTRA_PUBLIC_NAMES = frozenset(
    {
        "position_mode",
        "multi_assets_mode",
        "commission_rate",
        "clock_estimate",
        "budget_snapshots",
        "exchange_info_report",
        "read_diagnostics",
        "diagnostics",  # DiagnosticsSource: what the reads noticed, no request (F5)
        "coin_m_holdings",  # CoinMSource: the COIN-M side for BX-DC-13.coinm_flat (two GETs)
    }
)


def _docstring_ids(tree: ast.Module) -> set[int]:
    """Ids of string constants that are prose: docstrings and attribute docstrings."""
    return {
        id(node.value)
        for node in ast.walk(tree)
        if isinstance(node, ast.Expr)
        and isinstance(node.value, ast.Constant)
        and isinstance(node.value.value, str)
    }


def _constant_findings(text: str) -> list[str]:
    findings: list[str] = []
    if text.startswith(API_PREFIXES) and text not in ALLOWED_PATHS:
        findings.append(f"path {text}")
    if text in FORBIDDEN_METHOD_TEXTS:
        findings.append(f"method {text}")
    if any(part in text.lower() for part in FORBIDDEN_NAME_PARTS):
        findings.append(f"text {text[:40]}")
    return findings


def _attribute_findings(node: ast.Attribute) -> list[str]:
    findings: list[str] = []
    is_http_method = isinstance(node.value, ast.Name) and node.value.id == "HttpMethod"
    if is_http_method and node.attr != "GET":
        findings.append(f"HttpMethod.{node.attr}")
    if any(part in node.attr.lower() for part in FORBIDDEN_NAME_PARTS):
        findings.append(f"attribute {node.attr}")
    return findings


def scan_source(source: str) -> list[str]:
    """Findings of the scope tripwire for one source text (empty means clean).

    Docstrings are prose and may name anything (this package's own docstrings explain what it
    does not do); every other string, name and attribute is checked.
    """
    findings: list[str] = []
    tree = ast.parse(source)
    prose = _docstring_ids(tree)
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            if id(node) not in prose:
                findings += _constant_findings(node.value)
        elif isinstance(node, ast.Attribute):
            findings += _attribute_findings(node)
        elif isinstance(node, ast.Name | ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
            name = node.id if isinstance(node, ast.Name) else node.name
            if any(part in name.lower() for part in FORBIDDEN_NAME_PARTS):
                findings.append(f"name {name}")
    return findings


def package_files() -> Iterator[Path]:
    """Every source file of the Binance package."""
    yield from sorted(PACKAGE_DIRECTORY.glob("*.py"))


def test_the_package_source_is_found() -> None:
    names = {path.name for path in package_files()}
    assert {"adapter.py", "endpoints.py", "client.py", "budget.py"} <= names


@pytest.mark.parametrize("path", list(package_files()), ids=lambda p: p.name)
def test_no_file_of_the_package_names_a_write_path_method_or_stream(path: Path) -> None:
    assert scan_source(path.read_text(encoding="utf-8")) == []


# --- the scanner can fail -----------------------------------------------------------------------


@pytest.mark.parametrize(
    "snippet",
    [
        'PATH = "/fapi/v1/order"',
        'PATH = "/fapi/v1/algoOrder"',
        'PATH = "/fapi/v1/leverage"',
        'PATH = "/fapi/v1/listenKey"',
        'PATH = "/sapi/v1/capital/withdraw/apply"',
        'PATH = "/ws/abc"',
        'METHOD = "POST"',
        'METHOD = "DELETE"',
        "request = HttpRequest(method=HttpMethod.POST)",
        "request = HttpRequest(method=HttpMethod.DELETE)",
        "def listen_key(): ...",
        "async def keepalive_listenKey(): ...",
        "client.countdownCancelAll()",
        'param = "newClientOrderId"',
    ],
)
def test_the_scanner_flags_a_bad_snippet(snippet: str) -> None:
    assert scan_source(snippet) != []


@pytest.mark.parametrize("path", sorted(KNOWN_WRITE_PATHS))
def test_every_known_write_path_is_flagged(path: str) -> None:
    assert scan_source(f'P = "{path}"') != []


@pytest.mark.parametrize("path", sorted(ALLOWED_PATHS))
def test_the_documented_read_paths_are_not_flagged(path: str) -> None:
    assert scan_source(f'P = "{path}"') == []


def test_the_scanner_is_not_fooled_by_the_http_method_get() -> None:
    assert scan_source("request = HttpRequest(method=HttpMethod.GET)") == []


# --- the endpoint table -------------------------------------------------------------------------


def test_the_endpoint_table_is_exactly_the_documented_read_list() -> None:
    assert {endpoint.path for endpoint in READ_ENDPOINTS.values()} == PHASE_2_PATHS
    assert len(READ_ENDPOINTS) == len(PHASE_2_PATHS) == 17  # the Phase 2 table is unchanged


def test_the_market_table_is_exactly_the_documented_market_list() -> None:
    """Phase 3 (T8): the market table names these paths and no other (weights: their own tests)."""
    assert {endpoint.path for endpoint in MARKET_ENDPOINTS.values()} == MARKET_PATHS
    assert MARKET_PATHS_OF_THE_MODULE == MARKET_PATHS
    assert {path for path in MARKET_PATHS if path not in PHASE_2_PATHS} == {
        "/dapi/v1/exchangeInfo",
        "/fapi/v1/depth",
        "/dapi/v1/depth",
        "/fapi/v1/klines",
        "/dapi/v1/klines",
        "/dapi/v1/ticker/bookTicker",
        "/fapi/v1/premiumIndex",
        "/dapi/v1/premiumIndex",
        "/dapi/v1/fundingRate",
        "/fapi/v1/tradingSchedule",
    }


@pytest.mark.parametrize(
    "word",
    [
        "historicalTrades",
        "aggTrades",
        "/trades",
        "forceOrders",
        "allForceOrders",
        "/futures/data",
        "listenKey",
    ],
)
def test_no_market_path_is_a_trade_tape_a_liquidation_feed_or_a_futures_data_series(
    word: str,
) -> None:
    """Decision D19: out of Phase 3 (historicalTrades costs 200 weight even when it fails)."""
    assert not [path for path in MARKET_PATHS if word in path]
    assert not [endpoint for endpoint in MARKET_ENDPOINTS.values() if word in endpoint.path]


def test_every_market_row_is_an_unsigned_public_get_of_the_data_lane_or_a_shared_row() -> None:
    for endpoint in MARKET_ENDPOINTS.values():
        assert not endpoint.signed, endpoint.name
        assert endpoint.host in {HostKind.FUTURES, HostKind.COIN_M}, endpoint.name
        if endpoint.name not in READ_ENDPOINTS:
            assert endpoint.lane is Lane.DATA, endpoint.name


def test_the_endpoint_table_cannot_be_changed_at_run_time() -> None:
    assert isinstance(READ_ENDPOINTS, MappingProxyType)
    with pytest.raises(TypeError):
        READ_ENDPOINTS["x"] = next(iter(READ_ENDPOINTS.values()))  # type: ignore[index]


def test_every_weight_is_the_documented_one() -> None:
    for endpoint in READ_ENDPOINTS.values():
        with_symbol, without_symbol = fixtures.DOCUMENTED_WEIGHTS[endpoint.path]
        assert endpoint.weight(symbol_given=True) == with_symbol, endpoint.name
        assert endpoint.weight(symbol_given=False) == without_symbol, endpoint.name


def test_only_the_api_restrictions_row_lives_on_the_spot_host() -> None:
    spot = [e.path for e in READ_ENDPOINTS.values() if e.host is HostKind.SPOT]
    assert spot == ["/sapi/v1/account/apiRestrictions"]


def test_the_public_paths_are_unsigned_and_everything_else_is_signed() -> None:
    unsigned = {e.path for e in READ_ENDPOINTS.values() if not e.signed}
    assert unsigned == {"/fapi/v1/time", "/fapi/v1/exchangeInfo", "/fapi/v1/ticker/bookTicker"}


def test_only_the_book_ticker_weight_header_is_distrusted() -> None:
    """BX-RL-02: the exchange calls the used-weight header of ``bookTicker`` inaccurate."""
    distrusted = {e.path for e in READ_ENDPOINTS.values() if not e.weight_header_reliable}
    assert distrusted == {"/fapi/v1/ticker/bookTicker"}


def test_every_row_names_its_source_and_evidence() -> None:
    for endpoint in READ_ENDPOINTS.values():
        assert endpoint.source
        assert endpoint.evidence.value in {"V", "CONN", "RV"}
    rv = {e.path for e in READ_ENDPOINTS.values() if e.evidence.value == "RV"}
    assert "/fapi/v1/openAlgoOrders" in rv  # response shape not documented (BX-ALG-11)
    assert "/fapi/v1/commissionRate" in rv  # keys not documented (BX-ACC-11)
    assert "/sapi/v1/account/apiRestrictions" in rv  # callable by a futures key? (BX-PROBE-15)
    assert "/dapi/v1/openOrders" in rv  # an omitted symbol means every symbol: implied, not stated


def test_the_transport_can_only_send_get() -> None:
    assert [member.value for member in HttpMethod] == ["GET"]


# --- the public surface -------------------------------------------------------------------------


def test_the_adapter_surface_is_the_protocol_plus_the_named_extras_and_nothing_else() -> None:
    assert set(public_surface(BinanceAdapter)) == PROTOCOL_PUBLIC_NAMES | EXTRA_PUBLIC_NAMES


INDEPENDENT_WRITE_PARTS = (
    "place", "cancel", "modify", "amend", "withdraw", "transfer", "listen", "submit", "send",
    "post", "put", "delete", "create", "update", "leverage", "subscribe",
)  # fmt: skip
INDEPENDENT_WRITE_PREFIXES = (
    "set_",
    "change_",
    "enable_",
    "disable_",
    "adjust_",
    "close_",
    "write_",
)


def independent_write_hits(names: tuple[str, ...] | list[str]) -> list[str]:
    """Write-looking names by this file's own rule (not the guard's), for a second opinion."""
    return sorted(
        name
        for name in names
        if any(part in name.lower() for part in INDEPENDENT_WRITE_PARTS)
        or name.lower().startswith(INDEPENDENT_WRITE_PREFIXES)
    )


def test_the_adapter_has_no_write_name() -> None:
    surface = public_surface(BinanceAdapter)
    assert not write_names(surface)
    assert independent_write_hits(surface) == []


def test_the_independent_matcher_can_fail() -> None:
    assert independent_write_hits(["place_order", "set_leverage", "positions", "open_orders"]) == [
        "place_order",
        "set_leverage",
    ]


def test_the_read_only_guard_accepts_the_adapter_class_and_an_instance() -> None:
    proof = prove_read_only(BinanceAdapter)
    assert proof.public_names == public_surface(BinanceAdapter)


def test_a_read_only_view_of_the_adapter_exposes_only_the_protocol() -> None:
    adapter = scripted_rig().adapter(signed=False)
    assert isinstance(adapter, ExchangeAdapter)
    view = ReadOnlyAdapterView(adapter)
    assert not set(public_surface(view)) & {"position_mode", "commission_rate", "budget_snapshots"}


def test_no_class_that_does_io_has_a_write_name() -> None:
    """Every class of the package with a coroutine method (the ones that can touch the network)."""
    checked: list[str] = []
    for info in pkgutil.walk_packages(binance_package.__path__, prefix="trader.adapters.binance."):
        module = importlib.import_module(info.name)
        for _, cls in inspect.getmembers(module, inspect.isclass):
            does_io = any(
                inspect.iscoroutinefunction(member)
                for _, member in inspect.getmembers(cls, inspect.isfunction)
            )
            if cls.__module__ == module.__name__ and does_io:
                surface = public_surface(cls)
                assert not write_names(surface), cls.__qualname__
                assert independent_write_hits(surface) == [], cls.__qualname__
                checked.append(cls.__qualname__)
    assert {"BinanceAdapter", "BinanceMarketClient", "ReadClient", "_TimeProbe"} <= set(checked)


# --- imports and output: the package can neither reach a secret nor print one -------------------

ALLOWED_IMPORT_ROOTS = frozenset(
    {
        "collections",
        "dataclasses",
        "decimal",
        "enum",
        "json",
        "pathlib",
        "pydantic",
        "re",
        "types",
        "typing",
        "trader",
        "trader_domain",
    }
)
"""Everything the package may import. No network library (the transport seam does I/O), no
credential library (the signer and the Vault do), no environment, process or logging module."""


def imported_roots(source: str) -> set[str]:
    """The top-level module of every import in ``source``."""
    roots: set[str] = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            roots.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module is not None and node.level == 0:
            roots.add(node.module.split(".")[0])
    return roots


def allowed_import_roots_for_source(path: Path, source: str) -> frozenset[str]:
    """One explicit client import for hashing an already-bounded response body.

    The original global list stays unchanged. No other path or hashlib import
    form receives this source-specific grant; unrelated forbidden roots remain
    forbidden even next to the permitted digest import.
    """
    if path != PACKAGE_DIRECTORY / "client.py":
        return ALLOWED_IMPORT_ROOTS
    hash_imports = [
        node
        for node in ast.walk(ast.parse(source))
        if (
            isinstance(node, ast.Import)
            and any(alias.name.split(".")[0] == "hashlib" for alias in node.names)
        )
        or (
            isinstance(node, ast.ImportFrom)
            and node.module is not None
            and node.module.split(".")[0] == "hashlib"
        )
    ]
    match hash_imports:
        case [
            ast.ImportFrom(module="hashlib", level=0, names=[ast.alias(name="sha256", asname=None)])
        ]:
            return ALLOWED_IMPORT_ROOTS | {"hashlib"}
    return ALLOWED_IMPORT_ROOTS


def printed_calls(source: str) -> list[str]:
    """Calls to ``print``, ``open``, ``input`` or ``eval``-like built-ins in ``source``."""
    banned = {"print", "open", "input", "eval", "exec", "compile", "breakpoint", "__import__"}
    return [
        node.func.id
        for node in ast.walk(ast.parse(source))
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in banned
    ]


@pytest.mark.parametrize("path", list(package_files()), ids=lambda p: p.name)
def test_the_package_imports_nothing_outside_its_allow_list(path: Path) -> None:
    source = path.read_text(encoding="utf-8")
    assert imported_roots(source) <= allowed_import_roots_for_source(path, source)


@pytest.mark.parametrize("path", list(package_files()), ids=lambda p: p.name)
def test_the_package_never_prints_opens_a_file_or_evaluates_text(path: Path) -> None:
    assert printed_calls(path.read_text(encoding="utf-8")) == []


@pytest.mark.parametrize(
    ("snippet", "root"),
    [
        ("import logging", "logging"),
        ("import os", "os"),
        ("import ssl", "ssl"),
        ("from socket import socket", "socket"),
        ("import subprocess", "subprocess"),
        ("from cryptography.hazmat import primitives", "cryptography"),
        ("import win32cred", "win32cred"),
        ("import getpass", "getpass"),
        ("from http.client import HTTPSConnection", "http"),
        ("import httpx2", "httpx2"),
    ],
)
def test_the_import_check_can_fail(snippet: str, root: str) -> None:
    assert root in imported_roots(snippet)
    assert not imported_roots(snippet) <= ALLOWED_IMPORT_ROOTS


@pytest.mark.parametrize("snippet", ["print(1)", "open('x')", "eval('1')", "input()"])
def test_the_call_check_can_fail(snippet: str) -> None:
    assert printed_calls(snippet) != []


@pytest.mark.parametrize(
    "snippet",
    ["from hashlib import sha256", "from hashlib import sha256\nfrom json import loads"],
)
def test_only_the_exact_client_digest_import_gets_the_one_root_grant(snippet: str) -> None:
    allowed = allowed_import_roots_for_source(PACKAGE_DIRECTORY / "client.py", snippet)
    assert allowed == ALLOWED_IMPORT_ROOTS | {"hashlib"}
    assert imported_roots(snippet) <= allowed


@pytest.mark.parametrize(
    "snippet",
    [
        "from hashlib import sha256 as digest",
        "from hashlib import sha256 as sha256",
        "import hashlib",
        "import hashlib as digest",
        "from hashlib import *",
        "import hashlib._hashlib",
        "from hashlib._hashlib import sha256",
        "from hashlib import sha512",
        "from hashlib import sha256, sha512",
        "from hashlib import sha256, sha256",
        "from hashlib import sha256\nfrom hashlib import sha256",
        "from hashlib import sha256\nimport hashlib",
    ],
)
def test_the_digest_grant_rejects_every_wider_import_form(snippet: str) -> None:
    allowed = allowed_import_roots_for_source(PACKAGE_DIRECTORY / "client.py", snippet)
    assert allowed == ALLOWED_IMPORT_ROOTS
    assert "hashlib" in imported_roots(snippet)
    assert not imported_roots(snippet) <= allowed


@pytest.mark.parametrize("relative", ["adapter.py", "nested/client.py"])
def test_the_digest_grant_is_not_a_package_or_basename_exception(relative: str) -> None:
    snippet = "from hashlib import sha256"
    allowed = allowed_import_roots_for_source(PACKAGE_DIRECTORY / relative, snippet)
    assert allowed == ALLOWED_IMPORT_ROOTS
    assert not imported_roots(snippet) <= allowed


def test_the_exact_digest_grant_does_not_hide_an_unrelated_forbidden_import() -> None:
    snippet = "from hashlib import sha256\nimport os"
    allowed = allowed_import_roots_for_source(PACKAGE_DIRECTORY / "client.py", snippet)
    assert allowed == ALLOWED_IMPORT_ROOTS | {"hashlib"}
    assert imported_roots(snippet) - allowed == {"os"}
    assert not imported_roots(snippet) <= allowed


def test_the_actual_client_uses_the_one_exact_digest_grant_and_no_other_root() -> None:
    path = PACKAGE_DIRECTORY / "client.py"
    source = path.read_text(encoding="utf-8")
    assert "hashlib" not in ALLOWED_IMPORT_ROOTS
    assert imported_roots(source) - ALLOWED_IMPORT_ROOTS == {"hashlib"}
    allowed = allowed_import_roots_for_source(path, source)
    assert allowed == ALLOWED_IMPORT_ROOTS | {"hashlib"}
    assert imported_roots(source) <= allowed
