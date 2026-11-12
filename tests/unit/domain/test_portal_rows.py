"""P17 FN0: the closed row contracts of the portal read verbs (trader_domain.portal_rows).

Every control is a function of the module under test: it runs once on the real
``trader_domain.portal_rows`` and once on a loaded copy of the real source with one fault, and the
faulty copy must turn it RED (lesson 81). The copy is written under the test's own temporary
directory and loaded through importlib. The rows come from the real L0 models, and the
settings.view rows from the real configuration loader: ``build_settings`` with no ``config`` row
(every class-H value at its registry default, ``Settings.version_of`` 0, no row time) and with real
stored ``ConfigRow``s (version from 1, the row's own time).
"""

import dataclasses
import functools
import importlib.util
import math
import sys
from collections.abc import Callable
from decimal import Decimal
from itertools import count
from pathlib import Path
from types import ModuleType, SimpleNamespace

import pytest
from pydantic import TypeAdapter, ValidationError

from tests.unit.config.support import row as config_row
from tests.unit.config.support import valid_bootstrap
from trader.config.errors import ConfigError
from trader.config.keys import default_registry
from trader.config.registry import AnyKey, DefaultKind, load_json_strict
from trader.config.rows import ConfigRow
from trader.config.settings import DEFAULT_VERSION, build_settings
from trader.config.vocab import KeyClass
from trader_domain import admin_wire, notify_model, portal_rows, venue_models
from trader_domain.admin_wire import (
    PORTAL_READ_VERBS,
    NotifyAckRequest,
    PortalReadReply,
    PortalVerb,
)
from trader_domain.candles import Candle, CandleKind, CandleSource, Timeframe
from trader_domain.contract_family import ContractVenue
from trader_domain.guard_view import (
    ProtectionState,
    ProtectionView,
    ProtectiveKind,
    ProtectiveLeg,
    RouterDownView,
)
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
from trader_domain.venue_models import VenueIncome, VenueScope
from trader_domain.venues import InstrumentKey, venue_of
from trader_domain.wizard_model import WizardState

SOURCE_PATH = Path(portal_rows.__file__)
REAL = SOURCE_PATH.read_bytes().decode("utf-8")
RowT = tuple[tuple[str, object], ...]
Rows = tuple[RowT, ...]
Check = Callable[[ModuleType], None]
Mutant = Callable[..., ModuleType]
Change = tuple[str, str]
Changes = tuple[Change, ...]

_serial = count()


@pytest.fixture
def mutant(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Mutant:
    """Load a copy of the real portal_rows text with each (old, new) applied exactly once.

    Each anchor is asserted to occur exactly once here, while the copy is built: before any check
    runs and outside every refusal catcher, so a drifted anchor fails the test instead of letting
    an unchanged copy pass for a fault (lesson 81).
    """

    def build(*changes: Change) -> ModuleType:
        source = REAL
        for old, new in changes:
            assert source.count(old) == 1, f"mutant anchor is not unique: {old!r}"
            assert old != new
            source = source.replace(old, new)
        stem = f"p17_portal_rows_mutant_{next(_serial)}"
        path = tmp_path / f"{stem}.py"
        path.write_text(source, encoding="utf-8")
        name = f"trader_domain.{stem}"
        spec = importlib.util.spec_from_file_location(name, path)
        assert spec is not None
        assert spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        monkeypatch.setitem(sys.modules, name, module)
        spec.loader.exec_module(module)
        return module

    return build


def _bites(check: Check, module: ModuleType) -> None:
    """The control fails on the faulty copy with an assertion, never with an unrelated error."""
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
    return RouterDownView(rows=(verified, missing), as_of_ms=6_000, source_version="v2")


def _empty_guard() -> RouterDownView:
    """A flat account: no open LIVE position, still a read with its own time and version."""
    return RouterDownView(rows=(), as_of_ms=7_000, source_version="v3")


def _releases() -> tuple[ReleaseProgress, ...]:
    """Real activations: started, one gate passed, STUCK_SAFE by the schema refusal, and the
    rollback path ROLLING_BACK to STUCK_SAFE, so ``rollback_failed_gate`` carries a value."""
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
    rolling = apply_gate(
        passed, GATE_ORDER[1], passed=False, previous_schema_supported=True, crashes_in_10m=0
    )
    assert rolling.state is ReleaseState.ROLLING_BACK
    parent = apply_gate(
        rolling, GATE_ORDER[0], passed=True, previous_schema_supported=True, crashes_in_10m=0
    )
    parent_failed = apply_gate(
        parent, GATE_ORDER[1], passed=False, previous_schema_supported=True, crashes_in_10m=0
    )
    assert parent_failed.state is ReleaseState.STUCK_SAFE
    assert parent_failed.rollback_failed_gate is GATE_ORDER[1]
    return (started, passed, stuck, rolling, parent, parent_failed)


def _incomes(book: RiskBook = RiskBook.LIVE) -> tuple[VenueIncome, ...]:
    """Real income records of ``book``: a funding fee on an instrument and an account transfer."""

    def scope(segment: ContractVenue) -> VenueScope:
        return VenueScope(book=book, venue_id=venue_of(segment), segment=segment)

    funding = VenueIncome(
        scope=scope(ContractVenue.USD_M),
        key=_BTC,
        transaction_id="5001",
        income_type="FUNDING_FEE",
        asset="USDT",
        amount=Decimal("-1.25"),
        event_time_ms=1_700_000_000_000,
    )
    transfer = VenueIncome(
        scope=scope(ContractVenue.COIN_M),
        key=None,
        transaction_id="5002",
        income_type="TRANSFER",
        asset="BTC",
        amount=Decimal("0.001"),
        event_time_ms=1_700_000_060_000,
    )
    return (funding, transfer)


FRACTION_RANGE = "(0, 1]"
"""``keys.fraction_key``'s domain (``Field(gt=0, le=1)``), shown as the range of its keys."""


def _settings_row(
    key: AnyKey, value_json: str, source: str, version: int, ts_utc_ns: int | None
) -> RowT:
    shown_range = (("range", FRACTION_RANGE),) if key.type_name == "float" else ()
    shown_ts = () if ts_utc_ns is None else (("ts_utc_ns", ts_utc_ns),)
    return (
        ("key", key.name),
        ("key_class", key.cls.value),
        ("value_json", value_json),
        ("source", source),
        *shown_range,
        ("label", key.name),
        ("version", version),
        *shown_ts,
    )


@functools.cache
def default_settings_rows() -> Rows:
    """One settings.view row per class-H key that has a value at the first start.

    ``build_settings`` with no ``config`` row is the first start: every value comes from the
    registry default, ``Settings.version_of`` reports ``DEFAULT_VERSION`` and no row exists, so
    there is no ``ts_utc_ns``. ``value_json`` is the registry adapter's text of the value in
    force. A key with no value (OPTIONAL_UNSET, nobody set it) has no row (module docstring).
    """
    registry = default_registry()
    settings = build_settings(valid_bootstrap(), ())
    rows: list[RowT] = []
    for key in registry.keys:
        if key.cls is not KeyClass.H:
            continue
        if key.name not in settings.values:
            assert key.default.kind is DefaultKind.OPTIONAL_UNSET, key.name
            continue
        value_json = registry.adapter(key).dump_json(settings.values[key.name]).decode("utf-8")
        rows.append(_settings_row(key, value_json, "default", settings.version_of(key), None))
    return tuple(rows)


@functools.cache
def stored_settings_rows() -> Rows:
    """settings.view rows of values in force from real stored ``config`` rows.

    The first float-typed class-H key gets two real ``ConfigRow``s (versions 1 and 2), the first
    class-H key of another type one, each holding its own default text, so the real loader
    accepts them and no other value changes. A view row shows the version in force
    (``Settings.version_of``) and that stored row's own ``value_json`` and ``ts_utc_ns``.
    """
    registry = default_registry()
    valued = [
        key
        for key in registry.keys
        if key.cls is KeyClass.H and key.default.kind is DefaultKind.VALUE
    ]
    chosen = (
        next(key for key in valued if key.type_name == "float"),
        next(key for key in valued if key.type_name != "float"),
    )
    stored: list[ConfigRow] = []
    for key, versions in zip(chosen, (2, 1), strict=True):
        text = registry.adapter(key).dump_json(key.default.value).decode("utf-8")
        stored.extend(config_row(key, text, version=v) for v in range(1, versions + 1))
    settings = build_settings(valid_bootstrap(), stored)
    rows: list[RowT] = []
    for key in chosen:
        version = settings.version_of(key)
        (in_force,) = (r for r in stored if r.key == key.name and r.version == version)
        rows.append(_settings_row(key, in_force.value_json, "row", version, in_force.ts_utc_ns))
    return tuple(rows)


def _float_valued(rows: Rows) -> set[str]:
    """The keys whose stored value is a JSON float, read by the registry's own reader."""
    floats: set[str] = set()
    for row in rows:
        fields = dict(row)
        name = str(fields["key"])
        if type(load_json_strict(str(fields["value_json"]), name)) is float:
            floats.add(name)
    return floats


def _finite(tree: object) -> bool:
    if type(tree) is float:
        return math.isfinite(tree)
    if type(tree) is list:
        return all(_finite(item) for item in tree)
    if type(tree) is dict:
        return all(_finite(item) for item in tree.values())
    return True


def _registry_reads(text: str) -> bool:
    try:
        load_json_strict(text, "portal.probe")
    except ConfigError:
        return False
    return True


def _value_json_oracle(text: str) -> bool:
    """The registry's own reader accepts the text and every number it reads is finite."""
    try:
        tree = load_json_strict(text, "portal.probe")
    except ConfigError:
        return False
    return _finite(tree)


def _ack_accepts(event_id: str) -> bool:
    try:
        NotifyAckRequest.model_validate(
            {"v": 1, "request_id": "r1", "verb": "notify.ack", "event_id": event_id}
        )
    except ValidationError:
        return False
    return True


_WIRE_KEY = TypeAdapter(admin_wire._KeyName)
_VENUE_TEXT = TypeAdapter(venue_models.Text)


def _accepted_by[T](adapter: TypeAdapter[T], value: str) -> bool:
    try:
        adapter.validate_python(value)
    except ValidationError:
        return False
    return True


def _candle_accepts(symbol: str) -> bool:
    try:
        dataclasses.replace(_candle(), symbol=symbol)
    except ValueError:
        return False
    return True


def real_rows(module: ModuleType) -> dict[PortalVerb, Rows]:
    """Rows of every contract verb, built with the module's own builders from real models."""
    return {
        PortalVerb.MARKET_CANDLES: (module.candle_row(_candle()),),
        PortalVerb.OUTAGE_LIST: tuple(module.outage_row(r) for r in _outages()),
        PortalVerb.GUARD_STATUS: module.guard_rows(_guard()),
        PortalVerb.RELEASE_STATUS: tuple(module.release_row(p) for p in _releases()),
        PortalVerb.WIZARD_STATUS: (module.wizard_row(WizardState()),),
        PortalVerb.ACCOUNT_INCOME: tuple(module.income_row(i) for i in _incomes()),
        PortalVerb.SETTINGS_VIEW: (*default_settings_rows(), *stored_settings_rows()),
    }


def _raised(call: Callable[[], object]) -> type[BaseException] | None:
    """The type of the error ``call`` raises (a lookup, type or value error), or ``None``."""
    try:
        call()
    except (LookupError, TypeError, ValueError) as error:
        return type(error)
    return None


def _refused_by(module: ModuleType, call: Callable[[], object]) -> bool:
    """True when ``call`` refuses with the module's own PortalRowError.

    Any other error (a KeyError of a missing guard, a ValueError of an unpacking) is a RED of the
    check through this assertion, never an error of the test.
    """
    raised = _raised(call)
    assert raised is None or raised is module.PortalRowError, raised
    return raised is not None


def _refused(module: ModuleType, verb: object, rows: object) -> bool:
    return _refused_by(module, lambda: module.validate_rows(verb, rows))


def _mapping_refused(module: ModuleType, row: object) -> bool:
    return _refused_by(module, lambda: module._row_mapping(PortalVerb.MARKET_CANDLES, row))


def _columns(module: ModuleType, verb: PortalVerb, row: RowT) -> tuple[Column, ...]:
    contract = module.PORTAL_ROW_CONTRACTS[verb]
    tag = "" if contract.discriminator is None else dict(row)[contract.discriminator]
    columns: tuple[Column, ...] = contract.shapes[tag]
    return columns


def _replace(row: RowT, name: str, value: object) -> RowT:
    assert name in dict(row), name
    return tuple((n, value if n == name else v) for n, v in row)


def _without(row: RowT, name: str) -> RowT:
    assert name in dict(row), name
    return tuple(pair for pair in row if pair[0] != name)


def _tagged(rows: Rows, field: str, tag: str) -> RowT:
    found = [row for row in rows if dict(row).get(field) == tag]
    assert found, tag
    return found[0]


def _cases(module: ModuleType) -> list[tuple[PortalVerb, RowT, Column]]:
    """(verb, row, column) for every column a real row carries with a value."""
    return [
        (verb, row, column)
        for verb, rows in real_rows(module).items()
        for row in rows
        for column in _columns(module, verb, row)
        if dict(row).get(column.name) is not None
    ]


def _names(module: ModuleType, verb: PortalVerb, shape: str = "") -> set[str]:
    return {c.name for c in module.PORTAL_ROW_CONTRACTS[verb].shapes[shape]}


# --- the checks: each takes the module under test -----------------------------------------------


def check_sets_partition_the_read_verbs(module: ModuleType) -> None:
    contracts = set(module.PORTAL_ROW_CONTRACTS)
    deferred = set(module.PORTAL_ROWS_DEFERRED)
    assert not contracts & deferred
    assert contracts | deferred == set(PORTAL_READ_VERBS)
    assert set(module.PORTAL_ROWS_DEFERRED.values()) <= {"FN1", "FN12", "FN13", "FN21", "FN28"}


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
        assert _refused(module, verb, (_without(row, column.name),)), (verb, column.name)
        assert _refused(module, verb, (_replace(row, column.name, None),)), (verb, column.name)
        tested += 1
    assert tested


def check_optional_absent_accepted(module: ModuleType) -> None:
    tested = 0
    for verb, row, column in _cases(module):
        if column.required:
            continue
        assert not _refused(module, verb, (_without(row, column.name),)), (verb, column.name)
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
    "NATIVE_TEXT": 7,
    "ENUM": 7,
    "DECIMAL": 7,
    "INTEGER": True,
    "BOOL": 1,
    "SYMBOL": 7,
    "INSTRUMENT": 7,
    "JSON": 7,
}
"""A wrong-type value per kind that carries a value (an ABSENT column never does)."""
_FREE_TEXT_KINDS = frozenset({"TEXT", "NATIVE_TEXT"})


def check_wrong_type_refused(module: ModuleType) -> None:
    kinds = set()
    for verb, row, column in _cases(module):
        bad = _WRONG_TYPE[column.kind.value]
        assert _refused(module, verb, (_replace(row, column.name, bad),)), (verb, column.name)
        assert _refused(module, verb, (_replace(row, column.name, "zz bad"),)) or (
            column.kind.value in _FREE_TEXT_KINDS and column.pattern is None
        ), (verb, column.name)
        kinds.add(column.kind.value)
    assert kinds == set(_WRONG_TYPE)
    assert set(_WRONG_TYPE) | {"ABSENT"} == {kind.value for kind in module.ColumnKind}


def check_float_refused(module: ModuleType) -> None:
    tested = 0
    for verb, row, column in _cases(module):
        value = dict(row).get(column.name)
        if column.kind.value != "DECIMAL" or type(value) is not str:
            continue
        assert _refused(module, verb, (_replace(row, column.name, float(value)),)), column.name
        tested += 1
    assert tested


def _candle_row(module: ModuleType) -> RowT:
    (row,) = real_rows(module)[PortalVerb.MARKET_CANDLES]
    return row


def check_noncanonical_decimal_refused(module: ModuleType) -> None:
    verb = PortalVerb.MARKET_CANDLES
    row = _candle_row(module)
    for bad in ("100.50", "1e2", "+100", "-0", "0100", "NaN"):
        assert _refused(module, verb, (_replace(row, "close", bad),)), bad


def check_decimal_bounded(module: ModuleType) -> None:
    """Canonical Decimal text of MAX_TEXT characters fits; one more is refused."""
    verb = PortalVerb.MARKET_CANDLES
    row = _candle_row(module)
    fits = "1" * module.MAX_TEXT
    too_long = "1" * (module.MAX_TEXT + 1)
    assert not _refused(module, verb, (_replace(row, "close", fits),))
    assert _refused(module, verb, (_replace(row, "close", too_long),))


def check_non_negative_refused(module: ModuleType) -> None:
    verb = PortalVerb.MARKET_CANDLES
    row = _candle_row(module)
    assert not _refused(module, verb, (_replace(row, "volume", "0"),))
    assert _refused(module, verb, (_replace(row, "volume", "-1"),))


def check_positive_refused(module: ModuleType) -> None:
    verb = PortalVerb.GUARD_STATUS
    rows = real_rows(module)[verb]
    position = _tagged(rows, "row", "position")
    leg = _tagged(rows, "row", "leg")
    assert not _refused(module, verb, (_replace(position, "entry_price", "0.1"),))
    for bad in ("0", "-1"):
        assert _refused(module, verb, (_replace(position, "entry_price", bad),)), bad
        assert _refused(module, verb, (_replace(position, "mark_price", bad),)), bad
        assert _refused(module, verb, (_replace(leg, "price", bad),)), bad


def check_integer_range_refused(module: ModuleType) -> None:
    verb = PortalVerb.MARKET_CANDLES
    row = _candle_row(module)
    assert _refused(module, verb, (_replace(row, "closed", 2),))
    assert _refused(module, verb, (_replace(row, "trades", -1),))
    release = PortalVerb.RELEASE_STATUS
    first = real_rows(module)[release][0]
    assert _refused(module, release, (_replace(first, "history_passed", len(GATE_ORDER) + 1),))


def check_guard_row_kind_closed(module: ModuleType) -> None:
    verb = PortalVerb.GUARD_STATUS
    rows = real_rows(module)[verb]
    view, position, leg = (_tagged(rows, "row", tag) for tag in ("view", "position", "leg"))
    assert _refused(module, verb, (_replace(position, "row", "summary"),))
    assert _refused(module, verb, (_replace(position, "row", "leg"),))
    assert _refused(module, verb, (_replace(leg, "row", "position"),))
    assert _refused(module, verb, (_replace(view, "row", "position"),))


def check_guard_view_row_always(module: ModuleType) -> None:
    """The view's own read time, version and position count come first, also for a flat
    account, whose reply would otherwise be empty and ageless (law 6)."""
    verb = PortalVerb.GUARD_STATUS
    for view in (_guard(), _empty_guard()):
        rows = module.guard_rows(view)
        assert dict(rows[0]) == {
            "row": "view",
            "as_of_ms": view.as_of_ms,
            "source_version": view.source_version,
            "position_count": len(view.rows),
        }
        assert sum(dict(row)["row"] == "view" for row in rows) == 1
        assert not _refused(module, verb, rows)
    assert len(module.guard_rows(_empty_guard())) == 1


def check_income_is_live_only(module: ModuleType) -> None:
    """Law 6: real income records of a PAPER, SIMULATION or BACKTEST book are refused."""
    verb = PortalVerb.ACCOUNT_INCOME
    for book in RiskBook:
        rows = tuple(module.income_row(income) for income in _incomes(book))
        assert _refused(module, verb, rows) is (book is not RiskBook.LIVE), book


_NATIVE_TEXT_PROBES = (
    "FUNDING_FEE",
    "funding",
    " ",
    "\t",
    "a b",
    "",
    "\x00",
    "a\x00b",
    "é",
)


def check_native_text_is_the_venue_grammar(module: ModuleType) -> None:
    """On every probe within MAX_TEXT the income texts accept exactly what ``venue_models.Text``
    accepts (white space alone included, a NUL refused); one character more is refused."""
    verb = PortalVerb.ACCOUNT_INCOME
    row = real_rows(module)[verb][0]
    probes = (*_NATIVE_TEXT_PROBES, "a" * module.MAX_TEXT)
    for probe in probes:
        by_model = _accepted_by(_VENUE_TEXT, probe)
        by_contract = not _refused(module, verb, (_replace(row, "income_type", probe),))
        assert by_contract == by_model, repr(probe)
    assert _accepted_by(_VENUE_TEXT, " ")
    too_long = "a" * (module.MAX_TEXT + 1)
    assert _accepted_by(_VENUE_TEXT, too_long)
    assert _refused(module, verb, (_replace(row, "income_type", too_long),))


_SYMBOL_PROBES = (
    "BTCUSDT",
    "btcusdt",
    "BTC-USDT-SWAP",
    "PF_XBTUSD",
    "1000PEPEUSDT",
    "A" * 64,
    "A" * 65,
    "",
    " ",
    "BTC USDT",
    "BTC\n",
    "BTC\x00",
    "ÉTH",
)


def check_symbol_is_the_candle_grammar(module: ModuleType) -> None:
    """On every probe the candle row's symbol accepts exactly what a real Candle accepts; a
    lower-case symbol is a valid Candle (its rule has no upper-case clause)."""
    verb = PortalVerb.MARKET_CANDLES
    row = _candle_row(module)
    assert _candle_accepts("btcusdt")
    for probe in _SYMBOL_PROBES:
        by_contract = not _refused(module, verb, (_replace(row, "symbol", probe),))
        assert by_contract == _candle_accepts(probe), repr(probe)


_KEY_PROBES = (
    "rate.order_fraction",
    "a",
    "a" * 128,
    "a" * 129,
    "a.b.c",
    "a_b9.c",
    "a..b",
    "a.",
    "A.b",
    "1a",
    "_a",
    "a-b",
    "a b",
    "a.b\n",
    "",
    "é",
)


def check_settings_key_is_the_wire_grammar(module: ModuleType) -> None:
    """On every probe the settings key accepts exactly what ``admin_wire._KeyName`` accepts."""
    verb = PortalVerb.SETTINGS_VIEW
    row = default_settings_rows()[0]
    accepted = 0
    for probe in _KEY_PROBES:
        by_wire = _accepted_by(_WIRE_KEY, probe)
        by_contract = not _refused(module, verb, (_replace(row, "key", probe),))
        assert by_contract == by_wire, repr(probe)
        accepted += by_wire
    assert 0 < accepted < len(_KEY_PROBES)


def check_settings_default_rows_accepted(module: ModuleType) -> None:
    """Every class-H value at its registry default, as the real loader reports it (version 0,
    no row time) and as the registry writes it (the float-typed keys included), is a valid
    settings.view row (round 1 refused the floats, round 2 the version 0 and the missing time)."""
    verb = PortalVerb.SETTINGS_VIEW
    rows = default_settings_rows()
    floats = _float_valued(rows)
    assert floats
    assert len(rows) > len(floats)
    for row in rows:
        fields = dict(row)
        assert fields["version"] == DEFAULT_VERSION
        assert "ts_utc_ns" not in fields
        assert not _refused(module, verb, (row,)), fields["key"]


def check_settings_stored_rows_accepted(module: ModuleType) -> None:
    verb = PortalVerb.SETTINGS_VIEW
    rows = stored_settings_rows()
    assert sorted(int(str(dict(row)["version"])) for row in rows) == [1, 2]
    for row in rows:
        assert not _refused(module, verb, (row,)), dict(row)["key"]


def check_settings_source_ties_version_and_ts(module: ModuleType) -> None:
    """``default`` means version 0 and no time; ``row`` means version from 1 and its time."""
    verb = PortalVerb.SETTINGS_VIEW
    default = default_settings_rows()[0]
    stored = stored_settings_rows()[0]
    assert not _refused(module, verb, ((*default, ("ts_utc_ns", None)),))
    assert _refused(module, verb, ((*default, ("ts_utc_ns", 1)),))
    assert _refused(module, verb, (_replace(default, "version", 1),))
    assert _refused(module, verb, (_replace(stored, "version", 0),))
    assert _refused(module, verb, (_replace(stored, "source", "default"),))
    assert _refused(module, verb, (_replace(default, "source", "row"),))


_JSON_PROBES = (
    "0.5",
    " 1 ",
    '{"a": [1.5, 2]}',
    '"ar"',
    "true",
    "null",
    "1e3",
    "1e308",
    "-1e-400",
    "-0",
    "[]",
    "{}",
    '"\\u00e9"',
    "[" * 200 + "]" * 200,
    "1e400",
    "[1, -1e999]",
    '{"a": 1E400}',
    "NaN",
    "[Infinity]",
    "-Infinity",
    '{"a": 1, "a": 2}',
    '{"a": {"b": 1, "b": 2}}',
    "{",
    "",
    "  ",
    "'a'",
    "[1,]",
    "01",
    "tru",
    '"a',
    "1 2",
)


def check_settings_json_is_the_registry_grammar(module: ModuleType) -> None:
    """On every probe within MAX_TEXT, value_json accepts exactly what the real
    ``registry.load_json_strict`` reads with every number finite (the L0 copy of its hooks
    cannot drift; a number beyond the float range, which the reader passes as inf, is refused)."""
    verb = PortalVerb.SETTINGS_VIEW
    row = default_settings_rows()[0]
    refused = 0
    for text in _JSON_PROBES:
        assert len(text) <= module.MAX_TEXT
        oracle = _value_json_oracle(text)
        by_contract = not _refused(module, verb, (_replace(row, "value_json", text),))
        assert by_contract == oracle, text[:20]
        refused += not oracle
    assert 0 < refused < len(_JSON_PROBES)
    assert _registry_reads("1e400")
    assert not _value_json_oracle("1e400")


def check_settings_json_bounded(module: ModuleType) -> None:
    """value_json longer than the wire's MAX_TEXT is refused although the registry (64 KiB)
    accepts it; MAX_TEXT itself fits."""
    verb = PortalVerb.SETTINGS_VIEW
    row = default_settings_rows()[0]
    fits = '"' + "a" * (module.MAX_TEXT - 2) + '"'
    too_long = '"' + "a" * (module.MAX_TEXT - 1) + '"'
    assert len(fits) == module.MAX_TEXT
    assert _registry_reads(too_long)
    assert not _refused(module, verb, (_replace(row, "value_json", fits),))
    assert _refused(module, verb, (_replace(row, "value_json", too_long),))


_EVENT_ID_PROBES = (
    "evt-1",
    "E",
    "1:2.3_4",
    "a" * 128,
    "a" * 129,
    "",
    "-evt",
    "evt 1",
    "evt/1",
    "évt",
    "evt\n",
)


def check_notify_list_ackable(module: ModuleType) -> None:
    """notify.list stays FN12's (refused, fail closed) until its contract carries what
    notify.ack needs: a required event_id whose every accepted value is a valid
    ``NotifyAckRequest.event_id``, so every listed entry can be acknowledged."""
    verb = PortalVerb.NOTIFY_LIST
    if verb in module.PORTAL_ROWS_DEFERRED:
        assert module.PORTAL_ROWS_DEFERRED[verb] == "FN12"
        assert verb not in module.PORTAL_ROW_CONTRACTS
        assert _refused(module, verb, ((("event_id", "evt-1"),),))
        return
    assert verb in module.PORTAL_ROW_CONTRACTS
    for columns in module.PORTAL_ROW_CONTRACTS[verb].shapes.values():
        by_name = {column.name: column for column in columns}
        assert "event_id" in by_name
        column = by_name["event_id"]
        assert column.required
        checker = module._FAULTS[column.kind]
        accepted = [probe for probe in _EVENT_ID_PROBES if checker(probe, column) is None]
        assert accepted
        for probe in accepted:
            assert _ack_accepts(probe), probe


def check_deferred_refused(module: ModuleType) -> None:
    for verb in module.PORTAL_ROWS_DEFERRED:
        assert _refused(module, verb, ((("status", "UNKNOWN"),),)), verb


def check_non_read_verb_refused(module: ModuleType) -> None:
    """A portal verb outside PORTAL_READ_VERBS is refused with PortalRowError, not a KeyError."""
    others = [verb for verb in PortalVerb if verb not in PORTAL_READ_VERBS]
    assert PortalVerb.MARKET_WATCH in others
    for verb in others:
        assert _refused(module, verb, ()), verb


def check_verb_type_required(module: ModuleType) -> None:
    """The text of a read verb is not a PortalVerb (a StrEnum member equals its text)."""
    assert _refused(module, PortalVerb.MARKET_CANDLES.value, ())


def check_rows_must_be_a_tuple(module: ModuleType) -> None:
    verb = PortalVerb.MARKET_CANDLES
    rows = real_rows(module)[verb]
    assert not _refused(module, verb, rows)
    assert _refused(module, verb, list(rows))
    assert _refused(module, verb, [])


_BAD_ROWS: tuple[object, ...] = (
    (),
    [("close", "1")],
    (["close", "1"],),
    (("close",),),
    (("close", "1", "2"),),
    ((7, "1"),),
)


def check_row_mapping_closed(module: ModuleType) -> None:
    """A row is a non-empty tuple of (str, value) tuple pairs; every other shape is refused."""
    assert module._row_mapping(PortalVerb.MARKET_CANDLES, (("close", "1"),)) == {"close": "1"}
    for bad in _BAD_ROWS:
        assert _mapping_refused(module, bad), repr(bad)


def check_reply_type_required(module: ModuleType) -> None:
    """Only a decoded PortalReadReply is validated, never an object that merely looks like one."""
    duck = SimpleNamespace(verb=PortalVerb.MARKET_CANDLES.value, rows=())
    try:
        module.validate_reply(duck)
    except module.PortalRowError:
        return
    raise AssertionError("a look-alike reply was validated")


def check_candle_contract_is_the_candle_record(module: ModuleType) -> None:
    assert _names(module, PortalVerb.MARKET_CANDLES) == set(_candle().to_record())


def check_wizard_contract_is_every_wizard_field(module: ModuleType) -> None:
    expected = {f.name for f in dataclasses.fields(WizardState)}
    assert _names(module, PortalVerb.WIZARD_STATUS) == expected


def check_release_contract_covers_every_progress_field(module: ModuleType) -> None:
    fields = {f.name for f in dataclasses.fields(ReleaseProgress)}
    renamed = {"history": "history_passed", "rollback_history": "rollback_passed"}
    expected = {renamed.get(name, name) for name in fields} | {"lva_kept", "resume_path"}
    assert _names(module, PortalVerb.RELEASE_STATUS) == expected


def check_outage_contract_covers_every_record_field(module: ModuleType) -> None:
    names = _names(module, PortalVerb.OUTAGE_LIST)
    for field in dataclasses.fields(OutageRecord):
        if field.name == "window":
            assert {"window_start_ms", "window_end_ms", "precision_s"} <= names
        elif field.name in {"gap_events", "positions_before", "positions_after"}:
            assert f"{field.name.removesuffix('s')}_count" in names or (
                f"{field.name}_count" in names
            ), field.name
        else:
            assert field.name in names, field.name


def check_guard_contract_covers_the_models(module: ModuleType) -> None:
    verb = PortalVerb.GUARD_STATUS
    renamed = {"rows": "position_count"}
    view_fields = {renamed.get(f.name, f.name) for f in dataclasses.fields(RouterDownView)}
    assert _names(module, verb, "view") == view_fields | {"row"}
    position = _names(module, verb, "position")
    assert {f.name for f in dataclasses.fields(ProtectionView)} - {"legs"} <= position
    leg = _names(module, verb, "leg")
    assert {f.name for f in dataclasses.fields(ProtectiveLeg)} <= leg


def check_income_contract_is_every_income_field(module: ModuleType) -> None:
    verb = PortalVerb.ACCOUNT_INCOME
    scope = {"book": "book", "venue_id": "venue", "segment": "segment"}
    assert set(VenueScope.model_fields) == set(scope)
    fields = set(VenueIncome.model_fields) - {"scope", "key"}
    assert _names(module, verb) == fields | set(scope.values()) | {"instrument"}
    assert module.PORTAL_ROW_CONTRACTS[verb].source == "trader_domain.venue_models.VenueIncome"


def check_settings_contract_carries_the_config_row_columns(module: ModuleType) -> None:
    """Both shapes carry the stored ConfigRow columns plus source, range and label, and the two
    L0 literals equal the loader's: KeyClass.H and settings.DEFAULT_VERSION."""
    verb = PortalVerb.SETTINGS_VIEW
    stored = {"key", "key_class", "value_json", "version", "ts_utc_ns"}
    assert stored <= set(ConfigRow.model_fields)
    contract = module.PORTAL_ROW_CONTRACTS[verb]
    assert contract.discriminator == "source"
    assert set(contract.shapes) == {"default", "row"}
    for shape in contract.shapes:
        assert _names(module, verb, shape) == stored | {"source", "range", "label"}
    assert KeyClass.H.value == module._SETTINGS_KEY_CLASS
    assert module._DEFAULT_VERSION == DEFAULT_VERSION


def check_every_column_kind_has_one_checker(module: ModuleType) -> None:
    assert set(module._FAULTS) == set(module.ColumnKind)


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
    check_decimal_bounded,
    check_non_negative_refused,
    check_positive_refused,
    check_integer_range_refused,
    check_guard_row_kind_closed,
    check_guard_view_row_always,
    check_income_is_live_only,
    check_native_text_is_the_venue_grammar,
    check_symbol_is_the_candle_grammar,
    check_settings_key_is_the_wire_grammar,
    check_settings_default_rows_accepted,
    check_settings_stored_rows_accepted,
    check_settings_source_ties_version_and_ts,
    check_settings_json_is_the_registry_grammar,
    check_settings_json_bounded,
    check_notify_list_ackable,
    check_deferred_refused,
    check_non_read_verb_refused,
    check_verb_type_required,
    check_rows_must_be_a_tuple,
    check_row_mapping_closed,
    check_reply_type_required,
    check_candle_contract_is_the_candle_record,
    check_wizard_contract_is_every_wizard_field,
    check_release_contract_covers_every_progress_field,
    check_outage_contract_covers_every_record_field,
    check_guard_contract_covers_the_models,
    check_income_contract_is_every_income_field,
    check_settings_contract_carries_the_config_row_columns,
    check_every_column_kind_has_one_checker,
)


@pytest.mark.parametrize("check", CHECKS, ids=lambda c: c.__name__)
def test_the_real_module_passes(check: Check) -> None:
    check(portal_rows)


def test_an_unchanged_copy_of_the_source_passes_every_check(mutant: Mutant) -> None:
    """The positive control of the mutant rig: a loaded copy with no fault is GREEN."""
    copy = mutant()
    assert copy is not portal_rows
    for check in CHECKS:
        check(copy)


# --- the faults: each (old, new) anchor occurs exactly once in the real source -------------------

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

DECIMAL_BOUND = (
    "    if type(value) is not str or len(value) > MAX_TEXT:\n"
    '        return "is not bounded Decimal'
)
DECIMAL_UNBOUNDED = (
    DECIMAL_BOUND,
    '    if type(value) is not str:\n        return "is not bounded Decimal',
)

NATIVE_BOUND = (
    "    if type(value) is not str or len(value) > MAX_TEXT:\n"
    '        return "is not bounded text"\n    try:\n'
)
NATIVE_UNBOUNDED = (
    NATIVE_BOUND,
    '    if type(value) is not str:\n        return "is not bounded text"\n    try:\n',
)
NATIVE_AS_TEXT = (
    "        ColumnKind.NATIVE_TEXT: lambda value, _column: _native_text_fault(value),\n",
    "        ColumnKind.NATIVE_TEXT: _text_fault,\n",
)
"""Round 2's grammar for a venue text: blank refused, a NUL admitted."""

SYMBOL_REUSE = (
    '    return None if _candle_symbol_fault(value) is None else "is not a candle symbol"\n'
)
SYMBOL_UPPER_CASE = (
    SYMBOL_REUSE,
    "    if type(value) is str and value != value.upper():\n"
    '        return "is not a candle symbol"\n' + SYMBOL_REUSE,
)
"""Round 2's hand copy of ``exchange_models._valid_symbol``: an upper-case rule Candle lacks."""

KEY_GRAMMAR_DRIFTED = (
    "_KEY_NAME: Final = _wire_pattern(_KeyName)\n",
    '_KEY_NAME: Final = re.compile(r"[a-z][a-z0-9_]{0,127}")\n',
)

DEFAULT_VERSION_ONE = ("minimum=_DEFAULT_VERSION, maximum=_DEFAULT_VERSION", "minimum=1")
"""Round 2's version column restored: minimum 1."""
DEFAULT_VERSION_UNBOUNDED = (
    "minimum=_DEFAULT_VERSION, maximum=_DEFAULT_VERSION",
    "minimum=_DEFAULT_VERSION",
)
DEFAULT_TS_REQUIRED = (
    '            _absent("ts_utc_ns"),\n',
    '            _integer("ts_utc_ns", IntegerUnit.UTC_NS),\n',
)
"""Round 2's required row time restored for a default."""
STORED_TS_ABSENT = (
    '            _integer("ts_utc_ns", IntegerUnit.UTC_NS),\n',
    '            _absent("ts_utc_ns"),\n',
)
STORED_VERSION_ZERO = (
    '            _integer("version", IntegerUnit.COUNT, minimum=1),\n',
    '            _integer("version", IntegerUnit.COUNT, minimum=0),\n',
)
ABSENT_ADMITS_VALUE = ('    return "has a value where this row has none"\n', "    return None\n")

JSON_PARSE_FLOAT = "            parse_float=_finite_json_float,\n"
JSON_FLOAT_REFUSED = (JSON_PARSE_FLOAT, "            parse_float=_refuse_json_constant,\n")
"""The round-1 defect: a JSON float refused, as the canonical form refuses it."""
JSON_NONFINITE_ADMITTED = (JSON_PARSE_FLOAT, "")
JSON_CONSTANT_ADMITTED = ("            parse_constant=_refuse_json_constant,\n", "")
JSON_DUPLICATES_ADMITTED = ("            object_pairs_hook=_refuse_json_duplicates,\n", "")
JSON_LENGTH_UNBOUNDED = ("    if len(value) > MAX_TEXT:\n", "    if False:\n")

ROW_GUARD = "    if type(row) is not tuple or not row:\n"
ROW_EMPTY_ADMITTED = (ROW_GUARD, "    if type(row) is not tuple:\n")
ROW_LIST_ADMITTED = (ROW_GUARD, "    if not row:\n")
PAIR_GUARD = (
    "        if type(pair) is not tuple or len(pair) != _PAIR or type(pair[0]) is not str:\n"
)
PAIR_LIST_ADMITTED = (PAIR_GUARD, "        if len(pair) != _PAIR or type(pair[0]) is not str:\n")
PAIR_LENGTH_UNCHECKED = (
    PAIR_GUARD,
    "        if type(pair) is not tuple or type(pair[0]) is not str:\n",
)
PAIR_NAME_UNCHECKED = (PAIR_GUARD, "        if type(pair) is not tuple or len(pair) != _PAIR:\n")

VERB_GUARD = "    if type(verb) is not PortalVerb or verb not in PORTAL_READ_VERBS:\n"
NON_READ_ADMITTED = (VERB_GUARD, "    if type(verb) is not PortalVerb:\n")
VERB_TEXT_ADMITTED = (VERB_GUARD, "    if verb not in PORTAL_READ_VERBS:\n")

NOTIFY_DEFERRAL = '        PortalVerb.NOTIFY_LIST: "FN12",\n'
CONTRACTS_OPEN = (
    "PORTAL_ROW_CONTRACTS: Final[Mapping[PortalVerb, RowContract]] = MappingProxyType(\n    {\n"
)
ACK_GRAMMAR = f"re.compile({notify_model._IDENTITY.pattern!r})"
"""notify_model's identity grammar, the grammar of NotifyAckRequest.event_id."""


def _notify_contract(column: str) -> Changes:
    """Move notify.list from the deferred set to a contract whose one column is ``column``."""
    entry = f'        PortalVerb.NOTIFY_LIST: _single("mutant", ({column},)),\n'
    return ((NOTIFY_DEFERRAL, ""), (CONTRACTS_OPEN, CONTRACTS_OPEN + entry))


NOTIFY_FREE_TEXT_ID = _notify_contract('_text("event_id")')
NOTIFY_OPTIONAL_ID = _notify_contract(f'_text("event_id", required=False, pattern={ACK_GRAMMAR})')
NOTIFY_NO_ID = _notify_contract('_text("template_id")')
NOTIFY_ACKABLE_ID = _notify_contract(f'_text("event_id", pattern={ACK_GRAMMAR})')
NOTIFY_OWNER_MOVED = ((NOTIFY_DEFERRAL, '        PortalVerb.NOTIFY_LIST: "FN1",\n'),)


def _drop(line: str) -> Changes:
    return ((line, ""),)


SINGLE_FAULTS: tuple[tuple[str, Check, Changes], ...] = (
    (
        "a read verb is in neither set",
        check_sets_partition_the_read_verbs,
        _drop('        PortalVerb.DRILLS_STATUS: "FN28",\n'),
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
    ("a Decimal text is not bounded by MAX_TEXT", check_decimal_bounded, (DECIMAL_UNBOUNDED,)),
    (
        "a negative volume is admitted",
        check_non_negative_refused,
        (("    if sign is Sign.NON_NEGATIVE and number < 0:\n", "    if False:\n"),),
    ),
    (
        "a zero or negative price is admitted",
        check_positive_refused,
        (("    if sign is Sign.POSITIVE and number <= 0:\n", "    if False:\n"),),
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
        "the guard view row is not emitted (round 2)",
        check_guard_view_row_always,
        (("    rows: list[PortalRow] = [_view_row(view)]\n", "    rows: list[PortalRow] = []\n"),),
    ),
    (
        "a paper or simulated income is admitted as his money",
        check_income_is_live_only,
        (
            (
                '    _enum("book", (RiskBook.LIVE.value,)),\n',
                '    _enum("book", _values(RiskBook)),\n',
            ),
        ),
    ),
    (
        "a venue text is read by the portal TEXT grammar",
        check_native_text_is_the_venue_grammar,
        (NATIVE_AS_TEXT,),
    ),
    (
        "a candle symbol needs upper case (round 2's hand copy)",
        check_symbol_is_the_candle_grammar,
        (SYMBOL_UPPER_CASE,),
    ),
    (
        "the settings key grammar drifts from the wire's",
        check_settings_key_is_the_wire_grammar,
        (KEY_GRAMMAR_DRIFTED,),
    ),
    (
        "a default needs version 1 (round 2)",
        check_settings_default_rows_accepted,
        (DEFAULT_VERSION_ONE,),
    ),
    (
        "a stored row may not carry its time",
        check_settings_stored_rows_accepted,
        (STORED_TS_ABSENT,),
    ),
    (
        "a stored row may have version 0",
        check_settings_source_ties_version_and_ts,
        (STORED_VERSION_ZERO,),
    ),
    (
        "duplicate JSON object keys are admitted",
        check_settings_json_is_the_registry_grammar,
        (JSON_DUPLICATES_ADMITTED,),
    ),
    (
        "value_json is not bounded by MAX_TEXT",
        check_settings_json_bounded,
        (JSON_LENGTH_UNBOUNDED,),
    ),
    (
        "a notify.list event_id need not be a valid notify.ack event_id",
        check_notify_list_ackable,
        NOTIFY_FREE_TEXT_ID,
    ),
    (
        "a deferred verb is admitted",
        check_deferred_refused,
        ((DEFERRED_REFUSAL, "        return\n"),),
    ),
    (
        "a non-read verb reaches the contract lookup",
        check_non_read_verb_refused,
        (NON_READ_ADMITTED,),
    ),
    ("a verb's text is taken for the verb", check_verb_type_required, (VERB_TEXT_ADMITTED,)),
    (
        "rows may be a list",
        check_rows_must_be_a_tuple,
        (("    if type(rows) is not tuple:\n", "    if False:\n"),),
    ),
    ("a field name may be a non-str", check_row_mapping_closed, (PAIR_NAME_UNCHECKED,)),
    (
        "a look-alike reply is validated",
        check_reply_type_required,
        (("    if type(reply) is not PortalReadReply:\n", "    if False:\n"),),
    ),
    (
        "the candle contract loses a record key",
        check_candle_contract_is_the_candle_record,
        _drop('    _integer("trades", IntegerUnit.COUNT),\n'),
    ),
    (
        "the wizard contract loses a field",
        check_wizard_contract_is_every_wizard_field,
        _drop('    "completed",\n'),
    ),
    (
        "the release contract loses a field",
        check_release_contract_covers_every_progress_field,
        _drop('    _enum("rollback_failed_gate", _GATES, required=False),\n'),
    ),
    (
        "the outage contract loses a field",
        check_outage_contract_covers_every_record_field,
        _drop('    _integer("nvme_wait_ms", IntegerUnit.DURATION_MS, required=False),\n'),
    ),
    (
        "the guard view row loses a RouterDownView field",
        check_guard_contract_covers_the_models,
        _drop('            _integer("position_count", IntegerUnit.COUNT),\n'),
    ),
    (
        "the income contract loses a VenueIncome field",
        check_income_contract_is_every_income_field,
        _drop('    _integer("event_time_ms", IntegerUnit.EXCHANGE_MS),\n'),
    ),
    (
        "the settings contract loses a column",
        check_settings_contract_carries_the_config_row_columns,
        _drop('        _text("label"),\n'),
    ),
    (
        "a column kind has no checker",
        check_every_column_kind_has_one_checker,
        _drop("        ColumnKind.BOOL: _bool_fault,\n"),
    ),
)


@pytest.mark.parametrize(
    ("check", "changes"),
    [(check, changes) for _name, check, changes in SINGLE_FAULTS],
    ids=[name for name, _check, _changes in SINGLE_FAULTS],
)
def test_a_fault_turns_its_control_red(mutant: Mutant, check: Check, changes: Changes) -> None:
    check(portal_rows)
    faulty = mutant(*changes)
    _bites(check, faulty)


def test_every_check_has_a_fault() -> None:
    assert {check for _name, check, _changes in SINGLE_FAULTS} == set(CHECKS)
    assert len(SINGLE_FAULTS) == len(CHECKS)


def test_overlapping_guards_each_hold_alone(mutant: Mutant) -> None:
    """Lesson 46: an unknown guard row kind meets two guards, the shape selection and the
    position shape's own ``row`` member set. Either alone still refuses it; only the combined
    mutant in SINGLE_FAULTS admits it."""
    check_guard_row_kind_closed(mutant(SHAPE_FALLBACK))
    check_guard_row_kind_closed(mutant(POSITION_TAG_WIDENED))
    faulty = mutant(SHAPE_FALLBACK, POSITION_TAG_WIDENED)
    _bites(check_guard_row_kind_closed, faulty)


# One more mutant for each further guard of a control that SINGLE_FAULTS bites once (lesson 46).
EXTRA_FAULTS: tuple[tuple[str, Check, Change], ...] = (
    ("default-ts-required", check_settings_default_rows_accepted, DEFAULT_TS_REQUIRED),
    ("default-floats-refused", check_settings_default_rows_accepted, JSON_FLOAT_REFUSED),
    (
        "default-version-unbounded",
        check_settings_source_ties_version_and_ts,
        DEFAULT_VERSION_UNBOUNDED,
    ),
    ("absent-admits-value", check_settings_source_ties_version_and_ts, ABSENT_ADMITS_VALUE),
    ("json-floats-refused", check_settings_json_is_the_registry_grammar, JSON_FLOAT_REFUSED),
    (
        "json-nonfinite-admitted",
        check_settings_json_is_the_registry_grammar,
        JSON_NONFINITE_ADMITTED,
    ),
    (
        "json-constants-admitted",
        check_settings_json_is_the_registry_grammar,
        JSON_CONSTANT_ADMITTED,
    ),
    ("native-text-unbounded", check_native_text_is_the_venue_grammar, NATIVE_UNBOUNDED),
    ("row-empty-admitted", check_row_mapping_closed, ROW_EMPTY_ADMITTED),
    ("row-list-admitted", check_row_mapping_closed, ROW_LIST_ADMITTED),
    ("pair-list-admitted", check_row_mapping_closed, PAIR_LIST_ADMITTED),
    ("pair-length-unchecked", check_row_mapping_closed, PAIR_LENGTH_UNCHECKED),
    (
        "default-version-literal",
        check_settings_contract_carries_the_config_row_columns,
        ("_DEFAULT_VERSION: Final = 0\n", "_DEFAULT_VERSION: Final = 1\n"),
    ),
    (
        "key-class-literal",
        check_settings_contract_carries_the_config_row_columns,
        ('_SETTINGS_KEY_CLASS: Final = "H"\n', '_SETTINGS_KEY_CLASS: Final = "A"\n'),
    ),
)


@pytest.mark.parametrize(
    ("check", "change"),
    [(check, change) for _name, check, change in EXTRA_FAULTS],
    ids=[name for name, _check, _change in EXTRA_FAULTS],
)
def test_each_further_guard_bites_alone(mutant: Mutant, check: Check, change: Change) -> None:
    check(portal_rows)
    faulty = mutant(change)
    _bites(check, faulty)


def test_an_ackable_notify_contract_passes(mutant: Mutant) -> None:
    """The positive control of the contracted branch: an FN12 contract whose required event_id
    has notify_model's identity grammar passes check_notify_list_ackable."""
    check_notify_list_ackable(mutant(*NOTIFY_ACKABLE_ID))


@pytest.mark.parametrize(
    "changes",
    [NOTIFY_OWNER_MOVED, NOTIFY_NO_ID, NOTIFY_OPTIONAL_ID, NOTIFY_FREE_TEXT_ID],
    ids=["owner-moved", "no-event-id", "optional-event-id", "free-text-event-id"],
)
def test_each_notify_guard_bites(mutant: Mutant, changes: Changes) -> None:
    """Each condition of check_notify_list_ackable alone turns it RED: the deferral owner, the
    event_id column, its being required, and its grammar fitting notify.ack."""
    faulty = mutant(*changes)
    _bites(check_notify_list_ackable, faulty)
