"""Strict LOCAL_RENDER reply DATA, authenticated by the existing attestd client.

This mirror imports no SafeBox implementation. Its records grant no peer,
profile, readiness, completion or retirement authority. The parent owns the
native peer/domain observations and the one HTTP operation's immutable budget.
"""

import hashlib
import re
from dataclasses import dataclass
from typing import Final

from trader_domain.brain_catalog import UID_OF, ProviderId, Role
from trader_domain.brain_ids import MAX_INT64
from trader_domain.brain_invocation import InvocationKind
from trader_domain.brain_outputs import schema_bytes
from trader_domain.brain_wire import (
    BrainCallRequest,
    CallPurpose,
    InvocationMetadataV2,
    request_sha256,
)
from trader_domain.canonical_json import canonical_bytes, loads_strict

MAX_LOCAL_RENDER_BYTES: Final = 512 * 1024
"""Mirror of the existing attestd whole-frame bound; no larger local transport."""

_SHA: Final = re.compile(r"[0-9a-f]{64}")
_BOOT: Final = re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}")
_DOMAIN: Final = re.compile(r"(?:time:\[[1-9][0-9]{0,19}\]|kernel-global)")
_DOMAIN_FIELDS: Final = 2
_REPLY_FIELDS: Final = frozenset(
    {
        "type",
        "version",
        "provider_id",
        "runner_uid",
        "call_id",
        "call_payload_sha256",
        "model",
        "schema_id",
        "expected_charter_sha256",
        "context",
        "rendered",
    }
)
_CONTEXT_FIELDS: Final = frozenset(
    {
        "account_id",
        "start_nonce",
        "request_sha256",
        "dispatch_record_hash",
        "invocation_record_hash",
        "context_sha256",
        "boot_id",
        "time_namespace",
        "issued_mono_ns",
        "expires_mono_ns",
    }
)
_RENDERED_FIELDS: Final = frozenset({"charter_core", "system", "system_file", "prompt", "schema"})


class LocalRenderError(ValueError):
    """Fixed refusal without returning role, prompt, Charter or foreign detail."""


def _require(*, condition: bool) -> None:
    if not condition:
        raise LocalRenderError("LOCAL_RENDER_BINDING_REFUSED")


def _row(value: object, fields: frozenset[str]) -> dict[str, object]:
    if type(value) is not dict or set(value) != fields:
        raise LocalRenderError("LOCAL_RENDER_BINDING_REFUSED")
    return {str(key): item for key, item in value.items()}


def _text(value: object, *, ascii_only: bool = False) -> str:
    if type(value) is not str or not value or "\x00" in value:
        raise LocalRenderError("LOCAL_RENDER_BINDING_REFUSED")
    value.encode("ascii" if ascii_only else "utf-8")
    return value


def _count(value: object) -> int:
    if type(value) is not int or not 0 <= value <= MAX_INT64:
        raise LocalRenderError("LOCAL_RENDER_BINDING_REFUSED")
    return value


def _digest(value: object) -> str:
    text = _text(value, ascii_only=True)
    _require(condition=_SHA.fullmatch(text) is not None)
    return text


def _boolean(value: object) -> bool:
    if type(value) is not bool:
        raise LocalRenderError("LOCAL_RENDER_BINDING_REFUSED")
    return value


@dataclass(frozen=True, slots=True)
class LocalRenderedInputs:
    """Exact rendered bytes and their original binding; the DTO authenticates nothing."""

    metadata: InvocationMetadataV2
    account_id: str
    call_payload_sha256: str
    context_sha256: str
    invocation_record_hash: str
    boot_id: str
    time_namespace: str
    issued_mono_ns: int
    expires_mono_ns: int
    system: str
    prompt: str
    schema: str
    system_file: bool

    @property
    def start_nonce(self) -> str:
        return self.metadata.start_nonce

    @property
    def request_sha256(self) -> str:
        return self.metadata.request_sha256

    def require_binding(self, request: BrainCallRequest) -> None:
        _require(
            condition=type(request) is BrainCallRequest
            and type(self.metadata) is InvocationMetadataV2
        )
        metadata = InvocationMetadataV2.model_validate_json(
            self.metadata.model_dump_json(warnings="error")
        )
        schema = schema_bytes(request.output_schema_id)
        _require(
            condition=metadata.provider_id is ProviderId.OLLAMA
            and metadata.runner_uid == UID_OF[ProviderId.OLLAMA] + 30
            and metadata.kind is InvocationKind.FORECASTER
            and metadata.work_declared_record_hash is None
            and metadata.coordinator_declared_record_hash is None
            and request.role is Role.FORECASTER
            and request.purpose is CallPurpose.DECISION
            and metadata.request_sha256 == request_sha256(request)
            and metadata.deadline_utc_ns == request.deadline_utc_ns
            and metadata.output_schema_id == request.output_schema_id
            and metadata.schema_sha256 == hashlib.sha256(schema).hexdigest()
            and self.account_id == request.account_id
            and self.schema.encode("ascii") == schema
            and type(self.system_file) is bool
        )
        for value in (self.call_payload_sha256, self.context_sha256, self.invocation_record_hash):
            _digest(value)
        _require(
            condition=_BOOT.fullmatch(self.boot_id) is not None
            and _DOMAIN.fullmatch(self.time_namespace) is not None
        )

    def require_request(self, request: BrainCallRequest, *, now_mono_ns: int) -> None:
        self.require_binding(request)
        issued, expires, now = (
            _count(value) for value in (self.issued_mono_ns, self.expires_mono_ns, now_mono_ns)
        )
        _require(condition=issued <= now < expires)


def _checked_reply(
    data: bytes,
    request: BrainCallRequest,
    metadata: InvocationMetadataV2,
    payload: bytes,
    runner_uid: int,
) -> tuple[dict[str, object], dict[str, object]]:
    _require(condition=type(data) is bytes and 0 < len(data) <= MAX_LOCAL_RENDER_BYTES)
    value = loads_strict(data)
    _require(condition=canonical_bytes(value) == data)
    row = _row(value, _REPLY_FIELDS)
    _require(
        condition=row["type"] == "local.rendered"
        and row["version"] == "1"
        and row["provider_id"] == ProviderId.OLLAMA.value
        and type(row["runner_uid"]) is int
        and type(runner_uid) is int
        and row["runner_uid"] == runner_uid == UID_OF[ProviderId.OLLAMA] + 30
        and row["call_id"] == metadata.call_id
        and type(payload) is bytes
        and 0 < len(payload) <= MAX_LOCAL_RENDER_BYTES
        and row["call_payload_sha256"] == hashlib.sha256(payload).hexdigest()
        and row["model"] == request.model_id
        and row["schema_id"] == metadata.output_schema_id == request.output_schema_id
        and row["expected_charter_sha256"] == metadata.expected_charter_sha256
    )
    context = _row(row["context"], _CONTEXT_FIELDS)
    _require(
        condition=context["account_id"] == request.account_id
        and context["start_nonce"] == metadata.start_nonce
        and context["request_sha256"] == metadata.request_sha256
        and context["dispatch_record_hash"] == metadata.dispatch_record_hash
    )
    return row, context


def decode_local_rendered(
    data: bytes,
    *,
    request: BrainCallRequest,
    metadata: InvocationMetadataV2,
    payload: bytes,
    runner_uid: int,
    now_mono_ns: int,
    native_domain: tuple[str, str],
) -> LocalRenderedInputs:
    """Strict mirror only; the existing client must authenticate peer and connection."""
    try:
        _require(
            condition=type(request) is BrainCallRequest and type(metadata) is InvocationMetadataV2
        )
        row, context = _checked_reply(data, request, metadata, payload, runner_uid)
        rendered = _row(row["rendered"], _RENDERED_FIELDS)
        _require(condition=type(native_domain) is tuple and len(native_domain) == _DOMAIN_FIELDS)
        boot_id, time_namespace = native_domain
        _require(
            condition=context["boot_id"] == boot_id
            and context["time_namespace"] == time_namespace
            and hashlib.sha256(_text(rendered["charter_core"]).encode("utf-8")).hexdigest()
            == metadata.expected_charter_sha256
        )
        inputs = LocalRenderedInputs(
            metadata=metadata,
            account_id=request.account_id,
            call_payload_sha256=_digest(row["call_payload_sha256"]),
            context_sha256=_digest(context["context_sha256"]),
            invocation_record_hash=_digest(context["invocation_record_hash"]),
            boot_id=_text(context["boot_id"], ascii_only=True),
            time_namespace=_text(context["time_namespace"], ascii_only=True),
            issued_mono_ns=_count(context["issued_mono_ns"]),
            expires_mono_ns=_count(context["expires_mono_ns"]),
            system=_text(rendered["system"]),
            prompt=_text(rendered["prompt"]),
            schema=_text(rendered["schema"], ascii_only=True),
            system_file=_boolean(rendered["system_file"]),
        )
        inputs.require_request(request, now_mono_ns=now_mono_ns)
    except (ValueError, TypeError, AttributeError, OverflowError):
        raise LocalRenderError("LOCAL_RENDER_BINDING_REFUSED") from None
    else:
        return inputs
