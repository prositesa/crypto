from pathlib import Path
import ast
import hashlib
import json
import subprocess
import sys

ROOT=Path('C:/Users/NSDAA/CRYPTO');Q=Path(__file__).resolve().parent
WORK=ROOT/'.claude/worktrees/p5-plan-liquidation-none'
source=json.loads((Q/'SOURCE_COMMIT.json').read_text(encoding='utf-8'))
assert source['head']=='37830a7191d231b8f7b774cfbc3bcf1acba24f2b'
assert source['minimum_test_functions']==27
original=ROOT/'.cache/p6-full-closure/p5-native-position-facts-20261107/run_once.py'
assert hashlib.sha256(original.read_bytes()).hexdigest()=='94ebd43e2a8ec0b42983d61f3f5b0afe2d86f110222339bc340bef3449b2dc31'
text=original.read_text(encoding='utf-8')
for before,after in {
    "WORK=ROOT/'.claude/worktrees/p5-native-position-facts'":"WORK=ROOT/'.claude/worktrees/p5-plan-liquidation-none'",
    "FROZEN=Q/'frozen-822b9'":"FROZEN=Q/'frozen-37830'",
    "HEAD='822b908c2a2f78ae846016a672e8308fadf533c0'":"HEAD='37830a7191d231b8f7b774cfbc3bcf1acba24f2b'",
    "LABEL='P5-POSITION-FACTS-822B9-B'":"LABEL='P5-PLAN-LIQUIDATION-37830-B'",
    "'minimum_test_functions':74":"'minimum_test_functions':27",
    "report['outcomes']['passed']>=74":"report['outcomes']['passed']>=27",
    "QUALIFIED_FOCUSED_ARCHITECTURE_COMPONENT_ONLY":"QUALIFIED_FOCUSED_COMPONENT_ONLY",
}.items():
    assert before in text,before
    text=text.replace(before,after)
ast.parse(text)
caller=Q/'run_once.py';assert not caller.exists();caller.write_text(text,encoding='utf-8')
(Q/'CALLER_PREFLIGHT.json').write_text(json.dumps({'status':'READY_FOR_FIRST_AFFECTED_WHOLE_MODULE','head':source['head'],'caller_sha256':hashlib.sha256(caller.read_bytes()).hexdigest(),'selectors':(Q/'SELECTORS.txt').read_text(encoding='utf-8').splitlines(),'minimum_functions':27,'new_literal_cases':16,'native_authority_proof':False,'phase_accepted':False},indent=2)+'\n',encoding='utf-8')
subprocess.run([sys.executable,'-I','-B',str(ROOT/'.cache/p6-full-closure/frozen_native.py'),'freeze',str(WORK),str(Q/'frozen-37830')],cwd=ROOT,check=True)
subprocess.run([sys.executable,'-I','-B',str(caller)],cwd=ROOT,check=True)
