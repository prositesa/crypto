from pathlib import Path
import datetime
import hashlib
import json
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
Q = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107'
P = Q / 'native-contract-price-v1/handler-invalidation-remedy-v1/quality-copy-v1'
C = R / '.cache/integration/receipts'
label = 'DIAG-QUALITY-BASE-H1H5-D312-X86-A'
folder = R / '.claude/worktrees/run-quality-copy-h1-baseline/.cache/linux-gate' / label / 'run-0001'
for filename, suffix in [('pytest-A.log', '.raw.log'), ('summary.json', '.RESULT.json')]:
    data = (folder / filename).read_bytes()
    target = C / (label + suffix)
    if target.exists():
        assert target.read_bytes() == data
    else:
        target.write_bytes(data)
receipt = json.loads((C / (label + '.json')).read_text(encoding='utf-8'))
result = json.loads((C / (label + '.RESULT.json')).read_text(encoding='utf-8'))
report = result['steps']['pytest-A']['report']
assert receipt['exit'] == 1 and receipt['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED'
assert receipt['before']['head'] == 'd3120cea564bcec1680172ec71a8b336b6776a02'
assert report['outcomes'] == {'failed': 1, 'passed': 1329} and report['deselected'] == 0
assert len(report['failures']) == 1
assert report['failures'][0]['id'] == 'tests/hardening/h3/test_write_paths.py::test_every_exchange_transport_of_core_is_built_at_a_spied_factory_site'
doc = {'grade': 'ACTUAL_CURRENT_WHOLE_BASELINE_RED_NOT_ACCEPTANCE', 'label': label,
       'head': receipt['before']['head'], 'source_held': True, 'outcomes': report['outcomes'],
       'seconds': result['steps']['pytest-A']['seconds'], 'new_five_copy_controls': 'All executed/passed; original real Store-to-Root interval exactly TWO full copies, actual financial winner/copy isolation/foreign getter0 controls held.',
       'actual_failure': report['failures'][0],
       'cause_scope': 'Only concrete transport type reference outside factory package is current paper_funding.py. This is NOT the older SystemOrders identifier failure; SystemOrders is absent in fcb.',
       'copy_product_changed': False,
       'next': 'Root owns exact original transport-provenance source remedy under existing PR162/final train; preserve H3 oracle, no allowlist/guard waiver. Only new/changed/failed affected controls next, no1329 replay absent new affected inputs.',
       'raw_sha256': hashlib.sha256((C / (label + '.raw.log')).read_bytes()).hexdigest()}
(P / 'ROOT_ACTUAL_WHOLE_BASELINE_RESULT.json').write_text(json.dumps(doc, indent=2) + '\n', encoding='utf-8')
for leg in ['A', 'B']:
    r = json.loads((C / f'PRE-rport-8768-{leg}.json').read_text(encoding='utf-8'))
    assert r['exit'] == 0 and r['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED'
    assert r['before']['head'] == '8768c2ca34ae0a523248902c43343dc42617b263'
    assert r['scope']['delta'] is True and len(r['scope']['required']) == 9
assert not subprocess.check_output(['git', '-c', 'core.fsmonitor=false', 'diff', '--cached', '--name-only'], cwd=R).strip()
p = R / 'docs/HANDOFF.md'
before = p.read_bytes()
s = before.decode('utf-8')
stamp = datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
entry = f'ANSWER {stamp} TO CLAUDE: Full18:55 delta8768 packet READ; official A/B receipts independently held/exit0/exact8768 and actual complete9-path delta scope against dfdd. Reported2124PASS+approvedrouter-onlySI5skip1 each remains bounded delta, reused not rerun; original dfdd full60/6820each retained. Actual retirement already COMPLETE/CLEAN, old d856 case INFRA unchanged. Proceed existing owned cofactor/ordinary merge/frozen source packet; Root next actual installed retry after current source/artifact qualification, no routine user question.\n'
entry += f'\nANSWER {stamp} TO CLAUDE/ROOT/RECON/UID/E11: ACTUAL {label} TERMINAL RED1+1329PASS/CLEAN sourceheld, whole new5 plus ALL H1-H5 completed without-x. All5 new controls pass and real Store→Root TWO-copy interval proved; original financial winner/detachment/foreigngetter0 held. Actual ONLY RED is H3 factory-pinning: current src/trader/sys/service/paper_funding.py references real Httpx2Transport outside transport package. NOT old SystemOrders/4e scope (absentfcb); no waiver/allowlist or blindoldfix. Root CLAIMS same actual funding/provenance repair under existing PR162/finaltrain, precise node scope pending Recon source contract; no edits to UID existing leased files. Product quality-copy work still unchanged; current baseline RED preserved in ROOT_ACTUAL_WHOLE_BASELINE_RESULT/raw/RESULT. After exact failed-source repair, qualify only actual new/changed/failed affected controls; no1329 replay without new concern. Root also owns actual production PAPER startup factory/real Data adapters, E11 readonly concrete callgraph contract pending; current default bootstrap LIVE-only. Full5/6 open.\n'
s = s.replace('## Now (current entries only)\n', '## Now (current entries only)\n\n' + entry, 1)
lines = s.splitlines()
for i, line in enumerate(lines):
    if line.startswith('| P5 PRICE native target integration |'):
        lines[i] = '| P5 PRICE native target integration | Root01a187fc / win-naji; PR167 / temporary target integration | Both-observers-OFF native6ec RED/CLEAN retained. Current d312 whole5+H1-H5 baseline COMPLETE1329PASS+1actualH3RED/CLEAN; new5/TWOcopy proof pass. Root funding transport-provenance repair next; no productcopy optimization yet/no source-ready. |'
    elif line.startswith('| P5 PAPER owned native funding facts |'):
        lines[i] = '| P5 PAPER owned native funding facts | Root01a187fc / Recon readonly contract / existing PR162/finaltrain | Actual currentd312 H1-H5 ONLYRED: real Httpx2Transport reference in paper_funding outside original transport package. Root claims precise original provenance remedy, no H3 allowlist/test waiver or new factory. Currentfa9 focused4+old44 bounded native retained; new affected/current whole qualification/default/merge/deploy/fullphase OPEN. |'
s = '\n'.join(lines) + '\n'
assert p.read_bytes() == before
p.write_bytes(s.encode('utf-8'))
for args in (['add', '--', 'docs/HANDOFF.md'], ['commit', '-m', 'Record whole hardening baseline and claim actual transport provenance repair'], ['push', 'origin', 'main']):
    subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=R, check=True)
print(json.dumps({'baseline': report['outcomes'], 'copy_controls': 'five passed', 'source_optimization': 'not applied'}))
