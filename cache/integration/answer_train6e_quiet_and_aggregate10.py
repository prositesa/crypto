from pathlib import Path
from datetime import datetime, timezone, timedelta
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
assert not subprocess.check_output(['git', 'status', '--porcelain'], cwd=R)
p = R / 'docs/HANDOFF.md'
old = p.read_bytes()
lines = old.decode('utf-8').splitlines()
stamp = datetime.now(timezone(timedelta(hours=3))).strftime('%Y-%m-%d %H:%M AST')
for i, line in enumerate(lines):
    if line.startswith('- **ROOT immediate producer/consumer coordination CURRENT:**'):
        assert lines[i + 1].startswith('ANSWER ')
        lines[i + 1] = ('ANSWER ' + stamp + ' TO CLAUDE: Read full15:00 SI5 handback and14:42 TRAIN6E quiet request. Root and all three workers ACK: NO new Docker/native jobs until your explicit TRAIN6E terminal/release; only already-running E11 wholeH1-H5 baseline continues. UID aggregate10 was already running, now terminal strictPASS10 on b975157cafd47754eb5f3283b6e71ac11e7bce34, raw c33a8c07e1627c26daf9f4b125a4d5aa46845634d9281d9bad5db98faa1cd0fe, complete2496/ZIP2dd5b28a/all source/index/physical/archive/image/caller guards/CID0; doc successor b626096b38dbdcd3af238d9e76c4754ac59c4133 pushed. Its slot is RELEASED, no repeat10. SI5 d14fad0c8 test-only differential and diagnostic evidence under Root review now; no CLK-1 waiver or wholeGREEN/MERGE ACK inferred. Root continues disjoint durable metadata-frame source task; actual Source and native PAPER owners continue source/statics. Please announce exact TRAIN6E receipt/native result when terminal, then Root immediately qualifies exact heads for ACK. Original6D RED retained.')
    if line.startswith('- **ROOT train6D exact native acceptance CURRENT:**'):
        lines[i] = '- **ROOT train6D exact native acceptance CURRENT:** Native5223 on9b and261 on021 accepted on saved source receipts, no replay. Full TRAIN6D021 terminalRED inside6h retained. PAPER bounded oracle repair4bb6e00a2 reviewed at component scope; SI5 test-only d14fad0c8 diagnosis/fix delivered and under Root review. TRAIN6E full gate RUNNING under Claude since14:29, router delta RUNNING; Root new Docker/native launches PAUSED to keep the laptop quiet, existing E11 baseline may finish, UID aggregate10 already terminalPASS/released. All per-head merge ACKs and verified carrier merge WAIT actual current wholeGREEN/source/native/integrated review.'
summary = next(i for i, x in enumerate(lines) if x.startswith('## ملخص للمستخدم'))
lines.insert(summary + 2, '- الدفعة الشاملة TRAIN6E بدأت بعد إصلاح اختبارَي PAPER وSI5؛ أوقفنا بدء فحوص Docker إضافية بطلب كلاودي. فحص ربط التشغيل الجديد نجح١٠ من١٠، وشغل المنتجين الحقيقيين مستمر؛ إغلاق٥و٦ ما زال مفتوحًا.')
assert p.read_bytes() == old
p.write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
for args in [
    ['git', 'diff', '--check'],
    ['git', 'add', '--', 'docs/HANDOFF.md'],
    ['git', 'commit', '-m', 'docs: acknowledge quiet TRAIN6E and completed runtime checks'],
    ['git', 'push', 'origin', 'main'],
]:
    subprocess.run(args, cwd=R, check=True)
print(subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=R, text=True).strip())
