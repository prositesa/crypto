from pathlib import Path
import ast
import copy
import hashlib
import json
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p6-private-vault-migration-source';Q=R/'.cache/p6-full-closure/train7-pr142-inherited-repair-v1/account-record-fixtures-e11/native78-attribution-v1';base='6a7b771bcb8ac91d0c642a925f8c6f17a7b59189';source='c7dcde111b50107ad165f474618c384b33471b14'
def git(*args):return subprocess.check_output(['git',*args],cwd=W).decode('utf-8').strip()
assert git('rev-parse','HEAD')==source and not git('status','--porcelain')
paths=['src/trader/sys/service/brain_admin.py','src/trader/sys/service/brain_account_operation.py']
for path in paths:
    old=ast.parse(git('show',base+':'+path));new=ast.parse((W/path).read_text(encoding='utf-8'))
    if path.endswith('brain_admin.py'):
        fn=next(n for n in ast.walk(new) if isinstance(n,ast.FunctionDef) and n.name=='_action');found=[]
        for n in ast.walk(fn):
            for _,items in ast.iter_fields(n):
                if isinstance(items,list):
                    for i,item in enumerate(items):
                        if isinstance(item,ast.Assign) and isinstance(item.value,ast.Call) and ast.unparse(item.value)=='operations.prepare(native, entry)':found.append((items,i))
        assert len(found)==1;items,i=found[0];items.insert(i,ast.parse('runtime.revoke_account_controls(provider, account)').body[0])
    else:
        cls=next(n for n in new.body if isinstance(n,ast.ClassDef) and n.name=='AccountOperationOwner');fn=next(n for n in cls.body if isinstance(n,ast.FunctionDef) and n.name=='prepare');found=[]
        for n in ast.walk(fn):
            if isinstance(n,ast.Try) and n.body and ast.unparse(n.body[0])=="self.runtime.revoke_account_controls(provider, cast('str', account))":found.append(n)
        assert len(found)==1;found[0].body.pop(0)
    assert ast.dump(old)==ast.dump(new),path
test='tests/unit/service/test_brain_account_status.py';old=ast.parse(git('show',base+':'+test));new=ast.parse((W/test).read_text(encoding='utf-8'));a={n.name:ast.dump(n) for n in old.body if isinstance(n,(ast.FunctionDef,ast.ClassDef))};b={n.name:ast.dump(n) for n in new.body if isinstance(n,(ast.FunctionDef,ast.ClassDef))};assert all(b[k]==v for k,v in a.items());assert set(b)-set(a)=={'test_signout_retains_human_intent_before_actual_pending_status_retirement','test_signout_status_unlink_failure_retains_unknown_without_run'}
receipt=R/'.cache/integration/receipts/ROOT142-ORDERING-c7dc.json';r=json.loads(receipt.read_text(encoding='utf-8'));assert r['exit']==0 and r['identity']=='PROVEN_CLEAN_AND_UNCHANGED' and r['before']['head']==source
proof=Q/'ORDERING_H1_H5_INPUT_CALLEE_DISPOSITION_E11.json';assert hashlib.sha256(proof.read_bytes()).hexdigest()=='8f8bc294346d2cb0854598c36a68cb39580e973101b06e1d6a712f234da1a0ee'
review={'status':'CLOSED0_INTEGRATED_ORDERING_SOURCE_BATCH','reviewer':'Root01a187fc nonauthor E11fix','source':source,'independent_whole_two_product_modules_inverse_exact':True,'all_original_status_test_nodes_exact':True,'findings':[],'causality':'Keep exact genuineHUMAN tip/prefix checks thenrealINTENT beforelocalrevocation, while newoperationnotpending. Existingtry retainsUNKNOWN onactualstatusunlink/sessionfailure andunchangedpublishfence. No suffixallowlist/skipflag/newauthority/schema/owner. Actualnew testsverifyHUMAN->INTENT->STATE->PUBLISHED once/noselfcancel plusactualunlinkfaultINTENT->UNKNOWN/noRUN/debt retained.','native':'Official40PASS nofail/skip/deselect oncleansource; bounded40 only, notphysicalCLI terminal orfullphase. Originalfailed/overflow/causalproofs retained.','hardening_qualification':'Independent source2nodedelta+actual51root/736closure report8f8bc: no changedH1-H5 runtimecallee/ASTfactorytarget/catalogue/grant/schema input. No1325replay orwholeH1-H5pass invented; integratedfullgate stillrequired.','remaining':'SAME136 ordinarydependencyintegration/newcurrentprep/ClaudeTRAIN7 rebuild/currentauthoritative+nativeARM acceptance/deploy/full5/6. OldARM16MiBSTOP failure unchanged/recheck underproperplatform.','review_scope':'This exact currentrepair batch source review closed; no whole-phase acceptance or readymerge into main inferred.'}
(Q/'ROOT_INTEGRATED_ORDERING_REVIEW.json').write_text(json.dumps(review,indent=2)+'\n',encoding='utf-8');print(json.dumps(review))
