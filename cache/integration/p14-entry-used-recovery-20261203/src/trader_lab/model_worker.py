"""Real keyless Lab FinBERT entrypoint on supervisor-provided JSONL descriptors.

The IMAGE owner supplies UID, descriptors, lawful local assets and measured CPU /
wire allocations. This module changes no UID, spawns no process and downloads
nothing. Core's serving supervisor owns cancellation and physical termination;
late completed inference is still returned as an actual observation.
"""

from __future__ import annotations

import argparse
import os
import stat
import sys
from contextlib import redirect_stdout
from enum import StrEnum
from pathlib import Path
from typing import TYPE_CHECKING, Final

from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.chronos_forecast import (
    MODEL_ID,
    MODEL_REVISION,
    ChronosRequest,
    ChronosWorkerReady,
)
from trader_domain.clock import SystemClock
from trader_domain.news_sentiment import (
    ClassificationRequest,
    ModelWorkerFault,
    ModelWorkerReady,
    SentimentModel,
    observation_audit,
)
from trader_lab.chronos import ChronosAdapter, LocalManifest, RuntimeWheel
from trader_lab.chronos import CpuBackend as ChronosCpuBackend
from trader_lab.finbert import CpuBackend, SentimentFile, SentimentLocalManifest

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence
    from typing import BinaryIO

    from trader_domain.clock import Clock
    from trader_lab.chronos import Backend

_PIN_FIELDS: Final = 3


class ModelWorkload(StrEnum):
    """Closed installed model drivers, never arbitrary modules or generation roles."""

    FINBERT = "FINBERT"
    CHRONOS_BOLT = "CHRONOS_BOLT"


def _manifest_record(path: Path, max_bytes: int) -> object:
    if type(max_bytes) is not int or max_bytes <= 0:
        raise ValueError("an explicit positive manifest byte bound is required")
    with path.open("rb") as handle:
        data = handle.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise ValueError("model manifest exceeds its explicit byte bound")
    return loads_strict(data)


def load_chronos_manifest(path: Path, *, max_bytes: int) -> LocalManifest:
    """Decode only the exact existing numeric runtime manifest identity."""
    return LocalManifest.from_record(_manifest_record(path, max_bytes))


def _positive(value: str) -> int:
    result = int(value)
    if result <= 0:
        raise argparse.ArgumentTypeError("an explicit positive allocation is required")
    return result


def _nonnegative(value: str) -> int:
    result = int(value)
    if result < 0:
        raise argparse.ArgumentTypeError("a native non-negative UID/descriptor is required")
    return result


def _rows(value: object) -> tuple[tuple[str, int | str, str], ...]:
    if not isinstance(value, list):
        raise TypeError("manifest rows must be arrays")
    result: list[tuple[str, int | str, str]] = []
    for row in value:
        if (
            not isinstance(row, list)
            or len(row) != _PIN_FIELDS
            or type(row[0]) is not str
            or type(row[1]) not in (str, int)
            or type(row[2]) is not str
        ):
            raise ValueError("manifest rows must retain their three original fields")
        result.append((row[0], row[1], row[2]))
    return tuple(result)


def load_manifest(path: Path, *, max_bytes: int) -> SentimentLocalManifest:
    """Decode the existing manifest SHA input shape, preserving file/wheel order."""
    if type(max_bytes) is not int or max_bytes <= 0:
        raise ValueError("an explicit positive manifest byte bound is required")
    with path.open("rb") as handle:
        data = handle.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise ValueError("model manifest exceeds its explicit byte bound")
    record = loads_strict(data)
    if not isinstance(record, dict) or set(record) != {"model", "files", "runtime_wheels"}:
        raise ValueError("model manifest fields differ from the existing native manifest")
    files: list[SentimentFile] = []
    for name, size, digest in _rows(record["files"]):
        if type(size) is not int:
            raise TypeError("model payload size must be an integer")
        files.append(SentimentFile(name, size, digest))
    wheels: list[RuntimeWheel] = []
    for package, version, digest in _rows(record["runtime_wheels"]):
        if type(version) is not str:
            raise TypeError("runtime wheel version must be text")
        wheels.append(RuntimeWheel(package, version, digest))
    return SentimentLocalManifest(
        model=SentimentModel.from_record(record["model"]),
        files=tuple(files),
        runtime_wheels=tuple(wheels),
    )


def _write(writer: BinaryIO, record: object, max_bytes: int) -> None:
    payload = canonical_bytes(record)
    if len(payload) > max_bytes:
        raise ValueError("model response exceeds its explicit byte bound")
    frame = payload + b"\n"
    offset = 0
    while offset < len(frame):
        written = writer.write(frame[offset:])
        if written <= 0:
            raise OSError("model response was not written completely")
        offset += written
    writer.flush()


def _request(line: bytes, max_bytes: int) -> ClassificationRequest:
    if not line.endswith(b"\n") or len(line) > max_bytes + 1:
        raise ValueError("request is not one complete bounded JSONL frame")
    return ClassificationRequest.from_record(loads_strict(line[:-1]))


def _infer(backend: CpuBackend, request: ClassificationRequest, clock: Clock) -> dict[str, object]:
    if clock.monotonic_ns() >= request.deadline_ns:
        raise TimeoutError("original classification deadline expired before inference")
    with redirect_stdout(sys.stderr):
        observation = backend.classify(request)
    observation_audit(
        request,
        observation,
        returned_utc_ns=clock.now_utc_ns(),
        returned_mono_ns=clock.monotonic_ns(),
    )
    if observation.runtime_sha256 != backend.runtime_sha256:
        raise ValueError("backend response changed its loaded runtime")
    # Completion after the deadline is real DATA; Core withholds its evidence.
    return observation.to_record()


def serve(
    reader: BinaryIO,
    writer: BinaryIO,
    backend: CpuBackend,
    *,
    model: SentimentModel,
    clock: Clock,
    max_request_bytes: int,
    max_response_bytes: int,
) -> int:
    """Serve actual requests serially after one backend load; no pending request queue."""
    ready = ModelWorkerReady(
        model=model,
        runtime_sha256=backend.runtime_sha256,
        worker_uid=os.geteuid(),
        worker_pid=os.getpid(),
        max_request_bytes=max_request_bytes,
        max_response_bytes=max_response_bytes,
    )
    return _serve(
        reader,
        writer,
        ready=ready.to_record(),
        decode=lambda line: _request(line, max_request_bytes),
        infer=lambda request: _infer(backend, request, clock),
        request_ref=lambda request: request.request_ref,
        max_request_bytes=max_request_bytes,
        max_response_bytes=max_response_bytes,
    )


def serve_chronos(
    reader: BinaryIO,
    writer: BinaryIO,
    backend: Backend,
    *,
    clock: Clock,
    max_request_bytes: int,
    max_response_bytes: int,
) -> int:
    """The same bounded serial worker loop, with the fixed real numeric adapter."""
    adapter = ChronosAdapter(backend)
    ready = ChronosWorkerReady(
        model_id=MODEL_ID,
        model_revision=MODEL_REVISION,
        runtime_sha256=backend.runtime_sha256,
        worker_uid=os.geteuid(),
        worker_pid=os.getpid(),
        max_request_bytes=max_request_bytes,
        max_response_bytes=max_response_bytes,
    )

    def infer(request: ChronosRequest) -> dict[str, object]:
        with redirect_stdout(sys.stderr):
            outcome = adapter.predict(request, monotonic_ns=clock.monotonic_ns)
        return outcome.to_record()

    return _serve(
        reader,
        writer,
        ready=ready.to_record(),
        decode=lambda line: ChronosRequest.from_record(loads_strict(line[:-1])),
        infer=infer,
        request_ref=lambda request: request.input_sha256,
        max_request_bytes=max_request_bytes,
        max_response_bytes=max_response_bytes,
    )


def _frame(line: bytes, max_bytes: int) -> None:
    if not line.endswith(b"\n") or len(line) > max_bytes + 1:
        raise ValueError("request is not one complete bounded JSONL frame")


def _serve[Request](  # noqa: PLR0913 -- One original loop with explicit fixed-driver operations and wire bounds.
    reader: BinaryIO,
    writer: BinaryIO,
    *,
    ready: dict[str, object],
    decode: Callable[[bytes], Request],
    infer: Callable[[Request], dict[str, object]],
    request_ref: Callable[[Request], str],
    max_request_bytes: int,
    max_response_bytes: int,
) -> int:
    for bound in (max_request_bytes, max_response_bytes):
        if type(bound) is not int or bound <= 0:
            raise ValueError("explicit positive frame bounds are required")
    _write(writer, ready, max_response_bytes)
    while True:
        line = reader.readline(max_request_bytes + 2)
        if not line:
            return 0
        request: Request | None = None
        failed = False
        try:
            _frame(line, max_request_bytes)
            request = decode(line)
            record = infer(request)
        except Exception as error:  # noqa: BLE001 -- One visible bounded fault, then no unsafe reuse.
            failed = True
            record = ModelWorkerFault(
                request_ref=None if request is None else request_ref(request),
                code=type(error).__name__,
            ).to_record()
        _write(writer, record, max_response_bytes)
        if failed:
            return 1


def _run(args: argparse.Namespace) -> int:
    if args.uid <= 0 or os.geteuid() != args.uid:
        raise PermissionError("worker was not launched under its declared Lab UID")
    if args.input_fd == args.output_fd:
        raise ValueError("request and response descriptors must be distinct")
    for descriptor in (args.input_fd, args.output_fd):
        mode = os.fstat(descriptor).st_mode
        if not stat.S_ISFIFO(mode) and not stat.S_ISSOCK(mode):
            raise ValueError("supervisor-owned pipe/socket descriptors are required")
    workload = ModelWorkload(args.workload)
    clock = SystemClock()
    if workload is ModelWorkload.FINBERT:
        manifest = load_manifest(args.manifest, max_bytes=args.max_manifest_bytes)
        with redirect_stdout(sys.stderr):
            backend = CpuBackend(args.model_directory, manifest, threads=args.threads)

        def run(reader: BinaryIO, writer: BinaryIO) -> int:
            return serve(
                reader,
                writer,
                backend,
                model=manifest.model,
                clock=clock,
                max_request_bytes=args.max_request_bytes,
                max_response_bytes=args.max_response_bytes,
            )
    else:
        chronos_manifest = load_chronos_manifest(args.manifest, max_bytes=args.max_manifest_bytes)
        with redirect_stdout(sys.stderr):
            chronos_backend = ChronosCpuBackend(
                args.model_directory, chronos_manifest, threads=args.threads
            )

        def run(reader: BinaryIO, writer: BinaryIO) -> int:
            return serve_chronos(
                reader,
                writer,
                chronos_backend,
                clock=clock,
                max_request_bytes=args.max_request_bytes,
                max_response_bytes=args.max_response_bytes,
            )

    with (
        os.fdopen(args.input_fd, "rb", buffering=0) as reader,
        os.fdopen(args.output_fd, "wb", buffering=0) as writer,
    ):
        return run(reader, writer)


def main(argv: Sequence[str] | None = None) -> int:
    """Installed entry: python -I -m trader_lab.model_worker with explicit allocations."""
    parser = argparse.ArgumentParser(description=__doc__)
    # Existing installed Fin argv remains valid; new trusted profiles name their closed driver.
    parser.add_argument("--workload", choices=tuple(ModelWorkload), default=ModelWorkload.FINBERT)
    parser.add_argument("--model-directory", required=True, type=Path)
    parser.add_argument("--manifest", required=True, type=Path)
    parser.add_argument("--uid", required=True, type=_nonnegative)
    parser.add_argument("--input-fd", required=True, type=_nonnegative)
    parser.add_argument("--output-fd", required=True, type=_nonnegative)
    parser.add_argument("--threads", required=True, type=_positive)
    parser.add_argument("--max-manifest-bytes", required=True, type=_positive)
    parser.add_argument("--max-request-bytes", required=True, type=_positive)
    parser.add_argument("--max-response-bytes", required=True, type=_positive)
    args = parser.parse_args(argv)
    try:
        code = _run(args)
    except Exception as error:  # noqa: BLE001 -- Startup failure exposes no raw news or asset paths.
        sys.stderr.write(f"model_worker failed: {type(error).__name__}\n")
        return 1
    else:
        return code


if __name__ == "__main__":
    raise SystemExit(main())
