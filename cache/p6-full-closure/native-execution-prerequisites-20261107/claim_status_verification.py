from pathlib import Path
import json
import subprocess

ROOT=Path('C:/Users/NSDAA/CRYPTO');Q=ROOT/'.cache/p6-full-closure/p5-native-authority-status-20261107'
WORK=ROOT/'.claude/worktrees/p5-status-native-verification'
SOURCE='8abdfc8c1d24ca7c7a182f35e360be22c2a04182';BRANCH='codex/p5-status-native-verification'
def git(work,*args):return subprocess.check_output(['git','-c','core.fsmonitor=false',*args],cwd=work,encoding='utf-8').strip()
assert git(ROOT,'status','--porcelain')=='' and not WORK.exists()
Q.mkdir(exist_ok=True)
claim={'owner':'Root01a187fc / win-naji; nonauthor source review and FIRST bounded verification only',
 'source':SOURCE,'branch':BRANCH,'temporary_review_copy':str(WORK),
 'selectors':['tests/unit/control/test_authority_lifetime.py','tests/unit/service/test_admin_live_status.py'],
 'source_edit_lease':[],'scope':'No product/test edits. Temporary original-repository Git verification copy isolates committed four-file status API while UID implements separate factory WIP in its own existing branch.',
 'coordination':'UID explicitly handed FIRST focused status scope to Root and will not duplicate it.',
 'reuse':'Original2166 and current unrelated native scope are not replayed. Existing two whole modules qualify changed live-status/RLock graph and five new cases, including actual SystemClock20k native Writer blocker.',
 'identity':'Branch claim changes HANDOFF only; verify every other Git blob equals UID8ab before freeze. All new evidence/cache/shared memory stay canonical original CRYPTO.',
 'phase_accepted':False}
(Q/'CLAIM.json').write_text(json.dumps(claim,indent=2)+'\n',encoding='utf-8')
body=('Root takes FIRST verification of exact UID status4 source8abdfc8c1, original public nonblocking AuthorityState snapshot and minimal read consumer only. '
 'No product/test source edits. Isolated temporary original-Git review copy p5-status-native-verification prevents interference with UID factory WIP; no new project memory/PR. '
 'Native selection is WHOLE original test_authority_lifetime.py and test_admin_live_status.py, actual RLock/grant/end/currentflags/strictpeer/real SystemClock20k writer/loop-progress cases plus five new cases. '
 'UID will not duplicate this run; original2166 not replayed. Root read all four changes and whole new concurrency tests; current statics4/import32 valid. '
 'Next: branch claim, strict frozen Linux B, afterguards/owned retirement and bounded source review result, then handback to UID. '
 'Evidence .cache/p6-full-closure/p5-native-authority-status-20261107. No default factory/native Root/phase acceptance.')
path=ROOT/'docs/HANDOFF.md';before=path.read_bytes();text=before.decode('utf-8')
anchor='## Now (current entries only)\n\n';table='| PR | Exact head | Source status and dependency |\n|---|---|---|\n'
assert text.count(anchor)==text.count(table)==1
text=text.replace(anchor,anchor+'- **P5 native authority status verification CURRENT:** '+body+'\n',1)
text=text.replace(table,table+'| P5 native authority status verification | Root reviewer/check owner / UID source author / win-naji | '+body+' |\n',1)
assert path.read_bytes()==before;path.write_text(text,encoding='utf-8',newline='\n')
def commit_push(work,branch,message):
 subprocess.run(['git','-c','core.fsmonitor=false','diff','--check'],cwd=work,check=True)
 subprocess.run(['git','-c','core.fsmonitor=false','add','--','docs/HANDOFF.md'],cwd=work,check=True)
 subprocess.run(['git','-c','core.fsmonitor=false','commit','-m',message],cwd=work,check=True)
 subprocess.run(['git','push','origin',branch],cwd=work,check=True)
 head=git(work,'rev-parse','HEAD');assert subprocess.check_output(['git','ls-remote','origin','refs/heads/'+branch],cwd=work,text=True).split()[0]==head
 return head
main=commit_push(ROOT,'main','docs: claim independent first native authority status verification')
subprocess.run(['git','worktree','add','-b',BRANCH,str(WORK),SOURCE],cwd=ROOT,check=True)
path=WORK/'docs/HANDOFF.md';before=path.read_bytes();text=before.decode('utf-8')
anchor='## Now\n\n';table='| Task | Owner | Current status |\n| --- | --- | --- |\n'
assert text.count(anchor)==1 and text.count(table)==1
text=text.replace(anchor,anchor+'- **P5 native authority status verification CURRENT:** '+body+'\n',1)
text=text.replace(table,table+'| P5 native authority status verification | Root check owner / UID source author / win-naji | '+body+' |\n',1)
summary='## Summary for the user\n\n';assert text.count(summary)==1
text=text.replace(summary,summary+'- ROOT استلم أول فحص لقراءة الصلاحيات بلا انتظار، مع الحفاظ على شغل UID الجاري؛ لم يبدأ الفحص بعد.\n',1)
assert path.read_bytes()==before;path.write_text(text,encoding='utf-8',newline='\n')
head=commit_push(WORK,BRANCH,'docs: claim isolated immutable status verification before native run')
assert git(WORK,'diff','--name-only',SOURCE,head)=='docs/HANDOFF.md'
(Q/'CLAIM_COMMIT.json').write_text(json.dumps({'main':main,'head':head,'source_parent':SOURCE,'only_difference':'docs/HANDOFF.md'},indent=2)+'\n',encoding='utf-8')
print(json.dumps({'main':main,'verification_head':head,'source_edit_lease':[]}),flush=True)
