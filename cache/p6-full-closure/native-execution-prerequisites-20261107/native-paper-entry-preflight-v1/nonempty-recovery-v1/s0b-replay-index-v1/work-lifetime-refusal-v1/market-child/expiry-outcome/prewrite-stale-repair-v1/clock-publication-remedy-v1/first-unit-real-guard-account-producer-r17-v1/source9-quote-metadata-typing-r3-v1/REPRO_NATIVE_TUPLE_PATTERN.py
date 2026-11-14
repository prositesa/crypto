"""Pure static compiler witness; never executed and no product imports."""

from types import FunctionType


def defining(candidate: object) -> FunctionType:
    if type(candidate) is not FunctionType:
        raise RuntimeError("ORIGINAL_FUNCTION_REQUIRED")
    return candidate


def factory() -> None:
    raw_type, every, paired, size = type, all, zip, len
    tuple_kind, text_kind = tuple, str

    def require(owner: object) -> tuple[object, ...]:
        if raw_type(owner) is tuple_kind:
            match owner:
                case tuple_kind() as actual_owner:
                    reveal_type(actual_owner)
                    values: tuple[object, ...] = actual_owner
                    if size(values) != 4:
                        raise RuntimeError("ORIGINAL_CONSTRUCTION_REQUIRED")
                    a, b, c, d = values
                    return (a, b, c, d)
                case _:
                    raise RuntimeError("ORIGINAL_CONSTRUCTION_REQUIRED")
        raise RuntimeError("ORIGINAL_CONSUMER_REQUIRED")

    reveal_type(require)
