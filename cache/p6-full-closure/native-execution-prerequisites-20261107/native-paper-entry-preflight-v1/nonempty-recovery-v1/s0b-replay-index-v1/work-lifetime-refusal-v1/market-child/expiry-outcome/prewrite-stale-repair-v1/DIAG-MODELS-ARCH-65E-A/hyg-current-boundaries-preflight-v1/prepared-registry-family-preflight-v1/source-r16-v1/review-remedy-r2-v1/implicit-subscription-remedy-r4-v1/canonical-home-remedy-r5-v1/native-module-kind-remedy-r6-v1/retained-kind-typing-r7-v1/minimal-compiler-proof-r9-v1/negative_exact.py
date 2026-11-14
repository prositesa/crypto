from collections.abc import Callable
from types import FunctionType, ModuleType
from typing import reveal_type

KIND: Callable[[object], type[object]] = ().__class__.__class__

def exact_bad_metaclass(module_kind: type[ModuleType]) -> None:
    if (kind := KIND) is not ().__class__.__class__:
        raise RuntimeError("same refusal")
    reveal_type(kind)
    reveal_type(kind(module_kind))
    reveal_type(kind(kind))
    if kind(module_kind) is not kind(kind):
        raise RuntimeError("same refusal")
    reveal_type(module_kind)


def exact_bad_function(candidate: Callable[[object, object], None]) -> None:
    if (kind := KIND) is not ().__class__.__class__:
        raise RuntimeError("same refusal")
    native_function = (lambda: None).__class__
    reveal_type(kind(candidate))
    reveal_type(native_function)
    if kind(candidate) is not native_function:
        raise RuntimeError("same refusal")
    reveal_type(candidate)
