from pathlib import Path
from datetime import datetime, timezone
from collections import Counter
import hashlib
import json

R = Path('C:/Users/NSDAA/CRYPTO')
D = R / '.cache/p6-full-closure/claude-si9-operating-inventory-20261109/route-b/current-coherent-6a24/postserve-repair/r2/image-data-rebind'
D = Path('\\\\?\\' + str(D))
N = D / 'partial-first-mount-20261112/continuation-v1'
out = N / 'stopped-v1'
assert not out.exists()
original_raw = (D / 'stage1-actual-u0-prepared-9d92eeda/01-setup.rsc').read_bytes()
assert hashlib.sha256(original_raw).hexdigest() == 'c76bc8e6820afe8720a171452be08597c802022cc13bc823aaf0ae64419a00cb'
original = original_raw.decode('utf-8')
user_raw = (R / '_wf/codex-01a187fc/si9b_user_41_mount_ids_20261112.txt').read_bytes()
rows = []
for line in user_raw.decode('utf-8').splitlines():
    fields = line.split('|')
    assert len(fields) == 6 and fields[0] == 'SI9B_M'
    rows.append(fields[1:])
assert len(rows) == len({r[0] for r in rows}) == len({(r[1], r[3]) for r in rows}) == 41
assert next(r for r in rows if r[0] == '*F') == ['*F', 'si9b-ws', '/nvme1/test/data/si9b/ws-si', '/data/si', 'rw']
expected = []
for line in original.splitlines():
    if line.strip().startswith('/container/mounts/add '):
        parts = dict(item.split('=', 1) for item in line.split()[1:])
        assert set(parts) == {'list', 'src', 'dst', 'mode'}
        expected.append((parts['list'], '/' + parts['src'].lstrip('/'), parts['dst'], parts['mode']))
assert len(expected) == 41 and Counter(expected) == Counter(tuple(r[1:]) for r in rows)
draft_path = N / '03-stopped-container-adds.DRAFT.txt'
draft_raw = draft_path.read_bytes()
draft = draft_raw.decode('utf-8').replace('\r\n', '\n')
sentinel = '  :error "SI9B_DRAFT_NOT_RELEASED_FULL_MOUNT_WITNESS_REQUIRED"\n'
assert draft.count(sentinel) == 1 and draft.count('__ACTUAL_41_MOUNT_ID_TUPLE_WITNESS__') == 1
old_regex = r'^172\.31\.8\.'
original_regex = r'^172\\.31\\.8\\.'
assert draft.count(old_regex) == 3 and original_regex in original
witness = ''.join('#' + '|'.join(row) + '#' for row in rows)
operator = draft.replace(sentinel, '').replace('__ACTUAL_41_MOUNT_ID_TUPLE_WITNESS__', witness).replace(old_regex, original_regex)
assert operator.count(original_regex) == 3
assert operator.replace(original_regex, old_regex).replace(witness, '__ACTUAL_41_MOUNT_ID_TUPLE_WITNESS__').replace('{\n', '{\n' + sentinel, 1) == draft
original_adds = [line.strip() for line in original.splitlines() if line.strip().startswith('/container/add ')]
actual_adds = [line.strip() for line in operator.splitlines() if line.strip().startswith('/container/add ')]
assert len(actual_adds) == 4 and actual_adds == original_adds
assert [line.strip() for line in operator.splitlines() if line.strip().startswith('/')] == actual_adds
assert all('start-on-boot=no' in line and 'restart-policy=no' in line and 'privileged=no' in line for line in actual_adds)
for forbidden in ('/container/start', '/container/remove', '/container/mounts/add', '/interface/veth/add', '/container/envs/add'):
    assert forbidden not in operator
out.mkdir()
(out / 'USER_41_MOUNT_IDS.txt').write_bytes(user_raw)
(out / '03-stopped-containers.rsc').write_text(operator, encoding='utf-8', newline='\n')
report = {'time': datetime.now(timezone.utc).isoformat(), 'status': 'BOUND_DRAFT_PENDING_FINAL_REVIEW_NOT_RELEASED', 'actual_user_mount_rows': rows, 'tuple_inverse_to_original_41': True, 'original_sha256': hashlib.sha256(original_raw).hexdigest(), 'draft_sha256': hashlib.sha256(draft_raw).hexdigest(), 'operator_sha256': hashlib.sha256((out / '03-stopped-containers.rsc').read_bytes()).hexdigest(), 'actual_user_rows_sha256': hashlib.sha256(user_raw).hexdigest(), 'operator_bytes': len((out / '03-stopped-containers.rsc').read_bytes()), 'maximum_line_characters': max(map(len, operator.splitlines())), 'changes_only': ['Bind actual 41 observed IDs/tuples', 'Remove draft-only refusal', 'Restore three quoted subnet regex strings to original two-backslash bytes'], 'effects': 'Four original stopped-container adds and original log/put markers only; no starts/mount/env/veth changes', 'failure_retained': 'User duplicate si9b-ws /data/si-out add error followed by complete actual41 witness; execution timing/cause unknown. No mount replay or removal.', 'next': 'Final source review then Root release; actual new container identities/stopped state/target image healthcheck required before any start'}
(out / 'BOUND_PROOF.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
print(json.dumps({k: report[k] for k in ('status', 'operator_sha256', 'operator_bytes', 'maximum_line_characters', 'actual_user_rows_sha256')}))
