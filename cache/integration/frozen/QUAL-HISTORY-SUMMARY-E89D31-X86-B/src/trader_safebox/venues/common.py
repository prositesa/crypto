"""The endpoint allow-list of the safe box and its canonical request builders (task SI2).

Owner document: .cache/si-design/PLAN.md section 4.6 (the endpoint rows, the refused-by-name
    list, the rule on the sets), 4.5 (G1 ALLOWLIST: deny before allow, the protect-form
    parameters required PRESENT, a core client id with a guard role refused; VALID_STOP; G18: every
    row carries its DOC weight), 4.4 (gate.read is GET only except the exact READ rows), 6.D (the
    Kraken rows, ``enabled`` false until KR15) and SI AMENDMENT FV (every row carries ``licensed``;
    "refused by name: every spot path or category" becomes "every path of a product that is OFF,
    unlicensed or not built").
Filled in: task SI2 of the SAFE BOX plan (cache candidate; no signing, no network).

The rows are DATA (``trader_safebox/data/allowlist/<venue>.json``), pinned by the frozen PIN tests;
this module reads them, refuses a malformed table as a whole (fail closed) and judges a request
against them. Nothing here signs, opens a connection or reads a clock.

The order of the checks (G1): the row (or the read prefix), its kind, segment, minter, ``enabled``
and ``licensed`` flags and host; the parameters' shape; DENY (the refused-by-name list, before the
allow rows); the product of the request (a request that belongs to a product that is not built or
not licensed is refused, SI AMENDMENT FV; whether a built product is switched ON is G3's, because
several products share one write path and risk-reducing requests pass under OFF, FV-L2); the closed
parameter schema with its rules; the client-id roles; the canonical encoding. Every refusal is an
``AllowlistRefusedError`` whose code is ``GuardCode.ALLOWLIST`` (categorical) with zero bytes built.

Pure and stdlib only: no I/O except reading the four data files once, no clock, no ``trader*``.
"""

import json
import re
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from decimal import Decimal
from enum import StrEnum
from functools import cached_property
from pathlib import Path
from types import MappingProxyType
from typing import Final, Protocol, Self
from urllib.parse import quote

from trader_safebox.codes import GuardCode
from trader_safebox.wire import Venue

# ---------------------------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------------------------

DATA_DIRECTORY: Final = Path(__file__).resolve().parent.parent / "data" / "allowlist"
"""Where the four allow-list files live (``<venue>.json``, the venue name in lower case)."""
DATA_FORMAT: Final = 1
READ_METHOD: Final = "GET"
"""The one method of a signed read under a prefix (4.4 gate.read: the method never comes from
the caller and never from a WRITE row)."""
ANY_METHOD: Final = "*"
GUARD_ROLES: Final = frozenset({"gps", "gfl", "gfd"})
"""The client-id roles only sbox's own guard/backstops.py mints (4.4, 4.6; CA-16)."""
OWN_CLIENT_ID_RE: Final = re.compile(
    r"(?:ent|add|rpl|red|cls|stp|tkp|trl|emg|bkp|brc|lqr|xsc|kfl|man|drl|lgu|gps|gfl|gfd)"
    r"[LPSB][0-9]{2}[0-9A-HJKMNP-TV-Z]{26}",
    re.ASCII,
)
"""The safe box's own copy of P5's OWN_CLIENT_ID_RE (P5 AMENDMENT 4: role3 + book + attempt2 + 26
Crockford base32, 32 characters, no dash; drl and lgu appended) with gps, gfl and gfd appended
(P5 AMENDMENT 5 E1). Used with ``fullmatch``."""
ROLE_LENGTH: Final = 3
MAX_PARAMS: Final = 32
"""More parameters than any row has (Bybit order/create has 24); a longer list is refused."""
MAX_REQUEST_BYTES: Final = 8192
"""An encoded request (path, query, body and headers) above this size is refused (oversize)."""
MAX_PATH_LENGTH: Final = 200
KEY_TEXT: Final = re.compile(r"[A-Za-z][A-Za-z0-9_]{0,63}", re.ASCII)
VALUE_TEXT: Final = re.compile(r"[\x21-\x7e]{1,256}", re.ASCII)
"""Printable ASCII without white space: no control character, no unicode, at most 256."""
PATH_TEXT: Final = re.compile(r"(?:/[A-Za-z0-9_-]+)+", re.ASCII)
"""A path: ``/`` separated segments of letters, digits, ``_`` and ``-``. No dot segment, no
percent-encoding, no empty segment, no query, no unicode."""
PREFIX_TEXT: Final = re.compile(r"(?:/[A-Za-z0-9_-]+)+/?", re.ASCII)
HOST_TEXT: Final = re.compile(
    r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?(?:\.[a-z0-9-]{1,63})+", re.ASCII
)
METHOD_TEXT: Final = re.compile(r"[A-Z]{3,7}", re.ASCII)
NAME_TEXT: Final = re.compile(r"[A-Z][A-Z0-9_]{0,63}", re.ASCII)
DECIMAL_TEXT: Final = re.compile(r"(?:0|[1-9][0-9]{0,19})(?:\.[0-9]{1,18})?", re.ASCII)
INT_TEXT: Final = re.compile(r"0|[1-9][0-9]{0,17}", re.ASCII)
BOOL_VALUES: Final = frozenset({"true", "false"})
TOKEN_SEPARATORS: Final = str.maketrans("", "", "-_")
JSON_CONTENT: Final = "application/json"
FORM_CONTENT: Final = "application/x-www-form-urlencoded"
CONTENT_TYPE: Final = "Content-Type"


class AllowlistDataError(ValueError):
    """An allow-list data file is malformed; the venue's table does not load (fail closed)."""


class Reason(StrEnum):
    """Why G1 refused a request (the detail of a GUARD.ALLOWLIST refusal)."""

    UNKNOWN_ROW = "UNKNOWN_ROW"
    WRONG_KIND = "WRONG_KIND"
    WRONG_SEGMENT = "WRONG_SEGMENT"
    WRONG_MINTER = "WRONG_MINTER"
    NOT_ENABLED = "NOT_ENABLED"
    UNLICENSED = "UNLICENSED"
    NOT_BUILT = "NOT_BUILT"
    UNKNOWN_PRODUCT = "UNKNOWN_PRODUCT"
    WRONG_HOST = "WRONG_HOST"
    BAD_PATH = "BAD_PATH"
    NOT_A_READ = "NOT_A_READ"
    DENIED = "DENIED"
    PARAM_SHAPE = "PARAM_SHAPE"
    PARAM_DUPLICATE = "PARAM_DUPLICATE"
    PARAM_UNKNOWN = "PARAM_UNKNOWN"
    PARAM_MISSING = "PARAM_MISSING"
    PARAM_VALUE = "PARAM_VALUE"
    PARAM_RULE = "PARAM_RULE"
    CLIENT_ROLE = "CLIENT_ROLE"
    OVERSIZE = "OVERSIZE"


class AllowlistRefusedError(ValueError):
    """A request outside the allow-list: GUARD.ALLOWLIST (categorical), zero bytes built.

    The detail names the row, the parameter or the rule, never a parameter value."""

    code: Final = GuardCode.ALLOWLIST

    def __init__(self, reason: Reason, detail: str) -> None:
        super().__init__(f"{reason.value}: {detail}")
        self.reason = reason
        self.detail = detail


class Kind(StrEnum):
    """A row's kind (4.6): an exact WRITE row, or a READ row (GET with its DOC weight, or an exact
    non-GET READ row with a closed schema)."""

    READ = "READ"
    WRITE = "WRITE"


class Minter(StrEnum):
    """Who asks for the request: core over gate.write, or sbox's own guard (backstops, its own
    user stream). A guard role or a guard-only row from CORE is refused (4.4, 4.6)."""

    CORE = "CORE"
    GUARD = "GUARD"


class ParamType(StrEnum):
    """The closed value types of a parameter schema."""

    ENUM = "enum"
    PATTERN = "pattern"
    DECIMAL = "decimal"
    INT = "int"
    BOOL = "bool"
    CLIENT_ID = "client_id"


class JsonType(StrEnum):
    """How a value is written in a JSON body (Bybit and OKX)."""

    STRING = "string"
    NUMBER = "number"
    BOOL = "bool"


class BodyShape(StrEnum):
    """The body form of a row: the venue's default, or a JSON array of exactly one object (the
    OKX cancel-algos form with one own algo; a batch is refused by name)."""

    DEFAULT = "DEFAULT"
    JSON_ARRAY_ONE = "JSON_ARRAY_ONE"


class Encoding(StrEnum):
    """The venue's write encoding: Binance query, Bybit and OKX JSON, Kraken form (6.D)."""

    QUERY = "QUERY"
    JSON = "JSON"
    FORM = "FORM"


class AtomOp(StrEnum):
    """The closed operators of the rule language of the data files."""

    IN = "in"
    NOT_IN = "not_in"
    PRESENT = "present"
    ABSENT = "absent"
    SAME = "same"
    ROLE_IN = "role_in"
    MATCHES = "matches"


class DenyMatch(StrEnum):
    """How a refused-by-name entry matches a request."""

    SUBSTRING = "token"
    PREFIX = "prefix"
    PATH = "path"
    HOST = "host"
    PARAM = "param"


# ---------------------------------------------------------------------------------------------
# The strict reader of the data files
# ---------------------------------------------------------------------------------------------


def _unique_object(pairs: list[tuple[str, object]]) -> dict[str, object]:
    found: dict[str, object] = {}
    for key, value in pairs:
        if key in found:
            raise AllowlistDataError(f"duplicate key {key!r}")
        found[key] = value
    return found


def _no_constant(text: str) -> object:
    raise AllowlistDataError(f"non-finite number {text}")


def _no_float(text: str) -> object:
    raise AllowlistDataError(f"fraction {text} (the data holds Decimal values as strings)")


def parse_document(data: bytes) -> Mapping[str, object]:
    """One data file as a JSON object: UTF-8 without a byte order mark, no duplicate key, no
    float, no NaN."""
    if data.startswith(b"\xef\xbb\xbf"):
        raise AllowlistDataError("byte order mark")
    value = json.loads(
        data.decode("utf-8"),
        object_pairs_hook=_unique_object,
        parse_float=_no_float,
        parse_constant=_no_constant,
    )
    return _obj(value, "document")


def _obj(value: object, where: str) -> Mapping[str, object]:
    if not isinstance(value, dict):
        raise AllowlistDataError(f"{where}: an object is required")
    return value


def _fields(value: object, where: str, required: frozenset[str]) -> Mapping[str, object]:
    found = _obj(value, where)
    if set(found) != required:
        raise AllowlistDataError(f"{where}: keys {sorted(found)} != {sorted(required)}")
    return found


def _str(value: object, where: str, pattern: re.Pattern[str] | None = None) -> str:
    if not isinstance(value, str) or (pattern is not None and not pattern.fullmatch(value)):
        raise AllowlistDataError(f"{where}: a matching string is required")
    return value


def _strs(value: object, where: str, pattern: re.Pattern[str] | None = None) -> tuple[str, ...]:
    if not isinstance(value, list):
        raise AllowlistDataError(f"{where}: a list is required")
    return tuple(_str(item, where, pattern) for item in value)


def _bool(value: object, where: str) -> bool:
    if not isinstance(value, bool):
        raise AllowlistDataError(f"{where}: a boolean is required")
    return value


def _int(value: object, where: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise AllowlistDataError(f"{where}: a non-negative integer is required")
    return value


def _optional_int(value: object, where: str) -> int | None:
    return None if value is None else _int(value, where)


# ---------------------------------------------------------------------------------------------
# Parameter schemas, rules and protect forms
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class ParamSpec:
    """One parameter of a closed schema: its type, values and JSON form."""

    name: str
    kind: ParamType
    required: bool
    values: frozenset[str] = frozenset()
    pattern: re.Pattern[str] | None = None
    minimum: int = 0
    maximum: int = 0
    extras: frozenset[str] = frozenset()
    json_type: JsonType = JsonType.STRING

    def accepts(self, value: str) -> bool:
        """True when ``value`` is a value of this parameter."""
        return _ACCEPTS[self.kind](self, value)


def _accepts_pattern(spec: ParamSpec, value: str) -> bool:
    return spec.pattern is not None and spec.pattern.fullmatch(value) is not None


def _accepts_decimal(spec: ParamSpec, value: str) -> bool:
    return value in spec.extras or (
        DECIMAL_TEXT.fullmatch(value) is not None and Decimal(value) > 0
    )


def _accepts_int(spec: ParamSpec, value: str) -> bool:
    return INT_TEXT.fullmatch(value) is not None and spec.minimum <= int(value) <= spec.maximum


_ACCEPTS: Final[Mapping[ParamType, Callable[[ParamSpec, str], bool]]] = MappingProxyType(
    {
        ParamType.ENUM: lambda spec, value: value in spec.values,
        ParamType.PATTERN: _accepts_pattern,
        ParamType.DECIMAL: _accepts_decimal,
        ParamType.INT: _accepts_int,
        ParamType.BOOL: lambda _spec, value: value in BOOL_VALUES,
        ParamType.CLIENT_ID: lambda _spec, value: OWN_CLIENT_ID_RE.fullmatch(value) is not None,
    }
)


_SPEC_KEYS: Final = MappingProxyType(
    {
        ParamType.ENUM: frozenset({"type", "values", "required"}),
        ParamType.PATTERN: frozenset({"type", "pattern", "required"}),
        ParamType.DECIMAL: frozenset({"type", "required"}),
        ParamType.INT: frozenset({"type", "min", "max", "required"}),
        ParamType.BOOL: frozenset({"type", "required"}),
        ParamType.CLIENT_ID: frozenset({"type", "required"}),
    }
)
_OPTIONAL_SPEC_KEYS: Final = frozenset({"json", "extras"})


def _spec(name: str, raw: object, where: str) -> ParamSpec:
    found = _obj(raw, where)
    kind = ParamType(_str(found.get("type"), f"{where}.type"))
    extra_keys = set(found) - _SPEC_KEYS[kind]
    if not _SPEC_KEYS[kind] <= set(found) or not extra_keys <= _OPTIONAL_SPEC_KEYS:
        raise AllowlistDataError(f"{where}: keys {sorted(found)}")
    default_json = JsonType.BOOL if kind is ParamType.BOOL else JsonType.STRING
    return ParamSpec(
        name=name,
        kind=kind,
        required=_bool(found["required"], f"{where}.required"),
        values=frozenset(_strs(found.get("values", []), f"{where}.values", VALUE_TEXT)),
        pattern=(
            re.compile(_str(found["pattern"], f"{where}.pattern"), re.ASCII)
            if kind is ParamType.PATTERN
            else None
        ),
        minimum=_int(found.get("min", 0), f"{where}.min"),
        maximum=_int(found.get("max", 0), f"{where}.max"),
        extras=frozenset(_strs(found.get("extras", []), f"{where}.extras", VALUE_TEXT)),
        json_type=JsonType(_str(found.get("json", default_json.value), f"{where}.json")),
    )


@dataclass(frozen=True, slots=True)
class Atom:
    """One condition of a rule or a protect form, over the request's parameters."""

    op: AtomOp
    param: str
    values: frozenset[str] = frozenset()
    other: str = ""
    pattern: re.Pattern[str] | None = None

    def holds(self, params: Mapping[str, str]) -> bool:
        """True when the condition holds for ``params``."""
        value = params.get(self.param)
        if value is None:
            return self.op in {AtomOp.NOT_IN, AtomOp.ABSENT}
        return _HOLDS[self.op](self, value, params)

    @property
    def names(self) -> frozenset[str]:
        """The parameters the condition reads."""
        return frozenset({self.param, self.other} - {""})


def _matches(atom: Atom, value: str, _params: Mapping[str, str]) -> bool:
    return atom.pattern is not None and atom.pattern.search(value) is not None


_HOLDS: Final[Mapping[AtomOp, Callable[[Atom, str, Mapping[str, str]], bool]]] = MappingProxyType(
    {
        AtomOp.IN: lambda atom, value, _params: value in atom.values,
        AtomOp.NOT_IN: lambda atom, value, _params: value not in atom.values,
        AtomOp.PRESENT: lambda _atom, _value, _params: True,
        AtomOp.ABSENT: lambda _atom, _value, _params: False,
        AtomOp.SAME: lambda atom, value, params: value == params.get(atom.other),
        AtomOp.ROLE_IN: lambda atom, value, _params: value[:ROLE_LENGTH] in atom.values,
        AtomOp.MATCHES: _matches,
    }
)
"""How each operator judges a PRESENT parameter (an absent one: only not_in and absent hold)."""


def _atom(raw: object, where: str) -> Atom:
    found = _obj(raw, where)
    if set(found) == {"same"}:
        first, second = _strs(found["same"], f"{where}.same", KEY_TEXT)
        return Atom(op=AtomOp.SAME, param=first, other=second)
    operators = sorted(set(found) - {"param"})
    if "param" not in found or len(operators) != 1:
        raise AllowlistDataError(f"{where}: keys {sorted(found)}")
    param = _str(found["param"], f"{where}.param", KEY_TEXT)
    op_name = operators[0]
    op = AtomOp(op_name)
    operand = found[op_name]
    if op is AtomOp.PRESENT:
        return Atom(op=AtomOp.PRESENT if _bool(operand, where) else AtomOp.ABSENT, param=param)
    if op is AtomOp.MATCHES:
        return Atom(op=op, param=param, pattern=re.compile(_str(operand, where), re.ASCII))
    if op in {AtomOp.IN, AtomOp.NOT_IN, AtomOp.ROLE_IN}:
        return Atom(op=op, param=param, values=frozenset(_strs(operand, where, VALUE_TEXT)))
    raise AllowlistDataError(f"{where}: operator {op_name!r}")


def _atoms(raw: object, where: str) -> tuple[Atom, ...]:
    if not isinstance(raw, list):
        raise AllowlistDataError(f"{where}: a list is required")
    return tuple(_atom(item, f"{where}[{index}]") for index, item in enumerate(raw))


@dataclass(frozen=True, slots=True)
class Rule:
    """A cross-parameter rule: when every ``when`` atom holds, every ``then`` atom must."""

    when: tuple[Atom, ...]
    then: tuple[Atom, ...]
    why: str

    def broken_by(self, params: Mapping[str, str]) -> bool:
        """True when ``params`` meet the condition but not the requirement."""
        return all(atom.holds(params) for atom in self.when) and not all(
            atom.holds(params) for atom in self.then
        )


def _rule(raw: object, where: str) -> Rule:
    found = _fields(raw, where, frozenset({"when", "then", "why"}))
    return Rule(
        when=_atoms(found["when"], f"{where}.when"),
        then=_atoms(found["then"], f"{where}.then"),
        why=_str(found["why"], f"{where}.why"),
    )


@dataclass(frozen=True, slots=True)
class ParamSchema:
    """A closed parameter schema: an unknown parameter is refused, every required one must be
    present, every value must be a value of its parameter and every rule must hold."""

    specs: Mapping[str, ParamSpec]
    rules: tuple[Rule, ...] = ()

    def check(self, params: Mapping[str, str]) -> None:
        """Refuse ``params`` unless they fit the schema (``AllowlistRefusedError``)."""
        unknown = sorted(set(params) - set(self.specs))
        if unknown:
            raise AllowlistRefusedError(Reason.PARAM_UNKNOWN, ",".join(unknown))
        missing = sorted(
            name for name, spec in self.specs.items() if spec.required and name not in params
        )
        if missing:
            raise AllowlistRefusedError(Reason.PARAM_MISSING, ",".join(missing))
        wrong = sorted(
            name for name, value in params.items() if not self.specs[name].accepts(value)
        )
        if wrong:
            raise AllowlistRefusedError(Reason.PARAM_VALUE, ",".join(wrong))
        for rule in self.rules:
            if rule.broken_by(params):
                raise AllowlistRefusedError(Reason.PARAM_RULE, rule.why)

    @property
    def json_types(self) -> Mapping[str, JsonType]:
        """The JSON form of every parameter."""
        return MappingProxyType({name: spec.json_type for name, spec in self.specs.items()})


def _schema(raw_params: object, raw_rules: object, where: str) -> ParamSchema:
    found = _obj(raw_params, where)
    specs = {
        _str(name, f"{where} name", KEY_TEXT): _spec(name, spec, f"{where}.{name}")
        for name, spec in found.items()
    }
    if not isinstance(raw_rules, list):
        raise AllowlistDataError(f"{where}: rules must be a list")
    rules = tuple(_rule(item, f"{where}.rules[{index}]") for index, item in enumerate(raw_rules))
    for rule in rules:
        for atom in (*rule.when, *rule.then):
            if not atom.names <= set(specs):
                raise AllowlistDataError(f"{where}: a rule names {sorted(atom.names)}")
    return ParamSchema(specs=MappingProxyType(specs), rules=rules)


@dataclass(frozen=True, slots=True)
class ProtectForm:
    """A pinned protect form of a stop-type row (4.5 VALID_STOP): the guard counts an order as
    protection only when its parameters match a VALID_STOP form of its row."""

    form: str
    atoms: tuple[Atom, ...]
    why: str

    def matches(self, params: Mapping[str, str]) -> bool:
        """True when ``params`` have this form."""
        return all(atom.holds(params) for atom in self.atoms)


def _form(raw: object, where: str) -> ProtectForm:
    found = _fields(raw, where, frozenset({"form", "all", "why"}))
    return ProtectForm(
        form=_str(found["form"], f"{where}.form", NAME_TEXT),
        atoms=_atoms(found["all"], f"{where}.all"),
        why=_str(found["why"], f"{where}.why"),
    )


# ---------------------------------------------------------------------------------------------
# Rows, read prefixes, the refused-by-name list and the product selectors
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Row:
    """One allow-list row (4.6): kind, method, path, segments and hosts, DOC weight, the
    ``licensed`` flag (SI AMENDMENT FV), the ``enabled`` flag (6.D: Kraken until KR15), the
    families it serves (the G3 seam of FV-L2) and, for a WRITE or an exact READ row, its closed
    parameter schema with its rules and protect forms. ``params`` is None for a GET read row:
    signed reads are free under their prefixes (4.6 rule on the sets)."""

    id: str
    kind: Kind
    method: str
    segments: tuple[str, ...]
    path: str
    hosts: tuple[str, ...]
    families: tuple[str, ...]
    slot: str
    licensed: bool
    enabled: bool
    guard_only: bool
    pool: str
    weight: int | None
    weight_without_symbol: int | None
    body: BodyShape
    params: ParamSchema | None
    headers: ParamSchema
    protect_forms: tuple[ProtectForm, ...]

    def valid_stop(self, params: Mapping[str, str]) -> bool:
        """True when ``params`` have a VALID_STOP form of this row (4.5; the guard adds the
        side, acknowledgement and price conditions from its own view)."""
        return any(
            form.form == "VALID_STOP" and form.matches(params) for form in self.protect_forms
        )


@dataclass(frozen=True, slots=True)
class ReadPrefix:
    """A signed-read prefix: GET only and free under it (4.6)."""

    host: str
    prefix: str
    segments: tuple[str, ...]
    pool: str


@dataclass(frozen=True, slots=True)
class DenyEntry:
    """One refused-by-name entry. It runs before the allow rows (4.6, G1: deny before allow)."""

    match: DenyMatch
    value: str
    methods: frozenset[str]
    excepts: tuple[str, ...]
    why: str
    allowed: frozenset[str] | None = None
    refused: frozenset[str] | None = None
    path: str | None = None

    def refuses(self, method: str, host: str, path: str, params: Mapping[str, str]) -> bool:
        """True when this entry names the request. Paths compare in lower case; a token compares
        with ``-`` and ``_`` removed as well; an ``except`` ending in ``/`` is a prefix, any
        other an exact path."""
        low = path.lower()
        if not self._applies(method, low):
            return False
        if self.match is DenyMatch.HOST:
            return host == self.value
        if self.match is DenyMatch.PARAM:
            return self._refuses_param(low, params)
        value = self.value.lower()
        return {
            DenyMatch.SUBSTRING: value in low.translate(TOKEN_SEPARATORS),
            DenyMatch.PREFIX: low.startswith(value),
            DenyMatch.PATH: low == value,
        }[self.match]

    def _applies(self, method: str, low: str) -> bool:
        if ANY_METHOD not in self.methods and method not in self.methods:
            return False
        return not any(
            low.startswith(item.lower()) if item.endswith("/") else low == item.lower()
            for item in self.excepts
        )

    def _refuses_param(self, low: str, params: Mapping[str, str]) -> bool:
        if self.path is not None and low != self.path.lower():
            return False
        value = params.get(self.value)
        if value is None:
            return False
        return (self.allowed is not None and value not in self.allowed) or (
            self.refused is not None and value in self.refused
        )


@dataclass(frozen=True, slots=True)
class Selector:
    """How a request is recognised as one product segment (the FV seam): by host, path prefix
    and parameter conditions. The first selector that matches names the request's segment."""

    segment: str
    host: str | None
    prefix: str | None
    when: tuple[Atom, ...]

    def matches(self, host: str, path: str, params: Mapping[str, str]) -> bool:
        """True when the request belongs to this selector's segment."""
        return (
            (self.host is None or host == self.host)
            and (self.prefix is None or path.lower().startswith(self.prefix.lower()))
            and all(atom.holds(params) for atom in self.when)
        )


@dataclass(frozen=True, slots=True)
class Segment:
    """A listing segment of the venue: the designed futures segments and the FV product segments
    (built only when a row names them)."""

    name: str
    hosts: tuple[str, ...]
    families: tuple[str, ...]
    slot: str


@dataclass(frozen=True, slots=True)
class ReplacePlan:
    """A gate.replace_stop plan of the data (6.D RS-KR): place, verify, then cancel."""

    id: str
    enabled: bool
    place: str
    verify: str
    cancel: str
    new_stop_form: str
    cancel_first: bool


@dataclass(frozen=True, slots=True)
class CanonicalRequest:
    """The deterministic request sbox signs and sends (4.4): method, host, path, query, body and
    the non-secret headers, plus the row it came from, its segment, kind, pool and G18 cost.
    The signer (SI4) adds the key, the signature and its timestamp or nonce."""

    method: str
    host: str
    path: str
    query: str
    body: bytes
    nonsecret_headers: tuple[tuple[str, str], ...]
    row_id: str | None
    segment: str
    kind: Kind
    pool: str
    weight: int

    @property
    def size(self) -> int:
        """The bytes of the request line parts, the body and the headers."""
        headers = sum(len(name) + len(value) for name, value in self.nonsecret_headers)
        return len(self.path) + len(self.query) + len(self.body) + headers


# ---------------------------------------------------------------------------------------------
# Canonical encodings (deterministic: sorted keys, fixed separators, ASCII)
# ---------------------------------------------------------------------------------------------


def canonical_query(params: Mapping[str, str]) -> str:
    """``key=value`` pairs sorted by key, joined by ``&``, every value percent-encoded."""
    return "&".join(f"{key}={quote(params[key], safe='')}" for key in sorted(params))


def _typed(value: str, kind: JsonType) -> object:
    match kind:
        case JsonType.BOOL:
            return value == "true"
        case JsonType.NUMBER:
            return int(value)
        case JsonType.STRING:
            return value


def canonical_json(
    params: Mapping[str, str], types: Mapping[str, JsonType], shape: BodyShape
) -> bytes:
    """One JSON object (or, for ``JSON_ARRAY_ONE``, an array holding exactly that object) with
    sorted keys, no white space and ASCII escapes."""
    document: object = {key: _typed(params[key], types[key]) for key in sorted(params)}
    if shape is BodyShape.JSON_ARRAY_ONE:
        document = [document]
    text = json.dumps(document, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return text.encode("ascii")


class Encoder(Protocol):
    """A venue's encoding of a WRITE or exact READ row: (query, body, content headers)."""

    def __call__(
        self, row: Row, params: Mapping[str, str]
    ) -> tuple[str, bytes, tuple[tuple[str, str], ...]]:
        """Encode ``params`` of ``row`` (already checked)."""
        ...


def json_encoder(
    row: Row, params: Mapping[str, str]
) -> tuple[str, bytes, tuple[tuple[str, str], ...]]:
    """The JSON body form (Bybit and OKX V5)."""
    schema = row.params
    if schema is None:  # a GET row never reaches an encoder (the read builder writes the query)
        raise AllowlistRefusedError(Reason.WRONG_KIND, row.id)
    return "", canonical_json(params, schema.json_types, row.body), ((CONTENT_TYPE, JSON_CONTENT),)


def query_encoder(
    row: Row, params: Mapping[str, str]
) -> tuple[str, bytes, tuple[tuple[str, str], ...]]:
    """Every parameter in the query, an empty body (Binance: the DOC allows query parameters on
    every method)."""
    del row
    return canonical_query(params), b"", ()


def form_encoder(
    row: Row, params: Mapping[str, str]
) -> tuple[str, bytes, tuple[tuple[str, str], ...]]:
    """The parameters as a URL-encoded form body (Kraken postData, 6.D POST_BODY_FORM FORM)."""
    del row
    return "", canonical_query(params).encode("ascii"), ((CONTENT_TYPE, FORM_CONTENT),)


# ---------------------------------------------------------------------------------------------
# Parameter normalisation (shape, duplicates, size)
# ---------------------------------------------------------------------------------------------


def normalise(params: Mapping[str, str] | Iterable[tuple[str, str]]) -> Mapping[str, str]:
    """The parameters as a read-only mapping, refusing a non-string or malformed key or value, a
    key given twice (also in another case) and more than ``MAX_PARAMS`` parameters."""
    pairs: Sequence[tuple[object, object]] = (
        list(params.items()) if isinstance(params, Mapping) else list(params)
    )
    if len(pairs) > MAX_PARAMS:
        raise AllowlistRefusedError(Reason.OVERSIZE, f"{len(pairs)} parameters")
    found: dict[str, str] = {}
    folded: set[str] = set()
    for key, value in pairs:
        if not isinstance(key, str) or not KEY_TEXT.fullmatch(key):
            raise AllowlistRefusedError(Reason.PARAM_SHAPE, "a parameter name")
        if not isinstance(value, str) or not VALUE_TEXT.fullmatch(value):
            raise AllowlistRefusedError(Reason.PARAM_SHAPE, key)
        if key.lower() in folded:
            raise AllowlistRefusedError(Reason.PARAM_DUPLICATE, key)
        folded.add(key.lower())
        found[key] = value
    return MappingProxyType(found)


def _hosts_under(hosts: Iterable[str], domains: tuple[str, ...], where: str) -> None:
    for host in hosts:
        if not HOST_TEXT.fullmatch(host) or not any(
            host == domain or host.endswith(f".{domain}") for domain in domains
        ):
            raise AllowlistDataError(f"{where}: host {host!r} is outside the pinned domains")


# ---------------------------------------------------------------------------------------------
# The table of one venue
# ---------------------------------------------------------------------------------------------


_DOCUMENT_KEYS: Final = frozenset(
    {
        "format", "venue", "why", "domains", "write_encoding", "max_read_weight", "segments",
        "row_hosts", "read_prefixes", "rows", "deny", "selectors", "replace", "constants",
    }
)  # fmt: skip
_OPTIONAL_DOCUMENT_KEYS: Final = frozenset({"read_product_aliases"})
_ROW_KEYS: Final = frozenset(
    {
        "id", "kind", "method", "segments", "path", "families", "slot", "licensed", "enabled",
        "minter", "pool", "weight", "weight_without_symbol", "weight_source", "body", "params",
        "headers", "rules", "protect_forms", "why",
    }
)  # fmt: skip
_DENY_KEYS: Final = frozenset({"match", "value", "methods", "except", "why"})
_DENY_PARAM_KEYS: Final = _DENY_KEYS | {"allowed", "refused", "path"}


@dataclass(frozen=True)
class AllowList:
    """The allow-list of one venue, read from its data file, and its builders (4.6, G1).

    ``encoder`` writes the WRITE and exact READ rows the venue's way; GET reads are always a
    query. Tests build an ``AllowList`` from edited data with ``from_document``."""

    venue: Venue
    domains: tuple[str, ...]
    max_read_weight: int
    segments: Mapping[str, Segment]
    rows: Mapping[str, Row]
    read_prefixes: tuple[ReadPrefix, ...]
    deny: tuple[DenyEntry, ...]
    selectors: tuple[Selector, ...]
    replace: tuple[ReplacePlan, ...]
    constants: Mapping[str, object]
    encoder: Encoder = field(compare=False, repr=False)
    read_product_aliases: Mapping[str, str] = field(default_factory=lambda: MappingProxyType({}))

    # --- construction ------------------------------------------------------------------------

    @classmethod
    def from_document(cls, venue: Venue, document: Mapping[str, object], encoder: Encoder) -> Self:
        """Read one parsed data file; any defect refuses the whole table."""
        found = _fields(
            document, "document", _DOCUMENT_KEYS | (_OPTIONAL_DOCUMENT_KEYS & document.keys())
        )
        if found["format"] != DATA_FORMAT or found["venue"] != venue.value:
            raise AllowlistDataError("format or venue")
        domains = _strs(found["domains"], "domains", HOST_TEXT)
        segments = _segments(found["segments"])
        row_hosts = {
            _str(key, "row_hosts"): _strs(value, "row_hosts", HOST_TEXT)
            for key, value in _obj(found["row_hosts"], "row_hosts").items()
        }
        rows_raw = found["rows"]
        if not isinstance(rows_raw, list):
            raise AllowlistDataError("rows: a list is required")
        rows: dict[str, Row] = {}
        for index, raw in enumerate(rows_raw):
            row = _row(raw, f"rows[{index}]", segments, row_hosts)
            if row.id in rows:
                raise AllowlistDataError(f"duplicate row {row.id}")
            rows[row.id] = row
        return cls(
            venue=venue,
            domains=domains,
            max_read_weight=_int(found["max_read_weight"], "max_read_weight"),
            segments=MappingProxyType(segments),
            rows=MappingProxyType(rows),
            read_prefixes=_prefixes(found["read_prefixes"], segments),
            deny=_deny_list(found["deny"]),
            selectors=_selectors(found["selectors"], segments),
            replace=_replace(found["replace"], rows),
            constants=MappingProxyType(dict(_obj(found["constants"], "constants"))),
            encoder=encoder,
            read_product_aliases=_read_product_aliases(
                found.get("read_product_aliases", {}), segments, rows
            ),
        )

    def __post_init__(self) -> None:
        """Every host under the pinned domains; no row and no read prefix refused by name."""
        hosts = [host for segment in self.segments.values() for host in segment.hosts]
        hosts += [host for row in self.rows.values() for host in row.hosts]
        hosts += [prefix.host for prefix in self.read_prefixes]
        hosts += [entry.value for entry in self.deny if entry.match is DenyMatch.HOST]
        hosts += [item.host for item in self.selectors if item.host is not None]
        _hosts_under(hosts, self.domains, self.venue.value)
        for row in self.rows.values():
            if not row.hosts:
                raise AllowlistDataError(f"{row.id}: no host")
            for host in row.hosts:
                entry = self._denied(row.method, host, row.path, {})
                if entry is not None:
                    raise AllowlistDataError(f"{row.id} is refused by name: {entry.why}")
        for prefix in self.read_prefixes:
            entry = self._denied(READ_METHOD, prefix.host, prefix.prefix, {})
            if entry is not None:
                raise AllowlistDataError(f"read prefix {prefix.prefix} is refused by name")

    # --- views -------------------------------------------------------------------------------

    def built(self, segment: str) -> bool:
        """True when some row serves ``segment`` (FV readiness BUILT, C-FV23)."""
        return any(segment in row.segments for row in self.rows.values())

    def licensed(self, segment: str) -> bool:
        """True when a row of ``segment`` carries ``licensed: true`` (SI AMENDMENT FV)."""
        return any(row.licensed and segment in row.segments for row in self.rows.values())

    @cached_property
    def licensed_segments(self) -> frozenset[str]:
        """The segments this venue's rows license (the seam of FV4's readiness publisher)."""
        return frozenset(name for name in self.segments if self.licensed(name))

    def cost(self, row: Row | None, params: Mapping[str, str]) -> int:
        """The G18 cost: the row's DOC weight (its symbol-less weight when no symbol is given),
        else the venue's highest documented read weight (4.5 G18)."""
        if row is None or row.weight is None:
            return self.max_read_weight
        if row.weight_without_symbol is not None and "symbol" not in params:
            return row.weight_without_symbol
        return row.weight

    def refused_by_name(self, method: str, host: str, path: str, params: Mapping[str, str]) -> bool:
        """True when DENY names the request (the public face of the check)."""
        return self._denied(method, host, path, params) is not None

    def _denied(
        self, method: str, host: str, path: str, params: Mapping[str, str]
    ) -> DenyEntry | None:
        return next(
            (entry for entry in self.deny if entry.refuses(method, host, path, params)), None
        )

    def product_of(self, host: str, path: str, params: Mapping[str, str]) -> str | None:
        """The segment the request belongs to, by the first matching selector, or None."""
        return next(
            (item.segment for item in self.selectors if item.matches(host, path, params)), None
        )

    # --- the checks shared by both builders -------------------------------------------------

    def _check_product(
        self, host: str, path: str, params: Mapping[str, str], declared: str
    ) -> None:
        selected = self.product_of(host, path, params)
        if selected is None:
            return
        if not self.built(selected):
            raise AllowlistRefusedError(Reason.NOT_BUILT, selected)
        if not self.licensed(selected):
            raise AllowlistRefusedError(Reason.UNLICENSED, selected)
        if selected != declared:
            raise AllowlistRefusedError(Reason.WRONG_SEGMENT, f"{selected} is not {declared}")

    def _check_read_product(
        self, host: str, path: str, params: Mapping[str, str], declared: str
    ) -> None:
        """GET-only product compatibility; WRITE licensing/selection never uses aliases."""
        selected = self.product_of(host, path, params)
        if selected is None:
            return
        selected = self.read_product_aliases.get(selected, selected)
        if not self.built(selected):
            raise AllowlistRefusedError(Reason.NOT_BUILT, selected)
        if not self.licensed(selected):
            raise AllowlistRefusedError(Reason.UNLICENSED, selected)
        if selected != declared:
            raise AllowlistRefusedError(Reason.WRONG_SEGMENT, f"{selected} is not {declared}")

    def _check_deny(self, method: str, host: str, path: str, params: Mapping[str, str]) -> None:
        entry = self._denied(method, host, path, params)
        if entry is not None:
            raise AllowlistRefusedError(Reason.DENIED, entry.why)

    def _check_row(self, row: Row, segment: str, minter: Minter) -> None:
        if segment not in row.segments:
            raise AllowlistRefusedError(Reason.WRONG_SEGMENT, row.id)
        if row.guard_only and minter is not Minter.GUARD:
            raise AllowlistRefusedError(Reason.WRONG_MINTER, row.id)
        if not row.enabled:
            raise AllowlistRefusedError(Reason.NOT_ENABLED, row.id)
        if not row.licensed:
            raise AllowlistRefusedError(Reason.UNLICENSED, row.id)

    @staticmethod
    def _pick_host(candidates: Sequence[str], host: str | None, what: str) -> str:
        if not candidates:
            raise AllowlistRefusedError(Reason.NOT_A_READ, what)
        if host is None:
            return candidates[0]
        if host not in candidates:
            raise AllowlistRefusedError(Reason.WRONG_HOST, what)
        return host

    def _finish(self, request: CanonicalRequest) -> CanonicalRequest:
        if request.size > MAX_REQUEST_BYTES:
            raise AllowlistRefusedError(Reason.OVERSIZE, f"{request.size} bytes")
        return request

    # --- the builders ------------------------------------------------------------------------

    def build(
        self,
        segment: str,
        endpoint_id: str,
        params: Mapping[str, str] | Iterable[tuple[str, str]],
        *,
        host: str | None = None,
        minter: Minter = Minter.CORE,
    ) -> CanonicalRequest:
        """The canonical request of a WRITE row (4.6), or ``AllowlistRefusedError``."""
        row = self.rows.get(endpoint_id)
        if row is None:
            raise AllowlistRefusedError(Reason.UNKNOWN_ROW, endpoint_id)
        if row.kind is not Kind.WRITE or row.params is None:
            raise AllowlistRefusedError(Reason.WRONG_KIND, row.id)
        self._check_row(row, segment, minter)
        chosen = self._pick_host(row.hosts, host, row.id)
        given = normalise(params)
        body = {key: value for key, value in given.items() if key not in row.headers.specs}
        headers = {key: value for key, value in given.items() if key in row.headers.specs}
        self._check_deny(row.method, chosen, row.path, body)
        self._check_product(chosen, row.path, body, segment)
        row.params.check(body)
        row.headers.check(headers)
        _check_roles(row.params, body, minter)
        query, data, content = self.encoder(row, body)
        return self._finish(
            CanonicalRequest(
                method=row.method,
                host=chosen,
                path=row.path,
                query=query,
                body=data,
                nonsecret_headers=tuple(sorted((*content, *headers.items()))),
                row_id=row.id,
                segment=segment,
                kind=row.kind,
                pool=row.pool,
                weight=self.cost(row, body),
            )
        )

    def build_read(
        self,
        segment: str,
        target: str,
        params: Mapping[str, str] | Iterable[tuple[str, str]],
        *,
        host: str | None = None,
    ) -> CanonicalRequest:
        """The canonical signed read (4.4 gate.read): a path is always read with GET; a read id
        names a READ row (an exact non-GET READ row keeps its method and closed schema). A WRITE
        row is never built here."""
        if segment not in self.segments or not self.built(segment):
            raise AllowlistRefusedError(Reason.NOT_BUILT, segment)
        given = normalise(params)
        if target.startswith("/"):
            return self._read_path(segment, target, given, host)
        row = self.rows.get(target)
        if row is None:
            raise AllowlistRefusedError(Reason.UNKNOWN_ROW, target)
        if row.kind is not Kind.READ:
            raise AllowlistRefusedError(Reason.WRONG_KIND, row.id)
        self._check_row(row, segment, Minter.CORE)
        chosen = self._pick_host(row.hosts, host, row.id)
        self._check_deny(row.method, chosen, row.path, given)
        if row.method == READ_METHOD:
            self._check_read_product(chosen, row.path, given, segment)
        else:
            self._check_product(chosen, row.path, given, segment)
        if row.params is None:
            return self._get(row, segment, chosen, row.path, given)
        row.params.check(given)
        _check_roles(row.params, given, Minter.CORE)
        query, data, content = self.encoder(row, given)
        return self._finish(
            CanonicalRequest(
                method=row.method,
                host=chosen,
                path=row.path,
                query=query,
                body=data,
                nonsecret_headers=tuple(sorted(content)),
                row_id=row.id,
                segment=segment,
                kind=row.kind,
                pool=row.pool,
                weight=self.cost(row, given),
            )
        )

    def _read_path(
        self, segment: str, path: str, params: Mapping[str, str], host: str | None
    ) -> CanonicalRequest:
        if len(path) > MAX_PATH_LENGTH or not PATH_TEXT.fullmatch(path):
            raise AllowlistRefusedError(Reason.BAD_PATH, "path")
        row = self._get_row(segment, path)
        if row is not None:
            candidates: Sequence[str] = row.hosts
        else:
            candidates = [item.host for item in self._prefixes(segment, path)]
        chosen = self._pick_host(candidates, host, path)
        self._check_deny(READ_METHOD, chosen, path, params)
        self._check_read_product(chosen, path, params, segment)
        return self._get(row, segment, chosen, path, params)

    def _get(
        self, row: Row | None, segment: str, host: str, path: str, params: Mapping[str, str]
    ) -> CanonicalRequest:
        pool = (
            row.pool
            if row is not None
            else next(
                (item.pool for item in self.read_prefixes if path.startswith(item.prefix)), ""
            )
        )
        return self._finish(
            CanonicalRequest(
                method=READ_METHOD,
                host=host,
                path=path,
                query=canonical_query(params),
                body=b"",
                nonsecret_headers=(),
                row_id=None if row is None else row.id,
                segment=segment,
                kind=Kind.READ,
                pool=pool,
                weight=self.cost(row, params),
            )
        )

    def _get_row(self, segment: str, path: str) -> Row | None:
        return next(
            (
                row for row in self.rows.values()
                if row.kind is Kind.READ and row.method == READ_METHOD and row.path == path
                and segment in row.segments and row.enabled and row.licensed
            ),
            None,
        )  # fmt: skip

    def _prefixes(self, segment: str, path: str) -> list[ReadPrefix]:
        return [
            item for item in self.read_prefixes
            if segment in item.segments and path.startswith(item.prefix)
        ]  # fmt: skip

    def read_allowed(self, method: str, path: str) -> bool:
        """True only for GET under a listed prefix (or a GET READ row) or for an exact READ row,
        and never for a path refused by name (4.6)."""
        if len(path) > MAX_PATH_LENGTH or not PATH_TEXT.fullmatch(path):
            return False
        candidates: list[str] = []
        if method == READ_METHOD:
            candidates += [item.host for item in self.read_prefixes if path.startswith(item.prefix)]
        candidates += [
            host for row in self.rows.values()
            if row.kind is Kind.READ and row.method == method and row.path == path
            and row.enabled and row.licensed
            for host in row.hosts
        ]  # fmt: skip
        return any(
            self._denied(method, host, path, {}) is None and self._product_allows(host, path)
            for host in candidates
        )

    def _product_allows(self, host: str, path: str) -> bool:
        selected = self.product_of(host, path, {})
        return selected is None or (self.built(selected) and self.licensed(selected))


def _check_roles(schema: ParamSchema, params: Mapping[str, str], minter: Minter) -> None:
    """A core request whose client id carries a guard role is refused (4.4, 4.6)."""
    for name, spec in schema.specs.items():
        value = params.get(name)
        if (
            spec.kind is ParamType.CLIENT_ID
            and value is not None
            and value[:ROLE_LENGTH] in GUARD_ROLES
            and minter is not Minter.GUARD
        ):
            raise AllowlistRefusedError(Reason.CLIENT_ROLE, name)


# ---------------------------------------------------------------------------------------------
# Readers of the document parts
# ---------------------------------------------------------------------------------------------


def _read_product_aliases(
    raw: object, segments: Mapping[str, Segment], rows: Mapping[str, Row]
) -> Mapping[str, str]:
    """Pin a GET-only equivalent scope to an actually built, licensed product."""
    found = _obj(raw, "read_product_aliases")
    aliases: dict[str, str] = {}
    for name, value in found.items():
        source = _str(name, "read_product_aliases.source", NAME_TEXT)
        target = _str(value, "read_product_aliases.target", NAME_TEXT)
        if source not in segments or target not in segments or source == target or target in found:
            raise AllowlistDataError(
                "read_product_aliases: distinct known source and terminal target"
            )
        origin, destination = segments[source], segments[target]
        if origin.families != destination.families or origin.slot != destination.slot:
            raise AllowlistDataError("read_product_aliases: same family and slot required")
        if not any(target in row.segments and row.licensed for row in rows.values()):
            raise AllowlistDataError("read_product_aliases: built licensed target required")
        aliases[source] = target
    return MappingProxyType(aliases)


def _segments(raw: object) -> dict[str, Segment]:
    found = _obj(raw, "segments")
    segments: dict[str, Segment] = {}
    for name, value in found.items():
        where = f"segments.{name}"
        entry = _fields(value, where, frozenset({"hosts", "families", "slot"}))
        segments[_str(name, where, NAME_TEXT)] = Segment(
            name=name,
            hosts=_strs(entry["hosts"], f"{where}.hosts", HOST_TEXT),
            families=_strs(entry["families"], f"{where}.families", NAME_TEXT),
            slot=_str(entry["slot"], f"{where}.slot", NAME_TEXT),
        )
    return segments


def _row(
    raw: object,
    where: str,
    segments: Mapping[str, Segment],
    row_hosts: Mapping[str, tuple[str, ...]],
) -> Row:
    found = _fields(raw, where, _ROW_KEYS)
    row_id = _str(found["id"], f"{where}.id", re.compile(r"[A-Z][A-Z0-9-]{1,63}"))
    kind = Kind(_str(found["kind"], f"{where}.kind"))
    method = _str(found["method"], f"{where}.method", METHOD_TEXT)
    names = _strs(found["segments"], f"{where}.segments", NAME_TEXT)
    if not names or not set(names) <= set(segments):
        raise AllowlistDataError(f"{where}: segments {names}")
    path = _str(found["path"], f"{where}.path", PATH_TEXT)
    params = None if found["params"] is None else _schema(found["params"], found["rules"], where)
    if kind is Kind.WRITE and (params is None or method == READ_METHOD):
        raise AllowlistDataError(f"{where}: a WRITE row has a closed schema and is not a GET")
    if kind is Kind.READ and (params is None) != (method == READ_METHOD):
        raise AllowlistDataError(f"{where}: a GET read is free, a non-GET read is closed")
    hosts = row_hosts.get(row_id) or tuple(
        dict.fromkeys(host for name in names for host in segments[name].hosts)
    )
    forms = found["protect_forms"]
    if not isinstance(forms, list):
        raise AllowlistDataError(f"{where}: protect_forms must be a list")
    minter = _str(found["minter"], f"{where}.minter")
    if minter not in {"ANY", "GUARD"}:
        raise AllowlistDataError(f"{where}: minter {minter!r}")
    _str(found["weight_source"], f"{where}.weight_source")
    _str(found["why"], f"{where}.why")
    return Row(
        id=row_id,
        kind=kind,
        method=method,
        segments=names,
        path=path,
        hosts=hosts,
        families=_strs(found["families"], f"{where}.families", NAME_TEXT),
        slot=_str(found["slot"], f"{where}.slot", NAME_TEXT),
        licensed=_bool(found["licensed"], f"{where}.licensed"),
        enabled=_bool(found["enabled"], f"{where}.enabled"),
        guard_only=minter == "GUARD",
        pool=_str(found["pool"], f"{where}.pool", NAME_TEXT),
        weight=_optional_int(found["weight"], f"{where}.weight"),
        weight_without_symbol=_optional_int(found["weight_without_symbol"], f"{where}.weight"),
        body=BodyShape(_str(found["body"], f"{where}.body")),
        params=params,
        headers=_schema(found["headers"], [], f"{where}.headers"),
        protect_forms=tuple(_form(item, f"{where}.protect_forms") for item in forms),
    )


def _prefixes(raw: object, segments: Mapping[str, Segment]) -> tuple[ReadPrefix, ...]:
    if not isinstance(raw, list):
        raise AllowlistDataError("read_prefixes: a list is required")
    found: list[ReadPrefix] = []
    for index, item in enumerate(raw):
        where = f"read_prefixes[{index}]"
        entry = _fields(item, where, frozenset({"host", "prefix", "segments", "pool"}))
        prefix = _str(entry["prefix"], where, PREFIX_TEXT)
        names = _strs(entry["segments"], where, NAME_TEXT)
        if not prefix.endswith("/") or not names or not set(names) <= set(segments):
            raise AllowlistDataError(f"{where}: a prefix ends with / and names known segments")
        found.append(
            ReadPrefix(
                host=_str(entry["host"], where, HOST_TEXT),
                prefix=prefix,
                segments=names,
                pool=_str(entry["pool"], where, NAME_TEXT),
            )
        )
    return tuple(found)


def _deny_entry(raw: object, where: str) -> DenyEntry:
    found = _obj(raw, where)
    match_kind = DenyMatch(_str(found.get("match"), f"{where}.match"))
    keys = _DENY_PARAM_KEYS if match_kind is DenyMatch.PARAM else _DENY_KEYS
    found = _fields(raw, where, keys)
    value = _str(found["value"], f"{where}.value")
    pattern = {
        DenyMatch.SUBSTRING: re.compile(r"[a-z0-9]{3,40}"),
        DenyMatch.PREFIX: PREFIX_TEXT,
        DenyMatch.PATH: PATH_TEXT,
        DenyMatch.HOST: HOST_TEXT,
        DenyMatch.PARAM: KEY_TEXT,
    }[match_kind]
    _str(value, f"{where}.value", pattern)
    methods = frozenset(_strs(found["methods"], f"{where}.methods", re.compile(r"\*|[A-Z]{3,7}")))
    entry = DenyEntry(
        match=match_kind,
        value=value,
        methods=methods,
        excepts=_strs(found["except"], f"{where}.except", PREFIX_TEXT),
        why=_str(found["why"], f"{where}.why"),
    )
    if match_kind is not DenyMatch.PARAM:
        return entry
    allowed = found["allowed"]
    refused = found["refused"]
    path = found["path"]
    return DenyEntry(
        match=entry.match,
        value=entry.value,
        methods=entry.methods,
        excepts=entry.excepts,
        why=entry.why,
        allowed=None if allowed is None else frozenset(_strs(allowed, where, VALUE_TEXT)),
        refused=None if refused is None else frozenset(_strs(refused, where, VALUE_TEXT)),
        path=None if path is None else _str(path, where, PATH_TEXT),
    )


def _deny_list(raw: object) -> tuple[DenyEntry, ...]:
    if not isinstance(raw, list) or not raw:
        raise AllowlistDataError("deny: a non-empty list is required")
    return tuple(_deny_entry(item, f"deny[{index}]") for index, item in enumerate(raw))


def _selectors(raw: object, segments: Mapping[str, Segment]) -> tuple[Selector, ...]:
    if not isinstance(raw, list):
        raise AllowlistDataError("selectors: a list is required")
    found: list[Selector] = []
    for index, item in enumerate(raw):
        where = f"selectors[{index}]"
        entry = _fields(item, where, frozenset({"segment", "host", "prefix", "when", "why"}))
        segment = _str(entry["segment"], where, NAME_TEXT)
        host = None if entry["host"] is None else _str(entry["host"], where, HOST_TEXT)
        prefix = None if entry["prefix"] is None else _str(entry["prefix"], where, PREFIX_TEXT)
        when = _atoms(entry["when"], f"{where}.when")
        _str(entry["why"], f"{where}.why")
        if segment not in segments or (host is None and prefix is None and not when):
            raise AllowlistDataError(f"{where}: a known segment and at least one condition")
        found.append(Selector(segment=segment, host=host, prefix=prefix, when=when))
    return tuple(found)


def _replace(raw: object, rows: Mapping[str, Row]) -> tuple[ReplacePlan, ...]:
    if not isinstance(raw, list):
        raise AllowlistDataError("replace: a list is required")
    keys = frozenset(
        {"id", "enabled", "place", "verify", "cancel", "new_stop_form", "cancel_first", "why"}
    )
    plans: list[ReplacePlan] = []
    for index, item in enumerate(raw):
        where = f"replace[{index}]"
        entry = _fields(item, where, keys)
        plan = ReplacePlan(
            id=_str(entry["id"], where),
            enabled=_bool(entry["enabled"], where),
            place=_str(entry["place"], where),
            verify=_str(entry["verify"], where),
            cancel=_str(entry["cancel"], where),
            new_stop_form=_str(entry["new_stop_form"], where, NAME_TEXT),
            cancel_first=_bool(entry["cancel_first"], where),
        )
        if not {plan.place, plan.verify, plan.cancel} <= set(rows):
            raise AllowlistDataError(f"{where}: the plan names rows that do not exist")
        plans.append(plan)
    return tuple(plans)


def read_document(venue: Venue) -> Mapping[str, object]:
    """The parsed data file of ``venue`` (``data/allowlist/<venue>.json``)."""
    return parse_document((DATA_DIRECTORY / f"{venue.value.lower()}.json").read_bytes())


class TableSource(Protocol):
    """Where DENY reads a venue's table."""

    def __call__(self, venue: Venue) -> AllowList:
        """The table of ``venue``."""
        ...


class DenyList:
    """DENY, the refused-by-name list of every venue (4.6): a read-only view over the tables."""

    def __init__(self, tables: TableSource) -> None:
        self._tables = tables

    def entries(self, venue: Venue) -> tuple[DenyEntry, ...]:
        """The refused-by-name entries of ``venue``."""
        return self._tables(venue).deny

    def refuses(
        self, venue: Venue, method: str, host: str, path: str, params: Mapping[str, str]
    ) -> bool:
        """True when ``venue``'s list names the request."""
        return self._tables(venue).refused_by_name(method, host, path, params)
