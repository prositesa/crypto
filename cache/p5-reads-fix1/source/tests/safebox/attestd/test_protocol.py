"""Strict SI6A call bodies bind only to trusted table metadata, not remote authority."""

import json
from dataclasses import FrozenInstanceError, replace

import pytest

from trader_safebox import wire
from trader_safebox.attestd.protocol import (
    MAX_CALL_BYTES,
    CallBody,
    CallRun,
    ProtocolError,
    bind_call,
    decode_call,
    encode_call,
)
from trader_safebox.attestd.spawn_profile import (
    LaunchProfile,
    ProfileError,
    ProfileHeldError,
    ProfileTable,
)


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
        ("kind", "PROBE"),
        ("kind", "unknown"),
        ("role", "FINAL "),
        ("model", "gpt-test --tool"),
        ("episode_id", ""),
    ],
)
def test_no_probe_promotion_or_token_injection_is_inferred(field: str, value: str) -> None:
    with pytest.raises(ProtocolError):
        decode_call(as_json({field: value}))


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
