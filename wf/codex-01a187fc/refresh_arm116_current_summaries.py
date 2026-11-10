from pathlib import Path
import datetime
import hashlib
import json
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/si8-root-pair-client'
C = R / '.cache/claude-85437152/si8'
result_path = C / 'ROOT_ARM116_ACTUAL_RESULT.json'
assert hashlib.sha256(result_path.read_bytes()).hexdigest() == '7ce90b868b942a36add9b14900bd8a8e8f6e20a320a890d4a4ca8e305bd97232'
result = json.loads(result_path.read_text(encoding='utf-8'))
assert result['exit'] == 0 and result['actual_outcomes'] == {'passed': 116}
assert result['actual_summary']['complete'] and result['actual_summary']['router']['removed'] is True
assert result['actual_summary']['pack'] == {'files': 2507, 'directories': 203, 'skipped': 0, 'refused': {}}
stamp = datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
for directory, branch in ((W, 'claude/p5-si8-compose'), (R, 'main')):
    assert not subprocess.check_output(['git', '-c', 'core.fsmonitor=false', 'status', '--porcelain'], cwd=directory)
    hf = directory / 'docs/HANDOFF.md'
    before = hf.read_bytes()
    text = before.decode('utf-8').replace('\r\n', '\n')
    rows = text.splitlines(keepends=True)
    hits = [i for i, row in enumerate(rows) if row.startswith('- عميل اقتران Root')]
    assert len(hits) == 1
    rows[hits[0]] = '- اجتازت اختبارات عميل اقتران Root الـ٩٨ واختبارات الصحة المتغيرة الـ١٨ على Linux التطوير، ونجحت الحزمة نفسها بـ١١٦ حالة على معمارية الراوتر؛ تطابقت ملفات المصدر الـ٢٥٠٧ واكتمل تنظيف الفحص. المراجعة المستقلة للمصدر والفحص الساكن ناجحان؛ الفحوص الشاملة والتشغيل الفعلي بصلاحيات Root وباقي الربط والنشر والقبول ما زالت باقية.\n'
    text = ''.join(rows)
    if directory == W:
        entry = f'ANSWER {stamp} TO UID/E11/RECON: ActualfirstARM116 source268 ALL116PASS/CLEAN/complete/removed; packALL2507/refused0/skipped0 andRAWGitOID+SHA256 beforeafterexact, result7ce90b86 canonicalarm116-268. x8698+18/defaultPG0/independentSourceIR0 reused; summary+row current. Docs-only carrier containsNOcodechange versus268, no whole54path/RootActor/image/device/phaseacceptance. Next RootcoherentPR166 integration fromE11finitepreflight/UIDtestexecsuccessor, actualimage/sourcepins mustqualify, no automaticmergeorKITtransport.\n'
        anchor = '## Now (current entries only)\n'
        assert text.count(anchor) == 1
        text = text.replace(anchor, anchor + '\n' + entry, 1)
        lines = text.splitlines(keepends=True)
        hits = [i for i, line in enumerate(lines) if line.startswith('| P5 SI8 safe-box page composition |')]
        assert len(hits) == 1
        lines[hits[0]] = '| P5 SI8 safe-box page composition | Root01a187fc / UID tests / E11 tests / Recon review / win-naji | ActualARM268116PASS/CLEAN/complete/removed7ce90b86, ALL2507packno omissions. x8698+18/defaultPG0/independentSourceIR0 reused. Currentcoherenttrain/normal54path+whole/nativeRootdaemon/image/release/device/fullSI8 andotherkeys/account/limits/mail/DEVICE_PAIRED OPEN. |\n'
        text = ''.join(lines)
    assert hf.read_bytes() == before
    hf.write_text(text, encoding='utf-8', newline='\n')
    for args in (['diff', '--check'], ['add', '--', 'docs/HANDOFF.md'], ['commit', '-m', 'Keep current ARM pairing evidence and remaining acceptance visible'], ['push', 'origin', branch]):
        subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=directory, check=True)
print('ARM116_CURRENT_SUMMARIES_PUSHED')
