"""One read-only original-directory join, only after the released producer succeeds."""
from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
U = R / '.cache/p6-full-closure/claude-si9-operating-inventory-20261109/route-b/governed-stage1-transport-v1'
POST = U / 'post-transfer-original-id-join-v1'
AE = U / 'sync-deploy-mutex-lifecycle-v1/original-api-adapter-draft-v1/elapsed-source3a8-v1'

def io(p):
    assert p.is_absolute() and p.is_relative_to(U) and '..' not in p.parts
    return Path('\\\\?\\' + str(p))

def pinned(p, digest):
    raw = io(p).read_bytes()
    assert hashlib.sha256(raw).hexdigest() == digest
    return raw

source = POST / 'post_transfer_original_ids_DRAFT.py'
raw = pinned(source, 'b471c114b7b9be2ccd2a9a2484ff4aea79b2b7426fc2c8da2d2448b43265804f')
envelope_raw = pinned(POST / 'POST_JOIN_ENVELOPE_DRAFT.json', 'e3e4dbd5b352a354bddf01e48cf08a4fb56c59017c2e6f0781d5d02d1c80b82a')
envelope = json.loads(envelope_raw)
pinned(POST / 'E11_POST_JOIN_SOURCE_REVIEW.json', '03859e4b0ab8ab5232f5e418fefb66013848c478798448d476cafee240458c60')
pinned(U / 'ROOT_ACTUAL_DIRECTORY_BOOTSTRAP.json', '9c9c67aab9fa8bfa39d365158bb7c0227e8981f85c8603f9a70b2d4dde9fa2d2')
pinned(AE / 'ROOT_ELAPSED_FILE_TRANSFER_ACK.json', 'bcdeb221647a4f21f17affb5e7c2b8210db79a229aac64f27a789e7731963d3a')
pinned(AE / 'same_hold_elapsed_original_api_DRAFT.py', '9db271ab1308e796853a03c16f3a9c627ab7b021a455ef41eaf38babd5c4ef92')
producer_raw = io(AE / 'actual-original-api-transfer-v1/OUTER_RESULT.json').read_bytes()
producer = json.loads(producer_raw)
assert producer['exit'] == 0
assert producer['status'] == 'ORIGINAL_PRODUCER_SUCCESS_POST_ORIGINAL_ID_JOIN_PENDING'
assert producer['public_source_candidate_default_before_after_held'] is True
assert producer['source_sha256'] == '9db271ab1308e796853a03c16f3a9c627ab7b021a455ef41eaf38babd5c4ef92'
assert producer['ack_sha256'] == 'bcdeb221647a4f21f17affb5e7c2b8210db79a229aac64f27a789e7731963d3a'
assert producer['roles_rsc_start_ack'] is False
assert envelope['target'] == 'trader@172.31.0.3:22'
assert envelope['outer_timeout_seconds'] == 120.0 and envelope['file_effects'] == []
expected = {'data': [66304, 22549396, 1000, 1000, 488], 'xfer': [66304, 27399923, 1000, 1000, 493], 'kit': [66304, 27399924, 1000, 1000, 493]}
assert envelope['original_directory_ids'] == expected
O = io(AE / 'actual-post-original-id-join-v1')
assert not O.exists(), 'This exact read-only post join must not be replayed blindly.'
O.mkdir()

def save(name, value):
    with (O / name).open('x', encoding='utf-8') as stream:
        json.dump(value, stream, indent=2)
        stream.write('\n')

save('INTENT.json', {'started_utc': datetime.now(timezone.utc).isoformat(), 'producer_sha256': hashlib.sha256(producer_raw).hexdigest(), 'source_sha256': hashlib.sha256(raw).hexdigest(), 'operation': 'ONE_REVIEWED_READ_ONLY_ORIGINAL_IDS_FILES_JOIN', 'no_roles_rsc_start': True})
code = 1
result = {'status': 'HOLD_UNCONFIRMED', 'producer_sha256': hashlib.sha256(producer_raw).hexdigest(), 'source_sha256': hashlib.sha256(raw).hexdigest(), 'role_or_phase_acceptance': False}
try:
    done = subprocess.run(envelope['argv'], input=raw, capture_output=True, timeout=120, check=False, cwd=R)
    (O / 'stdout.log').write_bytes(done.stdout)
    (O / 'stderr.log').write_bytes(done.stderr)
    result.update(remote_exit=done.returncode, stdout_sha256=hashlib.sha256(done.stdout).hexdigest(), stderr_sha256=hashlib.sha256(done.stderr).hexdigest())
    assert done.returncode == 0 and not done.stderr and len(done.stdout) <= 8192
    report = json.loads(done.stdout)
    assert report['format'] == 'si9b.post-transfer-original-id-join.v1'
    assert report['status'] == 'ORIGINAL_IDS_FILES_JOINED_DATA_ONLY'
    assert report['directories_before'] == report['directories_after'] == expected
    assert report['data_before'] == report['data_after'] == expected['data']
    assert report['tar']['bytes'] == 168741376 and report['tar']['content_read'] is False
    assert report['tar']['sha256_status'] == 'NOT_READ_OR_HASHED_METADATA_ONLY'
    assert report['rsc']['bytes'] == 15257 and report['rsc']['body_emitted'] is False
    assert report['rsc']['sha256'] == 'c76bc8e6820afe8720a171452be08597c802022cc13bc823aaf0ae64419a00cb'
    assert all(report[key]['nlink'] == 1 and report[key]['mode'] == 0o644 for key in ('tar', 'rsc'))
    assert report['sidecars'] == 'ALL_FOUR_SYNC_NEW_PREV_ABSENT'
    save('OBSERVED.json', report)
    result['status'] = 'ACTUAL_ORIGINAL_IDS_FILES_JOINED_DATA_ONLY'
    result['remaining'] = 'Governed native si9b-prepare and judged O0 PREPARED first; then user U1 image-copy/create-stopped and actual target health predicate; no Root/roles/start acceptance'
    code = 0
except BaseException as failure:
    if isinstance(failure, subprocess.TimeoutExpired):
        (O / 'timeout.stdout.log').write_bytes(failure.stdout or b'')
        (O / 'timeout.stderr.log').write_bytes(failure.stderr or b'')
    result['failure_type'] = type(failure).__name__
finally:
    result['source_before_after_held'] = io(source).read_bytes() == raw and io(POST / 'POST_JOIN_ENVELOPE_DRAFT.json').read_bytes() == envelope_raw
    if not result['source_before_after_held']:
        code = 1
        result['status'] = 'HOLD_SOURCE_IDENTITY_CHANGED'
    result['exit'] = code
    result['ended_utc'] = datetime.now(timezone.utc).isoformat()
    save('ROOT_ACTUAL_RESULT.json', result)
    print(json.dumps(result))
raise SystemExit(code)
