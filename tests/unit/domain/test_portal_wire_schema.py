"""P17 FN0: the deterministic JSON Schema export of the portal wire models.

Every control is a function of the exported document: it runs once on the real export and once on
a faulty copy (a document transform, or an executed copy of the real portal_wire_schema source
with one fault), and the faulty copy must turn it RED (lesson 81). Frames come from the real
``admin_wire.encode_portal_request`` / ``encode_portal_reply``; the validator is a minimal one over
exactly the keywords the export uses and refuses any other keyword (no jsonschema dependency: the
project locks it only for the shim, not for trader_domain's users).
"""

import copy
import hashlib
import re
import sys
from collections.abc import Callable, Mapping
from itertools import count
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

from tests.unit.domain.test_admin_wire_portal_schemas import (
    DONE_REPLY,
    EXPECTED_DEFERRED,
    READ_REPLY,
    REFUSED_REPLY,
    SAMPLES,
    frame,
)
from tests.unit.domain.test_portal_recovery_wire import _known, _reply, _request, _row
from trader_domain import admin_wire
from trader_domain import portal_wire_schema as schema_module
from trader_domain.admin_wire import (
    PORTAL_DEFERRED_VERBS,
    PORTAL_DONE_VERBS,
    PORTAL_LEARNING_VERBS,
    PORTAL_READ_VERBS,
    PORTAL_RECOVERY_VERBS,
    PORTAL_SCHEMA_VERBS,
    PORTAL_STREAM_VERBS,
    PORTAL_VERB_SPECS,
    PortalRefusalCode,
    PortalVerb,
)
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.health_wire import FRAME_HEADER_BYTES
from trader_domain.portal_recovery_wire import (
    RecoveryReadRefusedV2,
    encode_recovery_reply,
    encode_recovery_request,
)
from trader_domain.portal_wire_schema import (
    PORTAL_WIRE_SCHEMA_VERSION,
    export_portal_wire_schema,
    portal_wire_schema,
)

EXPORT_SHA256 = "8153092b3beb8bc6bdfd41e6d6e8a49fbd83dd7973ba4ab2dcd55063e011cde3"
"""The SHA-256 of the exported bytes. It moves with admin_wire.py (lesson 6): a change of a portal
model, verb, peer, confirmation, deferral or refusal code changes it, and is reviewed here."""

SOURCE_PATH = Path(schema_module.__file__)
REAL = SOURCE_PATH.read_bytes().decode("utf-8")
Doc = dict[str, Any]
Check = Callable[[Doc], None]

# --- a minimal JSON Schema validator over the exported subset -----------------------------------

_ANNOTATIONS = frozenset({"title", "description", "discriminator", "default"})
_ASSERTIONS = frozenset(
    {
        "$ref",
        "type",
        "const",
        "enum",
        "properties",
        "required",
        "additionalProperties",
        "pattern",
        "minLength",
        "maxLength",
        "minimum",
        "maximum",
        "exclusiveMinimum",
        "anyOf",
        "oneOf",
        "items",
        "prefixItems",
        "minItems",
        "maxItems",
    }
)


class SchemaKeywordError(Exception):
    """The export uses a keyword this validator does not implement: never a silent pass."""


def _json_type(value: object) -> str:
    if value is None:
        return "null"
    if type(value) is bool:
        return "boolean"
    if type(value) is int:
        return "integer"
    if type(value) is str:
        return "string"
    if type(value) is list:
        return "array"
    if type(value) is dict:
        return "object"
    raise SchemaKeywordError(f"no JSON type for {type(value).__name__}")


def _same(left: object, right: object) -> bool:
    """JSON equality: ``true`` is never the integer ``1``."""
    return _json_type(left) == _json_type(right) and left == right


def _resolve(root: Doc, ref: str) -> Doc:
    prefix = "#/$defs/"
    if not ref.startswith(prefix):
        raise SchemaKeywordError(f"unsupported $ref {ref}")
    target: Doc = root["$defs"][ref[len(prefix) :]]
    return target


def _valid_object(root: Doc, schema: Doc, value: dict[str, Any]) -> bool:
    properties: Doc = schema.get("properties", {})
    if any(name not in value for name in schema.get("required", ())):
        return False
    for name, item in value.items():
        if name in properties:
            if not is_valid(root, properties[name], item):
                return False
        elif schema.get("additionalProperties", True) is False:
            return False
    return True


def _valid_array(root: Doc, schema: Doc, value: list[Any]) -> bool:
    if len(value) < schema.get("minItems", 0) or len(value) > schema.get("maxItems", len(value)):
        return False
    prefix: list[Doc] = schema.get("prefixItems", [])
    for item, item_schema in zip(value, prefix, strict=False):
        if not is_valid(root, item_schema, item):
            return False
    rest = value[len(prefix) :]
    return "items" not in schema or all(is_valid(root, schema["items"], item) for item in rest)


def _valid_scalar(schema: Doc, value: object) -> bool:
    if type(value) is str:
        low: int = schema.get("minLength", 0)
        high: int = schema.get("maxLength", len(value))
        if not low <= len(value) <= high:
            return False
        return "pattern" not in schema or re.search(schema["pattern"], value) is not None
    if type(value) is int:
        minimum: int = schema.get("minimum", value)
        maximum: int = schema.get("maximum", value)
        return minimum <= value <= maximum and (
            "exclusiveMinimum" not in schema or value > schema["exclusiveMinimum"]
        )
    return True


def _valid_combinators(root: Doc, schema: Doc, value: object) -> bool:
    checks = (
        "$ref" not in schema or is_valid(root, _resolve(root, schema["$ref"]), value),
        "type" not in schema
        or _json_type(value) == schema["type"]
        or (schema["type"] == "number" and type(value) is int),
        "const" not in schema or _same(value, schema["const"]),
        "enum" not in schema or any(_same(value, option) for option in schema["enum"]),
        "anyOf" not in schema or any(is_valid(root, s, value) for s in schema["anyOf"]),
        "oneOf" not in schema or sum(is_valid(root, s, value) for s in schema["oneOf"]) == 1,
    )
    return all(checks)


def is_valid(root: Doc, schema: Doc, value: object) -> bool:
    unknown = set(schema) - _ANNOTATIONS - _ASSERTIONS
    if unknown:
        raise SchemaKeywordError(f"unsupported keywords {sorted(unknown)}")
    if not _valid_combinators(root, schema, value):
        return False
    if type(value) is dict:
        return _valid_object(root, schema, value)
    if type(value) is list:
        return _valid_array(root, schema, value)
    return _valid_scalar(schema, value)


def valid_frame(doc: Doc, union: str, data: bytes) -> bool:
    """Validate the canonical JSON body of a real wire frame against ``$defs/<union>``."""
    payload = loads_strict(data[FRAME_HEADER_BYTES:])
    return is_valid(doc, doc["$defs"][union], payload)


# --- real frames ---------------------------------------------------------------------------------


def request_frame(payload: Mapping[str, object]) -> bytes:
    """The frame ``encode_portal_request`` writes for the model decoded from ``payload``."""
    model = admin_wire.decode_portal_request(frame(payload))
    data = admin_wire.encode_portal_request(model)
    assert data == frame(payload)
    return data


def reply_frame(payload: Mapping[str, object]) -> bytes:
    model = admin_wire.decode_portal_reply(frame(payload))
    data = admin_wire.encode_portal_reply(model)
    assert data == frame(payload)
    return data


def _union_members(doc: Doc, union: str) -> dict[str, str]:
    """verb -> $defs name of every member of a discriminated union, read from oneOf."""
    members: dict[str, str] = {}
    for option in doc["$defs"][union]["oneOf"]:
        name = option["$ref"].removeprefix("#/$defs/")
        verb = doc["$defs"][name]["properties"]["verb"]
        for literal in [verb["const"]] if "const" in verb else verb["enum"]:
            members[literal] = name
    return members


# --- the checks: each takes the exported document ------------------------------------------------


def check_requests_validate(doc: Doc) -> None:
    members = _union_members(doc, "PortalRequest")
    assert set(members) == {v.value for v in PORTAL_SCHEMA_VERBS} == set(SAMPLES)
    mapping = doc["$defs"]["PortalRequest"]["discriminator"]["mapping"]
    assert set(mapping) == set(members)
    for verb, payload in SAMPLES.items():
        assert valid_frame(doc, "PortalRequest", request_frame(payload)), verb


def check_replies_validate(doc: Doc) -> None:
    assert valid_frame(doc, "PortalReply", reply_frame(READ_REPLY))
    assert valid_frame(doc, "PortalReply", reply_frame(DONE_REPLY))
    assert valid_frame(doc, "PortalReply", reply_frame(REFUSED_REPLY))
    for verb in PORTAL_READ_VERBS:
        data = reply_frame({**READ_REPLY, "verb": verb.value})
        assert valid_frame(doc, "PortalReply", data), verb
    for verb in PORTAL_DONE_VERBS:
        data = reply_frame({**DONE_REPLY, "of": verb.value})
        assert valid_frame(doc, "PortalReply", data), verb
    for code in PortalRefusalCode:
        data = reply_frame({**REFUSED_REPLY, "code": code.value})
        assert valid_frame(doc, "PortalReply", data), code


def check_invalid_refused(doc: Doc) -> None:
    """The validator and the export refuse what the wire refuses (the controls are not vacuous)."""
    for verb, payload in SAMPLES.items():
        assert not valid_frame(doc, "PortalRequest", frame({**payload, "uid": 0})), verb
        assert not valid_frame(doc, "PortalRequest", frame({**payload, "v": 2})), verb
        assert not valid_frame(doc, "PortalRequest", frame({**payload, "verb": "no.such"})), verb
        without = {k: v for k, v in payload.items() if k != "request_id"}
        assert not valid_frame(doc, "PortalRequest", frame(without)), verb
    candles = SAMPLES["market.candles"]
    for change in ({"limit": 1001}, {"limit": 0}, {"tf": "7m"}, {"before_ms": -1}):
        assert not valid_frame(doc, "PortalRequest", frame({**candles, **change})), change
    step_down = SAMPLES["live.ladder.step_down"]
    for confirmed in (False, 1, None):
        bad = frame({**step_down, "confirmed": confirmed})
        assert not valid_frame(doc, "PortalRequest", bad), confirmed
    assert not valid_frame(doc, "PortalRequest", frame({**SAMPLES["fastpath.on"], "typed": "x"}))
    assert not valid_frame(doc, "PortalReply", frame({**REFUSED_REPLY, "code": "NOPE"}))
    assert not valid_frame(doc, "PortalReply", frame({**READ_REPLY, "rows": [[]]}))
    assert not valid_frame(doc, "PortalReply", frame({**DONE_REPLY, "of": "no.such"}))


def check_deferred_absent(doc: Doc) -> None:
    deferred = {verb.value: task for verb, task in PORTAL_DEFERRED_VERBS.items()}
    assert deferred == EXPECTED_DEFERRED
    assert doc["x-portal"]["deferred"] == EXPECTED_DEFERRED
    members = _union_members(doc, "PortalRequest")
    mapping = doc["$defs"]["PortalRequest"]["discriminator"]["mapping"]
    for verb in EXPECTED_DEFERRED:
        assert verb not in members, verb
        assert verb not in mapping, verb
        assert doc["x-portal"]["verbs"][verb]["answered_by"] == "deferred", verb
        base = {"v": 1, "request_id": "r1", "verb": verb}
        for payload in (base, {**base, "confirmed": True}, {**base, "typed": verb}):
            assert not valid_frame(doc, "PortalRequest", frame(payload)), verb


def _answered_by(verb: PortalVerb) -> str:
    if verb in PORTAL_READ_VERBS:
        return "read"
    if verb in PORTAL_DONE_VERBS:
        return "done"
    if verb in PORTAL_STREAM_VERBS:
        return "stream"
    if verb in PORTAL_LEARNING_VERBS:
        return "learning-v2"
    if verb in PORTAL_RECOVERY_VERBS:
        return "recovery-v2"
    return "deferred"


def check_pins(doc: Doc) -> None:
    pins = doc["x-portal"]
    assert pins["schema_version"] == PORTAL_WIRE_SCHEMA_VERSION == 1
    assert pins["wire_version"] == 1
    assert pins["dialect"] == "draft 2020-12"
    assert doc["$id"] == "urn:trader:portal-wire:v1"
    assert pins["request"] == "#/$defs/PortalRequest"
    assert pins["reply"] == "#/$defs/PortalReply"
    expected = {
        verb.value: {
            "kind": spec.kind,
            "peers": sorted(spec.peers),
            "confirmation": spec.confirmation.value,
            "answered_by": _answered_by(verb),
        }
        for verb, spec in PORTAL_VERB_SPECS.items()
    }
    assert len(expected) == len(PortalVerb) == 36
    assert pins["verbs"] == expected
    codes = [code.value for code in PortalRefusalCode]
    assert "RATE_CAPPED" in codes
    assert pins["refusal_codes"] == codes
    assert doc["$defs"]["PortalRefusalCode"]["enum"] == codes
    assert doc["$defs"]["PortalVerb"]["enum"] == [verb.value for verb in PortalVerb]
    assert pins["learning"] == {
        "wire_version": 2,
        "request": "#/$defs/LearningReadRequestV2",
        "reply": "#/$defs/LearningReadResponseV2",
    }
    assert doc["$defs"]["LearningReadRequestV2"]["properties"]["verb"]["const"] == "learn.status"
    assert doc["$defs"]["LearningReadResponseV2"]["discriminator"]["mapping"] == {
        "learn.status": "#/$defs/LearningReadReplyV2",
        "refused": "#/$defs/LearningReadRefusedV2",
    }
    assert pins["recovery"] == {
        "wire_version": 2,
        "request": "#/$defs/RecoveryReadRequestV2",
        "reply": "#/$defs/RecoveryReadResponseV2",
    }
    assert doc["$defs"]["RecoveryReadRequestV2"]["properties"]["verb"]["const"] == (
        "recovery.observations"
    )
    assert doc["$defs"]["RecoveryReadResponseV2"]["discriminator"]["mapping"] == {
        "recovery.observations": "#/$defs/RecoveryReadReplyV2",
        "refused": "#/$defs/RecoveryReadRefusedV2",
    }


def check_recovery_frames(doc: Doc) -> None:
    request = _request()
    request_data = encode_recovery_request(request)
    reply = _reply((_row(_known()),))
    reply_data = encode_recovery_reply(reply)
    assert valid_frame(doc, "RecoveryReadRequestV2", request_data)
    assert valid_frame(doc, "RecoveryReadResponseV2", reply_data)
    refused = RecoveryReadRefusedV2(
        v=2,
        request_id=request.request_id,
        verb="refused",
        request_verb="recovery.observations",
        book="PAPER",
        code=PortalRefusalCode.UNAVAILABLE,
        detail="SOURCE_UNAVAILABLE",
    )
    assert valid_frame(doc, "RecoveryReadResponseV2", encode_recovery_reply(refused))
    for union in ("PortalRequest", "LearningReadRequestV2"):
        assert not valid_frame(doc, union, request_data)
    for union in ("PortalReply", "LearningReadResponseV2"):
        assert not valid_frame(doc, union, reply_data)


def check_recovery_closed(doc: Doc) -> None:
    request = _request().model_dump(mode="python")
    for change in ({"book": "LIVE"}, {"v": 1}, {"uid": 0}):
        assert not valid_frame(doc, "RecoveryReadRequestV2", frame({**request, **change}))
    for limit in (0, 65, True):
        changed = {**request, "query": {"limit": limit, "cursor": None}}
        assert not valid_frame(doc, "RecoveryReadRequestV2", frame(changed))
    cut = {"audit_sequence": 2, "row_hash": "a" * 64, "outbox_sequence": 4}
    for after in (0, True):
        cursor = {"cut": cut, "after_outbox_sequence": after, "after_audit_sequence": 1}
        changed = {**request, "query": {"limit": 1, "cursor": cursor}}
        assert not valid_frame(doc, "RecoveryReadRequestV2", frame(changed))
    properties = doc["$defs"]["RecoveryObservationRowV2"]["properties"]
    assert not is_valid(doc, properties["outbox_utc_ns"], -1)
    assert not is_valid(doc, properties["outbox_utc_ns"], 2**63)


def check_recovery_original_shape(doc: Doc) -> None:
    defs = doc["$defs"]
    observation = defs["RecoveryObservationRowV2"]["properties"]["observation"]
    assert observation.get("$ref") == "#/$defs/RecoveryObservation"
    assert set(defs["RecoveryObservation"]["properties"]) == {
        "recovery_id",
        "power",
        "outage",
        "publication_id",
        "v",
    }
    assert set(defs["PowerStartEvidence"]["required"]) == {
        "restart",
        "crashes_in_hour",
        "unknown",
    }
    assert defs["OutageWindow"]["properties"]["start_ms"]["type"] == "integer"
    assert "maximum" not in defs["OutageWindow"]["properties"]["start_ms"]
    assert defs["OutageWindow"]["properties"]["precision_s"]["default"] == 10
    quantity = defs["VenueFill"]["properties"]["quantity"]
    numeric = next(item for item in quantity["anyOf"] if item.get("type") == "number")
    assert type(numeric["exclusiveMinimum"]) is int
    assert numeric["exclusiveMinimum"] == 0
    assert is_valid(doc, numeric, 1)
    assert not is_valid(doc, numeric, 0)


CHECKS: tuple[Check, ...] = (
    check_requests_validate,
    check_replies_validate,
    check_invalid_refused,
    check_deferred_absent,
    check_pins,
    check_recovery_frames,
    check_recovery_closed,
    check_recovery_original_shape,
)


def _bites(check: Check, doc: Doc) -> None:
    try:
        check(doc)
    except AssertionError:
        return
    raise AssertionError(f"the mutant survived {check.__name__}")


def _doc() -> Doc:
    """A fresh copy of the real export as a typed document."""
    return portal_wire_schema()


# --- the real export ----------------------------------------------------------------------------


@pytest.mark.parametrize("check", CHECKS, ids=lambda c: c.__name__)
def test_real_export_passes(check: Check) -> None:
    check(_doc())


def test_export_is_deterministic_canonical_and_pinned() -> None:
    first = export_portal_wire_schema()
    second = export_portal_wire_schema()
    assert first == second
    assert first.data == second.data
    assert first.sha256 == hashlib.sha256(first.data).hexdigest()
    assert first.data == canonical_bytes(loads_strict(first.data))
    assert loads_strict(first.data) == _doc()
    assert first.data.isascii()
    assert first.sha256 == EXPORT_SHA256


def test_every_ref_resolves_into_the_one_defs() -> None:
    doc = _doc()
    refs = re.findall(r'"\$ref":"([^"]+)"', export_portal_wire_schema().data.decode("ascii"))
    assert refs
    for ref in refs:
        assert ref.startswith("#/$defs/"), ref
        assert ref.removeprefix("#/$defs/") in doc["$defs"], ref


def test_validator_refuses_unknown_keywords() -> None:
    doc = _doc()
    with pytest.raises(SchemaKeywordError):
        is_valid(doc, {"type": "string", "format": "email"}, "a")
    with pytest.raises(SchemaKeywordError):
        is_valid(doc, {"$ref": "other.json#/x"}, "a")
    with pytest.raises(SchemaKeywordError):
        is_valid(doc, {"type": "integer", "multipleOf": 2}, 4)


# --- document mutants: each turns its control RED -----------------------------------------------


def _drop_request_verb(doc: Doc, verb: str) -> Doc:
    bad = copy.deepcopy(doc)
    union = bad["$defs"]["PortalRequest"]
    name = union["discriminator"]["mapping"].pop(verb).removeprefix("#/$defs/")
    union["oneOf"] = [o for o in union["oneOf"] if o["$ref"] != f"#/$defs/{name}"]
    del bad["$defs"][name]
    return bad


def test_mutant_verb_dropped_from_the_export() -> None:
    bad = _drop_request_verb(_doc(), "market.candles")
    _bites(check_requests_validate, bad)
    pins = copy.deepcopy(_doc())
    del pins["x-portal"]["verbs"]["notify.ack"]
    _bites(check_pins, pins)


def test_mutant_peer_changed() -> None:
    bad = copy.deepcopy(_doc())
    bad["x-portal"]["verbs"]["fastpath.on"]["peers"] = [0, 1002, 1003]
    _bites(check_pins, bad)
    widened = copy.deepcopy(_doc())
    widened["x-portal"]["verbs"]["market.watch"]["peers"] = [0, 1002]
    _bites(check_pins, widened)


def test_mutant_refusal_code_missing() -> None:
    enum_cut = copy.deepcopy(_doc())
    enum_cut["$defs"]["PortalRefusalCode"]["enum"].remove("RATE_CAPPED")
    _bites(check_replies_validate, enum_cut)
    _bites(check_pins, enum_cut)
    pins_cut = copy.deepcopy(_doc())
    pins_cut["x-portal"]["refusal_codes"].remove("LIMIT")
    _bites(check_pins, pins_cut)


def test_mutant_deferred_verb_in_the_request_union() -> None:
    bad = copy.deepcopy(_doc())
    union = bad["$defs"]["PortalRequest"]
    smuggled = copy.deepcopy(bad["$defs"]["AuditVerifyRequest"])
    smuggled["properties"]["verb"]["const"] = "audit.tail"
    bad["$defs"]["AuditTailRequest"] = smuggled
    union["oneOf"].append({"$ref": "#/$defs/AuditTailRequest"})
    union["discriminator"]["mapping"]["audit.tail"] = "#/$defs/AuditTailRequest"
    _bites(check_deferred_absent, bad)


def test_mutant_open_objects_and_lost_bounds() -> None:
    bad = copy.deepcopy(_doc())
    for definition in bad["$defs"].values():
        if definition.get("additionalProperties") is False:
            definition["additionalProperties"] = True
    _bites(check_invalid_refused, bad)
    unbounded = copy.deepcopy(_doc())
    del unbounded["$defs"]["MarketCandlesRequest"]["properties"]["limit"]["maximum"]
    _bites(check_invalid_refused, unbounded)


def test_mutant_confirmation_changed() -> None:
    bad = copy.deepcopy(_doc())
    bad["x-portal"]["verbs"]["live.ladder.unfreeze"]["confirmation"] = "one"
    _bites(check_pins, bad)


def test_recovery_schema_controls_detect_lost_family_bounds_and_original_structure() -> None:
    missing = copy.deepcopy(_doc())
    missing["$defs"]["RecoveryReadRequestV2"]["properties"]["verb"]["const"] = "foreign.read"
    _bites(check_recovery_frames, missing)
    unbounded = copy.deepcopy(_doc())
    del unbounded["$defs"]["RecoveryQueryV2"]["properties"]["limit"]["maximum"]
    _bites(check_recovery_closed, unbounded)
    zero = copy.deepcopy(_doc())
    del zero["$defs"]["RecoveryCursorV2"]["properties"]["after_outbox_sequence"]["exclusiveMinimum"]
    _bites(check_recovery_closed, zero)
    opaque = copy.deepcopy(_doc())
    opaque["$defs"]["RecoveryObservationRowV2"]["properties"]["observation"] = {"type": "object"}
    _bites(check_recovery_original_shape, opaque)
    weakened = copy.deepcopy(_doc())
    quantity = weakened["$defs"]["VenueFill"]["properties"]["quantity"]
    numeric = next(item for item in quantity["anyOf"] if item.get("type") == "number")
    numeric["exclusiveMinimum"] = -1
    _bites(check_recovery_original_shape, weakened)


# --- source mutants: an executed copy of the real module with one fault --------------------------

_serial = count()


def _source_mutant(monkeypatch: pytest.MonkeyPatch, old: str, new: str) -> ModuleType:
    assert REAL.count(old) == 1, f"mutant anchor is not unique: {old!r}"
    name = f"trader_domain.p17_portal_wire_schema_mutant_{next(_serial)}"
    module = ModuleType(name)
    module.__file__ = str(SOURCE_PATH)
    monkeypatch.setitem(sys.modules, name, module)
    exec(compile(REAL.replace(old, new), str(SOURCE_PATH), "exec"), module.__dict__)  # noqa: S102
    return module


def test_source_mutant_peers_widened(monkeypatch: pytest.MonkeyPatch) -> None:
    module = _source_mutant(
        monkeypatch, '"peers": sorted(spec.peers),', '"peers": sorted(spec.peers | {1003}),'
    )
    _bites(check_pins, module.portal_wire_schema())
    assert module.export_portal_wire_schema().sha256 != EXPORT_SHA256


def test_source_mutant_deferred_map_dropped(monkeypatch: pytest.MonkeyPatch) -> None:
    module = _source_mutant(
        monkeypatch,
        '"deferred": {verb.value: task for verb, task in PORTAL_DEFERRED_VERBS.items()},',
        '"deferred": {},',
    )
    _bites(check_deferred_absent, module.portal_wire_schema())
