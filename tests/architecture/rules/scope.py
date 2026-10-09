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

Rules:
    SCOPE-NET     import of a network client or server library, or a network call by name
    SCOPE-URL     a string literal naming a non-loopback URL or an exchange / AI provider host
    SCOPE-CRED    import of a credential or key-handling library, or a secret read from the
                  environment
    SCOPE-PROC    a way to start another process (provider CLIs are processes)
    SCOPE-TRADE   a function or class that names an order, position or trade operation, or a
                  withdrawal or transfer (INV-03, INV-15)
    SCOPE-LATER   a class named after a component that a later phase owns
    SCOPE-EMPTY   a package whose owner phase is not Phase 1 contains more than its docstring
    SCOPE-DYNAMIC an import that cannot be analysed statically
"""

import ast
import re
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
_PHASE_ONE = re.compile(r"Phases?\s+1(?!\d)")
_FILLED_IN = re.compile(r"Filled in:(?P<text>.*?)(?:\n(?=\S)|\Z)", re.DOTALL)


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


def names_phase_one(init_source: str) -> bool:
    """True if the ``Filled in:`` paragraph of a package docstring names Phase 1 itself."""
    tree = ast.parse(init_source)
    node = docstring_node(tree)
    if node is None or not isinstance(node.value, str):
        return False
    match = _FILLED_IN.search(node.value)
    return bool(match and _PHASE_ONE.search(match["text"]))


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
