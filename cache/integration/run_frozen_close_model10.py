from pathlib import Path
import ast
import hashlib
import json
import subprocess
import sys

r=Path('C:/Users/NSDAA/CRYPTO');w=r/'.claude/worktrees/root-close-model10-6e'
q=r/'.cache/p6-full-closure/native-execution-prerequisites-20261107/native-close-supplier-v1'
head='6e6032fa449b1f6cee2f567a09b5a181cf0c58cf'
g=lambda *a:subprocess.check_output(['git',*a],cwd=w,encoding='utf-8').strip()
assert g('rev-parse','HEAD')==head and not g('status','--porcelain')
pg=json.loads((r/'.cache/integration/close10-native-window/PG_FROZEN_CLOSE10_AFTER_TRAIN8_RECEIPT.json').read_text(encoding='utf-8'))
assert pg['exit']==0 and pg['identity']=='PROVEN_CLEAN_UNCHANGED_TOOL_AND_INPUTS'
selectors=json.loads((q/'MODEL_SELECTORS.json').read_text(encoding='utf-8'))
f=w/'tests/unit/execution/test_native_trade_close.py'
assert hashlib.sha256(f.read_bytes()).hexdigest()=='0604d35fcc15f2d23f83a5cf2b00f39a08d5c3c4edafed2b954afb65b919c45c'
t=ast.parse(f.read_text(encoding='utf-8'))
names={n.name:n for n in t.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef))}
for selector in selectors:
    assert selector.split('::')[1].split('[')[0] in names
for node in names.values():
    for d in node.decorator_list:
        if isinstance(d,ast.Call) and isinstance(d.func,ast.Attribute) and d.func.attr=='parametrize':
            value=ast.literal_eval(d.args[0]);value=value.split(',') if isinstance(value,str) else value
            assert 'request' not in value
label='ROOT-CLOSE-MODEL10-6e-ARM'
cmd=[sys.executable,'-I','-B','-X','utf8',str(r/'_wf/claude-85437152/run_with_receipt.py'),str(w),label,'router-pytest','--leg','B','--label',label,'--','-x',*selectors]
p=r/'.cache/integration/close10-native-window/NATIVE_MODEL10_PREPARED.json';assert not p.exists()
p.write_text(json.dumps({'head':head,'command':cmd,'grade':'MODEL_ONLY_NOT_NATIVE_SOURCE_AUTHORITY','source_literal_reserved_checks':True,'before_after':'official wrapper required'},indent=2)+'\n',encoding='utf-8')
raise SystemExit(subprocess.run(cmd,cwd=r).returncode)
