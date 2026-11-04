"""MV11 FakeBybit wire facts: citations, switches, synthetic key/account facts and pinned captures.

Every fact here is one of three kinds, and says which:

* DOC: an official Bybit V5 page, cited by URL and section (read 2026-11-04 for this task);
* LIVE: a keyless capture of 2026-10-15 retained under ``tests/unit/adapters/bybit/data`` and
  byte-pinned below (its README states how it was taken);
* SWITCH: an UNVERIFIED behaviour behind a named field of ``BybitSwitches`` with a stated default.
  A switch is a fixture assumption, never a verified vendor fact.

Synthetic balances, keys and per-endpoint limits are scenario data, never product defaults. Money is
exact ``Fraction``; no host clock, no random, no network. Shares no code with ``src`` except L0
types; the shared E6 types of ``wire_facts`` (``WireReply``, ``RequestLog``) are reused read-only.
"""

import hashlib
import hmac
import json
import posixpath
import re
from dataclasses import dataclass, field
from fractions import Fraction
from pathlib import Path
from typing import Final, Literal, cast
from urllib.parse import parse_qsl, quote, unquote

from tests.contract.venue.wire_facts import number

# ---------------------------------------------------------------------------------------------
# Citations
# ---------------------------------------------------------------------------------------------

DOC: Final = "https://bybit-exchange.github.io/docs/v5/"
DOC_GUIDE: Final = DOC + "guide (Authentication: HTTP Headers for Authenticated Endpoints)"
DOC_RATE_IP: Final = DOC + "rate-limit (IP Limit: HTTP IP limit)"
DOC_RATE_API: Final = DOC + "rate-limit (API Rate Limit: API rate limit response headers)"
DOC_ERROR: Final = DOC + "error (UTA / Common Error Codes)"
DOC_ERROR_HTTP: Final = DOC + "error (HTTP Status Codes)"
DOC_ERROR_WS_OE: Final = DOC + "error (WS OE General code)"
DOC_APIKEY: Final = DOC + "user/apikey-info (Response Parameters, Response Example)"
DOC_FAQ: Final = (
    "https://bybit-exchange.github.io/docs/faq (API key validity, 90 days without IP binding; "
    "plan MV-13 VERIFIED)"
)
DOC_WALLET: Final = DOC + "account/wallet-balance (Request Parameters, Response Example)"
DOC_ACCOUNT: Final = DOC + "account/account-info (Response Parameters)"
DOC_POSITION: Final = DOC + "position (Get Position Info: Request Parameters)"
DOC_OPEN_ORDER: Final = DOC + "order/open-order (Get Open & Closed Orders: Request Parameters)"
DOC_ORDER_HISTORY: Final = DOC + "order/order-list (Get Order History: startTime/endTime, limit)"
DOC_EXECUTION: Final = DOC + "order/execution (Get Trade History: startTime/endTime)"
DOC_SYSTEM: Final = DOC + "system-status (Response Example)"
DOC_MARKET: Final = DOC + "market/"
DOC_WS: Final = DOC + "ws/connect"
LIVE: Final = "LIVE 2026-10-15 tests/unit/adapters/bybit/data/"
PLAN_MV11: Final = ".cache/mv-design/PLAN.md task MV11"

# ---------------------------------------------------------------------------------------------
# Codes and limits (DOC unless marked)
# ---------------------------------------------------------------------------------------------

RET_OK: Final = 0
SERVER_TIMEOUT: Final = 10000
PARAMS: Final = 10001
TIME_WINDOW: Final = 10002
KEY_INVALID: Final = 10003
SIGN_ERROR: Final = 10004
PERMISSION: Final = 10005
TOO_MANY_VISITS: Final = 10006
REGION: Final = 10009
UNMATCHED_IP: Final = 10010
SERVER_ERROR: Final = 10016
SYMBOL_WHITELIST: Final = 10029
FREQUENCY: Final = 10429
"""DOC v5/error lists 10429 ONLY in the WS OE General code table (WebSocket order entry), not as a
REST code: the REST answer the REFUSE_1008 fault injects with it is SYNTHETIC."""
KEY_EXPIRED: Final = 33004

MESSAGES: Final = {
    SERVER_TIMEOUT: "Server Timeout",
    PARAMS: "Request parameter error",
    TIME_WINDOW: "The request time exceeds the time window range.",
    KEY_INVALID: "API key is invalid. Check whether the key and domain are matched",
    SIGN_ERROR: "Error sign, please check your signature generation algorithm.",
    PERMISSION: "Permission denied, please check your API key permissions.",
    TOO_MANY_VISITS: "Too many visits!",
    REGION: "Service Restricted: Access is currently unavailable for your region.",
    UNMATCHED_IP: "Unmatched IP, please check your API key's bound IP addresses.",
    SERVER_ERROR: "Server error.",
    SYMBOL_WHITELIST: "The requested symbol is invalid, please check symbol whitelist",
    FREQUENCY: "System level frequency protection",
    KEY_EXPIRED: "Your api key has expired",
}
"""DOC v5/error wording (10006: DOC v5/rate-limit "Too many visits!"; 10429: the WS OE General code
table, injected on REST only as a SYNTHETIC fault answer). Untrusted text: the product never reads
retMsg; the fake carries it only so the envelope is complete."""

HTTP_UNAUTHORIZED: Final = 401
HTTP_FORBIDDEN: Final = 403
HTTP_NOT_FOUND: Final = 404
HTTP_TOO_MANY: Final = 429
FORBIDDEN_STATUS: Final = 405
"""SYNTHETIC: the fake's closed answer to a FORBIDDEN_CALLED path (PLAN MV11), not a vendor fact."""

NS_PER_MS: Final = 1_000_000
NS_PER_S: Final = 1_000_000_000
DAY_MS: Final = 86_400_000
IP_POOL_REQUESTS: Final = 600
IP_POOL_WINDOW_NS: Final = 5 * NS_PER_S
IP_BAN_NS: Final = 600 * NS_PER_S
"""DOC v5/rate-limit: 600 requests per 5 s per IP; "403, access too frequent"; wait at least
10 minutes, then the ban is lifted automatically."""
FUTURE_TOLERANCE_MS: Final = 1000
DEFAULT_RECV_WINDOW_MS: Final = 5000
"""DOC v5/guide: server_time - recv_window <= timestamp < server_time + 1000; recv_window 5000."""
UID_WINDOW_NS: Final = NS_PER_S
"""DOC v5/rate-limit: the API rate limit is per UID, per endpoint, per second."""
KEY_VALIDITY_MS: Final = 90 * DAY_MS
"""DOC faq (plan MV-13 VERIFIED): a key without an IP binding is valid for 90 days."""
HISTORY_WINDOW_MS: Final = 7 * DAY_MS
"""DOC order/order-list and order/execution: startTime..endTime at most 7 days."""
IDLE_CUT_NS: Final = 600 * NS_PER_S
"""DOC v5/ws/connect: with no ping-pong and no data sent from the server, the connection is cut
off after 10 minutes."""
ARGS_CHARS_MAX: Final = 21_000
"""DOC v5/ws/connect: the args of one public connection may not exceed 21,000 characters."""
PUBLIC_LINEAR_PATH: Final = "/v5/public/linear"
"""DOC v5/ws/connect: wss://stream.bybit.com/v5/public/linear (LIVE 2026-10-15)."""

AUTH_CHECK_ORDER: Final = (
    "IP_BAN",
    "HEADERS",
    "API_KEY",
    "TIMESTAMP_WINDOW",
    "SIGNATURE",
    "KEY_EXPIRY",
    "IP_BINDING",
    "PERMISSION",
    "UID_RATE",
)
"""UNVERIFIED fixture order of the auth checks: the docs give no precedence, so every fidelity row
violates exactly one check, never two at once."""

KLINE_INTERVALS: Final = frozenset(
    {"1", "3", "5", "15", "30", "60", "120", "240", "360", "720", "D", "W", "M"}
)
"""DOC v5/market/kline: the interval values (LIVE: interval 7 is NOT an error, an empty list)."""
OI_INTERVALS: Final = frozenset({"5min", "15min", "30min", "1h", "4h", "1d"})
BOOK_DEPTHS: Final = frozenset({1, 50, 200, 1000})
"""DOC v5/websocket/public/orderbook: linear depths 1, 50, 200 and 1000."""
PERMISSION_GROUPS: Final = (
    "ContractTrade",
    "Spot",
    "Wallet",
    "Options",
    "Derivatives",
    "CopyTrading",
    "BlockTrade",
    "Exchange",
    "NFT",
    "Affiliate",
    "Earn",
    "FiatP2P",
    "FiatConvertBroker",
    "FiatGlobalPay",
    "FiatBitPay",
    "BitCard",
    "ByXPost",
    "Compliance",
)
"""DOC user/apikey-info Response Example: the permission groups, each a list of names."""
EPOCH_TEXT: Final = "1970-01-01T00:00:00Z"
BOUND_DEADLINE_DAY: Final = -2
"""DOC user/apikey-info Response Example: the IP-bound example key shows deadlineDay -2 and
expiredAt at the Unix epoch (deadlineDay/expiredAt apply only to keys with no IP bound)."""

# ---------------------------------------------------------------------------------------------
# Switches (every UNVERIFIED choice, with its default)
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class BybitSwitches:
    """Named UNVERIFIED behaviours. The defaults are fixture choices, not vendor facts."""

    error_http_status: int = 200
    """SWITCH ERROR_HTTP_STATUS: the HTTP status that carries a non-zero retCode other than 10001
    (LIVE shows 10001 on HTTP 200 only)."""
    sign_type_ignored_for_hmac: bool = True
    """SWITCH SIGN_TYPE_IGNORED_FOR_HMAC: X-BAPI-SIGN-TYPE "2" sent with an HMAC key is accepted
    (the SafeBox SI4 signer and pybit always send it; DOC names no such header for HMAC)."""
    absent_window_in_payload: Literal["EMPTY", "DEFAULT_5000"] = "EMPTY"
    """SWITCH ABSENT_WINDOW_IN_PAYLOAD: what stands for recv_window in the signed payload when the
    X-BAPI-RECV-WINDOW header is absent (the window itself defaults to 5000, DOC)."""
    ip_window: Literal["SLIDING", "FIXED"] = "SLIDING"
    """SWITCH IP_WINDOW: whether the 5 s IP window slides or is fixed (DOC: "5-second window")."""
    query_api_after_flip: bool = True
    """SWITCH QUERY_API_AFTER_FLIP: after a permission flip the key can still read query-api (which
    shows the emptied groups); every other signed read answers 10005."""
    non_unified_account_code: int = PARAMS
    """SWITCH NON_UNIFIED_ACCOUNT_CODE: wallet-balance with an accountType other than UNIFIED."""
    limit_out_of_range_code: int = PARAMS
    """SWITCH LIMIT_OUT_OF_RANGE_CODE: a limit outside the DOC range (the product sends none)."""
    maintenance_reply: Literal["HTTP_503", "RET_10016"] = "HTTP_503"
    """SWITCH MAINTENANCE_REPLY: the answer to a request during a scripted maintenance."""
    cursor_unescaped_accepted: bool = True
    """SWITCH CURSOR_UNESCAPED_ACCEPTED: LIVE proves only the doubly escaped instruments cursor."""
    idle_counts_control_frames: bool = False
    """SWITCH IDLE_COUNTS_CONTROL_FRAMES: whether a subscribe/unsubscribe exchange resets the
    10-minute idle cut (DOC names ping-pong and server data only)."""
    pong_form: Literal["LIVE_LINEAR", "DOC_PRIVATE"] = "LIVE_LINEAR"
    """SWITCH PONG_FORM: the default is the public linear pong of LIVE 2026-10-15 AND of the DOC
    v5/ws/connect Linear/Inverse example (success true, ret_msg "pong", op "ping"). DOC_PRIVATE is
    the DOC v5/ws/connect PRIVATE-channel pong form (req_id, op "pong", args [ms], conn_id), a
    counterfactual on the public linear stream."""
    resubscribe_refused: bool = True
    """SWITCH RESUBSCRIBE_REFUSED: subscribing a topic already subscribed answers success false."""
    args_overflow: Literal["REFUSE", "CLOSE"] = "REFUSE"
    """SWITCH ARGS_OVERFLOW: a subscribe over the 21,000-character args limit is refused (success
    false) or the connection is closed; the limit itself is DOC."""

    def __post_init__(self) -> None:
        for name in (
            "sign_type_ignored_for_hmac",
            "query_api_after_flip",
            "cursor_unescaped_accepted",
            "idle_counts_control_frames",
            "resubscribe_refused",
        ):
            if type(getattr(self, name)) is not bool:
                raise ValueError("native switch boolean required")
        for name in ("error_http_status", "non_unified_account_code", "limit_out_of_range_code"):
            if type(getattr(self, name)) is not int:
                raise ValueError("native switch integer required")
        choices = {
            "absent_window_in_payload": {"EMPTY", "DEFAULT_5000"},
            "ip_window": {"SLIDING", "FIXED"},
            "maintenance_reply": {"HTTP_503", "RET_10016"},
            "pong_form": {"LIVE_LINEAR", "DOC_PRIVATE"},
            "args_overflow": {"REFUSE", "CLOSE"},
        }
        if any(getattr(self, name) not in allowed for name, allowed in choices.items()):
            raise ValueError("closed switch choice required")


# ---------------------------------------------------------------------------------------------
# Synthetic key and account facts
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class BybitKey:
    """One SYNTHETIC API key: its HMAC secret, owner and the query-api facts."""

    api_key: str = field(repr=False)
    secret: bytes = field(repr=False)
    uid: int
    created_ms: int
    ips: tuple[str, ...] = ("*",)
    read_only: int = 0
    permissions: tuple[tuple[str, tuple[str, ...]], ...] = (
        ("ContractTrade", ("Order", "Position")),
    )

    def __post_init__(self) -> None:
        if type(self.api_key) is not str or not self.api_key.startswith("SYNTHETIC_"):
            raise ValueError("synthetic fixture key only")
        if type(self.secret) is not bytes or not self.secret.startswith(b"SYNTHETIC_"):
            raise ValueError("synthetic fixture secret only")
        if type(self.uid) is not int or self.uid <= 0 or type(self.created_ms) is not int:
            raise ValueError("native synthetic key owner required")
        if (
            self.read_only not in {0, 1}
            or not self.ips
            or any(type(ip) is not str for ip in self.ips)
        ):
            raise ValueError("closed synthetic key facts required")
        names = [name for name, _ in self.permissions]
        if len(set(names)) != len(names) or not set(names) <= set(PERMISSION_GROUPS):
            raise ValueError("DOC permission groups required")

    @property
    def ip_bound(self) -> bool:
        return "*" not in self.ips


@dataclass(frozen=True, slots=True)
class BybitSettings:
    """SYNTHETIC account scenario; nothing here is a current account fact or a product default."""

    key: BybitKey
    wallet: tuple[tuple[str, str], ...] = (("USDT", "10000"), ("USDC", "0"))
    margin_mode: str = "ISOLATED_MARGIN"
    unified_margin_status: int = 5
    caller_ip: str = "127.0.0.1"
    uid_limits: tuple[tuple[str, int], ...] = (
        ("/v5/user/query-api", 10),
        ("/v5/account/info", 50),
        ("/v5/account/wallet-balance", 50),
        ("/v5/position/list", 50),
        ("/v5/order/realtime", 50),
        ("/v5/order/history", 50),
        ("/v5/execution/list", 50),
    )
    """Per-UID per-endpoint requests a second as the DOC v5/rate-limit table read 2026-11-04
    (query-api 10/s, the others 50/s); scenario values, the mechanism (headers, 10006) is DOC."""
    ip_limit: int = IP_POOL_REQUESTS

    def __post_init__(self) -> None:
        if type(self.key) is not BybitKey:
            raise ValueError("native synthetic key required")
        if any(number(amount) < 0 for _, amount in self.wallet):
            raise ValueError("nonnegative synthetic wallet required")
        if self.margin_mode not in {"ISOLATED_MARGIN", "REGULAR_MARGIN", "PORTFOLIO_MARGIN"}:
            raise ValueError("DOC margin mode required")
        if type(self.ip_limit) is not int or self.ip_limit <= 0:
            raise ValueError("native IP limit required")
        if any(type(limit) is not int or limit <= 0 for _, limit in self.uid_limits):
            raise ValueError("native UID limits required")


SYNTHETIC_API: Final = "SYNTHETIC_MV11_BYBIT_KEY"
SYNTHETIC_SECRET: Final = b"SYNTHETIC_MV11_BYBIT_SECRET"
SYNTHETIC_UID: Final = 7_700_011
CAPTURE_TIME_MS: Final = 1_792_105_620_057
"""The venue time of the retained captures (2026-10-15 23:07 UTC), the fake's start time."""

# ---------------------------------------------------------------------------------------------
# Byte-pinned public captures (LIVE, retained data)
# ---------------------------------------------------------------------------------------------

DATA: Final = Path(__file__).resolve().parents[2] / "unit/adapters/bybit/data"
CAPTURES: Final = {
    "instruments_linear_all_rules.json": (
        "cbdbe52208e31360ec27e0d4a4e0adc43203f07eeabf0f185e5c5241b9944f89"
    ),
    "instruments_linear_all_selected.json": (
        "77f9484b357cef3cd5b4a54f59b4e003a7332800df04c313bc9084cf40d5b589"
    ),
    "tickers_linear_all_selected.json": (
        "61a70f6e3bbfeb09f977d710ae1fba280c785ec0d358dc41141ef52506f8191a"
    ),
    "orderbook_btcusdt_l50.json": (
        "3d79d92dd2646e25917634ab026369350fa7ff7c6ccab3c3a32ce706f7bccb9f"
    ),
    "kline_btcusdt_1m_l10.json": "8d14363223f03b0b379c7d1b7bef7072abfe7a4c0ef1e38de0c146c4030cc9b1",
    "kline_btcusdt_d_l3.json": "3a6fef78821ec9130e95516d1a1cd4628e537a030dcfd6ab46761e31ea89461d",
    "mark_price_kline_btcusdt_1m_l5.json": (
        "77781cba1790f18823cae06a447f08f4a1085c322ce034e76da214dbca01846c"
    ),
    "index_price_kline_btcusdt_1m_l5.json": (
        "b329cf7e3df7cbe3be31008417d916b2f11d0d9b1283626e89a32894c06d3b66"
    ),
    "funding_history_btcusdt_l10.json": (
        "12abb5708a5d9dfb1d614d3886118a8ca9af9184a5f2cd1b349447b70ad5f90c"
    ),
    "open_interest_btcusdt_5min_l5.json": (
        "cf1deff2be1091edf2e54e99755f58d5a04e42618b336a4c34ec9fbc2ce6c2f5"
    ),
    "risk_limit_btcusdt.json": "b9ab273dfe221132ec8c5e727e24054a5be6c68a9c906cb25927cd3921f221ff",
    "recent_trade_btcusdt_l20.json": (
        "c83813214aeb21d3c66ca7f6e15777e4b5f3994afedfb3fb9f61d23ed70f6fdf"
    ),
    "ws_tickers_btcusdt.json": "f683956e3f9295a658add4a0491d1283668ae6ca7a36ffa6f1eb8ad87db2f61b",
    "ws_control.json": "e8cc67a532431fb4895fa1fdd9cd4bff80498b156e0aaa24938b29be5f55b4bc",
    "time.json": "40db80b402d1989be617673de6b6b7f0eca2e07e3d3cc6dc57604f929aab116a",
    "system_status.json": "502d3f169356f9101de8653a2dbbcdbfec7db96be10f1a820c19996093a88355",
    "instruments_linear_page1_limit3.json": (
        "c93873cf2a69fe87fce1f937c90a4f70fb04d3fd45a971f616cad0ee736c6fa4"
    ),
    "instruments_linear_delivering.json": (
        "032bdd0a799a4052723e5a3c402119e25ac8fb097c1724ef61ec932b2b33ac3d"
    ),
    "error_instruments_bad_category.json": (
        "8355b65935dd0b318e55bf07861b548482c5fb2d5e26c5267efbda8c771aef52"
    ),
    "error_tickers_unknown_symbol.json": (
        "18211cafd99604daa12b8ac3f8dee7362979c4182b201b6296f9e97757f60aae"
    ),
    "error_unknown_path_404.json": (
        "58f03310fe819a1c29e465d630f5a183c14482c743d784bffdcf56e84445a295"
    ),
    "tickers_linear_btcusdt.json": (
        "f1e44d4d7d7add13171e6808aa963ab4451e498fdbfc71c6d655a2e83d7e255e"
    ),
}


def capture(name: str) -> dict[str, object]:
    """One retained LIVE capture, refused when its bytes changed."""
    if name not in CAPTURES:
        raise ValueError("capture is not pinned for MV11")
    data = (DATA / name).read_bytes()
    if hashlib.sha256(data).hexdigest() != CAPTURES[name]:
        raise ValueError("retained Bybit capture changed")
    document = json.loads(data.decode("utf-8"))
    if type(document) is not dict:
        raise ValueError("capture object required")
    return document


def captured_body(name: str) -> dict[str, object]:
    body = capture(name)["body"]
    if type(body) is not dict:
        raise ValueError("captured JSON body required")
    return body


def captured_result(name: str) -> dict[str, object]:
    result = captured_body(name)["result"]
    if type(result) is not dict:
        raise ValueError("captured result object required")
    return result


def captured_symbols() -> frozenset[str]:
    """LIVE: the 906 Trading symbols of the full instruments answer (a projection capture)."""
    rows = capture("instruments_linear_all_rules.json")["rows"]
    if type(rows) is not list:
        raise ValueError("captured projection rows required")
    found = frozenset(str(cast("list[object]", row)[0]) for row in rows)
    if len(found) != len(rows):
        raise ValueError("captured symbols repeat")
    return found


def captured_frames(name: str) -> list[dict[str, object]]:
    """The frames the venue SENT in a WebSocket capture (not ours), in order."""
    frames = capture(name)["frames"]
    if type(frames) is not list:
        raise ValueError("captured frames required")
    return [
        cast("dict[str, object]", entry["msg"])
        for entry in frames
        if type(entry) is dict and entry.get("dir") != "out" and type(entry.get("msg")) is dict
    ]


# ---------------------------------------------------------------------------------------------
# Wire request and helpers
# ---------------------------------------------------------------------------------------------


def wire_json(value: object) -> bytes:
    """Compact JSON in insertion order, UTF-8 (LIVE bodies are compact and keep key order)."""
    return json.dumps(value, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode(
        "utf-8"
    )


def plain(value: Fraction) -> str:
    """The exact terminating decimal text of ``value`` with the fewest digits, never float."""
    if type(value) is not Fraction:
        raise ValueError("native Fraction required")
    for scale in range(19):
        scaled = value * 10**scale
        if scaled.denominator == 1:
            digits = str(abs(scaled.numerator)).rjust(scale + 1, "0")
            sign = "-" if value < 0 else ""
            if scale == 0:
                return sign + digits
            return sign + digits[:-scale] + "." + digits[-scale:]
    raise ValueError("synthetic amount needs a terminating decimal")


def query_text(pairs: tuple[tuple[str, str], ...]) -> str:
    """``key=value`` pairs in the given order, every value percent-encoded (no safe characters)."""
    return "&".join(quote(k, safe="") + "=" + quote(v, safe="") for k, v in pairs)


@dataclass(frozen=True, slots=True)
class BybitRequest:
    """One raw request as it reached the venue: the query string and body EXACTLY as sent, because
    the Bybit signature covers them as sent (DOC v5/guide)."""

    method: str
    path: str
    query: str = ""
    body: bytes = b""
    headers: tuple[tuple[str, str], ...] = ()

    def __post_init__(self) -> None:
        if type(self.method) is not str or self.method not in {"GET", "POST", "PUT", "DELETE"}:
            raise ValueError("closed raw wire method required")
        if (
            type(self.path) is not str
            or not self.path.startswith("/")
            or any(x in self.path for x in ("..", ":", "?", "#", "\0", "\r", "\n", " "))
        ):
            raise ValueError("closed raw wire path required")
        if (
            type(self.query) is not str
            or not self.query.isascii()
            or (self.query and not self.query.isprintable())
            or "#" in self.query
            or " " in self.query
        ):
            raise ValueError("printable ASCII query required")
        if type(self.body) is not bytes or len(self.body) > 65_536:
            raise ValueError("bounded raw body required")
        names: list[str] = []
        for row in self.headers:
            pair: object = row
            if type(pair) is not tuple or len(pair) != 2 or any(type(x) is not str for x in pair):
                raise ValueError("native header text pairs required")
            names.append(row[0].lower())
        if len(set(names)) != len(names):
            raise ValueError("duplicate wire header refused")
        _ = self.params  # parse once: a malformed query fails at construction

    def __repr__(self) -> str:
        return (
            f"BybitRequest(method={self.method!r},path={self.path!r},query_bytes={len(self.query)})"
        )

    @property
    def params(self) -> tuple[tuple[str, str], ...]:
        if not self.query:
            return ()
        return tuple(
            parse_qsl(
                self.query,
                keep_blank_values=True,
                strict_parsing=True,
                encoding="utf-8",
                errors="strict",
                max_num_fields=64,
            )
        )

    def header(self, name: str) -> str | None:
        return next((v for k, v in self.headers if k.lower() == name.lower()), None)

    @property
    def params_hash(self) -> str:
        return params_digest(self.query, self.body)


def params_digest(query: str, body: bytes = b"") -> str:
    """The request-log digest: the sorted canonical query (a query that does not parse is hashed
    exactly as sent), a newline, then the body."""
    try:
        pairs = parse_qsl(
            query,
            keep_blank_values=True,
            strict_parsing=True,
            encoding="utf-8",
            errors="strict",
            max_num_fields=64,
        )
        canonical = query_text(tuple(sorted(pairs))) if query else ""
    except ValueError:
        canonical = query
    return hashlib.sha256(canonical.encode("utf-8", "backslashreplace") + b"\n" + body).hexdigest()


def path_forms(path: str) -> frozenset[str]:
    """The lower-case spellings one raw path may route to: as sent, and percent-decoded (until
    stable) with repeated slashes and dot segments folded. FORBIDDEN_CALLED matches any of them
    (an over-approximation, on purpose)."""
    forms = {path.lower()}
    decoded = path
    for _ in range(4):
        step = unquote(decoded)
        if step == decoded:
            break
        decoded = step
    folded = posixpath.normpath(re.sub("/+", "/", decoded)) if decoded else decoded
    forms.update({decoded.lower(), folded.lower()})
    return frozenset(forms)


def under(path: str, prefix: str) -> bool:
    """``path`` is ``prefix`` itself or below it."""
    return path == prefix or path.startswith(prefix + "/")


def sign_hmac(secret: bytes, payload: str) -> str:
    """DOC v5/guide: HMAC_SHA256 over the payload, as a lower-case hex string."""
    return hmac.new(secret, payload.encode("utf-8"), hashlib.sha256).hexdigest()


def signed_get(  # noqa: PLR0913 - every auth header is a knob of the fidelity rows
    path: str,
    pairs: tuple[tuple[str, str], ...],
    *,
    timestamp_ms: int,
    window: str | None = "5000",
    api_key: str = SYNTHETIC_API,
    secret: bytes = SYNTHETIC_SECRET,
    sign_type: str | None = None,
    payload_window: str | None = None,
) -> BybitRequest:
    """An independently signed GET (DOC v5/guide: timestamp + API key + recv_window + query)."""
    query = query_text(pairs)
    stamp = str(timestamp_ms)
    signed_window = payload_window if payload_window is not None else (window or "")
    headers = [
        ("X-BAPI-API-KEY", api_key),
        ("X-BAPI-TIMESTAMP", stamp),
        ("X-BAPI-SIGN", sign_hmac(secret, stamp + api_key + signed_window + query)),
    ]
    if window is not None:
        headers.append(("X-BAPI-RECV-WINDOW", window))
    if sign_type is not None:
        headers.append(("X-BAPI-SIGN-TYPE", sign_type))
    return BybitRequest("GET", path, query, b"", tuple(headers))


def public_get(path: str, pairs: tuple[tuple[str, str], ...] = ()) -> BybitRequest:
    return BybitRequest("GET", path, query_text(pairs))
