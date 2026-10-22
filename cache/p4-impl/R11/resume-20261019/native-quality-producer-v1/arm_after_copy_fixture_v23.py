"""Preserve RED20 and arm the same twenty attacks only after original history copy."""
from pathlib import Path
import ast
import hashlib
import json
import shutil
import subprocess

ROOT=Path('C:/Users/NSDAA/CRYPTO')
HERE=Path(__file__).resolve().parent
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
own=HERE/'repair20-source20-test22-completed-RED-audit.json'
peer=HERE/'repair20-independent-terminal-RED-peer-r11-v2.json'
assert sha(own)=='193d93528a94eca1e87790fb8b86a7127b4e9ff097eed12452b544375738f2f3'
assert sha(peer)=='d1cdd07180acde29eaab1fb420a01bba4008e55430110d4feafb7b63150b8e57'
SOURCE=HERE/'candidates-v23'
assert not SOURCE.exists()
shutil.copytree(HERE/'candidates-v22',SOURCE)
name='tests/unit/ctl/test_native_quality_producer.py'
path=SOURCE/name
text=path.read_text(encoding='utf-8')
old_tree=ast.parse(text)
start=text.index('def test_late_original_metadata_change_is_refused_by_the_initial_cas_predicate(')
end=text.index('\n\ndef _alter_late_native_metadata(',start)
before,fn,after=text[:start],text[start:end],text[end:]
assert fn.count('    mutated = []')==1
fn=fn.replace('    mutated = []','    mutated = []\n    copied = []\n    original_copy = controller._copy_native_history')
assert fn.count('    with monkeypatch.context() as patch:\n')==1
fn=fn.replace('    with monkeypatch.context() as patch:\n','''    with monkeypatch.context() as patch:
        def copied_history(value: Any) -> Any:
            result = original_copy(value)
            copied.append(True)
            return result

        patch.setattr(controller, "_copy_native_history", copied_history)
''')
assert fn.count('            result = compact(fences)\n')==1
fn=fn.replace('            result = compact(fences)\n','            result = compact(fences)\n            if not copied or mutated:\n                return result\n')
assert fn.count('    assert mutated == [attack]')==1
fn=fn.replace('    assert mutated == [attack]','    assert copied == [True]\n    assert mutated == [attack]')
text=before+fn+after
path.write_bytes(text.encode())
OUT=HERE/'static-v23-changed-test'
assert not OUT.exists()
OUT.mkdir()
ruff=str(ROOT/'.venv/Scripts/ruff.exe')
formatted=subprocess.run([ruff,'format','--stdin-filename',name,'-'],input=path.read_bytes(),capture_output=True,cwd=ROOT,timeout=30)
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
tree=ast.parse(path.read_bytes())
target=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='test_late_original_metadata_change_is_refused_by_the_initial_cas_predicate')
target.body=[n for n in target.body if not (isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id in {'copied','original_copy'} for t in n.targets))
             and not (isinstance(n,ast.Assert) and ast.dump(n.test)==ast.dump(ast.parse('copied == [True]',mode='eval').body))]
block=next(n for n in target.body if isinstance(n,ast.With))
block.body=[n for n in block.body if not (isinstance(n,ast.FunctionDef) and n.name=='copied_history')
            and not (isinstance(n,ast.Expr) and isinstance(n.value,ast.Call) and len(n.value.args)>1 and isinstance(n.value.args[1],ast.Constant) and n.value.args[1].value=='_copy_native_history')]
hook=next(n for n in block.body if isinstance(n,ast.FunctionDef) and n.name=='changed')
guards=[n for n in hook.body if isinstance(n,ast.If) and ast.dump(n.test)==ast.dump(ast.parse('not copied or mutated',mode='eval').body)]
assert len(guards)==1
hook.body.remove(guards[0])
assert ast.dump(tree,include_attributes=False)==ast.dump(old_tree,include_attributes=False)
old_asserts=[ast.dump(n,include_attributes=False) for n in ast.walk(old_tree) if isinstance(n,ast.Assert)]
new_asserts=[ast.dump(n,include_attributes=False) for n in ast.walk(ast.parse(path.read_bytes())) if isinstance(n,ast.Assert)]
assert all(a in new_asserts for a in old_asserts) and len(new_asserts)==len(old_asserts)+1
exact={}
for p in SOURCE.rglob('*.py'):
    if p!=path:
        assert p.read_bytes()==(HERE/'candidates-v22'/p.relative_to(SOURCE)).read_bytes()
        exact[p.relative_to(SOURCE).as_posix()]=sha(p)
proof=HERE/'candidate-v23-after-original-copy-once-AST-proof.json'
assert not proof.exists()
proof.write_bytes((json.dumps({
    'status':'TEST_ONLY_AFTER_ORIGINAL_CONTROLLER_COPY_AND_ONCE_ARMING',
    'old_test_sha256':sha(HERE/'candidates-v22'/name),'new_test_sha256':sha(path),
    'source5_and_other_test_raw_exact':exact,
    'whole_module_AST_exact_after_only_declared_arming_wrapper_guard_new_copy_assert_removed':True,
    'all_old_assertions_retained':True,'new_assertion':'copied == [True]',
    'original_compact_runs_before_phase_guard':True,'phase_guard_before_any_slot_or_header_read':True,
    'only_controller_copy_alias_wrapped_admin_copy_unchanged':True,
    'fresh20_all_required_no_transfer10_wrong_phase':True,'reuse56_unchanged_function_AST':True,
    'RED20_own_audit_sha256':sha(own),'RED20_peer_audit_sha256':sha(peer),
    'changed_test_ruff_check_format_receipt_sha256':sha(OUT/'receipt.json'),
    'no_runtime':True,
},indent=2)+'\n').encode())
print(json.dumps({'proof_sha256':sha(proof),'test_sha256':sha(path),'source5_exact':True}))
