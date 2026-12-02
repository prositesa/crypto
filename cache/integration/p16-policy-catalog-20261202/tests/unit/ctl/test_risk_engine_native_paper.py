"""build_risk_engine's optional native PAPER reader reaches the ORIGINAL RiskCollector hook.

The default (None) keeps the previous composition exactly; a reader is passed through unchanged
to ``RiskCollector(native_paper=...)``, whose original same-cut capture, reservation-cut equality
refusal and slot type check do the work. A non-PAPER runtime refuses a reader.
"""

import ast
import asyncio
import inspect
import textwrap

import pytest

from tests.unit.ctl.test_risk_engine_wiring import _collector_of, _engine, _rig, _runtime, _settings
from tests.unit.risk.test_paper_native_inputs import native_source
from trader.admin.ctl.virtual_account import build_risk_engine
from trader.config.settings import Settings
from trader.risk.inputs import CollectorUnavailable
from trader.risk.paper_leverage import PaperLeverageBound
from trader_domain.paper_financial import native_paper_projection
from trader_domain.risk_inputs import NativePaperSource
from trader_domain.risk_intent import RiskBook

_ORIGINAL_COLLECTOR_KEYWORDS = frozenset(
    {"venues", "operating", "clock", "terms", "offline_limits", "guards", "stage_a", "outcomes"}
)


class RecordingReader:
    """A NativePaperReader returning one fixed canonical source, counting its captures."""

    def __init__(self, source: NativePaperSource) -> None:
        self.source = source
        self.captures = 0

    def capture_source(self) -> NativePaperSource:
        self.captures += 1
        return self.source


@pytest.fixture(scope="module")
def defaults() -> Settings:
    return _settings()


def test_default_keeps_the_original_collector_arguments(defaults: Settings) -> None:
    parameters = inspect.signature(build_risk_engine).parameters
    assert list(parameters)[-1] == "native_paper"
    assert parameters["native_paper"].kind is inspect.Parameter.KEYWORD_ONLY
    assert parameters["native_paper"].default is None
    tree = ast.parse(textwrap.dedent(inspect.getsource(build_risk_engine)))
    calls = [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == "RiskCollector"
    ]
    assert len(calls) == 1
    keywords = {keyword.arg: keyword.value for keyword in calls[0].keywords}
    assert set(keywords) == _ORIGINAL_COLLECTOR_KEYWORDS | {"native_paper"}
    passed = keywords["native_paper"]
    assert isinstance(passed, ast.Name)
    assert passed.id == "native_paper"
    runtime = _runtime(book=RiskBook.PAPER)
    collector = _collector_of(_engine(defaults, runtime, _rig(runtime)))
    assert collector._native_paper_reader is None


def test_native_reader_reaches_the_original_collector_hook(defaults: Settings) -> None:
    runtime = _runtime(book=RiskBook.PAPER)
    rig = _rig(runtime)
    source = native_source()
    reader = RecordingReader(source)
    # Without an injected bound the runtime's own PaperLeverageBound is still composed.
    ports = {name: port for name, port in rig.ports.items() if name != "leverage"}
    engine = build_risk_engine(defaults, runtime, unkeyed=rig.unkeyed, native_paper=reader, **ports)
    collector = _collector_of(engine)
    assert collector._native_paper_reader is reader
    assert collector._guards.virtual == {RiskBook.PAPER: runtime.guard}
    leverage = collector._guards.virtual_leverage
    assert leverage is not None
    assert type(leverage[RiskBook.PAPER]) is PaperLeverageBound
    assert reader.captures == 0  # composition reads nothing
    snapshot = runtime.clock_bundle.repository.read(RiskBook.PAPER)
    assert snapshot is not None
    packet = asyncio.run(collector.collect(rig.intent, snapshot.stamp))
    assert reader.captures == 1
    assert packet.inputs.native_paper == source
    assert packet.inputs.accounts == native_paper_projection(source).accounts


def test_reservation_cut_mismatch_surfaces_the_original_refusal(defaults: Settings) -> None:
    runtime = _runtime(book=RiskBook.PAPER)
    rig = _rig(runtime)
    answer = asyncio.run(_engine(defaults, runtime, rig).evaluate(rig.intent))
    assert answer.verdict.dry_run is False
    snapshot = runtime.clock_bundle.repository.read(RiskBook.PAPER)
    assert snapshot is not None
    assert len(snapshot.ledger.items) == 1  # the runtime's own risk ledger now holds a reservation
    reader = RecordingReader(native_source())  # its financial cut holds none
    engine = build_risk_engine(
        defaults, runtime, unkeyed=rig.unkeyed, native_paper=reader, **rig.ports
    )
    with pytest.raises(CollectorUnavailable, match=r"reservation cuts differ"):
        asyncio.run(_collector_of(engine).collect(rig.intent, snapshot.stamp))
    assert reader.captures == 1


def test_native_reader_on_a_simulation_runtime_is_refused(defaults: Settings) -> None:
    runtime = _runtime(book=RiskBook.SIMULATION)
    rig = _rig(runtime)
    reader = RecordingReader(native_source())
    with pytest.raises(TypeError, match=r"^a native PAPER source composes only the PAPER book$"):
        build_risk_engine(defaults, runtime, unkeyed=rig.unkeyed, native_paper=reader, **rig.ports)
    assert reader.captures == 0


def test_non_reader_is_refused_by_the_collector_slot(defaults: Settings) -> None:
    runtime = _runtime(book=RiskBook.PAPER)
    rig = _rig(runtime)
    with pytest.raises(TypeError, match=r"read ports their slots name"):
        build_risk_engine(
            defaults,
            runtime,
            unkeyed=rig.unkeyed,
            native_paper=object(),  # type: ignore[arg-type]
            **rig.ports,
        )
