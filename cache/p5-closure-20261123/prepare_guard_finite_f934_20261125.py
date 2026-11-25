from pathlib import Path
import ast, hashlib, importlib.util, json, subprocess, sys
R=Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO');C=Path('C:/Users/NSDAA/CRYPTO');A=C/'.cache/integration/p5-continuity-20261124'
BASE='f934771a5f56900618d49d471c6befb02a48e98b';ROOT='03daab15d358931a7eb8a314e5e0e6aaa2547bab'
S=R/'.cache/p5-guard-finite-f934-20261125';D=A/'guard-finite-f934-20261125/core';W=R/'.cache/p5-workers/guard-finite-f934-20261125';BRANCH='codex/p5-guard-finite-f934-20261125'
MANIFEST='1a2bfb40455b753f78a09b5557cdcf4827c607d4203347594d47fdb56b8a4876'
def mod(name,path):
    s=importlib.util.spec_from_file_location(name,path);o=importlib.util.module_from_spec(s);s.loader.exec_module(o);return o
g=mod('finite_f934_git',R/'.cache/p5-closure-20261123/checked_git_evidence.py');c=mod('finite_f934_commit',C/'_wf/codex-01a20b61/checked_commit.py')
assert g.git(R,'rev-parse','HEAD')==ROOT and not g.git(R,'status','--porcelain')
D.mkdir(parents=True,exist_ok=False)
subprocess.run([sys.executable,'-I',str(R/'.cache/p5-closure-20261123/preserve_source_packet.py'),str(S/'manifest.json'),MANIFEST,str(D)],check=True)
m=json.loads((D/'manifest.json').read_bytes());assert m['base']==BASE and len(m['files_to_adopt'])==1
row=m['files_to_adopt'][0];name=row['target'];assert name=='tests/unit/service/test_native_paper_fill_protection.py'
body=(D/Path(row['candidate']).name).read_bytes();assert hashlib.sha256(body).hexdigest()==row['sha256']
before=g.runner(['git','-C',str(R),'show',BASE+':'+name]).stdout
assert hashlib.sha256(before).hexdigest()==row['before_sha256'];assert before==(D/'fill.before.py').read_bytes()
tree=ast.parse(body);old=ast.parse((D/'finite-v3.reference.py').read_bytes())
for cls in ('_FiniteThread','_FiniteGuardMonitor'):
    assert ast.dump(next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name==cls),include_attributes=False)==ast.dump(next(n for n in old.body if isinstance(n,ast.ClassDef) and n.name==cls),include_attributes=False)
assert hashlib.sha256((D/'unit.reference.py').read_bytes()).hexdigest()==m['unit_reuse']['sha256']=='525f714de05c30118bba4275c4bb2b572c901f67578712afdf02d1256b253d6e'
assert not W.exists();g.runner(['git','-C',str(R),'worktree','add','-b',BRANCH,str(W),BASE])
(W/name).write_bytes(body)
for doc in ('docs/HANDOFF.md','docs/evidence/phase-5/report.md'):
    p=W/doc;p.write_text(p.read_text(encoding='utf-8')+'\n\nIsolated finite f934 diagnostic overlay 1a2bfb40: product remains exact f934, original failed Fill subjects/spies/5s6s held. Root current03 is a distinct source; this is no current03/phase certificate. Exact prior finite monitor/thread AST and unit525f pass77b04d reused, no unit replay. Six of16 local targets rotate to changed codec/risk costs; first economic exception gets bounded post-failure scalar sampling only, original predicate UNKNOWN/non-atomic. No authority/deadline/progress changes. ONE original native/test3 failure run after full official frozen PG; no acceptance or product merge.\n',encoding='utf-8',newline='\n')
c.pipeline(W,'test: observe current codec protection costs on finite f934 diagnostic',[name,'docs/HANDOFF.md','docs/evidence/phase-5/report.md'],None,g.runner,expected_head=BASE)
head=g.git(W,'rev-parse','HEAD');actual=g.git(W,'diff','--name-only',BASE,head).splitlines();assert sorted(actual)==sorted([name,'docs/HANDOFF.md','docs/evidence/phase-5/report.md']);assert not g.git(W,'status','--porcelain')
proof={'base':BASE,'head':head,'source':str(W),'product_unchanged':True,'paths':[{'path':name,'sha256':row['sha256']}],'test_sha256':row['sha256'],'unit_exact_monitor_AST_and_prior_pass_reused':True,'unit_replayed':False,'direct_review':'Root complete candidate/proof/patch read; original error re-raised, scalar failure-only read marked non-atomic/UNKNOWN, finite lifecycle exact','phase_acceptance':False}
(D.parent/'source-proof.json').write_text(json.dumps(proof,indent=2)+'\n')
g.runner(['git','-C',str(W),'push','origin','HEAD:'+BRANCH]);print(json.dumps(proof))
