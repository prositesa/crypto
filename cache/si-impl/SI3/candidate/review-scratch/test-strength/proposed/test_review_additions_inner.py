"""Proposed additive tests, batch 2 (reviewer, SB-SI3-CONS test strength).

Each one pins an INNER refusal layer whose mutants survive the union suite because an outer
layer (a later re-check, a broad ``except``, the canonical re-encode in ``decode_index`` or the
fixed total length of key text) hides the change. They are private-helper tests in the same
style as the existing held-reader tests; prove_inner.py shows each passes on the candidate bytes
and fails on the mutant it names.
"""

import base64
import binascii
import os

import pytest

from trader_safebox.vault import filevault as reader
from trader_safebox.vault import index_codec, vaultkey
from trader_safebox.vault.vault import NAMESPACE_PATTERN, PREFIX_PATTERN
from trader_safebox.vault.vaultkey import KeyMalformedReason, VaultKey, VaultKeyMalformedError

PUBLIC_MASTER = bytes(range(32))


# --- vault: the two remaining pattern texts are pinned like ENTRY_NAME_PATTERN ---------------
def test_prefix_and_namespace_pattern_texts_are_pinned() -> None:
    assert PREFIX_PATTERN == r"^[a-z0-9_]{0,41}$"
    assert NAMESPACE_PATTERN == r"^[a-z][a-z0-9_.-]{2,63}$"


# --- vaultkey: the two defensive decoder branches ----------------------------------------------
def test_a_base64_error_after_the_shape_check_is_charset(monkeypatch: pytest.MonkeyPatch) -> None:
    text = VaultKey(PUBLIC_MASTER).render_text()

    def broken(*_args: object, **_kwargs: object) -> bytes:
        raise binascii.Error("synthetic")

    monkeypatch.setattr(base64, "b64decode", broken)
    with pytest.raises(VaultKeyMalformedError) as caught:
        VaultKey.parse(text)
    assert caught.value.reason is KeyMalformedReason.CHARSET


def test_a_decoder_without_result_or_reason_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(vaultkey, "_decode", lambda _text: (None, None))
    with pytest.raises(RuntimeError, match=r"^vault key decoder returned no result$"):
        VaultKey.parse("x")


# --- index_codec: the inner guards behind decode_index's broad except and re-encode -----------
@pytest.mark.parametrize("guard", [index_codec._entry_name, index_codec._namespace])
@pytest.mark.parametrize("value", [5, "BAD NAME!"])
def test_name_guards_answer_exactly_false(guard: object, value: object) -> None:
    assert callable(guard)
    assert guard(value) is False


def test_json_integer_bound_is_exactly_uint64() -> None:
    assert index_codec._json_integer("18446744073709551615") == 2**64 - 1
    with pytest.raises(index_codec._CodecRefusalError):
        index_codec._json_integer("18446744073709551616")


def test_binary_refuses_non_canonical_padding_bits() -> None:
    assert index_codec._binary("AA", exact=None, maximum=16) == b"\0"
    assert index_codec._binary("AB", exact=None, maximum=16) is None


def test_binary_refuses_a_wrong_exact_length() -> None:
    assert index_codec._binary("AAAA", exact=12, maximum=12) is None


@pytest.mark.parametrize("plain", [{}, {"name": "ab"}])
def test_plain_shape_refusals_return_none_without_raising(plain: dict[str, object]) -> None:
    assert index_codec._entry_from_plain(plain) is None
    assert index_codec._from_plain(plain) is None


# --- filevault: an ordinary failure while walking the directory is the fixed STORAGE pair -----
def test_walk_ordinary_failure_is_the_storage_pair(monkeypatch: pytest.MonkeyPatch) -> None:
    def fail(_fd: int) -> os.stat_result:
        raise RuntimeError("synthetic ordinary failure")

    monkeypatch.setattr(reader, "_fstat", fail)
    fds: list[int] = []
    try:
        assert reader._perform((), os.getuid(), None, None, fds) == ("STORAGE", None)
    finally:
        for fd in fds:
            os.close(fd)
