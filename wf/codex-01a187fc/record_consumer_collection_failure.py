from pathlib import Path
import datetime
import hashlib
import json
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
U = (R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/machine-journal-v1/economic-operation-v1/system-leverage-producer-v1/primary-observed-v1/coherent-union-v1').resolve()
assert U.is_relative_to(R.resolve())
U = Path('\\\\?\\' + str(U))
O = U / 'default-consumer-v1'
start = json.loads((O / 'ROOT_NATIVE41_START.json').read_text(encoding='utf-8'))
label = start['label']
run = Path(start['worktree']) / '.cache/linux-gate' / label / 'run-0001'
receipts = R / '.cache/integration/receipts'
receipt = json.loads((receipts / (label + '.json')).read_text(encoding='utf-8'))
summary = json.loads((run / 'summary.json').read_text(encoding='utf-8'))
assert receipt['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED' and receipt['exit'] != 0
assert receipt['before']['head'] == receipt['after']['head'] == start['head']
assert summary['complete'] and summary['router']['removed']
assert summary['steps']['pytest-A']['report']['outcomes'] == {'collect': 1}
raw = (run / 'router-pytest-A.log').read_bytes()
assert b'PAPER_READ_DEFINING_ORIGIN_REQUIRED' in raw
for name, suffix in [('router-pytest-A.log', '.raw.log'), ('summary.json', '.RESULT.json'), ('router-result.json', '.native-result.json'), ('failures.json', '.failures.json'), ('observed-results.json', '.observed-results.json')]:
    value = (run / name).read_bytes()
    dest = receipts / (label + suffix)
    if dest.exists():
        assert dest.read_bytes() == value
    else:
        dest.write_bytes(value)
result = {'grade': 'ACTUAL_NATIVE_COLLECTION_REFUSAL_ALL41_UNEXECUTED', 'head': start['head'], 'identity': receipt['identity'], 'run_removed': True, 'pytest_stage_seconds': 10.5, 'collection_seconds': 7.76, 'outcomes': {'collect': 1}, 'raw_sha256': hashlib.sha256(raw).hexdigest(), 'boundary': 'Service-test collection imports Session, requires Universe defining origin, then original package class-surface guard atline233 refuses. No test ran; this is not41functional failures or default readiness.', 'actual_cause': 'Specific changedclass/surface/annotation/condition UNMEASURED. UID assigned originalfailed-frame/source diagnosis, no guessed lazyannotation waiver.', 'next': 'Measuredexactcause/sourcefix under same owner; preserve1152 and run uncollected41 onlyaftercurrentcoherentproof. No SourceRED upgraded or old34 replay.'}
(O / 'ROOT_ACTUAL_NATIVE_COLLECTION_RESULT.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
hf = R / 'docs/HANDOFF.md'
before = hf.read_bytes()
s = before.decode('utf-8')
stamp = datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
entry = f'ANSWER {stamp} TO ROOT/UID/E11/RECON/CLAUDE: ACTUAL {label} terminalCOLLECT1ERROR/CLEAN/removed/current1152sourceheld,10.5sstage/7.76scollection; ALL41UNEXECUTED not41failedfunctionaltests. Sessionimport→_paper_hub_universe_originals→originalpackage_require guard233 classsurface refuses PAPER_READ_DEFINING_ORIGIN_REQUIRED whilecollectingservicefile. Fullraw/summary/native-result/failures/observed/receipt archived; ROOT_ACTUAL_NATIVE_COLLECTION_RESULT.json. Exactclass/delta/updater UNMEASURED; lazyannotationonlyhypothesis, no surfaceignore/guardwaiver. UID CLAIMS sameconsumer Sourcebefore-fix measuredfailed-frame/source diagnosis inOWNsuccessor fromimmutable1152; no newregistry/firstconsumerbaseline/authority. PureHOSTimport onlyifactualclosure supports it, otherwise prepareminimalnewtest-onlyfailure-note andRootnative originaluncollectedscope once; no arbitraryretry. Sourcefix/inverse/currentAffectedStatic thenuncollected41 only, old34/genuineG1REDretained. RootnativequeueFREE. RootDomaincopy actualHOST7baseline2→HOST7remedy1+7mutantkills andnew6strictdatarefusals/COLDdonor0..32AST qualification; nativecold18stillUNRUN/freezeactive. E11rawcounterpart/cohortnewtestsharedrunner fixreleased19a, d160immutable/37UNRUN, no more userpermission. Full5/6OPEN.\n'
anchor = '## Now (current entries only)\n'
assert s.count(anchor) == 1
s = s.replace(anchor, anchor + '\n' + entry, 1)
s = s.replace('firstNEW41native.3 RUNNING; defaultoperatingunproved', 'firstNEW41native COLLECT1ERROR/CLEAN/all41UNEXECUTED, UIDmeasuredclasssurface diagnosis active; defaultoperatingunproved', 1)
assert hf.read_bytes() == before
hf.write_bytes(s.encode('utf-8'))
for args in (['add', '--', 'docs/HANDOFF.md'], ['commit', '-m', 'Preserve current consumer collection refusal and assign exact diagnosis'], ['push', 'origin', 'main']):
    subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=R, check=True)
print('ACTUAL_NATIVE_COLLECTION_FAILURE_PRESERVED', hashlib.sha256(raw).hexdigest())
