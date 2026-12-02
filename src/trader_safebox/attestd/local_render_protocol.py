"""Closed LOCAL_RENDER DATA on the existing attestd transport, never execution proof.

The server must bind its actual peer/profile, read the original protected Core
context and call HelperExecution._render. These records do none of those acts.
A rendered reply is not a CallOutput, an attestation or a retirement receipt.
"""

import hashlib
import json
import re
from dataclasses import asdict, dataclass
from typing import Final, cast

from trader_safebox.attestd.protocol import (
    MAX_CALL_BYTES,
    CallRunV2,
    decode_call,
    encode_call,
)
from trader_safebox.attestd.render import RenderedPrompt
from trader_safebox.attestd.spawn_profile import RunKind

_SHA: Final = re.compile(r"[0-9a-f]{64}")
_NONCE: Final = re.compile(r"[0-9a-f]{32}")
_ACCOUNT: Final = re.compile(r"acc_[0-9A-HJKMNP-TV-Z]{26}")
_BOOT: Final = re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}")
_DOMAIN: Final = re.compile(r"(?:time:\[[1-9][0-9]{0,19}\]|kernel-global)")
_MAX_NS: Final = 2**63 - 1


class LocalRenderError(ValueError):
    """Fixed refusal without reflecting role, prompt, charter or foreign output."""


def _matches(value: object, pattern: re.Pattern[str]) -> bool:
    return type(value) is str and pattern.fullmatch(value) is not None


def _native_boolean(value: object) -> bool:
    return type(value) is bool


def _require(*, condition: bool) -> None:
    if not condition:
        raise LocalRenderError("LOCAL_RENDER_BINDING_REFUSED")


@dataclass(frozen=True, slots=True)
class LocalRenderRequestV1:
    """Original V2 call plus native invocation bindings; no readiness or profile."""

    call: CallRunV2
    account_id: str
    start_nonce: str
    request_sha256: str
    dispatch_record_hash: str

    def __post_init__(self) -> None:
        _require(condition=type(self.call) is CallRunV2)
        self.call.__post_init__()
        _require(
            condition=self.call.kind is RunKind.FORECASTER
            and self.call.role == "FORECASTER"
            and self.call.body.schema_id is not None
            and _matches(self.account_id, _ACCOUNT)
            and _matches(self.start_nonce, _NONCE)
            and _matches(self.request_sha256, _SHA)
            and _matches(self.dispatch_record_hash, _SHA)
        )

    @property
    def call_payload_sha256(self) -> str:
        return hashlib.sha256(encode_call(self.call)).hexdigest()


@dataclass(frozen=True, slots=True)
class LocalRenderContext:
    """Projection of the same protected Core export, not an injected permit."""

    account_id: str
    start_nonce: str
    request_sha256: str
    dispatch_record_hash: str
    invocation_record_hash: str
    context_sha256: str
    boot_id: str
    time_namespace: str
    issued_mono_ns: int
    expires_mono_ns: int

    def __post_init__(self) -> None:
        _require(
            condition=_matches(self.account_id, _ACCOUNT)
            and _matches(self.start_nonce, _NONCE)
            and all(
                _matches(value, _SHA)
                for value in (
                    self.request_sha256,
                    self.dispatch_record_hash,
                    self.invocation_record_hash,
                    self.context_sha256,
                )
            )
            and _matches(self.boot_id, _BOOT)
            and _matches(self.time_namespace, _DOMAIN)
            and type(self.issued_mono_ns) is int
            and type(self.expires_mono_ns) is int
            and 0 <= self.issued_mono_ns < self.expires_mono_ns <= _MAX_NS
        )

    def require_request(self, request: LocalRenderRequestV1) -> None:
        self.__post_init__()
        request.__post_init__()
        _require(
            condition=(
                self.account_id,
                self.start_nonce,
                self.request_sha256,
                self.dispatch_record_hash,
            )
            == (
                request.account_id,
                request.start_nonce,
                request.request_sha256,
                request.dispatch_record_hash,
            )
        )


@dataclass(frozen=True, slots=True)
class LocalRenderReplyV1:
    """Exact rendered inputs for one call; producer and transport authenticate them."""

    runner_uid: int
    call_id: str
    call_payload_sha256: str
    model: str
    schema_id: str
    expected_charter_sha256: str
    context: LocalRenderContext
    rendered: RenderedPrompt

    def require_request(self, request: LocalRenderRequestV1, runner_uid: int) -> None:
        _require(
            condition=type(self.context) is LocalRenderContext
            and type(self.rendered) is RenderedPrompt
            and type(self.runner_uid) is int
            and type(runner_uid) is int
            and 0 <= runner_uid <= 2**32 - 1
            and self.runner_uid == runner_uid
        )
        self.context.require_request(request)
        call = request.call
        schema = call.body.schema_json
        rendered = self.rendered
        _require(
            condition=self.call_id == call.call_id
            and self.call_payload_sha256 == request.call_payload_sha256
            and self.model == call.model
            and self.schema_id == call.body.schema_id
            and self.expected_charter_sha256 == call.expected_charter_sha256
            and _native_boolean(rendered.system_file)
            and all(
                type(value) is bytes
                for value in (rendered.charter_core, rendered.system, rendered.prompt)
            )
            and hashlib.sha256(rendered.charter_core).hexdigest() == call.expected_charter_sha256
            and type(schema) is str
            and rendered.schema == schema.encode("ascii")
        )


def _dump(value: object) -> bytes:
    data = json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(",", ":")).encode(
        "ascii"
    )
    _require(condition=0 < len(data) <= MAX_CALL_BYTES)
    return data


def _pairs(items: list[tuple[str, object]]) -> dict[str, object]:
    value: dict[str, object] = {}
    for key, item in items:
        _require(condition=key not in value)
        value[key] = item
    return value


def _load(data: bytes, fields: frozenset[str]) -> dict[str, object]:
    _require(condition=type(data) is bytes and 0 < len(data) <= MAX_CALL_BYTES)
    try:
        value: object = json.loads(data, object_pairs_hook=_pairs)
        _require(condition=type(value) is dict and set(value) == fields and _dump(value) == data)
    except (UnicodeError, ValueError, RecursionError, TypeError):
        raise LocalRenderError("LOCAL_RENDER_BINDING_REFUSED") from None
    return cast("dict[str, object]", value)


def encode_local_render(request: LocalRenderRequestV1) -> bytes:
    _require(condition=type(request) is LocalRenderRequestV1)
    request.__post_init__()
    return _dump(
        {
            "type": "local.render",
            "version": "1",
            "call": json.loads(encode_call(request.call)),
            "account_id": request.account_id,
            "start_nonce": request.start_nonce,
            "request_sha256": request.request_sha256,
            "dispatch_record_hash": request.dispatch_record_hash,
        }
    )


def decode_local_render(data: bytes) -> LocalRenderRequestV1:
    value = _load(
        data,
        frozenset(
            {
                "type",
                "version",
                "call",
                "account_id",
                "start_nonce",
                "request_sha256",
                "dispatch_record_hash",
            }
        ),
    )
    _require(condition=value["type"] == "local.render" and value["version"] == "1")
    call = decode_call(_dump(value["call"]))
    _require(condition=type(call) is CallRunV2)
    request = LocalRenderRequestV1(
        cast("CallRunV2", call),
        cast("str", value["account_id"]),
        cast("str", value["start_nonce"]),
        cast("str", value["request_sha256"]),
        cast("str", value["dispatch_record_hash"]),
    )
    _require(condition=encode_local_render(request) == data)
    return request


def encode_local_rendered(reply: LocalRenderReplyV1, request: LocalRenderRequestV1) -> bytes:
    _require(condition=type(reply) is LocalRenderReplyV1)
    reply.require_request(request, reply.runner_uid)
    return _dump(
        {
            "type": "local.rendered",
            "version": "1",
            "provider_id": "ollama",
            "runner_uid": reply.runner_uid,
            "call_id": reply.call_id,
            "call_payload_sha256": reply.call_payload_sha256,
            "model": reply.model,
            "schema_id": reply.schema_id,
            "expected_charter_sha256": reply.expected_charter_sha256,
            "context": asdict(reply.context),
            "rendered": {
                "charter_core": reply.rendered.charter_core.decode("utf-8"),
                "system": reply.rendered.system.decode("utf-8"),
                "system_file": reply.rendered.system_file,
                "prompt": reply.rendered.prompt.decode("utf-8"),
                "schema": reply.rendered.schema.decode("ascii")
                if reply.rendered.schema is not None
                else None,
            },
        }
    )
