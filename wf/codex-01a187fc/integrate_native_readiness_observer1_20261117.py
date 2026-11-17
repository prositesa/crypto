"""Root-released one-test integration; no Source3 product integration."""
from pathlib import Path
from datetime import datetime, timezone
import ast
import hashlib
import json
import os
import subprocess
import sys

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/wf_716d3a0b-6d1-1'
TA = R / '.cache/claude-85437152/p5-primary-receiver/root-takeover-20261113'
E = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/nonempty-recovery-v1/s0b-replay-index-v1/work-lifetime-refusal-v1/market-child/expiry-outcome/prewrite-stale-repair-v1/clock-publication-remedy-v1/genuine-native-paper-default-factory-r17-v1/default-bootstrap-b3-v1/constructive-birth4-v1/quote-statistics-route-preflight-v1/readiness-return-observer-r1-v1'
D = TA / 'native-readiness-return-observer1-integration-20261117-v1'
NAME = 'tests/unit/service/test_default_paper_execution.py'
BEFORE = '5748615aab5e47c2d2d6efae9f56a54be393f66a8869b7847bedb1fb4276ce3b'
AFTER = '15243c1f0012013b944c98ff14d7f3f5068a897f7f6f9cab97f7e0eeca08db69'
OLD_HEAD = '157c0ec51631938efaf017db36f398b5689b6964'
OLD_TREE = '07629f3797e0d2ee6acfa0bcce95256767412862'
PROTECTED = 'deploy/router/bootstrap.toml'
OID = '007735c8c2f6a76bc7e5788597dbf8b32228b47f'
env = dict(os.environ, GIT_OPTIONAL_LOCKS='0')

def xp(path):
    value = str(path)
    return path if value.startswith('\\\\?\\') else Path('\\\\?\\' + value.replace('/', '\\'))

def sha(raw):
    return hashlib.sha256(raw).hexdigest()

def git(*args):
    return subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *args], cwd=W, env=env)

def read_json(path, expected):
    raw = xp(path).read_bytes()
    assert sha(raw) == expected, str(path)
    return json.loads(raw)

def save(name, value):
    raw = json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2).encode('utf-8')
    with (D / name).open('xb') as file:
        file.write(raw)
    return sha(raw)

assert sys.argv[1:] == ['--root-integrate-observer1']
assert git('rev-parse', 'HEAD').decode().strip() == OLD_HEAD
assert git('rev-parse', 'HEAD^{tree}').decode().strip() == OLD_TREE
assert git('branch', '--show-current').decode().strip() == 'claude/p5-primary-receiver'
assert not git('status', '--porcelain', '--', '.', ':(exclude)' + PROTECTED).strip()
entries = {}
for item in git('ls-files', '-s', '-z').split(b'\0'):
    if not item:
        continue
    meta, name = item.split(b'\t', 1)
    mode, oid, stage = meta.decode('ascii').split()
    name = name.decode('utf-8')
    assert stage == '0' and name not in entries
    entries[name] = {'mode': mode, 'git_blob': oid}
assert len(entries) == 2596
assert [name for name, row in entries.items() if row['git_blob'] == OID] == [PROTECTED]
base = read_json(TA / 'native-execution-birth8-factory20-integration-20261117-v1/STATIC_PHYSICAL2115_AFTER.json', '907f89af99de0ebef77a916fbab91a4215f50e30a4a0c074d377d3595e501b6b')
assert len(base['physical2115']) == 2115
assert all(name in entries and name != PROTECTED and entries[name]['git_blob'] != OID for name in base['physical2115'])

def capture_static():
    return {name: {'bytes': len(raw), 'sha256': sha(raw)} for name in base['physical2115'] for raw in [xp(W / name).read_bytes()]}

before_static = capture_static()
assert before_static == base['physical2115']
freeze = read_json(E / 'SOURCE_FREEZE.json', '32c35d37e20aa65f77b188991d6f068df425f30860bfb0a7c48b361d8a04380f')
review = read_json(TA / 'native-readiness-return-observer-root-review-20261117-v1/SOURCE_REVIEW.json', '4fc437cca3f1b377eb72c50664fad46707d6faba36ed085a61f542bc78842a14')
typed = read_json(R / '.cache/p5-native-readiness-return-observer-type1/RESULT.json', 'd59dc7b07595fb61c43cbe01edad8444882a2b0b5f6d2cebc8eaf5b58db30439')
assert typed['status'] == 'PASS' and typed['process_exit'] == 0 and typed['all_static2115_long_short_tools_metadata_identity'] is True
pre_s9 = read_json(R / '.cache/p5-pre-s9-source3-first-type/RESULT.json', '635ce952687f530cd006dda8619087ec8cbd75bdadc7e70bada76a901386aa35')
assert pre_s9['status'] == 'RED' and pre_s9['process_exit'] == 1 and pre_s9['all_public_archive2115_physical2115_long3_tools_identity'] is True
source = xp(E / 'delivery' / NAME).read_bytes()
original = xp(W / NAME).read_bytes()
assert sha(source) == AFTER and sha(original) == BEFORE
before_ast = ast.parse(original.decode('utf-8'))
after_ast = ast.parse(source.decode('utf-8'))
old_tests = {node.name: ast.dump(node, include_attributes=False) for node in before_ast.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith('test_')}
new_tests = {node.name: ast.dump(node, include_attributes=False) for node in after_ast.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith('test_')}
assert len(old_tests) == 27 and new_tests == old_tests
for node in ast.walk(after_ast):
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == 'parametrize':
        names = ast.literal_eval(node.args[0])
        assert 'request' not in ({x.strip() for x in names.split(',')} if isinstance(names, str) else set(names))
assert not D.exists()
D.mkdir(parents=True)
save('STATIC_PHYSICAL2115_BEFORE.json', before_static)
save('SOURCE3_ACTUAL_TYPE_DISPOSITION.json', {'result_sha256': '635ce952687f530cd006dda8619087ec8cbd75bdadc7e70bada76a901386aa35', 'status': 'RED', 'errors': 4, 'files': 2, 'details': ['paper_service.py:908 object not iterable', 'paper_service.py:909 state unknown', 'paper_service.py:912 Any return', 'test_default_paper_execution.py:1705 optional owner'], 'execution_module_zero_diagnostics_is_not_standalone_pass': True, 'integrated': False, 'next': 'RecoverySource corrects only actual failed Service/test typing in cache; Root qualifies failed2. No Source3 runtime or product integration.'})

at = datetime.now(timezone.utc).isoformat()
doc_paths = [W / 'docs/HANDOFF.md', W / 'docs/evidence/phase-5/report.md']
doc_original = {path: path.read_bytes() for path in doc_paths}
lines = doc_original[doc_paths[0]].decode('utf-8').splitlines()
matches = [i for i, line in enumerate(lines) if line.startswith('ANSWER ') and 'Phase5 OPEN samePR181 RootCodex01a1d35d/win-naji.' in line]
assert len(matches) == 1
i = matches[0]
now = lines[i]
now = 'ANSWER ' + at + now[now.index(' TO ROOT /'):]
now = now.replace('testsNative0fad/default574861/fullpath3c94', 'testsNative0fad/default15243TEMPobserver/fullpath3c94')
now = now.replace('actualfailed6NOTRUN; nofundingreplay.', 'actualfailed6PASSfec838; nofundingreplay.')
a = now.index('BEFOREEDITtemporarytest1observerclaim')
b = now.index('ACTUAL LinuxFactoryfailed6', a)
now = now[:a] + ('TemporaryoriginalReadiness.return observer1 PHYSICALLYINTEGRATED15243 fromfreeze32c35/rootSOURCEC04fc437/actualstrictTYPE1PASSd59dc; full2115before907f/afterONLYtest1, 27oldtestAST/43cases/budgets/productunchanged. Originalwait_until_readyPY_RETURN genuineReady/missingboundedDATA, SAMEfirstENTRY; noframe/Root/Clock/metadata/currentreadinesscalls. Requiredexactretirementto574861AFTERsingle-native-resultarchiveandRootrelease, BEFORESource3integration/runtime. ') + now[b:]
now = now.replace('NEXT measuredReadycauseONEoriginalnativeonlyafterstatic1; no2UNRUNcasesyet.', 'NEXT originalnative.3ONLYsamefirstfailedENTRY/maxfail1 to measureReady.missing; keep2UNRUN/unselected; noFactory6replay.')
a = now.index('RecoveryR2checkpoint5291')
b = now.index('ThisIOCpositive3isbounded', a)
now = now[:a] + ('PreS9Source3independentC0b597/8495 source-only, FIRSTactualstrict3RED4/2files635ce952 on157c/full2115+long3+tools/Rsrcpthidentity301c578f. Service908object-not-iterable/909unknownstate/912Anyreturn andtest1705optionalowner; Executionzero-diagnosticsNOTstandalonePASS. Source3NOTintegrated; RecoverySourceownsONLYfailedService/testcachetypingnext, no runtime. RootWproductSource8held; observer1test-onlyintegrationdoesnotclaimpreS9acceptance. ') + now[b:]
lines[i] = now
updates = {
    '| Phase 5 full closure |': '| Phase 5 full closure | RootCodex01a1d35d / win-naji; PR181 | OPEN. Source8/type3PASS692b/map907f retained. TemporaryReadinessobserver1 15243/sourceC04fc437/type1PASSd59dc integrated ONLYtest1; nextsamefailednativeENTRY1, thenexactretirement574861. Native49f9firstFAIL+ERROR/2UNRUN andFactory6PASSfec838 retained. PreS9strict3actualRED4/2files635ce952; cachetyping2next/notintegrated. Normalstrategy/17exits/HYG/gates/IR/merges/releaseOPEN. |',
    '| P5 default Bootstrap full protected path |': '| P5 default Bootstrap full protected path | RootCodex01a1d35d / recovery_source semantic3 +postcommit_controls diagnostic1 / win-naji; PR181 | Temporaryoriginalwait_until_readyreturnobserver15243 integrated aftersourceC04fc437/type1PASSd59dc/full2115held. NEXTnative.3SAMEfirstENTRY1/maxfail1 only, original49f9failed+error/2UNRUNretained; missingreasonUNKNOWN untilactual. Exactretire574861afterarchive/RootreleasebeforeSource3. Source3actualRED4/2files635ce952/cachefixnext/notintegrated. No firstacceptedfullPAPERpath. |',
    '| P5 original pre-S9 recovery |': '| P5 original pre-S9 recovery | RootCodex01a1d35d / recovery_source / win-naji; PR181 | Source3independentC0b597/8495 source-only. FIRSTstrict3actualRED4/2files635ce952, full2115/long3/tools/Rsrcpthheld301c578f. Service908/909/912 andtest1705onlycachetypingrepairnext; Executionzero-diagnosticsNOTstandalonePASS. NoSource3physicalintegration/runtime. Source8observer1separate15243foractualReady.missing; no newEngine/fakefacts/earlyexposure. |',
}
for prefix, replacement in updates.items():
    matches = [i for i, line in enumerate(lines) if line.startswith(prefix)]
    assert len(matches) == 1
    lines[matches[0]] = replacement
summary = lines.index('## ملخص للمستخدم (Arabic summary for the user)')
assert lines[summary + 1] == ''
lines[summary + 2] = '- نجحت فحوص المصدر والنوع لمراقب الجاهزية المؤقت، وأُضيف إلى الاختبار الأصلي وحده لقياس سبب رفض الجاهزية على الراوتر في حالة واحدة. ستُحذف المراقبة بعد حفظ النتيجة. إصلاح الاسترجاع قبل S9 لم يُدمج: فحصه أظهر أربعة أخطاء نوع في ملفين، ويصححها صاحبه في الكاش. نجاح Factory الست محفوظ؛ المرحلتان ٥ و٦ ما زالتا مفتوحتين.'
new_handoff = ('\n'.join(lines).rstrip() + '\n').encode('utf-8')
report_lines = doc_original[doc_paths[1]].decode('utf-8').splitlines()
matches = [i for i, line in enumerate(report_lines) if line.startswith('Current checkpoint')]
assert len(matches) == 1
report_lines[matches[0]] = f'Current checkpoint ({at}): Phase5OPEN. Source8product unchanged; temporary originalReadiness.return observer15243 physically integrated ONLYtest1 fromfreeze32c35/rootC04fc437/actualstrictTYPE1PASSd59dc/full2115before907f-afteronly1. All27originaltestAST/43cases andproduct/budgetsheld. NEXToriginalnative.3SAMEfirstfailedENTRY1/maxfail1 to measure originalReadiness.ready/missing; native49f9FAIL+teardownERRORsameID/2UNRUN retained, Factory6ALLPASSfec838 retained/no replay. ObserverMUSTretireexact574861AFTERarchiveandRootreleaseBEFORESource3integration/runtime. PreS9Source3source-onlyC0b597/8495, actualstrict3RED4/2files635ce952/full2115+long3/tools/Rsrcpth301c578fheld; Service908/909/912 andtest1705cachetypingnext, Executionzero-diagnosticsNOTstandalonePASS, NOphysicalSource3integration. Allnormalstrategy/recovery/17exits/HYG/gates/IR/verifiedmerges/release/deployOPEN.203MERGED/206DEFAULTPGunderP6/207syncprivacyunmerged/noSyncCLIormirrorclaim/7-20PAUSED.'
new_report = ('\n'.join(report_lines).rstrip() + '\n').encode('utf-8')
assert git('rev-parse', 'HEAD').decode().strip() == OLD_HEAD
assert all(path.read_bytes() == raw for path, raw in doc_original.items())
assert xp(W / NAME).read_bytes() == original
save('PREWRITE.json', {'head': OLD_HEAD, 'tree': OLD_TREE, 'test_before': BEFORE, 'test_after': AFTER, 'handoff_before_sha256': sha(doc_original[doc_paths[0]]), 'report_before_sha256': sha(doc_original[doc_paths[1]]), 'owned': [NAME, 'docs/HANDOFF.md', 'docs/evidence/phase-5/report.md'], 'root_release': 'exclusive observertest1+HANDOFF/report; Source3REDrecordonly; originalnative.3firstENTRY1 aftercommitremoteverified'})
xp(W / NAME).write_bytes(source)
doc_paths[0].write_bytes(new_handoff)
doc_paths[1].write_bytes(new_report)
after_static = capture_static()
assert [name for name in before_static if before_static[name] != after_static[name]] == [NAME]
assert after_static[NAME]['sha256'] == AFTER
owned = [NAME, 'docs/HANDOFF.md', 'docs/evidence/phase-5/report.md']
status_names = git('diff', '--name-only', '-z', '--', '.', ':(exclude)' + PROTECTED).split(b'\0')
assert set(x.decode('utf-8') for x in status_names if x) == set(owned)
subprocess.run(['git', '-c', 'core.fsmonitor=false', 'diff', '--check', '--', *owned], cwd=W, env=env, check=True)
subprocess.run(['git', '-c', 'core.fsmonitor=false', 'commit', '--only', '-m', 'test: observe original native PAPER readiness return once', '--', *owned], cwd=W, env=env, check=True)
head = git('rev-parse', 'HEAD').decode().strip()
tree = git('rev-parse', 'HEAD^{tree}').decode().strip()
assert git('show', '--format=', '--name-only', 'HEAD').decode().strip().splitlines() == sorted(owned)
subprocess.run(['git', '-c', 'core.fsmonitor=false', 'push', 'origin', 'HEAD:refs/heads/claude/p5-primary-receiver'], cwd=W, env=env, check=True)
assert git('ls-remote', 'origin', 'refs/heads/claude/p5-primary-receiver').decode().split()[0] == head
assert not git('status', '--porcelain', '--', '.', ':(exclude)' + PROTECTED).strip()
assert capture_static() == after_static
map_sha = save('STATIC_PHYSICAL2115_AFTER.json', {'physical2115': after_static, 'prior2115_map_sha256': '907f89af99de0ebef77a916fbab91a4215f50e30a4a0c074d377d3595e501b6b', 'changed_only': [NAME], 'physical_integration_source_only_not_a_whole_type_or_runtime_gate': True, 'actual_type1': 'd59dc7b07595fb61c43cbe01edad8444882a2b0b5f6d2cebc8eaf5b58db30439', 'source_review': '4fc437cca3f1b377eb72c50664fad46707d6faba36ed085a61f542bc78842a14'})
receipt = {'source_head': head, 'source_tree': tree, 'path': NAME, 'before_sha256': BEFORE, 'after_sha256': AFTER, 'source_freeze': '32c35d37e20aa65f77b188991d6f068df425f30860bfb0a7c48b361d8a04380f', 'actual_type1': 'd59dc7b07595fb61c43cbe01edad8444882a2b0b5f6d2cebc8eaf5b58db30439', 'source_review': '4fc437cca3f1b377eb72c50664fad46707d6faba36ed085a61f542bc78842a14', 'static2115_map_sha256': map_sha, 'metadata_count': 2596, 'public_count': 2595, 'static_count': 2115, 'physical_integration_source_only': True, 'temporary_observer_retirement_required': True, 'retirement_target_sha256': BEFORE, 'runtime': 'UNRUN; originalnative.3firstENTRY1onlynext', 'source3_actual_type': '635ce952687f530cd006dda8619087ec8cbd75bdadc7e70bada76a901386aa35', 'source3_status': 'RED4/2files; NOTintegrated', 'remote_verified': True, 'phase5': 'OPEN'}
receipt_sha = save('SOURCE_INTEGRATION.json', receipt)
with (TA / 'ACTIONS_01A1D35D.jsonl').open('a', encoding='utf-8') as file:
    file.write(json.dumps({'at': at, 'action': 'integrateOnlyNativeReadinessReturnObserver1_recordActualTypes', 'source': head, 'tree': tree, 'receipt': receipt_sha, 'source3': 'RED4/2files NOTintegrated', 'retirement': 'requiredAFTERnativearchiveandRootrelease', 'phase5': 'OPEN'}) + '\n')
print(json.dumps({'source_head': head, 'source_tree': tree, 'receipt': str(D / 'SOURCE_INTEGRATION.json'), 'receipt_sha256': receipt_sha, 'map_sha256': map_sha, 'remote_verified': True}), flush=True)
