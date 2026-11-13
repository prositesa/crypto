"""P5 E0 / AMD5: no core write target; core builders are subsets of the sbox allow-list.

E8 filled the builder table: WRITE_TABLE equals exactly the 14 rows of PLAN 4.4 (4.1(d)) and
every row is a WRITE row of the gate allow-list (AMENDMENT 5 section 3). The table is read from
the source text (literal WriteRow calls), never by importing an endpoint or transport module.
The E0 negative source fixtures and strict allow-list reader stay as they were, and the three
existing read-only rows keep their identity.
"""

import ast
import json
from collections.abc import Mapping

import pytest

from tests.architecture.rules.exec_static import (
    READ_ENDPOINTS_FILE,
    REFUSED_ENDPOINT_NAMES,
    forbidden_path,
    scan_forbidden_endpoints,
)
from tests.architecture.rules.sources import label_of, parse_source, python_files, scan_text
from tests.conftest import PROJECT_ROOT


def allowlist_pairs(document: object) -> frozenset[tuple[str, str]]:
    """An unknown future allow-list shape is an error, never an empty permitted set."""
    rows = document.get("rows") if isinstance(document, dict) else document
    if not isinstance(rows, list):
        raise TypeError("allow-list rows must be a list")
    pairs = set()
    for row in rows:
        if (
            not isinstance(row, dict)
            or not isinstance(row.get("method"), str)
            or not isinstance(row.get("path"), str)
        ):
            raise TypeError("allow-list row needs literal method and path")
        method, path = row["method"], row["path"]
        if method not in {"GET", "POST", "PUT", "DELETE"} or not path.startswith("/"):
            raise ValueError("allow-list row has an unknown method or path")
        pairs.add((method, path))
    return frozenset(pairs)


def gate_pair_refused(method: str, path: str) -> bool:
    """Only the gate may hold the four Binance stream-session writes of P5 4.4.

    This does not exempt a core source literal, header, builder or egress log. The gate
    owns opening and keeping alive a listenKey; DELETE and copied/unknown paths stay shut.
    """
    stream_sessions = {
        ("POST", "/fapi/v1/listenKey"),
        ("PUT", "/fapi/v1/listenKey"),
        ("POST", "/dapi/v1/listenKey"),
        ("PUT", "/dapi/v1/listenKey"),
    }
    return (method, path) not in stream_sessions and forbidden_path(path, method=method)


_ROW_FIELDS = ("endpoint_id", "segment", "operation", "method", "path", "algo_params_verified")


def _literal(node: ast.expr) -> str:
    if not isinstance(node, ast.Constant) or not isinstance(node.value, str):
        raise TypeError("WRITE_TABLE needs literal method/path text")
    return node.value


def _builder_row(item: ast.expr) -> tuple[str | None, str, str]:
    """(endpoint id or None, method, path) of one literal pair or one literal WriteRow call."""
    if isinstance(item, ast.Tuple | ast.List):
        if len(item.elts) != len(("method", "path")):
            raise ValueError("WRITE_TABLE needs literal method/path pairs")
        return None, _literal(item.elts[0]), _literal(item.elts[1])
    if (
        not isinstance(item, ast.Call)
        or not isinstance(item.func, ast.Name)
        or item.func.id != "WriteRow"
        or any(isinstance(arg, ast.Starred) for arg in item.args)
        or any(keyword.arg not in _ROW_FIELDS for keyword in item.keywords)
        or len(item.args) > len(_ROW_FIELDS)
    ):
        raise ValueError("WRITE_TABLE needs literal method/path pairs or WriteRow calls")
    values: dict[str, ast.expr] = dict(zip(_ROW_FIELDS, item.args, strict=False))
    for keyword in item.keywords:
        if keyword.arg is None or keyword.arg in values:
            raise ValueError("WRITE_TABLE row repeats a field")
        values[keyword.arg] = keyword.value
    if not {"endpoint_id", "method", "path"} <= set(values):
        raise ValueError("WRITE_TABLE row needs a literal id, method and path")
    return _literal(values["endpoint_id"]), _literal(values["method"]), _literal(values["path"])


def core_builder_rows(tree: ast.Module) -> tuple[tuple[str | None, str, str], ...]:
    """Read only a literal WRITE_TABLE, without importing any endpoint or transport module."""
    declarations = [
        node
        for node in tree.body
        if isinstance(node, ast.Assign | ast.AnnAssign)
        and any(
            isinstance(target, ast.Name) and target.id == "WRITE_TABLE"
            for target in (node.targets if isinstance(node, ast.Assign) else [node.target])
        )
    ]
    if not declarations:
        return ()
    if len(declarations) != 1 or declarations[0].value is None:
        raise ValueError("WRITE_TABLE needs one literal declaration")
    value = declarations[0].value
    if not isinstance(value, ast.Tuple | ast.List):
        raise TypeError("WRITE_TABLE needs literal method/path pairs")
    return tuple(_builder_row(item) for item in value.elts)


def core_builder_pairs(tree: ast.Module) -> frozenset[tuple[str, str]]:
    """The (method, path) pairs of a literal WRITE_TABLE (literal pairs or WriteRow calls)."""
    rows = [{"method": method, "path": path} for _id, method, path in core_builder_rows(tree)]
    return allowlist_pairs(rows)


# PLAN 4.4, exact: USD-M and COIN-M order (POST, DELETE, PUT), algoOrder (POST, DELETE),
# leverage and marginType. The stream-session class is gate-only (AMENDMENT 5 E9).
PLAN_4_4_ROWS = frozenset(
    {
        ("BN-UM-ORDER-NEW", "POST", "/fapi/v1/order"),
        ("BN-UM-ORDER-CANCEL", "DELETE", "/fapi/v1/order"),
        ("BN-UM-ORDER-AMEND", "PUT", "/fapi/v1/order"),
        ("BN-UM-ALGO-NEW", "POST", "/fapi/v1/algoOrder"),
        ("BN-UM-ALGO-CANCEL", "DELETE", "/fapi/v1/algoOrder"),
        ("BN-UM-LEVERAGE", "POST", "/fapi/v1/leverage"),
        ("BN-UM-MARGIN-TYPE", "POST", "/fapi/v1/marginType"),
        ("BN-CM-ORDER-NEW", "POST", "/dapi/v1/order"),
        ("BN-CM-ORDER-CANCEL", "DELETE", "/dapi/v1/order"),
        ("BN-CM-ORDER-AMEND", "PUT", "/dapi/v1/order"),
        ("BN-CM-ALGO-NEW", "POST", "/dapi/v1/algoOrder"),
        ("BN-CM-ALGO-CANCEL", "DELETE", "/dapi/v1/algoOrder"),
        ("BN-CM-LEVERAGE", "POST", "/dapi/v1/leverage"),
        ("BN-CM-MARGIN-TYPE", "POST", "/dapi/v1/marginType"),
    }
)
TRADE_ENDPOINTS = "src/trader/adapters/binance/trade_endpoints.py"
# .cache/mv-design/PLAN.md MV17 and MV18, exact: the Bybit and OKX keyless write tables (each row
# is a WRITE row of that venue's SafeBox allow-list; no mode, asset, account, batch or cancel-all).
BYBIT_TRADE_ENDPOINTS = "src/trader/adapters/bybit/trade_endpoints.py"
OKX_TRADE_ENDPOINTS = "src/trader/adapters/okx/trade_endpoints.py"
MV17_ROWS = (
    ("BY-ORDER-CREATE", "POST", "/v5/order/create"),
    ("BY-ORDER-CREATE", "POST", "/v5/order/create"),
    ("BY-TRADING-STOP", "POST", "/v5/position/trading-stop"),
    ("BY-ORDER-CANCEL", "POST", "/v5/order/cancel"),
    ("BY-ORDER-CANCEL", "POST", "/v5/order/cancel"),
    ("BY-TRADING-STOP", "POST", "/v5/position/trading-stop"),
    ("BY-SET-LEVERAGE", "POST", "/v5/position/set-leverage"),
)
MV18_ROWS = (
    ("OK-ORDER", "POST", "/api/v5/trade/order"),
    ("OK-CANCEL", "POST", "/api/v5/trade/cancel-order"),
    ("OK-ALGO", "POST", "/api/v5/trade/order-algo"),
    ("OK-CANCEL-ALGOS", "POST", "/api/v5/trade/cancel-algos"),
    ("OK-SET-LEVERAGE", "POST", "/api/v5/account/set-leverage"),
)
MV_TABLES = {BYBIT_TRADE_ENDPOINTS: MV17_ROWS, OKX_TRADE_ENDPOINTS: MV18_ROWS}


def _source_tables() -> dict[str, tuple[tuple[str | None, str, str], ...]]:
    paths = python_files("src")
    assert paths
    return {
        label_of(path): core_builder_rows(parse_source(path.read_bytes(), label_of(path)))
        for path in paths
        if "WRITE_TABLE" in path.read_text(encoding="utf-8")
    }


def test_the_core_write_builder_table_equals_exactly_the_plan_4_4_rows() -> None:
    """PLAN 4.1(d). This replaces E0's empty-before-E8 pin; its original RED on PR20 (the E8
    WriteRow table, review 2026-10-29) is kept in the review evidence."""
    tables = {label: rows for label, rows in _source_tables().items() if rows}
    assert set(tables) == {TRADE_ENDPOINTS, *MV_TABLES}
    for label, expected in MV_TABLES.items():
        assert tables[label] == expected
    rows = tables[TRADE_ENDPOINTS]
    assert len(rows) == len(PLAN_4_4_ROWS)
    assert set(rows) == PLAN_4_4_ROWS
    tree = parse_source((PROJECT_ROOT / TRADE_ENDPOINTS).read_bytes(), TRADE_ENDPOINTS)
    stream = [
        node
        for node in tree.body
        if isinstance(node, ast.AnnAssign)
        and isinstance(node.target, ast.Name)
        and node.target.id == "STREAM_SESSION_TABLE"
    ]
    assert len(stream) == 1
    assert stream[0].value is not None
    assert ast.literal_eval(stream[0].value) == ()


@pytest.mark.parametrize(
    "source",
    [
        "WRITE_TABLE = (make('POST', '/fapi/v1/order'),)",
        "WRITE_TABLE = (WriteRow(*ROW),)",
        "WRITE_TABLE = (WriteRow(**ROW),)",
        "WRITE_TABLE = (WriteRow('X', S, O, method, '/fapi/v1/order'),)",
        "WRITE_TABLE = (WriteRow('X', S, O, 'POST'),)",
        "WRITE_TABLE = (WriteRow('X', S, O, 'POST', '/a', None, method='PUT'),)",
        "WRITE_TABLE = (WriteRow('X', S, O, 'POST', '/a', host='h'),)",
        "WRITE_TABLE = (('POST',),)",
        "WRITE_TABLE = ROWS",
    ],
)
def test_the_builder_table_reader_fails_closed_on_unknown_shapes(source: str) -> None:
    with pytest.raises((ValueError, TypeError), match="WRITE_TABLE"):
        core_builder_rows(parse_source(source, "fixture.py"))


def test_the_builder_table_reader_reads_keyword_write_rows() -> None:
    rows = core_builder_rows(
        parse_source(
            "WRITE_TABLE = (WriteRow('BN-X', S, O, path='/fapi/v1/order', method='POST'),)",
            "fixture.py",
        )
    )
    assert rows == (("BN-X", "POST", "/fapi/v1/order"),)


def test_core_transport_has_no_non_get_method_or_write_target() -> None:
    path = PROJECT_ROOT / "src/trader/adapters/base/transport/model.py"
    tree = parse_source(path.read_bytes(), label_of(path))
    method = next(
        node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == "HttpMethod"
    )
    values = {
        node.value.value
        for node in method.body
        if isinstance(node, ast.Assign) and isinstance(node.value, ast.Constant)
    }
    assert values == {"GET"}
    # AMD5: core write targets stay empty permanently; E7 never turns them on in core.
    for field in ast.walk(tree):
        if (
            isinstance(field, ast.AnnAssign)
            and isinstance(field.target, ast.Name)
            and field.target.id in {"write_targets", "stream_session_targets"}
        ):
            assert field.value is not None
            assert ast.literal_eval(field.value) in ({}, (), [])


@pytest.mark.parametrize(
    "path",
    [
        "/fapi/v1/batchOrders",
        "/dapi/v1/batchOrders",
        "/fapi/v1/allOpenOrders",
        "/fapi/v1/algoOpenOrders",
        "/fapi/v1/countdownCancelAll",
        "/fapi/v1/positionMargin",
        "/fapi/v1/positionSide/dual",
        "/fapi/v1/multiAssetsMargin",
        "/fapi/v1/listenKey",
        "/fapi/v1/order/test",
        "/sapi/v1/asset/transfer",
        "/sapi/v1/capital/withdraw/apply",
        "/api/v5/asset/transfer",
        "/v5/asset/transfer/inter-transfer",
        "/derivatives/api/v3/withdrawal",
        "/fapi/v1/%62atchOrders",
        "/api/v5/trade/close-position",
        "/v5/order/cancel-batch",
        "/derivatives/api/v3/cancelallorders",
        "/derivatives/api/v3/cancelallordersafter",
        "/api/v3/order",
        "/v5/user/create-api",
        "/api/v5/finance/savings/purchase-redempt",
    ],
)
def test_refused_endpoints_cannot_enter_a_source_builder(path: str) -> None:
    assert scan_text(
        scan_forbidden_endpoints, f"path = {path!r}", "src/trader/execution/dispatch.py"
    )


def test_folded_endpoint_and_a_non_docstring_bare_literal_are_refused() -> None:
    source = "prefix = '/sapi/' + 'v1/asset/transfer'\n'/fapi/v1/batchOrders'\n"
    findings = scan_text(scan_forbidden_endpoints, source, "src/trader/execution/dispatch.py")
    assert {row.line for row in findings} >= {1, 2}


@pytest.mark.parametrize(
    ("name", "path"),
    [
        ("POSITION_MODE", "/fapi/v1/positionSide/dual"),
        ("MULTI_ASSETS_MODE", "/fapi/v1/multiAssetsMargin"),
        ("API_RESTRICTIONS", "/sapi/v1/account/apiRestrictions"),
    ],
)
def test_existing_get_exceptions_require_the_exact_native_declaration(name: str, path: str) -> None:
    purpose = {
        "POSITION_MODE": "position_mode",
        "MULTI_ASSETS_MODE": "multi_assets_mode",
        "API_RESTRICTIONS": "api_restrictions",
    }[name]
    source = f"{name}: Final = _endpoint({purpose!r}, {path!r}, signed=True, weight=1)\n"
    assert scan_text(scan_forbidden_endpoints, source, READ_ENDPOINTS_FILE) == []
    assert scan_text(scan_forbidden_endpoints, source, "src/trader/adapters/binance/copied.py")
    assert scan_text(
        scan_forbidden_endpoints, source.replace("_endpoint(", "_write("), READ_ENDPOINTS_FILE
    )
    assert scan_text(
        scan_forbidden_endpoints,
        source.replace("signed=True", "method='POST'"),
        READ_ENDPOINTS_FILE,
    )


def test_allow_list_shapes_and_builder_membership_fail_closed() -> None:
    approved = allowlist_pairs({"rows": [{"method": "POST", "path": "/fapi/v1/order"}]})
    valid = core_builder_pairs(
        parse_source("WRITE_TABLE = (('POST', '/fapi/v1/order'),)", "fixture.py")
    )
    bulk = core_builder_pairs(
        parse_source("WRITE_TABLE = (('POST', '/fapi/v1/batchOrders'),)", "fixture.py")
    )
    assert valid <= approved
    assert not bulk <= approved
    assert any(forbidden_path(path, method=method) for method, path in bulk)
    malformed_documents: tuple[object, ...] = (
        {},
        {"rows": None},
        {"rows": [{}]},
        {"rows": [{"method": "POST", "path": 1}]},
    )
    for malformed in malformed_documents:
        with pytest.raises(TypeError, match="allow-list"):
            allowlist_pairs(malformed)


def test_the_real_tree_has_no_refused_executable_endpoint_literal() -> None:
    paths = python_files("src")
    assert paths
    findings = [
        row
        for path in paths
        for row in scan_forbidden_endpoints(
            parse_source(path.read_bytes(), label_of(path)), label_of(path)
        )
    ]
    assert findings == [], "\n".join(row.render() for row in findings)


def test_the_refused_bulk_names_are_pinned_without_a_grant() -> None:
    assert {
        "batchorders",
        "batch-orders",
        "batchorder",
        "allopenorders",
        "algoopenorders",
        "countdowncancelall",
        "positionmargin",
        "mass-cancel",
        "cancel-all",
        "cancel-all-after",
        "cancelallorders",
        "cancelallordersafter",
        "cancel-batch",
        "create-batch",
        "amend-batch",
        "close-position",
    } == REFUSED_ENDPOINT_NAMES


def test_every_gate_allow_list_file_is_checked_and_core_builders_are_subsets() -> None:
    directory = PROJECT_ROOT / "src/trader_safebox/data/allowlist"
    gate_files = sorted(directory.glob("*.json")) if directory.is_dir() else []
    approved = frozenset(
        pair
        for path in gate_files
        for pair in allowlist_pairs(json.loads(path.read_text(encoding="utf-8")))
    )
    assert not {(method, path) for method, path in approved if gate_pair_refused(method, path)}
    builders = frozenset(
        pair
        for path in python_files("src/trader")
        for pair in core_builder_pairs(parse_source(path.read_bytes(), label_of(path)))
    )
    # Not vacuous: the 14 PLAN 4.4 rows are 14 distinct (method, path) pairs; MV17 and MV18 add
    # their 4 and 5 distinct pairs.
    mv_pairs = {(method, path) for rows in MV_TABLES.values() for _id, method, path in rows}
    assert builders == {(method, path) for _id, method, path in PLAN_4_4_ROWS} | mv_pairs
    assert len(builders) == len(PLAN_4_4_ROWS) + 4 + 5
    assert builders <= approved
    # Row identity too: each builder row names a WRITE row of its venue's gate, same method/path.
    for label, venue_file in (
        (TRADE_ENDPOINTS, "binance.json"),
        (BYBIT_TRADE_ENDPOINTS, "bybit.json"),
        (OKX_TRADE_ENDPOINTS, "okx.json"),
    ):
        document = json.loads((directory / venue_file).read_text(encoding="utf-8"))
        gate_rows = {
            row["id"]: (row["kind"], row["method"], row["path"]) for row in document["rows"]
        }
        for endpoint_id, method, path in _source_tables()[label]:
            assert endpoint_id is not None
            assert gate_rows[endpoint_id] == ("WRITE", method, path)


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("POST", "/fapi/v1/listenKey"),
        ("PUT", "/fapi/v1/listenKey"),
        ("POST", "/dapi/v1/listenKey"),
        ("PUT", "/dapi/v1/listenKey"),
    ],
)
def test_only_gate_rows_may_open_or_keep_alive_a_binance_stream(method: str, path: str) -> None:
    assert not gate_pair_refused(method, path)
    assert forbidden_path(path, method=method)
    assert refused_log_rows([{"method": method, "path": path}]) == [0]
    assert gate_pair_refused("DELETE", path)
    assert gate_pair_refused(method, path + "/extra")
    assert (method, path + "/extra") not in allowlist_pairs(
        [
            {"method": method, "path": path},
        ]
    )


def refused_log_rows(rows: list[Mapping[str, object]]) -> list[int]:
    """Campaigns E6/E19 can apply this same assertion to their actual egress request logs."""
    refused = []
    for index, row in enumerate(rows):
        method, path = row.get("method"), row.get("path")
        if (
            not isinstance(method, str)
            or not isinstance(path, str)
            or forbidden_path(path, method=method)
        ):
            refused.append(index)
    return refused


def test_request_log_validation_distinguishes_the_permission_read_from_financial_writes() -> None:
    rows: list[Mapping[str, object]] = [
        {"method": "GET", "path": "/sapi/v1/account/apiRestrictions"},
        {"method": "POST", "path": "/sapi/v1/account/apiRestrictions"},
        {"method": "POST", "path": "/sapi/v1/asset/transfer"},
        {"method": "DELETE", "path": "/fapi/v1/batchOrders"},
        {"method": "POST", "path": "/fapi/v1/order"},
    ]
    assert refused_log_rows(rows) == [1, 2, 3]
