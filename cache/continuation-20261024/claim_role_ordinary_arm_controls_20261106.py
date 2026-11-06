from pathlib import Path
import json
import runpy
import subprocess

ROOT=Path('C:/Users/NSDAA/CRYPTO')
BASE=ROOT/'.cache/p6-full-closure/sbox-role-installed-cohort-20261106'
claim={
    'status':'FIRST_ORDINARY_TARGET_CHECKS_CLAIMED_BEFORE_DISPATCH',
    'owner':'Root01a187fc / P6 author / win-naji',
    'source':'031e1b51ecc77c12d1452e9e87f06e7ae875b205',
    'scope':'Only already frozen six new functions/eleven literal ordinary control cases from captured-exec remedy. First native ARM ordinary run; no completed test replay and no installed Root role acceptance.',
    'route':'Original scripts/linux_gate.py router-pytest --leg A through actual registered031 source checkout. trader-test .3 only, original shared target lock; if busy retain BUSY without force/cancel/sweep override. No .2, emulation, product image or RouterOS action.',
    'reason':'All six original Docker slots remain occupied by Claude full gates. Keep original queued x86 old4/new11 and Root peer5 intact. Router is a separate required native target, not a seventh Docker slot.',
    'proof':'Validate selectors and reserved parametrization names against immutable031, record actual filtered pack count and original skip disclosure, source/image/archive identity before and after, strict target result and native run removal. No source/HEAD edit while queued x86 guards hold.',
    'held':'Installed-role privileged purpose remains held until host capture repair/current-source union qualification. No full gate or phase acceptance from ordinary target checks.'
}
(BASE/'ROOT_FIRST_ORDINARY_ARM_CONTROLS_CLAIM.json').write_text(json.dumps(claim,indent=2)+'\n',encoding='utf-8')
path=ROOT/'docs/HANDOFF.md'
lines=path.read_text(encoding='utf-8').splitlines()
prefix='- **P6 native ARM installed role control CURRENT'
old=next(line for line in lines if line.startswith(prefix))
new=old+' Root also claims P6 author first ordinary eleven-case ARM control run through the original .3 router-pytest and shared target lock; this uses the separate native target while original Docker checks queue, not a seventh Docker slot. Source031 stays unchanged. Actual privileged installed-role admission remains held by host repair. Claim: ROOT_FIRST_ORDINARY_ARM_CONTROLS_CLAIM.json.'
helper=runpy.run_path(str(ROOT/'.cache/continuation-20261024/record_terminal_20261105.py'),run_name='helper')
head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,encoding='utf-8').strip()
helper['update'](ROOT,head,'docs: claim first ordinary role controls on available native target',[(prefix,new)],
    '- ROOT الفحوص الستة الشاملة تشغل خانات اللابتوب. سنفحص الحالات الجديدة أيضًا على حاوية اختبار الراوتر بالطريقة الرسمية، مع بقاء فحوص اللابتوب في طابورها. فحص التشغيل بصلاحياته الفعلية ما زال ينتظر إصلاح أداة المضيف.',cleanup_root_summaries=True)
