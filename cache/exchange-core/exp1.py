from decimal import Decimal
from typing import Annotated
from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, StrictInt, StrictStr, ValidationError

def coerce(v: object) -> object:
    if isinstance(v, (float, bool)):
        raise ValueError("float refused")
    if isinstance(v, (str, int)):
        return Decimal(v) if not isinstance(v, str) else Decimal(v.strip())
    return v

Dec = Annotated[Decimal, BeforeValidator(coerce), Field(allow_inf_nan=False)]

class M(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")
    p: Dec
    i: StrictInt

for val in ["1.5", 3, Decimal("2"), 1.5, "NaN", "Infinity", True, "abc", "1e5", " 1 "]:
    try:
        print(repr(val), "->", M(p=val, i=1).p)
    except ValidationError as e:
        print(repr(val), "ERR", e.errors()[0]["type"], e.errors()[0]["msg"][:60])
    except Exception as e:
        print(repr(val), "EXC", type(e).__name__)
try:
    M(p=1, i=1.0)
except ValidationError as e:
    print("int float", e.errors()[0]["type"])
