"""Canonical JSON: one byte form for one value, its SHA-256, and the content-addressed ids (L0).

"Which exact bytes stand for this value, so that a hash, a golden file, a journal chain or an id
is the same on every machine and in every process?" One answer for the whole program:

* keys sorted (code point order), separators ``,`` and ``:`` with no white space;
* ASCII only: every character outside ASCII is written as a ``\\uXXXX`` escape, so the bytes are
  ASCII and therefore also UTF-8; a lone surrogate (text that is not Unicode) is refused;
* a ``Decimal`` is written as a JSON STRING holding its canonical text (``decimal_text``: plain
  digits, no exponent, no trailing zeros, so ``1.50`` and ``1.5`` give the same bytes); a JSON
  number is only ever an integer;
* a float is REFUSED (whatever its value), and so are NaN and the infinities in any form, a
  ``Decimal`` larger than the exchange bounds, a key that is not text, a type that has no JSON
  form, and nesting deeper than ``MAX_NESTING``;
* ``None``, ``True`` and ``False`` are ``null``, ``true`` and ``false``; a tuple or a list is an
  array; a ``Mapping`` is an object; a ``StrEnum`` or an ``IntEnum`` member is its value.

``loads_strict`` is the matching reader for bytes that came from another process: it refuses a
byte order mark, text that is not UTF-8, any number with a fraction or an exponent, ``NaN`` and
``Infinity``, a key that occurs twice in one object, and nesting deeper than ``MAX_NESTING``
(checked BEFORE parsing, so a frame of ten thousand brackets is refused without a
``RecursionError``).

``content_id`` is the deterministic id formula of GLOSSARY 2.13 (``opportunity_id``,
``trade_intent_id``): a prefix, then the first 26 characters of the Crockford base32 form of the
SHA-256 of the canonical bytes. The base32 form reads the digest as one big-endian bit string,
five bits per character, most significant bit first, so the 26 characters are the first 130 bits.

Owner document: GLOSSARY.md 0.5 (numbers: decimal strings in JSON, Decimal in code; floats never
    for money) and 2.13 (id formats); the brain plan of 2026-10-15, task B1 (wire, ids,
    canonical JSON) and section 6 (determinism: no random, no uuid, deterministic ids); the
    Phase 4 plan, task R2 (``risk_records``: sorted keys, ASCII, Decimal as canonical text),
    which imports this module rather than defining a second encoder (GL 4.1 single definition).
Filled in: the early brain (brain plan task B1, 2026-10-15), Stage A; shared with Phase 4.

Pure L0: no I/O, no clock, no randomness, no process state.
"""

import hashlib
import json
import re
from collections.abc import Mapping
from decimal import Decimal
from itertools import accumulate
from typing import Final

from trader_domain.contract_family import decimal_text
from trader_domain.exchange_models import DECIMAL_MAX_DIGITS, DECIMAL_MAX_EXPONENT

MAX_NESTING: Final = 32
"""Engineering bound, no document id: the deepest array or object nesting written or read. The
link frames of the brain need 4 levels; a journal record a few more."""

CONTENT_ID_CHARS: Final = 26
"""GLOSSARY 2.13: "first 26 characters of Crockford base32 of SHA-256 of canonical {...}"."""

CROCKFORD_ALPHABET: Final = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"
"""Crockford base32 (GLOSSARY 2.13, the ULID alphabet): no I, L, O or U."""

_BITS_PER_CHAR: Final = 5
_CHAR_MASK: Final = (1 << _BITS_PER_CHAR) - 1
_BITS_PER_BYTE: Final = 8
_SEPARATORS: Final = (",", ":")
_UTF8_BOM: Final = b"\xef\xbb\xbf"
_ID_PREFIX: Final = re.compile(r"[a-z][a-z0-9]{0,7}_")
# A JSON string (possessive, so an unterminated one costs one linear scan) and the brackets.
_JSON_STRING: Final = re.compile(r'"(?:[^"\\]++|\\.)*+"', re.DOTALL)
_NOT_A_BRACKET: Final = re.compile(r"[^\[\]{}]")
_OPENING: Final = frozenset("[{")


class CanonicalJsonError(ValueError):
    """A value has no canonical JSON form, or bytes are not acceptable strict JSON."""


# --- writing ------------------------------------------------------------------------------------


def _text(value: str) -> str:
    """The exact ``str`` of ``value`` (the value of a ``StrEnum``), refused if not Unicode."""
    plain = str.__str__(value)
    try:
        plain.encode("utf-8")
    except UnicodeEncodeError:
        raise CanonicalJsonError("text holds a lone surrogate: it is not Unicode") from None
    return plain


def _decimal(value: Decimal) -> str:
    if not value.is_finite():
        raise CanonicalJsonError("NaN and infinity have no canonical form")
    if value != 0 and (
        len(value.as_tuple().digits) > DECIMAL_MAX_DIGITS
        or abs(value.adjusted()) > DECIMAL_MAX_EXPONENT
    ):
        raise CanonicalJsonError("Decimal out of the exchange bounds (GL 0.5 engineering bound)")
    return decimal_text(value)


def _scalar(value: object) -> object:
    """The JSON form of a scalar; ``CanonicalJsonError`` for a float or a type with no form."""
    if value is None or isinstance(value, bool):
        return value
    if isinstance(value, int):
        return int(value)
    if isinstance(value, float):
        raise CanonicalJsonError("a float is refused: write a Decimal or an integer (GL 0.5)")
    if isinstance(value, Decimal):
        return _decimal(value)
    if isinstance(value, str):
        return _text(value)
    raise CanonicalJsonError(f"type {type(value).__name__} has no canonical JSON form")


def _plain(value: object, depth: int) -> object:
    """``value`` as plain JSON-ready Python (dict, list, str, int, bool, None), checked."""
    if value is None or type(value) is bool or type(value) is int:
        return value
    if type(value) is str:
        return _text(value)
    if isinstance(value, Mapping):
        if depth >= MAX_NESTING:
            raise CanonicalJsonError(f"nested deeper than {MAX_NESTING} levels")
        result: dict[str, object] = {}
        for key, item in value.items():
            if not isinstance(key, str):
                raise CanonicalJsonError("an object key must be text")
            result[_text(key)] = _plain(item, depth + 1)
        if len(result) != len(value):
            raise CanonicalJsonError("two keys of one object have the same text")
        return result
    if isinstance(value, list | tuple):
        if depth >= MAX_NESTING:
            raise CanonicalJsonError(f"nested deeper than {MAX_NESTING} levels")
        return [_plain(item, depth + 1) for item in value]
    return _scalar(value)


def canonical_bytes(value: object) -> bytes:
    """The canonical JSON bytes of ``value`` (ASCII, therefore also UTF-8).

    Raises:
        CanonicalJsonError: ``value`` holds a float, NaN or infinity, an out-of-bounds Decimal, a
            key that is not text, a lone surrogate, a type with no JSON form, or is nested deeper
            than ``MAX_NESTING``.
    """
    text = json.dumps(
        _plain(value, 0),
        sort_keys=True,
        separators=_SEPARATORS,
        ensure_ascii=True,
        allow_nan=False,
    )
    return text.encode("ascii")


def canonical_sha256(value: object) -> str:
    """The lower-case hex SHA-256 of ``canonical_bytes(value)``."""
    return hashlib.sha256(canonical_bytes(value)).hexdigest()


def crockford_base32(data: bytes) -> str:
    """``data`` as Crockford base32: five bits per character, most significant bit first.

    The last character is padded with zero bits on the right; no ``=`` padding is written.
    """
    bit_count = len(data) * _BITS_PER_BYTE
    chars = -(-bit_count // _BITS_PER_CHAR)
    number = int.from_bytes(data, "big") << (chars * _BITS_PER_CHAR - bit_count)
    return "".join(
        CROCKFORD_ALPHABET[(number >> (_BITS_PER_CHAR * (chars - 1 - index))) & _CHAR_MASK]
        for index in range(chars)
    )


def content_id(prefix: str, value: object) -> str:
    """GLOSSARY 2.13: ``prefix`` + the first 26 Crockford base32 characters of the SHA-256 of
    ``canonical_bytes(value)``. The same value gives the same id in every process.

    Raises:
        CanonicalJsonError: ``prefix`` is not 1 to 8 lower-case letters or digits (starting with
            a letter) followed by ``_``, or ``value`` has no canonical form.
    """
    if _ID_PREFIX.fullmatch(prefix) is None:
        raise CanonicalJsonError(f"not an id prefix: {prefix[:16]!r}")
    digest = hashlib.sha256(canonical_bytes(value)).digest()
    return prefix + crockford_base32(digest)[:CONTENT_ID_CHARS]


# --- reading ------------------------------------------------------------------------------------


def nesting_depth(text: str) -> int:
    """The deepest bracket nesting of JSON ``text``, brackets inside strings not counted.

    Linear in the length of ``text`` and free of recursion, so it can judge hostile input before
    the parser (which recurses) sees it.
    """
    brackets = _NOT_A_BRACKET.sub("", _JSON_STRING.sub("", text))
    steps = (1 if char in _OPENING else -1 for char in brackets)
    return max(accumulate(steps), default=0)


def _refuse_float(text: str) -> object:
    raise CanonicalJsonError(f"a number with a fraction or exponent is refused: {text[:24]}")


def _refuse_constant(text: str) -> object:
    raise CanonicalJsonError(f"{text} is refused")


def _unique_keys(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result = dict(pairs)
    if len(result) != len(pairs):
        raise CanonicalJsonError("a key occurs twice in one object")
    return result


def loads_strict(data: bytes) -> object:
    """Parse JSON bytes from another process, refusing everything canonical JSON never holds.

    Raises:
        CanonicalJsonError: a byte order mark, bytes that are not UTF-8, nesting deeper than
            ``MAX_NESTING``, a number with a fraction or an exponent, ``NaN`` or ``Infinity``, a
            duplicate key, or text that is not JSON.
    """
    if data.startswith(_UTF8_BOM):
        raise CanonicalJsonError("a byte order mark is refused")
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        raise CanonicalJsonError("the bytes are not UTF-8") from None
    if nesting_depth(text) > MAX_NESTING:
        raise CanonicalJsonError(f"nested deeper than {MAX_NESTING} levels")
    try:
        return json.loads(
            text,
            parse_float=_refuse_float,
            parse_constant=_refuse_constant,
            object_pairs_hook=_unique_keys,
        )
    except CanonicalJsonError:
        raise
    except (ValueError, RecursionError) as exc:
        raise CanonicalJsonError(f"not JSON: {type(exc).__name__}") from None


def health_canonical_check() -> None:
    """Authenticate only the original callbacks consumed by the closed health path."""
    if HEALTH_CANONICAL_ORIGINALS is not _HEALTH_CANONICAL_ORIGINALS:
        raise _HEALTH_CANONICAL_ERROR("invalid message")
    if type(Mapping) is not _HEALTH_CANONICAL_MAPPING_META:
        raise _HEALTH_CANONICAL_ERROR("invalid message")
    error_class, error_mro, error_bindings = _HEALTH_CANONICAL_JSON_ERROR
    actual_mro = type.__getattribute__(error_class, "__mro__")
    current = type.__getattribute__(error_class, "__dict__")
    if (
        len(actual_mro) != len(error_mro)
        or any(
            actual is not original for actual, original in zip(actual_mro, error_mro, strict=True)
        )
        or len(current) != len(error_bindings)
        or any(
            current.get(key, _HEALTH_CANONICAL_ABSENT) is not value for key, value in error_bindings
        )
    ):
        raise _HEALTH_CANONICAL_ERROR("invalid message")
    for (
        owner,
        name,
        function,
        code,
        namespace,
        bindings,
        closure,
        contents,
    ) in _HEALTH_CANONICAL_CALLBACKS:
        original = (
            namespace.get(name, _HEALTH_CANONICAL_ABSENT)
            if owner is None
            else type.__getattribute__(owner, "__dict__").get(name, _HEALTH_CANONICAL_ABSENT)
        )
        if (
            original is not function
            or function.__code__ is not code
            or function.__globals__ is not namespace
            or function.__closure__ is not closure
            or any(
                namespace.get(key, _HEALTH_CANONICAL_ABSENT) is not value for key, value in bindings
            )
        ):
            raise _HEALTH_CANONICAL_ERROR("invalid message")
        if closure is not None:
            try:
                if len(closure) != len(contents) or any(
                    cell.cell_contents is not value
                    for cell, value in zip(closure, contents, strict=True)
                ):
                    raise _HEALTH_CANONICAL_ERROR("invalid message")
            except ValueError:
                raise _HEALTH_CANONICAL_ERROR("invalid message") from None


# The defining producer retains these exact functions before a health consumer
# imports them. Existing JSON and money algorithms above remain unchanged.
_HEALTH_CANONICAL_ABSENT: Final = object()
_HEALTH_CANONICAL_ERROR: Final = ValueError
_HEALTH_CANONICAL_MAPPING_META: Final = type(Mapping)
_HEALTH_CANONICAL_JSON_ERROR: Final = (
    CanonicalJsonError,
    type.__getattribute__(CanonicalJsonError, "__mro__"),
    tuple(type.__getattribute__(CanonicalJsonError, "__dict__").items()),
)
_HEALTH_CANONICAL_CALLBACKS: Final = tuple(
    (
        owner,
        name,
        function,
        function.__code__,
        function.__globals__,
        tuple(
            (key, function.__globals__.get(key, _HEALTH_CANONICAL_ABSENT))
            for key in function.__code__.co_names
        ),
        function.__closure__,
        tuple(cell.cell_contents for cell in function.__closure__ or ()),
    )
    for owner, name, function in (
        (None, "_plain", _plain),
        (None, "_scalar", _scalar),
        (None, "_text", _text),
        (None, "_decimal", _decimal),
        (None, "canonical_bytes", canonical_bytes),
        (None, "nesting_depth", nesting_depth),
        (None, "_unique_keys", _unique_keys),
        (None, "_refuse_float", _refuse_float),
        (None, "_refuse_constant", _refuse_constant),
        (None, "loads_strict", loads_strict),
        (
            _HEALTH_CANONICAL_MAPPING_META,
            "__instancecheck__",
            type.__getattribute__(_HEALTH_CANONICAL_MAPPING_META, "__dict__")["__instancecheck__"],
        ),
    )
)
_HEALTH_CANONICAL_ORIGINALS: Final = (
    health_canonical_check,
    health_canonical_check.__code__,
    health_canonical_check.__globals__,
    tuple(
        (key, health_canonical_check.__globals__.get(key, _HEALTH_CANONICAL_ABSENT))
        for key in health_canonical_check.__code__.co_names
        if key not in ("_HEALTH_CANONICAL_ORIGINALS", "HEALTH_CANONICAL_ORIGINALS")
    ),
    health_canonical_check.__closure__,
    tuple(cell.cell_contents for cell in health_canonical_check.__closure__ or ()),
    _HEALTH_CANONICAL_ABSENT,
)
HEALTH_CANONICAL_ORIGINALS: Final = _HEALTH_CANONICAL_ORIGINALS
