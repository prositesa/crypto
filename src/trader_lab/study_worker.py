"""The fixed study purpose on the original bounded BACKTEST worker descriptors.

Unpublished oversized projection bytes are a visible unresolved debt. Their
content reference is not a claim that the bytes crossed this capped transport.
"""

from __future__ import annotations

import hashlib
from asyncio import CancelledError
from dataclasses import dataclass
from typing import TYPE_CHECKING

from trader_domain.canonical_json import canonical_bytes
from trader_domain.lab_ledger import MAX_GRID_POINTS
from trader_domain.lab_study_measurements import (
    RetuneMeasurementError,
    StudyMeasurementInput,
    StudyMeasurementSpec,
    StudyMeasurementsProjection,
    build_study_measurement_delivery,
    decode_study_measurement_input,
    decode_study_measurement_spec,
)
from trader_domain.lab_vocab import INT64_MAX, MAX_REF_CHARS
from trader_domain.lab_worker import ObservedResources, WorkerOutput, WorkerRequest
from trader_lab.retune_measurement_wire import (
    StudyMeasurementCancelledError,
    StudyMeasurementStoppedError,
    execute_study_measurements,
)
from trader_lab.runner import RunnerCancelledError, RunnerDeadlineError

if TYPE_CHECKING:
    from collections.abc import Callable

    from trader_domain.clock import Clock
    from trader_domain.lab_worker import WorkerPhase, WorkerStatus

    type InputReader = Callable[[int, int, Callable[[], None]], bytes]


class StudyOutputAllocationError(ValueError):
    """The independently admitted transport cannot hold the selected projection ceiling."""


@dataclass(slots=True)
class _StudyRun:
    request: WorkerRequest
    resources: ObservedResources | None = None
    phase: WorkerPhase = "OBSERVE"
    job_verified: bool = False
    recipe_verified: bool = False
    stop: WorkerStatus | None = None

    def output(
        self,
        status: WorkerStatus,
        *,
        error_type: str | None = None,
        wire: str | None = None,
        unpublished: StudyMeasurementsProjection | None = None,
    ) -> WorkerOutput:
        data = None if unpublished is None else unpublished.canonical_bytes()
        return WorkerOutput(
            job_sha256=self.request.job_sha256,
            recipe_sha256=self.request.recipe_sha256,
            deadline_utc_ns=self.request.deadline_utc_ns,
            deadline_mono_ns=self.request.deadline_mono_ns,
            delivery_deadline_mono_ns=self.request.delivery_deadline_mono_ns,
            status=status,
            phase=self.phase,
            job_verified=self.job_verified,
            recipe_verified=self.recipe_verified,
            resources=self.resources,
            execution_wire=None,
            completed_cases_wire="[]",
            recorded_plans_wire=None,
            remaining_bindings=None,
            error_type=error_type,
            task_kind="STUDY_MEASUREMENTS",
            study_measurements_wire=wire,
            study_unpublished_sha256=None if data is None else hashlib.sha256(data).hexdigest(),
            study_unpublished_bytes=None if data is None else len(data),
        )

    def check(self, original: Callable[[], None]) -> None:
        try:
            original()
        except RunnerCancelledError as error:
            self.stop = "CANCELLED"
            # The original assembler retains its completed prefix on CancelledError.
            raise CancelledError from error
        except RunnerDeadlineError:
            self.stop = "TIMED_OUT"
            raise


def _require_output_allocation(
    state: _StudyRun, spec: StudyMeasurementSpec, packet: StudyMeasurementInput
) -> None:
    """Prove the declared projection ceiling fits before executing numerical work.

    Templates below are sizing values only. The exact fixed delivery/header is
    measured using actual subject/outcome/resource metadata. Canonical bytes
    are ASCII; each byte of a projection needs at most two bytes when embedded
    once inside the worker's JSON string (quote/backslash escaping).
    """
    empty = StudyMeasurementsProjection(
        design=None, candidates=(), source_unavailable=(), compiled_sources=()
    )
    delivery = build_study_measurement_delivery(
        spec, packet, empty, max_bytes=state.request.max_output_bytes
    )
    wire = delivery.canonical_bytes().decode("ascii")
    template = state.output("INCOMPLETE", wire=wire)
    template = template.model_copy(
        update={
            "phase": "READ_RECIPE",
            "job_verified": False,
            "recipe_verified": False,
            "error_type": "\U00010000" * MAX_REF_CHARS,
            "study_unpublished_sha256": "0" * 64,
            "study_unpublished_bytes": INT64_MAX,
        }
    )
    # Those hashes have fixed hex width. Only the one measurement value varies.
    escaped_empty = len(canonical_bytes(empty.canonical_bytes().decode("ascii"))) - 2
    fixed = len(template.canonical_bytes()) + 1 - escaped_empty
    required = fixed + 2 * packet.allocation.max_projection_bytes
    if required > state.request.max_output_bytes:
        raise StudyOutputAllocationError("STUDY_WORKER_OUTPUT_ALLOCATION_INSUFFICIENT")


def _publication(
    state: _StudyRun,
    spec: StudyMeasurementSpec | None,
    packet: StudyMeasurementInput | None,
    admitted: StudyMeasurementsProjection | None,
    clock: Clock,
) -> str | None:
    if admitted is None or spec is None or packet is None:
        return None
    if clock.monotonic_ns() >= state.request.delivery_deadline_mono_ns:
        raise TimeoutError("STUDY_DELIVERY_DEADLINE_EXPIRED")
    delivery = build_study_measurement_delivery(
        spec, packet, admitted, max_bytes=state.request.max_output_bytes
    )
    return delivery.canonical_bytes().decode("ascii")


def _read_study_inputs(
    state: _StudyRun, read_input: InputReader, check: Callable[[], None]
) -> tuple[StudyMeasurementSpec, StudyMeasurementInput]:
    state.phase = "READ_JOB"
    spec = decode_study_measurement_spec(
        read_input(state.request.job_fd, state.request.max_job_bytes, check),
        expected_sha256=state.request.job_sha256,
        max_bytes=state.request.max_job_bytes,
        max_jobs=MAX_GRID_POINTS,
    )
    if spec.batch.deadline_utc_ns != state.request.deadline_utc_ns:
        raise RetuneMeasurementError("STUDY_DEADLINE_BINDING_MISMATCH")
    state.job_verified = True
    state.phase = "READ_RECIPE"
    data = read_input(state.request.recipe_fd, state.request.max_recipe_bytes, check)
    state.phase = "DECODE"
    packet = decode_study_measurement_input(
        data,
        spec=spec,
        expected_sha256=state.request.recipe_sha256,
        max_bytes=state.request.max_recipe_bytes,
        checkpoint=check,
    )
    state.recipe_verified = True
    _require_output_allocation(state, spec, packet)
    return spec, packet


def run_study_worker(
    request: WorkerRequest,
    clock: Clock,
    *,
    observe: Callable[[], ObservedResources],
    read_input: InputReader,
    processing_check: Callable[[], None],
) -> WorkerOutput:
    """Use original process observations, fixed input reader and immutable checks."""
    state = _StudyRun(request)
    spec: StudyMeasurementSpec | None = None
    packet: StudyMeasurementInput | None = None
    admitted: StudyMeasurementsProjection | None = None
    pending: StudyMeasurementsProjection | None = None
    result: StudyMeasurementsProjection | None = None
    status: WorkerStatus = "ERROR"
    error_type: str | None = None

    def check() -> None:
        state.check(processing_check)

    try:
        state.resources = observe()
        request.resources.require_observed(state.resources)
        check()
        spec, packet = _read_study_inputs(state, read_input, check)
        state.phase = "EXECUTE"
        result = admitted = execute_study_measurements(spec, packet, checkpoint=check)
        check()
        status = "MEASURED"
    except StudyMeasurementCancelledError as error:
        result, admitted, pending = error.result, error.admitted_result, error.pending_result
        status, error_type = "CANCELLED", type(error).__name__
    except StudyMeasurementStoppedError as error:
        result, admitted, pending = error.result, error.admitted_result, error.pending_result
        status, error_type = state.stop or "ERROR", type(error).__name__
    except CancelledError as error:
        status, error_type = "CANCELLED", type(error).__name__
    except RunnerDeadlineError as error:
        status, error_type = "TIMED_OUT", type(error).__name__
    except Exception as error:  # noqa: BLE001 -- Fixed worker boundary; actual type remains visible.
        status, error_type = "ERROR", type(error).__name__
    try:
        wire = _publication(state, spec, packet, admitted, clock)
    except (TypeError, ValueError, TimeoutError) as error:
        # Actual DATA that could not be published remains explicitly unresolved.
        wire, pending = None, result
        status, error_type = "ERROR", type(error).__name__
    output = state.output(status, error_type=error_type, wire=wire, unpublished=pending)
    if len(output.canonical_bytes()) + 1 > request.max_output_bytes:
        raise StudyOutputAllocationError("STUDY_WORKER_OUTPUT_EXCEEDS_ADMITTED_ALLOCATION")
    return output
