"""Canonical JSON, content hashes and the hash-chained records of the risk engine (L0).

Owner document: GLOSSARY.md 0.5 (canonical JSON for hashing: sorted keys, no white space, only
    strings and integers in hashed fields, no float), 1.10 and INV-20 (every change is audited
    before it takes effect); RISK_PORTFOLIO.md RK-10 (a verdict is replayable from its record);
    ARCHITECTURE AR-S-19 (the tables risk_limit_set, risk_check, risk_event and risk_state that
    Phase 5 stores these records in); the Phase 4 plan of 2026-10-15 (task R2, decision D-01).
Filled in: Phase 4 (AR-P-04), task R2. The fix of the chunk A review (2026-10-18, findings F2 and
    F3) made ``RiskLimitSetRecord`` named by its content (``limit_values_hash``) and gave the
    canonical object of a limit set its ``object_hash`` (``limit_set_object_hash``).

``canonical_json`` is the one text every hash of the engine is taken over: keys sorted, no white
space, ASCII (anything else escaped), a ``Decimal`` as its canonical text (``decimal_text``: no
exponent, no trailing zero, so ``0.10`` and ``0.1`` hash alike), an enumeration as its value, a
tuple as an array. A float, a NaN or a key that is not a string is refused: GLOSSARY 0.5 keeps
floats out of hashed data. ``plain`` turns a model or a value into that JSON data; the bytes are
written by ``trader_domain.canonical_json``, the one canonical encoder of the program (GL 4.1
single definition: the early brain's module, imported here since the merge of 2026-10-16), so a
hash of the risk engine and a hash of the brain are taken over the same byte form. That encoder
also refuses two values the Phase 4 encoder of its own still hashed: text holding a lone surrogate
(not Unicode) and nesting deeper than ``canonical_json.MAX_NESTING`` (32 levels). Both refusals
fail closed (``CanonicalJsonError``, a ``ValueError``) and no record the engine builds can reach
them: every string field of a record is a checked pattern or a printable ``Symbol`` and its deepest
value is a few levels. A record READ BACK with such a value (a damaged or foreign store) is refused
by ``verify`` as a ``RecordIntegrityError`` like any other record that does not match its hash.

The records are envelopes that Phase 5 stores durably (plan decision D-01: no store in Phase 4;
the records are ready for one). Each carries ``prev_hash`` (the hash of the record before it in its
chain, ``GENESIS_HASH`` for the first) and ``record_hash`` (the hash of its own content, prev_hash
included), so changing, removing or reordering a record breaks the chain (``verify_chain``). A
record is built unsealed and sealed with ``sealed()``; ``verify()`` recomputes the hash. The intent,
the verdict and the limit set travel inside as their canonical JSON objects (``plain`` of the
model), and each model reads itself back from it.

No I/O and no clock: ``at_utc_ns`` is the time the caller's clock gave.
"""

import re
from collections.abc import Mapping, Sequence
from decimal import Decimal
from enum import Enum, StrEnum
from typing import Annotated, Final, Literal, Self

from pydantic import (
    AfterValidator,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    StrictBool,
    StrictInt,
    StrictStr,
    model_validator,
)
from pydantic_core import PydanticCustomError

from trader_domain.canonical_json import CanonicalJsonError, canonical_bytes, canonical_sha256
from trader_domain.contract_family import decimal_text
from trader_domain.exchange_models import Symbol
from trader_domain.risk_codes import RiskCode, catalogue_order
from trader_domain.risk_intent import RiskBook

GENESIS_HASH: Final = "0" * 64
"""The ``prev_hash`` of the first record of a chain."""
UNSEALED: Final = ""
"""The ``record_hash`` of a record that is not sealed yet; it never verifies."""
HASH_HEX_CHARS: Final = 64
_HEX: Final = frozenset("0123456789abcdef")
_PLAIN_DECIMAL: Final = re.compile(r"^-?(?:0|[1-9][0-9]*)(?:\.[0-9]+)?$")

type JsonValue = (
    StrictStr | StrictInt | StrictBool | list[JsonValue] | dict[StrictStr, JsonValue] | None
)
"""A JSON value without floats (GLOSSARY 0.5): what a canonical object is made of."""
type JsonObject = dict[StrictStr, JsonValue]


class RecordIntegrityError(ValueError):
    """A record whose hash does not match its content, or a chain whose links are broken."""


# ---------------------------------------------------------------------------------------------
# Canonical JSON
# ---------------------------------------------------------------------------------------------


def plain(value: object) -> JsonValue:
    """``value`` as plain JSON data: Decimals as canonical text, enumerations as their values,
    tuples as lists, models as their fields. A float, a non-finite Decimal, a key that is not a
    string or any other type is refused.

    Raises:
        ValueError: a non-finite Decimal.
        TypeError: a float, a key that is not a string, or a value of no JSON kind.
    """
    if (
        value is None
        or type(value) is bool
        or type(value) is str
        or type(value) is int
        or (isinstance(value, bool | str | int) and not isinstance(value, Enum))
    ):
        return value
    if isinstance(value, Enum):
        return plain(value.value)
    if isinstance(value, float):
        raise TypeError("a float is never hashed (GLOSSARY 0.5)")
    if isinstance(value, Decimal):
        return decimal_text(value)
    if isinstance(value, BaseModel):
        return plain(value.model_dump())
    if isinstance(value, Mapping):
        return _plain_object(value)
    if isinstance(value, list | tuple):
        return [plain(item) for item in value]
    raise TypeError(f"{type(value).__name__} has no canonical JSON form")



# DIAG (temporary, to be reverted): duplicate plain/hash work per step, per thread.
import threading as _diag_threading  # noqa: E402
import time as _diag_time  # noqa: E402

_DIAG_LOCAL = _diag_threading.local()


def _diag_begin(label: str) -> None:
    _DIAG_LOCAL.c = {"label": label, "t0": _diag_time.perf_counter_ns(), "depth": 0, "rows": {}, "kinds": {}, "bytes": [0, 0], "prof": None}
    import cProfile as _cp

    prof = _cp.Profile()
    try:
        prof.enable()
    except ValueError:
        return
    _DIAG_LOCAL.c["prof"] = prof


def _diag_end() -> None:
    c = getattr(_DIAG_LOCAL, "c", None)
    _DIAG_LOCAL.c = None
    if c is None:
        return
    import sys as _s

    prof = c.get("prof")
    if prof is not None:
        prof.disable()
        import io as _io
        import pstats as _ps

        out = _io.StringIO()
        stats = _ps.Stats(prof, stream=out)
        stats.sort_stats("cumulative").print_stats("/work/src/", 30)
        body = [line[:180] for line in out.getvalue().splitlines() if "/work/src/" in line or "function calls" in line]
        _s.stderr.write("DIAG-CUM " + c["label"] + chr(10) + chr(10).join(body[:32]) + chr(10))

    total = (_diag_time.perf_counter_ns() - c["t0"]) / 1e6
    kinds = sorted(c["kinds"].items(), key=lambda kv: -kv[1][1])[:8]
    dup = sorted(((k, v) for k, v in c["rows"].items() if v[0] > 1), key=lambda kv: -kv[1][1])[:10]
    lines = [f"DIAG-HASH {c['label']} step_ms={total:.0f} canonical_bytes calls={c['bytes'][0]} ms={c['bytes'][1] / 1e6:.0f}"]
    for name, (n, ns, distinct) in kinds:
        lines.append(f"  kind {name} calls={n} distinct={len(distinct)} ms={ns / 1e6:.0f}")
    for (oid, name, where), (n, ns) in dup:
        lines.append(f"  dup {name} x{n} ms={ns / 1e6:.0f} at={where}")
    _s.stderr.write(chr(10).join(lines) + chr(10))


def _diag_plain_wrap(fn):  # type: ignore[no-untyped-def]
    def wrapper(value):  # type: ignore[no-untyped-def]
        c = getattr(_DIAG_LOCAL, "c", None)
        if c is None or c["depth"] > 0:
            if c is not None:
                c["depth"] += 1
                try:
                    return fn(value)
                finally:
                    c["depth"] -= 1
            return fn(value)
        import sys as _s

        f = _s._getframe(1)
        while f is not None and f.f_code.co_filename.endswith(("risk_records.py",)):
            f = f.f_back
        where = "?" if f is None else f"{f.f_code.co_filename.rsplit('/', 1)[-1]}:{f.f_lineno}:{f.f_code.co_name}"
        c["depth"] = 1
        t = _diag_time.perf_counter_ns()
        try:
            return fn(value)
        finally:
            ns = _diag_time.perf_counter_ns() - t
            c["depth"] = 0
            name = type(value).__name__
            row = c["rows"].setdefault((id(value), name, where), [0, 0])
            row[0] += 1
            row[1] += ns
            kind = c["kinds"].setdefault(name, [0, 0, set()])
            kind[0] += 1
            kind[1] += ns
            kind[2].add(id(value))

    return wrapper

def _plain_object(value: Mapping[object, object]) -> JsonObject:
    result: JsonObject = {}
    for key, item in value.items():
        if not isinstance(key, str) or isinstance(key, Enum):
            raise TypeError("a JSON object key must be a plain string")
        result[key] = plain(item)
    return result


plain = _diag_plain_wrap(plain)  # DIAG

def plain_object(value: object) -> JsonObject:
    """``plain`` of a model or a mapping, which must give a JSON object.

    Raises:
        TypeError: ``value`` is not an object (or as ``plain``).
    """
    result = plain(value)
    if not isinstance(result, dict):
        raise TypeError("expected a JSON object")
    return result


def canonical_json(value: object) -> str:
    """The canonical text of ``value``: ``plain`` data, sorted keys, no white space, ASCII.

    The bytes are ``canonical_json.canonical_bytes`` of the ``plain`` data (ASCII, so the text is
    their decoding); no second encoder exists.

    Raises:
        CanonicalJsonError: text holding a lone surrogate, or nesting deeper than
            ``MAX_NESTING`` (refused by the one encoder since the merge of 2026-10-16).
        ValueError, TypeError: as ``plain``.
    """
    return canonical_bytes(plain(value)).decode("ascii")


def content_hash(value: object) -> str:
    """The SHA-256 (lower-case hex) of ``canonical_json(value)``.

    Raises:
        CanonicalJsonError, ValueError, TypeError: as ``canonical_json``.
    """
    return canonical_sha256(plain(value))


def _is_hash(value: str) -> bool:
    return len(value) == HASH_HEX_CHARS and set(value) <= _HEX


def _hash_text(value: str) -> str:
    if not _is_hash(value):
        raise ValueError("a hash is 64 lower-case hex characters")
    return value


def _hash_or_unsealed(value: str) -> str:
    if value != UNSEALED and not _is_hash(value):
        raise ValueError("a record hash is 64 lower-case hex characters, or empty when unsealed")
    return value


Sha256Hex = Annotated[StrictStr, AfterValidator(_hash_text)]
"""A SHA-256 in lower-case hex."""


def exact_decimal(value: object) -> Decimal:
    """A finite Decimal, or its decimal text as a record holds it; never a float, a bool or an
    int (a limit, an amount of a verdict: exact by construction)."""
    if isinstance(value, Decimal):
        number = value
    elif isinstance(value, str) and _PLAIN_DECIMAL.fullmatch(value) is not None:
        number = Decimal(value)
    else:
        raise PydanticCustomError("exact_decimal", "a Decimal or its text, never a float or an int")
    if not number.is_finite():
        raise ValueError("the number must be finite")
    return number


ExactDecimal = Annotated[Decimal, BeforeValidator(exact_decimal), Field(allow_inf_nan=False)]
"""A finite Decimal given as a Decimal or as its text."""


def _codes_in_order(codes: tuple[RiskCode, ...]) -> tuple[RiskCode, ...]:
    if catalogue_order(codes) != codes:
        raise ValueError("reason codes are listed once each, in catalogue order")
    return codes


ReasonCodes = Annotated[tuple[RiskCode, ...], AfterValidator(_codes_in_order)]
"""Reason codes, each once, in catalogue order (``catalogue_order``)."""


# ---------------------------------------------------------------------------------------------
# Event payloads
# ---------------------------------------------------------------------------------------------


class EventKind(StrEnum):
    """The kinds of risk event (plan task R2)."""

    TRADE_APPROVED = "TRADE_APPROVED"
    TRADE_REJECTED = "TRADE_REJECTED"
    LIMIT_BREACHED = "LIMIT_BREACHED"
    LIMITS_CHANGED = "LIMITS_CHANGED"
    KILL_SWITCH_ENGAGED = "KILL_SWITCH_ENGAGED"
    KILL_SWITCH_RELEASED = "KILL_SWITCH_RELEASED"


class ReleaseCause(StrEnum):
    """Why entries were allowed again: the user's RESUME of a trip, or the next 00:00 UTC of the
    exchange-corrected clock for the daily-loss latch (plan decision D-06)."""

    USER_RESUME = "USER_RESUME"
    DAY_BOUNDARY = "DAY_BOUNDARY"
    SYSTEM_COOLDOWN = "SYSTEM_COOLDOWN"
    GUARD_CLEARED = "GUARD_CLEARED"


class _Record(BaseModel):
    """Base of the payloads and records: frozen, no unknown field, no float."""

    model_config = ConfigDict(frozen=True, extra="forbid", allow_inf_nan=False)


_IntentId = Annotated[StrictStr, Field(pattern=r"^ti_[0-9A-HJKMNP-TV-Z]{26}$")]
_Key = Annotated[StrictStr, Field(pattern=r"^risk\.limits\.[a-z0-9_.]+$")]
_Reference = Annotated[StrictStr, Field(pattern=r"^[!-~]{1,128}$")]


class TradeApproved(_Record):
    """An intent was approved (APPROVED, or APPROVED_CLIPPED when ``clipped``)."""

    event_kind: Literal[EventKind.TRADE_APPROVED]
    book: RiskBook
    intent_id: _IntentId
    symbol: Symbol
    clipped: StrictBool
    reason_codes: ReasonCodes
    binding_constraint: RiskCode | None
    approved_quantity: ExactDecimal | None
    limit_set_hash: Sha256Hex
    verdict_hash: Sha256Hex
    valid_until_utc_ns: Annotated[StrictInt, Field(ge=0)] | None
    reservation_id: _Reference | None


class TradeRejected(_Record):
    """An intent was rejected; at least one code says why."""

    event_kind: Literal[EventKind.TRADE_REJECTED]
    book: RiskBook
    intent_id: _IntentId
    symbol: Symbol
    reason_codes: Annotated[ReasonCodes, Field(min_length=1)]
    binding_constraint: RiskCode | None
    limit_set_hash: Sha256Hex
    verdict_hash: Sha256Hex


class LimitBreached(_Record):
    """A limit of the book was reached: the used amount and the limit, in the limit's unit."""

    event_kind: Literal[EventKind.LIMIT_BREACHED]
    book: RiskBook
    code: RiskCode
    used: ExactDecimal
    limit: ExactDecimal


class LimitsChanged(_Record):
    """The current limit set changed (the old hash is None for the first set of a book)."""

    event_kind: Literal[EventKind.LIMITS_CHANGED]
    old_hash: Sha256Hex | None
    new_hash: Sha256Hex
    changed_keys: tuple[_Key, ...]


class KillSwitchEngaged(_Record):
    """A trip engaged the kill switch (plan decision D-25: ``RISK.KILL_SWITCH_ACTIVE`` plus the
    trip's own code); ``flatten`` when the open positions are closed as well."""

    event_kind: Literal[EventKind.KILL_SWITCH_ENGAGED]
    book: RiskBook
    trip_id: _Reference
    reason_codes: Annotated[ReasonCodes, Field(min_length=1)]
    flatten: StrictBool
    scope: _Reference | None = None
    source: Literal["ENGINE", "GUARD"] | None = None

    @model_validator(mode="after")
    def _names_the_switch(self) -> Self:
        if RiskCode.KILL_SWITCH_ACTIVE not in self.reason_codes:
            raise ValueError("an engaged kill switch carries RISK.KILL_SWITCH_ACTIVE")
        return self


class KillSwitchReleased(_Record):
    """Entries are allowed again after a trip or the daily latch."""

    event_kind: Literal[EventKind.KILL_SWITCH_RELEASED]
    book: RiskBook
    trip_id: _Reference
    cause: ReleaseCause
    scope: _Reference | None = None
    source: Literal["ENGINE", "GUARD"] | None = None
    actor: Literal["SYSTEM", "HUMAN", "HUMAN_SAFEBOX"] | None = None
    reason: StrictStr | None = None


RiskEvent = Annotated[
    TradeApproved
    | TradeRejected
    | LimitBreached
    | LimitsChanged
    | KillSwitchEngaged
    | KillSwitchReleased,
    Field(discriminator="event_kind"),
]
"""One event payload, told apart by ``event_kind``."""


# ---------------------------------------------------------------------------------------------
# Hash-chained records
# ---------------------------------------------------------------------------------------------


class RecordKind(StrEnum):
    """The four record kinds of the engine (plan task R2)."""

    RISK_CHECK = "RISK_CHECK"
    RISK_LIMIT_SET = "RISK_LIMIT_SET"
    RISK_EVENT = "RISK_EVENT"
    SCENARIO_SET = "SCENARIO_SET"
    RISK_STATE = "RISK_STATE"


class ChainedRecord(_Record):
    """A record of a hash chain: ``record_hash`` covers every other field, ``prev_hash`` too."""

    record_kind: RecordKind
    prev_hash: Sha256Hex
    at_utc_ns: Annotated[StrictInt, Field(ge=0)]
    record_hash: Annotated[StrictStr, AfterValidator(_hash_or_unsealed)] = UNSEALED

    def body(self) -> JsonObject:
        """The hashed content: every field but ``record_hash``, as plain JSON data."""
        return plain_object(self.model_dump(exclude={"record_hash"}))

    def computed_hash(self) -> str:
        """The hash the content gives now."""
        return content_hash(self.body())

    def sealed(self) -> Self:
        """This record with ``record_hash`` set to the hash of its content."""
        return self.model_copy(update={"record_hash": self.computed_hash()})

    def verify(self) -> None:
        """Refuse a record that is unsealed or whose content no longer gives its hash.

        Raises:
            RecordIntegrityError: the hash is missing or does not match, or the content cannot be
                hashed at all (the engine never writes such a record: review of the merge
                2026-10-16, a read-back nested deeper than the encoder's limit).
        """
        if self.record_hash == UNSEALED:
            raise RecordIntegrityError("the record hash does not match its content")
        try:
            computed = self.computed_hash()
        except CanonicalJsonError as exc:
            raise RecordIntegrityError(f"the record content cannot be hashed: {exc}") from None
        if self.record_hash != computed:
            raise RecordIntegrityError("the record hash does not match its content")

    def to_json(self) -> str:
        """The canonical JSON text of the whole record, ``record_hash`` included."""
        return canonical_json(self)

    @classmethod
    def from_json(cls, text: str | bytes) -> Self:
        """Read a record back and verify its hash.

        Raises:
            ValueError: the text is not a valid record (a pydantic ``ValidationError``).
            RecordIntegrityError: the record does not match its hash.
        """
        record = cls.model_validate_json(text)
        record.verify()
        return record


class RiskCheckRecord(ChainedRecord):
    """One evaluation and independently optional caller-supplied evidence citations.

    Citations participate in the seal when present; None preserves legacy bytes.
    Their syntax and integrity do not establish source authority or a complete
    executable context. The future application/context contract owns that check.
    """

    record_kind: Literal[RecordKind.RISK_CHECK]
    book: RiskBook
    intent_id: _IntentId
    intent: JsonObject
    verdict: JsonObject
    ceiling_set_sha256: Sha256Hex | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    guard_facts_sha256: Sha256Hex | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    facts_seq: Annotated[StrictInt, Field(ge=0)] | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    decision_context_sha256: Sha256Hex | None = Field(
        default=None, exclude_if=lambda value: value is None
    )


LIMIT_SET_OBJECT_HASH: Final = "object_hash"
"""The member of a limit set's canonical object that holds the hash of the other members."""


def limit_values_hash(version: object, limits: object) -> str:
    """The hash that names a limit set: the SHA-256 of the canonical ``{v, limits}``.

    The numbers alone (never the status or the label), so a confirmed set and a later set with
    the same numbers have the same hash (plan task R2). ``RiskLimitSet.content_hash`` and the
    check of ``RiskLimitSetRecord`` both use this one definition.

    Raises:
        CanonicalJsonError, ValueError, TypeError: as ``content_hash``.
    """
    return content_hash({"v": version, "limits": limits})


def limit_set_object_hash(limit_set: Mapping[str, object]) -> str:
    """The SHA-256 of a limit set's canonical object without its ``object_hash`` member.

    It covers the status and the label as well as the numbers, so a status or a label edited in a
    stored object no longer matches. This is integrity, not authority: anyone can recompute it,
    and a status never opens LIVE by itself (plan D-15: LIVE needs a LiveAuthorization that binds
    the hash of a LIVE_CONFIRMED set).

    Raises:
        CanonicalJsonError, ValueError, TypeError: as ``content_hash``.
    """
    return content_hash(
        {key: value for key, value in limit_set.items() if key != LIMIT_SET_OBJECT_HASH}
    )


class RiskLimitSetRecord(ChainedRecord):
    """A limit set that became current: its hash and its canonical object (key -> value).

    The record is named by its content, like ``ScenarioSetRecord``: ``limit_set_hash`` is the
    hash the carried object names AND the hash its values give, and the object's own
    ``object_hash`` matches its members, so a record cannot name one set and carry another.
    """

    record_kind: Literal[RecordKind.RISK_LIMIT_SET]
    limit_set_hash: Sha256Hex
    limit_set: JsonObject

    @model_validator(mode="after")
    def _named_by_its_content(self) -> Self:
        carried = self.limit_set
        if carried.get("limit_set_hash") != self.limit_set_hash:
            raise ValueError("limit_set_hash is not the hash the limit set names")
        if limit_values_hash(carried.get("v"), carried.get("limits")) != self.limit_set_hash:
            raise ValueError("limit_set_hash is not the hash of the limit values")
        if carried.get(LIMIT_SET_OBJECT_HASH) != limit_set_object_hash(carried):
            raise ValueError("the limit set object does not match its object hash")
        return self


class RiskEventRecord(ChainedRecord):
    """One risk event (``RiskEvent``)."""

    record_kind: Literal[RecordKind.RISK_EVENT]
    event: RiskEvent


class RiskStateRecord(ChainedRecord):
    """An R8 state snapshot, ready for the Phase 5 repository (no I/O here)."""

    record_kind: Literal[RecordKind.RISK_STATE]
    book: RiskBook
    state: JsonObject


class ScenarioSetRecord(ChainedRecord):
    """A scenario set, stored once under the hash of its own content (plan section 2)."""

    record_kind: Literal[RecordKind.SCENARIO_SET]
    scenario_set_hash: Sha256Hex
    scenario_set: JsonObject

    @model_validator(mode="after")
    def _named_by_its_content(self) -> Self:
        if content_hash(self.scenario_set) != self.scenario_set_hash:
            raise ValueError("scenario_set_hash is not the hash of the scenario set")
        return self


def verify_chain(records: Sequence[ChainedRecord], *, start: str = GENESIS_HASH) -> None:
    """Check every record's hash and every link, from ``start`` on.

    Raises:
        RecordIntegrityError: a record does not match its hash, or its ``prev_hash`` is not the
            hash of the record before it (the message names the position).
    """
    expected = start
    for position, record in enumerate(records):
        try:
            record.verify()
        except RecordIntegrityError:
            raise RecordIntegrityError(f"record {position} does not match its hash") from None
        if record.prev_hash != expected:
            raise RecordIntegrityError(f"record {position} does not link to the one before it")
        expected = record.record_hash
