"""Real installed worker CLI/pipe/shared-client path with a test-only numeric backend ABI.

These controls execute the production entrypoint, closed driver, codecs and
transport; they do not claim weights, CPU dependencies or installed UID/NoNet.
"""

import asyncio
import io
import os
import sys
from dataclasses import replace
from pathlib import Path
from typing import Final

from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS
from tests.unit.domain.test_chronos_forecast import request
from tests.unit.intel.test_chronos import FakeBackend, manifest
from tests.unit.intel.test_chronos_client import FRAME
from tests.unit.intel.test_model_client import WAIT_S, _run
from trader.intel.chronos_client import ChronosClient
from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.chronos_forecast import ChronosWorkerReady, ForecastOutcome, ForecastStatus
from trader_domain.clock import NS_PER_MS, NS_PER_S, ManualClock, SystemClock
from trader_domain.news_sentiment import ModelWorkerFault
from trader_lab.model_worker import serve_chronos

WAIT_NS: Final = FUNCTIONAL_JOURNAL_WAIT_MS * NS_PER_MS
CHILD: Final = """
from trader_lab import model_worker

class FixtureBackend:
    loaded = False
    def __init__(self, directory, manifest, *, threads):
        if self.loaded or threads != 1:
            raise RuntimeError("fixture backend must load once")
        type(self).loaded = True
        self.runtime_sha256 = manifest.sha256
    def predict(self, request):
        if request.context[0].bar.volume != 1 or request.context[0].received_at_utc_ns != 100:
            raise ValueError("original candle/receipt was lost")
        return [[[1 + index / 100] * request.horizon for index in range(1, 10)]]

model_worker.ChronosCpuBackend = FixtureBackend
raise SystemExit(model_worker.main())
"""


async def launch(path: Path) -> asyncio.subprocess.Process:
    compile(CHILD, "chronos-worker-fixture", "exec")
    return await asyncio.create_subprocess_exec(
        sys.executable,
        "-I",
        "-c",
        CHILD,
        "--workload",
        "CHRONOS_BOLT",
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
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.DEVNULL,
        limit=FRAME,
    )


async def reap(child: asyncio.subprocess.Process) -> None:
    if child.returncode is None:
        child.kill()
    await asyncio.wait_for(child.wait(), WAIT_S)


def test_actual_chronos_cli_pipe_client_returns_numeric_data_bound_to_original_context(
    tmp_path: Path,
) -> None:
    async def scenario() -> None:
        path = tmp_path / "chronos-manifest.json"
        identity = manifest()
        path.write_bytes(canonical_bytes(identity.to_record()))
        child = await launch(path)
        clock = SystemClock()
        deadline = clock.monotonic_ns() + 2 * WAIT_NS
        cleanup = clock.monotonic_ns() + 3 * WAIT_NS

        async def retire_worker(deadline_ns: int) -> None:
            if child.returncode is None:
                child.terminate()
            await asyncio.wait_for(child.wait(), (deadline_ns - clock.monotonic_ns()) / NS_PER_S)

        assert child.stdout is not None
        assert child.stdin is not None
        client = ChronosClient(
            child.stdout,
            child.stdin,
            runtime_sha256=identity.sha256,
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
            assert ready.runtime_sha256 == identity.sha256
            for cycle in ("first-cycle", "second-cycle"):
                original = replace(request(), cycle_ref=cycle, deadline_monotonic_ns=deadline)
                result = await client.forecast(original)
                assert result.status is ForecastStatus.READY
                assert result.forecast is not None
                assert result.forecast.request == original
                await client.retire(original.input_sha256, deadline_ns=cleanup)
                audit = client.completed(original.input_sha256)
                assert audit is not None
                assert audit.current
                client.acknowledge(original.input_sha256)
            await client.close(deadline_ns=cleanup)
            assert child.returncode is not None
            assert client.worker_retired
        finally:
            await reap(child)

    _run(scenario())


def test_chronos_cli_uses_same_strict_bounded_fault_then_exit_path(tmp_path: Path) -> None:
    async def scenario() -> None:
        path = tmp_path / "chronos-manifest.json"
        path.write_bytes(canonical_bytes(manifest().to_record()))
        child = await launch(path)
        try:
            assert child.stdout is not None
            assert child.stdin is not None
            ready = ChronosWorkerReady.from_record(
                loads_strict(await asyncio.wait_for(child.stdout.readline(), WAIT_S))
            )
            assert ready.worker_pid == child.pid
            child.stdin.write(b'{"schema":1,"schema":2}\n')
            await child.stdin.drain()
            fault = ModelWorkerFault.from_record(
                loads_strict(await asyncio.wait_for(child.stdout.readline(), WAIT_S))
            )
            assert fault.code == "CanonicalJsonError"
            assert fault.request_ref is None
            assert await asyncio.wait_for(child.wait(), WAIT_S) == 1
        finally:
            await reap(child)

    _run(scenario())


def test_same_worker_loop_returns_actual_expired_numeric_outcome_without_inference() -> None:
    clock = ManualClock(100)
    clock.advance_ns(100)
    original = request()
    backend = FakeBackend()
    writer = io.BytesIO()
    assert (
        serve_chronos(
            io.BytesIO(canonical_bytes(original.to_record()) + b"\n"),
            writer,
            backend,
            clock=clock,
            max_request_bytes=FRAME,
            max_response_bytes=FRAME,
        )
        == 0
    )
    frames = writer.getvalue().splitlines()
    assert len(frames) == 2
    result = ForecastOutcome.from_record(loads_strict(frames[1]), request=original)
    assert result.status is ForecastStatus.EXPIRED
    assert result.forecast is None
    assert not backend.calls
