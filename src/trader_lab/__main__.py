"""Inherited-descriptor entrypoint; the launcher supplies identity, limits and deadlines."""

import argparse
import os
import signal
from collections.abc import Sequence
from decimal import Decimal
from types import FrameType

from trader_domain.clock import SystemClock
from trader_lab.bundle import emit_worker_output
from trader_lab.runner import BacktestMode
from trader_lab.worker import ResourceAdmission, WorkerRequest, WorkerStatus, run_worker

MAX_RESOURCE_ADMISSION_BYTES = 4096
EXIT_INCOMPLETE = 2
EXIT_ERROR = 1
EXIT_TIMED_OUT = 124
EXIT_CANCELLED = 130
EXIT_DELIVERY_ERROR = 74
_EXITS: dict[WorkerStatus, int] = {
    "INCOMPLETE": EXIT_INCOMPLETE,
    "ERROR": EXIT_ERROR,
    "TIMED_OUT": EXIT_TIMED_OUT,
    "CANCELLED": EXIT_CANCELLED,
    "MEASURED": 0,
}


class _Cancellation:
    def __init__(self) -> None:
        self.requested = False

    def receive(self, _signum: int, _frame: FrameType | None) -> None:
        self.requested = True

    def __call__(self) -> bool:
        return self.requested


def _request(argv: Sequence[str] | None) -> WorkerRequest:
    parser = argparse.ArgumentParser(description=__doc__)
    for name in (
        "job-fd",
        "recipe-fd",
        "output-fd",
        "deadline-utc-ns",
        "deadline-mono-ns",
        "delivery-deadline-mono-ns",
        "max-job-bytes",
        "max-recipe-bytes",
        "max-output-bytes",
        "max-events",
        "max-cases",
        "bar-capacity",
    ):
        parser.add_argument("--" + name, type=int, required=True)
    parser.add_argument("--job-sha256", required=True)
    parser.add_argument("--recipe-sha256", required=True)
    parser.add_argument("--resources-json", required=True)
    parser.add_argument("--mode", choices=tuple(mode.value for mode in BacktestMode), required=True)
    parser.add_argument("--reference-risk-fraction", type=Decimal)
    parser.add_argument("--max-financial-boundaries", type=int)
    parser.add_argument("--task-kind", choices=("STUDY_MEASUREMENTS",))
    args = parser.parse_args(argv)
    raw = args.resources_json.encode("utf-8")
    if len(raw) > MAX_RESOURCE_ADMISSION_BYTES:
        raise ValueError("launcher resource admission exceeds its bounded record size")
    resources = ResourceAdmission.from_bytes(raw)
    if resources.canonical_bytes() != raw:
        raise ValueError("launcher resource admission uses exact canonical JSON")
    values = vars(args)  # fence-guard: REAL Project CLI Namespace into validated WorkerRequest.
    del values["resources_json"]
    values["mode"], values["resources"] = BacktestMode(args.mode), resources
    return WorkerRequest.model_validate(values)


def main(argv: Sequence[str] | None = None) -> int:
    request = _request(argv)
    clock = SystemClock()
    cancellation = _Cancellation()
    signals = tuple(
        (signum, signal.signal(signum, cancellation.receive))
        for signum in (signal.SIGTERM, signal.SIGINT)
    )
    outcome = EXIT_ERROR
    try:
        output = run_worker(request, clock, cancellation)
        emit_worker_output(
            request.output_fd,
            output.canonical_bytes() + b"\n",
            max_bytes=request.max_output_bytes,
            deadline_mono_ns=request.delivery_deadline_mono_ns,
            clock=clock,
        )
        outcome = _EXITS[output.status]
    except (OSError, TimeoutError, ValueError):
        # A failed diagnostic delivery is a visible process failure, not an accepted result.
        outcome = EXIT_DELIVERY_ERROR
    finally:
        for signum, previous in signals:
            signal.signal(signum, previous)
        for descriptor in (request.job_fd, request.recipe_fd, request.output_fd):
            try:
                os.close(descriptor)
            except OSError:
                outcome = EXIT_DELIVERY_ERROR
    return outcome


if __name__ == "__main__":
    raise SystemExit(main())
