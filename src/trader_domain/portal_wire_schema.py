"""P17 FN0: one deterministic JSON Schema export of the portal wire models; pure L0.

The future TypeScript runtime-validation adapter of the static portal consumes these bytes, so the
browser never redefines a portal verb, its peers, its confirmation or a refusal code (P17 PLAN
FN0: "typed API/SSE adapters, runtime validation ... without changing backend verbs/authority";
"TypeScript types do not replace server authority or runtime payload validation"). Everything
here is DERIVED from ``trader_domain.admin_wire``: the ``PortalRequest`` union, the three reply
models, ``PortalRefusalCode``, ``PortalVerb``, ``PORTAL_VERB_SPECS`` and
``PORTAL_DEFERRED_VERBS``. The separate V2 learning/recovery definitions are derived from
their original wire modules and have their own request/reply references. Nothing is
restated by hand; the original V1 unions and codecs stay unchanged.

The document is one canonical JSON object (``trader_domain.canonical_json``: sorted keys, ASCII,
no white space, integers only), versioned by ``PORTAL_WIRE_SCHEMA_VERSION`` and free of
timestamps, so the same models give the same bytes and the same SHA-256 on every machine:

* ``$defs`` holds every model and enum schema Pydantic derives, plus ``PortalRequest`` and
  ``PortalReply`` (the discriminated unions, discriminator ``verb``); every ``$ref`` points into
  this one ``$defs``;
* ``x-portal`` holds the declarative pins: per verb its plan kind, its sorted peer UIDs, its
  confirmation and how it is answered (``read``, ``done``, ``stream``, ``learning-v2``,
  ``recovery-v2`` or ``deferred``), deferred payload owners and the closed refusal codes.

The schema is a wire SHAPE only. Model validators that JSON Schema cannot state (the ordered
income window, the pinned settings key and its typed repetition, the native integer version, the
canonical frame) stay the server's; a payload the schema admits can still be refused by
``decode_portal_request``. Deferred verbs have no request schema and appear only in ``x-portal``.
"""

import hashlib
from dataclasses import dataclass
from typing import Annotated, Final

from pydantic import Field, TypeAdapter

from trader_domain.admin_wire import (
    PORTAL_DEFERRED_VERBS,
    PORTAL_DONE_VERBS,
    PORTAL_LEARNING_VERBS,
    PORTAL_READ_VERBS,
    PORTAL_RECOVERY_VERBS,
    PORTAL_STREAM_VERBS,
    PORTAL_VERB_SPECS,
    PortalDoneReply,
    PortalReadReply,
    PortalRefusalCode,
    PortalRefusedReply,
    PortalReply,
    PortalRequest,
    PortalVerb,
)
from trader_domain.canonical_json import canonical_bytes
from trader_domain.portal_learning_wire import LearningReadRequestV2, LearningReadResponseV2
from trader_domain.portal_recovery_wire import RecoveryReadRequestV2, RecoveryReadResponseV2

PORTAL_WIRE_SCHEMA_VERSION: Final = 1
"""The version of this export's layout; the wire's own ``v`` stays the models' ``Literal[1]``."""
PORTAL_WIRE_SCHEMA_ID: Final = "urn:trader:portal-wire:v1"
JSON_SCHEMA_DIALECT: Final = "draft 2020-12"
"""The JSON Schema dialect, named rather than linked: an L0 module holds no remote URL literal
(architecture rule SCOPE-URL); the consumer pins the dialect itself."""
_REF_TEMPLATE: Final = "#/$defs/{model}"
_DEFS: Final = "$defs"
_NUMBER_BOUNDS: Final = frozenset(
    {"minimum", "maximum", "exclusiveMinimum", "exclusiveMaximum", "multipleOf"}
)


class PortalWireSchemaError(ValueError):
    """The derived schemas disagree with each other (a name defined twice with two shapes)."""


@dataclass(frozen=True, slots=True)
class PortalWireSchemaExport:
    """The canonical bytes of the export and their lower-case hex SHA-256."""

    data: bytes
    sha256: str


_REQUEST: Final[TypeAdapter[PortalRequest]] = TypeAdapter(
    Annotated[PortalRequest, Field(discriminator="verb")]
)
_REPLY: Final[TypeAdapter[PortalReply]] = TypeAdapter(
    Annotated[PortalReply, Field(discriminator="verb")]
)
_LEARNING_REQUEST: Final = TypeAdapter(LearningReadRequestV2)
_LEARNING_REPLY: Final[TypeAdapter[LearningReadResponseV2]] = TypeAdapter(
    Annotated[LearningReadResponseV2, Field(discriminator="verb")]
)
_RECOVERY_REQUEST: Final = TypeAdapter(RecoveryReadRequestV2)
_RECOVERY_REPLY: Final[TypeAdapter[RecoveryReadResponseV2]] = TypeAdapter(
    Annotated[RecoveryReadResponseV2, Field(discriminator="verb")]
)


def _schema_value(value: object) -> object:
    if isinstance(value, dict):
        return {
            key: int(item)
            if key in _NUMBER_BOUNDS and type(item) is float and item == 0
            else _schema_value(item)
            for key, item in value.items()
        }
    if isinstance(value, list):
        return [_schema_value(item) for item in value]
    return value


def _union_schema[T](adapter: TypeAdapter[T]) -> dict[str, object]:
    # Pydantic represents original Decimal zero bounds as 0.0. JSON Schema's
    # exact integer 0 has the same meaning and fits the canonical integer format.
    return {
        key: _schema_value(value)
        for key, value in adapter.json_schema(mode="validation", ref_template=_REF_TEMPLATE).items()
    }


def _merge_defs(target: dict[str, object], schema: dict[str, object]) -> dict[str, object]:
    """Move ``schema``'s ``$defs`` into ``target`` and return the rest of ``schema``."""
    rest = dict(schema)
    defs = rest.pop(_DEFS, {})
    if not isinstance(defs, dict):
        raise PortalWireSchemaError("a derived $defs is not an object")
    for name, definition in defs.items():
        if name in target and target[name] != definition:
            raise PortalWireSchemaError(f"two shapes are derived for {name}")
        target[name] = definition
    return rest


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
    if verb in PORTAL_DEFERRED_VERBS:
        return "deferred"
    raise PortalWireSchemaError(f"{verb.value} has neither a schema nor a deferring task")


def _verb_pins() -> dict[str, object]:
    pins: dict[str, object] = {}
    for verb in PortalVerb:
        spec = PORTAL_VERB_SPECS[verb]
        pins[verb.value] = {
            "kind": spec.kind,
            "peers": sorted(spec.peers),
            "confirmation": spec.confirmation.value,
            "answered_by": _answered_by(verb),
        }
    return pins


def portal_wire_schema() -> dict[str, object]:
    """The export as plain JSON-ready data (a fresh object on each call)."""
    defs: dict[str, object] = {}
    defs["PortalRequest"] = _merge_defs(defs, _union_schema(_REQUEST))
    defs["PortalReply"] = _merge_defs(defs, _union_schema(_REPLY))
    defs["LearningReadRequestV2"] = _merge_defs(defs, _union_schema(_LEARNING_REQUEST))
    defs["LearningReadResponseV2"] = _merge_defs(defs, _union_schema(_LEARNING_REPLY))
    defs["RecoveryReadRequestV2"] = _merge_defs(defs, _union_schema(_RECOVERY_REQUEST))
    defs["RecoveryReadResponseV2"] = _merge_defs(defs, _union_schema(_RECOVERY_REPLY))
    for model in (PortalReadReply, PortalDoneReply, PortalRefusedReply):
        if model.__name__ not in defs:
            raise PortalWireSchemaError(f"{model.__name__} is missing from the reply union")
    return {
        "$id": PORTAL_WIRE_SCHEMA_ID,
        _DEFS: defs,
        "x-portal": {
            "dialect": JSON_SCHEMA_DIALECT,
            "schema_version": PORTAL_WIRE_SCHEMA_VERSION,
            "wire_version": 1,
            "request": f"#/{_DEFS}/PortalRequest",
            "reply": f"#/{_DEFS}/PortalReply",
            "learning": {
                "wire_version": 2,
                "request": f"#/{_DEFS}/LearningReadRequestV2",
                "reply": f"#/{_DEFS}/LearningReadResponseV2",
            },
            "recovery": {
                "wire_version": 2,
                "request": f"#/{_DEFS}/RecoveryReadRequestV2",
                "reply": f"#/{_DEFS}/RecoveryReadResponseV2",
            },
            "verbs": _verb_pins(),
            "deferred": {verb.value: task for verb, task in PORTAL_DEFERRED_VERBS.items()},
            "refusal_codes": [code.value for code in PortalRefusalCode],
        },
    }


def export_portal_wire_schema() -> PortalWireSchemaExport:
    """The canonical bytes of ``portal_wire_schema()`` and their SHA-256."""
    data = canonical_bytes(portal_wire_schema())
    return PortalWireSchemaExport(data=data, sha256=hashlib.sha256(data).hexdigest())
