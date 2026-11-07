from pathlib import Path
import ast
import concurrent.futures
import hashlib
import json
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO')
Q=R/'.cache/p6-full-closure/phase56-pr-closure-20261107/legacy-port-inclusion-v1'
prs=json.loads((Q/'ACTUAL_PR_FILES.json').read_text(encoding='utf-8'))
MAIN='a8203b766bf9a986e695e1bd34bcd52568b2c4b0'

def read(ref,path):
    p=subprocess.run(['git','show',f'{ref}:{path}'],cwd=R,capture_output=True,check=False)
    return None if p.returncode else p.stdout.decode('utf-8')

def nodes(text):
    result={}
    if text is None:return result
    def visit(body,prefix=''):
        for n in body:
            if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)):
                result[prefix+n.name]=ast.dump(n,include_attributes=False)
            elif isinstance(n,ast.ClassDef):
                header=ast.ClassDef(name=n.name,bases=n.bases,keywords=n.keywords,body=[],decorator_list=n.decorator_list,type_params=n.type_params)
                result[prefix+n.name+'.<class_header>']=ast.dump(header,include_attributes=False)
                visit(n.body,prefix+n.name+'.')
    visit(ast.parse(text).body)
    return result

def compare(pr):
    head=pr['headRefOid'];base=subprocess.check_output(['git','merge-base',head,MAIN],cwd=R,text=True).strip()
    files=[]
    for entry in pr['files']['nodes']:
        path=entry['path']
        if not path.endswith('.py'):continue
        before=read(base,path);old=read(head,path);current=read(MAIN,path)
        b,o,n=nodes(before),nodes(old),nodes(current)
        changed={k:v for k,v in o.items() if b.get(k)!=v}
        file={'path':path,'base':base,'old_sha256':None if old is None else hashlib.sha256(old.encode()).hexdigest(),'merged_sha256':None if current is None else hashlib.sha256(current.encode()).hexdigest(),
              'whole_module_ast_exact': old is not None and current is not None and ast.dump(ast.parse(old),include_attributes=False)==ast.dump(ast.parse(current),include_attributes=False),
              'own_changed_nodes':[{'name':k,'inclusion':'AST_EXACT' if n.get(k)==v else 'CHANGED' if k in n else 'NOT_AT_SAME_PATH','original_ast_sha256':hashlib.sha256(v.encode()).hexdigest()} for k,v in changed.items()],
              'removed_original_nodes':[k for k in b if k not in o]}
        files.append(file)
    return {'pr':pr['number'],'head':head,'base':base,'actual_merged_target':MAIN,'files':files,'status':'RAW_AST_COMPARISON_ONLY; moved/superseded nodes need semantic review, not automatic closure'}

with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:results=list(pool.map(compare,prs))
out=Q/'RAW_CHANGED_NODE_INCLUSION.json';assert not out.exists()
out.write_text(json.dumps(results,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
for pr in results:
    print(json.dumps({'pr':pr['pr'],'head':pr['head'],'files':[{'path':f['path'],'whole_exact':f['whole_module_ast_exact'],'exact':sum(n['inclusion']=='AST_EXACT' for n in f['own_changed_nodes']),'needs_semantic_review':[n['name'] for n in f['own_changed_nodes'] if n['inclusion']!='AST_EXACT']} for f in pr['files']]},ensure_ascii=False))
