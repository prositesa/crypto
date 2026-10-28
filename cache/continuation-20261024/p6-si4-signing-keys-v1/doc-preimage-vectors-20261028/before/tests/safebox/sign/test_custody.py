"""Native malformed inputs, canary rendering and no SDK private objects outside vault."""

import ast
import copy
import pickle
from pathlib import Path

import pytest

from tests.safebox.sign import hmac_key, request
from trader_safebox.sign import SigningRefusedError, binance, snapshot
from trader_safebox.vault.errors import KeyMismatchError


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
    other._secret = Foreign()
    with pytest.raises(KeyMismatchError, match="HMAC input refused"):
        other.sign(b"message")
