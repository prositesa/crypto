"""The early portal package owned by Linux L12 and brain B11, Phase 6.

This registration permits the portal satellite to hold its own implementation.
L12 owns only the four named local pairing-network findings below. The fixed
portal listener authenticates the actual deploy peer before request consumption.
L12/FN2 also pins the seven exact browser request-method DATA rows below; they
grant no HTTP send or private stream.
<<<<<<< 16732e66448214042d1fd4c8aad155b402985760
L12/B11 also owns the two native Core display read findings in PORTAL_CORE_GRANTS.
The scope scanner and every existing restricted grant remain unchanged; no general
network, credential, process or trading capability is added.
=======
The scope scanner and every existing restricted grant remain unchanged.
>>>>>>> 2bef18ef11b2427c3e8e84553a976cd298f12029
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


<<<<<<< 16732e66448214042d1fd4c8aad155b402985760
# L12/B11: original private read, HUMAN disable, public health and one market channel.
=======
# L12/B11: one native read of the closed private Core display family.
>>>>>>> 2bef18ef11b2427c3e8e84553a976cd298f12029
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
        "original private-portal/v1 read, one original AdminWriteV2 provider.disable, and "
        "one fresh original HealthRequest/HealthReply v1 public liveness exchange, plus one "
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


# Four exact browser-method DATA references; no generic STREAM/send permission.
PINNED_PORTAL_DISABLE_METHODS: tuple[tuple[str, str], ...] = (
    ("src/trader_dash/app.py", "_HTTP._disable"),
    ("src/trader_dash/app.py", "_HTTP._send"),
    ("src/trader_dash/app.py", "_HTTP._admit"),
    ("src/trader_dash/core.py", "PortalCoreClient.disable"),
)
PORTAL_DISABLE_GRANTS: tuple[Grant, ...] = tuple(
    Grant(
        path,
        "SCOPE-STREAM",
        "identifier POST",
        EARLY_PORTAL_PLANS[0] + " L12; " + EARLY_PORTAL_PLANS[1] + " B11",
        "Only the closed provider.disable browser-method argument in the four pinned "
        "owner/method contexts; original same-custody current cookie/hash-CSRF at actual "
        "bytes and private sends. Exact occurrence/auth/frame guards required; no stream, "
        "listener, provider call or other write authority.",
    )
    for path in ("src/trader_dash/app.py", "src/trader_dash/core.py")
)

# The raw SCOPE-STREAM tripwires admit these two rows exactly like PORTAL_HTTP_GRANTS: only the
# original identity-owned objects at their pinned (path, rule, detail); the occurrence and AST
# context checks live in test_tripwires.
PINNED_PORTAL_DISABLE_STREAM: tuple[tuple[str, str, str], ...] = (
    ("src/trader_dash/app.py", "SCOPE-STREAM", "identifier POST"),
    ("src/trader_dash/core.py", "SCOPE-STREAM", "identifier POST"),
)


def pinned_portal_disable_stream_grants(
    table: tuple[Grant, ...] | None = None,
) -> tuple[Grant, ...]:
    """Only the original two identity-owned provider.disable browser-method rows."""
    rows = PORTAL_DISABLE_GRANTS if table is None else table
    return tuple(
        grant
        for grant in rows
        if any(grant is owned for owned in PORTAL_DISABLE_GRANTS)
        and grant.rule == "SCOPE-STREAM"
        and (grant.path, grant.rule, grant.detail) in PINNED_PORTAL_DISABLE_STREAM
    )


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
