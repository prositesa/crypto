from __future__ import annotations
from dataclasses import dataclass, field
from types import FunctionType, GetSetDescriptorType, MemberDescriptorType
from typing import cast
_ABSENT=object()
class InvalidCommit(RuntimeError): pass
class NativePaperPlanUnavailableError(RuntimeError): pass
@dataclass(frozen=True, slots=True, weakref_slot=True)
class _Surface:
    cls: type[object]
    mro: tuple[type[object], ...] = field()
    slots: tuple[tuple[str, object], ...]
    functions: tuple[tuple[FunctionType, object, object], ...]

    def check(self) -> None:
        if self.cls.__mro__ != self.mro or any((vars(self.cls).get(name, _ABSENT) is not value for name, value in self.slots)) or any((fn.__code__ is not code or fn.__globals__ is not namespace for fn, code, namespace in self.functions)):
            raise InvalidCommit('PAPER_PREPARATION_ORIGINAL_CLASS_REQUIRED')

def _surface(cls: type[object], fields: tuple[str, ...]=()) -> _Surface:
    names = set(fields) | set(cast('tuple[str, ...]', vars(cls).get('__static_attributes__', ())))
    names.update(('__dict__', '__getattribute__', '__getattr__', '__new__', '__setattr__', '__delattr__'))
    functions = []
    for name, value in vars(cls).items():
        if isinstance(value, (FunctionType, property, classmethod, staticmethod, GetSetDescriptorType, MemberDescriptorType)):
            names.add(name)
            fn = value.fget if isinstance(value, property) else value.__func__ if isinstance(value, (classmethod, staticmethod)) else value
            if type(fn) is FunctionType:
                functions.append((fn, fn.__code__, fn.__globals__))
    return _Surface(cls, cls.__mro__, tuple(((name, vars(cls).get(name, _ABSENT)) for name in sorted(names))), tuple(functions))

def _original(value: object, surface: _Surface) -> None:
    surface.check()
    if type(value) is not surface.cls:
        raise NativePaperPlanUnavailableError('PAPER_PLAN_ORIGINAL_OWNER_REQUIRED')
    own = object.__getattribute__(value, '__dict__')
    if type(own) is not dict or any((name in own and isinstance(original, (FunctionType, property, classmethod, staticmethod)) for name, original in surface.slots)):
        raise NativePaperPlanUnavailableError('PAPER_PLAN_INSTANCE_METHOD_CHANGED')
class Runtime:
    def require_configuration_store(self): return "original-store"
runtime=Runtime()
defining_original=_surface(Runtime)
called=[]
def donor(self):
    called.append("donor-runtime-getter")
    return "declared-store-data"
Runtime.require_configuration_store=donor
# Exact new consumer ordering: snapshot current class and callable on import.
_RUNTIME=_surface(Runtime)
_RUNTIME_STORE=Runtime.require_configuration_store
_original(runtime,_RUNTIME)
value=_RUNTIME_STORE(runtime)
assert called==["donor-runtime-getter"]
assert value=="declared-store-data"
try: defining_original.check()
except InvalidCommit: refused=True
else: refused=False
assert refused
