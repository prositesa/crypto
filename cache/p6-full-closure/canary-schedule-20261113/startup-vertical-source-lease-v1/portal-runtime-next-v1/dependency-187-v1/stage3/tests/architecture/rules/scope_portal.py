"""The early portal package owned by Linux L12 and brain B11, Phase 6.

This registration permits the portal satellite to hold its own implementation.
L12 owns only the four named local pairing-network findings below. The fixed
portal listener authenticates the actual deploy peer before request consumption.
The scope scanner and every existing restricted grant remain unchanged.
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
