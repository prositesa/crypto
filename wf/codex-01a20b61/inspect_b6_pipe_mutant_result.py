"""Inspect the original archived one-case causal result, never relabel a refusal."""
from pathlib import Path
import hashlib
import json
import subprocess
import zipfile

C = Path('C:/Users/NSDAA/CRYPTO')
R = C / '.claude/worktrees/p6-b6-pipe-mutant-01a20b61-never-merge'
O = C / '.cache/integration/p6-scaffold-reconcile-01a20b61/b6-partial-pipe-mutant-actual-v1'
H = 'eb527d60096a482acb9ea8157c6b66c28e8cbef3'
LABEL = 'DIAG-P6-B6-PIPE-MUTANT-20261125'
S = 'tests/unit/scaffold/test_linux_gate_brain_composed.py::test_partial_worker_pipe_acquisition_retires_the_first_owned_pair'
area = C / '.cache/integration/diagnostics' / LABEL
sha = lambda raw: hashlib.sha256(raw).hexdigest()
original = json.loads((area / 'ROOT-ARCHIVE-INSPECTION.json').read_bytes())
assert original['label'] == LABEL and original['head'] == H
assert original['verdict'] == 'RED' and original['outcomes'] == {'failed': 1}
assert original['remaining_owned_containers'] == []
assert original['source_clean_unchanged'] is True
assert original['attached_source_retained'] is True and original['owned_freeze_created'] is False
archive_path = Path(original['archive'])
assert sha(archive_path.read_bytes()) == original['archive_sha256']
with zipfile.ZipFile(archive_path) as archive:
    assert archive.testzip() is None
    names = archive.namelist()
    assert len(names) == len(set(names)) == 6
    diagnostic = json.loads(archive.read('workflow/diagnostic.json'))
    process = json.loads(archive.read('workflow/diagnostic.process.json'))
    summary = json.loads(archive.read('linux-gate/run-0001/summary.json'))
    stdout = archive.read('workflow/diagnostic.stdout.txt').decode()
    stderr = archive.read('workflow/diagnostic.stderr.txt').decode()
    log = archive.read('linux-gate/run-0001/pytest-B.log').decode()
    for member in names:
        source = (area / member[len('workflow/'):]) if member.startswith('workflow/') else (R / '.cache/linux-gate' / LABEL / member[len('linux-gate/'):])
        assert archive.read(member) == source.read_bytes()
    assert diagnostic['head'] == diagnostic['head_after'] == summary['head'] == H
    assert diagnostic['status_before'] == diagnostic['status_after'] == []
    assert diagnostic['target'] == 'x86' and diagnostic['exit'] == 1
    assert diagnostic['status'] == 'DIAGNOSTIC_NOT_QUALIFYING'
    assert process['terminal'] is True and process['exit'] == 1
    assert summary['machine'] == 'x86_64' and summary['python'] == '3.14.8'
    report = summary['steps']['pytest-B']['report']
    assert report['outcomes'] == {'failed': 1} and report['deselected'] == 0
    assert report['skip_ids'] == {} and len(report['failures']) == 1
    failure = report['failures'][0]
    assert failure['id'] == S
    assert 'assert _descriptor_identity(descriptor) != identity' in stdout
    assert 'test_linux_gate_brain_composed.py:64' in stdout
    assert 'E   assert (14, 9398) != (14, 9398)' in stdout
    command = next(line for line in stdout.splitlines() if line.startswith('===== pytest-B: '))
    assert command.split(' -q ', 1)[1].strip() == S
    assert command in log and 'assert _descriptor_identity(descriptor) != identity' in log
assert subprocess.check_output(['git', '-C', str(R), 'rev-parse', 'HEAD']).decode().strip() == H
assert not subprocess.check_output(['git', '-C', str(R), 'status', '--porcelain']).strip()
binding = json.loads((O / 'RUNTIME-COMMAND.json').read_bytes())
assert binding['source_head'] == H and binding['selectors'] == [S]
record = {'status': 'CAUSAL_MUTANT_KILLED_BY_GENUINE_OWNED_FD_IDENTITY_ASSERTION', 'runtime_source_head': H, 'never_merge': True, 'target': 'x86', 'scope': 'ONE original DIAG selector, NOT qualifying', 'selector': S, 'outcomes': report['outcomes'], 'pytest_process_seconds': summary['steps']['pytest-B']['seconds'], 'underlying_tool_verdict': summary['verdict'], 'underlying_tool_findings_preserved': summary['findings'], 'archive': str(archive_path), 'archive_sha256': original['archive_sha256'], 'unique_archive_members': 6, 'CRC_and_every_archived_member_byte_verified': True, 'failure': failure, 'literal_failure_location': 'tests/unit/scaffold/test_linux_gate_brain_composed.py:64', 'causal_reason': 'Second pipe constructor raises EMFILE before the restored pre-fix try/finally. The genuine first pipe FD birth identity remains live, so the unchanged original test fails its FD identity assertion before any fork or Root-role effects.', 'oracle_owned_cleanup': 'Existing identity-checked finally closes only the two measured own-pipe births; socket context owns listener. No secondary cleanup failure appears as the terminal failure. No global FD/process cleanup was used.', 'all_other_code_oracle_nativepins_held': True, 'native_eligible': False, 'source_before_after_clean_and_exact': True, 'owned_containers_remaining': [], 'attached_source_retained': True, 'owned_freeze_created': False, 'fixed21_green_reused_archive': 'a5ae227256483dae52c245a52b38da890903a9d4cbf647e17abf5565d26dad8f', 'fixed21_replayed': False, 'native_SSH_Rootcase_fullqual_or_Windows_producttests': False, 'phase_release_deploy': 'OPEN', 'stderr': stderr}
p = O / 'ACTUAL-CAUSAL-RESULT.json'
assert not p.exists()
p.write_bytes((json.dumps(record, indent=2, sort_keys=True) + '\n').encode())
print(json.dumps({'status': record['status'], 'head': H, 'archive_sha256': original['archive_sha256'], 'result_sha256': sha(p.read_bytes()), 'outcomes': report['outcomes'], 'seconds': record['pytest_process_seconds']}))
