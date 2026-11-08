from pathlib import Path
import ast
import copy
import hashlib
import json
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p5-native-paper-issuer'
Q=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/paper-native-issuer-v1/native-active-configuration-v1/remaining-issuer-config-scope-v1'
base='cdbcd0cf2';head='09feb8f73a805fabe6ca22121324212409379cae'
def git(*args):return subprocess.check_output(['git',*args],cwd=W).decode('utf-8').strip()
def tree(ref,path):return ast.parse(git('show',ref+':'+path))
def dump(n):return ast.dump(n,include_attributes=False)
def fn(t,name):return next(n for n in t.body if isinstance(n,ast.FunctionDef) and n.name==name)
assert not git('diff',base,head,'--','src'),'product changed'
p='tests/unit/risk/test_paper_native_issuer.py';old=tree(base,p);inv=tree(head,p)
imports=[n for n in inv.body if isinstance(n,ast.ImportFrom) and n.module=='tests.unit.risk.engine_support'];assert len(imports)==1
assert [(n.name,n.asname) for n in imports[0].names]==[('entry_case',None),('on_book',None)];inv.body.remove(imports[0])
n=fn(inv,'test_paper_step_refuses_live_or_virtual_graph_and_wrong_successor');o=fn(old,n.name)
assert ast.unparse(n.body[0].value)=='_repo(on_book(entry_case(), RiskBook.LIVE))._capture_root()';n.body[0].value=copy.deepcopy(o.body[0].value)
assigns=[s for s in n.body if isinstance(s,ast.Assign) and isinstance(s.targets[0],ast.Name) and s.targets[0].id=='wrong_successor'];assert len(assigns)==1
assert ast.unparse(assigns[0].value)=='replace(before, books=MappingProxyType({RiskBook.PAPER: replace(before.books[RiskBook.PAPER], revision=2)}))';n.body.remove(assigns[0])
calls=[c for c in ast.walk(n) if isinstance(c,ast.Call) and isinstance(c.func,ast.Name) and c.func.id=='encode_paper_step' and len(c.args)>1 and isinstance(c.args[1],ast.Name) and c.args[1].id=='wrong_successor'];assert len(calls)==1;calls[0].args[1]=ast.Name(id='before',ctx=ast.Load())
assert dump(inv)==dump(old)
p='tests/unit/service/test_paper_runtime.py';old=tree(base,p);inv=tree(head,p)
n=fn(inv,'test_paper_runtime_replaced_original_financial_owner_refuses_source_without_writer_effect') if any(isinstance(t,ast.FunctionDef) and t.name=='test_paper_runtime_replaced_original_financial_owner_refuses_source_without_writer_effect' for t in inv.body) else next(t for t in inv.body if isinstance(t,ast.FunctionDef) and t.name.startswith('test_paper_runtime_replaced_original_financial_owner_refuses_source_without_'))
changed=[c for c in ast.walk(n) if isinstance(c,ast.Constant) and c.value=='native PAPER original constructor owner changed'];assert len(changed)==1;changed[0].value='backend lifetime changed'
n=fn(inv,'test_issued_backend_tombstone_survives_gc_with_unchanged_completed_source')
found=[]
for node in ast.walk(n):
    for field,value in ast.iter_fields(node):
        if isinstance(value,list):
            for i,item in enumerate(value):
                if isinstance(item,ast.Expr) and isinstance(item.value,ast.Await) and ast.unparse(item.value.value)=='asyncio.sleep(0)':found.append((value,i))
assert len(found)==1;items,i=found[0];items.pop(i)
assert dump(inv)==dump(old)
p='tests/unit/store/test_e4_paper.py';old=tree(base,p);inv=tree(head,p);n=fn(inv,'test_uninstalled_paper_reader_does_not_ignore_actual_combined_risk_event')
found=[]
for node in ast.walk(n):
    for field,value in ast.iter_fields(node):
        if isinstance(value,list):
            for i,item in enumerate(value):
                if isinstance(item,ast.Assign) and isinstance(item.targets[0],ast.Name) and item.targets[0].id=='declared':found.append((value,i))
assert len(found)==1;items,i=found[0]
assert [ast.unparse(x.targets[0]) for x in items[i:i+4]]==['declared','cut','policy','repository']
assert ast.unparse(items[i+3].value)=='PaperRepository(owner, financial_policy=policy, financial_source=_DeclaredFinancialData(cut))'
oldfn=fn(old,n.name);original_repository=next(t for t in ast.walk(oldfn) if isinstance(t,ast.Assign) and isinstance(t.targets[0],ast.Name) and t.targets[0].id=='repository')
assert ast.unparse(original_repository.value)=='PaperRepository(owner)'
items[i:i+4]=[copy.deepcopy(original_repository)]
assert dump(inv)==dump(old)
report={'status':'CLOSED0_BOUNDED_FOUR_FIXTURE_DELTA_BATCH','reviewer':'Root01a187fc nonauthor UIDfixes','base':base,'head':head,'findings':[],
 'independent_whole_three_test_modules_inverse_exact':True,'all_product_files_exact':True,
 'scope':['GenuineLIVE originalfixture and validwrongrevision reach intendedPAPER/successor guards','Exactearlier originalconstructor-owner refusal message, originalnoeffect/assertions retained','Oneeventloop checkpoint beforeexistingGC ofcompletedresult; no extraGC/retirement shortcut','Originalfinancialcut/policy DATA bound atactualconstructor, no riskowner/backend/GENESIS/install to maskuninstalledreader guard'],
 'native':'Actual progressive failed+uncollected-only receipts passed these scopedfixtures, currentaggregate81+5 distinctPASS and17remaining, notone86case run orwholeissuer/phase acceptance.',
 'remaining':'CurrentCFGcodecselectionroundtrip failure/diagnostic/intentionalexpiry/default500performance/factory/ARM/fullgates/merge/release/phaseOPEN. This review doesnotinclude later339e10diagnostic delta.'}
out=Q/'ROOT_FIXTURE_BATCH_REVIEW.json';assert len(str(out))<260;out.write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'status':report['status'],'sha256':hashlib.sha256(out.read_bytes()).hexdigest()}))
