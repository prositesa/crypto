"""The canary's schema and its strict answer check (brain plan task B6, P78-2 design task T4).

The schema id is the existing wire id ``brain.canary.v1``, never a role answer's
``OutputSchemaId``; its canonical bytes equal the golden file and its pinned SHA-256; it stays in
the portable subset. ``parse_canary`` passes exactly ``{"ok": true, "echo": "<nonce>"}`` and
refuses an extra field, ``ok`` other than the JSON ``true`` (``1`` included) and any other echo:
the three checks reviewer rv23 found unpinned in core's ad-hoc canary check.
"""

import hashlib
import json
from typing import Final

import pytest
from pydantic import TypeAdapter

from tests.unit.brain.test_outputs import DATA, PORTABLE_KEYWORDS
from trader_domain.brain_canary import (
    CANARY_FIELDS,
    CANARY_NONCE_MAX_CHARS,
    CANARY_SCHEMA,
    CANARY_SCHEMA_ID,
    CanaryFault,
    canary_schema_bytes,
    parse_canary,
)
from trader_domain.brain_outputs import OutputSchemaId, schema_bytes
from trader_domain.brain_wire import SchemaId

GOLDEN_TEXT: Final = (
    '{"additionalProperties":false,'
    '"description":"The canary: ok is true and echo is the nonce of the request, nothing else.",'
    '"properties":{"echo":{"maxLength":64,"type":"string"},'
    '"ok":{"enum":[true],"type":"boolean"}},'
    '"required":["ok","echo"],"title":"brain.canary.v1","type":"object"}'
)
GOLDEN_SHA256: Final = "fe95de02a39668c627a5e02221d713821ca36db4be9ff2963253607a9b571930"
NONCE: Final = "c4n4ry-7f3a9e"


def test_the_canary_keeps_the_existing_wire_id_and_is_no_role_answer() -> None:
    assert CANARY_SCHEMA_ID == "brain.canary.v1"
    assert TypeAdapter(SchemaId).validate_python(CANARY_SCHEMA_ID) == CANARY_SCHEMA_ID
    assert CANARY_SCHEMA_ID not in {schema.value for schema in OutputSchemaId}
    with pytest.raises(ValueError, match=r"brain\.canary\.v1"):
        schema_bytes(CANARY_SCHEMA_ID)


def test_the_schema_bytes_equal_the_golden_file_and_digest() -> None:
    data = canary_schema_bytes()
    assert data == GOLDEN_TEXT.encode("ascii")
    assert data == (DATA / f"{CANARY_SCHEMA_ID}.schema.json").read_bytes()
    assert hashlib.sha256(data).hexdigest() == GOLDEN_SHA256
    assert json.loads(data)["title"] == CANARY_SCHEMA_ID


def test_the_schema_is_closed_portable_and_names_exactly_ok_and_echo() -> None:
    schema = json.loads(canary_schema_bytes())
    assert set(schema) <= PORTABLE_KEYWORDS
    assert schema["type"] == "object"
    assert schema["additionalProperties"] is False
    assert sorted(schema["required"]) == sorted(schema["properties"]) == sorted(CANARY_FIELDS)
    assert schema["properties"]["ok"] == {"enum": [True], "type": "boolean"}
    assert schema["properties"]["echo"] == {"maxLength": CANARY_NONCE_MAX_CHARS, "type": "string"}
    for field in schema["properties"].values():
        assert set(field) <= PORTABLE_KEYWORDS


def test_the_schema_cannot_be_changed_in_place() -> None:
    with pytest.raises(TypeError):
        CANARY_SCHEMA["title"] = "other"  # type: ignore[index]


@pytest.mark.parametrize(
    "text",
    [
        '{"ok":true,"echo":"c4n4ry-7f3a9e"}',
        '{"echo": "c4n4ry-7f3a9e", "ok": true}',
        '\n  {\n "ok": true,\n "echo": "c4n4ry-7f3a9e"\n}\n',
    ],
)
def test_the_exact_answer_passes(text: str) -> None:
    assert parse_canary(text, NONCE) is None


@pytest.mark.parametrize(
    ("text", "fault"),
    [
        ('{"ok":true,"echo":"c4n4ry-7f3a9e","extra":1}', CanaryFault.FIELDS),
        ('{"ok":true,"echo":"c4n4ry-7f3a9e","note":"fine"}', CanaryFault.FIELDS),
        ('{"ok":true}', CanaryFault.FIELDS),
        ('{"echo":"c4n4ry-7f3a9e"}', CanaryFault.FIELDS),
        ("{}", CanaryFault.FIELDS),
        ('{"ok":1,"echo":"c4n4ry-7f3a9e"}', CanaryFault.OK_NOT_TRUE),
        ('{"ok":"true","echo":"c4n4ry-7f3a9e"}', CanaryFault.OK_NOT_TRUE),
        ('{"ok":false,"echo":"c4n4ry-7f3a9e"}', CanaryFault.OK_NOT_TRUE),
        ('{"ok":null,"echo":"c4n4ry-7f3a9e"}', CanaryFault.OK_NOT_TRUE),
        ('{"ok":true,"echo":"other-nonce"}', CanaryFault.ECHO_MISMATCH),
        ('{"ok":true,"echo":"C4N4RY-7F3A9E"}', CanaryFault.ECHO_MISMATCH),
        ('{"ok":true,"echo":"c4n4ry-7f3a9e "}', CanaryFault.ECHO_MISMATCH),
        ('{"ok":true,"echo":""}', CanaryFault.ECHO_MISMATCH),
        ('{"ok":true,"echo":7}', CanaryFault.ECHO_MISMATCH),
        ('{"ok":true,"echo":["c4n4ry-7f3a9e"]}', CanaryFault.ECHO_MISMATCH),
        ('{"ok":true,"ok":true,"echo":"c4n4ry-7f3a9e"}', CanaryFault.NOT_JSON),
        ('{"ok":true,"echo":"c4n4ry-7f3a9e","n":1.5}', CanaryFault.NOT_JSON),
        ('{"ok":true,"echo":"c4n4ry-7f3a9e","n":NaN}', CanaryFault.NOT_JSON),
        ('{"ok":true,"echo":"c4n4ry-7f3a9e"}{"ok":true,"echo":"x"}', CanaryFault.NOT_JSON),
        ('﻿{"ok":true,"echo":"c4n4ry-7f3a9e"}', CanaryFault.NOT_JSON),
        ('{"ok":true,"echo":"\ud800"}', CanaryFault.NOT_JSON),
        ("ok true", CanaryFault.NOT_JSON),
        ("", CanaryFault.NOT_JSON),
        ('[{"ok":true,"echo":"c4n4ry-7f3a9e"}]', CanaryFault.NOT_OBJECT),
        ('"c4n4ry-7f3a9e"', CanaryFault.NOT_OBJECT),
        ("true", CanaryFault.NOT_OBJECT),
    ],
)
def test_anything_else_is_refused_with_its_fault(text: str, fault: CanaryFault) -> None:
    assert parse_canary(text, NONCE) is fault


def test_ok_is_judged_before_echo() -> None:
    """An answer wrong in both fields reports its ``ok`` first."""
    assert parse_canary('{"ok":1,"echo":"other"}', NONCE) is CanaryFault.OK_NOT_TRUE


@pytest.mark.parametrize(
    "nonce",
    [
        "",
        "a" * (CANARY_NONCE_MAX_CHARS + 1),
        "two words",
        "tab\tinside",
        "nüance",
        "a\x7f",  # DEL, the control character just above "~"
        7,
        None,
    ],
)
def test_a_nonce_core_could_not_have_drawn_is_the_callers_error(nonce: object) -> None:
    with pytest.raises(ValueError, match="canary nonce"):
        parse_canary('{"ok":true,"echo":"x"}', nonce)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    "nonce",
    ["!", "~", "a", "!" + "~" * (CANARY_NONCE_MAX_CHARS - 1), '"\\'],
    ids=["first-printable", "last-printable", "one-char", "longest-edges", "json-escaped"],
)
def test_every_printable_ascii_nonce_from_one_character_passes(nonce: str) -> None:
    assert parse_canary(json.dumps({"ok": True, "echo": nonce}), nonce) is None


def test_the_longest_nonce_passes() -> None:
    nonce = "n" * CANARY_NONCE_MAX_CHARS
    assert parse_canary(json.dumps({"ok": True, "echo": nonce}), nonce) is None


def test_the_fault_vocabulary_is_closed() -> None:
    assert [fault.value for fault in CanaryFault] == [
        "NOT_JSON",
        "NOT_OBJECT",
        "FIELDS",
        "OK_NOT_TRUE",
        "ECHO_MISMATCH",
    ]
