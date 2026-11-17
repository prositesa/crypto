from pathlib import Path
from datetime import datetime,timezone
import ast,json,hashlib
P=Path('C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/native-core-schema-export-proposal-v1/proposal');claim=json.loads((P.parent/'root-before-cache-edit-claim-v1/CLAIM.json').read_text(encoding='utf-8'))
def sha(x):return hashlib.sha256(x).hexdigest()
def records(raw):
    text=raw.decode('utf-8');lines=raw.splitlines(keepends=True);result={}
    def walk(nodes,prefix=''):
        for node in nodes:
            if isinstance(node,(ast.ClassDef,ast.FunctionDef,ast.AsyncFunctionDef)):
                name=prefix+node.name
                if not isinstance(node,ast.ClassDef):
                    start=min([node.lineno]+[d.lineno for d in node.decorator_list]);body=b''.join(lines[start-1:node.end_lineno]);result[name]={'raw_sha256':sha(body),'AST_sha256':sha(ast.dump(node,include_attributes=False).encode()),'lines':[start,node.end_lineno]}
                walk(node.body,name+'.')
    walk(ast.parse(text).body);return result
paths=[*claim['source5_before'],*claim['test6_before'],'tests/architecture/test_tripwires.py'];diffs={}
for name in paths:
    old=records((P/'base'/name).read_bytes());new=records((P/'target'/name).read_bytes());changes={k:{'before':v,'after':new.get(k)} for k,v in old.items() if k not in new or v['raw_sha256']!=new[k]['raw_sha256'] or v['AST_sha256']!=new[k]['AST_sha256']}
    diffs[name]={'old_count':len(old),'new_count':len(new),'old_changed':changes,'new_names':sorted(new.keys()-old.keys()),'old_all_other_raw_AST_held':True}
new_selectors=[];old_selectors=[];census=[];reserved=[];dynamic=[]
for name in [*claim['test6_before'],'tests/architecture/test_tripwires.py']:
    oldtree=ast.parse((P/'base'/name).read_text(encoding='utf-8'));tree=ast.parse((P/'target'/name).read_text(encoding='utf-8'));oldnames={n.name for n in oldtree.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name.startswith('test_')};env={}
    for node in tree.body:
        if isinstance(node,ast.Assign):
            for target in node.targets:
                if isinstance(target,ast.Name):env[target.id]=node.value
        elif isinstance(node,ast.AnnAssign) and isinstance(node.target,ast.Name):env[node.target.id]=node.value
    def count(node):
        if isinstance(node,(ast.List,ast.Tuple)):return len(node.elts)
        if isinstance(node,ast.Name) and node.id in env:return count(env[node.id])
        return None
    for node in tree.body:
        if not isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef)) or not node.name.startswith('test_'):continue
        selector=name+'::'+node.name;new=node.name not in oldnames;cases=1
        for dec in node.decorator_list:
            if not isinstance(dec,ast.Call) or not isinstance(dec.func,ast.Attribute) or dec.func.attr!='parametrize':continue
            names=ast.literal_eval(dec.args[0]);names=names.split(',') if isinstance(names,str) else list(names)
            if 'request' in [s.strip() for s in names]:reserved.append(selector)
            amount=count(dec.args[1])
            if amount is None:cases=None;dynamic.append(selector)
            elif cases is not None:cases*=amount
        (new_selectors if new else old_selectors).append(selector)
        if new:census.append({'selector':selector,'literal_cases':cases})
assert not reserved
out={'at':datetime.now(timezone.utc).isoformat(),'status':'AST_ONLY_BODY_DIFF_AND_LITERAL_CENSUS_NOT_COLLECTION','functions':diffs,'new_tests':census,'new_direct_testfunctions':len(new_selectors),'new_literal_cases':sum(row['literal_cases'] for row in census if row['literal_cases'] is not None),'new_dynamic_case_functions':[row['selector'] for row in census if row['literal_cases'] is None],'old_test6_direct_count':sum(1 for s in old_selectors if not s.startswith('tests/architecture/')),'legacy_dynamic_selectors_UNRUN':dynamic,'reserved_request_absent':True,'scope':'Literal function selectors and parameter-list lengths only. Old dynamic AdminVerb/REQUESTS collection is affected by new enum/request and remains UNRUN; no old/new aggregate runtime acceptance.'}
for filename,value in [('FUNCTION_CENSUS.json',out),('NEW_TEST_SELECTORS.json',new_selectors),('OLD_HELD_TEST_SELECTORS.json',old_selectors)]:
    (P/filename).write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'new_functions':len(new_selectors),'literal_new_cases':out['new_literal_cases'],'old_test6_direct':out['old_test6_direct_count'],'changed_old_names':{p:list(row['old_changed']) for p,row in diffs.items()},'new_tests':census},ensure_ascii=False,indent=2))
