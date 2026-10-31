from pathlib import Path
import ast
import hashlib
import json
import subprocess

ROOT = Path('C:/Users/NSDAA/CRYPTO')
WORK = ROOT / '.claude/worktrees/wf_9d669769-6a3-9'
SOURCE5 = ROOT / '.cache/p6-full-closure/account-custody-v1/clock-probe-root-first/ephemeral-observer-production-preflight-v1/source5'
BASE = SOURCE5 / 'actual-clock-relay-native-v1'
STAGE = BASE / 'stage-receipt-v2'
REPAIR = STAGE / 'read-binding-repair-v1'
SOURCE = 'tests/unit/deploy/test_brain_clock_daemon_relay.py'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def git(*args):
    return subprocess.check_output(['git', *args], cwd=WORK, encoding='utf-8').strip()


def definitions(tree):
    return {n.name: n for n in tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))}


def dump(node):
    return ast.dump(node, include_attributes=False)


assert git('rev-parse', 'HEAD') == '7a9935d99788310ea1625830bb2f75936e093813'
assert git('status', '--porcelain') == 'M ' + SOURCE
assert not git('diff', '--cached', '--name-only')
assert sha(WORK / SOURCE) == 'bda59945e56725e85b42dd09e1e043b966b29aeed538bb38ac23af9e91669644'
assert sha(REPAIR / 'READY.json') == '7d660904a8bace8a7114baabaa7478f3c379c0a9b587985200750eddd6ae0c84'
review = REPAIR / 'independent-read-binding-source-review.json'
assert sha(review) == '94126a9cc6b30c7558ece086b714a30c9603d02dd5d8f405c28a02eb9bb646cb'
claim = json.loads((BASE / 'CLAIM.json').read_text(encoding='utf-8'))
for name, pin in claim['all_production_and_oldtests_readonly'].items():
    assert sha(WORK / name) == pin, name
before = definitions(ast.parse((STAGE / 'before-source.py').read_text(encoding='utf-8')))
after = definitions(ast.parse((WORK / SOURCE).read_text(encoding='utf-8')))
assert set(after) - set(before) == {'_full_stamp', '_absent', '_closed_descriptor', '_held_hash', '_StageFile', '_StageDirectory'}
assert set(before) - set(after) == set()
assert {name for name in before if dump(before[name]) != dump(after[name])} == {'_Fixture'}
old_methods = definitions(before['_Fixture'])
new_methods = definitions(after['_Fixture'])
assert old_methods.keys() == new_methods.keys()
assert {name for name in old_methods if dump(old_methods[name]) != dump(new_methods[name])} == {'__init__', '_directory', '_file', 'start', '_remove_owned', 'close'}
for name in ('_native_clock_daemon_relay_control', '_native_worker_birth_gap_control', '_Trace', '_worker_fence'):
    assert dump(before[name]) == dump(after[name])
result_path = SOURCE5 / 'IR19-shape-repair/native-first-ARM9/official-first/result.json'
result = json.loads(result_path.read_text(encoding='utf-8'))
assert result['qualified'] is False and result['exit'] == 3
assert result['source_after_held'] is True
assert result['state'] == 'RED_OR_UNQUALIFIED_NATIVE_COMPONENT'
assert result['log_sha256'] == '882afe64aba2e7346b66594e9560b927d3b51dacc1418841f09e547ec9fe2ed8'
assert 'LINUX-GATE-ROUTER-BUSY' in result_path.with_name('raw.log').read_text(encoding='utf-8')
adoption = REPAIR / 'ROOT-source-adoption-and-native-debt.json'
assert not adoption.exists()
adoption.write_text(json.dumps({
    'state': 'ROOT_SOURCE_ADOPTION_ONLY_NATIVE_WRAPPER_UNBOUND',
    'source_sha256': sha(WORK / SOURCE), 'claim': 'e77f7329145d178e2d57a575a4daddee3b7ffe26bca7649bf1e73308007b08be',
    'READY_sha256': sha(REPAIR / 'READY.json'), 'source_review_sha256': sha(review),
    'all_original_controls_trace_reaper_otherdefs_AST_held': True,
    'changed_fixture_methods': ['__init__', '_directory', '_file', 'start', '_remove_owned', 'close'],
    'source_receipt': 'Sixactualfile/sevendirectory custody+nativefull9/heldFD/readhashbeforeafterunlink/FDclosed/fixedpathabsence; _held_hash actualfstat boundtoexpectedfull9 beforeandaftereachread atall3calls. No complete=True authority inference.',
    'preserved': 'Originale091 missingstagefacts andfirst0c94 readbindinggap/READY6ad remain unqualifiednativeUNRUN, no retroactiveGREEN. Source-only94126/reportd7bc doesnotqualify mutableunboundV5wrapper/native/Rootfactory/P0.',
    'IR19_first_ARM': {'result_sha256': sha(result_path), 'raw_sha256': result['log_sha256'], 'exit': 3,
        'state': 'INFRASTRUCTURE_BUSY_NO_PYTEST_EXECUTION_NO_TARGET_ACCEPTANCE',
        'source': '7a9935d99788310ea1625830bb2f75936e093813', 'tracked': 2031,
        'zip': '436d70ef74954f156e2a3fc0796f2f286a829d4e7de68c74cfa7626add8d95a6',
        'before_after_source_held': True, 'held_by': 'stack-p5-arm-6a9bacc33-20261031T060610Z pid8529/pgid8526/start64723145',
        'next': 'Do not touch target lock/run. Coordinate existing Phase5 owner window in HANDOFF; onlyretry exact9 after actual release. No oldx86/native83/38/3 replay.'},
    'sync27627': 'exit0/startmain6bd5/wip6/backups230/stateup29/down0/conflicts0/skipped32516/ChangedWhileReading1/case2/symlink1; refused18444localdeletions. Routerreachable/drift5readonly, cachemirrorinventoryINCOMPLETE; no lockbreak/deletionoverride/deploy.',
    'open': 'StrictV5unboundcachewrapper authoractive, thenRootfrozenbinding/review/actualpositive+causalcontrols. SourceSIZE/finalsplit/manualclassifier/SI925/fullgates/wholephase/release/deployOPEN.'
}, indent=2) + '\n', encoding='utf-8')
path = WORK / 'docs/HANDOFF.md'
original = path.read_bytes()
lines = original.decode('utf-8').splitlines()
prefix = '- **P6 integrated startup CURRENT CLAIM'
at = [i for i, line in enumerate(lines) if line.startswith(prefix)]
assert len(at) == 1
line = lines[at[0]]
old = 'Actualsixfiles+dircustody/heldFDhashbeforeafterunlink/nativecleanup receipts required, exactmodes/limits unchanged; statics/READY/sameintegratedreview thenROOTnative.'
assert old in line
line = line.replace(old, 'THIScommit stagewitnesssourcebda59945 adoptedREADY7d660904/review94126a9c/reportd7bc sourceCLOSED0: actualsixfiles/sevendirs nativefull9/heldFD/hashbeforeafterunlink/nlink0/closure/absence, exactmodes/limits held. Firststage0c94/READY6ad readbindinggap383ece retainedUNQUALIFIED/nativeUNRUN; correctedclosedhash expectedfull9 beforeANDafter atcapture/preunlink/postunlink, alloriginalcontrols/trace/product/reaper AST+ninepinsheld. StrictV5cachewrapper stillunboundauthorACTIVE; Rootbinding/sourcefreeze/review/actualfirstcontrols remainOPEN. No productionIR/nativePASS fromthissourceproof.')
old = 'SourceGitfreeze/cleanvalidation/strictreport9+cleanup required, unrununtilactualreceipt.'
assert old in line
line = line.replace(old, 'Firstactualdispatch7a99/2031/ZIP436d withallbeforeaftersourceheld STOPPEDinfraBUSY exit3 result' + sha(result_path)[:12] + '/raw882afe64: Phase5stack-p5-arm-6a9bacc33-20261031T060610Z pid8529/pgid8526 ownsrunnerlock. NOpytestcases executed/noARM9 acceptance; preservefirstrefusal/targetlock/owner/window, retryonlyafteractualrelease. No replayx86nine/83/38/3.')
start = line.index('Manualsync91552 exit0')
end = line.index('No Kimi messages/schedules', start)
line = line[:start] + 'Manualsync27627 exit0/startmain6bd5/wip6/backups230/stateup29/down0/conflicts0/skipped32516/ChangedWhileReading1/case2/symlink1/refused18444deletions; routerreachable/drift5readonly/cachemirrorinventoryINCOMPLETE, no deletionoverride/lockbreak/deploy. ' + line[end:]
lines[at[0]] = line
prefix = '| P6 CLOCK ephemeral observer lifetime |'
at = [i for i, line in enumerate(lines) if line.startswith(prefix)]
assert len(at) == 1
row = lines[at[0]]
old = 'narrownewteststage-receipt-v2 claime77f7329145d BEFOREedit, authorACTIVE; originalcontrols/prodheld/nativeUNRUN.'
assert old in row
row = row.replace(old, 'narrowstageclaim e77 nowSOURCEbda/READY7d66/sourcepeer9412CLOSED0, first0c94 readbindinggap preserved/repaired; controls/prodheld/nativeUNRUN. StrictV5unboundwrapperauthorACTIVE.')
old = 'FirsttargetIR19ARM9 framingdebt claimed08a9a26d4c29/ROOTofficialrunner pending; no Root/CLIUID claim.'
assert old in row
row = row.replace(old, 'FirstIR19ARM9 actualofficialdispatch infraBUSY exit3/' + sha(result_path)[:12] + '/raw882a, Phase5stacklockownerheld/no testsrun; retryafteractualrelease/no Root orCLIUID claim.')
lines[at[0]] = row
assert path.read_bytes() == original
path.write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
for args in (['add', '--', SOURCE, 'docs/HANDOFF.md'], ['commit', '-m', 'test(p6): bind native staging evidence to held file identities'], ['push', 'origin', 'claude/p6-attestd-runkinds']):
    subprocess.run(['git', *args], cwd=WORK, check=True)
print(json.dumps({'head': git('rev-parse', 'HEAD'), 'adoption_sha256': sha(adoption), 'IR19_busy_result_sha256': sha(result_path)}))
