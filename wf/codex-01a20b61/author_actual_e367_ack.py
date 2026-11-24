"""Root inspection of actual archived facts, then the existing finite eight-field ACK."""
from pathlib import Path
import ast
import hashlib
import json
import stat
import subprocess
import zipfile

C = Path('C:/Users/NSDAA/CRYPTO')
AREA = C / '.cache/p7-claude-provider/continuation-20261124/native55-execution/disposition-measured-parent-execution-20261124'
E = AREA / 'evidence'
O = C / '.cache/integration/p6-cli-disposition-adoption-01a20b61/root-ack-e367-v1'
H = 'e36773bbba3a79642f21e4544bee3b059f586bd0'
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
assert sha(helper) == '4d6860330ff4eb56da5117f3a04ffe1422fe1102d419ba2052478646e6f34e41'
native = next(ast.literal_eval(n.value) for n in ast.parse(helper).body if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == '_NATIVE' for t in n.targets))
assert sha(native.encode()) == P
assert sha(blob('scripts/linux_gate.py')) == '2bf9b53635dbb0963e90693bf1766290fd3c020c7fb2aef5f2da304c7c4e4b45'
review_paths = [
    ('.cache/integration/p7-lock-parent-adoption-01a20b62/v1/independent-review.json', 'f1a18d5480e56f78ad92f3861a62f8d370a6e36e3f1e17e408d912bb8a5f8f6b', 'ACTUAL_SOURCE_CLOSED0'),
    ('.cache/integration/p6-cli-disposition-adoption-01a20b61/historical-pin-tool-v4-measured-parent/independent-review.json', 'a91a73cc8a93312cd62188f3e332f2e3ffc66c05126d967a558f848bc4851711', 'TOOL_SOURCE_CLOSED0_ACTUAL12_CONTROLS'),
]
for name, pin, status in review_paths:
    raw = (C / name).read_bytes()
    assert sha(raw) == pin
    review = json.loads(raw)
    assert review['status'] == status and review['open_findings'] == []
assert sha((C / '_wf/claude-85437152/pregate.py').read_bytes()) == 'ee47b284a7eea863125a82a07b21bf0ea04906a6fbf62d41b52a5e0a14d665ed'
q = json.loads((C / '.cache/integration/qualifications/P7-CLI-DISPOSITION-E367-B-20261124/source.json').read_bytes())
assert q['status'] == 'GREEN' and q['head'] == H and q['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED' and q['gate_exit'] == 0
raw = (E / 'census.json').read_bytes()
d = json.loads(raw)
digest = sha(raw)
assert digest == '8a07d97a8169ffefd38c63629d4782bc2ec00d5831861e1e5d91b51671efa8c2' and canonical(d) == raw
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
    'DIAG-P7-NATIVE55-81DD-TEST2-20261124.zip': 'e4bf5954f2a395c992114b6052362ea2595ad565e505f04ff8ed2b07c1587353',
    'META-P7-CLI-CENSUS-E367-20261124.zip': '2240b822a774b2f4a1e4e9b5b0cb183a57bd87c67ac8963cdd8c655771348e7a',
    'P7-CLI-DISPOSITION-E367-B-20261124.zip': 'b425157b60a07506007cb29e03fa684237e25a89cd55b89f3fd8f757938bf6cc',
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
