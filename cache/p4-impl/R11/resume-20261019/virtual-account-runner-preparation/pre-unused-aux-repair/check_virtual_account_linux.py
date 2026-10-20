"""Focused R11 flat virtual genesis and affected siblings; no phase acceptance.
Run only after root review and final actual-source/affected-test external hash freeze.
"""
from __future__ import annotations
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import subprocess
import uuid
import xml.etree.ElementTree as ET
ROOT = Path(__file__).resolve().parents[4]
HERE = Path(__file__).resolve().parent
SITE_FILE = HERE / 'runtime-clock-hooks-project-source.pth'
SITE_SHA256 = 'df0b3221da299e9908eb6bc3fda0fa69af4a221446201a4648c5ef54e14fa5af'
IMAGE = 'sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba'
TEST_MODULES = ('tests/unit/risk/test_virtual_account.py', 'tests/unit/risk/test_owned_account_source.py', 'tests/unit/ctl/test_virtual_account_wiring.py', 'tests/unit/risk/test_memory_store.py', 'tests/unit/risk/test_cash_memory.py', 'tests/unit/risk/test_memory_publication_capture.py', 'tests/unit/risk/test_owned_clock_source.py', 'tests/unit/ctl/test_clock_service.py', 'tests/unit/risk/test_market_source.py', 'tests/architecture/test_tripwires.py', 'tests/architecture/test_import_contracts.py')
EXPECTED_DESELECTION = ()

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
LABEL = 'crypto.p4.virtual-account.owner'
PRODUCTION = {'trader_domain.market_source': 'src/trader_domain/market_source.py', 'trader.risk.market_source': 'src/trader/risk/market_source.py', 'trader.risk.memory_store': 'src/trader/risk/memory_store.py', 'trader.marketdata.state': 'src/trader/marketdata/state.py', 'trader.marketdata.publisher': 'src/trader/marketdata/publisher.py', 'trader.marketdata.session': 'src/trader/marketdata/session.py', 'trader.marketdata.universe': 'src/trader/marketdata/universe.py', 'trader.marketdata.refresh': 'src/trader/marketdata/refresh.py', 'trader.marketdata.supervisor': 'src/trader/marketdata/supervisor.py', 'trader.marketdata.book_sync': 'src/trader/marketdata/book_sync.py', 'trader.marketdata.reconcile': 'src/trader/marketdata/reconcile.py', 'trader.marketdata.candle_store': 'src/trader/marketdata/candle_store.py', 'trader.marketdata.candle_keeper': 'src/trader/marketdata/candle_keeper.py', 'trader.admin.ctl.market_source': 'src/trader/admin/ctl/market_source.py', 'trader.admin.ctl.market_real_wiring': 'src/trader/admin/ctl/market_real_wiring.py', 'trader.admin.ctl.clock_service': 'src/trader/admin/ctl/clock_service.py', 'trader_domain.clock_service': 'src/trader_domain/clock_service.py', 'trader.risk.clock_source': 'src/trader/risk/clock_source.py', 'trader_domain.clock': 'src/trader_domain/clock.py', 'trader_domain.quality_publication': 'src/trader_domain/quality_publication.py', 'trader_domain.market_models': 'src/trader_domain/market_models.py', 'trader_domain.market_quality': 'src/trader_domain/market_quality.py', 'trader_domain.order_book': 'src/trader_domain/order_book.py', 'trader_domain.candles': 'src/trader_domain/candles.py', 'trader_domain.virtual_account': 'src/trader_domain/virtual_account.py', 'trader.risk.virtual_account': 'src/trader/risk/virtual_account.py', 'trader_domain.risk_inputs': 'src/trader_domain/risk_inputs.py', 'trader_domain.risk_ceilings': 'src/trader_domain/risk_ceilings.py', 'trader_domain.risk_state': 'src/trader_domain/risk_state.py', 'trader_domain.risk_book': 'src/trader_domain/risk_book.py', 'trader_domain.risk_money': 'src/trader_domain/risk_money.py', 'trader_domain.risk_reservations': 'src/trader_domain/risk_reservations.py', 'trader_domain.risk_replay': 'src/trader_domain/risk_replay.py', 'trader_domain.clock_plan': 'src/trader_domain/clock_plan.py', 'trader.risk.cash': 'src/trader/risk/cash.py', 'trader.risk.reservations': 'src/trader/risk/reservations.py', 'trader.admin.ctl.virtual_account': 'src/trader/admin/ctl/virtual_account.py', 'trader.admin.ctl.real_wiring': 'src/trader/admin/ctl/real_wiring.py', 'trader.config.settings': 'src/trader/config/settings.py', 'trader.config.rows': 'src/trader/config/rows.py', 'trader.config.bootstrap': 'src/trader/config/bootstrap.py', 'trader.config.keys': 'src/trader/config/keys.py', 'trader.config.registry': 'src/trader/config/registry.py'}
AUXILIARY = {'tests.unit.marketdata.support': 'tests/unit/marketdata/support.py', 'tests.unit.marketdata.hubkit': 'tests/unit/marketdata/hubkit.py', 'tests.unit.marketdata.hubrig': 'tests/unit/marketdata/hubrig.py', 'tests.unit.ctl.market_source_support': 'tests/unit/ctl/market_source_support.py', 'tests.unit.ctl.virtual_account_support': 'tests/unit/ctl/virtual_account_support.py', 'tests.unit.risk.test_reservation_factory': 'tests/unit/risk/test_reservation_factory.py'}
TESTS = ('tests/unit/risk/test_virtual_account.py', 'tests/unit/risk/test_owned_account_source.py', 'tests/unit/ctl/test_virtual_account_wiring.py', 'tests/unit/risk/test_memory_store.py', 'tests/unit/risk/test_cash_memory.py', 'tests/unit/risk/test_memory_publication_capture.py', 'tests/unit/risk/test_owned_clock_source.py', 'tests/unit/ctl/test_clock_service.py', 'tests/unit/risk/test_market_source.py::test_actual_financial_clock_and_market_publications_preserve_all_sibling_children', 'tests/unit/risk/test_market_source.py::test_a_real_financial_winner_during_terminal_original_copy_stales_source_without_rebase', 'tests/unit/risk/test_market_source.py::test_source_publication_stales_actual_inflight_financial_root_preparation', 'tests/unit/risk/test_market_source.py::test_latest_empty_scope_closure_preserves_actual_financial_and_clock_winners', 'tests/unit/risk/test_market_source.py::test_exact_financial_duplicate_and_minimal_reduction_need_no_new_source_pull', 'tests/architecture/test_tripwires.py::test_no_host_clock_read_outside_the_clock_module', 'tests/architecture/test_tripwires.py::test_step_1b_scope_law_holds_in_src', 'tests/architecture/test_tripwires.py::test_no_import_time_side_effect_and_no_mutable_global_in_src', 'tests/architecture/test_import_contracts.py::test_the_real_tree_keeps_every_contract', 'tests/architecture/test_import_contracts.py::test_the_linter_analysed_the_whole_source_tree')
NEW_FILES = frozenset(('src/trader_domain/virtual_account.py', 'src/trader/risk/virtual_account.py', 'src/trader/admin/ctl/virtual_account.py', 'tests/unit/risk/test_virtual_account.py', 'tests/unit/risk/test_owned_account_source.py', 'tests/unit/ctl/test_virtual_account_wiring.py', 'tests/unit/ctl/virtual_account_support.py'))
PINNED_FILES = ('src/trader_domain/market_source.py', 'src/trader/risk/market_source.py', 'src/trader/risk/memory_store.py', 'src/trader/marketdata/state.py', 'src/trader/marketdata/publisher.py', 'src/trader/marketdata/session.py', 'src/trader/marketdata/universe.py', 'src/trader/marketdata/refresh.py', 'src/trader/marketdata/supervisor.py', 'src/trader/marketdata/book_sync.py', 'src/trader/marketdata/reconcile.py', 'src/trader/marketdata/candle_store.py', 'src/trader/marketdata/candle_keeper.py', 'src/trader/admin/ctl/market_source.py', 'src/trader/admin/ctl/market_real_wiring.py', 'src/trader/admin/ctl/clock_service.py', 'src/trader_domain/clock_service.py', 'src/trader/risk/clock_source.py', 'src/trader_domain/clock.py', 'src/trader_domain/quality_publication.py', 'src/trader_domain/market_models.py', 'src/trader_domain/market_quality.py', 'src/trader_domain/order_book.py', 'src/trader_domain/candles.py', 'src/trader_domain/virtual_account.py', 'src/trader/risk/virtual_account.py', 'src/trader_domain/risk_inputs.py', 'src/trader_domain/risk_ceilings.py', 'src/trader_domain/risk_state.py', 'src/trader_domain/risk_book.py', 'src/trader_domain/risk_money.py', 'src/trader_domain/risk_reservations.py', 'src/trader_domain/risk_replay.py', 'src/trader_domain/clock_plan.py', 'src/trader/risk/cash.py', 'src/trader/risk/reservations.py', 'src/trader/admin/ctl/virtual_account.py', 'src/trader/admin/ctl/real_wiring.py', 'src/trader/config/settings.py', 'src/trader/config/rows.py', 'src/trader/config/bootstrap.py', 'src/trader/config/keys.py', 'src/trader/config/registry.py', 'tests/unit/marketdata/support.py', 'tests/unit/marketdata/hubkit.py', 'tests/unit/marketdata/hubrig.py', 'tests/unit/ctl/market_source_support.py', 'tests/unit/ctl/virtual_account_support.py', 'tests/unit/risk/test_reservation_factory.py', 'tests/unit/risk/test_virtual_account.py', 'tests/unit/risk/test_owned_account_source.py', 'tests/unit/ctl/test_virtual_account_wiring.py', 'tests/unit/risk/test_memory_store.py', 'tests/unit/risk/test_cash_memory.py', 'tests/unit/risk/test_memory_publication_capture.py', 'tests/unit/risk/test_owned_clock_source.py', 'tests/unit/ctl/test_clock_service.py', 'tests/unit/risk/test_market_source.py', 'tests/architecture/test_tripwires.py', 'tests/architecture/test_import_contracts.py')

def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()

def write_new(path: Path, value: object) -> None:
    with path.open('x', encoding='utf-8', newline='\n') as stream:
        json.dump(value, stream, indent=2)
        stream.write('\n')

def captured(command: list[str], timeout: int=30) -> dict[str, object]:
    done = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, encoding='utf-8', errors='backslashreplace', timeout=timeout, check=False)
    return {'command': command, 'exit': done.returncode, 'stdout': done.stdout, 'stderr': done.stderr}

def owned_remove(container: str, owner_run_id: str, folder: Path) -> dict[str, object]:
    inspected = captured(['docker', 'inspect', container])
    write_new(folder / ('cleanup-inspect-' + container[:12] + '.json'), inspected)
    if inspected['exit'] != 0:
        raise RuntimeError('cannot verify owned container before removal')
    rows = json.loads(str(inspected['stdout']))
    if len(rows) != 1 or rows[0]['Id'] != container:
        raise RuntimeError('container identity changed; no removal')
    if rows[0]['Config']['Labels'].get(LABEL) != owner_run_id:
        raise RuntimeError('container owner mismatch; no removal')
    if rows[0]['Image'] != IMAGE:
        raise RuntimeError('container image mismatch; no removal')
    result = captured(['docker', 'rm', '-f', container])
    write_new(folder / ('cleanup-rm-' + container[:12] + '.json'), result)
    if result['exit'] != 0 or str(result['stdout']).strip() != container:
        raise RuntimeError('owned container cleanup failed or returned a different ID')
    # These checks describe completed execution; they never prevent owned cleanup
    # of a still-running timed-out process.
    request = json.loads((folder / 'request.json').read_bytes())
    image = json.loads((folder / 'image.json').read_bytes())[0]
    row = rows[0]
    command = request['command']
    expected_mounts = []
    for index, word in enumerate(command):
        if word != '--mount':
            continue
        parts = dict(part.split('=', 1) if '=' in part else (part, True)
                     for part in command[index + 1].split(','))
        expected_mounts.append((parts['source'].replace('\\', '/').casefold(),
                                parts['target'], bool(parts.get('readonly', False))))
    actual_mounts = [(mount['Source'].replace('\\', '/').casefold(),
                      mount['Target'], bool(mount.get('ReadOnly', False)))
                     for mount in row['HostConfig']['Mounts'] if mount['Type'] == 'bind']
    expected_command = command[command.index(IMAGE) + 1:]
    state = row['State']
    result['execution_proof'] = {
        'state': state,
        'command_matches': row['Config']['Cmd'] == expected_command,
        'mounts_match': len(row['HostConfig']['Mounts']) == 3
                         and sorted(actual_mounts) == sorted(expected_mounts),
        'network_none': row['HostConfig']['NetworkMode'] == 'none',
        'user_matches_image': row['Config']['User'] == image['Config']['User'],
        'working_directory': row['Config']['WorkingDir'] == '/repo',
        'tmpfs_matches': row['HostConfig']['Tmpfs'] == {
            '/tmp': 'rw,mode=1777', '/repo/.cache': 'rw,mode=1777'},
        'stopped': state['Status'] == 'exited' and state['Running'] is False
                   and state['Pid'] == 0 and state['OOMKilled'] is False,
        'cleanup_exact_id': str(result['stdout']).strip() == container,
    }
    return result

def linux(expected: dict[str, str], folder: Path, owner_run_id: str, log: object) -> dict[str, object]:
    image_command = ['docker', 'image', 'inspect', IMAGE]
    try:
        image = captured(image_command)
    except subprocess.TimeoutExpired as exc:
        write_new(folder / 'image-inspect.json', {'command': image_command, 'exit': None, 'timeout_seconds': exc.timeout, 'stdout': exc.stdout.decode('utf-8', errors='backslashreplace') if isinstance(exc.stdout, bytes) else exc.stdout, 'stderr': exc.stderr.decode('utf-8', errors='backslashreplace') if isinstance(exc.stderr, bytes) else exc.stderr, 'error': 'TimeoutExpired'})
        raise
    write_new(folder / 'image-inspect.json', image)
    if image['exit'] != 0:
        raise RuntimeError('Docker image inspect failed; raw result preserved; no pull permitted')
    image_rows = json.loads(str(image['stdout']))
    if len(image_rows) != 1 or image_rows[0]['Id'] != IMAGE:
        raise RuntimeError('actual image identity differs')
    write_new(folder / 'image.json', image_rows)
    child = "import hashlib, importlib, json, os, platform, sys\nfrom pathlib import Path\nfolder = Path(sys.argv[1])\ninputs = json.loads((folder / 'inputs.json').read_bytes())\nexpected, production, auxiliary = inputs['expected'], inputs['production'], inputs['auxiliary']\ntests, test_modules = inputs['tests'], set(inputs['test_modules'])\nexpected_deselection = inputs['expected_deselection']\nassert test_modules == {node.split('::')[0] for node in tests}\nis_linux = sys.platform == 'linux'\nroot = Path('/repo') if is_linux else Path.cwd()\nassert platform.python_version() == ('3.14.8' if is_linux else '3.14.6')\nassert sys.platform == ('linux' if is_linux else 'win32')\nassert sys.dont_write_bytecode and not Path(sys.pycache_prefix).exists()\nassert sys.pycache_prefix == ('/tmp/virtual-account-pycache' if is_linux else str(folder / 'fresh-cache'))\nif is_linux:\n    assert (os.getuid(), os.getgid()) == (1000, 1000)\n    assert Path(sys.executable).resolve() == Path('/opt/venv/bin/python').resolve()\n    assert Path('/opt/venv/lib/python3.14/site-packages/r11-clock-hooks-project.pth').read_bytes() == b'/repo/src\\n'\nsys.path[:0] = [str(root / 'src'), str(root)]\nproof = {'python':sys.version,'platform':sys.platform,'executable':sys.executable,\n         'pycache_prefix':sys.pycache_prefix,'production':{},'auxiliary':{},\n         'collected':[],'deselected':[],'test_modules':{}}\nif is_linux:\n    proof.update(uid=os.getuid(),gid=os.getgid())\nfor name, relative in production.items():\n    module = importlib.import_module(name)\n    origin = Path(module.__file__).resolve()\n    assert origin == root / relative\n    digest = hashlib.sha256(origin.read_bytes()).hexdigest()\n    assert digest == expected[relative]\n    proof['production'][name] = {'path':str(origin),'sha256':digest}\ndef write_new(name, value):\n    with (folder / name).open('x',encoding='utf-8',newline='\\n') as stream:\n        json.dump(value,stream,indent=2)\n        stream.write('\\n')\nimport pytest\nclass Proof:\n    def pytest_deselected(self, items):\n        proof['deselected'].extend(item.nodeid for item in items)\n    def pytest_collection_finish(self, session):\n        from hypothesis import settings\n        active = settings()\n        assert active.max_examples == 500 and active.derandomize and active.database is None and active.deadline is None\n        proof['hypothesis'] = {'max_examples':active.max_examples,'derandomize':active.derandomize,'database_none':active.database is None,'deadline_none':active.deadline is None}\n        for item in session.items:\n            origin = Path(item.module.__file__).resolve()\n            relative = origin.relative_to(root).as_posix()\n            assert relative in test_modules\n            digest = hashlib.sha256(origin.read_bytes()).hexdigest()\n            assert digest == expected[relative]\n            proof['test_modules'][relative] = {'path':str(origin),'sha256':digest}\n            proof['collected'].append(item.nodeid)\n        for name, relative in auxiliary.items():\n            module = sys.modules.get(name)\n            assert module is not None, name\n            origin = Path(module.__file__).resolve()\n            assert origin == root / relative\n            digest = hashlib.sha256(origin.read_bytes()).hexdigest()\n            assert digest == expected[relative]\n            proof['auxiliary'][name] = {'path':str(origin),'sha256':digest}\n        assert set(proof['test_modules']) == test_modules and proof['collected']\n        assert proof['deselected'] == expected_deselection\n        write_new('collection.json', proof)\ncode = None\ntry:\n    code = pytest.main(['-q','-p','no:cacheprovider','--basetemp='+str(folder/'tmp'),\n                       '--junitxml='+str(folder/'tests.xml'),'-o','faulthandler_timeout=60',\n                       *('--deselect='+node for node in expected_deselection),*tests],plugins=[Proof()])\nfinally:\n    proof['pytest_exit'] = None if code is None else int(code)\n    proof['source_hashes_after'] = {name:hashlib.sha256((root/name).read_bytes()).hexdigest() for name in expected}\n    write_new('imports.json' if is_linux else 'identity.json', proof)\nassert proof['source_hashes_after'] == expected\nraise SystemExit(code)\n"
    with (folder / 'child.py').open('x', encoding='utf-8', newline='\n') as stream:
        stream.write(child)
    write_new(folder / 'inputs.json', {'expected': expected, 'production': PRODUCTION, 'auxiliary': AUXILIARY, 'tests': TESTS, 'test_modules': TEST_MODULES, 'expected_deselection': EXPECTED_DESELECTION})
    inputs_bytes = (folder / 'inputs.json').read_bytes()
    name = 'crypto-p4-virtual-account-' + owner_run_id
    command = ['docker', 'create', '--name', name, '--label', LABEL + '=' + owner_run_id, '--network', 'none', '--pull=never', '--tmpfs', '/tmp:rw,mode=1777', '--tmpfs', '/repo/.cache:rw,mode=1777', '-e', 'HYPOTHESIS_PROFILE=gate', '-e', 'PYTHONDONTWRITEBYTECODE=1', '-e', 'PYTHONHASHSEED=1', '-e', 'PYTHONUTF8=1', '-e', 'TZ=UTC', '-e', 'LANG=C.UTF-8', '--mount', f'type=bind,source={ROOT},target=/repo,readonly', '--mount', f'type=bind,source={folder},target=/evidence', '--mount', f'type=bind,source={SITE_FILE},target=/opt/venv/lib/python3.14/site-packages/r11-clock-hooks-project.pth,readonly', '-w', '/repo', IMAGE, '/opt/venv/bin/python', '-I', '-B', '-X', 'pycache_prefix=/tmp/virtual-account-pycache', '/evidence/child.py', '/evidence']
    command_units = len(subprocess.list2cmdline(command).encode('utf-16-le')) // 2 + 1
    if command_units > 32767:
        raise RuntimeError('Docker command exceeds CreateProcess limit; nothing created')
    write_new(folder / 'request.json', {'command_utf16_units': command_units, 'command': command, 'owner_run_id': owner_run_id, 'image': IMAGE, 'scope': 'Flat virtual-account genesis and finite affected siblings only; no guard, settlement, full69, ENTRY, durable recovery or fullR11 acceptance'})
    try:
        created = captured(command)
    except subprocess.TimeoutExpired:
        recovered = captured(['docker', 'inspect', name])
        write_new(folder / 'create-timeout-inspect.json', recovered)
        if recovered['exit'] == 0:
            rows = json.loads(str(recovered['stdout']))
            if len(rows) != 1 or rows[0]['Config']['Labels'].get(LABEL) != owner_run_id:
                raise RuntimeError('ambiguous create ownership; no removal')
            write_new(folder / 'create-timeout-cleanup.json', owned_remove(rows[0]['Id'], owner_run_id, folder))
        raise
    write_new(folder / 'create.json', created)
    if created['exit'] != 0:
        raise RuntimeError('create failed; no name-based cleanup is authorized')
    container = str(created['stdout']).strip()
    if not re.fullmatch('[0-9a-f]{64}', container):
        raise RuntimeError('create did not return an exact owned container ID')
    result: dict[str, object] = {'container_id': container}
    try:
        done = subprocess.run(['docker', 'start', '-a', container], cwd=ROOT, stdout=log, stderr=subprocess.STDOUT, timeout=1500, check=False)
        result['exit'] = done.returncode
    finally:
        try:
            result['cleanup'] = owned_remove(container, owner_run_id, folder)
        finally:
            write_new(folder / 'container.json', result)
    proof = json.loads((folder / 'imports.json').read_bytes())
    tree = ET.parse(folder / 'tests.xml')
    cases = list(tree.iter('testcase'))
    counts = {key: len(tree.findall('.//' + tag)) for key, tag in [('failures', 'failure'), ('errors', 'error'), ('skipped', 'skipped')]}
    counts['tests'] = len(cases)
    result['junit_counts'] = counts
    result['collected_nodeids'] = proof['collected']
    xml_ids = [case.attrib['classname'].replace('.', '/') + '.py::' + case.attrib['name'] for case in cases]
    exact_cases = len(set(proof['collected'])) == counts['tests'] > 0 and len(set(xml_ids)) == counts['tests'] and (sorted(xml_ids) == sorted(proof['collected']))
    collection = json.loads((folder / 'collection.json').read_bytes())
    exact_cases = (exact_cases and proof['collected'] == collection['collected']
                   and proof['deselected'] == collection['deselected'] == list(EXPECTED_DESELECTION)
                   and proof['source_hashes_after'] == expected)
    result['identities_complete'] = exact_cases
    result['inputs_unchanged'] = (folder / 'inputs.json').read_bytes() == inputs_bytes
    execution = result['cleanup']['execution_proof']
    result['container_execution_verified'] = (
        all(execution[key] for key in ('command_matches', 'mounts_match', 'network_none',
            'user_matches_image', 'working_directory', 'tmpfs_matches', 'stopped', 'cleanup_exact_id'))
        and execution['state']['ExitCode'] == result['exit'])
    result['pytest_success'] = result['exit'] == proof['pytest_exit'] == 0
    result['complete'] = result['pytest_success'] and result['container_execution_verified'] and result['inputs_unchanged'] and exact_cases and (counts['failures'] == counts['errors'] == counts['skipped'] == 0)
    return result

def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--canonical-freeze', required=True)
    parser.add_argument('--pins', required=True, help='reviewed JSON object of exact actual-source/affected-test SHA256s')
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
    assert SITE_FILE.is_file() and (not SITE_FILE.is_symlink()) and (not SITE_FILE.is_junction())
    assert sha(SITE_FILE.read_bytes()) == SITE_SHA256
    pin_path = Path(args.pins).resolve(strict=True)
    if not pin_path.is_relative_to(ROOT) or pin_path.is_symlink() or (not pin_path.is_file()):
        raise RuntimeError('pins must be a regular explicit project file')
    pin_bytes = pin_path.read_bytes()
    expected = json.loads(pin_bytes)
    if not isinstance(expected, dict) or set(expected) != set(PINNED_FILES):
        raise RuntimeError('exact actual-source/affected-test freeze pins required')
    if not all((isinstance(value, str) and re.fullmatch('[0-9a-f]{64}', value) for value in expected.values())):
        raise RuntimeError('invalid frozen SHA256')
    before = inventory()
    if any((before[path] != value for path, value in expected.items())):
        raise RuntimeError('reviewed source/test pins differ; nothing run')
    owner_run_id = uuid.uuid4().hex
    folder = HERE / ('virtual-account-import-recheck-linux-' + owner_run_id)
    folder.mkdir(exist_ok=False)
    started = datetime.now(timezone.utc).isoformat()
    result = {}
    error = None
    try:
        with (folder / 'run.log').open('x', encoding='utf-8', newline='\n') as log:
            result = linux(expected, folder, owner_run_id, log)
    except Exception as exc:
        error = {'type': type(exc).__name__, 'message': str(exc)}
    try:
        after = inventory()
        pins_unchanged = pin_path.read_bytes() == pin_bytes
    except Exception as exc:
        after = None
        pins_unchanged = False
        error = {'type': type(exc).__name__, 'message': str(exc)}
    site_unchanged = False
    canonical_file_unchanged = False
    try:
        site_unchanged = sha(SITE_FILE.read_bytes()) == SITE_SHA256
        canonical_file_unchanged = canonical_path.read_bytes() == canonical_bytes
    except Exception as exc:
        error = {'type': type(exc).__name__, 'message': str(exc)}
    complete = canonical_file_unchanged and before == canonical and bool(result.get('complete')) and (error is None) and (before == after) and pins_unchanged and site_unchanged
    receipt = {'schema': 'virtual-account-linux-focused-v1', 'scope': 'Flat virtual-account genesis and finite affected siblings only; no guard, settlement, full69, ENTRY, durable recovery or fullR11 acceptance', 'started_utc': started, 'finished_utc': datetime.now(timezone.utc).isoformat(), 'helper_sha256': sha(Path(__file__).read_bytes()), 'expected': expected, 'tests': TESTS, 'site_path_file': str(SITE_FILE), 'site_path_sha256': SITE_SHA256, 'site_file_unchanged': site_unchanged, 'expected_deselection': list(EXPECTED_DESELECTION), 'pins_file_sha256': sha(pin_bytes), 'pins_file_unchanged': pins_unchanged, 'canonical_freeze_sha256': sha(canonical_bytes), 'canonical_freeze_unchanged': canonical_file_unchanged, 'hashes_before': before, 'hashes_after': after, 'watched_count': len(before), 'files_unchanged': before == after, 'error': error, 'result': result, 'focused_acceptance': complete, 'phase_acceptance': False}
    write_new(folder / 'receipt.json', receipt)
    print(json.dumps({'receipt': str(folder / 'receipt.json'), 'complete': complete, 'error': error}))
    return 0 if complete else 1
if __name__ == '__main__':
    raise SystemExit(main())
