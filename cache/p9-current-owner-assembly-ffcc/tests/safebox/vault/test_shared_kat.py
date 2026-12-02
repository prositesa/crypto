"""SI3 consumes the same public KAT data as CORE without importing CORE code."""

import json
from pathlib import Path
from typing import Any

from trader_safebox.vault.composition import open_index_file, seal_index_file
from trader_safebox.vault.entry_payload import open_value, seal_value
from trader_safebox.vault.envelope import open_payload, seal_payload
from trader_safebox.vault.filekeys import derive_intake
from trader_safebox.vault.index_codec import make_index
from trader_safebox.vault.secret import Secret
from trader_safebox.vault.subkeys import derive
from trader_safebox.vault.vaultkey import KeyIntake, VaultKey

VECTORS: dict[str, Any] = json.loads(
    (Path(__file__).resolve().parents[2] / "fixtures/vault/linux_vault_v1.json").read_text(
        encoding="utf-8"
    )
)


def test_original_public_tvk1_key_text_is_identical() -> None:
    vector = VECTORS["tvk1"]
    with VaultKey(bytes.fromhex(vector["master_hex"])) as key:
        assert key.render_text() == vector["text"]
    with VaultKey.parse(vector["text"]) as parsed:
        assert parsed.render_text() == vector["text"]


def test_original_public_index_ciphertext_is_identical_in_both_directions() -> None:
    vector = VECTORS["empty_index_file"]
    with VaultKey(bytes.fromhex(vector["master_hex"])) as key:
        keys = derive(key)
    expected = bytes.fromhex(vector["file_hex"])
    sealed = seal_index_file(
        keys,
        make_index(vector["namespace"], ()),
        vector["generation"],
        vector["written_utc_ns"],
        lambda _: bytes.fromhex(vector["nonce_hex"]),
        expected_namespace=vector["namespace"],
    )
    assert sealed == expected
    header, index, selected = open_index_file(
        expected, (keys,), expected_namespace=vector["namespace"]
    )
    assert header.generation == vector["generation"]
    assert index.namespace == vector["namespace"]
    assert index.entries == ()
    assert selected is keys


def test_original_public_entry_ciphertext_is_identical_in_both_directions() -> None:
    vector = VECTORS["entry"]
    with VaultKey(bytes.fromhex(vector["master_hex"])) as key:
        keys = derive(key)
    nonce = bytes.fromhex(vector["nonce_hex"])
    ciphertext = bytes.fromhex(vector["sealed_hex"])
    with Secret(bytes.fromhex(vector["value_hex"])) as value:
        sealed = seal_value(keys, vector["namespace"], vector["name"], value, lambda _: nonce)
    assert sealed.nonce == nonce
    assert sealed.sealed == ciphertext
    with open_value(keys, vector["namespace"], vector["name"], sealed) as opened:
        assert opened.reveal() == bytes.fromhex(vector["value_hex"])


def test_original_public_envelope_ciphertext_and_native_intake_roles() -> None:
    vector = VECTORS["opaque_envelope"]
    with VaultKey(bytes.fromhex(vector["master_hex"])) as key:
        roles = derive_intake(KeyIntake(key, None, ()))
    assert key.is_wiped
    assert roles.current is not None
    sealed = seal_payload(
        roles.current,
        bytes.fromhex(vector["payload_hex"]),
        vector["generation"],
        vector["written_utc_ns"],
        lambda _: bytes.fromhex(vector["nonce_hex"]),
    )
    assert sealed == bytes.fromhex(vector["file_hex"])
    header, plaintext, selected = open_payload(sealed, (roles.current,))
    assert header.generation == vector["generation"]
    assert plaintext == bytes.fromhex(vector["payload_hex"])
    assert selected is roles.current
