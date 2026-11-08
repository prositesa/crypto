import ast
import difflib
import hashlib
import json
import subprocess
from pathlib import Path
root=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-order-machine')
q=Path(__file__).parent
label='tests/unit/service/test_native_system_query.py'
before=subprocess.check_output(['git','show','e28708fc4:'+label],cwd=root).decode('utf-8')
current=(root/label).read_text(encoding='utf-8')
a,b=ast.parse(before),ast.parse(current)
name='test_original_native_system_record_failure_phase_diagnostic'
new=next(n for n in b.body if isinstance(n,ast.FunctionDef) and n.name==name)
b.body.remove(new)
for node in list(b.body):
    if isinstance(node,ast.Import) and [n.name for n in node.names]==['json']:
        b.body.remove(node)
    if isinstance(node,ast.ImportFrom) and node.module=='trader_domain' and [n.name for n in node.names]==['binance_write']:
        b.body.remove(node)
assert ast.dump(a,include_attributes=False)==ast.dump(b,include_attributes=False)
assert not any(isinstance(n,ast.Call) and isinstance(n.func,ast.Name) and n.func.id in {'repr','str','locals','vars'} for n in ast.walk(new))
original=subprocess.check_output(['git','show','e1e68201b:'+label],cwd=root).decode('utf-8')
lines=current.splitlines(keepends=True)
wrapper=''.join(lines[new.lineno-1:new.end_lineno])
e1=original.replace('import asyncio\n','import asyncio\nimport json\nimport sys\n',1)
e1=e1.replace('    from pathlib import Path\n','    from pathlib import Path\n    from types import CodeType\n',1)
e1=e1.replace('from trader_domain.canonical_json import loads_strict\n','from trader_domain import binance_write\nfrom trader_domain.canonical_json import loads_strict\n',1)
e1=e1+'\n\n'+wrapper
e1_tree=ast.parse(e1)
e1_tree.body=[n for n in e1_tree.body if not (isinstance(n,ast.FunctionDef) and n.name==name)]
for n in list(e1_tree.body):
    if isinstance(n,ast.Import) and len(n.names)==1 and n.names[0].name in {'json','sys'}:
        e1_tree.body.remove(n)
    if isinstance(n,ast.ImportFrom) and n.module=='trader_domain' and n.names[0].name=='binance_write':
        e1_tree.body.remove(n)
    if isinstance(n,ast.If):
        n.body=[child for child in n.body if not (isinstance(child,ast.ImportFrom) and child.module=='types' and child.names[0].name=='CodeType')]
assert ast.dump(ast.parse(original),include_attributes=False)==ast.dump(e1_tree,include_attributes=False)
(q/'E1_DIAGNOSTIC_TEST_ONLY.patch').write_text(''.join(difflib.unified_diff(original.splitlines(True),e1.splitlines(True),fromfile='a/'+label,tofile='b/'+label)),encoding='utf-8')
result={'scope':'test-only diagnostic wrapper; original complete positive predicate/body/cleanup exact; observer overhead not performance acceptance',
        'base':'e28708fc4','whole_test_module_inverse':True,'current_test_sha256':hashlib.sha256((root/label).read_bytes()).hexdigest(),
        'selector':label+'::'+name,'cases':1,'product':'all source exact64e5; original pre-record Engine/builder code exacte1',
        'e1_standalone_patch_sha256':hashlib.sha256((q/'E1_DIAGNOSTIC_TEST_ONLY.patch').read_bytes()).hexdigest(),
        'e1_patch_base_test_sha256':hashlib.sha256(original.encode('utf-8')).hexdigest(),
        'e1_standalone_all_old_ast_exact':True,
        'host_template_attempt':'BEFORETARGET fcntl; no cause/acceptance credit',
        'stdlib_api_probe':'RAISE_API_HOST_PROBE.json', 'native':'UNRUN'}
(q/'FAILURE_DIAGNOSTIC_SOURCE_PROOF.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
print(json.dumps(result,indent=2))
