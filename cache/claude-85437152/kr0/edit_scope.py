"""Scratch editor for KR0: the Kraken rows of tests/architecture/rules/scope.py."""

import sys
from pathlib import Path

p = Path(sys.argv[1])
s = p.read_text(encoding="utf-8")


def rep(old: str, new: str, count: int = 1) -> None:
    global s
    assert s.count(old) == count, (old, s.count(old))
    s = s.replace(old, new)


rep(
    '''                  user-data-stream); and, DENY BY DEFAULT, every path of the Bybit or OKX V5 API
                  (``v5/...``, ``api/v5/...``, ``ws/v5/...``) that is not a named public or
                  account READ of ``VENUE_READ_GROUPS`` or ``VENUE_READS`` (multi-venue plan,
                  task MV0; mutation review MUT-MV-01)
''',
    '''                  user-data-stream); and, DENY BY DEFAULT, every path of the Bybit or OKX V5 API
                  (``v5/...``, ``api/v5/...``, ``ws/v5/...``) that is not a named public or
                  account READ of ``VENUE_READ_GROUPS`` or ``VENUE_READS`` (multi-venue plan,
                  task MV0; mutation review MUT-MV-01), and every path of the Kraken Derivatives
                  APIs (``derivatives/api/vN``, ``api/history/vN``, ``api/auth/vN``,
                  ``api/charts/vN``) that is not a named READ of ``KRAKEN_READ_GROUPS`` or
                  ``KRAKEN_READS`` (Kraken plan, task KR0), the Kraken private WebSocket login
                  (``"event":"challenge"``, the challenge fields) and its private feeds
''',
)

rep(
    '''    # api.bytick.com, stream.bybit.com, openapi.okx.com, www.okx.com and ws.okx.com
    r"|bybit|bytick|okx)\\.(?:com|vision|org|ai|me|io|fi)\\b"
)''',
    '''    # api.bytick.com, stream.bybit.com, openapi.okx.com, www.okx.com and ws.okx.com
    r"|bybit|bytick|okx"
    # the Kraken plan (.cache/kr-design/PLAN.md, task KR0; law 4): futures.kraken.com,
    # api.kraken.com, demo-futures.kraken.com and the former Kraken Futures domain
    # www.cryptofacilities.com
    r"|kraken|cryptofacilities)\\.(?:com|vision|org|ai|me|io|fi)\\b"
)''',
)

rep(
    '''        # the multi-venue build (.cache/mv-design/PLAN.md, task MV0): reserved for MV12 to MV23
        "VenueRouter", "VenueRegistry", "VenueSupervisor", "LinearVenueHub", "BybitTradeFace",
        "OkxTradeFace", "TwoLegCoordinator", "VenueEventReader",
    }
)  # fmt: skip''',
    '''        # the multi-venue build (.cache/mv-design/PLAN.md, task MV0): reserved for MV12 to MV23
        "VenueRouter", "VenueRegistry", "VenueSupervisor", "LinearVenueHub", "BybitTradeFace",
        "OkxTradeFace", "TwoLegCoordinator", "VenueEventReader",
        # the Kraken build (.cache/kr-design/PLAN.md, task KR0): reserved for KR16 and KR17
        "KrakenTradeFace", "KrakenUserStream",
    }
)  # fmt: skip''',
)

rep(
    '''    # the Bybit trade WebSocket operations (multi-venue plan, task MV0, check K5)
    r"|\\border\\.(create|amend|create-batch|amend-batch|cancel-batch)\\b"
)''',
    '''    # the Bybit trade WebSocket operations (multi-venue plan, task MV0, check K5)
    r"|\\border\\.(create|amend|create-batch|amend-batch|cancel-batch)\\b"
    # the Kraken private WebSocket (Kraken plan, task KR0): its challenge login and the fields and
    # feeds of an authenticated subscription. The feed words are matched as Kraken spells them,
    # in lower case: in upper case they are the names of guard codes and limit keys
    # ("GUARD.OPEN_POSITIONS", "OPEN_POSITIONS"). The bare feed word open_orders is matched only
    # inside a feed field, because it is also the Phase 2 READ name of the Binance working-orders
    # query (six constants of src, EXECUTION 10); every authenticated Kraken subscription carries
    # original_challenge and signed_challenge, which are matched alone.
    r"|(?-i:\\b(?:original_challenge|signed_challenge|open_orders_verbose|open_positions"
    r"|account_log|notifications_auth)\\b)"
    r'|"feed"\\s*:\\s*"open_orders"|"event"\\s*:\\s*"challenge"'
)''',
)

rep(
    '''def venue_path_denied(text: str) -> bool:''',
    '''# The Kraken Derivatives APIs (Kraken plan .cache/kr-design/PLAN.md, task KR0), DENY BY DEFAULT on
# the lesson of MUT-MV-01 (an enumerated write list leaks): every constant without white space
# that holds a path of the four Kraken Derivatives services (the trading API
# ``derivatives/api/vN``, the history API ``api/history/vN``, the key-check API ``api/auth/vN`` and
# the charts API ``api/charts/vN``; bare, inside a URL, in upper case or with a query string) is a
# SCOPE-STREAM finding unless it is a named READ: a read group (every path under it) or one exact
# read endpoint. A bare base, a ``..`` segment, every version that the tables do not name (every
# ``derivatives/api/v4`` path among them) and every other ``api/auth/v1`` path are findings. The
# reads that share a path with a write (GET and PUT ``leveragepreferences`` and
# ``pnlpreferences``) and the read sent by POST (``orders/status``) are NOT listed: each needs an
# exact grant of the task that owns it (KR7, KR16, KR19). A row is added here only by the task of
# the Kraken plan that names that read (plan section 5.1, law 11);
# tests/unit/boundary/test_scope_kr_rule.py pins these tables and checks every write and refused
# path of the plan's safe-box rows ([J]) and of the saved DOC copies against them.
_KRAKEN_PATH = re.compile(
    r"(?i)(?<![\\w.-])(?P<base>derivatives/api/v[0-9]+|api/history/v[0-9]+|api/auth/v[0-9]+"
    r"|api/charts/v[0-9]+)(?P<rest>(?:/[\\w.-]*)*)"
)
KRAKEN_ANY_PATH = "*"
"""A read group that admits every path under its base (the public charts service)."""
KRAKEN_READ_GROUPS: Mapping[str, frozenset[str]] = MappingProxyType(
    {
        # the trading API: the public tickers and the public instruments (and their status)
        "derivatives/api/v3": frozenset({"tickers", "instruments"}),
        # the history API: the public market history (executions, orders, mark prices)
        "api/history/v3": frozenset({"market"}),
        # the key-check API: no group, one exact read below
        "api/auth/v1": frozenset(),
        # the charts API: candles and analytics, all public
        "api/charts/v1": frozenset({KRAKEN_ANY_PATH}),
    }
)
KRAKEN_READS: Mapping[str, frozenset[str]] = MappingProxyType(
    {
        "derivatives/api/v3": frozenset(
            {
                "orderbook", "history", "historical-funding-rates", "accounts", "openpositions",
                "openorders", "fills", "notifications", "self-trade-strategy",
                "trading/instruments",
            }
        ),
        "api/history/v3": frozenset(
            {"executions", "orders", "triggers", "positions", "account-log"}
        ),
        "api/auth/v1": frozenset({"api-keys/v3/check"}),
        "api/charts/v1": frozenset(),
    }
)  # fmt: skip


def kraken_path_denied(text: str) -> bool:
    """True if ``text`` names a path of the Kraken Derivatives APIs that is not a listed READ.

    A base that the tables do not name (another version) admits nothing.
    """
    for match in _KRAKEN_PATH.finditer(text):
        base = match["base"].lower()
        segments = [part.lower() for part in match["rest"].split("/") if part not in {"", "."}]
        if ".." in segments or not segments:
            return True
        path = "/".join(segments)
        groups = KRAKEN_READ_GROUPS.get(base, frozenset())
        if KRAKEN_ANY_PATH in groups or any(
            path == group or path.startswith(f"{group}/") for group in groups
        ):
            continue
        if path not in KRAKEN_READS.get(base, frozenset()):
            return True
    return False


def venue_path_denied(text: str) -> bool:''',
)

rep(
    '''    # the bulk and batch names of Bybit and OKX (multi-venue plan, task MV0)
    r"|cancel-all|mass-cancel|cancel-all-after|disconnected-cancel-all|create-batch|batch-orders"
)''',
    '''    # the bulk and batch names of Bybit and OKX (multi-venue plan, task MV0)
    r"|cancel-all|mass-cancel|cancel-all-after|disconnected-cancel-all|create-batch|batch-orders"
    # the Kraken write names (Kraken plan, task KR0): orders, bulk cancels, the dead man's switch,
    # the withdrawal to the spot wallet, the unwind queue and the assignment program
    r"|sendorder|editorder|cancelorder|batchorder|cancelallorders(?:after)?|withdrawaltospotwallet"
    r"|unwindqueue|assignmentprogram"
)''',
)

rep(
    '''        or text in _STREAM_WRITE_VERBS
        or venue_path_denied(text)
    )''',
    '''        or text in _STREAM_WRITE_VERBS
        or venue_path_denied(text)
        or kraken_path_denied(text)
    )''',
)

p.write_text(s, encoding="utf-8", newline="\n")
print("ok")
