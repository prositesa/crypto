from pathlib import Path
import hashlib
import json
import runpy
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p6-attestd-runkinds'
P=R/'.cache/p6-full-closure/p6-account-control-H2-20261105/logout-producer';T=P/'implementation/root/lookup-failed8-v4'
api=runpy.run_path(str(R/'.cache/continuation-20261024/record_terminal_20261105.py'))
def sha(b):return hashlib.sha256(b).hexdigest()
pins=json.loads((T/'ACTUAL5_PINS.json').read_text(encoding='utf-8'))
assert all(sha((W/n).read_bytes())==h for n,h in pins.items())
assert set(api['checked'](W,'git','diff','--name-only').splitlines())==set(pins)
assert all(v['exit']==0 for v in json.loads((T/'ACTUAL_STATICS.json').read_text(encoding='utf-8')))
canon=(R/'docs/HANDOFF.md').read_bytes();oldbranch=(W/'docs/HANDOFF.md').read_bytes();lines=canon.decode('utf-8').splitlines()
prefix='- **P6 genuine HUMAN account LOGOUT/REMOVE producer CURRENT'
status=next(x for x in lines if x.startswith(prefix)).split(':** ',1)[1]
status=('CURRENT THISSOURCECOMMIT adopts ONLY4WHOLEfixture repairs +ONEexistingFILEhash; all productionlogicEXACT7b556. Corev4 READY7916d222/IRab87d85f, UIDv4 READY411c5a8e/RootnonauthorliteralIR; all original604Coreasserts/globalhelpers/220oldtests preserved, UIDbyteinverseexact4→8*64. ActualRuff/format/mypy4GREEN, manifest295rows/kinds/PIN/INVAR/depsheld. FAILED8_SELECTORS sixfunctions→8cases prepared; newnativeUNRUN/no112replay. '+status)
status += ' SQL6affectedARM60ab terminal51PASS1FAIL/log24c1f7a154d6eff454ea95bafa76fd2f56a32947a2f2569cd47a8549d58ab0d8; originalfailed2architecture PASSwithin51. OnlynewSafetySQLopenfixture failsBEFOREtargetentered[]; exactprereq/caughtclassUNKNOWN per553e9527, no fixture/product/environmentcause inferred. Sourceheld/2308bootstraponly/strictremovedtrue, rawreceipts preservedcanonical; no51replay. RootFS29driver0d797/independentIRb90aed CLOSED0SOURCE readyfirstnative29 aftercurrentGitfreeze; noRootfactory/ARMclaim.'
B=R/'.cache/p6-full-closure/p5-financial-async-owner-20261104/split-goals/financial-facade-v2/native-preparation/FAILED1-VALID-EVIDENCE-20261106'
br=json.loads((B/'P5-FINANCIAL-B-FAILED1-CONFLICT-X86-result.json').read_text(encoding='utf-8'))
assert br['qualified'] and br['summary']['steps']['pytest-B']['report']['outcomes']=={'passed':1}
bprefix='- **P5 E17 async native-job / financial facade goals CLAIM'
bstatus=next(x for x in lines if x.startswith(bprefix)).split(':** ',1)[1]
bstatus += ' FAILED1ONLY remedy nowACTUAL1PASS/logb9d7f422477e04f3a1d823d36eec23d17f7ee49272d72bdd7dc44335e9d52d10 on2050 explicitprototype/sourceZIP/imageheld/strict0other; actualOMS nativeconflict reached. Original6PASS1FAILfc2a retained; prior6 not replayed, no fresh7run/fullgate/ARM/actualcommittedBsource/phaseapproval. NEXT actualclaimedGoalBsourcebranch+currentparents/target/fullgate, thenactualEngine/lifecycleproducerbinding.'
repls=[(prefix,prefix+' (Root01a187fc / E11 Core7 / p6 UID1 / win-naji; PR48DRAFT):** '+status),
 ('| P6 genuine HUMAN LOGOUT/REMOVE producer |','| P6 genuine HUMAN LOGOUT/REMOVE producer | Root01a187fc / E11 Core3WHOLEfixtures / p6 UID1WHOLEfixture / win-naji | '+status+' |'),
 (bprefix,bprefix+' (Root01a187fc / E11 author / win-naji):** '+bstatus),
 ('| P5 E17 async financial publication ownership |','| P5 E17 async financial publication ownership | Root01a187fc / E11 author / win-naji | '+bstatus+' |')]
for pfx,val in repls:
 ids=[i for i,x in enumerate(lines) if x.startswith(pfx)];assert len(ids)==1;lines[ids[0]]=val
mark=lines.index('## ملخص للمستخدم (Arabic summary for the user)');end=next(i for i in range(mark+1,len(lines)) if lines[i].startswith('## '))
lines[mark+1:end]=[x for x in lines[mark+1:end] if not x.startswith('- ROOT ')]
summary='- ROOT اجتازت حالة FinancialOwnerB المصححة اختبارها الفعلي، دون إعادة الست الناجحة. صُححت4 ملفات fixtures للاسترجاع مع بقاء الإنتاج والحراس والتأكيدات؛ الفحص الساكن ناجح وإعادة الثماني هي التالية. فحص إصلاحي المعمارية على الراوتر أعطى51 نجاحًا وإخفاقًا واحدًا قبل بلوغ حقنSQL؛ سببه المحدد ما زال يحتاج تشخيصًا. السياق26 ملفًا جاهز، ولم تُنشر صورة منتج نهائية.'
lines.insert(mark+2,summary);lines.insert(mark+3,'')
(T/'BRANCH_HANDOFF_BEFORE_COMMIT.bin').write_bytes(oldbranch)
assert (R/'docs/HANDOFF.md').read_bytes()==canon and (W/'docs/HANDOFF.md').read_bytes()==oldbranch
(W/'docs/HANDOFF.md').write_bytes(('\n'.join(lines)+'\n').encode('utf-8'))
subprocess.run(['git','diff','--check'],cwd=W,check=True)
subprocess.run(['git','add',*pins,'docs/HANDOFF.md'],cwd=W,check=True)
assert set(api['checked'](W,'git','diff','--cached','--name-only').splitlines())==set(pins)|{'docs/HANDOFF.md'}
subprocess.run(['git','commit','-m','test: qualify metadata lookup fixture lifecycles and negative claim data'],cwd=W,check=True)
source=api['checked'](W,'git','rev-parse','HEAD')
assert all(sha(subprocess.check_output(['git','show',source+':'+n],cwd=W))==h for n,h in pins.items())
subprocess.run(['git','push','origin','claude/p6-attestd-runkinds'],cwd=W,check=True)
assert api['checked'](W,'git','ls-remote','origin','refs/heads/claude/p6-attestd-runkinds').split()[0]==source
main=api['update'](R,api['checked'](R,'git','rev-parse','HEAD'),
 'docs: record corrected lookup fixtures and FinancialOwner native remedy',
 [(pfx,text.replace('THISSOURCECOMMIT',source)) for pfx,text in repls],summary,cleanup_root_summaries=True)
# Preserve the actual authoritative router raw receipts outside the temporary test worktree.
src=R/'.claude/worktrees/p6-arch-review-60ab/.cache/linux-gate/P6-ARCH-FAILED2-AND-AFFECTED-ARM/run-0001'
dest=R/'.cache/continuation-20261024/linux-archives/P6-ARCH-REPAIR-CURRENT-20261106/router-receipts';dest.mkdir()
receiptpins={}
for item in src.iterdir():
 if item.is_file():
  raw=item.read_bytes();(dest/item.name).write_bytes(raw);receiptpins[item.name]=sha(raw)
report=json.loads((dest/'summary.json').read_text(encoding='utf-8'))
assert report['router']['removed'] is True and report['steps']['pytest-B']['report']['outcomes']=={'failed':1,'passed':51}
(T/'ACTUAL_ADOPTION_COMMIT_PROOF.json').write_text(json.dumps({'source':source,'main':main,
 'files':5,'production_logic_exact7b556':True,'statics4GREEN':True,'router_receipt_hashes':receiptpins,
 'new_native8_UNRUN':True,'phase_accepted':False},indent=2)+'\n',encoding='utf-8')
print(json.dumps({'source':source,'main':main,'new_native8_UNRUN':True}),flush=True)
