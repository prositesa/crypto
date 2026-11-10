"""Full native DATA copies at the measured checked-value boundary.

Real original constructors are counted without replacing a program function.
These controls qualify copying and detachment, never currentness or ENTRY.
"""

import json
import os
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from decimal import Decimal
from pathlib import Path
from types import CodeType, FunctionType
from typing import cast

import pytest

from trader.adapters.binance.parse_market_rest import parse_trading_schedule
from trader_domain.contract_family import ContractRecord, ContractVenue
from trader_domain.market_models import DataSource, MarkPriceTick, SymbolSnapshot, TradingSchedule
from trader_domain.market_source import (
    OriginalTimeBasis,
    OwnedInstrument,
    OwnedSchedule,
    OwnedSession,
    _copy_market_value,
    _InstrumentUpdate,
    _ScheduleUpdate,
)
from trader_domain.venues import InstrumentKey

ROOT = Path(__file__).resolve().parents[3]


def _instrument(symbol: str = "BTCUSDT") -> OwnedInstrument:
    record = ContractRecord(
        symbol=symbol,
        pair=symbol,
        venue=ContractVenue.USD_M,
        contract_type_raw="PERPETUAL",
        status_raw="TRADING",
        underlying_raw="COIN",
        base_asset="BTC",
        quote_asset="USDT",
        margin_asset="USDT",
        tick_size=Decimal("0.10"),
        step_size=Decimal("0.0010"),
        min_price=Decimal("0.10"),
        max_price=Decimal(1000000),
    )
    mark = MarkPriceTick(
        symbol=symbol,
        mark=Decimal("65000.10"),
        index=Decimal("65000.00"),
        next_funding_ms=99_999,
        event_ms=1_000,
        source=DataSource.STREAM,
        funding_rate=Decimal("0.00010000"),
        venue_tag=1,
    )
    snapshot = SymbolSnapshot(record=record, mark=mark, mark_received_mono_ns=5_000)
    return OwnedInstrument(snapshot, None, "native-mark", None, 4_000, 12.5, 4_500)


def _schedule() -> OwnedSchedule:
    path = ROOT / "tests/unit/binance_market/rest_data/trading_schedule.json"
    parsed = parse_trading_schedule(json.loads(path.read_text(encoding="utf-8")), 6_000)
    assert parsed.rejected == 0
    assert len(parsed.value.sessions) == 147
    selected = tuple(
        OwnedSession(state, 5_000 + index, 6_000 + index, DataSource.STREAM)
        for index, state in enumerate(parsed.value.sessions[:6])
    )
    return OwnedSchedule(parsed.value, 7_000, OriginalTimeBasis.HOST_UTC_UNMAPPED, selected)


@contextmanager
def _count_original_constructor(kind: type[object]) -> Iterator[list[int]]:
    code = cast("FunctionType", vars(kind)["__init__"]).__code__
    monitor = sys.monitoring
    before = tuple(monitor.get_tool(index) for index in range(6))
    tool = next(index for index in range(6) if before[index] is None)
    count = [0]

    def entered(actual: CodeType, _offset: int) -> None:
        assert actual is code
        count[0] += 1

    monitor.use_tool_id(tool, "checked-market-copy-original-constructor")
    try:
        assert monitor.get_events(tool) == 0
        assert monitor.register_callback(tool, monitor.events.PY_START, entered) is None
        monitor.set_local_events(tool, code, monitor.events.PY_START)
        yield count
    finally:
        monitor.set_local_events(tool, code, 0)
        monitor.register_callback(tool, monitor.events.PY_START, None)
        monitor.free_tool_id(tool)
        assert tuple(monitor.get_tool(index) for index in range(6)) == before


@pytest.mark.parametrize("subject", ["instrument", "schedule"])
@pytest.mark.parametrize("wrapped", [False, True])
def test_checked_copy_detaches_full_values_with_exact_original_constructor_count(
    subject: str, wrapped: bool
) -> None:
    value: OwnedInstrument | OwnedSchedule
    offered: object
    terminal: type[object]
    if subject == "instrument":
        value = _instrument()
        offered = (
            _InstrumentUpdate(InstrumentKey(ContractVenue.USD_M, "BTCUSDT"), value)
            if wrapped
            else value
        )
        terminal = SymbolSnapshot
    else:
        value = _schedule()
        offered = _ScheduleUpdate(value) if wrapped else value
        terminal = TradingSchedule
    with _count_original_constructor(terminal) as count:
        copied = _copy_market_value(offered, type(offered))
    # The original checked constructor alone validates and detaches the complete value.
    assert count[0] == 1
    assert type(copied) is type(offered)
    assert copied == offered
    assert copied is not offered


def test_original_and_independent_capture_cannot_mutate_each_others_contract_or_mark() -> None:
    value = _instrument()
    copied = _copy_market_value(value, OwnedInstrument)
    expected_record = copied.snapshot.record.model_dump_json()
    expected_mark = copied.snapshot.mark
    assert expected_mark is not None
    assert expected_mark.funding_rate is not None
    expected_mark_record = expected_mark.to_record()
    expected_rate = expected_mark.funding_rate.as_tuple()
    value.snapshot.record.__dict__["tick_size"] = Decimal(999)
    assert value.snapshot.mark is not None
    object.__setattr__(value.snapshot.mark, "mark", Decimal(1))
    assert copied.snapshot.record.model_dump_json() == expected_record
    held_mark = copied.snapshot.mark
    assert held_mark is not None
    assert held_mark.funding_rate is not None
    assert held_mark.to_record() == expected_mark_record
    assert held_mark.funding_rate.as_tuple() == expected_rate
    public = _copy_market_value(copied, OwnedInstrument)
    public.snapshot.record.__dict__["margin_asset"] = "OTHER"
    assert public.snapshot.mark is not None
    object.__setattr__(public.snapshot.mark, "event_ms", 2_000)
    assert copied.snapshot.record.model_dump_json() == expected_record
    assert held_mark.to_record() == expected_mark_record


def test_full_147_session_schedule_and_receipts_are_detached_in_both_directions() -> None:
    value = _schedule()
    copied = _copy_market_value(value, OwnedSchedule)
    before = tuple(state.to_record() for state in copied.schedule.sessions)
    selected = tuple(state.state.to_record() for state in copied.selected_sessions)
    object.__setattr__(value.schedule.sessions[0], "start_ms", 1)
    object.__setattr__(value.selected_sessions[0].state, "event_ms", 123)
    assert tuple(state.to_record() for state in copied.schedule.sessions) == before
    assert tuple(state.state.to_record() for state in copied.selected_sessions) == selected
    public = _copy_market_value(copied, OwnedSchedule)
    object.__setattr__(public.schedule.sessions[-1], "end_ms", 2)
    assert tuple(state.to_record() for state in copied.schedule.sessions) == before
    assert copied.accepted_mono_ns == 7_000
    assert copied.read_time_basis is OriginalTimeBasis.HOST_UTC_UNMAPPED


def test_61_distinct_contract_values_keep_every_declared_original_without_sharing() -> None:
    values = tuple(_instrument(f"ASSET{index}USDT") for index in range(61))
    copies = tuple(_copy_market_value(value, OwnedInstrument) for value in values)
    assert len(copies) == len(values) == 61
    for original, copied in zip(values, copies, strict=True):
        assert copied == original
        assert (
            copied.snapshot.record.model_dump_json() == original.snapshot.record.model_dump_json()
        )
        assert copied.snapshot.record is not original.snapshot.record
        assert copied.snapshot.mark is not original.snapshot.mark


_COLD_DEFINITION = r"""
import sys
from pathlib import Path
sys.path[:0] = [sys.argv[1], str(Path(sys.argv[1]) / 'src')]
from tests.unit.domain.test_checked_market_copy import _instrument, _schedule
from trader_domain import market_source as domain

subject, damage = sys.argv[2:]
value = _instrument() if subject == 'instrument' else _schedule()
kind = type(value)
field = 'snapshot' if subject == 'instrument' else 'schedule'
calls = []
assert '_COPY_CONTROL_CALLS' not in vars(domain)
domain._COPY_CONTROL_CALLS = calls
def donor(*args, **kwargs):
    calls.append('foreign callback')
    raise AssertionError('foreign callback executed')

def donated_code(original):
    # Preserve the actual generated frozen constructor's closure arity.
    size = len(original.__closure__ or ())
    assert size <= 32
    assignments = ''.join('    cell%d = None\n' % i for i in range(size))
    refs = ','.join('cell%d' % i for i in range(size))
    source = ('def factory():\n' + assignments +
        '    def donated(*args, **kwargs):\n'
        '        _COPY_CONTROL_CALLS.append("foreign Code")\n'
        '        held = (' + refs + ',)\n' if size else
        'def factory():\n    def donated(*args, **kwargs):\n'
        '        _COPY_CONTROL_CALLS.append("foreign Code")\n'
        '        held = ()\n')
    source += '        raise AssertionError("foreign Code executed")\n    return donated\n'
    home = {}
    exec(source, home)
    return home['factory']().__code__

before = None
try:
    if damage == 'ctor_alias':
        before = vars(kind)['__init__']
        kind.__init__ = donor
    elif damage == 'ctor_code':
        target = vars(kind)['__init__']
        before = target.__code__
        target.__code__ = donated_code(target)
    elif damage == 'slot':
        before = vars(kind)[field]
        setattr(kind, field, property(donor))
    elif damage == 'getattribute':
        assert '__getattribute__' not in vars(kind)
        kind.__getattribute__ = donor
    elif damage == 'annotation':
        before = kind.__annotations__[field]
        kind.__annotations__[field] = object
    elif damage in ('annotator_alias', 'annotator_code', 'annotation_cache_clear'):
        before = (kind.__annotate__, kind.__annotations__, vars(kind)['__annotate_func__'])
        if damage == 'annotator_alias':
            kind.__annotate__ = donor
        elif damage == 'annotator_code':
            target = kind.__annotate__
            code_before = target.__code__
            target.__code__ = donated_code(target)
        else:
            del kind.__annotations__
            assert kind.__annotate__ is None
    elif damage in ('annotation_key', 'field_map_key'):
        target = (kind.__annotations__ if damage == 'annotation_key'
            else vars(kind)['__dataclass_fields__'])
        before = tuple(target.items())
        class ForeignKey:
            def __hash__(self):
                calls.append('foreign hash')
                return hash(field)
            def __eq__(self, other):
                calls.append('foreign equality')
                raise AssertionError('foreign key equality executed')
        target.clear()
        for name, item in before:
            target[ForeignKey() if name == field else name] = item
        calls.clear()  # Fixture insertion is not the guarded subject.
    elif damage == 'field_definition':
        target = vars(kind)['__dataclass_fields__'][field]
        before = target.name
        target.name = 'foreign_field'
    elif damage in ('field_class_slot', 'field_class_type', 'field_class_getattribute'):
        target = type(vars(kind)['__dataclass_fields__'][field])
        attribute = {'field_class_slot':'name','field_class_type':'_field_type',
            'field_class_getattribute':'__getattribute__'}[damage]
        before = vars(target).get(attribute)
        setattr(target, attribute, donor if attribute == '__getattribute__' else property(donor))
    elif damage == 'helper_alias':
        before = domain._checked_fields
        domain._checked_fields = donor
    elif damage == 'helper_code':
        target = domain._checked_fields
        before = target.__code__
        target.__code__ = donated_code(target)
    elif damage == 'copier_code':
        target = domain._CHECKED_MARKET_COPY[0]
        before = target.__code__
        target.__code__ = donated_code(target)
    else:
        raise AssertionError('unknown control')
    try:
        domain._copy_market_value(value, kind)
    except TypeError as error:
        assert 'checked market' in str(error), str(error)
    else:
        raise AssertionError('changed definition adopted')
    assert calls == []
finally:
    if damage == 'ctor_alias':
        kind.__init__ = before
    elif damage in ('ctor_code','helper_code','copier_code'):
        target.__code__ = before
    elif damage == 'slot':
        setattr(kind, field, before)
    elif damage == 'getattribute':
        del kind.__getattribute__
    elif damage == 'annotation':
        kind.__annotations__[field] = before
    elif damage in ('annotator_alias', 'annotator_code', 'annotation_cache_clear'):
        if damage == 'annotator_code':
            target.__code__ = code_before
        kind.__annotate__ = before[0]
        kind.__annotations__ = before[1]
        kind.__annotate_func__ = before[2]
    elif damage in ('annotation_key', 'field_map_key'):
        target.clear()
        target.update(before)
    elif damage == 'field_definition':
        target.name = before
    elif damage in ('field_class_slot', 'field_class_type', 'field_class_getattribute'):
        if before is None:
            delattr(target, attribute)
        else:
            setattr(target, attribute, before)
    elif damage == 'helper_alias':
        domain._checked_fields = before
    del domain._COPY_CONTROL_CALLS
copied = domain._copy_market_value(value, kind)
assert copied == value
assert copied is not value
assert calls == []
"""


@pytest.mark.parametrize("subject", ["instrument", "schedule"])
@pytest.mark.parametrize(
    "damage",
    [
        "ctor_alias",
        "ctor_code",
        "slot",
        "getattribute",
        "annotation",
        "annotator_alias",
        "annotator_code",
        "annotation_cache_clear",
        "annotation_key",
        "field_map_key",
        "field_definition",
        "field_class_slot",
        "field_class_type",
        "field_class_getattribute",
        "helper_alias",
        "helper_code",
        "copier_code",
    ],
)
def test_cold_definition_drift_refuses_before_first_value_copy_and_restores(
    subject: str, damage: str
) -> None:
    from tests.support.journal_wait import FUNCTIONAL_JOURNAL_WAIT_MS  # noqa: PLC0415 -- Shared functional bound belongs to the Linux child control.
    from tests.unit.scaffold.test_hypothesis import run_bounded  # noqa: PLC0415 -- Original Linux child-session runner; pure DATA controls remain independently importable on the host.

    result = run_bounded(
        [
            sys.executable,
            "-I",
            "-B",
            "-X",
            "utf8",
            "-c",
            _COLD_DEFINITION,
            str(ROOT),
            subject,
            damage,
        ],
        cwd=ROOT,
        env=dict(os.environ),
        timeout_s=FUNCTIONAL_JOURNAL_WAIT_MS / 1000,
    )
    assert result.returncode == 0, (result.stdout, result.stderr)


@pytest.mark.parametrize("subject", ["instrument", "schedule"])
@pytest.mark.parametrize("damage", ["foreign_nested", "bool_as_int", "missing"])
def test_original_strict_fields_refuse_foreign_getters_and_restore(
    subject: str, damage: str
) -> None:
    value = _instrument() if subject == "instrument" else _schedule()
    kind = type(value)
    calls: list[str] = []

    class Foreign:
        def __getattribute__(self, name: str) -> object:
            calls.append(name)
            raise AssertionError("foreign field getter ran")

    name = (
        ("snapshot" if subject == "instrument" else "schedule")
        if damage == "foreign_nested"
        else ("tracked_since_mono_ns" if subject == "instrument" else "accepted_mono_ns")
    )
    original = getattr(value, name)
    if damage == "missing":
        object.__delattr__(value, name)
    else:
        object.__setattr__(value, name, Foreign() if damage == "foreign_nested" else True)
    error = ValueError if damage == "missing" else TypeError
    try:
        with pytest.raises(error):
            _copy_market_value(value, kind)
        assert calls == []
    finally:
        object.__setattr__(value, name, original)
    assert _copy_market_value(value, kind) == value
