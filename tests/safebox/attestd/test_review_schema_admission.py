"""Review schema admission uses the shipped FINAL table and strict external call decoder."""

import json
from dataclasses import replace

import pytest

from tests.safebox.attestd.test_protocol import schema_table, with_schema
from trader_domain.brain_outputs import schema_bytes
from trader_safebox import wire
from trader_safebox.attestd.protocol import ProtocolError, bind_call, decode_call, encode_call
from trader_safebox.attestd.spawn_profile import RunKind


def test_review_schema_reaches_final_binding_with_original_schema_bytes() -> None:
    schema = schema_bytes("review.v2").decode("ascii")
    request = with_schema("review.v2", schema)
    decoded = decode_call(encode_call(request))
    bound = bind_call(decoded, peer_uid=1133, profiles=schema_table())
    assert bound.request.kind is wire.CallKind.FINAL
    assert bound.request.body.schema_id == "review.v2"
    assert bound.request.body.schema_json == schema


@pytest.mark.parametrize("schema_id", ["review.v1", "review.v3"])
def test_other_review_versions_are_refused_at_external_decode(schema_id: str) -> None:
    raw = json.loads(
        encode_call(with_schema("review.v2", schema_bytes("review.v2").decode("ascii")))
    )
    raw["body"]["schema_id"] = schema_id
    with pytest.raises(ProtocolError, match="schema id"):
        decode_call(json.dumps(raw).encode("ascii"))


@pytest.mark.parametrize(
    "kind",
    [
        RunKind.FORECASTER,
        RunKind.ADVISOR,
        wire.CallKind.RISK,
        wire.CallKind.BULL,
        wire.CallKind.BEAR,
        RunKind.PROBE,
    ],
)
def test_review_schema_is_not_admitted_for_other_roles_or_probe(
    kind: wire.CallKind | RunKind,
) -> None:
    role = (
        "FINAL" if kind is RunKind.PROBE else "PORTFOLIO" if kind is RunKind.ADVISOR else kind.value
    )
    request = replace(
        with_schema("review.v2", schema_bytes("review.v2").decode("ascii")), kind=kind, role=role
    )
    decoded = decode_call(encode_call(request))
    with pytest.raises(ProtocolError, match="not listed"):
        bind_call(decoded, peer_uid=1133, profiles=schema_table())
