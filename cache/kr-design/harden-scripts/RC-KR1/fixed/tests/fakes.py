"""In-memory stand-ins for kraken_key_check.py: a fake futures.kraken.com that checks every signature with its own
implementation of the DOC formula, its Cloudflare trace, a fake clock, and a base test case that drives main() with
patched hidden prompts and captured output. No network anywhere; nothing is written to disk."""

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
KEY = "TestPub/" + "Key+0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRS"  # not a real key
SECRET_RAW = hashlib.sha512(b"kraken-key-check test private key").digest()  # 64 bytes, like a Kraken private key
SECRET_B64 = base64.b64encode(SECRET_RAW).decode()
ACCOUNT_UID = "8f3c2a71-4b5d-4e6f-9a0b-1c2d3e4f5a6b"
IIBAN = "AA12 B34C D56E F78G"
T0 = 1792130400.0  # 2026-10-16 09:20 UTC

ACCOUNTS = "/derivatives/api/v3/accounts"
PNL = "/derivatives/api/v3/pnlpreferences"
LEVERAGE = "/derivatives/api/v3/leveragepreferences"
POSITIONS = "/derivatives/api/v3/openpositions"
ORDERS = "/derivatives/api/v3/openorders"
FEE_VOLUMES = "/derivatives/api/v3/feeschedules/volumes"
FEE_LIST = "/derivatives/api/v3/feeschedules"
TICKER = "/derivatives/api/v3/tickers/PF_XBTUSD"
CHECK = "/api/auth/v1/api-keys/v3/check"
MAIN_FEES = "d46c2190-81e3-4370-a333-424f24387829"
CONSUMER_FEES = "535cacd9-217d-442b-98e3-489c81019eb9"


def expected_authent(nonce: str, path: str, post_data: str = "", secret: bytes = SECRET_RAW) -> str:
    """The DOC recipe, written again here so the script's own signer is not trusted by its tests."""
    step2 = hashlib.sha256(f"{post_data}{nonce}{path}".encode("utf-8")).digest()
    return base64.b64encode(hmac.new(secret, step2, hashlib.sha512).digest()).decode("ascii")


def good_answers() -> dict:
    """A key and account that fit the bot; shapes from the saved official docs and the LIVE fixtures."""
    return {
        CHECK: {"apiKey": KEY, "accountUid": ACCOUNT_UID, "iiban": IIBAN, "createdAt": "2026-10-16T08:55:12Z",
                "permissions": {"general": "FULL_ACCESS", "transfer": "NO_ACCESS"},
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
        FEE_VOLUMES: {"result": "success", "volumesByFeeSchedule": {MAIN_FEES: 0}},
        FEE_LIST: {"result": "success", "feeSchedules": [
            {"uid": MAIN_FEES, "name": "mainfees", "tiers": [{"makerFee": 0.02, "takerFee": 0.05, "usdVolume": 0},
                                                            {"makerFee": 0.015, "takerFee": 0.04,
                                                             "usdVolume": 100000}]},
            {"uid": CONSUMER_FEES, "name": "Consumer MTF Linear Fees",
             "tiers": [{"makerFee": 0.25, "takerFee": 0.25, "usdVolume": 0.0}]}]},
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


class FakeKraken:
    """futures.kraken.com and its /cdn-cgi/trace. Signed answers only for a correct Authent over the right path."""

    def __init__(self, clock: FakeClock):
        self.clock = clock
        self.server_ahead_ms = 0
        self.forms = {"FULL"}  # signed path forms the auth service accepts for the key check
        self.key_valid = True  # False: a wrong key, or the key's IP restriction refuses this line
        self.egress = FIXED  # what the trace reports; None: the trace does not answer
        self.down = False  # True: no answer at all (network)
        self.step = 0.05  # seconds this machine's clock moves per request (0: frozen; < 0: steps back)
        self.answers = good_answers()
        self.queue: dict[str, list] = {}  # path -> [(status, body), ...] served before the normal answer
        self.calls: list[tuple[str, dict]] = []
        self.nonces: list[int] = []

    def stamp(self) -> str:
        when = dt.datetime.fromtimestamp(self.clock.t + self.server_ahead_ms / 1000, dt.UTC)
        return when.strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"

    def encode(self, body) -> bytes:
        if isinstance(body, bytes):
            return body
        if isinstance(body, dict) and "result" in body:
            body = {**body, "serverTime": self.stamp()}
        return json.dumps(body).encode()

    def send(self, url: str, headers: dict, timeout: float) -> tuple[int, bytes]:
        self.calls.append((url, dict(headers)))
        self.clock.t += self.step
        if self.down:
            return 0, b"network: [Errno -3] Temporary failure in name resolution"
        if url == TRACE:
            if self.egress is None:
                return 503, b""
            return 200, (f"fl=709f51\nh=futures.kraken.com\nip={self.egress}\nts=1792130400.1\nvisit_scheme=https\n"
                         "uag=kraken-key-check/2\ncolo=JED\nhttp=http/1.1\nloc=SA\ntls=TLSv1.3\n").encode()
        assert url.startswith(HOST + "/"), url
        path = url[len(HOST):]
        signed = "APIKey" in headers
        if signed:
            self.nonces.append(int(headers["Nonce"]))
        if self.queue.get(path):
            status, body = self.queue[path].pop(0)
            return status, self.encode(body)
        if not signed:
            if path in (TICKER, FEE_LIST):
                return 200, self.encode(self.answers[path])
            return 200, self.encode({"result": "error", "error": "authenticationError"})
        nonce, sig = headers["Nonce"], headers["Authent"]
        if path == CHECK:
            forms = {"FULL": CHECK, "SHORT": "/api-keys/v3/check"}
            ok = self.key_valid and headers["APIKey"] == KEY and any(
                sig == expected_authent(nonce, forms[f]) for f in self.forms)
            if not ok:
                return 401, b'{"error":"api_key_not_found","message":"API key not found","suberror":null}'
            return 200, self.encode(self.answers[CHECK])
        if path.startswith("/derivatives/"):
            ok = (self.key_valid and headers["APIKey"] == KEY
                  and sig == expected_authent(nonce, path.removeprefix("/derivatives")))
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
                            ("PAUSE", self.clock.pause)):
            patcher = mock.patch.object(kc, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.prompts: list[str] = []

    def run_main(self, key: str = KEY, secret: str = SECRET_B64, argv=(), getpass_fn=None) -> tuple[int, str]:
        answers = [key, secret]

        def fake_getpass(prompt="Password: ", stream=None, **_):
            self.prompts.append(prompt)
            return answers.pop(0)

        out = io.StringIO()
        with mock.patch.object(kc.getpass, "getpass", getpass_fn or fake_getpass), contextlib.redirect_stdout(out):
            code = kc.main(list(argv))
        text = out.getvalue()
        self.assert_nothing_secret(text)
        return code, text

    def assert_nothing_secret(self, text: str) -> None:
        for value in (KEY, KEY[:16], KEY[-16:], SECRET_B64, SECRET_B64[:16], SECRET_B64.rstrip("=")[-16:],
                      ACCOUNT_UID, IIBAN, HOME_IP):
            self.assertNotIn(value, text)
        self.assertNotIn("Traceback", text)

    @staticmethod
    def problems(text: str) -> list[str]:
        return [line.strip()[len("PROBLEM: "):] for line in text.splitlines() if line.strip().startswith("PROBLEM:")]

    @staticmethod
    def fixes(text: str) -> list[str]:
        tail = text.split("RESULT: NOT READY", 1)[1] if "RESULT: NOT READY" in text else ""
        return [line.strip().split(". ", 1)[1] for line in tail.splitlines()[1:] if line.strip()[:1].isdigit()]
