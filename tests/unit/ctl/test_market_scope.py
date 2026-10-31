"""The scope of the ``market`` group: what it may name, import and share (Phase 3, task T16).

The scope law (tests/architecture/rules/scope.py) finds every network literal, every write verb and
every private-side name in ``src``. Phase 3 grants three findings and nothing else: the one module
that imports ``websockets`` and the two production stream hosts of the market composition root.
These tests pin that table exactly, prove that a copy of a stream host anywhere else is a finding
that no grant covers, and read the five market modules as source: no Vault, no environment, no
sleeping outside the one waiter, no state shared with the ``exchange`` commands.
MV7's Bybit and MV8's OKX exact existing stream grants are accounted for separately;
Phase 3's table is fixed.
"""

import ast
from pathlib import Path
from typing import Final

import pytest

from tests.architecture.rules.scope import (
    PHASE_2_GRANTS,
    PHASE_3_GRANTS,
    apply_grants,
    scan_scope_law,
)
from tests.architecture.rules.scope_mv import MV_GRANTS
from tests.architecture.rules.scope_sb import SB_GRANTS
from tests.architecture.rules.sources import Violation
from trader.admin.ctl import (
    market,
    market_args,
    market_checks,
    market_history,
    market_observe,
    market_plan,
    market_real_wiring,
    market_render,
    market_render_history,
    market_render_observe,
    market_wiring,
)

CTL_DIRECTORY: Final = Path(market.__file__).resolve().parent
SRC_ROOT: Final = CTL_DIRECTORY.parents[2]
ROOT_REAL_WIRING: Final = "src/trader/admin/ctl/market_real_wiring.py"
WS_TRANSPORT: Final = "src/trader/adapters/base/transport/ws_transport.py"
MARKET_MODULES: Final = {
    "market": market,
    "market_args": market_args,
    "market_checks": market_checks,
    "market_history": market_history,
    "market_observe": market_observe,
    "market_plan": market_plan,
    "market_render": market_render,
    "market_render_history": market_render_history,
    "market_render_observe": market_render_observe,
    "market_wiring": market_wiring,
    "market_real_wiring": market_real_wiring,
}
PURE_MARKET_MODULES: Final = tuple(name for name in MARKET_MODULES if name != "market_real_wiring")
FSTREAM_LITERAL: Final = "literal 'wss://fstream.binance.com'"
DSTREAM_LITERAL: Final = "literal 'wss://dstream.binance.com'"
BYBIT_SETTINGS: Final = "src/trader/adapters/bybit/settings.py"
BYBIT_STREAM_LITERAL: Final = "literal 'wss://stream.bybit.com'"
BYBIT_STREAM_GRANTS: Final = tuple(
    grant
    for grant in MV_GRANTS
    if (grant.path, grant.rule, grant.detail) == (BYBIT_SETTINGS, "SCOPE-URL", BYBIT_STREAM_LITERAL)
)
OKX_SETTINGS: Final = "src/trader/adapters/okx/settings.py"
OKX_STREAM_LITERAL: Final = "literal 'wss://ws.okx.com:443'"
OKX_STREAM_GRANTS: Final = tuple(
    grant
    for grant in MV_GRANTS
    if (grant.path, grant.rule, grant.detail) == (OKX_SETTINGS, "SCOPE-URL", OKX_STREAM_LITERAL)
)
SBOX_WEBSOCK: Final = "src/trader_safebox/gate/websock.py"
SBOX_STREAM_LITERAL: Final = "literal 'wss://\\x00\\x00'"
# SI5 (si-design 4.4): the safe box owns the private user streams and builds their wss URL from
# its egress hosts; this exact SB grant (tests/architecture/rules/scope_sb.py) is not a market one.
SBOX_STREAM_GRANTS: Final = tuple(
    grant
    for grant in SB_GRANTS
    if (grant.path, grant.rule, grant.detail) == (SBOX_WEBSOCK, "SCOPE-URL", SBOX_STREAM_LITERAL)
)
PUBLIC_ADAPTER_STREAM_GRANTS: Final = BYBIT_STREAM_GRANTS + OKX_STREAM_GRANTS + SBOX_STREAM_GRANTS


def source_of(name: str) -> str:
    return (CTL_DIRECTORY / f"{name}.py").read_text(encoding="utf-8")


def imported(name: str) -> set[str]:
    names: set[str] = set()
    for node in ast.walk(ast.parse(source_of(name))):
        if isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module is not None:
            names.add(node.module)
            names.update(f"{node.module}.{alias.name}" for alias in node.names)
    return names


# --- the grants -----------------------------------------------------------------------------------


def test_phase_3_grants_are_exactly_the_websocket_module_and_the_two_stream_hosts() -> None:
    rows = {(grant.path, grant.rule, grant.detail) for grant in PHASE_3_GRANTS}
    assert rows == {
        (WS_TRANSPORT, "SCOPE-NET", "imports websockets"),
        (ROOT_REAL_WIRING, "SCOPE-URL", FSTREAM_LITERAL),
        (ROOT_REAL_WIRING, "SCOPE-URL", DSTREAM_LITERAL),
    }
    assert len(PHASE_3_GRANTS) == 3


def test_the_url_grants_name_the_market_composition_root_and_a_document() -> None:
    for grant in PHASE_3_GRANTS:
        if grant.rule == "SCOPE-URL":
            assert grant.path == ROOT_REAL_WIRING
            assert "BX-ENV-01" in grant.document
            assert "AR-P-03" in grant.document
            assert "composition root" in grant.reason


def test_a_network_grant_exists_only_for_the_one_websocket_module() -> None:
    assert {g.path for g in PHASE_3_GRANTS if g.rule == "SCOPE-NET"} == {WS_TRANSPORT}


def test_no_phase_3_grant_is_a_restricted_rule() -> None:
    assert {g.rule for g in PHASE_3_GRANTS} == {"SCOPE-NET", "SCOPE-URL"}
    assert not {g.rule for g in PHASE_3_GRANTS} & {"SCOPE-TRADE", "SCOPE-CRED", "SCOPE-PROC"}
    assert not {g.rule for g in PHASE_3_GRANTS} & {"SCOPE-LATER", "SCOPE-STREAM"}


# --- the literals ---------------------------------------------------------------------------------


def findings_in_src() -> list[Violation]:
    found: list[Violation] = []
    for path in sorted(SRC_ROOT.rglob("*.py")):
        label = path.relative_to(SRC_ROOT.parent).as_posix()
        found += scan_scope_law(ast.parse(path.read_bytes(), filename=str(path)), label)
    return found


def test_the_two_stream_hosts_are_written_once_each_and_in_one_file() -> None:
    streams = [
        finding
        for finding in findings_in_src()
        if "wss://" in finding.detail or "ws://" in finding.detail
    ]
    assert len(BYBIT_STREAM_GRANTS) == 1
    assert [
        (finding.path, finding.detail)
        for finding in streams
        if BYBIT_STREAM_GRANTS[0].matches(finding)
    ] == [(BYBIT_SETTINGS, BYBIT_STREAM_LITERAL)]
    assert len(OKX_STREAM_GRANTS) == 1
    assert [
        (finding.path, finding.detail)
        for finding in streams
        if OKX_STREAM_GRANTS[0].matches(finding)
    ] == [(OKX_SETTINGS, OKX_STREAM_LITERAL)]
    assert len(SBOX_STREAM_GRANTS) == 1
    assert [
        (finding.path, finding.detail)
        for finding in streams
        if SBOX_STREAM_GRANTS[0].matches(finding)
    ] == [(SBOX_WEBSOCK, SBOX_STREAM_LITERAL)]
    wss = [
        (finding.path, finding.detail)
        for finding in apply_grants(streams, PUBLIC_ADAPTER_STREAM_GRANTS)
    ]
    assert sorted(wss) == [(ROOT_REAL_WIRING, DSTREAM_LITERAL), (ROOT_REAL_WIRING, FSTREAM_LITERAL)]
    text = source_of("market_real_wiring")
    assert text.count('"wss://fstream.binance.com"') == 1
    assert text.count('"wss://dstream.binance.com"') == 1


def test_no_other_module_of_src_holds_a_stream_host_or_a_rest_host_of_the_market_group() -> None:
    other_streams = [
        finding
        for finding in findings_in_src()
        if finding.path != ROOT_REAL_WIRING
        and ("wss://" in finding.detail or "ws://" in finding.detail)
    ]
    assert apply_grants(other_streams, PUBLIC_ADAPTER_STREAM_GRANTS) == []


@pytest.mark.parametrize(
    "label",
    [
        ROOT_REAL_WIRING,
        "src/trader/admin/ctl/market_wiring.py",
        "src/trader/adapters/bybit/market_client.py",
        "src/trader/adapters/bybit/nested/settings.py",
        "src/trader/adapters/okx/settings.py",
    ],
)
def test_a_copy_of_the_bybit_stream_origin_outside_its_exact_grant_is_refused(label: str) -> None:
    found = scan_scope_law(ast.parse('HOST = "wss://stream.bybit.com"\n'), label)
    assert [finding.rule for finding in found] == ["SCOPE-URL"]
    assert apply_grants(found, PHASE_2_GRANTS + PHASE_3_GRANTS + MV_GRANTS) == found


@pytest.mark.parametrize(
    "literal",
    [
        "wss://fstream.binance.com",
        "wss://dstream.binance.com",
        "wss://other.bybit.com",
        "wss://stream.bybit.com/private",
    ],
)
def test_another_stream_origin_in_bybit_settings_is_not_covered(literal: str) -> None:
    found = scan_scope_law(ast.parse(f'HOST = "{literal}"\n'), BYBIT_SETTINGS)
    expected_rules = ["SCOPE-URL"]
    if literal == "wss://stream.bybit.com/private":
        expected_rules = ["SCOPE-STREAM", "SCOPE-URL"]
    assert [finding.rule for finding in found] == expected_rules
    assert apply_grants(found, PHASE_2_GRANTS + PHASE_3_GRANTS + MV_GRANTS) == found


@pytest.mark.parametrize(
    "label",
    [
        ROOT_REAL_WIRING,
        "src/trader/admin/ctl/market_wiring.py",
        "src/trader/adapters/okx/market_client.py",
        "src/trader/adapters/okx/nested/settings.py",
        BYBIT_SETTINGS,
    ],
)
def test_a_copy_of_the_okx_stream_origin_outside_its_exact_grant_is_refused(label: str) -> None:
    found = scan_scope_law(ast.parse('HOST = "wss://ws.okx.com:443"\n'), label)
    assert [finding.rule for finding in found] == ["SCOPE-URL"]
    assert apply_grants(found, PHASE_2_GRANTS + PHASE_3_GRANTS + MV_GRANTS) == found


@pytest.mark.parametrize(
    "literal",
    [
        "wss://fstream.binance.com",
        "wss://dstream.binance.com",
        "wss://stream.bybit.com",
        "wss://other.okx.com:443",
        "wss://ws.okx.com",
        "wss://ws.okx.com:8443",
        "wss://ws.okx.com:443/private",
    ],
)
def test_another_stream_origin_in_okx_settings_is_not_covered(literal: str) -> None:
    found = scan_scope_law(ast.parse(f'HOST = "{literal}"\n'), OKX_SETTINGS)
    expected_rules = ["SCOPE-URL"]
    if literal == "wss://ws.okx.com:443/private":
        expected_rules = ["SCOPE-STREAM", "SCOPE-URL"]
    assert [finding.rule for finding in found] == expected_rules
    assert apply_grants(found, PHASE_2_GRANTS + PHASE_3_GRANTS + MV_GRANTS) == found


@pytest.mark.parametrize("literal", ["wss://fstream.binance.com", "wss://dstream.binance.com"])
@pytest.mark.parametrize("name", [*PURE_MARKET_MODULES, "entry", "exchange", "real_wiring"])
def test_a_copy_of_a_stream_host_in_another_ctl_module_is_a_finding_no_grant_covers(
    literal: str, name: str
) -> None:
    label = f"src/trader/admin/ctl/{name}.py"
    tree = ast.parse(f'HOST = "{literal}"\n')
    found = scan_scope_law(tree, label)
    assert [finding.rule for finding in found] == ["SCOPE-URL"]
    assert apply_grants(found, PHASE_2_GRANTS + PHASE_3_GRANTS) == found


def test_the_literal_in_the_composition_root_is_covered_and_a_third_host_is_not() -> None:
    tree = ast.parse('A = "wss://fstream.binance.com"\nB = "wss://dstream.binance.com"\n')
    covered = scan_scope_law(tree, ROOT_REAL_WIRING)
    assert apply_grants(covered, PHASE_3_GRANTS) == []
    tree = ast.parse('C = "wss://stream.binance.com"\n')
    other = scan_scope_law(tree, ROOT_REAL_WIRING)
    assert apply_grants(other, PHASE_2_GRANTS + PHASE_3_GRANTS) == other


# --- the sources ----------------------------------------------------------------------------------


@pytest.mark.parametrize("name", MARKET_MODULES)
def test_every_market_module_names_its_owner_document_and_its_phase(name: str) -> None:
    doc = ast.get_docstring(ast.parse(source_of(name)))
    assert doc
    assert "Owner document:" in doc
    assert "Filled in: Phase 3" in doc


@pytest.mark.parametrize("name", MARKET_MODULES)
def test_a_market_module_reads_no_environment_prints_nothing_and_asks_nothing(name: str) -> None:
    text = source_of(name)
    assert imported(name).isdisjoint({"os", "getpass", "subprocess", "sys", "winreg"})
    for word in ("environ", "getenv", "print(", "input(", "getpass"):
        assert word not in text, word


@pytest.mark.parametrize("name", MARKET_MODULES)
def test_a_market_module_never_names_the_vault_a_key_or_the_exchange_commands(name: str) -> None:
    modules = imported(name)
    vault = {item for item in modules if item.startswith("trader.admin.vault")}
    assert vault <= {
        "trader.admin.vault.scrub",
        "trader.admin.vault.scrub.Emitter",
        "trader.admin.vault.scrub.Masker",
    }
    for forbidden in (
        "trader.admin.ctl.exchange",
        "trader.admin.ctl.wiring",
        "trader.admin.vault.commands",
        "trader.admin.vault.windows",
        "trader.admin.vault.keypairs",
        "trader.adapters.base.interface",
        "trader.adapters.base.readonly",
    ):
        assert forbidden not in modules


def test_the_composition_root_takes_only_hosts_and_helpers_from_public_settings() -> None:
    names = {
        alias.name
        for node in ast.walk(ast.parse(source_of("market_real_wiring")))
        if isinstance(node, ast.ImportFrom) and node.module == "trader.admin.ctl.public_settings"
        for alias in node.names
    }
    assert names == {
        "PRODUCTION_COIN_M_ORIGIN",
        "PRODUCTION_FUTURES_ORIGIN",
        "ConfigValues",
        "RegistryDefaults",
        "production_read_settings",
        "read_settings",
    }
    assert "trader.admin.vault" not in " ".join(imported("market_real_wiring"))


def test_the_exchange_commands_know_nothing_of_the_market_group() -> None:
    for name in ("exchange", "wiring", "real_wiring", "render", "exit_codes"):
        modules = imported(name)
        assert not {m for m in modules if m.startswith("trader.admin.ctl.market")}, name
        assert "trader.marketdata" not in " ".join(modules), name


@pytest.mark.parametrize("name", [*PURE_MARKET_MODULES])
def test_only_the_composition_root_sleeps(name: str) -> None:
    text = source_of(name)
    assert "asyncio.sleep" not in text
    assert "time.sleep" not in text
    assert "import time" not in text
    assert "datetime" not in imported(name)


def test_the_one_sleep_of_the_market_path_is_the_waiter_of_the_composition_root() -> None:
    text = source_of("market_real_wiring")
    assert text.count("asyncio.sleep(") == 1
    assert "class AsyncioWaiter" in text
    assert "time.sleep" not in text


def test_the_market_group_writes_nothing_to_the_exchange() -> None:
    for name in MARKET_MODULES:
        for node in ast.walk(ast.parse(source_of(name))):
            if isinstance(node, ast.Attribute):
                assert node.attr not in {"post", "put", "delete", "patch"}, (name, node.attr)
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                assert "listenKey" not in node.value
                assert "/private" not in node.value
