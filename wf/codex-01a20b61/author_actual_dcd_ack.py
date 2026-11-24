"""Root inspection of actual archived facts, then the existing finite eight-field ACK."""
from pathlib import Path
import ast
import hashlib
import json
import stat
import subprocess
import zipfile

C = Path('C:/Users/NSDAA/CRYPTO')
AREA = C / '.cache/p7-claude-provider/continuation-20261124/native55-execution/disposition-local-evidence-execution-20261124'
E = AREA / 'evidence'
O = C / '.cache/integration/p6-cli-disposition-adoption-01a20b61/root-ack-dcd-v2'
H = 'dcd66fa6561e22b641e307cc4d10576fff30549a'
P = 'b31f9eb465edf229750b596bfd47c83ff3fa34f4e563447444f29e2d012740f4'
RUN = 'DIAG-P7-NATIVE55-81DD-TEST2-20261124--role-f6ead8741072da43ee8fa67593c4c2c4'

def sha(raw):
    return hashlib.sha256(raw).hexdigest()

def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=True).encode('ascii')

def blob(name):
    return subprocess.check_output(['git', '-C', str(C), 'show', H + ':' + name])

if O.exists():
    raise RuntimeError('Preserve existing Root ACK evidence')
helper = blob('scripts/linux_cli_incident_retire.py')
assert sha(helper) == '314032b2d0664a188e83effa53edf184a1a943ef3909fa13629b7167ad4cf157'
native = next(ast.literal_eval(n.value) for n in ast.parse(helper).body if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == '_NATIVE' for t in n.targets))
assert sha(native.encode()) == P
assert sha(blob('scripts/linux_gate.py')) == '2bf9b53635dbb0963e90693bf1766290fd3c020c7fb2aef5f2da304c7c4e4b45'
review_paths = [
    ('.cache/integration/p7-local-evidence-adoption-01a20b62/v1/independent-review.json', 'bb7147202d124431b6a0c07d350a55c721c3710fd41f7f89e433c31311d76320', 'ACTUAL_SOURCE_CLOSED0'),
    ('.cache/integration/p6-cli-disposition-adoption-01a20b61/historical-pin-tool-v5-windows-evidence/independent-review.json', '869482a60fecf57088fa39044d6d3f9126f49f0cd6044881a2c0766d939f85f7', 'TOOL_SOURCE_CLOSED0_ACTUAL13_CONTROLS'),
]
for name, pin, status in review_paths:
    raw = (C / name).read_bytes()
    assert sha(raw) == pin
    review = json.loads(raw)
    assert review['status'] == status and review['open_findings'] == []
assert sha((C / '_wf/claude-85437152/pregate.py').read_bytes()) == 'e6e5fadc11c6a72a6a7b4fca14ec96363eb727267b67009c53a0a6696d384628'
q = json.loads((C / '.cache/integration/qualifications/P7-CLI-DISPOSITION-DCD6-B-20261124/source.json').read_bytes())
assert q['status'] == 'GREEN' and q['head'] == H and q['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED' and q['gate_exit'] == 0
qa = json.loads((C / '.cache/integration/qualifications/P7-CLI-DISPOSITION-DCD6-A-20261124/source.json').read_bytes())
assert qa['status'] == 'GREEN' and qa['head'] == H and qa['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED' and qa['gate_exit'] == 0
raw = (E / 'census.json').read_bytes()
d = json.loads(raw)
digest = sha(raw)
assert digest == '0db5ee5016cf8cace9cfd75f0766dfb641d9c8bbff66635187c775f4afe6cbf9' and canonical(d) == raw
assert {k: v for k, v in d.items() if k != 'state'} == dict(format='linux-gate.cli-incident-census.v1', run=RUN, target='test2', dev=27, ino=36966953, program_sha256=P, source_head=H)
s = d['state']
assert set(s) == set('credentials boot_id namespaces bootstrap owner lock marker created owner_dead temp_absent entries prefixes_absent'.split())
assert s['credentials'] == {'uid': [0, 0, 0], 'gid': [0, 0, 0], 'groups': [0]}
assert s['owner_dead'] is s['temp_absent'] is s['prefixes_absent'] is True
assert s['bootstrap']['value']['boot_id'] == s['boot_id'] and s['bootstrap']['value']['namespaces'] == s['namespaces']
owner = s['owner']['value']
assert owner == s['lock']['value'] == dict(run=RUN, pid=5748, pgid=5748, leader_start=24700176)
assert s['bootstrap']['value']['session'] == owner['pid']
assert s['lock']['runs_parent_stat'][3:5] == [1000, 1000] and stat.S_IMODE(s['lock']['runs_parent_stat'][2]) == 0o700
assert s['lock']['stat'][3:6] == [0, 0, 1] and stat.S_IMODE(s['lock']['stat'][2]) == 0o600
assert s['marker']['stat'] == s['entries']['uncertainty.json']['stat']
assert s['marker']['sha256'] == sha(canonical(dict(format='linux-gate.role-uncertainty.v1', run=RUN)))
report = json.loads((E / 'census-report.json').read_bytes())
assert report['verdict'] == 'CENSUS_RECORDED' and report['census_sha256'] == digest and report['source_head'] == H and report['program_sha256'] == P
assert not report['native_case_accepted'] and not report['phase_accepted']
log = (E / 'census.log').read_text(encoding='utf-8')
records = [line.removeprefix('CLI-INCIDENT-CENSUS ') for line in log.splitlines() if line.startswith('CLI-INCIDENT-CENSUS ')]
assert len(records) == 1 and records[0].encode('ascii') == raw
archives = {
    'P7-CLI-DISPOSITION-DCD6-A-20261124.zip': '611e70872e00640d6590e03d84c967ec527848614940bc7a7b43e582c0ce1028',
    'DIAG-P7-NATIVE55-81DD-TEST2-20261124.zip': 'e4bf5954f2a395c992114b6052362ea2595ad565e505f04ff8ed2b07c1587353',
    'META-P7-CLI-CENSUS-DCD6-20261124.zip': '08a1110f649500df5468aa2d224fd0a05be8d692e72f997d212e8ce5efe7daac',
    'P7-CLI-DISPOSITION-DCD6-B-20261124.zip': 'a9b0f827339ab039b9cc5a61218a7b0286ef7c7cd4491686f6758182776c672b',
}
for name, pin in archives.items():
    path = C / '.cache/integration/run-logs' / name
    assert sha(path.read_bytes()) == pin
    with zipfile.ZipFile(path) as z:
        assert z.testzip() is None
        if name.startswith('META'):
            for leaf in ('census.json', 'census-report.json', 'census.log'):
                members = [n for n in z.namelist() if n.endswith('/' + leaf)]
                assert len(members) == 1 and z.read(members[0]) == (E / leaf).read_bytes()
        if name.startswith('DIAG'):
            assert b'ROOT_ROLE_CLEANUP_UNCONFIRMED' in z.read('linux-gate/run-0001/root-role-cleanup.log')
            assert json.loads(z.read('linux-gate/run-0001/creation.json')) == dict(format='linux-gate.role-staging.v1', run=RUN, dev=27, ino=36966953)
            braw = z.read('linux-gate/run-0001/courier/binding.json')
            assert sha(braw) == 'bff815900604e1080339e076ee323160f849edfc1f2e4b01f03bb97b0945e151'
            binding = json.loads(braw)
expected = {name: ('file', None) for name in ('staging.json', 'binding.json', 'role-payload.json', 'snapshot.tar.gz', 'payload.tar.gz', 'bootstrap-owner.json', 'owner.json', 'uncertainty.json', 'cli-native-intent.json', 'cli-native-created.json')}
for prefix, mode in [('source', 0o644), ('payload', 0o444)]:
    expected[prefix] = ('dir', None)
    for name, row in binding[prefix].items():
        parts = (prefix + '/' + name).split('/')
        for i in range(1, len(parts)):
            expected['/'.join(parts[:i])] = ('dir', None)
        expected['/'.join(parts)] = (mode, row['size'])
assert set(expected) == set(s['entries']) and len(expected) == 2837
for name, (kind, size) in expected.items():
    entry = s['entries'][name]
    m = entry['stat']
    assert entry['link'] is None and m[0] == 27 and m[3:5] == [0, 0]
    if kind == 'dir':
        assert stat.S_ISDIR(m[2]) and stat.S_IMODE(m[2]) == 0o700
    else:
        assert stat.S_ISREG(m[2]) and m[5] == 1 and not m[2] & 0o022
        if kind != 'file':
            assert stat.S_IMODE(m[2]) == kind and m[6] == size
operation = json.loads((AREA / 'CENSUS_RESULT.json').read_bytes())
assert operation['child_exit'] == 0 and operation['receipt_state'] == 'TERMINAL' and operation['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED'
assert operation['receipt_return'] == 3 and operation['worktree_removed'] and not operation['old_namespace_released']
ack = dict(format='linux-gate.cli-incident-retire-ack.v1', run=RUN, target='test2', dev=27, ino=36966953, census_sha256=digest, program_sha256=P, source_head=H)
ack_raw = canonical(ack)
assert len(ack) == 8 and not ack_raw.endswith(b'\n')
O.mkdir(parents=True)
(O / 'ROOT-INSPECTION.json').write_text(json.dumps({'status': 'ROOT_INSPECTED_ACTUAL_FACTS_AND_AUTHORED_FINITE_ACK', 'author': 'Root Codex01a20b61 / win-naji', 'source_head': H, 'census_sha256': digest, 'archive_sha256': archives, 'all_2837_entries_match_original_archived_binding': True, 'actual_root_sameboot_namespace_deadowner_pidfd_group_session_temp_prefix_guards': 'Observed by exact reviewed native program; actual state, log, source, archive and existing guard implementation inspected by Root; no duplicate SSH', 'read_started_utc': report['read_started_utc'], 'read_ended_utc': report['read_ended_utc'], 'receipt_wrapper3_is_metadata_not_pytest_acceptance': True, 'ack_sha256': sha(ack_raw), 'authorized_action': 'P7 sole same-source guarded retire with mandatory fresh identical census recheck under existing flock; preserve on any refusal', 'namespace_still_held': True, 'native_or_phase_accepted': False}, indent=2) + '\n', encoding='utf-8')
with (O / 'ROOT-ACK.json').open('xb') as f:
    f.write(ack_raw)
assert (O / 'ROOT-ACK.json').read_bytes() == ack_raw
print(json.dumps({'ACK': str(O / 'ROOT-ACK.json'), 'sha256': sha(ack_raw), 'inspection_sha256': sha((O / 'ROOT-INSPECTION.json').read_bytes()), 'retired': False}))
