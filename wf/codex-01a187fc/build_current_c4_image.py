from pathlib import Path
import ast
import hashlib
import json
import os
import stat
import subprocess
import sys

R = Path('C:/Users/NSDAA/CRYPTO')
B = R / '.cache/p6-full-closure/claude-si9-operating-inventory-20261109/route-b/current-coherent-6a24/postserve-repair/r2'
N = B / 'image-build'
P = B / 'current-pregate'
pg = json.loads((P / 'RESULT.json').read_bytes())
assert pg['exit'] == 0 and pg['included_RAW_and_all_metadata_before_after_exact']
HEAD, TREE = pg['head'], pg['tree']
expected_count = 2512
F = R / '.claude/worktrees/run-si9b-image-c4cfe124'
T = R / '_wf/claude-85437152/pregate.py'
TSHA = '3da9edf5b6d2d97064aad9a93ee663cfe420ef5da864555a432aeb31927206d7'
PROTECTED = 'deploy/router/bootstrap.toml'
OID = '007735c8c2f6a76bc7e5788597dbf8b32228b47f'
sha = lambda value: hashlib.sha256(value).hexdigest()
env = dict(os.environ, GIT_OPTIONAL_LOCKS='0')
driver = N / 'si9b_build.py'
DSHA = '067cdc032eda72f2623fa41f9e3d4b520a26c76078b6b6b0e371975e10693ee7'
assert sha(driver.read_bytes()) == DSHA
for name in ('DIAG-P6-POSTSERVE-C4-X86-A', 'DIAG-P6-POSTSERVE-C4-ARM-A'):
    result = json.loads((B / name / 'ROOT_ACTUAL_RESULT.json').read_bytes())
    assert result['head'] == HEAD and result['exit'] == 0 and result['outcomes'] == {'passed': 6}
    assert result['deselected'] == 0 and result['included_RAW_and_all_metadata_before_after_exact']
assert not F.exists() and not (N / 'BEFORE.json').exists() and not (N / 'IMAGE_BUILD_RECORD.json').exists()
assert not (R / '.cache/claude-85437152/si9b-image-c4cfe124').exists()
assert not (R / '.cache/router/trader-vps-0.2.1-si9b-c4cfe124-arm64.tar').exists()
assert not (R / '.cache/router/si9b-upload-c4cfe124').exists()
subprocess.run(['git', '-c', 'core.fsmonitor=false', 'worktree', 'add', '--detach', str(F), HEAD], cwd=R, env=env, check=True, stdout=subprocess.DEVNULL)
source = ast.parse((R / '_wf/codex-01a187fc/run_current_source_pregate.py').read_text(encoding='utf-8'))
functions = [node for node in source.body if isinstance(node, ast.FunctionDef) and node.name in {'git', 'capture'}]
assert len(functions) == 2
namespace = dict(globals())
exec(compile(ast.Module(body=functions, type_ignores=[]), '<same-current-public-source-capture>', 'exec'), namespace)
capture = namespace['capture']
before = capture()
assert before == json.loads((P / 'AFTER.json').read_bytes())
(N / 'BEFORE.json').write_text(json.dumps(before, indent=2) + '\n', encoding='utf-8')
(N / 'START.json').write_text(json.dumps({'head': HEAD, 'tree': TREE, 'worktree': str(F), 'driver_sha256': DSHA, 'scope': 'BUILD_ONLY_NO_IMAGE_CODE_TEST_IMPORT_EMULATION_TRANSPORT_OR_ROUTER_ACT', 'reuse': 'Current defaultPG GREEN +actual6x86/6native checks; original7386A/B passes retained, all3originalfailures separately fixed, oldwholeRED not promoted'}, indent=2) + '\n', encoding='utf-8')
with (N / 'BUILD.stdout.log').open('xb') as out, (N / 'BUILD.stderr.log').open('xb') as err:
    child = subprocess.Popen([sys.executable, '-I', '-B', '-X', 'utf8', str(driver)], cwd=R, env=env, stdout=out, stderr=err)
    (N / 'PROCESS.json').write_text(json.dumps({'workflow_pid': os.getpid(), 'builder_pid': child.pid}, indent=2) + '\n', encoding='utf-8')
    print('CURRENT_C4_IMAGE_BUILD_RUNNING', child.pid, flush=True)
    code = child.wait()
after = capture()
(N / 'AFTER.json').write_text(json.dumps(after, indent=2) + '\n', encoding='utf-8')
exact = before == after and sha(driver.read_bytes()) == DSHA
result = {'head': HEAD, 'tree': TREE, 'exit': code, 'all2512_RAW_before_after_exact': exact, 'driver_sha256': DSHA, 'stdout_sha256': sha((N / 'BUILD.stdout.log').read_bytes()), 'stderr_sha256': sha((N / 'BUILD.stderr.log').read_bytes()), 'scope': 'BUILD_ONLY_NO_ACCEPTANCE; inspect actual builder record and corrected S1 census before image credit'}
(N / 'ROOT_BUILD_OUTER_RESULT.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
print('CURRENT_C4_IMAGE_BUILD_TERMINAL', json.dumps(result), flush=True)
print((N / 'BUILD.stdout.log').read_text(encoding='utf-8')[-2200:])
print((N / 'BUILD.stderr.log').read_text(encoding='utf-8')[-1000:])
assert exact
raise SystemExit(code)
