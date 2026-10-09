"""A canary key and signature must appear in no log line, exception text or repr (SECURITY.md 12).

SECURITY.md section 12, rule 6 asks for a CI canary that plants a fake secret and searches every
log, row, bundle and result. This is that canary for the transport: a signed read goes to a
loopback server through both implementations, across a success, a non-2XX answer and every fault
class, with logging switched on at DEBUG for every logger (and INFO for ``httpx2``, whose own
request line prints the full URL). The key, the signature, in raw and percent-encoded form, and
the private key must not occur in anything the process wrote or raised.
"""

import base64
import logging
import re
import traceback

import httpx2
import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, NoEncryption, PrivateFormat

from tests.contract.transport.conftest import Harness, deadlines, run, settings_for
from tests.contract.transport.fake_server import (
    Behaviour,
    closed_port,
    drop_mid_body,
    garbage,
    reset_after_read,
    respond,
    silence,
)
from tests.contract.transport.tls_material import TlsMaterial
from trader.adapters.base.transport import (
    Ed25519SigningKey,
    HttpRequest,
    HttpResponse,
    RequestSigner,
    Secret,
    TransportFault,
)
from trader.adapters.base.transport.encoding import percent_encode

API_KEY = "CANARYKEYabcdefghijklmnopqrstuvwxyz0123456789ABCDEFGHIJKLMNOPQRS"  # synthetic, 64 chars
EXCHANGE_TIME_MS = 1_700_000_000_000


class FixedTime:
    def signing_timestamp_ms(self) -> int:
        return EXCHANGE_TIME_MS


class Canary:
    """A signed request and every string that must never be seen."""

    def __init__(self, origin: str) -> None:
        private = Ed25519PrivateKey.generate()
        self.private_raw = private.private_bytes(Encoding.Raw, PrivateFormat.Raw, NoEncryption())
        signer = RequestSigner(Ed25519SigningKey(private), Secret(API_KEY), FixedTime(), 5_000)
        self.request: HttpRequest = signer.sign(
            HttpRequest(origin=origin, path="/fapi/v3/account", query=(("symbol", "BTCUSDT"),))
        )
        signature = self.request.query[-1][1]
        assert isinstance(signature, Secret)
        self.signature = signature.reveal()
        self.forbidden = [
            API_KEY,
            self.signature,
            percent_encode(self.signature),
            self.signature.rstrip("="),
            self.private_raw.hex(),
            base64.b64encode(self.private_raw).decode("ascii"),
        ]

    def leaks_in(self, text: str) -> list[str]:
        found = [item for item in self.forbidden if item in text]
        if re.search(r"signature=(?!\*\*\*)", text):
            found.append("signature=<value>")
        return found


def collect(
    harness: Harness,
    origin: str,
    caplog: pytest.LogCaptureFixture,
    *,
    trust: TlsMaterial | None = None,
) -> tuple[Canary, str]:
    """Send the canary request; return the canary and everything that could have leaked."""
    canary = Canary(origin)
    caplog.set_level(logging.DEBUG)
    logging.getLogger("httpx2").setLevel(logging.INFO)
    outputs: list[str] = []
    outcomes: list[tuple[BaseException | None, bool]] = []

    async def go() -> None:
        settings = settings_for(origin, trust_anchor_file=trust.ca_file if trust else None)
        transport = harness.transport(settings)
        try:
            response = await transport.send(
                canary.request, deadlines(connect_ms=4_000, read_ms=300)
            )
            assert isinstance(response, HttpResponse)
            outputs.extend([repr(response), str(response)])
        except TransportFault as fault:
            outputs.extend(
                [str(fault), repr(fault), repr(fault.args), *traceback.format_exception(fault)]
            )
            outcomes.append((fault.__cause__, fault.__suppress_context__))
        finally:
            await transport.aclose()

    run(go())
    # the cause is not chained: a traceback prints the cause, and a library message can hold a URL
    assert all(cause is None and suppressed for cause, suppressed in outcomes)
    outputs.extend([caplog.text, *(record.getMessage() for record in caplog.records)])
    outputs.extend([repr(canary.request), str(canary.request), canary.request.describe()])
    return canary, "\n".join(outputs)


SCENARIOS: list[tuple[str, Behaviour]] = [
    ("ok", respond(body=b'{"balance":"1.0"}')),
    (
        "http_400",
        respond(
            400, "Bad Request", b'{"code":-1022,"msg":"Signature for this request is not valid."}'
        ),
    ),
    ("silence", silence()),
    ("reset", reset_after_read()),
    ("garbage", garbage()),
    ("drop_mid_body", drop_mid_body()),
    ("too_large", respond(body=b"x" * 70_000)),
]


@pytest.mark.parametrize(("name", "behaviour"), SCENARIOS, ids=[name for name, _ in SCENARIOS])
def test_no_secret_reaches_a_log_an_exception_or_a_repr(
    harness: Harness, caplog: pytest.LogCaptureFixture, name: str, behaviour: Behaviour
) -> None:
    server = harness.server(behaviour)
    canary, everything = collect(harness, server.origin, caplog)
    assert canary.leaks_in(everything) == [], name
    assert server.requests, (
        "the request must have reached the server for the canary to mean something"
    )
    seen = server.requests[0]
    assert seen.header("x-mbx-apikey") == API_KEY
    assert f"signature={percent_encode(canary.signature)}" in seen.target
    assert seen.target.rsplit("&", 1)[-1].startswith("signature=")  # signature last on the wire


def test_a_refused_connect_leaks_nothing(
    harness: Harness, caplog: pytest.LogCaptureFixture
) -> None:
    canary, everything = collect(harness, f"http://127.0.0.1:{closed_port()}", caplog)
    assert canary.leaks_in(everything) == []


def test_a_tls_failure_leaks_nothing(
    harness: Harness, caplog: pytest.LogCaptureFixture, tls_materials: dict[str, TlsMaterial]
) -> None:
    server = harness.server(respond(), tls=tls_materials["good"])
    canary, everything = collect(harness, server.origin, caplog)  # system store: untrusted
    assert canary.leaks_in(everything) == []
    assert server.requests == []


def test_the_httpx2_request_log_line_is_scrubbed_but_would_leak_without_the_filter(
    httpx2_harness: Harness, caplog: pytest.LogCaptureFixture
) -> None:
    """Control: the library itself prints the signed URL at INFO; the filter is what stops it."""
    server = httpx2_harness.server(respond())
    bare = Canary(server.origin)
    caplog.set_level(logging.INFO, logger="httpx2")
    target = server.origin + bare.request.target()

    async def raw_request() -> None:
        async with httpx2.AsyncClient(trust_env=False) as client:
            await client.get(target)

    run(raw_request())  # no transport, so no filter: this is the leak the filter exists for
    assert bare.leaks_in(caplog.text) != []
    caplog.clear()
    canary, everything = collect(httpx2_harness, server.origin, caplog)
    assert "HTTP Request" in everything  # the library still logs the request line ...
    assert canary.leaks_in(everything) == []  # ... without the signature
