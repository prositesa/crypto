from pathlib import Path
import ast
import hashlib
import json
import subprocess
import sys

R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p5-native-reconciliation-runtime';Q=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/native-position-absence-preflight-v1/physical-pass-publisher-v1/algo-prepared-receiver-v1/cross-full-causal-v1'
case=json.loads((Q/'SOURCE_TEST_COMMIT.json').read_text(encoding='utf-8'));pg=json.loads((Q/'PRE_GATE_3FDF73FAC.json').read_text(encoding='utf-8'))
def git(*args):return subprocess.check_output(['git',*args],cwd=W).decode('utf-8').strip()
assert case['head']==git('rev-parse','HEAD')=='3fdf73fac97ab55448fd7dba4e3a99aff11dfa0a' and not git('status','--porcelain')
assert pg['exit_code']==0 and pg['identity_qualified'] and pg['after_clean'];assert pg['before']==pg['after']
assert git('rev-parse','HEAD:src')==pg['after']['src']==case['src_tree'];assert hashlib.sha256((R/'_wf/claude-85437152/pregate.py').read_bytes()).hexdigest()==pg['after']['tool_sha256']
assert len(case['selectors'])==2
for selector in case['selectors']:
    f,name=selector.split('::');name=name.split('[',1)[0];data=(W/f).read_bytes();assert hashlib.sha256(data).hexdigest()==case['test_sha256'];tree=ast.parse(data.decode('utf-8'));assert sum(isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name==name for n in tree.body)==1
    for node in ast.walk(tree):
        if isinstance(node,ast.Call) and isinstance(node.func,ast.Attribute) and node.func.attr=='parametrize' and node.args:
            names=ast.literal_eval(node.args[0]);names=[s.strip() for s in names.split(',')] if isinstance(names,str) else names;assert 'request' not in names
proof={'grade':'ROOT_NONAUTHOR_TEST_PREPARATION_AND_EXACT_NATIVE_PAIR_PREFLIGHT_ONLY','head':case['head'],'same_full_positive':case['selectors'][0],'cross_full_causal':case['selectors'][1],'entire_src_exact016':True,'source_predicate_finding':'E11 5e3c OPEN1 sourceonly, notyetnativecause','review':'Original two actual writer.transaction FULLs and original metadata/marker operations; exactsamepass/finance fields, auditSQL intervalorder/custody retained; newcase no RootREADY/factorygrant. Previous helper’s oldcase AST inverseexact, original positive unchanged. Negative must not be labeled qualified without positive PASS, actualRefusal later needs cause assessment. No productremedy before actual outcome.','current_pg':'PRE_GATE_3FDF73FAC.json staticGREEN159affected stillUNRUN','native_after':'RUNNING pair, no whole phase or sourceacceptance'}
(Q/'ROOT_PAIR_NATIVE_PREFLIGHT.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
label='SOURCE-CHILD-INTERVAL-3fdf73fac';run=subprocess.run([sys.executable,'-I',str(R/'_wf/claude-85437152/run_with_receipt.py'),str(W),label,'pytest','--leg','A','--label',label,'--',*case['selectors']],cwd=R);raise SystemExit(run.returncode)
