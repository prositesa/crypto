"""Preserve completed RED76; repair only the late test hook's actual phase."""
from pathlib import Path
import ast
import hashlib
import json
import shutil
import subprocess

ROOT = Path('C:/Users/NSDAA/CRYPTO')
HERE = Path(__file__).resolve().parent
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
own_red = HERE/'matrix76-source20-test21-completed-RED-audit.json'
peer_red = HERE/'matrix76-independent-terminal-RED-peer-r11-v1.json'
assert sha(own_red)=='b263cf8861096f468caaa1aadcc61f49c0e0d58464e77e833c19d8ad552db734'
assert sha(peer_red)=='b7a27cfb73587885dae531f2d53e66b826979068e1b15001cf444520a112c552'
SOURCE = HERE/'candidates-v22'
assert not SOURCE.exists()
shutil.copytree(HERE/'candidates-v21',SOURCE)
name = 'tests/unit/ctl/test_native_quality_producer.py'
path = SOURCE/name
text = path.read_text(encoding='utf-8')
before = ast.parse(text)
old = '            invocation, completed = slot.active[0], slot.pending\n            assert completed is not None'
new = '            if slot.pending is None:\n                return result\n            invocation, completed = slot.active[0], slot.pending\n            assert completed is not None'
assert text.count(old)==1
text = text.replace(old,new)
path.write_bytes(text.encode())
OUT = HERE/'static-v22-changed-test'
assert not OUT.exists()
OUT.mkdir()
ruff = str(ROOT/'.venv/Scripts/ruff.exe')
formatted = subprocess.run([ruff,'format','--stdin-filename',name,'-'],input=path.read_bytes(),capture_output=True,cwd=ROOT,timeout=30)
assert formatted.returncode==0
path.write_bytes(formatted.stdout)
rows=[]
for op in ('check','format'):
    command=[ruff,op,'--stdin-filename',name]+(['--output-format','json'] if op=='check' else ['--check'])+['-']
    done=subprocess.run(command,input=path.read_bytes(),capture_output=True,cwd=ROOT,timeout=30)
    (OUT/(op+'.stdout')).write_bytes(done.stdout)
    (OUT/(op+'.stderr')).write_bytes(done.stderr)
    rows.append({'command':command,'exit':done.returncode})
    assert done.returncode==0
(OUT/'receipt.json').write_bytes((json.dumps({'changed_test_only':name,'checks':rows},indent=2)+'\n').encode())
after=ast.parse(path.read_bytes())
fn=next(n for n in after.body if isinstance(n,ast.FunctionDef) and n.name=='test_late_original_metadata_change_is_refused_by_the_initial_cas_predicate')
hook=next(n for n in ast.walk(fn) if isinstance(n,ast.FunctionDef) and n.name=='changed')
guards=[n for n in hook.body if isinstance(n,ast.If) and ast.dump(n.test,include_attributes=False)==ast.dump(ast.parse('slot.pending is None',mode='eval').body,include_attributes=False)]
assert len(guards)==1 and len(guards[0].body)==1
assert isinstance(guards[0].body[0],ast.Return) and ast.dump(guards[0].body[0].value)==ast.dump(ast.Name(id='result',ctx=ast.Load()))
hook.body.remove(guards[0])
assert ast.dump(after,include_attributes=False)==ast.dump(before,include_attributes=False)
old_asserts=[ast.dump(n,include_attributes=False) for n in ast.walk(before) if isinstance(n,ast.Assert)]
new_asserts=[ast.dump(n,include_attributes=False) for n in ast.walk(ast.parse(path.read_bytes())) if isinstance(n,ast.Assert)]
assert old_asserts==new_asserts
exact={}
for p in SOURCE.rglob('*.py'):
    if p!=path:
        assert p.read_bytes()==(HERE/'candidates-v21'/p.relative_to(SOURCE)).read_bytes()
        exact[p.relative_to(SOURCE).as_posix()]=sha(p)
proof=HERE/'candidate-v22-single-phaseguard-AST-proof.json'
assert not proof.exists()
proof.write_bytes((json.dumps({
    'status':'TEST_ONLY_PHASE_GUARD_REPAIR_SOURCE20_EXACT',
    'source5_and_other_test_raw_exact':exact,'old_test_sha256':sha(HERE/'candidates-v21'/name),'new_test_sha256':sha(path),
    'whole_module_AST_exact_after_only_one_guard_removed':True,'all_original_assertions_AST_exact':True,
    'guard_before_active_index_and_completion_header_access':True,
    'repair_cases':20,'unchanged_previously_passed_cases':56,'all76_acceptance_pending_union':True,
    'old_RED_own_audit_sha256':sha(own_red),'old_RED_peer_audit_sha256':sha(peer_red),
    'fresh_changed_test_ruff_check_format_receipt_sha256':sha(OUT/'receipt.json'),
    'no_runtime':True,
},indent=2)+'\n').encode())
print(json.dumps({'proof_sha256':sha(proof),'test_sha256':sha(path),'source5_exact':True}))
