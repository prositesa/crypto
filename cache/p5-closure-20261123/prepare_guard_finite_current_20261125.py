from pathlib import Path
import ast
import hashlib
import importlib.util
import json
R=Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO');C=Path('C:/Users/NSDAA/CRYPTO');A=C/'.cache/integration/p5-continuity-20261124'
D=A/'guard-finite-current-20261125/core';W=R/'.cache/p5-workers/guard-finite-current-20261125';BRANCH='codex/p5-guard-finite-current-20261125';BASE='c39ccbd355f1a3addbefb26d859b5259b7bc166a'
def mod(name,path):
    s=importlib.util.spec_from_file_location(name,path);o=importlib.util.module_from_spec(s);s.loader.exec_module(o);return o
g=mod('finite_prepare_git',R/'.cache/p5-closure-20261123/checked_git_evidence.py');c=mod('finite_prepare_commit',C/'_wf/codex-01a20b61/checked_commit.py')
assert g.git(R,'rev-parse','HEAD')==BASE and not g.git(R,'status','--porcelain')
raw=(D/'manifest.json').read_bytes();assert hashlib.sha256(raw).hexdigest()=='e1149aacfb3059e7f7a089a6c3fa5376ed821665d3a01543bd8af602ab40246f';m=json.loads(raw)
pending={}
for row in m['files_to_adopt']:
    name=row['path'];body=(D/Path(row['candidate']).name).read_bytes();assert hashlib.sha256(body).hexdigest()==row['sha256'];ast.parse(body)
    if row['before_sha256'] is None:assert not (R/name).exists()
    else:assert hashlib.sha256((R/name).read_bytes()).hexdigest()==row['before_sha256']
    pending[name]=body
assert not W.exists();g.runner(['git','-C',str(R),'worktree','add','-b',BRANCH,str(W),BASE])
for name,body in pending.items():(W/name).write_bytes(body)
for name in ('docs/HANDOFF.md','docs/evidence/phase-5/report.md'):
    p=W/name;p.write_text(p.read_text(encoding='utf-8')+'\n\nIsolated finite monitoring diagnostic overlay e1149aac only. Product/currentRootc39 and permanent original Fill subjects/spies held. Proper3.14 local START/RESUME/RETURN/YIELD on16 exact codes, same-thread active segments and bounded own tool lifecycle; no cProfile/TPE/Future/global-event changes. Original5s/6s held; overlap/async waits/exceptions/uncaptured tails/overhead unknown. ONE deterministic actual Linux thread/tool-lifecycle control must complete GREEN before any native attempt. No production/performance/phase acceptance. Prior invalid752/b1e81deb remains preserved.\n',encoding='utf-8',newline='\n')
c.pipeline(W,'test: measure finite native protection segments with correct monitoring API',[*pending,'docs/HANDOFF.md','docs/evidence/phase-5/report.md'],None,g.runner,expected_head=BASE)
head=g.git(W,'rev-parse','HEAD');assert not g.git(W,'diff','--name-only',BASE,head,'--','src','scripts')
proof={'base':BASE,'head':head,'source':str(W),'clean':not g.git(W,'status','--porcelain'),'paths':[{'path':n,'sha256':hashlib.sha256(b).hexdigest()} for n,b in pending.items()],'product_unchanged':True,'test_sha256':hashlib.sha256((W/'tests/unit/service/test_native_paper_fill_protection.py').read_bytes()).hexdigest(),'first_run_selector':m['root_first_run_selector'],'direct_review':'Root read complete monitor, lifecycle unit, actual observer/call/Future contracts; diagnostic only','phase_acceptance':False}
(D.parent/'source-proof.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
g.runner(['git','-C',str(W),'push','origin','HEAD:'+BRANCH]);print(json.dumps({'head':head,'source':str(W),'unit_before_native':True}))
