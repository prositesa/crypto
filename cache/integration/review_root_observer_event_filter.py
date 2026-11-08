from pathlib import Path
import ast
import json
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p6-private-vault-migration-source';Q=R/'.cache/p6-full-closure/train7-pr142-inherited-repair-v1/account-record-fixtures-e11/native78-attribution-v1'
def git(*args):return subprocess.check_output(['git',*args],cwd=W).decode('utf-8').strip()
head='6a7b771bcb8ac91d0c642a925f8c6f17a7b59189';base='3b4bf09ff9fbe01a345848ddfd4907bfe3489a72';path='tests/unit/service/test_brain_account_status.py'
assert git('rev-parse','HEAD')==head and not git('status','--porcelain')
a=ast.parse(git('show',base+':'+path));b=ast.parse((W/path).read_text(encoding='utf-8'));found=[]
target=ast.dump(ast.parse("label == 'operation.need' and event != 'exception'",mode='eval').body)
for node in ast.walk(b):
    for _,items in ast.iter_fields(node):
        if isinstance(items,list):
            for index,item in enumerate(items):
                if isinstance(item,ast.If) and ast.dump(item.test)==target:found.append((items,index))
assert len(found)==1;items,index=found[0];assert ast.unparse(items[index].body[0])=='return observe';items.pop(index);assert ast.dump(a)==ast.dump(b)
assert not git('diff',base,head,'--','src','scripts','deploy','deps','config')
review={'status':'CLOSED0_OBSERVER_EVENT_FILTER_ONLY','reviewer':'Root01a187fc nonauthor E11observer','source':head,'whole_module_inverse_exact':True,'findings':[],'scope':'Suppress onlyhot operation.need successfulcall/return afterline/opcodeoff; returntrace retainsactualexception callback. Fixed13codeobjects/cap512/overflowUNKNOWN/privacy/originalsignoutcall/4qualifiedPASSbodies/product exact.','historical':'Original3b overflow512 remainsUNKNOWN, no candidate promoted. Rootinitialshellquoting preparatorySyntaxError executednothing, preserved separately.','native_after':'UNRUN onlydiagnostic once aftercurrentPG/free1slot; no4+73+385replay orproductfix/phaseclaim'}
(Q/'ROOT_OBSERVER_REVIEW_6A7B.json').write_text(json.dumps(review,indent=2)+'\n',encoding='utf-8');print(json.dumps(review))
