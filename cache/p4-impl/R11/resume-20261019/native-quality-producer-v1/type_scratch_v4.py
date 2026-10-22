"""Explicit pure-math scratch typing, separate from the actual native producer."""
from pathlib import Path

HERE = Path(__file__).resolve().parent
path = HERE / 'candidates-v4/src/trader/marketdata/publisher.py'
text = path.read_text()
text = text.replace('from typing import Final, Protocol', 'from typing import TYPE_CHECKING, Final, Protocol, cast')
text = text.replace('from trader_domain.contract_family import ContractVenue', 'from trader_domain.contract_family import ContractRecord, ContractVenue')
text = text.replace('from trader.marketdata.state import MarketStateStore', 'from trader.marketdata.state import MarketStateStore, SymbolLinks')
text = text.replace('    BookFacts,', '    ActivityRate,\n    LatencyTracker,\n    SampleWindow,\n    _Track,\n    BookFacts,', 1)
text = text.replace('    LegacyQualityTime,', '''    NativeQualityPassPublication, NativeQualityTime, NativeQualityUnavailableError,
    _NativeQualityRaw, _NativeQualityHistory, _NativeTrack, _copy_native_history,
    LegacyQualityTime,''', 1)
text = text.replace('from collections.abc import', 'from collections import deque\nfrom collections.abc import', 1)
text = text.replace('PUBLISH_PERIOD_NS: Final', '''if TYPE_CHECKING:
    from trader.admin.ctl.market_source import BinanceMarketSource

PUBLISH_PERIOD_NS: Final''', 1)
text = text.replace('    def _produce_native_quality(self, bridge):', '    def _produce_native_quality(self, bridge: "BinanceMarketSource") -> NativeQualityPassPublication | None:')
text = text.replace('        from trader.admin.ctl.market_source import _NQ_RUN, BinanceMarketSource',
                    '        from trader.admin.ctl.market_source import _NQ_RUN, BinanceMarketSource  # noqa: PLC0415 - cyclic original bridge')
text = text.replace('        from trader_domain.quality_publication import NativeQualityUnavailableError\n', '')
text = text.replace('    def __init__(self, raw: object) -> None:', '    def __init__(self, raw: _NativeQualityRaw) -> None:')
text = text.replace('    def admission(self, record: object, now: int) -> Admission:', '    def admission(self, record: ContractRecord, now: int) -> Admission:')
text = text.replace('    def links(self, symbol: str) -> object:', '    def links(self, symbol: str) -> SymbolLinks:')
text = text.replace('def _evaluate_native_quality(raw: object, original: object, time: object) -> tuple[object, object]:', '''def _evaluate_native_quality(
    raw: _NativeQualityRaw, original: _NativeQualityHistory, time: NativeQualityTime,
) -> tuple[NativeQualityPassPublication, _NativeQualityHistory]:''')
# Only new scratch functions contain these local acyclic imports.
import ast
tree = ast.parse(text)
lines = text.splitlines(keepends=True)
for node in sorted(ast.walk(tree), key=lambda n: getattr(n, 'lineno', 0), reverse=True):
    if isinstance(node, (ast.Import, ast.ImportFrom)) and node.col_offset:
        if node.lineno > next(n.lineno for n in tree.body if isinstance(n, ast.ClassDef) and n.name == '_NativeFrozenPorts'):
            if isinstance(node, ast.ImportFrom) and node.module == 'trader_domain.market_quality' and any(a.name == 'evaluate_admission' for a in node.names):
                continue
            if isinstance(node, ast.ImportFrom) and node.module == 'trader.marketdata.reconcile':
                continue
            del lines[node.lineno - 1:node.end_lineno]
text = ''.join(lines)
text = text.replace('    work = _NativeEvaluation()', '    work = cast("VerdictPublisher", _NativeEvaluation())')
text = text.replace('    work._store = work._tracker = work._books = ports', '''    work._store = cast("MarketStateStore", ports)
    work._tracker = cast("UniverseTracker", ports)
    work._books = ports''')
path.write_bytes(text.encode())
