"""Fresh entry primitive proof; all fixture bytes are public synthetic canaries.

The literal golden uses independent stdlib HMAC/AAD construction, with the same
pinned AESGCM backend (not a second independent AES implementation).
"""

import ast
import traceback
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import FrozenInstanceError, fields
from pathlib import Path
from typing import cast

import pytest
from cryptography.exceptions import InvalidTag

from trader.admin.vault import fileformat as subject
from trader.admin.vault.errors import (
    InvalidNameError,
    SecretTooLargeError,
    SecretWipedError,
    VaultFileCorruptError,
    VaultUnavailableError,
)
from trader.admin.vault.fileformat import SealedValue, Subkeys, derive, open_value, seal_value
from trader.admin.vault.secret import Secret
from trader.admin.vault.vaultkey import VaultKey

PUBLIC = b"public entry canary"
NONCE = bytes(range(12))
NAMESPACE, NAME = "trader-test", "alpha"
GOLDEN = bytes.fromhex(
    "77 52 1b 71 ce a7 7e e6 98 6d dd 03 0b 6f 5a e5 86 32 4f e4 ef 2a "
    "69 ab e9 4b 94 6d 3c f4 da 01 eb 95 3a"
)


def bundle(offset: int = 0) -> Subkeys:
    with VaultKey(bytes((n + offset) % 256 for n in range(32))) as key:
        return derive(key)


def nonce(size: int) -> bytes:
    assert size == 12
    return NONCE


def contents(value: Secret) -> bytes:
    with value.view() as window:
        return bytes(window)


def aad(keys: Subkeys, namespace: str = NAMESPACE, name: str = NAME) -> bytes:
    # Independent literal composition: no subject helper or constant reused.
    return (
        b"trader-vault/1/entry"
        + bytes([0])
        + keys.key_id
        + namespace.encode("ascii")
        + bytes([0])
        + name.encode("ascii")
    )


def held_snapshot(monkeypatch: pytest.MonkeyPatch) -> list[bytearray]:
    original = subject._snapshot
    held: list[bytearray] = []

    def capture(value: Secret) -> bytearray:
        private = original(value)
        held.append(private)
        return private

    monkeypatch.setattr(subject, "_snapshot", capture)
    return held


def assert_zeroed(held: list[bytearray], length: int = len(PUBLIC)) -> None:
    assert len(held) == 1
    assert len(held[0]) == length
    assert held[0] == bytearray(length)


def assert_private(error: BaseException) -> None:
    assert error.__context__ is None
    assert error.__cause__ is None
    rendered = "".join(traceback.format_exception(error))
    assert PUBLIC.decode() not in rendered
    assert "foreign public canary" not in rendered


def test_literal_golden_and_entry_domain(monkeypatch: pytest.MonkeyPatch) -> None:
    keys = bundle()
    value = Secret(PUBLIC)
    held = held_snapshot(monkeypatch)
    result = seal_value(keys, NAMESPACE, NAME, value, nonce)
    assert type(result) is SealedValue
    assert result.nonce == NONCE
    assert result.sealed == GOLDEN
    assert keys.entry.decrypt(NONCE, GOLDEN, aad(keys)) == PUBLIC
    with pytest.raises(InvalidTag):
        keys.index.decrypt(NONCE, GOLDEN, aad(keys))
    assert contents(open_value(keys, NAMESPACE, NAME, result)) == PUBLIC
    assert contents(value) == PUBLIC
    assert_zeroed(held)


@pytest.mark.parametrize("length", [1, 19, 65536])
def test_roundtrip_byte_bounds(length: int) -> None:
    value = Secret(bytes(n % 256 for n in range(length)))
    keys = bundle()
    sealed = seal_value(keys, NAMESPACE, NAME, value, nonce)
    assert len(sealed.sealed) == length + 16
    opened = open_value(keys, NAMESPACE, NAME, sealed)
    assert type(opened) is Secret
    assert opened == value
    opened.wipe()
    assert not value.is_wiped
    assert value.byte_length == length


@pytest.mark.parametrize(
    ("namespace", "name"), [("abc", "ab"), ("a" * 64, "a" * 41), ("a.b-c_", "a_9")]
)
def test_existing_ascii_validator_boundaries(namespace: str, name: str) -> None:
    keys = bundle()
    sealed = seal_value(keys, namespace, name, Secret(PUBLIC), nonce)
    assert contents(open_value(keys, namespace, name, sealed)) == PUBLIC


@pytest.mark.parametrize("field", ["namespace", "name", "keyid", "key", "entry"])
def test_wrong_context_is_corrupt(field: str) -> None:
    keys = bundle()
    sealed = seal_value(keys, NAMESPACE, NAME, Secret(PUBLIC), nonce)
    namespace, name = NAMESPACE, NAME
    if field == "namespace":
        namespace = "other-scope"
    elif field == "name":
        name = "other_name"
    elif field == "keyid":
        keys = Subkeys(bytes([81]) * 16, keys.index, keys.entry)
    elif field == "key":
        keys = bundle(1)
    else:
        keys = Subkeys(keys.key_id, keys.entry, keys.index)
    with pytest.raises(VaultFileCorruptError, match=r"^FILE_CORRUPT$") as caught:
        open_value(keys, namespace, name, sealed)
    assert_private(caught.value)


@pytest.mark.parametrize("field", ["nonce", "sealed"])
def test_every_bit_of_nonce_cipher_and_tag_is_authenticated(field: str) -> None:
    keys = bundle()
    original = SealedValue(NONCE, GOLDEN)
    for offset in range(len(getattr(original, field))):
        for bit in range(8):
            changed = bytearray(getattr(original, field))
            changed[offset] ^= 1 << bit
            candidate = (
                SealedValue(bytes(changed), GOLDEN)
                if field == "nonce"
                else SealedValue(NONCE, bytes(changed))
            )
            with pytest.raises(VaultFileCorruptError, match=r"^FILE_CORRUPT$"):
                open_value(keys, NAMESPACE, NAME, candidate)


@pytest.mark.parametrize("length", [0, 1, 15, 16, 17, 34])
def test_truncated_ciphertexts_are_corrupt(length: int) -> None:
    with pytest.raises(VaultFileCorruptError, match=r"^FILE_CORRUPT$"):
        open_value(bundle(), NAMESPACE, NAME, SealedValue(NONCE, GOLDEN[:length]))


@pytest.mark.parametrize(
    "nonce_value", [None, "public", b"", bytes(11), bytes(13), bytearray(12), memoryview(bytes(12))]
)
def test_untrusted_nonce_shape(nonce_value: object) -> None:
    with pytest.raises(VaultFileCorruptError, match=r"^FILE_CORRUPT$"):
        open_value(bundle(), NAMESPACE, NAME, SealedValue(cast("bytes", nonce_value), GOLDEN))


@pytest.mark.parametrize("blob", [None, PUBLIC.decode(), bytearray(GOLDEN), memoryview(GOLDEN)])
def test_untrusted_ciphertext_type(blob: object) -> None:
    with pytest.raises(VaultFileCorruptError, match=r"^FILE_CORRUPT$"):
        open_value(bundle(), NAMESPACE, NAME, SealedValue(NONCE, cast("bytes", blob)))


def test_authenticated_empty_plaintext_is_corrupt() -> None:
    keys = bundle()
    empty = keys.entry.encrypt(NONCE, b"", aad(keys))
    assert len(empty) == 16
    with pytest.raises(VaultFileCorruptError, match=r"^FILE_CORRUPT$"):
        open_value(keys, NAMESPACE, NAME, SealedValue(NONCE, empty))


class InstrumentedAEAD:
    """Unit protocol fixture only: acceptance is monkeypatched explicitly."""

    def __init__(self, behavior: str) -> None:
        self.behavior = behavior
        self.calls: list[tuple[str, object]] = []

    def encrypt(self, nonce_value: bytes, value: bytearray, associated: bytes) -> object:
        assert nonce_value == NONCE
        assert associated.startswith(b"trader-vault/1/entry\0")
        self.calls.append(("encrypt", value))
        if self.behavior == "raise":
            raise RuntimeError("foreign public canary")
        if self.behavior == "wrongtype":
            return bytearray(len(value) + 16)
        return bytes(len(value) + 15)

    def decrypt(self, nonce_value: bytes, value: bytes, associated: bytes) -> object:
        assert nonce_value == NONCE
        assert associated.startswith(b"trader-vault/1/entry\0")
        self.calls.append(("decrypt", len(value)))
        if self.behavior == "raise":
            raise RuntimeError("foreign public canary")
        if self.behavior == "wrongtype":
            return bytearray(PUBLIC)
        if self.behavior == "oversized":
            return bytes(65537)
        return b""


def fake_entry(monkeypatch: pytest.MonkeyPatch, behavior: str) -> tuple[Subkeys, InstrumentedAEAD]:
    keys = bundle()
    fake = InstrumentedAEAD(behavior)
    object.__setattr__(keys, "entry", fake)
    # Deliberate protocol injection; tests of native-shape refusal remain separate.
    monkeypatch.setattr(subject, "_valid_subkeys", lambda _value: True)
    return keys, fake


def test_ciphertext_limit_precedes_decrypt(monkeypatch: pytest.MonkeyPatch) -> None:
    keys, fake = fake_entry(monkeypatch, "raise")
    with pytest.raises(VaultFileCorruptError, match=r"^FILE_CORRUPT$"):
        open_value(keys, NAMESPACE, NAME, SealedValue(NONCE, bytes(65553)))
    assert fake.calls == []


@pytest.mark.parametrize("behavior", ["wrongtype", "oversized", "empty"])
def test_successful_decrypt_must_produce_bounded_native_nonempty_bytes(
    monkeypatch: pytest.MonkeyPatch, behavior: str
) -> None:
    keys, fake = fake_entry(monkeypatch, behavior)
    with pytest.raises(VaultFileCorruptError, match=r"^FILE_CORRUPT$"):
        open_value(keys, NAMESPACE, NAME, SealedValue(NONCE, GOLDEN))
    assert fake.calls == [("decrypt", len(GOLDEN))]


def test_foreign_decrypt_exception_is_fixed(monkeypatch: pytest.MonkeyPatch) -> None:
    keys, fake = fake_entry(monkeypatch, "raise")
    with pytest.raises(VaultUnavailableError, match=r"^vault entry operation refused$") as caught:
        open_value(keys, NAMESPACE, NAME, SealedValue(NONCE, GOLDEN))
    assert fake.calls == [("decrypt", len(GOLDEN))]
    assert_private(caught.value)


@pytest.mark.parametrize("behavior", ["raise", "wrongtype", "short"])
def test_snapshot_zeroed_on_every_crypto_refusal(
    monkeypatch: pytest.MonkeyPatch, behavior: str
) -> None:
    keys, fake = fake_entry(monkeypatch, behavior)
    value = Secret(PUBLIC)
    held = held_snapshot(monkeypatch)
    with pytest.raises(VaultUnavailableError, match=r"^vault entry operation refused$") as caught:
        seal_value(keys, NAMESPACE, NAME, value, nonce)
    assert len(fake.calls) == 1
    assert fake.calls[0][0] == "encrypt"
    assert fake.calls[0][1] is held[0]
    assert_zeroed(held)
    assert contents(value) == PUBLIC
    assert_private(caught.value)


@pytest.mark.parametrize(
    "returned", [None, "public", b"", bytes(11), bytes(13), bytearray(12), memoryview(bytes(12))]
)
def test_snapshot_zeroed_for_each_nonce_shape_refusal(
    monkeypatch: pytest.MonkeyPatch, returned: object
) -> None:
    held = held_snapshot(monkeypatch)
    value = Secret(PUBLIC)
    calls: list[int] = []

    def bad_nonce(size: int) -> bytes:
        calls.append(size)
        return cast("bytes", returned)

    with pytest.raises(VaultUnavailableError, match=r"^vault entry operation refused$") as caught:
        seal_value(bundle(), NAMESPACE, NAME, value, bad_nonce)
    assert calls == [12]
    assert_zeroed(held)
    assert contents(value) == PUBLIC
    assert_private(caught.value)


@pytest.mark.parametrize(
    "error_type", [RuntimeError, InvalidNameError, SecretTooLargeError, SecretWipedError]
)
def test_callback_exception_cannot_impersonate_input_refusal(
    monkeypatch: pytest.MonkeyPatch, error_type: type[Exception]
) -> None:
    held = held_snapshot(monkeypatch)
    calls: list[int] = []
    value = Secret(PUBLIC)

    def refusing(size: int) -> bytes:
        calls.append(size)
        raise error_type("foreign public canary")

    with pytest.raises(VaultUnavailableError, match=r"^vault entry operation refused$") as caught:
        seal_value(bundle(), NAMESPACE, NAME, value, refusing)
    assert type(caught.value) is VaultUnavailableError
    assert calls == [12]
    assert_zeroed(held)
    assert contents(value) == PUBLIC
    assert_private(caught.value)


def test_callback_cannot_donate_fields_or_change_selected_plaintext(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    keys = bundle()
    original = Subkeys(keys.key_id, keys.index, keys.entry)
    value = Secret(PUBLIC)
    held = held_snapshot(monkeypatch)
    borrows: list[memoryview] = []
    old_view = Secret.view
    donor_calls: list[bytes] = []
    nonce_calls: list[int] = []

    @contextmanager
    def watch_view(owner: Secret) -> Iterator[memoryview]:
        with old_view(owner) as window:
            borrows.append(window)
            yield window

    class Donor:
        def encrypt(self, n: bytes, plain: bytearray, associated: bytes) -> bytes:
            donor_calls.append(bytes(plain))
            return original.entry.encrypt(n, plain, associated)

    def callback(size: int) -> bytes:
        nonce_calls.append(size)
        assert len(borrows) == 1
        with pytest.raises(ValueError, match="released memoryview"):
            _ = borrows[0].nbytes
        assert held[0] == bytearray(PUBLIC)
        assert held[0] is not value._buffer
        value.wipe()
        object.__setattr__(keys, "key_id", bytes([81]) * 16)
        object.__setattr__(keys, "entry", Donor())
        return NONCE

    monkeypatch.setattr(Secret, "view", watch_view)
    result = seal_value(keys, NAMESPACE, NAME, value, callback)
    assert nonce_calls == [12]
    assert donor_calls == []
    assert value.is_wiped
    assert value._buffer == bytearray(len(PUBLIC))
    assert result.sealed == GOLDEN
    assert original.entry.decrypt(result.nonce, result.sealed, aad(original)) == PUBLIC
    assert_zeroed(held)


class HostileLength(bytearray):
    def __len__(self) -> int:
        return 1


def test_real_byte_limit_precedes_nonce_even_with_hostile_owner_length(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    value = Secret(PUBLIC)
    value._buffer = HostileLength(65537)
    assert value.byte_length == 1
    with value.view() as window:
        assert window.nbytes == 65537
    held = held_snapshot(monkeypatch)
    calls: list[int] = []

    def forbidden(size: int) -> bytes:
        calls.append(size)
        return NONCE

    with pytest.raises(
        SecretTooLargeError, match=r"^vault value exceeds its byte limit$"
    ) as caught:
        seal_value(bundle(), NAMESPACE, NAME, value, forbidden)
    assert held == []
    assert calls == []
    assert_private(caught.value)
    # Restore native buffer so this fixture does not exercise legacy wipe's len API.
    value._buffer = bytearray(1)


@pytest.mark.parametrize("state", ["wiped", "empty", "oversized"])
def test_preallocation_value_refusals(monkeypatch: pytest.MonkeyPatch, state: str) -> None:
    value = Secret(PUBLIC)
    expected: type[Exception] = VaultUnavailableError
    if state == "wiped":
        value.wipe()
        expected = SecretWipedError
    elif state == "empty":
        value._buffer = bytearray()
    else:
        value._buffer = bytearray(65537)
        expected = SecretTooLargeError
    held = held_snapshot(monkeypatch)
    calls: list[int] = []

    def forbidden(size: int) -> bytes:
        calls.append(size)
        return NONCE

    with pytest.raises(expected) as caught:
        seal_value(bundle(), NAMESPACE, NAME, value, forbidden)
    assert held == []
    assert calls == []
    assert_private(caught.value)


@pytest.mark.parametrize("bad", [None, 7, b"public", "Aname", "a", "a" * 42, "a\0b", "a-أ©"])
def test_invalid_name_never_echoed(bad: object) -> None:
    keys = bundle()
    with pytest.raises(InvalidNameError) as caught:
        seal_value(keys, NAMESPACE, cast("str", bad), Secret(PUBLIC), nonce)
    assert str(caught.value) == "vault entry name or namespace refused"
    assert_private(caught.value)
    with pytest.raises(InvalidNameError):
        open_value(keys, NAMESPACE, cast("str", bad), SealedValue(NONCE, GOLDEN))


@pytest.mark.parametrize("bad", [None, 7, b"public", "aa", "Aspace", "a" * 65, "a\0b", "a-أ©"])
def test_invalid_namespace_never_echoed(bad: object) -> None:
    keys = bundle()
    with pytest.raises(InvalidNameError) as caught:
        seal_value(keys, cast("str", bad), NAME, Secret(PUBLIC), nonce)
    assert str(caught.value) == "vault entry name or namespace refused"
    assert_private(caught.value)
    with pytest.raises(InvalidNameError):
        open_value(keys, cast("str", bad), NAME, SealedValue(NONCE, GOLDEN))


def test_native_input_types_prevent_override_donation() -> None:
    calls: list[str] = []

    class Text(str):
        __slots__ = ()

        def encode(self, encoding: str = "utf-8", errors: str = "strict") -> bytes:
            calls.append(encoding + errors)
            return PUBLIC

    class Nonce(bytes):
        def __len__(self) -> int:
            calls.append("nonce-len")
            return 12

    keys = bundle()
    with pytest.raises(InvalidNameError):
        seal_value(keys, Text(NAMESPACE), NAME, Secret(PUBLIC), nonce)
    with pytest.raises(InvalidNameError):
        open_value(keys, NAMESPACE, Text(NAME), SealedValue(NONCE, GOLDEN))
    with pytest.raises(VaultUnavailableError):
        seal_value(keys, NAMESPACE, NAME, Secret(PUBLIC), lambda _: Nonce(NONCE))
    with pytest.raises(VaultFileCorruptError):
        open_value(keys, NAMESPACE, NAME, SealedValue(Nonce(NONCE), GOLDEN))
    assert calls == []


@pytest.mark.parametrize("kind", ["subkeys", "secret", "callable", "sealed"])
def test_invalid_native_shapes_do_not_call_foreign_protocol(kind: str) -> None:
    keys = bundle()
    value = Secret(PUBLIC)
    callback: Callable[[int], bytes] = nonce
    sealed = SealedValue(NONCE, GOLDEN)
    if kind == "subkeys":
        object.__setattr__(keys, "entry", object())
    elif kind == "secret":
        value = cast("Secret", object())
    elif kind == "callable":
        callback = cast("Callable[[int], bytes]", None)
    else:
        sealed = cast("SealedValue", object())
    if kind != "sealed":
        with pytest.raises(VaultUnavailableError, match=r"^vault entry operation refused$"):
            seal_value(keys, NAMESPACE, NAME, value, callback)
    if kind in {"subkeys", "sealed"}:
        with pytest.raises(VaultUnavailableError):
            open_value(keys, NAMESPACE, NAME, sealed)


def test_no_secret_reveal_api_used(monkeypatch: pytest.MonkeyPatch) -> None:
    def forbidden(_owner: Secret) -> bytes:
        pytest.fail("Secret.reveal must not be called")

    monkeypatch.setattr(Secret, "reveal", forbidden)
    keys = bundle()
    result = seal_value(keys, NAMESPACE, NAME, Secret(PUBLIC), nonce)
    assert contents(open_value(keys, NAMESPACE, NAME, result)) == PUBLIC


@pytest.mark.parametrize("failure", ["nonce", "crypto"])
def test_refusal_traceback_own_frames_clear_sensitive_locals(
    monkeypatch: pytest.MonkeyPatch, failure: str
) -> None:
    keys = bundle()
    callback: Callable[[int], bytes] = nonce
    if failure == "crypto":
        keys, _fake = fake_entry(monkeypatch, "raise")
    else:

        def refuse(_size: int) -> bytes:
            raise RuntimeError("foreign public canary")

        callback = refuse
    held = held_snapshot(monkeypatch)
    value = Secret(PUBLIC)
    with pytest.raises(VaultUnavailableError) as caught:
        seal_value(keys, NAMESPACE, NAME, value, callback)
    own_frames: list[str] = []
    trace = caught.value.__traceback__
    while trace is not None:
        frame = trace.tb_frame
        if frame.f_code.co_filename == subject.__file__:
            own_frames.append(frame.f_code.co_name)
            if frame.f_code.co_name == "seal_value":
                # Only production frames are inspected: the caller still owns
                # its Secret, key bundle and the held zeroed snapshot oracle.
                local = frame.f_locals
                assert not set(local) & {
                    "subkeys",
                    "namespace",
                    "name",
                    "value",
                    "nonce_source",
                    "error",
                }
                for sensitive in (
                    "snapshot",
                    "key_id",
                    "entry_aead",
                    "aad",
                    "namespace_bytes",
                    "name_bytes",
                    "nonce",
                    "ciphertext",
                    "result",
                ):
                    assert local[sensitive] is None
            else:
                assert frame.f_code.co_name == "_value_refuse"
                assert set(frame.f_locals) == {"problem"}
        trace = trace.tb_next
    assert own_frames == ["seal_value", "_value_refuse"]
    assert_zeroed(held)
    assert contents(value) == PUBLIC
    assert_private(caught.value)


def test_opaque_output_frozen_slots_and_redaction() -> None:
    value = SealedValue(NONCE, GOLDEN)
    assert [field.name for field in fields(value)] == ["nonce", "sealed"]
    assert repr(value) == str(value) == format(value, "anything") == "***"
    assert not hasattr(value, "__dict__")
    with pytest.raises(FrozenInstanceError):
        setattr(value, fields(value)[0].name, b"")


def test_module_has_closed_imports_and_no_io_json_clock_reveal() -> None:
    source = ast.parse(Path(subject.__file__).read_text(encoding="utf-8"))
    function_names = [
        "SealedValue",
        "_names",
        "_snapshot",
        "_value_callable",
        "_value_refuse",
        "open_value",
        "seal_value",
    ]
    selected: list[ast.stmt] = [
        node
        for node in source.body
        if isinstance(node, (ast.FunctionDef, ast.ClassDef)) and node.name in function_names
    ]
    assert {
        node.name for node in selected if isinstance(node, (ast.FunctionDef, ast.ClassDef))
    } == set(function_names)
    tree = ast.Module(body=selected, type_ignores=[])
    names = {node.id for node in ast.walk(tree) if isinstance(node, ast.Name)}
    assert not names & {
        "open",
        "print",
        "eval",
        "exec",
        "getattr",
        "json",
        "time",
        "os",
        "EntryRecord",
        "VaultIndex",
        "HKDF",
        "encode_index",
        "decode_index",
    }
    assert not any(
        isinstance(node, ast.Attribute) and node.attr == "reveal" for node in ast.walk(tree)
    )
