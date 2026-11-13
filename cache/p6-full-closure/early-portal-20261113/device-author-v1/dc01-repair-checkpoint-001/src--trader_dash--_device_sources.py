"""Original Clock/entropy operations, retained before file custody begins.

Initial injected sources are mechanics DATA. Only the actual original native
SystemClock and os.urandom qualify the separate production factory boundary.
"""

from __future__ import annotations

import inspect
import os
import time
from dataclasses import dataclass, field
from types import CodeType, FunctionType, GetSetDescriptorType, MethodType
from typing import TYPE_CHECKING, Final, cast

from trader_domain import clock as clock_module

if TYPE_CHECKING:
    from collections.abc import Callable

    from trader_domain.clock import Clock

_NATIVE_RANDOM: Final = os.urandom
_SYSTEM_CLOCK: Final = clock_module.SystemClock
_SYSTEM_OPERATION: Final = _SYSTEM_CLOCK.now_utc_ns
_SYSTEM_CODE: Final = _SYSTEM_OPERATION.__code__
_NATIVE_TIME: Final = time.time_ns
_ABSENT: Final = object()


class _SourceChangedError(ValueError):
    """The original source is no longer current; no supplied material is emitted."""


def _same(*, condition: bool) -> None:
    if not condition:
        raise _SourceChangedError("CUSTODY_SOURCE_CHANGED")


def _storage(owner: object) -> dict[str, object] | None:
    descriptor: object = inspect.getattr_static(type(owner), "__dict__", None)
    if descriptor is None:
        return None
    _same(condition=type(descriptor) is GetSetDescriptorType)
    assert isinstance(descriptor, GetSetDescriptorType)
    raw: object = descriptor.__get__(owner, type(owner))
    _same(condition=type(raw) is dict)
    return cast("dict[str, object]", raw)


@dataclass(frozen=True, slots=True)
class _Operation:
    owner: object = field(repr=False)
    name: str
    owner_kind: type[object] = field(repr=False)
    storage: dict[str, object] | None = field(repr=False)
    definition: FunctionType = field(repr=False)
    code: CodeType = field(repr=False)
    namespace: dict[str, object] = field(repr=False)
    bindings: tuple[tuple[str, object], ...] = field(repr=False)
    captured: MethodType | FunctionType = field(repr=False)

    @classmethod
    def method(cls, owner: object, name: str) -> _Operation:
        storage = _storage(owner)
        _same(condition=storage is None or name not in storage)
        _same(
            condition=inspect.getattr_static(type(owner), "__getattribute__")
            is object.__getattribute__
            and inspect.getattr_static(type(owner), "__getattr__", _ABSENT) is _ABSENT
        )
        definition: object = inspect.getattr_static(type(owner), name)
        _same(condition=type(definition) is FunctionType)
        assert isinstance(definition, FunctionType)
        return cls._capture(owner, name, storage, definition, MethodType(definition, owner))

    @classmethod
    def function(cls, function: FunctionType) -> _Operation:
        return cls._capture(function, "", None, function, function)

    @classmethod
    def _capture(
        cls,
        owner: object,
        name: str,
        storage: dict[str, object] | None,
        definition: FunctionType,
        captured: MethodType | FunctionType,
    ) -> _Operation:
        code = definition.__code__
        namespace = definition.__globals__
        bindings = tuple((name, namespace.get(name, _ABSENT)) for name in code.co_names)
        result = cls(owner, name, type(owner), storage, definition, code, namespace, bindings, captured)
        result.check()
        return result

    def check(self) -> None:
        _same(
            condition=type(self.owner) is self.owner_kind
            and type(self.definition) is FunctionType
            and self.definition.__code__ is self.code
            and self.definition.__globals__ is self.namespace
            and all(self.namespace.get(name, _ABSENT) is value for name, value in self.bindings)
        )
        if self.name:
            _same(
                condition=_storage(self.owner) is self.storage
                and (self.storage is None or self.name not in self.storage)
                and inspect.getattr_static(self.owner_kind, self.name) is self.definition
                and inspect.getattr_static(self.owner_kind, "__getattribute__")
                is object.__getattribute__
                and inspect.getattr_static(self.owner_kind, "__getattr__", _ABSENT) is _ABSENT
                and type(self.captured) is MethodType
            )
            assert isinstance(self.captured, MethodType)
            _same(
                condition=self.captured.__self__ is self.owner
                and self.captured.__func__ is self.definition
            )
        else:
            _same(condition=self.owner is self.definition is self.captured)


def _native_clock(clock: object) -> None:
    _same(
        condition=type(clock) is _SYSTEM_CLOCK
        and clock_module.SystemClock is _SYSTEM_CLOCK
        and inspect.getattr_static(_SYSTEM_CLOCK, "now_utc_ns") is _SYSTEM_OPERATION
        and _SYSTEM_OPERATION.__code__ is _SYSTEM_CODE
        and _SYSTEM_OPERATION.__globals__.get("time") is time
        and time.time_ns is _NATIVE_TIME
    )


def _native_sources(clock: object, random_bytes: object) -> None:
    """Check defining native inputs without reading a clock or creating a file."""
    _native_clock(clock)
    _same(condition=random_bytes is _NATIVE_RANDOM and os.urandom is _NATIVE_RANDOM)
    _Operation.method(clock, "now_utc_ns").check()


@dataclass(frozen=True, slots=True)
class _Sources:
    clock: object = field(repr=False)
    random_bytes: object = field(repr=False)
    clock_operation: _Operation = field(repr=False)
    random_operation: _Operation | None = field(repr=False)

    @classmethod
    def capture(cls, clock: Clock, random_bytes: Callable[[int], bytes]) -> _Sources:
        clock_operation = _Operation.method(clock, "now_utc_ns")
        if random_bytes is _NATIVE_RANDOM:
            random_operation = None
        elif type(random_bytes) is FunctionType:
            random_operation = _Operation.function(cast("FunctionType", random_bytes))
        elif type(random_bytes) is MethodType:
            bound = cast("MethodType", random_bytes)
            random_operation = _Operation.method(bound.__self__, bound.__func__.__name__)
            _same(condition=random_operation.definition is bound.__func__)
        else:
            random_operation = _Operation.method(random_bytes, "__call__")
        result = cls(clock, random_bytes, clock_operation, random_operation)
        result.check(clock, random_bytes)
        return result

    def check(self, clock: object, random_bytes: object) -> None:
        _same(condition=clock is self.clock and random_bytes is self.random_bytes)
        self.clock_operation.check()
        if type(self.clock) is _SYSTEM_CLOCK:
            _native_clock(self.clock)
        if self.random_operation is None:
            _same(condition=self.random_bytes is _NATIVE_RANDOM and os.urandom is _NATIVE_RANDOM)
        else:
            self.random_operation.check()

    def read_clock(self) -> int:
        return cast("Callable[[], int]", self.clock_operation.captured)()

    def read_random(self, count: int) -> bytes:
        operation = (
            _NATIVE_RANDOM if self.random_operation is None else self.random_operation.captured
        )
        return cast("Callable[[int], bytes]", operation)(count)
