from pathlib import Path
import ast
import hashlib
import json
import subprocess
import sys

R=Path('C:/Users/NSDAA/CRYPTO');W=Path(sys.argv[1]);Q=Path(sys.argv[2]);pg_path=Path(sys.argv[3]);selector=sys.argv[4];label=sys.argv[5];pg=json.loads(pg_path.read_text(encoding='utf-8'))
def git(*args):return subprocess.check_output(['git',*args],cwd=W).decode('utf-8').strip()
assert pg['exit']==0 and pg['identity']=='PROVEN_CLEAN_UNCHANGED_TOOL_AND_INPUTS';assert git('rev-parse','HEAD')==pg['after']['head'] and not git('status','--porcelain')
assert hashlib.sha256((R/'_wf/claude-85437152/pregate.py').read_bytes()).hexdigest()==pg['after']['tool_sha256']
for f,digest in pg['after']['plans'].items():assert hashlib.sha256((R/f).read_bytes()).hexdigest()==digest
selectors=[selector,*sys.argv[6:]];digests={}
for selector in selectors:
    parts=selector.split('::');file=parts[0];tree=ast.parse((W/file).read_text(encoding='utf-8'));digests[file]=hashlib.sha256((W/file).read_bytes()).hexdigest()
    if len(parts)==2:
        name=parts[1].split('[',1)[0];assert sum(isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name==name for n in tree.body)==1
    else:assert len(parts)==1 and any(isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name.startswith('test_') for n in tree.body)
    for n in ast.walk(tree):
        if isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute) and n.func.attr=='parametrize' and n.args:
            names=ast.literal_eval(n.args[0]);names=[s.strip() for s in names.split(',')] if isinstance(names,str) else names;assert 'request' not in names
(Q/(label+'_PREFLIGHT.json')).write_text(json.dumps({'source':git('rev-parse','HEAD'),'selectors':selectors,'test_sha256':digests,'reused_current_green_pregate':str(pg_path),'grade':'EXACT_SOURCE_LITERAL_AST_SELECTOR_AND_INPUT_QUALIFICATION_ONLY'},indent=2)+'\n',encoding='utf-8')
run=subprocess.run([sys.executable,'-I',str(R/'_wf/claude-85437152/run_with_receipt.py'),str(W),label,'pytest','--leg','A','--label',label,'--',*selectors],cwd=R);raise SystemExit(run.returncode)
