from pathlib import Path
import hashlib
import json
import os
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
Q = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/quality-copy-v1'
raw_result = (Q / 'DIAG-QUALITY389-FAILED1-X86-A/ROOT_ACTUAL_RESULT.json').read_bytes()
assert hashlib.sha256(raw_result).hexdigest() == 'c7c40df422763f22bffb445b6d8cf29e286c194725b217fdfa1cff3a4183790e'
r = json.loads(raw_result)
assert r['exit'] == 0 and r['outcomes'] == {'passed': 1} and r['included_RAW_and_all_metadata_before_after_exact']
hf = R / 'docs/HANDOFF.md'
raw = hf.read_bytes()
text = raw.decode('utf-8').replace('\r\n', '\n')
old = 'RootRELEASES ONLYchangedfailed1 DIAGlocalA ownrun-quality-389-failed1-x86 thenFIRSTnativeall22afteractualpass; no21localrepeat/no scopepromotion'
assert text.count(old) == 1
text = text.replace(old, 'Actualchangedfailed1localA TERMINAL1PASS0deselected/CLEAN/public2563RAW+all2564metadataheld/c7c40df4/4.9s, old21PASS heldotherliteral/4productexact notfresh22. RootRELEASES FIRSTnativewhole22 boundeddiagnostic OWNrun-quality-389-arm22/source389/officialrouter-pytest canonical845diagnostic/originalroot.3/int22/strictcleanup; queueFREE/no protectedRolewindow. Original21P1F preserved; no local21repeat/no scopepromotion. Afteractualnative22qualification RootrunsONEchangedoriginalPAPERtarget (notold14/19/firstPRIMARY), actualfinancial/default/phaseclaimsHOLD', 1)
lines = text.splitlines(keepends=True)
states = {
 'P5 PRICE native target integration': '389defaultPG0/a3188a6c; correctedfailed1localactual1PASS/c7c40df4/CLEAN/public2563RAW+metadata2564held/protectedUNQUALIFIED. Other21localPASS+4productexact517 reused, notfresh22. FIRSTnativeall22 released ownrun-quality-389-arm22; ONEchangedPAPERtargetafteractualcontrols, oldREDretained/full5OPEN.',
 'P5 nonempty S9 operating recovery facts': 'SAME9e2297 current3de dependencyunion/1f965993 preserved; E11 actualnew operating-cut/readcensus/STATEphysical-lifetime bridge IN_PROGRESS in existingclaim. Originalinitial/pristine/SYSTEM/old11held. Newfinite fixed PaperPreparedEOF+Runtimeissuedmetadata baseline cofactor beingqualified; no newruntime/gate claim. Genuinecompletedflat/effects-closed positive/cancellation, Service._start caller, midnight producers and fullS9 remainHOLD.',
 'Phase 5 full closure': 'OPEN. Furthest historicalnative8d7 reached startup/P4 before firstorderREFUSED; current3dePAGE1F1teardownE actual499+499pagesPUBLISHED but criticalframes/books/readiness incomplete. Currentquality389 localchanged1PASS+held21; FIRSTnative22 underway before changedoriginalPAPERtarget. E11S9 bridge sourceinprogress, actualcompletedorder/effectreceiver/protection/nonemptyrecovery/defaultService/MV21-24/E17-19/fullV/finalwholegates/review/verifiedmerges/deploy/acceptanceOPEN. No capital decision awaits user.',
 'Phase 6 full closure (then 7, then 8)': 'OPEN. Actualc4 containerBUILD0/e78+new9d92tar168741376/currentS1CENSUS23PASS56e6/CLEAN/all2512RAWheld; boundedrepair6local+6nativePASS/removedtrue. UIDfinitecurrentimageDATA/nativeAST/KIT binding active samePR166; Rootowns qualification/review. ActualRootroles/SI8device+daemon/imagecomposition/SafeBoxlifecycle/currentwholegates/verifiedmerges/requiredrelease+deploy/finalacceptanceOPEN. No transport/operatorACK yet;7/8paused.'
}
for title, state in states.items():
    hits = [i for i, line in enumerate(lines) if line.startswith('| ' + title + ' |')]
    assert len(hits) == 1, title
    lines[hits[0]] = f'| {title} | Root01a187fc / existing disjoint helpers / win-naji | {state} |\n'
hits = [i for i, line in enumerate(lines) if line.startswith('- إصلاح النسخ المتكرر نجح في٢١ من٢٢ حالة')]
assert len(hits) == 1
lines[hits[0]] = '- نجحت الحالة المصححة لنسخ بيانات السوق على Linux التطوير، مع الاحتفاظ بنجاح الحالات٢١ الأخرى. يبدأ فحص الحالات٢٢ لأول مرة على معمارية الراوتر؛ بعده نتحقق من أثر الإصلاح على اختبار التداول الأصلي، ولا تحسن أداء أو أمر مقبول مثبت بعد.\n'
assert hf.read_bytes() == raw
hf.write_text(''.join(lines), encoding='utf-8', newline='\n')
for args in [['diff', '--check'], ['add', '--', 'docs/HANDOFF.md'], ['commit', '-m', 'Record corrected quality control and begin first native verification'], ['push', 'origin', 'main']]:
    subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=R, env=dict(os.environ, GIT_OPTIONAL_LOCKS='0'), check=True)
