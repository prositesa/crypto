from pathlib import Path
import json
import runpy
import shutil
R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p6-attestd-runkinds';C=R/'.claude/worktrees/p6-arch-review-60ab'
A=R/'.cache/continuation-20261024/linux-archives/P6-ROOT-SSH-V3-FIRST-20261106'
api=runpy.run_path(str(R/'.cache/continuation-20261024/record_terminal_20261105.py'))
r=json.loads((A/'P6-ROOT-SSH-V3-NEW15-ARM-result.json').read_text(encoding='utf-8'));assert r['exit']==1 and r['source_archive_identity_held_before_after']
assert r['log_sha256']=='c3bdc0f551a7243c8222fb7d69baa4ceca0fe75f0f36730f23e8f34624b7a94a'
raw=C/'.cache/linux-gate/P6-ROOT-SSH-V3-NEW15-ARM/run-0001';s=json.loads((raw/'summary.json').read_text(encoding='utf-8'))
assert s['router']['removed'] and s['complete'] and s['steps']['pytest-B']['report']['outcomes']=={'failed':5,'passed':10}
dest=A/'router-receipts';dest.mkdir(exist_ok=True)
for f in raw.iterdir():
    if f.is_file():
        p=dest/f.name
        if p.exists():assert p.read_bytes()==f.read_bytes()
        else:shutil.copyfile(f,p)
lines=(R/'docs/HANDOFF.md').read_text(encoding='utf-8').splitlines();prefix='- **P6 Root SSH management continuity residual CURRENT'
state=next(x for x in lines if x.startswith(prefix)).split(':** ',1)[1]
state=state.replace('FIRST new ordinary15 ARM and actual RootFS/postcommit3/dash checks are PENDING;',
 'FIRST new ordinary15 ARM on actual43e1ee00c/full2309ZIPf27117cf is terminal10PASS5FAIL/logc3bdc0f551a7243c8222fb7d69baa4ceca0fe75f0f36730f23e8f34624b7a94a, source+archive before/after held/nativeaarch64Py3.14.8/complete/removedtrue. Actual RootFS/postcommit3/dash checks remain PENDING;')
state+=' CURRENT FAILED5 disposition: factory product2 actually reject at the existing earlier sshd-first guard, mismatch is new fixture regex; three DATA lifecycle cases mislabel already-closed validation probe handles as retained-lifetime directories. No demonstrated production fault in these five. E11 author resumes ONLY WHOLE test_supervisor.py and test_image_supervisor.py from actual43/40a720+3619: use exact existing rejection contract and label transient probe closure separately, preserve all old317+new361 Assert AST, original lifetime cleanup assertion/budgets and production c799/4108765e untouched. Root IR before adoption; run only failed5 with explicit literal param-ID AST validation, no10 replay. No waiver/current15 GREEN/factory/phase upgrade.'
repls=[(prefix,prefix+' (Root01a187fc / e11_integrated_review / win-naji):** '+state),
 ('| P6 Root SSH management continuity residual |','| P6 Root SSH management continuity residual | Root01a187fc / e11_integrated_review / win-naji | '+state+' |')]
summary='- ROOT أول فحص للإصلاح على الراوتر انتهى بـ١٠ نجاحات و٥ إخفاقات محفوظة. الخمس تكشف خطأين في fixtures: توقع نص رفض متأخر، وخلط إغلاق فحوص المسارات المؤقتة بإغلاق موارد التشغيل. أُسند تصحيح ملفي الاختبار وحدهما مع حفظ تأكيداتهما؛ سنعيد الخمس فقط، والإنتاج يبقى كما هو.'
branch=api['update'](W,api['checked'](W,'git','rev-parse','HEAD'),'docs: preserve first SSH native failures and assign two-fixture correction',repls,summary,cleanup_root_summaries=True)
main=api['update'](R,api['checked'](R,'git','rev-parse','HEAD'),'docs: record ten SSH controls passed and five fixture failures without upgrade',repls,summary,cleanup_root_summaries=True)
(A/'ROOT_NATIVE15_TERMINAL_RECORD.json').write_text(json.dumps({'source':r['head'],'branch':branch,'main':main,'outcomes':{'failed':5,'passed':10},'production_repair_not_accepted_as_whole':True},indent=2)+'\n',encoding='utf-8')
print(json.dumps({'branch':branch,'main':main}),flush=True)
