"""P17 FN0: the closed column contracts of the portal read verbs (pure L0; no I/O, no clock).

``admin_wire.PortalReadReply`` carries generic ``Row`` tuples (``(field, Scalar)`` pairs). This
module says, for each verb of ``admin_wire.PORTAL_READ_VERBS``, which fields a row has, the
scalar type of each, whether it is required, and its semantics: a Decimal is canonical Decimal
TEXT (``contract_family.decimal_text``; a float is never a money value), a time is a native
integer with its unit (exchange or local milliseconds, UTC nanoseconds, seconds), an enum is
its exact member value. ``validate_rows`` checks the rows of one reply against that contract;
the reply schema in ``admin_wire`` itself is unchanged.

Every contract is derived from an existing source, never invented, and a field grammar is its
source's own validator, reused, never a hand copy:

* ``market.candles``: ``candles.Candle.to_record`` (its canonical flat record, key for key). Its
  ``symbol`` is checked by the Candle's own rule (``candles._symbol_fault``), which, unlike
  ``exchange_models.Symbol``, has no upper-case rule: a Candle with a lower-case symbol is valid.
* ``outage.list``: ``outage_model.OutageRecord``, one summary row per record. Its nested gap
  events and position states are counted here (``None`` stays UNKNOWN, ``0`` a known empty
  set); their per-event and per-position columns are FN25's view.
* ``guard.status``: ``guard_view.RouterDownView``, discriminated by ``row``. First comes one
  ``view`` row, always, also when no position is open: the view's own ``as_of_ms`` and
  ``source_version`` and its ``position_count`` (law 6, every number carries its age; the age of
  an empty view is its own read, as ``RouterDownView.oldest_as_of_ms`` says). Then one
  ``position`` row per ``ProtectionView``, each followed by one ``leg`` row per
  ``ProtectiveLeg``. FN28's columns still to add, listed in guard_view's docstring, are not here.
* ``release.status``: ``release_model.ReleaseProgress``. Its gate histories are ordered prefixes
  of ``GATE_ORDER`` (the model refuses anything else), so a count of passed gates is lossless.
  The row carries no release identity: FN13 (PLAN "Updates": current and previous release,
  bundles, schema range, activation history) extends release.status with those columns.
* ``wizard.status``: ``wizard_model.WizardState``, field for field (``step`` as its number).
* ``account.income``: ``venue_models.VenueIncome``, field for field: its ``scope`` as ``book``,
  ``venue`` and ``segment``, its optional ``key`` as ``instrument`` (absent for an account-level
  income). ``book`` is LIVE only: account.income is the account's own income read (PLAN FN1,
  cached 60 s at weight 30, the venue's income endpoint) and law 6 forbids a paper or simulated
  figure shown as his money, while the paper and simulated venues build VenueIncome rows of their
  own books too. Its native texts (``transaction_id``, ``income_type``, ``asset``) are checked by
  ``venue_models.Text`` itself (non-empty, no NUL), bounded by the wire's ``MAX_TEXT``.
* ``settings.view``: the PLAN FN1 text "class-H key values with source, range, label and
  history", with the stored columns of ``trader.config.rows.ConfigRow`` (``value_json``,
  ``version``, ``ts_utc_ns``). L0 cannot import trader.config, so the class is the literal ``H``
  of ``KeyClass.H`` and the default version the literal ``0`` of ``settings.DEFAULT_VERSION`` (the
  tests pin both). ``source`` is the discriminator, with the two cases ``Settings.version_of``
  tells apart: ``row``, a value in force from a stored ``config`` row (``version`` from 1, its
  ``ts_utc_ns`` required), and ``default``, a value from the registry default (``version`` exactly
  ``DEFAULT_VERSION``; no row exists, so ``ts_utc_ns`` is absent or ``None``). A class-H key that
  has no value (an OPTIONAL_UNSET key nobody set, ``Settings.get_optional`` gives ``None``) has
  no value, version or time to show: settings.view omits it, it has no row. ``key`` is the wire's
  own settings key grammar (the pattern of ``admin_wire._KeyName``, read from that type).
  ``value_json`` is the value's JSON text exactly as the registry writes and reads it: strict
  JSON that ``trader.config.registry.load_json_strict`` accepts (floats and white space allowed;
  the NaN and Infinity constants, duplicate object keys and bad syntax refused), whose every
  number is finite, bounded here by the wire's ``MAX_TEXT``. A number beyond the float range
  (``1e400``, which ``json.loads`` reads as ``inf``) is refused here, while the registry's reader
  passes it and only its typed validation refuses it (each of its float keys has
  ``allow_inf_nan=False``). It is NOT ``canonical_json``: the registry writes a float-typed key
  (the ``fraction_key`` ratios, such as ``rate.order_fraction`` 0.5) as a JSON number.

The verbs whose row neither the plan nor an existing model defines yet are pinned in
``PORTAL_ROWS_DEFERRED`` to the task that owns them; ``validate_rows`` refuses them (fail
closed) until that task adds their contract. The two sets are disjoint and together equal
``PORTAL_READ_VERBS``. The reason for each:

* ``account.equity_series`` (FN1): its source is the minute table core will write from
  reconciled account equity (PLAN FN1), which does not exist yet; ``risk_state.EquityPoint`` is
  the risk engine's own NAV history (a Rational per book), not that table.
* ``archive.status`` and ``tape.status`` (FN1): the status JSON the tape and archive services
  write (the legacy file set until FN26); no trader_domain model reads it.
* ``security.status`` (FN13), ``audit.verify`` (FN21) and ``drills.status`` (FN28): the plan
  names the facts of their pages, but no trader_domain model holds them as one record (only
  admin_wire names these verbs).
* ``notify.list`` (FN12): its row is the PLAN FN12 portal centre entry ("event, severity, time,
  link, acknowledged") of FN12's notify_queue, while ``notify_model`` defines only the e-mail
  body fields, not a queue entry's id, time, link, acknowledgement or delivery state. FN12 adds
  that contract, with a required ``event_id`` that is always a valid
  ``admin_wire.NotifyAckRequest.event_id``, so every listed entry can be acked.

A row is closed: no field outside its contract, no field twice, every required field present
and not ``None``. An optional field may be absent or ``None``; both mean UNKNOWN or not shown.

What a contract does NOT check: rules between the fields of one row and rules between rows.
The producing model enforces them and a row is its projection, so for example none of these is
checked here: a guard ``size`` of 0, a STOP or TAKE_PROFIT leg without a price, ``venue`` and
``size_unit`` against the instrument's segment, ``state`` against the legs, a ``leg`` row against
a preceding ``position`` row or its ``leg_count``, ``position_count`` against the position rows; a
negative candle price outside the PREMIUM kind, the candle's low/high order, bucket boundary and
``DECIMAL_MAX_DIGITS``/``DECIMAL_MAX_EXPONENT`` bounds; an outage window's order; an income's
``venue`` and ``instrument`` against its ``segment``; a settings ``value_json`` against its key's
own type. A consumer that needs one of them reads the model, not the row.
"""

import json
import math
import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum
from types import MappingProxyType
from typing import Final, Never, get_args

from pydantic import StringConstraints, TypeAdapter, ValidationError

from trader_domain.admin_wire import (
    MAX_TEXT,
    PORTAL_READ_VERBS,
    PortalReadReply,
    PortalVerb,
    _KeyName,
)
from trader_domain.candles import Candle, CandleKind, CandleSource, Timeframe
from trader_domain.candles import _symbol_fault as _candle_symbol_fault
from trader_domain.contract_family import ContractVenue, QuantityUnit, decimal_text
from trader_domain.guard_view import (
    ProtectionState,
    ProtectionView,
    ProtectiveKind,
    ProtectiveLeg,
    RouterDownView,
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
from trader_domain.venue_models import Text, VenueIncome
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
_PAIR: Final = 2
_SETTINGS_KEY_CLASS: Final = "H"
_DEFAULT_VERSION: Final = 0
"""``trader.config.settings.DEFAULT_VERSION``: the version of a value from the registry default."""
_CANDLE_RECORD_KIND: Final = "candle"
_NATIVE_TEXT: Final = TypeAdapter(Text)
"""``venue_models.Text`` itself: the grammar of a venue's native text."""


def _wire_pattern(grammar: object) -> re.Pattern[str]:
    """The regex of an ``admin_wire`` text grammar, read from its own ``StringConstraints``."""
    patterns = [
        meta.pattern
        for meta in get_args(grammar)[1:]
        if type(meta) is StringConstraints and type(meta.pattern) is str
    ]
    if len(patterns) != 1:
        raise TypeError("an admin_wire text grammar names exactly one pattern")
    pattern: str = patterns[0]
    return re.compile(pattern)


_KEY_NAME: Final = _wire_pattern(_KeyName)
"""``admin_wire._KeyName``: the settings key grammar, read from the wire type, not copied."""


class PortalRowError(ValueError):
    """A row does not fit its verb's contract; the message names the verb and field, no value."""


class ColumnKind(StrEnum):
    TEXT = "TEXT"
    """Non-blank text up to ``MAX_TEXT``, or matching ``Column.pattern`` when it has one."""
    NATIVE_TEXT = "NATIVE_TEXT"
    """A venue's native text (``venue_models.Text``: non-empty, no NUL) up to ``MAX_TEXT``."""
    ENUM = "ENUM"
    """Exactly one of ``Column.members``."""
    DECIMAL = "DECIMAL"
    """Canonical Decimal text (``decimal_text``) up to ``MAX_TEXT``, never a float or an int."""
    INTEGER = "INTEGER"
    """A native int (never a bool) in ``[minimum, maximum]``, in ``Column.unit``."""
    BOOL = "BOOL"
    """A native bool."""
    SYMBOL = "SYMBOL"
    """A candle symbol, by ``candles.Candle``'s own symbol rule."""
    INSTRUMENT = "INSTRUMENT"
    """An ``InstrumentKey`` text form, ``<SEGMENT>:<SYMBOL>``."""
    JSON = "JSON"
    """Strict JSON text with finite numbers, up to ``MAX_TEXT`` (``load_json_strict``'s grammar)."""
    ABSENT = "ABSENT"
    """No value in this row shape: the field is absent or ``None`` (a default has no row time)."""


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
        if self.kind is ColumnKind.ABSENT and self.required:
            raise ValueError("an ABSENT column is never required")


@dataclass(frozen=True, slots=True)
class RowContract:
    """The closed columns of one verb's rows, by ``discriminator`` value when it has one."""

    source: str
    shapes: Mapping[str, tuple[Column, ...]]
    discriminator: str | None = None


def _text(name: str, *, required: bool = True, pattern: re.Pattern[str] | None = None) -> Column:
    return Column(name=name, kind=ColumnKind.TEXT, required=required, pattern=pattern)


def _native_text(name: str) -> Column:
    return Column(name=name, kind=ColumnKind.NATIVE_TEXT)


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


def _absent(name: str) -> Column:
    return Column(name=name, kind=ColumnKind.ABSENT, required=False)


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

_GUARD_VIEW: Final = "view"
_GUARD_POSITION: Final = "position"
_GUARD_LEG: Final = "leg"
_GUARD_SHAPES: Final = MappingProxyType(
    {
        _GUARD_VIEW: (
            _enum("row", (_GUARD_VIEW,)),
            _integer("as_of_ms", IntegerUnit.LOCAL_MS),
            _text("source_version"),
            _integer("position_count", IntegerUnit.COUNT),
        ),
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

_INCOME_COLUMNS: Final = (
    _enum("book", (RiskBook.LIVE.value,)),
    _enum("venue", _values(VenueId)),
    _enum("segment", _values(ContractVenue)),
    Column(name="instrument", kind=ColumnKind.INSTRUMENT, required=False),
    _native_text("transaction_id"),
    _native_text("income_type"),
    _native_text("asset"),
    _decimal("amount"),
    _integer("event_time_ms", IntegerUnit.EXCHANGE_MS),
)

_SETTINGS_DEFAULT: Final = "default"
_SETTINGS_ROW: Final = "row"


def _settings_columns(source: str, version: Column, ts_utc_ns: Column) -> tuple[Column, ...]:
    return (
        _text("key", pattern=_KEY_NAME),
        _enum("key_class", (_SETTINGS_KEY_CLASS,)),
        Column(name="value_json", kind=ColumnKind.JSON),
        _enum("source", (source,)),
        _text("range", required=False),
        _text("label"),
        version,
        ts_utc_ns,
    )


_SETTINGS_SHAPES: Final = MappingProxyType(
    {
        _SETTINGS_DEFAULT: _settings_columns(
            _SETTINGS_DEFAULT,
            _integer(
                "version", IntegerUnit.COUNT, minimum=_DEFAULT_VERSION, maximum=_DEFAULT_VERSION
            ),
            _absent("ts_utc_ns"),
        ),
        _SETTINGS_ROW: _settings_columns(
            _SETTINGS_ROW,
            _integer("version", IntegerUnit.COUNT, minimum=1),
            _integer("ts_utc_ns", IntegerUnit.UTC_NS),
        ),
    }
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
        PortalVerb.ACCOUNT_INCOME: _single(
            "trader_domain.venue_models.VenueIncome", _INCOME_COLUMNS
        ),
        PortalVerb.SETTINGS_VIEW: RowContract(
            source="PLAN FN1 settings.view",
            shapes=_SETTINGS_SHAPES,
            discriminator="source",
        ),
    }
)
"""The verbs whose row fields an existing source defines."""

PORTAL_ROWS_DEFERRED: Final[Mapping[PortalVerb, str]] = MappingProxyType(
    {
        PortalVerb.ACCOUNT_EQUITY_SERIES: "FN1",
        PortalVerb.ARCHIVE_STATUS: "FN1",
        PortalVerb.TAPE_STATUS: "FN1",
        PortalVerb.SECURITY_STATUS: "FN13",
        PortalVerb.AUDIT_VERIFY: "FN21",
        PortalVerb.DRILLS_STATUS: "FN28",
        PortalVerb.NOTIFY_LIST: "FN12",
    }
)
"""Read verbs whose row no existing source defines yet, by owning task (4.4; module docstring)."""


# --- validation -------------------------------------------------------------------------------


def _decimal_fault(value: object, sign: Sign) -> str | None:
    if type(value) is not str or len(value) > MAX_TEXT:
        return "is not bounded Decimal text"
    if _DECIMAL_TEXT.fullmatch(value) is None:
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


def _native_text_fault(value: object) -> str | None:
    if type(value) is not str or len(value) > MAX_TEXT:
        return "is not bounded text"
    try:
        _NATIVE_TEXT.validate_python(value, strict=True)
    except ValidationError:
        return "is not native venue text"
    return None


def _symbol_fault(value: object) -> str | None:
    """``candles.Candle``'s own symbol rule (``candles._symbol_fault``), reused, not copied."""
    return None if _candle_symbol_fault(value) is None else "is not a candle symbol"


def _instrument_fault(value: object) -> str | None:
    if type(value) is not str:
        return "is not an instrument key"
    try:
        key = InstrumentKey.parse(value)
    except (TypeError, ValueError):
        return "is not an instrument key"
    return None if key.text == value else "is not an instrument key"


def _refuse_json_constant(_name: str) -> Never:
    raise ValueError("NaN and Infinity are not JSON")


def _finite_json_float(text: str) -> float:
    number = float(text)
    if not math.isfinite(number):
        raise ValueError("a JSON number beyond the float range is not finite")
    return number


def _refuse_json_duplicates(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for name, value in pairs:
        if name in result:
            raise ValueError("duplicate object key")
        result[name] = value
    return result


def _json_fault(value: object) -> str | None:
    """``trader.config.registry.load_json_strict``'s grammar with finite numbers, up to MAX_TEXT.

    L0 cannot import trader.config, so ``_refuse_json_constant`` and ``_refuse_json_duplicates``
    repeat the registry's own ``_refuse_constant`` and ``_refuse_duplicates``; the tests compare
    both on the same texts. ``_finite_json_float`` is this contract's one narrowing: the
    registry's reader turns ``1e400`` into ``inf`` and leaves its refusal to typed validation.
    """
    if type(value) is not str:
        return "is not JSON text"
    if len(value) > MAX_TEXT:
        return "is too long"
    try:
        json.loads(
            value,
            parse_constant=_refuse_json_constant,
            parse_float=_finite_json_float,
            object_pairs_hook=_refuse_json_duplicates,
        )
    except (ValueError, RecursionError):
        return "is not strict JSON"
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


def _absent_fault(_value: object, _column: Column) -> str | None:
    return "has a value where this row has none"


_FAULTS: Final[Mapping[ColumnKind, Callable[[object, Column], str | None]]] = MappingProxyType(
    {
        ColumnKind.TEXT: _text_fault,
        ColumnKind.NATIVE_TEXT: lambda value, _column: _native_text_fault(value),
        ColumnKind.ENUM: _enum_fault,
        ColumnKind.DECIMAL: lambda value, column: _decimal_fault(value, column.sign),
        ColumnKind.INTEGER: _integer_fault,
        ColumnKind.BOOL: _bool_fault,
        ColumnKind.SYMBOL: lambda value, _column: _symbol_fault(value),
        ColumnKind.INSTRUMENT: lambda value, _column: _instrument_fault(value),
        ColumnKind.JSON: lambda value, _column: _json_fault(value),
        ColumnKind.ABSENT: _absent_fault,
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


def validate_rows(verb: PortalVerb, rows: Sequence[object]) -> None:
    """Check every row of one read reply against ``verb``'s contract.

    Each row is checked alone (module docstring: no cross-field or cross-row rule).

    Raises:
        PortalRowError: ``verb`` is not a read verb or its contract is deferred, ``rows`` is not
            a tuple, or a row is not a non-empty tuple of (name, value) pairs, has a field
            outside its contract, a field twice, a missing required field, or a value of the
            wrong type, grammar, sign or range.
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


def _view_row(view: RouterDownView) -> PortalRow:
    return (
        ("row", _GUARD_VIEW),
        ("as_of_ms", view.as_of_ms),
        ("source_version", view.source_version),
        ("position_count", len(view.rows)),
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
    """The ``guard.status`` rows: the view row, then each position row followed by its legs."""
    if type(view) is not RouterDownView:
        raise TypeError("a RouterDownView is required")
    rows: list[PortalRow] = [_view_row(view)]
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


def income_row(income: VenueIncome) -> PortalRow:
    """The ``account.income`` row of one recorded income, field for field."""
    if type(income) is not VenueIncome:
        raise TypeError("a VenueIncome is required")
    scope = income.scope
    return (
        ("book", scope.book.value),
        ("venue", scope.venue_id.value),
        ("segment", scope.segment.value),
        ("instrument", None if income.key is None else income.key.text),
        ("transaction_id", income.transaction_id),
        ("income_type", income.income_type),
        ("asset", income.asset),
        ("amount", decimal_text(income.amount)),
        ("event_time_ms", income.event_time_ms),
    )
