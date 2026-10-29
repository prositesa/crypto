"""Only new composition duties; public deterministic fixtures, no old suite rerun.

The filegolden uses independentHMAC/manualheader/literalJSON with the same pinned
AES backend. Protocol spies/failures are explicitly unit-only, not crypto proof.
"""

import ast
import traceback
from collections.abc import Callable
from pathlib import Path
from typing import Any, cast

import pytest

from trader.admin.vault import fileformat as codec
from trader.admin.vault import fileformat as entry
from trader.admin.vault import fileformat as envelope
from trader.admin.vault import fileformat as subject
from trader.admin.vault.errors import (
    InvalidNameError,
    SecretTooLargeError,
    SecretWipedError,
    VaultFileCorruptError,
    VaultFormatError,
    VaultKeyMissingError,
    VaultKeyWrongError,
    VaultUnavailableError,
)
from trader.admin.vault.fileformat import Subkeys, derive
from trader.admin.vault.secret import Secret
from trader.admin.vault.vaultkey import VaultKey

PUBLIC = b"public composition canary"
NONCE = bytes(range(12))
MAX_U64 = (1 << 64) - 1
EMPTY = b'{"entries":[],"namespace":"trader","schema":1}'
GOLDEN = bytes.fromhex(
    "54 52 44 56 41 55 4c 54 00 01 00 01 00 01 00 00 db cc f2 d6 00 e4 c0 4f "
    "13 31 7f 73 4c 82 57 56 00 00 00 00 00 00 00 07 00 00 00 00 00 00 00 0b "
    "00 01 02 03 04 05 06 07 08 09 0a 0b 00 00 00 3e ab a4 60 90 7e 1f 0c bb "
    "63 01 af c5 68 df da e8 92 b7 e5 a5 36 c7 07 f9 95 42 cf e5 d3 c8 31 48 "
    "6f 94 ca c1 5a a3 ad 5f 19 c4 b2 97 2e ca 66 4d 2b 1e f4 a1 45 b9 b8 9f "
    "b0 29 26 3f ff a0"
)


def keys(offset: int = 0) -> Subkeys:
    with VaultKey(bytes((n + offset) % 256 for n in range(32))) as master:
        return derive(master)


def nonce(size: int) -> bytes:
    assert size == 12
    return NONCE


def empty() -> codec._VaultIndex:
    return codec.make_index("trader", ())


def seal_file(
    owner: Subkeys, index: codec._VaultIndex | None = None, source: Callable[[int], bytes] = nonce
) -> bytes:
    return subject.seal_index_file(
        owner, empty() if index is None else index, 7, 11, source, expected_namespace="trader"
    )


def seal_record(
    owner: Subkeys, value: Secret | None = None, source: Callable[[int], bytes] = nonce
) -> codec._EntryRecord:
    return subject.seal_entry_record(
        owner,
        "trader",
        "alpha",
        Secret(PUBLIC) if value is None else value,
        source,
        created_utc_ns=MAX_U64,
        updated_utc_ns=0,
    )


def contents(value: Secret) -> bytes:
    with value.view() as window:
        return bytes(window)


def assert_private(error: BaseException) -> None:
    assert error.__context__ is error.__cause__ is None
    assert PUBLIC.decode() not in "".join(traceback.format_exception(error))
    assert "foreign wrapper canary" not in "".join(traceback.format_exception(error))
    trace = error.__traceback__
    own = []
    while trace is not None:
        frame = trace.tb_frame
        if frame.f_code.co_filename == subject.__file__:
            own.append(frame.f_code.co_name)
            local = frame.f_locals
            for parameter in {
                "subkeys",
                "data",
                "candidates",
                "expected_namespace",
                "index",
                "namespace",
                "name",
                "value",
                "nonce_source",
                "generation",
                "written_utc_ns",
                "created_utc_ns",
                "updated_utc_ns",
                "record",
                "error",
            } & set(local):
                assert local[parameter] is None
            for held in {
                "result",
                "held_keys",
                "held_index",
                "payload",
                "header",
                "selected",
                "fields",
                "sealed",
            } & set(local):
                assert local[held] is None
            if "reason" in local:
                assert local["reason"] in {
                    "UNAVAILABLE",
                    "NAME",
                    "SIZE",
                    "WIPED",
                    "CORRUPT",
                    "FORMAT",
                    "MISSING",
                    "WRONG",
                }
        trace = trace.tb_next
    assert len(own) == 2
    assert own[-1] == "_refuse"


def test_independent_literal_file_golden_and_selected_key_identity() -> None:
    owner = keys()
    actual = seal_file(owner)
    assert actual == GOLDEN
    assert len(actual) == 126
    header, index, selected = subject.open_index_file(
        GOLDEN, (keys(1), owner), expected_namespace="trader"
    )
    assert selected is owner
    assert (header.generation, header.written_utc_ns, header.body_len) == (7, 11, 62)
    assert index.namespace == "trader"
    assert index.entries == ()
    assert codec.encode_index(index) == EMPTY


def test_full_index_and_explicit_entry_record_roundtrip() -> None:
    owner = keys()
    original = Secret(PUBLIC)
    item = seal_record(owner, original)
    assert item.name == "alpha"
    assert (item.created_utc_ns, item.updated_utc_ns) == (MAX_U64, 0)
    data = seal_file(owner, codec.make_index("trader", (item,)))
    _header, index, selected = subject.open_index_file(data, (owner,), expected_namespace="trader")
    opened = subject.open_entry_record(selected, "trader", index.entries[0])
    assert type(opened) is Secret
    assert opened is not original
    assert contents(opened) == contents(original) == PUBLIC
    opened.wipe()
    assert not original.is_wiped


def test_file_seal_order_snapshot_then_single_envelope_nonce(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    owner = keys()
    original = empty()
    calls: list[str] = []
    encode, seal = codec.encode_index, envelope.seal_payload

    def encoded(index: codec._VaultIndex) -> bytes:
        assert index is not original
        calls.append("encode")
        return encode(index)

    def sealed(
        held: Subkeys, payload: bytes, generation: int, written: int, source: Callable[[int], bytes]
    ) -> bytes:
        assert held is not owner
        assert held.key_id == owner.key_id
        assert payload == EMPTY
        calls.append("envelope")
        return seal(held, payload, generation, written, source)

    def selected(size: int) -> bytes:
        calls.append("nonce")
        assert size == 12
        return NONCE

    monkeypatch.setattr(codec, "encode_index", encoded)
    monkeypatch.setattr(envelope, "seal_payload", sealed)
    assert seal_file(owner, original, selected) == GOLDEN
    assert calls == ["encode", "envelope", "nonce"]


def test_file_nonce_cannot_donate_keys_or_mutate_selected_index(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    owner = keys()
    original = Subkeys(owner.key_id, owner.index, owner.entry)
    index = empty()
    calls: list[bytes] = []
    nonce_calls: list[int] = []

    class Donor:
        def encrypt(self, n: bytes, payload: bytes, aad: bytes) -> bytes:
            calls.append(payload)
            return original.index.encrypt(n, payload, aad)

    def changed(size: int) -> bytes:
        nonce_calls.append(size)
        object.__setattr__(owner, "key_id", bytes([81]) * 16)
        object.__setattr__(owner, "index", Donor())
        object.__setattr__(index, "namespace", "other")
        object.__setattr__(index, "entries", (object(),))
        return NONCE

    # No parser/model reconstruction is allowed after the external callback.
    encode = codec.encode_index
    encode_calls: list[bool] = []

    def once(value: codec._VaultIndex) -> bytes:
        encode_calls.append(True)
        assert not nonce_calls
        return encode(value)

    monkeypatch.setattr(codec, "encode_index", once)
    actual = seal_file(owner, index, changed)
    assert actual == GOLDEN
    assert nonce_calls == [12]
    assert calls == []
    assert encode_calls == [True]
    monkeypatch.setattr(codec, "encode_index", encode)
    assert (
        subject.open_index_file(actual, (original,), expected_namespace="trader")[1].namespace
        == "trader"
    )


def test_entry_callback_wipes_caller_without_donating_or_extra_snapshot(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    owner = keys()
    original = Subkeys(owner.key_id, owner.index, owner.entry)
    value = Secret(PUBLIC)
    held: list[bytearray] = []
    donated: list[bytes] = []
    sizes: list[int] = []
    snapshot = entry._snapshot

    def watch(secret: Secret) -> bytearray:
        buffer = snapshot(secret)
        held.append(buffer)
        return buffer

    class Donor:
        def encrypt(self, n: bytes, plain: bytearray, aad: bytes) -> bytes:
            donated.append(bytes(plain))
            return original.entry.encrypt(n, plain, aad)

    def changed(size: int) -> bytes:
        sizes.append(size)
        assert held == [bytearray(PUBLIC)]
        value.wipe()
        object.__setattr__(owner, "key_id", bytes([81]) * 16)
        object.__setattr__(owner, "entry", Donor())
        return NONCE

    monkeypatch.setattr(entry, "_snapshot", watch)
    item = seal_record(owner, value, changed)
    assert sizes == [12]
    assert donated == []
    assert len(held) == 1
    assert held[0] == bytearray(len(PUBLIC))
    assert value.is_wiped
    assert (item.created_utc_ns, item.updated_utc_ns) == (MAX_U64, 0)
    assert contents(subject.open_entry_record(original, "trader", item)) == PUBLIC


def test_index_open_calls_auth_before_decode_and_never_opens_private_value(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    owner = keys()
    data = seal_file(owner, codec.make_index("trader", (seal_record(owner),)))
    calls: list[str] = []
    opened, decoded = envelope.open_payload, codec.decode_index

    def auth(raw: bytes, candidates: tuple[Subkeys, ...]) -> tuple[Any, bytes, Subkeys]:
        calls.append("auth")
        return opened(raw, candidates)

    def decode(raw: bytes, *, expected_namespace: str) -> codec._VaultIndex:
        calls.append("decode")
        return decoded(raw, expected_namespace=expected_namespace)

    def forbidden(*_args: Any, **_kwargs: Any) -> Any:
        pytest.fail("index open touched private entry or Secret constructor")

    monkeypatch.setattr(envelope, "open_payload", auth)
    monkeypatch.setattr(codec, "decode_index", decode)
    monkeypatch.setattr(entry, "open_value", forbidden)
    monkeypatch.setattr(Secret, "__init__", forbidden)
    _header, index, selected = subject.open_index_file(data, (owner,), expected_namespace="trader")
    assert selected is owner
    assert [item.name for item in index.entries] == ["alpha"]
    assert calls == ["auth", "decode"]


@pytest.mark.parametrize(
    ("kind", "expected"),
    [
        ("short", VaultFileCorruptError),
        ("badlength-magic", VaultFileCorruptError),
        ("unknownmagic", VaultFormatError),
        ("empty", VaultKeyMissingError),
        ("wrong", VaultKeyWrongError),
        ("malformedkeys", VaultUnavailableError),
        ("badauth", VaultFileCorruptError),
    ],
)
def test_parser_key_auth_precede_even_invalid_namespace(
    monkeypatch: pytest.MonkeyPatch, kind: str, expected: type[Exception]
) -> None:
    owner = keys()
    data = GOLDEN
    offered: Any = (owner,)
    if kind == "short":
        data = b"x"
    elif kind == "badlength-magic":
        data = b"X" + GOLDEN[1:] + b"x"
    elif kind == "unknownmagic":
        data = b"X" + GOLDEN[1:]
    elif kind == "empty":
        offered = ()
    elif kind == "wrong":
        offered = (keys(1),)
    elif kind == "malformedkeys":
        offered = [owner]
    else:
        data = GOLDEN[:-1] + bytes([GOLDEN[-1] ^ 1])
    decode_calls: list[bool] = []

    def forbidden(*_args: Any, **_kwargs: Any) -> Any:
        decode_calls.append(True)
        pytest.fail("index parser called before envelope success")

    monkeypatch.setattr(codec, "decode_index", forbidden)
    with pytest.raises(expected) as caught:
        subject.open_index_file(data, offered, expected_namespace=cast("str", None))
    assert type(caught.value) is expected
    assert decode_calls == []
    assert_private(caught.value)


@pytest.mark.parametrize(
    ("expected_namespace", "expected"), [(None, InvalidNameError), ("other", VaultFileCorruptError)]
)
def test_expected_namespace_only_after_successful_auth(
    expected_namespace: object, expected: type[Exception]
) -> None:
    with pytest.raises(expected) as caught:
        subject.open_index_file(
            GOLDEN, (keys(),), expected_namespace=cast("str", expected_namespace)
        )
    assert_private(caught.value)


@pytest.mark.parametrize(
    "payload",
    [
        b"not JSON",
        EMPTY + b"\n",
        EMPTY.replace(b'"schema":1', b'"schema":2'),
        EMPTY.replace(b'"trader"', b'"other"'),
    ],
)
def test_authenticated_bad_index_is_corrupt_without_entry_open(
    monkeypatch: pytest.MonkeyPatch, payload: bytes
) -> None:
    owner = keys()
    data = envelope.seal_payload(owner, payload, 0, 0, nonce)

    def forbidden(*_args: Any, **_kwargs: Any) -> Any:
        pytest.fail("bad index attempted private entry open")

    monkeypatch.setattr(entry, "open_value", forbidden)
    with pytest.raises(VaultFileCorruptError) as caught:
        subject.open_index_file(data, (owner,), expected_namespace="trader")
    assert_private(caught.value)


@pytest.mark.parametrize("field", ["generation", "written", "created", "updated"])
@pytest.mark.parametrize("bad", [-1, 1 << 64, True, 1.0, "1", None])
def test_invalid_explicit_time_never_reaches_nonce_or_value_seal(
    monkeypatch: pytest.MonkeyPatch, field: str, bad: object
) -> None:
    calls: list[int] = []
    value_calls: list[bool] = []

    def selected(size: int) -> bytes:
        calls.append(size)
        return NONCE

    def forbidden(*_args: Any, **_kwargs: Any) -> Any:
        value_calls.append(True)
        pytest.fail("invalid metadata reached private value operation")

    if field in {"created", "updated"}:
        monkeypatch.setattr(entry, "seal_value", forbidden)
        args: dict[str, Any] = {"created_utc_ns": 0, "updated_utc_ns": 0}
        args["created_utc_ns" if field == "created" else "updated_utc_ns"] = bad

        def invoke() -> object:
            return subject.seal_entry_record(
                keys(), "trader", "alpha", Secret(PUBLIC), selected, **args
            )
    else:

        def invoke() -> object:
            return subject.seal_index_file(
                keys(),
                empty(),
                cast("int", bad) if field == "generation" else 0,
                cast("int", bad) if field == "written" else 0,
                selected,
                expected_namespace="trader",
            )

    with pytest.raises(VaultUnavailableError) as caught:
        invoke()
    assert calls == []
    assert value_calls == []
    assert_private(caught.value)


@pytest.mark.parametrize(("generation", "written"), [(0, 0), (MAX_U64, MAX_U64), (MAX_U64, 0)])
def test_file_u64_endpoints_without_clock_order(generation: int, written: int) -> None:
    owner = keys()
    data = subject.seal_index_file(
        owner, empty(), generation, written, nonce, expected_namespace="trader"
    )
    header = subject.open_index_file(data, (owner,), expected_namespace="trader")[0]
    assert (header.generation, header.written_utc_ns) == (generation, written)


@pytest.mark.parametrize(
    "kind",
    [
        "namespace-invalid",
        "namespace-mismatch",
        "index-tampered",
        "index-overbudget",
        "keys-invalid",
        "callback-invalid",
    ],
)
def test_file_validation_and_budget_refuse_before_nonce(kind: str) -> None:
    owner = keys()
    index = empty()
    expected: Any = "trader"
    callback: Any = nonce
    if kind == "namespace-invalid":
        expected = PUBLIC.decode()
    elif kind == "namespace-mismatch":
        expected = "other"
    elif kind == "index-tampered":
        object.__setattr__(index, "entries", [])
    elif kind == "index-overbudget":
        shared = bytes(65552)
        index = codec.make_index(
            "trader",
            tuple(
                codec.make_record(
                    "a" + str(n).zfill(3), bytes(12), shared, created_utc_ns=0, updated_utc_ns=0
                )
                for n in range(512)
            ),
        )
    elif kind == "keys-invalid":
        object.__setattr__(owner, "index", object())
    else:
        callback = None
    calls: list[int] = []

    def selected(size: int) -> bytes:
        calls.append(size)
        return NONCE

    def invoke() -> object:
        return subject.seal_index_file(
            owner,
            index,
            0,
            0,
            cast("Callable[[int], bytes]", selected if callback is not None else callback),
            expected_namespace=expected,
        )

    with pytest.raises(
        InvalidNameError if kind == "namespace-invalid" else VaultUnavailableError
    ) as caught:
        invoke()
    assert calls == []
    assert_private(caught.value)


@pytest.mark.parametrize(
    ("kind", "expected"),
    [
        ("name", InvalidNameError),
        ("namespace", InvalidNameError),
        ("wiped", SecretWipedError),
        ("large", SecretTooLargeError),
        ("shape", VaultUnavailableError),
    ],
)
def test_entry_input_refusal_classes_and_no_nonce(kind: str, expected: type[Exception]) -> None:
    value: Any = Secret(bytes(65537) if kind == "large" else PUBLIC)
    name = PUBLIC.decode() if kind == "name" else "alpha"
    namespace = PUBLIC.decode() if kind == "namespace" else "trader"
    if kind == "wiped":
        value.wipe()
    if kind == "shape":
        value = PUBLIC
    calls: list[int] = []

    def selected(size: int) -> bytes:
        calls.append(size)
        return NONCE

    with pytest.raises(expected) as caught:
        subject.seal_entry_record(
            keys(), namespace, name, value, selected, created_utc_ns=0, updated_utc_ns=0
        )
    assert calls == []
    assert_private(caught.value)


@pytest.mark.parametrize(
    ("field", "bad"),
    [
        ("name", PUBLIC.decode()),
        ("created_utc_ns", True),
        ("updated_utc_ns", -1),
        ("nonce", b"x"),
        ("sealed", bytes(65553)),
    ],
)
def test_tampered_stored_record_corrupt_before_private_open(
    monkeypatch: pytest.MonkeyPatch, field: str, bad: object
) -> None:
    owner = keys()
    item = seal_record(owner)
    object.__setattr__(item, field, bad)
    calls: list[bool] = []

    def forbidden(*_args: Any, **_kwargs: Any) -> Any:
        calls.append(True)
        pytest.fail("malformed stored record reached private open")

    monkeypatch.setattr(entry, "open_value", forbidden)
    with pytest.raises(VaultFileCorruptError) as caught:
        subject.open_entry_record(owner, "trader", item)
    assert calls == []
    assert_private(caught.value)


@pytest.mark.parametrize("kind", ["namespace", "name", "key", "cipher"])
def test_private_auth_context_refusal_is_not_key_routing(kind: str) -> None:
    owner = keys()
    item = seal_record(owner)
    namespace = "other" if kind == "namespace" else "trader"
    if kind == "name":
        item = codec.make_record(
            "beta", item.nonce, item.sealed, created_utc_ns=0, updated_utc_ns=0
        )
    elif kind == "key":
        owner = keys(1)
    elif kind == "cipher":
        item = codec.make_record(
            item.name,
            item.nonce,
            item.sealed[:-1] + bytes([item.sealed[-1] ^ 1]),
            created_utc_ns=0,
            updated_utc_ns=0,
        )
    with pytest.raises(VaultFileCorruptError) as caught:
        subject.open_entry_record(owner, namespace, item)
    assert_private(caught.value)


ERRORS = (
    VaultFileCorruptError,
    VaultFormatError,
    VaultKeyMissingError,
    VaultKeyWrongError,
    InvalidNameError,
    SecretTooLargeError,
    SecretWipedError,
    VaultUnavailableError,
    RuntimeError,
)


@pytest.mark.parametrize(
    "stage",
    ["file-open", "decode", "value-seal", "value-open", "encode", "file-seal", "record-factory"],
)
@pytest.mark.parametrize("offered_error", ERRORS)
def test_stage_closed_error_table_and_wrapper_own_local_privacy(
    monkeypatch: pytest.MonkeyPatch, stage: str, offered_error: type[Exception]
) -> None:
    # Explicit protocol exception injection. Actual successful crypto paths are
    # proved separately; this is not native-AEAD acceptance evidence.
    owner = keys()
    item = seal_record(owner)
    where, attribute = {
        "file-open": (envelope, "open_payload"),
        "decode": (codec, "decode_index"),
        "value-seal": (entry, "seal_value"),
        "value-open": (entry, "open_value"),
        "encode": (codec, "encode_index"),
        "file-seal": (envelope, "seal_payload"),
        "record-factory": (codec, "make_record"),
    }[stage]
    allowed_by_stage: dict[str, set[type[Exception]]] = {
        "file-open": {
            VaultFileCorruptError,
            VaultFormatError,
            VaultKeyMissingError,
            VaultKeyWrongError,
            VaultUnavailableError,
        },
        "decode": {VaultFileCorruptError, InvalidNameError, VaultUnavailableError},
        "value-seal": {SecretTooLargeError, SecretWipedError, VaultUnavailableError},
        "value-open": {VaultFileCorruptError, VaultUnavailableError},
    }
    allowed = allowed_by_stage.get(stage, {VaultUnavailableError})
    expected = offered_error if offered_error in allowed else VaultUnavailableError

    def fail(*_args: Any, **_kwargs: Any) -> Any:
        if offered_error in {
            VaultFileCorruptError,
            VaultFormatError,
            VaultKeyMissingError,
            VaultKeyWrongError,
        }:
            raise offered_error
        raise offered_error("foreign wrapper canary")

    def invoke() -> object:
        if stage in {"file-open", "decode"}:
            return subject.open_index_file(GOLDEN, (owner,), expected_namespace="trader")
        if stage in {"value-seal", "record-factory"}:
            return seal_record(owner)
        if stage == "value-open":
            return subject.open_entry_record(owner, "trader", item)
        return seal_file(owner)

    monkeypatch.setattr(where, attribute, fail)
    with pytest.raises(expected) as caught:
        invoke()
    assert type(caught.value) is expected
    assert_private(caught.value)


@pytest.mark.parametrize("wrapper", ["file", "record"])
def test_callback_foreign_reason_cannot_impersonate_header_failure(wrapper: str) -> None:
    calls: list[int] = []

    def fail(size: int) -> bytes:
        calls.append(size)
        raise VaultKeyMissingError

    def invoke() -> object:
        return (
            seal_file(keys(), source=fail)
            if wrapper == "file"
            else seal_record(keys(), source=fail)
        )

    with pytest.raises(VaultUnavailableError) as caught:
        invoke()
    assert type(caught.value) is VaultUnavailableError
    assert calls == [12]
    assert_private(caught.value)


def test_native_inputs_refuse_donated_protocols_before_nonce() -> None:
    calls: list[str] = []

    class Text(str):
        __slots__ = ()

        def __len__(self) -> int:
            calls.append("length")
            return 6

    class Number(int):
        def __le__(self, other: object) -> bool:
            calls.append("comparison")
            return True

    with pytest.raises(InvalidNameError):
        subject.seal_index_file(keys(), empty(), 0, 0, nonce, expected_namespace=Text("trader"))
    with pytest.raises(VaultUnavailableError):
        subject.seal_entry_record(
            keys(),
            "trader",
            "alpha",
            Secret(PUBLIC),
            nonce,
            created_utc_ns=Number(0),
            updated_utc_ns=0,
        )
    assert calls == []


def test_only_four_wrappers_no_crypto_io_clock_plaintext_copy_or_consume() -> None:
    source = ast.parse(Path(subject.__file__).read_text(encoding="utf-8"))
    function_names = [
        "_failure",
        "_held_index",
        "_held_keys",
        "_name_refusal",
        "_refuse",
        "open_entry_record",
        "open_index_file",
        "seal_entry_record",
        "seal_index_file",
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
    assert {
        node.name
        for node in tree.body
        if isinstance(node, ast.FunctionDef) and not node.name.startswith("_")
    } == {"seal_index_file", "open_index_file", "seal_entry_record", "open_entry_record"}
    assert not any(
        isinstance(node, ast.Attribute)
        and node.attr in {"reveal", "wipe", "view", "encrypt", "decrypt"}
        for node in ast.walk(tree)
    )
    assert not any(
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id in {"Secret", "bytearray", "AESGCM", "HKDF", "open", "print"}
        for node in ast.walk(tree)
    )
