from pathlib import Path
import ast,hashlib,json
A=Path('C:/Users/NSDAA/CRYPTO/.cache/p7-claude-provider/continuation-20261124/brain-role-native-control')
before=(A/'before/scripts/linux_gate.py').read_text(encoding='utf-8')
after=(A/'candidate/scripts/linux_gate.py').read_text(encoding='utf-8')
def segments(text):
    found={}
    for node in ast.parse(text).body:
        if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)):
            name=node.name
        elif isinstance(node,(ast.Assign,ast.AnnAssign)):
            targets=node.targets if isinstance(node,ast.Assign) else [node.target]
            name=targets[0].id if len(targets)==1 and isinstance(targets[0],ast.Name) else ''
        else: continue
        if name: found[name]=ast.get_source_segment(text,node)
    return found
old,new=segments(before),segments(after)
protected=['_ROOT_ROLE_START','_ROOT_ROLE_CLEAN','_ROOT_ROLE_MKRUN','_ROOT_NATIVE_NAMESPACE_SOURCE','RouterLock','_RootRoleScope','_root_role_inner_retire','_root_role_host_cleanup','root_role_clean_command','root_role_start_command','root_role_mkrun_command','check_target','target_command','target_answer_problems']
assert all(old[name]==new[name] for name in protected)
rows=[]
for name in sorted(old.keys()&new.keys()):
    if old[name]==new[name]:continue
    prior=hashlib.sha256(old[name].encode()).hexdigest(); current=hashlib.sha256(new[name].encode()).hexdigest()
    consumers=[]
    for target in (A/'candidate/tests/unit/scaffold').glob('test_linux_gate*.py'):
        if target.name not in {'test_linux_gate_precondition.py','test_linux_gate_router.py','test_linux_gate_retire.py'}:continue
        data=target.read_text(encoding='utf-8')
        if prior in data:
            count=data.count(prior); target.write_text(data.replace(prior,current),encoding='utf-8',newline='\n')
            consumers.append({'path':target.relative_to(A/'candidate').as_posix(),'replaced':count})
    rows.append({'name':name,'before_sha256':prior,'after_sha256':current,'consumers':consumers})
(A/'gate-hash-consumers.json').write_text(json.dumps({'protected_byte_identical':protected,'changed_source_segments':rows},indent=2)+'\n',encoding='utf-8')
print(json.dumps({'protected_unchanged':len(protected),'changed_segments':len(rows),'hash_consumers':[r for r in rows if r['consumers']]},indent=2))