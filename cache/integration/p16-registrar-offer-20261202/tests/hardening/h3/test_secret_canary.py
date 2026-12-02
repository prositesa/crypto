"""P5 H3 secret canary: a planted exchange secret, API key and passphrase never leave their header.

Owner document: .cache/p5-design/PLAN.md H3 "The secret canary through every write and failure
path (stdout, stderr, caplog DEBUG, exception text with locals, journal rows, audit rows,
ReconReport, request_hash)" and P5 AMENDMENT 5 (only the safe box holds keys, signs and sends;
core is keyless). Written by an adversary who did not write the code under test.

The canaries are synthetic, unique strings (no real key exists anywhere in these tests):
``CANARY_SECRET`` as the HMAC secret, ``CANARY_API`` as the API key id, ``CANARY_PHRASE`` as the
OKX passphrase. Each is also looked for in hex (both cases), percent-encoded form and standard and
URL-safe base64 at all three byte alignments (the stable middle of base64(pad + canary) for 0, 1
and 2 bytes of padding), so a canary journaled inside a longer encoded blob is found too.

What is driven, vault-free:
* the four SafeBox signers through the gate's own ``sign_request`` (requests from the real
  allow-list builder): the secret never reaches the wire, the API key id and the passphrase only
  their own auth header; no repr, str, format, log line or stdout/stderr byte holds any canary;
* the signer and key-holder refusals: no canary in the exception text or chain; the secret not
  even in a traceback rendered WITH locals (the API key id and passphrase are in-box signer locals
  by design, SI4 keys.py "API id/passphrase access is only for the in-box signer/sender");
* the real gate.write (GateWrite, GateDispatcher, the SI5 journal) over the TLS loopback fake with
  canary keys, through SENT, a venue error, a guard refusal, an allow-list refusal, a READ fault and
  a CONNECT fault: the journal files, the event rows, the encoded replies, the logs and the output;
* core's keyless write path (BinanceTradeFace through a spy gate) with the canaries planted in the
  environment and echoed by the venue: the gate frames, the request hash the dispatch row
  binds (gate_request_sha256, E4) and the core results;
* core's legacy READ signer (frozen pre-E7 debt) with its product Ed25519 key type, whose private
  bytes are derived from ``CANARY_SECRET`` and are canaries too: the signed request's text forms
  and refusals;
* the Q-SI3-1/A3 interim keyed path: ctl ``exchange status`` signing its GET reads with the
  program's own vault key, through a -2015 answer that echoes the key id, a signature rejection
  and a READ transport fault (stdout, stderr, the fd-level output, caplog DEBUG). Its canaries are
  the API key id AND the signing secret itself: the Ed25519 private key ctl generated into the
  in-memory vault, read back from it as PKCS8 DER, raw 32 bytes and PEM, each in every encoded
  form;
* Recon over gate.read answers that echo the API key (the ReconPass and every row it adopts);
* emergency mode with the canaries in its environment (its JsonLog lines and every file it
  writes, the EmergencyJournal included).

Output is captured at the file-descriptor level (capfd), so a handler holding a stream opened
before the test is still seen. Core's durable audit rows hold no key input on these paths (core is
keyless apart from the A3 interim vault, which only ctl reads); the vault-backed KeyManager itself
is the SI4 suite's.

Product finding, fixed by PR119 (signing.py ``_timestamp_ms``): core's legacy RequestSigner used
to raise SigningRefusedError ``from None`` INSIDE its ``except`` block, so ``__suppress_context__``
hid the estimator's exception from the standard renderers while ``__context__`` still held it. It
now raises after leaving the ``except`` block, keeping only the exception type name; the test below
pins that nothing is chained at all (``__cause__`` and ``__context__`` both None).
"""

import asyncio
import base64
import copy
import hashlib
import json
import logging
import sys
import traceback
from collections.abc import Callable, Iterable, Iterator, Mapping
from contextlib import suppress
from pathlib import Path
from types import MappingProxyType
from typing import Final
from urllib.parse import quote

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import (
    Encoding,
    NoEncryption,
    PrivateFormat,
    load_der_private_key,
)
from pydantic import ValidationError

from tests.contract.venue.fixtures import world as fake_binance_world
from tests.hardening.h3.test_write_paths import (
    STATUS,
    CtlWorld,
    emergency_bootstrap,
    run_emergency,
)
from tests.safebox.allowlist_samples import SAMPLES
from tests.safebox.gate.fakes import (
    BOOT_A,
    Events,
    FakeClock,
    ReducingGuard,
    known_clocks,
    limit_entry,
    own_id,
    write_request,
)
from tests.safebox.gate.loopback import (
    LOOPBACK,
    Answer,
    Certs,
    HttpsFake,
    Seen,
    StaticKeys,
    json_answer,
    make_certs,
)
from tests.unit.adapters.binance.test_recon_reads import LISTING
from tests.unit.adapters.binance.test_recon_reads import sent as sent_answer
from tests.unit.adapters.binance.test_trade_face import GateData, declared, expected_order, rig
from tests.unit.ctl.support import LABEL
from tests.unit.execution.test_venue_models import order
from tests.unit.recon.test_recon_fakebinance import Belief, Corrected, ReadOnlyGate
from trader.adapters.base.sbox_client import ChannelFailureError, ChannelPhase, request_frame
from trader.adapters.base.sbox_verbs import GateReadRequest
from trader.adapters.base.transport.model import HttpRequest
from trader.adapters.base.transport.secret import Secret as CoreSecret
from trader.adapters.base.transport.signing import Ed25519SigningKey, RequestSigner
from trader.adapters.base.transport.signing import SigningRefusedError as CoreSigningRefusedError
from trader.adapters.binance.recon_reads import BinanceReconReads
from trader.admin.vault.keypairs import private_entry
from trader.recon.recon import Recon, ReconKeys
from trader_domain.contract_family import ContractVenue
from trader_domain.guard_wire import (
    GateOutcome,
    GateOutcomeKind,
    SentAnswer,
    WriteRequest,
    encode,
)
from trader_domain.risk_intent import RiskBook
from trader_domain.venue_models import VenueScope
from trader_domain.venues import VenueId
from trader_safebox import venues, wire
from trader_safebox.gate.conn import encode_reply
from trader_safebox.gate.http import Connector, rehearsal_origins
from trader_safebox.gate.journal import Journal
from trader_safebox.gate.senders import GateDispatcher, Nonces, sign_request, write_pool
from trader_safebox.gate.server import GateWrite, Guard, NoView, RiskIncreasingRefused
from trader_safebox.gate.weight import RateBook, WeightBook
from trader_safebox.sign import SignedRequest, SigningRefusedError, binance, okx
from trader_safebox.vault.errors import VaultError
from trader_safebox.vault.keys import HmacSigningKey
from trader_safebox.vault.secret import Secret
from trader_safebox.venues import CanonicalRequest, Kind
from trader_safebox.wire import Venue

CANARY_SECRET: Final = b"H3CANARYsecret-5b1f0e9d7c3a"
CANARY_API: Final = "H3CANARYapikey5b1f0e9d7c3a01"
CANARY_PHRASE: Final = "H3CANARYphrase5b1f0e9d"
_B64_GROUP: Final = 3
_B64_CHARS: Final = 4


def encoded_forms(value: bytes) -> tuple[str, ...]:
    """The value raw (when it is UTF-8 text), in hex (both cases), percent-encoded, and the stable
    middle of its standard and URL-safe base64 at each of the three alignments it can take inside
    a longer blob. A binary value (a private key) has every form but the raw one."""
    forms = {value.hex(), value.hex().upper(), quote(value, safe="")}
    with suppress(UnicodeDecodeError):
        forms.add(value.decode("utf-8"))
    for pad in range(_B64_GROUP):
        first = -(-pad // _B64_GROUP)  # the first 3-byte group made of canary bytes only
        last = (pad + len(value)) // _B64_GROUP  # one past the last such group
        for encoder in (base64.b64encode, base64.urlsafe_b64encode):
            encoded = encoder(bytes(pad) + value).decode("ascii")
            forms.add(encoded[_B64_CHARS * first : _B64_CHARS * last])
    return tuple(sorted(form for form in forms if form))


SECRET_FORMS: Final = encoded_forms(CANARY_SECRET)
ALL_CANARIES: Final = (
    *SECRET_FORMS,
    *encoded_forms(CANARY_API.encode("utf-8")),
    *encoded_forms(CANARY_PHRASE.encode("utf-8")),
)
ENVIRONMENT: Final[Mapping[str, str]] = MappingProxyType(
    {
        "BINANCE_API_KEY": CANARY_API,
        "BINANCE_API_SECRET": CANARY_SECRET.decode("utf-8"),
        "OKX_API_PASSPHRASE": CANARY_PHRASE,
        "TRADER_VAULT_KEY": CANARY_SECRET.hex(),
    }
)
AUTH_KEY_HEADER: Final = {
    Venue.BINANCE: "X-MBX-APIKEY",
    Venue.BYBIT: "X-BAPI-API-KEY",
    Venue.OKX: "OK-ACCESS-KEY",
    Venue.KRAKEN: "APIKey",
}
PHRASE_HEADER: Final = "OK-ACCESS-PASSPHRASE"
BUILT_ROWS: Final = {
    Venue.BINANCE: ("USD_M", "BN-UM-ORDER-NEW"),
    Venue.BYBIT: ("BYBIT_LINEAR", "BY-ORDER-CREATE"),
    Venue.OKX: ("OKX_SWAP", "OK-ORDER"),
}
BASIS_MS: Final = 1_798_761_600_000
FAPI: Final = "fapi.binance.com"
OKX_HOST: Final = "www.okx.com"
FORM: Final = (("Content-Type", "application/x-www-form-urlencoded"),)
VENUE_ECHO: Final = json.dumps(
    {"code": -2015, "msg": f"Invalid API-key, IP, or permissions for action: {CANARY_API}"}
)


# --- helpers -------------------------------------------------------------------------------


def _text(data: str | bytes) -> str:
    return data.decode("latin-1") if isinstance(data, bytes) else data


def _assert_absent(where: str, data: str | bytes, canaries: tuple[str, ...] = ALL_CANARIES) -> None:
    text = _text(data)
    leaked = [index for index, canary in enumerate(canaries) if canary in text]
    assert leaked == [], f"canary {leaked} in {where}"


def _assert_logs_and_output_clean(
    caplog: pytest.LogCaptureFixture,
    capfd: pytest.CaptureFixture[str],
    canaries: tuple[str, ...] = ALL_CANARIES,
) -> None:
    _assert_absent("caplog", caplog.text, canaries)
    for record in caplog.records:
        _assert_absent("log record", record.getMessage() + repr(record.args), canaries)
    out, err = capfd.readouterr()
    _assert_absent("stdout (fd 1)", out, canaries)
    _assert_absent("stderr (fd 2)", err, canaries)


def _key(*, phrase: bool) -> HmacSigningKey:
    return HmacSigningKey(
        Secret(CANARY_SECRET),
        CANARY_API,
        Secret(CANARY_PHRASE.encode("utf-8")) if phrase else None,
    )


def _canonical(venue: Venue) -> CanonicalRequest:
    """A request from the real allow-list builder; Kraken's writes stay disabled until KR15."""
    if venue is Venue.KRAKEN:
        return CanonicalRequest(
            method="POST",
            host="futures.kraken.com",
            path="/derivatives/api/v3/sendorder",
            query="",
            body=b"orderType=lmt&symbol=PF_XBTUSD&side=buy&size=0.01&limitPrice=60000",
            nonsecret_headers=FORM,
            row_id=None,
            segment="KRAKEN_PF",
            kind=Kind.WRITE,
            pool="IP",
            weight=1,
        )
    segment, row = BUILT_ROWS[venue]
    return venues.build(venue, segment, row, dict(SAMPLES[venue][row]))


def _assert_wire(
    venue: Venue,
    method: str,
    path: str,
    query: str,
    body: bytes,
    headers: Iterable[tuple[str, str]],
) -> None:
    """The secret is nowhere on the wire; the API key id and passphrase only in their header."""
    rows = list(headers)
    for part in (method, path, query, body):
        _assert_absent("wire request line or body", part)
    for name, value in rows:
        _assert_absent(f"header {name}", name)
        _assert_absent(f"header {name}", value, SECRET_FORMS)
        if value == CANARY_API:
            assert name.lower() == AUTH_KEY_HEADER[venue].lower()
        elif value == CANARY_PHRASE:
            assert name.lower() == PHRASE_HEADER.lower()
        else:
            _assert_absent(f"header {name}", value)
    assert (AUTH_KEY_HEADER[venue].lower(), CANARY_API) in {
        (name.lower(), value) for name, value in rows
    }
    if venue is Venue.OKX:
        assert (PHRASE_HEADER.lower(), CANARY_PHRASE) in {
            (name.lower(), value) for name, value in rows
        }


def _exception_texts(error: BaseException) -> list[str]:
    texts = [str(error), repr(error), *(repr(arg) for arg in error.args)]
    texts.append("".join(traceback.format_exception(error)))
    return texts


def _locals_text(error: BaseException) -> str:
    rendered = traceback.TracebackException.from_exception(error, capture_locals=True)
    return "".join(rendered.format())


# --- the SafeBox signers ---------------------------------------------------------------------


@pytest.mark.parametrize("venue", list(Venue))
def test_each_safe_box_signer_keeps_the_canary_inside_its_auth_header(
    venue: Venue, caplog: pytest.LogCaptureFixture, capfd: pytest.CaptureFixture[str]
) -> None:
    caplog.set_level(logging.DEBUG)
    key = _key(phrase=venue is Venue.OKX)
    try:
        signed = sign_request(venue, _canonical(venue), key, basis_ms=BASIS_MS, nonces=Nonces())
        assert type(signed) is SignedRequest
        _assert_wire(venue, signed.method, signed.path, signed.query, signed.body, signed.headers)
        for rendering in (repr(signed), str(signed), repr(key), str(key), format(key), f"{key!r}"):
            _assert_absent("a rendering", rendering)
        for clone in (copy.copy, copy.deepcopy):
            with pytest.raises(TypeError) as refused:
                clone(key)
            for text in _exception_texts(refused.value):
                _assert_absent("a copy refusal", text)
    finally:
        key.close()
    _assert_logs_and_output_clean(caplog, capfd)


def _preset_signature() -> object:
    request = _canonical(Venue.BINANCE)
    tampered = CanonicalRequest(
        method=request.method,
        host=request.host,
        path=request.path,
        query="signature=forged",
        body=request.body,
        nonsecret_headers=request.nonsecret_headers,
        row_id=request.row_id,
        segment=request.segment,
        kind=request.kind,
        pool=request.pool,
        weight=request.weight,
    )
    return binance.sign(tampered, _key(phrase=False), timestamp_ms=BASIS_MS, recv_window_ms=5000)


def _secret_wiped_mid_rotation() -> object:
    key = _key(phrase=True)
    key._secret.wipe()  # a rotation's safe point dropped the key while a sender was signing
    return okx.sign(_canonical(Venue.OKX), key, timestamp_ms=BASIS_MS)


def _missing_passphrase() -> object:
    return okx.sign(_canonical(Venue.OKX), _key(phrase=False), timestamp_ms=BASIS_MS)


def _header_injected_key_id() -> object:
    return HmacSigningKey(Secret(CANARY_SECRET), CANARY_API + "\r\nX-Injected: 1", None)


FAILURES: Final[Mapping[str, tuple[Callable[[], object], type[BaseException]]]] = MappingProxyType(
    {
        "binance-preset-signature": (_preset_signature, SigningRefusedError),
        "okx-secret-wiped-mid-rotation": (_secret_wiped_mid_rotation, VaultError),
        "okx-missing-passphrase": (_missing_passphrase, VaultError),
        "header-injected-key-id": (_header_injected_key_id, VaultError),
    }
)


@pytest.mark.parametrize("case", sorted(FAILURES))
def test_signer_and_key_refusals_carry_no_canary(
    case: str, caplog: pytest.LogCaptureFixture, capfd: pytest.CaptureFixture[str]
) -> None:
    caplog.set_level(logging.DEBUG)
    action, expected = FAILURES[case]
    with pytest.raises(expected) as refused:
        action()
    for text in _exception_texts(refused.value):
        _assert_absent("the exception text or chain", text)
    _assert_absent("a traceback rendered with locals", _locals_text(refused.value), SECRET_FORMS)
    _assert_logs_and_output_clean(caplog, capfd)


# --- the real gate.write over the TLS loopback fake -----------------------------------------


@pytest.fixture(scope="module")
def certs(tmp_path_factory: pytest.TempPathFactory) -> Certs:
    return make_certs(tmp_path_factory.mktemp("h3-canary-certs"))


class _Venue:
    """The fake exchange's answer, changed between the writes of one test."""

    def __init__(self) -> None:
        self.status = 200
        self.body: object = {"orderId": 1, "status": "NEW"}

    def answer(self, seen: Seen) -> Answer:
        del seen
        return json_answer(self.body, self.status)


def _connector(certs: Certs, ports: Mapping[str, int]) -> Connector:
    origins = rehearsal_origins({host: (LOOPBACK, port) for host, port in ports.items()})
    return Connector(context=certs.client(), origins=origins, clock=FakeClock())


def _binance_close(client_id: str) -> wire.WriteRequest:
    return write_request(
        "BN-UM-ORDER-NEW",
        {
            "symbol": "BTCUSDT",
            "side": "SELL",
            "type": "MARKET",
            "quantity": "0.001",
            "reduceOnly": "true",
            "newClientOrderId": client_id,
            "selfTradePreventionMode": "EXPIRE_MAKER",
        },
        client_id=client_id,
    )


def _okx_entry() -> wire.WriteRequest:
    params = dict(SAMPLES[Venue.OKX]["OK-ORDER"])
    return write_request(
        "OK-ORDER", params, client_id=params["clOrdId"], segment="OKX_SWAP", venue=Venue.OKX
    )


class _Gates:
    """Real GateWrite pipelines (each with its own SI5 journal) over one dispatcher."""

    def __init__(self, root: Path, dispatcher: GateDispatcher) -> None:
        self.root = root
        self.dispatcher = dispatcher
        self.clock = FakeClock()
        self.journals: list[Journal] = []
        self.events: list[Events] = []

    def gate(self, name: str, guard: Guard, dispatcher: GateDispatcher | None = None) -> GateWrite:
        directory = self.root / name
        directory.mkdir(parents=True)
        journal = Journal(directory, boot_id=BOOT_A, clock=self.clock)
        events = Events()
        self.journals.append(journal)
        self.events.append(events)
        return GateWrite(
            journal=journal,
            clocks=known_clocks(self.clock, offset_ms=0),
            weights=WeightBook(),
            rates=RateBook(),
            guard=guard,
            dispatcher=dispatcher or self.dispatcher,
            view=NoView(),
            events=events,
            clock=self.clock,
        )

    def close(self) -> None:
        for journal in self.journals:
            journal.close()


@pytest.fixture
def canary_keys() -> Iterator[StaticKeys]:
    keys = {Venue.BINANCE: _key(phrase=False), Venue.OKX: _key(phrase=True)}
    yield StaticKeys(keys)
    for key in keys.values():
        key.close()


@pytest.mark.skipif(sys.platform != "linux", reason="the SI5 journal is Linux only (O_NOFOLLOW)")
def test_the_gate_write_path_never_journals_logs_or_answers_a_canary(
    tmp_path: Path,
    certs: Certs,
    canary_keys: StaticKeys,
    caplog: pytest.LogCaptureFixture,
    capfd: pytest.CaptureFixture[str],
) -> None:
    caplog.set_level(logging.DEBUG)
    exchange = _Venue()
    server = HttpsFake(certs, exchange.answer)
    dead = HttpsFake(certs, exchange.answer)
    dead_port = dead.port
    dead.stop()
    pool = write_pool()
    live = GateDispatcher(
        keys=canary_keys,
        opener=_connector(certs, {FAPI: server.port, OKX_HOST: server.port}),
        spares=None,
        pool=pool,
        nonces=Nonces(),
    )
    unreachable = GateDispatcher(
        keys=canary_keys,
        opener=_connector(certs, {FAPI: dead_port}),
        spares=None,
        pool=pool,
        nonces=Nonces(),
    )
    gates = _Gates(tmp_path / "journals", live)
    outcomes: list[wire.GateOutcome] = []
    try:
        binance_gate = gates.gate("binance", RiskIncreasingRefused())
        outcomes.append(binance_gate.handle(_binance_close(own_id("cls", 1)), role="core"))
        exchange.status, exchange.body = 400, {"code": -2019, "msg": "Margin is insufficient."}
        outcomes.append(binance_gate.handle(_binance_close(own_id("cls", 2)), role="core"))
        outcomes.append(binance_gate.handle(limit_entry(own_id("ent", 3)), role="core"))
        batch = write_request(
            "BN-UM-BATCH-ORDERS", {"symbol": "BTCUSDT"}, client_id=own_id("cls", 4)
        )
        outcomes.append(binance_gate.handle(batch, role="core"))
        server.no_answer = True
        outcomes.append(binance_gate.handle(_binance_close(own_id("cls", 5)), role="core"))
        server.no_answer = False
        exchange.status, exchange.body = 200, {"code": "0", "msg": "", "data": []}
        okx_gate = gates.gate("okx", ReducingGuard())
        outcomes.append(okx_gate.handle(_okx_entry(), role="core"))
        down_gate = gates.gate("down", RiskIncreasingRefused(), unreachable)
        outcomes.append(down_gate.handle(_binance_close(own_id("cls", 6)), role="core"))
    finally:
        gates.close()
        pool.stop()
        server.stop()
    kinds = [outcome.outcome for outcome in outcomes]
    sent, refused, fault = (
        wire.GateOutcomeKind.SENT,
        wire.GateOutcomeKind.REFUSED,
        wire.GateOutcomeKind.FAULT,
    )
    assert kinds == [sent, sent, refused, refused, fault, sent, fault]
    seen = server.requests()
    assert {(row.method, row.path) for row in seen} == {
        ("POST", "/fapi/v1/order"),
        ("POST", "/api/v5/trade/order"),
    }
    for row in seen:
        venue = Venue.OKX if row.path.startswith("/api/v5/") else Venue.BINANCE
        _assert_wire(venue, row.method, row.path, row.query, row.body, row.headers)
    files = [path for path in tmp_path.rglob("*") if path.is_file()]
    assert files
    for path in files:
        _assert_absent(f"journal file {path.name}", path.read_bytes())
    for events in gates.events:
        _assert_absent("gate event rows", repr(events.rows))
    for outcome in outcomes:
        _assert_absent("the gate reply", encode_reply(outcome))
        _assert_absent("the gate outcome", repr(outcome))
    _assert_logs_and_output_clean(caplog, capfd)


# --- core: keyless, with the canary planted in its environment and echoed by the venue --------


class _EchoGate(GateData):
    """The gate answers SENT 401 whose venue text quotes the canary API key."""

    async def write(
        self, proposed: WriteRequest, *, send_by_ns: int, deadline_ns: int
    ) -> GateOutcome:
        assert 0 < send_by_ns <= deadline_ns
        self.calls.append(proposed)
        return GateOutcome(
            request_id=proposed.request_id,
            outcome=GateOutcomeKind.SENT,
            sent=SentAnswer(status=401, rate_headers={}, body=VENUE_ECHO, sign_ts=1),
            refusal=None,
            not_ready=None,
            fault_phase=None,
        )


@pytest.mark.parametrize("answer", ["refused", "venue-echo", "channel-write-failure"])
def test_core_write_path_holds_no_canary_from_its_environment_or_the_venue(
    answer: str,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    capfd: pytest.CaptureFixture[str],
) -> None:
    caplog.set_level(logging.DEBUG)
    for name, value in ENVIRONMENT.items():
        monkeypatch.setenv(name, value)
    proposed = order(envelope=declared())
    data = rig(proposed, expected_order())
    gate = _EchoGate() if answer == "venue-echo" else data.gate
    if answer == "channel-write-failure":
        gate.error = ChannelFailureError(ChannelPhase.WRITE, "IO")
    data.face._gate = gate
    result = asyncio.run(data.face.submit_order(data.token, proposed, deadline_ns=1_000_000_000))
    assert len(gate.calls) == 1
    for sent in gate.calls:
        _assert_absent("the WriteRequest to the gate", encode(sent))
        _assert_absent("the sbox.sock frame", request_frame(sent)[0])
        digest = hashlib.sha256(encode(sent)).hexdigest()
        assert data.contexts.value is not None
        assert digest == data.contexts.value.gate_request_sha256  # the dispatch row's hash
    # The dispatch row stores the digest, never the frame or a header (E4 request_hash).
    _assert_absent("the persisted dispatch context", repr(data.contexts.value))
    # The rig's registry double records what the face looked up (nothing durable holds more;
    # its rate double keeps the whole in-memory outcome by design and is not a sink).
    _assert_absent("the rig's registry lookups", repr(vars(data.registry)))
    _assert_absent("the core venue result", repr(result))
    _assert_absent("the classified outcome", repr(result.outcome))
    _assert_logs_and_output_clean(caplog, capfd)


# --- core's legacy READ signer (frozen pre-E7 debt) -------------------------------------------

# Its signing secret: Ed25519 private bytes derived from CANARY_SECRET, looked for in every form.
CORE_READ_PRIVATE: Final = hashlib.sha256(CANARY_SECRET).digest()
CORE_READ_CANARIES: Final = (*encoded_forms(CORE_READ_PRIVATE), *ALL_CANARIES)


class _ExchangeClock:
    def __init__(self, error: Exception | None = None) -> None:
        self.error = error

    def signing_timestamp_ms(self) -> int:
        if self.error is not None:
            raise self.error
        return BASIS_MS


def _core_signer(clock: _ExchangeClock) -> RequestSigner:
    key = Ed25519SigningKey.from_private_bytes(CORE_READ_PRIVATE)
    return RequestSigner(key, CoreSecret(CANARY_API), clock, 5000)


def _read() -> HttpRequest:
    return HttpRequest(
        origin="https://fapi.binance.com", path="/fapi/v3/account", query=(("symbol", "BTCUSDT"),)
    )


def _refused(action: Callable[[], object]) -> CoreSigningRefusedError:
    """Raise inside this frame, so a locals rendering shows the product frames, not the test's."""
    try:
        action()
    except CoreSigningRefusedError as error:
        return error
    pytest.fail("the core signer did not refuse")


def _clock_down() -> CoreSigningRefusedError:
    reason = RuntimeError(f"clock down {CANARY_API} {CANARY_SECRET.decode('utf-8')}")
    signer = _core_signer(_ExchangeClock(reason))
    return _refused(lambda: signer.sign(_read()))


def _preset_parameter() -> CoreSigningRefusedError:
    signer = _core_signer(_ExchangeClock())
    return _refused(lambda: signer.sign(_read().with_query((("signature", "forged"),))))


def test_core_legacy_read_signer_never_renders_the_canary(
    caplog: pytest.LogCaptureFixture, capfd: pytest.CaptureFixture[str]
) -> None:
    caplog.set_level(logging.DEBUG)
    signed = _core_signer(_ExchangeClock()).sign(_read())
    for rendering in (repr(signed), str(signed), signed.describe(), signed.target()):
        _assert_absent("a signed read rendering", rendering, CORE_READ_CANARIES)
    revealed = [
        (name, value.reveal()) for name, value in signed.headers if isinstance(value, CoreSecret)
    ]
    assert revealed == [("X-MBX-APIKEY", CANARY_API)]
    _assert_absent("the signed read headers", repr(signed.headers), CORE_READ_CANARIES)
    clock_down = _clock_down()
    assert clock_down.__cause__ is None
    # Nothing chained (module docstring, PR119): no renderer can reach the estimator's text.
    assert clock_down.__context__ is None
    for error in (clock_down, _preset_parameter()):
        for text in _exception_texts(error):
            _assert_absent("a core signer refusal", text, CORE_READ_CANARIES)
        _assert_absent(
            "a core refusal rendered with locals", _locals_text(error), CORE_READ_CANARIES
        )
    with pytest.raises(ValidationError) as injected:
        _read().with_headers((("X-MBX-APIKEY", CoreSecret(CANARY_API + "\r\nX-Injected: 1")),))
    for text in _exception_texts(injected.value):
        _assert_absent("a refused header value", text, CORE_READ_CANARIES)
    _assert_logs_and_output_clean(caplog, capfd, CORE_READ_CANARIES)


# --- the A3 interim keyed path: ctl exchange status signs GET reads with its own vault key -----


def _vault_private_key_canaries(world: CtlWorld) -> tuple[str, ...]:
    """The A3 signing secret itself: the Ed25519 private key ctl generated into the in-memory
    vault (read back from it), as its PKCS8 DER, raw 32 bytes and PEM, each in every form."""
    der = world.vault.fetch(private_entry(LABEL)).reveal()
    key = load_der_private_key(der, password=None)
    assert isinstance(key, Ed25519PrivateKey)
    pem = key.private_bytes(Encoding.PEM, PrivateFormat.PKCS8, NoEncryption())
    values = (der, key.private_bytes_raw(), pem)
    return tuple(form for value in values for form in encoded_forms(value))


@pytest.mark.parametrize("answer", ["venue-echo", "signature-rejected", "read-fault"])
def test_ctl_status_keyed_reads_never_print_the_key_id_on_any_failure(
    answer: str,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    capfd: pytest.CaptureFixture[str],
) -> None:
    caplog.set_level(logging.DEBUG)
    world = CtlWorld(monkeypatch, fault_signed=answer == "read-fault")
    key_id = world.api_key_id
    if answer == "venue-echo":
        message = f"Invalid API-key, IP, or permissions for action: {key_id}"
        world.exchange.refuse_signed = (401, {"code": -2015, "msg": message})
    elif answer == "signature-rejected":
        world.exchange.refuse_signed = (401, {"code": -1022, "msg": "Signature is not valid."})
    code = world.run(*STATUS)
    assert isinstance(code, int)
    assert [row for row in world.log.rows if row.signed]  # the keyed reads were attempted
    private = _vault_private_key_canaries(world)
    canaries = (*encoded_forms(key_id.encode("utf-8")), *private, *ALL_CANARIES)
    _assert_absent("ctl stdout", world.out.getvalue(), canaries)
    _assert_absent("ctl stderr", world.err.getvalue(), canaries)
    _assert_logs_and_output_clean(caplog, capfd, canaries)


# --- Recon over gate.read answers that echo the API key -------------------------------------


class _EchoReads(ReadOnlyGate):
    """gate.read answering every read 401 with a venue text quoting the canary API key."""

    async def read(self, request: GateReadRequest, *, deadline_ns: int) -> GateOutcome:
        del deadline_ns
        self.requests.append(request)
        return sent_answer(request.request_id, VENUE_ECHO, 401)


def test_recon_over_reads_echoing_the_key_holds_no_canary(
    caplog: pytest.LogCaptureFixture, capfd: pytest.CaptureFixture[str]
) -> None:
    caplog.set_level(logging.DEBUG)
    venue, clock = fake_binance_world()
    gate = _EchoReads(venue)
    local = Belief()
    recon = Recon(
        book=RiskBook.LIVE,
        venue_id=VenueId.BINANCE,
        reads={
            segment: BinanceReconReads(
                VenueScope(book=RiskBook.LIVE, venue_id=VenueId.BINANCE, segment=segment),
                reader=gate,
                clock=clock,
                listing=LISTING,
            )
            for segment in (ContractVenue.USD_M, ContractVenue.COIN_M)
        },
        clock=clock,
        corrected=Corrected(clock),
        local=local,
        keys=ReconKeys(),
        boot_id="boot-h3-canary",
    )
    result = asyncio.run(recon.full("S5_BOOT", boot=True))
    assert gate.requests  # the echoing answers were read
    _assert_absent("the ReconPass", repr(result))
    _assert_absent("the verdicts Recon adopted", repr(local.adopted))
    _assert_logs_and_output_clean(caplog, capfd)


# --- emergency mode with the canaries in its environment --------------------------------------


@pytest.mark.parametrize("command", ["STOP", "CLOSE_ALL"])
def test_emergency_mode_writes_no_canary_from_its_environment(
    command: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    capfd: pytest.CaptureFixture[str],
) -> None:
    caplog.set_level(logging.DEBUG)
    for name, value in ENVIRONMENT.items():
        monkeypatch.setenv(name, value)
    _code, lines = run_emergency(emergency_bootstrap(tmp_path), command)
    assert lines
    _assert_absent("the emergency JsonLog lines", json.dumps(lines))
    files = [path for path in tmp_path.rglob("*") if path.is_file()]
    assert files  # the configuration snapshot and the EmergencyJournal
    for path in files:
        _assert_absent(f"emergency file {path.name}", path.read_bytes())
    _assert_logs_and_output_clean(caplog, capfd)
