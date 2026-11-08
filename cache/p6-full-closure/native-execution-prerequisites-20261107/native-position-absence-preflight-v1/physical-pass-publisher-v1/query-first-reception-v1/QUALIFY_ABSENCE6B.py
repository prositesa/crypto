"""AST-only selected QUERY helper closure and original Source function input audit."""
import ast
import hashlib
import json
from pathlib import Path

ROOT=Path('C:/Users/NSDAA/CRYPTO')
WT=ROOT/'.claude/worktrees/p5-native-reconciliation-runtime'
Q=Path(__file__).parent
CLASS=ROOT/'.cache/p6-full-closure/native-execution-prerequisites-20261107/native-position-absence-preflight-v1/physical-pass-publisher-v1/algo-prepared-receiver-v1/cross-full-causal-v1/audit-api-v1/class-capture-fence-v1'
fences=set(json.loads((CLASS/'PROP2.json').read_text(encoding='utf-8'))['precise_product_delta']['aliases_to_original_methods'])
scope=json.loads((Q/'ABSENCE6B_SCOPE.json').read_text(encoding='utf-8'))
cache={}
def load(path):
    if path not in cache:
        text=(WT/path).read_text(encoding='utf-8')
        cache[path]=(text,ast.parse(text))
    return cache[path]
def import_file(module):
    file=Path(*module.split('.')).with_suffix('.py')
    return file.as_posix() if (WT/file).is_file() else None
def bindings(path):
    _,tree=load(path)
    result={}
    for node in ast.walk(tree):
        if not isinstance(node,ast.ImportFrom) or not node.module or not node.module.startswith('tests.'):
            continue
        file=import_file(node.module)
        for alias in node.names:
            name=alias.asname or alias.name
            if file:
                result[name]=(file,alias.name)
            else:
                candidate=import_file(node.module+'.'+alias.name)
                if candidate: result[name]=(candidate,None)
    return result
def resolve(path,name,seen=frozenset()):
    key=(path,name)
    if key in seen: return None
    _,tree=load(path)
    node=next((n for n in tree.body if isinstance(n,ast.FunctionDef|ast.AsyncFunctionDef|ast.ClassDef) and n.name==name),None)
    if node is not None: return path,node
    target=bindings(path).get(name)
    if target and target[1] is not None: return resolve(*target,seen=seen|{key})
    return None

queue=[]
for selector in scope['literal_selectors_in_order']:
    path,name=selector.split('::')
    queue.append((path,name.split('[')[0]))
seen=set()
rows=[]
mutations=[]
forbidden_dynamic=[]
while queue:
    path,name=queue.pop()
    resolved=resolve(path,name)
    if resolved is None: continue
    path,node=resolved
    key=(path,node.name)
    if key in seen: continue
    seen.add(key)
    text,tree=load(path)
    refs=bindings(path)
    for n in ast.walk(node):
        if isinstance(n,ast.Assign|ast.AnnAssign|ast.AugAssign|ast.Delete):
            for target in getattr(n,'targets',[getattr(n,'target',None)]):
                if isinstance(target,ast.Attribute) and target.attr in fences:
                    mutations.append({'path':path,'scope':node.name,'line':n.lineno,'code':ast.get_source_segment(text,n)})
                if isinstance(target,ast.Subscript) and any(x in ast.unparse(target) for x in ('__dict__','vars(source)')):
                    mutations.append({'path':path,'scope':node.name,'line':n.lineno,'code':ast.get_source_segment(text,n)})
        if not isinstance(n,ast.Call): continue
        opname=ast.unparse(n.func)
        if opname.rsplit('.',1)[-1] in ('setattr','__setattr__','delattr','__delattr__','MethodType','__get__','wraps','update_wrapper') or opname.endswith('patch.object'):
            source_target=bool(n.args and any('source' in ast.unparse(a).lower() for a in n.args[:1]))
            method_target=bool(len(n.args)>1 and isinstance(n.args[1],ast.Constant) and n.args[1].value in fences)
            if source_target or method_target:
                forbidden_dynamic.append({'path':path,'scope':node.name,'line':n.lineno,'code':ast.get_source_segment(text,n)})
        if isinstance(n.func,ast.Name):
            target=resolve(path,n.func.id)
            if target: queue.append((target[0],target[1].name))
        elif isinstance(n.func,ast.Attribute) and isinstance(n.func.value,ast.Name):
            target=refs.get(n.func.value.id)
            if target and target[1] is None: queue.append((target[0],n.func.attr))
    rows.append({'path':path,'definition':node.name,'line':node.lineno,'ast_sha256':hashlib.sha256(ast.dump(node,include_attributes=False).encode()).hexdigest()})
assert not mutations,mutations
assert not forbidden_dynamic,forbidden_dynamic
packet={
    'grade':'STATIC_SELECTED_QUERY_HELPER_INPUT_QUALIFICATION_NOT_NATIVE',
    'head':scope['head'],'selected':scope['literal_selectors_in_order'],
    'reachable_test_helper_definitions':sorted(rows,key=lambda n:(n['path'],n['line'])),
    'source29_attribute_or_dict_shadow_writes':mutations,
    'source29_class_or_bound_operation_wrappers':forbidden_dynamic,
    'definition_count':len(rows),
    'input_file_sha256':{p:hashlib.sha256((WT/p).read_bytes()).hexdigest() for p in sorted(cache)},
    'scope_boundaries':'Static direct named test helper/function/class construction closure; product calls stay original on frozen current PG/Source30PASS inputs. Other Source patches in unselected adoption tests are not executed by selected scopes. Native result remains required; no exchange/Sourcepass/ready/epoch grant.',
}
(Q/'ABSENCE6B_HELPERS.json').write_text(json.dumps(packet,indent=2)+'\n',encoding='utf-8',newline='\n')
print('NEXT_INPUTS_SHA',hashlib.sha256((Q/'ABSENCE6B_HELPERS.json').read_bytes()).hexdigest())
print('Selected transitive test helpers',len(rows),'Source29 shadow/wrapper mutation findings0')
