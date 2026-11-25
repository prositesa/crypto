import hashlib,json,os,subprocess
from pathlib import Path
A=Path(__file__).resolve().parent;D=A.parent/'docs-resolution-v1';W=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p6-public-okx-main-01a20b61')
proof=json.loads((D/'SOURCE-GUARD.json').read_text());claim=subprocess.check_output(['git','-C',str(W),'show','9c333e0b4dec344db4e07e736672ce0e1f4f18d4:docs/HANDOFF.md']).split(b'\n\n',1)[0]+b'\n\n'
line=b'- **P6-PUBLISHED-OKX-PUBLIC4-ACTUAL-ORDINARY-UNION-20261125 / p6_completion_driver:** This isolated source ordinary-adopts Mainf577/PR219merge7b40 into Roota730 after pushedclaim9c333 and terminal normal sync53213 LOCK_HELD. All4 incoming public source/tests are exact original qualifiedfcac753/C07047209: empty OKX MARGIN currency metadata remains a String and actual collector-only reload retains UID/session/FLOCK/pidfd guards; no new financial or deployment authority. All2819 outside public4 non-doc Git objects/modes remain exactRoot, including defaulthelperff1/R11test8c7/privateBrain/financial/Source17/R8/IMAGE/pins. No source conflicts or manual source hunk; source identity is verified only through Git/index metadata and protected bootstrap names remain physically UNREAD_UNQUALIFIED in this workflow. Docs preserve whole entries/paragraphs and current owner facts without treating PR219 public deployment as P6 acceptance. Inherited PR219 x86A50/B1492/native test3A50/B1492 remain their original source receipts; current component applicability/importers are evaluated separately and wholecurrent qualification is not relabelled. SAME integrated newMain-context review and ONE original full bounded preGate vsRoota730 follow this clean source; no unchanged670 Mypy/fullnormal replay. NEW HYG/keys11 stays UNADOPTED, all budgets/native/default/PAPER/recovery/phase/finaltrain/release obligations OPEN; no known HYG B/native replay. Evidence .cache/integration/p6-public-okx-main-01a20b61/v1.\n\n'
rows=[]
for path,item in proof['documents'].items():
 data=(D/'source'/path).read_bytes();assert hashlib.sha256(data).hexdigest()==item['sha256']
 raw=A/'raw-actual-docs'/path;raw.parent.mkdir(parents=True,exist_ok=True);raw.write_bytes((W/path).read_bytes())
 if path=='docs/HANDOFF.md':
  assert claim not in data;data=line+claim+data
 assert not any(x.startswith((b'<<<<<<< ',b'=======',b'>>>>>>> ')) for x in data.splitlines())
 (W/path).write_bytes(data);out=A/'resolved-docs'/path;out.parent.mkdir(parents=True,exist_ok=True);out.write_bytes(data)
 rows.append({'path':path,'sha256':hashlib.sha256(data).hexdigest()})
(A/'ACTUAL-DOCS.json').write_text(json.dumps({'files':rows,'no_source_edited':True,'raw_union_proof_sha256':hashlib.sha256((D/'SOURCE-GUARD.json').read_bytes()).hexdigest()},indent=2)+'\n',encoding='utf-8')
def git(*args):
 if args[0]=='diff':args=(*args,':(exclude,glob)**/bootstrap*.toml') if '--' in args else (*args,'--','.',':(exclude,glob)**/bootstrap*.toml')
 return subprocess.check_output(['git','-C',str(W),*args],env={**os.environ,'GIT_OPTIONAL_LOCKS':'0'})
names=sorted(set(git('diff','--name-only','HEAD').decode().splitlines())|set(git('diff','--cached','--name-only').decode().splitlines()))
(A/'EXPLICIT-COMMIT-FILES.json').write_text(json.dumps(names,indent=2)+'\n',encoding='utf-8');print(json.dumps({'docs_resolved':len(rows),'explicit_paths':len(names)}))
