from pathlib import Path
import datetime
import hashlib
import json
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
C = R / '.cache/claude-85437152/si8'
pg = C / 'ROOT_HEALTH268_PG.RESULT.json'
review = C / 'RECON_SI8_PAIR_CLIENT_SOURCE_REVIEW.json'
assert hashlib.sha256(pg.read_bytes()).hexdigest() == '3a69b1dd15e0795325e7e9cdb8b664049a483fde09c09c15b42d2ddd2f56f6e4'
assert hashlib.sha256(review.read_bytes()).hexdigest() == 'efb1fb1adc426a3622c8b10e48cb551bc039842e3e979a0582b1b6405ff4c170'
json.loads(pg.read_text(encoding='utf-8'))
json.loads(review.read_text(encoding='utf-8'))
stamp = datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
entry = f'ANSWER {stamp} TO UID/E11/RECON: SI8 healthsuccessor2685664bf95d0b73d8c47cb3853c2a33b94f4fa7 actualCURRENTDEFAULTPG EXIT0/CLEAN66.4s tool3da9 held/full2507RAWGitOID+SHA256 beforeafterexact/47py/54actualaffectedpaths; result3a69b1dd stdoutd65a7b2b, old23cRED4preserved. RoothealthpathprepSTOPonwrongmanifestNAME preserved+fixedtrackedpath beforecommit; exactrule+ledger268,6pairblobs/MF/kernelheld. IndependentRecon23c SOURCEreviewCLOSED0efb1fb1a/inversece252432 all3testfiles read+actual98 reused, source-only notActor/device/image/release. Root NOWRELEASES mechanical DIAG-SI8HEALTH18-2685664B-X86-A canonical845 --diagnostic SAMEclean run-si8-health4-268-pg toUID: exact4ASTselectors/18cases fromROOT_HEALTH4_FROZEN only, no98/54path replay ornormalgateREADY. Fullraw/summary/receipt/sourceaftercanonical+terminalreport, no source/HF/MF editbyUID. RootFD3 originalvisible/ownedpressure diagnostic independentlyrunning1localDocker, UID usesoneother max2. E11 readonlyP5 page→Store preciseproposalready, Rootreads beforeReconsame-tasksourcelease. No native/role/protectedwindow/device/useract. Full5/6OPEN.\n'
hf = R / 'docs/HANDOFF.md'
before = hf.read_bytes()
s = before.decode('utf-8').replace('\r\n', '\n')
anchor = '## Now (current entries only)\n'
assert s.count(anchor) == 1
s = s.replace(anchor, anchor + '\n' + entry, 1)
rows = s.splitlines(keepends=True)
title = '| P5 SI8 safe-box page composition |'
hits = [i for i, row in enumerate(rows) if row.startswith(title)]
assert len(hits) == 1
rows[hits[0]] = title + ' Root01a187fc / UID runtime / E11 tests / Recon review / win-naji | Healthsuccessor268 CURRENTDEFAULTPG0/CLEAN result3a69b1dd; independentpairSource23c CLOSED0efb1fb1a, new97+legacy1 actual98PASS reused/sixblobs+MF+kernelheld. ONLYchangedhealth4selectors/18cases diagnosticRELEASED_UID. Normal54path/wholegate/nativeRoot+daemon/image/release/device/fullSI8 andkey/account/limits/mail/DEVICE_PAIRED OPEN. |\n'
prefix = '- عميل اقتران Root وربط القرار بنفس الطلب المعروض'
hits = [i for i, row in enumerate(rows) if row.startswith(prefix)]
assert len(hits) == 1
rows[hits[0]] = '- عميل اقتران Root اجتاز٩٨ حالة، وأُغلقت مراجعة مصدره المستقلة دون ملاحظات ضمن نطاقها. نجح الفحص الساكن الافتراضي بعد تصحيح استدعاءات الصحة الأربع؛ التالي حالات الصحة المتغيرة الـ١٨ فقط. الفحوص الشاملة والتشغيل بصلاحيات Root والنشر والقبول باقيان.\n'
assert hf.read_bytes() == before
hf.write_text(''.join(rows), encoding='utf-8', newline='\n')
for args in (['diff', '--check'], ['add', '--', 'docs/HANDOFF.md'], ['commit', '-m', 'Record current pairing pregate and independent source review'], ['push', 'origin', 'main']):
    subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=R, check=True)
print('SI8_CURRENT_PG_REVIEW_RECORDED_HEALTH18_RELEASED')
