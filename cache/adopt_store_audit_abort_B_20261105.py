from pathlib import Path
import subprocess,json,hashlib,sys
root=Path('C:/Users/NSDAA/CRYPTO');packet=root/'.cache/p6-full-closure/admin-reader-isolation-candidate-20261105/natural-producer-B';ready=json.loads((packet/'B_READY.json').read_text(encoding='utf-8'))
assert hashlib.sha256((packet/'INDEPENDENT_SOURCE_REVIEW.json').read_bytes()).hexdigest()=='d403961832988ee0d653ffbac4097fcff563a34481fbbb9de843186bbaa1fa70'
tree=root/'.claude/worktrees/store-audit-abort';branch='codex/p5-audit-cooperative-abort';assert not tree.exists()
base=subprocess.check_output(['git','rev-parse','HEAD'],cwd=root,text=True).strip();subprocess.run(['git','worktree','add','-b',branch,str(tree),base],cwd=root,check=True)
for name,row in ready['pins'].items():
 path=tree/name
 if row['original_sha256'] is None:assert not path.exists()
 else:assert hashlib.sha256(path.read_bytes()).hexdigest()==row['original_sha256']
def handoff(status):
 p=tree/'docs/HANDOFF.md';lines=p.read_text(encoding='utf-8').splitlines();result='GoalB ONLY optionalAuditLog cooperativeabort API/full+incremental verification. '+status+' Whole532prototype/265consumer andArollbackfinding separatepreserved; B independentA/C. DefaultNone/ALLhashcanonical/link/seq/database/cachechecks exact; callbackreturnignored/no partialheadcache/no ledgercap/no newauthority. Source+WHOLEadditionaltest147 beforecoord; eachfinalALLtracked<=400 orHELD. Actualnew14+originaltest_e4_audit native/x86/gates/currentinputs/finalbatchreview/verifiedmerge OPEN, no fullAdmin/runtime/phase5/6 acceptance. No otherDockerchecks whileUIDexclusive59205.'
 hits=0
 for i,line in enumerate(lines):
  if line.startswith('| P5 Store cooperative audit verification |'):
   c=line.split('|');c[2]=' Rootp8 / sourceauthorp6 / win-naji; '+branch+' ';c[3]=' '+result+' ';lines[i]='|'.join(c);hits+=1
  elif line.startswith('- ROOT current2026-11-05:'):lines[i]=line+' '+result;hits+=1
 now='- **P5 Store cooperative audit verification CURRENT (Rootp8 / sourceauthorp6 / win-naji):** '+result
 indexes=[i for i,l in enumerate(lines) if l.startswith('- **P5 Store cooperative audit verification CURRENT')]
 if indexes:lines[indexes[0]]=now;hits+=1
 else:i=next(i for i,l in enumerate(lines) if l.startswith('## Now ('));lines[i+2:i+2]=[now,''];hits+=1
 assert hits==3,hits;p.write_bytes(('\n'.join(lines)+'\n').encode('utf-8'))
handoff('BEFOREsourceadoption ownclaim onnewclaimedgoalbranch; IRd4039618 CLOSED0/static2GREEN, nativeUNRUN.')
subprocess.run(['git','add','docs/HANDOFF.md'],cwd=tree,check=True);subprocess.run(['git','commit','-m','docs: claim complete cooperative audit verification producer'],cwd=tree,check=True);subprocess.run(['git','push','-u','origin',branch],cwd=tree,check=True)
for name,row in ready['pins'].items():
 data=(packet/'files'/name).read_bytes();assert hashlib.sha256(data).hexdigest()==row['candidate_sha256'];p=tree/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(data)
handoff('Actualexactsource2pins ADOPTED fromB_READY386a560f; IRd4039618CLOSED0/static2GREEN, native14UNRUN. OldAPIabsence verifiedAST notunsafe-baseline proof.')
subprocess.run(['git','add','docs/HANDOFF.md',*ready['pins']],cwd=tree,check=True);subprocess.run(['git','commit','-m','feat(store): allow cooperative audit verification cancellation'],cwd=tree,check=True)
head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=tree,text=True).strip();num=subprocess.check_output(['git','diff','--numstat',base,head],cwd=tree,text=True);total=sum(int(v) for l in num.splitlines() for v in l.split('\t')[:2]);assert total<=400,total
subprocess.run(['git','push','origin','HEAD'],cwd=tree,check=True)
body=packet/'draft-pr-body.txt';body.write_bytes(('Audit verification can now stop cooperatively between batches and verified rows when a trusted Store owner cancels the read. The default path and every existing chain and cached-head integrity check remain intact.\n\nAdds 14 Store cases covering full/incremental cancellation, recovery and actual SQLite row corruption. Source review and scoped static checks pass; native runs and full authoritative gates remain pending. This is the independent Store producer, with actual Admin isolation and service lifecycle still open.\n').encode('utf-8'))
url=subprocess.check_output(['C:/Program Files/GitHub CLI/gh.exe','pr','create','--repo','prositesa/crypto','--base','main','--head',branch,'--draft','--title','feat(store): add cooperative audit verification abort checkpoints','--body-file',str(body)],cwd=tree,text=True,encoding='utf-8').strip()
(packet/'ROOT-ADOPTION.json').write_bytes(json.dumps({'base':base,'source_head':head,'tree':str(tree),'branch':branch,'draft':url,'ALLtracked':total,'numstat':num,'native':'UNRUN','source_review':'d4039618CLOSED0','phase_closed':False},indent=2).encode('utf-8'))
subprocess.run([sys.executable,'-I','-X','utf8',str(root/'.cache/continuation-20261024/freeze_committed_source.py'),str(tree),'P5-AUDIT-ABORT-B-FIRST'],cwd=root,check=True)
print(json.dumps({'head':head,'url':url,'alltracked':total,'native':'UNRUN'}))
