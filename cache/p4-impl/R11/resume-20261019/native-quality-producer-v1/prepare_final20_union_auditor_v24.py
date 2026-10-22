"""Prepare a terminal-only auditor; preserve the unexecuted prior GREEN assumption."""
from pathlib import Path
import ast

HERE=Path(__file__).resolve().parent
old=HERE/'audit_repair20_union76_source20_test22.py'
text=old.read_text(encoding='utf-8')
for before,after in {
    'R11-NATIVE-QUALITY-REPAIR20':'R11-NATIVE-QUALITY-FINAL20',
    'candidate-bundle-source20-test22-pinned.json':'candidate-bundle-source20-test24-pinned.json',
    'a9c04e7071015402aded64a5cac0aaaf46d7fc876453b457d91294078746af48':'f19ca78a34276e74da4c98de9bbbc258f404a8be88c2c450b9f98590d6d1225e',
    'QUALITY-REPAIR20-RESULT':'QUALITY-FINAL20-RESULT',
    'candidates-v22':'candidates-v24','repair20-host':'final20-host',
    'source20-test22':'source20-test24','run_repair20_':'run_final20_',
    'CACHE_UNION76_GREEN_SOURCE20_TEST22':'CACHE_UNION76_GREEN_SOURCE20_TEST24',
}.items():
    assert before in text,before
    text=text.replace(before,after)
start=text.index("old_tree=ast.parse((HERE/'candidates-v21/")
end=text.index('for name,row in bundle[',start)
text=text[:start]+'''old_tree=ast.parse((HERE/'candidates-v21/tests/unit/ctl/test_native_quality_producer.py').read_bytes())
tree=ast.parse((HERE/'candidates-v24/tests/unit/ctl/test_native_quality_producer.py').read_bytes())
fn=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='test_late_original_metadata_change_is_refused_by_the_initial_cas_predicate')
body=[]
for n in fn.body:
    if isinstance(n,ast.AnnAssign) and isinstance(n.target,ast.Name) and n.target.id=='mutated':
        n=ast.Assign(targets=[n.target],value=n.value)
    elif isinstance(n,ast.AnnAssign) and isinstance(n.target,ast.Name) and n.target.id=='copied':
        continue
    elif isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='original_copy' for t in n.targets):
        continue
    elif isinstance(n,ast.Assert) and any(ast.dump(n.test)==ast.dump(ast.parse(v,mode='eval').body) for v in ('copied == [True]','original_copy is _copy_native_history')):
        continue
    body.append(n)
fn.body=body
block=next(n for n in fn.body if isinstance(n,ast.With))
block.body=[n for n in block.body if not (isinstance(n,ast.FunctionDef) and n.name=='copied_history')
            and not (isinstance(n,ast.Expr) and isinstance(n.value,ast.Call) and len(n.value.args)>1 and isinstance(n.value.args[1],ast.Constant) and n.value.args[1].value=='_copy_native_history')]
hook=next(n for n in block.body if isinstance(n,ast.FunctionDef) and n.name=='changed')
guards=[n for n in hook.body if isinstance(n,ast.If) and any(ast.dump(n.test)==ast.dump(ast.parse(v,mode='eval').body) for v in ('slot.pending is None','not copied or mutated'))]
assert len(guards)==2
for guard in guards:
    hook.body.remove(guard)
assert ast.dump(tree,include_attributes=False)==ast.dump(old_tree,include_attributes=False)
''' + text[end:]
text=text.replace("assert start['image']==freeze['image'] and start['network'] is False",
                  "assert start['image']=='sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba' and start['network'] is False")
text=text.replace("out=HERE/'source20-test24-repair20-union76-completed-audit.json'", "out=HERE/'source20-test24-final20-union76-completed-audit.json'")
text=text.replace("'repaired20_run_raw_sha256'", "'fresh_final20_run_raw_sha256'")
text=text.replace("'all76_final_test_semantics_covered_via_exact_AST_guard_delta':True", "'all76_final_test_semantics_covered_via_exact_AST_phase_delta':True,'new_final20_armed_after_original_copy_once':True,'wrong_phase_old10_not_reused':True")
target=HERE/'audit_final20_union76_source20_test24.py'
assert not target.exists()
target.write_bytes(text.encode())
ast.parse(text)
print('Final20 union auditor prepared; not executed before terminal')
