from collections.abc import Callable
from types import ModuleType
from typing import reveal_type

KIND: Callable[[object], type[object]] = ().__class__.__class__


def identity_only_objects(module_kind: type[ModuleType], candidate: Callable[[object, object], None]) -> None:
    native_metaclass: object = ().__class__.__class__
    native_function: object = (lambda: None).__class__
    if (kind := KIND) is not ().__class__.__class__:
        raise RuntimeError("same refusal")
    reveal_type(native_metaclass)
    reveal_type(native_function)
    if kind(module_kind) is not native_metaclass or kind(candidate) is not native_function:
        raise RuntimeError("same refusal")
    reveal_type(module_kind)
    reveal_type(candidate)


def identity_pair(module_kind: type[ModuleType], candidate: Callable[[object, object], None]) -> None:
    native_kinds: tuple[object, object] = ((()).__class__.__class__, (lambda: None).__class__)
    if (kind := KIND) is not ().__class__.__class__:
        raise RuntimeError("same refusal")
    reveal_type(native_kinds)
    if kind(module_kind) is not native_kinds[0] or kind(candidate) is not native_kinds[1]:
        raise RuntimeError("same refusal")
    reveal_type(module_kind)
    reveal_type(candidate)


def identity_pair_value_return(module_kind: type[ModuleType], candidate: Callable[[int], object]) -> None:
    native_kinds: tuple[object, object] = ((()).__class__.__class__, (lambda: None).__class__)
    if (kind := KIND) is not ().__class__.__class__:
        raise RuntimeError("same refusal")
    if kind(module_kind) is not native_kinds[0] or kind(candidate) is not native_kinds[1]:
        raise RuntimeError("same refusal")
    reveal_type(module_kind)
    reveal_type(candidate)
