"""Root-released exact observer retirement and measured-result handoff."""
from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import os
import subprocess
import sys

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/wf_716d3a0b-6d1-1'
TA = R / '.cache/claude-85437152/p5-primary-receiver/root-takeover-20261113'
E = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/nonempty-recovery-v1/s0b-replay-index-v1/work-lifetime-refusal-v1/market-child/expiry-outcome/prewrite-stale-repair-v1/clock-publication-remedy-v1/genuine-native-paper-default-factory-r17-v1/default-bootstrap-b3-v1/constructive-birth4-v1/quote-statistics-route-preflight-v1/readiness-return-observer-r1-v1'
D = TA / 'native-readiness-return-observer1-retirement-20261117-v1'
NAME = 'tests/unit/service/test_default_paper_execution.py'
ORIGINAL = '5748615aab5e47c2d2d6efae9f56a54be393f66a8869b7847bedb1fb4276ce3b'
OBSERVER = '15243c1f0012013b944c98ff14d7f3f5068a897f7f6f9cab97f7e0eeca08db69'
HEAD = '971fa35dd6e08717e0c4b7d69b3afb4594fc0fb2'
TREE = 'c39f1e08ce79307fcc78cdbdc8a662115a966409'
PROTECTED = 'deploy/router/bootstrap.toml'
OID = '007735c8c2f6a76bc7e5788597dbf8b32228b47f'
CANONICAL = '26e25763635393fbf231bfbbd94b194acb3bc5be'
env = dict(os.environ, GIT_OPTIONAL_LOCKS='0')

def xp(path):
    value = str(path)
    return path if value.startswith('\\\\?\\') else Path('\\\\?\\' + value.replace('/', '\\'))

def sha(raw):
    return hashlib.sha256(raw).hexdigest()

def git(*args):
    return subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *args], cwd=W, env=env)

def check_json(path, expected):
    raw = xp(path).read_bytes()
    assert sha(raw) == expected, str(path)
    return json.loads(raw)

def save(name, value):
    raw = json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2).encode('utf-8')
    with (D / name).open('xb') as file:
        file.write(raw)
    return sha(raw)

assert sys.argv[1:] == ['--root-retire-observer1']
assert git('rev-parse', 'HEAD').decode().strip() == HEAD
assert git('rev-parse', 'HEAD^{tree}').decode().strip() == TREE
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
canonical_entries = {}
for item in git('ls-tree', '-r', '-z', CANONICAL).split(b'\0'):
    if not item:
        continue
    meta, name = item.split(b'\t', 1)
    mode, kind, oid = meta.decode('ascii').split()
    assert kind == 'blob' and mode in ('100644', '100755')
    canonical_entries[name.decode('utf-8')] = oid
assert not [name for name, oid in canonical_entries.items() if oid == OID and name != PROTECTED]
assert canonical_entries['docs/HANDOFF.md'] != OID
canonical_doc = git('show', CANONICAL + ':docs/HANDOFF.md')
assert sha(canonical_doc) == '3201ff151678f2a64a7cf7b0c49f837bdcb9e2bd884bf63b647439c5c2902e1b'
assert 'عند بقاء ٢٪' in canonical_doc.decode('utf-8')
base = check_json(TA / 'native-execution-birth8-factory20-integration-20261117-v1/STATIC_PHYSICAL2115_AFTER.json', '907f89af99de0ebef77a916fbab91a4215f50e30a4a0c074d377d3595e501b6b')
observed = check_json(TA / 'native-readiness-return-observer1-integration-20261117-v1/STATIC_PHYSICAL2115_AFTER.json', '674e52cef1bb270e856ce148950c75439c3ca4ae3e41564e402de6c7e4d96e27')
assert len(base['physical2115']) == len(observed['physical2115']) == 2115
assert all(name in entries and name != PROTECTED and entries[name]['git_blob'] != OID for name in base['physical2115'])

def capture():
    return {name: {'bytes': len(raw), 'sha256': sha(raw)} for name in base['physical2115'] for raw in [xp(W / name).read_bytes()]}

before = capture()
assert before == observed['physical2115']
actual = check_json(R / '.cache/p5-native-readiness-return-one/DIAG-P5-NATIVE-READINESS-RETURN-ONE-A/ROOT_ACTUAL_RESULT.json', '5f93df728d89083791464040863dc425b081b461c64461e0f26eda7aa8592171')
assert actual['source2596meta2595RAWexact'] and actual['cleanup_proven'] and actual['original_cleanup_removed']
assert actual['outcomes'] == {'error': 1, 'failed': 1}
assert actual['readiness_parse_errors'] == [] and actual['readiness_extra_markers'] == 0
packets = actual['readiness_packets']
expected = [['READINESS', False, ['listing:USD_M', 'listing:COIN_M', 'mark_heartbeat']]]
assert len(packets) == 2 and all(p['seen'] == 1 and p['overflow'] == 0 and p['rows'] == expected for p in packets)
restored = xp(E / 'integration-native-one-preparation-v1/ORIGINAL_AFTER_RETIRE.py').read_bytes()
assert sha(restored) == ORIGINAL and sha(xp(W / NAME).read_bytes()) == OBSERVER
assert not D.exists()
D.mkdir(parents=True)
save('PREPARATION_REFUSAL_PROVENANCE.json', {'action': 'canonical docs read preflight', 'original_script': 'read_latest_canonical_handoff_retirement_R1_refused_20261117.py', 'refusal': 'strict assumption exactly one protected NAME/OID was false for canonical main26e; actual metadata2487 has no protectedNAME and no OID aliases; no content read before refusal', 'bounded_correction': 'allow absence, reject every noncanonical OID alias, then read ONLY docs/HANDOFF.md', 'canonical_commit': CANONICAL, 'canonical_doc_sha256': sha(canonical_doc), 'protected_content': 'NEVER_READ_STAT_OR_HASHED'})
save('STATIC_PHYSICAL2115_BEFORE.json', before)
at = datetime.now(timezone.utc).isoformat()
paths = [W / 'docs/HANDOFF.md', W / 'docs/evidence/phase-5/report.md']
old_docs = {path: path.read_bytes() for path in paths}
lines = old_docs[paths[0]].decode('utf-8').splitlines()
indices = [i for i, line in enumerate(lines) if line.startswith('ANSWER ') and 'Phase5 OPEN samePR181 RootCodex01a1d35d/win-naji.' in line]
assert len(indices) == 1
i = indices[0]
now = lines[i]
now = 'ANSWER ' + at + now[now.index(' TO ROOT /'):]
now = now.replace('testsNative0fad/default15243TEMPobserver/fullpath3c94', 'testsNative0fad/default574861RESTORED/fullpath3c94')
a = now.index('TemporaryoriginalReadiness.return observer1 PHYSICALLYINTEGRATED15243')
b = now.index('ACTUAL LinuxFactoryfailed6', a)
now = now[:a] + ('ACTUALnativeReadyreturnONE5f93df72 on971fa: failed1+teardownerror1SAMEID/0PASS,105.6s,aarch643.14.8,originalcleanupremovedtrue,full2596metadata2595RAWheld. Exactoriginalreturnseen1/overflow0/readyFalse/missing=(listing:USD_M,listing:COIN_M,mark_heartbeat); full-loglines501/663areduplicatedpytestcaptureofSAMEone-returnpacket, not2samples. OthercategoriesnotlistedisNOTblanketproofPASS; WHYthose3missingstillUNKNOWN, no guard/deadlinechange. Temporaryobserver15243NOWRETIREDtoBYTEEXACT574861, full2115againEQUALS907f; all27oldtestAST/43cases/productheld. Fullobserver/type1d59/native5f93/cacheproofsretained. ') + now[b:]
now = now.replace('NEXT originalnative.3ONLYsamefirstfailedENTRY/maxfail1 to measureReady.missing; keep2UNRUN/unselected; noFactory6replay.', 'NEXT Rootcausalplanforactualmissing3; no furthernativeuntilauthorized, keep2UNRUN/unselected andnoFactory6replay.')
now = now.replace('RecoverySourceownsONLYfailedService/testcachetypingnext, no runtime.', 'RecoverySourceONLYfailedService/testcachetyping2f5bdea60ready/Rootreviewpending, no runtime.')
now = now.replace('RootWproductSource8held; observer1test-onlyintegrationdoesnotclaimpreS9acceptance.', 'RootWproductSource8held; observerretiredBEFORESource3integration/runtime, no preS9acceptance.')
now = now.replace('NextownercontinuesONEReadyreturnmeasurement andpreS9sourcequalification,', 'Nextownercontinuesactualmissing3causalplanandpreS9failed2typequalification,')
lines[i] = now
ack = (f'ACK {at} TO CLAUDE85437152 FROM RootCodex01a1d35d / postcommit_controls: canonical HANDOFF26e25763635393fbf231bfbbd94b194acb3bc5be decision read after complete NAME/OID metadata check (no007735aliases). At remainingweekly2percent/used98percent, stopallworkandgiveClaudeONEcompleteas-isHANDOFFwithstates/evidence/owners/nextsteps; no prewrittenhandoverplan orcontinuingjobs. CurrentRoot-reportedget_usage_limits86percentused/14percentremaining(10080minwindow) doesNOTmeetthatcondition: no claimsreleased/thresholdactivatednow. ExistingclaimownersandPhase5priorityremain. NormalSyncUNSAFE207notmerged; cache/shared-memorymirrorPENDING, no inventedLOCK_HELD orsyncsuccess.')
lines.insert(i + 1, ack)
updates = {
    '| Phase 5 full closure |': '| Phase 5 full closure | RootCodex01a1d35d / win-naji; PR181 | OPEN. TemporaryobserverRETIREDexact574861/full2115==907f afternativeONE5f93failed+errorSAMEID/CLEAN. Actualseen1overflow0readyFalse/missingUSD_Mlisting+COIN_Mlisting+markheartbeat; WHYunknown/no guardchange. Source8held/Factory6PASSfec/no replay/2originalUNRUN. Source3RED4/2files635ce952, failed2cachef5bdea60Rootreviewpending. Remainingnormalstrategy/17exits/HYG/gates/IR/merge/releaseOPEN. |',
    '| P5 default Bootstrap full protected path |': '| P5 default Bootstrap full protected path | RootCodex01a1d35d / recovery_source semantic3 +postcommit_controls measuredreturn/retirement / win-naji; PR181 | NativeONE5f93actualsameENTRYfailed+error/CLEAN: seen1overflow0readyFalse; missinglistingUSD_M+COIN_M+markheartbeat. Duplicate2loglinesSAMEreturn, causeWHYunknown; no2UNRUN/Factory6replay. Observerretired15243→EXACT574861/full2115back907fBEFORESource3integration. Source3failed2typecachef5bdea60pendingRootreview; no firstacceptedfullPAPERpath. |',
    '| P5 original pre-S9 recovery |': '| P5 original pre-S9 recovery | RootCodex01a1d35d / recovery_source / win-naji; PR181 | Source3C0b597/8495source-only, actualstrict3RED4/2files635ce952/full2115held. FailedService/testtyping2cachef5bdea60readyRootreviewpending; Executionzero-diagnosticsNOTstandalonePASS. NoSource3integration/runtime. OriginalSource8test574861restoredafteractualnativeReadyreturn5f93. No newEngine/fakefacts/earlyexposure. |',
}
for prefix, text in updates.items():
    matches = [i for i, line in enumerate(lines) if line.startswith(prefix)]
    assert len(matches) == 1
    lines[matches[0]] = text
h = lines.index('## ملخص للمستخدم (Arabic summary for the user)')
assert lines[h + 1] == ''
lines[h + 2] = '- رصد الاختبار الأصلي على الراوتر غياب قائمتي USD_M وCOIN_M وإشارة mark_heartbeat عند رفض الجاهزية؛ سبب غيابها نفسه لم يُثبت بعد. انتهت الحالة بفشل وخطأ إغلاق مع تنظيف الحاوية وثبات المصدر. أُزيل المراقب المؤقت إلى الأصل كاملًا؛ نجاح Factory الست محفوظ، وحالتان أصليتان لم تُشغلا. إصلاح الاسترجاع قبل S9 ما زال قيد تأهيل النوع، والمرحلتان ٥ و٦ مفتوحتان.'
handoff = ('\n'.join(lines).rstrip() + '\n').encode('utf-8')
report_lines = old_docs[paths[1]].decode('utf-8').splitlines()
matches = [i for i, line in enumerate(report_lines) if line.startswith('Current checkpoint')]
assert len(matches) == 1
report_lines[matches[0]] = f'Current checkpoint ({at}): Phase5OPEN. ActualnativeONE5f93df72 at971fa: failed1+teardownerror1SAMEID/0PASS/105.6s/aarch643.14.8; originalcleanupremovedtrue/full2596metadata2595RAWbeforeafterheld. OriginalReadinessseen1overflow0readyFalse/missinglisting:USD_M,listing:COIN_M,mark_heartbeat; log501+663duplicateSAMEreturn, not2samples. WHYmissingunknown, unlistedcategoriesnotblanketPASS, no guard/deadlinechange. Temporaryobserver15243RETIREDtoEXACToriginal574861/full2115==907fBEFORESource3integration/runtime; all27oldtestAST/43cases/productunchanged. Observerfreeze32c35/type1d59/archive5f93retained. Factory6PASSfec838andoriginalnative49f9/2UNRUNretained/no replay. Source3actualRED4/2files635ce952; failed2typingcachef5bdea60readyRootreviewpending/noSource3integration. Canonical26econditionalhandoffACK: stopallandONEas-isdeliverytoClaudeatweekly2percentremaining, currentRootreported86used/14remainingthresholdNOTmet/no claimsreleased. NormalSyncUNSAFE207notmerged/cachemirrorpendingnotLOCK_HELD. Allnormalstrategy/recovery/17exits/HYG/gates/IR/merges/release/deployOPEN;7-20PAUSED.'
report = ('\n'.join(report_lines).rstrip() + '\n').encode('utf-8')
assert git('rev-parse', 'HEAD').decode().strip() == HEAD
assert all(path.read_bytes() == raw for path, raw in old_docs.items())
assert sha(xp(W / NAME).read_bytes()) == OBSERVER
save('PREWRITE.json', {'head': HEAD, 'tree': TREE, 'from': OBSERVER, 'to': ORIGINAL, 'canonical_decision_commit': CANONICAL, 'canonical_doc_sha256': sha(canonical_doc), 'current_usage': 'Rootverified86used14remaining; thresholdNOTmet', 'own_rows_only': True, 'native_result_sha256': '5f93df728d89083791464040863dc425b081b461c64461e0f26eda7aa8592171'})
xp(W / NAME).write_bytes(restored)
paths[0].write_bytes(handoff)
paths[1].write_bytes(report)
after = capture()
assert after == base['physical2115']
owned = [NAME, 'docs/HANDOFF.md', 'docs/evidence/phase-5/report.md']
assert set(name.decode('utf-8') for name in git('diff', '--name-only', '-z', '--', '.', ':(exclude)' + PROTECTED).split(b'\0') if name) == set(owned)
subprocess.run(['git', '-c', 'core.fsmonitor=false', 'diff', '--check', '--', *owned], cwd=W, env=env, check=True)
subprocess.run(['git', '-c', 'core.fsmonitor=false', 'commit', '--only', '-m', 'test: retire readiness observer after measured native result', '--', *owned], cwd=W, env=env, check=True)
head = git('rev-parse', 'HEAD').decode().strip()
tree = git('rev-parse', 'HEAD^{tree}').decode().strip()
assert git('show', '--format=', '--name-only', 'HEAD').decode().strip().splitlines() == sorted(owned)
subprocess.run(['git', '-c', 'core.fsmonitor=false', 'push', 'origin', 'HEAD:refs/heads/claude/p5-primary-receiver'], cwd=W, env=env, check=True)
assert git('ls-remote', 'origin', 'refs/heads/claude/p5-primary-receiver').decode().split()[0] == head
assert not git('status', '--porcelain', '--', '.', ':(exclude)' + PROTECTED).strip()
assert capture() == after == base['physical2115']
map_sha = save('STATIC_PHYSICAL2115_AFTER.json', {'physical2115': after, 'equals_original_source8_map907f': True, 'original_map_sha256': '907f89af99de0ebef77a916fbab91a4215f50e30a4a0c074d377d3595e501b6b', 'changed_only': [NAME], 'type_not_rerun': True})
receipt = {'source_head': head, 'source_tree': tree, 'path': NAME, 'before_sha256': OBSERVER, 'after_sha256': ORIGINAL, 'retired_byte_exact': True, 'physical2115_equals_original907f': True, 'static2115_map_sha256': map_sha, 'metadata_count': 2596, 'public_count': 2595, 'static_count': 2115, 'native_actual_result': '5f93df728d89083791464040863dc425b081b461c64461e0f26eda7aa8592171', 'native_seen': 1, 'native_overflow': 0, 'native_ready': False, 'native_missing': expected[0][2], 'duplicate_prints_not_two_samples': True, 'why_missing': 'UNKNOWN; no guard/deadline changed', 'retired_after_archive_and_Root_release': True, 'source3_integrated': False, 'runtime_replayed': False, 'remote_verified': True, 'phase5': 'OPEN'}
receipt_sha = save('SOURCE_RETIREMENT.json', receipt)
with (TA / 'ACTIONS_01A1D35D.jsonl').open('a', encoding='utf-8') as file:
    file.write(json.dumps({'at': at, 'action': 'retireTemporaryNativeReadinessObserver1_recordMeasuredReturn_ACKconditionalhandoff', 'source': head, 'tree': tree, 'receipt': receipt_sha, 'phase5': 'OPEN'}) + '\n')
print(json.dumps({'source_head': head, 'source_tree': tree, 'retirement_receipt': str(D / 'SOURCE_RETIREMENT.json'), 'receipt_sha256': receipt_sha, 'map_sha256': map_sha, 'physical2115_equals907f': True, 'remote_verified': True}), flush=True)
