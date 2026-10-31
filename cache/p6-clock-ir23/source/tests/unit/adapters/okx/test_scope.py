"""MV8's exact origin grants, independent imports and captured-data provenance."""

import ast
from pathlib import Path

from tests.architecture.rules.scope import scan_scope_law
from tests.architecture.rules.sources import label_of, parse_source, python_files
from tests.unit.adapters.okx.support import DATA


def test_okx_package_has_only_two_origin_scope_findings() -> None:
    findings = [
        finding
        for path in python_files("src/trader/adapters/okx")
        for finding in scan_scope_law(
            parse_source(path.read_bytes(), label_of(path)), label_of(path)
        )
    ]
    assert sorted((item.path, item.rule, item.detail) for item in findings) == [
        ("src/trader/adapters/okx/settings.py", "SCOPE-URL", "literal 'https://openapi.okx.com'"),
        ("src/trader/adapters/okx/settings.py", "SCOPE-URL", "literal 'wss://ws.okx.com:443'"),
    ]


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
