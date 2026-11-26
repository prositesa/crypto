"""Save the terminal owned receipt and stop continuity; no target operation."""
import hashlib
import json
import zipfile
from pathlib import Path

C = Path('C:/Users/NSDAA/CRYPTO')
A = Path(__file__).parent
LABEL = 'DIAG-P6-SBOX-GATE-READ-C621-TEST-20261126'
OUT = A / 'runs' / LABEL
terminal = json.loads((OUT / 'terminal.json').read_bytes())
assert terminal['receipt']['state'] == 'TERMINAL'
assert terminal['receipt_return'] == 3
assert terminal['receipt']['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED'
archive = Path(terminal['archive'])
assert hashlib.sha256(archive.read_bytes()).hexdigest() == terminal['archive_sha256']
with zipfile.ZipFile(archive) as zipped:
    names = zipped.namelist()
    assert len(names) == len(set(names)) and zipped.testzip() is None
    for name in names:
        if name.startswith('workflow/'):
            path = OUT / name.removeprefix('workflow/')
        elif name.startswith('receipts/'):
            path = C / '.cache/integration/receipts' / name.removeprefix('receipts/')
        elif name == 'linux-gate/receipt.json':
            path = C / '.cache/integration/receipts' / (LABEL + '.json')
        elif name.startswith('linux-gate/'):
            path = C / '.cache/linux-gate' / LABEL / name.removeprefix('linux-gate/')
        else:
            raise AssertionError(name)
        assert zipped.read(name) == path.read_bytes(), name
inspection = {
    'state': 'USER_REQUESTED_STOP_ALL_EXECUTOR_WORK',
    'label': LABEL,
    'host_exit': 1,
    'receipt_exit': 3,
    'receipt_identity': terminal['receipt']['identity'],
    'receipt_child_pid_terminal_not_active': terminal['receipt']['child_pid'],
    'exec_session_terminal': 57888,
    'archive_sha256': terminal['archive_sha256'],
    'CRC_and_all_byte_verified_members': len(names),
    'source': terminal['source_head'],
    'namespace_run': LABEL + '--role-feb733e06ade28ec4b5165ba3649c5f0',
    'namespace_birth': {'dev': 19, 'ino': 23074849},
    'namespace_custody': 'HELD_CLEANUP_UNCONFIRMED_NO_NEW_TARGET_QUERY',
    'frozen_retained': terminal['frozen'],
    'original_error': 'Gate requires the existing complete official cached App venv',
    'failing_source_predicate': 'scripts/linux_gate.py:9408 original cached App marker equality',
    'actual_marker_missing_or_mismatch_cause': 'UNKNOWN_NOT_YET_READ',
    'App_UID1001_UID1010_KEY_MISSING_acceptance': False,
    'new_remote_cleanup_or_read_after_user_stop': False,
    'whole_phase_accepted': False,
}
inspection_path = A / 'USER-STOPPED-GATE-READ-TERMINAL-INSPECTION.json'
with inspection_path.open('x', encoding='utf-8', newline='\n') as stream:
    json.dump(inspection, stream, indent=2, sort_keys=True)
    stream.write('\n')

backup = A / 'continuity-before-user-stop-20261126'
backup.mkdir()
paths = [C / '.cache/integration/p6-critical-executor-01a20b61/v1/CURRENT.json', C / '.cache/integration/p6-source7-current-union-01a20b61/v1/ROOT-CONTINUATION.json']
for index, path in enumerate(paths):
    raw = path.read_bytes()
    snapshot = backup / (str(index) + '-' + path.name)
    snapshot.write_bytes(raw)
    data = json.loads(raw)
    data['state'] = 'STOPPED_AT_EXPLICIT_USER_REQUEST_TERMINAL_GATE_READ_INFRA_NAMESPACE_HELD'
    data['user_stop_reason'] = 'احفظ شغلك ووقف لاني طالع الدوام وباخذ اللابتوب'
    data['current_native'] = inspection
    data['current_source'] = 'c6215877fa3c4d28f21400c34db16c9cf4cc7ef4'
    data['current_code'] = data['current_source']
    data['target_still_held'] = True
    data['next_step'] = 'STOP. No target/native/read/cleanup/disposition until the user resumes. Retained c621 marker equality refusal needs original cached-App/ensure_venv diagnosis and own namespace custody after resume; no unchanged retry or old-case facts.'
    data['current_critical_next'] = {'state': 'USER_STOPPED', 'target_test': 'HELD_NAMESPACE_FEB733_NO_LIVE_EXECUTOR_JOB', 'source': data['current_source'], 'next': data['next_step'], 'whole_phase': 'OPEN', 'protected_HYG3': 'Existing NativePaper/PFS/read_queries and receiver-observer hunks await P5 bounded release; no protected edit/known-RED wholeB replay', 'PPS': 'RootP5 retain_outcome bounded release f48833a3, Root6 PPS writes paused', 'shared_scripts': 'Gate/SI9 temporary P5 contextual H3 exclusive lease until actual RETURN'}
    data['previous_front_snapshot'] = {'path': str(snapshot), 'sha256': hashlib.sha256(raw).hexdigest()}
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + '\n', encoding='utf-8', newline='\n')

handoff = C / '.claude/worktrees/p6-coordination-01a20b61/docs/HANDOFF.md'
old = handoff.read_text(encoding='utf-8')
line = '- **USER STOP — saved and stopped, 2026-11-26:** User said «احفظ شغلك ووقف لاني طالع الدوام وباخذ اللابتوب». Original DIAG-P6-SBOX-GATE-READ-C621-TEST-20261126/session57888 was already TERMINAL host1/receipt3/PROVEN_CLEAN_AND_UNCHANGED on c621. Archive d1e345b039865def975cb2644952da4713669ebddd943f9ece8fab60092f8bdc verified ' + str(len(names)) + ' unique CRC/all member bytes; inspection C:/Users/NSDAA/CRYPTO/.cache/integration/p6-current-installed-role-context-01a20b61/v1/cohort-c621/USER-STOPPED-GATE-READ-TERMINAL-INSPECTION.json. Actual first refusal Gate9408/9409 cached App completion-marker equality; missing/mismatched marker reason UNKNOWN, not a proven child-access failure and no build/retry. Namespace DIAG-P6-SBOX-GATE-READ-C621-TEST-20261126--role-feb733e06ade28ec4b5165ba3649c5f0/dev19/ino23074849 remains HELD, original cleanup UNCONFIRMED and frozen c621 retained; no post-stop target read/cleanup/disposition/native. No live executor native/watcher/job. Accepted B34618/metadata15+official cleanup and current context5949/7cd remain retained, no image/init/slot/CP4/wholephase credit. Gate/SI9 temporary P5-exclusive until actual RETURN; PPS retain_outcome bounded return C:/Users/NSDAA/CRYPTO/.cache/integration/p6-critical-executor-01a20b61/v1/PPS-RETAIN-OUTCOME-BOUNDED-RETURN-TO-P5.json SHA f48833a36e2a64bbf62f8ebadfd69ef5e45bf5e18e9dd8edf18606b3ca8673a5 is separate from pending existing NativePaper/PFS/read_queries+receiver-observer HYG3 release. Root6 PPS/protected writes paused; WIP4 unadopted; whole QA/PAPER/default-image/mutations/exits17/final train/merge/deploy OPEN. Resume only at user instruction; preserve raw histories and never borrow 2b9/metadata15 custody facts.\n\n'
handoff.write_text(line + old, encoding='utf-8', newline='\n')
print(json.dumps({'state': 'STOPPED', 'archive_members': len(names), 'inspection_sha256': hashlib.sha256(inspection_path.read_bytes()).hexdigest(), 'host_session_terminal': True, 'target_actions_after_stop': 0}))
