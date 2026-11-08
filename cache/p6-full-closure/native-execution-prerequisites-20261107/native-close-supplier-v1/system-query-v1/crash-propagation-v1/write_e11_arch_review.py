from pathlib import Path
import ast
import copy
import datetime
import hashlib
import json
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO');Q=Path(__file__).parent
HEAD='2b86241c37c6e2f934fb6c51f6fc3d15a0c748d9';E1='e1e68201b8e4f1698d43ddd84af741a862172c54';REMEDY='4e35a2cde'
def git(*args):return subprocess.run(['git',*args],cwd=R,check=True,capture_output=True).stdout
def sha(raw):return hashlib.sha256(raw).hexdigest()
def dump(node):return ast.dump(node,include_attributes=False)
def save(name,value):(Q/name).write_text(json.dumps(value,indent=2),encoding='utf-8')
claim=json.loads((Q/'ROOT_E11_INTEGRATED_ARCH_REVIEW_CLAIM.json').read_text(encoding='utf-8'))
proofraw=(Q/'CURRENT_SOURCE_PROOF.json').read_bytes();assert sha(proofraw)=='c4b3103bc038b4151141c8d710559aca24e39e24e557754c09a4d5dcfe68066c'
BASE=git('rev-parse',REMEDY+'^').decode().strip()
allowed={'src/trader/execution/engine.py':{'_schedule'},'src/trader/execution/protection.py':{'_checkpoint','_checkpoint_adjustment','_prepare_native_recon_absence','_prepare_native_recon_algo','_prepare_native_recon_algo_chain','_prepare_native_recon_algo_group'}}
def methods(tree):return {n.name:n for n in ast.walk(tree) if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef))}
compat={};actualtrees={}
for path,names in allowed.items():
    before=git('show',BASE+':'+path);after=git('show',HEAD+':'+path)
    assert sha(after)==claim['source_files'][path] and after==git('show',E1+':'+path)
    old,new=ast.parse(before.decode('utf-8')),ast.parse(after.decode('utf-8'))
    left,right=methods(old),methods(new);assert left.keys()==right.keys()
    changed={k for k,n in left.items() if dump(n)!=dump(right[k])};assert changed==names
    strippedold,strippednew=copy.deepcopy(old),copy.deepcopy(new)
    for tree in (strippedold,strippednew):
        for n in ast.walk(tree):
            if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name in names:n.body=[ast.Pass()]
    assert dump(strippedold)==dump(strippednew)
    compat[path]={'sha256':sha(after),'byteexact_E1':True,'baseline':BASE,'changed_only':sorted(changed),'all_other_function_nodes_exact':True,'whole_module_body_inverse':True,'old_function_count':len(left)}
    actualtrees[path]=(old,new)
engineold,enginenew=actualtrees['src/trader/execution/engine.py'];oldmethod=methods(engineold)['_schedule'];newmethod=copy.deepcopy(methods(enginenew)['_schedule'])
changedhandler=[]
for handler in ast.walk(newmethod):
    if isinstance(handler,ast.ExceptHandler) and handler.name=='cleanup':
        assert isinstance(handler.type,ast.Tuple) and [dump(n) for n in handler.type.elts]==[dump(ast.Name(id='Exception',ctx=ast.Load())),dump(ast.Attribute(value=ast.Name(id='asyncio',ctx=ast.Load()),attr='CancelledError',ctx=ast.Load()))]
        handler.type=ast.Name(id='BaseException',ctx=ast.Load());changedhandler.append(handler)
assert len(changedhandler)==1 and dump(newmethod)==dump(oldmethod)
protection=methods(actualtrees['src/trader/execution/protection.py'][1])
for name in allowed['src/trader/execution/protection.py']:
    node=protection[name]
    assert not any(isinstance(n,ast.ExceptHandler) and (n.type is None or (isinstance(n.type,ast.Name) and n.type.id=='BaseException')) for n in ast.walk(node))
testpath='tests/unit/execution/test_native_crash_propagation.py';raw=git('show',HEAD+':'+testpath)
assert sha(raw)==claim['source_files'][testpath] and raw==git('show',E1+':'+testpath)
selectors=[];count=0
for node in ast.parse(raw.decode('utf-8')).body:
    if isinstance(node,ast.FunctionDef) and node.name.startswith('test_'):
        cases=1
        for dec in node.decorator_list:
            assert isinstance(dec,ast.Call) and isinstance(dec.func,ast.Attribute) and dec.func.attr=='parametrize'
            assert 'request' not in ast.literal_eval(dec.args[0]).split(',')
            cases*=len(ast.literal_eval(dec.args[1]))
        selectors.append({'selector':testpath+'::'+node.name,'cases':cases});count+=cases
assert count==38
sourceproof={'source':HEAD,'same_E1':E1,'baseline':BASE,'source_file_compatibility':compat,'engine_inverse':'WHOLE_schedule AST EXACTbase after replacing ONLY cleanup tuple with originalBaseException; no otheralgorithm change','protection':'Only6declaredbodychanges; no broadBaseException catches in changednodes; lockawait staysBEFOREtry, localcompletedfalse/finallyretirement replacesrethrowhandler, originalowner/Task/image/registration checks retained','test_sha256':sha(raw),'test_byteexact_E1':True,'selectors':selectors,'count':38,'no_execution':'gitobjects/AST/source only; no targetimports/native/scanwaiver or source mutation'}
save('E11_ARCH_SOURCE_INVERSE.json',sourceproof)
review={
 'verdict':'CLOSED0_INDEPENDENT_SOURCE_ONLY_NATIVE_ALL_UNRUN',
 'head':HEAD,'source_byteexact_E1':E1,'baseline':BASE,'reviewer':'E11/e11_takeover/win-naji','utc':datetime.datetime.now(datetime.UTC).isoformat(),
 'claim_sha256':sha((Q/'E11_REVIEW_CLAIM.json').read_bytes()),'source_inverse_sha256':sha((Q/'E11_ARCH_SOURCE_INVERSE.json').read_bytes()),'author_source_proof_sha256':sha(proofraw),
 'scope':'ONE integrated exact7originalnodes+whole5testfunctions/38MODELcases. Two2b8 productfiles+newtest byteexactE1 independentlyverified. Unrelated2b8 OMS/source changes are not reviewed or accepted.',
 'findings':[],
 'dispositions':[
  {'node':'ExecEngine._schedule','result':'Original ordinary runfailure/cancellation continues actual reservation.end_async. Ordinary cleanupException orCancelledError remains recorded on SAME originalerror via note+explicitcause; originalobject rethrows. SystemExit/KeyboardInterrupt from cleanup bypass catch/reach caller with originalcontext, and originalouterfinally still removes transient reservationmap. Original initialprocessdeath doesnotinventEND (restart owns debt); allotherbody/nonnative/end/schedule/report math unchanged.'},
  {'nodes':['_checkpoint','_checkpoint_adjustment'],'result':'Local completedFalse/finally marks persistent uncertain checkpoint debt whenever original await/validation doesnotcomplete normally, including ordinary/cancel/process exceptions. No catch/suppression/newreturn. Successfuloriginalowner returns setcompletedTrue. Missingadjustmentport retains same sticky debt, no automaticretry or fabricateddurablewrite. Original memory/noowner return and earlierstickyrefusal exact.'},
  {'nodes':['_prepare_native_recon_absence','_prepare_native_recon_algo','_prepare_native_recon_algo_group','_prepare_native_recon_algo_chain'],'result':'Original await lock.acquire remainsoutside cleanuptry, so cancelled waiter cannot release anotherholder. Only after actualacquire does localfailure-retirement finally release this lock. Original owner/currentTask/selectedrecords/stagedcopies/images/registration predicates stayunchanged; successfulprepared registration sets completedTrue and retains original lock for genuine later physical Source retirement. AllBase exceptions from original preparation propagate automatically; no fake receipt/afterimage/effect.'},
 ],
 'test_qualification':[
  '10checkpoint MODELcases cover bothoriginalmethods xsuccess/ordinary/cancel/SystemExit/KeyboardInterrupt; sameerrorobject, onceowner call, stickylaterrefusal/no extra callback and originalcoverimage unchanged.',
  'Actual asyncio.Lock waiter cancelled after fixed original acquire CodeObject PY_START readiness while original otherholder ownslock; sameholder remainslocked, no nativepreparedregistration, unconditional observer/worker/lock cleanup.',
  '16preparation cases run genuine original SIM close/algo/group/chain helper then fixed original pureimage CodeObject raises eachordinary/cancel/processerror while actualtrade lockheld and before registration. Sameerror, invokedonce, allregistries empty, original lockreacquirable, monitoring callbacks/masks ownID released. Helper/setup source reviewed: no earlier image callback is treated as target.',
  'Missingadjustmentowner explicitoriginal protocolrefusal setsstickydebt withcompletecover unchanged.',
  '10original Engine cleanup MODELcases use original SliceReservation/LedgerSlices with no-send RunFailure and controlled asyncEND. Exact erroridentity/cause/note/processcontext, oneEND, transientmapremoved, failedcleanuporiginal riskledger unchanged. They do not claim real FULL/recovery completion.',
 ],
 'qualification_limits':'These38 target-hardware executions remainALLUNRUN and fixturesareexplicitSIM/MODEL, notactualStore/Source/financialreceipt/signing/ENTRY/restore authority. Mypy/static/current sourceproof and no broadscanner findings are notnativePASS or fullgate. No originalspec/lock/ledger/math/schema/scanner waiver introduced.',
 'next':'Rootauthoritative resource turn: changedARCH1 +new38 +changedparent4 +originalschedule1 =44 scopedcases; originalSYS diagnostic1 separate. Actual currentinput gates/H1-H5/fullintegration/native/verifiedmerge/deploy/whole5/6 remainOPEN. Review reuses sourceE1 only; no gate/merge approval.',
 'no_mutation':'Ignored reviewevidence only; no tracked/HF/AGENTS/main edits, native/import/test execution or inboxACK byreviewer.',
}
save('INDEPENDENT_ARCH_REVIEW_E11.json',review)
print(json.dumps({'verdict':review['verdict'],'head':HEAD,'review_sha256':sha((Q/'INDEPENDENT_ARCH_REVIEW_E11.json').read_bytes()),'source_inverse_sha256':review['source_inverse_sha256'],'case_count':count,'compatibility':compat},indent=2))
