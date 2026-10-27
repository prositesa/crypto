"""Portable Masker/Emitter tests; command composition remains a separate debt."""

import io

from hypothesis import given
from hypothesis import strategies as st

from tests.safebox.vault.support import canary, leaked_fragments, renderings
from trader_safebox.vault.scrub import Emitter, Masker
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
