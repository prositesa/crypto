"""Rule family SCOPE: the Step 1b scope law as static tripwires over ``src/``.

Scope law (RD-Q-01, README RD-S-09, ARCHITECTURE AR-D-05 / AR-P-01): Step 1b delivers packages,
a hash-pinned lock file, the configuration schema and loader, the Store opener with the
single-writer guard, tooling and tests. FORBIDDEN in this step: network code toward Binance or AI
providers, credential or secret handling, trading or order logic, any invocation of a provider
CLI, installer, dashboard, learning or strategy code.

These rules EXPIRE with the step. A later phase that legitimately owns one of these capabilities
(Phase 2: ``httpx2`` and ``websockets`` in ``trader.adapters``) must narrow the tables below to its
owning package in the same change, citing the phase and the document id; widening a table silently
is exactly what this module exists to catch. The original Phase 2 Win32 credential grants were
historical permissions, removed by L7; the Win32 credential names remain permanent bans.

Phase 2 (AR-P-02, read side, approved 2026-10-09) did it like this. The scanner ``scan_scope_law``
is unchanged and still finds everything, everywhere. ``PHASE_2_GRANTS`` then names, one by one,
the findings that Phase 2 owns: a file, a rule and the exact finding text, with the document id
and the reason (no directory, no pattern). ``PHASE_2_PACKAGES`` names the packages that may hold
code. Two tests keep the tables honest (tests/architecture/test_tripwires.py): a finding that no
grant names fails the scope test, and a grant that matches no finding fails too (a stale grant
would silently allow the next breach). Nothing that places, cancels or modifies an order, moves
funds, opens a stream or reads an AI provider is granted.

Phase 3 (AR-P-03, market data from PUBLIC streams and REST, read only, approved 2026-10-10) uses
the same mechanism: ``PHASE_3_PACKAGES`` names the two packages that may now hold code and
``PHASE_3_GRANTS`` starts empty; each later task of the phase appends the exact finding that it
owns (the one module that imports ``websockets``, the production stream hosts of the composition
root). The rule SCOPE-STREAM below has no Phase 3 grant: nothing in Phase 3 may name a
listenKey, a user-data stream, a private stream path, an order method of the WebSocket API or an
HTTP write verb. A standing test in tests/architecture/test_tripwires.py refuses any NEW grant of
SCOPE-TRADE, SCOPE-CRED, SCOPE-PROC, SCOPE-LATER or SCOPE-STREAM.

The Kraken build's pinned, identity-checked SCOPE-STREAM exceptions live only in scope_kr.py
(KR AMENDMENT 2026-10-23; KR4 redaction-only field names). The raw stream tripwire honours only
that exact table; ordinary grants cannot hide a private-stream finding.

Phase 4 (AR-P-04, the risk engine: decision logic only, taken on 2026-10-15) uses it once more:
``PHASE_4_PACKAGES`` opens ``trader.risk`` and ``PHASE_4_GRANTS`` starts empty; the only rows it
may ever hold are the two SCOPE-LATER rows of the classes RiskEngine and Portfolio (task R11),
which tests/architecture/test_tripwires.py pins. SCOPE-EMPTY below therefore lets the packages of
``PHASE_4_PACKAGES`` hold code as well (Phase 4 appends; the lines the Linux port tasks cite stay
as they are). The risk code has stricter tripwires of its own as well
(tests/architecture/test_risk_static.py).

Rules:
    SCOPE-NET     import of a network client or server library, or a network call by name
    SCOPE-URL     a string literal naming a non-loopback URL or an exchange / AI provider host
    SCOPE-CRED    import of a credential or key-handling library, or a secret read from the
                  environment
    SCOPE-ENV     any os.environ/environb/getenv/putenv use in trader_harness, including aliases
    SCOPE-PROVCRED provider credential-path literals in trader_harness (PRV-02); neither this
                  rule nor SCOPE-ENV can be granted. Provider environment and credentials stay
                  with the original privileged runner, never provider code.
    SCOPE-PROC    a way to start another process (provider CLIs are processes)
    SCOPE-TRADE   a function, class, imported or called name, or ``getattr`` name
                  that names an order, position or trade operation (a trade verb followed by an
                  order, position, trade or intent noun anywhere within four words, or the other
                  way round: ``place_limit_order``, ``new_market_order``, ``order_place``), a bulk
                  write (``cancel_all``, ``close_all_positions``, ``flatten_all``,
                  ``cancel_everything``), a change of leverage, margin type or position mode
                  (``set_leverage``, ``change_margin_type``), or a withdrawal or transfer
                  (INV-03, INV-15)
    SCOPE-LATER   a class named after a component that a later phase owns
    SCOPE-STREAM  a string or bytes constant without whitespace (a ``+`` chain of constants is
                  folded first) that names a private or order-capable surface (listenKey,
                  user-data stream, /private path, ws-fapi host, an order.* / algoOrder.* /
                  account.position / session.logon method, a REST write path such as
                  ``v1/order``, ``v1/allOpenOrders``, ``v1/leverage``, ``v1/marginType``, or a
                  write name such as ``newOrder``, ``cancelAllOpenOrders``) or is exactly an HTTP
                  write verb; an identifier that names a listenKey or user-data stream, or an
                  HTTP write verb in upper case (``HttpMethod.POST``); a ``post``, ``put``,
                  ``patch`` or ``delete`` call on a receiver named like an HTTP client, session
                  or connection; a write verb in any case handed to ``request`` or ``send``
                  (Phase 2 report: the src-wide scanner was blind to these; review of 2026-10-10:
                  to lower case verbs, bytes, folded strings and write paths; docstrings are prose
                  and are not scanned; a Phase 3 review added f-strings, whose constant pieces
                  are glued with empty replacement fields, ``case C(listen_key=x)`` attribute
                  names and the separators ``-``, ``_`` and ``.`` inside listen-key and
                  user-data-stream); and, DENY BY DEFAULT, every path of the Bybit or OKX V5 API
                  (``v5/...``, ``api/v5/...``, ``ws/v5/...``) that is not a named public or
                  account READ of ``VENUE_READ_GROUPS`` or ``VENUE_READS`` (multi-venue plan,
                  task MV0; mutation review MUT-MV-01), and every path of the Kraken Derivatives
                  APIs (``derivatives/api/vN``, ``api/history/vN``, ``api/auth/vN``,
                  ``api/charts/vN``) and of the Kraken spot funding API (``funding/vN``) that is
                  not a named READ of ``KRAKEN_READ_GROUPS`` or ``KRAKEN_READS``, and in the
                  files of ``KRAKEN_PATH_FILES`` also the signing form ``api/v3/...`` of a
                  trading path (Kraken plan, task KR0, and its review); the Kraken private
                  WebSocket login and its private feeds: the challenge fields (as a constant or
                  as an identifier), a JSON frame (``"event": "challenge"``, ``"feed":
                  "open_orders"``; with or without white space) and the same frame written as
                  Python data (a dict display, keyword arguments or a subscript assignment)
    SCOPE-EMPTY   a package whose owner phase is not Phase 1, 2 or 3 (PHASE_2_PACKAGES,
                  PHASE_3_PACKAGES) contains more than its docstring
    SCOPE-DYNAMIC an import that cannot be analysed statically, or a call of importlib or
                  ``__import__`` that names a module of this project by string (the import
                  contracts cannot see it; Phase 3 review, scope finding F7)
"""

import ast
import re
from collections.abc import Mapping
from dataclasses import dataclass
from itertools import pairwise
from pathlib import Path
from types import MappingProxyType

from tests.architecture.rules.imports import (
    DYNAMIC_IMPORTERS,
    PROJECT_PACKAGES,
    ImportRef,
    collect_imports,
    top_level,
)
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
        # the lower doors to the same network (Phase 3 review, scope finding F6): the C modules
        # behind socket and ssl, the async stacks that open sockets for their own sake, the other
        # WebSocket libraries, the selector loop and the stream layers of asyncio itself
        "_socket", "_ssl", "anyio", "sniffio", "wsproto", "trio", "selectors", "asyncio.sslproto",
        "asyncio.streams",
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
        # the event loop's own socket calls (Phase 3 review, scope finding F6)
        "sock_connect", "sock_sendall", "sock_recv", "sock_recv_into", "sock_accept",
        "create_unix_connection", "create_unix_server", "open_unix_connection",
        "start_unix_server", "connect_accepted_socket",
    }
)  # fmt: skip
# Modules that only the Phase 3 packages may not import (other packages of src/ use them for good
# reasons: ``ctypes`` reads the console mode in the Vault and the volume flags in the Store). The
# import contract AR-D-06-WS bars the same module from ``trader.adapters.binance`` as well.
PHASE_3_BARRED_MODULES = frozenset({"ctypes"})
PHASE_3_PATH_PREFIXES = (
    "src/trader/marketdata/",
    "src/trader/sys/marketcheck/",
    "src/trader/admin/ctl/marketcheck/",
)
# Win32 credential names remain permanent bans after L7 removes their two old grants.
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
    r"|stlouisfed|alternative\.me"
    # the multi-venue plan (.cache/mv-design/PLAN.md, task MV0, check K5): api.bybit.com,
    # api.bytick.com, stream.bybit.com, openapi.okx.com, www.okx.com and ws.okx.com
    r"|bybit|bytick|okx"
    # the Kraken plan (.cache/kr-design/PLAN.md, task KR0; law 4): futures.kraken.com,
    # api.kraken.com, demo-futures.kraken.com and the former Kraken Futures domain
    # www.cryptofacilities.com
    r"|kraken|cryptofacilities)\.(?:com|vision|org|ai|me|io|fi)\b"
)
TRADE_VERBS = frozenset(
    {
        "place", "submit", "send", "create", "new", "cancel", "replace", "amend", "modify",
        "close", "open", "flatten", "liquidate", "enter", "exit", "post", "put", "execute",
    }
)  # fmt: skip
TRADE_NOUNS = frozenset({"order", "orders", "position", "positions", "trade", "trades", "intent"})
FUNDS_MOVEMENT = frozenset({"withdraw", "withdrawal", "withdrawals", "withdrawing"})
# A trade verb makes a trade name when a noun follows it within this many words
# (``place_limit_order`` is 2, ``create_stop_limit_order`` 3, ``send_reduce_only_market_order`` 4).
TRADE_NOUN_WINDOW = 4
# The other way round (``order_place``, ``orders_cancel``): a noun, then a write verb at most two
# words on. ``open`` and ``close`` are left out here on purpose: ``position_open`` and
# ``trade_closed_at`` are the usual spellings of a READ of state, and ``close_position`` is found
# the normal way.
NOUN_FIRST_WINDOW = 2
NOUN_FIRST_VERBS = frozenset(
    {
        "place", "submit", "send", "create", "new", "cancel", "replace", "amend", "modify",
        "flatten", "liquidate",
    }
)  # fmt: skip
# A bulk write has no noun: ``cancel_all`` is "cancel every order", ``close_all`` is "close every
# position". A plain ``cancel_task`` or ``close_session`` stays clean (the hub cancels tasks).
BULK_VERBS = frozenset({"cancel", "close", "flatten", "liquidate", "amend"})
BULK_WORDS = frozenset({"all", "everything"})
# A change of the account configuration that an order path owns: ``set_leverage``,
# ``change_margin_type``, ``switch_position_mode``. Reads (``fetch_leverage``) are not named here.
SETTING_VERBS = frozenset(
    {"set", "change", "adjust", "modify", "update", "switch", "toggle", "enable", "disable"}
)
SETTING_PHRASES = (
    ("leverage",), ("margin", "type"), ("margin", "mode"), ("position", "mode"),
    ("position", "side"), ("multi", "assets"),
)  # fmt: skip
# Names under which a string argument is used as an attribute name (``getattr(client, 'x')``).
ATTRIBUTE_BY_NAME = frozenset(
    {"getattr", "hasattr", "setattr", "delattr", "attrgetter", "methodcaller"}
)
# Components that later phases own (ARCHITECTURE section 9, GLOSSARY 2.2). Step 1b has none.
LATER_PHASE_CLASSES = frozenset(
    {
        "BinanceAdapter", "ExchangeAdapter", "HttpTransport", "PaperBroker", "SimExchange",
        "ExecEngine", "OMS", "Guard", "RiskEngine", "Portfolio", "ToolGateway", "Gateway",
        "Vault", "Audit", "AdminApi", "Notify", "Scheduler", "Evidence", "Router", "ProvMgr",
        "Learn", "LabCtl", "Promo", "OppEngine", "Recon", "EmergencyJournal", "Timers", "Bus",
        # the multi-venue build (.cache/mv-design/PLAN.md, task MV0): reserved for MV12 to MV23
        "VenueRouter", "VenueRegistry", "VenueSupervisor", "LinearVenueHub", "BybitTradeFace",
        "OkxTradeFace", "TwoLegCoordinator", "VenueEventReader",
        # the Kraken build (.cache/kr-design/PLAN.md, task KR0): reserved for KR16 and KR17
        "KrakenTradeFace", "KrakenUserStream",
        # Phase 10 OP0: reserve the single plan/arming/fire/exit ownership.
        "TriggerEngine", "PlanBook", "ArmingBook", "FastLane", "ExitEngine",
    }
)  # fmt: skip
_FILLED_IN = re.compile(r"Filled in:(?P<text>.*?)(?:\n(?=\S)|\Z)", re.DOTALL)

# SCOPE-STREAM (Phase 3, AR-P-03). Phase 3 reads PUBLIC market data only, so no src file may even
# NAME the private side of the exchange: a listenKey, the user-data stream, a /private stream
# path, the ws-fapi order host, the order-capable methods of the WebSocket API, or an HTTP write
# verb. The scan covers string constants WITHOUT whitespace (a path, a host, a method name or an
# HTTP verb is one token; a sentence is prose) and identifiers. The whitespace restriction is
# deliberate: with it src/ has no finding, without it the probe sentences of
# src/trader/sys/preflight/report.py that say "listenKey" are five (LIVE 2026-10-10). Docstrings
# are never scanned. Patterns are case-insensitive except the verbs, which are compared whole.
_STREAM_STRING = re.compile(
    r"(?i)listen[-_.]?key|user[-_.]?data[-_.]?stream|/private\b|ws-fapi"
    r"|\border\.(place|modify|cancel|status)\b|\balgoorder\.|account\.position|\bsession\.logon"
    # the Bybit trade WebSocket operations (multi-venue plan, task MV0, check K5)
    r"|\border\.(create|amend|create-batch|amend-batch|cancel-batch)\b"
    # the Kraken private WebSocket (Kraken plan, task KR0): the fields and feeds of an
    # authenticated subscription. The feed words are matched as Kraken spells them, in lower case:
    # in upper case they are the names of guard codes and limit keys ("GUARD.OPEN_POSITIONS",
    # "OPEN_POSITIONS"). The bare feed word open_orders is matched only inside a feed field
    # (_KRAKEN_FRAME below), because it is also the Phase 2 READ name of the Binance
    # working-orders query (six constants of src, EXECUTION 10); every authenticated Kraken
    # subscription carries original_challenge and signed_challenge, which are matched alone, here
    # and as identifiers (_STREAM_IDENTIFIER). Both narrowings of the plan's text (case and the
    # bare open_orders) are recorded for the lead in the KR0 review.
    r"|(?-i:\b(?:original_challenge|signed_challenge|open_orders_verbose|open_positions"
    r"|account_log|notifications_auth)\b)"
)
# The Kraken private WebSocket frames as JSON text (Kraken plan, task KR0, and its review): the
# challenge login and a subscription to a private feed ([J] "Private WS": open_orders,
# open_orders_verbose, fills, open_positions, balances, account_log, notifications_auth; the DOC
# catalogue also spells open_position and notifications). These are matched with or without white
# space (``json.dumps`` writes ``": "``), because a frame is not prose.
_KRAKEN_PRIVATE_FEEDS = frozenset(
    {
        "open_orders", "open_orders_verbose", "fills", "open_positions", "open_position",
        "balances", "account_log", "notifications_auth", "notifications",
    }
)  # fmt: skip
_KRAKEN_FRAME = re.compile(
    r"(?i)[\"']event[\"']\s*:\s*[\"']challenge[\"']"
    r"|[\"']feed[\"']\s*:\s*[\"'](?:" + "|".join(sorted(_KRAKEN_PRIVATE_FEEDS)) + r")[\"']"
)
# The same frames written as Python data (a dict display, keyword arguments or a subscript
# assignment): a key on the left, the constant it must never be paired with on the right.
_KRAKEN_FRAME_PAIRS: Mapping[str, frozenset[str]] = MappingProxyType(
    {"event": frozenset({"challenge"}), "feed": _KRAKEN_PRIVATE_FEEDS}
)
_STREAM_WRITE_VERBS = frozenset({"POST", "PUT", "DELETE", "PATCH"})
_STREAM_IDENTIFIER = re.compile(
    r"(?i)listen_?key|user_?data_?stream"
    # the challenge fields of an authenticated Kraken subscription (Kraken plan, task KR0, and its
    # review: ``dict(original_challenge=c)`` and ``frame.signed_challenge`` hold no constant)
    r"|original_?challenge|signed_?challenge"
)
# The REST write paths of the exchange (review of 2026-10-10: none of them was caught outside the
# transport package). Only the path forms are named, never a bare ``leverage`` or ``marginType``,
# which are field names of the READ models (``symbolConfig``); ``v1/leverageBracket``,
# ``v1/openOrders``, ``v1/orderAmendment`` and ``v1/positionMargin/history`` are reads and clear.
_STREAM_WRITE_PATH = re.compile(
    r"(?i)\bv\d+/(?:order|batchorders|allopenorders|leverage|margintype|countdowncancelall"
    r"|algoorder|positionmargin(?!/history))\b"
)
# The Bybit V5 and OKX V5 APIs (multi-venue plan, task MV0, check K5), DENY BY DEFAULT. Task MV0
# first listed the venue write paths one by one; the mutation review MUT-MV-01 then ran the rules
# over the 142 "POST /api/v5/..." paths of the saved OKX doc copy and 117 of them (sub-account
# transfers, fiat withdrawals, convert, loans, spread and bot orders, API key changes) were caught
# by no rule. So every path of these APIs is a finding unless it is a named READ below: a group
# that holds only public reads, or one exact read endpoint. A path is found in any constant without
# white space (a bare path, a full URL, upper case, with a query string); a path with a ``..``
# segment, the bare base path (``/api/v5``, ``/v5/``) and a ``ws/v5`` route other than the public
# one are findings too. The reads that share their path with a write (Bybit v5/order/realtime and
# v5/order/history, the OKX GET api/v5/trade/order) are NOT listed: each needs an exact grant of
# the task that owns it. The OKX ``/ws/v5/business`` route is granted EXACTLY (no path under it) by
# task MV5, which names it (``StreamRoute.OKX_BUSINESS``: the public candles of MV8); the private
# algo-order channels it also carries need a login, which the stream seam cannot send. A row is
# added here only by the task of the plan that names that read (plan section 5.1, law 9);
# tests/unit/boundary/test_scope_mv_rule.py pins these tables and checks every one of the 142 OKX
# POST paths against them.
_VENUE_PATH = re.compile(r"(?i)(?<![\w.-])(?P<prefix>(?:api|ws)/)?v5(?P<rest>(?:/[\w.-]*)*)")
VENUE_READ_GROUPS: Mapping[str, frozenset[str]] = MappingProxyType(
    {
        # Bybit V5 REST and WebSocket (``/v5/...``): market data and the public stream routes
        "": frozenset({"market", "public"}),
        # OKX V5 REST (``/api/v5/...``): public data, market data and the announcements
        "api/": frozenset({"public", "market", "support"}),
        # OKX V5 WebSocket (``/ws/v5/...``): the public route only (``business`` carries the
        # private algo-order channels as well, ``private`` the account)
        "ws/": frozenset({"public"}),
    }
)
VENUE_READS: Mapping[str, frozenset[str]] = MappingProxyType(
    {
        "": frozenset(
            {
                "announcements/index", "system/status", "position/list",
                "account/wallet-balance", "account/fee-rate", "account/info", "user/query-api",
            }
        ),
        "api/": frozenset(
            {
                "system/status", "account/balance", "account/positions", "account/config",
                "account/trade-fee", "trade/orders-pending", "trade/orders-history",
                "trade/orders-algo-pending", "trade/fills", "asset/balances",
            }
        ),
        "ws/": frozenset({"business"}),
    }
)  # fmt: skip


# The Kraken Derivatives APIs (Kraken plan .cache/kr-design/PLAN.md, task KR0), DENY BY DEFAULT on
# the lesson of MUT-MV-01 (an enumerated write list leaks): every constant without white space
# that holds a path of the four Kraken Derivatives services (the trading API
# ``derivatives/api/vN``, the history API ``api/history/vN``, the key-check API ``api/auth/vN`` and
# the charts API ``api/charts/vN``; bare, inside a URL, in upper case or with a query string) is a
# SCOPE-STREAM finding unless it is a named READ: a read group (every path under it) or one exact
# read endpoint. A bare base, a ``..`` segment, every version that the tables do not name (every
# ``derivatives/api/v4`` path among them) and every other ``api/auth/v1`` path are findings. The
# reads that share a path with a write (GET and PUT ``leveragepreferences`` and
# ``pnlpreferences``; GET ``self-trade-strategy``, whose PUT the plan's safe-box rows [J] refuse by
# name, so it is not listed either) and the read sent by POST (``orders/status``) are NOT listed:
# each needs an exact grant of the task that owns it (KR7, KR16, KR19). A row is added here only
# by the task of the Kraken plan that names that read (plan section 5.1, law 11);
# tests/unit/boundary/test_scope_kr_rule.py pins these tables and checks every write and refused
# path of the plan's safe-box rows ([J]) and of the saved DOC copies against them.
# The review of KR0 closed the forms that escaped the first rule:
# - a path runs to white space, a quote, ``?``, ``#``, ``<`` or ``>``, and a segment holding any
#   character other than a letter, a digit, ``_``, ``.`` or ``-`` is a finding (``%2F``,
#   ``%2e%2e``, ``;``, a backslash or ``:`` could hide a traversal behind a read group);
# - a doubled separator inside the base (``derivatives//api/v3``) is a finding;
# - the Kraken spot funding API ``funding/vN`` (law 4 as amended by KR AMENDMENT FV: never a
#   withdrawal or address path) is a base without reads, so every path of it is a finding (the
#   classic spot paths ``/0/private/...`` are findings of ``/private`` above);
# - in the files of ``KRAKEN_PATH_FILES`` the signing form of a trading path (``endpointPath``,
#   ``/api/v3/<name>``: the trading path without ``/derivatives``, DOC futures REST
#   "Endpoint Path") is judged by the ``derivatives/api/v3`` tables. Elsewhere ``api/v3`` is
#   the Binance spot API, whose reads the FV plan adds (.cache/fv-design/PLAN.md task FV13).
_KRAKEN_PATH = re.compile(
    r"(?i)(?<![\w.-])(?P<base>derivatives/+api/+v[0-9]+|api/+history/+v[0-9]+"
    r"|api/+auth/+v[0-9]+|api/+charts/+v[0-9]+|funding/+v[0-9]+)"
    r"(?P<rest>(?:/[^/\s?#\"'<>]*)*)"
)
_KRAKEN_SIGNING_PATH = re.compile(r"(?i)(?<![\w.-])(?P<base>api/+v3)(?P<rest>(?:/[^/\s?#\"'<>]*)*)")
_KRAKEN_SIGNING_BASE = "derivatives/api/v3"
"""The trading API, whose tables judge the signing form ``api/v3/<name>``."""
_KRAKEN_SEGMENT = re.compile(r"[\w.-]+")
KRAKEN_PATH_FILES = ("src/trader/adapters/kraken/",)
"""The files in which the signing form ``api/v3/<name>`` is a Kraken path (finding labels start
with one of these). The Kraken safe-box rows (KR15) add their files here in the task that writes
them (plan law 11)."""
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
                "openorders", "fills", "notifications", "trading/instruments",
            }
        ),
        "api/history/v3": frozenset(
            {"executions", "orders", "triggers", "positions", "account-log"}
        ),
        "api/auth/v1": frozenset({"api-keys/v3/check"}),
        "api/charts/v1": frozenset(),
    }
)  # fmt: skip


def kraken_path_denied(text: str, *, signing: bool = False) -> bool:
    """True if ``text`` names a path of the Kraken Derivatives APIs (or of the Kraken spot funding
    API) that is not a listed READ.

    A base that the tables do not name (another version, the funding API) admits nothing. With
    ``signing`` (a file of ``KRAKEN_PATH_FILES``), the signing form ``api/v3/<name>`` is judged
    as ``derivatives/api/v3/<name>``.
    """
    matches = [
        (match["base"], match["base"].lower(), match["rest"])
        for match in _KRAKEN_PATH.finditer(text)
    ]
    if signing:
        matches += [
            (match["base"], _KRAKEN_SIGNING_BASE, match["rest"])
            for match in _KRAKEN_SIGNING_PATH.finditer(text)
        ]
    for written, base, rest in matches:
        if "//" in written:
            return True
        segments = [part.lower() for part in rest.split("/") if part not in {"", "."}]
        if (
            not segments
            or ".." in segments
            or not all(_KRAKEN_SEGMENT.fullmatch(part) for part in segments)
        ):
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


def venue_path_denied(text: str) -> bool:
    """True if ``text`` names a path of the Bybit or OKX V5 API that is not a listed READ.

    A bare word ``v5`` (no slash before or after it) is not a path.
    """
    for match in _VENUE_PATH.finditer(text):
        prefix = (match["prefix"] or "").lower()
        rest = match["rest"]
        slash_before = match.start() > 0 and text[match.start() - 1] == "/"
        if not prefix and not rest and not slash_before:
            continue
        segments = [part.lower() for part in rest.split("/") if part not in {"", "."}]
        if ".." in segments or not segments:
            return True
        if segments[0] in VENUE_READ_GROUPS[prefix]:
            continue
        if "/".join(segments) not in VENUE_READS[prefix]:
            return True
    return False


_STREAM_WRITE_NAME = re.compile(
    r"(?i)cancelallopenorders|allopenorders|countdowncancelall|neworder|batchorders"
    # the bulk and batch names of Bybit and OKX (multi-venue plan, task MV0)
    r"|cancel-all|mass-cancel|cancel-all-after|disconnected-cancel-all|create-batch|batch-orders"
    # the Kraken write names (Kraken plan, task KR0): orders, bulk cancels, the dead man's switch,
    # the withdrawal to the spot wallet, the unwind queue and the assignment program
    r"|sendorder|editorder|cancelorder|batchorder|cancelallorders(?:after)?|withdrawaltospotwallet"
    r"|unwindqueue|assignmentprogram"
)
# Calls whose receiver is named like an HTTP client, session or connection and whose method is a
# write verb (``client.post(url)``, ``self._http.delete(url)``). ``put`` is included for these
# receivers only: ``queue.put`` is legitimate in the hub. ``Vault.delete`` and ``Store`` calls
# have other receivers.
_HTTP_WRITE_METHODS = frozenset({"post", "put", "patch", "delete"})
_HTTP_RECEIVER_WORDS = frozenset(
    {"client", "session", "http", "https", "conn", "connection", "transport", "api", "rest"}
)
# Calls that take the HTTP method as a plain string, whatever its case (``request('post', url)``).
_HTTP_REQUEST_CALLS = frozenset({"request", "send", "stream", "urlopen", "fetch"})
_WHITESPACE = re.compile(r"\s")
# What a replacement field of an f-string stands for when the constant pieces are glued together:
# one character that is not white space (a URL host) for the URL rule, nothing for the stream rule
# (``f'listen{x}Key'`` with an empty field is ``listenKey``).
_FIELD_PLACEHOLDER = "\x00"
_TOKEN_SPLIT = re.compile(r"_|(?<=[a-z0-9])(?=[A-Z])")
# AST node types that bind or use an identifier, and the fields that hold it (Global and Nonlocal
# hold a list and are handled apart).
_IDENTIFIER_FIELDS: tuple[tuple[type[ast.AST], tuple[str, ...]], ...] = (
    (ast.FunctionDef, ("name",)),
    (ast.AsyncFunctionDef, ("name",)),
    (ast.ClassDef, ("name",)),
    (ast.Name, ("id",)),
    (ast.Attribute, ("attr",)),
    (ast.arg, ("arg",)),
    (ast.keyword, ("arg",)),
    (ast.alias, ("name", "asname")),
    (ast.ImportFrom, ("module",)),
    (ast.ExceptHandler, ("name",)),
    (ast.MatchAs, ("name",)),
    (ast.MatchStar, ("name",)),
    (ast.MatchMapping, ("rest",)),
    (ast.TypeVar, ("name",)),
    (ast.ParamSpec, ("name",)),
    (ast.TypeVarTuple, ("name",)),
)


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
        "src/trader/admin/ctl/public_settings.py", "SCOPE-URL", "literal 'https://fapi.binance.com'",
        f"{_PHASE_2}; BX-ENV-01", "the production futures host (BX-CFG-01: composition root only)",
    ),
    Grant(
        "src/trader/admin/ctl/public_settings.py", "SCOPE-URL", "literal 'https://api.binance.com'",
        f"{_PHASE_2}; BX-SEC-05", "the host of apiRestrictions (composition root only)",
    ),
    Grant(
        "src/trader/admin/ctl/public_settings.py", "SCOPE-URL", "literal 'https://dapi.binance.com'",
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

_PHASE_3 = "ARCHITECTURE AR-P-03"

# Phase 3 (AR-P-03, market data: PUBLIC streams and REST, READ ONLY), approved by the user on
# 2026-10-10. Each task of the phase appends the exact findings its own files produce, with the
# finding text taken from the scanner, ``_PHASE_3`` and the owning document ids in the ``document``
# field. Today: the single module that imports websockets (task T3) and the two production
# stream hosts of the market composition root (task T16). SCOPE-TRADE, SCOPE-CRED,
# SCOPE-PROC, SCOPE-LATER and SCOPE-STREAM are never granted in this phase
# (tests/architecture/test_tripwires.py pins it for every grant that is not a Phase 2 row).
PHASE_3_GRANTS: tuple[Grant, ...] = (
    # --- the WebSocket stream transport: the only module that imports websockets (AR-D-06) ---
    Grant(
        f"{_TRANSPORT}/ws_transport.py", "SCOPE-NET", "imports websockets",
        f"{_PHASE_3}; AR-D-06; AR-T-05",
        "the only module that speaks WebSocket; read-only public streams",
    ),
    # --- the production stream hosts: fixed in code, in the market composition root ---
    Grant(
        "src/trader/admin/ctl/market_real_wiring.py", "SCOPE-URL",
        "literal 'wss://fstream.binance.com'",
        f"{_PHASE_3}; BX-ENV-01; AR-D-06",
        "the production USD-M stream host (BX-CFG-01: composition root only, no option)",
    ),
    Grant(
        "src/trader/admin/ctl/market_real_wiring.py", "SCOPE-URL",
        "literal 'wss://dstream.binance.com'",
        f"{_PHASE_3}; BX-ENV-01; AR-D-06",
        "the production COIN-M stream host (BX-CFG-01: composition root only, no option)",
    ),
)  # fmt: skip

# Packages whose docstring names Phase 3 as the owner and that may therefore hold code now.
# `trader.sys` itself stays docstring-only; `trader.sys.marketcheck` does not exist yet (the task
# that creates it gives it a docstring that names Phase 3, which the tripwire tests then check).
PHASE_3_PACKAGES = frozenset(
    {"trader.marketdata", "trader.sys.marketcheck", "trader.admin.ctl.marketcheck"}
)

# Phase 4 (AR-P-04, the risk engine: decision logic only, no order, no network, no new signed
# request), taken on 2026-10-15 (docs/spec/readme-answers.md, row "Phase 4 plan and its
# defaults"). The table starts empty (Phase 4 plan, task R0). Task R11 appends exactly two
# SCOPE-LATER rows, each with "ARCHITECTURE AR-P-04" in the document field: class RiskEngine in
# src/trader/risk/engine.py and class Portfolio in src/trader/risk/portfolio.py. No SCOPE-TRADE,
# SCOPE-CRED, SCOPE-PROC, SCOPE-NET, SCOPE-URL or SCOPE-STREAM row is ever granted in this phase
# (tests/architecture/test_tripwires.py pins both: the restricted rows by identity and the rules
# of every row). A row for a file that does not exist yet fails the stale-grant test.
# Both rows exist now: the risk gate RiskEngine and the read-only book metrics Portfolio (task
# R11-C9). The table is complete for the phase (Phase 4 plan V: exactly two restricted grants).
PHASE_4_GRANTS: tuple[Grant, ...] = (
    Grant(
        "src/trader/risk/engine.py",
        "SCOPE-LATER",
        "class RiskEngine",
        "ARCHITECTURE AR-P-04",
        "R11 risk gate: decides and reserves in its memory store; it never sends an order",
    ),
    Grant(
        "src/trader/risk/portfolio.py",
        "SCOPE-LATER",
        "class Portfolio",
        "ARCHITECTURE AR-P-04",
        "R11 read-only book metrics (P4:1139, H5-12); it writes, reserves and sends nothing",
    ),
)

# The package whose docstring names Phase 4 as the owner and that may therefore hold code now.
# The L0 risk modules live in trader_domain (a Step 1b package) as src/trader_domain/risk_*.py;
# tests/architecture/test_risk_static.py scans both places.
PHASE_4_PACKAGES = frozenset({"trader.risk"})

# OP0 opens pure plan coordination homes, without any restricted capability.
_PHASE_10 = "ARCHITECTURE AR-P-10"
_PHASE_11 = "ARCHITECTURE AR-P-11"
PHASE_10_PACKAGES = frozenset({"trader.intel", "trader.plans"})
PHASE_11_PACKAGES: frozenset[str] = frozenset()
PHASE_10_GRANTS: tuple[Grant, ...] = ()
PHASE_11_GRANTS: tuple[Grant, ...] = ()
PHASE_19_PACKAGES = frozenset({"trader.sys.power"})
PHASE_19_GRANTS: tuple[Grant, ...] = ()

# Phase 5 E0 opens only its named homes. A task must add each actual finding explicitly;
# opening a package grants no trading, private-stream, credential or network operation.
_PHASE_5 = "ARCHITECTURE AR-P-05"
PHASE_5_PACKAGES = frozenset(
    {
        "trader.execution", "trader.recon", "trader.bus", "trader.adapters.sim",
        "trader.adapters.paper", "trader.admin.api", "trader.admin.audit", "trader.sys.control",
    }
)  # fmt: skip
# E17/Source17 native original-history composition, no configuration publisher.
# The admin package remains closed; no sibling or capability is granted.
PHASE_5_MODULE_HOMES = frozenset({"trader/admin/native_configuration.py"})
PHASE_5_GRANTS: tuple[Grant, ...] = (
    Grant(
        "src/trader/adapters/binance/trade_endpoints.py",
        "SCOPE-STREAM",
        "literal '/dapi/v1/algoOrder'",
        "ARCHITECTURE AR-P-05 E8; P5 AMENDMENT 5; Core keyless request builders",
        "Exact builder data or gate bridge only; mandatory E8 AST guard; no HTTP/signing.",
    ),
    Grant(
        "src/trader/adapters/binance/trade_endpoints.py",
        "SCOPE-STREAM",
        "literal '/dapi/v1/leverage'",
        "ARCHITECTURE AR-P-05 E8; P5 AMENDMENT 5; Core keyless request builders",
        "Exact builder data or gate bridge only; mandatory E8 AST guard; no HTTP/signing.",
    ),
    Grant(
        "src/trader/adapters/binance/trade_endpoints.py",
        "SCOPE-STREAM",
        "literal '/dapi/v1/marginType'",
        "ARCHITECTURE AR-P-05 E8; P5 AMENDMENT 5; Core keyless request builders",
        "Exact builder data or gate bridge only; mandatory E8 AST guard; no HTTP/signing.",
    ),
    Grant(
        "src/trader/adapters/binance/trade_endpoints.py",
        "SCOPE-STREAM",
        "literal '/dapi/v1/order'",
        "ARCHITECTURE AR-P-05 E8; P5 AMENDMENT 5; Core keyless request builders",
        "Exact builder data or gate bridge only; mandatory E8 AST guard; no HTTP/signing.",
    ),
    Grant(
        "src/trader/adapters/binance/trade_endpoints.py",
        "SCOPE-STREAM",
        "literal '/fapi/v1/algoOrder'",
        "ARCHITECTURE AR-P-05 E8; P5 AMENDMENT 5; Core keyless request builders",
        "Exact builder data or gate bridge only; mandatory E8 AST guard; no HTTP/signing.",
    ),
    Grant(
        "src/trader/adapters/binance/trade_endpoints.py",
        "SCOPE-STREAM",
        "literal '/fapi/v1/leverage'",
        "ARCHITECTURE AR-P-05 E8; P5 AMENDMENT 5; Core keyless request builders",
        "Exact builder data or gate bridge only; mandatory E8 AST guard; no HTTP/signing.",
    ),
    Grant(
        "src/trader/adapters/binance/trade_endpoints.py",
        "SCOPE-STREAM",
        "literal '/fapi/v1/marginType'",
        "ARCHITECTURE AR-P-05 E8; P5 AMENDMENT 5; Core keyless request builders",
        "Exact builder data or gate bridge only; mandatory E8 AST guard; no HTTP/signing.",
    ),
    Grant(
        "src/trader/adapters/binance/trade_endpoints.py",
        "SCOPE-STREAM",
        "literal '/fapi/v1/order'",
        "ARCHITECTURE AR-P-05 E8; P5 AMENDMENT 5; Core keyless request builders",
        "Exact builder data or gate bridge only; mandatory E8 AST guard; no HTTP/signing.",
    ),
    Grant(
        "src/trader/adapters/binance/trade_endpoints.py",
        "SCOPE-STREAM",
        "literal 'DELETE'",
        "ARCHITECTURE AR-P-05 E8; P5 AMENDMENT 5; Core keyless request builders",
        "Exact builder data or gate bridge only; mandatory E8 AST guard; no HTTP/signing.",
    ),
    Grant(
        "src/trader/adapters/binance/trade_endpoints.py",
        "SCOPE-STREAM",
        "literal 'POST'",
        "ARCHITECTURE AR-P-05 E8; P5 AMENDMENT 5; Core keyless request builders",
        "Exact builder data or gate bridge only; mandatory E8 AST guard; no HTTP/signing.",
    ),
    Grant(
        "src/trader/adapters/binance/trade_endpoints.py",
        "SCOPE-STREAM",
        "literal 'PUT'",
        "ARCHITECTURE AR-P-05 E8; P5 AMENDMENT 5; Core keyless request builders",
        "Exact builder data or gate bridge only; mandatory E8 AST guard; no HTTP/signing.",
    ),
    Grant(
        "src/trader_domain/binance_write.py",
        "SCOPE-STREAM",
        "literal 'newOrderRespType'",
        "ARCHITECTURE AR-P-05 E8/E11; P5 AMENDMENT 5; PR20 review M1; the one pure request builder",
        "Exact builder data only (moved unchanged from the face so TX1 storage and the face "
        "share one builder); mandatory E8 AST guard; no I/O, HTTP or signing.",
    ),
    Grant(
        "src/trader/adapters/binance/trade_face.py",
        "SCOPE-TRADE",
        "defines submit_order",
        "ARCHITECTURE AR-P-05 E8; P5 AMENDMENT 5; Core keyless request builders",
        "Exact builder data or gate bridge only; mandatory E8 AST guard; no HTTP/signing.",
    ),
    Grant(
        "src/trader/adapters/binance/trade_face.py",
        "SCOPE-TRADE",
        "defines cancel_order",
        "ARCHITECTURE AR-P-05 E8; P5 AMENDMENT 5; Core keyless request builders",
        "Exact builder data or gate bridge only; mandatory E8 AST guard; no HTTP/signing.",
    ),
    Grant(
        "src/trader/adapters/binance/trade_face.py",
        "SCOPE-TRADE",
        "defines amend_order",
        "ARCHITECTURE AR-P-05 E8; P5 AMENDMENT 5; Core keyless request builders",
        "Exact builder data or gate bridge only; mandatory E8 AST guard; no HTTP/signing.",
    ),
    Grant(
        "src/trader/adapters/binance/trade_face.py",
        "SCOPE-TRADE",
        "defines set_leverage",
        "ARCHITECTURE AR-P-05 E8; P5 AMENDMENT 5; Core keyless request builders",
        "Exact builder data or gate bridge only; mandatory E8 AST guard; no HTTP/signing.",
    ),
    Grant(
        "src/trader/adapters/binance/trade_face.py",
        "SCOPE-TRADE",
        "defines set_margin_type",
        "ARCHITECTURE AR-P-05 E8; P5 AMENDMENT 5; Core keyless request builders",
        "Exact builder data or gate bridge only; mandatory E8 AST guard; no HTTP/signing.",
    ),
    Grant(
        "src/trader/adapters/base/sbox_client.py",
        "SCOPE-NET",
        "calls open_unix_connection",
        _PHASE_5 + " E7; P5 AMENDMENT 5; SI4.4; keyless local Unix client",
        "One fixed pathname connection, covered by the same mandatory exact Unix context guard.",
    ),
    Grant(
        "src/trader/adapters/base/sbox_client.py",
        "SCOPE-NET",
        "imports socket",
        _PHASE_5 + " E7; P5 AMENDMENT 5; SI4.4; keyless local Unix client",
        "Only the fixed sbox.sock and actual SO_PEERCRED before bytes; "
        "mandatory AST context guard excludes TCP, signing and credentials.",
    ),
    Grant(
        "src/trader_domain/recon_model.py",
        "SCOPE-STREAM",
        "identifier ListenKeyExpired",
        _PHASE_5 + " E3/E5; RC12 native DATA expiry notification consumer",
        "Only the four frozen import/type-union/type-tuple/FULL_RESYNC isinstance contexts; "
        "mandatory AST guard refuses constructors, aliases, rebinding and extra uses; "
        "no stream I/O.",
    ),
    Grant(
        "src/trader/execution/engine.py",
        "SCOPE-LATER",
        "class ExecEngine",
        _PHASE_5 + " E11; section 2 steps 3-7; approved entry to plan, TX1, dispatch and OMS",
        "Exact ExecEngine definition; injected admission, journal, face and OMS ports only, "
        "no risk arithmetic, signing, network or trading-authority capability.",
    ),
    Grant(
        "src/trader/execution/guard.py",
        "SCOPE-LATER",
        "class Guard",
        _PHASE_5 + " E12; EXECUTION 9.4; the protective job runner",
        "Exact Guard definition; ExecEngine system writes only (reduce-only, cancel by own id), "
        "no risk evaluation, margin, signing, network or trading-authority capability.",
    ),
    Grant(
        "src/trader/recon/recon.py",
        "SCOPE-LATER",
        "class Recon",
        _PHASE_5 + " E13; PLAN 7; the reconciliation runtime, loops L-A..L-J",
        "Exact Recon definition; injected VenueReads, recon_model decisions and the repair "
        "executor only, no write port, signing, network or trading-authority capability.",
    ),
    Grant(
        "src/trader/admin/api/api.py",
        "SCOPE-LATER",
        "class AdminApi",
        _PHASE_5 + " E17; PLAN 4.3 with AMENDMENT 5; the core.sock admin verbs",
        "Exact AdminApi definition; the 4.3 peer matrix, audit-first authority and injected "
        "ControlDesk, resume, limits, recon and read ports only; no order, signing or network.",
    ),
    Grant(
        "src/trader/admin/ctl/core.py",
        "SCOPE-NET",
        "calls open_unix_connection",
        _PHASE_5 + " E17; the minimal ctl core group, a core.sock client",
        "One local core.sock connection per command through the root wrapper; no remote host.",
    ),
    Grant(
        "src/trader/execution/oms.py",
        "SCOPE-LATER",
        "class OMS",
        _PHASE_5 + " E11; M61; atomic order evidence, fills and durable effect producer",
        "Exact OMS definition; existing single-writer Store and outbox only, "
        "no effect execution, signing, network or trading-authority capability.",
    ),
    Grant(
        "src/trader/admin/audit/audit.py",
        "SCOPE-LATER",
        "class Audit",
        _PHASE_5 + " E4; AR-DB-03; per-file durable audit chain",
        "Exact E4 Audit definition only, no credential, process or trading capability.",
    ),
    Grant(
        "src/trader/bus/outbox.py",
        "SCOPE-LATER",
        "class Bus",
        _PHASE_5 + " E11; AR-E-04; durable internal outbox delivery",
        "Exact Bus definition; cursor acknowledgement after consumer success only, "
        "no exchange input replay, process startup or trading authority.",
    ),
    Grant(
        "src/trader/bus/timers.py",
        "SCOPE-LATER",
        "class Timers",
        _PHASE_5 + " E11; AR-E-01; the one monotonic deadline heap",
        "Exact Timers definition; injected monotonic clock only, no sleep, thread, event loop, "
        "process or trading authority.",
    ),
    Grant(
        "src/trader/execution/ejournal.py",
        "SCOPE-LATER",
        "class EmergencyJournal",
        _PHASE_5 + " E5; EX-15/16; SC9.2; physical emergency journal",
        "Exact E5 EmergencyJournal definition only, no trading or authority capability.",
    ),
    Grant(
        "src/trader_domain/venue_ports.py",
        "SCOPE-TRADE",
        "defines amend_order",
        _PHASE_5 + " C-19; E1; AMEND5",
        "Pure Protocol declaration; exact abstract token-first body is guarded by AST.",
    ),
    Grant(
        "src/trader_domain/venue_ports.py",
        "SCOPE-TRADE",
        "defines cancel_order",
        _PHASE_5 + " C-19; E1; AMEND5",
        "Pure Protocol declaration; exact abstract token-first body is guarded by AST.",
    ),
    Grant(
        "src/trader_domain/venue_ports.py",
        "SCOPE-TRADE",
        "defines set_leverage",
        _PHASE_5 + " C-19; E1; AMEND5",
        "Pure Protocol declaration; exact abstract token-first body is guarded by AST.",
    ),
    Grant(
        "src/trader_domain/venue_ports.py",
        "SCOPE-TRADE",
        "defines set_margin_type",
        _PHASE_5 + " C-19; E1; AMEND5",
        "Pure Protocol declaration; exact abstract token-first body is guarded by AST.",
    ),
    Grant(
        "src/trader_domain/venue_ports.py",
        "SCOPE-TRADE",
        "defines submit_order",
        _PHASE_5 + " C-19; E1; AMEND5",
        "Pure Protocol declaration; exact abstract token-first body is guarded by AST.",
    ),
    Grant(
        "src/trader_domain/user_events.py",
        "SCOPE-STREAM",
        "identifier ListenKeyExpired",
        _PHASE_5 + " E1/E3; PLAN 1061,1131,L-G; AMEND4/5",
        "Pure expiry notification type; exact export/class/kind/union AST context is guarded.",
    ),
    Grant(
        "src/trader_domain/user_events.py",
        "SCOPE-STREAM",
        "literal 'ListenKeyExpired'",
        _PHASE_5 + " E1/E3; PLAN 1061,1131,L-G; AMEND4/5",
        "Pure expiry notification type; exact export/class/kind/union AST context is guarded.",
    ),
    Grant(
        "src/trader_domain/user_events.py",
        "SCOPE-STREAM",
        "literal 'listenKeyExpired'",
        _PHASE_5 + " E1/E3; PLAN 1061,1131,L-G; AMEND4/5",
        "Pure expiry notification type; exact export/class/kind/union AST context is guarded.",
    ),
    Grant(
        "src/trader_domain/exec_journal.py",
        "SCOPE-STREAM",
        "literal 'listenkey'",
        _PHASE_5 + " E2; canonical request forbids credentials; SC9.2; M56",
        "Immutable denylist element only; the mandatory AST guard rejects reads, "
        "storage and calls.",
    ),
    Grant(
        "src/trader/execution/dispatch.py",
        "SCOPE-TRADE",
        "calls amend_order",
        _PHASE_5 + " E11; N2; AMEND5; real native one-shot TX2 dispatch",
        "Exact token-first native port call only after original FULL CREATED-only claim; "
        "existing exec_static keeps construction/calls in this sole home, no signing or HTTP.",
    ),
    Grant(
        "src/trader/execution/dispatch.py",
        "SCOPE-TRADE",
        "calls cancel_order",
        _PHASE_5 + " E11; N2; AMEND5; real native one-shot TX2 dispatch",
        "Exact token-first native port call only after original FULL CREATED-only claim; "
        "existing exec_static keeps construction/calls in this sole home, no signing or HTTP.",
    ),
    Grant(
        "src/trader/execution/dispatch.py",
        "SCOPE-TRADE",
        "calls set_leverage",
        _PHASE_5 + " E11; N2; AMEND5; real native one-shot TX2 dispatch",
        "Exact token-first native port call only after original FULL CREATED-only claim; "
        "existing exec_static keeps construction/calls in this sole home, no signing or HTTP.",
    ),
    Grant(
        "src/trader/execution/dispatch.py",
        "SCOPE-TRADE",
        "calls set_margin_type",
        _PHASE_5 + " E11; N2; AMEND5; real native one-shot TX2 dispatch",
        "Exact token-first native port call only after original FULL CREATED-only claim; "
        "existing exec_static keeps construction/calls in this sole home, no signing or HTTP.",
    ),
    Grant(
        "src/trader/execution/dispatch.py",
        "SCOPE-TRADE",
        "calls submit_order",
        _PHASE_5 + " E11; N2; AMEND5; real native one-shot TX2 dispatch",
        "Exact token-first native port call only after original FULL CREATED-only claim; "
        "existing exec_static keeps construction/calls in this sole home, no signing or HTTP.",
    ),
    Grant(
        "src/trader/adapters/sim/exchange.py",
        "SCOPE-LATER",
        "class SimExchange",
        _PHASE_5 + " E10; RC9.1/AMEND4/5; pure Sim producer",
        "Exact Sim declaration or guarded expiry DATA context; no network/key authority.",
    ),
    Grant(
        "src/trader/adapters/sim/exchange.py",
        "SCOPE-STREAM",
        "identifier LISTENKEY_EXPIRE",
        _PHASE_5 + " E10; RC9.1/AMEND4/5; pure Sim producer",
        "Exact Sim declaration or guarded expiry DATA context; no network/key authority.",
    ),
    Grant(
        "src/trader/adapters/sim/exchange.py",
        "SCOPE-STREAM",
        "identifier ListenKeyExpired",
        _PHASE_5 + " E10; RC9.1/AMEND4/5; pure Sim producer",
        "Exact Sim declaration or guarded expiry DATA context; no network/key authority.",
    ),
    Grant(
        "src/trader/adapters/sim/exchange.py",
        "SCOPE-STREAM",
        "literal 'listenKeyExpired'",
        _PHASE_5 + " E10; RC9.1/AMEND4/5; pure Sim producer",
        "Exact Sim declaration or guarded expiry DATA context; no network/key authority.",
    ),
    Grant(
        "src/trader/adapters/sim/exchange.py",
        "SCOPE-TRADE",
        "defines amend_order",
        _PHASE_5 + " E10; RC9.1/AMEND4/5; pure Sim producer",
        "Exact Sim declaration or guarded expiry DATA context; no network/key authority.",
    ),
    Grant(
        "src/trader/adapters/sim/exchange.py",
        "SCOPE-TRADE",
        "defines cancel_order",
        _PHASE_5 + " E10; RC9.1/AMEND4/5; pure Sim producer",
        "Exact Sim declaration or guarded expiry DATA context; no network/key authority.",
    ),
    Grant(
        "src/trader/adapters/sim/exchange.py",
        "SCOPE-TRADE",
        "defines set_leverage",
        _PHASE_5 + " E10; RC9.1/AMEND4/5; pure Sim producer",
        "Exact Sim declaration or guarded expiry DATA context; no network/key authority.",
    ),
    Grant(
        "src/trader/adapters/sim/exchange.py",
        "SCOPE-TRADE",
        "defines set_margin_type",
        _PHASE_5 + " E10; RC9.1/AMEND4/5; pure Sim producer",
        "Exact Sim declaration or guarded expiry DATA context; no network/key authority.",
    ),
    Grant(
        "src/trader/adapters/sim/exchange.py",
        "SCOPE-TRADE",
        "defines submit_order",
        _PHASE_5 + " E10; RC9.1/AMEND4/5; pure Sim producer",
        "Exact Sim declaration or guarded expiry DATA context; no network/key authority.",
    ),
    Grant(
        "src/trader/adapters/sim/scripts.py",
        "SCOPE-STREAM",
        "identifier LISTENKEY_EXPIRE",
        _PHASE_5 + " E10; RC9.1/AMEND4/5; pure Sim producer",
        "Exact Sim declaration or guarded expiry DATA context; no network/key authority.",
    ),
    Grant(
        "src/trader/adapters/sim/scripts.py",
        "SCOPE-STREAM",
        "literal 'LISTENKEY_EXPIRE'",
        _PHASE_5 + " E10; RC9.1/AMEND4/5; pure Sim producer",
        "Exact Sim declaration or guarded expiry DATA context; no network/key authority.",
    ),
    Grant(
        "src/trader/adapters/paper/venue.py",
        "SCOPE-TRADE",
        "defines amend_order",
        _PHASE_5 + " E15/AMEND4/5; keyless durable Paper producer",
        "Exact Paper declaration/expiry DATA only; no private-stream or network authority.",
    ),
    Grant(
        "src/trader/adapters/paper/venue.py",
        "SCOPE-TRADE",
        "defines cancel_order",
        _PHASE_5 + " E15/AMEND4/5; keyless durable Paper producer",
        "Exact Paper declaration/expiry DATA only; no private-stream or network authority.",
    ),
    Grant(
        "src/trader/adapters/paper/venue.py",
        "SCOPE-TRADE",
        "defines set_leverage",
        _PHASE_5 + " E15/AMEND4/5; keyless durable Paper producer",
        "Exact Paper declaration/expiry DATA only; no private-stream or network authority.",
    ),
    Grant(
        "src/trader/adapters/paper/venue.py",
        "SCOPE-TRADE",
        "defines set_margin_type",
        _PHASE_5 + " E15/AMEND4/5; keyless durable Paper producer",
        "Exact Paper declaration/expiry DATA only; no private-stream or network authority.",
    ),
    Grant(
        "src/trader/adapters/paper/venue.py",
        "SCOPE-TRADE",
        "defines submit_order",
        _PHASE_5 + " E15/AMEND4/5; keyless durable Paper producer",
        "Exact Paper declaration/expiry DATA only; no private-stream or network authority.",
    ),
    Grant(
        "src/trader/adapters/paper/venue.py",
        "SCOPE-STREAM",
        "identifier ListenKeyExpired",
        _PHASE_5 + " E15/AMEND4/5; keyless durable Paper producer",
        "Exact Paper declaration/expiry DATA only; no private-stream or network authority.",
    ),
    Grant(
        "src/trader/adapters/paper/venue.py",
        "SCOPE-STREAM",
        "literal 'listenKeyExpired'",
        _PHASE_5 + " E15/AMEND4/5; keyless durable Paper producer",
        "Exact Paper declaration/expiry DATA only; no private-stream or network authority.",
    ),
)


# L8 opens only the public service composition home. Diagnostics retain Phase 3
# restrictions at their new Admin owner and static Sys compatibility paths above.
LINUX_RUNTIME_PACKAGES = frozenset({"trader.sys.service"})
RUNTIME_GRANTS: tuple[Grant, ...] = (
    Grant(
        "src/trader/sys/service/server.py",
        "SCOPE-NET",
        "imports socket",
        ".cache/linux-design/PLAN.md L8; Linux-only runtime decision",
        "SO_PEERCRED on the local public Core socket; no remote or trading authority",
    ),
    Grant(
        "src/trader/sys/service/server.py",
        "SCOPE-NET",
        "calls open_unix_connection",
        ".cache/linux-design/PLAN.md L8; Linux-only runtime decision",
        "No-body liveness probe before recovery of an owned stale local Core socket",
    ),
    Grant(
        "src/trader/sys/service/server.py",
        "SCOPE-NET",
        "calls start_unix_server",
        ".cache/linux-design/PLAN.md L8; Linux-only runtime decision",
        "Read-only health and market Unix listener for allowed kernel peer UIDs",
    ),
    # P5 AMENDMENT 5 (2160, 2181-2182), SI4/SI5: the default Core
    # composition owns the fixed keyless read/stream channel, never a write.
    Grant(
        "src/trader/sys/service/sbox_channel.py",
        "SCOPE-NET",
        "imports socket",
        ".cache/p5-design/PLAN.md AMENDMENT 5; SI4/SI5 native peer matrix",
        "SO_PEERCRED metadata for the fixed local safe-box peer; no socket factory",
    ),
    Grant(
        "src/trader/sys/service/sbox_channel.py",
        "SCOPE-NET",
        "calls open_unix_connection",
        ".cache/p5-design/PLAN.md AMENDMENT 5; SI4/SI5 native peer matrix",
        "Only /run/trader-sbox/sbox.sock for gate.read and stream.attach; no write authority",
    ),
)


# L6 owns exactly one credential import. Q-SI3-1/A3 retains the CORE Linux vault
# until SI9; this grants no SAFE_BOX import or other credential capability.
LINUX_PORT_GRANTS: tuple[Grant, ...] = (
    Grant(
        "src/trader/admin/vault/fileformat.py",
        "SCOPE-CRED",
        "imports cryptography",
        "readme-answers 2026-10-15 'Windows dropped' and 'Linux port approvals'; "
        "RULES-PRECEDENCE M§56 amendment; ARCHITECTURE AR-P-02",
        "AES-256-GCM sealing of the encrypted local vault",
    ),
)


def apply_grants(findings: list[Violation], grants: tuple[Grant, ...]) -> list[Violation]:
    """The findings that no grant names exactly. Order is kept."""
    return [
        finding
        for finding in findings
        if finding.rule in {"SCOPE-ENV", "SCOPE-PROVCRED"}
        or not any(grant.matches(finding) for grant in grants)
    ]


def unused_grants(findings: list[Violation], grants: tuple[Grant, ...]) -> list[Grant]:
    """The grants that match no finding: a stale grant is a hole waiting for a breach."""
    return [grant for grant in grants if not any(grant.matches(finding) for finding in findings)]


# Rules whose findings Phase 3 never grants: an order or position name, a credential or key
# library, another process, a component of a later phase, and the private side of the exchange.
# The Phase 2 rows of these rules (read of working orders, the Vault, the signer, the interfaces)
# are the only ones that exist; a test pins them one by one (tests/architecture/test_tripwires.py).
RESTRICTED_GRANT_RULES = frozenset(
    {"SCOPE-TRADE", "SCOPE-CRED", "SCOPE-PROC", "SCOPE-LATER", "SCOPE-STREAM"}
)


def new_restricted_grants(earlier: tuple[Grant, ...], grants: tuple[Grant, ...]) -> list[Grant]:
    """The restricted-rule rows of ``grants`` that are not (by identity) a row of ``earlier``.

    Identity, not equality, so that a copy of an old row pasted into a new table is still new.
    """
    return [
        grant
        for grant in grants
        if grant.rule in RESTRICTED_GRANT_RULES and not any(grant is old for old in earlier)
    ]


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
    tables = [
        ("SCOPE-NET", NETWORK_MODULES),
        ("SCOPE-CRED", CREDENTIAL_MODULES),
        ("SCOPE-PROC", PROCESS_MODULES),
    ]
    if label.startswith(PHASE_3_PATH_PREFIXES):
        tables.append(("SCOPE-NET", PHASE_3_BARRED_MODULES))
    for ref in imports:
        for rule, banned in tables:
            hit = _matches(ref.module, banned)
            if hit is not None:
                findings.append(Violation(label, ref.line, rule, f"imports {hit}"))
    return findings


def _dynamic_project_findings(tree: ast.Module, resolver: Resolver, label: str) -> list[Violation]:
    """``importlib.import_module('trader.config')``: grimp and the import contracts cannot see it.

    A literal that names a module of this project is as good as an import statement for the
    boundary, and is not seen by the contracts (Phase 3 review, scope finding F7). Nothing in
    ``src/`` imports a project module by name, so any such call is a finding.
    """
    findings: list[Violation] = []
    for node in ast.walk(tree):
        if not (isinstance(node, ast.Call) and resolver.qualified(node.func) in DYNAMIC_IMPORTERS):
            continue
        first = node.args[0] if node.args else None
        if (
            isinstance(first, ast.Constant)
            and isinstance(first.value, str)
            and top_level(first.value) in PROJECT_PACKAGES
        ):
            findings.append(
                Violation(
                    label, node.lineno, "SCOPE-DYNAMIC", f"imports {first.value[:60]!r} by name"
                )
            )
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
    # A URL assembled in an f-string: the pieces ('wss://' and '/ws') are harmless, the whole is
    # not. A replacement field becomes one non-space character, so the host of 'wss://{host}/ws'
    # is not loopback (Phase 3 review, scope finding F8); a loopback host is still clean.
    for node in ast.walk(tree):
        if isinstance(node, ast.JoinedStr):
            whole = _joined(node, _FIELD_PLACEHOLDER)
            if _URL.search(whole) or _PROVIDER_HOST.search(whole):
                findings.append(
                    Violation(label, node.lineno, "SCOPE-URL", f"literal {whole[:60]!r}")
                )
    return findings


def _words(name: str) -> list[str]:
    """The lower case words of a snake_case, kebab-case or camelCase name."""
    spaced = name.replace("-", "_")
    return [part.lower() for part in _TOKEN_SPLIT.split(spaced) if part]


def _verb_then_noun(words: list[str]) -> bool:
    """A trade verb with a trade noun within ``TRADE_NOUN_WINDOW`` words after it."""
    return any(
        word in TRADE_VERBS
        and not TRADE_NOUNS.isdisjoint(words[index + 1 : index + 1 + TRADE_NOUN_WINDOW])
        for index, word in enumerate(words)
    )


def _noun_then_verb(words: list[str]) -> bool:
    """A trade noun with a write verb within ``NOUN_FIRST_WINDOW`` words after it."""
    return any(
        word in TRADE_NOUNS
        and not NOUN_FIRST_VERBS.isdisjoint(words[index + 1 : index + 1 + NOUN_FIRST_WINDOW])
        for index, word in enumerate(words)
    )


def _bulk_write(words: list[str]) -> bool:
    """``cancel_all``, ``close_all_positions``, ``flatten_all``, ``cancel_everything``."""
    return any(first in BULK_VERBS and second in BULK_WORDS for first, second in pairwise(words))


def _setting_write(words: list[str]) -> bool:
    """``set_leverage``, ``change_margin_type``, ``switch_position_mode`` (one filler word ok)."""
    for index, word in enumerate(words):
        if word not in SETTING_VERBS:
            continue
        for start in (index + 1, index + 2):
            if any(
                tuple(words[start : start + len(phrase)]) == phrase for phrase in SETTING_PHRASES
            ):
                return True
    return False


def _is_trade_name(name: str) -> bool:
    words = _words(name)
    return (
        not FUNDS_MOVEMENT.isdisjoint(words)
        or _verb_then_noun(words)
        or _noun_then_verb(words)
        or _bulk_write(words)
        or _setting_write(words)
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
        elif isinstance(node, ast.ImportFrom | ast.Import):
            # ``from x import cancel_order as c`` hides the name from the call; an upper case name
            # is a constant (the READ endpoint name ``COIN_M_OPEN_ORDERS``), never a function
            leaves = (alias.name.rsplit(".", 1)[-1] for alias in node.names)
            findings.extend(
                Violation(label, node.lineno, "SCOPE-TRADE", f"imports {leaf}")
                for leaf in leaves
                if not leaf.isupper() and _is_trade_name(leaf)
            )
    return findings


def _call_findings(call: ast.Call, resolver: Resolver, label: str) -> list[Violation]:
    name = resolver.qualified(call.func)
    attribute = call.func.attr if isinstance(call.func, ast.Attribute) else None
    plain = call.func.id if isinstance(call.func, ast.Name) else None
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
    called = attribute or plain
    if called is not None and _is_trade_name(called):
        findings.append(Violation(label, call.lineno, "SCOPE-TRADE", f"calls {called}"))
    if name is not None and name.rsplit(".", 1)[-1] in ATTRIBUTE_BY_NAME:
        # ``getattr(client, "cancel_order")`` reaches the method by its name as a string
        findings.extend(
            Violation(label, call.lineno, "SCOPE-TRADE", f"calls {arg.value}")
            for arg in call.args
            if isinstance(arg, ast.Constant) and isinstance(arg.value, str)
            if _is_trade_name(arg.value)
        )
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


def _identifiers(node: ast.AST) -> list[str]:
    """The identifiers that ``node`` binds or uses (see ``_IDENTIFIER_FIELDS``)."""
    found: list[str] = []
    for kind, fields in _IDENTIFIER_FIELDS:
        if isinstance(node, kind):
            values = (getattr(node, field) for field in fields)
            found.extend(value for value in values if isinstance(value, str))
    if isinstance(node, ast.Global | ast.Nonlocal):
        found.extend(node.names)
    if isinstance(node, ast.MatchClass):  # ``case Event(listen_key=x)`` names the attribute
        found.extend(node.kwd_attrs)
    return found


def _joined(node: ast.JoinedStr, field: str) -> str:
    """The constant pieces of an f-string glued together, each replacement field as ``field``."""
    return "".join(
        part.value if isinstance(part, ast.Constant) and isinstance(part.value, str) else field
        for part in node.values
    )


def _folded(node: ast.expr) -> str | bytes | None:
    """The value of a string or bytes constant, or of a ``+`` chain of them; else None."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str | bytes):
        return node.value
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        left, right = _folded(node.left), _folded(node.right)
        if isinstance(left, str) and isinstance(right, str):
            return left + right
        if isinstance(left, bytes) and isinstance(right, bytes):
            return left + right
    return None


def _stream_literal_hit(value: str | bytes) -> bool:
    """True if a constant without whitespace names the private or order side of the exchange, or
    if any constant holds a Kraken private WebSocket frame (a frame is never prose)."""
    text = value if isinstance(value, str) else value.decode("latin-1")
    if _KRAKEN_FRAME.search(text):
        return True
    return not _WHITESPACE.search(text) and bool(
        _STREAM_STRING.search(text)
        or _STREAM_WRITE_PATH.search(text)
        or _STREAM_WRITE_NAME.search(text)
        or text in _STREAM_WRITE_VERBS
        or venue_path_denied(text)
        or kraken_path_denied(text)
    )


def _receiver_words(node: ast.expr) -> list[str]:
    """The words of the name a call is made on: ``self._http_client`` gives http and client."""
    while isinstance(node, ast.Await | ast.Call | ast.Subscript):
        node = node.func if isinstance(node, ast.Call) else node.value
    if isinstance(node, ast.Name):
        return _words(node.id)
    if isinstance(node, ast.Attribute):
        return _words(node.attr)
    return []


def _http_call_findings(call: ast.Call, label: str) -> list[Violation]:
    """``client.post(url)`` and ``request('post', url)``: an HTTP write that no constant names."""
    findings: list[Violation] = []
    func = call.func
    if (
        isinstance(func, ast.Attribute)
        and func.attr.lower() in _HTTP_WRITE_METHODS
        and not _HTTP_RECEIVER_WORDS.isdisjoint(_receiver_words(func.value))
    ):
        findings.append(
            Violation(label, call.lineno, "SCOPE-STREAM", f"http write call {func.attr}")
        )
    called = func.attr if isinstance(func, ast.Attribute) else getattr(func, "id", "")
    if called in _HTTP_REQUEST_CALLS:
        arguments = [*call.args, *(keyword.value for keyword in call.keywords)]
        for argument in arguments:
            value = _folded(argument)
            if value is None:
                continue
            text = value if isinstance(value, str) else value.decode("latin-1")
            if text.upper() in _STREAM_WRITE_VERBS:
                findings.append(
                    Violation(label, argument.lineno, "SCOPE-STREAM", f"literal {value[:60]!r}")
                )
    return findings


def _stream_findings(tree: ast.Module, label: str) -> list[Violation]:
    """SCOPE-STREAM: no string token and no identifier names the private side of the exchange."""
    skip = _docstring_ids(tree)
    folded_children = {
        id(child)
        for node in ast.walk(tree)
        if isinstance(node, ast.BinOp) and _folded(node) is not None
        for child in (node.left, node.right)
    }
    findings: list[Violation] = []
    native_list_type: type[object] = findings.__class__
    native_type = native_list_type.__class__
    for node in ast.walk(tree):
        line = getattr(node, "lineno", 0)
        value = None
        if isinstance(node, ast.Constant) and id(node) not in skip:
            value = _folded(node)
        elif isinstance(node, ast.BinOp) and id(node) not in folded_children:
            value = _folded(node)  # 'PO' + 'ST': the pieces are harmless, the whole is not
        if value is not None and _stream_literal_hit(value):
            findings.append(Violation(label, line, "SCOPE-STREAM", f"literal {value[:60]!r}"))
        if isinstance(node, ast.JoinedStr):
            glued = _joined(node, "")
            if _stream_literal_hit(glued):
                findings.append(Violation(label, line, "SCOPE-STREAM", f"literal {glued[:60]!r}"))
        if isinstance(node, ast.Call):
            findings.extend(_http_call_findings(node, label))
        names = _identifiers(node)
        try:
            if native_type(names) is native_list_type and not names:
                continue
            identifier_findings = (
                Violation(label, line, "SCOPE-STREAM", f"identifier {name}")
                for name in names
                if _STREAM_IDENTIFIER.search(name) or name in _STREAM_WRITE_VERBS
            )
        finally:
            del names
        try:
            findings.extend(identifier_findings)
        finally:
            del identifier_findings
    return findings


def _kraken_frame_pair(key: object, value: ast.expr | None) -> bool:
    """True if ``key`` and the constant ``value`` are a pair of a Kraken private frame."""
    return (
        isinstance(key, str)
        and isinstance(value, ast.Constant)
        and isinstance(value.value, str)
        and value.value in _KRAKEN_FRAME_PAIRS.get(key, frozenset())
    )


def _kraken_frame_keys(node: ast.AST) -> list[str]:
    """The keys of the Kraken private-frame pairs that ``node`` writes as Python data."""
    pairs: list[tuple[object, ast.expr | None]] = []
    if isinstance(node, ast.Dict):
        pairs = [
            (key.value, value)
            for key, value in zip(node.keys, node.values, strict=True)
            if isinstance(key, ast.Constant)
        ]
    elif isinstance(node, ast.Call):
        pairs = [(keyword.arg, keyword.value) for keyword in node.keywords]
    elif isinstance(node, ast.Assign):
        pairs = [
            (target.slice.value, node.value)
            for target in node.targets
            if isinstance(target, ast.Subscript) and isinstance(target.slice, ast.Constant)
        ]
    return [str(key) for key, value in pairs if _kraken_frame_pair(key, value)]


def _kraken_findings(tree: ast.Module, label: str) -> list[Violation]:
    """SCOPE-STREAM, Kraken (plan task KR0 and its review): a private WebSocket frame written as
    Python data (``{"event": "challenge"}``, ``dict(feed="fills")``, ``frame["event"] =
    "challenge"``), and, in a file of ``KRAKEN_PATH_FILES``, a constant naming the signing form
    of an unlisted trading path (``/api/v3/transfer``)."""
    signing = label.startswith(KRAKEN_PATH_FILES)
    skip = _docstring_ids(tree)
    # as in _stream_findings: a ``+`` chain is judged whole, never by its pieces
    skip |= {
        id(child)
        for node in ast.walk(tree)
        if isinstance(node, ast.BinOp) and _folded(node) is not None
        for child in (node.left, node.right)
    }
    findings: list[Violation] = []
    for node in ast.walk(tree):
        line = getattr(node, "lineno", 0)
        findings.extend(
            Violation(label, line, "SCOPE-STREAM", f"kraken frame {key}")
            for key in _kraken_frame_keys(node)
        )
        if not signing or id(node) in skip:
            continue
        value: str | bytes | None = None
        if isinstance(node, ast.Constant | ast.BinOp):
            value = _folded(node)
        elif isinstance(node, ast.JoinedStr):
            value = _joined(node, "")
        if value is None:
            continue
        text = value if isinstance(value, str) else value.decode("latin-1")
        if not _WHITESPACE.search(text) and kraken_path_denied(text, signing=True):
            findings.append(Violation(label, line, "SCOPE-STREAM", f"literal {value[:60]!r}"))
    return findings


# Brain PLAN B6 / PRV-02: existing SCOPE-NET/PROC own network/process imports.
# These two provider boundaries never accept grants, including exact matching rows.
_HARNESS_ENVIRONMENT = frozenset({"os.environ", "os.environb", "os.getenv", "os.putenv"})
_PROVIDER_CREDENTIAL_PATHS = (
    ".credentials.json", "auth.json", ".grok/", ".copilot/", ".kimi-code/credentials",
    ".dsh/", "credentials.yaml", "oauth_creds",
)  # fmt: skip


_PROVIDER_PRIVATE_DIRECTORIES = frozenset({".grok", ".copilot", ".dsh"})


def _provider_literal_path(node: ast.expr) -> str | bytes | None:
    """Fold existing constant + chains and literal / components, without resolving values."""
    value = _folded(node)
    if value is not None:
        return value
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Div):
        left, right = _provider_literal_path(node.left), _provider_literal_path(node.right)
        if isinstance(right, str):
            # A dynamic base such as Path.home() contributes no guessed directory name.
            return f"{left}/{right}" if isinstance(left, str) else right
    return None


def _harness_boundary_findings(tree: ast.Module, resolver: Resolver, label: str) -> list[Violation]:
    if not label.startswith("src/trader_harness/"):
        return []
    findings: list[Violation] = []
    skip = _docstring_ids(tree)
    for node in ast.walk(tree):
        if isinstance(node, ast.Name | ast.Attribute):
            name = resolver.qualified(node)
            if name in _HARNESS_ENVIRONMENT:
                findings.append(Violation(label, node.lineno, "SCOPE-ENV", f"uses {name}"))
        if isinstance(node, ast.Constant | ast.BinOp) and id(node) not in skip:
            value = _provider_literal_path(node)
            if isinstance(value, bytes):
                value = value.decode("utf-8", errors="replace")
            if isinstance(value, str) and (
                any(path in value for path in _PROVIDER_CREDENTIAL_PATHS)
                or bool(_PROVIDER_PRIVATE_DIRECTORIES.intersection(value.split("/")))
            ):
                findings.append(
                    Violation(label, node.lineno, "SCOPE-PROVCRED", f"literal {value[:60]!r}")
                )
    return findings


def scan_scope_law(tree: ast.Module, label: str) -> list[Violation]:
    """Flag every scope-law breach in one module of ``src/`` (Step 1b rules plus SCOPE-STREAM)."""
    resolver = Resolver(tree)
    imports, unanalysable = collect_imports(tree)
    findings = _import_findings(imports, unanalysable, label)
    findings += _dynamic_project_findings(tree, resolver, label)
    findings += _literal_findings(tree, label)
    findings += _name_findings(tree, resolver, label)
    findings += _environment_subscripts(tree, resolver, label)
    findings += _harness_boundary_findings(tree, resolver, label)
    findings += _stream_findings(tree, label)
    findings += _kraken_findings(tree, label)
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


def package_content_findings(
    package_directory: Path,
    base: Path,
    *,
    module_homes: frozenset[str] = frozenset(),
) -> list[Violation]:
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
        if entry.name != "__init__.py" and entry.relative_to(base).as_posix() not in module_homes
    )
    return findings


# LE4 opens Core learning without granting a restricted operation.
_PHASE_14 = "ARCHITECTURE AR-P-14"
PHASE_14_PACKAGES = frozenset({"trader.learn"})
PHASE_14_GRANTS: tuple[Grant, ...] = ()
