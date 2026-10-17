"""Kraken Derivatives key check for the user, run on the router like okx_key_check.py and binance_key_check.py
(Kraken plan .cache/kr-design/PLAN.md, router change RC-KR1, rebuilt 2026-10-17 to 6.4 "RC-KR1 changes 1-10").
READ-ONLY: signed GET requests and one read-only WebSocket session; no order, no transfer, no withdrawal, no setting is
changed; nothing is stored, and nothing of the API key or the private key is printed (the account id is shown masked,
the IIBAN and the key echo are never shown).

Run it ALONE in its own window, in an interactive SSH window (ssh -t): it asks for the private key. It is meant for a
separate READ-ONLY check key (General API Read Only, Withdrawal API No Access, IP restriction 84.8.101.215 alone),
which is never the trading key and is deleted after the check (plan 4.7).

It asks for the API key (public) and the private key in hidden prompts, then reads:
  0. two keyless GETs: Kraken's clock (/derivatives/api/v3/tickers/PF_XBTUSD), so the nonce follows Kraken's time,
     and Kraken's own Cloudflare trace (https://futures.kraken.com/cdn-cgi/trace: the address Kraken sees, over the
     same host and address family as the signed reads), only to say whether this line reaches Kraken through the
     fixed IPv4 84.8.101.215, another IPv4 or IPv6 (the address itself is never printed);
  1. GET /derivatives/api/v3/accounts first (the documented Authent form): the multi-collateral wallet;
  2. GET /api/auth/v1/api-keys/v3/check in the FULL signed form, then SHORT, then with no Nonce header: General API
     and Withdrawal API ("general" and "transfer") and the IP ranges allowed to use the key (allowedCidrBlocks);
  3. GET pnlpreferences, leveragepreferences, openpositions and openorders;
  4. GET /api/history/v3/account-log?sort=desc&count=25 in the FULL form, then SHORT: only each row's info value and
     margin_account are printed, never an amount or an id;
  5. one private WebSocket session to wss://futures.kraken.com/ws/v1: the challenge, one subscribe of the balances
     feed, the snapshot read, closed: whether the account is on Kraken's Unified Wallet;
  6. GET /derivatives/api/v3/trading/instruments: only key names, the row count and whether a market permitted only
     to payward_digital_solutions is present (no value).
It says in plain English whether the check key and the account fit the bot: General API Read Only or Full Access,
Withdrawal API No Access, the key's IP list exactly 84.8.101.215/32, the futures account reachable, collateral in
USDT or USD only, the wallet funded, no Unified Wallet. Kraken sets the PnL currency per market only: a non-USD
currency is a NOTE, never a problem. It ends with a PASTE-BACK block: the only lines he sends to the lead.

Authent (DOC exchange/guides/futures/rest): base64( HMAC-SHA512( base64decode(private key),
SHA256(postData + nonce + endpointPath) ) ), endpointPath = the URL path WITHOUT "/derivatives" (DOC example
"/api/v3/orderbook", postData "symbol=PF_XBTUSD" for its query). For the auth and history services the signed form is
UNVERIFIED (plan U-KR-2): FULL is the whole path, SHORT the path below the service's server URL; the check prints the
form that worked for each service.

    /data/recorder/venv/bin/python -I kraken_key_check.py              the check
    /data/recorder/venv/bin/python -I kraken_key_check.py --selftest   offline test on built-in sample answers
"""

import base64
import binascii
import datetime as dt
import getpass
import hashlib
import hmac
import http.client
import ipaddress
import json
import math
import os
import socket
import ssl
import sys
import time
import urllib.error
import urllib.request
import warnings

HOST = "https://futures.kraken.com"
CHECK_FULL = "/api/auth/v1/api-keys/v3/check"
CHECK_SHORT = "/api-keys/v3/check"
HISTORY_FULL = "/api/history/v3/account-log"
HISTORY_SHORT = "/account-log"
HISTORY_QUERY = "sort=desc&count=25"
ACCOUNTS_PATH = "/api/v3/accounts"
INSTRUMENTS_PATH = "/api/v3/trading/instruments"
CLOCK_PATH = "/derivatives/api/v3/tickers/PF_XBTUSD"
TRACE_URL = HOST + "/cdn-cgi/trace"  # Cloudflare's edge in front of Kraken: the client address Kraken sees
WS_HOST = "futures.kraken.com"
WS_PATH = "/ws/v1"
WS_GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"  # RFC 6455
WS_MAX_BYTES = 1 << 20  # one message; a balances snapshot is a few kB
WS_MAX_HEAD = 16384
WS_MAX_MESSAGES = 20  # messages read while waiting for the challenge, then for the snapshot
FIXED_IP = "84.8.101.215"
USER_AGENT = "kraken-key-check/3"
GOOD_COLLATERAL = ("USD", "USDT")
ACCEPTED_COLLATERAL = ("USDC",)  # KR1 AccountModes admits it; the plan says USDT or USD, so it is a NOTE only
GENERAL_OK = ("FULL_ACCESS", "READ_ONLY")
PAYWARD_ONLY = ("PF_EURUSD", "PF_GBPUSD", "PF_CHFUSD", "PF_ANTHROPICXUSD", "PF_OPENAIXUSD", "PF_OURAXUSD",
                "PF_MOONSHOTXUSD")  # markets whose platformsPermitted is only payward_digital_solutions (plan 4.7 A4)
LEVEL = {"FULL_ACCESS": "Full Access", "READ_ONLY": "Read Only", "NO_ACCESS": "No Access"}
PNL_NOTE = ("Kraken sets the PnL currency per market; the program sets USD on each market it trades, before its first"
            " trade there; or set it yourself in Kraken Pro")
CHECK_KEY_NOTE = "this is a check key; the trading key is made at connect time"
NEW_KEY = ("make a new Kraken Derivatives (Futures) check key with General API 'Read Only', Withdrawal API 'No Access'"
           f" and IP restriction ON with {FIXED_IP} alone")
READY_LINE = ("READY. The account and the IP binding fit the bot. Delete this key in Kraken now. Make the trading key"
              f" (General API Full Access, Withdrawal API No Access, IP {FIXED_IP} alone) only when the safe-box page"
              " says Kraken is ready to connect, and paste it straight into that page.")
REMOVE_FIX = f"remove the other addresses; the key's IP restriction must hold {FIXED_IP} alone"
UNBOUND_FIX = (f"turn the key's IP restriction ON with {FIXED_IP} alone; if Kraken's form has no IP field, ask Kraken"
               " support (Q-KR12); there is no unbound option; delete this key now")
EDGE_LINE = "Kraken's network edge refused this IP for a while; the key is not at fault; try again in 10 minutes"
U_KR_2_LINE = "key and IP accepted; the key-check endpoint's signing form is unknown, tell the lead (U-KR-2)"
FEE_LINE = "Kraken says its old fee figures are no longer accurate; the first drill fill (D6) shows the real fee"
IPV6_LINE = f"this line reaches Kraken over IPv6; a key bound to {FIXED_IP} will be refused there"
OTHER_LINE = "this line is not the fixed IP"
UW_CONFIRM = ("confirm in Kraken Pro, Settings > Account > Trading platform, that it is off; the program checks it"
              " again at connect")
UW_FIX = ("الحساب على المحفظة الموحدة (Unified Wallet): أغلق كل مراكز وأوامر العقود، ثم أوقفها من الإعدادات > الحساب"
          " > منصة التداول، ثم حوّل الرصيد يدوياً إلى محفظة العقود متعددة الضمانات (close every futures position and"
          " order, turn the Unified Wallet off in Settings > Account > Trading platform, then move the balance by hand"
          " to the multi-collateral wallet)")
TTY_LINE = "run this in an interactive SSH window (ssh -t); nothing was asked"
SEND_LEAD = "send the PASTE-BACK block below to the lead"
PASTE_HEAD = "PASTE-BACK (no secret; send only these lines to the lead)"
PASTE_END = "END OF PASTE-BACK"
HEADER = (
    "Kraken Derivatives key check (read-only: GET requests and one read-only WebSocket session; no order, no",
    "transfer, no setting is changed; nothing is stored, and nothing of the key is printed).",
    "Run it alone in its own window: it asks for your private key.",
    f"Use the READ-ONLY check key (General API Read Only, Withdrawal API No Access, IP {FIXED_IP} alone).",
    "At the end, send only the PASTE-BACK lines to the lead; then delete the check key in Kraken.",
    "Paste each value and press Enter; nothing shows while you type.",
)
USAGE = ("usage: kraken_key_check.py              the check (asks for the key in hidden prompts)\n"
         "       kraken_key_check.py --selftest   offline test on built-in sample answers")
WALL = time.time
PAUSE = time.sleep
_HIDDEN: list[str] = []  # the key's values; every server text is scrubbed of them before it is shortened


# ---------------------------------------------------------------- signing and the wire


def authent(post_data: str, nonce_text: str, endpoint_path: str, secret: bytes) -> str:
    """DOC: base64(HMAC-SHA512(secret, SHA256(postData + nonce + endpointPath))); secret = the decoded private key."""
    digest = hashlib.sha256((post_data + nonce_text + endpoint_path).encode()).digest()
    return base64.b64encode(hmac.new(secret, digest, hashlib.sha512).digest()).decode()


def sign_challenge(challenge: str, secret: bytes) -> str:
    """The WebSocket challenge signature (DOC exchange/guides/futures/websockets, "Sign challenge")."""
    mac = hmac.new(secret, hashlib.sha256(challenge.encode()).digest(), hashlib.sha512)
    return base64.b64encode(mac.digest()).decode()


def decode_private_key(text: str) -> bytes | None:
    """The private key is base64; spaces and line breaks from copying are dropped and missing padding is restored."""
    compact = "".join(text.split())
    if not compact:
        return None
    compact += "=" * (-len(compact) % 4)
    try:
        raw = base64.b64decode(compact, validate=True)
    except (binascii.Error, ValueError):
        return None
    return raw if len(raw) >= 32 else None


def transport(url: str, headers: dict, timeout: float) -> tuple[int, bytes]:
    """One HTTPS GET, never any other method. Returns (status, body); status 0 means no answer arrived."""
    request = urllib.request.Request(url, headers=headers, method="GET")
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:  # noqa: S310 - fixed https hosts
            return response.status, response.read()
    except urllib.error.HTTPError as exc:
        try:
            return exc.code, exc.read()
        except (OSError, http.client.HTTPException):
            return exc.code, b""
        finally:
            exc.close()
    except (urllib.error.URLError, OSError, ValueError, http.client.HTTPException) as exc:
        return 0, f"network: {getattr(exc, 'reason', exc)}".encode("utf-8", "replace")


def scrub(text: str) -> str:
    for value in _HIDDEN:
        text = text.replace(value, "[hidden]")
    return text


def clean(text: object, limit: int = 160) -> str:
    """Server text made safe for a terminal: the key's values hidden, printable characters only, and short."""
    flat = "".join(ch if ch.isprintable() else " " for ch in scrub(str(text))).strip()
    return flat if len(flat) <= limit else flat[: limit - 3] + "..."


def answer_of(status: int, body: bytes) -> dict:
    """Every answer as a dict. JSON objects pass through; anything else becomes {"result": "error",
    "error": "HTTP <status>, not JSON"} (a web page is marked, so a Cloudflare block is told apart)."""
    text = body.decode("utf-8", "replace") if isinstance(body, (bytes, bytearray)) else str(body or "")
    if status == 0:
        return {"result": "error", "error": clean(text) or "network: no answer"}
    try:
        obj = json.loads(text)
    except ValueError:
        obj = None
    if isinstance(obj, dict):
        return obj
    out = {"result": "error", "error": f"HTTP {status}, not JSON"}
    if text.lstrip().startswith("<"):
        out["web_page"] = True
    return out


def error_text(ans: dict) -> str:
    """The Kraken error shapes: {"error"}, {"errors": [{code, message}] or [str]}, {"status": "NOT_FOUND"}, plain
    text; plus the auth service's {"error", "message", "suberror"}."""
    parts = []
    err, msg = ans.get("error"), ans.get("message")
    if isinstance(err, str) and err:
        parts.append(err)
    if isinstance(msg, str) and msg and msg != err:
        parts.append(f"({msg})")
    rows = ans.get("errors")
    for row in rows if isinstance(rows, list) else []:
        if isinstance(row, dict):
            parts.append(f"code {row.get('code')}: {row.get('message')}")
        elif isinstance(row, str) and row and row != err:  # DOC ErrorResponse: "errors" is a list of error strings
            parts.append(row)
    if not parts and isinstance(ans.get("status"), str):
        parts.append(ans["status"])
    return clean(" ".join(parts)) or "no error text"


def is_nonce_error(ans: dict) -> bool:
    return ans.get("result") != "success" and "nonce" in error_text(ans).lower()


def success(status: int, ans: dict) -> bool:
    return status == 200 and ans.get("result") == "success"


def web_page(ans: dict) -> bool:
    return ans.get("web_page") is True


def edge_refusal(status: int) -> bool:
    """HTTP 403 and 429 come from Kraken's network edge (Cloudflare, rate limits), not from a judgement of the key."""
    return status in (403, 429)


def is_refusal(status: int, ans: dict) -> bool:
    """Kraken said no to the key."""
    return "authenticationError" in error_text(ans) or status == 401


def parse_time(text: object) -> float | None:
    if not isinstance(text, str):
        return None
    try:
        when = dt.datetime.fromisoformat(text.strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    if when.tzinfo is None:
        when = when.replace(tzinfo=dt.UTC)
    return when.timestamp()


# ---------------------------------------------------------------- the WebSocket (stdlib, RFC 6455, client side)


def ws_frame(opcode: int, payload: bytes, mask: bytes) -> bytes:
    """One final client frame; client frames are always masked."""
    size = len(payload)
    if size < 126:
        head = bytes([0x80 | opcode, 0x80 | size])
    elif size < 65536:
        head = bytes([0x80 | opcode, 0x80 | 126]) + size.to_bytes(2, "big")
    else:
        head = bytes([0x80 | opcode, 0x80 | 127]) + size.to_bytes(8, "big")
    return head + mask + bytes(b ^ mask[i % 4] for i, b in enumerate(payload))


class WsLink:
    """A WebSocket over a connected socket: text frames out, text messages in. Pings are not answered (the session
    lasts a few seconds and sends no frame beyond the challenge, the subscribe and the close)."""

    def __init__(self, sock):
        self._sock = sock
        self._buf = b""

    def _read(self, size: int) -> bytes:
        while len(self._buf) < size:
            chunk = self._sock.recv(min(max(size - len(self._buf), 4096), 1 << 20))
            if not chunk:
                raise ConnectionError("the WebSocket closed")
            self._buf += chunk
        out, self._buf = self._buf[:size], self._buf[size:]
        return out

    def read_head(self) -> bytes:
        """The HTTP head of the upgrade answer; bytes after it stay for the frames."""
        while b"\r\n\r\n" not in self._buf:
            if len(self._buf) > WS_MAX_HEAD:
                raise ValueError("the WebSocket upgrade answer is too long")
            chunk = self._sock.recv(4096)
            if not chunk:
                raise ConnectionError("the WebSocket closed during the upgrade")
            self._buf += chunk
        head, self._buf = self._buf.split(b"\r\n\r\n", 1)
        if len(head) > WS_MAX_HEAD:
            raise ValueError("the WebSocket upgrade answer is too long")
        return head

    def send_text(self, text: str) -> None:
        self._sock.sendall(ws_frame(0x1, text.encode("utf-8"), os.urandom(4)))

    def recv_text(self) -> str | None:
        """The next text (or binary) message; None when the server closes."""
        parts: list[bytes] = []
        total = 0
        while True:
            b0, b1 = self._read(2)
            fin, opcode, size = b0 & 0x80, b0 & 0x0F, b1 & 0x7F
            if size == 126:
                size = int.from_bytes(self._read(2), "big")
            elif size == 127:
                size = int.from_bytes(self._read(8), "big")
            if size > WS_MAX_BYTES:
                raise ValueError("a WebSocket frame is too large")
            mask = self._read(4) if b1 & 0x80 else b""
            payload = self._read(size)
            if mask:
                payload = bytes(b ^ mask[i % 4] for i, b in enumerate(payload))
            if opcode == 0x8:
                return None
            if opcode in (0x9, 0xA):
                continue
            if opcode not in (0x0, 0x1, 0x2):
                raise ValueError("an unknown WebSocket frame")
            total += size
            if total > WS_MAX_BYTES:
                raise ValueError("a WebSocket message is too large")
            parts.append(payload)
            if fin:
                return b"".join(parts).decode("utf-8", "replace")

    def close(self) -> None:
        try:
            self._sock.sendall(ws_frame(0x8, b"", os.urandom(4)))
        except OSError:
            pass
        finally:
            self._sock.close()


def ws_upgrade_ok(head: bytes, key: str) -> None:
    lines = head.decode("latin-1").split("\r\n")
    status = lines[0].split()
    if len(status) < 2 or status[1] != "101":
        raise ValueError(f"the WebSocket upgrade was refused ({clean(lines[0], 60)})")
    fields = {}
    for line in lines[1:]:
        name, _, value = line.partition(":")
        fields[name.strip().lower()] = value.strip()
    want = base64.b64encode(hashlib.sha1((key + WS_GUID).encode()).digest()).decode()
    if fields.get("sec-websocket-accept") != want:
        raise ValueError("the WebSocket upgrade answer is not valid")


def ws_connect(timeout: float = 15) -> WsLink:
    """A TLS WebSocket to wss://futures.kraken.com/ws/v1 (the same host, so the same address family as the reads)."""
    raw = socket.create_connection((WS_HOST, 443), timeout=timeout)
    try:
        sock = ssl.create_default_context().wrap_socket(raw, server_hostname=WS_HOST)
        key = base64.b64encode(os.urandom(16)).decode()
        sock.sendall((f"GET {WS_PATH} HTTP/1.1\r\nHost: {WS_HOST}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                      f"Sec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\nUser-Agent: {USER_AGENT}\r\n\r\n")
                     .encode())
        link = WsLink(sock)
        ws_upgrade_ok(link.read_head(), key)
        return link
    except BaseException:
        raw.close()
        raise


def ws_message(text: str | None) -> dict | None:
    """A WebSocket message as a dict; None when the session ended; {} for anything that is not a JSON object."""
    if text is None:
        return None
    try:
        obj = json.loads(text)
    except ValueError:
        return {}
    return obj if isinstance(obj, dict) else {}


def unified_of(snapshot: dict) -> tuple[str, str]:
    """unified_balances at the top level and inside flex_futures (U-KR-27): on, off or not shown, and where."""
    flex = snapshot.get("flex_futures")
    places = (("top level", snapshot.get("unified_balances")),
              ("flex_futures", flex.get("unified_balances") if isinstance(flex, dict) else None))
    on = [name for name, value in places if value is True]
    off = [name for name, value in places if value is False]
    if on:
        return "on", ", ".join(on)
    if off:
        return "off", ", ".join(off)
    return "not shown", ""


class Kraken:
    """GETs to futures.kraken.com. The key and the decoded private key live only in this object, in memory."""

    def __init__(self, key: str, secret: bytes, send=None, wall=None, pause=None, ws=None):
        self._key = key
        self._secret = secret
        self._send = send or transport
        self._wall = wall or WALL
        self._pause = pause or PAUSE
        self._ws = ws or ws_connect
        self._last_nonce = 0
        self.offset_ms = 0
        self.nonce_resigned = 0  # requests whose nonce was refused once and went through when signed again

    def __repr__(self) -> str:
        return "Kraken(<key hidden>)"

    @property
    def secret_length(self) -> int:
        return len(self._secret)

    def nonce(self) -> str:
        """Strictly increasing, in milliseconds of Kraken's time (the program's own signer uses the same base)."""
        self._last_nonce = max(self._last_nonce + 1, int(self._wall() * 1000) + self.offset_ms)
        return str(self._last_nonce)

    def public_get(self, path: str) -> tuple[int, dict]:
        status, body = self._send(HOST + path, {"Accept": "application/json", "User-Agent": USER_AGENT}, 20)
        return status, answer_of(status, body)

    def sync_clock(self) -> float | None:
        """Kraken has no time endpoint: serverTime of one small keyless ticker read gives the offset (KC23)."""
        before = self._wall()
        status, ans = self.public_get(CLOCK_PATH)
        after = self._wall()
        server = parse_time(ans.get("serverTime")) if status == 200 else None
        if server is None:
            return None
        self.offset_ms = int(round((server - (before + after) / 2) * 1000))
        return self.offset_ms / 1000

    def line_check(self) -> str | None:
        """"fixed", "other" (another IPv4) or "ipv6" from Kraken's /cdn-cgi/trace; None when it cannot tell. The same
        host as the signed reads, so the same route and address family."""
        status, body = self._send(TRACE_URL, {"User-Agent": USER_AGENT}, 10)
        if status != 200:
            return None
        for line in body.decode("utf-8", "replace").splitlines():
            if line.startswith("ip="):
                try:
                    address = ipaddress.ip_address(line[3:].strip())
                except ValueError:
                    return None
                if address.version == 6:
                    return "ipv6"
                return "fixed" if str(address) == FIXED_IP else "other"
        return None

    def _signed_once(self, url_path: str, signed_path: str, post_data: str, with_nonce: bool) -> tuple[int, dict]:
        headers = {"APIKey": self._key, "Accept": "application/json", "User-Agent": USER_AGENT}
        n = ""
        if with_nonce:
            n = self.nonce()
            headers["Nonce"] = n
        headers["Authent"] = authent(post_data, n, signed_path, self._secret)
        status, body = self._send(HOST + url_path, headers, 20)
        return status, answer_of(status, body)

    def signed_get(self, url_path: str, signed_path: str, post_data: str = "",
                   with_nonce: bool = True) -> tuple[int, dict]:
        """A signed GET (postData is the query string). One nonce refusal is signed again once, a second later."""
        status, ans = self._signed_once(url_path, signed_path, post_data, with_nonce)
        if with_nonce and is_nonce_error(ans):
            self._pause(1.0)
            status, ans = self._signed_once(url_path, signed_path, post_data, with_nonce)
            if not is_nonce_error(ans):
                self.nonce_resigned += 1
        return status, ans

    def derivatives_get(self, path: str) -> tuple[int, dict]:
        return self.signed_get("/derivatives" + path, path)

    def unified_wallet(self) -> tuple[str, str, str]:
        """One private WS session: the challenge, one balances subscribe, the snapshot, closed. Returns (verdict,
        where, why): verdict on, off or not shown."""
        link = None
        try:
            link = self._ws()
            link.send_text(json.dumps({"event": "challenge", "api_key": self._key}))
            challenge = None
            for _ in range(WS_MAX_MESSAGES):
                msg = ws_message(link.recv_text())
                if msg is None:
                    return "not shown", "", "the session ended before the challenge"
                if msg.get("event") == "challenge" and isinstance(msg.get("message"), str):
                    challenge = msg["message"]
                    break
                if msg.get("event") in ("error", "challenge_failure", "alert"):
                    return "not shown", "", clean(msg.get("message") or msg.get("event"), 80)
            if challenge is None:
                return "not shown", "", "no challenge arrived"
            link.send_text(json.dumps({"event": "subscribe", "feed": "balances", "api_key": self._key,
                                       "original_challenge": challenge,
                                       "signed_challenge": sign_challenge(challenge, self._secret)}))
            for _ in range(WS_MAX_MESSAGES):
                msg = ws_message(link.recv_text())
                if msg is None:
                    return "not shown", "", "the session ended before the balances snapshot"
                if msg.get("feed") == "balances_snapshot":
                    verdict, where = unified_of(msg)
                    return verdict, where, ""
                if msg.get("event") in ("error", "subscribed_failed", "alert"):
                    return "not shown", "", clean(msg.get("message") or msg.get("event"), 80)
            return "not shown", "", "no balances snapshot arrived"
        except (OSError, ValueError) as exc:
            return "not shown", "", f"no WebSocket session: {type(exc).__name__}"
        finally:
            if link is not None:
                link.close()


# ---------------------------------------------------------------- the report


PASTE_DEFAULTS = {"auth": "not read", "history": "not read", "general": "not shown", "withdrawal": "not shown",
                  "ip": "not shown", "line": "unknown", "secret_len": "?", "unified": "not read", "pnl": "not read",
                  "instruments": "not read", "account_log": "not read"}


class Report:
    """Collects PROBLEM lines (each with its fix) and the PASTE-BACK facts; prints through a scrubber that hides the
    key's values."""

    def __init__(self, out=print, hide=()):
        self._out = out
        self._hide = sorted({h for h in hide if isinstance(h, str) and len(h) >= 8}, key=len, reverse=True)
        _HIDDEN[:] = self._hide
        self.fixes: list[str] = []
        self.facts = dict(PASTE_DEFAULTS)

    def say(self, text: str = "") -> None:
        for value in self._hide:
            text = text.replace(value, "[hidden]")
        self._out(text)

    def section(self, title: str) -> None:
        self.say(f"\n--- {title} ---")

    def problem(self, what: str, fix: str) -> None:
        self.fixes.append(fix)
        self.say(f"  PROBLEM: {what}")
        self.say(f"    Fix: {fix}")

    def note(self, text: str) -> None:
        self.say(f"  NOTE: {text}")

    def fact(self, name: str, value: str) -> None:
        self.facts[name] = clean(value, 600)

    def finish(self) -> int:
        if not self.fixes:
            self.say("\nRESULT: " + READY_LINE)
            code = 0
        else:
            steps = list(dict.fromkeys(self.fixes))
            self.say(f"\nRESULT: NOT READY. Fix {'this' if len(steps) == 1 else f'these {len(steps)} things'},"
                     " then run this check again:")
            for number, step in enumerate(steps, 1):
                self.say(f"  {number}. {step}")
            code = 1
        self.paste_back()
        return code

    def paste_back(self) -> None:
        f, count = self.facts, len(self.fixes)
        verdict = "READY" if not count else "NOT READY"
        self.say("\n" + PASTE_HEAD)
        for line in (f"RESULT: {verdict} ({count} problem{'' if count == 1 else 's'})",
                     f"signed path forms: auth {f['auth']}; history {f['history']}",
                     f"key levels: General API {f['general']}; Withdrawal API {f['withdrawal']}",
                     f"IP binding: {f['ip']}; line check: {f['line']}",
                     f"private key length: {f['secret_len']} bytes",
                     f"Unified Wallet: {f['unified']}",
                     f"PnL currency account-wide: {f['pnl']}",
                     f"trading/instruments: {f['instruments']}",
                     f"account-log info / margin_account: {f['account_log']}"):
            self.say(line)
        self.say(PASTE_END)


def num(value: object) -> float | None:
    """A finite number from a JSON number or a decimal string (cash balances are strings); else None."""
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        out = float(value)
    elif isinstance(value, str):
        try:
            out = float(value)
        except ValueError:
            return None
    else:
        return None
    return out if math.isfinite(out) else None


def usd(value: float | None) -> str:
    return "?" if value is None else f"{value:,.2f}"


def qty(value: float) -> str:
    return f"{value:,.8f}".rstrip("0").rstrip(".")


def coin(name: object) -> str:
    """Kraken's wallet names: "xbt" / "XBT" is BTC (the one stem/base mismatch, plan 4.1)."""
    text = clean(name, 20).upper()
    return "BTC" if text == "XBT" else text


def mask(text: object) -> str:
    return (text[:4] + "..." + text[-4:]) if isinstance(text, str) and len(text) > 10 else "?"


def level_name(value: object) -> str:
    return LEVEL.get(value, clean(value, 30)) if value else "not shown"


# ---------------------------------------------------------------- the key


def read_key(client: Kraken) -> tuple[str | None, dict, list]:
    """The key check: FULL, then SHORT, then FULL with no Nonce header, each only after a 401 (U-KR-2)."""
    tried = []
    for form, signed_path, with_nonce in (("FULL", CHECK_FULL, True), ("SHORT", CHECK_SHORT, True),
                                          ("NONONCE", CHECK_FULL, False)):
        status, ans = client.signed_get(CHECK_FULL, signed_path, with_nonce=with_nonce)
        if status == 200 and isinstance(ans.get("permissions"), dict):
            return form, ans, tried
        tried.append((form, status, ans))
        if status != 401:
            break
    return None, {}, tried


def refused_fix(line: str | None) -> str:
    if line in ("other", "ipv6"):
        return ("run the check inside the trader container whose traffic leaves through the relay: this line is not"
                f" the fixed IP {FIXED_IP}, so a key bound to that address is refused here, as it should be")
    text = ("copy the API key and the private key again, in full; it must be a Kraken Derivatives (Futures) key"
            f" (a Spot key does not work here) whose IP restriction holds {FIXED_IP} alone")
    if line is None:
        text += ", and run the check inside the trader container whose traffic leaves through the relay"
    return text


def ip_verdict(check: dict) -> tuple[str, str, str]:
    """The exact-set rule (plan 4.7, [J] G2, si 4.5 ATK-10): (verdict, what to print, the problem; "" when exact).
    Verdicts: exact, other ranges, unbound, not shown. Other addresses are counted, never printed."""
    many, one = check.get("allowedCidrBlocks"), check.get("allowedCidrBlock")
    legacy = one.strip() if isinstance(one, str) and one.strip() else None
    if not isinstance(many, list):
        return ("not shown", "not shown by Kraken",
                "Kraken did not show which IP addresses may use this key, so the binding to the fixed IP is not proven.")
    entries = [b for b in many if not (isinstance(b, str) and not b.strip())]
    if not entries and legacy is None:
        return "unbound", "OFF (any address may use the key)", ("the key is not bound to the fixed IP; anyone holding"
                                                               " it could use it from anywhere.")
    fixed = ipaddress.ip_network(f"{FIXED_IP}/32")
    nets, bad = set(), 0
    for entry in entries + ([legacy] if legacy is not None else []):
        try:
            nets.add(ipaddress.ip_network(entry.strip(), strict=False))
        except (ValueError, TypeError, AttributeError):
            bad += 1
    if not entries:
        return ("not shown", "only in Kraken's old single field, not in the list",
                "Kraken's list of allowed addresses is empty, so the binding to the fixed IP alone is not proven.")
    if nets == {fixed} and not bad:
        return "exact", f"ON, {FIXED_IP}/32 alone", ""
    anywhere = sorted(str(n) for n in nets if n.prefixlen == 0)
    if anywhere:
        return ("other ranges", f"OFF in effect (the list holds {', '.join(anywhere)}, which allows every address)",
                "the key is not bound to the fixed IP alone; anyone holding it could use it from anywhere.")
    others = len(nets - {fixed}) + bad
    shown = [f"{FIXED_IP}/32"] if fixed in nets else []
    extra = f"{others} other range{'s' if others != 1 else ''} (not shown)"
    return ("other ranges", "ON, " + " and ".join(shown + [extra]),
            f"the key allows other addresses beside {FIXED_IP}; each of them could use it.")


def judge_ip(report: Report, check: dict, line: str | None) -> None:
    verdict, shown, what = ip_verdict(check)
    report.fact("ip", verdict)
    report.say(f"IP restriction: {shown}")
    if verdict == "exact":
        if line in ("other", "ipv6"):
            report.problem(f"Kraken accepted the key from this line, which is not {FIXED_IP}, although the key allows"
                           " only that address: the IP restriction is not enforced.",
                           f"do not use this key; {SEND_LEAD}")
    elif verdict == "unbound":
        report.problem(what, UNBOUND_FIX)
    elif verdict == "other ranges":
        report.problem(what, REMOVE_FIX)
    else:
        report.problem(what, f"make sure the key's IP restriction holds {FIXED_IP} alone, then {SEND_LEAD}")


def judge_key(report: Report, check: dict, line: str | None) -> None:
    perms = check.get("permissions") if isinstance(check.get("permissions"), dict) else {}
    general, transfer = perms.get("general"), perms.get("transfer")
    report.fact("general", level_name(general))
    report.fact("withdrawal", level_name(transfer))
    report.say(f"General API: {level_name(general)}")
    if general not in GENERAL_OK:
        report.problem("General API must be 'Read Only' (this check key) or 'Full Access'; with any other level the"
                       " account cannot be read.", f"delete this key in Kraken and {NEW_KEY}")
    elif general == "READ_ONLY":
        report.note(f"{CHECK_KEY_NOTE}.")
    report.say(f"Withdrawal API (Kraken calls it 'transfer' here): {level_name(transfer)}")
    if transfer not in LEVEL:
        report.problem("Kraken did not show the Withdrawal API level, so 'No Access' is not proven.",
                       f"make sure the key's Withdrawal API is 'No Access', then {SEND_LEAD}")
    elif transfer != "NO_ACCESS":
        report.problem("the key can move money out of the account: delete it now.",
                       f"delete this key in Kraken and {NEW_KEY}")
    judge_ip(report, check, line)
    report.say(f"Account: {mask(check.get('accountUid'))}; key created {clean(check.get('createdAt') or '?', 40)};"
               " Kraken keys have no expiry date")


# ---------------------------------------------------------------- the account


def read_problem(report: Report, what: str, status: int, ans: dict, line: str | None) -> str:
    """One PROBLEM line for a refused or failed read; returns the fix it gave."""
    err = error_text(ans)
    if is_nonce_error(ans):
        what = f"{what}: Kraken refused the request number (nonce) twice ({err})."
        fix = "wait a minute and run the check again"
    elif status == 0:
        what = f"{what}: Kraken could not be reached from this line ({err})."
        fix = "check the router's internet line and the relay, then run the check again"
    elif edge_refusal(status):
        what = f"{what}: {EDGE_LINE} (HTTP {status})."
        fix = f"try again in 10 minutes; if it repeats, {SEND_LEAD}"
    elif web_page(ans):
        what = f"{what}: Kraken's web shield (Cloudflare) answered instead of Kraken ({err})."
        fix = f"wait ten minutes and run the check again; if it repeats, {SEND_LEAD}"
    elif "accountInactive" in err or "invalidAccount" in err:
        what = f"{what}: the Kraken Derivatives account is not active ({err})."
        fix = ("finish the full verification on kraken.com, then in Kraken Pro open Derivatives (Futures) and accept"
               " its terms")
    elif is_refusal(status, ans):
        what = f"{what}: Kraken refused the key (HTTP {status} {err})."
        fix = refused_fix(line)
    else:
        what = f"{what} failed (HTTP {status} {err})."
        fix = f"run the check again in a few minutes; if it repeats, {SEND_LEAD}"
    report.problem(what, fix)
    return fix


def balances_of(account: object) -> dict:
    rows = account.get("balances") if isinstance(account, dict) else None
    return rows if isinstance(rows, dict) else {}


def judge_wallet(report: Report, accounts: dict) -> None:
    flex = accounts.get("flex") if isinstance(accounts.get("flex"), dict) else None
    cash = {coin(k): num(v) for k, v in balances_of(accounts.get("cash")).items() if num(v)}
    if cash:
        report.say("Futures cash wallet (the bot does not use it): "
                   + ", ".join(f"{c} {qty(v)}" for c, v in sorted(cash.items())))
    old = sorted(clean(name, 30) for name, acc in accounts.items()
                 if name not in ("cash", "flex") and any(num(v) for v in balances_of(acc).values()))
    if old:
        report.note(f"older single-collateral accounts hold funds ({', '.join(old)}); the bot uses only the"
                    " multi-collateral wallet.")
    if flex is None:
        report.problem("no multi-collateral wallet was found on this account.",
                       "in Kraken Pro open Derivatives (Futures), accept its terms, then transfer USDT from Spot"
                       " to Derivatives (the multi-collateral wallet)")
        return
    held: dict[str, float] = {}
    rows = flex.get("currencies") if isinstance(flex.get("currencies"), dict) else {}
    lines = []
    for name, row in sorted(rows.items()):
        if not isinstance(row, dict):
            continue
        amount = num(row.get("quantity"))
        if not amount:
            continue
        ccy = coin(name)
        held[ccy] = held.get(ccy, 0.0) + amount
        value, collateral = num(row.get("value")), num(row.get("collateral"))
        haircut = f", haircut {1 - collateral / value:.2%}" if value and collateral is not None else ""
        lines.append(f"  {ccy}: {qty(amount)} (worth {usd(value)} USD, usable as margin {usd(collateral)} USD{haircut})")
    collateral_value, equity = num(flex.get("collateralValue")), num(flex.get("marginEquity"))
    report.say(f"Multi-collateral wallet: worth {usd(num(flex.get('balanceValue')))} USD, usable as margin"
               f" {usd(collateral_value)} USD, margin equity {usd(equity)} USD, available"
               f" {usd(num(flex.get('availableMargin')))} USD")
    for line in lines:
        report.say(line)
    if collateral_value is not None and equity is not None:
        report.say(f"  The bot would size from {usd(min(collateral_value, equity))} USD (the smaller of the usable"
                   " margin and the margin equity)")
    bad = [c for c in held if c not in GOOD_COLLATERAL + ACCEPTED_COLLATERAL]
    if bad:
        report.problem(f"the multi-collateral wallet holds {', '.join(bad)}; the bot trades only with USDT or USD"
                       " collateral (other coins block Kraken trading).",
                       f"keep only USDT or USD in the Kraken derivatives wallet: move {', '.join(bad)} back to Spot"
                       " (or sell it) in Kraken Pro")
    if any(c in ACCEPTED_COLLATERAL for c in held):
        report.note("USDC is accepted by the bot, but the plan is USDT or USD; converting it is optional.")
    funded = (collateral_value or 0) > 0 or any(held.get(c, 0) > 0 for c in GOOD_COLLATERAL)
    if not funded:
        fix = "in Kraken Pro transfer USDT from Spot to Derivatives (the multi-collateral wallet); the plan is about 200"
        if cash:
            fix += "; your futures cash wallet has funds: move them into the multi-collateral wallet"
        report.problem("the multi-collateral wallet is empty.", fix)


def judge_pnl(report: Report, status: int, ans: dict) -> None:
    if not success(status, ans):
        report.fact("pnl", "not shown")
        report.say(f"PnL currency: not readable now (HTTP {status} {error_text(ans)}); the program reads it again"
                   " when the key is connected")
        return
    wide = ans.get("accountWidePnlCurrency")
    report.fact("pnl", "USD" if wide == "USD" else "not USD" if isinstance(wide, str) and wide else "not shown")
    prefs = ans.get("preferences") if isinstance(ans.get("preferences"), list) else []
    others = [p for p in prefs if isinstance(p, dict) and p.get("pnlCurrency") != "USD"]
    if wide == "USD" and not others:
        report.say("PnL currency: USD on every market")
        return
    shown = ", ".join(f"{clean(p.get('symbol'), 30)} {clean(p.get('pnlCurrency'), 10)}" for p in others[:10])
    more = f" and {len(others) - 10} more" if len(others) > 10 else ""
    report.say(f"PnL currency: account-wide {clean(wide, 10) if wide else 'not shown'}"
               + (f"; markets not in USD: {shown}{more}" if others else ""))
    report.note(f"{PNL_NOTE}.")


def judge_leverage(report: Report, status: int, ans: dict) -> None:
    prefs = ans.get("leveragePreferences") if success(status, ans) else None
    if not isinstance(prefs, list):
        report.say(f"Leverage settings: not readable now (HTTP {status} {error_text(ans)})")
        return
    rows = [p for p in prefs if isinstance(p, dict)]
    shown = ", ".join(f"{clean(p.get('symbol'), 30)} {clean(p.get('maxLeverage'), 10)}x" for p in rows[:8])
    shown += ", ..." if len(rows) > 8 else ""
    report.say(f"Markets set to isolated with a max leverage: {len(rows)}" + (f" ({shown})" if rows else ""))
    report.say("  All others are cross; the bot sets isolated per coin itself before its first trade there.")


def judge_flat(report: Report, positions: tuple[int, dict], orders: tuple[int, dict]) -> None:
    pos = positions[1].get("openPositions") if success(*positions) else None
    ords = orders[1].get("openOrders") if success(*orders) else None
    if not isinstance(pos, list) or not isinstance(ords, list):
        report.say("Open positions and orders: not readable now")
        return
    symbols = sorted({clean(p.get("symbol"), 30) for p in pos if isinstance(p, dict)})
    report.say(f"Open positions: {len(pos)}" + (f" ({', '.join(symbols)})" if symbols else "")
               + f", open orders (stops included): {len(ords)}")
    if pos or ords:
        report.note("the bot starts on a flat account: close them in Kraken Pro, or tell the lead.")


def read_history(report: Report, client: Kraken) -> None:
    """account-log in the FULL form, then SHORT after a refusal (U-KR-2); only info and margin_account (U-KR-29)."""
    form, rows = None, None
    for name, signed_path in (("FULL", HISTORY_FULL), ("SHORT", HISTORY_SHORT)):
        status, ans = client.signed_get(f"{HISTORY_FULL}?{HISTORY_QUERY}", signed_path, HISTORY_QUERY)
        logs = ans.get("logs") if status == 200 else None
        if isinstance(logs, list):
            form, rows = name, logs
            break
        report.say(f"  account-log signed with the {name} form: HTTP {status} {error_text(ans)}")
        if not is_refusal(status, ans):
            break
    report.fact("history", form or "none")
    report.say(f"history: {form or 'none'} (the signed path form of the history service; it settles U-KR-2)")
    if rows is None:
        return
    pairs = []
    for row in rows:
        if isinstance(row, dict) and len(pairs) < 25:
            pairs.append((clean(row.get("info") or "?", 60), clean(row.get("margin_account") or "?", 40)))
    for info, account in pairs:
        report.say(f"  info: {info}; margin_account: {account}")
    report.fact("account_log", "; ".join(f"{info} / {account}" for info, account in pairs) or "none")


def judge_unified(report: Report, result: tuple[str, str, str]) -> None:
    verdict, where, why = result
    shown = f"{verdict} ({where})" if where else verdict
    report.fact("unified", shown)
    report.say(f"Unified Wallet: {shown}" + (f" ({why})" if why else ""))
    if verdict == "on":
        report.problem("the account is on Kraken's Unified Wallet; the bot refuses Kraken entries on it.", UW_FIX)
    elif verdict == "not shown":
        report.say(f"  {UW_CONFIRM}")


def judge_instruments(report: Report, status: int, ans: dict) -> None:
    """Key names, the row count and the payward-only diagnostic (U-KR-7); no value is printed."""
    if status != 200 or ans.get("result") == "error":
        report.fact("instruments", f"not readable (HTTP {status})")
        report.say(f"trading/instruments: not readable (HTTP {status} {error_text(ans)})")
        return
    rows = ans.get("instruments")
    if not isinstance(rows, list):
        rows = next((v for v in ans.values() if isinstance(v, list) and any(isinstance(r, dict) for r in v)), [])
    rows = [r for r in rows if isinstance(r, dict)]
    top = ", ".join(sorted(clean(k, 120) for k in ans))
    xbt = next((r for r in rows if str(r.get("symbol", "")).upper() == "PF_XBTUSD"), None)
    symbols = {str(r.get("symbol", "")).upper() for r in rows}
    found = sum(1 for s in PAYWARD_ONLY if s in symbols)
    payward = f"yes ({found} of {len(PAYWARD_ONLY)})" if found else "no"
    report.say(f"trading/instruments top-level keys: {top}")
    if xbt is None:
        report.say("PF_XBTUSD row: not found")
        row_fact = "PF_XBTUSD row not found"
    else:
        keys = ", ".join(sorted(clean(k, 120) for k in xbt))
        report.say(f"PF_XBTUSD row keys: {keys}")
        row_fact = f"PF_XBTUSD row keys [{keys}]"
    report.say(f"rows: {len(rows)}")
    report.say(f"markets permitted only to payward_digital_solutions present: {payward}")
    report.fact("instruments", f"top keys [{top}]; {row_fact}; rows {len(rows)}; payward-only markets present:"
                               f" {payward}")


# ---------------------------------------------------------------- the whole check


LINE_FACT = {"fixed": "fixed IPv4", "other": "other IPv4", "ipv6": "IPv6", None: "unknown"}


def run_check(client: Kraken, report: Report) -> int:
    report.section("This line")
    report.fact("secret_len", str(client.secret_length))
    offset = client.sync_clock()
    if offset is None:
        report.say("Kraken's clock: not readable (the nonce uses this machine's clock)")
    else:
        report.say(f"Kraken's clock: this machine differs by about {round(offset, 1) + 0.0:+.1f} s (the nonce"
                   " follows Kraken's time, so this does not matter)")
        if abs(offset) > 5:
            report.note("this machine's clock is off; the router's NTP should correct it.")
    line = client.line_check()
    report.fact("line", LINE_FACT.get(line, "unknown"))
    lead = f"Leaves the internet through the fixed IP {FIXED_IP}: "
    if line == "fixed":
        report.say(lead + "yes (the relay)")
    elif line == "other":
        report.say(lead + f"no, {OTHER_LINE} (the address is not shown)")
    elif line == "ipv6":
        report.say(lead + "no, IPv6 (the address is not shown)")
        report.problem(f"{IPV6_LINE}.", "make this container reach futures.kraken.com over IPv4 only; tell the lead"
                                        " (U-KR-31)")
    else:
        report.say(lead + "could not tell")

    report.section("Kraken Derivatives account")
    status, acc = client.derivatives_get(ACCOUNTS_PATH)
    accounts = acc.get("accounts") if success(status, acc) else None
    reachable = isinstance(accounts, dict)
    report.say("Futures account: reachable" if reachable
               else f"Futures account: not read (HTTP {status} {error_text(acc)})")

    report.section("Kraken key")
    form, check, tried = read_key(client)
    report.fact("auth", form or "none")
    for tried_form, tried_status, tried_ans in tried:
        report.say(f"  key check signed with the {tried_form} form: HTTP {tried_status} {error_text(tried_ans)}")
    report.say(f"auth: {form or 'none'} (the signed path form of the key-check service; it settles U-KR-2)")
    if form:
        judge_key(report, check, line)

    if not reachable:
        if form is None and is_refusal(status, acc) and not edge_refusal(status):
            report.problem(f"Kraken refused the key (key check: HTTP {tried[-1][1] if tried else '?'}; account read:"
                           f" HTTP {status} {error_text(acc)}).", refused_fix(line))
        else:
            fix = read_problem(report, "the futures account read", status, acc, line)
            if form is None:
                report.problem("the key's permissions could not be read either.", fix)
        report.say("(the other account reads were skipped)")
        return report.finish()
    report.section("Wallet and settings")
    if form is None:
        last_status, last_ans = (tried[-1][1], tried[-1][2]) if tried else (0, {})
        if len(tried) == 3 and all(t[1] == 401 for t in tried):
            report.problem(f"{U_KR_2_LINE}.", SEND_LEAD)
        elif edge_refusal(last_status) or last_status == 0:
            read_problem(report, "the key check", last_status, last_ans, line)
        else:
            report.problem("the key works for the account, but Kraken's key check did not answer, so General API,"
                           " Withdrawal API and the IP restriction are not proven.", f"do not use this key; {SEND_LEAD}")
    judge_wallet(report, accounts)
    judge_pnl(report, *client.derivatives_get("/api/v3/pnlpreferences"))
    judge_leverage(report, *client.derivatives_get("/api/v3/leveragepreferences"))
    judge_flat(report, client.derivatives_get("/api/v3/openpositions"), client.derivatives_get("/api/v3/openorders"))

    report.section("Account log (history service)")
    read_history(report, client)

    report.section("Unified Wallet")
    judge_unified(report, client.unified_wallet())

    report.section("Account platform (trading/instruments)")
    judge_instruments(report, *client.derivatives_get(INSTRUMENTS_PATH))

    report.section("Fees")
    report.say(FEE_LINE)
    if client.nonce_resigned:
        report.say(f"\nKraken refused the nonce of {client.nonce_resigned} request(s) once; each went through when"
                   " signed again.")
    return report.finish()


def interactive() -> bool:
    """Both ends are a terminal: getpass can hide what he types and he sees the questions."""
    try:
        return bool(sys.stdin is not None and sys.stdout is not None and sys.stdin.isatty() and sys.stdout.isatty())
    except (AttributeError, ValueError, OSError):
        return False


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if args == ["--selftest"]:
        return selftest()
    if args:
        print(USAGE)
        return 2
    if not interactive():
        print(TTY_LINE)
        return 2
    reconfigure = getattr(sys.stdout, "reconfigure", None)
    if reconfigure is not None:
        try:
            reconfigure(errors="replace")  # the Unified Wallet fix is Arabic; never a crash on an odd terminal
        except (ValueError, OSError):
            pass
    for line in HEADER:
        print(line)
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", getpass.GetPassWarning)
            key = "".join(getpass.getpass("API key (public key): ").split())
            secret_text = getpass.getpass("Private key: ")
    except getpass.GetPassWarning:
        print("RESULT: stopped. This window cannot hide what you type; run the check in an interactive terminal"
              " (ssh -t).")
        return 2
    except (EOFError, KeyboardInterrupt):
        print("\nRESULT: stopped.")
        return 2
    if not key or not secret_text.strip():
        print("RESULT: stopped, a value is empty.")
        return 2
    secret = decode_private_key(secret_text)
    if secret is None:
        print("RESULT: stopped, the private key is not valid base64 (copy it again, all of it).")
        return 2
    compact = "".join(secret_text.split())
    report = Report(print, hide=(key, secret_text.strip(), compact, compact.rstrip("=")))
    try:
        return run_check(Kraken(key, secret), report)
    except KeyboardInterrupt:
        print("\nRESULT: stopped.")
        return 2
    except Exception as exc:  # noqa: BLE001 - never a traceback in his window; the type is enough for the lead
        print(f"\nRESULT: stopped by an unexpected answer ({type(exc).__name__}); send this output to the lead.")
        return 2


# ---------------------------------------------------------------- --selftest (offline, built-in sample answers)

SAMPLE_SECRET_B64 = "7zxMEF5p/Z8l2p2U7Ghv6x14Af+Fx+92tPgUdVQ748FOIrEoT9bgT+bTRfXc5pz8na+hL/QdrCVG7bh9KpT0eMTm"  # DOC
SAMPLE_KEY = "SelfTest" + "PublicKey+NotARealKey/0123456789abcdefghijklmnopqrstuvwxyzABCD"
SAMPLE_UID = "5d1e7c2a-0b4f-4e7d-9a35-2c8f1b6e9d40"
SAMPLE_HOME = "192.0.2.7"
SAMPLE_CHALLENGE = "c100b894-1729-464d-ace1-52dbce11db42"


def sample_answers() -> dict:
    """Shapes from the official docs (Check v3 API key, Get wallets, PnL and leverage preferences, account log)."""
    return {
        CHECK_FULL: {"apiKey": SAMPLE_KEY, "accountUid": SAMPLE_UID, "iiban": "AA08 N84G CPAR UN7A",
                     "createdAt": "2026-10-16T09:00:00Z", "permissions": {"general": "FULL_ACCESS",
                                                                          "transfer": "NO_ACCESS"},
                     "allowedCidrBlock": None, "allowedCidrBlocks": [f"{FIXED_IP}/32"]},
        ACCOUNTS_PATH: {"result": "success", "accounts": {
            "cash": {"type": "cashAccount", "balances": {"xbt": "0", "usdt": "0.00000000"}},
            "flex": {"type": "multiCollateralMarginAccount",
                     "currencies": {"USDT": {"quantity": 200.0, "value": 199.728, "collateral": 198.72936,
                                             "available": 200.0}},
                     "balanceValue": 199.728, "portfolioValue": 199.728, "collateralValue": 198.72936,
                     "initialMargin": 0, "initialMarginWithOrders": 0, "maintenanceMargin": 0, "pnl": 0,
                     "unrealizedFunding": 0, "totalUnrealized": 0, "totalUnrealizedAsMargin": 0,
                     "marginEquity": 198.72936, "availableMargin": 198.72936}}},
        "/api/v3/pnlpreferences": {"result": "success", "accountWidePnlCurrency": "USD", "preferences": []},
        "/api/v3/leveragepreferences": {"result": "success", "leveragePreferences": []},
        "/api/v3/openpositions": {"result": "success", "openPositions": []},
        "/api/v3/openorders": {"result": "success", "openOrders": []},
        INSTRUMENTS_PATH: {"result": "success", "instruments": [{"symbol": "PF_XBTUSD", "tradeable": True},
                                                                {"symbol": "PF_ETHUSD", "tradeable": True}]},
        HISTORY_FULL: {"accountUid": SAMPLE_UID, "logs": [
            {"id": 4711, "booking_uid": "0f0e0d0c-0000-4000-8000-000000000001", "asset": "usdt",
             "info": "cross-exchange transfer", "margin_account": "flex", "old_balance": 0.0, "new_balance": 200.0}]},
        CLOCK_PATH: {"result": "success", "ticker": {"symbol": "PF_XBTUSD"}},
    }


class SampleWs:
    """The private WebSocket for --selftest: answers the challenge and checks the signed subscribe."""

    def __init__(self, fake: "SampleKraken"):
        self.fake = fake
        self.inbox = [{"event": "info", "version": 1}]

    def send_text(self, text: str) -> None:
        msg = json.loads(text)
        if msg.get("event") == "challenge" and msg.get("api_key") == SAMPLE_KEY:
            self.inbox.append({"event": "challenge", "message": SAMPLE_CHALLENGE})
        elif (msg.get("event") == "subscribe" and msg.get("feed") == "balances"
              and msg.get("signed_challenge") == sign_challenge(SAMPLE_CHALLENGE, self.fake.secret)):
            snap = {"feed": "balances_snapshot", "flex_futures": {"balance_value": 199.728}}
            for place, value in self.fake.unified.items():
                (snap if place == "top" else snap["flex_futures"])["unified_balances"] = value
            self.inbox += [{"event": "subscribed", "feed": "balances"}, snap]
        else:
            self.inbox.append({"event": "error", "message": "refused"})

    def recv_text(self) -> str | None:
        return json.dumps(self.inbox.pop(0)) if self.inbox else None

    def close(self) -> None:
        self.fake.ws_closed += 1


class SampleKraken:
    """An in-memory futures.kraken.com for --selftest: checks every signature and answers from sample_answers()."""

    def __init__(self, forms=("FULL",), history_forms=("FULL",), refuse=False, nonce_refusals=0, egress=FIXED_IP,
                 edge=False):
        self.answers = sample_answers()
        self.forms = set(forms)
        self.history_forms = set(history_forms)
        self.refuse = refuse
        self.nonce_refusals = nonce_refusals
        self.egress = egress
        self.edge = edge
        self.unified = {"top": False}
        self.secret = base64.b64decode(SAMPLE_SECRET_B64)
        self.nonces: list[int] = []
        self.paths: list[str] = []
        self.ws_closed = 0
        self.t = 1792130400.0

    def wall(self) -> float:
        self.t += 0.01
        return self.t

    def pause(self, seconds: float) -> None:
        self.t += seconds

    def ws(self) -> SampleWs:
        return SampleWs(self)

    def send(self, url: str, headers: dict, timeout: float) -> tuple[int, bytes]:
        if url == TRACE_URL:
            return 200, f"fl=1\nip={self.egress}\nts=1\n".encode()
        path = url[len(HOST):]
        self.paths.append(path)
        stamp = dt.datetime.fromtimestamp(self.t, dt.UTC).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"
        if "APIKey" not in headers:
            return 200, json.dumps({**self.answers.get(path, {"result": "error", "error": "notFound"}),
                                    "serverTime": stamp}).encode()
        nonce = headers.get("Nonce")
        if nonce is not None:
            self.nonces.append(int(nonce))
        sig = headers["Authent"]
        if path == CHECK_FULL:
            ok = not self.refuse and (
                (nonce is not None and "FULL" in self.forms and sig == authent("", nonce, CHECK_FULL, self.secret))
                or (nonce is not None and "SHORT" in self.forms
                    and sig == authent("", nonce, CHECK_SHORT, self.secret))
                or (nonce is None and "NONONCE" in self.forms and sig == authent("", "", CHECK_FULL, self.secret)))
            if not ok:
                return 401, b'{"error":"api_key_not_found","message":"API key not found","suberror":null}'
            return 200, json.dumps(self.answers[CHECK_FULL]).encode()
        if path.startswith(HISTORY_FULL):
            forms = {"FULL": HISTORY_FULL, "SHORT": HISTORY_SHORT}
            if self.refuse or nonce is None or not any(
                    sig == authent(HISTORY_QUERY, nonce, forms[f], self.secret) for f in self.history_forms):
                return 401, b'{"result":"error","error":"authenticationError"}'
            return 200, json.dumps(self.answers[HISTORY_FULL]).encode()
        inner = path.removeprefix("/derivatives")
        if self.refuse or nonce is None or sig != authent("", nonce, inner, self.secret):
            return 200, json.dumps({"result": "error", "error": "authenticationError", "serverTime": stamp}).encode()
        if inner == ACCOUNTS_PATH and self.edge:
            return 403, b"<!DOCTYPE html><html><title>Attention Required!</title></html>"
        if inner == ACCOUNTS_PATH and self.nonce_refusals:
            self.nonce_refusals -= 1
            return 200, json.dumps({"result": "error", "error": "nonceBelowThreshold", "serverTime": stamp}).encode()
        return 200, json.dumps({**self.answers[inner], "serverTime": stamp}).encode()


def _selftest_run(fake: SampleKraken) -> tuple[int, str]:
    lines: list[str] = []
    report = Report(lines.append, hide=(SAMPLE_KEY, SAMPLE_SECRET_B64))
    client = Kraken(SAMPLE_KEY, base64.b64decode(SAMPLE_SECRET_B64), send=fake.send, wall=fake.wall,
                    pause=fake.pause, ws=fake.ws)
    code = run_check(client, report)
    return code, "\n".join(lines)


def selftest() -> int:
    results: list[tuple[str, bool, str]] = []
    secret = base64.b64decode(SAMPLE_SECRET_B64)
    got = sign_challenge(SAMPLE_CHALLENGE, secret)
    want = "4JEpF3ix66GA2B+ooK128Ift4XQVtc137N9yeg4Kqsn9PI0Kpzbysl9M1IeCEdjg0zl00wkVqcsnG4bmnlMb3A=="
    results.append(("WebSocket challenge vector (DOC)", got == want, ""))
    chain = authent("symbol=PF_XBTUSD", "1415957147987", "/api/v3/orderbook", secret)
    same = sign_challenge("symbol=PF_XBTUSD1415957147987/api/v3/orderbook", secret)
    results.append(("Authent = the challenge chain over postData + nonce + endpointPath", chain == same, ""))
    results.append(("private key with its padding removed decodes the same",
                    decode_private_key(SAMPLE_SECRET_B64.rstrip("=") + "\n") == secret
                    and decode_private_key("not base64!") is None, ""))

    def case(name: str, fake: SampleKraken, want_code: int, must: tuple = (), must_not: tuple = (),
             block_must_not: tuple = ()) -> None:
        code, text = _selftest_run(fake)
        block = text.split(PASTE_HEAD, 1)[1] if PASTE_HEAD in text else ""
        ok = (code == want_code and all(m in text for m in must) and not any(m in text for m in must_not)
              and SAMPLE_KEY not in text and SAMPLE_SECRET_B64.rstrip("=") not in text and SAMPLE_UID not in text
              and "AA08" not in text and SAMPLE_HOME not in text and "Keep" not in text
              and fake.nonces == sorted(set(fake.nonces)) and text.rstrip().endswith(PASTE_END)
              and not any(m in block for m in block_must_not + ("4711", "8000-0000", FIXED_IP, "5d1e")))
        results.append((name, ok, text))

    case("a fitting Full Access key and account give READY; the PASTE-BACK block holds no amount", SampleKraken(), 0,
         ("auth: FULL", "history: FULL", "General API: Full Access", "No Access", "USDT: 200", "RESULT: " + READY_LINE,
          FEE_LINE, "Unified Wallet: off (top level)", "info: cross-exchange transfer; margin_account: flex",
          "RESULT: READY (0 problems)", "IP binding: exact; line check: fixed IPv4", "private key length: 66 bytes"),
         ("PROBLEM", "feeschedules"), ("199.7", "198.7", "200"))
    fake = SampleKraken()
    fake.answers[CHECK_FULL]["permissions"]["general"] = "READ_ONLY"
    case("a READ_ONLY check key passes", fake, 0, ("General API: Read Only", CHECK_KEY_NOTE, "RESULT: READY."),
         ("PROBLEM",))
    fake = SampleKraken()
    fake.answers[CHECK_FULL]["permissions"]["general"] = "NO_ACCESS"
    case("General API NO_ACCESS fails", fake, 1, ("General API: No Access", NEW_KEY, "RESULT: NOT READY"))
    fake = SampleKraken()
    fake.answers[CHECK_FULL]["allowedCidrBlocks"] = [f"{FIXED_IP}/32", f"{SAMPLE_HOME}/32"]
    case("[FIXED/32, HOME/32] is NOT READY", fake, 1, (REMOVE_FIX, "IP binding: other ranges", "RESULT: NOT READY"))
    fake = SampleKraken()
    fake.answers[CHECK_FULL]["allowedCidrBlocks"] = [f"{FIXED_IP}/32", "::/0"]
    case("[FIXED/32, ::/0] is NOT READY", fake, 1, (REMOVE_FIX, "IP restriction: OFF in effect", "RESULT: NOT READY"))
    fake = SampleKraken()
    fake.answers[CHECK_FULL]["allowedCidrBlocks"] = []
    fake.answers[CHECK_FULL]["allowedCidrBlock"] = f"{FIXED_IP}/32"
    case("an empty IP list is NOT READY even with the legacy field", fake, 1, ("RESULT: NOT READY",),
         ("IP binding: exact",))
    fake = SampleKraken()
    fake.answers["/api/v3/pnlpreferences"]["preferences"] = [{"symbol": "PF_XBTUSD", "pnlCurrency": "BTC"}]
    case("a PnL currency other than USD is a note, still READY", fake, 0, (PNL_NOTE, "RESULT: READY."), ("PROBLEM",))
    fake = SampleKraken()
    fake.answers[CHECK_FULL]["permissions"] = {"general": "NO_ACCESS", "transfer": "FULL_ACCESS"}
    fake.answers[CHECK_FULL]["allowedCidrBlocks"] = []
    fake.answers[ACCOUNTS_PATH]["accounts"]["flex"]["currencies"]["XBT"] = {
        "quantity": 0.001, "value": 82.0, "collateral": 80.0, "available": 0.001}
    case("wrong permissions, no IP binding and BTC collateral give NOT READY", fake, 1,
         ("RESULT: NOT READY. Fix these 3 things", "can move money out", "IP restriction: OFF", UNBOUND_FIX,
          "holds BTC"), ("RESULT: READY",))
    case("the short signed path form is found and printed", SampleKraken(forms=("SHORT",)), 0,
         ("auth: SHORT", "signed path forms: auth SHORT; history FULL", "RESULT: READY."))
    case("the history SHORT form is found and printed", SampleKraken(history_forms=("SHORT",)), 0,
         ("history: SHORT", "signed path forms: auth FULL; history SHORT", "RESULT: READY."))
    case("every v3/check form refused with accounts 200 is the U-KR-2 line", SampleKraken(forms=()), 1,
         (U_KR_2_LINE, "auth: none", "RESULT: NOT READY (1 problem)"), ("Kraken refused the key",))
    case("a refused key stops with the fix", SampleKraken(refuse=True), 1,
         ("auth: none", "Kraken refused the key", "RESULT: NOT READY"))
    case("one nonce refusal is signed again", SampleKraken(nonce_refusals=1), 0,
         ("each went through when signed again", "RESULT: READY."))
    case("two nonce refusals: NOT READY", SampleKraken(nonce_refusals=2), 1, ("nonce", "wait a minute"))
    case("accepted from another line while bound to the fixed IP only", SampleKraken(egress=SAMPLE_HOME), 1,
         ("IP restriction is not enforced", OTHER_LINE, "line check: other IPv4"))
    case("an IPv6 line is NOT READY", SampleKraken(egress="2001:db8::7"), 1,
         (IPV6_LINE, "line check: IPv6", "RESULT: NOT READY"), ("2001:db8::7",))
    fake = SampleKraken()
    fake.unified = {"flex": True}
    case("Unified Wallet on is NOT READY", fake, 1,
         ("Unified Wallet: on (flex_futures)", UW_FIX, "RESULT: NOT READY"))
    fake = SampleKraken()
    fake.unified = {}
    case("Unified Wallet not shown keeps the confirm line, still READY", fake, 0,
         ("Unified Wallet: not shown", UW_CONFIRM, "RESULT: READY."))
    case("HTTP 403 is the network edge", SampleKraken(edge=True), 1, (EDGE_LINE, "RESULT: NOT READY"),
         ("Kraken refused the key",))

    for name, ok, text in results:
        print(f"{'PASS' if ok else 'FAIL'}  {name}")
        if not ok and text:
            print(text)
    failed = sum(1 for _, ok, _ in results if not ok)
    print(f"SELFTEST: {'PASS' if not failed else 'FAIL'} ({len(results) - failed} of {len(results)} checks passed;"
          " no network was used)")
    return 0 if not failed else 1


if __name__ == "__main__":
    sys.exit(main())
