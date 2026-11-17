"""B14 fixed-loopback Ollama adapter; source preparation, not runtime admission.

Contract: .cache/brain-design/PLAN.md B14 and row 423; Ollama v0.40.3
api/types.go at eab97e9f92b9a25c2d52d2cc6c1b1c99bd9fae21. Fixtures are
DOC/SYNTHETIC, not captured. Core still owns admission, deadlines, semantic
output validation and weights. This module never issues a CLI attestation.

One adapter instance owns one connection and refuses overlapping operations.
Its owner must provide the single instance for the local server. Failed cleanup
permanently disables this instance; no closed flag is treated as cleanup proof.
"""

import asyncio
import hashlib
import re
from collections.abc import AsyncIterator
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING, Final, Self

import httpx2

from trader_domain.brain_catalog import LOCAL_ROLES
from trader_domain.brain_ids import MAX_INT64
from trader_domain.brain_outputs import OutputSchemaId, schema_bytes
from trader_domain.brain_wire import BrainCallRequest, BrainReason, CallPurpose, CallUsage
from trader_domain.canonical_json import CanonicalJsonError, canonical_bytes, loads_strict

if TYPE_CHECKING:
    from trader_domain.clock import Clock

BASE_URL: Final = "http://127.0.0.1:11434"
GENERATE_PATH: Final = "/api/generate"
TAGS_PATH: Final = "/api/tags"
GENERATE_METHOD: Final = "POST"
MODELS: Final = ("qwen3.5:2b-q4_K_M", "llama3.2:3b")
MAX_RESPONSE_BYTES: Final = 4 * 1024 * 1024
MAX_ANSWER_BYTES: Final = 64 * 1024
MAX_TAGS: Final = 128
MODEL_NAME_BYTES: Final = 128
_HTTP_OK: Final = 200
_HTTP_OVERLOADED: Final = 503
_SECOND: Final = 1_000_000_000
_CLEANUP_SECONDS: Final = 5
_DIGEST: Final = re.compile(r"[0-9a-f]{64}")
_GENERATE_KEYS: Final = frozenset(
    {
        "model",
        "created_at",
        "response",
        "done",
        "done_reason",
        "context",
        "total_duration",
        "load_duration",
        "prompt_eval_count",
        "prompt_eval_cached_count",
        "prompt_eval_duration",
        "eval_count",
        "eval_duration",
        "remote_model",
        "remote_host",
        "thinking",
        "tool_calls",
        "_debug_info",
        "logprobs",
    }
)
_COUNTERS: Final = (
    "total_duration",
    "load_duration",
    "prompt_eval_count",
    "prompt_eval_cached_count",
    "prompt_eval_duration",
    "eval_count",
    "eval_duration",
)
_TAG_KEYS: Final = frozenset(
    {
        "name",
        "model",
        "modified_at",
        "size",
        "digest",
        "details",
        "capabilities",
        "remote_model",
        "remote_host",
    }
)
_DETAIL_TEXT: Final = frozenset(
    {"parent_model", "format", "family", "parameter_size", "quantization_level", "runner"}
)
_DETAIL_COUNTS: Final = frozenset({"context_length", "embedding_length"})


def _integer(value: object, low: int, high: int) -> bool:
    return type(value) is int and low <= value <= high


@dataclass(frozen=True, slots=True)
class LocalLimits:
    """Explicit bounds, not selected production settings or O3 measurements."""

    num_thread: int
    num_ctx: int
    num_predict: int
    timeout_s: int
    max_response_bytes: int

    def __post_init__(self) -> None:
        # Hardware/engineering ceilings only. Native O3 still chooses production values.
        for value, low, high in (
            (self.num_thread, 1, 16),
            (self.num_ctx, 1, 131_072),
            (self.num_predict, 1, 32_768),
            (self.timeout_s, 60, 900),
            (self.max_response_bytes, 1, MAX_RESPONSE_BYTES),
        ):
            if not _integer(value, low, high):
                raise ValueError("LOCAL_LIMITS")


@dataclass(frozen=True, slots=True)
class LocalFailure:
    reason: BrainReason
    detail_code: str
    cleanup_failed: bool = False


@dataclass(frozen=True, slots=True)
class LocalReply:
    """Candidate answer only; Core must still check schema, pack and grounding."""

    model_reported: str
    answer_json: str
    usage: CallUsage
    response_sha256: str


@dataclass(frozen=True, slots=True)
class LocalModel:
    name: str
    digest: str
    size: int


@dataclass(frozen=True, slots=True)
class LocalTags:
    """Reported selected-model inventory; not installed/ready/canary evidence."""

    models: tuple[LocalModel, ...]


def generate_body(request: BrainCallRequest, limits: LocalLimits) -> bytes:
    """Build the documented request consumed by generate, with no caller overrides."""
    if type(request) is not BrainCallRequest or type(limits) is not LocalLimits:
        raise ValueError("LOCAL_REQUEST")
    replace(limits)
    native = BrainCallRequest.model_validate(
        {name: getattr(request, name) for name in BrainCallRequest.model_fields}, strict=True
    )
    if (
        native.role not in LOCAL_ROLES
        or native.purpose is not CallPurpose.DECISION
        or native.output_schema_id != OutputSchemaId.FORECAST.value
        or native.model_id not in MODELS
    ):
        raise ValueError("LOCAL_REQUEST")
    return canonical_bytes(
        {
            "model": native.model_id,
            "prompt": native.user_text,
            "system": native.system_text,
            "format": loads_strict(schema_bytes(native.output_schema_id)),
            "stream": False,
            "think": False,
            "keep_alive": -1,
            "options": {
                "num_thread": limits.num_thread,
                "num_ctx": limits.num_ctx,
                "num_predict": limits.num_predict,
            },
        }
    )


def _object(raw: bytes) -> dict[str, object] | None:
    try:
        value = loads_strict(raw)
        canonical_bytes(value)  # also refuse lone surrogates in otherwise valid JSON
    except (CanonicalJsonError, TypeError):
        return None
    return value if type(value) is dict else None


def _empty_text(data: dict[str, object], key: str) -> bool:
    return key not in data or (type(data[key]) is str and data[key] == "")


class _ProtocolError(ValueError):
    def __init__(self, reason: BrainReason, detail: str) -> None:
        super().__init__(detail)
        self.failure = LocalFailure(reason, detail)


def _bad(detail: str = "local_envelope") -> _ProtocolError:
    return _ProtocolError(BrainReason.INVALID_OUTPUT, detail)


def _contamination(data: dict[str, object]) -> None:
    if "tool_calls" in data and (type(data["tool_calls"]) is not list or data["tool_calls"]):
        raise _ProtocolError(BrainReason.LOCKDOWN_VIOLATION, "local_tool_calls")
    if any(not _empty_text(data, key) for key in ("remote_host", "remote_model", "thinking")):
        raise _ProtocolError(BrainReason.LOCKDOWN_VIOLATION, "local_remote_or_thinking")
    if ("_debug_info" in data and data["_debug_info"] is not None) or (
        "logprobs" in data and (type(data["logprobs"]) is not list or data["logprobs"])
    ):
        raise _bad()


def _generated(data: dict[str, object], expected_model: str) -> LocalReply:
    _contamination(data)
    answer, created = data.get("response"), data.get("created_at")
    if (
        type(data.get("model")) is not str
        or data["model"] != expected_model
        or data.get("done") is not True
        or data.get("done_reason") != "stop"
        or not isinstance(created, str)
        or not created
        or not isinstance(answer, str)
    ):
        raise _bad()
    if any(key in data and not _integer(data[key], 0, MAX_INT64) for key in _COUNTERS):
        raise _bad()
    context = data.get("context", [])
    if type(context) is not list or any(not _integer(item, 0, MAX_INT64) for item in context):
        raise _bad()
    encoded = answer.encode("utf-8")
    if len(encoded) > MAX_ANSWER_BYTES:
        raise _ProtocolError(BrainReason.OUTPUT_TOO_LARGE, "local_answer_size")
    if not encoded or _object(encoded) is None:
        raise _bad()
    usage = CallUsage.model_validate(
        {
            "input_tokens": data.get("prompt_eval_count"),
            "cached_input_tokens": data.get("prompt_eval_cached_count"),
            "output_tokens": data.get("eval_count"),
            "reasoning_tokens": None,
            "cost_usd_estimate": None,
        },
        strict=True,
    )
    return LocalReply(expected_model, answer, usage, "")


def parse_generate(raw: bytes, expected_model: str) -> LocalReply | LocalFailure:
    """Parse the pinned documented envelope; never claim a captured schema."""
    if type(raw) is not bytes or len(raw) > MAX_RESPONSE_BYTES or expected_model not in MODELS:
        return LocalFailure(BrainReason.INVALID_OUTPUT, "local_envelope")
    data = _object(raw)
    if data is None or not set(data) <= _GENERATE_KEYS:
        return LocalFailure(BrainReason.INVALID_OUTPUT, "local_envelope")
    try:
        return replace(
            _generated(data, expected_model), response_sha256=hashlib.sha256(raw).hexdigest()
        )
    except _ProtocolError as exc:
        return exc.failure


def _model_details(row: dict[str, object]) -> None:
    details = row.get("details", {})
    if type(details) is not dict or not set(details) <= _DETAIL_TEXT | _DETAIL_COUNTS | {
        "families"
    }:
        raise _bad("local_tags")
    if any(type(details[key]) is not str for key in _DETAIL_TEXT & details.keys()):
        raise _bad("local_tags")
    if any(not _integer(details[key], 0, MAX_INT64) for key in _DETAIL_COUNTS & details.keys()):
        raise _bad("local_tags")
    for values in (details.get("families", []), row.get("capabilities", [])):
        if type(values) is not list or any(type(value) is not str for value in values):
            raise _bad("local_tags")


def _model_row(value: object) -> LocalModel:
    if type(value) is not dict or not set(value) <= _TAG_KEYS:
        raise _bad("local_tags")
    name, model, digest, size = (value.get(key) for key in ("name", "model", "digest", "size"))
    if (
        not isinstance(name, str)
        or type(model) is not str
        or name != model
        or not name
        or len(name) > MODEL_NAME_BYTES
        or not isinstance(digest, str)
        or _DIGEST.fullmatch(digest) is None
        or not isinstance(size, int)
        or not _integer(size, 1, MAX_INT64)
        or type(value.get("modified_at")) is not str
    ):
        raise _bad("local_tags")
    if any(not _empty_text(value, key) for key in ("remote_host", "remote_model")):
        raise _ProtocolError(BrainReason.LOCKDOWN_VIOLATION, "local_remote_model")
    _model_details(value)
    return LocalModel(name, digest, size)


def parse_tags(raw: bytes) -> LocalTags | LocalFailure:
    data = _object(raw) if type(raw) is bytes and len(raw) <= MAX_RESPONSE_BYTES else None
    if data is None or set(data) != {"models"}:
        return LocalFailure(BrainReason.INVALID_OUTPUT, "local_tags")
    rows = data["models"]
    if type(rows) is not list or len(rows) > MAX_TAGS:
        return LocalFailure(BrainReason.INVALID_OUTPUT, "local_tags")
    try:
        models = tuple(_model_row(row) for row in rows)
    except _ProtocolError as exc:
        return exc.failure
    if len({row.name for row in models}) != len(models):
        return LocalFailure(BrainReason.INVALID_OUTPUT, "local_tags")
    return LocalTags(tuple(row for row in models if row.name in MODELS))


@dataclass(slots=True)
class _Attempt:
    start: tuple[int, int]
    deadline: int
    timer: asyncio.Timeout | None = None
    response: httpx2.Response | None = None
    iterator: AsyncIterator[bytes] | None = None
    cancellation: asyncio.CancelledError | None = None
    cancel_count: int = 0


def _cancel_context(error: BaseException) -> asyncio.CancelledError | None:
    """A stream finalizer may replace cancellation; preserve the chained original."""
    seen: set[int] = set()
    current: BaseException | None = error
    while current is not None and id(current) not in seen:
        seen.add(id(current))
        if isinstance(current, asyncio.CancelledError):
            return current
        current = current.__context__
    return None


class OllamaAdapter:
    """Explicit lifetime, one occupied slot, no retries or production wiring.

    aclose refuses while an operation is active. The owner cancels/awaits that
    operation before closing. A cleanup failure records debt and forbids reuse;
    it does not prove the underlying socket has retired.
    """

    def __init__(
        self,
        limits: LocalLimits,
        clock: "Clock",
        *,
        transport: httpx2.AsyncBaseTransport | None = None,
    ) -> None:
        if type(limits) is not LocalLimits:
            raise ValueError("LOCAL_LIMITS")
        self._limits = replace(limits)
        self._clock = clock
        self._busy = False
        self._closed = False
        self._cleanup_failed = False
        pool = httpx2.Limits(max_connections=1, max_keepalive_connections=1)
        if transport is None:
            transport = httpx2.AsyncHTTPTransport(retries=0, trust_env=False, limits=pool)
        self._client = httpx2.AsyncClient(
            transport=transport,
            trust_env=False,
            follow_redirects=False,
            auth=None,
            cookies=None,
            proxy=None,
            timeout=None,
            limits=pool,
        )

    @property
    def cleanup_failed(self) -> bool:
        return self._cleanup_failed

    def _time(self) -> tuple[int, int]:
        utc, mono = self._clock.now_utc_ns(), self._clock.monotonic_ns()
        if not _integer(utc, 0, MAX_INT64) or not _integer(mono, 0, MAX_INT64):
            raise ValueError("LOCAL_CLOCK")
        return utc, mono

    def _remaining(self, start: tuple[int, int], deadline: int) -> float:
        utc, mono = self._time()
        if utc < start[0] or mono < start[1]:
            raise ValueError("LOCAL_CLOCK")
        return min(deadline - utc, deadline - start[0] - (mono - start[1])) / _SECOND

    async def generate(self, request: BrainCallRequest) -> LocalReply | LocalFailure:
        try:
            body = generate_body(request, self._limits)
        except (ValueError, TypeError, AttributeError):
            return LocalFailure(BrainReason.INVALID_OUTPUT, "local_request")
        result = await self._exchange(
            GENERATE_METHOD,
            GENERATE_PATH,
            body,
            request.deadline_utc_ns,
            request.model_id,
        )
        if isinstance(result, LocalReply | LocalFailure):
            return result
        raise TypeError("LOCAL_RESULT")

    async def tags(self) -> LocalTags | LocalFailure:
        result = await self._exchange("GET", TAGS_PATH, None, None, None)
        if isinstance(result, LocalTags | LocalFailure):
            return result
        raise TypeError("LOCAL_RESULT")

    async def _attempt(
        self,
        attempt: _Attempt,
        method: str,
        path: str,
        body: bytes | None,
    ) -> bytes | LocalFailure:
        seconds = self._remaining(attempt.start, attempt.deadline)
        if seconds <= 0:
            return LocalFailure(BrainReason.TIMEOUT, "local_deadline")
        async with asyncio.timeout(seconds) as timer:
            attempt.timer = timer
            if self._remaining(attempt.start, attempt.deadline) <= 0:
                return LocalFailure(BrainReason.TIMEOUT, "local_deadline")
            self._client.cookies.clear()
            outbound = httpx2.Request(
                method,
                BASE_URL + path,
                content=body,
                headers={
                    "Accept": "application/json",
                    "Accept-Encoding": "identity",
                    "Content-Type": "application/json",
                },
            )
            attempt.response = await self._client.send(
                outbound,
                stream=True,
                auth=None,
                follow_redirects=False,
            )
            return await self._read(attempt)

    async def _retire(self, attempt: _Attempt) -> BaseException | None:
        if attempt.response is None:
            return None
        first: BaseException | None = None
        resources = [attempt.iterator, attempt.response]
        for resource in resources:
            close = getattr(resource, "aclose", None)
            if close is None:
                continue
            try:
                left = self._remaining(attempt.start, attempt.deadline)
                expired = attempt.timer is not None and attempt.timer.expired()
                if left <= 0 or expired:
                    return first or TimeoutError("local cleanup budget exhausted")
                async with asyncio.timeout(min(left, _CLEANUP_SECONDS)):
                    await close()
            except BaseException as exc:  # noqa: BLE001 - preserve primary and attempt both owned resources
                if isinstance(exc, asyncio.CancelledError):
                    attempt.cancellation = exc
                if first is None:
                    first = exc
        return first

    def _finished(
        self,
        primary: bytes | LocalFailure,
        error: BaseException | None,
        close_error: BaseException | None,
        attempt: _Attempt,
        model: str | None,
    ) -> LocalReply | LocalTags | LocalFailure:
        task = asyncio.current_task()
        if task is not None and task.cancelling() > attempt.cancel_count:
            original = _cancel_context(error) if error is not None else None
            error = original or attempt.cancellation or asyncio.CancelledError()
        elif attempt.timer is not None and attempt.timer.expired():
            error = None
            primary = LocalFailure(BrainReason.TIMEOUT, "local_timeout")
        if error is not None:
            if close_error is not None:
                error.add_note("local response cleanup incomplete; adapter disabled")
            raise error
        if isinstance(close_error, asyncio.CancelledError):
            raise close_error
        if close_error is not None:
            if isinstance(primary, LocalFailure):
                return replace(primary, cleanup_failed=True)
            return LocalFailure(BrainReason.CLI_ERROR, "local_cleanup", cleanup_failed=True)
        parsed = (
            (parse_generate(primary, model) if model is not None else parse_tags(primary))
            if isinstance(primary, bytes)
            else primary
        )
        try:
            left = self._remaining(attempt.start, attempt.deadline)
        except ValueError:
            return LocalFailure(BrainReason.CLI_ERROR, "local_clock")
        return LocalFailure(BrainReason.TIMEOUT, "local_deadline") if left <= 0 else parsed

    async def _exchange(
        self,
        method: str,
        path: str,
        body: bytes | None,
        requested_deadline: int | None,
        model: str | None,
    ) -> LocalReply | LocalTags | LocalFailure:
        if self._closed or self._cleanup_failed:
            return LocalFailure(BrainReason.DISABLED, "local_unusable", self._cleanup_failed)
        if self._busy:
            return LocalFailure(BrainReason.SLOT_BUSY, "local_busy")
        self._busy = True
        primary: bytes | LocalFailure = LocalFailure(BrainReason.CLI_ERROR, "local_http")
        error: BaseException | None = None
        attempt: _Attempt | None = None
        close_error: BaseException | None = None
        try:
            start = self._time()
            deadline = min(
                start[0] + self._limits.timeout_s * _SECOND,
                requested_deadline if requested_deadline is not None else MAX_INT64,
            )
            task = asyncio.current_task()
            attempt = _Attempt(
                start, deadline, cancel_count=0 if task is None else task.cancelling()
            )
            primary = await self._attempt(attempt, method, path, body)
        except (TimeoutError, httpx2.TimeoutException):
            primary = LocalFailure(BrainReason.TIMEOUT, "local_timeout")
        except httpx2.RequestError:
            primary = LocalFailure(BrainReason.NETWORK_UNREACHABLE, "local_network")
        except (ValueError, TypeError):
            primary = LocalFailure(BrainReason.CLI_ERROR, "local_clock_or_http")
        except BaseException as exc:  # noqa: BLE001 - re-raised after bounded response retirement
            error = exc
        finally:
            if attempt is not None:
                close_error = await self._retire(attempt)
            if close_error is not None:
                self._cleanup_failed = True
            self._client.cookies.clear()
        try:
            if attempt is None:
                if error is not None:
                    raise error
                return primary
            return self._finished(primary, error, close_error, attempt, model)
        finally:
            self._busy = False

    def _headers_failure(self, response: httpx2.Response) -> LocalFailure | None:
        if "set-cookie" in response.headers:
            return LocalFailure(BrainReason.LOCKDOWN_VIOLATION, "local_cookie")
        if response.status_code != _HTTP_OK:
            reason = (
                BrainReason.OVERLOADED
                if response.status_code == _HTTP_OVERLOADED
                else BrainReason.CLI_ERROR
            )
            return LocalFailure(reason, "local_http_status")
        if (
            response.headers.get("content-type", "").split(";", 1)[0].strip().lower()
            != "application/json"
            or response.headers.get("content-encoding", "identity").lower() != "identity"
        ):
            return LocalFailure(BrainReason.INVALID_OUTPUT, "local_content_type")
        return None

    async def _read(self, attempt: _Attempt) -> bytes | LocalFailure:
        response = attempt.response
        if response is None:
            return LocalFailure(BrainReason.CLI_ERROR, "local_http")
        failure = self._headers_failure(response)
        if failure is not None:
            return failure
        chunks: list[bytes] = []
        size = 0
        # AsyncByteStream is the public raw stream; explicit close below preserves errors.
        if not isinstance(response.stream, httpx2.AsyncByteStream):
            return LocalFailure(BrainReason.INVALID_OUTPUT, "local_body_type")
        iterator = response.stream.__aiter__()
        attempt.iterator = iterator
        async for chunk in iterator:
            if type(chunk) is not bytes:
                return LocalFailure(BrainReason.INVALID_OUTPUT, "local_body_type")
            size += len(chunk)
            if size > self._limits.max_response_bytes:
                return LocalFailure(BrainReason.OUTPUT_TOO_LARGE, "local_response_size")
            chunks.append(chunk)
        return b"".join(chunks)

    async def aclose(self) -> None:
        if self._busy:
            raise RuntimeError("LOCAL_BUSY")
        if self._closed:
            if self._cleanup_failed:
                raise RuntimeError("LOCAL_CLEANUP_INCOMPLETE")
            return
        prior_debt = self._cleanup_failed
        self._busy = True
        try:
            async with asyncio.timeout(_CLEANUP_SECONDS):
                await self._client.aclose()
        except BaseException:
            self._cleanup_failed = True
            raise
        else:
            self._closed = True
        finally:
            self._busy = False
        if prior_debt:
            raise RuntimeError("LOCAL_CLEANUP_INCOMPLETE")

    async def __aenter__(self) -> Self:
        if self._closed or self._cleanup_failed:
            raise RuntimeError("LOCAL_UNUSABLE")
        return self

    async def __aexit__(
        self,
        kind: type[BaseException] | None,
        error: BaseException | None,
        traceback: object,
    ) -> None:
        try:
            await self.aclose()
        except asyncio.CancelledError:
            # A new cancellation during cleanup still belongs to the caller.
            raise
        except BaseException:
            if error is None:
                raise
            error.add_note("local client cleanup incomplete; adapter disabled")
