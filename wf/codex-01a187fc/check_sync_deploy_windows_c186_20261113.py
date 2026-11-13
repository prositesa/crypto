"""Local Windows development IO only; injected transport, no router or credentials."""
from pathlib import Path
import hashlib
import importlib.util
import json
import os
import subprocess
import sys
import xml.etree.ElementTree as ET

R = Path('C:/Users/NSDAA/CRYPTO')
E = R / '.cache/p6-full-closure/sync-deploy-longpath-20261113/cwd-remedy'
F = R / '.claude/worktrees/run-p6-longpath-c186-pg'
HEAD = 'c1863841c300bd46692e84824434a6d85a348a4e'
N = E / 'windows-actual'
assert sys.platform == 'win32' and not N.exists()
sha = lambda data: hashlib.sha256(data).hexdigest()
pg = json.loads((E / 'current-pregate/RESULT.json').read_bytes())
assert pg['head'] == HEAD and pg['exit'] == 0 and pg['included_RAW_and_all_metadata_before_after_exact']
proof = json.loads((E / 'SOURCE_PROOF.json').read_bytes())
source = F / 'scripts/sync_state.py'
tests = F / 'tests/unit/scaffold/test_sync_state.py'
before = (sha(source.read_bytes()), sha(tests.read_bytes()))
assert before == (proof['source_sha256'], proof['tests_sha256'])
N.mkdir()
env = dict(os.environ, GIT_OPTIONAL_LOCKS='0', HYPOTHESIS_PROFILE='ci', PYTHONDONTWRITEBYTECODE='1')
command = [str(R / '.venv/Scripts/python.exe'), '-I', '-B', '-m', 'pytest', *json.loads((E / 'WINDOWS_SELECTORS.json').read_bytes()),
           '--basetemp=' + str(N / 'temp'), '-o', 'cache_dir=' + str(N / 'pytest-cache'),
           '--junitxml=' + str(N / 'junit.xml')]
(N / 'COMMAND.json').write_text(json.dumps(command, indent=2) + '\n', encoding='utf-8')
with (N / 'pytest.stdout.log').open('xb') as out, (N / 'pytest.stderr.log').open('xb') as err:
    run = subprocess.run(command, cwd=F, env=env, stdout=out, stderr=err, check=False)
state = {'source_head': HEAD, 'exit': run.returncode, 'source_sha256': before[0], 'tests_sha256': before[1],
         'stdout_sha256': sha((N / 'pytest.stdout.log').read_bytes()),
         'stderr_sha256': sha((N / 'pytest.stderr.log').read_bytes()),
         'status': 'HOLD', 'transport': 'INJECTED_NO_ROUTER', 'scope': 'LOCAL_WINDOWS_DEVELOPMENT_IO'}
try:
    assert run.returncode == 0, 'WINDOWS_IO_CASE_FAILED'
    xml = ET.parse(N / 'junit.xml').getroot()
    cases = list(xml.iter('testcase'))
    assert len(cases) == 8 and all(len(list(c)) == 0 for c in cases)
    state['actual_passed'] = len(cases)
    manifest_file = R / '.cache/sync-router/anyio-416-6c8fe9bc8-20261112.json'
    manifest_raw = manifest_file.read_bytes()
    assert sha(manifest_raw) == 'c731d895406da6250012a1d15235cf766703e363759095f59e9d8f749c5160ea'
    spec = importlib.util.spec_from_file_location('_root_sync_io_readonly_317', source)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    manifest = module.parse_manifest(json.loads(manifest_raw), R)
    assert not manifest.refused and len(manifest.entries) == 10
    rows = []
    remote = []
    for entry in manifest.entries:
        normal = module.src_path(R, entry.src)
        adapted = module.io_path(normal, windows=True)
        actual = module.local_sha256(adapted)
        assert actual is not None
        rows.append({'name': entry.name, 'normal_chars': len(str(normal)), 'bytes': len(adapted.read_bytes()), 'sha256': actual})
        remote.append(f'{actual}  {entry.dst}\n')
    fake_home = N / 'injected-home'
    key = fake_home / '.ssh/trader_vps_ed25519'
    key.parent.mkdir(parents=True)
    key.write_text('PUBLIC TEST FIXTURE NOT A KEY\n', encoding='utf-8')
    observed = []
    def runner(argv, **kwargs):
        assert Path(argv[0]).name == 'ssh.exe'
        assert argv[-1].startswith(('sha256sum -- ', 'find '))
        observed.append(argv[-1].split(' ', 1)[0])
        return module.Done(0, ''.join(remote).encode('utf-8'))
    ctx = module.Context(repo=R, git_dir=R/'.git', common=R/'.git', home=fake_home,
                         machine='LOCAL-IO-PROOF', runner=runner, env={}, system='Windows', algo='sha1')
    plan = module.deploy_plan(ctx, manifest, ())
    assert not plan.refused and not plan.changed
    inventory = module.router_inventory(ctx, manifest, write=False)
    assert inventory.reachable and inventory.drift == 0
    assert observed == ['sha256sum', 'find']
    state.update(status='PASS_REAL_WINDOWS_IO_8_AND_TEN_ORIGINAL_INPUTS_READABLE', actual_inputs=rows,
                 original_manifest_sha256=sha(manifest_raw), original_plan_refused=[], original_inventory_drift=0,
                 deployed_files=0)
finally:
    state['source_unchanged'] = before == (sha(source.read_bytes()), sha(tests.read_bytes()))
    (N / 'RESULT.json').write_text(json.dumps(state, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(state), flush=True)
    assert state['source_unchanged']
