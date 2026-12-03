"""Portable Masker/Emitter tests; command composition remains a separate debt."""

import io

import pytest
from hypothesis import given
from hypothesis import strategies as st

from tests.safebox.vault.support import canary, leaked_fragments, renderings
from trader_safebox.vault.scrub import Emitter, EmitterOutputError, Masker
from trader_safebox.vault.secret import Secret

binary_values = st.binary(min_size=8, max_size=64)
text_values = st.text(
    alphabet=st.characters(min_codepoint=33, max_codepoint=126), min_size=8, max_size=64
)


@given(value=binary_values)
def test_every_rendering_of_a_registered_binary_value_is_masked(value: bytes) -> None:
    masker = Masker()
    masker.add(value)
    for form in renderings(value):
        masked = masker.mask(f"before {form} after")
        assert form not in masked
        assert masked.startswith("before ")
        assert masked.endswith(" after")


@given(value=text_values)
def test_every_rendering_of_a_registered_text_value_is_masked(value: str) -> None:
    masker = Masker()
    masker.add(value)
    for form in renderings(value):
        assert form not in masker.mask(f"x{form}y")


def test_a_value_is_masked_whatever_type_it_was_registered_as() -> None:
    value = canary()
    for registered in (value, value.encode(), bytearray(value.encode()), Secret.from_text(value)):
        masker = Masker()
        masker.add(registered)
        assert masker.mask(f"the value is {value}") == "the value is ***"


def test_the_escaped_repr_of_binary_bytes_is_masked_too() -> None:
    value = b"\x00\x01\x02 binary \xff\xfe"
    masker = Masker()
    masker.add(value)
    assert "binary" not in masker.mask(f"failed with {value!r}")


def test_a_fragment_of_the_masked_output_does_not_reveal_the_value() -> None:
    value = canary()
    masker = Masker()
    masker.add(value)
    text = f"a={value} b={value.encode().hex()} c={value} d"
    assert leaked_fragments(masker.mask(text), [value]) == []


def test_text_that_holds_no_registered_value_is_returned_unchanged() -> None:
    masker = Masker()
    masker.add(canary())
    assert masker.mask("Key pair created.") == "Key pair created."
    assert masker.mask("") == ""


def test_an_empty_value_is_ignored_instead_of_masking_everything() -> None:
    masker = Masker()
    masker.add("")
    masker.add(b"")
    assert masker.mask("anything at all") == "anything at all"


def test_a_pem_private_key_is_never_let_through_even_if_nobody_registered_it() -> None:
    for header in (
        "-----BEGIN PRIVATE KEY-----",
        "-----BEGIN RSA PRIVATE KEY-----",
        "-----BEGIN ENCRYPTED PRIVATE KEY-----",
        "-----BEGIN EC PRIVATE KEY-----",
        "-----BEGIN OPENSSH PRIVATE KEY-----",
    ):
        masked = Masker().mask(
            f"here you go:\n{header}\nMC4CAQAwBQYDK2VwBCIEIA==\n-----END PRIVATE KEY-----\n"
        )
        assert masked == "***"
        assert "MC4C" not in masked


def test_a_public_key_pem_is_not_touched() -> None:
    pem = (
        "-----BEGIN PUBLIC KEY-----\n"
        "MCowBQYDK2VwAyEA11qYAYKxCrfVS/7TyWQHOg7hcvPapiMlrwIaaPcHURo=\n"
        "-----END PUBLIC KEY-----\n"
    )
    assert Masker().mask(pem) == pem


def test_the_emitter_writes_only_masked_lines_and_flushes() -> None:
    class Stream(io.StringIO):
        flushed = 0

        def flush(self) -> None:
            self.flushed += 1
            super().flush()

    value = canary()
    masker = Masker()
    masker.add(value)
    stream = Stream()
    emitter = Emitter(stream, masker)
    emitter.line(f"leak {value}")
    emitter.line()
    assert stream.getvalue() == "leak ***\n\n"
    assert stream.flushed == 2


def test_two_emitters_share_one_masker_so_stdout_and_stderr_mask_alike() -> None:
    value = canary()
    masker = Masker()
    out, err = io.StringIO(), io.StringIO()
    first, second = Emitter(out, masker), Emitter(err, masker)
    masker.add(value)
    first.line(value)
    second.line(value)
    assert out.getvalue() == err.getvalue() == "***\n"


def test_the_wall_only_knows_what_it_was_told() -> None:
    """The limit, written down so nobody mistakes the masker for a general scrubber."""
    value = canary()
    masker = Masker()
    masker.add(canary())  # some other value
    assert value in masker.mask(f"unregistered {value}")
    reversed_value = value[::-1]
    masker.add(value)
    assert reversed_value in masker.mask(f"backwards {reversed_value}")


def test_emitter_text_write_preserves_consumed_count_without_adding_newlines() -> None:
    value = canary()
    masker = Masker()
    masker.add(value)
    stream = io.StringIO()
    emitter = Emitter(stream, masker)
    assert emitter.write(value + "!") == len(value) + 1
    emitter.flush()
    assert stream.getvalue() == "***!"
    assert not emitter.output_failed


@pytest.mark.parametrize("operation", ["write", "short_write", "bool_write", "flush"])
def test_emitter_output_failure_is_sanitized_and_sticky(operation: str) -> None:
    value = canary()

    class Broken(io.StringIO):
        def write(self, text: str) -> int:
            if operation == "write":
                raise OSError(value)
            if operation == "short_write":
                return len(text) - 1
            if operation == "bool_write":
                return True
            return super().write(text)

        def flush(self) -> None:
            if operation == "flush":
                raise OSError(value)
            super().flush()

    masker = Masker()
    masker.add(value)
    emitter = Emitter(Broken(), masker)
    with pytest.raises(EmitterOutputError, match=r"^SBOX_OUTPUT_FAILED$") as failure:
        emitter.line(value)
    assert failure.value.__suppress_context__
    assert value not in str(failure.value)
    assert emitter.output_failed
