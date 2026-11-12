"""Execute the original governed read-only observe once after the user-reported router fault."""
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
B = R / '.cache/p6-full-closure/claude-si9-operating-inventory-20261109/route-b'
D = B / 'current-coherent-6a24/postserve-repair/r2/image-data-rebind'
AE = B / 'governed-stage1-transport-v1/sync-deploy-mutex-lifecycle-v1/original-api-adapter-draft-v1/elapsed-source3a8-v1'
def io(path):
    assert path.is_absolute() and path.is_relative_to(R) and '..' not in path.parts
    return Path('\\\\?\\' + str(path))

HEAD = '1d1d08a8f9aa0c4bda2a0d2bba749451450e63ea'
TREE = 'd6c0a47fe1359a09617b5c43b9a33e155cdbc46b'
expected_count = 2512
F = R / '.claude/worktrees/run-p6-image1d-diag-arm'
LABEL = 'ACTUAL-SI9B-POSTEXTRACT1D-ARM-A'
N = io(D / LABEL)
T = R / '_wf/claude-85437152/pregate.py'
TSHA = '3da9edf5b6d2d97064aad9a93ee663cfe420ef5da864555a432aeb31927206d7'
W = R / '_wf/claude-85437152/run_with_receipt.py'
WSHA = '845695485b40e79b69cfa258260bb698f6058bab58610603cee364f03132d3db'
PROTECTED = 'deploy/router/bootstrap.toml'
OID = '007735c8c2f6a76bc7e5788597dbf8b32228b47f'
sha = lambda raw: hashlib.sha256(raw).hexdigest()
env = dict(os.environ, GIT_OPTIONAL_LOCKS='0')
assert not N.exists() and not (F / '.cache/linux-gate' / LABEL).exists()
o0_raw = io(D / 'ACTUAL-SI9B-PREPARE1D-ARM-A/ROOT_ACTUAL_O0_RESULT.json').read_bytes()
assert sha(o0_raw) == 'e15aacdf9a32605f968dc3c1af02464c4418e84ad2cba9a58f5b90720a41a25e'
assert json.loads(o0_raw)['status'] == 'ACTUAL_O0_PREPARED_ACCEPTED_FOR_U1_ONLY'
post_raw = io(AE / 'actual-post-original-id-join-v1/ROOT_ACTUAL_RESULT.json').read_bytes()
post = json.loads(post_raw)
assert post['exit'] == 0 and post['source_before_after_held'] is True
assert post['status'] == 'ACTUAL_ORIGINAL_IDS_FILES_JOINED_DATA_ONLY'
assert post['producer_sha256'] == 'a898cd1ff0da5a6697fb061a25a74833781c529ea251b76499b6a18d422d1c83'
assert sha(T.read_bytes()) == TSHA and sha(W.read_bytes()) == WSHA
pg = json.loads(io(D / 'root-current-pregate/RESULT.json').read_bytes())
assert pg['head'] == HEAD and pg['tree'] == TREE and pg['exit'] == 0
assert pg['included_RAW_and_all_metadata_before_after_exact'] is True
stage = D / 'stage1-actual-u0-prepared-9d92eeda'
rsc = io(stage / '01-setup.rsc').read_bytes()
assert len(rsc) == 15257 and sha(rsc) == 'c76bc8e6820afe8720a171452be08597c802022cc13bc823aaf0ae64419a00cb'
kit_raw = io(stage / 'KIT-STAGE1.json').read_bytes()
kit = json.loads(kit_raw)
assert kit['stage'] == 'STAGE1' and kit['files'] == {'01-setup.rsc': sha(rsc)}
assert kit['image_sha256'] == '9d92eeda2cc27e9b8a71f4134b575132e5557640fb9b5f7058418ee1ba6ccd9c'
assert kit['image_bytes'] == 168741376 and kit['inputs']['source_head'] == HEAD
source = ast.parse((R / '_wf/codex-01a187fc/run_current_source_pregate.py').read_text(encoding='utf-8'))
functions = [node for node in source.body if isinstance(node, ast.FunctionDef) and node.name in {'git', 'capture'}]
assert len(functions) == 2
namespace = dict(globals())
exec(compile(ast.Module(body=functions, type_ignores=[]), '<same-current-public-source-capture>', 'exec'), namespace)
capture = namespace['capture']
before = capture()
assert before == json.loads(io(D / 'root-current-pregate/AFTER.json').read_bytes())
N.mkdir()
def save(name, value):
    with (N / name).open('x', encoding='utf-8') as stream:
        json.dump(value, stream, indent=2)
        stream.write('\n')
save('BEFORE.json', before)
command = ['router-pytest', '--leg', 'A', '--label', LABEL, '--root-control', 'si9b-observe']
save('START.json', {'started_utc': datetime.now(timezone.utc).isoformat(), 'head': HEAD, 'tree': TREE, 'worktree': str(F), 'label': LABEL, 'command': command, 'post_original_id_join_sha256': sha(post_raw), 'kit_stage1_sha256': sha(kit_raw), 'scope': 'ONE_ORIGINAL_GOVERNED_NATIVE_OBSERVE_90S_ROUTE_B_CONTINUITY_ONLY', 'source_qualification': 'Existing source review/current PG and 335local+335native retained, no replay', 'wrapper_sha256': WSHA, 'no_routeros_rsc_role_start': True, 'next': 'Join current observation to original O0 IDs/owned record, never adopt a fresh layout; tar hash not repeated'})
with (N / 'OUTER.stdout.log').open('xb') as out, (N / 'OUTER.stderr.log').open('xb') as err:
    child = subprocess.Popen([sys.executable, '-I', '-B', '-X', 'utf8', str(W), str(F), LABEL, '--diagnostic', *command], cwd=R, env=env, stdout=out, stderr=err)
    save('PROCESS.json', {'workflow_pid': os.getpid(), 'wrapper_pid': child.pid})
    print('ACTUAL_GOVERNED_SI9B_CONTINUITY_STARTED', child.pid, flush=True)
    code = child.wait()
after = capture()
save('AFTER.json', after)
exact = before == after and sha(W.read_bytes()) == WSHA
save('OUTER_RESULT.json', {'exit': code, 'head': HEAD, 'source_before_after_held': exact, 'status': 'TERMINAL_READ_ACTUAL_NATIVE_RECEIPT_BEFORE_CONTINUITY_ACCEPTANCE', 'stdout_sha256': sha((N / 'OUTER.stdout.log').read_bytes()), 'stderr_sha256': sha((N / 'OUTER.stderr.log').read_bytes()), 'ended_utc': datetime.now(timezone.utc).isoformat()})
print('ACTUAL_GOVERNED_SI9B_CONTINUITY_TERMINAL', code, exact, flush=True)
print((N / 'OUTER.stdout.log').read_text(encoding='utf-8')[-3500:])
print((N / 'OUTER.stderr.log').read_text(encoding='utf-8')[-1000:])
assert exact
raise SystemExit(code)
