"""The closed five-field DATA intent cannot select authority or partial writes."""

import json

import pytest
from pydantic import ValidationError

from trader_domain.ollama_settings_write import (
    OllamaSettingsIntent,
    OllamaSettingsIntentError,
)

GOLDEN = (
    b'{"expected_versions":{"max_response_bytes":3,"num_ctx":2,"num_predict":1,'
    b'"num_thread":0,"timeout_s":9},"values":{"max_response_bytes":65536,'
    b'"num_ctx":8192,"num_predict":1024,"num_thread":4,"timeout_s":120}}'
)


def _body() -> dict[str, dict[str, object]]:
    return {
        "values": {
            "num_thread": 4,
            "num_ctx": 8192,
            "num_predict": 1024,
            "timeout_s": 120,
            "max_response_bytes": 65536,
        },
        "expected_versions": {
            "num_thread": 0,
            "num_ctx": 2,
            "num_predict": 1,
            "timeout_s": 9,
            "max_response_bytes": 3,
        },
    }


def test_literal_canonical_intent_binds_every_value_and_expected_version() -> None:
    intent = OllamaSettingsIntent.model_validate(_body(), strict=True)
    assert intent.canonical_bytes() == GOLDEN
    assert intent.body_sha256 == "c3971993cf8f192da613d4f08bca095fbef7fa148ef2c26b4d83bfd703261809"
    assert OllamaSettingsIntent.from_bytes(GOLDEN) == intent
    assert intent.expected_versions.num_thread == 0
    assert intent.expected_versions.num_ctx == 2


@pytest.mark.parametrize("section", ["values", "expected_versions"])
@pytest.mark.parametrize(
    "field", ["num_thread", "num_ctx", "num_predict", "timeout_s", "max_response_bytes"]
)
def test_each_independent_input_changes_the_canonical_binding(section: str, field: str) -> None:
    original = OllamaSettingsIntent.from_bytes(GOLDEN)
    changed = _body()
    value = changed[section][field]
    assert type(value) is int
    changed[section][field] = value + 1
    replacement = OllamaSettingsIntent.model_validate(changed, strict=True)
    assert replacement.canonical_bytes() != GOLDEN
    assert replacement.body_sha256 != original.body_sha256


@pytest.mark.parametrize(
    ("field", "outside"),
    [
        ("num_thread", 0),
        ("num_thread", 17),
        ("num_ctx", 0),
        ("num_ctx", 131073),
        ("num_predict", 0),
        ("num_predict", 32769),
        ("timeout_s", 59),
        ("timeout_s", 901),
        ("max_response_bytes", 0),
        ("max_response_bytes", 4194305),
    ],
)
def test_existing_engineering_bounds_refuse_an_outside_value(field: str, outside: int) -> None:
    body = _body()
    body["values"][field] = outside
    with pytest.raises(ValidationError, match=field) as caught:
        OllamaSettingsIntent.model_validate(body, strict=True)
    assert [error["loc"] for error in caught.value.errors(include_input=False)] == [
        ("values", field)
    ]


@pytest.mark.parametrize(
    "values",
    [
        {"num_thread": 1, "num_ctx": 1, "num_predict": 1, "timeout_s": 60, "max_response_bytes": 1},
        {
            "num_thread": 16,
            "num_ctx": 131072,
            "num_predict": 32768,
            "timeout_s": 900,
            "max_response_bytes": 4194304,
        },
    ],
)
def test_both_literal_engineering_edges_are_valid_data(values: dict[str, object]) -> None:
    body = _body()
    body["values"] = values
    assert OllamaSettingsIntent.model_validate(body, strict=True).model_dump()["values"] == values


@pytest.mark.parametrize("section", ["values", "expected_versions"])
@pytest.mark.parametrize(
    "field", ["num_thread", "num_ctx", "num_predict", "timeout_s", "max_response_bytes"]
)
@pytest.mark.parametrize("invalid", [True, False, 4.0, "4", None])
def test_native_integer_fields_never_coerce(section: str, field: str, invalid: object) -> None:
    body = _body()
    body[section][field] = invalid
    with pytest.raises(ValidationError, match=field) as caught:
        OllamaSettingsIntent.model_validate(body, strict=True)
    assert [error["loc"] for error in caught.value.errors(include_input=False)] == [
        (section, field)
    ]


@pytest.mark.parametrize(
    "field", ["num_thread", "num_ctx", "num_predict", "timeout_s", "max_response_bytes"]
)
@pytest.mark.parametrize("invalid", [-1, 9223372036854775808])
def test_expected_versions_keep_native_absence_and_sql_integer_contract(
    field: str, invalid: int
) -> None:
    body = _body()
    body["expected_versions"][field] = invalid
    with pytest.raises(ValidationError, match=field):
        OllamaSettingsIntent.model_validate(body, strict=True)


@pytest.mark.parametrize("version", [0, 1, 9223372036854775807])
def test_expected_absence_and_existing_version_edges_are_explicit_data(version: int) -> None:
    body = _body()
    body["expected_versions"] = dict.fromkeys(body["expected_versions"], version)
    assert set(
        OllamaSettingsIntent.model_validate(body, strict=True)
        .expected_versions.model_dump()
        .values()
    ) == {version}


@pytest.mark.parametrize("section", ["values", "expected_versions"])
@pytest.mark.parametrize(
    "field", ["num_thread", "num_ctx", "num_predict", "timeout_s", "max_response_bytes"]
)
def test_missing_fields_cannot_become_defaults_or_partial_intents(section: str, field: str) -> None:
    body = _body()
    del body[section][field]
    with pytest.raises(ValidationError, match=field):
        OllamaSettingsIntent.model_validate(body, strict=True)


@pytest.mark.parametrize("section", ["values", "expected_versions"])
@pytest.mark.parametrize("extra", ["actor", "purpose", "profile", "grant", "arbitrary"])
def test_nested_scope_and_unknown_fields_are_not_an_extension_point(
    section: str, extra: str
) -> None:
    body = _body()
    body[section][extra] = "unit rejected input"
    with pytest.raises(ValidationError, match=extra):
        OllamaSettingsIntent.model_validate(body, strict=True)


@pytest.mark.parametrize(
    "extra", ["actor", "purpose", "provider", "credential", "profile", "grant"]
)
def test_outer_scope_fields_are_refused(extra: str) -> None:
    body = _body()
    body[extra] = {}
    with pytest.raises(ValidationError, match=extra):
        OllamaSettingsIntent.model_validate(body, strict=True)


def test_constructor_detaches_input_and_public_dump_without_mutating_intent() -> None:
    body = _body()
    intent = OllamaSettingsIntent.model_validate(body, strict=True)
    body["values"]["num_thread"] = 8
    body["expected_versions"]["num_thread"] = 7
    detached = intent.model_dump()
    detached["values"]["num_ctx"] = 9
    assert intent.canonical_bytes() == GOLDEN


def test_outer_and_both_nested_records_are_immutable() -> None:
    intent = OllamaSettingsIntent.from_bytes(GOLDEN)
    for owner, field, value in (
        (intent, "values", intent.values),
        (intent.values, "num_thread", 8),
        (intent.expected_versions, "num_thread", 1),
    ):
        with pytest.raises(ValidationError, match="frozen"):
            setattr(owner, field, value)
    assert intent.canonical_bytes() == GOLDEN


@pytest.mark.parametrize(
    "raw",
    [
        b"",
        b"null",
        b"[]",
        b"{}",
        b"\xff",
        GOLDEN + b"\n",
        b" " + GOLDEN,
        GOLDEN.replace(b'"num_thread":4', b'"num_thread":true'),
        GOLDEN.replace(b'"num_thread":4', b'"num_thread":4.0'),
        GOLDEN.replace(b'"num_thread":4', b'"num_thread":4e0'),
        GOLDEN.replace(b'"num_thread":4', b'"num_thread":4,"num_thread":5'),
        b" " * 262145,
        bytearray(GOLDEN),
        None,
    ],
)
def test_decoder_refuses_malformed_noncanonical_or_unbounded_data_without_echo(raw: object) -> None:
    with pytest.raises(OllamaSettingsIntentError, match="OLLAMA_SETTINGS_INTENT_REFUSED") as caught:
        OllamaSettingsIntent.from_bytes(raw)
    assert caught.value.args == ("OLLAMA_SETTINGS_INTENT_REFUSED",)


def test_input_order_does_not_change_binding_but_noncanonical_bytes_are_refused() -> None:
    body = _body()
    unsorted = json.dumps(body, separators=(",", ":")).encode("ascii")
    assert unsorted != GOLDEN
    assert OllamaSettingsIntent.model_validate(body, strict=True).canonical_bytes() == GOLDEN
    with pytest.raises(OllamaSettingsIntentError, match="OLLAMA_SETTINGS_INTENT_REFUSED"):
        OllamaSettingsIntent.from_bytes(unsorted)
