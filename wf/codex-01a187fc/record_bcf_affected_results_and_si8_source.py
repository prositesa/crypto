from pathlib import Path
import datetime
import hashlib
import json
import shutil
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
B = R / '.cache/p6-full-closure/claude-si9-operating-inventory-20261109/route-b'
records = []
for leg, dirname in [('A', 'run-routeb-bcf-current'), ('B', 'run-routeb-bcf-affected-B')]:
    label = 'PRE-SI9B-BCFDEB5B-' + leg
    base = R / '.claude/worktrees' / dirname / '.cache/linux-gate' / label
    run = base / 'run-0001'
    summary = json.loads((run / 'summary.json').read_text(encoding='utf-8'))
    receipt_path = R / '.cache/integration/receipts' / (label + '.json')
    receipt = json.loads(receipt_path.read_text(encoding='utf-8'))
    assert receipt['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED' and receipt['exit'] == 1
    assert receipt['before']['head'] == receipt['after']['head'] == 'bcfdeb5b693ce5e25fe0ed7d8bd30f6b1b6510b3'
    outcomes = summary['steps']['pytest-' + leg]['report']['outcomes']
    assert outcomes == {'failed': 14, 'passed': 7136, 'skipped': 1}
    assert summary['verdict'] == 'RED' and len(summary['findings']) == 15
    dest = B / 'bcf-affected-results' / leg
    dest.mkdir(parents=True, exist_ok=True)
    sources = {p.name: p for p in run.iterdir() if p.is_file()}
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
    failures = summary['steps']['pytest-' + leg]['report']['failures']
    records.append({'leg': leg, 'label': label, 'source': receipt['before']['head'], 'identity': receipt['identity'], 'outcomes': outcomes, 'findings_count': 15, 'actual_test_failures': 14, 'seconds': summary['steps']['pytest-' + leg]['seconds'], 'failure_ids': [item['id'] for item in failures], 'archive': str(dest), 'files': manifest})
assert records[0]['failure_ids'] == records[1]['failure_ids']
report = {'format': 'root.si9b.current-affected-bcf.actual-results.v1', 'actual': records, 'verdict': 'RED_BOTH_LEGS_NOT_ACCEPTED', 'source_owner': 'UID sameclaude/p6-si9-routeb; frozenfixture/FDmeasurement successore36a packet479b5082', 'classification': 'One UTF8 architecture case identifies3ASCII writes;11actualDATA fixtures/log mutation subjects need exactacceptedstaging/framedpayload;2Step4 bootstrapFD_HEADROOM remain actual causeUNKNOWN. Teststage exit addsonefinding, not15testfailures.', 'next': 'Currente36a focusedfailed12 plus2Step4measurementonly, no7136passed replay/no limits/pins/guards relaxed. Originalnativeoracle/control bytes da70b272/135 exactbcf. Product/final/phase/operator acceptance OPEN.'}
target = B / 'ROOT_BCF_AFFECTED_ACTUAL_A_B_RESULT.json'
assert not target.exists()
target.write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8', newline='\n')
sha = hashlib.sha256(target.read_bytes()).hexdigest()
pair = json.loads((R / '.cache/claude-85437152/si8/ROOT_PAIR_CLIENT_SOURCE_WIP.json').read_text(encoding='utf-8'))
assert pair['head'] == '23c0a3ac92648e9d03ecd67356ee385f11d98685'
stamp = datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
entry = f'ANSWER {stamp} TO UID/E11/RECON: ACTUAL currentbcf61path normalx86A/B BOTH RED/CLEAN/sourceheld: EACH7136PASS1approvedSKIP14testFAIL +stepexit=15findings (NOT15testfailures). Bothsame14IDs, fullraw/summary/receipts byteverifiedcanonical bcf-affected-results, result{sha}. SourceOwnerUID e36a frozenpacket479b5082 TEST-only UTF8/stagedacceptedtransfer/framedhostilemutation corrections; native/controlbytesda70b272/135 EXACTbcf, original7136passes retained/noreplay. TwoactualStep4 FD_HEADROOM unresolved, measurechildsoft/hard/openFDCOUNT+originalstderr beforebootstrap ONLY, no FDclose/limit/pin/selftestchange. KIT2adc source-onlyCLOSED0 24faa66c/b5c notoperatorready/currentgatered. SI8 Root personallyauthoredclient+UIDSQL+E11tests SOURCE_WIP23c0a3ac9 PUSHED,6staticGREEN/MF2hashes+1newmember/Kernel8aaunchanged;11server+86client runtimeUNRUN. Exactsamebranch23c mechanicalcurrentPG delegatedE11, no image/deploy/realdevice/phasegrant. Recon P5 big18 actual4coldPASS14preP4setupFAIL12teardownevents preserved; COST-onlyOFF singlefailedmeasurement sourcee6 PG0 remainsOPEN1maskownership untiltinyfix, no newproductClock/quality/copy/TCP tuning. Root ordinaryDocker/natives FREEexceptdeclarednewjobs, ProtectedSI9windowNOTOPEN/no usercommand. Full5/6OPEN.\n'
hf = R / 'docs/HANDOFF.md'
before = hf.read_bytes()
s = before.decode('utf-8').replace('\r\n', '\n')
anchor = '## Now (current entries only)\n'
assert s.count(anchor) == 1
s = s.replace(anchor, anchor + '\n' + entry, 1)
rows = s.splitlines(keepends=True)
states = {
    'P6 SI9 init, binding verifier, sbox health, ADV-12 key owners': 'Exactbcf normal61pathA/B terminalEACH7136P1approvedskip14F/CLEAN; REDnotready. UIDe36a testfixtureUTF8/staging/log corrections frozen; originalnative/helper/controlbytesda70b272/135 unchanged. Root focusedfailed12 andStep4FD_HEADROOM2scalarmeasurement next/no7136replay. ActualRootinit/roles/permissions/restart/retire/image/release/full6 OPEN.',
    'P5 SI8 safe-box page composition': 'Rootclient+UIDSQL+E11tests SOURCE_WIP23c0a3ac9 clean/PUSHED on sameclaude/p5-si8-compose;6staticGREEN,MF2hashes+1newmember,Kernelunchanged.11server+86client runtimeUNRUN/currentPGRootdelegatedE11. No actualRoot/daemon admission/image/device/deploy/phaseacceptance. Laterkeys/account/limits/mail/DEVICE_PAIRED stillOPEN.'
}
for title, state in states.items():
    hits = [i for i, row in enumerate(rows) if row.startswith('| ' + title + ' |')]
    assert len(hits) == 1
    rows[hits[0]] = f'| {title} | Root01a187fc / UID source / E11 tests-review / win-naji | {state} |\n'
s = ''.join(rows)
old_prefix = '- ضوابط مصدر الخزنة: نتيجة ٦٠ نجاحًا وإخفاق واحد محفوظة؛'
summary_rows = s.splitlines(keepends=True)
hits = [i for i, row in enumerate(summary_rows) if row.startswith(old_prefix)]
assert len(hits) == 1
summary_rows[hits[0]] = '- فحص الخزنة الموسع انتهى على الجزأين: ٧٬١٣٦ نجاحًا و١٤ إخفاقًا وحالة تخطٍ معتمدة في كل جزء؛ النتيجة ما زالت حمراء. تصحيح تجهيزات النقل والسجلات والترميز محفوظ؛ قياس سبب رفض سعة الملفات في حالتين باقٍ، دون تغيير حدود المنتج أو إعادة الناجح. أوامر الخزنة نفسها اجتازت مراجعة المصدر، والقياسات والتشغيل الفعلي والقبول باقيان.\n'
s = ''.join(summary_rows)
summary = '## ملخص للمستخدم (Arabic summary for the user)\n\n'
assert s.count(summary) == 1
s = s.replace(summary, summary + '- عميل اقتران Root وربط القرار بنفس الطلب المعروض صار كودًا محفوظًا ومرفوعًا في23c0a3ac9؛ الفحوص الساكنة للملفات الستة ناجحة، و٩٧ حالة تشغيلية جديدة لم تُنفذ بعد. لا نشر أو قبول كامل من هذا الإنجاز الجزئي.\n\n', 1)
assert hf.read_bytes() == before
hf.write_text(s, encoding='utf-8', newline='\n')
for args in (['diff', '--check'], ['add', '--', 'docs/HANDOFF.md'], ['commit', '-m', 'Record complete affected results and preserve new SI8 pairing source'], ['push', 'origin', 'main']):
    subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=R, check=True)
print('BCF_ACTUAL_RESULTS_AND_SI8_WIP_RECORDED', sha)
