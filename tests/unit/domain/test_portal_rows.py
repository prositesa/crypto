"""P17 FN0: the closed row contracts of the portal read verbs (trader_domain.portal_rows).

Every control is a function of the module under test: it runs once on the real
``trader_domain.portal_rows`` and once on an executed copy of the real source with one fault, and
the faulty copy must turn it RED (lesson 81). The rows come from the real L0 models.
"""

import dataclasses
import sys
from collections.abc import Callable
from decimal import Decimal
from itertools import count
from pathlib import Path
from types import ModuleType

import pytest

from trader_domain import portal_rows
from trader_domain.admin_wire import PORTAL_READ_VERBS, PortalReadReply, PortalVerb
from trader_domain.candles import Candle, CandleKind, CandleSource, Timeframe
from trader_domain.contract_family import ContractVenue
from trader_domain.guard_view import (
    ProtectionState,
    ProtectionView,
    ProtectiveKind,
    ProtectiveLeg,
    RouterDownView,
)
from trader_domain.notify_model import SAFE_FIELDS, EventKind, sanitize_fields
from trader_domain.outage_model import BootClass, OutageRecord, OutageWindow
from trader_domain.portal_rows import Column
from trader_domain.release_model import (
    GATE_ORDER,
    ReleaseFacts,
    ReleaseProgress,
    ReleaseState,
    apply_gate,
    begin_activation,
)
from trader_domain.risk_intent import RiskBook
from trader_domain.venues import InstrumentKey
from trader_domain.wizard_model import WizardState

SOURCE_PATH = Path(portal_rows.__file__)
REAL = SOURCE_PATH.read_bytes().decode("utf-8")
RowT = tuple[tuple[str, object], ...]
Rows = tuple[RowT, ...]
Check = Callable[[ModuleType], None]
Mutant = Callable[..., ModuleType]

_serial = count()


@pytest.fixture
def mutant(monkeypatch: pytest.MonkeyPatch) -> Mutant:
    """Build an executed copy of the real portal_rows text with each (old, new) applied once."""

    def build(*changes: tuple[str, str]) -> ModuleType:
        source = REAL
        for old, new in changes:
            assert source.count(old) == 1, f"mutant anchor is not unique: {old!r}"
            source = source.replace(old, new)
        name = f"trader_domain.p17_portal_rows_mutant_{next(_serial)}"
        module = ModuleType(name)
        module.__file__ = str(SOURCE_PATH)
        monkeypatch.setitem(sys.modules, name, module)
        exec(compile(source, str(SOURCE_PATH), "exec"), module.__dict__)  # noqa: S102 - mutant
        return module

    return build


def _bites(check: Check, module: ModuleType) -> None:
    try:
        check(module)
    except AssertionError:
        return
    raise AssertionError(f"the mutant survived {check.__name__}")


# --- the real L0 models -------------------------------------------------------------------------

_BTC = InstrumentKey(ContractVenue.USD_M, "BTCUSDT")
_ETH = InstrumentKey(ContractVenue.USD_M, "ETHUSDT")


def _candle() -> Candle:
    return Candle(
        symbol="BTCUSDT",
        timeframe=Timeframe.M15,
        kind=CandleKind.TRADE,
        source=CandleSource.REST,
        open_time_ms=1_700_000_100_000 - 1_700_000_100_000 % 900_000,
        close_time_ms=1_700_000_100_000 - 1_700_000_100_000 % 900_000 + 899_999,
        open=Decimal("100.5"),
        high=Decimal(101),
        low=Decimal("99.25"),
        close=Decimal(100),
        volume=Decimal("12.5"),
        quote_volume=Decimal(1250),
        trades=42,
        taker_buy_volume=Decimal(6),
        taker_buy_quote_volume=Decimal(600),
        closed=True,
    )


def _outages() -> tuple[OutageRecord, ...]:
    window = OutageWindow(start_ms=1_000_000, end_ms=1_060_000)
    known = OutageRecord(
        boot_class=BootClass.HOST_REBOOT,
        window=window,
        nvme_wait_ms=2_000,
        container_start_ms=1_030_000,
        protected_ms=1_065_000,
        recovered_ms=1_070_000,
        gap_events=(),
        positions_before=(),
        positions_after=(),
    )
    unknown = OutageRecord(boot_class=BootClass.PROCESS_RESTART, window=window)
    return (known, unknown)


def _guard() -> RouterDownView:
    verified = ProtectionView(
        instrument=_BTC,
        mode=RiskBook.LIVE,
        state=ProtectionState.VERIFIED,
        as_of_ms=5_000,
        source_version="v1",
        size=Decimal("-0.5"),
        entry_price=Decimal(60000),
        mark_price=Decimal("60100.5"),
        liquidation_price=Decimal(70000),
        legs=(
            ProtectiveLeg(ProtectiveKind.STOP, "s-1", Decimal(61000), 4_000_000_000),
            ProtectiveLeg(ProtectiveKind.TRAILING, "t-1", None, 4_500_000_000),
        ),
    )
    missing = ProtectionView(
        instrument=_ETH,
        mode=RiskBook.LIVE,
        state=ProtectionState.MISSING,
        as_of_ms=5_000,
        source_version="v1",
        size=Decimal(2),
        entry_price=Decimal(3000),
        mark_price=Decimal(2990),
        liquidation_reason="not reported",
        legs=(ProtectiveLeg(ProtectiveKind.TAKE_PROFIT, "tp-1", Decimal(3300)),),
        reason="no stop order",
    )
    return RouterDownView(rows=(verified, missing), as_of_ms=5_000, source_version="v1")


def _releases() -> tuple[ReleaseProgress, ...]:
    facts = ReleaseFacts(
        live_authorized=True,
        update_hold=True,
        brain_release=False,
        brain_disarmed=False,
        halt_active=False,
        human_stop_active=False,
        order_in_flight=False,
        positions_verified=True,
        snapshot_complete=True,
        disk_free_gib=50,
        selfcheck_passed=True,
    )
    started = begin_activation(facts)
    passed = apply_gate(
        started, GATE_ORDER[0], passed=True, previous_schema_supported=True, crashes_in_10m=0
    )
    stuck = apply_gate(
        passed, GATE_ORDER[1], passed=False, previous_schema_supported=False, crashes_in_10m=0
    )
    assert stuck.state is ReleaseState.STUCK_SAFE
    return (started, passed, stuck)


def _notify_fields() -> dict[str, object]:
    return dict(
        sanitize_fields(
            {
                "event_id": "evt-1",
                "symbol": "BTCUSDT",
                "occurred_utc_ns": 1_700_000_000_000_000_000,
                "net_pnl": Decimal("-12.5"),
                "take_profit_prices": (Decimal(61000), Decimal("62000.5")),
                "disk_free_gib": Decimal(8),
            },
            include_amounts=True,
        )
    )


def real_rows(module: ModuleType) -> dict[PortalVerb, Rows]:
    """Rows of every contract verb, built with the module's own builders from real models."""
    settings = (
        ("key", "ui.locale"),
        ("key_class", "H"),
        ("value_json", '"ar"'),
        ("source", "default"),
        ("range", "ar | en"),
        ("label", "language"),
        ("version", 3),
        ("ts_utc_ns", 1_700_000_000_000_000_000),
    )
    return {
        PortalVerb.MARKET_CANDLES: (module.candle_row(_candle()),),
        PortalVerb.OUTAGE_LIST: tuple(module.outage_row(r) for r in _outages()),
        PortalVerb.GUARD_STATUS: module.guard_rows(_guard()),
        PortalVerb.RELEASE_STATUS: tuple(module.release_row(p) for p in _releases()),
        PortalVerb.WIZARD_STATUS: (module.wizard_row(WizardState()),),
        PortalVerb.NOTIFY_LIST: (
            module.notify_row(EventKind.LARGE_LOSS, _notify_fields()),
            module.notify_row(EventKind.DISK_LOW, {}),
        ),
        PortalVerb.SETTINGS_VIEW: (settings,),
    }


def _refused(module: ModuleType, verb: object, rows: object) -> bool:
    try:
        module.validate_rows(verb, rows)
    except module.PortalRowError:
        return True
    return False


def _columns(module: ModuleType, verb: PortalVerb, row: RowT) -> tuple[Column, ...]:
    contract = module.PORTAL_ROW_CONTRACTS[verb]
    tag = "" if contract.discriminator is None else dict(row)[contract.discriminator]
    columns: tuple[Column, ...] = contract.shapes[tag]
    return columns


def _replace(row: RowT, name: str, value: object) -> RowT:
    return tuple((n, value if n == name else v) for n, v in row)


def _cases(module: ModuleType) -> list[tuple[PortalVerb, RowT, Column]]:
    """(verb, row, column) for every column a real row carries with a value."""
    return [
        (verb, row, column)
        for verb, rows in real_rows(module).items()
        for row in rows
        for column in _columns(module, verb, row)
        if dict(row).get(column.name) is not None
    ]


# --- the checks: each takes the module under test -----------------------------------------------


def check_sets_partition_the_read_verbs(module: ModuleType) -> None:
    contracts = set(module.PORTAL_ROW_CONTRACTS)
    deferred = set(module.PORTAL_ROWS_DEFERRED)
    assert not contracts & deferred
    assert contracts | deferred == set(PORTAL_READ_VERBS)
    assert set(module.PORTAL_ROWS_DEFERRED.values()) <= {"FN1", "FN13", "FN21", "FN28"}


def check_real_rows_accepted(module: ModuleType) -> None:
    for verb, rows in real_rows(module).items():
        assert not _refused(module, verb, rows), verb
        reply = PortalReadReply.model_validate(
            {"v": 1, "request_id": "r1", "verb": verb.value, "as_of_utc_ns": 1, "rows": rows}
        )
        try:
            module.validate_reply(reply)
        except module.PortalRowError as error:
            raise AssertionError(verb) from error


def check_missing_required_refused(module: ModuleType) -> None:
    tested = 0
    for verb, row, column in _cases(module):
        if not column.required:
            continue
        absent = tuple(pair for pair in row if pair[0] != column.name)
        assert _refused(module, verb, (absent,)), (verb, column.name)
        assert _refused(module, verb, (_replace(row, column.name, None),)), (verb, column.name)
        tested += 1
    assert tested


def check_optional_absent_accepted(module: ModuleType) -> None:
    tested = 0
    for verb, row, column in _cases(module):
        if column.required:
            continue
        absent = tuple(pair for pair in row if pair[0] != column.name)
        assert not _refused(module, verb, (absent,)), (verb, column.name)
        assert not _refused(module, verb, (_replace(row, column.name, None),)), (verb, column.name)
        tested += 1
    assert tested


def check_extra_field_refused(module: ModuleType) -> None:
    for verb, rows in real_rows(module).items():
        for row in rows:
            assert _refused(module, verb, ((*row, ("zz_extra", "x")),)), verb


def check_duplicate_field_refused(module: ModuleType) -> None:
    for verb, rows in real_rows(module).items():
        for row in rows:
            assert _refused(module, verb, ((*row, row[-1]),)), verb


_WRONG_TYPE = {
    "TEXT": 7,
    "ENUM": 7,
    "DECIMAL": 7,
    "DECIMAL_LIST": 7,
    "INTEGER": True,
    "BOOL": 1,
    "SYMBOL": 7,
    "INSTRUMENT": 7,
    "JSON": 7,
}


def check_wrong_type_refused(module: ModuleType) -> None:
    kinds = set()
    for verb, row, column in _cases(module):
        bad = _WRONG_TYPE[column.kind.value]
        assert _refused(module, verb, (_replace(row, column.name, bad),)), (verb, column.name)
        assert _refused(module, verb, (_replace(row, column.name, "zz bad"),)) or (
            column.kind.value == "TEXT" and column.pattern is None
        ), (verb, column.name)
        kinds.add(column.kind.value)
    assert kinds == set(_WRONG_TYPE)


def check_float_refused(module: ModuleType) -> None:
    tested = 0
    for verb, row, column in _cases(module):
        value = dict(row).get(column.name)
        if column.kind.value != "DECIMAL" or type(value) is not str:
            continue
        assert _refused(module, verb, (_replace(row, column.name, float(value)),)), column.name
        tested += 1
    assert tested


def check_noncanonical_decimal_refused(module: ModuleType) -> None:
    verb = PortalVerb.MARKET_CANDLES
    (row,) = real_rows(module)[verb]
    for bad in ("100.50", "1e2", "+100", "-0", "0100", "NaN"):
        assert _refused(module, verb, (_replace(row, "close", bad),)), bad
    notify = PortalVerb.NOTIFY_LIST
    loss = real_rows(module)[notify][0]
    assert _refused(module, notify, (_replace(loss, "take_profit_prices", "61000,1.10"),))


def check_sign_refused(module: ModuleType) -> None:
    verb = PortalVerb.MARKET_CANDLES
    (row,) = real_rows(module)[verb]
    assert _refused(module, verb, (_replace(row, "volume", "-1"),))
    guard = PortalVerb.GUARD_STATUS
    position = real_rows(module)[guard][0]
    assert _refused(module, guard, (_replace(position, "entry_price", "0"),))


def check_integer_range_refused(module: ModuleType) -> None:
    verb = PortalVerb.MARKET_CANDLES
    (row,) = real_rows(module)[verb]
    assert _refused(module, verb, (_replace(row, "closed", 2),))
    assert _refused(module, verb, (_replace(row, "trades", -1),))
    release = PortalVerb.RELEASE_STATUS
    first = real_rows(module)[release][0]
    assert _refused(module, release, (_replace(first, "history_passed", len(GATE_ORDER) + 1),))


def check_guard_row_kind_closed(module: ModuleType) -> None:
    verb = PortalVerb.GUARD_STATUS
    position, leg = real_rows(module)[verb][:2]
    assert _refused(module, verb, (_replace(position, "row", "summary"),))
    assert _refused(module, verb, (_replace(position, "row", "leg"),))
    assert _refused(module, verb, (_replace(leg, "row", "position"),))


def check_notify_rule_bound(module: ModuleType) -> None:
    verb = PortalVerb.NOTIFY_LIST
    loss = real_rows(module)[verb][0]
    assert _refused(module, verb, (_replace(loss, "urgency", "URGENT"),))
    assert _refused(module, verb, (_replace(loss, "template_id", "notify.disk_low.ar"),))


def check_deferred_and_non_read_refused(module: ModuleType) -> None:
    for verb in module.PORTAL_ROWS_DEFERRED:
        assert _refused(module, verb, ((("status", "UNKNOWN"),),)), verb
    assert _refused(module, PortalVerb.MARKET_WATCH, ())
    assert _refused(module, "market.candles", ())
    assert _refused(module, PortalVerb.MARKET_CANDLES, [])


CHECKS: tuple[Check, ...] = (
    check_sets_partition_the_read_verbs,
    check_real_rows_accepted,
    check_missing_required_refused,
    check_optional_absent_accepted,
    check_extra_field_refused,
    check_duplicate_field_refused,
    check_wrong_type_refused,
    check_float_refused,
    check_noncanonical_decimal_refused,
    check_sign_refused,
    check_integer_range_refused,
    check_guard_row_kind_closed,
    check_notify_rule_bound,
    check_deferred_and_non_read_refused,
)


@pytest.mark.parametrize("check", CHECKS, ids=lambda c: c.__name__)
def test_the_real_module_passes(check: Check) -> None:
    check(portal_rows)


def test_an_unchanged_copy_of_the_source_passes_every_check(mutant: Mutant) -> None:
    """The positive control of the mutant rig: an executed copy with no fault is GREEN."""
    copy = mutant()
    assert copy is not portal_rows
    for check in CHECKS:
        check(copy)


CLOSED_FLAG = '_integer("closed", IntegerUnit.FLAG, maximum=1)'
DEFERRED_REFUSAL = (
    '        raise PortalRowError(f"{verb.value}: its row contract is deferred to {deferred}")\n'
)
SHAPE_FALLBACK = (
    (
        "        raise PortalRowError("
        'f"{verb.value}: the row kind {contract.discriminator} is unknown")\n'
    ),
    "        return contract.shapes[_GUARD_POSITION]\n",
)
POSITION_TAG_WIDENED = (
    '            _enum("row", (_GUARD_POSITION,)),\n',
    '            _enum("row", (_GUARD_POSITION, "summary")),\n',
)

SINGLE_FAULTS: tuple[tuple[str, Check, tuple[tuple[str, str], ...]], ...] = (
    (
        "a read verb is in neither set",
        check_sets_partition_the_read_verbs,
        (('        PortalVerb.DRILLS_STATUS: "FN28",\n', ""),),
    ),
    (
        "a real closed candle is refused",
        check_real_rows_accepted,
        ((CLOSED_FLAG, CLOSED_FLAG.replace("maximum=1", "maximum=0")),),
    ),
    (
        "a required field may be missing",
        check_missing_required_refused,
        (("            if column.required:\n", "            if False:\n"),),
    ),
    (
        "an optional field is required",
        check_optional_absent_accepted,
        (("            if column.required:\n", "            if True:\n"),),
    ),
    (
        "an extra field is admitted",
        check_extra_field_refused,
        (("    if extra:\n", "    if False:\n"),),
    ),
    (
        "a field may occur twice",
        check_duplicate_field_refused,
        (("        if name in fields:\n", "        if False:\n"),),
    ),
    (
        "a bool is read as an integer",
        check_wrong_type_refused,
        (("    if type(value) is not int:\n", "    if not isinstance(value, int):\n"),),
    ),
    (
        "a float is read as a Decimal",
        check_float_refused,
        (
            (
                "def _decimal_fault(value: object, sign: Sign) -> str | None:\n",
                (
                    "def _decimal_fault(value: object, sign: Sign) -> str | None:\n"
                    "    if type(value) is float:\n        return None\n"
                ),
            ),
        ),
    ),
    (
        "a non-canonical Decimal text is admitted",
        check_noncanonical_decimal_refused,
        (("    if decimal_text(number) != value:\n", "    if False:\n"),),
    ),
    (
        "a negative volume is admitted",
        check_sign_refused,
        (("    if sign is Sign.NON_NEGATIVE and number < 0:\n", "    if False:\n"),),
    ),
    (
        "an integer range is not checked",
        check_integer_range_refused,
        (("    if not column.minimum <= value <= column.maximum:\n", "    if False:\n"),),
    ),
    (
        "an unknown guard row kind falls back to a shape",
        check_guard_row_kind_closed,
        (SHAPE_FALLBACK, POSITION_TAG_WIDENED),
    ),
    (
        "notify urgency is not bound to the event",
        check_notify_rule_bound,
        (("            row_check=_notify_rule,\n", ""),),
    ),
    (
        "a deferred verb is admitted",
        check_deferred_and_non_read_refused,
        ((DEFERRED_REFUSAL, "        return\n"),),
    ),
)


@pytest.mark.parametrize(
    ("check", "changes"),
    [(check, changes) for _name, check, changes in SINGLE_FAULTS],
    ids=[name for name, _check, _changes in SINGLE_FAULTS],
)
def test_a_fault_turns_its_control_red(
    mutant: Mutant, check: Check, changes: tuple[tuple[str, str], ...]
) -> None:
    check(portal_rows)
    _bites(check, mutant(*changes))


def test_every_check_has_a_fault() -> None:
    assert {check for _name, check, _changes in SINGLE_FAULTS} == set(CHECKS)


def test_overlapping_guards_each_hold_alone(mutant: Mutant) -> None:
    """Lesson 46: an unknown guard row kind meets two guards, the shape selection and the
    position shape's own ``row`` member set. Either alone still refuses it; only the combined
    mutant in SINGLE_FAULTS admits it."""
    check_guard_row_kind_closed(mutant(SHAPE_FALLBACK))
    check_guard_row_kind_closed(mutant(POSITION_TAG_WIDENED))
    _bites(check_guard_row_kind_closed, mutant(SHAPE_FALLBACK, POSITION_TAG_WIDENED))


# --- the contracts are derived from their sources -------------------------------------------------


def _names(verb: PortalVerb, shape: str = "") -> set[str]:
    return {c.name for c in portal_rows.PORTAL_ROW_CONTRACTS[verb].shapes[shape]}


def test_the_candle_contract_is_the_candle_record() -> None:
    assert _names(PortalVerb.MARKET_CANDLES) == set(_candle().to_record())


def test_the_wizard_contract_is_every_wizard_field() -> None:
    assert _names(PortalVerb.WIZARD_STATUS) == {f.name for f in dataclasses.fields(WizardState)}


def test_the_release_contract_covers_every_progress_field() -> None:
    fields = {f.name for f in dataclasses.fields(ReleaseProgress)}
    renamed = {"history": "history_passed", "rollback_history": "rollback_passed"}
    expected = {renamed.get(name, name) for name in fields} | {"lva_kept", "resume_path"}
    assert _names(PortalVerb.RELEASE_STATUS) == expected


def test_the_outage_contract_covers_every_record_field() -> None:
    names = _names(PortalVerb.OUTAGE_LIST)
    for field in dataclasses.fields(OutageRecord):
        if field.name == "window":
            assert {"window_start_ms", "window_end_ms", "precision_s"} <= names
        elif field.name in {"gap_events", "positions_before", "positions_after"}:
            assert f"{field.name.removesuffix('s')}_count" in names or (
                f"{field.name}_count" in names
            ), field.name
        else:
            assert field.name in names, field.name


def test_the_guard_contract_covers_the_protection_models() -> None:
    position = _names(PortalVerb.GUARD_STATUS, "position")
    view_fields = {f.name for f in dataclasses.fields(ProtectionView)} - {"legs"}
    assert view_fields <= position
    leg = _names(PortalVerb.GUARD_STATUS, "leg")
    assert {f.name for f in dataclasses.fields(ProtectiveLeg)} <= leg


def test_the_notify_contract_is_the_rule_and_every_safe_field() -> None:
    assert _names(PortalVerb.NOTIFY_LIST) == SAFE_FIELDS | {"event", "urgency", "template_id"}
    for column in portal_rows.PORTAL_ROW_CONTRACTS[PortalVerb.NOTIFY_LIST].shapes[""]:
        assert column.required == (column.name in {"event", "urgency", "template_id"})


def test_the_amount_off_notify_row_drops_money() -> None:
    fields = sanitize_fields({"net_pnl": Decimal(1), "symbol": "BTCUSDT"}, include_amounts=False)
    row = portal_rows.notify_row(EventKind.LARGE_PROFIT, fields)
    assert "net_pnl" not in dict(row)
    portal_rows.validate_rows(PortalVerb.NOTIFY_LIST, (row,))


def test_every_column_kind_has_one_checker() -> None:
    assert set(portal_rows._FAULTS) == set(portal_rows.ColumnKind)
