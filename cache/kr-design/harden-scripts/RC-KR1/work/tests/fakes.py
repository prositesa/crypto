"""In-memory stand-ins for kraken_key_check.py: a fake futures.kraken.com that checks every signature with its own
implementation of the DOC formula, its Cloudflare trace, the auth and history services, a fake private WebSocket
(wss://futures.kraken.com/ws/v1) that checks the signed challenge, a fake clock, and a base test case that drives
main() with patched hidden prompts and captured output (stdout and stderr). No network anywhere; nothing is written
to disk."""

import base64
import contextlib
import datetime as dt
import hashlib
import hmac
import io
import json
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import kraken_key_check as kc  # noqa: E402

HOST = "https://futures.kraken.com"
TRACE = HOST + "/cdn-cgi/trace"  # Cloudflare's trace on Kraken's own host (shape confirmed LIVE 2026-10-16)
TRACE_PATH = "/cdn-cgi/trace"
FIXED = "84.8.101.215"
HOME_IP = "198.51.100.23"  # stands for his home line; must never be printed
HOME_V6 = "2001:db8:5:7::23"  # stands for an IPv6 egress; must never be printed
KEY = "TestPub/" + "Key+0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRS"  # not a real key
SECRET_RAW = hashlib.sha512(b"kraken-key-check test private key").digest()  # 64 bytes, like a Kraken private key
SECRET_B64 = base64.b64encode(SECRET_RAW).decode()
ACCOUNT_UID = "8f3c2a71-4b5d-4e6f-9a0b-1c2d3e4f5a6b"
IIBAN = "AA12 B34C D56E F78G"
LOG_ID = 98765431  # an account-log row id: never printed
BOOKING_UID = "c0ffee00-1234-4abc-9def-00000000beef"  # never printed
T0 = 1792130400.0  # 2026-10-16 09:20 UTC

ACCOUNTS = "/derivatives/api/v3/accounts"
PNL = "/derivatives/api/v3/pnlpreferences"
LEVERAGE = "/derivatives/api/v3/leveragepreferences"
POSITIONS = "/derivatives/api/v3/openpositions"
ORDERS = "/derivatives/api/v3/openorders"
INSTRUMENTS = "/derivatives/api/v3/trading/instruments"
TICKER = "/derivatives/api/v3/tickers/PF_XBTUSD"
CHECK = "/api/auth/v1/api-keys/v3/check"
CHECK_SHORT = "/api-keys/v3/check"
HISTORY_QUERY = "sort=desc&count=25"
HISTORY_PATH = "/api/history/v3/account-log"
HISTORY = HISTORY_PATH + "?" + HISTORY_QUERY
HISTORY_SHORT = "/account-log"
FEE_PATHS = ("/derivatives/api/v3/feeschedules", "/derivatives/api/v3/feeschedules/volumes")
WS_CHALLENGE = "c100b894-1729-464d-ace1-52dbce11db42"


def expected_authent(nonce: str, path: str, post_data: str = "", secret: bytes = SECRET_RAW) -> str:
    """The DOC recipe, written again here so the script's own signer is not trusted by its tests."""
    step2 = hashlib.sha256(f"{post_data}{nonce}{path}".encode("utf-8")).digest()
    return base64.b64encode(hmac.new(secret, step2, hashlib.sha512).digest()).decode("ascii")


def expected_challenge_signature(challenge: str, secret: bytes = SECRET_RAW) -> str:
    """The DOC WebSocket challenge signature, written again here."""
    return base64.b64encode(hmac.new(secret, hashlib.sha256(challenge.encode()).digest(),
                                     hashlib.sha512).digest()).decode("ascii")


def good_answers() -> dict:
    """A key and account that fit the bot; shapes from the saved official docs and the LIVE fixtures."""
    return {
        CHECK: {"apiKey": KEY, "accountUid": ACCOUNT_UID, "iiban": IIBAN, "createdAt": "2026-10-16T08:55:12Z",
                "permissions": {"general": "READ_ONLY", "transfer": "NO_ACCESS"},
                "allowedCidrBlock": None, "allowedCidrBlocks": [f"{FIXED}/32"]},
        ACCOUNTS: {"result": "success", "accounts": {
            "cash": {"type": "cashAccount", "balances": {"xbt": "0", "usdt": "0.00000000"}},
            "flex": {"type": "multiCollateralMarginAccount",
                     "currencies": {"USDT": {"quantity": 200.0, "value": 199.728, "collateral": 198.72936,
                                             "available": 200.0}},
                     "initialMargin": 0, "initialMarginWithOrders": 0, "maintenanceMargin": 0,
                     "balanceValue": 199.728, "portfolioValue": 199.728, "collateralValue": 198.72936, "pnl": 0,
                     "unrealizedFunding": 0, "totalUnrealized": 0, "totalUnrealizedAsMargin": 0,
                     "availableMargin": 198.72936, "marginEquity": 198.72936,
                     "portfolioMarginBreakdown": {"totalMarketRisk": 0}, "upnlInterestRate": None}}},
        PNL: {"result": "success", "accountWidePnlCurrency": "USD", "preferences": []},
        LEVERAGE: {"result": "success", "leveragePreferences": []},
        POSITIONS: {"result": "success", "openPositions": []},
        ORDERS: {"result": "success", "openOrders": []},
        HISTORY_PATH: {"accountUid": ACCOUNT_UID, "logs": [
            {"id": LOG_ID, "booking_uid": BOOKING_UID, "date": "2026-10-16T08:40:00.000Z", "asset": "usdt",
             "info": "cross-exchange transfer", "margin_account": "flex", "old_balance": 0.0,
             "new_balance": 200.0, "old_average_entry_price": None, "new_average_entry_price": None,
             "trade_price": None, "mark_price": None, "realized_pnl": None, "fee": None, "execution": None,
             "collateral": "USDT", "funding_rate": None, "realized_funding": None, "contract": None,
             "conversion_spread_percentage": None, "liquidation_fee": None}]},
        INSTRUMENTS: {"result": "success", "instruments": [
            {"symbol": "PF_XBTUSD", "type": "flexible_futures", "tradeable": True, "tickSize": 1,
             "contractSize": 1, "maxPositionSize": 1000000, "marginLevels": [{"contracts": 0,
                                                                               "initialMargin": 0.02}]},
            {"symbol": "PF_ETHUSD", "type": "flexible_futures", "tradeable": True},
            {"symbol": "PF_SOLUSD", "type": "flexible_futures", "tradeable": True}]},
        TICKER: {"result": "success", "ticker": {"symbol": "PF_XBTUSD", "pair": "XBT:USD", "markPrice": 82090.0,
                                                 "bid": 82088, "ask": 82089, "suspended": False}},
    }


class FakeClock:
    """This machine's clock. Each request moves it by FakeKraken.step; PAUSE moves it forward."""

    def __init__(self, t: float = T0):
        self.t = t
        self.slept: list[float] = []

    def wall(self) -> float:
        return self.t

    def pause(self, seconds: float) -> None:
        self.slept.append(seconds)
        self.t += seconds


class FakeWsLink:
    """One private WebSocket session. Answers the challenge request and the balances subscribe like Kraken."""

    def __init__(self, kraken: "FakeKraken"):
        self.kraken = kraken
        self.inbox = [{"event": "info", "version": 1}]
        self.closed = False

    def send_text(self, text: str) -> None:
        assert not self.closed
        self.kraken.ws_frames.append(text)
        msg = json.loads(text)
        script = self.kraken.ws_script
        if script is not None:
            self.inbox.extend(script.pop(0) if script else [])
            return
        if msg.get("event") == "challenge":
            if msg.get("api_key") != KEY or not self.kraken.key_valid:
                self.inbox.append({"event": "error", "message": "Invalid API key"})
            else:
                self.inbox.append({"event": "challenge", "message": WS_CHALLENGE})
        elif msg.get("event") == "subscribe" and msg.get("feed") == "balances":
            ok = (msg.get("api_key") == KEY and msg.get("original_challenge") == WS_CHALLENGE
                  and msg.get("signed_challenge") == expected_challenge_signature(WS_CHALLENGE))
            if not ok:
                self.inbox.append({"event": "error", "message": "Invalid challenge"})
                return
            self.inbox.append({"event": "subscribed", "feed": "balances"})
            self.inbox.append(self.kraken.balances_snapshot())
        else:
            self.inbox.append({"event": "error", "message": "unexpected frame"})

    def recv_text(self) -> str | None:
        assert not self.closed
        if not self.inbox:
            return None
        item = self.inbox.pop(0)
        return item if isinstance(item, str) else json.dumps(item)

    def close(self) -> None:
        self.closed = True
        self.kraken.ws_closed += 1


class FakeKraken:
    """futures.kraken.com and its /cdn-cgi/trace. Signed answers only for a correct Authent over the right path."""

    def __init__(self, clock: FakeClock):
        self.clock = clock
        self.server_ahead_ms = 0
        self.forms = {"FULL"}  # signed path forms the auth service accepts: FULL, SHORT, NONONCE
        self.history_forms = {"FULL"}  # signed path forms the history service accepts: FULL, SHORT
        self.key_valid = True  # False: a wrong key, or the key's IP restriction refuses this line
        self.egress = FIXED  # what the trace reports; None: the trace does not answer
        self.down = False  # True: no answer at all (network)
        self.step = 0.05  # seconds this machine's clock moves per request (0: frozen; < 0: steps back)
        self.answers = good_answers()
        self.queue: dict[str, list] = {}  # path -> [(status, body), ...] served before the normal answer
        self.calls: list[tuple[str, dict]] = []
        self.nonces: list[int] = []
        # the private WebSocket
        self.unified: dict = {"top": False}  # where unified_balances sits in the snapshot: {"top"|"flex": bool}
        self.ws_down = False
        self.ws_script: list | None = None  # a list of message lists, one per frame sent (replaces the logic)
        self.ws_frames: list[str] = []
        self.ws_sessions = 0
        self.ws_closed = 0

    def stamp(self) -> str:
        when = dt.datetime.fromtimestamp(self.clock.t + self.server_ahead_ms / 1000, dt.UTC)
        return when.strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"

    def encode(self, body) -> bytes:
        if isinstance(body, bytes):
            return body
        if isinstance(body, dict) and "result" in body:
            body = {**body, "serverTime": self.stamp()}
        return json.dumps(body).encode()

    def balances_snapshot(self) -> dict:
        snap = {"feed": "balances_snapshot", "account": ACCOUNT_UID, "holding": {"USDT": 1234.5},
                "futures": {}, "time": 1792130400000, "seq": 1,
                "flex_futures": {"currencies": {"USDT": {"quantity": 200.0, "value": 199.728,
                                                         "collateral_value": 198.72936, "available": 200.0}},
                                 "balance_value": 199.728, "portfolio_value": 199.728,
                                 "collateral_value": 198.72936, "available_margin": 198.72936}}
        if "top" in self.unified:
            snap["unified_balances"] = self.unified["top"]
        if "flex" in self.unified:
            snap["flex_futures"]["unified_balances"] = self.unified["flex"]
        return snap

    def ws_connect(self):
        self.ws_sessions += 1
        if self.ws_down or self.down:
            raise ConnectionRefusedError("[Errno 111] Connection refused")
        return FakeWsLink(self)

    def send(self, url: str, headers: dict, timeout: float) -> tuple[int, bytes]:
        self.calls.append((url, dict(headers)))
        self.clock.t += self.step
        if self.down:
            return 0, b"network: [Errno -3] Temporary failure in name resolution"
        if url == TRACE:
            if self.egress is None:
                return 503, b""
            return 200, (f"fl=709f51\nh=futures.kraken.com\nip={self.egress}\nts=1792130400.1\nvisit_scheme=https\n"
                         "uag=kraken-key-check/3\ncolo=JED\nhttp=http/1.1\nloc=SA\ntls=TLSv1.3\n").encode()
        assert url.startswith(HOST + "/"), url
        path = url[len(HOST):]
        signed = "APIKey" in headers
        if signed and "Nonce" in headers:
            self.nonces.append(int(headers["Nonce"]))
        if self.queue.get(path):
            status, body = self.queue[path].pop(0)
            return status, self.encode(body)
        if not signed:
            if path == TICKER:
                return 200, self.encode(self.answers[path])
            return 200, self.encode({"result": "error", "error": "authenticationError"})
        nonce, sig = headers.get("Nonce"), headers["Authent"]
        key_ok = self.key_valid and headers["APIKey"] == KEY
        if path == CHECK:
            ok = key_ok and (
                (nonce is not None and "FULL" in self.forms and sig == expected_authent(nonce, CHECK))
                or (nonce is not None and "SHORT" in self.forms and sig == expected_authent(nonce, CHECK_SHORT))
                or (nonce is None and "NONONCE" in self.forms and sig == expected_authent("", CHECK)))
            if not ok:
                return 401, b'{"error":"api_key_not_found","message":"API key not found","suberror":null}'
            return 200, self.encode(self.answers[CHECK])
        if path.startswith(HISTORY_PATH):
            forms = {"FULL": HISTORY_PATH, "SHORT": HISTORY_SHORT}
            query = path.partition("?")[2]
            ok = key_ok and nonce is not None and any(
                sig == expected_authent(nonce, forms[f], post_data=query) for f in self.history_forms)
            if not ok:
                return 401, b'{"result":"error","error":"authenticationError"}'
            return 200, self.encode(self.answers[HISTORY_PATH])
        if path.startswith("/derivatives/"):
            ok = key_ok and nonce is not None and sig == expected_authent(nonce, path.removeprefix("/derivatives"))
            if not ok:
                return 200, self.encode({"result": "error", "error": "authenticationError"})
            if path not in self.answers:
                return 404, self.encode({"status": "NOT_FOUND", "result": "error",
                                         "errors": [{"code": 0, "message": "404 NOT_FOUND"}]})
            return 200, self.encode(self.answers[path])
        return 404, b"Not Found"

    def signed_calls(self) -> list[tuple[str, dict]]:
        return [(url, h) for url, h in self.calls if "APIKey" in h]

    def paths_called(self) -> list[str]:
        return [url[len(HOST):] if url.startswith(HOST) else url for url, _ in self.calls]


class CheckCase(unittest.TestCase):
    """kraken_key_check with the fake Kraken, the fake clock and patched hidden prompts."""

    def setUp(self):
        self.clock = FakeClock()
        self.kraken = FakeKraken(self.clock)
        for name, value in (("transport", self.kraken.send), ("WALL", self.clock.wall),
                            ("PAUSE", self.clock.pause), ("ws_connect", self.kraken.ws_connect),
                            ("interactive", lambda: True)):
            patcher = mock.patch.object(kc, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.prompts: list[str] = []
        self.stderr = ""

    def run_main(self, key: str = KEY, secret: str = SECRET_B64, argv=(), getpass_fn=None) -> tuple[int, str]:
        answers = [key, secret]

        def fake_getpass(prompt="Password: ", stream=None, **_):
            self.prompts.append(prompt)
            return answers.pop(0)

        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(kc.getpass, "getpass", getpass_fn or fake_getpass), contextlib.redirect_stdout(out), \
                contextlib.redirect_stderr(err):
            code = kc.main(list(argv))
        text = out.getvalue()
        self.stderr = err.getvalue()
        self.assert_nothing_secret(text + self.stderr)
        return code, text

    def assert_nothing_secret(self, text: str) -> None:
        for value in (KEY, KEY[:16], KEY[-16:], SECRET_B64, SECRET_B64[:16], SECRET_B64.rstrip("=")[-16:],
                      ACCOUNT_UID, IIBAN, HOME_IP, HOME_V6, str(LOG_ID), BOOKING_UID, WS_CHALLENGE,
                      expected_challenge_signature(WS_CHALLENGE)[:16]):
            self.assertNotIn(value, text)
        self.assertNotIn("Traceback", text)

    @staticmethod
    def problems(text: str) -> list[str]:
        return [line.strip()[len("PROBLEM: "):] for line in text.splitlines() if line.strip().startswith("PROBLEM:")]

    @staticmethod
    def fixes(text: str) -> list[str]:
        tail = text.split("RESULT: NOT READY", 1)[1] if "RESULT: NOT READY" in text else ""
        tail = tail.split(kc.PASTE_HEAD, 1)[0]
        return [line.strip().split(". ", 1)[1] for line in tail.splitlines()[1:] if line.strip()[:1].isdigit()]

    @staticmethod
    def paste_back(text: str) -> list[str]:
        """The lines of the PASTE-BACK block (without its head and end lines); [] when there is none."""
        if kc.PASTE_HEAD not in text:
            return []
        block = text.split(kc.PASTE_HEAD, 1)[1].split(kc.PASTE_END, 1)[0]
        return [line for line in block.splitlines() if line.strip()]

    def paste_value(self, text: str, label: str) -> str:
        for line in self.paste_back(text):
            if line.startswith(label + ": "):
                return line[len(label) + 2:]
        self.fail(f"no PASTE-BACK line {label!r} in {self.paste_back(text)}")
