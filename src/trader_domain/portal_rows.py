"""P17 FN0: the closed column contracts of the portal read verbs (pure L0; no I/O, no clock).

``admin_wire.PortalReadReply`` carries generic ``Row`` tuples (``(field, Scalar)`` pairs). This
module says, for each verb of ``admin_wire.PORTAL_READ_VERBS``, which fields a row has, the
scalar type of each, whether it is required, and its semantics: a Decimal is canonical Decimal
TEXT (``contract_family.decimal_text``; a float is never a money value), a time is a native
integer with its unit (exchange or local milliseconds, UTC nanoseconds, seconds), an enum is
its exact member value. ``validate_rows`` checks the rows of one reply against that contract;
the reply schema in ``admin_wire`` itself is unchanged.

Every contract is derived from an existing source, never invented:

* ``market.candles``: ``candles.Candle.to_record`` (its canonical flat record, key for key).
* ``outage.list``: ``outage_model.OutageRecord``, one summary row per record. Its nested gap
  events and position states are counted here (``None`` stays UNKNOWN, ``0`` a known empty
  set); their per-event and per-position columns are FN25's view.
* ``guard.status``: ``guard_view.RouterDownView``, discriminated by ``row``: one ``position``
  row per ``ProtectionView`` and one ``leg`` row per ``ProtectiveLeg`` (FN28's columns still
  to add, listed in guard_view's docstring, are not here).
* ``release.status``: ``release_model.ReleaseProgress``. Its gate histories are ordered prefixes
  of ``GATE_ORDER`` (the model refuses anything else), so a count of passed gates is lossless.
* ``wizard.status``: ``wizard_model.WizardState``, field for field (``step`` as its number).
* ``notify.list``: ``notify_model.EVENT_RULES`` (event, urgency, template) and ``SAFE_FIELDS``
  (every field optional, typed by the model's own field classes; ``take_profit_prices`` is a
  comma-joined list of canonical Decimal texts). Urgency and template must be the event's rule.
* ``settings.view``: the PLAN FN1 text "class-H key values with source, range, label and
  history", with the stored value and history columns of ``trader.config.rows.ConfigRow``
  (``value_json``, ``version``, ``ts_utc_ns``); L0 cannot import trader.config, so the class is
  the literal ``H`` of ``trader.config.vocab.KeyClass.H``.

The verbs whose fields neither the plan nor the code defines yet are pinned in
``PORTAL_ROWS_DEFERRED`` to the task that owns them; ``validate_rows`` refuses them (fail
closed) until that task adds their contract. The two sets are disjoint and together equal
``PORTAL_READ_VERBS``.

A row is closed: no field outside its contract, no field twice, every required field present
and not ``None``. An optional field may be absent or ``None``; both mean UNKNOWN or not shown.
"""

import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum
from types import MappingProxyType
from typing import Final

from trader_domain.admin_wire import MAX_TEXT, PORTAL_READ_VERBS, PortalReadReply, PortalVerb
from trader_domain.candles import Candle, CandleKind, CandleSource, Timeframe
from trader_domain.canonical_json import CanonicalJsonError, canonical_bytes, loads_strict
from trader_domain.contract_family import QuantityUnit, decimal_text
from trader_domain.exchange_models import SYMBOL_MAX_LENGTH
from trader_domain.guard_view import (
    ProtectionState,
    ProtectionView,
    ProtectiveKind,
    ProtectiveLeg,
    RouterDownView,
)
from trader_domain.notify_model import (
    _IDENTITY,
    _IDENTITY_FIELDS,
    _INTEGER_FIELDS,
    EVENT_RULES,
    MONEY_FIELDS,
    SAFE_FIELDS,
    EventKind,
    Urgency,
)
from trader_domain.outage_model import BootClass, OutageRecord
from trader_domain.release_model import (
    GATE_ORDER,
    ReleaseGate,
    ReleaseProgress,
    ReleaseState,
    ResumePath,
    resume_path,
)
from trader_domain.risk_intent import RiskBook
from trader_domain.venues import InstrumentKey, VenueId
from trader_domain.wizard_model import (
    LocalAIState,
    PeerRecreationState,
    PhonePairingState,
    ProviderTestState,
    RootCertificateState,
    WizardState,
    WizardStep,
)

MAX_INT64: Final = 2**63 - 1
_DECIMAL_TEXT: Final = re.compile(r"-?(?:0|[1-9][0-9]*)(?:\.[0-9]*[1-9])?")
_KEY_NAME: Final = re.compile(r"[a-z][a-z0-9_.]{0,127}")
"""``admin_wire._KeyName``: the settings key grammar."""
_TEMPLATE_ID: Final = re.compile(r"notify\.[a-z0-9_]{1,64}\.ar")
"""``notify_model._TEMPLATE_ID``: a fixed template id."""
_LIST_SEPARATOR: Final = ","
_PAIR: Final = 2
_SETTINGS_KEY_CLASS: Final = "H"
_CANDLE_RECORD_KIND: Final = "candle"


class PortalRowError(ValueError):
    """A row does not fit its verb's contract; the message names the verb and field, no value."""


class ColumnKind(StrEnum):
    TEXT = "TEXT"
    """Non-blank text up to ``MAX_TEXT``, or matching ``Column.pattern`` when it has one."""
    ENUM = "ENUM"
    """Exactly one of ``Column.members``."""
    DECIMAL = "DECIMAL"
    """Canonical Decimal text (``decimal_text``), never a float or an int."""
    DECIMAL_LIST = "DECIMAL_LIST"
    """Comma-joined canonical Decimal texts, possibly empty."""
    INTEGER = "INTEGER"
    """A native int (never a bool) in ``[minimum, maximum]``, in ``Column.unit``."""
    BOOL = "BOOL"
    """A native bool."""
    SYMBOL = "SYMBOL"
    """An exchange symbol (``exchange_models.Symbol``: upper case, no whitespace)."""
    INSTRUMENT = "INSTRUMENT"
    """An ``InstrumentKey`` text form, ``<SEGMENT>:<SYMBOL>``."""
    JSON = "JSON"
    """Canonical strict JSON text (``canonical_json``)."""


class IntegerUnit(StrEnum):
    EXCHANGE_MS = "EXCHANGE_MS"
    LOCAL_MS = "LOCAL_MS"
    DURATION_MS = "DURATION_MS"
    UTC_NS = "UTC_NS"
    SECONDS = "SECONDS"
    COUNT = "COUNT"
    FLAG = "FLAG"
    """0 or 1 (a flat record's bool)."""
    ORDINAL = "ORDINAL"


class Sign(StrEnum):
    ANY = "ANY"
    NON_NEGATIVE = "NON_NEGATIVE"
    POSITIVE = "POSITIVE"


@dataclass(frozen=True, slots=True, kw_only=True)
class Column:
    name: str
    kind: ColumnKind
    required: bool = True
    unit: IntegerUnit | None = None
    minimum: int = 0
    maximum: int = MAX_INT64
    members: frozenset[str] = frozenset()
    pattern: re.Pattern[str] | None = None
    sign: Sign = Sign.ANY

    def __post_init__(self) -> None:
        if type(self.kind) is not ColumnKind:
            raise TypeError("a native ColumnKind is required")
        if (self.kind is ColumnKind.INTEGER) != (self.unit is not None):
            raise ValueError("an INTEGER column, and only one, names its unit")
        if (self.kind is ColumnKind.ENUM) != bool(self.members):
            raise ValueError("an ENUM column, and only one, names its members")


@dataclass(frozen=True, slots=True)
class RowContract:
    """The closed columns of one verb's rows, by ``discriminator`` value when it has one."""

    source: str
    shapes: Mapping[str, tuple[Column, ...]]
    discriminator: str | None = None
    row_check: Callable[[Mapping[str, object]], None] | None = None


def _text(name: str, *, required: bool = True, pattern: re.Pattern[str] | None = None) -> Column:
    return Column(name=name, kind=ColumnKind.TEXT, required=required, pattern=pattern)


def _enum(name: str, members: Sequence[str], *, required: bool = True) -> Column:
    return Column(name=name, kind=ColumnKind.ENUM, required=required, members=frozenset(members))


def _decimal(name: str, *, sign: Sign = Sign.ANY, required: bool = True) -> Column:
    return Column(name=name, kind=ColumnKind.DECIMAL, required=required, sign=sign)


def _integer(
    name: str,
    unit: IntegerUnit,
    *,
    required: bool = True,
    minimum: int = 0,
    maximum: int = MAX_INT64,
) -> Column:
    return Column(
        name=name,
        kind=ColumnKind.INTEGER,
        unit=unit,
        required=required,
        minimum=minimum,
        maximum=maximum,
    )


def _bool(name: str) -> Column:
    return Column(name=name, kind=ColumnKind.BOOL)


def _values(kind: type[StrEnum]) -> tuple[str, ...]:
    return tuple(member.value for member in kind)


_GATES: Final = _values(ReleaseGate)
_GATE_COUNT: Final = len(GATE_ORDER)

_CANDLE_COLUMNS: Final = (
    _enum("kind", (_CANDLE_RECORD_KIND,)),
    _enum("candle_kind", _values(CandleKind)),
    Column(name="symbol", kind=ColumnKind.SYMBOL),
    _enum("timeframe", _values(Timeframe)),
    _enum("source", _values(CandleSource)),
    _integer("open_time_ms", IntegerUnit.EXCHANGE_MS),
    _integer("close_time_ms", IntegerUnit.EXCHANGE_MS),
    _decimal("open"),
    _decimal("high"),
    _decimal("low"),
    _decimal("close"),
    _decimal("volume", sign=Sign.NON_NEGATIVE),
    _decimal("quote_volume", sign=Sign.NON_NEGATIVE),
    _integer("trades", IntegerUnit.COUNT),
    _decimal("taker_buy_volume", sign=Sign.NON_NEGATIVE),
    _decimal("taker_buy_quote_volume", sign=Sign.NON_NEGATIVE),
    _integer("closed", IntegerUnit.FLAG, maximum=1),
)

_OUTAGE_COLUMNS: Final = (
    _enum("boot_class", _values(BootClass)),
    _integer("window_start_ms", IntegerUnit.LOCAL_MS),
    _integer("window_end_ms", IntegerUnit.LOCAL_MS),
    _integer("precision_s", IntegerUnit.SECONDS, minimum=1),
    _integer("duration_ms", IntegerUnit.DURATION_MS, minimum=1),
    _integer("nvme_wait_ms", IntegerUnit.DURATION_MS, required=False),
    _integer("container_start_ms", IntegerUnit.LOCAL_MS, required=False),
    _integer("protected_ms", IntegerUnit.LOCAL_MS, required=False),
    _integer("recovered_ms", IntegerUnit.LOCAL_MS, required=False),
    _integer("gap_event_count", IntegerUnit.COUNT, required=False),
    _integer("backlog_event_count", IntegerUnit.COUNT, required=False),
    _integer("positions_before_count", IntegerUnit.COUNT, required=False),
    _integer("positions_after_count", IntegerUnit.COUNT, required=False),
    _bool("all_protected"),
)

_GUARD_POSITION: Final = "position"
_GUARD_LEG: Final = "leg"
_GUARD_SHAPES: Final = MappingProxyType(
    {
        _GUARD_POSITION: (
            _enum("row", (_GUARD_POSITION,)),
            Column(name="instrument", kind=ColumnKind.INSTRUMENT),
            _enum("venue", _values(VenueId)),
            _enum("mode", (RiskBook.LIVE.value,)),
            _enum("state", _values(ProtectionState)),
            _integer("as_of_ms", IntegerUnit.LOCAL_MS),
            _text("source_version"),
            _decimal("size"),
            _enum("size_unit", _values(QuantityUnit)),
            _decimal("entry_price", sign=Sign.POSITIVE),
            _decimal("mark_price", sign=Sign.POSITIVE),
            _decimal("liquidation_price", sign=Sign.POSITIVE, required=False),
            _text("liquidation_reason", required=False),
            _text("reason", required=False),
            _integer("protection_verified_ns", IntegerUnit.UTC_NS, required=False),
            _integer("leg_count", IntegerUnit.COUNT),
        ),
        _GUARD_LEG: (
            _enum("row", (_GUARD_LEG,)),
            Column(name="instrument", kind=ColumnKind.INSTRUMENT),
            _enum("kind", _values(ProtectiveKind)),
            _text("exchange_order_id"),
            _decimal("price", sign=Sign.POSITIVE, required=False),
            _integer("verified_at_utc_ns", IntegerUnit.UTC_NS, required=False),
        ),
    }
)

_RELEASE_COLUMNS: Final = (
    _enum("state", _values(ReleaseState)),
    _enum("next_gate", _GATES, required=False),
    _bool("lva_at_start"),
    _bool("lva_kept"),
    _bool("update_hold"),
    _bool("brain_release"),
    _bool("brain_disarmed"),
    _bool("human_stop"),
    _integer("history_passed", IntegerUnit.COUNT, maximum=_GATE_COUNT),
    _enum("failed_gate", _GATES, required=False),
    _integer("rollback_passed", IntegerUnit.COUNT, maximum=_GATE_COUNT),
    _enum("rollback_failed_gate", _GATES, required=False),
    _enum("resume_path", _values(ResumePath)),
)

_WIZARD_ENUMS: Final = MappingProxyType(
    {
        "chatgpt": ProviderTestState,
        "claude": ProviderTestState,
        "gemini": ProviderTestState,
        "local_ai": LocalAIState,
        "phone_peer_recreation": PeerRecreationState,
        "phone_root_certificate": RootCertificateState,
        "laptop_root_certificate": RootCertificateState,
        "phone_pairing": PhonePairingState,
    }
)
_WIZARD_BOOLS: Final = (
    "trial_ai_logins_removed",
    "vault_ready",
    "exchange_ready",
    "providers_ready",
    "chatgpt_skipped",
    "claude_skipped",
    "gemini_skipped",
    "risk_ready",
    "mode_ready",
    "health_ready",
    "email_ready",
    "completed",
)
_WIZARD_COLUMNS: Final = (
    _integer(
        "step", IntegerUnit.ORDINAL, minimum=int(min(WizardStep)), maximum=int(max(WizardStep))
    ),
    *(_enum(name, _values(kind)) for name, kind in _WIZARD_ENUMS.items()),
    *(_bool(name) for name in _WIZARD_BOOLS),
)


def _notify_field(name: str) -> Column:
    if name in _INTEGER_FIELDS:
        unit = IntegerUnit.UTC_NS if name.endswith("_utc_ns") else IntegerUnit.COUNT
        return _integer(name, unit, required=False)
    if name in _IDENTITY_FIELDS:
        return _text(name, required=False, pattern=_IDENTITY)
    if name == "take_profit_prices":
        return Column(name=name, kind=ColumnKind.DECIMAL_LIST, required=False)
    if name == "disk_free_gib":
        return _decimal(name, sign=Sign.NON_NEGATIVE, required=False)
    if name in MONEY_FIELDS:
        return _decimal(name, required=False)
    raise ValueError(f"no column type for the notify field {name}")


_NOTIFY_COLUMNS: Final = (
    _enum("event", _values(EventKind)),
    _enum("urgency", _values(Urgency)),
    _text("template_id", pattern=_TEMPLATE_ID),
    *(_notify_field(name) for name in sorted(SAFE_FIELDS)),
)


def _notify_rule(row: Mapping[str, object]) -> None:
    rule = EVENT_RULES[EventKind(str(row["event"]))]
    if row["urgency"] != rule.urgency.value or row["template_id"] != rule.template_id:
        raise PortalRowError("notify.list: urgency and template_id must be the event's rule")


_SETTINGS_COLUMNS: Final = (
    _text("key", pattern=_KEY_NAME),
    _enum("key_class", (_SETTINGS_KEY_CLASS,)),
    Column(name="value_json", kind=ColumnKind.JSON),
    _text("source"),
    _text("range", required=False),
    _text("label"),
    _integer("version", IntegerUnit.COUNT, minimum=1),
    _integer("ts_utc_ns", IntegerUnit.UTC_NS),
)


def _single(source: str, columns: tuple[Column, ...]) -> RowContract:
    return RowContract(source=source, shapes=MappingProxyType({"": columns}))


PORTAL_ROW_CONTRACTS: Final[Mapping[PortalVerb, RowContract]] = MappingProxyType(
    {
        PortalVerb.MARKET_CANDLES: _single("trader_domain.candles.Candle", _CANDLE_COLUMNS),
        PortalVerb.OUTAGE_LIST: _single("trader_domain.outage_model.OutageRecord", _OUTAGE_COLUMNS),
        PortalVerb.GUARD_STATUS: RowContract(
            source="trader_domain.guard_view.RouterDownView",
            shapes=_GUARD_SHAPES,
            discriminator="row",
        ),
        PortalVerb.RELEASE_STATUS: _single(
            "trader_domain.release_model.ReleaseProgress", _RELEASE_COLUMNS
        ),
        PortalVerb.WIZARD_STATUS: _single(
            "trader_domain.wizard_model.WizardState", _WIZARD_COLUMNS
        ),
        PortalVerb.NOTIFY_LIST: RowContract(
            source="trader_domain.notify_model.EVENT_RULES and SAFE_FIELDS",
            shapes=MappingProxyType({"": _NOTIFY_COLUMNS}),
            row_check=_notify_rule,
        ),
        PortalVerb.SETTINGS_VIEW: _single("PLAN FN1 settings.view", _SETTINGS_COLUMNS),
    }
)
"""The verbs whose row fields an existing source defines."""

PORTAL_ROWS_DEFERRED: Final[Mapping[PortalVerb, str]] = MappingProxyType(
    {
        PortalVerb.ACCOUNT_INCOME: "FN1",
        PortalVerb.ACCOUNT_EQUITY_SERIES: "FN1",
        PortalVerb.ARCHIVE_STATUS: "FN1",
        PortalVerb.TAPE_STATUS: "FN1",
        PortalVerb.SECURITY_STATUS: "FN13",
        PortalVerb.AUDIT_VERIFY: "FN21",
        PortalVerb.DRILLS_STATUS: "FN28",
    }
)
"""Read verbs whose fields neither the plan nor the code defines yet, by owning task (4.4)."""


# --- validation -------------------------------------------------------------------------------


def _decimal_fault(value: object, sign: Sign) -> str | None:
    if type(value) is not str or _DECIMAL_TEXT.fullmatch(value) is None:
        return "is not canonical Decimal text"
    number = Decimal(value)
    if decimal_text(number) != value:
        return "is not canonical Decimal text"
    if sign is Sign.NON_NEGATIVE and number < 0:
        return "must not be negative"
    if sign is Sign.POSITIVE and number <= 0:
        return "must be above zero"
    return None


def _text_fault(value: object, column: Column) -> str | None:
    if type(value) is not str or len(value) > MAX_TEXT:
        return "is not bounded text"
    if column.pattern is not None:
        return None if column.pattern.fullmatch(value) else "does not match its grammar"
    return None if value.strip() else "is blank"


def _symbol_fault(value: object) -> str | None:
    if (
        type(value) is not str
        or not value
        or len(value) > SYMBOL_MAX_LENGTH
        or value != value.upper()
        or any(not char.isprintable() or char.isspace() for char in value)
    ):
        return "is not an exchange symbol"
    return None


def _instrument_fault(value: object) -> str | None:
    if type(value) is not str:
        return "is not an instrument key"
    try:
        key = InstrumentKey.parse(value)
    except (TypeError, ValueError):
        return "is not an instrument key"
    return None if key.text == value else "is not an instrument key"


def _json_fault(value: object) -> str | None:
    if type(value) is not str:
        return "is not JSON text"
    data = value.encode("utf-8")
    try:
        canonical = canonical_bytes(loads_strict(data))
    except CanonicalJsonError:
        return "is not canonical JSON"
    return None if canonical == data else "is not canonical JSON"


def _list_fault(value: object) -> str | None:
    if type(value) is not str:
        return "is not a Decimal list"
    if not value:
        return None
    for item in value.split(_LIST_SEPARATOR):
        if _decimal_fault(item, Sign.ANY) is not None:
            return "is not a list of canonical Decimal text"
    return None


def _integer_fault(value: object, column: Column) -> str | None:
    if type(value) is not int:
        return "is not a native integer"
    if not column.minimum <= value <= column.maximum:
        return "is out of range"
    return None


def _enum_fault(value: object, column: Column) -> str | None:
    return None if type(value) is str and value in column.members else "is not a member"


def _bool_fault(value: object, _column: Column) -> str | None:
    return None if type(value) is bool else "is not a native bool"


_FAULTS: Final[Mapping[ColumnKind, Callable[[object, Column], str | None]]] = MappingProxyType(
    {
        ColumnKind.TEXT: _text_fault,
        ColumnKind.ENUM: _enum_fault,
        ColumnKind.DECIMAL: lambda value, column: _decimal_fault(value, column.sign),
        ColumnKind.DECIMAL_LIST: lambda value, _column: _list_fault(value),
        ColumnKind.INTEGER: _integer_fault,
        ColumnKind.BOOL: _bool_fault,
        ColumnKind.SYMBOL: lambda value, _column: _symbol_fault(value),
        ColumnKind.INSTRUMENT: lambda value, _column: _instrument_fault(value),
        ColumnKind.JSON: lambda value, _column: _json_fault(value),
    }
)
"""One checker per column kind; every ColumnKind has exactly one."""


def _row_mapping(verb: PortalVerb, row: object) -> dict[str, object]:
    if type(row) is not tuple or not row:
        raise PortalRowError(f"{verb.value}: a row must be a non-empty tuple of fields")
    fields: dict[str, object] = {}
    for pair in row:
        if type(pair) is not tuple or len(pair) != _PAIR or type(pair[0]) is not str:
            raise PortalRowError(f"{verb.value}: a field must be a (name, value) pair")
        name, value = pair
        if name in fields:
            raise PortalRowError(f"{verb.value}: the field {name} occurs twice")
        fields[name] = value
    return fields


def _shape(
    verb: PortalVerb, contract: RowContract, fields: Mapping[str, object]
) -> tuple[Column, ...]:
    if contract.discriminator is None:
        return contract.shapes[""]
    tag = fields.get(contract.discriminator)
    if type(tag) is not str or tag not in contract.shapes:
        raise PortalRowError(f"{verb.value}: the row kind {contract.discriminator} is unknown")
    return contract.shapes[tag]


def _check_row(verb: PortalVerb, contract: RowContract, row: object) -> None:
    fields = _row_mapping(verb, row)
    columns = _shape(verb, contract, fields)
    names = {column.name for column in columns}
    extra = sorted(set(fields) - names)
    if extra:
        raise PortalRowError(f"{verb.value}: the field {extra[0]} is not in the contract")
    for column in columns:
        value = fields.get(column.name)
        if value is None:
            if column.required:
                raise PortalRowError(f"{verb.value}: the required field {column.name} is missing")
            continue
        fault = _FAULTS[column.kind](value, column)
        if fault is not None:
            raise PortalRowError(f"{verb.value}: the field {column.name} {fault}")
    if contract.row_check is not None:
        contract.row_check(fields)


def validate_rows(verb: PortalVerb, rows: Sequence[object]) -> None:
    """Check every row of one read reply against ``verb``'s contract.

    Raises:
        PortalRowError: ``verb`` is not a read verb or its contract is deferred, or a row has a
            field outside its contract, a field twice, a missing required field, or a value of
            the wrong type, grammar, sign or range.
    """
    if type(verb) is not PortalVerb or verb not in PORTAL_READ_VERBS:
        raise PortalRowError("rows are checked only for a portal read verb")
    deferred = PORTAL_ROWS_DEFERRED.get(verb)
    if deferred is not None:
        raise PortalRowError(f"{verb.value}: its row contract is deferred to {deferred}")
    if type(rows) is not tuple:
        raise PortalRowError(f"{verb.value}: rows must be a tuple")
    contract = PORTAL_ROW_CONTRACTS[verb]
    for row in rows:
        _check_row(verb, contract, row)


def validate_reply(reply: PortalReadReply) -> None:
    """``validate_rows`` for the verb and rows of a decoded ``PortalReadReply``."""
    if type(reply) is not PortalReadReply:
        raise PortalRowError("a PortalReadReply is required")
    validate_rows(PortalVerb(reply.verb), reply.rows)


# --- rows of the real L0 models ---------------------------------------------------------------

PortalRow = tuple[tuple[str, object], ...]
"""A row as built here: ``admin_wire.Row`` pairs with Python values."""


def _optional_decimal(value: Decimal | None) -> str | None:
    return None if value is None else decimal_text(value)


def candle_row(candle: Candle) -> PortalRow:
    """The ``market.candles`` row of one candle: its canonical flat record."""
    if type(candle) is not Candle:
        raise TypeError("a Candle is required")
    return tuple(candle.to_record().items())


def _count(value: tuple[object, ...] | None) -> int | None:
    return None if value is None else len(value)


def outage_row(record: OutageRecord) -> PortalRow:
    """The ``outage.list`` summary row of one recovery record."""
    if type(record) is not OutageRecord:
        raise TypeError("an OutageRecord is required")
    window = record.window
    return (
        ("boot_class", record.boot_class.value),
        ("window_start_ms", window.start_ms),
        ("window_end_ms", window.end_ms),
        ("precision_s", window.precision_s),
        ("duration_ms", window.duration_ms),
        ("nvme_wait_ms", record.nvme_wait_ms),
        ("container_start_ms", record.container_start_ms),
        ("protected_ms", record.protected_ms),
        ("recovered_ms", record.recovered_ms),
        ("gap_event_count", _count(record.gap_events)),
        ("backlog_event_count", _count(record.backlog_events)),
        ("positions_before_count", _count(record.positions_before)),
        ("positions_after_count", _count(record.positions_after)),
        ("all_protected", record.all_protected),
    )


def _position_row(view: ProtectionView) -> PortalRow:
    return (
        ("row", _GUARD_POSITION),
        ("instrument", view.instrument.text),
        ("venue", view.venue.value),
        ("mode", view.mode.value),
        ("state", view.state.value),
        ("as_of_ms", view.as_of_ms),
        ("source_version", view.source_version),
        ("size", decimal_text(view.size)),
        ("size_unit", view.size_unit.value),
        ("entry_price", decimal_text(view.entry_price)),
        ("mark_price", decimal_text(view.mark_price)),
        ("liquidation_price", _optional_decimal(view.liquidation_price)),
        ("liquidation_reason", view.liquidation_reason),
        ("reason", view.reason),
        ("protection_verified_ns", view.protection_verified_ns),
        ("leg_count", len(view.legs)),
    )


def _leg_row(view: ProtectionView, leg: ProtectiveLeg) -> PortalRow:
    return (
        ("row", _GUARD_LEG),
        ("instrument", view.instrument.text),
        ("kind", leg.kind.value),
        ("exchange_order_id", leg.exchange_order_id),
        ("price", _optional_decimal(leg.price)),
        ("verified_at_utc_ns", leg.verified_at_utc_ns),
    )


def guard_rows(view: RouterDownView) -> tuple[PortalRow, ...]:
    """The ``guard.status`` rows: each position row followed by its leg rows."""
    if type(view) is not RouterDownView:
        raise TypeError("a RouterDownView is required")
    rows: list[PortalRow] = []
    for position in view.rows:
        rows.append(_position_row(position))
        rows.extend(_leg_row(position, leg) for leg in position.legs)
    return tuple(rows)


def _gate(value: ReleaseGate | None) -> str | None:
    return None if value is None else value.value


def release_row(progress: ReleaseProgress) -> PortalRow:
    """The ``release.status`` row of one activation."""
    if type(progress) is not ReleaseProgress:
        raise TypeError("a ReleaseProgress is required")
    return (
        ("state", progress.state.value),
        ("next_gate", _gate(progress.next_gate)),
        ("lva_at_start", progress.lva_at_start),
        ("lva_kept", progress.lva_kept),
        ("update_hold", progress.update_hold),
        ("brain_release", progress.brain_release),
        ("brain_disarmed", progress.brain_disarmed),
        ("human_stop", progress.human_stop),
        ("history_passed", len(progress.history)),
        ("failed_gate", _gate(progress.failed_gate)),
        ("rollback_passed", len(progress.rollback_history)),
        ("rollback_failed_gate", _gate(progress.rollback_failed_gate)),
        ("resume_path", resume_path(progress).value),
    )


def wizard_row(state: WizardState) -> PortalRow:
    """The ``wizard.status`` row of the wizard state."""
    if type(state) is not WizardState:
        raise TypeError("a WizardState is required")
    enums = tuple((name, getattr(state, name).value) for name in _WIZARD_ENUMS)
    flags = tuple((name, getattr(state, name)) for name in _WIZARD_BOOLS)
    return (("step", int(state.step)), *enums, *flags)


def _notify_value(name: str, value: object) -> object:
    if name == "take_profit_prices" and type(value) is tuple:
        return _LIST_SEPARATOR.join(decimal_text(price) for price in value)
    if type(value) is Decimal:
        return decimal_text(value)
    return value


def notify_row(event: EventKind, fields: Mapping[str, object]) -> PortalRow:
    """The ``notify.list`` row of one event and its ``notify_model.sanitize_fields`` result."""
    if type(event) is not EventKind:
        raise TypeError("a native EventKind is required")
    rule = EVENT_RULES[event]
    values = tuple((name, _notify_value(name, fields[name])) for name in sorted(fields))
    return (
        ("event", event.value),
        ("urgency", rule.urgency.value),
        ("template_id", rule.template_id),
        *values,
    )
