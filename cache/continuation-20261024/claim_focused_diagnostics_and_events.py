from pathlib import Path
import hashlib
import json
import subprocess

root=Path('C:/Users/NSDAA/CRYPTO');base=root/'.cache/continuation-20261024';out=base/'next-focused-claims'
def git(tree,*args):return subprocess.check_output(['git','-c','core.fsmonitor=false',*args],cwd=tree,text=True,encoding='utf-8').strip()
out.mkdir(exist_ok=True)
diag='| KR6 final-gate Stage A failure diagnostics | win-naji; Codex01a16a93 ROOT / kr4_review; SAME PR10 | CLAIMED ONLY tests/unit/ctl/test_stage_a_wiring.py. Six actual new failures sourceb3dd/raw02377b77/terminal-review2fc2b6fa; diagnostic-only proposal16c9b699 preserves every assertion condition. No cause/repair success inferred. Source after claim commit+successful sync; focused six nodes only, no whole gate replay. |'
events='| P5 E1/E3 pure UserEvent projections | win-naji; Codex01a16a93 ROOT / mv14c_review; SAME PR15 | CLAIMED ONLY src/trader_domain/user_events.py and tests/unit/execution/test_user_events.py; ABI proposal133fcb397f1f358acd9c8fae01560cc5c1855c43076dd1648c7945db78c93f47. Eight concrete frozen scoped variants, native nullable timestamps/actual receiver stamp, no Any/RESTsnapshot/normalizer stub. Source after commit+successful sync; ports owner adds events only after actual types freeze. |'
receipts=[]
jobs=[(root/'.claude/worktrees/codex-kr6-public-foundation','5a3f5235c2f2579e9f5d8e21fb3b8a66a4a81ce6',[diag]),(root/'.claude/worktrees/codex-p5-e1-vocabulary','15e20902852951d5168f75fac22cbd09103dd758',[events]),(root,None,[diag,events])]
for tree,expected,rows in jobs:
    head=git(tree,'rev-parse','HEAD')
    if expected:assert head==expected,(tree,head)
    assert not git(tree,'diff','--cached','--name-only')
    p=tree/'docs/HANDOFF.md';raw=p.read_bytes();text=raw.decode('utf-8')
    target=out/(tree.name+'.HANDOFF.before.md')
    if target.exists():assert target.read_bytes()==raw
    else:target.write_bytes(raw)
    marker='|---|---|---|\n';position=text.index(marker,text.index('## Work board ('))
    text=text[:position]+text[position:].replace(marker,marker+'\n'.join(rows)+'\n',1)
    marker2=next(line for line in text.splitlines() if line.startswith('## Now ('))+'\n'
    note='''
- **Current focused successor claims (Codex01a16a93 ROOT / win-naji).** PR10 kr4_review
  owns ONLY Stage A test diagnostics after source-bound terminalRED2fc2b6fa; all existing
  assertions/limits remain. PR15 mv14c_review owns ONLY2pureUserEvent files per133fcb39.
  Both wait claim commit+successful sync before source. No current owner/file overlap.
  E1 first native on3be56eda finished143PASS/5FAIL,1292pins unchanged/raw9dfddd79:
  only the5new dispatch-owner fixture parameters used module names where the unchanged
  scanner requires file paths. KR4 repairs ONLYowned test_venue_ports.py; retain143passes,
  next native only5failed cases. Models/metadata/fullE1 are not declared accepted from RED.
  PR16 policy actually MERGED main0d8f68d6 at21:04:21UTC; same3docs received all4branches
  by ordinary merge with every non-doc Git entry unchanged. No test replay for doc changes.
'''
    text=text.replace(marker2,marker2+note,1)
    lines=text.splitlines()
    for i,line in enumerate(lines):
        if line.startswith('| P5 E1 models and ports |'):
            parts=line.split('|');parts[3]=' First native3be56eda:143PASS/5FAIL overall,1292pins unchanged/raw9dfddd79. Only5dispatch-owner fixture filepath API mismatches; kr4_review repairs ONLY test_venue_ports.py, all production/other3new paths unchanged. Retain143 successes, fresh only5failed cases NEXT. UserEvent/events/fullE1 OPEN. ';lines[i]='|'.join(parts)
        if line.startswith('| P5 E1 pure-protocol scope metadata |'):
            parts=line.split('|');parts[3]=' All16selected architecture controls actually PASS on3be56eda,1292pins unchanged/raw9dfddd79. Exact5declaration grants/independent pins/7method AST guard and5negative controls; peer3d065af4/staticGREEN. Whole E1 selection remainsRED due separate5test-fixture API mismatches; no runtime grants. ';lines[i]='|'.join(parts)
    text='\n'.join(lines)+'\n'
    if tree==root:
        at=text.index('دليل الإغلاق:');text=text[:at]+'- 2026-10-25، فحص نماذج E1:143نجاحًا و5إخفاقات في طريقة تمرير مسار الملف لاختبار ملكية DispatchToken؛ تصحيح الاختبار المحدد جارٍ، ولا إعادة للناجح. حُجز تشخيص حالاتPR10 الست وأنواع UserEvent للمساعدين دون تداخل ملفات.\n\n'+text[at:]
    assert p.read_bytes()==raw;p.write_text(text,encoding='utf-8',newline='\n')
    subprocess.run(['git','-c','core.fsmonitor=false','add','--','docs/HANDOFF.md'],cwd=tree,check=True)
    subprocess.run(['git','-c','core.fsmonitor=false','commit','-m','docs: claim scoped gate diagnostics and pure event projections; record native result'],cwd=tree,check=True)
    newhead=git(tree,'rev-parse','HEAD');branch=git(tree,'branch','--show-current')
    subprocess.run(['git','-c','core.fsmonitor=false','push','origin',branch],cwd=tree,check=True)
    receipts.append({'branch':branch,'before':head,'head':newhead,'claimed':rows,'source_release':'WAIT_SUCCESSFUL_SYNC'})
(out/'receipt.json').write_text(json.dumps(receipts,indent=2),encoding='utf-8',newline='\n');print(json.dumps(receipts),flush=True)
