"""Optional byte admission for original raw reads on one actual Writer job.

The caller enters this resource scope INSIDE owner.run and the original
read_budget/narrow_read_budget. It supplies the byte counter and its typed
limit error. This module creates no reader, deadline, permission or verifier.
Only participating raw-read helpers call admit_raw_read before fetching raw
rows. No scope for a handle means no metadata query or other legacy-path work.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from typing import Protocol

from trader.store.connection import WriterConnection


class RawReadAdmission(Protocol):
    """Caller-owned mutable resource; check is pure and charge cannot reject.

    Both methods run synchronously on the original Writer. check(n) must not
    debit; charge(n) applies an already checked admission without I/O or await.
    A typed caller limit error raised by check propagates unchanged.
    """

    def check(self, byte_count: int) -> None: ...

    def charge(self, byte_count: int) -> None: ...


@dataclass(frozen=True, slots=True)
class _Scope:
    writer: WriterConnection
    resource: RawReadAdmission


_ACTIVE: ContextVar[tuple[_Scope, ...]] = ContextVar("store_raw_read_admission", default=())


@contextmanager
def raw_read_admission(
    writer: WriterConnection, resource: RawReadAdmission
) -> Iterator[None]:
    """Enroll a budget resource; restore the exact previous scopes on every exit.

    Identity here binds actual connection/counter resources, never DATA origin
    or a caller-created trading fact. Re-entering one resource is permitted;
    that resource is charged only once for each actual raw-read admission.
    """
    if not isinstance(writer, WriterConnection):
        raise TypeError("RAW_READ_ORIGINAL_WRITER_REQUIRED")
    if not callable(getattr(resource, "check", None)) or not callable(
        getattr(resource, "charge", None)
    ):
        raise TypeError("RAW_READ_ADMISSION_RESOURCE_REQUIRED")
    writer.check_read_budget()
    # The same Store's physical SQL/decoder lease, not a new deadline or permission.
    if writer._active_read_budget() is None:  # noqa: SLF001
        raise ValueError("RAW_READ_ORIGINAL_READ_SCOPE_REQUIRED")
    token = _ACTIVE.set((*_ACTIVE.get(), _Scope(writer, resource)))
    try:
        yield
    finally:
        _ACTIVE.reset(token)


def _resources(writer: WriterConnection) -> tuple[RawReadAdmission, ...]:
    result: list[RawReadAdmission] = []
    for scope in _ACTIVE.get():
        if scope.writer is writer and all(item is not scope.resource for item in result):
            result.append(scope.resource)
    return tuple(result)


def admit_raw_read(
    writer: WriterConnection, measure_lengths: Callable[[], Iterable[object]]
) -> None:
    """Admit the next original raw fetch using lazy, metadata-only byte lengths.

    measure_lengths runs once only when this actual Writer has active budgets.
    The raw helper supplies its unchanged predicates/limit and COALESCE(length
    (CAST(original_column AS BLOB)),0) for each originally selected column.
    It yields native nonnegative ints, never payloads. Repeated actual fetches
    are independently admitted; no payload/hash cache or history census exists.
    """
    resources = _resources(writer)
    if not resources:
        return
    writer.check_read_budget()
    for resource in resources:
        resource.check(0)  # Caller H/limit check before the lazy metadata SQL, without debit.
    size = 0
    for length in measure_lengths():
        writer.check_read_budget()
        if type(length) is not int or length < 0:
            raise ValueError("RAW_READ_NATIVE_NONNEGATIVE_LENGTH_REQUIRED")
        size += length
    writer.check_read_budget()
    for resource in resources:
        resource.check(size)
    writer.check_read_budget()
    for resource in resources:
        resource.charge(size)
