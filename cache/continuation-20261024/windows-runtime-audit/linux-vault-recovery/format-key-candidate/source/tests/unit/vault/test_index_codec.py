"""New schema-only codec checks; public zero/arithmetic fixtures, no foundation rerun.

Literal goldens are written independently. Larger size-oracles construct JSON
using standard-library functions, never candidate constants/size/encode helpers.
These records deliberately carry arbitrary ciphertext: this is no AEAD test.
"""

import ast
import base64
import copy
import json
import pickle
import traceback
from dataclasses import FrozenInstanceError, fields
from pathlib import Path
from typing import Any, cast

import pytest

from trader.admin.vault import fileformat as subject
from trader.admin.vault.errors import InvalidNameError, VaultFileCorruptError, VaultUnavailableError

EMPTY = b'{"entries":[],"namespace":"trader","schema":1}'
LITERAL = (
    b'{"entries":[{"created_utc_ns":0,"name":"alpha","nonce":"AAAAAAAAAAAAAAAA",'
    b'"sealed":"-__-","updated_utc_ns":18446744073709551615}],"namespace":"trader","schema":1}'
)
PUBLIC_CANARY = "public codec canary"
U64_MAX = (1 << 64) - 1
JSON_BUDGET = (1 << 20) - 64 - 16


def record(name: str = "alpha", length: int = 3) -> subject._EntryRecord:
    return subject.make_record(name, bytes(12), bytes(length), created_utc_ns=0, updated_utc_ns=0)


def plain_record(name: str = "alpha", length: int = 3) -> dict[str, object]:
    return {
        "name": name,
        "created_utc_ns": 0,
        "updated_utc_ns": 0,
        "nonce": "A" * 16,
        "sealed": base64.urlsafe_b64encode(bytes(length)).rstrip(b"=").decode("ascii"),
    }


def plain_index(entries: list[dict[str, object]] | None = None) -> dict[str, object]:
    return {"schema": 1, "namespace": "trader", "entries": [] if entries is None else entries}


def raw(value: object) -> bytes:
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False
    ).encode("ascii")


def decode(data: object, expected: object = "trader") -> subject._VaultIndex:
    return subject.decode_index(cast("bytes", data), expected_namespace=cast("str", expected))


def assert_private(error: BaseException) -> None:
    assert error.__cause__ is error.__context__ is None
    rendered = "".join(traceback.format_exception(error))
    assert PUBLIC_CANARY not in rendered
    assert "foreign parser canary" not in rendered


def test_independent_literal_empty_and_binary_goldens() -> None:
    empty = subject.make_index("trader", ())
    assert subject.encode_index(empty) == EMPTY
    assert subject.encode_index(decode(EMPTY)) == EMPTY
    item = subject.make_record(
        "alpha", bytes(12), bytes([251, 255, 254]), created_utc_ns=0, updated_utc_ns=U64_MAX
    )
    assert subject.encode_index(subject.make_index("trader", (item,))) == LITERAL
    opened = decode(LITERAL)
    assert opened.namespace == "trader"
    assert len(opened.entries) == 1
    actual = opened.entries[0]
    assert type(actual) is subject._EntryRecord
    assert (actual.name, actual.created_utc_ns, actual.updated_utc_ns) == ("alpha", 0, U64_MAX)
    assert actual.nonce == bytes(12)
    assert actual.sealed == bytes([251, 255, 254])


@pytest.mark.parametrize("count", [0, 1, 512])
def test_name_sorted_tuple_and_entry_count_boundary(count: int) -> None:
    offered = tuple(record("a" + str(n).zfill(3), 0) for n in reversed(range(count)))
    index = subject.make_index("trader", offered)
    assert type(index.entries) is tuple
    assert [item.name for item in index.entries] == sorted(item.name for item in offered)
    assert subject.encode_index(decode(subject.encode_index(index))) == subject.encode_index(index)
    assert len(index.entries) == count


def test_513_entries_refuse_without_binary_encoding(monkeypatch: pytest.MonkeyPatch) -> None:
    offered = tuple(record("a" + str(n).zfill(3), 0) for n in range(513))
    calls: list[object] = []

    def forbidden(value: object) -> str:
        calls.append(value)
        pytest.fail("oversized entries reached binary encoding")

    monkeypatch.setattr(subject, "_b64_encode", forbidden)
    with pytest.raises(VaultUnavailableError):
        subject.make_index("trader", offered)
    assert calls == []
    with pytest.raises(VaultFileCorruptError):
        decode(raw(plain_index([plain_record("a" + str(n).zfill(3), 0) for n in range(513)])))


@pytest.mark.parametrize("same", [False, True])
def test_duplicate_name_refuses_even_identical_record(same: bool) -> None:
    one = record()
    two = one if same else record(length=0)
    with pytest.raises(VaultUnavailableError):
        subject.make_index("trader", (one, two))
    with pytest.raises(VaultFileCorruptError):
        decode(raw(plain_index([plain_record(), plain_record()])))


@pytest.mark.parametrize(
    ("created", "updated"), [(0, 0), (U64_MAX, U64_MAX), (U64_MAX, 0), (0, U64_MAX)]
)
def test_explicit_timestamp_endpoints_and_utc_backstep(created: int, updated: int) -> None:
    item = subject.make_record(
        "alpha", bytes(12), b"", created_utc_ns=created, updated_utc_ns=updated
    )
    output = decode(subject.encode_index(subject.make_index("trader", (item,))))
    assert output.entries[0].created_utc_ns == created
    assert output.entries[0].updated_utc_ns == updated


@pytest.mark.parametrize("field", ["created_utc_ns", "updated_utc_ns"])
@pytest.mark.parametrize("bad", [-1, 1 << 64, True, False, 1.0, "1", None])
def test_timestamp_native_domain(field: str, bad: object) -> None:
    offered = plain_record()
    offered[field] = bad
    with pytest.raises(VaultFileCorruptError):
        decode(raw(plain_index([offered])))
    args: dict[str, Any] = {"created_utc_ns": 0, "updated_utc_ns": 0}
    args[field] = bad
    with pytest.raises(VaultUnavailableError):
        subject.make_record("alpha", bytes(12), b"", **args)


@pytest.mark.parametrize("schema", [0, 2, True, False, "1", None, 1.0])
def test_schema_is_native_one_and_unknown_is_file_corrupt(schema: object) -> None:
    value = plain_index()
    value["schema"] = schema
    with pytest.raises(VaultFileCorruptError, match=r"^FILE_CORRUPT$"):
        decode(raw(value))


@pytest.mark.parametrize("where", ["top", "entry"])
@pytest.mark.parametrize("change", ["missing", "unknown"])
def test_closed_fields(where: str, change: str) -> None:
    entry = plain_record()
    value = plain_index([entry])
    node = value if where == "top" else entry
    if change == "missing":
        node.pop("schema" if where == "top" else "name")
    else:
        node[PUBLIC_CANARY] = PUBLIC_CANARY
    with pytest.raises(VaultFileCorruptError) as caught:
        decode(raw(value))
    assert_private(caught.value)


@pytest.mark.parametrize("where", ["top", "entry"])
def test_duplicate_keys_cannot_collapse_in_parser(where: str) -> None:
    value = (
        LITERAL.replace(b'"schema":1', b'"schema":1,"schema":1')
        if where == "top"
        else LITERAL.replace(b'"name":"alpha"', b'"name":"alpha","name":"alpha"')
    )
    with pytest.raises(VaultFileCorruptError):
        decode(value)


@pytest.mark.parametrize("bad", [None, False, 1, [], "public"])
def test_top_level_native_object_only(bad: object) -> None:
    with pytest.raises(VaultFileCorruptError):
        decode(raw(bad))


@pytest.mark.parametrize("bad", [None, False, 1, {}, "public"])
def test_entries_native_array_only(bad: object) -> None:
    value = plain_index()
    value["entries"] = bad
    with pytest.raises(VaultFileCorruptError):
        decode(raw(value))


@pytest.mark.parametrize("bad", [None, False, 1, [], "public"])
def test_entry_native_object_only(bad: object) -> None:
    value = plain_index()
    value["entries"] = [bad]
    with pytest.raises(VaultFileCorruptError):
        decode(raw(value))


@pytest.mark.parametrize("field", ["name", "namespace"])
@pytest.mark.parametrize("bad", [None, False, 13, "a", "Aname", "a\0b", "a-أ©", PUBLIC_CANARY])
def test_existing_ascii_patterns_and_no_echo(field: str, bad: object) -> None:
    item = plain_record()
    value = plain_index([item])
    (item if field == "name" else value)[field] = bad
    with pytest.raises(VaultFileCorruptError) as caught:
        decode(raw(value))
    assert_private(caught.value)


@pytest.mark.parametrize(
    ("namespace", "name"), [("abc", "ab"), ("a" * 64, "a" * 41), ("a.b-c_", "a_9")]
)
def test_existing_name_namespace_boundaries(namespace: str, name: str) -> None:
    value = subject.make_index(namespace, (record(name, 0),))
    assert (
        subject.decode_index(subject.encode_index(value), expected_namespace=namespace)
        .entries[0]
        .name
        == name
    )


@pytest.mark.parametrize(("namespace", "name"), [("a" * 65, "alpha"), ("trader", "a" * 42)])
def test_existing_name_namespace_one_over(namespace: str, name: str) -> None:
    with pytest.raises(VaultUnavailableError):
        subject.make_index(namespace, (record(name),))


@pytest.mark.parametrize("bad", [None, False, b"trader", "aa", "Aname", PUBLIC_CANARY])
def test_expected_namespace_is_mandatory_and_validated(bad: object) -> None:
    with pytest.raises(InvalidNameError, match=r"^vault namespace refused$") as caught:
        decode(EMPTY, bad)
    assert_private(caught.value)


def test_expected_namespace_mismatch_is_corrupt_and_not_key_routing() -> None:
    with pytest.raises(VaultFileCorruptError, match=r"^FILE_CORRUPT$"):
        decode(EMPTY, "another")
    with pytest.raises(TypeError):
        cast("Any", subject.decode_index)(EMPTY)


@pytest.mark.parametrize("field", ["nonce", "sealed"])
@pytest.mark.parametrize(
    "bad", [None, False, 5, [], "=", "+///", "/w", "_w=", "_x", "A", "AA A", "أ©"]
)
def test_binary_tokens_strict_url_unpadded_and_padbits(field: str, bad: object) -> None:
    item = plain_record()
    item[field] = bad
    with pytest.raises(VaultFileCorruptError):
        decode(raw(plain_index([item])))


def test_url_alphabet_and_all_small_sealed_remainders() -> None:
    for size in range(10):
        item = subject.make_record(
            "alpha", bytes(range(12)), bytes([255]) * size, created_utc_ns=0, updated_utc_ns=0
        )
        encoded = subject.encode_index(subject.make_index("trader", (item,)))
        opened = decode(encoded).entries[0]
        assert opened.nonce == bytes(range(12))
        assert opened.sealed == bytes([255]) * size
    assert b'"sealed":"_w"' in subject.encode_index(
        subject.make_index(
            "trader",
            (
                subject.make_record(
                    "alpha", bytes(12), bytes([255]), created_utc_ns=0, updated_utc_ns=0
                ),
            ),
        )
    )


@pytest.mark.parametrize("length", [0, 65552])
def test_sealed_structural_bounds_without_private_tag_claim(length: int) -> None:
    item = record(length=length)
    assert decode(subject.encode_index(subject.make_index("trader", (item,)))).entries[
        0
    ].sealed == bytes(length)


def test_one_over_sealed_decoded_size_and_encoded_length_before_allocation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    with pytest.raises(VaultUnavailableError):
        record(length=65553)
    item = plain_record(length=65553)
    encoded = raw(plain_index([item]))
    assert len(cast("str", item["sealed"])) == 87404
    original = base64.b64decode
    lengths: list[int] = []

    def watch(value: str, **kwargs: Any) -> bytes:
        lengths.append(len(value))
        return original(value, **kwargs)

    monkeypatch.setattr(base64, "b64decode", watch)
    with pytest.raises(VaultFileCorruptError):
        decode(encoded)
    assert lengths == [16]  # Only bounded nonce, never oversized sealed payload.


@pytest.mark.parametrize("length", [0, 11, 13])
def test_nonce_decoded_size(length: int) -> None:
    with pytest.raises(VaultUnavailableError):
        subject.make_record("alpha", bytes(length), b"", created_utc_ns=0, updated_utc_ns=0)
    item = plain_record()
    item["nonce"] = base64.urlsafe_b64encode(bytes(length)).rstrip(b"=").decode("ascii")
    with pytest.raises(VaultFileCorruptError):
        decode(raw(plain_index([item])))


def boundary_records(last_size: int) -> tuple[subject._EntryRecord, ...]:
    return tuple(record("a" + str(n).zfill(2), 65552 if n < 11 else last_size) for n in range(12))


def test_exact_physical_budget_matches_independent_serialization() -> None:
    # Public stdlib construction selected64435; actual independent serialized
    # bytecount below is the oracle, not candidate's private size arithmetic.
    expected = raw(
        plain_index(
            [plain_record("a" + str(n).zfill(2), 65552 if n < 11 else 64435) for n in range(12)]
        )
    )
    assert len(expected) == JSON_BUDGET
    actual = subject.encode_index(subject.make_index("trader", boundary_records(64435)))
    assert actual == expected
    assert len(decode(actual).entries) == 12


@pytest.mark.parametrize("shape", ["one-over", "512-max"])
def test_exact_overbudget_rejected_before_any_base64_or_json_output(
    monkeypatch: pytest.MonkeyPatch, shape: str
) -> None:
    if shape == "one-over":
        entries = boundary_records(64436)
        independent = raw(
            plain_index(
                [plain_record("a" + str(n).zfill(2), 65552 if n < 11 else 64436) for n in range(12)]
            )
        )
        assert len(independent) == JSON_BUDGET + 1
    else:
        shared = bytes(65552)
        entries = tuple(
            subject.make_record(
                "a" + str(n).zfill(3), bytes(12), shared, created_utc_ns=0, updated_utc_ns=0
            )
            for n in range(512)
        )
    index = subject.make_index("trader", entries)
    calls: list[str] = []

    def forbidden(*_args: Any, **_kwargs: Any) -> Any:
        calls.append("allocation")
        pytest.fail("oversized index allocated a binary or JSON representation")

    monkeypatch.setattr(base64, "urlsafe_b64encode", forbidden)
    monkeypatch.setattr(json, "dumps", forbidden)
    with pytest.raises(VaultUnavailableError):
        subject.encode_index(index)
    assert calls == []


@pytest.mark.parametrize("shape", ["bytes", "depth4", "very-deep"])
def test_input_byte_and_graph_depth_caps_precede_json_parser(
    monkeypatch: pytest.MonkeyPatch, shape: str
) -> None:
    value = (
        b" " * (JSON_BUDGET + 1)
        if shape == "bytes"
        else (
            b'{"entries":[{}],"namespace":"trader","schema":1,"extra":{}}'
            if shape == "depth4"
            else b"[" * 10000 + b"]" * 10000
        )
    )
    if shape == "depth4":
        value = b'{"entries":[{"name":[]}],"namespace":"trader","schema":1}'
    calls: list[object] = []

    def forbidden(*args: Any, **_kwargs: Any) -> Any:
        calls.append(args)
        pytest.fail("input cap/depth preflight did not precede parser")

    monkeypatch.setattr(json, "loads", forbidden)
    with pytest.raises(VaultFileCorruptError):
        decode(value)
    assert calls == []


@pytest.mark.parametrize(
    ("text", "allowed"),
    [
        ('"[[{{', False),
        ('"\\"[[{{"', True),
        ('{"x":"[]{}\\""}', True),
        ('{"x":[{}]}', True),
        ('{"x":[{"x":[]}]}', False),
        ("}{", False),
    ],
)
def test_depth_scan_quotes_backslashes_and_graph(text: str, allowed: bool) -> None:
    assert subject._depth_ok(text) is allowed


@pytest.mark.parametrize(
    "bad",
    [b"", b"{", b'"unterminated', b"{}{}", b"[}", b"\xef\xbb\xbf" + EMPTY, b"\xff", b'"\xc3\xa9"'],
)
def test_bad_json_encoding_safely_refuses(bad: bytes) -> None:
    with pytest.raises(VaultFileCorruptError) as caught:
        decode(bad)
    assert_private(caught.value)


@pytest.mark.parametrize(
    "token",
    [
        b"NaN",
        b"Infinity",
        b"-Infinity",
        b"1.0",
        b"1e0",
        b"-1",
        b"-0",
        b"18446744073709551616",
        b"9" * 10000,
    ],
)
def test_forbidden_numeric_spellings_and_bounded_integer_hook(token: bytes) -> None:
    with pytest.raises(VaultFileCorruptError):
        decode(EMPTY.replace(b'"schema":1', b'"schema":' + token))


@pytest.mark.parametrize(
    "changed",
    [
        b" " + EMPTY,
        EMPTY + b"\n",
        EMPTY.replace(b":", b": "),
        EMPTY.replace(b'"trader"', b'"tr\\u0061der"'),
        b'{"schema":1,"entries":[],"namespace":"trader"}',
    ],
)
def test_noncanonical_bytes_never_silently_normalized(changed: bytes) -> None:
    with pytest.raises(VaultFileCorruptError):
        decode(changed)


def test_unsorted_entry_array_is_not_canonical() -> None:
    data = raw(plain_index([plain_record("beta"), plain_record("alpha")]))
    with pytest.raises(VaultFileCorruptError):
        decode(data)


def test_native_guards_before_any_overridden_protocol() -> None:
    calls: list[str] = []

    class Text(str):
        __slots__ = ()

        def __len__(self) -> int:
            calls.append("textlen")
            return 3

        def encode(self, encoding: str = "utf-8", errors: str = "strict") -> bytes:
            calls.append(encoding + errors)
            return b""

    class Blob(bytes):
        def __len__(self) -> int:
            calls.append("bloblen")
            return 12

    class Entries(tuple[Any, ...]):
        __slots__ = ()

        def __len__(self) -> int:
            calls.append("tuplelen")
            return 1

    with pytest.raises(VaultUnavailableError):
        subject.make_record(Text("alpha"), bytes(12), b"", created_utc_ns=0, updated_utc_ns=0)
    with pytest.raises(VaultUnavailableError):
        subject.make_record("alpha", Blob(bytes(64)), b"", created_utc_ns=0, updated_utc_ns=0)
    with pytest.raises(VaultUnavailableError):
        subject.make_record(
            "alpha", bytes(12), Blob(bytes(65553)), created_utc_ns=0, updated_utc_ns=0
        )
    with pytest.raises(VaultUnavailableError):
        subject.make_index(Text("trader"), ())
    with pytest.raises(VaultUnavailableError):
        subject.make_index("trader", Entries())
    with pytest.raises(VaultFileCorruptError):
        decode(Blob(EMPTY))
    with pytest.raises(InvalidNameError):
        decode(EMPTY, Text("trader"))
    assert calls == []


@pytest.mark.parametrize(
    ("field", "bad"),
    [
        ("name", PUBLIC_CANARY),
        ("nonce", bytearray(12)),
        ("sealed", bytes(65553)),
        ("created_utc_ns", True),
        ("updated_utc_ns", -1),
    ],
)
def test_encode_revalidates_tampered_frozen_record(field: str, bad: object) -> None:
    item = record()
    index = subject.make_index("trader", (item,))
    object.__setattr__(index.entries[0], field, bad)
    with pytest.raises(VaultUnavailableError):
        subject.encode_index(index)


@pytest.mark.parametrize(
    ("field", "bad"), [("namespace", PUBLIC_CANARY), ("entries", []), ("entries", (object(),))]
)
def test_encode_revalidates_tampered_frozen_index(field: str, bad: object) -> None:
    index = subject.make_index("trader", ())
    object.__setattr__(index, field, bad)
    with pytest.raises(VaultUnavailableError):
        subject.encode_index(index)


def test_make_index_snapshots_original_records() -> None:
    item = record()
    index = subject.make_index("trader", (item,))
    assert index.entries[0] is not item
    object.__setattr__(item, "name", PUBLIC_CANARY)
    assert index.entries[0].name == "alpha"
    assert decode(subject.encode_index(index)).entries[0].name == "alpha"


@pytest.mark.parametrize("owner", ["record", "index"])
def test_private_models_strict_frozen_slots_redacted_no_copy_or_pickle(owner: str) -> None:
    value = record() if owner == "record" else subject.make_index("trader", ())
    assert repr(value) == str(value) == format(value, "all") == "***"
    assert not hasattr(value, "__dict__")
    with pytest.raises(FrozenInstanceError):
        setattr(value, fields(value)[0].name, PUBLIC_CANARY)
    for operation in (copy.copy, copy.deepcopy, pickle.dumps):
        with pytest.raises(TypeError, match="cannot be pickled or copied"):
            operation(value)
    if owner == "record":
        assert [field.name for field in fields(value)] == [
            "name",
            "created_utc_ns",
            "updated_utc_ns",
            "nonce",
            "sealed",
        ]
    else:
        assert [field.name for field in fields(value)] == ["namespace", "entries"]


@pytest.mark.parametrize("operation", ["record", "index", "encode", "decode", "namespace"])
def test_fixed_refusal_own_frames_drop_sensitive_locals(operation: str) -> None:
    expected: type[Exception] = VaultUnavailableError
    if operation == "decode":
        expected = VaultFileCorruptError
    elif operation == "namespace":
        expected = InvalidNameError

    def invoke() -> object:
        if operation == "record":
            return subject.make_record(
                PUBLIC_CANARY, bytes(12), b"", created_utc_ns=0, updated_utc_ns=0
            )
        if operation == "index":
            return subject.make_index(PUBLIC_CANARY, ())
        if operation == "encode":
            return subject.encode_index(cast("Any", PUBLIC_CANARY))
        return decode(
            PUBLIC_CANARY.encode(), PUBLIC_CANARY if operation == "namespace" else "trader"
        )

    with pytest.raises(expected) as caught:
        invoke()
    trace = caught.value.__traceback__
    own = []
    while trace is not None:
        frame = trace.tb_frame
        if frame.f_code.co_filename == subject.__file__:
            own.append(frame.f_code.co_name)
            local = frame.f_locals
            assert not set(local) & {
                "data",
                "expected_namespace",
                "namespace",
                "entries",
                "index",
                "name",
                "nonce",
                "sealed",
                "created_utc_ns",
                "updated_utc_ns",
            }
            assert all(value is None or type(value) is bool for value in local.values())
        trace = trace.tb_next
    assert len(own) == 2
    assert_private(caught.value)


@pytest.mark.parametrize("hook", ["int", "float", "pairs"])
def test_closed_parser_hook_refusal_drops_own_payloads(hook: str) -> None:
    def invoke() -> object:
        if hook == "int":
            return subject._json_integer(PUBLIC_CANARY)
        if hook == "float":
            return subject._no_number(PUBLIC_CANARY)
        return subject._unique_pairs(
            [(PUBLIC_CANARY, PUBLIC_CANARY), (PUBLIC_CANARY, PUBLIC_CANARY)]
        )

    with pytest.raises(subject._CodecRefusalError) as caught:
        invoke()
    trace = caught.value.__traceback__
    while trace is not None:
        if trace.tb_frame.f_code.co_filename == subject.__file__:
            assert not set(trace.tb_frame.f_locals) & {"token", "pairs", "result"}
        trace = trace.tb_next
    assert_private(caught.value)


@pytest.mark.parametrize("where", ["parser", "base64", "serializer"])
def test_foreign_errors_never_escape_text_context_or_own_raw_refs(
    monkeypatch: pytest.MonkeyPatch, where: str
) -> None:
    offered = subject.make_index("trader", (record(),))

    def refuse(*_args: Any, **_kwargs: Any) -> Any:
        raise RuntimeError("foreign parser canary")

    if where == "parser":
        monkeypatch.setattr(json, "loads", refuse)
    elif where == "base64":
        monkeypatch.setattr(base64, "b64decode", refuse)
    else:
        monkeypatch.setattr(json, "dumps", refuse)

    def invoke() -> object:
        return subject.encode_index(offered) if where == "serializer" else decode(LITERAL)

    with pytest.raises(
        VaultUnavailableError if where == "serializer" else VaultFileCorruptError
    ) as caught:
        invoke()
    assert_private(caught.value)
    trace = caught.value.__traceback__
    while trace is not None:
        frame = trace.tb_frame
        if frame.f_code.co_filename == subject.__file__:
            assert not set(frame.f_locals) & {"data", "index", "expected_namespace"}
            assert all(
                value is None or type(value) in {bool, int} for value in frame.f_locals.values()
            )
        trace = trace.tb_next


def test_only_four_functions_and_no_crypto_secret_io_clock_wire_registry() -> None:
    source = ast.parse(Path(subject.__file__).read_text(encoding="utf-8"))
    function_names = [
        "_CodecRefusalError",
        "_EntryRecord",
        "_Redacted",
        "_VaultIndex",
        "_b64_encode",
        "_b64_size",
        "_bad_namespace",
        "_binary",
        "_canonical_size",
        "_capture_index",
        "_capture_record",
        "_corrupt",
        "_depth_ok",
        "_entry_from_plain",
        "_entry_name",
        "_from_plain",
        "_json_integer",
        "_namespace",
        "_no_number",
        "_operation_refusal",
        "_plain_index",
        "_record_fields",
        "_records",
        "_uint64",
        "_unique_pairs",
        "decode_index",
        "encode_index",
        "make_index",
        "make_record",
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
    public = {
        node.name
        for node in tree.body
        if isinstance(node, ast.FunctionDef) and not node.name.startswith("_")
    }
    assert public == {"make_record", "make_index", "encode_index", "decode_index"}
    names = {node.id for node in ast.walk(tree) if isinstance(node, ast.Name)}
    assert not names & {
        "Secret",
        "AESGCM",
        "HKDF",
        "open_value",
        "seal_value",
        "open_payload",
        "seal_payload",
        "open",
        "print",
        "eval",
        "exec",
        "getattr",
        "asdict",
        "time",
        "os",
        "RECORD_TYPES",
    }
