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

from tests.architecture.rules.scope import Grant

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


# L12/B11: one native read of the closed private Core display family.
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
        "One selected protected native Core Unix endpoint; exact private-portal/v1 read, "
        "bounded existing framing, correlation, EOF, peer rechecks and owned cleanup.",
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
