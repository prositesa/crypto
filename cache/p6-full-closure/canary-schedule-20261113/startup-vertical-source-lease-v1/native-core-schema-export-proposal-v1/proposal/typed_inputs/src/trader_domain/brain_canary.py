"""The canary of a provider: its portable schema and the strict check of its answer (L0).

"Did this provider, with this account and model, answer the fixed probe exactly?" The canary of
brain plan B6 is one call whose answer must be the two-field object ``{"ok": true, "echo":
"<nonce>"}``, with the nonce core drew for that call. It runs after a sign-in, after a version
change, as the first call after a QUOTA reset, on the user's click, or daily when idle for 24 h;
no DECISION call runs before a current canary passed (core's B7 provider book). It is the only
health check of agy, which has no status command (``StatusParser.NONE``).

* ``CANARY_SCHEMA_ID`` is the existing wire id ``brain.canary.v1`` (the ``output_schema_id`` of a
  PROBE ``BrainCallRequest``). It is deliberately NOT a ``brain_outputs.OutputSchemaId``: the
  canary is a probe, not a role answer, so it never reaches ``parse_output``.
* ``CANARY_SCHEMA`` is the portable schema handed to the CLI (the subset of
  ``brain_outputs.PORTABLE_SCHEMAS``: a closed object, every property required, ``enum`` for the
  one allowed ``ok`` value), and ``canary_schema_bytes()`` its canonical JSON bytes, pinned by the
  golden file ``tests/unit/brain/data/brain.canary.v1.schema.json``.
* ``parse_canary(text, nonce)`` judges the answer text (the call's extracted structured output):
  one strict JSON object (``canonical_json.loads_strict``: no duplicate key, no float, no NaN, no
  byte order mark), exactly the keys ``ok`` and ``echo``, ``ok`` the JSON ``true`` (never ``1``)
  and ``echo`` exactly the nonce. ``None`` means the canary passed; otherwise the
  ``CanaryFault`` says why not. A nonce that is not 1 to 64 printable ASCII characters is the
  caller's error (``ValueError``).

Owner document: the brain plan of 2026-10-15, task B6 ("Canary: a 2-field schema {"ok": true,
    "echo": "<nonce>"}"), and the P78-2 design note of phases 7 and 8, task T4.
Filled in: Phases 7 and 8 (P78-3, 2026-10-29), the runtime pieces Claude owns.

Pure L0: no I/O, no clock, no randomness (the nonce is drawn by core).
"""

import re
from collections.abc import Mapping
from enum import StrEnum
from types import MappingProxyType
from typing import Final

from trader_domain.canonical_json import CanonicalJsonError, canonical_bytes, loads_strict

CANARY_SCHEMA_ID: Final = "brain.canary.v1"
"""The wire id of the canary's output schema (already used by ``BrainCallRequest`` tests)."""
CANARY_NONCE_MAX_CHARS: Final = 64
"""Engineering bound, no document id: the longest nonce core may ask the CLI to echo."""
CANARY_FIELDS: Final = frozenset({"ok", "echo"})
_NONCE: Final = re.compile(rf"[\x21-\x7e]{{1,{CANARY_NONCE_MAX_CHARS}}}")

CANARY_SCHEMA: Final[Mapping[str, object]] = MappingProxyType(
    {
        "title": CANARY_SCHEMA_ID,
        "description": "The canary: ok is true and echo is the nonce of the request, nothing else.",
        "type": "object",
        "additionalProperties": False,
        "required": ("ok", "echo"),
        "properties": MappingProxyType(
            {
                "ok": MappingProxyType({"type": "boolean", "enum": (True,)}),
                "echo": MappingProxyType({"type": "string", "maxLength": CANARY_NONCE_MAX_CHARS}),
            }
        ),
    }
)
"""The portable canary schema (read-only)."""


class CanaryFault(StrEnum):
    """Why a canary answer did not pass."""

    NOT_JSON = "NOT_JSON"
    """Not one strict JSON value (a duplicate key, a float, NaN, a byte order mark, extra text)."""
    NOT_OBJECT = "NOT_OBJECT"
    FIELDS = "FIELDS"
    """A key is missing or one too many: the object is exactly ``ok`` and ``echo``."""
    OK_NOT_TRUE = "OK_NOT_TRUE"
    """``ok`` is not the JSON ``true`` (``1``, ``"true"`` and ``false`` included)."""
    ECHO_MISMATCH = "ECHO_MISMATCH"
    """``echo`` is not exactly the nonce of the request."""


def canary_schema_bytes() -> bytes:
    """The canonical JSON bytes of ``CANARY_SCHEMA``: what a runner writes for a CLI."""
    return canonical_bytes(CANARY_SCHEMA)


def parse_canary(text: str, nonce: str) -> CanaryFault | None:
    """``None`` if ``text`` is exactly the canary answer for ``nonce``, else the fault.

    Raises:
        ValueError: ``nonce`` is not 1 to 64 printable ASCII characters.
    """
    if type(nonce) is not str or _NONCE.fullmatch(nonce) is None:
        raise ValueError("a canary nonce is 1 to 64 printable ASCII characters")
    try:
        answer = loads_strict(text.encode("utf-8"))
    except (CanonicalJsonError, UnicodeEncodeError):
        return CanaryFault.NOT_JSON
    if type(answer) is not dict:
        return CanaryFault.NOT_OBJECT
    if set(answer) != CANARY_FIELDS:
        return CanaryFault.FIELDS
    if answer["ok"] is not True:
        return CanaryFault.OK_NOT_TRUE
    if type(answer["echo"]) is not str or answer["echo"] != nonce:
        return CanaryFault.ECHO_MISMATCH
    return None
