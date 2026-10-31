from pathlib import Path
import hashlib
import json
import subprocess

ROOT = Path('C:/Users/NSDAA/CRYPTO')
WORK = ROOT / '.claude/worktrees/wf_9d669769-6a3-9'
BASE = ROOT / '.cache/p6-full-closure/account-custody-v1/clock-probe-root-first/ephemeral-observer-production-preflight-v1/source5/actual-clock-relay-native-v1/root-wrapper-v1'
OUT = ROOT / '.cache/clock-relay18c-d'
TARGET = BASE / 'early-failure-diagnostic-v1'
RESULT = ROOT / '.cache/clock-relay18c-p/bound/P6-CLOCK-ROOT-RELAY-18c-positive/result.json'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


assert sha(RESULT) == '7cfb1012f92cb345a1f2b061d875f5ba03f8473b8a653812c4860924015b1165'
result = json.loads(RESULT.read_text(encoding='utf-8'))
assert result['qualified'] is False and result['resources_held'] is True and result['exit'] == 1
assert result['source_zip_manifest_before_after_held'] and result['instrumentation_before_after_held']
assert result['log_sha256'] == '4cb3d63ff065d2eb17c93bbb6ca1c4b96c3a9d149d206ef80ed72a0e9a5fef4f'
assert not OUT.exists() and OUT.resolve().is_relative_to((ROOT / '.cache').resolve())
TARGET.mkdir()
value = {
    'state': 'ROOT_CLAIMS_CLOSED_FAILURE_DIAGNOSTIC_BEFORE_CACHE_EDIT',
    'owner': 'ROOT01a187fc / p6_core_invocation same owner / win-naji',
    'PR': 48, 'new_cache_only_write_scope': [str(TARGET), str(OUT)],
    'readonly': 'All tracked product/tests/Gate, original positive-p and negative-n packages/templates/READY893 and actual first-result/raw remain unchanged. No active checkout/memory/branch at new cache paths.',
    'first_actual_native': {'result_sha256': sha(RESULT), 'raw_sha256': result['log_sha256'],
        'state': result['state'], 'exit': 1, 'resources_held': True, 'driver_held': False, 'authored_proof_held': False,
        'facts': 'Actual Rootworker AssertionError, no productmarker or stageaudit, fixedstaging notremoved; wrapper FD/process cleanup and outer ownedcontainer removal held. No causal_evidence_held/productionfinding/fullfactory/target/P0 acceptance.'},
    'purpose': 'Establish original failed source precondition safely; current wrapper emits only exception class and finally may mask the first error. Do not infer unknown first cause from class. The inherited staff-GID hypothesis remains UNCONFIRMED; isolation hypothesis disproved by actual I-B bootstrap/source_root requirements.',
    'allowed_diagnostic_delta': 'A separately pinned copy of exact V5 worker/driver/runner observes AFTER an actual exception only a closed bounded chain<=4: class from safe fixed enum, literal _require AssertionError code from finite AST-derived allowset of frozen bda test source, Source-owned function/line facts from only frozen test/kernel paths. Reject/label UNKNOWN other messages; never emit raw exception args/traceback/locals/contents. Fixed filesystem metadata only for /usr/local/lib, /run, /usr/local/lib/trader-vps and /run/brain before/afterfailure: actual lstat type/UID/GID/mode/dev/ino/fullstamp/absence. These observations are DATA diagnostic facts, never product authority or invented success.',
    'unchanged_constraints': 'Actual untraced originalpositive control/sourceAST18c bda unchanged. Same strict V5resource71c73/defaultCaps/netnone/4g/5/45/300/slotwait7200/privateRWrootfs/SRCRO/2031/ZIP6def/source-image-instrumentation/FD-process-mount/onlyowned64IDcleanup. Resource and passed conjunction AST +all unrelated helpers exact; no prestage/guard relaxation/mutation/productionfix/cleanuprepair. Diagnostic must remain nonzeroRED if original fails; no positiveacceptance fromdiagnosticfacts.',
    'binding': 'Only exact new short .cache/clock-relay18c-d output origin allowed in copied validator/finalizer; no broad cache allowlist. Fresh pure ZIP2031 export/fullinventory required, original longpath partial staysUNQUALIFIED/no deletion/reuse. Source18c/ZIP6def/manifestdcfe fixed.',
    'author_checks': 'AST narrowdelta/pins, finite closed-code no sensitive-output proof, typed diagnostic schema/DATA negatives/UTF8LF/Ruff/format/strictnewjudge. Immutable READY/PREPARED then same integrated review; ROOT dispatch once. No native/Docker/Git/HANDOFF/sourceoutsidecache/newagents by author.',
    'next': 'Observe exact first cause. Only after actual bounded evidence publish any narrow witness or production repair claim. Negative original control remainsUNRUN until sharedfixture preconditions established; never blindly repeat failure or call a cause proven fromunknownclass. Phase/SIZE/manualflags/SI925/fullgates/merge/release/deployOPEN.'
}
(TARGET / 'CLAIM.json').write_text(json.dumps(value, indent=2) + '\n', encoding='utf-8')
pin = sha(TARGET / 'CLAIM.json')
assert not subprocess.check_output(['git', 'diff', '--cached', '--name-only'], cwd=WORK, encoding='utf-8').strip()
path = WORK / 'docs/HANDOFF.md'
original = path.read_bytes()
lines = original.decode('utf-8').splitlines()
prefix = '- **P6 integrated startup CURRENT CLAIM'
at = [i for i, line in enumerate(lines) if line.startswith(prefix)]
assert len(at) == 1
old = 'NEXT Rootactualreview/pins thenpositiveonce; inspectactualresultbeforeseparatenegative, no dependentfallthrough.'
assert old in lines[at[0]]
lines[at[0]] = lines[at[0]].replace(old, 'Bothwrapper preparation-only peer900c/reportfaa75 CLOSED0, no nativeacceptance inferred. FIRSTactualpositive on18c nowRED/UNQUALIFIED result7cfb1012/raw4cb3d63f exit1/resourcesheld/sourceZIPimageinstrumentationheld, RootAssertionError/no productmarker orstageaudit/fixedstagenotremoved/outerownedcontainer+FDprocesscleanupheld. Cause unknown (rawreasonstripped/finallymaymask); no confirmedproductionIR. OriginalnegativeNOTexecuted/commonprecondition unresolved. NEWcache-onlyearlydiagnostic claim' + pin[:12] + ' BEFOREedit authorACTIVE, exactfresh .cache/clock-relay18c-d: closedliteralreason/contextchain+fixedpathnativecustody only, alloriginalSource/p/n/V5guards unchanged/no rawmessages orfakefacts/no productionpatch. NEXT immutableReady/peerreview/Rootonce diagnostic; actualcause thenfreshrepairclaim, no dependentfallthrough.')
prefix = '| P6 CLOCK ephemeral observer lifetime |'
at = [i for i, line in enumerate(lines) if line.startswith(prefix)]
assert len(at) == 1
old = 'samepeerreviewACTIVE/ROOTfirstclaim297c0b82dbf3.'
assert old in lines[at[0]]
lines[at[0]] = lines[at[0]].replace(old, 'sourceprepreview900c CLOSED0, firstpositiveRED7cfb/raw4cb3/resourcesheld/no proof; negativeUNRUN. Cause unknown, cachecloseddiagnosticclaim' + pin[:12] + ' authorACTIVE/newshort-d/source+p/nunchanged; peerreview thenRootonce.')
prefix = '- 2026-10-30 (ROOT الحالي'
at = [i for i, line in enumerate(lines) if line.startswith(prefix)]
assert len(at) == 1
lines[at[0]] = '- 2026-10-30 (ROOT الحالي؛ تحديث2026-10-31): السادسة مفتوحة. SI5 مندمجة ومستوردة؛ المتبقي من الخامسة ربط الميثاق والأذونات SI7 والتصدير المؤكد وتسلسله SI9. نجح إصلاح13اختبارًا قديمًا، وبقيت نتائج13سابقة بدليل ثبات المدخلات؛ النتيجة26الأصلية محفوظة13نجاحًا/13فشلًا. اختبار HelperClient الفعلي فشل دون دليل قبول؛ السبب الدقيق لم يُثبت، والتشخيص التالي محدود بأكواد فشل ثابتة وملكية المسارات داخل حاوية الاختبار. لا ادعاء بعيب إنتاجي أو قبول P0 من فشل مجهول. الربط والبوابات وتقسيم SIZE والإصدار والنشر وقبول الراوتر متبقية.'
assert path.read_bytes() == original
path.write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
for args in (['add', '--', 'docs/HANDOFF.md'], ['commit', '-m', 'docs(p6): preserve first relay RED and claim bounded diagnosis'], ['push', 'origin', 'claude/p6-attestd-runkinds']):
    subprocess.run(['git', *args], cwd=WORK, check=True)
print(json.dumps({'claim_sha256': pin, 'output': str(OUT)}))
