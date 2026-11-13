"""Bind one native resolution to the actual original deploy receipts; preparation only."""
from pathlib import Path
from types import ModuleType
from datetime import datetime, timezone
import ast
import hashlib
import json
import os
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
B = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/quality-copy-v1/http-cleanup-676-v1/anyio-winner-handoff-v1/maintenance-approved-v1/resolver-only-v1/native-transport-v3-6c8'
HOST_SHA = '4fcdc3ad3b37beb88322e8bd476731307c6b2db0b44896c5529cd451e9c0a776'
HEAD = '6c8fe9bc8b31f61f87768e94b0069b0bd38a5519'
def io(p):
    assert p.is_relative_to(R) and '..' not in p.parts
    return Path('\\\\?\\' + str(p))
def digest(raw):
    return hashlib.sha256(raw).hexdigest()
def put(name, value):
    raw = (json.dumps(value, sort_keys=True, indent=2) + '\n').encode('utf-8')
    with io(B / name).open('xb') as f:
        f.write(raw)
    assert io(B / name).read_bytes() == raw
    return digest(raw)
host_path = B / 'transport_host_DRAFT.py'
host_raw = io(host_path).read_bytes()
assert digest(host_raw) == HOST_SHA
host = ModuleType('_root_prepare_original_resolve')
host.__file__ = str(host_path)
exec(compile(host_raw, str(host_path), 'exec'), host.__dict__)
deploy_raw = io(B / 'ACTUAL_DEPLOY_RESULT.json').read_bytes()
deploy = json.loads(deploy_raw)
assert deploy['status'] == 'ORIGINAL_TEN_INPUT_DEPLOY_AND_AFTER_IDS_CAPTURED'
assert deploy['exit'] == 0 and deploy['entries_observed'] == 10 and deploy['source_inputs_still_pinned']
joined_raw = host.pinned(B / 'JOINED_ENVELOPE.json', deploy['joined_envelope_sha256'])
binding = {'source_head': HEAD, 'deploy_result_sha256': digest(deploy_raw), 'joined_envelope_sha256': digest(joined_raw), 'host_sha256': HOST_SHA}
driver_path = R / '_wf/codex-01a187fc/run_anyio_original_resolve_once_20261113.py'
driver_raw = io(driver_path).read_bytes()
tree = ast.parse(driver_raw.decode('utf-8'))
driver = ModuleType('_root_check_original_resolve_inputs')
driver.__file__ = str(driver_path)
exec(compile(tree, str(driver_path), 'exec'), driver.__dict__)
driver.inputs(host, binding)
runner_calls = [n for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and isinstance(n.func.value, ast.Name) and n.func.value.id == 'ctx' and n.func.attr == 'runner']
assert len(runner_calls) == 1
assert next(k.value.value for k in runner_calls[0].keywords if k.arg == 'timeout') == 660.0
assert not any(isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr in {'Popen', 'unlink', 'rmdir', 'kill', 'killpg'} for n in ast.walk(tree))
assert not io(B / 'ACTUAL_RESOLVE_INTENT.json').exists()
stamp = datetime.now(timezone.utc).isoformat()
review = {'utc': stamp, 'status': 'ROOT_SOURCE_REVIEW_CLOSED_SOURCE_ONLY', 'driver_sha256': digest(driver_raw), 'preserved_original_native_sha256': 'c0e49f4afe71c9fd934b94be3419581da9a35eaf38dec7ff767d7e6ea1909084', 'preserved_original_host_sha256': HOST_SHA, 'scope': 'One original SSH/held_lock, joined actual ten IDs, own native600s/retirement/EOF helper unchanged; outer660s, raw output and terminal failure preservation; no file transfer/install/cleanup/role action', 'static_compile': True, 'one_original_remote_call': True, 'native2394_and20_controls': 'REUSED_UNCHANGED_HELPERS', 'runtime': 'UNRUN'}
review_sha = put('ROOT_RESOLVE_CALLER_SOURCE_REVIEW.json', review)
binding_sha = put('ROOT_RESOLVE_BINDING.json', binding)
ack = {'format': 'root.anyio-native-maintenance-release.v1', 'action': 'RESOLVE_PACKAGE_LOCK', 'source_head': HEAD, 'one_attempt': True, 'host': 'trader@172.31.0.3:22', 'adapter_sha256': digest(driver_raw), 'binding_sha256': binding_sha, 'native_window': 'ROOT_EXCLUSIVE_NO_SI9_OPERATION_OVERLAP'}
host.validate_ack(ack, binding_sha, 'RESOLVE_PACKAGE_LOCK', digest(driver_raw))
ack_sha = put('ROOT_RESOLVE_ACK.json', ack)
release = {**binding, 'utc': stamp, 'action': 'RESOLVE_PACKAGE_LOCK', 'status': 'RELEASED_UNEXECUTED', 'driver_sha256': digest(driver_raw), 'binding_sha256': binding_sha, 'ack_sha256': ack_sha, 'review_sha256': review_sha, 'scope': 'One original native AnyIO4.16 resolver only; no installation/adoption/cleanup. Current joined ten assets, original runner lock and original process retirement.'}
release_sha = put('ROOT_RESOLVE_RELEASE.json', release)
env = dict(os.environ, GIT_OPTIONAL_LOCKS='0')
def git(*args):
    return subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=R, env=env, check=True, capture_output=True).stdout
p = R / 'docs/HANDOFF.md'
raw = p.read_bytes()
text = raw.decode('utf-8').replace('\r\n', '\n')
text = '\n'.join(line for line in text.splitlines() if not (line.startswith('ANSWER ') and 'Original AnyIO bootstrap TERMINAL PASS result' in line)) + '\n'
anchor = '## Now (current entries only)\n'
assert text.count(anchor) == 1
note = f'ANSWER {stamp} TO ROOT: Original ten-input native deploy TERMINAL PASS, actual{digest(deploy_raw)}, all10 own file IDs joined{digest(joined_raw)}, original per-file local checks/native after checks captured and source pins held. Bootstrap1806/5048 retained. Root releases exactly ONE original native resolution c0e49 on same6c8 via original SSH/sync c444/held_lock, driver{digest(driver_raw)}, release{release_sha}; actual result UNRUN. Original600s own process/group/EOF cleanup unchanged, outer660s. No package installation/adoption, task cleanup or SI9 role operation. Exclusive .3 maintenance continues; full5/6 OPEN.'
text = text.replace(anchor, anchor + '\n' + note + '\n', 1)
prefix = '| P5 native HTTP cancellation cleanup |'
rows = [line for line in text.splitlines() if line.startswith(prefix)]
assert len(rows) == 1
text = text.replace(rows[0], prefix + ' SoleRoot / win-naji; PR179 | Current image/owned bootstrap/original10-file deploy PASS; actual native resolution RELEASED, result UNRUN. Candidate adoption/genuine HTTP cleanup/full5/6 OPEN. |', 1)
assert not git('diff', '--cached', '--name-only')
assert p.read_bytes() == raw
p.write_bytes(text.encode('utf-8'))
git('diff', '--check', '--', 'docs/HANDOFF.md')
git('add', '--', 'docs/HANDOFF.md')
git('commit', '-m', 'Record actual governed deploy and release one native lock resolution')
head = git('rev-parse', 'HEAD').decode().strip()
git('push', 'origin', 'main')
assert git('ls-remote', 'origin', 'refs/heads/main').decode().split()[0] == head
print(json.dumps({'head': head, 'release_sha256': release_sha, **release}), flush=True)
