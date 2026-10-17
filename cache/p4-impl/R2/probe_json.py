from pydantic import BaseModel, ConfigDict, StrictStr, StrictInt, StrictBool, ValidationError

type JsonValue = StrictStr | StrictInt | StrictBool | None | list[JsonValue] | dict[StrictStr, JsonValue]

class M(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")
    body: dict[StrictStr, JsonValue]

print(M(body={"a": [1, True, None, "x", {"b": []}]}))
for bad in ({"a": 1.0}, {"a": 1.5}, {"a": [1.0]}):
    try:
        print(M(body=bad))
    except ValidationError as e:
        print("refused", bad)
print(M.model_validate_json('{"body": {"a": [1, true, null, "x", {"b": []}]}}'))
try:
    M.model_validate_json('{"body": {"a": 1.0}}')
except ValidationError:
    print("json float refused")
