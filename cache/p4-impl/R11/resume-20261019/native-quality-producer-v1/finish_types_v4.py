"""Close draft typing and annotate only intentional fixed private protocols."""
from pathlib import Path
import json

HERE = Path(__file__).resolve().parent
SOURCE = HERE / 'candidates-v4'
path = SOURCE / 'src/trader/admin/ctl/market_source.py'
text = path.read_text()
text = text.replace('        publisher: VerdictPublisher,\n        invocation: _ProducerInvocation,', '        invocation: _ProducerInvocation,')
text = text.replace('self._native_quality_prepared(publisher, invocation)', 'self._native_quality_prepared(invocation)')
text = text.replace('        expected = invocation.expected_root\n        if expected is None or expected.market is None:',
                    '        expected = cast("_Root | None", invocation.expected_root)\n        if expected is None or expected.market is None:')
text = text.replace('        reading = _READ_BRACKET(self._bundle._clock)\n        plan = compile_clock_plan(\n            expected.clock.snapshot,',
                    '''        clock = self._bundle._clock
        if type(clock) is not SystemClock:
            raise NativeQualityUnavailableError("native SystemClock is required")
        reading = _READ_BRACKET(clock)
        plan = compile_clock_plan(
            expected.clock.snapshot,''')
text = text.replace('        candidate = None\n        try:\n            prepared = self._native_quality_prepared',
                    '        candidate: tuple[_ProducerInvocation, _NativeQualityUpdate] | None = None\n        try:\n            prepared = self._native_quality_prepared')
text = text.replace('        if name == "__dict__":\n            raw = descriptor.__get__',
                    '        if name == "__dict__" and type(descriptor) is GetSetDescriptorType:\n            raw = descriptor.__get__')
text = text.replace('    reconnects = []\n', '    reconnects: list[int] = []\n')
path.write_bytes(text.encode())
path = SOURCE / 'src/trader/marketdata/publisher.py'
text = path.read_text().replace('from trader_domain.market_source import MarketControlKind, _SourceFamily, _SourceOperations',
                              'from trader_domain.market_source import MarketControlKind, _ProducerInvocation, _NativeQualityUpdate, _SourceFamily, _SourceOperations')
text = text.replace('        self._native_quality_candidate = None',
                    '        self._native_quality_candidate: tuple[_ProducerInvocation, _NativeQualityUpdate] | None = None')
path.write_bytes(text.encode())
path = SOURCE / 'src/trader/risk/market_source.py'
text = path.read_text().replace('            from trader.admin.ctl.market_source import _NQ_VALIDATE, BinanceMarketSource',
                              '            from trader.admin.ctl.market_source import _NQ_VALIDATE, BinanceMarketSource  # noqa: PLC0415 - cyclic native bridge validator')
path.write_bytes(text.encode())
path = SOURCE / 'src/trader_domain/quality_publication.py'
text = path.read_text().replace('len(item) != 3:', 'len(item) != _NATIVE_ACTIVITY_ARITY:')
path.write_bytes(text.encode())
path = SOURCE / 'tests/unit/ctl/test_native_quality_producer.py'
text = path.read_text().replace('from tests.unit.ctl import', 'import pytest\n\nfrom tests.unit.ctl import', 1)
text = text.replace('from trader_domain.quality_publication import NativeQualityPassPublication',
                    'from trader_domain.quality_publication import NativeQualityPassPublication, NativeQualityUnavailableError')
text = text.replace('    from trader_domain.quality_publication import NativeQualityUnavailableError\n', '').replace('    import pytest\n', '')
path.write_bytes(text.encode())
path = SOURCE / 'tests/unit/marketdata/test_native_quality_inputs.py'
text = path.read_text().replace('None, False, 2)', 'None, long_clear=False, transitions=2)').replace('None, False, 0)', 'None, long_clear=False, transitions=0)')
path.write_bytes(text.encode())
# Private access comments explain the protocol rather than disabling a file's checks.
rows = json.loads((HERE / 'static-v4-first/receipt.json').read_bytes())
for row in rows:
    path = SOURCE / row['path']
    lines = path.read_text().splitlines()
    # Locate original offending line by text; earlier edits may move its line number.
    old = (HERE / 'static-v4-first' / (str(rows.index(row)) + '.json'))
    problems = json.loads(old.read_bytes())
    for problem in problems:
        if problem['code'] != 'SLF001':
            continue
        # Read exact source substring from diagnostic location and search current lines.
        name = problem['message'].split('`')[1]
        index = problem['location']['row'] - 1
        # The main private protocol comments are attached using a fresh diagnostic below.
    path.write_bytes(('\n'.join(lines) + '\n').encode())
