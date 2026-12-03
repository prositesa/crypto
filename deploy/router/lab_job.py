# Existing deploy leaves use the original namespace layout without an initializer.
# ruff: noqa: INP001
"""Closed BACKTEST_JOB launch DATA for the original IMAGE supervisor.

Stdlib only. The existing owner admits the Core peer, owns the received descriptors,
constructs ServiceSpec, applies identity/limits and launches/reaps. This leaf only
checks request syntax and descriptor metadata; the fixed worker verifies payload
hashes on its bounded first read. Nothing here attests a spawn, applied limits or
network isolation. All descriptors are borrowed and remain owned by that caller.
"""

from __future__ import annotations

import fcntl
import json
import os
import stat
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import TYPE_CHECKING, Final, Literal, Protocol, cast

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

WORKLOAD: Final = "BACKTEST_JOB"
REPLY_FD_ROLES: Final = ("WorkerOutputRead", "WorkerStderrRead")
JOB_TARGET_FDS: Final = (8, 9, 10, 11)
STDERR_ALIAS: Final = 2
_ROLE_PAIR: Final = 2
_DESCRIPTOR_COUNT: Final = 4
_INT64_MAX: Final = (1 << 63) - 1
_HASH_CHARS: Final = 64
_REQUEST_DEPTH: Final = 2
_DECIMAL_DIGITS: Final = 40
_DECIMAL_EXPONENT: Final = 30
_RECIPE_SEALS: Final = (
    fcntl.F_SEAL_WRITE | fcntl.F_SEAL_GROW | fcntl.F_SEAL_SHRINK | fcntl.F_SEAL_SEAL
)
_RESOURCE_FIELDS: Final = (
    "uid",
    "gid",
    "address_space_bytes",
    "cpu_seconds",
    "open_files",
    "file_size_bytes",
    "processes",
)
_BOUND_FIELDS: Final = (
    "max_job_bytes",
    "max_recipe_bytes",
    "max_output_bytes",
    "max_events",
    "max_cases",
    "bar_capacity",
)
_REQUEST_FIELDS: Final = frozenset(
    (
        "job_fd",
        "recipe_fd",
        "output_fd",
        "job_sha256",
        "recipe_sha256",
        "deadline_utc_ns",
        "deadline_mono_ns",
        "delivery_deadline_mono_ns",
        "mode",
        "reference_risk_fraction",
        "resources",
        *_BOUND_FIELDS,
    )
)
__all__ = (
    "JOB_TARGET_FDS",
    "REPLY_FD_ROLES",
    "WORKLOAD",
    "BacktestJob",
    "Clock",
    "JobBounds",
    "JobDeadlines",
    "JobLaunch",
    "JobResources",
    "LabJobPolicy",
    "admit_backtest_job",
    "build_job_launch",
)


class Clock(Protocol):
    def wall_ns(self) -> int: ...
    def mono_ns(self) -> int: ...


def _integer(value: object, *, positive: bool = False) -> int:
    if type(value) is not int or not (1 if positive else 0) <= value <= _INT64_MAX:
        raise ValueError("job coordinate or allocation is outside its strict integer range")
    return value


@dataclass(frozen=True, slots=True)
class JobResources:
    uid: int
    gid: int
    address_space_bytes: int
    cpu_seconds: int
    open_files: int
    file_size_bytes: int
    processes: int

    def __post_init__(self) -> None:
        for name in _RESOURCE_FIELDS:
            _integer(getattr(self, name), positive=name != "file_size_bytes")

    def require_within(self, ceiling: JobResources) -> None:
        if (
            self.uid != ceiling.uid
            or self.gid != ceiling.gid
            or any(getattr(self, name) > getattr(ceiling, name) for name in _RESOURCE_FIELDS[2:])
        ):
            raise ValueError("job resources exceed the installed policy or change its identity")

    def json(self) -> str:
        return _canonical({name: getattr(self, name) for name in _RESOURCE_FIELDS}).decode("ascii")

    def limits(self) -> tuple[tuple[str, int, int], ...]:
        return tuple(
            (name, value, value)
            for name, value in (
                ("AS", self.address_space_bytes),
                ("CPU", self.cpu_seconds),
                ("NOFILE", self.open_files),
                ("FSIZE", self.file_size_bytes),
                ("NPROC", self.processes),
                ("CORE", 0),
            )
        )


@dataclass(frozen=True, slots=True)
class JobBounds:
    max_job_bytes: int
    max_recipe_bytes: int
    max_output_bytes: int
    max_events: int
    max_cases: int
    bar_capacity: int
    max_financial_boundaries: int | None

    def __post_init__(self) -> None:
        for name in _BOUND_FIELDS:
            _integer(getattr(self, name), positive=name not in {"max_events", "max_cases"})
        if self.max_financial_boundaries is not None:
            _integer(self.max_financial_boundaries, positive=True)

    def require_within(self, ceiling: JobBounds) -> None:
        if any(getattr(self, name) > getattr(ceiling, name) for name in _BOUND_FIELDS):
            raise ValueError("job bounds exceed their independently installed allocations")
        if self.max_financial_boundaries is not None and (
            ceiling.max_financial_boundaries is None
            or self.max_financial_boundaries > ceiling.max_financial_boundaries
        ):
            raise ValueError("financial-boundary allocation is unavailable or exceeded")


@dataclass(frozen=True, slots=True)
class JobDeadlines:
    deadline_utc_ns: int
    deadline_ns: int
    delivery_deadline_ns: int
    cleanup_deadline_ns: int

    def __post_init__(self) -> None:
        for value in (
            self.deadline_utc_ns,
            self.deadline_ns,
            self.delivery_deadline_ns,
            self.cleanup_deadline_ns,
        ):
            _integer(value)
        if not self.deadline_ns <= self.delivery_deadline_ns <= self.cleanup_deadline_ns:
            raise ValueError("original processing, delivery and cleanup deadlines are ordered")

    def check(self, clock: Clock, checkpoint: Callable[[], None]) -> None:
        checkpoint()
        if (
            _integer(clock.wall_ns()) >= self.deadline_utc_ns
            or _integer(clock.mono_ns()) >= self.deadline_ns
        ):
            raise TimeoutError("original job processing deadline expired")


@dataclass(frozen=True, slots=True)
class LabJobPolicy:
    python: Path
    release: Path
    resources: JobResources
    bounds: JobBounds
    max_control_bytes: int
    max_stderr_bytes: int

    def __post_init__(self) -> None:
        for path in (self.python, self.release):
            if not path.is_absolute() or ".." in path.parts or "\x00" in os.fspath(path):
                raise ValueError("installed job paths are explicit absolute IMAGE coordinates")
        _integer(self.max_control_bytes, positive=True)
        _integer(self.max_stderr_bytes, positive=True)


@dataclass(frozen=True, slots=True)
class BacktestJob:
    worker_json: bytes
    input_fds: tuple[int, int]
    input_sizes: tuple[int, int]
    job_sha256: str
    recipe_sha256: str
    deadlines: JobDeadlines
    resources: JobResources
    bounds: JobBounds
    mode: Literal["R", "B"]
    reference_risk_fraction: str | None
    task_kind: Literal["STUDY_MEASUREMENTS"] | None = None


@dataclass(frozen=True, slots=True)
class JobLaunch:
    argv: tuple[str, ...]
    cwd: Path
    nproc: int
    resources: JobResources
    deadlines: JobDeadlines
    resource_limits: tuple[tuple[str, int, int], ...]
    fd_map: tuple[tuple[int, int], ...]
    stderr_alias: tuple[int, int]
    public_metadata: bytes


def _canonical(value: object) -> bytes:
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False
    ).encode("ascii")


def _pairs(items: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in items:
        if key in result:
            raise ValueError("duplicate job field")
        result[key] = value
    return result


def _no_fraction(_value: str) -> object:
    raise ValueError("fractional/nonfinite JSON numbers are not worker coordinates")


def _depth(data: bytes) -> None:
    depth, quoted, escaped = 0, False, False
    for value in data:
        if quoted:
            if escaped:
                escaped = False
            elif value == ord("\\"):
                escaped = True
            elif value == ord('"'):
                quoted = False
        elif value == ord('"'):
            quoted = True
        elif value in (ord("{"), ord("[")):
            depth += 1
            if depth > _REQUEST_DEPTH:
                raise ValueError("worker request exceeds its closed object nesting")
        elif value in (ord("}"), ord("]")):
            depth -= 1


def _request(data: bytes, maximum: int) -> dict[str, object]:
    if type(data) is not bytes or len(data) > maximum:
        raise ValueError("worker request exceeds the original control allocation")
    _depth(data)
    row: object = json.loads(
        data.decode("ascii"),
        object_pairs_hook=_pairs,
        parse_float=_no_fraction,
        parse_constant=_no_fraction,
    )
    if not isinstance(row, dict) or _canonical(row) != data:
        raise ValueError("worker request is an exact canonical object")
    checked = cast("dict[str, object]", row)
    if set(checked) not in (
        _REQUEST_FIELDS,
        _REQUEST_FIELDS | {"max_financial_boundaries"},
        _REQUEST_FIELDS | {"task_kind"},
        _REQUEST_FIELDS | {"max_financial_boundaries", "task_kind"},
    ):
        raise ValueError("closed BACKTEST worker fields required")
    if "task_kind" in checked and checked["task_kind"] != "STUDY_MEASUREMENTS":
        raise ValueError("closed study task kind required when present")
    return checked


def _hash(value: object) -> str:
    if (
        type(value) is not str
        or len(value) != _HASH_CHARS
        or any(character not in "0123456789abcdef" for character in value)
    ):
        raise ValueError("expected digest is lower-case SHA256 text")
    return value


def _fraction(value: object) -> str | None:
    if value is None:
        return None
    if type(value) is not str:
        raise ValueError("reference fraction is original exact decimal text or null")
    try:
        number = Decimal(value)
    except InvalidOperation:
        raise ValueError("reference fraction is finite exact decimal text") from None
    if (
        not number.is_finite()
        or len(number.as_tuple().digits) > _DECIMAL_DIGITS
        or abs(number.adjusted()) > _DECIMAL_EXPONENT
    ):
        raise ValueError("reference fraction exceeds the worker decimal range")
    text = "0" if number == 0 else format(number, "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    if text != value:
        raise ValueError("reference fraction uses its original canonical decimal text")
    return value


def _input_size(descriptor: int, maximum: int, *, sealed: bool) -> int:
    _integer(descriptor)
    info = os.fstat(descriptor)
    flags = fcntl.fcntl(descriptor, fcntl.F_GETFL)
    if (
        not stat.S_ISREG(info.st_mode)
        or flags & os.O_ACCMODE != os.O_RDONLY
        or not 0 <= info.st_size <= maximum
        or os.lseek(descriptor, 0, os.SEEK_CUR) != 0
    ):
        raise ValueError("job inputs are bounded regular read-only descriptors at their beginning")
    if sealed and fcntl.fcntl(descriptor, fcntl.F_GET_SEALS) & _RECIPE_SEALS != _RECIPE_SEALS:
        raise ValueError("recipe input lacks actual immutable kernel seals")
    return info.st_size


def _descriptors(value: object) -> tuple[int, ...]:
    if type(value) is not tuple or len(value) != _ROLE_PAIR:
        raise ValueError("exactly two borrowed descriptors required")
    checked = tuple(_integer(item) for item in value)
    if checked[0] == checked[1]:
        raise ValueError("borrowed descriptor roles are distinct")
    return checked


def admit_backtest_job(
    worker_request_json: bytes,
    input_fds: tuple[int, int],
    *,
    cleanup_deadline_ns: int,
    policy: LabJobPolicy,
    clock: Clock,
    checkpoint: Callable[[], None],
) -> BacktestJob:
    """Validate syntax/metadata only. Expected digests remain WORKER_PENDING."""
    checkpoint()
    row = _request(worker_request_json, policy.max_control_bytes)
    if (row["job_fd"], row["recipe_fd"], row["output_fd"]) != JOB_TARGET_FDS[:3]:
        raise ValueError("BACKTEST uses the original fixed child descriptor slots")
    for name in ("job_fd", "recipe_fd", "output_fd"):
        _integer(row[name])
    descriptors = _descriptors(input_fds)
    raw_resources = row["resources"]
    if not isinstance(raw_resources, dict) or set(raw_resources) != set(_RESOURCE_FIELDS):
        raise ValueError("closed worker resource admission required")
    resources = JobResources(
        **{
            name: _integer(raw_resources[name], positive=name != "file_size_bytes")
            for name in _RESOURCE_FIELDS
        }
    )
    resources.require_within(policy.resources)
    bounds = JobBounds(
        **{
            name: _integer(row[name], positive=name not in {"max_events", "max_cases"})
            for name in _BOUND_FIELDS
        },
        max_financial_boundaries=(
            None
            if "max_financial_boundaries" not in row
            else _integer(row["max_financial_boundaries"], positive=True)
        ),
    )
    bounds.require_within(policy.bounds)
    deadlines = JobDeadlines(
        _integer(row["deadline_utc_ns"]),
        _integer(row["deadline_mono_ns"]),
        _integer(row["delivery_deadline_mono_ns"]),
        cleanup_deadline_ns,
    )
    deadlines.check(clock, checkpoint)
    if row["mode"] not in ("R", "B"):
        raise ValueError("closed worker mode required")
    job = BacktestJob(
        worker_request_json,
        (descriptors[0], descriptors[1]),
        (
            _input_size(descriptors[0], bounds.max_job_bytes, sealed=False),
            _input_size(descriptors[1], bounds.max_recipe_bytes, sealed=True),
        ),
        _hash(row["job_sha256"]),
        _hash(row["recipe_sha256"]),
        deadlines,
        resources,
        bounds,
        row["mode"],
        _fraction(row["reference_risk_fraction"]),
        cast("Literal['STUDY_MEASUREMENTS'] | None", row.get("task_kind")),
    )
    deadlines.check(clock, checkpoint)
    return job


def build_job_launch(
    job: BacktestJob, *, policy: LabJobPolicy, output_fds: tuple[int, int]
) -> JobLaunch:
    """Fixed executable/module/FD map DATA; the original owner performs every OS effect."""
    job.resources.require_within(policy.resources)
    job.bounds.require_within(policy.bounds)
    outputs = _descriptors(output_fds)
    if len({*job.input_fds, *outputs}) != _DESCRIPTOR_COUNT:
        raise ValueError("BACKTEST has two distinct output descriptors separate from its inputs")
    for descriptor in outputs:
        _integer(descriptor)
        if (
            not stat.S_ISFIFO(os.fstat(descriptor).st_mode)
            or fcntl.fcntl(descriptor, fcntl.F_GETFL) & os.O_ACCMODE != os.O_WRONLY
        ):
            raise ValueError("BACKTEST output and stderr are actual write-only FIFOs")
    values = {
        "job-fd": JOB_TARGET_FDS[0],
        "recipe-fd": JOB_TARGET_FDS[1],
        "output-fd": JOB_TARGET_FDS[2],
        "job-sha256": job.job_sha256,
        "recipe-sha256": job.recipe_sha256,
        "deadline-utc-ns": job.deadlines.deadline_utc_ns,
        "deadline-mono-ns": job.deadlines.deadline_ns,
        "delivery-deadline-mono-ns": job.deadlines.delivery_deadline_ns,
        **{name.replace("_", "-"): getattr(job.bounds, name) for name in _BOUND_FIELDS},
        "mode": job.mode,
        "resources-json": job.resources.json(),
    }
    if job.bounds.max_financial_boundaries is not None:
        values["max-financial-boundaries"] = job.bounds.max_financial_boundaries
    if job.task_kind is not None:
        values["task-kind"] = job.task_kind
    if job.reference_risk_fraction is not None:
        values["reference-risk-fraction"] = job.reference_risk_fraction
    argv = (
        str(policy.python),
        "-I",
        "-m",
        "trader_lab",
        *(word for name, value in values.items() for word in ("--" + name, str(value))),
    )
    metadata = _canonical(
        {
            "workload": WORKLOAD,
            "input_verification": "WORKER_PENDING",
            "job_sha256": job.job_sha256,
            "recipe_sha256": job.recipe_sha256,
            "input_sizes": job.input_sizes,
            "reply_fd_roles": REPLY_FD_ROLES,
            "max_output_bytes": job.bounds.max_output_bytes,
            "max_stderr_bytes": policy.max_stderr_bytes,
            "deadline_utc_ns": job.deadlines.deadline_utc_ns,
            "deadline_ns": job.deadlines.deadline_ns,
            "delivery_deadline_ns": job.deadlines.delivery_deadline_ns,
            "cleanup_deadline_ns": job.deadlines.cleanup_deadline_ns,
        }
    )
    if len(metadata) > policy.max_control_bytes:
        raise ValueError("job public metadata exceeds the original control allocation")
    return JobLaunch(
        argv,
        policy.release,
        job.resources.processes,
        job.resources,
        job.deadlines,
        job.resources.limits(),
        tuple(zip((*job.input_fds, *outputs), JOB_TARGET_FDS, strict=True)),
        (JOB_TARGET_FDS[3], STDERR_ALIAS),
        metadata,
    )
