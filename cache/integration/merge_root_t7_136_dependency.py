from pathlib import Path
import hashlib
import json
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p6-image-input-identity';Q=R/'.cache/p6-full-closure/train7-pr142-inherited-repair-v1/root-container-union';Q.mkdir(parents=True,exist_ok=True)
def g(*args):return subprocess.check_output(['git',*args],cwd=W)
before=g('rev-parse','HEAD').decode().strip();target='42d81c91d9976ee83c3349ee8a9e50305a681f0d'
assert before=='ca92efbe1a07511ab1fde8a491534d5e72c6840b' and not g('status','--porcelain')
for role,head in [('ours',before),('theirs',target)]:
    (Q/f'HANDOFF_{role}_{head[:9]}.bin').write_bytes(g('show',head+':docs/HANDOFF.md'))
result=subprocess.run(['git','merge','--no-commit','--no-ff',target],cwd=W,capture_output=True,encoding='utf-8')
(Q/'DEPENDENCY_MERGE_ORIGINAL.log').write_text(result.stdout+result.stderr,encoding='utf-8')
unmerged=g('ls-files','-u').decode('utf-8');(Q/'UNMERGED_INDEX_STAGES.txt').write_text(unmerged,encoding='utf-8')
assert {line.split('\t',1)[1] for line in unmerged.splitlines()}=={'docs/HANDOFF.md'}
for stage in (1,2,3):(Q/f'HANDOFF_CONFLICT_STAGE_{stage}.bin').write_bytes(g('show',f':{stage}:docs/HANDOFF.md'))
text=(W/'docs/HANDOFF.md').read_text(encoding='utf-8');chunks=[];lines=text.splitlines();i=0
while i<len(lines):
    if not lines[i].startswith('<<<<<<<'):i+=1;continue
    start=i;i+=1;ours=[];theirs=[]
    while not lines[i].startswith('======='):ours.append(lines[i]);i+=1
    i+=1
    while not lines[i].startswith('>>>>>>>'):theirs.append(lines[i]);i+=1
    chunks.append({'start':start+1,'ours_lines':len(ours),'theirs_lines':len(theirs),'ours':[x[:170] for x in ours],'theirs':[x[:170] for x in theirs]});i+=1
(Q/'DEPENDENCY_CONFLICTS.json').write_text(json.dumps(chunks,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'before':before,'target':target,'merge_exit':result.returncode,'conflicts':chunks},ensure_ascii=False,indent=2))
