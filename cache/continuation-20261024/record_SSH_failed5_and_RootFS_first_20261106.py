from pathlib import Path
import json
import runpy
import shutil
R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p6-attestd-runkinds';C=R/'.claude/worktrees/p6-arch-review-60ab'
A=R/'.cache/continuation-20261024/linux-archives/P6-ROOT-SSH-FAILED5-FIXTURE-20261106';F=R/'.cache/p6-full-closure/ssh-maintenance-43e1/P6-ROOT-SSH-MAINTENANCE-43E1'
api=runpy.run_path(str(R/'.cache/continuation-20261024/record_terminal_20261105.py'))
r=json.loads((A/'P6-ROOT-SSH-FAILED5-ONLY-ARM-result.json').read_text(encoding='utf-8'));assert r['exit']==0 and r['source_archive_identity_held_before_after'] and r['log_sha256']=='4546bb94320050c0f90540b384c8c5dbe6c5ac2af9856972a3ea45f779965087'
raw=C/'.cache/linux-gate/P6-ROOT-SSH-FAILED5-ONLY-ARM/run-0001';s=json.loads((raw/'summary.json').read_text(encoding='utf-8'));assert s['router']['removed'] and s['steps']['pytest-B']['report']['outcomes']=={'passed':5}
dest=A/'router-receipts';dest.mkdir(exist_ok=True)
for f in raw.iterdir():
    if f.is_file():
        p=dest/f.name
        if p.exists():assert p.read_bytes()==f.read_bytes()
        else:shutil.copyfile(f,p)
fs=json.loads((F/'result.json').read_text(encoding='utf-8'));assert fs['exit']==1 and not fs['qualified'] and fs['owned_label_removed'] and not fs['after'] and fs['image_before']==fs['image_after']
assert fs['log_sha256']=='3c1aff9060d2069219064f189211f4d3a496b242fee5c90981106811f7c9aca6'
lines=(R/'docs/HANDOFF.md').read_text(encoding='utf-8').splitlines();prefix='- **P6 Root SSH management continuity residual CURRENT';state=next(x for x in lines if x.startswith(prefix)).split(':** ',1)[1]
state=state.replace('FIRST FAILED5-only official ARM pending with literal param-ID proof; no10 replay or fresh15 GREEN claim.',
 'FIRST FAILED5-only official ARM ACTUAL5PASS/0other/log4546bb94320050c0f90540b384c8c5dbe6c5ac2af9856972a3ea45f779965087 onactual6614b308/full2309ZIP39b362e0; literalIDs/source+archive beforeAFTER held/nativeaarch64Py3.14.8/strictGREEN/complete/removedtrue. Original10 PASS not replayed; original15-run RED preserved, no fresh15 GREEN claim. New ordinary control coverage is scoped10+failed5 across distinct qualified runs, not full SSH/factory acceptance.')
state+=' FIRST RootFS43e1 actualnativeX86Root RUN terminalRED exit1/log3c1aff9060d2069219064f189211f4d3a496b242fee5c90981106811f7c9aca6; pureGit2309/sourceZIP/imagebeforeAFTERheld/ownDockerlabelremoved true. Exactfailure: test helper eagerly constructs invalid supplementary-group ServiceSpec BEFORE pytest.raises; real constructor correctly raises sshd groups refused. Main RootFS graph function aborts there; subsequent prewrite/postcommit/retirement groups UNEXECUTED, no PASS/group-count inference. Source production c799/4108 untouched. E11 resumes ONLY WHOLEtest_supervisor fromcurrentf3f: put invalid-group constructor under its own exact existing refusal assertion, preserve valid malformed-argv/cwd factory controls and alloldAssertAST/budgets. UID owns newcache driver sibling .cache/p6-full-closure/root_supplement_ssh_r2_20261106.py after fix, pin freshactualsource/wholemanual and sameonlycase/report/schema/removal; oldbae/43e1/raw/source immutable. No blanket ROOT/FIFO/clock/actualSSH/phaseclaim.'
repls=[(prefix,prefix+' (Root01a187fc / e11 source / UID RootFS runner / win-naji):** '+state),
 ('| P6 Root SSH management continuity residual |','| P6 Root SSH management continuity residual | Root01a187fc / e11 source / UID RootFS runner / win-naji | '+state+' |')]
summary='- ROOT اجتازت الخمس المصححة فحص الراوتر، دون إعادة العشر الناجحة. فحص RootFS الحقيقي توقف عند إنشاء تصريح مجموعات مرفوض داخل fixture قبل موضع التوقع؛ حُفظ فشله ونُظفت حاويته. التالي تصحيح هذا الاختبار وحده ثم تشغيل الفحوص غير المنفذة، مع بقاء الإنتاج كما هو.'
branch=api['update'](W,api['checked'](W,'git','rev-parse','HEAD'),'docs: retain five native passes and first RootFS fixture refusal',repls,summary,cleanup_root_summaries=True)
main=api['update'](R,api['checked'](R,'git','rev-parse','HEAD'),'docs: close ordinary SSH fixture failures and assign genuine RootFS continuation',repls,summary,cleanup_root_summaries=True)
(F/'ROOT_TERMINAL_HANDOFF_RECORD.json').write_text(json.dumps({'branch':branch,'main':main,'ordinary_failed5_closed':True,'RootFS_first':'RED_FIXTURE_EAGER_INVALID_CONSTRUCTOR','RootFS_remaining_groups':'UNEXECUTED','phase_closed':False},indent=2)+'\n',encoding='utf-8')
print(json.dumps({'branch':branch,'main':main}),flush=True)
