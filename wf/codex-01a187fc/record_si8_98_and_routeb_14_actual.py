from pathlib import Path
import datetime
import hashlib
import json
import shutil
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
C = R / '.cache/claude-85437152/si8'
B = R / '.cache/p6-full-closure/claude-si9-operating-inventory-20261109/route-b'
F = R / '.claude/worktrees/run-si8-pair-23c-pg'
HEAD = '23c0a3ac92648e9d03ecd67356ee385f11d98685'
LABEL = 'DIAG-SI8PAIR98-23C0A3AC-X86-A'
run = F / '.cache/linux-gate' / LABEL / 'run-0001'
summary = json.loads((run / 'summary.json').read_text(encoding='utf-8'))
receipt_path = R / '.cache/integration/receipts' / (LABEL + '.json')
receipt = json.loads(receipt_path.read_text(encoding='utf-8'))
assert receipt['before']['head'] == receipt['after']['head'] == HEAD
assert receipt['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED' and receipt['exit'] == 0
assert summary['verdict'] == 'GREEN' and not summary['findings']
assert summary['steps']['pytest-A']['report']['outcomes'] == {'passed': 98}
assert receipt['scope'] == 'DIAGNOSTIC_NOT_QUALIFYING'
assert subprocess.check_output(['git', '-c', 'core.fsmonitor=false', 'rev-parse', 'HEAD'], cwd=F).decode().strip() == HEAD
assert not subprocess.check_output(['git', '-c', 'core.fsmonitor=false', 'status', '--porcelain'], cwd=F)
dest = C / 'runtime98-23c'
dest.mkdir(parents=True, exist_ok=True)
sources = {p.name: p for p in run.iterdir() if p.is_file()}
sources['receipt.json'] = receipt_path
files = {}
for name, source in sources.items():
    raw = source.read_bytes()
    target = dest / name
    if target.exists():
        assert target.read_bytes() == raw
    else:
        shutil.copyfile(source, target)
    assert target.read_bytes() == raw
    files[name] = {'bytes': len(raw), 'sha256': hashlib.sha256(raw).hexdigest()}
report = {'format': 'root.si8.pair98.actual.v1', 'head': HEAD, 'label': LABEL,
          'identity': receipt['identity'], 'scope': receipt['scope'],
          'outcomes': {'passed': 98}, 'seconds': summary['steps']['pytest-A']['seconds'],
          'archive': str(dest), 'files': files,
          'qualification': 'Newclient86+newRootreference11+changedlegacy1 actualPASS. Currentofficial23cPG remainsRED4 inheritedhealth boundary; not whole/RootActor/device/image/release acceptance.',
          'remaining': 'Healthfourcall successor/PG/changed18 runtime; independent source review; original nativeRoot+daemon composition; otherSI8/full5/6 acceptance.'}
target = C / 'ROOT_PAIR98_ACTUAL_RESULT.json'
assert not target.exists()
target.write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8', newline='\n')
sha = hashlib.sha256(target.read_bytes()).hexdigest()
route_path = B / 'UID_E36_FAILED14_RESULT.json'
route_raw = route_path.read_bytes()
assert hashlib.sha256(route_raw).hexdigest() == 'ebe53f3e3b63850cb0c10c1ef80d99afb81e5918ba5a9e1a61764c9c0ad6145b'
route = json.loads(route_raw)
assert route['actual']['steps']['pytest-A']['report']['outcomes'] == {'passed': 14}
assert route['full2508_raw_gitblob_sha1_sha256_before_after_exact'] is True
assert route['head'] == 'e36a176424c7d93de7d03233cc5e23bbe3cc81db'
stamp = datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
entry = f'ANSWER {stamp} TO UID/E11/RECON: ACTUAL SI8 newclient86+conditionalreference11+changedlegacy1 =98PASS/CLEAN/4.7sstep, frozen23c sourceheld, fullraw/summary/receipt byteverifiedcanonical runtime98-23c; result{sha}. DIAGNOSTIC_NOT_QUALIFYING, old23c officialPG RED4health remainsRED. E11 tinyhealth4call existingrun_bounded adapter handedback785196a5/static3/inverseheld; Root commits successor thenONEcurrentPG andonlychanged18cases, no98replay. Recon now independentREADONLY source review23c samebatch. RouteB e36 FAILED14 actual14PASS/CLEAN, resultebe53f3e/full2508RAWGitOID+SHA256 beforeafterexact; scalarsNOTEXPOSEDonPASS so oldwholebcf A/B7136P14F remainsRED/FDcauseUNKNOWN. RootFULLreadUIDfiniteproposal3ec2ad7a andRELEASEonlytest_step4_serve exact3scalarownedpipeprint+NEW128OWNpipepressurecontrol onSAMEbranch; UID claimBEFOREedit, originalproduct/pins/900/1024/60+30/oldasserts unchanged, noexecyet/newgate/fullreplay. RecoCOSTOFF748actualRED+1teardown previouslyrecorded1a7d; E11 clientresponse→Store readonlyproposalpending. No protectedwindow/native/useract. Source/HFpush succeeds; latestignoredcachemirrorUNCONFIRMED syncLOCK_HELD. Full5/6OPEN.\n'
hf = R / 'docs/HANDOFF.md'
before = hf.read_bytes()
s = before.decode('utf-8').replace('\r\n', '\n')
anchor = '## Now (current entries only)\n'
assert s.count(anchor) == 1
s = s.replace(anchor, anchor + '\n' + entry, 1)
rows = s.splitlines(keepends=True)
for title, state in {
    'P5 SI8 safe-box page composition': f'Actual23c new97+legacy1=98PASS/CLEAN diagnostic, fullarchive/result{sha[:12]}; officialPG23c RED4health retained. Tinyhealth4call source785196a5 handedRoot/static3, successorfreeze/currentPG+changed18 next. Recon independent source review23c running. ActualRoot/daemon composition, otherkey/account/limits/mail/DEVICE_PAIRED/image/release/fullSI8 remainOPEN; no deviceact.',
    'P6 SI9 init, binding verifier, sbox health, ADV-12 key owners': 'Wholebcf A/B EACH7136P1approvedskip14F/CLEAN retainedRED. Correctede36 failed14 actual14PASS/CLEAN resultebe53f3e; scalarsnotexposed/FDhistoricalcauseUNKNOWN. UID finite samebranch3scalaroutput+owned128pipepressurecontrol sourcelease, noexec/product/pin/limit changes/no7136replay. Nativeoracle da70b272/135 held; Rootinit/actualroles/permissions/restart/retire/image/release/full6 OPEN.'
}.items():
    hits = [i for i, row in enumerate(rows) if row.startswith('| ' + title + ' |')]
    assert len(hits) == 1
    rows[hits[0]] = f'| {title} | Root01a187fc / UID source / E11 tests / Recon review / win-naji | {state} |\n'
s = ''.join(rows)
lines = s.splitlines(keepends=True)
replacements = {
    '- عميل اقتران Root وربط القرار بنفس الطلب المعروض': '- عميل اقتران Root وربط القرار بنفس الطلب المعروض محفوظ في23c0a3ac9، ونجحت له٩٨ حالة تشغيلية فعلًا. الفحص الشامل ما زال أحمر بسبب أربعة استدعاءات قديمة في فحوص الصحة؛ إصلاحها الصغير محفوظ وسيُفحص على نسخته الجديدة. مراجعة مصدر الاقتران المستقلة جارية، والتشغيل بصلاحيات Root والنشر والقبول باقيان.\n',
    '- فحص الخزنة الموسع انتهى على الجزأين:': '- فحص الخزنة الموسع سجل٧٬١٣٦ نجاحًا و١٤ إخفاقًا وحالة تخطٍ معتمدة في كل جزء؛ ثم نجحت الحالات الـ١٤ المصححة وحدها على النسخة الجديدة. النتيجة الشاملة السابقة ما زالت حمراء، وسبب رفض سعة الملفات فيها لم يثبت؛ التالي قياس الأرقام وضابط ضغط بملفات مملوكة للفحص. أوامر الخزنة اجتازت مراجعة المصدر، والقياسات والتشغيل الفعلي والقبول باقيان.\n'
}
for prefix, replacement in replacements.items():
    hits = [i for i, line in enumerate(lines) if line.startswith(prefix)]
    assert len(hits) == 1
    lines[hits[0]] = replacement
s = ''.join(lines)
assert hf.read_bytes() == before
hf.write_text(s, encoding='utf-8', newline='\n')
for args in (['diff', '--check'], ['add', '--', 'docs/HANDOFF.md'], ['commit', '-m', 'Record actual pairing 98 and corrected Route B 14 runtime results'], ['push', 'origin', 'main']):
    subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=R, check=True)
print('ACTUAL98_AND14_ARCHIVED_RECORDED_PUSHED', sha)
