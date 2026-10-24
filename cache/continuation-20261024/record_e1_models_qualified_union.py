from pathlib import Path
import hashlib
import json
import subprocess

root=Path('C:/Users/NSDAA/CRYPTO');base=root/'.cache/continuation-20261024';tree=root/'.claude/worktrees/codex-p5-e1-vocabulary';out=base/'phase5-continuation/E1-models-qualified-union'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def git(t,*a):return subprocess.check_output(['git','-c','core.fsmonitor=false',*a],cwd=t,text=True,encoding='utf-8').strip()
old=base/'linux-archives/P5-E1-MODELS-SCOPE-V2';new=base/'linux-archives/P5-E1-TOKEN-FIXTURE'
one=json.loads((old/'P5-E1-MODELS-SCOPE-NATIVE/result.json').read_text(encoding='utf-8'))
five=json.loads((new/'P5-E1-TOKEN-FIXTURE-NATIVE/result.json').read_text(encoding='utf-8'))
assert one['exit']==1 and one['source_unchanged'] is True and one['log_sha256']=='9dfddd79a9d78a37ddc9af3c13568cfc253b963222ac54d94709411abd2a2d75'
assert five['exit']==0 and five['source_unchanged'] is True and five['log_sha256']=='6d85e34dbb13116ad415d3178f2834fed46d30340c05fa42bc05ad443faa7b67'
def actual(folder):
    log=(folder/'run.log').read_text(encoding='utf-8')
    data=json.loads(next(x.removeprefix('LINUX-GATE-RESULT ') for x in log.splitlines() if x.startswith('LINUX-GATE-RESULT ')))
    assert data['python']=='3.14.8';return data['steps']['pytest-B']['report']
assert actual(old/'P5-E1-MODELS-SCOPE-NATIVE')['outcomes']=={'failed':5,'passed':143}
assert actual(new/'P5-E1-TOKEN-FIXTURE-NATIVE')['outcomes']=={'passed':5}
pins=json.loads((old/'manifest.json').read_text(encoding='utf-8'))['files'];changed='tests/unit/execution/test_venue_ports.py'
ignored={'AGENTS.md','docs/HANDOFF.md','docs/spec/readme-answers.md',changed}
for name,digest in pins.items():
    if name not in ignored:assert sha(tree/name)==digest,name
assert sha(tree/changed)=='b2c5c985b450ae0ec167e4b32a2533c171798b74870dcbc0af002477daf20833'
assert not out.exists();out.mkdir()
verification={'status':'BOUNDED_MODELS_AND_DECLARATION_COMPONENT_CLOSED_NOT_FULL_E1','old_native':one,'fresh_failed_only_native':five,'qualified_case_union':148,'new_model_port_cases':132,'affected_architecture_cases':16,'not_a_fresh148_suite':True,'source_binding':'all1288other archive entries exact; only3coordinationdocs and1fixturefunction path API correction differs; production/scanner/scope unchanged','repeat_of143_passes':0,'future_debt':['actual UserEvent/events member','planned E1 mutations/final gate','fullPhase5']}
(out/'verification.json').write_text(json.dumps(verification,indent=2),encoding='utf-8',newline='\n')
receipts=[]
for t in (tree,root):
    p=t/'docs/HANDOFF.md';before=p.read_bytes();(out/(t.name+'.HANDOFF.before.md')).write_bytes(before)
    text=(root/'docs/HANDOFF.md').read_text(encoding='utf-8') if t==tree else before.decode('utf-8')
    a=text.index('## ملخص للمستخدم');b=text.index('## Now (',a)
    text=text[:a]+'''## ملخص للمستخدم (Arabic summary for the user)

- المرحلة الرابعة مكتملة في نطاقها المعتمد: التقرير وبوابتا الخروج وPR9 المدموج مثبتة؛ لا إعادة للمنجز.
- قاعدة تحديث HANDOFF مع كل إصلاح/نتيجة/مراجعة/دمج مدمجة في main عبرPR16 وموجودة في الفروع الأربعة.
- الخامسة والسادسة قيد التنفيذ: خادمPR13 نجح في65حالة؛ نماذجPR15 وضوابطها اكتملت باتحاد148حالة مؤهلة (143محفوظة+5مصححة)، دون إعادة الناجح. أنواع UserEvent جارية؛ قبول المرحلتين الكامل لم ينجز.
- PR10 يبقى RED بست حالات جديدة، وPR14 يبقى RED بحالتين جديدتين. التشخيص مركز ومحجوز؛ لا دمج قبل الحسم. نتيجة CHECK الحية REJECTED وحدودها موثقة في [تقرير الرابعة](evidence/phase-4/report.md).

'''+text[b:]
    a=text.index('- **PR15 / Phase5 active:**');b=text.index('- **Other ownership preserved.**',a)
    text=text[:a]+'''- **PR15 / Phase5 active:** IDs94/write426+2OP4x10000 retained. Models/ports and
  exact declaration controls CLOSED boundedly:143actualPASS retained on3be56eda plus
  fresh5PASS on4dc89dddd/raw6d85e34d; qualified148case union (132new+16affected), not148
  fresh executions. Only5fixture path inputs/message corrected; all other source/AST bound.
  Both archives1292pins unchanged; original5FAIL raw9dfddd79 retained, no143case replay.
  UserEvent2files active with mv14c_review aftersync68147; actualevents port follows frozen
  types. Required E1mutations/final gate/fullPhase5 remain OPEN; no runtime write authority.
'''+text[b:]
    text=text.replace('E1 fixture correction4dc89dddd has one native run73517 selecting only5failed cases;\n  retain143actual successes.','E1 fixture correction4dc89dddd terminal5PASS/raw6d85e34d; qualifiedunion148\n  includes143retained successes, no old-case replay.')
    lines=text.splitlines()
    for i,line in enumerate(lines):
        if line.startswith('| P5 E1 models and ports |'):
            parts=line.split('|');parts[3]=' CLOSED bounded models/ports component: qualified148cases (132new+16affected),143actualPASS3be retained+fresh5PASS4dc/raw6d85e34d, both1292pins unchanged. One fixture filepath API correction only; originalRED retained, no143replay. UserEvent/events/E1mutations/finalgate/fullPhase5 remain OPEN. ';lines[i]='|'.join(parts)
        if line.startswith('| P5 E1/E3 pure UserEvent projections |'):
            parts=line.split('|');parts[3]=' ACTIVE mv14c_review ONLY2claimed paths afterda812/successsync68147 EXIT0; proposal133fcb39. Eight strict frozen scoped projections, honest native nullable timestamps/receiverstamp. Source/static/freeze NEXT; no normalizer/runtime authority. ';lines[i]='|'.join(parts)
    text='\n'.join(lines)+'\n'
    assert p.read_bytes()==before;p.write_text(text,encoding='utf-8',newline='\n')
    assert not git(t,'diff','--cached','--name-only')
    subprocess.run(['git','-c','core.fsmonitor=false','add','--','docs/HANDOFF.md'],cwd=t,check=True)
    subprocess.run(['git','-c','core.fsmonitor=false','commit','-m','docs: close bounded venue models with qualified native evidence and update current state'],cwd=t,check=True)
    head=git(t,'rev-parse','HEAD');branch=git(t,'branch','--show-current');subprocess.run(['git','-c','core.fsmonitor=false','push','origin',branch],cwd=t,check=True)
    receipts.append({'branch':branch,'head':head})
verification['updates']=receipts;verification['verification_sha256']=sha(out/'verification.json')
(out/'receipt.json').write_text(json.dumps(verification,indent=2),encoding='utf-8',newline='\n');print(json.dumps(verification),flush=True)
