from pathlib import Path
import datetime
import hashlib
import json
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/si8-root-pair-client'
C = R / '.cache/claude-85437152/si8'
HEAD = '2685664bf95d0b73d8c47cb3853c2a33b94f4fa7'
path = C / 'ROOT_HEALTH18_ACTUAL_RESULT.json'
assert hashlib.sha256(path.read_bytes()).hexdigest() == '901b04adbf632541ce8996c184c4ffbf7ecfbdd907f798ee2bf5e970fa3ea39d'
result = json.loads(path.read_text(encoding='utf-8'))
assert result['head'] == HEAD and result['exit'] == 0
assert result['actual']['steps']['pytest-A']['report']['outcomes'] == {'passed': 18}
assert result['receipt']['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED'
assert subprocess.check_output(['git', '-c', 'core.fsmonitor=false', 'rev-parse', 'HEAD'], cwd=W).decode().strip() == HEAD
assert not subprocess.check_output(['git', '-c', 'core.fsmonitor=false', 'status', '--porcelain'], cwd=W)
stamp = datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
for directory, branch in ((W, 'claude/p5-si8-compose'), (R, 'main')):
    hf = directory / 'docs/HANDOFF.md'
    before = hf.read_bytes()
    text = before.decode('utf-8').replace('\r\n', '\n')
    entry = f'ANSWER {stamp} TO UID/E11/RECON: ACTUAL DIAG-SI8HEALTH18-2685664B-X86-A 18PASS/CLEAN/0.25spytest1.6sstep/removed, full2507RAWGitOID+SHA256 beforeafterexact, source268 held/canonicalhealth18-268 fullarchive, result901b04ad. Current268 defaultPG0/CLEAN3a69b1dd and independentpairSource23cCLOSED0efb1fb1a retained; actual23c97new+legacy1=98PASS reused NOreplay. No freshcombined116 ornormal54path/wholeGREEN claim. Sixpairblobs/MF/kernelheld and healthoriginalassertions/30+10+30+30 unchanged. Nextcurrentcoherenttrain/required54affected+whole/nativeRootdaemon/image/release withotherSI8producers, not mergeREADY. RootFD3 actual3PASS14/14/270 boundedmechanismonly, historicalwholeFDcauseUNKNOWN; preciseexecproposalpendingUID. P5 realpageclient→Store DATAproposalE11 pendinglease beforeRecoedit, no newperf/Clock/product tuning. Source/HF ordinarypushed; ignoredlatestcachemirrorUNCONFIRMED normalLOCK_HELD. Full5/6OPEN.\n'
    anchor = '## Now (current entries only)\n'
    assert text.count(anchor) == 1
    text = text.replace(anchor, anchor + '\n' + entry, 1)
    rows = text.splitlines(keepends=True)
    title = '| P5 SI8 safe-box page composition |'
    hits = [i for i, row in enumerate(rows) if row.startswith(title)]
    assert len(hits) == 1
    rows[hits[0]] = title + ' Root01a187fc / UID runtime / E11 tests / Recon review / win-naji | Source268 health18 actualPASS/CLEAN901b04ad/defaultPG0 3a69b1dd. Pair6blobs23c exact/independentSourceCLOSED0efb1fb1a/98actualPASS reused. No normal54path/whole/nativeRootdaemon/image/release/device acceptance; currentcoherenttrain+otherkeys/account/limits/mail/DEVICE_PAIRED/fullSI8 OPEN. |\n'
    prefix = '- عميل اقتران Root'
    hits = [i for i, row in enumerate(rows) if row.startswith(prefix)]
    assert len(hits) == 1
    rows[hits[0]] = '- عميل اقتران Root اجتاز٩٨ حالة، وأُغلقت مراجعة مصدره المستقلة دون ملاحظات ضمن نطاقها. ونجحت حالات الصحة المتغيرة الـ١٨ بعد تصحيح حدود تشغيل العمليات، مع نجاح الفحص الساكن الافتراضي. تبقى فحوص التجميع الشاملة والتشغيل بصلاحيات Root وباقي الربط والنشر والقبول.\n'
    assert hf.read_bytes() == before
    hf.write_text(''.join(rows), encoding='utf-8', newline='\n')
    for args in (['diff', '--check'], ['add', '--', 'docs/HANDOFF.md'], ['commit', '-m', 'Record changed health 18 actual pass and retained pairing evidence'], ['push', 'origin', branch]):
        subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=directory, check=True)
    if directory == W:
        assert subprocess.check_output(['git', '-c', 'core.fsmonitor=false', 'diff', '--name-only', HEAD, 'HEAD'], cwd=W).decode().splitlines() == ['docs/HANDOFF.md']
        carrier = subprocess.check_output(['git', '-c', 'core.fsmonitor=false', 'rev-parse', 'HEAD'], cwd=W).decode().strip()
        (C / 'ROOT_HEALTH18_HANDOFF_CARRIER.json').write_text(json.dumps({'carrier': carrier, 'source': HEAD, 'only_changed_path': 'docs/HANDOFF.md', 'actual_result_sha256': '901b04adbf632541ce8996c184c4ffbf7ecfbdd907f798ee2bf5e970fa3ea39d'}, indent=2) + '\n', encoding='utf-8', newline='\n')
print('SI8_HEALTH18_ACTUAL_SOURCE_AND_MAIN_RECORDED')
