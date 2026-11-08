from __future__ import annotations
import ast,hashlib,json,subprocess
from pathlib import Path
Q=Path(__file__).parent
p=json.loads((Q/'INTEGRATED_SOURCE_REVIEW_READY.json').read_text(encoding='utf-8'))
W=Path(p['worktree']); target=p['head']; base='b11698bea'
def blob(ref,path): return subprocess.check_output(['git','show',ref+':'+path],cwd=W)
def index(tree):
    result={}
    def walk(node,prefix):
        for child in ast.iter_child_nodes(node):
            if isinstance(child,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)):
                name='.'.join((*prefix,child.name))
                if isinstance(child,(ast.FunctionDef,ast.AsyncFunctionDef)):
                    assert name not in result,name
                    result[name]=ast.dump(child,include_attributes=False)
                walk(child,(*prefix,child.name))
            else: walk(child,prefix)
    walk(tree,())
    return result
facts={}
for path,info in p['source_files'].items():
    current=blob(target,path)
    assert hashlib.sha256(current).hexdigest()==info['sha256']
    if info.get('new_file'):
        ast.parse(current.decode('utf-8'))
        facts[path]={'new_file':True,'sha256':info['sha256']}
        continue
    before=blob(base,path)
    assert hashlib.sha256(before).hexdigest()==info['before_sha256']
    old=index(ast.parse(before.decode('utf-8'))); new=index(ast.parse(current.decode('utf-8')))
    assert set(old)<=set(new),(path,set(old)-set(new))
    changed=[name for name,value in old.items() if new[name]!=value]
    assert sorted(changed)==sorted(info['changed_original_functions']),(path,changed)
    facts[path]={'old_function_count':len(old),'changed_original_functions':changed,'all_other_original_functions_AST_exact':True,'new_functions':sorted(set(new)-set(old)),'sha256':info['sha256']}
tests={}
for path,info in p['tests'].items():
    current=blob(target,path)
    assert hashlib.sha256(current).hexdigest()==info['sha256']
    tree=ast.parse(current.decode('utf-8'))
    names=[node.name for node in tree.body if isinstance(node,ast.FunctionDef) and node.name.startswith('test_')]
    reserved=[]
    for node in ast.walk(tree):
        if isinstance(node,ast.Call) and isinstance(node.func,ast.Attribute) and node.func.attr=='parametrize':
            value=ast.literal_eval(node.args[0]); names_arg=value.split(',') if isinstance(value,str) else value
            assert 'request' not in [n.strip() for n in names_arg]
    tests[path]={'whole_source_sha256':info['sha256'],'literal_functions':names,'reserved_request':False,'native_UNRUN':True}
packet={'grade':'INDEPENDENT_SOURCE_AST_INVERSE_ONLY_NO_EXECUTION','target':target,'base':base,'source_files':facts,'tests':tests,'metadata_finding':'OPEN1 nested OriginalRefs/Data descriptor ordering; no new actor/deadline positive inferred','no_tests_imports_native_or_UID_edits':True}
(Q/'RECON_SOURCE_INVERSE.json').write_text(json.dumps(packet,indent=2)+'\n',encoding='utf-8')
print(json.dumps(packet,indent=2))
