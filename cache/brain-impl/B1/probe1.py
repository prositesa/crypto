from decimal import Decimal
from enum import StrEnum
from typing import Literal, Annotated
from pydantic import BaseModel, ConfigDict, Field, ValidationError, StrictStr

class Color(StrEnum):
    RED = "red"

class M(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)
    c: Color
    d: Decimal | None = None
    v: Literal[1]
    t: tuple[int, ...] = ()
    b: bool = False
    n: int = 0

def tryit(label, f):
    try:
        print(label, "OK", repr(f()))
    except ValidationError as e:
        print(label, "ERR", e.errors()[0]["type"], e.errors()[0]["loc"])

tryit("json enum str", lambda: M.model_validate_json('{"c":"red","v":1}'))
tryit("py enum str", lambda: M.model_validate({"c":"red","v":1}))
tryit("json dec str", lambda: M.model_validate_json('{"c":"red","v":1,"d":"1.50"}'))
tryit("json dec float", lambda: M.model_validate_json('{"c":"red","v":1,"d":1.5}'))
tryit("json dec int", lambda: M.model_validate_json('{"c":"red","v":1,"d":2}'))
tryit("json dec nan", lambda: M.model_validate_json('{"c":"red","v":1,"d":"NaN"}'))
tryit("json tuple", lambda: M.model_validate_json('{"c":"red","v":1,"t":[1,2]}'))
tryit("json bool int", lambda: M.model_validate_json('{"c":"red","v":1,"n":true}'))
tryit("json int float", lambda: M.model_validate_json('{"c":"red","v":1,"n":1.0}'))
tryit("json v true", lambda: M.model_validate_json('{"c":"red","v":true}'))
tryit("json dup", lambda: M.model_validate_json('{"c":"red","v":1,"v":1}'))
m = M.model_validate_json('{"c":"red","v":1,"d":"1.50","t":[1]}')
print(m.model_dump(mode="python"))
print(m.model_dump(mode="json"))
print(type(m.model_dump()["c"]))
