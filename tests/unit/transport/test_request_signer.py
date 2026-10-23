"""The signing seam of every venue, ``HttpRequestSigner`` (multi-venue plan MV5).

The Binance ``RequestSigner`` must satisfy the Protocol STRUCTURALLY and unchanged: the
assignments below are checked by mypy --strict (the gate runs it over tests), and the run-time
checks compare the signatures, so a change of either side fails here. A venue signer built the way
MV9 and MV10 will build theirs (an ``HmacSha256Key`` in a ``RequestSigner``-like object) satisfies
it as well.
"""

import ast
import inspect
import typing
from pathlib import Path

import pytest

from trader.adapters.base.transport import (
    HttpRequest,
    RequestSigner,
    Secret,
    SigningRefusedError,
)
from trader.adapters.base.transport import request_signer as module
from trader.adapters.base.transport.hmac_key import HmacOutput, HmacSha256Key
from trader.adapters.base.transport.request_signer import HttpRequestSigner

ORIGIN = "https://fapi.binance.com"
API_KEY = "test-api-key-not-a-credential-0123456789abcdef"
# DOC EXAMPLE: Binance USD-M REST General Info, "SIGNED Endpoint Examples", example 1 (HMAC); the
# same published sample as tests/unit/transport/test_signing.py. Not a credential.
DOC_SECRET = "2b5eb11e18796d12d88f13dc27dbbd02c2cc51ff7059765ed9821957d82bb4d9"
DOC_TIMESTAMP = 1591702613943
DOC_SIGNATURE = "3c661234138461fcc7a7d8746c6558c9842d4e10870d2ecbedf7777cad694af9"
DOC_QUERY = (
    ("symbol", "BTCUSDT"),
    ("side", "BUY"),
    ("type", "LIMIT"),
    ("quantity", "1"),
    ("price", "9000"),
    ("timeInForce", "GTC"),
)


class FixedTime:
    def __init__(self, value: int) -> None:
        self.value = value

    def signing_timestamp_ms(self) -> int:
        return self.value


class HeaderSigner:
    """A venue-shaped signer (header key, header signature) used only to prove the Protocol."""

    def __init__(self, key: HmacSha256Key) -> None:
        self._key = key

    def sign(self, request: HttpRequest) -> HttpRequest:
        signature = self._key.sign(request.target().encode("utf-8"))
        return request.with_headers((*request.headers, ("X-Test-Sign", Secret(signature))))


def binance_signer() -> RequestSigner:
    return RequestSigner(
        HmacSha256Key(Secret(DOC_SECRET), HmacOutput.HEX),
        Secret(API_KEY),
        FixedTime(DOC_TIMESTAMP),
        5000,
    )


def sign_with(signer: HttpRequestSigner, request: HttpRequest) -> HttpRequest:
    """Uses the Protocol as a type: mypy checks every argument against it."""
    return signer.sign(request)


def test_the_binance_signer_satisfies_the_protocol_unchanged() -> None:
    signer: HttpRequestSigner = binance_signer()  # the static check (mypy --strict)
    request = HttpRequest(origin=ORIGIN, path="/fapi/v3/account", query=DOC_QUERY)
    signed = sign_with(signer, request)
    query = dict(signed.query)
    assert isinstance(query["signature"], Secret)
    assert query["signature"].reveal() == DOC_SIGNATURE  # the published example, through HMAC


def test_the_protocol_signature_is_the_binance_signer_signature() -> None:
    protocol = inspect.signature(HttpRequestSigner.sign)
    binance = inspect.signature(RequestSigner.sign)
    assert list(protocol.parameters) == list(binance.parameters) == ["self", "request"]
    hints = typing.get_type_hints(HttpRequestSigner.sign)
    assert hints == typing.get_type_hints(RequestSigner.sign)
    assert hints == {"request": HttpRequest, "return": HttpRequest}


def test_the_time_is_not_a_parameter_of_the_seam() -> None:
    """Each signer reads its own exchange clock; a caller-given time could be the local clock."""
    parameters = inspect.signature(HttpRequestSigner.sign).parameters
    assert not any("ms" in name or "time" in name for name in parameters)


def test_a_venue_shaped_signer_satisfies_the_protocol() -> None:
    signer: HttpRequestSigner = HeaderSigner(HmacSha256Key(Secret(DOC_SECRET), HmacOutput.BASE64))
    request = HttpRequest(origin="https://api.bybit.com", path="/v5/market/time")
    signed = sign_with(signer, request)
    assert [name for name, _ in signed.headers] == ["X-Test-Sign"]
    assert "X-Test-Sign" in repr(signed)
    assert DOC_SECRET not in repr(signed)


def test_the_module_holds_the_protocol_and_nothing_else() -> None:
    tree = ast.parse(Path(module.__file__).read_text(encoding="utf-8"))
    defined = [
        node.name
        for node in tree.body
        if isinstance(node, ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef)
    ]
    assert defined == ["HttpRequestSigner"]
    assert {name for name in vars(HttpRequestSigner) if not name.startswith("_")} == {"sign"}
    imported = {
        node.module
        for node in tree.body
        if isinstance(node, ast.ImportFrom) and node.module is not None
    }
    assert imported == {"typing", "trader.adapters.base.transport.model"}


def test_a_refusal_is_still_the_signing_refusal_of_the_binance_signer() -> None:
    signer: HttpRequestSigner = binance_signer()
    preset = HttpRequest(origin=ORIGIN, path="/fapi/v3/account", query=(("timestamp", "1"),))
    with pytest.raises(SigningRefusedError, match="timestamp"):
        signer.sign(preset)
