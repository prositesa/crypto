"""``Secret``: it never renders, never copies, compares in constant time and wipes in place."""

import copy
import io
import logging
import pickle

import pytest
from hypothesis import given
from hypothesis import strategies as st

from tests.safebox.vault.support import canary
from trader_safebox.vault.errors import EmptySecretError, SecretWipedError
from trader_safebox.vault.secret import Secret

# Long enough that "***" or any other fixed text cannot contain it by accident.
long_values = st.binary(min_size=8, max_size=256)


def test_every_text_form_is_three_asterisks() -> None:
    value = canary()
    secret = Secret.from_text(value)
    forms = [
        repr(secret),
        str(secret),
        format(secret),
        format(secret, ">40"),
        f"{secret}",
        f"{secret!r}",
        f"{secret:>10}",
        "%s" % secret,  # noqa: UP031
        "%r" % secret,  # noqa: UP031
        "{}".format(secret),  # noqa: UP032
        repr([secret]),
        repr({"key": secret}),
        str((secret,)),
    ]
    for form in forms:
        assert value not in form
    assert repr(secret) == str(secret) == format(secret) == "***"


@given(value=long_values)
def test_no_form_of_any_value_contains_the_value(value: bytes) -> None:
    secret = Secret(value)
    rendered = " ".join([repr(secret), str(secret), f"{secret}", repr([secret])])
    assert value.decode("latin-1") not in rendered
    assert value.hex() not in rendered


def test_logging_a_secret_logs_asterisks(caplog: pytest.LogCaptureFixture) -> None:
    value = canary()
    secret = Secret.from_text(value)
    with caplog.at_level(logging.DEBUG):
        logging.getLogger("test.secret").info("value=%s repr=%r", secret, secret)
        logging.getLogger("test.secret").info("value %s", secret, extra={"secret": secret})
    assert value not in caplog.text
    assert "***" in caplog.text


def test_a_traceback_that_mentions_a_secret_does_not_contain_it() -> None:
    value = canary()
    secret = Secret.from_text(value)

    def fail() -> None:
        raise ValueError(f"failed with {secret}")

    with pytest.raises(ValueError, match="failed with") as caught:
        fail()
    assert value not in str(caught.value)
    assert value not in repr(caught.value)


def test_pickling_and_copying_are_refused() -> None:
    secret = Secret.from_text(canary())
    for protocol in range(pickle.HIGHEST_PROTOCOL + 1):
        with pytest.raises(TypeError):
            pickle.dumps(secret, protocol=protocol)
    with pytest.raises(TypeError):
        copy.copy(secret)
    with pytest.raises(TypeError):
        copy.deepcopy(secret)
    with pytest.raises(TypeError):
        pickle.dump(secret, io.BytesIO())


def test_a_secret_is_not_hashable() -> None:
    secret = Secret.from_text(canary())
    with pytest.raises(TypeError):
        hash(secret)
    with pytest.raises(TypeError):
        _ = {secret}
    with pytest.raises(TypeError):
        _ = {secret: 1}


def test_it_cannot_be_turned_into_bytes_or_iterated_by_accident() -> None:
    secret = Secret.from_text(canary())
    with pytest.raises(TypeError):
        bytes(secret)  # type: ignore[call-overload]
    with pytest.raises(TypeError):
        iter(secret)  # type: ignore[call-overload]
    with pytest.raises(TypeError):
        len(secret)  # type: ignore[arg-type]


def test_it_has_no_instance_dictionary_that_could_be_dumped() -> None:
    secret = Secret.from_text(canary())
    assert not hasattr(secret, "__dict__")
    with pytest.raises(AttributeError):
        secret.extra = "x"  # type: ignore[attr-defined]


def test_equality_compares_values() -> None:
    value = canary()
    assert Secret.from_text(value) == Secret.from_text(value)
    assert Secret.from_text(value) != Secret.from_text(canary())
    assert Secret.from_text(value) != value
    assert Secret.from_text(value) != value.encode("utf-8")
    assert Secret(b"abcdefgh") != Secret(b"abcdefgi")
    assert Secret(b"abcdefgh") != Secret(b"abcdefgh0")


def test_equality_goes_through_the_constant_time_comparison(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[int] = []
    import hmac  # noqa: PLC0415

    real = hmac.compare_digest

    def spy(left: bytes, right: bytes) -> bool:
        calls.append(len(bytes(left)))
        return real(left, right)

    monkeypatch.setattr("trader_safebox.vault.secret.hmac.compare_digest", spy)
    assert Secret(b"abcdefgh") == Secret(b"abcdefgh")
    assert Secret(b"abcdefgh") != Secret(b"abcdefgz")
    assert calls == [8, 8]


def test_reveal_returns_the_value_and_a_copy() -> None:
    secret = Secret(b"\x00\x01binary\xff")
    assert secret.reveal() == b"\x00\x01binary\xff"
    assert secret.byte_length == 9


def test_the_constructor_copies_its_input() -> None:
    source = bytearray(b"abcdefgh")
    secret = Secret(source)
    source[:] = b"zzzzzzzz"
    assert secret.reveal() == b"abcdefgh"


def test_wipe_zeroises_the_buffer_in_place() -> None:
    secret = Secret(b"abcdefgh")
    buffer = secret._buffer
    assert bytes(buffer) == b"abcdefgh"
    secret.wipe()
    assert bytes(buffer) == b"\x00" * 8
    assert secret.is_wiped


def test_a_wiped_secret_refuses_use_and_equals_nothing() -> None:
    secret = Secret(b"abcdefgh")
    secret.wipe()
    secret.wipe()  # twice is harmless
    with pytest.raises(SecretWipedError):
        secret.reveal()
    with pytest.raises(SecretWipedError):
        _ = secret.byte_length
    with pytest.raises(SecretWipedError), secret.view():
        pass
    assert secret != Secret(b"\x00" * 8)
    assert secret != secret  # noqa: PLR0124


def test_the_with_block_wipes_on_exit_even_on_error() -> None:
    secret = Secret(b"abcdefgh")
    buffer = secret._buffer
    with pytest.raises(RuntimeError), secret:
        raise RuntimeError
    assert bytes(buffer) == b"\x00" * 8


def test_view_is_read_only_zero_copy_and_released() -> None:
    secret = Secret(b"abcdefgh")
    with secret.view() as window:
        assert window.readonly
        assert bytes(window) == b"abcdefgh"
        with pytest.raises(TypeError):
            window[0] = 0
    with pytest.raises(ValueError, match="released"):
        bytes(window)
    secret.wipe()  # a released view does not block the wipe


def test_wiping_while_a_view_is_open_still_zeroises() -> None:
    secret = Secret(b"abcdefgh")
    with secret.view() as window:
        secret.wipe()
        assert bytes(window) == b"\x00" * 8


def test_collection_wipes_the_buffer() -> None:
    secret = Secret(b"abcdefgh")
    buffer = secret._buffer
    del secret
    assert bytes(buffer) == b"\x00" * 8


def test_an_empty_value_is_refused() -> None:
    for empty in (b"", bytearray(), memoryview(b"")):
        with pytest.raises(EmptySecretError):
            Secret(empty)
    with pytest.raises(EmptySecretError):
        Secret.from_text("")


def test_text_and_numbers_are_not_accepted_as_bytes() -> None:
    with pytest.raises(TypeError):
        Secret("text")  # type: ignore[arg-type]
    # bytearray(5) would silently make five zero bytes
    with pytest.raises(TypeError):
        Secret(5)  # type: ignore[arg-type]


def test_the_error_for_bad_input_does_not_carry_the_input() -> None:
    value = canary()
    with pytest.raises(TypeError) as caught:
        Secret(value)  # type: ignore[arg-type]
    assert value not in str(caught.value)
