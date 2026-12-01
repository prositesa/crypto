"""The early portal package owned by Linux L12 and brain B11, Phase 6.

This registration permits the portal satellite to hold its own implementation.
L12 owns only the four named local pairing-network findings below. The fixed
portal listener authenticates the actual deploy peer before request consumption.
L12/FN2 also pins the seven exact browser request-method DATA rows below; they
grant no HTTP send or private stream.
L12/B11 also owns the two native Core display read findings in PORTAL_CORE_GRANTS.
The scope scanner and every existing restricted grant remain unchanged; no general
network, credential, process or trading capability is added.
"""

import ast

from tests.architecture.rules import scope
from tests.architecture.rules.scope import Grant
from tests.architecture.rules.sources import Resolver, Violation

EARLY_PORTAL_PLANS = (".cache/linux-design/PLAN.md", ".cache/brain-design/PLAN.md")

EARLY_PORTAL_PACKAGES = frozenset({"trader_dash"})

EARLY_PORTAL_GRANTS: tuple[Grant, ...] = (
    Grant(
        "src/trader_dash/pairing.py",
        "SCOPE-NET",
        "imports socket",
        EARLY_PORTAL_PLANS[0] + " L12; " + EARLY_PORTAL_PLANS[1] + " B11",
        "Own only the fixed local AF_UNIX portal pairing endpoint and actual kernel UID1003.",
    ),
    Grant(
        "src/trader_dash/pairing.py",
        "SCOPE-NET",
        "calls sock_recv",
        EARLY_PORTAL_PLANS[0] + " L12; " + EARLY_PORTAL_PLANS[1] + " B11",
        "Read one bounded frame and exact EOF from an already admitted native deploy peer.",
    ),
    Grant(
        "src/trader_dash/pairing.py",
        "SCOPE-NET",
        "calls sock_accept",
        EARLY_PORTAL_PLANS[0] + " L12; " + EARLY_PORTAL_PLANS[1] + " B11",
        "Accept only the owned portal listener; actual deploy UID precedes request bytes.",
    ),
    Grant(
        "src/trader_dash/pairing.py",
        "SCOPE-NET",
        "calls sock_sendall",
        EARLY_PORTAL_PLANS[0] + " L12; " + EARLY_PORTAL_PLANS[1] + " B11",
        "Return the committed private reply only after original custody and peer rechecks.",
    ),
)

# L12/FN2: browser request-method DATA, not an exchange or HTTP-send capability.
# Mandatory raw-finding occurrence and AST context checks live in test_tripwires.
PINNED_PORTAL_HTTP_STREAM: tuple[tuple[str, str, str], ...] = (
    ("src/trader_domain/portal_http_prelude.py", "SCOPE-STREAM", "identifier POST"),
    ("src/trader_domain/portal_http_prelude.py", "SCOPE-STREAM", "literal 'POST'"),
    ("src/trader_domain/portal_http_prelude.py", "SCOPE-STREAM", "identifier PUT"),
    ("src/trader_domain/portal_http_prelude.py", "SCOPE-STREAM", "literal 'PUT'"),
    ("src/trader_domain/portal_http_prelude.py", "SCOPE-STREAM", "identifier DELETE"),
    ("src/trader_domain/portal_http_prelude.py", "SCOPE-STREAM", "literal 'DELETE'"),
    ("src/trader_dash/security.py", "SCOPE-STREAM", "identifier POST"),
)

PORTAL_HTTP_GRANTS: tuple[Grant, ...] = tuple(
    Grant(
        path,
        rule,
        detail,
        ".cache/linux-design/PLAN.md L12; .cache/brain-design/PLAN.md B11; "
        ".cache/p17-design/PLAN.md FN2",
        "Exact closed browser method declaration or metadata/current-CSRF policy argument; "
        "mandatory identity, count and AST context guards; no HTTP send or private stream.",
    )
    for path, rule, detail in PINNED_PORTAL_HTTP_STREAM
)


def pinned_portal_http_stream_grants(
    table: tuple[Grant, ...] | None = None,
) -> tuple[Grant, ...]:
    """Only the original seven identity-owned browser policy DATA rows."""
    rows = PORTAL_HTTP_GRANTS if table is None else table
    return tuple(
        grant
        for grant in rows
        if any(grant is owned for owned in PORTAL_HTTP_GRANTS)
        and grant.rule == "SCOPE-STREAM"
        and (grant.path, grant.rule, grant.detail) in PINNED_PORTAL_HTTP_STREAM
    )


# L12/B11: private reads and HUMAN writes on the selected Core socket.
# Identity/count, endpoint, peer-before-bytes, frame/EOF and cleanup guards are
# mandatory in test_tripwires; the socket import grants no second transport.
PORTAL_CORE_GRANTS: tuple[Grant, ...] = (
    Grant(
        "src/trader_dash/core.py",
        "SCOPE-NET",
        "imports socket",
        EARLY_PORTAL_PLANS[0] + " L12; " + EARLY_PORTAL_PLANS[1] + " B11",
        "Only SO_PEERCRED for actual Core UID1001 from actual portal UID1002; protected "
        "selected core.sock and native descriptor identity precede private request bytes.",
    ),
    Grant(
        "src/trader_dash/core.py",
        "SCOPE-NET",
        "calls open_unix_connection",
        EARLY_PORTAL_PLANS[0] + " L12; " + EARLY_PORTAL_PLANS[1] + " B11",
        "Exactly five owned callsites to the same selected protected native Core endpoint: "
        "private-portal/v1 read, one scalar HUMAN exchange for provider.disable and the "
        "closed Claude B11 command families, one HealthRequest/HealthReply v1 exchange, plus one "
        "original Subscribe/Subscribed future-market channel for 1..64 symbols only; "
        "fresh original device/hash-CSRF after peer await, no-await to its fixed frame, "
        "correlation, EOF for scalar exchanges, peer rechecks and owned cleanup. The market "
        "channel retains native peer/source/FD ownership, bounded frames, exact ACK and "
        "sequence/loss continuity. One fifth scalar exchange carries only the closed "
        "trade.universe/trade.detail v1 display families with page/revision/symbol correlation "
        "and the same bounded frame/EOF/peer/cleanup; no retry, HTTP auth or write authority.",
    ),
)


# L12/B11 ASGI composition only. These imports open no listener or Core verb.
# Exact import, factory, owner/root mount and occurrence guards live in test_tripwires.
PORTAL_APP_GRANTS: tuple[Grant, ...] = (
    Grant(
        "src/trader_dash/app.py",
        "SCOPE-NET",
        "imports fastapi",
        EARLY_PORTAL_PLANS[0] + " L12; " + EARLY_PORTAL_PLANS[1] + " B11",
        "Only the original FastAPI binding for one closed ASGI owner/root mount, debug and "
        "documentation disabled; no TCP listener, process, provider or write authority.",
    ),
    Grant(
        "src/trader_dash/app.py",
        "SCOPE-NET",
        "imports starlette",
        EARLY_PORTAL_PLANS[0] + " L12; " + EARLY_PORTAL_PLANS[1] + " B11",
        "Only TYPE_CHECKING starlette.types Message/Receive/Scope/Send annotations in that "
        "same ASGI composition; no runtime import target or additional network capability.",
    ),
)


# B11 browser method DATA. These permissions resolve each enum attribute in its
# actual owner and line. Grant.matches alone cannot distinguish a private write
# identifier elsewhere in the same file, or an extra identifier on the same line.
_PORTAL_BROWSER_METHODS = {
    "src/trader_dash/app.py": {
        ("_ClaudeRoute", "method"): frozenset({"POST", "DELETE"}),
        ("_Input", "of"): frozenset({"POST"}),
        ("_HTTP", "_disable"): frozenset({"POST"}),
    },
    "src/trader_dash/core.py": {
        ("PortalCoreClient", "_write"): frozenset({"POST", "DELETE"}),
    },
}
PORTAL_BROWSER_METHOD_PATHS = tuple(_PORTAL_BROWSER_METHODS)
_BROWSER_METHOD_ENUM = "trader_domain.portal_http_prelude.WriteMethod"


def _browser_method_allowances(tree: ast.Module, path: str) -> set[Violation]:
    if path not in _PORTAL_BROWSER_METHODS:
        return set()
    approved: set[ast.Attribute] = set()
    methods = _PORTAL_BROWSER_METHODS[path]
    resolver = Resolver(tree)
    for owner in tree.body:
        if not isinstance(owner, ast.ClassDef):
            continue
        for method in owner.body:
            if not isinstance(method, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            names = methods.get((owner.name, method.name))
            if names is None:
                continue
            pending: list[ast.AST] = list(method.body)
            while pending:
                node = pending.pop()
                if isinstance(
                    node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)
                ):
                    continue
                if (
                    isinstance(node, ast.Attribute)
                    and isinstance(node.ctx, ast.Load)
                    and node.attr in names
                    and resolver.qualified(node.value) == _BROWSER_METHOD_ENUM
                ):
                    approved.add(node)
                pending.extend(ast.iter_child_nodes(node))

    allowed = {
        Violation(path, node.lineno, "SCOPE-STREAM", f"identifier {node.attr}") for node in approved
    }
    # The scanner folds identical findings on one line. A second unapproved
    # identifier with the same raw key keeps that finding visible.
    tokens = {node.attr for node in approved}
    unapproved = {
        Violation(path, getattr(node, "lineno", 0), "SCOPE-STREAM", f"identifier {name}")
        for node in ast.walk(tree)
        if node not in approved
        for name in scope._identifiers(node)
        if name in tokens
    }
    return allowed - unapproved


def without_portal_browser_methods(
    findings: list[Violation], sources: dict[str, ast.Module]
) -> list[Violation]:
    """Allow each raw key only if every occurrence on that line is the approved enum."""
    allowed = {
        finding
        for path, tree in sources.items()
        for finding in _browser_method_allowances(tree, path)
    }
    return [finding for finding in findings if finding not in allowed]


# L12 concrete HTTPS entry and paired public stream; only these exact import findings.
# Listener/relay AST contexts and real disabling controls remain mandatory.
PORTAL_LISTENER_GRANTS: tuple[Grant, ...] = (
    Grant(
        "src/trader_dash/server.py",
        "SCOPE-NET",
        "imports ssl",
        EARLY_PORTAL_PLANS[0] + " L12 HTTPS; " + EARLY_PORTAL_PLANS[1] + " B11",
        "Only native TLS server context with TLS1.2 minimum and the held no-follow portal "
        "certificate/key FDs; no client TLS, credential library or plaintext listener.",
    ),
    Grant(
        "src/trader_dash/server.py",
        "SCOPE-NET",
        "imports uvicorn",
        EARLY_PORTAL_PLANS[0] + " L12 HTTPS; " + EARLY_PORTAL_PLANS[1] + " B11",
        "Only the installed one-worker HTTPS ASGI listener at the declared dashboard endpoint; "
        "actual portal UID, Host/client policy, proxy headers disabled, no access log, "
        "no reload, subprocess, arbitrary application import or provider authority.",
    ),
    Grant(
        "src/trader_dash/server.py",
        "SCOPE-NET",
        "imports starlette",
        EARLY_PORTAL_PLANS[0] + " L12 HTTPS; " + EARLY_PORTAL_PLANS[1] + " B11",
        "TYPE_CHECKING ASGIApp annotation for the explicit concrete application owner only.",
    ),
)

PORTAL_MARKET_HTTP_GRANTS: tuple[Grant, ...] = (
    Grant(
        "src/trader_dash/http_market_stream.py",
        "SCOPE-NET",
        "imports starlette",
        EARLY_PORTAL_PLANS[0] + " L12 paired SSE; " + EARLY_PORTAL_PLANS[1] + " B11",
        "TYPE_CHECKING Message/Receive/Send only; actual market bytes use the existing owned "
        "Core channel with current device metadata, idle revocation, disconnect, bounded pull "
        "and awaited physical cleanup; no new network transport, reconnect or write authority.",
    ),
)
