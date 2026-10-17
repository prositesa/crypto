"""Rule family SCOPE: the Step 1b scope law as static tripwires over ``src/``.

Scope law (RD-Q-01, README RD-S-09, ARCHITECTURE AR-D-05 / AR-P-01): Step 1b delivers packages,
a hash-pinned lock file, the configuration schema and loader, the Store opener with the
single-writer guard, tooling and tests. FORBIDDEN in this step: network code toward Binance or AI
providers, credential or secret handling, trading or order logic, any invocation of a provider
CLI, installer, dashboard, learning or strategy code.

These rules EXPIRE with the step. A later phase that legitimately owns one of these capabilities
(Phase 2: ``httpx2`` and ``websockets`` in ``trader.adapters``, ``win32cred`` in ``trader.admin``)
must narrow the tables below to its owning package in the same change, citing the phase and the
document id; widening a table silently is exactly what this module exists to catch.

Phase 2 (AR-P-02, read side, approved 2026-10-09) did it like this. The scanner ``scan_scope_law``
is unchanged and still finds everything, everywhere. ``PHASE_2_GRANTS`` then names, one by one,
the findings that Phase 2 owns: a file, a rule and the exact finding text, with the document id
and the reason (no directory, no pattern). ``PHASE_2_PACKAGES`` names the packages that may hold
code. Two tests keep the tables honest (tests/architecture/test_tripwires.py): a finding that no
grant names fails the scope test, and a grant that matches no finding fails too (a stale grant
would silently allow the next breach). Nothing that places, cancels or modifies an order, moves
funds, opens a stream or reads an AI provider is granted.

Rules:
    SCOPE-NET     import of a network client or server library, or a network call by name
    SCOPE-URL     a string literal naming a non-loopback URL or an exchange / AI provider host
    SCOPE-CRED    import of a credential or key-handling library, or a secret read from the
                  environment
    SCOPE-PROC    a way to start another process (provider CLIs are processes)
    SCOPE-TRADE   a function or class that names an order, position or trade operation, or a
                  withdrawal or transfer (INV-03, INV-15)
    SCOPE-LATER   a class named after a component that a later phase owns
    SCOPE-EMPTY   a package whose owner phase is not Phase 1 or Phase 2 (PHASE_2_PACKAGES)
                  contains more than its docstring
    SCOPE-DYNAMIC an import that cannot be analysed statically
"""

import ast
import re
from dataclasses import dataclass
from itertools import pairwise
from pathlib import Path

from tests.architecture.rules.imports import ImportRef, collect_imports
from tests.architecture.rules.sources import (
    Resolver,
    Violation,
    docstring_node,
)

# Module prefixes: `urllib.request` matches `urllib.request` and `urllib.request.x`, not `urllib`.
NETWORK_MODULES = frozenset(
    {
        # clients
        "httpx", "httpx2", "httpcore", "httpcore2", "requests", "aiohttp", "urllib3", "websockets",
        "websocket", "grpc", "h11", "h2", "ccxt", "binance", "anthropic", "openai", "ollama",
        "socket", "ssl", "socketserver", "ftplib", "smtplib", "imaplib", "poplib", "telnetlib",
        "xmlrpc", "http.client", "http.server", "urllib.request", "urllib.error", "wsgiref",
        # servers and protocol frameworks (dashboard, MCP shim): later phases
        "fastapi", "starlette", "uvicorn", "flask", "django", "tornado", "mcp", "sse_starlette",
        # optional UI shell
        "PySide6", "shiboken6",
    }
)  # fmt: skip
NETWORK_CALL_NAMES = frozenset(
    {
        "open_connection", "start_server", "create_connection", "create_server",
        "create_datagram_endpoint", "getaddrinfo", "gethostbyname", "urlopen",
    }
)  # fmt: skip
CREDENTIAL_MODULES = frozenset(
    {
        "win32cred", "win32crypt", "keyring", "cryptography", "jwt", "nacl", "Crypto",
        "Cryptodome", "dotenv", "getpass",
    }
)  # fmt: skip
PROCESS_MODULES = frozenset(
    {
        "subprocess", "multiprocessing", "pty", "pexpect", "webbrowser", "win32process",
        "win32job", "concurrent.futures.process",
    }
)  # fmt: skip
PROCESS_CALLS = frozenset(
    {
        "os.system", "os.popen", "os.startfile", "os.execl", "os.execle", "os.execlp",
        "os.execlpe", "os.execv", "os.execve", "os.execvp", "os.execvpe", "os.spawnl",
        "os.spawnle", "os.spawnlp", "os.spawnlpe", "os.spawnv", "os.spawnve", "os.spawnvp",
        "os.spawnvpe", "asyncio.create_subprocess_exec", "asyncio.create_subprocess_shell",
    }
)  # fmt: skip
ENVIRONMENT_READS = frozenset({"os.getenv", "os.environ.get", "os.environ.setdefault"})
SECRET_NAME = re.compile(r"(?i)(key|secret|token|passw|passphrase|credential)")
_URL = re.compile(r"(?i)\b(?:https?|wss?)://(?!(?:127\.0\.0\.1|localhost|\[::1\])(?:[:/]|$))\S")
_PROVIDER_HOST = re.compile(
    r"(?i)\b[\w.-]*(binance|anthropic|openai|googleapis|ollama|coingecko|llama\.fi|coinmetrics"
    r"|stlouisfed|alternative\.me)\.(?:com|vision|org|ai|me|io|fi)\b"
)
TRADE_VERBS = frozenset(
    {
        "place", "submit", "send", "create", "new", "cancel", "replace", "amend", "modify",
        "close", "open", "flatten", "liquidate", "enter", "exit",
    }
)  # fmt: skip
TRADE_NOUNS = frozenset({"order", "orders", "position", "positions", "trade", "trades", "intent"})
FUNDS_MOVEMENT = frozenset({"withdraw", "withdrawal", "withdrawals", "withdrawing"})
# Components that later phases own (ARCHITECTURE section 9, GLOSSARY 2.2). Step 1b has none.
LATER_PHASE_CLASSES = frozenset(
    {
        "BinanceAdapter", "ExchangeAdapter", "HttpTransport", "PaperBroker", "SimExchange",
        "ExecEngine", "OMS", "Guard", "RiskEngine", "Portfolio", "ToolGateway", "Gateway",
        "Vault", "Audit", "AdminApi", "Notify", "Scheduler", "Evidence", "Router", "ProvMgr",
        "Learn", "LabCtl", "Promo", "OppEngine", "Recon", "EmergencyJournal", "Timers", "Bus",
    }
)  # fmt: skip
_FILLED_IN = re.compile(r"Filled in:(?P<text>.*?)(?:\n(?=\S)|\Z)", re.DOTALL)


@dataclass(frozen=True, slots=True, order=True)
class Grant:
    """One scope-law finding that a phase legitimately owns, named exactly.

    The module docstring requires an owning phase to narrow the tables "to its owning package in
    the same change, citing the phase and the document id". A grant is the narrowest form of that:
    one file, one rule, one exact finding text. It is not a directory and not a pattern, so a new
    file, a new rule or a different import in the same file is still a finding. The line number is
    left out on purpose (an edit above the import must not break the table). ``document`` is the
    document id that allows the capability; ``reason`` says in one line why it is not a breach.
    """

    path: str
    rule: str
    detail: str
    document: str
    reason: str

    def matches(self, finding: Violation) -> bool:
        """True when ``finding`` is exactly the one this grant names."""
        return (finding.path, finding.rule, finding.detail) == (self.path, self.rule, self.detail)


_PHASE_2 = "ARCHITECTURE AR-P-02"
_TRANSPORT = "src/trader/adapters/base/transport"
_ADAPTERS_BASE = "src/trader/adapters/base"
_BINANCE = "src/trader/adapters/binance"
_VAULT = "src/trader/admin/vault"

# Phase 2 (AR-P-02, READ SIDE ONLY), approved by the user on 2026-10-09 (RD-Q-01). Every entry is
# a capability the phase is documented to own; nothing here allows a way to place, cancel or
# modify an order (the words "open_orders" and "withdrawal_disabled" below are READ names: the
# working-orders query and a flag the exchange reports about an API key).
PHASE_2_GRANTS: tuple[Grant, ...] = (
    # --- the HttpTransport seam: the only package that may touch a socket (AR-D-06) ---
    Grant(
        f"{_TRANSPORT}/faults.py", "SCOPE-NET", "imports socket",
        f"{_PHASE_2}; AR-D-06", "maps socket errors to the phase and class of a TransportFault",
    ),
    Grant(
        f"{_TRANSPORT}/faults.py", "SCOPE-NET", "imports ssl",
        f"{_PHASE_2}; AR-D-06", "maps TLS errors to the phase and class of a TransportFault",
    ),
    Grant(
        f"{_TRANSPORT}/tls.py", "SCOPE-NET", "imports ssl",
        f"{_PHASE_2}; AR-D-06", "the one TLS context both implementations use",
    ),
    Grant(
        f"{_TRANSPORT}/httpx2_transport.py", "SCOPE-NET", "imports httpx2",
        f"{_PHASE_2}; AR-D-06, AR-T-05", "the default implementation of the seam",
    ),
    Grant(
        f"{_TRANSPORT}/stdlib_transport.py", "SCOPE-NET", "imports http.client",
        f"{_PHASE_2}; AR-D-06, AR-RV-06", "the fallback implementation of the seam",
    ),
    Grant(
        f"{_TRANSPORT}/stdlib_transport.py", "SCOPE-NET", "imports socket",
        f"{_PHASE_2}; AR-D-06, AR-RV-06", "the fallback implementation of the seam",
    ),
    Grant(
        f"{_TRANSPORT}/protocol.py", "SCOPE-LATER", "class HttpTransport",
        f"{_PHASE_2}; AR-D-06", "the seam itself is a Phase 2 deliverable",
    ),
    Grant(
        f"{_TRANSPORT}/signing.py", "SCOPE-CRED", "imports cryptography",
        f"{_PHASE_2}; SECURITY SC-D03", "Ed25519 signature of a READ request (key handed in)",
    ),
    # --- the exchange interface and the Binance read adapter ---
    Grant(
        f"{_ADAPTERS_BASE}/interface.py", "SCOPE-LATER", "class ExchangeAdapter",
        f"{_PHASE_2}; EXECUTION 10", "the read-side Protocol is a Phase 2 deliverable",
    ),
    Grant(
        f"{_ADAPTERS_BASE}/interface.py", "SCOPE-TRADE", "defines open_orders",
        f"{_PHASE_2}; EXECUTION 10", "the READ of working orders; EXECUTION 10 names it",
    ),
    Grant(
        f"{_ADAPTERS_BASE}/readonly.py", "SCOPE-TRADE", "defines open_orders",
        f"{_PHASE_2}; EXECUTION 10", "the read-only view delegates the READ of working orders",
    ),
    Grant(
        f"{_ADAPTERS_BASE}/readonly.py", "SCOPE-TRADE", "calls open_orders",
        f"{_PHASE_2}; EXECUTION 10", "the read-only view delegates the READ of working orders",
    ),
    Grant(
        f"{_BINANCE}/adapter.py", "SCOPE-LATER", "class BinanceAdapter",
        f"{_PHASE_2}", "the read side of the adapter is a Phase 2 deliverable",
    ),
    Grant(
        f"{_BINANCE}/adapter.py", "SCOPE-TRADE", "defines open_orders",
        f"{_PHASE_2}; EXECUTION 10, BX-DC-06", "the READ of working orders in both stores",
    ),
    Grant(
        "src/trader_domain/exchange_models.py", "SCOPE-TRADE", "defines withdrawal_disabled",
        f"{_PHASE_2}; BX-DC-14, SECURITY SC-T13",
        "a property that reads the withdrawal flags an API key reports (no withdrawal exists)",
    ),
    # --- the Vault and its commands: the only place a secret is read or a key is made ---
    Grant(
        f"{_VAULT}/windows.py", "SCOPE-CRED", "imports win32cred",
        f"{_PHASE_2}; SECURITY section 4, CRED-01", "the Credential Manager backend of the Vault",
    ),
    Grant(
        f"{_VAULT}/windows.py", "SCOPE-CRED", "imports win32crypt",
        f"{_PHASE_2}; SECURITY section 4, CRED-03", "the DPAPI overflow file of the Vault",
    ),
    Grant(
        f"{_VAULT}/keypairs.py", "SCOPE-CRED", "imports cryptography",
        f"{_PHASE_2}; SECURITY SC-D03, RD-Q-28", "local Ed25519 key generation (public key only)",
    ),
    Grant(
        f"{_VAULT}/console.py", "SCOPE-CRED", "imports getpass",
        f"{_PHASE_2}; SECURITY SC-D03", "the hidden prompt: the only way a secret is typed in",
    ),
    Grant(
        f"{_VAULT}/vault.py", "SCOPE-LATER", "class Vault",
        f"{_PHASE_2}; GLOSSARY 2.2", "the Vault interface is a Phase 2 deliverable",
    ),
    # --- the command line: the production hosts, fixed in code, no option to change them ---
    Grant(
        "src/trader/admin/ctl/real_wiring.py", "SCOPE-URL", "literal 'https://fapi.binance.com'",
        f"{_PHASE_2}; BX-ENV-01", "the production futures host (BX-CFG-01: composition root only)",
    ),
    Grant(
        "src/trader/admin/ctl/real_wiring.py", "SCOPE-URL", "literal 'https://api.binance.com'",
        f"{_PHASE_2}; BX-SEC-05", "the host of apiRestrictions (composition root only)",
    ),
    Grant(
        "src/trader/admin/ctl/real_wiring.py", "SCOPE-URL", "literal 'https://dapi.binance.com'",
        f"{_PHASE_2}; BX-ACC-01, BX-DC-13", "the COIN-M host of the flat read (composition root)",
    ),
)  # fmt: skip

# Packages whose docstring names Phase 2 as the owner and that may therefore hold code now.
# `trader.adapters`, `trader.admin` and `trader.sys` themselves stay docstring-only: only the
# named sub-packages (and what is nested in them) are filled.
PHASE_2_PACKAGES = frozenset(
    {
        "trader.adapters.base",
        "trader.adapters.binance",
        "trader.admin.ctl",
        "trader.admin.vault",
        "trader.sys.preflight",
    }
)


def apply_grants(findings: list[Violation], grants: tuple[Grant, ...]) -> list[Violation]:
    """The findings that no grant names exactly. Order is kept."""
    return [finding for finding in findings if not any(grant.matches(finding) for grant in grants)]


def unused_grants(findings: list[Violation], grants: tuple[Grant, ...]) -> list[Grant]:
    """The grants that match no finding: a stale grant is a hole waiting for a breach."""
    return [grant for grant in grants if not any(grant.matches(finding) for finding in findings)]


def _matches(module: str, banned: frozenset[str]) -> str | None:
    parts = module.split(".")
    for end in range(1, len(parts) + 1):
        prefix = ".".join(parts[:end])
        if prefix in banned:
            return prefix
    return None


def _import_findings(
    imports: list[ImportRef], unanalysable: list[int], label: str
) -> list[Violation]:
    findings = [
        Violation(label, line, "SCOPE-DYNAMIC", "import name is not a literal")
        for line in unanalysable
    ]
    for ref in imports:
        for rule, banned in (
            ("SCOPE-NET", NETWORK_MODULES),
            ("SCOPE-CRED", CREDENTIAL_MODULES),
            ("SCOPE-PROC", PROCESS_MODULES),
        ):
            hit = _matches(ref.module, banned)
            if hit is not None:
                findings.append(Violation(label, ref.line, rule, f"imports {hit}"))
    return findings


def _docstring_ids(tree: ast.Module) -> set[int]:
    ids: set[int] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Module | ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef):
            first = node.body[0] if node.body else None
            if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant):
                ids.add(id(first.value))
    return ids


def _literal_findings(tree: ast.Module, label: str) -> list[Violation]:
    skip = _docstring_ids(tree)
    findings: list[Violation] = []
    findings.extend(
        Violation(label, node.lineno, "SCOPE-URL", f"literal {node.value[:60]!r}")
        for node in ast.walk(tree)
        if (
            isinstance(node, ast.Constant)
            and isinstance(node.value, str)
            and id(node) not in skip
            and (_URL.search(node.value) or _PROVIDER_HOST.search(node.value))
        )
    )
    return findings


def _is_trade_name(name: str) -> bool:
    tokens = name.replace("-", "_")
    parts = [part for part in re.split(r"_|(?<=[a-z0-9])(?=[A-Z])", tokens) if part]
    lowered = [part.lower() for part in parts]
    if FUNDS_MOVEMENT.intersection(lowered):
        return True
    return any(
        first in TRADE_VERBS and second in TRADE_NOUNS for first, second in pairwise(lowered)
    )


def _name_findings(tree: ast.Module, resolver: Resolver, label: str) -> list[Violation]:
    findings: list[Violation] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
            if _is_trade_name(node.name):
                findings.append(
                    Violation(label, node.lineno, "SCOPE-TRADE", f"defines {node.name}")
                )
            if isinstance(node, ast.ClassDef) and node.name in LATER_PHASE_CLASSES:
                findings.append(Violation(label, node.lineno, "SCOPE-LATER", f"class {node.name}"))
        elif isinstance(node, ast.Call):
            findings.extend(_call_findings(node, resolver, label))
    return findings


def _call_findings(call: ast.Call, resolver: Resolver, label: str) -> list[Violation]:
    name = resolver.qualified(call.func)
    attribute = call.func.attr if isinstance(call.func, ast.Attribute) else None
    findings: list[Violation] = []
    if attribute in NETWORK_CALL_NAMES or (name and name.rsplit(".", 1)[-1] in NETWORK_CALL_NAMES):
        findings.append(Violation(label, call.lineno, "SCOPE-NET", f"calls {attribute or name}"))
    if name in PROCESS_CALLS:
        findings.append(Violation(label, call.lineno, "SCOPE-PROC", f"calls {name}"))
    if name in ENVIRONMENT_READS and call.args:
        key = call.args[0]
        if (
            isinstance(key, ast.Constant)
            and isinstance(key.value, str)
            and SECRET_NAME.search(key.value)
        ):
            findings.append(
                Violation(label, call.lineno, "SCOPE-CRED", f"reads environment {key.value!r}")
            )
    if attribute is not None and _is_trade_name(attribute):
        findings.append(Violation(label, call.lineno, "SCOPE-TRADE", f"calls {attribute}"))
    return findings


def _environment_subscripts(tree: ast.Module, resolver: Resolver, label: str) -> list[Violation]:
    findings: list[Violation] = []
    findings.extend(
        Violation(label, node.lineno, "SCOPE-CRED", f"reads environment {node.slice.value!r}")
        for node in ast.walk(tree)
        if (
            isinstance(node, ast.Subscript)
            and resolver.qualified(node.value) == "os.environ"
            and isinstance(node.slice, ast.Constant)
            and isinstance(node.slice.value, str)
            and SECRET_NAME.search(node.slice.value)
        )
    )
    return findings


def scan_scope_law(tree: ast.Module, label: str) -> list[Violation]:
    """Flag every Step 1b scope-law breach in one module of ``src/``."""
    resolver = Resolver(tree)
    imports, unanalysable = collect_imports(tree)
    findings = _import_findings(imports, unanalysable, label)
    findings += _literal_findings(tree, label)
    findings += _name_findings(tree, resolver, label)
    findings += _environment_subscripts(tree, resolver, label)
    return sorted(set(findings))


def names_phase(init_source: str, number: int) -> bool:
    """True if the ``Filled in:`` paragraph of a package docstring names Phase ``number``.

    Only the paragraph that starts with ``Filled in:`` counts; the sentence at the end of every
    package docstring ("unless the phase above names Phase 1") does not. "Phases 1 to 19" names
    Phase 1 (its first number) and not Phase 2, and ``Phase 19`` never names Phase 1 or Phase 2.
    """
    tree = ast.parse(init_source)
    node = docstring_node(tree)
    if node is None or not isinstance(node.value, str):
        return False
    match = _FILLED_IN.search(node.value)
    phase = re.compile(rf"Phases?\s+{number}(?!\d)")
    return bool(match and phase.search(match["text"]))


def names_phase_one(init_source: str) -> bool:
    """True if the ``Filled in:`` paragraph of a package docstring names Phase 1 itself."""
    return names_phase(init_source, 1)


def package_content_findings(package_directory: Path, base: Path) -> list[Violation]:
    """SCOPE-EMPTY: a package that no Step 1b deliverable fills holds only its docstring.

    ``package_directory`` is a directory with an ``__init__.py``. Allowed files: ``py.typed`` and
    an ``__init__.py`` that consists of the docstring alone. Sub-packages are checked on their own.
    """
    label_base = package_directory.relative_to(base).as_posix()
    findings: list[Violation] = []
    init = package_directory / "__init__.py"
    tree = ast.parse(init.read_bytes(), filename=str(init))
    statements = len(tree.body) - (1 if docstring_node(tree) is not None else 0)
    if statements:
        findings.append(
            Violation(f"{label_base}/__init__.py", 1, "SCOPE-EMPTY", f"{statements} statement(s)")
        )
    findings.extend(
        Violation(f"{label_base}/{entry.name}", 1, "SCOPE-EMPTY", "module in an empty package")
        for entry in sorted(package_directory.glob("*.py"))
        if entry.name != "__init__.py"
    )
    return findings
