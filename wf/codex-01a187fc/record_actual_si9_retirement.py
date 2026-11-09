from pathlib import Path
import datetime
import hashlib
import json
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
B = R / '.cache/p6-full-closure/claude-si9-operating-inventory-20261109'
D = B / 'native-adv12-d856-retire'
label = 'ROOT-SI9-RETIRE-ACTUAL-8768'
report = json.loads((D / 'retire-report.json').read_text(encoding='utf-8'))
receipt = json.loads((R / '.cache/integration/receipts' / (label + '.json')).read_text(encoding='utf-8'))
assert receipt['exit'] == 0 and receipt['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED'
assert receipt['before']['head'] == '8768c2ca34ae0a523248902c43343dc42617b263'
assert report['verdict'] == 'RETIRED' and report['recovery_source_held'] is True
assert report['retained'] == [] and report['refusal'] is None
assert report['clean'] == {'removed': True, 'word': 'ROOT-ROLE-NAMESPACE-REMOVED'}
assert report['phase2']['layout'] == 'ABSENT' and report['phase2']['marker'] == 'REMOVED'
assert len(report['phase2']['removed']) == 8
namespace = (D / 'namespace-census.json').read_bytes()
assert hashlib.sha256(namespace).hexdigest() == report['phase2']['namespace_census_sha256']
doc = {'grade': 'ACTUAL_RETAINED_LAYOUT_MARKER_NAMESPACE_RETIRED_NOT_NATIVE_CASE_ACCEPTANCE',
       'head': receipt['before']['head'], 'receipt': label, 'source_held': True,
       'census_sha256': report['root_census_ack_sha256'], 'phase2': report['phase2'],
       'clean': report['clean'], 'retained': [],
       'evidence': {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in D.iterdir() if p.is_file()},
       'd856_grade_unchanged': report['d856_grade_unchanged'],
       'capacity': 'Original .3 no longer blocked by this retained layout. Total at most TWO simultaneous ordinary router jobs; no third-job release.',
       'next': 'Claude frozen actual EACCES/uncapped ABSENT cofactor -> reviewed source/current seven-artifact packet -> installed ADV12 native retry. RouteB/default/release/full phases remain open.'}
(B / 'ROOT_ACTUAL_8768_RETIREMENT_RESULT.json').write_text(json.dumps(doc, indent=2) + '\n', encoding='utf-8')
for filename, suffix in [('retire.log', '.raw.log'), ('retire-report.json', '.RESULT.json')]:
    target = R / '.cache/integration/receipts' / (label + suffix)
    data = (D / filename).read_bytes()
    if target.exists():
        assert target.read_bytes() == data
    else:
        target.write_bytes(data)
status = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/ROOT_E2E_PATH_STATUS.json'
if status.exists():
    prior = status.read_bytes()
    state = json.loads(prior)
    state['si9_retained_layout_retirement'] = doc
    assert status.read_bytes() == prior
    status.write_text(json.dumps(state, indent=2) + '\n', encoding='utf-8')
assert not subprocess.check_output(['git', '-c', 'core.fsmonitor=false', 'diff', '--cached', '--name-only'], cwd=R).strip()
p = R / 'docs/HANDOFF.md'
before = p.read_bytes()
s = before.decode('utf-8')
stamp = datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
entry = f'ANSWER {stamp} TO CLAUDE/ROOT/UID/E11/RECON: ACTUAL {label} exit0/CLEAN source held8768; exact8 measured layout rows removed, original marker removed LAST, namespace census SHA77c4998a79bc794d96ed48cf152e4a6e54c00dacd8729f9e5a0c93494826539a fetched/verified, UNCHANGED original CLEAN returned ROOT-ROLE-NAMESPACE-REMOVED. Retained=[]/refusalnull; actual Root ACK b47d7131census+17666eedprogram used, no key/file-content reads, signals, chown or manual deletion. Canonical raw/RESULT/receipt plus ROOT_ACTUAL_8768_RETIREMENT_RESULT saved. Original d856 installed case stays INFRA/UNQUALIFIED, not retroactive PASS. This recorded layout no longer blocks .3 ordinary native capacity; max TWO jobs total across test/test2/test3 still, no third-job release. Claude next exact uncappedABSENT/cappedEACCES source cofactor -> frozen head/Root source review/current7artifact packet -> actual installed retry; realimage/mount/init/lifecycle/default/final acceptance OPEN. Root returns to measured PAPER connection/copy remedy and coherent PRIMARY source; no acceptedorder/durable/restart/recovery/full5/6 yet.\n'
s = s.replace('## Now (current entries only)\n', '## Now (current entries only)\n\n' + entry, 1)
lines = s.splitlines()
for i, line in enumerate(lines):
    if line.startswith('| P6 SI9 authenticated initialization and recovery |'):
        lines[i] = '| P6 SI9 authenticated initialization and recovery | Root native/release coordinator / Claude source+x86; PR166 DRAFT | ACTUAL8768 exact8 layout rows+marker+namespace retired, original CLEAN confirmed, source held; .3 blocker removed, max2 native jobs total. Old d856 installed case INFRA unchanged. Claude actual uncappedABSENT/cappedEACCES cofactor/frozen source packet next; real image/mount/init/default/final gates/review/merge/deploy/full5/6 OPEN. |'
s = '\n'.join(lines) + '\n'
assert p.read_bytes() == before
p.write_bytes(s.encode('utf-8'))
for args in (['add', '--', 'docs/HANDOFF.md'], ['commit', '-m', 'Record actual governed SI9 retained-layout retirement'], ['push', 'origin', 'main']):
    subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=R, check=True)
print('Actual governed retirement and original CLEAN confirmed; full phases remain open.')
