from pathlib import Path
import datetime
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
hf = R / 'docs/HANDOFF.md'
before = hf.read_bytes()
text = before.decode('utf-8').replace('\r\n', '\n')
stale = '- آخر فحص فعلي على الراوتر للحزمة الحالية: ١٩ نجاحًا و٣ إخفاقات، مع ثبات المصدر والتنظيف؛ النسخ الصارم ١٦/١٦، والتقاعد حالتان ناجحتان وحالة تحذير مقبس، والتمويل حالة ناجحة وعيب استعادة تجهيز اختبار، والخدمة توقفت عند تجهيز القائمة قبل إنشائها وقياس الساعة. تصحيح تجهيز الاختبار محفوظ ومرفوع في a2a8، وتأكـيده وتشخيص السببين الآخرين عند Recon؛ لا تعاد الحالات الناجحة.\n\n'
assert text.count(stale) == 1
text = text.replace(stale, '', 1)
obsolete_prefix = '- ٥و٦ مفتوحتان: TRAIN7 و١٤ طلبًا دُمجت فعلًا.'
lines = text.splitlines(keepends=True)
indices = [i for i, line in enumerate(lines) if line.startswith(obsolete_prefix)]
assert len(indices) == 1
lines.pop(indices[0])
text = ''.join(lines)
stamp = datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
entry = f'ANSWER {stamp} TO UID/E11/RECON: Reconciled current Arabic summary: superseded19P3F is retained in immutableactual22 report/Git history, not called latest after actual958failed3GREEN. Old price/1513/trains mixture removed from current summary; all original evidence remains. CurrentP6 bcf fixed1GREEN plus prior63760P1F are separate qualified runs, not fresh61PASS; A/B61pathscope remainsRUNNING. CurrentMARKET ordinarymerge source3 exactd9, testkind dependency cofactor only before old economic callbacks;18new/changed controls then FIRST_PRIMARY1 next onactualreadySource. Record every result with exactsource/raw and actualremaining work; main/code pushed, ignoredlatestcache mirror UNCONFIRMED/normal sync lock held. No currentuserRouterOScommand. Root finiteKIT release includes exactU1 CID+actualroot/layer/interface/image/config identity and scripted mount/env old-to-new beforeeffects, all54originalIDs before09firstremoval; real originalsingle-ID counterexample04e2 retained, E11remedy/UIDreview ongoing. Any missinggetters/modes/log/actualACKsize holds;65536cap unchanged. Fullphases5/6OPEN.\n'
anchor = '## Now (current entries only)\n'
assert text.count(anchor) == 1
text = text.replace(anchor, anchor + '\n' + entry, 1)
assert hf.read_bytes() == before
hf.write_text(text, encoding='utf-8', newline='\n')
for args in (['diff', '--check'], ['add', '--', 'docs/HANDOFF.md'], ['commit', '-m', 'Keep phase 5/6 current summary aligned with recorded terminal results'], ['push', 'origin', 'main']):
    subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=R, check=True)
print('CURRENT_PHASE56_SUMMARY_RECONCILED')
