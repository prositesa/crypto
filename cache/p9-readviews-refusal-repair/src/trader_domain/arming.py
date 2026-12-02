"""Armings of the brains and their coverage: may a code rule open risk on this symbol now (L0)?

"Which arming of the brains covers lineage L, symbol S, side D at exchange time t, with what size
factor and until when?" Code rules never open risk by themselves (P10 amendment 1, "nothing trades
without the brains"): the brains issue ARMING sheets (brain plan AMENDMENT 4), and an entry of a
code rule is admissible only while ``coverage`` returns an ``Authority``. Its ``arm_id``,
``valid_until_ms``, scope and factor become the P4 authority fields of the intent.

* An ``ArmingSheet`` (plan 6.6b) is ``{arm_id, decided_at_exch_ms, discussion_ref, entries (at
  most 32), excluded (at most 64), disarm_all}``. An ``ArmingEntry`` names a lineage of the rule
  catalogue, a scope (GLOBAL, FAMILY, CLUSTER or SYMBOL and its value), ARMED or DISARMED, the
  sides, a size factor of exactly ``"0.25"``, ``"0.5"``, ``"0.75"`` or ``"1.0"`` (a decimal
  STRING: a JSON number is refused) and a validity of 5..60 minutes (plan 6.10, ArmingV1).
* ``arming_sheet_of`` reads a sheet record and refuses, as values, an unknown field (free text
  never changes a parsed field), a factor above 1 or off the list, a validity off 5..60, a
  duplicate entry for one (lineage, scope), too many rows, and every value outside its enum. An
  empty string is checked like any other value: a record never raises, whatever it holds.
* ``coverage`` (plan 6.6b), in this order:

  1. a lineage outside the catalogue is NOT covered (UNKNOWN_LINEAGE);
  2. only sheets decided at or before ``now`` count, in (decided, arm_id) order;
  3. an exclusion of the symbol in a sheet decided within ``max_valid_s`` of now beats every
     scope (EXCLUDED);
  4. the newest entry per (lineage, scope kind, scope value) wins; of those, the entries of the
     lineage that match the symbol (by scope) and the side are read in key order: a DISARMED
     one gives DISARMED at once; an ARMED one is valid until ``decided + min(valid_minutes,
     max_valid_s)``, EXCLUSIVE, and is voided by a ``disarm_all`` sheet decided at or after it
     (DISARM_ALL);
  5. no valid ARMED entry: NOT_ARMED. Otherwise the most specific scope (SYMBOL, CLUSTER,
     FAMILY, GLOBAL; ties by arm_id) names ``arm_id`` and the scope, the factor is the SMALLEST
     of all valid matching entries and ``valid_until_ms`` the EARLIEST (both conservative).

Readings (the trigger oracle's, pinned by tests; the lead confirms): a DISARMED entry does not
lapse with its validity (the conservative side), while ``disarm_all`` is time-ordered (an arming
decided after it is valid again); a family or cluster name is the caller's (the pack's) token.

Owner document: the Phase 10-11 plan of 2026-10-15 (``.cache/p10-design/PLAN.md``) section 6.6b
    (armings, the L0 side of brain AMENDMENT 4), 6.10 (ArmingV1, hand-off HB-02; the keys
    ``arming.max_valid_s``, ``arming.max_entries`` and ``arming.max_excluded``), 4.2
    (``arming.py``) and lane E of task OP6; its amendment 1; the Phase 4 plan amendment 3
    (``risk_intent.AuthorityKind.ARMING``, the ``arm_`` prefix).
Filled in: Phase 10 (AR-P-10), lane E of task OP6 (2026-10-23). ``arming.max_valid_s`` is a plain
    parameter until the OP10 key binding.

Pure L0: no I/O, no clock, no randomness.
"""

import re
from collections.abc import Callable, Collection, Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum
from types import MappingProxyType
from typing import Final

from trader_domain.canonical_json import CONTENT_ID_CHARS, CROCKFORD_ALPHABET
from trader_domain.exchange_models import PositionDirection
from trader_domain.plan_vocab import (
    is_lineage_id,
    is_reference_symbol,
    is_state_token,
)

ARM_ID_PREFIX: Final = "arm_"
"""GLOSSARY 2.13 and brain plan AMENDMENT 4: an arming is ``arm_`` + 26 Crockford characters."""
GLOBAL_SCOPE_VALUE: Final = "ALL"
"""The scope value of a GLOBAL entry."""
SIZE_FACTOR_TEXTS: Final = ("0.25", "0.5", "0.75", "1.0")
"""Plan 6.10: ``size_factor`` is one of these four decimal strings (never above 1)."""
SIZE_FACTORS: Final = frozenset(Decimal(text) for text in SIZE_FACTOR_TEXTS)
MIN_VALID_MINUTES: Final = 5
MAX_VALID_MINUTES: Final = 60
"""Plan 6.6b and 6.10: ``valid_minutes`` is an integer 5..60."""
MAX_SHEET_ENTRIES: Final = 32
MAX_SHEET_EXCLUDED: Final = 64
"""Plan 6.10: ``arming.max_entries`` 32 and ``arming.max_excluded`` 64."""
DEFAULT_MAX_VALID_S: Final = 3600
MIN_MAX_VALID_S: Final = 300
MAX_MAX_VALID_S: Final = 3600
"""Plan 6.10: ``arming.max_valid_s`` default 3600, range 300..3600."""
MS_PER_S: Final = 1000
MS_PER_MIN: Final = 60_000
REF_TEXT_MAX: Final = 80
"""Engineering bound, no document id: the longest discussion reference kept."""

_ARM_ID: Final = re.compile(f"{ARM_ID_PREFIX}[{CROCKFORD_ALPHABET}]{{{CONTENT_ID_CHARS}}}")
_DISCUSSION_REF: Final = re.compile(r"[a-z][a-z0-9]{1,7}_[0-9A-Za-z_]{1,64}")
"""A brain journal reference such as ``epi_...`` (the discussion that decided the sheet)."""


class ScopeKind(StrEnum):
    """What an entry covers (plan 6.6b); SYMBOL is the most specific."""

    GLOBAL = "GLOBAL"
    FAMILY = "FAMILY"
    CLUSTER = "CLUSTER"
    SYMBOL = "SYMBOL"


SCOPE_SPECIFICITY: Final = MappingProxyType(
    {ScopeKind.SYMBOL: 0, ScopeKind.CLUSTER: 1, ScopeKind.FAMILY: 2, ScopeKind.GLOBAL: 3}
)
"""Plan 6.6b: SYMBOL beats CLUSTER, which beats FAMILY, which beats GLOBAL (0 is the strongest)."""


class ArmState(StrEnum):
    """ARMED allows entries of the lineage in scope; DISARMED forbids them."""

    ARMED = "ARMED"
    DISARMED = "DISARMED"


class ArmSides(StrEnum):
    """The sides an entry covers."""

    LONG = "LONG"
    SHORT = "SHORT"
    BOTH = "BOTH"

    def covers(self, side: PositionDirection) -> bool:
        """True when this entry covers ``side`` (BOTH covers LONG and SHORT, never FLAT)."""
        if side is PositionDirection.FLAT:
            return False
        return self is ArmSides.BOTH or self.value == side.value


class RationaleCode(StrEnum):
    """Plan 6.10: why the brains armed or disarmed (closed; free text never changes a field)."""

    REGIME_FIT = "REGIME_FIT"
    LIQUIDITY_OK = "LIQUIDITY_OK"
    BTC_CALM = "BTC_CALM"
    EVIDENCE_WEAK = "EVIDENCE_WEAK"
    NEWS_RISK = "NEWS_RISK"
    FUNDING_ABNORMAL = "FUNDING_ABNORMAL"
    OTHER = "OTHER"


class ExclusionReason(StrEnum):
    """Plan 4.2: why a symbol is excluded from every arming."""

    NEWS = "NEWS"
    MANIPULATION_SUSPECTED = "MANIPULATION_SUSPECTED"
    DELISTING = "DELISTING"
    ABNORMAL_FUNDING = "ABNORMAL_FUNDING"
    OTHER_EVIDENCE = "OTHER_EVIDENCE"


class CoverageMiss(StrEnum):
    """Why ``coverage`` gives no authority (each becomes the evaluator's ``G9_<reason>``)."""

    UNKNOWN_LINEAGE = "UNKNOWN_LINEAGE"
    EXCLUDED = "EXCLUDED"
    DISARMED = "DISARMED"
    DISARM_ALL = "DISARM_ALL"
    NOT_ARMED = "NOT_ARMED"


class ArmingFaultCode(StrEnum):
    """Why a sheet record is refused."""

    UNKNOWN_FIELD = "UNKNOWN_FIELD"
    MISSING_FIELD = "MISSING_FIELD"
    WRONG_TYPE = "WRONG_TYPE"
    OUTSIDE_ENUM = "OUTSIDE_ENUM"
    ARM_ID = "ARM_ID"
    DISCUSSION_REF = "DISCUSSION_REF"
    LINEAGE_ID = "LINEAGE_ID"
    SCOPE_VALUE = "SCOPE_VALUE"
    SIZE_FACTOR = "SIZE_FACTOR"
    VALID_MINUTES = "VALID_MINUTES"
    SYMBOL = "SYMBOL"
    TOO_MANY_ENTRIES = "TOO_MANY_ENTRIES"
    TOO_MANY_EXCLUDED = "TOO_MANY_EXCLUDED"
    DUPLICATE_ENTRY = "DUPLICATE_ENTRY"
    DUPLICATE_EXCLUSION = "DUPLICATE_EXCLUSION"
    DECIDED_AT = "DECIDED_AT"


@dataclass(frozen=True, slots=True)
class ArmingFault:
    """One refusal of a sheet record and the path it concerns (``entries[2].size_factor``)."""

    code: ArmingFaultCode
    where: str


@dataclass(frozen=True, slots=True)
class ArmingRefusal:
    """A sheet record that is refused, with every fault found."""

    faults: tuple[ArmingFault, ...]

    @property
    def codes(self) -> frozenset[ArmingFaultCode]:
        """The fault codes, for a quick membership test."""
        return frozenset(fault.code for fault in self.faults)


@dataclass(frozen=True, slots=True)
class ArmingParams:
    """``arming.max_valid_s``: the longest validity of any entry (plain until OP10 binds it).

    Raises:
        ValueError: outside 300..3600 s.
    """

    max_valid_s: int = DEFAULT_MAX_VALID_S

    def __post_init__(self) -> None:
        value: object = self.max_valid_s
        if type(value) is not int or not MIN_MAX_VALID_S <= self.max_valid_s <= MAX_MAX_VALID_S:
            raise ValueError("arming.max_valid_s is an integer in 300..3600")

    @property
    def max_valid_ms(self) -> int:
        """The same in milliseconds."""
        return self.max_valid_s * MS_PER_S


def _is_arm_id(text: str) -> bool:
    return _ARM_ID.fullmatch(text) is not None


def _is_discussion_ref(text: str) -> bool:
    return len(text) <= REF_TEXT_MAX and _DISCUSSION_REF.fullmatch(text) is not None


def _scope_value_ok(kind: ScopeKind, value: str) -> bool:
    if kind is ScopeKind.GLOBAL:
        return value == GLOBAL_SCOPE_VALUE
    if kind is ScopeKind.SYMBOL:
        return is_reference_symbol(value)
    return is_state_token(value)


@dataclass(frozen=True, slots=True)
class ArmingEntry:
    """One row of a sheet (plan 6.6b).

    Raises:
        ValueError: a field outside what plan 6.10 allows (a factor off the four, a validity off
            5..60, a malformed lineage or scope value).
    """

    lineage_id: str
    scope_kind: ScopeKind
    scope_value: str
    state: ArmState
    sides: ArmSides
    size_factor: Decimal
    valid_minutes: int
    rationale_code: RationaleCode

    def __post_init__(self) -> None:
        minutes: object = self.valid_minutes
        checks = (
            is_lineage_id(self.lineage_id),
            _scope_value_ok(self.scope_kind, self.scope_value),
            self.size_factor in SIZE_FACTORS,
            type(minutes) is int and MIN_VALID_MINUTES <= self.valid_minutes <= MAX_VALID_MINUTES,
        )
        if not all(checks):
            raise ValueError("an arming entry is outside plan 6.10")

    def matches(self, lineage_id: str, symbol: str, family: str, cluster: str) -> bool:
        """True when this entry is about ``lineage_id`` and its scope contains ``symbol``."""
        if self.lineage_id != lineage_id:
            return False
        scope_of = {
            ScopeKind.GLOBAL: GLOBAL_SCOPE_VALUE,
            ScopeKind.FAMILY: family,
            ScopeKind.CLUSTER: cluster,
            ScopeKind.SYMBOL: symbol,
        }
        return self.scope_value == scope_of[self.scope_kind]


@dataclass(frozen=True, slots=True)
class ExcludedSymbol:
    """A symbol no arming covers while the sheet is in force, and why."""

    symbol: str
    reason: ExclusionReason

    def __post_init__(self) -> None:
        if not is_reference_symbol(self.symbol):
            raise ValueError("an excluded symbol is a reference symbol")


@dataclass(frozen=True, slots=True)
class ArmingSheet:
    """One arming decision of the brains as core ingested it (plan 6.6b).

    Raises:
        ValueError: a malformed id, a time below zero, too many rows or a duplicate key.
    """

    arm_id: str
    decided_at_exch_ms: int
    discussion_ref: str
    entries: tuple[ArmingEntry, ...]
    excluded: tuple[ExcludedSymbol, ...]
    disarm_all: bool

    def __post_init__(self) -> None:
        decided: object = self.decided_at_exch_ms
        keys = [(e.lineage_id, e.scope_kind, e.scope_value) for e in self.entries]
        symbols = [row.symbol for row in self.excluded]
        checks = (
            _is_arm_id(self.arm_id),
            type(decided) is int and self.decided_at_exch_ms >= 0,
            _is_discussion_ref(self.discussion_ref),
            len(self.entries) <= MAX_SHEET_ENTRIES and len(set(keys)) == len(keys),
            len(self.excluded) <= MAX_SHEET_EXCLUDED and len(set(symbols)) == len(symbols),
            type(self.disarm_all) is bool,
        )
        if not all(checks):
            raise ValueError("an arming sheet is outside plan 6.6b")


@dataclass(frozen=True, slots=True)
class Authority:
    """What covers an entry (plan 6.6b): these become the P4 authority fields of the intent."""

    arm_id: str
    valid_until_ms: int
    scope_kind: ScopeKind
    scope_value: str
    size_factor: Decimal


@dataclass(frozen=True, slots=True)
class NotCovered:
    """No arming covers the entry, and why."""

    reason: CoverageMiss


def coverage(  # noqa: PLR0913 - the plan's signature: lineage, symbol, side, now and the scope facts
    sheets: Sequence[ArmingSheet],
    *,
    catalogue: Collection[str],
    lineage_id: str,
    symbol: str,
    side: PositionDirection,
    now_exch_ms: int,
    family: str,
    cluster: str,
    params: ArmingParams,
) -> Authority | NotCovered:
    """The authority that covers an entry of ``lineage_id`` on ``symbol`` and ``side`` now."""
    if lineage_id not in catalogue:
        return NotCovered(CoverageMiss.UNKNOWN_LINEAGE)
    live = sorted(
        (sheet for sheet in sheets if sheet.decided_at_exch_ms <= now_exch_ms),
        key=lambda sheet: (sheet.decided_at_exch_ms, sheet.arm_id),
    )
    for sheet in live:
        recent = now_exch_ms - sheet.decided_at_exch_ms < params.max_valid_ms
        if recent and any(row.symbol == symbol for row in sheet.excluded):
            return NotCovered(CoverageMiss.EXCLUDED)
    newest: dict[tuple[str, ScopeKind, str], tuple[ArmingSheet, ArmingEntry]] = {}
    for sheet in live:
        for entry in sheet.entries:
            newest[entry.lineage_id, entry.scope_kind, entry.scope_value] = (sheet, entry)
    armed: list[tuple[int, str, ScopeKind, str, Decimal, int]] = []
    for key in sorted(newest):
        sheet, entry = newest[key]
        if not (entry.matches(lineage_id, symbol, family, cluster) and entry.sides.covers(side)):
            continue
        if entry.state is ArmState.DISARMED:
            return NotCovered(CoverageMiss.DISARMED)
        valid_ms = min(entry.valid_minutes * MS_PER_MIN, params.max_valid_ms)
        until = sheet.decided_at_exch_ms + valid_ms
        if now_exch_ms >= until:
            continue
        if any(
            later.disarm_all and later.decided_at_exch_ms >= sheet.decided_at_exch_ms
            for later in live
        ):
            return NotCovered(CoverageMiss.DISARM_ALL)
        rank = SCOPE_SPECIFICITY[entry.scope_kind]
        armed.append(
            (rank, sheet.arm_id, entry.scope_kind, entry.scope_value, entry.size_factor, until)
        )
    if not armed:
        return NotCovered(CoverageMiss.NOT_ARMED)
    best = min(armed, key=lambda row: (row[0], row[1]))
    return Authority(
        arm_id=best[1],
        valid_until_ms=min(row[5] for row in armed),
        scope_kind=best[2],
        scope_value=best[3],
        size_factor=min(row[4] for row in armed),
    )


# ---------------------------------------------------------------------------------------------
# Records
# ---------------------------------------------------------------------------------------------

SHEET_KEYS: Final = (
    "arm_id",
    "decided_at_exch_ms",
    "discussion_ref",
    "entries",
    "excluded",
    "disarm_all",
)
ENTRY_KEYS: Final = (
    "lineage_id",
    "scope_kind",
    "scope_value",
    "state",
    "sides",
    "size_factor",
    "valid_minutes",
    "rationale_code",
)
EXCLUDED_KEYS: Final = ("symbol", "reason")


class _Fields:
    """Reads the fields of one record and collects its faults."""

    def __init__(self, record: Mapping[str, object], where: str) -> None:
        self.record = record
        self.where = where
        self.faults: list[ArmingFault] = []

    def at(self, key: str) -> str:
        return f"{self.where}.{key}" if self.where else key

    def fault(self, code: ArmingFaultCode, key: str) -> None:
        self.faults.append(ArmingFault(code, self.at(key)))

    def keys(self, expected: Sequence[str]) -> bool:
        present = set(self.record)
        for key in sorted(present - set(expected)):
            self.fault(ArmingFaultCode.UNKNOWN_FIELD, key)
        for key in expected:
            if key not in present:
                self.fault(ArmingFaultCode.MISSING_FIELD, key)
        return not self.faults

    def text(self, key: str) -> str | None:
        """The text at ``key``; None (with a WRONG_TYPE fault) when it is not a string."""
        value = self.record[key]
        if not isinstance(value, str):
            self.fault(ArmingFaultCode.WRONG_TYPE, key)
            return None
        return value

    def checked(self, key: str, holds: Callable[[str], bool], code: ArmingFaultCode) -> str:
        """The text at ``key``, with ``code`` recorded when it fails ``holds`` (the empty string
        included: it is checked like any other value, never skipped)."""
        value = self.text(key)
        if value is None:
            return ""
        if not holds(value):
            self.fault(code, key)
        return value

    def member[E: StrEnum](self, key: str, enum: type[E]) -> E | None:
        value = self.record[key]
        if not isinstance(value, str):
            self.fault(ArmingFaultCode.WRONG_TYPE, key)
            return None
        try:
            return enum(value)
        except ValueError:
            self.fault(ArmingFaultCode.OUTSIDE_ENUM, key)
            return None


def _mapping(value: object) -> Mapping[str, object] | None:
    if isinstance(value, Mapping) and all(isinstance(key, str) for key in value):
        return value
    return None


def _entry_of(record: object, where: str) -> ArmingEntry | list[ArmingFault]:
    mapping = _mapping(record)
    if mapping is None:
        return [ArmingFault(ArmingFaultCode.WRONG_TYPE, where)]
    fields = _Fields(mapping, where)
    if not fields.keys(ENTRY_KEYS):
        return fields.faults
    lineage = fields.checked("lineage_id", is_lineage_id, ArmingFaultCode.LINEAGE_ID)
    scope_kind = fields.member("scope_kind", ScopeKind)
    scope_value = fields.text("scope_value")
    if (
        scope_kind is not None
        and scope_value is not None
        and not _scope_value_ok(scope_kind, scope_value)
    ):
        fields.fault(ArmingFaultCode.SCOPE_VALUE, "scope_value")
    state = fields.member("state", ArmState)
    sides = fields.member("sides", ArmSides)
    rationale = fields.member("rationale_code", RationaleCode)
    factor = mapping["size_factor"]
    if not isinstance(factor, str) or factor not in SIZE_FACTOR_TEXTS:
        fields.fault(ArmingFaultCode.SIZE_FACTOR, "size_factor")
    minutes = mapping["valid_minutes"]
    if type(minutes) is not int or not MIN_VALID_MINUTES <= minutes <= MAX_VALID_MINUTES:
        fields.fault(ArmingFaultCode.VALID_MINUTES, "valid_minutes")
    if (
        fields.faults
        or scope_kind is None
        or scope_value is None
        or state is None
        or sides is None
        or rationale is None
    ):
        return fields.faults
    return ArmingEntry(
        lineage_id=lineage,
        scope_kind=scope_kind,
        scope_value=scope_value,
        state=state,
        sides=sides,
        size_factor=Decimal(str(factor)),
        valid_minutes=int(str(minutes)),
        rationale_code=rationale,
    )


def _excluded_of(record: object, where: str) -> ExcludedSymbol | list[ArmingFault]:
    mapping = _mapping(record)
    if mapping is None:
        return [ArmingFault(ArmingFaultCode.WRONG_TYPE, where)]
    fields = _Fields(mapping, where)
    if not fields.keys(EXCLUDED_KEYS):
        return fields.faults
    symbol = fields.checked("symbol", is_reference_symbol, ArmingFaultCode.SYMBOL)
    reason = fields.member("reason", ExclusionReason)
    if fields.faults or reason is None:
        return fields.faults
    return ExcludedSymbol(symbol, reason)


def _rows_of[R](
    value: object,
    read: Callable[[object, str], R | list[ArmingFault]],
    where: str,
    limit: tuple[int, ArmingFaultCode],
) -> tuple[list[R], list[ArmingFault]]:
    if not isinstance(value, list | tuple):
        return [], [ArmingFault(ArmingFaultCode.WRONG_TYPE, where)]
    faults: list[ArmingFault] = []
    if len(value) > limit[0]:
        faults.append(ArmingFault(limit[1], where))
    rows: list[R] = []
    for index, item in enumerate(value):
        parsed = read(item, f"{where}[{index}]")
        if isinstance(parsed, list):
            faults += parsed
        else:
            rows.append(parsed)
    return rows, faults


def _duplicate_faults(
    entries: Sequence[ArmingEntry], excluded: Sequence[ExcludedSymbol]
) -> list[ArmingFault]:
    faults: list[ArmingFault] = []
    seen: set[tuple[str, ScopeKind, str]] = set()
    for index, entry in enumerate(entries):
        key = (entry.lineage_id, entry.scope_kind, entry.scope_value)
        if key in seen:
            faults.append(ArmingFault(ArmingFaultCode.DUPLICATE_ENTRY, f"entries[{index}]"))
        seen.add(key)
    symbols: set[str] = set()
    for index, row in enumerate(excluded):
        if row.symbol in symbols:
            faults.append(ArmingFault(ArmingFaultCode.DUPLICATE_EXCLUSION, f"excluded[{index}]"))
        symbols.add(row.symbol)
    return faults


def arming_sheet_of(record: object) -> ArmingSheet | ArmingRefusal:
    """The sheet a record describes, or every fault found (plan 6.10's refusal corpus)."""
    mapping = _mapping(record)
    if mapping is None:
        return ArmingRefusal((ArmingFault(ArmingFaultCode.WRONG_TYPE, "sheet"),))
    fields = _Fields(mapping, "")
    if not fields.keys(SHEET_KEYS):
        return ArmingRefusal(tuple(fields.faults))
    arm_id = fields.checked("arm_id", _is_arm_id, ArmingFaultCode.ARM_ID)
    discussion = fields.checked(
        "discussion_ref", _is_discussion_ref, ArmingFaultCode.DISCUSSION_REF
    )
    decided = mapping["decided_at_exch_ms"]
    if type(decided) is not int or decided < 0:
        fields.fault(ArmingFaultCode.DECIDED_AT, "decided_at_exch_ms")
    disarm_all = mapping["disarm_all"]
    if type(disarm_all) is not bool:
        fields.fault(ArmingFaultCode.WRONG_TYPE, "disarm_all")
    entries, entry_faults = _rows_of(
        mapping["entries"],
        _entry_of,
        "entries",
        (MAX_SHEET_ENTRIES, ArmingFaultCode.TOO_MANY_ENTRIES),
    )
    excluded, excluded_faults = _rows_of(
        mapping["excluded"],
        _excluded_of,
        "excluded",
        (MAX_SHEET_EXCLUDED, ArmingFaultCode.TOO_MANY_EXCLUDED),
    )
    faults = fields.faults + entry_faults + excluded_faults + _duplicate_faults(entries, excluded)
    if faults:
        return ArmingRefusal(tuple(faults))
    return ArmingSheet(
        arm_id=arm_id,
        decided_at_exch_ms=int(str(decided)),
        discussion_ref=discussion,
        entries=tuple(entries),
        excluded=tuple(excluded),
        disarm_all=disarm_all is True,
    )


def arming_record(sheet: ArmingSheet) -> dict[str, object]:
    """The record of ``sheet``; ``arming_sheet_of(arming_record(sheet)) == sheet``."""
    return {
        "arm_id": sheet.arm_id,
        "decided_at_exch_ms": sheet.decided_at_exch_ms,
        "discussion_ref": sheet.discussion_ref,
        "entries": [
            {
                "lineage_id": entry.lineage_id,
                "scope_kind": entry.scope_kind.value,
                "scope_value": entry.scope_value,
                "state": entry.state.value,
                "sides": entry.sides.value,
                "size_factor": _factor_text(entry.size_factor),
                "valid_minutes": entry.valid_minutes,
                "rationale_code": entry.rationale_code.value,
            }
            for entry in sheet.entries
        ],
        "excluded": [{"symbol": row.symbol, "reason": row.reason.value} for row in sheet.excluded],
        "disarm_all": sheet.disarm_all,
    }


def _factor_text(factor: Decimal) -> str:
    """The plan 6.10 text of a factor (``"1.0"`` for one)."""
    return next(text for text in SIZE_FACTOR_TEXTS if Decimal(text) == factor)
