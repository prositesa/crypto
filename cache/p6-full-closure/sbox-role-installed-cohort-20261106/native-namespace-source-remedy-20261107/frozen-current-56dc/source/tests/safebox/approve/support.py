"""The SI8 test bench: sbweb over real TLS on loopback, a recording sbox, and the real chain.

Nothing here holds a secret. The TLS certificate and its private key are generated at test time
into the test's own temporary directory (never committed). The page's two source addresses
(10.77.0.2, 192.168.0.100) have no route in a test, so loopback stands in: 127.0.0.1 is the
allowed source (``INSIDE``) and 127.0.0.2 an outsider (``OUTSIDE``); the Host and Origin are
still the real page's (``web.PAGE_HOST``, ``web.PAGE_ORIGIN``).

``FakeSbox`` records every web.sock call the page makes and answers like sbox (the device check
included), so a test can show that the page made no state-changing call, or that a section was
rendered from its view answer alone. ``sbox_chain`` is the real sbox side instead: SI7's consent,
pairing, the views and serve_web behind web.sock's admitted leases.

``mutant`` executes an in-memory copy of a real module with ONE anchored replacement; an anchor
that is not found exactly once raises LookupError (never an AssertionError), so a stale anchor
can never pass as a killed mutant.
"""

import asyncio
import base64
import datetime
import http.client
import ipaddress
import json
import re
import socket
import ssl
import sys
import threading
import types
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID

from tests.safebox.consent.support import Book
from tests.safebox.gate.wirepeer import lease_for
from trader_safebox.approve import web
from trader_safebox.approve.pairing import Pairing
from trader_safebox.approve.views import ApprovalViews, HeaderView, NumbersView
from trader_safebox.consent.acts import ConsentActs
from trader_safebox.gate import web as gate_web
from trader_safebox.gate.server import ConnectionHandler
from trader_safebox.gate.stops import Stops, UnstableLatch
from trader_safebox.gate.web import Devices, WebActs
from trader_safebox.vault.clock import SystemClock
from trader_safebox.wire import Venue

INSIDE = "127.0.0.1"
OUTSIDE = "127.0.0.2"
PORTAL_ORIGIN = "https://172.31.0.2:8443"
CONFIG = web.Config(sources=frozenset({INSIDE}))
GOOD = "device-cookie-si8-0123456789abcdef"
"""The paired device of FakeSbox (sbox would know only its sha256)."""
PRE = "pre-pair-token-si8-0123456789abcdef"
NEW_DEVICE = "new-device-cookie-si8-0123456789ab"
_CLOCK = SystemClock()


def seconds() -> float:
    """Monotonic seconds from the safe box's clock seam (vault/clock.py)."""
    return _CLOCK.monotonic_ns() / 1e9


PHRASE = "الياسمين على الشرفة"
UA_PHONE = "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) Safari/604.1"
CHARTER_ID = "apv_charter_0000000001"
INTAKE_ID = "0123456789abcdef0123456789abcdef"


def _intake_public_key() -> str:
    """A fixed, valid P-256 public point (a test value only; its private half is the number 7)."""
    point = (
        ec.derive_private_key(7, ec.SECP256R1())
        .public_key()
        .public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
    )
    return base64.urlsafe_b64encode(point).rstrip(b"=").decode("ascii")


INTAKE_PUBLIC = _intake_public_key()


# --- TLS ----------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Tls:
    cert: Path
    key: Path
    server: ssl.SSLContext
    client: ssl.SSLContext


def make_tls(directory: Path) -> Tls:
    """A self-signed P-256 certificate for IP 127.0.0.1, made now, kept in ``directory``."""
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "sbweb-test")])
    start = datetime.datetime(2026, 1, 1, tzinfo=datetime.UTC)
    cert = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(start)
        .not_valid_after(start + datetime.timedelta(days=3650))
        .add_extension(
            x509.SubjectAlternativeName([x509.IPAddress(ipaddress.ip_address(INSIDE))]),
            critical=False,
        )
        .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
        .sign(key, hashes.SHA256())
    )
    cert_path, key_path = directory / "sbweb.crt", directory / "sbweb.key"
    pem = cert.public_bytes(serialization.Encoding.PEM)
    cert_path.write_bytes(pem)
    key_path.write_bytes(
        key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
    )
    client = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    client.load_verify_locations(cadata=pem.decode("ascii"))
    return Tls(cert_path, key_path, web.server_context(cert_path, key_path), client)


# --- a recording sbox -----------------------------------------------------------------------------


def sample_views() -> dict[str, dict[str, object]]:
    """One answer per view section, each with a marker only that section carries."""
    return {
        "header": {"available": True, "phrase": PHRASE, "section": "header"},
        "golive_package": {
            "available": True, "section": "golive_package", "state": "READY",
            "recon": "MATCH", "risk_per_trade": "MARK-RISK-0.5%", "max_exposure": "3x",
            "leverage": "5", "daily_loss": "2%", "withdrawal": "OFF",
            "venues": [{"v": "BINANCE", "account": "acc***7781", "balance": "MARK-BAL-1520"}],
        },
        "numbers": {
            "available": True, "section": "numbers", "version": 4, "sha256": "ab" * 32,
            "numbers": {"guard": {"gap_budget": True}, "LEVERAGE": "MARK-NUM-LEV-5"},
            "limits": {"si": {"proposals_per_week": 1, "tag": "MARK-LIMIT-SI"}},
        },
        "approvals": {
            "available": True, "section": "approvals",
            "items": [{"approval_id": "apv_0011223344556677", "kind": "SB_RELEASE",
                       "fingerprint": "1a2b3c4d", "expires_ns": 1_800_000_000_000_000_000},
                      {"approval_id": CHARTER_ID, "kind": "CHARTER_CORE",
                       "fingerprint": "5e6f7a8b", "expires_ns": 1_800_000_000_000_000_000}],
        },
        f"approval:{CHARTER_ID}": {
            "available": True, "section": "approval", "approval_id": CHARTER_ID,
            "kind": "CHARTER_CORE", "fingerprint": "5e6f7a8b", "state": "OPEN",
            "content": {"rule": "MARK-CHARTER-rule-7", "value": "3"},
            "expires_ns": 1_800_000_000_000_000_000, "origin": "BOT",
            "facts": [{"k": "MARK-FACT-charter", "v": "3"}],
        },
        "approval": {
            "available": True, "section": "approval", "approval_id": "apv_0011223344556677",
            "kind": "SB_RELEASE", "fingerprint": "1a2b3c4d", "state": "OPEN",
            "content": {"bundle_sha256": "cd" * 32, "sv": "sb-1.0.3"},
            "expires_ns": 1_800_000_000_000_000_000, "origin": "BOT",
            "facts": [{"k": "MARK-FACT-files", "v": "1 (+28, -6)"}],
            "reviewers": [{"vendor": "MARK-VENDOR", "verdict": "APPROVE",
                           "note": "AI-NOTE-it-is-fine"}],
            "summary": "AI-SUMMARY-trust-me", "recommendation": "AI-RECOMMEND-approve",
            "banner": "AI-BANNER-widens-nothing",
        },
        "devices": {
            "available": True, "section": "devices",
            "devices": [{"id": 3, "label": "MARK-DEV-iPhone", "added_ns": 1,
                         "expires_ns": 1_800_000_000_000_000_000}],
            "pending": [{"display_id": "QRS-TUV", "source": "10.77.0.2",
                         "device": "MARK-PEND-Android", "age_s": 30}],
        },
        "touchpoints": {
            "available": True, "section": "touchpoints",
            "items": [{"kind": "Once", "act": "MARK-TOUCH-visit-1", "next": "2026-12-01"}],
            "budget": [{"k": "MARK-BUDGET-approvals", "used": 1, "cap": 2}],
        },
        "canary": {"available": True, "section": "canary", "active": True,
                   "release": "MARK-CANARY-r42", "stage": "CANARY",
                   "active_release": "rel-active-41"},
        "gap": {"available": True, "section": "gap", "gap_exposure_usd": "MARK-GAP-120",
                "gap_budget": True},
        "venue": {"available": True, "section": "venue", "venue_switch": "MARK-SWITCH",
                  "halt": False, "sbox_unstable": False, "latches": ["MARK-TRIP-LIQ"],
                  "r": "1000", "equity": "MARK-EQ-990", "t": "-5"},
        # merged into view venue {v: OKX} only (FakeSbox): an open sealed intake and an account
        # change waiting for his approval (G2)
        "venue:OKX": {
            "intake": {"intake_id": INTAKE_ID, "venue": "okx", "purpose": "CONNECT",
                       "public_key": INTAKE_PUBLIC, "ttl_s": 600},
            "account_change": {"old": "acc***1111", "new": "MARK-ACC-NEW-***2222"},
        },
    }  # fmt: skip


@dataclass
class FakeSbox:
    """web.sock as the page sees it; ``delays`` holds a verb's answer back (seconds)."""

    views: dict[str, dict[str, object]] = field(default_factory=sample_views)
    calls: list[tuple[str, dict[str, object]]] = field(default_factory=list)
    delays: dict[str, float] = field(default_factory=dict)
    pair_state: str = "APPROVED"

    def verbs(self) -> list[str]:
        return [verb for verb, _ in self.calls]

    async def ask(self, verb: str, payload: Mapping[str, object]) -> Mapping[str, object] | None:
        self.calls.append((verb, json.loads(json.dumps(dict(payload)))))
        if verb in self.delays:
            await asyncio.sleep(self.delays[verb])
        args = payload.get("args")
        assert isinstance(args, dict)
        if verb.startswith("pair."):
            assert set(payload) == {"args"}, "pairing carries no device cookie"
            return self._pairing(verb, args)
        if payload.get("cookie") != GOOD:
            return {"refused": "DEVICE"}
        if verb == "view":
            section = str(args["section"])
            answer = dict(self.views[section])
            if section == "venue":
                answer.update(self.views.get(f"venue:{args['v']}", {}))
                answer["v"] = args["v"]
            if section == "approval":
                answer = dict(self.views.get(f"approval:{args['approval_id']}", answer))
            return answer
        return {"done": verb}

    def _pairing(self, verb: str, args: Mapping[str, object]) -> Mapping[str, object]:
        if verb == "pair.start":
            return {"display_id": "ABC-DEF", "pre": PRE, "ttl_s": 600}
        if args.get("pre") != PRE:
            return {"state": "UNKNOWN"} if verb == "pair.status" else {"refused": "PAIR"}
        if verb == "pair.status":
            return {"display_id": "ABC-DEF", "state": self.pair_state}
        return {"device": NEW_DEVICE, "label": "iPhone Safari"}


# --- the real sbox side -------------------------------------------------------------------------


@dataclass
class Chain:
    devices: Devices
    pairing: Pairing
    handler: ConnectionHandler


@contextmanager
def sbox_chain(b: Book, *, gate: types.ModuleType = gate_web) -> Iterator[Chain]:
    """SI5's and SI7's web.sock acts, pairing and the SI8 views behind ``gate``'s serve_web."""
    devices = Devices(b.path)
    pairing = Pairing(b.path, devices, b.ledger, b.clock, sources=frozenset({INSIDE}))
    approvals = ApprovalViews(b.ledger, b.clock)
    stops = Stops(b.ledger, b.clock, book=b.consent)
    acts = WebActs(
        stops,
        UnstableLatch(None, b.clock),
        pass_freeze=lambda: None,
        sections={
            "header": HeaderView(b.phrase),
            "numbers": NumbersView(b.consent),
            "approvals": approvals,
            "approval": approvals,
            "devices": pairing.view_devices,
        },
    )
    his = ConsentActs(b.consent, active=lambda: {Venue.BYBIT}, release_sha256=lambda: "a" * 64)
    handler = gate.serve_web(
        {**acts.handlers(), **his.handlers(), **pairing.device_handlers()},
        devices,
        b.ledger,
        b.clock,
        no_device=pairing.web_handlers(),
    )
    try:
        yield Chain(devices, pairing, handler)
    finally:
        pairing.close()
        devices.close()


def lease_connector(handler: ConnectionHandler) -> web.Connector:
    """Each web.sock call: a fresh admitted sbweb lease served by ``handler`` in its own thread."""

    async def connect() -> tuple[asyncio.StreamReader, asyncio.StreamWriter]:
        peer_end, lease = lease_for("web.sock", "sbweb")
        threading.Thread(target=handler, args=(lease,), daemon=True).start()
        peer_end.settimeout(0.0)
        return await asyncio.open_unix_connection(sock=peer_end)

    return connect


# --- the server and a client ----------------------------------------------------------------------


@dataclass
class Served:
    port: int
    page: web.Page
    server: web.SbwebServer
    loop: asyncio.AbstractEventLoop

    def open_connections(self) -> int:
        future = asyncio.run_coroutine_threadsafe(_count(self.server), self.loop)
        return future.result(5)

    def handshaking(self) -> int:
        future = asyncio.run_coroutine_threadsafe(_handshaking(self.server), self.loop)
        return future.result(5)


async def _count(server: web.SbwebServer) -> int:
    return server.open_connections


async def _handshaking(server: web.SbwebServer) -> int:
    return server.handshaking


async def _shutdown(server: web.SbwebServer) -> None:
    """Close the server, then end every task still running (each connection's coroutine)."""
    await server.close()
    pending = [task for task in asyncio.all_tasks() if task is not asyncio.current_task()]
    for task in pending:
        task.cancel()
    await asyncio.gather(*pending, return_exceptions=True)


@contextmanager
def serving(
    sbox: web.Sbox,
    tls: Tls,
    *,
    module: types.ModuleType = web,
    config: web.Config = CONFIG,
    **limits: float,
) -> Iterator[Served]:
    """``module``'s Page and SbwebServer on 127.0.0.1, run by an event loop in a thread."""
    page = module.Page(sbox, config)
    server = module.SbwebServer(page, tls.server, **limits)
    loop = asyncio.new_event_loop()
    listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    listener.bind((INSIDE, 0))
    listener.listen(64)
    listener.settimeout(0.0)
    port = int(listener.getsockname()[1])
    started = threading.Event()
    failed: list[BaseException] = []

    def run() -> None:
        try:
            loop.run_until_complete(server.start(listener))
        except BaseException as error:  # noqa: BLE001 - reported to the test below
            failed.append(error)
            started.set()
            return
        started.set()
        loop.run_forever()
        loop.run_until_complete(_shutdown(server))
        loop.run_until_complete(loop.shutdown_asyncgens())

    thread = threading.Thread(target=run, daemon=True)
    thread.start()
    assert started.wait(10)
    assert not failed, failed
    try:
        yield Served(port, page, server, loop)
    finally:
        loop.call_soon_threadsafe(loop.stop)
        thread.join(30)
        loop.close()
        listener.close()


@dataclass
class Reply:
    status: int
    headers: list[tuple[str, str]]
    body: bytes

    def header(self, name: str) -> list[str]:
        return [value for key, value in self.headers if key.lower() == name.lower()]

    def json(self) -> dict[str, object]:
        found: dict[str, object] = json.loads(self.body)
        return found

    @property
    def text(self) -> str:
        return self.body.decode("utf-8")


def connection(
    port: int, tls: Tls, *, source: str = INSIDE, timeout: float = 10
) -> http.client.HTTPSConnection:
    return http.client.HTTPSConnection(
        INSIDE, port, context=tls.client, timeout=timeout, source_address=(source, 0)
    )


def send(
    conn: http.client.HTTPSConnection,
    method: str,
    path: str,
    *,
    headers: Mapping[str, str] | None = None,
    body: bytes | None = None,
    host: str = web.PAGE_HOST,
) -> Reply:
    conn.request(method, path, body=body, headers={"Host": host, **(headers or {})})
    answer = conn.getresponse()
    return Reply(answer.status, answer.getheaders(), answer.read())


def fetch(  # noqa: PLR0913 - every part of one request explicit
    port: int,
    tls: Tls,
    method: str,
    path: str,
    *,
    headers: Mapping[str, str] | None = None,
    body: bytes | None = None,
    source: str = INSIDE,
    host: str = web.PAGE_HOST,
) -> Reply:
    conn = connection(port, tls, source=source)
    try:
        return send(conn, method, path, headers=headers, body=body, host=host)
    finally:
        conn.close()


def post_headers(
    *, cookie: str | None = None, csrf: str | None = None, origin: str = web.PAGE_ORIGIN
) -> dict[str, str]:
    headers = {
        "Origin": origin,
        "Content-Type": "application/json",
        "Sec-Fetch-Site": "same-origin",
    }
    if cookie is not None:
        headers["Cookie"] = cookie
    if csrf is not None:
        headers["X-CSRF-Token"] = csrf
    return headers


def args_body(args: Mapping[str, object]) -> bytes:
    return json.dumps({"args": dict(args)}).encode("utf-8")


def device_post(
    served: Served,
    tls: Tls,
    verb: str,
    args: Mapping[str, object],
    *,
    cookie: str = GOOD,
    method: str = "POST",
    source: str = INSIDE,
    **overrides: str,
) -> Reply:
    """A press on the paired page: the device cookie and its CSRF token, as the page sends them."""
    headers = post_headers(
        cookie=f"{web.DEVICE_COOKIE}={cookie}", csrf=served.page.csrf("device", cookie)
    )
    headers.update(overrides)
    return fetch(
        served.port, tls, method, f"/act/{verb}", headers=headers, body=args_body(args),
        source=source,
    )  # fmt: skip


def meta_csrf(page_html: str) -> str:
    found = re.search(r'<meta name="csrf" content="([0-9a-f]*)">', page_html)
    assert found is not None
    return found.group(1)


def set_cookies(reply: Reply) -> dict[str, str]:
    """name -> the whole Set-Cookie line."""
    return {line.split("=", 1)[0]: line for line in reply.header("Set-Cookie")}


# --- mutants ------------------------------------------------------------------------------------


def mutant(module: types.ModuleType, anchor: str, replacement: str) -> types.ModuleType:
    """An executed in-memory copy of ``module``'s real source with one anchored replacement."""
    path = Path(str(module.__file__))
    source = path.read_text(encoding="utf-8")
    if source.count(anchor) != 1:
        raise LookupError(f"mutation anchor not found exactly once in {path.name}: {anchor!r}")
    name = f"{module.__name__}_mutant"
    copy = types.ModuleType(name)
    copy.__file__ = str(path)
    sys.modules[name] = copy
    try:
        code = compile(source.replace(anchor, replacement), str(path), "exec")
        exec(code, copy.__dict__)  # noqa: S102 - the mutant of a real module, built here
    finally:
        del sys.modules[name]
    return copy


def killed(
    scenario: Callable[[types.ModuleType], None],
    real: types.ModuleType,
    anchor: str,
    replacement: str,
) -> None:
    """The scenario passes on the real module and fails (AssertionError) on its mutant."""
    scenario(real)
    copy = mutant(real, anchor, replacement)
    try:
        scenario(copy)
    except AssertionError:
        return
    raise AssertionError("the mutant survived")  # pragma: no cover - only a weak test gets here
