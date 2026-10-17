"""The Phase 2 scope law over the transport package itself (read side only, no secrets read).

These are static checks of the package SOURCE. They exist so that a later edit cannot quietly add a
state-changing method, an order or user-stream endpoint, a retry, a network client other than the
ones the documents name, or a secret read from the environment. The architecture tripwires of
tests/architecture cover the whole tree; these cover this package with the words that matter here.

Phase 3 (AR-P-03) adds the WebSocket library: ``websockets`` may be imported by exactly one file,
``ws_transport.py`` (the precedent is httpx2), and every other ban applies to that file as well,
the words ``listenKey`` and ``leverage`` and the text ``open(`` included.
"""

import ast
import re
from pathlib import Path

import pytest

from tests.conftest import PROJECT_ROOT
from trader.adapters.base.transport import HttpMethod

PACKAGE = PROJECT_ROOT / "src" / "trader" / "adapters" / "base" / "transport"
SOURCES = sorted(PACKAGE.glob("*.py"))

FORBIDDEN_METHODS = re.compile(r"\b(POST|PUT|DELETE|PATCH)\b")
FORBIDDEN_WORDS = re.compile(
    r"listenKey|userDataStream|algoOrder|batchOrders|/order\b|/fapi/v1/order|leverage"
    r"|marginType|positionSide|countdownCancelAll|withdraw|capital/|retries\s*=|max_retries|Retry\(",
    re.IGNORECASE,
)
ALLOWED_THIRD_PARTY = frozenset({"httpx2", "pydantic", "cryptography"})
# The one file that may import the WebSocket library, and the library with it (Phase 3, AR-D-06).
WEBSOCKET_MODULE = "ws_transport.py"
WEBSOCKET_LIBRARY = "websockets"
# "select" is the zero-timeout readiness test of a session's idle connection (stdlib_transport.py,
# ``_is_clean``): a peer close or unsolicited bytes mean the connection is not reused.
ALLOWED_STDLIB = frozenset(
    {
        "asyncio", "base64", "collections", "concurrent", "contextlib", "dataclasses", "enum",
        "hmac", "http", "ipaddress", "logging", "pathlib", "re", "select", "socket", "ssl", "sys",
        "threading", "types", "typing", "urllib",
    }
)  # fmt: skip
ALLOWED_PROJECT = frozenset({"trader", "trader_domain"})
# modules that would add another HTTP client, a process, the environment or a credential store
FORBIDDEN_MODULES = frozenset(
    {
        "requests", "aiohttp", "urllib3", "websockets", "httpcore", "httpx", "subprocess", "os",
        "multiprocessing", "win32cred", "win32crypt", "keyring", "getpass", "dotenv",
    }
)  # fmt: skip


def imported_modules(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    found: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module is not None:
            found.add(node.module)
    return found


def test_the_package_was_found() -> None:
    assert len(SOURCES) >= 12
    assert PACKAGE / "stdlib_transport.py" in SOURCES
    assert PACKAGE / "httpx2_transport.py" in SOURCES


def test_there_is_no_method_but_get() -> None:
    assert [member.name for member in HttpMethod] == ["GET"]


@pytest.mark.parametrize("path", SOURCES, ids=lambda p: p.name)
def test_no_state_changing_method_endpoint_or_retry_is_named(path: Path) -> None:
    text = path.read_text(encoding="utf-8")
    hits = FORBIDDEN_METHODS.findall(text) + FORBIDDEN_WORDS.findall(text)
    assert hits == [], f"{path.name} names {hits}"


@pytest.mark.parametrize("path", SOURCES, ids=lambda p: p.name)
def test_only_the_documented_libraries_are_imported(path: Path) -> None:
    allowed = ALLOWED_THIRD_PARTY | ALLOWED_STDLIB | ALLOWED_PROJECT
    forbidden = FORBIDDEN_MODULES
    if path.name == WEBSOCKET_MODULE:
        # The one door to the WebSocket library; everything else stays banned for this file too.
        allowed = allowed | {WEBSOCKET_LIBRARY}
        forbidden = forbidden - {WEBSOCKET_LIBRARY}
    for module in imported_modules(path):
        root = module.split(".")[0]
        assert root not in forbidden, f"{path.name} imports {module}"
        assert root in allowed, f"{path.name} imports {module}"


def test_httpx2_is_imported_by_exactly_one_module_and_http_client_by_exactly_one() -> None:
    httpx2_users = {
        p.name for p in SOURCES if "httpx2" in {m.split(".")[0] for m in imported_modules(p)}
    }
    client_users = {p.name for p in SOURCES if "http.client" in imported_modules(p)}
    assert httpx2_users == {"httpx2_transport.py"}
    assert client_users == {"stdlib_transport.py"}


def test_websockets_is_imported_by_exactly_one_module() -> None:
    """The precedent is httpx2: one importer, so the library has one door (AR-D-06, AR-T-05)."""
    users = {
        p.name
        for p in SOURCES
        if WEBSOCKET_LIBRARY in {m.split(".")[0] for m in imported_modules(p)}
    }
    assert users == {WEBSOCKET_MODULE}


def test_the_websocket_module_imports_neither_ssl_nor_socket_nor_logging() -> None:
    """TLS comes from tls.py, socket errors are mapped in faults.py, and nothing is logged here.

    The library logs every frame and the full request line at DEBUG; this module must never enable
    that, and it logs nothing itself (a query string on a private stream would show in the log).
    """
    roots = {module.split(".")[0] for module in imported_modules(PACKAGE / WEBSOCKET_MODULE)}
    assert not roots & {"ssl", "socket", "logging"}
    source = (PACKAGE / WEBSOCKET_MODULE).read_text(encoding="utf-8")
    assert not re.search(r"setLevel|getLogger|basicConfig|addHandler|\.debug\(", source)


def test_the_stream_factory_imports_the_websocket_module_lazily() -> None:
    tree = ast.parse((PACKAGE / "factory.py").read_text(encoding="utf-8"))
    top_level = {
        alias.name
        for node in tree.body
        if isinstance(node, ast.Import | ast.ImportFrom)
        for alias in node.names
    }
    assert "WebSocketStreamTransport" not in top_level
    assert not any(module.endswith("ws_transport") for module in imported_top_level(tree))


def test_the_package_init_does_not_import_the_websocket_module() -> None:
    """Importing the package must not load websockets (and AR-D-06-WS keeps the hub out)."""
    tree = ast.parse((PACKAGE / "__init__.py").read_text(encoding="utf-8"))
    assert not any(module.endswith("ws_transport") for module in imported_top_level(tree))
    assert WEBSOCKET_LIBRARY not in {m.split(".")[0] for m in imported_top_level(tree)}


def imported_top_level(tree: ast.Module) -> set[str]:
    """Modules named by the import statements at the top level of ``tree``."""
    found: set[str] = set()
    for node in tree.body:
        if isinstance(node, ast.Import):
            found.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module is not None:
            found.add(node.module)
    return found


@pytest.mark.parametrize("path", SOURCES, ids=lambda p: p.name)
def test_nothing_reads_the_environment_or_a_file(path: Path) -> None:
    text = path.read_text(encoding="utf-8")
    assert not re.search(r"os\.environ|getenv|\bopen\(|read_text|read_bytes", text), path.name


def test_only_the_cryptography_signing_module_touches_key_material() -> None:
    users = {
        p.name for p in SOURCES if "cryptography" in {m.split(".")[0] for m in imported_modules(p)}
    }
    assert users == {"signing.py"}


def test_the_factory_imports_httpx2_lazily() -> None:
    tree = ast.parse((PACKAGE / "factory.py").read_text(encoding="utf-8"))
    top_level = {
        alias.name
        for node in tree.body
        if isinstance(node, ast.Import | ast.ImportFrom)
        for alias in node.names
    }
    assert "Httpx2Transport" not in top_level
