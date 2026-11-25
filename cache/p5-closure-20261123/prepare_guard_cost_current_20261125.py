from pathlib import Path
import ast
import hashlib
import importlib.util
import json
R=Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
C=Path('C:/Users/NSDAA/CRYPTO')
A=C/'.cache/integration/p5-continuity-20261124'
D=A/'guard-cost-current-20261125/core'
W=R/'.cache/p5-workers/guard-cost-current-20261125'
BRANCH='codex/p5-guard-cost-current-20261125'
BASE='f58ae3cadc809f6586c96d9dd856d0670b557c0f'
FILE='tests/unit/service/test_native_paper_fill_protection.py'
def mod(name,path):
    s=importlib.util.spec_from_file_location(name,path)
    o=importlib.util.module_from_spec(s)
    s.loader.exec_module(o)
    return o
g=mod('guard_cost_git',R/'.cache/p5-closure-20261123/checked_git_evidence.py')
c=mod('guard_cost_commit',C/'_wf/codex-01a20b61/checked_commit.py')
assert g.git(R,'rev-parse','HEAD')==BASE and not g.git(R,'status','--porcelain')
manifest=(D/'MANIFEST.json').read_bytes()
assert hashlib.sha256(manifest).hexdigest()=='6c96f2330f060ae52233f4f951aa54365994e063b23764fca1c583592f18e7e1'
before=(D/'before'/FILE).read_bytes()
candidate=(D/'candidate'/FILE).read_bytes()
assert (R/FILE).read_bytes()==before
assert hashlib.sha256(candidate).hexdigest()=='fe29bcf9afa05e0f6b49e57a46a7dabf1454101b2e9be9405f1b67abda0b422d'
def subjects(raw):
    return {n.name:ast.dump(n,include_attributes=False) for n in ast.parse(raw).body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name!='protection_cause'}
assert subjects(before)==subjects(candidate)
assert not W.exists()
g.runner(['git','-C',str(R),'worktree','add','-b',BRANCH,str(W),BASE])
(W/FILE).write_bytes(candidate)
for name in ('docs/HANDOFF.md','docs/evidence/phase-5/report.md'):
    p=W/name
    p.write_text(p.read_text(encoding='utf-8')+'\n\nIsolated current Guard-cost diagnostic fixture only: manifest6c96f233/testfe29bcf9, original product and subjects held. Defined result enums/first caller names, two fixed native kernel metadata samples and bounded first-Guard/up-to8 actual worker callback CPU profiles retain original calls/results/errors/Future directly. No product deadline change; profile overhead NOT_ISOLATED, other worker/other-loop-task attribution UNKNOWN. Actual native stdlib identity was not attested by Windows preparation. Original current native97.19/ae64 remains RED; no qualifying/performance/phase claim.\n',encoding='utf-8',newline='\n')
c.pipeline(W,'test: measure bounded current Guard and Writer CPU costs',[FILE,'docs/HANDOFF.md','docs/evidence/phase-5/report.md'],None,g.runner,expected_head=BASE)
head=g.git(W,'rev-parse','HEAD')
assert not g.git(W,'diff','--name-only',BASE,head,'--','src','scripts')
proof={'base':BASE,'head':head,'source':str(W),'branch':BRANCH,'clean':not g.git(W,'status','--porcelain'),'product_unchanged':True,'original_subjects_AST_held':True,'test_sha256':hashlib.sha256(candidate).hexdigest(),'manifest_sha256':hashlib.sha256(manifest).hexdigest(),'root_direct_review':'All bounded observer bodies +actual original Future/callback/error/profiling hook/source contracts read; diagnostic only','review_scope':'ROOT_DIRECT_DIAGNOSTIC_NOT_INDEPENDENT_OR_PHASE_APPROVAL','runtime':False,'phase_acceptance':False}
(D.parent/'source-proof.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
g.runner(['git','-C',str(W),'push','origin','HEAD:'+BRANCH])
print(json.dumps({'head':head,'source':str(W),'phase_acceptance':False}))
