"""Independent synthetic vectors and rejection/lifetime controls for tvk1 only."""

import ast
import base64
import copy
import hashlib
import logging
import pickle
import secrets
from array import array
from pathlib import Path
from typing import cast

import pytest

from trader_safebox.vault import vaultkey
from trader_safebox.vault.vaultkey import (
    KeyMalformedReason,
    VaultKey,
    VaultKeyMalformedError,
    VaultKeyWipedError,
)

_RAW = bytes(range(32))
_KEY_BODY = "AAECAwQFBgcICQoLDA0ODxAREhMUFRYXGBkaGxwdHh8"
_CHECK_BODY = "q9BdXA"
_ALPHABET = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_"


def _text(body: str = _KEY_BODY, check: str = _CHECK_BODY) -> str:
    # No real key is used; the vector is the public sequence 0..31.
    return f"tvk1.{body}.{check}"


def _oracle(raw: bytes) -> str:
    encoded = base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")
    checksum = hashlib.sha256(b"trader-vault/1/check" + raw).digest()[:4]
    check = base64.urlsafe_b64encode(checksum).decode("ascii").rstrip("=")
    return f"tvk1.{encoded}.{check}"


def test_the_documented_independent_known_answer_vector() -> None:
    assert _oracle(_RAW) == _text()
    key = VaultKey.parse(_text())
    with key.view() as value:
        assert value == _RAW
    assert key.render_text() == _text()
    assert len(key.render_text()) == 55


@pytest.mark.parametrize("shift", range(256))
def test_every_byte_value_roundtrips_in_synthetic_patterns(shift: int) -> None:
    raw = bytes((shift + index) % 256 for index in range(32))
    text = _oracle(raw)
    with VaultKey.parse(text) as parsed, VaultKey(raw) as constructed:
        assert parsed == constructed
        assert parsed.render_text() == text
        with parsed.view() as value:
            assert value == raw


def test_generate_uses_the_documented_csprng_exact_byte_count(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[int] = []

    def fake_token_bytes(count: int) -> bytes:
        calls.append(count)
        return _RAW

    monkeypatch.setattr(secrets, "token_bytes", fake_token_bytes)
    with VaultKey.generate() as key:
        assert key.render_text() == _text()
    assert calls == [32]


@pytest.mark.parametrize(
    ("text", "reason"),
    [
        ("", KeyMalformedReason.LENGTH),
        (_text() + " ", KeyMalformedReason.LENGTH),
        (" " + _text(), KeyMalformedReason.LENGTH),
        (_text() + "\n", KeyMalformedReason.LENGTH),
        (_text().replace("tvk1", "TVK1"), KeyMalformedReason.PREFIX),
        (_text().replace("tvk1", "tvk2"), KeyMalformedReason.PREFIX),
        (_text().replace(".", "/", 1), KeyMalformedReason.PREFIX),
        (_text(_KEY_BODY[:-1], _CHECK_BODY + "A"), KeyMalformedReason.LENGTH),
        (_text(_KEY_BODY[:-1] + "="), KeyMalformedReason.CHARSET),
        (_text(_KEY_BODY[:-1] + "\n"), KeyMalformedReason.CHARSET),
        (_text(_KEY_BODY[:-1] + "\u0660"), KeyMalformedReason.CHARSET),
        (_text(_KEY_BODY[:-1] + "+"), KeyMalformedReason.CHARSET),
        (_text(_KEY_BODY[:-1] + "/"), KeyMalformedReason.CHARSET),
        (_text(_KEY_BODY[:-1] + "."), KeyMalformedReason.CHARSET),
        (_text(check="A" + _CHECK_BODY[1:]), KeyMalformedReason.CHECK),
    ],
)
def test_malformed_text_has_closed_safe_reasons(text: str, reason: KeyMalformedReason) -> None:
    with pytest.raises(VaultKeyMalformedError) as caught:
        VaultKey.parse(text)
    assert caught.value.reason is reason
    assert caught.value.args == (f"vault key malformed: {reason.value}",)
    assert _KEY_BODY not in repr(caught.value)


@pytest.mark.parametrize("position", range(55))
def test_a_single_character_change_anywhere_is_refused(position: int) -> None:
    text = _text()
    replacement = "B" if text[position] == "A" else "A"
    changed = text[:position] + replacement + text[position + 1 :]
    with pytest.raises(VaultKeyMalformedError):
        VaultKey.parse(changed)


@pytest.mark.parametrize("last", ["9", "-", "_"])
def test_noncanonical_key_padding_bits_do_not_name_the_same_key(last: str) -> None:
    changed = _KEY_BODY[:-1] + last
    assert base64.urlsafe_b64decode(changed + "=") == _RAW
    with pytest.raises(VaultKeyMalformedError) as caught:
        VaultKey.parse(_text(changed))
    assert caught.value.reason is KeyMalformedReason.CHARSET


@pytest.mark.parametrize("last", _ALPHABET[1:16])
def test_noncanonical_checksum_padding_bits_are_refused(last: str) -> None:
    changed = _CHECK_BODY[:-1] + last
    assert base64.urlsafe_b64decode(changed + "==") == base64.urlsafe_b64decode(_CHECK_BODY + "==")
    with pytest.raises(VaultKeyMalformedError) as caught:
        VaultKey.parse(_text(check=changed))
    assert caught.value.reason is KeyMalformedReason.CHECK


@pytest.mark.parametrize("bad", [b"short", bytes(31), bytes(33), bytearray(64)])
def test_raw_constructor_refuses_other_byte_counts(bad: bytes | bytearray) -> None:
    with pytest.raises(VaultKeyMalformedError) as caught:
        VaultKey(bad)
    assert caught.value.reason is KeyMalformedReason.LENGTH


def test_memoryview_length_counts_bytes_instead_of_elements() -> None:
    many_bytes = memoryview(array("H", range(32)))
    assert len(many_bytes) == 32
    assert many_bytes.nbytes == 64
    with pytest.raises(VaultKeyMalformedError):
        VaultKey(many_bytes)
    exact_bytes = memoryview(array("H", range(16)))
    with VaultKey(exact_bytes) as key, key.view() as value:
        assert value == exact_bytes.tobytes()


@pytest.mark.parametrize("bad", [None, 32, "not bytes", [0] * 32, object()])
def test_raw_constructor_refuses_implicit_conversion(bad: object) -> None:
    with pytest.raises(TypeError, match="a VaultKey is built from bytes"):
        VaultKey(cast("bytes", bad))


@pytest.mark.parametrize("bad", [None, _text().encode("ascii"), 55, object()])
def test_parse_refuses_nontext_without_echo(bad: object) -> None:
    with pytest.raises(TypeError, match="vault key text must be a string"):
        VaultKey.parse(cast("str", bad))


def test_parse_refuses_string_subclasses_without_calling_their_methods() -> None:
    class HostileText(str):
        __slots__ = ()

        def __len__(self) -> int:
            raise AssertionError("not reached")

    with pytest.raises(TypeError, match="vault key text must be a string"):
        VaultKey.parse(HostileText(_text()))


def test_the_constructor_copies_mutable_input_without_consuming_it() -> None:
    raw = bytearray(_RAW)
    with VaultKey(raw) as key:
        assert raw == _RAW
        raw[:] = bytes(32)
        with key.view() as value:
            assert value == _RAW
    assert raw == bytes(32)


def test_every_printable_form_is_redacted_and_has_no_instance_dictionary() -> None:
    with VaultKey(_RAW) as key:
        forms = [
            repr(key),
            str(key),
            format(key),
            format(key, ">200"),
            f"{key!r}",
            "%s" % key,  # noqa: UP031 -- legacy formatting is tested.
            "%r" % key,  # noqa: UP031 -- legacy formatting is tested.
            "{}".format(key),  # noqa: UP032 -- legacy formatting is tested.
        ]
        assert forms == ["***"] * len(forms)
        assert repr([key]) == "[***]"
        assert not hasattr(key, "__dict__")
        with pytest.raises(TypeError, match="not hashable"):
            hash(key)


def test_logging_an_object_does_not_export_the_key(caplog: pytest.LogCaptureFixture) -> None:
    with VaultKey(_RAW) as key, caplog.at_level(logging.DEBUG):
        logging.getLogger("synthetic-vault-test").info("key=%s repr=%r", key, key)
    assert _KEY_BODY not in caplog.text
    assert _RAW.hex() not in caplog.text
    assert "key=*** repr=***" in caplog.text


@pytest.mark.parametrize("protocol", range(pickle.HIGHEST_PROTOCOL + 1))
def test_all_pickle_protocols_refuse_keys(protocol: int) -> None:
    with VaultKey(_RAW) as key, pytest.raises(TypeError, match="cannot be pickled or copied"):
        pickle.dumps(key, protocol=protocol)


def test_shallow_and_deep_copy_are_refused() -> None:
    with VaultKey(_RAW) as key:
        with pytest.raises(TypeError, match="cannot be pickled or copied"):
            copy.copy(key)
        with pytest.raises(TypeError, match="cannot be pickled or copied"):
            copy.deepcopy(key)


def test_wipe_overwrites_the_original_buffer_and_refuses_all_later_reads() -> None:
    key = VaultKey(_RAW)
    owned = key._buffer
    with key.view() as borrowed:
        assert borrowed.readonly
        with pytest.raises(TypeError):
            borrowed[0] = 1
        key.wipe()
        assert borrowed == bytes(32)
    assert owned is key._buffer
    assert owned == bytes(32)
    assert key.is_wiped
    key.wipe()
    with pytest.raises(VaultKeyWipedError):
        key.render_text()
    with pytest.raises(VaultKeyWipedError), key.view():
        pass
    with pytest.raises(VaultKeyWipedError), key:
        pass
    assert repr(key) == "***"


def test_a_borrowed_view_is_released_when_its_context_exits() -> None:
    with VaultKey(_RAW) as key:
        with key.view() as borrowed:
            assert borrowed == _RAW
        with pytest.raises(ValueError, match="released memoryview"):
            bytes(borrowed)


@pytest.mark.parametrize("exceptional", [False, True])
def test_key_context_exit_wipes_on_success_and_failure(exceptional: bool) -> None:
    key = VaultKey(_RAW)
    if exceptional:
        with pytest.raises(LookupError), key:
            raise LookupError("synthetic failure")
    else:
        with key:
            pass
    assert key.is_wiped
    assert key._buffer == bytes(32)


def test_destructor_and_partial_construction_can_be_wiped() -> None:
    key = VaultKey(_RAW)
    buffer = key._buffer
    key.__del__()
    assert key.is_wiped
    assert buffer == bytes(32)
    partial = VaultKey.__new__(VaultKey)
    partial.wipe()
    assert partial.is_wiped


def test_equality_matches_bytes_and_wiped_keys_equal_nothing() -> None:
    with VaultKey(_RAW) as left, VaultKey(_RAW) as same, VaultKey(bytes(32)) as other:
        assert left == same
        assert left != other
        assert left != object()
        assert left.__eq__(object()) is NotImplemented
        same.wipe()
        assert left != same
        assert not same.__eq__(same)


def test_malformed_parser_owned_traceback_locals_do_not_retain_the_input() -> None:
    rejected = _text(check="A" + _CHECK_BODY[1:])
    with pytest.raises(VaultKeyMalformedError) as caught:
        VaultKey.parse(rejected)
    traceback = caught.value.__traceback__
    examined = 0
    while traceback is not None:
        frame = traceback.tb_frame
        if frame.f_code.co_filename == vaultkey.__file__:
            examined += 1
            rendered = repr(frame.f_locals)
            assert rejected not in rendered
            assert _KEY_BODY not in rendered
            assert _RAW.hex() not in rendered
        traceback = traceback.tb_next
    assert examined >= 1
    assert caught.value.__context__ is None
    assert caught.value.__cause__ is None


def test_foundation_and_fifo_intake_keep_closed_imports_and_never_open_paths() -> None:
    tree = ast.parse(Path(vaultkey.__file__).read_bytes())
    roots = {
        alias.name.split(".")[0]
        for node in ast.walk(tree)
        if isinstance(node, ast.Import)
        for alias in node.names
    } | {
        (node.module or "").split(".")[0]
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom)
    }
    assert roots == {
        "base64",
        "binascii",
        "hashlib",
        "hmac",
        "re",
        "secrets",
        "collections",
        "contextlib",
        "enum",
        "typing",
        "errno",
        "os",
        "stat",
        "dataclasses",
        "trader_safebox",
    }
    called = {
        node.func.id
        for node in ast.walk(tree)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
    }
    assert not called & {"open", "print", "exec", "eval", "__import__", "getenv"}


class _MisreportedBytes(bytes):
    __slots__ = ()

    def __len__(self) -> int:
        return 32


class _MisreportedBytearray(bytearray):
    __slots__ = ()

    def __len__(self) -> int:
        return 32


@pytest.mark.parametrize("constructor", [_MisreportedBytes, _MisreportedBytearray])
def test_constructor_refuses_64_buffer_bytes_when_a_subclass_reports_32(
    constructor: type[bytes] | type[bytearray],
) -> None:
    value = constructor(bytes(64))
    assert len(value) == 32
    with memoryview(value) as actual:
        assert actual.nbytes == 64
    with pytest.raises(VaultKeyMalformedError) as caught:
        VaultKey(value)
    assert caught.value.reason is KeyMalformedReason.LENGTH


@pytest.mark.parametrize("constructor", [_MisreportedBytes, _MisreportedBytearray])
def test_constructor_still_accepts_subclasses_with_exactly_32_buffer_bytes(
    constructor: type[bytes] | type[bytearray],
) -> None:
    value = constructor(_RAW)
    with VaultKey(value) as key, key.view() as actual:
        assert actual == _RAW


@pytest.mark.parametrize("rejected", [False, True])
def test_constructor_releases_its_temporary_buffer_view_on_every_path(rejected: bool) -> None:
    value = bytearray(64 if rejected else 32)
    if rejected:
        with pytest.raises(VaultKeyMalformedError):
            VaultKey(value)
    else:
        with memoryview(value) as caller_view, VaultKey(caller_view) as key:
            # Releasing the constructor's fresh view must not release its caller's.
            assert caller_view.nbytes == 32
            with key.view() as actual:
                assert actual == bytes(32)
    # A leaked constructor view would keep this bytearray exported and raise BufferError.
    value.extend(b"x")
    assert len(value) == (65 if rejected else 33)
