"""Strict SI6A call bodies bind only to trusted table metadata, not remote authority."""

import json
from dataclasses import FrozenInstanceError, replace
from pathlib import Path
from typing import cast

import pytest

from trader_domain.brain_outputs import OutputSchemaId, schema_bytes
from trader_safebox import wire
from trader_safebox.attestd import account_protocol
from trader_safebox.attestd.protocol import (
    MAX_CALL_BYTES,
    MAX_SCHEMA_DEPTH,
    CallBody,
    CallRun,
    ProtocolError,
    bind_call,
    decode_call,
    decode_request,
    encode_call,
    is_attested,
)
from trader_safebox.attestd.spawn_profile import (
    LaunchProfile,
    ProfileError,
    ProfileHeldError,
    ProfileTable,
    RunKind,
    load_profiles,
)

DATA = Path(__file__).parents[3] / "src/trader_safebox/attestd/data/deciders.toml"


def request() -> CallRun:
    return CallRun(
        "call-1",
        "episode-1",
        wire.CallKind.FINAL,
        "FINAL",
        "gpt-test",
        CallBody("untrusted core role card", "untrusted prompt"),
    )


def profiles() -> ProfileTable:
    # Synthetic unit-test pins are not genuine release observations.
    profile = LaunchProfile(
        "codex_cli",
        1133,
        1103,
        "/data/bin/codex_cli/test/bin/codex",
        "test",
        ("exec", "-", "--json"),
        (("HOME", "{home}"),),
        "STDIN",
        "PROMPT",
        r"gpt-[a-z]+",
        "a" * 64,
        150_000,
    )
    limits = (
        ("max_concurrent", 3),
        ("per_provider", 1),
        ("rss_cap_mib", 1536),
        ("raw_output_cap_bytes", 4194304),
        ("answer_cap_bytes", 65536),
        ("argv_prompt_limit_bytes", 126976),
    )
    return ProfileTable((profile,), limits)


def as_json(changes: dict[str, object] | None = None) -> bytes:
    row = json.loads(encode_call(request()))
    if changes:
        row.update(changes)
    return json.dumps(row, sort_keys=True, ensure_ascii=True, separators=(",", ":")).encode("ascii")


def test_the_six_plan_fields_round_trip_without_reinterpreting_text() -> None:
    original = request()
    data = encode_call(original)
    assert set(json.loads(data)) == {"call_id", "episode_id", "kind", "role", "model", "body"}
    assert decode_call(data) == original
    assert decode_call(data).body.system_text == "untrusted core role card"
    assert "charter_core_sha256" not in json.loads(data)


@pytest.mark.parametrize("kind", tuple(wire.CallKind))
def test_the_existing_attested_kind_vocabulary_is_reused(kind: wire.CallKind) -> None:
    value = replace(request(), kind=kind)
    assert decode_call(encode_call(value)).kind is kind


@pytest.mark.parametrize(
    "field", ["provider", "uid", "account_home", "argv", "env", "limits", "attest"]
)
def test_no_execution_or_attestation_field_can_enter_a_call(field: str) -> None:
    with pytest.raises(ProtocolError, match="unknown field"):
        decode_call(as_json({field: "override"}))


@pytest.mark.parametrize("field", ["call_id", "episode_id", "kind", "role", "model", "body"])
def test_every_plan_field_is_required(field: str) -> None:
    value = json.loads(as_json())
    del value[field]
    with pytest.raises(ProtocolError, match="field"):
        decode_call(json.dumps(value).encode("utf-8"))


@pytest.mark.parametrize("value", [None, True, 1, 1.5, [], {}, "", "bad id", "\ud800"])
def test_identifiers_never_coerce_unknown_values(value: object) -> None:
    with pytest.raises(ProtocolError):
        decode_call(as_json({"call_id": value}))


@pytest.mark.parametrize(
    "raw",
    [b"", b"\xff", b"\xef\xbb\xbf{}", b"[]", b"NaN", b"{" * 2000, b" " * (MAX_CALL_BYTES + 1)],
)
def test_bad_or_oversized_documents_fail_closed(raw: bytes) -> None:
    with pytest.raises(ProtocolError):
        decode_call(raw)


@pytest.mark.parametrize("inside", [False, True])
def test_duplicate_keys_are_refused_even_when_the_values_match(inside: bool) -> None:
    data = encode_call(request())
    old = b'"user_text":"untrusted prompt"' if inside else b'"call_id":"call-1"'
    with pytest.raises(ProtocolError, match="duplicate"):
        decode_call(data.replace(old, old + b"," + old))


@pytest.mark.parametrize(
    "body",
    [
        {"system_text": "x"},
        {"system_text": "x", "user_text": "y", "argv": []},
        "prompt",
        {"system_text": "x", "user_text": True},
    ],
)
def test_body_is_a_closed_text_record(body: object) -> None:
    with pytest.raises(ProtocolError):
        decode_call(as_json({"body": body}))


@pytest.mark.parametrize(
    ("field", "value"),
    [
        # P78-2 R1 made the exact name PROBE a non-attested RunKind (pinned below by
        # test_probe_decodes_only_as_a_non_attested_run_kind); its case variants still refuse.
        ("kind", "probe"),
        ("kind", "Probe"),
        ("kind", "unknown"),
        ("role", "FINAL "),
        ("model", "gpt-test --tool"),
        ("episode_id", ""),
    ],
)
def test_no_probe_promotion_or_token_injection_is_inferred(field: str, value: str) -> None:
    with pytest.raises(ProtocolError):
        decode_call(as_json({field: value}))


def test_probe_decodes_only_as_a_non_attested_run_kind() -> None:
    probe = decode_call(as_json({"kind": "PROBE"}))
    assert probe.kind is RunKind.PROBE
    assert type(probe.kind) is RunKind
    assert not isinstance(probe.kind, wire.CallKind)
    assert not probe.attested
    assert not is_attested(probe.kind)


def test_the_attested_vocabulary_is_unchanged_and_disjoint_from_run_kinds() -> None:
    assert [kind.value for kind in wire.CallKind] == [
        "FINAL",
        "RISK",
        "BULL",
        "BEAR",
        "ARMING",
        "DRILL_CONSENT",
        "CODE_REVIEW",
    ]
    assert [kind.value for kind in RunKind] == [
        "FORECASTER",
        "ADVISOR",
        "PROBE",
        "STATUS",
        "VERSION",
    ]
    assert not {kind.value for kind in wire.CallKind} & {kind.value for kind in RunKind}


@pytest.mark.parametrize("kind", tuple(wire.CallKind))
def test_every_attested_name_decodes_to_the_wire_kind_and_is_attested(kind: wire.CallKind) -> None:
    value = decode_call(as_json({"kind": kind.value}))
    assert type(value.kind) is wire.CallKind
    assert value.kind is kind
    assert value.attested
    assert is_attested(value.kind)


RUN_ROLES = {
    RunKind.FORECASTER: "FORECASTER",
    RunKind.ADVISOR: "PORTFOLIO",
    RunKind.PROBE: "FINAL",
    RunKind.STATUS: "FINAL",
    RunKind.VERSION: "BULL",
}


@pytest.mark.parametrize("kind", tuple(RunKind))
def test_each_run_kind_round_trips_and_never_counts_as_attested(kind: RunKind) -> None:
    value = replace(request(), kind=kind, role=RUN_ROLES[kind])
    decoded = decode_call(encode_call(value))
    assert decoded == value
    assert decoded.kind is kind
    assert not decoded.attested
    assert json.loads(encode_call(value))["kind"] == kind.value


@pytest.mark.parametrize(
    ("kind", "role"),
    [
        (RunKind.FORECASTER, "FINAL"),
        (RunKind.FORECASTER, "RISK"),
        (RunKind.ADVISOR, "RISK"),
        (RunKind.ADVISOR, "BULL"),
        (RunKind.ADVISOR, "BEAR"),
        (RunKind.ADVISOR, "FINAL"),
        (RunKind.ADVISOR, "FORECASTER"),
    ],
)
def test_an_attested_role_cannot_run_under_a_non_attested_answer_kind(
    kind: RunKind, role: str
) -> None:
    with pytest.raises(ProtocolError, match="role"):
        replace(request(), kind=kind, role=role)
    with pytest.raises(ProtocolError):
        decode_call(as_json({"kind": kind.value, "role": role}))


@pytest.mark.parametrize(
    ("kind", "role"),
    [(RunKind.FORECASTER, "SCREENER"), (RunKind.ADVISOR, "PORTFOLIO"), (RunKind.PROBE, "RISK")],
)
def test_the_admitted_run_kind_roles(kind: RunKind, role: str) -> None:
    value = replace(request(), kind=kind, role=role)
    assert decode_call(encode_call(value)) == value


@pytest.mark.parametrize(
    "kind", ["FORECAST", "ENGINEERING", "STATUS ", "version", "CallKind.FINAL"]
)
def test_unknown_or_near_kind_names_are_refused(kind: str) -> None:
    with pytest.raises(ProtocolError):
        decode_call(as_json({"kind": kind}))


def test_a_kind_object_of_another_enum_is_refused_at_construction() -> None:
    with pytest.raises(ProtocolError):
        replace(request(), kind=cast("wire.CallKind", "FINAL"))


# --- G3 placement S2: the schema travels in the body ---------------------------------------------

SCHEMA = '{"additionalProperties":false,"properties":{"ok":{"const":true}},"type":"object"}'


def with_schema(schema_id: str = "brain.decision.v1", schema: str = SCHEMA) -> CallRun:
    return replace(request(), body=CallBody("role card", "prompt", schema_id, schema))


def schema_table() -> ProfileTable:
    return replace(profiles(), schemas=load_profiles(DATA.read_bytes()).schemas)


def test_a_schema_round_trips_inside_the_body_and_the_six_fields_stay_exact() -> None:
    value = with_schema()
    data = encode_call(value)
    assert set(json.loads(data)) == {"call_id", "episode_id", "kind", "role", "model", "body"}
    assert set(json.loads(data)["body"]) == {"system_text", "user_text", "schema_id", "schema_json"}
    assert decode_call(data) == value
    assert decode_call(data).body.schema_json == SCHEMA


@pytest.mark.parametrize(
    "body",
    [
        {"system_text": "x", "user_text": "y", "schema_id": "brain.decision.v1"},
        {"system_text": "x", "user_text": "y", "schema_json": SCHEMA},
        {"system_text": "x", "user_text": "y", "schema_id": None, "schema_json": None},
        {"system_text": "x", "user_text": "y", "schema_id": "brain.decision.v1", "schema_json": {}},
        {"system_text": "x", "schema_id": "brain.decision.v1", "schema_json": SCHEMA},
    ],
)
def test_the_schema_fields_travel_together_as_text(body: object) -> None:
    with pytest.raises(ProtocolError):
        decode_call(as_json({"body": body}))


@pytest.mark.parametrize(
    "schema",
    [
        "[]",
        '"text"',
        "{}{}",
        '{"a":1,"a":1}',
        '{"a":NaN}',
        '{"a":Infinity}',
        '{"description":"ت"}',
        '{"deep":' + "[" * 5000 + "]" * 5000 + "}",
        '{"pad":"' + "x" * (32 * 1024) + '"}',
        "",
    ],
    ids=["array", "string", "two", "duplicate", "nan", "inf", "non-ascii", "deep", "pad", "empty"],
)
def test_schema_bytes_must_be_one_strict_ascii_object_within_the_bound(schema: str) -> None:
    with pytest.raises(ProtocolError):
        with_schema(schema=schema)


@pytest.mark.parametrize(
    "schema_id",
    ["brain.decision", "brain.decision.v0", "Brain.decision.v1", "other.decision.v1", "brain..v1"],
)
def test_schema_ids_have_one_closed_grammar(schema_id: str) -> None:
    with pytest.raises(ProtocolError, match="schema id"):
        with_schema(schema_id=schema_id)


@pytest.mark.parametrize("schema_id", [schema.value for schema in OutputSchemaId])
def test_every_b2_portable_schema_travels_byte_for_byte(schema_id: str) -> None:
    text = schema_bytes(schema_id).decode("ascii")
    value = with_schema(schema_id, text)
    assert decode_call(encode_call(value)).body.schema_json == text


def test_schema_nesting_is_bounded_before_parsing() -> None:
    def nested(depth: int) -> str:
        return '{"a":' + "[" * (depth - 1) + "]" * (depth - 1) + "}"

    assert with_schema(schema=nested(MAX_SCHEMA_DEPTH)).body.schema_json == nested(32)
    with pytest.raises(ProtocolError, match="nesting"):
        with_schema(schema=nested(MAX_SCHEMA_DEPTH + 1))
    # Brackets inside strings are text, not nesting.
    with_schema(schema='{"a":"' + "[" * 100 + '"}')


def test_binding_admits_only_a_schema_id_the_table_lists_for_the_kind() -> None:
    table = schema_table()
    bound = bind_call(with_schema(), peer_uid=1133, profiles=table)
    assert bound.request.body.schema_id == "brain.decision.v1"
    with pytest.raises(ProtocolError, match="not listed"):
        bind_call(with_schema("brain.advisor.v1"), peer_uid=1133, profiles=table)
    risk = replace(with_schema("brain.advisor.v1"), kind=wire.CallKind.RISK, role="RISK")
    assert bind_call(risk, peer_uid=1133, profiles=table).request.kind is wire.CallKind.RISK
    probe = replace(with_schema("brain.canary.v1"), kind=RunKind.PROBE)
    assert bind_call(probe, peer_uid=1133, profiles=table).request.kind is RunKind.PROBE
    for kind in (wire.CallKind.ARMING, wire.CallKind.DRILL_CONSENT, wire.CallKind.CODE_REVIEW):
        with pytest.raises(ProtocolError, match="not listed"):
            bind_call(replace(with_schema(), kind=kind), peer_uid=1133, profiles=table)


def test_a_table_without_a_schema_section_admits_no_schema_at_all() -> None:
    with pytest.raises(ProtocolError, match="not listed"):
        bind_call(with_schema(), peer_uid=1133, profiles=profiles())
    assert bind_call(request(), peer_uid=1133, profiles=profiles()).request.body.schema_id is None


@pytest.mark.parametrize("kind", [RunKind.STATUS, RunKind.VERSION])
def test_frozen_command_kinds_carry_no_schema_and_need_their_pinned_row(kind: RunKind) -> None:
    table = schema_table()
    plain = replace(request(), kind=kind, role="FINAL")
    with pytest.raises(ProfileHeldError, match="frozen command"):
        bind_call(plain, peer_uid=1133, profiles=table)
    pinned = (
        replace(table.profiles[0], status_argv=("login", "status"))
        if kind is RunKind.STATUS
        else replace(table.profiles[0], version_argv=("--version",))
    )
    ready = replace(table, profiles=(pinned,))
    assert bind_call(plain, peer_uid=1133, profiles=ready).request.kind is kind
    with pytest.raises(ProtocolError, match="not listed"):
        bind_call(replace(with_schema("brain.canary.v1"), kind=kind), peer_uid=1133, profiles=ready)


@pytest.mark.parametrize("suffix", [b"\n", b" "])
def test_the_encoding_is_canonical(suffix: bytes) -> None:
    with pytest.raises(ProtocolError, match="canonical"):
        decode_call(encode_call(request()) + suffix)


@pytest.mark.parametrize(
    ("system", "user"), [("x" * 32768, "y" * 98304), ("ت" * 16384, "🙂" * 24576)]
)
def test_text_limits_are_utf8_bytes_and_include_their_exact_boundaries(
    system: str, user: str
) -> None:
    value = replace(request(), body=CallBody(system, user))
    assert decode_call(encode_call(value)) == value


@pytest.mark.parametrize(
    ("system", "user"), [("x" * 32769, "y"), ("x", "🙂" * 24577), ("", ""), ("", "x\x00")]
)
def test_text_outside_the_native_bounds_is_refused(system: str, user: str) -> None:
    with pytest.raises(ProtocolError):
        CallBody(system, user)


def test_binding_uses_the_peer_table_and_never_a_provider_from_the_body() -> None:
    bound = bind_call(request(), peer_uid=1133, profiles=profiles())
    assert bound.profile.provider == "codex_cli"
    assert bound.request is not None
    assert bound.request.episode_id == "episode-1"


@pytest.mark.parametrize("peer", [True, 1120, 1103, 1134, -1])
def test_only_the_declared_runner_peer_is_accepted(peer: int) -> None:
    with pytest.raises(ProfileError):
        bind_call(request(), peer_uid=peer, profiles=profiles())


def test_unknown_release_pins_stay_held_and_models_stay_inside_the_profile() -> None:
    table = profiles()
    held = replace(table, profiles=(replace(table.profiles[0], tree_sha256=None),))
    with pytest.raises(ProfileHeldError):
        bind_call(request(), peer_uid=1133, profiles=held)
    with pytest.raises(ProfileError, match="model"):
        bind_call(replace(request(), model="grok-test"), peer_uid=1133, profiles=table)


def test_frozen_records_are_revalidated_at_the_public_boundary() -> None:
    value = request()
    with pytest.raises(FrozenInstanceError):
        value.__setattr__("model", "other")
    object.__setattr__(value.body, "user_text", True)
    with pytest.raises(ProtocolError):
        encode_call(value)


def test_invalid_documents_do_not_echo_the_prompt() -> None:
    marker = "PRIVATE_TEST_BODY_NOT_A_REAL_SECRET"
    with pytest.raises(ProtocolError) as caught:
        decode_call(as_json({"body": {"user_text": marker, "system_text": False}}))
    assert marker not in str(caught.value)


@pytest.mark.parametrize("mutated", [None, "extra", "provider", "nonce", "format"])
def test_lookup_has_distinct_closed_metadata_ingress(mutated: str | None) -> None:

    row: dict[str, object] = {
        "format": "account.operation.lookup.v1",
        "operation_id": "a" * 64,
        "provider_id": "claude_cli",
        "account_id": "acc_01JABCDEFGHJKMNPQRSTVWXYZ0",
        "session_start_nonce": "b" * 32,
        "lookup_nonce": "c" * 32,
    }
    if mutated == "extra":
        row["account_operation_version"] = 1
    elif mutated == "provider":
        row["provider_id"] = "foreign"
    elif mutated == "nonce":
        row["lookup_nonce"] = True
    elif mutated == "format":
        row["format"] = "account.operation.lookup.v2"
    encoded = account_protocol.canonical(row)
    if mutated is not None:
        with pytest.raises(ProtocolError):
            decode_request(encoded)
    else:
        decoded = decode_request(encoded)
        assert type(decoded) is account_protocol.AccountOperationLookup
        assert decoded.bytes() == encoded
        assert decoded.session_start_nonce != decoded.lookup_nonce
