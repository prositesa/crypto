from pathlib import Path
import datetime
import hashlib
import json
import os
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
B = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1'
E = B / 'current-source-gate-history-debt-hf-v1'


def git(*args, data=None, env=None):
    return subprocess.run(['git', '-C', str(R), *args], input=data, env=env,
                          capture_output=True, check=True).stdout


def out(*args, **kwargs):
    return git(*args, **kwargs).decode('utf-8').strip()


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


checks = {
    'safe-public-bootstrap-template-v1/authoritative-fullgate-v1/LIVE_MONITORING_HANDOFF_TO_ROOT.json': '3941ee1a07e54092a0e917458a75b782dcc4f2f21d73df6ced1bf8192e873db3',
    'native201-pg-dispatch-refusal-hf-v1/RESULT.json': '285ae7ac510840831fd454d82bfb3921e7221e57587c6f0d7172e66dc23cb545',
    'paired-http-market-stream-cache-author-v1/AUTHOR_RESULT.json': '39dd0e7f1d11bf2b48498e7b32d390806c88e1a388ba8bebe7e7ba587edf9f6c',
    'paired-http-market-stream-cache-author-v1/independent-source-review-v1/RESULT.json': 'a0d49ba20c9254d06fb7a603be4f35f71952b581a591ad0b2b12046f182a0f38',
    'native-core-schema-export-proposal-v1/retained-startup-join-v1/author-v1/freeze-v3/CHECKPOINT.json': 'badd7599a9902318635b1e5450aed5458b9e64f497a596ff57627318962c6e68',
    'shared-tool-identity-refusal-20261117/provenance-audit-v1/RESULT.json': '57d34767735d337d2103b5a34225f02148cd7cbe54abb54213beb558b338bab2',
    'shared-tool-identity-refusal-20261117/provenance-audit-v1/private-current-pg-preparation-v1/RESULT.json': '21068669fc944506d8571e68b4a9053838bf9c952ef5b3875d110df1c3435407',
}
for rel, expected in checks.items():
    assert sha((B / rel).read_bytes()) == expected, rel
assert out('symbolic-ref', '--short', 'HEAD') == 'main'
old = out('rev-parse', 'HEAD')
assert out('ls-remote', 'origin', 'refs/heads/main').split()[0] == old
hp = R / 'docs/HANDOFF.md'
before = hp.read_bytes()
assert git('show', old + ':docs/HANDOFF.md') == before
old_hf_oid = out('rev-parse', old + ':docs/HANDOFF.md')
assert out('ls-files', '--stage', '--', 'docs/HANDOFF.md').split()[:3] == ['100644', old_hf_oid, '0']
E.mkdir(exist_ok=False)
stamp = datetime.datetime.now(datetime.UTC).isoformat()
prefix = f'ANSWER {stamp} TO ROOT / CODEX-P5 / CLAUDE: '
updates = {
    'TEST_CONTAINER_SLOT CURRENT': prefix + 'TEST_CONTAINER_SLOT CURRENT ROOT_P6_ONE_JOB_QUEUE_IDLE_AFTER_NATIVE4_PASS. Userreturn5c19/readmefd5a/Claude00:18 retained. Original official router-pytest A on1dc8/2487 completed4PASS/CLEAN4f0a40b61424efa0245d661e102cb2dfa9f80dc73ed94c2f84114db95a1a0459; aarch64/Python3.14.8, complete/removedtrue/no stale lock/pack2487 skipped0/allsourceheld. No nextnativejob dispatched. Source3Unit58 did notlaunch; no Rootcontrol/role/build/native permission inferred. Standalone selector remains Claude-owned preparation; .4/.5jobs/RouterOS/probe not granted by this receipt.',
    'PUBLIC_BOOTSTRAP_SAFE_REAUTHOR CURRENT': prefix + 'PUBLIC_BOOTSTRAP_SAFE_REAUTHOR CURRENT ACTUAL_X864_AND_ARM4_PASS_WHOLE_HOST_GATE_RUNNING_HISTORY_INPUT_DEBT_OPEN. Source1dc8 testca4e/TOMLb0ad/eaa202 retained; frozen fullgate0a063/T51962/2487 nonHFsame. Original845 gate branch tools actualPASSf43b and both FULL pytest legs RUNNING, lastRootlogs03:12UTC A47percent/B47percent; actualownedcids/PIDs confirmed, no interruption/replay. G/LIVE_MONITORING_HANDOFF_TO_ROOT3941/independentreceiptSTARTaudit94c410; terminal/AFTER/CLEAN/fullcanonicalarchive pending. HistoricalPG3a74 exit0 remains actual result only: default5b historicalinput closure now UNQUALIFIED, not whole-pre-gate acceptance, because shared3da/42 code would batch-read prohibited old007735. Private preparation refuses BEFORE clone/content; no prohibited historical IO by this audit. NEXT privacy-preserving original history/stale-pin qualification then terminal gate/sourceexact ready packet; no taskready/mainmerge/phase acceptance yet. Keep original failures and x864 ROOT41b1/native4 ROOT4f0a. Fresh publicsource itself remains admitted; old007735 never declassified.',
    'NATIVE_RELEASE_L10_PRODUCER_CURRENT': prefix + 'NATIVE_RELEASE_L10_PRODUCER_CURRENT SOURCE3_FROZEN_CURRENT_UNIT58_UNRUN_PREGATE_HISTORY_INPUT_UNQUALIFIED. Functionalc502/T0ba4/2546 preserved; HFd29d9b616383ac7407095e2043a3f0da92f736de remoteverified. OriginalPG89f373 actualexit0/93 and publicRAW/index equality retained as observations, NOT accepted historical-input closure after newlyfound5b issue. Ordinary58 attempt stopped at sharedtoolhashguard before clone/label/test, refusal d82ce72c; finalscope689a=51new+6affected+1template. New private42+d01 closure prep84e3/result2106 preserved original checks/count; 64selfchecks+9 inertdefaultpath controls passed, no projectPG launched. P8publisher acknowledged original42+d01; source audit57d3 predates that ACK. NEXT qualified privacy-safe history reader/defaultbase custody, then originalfocused58 ordinaryLinux; no hash-only waiver/old155 blanket replay/Rootcontrol/native/cohort/default/full6 credit.',
    'CORE_SCHEMA_ROOT_READ_PROPOSAL CURRENT': prefix + 'CORE_SCHEMA_ROOT_READ_PROPOSAL CURRENT RETAINED_STARTUP_JOIN3_FROZEN_SOURCE_REVIEW_ACTIVE_NO_PHYSICAL_ADOPTION. BeforeeditP5lease4108908e onexistingclaimcc5f, exactcurrentRuntimefab734+Bootstrapb84+test7e37. J/author-v1/freeze-v3/CPbadd7599a9902318635b1e5450aed5458b9e64f497a596ff57627318962c6e68/manifest7ffbd943: Runtime3e219a5b/Bootstrap357d6dc6/test6da04bbf, original20CP26514/IR0151/App/testapp/testRuntime byteheld. OriginalMetaS1 worker aftergenuineCore+grade/revoke beforeNativePreflight/factory, retainedworker/reader/schemafacts withoutRootSQLite/fake0/newCoreidentitydependency. AST/Ruff/format3 and strictMypy3 oncurrent5deps PASS281a/dd958; wholeinverse3/old4held/new5UNRUN/6causalASTrefusals25f008. IndependentDELTA3review active. P5physicalBootstrapcustody RETURNED; laterconsumedhunkchanges needqualification, no oldRuntime transplant. NEXT review/source-specific physicalhandoff/current meaningful Linux/native checks; no runtime/default/full6 acceptance.',
    'PHASE6 FULL CLOSURE CURRENT': prefix + 'PHASE6 FULL CLOSURE CURRENT OPEN. ProtectedPAPER startup-oneorder-save-restart-recovery unproved underP5owner; currentP5source/result rows remain authoritative. Public203 actualx86A4+ARM4 pass, fullHOST0a063 toolsPASS/fullA+B RUNNING, no terminalwholegate orreadymerge. Pre-gate default5b historyinput debt explicitlyOPEN after protectedoldOID metadata proof; priorPGexit0 not wholequalifiedGREEN. HTTP199 source7553 bounded41+216 actualpasses retained separately; cachepairedSTREAM13files20casesUNRUN/IR_OPEN4 a0d49 underrepair. CoreMeta currentjoin3 CPbadd source-only frozen/staticPASS/reviewactive, no physicaldefault acceptance. Native201 source3C0f7dc/current58UNRUN/noRootcontrol. FullB12/L12 Tradepayload/UI, default/SI9/IMAGE/cohort/TLS, requiredcurrentx86+nativegates/mutations/finalintegratedreview/verifiedmerges/release-deploy/sharedmemory/sync remainOPEN. OriginalREDs retained; no routine user action or signin untilP7/P8acceptance step.',
}
paired = prefix + 'PAIRED_HTTP_MARKET_STREAM CURRENT CACHE_SOURCE13_DELIVERED_REVIEW_OPEN4_REPAIR_ACTIVE. Beforeedit199HFc2d2/06c6/6a27 claims aa4a+6b80+f4aa; functionalHTTP7553/marketbee1 held, eightexactdependencycopies. E= B/paired-http-market-stream-cache-author-v1; CPfb6333584c4f918fb83d84823d5867a35a363b8c42d29a6ca5a6a79c2331d027, AUTHOR_RESULT39dd0e7f, Ruff13/strictMypy5 PASS5e6b with2041inputbytesheld, 20newliteralunitcases+newARCH UNRUN. Independent integratedSOURCEreviewa0d49 OPEN4: EOFprimary/secondaryclose ordering, mutable retired errorpath, mutable errorconstructor refusal, produced currentness callback codecustody. Sameauthor repairs inNEWsubsection; originalCPfb/failedstatics/claimRESULTdf14 preserved (brief authoroverwrite restored exactbytes; finalresultseparate). No physicalsource/gates/grant/default/fullpayload/UI acceptance. L12Amendment4 Tradepairlist/chart/orderbook/trades andAmendment2 24h scope remainsrequired; no transfer toP17.'
ls = before.decode('utf-8').splitlines()
for marker, value in updates.items():
    ids = [i for i, line in enumerate(ls) if line.startswith('ANSWER ') and marker in line]
    assert len(ids) == 1, (marker, len(ids))
    ls[ids[0]] = value
ids = [i for i, line in enumerate(ls) if line.startswith('ANSWER ') and 'PAIRED_HTTP_MARKET_STREAM CURRENT' in line]
assert len(ids) <= 1
if ids:
    ls[ids[0]] = paired
else:
    at = ls.index('## Now (current entries only)') + 1
    ls[at:at] = ['', paired, '']
rows = {
    '| P6 safe public bootstrap template ': '| P6 safe public bootstrap template | RootCodex01a1d35d-6f16 /win-naji; Draft203 | Source1dc8 actualx864 ROOT41b1+nativeARM4 ROOT4f0a PASS. FullHOST0a063 toolsPASS/A+B RUNNING47percent at03:12; terminal/AFTER/archivepending. Historyinput5b debt OPEN, previousPGexit0 notacceptedwholePG; no readymerge/task/full6. |',
    '| P6 L10 bundle and manifest ': '| P6 L10 bundle and manifest | RootCodex01a1d35d-6f16 +p6_sse /win-naji; Draft201 | Frozenfunctional c502/sourceC0f7dc. PG0/93 observation89f3 historicalinputUNQUALIFIED5b; ordinaryUnit58 refusedBEFOREclone/tests. Privatepair/selfchecks64+inert9 pass, historymetadata refusesold7. Safeoriginalhistoryqualification then58 next; no Root/native/default/full6 acceptance. |',
    '| P6 Root-only Core schema read cache proposal ': '| P6 Root-only Core schema read cache proposal | Root+p6_http_source author /p6_disable delta reviewer /win-naji; P5 physicalowner | Currentjoin3 CPbadd/manifest7ffb; Runtime3e219/Bootstrap357d/test6da; currentstaticPASS281a+dd958, inverse3/old4held/new5UNRUN. DeltaSOURCEreviewactive, P5Bootstrapcustodyreturned, old20CP26514/IR0151held. No physical/default/native/gate acceptance. |',
    '| Phase 6 full closure ': '| Phase 6 full closure (then7then8) | RootCodex01a1d35d-6f16 /win-naji; P5 separateRoot | OPEN. Nativebootstrap4PASS; full203 toolsPASS/A+B RUNNING, historyinputpre-gate debtOPEN/no readymerge. Corejoin3 frozen/staticPASS/reviewactive; pairedSTREAMcacheIR_OPEN4 fixing/20UNRUN. PAPERfullpath/default/TradepayloadUI/TLS/cohort/wholegates/batch/verifiedmerges/release-deploy/sync OPEN. |',
}
for marker, value in rows.items():
    ids = [i for i, line in enumerate(ls) if line.startswith(marker)]
    assert len(ids) == 1, (marker, len(ids))
    ls[ids[0]] = value
paired_row = '| P6 paired HTTP market stream cache proposal | Root+p6_paired author /p6_disable independentreview /win-naji; Draft199 | CacheCPfb633/staticPASS13+5, eightdependencycopies/20unitUNRUN. SourceIRa0d49 OPEN4, originalCPheld/newrepairactive. No physical/runtime/fullpayloadUI/phaseacceptance. |'
ids = [i for i, line in enumerate(ls) if line.startswith('| P6 paired HTTP market stream cache proposal ')]
assert len(ids) <= 1
if ids:
    ls[ids[0]] = paired_row
else:
    at = next(i for i, line in enumerate(ls) if line.startswith('| P6 early local Arabic portal assets '))
    ls.insert(at + 1, paired_row)
ids = [i for i, line in enumerate(ls) if line.startswith('- المرحلة٦ مفتوحة.')]
assert len(ids) == 1
ls[ids[0]] = '- المرحلة٦ مفتوحة. نجح فحص القالب بأربع حالات علىLinux وأربع علىحاوية الاختبار؛ بوابته الشاملة جارية. اكتمل مقترح ربط قواعد البيانات واجتاز فحوصه الثابتة، ومراجعته جارية. مقترح البث يخضع لإصلاح أربع ملاحظات مراجعة. ظهر دين في أمان قراءة تاريخ الفحص ويُعالج قبل اعتماد الدمج. PAPER والتشغيل والقبول الكامل باقية.'
after = ('\n'.join(ls) + '\n').encode('utf-8')
(E / 'HF-before.md').write_bytes(before)
(E / 'HF-after.md').write_bytes(after)
idx_env = dict(os.environ, GIT_OPTIONAL_LOCKS='0', GIT_INDEX_FILE=str(E / 'metadata.index'))
git('read-tree', old, env=idx_env)
oid = git('hash-object', '-w', '--stdin', data=after).decode().strip()
git('update-index', '--cacheinfo', '100644,' + oid + ',docs/HANDOFF.md', env=idx_env)
tree = out('write-tree', env=idx_env)
assert out('diff-tree', '--no-commit-id', '--no-renames', '--name-only', '-r', old, tree) == 'docs/HANDOFF.md'
head = git('commit-tree', tree, '-p', old,
           data=b'Record current Phase6 source deliveries review findings and history input debt\n').decode().strip()
candidate = {'at': stamp, 'parent': old, 'head': head, 'tree': tree,
             'scope': 'Named HANDOFF only, no protected content/materialization or other index entries',
             'checks': checks, 'status': 'CANDIDATE_BEFORE_CAS'}
(E / 'CANDIDATE.json').write_text(json.dumps(candidate, indent=2) + '\n', encoding='utf-8')
assert out('rev-parse', 'HEAD') == old and hp.read_bytes() == before
git('update-ref', 'refs/heads/main', head, old)
assert hp.read_bytes() == before, 'Post-CAS concurrent HF edit retained; do not overwrite'
tmp = E / 'HF-install.tmp'
tmp.write_bytes(after)
os.replace(tmp, hp)
git('update-index', '--cacheinfo', '100644,' + oid + ',docs/HANDOFF.md')
assert hp.read_bytes() == after and out('rev-parse', 'HEAD') == head
git('-c', 'pack.window=0', 'push', '--no-thin', 'origin', 'HEAD:refs/heads/main')
assert out('ls-remote', 'origin', 'refs/heads/main').split()[0] == head
result = {**candidate, 'status': 'CURRENT_RESULTS_COMMITTED_MAIN_REMOTE_VERIFIED',
          'physical_HF_sha256': sha(after), 'no_product_or_gate_source_change': True,
          'merge_ready': False, 'phase5': 'OPEN', 'phase6': 'OPEN'}
raw = (json.dumps(result, indent=2) + '\n').encode('utf-8')
(E / 'RESULT.json').write_bytes(raw)
print(json.dumps({'head': head, 'parent': old, 'tree': tree, 'status': result['status']}, indent=2), flush=True)
print('RESULT_SHA256', sha(raw), flush=True)
