from pathlib import Path
import ast,hashlib,importlib.util,json
R=Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO');C=Path('C:/Users/NSDAA/CRYPTO');A=C/'.cache/integration/p5-continuity-20261124';D=A/'recovery-join-current-20261125/core';BASE='f4d5a5b44399003b2bac95ec056864bf8d538644';W=R/'.cache/p5-workers/recovery-join-current-20261125';BRANCH='codex/p5-recovery-join-observer-20261125'
def mod(name,path):
 s=importlib.util.spec_from_file_location(name,path);o=importlib.util.module_from_spec(s);s.loader.exec_module(o);return o
g=mod('recovery_probe_git',R/'.cache/p5-closure-20261123/checked_git_evidence.py');c=mod('recovery_probe_commit',C/'_wf/codex-01a20b61/checked_commit.py')
assert g.git(R,'rev-parse','HEAD')==BASE and not g.git(R,'status','--porcelain');raw=(D/'manifest.json').read_bytes();assert hashlib.sha256(raw).hexdigest()=='f897c8cf4819cc04e84895faca2539090c47b0b2c67d0a2c76263857e13b03c9';m=json.loads(raw)
body=(D/'recovery_join_probe.py').read_bytes();assert hashlib.sha256(body).hexdigest()==m['plugin_sha256'];ast.parse(body)
pending={m['plugin_target']:body,'tests/unit/service/conftest.py':b'"""Isolated recovery diagnostic fixture registration; never merge."""\n\nfrom tests.unit.service.p5_recovery_join_probe import (\n    p5_recovery_join_probe as p5_recovery_join_probe,  # noqa: PLC0414 -- pytest fixture registration\n)\n'}
assert not W.exists();g.runner(['git','-C',str(R),'worktree','add','-b',BRANCH,str(W),BASE])
for n,b in pending.items():assert not (W/n).exists();(W/n).write_bytes(b)
c.pipeline(W,'test: observe only existing recovery refusal predicates in isolated fixture',list(pending),None,g.runner,expected_head=BASE)
head=g.git(W,'rev-parse','HEAD');assert not g.git(W,'diff','--name-only',BASE,head,'--','src','scripts','deploy');proof={'base':BASE,'head':head,'source':str(W),'clean':not g.git(W,'status','--porcelain'),'paths':[{'path':n,'sha256':hashlib.sha256(b).hexdigest()} for n,b in pending.items()],'source_unchanged':True,'original_tests_unchanged':True,'registration':'import actual autouse fixture via isolated absent-before local conftest; no unsupported -p selector or nested pytest_plugins','qualification':False};(D.parent/'source-proof.json').write_text(json.dumps(proof,indent=2)+'\n');g.runner(['git','-C',str(W),'push','origin','HEAD:'+BRANCH]);print(json.dumps(proof))
