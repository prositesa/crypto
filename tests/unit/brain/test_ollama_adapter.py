"""B14 DOC/SYNTHETIC controls; no Ollama endpoint or model is used."""

import asyncio
import hashlib
import json
from collections.abc import AsyncIterator
from pathlib import Path

import httpx2
import pytest

from trader_domain.brain_catalog import Role
from trader_domain.brain_ids import pack_ref_of
from trader_domain.brain_outputs import schema_bytes
from trader_domain.brain_wire import BrainCallRequest, BrainReason, CallPurpose
from trader_domain.clock import ManualClock
from trader_harness.providers.local import ollama

FIXTURES = Path(__file__).resolve().parents[2] / "fixtures/ollama"
GENERATE_SHA = "0c566eddcb26af0cac572b923e0772ccda159819606dabf2e3c2abed41cee13a"
TAGS_SHA = "781011f0a91b78d7003008dc19fe0a9b5c2b4b5a620635f21741bfa3a8e6e192"
DISTILLED = "hf.co/mradermacher/DeepSeek-V4-Pro-Qwen3.5-4B-GGUF:Q4_K_M"
GEMMA = "gemma4:e4b"
RETIRED_QWEN = "qwen3.5:2b-q4_K_M"


def test_original_role_and_purpose_literals_are_pinned() -> None:
    assert Role.FORECASTER == "FORECASTER"
    assert Role.SCREENER == "SCREENER"
    assert Role.BULL == "BULL"
    assert Role.BEAR == "BEAR"
    assert Role.RISK == "RISK"
    assert Role.PORTFOLIO == "PORTFOLIO"
    assert Role.FINAL == "FINAL"
    assert CallPurpose.DECISION == "DECISION"


def _limits(**changes: int) -> ollama.LocalLimits:
    return ollama.LocalLimits(
        **{
            "num_thread": 2,
            "num_ctx": 4096,
            "num_predict": 128,
            "timeout_s": 60,
            "max_response_bytes": 8192,
            **changes,
        }
    )


def _call(**changes: object) -> BrainCallRequest:
    pack = "a" * 64
    fields = {
        "request_id": "req_" + "0" * 26,
        "cycle_id": "cyc_" + "0" * 26,
        "role": Role.FORECASTER,
        "purpose": CallPurpose.DECISION,
        "output_schema_id": "brain.forecast.v1",
        "pack_sha256": pack,
        "pack_ref": pack_ref_of(pack),
        "system_text": "system-only",
        "user_text": "user-only",
        "model_id": "llama3.2:3b",
        "account_id": "acc_" + "0" * 26,
        "deadline_utc_ns": 61_000_000_000,
        **changes,
    }
    return BrainCallRequest.model_validate(fields, strict=True)


def _data(name: str = "synthetic-generate.json") -> bytes:
    data = (FIXTURES / name).read_bytes()
    expected = GENERATE_SHA if name == "synthetic-generate.json" else TAGS_SHA
    assert hashlib.sha256(data).hexdigest() == expected
    return data


def _changed(**values: object) -> bytes:
    data = json.loads(_data())
    data.update(values)
    return json.dumps(data).encode()


def _local_reply() -> bytes:
    return _changed(model="llama3.2:3b:local")


class Body(httpx2.AsyncByteStream):
    def __init__(
        self,
        chunks: tuple[bytes, ...],
        *,
        read_error: Exception | None = None,
        close_error: Exception | None = None,
        wait: asyncio.Event | None = None,
        entered: asyncio.Event | None = None,
    ) -> None:
        self.chunks = chunks
        self.read_error = read_error
        self.close_error = close_error
        self.wait = wait
        self.entered = entered
        self.closed = 0

    async def __aiter__(self) -> AsyncIterator[bytes]:
        if self.entered is not None:
            self.entered.set()
        if self.wait is not None:
            await self.wait.wait()
        if self.read_error is not None:
            raise self.read_error
        for chunk in self.chunks:
            yield chunk

    async def aclose(self) -> None:
        self.closed += 1
        if self.close_error is not None:
            raise self.close_error


class ClosingTransport(httpx2.AsyncBaseTransport):
    def __init__(self, body: Body, *, fail: bool) -> None:
        self.body = body
        self.fail = fail
        self.closed = 0

    async def handle_async_request(self, _request: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(200, headers={"Content-Type": "application/json"}, stream=self.body)

    async def aclose(self) -> None:
        self.closed += 1
        if self.fail:
            raise OSError("synthetic close refusal")


class FinalizingBody(Body):
    def __init__(
        self,
        chunks: tuple[bytes, ...],
        *,
        fail_finally: bool = False,
        wait: asyncio.Event | None = None,
        entered: asyncio.Event | None = None,
    ) -> None:
        super().__init__(chunks, wait=wait, entered=entered)
        self.finalized = 0
        self.fail_finally = fail_finally

    async def __aiter__(self) -> AsyncIterator[bytes]:
        try:
            async for chunk in super().__aiter__():
                yield chunk
        finally:
            self.finalized += 1
            if self.fail_finally:
                raise OSError("synthetic iterator finalization")


def test_documented_request_is_exact_and_only_a_candidate() -> None:
    request = _call()
    value = json.loads(ollama.generate_body(request, _limits()))
    assert value == {
        "model": "llama3.2:3b:local",
        "prompt": "user-only",
        "system": "system-only",
        "format": json.loads(schema_bytes("brain.forecast.v1")),
        "stream": False,
        "think": False,
        "keep_alive": -1,
        "options": {"num_thread": 2, "num_ctx": 4096, "num_predict": 128},
    }
    assert value["format"]["properties"]["schema_id"]["enum"] == ["brain.forecast.v1"]
    # Coupling to the unchanged original B2 schema; its own tests own schema correctness.
    encoded = json.dumps(value["format"], sort_keys=True, separators=(",", ":")).encode()
    assert hashlib.sha256(encoded).hexdigest() == (
        "eda1676c9a13d929acea4583c4a7eb4d5ecb1adf19f57f9a3c5cfd6e8210acbd"
    )
    assert ollama.PREPARED_MODELS == ("llama3.2:3b", DISTILLED, GEMMA)
    assert ollama.MODELS == ("llama3.2:3b",)
    assert (ollama.BASE_URL, ollama.GENERATE_PATH, ollama.TAGS_PATH) == (
        "http://127.0.0.1:11434",
        "/api/generate",
        "/api/tags",
    )
    assert ollama.GENERATE_METHOD == "POST"
    assert (ollama.MAX_RESPONSE_BYTES, ollama.MAX_ANSWER_BYTES, ollama.MAX_TAGS) == (
        4194304,
        65536,
        128,
    )
    assert ollama._CLEANUP_SECONDS == 5


@pytest.mark.parametrize("role", [Role.BULL, Role.BEAR, Role.RISK, Role.PORTFOLIO, Role.FINAL])
def test_local_request_refuses_other_roles(role: Role) -> None:
    with pytest.raises(ValueError, match="LOCAL_REQUEST"):
        ollama.generate_body(_call(role=role), _limits())


@pytest.mark.parametrize("role", [Role.FORECASTER, Role.SCREENER])
def test_source_prepared_llama_and_local_roles(role: Role) -> None:
    assert (
        json.loads(ollama.generate_body(_call(role=role), _limits()))["model"]
        == "llama3.2:3b:local"
    )


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("num_thread", 0),
        ("num_thread", 17),
        ("num_ctx", True),
        ("num_ctx", 131073),
        ("num_predict", 32769),
        ("timeout_s", 59),
        ("timeout_s", 901),
        ("max_response_bytes", 4194305),
    ],
)
def test_limits_are_explicit_and_bounded(field: str, value: int) -> None:
    with pytest.raises(ValueError, match="LOCAL_LIMITS"):
        _limits(**{field: value})


def test_request_revalidates_unsafe_models_and_wrong_schema() -> None:
    for changes in (
        {"model_id": "llama3.2:latest"},
        {"model_id": "llama3.2:3b:local"},
        {"model_id": "llama3.2:3b:cloud"},
        {"model_id": DISTILLED},
        {"model_id": GEMMA},
        {"model_id": RETIRED_QWEN},
        {"output_schema_id": "brain.decision.v1"},
        {"deadline_utc_ns": True},
        {"role": "FORECASTER"},
    ):
        request = _call().model_copy(update=changes)
        with pytest.raises(ValueError, match=r"LOCAL_REQUEST|validation error"):
            ollama.generate_body(request, _limits())


def test_synthetic_response_exposes_candidate_text_and_known_usage_only() -> None:
    reply = ollama.parse_generate(_data(), "llama3.2:3b")
    assert type(reply) is ollama.LocalReply
    assert reply.answer_json == '{"schema_id":"brain.forecast.v1"}'
    assert reply.model_reported == "llama3.2:3b"
    assert reply.response_sha256 == GENERATE_SHA
    assert reply.usage.input_tokens == 11
    assert reply.usage.output_tokens == 7
    assert reply.usage.cached_input_tokens is None
    assert reply.usage.reasoning_tokens is None
    assert reply.usage.cost_usd_estimate is None


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("done", 1),
        ("done", False),
        ("done_reason", "length"),
        ("model", "other"),
        ("response", []),
        ("response", "{} trailing"),
        ("eval_count", True),
        ("eval_count", -1),
        ("eval_count", 9223372036854775808),
        ("eval_count", 1.0),
        ("thinking", "hidden"),
        ("remote_host", "https://elsewhere"),
        ("tool_calls", [{"function": {"name": "read"}}]),
        ("unknown", True),
    ],
)
def test_synthetic_envelope_corruption_never_produces_answer(field: str, value: object) -> None:
    result = ollama.parse_generate(_changed(**{field: value}), "llama3.2:3b")
    assert type(result) is ollama.LocalFailure


@pytest.mark.parametrize(
    ("metadata", "reason"),
    [
        ({"tool_calls": ["synthetic-event"]}, BrainReason.LOCKDOWN_VIOLATION),
        ({"remote_host": "synthetic-host"}, BrainReason.LOCKDOWN_VIOLATION),
        ({"remote_model": "synthetic-model"}, BrainReason.LOCKDOWN_VIOLATION),
        ({"thinking": "synthetic-text"}, BrainReason.LOCKDOWN_VIOLATION),
        ({"tool_calls": [], "remote_host": ""}, BrainReason.INVALID_OUTPUT),
    ],
)
def test_generate_classifies_mixed_metadata(
    metadata: dict[str, object], reason: BrainReason
) -> None:
    result = ollama.parse_generate(_changed(extra_field=True, **metadata), "llama3.2:3b")
    assert isinstance(result, ollama.LocalFailure)
    assert result.reason is reason


@pytest.mark.parametrize(
    "raw",
    [
        b"{}{}",
        b'{"done":true,"done":true}',
        b'{"x":NaN}',
        b"\xff",
        b'{"x":"\\ud800"}',
        b"[" * 40 + b"]" * 40,
    ],
)
def test_strict_json_refuses_ambiguous_or_invalid_bytes(raw: bytes) -> None:
    assert type(ollama.parse_generate(raw, "llama3.2:3b")) is ollama.LocalFailure


def test_synthetic_tags_are_reported_inventory_only() -> None:
    result = ollama.parse_tags(_data("synthetic-tags.json"))
    assert result == ollama.LocalTags((ollama.LocalModel("llama3.2:3b", "a" * 64, 2019393189),))
    rows = json.loads(_data("synthetic-tags.json"))
    rows["models"].append(rows["models"][0])
    assert type(ollama.parse_tags(json.dumps(rows).encode())) is ollama.LocalFailure


def test_tags_include_exact_selected_inventory_without_admitting_held_models() -> None:
    data = json.loads(_data("synthetic-tags.json"))
    # Synthetic reported inventory, including Gemma's public descriptor total;
    # these rows do not claim installation, native rendering or inference.
    for name, size in (
        (DISTILLED, 123),
        (GEMMA, 6_583_656_505),
        (RETIRED_QWEN, 123),
        (DISTILLED + ":local", 123),
        (DISTILLED.lower(), 123),
        (GEMMA + ":local", 123),
        (GEMMA + ":cloud", 123),
        (GEMMA.upper(), 123),
    ):
        data["models"].append(
            {
                "name": name,
                "model": name,
                "modified_at": "2026-12-01T00:00:00Z",
                "size": size,
                "digest": "b" * 64,
            }
        )

    async def exercise() -> None:
        requests: list[str] = []

        def handle(request: httpx2.Request) -> httpx2.Response:
            requests.append(request.method)
            return httpx2.Response(
                200,
                headers={"Content-Type": "application/json"},
                stream=Body((json.dumps(data).encode(),)),
            )

        async with ollama.OllamaAdapter(
            _limits(), ManualClock(1), transport=httpx2.MockTransport(handle)
        ) as adapter:
            inventory = await adapter.tags()
            assert isinstance(inventory, ollama.LocalTags)
            assert tuple(row.name for row in inventory.models) == ("llama3.2:3b", DISTILLED, GEMMA)
            assert inventory.models[-1].size == 6_583_656_505
            for model in (
                DISTILLED,
                GEMMA,
                RETIRED_QWEN,
                DISTILLED + ":local",
                DISTILLED.lower(),
                GEMMA + ":local",
                GEMMA + ":cloud",
                GEMMA.upper(),
                "llama3.2:3b:local",
                "llama3.2:3b:cloud",
            ):
                request = _call().model_copy(update={"model_id": model})
                assert await adapter.generate(request) == ollama.LocalFailure(
                    BrainReason.INVALID_OUTPUT, "local_request"
                )
        assert requests == ["GET"]

    asyncio.run(exercise())


@pytest.mark.parametrize("model", [DISTILLED, GEMMA, RETIRED_QWEN])
@pytest.mark.parametrize("suffix", ["", ":local"])
def test_unprepared_generation_responses_remain_refused(model: str, suffix: str) -> None:
    expected = model + suffix
    assert ollama.parse_generate(_changed(model=expected), expected) == ollama.LocalFailure(
        BrainReason.INVALID_OUTPUT, "local_envelope"
    )


@pytest.mark.parametrize(
    ("metadata", "reason"),
    [
        ({"remote_host": "synthetic-host"}, BrainReason.LOCKDOWN_VIOLATION),
        ({"remote_model": "synthetic-model"}, BrainReason.LOCKDOWN_VIOLATION),
        ({"remote_model": ""}, BrainReason.INVALID_OUTPUT),
    ],
)
def test_tags_classifies_mixed_metadata(metadata: dict[str, object], reason: BrainReason) -> None:
    data = json.loads(_data("synthetic-tags.json"))
    data["models"][0].update(extra_field=True, **metadata)
    data["models"].insert(0, {"extra_field": True})
    data["extra_field"] = True
    result = ollama.parse_tags(json.dumps(data).encode())
    assert isinstance(result, ollama.LocalFailure)
    assert result.reason is reason


@pytest.mark.parametrize(
    ("model", "echo", "accepted"),
    [
        ("llama3.2:3b", "llama3.2:3b:local", True),
        ("llama3.2:3b", "llama3.2:3b", False),
        ("llama3.2:3b", "llama3.2:3b:cloud", False),
        ("llama3.2:3b", RETIRED_QWEN + ":local", False),
        ("llama3.2:3b", DISTILLED + ":local", False),
        ("llama3.2:3b", GEMMA + ":local", False),
        ("llama3.2:3b", "Llama3.2:3b:local", False),
    ],
)
def test_generation_requires_exact_local_echo(model: str, echo: str, accepted: bool) -> None:
    async def exercise() -> None:
        raw = _changed(model=echo)

        def handle(request: httpx2.Request) -> httpx2.Response:
            assert json.loads(request.content)["model"] == model + ":local"
            return httpx2.Response(
                200, headers={"Content-Type": "application/json"}, stream=Body((raw,))
            )

        async with ollama.OllamaAdapter(
            _limits(), ManualClock(1), transport=httpx2.MockTransport(handle)
        ) as adapter:
            result = await adapter.generate(_call(model_id=model))
        if accepted:
            assert isinstance(result, ollama.LocalReply)
            assert result.model_reported == model
            assert result.response_sha256 == hashlib.sha256(raw).hexdigest()
        else:
            assert isinstance(result, ollama.LocalFailure)
            assert result.reason is BrainReason.INVALID_OUTPUT

    asyncio.run(exercise())


def test_actual_httpx_transport_uses_fixed_requests_without_cookies() -> None:
    async def exercise() -> None:
        calls: list[httpx2.Request] = []
        bodies: list[Body] = []

        def handle(request: httpx2.Request) -> httpx2.Response:
            calls.append(request)
            stream = Body(
                (_local_reply() if request.method == "POST" else _data("synthetic-tags.json"),)
            )
            bodies.append(stream)
            return httpx2.Response(200, headers={"Content-Type": "application/json"}, stream=stream)

        adapter = ollama.OllamaAdapter(
            _limits(), ManualClock(1_000_000_000), transport=httpx2.MockTransport(handle)
        )
        async with adapter:
            assert type(await adapter.generate(_call())) is ollama.LocalReply
            assert type(await adapter.tags()) is ollama.LocalTags
        assert [(r.method, str(r.url)) for r in calls] == [
            ("POST", "http://127.0.0.1:11434/api/generate"),
            ("GET", "http://127.0.0.1:11434/api/tags"),
        ]
        assert all("cookie" not in r.headers and "authorization" not in r.headers for r in calls)
        assert all(stream.closed == 1 for stream in bodies)
        assert json.loads(calls[0].content)["think"] is False

    asyncio.run(exercise())


def test_set_cookie_and_redirect_are_not_replayed_or_followed() -> None:
    async def exercise() -> None:
        calls: list[httpx2.Request] = []

        def handle(request: httpx2.Request) -> httpx2.Response:
            calls.append(request)
            headers = {"Content-Type": "application/json"}
            if len(calls) == 1:
                headers["Set-Cookie"] = "session=untrusted"
            return httpx2.Response(200, headers=headers, stream=Body((_local_reply(),)))

        adapter = ollama.OllamaAdapter(
            _limits(), ManualClock(1), transport=httpx2.MockTransport(handle)
        )
        async with adapter:
            first = await adapter.generate(_call())
            assert isinstance(first, ollama.LocalFailure)
            assert first.reason is BrainReason.LOCKDOWN_VIOLATION
            assert type(await adapter.generate(_call())) is ollama.LocalReply
        assert len(calls) == 2
        assert all("cookie" not in request.headers for request in calls)

    asyncio.run(exercise())


@pytest.mark.parametrize(
    ("status", "reason"),
    [(302, BrainReason.CLI_ERROR), (429, BrainReason.CLI_ERROR), (503, BrainReason.OVERLOADED)],
)
def test_http_status_never_borrows_subscription_quota(status: int, reason: BrainReason) -> None:
    async def exercise() -> None:
        calls = 0

        def handle(_request: httpx2.Request) -> httpx2.Response:
            nonlocal calls
            calls += 1
            return httpx2.Response(
                status, headers={"Location": "https://elsewhere"}, stream=Body((b"private",))
            )

        adapter = ollama.OllamaAdapter(
            _limits(), ManualClock(1), transport=httpx2.MockTransport(handle)
        )
        async with adapter:
            result = await adapter.generate(_call())
        assert isinstance(result, ollama.LocalFailure)
        assert result.reason is reason
        assert calls == 1

    asyncio.run(exercise())


def test_busy_call_and_close_refuse_until_original_cancel_cleanup() -> None:
    async def exercise() -> None:
        entered, wait = asyncio.Event(), asyncio.Event()
        stream = Body((_local_reply(),), entered=entered, wait=wait)
        adapter = ollama.OllamaAdapter(
            _limits(),
            ManualClock(1),
            transport=httpx2.MockTransport(
                lambda _request: httpx2.Response(
                    200, headers={"Content-Type": "application/json"}, stream=stream
                )
            ),
        )
        task = asyncio.create_task(adapter.generate(_call()))
        await entered.wait()
        result = await adapter.tags()
        assert isinstance(result, ollama.LocalFailure)
        assert result.reason is BrainReason.SLOT_BUSY
        with pytest.raises(RuntimeError, match="LOCAL_BUSY"):
            await adapter.aclose()
        task.cancel("original cancellation")
        with pytest.raises(asyncio.CancelledError, match="original cancellation"):
            await task
        assert stream.closed == 1
        assert not adapter.cleanup_failed
        await adapter.aclose()

    asyncio.run(exercise())


def test_failed_close_preserves_primary_and_forbids_reuse() -> None:
    async def exercise() -> None:
        stream = Body(
            (), read_error=httpx2.ReadError("not echoed"), close_error=OSError("not echoed")
        )
        adapter = ollama.OllamaAdapter(
            _limits(),
            ManualClock(1),
            transport=httpx2.MockTransport(
                lambda _request: httpx2.Response(
                    200, headers={"Content-Type": "application/json"}, stream=stream
                )
            ),
        )
        result = await adapter.generate(_call())
        assert isinstance(result, ollama.LocalFailure)
        assert result.reason is BrainReason.NETWORK_UNREACHABLE
        assert result.cleanup_failed
        assert adapter.cleanup_failed
        assert stream.closed == 1
        refused = await adapter.generate(_call())
        assert isinstance(refused, ollama.LocalFailure)
        assert refused.reason is BrainReason.DISABLED
        with pytest.raises(OSError, match=r"^not echoed$"):
            await adapter.aclose()

        assert adapter.cleanup_failed
        later = await adapter.generate(_call())
        assert isinstance(later, ollama.LocalFailure)
        assert later.reason is BrainReason.DISABLED

    asyncio.run(exercise())


def test_byte_cap_and_clock_deadline_refuse() -> None:
    async def exercise() -> None:
        clock = ManualClock(1)
        stream = Body((b"1234", b"5"))
        adapter = ollama.OllamaAdapter(
            _limits(max_response_bytes=4),
            clock,
            transport=httpx2.MockTransport(
                lambda _request: httpx2.Response(
                    200, headers={"Content-Type": "application/json"}, stream=stream
                )
            ),
        )
        async with adapter:
            result = await adapter.generate(_call())
            assert isinstance(result, ollama.LocalFailure)
            assert result.reason is BrainReason.OUTPUT_TOO_LARGE
            late = await adapter.generate(_call(deadline_utc_ns=1))
            assert isinstance(late, ollama.LocalFailure)
            assert late.reason is BrainReason.TIMEOUT
        assert stream.closed == 1

    asyncio.run(exercise())


def test_http_timeout_is_timeout_not_network_error() -> None:
    async def exercise() -> None:
        def handle(_request: httpx2.Request) -> httpx2.Response:
            raise httpx2.ReadTimeout("not echoed")

        adapter = ollama.OllamaAdapter(
            _limits(), ManualClock(1), transport=httpx2.MockTransport(handle)
        )
        async with adapter:
            result = await adapter.generate(_call())
        assert isinstance(result, ollama.LocalFailure)
        assert result.reason is BrainReason.TIMEOUT

    asyncio.run(exercise())


def test_successful_read_cannot_hide_response_close_failure() -> None:
    async def exercise() -> None:
        body = Body((_local_reply(),), close_error=OSError("synthetic close refusal"))
        adapter = ollama.OllamaAdapter(
            _limits(), ManualClock(1), transport=ClosingTransport(body, fail=False)
        )
        result = await adapter.generate(_call())
        assert result == ollama.LocalFailure(
            BrainReason.CLI_ERROR, "local_cleanup", cleanup_failed=True
        )
        assert adapter.cleanup_failed
        with pytest.raises(OSError, match=r"^synthetic close refusal$"):
            await adapter.aclose()

        assert adapter.cleanup_failed
        later = await adapter.generate(_call())
        assert isinstance(later, ollama.LocalFailure)
        assert later.reason is BrainReason.DISABLED

    asyncio.run(exercise())


def test_client_close_failure_never_becomes_a_closed_success() -> None:
    async def exercise() -> None:
        transport = ClosingTransport(Body((_local_reply(),)), fail=True)
        adapter = ollama.OllamaAdapter(_limits(), ManualClock(1), transport=transport)
        with pytest.raises(OSError, match="synthetic close refusal"):
            await adapter.aclose()
        assert transport.closed == 1
        assert adapter.cleanup_failed
        result = await adapter.generate(_call())
        assert isinstance(result, ollama.LocalFailure)
        assert result.reason is BrainReason.DISABLED

    asyncio.run(exercise())


def test_cancelled_read_preserves_cancellation_when_close_fails() -> None:
    async def exercise() -> None:
        entered, wait = asyncio.Event(), asyncio.Event()
        body = Body((), entered=entered, wait=wait, close_error=OSError("close failed"))
        adapter = ollama.OllamaAdapter(
            _limits(), ManualClock(1), transport=ClosingTransport(body, fail=False)
        )
        task = asyncio.create_task(adapter.generate(_call()))
        await entered.wait()
        task.cancel("owned original cancel")
        with pytest.raises(asyncio.CancelledError, match="owned original cancel"):
            await task
        assert adapter.cleanup_failed
        assert body.closed == 1
        with pytest.raises(OSError, match=r"^close failed$"):
            await adapter.aclose()

        assert adapter.cleanup_failed
        later = await adapter.generate(_call())
        assert isinstance(later, ollama.LocalFailure)
        assert later.reason is BrainReason.DISABLED

    asyncio.run(exercise())


def test_clock_regression_after_header_prevents_answer_and_records_debt() -> None:
    async def exercise() -> None:
        clock = ManualClock(100)
        body = Body((_local_reply(),))

        def handle(_request: httpx2.Request) -> httpx2.Response:
            clock._utc_ns = 99
            return httpx2.Response(200, headers={"Content-Type": "application/json"}, stream=body)

        adapter = ollama.OllamaAdapter(_limits(), clock, transport=httpx2.MockTransport(handle))
        result = await adapter.generate(_call())
        assert isinstance(result, ollama.LocalFailure)
        assert result.detail_code == "local_clock"
        assert not adapter.cleanup_failed
        assert body.closed == 1
        await adapter.aclose()

    asyncio.run(exercise())


@pytest.mark.parametrize(
    "headers",
    [
        {"Content-Type": "text/plain"},
        {"Content-Type": "application/json", "Content-Encoding": "gzip"},
    ],
)
def test_content_headers_refuse_before_body(headers: dict[str, str]) -> None:
    async def exercise() -> None:
        body = Body((), read_error=AssertionError("must not read"))
        adapter = ollama.OllamaAdapter(
            _limits(),
            ManualClock(1),
            transport=httpx2.MockTransport(
                lambda _request: httpx2.Response(200, headers=headers, stream=body)
            ),
        )
        async with adapter:
            result = await adapter.generate(_call())
        assert isinstance(result, ollama.LocalFailure)
        assert result.detail_code == "local_content_type"
        assert body.closed == 1

    asyncio.run(exercise())


def test_early_size_refusal_retires_actual_iterator_before_return() -> None:
    async def exercise() -> None:
        body = FinalizingBody((b"1234", b"5"))
        adapter = ollama.OllamaAdapter(
            _limits(max_response_bytes=4),
            ManualClock(1),
            transport=ClosingTransport(body, fail=False),
        )
        async with adapter:
            result = await adapter.generate(_call())
            assert isinstance(result, ollama.LocalFailure)
            assert result.reason is BrainReason.OUTPUT_TOO_LARGE
            assert body.finalized == 1
            assert body.closed == 1

    asyncio.run(exercise())


def test_iterator_finalizer_cannot_replace_external_cancellation() -> None:
    async def exercise() -> None:
        entered, wait = asyncio.Event(), asyncio.Event()
        body = FinalizingBody((), fail_finally=True, wait=wait, entered=entered)
        adapter = ollama.OllamaAdapter(
            _limits(), ManualClock(1), transport=ClosingTransport(body, fail=False)
        )
        task = asyncio.create_task(adapter.generate(_call()))
        await entered.wait()
        task.cancel("original despite iterator error")
        with pytest.raises(asyncio.CancelledError, match="original despite iterator error"):
            await task
        assert body.finalized == 1
        assert body.closed == 1
        assert adapter.cleanup_failed
        refused = await adapter.generate(_call())
        assert isinstance(refused, ollama.LocalFailure)
        assert refused.reason is BrainReason.DISABLED
        with pytest.raises(RuntimeError, match="LOCAL_CLEANUP_INCOMPLETE"):
            await adapter.aclose()

    asyncio.run(exercise())


def test_parser_work_is_included_in_final_clock_check(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def exercise() -> None:
        clock = ManualClock(1)
        original = ollama.parse_generate

        def slow_parse(raw: bytes, model: str) -> ollama.LocalReply | ollama.LocalFailure:
            result = original(raw, model)
            clock._utc_ns = 61_000_000_001
            return result

        monkeypatch.setattr(ollama, "parse_generate", slow_parse)
        adapter = ollama.OllamaAdapter(
            _limits(), clock, transport=ClosingTransport(Body((_local_reply(),)), fail=False)
        )
        async with adapter:
            result = await adapter.generate(_call())
        assert isinstance(result, ollama.LocalFailure)
        assert result.reason is BrainReason.TIMEOUT

    asyncio.run(exercise())


def test_cleanup_reserve_refuses_short_deadline_before_http() -> None:
    async def exercise() -> None:
        calls = 0

        def handle(_request: httpx2.Request) -> httpx2.Response:
            nonlocal calls
            calls += 1
            raise AssertionError("must not send")

        adapter = ollama.OllamaAdapter(
            _limits(), ManualClock(1), transport=httpx2.MockTransport(handle)
        )
        async with adapter:
            result = await adapter.generate(_call(deadline_utc_ns=5_000_000_001))
        assert isinstance(result, ollama.LocalFailure)
        assert result.reason is BrainReason.DEADLINE_TOO_SHORT
        assert calls == 0

    asyncio.run(exercise())


def test_original_request_mutation_does_not_change_retained_snapshot() -> None:
    async def exercise() -> None:
        request = _call()

        def handle(sent: httpx2.Request) -> httpx2.Response:
            request.__dict__["model_id"] = "qwen3.5:2b-q4_K_M"
            request.__dict__["deadline_utc_ns"] = 0
            assert json.loads(sent.content)["model"] == "llama3.2:3b:local"
            return httpx2.Response(
                200, headers={"Content-Type": "application/json"}, stream=Body((_local_reply(),))
            )

        adapter = ollama.OllamaAdapter(
            _limits(), ManualClock(1), transport=httpx2.MockTransport(handle)
        )
        async with adapter:
            result = await adapter.generate(request)
        assert type(result) is ollama.LocalReply
        assert result.model_reported == "llama3.2:3b"

    asyncio.run(exercise())


def test_own_timeout_with_failing_iterator_finally_keeps_timeout_and_debt(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def exercise() -> None:
        entered, wait = asyncio.Event(), asyncio.Event()
        body = FinalizingBody((), fail_finally=True, wait=wait, entered=entered)
        original = asyncio.timeout
        scopes: list[asyncio.Timeout] = []

        def recorded(delay: float | None) -> asyncio.Timeout:
            scope = original(delay)
            scopes.append(scope)
            return scope

        monkeypatch.setattr(asyncio, "timeout", recorded)
        adapter = ollama.OllamaAdapter(
            _limits(), ManualClock(1), transport=ClosingTransport(body, fail=False)
        )
        task = asyncio.create_task(adapter.generate(_call()))
        await entered.wait()
        # Reschedule the real owned timeout only after the body actually waits.
        scopes[0].reschedule(0)
        result = await task
        assert isinstance(result, ollama.LocalFailure)
        assert result.reason is BrainReason.TIMEOUT
        assert result.cleanup_failed
        assert body.finalized == 1
        assert body.closed == 1
        with pytest.raises(RuntimeError, match="LOCAL_CLEANUP_INCOMPLETE"):
            await adapter.aclose()

    asyncio.run(exercise())


def test_exhausted_monotonic_budget_retains_cleanup_until_explicit_close() -> None:
    async def exercise() -> None:
        clock = ManualClock(1)
        body = FinalizingBody((_local_reply(),))

        def handle(_request: httpx2.Request) -> httpx2.Response:
            clock._monotonic_ns = 60_000_000_000
            return httpx2.Response(200, headers={"Content-Type": "application/json"}, stream=body)

        adapter = ollama.OllamaAdapter(_limits(), clock, transport=httpx2.MockTransport(handle))
        result = await adapter.generate(_call())
        assert isinstance(result, ollama.LocalFailure)
        assert result.cleanup_failed
        assert body.closed == 0
        refused = await adapter.generate(_call())
        assert isinstance(refused, ollama.LocalFailure)
        assert refused.reason is BrainReason.DISABLED
        with pytest.raises(RuntimeError, match="LOCAL_CLEANUP_INCOMPLETE"):
            await adapter.aclose()
        assert body.closed == 1

    asyncio.run(exercise())


def test_cleanup_timeout_uses_remaining_original_monotonic_budget(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def exercise() -> None:
        clock = ManualClock(1)
        original = asyncio.timeout
        budgets: list[float | None] = []

        def traced(delay: float | None) -> asyncio.Timeout:
            budgets.append(delay)
            return original(delay)

        def handle(_request: httpx2.Request) -> httpx2.Response:
            clock._monotonic_ns = 58_000_000_000
            return httpx2.Response(
                200, headers={"Content-Type": "application/json"}, stream=Body((_local_reply(),))
            )

        monkeypatch.setattr(asyncio, "timeout", traced)
        adapter = ollama.OllamaAdapter(_limits(), clock, transport=httpx2.MockTransport(handle))
        async with adapter:
            assert type(await adapter.generate(_call())) is ollama.LocalReply
        assert budgets == [55.0, 2.0, 5]

    asyncio.run(exercise())


def test_failed_retained_cleanup_can_be_retried_by_explicit_owner() -> None:
    async def exercise() -> None:
        body = Body((_local_reply(),), close_error=OSError("retained close fails"))
        adapter = ollama.OllamaAdapter(
            _limits(), ManualClock(1), transport=ClosingTransport(body, fail=False)
        )
        result = await adapter.generate(_call())
        assert isinstance(result, ollama.LocalFailure)
        assert result.cleanup_failed
        with pytest.raises(OSError, match="retained close fails"):
            await adapter.aclose()
        assert body.closed == 2
        body.close_error = None
        with pytest.raises(RuntimeError, match="LOCAL_CLEANUP_INCOMPLETE"):
            await adapter.aclose()
        assert body.closed == 3
        refused = await adapter.generate(_call())
        assert isinstance(refused, ollama.LocalFailure)
        assert refused.reason is BrainReason.DISABLED

    asyncio.run(exercise())


def test_expired_unsent_call_leaves_no_cleanup_debt_and_next_call_works() -> None:
    async def exercise() -> None:
        calls = 0

        def handle(_request: httpx2.Request) -> httpx2.Response:
            nonlocal calls
            calls += 1
            return httpx2.Response(
                200, headers={"Content-Type": "application/json"}, stream=Body((_local_reply(),))
            )

        adapter = ollama.OllamaAdapter(
            _limits(), ManualClock(1), transport=httpx2.MockTransport(handle)
        )
        async with adapter:
            result = await adapter.generate(_call(deadline_utc_ns=1))
            assert result == ollama.LocalFailure(BrainReason.TIMEOUT, "local_deadline")
            assert not adapter.cleanup_failed
            assert calls == 0
            assert type(await adapter.generate(_call())) is ollama.LocalReply
            assert calls == 1

    asyncio.run(exercise())
