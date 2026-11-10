from pathlib import Path
import hashlib
import json
import os
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
B = R / '.cache/p6-full-closure/claude-si9-operating-inventory-20261109/route-b/current-coherent-6a24/postserve-repair/r2/image-data-rebind'
raw_result = (B / 'DIAG-P6-IMAGE1D-X86-A/ROOT_ACTUAL_RESULT.json').read_bytes()
assert hashlib.sha256(raw_result).hexdigest() == '96f426a49bdf9e1938a32053fbd85042e301862ebc394ec9395fffc52a54c2d5'
r = json.loads(raw_result)
assert r['exit'] == 0 and r['outcomes'] == {'passed': 335} and r['included_RAW_and_all_metadata_before_after_exact']
hf = R / 'docs/HANDOFF.md'
raw = hf.read_bytes()
text = raw.decode('utf-8').replace('\r\n', '\n')
old = 'RootRELEASES boundedDIAGNOSTIC localA WHOLEtwoexistingchanged-inputbindingmodules (RouteBglobalR8/size/formatallfixtureflows andcontrolscriptoracle importers) OWNrun-p6-image1d-diag-a, no7386replay/wholequalification. Actualresults then requirednative/Rootrolecomposition remainseparate.'
assert text.count(old) == 1
text = text.replace(old, 'ActualboundedlocalA whole2changed-inputmodules TERMINAL335PASS0other0deselected/20.3s/CLEAN/all2512RAWheld/96f426a4. No7386replay/wholepromotion. Rootplans FIRSTnativecurrent2module335 onlyAFTERactualPAPER676terminal/queuefree, officialstrictdiagnostic ownfrozen1d; notstarted/queuedasreadyyet. Rootrolecomposition actualU0/window/3protectedcases remainsseparatefromordinary335.', 1)
lines = text.splitlines(keepends=True)
states = {
 'P6 SI9 authenticated initialization and recovery': 'CurrentimageDATA1d/defaultPG0 +actualboundedlocal335PASS/96f426a4/CLEAN/all2512RAWheld;194imagepayloadinputs exactbuiltc4/new9d92/S1actual23PASS. Firstcurrentnative335 plannedAFTERPAPER676terminal (NOTstarted), actualRootroles/window/operatorreview stillHOLD. UIDuniqueKITdraft preparationongoing; wholetrain/review/verifiedmerge/deploy/full6OPEN.',
 'Phase 6 full closure (then 7, then 8)': 'OPEN. Currentc4containerBUILD0/new9d92tar168741376 +S1actual23PASS56e6 andcontrolDATA1d defaultPG0/local335PASS96f4/CLEAN held. Nativecurrent335 pendingPAPERqueue, finiteKITdraft/operatorreview/U0/U1/actualRootroles/SI8device+daemon/SafeBoxlifecycle/wholegates/review/verifiedmerges/requiredrelease+deploy/finalacceptanceOPEN. No transport/RootoperatorACK.7/8paused.'
}
for title, state in states.items():
    hits = [i for i, line in enumerate(lines) if line.startswith('| ' + title + ' |')]
    assert len(hits) == 1
    lines[hits[0]] = f'| {title} | Root01a187fc / UID KIT draft / win-naji | {state} |\n'
hits = [i for i, line in enumerate(lines) if line.startswith('- اكتمل بناء حزمة حاوية الخزنة الحالية')]
assert len(hits) == 1
lines[hits[0]] = '- حزمة الخزنة الحالية اجتازت فحوص المحتويات والبصمات٢٣، ونجح ربط أدواتها في٣٣٥ اختبارًا على Linux التطوير مع تطابق المصدر. التحقق الحالي على معمارية الراوتر ثم الربط الفعلي والتشغيل والنشر والقبول باقية؛ لم تُنقل الحزمة للراوتر بعد.\n'
assert hf.read_bytes() == raw
hf.write_text(''.join(lines), encoding='utf-8', newline='\n')
for args in [['diff', '--check'], ['add', '--', 'docs/HANDOFF.md'], ['commit', '-m', 'Record current image binding controls without promoting whole phase acceptance'], ['push', 'origin', 'main']]:
    subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=R, env=dict(os.environ, GIT_OPTIONAL_LOCKS='0'), check=True)
