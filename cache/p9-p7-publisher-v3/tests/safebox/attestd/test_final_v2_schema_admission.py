"""FINAL V2 must use the shipped table, exact schema bytes and existing binder."""

from dataclasses import replace

import pytest

from tests.safebox.attestd.test_protocol import schema_table, with_schema
from trader_domain.brain_outputs import OutputSchemaId, schema_bytes
from trader_safebox import wire
from trader_safebox.attestd.protocol import ProtocolError, bind_call, decode_call, encode_call
from trader_safebox.attestd.spawn_profile import RunKind


def test_actual_final_table_admits_original_decision_v2_schema() -> None:
    schema_id = OutputSchemaId.ORDER_DECISION.value
    schema = schema_bytes(schema_id).decode("ascii")
    request = with_schema(schema_id, schema)
    decoded = decode_call(encode_call(request))
    bound = bind_call(decoded, peer_uid=1133, profiles=schema_table())
    assert bound.request.kind is wire.CallKind.FINAL
    assert bound.request.body.schema_id == schema_id
    assert bound.request.body.schema_json == schema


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
def test_decision_v2_stays_final_only(kind: wire.CallKind | RunKind) -> None:
    schema_id = OutputSchemaId.ORDER_DECISION.value
    request = replace(
        with_schema(schema_id, schema_bytes(schema_id).decode("ascii")),
        kind=kind,
        role=(
            "FINAL"
            if kind is RunKind.PROBE
            else "PORTFOLIO"
            if kind is RunKind.ADVISOR
            else kind.value
        ),
    )
    decoded = decode_call(encode_call(request))
    with pytest.raises(ProtocolError, match="not listed"):
        bind_call(decoded, peer_uid=1133, profiles=schema_table())
