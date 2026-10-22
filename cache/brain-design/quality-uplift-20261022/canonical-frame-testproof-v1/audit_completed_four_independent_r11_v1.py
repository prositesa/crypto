"""Stdlib completed-artifact review only; never imports or executes candidate code."""
import ast
import base64
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import xml.etree.ElementTree as ET

ROOT = Path('C:/Users/NSDAA/CRYPTO')
BASE = Path(__file__).resolve().parent
RUN = BASE / 'fresh-runtime/run0001'
TARGET = 'tests/unit/brain/test_framed_exchange_boundary.py'
PREFIX = TARGET + '::'
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
read = lambda p: json.loads(p.read_bytes())
packet_path = BASE / 'fresh-four-runtime-packet-v1.json'
assert sha(packet_path) == '8bb2798909c44ee3fc10cd8f8fc786be51b97a4cbc69cc80cd591eb1d0604208'
packet = read(packet_path)
old = read(BASE / 'packet.json')
assert sha(BASE / 'packet.json') == '9f314a998f7ae8ba9fe836863fc4462994ffc3b99eb40e759fcdfad2c41f76c8'
for pins, directory in ((packet['evidence_pins'], BASE), (old['evidence_pins'], BASE), (old['external_pins'], ROOT)):
    for rel, expected in pins.items():
        assert sha(directory / rel) == expected, (rel, 'artifact pin')
assert len(packet['evidence_pins']) == 66 and len(old['evidence_pins']) == 90
assert len(old['external_pins']) == 3
pins = packet['source24_pins']
assert pins == old['source_pins'] and len(pins) == 24
for folder in (BASE / 'source', RUN / 'source'):
    actual = {p.relative_to(folder).as_posix(): sha(p) for p in folder.rglob('*') if p.is_file()}
    assert actual == pins, (str(folder), 'exact source inventory')
for rel, expected in pins.items():
    if rel not in old['new2']:
        assert sha(ROOT / rel) == expected, (rel, 'original actual dependency')
assert not (RUN / 'source/tests/conftest.py').exists()
assert not (RUN / 'source/src/trader').exists()
assert not (RUN / 'source/src/trader_harness').exists()
terminal = read(RUN / 'terminal.json')
assert terminal['status'] == 'FOUR_TERMINAL_NEEDS_COMPLETED_AUDIT'
assert terminal['planned_legs'] == terminal['completed_legs'] == 4
assert terminal['source_pins'] == pins and not terminal['actual_owner_adoption']
grant = read(BASE / 'fresh-runtime-root-grant-20261022.json')
assert sha(BASE / 'fresh-runtime-root-grant-20261022.json') == packet['grant_sha256'] == terminal['grant_sha256']
assert grant['packet_sha256'] == sha(BASE / 'packet.json')
images = {'amd64': grant['image_amd64'], 'arm64': grant['image_arm64']}
args = ['--rootdir=/tmp/source', '-vv', '--strict-markers', '--strict-config', '-o', 'verbosity_assertions=2', '--junitxml=/tmp/frame-junit.xml', TARGET]
module = ast.parse((BASE / 'source' / TARGET).read_bytes())
families = [x.name for x in module.body if isinstance(x, (ast.FunctionDef, ast.AsyncFunctionDef)) and x.name.startswith('test_')]
assert len(families) == 19
assert sum(isinstance(x, ast.Assert) for x in ast.walk(module)) == 74
observed = []
common_ids = None
for index, stem in enumerate(('amd64-A', 'amd64-B', 'arm64-A', 'arm64-B')):
    arch, leg = stem.split('-')
    machine = 'x86_64' if arch == 'amd64' else 'aarch64'
    folder = RUN / stem
    receipt, start = read(folder / 'receipt.json'), read(folder / 'start.json')
    t = terminal['legs'][index]
    assert t == {'path': stem + '/receipt.json', 'exit': 0, 'receipt_sha256': sha(folder / 'receipt.json')}
    command = receipt['command']
    assert command == start['command']
    assert command[:4] == ['docker', 'run', '--rm', '--pull=never']
    assert re.fullmatch(r'frame52-[0-9a-f]{12}', command[command.index('--name') + 1])
    assert command[command.index('--platform') + 1] == 'linux/' + arch
    for flag, value in (('--network', 'none'), ('--user', '1000:1000'), ('--memory', '512m'), ('--pids-limit', '128'), ('--cap-drop', 'ALL'), ('--security-opt', 'no-new-privileges'), ('--tmpfs', '/tmp:rw,exec,mode=1777,size=268435456'), ('--workdir', '/prototype'), ('--entrypoint', '/opt/venv/bin/python')):
        assert command[command.index(flag) + 1] == value
    assert '--read-only' in command and '--privileged' not in command
    mounts = [command[n + 1] for n, arg in enumerate(command) if arg == '--mount']
    assert mounts == ['type=bind,source=' + str(RUN / 'source') + ',target=/prototype,readonly', 'type=bind,source=' + str(RUN) + ',target=/control,readonly']
    env = [command[n + 1] for n, arg in enumerate(command) if arg == '--env']
    assert env == (['PYTHONUTF8=0', 'LC_ALL=C'] if leg == 'A' else ['PYTHONUTF8=1', 'LANG=C.UTF-8', 'TZ=UTC'])
    pos = command.index(images[arch])
    assert command[pos + 1:] == ['-I', '-B', '-X', 'utf8=' + str(int(leg == 'B')), '/control/run_inner.py', leg, machine]
    assert receipt['image'] == images[arch] == start['image']
    assert receipt['image_metadata'] == '"' + images[arch] + '" "' + arch + '" "linux"'
    assert receipt['exit'] == 0 and receipt['source_stable']
    assert receipt['source_before'] == receipt['source_after'] == receipt['snapshot_after'] == pins
    assert receipt['actual_original_dependencies_after'] == {k:v for k,v in pins.items() if k not in old['new2']}
    assert start['host_sha256'] == sha(BASE / 'run_fresh_four_v1.py')
    assert start['inner_sha256'] == sha(BASE / 'run_fresh_inner_v1.py')
    stdout, stderr = (folder / 'stdout.txt').read_bytes(), (folder / 'stderr.txt').read_bytes()
    assert not stderr and hashlib.sha256(stdout).hexdigest() == receipt['stdout_sha256']
    assert hashlib.sha256(stderr).hexdigest() == receipt['stderr_sha256']
    text = stdout.decode('utf-8')
    markers = {}
    for name in ('FRAME_START', 'FRAME_RESULT', 'FRAME_HOOK_BASE64', 'FRAME_XML_BASE64'):
        values = [line[len(name)+1:] for line in text.splitlines() if line.startswith(name + ' ')]
        assert len(values) == 1, (stem, name)
        markers[name] = values[0]
    initial, proof = json.loads(markers['FRAME_START']), json.loads(markers['FRAME_RESULT'])
    assert proof == receipt['proof']
    assert initial['pytest_args'] == args and initial['source_pins'] == pins
    assert initial['utf8_mode'] == int(leg == 'B') and initial['home'] == '/home/tester' and initial['uid'] == 1000
    assert initial['platform'] == machine and initial['leg'] == leg
    assert initial['python'].startswith('3.14.8 ')
    if leg == 'A':
        assert initial['LC_ALL'] == 'C' and initial['locale_encoding'] == 'ANSI_X3.4-1968'
    else:
        assert initial['LANG'] == 'C.UTF-8' and initial['TZ'] == 'UTC'
        assert initial['locale_encoding'] == 'UTF-8'
    assert base64.b64decode(markers['FRAME_HOOK_BASE64'], validate=True) == (folder / 'hook.json').read_bytes()
    assert base64.b64decode(markers['FRAME_XML_BASE64'], validate=True) == (folder / 'junit.xml').read_bytes()
    hook = read(folder / 'hook.json')
    ids = hook['collected']
    assert len(ids) == len(set(ids)) == 52 and all(i.startswith(PREFIX) for i in ids)
    assert hook['session_exit'] == hook['pytest_return'] == 0 and not hook['deselected']
    assert all(c['outcome'] == 'passed' for c in hook['collection_reports'])
    assert Counter((r['nodeid'], r['when'], r['outcome']) for r in hook['reports']) == Counter((i, phase, 'passed') for i in ids for phase in ('setup', 'call', 'teardown'))
    vv = re.findall(r'^(tests/unit/brain/test_framed_exchange_boundary\.py::.+?) PASSED\s+\[\s*\d+%\]', text, re.M)
    assert vv == ids and len(vv) == 52
    assert re.search(r'collected 52 items', text) and re.search(r'\b52 passed in ', text)
    xml = ET.fromstring((folder / 'junit.xml').read_bytes())
    suites = list(xml.iter('testsuite'))
    assert len(suites) == 1
    assert {k:suites[0].get(k) for k in ('tests', 'failures', 'errors', 'skipped')} == {'tests':'52', 'failures':'0', 'errors':'0', 'skipped':'0'}
    cases = list(xml.iter('testcase'))
    assert len(cases) == 52 and all(not list(c) for c in cases)
    assert all(c.get('classname') == 'tests.unit.brain.test_framed_exchange_boundary' for c in cases)
    assert [PREFIX+c.get('name') for c in cases] == ids
    actual_families = Counter(i[len(PREFIX):].split('[', 1)[0] for i in ids)
    assert set(actual_families) == set(families) and len(actual_families) == 19
    assert proof['reports'] == hook['reports'] and proof['hook_sha256'] == sha(folder / 'hook.json') and proof['xml_sha256'] == sha(folder / 'junit.xml')
    assert proof['source_before'] == proof['source_after'] == pins
    assert proof['collected'] == proof['unique'] == proof['call_passed'] == 52
    assert proof['exit'] == proof['session_exit'] == 0
    assert proof['python'] == '3.14.8' and proof['platform'] == machine and proof['leg'] == leg and proof['uid'] == 1000 and proof['home'] == '/home/tester'
    assert proof['versions'] == {'hypothesis':'6.168.5', 'pydantic':'2.13.5', 'pytest':'9.1.1'}
    assert proof['no_core_or_harness_import'] and proof['original_conftest_absent']
    assert proof['module_origins'] == {name:'/tmp/source/'+rel for name,rel in {'trader_domain.brain_context':'src/trader_domain/brain_context.py','trader_domain.brain_grounding':'src/trader_domain/brain_grounding.py','trader_domain.brain_wire':'src/trader_domain/brain_wire.py','trader_domain.brain_outputs':'src/trader_domain/brain_outputs.py','tests.unit.brain.framed_exchange_fixture':'tests/unit/brain/framed_exchange_fixture.py','tests.unit.brain.test_framed_exchange_boundary':TARGET}.items()}
    if common_ids is None:
        common_ids = ids
    assert common_ids == ids
    observed.append({'leg':stem,'receipt_sha256':sha(folder/'receipt.json'),'stdout_sha256':sha(folder/'stdout.txt'),'hook_sha256':sha(folder/'hook.json'),'xml_sha256':sha(folder/'junit.xml'),'actual_unique_passed':52,'families':dict(actual_families),'phase_passed':156,'failure_error_skip_deselect':0,'host_seconds':receipt['seconds']})
result = {'status':'CLEAR_PRIVATE_TEST_ONLY_FRAME52_FOUR_FRESH_LEGS_COMPLETED_EVIDENCE','reviewer':'/root/r11_feasibility','packet_sha256':sha(packet_path),'terminal_sha256':sha(RUN/'terminal.json'),'runtime_grant_sha256':packet['grant_sha256'],'fresh_evidence66_old90_external3_all_exact':True,'source24_both_snapshots_and_actual_original22_exact':True,'completed_host_and_inner_full_read':True,'actual_per_leg':observed,'same52_ids_all_four':True,'actual_unique_nodeids':common_ids,'total_executed_calls_four_legs':208,'no_old139_or_baseline_runtime_donation':True,'sequential_four_container_host_loop_inspected':True,'raw_vv_hook_junit_exact_agreement':True,'immutable_source_and_namespace_origins_verified':True,'findings':[],'private_test_only_functional_evidence_eligible':True,'actual_B8_or_CFE_S01_acceptance':False,'whole_or_full_R11_acceptance':False,'causal_mutants_executed':False,'limits':'Private trusted fake-byte-port fixture only; original conftest absent declared. No production module/API/phase opening, real provider/delivery/time/admission/journal/risk/quorum/execution/quality gain claim. Actual source980/SAME2 combined freeze audited separately by root; no full snapshot claim from selective original22 checks. No test/container/product imports or runtime rerun performed by reviewer.','auditor_sha256':sha(Path(__file__))}
out = BASE/'fresh-four-runtime-independent-peer-r11-v1.json'
out.write_bytes((json.dumps(result, indent=2)+'\n').encode())
print(json.dumps({'path':str(out),'sha256':sha(out),'status':result['status']}))
