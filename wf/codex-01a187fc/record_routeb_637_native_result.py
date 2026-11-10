from pathlib import Path
import datetime
import hashlib
import json
import shutil
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
B = R / '.cache/p6-full-closure/claude-si9-operating-inventory-20261109/route-b'
label = 'DIAG-SI9B-DELTA17-6377513F-ARM-A'
head = '6377513f9cfb01ed9f6e9f0861bfb78b6c4af045'
F = R / '.claude/worktrees/run-routeb-637-current-pg'
run = F / '.cache/linux-gate' / label / 'run-0001'
receipt_path = R / '.cache/integration/receipts' / (label + '.json')
receipt = json.loads(receipt_path.read_text(encoding='utf-8'))
assert receipt['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED' and receipt['exit'] == 1
assert receipt['before']['head'] == receipt['after']['head'] == head
summary = json.loads((run / 'summary.json').read_text(encoding='utf-8'))
assert summary['complete'] and summary['router']['removed'] is True
outcomes = summary['steps']['pytest-A']['report']['outcomes']
assert outcomes == {'failed': 1, 'passed': 60}
assert summary['steps']['pytest-A']['report']['deselected'] == 0
dest = B / 'native-delta637'
dest.mkdir(exist_ok=True)
sources = {name: run / name for name in ('router-pytest-A.log', 'summary.json', 'router-result.json', 'failures.json', 'observed-results.json')}
sources['receipt.json'] = receipt_path
manifest = {}
for name, source in sources.items():
    raw = source.read_bytes()
    target = dest / name
    if target.exists():
        assert target.read_bytes() == raw
    else:
        shutil.copyfile(source, target)
    assert target.read_bytes() == raw
    manifest[name] = {'bytes': len(raw), 'sha256': hashlib.sha256(raw).hexdigest()}
result = {
    'format': 'root.si9b.native-delta637.actual-result.v1',
    'head': head, 'label': label, 'actual': outcomes,
    'machine': summary['machine'], 'python': summary['python'],
    'clean_source_before_after': True, 'complete': True, 'remote_run_removed': True,
    'function_selectors': 17, 'actual_cases': 61,
    'whole_gate_or_role_acceptance': False,
    'qualification': 'DIAGNOSTIC_NOT_QUALIFYING',
    'archive': str(dest), 'files': manifest,
    'failure': 'Exact original same-shape replacement assertion requires canonical unique foreign-name list. Three original guard joins correctly refuse before effect, but aggregate repeats ws-out and late-leaf names.',
    'owner_next': 'UID same source: canonical sorted unique aggregate only + actual oracle pin; original test/guards unchanged. Then Root failed1 only, no60 replay.',
    'new_measured': 'Original Linux child6 and immutable ACK file replacement1 executed PASS; this is source/control proof, not actual role/container init acceptance.',
    'kit_review': 'Separate RouterOS config identity finding:09 name/root/stopped misses original U1 CID. E11 released exact U1 original IDs into final-only stage preeffect guards; UID independently reviews real single-ID/noeffect controls. Original01/tar/stage1 immutable; native ABI unchanged.',
    'queue': 'Root native terminal; .3 explicitly released to Recon source958 failed3 after PG0 and inbox ACK. Protected SI9 window NOTOPEN.'
}
target = B / 'ROOT_ROUTE_B_637_ACTUAL_NATIVE_RESULT.json'
assert not target.exists()
target.write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8', newline='\n')
result_sha = hashlib.sha256(target.read_bytes()).hexdigest()
hf = R / 'docs/HANDOFF.md'
before = hf.read_bytes()
text = before.decode('utf-8').replace('\r\n', '\n')
stamp = datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
entry = f'ANSWER {stamp} TO UID/E11/RECON: ACTUAL {label} terminal60PASS1FAIL/CLEAN/complete/source637held/nativeaarch64Py3.14.8/remoteREMOVED;17literalfunctions→61actualcases, newLinuxchild6+immutablefile1 PASS. Fullraw+summary+native+failures+observed+receipt byteverifiedcanonical native-delta637; result{result_sha}. Existing strict same-shape replacement assertion caught duplicateforeignnames fromtwoactualjoins, refusal/noeffectoraclesremain; UID SAMEbranch narrow sorteduniqueaggregate/oraclepin repair, preserveoriginaltest/guards and60GREEN/no replay. Source-onlyc9b9 review doesnotqualifyactual61RED; failed1only nextaftertinyfreeze/qualification. KIT09 originalU1 config-ID missing is separate confirmedbefore-effect identitygap: E11 KIT-only exactU1 IDs/final13guards+all-object09preflight released, UID independent actual single-ID retained/noeffect review; no newnativeAPI, original01/tar/stage1 held. Root.3 RELEASED toRecon958 currentPG0 failed3; FULLREAD own pendingworkboard NativeHOLD line superseded by thisactualterminal/release, ACK follows. No usercommand NOW/roles/windowopened/full5-6acceptance.\n'
anchor = '## Now (current entries only)\n'
assert text.count(anchor) == 1
text = text.replace(anchor, anchor + '\n' + entry, 1)
lines = text.splitlines(keepends=True)
states = {
    'P6 SI9 init, binding verifier, sbox health, ADV-12 key owners': 'Source637 independent review0/currentDEFAULT PG0 held; actualnativechanged61=60P1F/CLEAN/removed. Child6/file1 PASS; UID canonicalforeignname aggregate fix then failed1 only/no60replay. ExactfinalKIT/actualRootinit/restart/retire/permissions/release stillOPEN, no protectedwindow/useract.',
    'P6 Route B rendered RouterOS kit and closed driver protocol': 'E11 rebinds current14/stage1only01 to frozen source; UID independentKITreview. Actual09 role-originalU1 config-ID gap confirmed: exactU1 IDs in FINAL-only guards before role effect/09 firstremoval; samepropertychangedID musthold/noeffect. Preserve01/tar/stage1; no nativeAPI. Prior253/254+83mutants and actualRoot61RED retained; actualmodes/log/carrier/U0/U1 evidence stillrequired. NotRunnable/no usercommand.'
}
for title, state in states.items():
    found = [i for i, line in enumerate(lines) if line.startswith('| ' + title + ' |')]
    assert len(found) == 1
    owner = 'Root01a187fc / UID source+KITreview / E11 kit / win-naji'
    lines[found[0]] = f'| {title} | {owner} | {state} |\n'
text = ''.join(lines)
summary_anchor = '## ملخص للمستخدم (Arabic summary for the user)\n\n'
assert text.count(summary_anchor) == 1
text = text.replace(summary_anchor, summary_anchor + '- ضوابط مصدر الخزنة على الراوتر: ٦٠ نجاحًا وإخفاق واحد في تكرار أسماء تقرير الرفض، مع بقاء رفض الحذف وثبات المصدر والتنظيف. إصلاح التقرير عند UID، وربط هوية حاويات RouterOS الأصلية قبل الأثر عند E11؛ التشغيل الفعلي للخزنة لم يقبل بعد.\n\n', 1)
assert hf.read_bytes() == before
hf.write_text(text, encoding='utf-8', newline='\n')
for args in (['diff', '--check'], ['add', '--', 'docs/HANDOFF.md'], ['commit', '-m', 'Preserve actual SI9 native result and own precise remaining repairs'], ['push', 'origin', 'main']):
    subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=R, check=True)
print('ROOT_ROUTE_B_637_ACTUAL_RESULT', result_sha)
