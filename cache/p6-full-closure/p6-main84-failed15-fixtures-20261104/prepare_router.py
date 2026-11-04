import ast,hashlib,json,pathlib,subprocess
B=pathlib.Path('C:/Users/NSDAA/CRYPTO');O=pathlib.Path(__file__).parent
selectors=[v['selector'] for v in json.loads((O/'selectors-failed15.json').read_text(encoding='utf-8'))]
p=B/'.cache/p6-full-closure/frozen_router_status_current_policy_capture.py';original=p.read_text(encoding='utf-8');code=original
a="assert selectors == ['tests/unit/service/test_brain_status_current.py']";assert code.count(a)==1;code=code.replace(a,'assert selectors == '+repr(selectors))
code=code.replace('import os\n','import os\nimport re\n')
a="        found=[n for n in scope if isinstance(n,(ast.ClassDef,ast.FunctionDef,ast.AsyncFunctionDef)) and n.name==part];assert len(found)==1;scope=found[0].body"
b='''        selected=re.fullmatch(r'([A-Za-z_][A-Za-z0-9_]*)\[([^\[\]]+)\]',part)
        name=selected[1] if selected else part
        found=[n for n in scope if isinstance(n,(ast.ClassDef,ast.FunctionDef,ast.AsyncFunctionDef)) and n.name==name];assert len(found)==1
        if selected:
            values=[]
            for decorator in found[0].decorator_list:
                if isinstance(decorator,ast.Call) and isinstance(decorator.func,ast.Attribute) and decorator.func.attr=='parametrize' and len(decorator.args)>=2:
                    values.extend(ast.literal_eval(decorator.args[1]))
            assert selector in '''+repr(selectors)+''' and any(type(value) in (str,bool,int) and str(value)==selected[2] for value in values),selector
        scope=found[0].body'''
assert code.count(a)==1;code=code.replace(a,b)
def functions(text):return {n.name:ast.dump(n) for n in ast.parse(text).body if isinstance(n,ast.FunctionDef)}
assert functions(original)==functions(code)
q=O/'frozen_failed15_router.py';q.write_text(code,encoding='utf-8');(O/'ROOT-ROUTER-WRAPPER-PROOF.json').write_text(json.dumps({'original_sha256':hashlib.sha256(p.read_bytes()).hexdigest(),'new_sha256':hashlib.sha256(q.read_bytes()).hexdigest(),'all_original_function_AST_exact':True,'only_scope_change':'exact original15 selectors plus literal AST param-id validation; re import','command_policy_source_binding_capture_cleanup_budget_unchanged':True,'full_bootstrap_image_acceptance':False},indent=2),encoding='utf-8')
print('Wrapper ready; launch only after previous router run terminal.',flush=True)
