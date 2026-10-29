"""Public synthetic vectors and independent stdlib HKDF oracle; no stored secrets."""

import ast
import copy
import dataclasses
import hashlib
import hmac
import json
import pickle
from pathlib import Path
from typing import Any

import pytest
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from trader.admin.vault import fileformat as m
from trader.admin.vault.errors import VaultUnavailableError
from trader.admin.vault.vaultkey import VaultKey, VaultKeyWipedError

PUBLIC_MASTER = bytes(range(32))
PUBLIC_NONCE = bytes(range(12))
PUBLIC_DATA = b"public synthetic challenge"
PUBLIC_AAD = b"public synthetic AAD"


def oracle(master: bytes, info: bytes, length: int) -> bytes:
    """Independent RFC5869 extract/expand, SHA256 salt=None => zero digest-size salt."""
    prk = hmac.digest(bytes(hashlib.sha256().digest_size), master, "sha256")
    previous = b""
    output = bytearray()
    for counter in range(1, (length + 31) // 32 + 1):
        previous = hmac.digest(prk, previous + info + bytes([counter]), "sha256")
        output.extend(previous)
    return bytes(output[:length])


@pytest.mark.parametrize("master", [PUBLIC_MASTER, bytes(32), bytes(reversed(range(32)))])
def test_domains_lengths_and_stability_match_independent_hmac_oracle(master: bytes) -> None:
    key = VaultKey(master)
    first, second = m.derive(key), m.derive(key)
    expected_index = oracle(master, b"trader-vault/1/index", 32)
    expected_entry = oracle(master, b"trader-vault/1/entry", 32)
    expected_id = oracle(master, b"trader-vault/1/key-id", 16)
    assert len(first.key_id) == 16
    assert first.key_id == expected_id == second.key_id
    assert expected_index != expected_entry
    assert expected_id != expected_index[:16]
    for name, expected in (("index", expected_index), ("entry", expected_entry)):
        aead = getattr(first, name)
        sealed = aead.encrypt(PUBLIC_NONCE, PUBLIC_DATA, PUBLIC_AAD)
        assert sealed == AESGCM(expected).encrypt(PUBLIC_NONCE, PUBLIC_DATA, PUBLIC_AAD)
        assert sealed == getattr(second, name).encrypt(PUBLIC_NONCE, PUBLIC_DATA, PUBLIC_AAD)
        assert aead.decrypt(PUBLIC_NONCE, sealed, PUBLIC_AAD) == PUBLIC_DATA
    assert first.index is not first.entry
    assert first.index is not second.index
    assert first.entry is not second.entry
    assert not key.is_wiped
    with key.view() as value:
        assert bytes(value) == master


def test_rfc5869_test_case_one_checks_the_independent_oracle() -> None:
    # RFC5869 appendixA.1 public test vector, independently anchors the oracle.
    master = bytes([11] * 22)
    salt = bytes(range(13))
    info = bytes(range(240, 250))
    prk = hmac.digest(salt, master, "sha256")
    block1 = hmac.digest(prk, info + bytes([1]), "sha256")
    block2 = hmac.digest(prk, block1 + info + bytes([2]), "sha256")
    expected = bytes.fromhex(
        "3cb25f25faacd57a90434f64d0362f2a2d2d0a90cf1a5a4c5db02d56ecc4c5bf34007208d5b887185865"
    )
    assert (block1 + block2)[:42] == expected
    # This same extract/expand construction with salt=None must equal the helper.
    zero_prk = hmac.digest(bytes(32), PUBLIC_MASTER, "sha256")
    assert oracle(PUBLIC_MASTER, b"trader-vault/1/index", 32) == hmac.digest(
        zero_prk, b"trader-vault/1/index" + bytes([1]), "sha256"
    )


def test_master_wipe_after_derive_leaves_independent_aeads_usable() -> None:
    key = VaultKey(PUBLIC_MASTER)
    result = m.derive(key)
    index = result.index.encrypt(PUBLIC_NONCE, PUBLIC_DATA, PUBLIC_AAD)
    entry = result.entry.encrypt(PUBLIC_NONCE, PUBLIC_DATA, PUBLIC_AAD)
    key.wipe()
    assert key.is_wiped
    assert not any(key._buffer)
    assert result.index.decrypt(PUBLIC_NONCE, index, PUBLIC_AAD) == PUBLIC_DATA
    assert result.entry.decrypt(PUBLIC_NONCE, entry, PUBLIC_AAD) == PUBLIC_DATA
    with pytest.raises(InvalidTag):
        result.entry.decrypt(PUBLIC_NONCE, index, PUBLIC_AAD)
    with pytest.raises(InvalidTag):
        result.index.decrypt(PUBLIC_NONCE, entry, PUBLIC_AAD)
    with pytest.raises(VaultKeyWipedError):
        m.derive(key)


@pytest.mark.parametrize(
    "value", [None, False, 32, PUBLIC_MASTER, bytearray(32), memoryview(bytes(32)), "public"]
)
def test_wrong_type_is_closed_and_not_coerced(value: Any) -> None:
    with pytest.raises(TypeError, match=r"^derive requires a VaultKey$"):
        m.derive(value)


def test_vaultkey_subclass_cannot_donate_a_view() -> None:
    class Foreign(VaultKey):
        def view(self) -> Any:
            raise AssertionError("must never be invoked")

    with pytest.raises(TypeError, match=r"^derive requires a VaultKey$"):
        m.derive(Foreign(PUBLIC_MASTER))


@pytest.mark.parametrize("size", [0, 16, 31, 33, 64])
def test_actual_buffer_size_is_rechecked_and_master_remains_caller_owned(size: int) -> None:
    class HostileLength(bytearray):
        def __len__(self) -> int:
            return 32

    key = VaultKey(PUBLIC_MASTER)
    key._buffer = HostileLength(size)
    with pytest.raises(VaultUnavailableError, match=r"^vault key derivation refused$"):
        m.derive(key)
    assert memoryview(key._buffer).nbytes == size
    assert not key.is_wiped


def test_wiped_key_is_refused_without_entering_its_view(monkeypatch: pytest.MonkeyPatch) -> None:
    key = VaultKey(PUBLIC_MASTER)
    key.wipe()

    def forbidden(*_args: Any) -> Any:
        raise AssertionError("must not borrow a wiped master")

    monkeypatch.setattr(VaultKey, "view", forbidden)
    with pytest.raises(VaultKeyWipedError, match=r"^the vault key was wiped$"):
        m.derive(key)


@pytest.mark.parametrize("failure_at", [None, 1, 2, 3])
def test_held_derivation_buffers_are_wiped_and_foreign_error_context_is_dropped(
    monkeypatch: pytest.MonkeyPatch, failure_at: int | None
) -> None:
    native_hkdf = HKDF
    buffers: list[bytearray] = []
    views: list[memoryview] = []
    domains: list[tuple[int, object, object]] = []

    class WatchedHKDF:
        def __init__(self, algorithm: Any, length: int, *, salt: Any, info: Any) -> None:
            assert algorithm.name == "sha256"
            domains.append((length, salt, info))
            self.native = native_hkdf(algorithm, length, salt=salt, info=info)

        def derive_into(self, master: memoryview, target: bytearray) -> int:
            assert master.readonly
            assert master.nbytes == 32
            views.append(master)
            buffers.append(target)  # Held beyond derive; destructor cannot satisfy this.
            result = self.native.derive_into(master, target)
            if failure_at == len(buffers):
                raise RuntimeError(PUBLIC_MASTER.hex())
            return result

    monkeypatch.setattr(m, "HKDF", WatchedHKDF)
    key = VaultKey(PUBLIC_MASTER)
    if failure_at is None:
        result = m.derive(key)
        assert type(result) is m.Subkeys
    else:
        with pytest.raises(VaultUnavailableError) as caught:
            m.derive(key)
        assert str(caught.value) == "vault key derivation refused"
        assert caught.value.__context__ is None
        assert caught.value.__cause__ is None
        trace = caught.value.__traceback__
        while trace is not None:
            if trace.tb_frame.f_code.co_filename == m.__file__:
                values = trace.tb_frame.f_locals
                assert "key" not in values
                assert PUBLIC_MASTER.hex() not in repr(values)
                for name in ("index_material", "entry_material", "id_material"):
                    if name in values:
                        assert not any(values[name])
            trace = trace.tb_next
    assert (
        domains
        == [
            (32, None, b"trader-vault/1/index"),
            (32, None, b"trader-vault/1/entry"),
            (16, None, b"trader-vault/1/key-id"),
        ][: len(domains)]
    )
    assert len(buffers) == (3 if failure_at is None else failure_at)
    assert all(not any(buffer) for buffer in buffers)
    assert all(len(buffer) in (16, 32) for buffer in buffers)
    for view in views:
        with pytest.raises(ValueError, match="released memoryview"):
            _ = view.nbytes
    with key.view() as master:
        assert bytes(master) == PUBLIC_MASTER


@pytest.mark.parametrize("failure_at", [1, 2])
def test_aead_constructor_failure_wipes_buffers_and_drops_foreign_text(
    monkeypatch: pytest.MonkeyPatch, failure_at: int
) -> None:
    native = AESGCM
    held: list[bytearray] = []

    def failure(value: bytearray) -> AESGCM:
        held.append(value)
        if len(held) == failure_at:
            raise RuntimeError(PUBLIC_MASTER.hex())
        return native(value)

    monkeypatch.setattr(m, "AESGCM", failure)
    with pytest.raises(VaultUnavailableError) as caught:
        m.derive(VaultKey(PUBLIC_MASTER))
    assert str(caught.value) == "vault key derivation refused"
    assert caught.value.__context__ is None
    assert caught.value.__cause__ is None
    assert len(held) == failure_at
    assert all(not any(value) for value in held)


def test_subkeys_frozen_slots_redacted_and_contains_no_raw_key_fields() -> None:
    result = m.derive(VaultKey(PUBLIC_MASTER))
    assert [field.name for field in dataclasses.fields(result)] == ["key_id", "index", "entry"]
    assert not hasattr(result, "__dict__")
    assert repr(result) == str(result) == f"{result:public}" == "***"
    assert PUBLIC_MASTER.hex() not in repr(result)
    with pytest.raises(dataclasses.FrozenInstanceError):
        result.key_id = bytes(16)  # type: ignore[misc]
    assert not hasattr(result, "render_text")
    assert not hasattr(result, "wipe")


@pytest.mark.parametrize(
    "operation", [copy.copy, copy.deepcopy, pickle.dumps, dataclasses.asdict, json.dumps]
)
def test_subkeys_cannot_be_copied_or_serialized(operation: Any) -> None:
    with pytest.raises(TypeError):
        operation(m.derive(VaultKey(PUBLIC_MASTER)))


@pytest.mark.parametrize("protocol", range(pickle.HIGHEST_PROTOCOL + 1))
def test_every_pickle_protocol_refuses(protocol: int) -> None:
    with pytest.raises(TypeError, match="Subkeys cannot be pickled or copied"):
        pickle.dumps(m.derive(VaultKey(PUBLIC_MASTER)), protocol=protocol)


def test_different_masters_have_different_ids_and_domains() -> None:
    first = m.derive(VaultKey(PUBLIC_MASTER))
    second = m.derive(VaultKey(bytes(reversed(range(32)))))
    assert first.key_id != second.key_id
    sealed = first.index.encrypt(PUBLIC_NONCE, PUBLIC_DATA, PUBLIC_AAD)
    with pytest.raises(InvalidTag):
        second.index.decrypt(PUBLIC_NONCE, sealed, PUBLIC_AAD)


def test_new_module_has_only_the_closed_derivation_dependencies_and_no_io() -> None:
    source = ast.parse(Path(m.__file__).read_text(encoding="utf-8"))
    function_names = ["Subkeys", "derive"]
    selected: list[ast.stmt] = [
        node
        for node in source.body
        if isinstance(node, (ast.FunctionDef, ast.ClassDef)) and node.name in function_names
    ]
    assert {
        node.name for node in selected if isinstance(node, (ast.FunctionDef, ast.ClassDef))
    } == set(function_names)
    tree = ast.Module(body=selected, type_ignores=[])
    calls = {
        node.func.id
        for node in ast.walk(tree)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
    }
    assert not calls.intersection({"open", "print", "eval", "exec", "getattr", "setattr"})
    assert not any(
        isinstance(node, ast.Attribute)
        and node.attr
        in {"render_text", "environ", "getenv", "encrypt", "decrypt", "write_bytes", "read_bytes"}
        for node in ast.walk(tree)
    )
    assert {
        node.func.id
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id in {"HKDF", "AESGCM"}
    } == {"HKDF", "AESGCM"}
