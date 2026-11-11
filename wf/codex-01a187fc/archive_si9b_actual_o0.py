from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import stat

R = Path('C:/Users/NSDAA/CRYPTO')
B = R / '.cache/p6-full-closure/claude-si9-operating-inventory-20261109/route-b'
D = B / 'current-coherent-6a24/postserve-repair/r2/image-data-rebind'
AE = B / 'governed-stage1-transport-v1/sync-deploy-mutex-lifecycle-v1/original-api-adapter-draft-v1/elapsed-source3a8-v1'
LABEL = 'ACTUAL-SI9B-PREPARE1D-ARM-A'
F = R / '.claude/worktrees/run-p6-image1d-diag-arm'
def io(p):
    assert p.is_absolute() and p.is_relative_to(R)
    return Path('\\\\?\\' + str(p))
N = io(D / LABEL)
run = F / '.cache/linux-gate' / LABEL / 'run-0001'
summary = json.loads((run / 'summary.json').read_bytes())
receipt_path = R / '.cache/integration/receipts' / (LABEL + '.json')
receipt = json.loads(receipt_path.read_bytes())
outer = json.loads((N / 'OUTER_RESULT.json').read_bytes())
assert outer['exit'] == 0 and outer['source_before_after_held'] is True
assert receipt['exit'] == 0 and receipt['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED'
assert receipt['before']['head'] == receipt['after']['head'] == '1d1d08a8f9aa0c4bda2a0d2bba749451450e63ea'
assert receipt['before']['tree'] == receipt['after']['tree'] == 'd6c0a47fe1359a09617b5c43b9a33e155cdbc46b'
assert receipt['scope'] == 'DIAGNOSTIC_NOT_QUALIFYING'
assert summary['verdict'] == 'GREEN' and summary['findings'] == [] and summary['complete'] is True
assert summary['pack']['files'] == 2512 and summary['pack']['refused'] == {}
assert set(summary['steps']) == {'snapshot', 'root-control', 'snapshot-after'}
assert all(s['exit'] == 0 for s in summary['steps'].values())
root = summary['root_control']
assert root['qualification'] == 'ROUTE_B_NATIVE_OBSERVATION_ONLY'
assert root['case'] == 'si9b-prepare' and root['seconds'] == 600 and root['reaped'] is True and root['wait_status'] == 0
assert root['root_uid'] == [0, 0, 0] and root['machine'] == 'aarch64' and root['python_version'] == '3.14.8'
assert root['oracle_ast_sha256'] == '70b99d093c8a77e5de3b569a56967779d326575c9141ac0cc14b69b676c64257'
assert root['oracle_assertions'] == 135 and root['oracle_source_sha256'] == 'c788d88fc75de6063faf17bfefb5c4235469102e90af7b4389f37647f1d49e7b'
body = root['receipt']
assert body['outcome'] == 'PREPARED' and body['failure'] is None and body['infra'] is False and body['retained'] == 0
assert body['tar']['sha256'] == '9d92eeda2cc27e9b8a71f4134b575132e5557640fb9b5f7058418ee1ba6ccd9c' and body['tar']['size'] == 168741376
assert body['kit'] == {'01-setup.rsc': 'c76bc8e6820afe8720a171452be08597c802022cc13bc823aaf0ae64419a00cb'}
table_raw = io(D / 'source-1d1d08a8/NATIVE_TABLES.json').read_bytes()
assert hashlib.sha256(table_raw).hexdigest() == '50319d8aa86dafdda44ed8608a8bdddd2b947d4c5f5d71c2acab346c0f79949b'
tables = json.loads(table_raw)
observed = body['observation']
assert observed['words'] == tables['o0']
post = json.loads(io(AE / 'actual-post-original-id-join-v1/OBSERVED.json').read_bytes())
def id5(row):
    assert len(row) == 9 and all(type(v) is int for v in row)
    return [row[0], row[1], row[3], row[4], stat.S_IMODE(row[2])]
assert id5(observed['data']) == post['directories_after']['data']
census = observed['census']
for name, original in [('si9b-xfer', 'xfer'), ('si9b-xfer/kit', 'kit')]:
    assert id5(census[name]['id']) == post['directories_after'][original]
for relative, kind, uid, gid, mode in tables['rows']:
    row = census[tables['layout'] + '/' + relative]['id']
    assert row[3:5] == [uid, gid] and stat.S_IMODE(row[2]) == mode
    assert stat.S_ISDIR(row[2]) if kind == 'dir' else stat.S_ISREG(row[2]) and row[5] == 1
for relative in tables['opaque_rows']:
    name = tables['opaque_root'] + ('/' + relative if relative else '')
    row = census[name]['id']
    assert row[3:5] == [0, 0] and stat.S_ISDIR(row[2]) and stat.S_IMODE(row[2]) == 0o755
archive = N / 'archive'
assert not archive.exists()
archive.mkdir()
files = {}
for path in [run / 'router-pytest-A.log', run / 'router-result.json', run / 'summary.json', receipt_path]:
    raw = path.read_bytes()
    name = 'receipt.json' if path == receipt_path else path.name
    (archive / name).write_bytes(raw)
    files[name] = {'bytes': len(raw), 'sha256': hashlib.sha256(raw).hexdigest()}
result = {'status': 'ACTUAL_O0_PREPARED_ACCEPTED_FOR_U1_ONLY', 'created_utc': datetime.now(timezone.utc).isoformat(), 'head': receipt['before']['head'], 'tree': receipt['before']['tree'], 'exit': 0, 'identity': receipt['identity'], 'native_verdict': summary['verdict'], 'native_qualification': root['qualification'], 'receipt_scope': receipt['scope'], 'source_public_files': 2512, 'elapsed_ns': root['elapsed_ns'], 'original_seconds': 600, 'tar_actual_sha256': body['tar']['sha256'], 'tar_bytes': body['tar']['size'], 'kit': body['kit'], 'original_transfer_directory_ids_held': True, 'data_uid_gid_mode': id5(observed['data']), 'all_source_declared_layout_modes_and_custody_match': True, 'prepared_run_root_original_id9': census[tables['opaque_root']]['id'], 'files': files, 'source_of_ownership_join': 'Original pinned native prepare asserts creation record and O0 IDs before PREPARED; raw original result retained', 'remaining': 'User U1 image copy, exact size, import create-stopped, actual role IDs/STOPPED/health/modes; Root post-extraction continuity before any start. Full route/phase acceptance remains OPEN', 'no_routeros_rsc_or_role_start': True, 'phase5': 'OPEN', 'phase6': 'OPEN'}
out = N / 'ROOT_ACTUAL_O0_RESULT.json'
assert not out.exists()
out.write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'status': result['status'], 'sha256': hashlib.sha256(out.read_bytes()).hexdigest(), 'head': result['head'], 'prepared_root_id9': result['prepared_run_root_original_id9']}))
