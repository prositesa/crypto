"""Proposed additive tests (reviewer, SB-SI3-CONS test strength). Each one targets a mutant that
survived the union suite; prove_additions.py shows each passes on the candidate and fails on
its mutant. Portable (no Linux-only syscalls)."""

from typing import Any

import pytest

from trader_safebox.vault import composition, entry_payload
from trader_safebox.vault import envelope as m
from trader_safebox.vault.errors import InvalidNameError, VaultUnavailableError
from trader_safebox.vault.scrub import Masker
from trader_safebox.vault.secret import Secret
from trader_safebox.vault.secret_scan import looks_like_secret
from trader_safebox.vault.subkeys import derive
from trader_safebox.vault.vault import validate_prefix
from trader_safebox.vault.vaultkey import VaultKey

PUBLIC_MASTER = bytes(range(32))


class Spy:
    def __init__(self) -> None:
        self.calls: list[int] = []

    def __call__(self, size: int) -> bytes:
        self.calls.append(size)
        return bytes(size)


# --- secret_scan: LONG_TOKEN_MIN_CHARS (EB-11) boundary -------------------------------------
def test_long_token_boundary_is_exactly_forty_characters() -> None:
    assert looks_like_secret("A" * 40) is True
    assert looks_like_secret("A" * 39) is False


# --- scrub: MIN_MASKED_BYTES lower boundary ----------------------------------------------------
def test_seven_bytes_are_ignored_and_eight_are_masked() -> None:
    masker = Masker()
    masker.add(b"abcdefg")
    assert masker.mask("x abcdefg y") == "x abcdefg y"
    masker.add(b"abcdefgh")
    assert masker.mask("x abcdefgh y") == "x *** y"


# --- scrub: the bytes-repr and str-repr renderings ---------------------------------------------
def test_bytes_repr_of_an_undecodable_value_is_masked() -> None:
    raw = b"\xffABCDEFGH"
    masker = Masker()
    masker.add(raw)
    assert masker.mask(f"payload={raw!r}") == "payload=b'***'"


def test_str_repr_with_a_unicode_escape_is_masked() -> None:
    value = "abcdefgh​"
    masker = Masker()
    masker.add(value)
    assert masker.mask(f"value={value!r}") == "value='***'"


# --- secret: exact comparison results and the own unhashable refusal -------------------------
def test_secret_compared_with_a_non_secret_is_exactly_false() -> None:
    secret = Secret(b"abcdefgh")
    assert (secret == b"abcdefgh") is False
    assert (secret == "abcdefgh") is False


def test_wiped_secret_equality_is_exactly_false() -> None:
    first, second = Secret(b"abcdefgh"), Secret(b"abcdefgh")
    first.wipe()
    assert (first == second) is False


def test_secret_hash_refusal_is_the_own_message() -> None:
    with pytest.raises(TypeError, match=r"^a Secret is not hashable$"):
        hash(Secret(b"abcdefgh"))


# --- vault: validate_prefix returns the prefix -------------------------------------------------
@pytest.mark.parametrize("prefix", ["", "ab_1"])
def test_validate_prefix_returns_the_prefix(prefix: str) -> None:
    assert validate_prefix(prefix) == prefix


# --- envelope: out-of-range u64 refuses before the nonce source --------------------------------
@pytest.mark.parametrize("field", ["generation", "now_ns"])
@pytest.mark.parametrize("value", [2**64, 2**65 - 1, 3**64 - 1])
def test_out_of_range_u64_refuses_before_the_nonce_source(field: str, value: int) -> None:
    spy = Spy()
    args: dict[str, Any] = {"subkeys": derive(VaultKey(PUBLIC_MASTER)), "payload": b"",
                            "generation": 7, "now_ns": 9, "nonce_source": spy}
    args[field] = value
    with pytest.raises(VaultUnavailableError, match="vault payload seal refused"):
        m.seal_payload(**args)
    assert spy.calls == []


# --- refusal precedence: a shape fault wins over a name fault, before any nonce ---------------
def test_seal_entry_record_shape_refusal_precedes_name_refusal() -> None:
    spy = Spy()
    with pytest.raises(VaultUnavailableError) as caught:
        composition.seal_entry_record(object(), "trader", "BAD NAME", Secret(b"abcdefgh"), spy,  # type: ignore[arg-type]
                                      created_utc_ns=0, updated_utc_ns=0)
    assert type(caught.value) is VaultUnavailableError
    assert spy.calls == []


def test_seal_index_file_shape_refusal_precedes_namespace_refusal() -> None:
    spy = Spy()
    with pytest.raises(VaultUnavailableError) as caught:
        composition.seal_index_file(object(), object(), -1, 0, spy,  # type: ignore[arg-type]
                                    expected_namespace="BAD NS!")
    assert type(caught.value) is VaultUnavailableError
    assert spy.calls == []


def test_seal_value_shape_refusal_precedes_name_refusal() -> None:
    spy = Spy()
    with pytest.raises(VaultUnavailableError) as caught:
        entry_payload.seal_value(object(), "trader", "BAD NAME", Secret(b"abcdefgh"), spy)  # type: ignore[arg-type]
    assert type(caught.value) is VaultUnavailableError
    assert spy.calls == []


def test_open_entry_record_namespace_refusal_precedes_record_capture() -> None:
    with pytest.raises(InvalidNameError):
        composition.open_entry_record(derive(VaultKey(PUBLIC_MASTER)), "BAD NS!", object())  # type: ignore[arg-type]


# --- index_codec: the private dataclasses refuse direct invalid construction ------------------
def test_entry_record_refuses_direct_invalid_construction() -> None:
    from trader_safebox.vault import index_codec

    with pytest.raises(VaultUnavailableError, match="vault index operation refused"):
        index_codec._EntryRecord("BAD NAME", 0, 0, bytes(12), bytes(17))


def test_vault_index_refuses_direct_invalid_construction() -> None:
    from trader_safebox.vault import index_codec

    with pytest.raises(VaultUnavailableError, match="vault index operation refused"):
        index_codec._VaultIndex("BAD NS!", ())


# --- subkeys: the holder's own shape refusal and copy refusal ----------------------------------
def test_subkeys_refuses_an_invalid_shape() -> None:
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    from trader_safebox.vault.subkeys import Subkeys

    one, two = AESGCM(bytes(32)), AESGCM(bytes(range(32)))
    for args in ((b"short", one, two), (bytes(16), one, one), (bytes(16), one, object())):
        with pytest.raises(TypeError, match=r"^invalid Subkeys shape$"):
            Subkeys(*args)  # type: ignore[arg-type]


def test_subkeys_reduce_refuses_directly() -> None:
    held = derive(VaultKey(PUBLIC_MASTER))
    with pytest.raises(TypeError, match="cannot be pickled or copied"):
        held.__reduce__()


# --- vaultkey: reason taxonomy, buffer release on refusal, exact equality, copy refusal --------
def test_second_dot_in_the_check_segment_is_charset_not_check() -> None:
    from trader_safebox.vault.vaultkey import KEY_PREFIX, KeyMalformedReason, VaultKeyMalformedError

    text = VaultKey(PUBLIC_MASTER).render_text()
    encoded, check = text[len(KEY_PREFIX):].split(".")
    bad = KEY_PREFIX + encoded + "." + check[:2] + "." + check[3:]
    assert len(bad) == len(text)
    with pytest.raises(VaultKeyMalformedError) as caught:
        VaultKey.parse(bad)
    assert caught.value.reason is KeyMalformedReason.CHARSET


def test_length_refusal_releases_the_callers_buffer() -> None:
    from trader_safebox.vault.vaultkey import VaultKeyMalformedError

    source = bytearray(31)
    with pytest.raises(VaultKeyMalformedError) as caught:
        VaultKey(source)
    source.extend(b"\0")  # BufferError while a memoryview export of `source` is still held
    assert len(source) == 32
    del caught


def test_wiped_vault_key_equality_is_exactly_false() -> None:
    first, second = VaultKey(PUBLIC_MASTER), VaultKey(PUBLIC_MASTER)
    first.wipe()
    assert (first == second) is False


def test_vault_key_reduce_refuses_directly() -> None:
    with pytest.raises(TypeError):
        VaultKey(PUBLIC_MASTER).__reduce__()
