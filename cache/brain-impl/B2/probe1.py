from enum import StrEnum
from decimal import Decimal
from typing import Annotated, Literal
from pydantic import BaseModel, ConfigDict, Field, StrictInt, StrictStr, BeforeValidator, ValidationError, TypeAdapter
import json

class S(StrEnum):
    A = "A"
    B = "B"

class Inner(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)
    n: Annotated[StrictInt, Field(ge=1, le=98)]

class M(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)
    sid: Literal["x.v1"]
    s: Annotated[S, Field(strict=False)]
    t: Annotated[tuple[Inner, ...], Field(max_length=2)]
    txt: Annotated[StrictStr, BeforeValidator(lambda v: v.replace("\x00", "") if isinstance(v, str) else v), Field(max_length=3)]
    u: Literal["INSUFFICIENT_DATA"] | Inner

for label, data in [
    ("py dict+list", {"sid": "x.v1", "s": "A", "t": [{"n": 1}], "txt": "ab\x00c", "u": "INSUFFICIENT_DATA"}),
    ("py tuple", {"sid": "x.v1", "s": "A", "t": ({"n": 1},), "txt": "abc", "u": {"n": 3}}),
    ("py decimal int", {"sid": "x.v1", "s": "A", "t": ({"n": Decimal(1)},), "txt": "abc", "u": {"n": 3}}),
]:
    try:
        print(label, M.model_validate(data))
    except ValidationError as e:
        print(label, "ERR", e.errors(include_url=False))

for label, text in [
    ("json ok", '{"sid": "x.v1", "s": "A", "t": [{"n": 1}], "txt": "abc", "u": {"n": 2}}'),
    ("json float", '{"sid": "x.v1", "s": "A", "t": [{"n": 1.0}], "txt": "abc", "u": "INSUFFICIENT_DATA"}'),
    ("json NaN", '{"sid": "x.v1", "s": "A", "t": [{"n": NaN}], "txt": "abc", "u": "INSUFFICIENT_DATA"}'),
    ("json dup", '{"sid": "x.v1", "sid": "x.v1", "s": "B", "t": [], "txt": "abc", "u": "INSUFFICIENT_DATA"}'),
    ("json surrogate", '{"sid": "x.v1", "s": "B", "t": [], "txt": "\ud800", "u": "INSUFFICIENT_DATA"}'),
    ("json enum bad", '{"sid": "x.v1", "s": "C", "t": [], "txt": "a", "u": "INSUFFICIENT_DATA"}'),
]:
    try:
        print(label, M.model_validate_json(text))
    except ValidationError as e:
        print(label, "ERR", [(x["loc"], x["type"], x["msg"]) for x in e.errors(include_url=False)])

print(json.dumps(M.model_json_schema(), indent=None))

class P(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)
    d: Annotated[Decimal, BeforeValidator(lambda v: Decimal(v) if isinstance(v, str) else v)]
    e: S
print(P.model_validate_json('{"d": "1.5", "e": "A"}'))
try:
    print(P.model_validate({"d": "1.5", "e": "A"}))
except ValidationError as e:
    print("P py ERR", e.errors(include_url=False))
