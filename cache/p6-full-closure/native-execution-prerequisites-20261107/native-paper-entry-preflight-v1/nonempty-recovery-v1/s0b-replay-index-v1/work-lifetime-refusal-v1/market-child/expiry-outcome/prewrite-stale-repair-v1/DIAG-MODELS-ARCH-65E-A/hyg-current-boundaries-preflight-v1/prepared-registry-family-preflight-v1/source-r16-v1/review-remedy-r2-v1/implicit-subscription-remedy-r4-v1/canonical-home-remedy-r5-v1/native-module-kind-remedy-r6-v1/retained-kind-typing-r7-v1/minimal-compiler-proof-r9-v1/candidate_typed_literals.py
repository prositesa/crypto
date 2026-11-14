from collections.abc import Callable
from types import FunctionType, ModuleType
from typing import reveal_type

KIND: Callable[[object], type[object]] = ().__class__.__class__

def typed_fresh_metaclass(module_kind: type[ModuleType]) -> None:
    native_metaclass: type[object] = ().__class__.__class__
    if (kind := KIND) is not ().__class__.__class__:
        raise RuntimeError("same refusal")
    reveal_type(native_metaclass)
    if kind(module_kind) is not native_metaclass:
        raise RuntimeError("same refusal")
    reveal_type(module_kind)


def typed_fresh_function(candidate: Callable[[object, object], None]) -> None:
    native_function: type[FunctionType] = (lambda: None).__class__
    if (kind := KIND) is not ().__class__.__class__:
        raise RuntimeError("same refusal")
    reveal_type(native_function)
    if kind(candidate) is not native_function:
        raise RuntimeError("same refusal")
    reveal_type(candidate)


def typed_function_returning_value(candidate: Callable[[int], object]) -> None:
    native_function: type[FunctionType] = (lambda: None).__class__
    if (kind := KIND) is not ().__class__.__class__:
        raise RuntimeError("same refusal")
    if kind(candidate) is not native_function:
        raise RuntimeError("same refusal")
    reveal_type(candidate)
