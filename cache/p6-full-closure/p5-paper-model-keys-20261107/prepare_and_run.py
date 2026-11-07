from pathlib import Path
import ast
import hashlib
import json
import subprocess
import sys

ROOT=Path('C:/Users/NSDAA/CRYPTO');Q=Path(__file__).resolve().parent
WORK=ROOT/'.claude/worktrees/p5-paper-model-keys'
source=json.loads((Q/'SOURCE_COMMIT.json').read_text(encoding='utf-8'))
assert source['head']=='0a806e6b4b8e79d07560caed6e85b654f34699e7'
assert source['minimum_test_functions']==101
old=ROOT/'.cache/p6-full-closure/p5-plan-liquidation-none-20261107/run_once.py'
value=old.read_text(encoding='utf-8')
for before,after in {
 "WORK=ROOT/'.claude/worktrees/p5-plan-liquidation-none'":"WORK=ROOT/'.claude/worktrees/p5-paper-model-keys'",
 "FROZEN=Q/'frozen-37830'":"FROZEN=Q/'frozen-0a806'",
 "HEAD='37830a7191d231b8f7b774cfbc3bcf1acba24f2b'":"HEAD='0a806e6b4b8e79d07560caed6e85b654f34699e7'",
 "LABEL='P5-PLAN-LIQUIDATION-37830-B'":"LABEL='P5-PAPER-MODEL-KEYS-0A806-B'",
 "'minimum_test_functions':27":"'minimum_test_functions':101",
 "report['outcomes']['passed']>=27":"report['outcomes']['passed']>=101",
}.items():
    assert before in value,before
    value=value.replace(before,after)
ast.parse(value)
caller=Q/'run_once.py';assert not caller.exists()
caller.write_text(value,encoding='utf-8',newline='\n')
(Q/'CALLER_PREFLIGHT.json').write_text(json.dumps({'head':source['head'],'caller_sha256':hashlib.sha256(caller.read_bytes()).hexdigest(),'reused_actual_caller_sha256':hashlib.sha256(old.read_bytes()).hexdigest(),'selectors':(Q/'SELECTORS.txt').read_text(encoding='utf-8').splitlines(),'minimum_test_functions':101,'new_cases':27,'scope':'ONE first original frozen Linux B affected whole config three-module run','phase_accepted':False},indent=2)+'\n',encoding='utf-8')
subprocess.run([sys.executable,'-I','-B',str(ROOT/'.cache/p6-full-closure/frozen_native.py'),'freeze',str(WORK),str(Q/'frozen-0a806')],cwd=ROOT,check=True)
subprocess.run([sys.executable,'-I','-B',str(caller)],cwd=ROOT,check=True)
