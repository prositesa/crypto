"""The final rendered prompt of one call, its size count and the digests attestd binds.

Owner documents: .cache/si-design/PLAN.md 4.7 (attestd writes <run>/in/system.txt = the charter
core + core's role card, and the prompt; PC2-14: an argv prompt of 131,072 - 4,096 bytes or more
is PROMPT_TOO_LARGE before spawn, never a truncation) and the P78-2 runtime design (R8 "the final
rendered-prompt count"; G3/S2 schema binding).

The charter core comes from sbox (charter.get), never from the runner; the role card and user
text come from the bound call. The system block is the charter core, then a blank line, then the
role card (just the charter core when the card is empty). A FILE provider (claude) gets the
block as its system file and the user text as its prompt; a PROMPT provider gets one prompt:
the block, a blank line, the user text. The count is over these exact final UTF-8 bytes.

Digests (SI 4.7, over exactly what attestd writes): ``charter_core_sha256`` and
``system_sha256`` of the charter core and the system block; ``prompt_sha256`` binds the prompt
bytes AND the schema bytes (S2: "the existing prompt-hash input"), as sha256 of
``b"attestd.prompt.v1\\x00"``, the 8-byte big-endian prompt length, the prompt, then ``b"\\x00"``
without a schema or ``b"\\x01"``, the 8-byte schema length and the schema bytes.
STATUS and VERSION runs have no prompt: they run the profile's frozen command row.
"""

import hashlib
import re
from dataclasses import dataclass
from typing import Final

from trader_safebox.attestd.protocol import MAX_SYSTEM_BYTES, BoundCall, encode_call
from trader_safebox.attestd.spawn_profile import (
    ARGV_PROMPT_LIMIT_BYTES,
    SCHEMALESS_KIND_NAMES,
    LaunchProfile,
)

SEPARATOR: Final = "\n\n"
MAX_CHARTER_BYTES: Final = MAX_SYSTEM_BYTES
_SCHEMA_TOKENS: Final = frozenset({"{schema_json}", "{schema_file}"})
_DOMAIN: Final = b"attestd.prompt.v1\x00"
_LENGTH_BYTES: Final = 8
_HASH: Final = re.compile(r"[0-9a-f]{64}")


class RenderError(ValueError):
    """A call cannot be rendered for its profile; never echoes prompt or charter text."""


class PromptTooLargeError(RenderError):
    """PC2-14: the final argv prompt reaches the single-argument limit (PROMPT_TOO_LARGE)."""


@dataclass(frozen=True, slots=True)
class RenderedPrompt:
    """The exact bytes attestd writes for one call (inputs to its digests)."""

    charter_core: bytes
    system: bytes
    system_file: bool
    prompt: bytes
    schema: bytes | None

    @property
    def prompt_bytes(self) -> int:
        """The final rendered-prompt size count (UTF-8 bytes of what the CLI receives)."""
        return len(self.prompt)


@dataclass(frozen=True, slots=True)
class PromptDigests:
    """The SI 4.7 digests of a rendered prompt; ``schema_sha256`` only when a schema exists."""

    charter_core_sha256: str
    system_sha256: str
    prompt_sha256: str
    schema_sha256: str | None

    def __post_init__(self) -> None:
        for value in (self.charter_core_sha256, self.system_sha256, self.prompt_sha256):
            if type(value) is not str or _HASH.fullmatch(value) is None:
                raise RenderError("invalid digest")
        if self.schema_sha256 is not None and _HASH.fullmatch(self.schema_sha256) is None:
            raise RenderError("invalid digest")


def _utf8(value: object, limit: int) -> bytes:
    if type(value) is not str or not value or "\x00" in value:
        raise RenderError("invalid charter core")
    try:
        data = value.encode("utf-8")
    except UnicodeError:
        raise RenderError("invalid charter core") from None
    if len(data) > limit:
        raise RenderError("charter core exceeds its bound")
    return data


def _needs_schema(profile: LaunchProfile) -> bool:
    return any(token in _SCHEMA_TOKENS for token in profile.argv)


def render_prompt(call: BoundCall, charter_core: str) -> RenderedPrompt:
    """Render the final bytes of one bound call and refuse PROMPT_TOO_LARGE before any spawn."""
    if type(call) is not BoundCall or type(call.profile) is not LaunchProfile:
        raise RenderError("invalid bound call")
    encode_call(call.request)
    profile = call.profile
    profile.require_ready()
    request = call.request
    if request.kind.value in SCHEMALESS_KIND_NAMES:
        raise RenderError("a frozen command kind has no prompt")
    charter = _utf8(charter_core, MAX_CHARTER_BYTES)
    body = request.body
    system_text = charter_core + (SEPARATOR + body.system_text if body.system_text else "")
    system = system_text.encode("utf-8")
    schema = None if body.schema_json is None else body.schema_json.encode("ascii")
    if _needs_schema(profile) != (schema is not None):
        raise RenderError("schema presence does not match the profile template")
    system_file = profile.system_via == "FILE"
    prompt_text = body.user_text if system_file else system_text + SEPARATOR + body.user_text
    prompt = prompt_text.encode("utf-8")
    if profile.prompt_via == "ARGV" and len(prompt) >= ARGV_PROMPT_LIMIT_BYTES:
        raise PromptTooLargeError("PROMPT_TOO_LARGE")
    profile.check_prompt(prompt)
    return RenderedPrompt(charter, system, system_file, prompt, schema)


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def prompt_binding(prompt: bytes, schema: bytes | None) -> bytes:
    """The exact preimage of ``prompt_sha256`` (prompt and schema, length-framed)."""
    if type(prompt) is not bytes or (schema is not None and type(schema) is not bytes):
        raise RenderError("prompt binding needs bytes")
    head = _DOMAIN + len(prompt).to_bytes(_LENGTH_BYTES, "big") + prompt
    if schema is None:
        return head + b"\x00"
    return head + b"\x01" + len(schema).to_bytes(_LENGTH_BYTES, "big") + schema


def digests(rendered: RenderedPrompt) -> PromptDigests:
    if type(rendered) is not RenderedPrompt:
        raise RenderError("invalid rendered prompt")
    return PromptDigests(
        _sha256(rendered.charter_core),
        _sha256(rendered.system),
        _sha256(prompt_binding(rendered.prompt, rendered.schema)),
        None if rendered.schema is None else _sha256(rendered.schema),
    )
