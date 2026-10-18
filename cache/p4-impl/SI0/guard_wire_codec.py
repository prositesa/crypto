# ---------------------------------------------------------------------------------------------
# The codec: writing
# ---------------------------------------------------------------------------------------------


def _text(value: str) -> str:
    plain = str.__str__(value)
    try:
        plain.encode("utf-8")
    except UnicodeEncodeError:
        raise WireError("text holds a lone surrogate: it is not Unicode") from None
    return plain


@cache
def _hints(record_type: type) -> Mapping[str, object]:
    return types.MappingProxyType(typing.get_type_hints(record_type))


def _union_arms(hint: object) -> tuple[object, ...] | None:
    origin = typing.get_origin(hint)
    if origin is typing.Union or origin is types.UnionType:
        return typing.get_args(hint)
    return None


def _is_record_type(hint: object) -> bool:
    return isinstance(hint, type) and is_dataclass(hint)


def _fits(value: object, hint: object) -> bool:
    """True if ``value`` is a value of the non-union type ``hint``."""
    origin = typing.get_origin(hint)
    if origin is tuple:
        return isinstance(value, tuple)
    if origin is Mapping:
        return isinstance(value, Mapping)
    if hint is _NONE_TYPE:
        return value is None
    if hint is int:
        return isinstance(value, int) and not isinstance(value, bool)
    if _is_record_type(hint):
        return type(value) is hint
    return isinstance(hint, type) and isinstance(value, hint)


def _key_text(key: object, hint: object) -> str:
    if not _fits(key, hint) or not isinstance(key, str):
        raise WireError("a mapping key of the wrong type")
    return _text(key.value if isinstance(key, Enum) else key)


def _plain_scalar(value: object, hint: object) -> object:
    if not _fits(value, hint):
        raise WireError(f"a value of type {type(value).__name__} where {hint!r} is expected")
    if isinstance(value, Enum):
        return _text(str(value.value))
    if isinstance(value, Decimal):
        return value
    if isinstance(value, str):
        return _text(value)
    return value


def _plain(value: object, hint: object, depth: int) -> object:
    """``value`` (of type ``hint``) as plain JSON-ready Python, checked against the type."""
    if depth > MAX_NESTING:
        raise WireError(f"nested deeper than {MAX_NESTING} levels")
    arms = _union_arms(hint)
    if arms is not None:
        matching = [arm for arm in arms if _fits(value, arm)]
        if len(matching) != 1:
            raise WireError(f"a value of type {type(value).__name__} fits no single arm")
        return _plain(value, matching[0], depth)
    origin = typing.get_origin(hint)
    if origin is tuple:
        if not isinstance(value, tuple):
            raise WireError("a sequence field holds a tuple")
        (item_hint, _) = typing.get_args(hint)
        return [_plain(item, item_hint, depth + 1) for item in value]
    if origin is Mapping:
        if not isinstance(value, Mapping):
            raise WireError("a mapping field holds a Mapping")
        key_hint, value_hint = typing.get_args(hint)
        return {
            _key_text(key, key_hint): _plain(item, value_hint, depth + 1)
            for key, item in value.items()
        }
    if _is_record_type(hint):
        if type(value) is not hint:
            raise WireError(f"a {type(value).__name__} where a {hint!r} is expected")
        return {
            name: _plain(getattr(value, name), field_hint, depth + 1)
            for name, field_hint in _hints(typing.cast("type", hint)).items()
        }
    return _plain_scalar(value, hint)


def encode(record: object) -> bytes:
    """The canonical JSON bytes of one wire record (ASCII, therefore also UTF-8).

    Raises:
        WireError: ``record`` is not an instance of a type of ``RECORD_TYPES``, or holds a value
            with no wire form (a float, NaN, an out-of-bounds Decimal, a lone surrogate, a value
            of the wrong type).
    """
    if not any(type(record) is record_type for record_type in RECORD_TYPES):
        raise WireError(f"{type(record).__name__} is not a wire record")
    plain = _plain(record, type(record), 0)
    try:
        return canonical_bytes(plain)
    except CanonicalJsonError as exc:
        raise WireError(str(exc)) from None


# ---------------------------------------------------------------------------------------------
# The codec: reading
# ---------------------------------------------------------------------------------------------


def _loads_strict(data: bytes) -> object:
    try:
        return loads_strict(data)
    except CanonicalJsonError as exc:
        raise WireError(str(exc)) from None


def _decimal_from(plain: object) -> Decimal:
    if not isinstance(plain, str):
        raise WireError("a Decimal is a JSON string")
    try:
        value = Decimal(plain)
    except InvalidOperation:
        raise WireError("not a decimal number") from None
    if not value.is_finite() or decimal_text(value) != plain:
        raise WireError("a Decimal is written in its canonical text")
    return value


def _int_from(plain: object) -> int:
    if not isinstance(plain, int) or isinstance(plain, bool):
        raise WireError("an integer is expected")
    return plain


def _bool_from(plain: object) -> bool:
    if not isinstance(plain, bool):
        raise WireError("true or false is expected")
    return plain


def _str_from(plain: object) -> str:
    if not isinstance(plain, str):
        raise WireError("a string is expected")
    return plain


def _none_from(plain: object) -> None:
    if plain is not None:
        raise WireError("null is expected")


_SCALARS: Final[Mapping[object, Callable[[object], object]]] = types.MappingProxyType(
    {
        Decimal: _decimal_from,
        int: _int_from,
        bool: _bool_from,
        str: _str_from,
        _NONE_TYPE: _none_from,
    }
)


def _scalar_from(plain: object, hint: object) -> object:
    reader = _SCALARS.get(hint)
    if reader is not None:
        return reader(plain)
    if isinstance(hint, type) and issubclass(hint, Enum) and isinstance(plain, str):
        try:
            return hint(plain)
        except ValueError:
            raise WireError(f"{plain[:32]!r} is not a value of {hint.__name__}") from None
    raise WireError(f"no reader for {hint!r}")


def _record_from(plain: object, record_type: type, depth: int) -> object:
    if not isinstance(plain, dict):
        raise WireError(f"a {record_type.__name__} is a JSON object")
    hints = _hints(record_type)
    if set(plain) != set(hints):
        raise WireError(f"the fields of {record_type.__name__} are exactly its schema")
    values = {name: _build(plain[name], hint, depth + 1) for name, hint in hints.items()}
    constructor: Callable[..., object] = record_type
    try:
        return constructor(**values)
    except (ValueError, TypeError) as exc:
        raise WireError(f"{record_type.__name__}: {exc}") from None


def _union_from(plain: object, arms: tuple[object, ...], depth: int) -> object:
    built: list[object] = []
    for arm in arms:
        try:
            built.append(_build(plain, arm, depth))
        except WireError:
            continue
    if len(built) != 1:
        raise WireError("a value fits no single arm of its type")
    return built[0]


def _build(plain: object, hint: object, depth: int) -> object:
    """The value of type ``hint`` that ``plain`` (parsed JSON) stands for, checked."""
    if depth > MAX_NESTING:
        raise WireError(f"nested deeper than {MAX_NESTING} levels")
    arms = _union_arms(hint)
    if arms is not None:
        return _union_from(plain, arms, depth)
    origin = typing.get_origin(hint)
    if origin is tuple:
        if not isinstance(plain, list):
            raise WireError("a sequence is a JSON array")
        (item_hint, _) = typing.get_args(hint)
        return tuple(_build(item, item_hint, depth + 1) for item in plain)
    if origin is Mapping:
        if not isinstance(plain, dict):
            raise WireError("a mapping is a JSON object")
        key_hint, value_hint = typing.get_args(hint)
        return types.MappingProxyType(
            {
                _scalar_from(key, key_hint): _build(item, value_hint, depth + 1)
                for key, item in plain.items()
            }
        )
    if isinstance(hint, type) and _is_record_type(hint):
        return _record_from(plain, hint, depth)
    return _scalar_from(plain, hint)


def decode[RecordT](record_type: type[RecordT], data: bytes) -> RecordT:
    """The wire record of type ``record_type`` that ``data`` holds.

    Raises:
        WireError: ``record_type`` is not a type of ``RECORD_TYPES``; ``data`` is not strict JSON
            (a byte order mark, not UTF-8, too deep, a fraction, an exponent, NaN, Infinity, a
            duplicate key); a field is missing, unknown or of the wrong type; or ``data`` is not
            exactly the canonical form of the record it decodes to.
    """
    if not any(record_type is known for known in RECORD_TYPES):
        raise WireError(f"{getattr(record_type, '__name__', record_type)!r} is not a wire record")
    value = _record_from(_loads_strict(data), record_type, 0)
    if not isinstance(value, record_type):
        raise WireError("the decoded value is not of the requested type")
    if encode(value) != data:
        raise WireError("the bytes are not the canonical form of the record")
    return value
