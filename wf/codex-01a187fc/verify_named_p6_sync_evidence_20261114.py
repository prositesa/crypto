from pathlib import Path
import hashlib
import json
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
B = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1'
E = B / 'named-sync-evidence-verification-v1'
assert not E.exists()
ref = subprocess.check_output(['git', 'rev-parse', 'refs/remotes/origin/sync-state'], cwd=R).decode('ascii').strip()
names = [
    'portal-runtime-next-v1/portal-normal64-v1/PRE-P6-PORTAL-CORE64-A/ROOT_ACTUAL_RESULT.json',
    'portal-runtime-next-v1/portal-normal64-v1/leg-b-v1/PRE-P6-PORTAL-CORE64-B/ROOT_ACTUAL_RESULT.json',
    'portal-http-runtime-next-v1/healthy1-actual-v1/DIAG-P6-HTTP-ROLE-FAILED1-A/ROOT_ACTUAL_RESULT.json',
    'portal-http-runtime-next-v1/remaining51-architecture22-preparation-v1/DIAG-P6-HTTP-REMAINING73-A/ROOT_ACTUAL_RESULT.json',
]
rows = []
for n in names:
    local = B / n
    raw = local.read_bytes()
    # Only these named public test-result JSONs; no other state blob is read.
    remote_name = 'cache/' + local.relative_to(R / '.cache').as_posix()
    meta = subprocess.check_output(['git', 'ls-tree', '-z', ref, '--', remote_name], cwd=R)
    row = {'local_relative': local.relative_to(R).as_posix(), 'state_name': remote_name,
           'local_sha256': hashlib.sha256(raw).hexdigest(), 'present': bool(meta), 'exact': False}
    if meta:
        records = [s for s in meta.split(b'\0') if s]
        assert len(records) == 1
        bits, actual_name = records[0].split(b'\t', 1)
        mode, kind, oid = bits.decode('ascii').split()
        assert mode in ('100644', '100755') and kind == 'blob'
        assert actual_name.decode('utf-8') == remote_name
        mirrored = subprocess.check_output(['git', 'cat-file', 'blob', oid], cwd=R)
        row['state_blob'] = oid
        row['state_sha256'] = hashlib.sha256(mirrored).hexdigest()
        row['exact'] = mirrored == raw
    rows.append(row)
E.mkdir()
(E / 'RESULT.json').write_text(json.dumps({
    'observed_local_remote_tracking_ref': ref, 'rows': rows,
    'fresh_network_fetch': False,
    'credit': 'Only exact named blobs at this observed ref; absent blobs are not mirrored here. No full-cache/current-remote/shared-memory mirror claim.',
    'secret_or_transcript_or_protected_bootstrap_access': False,
}, indent=2) + '\n', encoding='utf-8', newline='\n')
print(json.dumps({'observed_ref': ref, 'present': sum(row['present'] for row in rows), 'exact': sum(row['exact'] for row in rows), 'checked_named_public_results': len(rows), 'full_mirror_claim': False}))
