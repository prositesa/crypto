"""ROOT-only current HANDOFF checkpoint. Preserve source/history and reject stale writes."""
from pathlib import Path
import hashlib,json,re,subprocess,sys
root=Path('C:/Users/NSDAA/CRYPTO');base=root/'.cache/continuation-20261024';cp=Path(sys.argv[1]).resolve();assert cp.is_relative_to(base);c=json.loads(cp.read_text(encoding='utf-8'));assert re.fullmatch(r'[a-z0-9-]{1,100}',c['label']);out=base/c['label'];out.mkdir(exist_ok=False)
roots=[root,Path('C:/Users/NSDAA/.codex/worktrees/linux-runtime-reconciliation/CRYPTO'),root/'.claude/worktrees/kimi-p6-chatgpt',root/'.claude/worktrees/codex-p5-e1-vocabulary',root/'.claude/worktrees/codex-p5-e0-guardrails',root/'.claude/worktrees/codex-kr6-public-foundation']
def git(t,*a):return subprocess.check_output(['git','-c','core.fsmonitor=false',*a],cwd=t,text=True,encoding='utf-8').strip()
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
source=c.get('source');prepared=[]
if source:
 tree=Path(source['tree']).resolve();assert tree in roots;path=(tree/source['path']).resolve();candidate=Path(source['candidate']).resolve();assert path.is_relative_to(tree) and candidate.is_relative_to(base);assert sha(path)==source['before'] and sha(candidate)==source['after'];(out/'source.before').write_bytes(path.read_bytes())
for i,t in enumerate(roots):
 assert not git(t,'status','--porcelain');p=t/'docs/HANDOFF.md';old=p.read_bytes();s=old.decode('utf-8');hist=s.index('## Historical Now checkpoint before');n,tail=s[:hist],s[hist:];(out/f'{i}.HANDOFF.before.md').write_bytes(old)
 for a,b in c.get('replace',[]):
  assert a in n,(str(t),a);n=n.replace(a,b)
 for v in c.get('sections',[]):
  a=n.index(v['start']);b=n.index(v['end'],a+len(v['start']));n=n[:a]+v['text']+n[b:]
 ls=n.splitlines()
 for task,state in c.get('states',{}).items():
  ix=[j for j,x in enumerate(ls) if x.startswith('| '+task+' |')];assert len(ix)==1,task;v=ls[ix[0]].split('|');v[3]=' '+state+' ';ls[ix[0]]='|'.join(v)
 new='\n'.join(ls)+'\n'+tail;assert sum(x.startswith('## Now (') for x in new.splitlines())==1;prepared.append((t,p,old,new))
updates=[]
for t,p,old,new in prepared:
 assert p.read_bytes()==old and not git(t,'status','--porcelain');paths=['docs/HANDOFF.md']
 if source and t==tree:
  assert sha(path)==source['before'];path.write_bytes(candidate.read_bytes());assert sha(path)==source['after'];paths.append(source['path'])
 p.write_bytes(new.encode('utf-8'))
 for args in [('diff','--check','--',*paths),('add','--',*paths),('commit','-m',c['message'])]:subprocess.run(['git','-c','core.fsmonitor=false',*args],cwd=t,check=True)
 branch=git(t,'branch','--show-current');updates.append({'branch':branch,'head':git(t,'rev-parse','HEAD')});(out/'receipt.json').write_text(json.dumps({'updates':updates,'config_sha256':sha(cp),'source':source,'history_preserved':True,'evidence':c.get('evidence')},indent=2)+'\n',encoding='utf-8');subprocess.run(['git','-c','core.fsmonitor=false','push','origin',branch],cwd=t,check=True)
if c.get('memory'):
 mem=Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory/project_pr-workflow.md');old=mem.read_bytes();tail=old[old.index(b'name: pr-workflow'):];(out/'project_pr-workflow.before.md').write_bytes(old);s=(root/'docs/HANDOFF.md').read_text(encoding='utf-8');now=s[s.index('## Now ('):s.index('## Work board (')];prefix='---\n\n## 2026-10-25 current: source-bound direct continuation\n\nSAME original CRYPTO/cache/shared memory. AutomationPAUSED; activework+CRYPTOsync continue.\nAllhostPython -I-Xutf8/explicitUTF8. Read actual current HANDOFF first; older notes historical.\nNo routerwrite/accountactivation/paidcall/fakecapture/attest/LIVE.\n\n'+now+'\n---\n';assert mem.read_bytes()==old;mem.write_bytes(prefix.encode('utf-8')+tail);assert mem.read_bytes().endswith(tail);(out/'memory-receipt.json').write_text(json.dumps({'after':sha(mem),'historical_tail_byteexact':True},indent=2)+'\n',encoding='utf-8')
print(json.dumps({'updates':updates,'checkpoint':str(out)}),flush=True)