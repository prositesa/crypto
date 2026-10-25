from pathlib import Path
import ast, copy, difflib, hashlib, json
ROOT=Path('C:/Users/NSDAA/CRYPTO')
WT=Path('C:/Users/NSDAA/.codex/worktrees/linux-runtime-reconciliation/CRYPTO')
B=ROOT/'.cache/continuation-20261024/linux-runtime-reconciliation/reinitialize-owner-candidate'
sha=lambda b:hashlib.sha256(b).hexdigest()
paths=['src/trader/admin/vault/filevault.py','tests/unit/vault/test_file_vault_io.py']
proof=[]; selection=[]; patch=[]
for p in paths:
 old=(B/'preimages'/p).read_bytes(); new=(B/'source'/p).read_bytes()
 assert (WT/p).read_bytes()==old,(p,'tracked preimage moved')
 a=ast.parse(old); n=ast.parse(new); inv=copy.deepcopy(n)
 names=lambda t:{x.name for x in t.body if isinstance(x,(ast.ClassDef,ast.FunctionDef,ast.AsyncFunctionDef))}
 additions=sorted(names(n)-names(a))
 inv.body=[x for x in inv.body if not isinstance(x,(ast.ClassDef,ast.FunctionDef,ast.AsyncFunctionDef)) or x.name not in additions]
 if p.startswith('src/'):
  for x in inv.body:
   if isinstance(x,ast.FunctionDef) and x.name=='_perform_owner':
    assert isinstance(x.body[0],ast.If) and ast.unparse(x.body[0].test)=='operation.kind == \'reinitialize\''
    x.body=x.body[1:]
   if isinstance(x,ast.ClassDef) and x.name=='FileVault':
    x.body=[m for m in x.body if not isinstance(m,ast.FunctionDef) or m.name!='reinitialize']
 else:
  for x in inv.body:
   if isinstance(x,ast.ImportFrom) and x.module=='trader.admin.vault.vaultkey':
    x.names=[v for v in x.names if v.name!='IntakeProblem']
 assert ast.dump(inv,include_attributes=False)==ast.dump(a,include_attributes=False),p
 compile(new,p,'exec',dont_inherit=True)
 test_nodes=[]
 if p.startswith('tests/'):
  for fn in n.body:
   if isinstance(fn,ast.FunctionDef) and fn.name in additions and fn.name.startswith('test_'):
    count=1
    for dec in fn.decorator_list:
     if isinstance(dec,ast.Call) and ast.unparse(dec.func)=='pytest.mark.parametrize': count*=len(ast.literal_eval(dec.args[1]))
    test_nodes.append({'node':p+'::'+fn.name,'static_expected_cases':count})
  selection.extend(test_nodes)
 proof.append({'path':p,'preimage_sha256':sha(old),'candidate_sha256':sha(new),'new_top_level_nodes':additions,'changed_old_function_nodes':['_perform_owner'] if p.startswith('src/') else [],'new_class_method':'FileVault.reinitialize' if p.startswith('src/') else None,'whole_module_inverse_AST_exact':True,'compiled_not_executed':True,'all_original_test_functions_exact':True if p.startswith('tests/') else None})
 patch.extend(difflib.unified_diff(old.decode().splitlines(True),new.decode().splitlines(True),fromfile='a/'+p,tofile='b/'+p))
(B/'proof/implementation.patch').write_text(''.join(patch),encoding='utf-8',newline='\n')
(B/'proof/AST-lineage.json').write_text(json.dumps(proof,indent=2,sort_keys=True)+'\n',encoding='utf-8')
(B/'proof/native-selection-proposed.json').write_text(json.dumps({'status':'SOURCE_ONLY_NOT_COLLECTED_NOT_EXECUTED','tests':selection,'static_expected_cases':sum(v['static_expected_cases'] for v in selection),'scope':'new explicit reinitialize owner path and direct default-create preservation only; no old1429/1190 replay'},indent=2,sort_keys=True)+'\n',encoding='utf-8')
# Preserve the initial tool-observed style-only failure; no tests were invoked.
history={'initial':{'producer_sha256':'5dca85765082a90c72b200535499d9c433a7eaf9a107ecec8f7a981e8c121c4e','test_sha256':'bfc6f9118f526c70b4f89693006d975886067ada041b1a7acc92f510fec89382','producer_ruff_exit':0,'test_ruff_exit':1,'actual_message':'complex-structure: `_killed_reinitializer` is too complex (13 > 12)','line':1236,'provenance':'preserved actual exec tool output chunk2bcadd; previous generic static-r1 filenames were overwritten by later narrow fixes, this history records that fact without a fake rerun'},'repair':'factor shared checkpoint comparison into local at(stage); no assertion relaxation','final_source_ruff':0,'final_test_ruff':0,'functional_runs':0}
(B/'proof/static-history.json').write_text(json.dumps(history,indent=2,sort_keys=True)+'\n',encoding='utf-8')
finalstatic=json.loads((B/'proof/static-r1.json').read_text(encoding='utf-8'))
assert all(v['ruff_exit']==0 for v in finalstatic)
(B/'proof/static-final.json').write_text(json.dumps(finalstatic,indent=2,sort_keys=True)+'\n',encoding='utf-8')
ready={'status':'FROZEN_SOURCE_ONLY_REVIEW_PENDING_NO_NATIVE_ACCEPTANCE','candidate_root':str(B/'source'),'owner':'KR4 / parent ROOT sole apply+Git+docs','authority':'Linux L6 research[1].report129/185/187; explicit ROOT interpretation and release watch36 at06eaba5fc','source_release_receipt':str(ROOT/'.cache/continuation-20261024/linux-runtime-reconciliation/l6-recovery-gaps-claim/release.json'),'API_sha256':sha((B/'proof/API-contract.json').read_bytes()),'files':proof,'proofs':{},'static_expected_new_cases':sum(v['static_expected_cases'] for v in selection),'actual_collected':0,'actual_executed':0,'checks':{'Ruff2':'PASS via binary stdin logical paths','format2':'PASS','syntax2':'compile only, no imports','AST':'whole inverse exact; original32 reader/kernel and all old owner/test definitions preserved except leading explicit dispatch branch'},'contracts':['valid delivered current key before mutation; no old ciphertext authentication or plaintext read','all old current/prev and <=11 managed-generation safe bounded members archived before replacement','exclusive uid0700 lost batch; exact held inode hardlinks uid0600 <=1MiB; no archive deletion even on failure','all archive/source barriers must return before original conditional publication','new empty authenticated g1 and actual ordinary post-recovery CRUD','prepublication fixed refusal; attempted publication UNCERTAIN; durable primary plus failed history/close COMMITTED_CLEANUP_FAILED','existing5s flock/crypto/format/Secret/KeyManager/limits unchanged'],'honest_limits':['cooperative same-UID writer model; cannot guarantee malicious-root or in-place mutation immutability','SIGKILL test plan is controlled process death, not physical power-loss proof','partial archives remain; no automatic archive pruning/resumption or retry','old physical ciphertext may be empty/corrupt/unsupported because this is lost-key preservation, not authenticated restoration','no runtime/native/mypy result yet; parent must apply coherent CLI+owner source then fresh native focused checks'],'next':'independent MV/ROOT source review; ROOT apply/checkpoint; actual native new selection once released'}
for name in ('API-contract.json','implementation.patch','AST-lineage.json','native-selection-proposed.json','static-history.json','static-final.json'):
 ready['proofs'][name]=sha((B/'proof'/name).read_bytes())
b=(json.dumps(ready,indent=2,sort_keys=True)+'\n').encode(); (B/'proof/source-ready.json').write_bytes(b)
print(json.dumps({'receipt':str(B/'proof/source-ready.json'),'sha256':sha(b),'files':[{k:v[k] for k in ('path','candidate_sha256')} for v in proof],'expected_cases':ready['static_expected_new_cases'],'new_tests':len(selection),'tracked_unchanged':True},indent=2))
