"""One isolated Windows run of flat virtual genesis and affected siblings."""
from __future__ import annotations
import argparse
from datetime import UTC, datetime
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import uuid
import xml.etree.ElementTree as ET
ROOT = Path(__file__).resolve().parents[4]
HERE = Path(__file__).resolve().parent
PRODUCTION = {'trader_domain.market_source': 'src/trader_domain/market_source.py', 'trader.risk.market_source': 'src/trader/risk/market_source.py', 'trader.risk.memory_store': 'src/trader/risk/memory_store.py', 'trader.marketdata.state': 'src/trader/marketdata/state.py', 'trader.marketdata.publisher': 'src/trader/marketdata/publisher.py', 'trader.marketdata.session': 'src/trader/marketdata/session.py', 'trader.marketdata.universe': 'src/trader/marketdata/universe.py', 'trader.marketdata.refresh': 'src/trader/marketdata/refresh.py', 'trader.marketdata.supervisor': 'src/trader/marketdata/supervisor.py', 'trader.marketdata.book_sync': 'src/trader/marketdata/book_sync.py', 'trader.marketdata.reconcile': 'src/trader/marketdata/reconcile.py', 'trader.marketdata.candle_store': 'src/trader/marketdata/candle_store.py', 'trader.marketdata.candle_keeper': 'src/trader/marketdata/candle_keeper.py', 'trader.admin.ctl.market_source': 'src/trader/admin/ctl/market_source.py', 'trader.admin.ctl.clock_service': 'src/trader/admin/ctl/clock_service.py', 'trader_domain.clock_service': 'src/trader_domain/clock_service.py', 'trader.risk.clock_source': 'src/trader/risk/clock_source.py', 'trader_domain.clock': 'src/trader_domain/clock.py', 'trader_domain.quality_publication': 'src/trader_domain/quality_publication.py', 'trader_domain.market_models': 'src/trader_domain/market_models.py', 'trader_domain.market_quality': 'src/trader_domain/market_quality.py', 'trader_domain.order_book': 'src/trader_domain/order_book.py', 'trader_domain.candles': 'src/trader_domain/candles.py', 'trader_domain.virtual_account': 'src/trader_domain/virtual_account.py', 'trader.risk.virtual_account': 'src/trader/risk/virtual_account.py', 'trader_domain.risk_inputs': 'src/trader_domain/risk_inputs.py', 'trader_domain.risk_ceilings': 'src/trader_domain/risk_ceilings.py', 'trader_domain.risk_state': 'src/trader_domain/risk_state.py', 'trader_domain.risk_book': 'src/trader_domain/risk_book.py', 'trader_domain.risk_money': 'src/trader_domain/risk_money.py', 'trader_domain.risk_reservations': 'src/trader_domain/risk_reservations.py', 'trader_domain.risk_replay': 'src/trader_domain/risk_replay.py', 'trader_domain.clock_plan': 'src/trader_domain/clock_plan.py', 'trader.risk.cash': 'src/trader/risk/cash.py', 'trader.risk.reservations': 'src/trader/risk/reservations.py'}
NEW_FILES = frozenset(('src/trader_domain/virtual_account.py', 'src/trader/risk/virtual_account.py', 'src/trader/admin/ctl/virtual_account.py', 'tests/unit/risk/test_virtual_account.py', 'tests/unit/risk/test_owned_account_source.py', 'tests/unit/ctl/test_virtual_account_wiring.py', 'tests/unit/ctl/virtual_account_support.py'))
TEST_MODULES = ('tests/unit/risk/test_virtual_account.py', 'tests/unit/risk/test_owned_account_source.py', 'tests/unit/risk/test_memory_store.py', 'tests/unit/risk/test_cash_memory.py', 'tests/unit/risk/test_memory_publication_capture.py', 'tests/unit/risk/test_owned_clock_source.py', 'tests/unit/ctl/test_clock_service.py', 'tests/unit/risk/test_market_source.py')
EXPECTED_DESELECTION = ('tests/unit/risk/test_memory_store.py::test_actual_minimal_exit_bypasses_entry_lease_and_nonterminating_hold_projection',)

def inventory() -> dict[str, str]:
    raw = subprocess.check_output(['git', '-c', 'core.fsmonitor=false', 'ls-files', '-z'], cwd=ROOT)
    tracked = {name for name in raw.decode('utf-8').split('\x00') if name}
    if len(tracked - NEW_FILES) != 933:
        raise RuntimeError('expected933 canonical base paths; no partial inventory')
    result = {}
    for name in sorted(tracked | NEW_FILES):
        path = ROOT / name
        if path.is_symlink() or path.is_junction() or (not path.is_file()):
            raise RuntimeError('missing or nonregular canonical input: ' + name)
        result[name] = sha(path.read_bytes())
    if len(result) != 940:
        raise RuntimeError('expected940 canonical inputs')
    return result
AUXILIARY = {'tests.unit.marketdata.support': 'tests/unit/marketdata/support.py', 'tests.unit.marketdata.hubkit': 'tests/unit/marketdata/hubkit.py', 'tests.unit.marketdata.hubrig': 'tests/unit/marketdata/hubrig.py', 'tests.unit.ctl.market_source_support': 'tests/unit/ctl/market_source_support.py', 'tests.unit.ctl.virtual_account_support': 'tests/unit/ctl/virtual_account_support.py', 'tests.unit.risk.test_reservation_factory': 'tests/unit/risk/test_reservation_factory.py'}
TESTS = ('tests/unit/risk/test_virtual_account.py', 'tests/unit/risk/test_owned_account_source.py', 'tests/unit/risk/test_memory_store.py', 'tests/unit/risk/test_cash_memory.py', 'tests/unit/risk/test_memory_publication_capture.py', 'tests/unit/risk/test_owned_clock_source.py', 'tests/unit/ctl/test_clock_service.py', 'tests/unit/risk/test_market_source.py::test_actual_financial_clock_and_market_publications_preserve_all_sibling_children', 'tests/unit/risk/test_market_source.py::test_a_real_financial_winner_during_terminal_original_copy_stales_source_without_rebase', 'tests/unit/risk/test_market_source.py::test_source_publication_stales_actual_inflight_financial_root_preparation', 'tests/unit/risk/test_market_source.py::test_latest_empty_scope_closure_preserves_actual_financial_and_clock_winners', 'tests/unit/risk/test_market_source.py::test_exact_financial_duplicate_and_minimal_reduction_need_no_new_source_pull')
FILES = ('src/trader_domain/market_source.py', 'src/trader/risk/market_source.py', 'src/trader/risk/memory_store.py', 'src/trader/marketdata/state.py', 'src/trader/marketdata/publisher.py', 'src/trader/marketdata/session.py', 'src/trader/marketdata/universe.py', 'src/trader/marketdata/refresh.py', 'src/trader/marketdata/supervisor.py', 'src/trader/marketdata/book_sync.py', 'src/trader/marketdata/reconcile.py', 'src/trader/marketdata/candle_store.py', 'src/trader/marketdata/candle_keeper.py', 'src/trader/admin/ctl/market_source.py', 'src/trader/admin/ctl/clock_service.py', 'src/trader_domain/clock_service.py', 'src/trader/risk/clock_source.py', 'src/trader_domain/clock.py', 'src/trader_domain/quality_publication.py', 'src/trader_domain/market_models.py', 'src/trader_domain/market_quality.py', 'src/trader_domain/order_book.py', 'src/trader_domain/candles.py', 'src/trader_domain/virtual_account.py', 'src/trader/risk/virtual_account.py', 'src/trader_domain/risk_inputs.py', 'src/trader_domain/risk_ceilings.py', 'src/trader_domain/risk_state.py', 'src/trader_domain/risk_book.py', 'src/trader_domain/risk_money.py', 'src/trader_domain/risk_reservations.py', 'src/trader_domain/risk_replay.py', 'src/trader_domain/clock_plan.py', 'src/trader/risk/cash.py', 'src/trader/risk/reservations.py', 'tests/unit/marketdata/support.py', 'tests/unit/marketdata/hubkit.py', 'tests/unit/marketdata/hubrig.py', 'tests/unit/ctl/market_source_support.py', 'tests/unit/ctl/virtual_account_support.py', 'tests/unit/risk/test_reservation_factory.py', 'tests/unit/risk/test_virtual_account.py', 'tests/unit/risk/test_owned_account_source.py', 'tests/unit/risk/test_memory_store.py', 'tests/unit/risk/test_cash_memory.py', 'tests/unit/risk/test_memory_publication_capture.py', 'tests/unit/risk/test_owned_clock_source.py', 'tests/unit/ctl/test_clock_service.py', 'tests/unit/risk/test_market_source.py')

def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()

def write_new(path: Path, value: object) -> None:
    with path.open('x', encoding='utf-8', newline='\n') as stream:
        json.dump(value, stream, indent=2)
        stream.write('\n')

def pins() -> dict[str, str]:
    return {name: sha((ROOT / name).read_bytes()) for name in FILES}

def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--canonical-freeze', required=True)
    parser.add_argument('--pins', required=True)
    args = parser.parse_args()
    canonical_path = Path(args.canonical_freeze).resolve(strict=True)
    if not canonical_path.is_relative_to(ROOT) or canonical_path.is_symlink() or canonical_path.is_junction() or (not canonical_path.is_file()):
        raise RuntimeError('explicit regular project canonical freeze required')
    canonical_bytes = canonical_path.read_bytes()
    canonical = json.loads(canonical_bytes)
    if type(canonical) is not dict or len(canonical) != 940 or (not all((type(v) is str and re.fullmatch('[0-9a-f]{64}', v) for v in canonical.values()))):
        raise RuntimeError('exact940 external canonical hashes required')
    canonical_before = inventory()
    if canonical_before != canonical:
        raise RuntimeError('canonical940 differs from reviewed freeze; nothing run')
    pin_path = Path(args.pins).resolve(strict=True)
    assert pin_path.is_relative_to(ROOT) and (not pin_path.is_symlink())
    pin_bytes = pin_path.read_bytes()
    reviewed = json.loads(pin_bytes)
    assert isinstance(reviewed, dict) and set(FILES) == set(reviewed)
    expected = {name: reviewed[name] for name in FILES}
    assert all((isinstance(x, str) and re.fullmatch('[0-9a-f]{64}', x) for x in expected.values()))
    before = pins()
    assert before == expected, 'reviewed pins differ; nothing run'
    folder = HERE / ('virtual-account-windows-' + uuid.uuid4().hex)
    folder.mkdir(exist_ok=False)
    child = "import hashlib, importlib, json, os, platform, sys\nfrom pathlib import Path\nfolder = Path(sys.argv[1])\ninputs = json.loads((folder / 'inputs.json').read_bytes())\nexpected, production, auxiliary = inputs['expected'], inputs['production'], inputs['auxiliary']\ntests, test_modules = inputs['tests'], set(inputs['test_modules'])\nexpected_deselection = inputs['expected_deselection']\nassert test_modules == {node.split('::')[0] for node in tests}\nis_linux = sys.platform == 'linux'\nroot = Path('/repo') if is_linux else Path.cwd()\nassert platform.python_version() == ('3.14.8' if is_linux else '3.14.6')\nassert sys.platform == ('linux' if is_linux else 'win32')\nassert sys.dont_write_bytecode and not Path(sys.pycache_prefix).exists()\nassert sys.pycache_prefix == ('/tmp/virtual-account-pycache' if is_linux else str(folder / 'fresh-cache'))\nif is_linux:\n    assert (os.getuid(), os.getgid()) == (1000, 1000)\n    assert Path(sys.executable).resolve() == Path('/opt/venv/bin/python').resolve()\n    assert Path('/opt/venv/lib/python3.14/site-packages/r11-clock-hooks-project.pth').read_bytes() == b'/repo/src\\n'\nsys.path[:0] = [str(root / 'src'), str(root)]\nproof = {'python':sys.version,'platform':sys.platform,'executable':sys.executable,\n         'pycache_prefix':sys.pycache_prefix,'production':{},'auxiliary':{},\n         'collected':[],'deselected':[],'test_modules':{}}\nif is_linux:\n    proof.update(uid=os.getuid(),gid=os.getgid())\nfor name, relative in production.items():\n    module = importlib.import_module(name)\n    origin = Path(module.__file__).resolve()\n    assert origin == root / relative\n    digest = hashlib.sha256(origin.read_bytes()).hexdigest()\n    assert digest == expected[relative]\n    proof['production'][name] = {'path':str(origin),'sha256':digest}\ndef write_new(name, value):\n    with (folder / name).open('x',encoding='utf-8',newline='\\n') as stream:\n        json.dump(value,stream,indent=2)\n        stream.write('\\n')\nimport pytest\nclass Proof:\n    def pytest_deselected(self, items):\n        proof['deselected'].extend(item.nodeid for item in items)\n    def pytest_collection_finish(self, session):\n        from hypothesis import settings\n        active = settings()\n        assert active.max_examples == 500 and active.derandomize and active.database is None and active.deadline is None\n        proof['hypothesis'] = {'max_examples':active.max_examples,'derandomize':active.derandomize,'database_none':active.database is None,'deadline_none':active.deadline is None}\n        for item in session.items:\n            origin = Path(item.module.__file__).resolve()\n            relative = origin.relative_to(root).as_posix()\n            assert relative in test_modules\n            digest = hashlib.sha256(origin.read_bytes()).hexdigest()\n            assert digest == expected[relative]\n            proof['test_modules'][relative] = {'path':str(origin),'sha256':digest}\n            proof['collected'].append(item.nodeid)\n        for name, relative in auxiliary.items():\n            module = sys.modules.get(name)\n            assert module is not None, name\n            origin = Path(module.__file__).resolve()\n            assert origin == root / relative\n            digest = hashlib.sha256(origin.read_bytes()).hexdigest()\n            assert digest == expected[relative]\n            proof['auxiliary'][name] = {'path':str(origin),'sha256':digest}\n        assert set(proof['test_modules']) == test_modules and proof['collected']\n        assert proof['deselected'] == expected_deselection\n        write_new('collection.json', proof)\ncode = None\ntry:\n    code = pytest.main(['-q','-p','no:cacheprovider','--basetemp='+str(folder/'tmp'),\n                       '--junitxml='+str(folder/'tests.xml'),'-o','faulthandler_timeout=60',\n                       *('--deselect='+node for node in expected_deselection),*tests],plugins=[Proof()])\nfinally:\n    proof['pytest_exit'] = None if code is None else int(code)\n    proof['source_hashes_after'] = {name:hashlib.sha256((root/name).read_bytes()).hexdigest() for name in expected}\n    write_new('imports.json' if is_linux else 'identity.json', proof)\nassert proof['source_hashes_after'] == expected\nraise SystemExit(code)\n"
    with (folder / 'child.py').open('x', encoding='utf-8', newline='\n') as stream:
        stream.write(child)
    write_new(folder / 'inputs.json', {'expected': expected, 'production': PRODUCTION, 'auxiliary': AUXILIARY, 'tests': TESTS, 'test_modules': TEST_MODULES, 'expected_deselection': EXPECTED_DESELECTION})
    inputs_bytes = (folder / 'inputs.json').read_bytes()
    command = [str(ROOT / '.venv/Scripts/python.exe'), '-I', '-B', '-X', 'pycache_prefix=' + str(folder / 'fresh-cache'), str(folder / 'child.py'), str(folder)]
    command_units = len(subprocess.list2cmdline(command).encode('utf-16-le')) // 2 + 1
    if command_units > 32767:
        raise RuntimeError('Windows command exceeds CreateProcess limit; nothing run')
    receipt = {'schema': 'virtual-account-windows-focused-v1', 'utc': datetime.now(UTC).isoformat(), 'helper_sha256': sha(Path(__file__).read_bytes()), 'before': before, 'pins_sha256': sha(pin_bytes), 'command': command, 'scope': 'Flat virtual-account genesis and finite affected siblings only; no guard, settlement, full69, ENTRY, durable recovery or fullR11 acceptance'}
    env = dict(os.environ, HYPOTHESIS_PROFILE='gate', PYTHONHASHSEED='1', PYTHONUTF8='1')
    done = None
    try:
        done = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, encoding='utf-8', errors='backslashreplace', env=env, timeout=1200, check=False)
        stdout, stderr = (done.stdout, done.stderr)
        receipt['exit'] = done.returncode
    except Exception as exc:
        receipt['error'] = {'type': type(exc).__name__, 'message': str(exc)}
        stdout = getattr(exc, 'stdout', None) or ''
        stderr = getattr(exc, 'stderr', None) or ''
    for name, raw in (('stdout.txt', stdout), ('stderr.txt', stderr)):
        if isinstance(raw, bytes):
            raw = raw.decode('utf-8', errors='backslashreplace')
        with (folder / name).open('x', encoding='utf-8', newline='\n') as stream:
            stream.write(raw)
    canonical_after = None
    canonical_file_unchanged = False
    try:
        canonical_after = inventory()
        canonical_file_unchanged = canonical_path.read_bytes() == canonical_bytes
        receipt['after'] = pins()
        receipt['unchanged'] = receipt['after'] == before and pin_path.read_bytes() == pin_bytes
    except Exception as exc:
        receipt['invariance_error'] = {'type': type(exc).__name__, 'message': str(exc)}
        receipt['unchanged'] = False
    receipt['canonical_hashes_before'] = canonical_before
    receipt['canonical_hashes_after'] = canonical_after
    receipt['watched_count'] = len(canonical_before)
    receipt['canonical_freeze_sha256'] = sha(canonical_bytes)
    receipt['canonical_unchanged'] = canonical_after == canonical_before == canonical and canonical_file_unchanged
    receipt['inputs_unchanged'] = (folder / 'inputs.json').read_bytes() == inputs_bytes
    receipt['command_utf16_units'] = command_units
    counts = None
    identities = False
    identity = {}
    try:
        tree = ET.parse(folder / 'tests.xml')
        cases = list(tree.iter('testcase'))
        counts = {'tests': len(cases), **{key: len(tree.findall('.//' + tag)) for key, tag in (('failures', 'failure'), ('errors', 'error'), ('skipped', 'skipped'))}}
        identity = json.loads((folder / 'identity.json').read_bytes())
        collection = json.loads((folder / 'collection.json').read_bytes())
        xml_ids = [case.attrib['classname'].replace('.', '/') + '.py::' + case.attrib['name'] for case in cases]
        identities = len(set(identity['collected'])) == counts['tests'] > 0 and len(set(xml_ids)) == counts['tests'] and (sorted(xml_ids) == sorted(identity['collected'])) and (identity['collected'] == collection['collected']) and (identity['source_hashes_after'] == expected) and (identity['deselected'] == collection['deselected'] == list(EXPECTED_DESELECTION))
    except Exception as exc:
        receipt['proof_error'] = {'type': type(exc).__name__, 'message': str(exc)}
    receipt['expected_deselection'] = list(EXPECTED_DESELECTION)
    receipt['counts'] = counts
    receipt['identities_complete'] = identities
    receipt['pytest_success'] = bool(done is not None and done.returncode == 0 and (identity.get('pytest_exit') == 0))
    passed = bool(done is not None and done.returncode == 0 and receipt['canonical_unchanged'] and receipt['inputs_unchanged'] and receipt['unchanged'] and identities and counts and (counts['failures'] == counts['errors'] == counts['skipped'] == 0))
    receipt['passed'] = passed
    write_new(folder / 'receipt.json', receipt)
    print(json.dumps({'receipt': str(folder / 'receipt.json'), 'passed': passed, 'counts': counts}))
    return 0 if passed else 1
if __name__ == '__main__':
    raise SystemExit(main())
