from pathlib import Path
import ast
import hashlib
import json
import subprocess
import sys

ROOT=Path('C:/Users/NSDAA/CRYPTO'); Q=Path(__file__).resolve().parent
WORK=ROOT/'.claude/worktrees/p5-native-position-facts'
HEAD='8f3113c601f900576d7bdb574dc35f175ff2b556'
original=Q.parent/'run_once.py'
assert hashlib.sha256(original.read_bytes()).hexdigest()=='94ebd43e2a8ec0b42983d61f3f5b0afe2d86f110222339bc340bef3449b2dc31'
names=['test_v3_projection_qualifies_absent_margin_only_from_same_read_symbol_config',
       'test_v3_projection_never_defaults_or_overrides_unqualified_config',
       'test_v3_config_cannot_override_a_known_position_margin_mismatch',
       'test_same_read_config_helper_cannot_borrow_a_row_from_a_different_read']
tree=ast.parse((WORK/'tests/unit/recon/test_account_reader.py').read_text(encoding='utf-8'))
assert all(sum(isinstance(n,ast.FunctionDef) and n.name==name for n in tree.body)==1 for name in names)
(Q/'SELECTORS.txt').write_text(''.join('tests/unit/recon/test_account_reader.py::'+n+'\n' for n in names),encoding='utf-8')
text=original.read_text(encoding='utf-8')
for before,after in {
    "FROZEN=Q/'frozen-822b9'":"FROZEN=Q/'frozen-8f311'",
    "HEAD='822b908c2a2f78ae846016a672e8308fadf533c0'":"HEAD='"+HEAD+"'",
    "LABEL='P5-POSITION-FACTS-822B9-B'":"LABEL='P5-POSITION-FAILED11-8F311-B'",
    "'minimum_test_functions':74":"'expected_cases':11",
    "set(report.get('outcomes',{}))=={'passed'} and report['outcomes']['passed']>=74":"report.get('outcomes')=={'passed':11}",
}.items():
    assert before in text,before
    text=text.replace(before,after)
ast.parse(text)
caller=Q/'run_once.py';assert not caller.exists();caller.write_text(text,encoding='utf-8')
(Q/'CALLER_PREFLIGHT.json').write_text(json.dumps({'head':HEAD,'scope':'Only original failed11','caller_sha256':hashlib.sha256(caller.read_bytes()).hexdigest(),'original_result_retained':True,'old110_replayed':False,'literal_AST_preflight':True},indent=2)+'\n',encoding='utf-8')
subprocess.run([sys.executable,'-I','-B',str(ROOT/'.cache/p6-full-closure/frozen_native.py'),'freeze',str(WORK),str(Q/'frozen-8f311')],cwd=ROOT,check=True)
subprocess.run([sys.executable,'-I','-B',str(caller)],cwd=ROOT,check=True)
