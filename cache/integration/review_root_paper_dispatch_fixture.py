from pathlib import Path
import ast
import copy
import json
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p5-native-paper-issuer';Q=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/paper-native-issuer-v1/native-active-configuration-v1/remaining-issuer-config-scope-v1/composite-dispatch-fixture-remedy'
def git(*args):return subprocess.check_output(['git',*args],cwd=W).decode('utf-8').strip()
base='8d71e5a33f7a323ae6a65da563e6d033f329a314';source='caa38ec56e66c91486dc59888c5d5ee8c64add00';head='cdbcd0cf2608e083e06af2937f66c369de4c7003';path='tests/unit/risk/test_paper_native_issuer.py'
assert git('rev-parse','HEAD')==head and not git('status','--porcelain')
assert git('diff','--name-only',source,head).splitlines()==['docs/HANDOFF.md']
assert not git('diff',base,source,'--','src','scripts','deploy','deps','config')
old=ast.parse(git('show',base+':'+path));new=ast.parse((W/path).read_text(encoding='utf-8'))
helper=next(n for n in new.body if isinstance(n,ast.FunctionDef) and n.name=='_paper_dispatch_record');text=ast.unparse(helper)
assert 'client_id(key, ClientIdRole.ENT, BookLetter.PAPER, scope.segment, revision=0)' in text
assert 'return make_record(scope=scope, key=key, client_id=placement, kind=kind)' in text
new.body.remove(helper)
new.body=[n for n in new.body if not (isinstance(n,ast.ImportFrom) and n.module=='trader_domain.exchange_models' and [a.name for a in n.names]==['OrderKind'])]
for n in new.body:
    if isinstance(n,ast.ImportFrom) and n.module=='trader_domain.exec_ids':n.names=[a for a in n.names if a.name=='DispatchPurpose']
for name in ['test_every_primary_slice_requires_its_own_original_plan','_system_publication']:
    a=next(n for n in old.body if isinstance(n,ast.FunctionDef) and n.name==name);b=next(n for n in new.body if isinstance(n,ast.FunctionDef) and n.name==name)
    assert isinstance(b.body[0],ast.Assign) and isinstance(b.body[0].value,ast.Call) and b.body[0].value.func.id=='_paper_dispatch_record'
    b.body[:1]=copy.deepcopy(a.body[:3])
assert ast.dump(old)==ast.dump(new)
review={'status':'CLOSED0_COMPOSITE_DISPATCH_DATA_FIXTURE','reviewer':'Root01a187fc nonauthor UIDfixture','source':source,'carrier':head,'independent_whole_module_inverse_exact':True,'product_exact':True,'findings':[],'scope':'Only2DATA construction sites useoriginalclientid factory+originalmake_record withPAPERscope/key/actualpurpose/slice/ENT/revision0/requesthash jointly. PrimaryOrderKind andsystemkindNone originalintents/values/assertions unchanged. No native issuance/authority, hardcodedprefix orvalidator/parser relaxation.','native_after':'UNRUN onlyfailed1+unexecuted87=88; prior8+2+functional5 reused. expire500last remainsactualsubject; no pretargetfixtureRED promoted.'}
(Q/'ROOT_REVIEW.json').write_text(json.dumps(review,indent=2)+'\n',encoding='utf-8');print(json.dumps(review))
