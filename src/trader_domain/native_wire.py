"""Original native dataclass wire codec, shared by producers and the lab (L0).

The caller owns transport and allocation bounds. This is the existing recorded
job codec: dump through the native adapter before normalizing unordered sets,
and decode only strict canonical JSON that survives the same typed encoding.
"""

from collections.abc import Mapping

from pydantic import TypeAdapter

from trader_domain.canonical_json import canonical_bytes, loads_strict
from trader_domain.risk_records import plain


def _wire_plain(value: object) -> object:
    if isinstance(value, Mapping):
        return {key: _wire_plain(item) for key, item in value.items()}
    if isinstance(value, set | frozenset):
        return sorted((_wire_plain(item) for item in value), key=canonical_bytes)
    if isinstance(value, tuple | list):
        return [_wire_plain(item) for item in value]
    return plain(value)


def native_wire[T](adapter: TypeAdapter[T], value: T) -> str:
    """Canonical existing dataclass codec, including deterministic unordered sets."""
    return canonical_bytes(_wire_plain(adapter.dump_python(value, warnings="error"))).decode(
        "ascii"
    )


def _canonical_wire(text: str) -> bytes:
    data = text.encode("utf-8")
    if canonical_bytes(loads_strict(data)) != data:
        raise ValueError("recorded embedded JSON uses its original canonical bytes")
    return data


def decode_native_wire[T](adapter: TypeAdapter[T], text: str) -> T:
    value = adapter.validate_json(_canonical_wire(text), strict=True)
    if native_wire(adapter, value) != text:
        raise ValueError("recorded typed JSON has no discarded, defaulted or altered fields")
    return value
