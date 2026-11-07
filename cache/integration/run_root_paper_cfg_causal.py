from pathlib import Path
import ast
import hashlib
import json
import subprocess
import sys

R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p5-native-paper-issuer';Q=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/paper-native-issuer-v1/native-active-configuration-v1/optional-cfg-read-withdrawal-causal-v1';ready=json.loads((Q/'ROOT_NATIVE_CASES_READY.json').read_text(encoding='utf-8'));pg_path=Path(ready['pg_receipt']);assert hashlib.sha256(pg_path.read_bytes()).hexdigest()==ready['pg_receipt_sha256'];pg=json.loads(pg_path.read_text(encoding='utf-8'))
def git(*args):return subprocess.check_output(['git',*args],cwd=W).decode('utf-8').strip()
assert git('rev-parse','HEAD')==ready['head']=='c9329fd9896ed3724bdbd58fe8961b9dad291557' and not git('status','--porcelain');assert pg['exit_code']==0 and pg['source_semantic_inputs_held'];assert set(git('diff','--name-only',pg['after']['head'],ready['head']).splitlines())=={'docs/HANDOFF.md'}
assert hashlib.sha256((R/'_wf/claude-85437152/pregate.py').read_bytes()).hexdigest()==pg['after']['tool_sha256']
current={f:hashlib.sha256((R/f).read_bytes()).hexdigest() for f in pg['after']['current_plan_sha256']};old=pg['after']['current_plan_sha256'];assert current['.cache/p5-design/PLAN.md']==old['.cache/p5-design/PLAN.md']
brain=(R/'.cache/brain-design/PLAN.md').read_bytes();marker=b'## AMENDMENT PORTAL-REACT-TS-20261108';assert brain.count(marker)==1;prefix=brain.split(marker)[0];candidates=[prefix,prefix[:-1],prefix.rstrip(b'\n')+b'\n'];assert any(hashlib.sha256(data).hexdigest()==old['.cache/brain-design/PLAN.md'] for data in candidates);assert b'No Phase5/6/7/8 source rewrite or repeated passed tests' in brain.split(marker)[1]
digests={}
for selector in ready['selectors']:
    f,name=selector.split('::');data=(W/f).read_bytes();assert hashlib.sha256(data).hexdigest()==ready['test_sha256'];digests[f]=ready['test_sha256'];tree=ast.parse(data.decode('utf-8'));assert sum(isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name==name for n in tree.body)==1
    for node in ast.walk(tree):
        if isinstance(node,ast.Call) and isinstance(node.func,ast.Attribute) and node.func.attr=='parametrize' and node.args:
            names=ast.literal_eval(node.args[0]);names=[x.strip() for x in names.split(',')] if isinstance(names,str) else names;assert 'request' not in names
proof={'grade':'ROOT_EXACT_DIAGNOSTIC_SOURCE_AND_ADDITIVE_SCOPE_PREFLIGHT','head':ready['head'],'pregate_head':pg['after']['head'],'only_diff':'docs/HANDOFF.md; every code/test/data/config input exact','passed_default_pg':'163 affected paths pending whole acceptance; no testcount orgatewaiver','scope_qualification':{'old':old,'current':current,'new_brain_change':'Byte-exact old6afd prefix plus P17-20 PORTAL React/TS appendix only. Actual appendix explicitly forbids5/6/7/8 rewrite/replay; existing normal5/6 codechecks retained, no arbitrary mismatch override.'},'selectors':ready['selectors'],'test_sha256':digests,'review_scope':'E11 original10source+4test OPEN3; actualnativecauses UNRUN, normalRuntime backend-swap theory withdrawn. Real directB.publish(issuedarmedAwork), actualfinancialread afteroptionalclose, actualauditedprefixpositive. No inventedwork/root/native permission.','native':'RUNNING diagnostic3; positive mustqualify before interpreting negatives; no productremedy/phaseclaim'};(Q/'ROOT_PREFLIGHT.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
label='PAPER-CFG-CAUSE-c9329fd98';run=subprocess.run([sys.executable,'-I',str(R/'_wf/claude-85437152/run_with_receipt.py'),str(W),label,'pytest','--leg','A','--label',label,'--',*ready['selectors']],cwd=R);raise SystemExit(run.returncode)
