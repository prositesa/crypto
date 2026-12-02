"""Native malformed inputs, canary rendering and no SDK private objects outside vault."""

import ast
import base64
import copy
import pickle
from pathlib import Path
from typing import TYPE_CHECKING, NamedTuple, cast

import pytest

from tests.safebox.sign import API_ID, hmac_key, request
from tests.safebox.vault.test_writer_runtime import World, world
from trader_safebox.sign import SigningRefusedError, binance, bybit, snapshot, wsauth
from trader_safebox.vault import keys as key_owner
from trader_safebox.vault.errors import KeyMismatchError
from trader_safebox.vault.keys import KeyAlgorithm, KeyManager, SigningKey

if TYPE_CHECKING:
    from trader_safebox.vault.secret import Secret

__all__ = ("world",)


def test_hmac_holder_never_renders_copies_or_pickles_material() -> None:
    key = hmac_key(b"SI4_CANARY_SYNTHETIC_DO_NOT_RENDER", phrase=b"SI4_PASS_CANARY")
    assert repr(key) == str(key) == format(key, "anything") == "***"
    for action in (copy.copy, copy.deepcopy, pickle.dumps):
        with pytest.raises(TypeError):
            action(key)
    key.close()
    with pytest.raises(KeyMismatchError, match="HMAC operation refused") as error:
        key.sign(b"public")
    assert "SI4_CANARY" not in str(error.value)
    assert error.value.__context__ is None


@pytest.mark.parametrize("field", ["kind", "weight", "headers", "body", "query", "method"])
def test_forged_native_canonical_request_is_revalidated(field: str) -> None:
    value = request()
    changes = {
        "kind": "READ",
        "weight": True,
        "headers": (("X-MBX-APIKEY", "injected"),),
        "body": bytearray(b"x"),
        "query": "bad\r\nheader",
        "method": "get",
    }
    name = "nonsecret_headers" if field == "headers" else field
    object.__setattr__(value, name, changes[field])
    with pytest.raises(SigningRefusedError):
        snapshot(value)


def test_malformed_header_shape_refuses_fixed_not_typeerror() -> None:
    value = request()
    object.__setattr__(value, "nonsecret_headers", ((1,),))
    with pytest.raises(SigningRefusedError, match="SIGNING_REFUSED"):
        snapshot(value)


def test_signed_authentication_values_are_redacted_from_rendering() -> None:
    key = hmac_key()
    result = binance.sign(request(), key, timestamp_ms=10, recv_window_ms=5000)
    assert str(result) == repr(result) == "SignedRequest(***)"
    key.close()


def test_signer_modules_have_no_private_sdk_import_return_or_network() -> None:
    root = Path(__file__).resolve().parents[3] / "src/trader_safebox/sign"
    assert root.is_dir()
    paths = tuple(root.glob("*.py"))
    assert len(paths) == 6
    for path in paths:
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom):
                assert node.module is not None
                assert not node.module.startswith(
                    ("cryptography", "trader.", "trader_domain", "socket", "http")
                )
            if isinstance(node, ast.Import):
                assert all(
                    not alias.name.startswith(("cryptography", "socket", "http"))
                    for alias in node.names
                )
            if isinstance(node, ast.Attribute):
                assert node.attr not in {
                    "private_bytes",
                    "private_numbers",
                    "connect",
                    "send",
                    "sendall",
                }


def test_native_hmac_holder_rechecks_mutated_key_id_and_secret_without_callback() -> None:
    key = hmac_key()
    key._api_key_id = "public-key\r\ninjected"
    with pytest.raises(KeyMismatchError):
        binance.sign(request(), key, timestamp_ms=10, recv_window_ms=5000)
    key.close()

    class Foreign:
        def view(self) -> None:
            pytest.fail("a forged holder must never invoke a foreign secret callback")

    other = hmac_key()
    other.close()
    other._secret = cast("Secret", Foreign())
    with pytest.raises(KeyMismatchError, match="HMAC input refused"):
        other.sign(b"message")


# Independent OpenSSL3.5.7 literals audited before use; Linux image b04f04597a1f.
# Reference SHA256 838581329319819632a0957e2656673c01162eafe55bf4b5ae684df9f3991dfa.
# These are deliberately PUBLIC test vectors, not credentials or vendor-published signatures.
# Request fields/protocol: Binance REST docs + Bybit V5 guide and official RSA WS demo.
# The native valid public API_ID replaces the guide's shorter masked API-key placeholder.
# Public RSA demo origin: binance/binance-signature-examples python/private_key.pem
# Git blob c22093af4ea9f387206714b654bc70f031a36a0f. No user/account key is read.
# Same public RFC8032 test1 bytes already pinned by vault/test_keys.py.
RFC8032_PRIVATE_DER = bytes.fromhex(
    "302e020100300506032b6570042204209d61b19deffd5a60ba844af492ec2cc44449c5697b326919703bac031cae7f60"
)
RFC8032_PUBLIC_DER = bytes.fromhex(
    "302a300506032b6570032100d75a980182b10ab7d54bfed3c964073a0ee172f3daa62325af021a68f707511a"
)

_PUBLIC_DEMO_RSA_PKCS8_B64 = (
    "MIIEvgIBADANBgkqhkiG9w0BAQEFAASCBKgwggSkAgEAAoIBAQDPrfWMr2yqxJgJcIyA5TDFpZBlB9E3RMbbEcPZ"
    "ijmPDiciZjuRiD1Q6oQzi1MFGTZ523HwSXe9XG3RNQaLCjxi+VkLsvCoxzgurkWXoQr0VHJyEDxnyRaCzTyvvHQg"
    "t0LKCWfqalYNz0uedoxnYnde3DH/tFFXX0/rTkJyK6LpOyKOAqE0G7OhuQWkLvlUO8mqwtGNqdrtOgzvkTN5rhb5"
    "VeWB4JGWDcAYFb9CQI9wD7/JJU1XQGIOJEY3L/PjGLcjDEiROt57/RS3i6OVTiAgDcgA405tNLgS326hfbEchI5t"
    "KeOxqrFYVfvOK8+4o+rrUBnMhrBg0tJv1feQKeAnAgMBAAECggEAUdB8PZIWQyfzpTRbhaPElPhmbAaqWxWTKVZU"
    "S2zyw/KVZC3WJb0AOtJIhm3KpOWL2nGi70BiFY1GDfbPvxKnO25zr/IscLEa5vjsnZFp2VszQtA2m8RSQ/FKiQi6"
    "zvCjNSiDcYu2nvYdGi4lnczirdIdOFj2+m6n81D/SC78nNhjP/JLbSPFw+XOfVqOVelXHw7XGtMH9dgFjWDdB317"
    "HcJjZyPDahpQQ7s6PcecDwuvQucs+Hi4sAWiHOiwKusx3sT/NL5Og/jAvC5aMy1QswWFnPr90T3qFE4MN1GZszzX"
    "DmDkWaGaRwuwdpi/ocIZF3R9XX3m+WOVdEZRfzzcEQKBgQDt11achN666/j1kgQMxPdzo06eUUZb/JUtEXz8hU+A"
    "zRsN/eso/47pjaPq7nrXFYE4aEx7Je2I9S52Y+b/SLrctuza25VOxvqIpDynlvM/Iatg9WuTEIuOk7gkBFanDNjD"
    "jZDKFuDYSEfN+sX+UakFT7cm+xu12PWR8HlZmFZL5QKBgQDfiRrC8zADSIE74uFBJ5K88t6cwrktqdPH9QT69j+V"
    "pRXssyUoCfR4/zchKbEyTwSASvL1saJR14Opmvn6Le+0DKq+EV7Z1UM6svVIzd9pWWMhRh9G83CC5Krx9Ie+34QH"
    "NRxBf+rya5if/aBCDtBFedRGbR6Le8MByvrpT5hzGwKBgQCU2+QPjnHA2BQ3zq3OODEQJTP9jqzUwd+0F2/8tIsv"
    "+C9osHXQcTLHJqljTuN/XqxD27OSmAh1Yc80tg5L1P9vSOYxjKGEbrE7eF+mHKod5zrWMoSjxQUztWzYzgZWA4pf"
    "ymjGs08Czypx1vS42e9JrbzaHuwXArWgI7wvwVKxqQKBgQCSByIZav7Zljr+oUdf5fdBQjPVGowYXZJBVTpMrCN7"
    "od4BxEIotuAjTy53lqHwaJhbKxsvED0m0/BqExjsq6ek6oV8JyLckSobJZ+BUSR60O8mZIW4Nv4wNCvMZl9rfN7m"
    "SnbL/0G/3jRViD1yCfVa/ayD2XMT0eThvfVOBzZjMwKBgB5jasP9TcDAyaEKta+g6glTM0MKUWfhZzYRbvDXdnat"
    "jjMEdixWm9aXwc0Nw+aN0KkdLBwvnDiVMtX+Xl2nBU2Gxxe3H8qrvkoi8zmzh3VWpqzfB+L3sXAq+6VNNYLEFLBR"
    "6D2u4DD86FvY+DsUmiJlY6JEKpSxvkrS04XrbvHk"
)
_PUBLIC_DEMO_RSA_SPKI_B64 = (
    "MIIBIjANBgkqhkiG9w0BAQEFAAOCAQ8AMIIBCgKCAQEAz631jK9sqsSYCXCMgOUwxaWQZQfRN0TG2xHD2Yo5"
    "jw4nImY7kYg9UOqEM4tTBRk2edtx8El3vVxt0TUGiwo8YvlZC7LwqMc4Lq5Fl6EK9FRychA8Z8kWgs08r7x0"
    "ILdCygln6mpWDc9LnnaMZ2J3Xtwx/7RRV19P605Cciui6TsijgKhNBuzobkFpC75VDvJqsLRjana7ToM75Ez"
    "ea4W+VXlgeCRlg3AGBW/QkCPcA+/ySVNV0BiDiRGNy/z4xi3IwxIkTree/0Ut4ujlU4gIA3IAONObTS4Et9u"
    "oX2xHISObSnjsaqxWFX7zivPuKPq61AZzIawYNLSb9X3kCngJwIDAQAB"
)


class _DocPreimageVector(NamedTuple):
    name: str
    algorithm: KeyAlgorithm
    label: str
    method: str
    path: str
    query: str
    body: bytes
    timestamp_ms: int
    payload: bytes
    expected_b64: str
    expected_url: str


_DOC_PREIMAGE_VECTORS = (
    _DocPreimageVector(
        "binance-ed25519-rest",
        KeyAlgorithm.ED25519,
        "binance",
        "POST",
        "/api/v3/order",
        "",
        b"symbol=BTCUSDT&side=SELL&type=LIMIT&timeInForce=GTC&quantity=1&price=0.2",
        1668481559918,
        b"symbol=BTCUSDT&side=SELL&type=LIMIT&timeInForce=GTC&quantity=1&price=0.2&recvWindow=5000&timestamp=1668481559918",
        (
            "Wd1VX/ay3t5LQRzApGl5vzqb1ZyG5GU5Eic/z0PwZ66FOQJUgDxWP+pfZx+ZTINzih8peZz2GYuhISXQU/BJ"
            "CQ=="
        ),
        (
            "Wd1VX%2Fay3t5LQRzApGl5vzqb1ZyG5GU5Eic%2Fz0PwZ66FOQJUgDxWP%2BpfZx%2BZTINzih8peZz2GYuh"
            "ISXQU%2FBJCQ%3D%3D"
        ),
    ),
    _DocPreimageVector(
        "binance-rsa2048-rest",
        KeyAlgorithm.RSA_2048,
        "binance",
        "POST",
        "/api/v3/order",
        "",
        b"symbol=BTCUSDT&side=SELL&type=LIMIT&timeInForce=GTC&quantity=1&price=0.2",
        1668481559918,
        b"symbol=BTCUSDT&side=SELL&type=LIMIT&timeInForce=GTC&quantity=1&price=0.2&recvWindow=5000&timestamp=1668481559918",
        (
            "ut0YMSxZwCQvyUcZ1c44gOC96i0ZGdPztpmkoBuw9xFHmgt3eo4bHsrlubXq4BSB/l2HwDj62V9WzPb9qR98"
            "deiJn3yesCJnJMAz8VzfExykN1weCZLUxyF0NKF/xd7upp0667XBYWnG2oJNr76u4MyQTCv9/gZopfVTpwZr"
            "8wwFsOlfDK8kYTEU7cb0PeFrf6zw2WCUdKyx+QLSdPr1bwvod/G/rsnpjDPtK4Cp+flxZk6liTw33IazAhSz"
            "L0f+D9PV7p1A/sNR2FXOovY8ULMREGwpfNT2tz0j0HTjeoI3vddhbav73Dgi9S9D67AUmASSGrum6A1GdvMX"
            "WNQqUg=="
        ),
        (
            "ut0YMSxZwCQvyUcZ1c44gOC96i0ZGdPztpmkoBuw9xFHmgt3eo4bHsrlubXq4BSB%2Fl2HwDj62V9WzPb9qR"
            "98deiJn3yesCJnJMAz8VzfExykN1weCZLUxyF0NKF%2Fxd7upp0667XBYWnG2oJNr76u4MyQTCv9%2FgZopf"
            "VTpwZr8wwFsOlfDK8kYTEU7cb0PeFrf6zw2WCUdKyx%2BQLSdPr1bwvod%2FG%2FrsnpjDPtK4Cp%2BflxZk"
            "6liTw33IazAhSzL0f%2BD9PV7p1A%2FsNR2FXOovY8ULMREGwpfNT2tz0j0HTjeoI3vddhbav73Dgi9S9D67"
            "AUmASSGrum6A1GdvMXWNQqUg%3D%3D"
        ),
    ),
    _DocPreimageVector(
        "bybit-rsa-get",
        KeyAlgorithm.RSA_2048,
        "bybit",
        "GET",
        "/v5/order/realtime",
        "category=option&symbol=BTC-29JUL22-25000-C",
        b"",
        1658384314791,
        b"1658384314791Ab1Ab1Ab1Ab1Ab1Ab1Ab1Ab1Ab1Ab1Ab1Ab1Ab1Ab1Ab1Ab1Ab1Ab1Ab1Ab1Ab1x5000category=option&symbol=BTC-29JUL22-25000-C",
        (
            "dk35Gu41AdYFeOnsOJ4yNie8ECmWgPnIifAr2Jik1YkzjSexIfFs9h2/zDooGYJJe7dQ/9whd2wId6YSuQm5"
            "pCCbgcMb9DUdDKbJyrgUyWw7UK22fLHWwG/kenwaEHqYxjZ1sNtK7zwQtJbaCan25orYoqgBTYXNzhtVWKD8"
            "XYrWWXM0Nc1QUeDcvdfTNUJbYxlHy21PyygEtj+y2fND2kSh1D7hIQ629ahwcgWvyf+DVoGtruI4e0AqQK50"
            "UlN9sR1R5NAf6oseHkClPFLd20IR/saqLuEVLYvFbYhl7Ls8dVy3lUK1I6Q4UQqmmy+JLrl2kWwhoyWWdG7h"
            "g0/uww=="
        ),
        (
            "dk35Gu41AdYFeOnsOJ4yNie8ECmWgPnIifAr2Jik1YkzjSexIfFs9h2%2FzDooGYJJe7dQ%2F9whd2wId6YS"
            "uQm5pCCbgcMb9DUdDKbJyrgUyWw7UK22fLHWwG%2FkenwaEHqYxjZ1sNtK7zwQtJbaCan25orYoqgBTYXNzh"
            "tVWKD8XYrWWXM0Nc1QUeDcvdfTNUJbYxlHy21PyygEtj%2By2fND2kSh1D7hIQ629ahwcgWvyf%2BDVoGtru"
            "I4e0AqQK50UlN9sR1R5NAf6oseHkClPFLd20IR%2FsaqLuEVLYvFbYhl7Ls8dVy3lUK1I6Q4UQqmmy%2BJLr"
            "l2kWwhoyWWdG7hg0%2Fuww%3D%3D"
        ),
    ),
    _DocPreimageVector(
        "bybit-rsa-post",
        KeyAlgorithm.RSA_2048,
        "bybit",
        "POST",
        "/v5/order/create",
        "",
        b'{"category": "option"}',
        1658385579423,
        (
            b"1658385579423Ab1Ab1Ab1Ab1Ab1Ab1Ab1Ab1Ab1Ab1Ab1Ab1Ab1Ab1Ab1Ab1Ab1Ab1A"
            b'b1Ab1Ab1x5000{"category": "option"}'
        ),
        (
            "g//s8Cd1rvRJU/MDOyt9IOoqOSA8AExvrLjqBGutEb16NAsTk9Lf8bWbgv4O94Dh0OR2IkJnUn0FALK2MaSc"
            "Uk4yKpejCB1UToY7TOatEZCz1x3MLNTmd+Bie4y9raXoJi8i0dNIaLfFGaC4PjWkCQwZjGfo6526QlQILdu0"
            "DN1XOpI1Qi3XVgYetfezbVMbAAliuPi4ys1wKznnf6JIKG5Uo28zxfaH2Pi9cDO9t5o5nfn4F12W7lpRyQqv"
            "qhWJGMjciE23NC+5vGl2J2LiqKvUOynCCSnDPcz1jti3JvgFD2tZ/xCstLz/mlxRo7dB3zICOdJv+sTyM2Ag"
            "CTrBqg=="
        ),
        (
            "g%2F%2Fs8Cd1rvRJU%2FMDOyt9IOoqOSA8AExvrLjqBGutEb16NAsTk9Lf8bWbgv4O94Dh0OR2IkJnUn0FAL"
            "K2MaScUk4yKpejCB1UToY7TOatEZCz1x3MLNTmd%2BBie4y9raXoJi8i0dNIaLfFGaC4PjWkCQwZjGfo6526"
            "QlQILdu0DN1XOpI1Qi3XVgYetfezbVMbAAliuPi4ys1wKznnf6JIKG5Uo28zxfaH2Pi9cDO9t5o5nfn4F12W"
            "7lpRyQqvqhWJGMjciE23NC%2B5vGl2J2LiqKvUOynCCSnDPcz1jti3JvgFD2tZ%2FxCstLz%2FmlxRo7dB3z"
            "ICOdJv%2BsTyM2AgCTrBqg%3D%3D"
        ),
    ),
    _DocPreimageVector(
        "bybit-rsa-websocket-auth",
        KeyAlgorithm.RSA_2048,
        "bybit",
        "WS",
        "",
        "",
        b"",
        1700000000123,
        b"GET/realtime1700000000123",
        (
            "ikkHjsCZ9glHptSpX+6S1XI3hLY2EjEAXtIPNVFUU4it6FZ8UcPcBfUUMu4DRqkdKLgWpGf1rffmTwJLK/eU"
            "SkV4kJR+UQlGZ6BYZ9Cn5Fw5SoEhC65wfZBs7IPaJddiGA3tX8HpzRqed/TcD7vhknLhCi6h3c5/1GotYSch"
            "FDpL0NpcsyBrs+Cfk/iI1vVbcDN30XAtnrvMr0eSL+JHClA3ouWUAxK5aAEyM/8B0jKjwyqxoc1/c5m1o3tS"
            "vA6s7dJNtuzVBWP1jYl3KcvRm/fTxw98IOrG9x3peiovazfcokMxOPxWznQa8KX9+an9VTNLHmx5+h52gN7A"
            "BhgWBA=="
        ),
        (
            "ikkHjsCZ9glHptSpX%2B6S1XI3hLY2EjEAXtIPNVFUU4it6FZ8UcPcBfUUMu4DRqkdKLgWpGf1rffmTwJLK%"
            "2FeUSkV4kJR%2BUQlGZ6BYZ9Cn5Fw5SoEhC65wfZBs7IPaJddiGA3tX8HpzRqed%2FTcD7vhknLhCi6h3c5%"
            "2F1GotYSchFDpL0NpcsyBrs%2BCfk%2FiI1vVbcDN30XAtnrvMr0eSL%2BJHClA3ouWUAxK5aAEyM%2F8B0j"
            "Kjwyqxoc1%2Fc5m1o3tSvA6s7dJNtuzVBWP1jYl3KcvRm%2FfTxw98IOrG9x3peiovazfcokMxOPxWznQa8K"
            "X9%2Ban9VTNLHmx5%2Bh52gN7ABhgWBA%3D%3D"
        ),
    ),
)


def _doc_preimage_key(
    world: World, monkeypatch: pytest.MonkeyPatch, vector: _DocPreimageVector
) -> SigningKey:
    if vector.algorithm is KeyAlgorithm.ED25519:
        private, public = RFC8032_PRIVATE_DER, RFC8032_PUBLIC_DER
    else:
        private = base64.b64decode(_PUBLIC_DEMO_RSA_PKCS8_B64, validate=True)
        public = base64.b64decode(_PUBLIC_DEMO_RSA_SPKI_B64, validate=True)
    monkeypatch.setattr(key_owner, "_new_private", lambda _: (private, public))
    manager = KeyManager(world.vault, world.clock)
    manager.generate(vector.label, vector.algorithm)
    manager.set_api_key_id(vector.label, API_ID)
    return manager.signer(vector.label)


@pytest.mark.parametrize("vector", _DOC_PREIMAGE_VECTORS, ids=lambda vector: vector.name)
def test_doc_preimage_conformance_known_answers(
    world: World, monkeypatch: pytest.MonkeyPatch, vector: _DocPreimageVector
) -> None:
    """Literal independent OpenSSL answers over DOC fields; no exchange or self oracle."""
    expected = base64.b64decode(vector.expected_b64, validate=True)
    assert len(expected) == (64 if vector.algorithm is KeyAlgorithm.ED25519 else 256)
    key = _doc_preimage_key(world, monkeypatch, vector)
    try:
        if vector.method == "WS":
            assert vector.payload == b"GET/realtime1700000000123"
            assert wsauth.bybit(key, expires_ms=vector.timestamp_ms) == (
                API_ID,
                str(vector.timestamp_ms),
                vector.expected_b64,
            )
            return
        original = request(
            method=vector.method, path=vector.path, query=vector.query, body=vector.body
        )
        signer = binance.sign if vector.label == "binance" else bybit.sign
        result = signer(original, key, timestamp_ms=vector.timestamp_ms, recv_window_ms=5000)
        assert (result.method, result.host, result.path) == (
            original.method,
            original.host,
            original.path,
        )
        if vector.label == "binance":
            assert result.query == original.query == ""
            assert result.body == vector.payload + b"&signature=" + vector.expected_url.encode(
                "ascii"
            )
            assert dict(result.headers) == {"X-MBX-APIKEY": API_ID}
        else:
            assert result.query == original.query == vector.query
            assert result.body == original.body == vector.body
            assert dict(result.headers) == {
                "X-BAPI-API-KEY": API_ID,
                "X-BAPI-TIMESTAMP": str(vector.timestamp_ms),
                "X-BAPI-RECV-WINDOW": "5000",
                "X-BAPI-SIGN": vector.expected_b64,
                "X-BAPI-SIGN-TYPE": "2",
            }
    finally:
        key.close()
