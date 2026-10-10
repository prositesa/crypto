"""SCOPE rules flag Step 1b scope-law breaches in src and accept the code Step 1b may contain."""

from pathlib import Path

import pytest

from tests.architecture.rules.scope import (
    PHASE_2_GRANTS,
    PHASE_2_PACKAGES,
    Grant,
    apply_grants,
    names_phase,
    names_phase_one,
    package_content_findings,
    scan_scope_law,
    unused_grants,
)
from tests.architecture.rules.sources import Violation, rules_of, scan_text

VIOLATING: list[tuple[str, str, str]] = [
    # network libraries and calls
    ("httpx2", "import httpx2\n", "SCOPE-NET"),
    ("requests", "import requests\n", "SCOPE-NET"),
    ("websockets from-import", "from websockets import connect\n", "SCOPE-NET"),
    ("socket", "import socket\n", "SCOPE-NET"),
    ("ssl", "import ssl\n", "SCOPE-NET"),
    ("urllib.request", "import urllib.request\n", "SCOPE-NET"),
    ("urllib request via from", "from urllib import request\n", "SCOPE-NET"),
    ("urlopen", "from urllib.request import urlopen\n", "SCOPE-NET"),
    ("http.client", "import http.client\n", "SCOPE-NET"),
    ("fastapi", "import fastapi\n", "SCOPE-NET"),
    ("mcp", "from mcp import server\n", "SCOPE-NET"),
    ("anthropic", "import anthropic\n", "SCOPE-NET"),
    ("PySide6", "import PySide6\n", "SCOPE-NET"),
    ("asyncio.open_connection", "import asyncio\nasyncio.open_connection('h', 1)\n", "SCOPE-NET"),
    ("literal dynamic import", "__import__('httpx2')\n", "SCOPE-NET"),
    # urls and provider hosts
    ("exchange url", "URL = 'https://fapi.binance.com/fapi/v1/order'\n", "SCOPE-URL"),
    ("provider host", "HOST = 'api.anthropic.com'\n", "SCOPE-URL"),
    ("websocket url", "STREAM = 'wss://stream.example.org/ws'\n", "SCOPE-URL"),
    ("plain http url", "DOC = 'http://example.org/x'\n", "SCOPE-URL"),
    # credentials
    ("win32cred", "import win32cred\n", "SCOPE-CRED"),
    ("keyring", "import keyring\n", "SCOPE-CRED"),
    ("cryptography", "from cryptography.hazmat.primitives import hashes\n", "SCOPE-CRED"),
    ("getpass", "import getpass\n", "SCOPE-CRED"),
    ("dotenv", "from dotenv import load_dotenv\n", "SCOPE-CRED"),
    ("environment subscript", "import os\nkey = os.environ['BINANCE_API_KEY']\n", "SCOPE-CRED"),
    ("getenv", "import os\nkey = os.getenv('API_SECRET')\n", "SCOPE-CRED"),
    ("environ.get", "import os\nkey = os.environ.get('GITHUB_TOKEN')\n", "SCOPE-CRED"),
    # other processes
    ("subprocess", "import subprocess\n", "SCOPE-PROC"),
    ("subprocess from-import", "from subprocess import run\n", "SCOPE-PROC"),
    ("multiprocessing", "import multiprocessing\n", "SCOPE-PROC"),
    ("os.system", "import os\nos.system('claude')\n", "SCOPE-PROC"),
    ("os.startfile", "import os\nos.startfile('x')\n", "SCOPE-PROC"),
    ("asyncio subprocess", "import asyncio\nasyncio.create_subprocess_exec('x')\n", "SCOPE-PROC"),
    ("webbrowser", "import webbrowser\n", "SCOPE-PROC"),
    # trading and money movement
    ("place_order", "def place_order(): ...\n", "SCOPE-TRADE"),
    ("camel case", "def submitOrder(): ...\n", "SCOPE-TRADE"),
    ("async cancel", "async def cancel_order(): ...\n", "SCOPE-TRADE"),
    ("close_position", "def close_position(): ...\n", "SCOPE-TRADE"),
    ("method call", "client.new_order()\n", "SCOPE-TRADE"),
    ("withdraw", "def withdraw_funds(): ...\n", "SCOPE-TRADE"),
    ("class with a verb", "class PlaceOrder: ...\n", "SCOPE-TRADE"),
    # components of later phases
    ("BinanceAdapter", "class BinanceAdapter: ...\n", "SCOPE-LATER"),
    ("Vault", "class Vault: ...\n", "SCOPE-LATER"),
    ("OMS", "class OMS: ...\n", "SCOPE-LATER"),
    ("RiskEngine", "class RiskEngine:\n    pass\n", "SCOPE-LATER"),
    # imports that cannot be read
    ("dynamic import", "import importlib\nimportlib.import_module(name)\n", "SCOPE-DYNAMIC"),
]

CLEAN: list[tuple[str, str]] = [
    ("stdlib", "import json\nimport pathlib\nimport sqlite3\nimport decimal\nimport hashlib\n"),
    ("tomllib", "import tomllib\n"),
    ("url parsing", "import urllib.parse\nx = urllib.parse.urlsplit('a')\n"),
    ("loopback url", "URL = 'http://127.0.0.1:8080/x'\n"),
    ("localhost url", "URL = 'http://localhost/x'\n"),
    ("ipv6 loopback", "URL = 'http://[::1]:80/'\n"),
    ("docstring url", '"""See https://example.org/docs."""\n'),
    ("environment without a secret", "import os\nhome = os.environ.get('TRADER_HOME')\n"),
    ("store verbs", "def open_store(): ...\ndef create_table(): ...\ndef new_connection(): ...\n"),
    (
        "unrelated order words",
        "def order_by(): ...\ndef exit_code(): ...\ndef enter_context(): ...\n",
    ),
    ("step 1b classes", "class Store: ...\nclass Config: ...\nclass SystemClock: ...\n"),
    ("a position helper", "def position_of(): ...\n"),
    ("a plain close", "class A:\n    def close(self): ...\n"),
    ("a string with a verb", "name = 'place_order'\n"),
    ("literal import of the stdlib", "__import__('json')\n"),
]


@pytest.mark.parametrize(
    ("source", "rule"), [case[1:] for case in VIOLATING], ids=[case[0] for case in VIOLATING]
)
def test_violating_snippet_is_flagged(source: str, rule: str) -> None:
    assert rule in rules_of(scan_text(scan_scope_law, source))


@pytest.mark.parametrize("source", [case[1] for case in CLEAN], ids=[case[0] for case in CLEAN])
def test_clean_snippet_is_not_flagged(source: str) -> None:
    assert scan_text(scan_scope_law, source) == []


def test_the_rules_named_in_the_module_are_all_exercised() -> None:
    exercised = {case[2] for case in VIOLATING}
    assert exercised == {
        "SCOPE-NET",
        "SCOPE-URL",
        "SCOPE-CRED",
        "SCOPE-PROC",
        "SCOPE-TRADE",
        "SCOPE-LATER",
        "SCOPE-DYNAMIC",
    }


# --- ownership phase read from the package docstring ----------------------------------------


def _docstring(filled_in: str) -> str:
    return (
        '"""Package.\n\n'
        "Owner document: DOC.md.\n"
        f"Filled in: {filled_in}\n"
        'Step 1b adds nothing here unless the phase above names Phase 1.\n"""\n'
    )


@pytest.mark.parametrize(
    ("filled_in", "named"),
    [
        ("Phase 1 (AR-P-01, Step 1b).", True),
        ("Phases 1 to 19 (AR-P-01..AR-P-19), per sub-package.", True),
        ("Phase 2 (AR-P-02).", False),
        ("Phase 19 (AR-P-19).", False),
        ("Phase 2 (AR-P-02, x) and Phase 19 (AR-P-19, y).", False),
        ("Phase 2 (AR-P-02),\n    and Phase 1 (AR-P-01) on a continuation line.", True),
        ("Phase 14 (AR-P-14), Phase 15 (AR-P-15), Phase 16 (AR-P-16).", False),
    ],
)
def test_names_phase_one_reads_only_the_filled_in_paragraph(filled_in: str, named: bool) -> None:
    assert names_phase_one(_docstring(filled_in)) is named


def test_the_closing_sentence_about_phase_one_does_not_count() -> None:
    """Every package docstring ends with 'unless the phase above names Phase 1'."""
    assert names_phase_one(_docstring("Phase 6 (AR-P-06).")) is False


def test_a_module_without_a_docstring_names_no_phase() -> None:
    assert names_phase_one("x = 1\n") is False


# --- empty packages -------------------------------------------------------------------------


def _package(root: Path, init_source: str, extra: dict[str, str] | None = None) -> Path:
    directory = root / "pkg"
    directory.mkdir()
    (directory / "__init__.py").write_text(init_source, encoding="utf-8")
    (directory / "py.typed").write_text("", encoding="utf-8")
    for name, text in (extra or {}).items():
        (directory / name).write_text(text, encoding="utf-8")
    return directory


def test_a_docstring_only_package_is_empty(tmp_path: Path) -> None:
    directory = _package(tmp_path, '"""Only a docstring."""\n')
    assert package_content_findings(directory, tmp_path) == []


def test_a_package_without_any_docstring_or_code_is_empty(tmp_path: Path) -> None:
    assert package_content_findings(_package(tmp_path, ""), tmp_path) == []


def test_a_statement_in_init_is_content(tmp_path: Path) -> None:
    directory = _package(tmp_path, '"""Doc."""\nVALUE = 1\n')
    findings = package_content_findings(directory, tmp_path)
    assert [(f.path, f.rule) for f in findings] == [("pkg/__init__.py", "SCOPE-EMPTY")]


def test_an_import_in_init_is_content(tmp_path: Path) -> None:
    directory = _package(tmp_path, '"""Doc."""\nimport os\n')
    assert rules_of(package_content_findings(directory, tmp_path)) == {"SCOPE-EMPTY"}


def test_a_module_in_the_package_is_content(tmp_path: Path) -> None:
    directory = _package(tmp_path, '"""Doc."""\n', {"engine.py": "x = 1\n"})
    findings = package_content_findings(directory, tmp_path)
    assert [(f.path, f.rule) for f in findings] == [("pkg/engine.py", "SCOPE-EMPTY")]


# --- Phase 2 grants: narrow, exact, and unable to hide a new breach ---------------------------

TRANSPORT_DIRECTORY = "src/trader/adapters/base/transport/"
GRANTED = Grant("src/x/a.py", "SCOPE-NET", "imports socket", "AR-P-02", "test")


def _finding(
    path: str = "src/x/a.py",
    rule: str = "SCOPE-NET",
    detail: str = "imports socket",
    line: int = 7,
) -> Violation:
    return Violation(path, line, rule, detail)


def test_a_grant_removes_exactly_the_finding_it_names_whatever_the_line() -> None:
    assert apply_grants([_finding(line=3), _finding(line=900)], (GRANTED,)) == []


@pytest.mark.parametrize(
    "other",
    [
        _finding(path="src/x/b.py"),
        _finding(rule="SCOPE-CRED"),
        _finding(detail="imports ssl"),
        _finding(detail="imports socket.x"),
        _finding(path="src/x/a.py.bak"),
    ],
    ids=["other file", "other rule", "other module", "longer text", "other path"],
)
def test_a_grant_does_not_cover_a_different_file_rule_or_text(other: Violation) -> None:
    assert apply_grants([other], (GRANTED,)) == [other]


def test_a_breach_in_a_granted_file_is_still_a_finding() -> None:
    """The file may import socket; importing subprocess or defining place_order there may not."""
    source = "import socket\nimport subprocess\n\n\ndef place_order(): ...\n"
    found = scan_text(scan_scope_law, source, label="src/x/a.py")
    remaining = apply_grants(found, (GRANTED,))
    assert {finding.detail for finding in found} >= {"imports socket", "imports subprocess"}
    assert {finding.rule for finding in remaining} == {"SCOPE-PROC", "SCOPE-TRADE"}


def test_a_grant_that_matches_nothing_is_reported_as_stale() -> None:
    assert unused_grants([_finding(path="src/x/b.py")], (GRANTED,)) == [GRANTED]
    assert unused_grants([_finding()], (GRANTED,)) == []


def test_the_grants_apply_in_order_and_keep_the_order_of_the_findings() -> None:
    first, second = _finding(path="src/x/b.py"), _finding(path="src/x/c.py")
    assert apply_grants([first, _finding(), second], (GRANTED,)) == [first, second]


def test_the_phase_2_table_has_no_duplicate_and_every_row_is_explained() -> None:
    keys = [(grant.path, grant.rule, grant.detail) for grant in PHASE_2_GRANTS]
    assert len(keys) == len(set(keys))
    assert PHASE_2_GRANTS
    for grant in PHASE_2_GRANTS:
        assert "AR-P-02" in grant.document
        assert grant.reason.strip()


def test_phase_2_grants_allow_no_process_no_dynamic_import_and_no_other_rule() -> None:
    rules = {grant.rule for grant in PHASE_2_GRANTS}
    assert rules <= {"SCOPE-NET", "SCOPE-URL", "SCOPE-CRED", "SCOPE-TRADE", "SCOPE-LATER"}
    assert "SCOPE-PROC" not in rules
    assert "SCOPE-DYNAMIC" not in rules


def test_phase_2_network_clients_are_granted_inside_the_transport_package_only() -> None:
    """AR-D-06: the HTTP seam is the only place that touches a socket or a TLS context."""
    paths = {grant.path for grant in PHASE_2_GRANTS if grant.rule == "SCOPE-NET"}
    assert paths
    assert all(path.startswith(TRANSPORT_DIRECTORY) for path in paths)


def test_phase_2_url_literals_are_granted_in_the_composition_root_only() -> None:
    urls = [grant for grant in PHASE_2_GRANTS if grant.rule == "SCOPE-URL"]
    assert {grant.path for grant in urls} == {"src/trader/admin/ctl/real_wiring.py"}
    assert {grant.detail for grant in urls} == {
        "literal 'https://fapi.binance.com'",
        "literal 'https://api.binance.com'",
        "literal 'https://dapi.binance.com'",
    }


def test_phase_2_credential_libraries_are_granted_in_the_vault_and_the_signer_only() -> None:
    paths = {grant.path for grant in PHASE_2_GRANTS if grant.rule == "SCOPE-CRED"}
    assert paths == {
        "src/trader/adapters/base/transport/signing.py",
        "src/trader/admin/vault/windows.py",
        "src/trader/admin/vault/keypairs.py",
        "src/trader/admin/vault/console.py",
    }


def test_phase_2_packages_are_sub_packages_not_their_parents() -> None:
    """trader.adapters, trader.admin and trader.sys stay docstring-only."""
    assert PHASE_2_PACKAGES.isdisjoint({"trader", "trader.adapters", "trader.admin", "trader.sys"})
    assert all(name.startswith("trader.") for name in PHASE_2_PACKAGES)


@pytest.mark.parametrize(
    ("filled_in", "phase", "named"),
    [
        ("Phase 2 (AR-P-02).", 2, True),
        ("Phases 2 and 19 (AR-P-02, AR-P-19).", 2, True),
        ("Phase 2 (AR-P-02, read side); write side with Phase 5 (AR-P-05).", 2, True),
        ("Phase 2 (AR-P-02, read side); write side with Phase 5 (AR-P-05).", 5, True),
        ("Phase 12 (AR-P-12).", 2, False),
        ("Phase 20 (AR-P-20).", 2, False),
        ("Phase 5 (AR-P-05).", 2, False),
        ("Phases 1 to 19 (AR-P-01..AR-P-19), per sub-package.", 2, False),
    ],
)
def test_names_phase_reads_the_number_not_a_prefix_of_it(
    filled_in: str, phase: int, named: bool
) -> None:
    assert names_phase(_docstring(filled_in), phase) is named
