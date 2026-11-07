from pathlib import Path
import ast,hashlib,json,subprocess
R=Path('C:/Users/NSDAA/CRYPTO'); W=R/'.claude/worktrees/p6-attestd-runkinds'; Q=Path(__file__).parent
def run(a): return subprocess.check_output(a,cwd=W,text=True,encoding='utf-8').strip()
assert not run(['git','status','--porcelain'])
origin='ebb2840e7f0b80f9b352d1b9a465d28466395c1c'; base=run(['git','rev-parse','HEAD'])
proof=[]
rules={'scripts/linux_gate.py':{'PYTEST_TIMEOUT_S':(10800,21600),'ARM64_TIMEOUT_S':(5400,21600),'SLOT_WAIT_S':(7200,21600)},'scripts/linux_uid_peer_fixture.py':{'MAX_BROKER_SECONDS':(11100,21900)}}
for path, changes in rules.items():
 p=W/path; before=p.read_bytes(); old=ast.parse(before.decode('utf-8')); text=before.decode('utf-8'); lines=text.splitlines(keepends=True); found=set()
 for node in old.body:
  name=node.target.id if isinstance(node,ast.AnnAssign) and isinstance(node.target,ast.Name) else node.targets[0].id if isinstance(node,ast.Assign) and len(node.targets)==1 and isinstance(node.targets[0],ast.Name) else None
  if name in changes:
   a,b=changes[name]; assert isinstance(node.value,ast.Constant) and node.value.value==a
   line=lines[node.lineno-1]; assert line.count(str(a))==1
   lines[node.lineno-1]=line.replace(str(a),str(b),1); found.add(name)
 assert found==set(changes)
 text=''.join(lines)
 first=next(iter(changes))
 marker=next(x for x in text.splitlines(keepends=True) if x.startswith(first+':') or x.startswith(first+' ='))
 text=text.replace(marker,'# User 2026-11-07: all long gate budgets 6 h; reviewed PR148 source dependency.\n'+marker,1)
 new=ast.parse(text)
 for node in new.body:
  name=node.target.id if isinstance(node,ast.AnnAssign) and isinstance(node.target,ast.Name) else node.targets[0].id if isinstance(node,ast.Assign) and len(node.targets)==1 and isinstance(node.targets[0],ast.Name) else None
  if name in changes: node.value.value=changes[name][0]
 assert ast.dump(new,include_attributes=False)==ast.dump(old,include_attributes=False)
 p.write_text(text,encoding='utf-8',newline='\n'); proof.append({'path':path,'before_sha256':hashlib.sha256(before).hexdigest(),'after_sha256':hashlib.sha256(p.read_bytes()).hexdigest(),'inverse_ast_exact':True})
p=W/'tests/unit/scaffold/test_linux_gate.py'; before=p.read_bytes(); text=before.decode('utf-8'); assert text.count('--lifetime=10830')==1
text=text.replace('--lifetime=10830','--lifetime=21630',1)
assert ast.dump(ast.parse(text.replace('--lifetime=21630','--lifetime=10830',1)),include_attributes=False)==ast.dump(ast.parse(before.decode('utf-8')),include_attributes=False)
p.write_text(text,encoding='utf-8',newline='\n'); proof.append({'path':str(p.relative_to(W)),'inverse_ast_exact':True})
result=[]; paths=list(rules)+['tests/unit/scaffold/test_linux_gate.py']
for argv in [[str(R/'.venv/Scripts/ruff.exe'),'check',*paths],[str(R/'.venv/Scripts/ruff.exe'),'format','--check',*paths],[str(R/'.venv/Scripts/mypy.exe'),'--strict',*paths]]:
 p=subprocess.run(argv,cwd=W,text=True,encoding='utf-8',capture_output=True); result.append({'argv':argv,'exit':p.returncode,'output':p.stdout+p.stderr})
 (Q/'GATE6H_FORWARDPORT_STATICS.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8'); print(p.stdout,p.stderr)
 if p.returncode: raise SystemExit(p.returncode)
proofdata={'base':base,'original_reviewed_dependency':origin,'proof':proof,'no_full_train_import':True,'native':'UNRUN'}
(Q/'GATE6H_FORWARDPORT_PROOF.json').write_text(json.dumps(proofdata,indent=2)+'\n',encoding='utf-8')
p=W/'docs/HANDOFF.md'; prior=p.read_bytes(); text=prior.decode('utf-8')
body='CURRENT user6h dependency forwardported from reviewed PR148ebb2840e7 onto ordinary PR48 parentc04f7edbc: only three long gate constants21600, broker21900 and pinned21630; inverse AST exact for every other node, short bounds/judges/assertions unchanged, no fulltrain ancestry imported. Ruff/format/strictmypy3 PASS. Actual reviewed child150 head662da30e8 is an ordinary merge ancestor; parent retained12 current-context/keyword/pin/docs fixture repair staticGREEN, native stillUNRUN. Next immutable failed12-only nativeA plus required6h changed-scaffold literal control, before/after source/physical/index/caller/image/CID guards. No2975 replay. Nativepin witnesses/currentARM/fullgate/childresiduals/batchreview/verifiedMAIN/release/full5/6 OPEN.'
lines=text.splitlines()
for i,line in enumerate(lines):
 if line.startswith('- **ROOT child150 parent integration CURRENT:'): lines[i]='- **ROOT child150 parent integration CURRENT:** '+body
 if line.startswith('| PR48 child150 parent integration |'): lines[i]='| PR48 child150 parent integration | Root01a187fc / win-naji | '+body+' |'
assert p.read_bytes()==prior; p.write_text('\n'.join(lines)+'\n',encoding='utf-8',newline='\n')
for a in [['git','diff','--check'],['git','add','--',*paths,'docs/HANDOFF.md'],['git','commit','-m','build: forwardport reviewed six-hour gate dependency to current PR48'],['git','push','origin','claude/p6-attestd-runkinds']]: subprocess.run(a,cwd=W,check=True)
head=run(['git','rev-parse','HEAD']); assert run(['git','ls-remote','origin','refs/heads/claude/p6-attestd-runkinds']).split()[0]==head
print(head)
