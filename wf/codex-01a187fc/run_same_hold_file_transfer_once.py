from pathlib import Path
from datetime import datetime, timezone
from types import ModuleType
import hashlib
import json
import os
import sys

R = Path('C:/Users/NSDAA/CRYPTO')
D = R / '.cache/p6-full-closure/claude-si9-operating-inventory-20261109/route-b/governed-stage1-transport-v1/sync-deploy-mutex-lifecycle-v1/original-api-adapter-draft-v1'
X = Path('\\\\?\\' + str(D))
O = X / 'actual-original-api-transfer-v1'
SRC_SHA = '276b470893adae770c60ef6d6daf5be85631ce0af5577ec203fe0e7dfe0769fa'
ACK_SHA = '075bdb5b9f62af874b88481b7f2a988290657e9a86a6783c7ce6261914206a37'
source = X / 'same_hold_original_api_DRAFT.py'
raw = source.read_bytes()
assert hashlib.sha256(raw).hexdigest() == SRC_SHA
assert not O.exists(), 'This exact operational attempt must never be replayed.'
O.mkdir()
def save(name, value):
    target = O / name
    assert not target.exists()
    target.write_text(json.dumps(value, indent=2) + '\n', encoding='utf-8')
save('INTENT.json', {'status': 'ONE_ROOT_RELEASED_ORIGINAL_API_ATTEMPT', 'started_utc': datetime.now(timezone.utc).isoformat(), 'own_workflow_pid': os.getpid(), 'source_sha256': SRC_SHA, 'ack_sha256': ACK_SHA, 'root_main_release': '473dc49801c100a0ad4c3541fbcf3a899477500c', 'wait_s_nominal_not_elapsed_guarantee': 120.0, 'single_attempt': True, 'no_roles_rsc_start': True})
module = ModuleType('_root_operational_same_hold_adapter')
module.__file__ = str(D / 'same_hold_original_api_DRAFT.py')
exec(compile(raw, module.__file__, 'exec'), module.__dict__)
print('SAME_HOLD_ORIGINAL_FILE_OPERATION_STARTED', os.getpid(), flush=True)
code = 1
result = {'status': 'ACTUAL_OPERATION_UNCONFIRMED', 'source_sha256': SRC_SHA, 'ack_sha256': ACK_SHA, 'roles_rsc_start_ack': False, 'post_original_id_join': 'PENDING_NOT_PERFORMED'}
try:
    returned, observed = module.run_once(D / 'ROOT_SAME_HOLD_FILE_TRANSFER_ACK.json', ACK_SHA, wait_s=120.0)
    assert isinstance(returned, tuple) and len(returned) == 2
    code, lines = returned
    assert type(code) is int and isinstance(lines, list) and all(type(line) is str for line in lines)
    done, noop = observed
    assert type(done.code) is int and type(done.out) is bytes and type(done.err) is bytes
    (O / 'FRESH_NOOP.stdout.log').write_bytes(done.out)
    (O / 'FRESH_NOOP.stderr.log').write_bytes(done.err)
    save('FRESH_NOOP.json', {'code': done.code, 'observation': noop, 'stdout_sha256': hashlib.sha256(done.out).hexdigest(), 'stderr_sha256': hashlib.sha256(done.err).hexdigest(), 'original_id_join': True, 'inside_original_hold_before_deploy': True})
    result.update(exit=code, lines=lines, status='ORIGINAL_PRODUCER_SUCCESS_POST_ORIGINAL_ID_JOIN_PENDING' if code == 0 else 'ORIGINAL_PRODUCER_NONZERO_HOLD_NO_RETRY')
except BaseException as failure:
    code = 1
    done = getattr(failure, 'noop_done', None)
    if done is not None:
        assert type(done.out) is bytes and type(done.err) is bytes
        (O / 'REFUSED_NOOP.stdout.log').write_bytes(done.out)
        (O / 'REFUSED_NOOP.stderr.log').write_bytes(done.err)
    result.update(exit=code, status='ORIGINAL_OPERATION_EXCEPTION_HOLD_NO_RETRY', exception_type=type(failure).__name__, exception_message=str(failure), notes=list(getattr(failure, '__notes__', ())))
finally:
    try:
        module._pinned_inputs()
        assert hashlib.sha256(source.read_bytes()).hexdigest() == SRC_SHA
        result['public_source_candidate_default_before_after_held'] = True
    except BaseException as identity:
        result['public_source_candidate_default_before_after_held'] = False
        result['identity_error'] = type(identity).__name__
        code = 1
    result['ended_utc'] = datetime.now(timezone.utc).isoformat()
    save('OUTER_RESULT.json', result)
    print('SAME_HOLD_ORIGINAL_FILE_OPERATION_TERMINAL', json.dumps(result), flush=True)
raise SystemExit(code)
