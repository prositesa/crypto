"""Reuse the two exact prior probe files on current code; no runtime or test replay."""
from pathlib import Path
import hashlib,importlib.util,json
R=Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO');C=Path('C:/Users/NSDAA/CRYPTO');A=C/'.cache/integration/p5-continuity-20261124';H='b06dc8efd352e8b69f8337b860206993ef080e00';CODE='e98fb3f62c13ca1b085adbe390de6737c9863eac';OLD='1fe593472819b4f0fbd7d351ab8da0690d9bd7a9';OLD_BASE='b13c6bedfc8d3365bee8bbddc3d10d3e26aacdba';W=R/'.cache/p5-workers/native-quality-current-20261126';BRANCH='codex/p5-native-quality-current-20261126';D=A/'native-quality-current-20261126'
s=importlib.util.spec_from_file_location('quality_worker_git',R/'.cache/p5-closure-20261123/checked_git_evidence.py');g=importlib.util.module_from_spec(s);s.loader.exec_module(g)
assert g.git(R,'rev-parse','HEAD')==H and not g.git(R,'status','--porcelain')
assert not g.git(R,'diff','--name-only',CODE,H,'--','.',':(exclude)docs/**')
names=['src/trader/sys/service/paper_financial_source.py','tests/unit/service/test_native_paper_fill_protection.py']
pending={};proof=[]
for n in names:
 before=g.runner(['git','-C',str(R),'show',OLD_BASE+':'+n]).stdout
 assert (R/n).read_bytes()==before,'Prior probe has a different executable base: '+n
 candidate=g.runner(['git','-C',str(R),'show',OLD+':'+n]).stdout
 pending[n]=candidate
 proof.append({'path':n,'before_sha256':hashlib.sha256(before).hexdigest(),'reused_candidate_sha256':hashlib.sha256(candidate).hexdigest()})
assert not W.exists() and not D.exists()
D.mkdir(parents=True)
g.runner(['git','-C',str(R),'worktree','add','-b',BRANCH,str(W),H])
assert g.git(W,'rev-parse','HEAD')==H and not g.git(W,'status','--porcelain')
for n,data in pending.items():(W/n).write_bytes(data)
state={'base':H,'product_source_code':CODE,'worker':str(W),'branch':BRANCH,'reused_probe_head':OLD,'before_whole_files_equal_prior_probe_base':True,'files':proof,'guard_subject_AST_and_original_clock_read_order':'PRIOR_EXACT_SOURCE_PROOF_1fe_REUSED','finite_monitor_lifecycle_unit':'77b04dab_REUSED_NO_REPLAY_IMPLEMENTATION_IDENTICAL','state':'TWO_PRIOR_PROBE_FILES_REUSED_AWAITING_NEW_QUALITY_PACKET_NO_RUNTIME','never_merge':True,'new_tests':0,'runtime':False}
(D/'preparation.json').write_text(json.dumps(state,indent=2)+'\n');p=A/'current-v7.json';v=json.loads(p.read_text());v['p5_native_quality_diagnostic']=state;p.write_text(json.dumps(v,indent=2)+'\n');print(json.dumps(state))
