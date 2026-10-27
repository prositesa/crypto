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
# The same four verbs in ANY case, as a method call (``client.post(url)``, ``conn.put(...)``,
# ``await session.delete(x)``) or as a quoted word (``VERB = 'post'``, ``b'Delete'``). The upper
# case pattern above reads prose too; these two read code shapes, so a lower case write verb in
# any file of the package fails (review of 2026-10-10: ``client.post('x')`` in the one httpx2 file,
# ``conn.put`` and ``conn.delete`` in two others, and ``VERB = 'post'`` in a new one all passed).
# There is no legitimate ``.put(`` or Queue use in this package.
FORBIDDEN_VERB_CALLS = re.compile(r"\.[\s\\]*(post|put|patch|delete)[\s\\]*\(", re.IGNORECASE)
FORBIDDEN_VERB_STRINGS = re.compile(r"""["'](post|put|patch|delete)["']""", re.IGNORECASE)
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


def forbidden_hits(text: str) -> list[str]:
    """Every state-changing method, write verb, endpoint or retry that ``text`` names."""
    return [
        match.group(0)
        for pattern in (
            FORBIDDEN_METHODS,
            FORBIDDEN_VERB_CALLS,
            FORBIDDEN_VERB_STRINGS,
            FORBIDDEN_WORDS,
        )
        for match in pattern.finditer(text)
    ]


def _approved_enum_only(text: str, filename: str) -> str:
    """Mask ONLY E7's three exact enum assignments after checking the whole class."""
    if filename != "model.py":
        return text
    tree = ast.parse(text)
    classes = [
        node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == "HttpMethod"
    ]
    assert len(classes) == 1
    node = classes[0]
    body = (
        node.body[1:]
        if isinstance(node.body[0], ast.Expr) and isinstance(node.body[0].value, ast.Constant)
        else node.body
    )
    template = ast.parse(
        'class HttpMethod(StrEnum):\n GET="GET"\n POST="POST"\n PUT="PUT"\n DELETE="DELETE"\n'
    ).body[0]
    assert isinstance(template, ast.ClassDef)
    assert [ast.dump(item) for item in body] == [ast.dump(item) for item in template.body]
    assert [ast.dump(base) for base in node.bases] == [ast.dump(base) for base in template.bases]
    assert not node.decorator_list
    assert not node.keywords
    lines = text.splitlines(keepends=True)
    for assignment in body[1:]:
        assert assignment.end_lineno is not None
        for index in range(assignment.lineno - 1, assignment.end_lineno):
            lines[index] = "\n"
    return "".join(lines)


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


def test_e7_method_vocabulary_is_exact_append_only() -> None:
    assert [member.name for member in HttpMethod] == ["GET", "POST", "PUT", "DELETE"]


@pytest.mark.parametrize("path", SOURCES, ids=lambda p: p.name)
def test_no_state_changing_method_endpoint_or_retry_is_named(path: Path) -> None:
    text = path.read_text(encoding="utf-8")
    hits = forbidden_hits(_approved_enum_only(text, path.name))
    assert hits == [], f"{path.name} names {hits}"


# Each of these is a write that a reviewer planted in a copy of the package, in a file where it
# did NOT fail before the case-insensitive patterns existed.
PLANTED_WRITES = [
    ("a post on the httpx2 client", "async def f(client):\n    await client.post('x')\n"),
    ("a put on a connection", "conn.put(body)\n"),
    ("a delete on a connection", "conn.delete(path)\n"),
    ("a patch on a session", "session.patch(url)\n"),
    ("a space before the call", "client . delete (url)\n"),
    ("a call on the next line", "client.\\\n    post(url)\n"),
    ("a lower case verb as text", "VERB = 'post'\n"),
    ("a mixed case verb as text", 'VERB = "Delete"\n'),
    ("a bytes verb", "VERB = b'PUT'\n"),
    ("an upper case call", "client.POST(url)\n"),
    ("an upper case word", "METHOD = POST\n"),
    ("a bare verb member", "method = HttpMethod.PATCH\n"),
    ("an endpoint", "PATH = '/fapi/v1/batchOrders'\n"),
    ("a retry loop", "retries = 3\n"),
]
# What the package legitimately contains: prose and names that only look like a verb.
HARMLESS_TEXT = [
    ("a word of prose", "# we put the value back; after the post-mortem nothing is deleted\n"),
    ("a method that only starts like a verb", "queue.put_nowait(x)\nitem.postfix(y)\n"),
    ("names that contain a verb", "deleted = 1\noutput = 2\nposted_at = 3\nrepatch = 4\n"),
    ("a quoted word that is longer", "A = 'posting'\nB = 'deleted'\nC = 'put_nowait'\n"),
    ("a read", "client.get(url)\nconn.request('GET', url)\nsession.head(url)\n"),
]


@pytest.mark.parametrize(
    "source", [case[1] for case in PLANTED_WRITES], ids=[case[0] for case in PLANTED_WRITES]
)
def test_a_planted_write_is_found(source: str) -> None:
    assert forbidden_hits(source), source


@pytest.mark.parametrize(
    "source", [case[1] for case in HARMLESS_TEXT], ids=[case[0] for case in HARMLESS_TEXT]
)
def test_prose_and_look_alikes_are_not_a_write(source: str) -> None:
    assert forbidden_hits(source) == [], source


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


# The library modules the one WebSocket file may import (scope finding F9: the grant says only
# "imports websockets", which would also cover websockets.sync, .legacy and .asyncio.server).
WEBSOCKET_SUBMODULES = frozenset(
    {
        "websockets.asyncio.client",
        "websockets.exceptions",
        "websockets.frames",
        "websockets.protocol",
    }
)


def test_the_websocket_module_imports_exactly_these_library_modules() -> None:
    named = {
        module
        for module in imported_modules(PACKAGE / WEBSOCKET_MODULE)
        if module.split(".")[0] == WEBSOCKET_LIBRARY
    }
    assert named == WEBSOCKET_SUBMODULES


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
