"""One frozen native derivative through the original governed root-control route."""
from pathlib import Path
from datetime import datetime, timezone
import ast
import hashlib
import json
import os
import stat
import subprocess
import sys

R = Path('C:/Users/NSDAA/CRYPTO')
E = R / '.cache/p6-full-closure/si9-native-image-transport-v1/review-repair-v1'
P = E / 'actual-build-preparation-87f'
F = R / '.claude/worktrees/run-si9-transport67-87f-a'
HEAD = '87f50ba019a0009a2b7a22f5ccf69b3fd6954cc9'
TREE = 'a2570afe5ad1b3885fe173db443bc52f49906302'
expected_count = 2515
LABEL = 'ACTUAL-SI9B-NOHC-87F-ARM-A'
N = E / LABEL
T = R / '_wf/claude-85437152/pregate.py'
TSHA = '3da9edf5b6d2d97064aad9a93ee663cfe420ef5da864555a432aeb31927206d7'
W = R / '_wf/claude-85437152/run_with_receipt.py'
WSHA = '845695485b40e79b69cfa258260bb698f6058bab58610603cee364f03132d3db'
C = R / '_wf/codex-01a187fc/run_current_source_pregate.py'
CSHA = '64bf271af7a5d05169592e738d9430ad5407606b3bd06fa9d61282610ce78714'
PROTECTED = 'deploy/router/bootstrap.toml'
OID = '007735c8c2f6a76bc7e5788597dbf8b32228b47f'
sha = lambda raw: hashlib.sha256(raw).hexdigest()
env = dict(os.environ, GIT_OPTIONAL_LOCKS='0')

assert len(sys.argv) == 1
assert not N.exists() and not (F / '.cache/linux-gate' / LABEL).exists()
assert not (R / '.cache/integration/receipts' / (LABEL + '.json')).exists()
assert sha(T.read_bytes()) == TSHA and sha(W.read_bytes()) == WSHA
capture_bytes = C.read_bytes()
assert sha(capture_bytes) == CSHA
assert sha((P / 'PREPARATION.json').read_bytes()) == 'f576f17ac4852586f8ea70680fe89329b9dfaa9b9971c4cb0bfae0606e755244'
inputs = P / 'INPUT_DATA_DRAFT.json'
assert sha(inputs.read_bytes()) == '32c513cc07e6f2bab168af65c5e37a203c383ec251dc7522f0a94789e7cc3292'
assert sha((E / 'SOURCE_RESIDUAL_REVIEW.json').read_bytes()) == '2ef27bf7fcb649ffd788bbeb3bf909a1172755ef1fafe7340d554d1e1b51ee0a'
assert sha((E / 'DIAG-SI9-TRANSPORT54-EA4-ARM-A/ROOT_ACTUAL_RESULT.json').read_bytes()) == 'e2e72c8d3acd2888fe4d5beea0d140159200c4f679706ea543b3a5c857bdb87b'
reuse_raw = (E / 'utf8-reuse-v1/NATIVE54_REUSE_PROOF.json').read_bytes()
assert sha(reuse_raw) == '17952ba31c5edce49708877302fa3a142ecf846b1e0f7c76c70f267cb6c96578'
reuse = json.loads(reuse_raw)
assert reuse['new_head'] == HEAD
for name, digest in reuse['whole_transport_and_builder_source_files_byte_held'].items():
    assert sha((F / name).read_bytes()) == digest
pgraw = (E / 'utf8-reuse-v1/current-pregate-87f/RESULT.json').read_bytes()
pg = json.loads(pgraw)
assert pg['head'] == HEAD and pg['tree'] == TREE and pg['exit'] == 0
assert pg['included_RAW_and_all_metadata_before_after_exact']
qualified_raw = (E / 'utf8-reuse-v1/PRE-SI9-TRANSPORT67-87F-A/ROOT_ACTUAL_RESULT.json').read_bytes()
qualified = json.loads(qualified_raw)
assert qualified['head'] == HEAD and qualified['tree'] == TREE
assert qualified['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED'
assert qualified['exit'] == 0 and qualified['verdict'] == 'GREEN'
assert qualified['deselected'] == 0 and not qualified['failures']
assert qualified['scope']['required'] == pg['actual_affected_paths']
assert qualified['scope']['delta'] is False
assert qualified['machine'] == 'x86_64' and qualified['python'] == '3.14.8'
release_path = P / 'ROOT_ACTUAL_BUILD_RELEASE.json'
release = json.loads(release_path.read_bytes())
assert release == {
    'head': HEAD,
    'label': LABEL,
    'scope': 'ONE_ORIGINAL_NATIVE_METADATA_DERIVATIVE_ONLY',
    'pregate_sha256': sha(pgraw),
    'full_affected_sha256': sha(qualified_raw),
    'native54_sha256': 'e2e72c8d3acd2888fe4d5beea0d140159200c4f679706ea543b3a5c857bdb87b',
    'source_review_sha256': '2ef27bf7fcb649ffd788bbeb3bf909a1172755ef1fafe7340d554d1e1b51ee0a',
    'native54_current_inverse_sha256': sha(reuse_raw),
    'input_sha256': sha(inputs.read_bytes()),
    'no_routeros_role_start_old_root_or_image_mutation': True,
}
command = ['router-pytest', '--leg', 'A', '--label', LABEL,
           '--root-control', 'si9b-nohc-build', '--si9b-derivative-inputs', str(inputs)]
proposed = json.loads((P / 'INVOKE_PROPOSED.json').read_bytes())
assert proposed['argv'] == ['C:/Python314/python.exe', '-I', '-B', '-X', 'utf8',
                            str(W), str(F), LABEL, '--diagnostic', *command]
source = ast.parse(capture_bytes.decode('utf-8'))
functions = [node for node in source.body if isinstance(node, ast.FunctionDef) and node.name in {'git', 'capture'}]
assert len(functions) == 2
namespace = dict(globals())
exec(compile(ast.Module(body=functions, type_ignores=[]), '<same-current-public-source-capture>', 'exec'), namespace)
capture = namespace['capture']
before = capture()
pg_after = (E / 'utf8-reuse-v1/current-pregate-87f/AFTER.json').read_bytes()
assert sha(pg_after) == pg['after_sha256']
assert before == json.loads(pg_after)
N.mkdir()
def save(name, value):
    with (N / name).open('x', encoding='utf-8') as stream:
        json.dump(value, stream, indent=2)
        stream.write('\n')
save('BEFORE.json', before)
save('START.json', {
    'started_utc': datetime.now(timezone.utc).isoformat(),
    'head': HEAD, 'tree': TREE, 'worktree': str(F), 'label': LABEL, 'command': command,
    'wrapper_sha256': WSHA, 'capture_source_sha256': CSHA,
    'release': release, 'release_sha256': sha(release_path.read_bytes()),
    'scope': release['scope'], 'no_pytest_or_routeros_or_role_start': True,
    'persistent_output': 'Only fresh original run/input-derived si9b-nohc leaf outside scratch; preserve on failure',
})
with (N / 'OUTER.stdout.log').open('xb') as out, (N / 'OUTER.stderr.log').open('xb') as err:
    child = subprocess.Popen([sys.executable, '-I', '-B', '-X', 'utf8', str(W), str(F), LABEL,
                              '--diagnostic', *command], cwd=R, env=env, stdout=out, stderr=err)
    save('PROCESS.json', {'workflow_pid': os.getpid(), 'wrapper_pid': child.pid})
    print('ACTUAL_NATIVE_DERIVATIVE_STARTED', LABEL, child.pid, flush=True)
    code = child.wait()
after = capture()
save('AFTER.json', after)
exact = (before == after and sha(W.read_bytes()) == WSHA and sha(T.read_bytes()) == TSHA
         and sha(C.read_bytes()) == CSHA
         and sha(inputs.read_bytes()) == release['input_sha256'])
save('OUTER_RESULT.json', {
    'exit': code, 'head': HEAD, 'source_before_after_held': exact,
    'status': 'TERMINAL_REQUIRES_ACTUAL_ROOT_REPORT_AND_ORIGINAL_JUDGMENT',
    'stdout_sha256': sha((N / 'OUTER.stdout.log').read_bytes()),
    'stderr_sha256': sha((N / 'OUTER.stderr.log').read_bytes()),
    'ended_utc': datetime.now(timezone.utc).isoformat(),
})
print('ACTUAL_NATIVE_DERIVATIVE_TERMINAL', code, exact, flush=True)
print((N / 'OUTER.stdout.log').read_text(encoding='utf-8')[-5000:])
print((N / 'OUTER.stderr.log').read_text(encoding='utf-8')[-1200:])
assert exact
raise SystemExit(code)
