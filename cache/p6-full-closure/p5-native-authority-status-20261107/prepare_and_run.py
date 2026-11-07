from pathlib import Path
import ast
import hashlib
import json
import subprocess
import sys

ROOT=Path('C:/Users/NSDAA/CRYPTO');Q=Path(__file__).resolve().parent
WORK=ROOT/'.claude/worktrees/p5-status-native-verification'
record=json.loads((Q/'CLAIM_COMMIT.json').read_text(encoding='utf-8'))
HEAD=record['head'];assert HEAD=='d1358632b9283aeb5984873aaa608b0dd789bdc2'
assert subprocess.check_output(['git','-c','core.fsmonitor=false','diff','--name-only',record['source_parent'],HEAD],cwd=WORK,text=True).strip()=='docs/HANDOFF.md'
original_proof=ROOT/'.cache/p6-full-closure/p5-native-order-machine-20261106/source-ready-v2/runtime-composition-next/implementation-inputs/nonblocking-authority-status/INVERSE_AND_SELECTOR_PROOF.json'
proof=json.loads(original_proof.read_text(encoding='utf-8'))
for name,row in proof['paths'].items():
    assert hashlib.sha256((WORK/name).read_bytes()).hexdigest()==row['sha256'],name
selectors=['tests/unit/control/test_authority_lifetime.py','tests/unit/service/test_admin_live_status.py']
minimum=0
for name in selectors:
    tree=ast.parse((WORK/name).read_text(encoding='utf-8'))
    minimum+=sum(isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef)) and node.name.startswith('test_') for node in tree.body)
    for node in ast.walk(tree):
        if isinstance(node,ast.Call) and isinstance(node.func,ast.Attribute) and node.func.attr=='parametrize' and node.args:
            try:names=ast.literal_eval(node.args[0])
            except (ValueError,TypeError):continue
            names=names.replace(' ','').split(',') if isinstance(names,str) else names
            assert 'request' not in names
(Q/'SELECTORS.txt').write_text('\n'.join(selectors)+'\n',encoding='utf-8')
old=ROOT/'.cache/p6-full-closure/p5-paper-model-keys-20261107/run_once.py'
value=old.read_text(encoding='utf-8')
for before,after in {
 "WORK=ROOT/'.claude/worktrees/p5-paper-model-keys'":"WORK=ROOT/'.claude/worktrees/p5-status-native-verification'",
 "FROZEN=Q/'frozen-0a806'":"FROZEN=Q/'frozen-d135'",
 "HEAD='0a806e6b4b8e79d07560caed6e85b654f34699e7'":f"HEAD='{HEAD}'",
 "LABEL='P5-PAPER-MODEL-KEYS-0A806-B'":"LABEL='P5-NATIVE-AUTHORITY-STATUS-D135-B'",
 "'minimum_test_functions':101":f"'minimum_test_functions':{minimum}",
 "report['outcomes']['passed']>=101":f"report['outcomes']['passed']>={minimum}",
}.items():
    assert before in value,before
    value=value.replace(before,after)
ast.parse(value)
caller=Q/'run_once.py';assert not caller.exists()
caller.write_text(value,encoding='utf-8',newline='\n')
(Q/'CALLER_PREFLIGHT.json').write_text(json.dumps({'head':HEAD,'source_parent':record['source_parent'],'all_nonhandoff_inputs_exact':True,'four_input_hashes':proof['paths'],'whole_modules':selectors,'minimum_functions':minimum,'new_literal_cases':5,'caller_sha256':hashlib.sha256(caller.read_bytes()).hexdigest(),'original_actual_caller_sha256':hashlib.sha256(old.read_bytes()).hexdigest(),'phase_accepted':False},indent=2)+'\n',encoding='utf-8')
subprocess.run([sys.executable,'-I','-B',str(ROOT/'.cache/p6-full-closure/frozen_native.py'),'freeze',str(WORK),str(Q/'frozen-d135')],cwd=ROOT,check=True)
subprocess.run([sys.executable,'-I','-B',str(caller)],cwd=ROOT,check=True)
