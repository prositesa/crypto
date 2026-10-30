"""A3 shared public KAT data and the CORE-only key-role composition boundary.

The fixture contains synthetic public test bytes, never operator keys. SAFE_BOX
keeps its own implementation; this suite imports only the program vault.
"""

import ast
import json
from pathlib import Path
from typing import cast

import pytest

from trader.admin.vault import fileformat as subject
from trader.admin.vault.errors import VaultUnavailableError
from trader.admin.vault.secret import Secret
from trader.admin.vault.vaultkey import IntakeProblem, KeyIntake, VaultKey

_DATA = Path(__file__).resolve().parents[2] / "fixtures/vault/linux_vault_v1.json"
_MASTER = bytes(range(32))
_NEXT = bytes(reversed(range(32)))


@pytest.fixture
def vectors() -> dict[str, object]:
    data = json.loads(_DATA.read_text(encoding="utf-8"))
    assert type(data) is dict
    assert data["schema"] == "l6-vault-v1-public-kat"
    assert data["classification"] == "PUBLIC_SYNTHETIC_TEST_VECTORS_ONLY_NEVER_OPERATOR_KEYS"
    return cast("dict[str, object]", data)


def _row(data: dict[str, object], name: str) -> dict[str, object]:
    row = data[name]
    assert type(row) is dict
    return cast("dict[str, object]", row)


def _bytes(row: dict[str, object], name: str) -> bytes:
    value = row[name]
    assert type(value) is str
    return bytes.fromhex(value)


def _text(row: dict[str, object], name: str) -> str:
    value = row[name]
    assert type(value) is str
    return value


def _integer(row: dict[str, object], name: str) -> int:
    value = row[name]
    assert type(value) is int
    return value


def test_shared_tvk1_vector_is_literal_parse_and_render(vectors: dict[str, object]) -> None:
    row = _row(vectors, "tvk1")
    with VaultKey.parse(_text(row, "text")) as key, key.view() as window:
        assert window == _bytes(row, "master_hex") == _MASTER
        assert key.render_text() == _text(row, "text")


def test_shared_structural_header_does_not_claim_authentication(
    vectors: dict[str, object],
) -> None:
    data = _bytes(_row(vectors, "structural_header"), "frame_hex")
    header = subject.read_header(data)
    assert header.magic == b"TRDVAULT"
    assert header.key_id == bytes(range(16))
    assert header.nonce == bytes(range(32, 44))
    assert header.generation == 0x0102030405060708
    assert header.written_utc_ns == 0x1112131415161718
    assert data[64:] == b"body!"


def test_shared_opaque_envelope_vector_and_native_selected_owner(
    vectors: dict[str, object],
) -> None:
    row = _row(vectors, "opaque_envelope")
    with VaultKey(_bytes(row, "master_hex")) as master:
        owner = subject.derive(master)
    nonce = _bytes(row, "nonce_hex")
    payload = _bytes(row, "payload_hex")
    actual = subject.seal_payload(
        owner,
        payload,
        _integer(row, "generation"),
        _integer(row, "written_utc_ns"),
        lambda size: nonce if size == 12 else b"",
    )
    assert actual == _bytes(row, "file_hex")
    header, opened, selected = subject.open_payload(actual, (owner,))
    assert selected is owner
    assert opened == payload
    assert header.generation == 7
    assert header.written_utc_ns == 9


def test_shared_empty_index_file_vector(vectors: dict[str, object]) -> None:
    row = _row(vectors, "empty_index_file")
    with VaultKey(_bytes(row, "master_hex")) as master:
        owner = subject.derive(master)
    namespace = _text(row, "namespace")
    index = subject.make_index(namespace, ())
    nonce = _bytes(row, "nonce_hex")
    actual = subject.seal_index_file(
        owner,
        index,
        _integer(row, "generation"),
        _integer(row, "written_utc_ns"),
        lambda size: nonce if size == 12 else b"",
        expected_namespace=namespace,
    )
    assert actual == _bytes(row, "file_hex")
    assert subject.encode_index(index) == _text(row, "index_ascii").encode("ascii")
    _header, opened, selected = subject.open_index_file(
        actual, (owner,), expected_namespace=namespace
    )
    assert selected is owner
    assert opened.namespace == namespace
    assert opened.entries == ()


def test_shared_entry_vector(vectors: dict[str, object]) -> None:
    row = _row(vectors, "entry")
    with VaultKey(_bytes(row, "master_hex")) as master:
        owner = subject.derive(master)
    nonce = _bytes(row, "nonce_hex")
    namespace, name = _text(row, "namespace"), _text(row, "name")
    with Secret(_bytes(row, "value_hex")) as value:
        sealed = subject.seal_value(
            owner, namespace, name, value, lambda size: nonce if size == 12 else b""
        )
    assert sealed.nonce == nonce
    assert sealed.sealed == _bytes(row, "sealed_hex")
    with subject.open_value(owner, namespace, name, sealed) as opened, opened.view() as window:
        assert window == _bytes(row, "value_hex")


@pytest.mark.parametrize(("has_current", "has_next"), [(True, False), (False, True), (True, True)])
def test_derived_roles_preserve_current_first_identity_and_caller_master_ownership(
    has_current: bool,
    has_next: bool,
) -> None:
    current = VaultKey(_MASTER) if has_current else None
    next_key = VaultKey(_NEXT) if has_next else None
    try:
        result = subject.derive_intake(KeyIntake(current, next_key, ()))
        assert (result.current is not None) is has_current
        assert (result.next is not None) is has_next
        assert result.problems == ()
        for raw, derived in ((current, result.current), (next_key, result.next)):
            if raw is not None:
                assert not raw.is_wiped
                assert derived is not None
                assert derived.key_id == subject.derive(raw).key_id
        selected = result.current if result.current is not None else result.next
        assert selected is not None
        data = subject.seal_index_file(
            selected,
            subject.make_index("trader", ()),
            1,
            0,
            lambda _: bytes(12),
            expected_namespace="trader",
        )
        candidates = tuple(item for item in (result.current, result.next) if item is not None)
        assert subject.open_index_file(data, candidates, expected_namespace="trader")[2] is selected
        assert repr(result) == str(result) == f"{result:>20}" == "***"
    finally:
        for master in (current, next_key):
            if master is not None:
                master.wipe()


def test_equal_current_and_next_key_ids_still_prefer_the_current_role() -> None:
    with VaultKey(_MASTER) as current, VaultKey(_MASTER) as next_key:
        roles = subject.derive_intake(KeyIntake(current, next_key, ()))
    assert roles.current is not None
    assert roles.next is not None
    assert roles.current is not roles.next
    data = subject.seal_payload(roles.current, b"synthetic", 0, 0, lambda _: bytes(12))
    assert subject.open_payload(data, (roles.current, roles.next))[2] is roles.current
    assert subject.EntryRecord is subject._EntryRecord
    assert subject.VaultIndex is subject._VaultIndex


@pytest.mark.parametrize("problem", list(IntakeProblem))
def test_native_intake_problems_are_preserved_without_derivation(
    monkeypatch: pytest.MonkeyPatch,
    problem: IntakeProblem,
) -> None:
    def forbidden(_key: VaultKey) -> subject.Subkeys:
        pytest.fail("a refused native intake must not derive an absent key")

    monkeypatch.setattr(subject, "derive", forbidden)
    result = subject.derive_intake(KeyIntake(None, None, (problem,)))
    assert result.current is result.next is None
    assert result.problems == (problem,)
    assert result.problems[0] is problem


@pytest.mark.parametrize(
    "bad",
    [
        None,
        object(),
        KeyIntake(None, None, ()),
        KeyIntake(None, None, cast("tuple[IntakeProblem, ...]", [IntakeProblem.KEY_MISSING])),
        KeyIntake(None, None, cast("tuple[IntakeProblem, ...]", ("KEY_MISSING",))),
        KeyIntake(cast("VaultKey", _MASTER), None, ()),
    ],
)
def test_non_native_or_inconsistent_intake_is_not_relabelled_missing(bad: object) -> None:
    with pytest.raises(
        VaultUnavailableError, match=r"^vault key intake derivation refused$"
    ) as caught:
        subject.derive_intake(cast("KeyIntake", bad))
    assert caught.value.__cause__ is caught.value.__context__ is None


def test_parser_roles_are_captured_before_the_first_derivation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    with VaultKey(_MASTER) as current, VaultKey(_NEXT) as next_key:
        intake = KeyIntake(current, next_key, ())
        native = subject.derive
        calls: list[VaultKey] = []

        def changed(key: VaultKey) -> subject.Subkeys:
            calls.append(key)
            object.__setattr__(intake, "next", None)
            object.__setattr__(intake, "problems", (IntakeProblem.KEY_MALFORMED,))
            return native(key)

        monkeypatch.setattr(subject, "derive", changed)
        result = subject.derive_intake(intake)
        assert calls == [current, next_key]
        assert result.current is not None
        assert result.next is not None
        assert result.next.key_id == native(next_key).key_id
        assert result.problems == ()


def test_foreign_derivation_failure_is_unavailable_without_master_or_text(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def failed(_key: VaultKey) -> subject.Subkeys:
        raise RuntimeError("PUBLIC synthetic foreign derivation canary")

    monkeypatch.setattr(subject, "derive", failed)
    with VaultKey(_MASTER) as master:
        with pytest.raises(VaultUnavailableError) as caught:
            subject.derive_intake(KeyIntake(master, None, ()))
        assert not master.is_wiped
    assert str(caught.value) == "vault key intake derivation refused"
    assert caught.value.__context__ is caught.value.__cause__ is None
    trace = caught.value.__traceback__
    while trace is not None:
        if trace.tb_frame.f_code.co_filename == subject.__file__:
            local = trace.tb_frame.f_locals
            assert "intake" not in local
            assert local["current"] is local["next_key"] is None
        trace = trace.tb_next


def test_single_file_crypto_placement_and_closed_core_imports() -> None:
    tree = ast.parse(Path(subject.__file__).read_text(encoding="utf-8"))
    from_imports = {node.module for node in ast.walk(tree) if isinstance(node, ast.ImportFrom)}
    assert from_imports == {
        "collections.abc",
        "dataclasses",
        "struct",
        "typing",
        "cryptography.exceptions",
        "cryptography.hazmat.primitives",
        "cryptography.hazmat.primitives.ciphers.aead",
        "cryptography.hazmat.primitives.kdf.hkdf",
        "trader.admin.vault.errors",
        "trader.admin.vault.secret",
        "trader.admin.vault.vault",
        "trader.admin.vault.vaultkey",
    }
    assert {
        alias.name
        for node in ast.walk(tree)
        if isinstance(node, ast.Import)
        for alias in node.names
    } == {"base64", "binascii", "json"}
    assert not any(
        isinstance(node, ast.Attribute)
        and node.attr
        in {"environ", "getenv", "read_bytes", "write_bytes", "time_ns", "render_text", "reveal"}
        for node in ast.walk(tree)
    )
    assert not any(
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id in {"open", "print", "eval", "exec", "__import__"}
        for node in ast.walk(tree)
    )
    package = Path(subject.__file__).parent
    importers = set()
    for source in package.glob("*.py"):
        module = ast.parse(source.read_text(encoding="utf-8"))
        for node in ast.walk(module):
            if (
                isinstance(node, ast.ImportFrom)
                and node.module
                and (
                    node.module.startswith("cryptography.hazmat.primitives.ciphers")
                    or node.module.startswith("cryptography.hazmat.primitives.kdf")
                )
            ):
                importers.add(source.name)
    assert importers == {"fileformat.py"}
