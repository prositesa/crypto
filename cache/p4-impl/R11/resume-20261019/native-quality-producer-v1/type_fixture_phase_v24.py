"""Keep test23 strict RED; add explicit test-local typing and original-copy identity."""
from pathlib import Path
import ast
import hashlib
import json
import shutil
import subprocess

ROOT=Path('C:/Users/NSDAA/CRYPTO')
HERE=Path(__file__).resolve().parent
SOURCE=HERE/'candidates-v24'
assert not SOURCE.exists()
shutil.copytree(HERE/'candidates-v23',SOURCE)
name='tests/unit/ctl/test_native_quality_producer.py'
path=SOURCE/name
text=path.read_text(encoding='utf-8')
old_tree=ast.parse(text)
start=text.index('def test_late_original_metadata_change_is_refused_by_the_initial_cas_predicate(')
end=text.index('\n\ndef _alter_late_native_metadata(',start)
before,fn,after=text[:start],text[start:end],text[end:]
assert fn.count('    mutated = []\n    copied = []\n    original_copy = controller._copy_native_history')==1
fn=fn.replace('    mutated = []\n    copied = []\n    original_copy = controller._copy_native_history',
              '    mutated: list[str] = []\n    copied: list[bool] = []\n    original_copy = vars(controller)["_copy_native_history"]\n    assert original_copy is _copy_native_history')
path.write_bytes((before+fn+after).encode())
OUT=HERE/'static-v24-changed-test'
assert not OUT.exists()
OUT.mkdir()
ruff=str(ROOT/'.venv/Scripts/ruff.exe')
formatted=subprocess.run([ruff,'format','--stdin-filename',name,'-'],input=path.read_bytes(),capture_output=True,cwd=ROOT,timeout=30)
assert formatted.returncode==0
path.write_bytes(formatted.stdout)
checks=[]
for op in ('check','format'):
    command=[ruff,op,'--stdin-filename',name]+(['--output-format','json'] if op=='check' else ['--check'])+['-']
    done=subprocess.run(command,input=path.read_bytes(),capture_output=True,cwd=ROOT,timeout=30)
    (OUT/(op+'.stdout')).write_bytes(done.stdout)
    (OUT/(op+'.stderr')).write_bytes(done.stderr)
    checks.append({'command':command,'exit':done.returncode})
    assert done.returncode==0
(OUT/'receipt.json').write_bytes((json.dumps({'changed_test_only':name,'checks':checks},indent=2)+'\n').encode())
tree=ast.parse(path.read_bytes())
target=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='test_late_original_metadata_change_is_refused_by_the_initial_cas_predicate')
normalized=[]
for n in target.body:
    if isinstance(n,ast.AnnAssign) and isinstance(n.target,ast.Name) and n.target.id in {'mutated','copied'}:
        n=ast.Assign(targets=[n.target],value=n.value)
    elif isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='original_copy' for t in n.targets):
        n.value=ast.parse('controller._copy_native_history',mode='eval').body
    elif isinstance(n,ast.Assert) and ast.dump(n.test)==ast.dump(ast.parse('original_copy is _copy_native_history',mode='eval').body):
        continue
    normalized.append(n)
target.body=normalized
assert ast.dump(tree,include_attributes=False)==ast.dump(old_tree,include_attributes=False)
exact={}
for p in SOURCE.rglob('*.py'):
    if p!=path:
        assert p.read_bytes()==(HERE/'candidates-v23'/p.relative_to(SOURCE)).read_bytes()
        exact[p.relative_to(SOURCE).as_posix()]=hashlib.sha256(p.read_bytes()).hexdigest()
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
proof=HERE/'candidate-v24-fixture-typing-original-copy-AST-proof.json'
assert not proof.exists()
proof.write_bytes((json.dumps({'status':'TEST_TYPING_PLUS_ORIGINAL_COPY_IDENTITY_ONLY',
    'old23_test_sha256':sha(HERE/'candidates-v23'/name),'new24_test_sha256':sha(path),
    'source5_and_other_test_raw_exact':exact,
    'whole_module_AST_exact_after_only_two_list_annotations_raw_lookup_identity_assert_normalized':True,
    'all_old_assertions_retained':True,'extra_assertion':'original_copy is _copy_native_history',
    'prior_phase_proof_sha256':sha(HERE/'candidate-v23-after-original-copy-once-AST-proof.json'),
    'changed_test_ruff_check_format_receipt_sha256':sha(OUT/'receipt.json'),
    'no_runtime':True,
},indent=2)+'\n').encode())
print(json.dumps({'proof_sha256':sha(proof),'test_sha256':sha(path)}))
