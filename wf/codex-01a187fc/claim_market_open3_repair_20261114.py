from pathlib import Path
import hashlib
import json
import subprocess
from datetime import datetime, timezone

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p6-public-market-stream'
H = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/portal-http-runtime-next-v1'
E = H / 'public-market-sse-open3-repair-author-v1'
def git(*args):
    return subprocess.check_output(['git', *args], cwd=W).decode('utf-8').strip()
sha = lambda b: hashlib.sha256(b).hexdigest()
assert git('branch', '--show-current') == 'codex/p6-public-market-stream'
assert git('rev-parse', 'HEAD') == '842ab6cf3ea4db8b4269b96d79daa2062600bb7d'
assert not git('status', '--porcelain')
claim_bytes = (H/'public-market-sse-open3-repair-claim-v1/CLAIM.json').read_bytes()
assert sha(claim_bytes) == 'ac77b4a399856b91f450937568cdf4cdf5e88ab918839c6fa38afc5fdcc49b29'
claim = json.loads(claim_bytes)
review = H/'integrated-review-v1/MARKET200_PRODUCTION6_SOURCE_REVIEW.json'
assert sha(review.read_bytes()) == claim['review_sha256']
assert not E.exists()
raw = {p: (W/p).read_bytes() for p in claim['before_source7']}
assert {p: sha(b) for p,b in raw.items()} == claim['before_source7']
hf = W/'docs/HANDOFF.md'
before = hf.read_bytes()
text = before.decode('utf-8')
lines = text.splitlines()
now = 'ANSWER P6-MARKET-CORE-TRANSPORT CURRENT'
row = '| P6 original Core market subscription transport |'
assert sum(x.startswith(now) for x in lines) == 1
assert sum(x.startswith(row) for x in lines) == 1
summary = '- المرحلة٦ مفتوحة. إصلاح تهيئة اختبار المنشئ منشور وبوابتُه تعمل؛ ستعاد الحالات الـ١٤ وحدها بعد تحرير نافذة المرحلة٥. مراجعة نقل السوق سجلت ثلاث وصلات محددة قبل التفويض والتنظيف، وأُسند إصلاحها في ملفين. مراجعة مصدر النشر المصحح انتهت مع بقاء التحقق التشغيلي؛ مخطط السوق والربط ومسارPAPER والقبول الشامل باقية.'
assert lines.count(summary) == 1
updated=[]
for line in lines:
    if line.startswith(now):
        line = now + ' OPEN3 SOURCE2 REPAIR RUNNING / originalSBox Codex win-naji, exact claimac77 and reviewc330 reused. BEFORECODE ownHF-only claim; core.py +test_core_market.py only, source7before9caf/e526/41UNRUN. Fix finite endpoint instance/raw storage/bound-self before dispatch; keep retained physical cleanup usable after unrelated business-source refusal; authenticate selected dynamic cleanup check code/globals/closure before call. Append genuine active Core/Hub controls; old41 bodies/payload/oracles and other5Domain/Rootarch2/app-security fixed. Static/runtime NOTYETRUN for repair. NEXT coherent source2/static/inverse/freeze -> Root independentreview/scanner/architecture/currentPG/runtime afterP5window. No native/HTTP/fullL12/full6 acceptance.'
    elif line.startswith(row):
        line = row + ' originalSBox / Codex source2 repair / win-naji; [Draft200](https://github.com/prositesa/crypto/pull/200) | RUNNING beforecode ownHFclaim; source7beforee526/CP9caf/41UNRUN, reviewc330 OPEN3. core+testonly/other5Domain+Rootarch2+HTTPheld. NEXT boundedfix/genuinecontrols/static2/inverses/freeze then Rootqualification. Full6OPEN. |'
    elif line == summary:
        line = '- المرحلة٦ مفتوحة. بدأ إصلاح ملاحظات نقل السوق الثلاث في ملفين فقط: حراسة مالك نقطة الاتصال قبل الاستدعاء، وإبقاء التنظيف الفعلي متاحًا عند فساد منطق العمل، وتوثيق أصل فاحص التنظيف الداخلي. الحالات السابقة الـ٤١ ثابتة ولم تُشغّل؛ التحقق التشغيلي والمخطط والربط والقبول الشامل باقية.'
    updated.append(line)
after = ('\r\n'.join(updated)+'\r\n').encode('utf-8')
assert hf.read_bytes() == before
E.mkdir()
for p,b in raw.items():
    q=E/'before-source7'/p; q.parent.mkdir(parents=True,exist_ok=True); q.write_bytes(b)
proof={'at':datetime.now(timezone.utc).isoformat(),'claim_sha256':sha(claim_bytes),'review_sha256':sha(review.read_bytes()),'head_before':git('rev-parse','HEAD'),'sources_before':claim['before_source7'],'source2_only':claim['source_paths2'],'all41_runtime':'UNRUN','all7_before_exact':True,'handoff_before':sha(before),'handoff_after':sha(after)}
(E/'OWN_BEFORE_CODE_CLAIM.json').write_bytes((json.dumps(proof,indent=2)+'\n').encode('utf-8'))
hf.write_bytes(after)
subprocess.run(['git','add','--','docs/HANDOFF.md'],cwd=W,check=True)
subprocess.run(['git','commit','-m','docs(p6): claim bounded market transport origin repairs'],cwd=W,check=True)
subprocess.run(['git','push','origin','HEAD'],cwd=W,check=True)
assert git('ls-remote','origin','refs/heads/codex/p6-public-market-stream').split()[0] == git('rev-parse','HEAD')
assert not git('status','--porcelain')
assert {p: (W/p).read_bytes() for p in raw} == raw
print(json.dumps({'head':git('rev-parse','HEAD'),'claim':str(E/'OWN_BEFORE_CODE_CLAIM.json'),'sha256':sha((E/'OWN_BEFORE_CODE_CLAIM.json').read_bytes()),'source7_exact':True}))
