"""MV8's exact origin grants, independent imports and captured-data provenance."""

import ast
from pathlib import Path

from tests.architecture.rules.scope import scan_scope_law
from tests.architecture.rules.sources import label_of, parse_source, python_files
from tests.unit.adapters.okx.support import DATA

_TABLE = "src/trader/adapters/okx/trade_endpoints.py"
_FACE = "src/trader/adapters/okx/trade_face.py"


def test_okx_package_has_only_the_two_origins_and_the_mv18_face_findings() -> None:
    findings = [
        finding
        for path in python_files("src/trader/adapters/okx")
        for finding in scan_scope_law(
            parse_source(path.read_bytes(), label_of(path)), label_of(path)
        )
    ]
    # One row per distinct finding: the table literal POST occurs on every row.
    assert sorted({(item.path, item.rule, item.detail) for item in findings}) == sorted(
        [
            (
                "src/trader/adapters/okx/settings.py",
                "SCOPE-URL",
                "literal 'https://openapi.okx.com'",
            ),
            ("src/trader/adapters/okx/settings.py", "SCOPE-URL", "literal 'wss://ws.okx.com:443'"),
            (_TABLE, "SCOPE-STREAM", "literal 'POST'"),
            (_TABLE, "SCOPE-STREAM", "literal '/api/v5/trade/order'"),
            (_TABLE, "SCOPE-STREAM", "literal '/api/v5/trade/cancel-order'"),
            (_TABLE, "SCOPE-STREAM", "literal '/api/v5/trade/order-algo'"),
            (_TABLE, "SCOPE-STREAM", "literal '/api/v5/trade/cancel-algos'"),
            (_TABLE, "SCOPE-STREAM", "literal '/api/v5/account/set-leverage'"),
            (_FACE, "SCOPE-LATER", "class OkxTradeFace"),
            (_FACE, "SCOPE-TRADE", "defines submit_order"),
            (_FACE, "SCOPE-TRADE", "defines cancel_order"),
            (_FACE, "SCOPE-TRADE", "defines amend_order"),
            (_FACE, "SCOPE-TRADE", "defines set_leverage"),
            (_FACE, "SCOPE-TRADE", "defines set_margin_type"),
        ]
    )


def test_no_direct_credential_or_another_venue_dependency() -> None:
    package = Path(__file__).resolve().parents[4] / "src/trader/adapters/okx"
    forbidden = (
        "trader.adapters.binance",
        "trader.adapters.bybit",
        "trader.adapters.kraken",
        "trader.adapters.base.transport.signing",
        "trader.adapters.base.transport.request_signer",
        "trader.adapters.base.transport.hmac_key",
        "trader.admin",
        "trader_safebox",
    )
    for path in package.glob("*.py"):
        tree = ast.parse(path.read_bytes())
        imports = [node.module or "" for node in ast.walk(tree) if isinstance(node, ast.ImportFrom)]
        imports.extend(
            alias.name
            for node in ast.walk(tree)
            if isinstance(node, ast.Import)
            for alias in node.names
        )
        assert not any(name.startswith(forbidden) for name in imports), path.name


def test_every_recorded_fixture_is_documented_and_bounded() -> None:
    files = sorted(DATA.glob("*.json"))
    assert len(files) == 40
    assert sum(path.stat().st_size for path in files) <= 300_000
    readme = (DATA / "README.md").read_text(encoding="utf-8")
    assert all(f"`{path.name}`" in readme for path in files)
