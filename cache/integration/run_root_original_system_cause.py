from pathlib import Path
import ast
import hashlib
import json
import subprocess
import sys

R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p5-system-startup-recovery'
Q=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/system-startup-recovery-v1/fresh-journal-identity-remedy-v1'
def git(*args):return subprocess.check_output(['git',*args],cwd=W).decode('utf-8').strip()
receipt=json.loads((Q/'CORRECTED_PREPARATION_DEFAULT_PREGATE_RECEIPT.json').read_text(encoding='utf-8'))
assert receipt['exit']==0 and receipt['identity']=='PROVEN_CLEAN_UNCHANGED_TOOL_AND_INPUTS'
assert git('rev-parse','HEAD')==receipt['after']['head']=='cbeb195ffca7459712ec1d650b9cd0561cf68aee'
assert not git('status','--porcelain')
assert hashlib.sha256((R/'_wf/claude-85437152/pregate.py').read_bytes()).hexdigest()==receipt['after']['pregate_tool_sha256']
for name,digest in receipt['after']['current_plan_sha256'].items():assert hashlib.sha256((R/name).read_bytes()).hexdigest()==digest
f='tests/unit/service/test_system_startup_recovery.py';name='test_original_system_resume_keeps_core_loop_live_while_full_writer_is_held'
test=(W/f).read_bytes();tree=ast.parse(test.decode('utf-8'))
assert sum(isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name==name for n in tree.body)==1
for n in ast.walk(tree):
    if isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute) and n.func.attr=='parametrize' and n.args:
        v=ast.literal_eval(n.args[0]);names=[s.strip() for s in v.split(',')] if isinstance(v,str) else list(v);assert 'request' not in names
selector=f+'::'+name
proof={'grade':'EXACT_FROZEN_SOURCE_AND_LITERAL_AST_SELECTOR_PRE_NATIVE','source':git('rev-parse','HEAD'),'selector':selector,'test_sha256':hashlib.sha256(test).hexdigest(),'reused_default_pregate':str(Q/'CORRECTED_PREPARATION_DEFAULT_PREGATE_RECEIPT.json'),'all_source_tool_plan_inputs_unchanged':True,'original_cause':'UNMEASURED before this original diagnostic','permission':'Claude Docker turn release acknowledged on canonical179a1a58e, preserve at most2Claude slots. Router untouched.'}
(Q/'ROOT_ACTUAL_DIAGNOSTIC_PREFLIGHT.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
label='E11-SYSTEM-ORIGINAL-cbeb'
run=subprocess.run([sys.executable,'-I',str(R/'_wf/claude-85437152/run_with_receipt.py'),str(W),label,'pytest','--leg','A','--label',label,'--',selector],cwd=R)
raise SystemExit(run.returncode)
