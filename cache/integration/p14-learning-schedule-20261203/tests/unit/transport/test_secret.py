"""Secret: three asterisks everywhere (SECURITY.md section 12, rule 1)."""

import copy
import json
import pickle

import pytest
from hypothesis import given
from hypothesis import strategies as st

from trader.adapters.base.transport import HttpRequest, Secret

CANARY = "CANARY-secret-value-0123456789"


def test_every_rendering_of_a_secret_is_three_asterisks() -> None:
    secret = Secret(CANARY)
    renderings = [
        str(secret),
        repr(secret),
        f"{secret}",
        f"{secret!r}",
        f"{secret:>40}",
        "%s" % secret,  # noqa: UP031 - the percent operator is one of the renderings under test
        "{}".format(secret),  # noqa: UP032 - likewise
        repr([secret]),
        repr({"k": secret}),
        repr((secret,)),
    ]
    for text in renderings:
        assert CANARY not in text
    assert str(secret) == "***"
    assert repr(secret) == "Secret(***)"


def test_reveal_is_the_only_way_to_the_value() -> None:
    assert Secret(CANARY).reveal() == CANARY


def test_a_secret_can_be_built_from_the_bytes_a_vault_secret_reveals() -> None:
    secret = Secret.from_bytes(CANARY.encode("utf-8"))
    assert secret.reveal() == CANARY
    assert repr(secret) == "Secret(***)"
    with pytest.raises(ValueError, match="empty"):
        Secret.from_bytes(b"")
    with pytest.raises(UnicodeDecodeError):
        Secret.from_bytes(bytes([0xFF, 0xFE]))


def test_an_empty_secret_is_refused() -> None:
    with pytest.raises(ValueError, match="empty"):
        Secret("")


def test_a_secret_is_immutable() -> None:
    secret = Secret(CANARY)
    with pytest.raises(AttributeError):
        secret._value = "other"
    with pytest.raises(AttributeError):
        del secret._value  # type: ignore[attr-defined]
    with pytest.raises(AttributeError):
        secret.extra = 1


def test_a_secret_cannot_be_pickled_or_serialised() -> None:
    secret = Secret(CANARY)
    with pytest.raises(TypeError, match="pickled"):
        pickle.dumps(secret)
    with pytest.raises(TypeError):
        json.dumps({"k": secret})


def test_copies_are_the_same_object() -> None:
    secret = Secret(CANARY)
    assert copy.copy(secret) is secret
    assert copy.deepcopy(secret) is secret


def test_equality_and_hash_follow_the_value() -> None:
    assert Secret("aaaaaaaa") == Secret("aaaaaaaa")
    assert Secret("aaaaaaaa") != Secret("aaaaaaab")
    assert Secret("aaaaaaaa") != "aaaaaaaa"
    assert hash(Secret("aaaaaaaa")) == hash(Secret("aaaaaaaa"))


def test_a_request_holding_secrets_never_prints_them() -> None:
    request = HttpRequest(
        origin="https://fapi.binance.com",
        path="/fapi/v1/time",
        query=(("signature", Secret(CANARY)), ("symbol", "BTCUSDT")),
        headers=(("X-MBX-APIKEY", Secret(CANARY)),),
    )
    for text in (str(request), repr(request), request.describe(), str(request.model_dump())):
        assert CANARY not in text
    assert "BTCUSDT" not in request.describe()  # only parameter names are described
    assert "signature" in request.describe()


@given(st.text(min_size=1))
def test_no_text_leaks_through_any_rendering(text: str) -> None:
    secret = Secret(text)
    for rendering in (str(secret), repr(secret), f"{secret}", f"{secret!r}"):
        assert rendering in {"***", "Secret(***)"}
