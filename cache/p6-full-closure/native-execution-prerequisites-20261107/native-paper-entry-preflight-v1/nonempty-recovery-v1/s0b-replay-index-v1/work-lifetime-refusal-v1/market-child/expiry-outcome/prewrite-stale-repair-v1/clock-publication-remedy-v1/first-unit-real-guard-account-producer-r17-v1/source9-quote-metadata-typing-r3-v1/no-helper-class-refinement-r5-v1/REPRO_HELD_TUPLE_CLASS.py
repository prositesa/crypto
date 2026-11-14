"""Pure static held-native-tuple compiler witness; never executed."""

from collections.abc import Callable


def factory() -> Callable[[object, str], tuple[object, ...]]:
    raw_type, every, paired, size = type, all, zip, len
    tuple_kind, text_kind = tuple, str

    def require(owner: object, name: str) -> tuple[object, ...]:
        if raw_type(owner) is tuple_kind:
            if name != "quote" or owner.__class__ is not tuple_kind or size(owner) != 4:
                raise RuntimeError("ORIGINAL_CONSTRUCTION_REQUIRED")
            reveal_type(owner)
            actual_source, actual_hub, actual_repository, actual_clock = owner
            return actual_source, actual_hub, actual_repository, actual_clock
        raise RuntimeError("ORIGINAL_CONSUMER_REQUIRED")

    return require
