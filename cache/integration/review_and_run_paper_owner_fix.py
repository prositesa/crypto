from pathlib import Path
import ast
import copy
import hashlib
import json
import subprocess
import sys

R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p5-native-paper-issuer';Q=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/paper-native-issuer-v1/native-active-configuration-v1/proven-defect-remedy-v1'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def git(*args):return subprocess.check_output(['git',*args],cwd=W).decode('utf-8').strip()
ready=json.loads((Q/'REVIEW_AND_NATIVE_READY.json').read_text(encoding='utf-8'))
assert git('rev-parse','HEAD')==ready['head']=='0c7cd7f535bb57c0f10f57a793d82baebea6601d' and not git('status','--porcelain')
proof=json.loads((Q/'SOURCE_INVERSE_PROOF.json').read_text(encoding='utf-8'));base=proof['base']
edits=[('src/trader/risk/native_paper.py','NativePaperBackend','publish'),('src/trader/risk/paper_config.py','NativePaperConfigurationOwner','observe_native_read'),('src/trader/store/repos/paper.py','PaperRepository','_publish_native_configuration')]
inverse={}
for path,cls,method in edits:
    assert sha(W/path)==proof['modules'][path]['sha256']
    tree=ast.parse((W/path).read_text(encoding='utf-8'));node=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name==cls);fn=next(n for n in node.body if isinstance(n,ast.FunctionDef) and n.name==method)
    if method=='publish':
        assert isinstance(fn.body[1],ast.If) and 'work._backend' in ast.unparse(fn.body[1].test)
        del fn.body[1]
    elif method=='_publish_native_configuration':
        assert isinstance(fn.body[0],ast.If) and 'self._native_owner' in ast.unparse(fn.body[0].test)
        del fn.body[0]
    else:
        loc=[i for i,n in enumerate(fn.body) if isinstance(n,ast.Expr) and ast.unparse(n)=='self._current()'];assert len(loc)==1
        statement=fn.body.pop(loc[0]);fn.body.insert(1,statement)
    old=ast.parse(git('show',base+':'+path));assert ast.dump(tree)==ast.dump(old),path;inverse[path]='INDEPENDENT_WHOLE_MODULE_INVERSE_EXACT'
assert not git('diff',base,ready['source_head'],'--','tests')
assert git('diff','--name-only',ready['source_head'],ready['head']).splitlines()==['docs/HANDOFF.md']
pg=json.loads((Q/'DEFAULT_PREGATE.json').read_text(encoding='utf-8'))
assert pg['exit']==0 and pg['held'] and pg['before']==pg['after']
assert pg['after']['head'].strip()==ready['source_head']
assert sha(Q/'DEFAULT_PREGATE.json')==ready['pregate_sha']
assert sha(R/'_wf/claude-85437152/pregate.py')==pg['tool_sha']
plans={'.cache/p5-design/PLAN.md':'d89bdc11cbe75db335600f370718db711addc1f9de7547673d20bbfba7db30b2','.cache/brain-design/PLAN.md':'0b990ed7e9893675b4855a37992e328b795a8c2efad1e03d796a7762717dd216'}
for path,pin in plans.items():assert sha(R/path)==pin
for selector in ready['selectors']:
    path,name=selector.split('::');tree=ast.parse((W/path).read_text(encoding='utf-8'));assert sum(isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name==name for n in tree.body)==1
    for node in ast.walk(tree):
        if isinstance(node,ast.Call) and isinstance(node.func,ast.Attribute) and node.func.attr=='parametrize' and node.args:
            names=ast.literal_eval(node.args[0]);assert 'request' not in ([s.strip() for s in names.split(',')] if isinstance(names,str) else names)
review={'status':'CLOSED0_FIXED_DELTA_SOURCE_ONLY','reviewer':'Root01a187fc, nonauthor UIDfix','source':ready['source_head'],'carrier':ready['head'],'independent_inverses':inverse,'findings':[],'conclusions':['Optional cfg-free financial read still authenticates actual issued work/returned/current before returning; configuration association and executable paths retain strict _current','Both actual work variants bind exact backend before callbacks; Store configuration variant additionally binds exact nativeowner/backend before Writer effects','No source tests/deadlines/initial activation/physical FULL/financial accounting or original source policies changed'],'limits':'Actual target2 after UNRUN; originalpositive500 performance remainsOPEN. No batch/phase acceptance.'}
(Q/'INDEPENDENT_ROOT_FIXED_DELTA_REVIEW.json').write_text(json.dumps(review,indent=2)+'\n',encoding='utf-8')
(Q/'ROOT_OFFICIAL_PAIR_QUALIFICATION.json').write_text(json.dumps({'head':ready['head'],'review':review['status'],'defaultPG':ready['source_head'],'docs_only_carrier':True,'current_plans':plans,'selectors':ready['selectors'],'positive500':'OPEN; foreign control ends originalnormalA activation, may retain separate timeout evenafterownershiprefusal proven'},indent=2)+'\n',encoding='utf-8')
label='PAPER-OWNER-FIX-0c7c'
run=subprocess.run([sys.executable,'-I',str(R/'_wf/claude-85437152/run_with_receipt.py'),str(W),label,'pytest','--leg','A','--label',label,'--',*ready['selectors']],cwd=R)
raise SystemExit(run.returncode)
