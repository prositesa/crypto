from pathlib import Path
import hashlib
import json
import subprocess

ROOT=Path('C:/Users/NSDAA/CRYPTO')
WORK=ROOT/'.claude/worktrees/wf_2d4b76c0-7a4-30'
CACHE=ROOT/'.cache/p7-claude-provider/continuation-20261029'
receipt=json.loads((CACHE/'P7-SELECTION-1afc-result.json').read_text(encoding='utf-8'))
review=json.loads((CACHE/'seed-replay-integrated-review.json').read_text(encoding='utf-8'))
assert receipt['qualified'] and receipt['expected_passed']==4 and receipt['after']==[]
assert review['state']=='SOURCE_REVIEW_CLOSED0' and review['findings']==[]
assert receipt['head']==review['head']=='1afc31585666d576a4ca342a287f08d7b030d2cb'
assert json.loads((CACHE/'P7-SEEDS-1afc-result.json').read_text(encoding='utf-8'))['state']=='RUNNING'
prefixes=('- **Phase 7 owner change','| Phase 7 Claude provider continuation |','- \u0627\u0644\u0633\u0627\u0628\u0639\u0629:')
path=WORK/'docs/HANDOFF.md'; before=path.read_text(encoding='utf-8'); lines=before.splitlines()
status=('Current one-file correction SOURCE_REVIEW_CLOSED0 on1afc31585/10070ade; every old test AST/helper limits held. '
        'Native x86 B P7-SELECTION-1afc QUALIFIED4PASS0other/42.45s/raw57ad758f: new real selection regression + retained planted-failing-property negative +2new-input CLK/ENC scans. '
        'All1632files/ZIPf30765d3/imageb04f0459 held before/after; no new product file. Actual bothseed1/2 property replay now RUNNING P7-SEEDS-1afc on same frozen source; original full7200sINFRA remains, no whole gate/merge acceptance. NEXT consume bothseeds result, then current-source authoritative gate without changed limits.')
for i,line in enumerate(lines):
    if line.startswith(prefixes[0]):
        begin=line.index('Current one-file delta IMPLEMENTED')
        lines[i]=line[:begin]+status
    elif line.startswith(prefixes[1]):
        begin=line.index('Current claimed one-file correction IMPLEMENTED')
        lines[i]=line[:begin]+status+' |'
    elif line.startswith(prefixes[2]):
        lines[i]=line.replace('و نجح','ونجح').replace('والتحقق الفعلي والمراجعة لهذا التعديل لم يُنجزا بعد.','')
        lines[i]=lines[i].replace('التحقق الفعلي والمراجعة لهذا التعديل لم يُنجزا بعد.', 'المراجعة المستقلة للتعديل مغلقة بلا ملاحظات؛ نجحت٤فحوص فعلية علىLinux تشمل شاهد الاختيار وشاهد الفشل وفحصي المسح، مع ثبات١٦٣٢ملفًا. إعادة جميع الخصائص بالبذرتين الأصليتين تعمل الآن؛ البوابة الشاملة السابقة تبقى غير مكتملة ولا قبول دمج.')
assert path.read_text(encoding='utf-8')==before
path.write_text('\n'.join(lines)+'\n',encoding='utf-8')
path=WORK/'docs/evidence/phase-7/report.md'; before=path.read_text(encoding='utf-8')
old='''  native validation and integrated review of this new delta are **OPEN**.'''
assert old in before
path.write_text(before.replace(old,'''  independent source review on1afc31585 is **CLOSED0** (`seed-replay-integrated-review.json`,
  SHA256 `10070ade…`). Native x86 B `P7-SELECTION-1afc`: **4 passed**, no other outcomes,
  42.45s, raw SHA256 `57ad758f…`. These are the new real selection regression, the unchanged
  planted-failing-property negative and the two affected CLK/ENC scans. All1632 tracked files,
  ZIP `f30765d3…` and image identity held before/after; the added existing report accounts for
  the file-count increase from the earlier497b archive. Actual full property replay under both
  original seeds is **RUNNING**, `P7-SEEDS-1afc`, on the same frozen source. The original whole
  gate remains INFRA and no whole-gate/phase/merge acceptance is asserted.'''),encoding='utf-8')
for args in [('git','diff','--check'),('git','add','docs/HANDOFF.md','docs/evidence/phase-7/report.md'),('git','commit','-m','docs(p7): record reviewed selector and four qualified Linux checks'),('git','push','origin','HEAD')]: subprocess.run(args,cwd=WORK,check=True)
head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=WORK,encoding='utf-8').strip()
assert not subprocess.check_output(['git','status','--porcelain'],cwd=ROOT,encoding='utf-8').strip()
path=ROOT/'docs/HANDOFF.md'; before=path.read_text(encoding='utf-8'); canonical=before.splitlines()
for pre in prefixes:
    ids=[i for i,line in enumerate(canonical) if line.startswith(pre)]; values=[line for line in lines if line.startswith(pre)]; assert len(ids)==len(values)==1
    canonical[ids[0]]=values[0]+(' CurrentPR46 checkpoint '+head+'.' if pre.startswith('- **') else '')
assert path.read_text(encoding='utf-8')==before
path.write_text('\n'.join(canonical)+'\n',encoding='utf-8')
for args in [('git','diff','--check'),('git','add','docs/HANDOFF.md'),('git','commit','-m','docs(p7): publish source review and native selector result'),('git','push','origin','main')]: subprocess.run(args,cwd=ROOT,check=True)
mem=Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory/project_pr-workflow.md')
before=mem.read_text(encoding='utf-8'); old=next(line for line in before.splitlines() if line.startswith('Focused native architecture/doc-input B oncf392'))
new=old+' Direct prerequisite claimed147405a36 before edit; selector correction1afc31585 retains allproperties/stateful/seeds/dev100/600/7200 and default external exclusions, no production change. Independent source review10070ade CLOSED0. Native4PASS0other on1afc/1632files/ZIPf30765d3/raw57ad758f, identityheld; bothactualseeds RUNNING P7-SEEDS-1afc. Current checkpoint'+head+'.'
assert mem.read_text(encoding='utf-8')==before
mem.write_text(before.replace(old,new),encoding='utf-8')
print(json.dumps({'checkpoint':head,'focused_passed':4,'source_review':'CLOSED0','both_actual_seeds':'RUNNING'}))
