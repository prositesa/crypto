"""Actual worker CLI/pipe/Core-prefilter path with a test-only inference ABI.

The child executes the production entrypoint and codecs. Only its CpuBackend
constructor is replaced inside this test fixture; these tests claim neither real
weights/inference nor the separately owned installed Lab UID/profile admission.
"""

import asyncio
import hashlib
import io
import os
import sys
from collections.abc import Awaitable
from dataclasses import replace
from decimal import Decimal
from pathlib import Path
from typing import Final, cast

import pytest

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.domain.test_news_sentiment import model, observation, request
from trader.intel.model_client import ModelClient
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.clock import NS_PER_MS, NS_PER_S, ManualClock, SystemClock
from trader_domain.news_sentiment import (
    ClassificationRequest,
    LogitObservation,
    ModelWorkerFault,
    NewsBudget,
    NewsItem,
)
from trader_lab.chronos import CPU_TORCH_VERSION, RuntimeWheel
from trader_lab.finbert import CpuBackend, SentimentFile, SentimentLocalManifest
from trader_lab.model_worker import load_manifest, serve

FRAME: Final = 16_384
WAIT_S: Final = FUNCTIONAL_JOURNAL_WAIT_MS / 1000
WAIT_NS: Final = FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
CHILD: Final = """
from trader_lab import model_worker
from trader_domain.news_sentiment import LogitObservation
from decimal import Decimal

class FixtureBackend:
    loaded = False
    def __init__(self, directory, manifest, *, threads):
        if self.loaded or threads != 1:
            raise RuntimeError("fixture backend must load once with its explicit allocation")
        type(self).loaded = True
        self.model = manifest.model
        self.runtime_sha256 = manifest.sha256

    def classify(self, request):
        if request.model != self.model:
            raise ValueError("fixture model mismatch")
        return LogitObservation(
            request_ref=request.request_ref,
            content_sha256=request.item.content_sha256,
            model_revision=self.model.revision,
            artifact_sha256=self.model.artifact_sha256,
            tokenizer_sha256=self.model.tokenizer_sha256,
            runtime_sha256=self.runtime_sha256,
            logits=(Decimal(0), Decimal(0), Decimal(2)),
            tokens_used=7, truncated=False,
        )

model_worker.CpuBackend = FixtureBackend
raise SystemExit(model_worker.main())
"""


def _run(scenario: Awaitable[None]) -> None:
    async def bounded() -> None:
        await asyncio.wait_for(scenario, WAIT_S)

    asyncio.run(bounded())


def _manifest(path: Path) -> SentimentLocalManifest:
    files = (
        SentimentFile("config.json", 1, "1" * 64),
        SentimentFile("model.safetensors", 1, "2" * 64),
        SentimentFile("tokenizer.json", 1, "3" * 64),
        SentimentFile("tokenizer_config.json", 1, "4" * 64),
    )
    tokenizer = [(row.name, row.size, row.sha256) for row in files[2:]]
    identity = replace(
        model(), tokenizer_sha256=hashlib.sha256(canonical_bytes(tokenizer)).hexdigest()
    )
    wheels = tuple(
        RuntimeWheel(package, version, "5" * 64)
        for package, version in (
            ("torch", CPU_TORCH_VERSION),
            ("transformers", "4.57.1"),
            ("safetensors", "0.6.2"),
            ("tokenizers", "0.22.1"),
        )
    )
    result = SentimentLocalManifest(model=identity, files=files, runtime_wheels=wheels)
    path.write_bytes(
        canonical_bytes(
            {
                "model": identity.to_record(),
                "files": [(row.name, row.size, row.sha256) for row in files],
                "runtime_wheels": [(row.package, row.version, row.sha256) for row in wheels],
            }
        )
    )
    return result


def _arguments(path: Path) -> tuple[str, ...]:
    return (
        "--model-directory",
        str(path.parent),
        "--manifest",
        str(path),
        "--uid",
        str(os.geteuid()),
        "--input-fd",
        "0",
        "--output-fd",
        "1",
        "--threads",
        "1",
        "--max-manifest-bytes",
        str(FRAME),
        "--max-request-bytes",
        str(FRAME),
        "--max-response-bytes",
        str(FRAME),
    )


async def _launch(path: Path) -> asyncio.subprocess.Process:
    compile(CHILD, "model-worker-fixture", "exec")
    return await asyncio.create_subprocess_exec(
        sys.executable,
        "-I",
        "-c",
        CHILD,
        *_arguments(path),
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.DEVNULL,
        limit=FRAME,
    )


async def _reap(child: asyncio.subprocess.Process) -> None:
    if child.returncode is None:
        child.kill()
    await asyncio.wait_for(child.wait(), WAIT_S)


def test_real_cli_connection_classifies_two_items_through_core_prefilter(tmp_path: Path) -> None:
    async def scenario() -> None:
        path = tmp_path / "manifest.json"
        manifest = _manifest(path)
        child = await _launch(path)
        clock = SystemClock()
        deadline = clock.monotonic_ns() + 2 * WAIT_NS
        cleanup = clock.monotonic_ns() + 3 * WAIT_NS

        async def retire_worker(deadline_ns: int) -> None:
            if child.returncode is None:
                child.terminate()
            await asyncio.wait_for(child.wait(), (deadline_ns - clock.monotonic_ns()) / NS_PER_S)

        assert child.stdout is not None
        assert child.stdin is not None
        client = ModelClient(
            child.stdout,
            child.stdin,
            model=manifest.model,
            runtime_sha256=manifest.sha256,
            worker_uid=os.geteuid(),
            worker_pid=child.pid,
            clock=clock,
            max_request_bytes=FRAME,
            max_response_bytes=FRAME,
            retained_results=2,
            retire_worker=retire_worker,
        )
        try:
            ready = await client.start(deadline_ns=deadline)
            assert ready.worker_pid == child.pid
            assert ready.runtime_sha256 == manifest.sha256
            cutoff = clock.now_utc_ns()
            items = tuple(
                NewsItem(
                    item_id=f"news:{index}",
                    source_id="source:one",
                    text=f"Revenue was flat {index}.",
                    language="en",
                    received_utc_ns=cutoff,
                    published_utc_ns=None,
                )
                for index in range(2)
            )
            batch = await client.prefilter(
                budget=NewsBudget(
                    max_items=2,
                    max_history_items=2,
                    max_item_chars=1024,
                    max_wire_bytes=FRAME,
                    max_selected_items=2,
                )
            ).process(items, as_of_utc_ns=cutoff, deadline_ns=deadline, cleanup_deadline_ns=cleanup)
            assert batch.state == "COMPLETE"
            assert len(batch.completed) == 2
            assert len(batch.delivery.items) == 2
            for item in items:
                original = ClassificationRequest(
                    item=item, model=manifest.model, as_of_utc_ns=cutoff, deadline_ns=deadline
                )
                audit = client.completed(original.request_ref)
                assert audit is not None
                assert audit.observation.runtime_sha256 == manifest.sha256
                assert audit.observation.tokens_used == 7
            assert child.returncode is None
            await client.close(deadline_ns=cleanup)
            assert child.returncode is not None
        finally:
            await _reap(child)

    _run(scenario())


def test_real_cli_returns_visible_fault_and_exits_for_malformed_jsonl(tmp_path: Path) -> None:
    async def scenario() -> None:
        path = tmp_path / "manifest.json"
        _manifest(path)
        child = await _launch(path)
        try:
            assert child.stdout is not None
            assert child.stdin is not None
            ready = loads_strict(await asyncio.wait_for(child.stdout.readline(), WAIT_S))
            assert isinstance(ready, dict)
            assert ready["worker_pid"] == child.pid
            child.stdin.write(b'{"item":1,"item":2}\n')
            await child.stdin.drain()
            fault = ModelWorkerFault.from_record(
                loads_strict(await asyncio.wait_for(child.stdout.readline(), WAIT_S))
            )
            assert fault.code == "CanonicalJsonError"
            assert fault.request_ref is None
            assert await asyncio.wait_for(child.wait(), WAIT_S) == 1
        finally:
            await _reap(child)

    _run(scenario())


def test_manifest_decoder_retains_actual_native_identity_and_rejects_extra_fields(
    tmp_path: Path,
) -> None:
    path = tmp_path / "manifest.json"
    expected = _manifest(path)
    assert load_manifest(path, max_bytes=FRAME) == expected
    assert load_manifest(path, max_bytes=FRAME).sha256 == expected.sha256
    value = loads_strict(path.read_bytes())
    assert isinstance(value, dict)
    value["family"] = "invented"
    path.write_bytes(canonical_bytes(value))
    with pytest.raises(ValueError, match="fields"):
        load_manifest(path, max_bytes=FRAME)


def test_worker_retains_actual_late_observation_instead_of_fabricating_timeout_logits() -> None:
    clock = ManualClock(100)
    req = request()

    class LateBackend:
        runtime_sha256 = observation(req).runtime_sha256

        def classify(self, value: ClassificationRequest) -> LogitObservation:
            clock.advance_ns(value.deadline_ns + 1)
            return replace(observation(value), logits=(Decimal(0), Decimal(0), Decimal(2)))

    reader = io.BytesIO(canonical_bytes(req.to_record()) + b"\n")
    writer = io.BytesIO()
    assert (
        serve(
            reader,
            writer,
            cast("CpuBackend", LateBackend()),
            model=req.model,
            clock=clock,
            max_request_bytes=FRAME,
            max_response_bytes=FRAME,
        )
        == 0
    )
    frames = writer.getvalue().splitlines()
    assert len(frames) == 2
    returned = LogitObservation.from_record(loads_strict(frames[1]))
    assert returned.request_ref == req.request_ref
    assert returned.logits == (Decimal(0), Decimal(0), Decimal(2))
    assert clock.monotonic_ns() > req.deadline_ns
