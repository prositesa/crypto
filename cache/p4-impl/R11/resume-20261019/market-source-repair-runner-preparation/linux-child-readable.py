import hashlib, importlib, json, os, platform, sys
from pathlib import Path
sys.path[:0] = ['/repo/src', '/repo']
auxiliary = json.loads(sys.argv[3])
expected = json.loads(sys.argv[1])
tests = json.loads(sys.argv[2])
test_modules = {node.split('::')[0] for node in tests}
assert platform.python_version() == '3.14.8' and sys.platform == 'linux'
assert (os.getuid(), os.getgid()) == (1000, 1000)
assert Path(sys.executable).resolve() == Path('/opt/venv/bin/python').resolve()
assert sys.dont_write_bytecode and sys.pycache_prefix == '/tmp/market-source-repair-pycache'
assert not Path(sys.pycache_prefix).exists()
proof = {'python': sys.version, 'platform': sys.platform, 'machine': platform.machine(), 'uid': os.getuid(), 'gid': os.getgid(), 'executable': sys.executable, 'pycache_prefix': sys.pycache_prefix, 'production': {}, 'auxiliary': {}, 'collected': [], 'deselected': [], 'test_modules': {}}
for name, path in [('trader_domain.market_source', 'src/trader_domain/market_source.py'), ('trader.risk.market_source', 'src/trader/risk/market_source.py'), ('trader.risk.memory_store', 'src/trader/risk/memory_store.py'), ('trader.marketdata.state', 'src/trader/marketdata/state.py'), ('trader.marketdata.publisher', 'src/trader/marketdata/publisher.py'), ('trader.marketdata.session', 'src/trader/marketdata/session.py'), ('trader.marketdata.universe', 'src/trader/marketdata/universe.py'), ('trader.marketdata.refresh', 'src/trader/marketdata/refresh.py'), ('trader.marketdata.supervisor', 'src/trader/marketdata/supervisor.py'), ('trader.marketdata.book_sync', 'src/trader/marketdata/book_sync.py'), ('trader.marketdata.reconcile', 'src/trader/marketdata/reconcile.py'), ('trader.marketdata.candle_store', 'src/trader/marketdata/candle_store.py'), ('trader.marketdata.candle_keeper', 'src/trader/marketdata/candle_keeper.py'), ('trader.admin.ctl.market_source', 'src/trader/admin/ctl/market_source.py'), ('trader.admin.ctl.market_real_wiring', 'src/trader/admin/ctl/market_real_wiring.py'), ('trader.admin.ctl.clock_service', 'src/trader/admin/ctl/clock_service.py'), ('trader_domain.clock_service', 'src/trader_domain/clock_service.py'), ('trader.risk.clock_source', 'src/trader/risk/clock_source.py'), ('trader_domain.clock', 'src/trader_domain/clock.py'), ('trader_domain.quality_publication', 'src/trader_domain/quality_publication.py'), ('trader_domain.market_models', 'src/trader_domain/market_models.py'), ('trader_domain.market_quality', 'src/trader_domain/market_quality.py'), ('trader_domain.order_book', 'src/trader_domain/order_book.py'), ('trader_domain.candles', 'src/trader_domain/candles.py')]:
    module = importlib.import_module(name)
    actual = Path(module.__file__).resolve()
    assert actual == Path('/repo') / path
    digest = hashlib.sha256(actual.read_bytes()).hexdigest()
    assert digest == expected[path]
    proof['production'][name] = {'path': str(actual), 'sha256': digest}
assert Path('/opt/venv/lib/python3.14/site-packages/r11-clock-hooks-project.pth').read_bytes() == b'/repo/src\n'
import pytest

class Proof:

    def pytest_deselected(self, items):
        proof['deselected'].extend((item.nodeid for item in items))

    def pytest_collection_finish(self, session):
        from hypothesis import settings
        active = settings()
        assert active.max_examples == 500 and active.derandomize and (active.database is None) and (active.deadline is None)
        proof['hypothesis'] = {'max_examples': active.max_examples, 'derandomize': active.derandomize, 'database_none': active.database is None, 'deadline_none': active.deadline is None}
        for item in session.items:
            path = Path(item.module.__file__).resolve()
            relative = path.relative_to('/repo').as_posix()
            assert relative in test_modules
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            assert digest == expected[relative]
            proof['test_modules'][relative] = {'path': str(path), 'sha256': digest}
            proof['collected'].append(item.nodeid)
        for module_name, relative in auxiliary.items():
            module = sys.modules.get(module_name)
            assert module is not None, module_name
            origin = Path(module.__file__).resolve()
            assert origin == Path('/repo') / relative
            digest = hashlib.sha256(origin.read_bytes()).hexdigest()
            assert digest == expected[relative]
            proof['auxiliary'][module_name] = {'path': str(origin), 'sha256': digest}
        assert set(proof['test_modules']) == test_modules and proof['collected']
        assert proof['deselected'] == []
code = pytest.main(['-q', '-p', 'no:cacheprovider', '--basetemp=/tmp/market-source-pytest', '--junitxml=/evidence/tests.xml', *tests], plugins=[Proof()])
proof['pytest_exit'] = int(code)
proof['source_hashes_after'] = {p: hashlib.sha256((Path('/repo') / p).read_bytes()).hexdigest() for p in expected}
assert proof['source_hashes_after'] == expected
with Path('/evidence/imports.json').open('x', encoding='utf-8') as stream:
    json.dump(proof, stream, indent=2)
raise SystemExit(code)
