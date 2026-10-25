from pathlib import Path
from copy import deepcopy
from dataclasses import asdict
import ast,difflib,hashlib,json,sys
root=Path('C:/Users/NSDAA/CRYPTO');wt=root/'.claude/worktrees/kimi-p6-chatgpt';base=root/'.cache/continuation-20261024/p6-authenticated-fault-client';out=base/'v2';candidate=out/'candidate';proof=out/'proof';proof.mkdir(exist_ok=False)
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
dump=lambda n:ast.dump(n,include_attributes=False)
write=lambda p,v:p.write_text(json.dumps(v,sort_keys=True,ensure_ascii=True,indent=2)+'\n',encoding='utf-8')
assert sha(base/'proof/source-ready.json')=='b96bb509ce8d086a8beeb783b9c42c10c5acea1ca0abe13507ea4dac41f35c1c'
history=base/'history/b96bb509';manifest=json.loads((history/'history-manifest.json').read_text(encoding='utf-8'))
assert all(sha(history/r['relative_path'])==r['sha256'] for r in manifest['files'])
pre=json.loads((base/'preimages.json').read_text(encoding='utf-8'));files=[r['path'] for r in pre['owned_proposed']]
for r in pre['owned_proposed']:
    if r['preimage']=='ABSENT_BY_STAT':assert not(wt/r['path']).exists()
    else:assert sha(wt/r['path'])==r['sha256']
protected={p:{'before':h,'after':sha(wt/p),'unchanged':h==sha(wt/p)} for p,h in pre['protected'].items()};assert all(r['unchanged'] for r in protected.values())
# Both existing-file proposals are byte-identical to reviewed b96 original.
assert all((candidate/rel).read_bytes()==(base/'candidate'/rel).read_bytes() for rel in files[1:3])
old=ast.parse((base/'candidate'/files[0]).read_text(encoding='utf-8'));new=ast.parse((candidate/files[0]).read_text(encoding='utf-8'))
excluded_classes={'AuthenticatedCallFault','AttestFaultClient'}
def unchanged_part(tree):
    return ast.Module(body=[n for n in tree.body if not(isinstance(n,ast.ClassDef) and n.name in excluded_classes) and not(isinstance(n,ast.FunctionDef) and n.name=='_mint') and not(isinstance(n,ast.AnnAssign) and isinstance(n.target,ast.Name) and n.target.id=='_RECEIPTS')],type_ignores=[])
assert dump(unchanged_part(old))==dump(unchanged_part(new))
assert not any(isinstance(n,ast.Name) and n.id=='_RECEIPTS' for n in ast.walk(new))
assert not any(isinstance(n,ast.FunctionDef) and n.name=='_mint' for n in ast.walk(new))
oldcls=next(n for n in old.body if isinstance(n,ast.ClassDef) and n.name=='AttestFaultClient');newcls=next(n for n in new.body if isinstance(n,ast.ClassDef) and n.name=='AttestFaultClient')
oldinit=next(n for n in oldcls.body if isinstance(n,ast.FunctionDef) and n.name=='__init__');newinit=deepcopy(next(n for n in newcls.body if isinstance(n,ast.FunctionDef) and n.name=='__init__'))
last=newinit.body.pop();assert isinstance(last,ast.AnnAssign) and isinstance(last.target,ast.Attribute) and last.target.attr=='_receipts' and isinstance(last.value,ast.Call) and isinstance(last.value.func,ast.Name) and last.value.func.id=='WeakSet'
assert dump(newinit)==dump(oldinit)
oldexec=next(n for n in oldcls.body if isinstance(n,ast.AsyncFunctionDef) and n.name=='execute');newexec=deepcopy(next(n for n in newcls.body if isinstance(n,ast.AsyncFunctionDef) and n.name=='execute'))
otry=next(n for n in oldexec.body if isinstance(n,ast.Try));ntry=next(n for n in newexec.body if isinstance(n,ast.Try));owith=next(n for n in otry.body if isinstance(n,ast.AsyncWith));nwith=next(n for n in ntry.body if isinstance(n,ast.AsyncWith))
expected=ast.parse('''receipt = object.__new__(AuthenticatedCallFault)
object.__setattr__(receipt, "_context", context)
object.__setattr__(receipt, "_fault", fault)
object.__setattr__(receipt, "_peer", peer)
object.__setattr__(receipt, "_issuer", self)
object.__setattr__(receipt, "_consumed", False)
self._receipts.add(receipt)
return receipt
''').body
assert [dump(n) for n in nwith.body[-len(expected):]]==[dump(n) for n in expected]
nwith.body=nwith.body[:-len(expected)]+[deepcopy(owith.body[-1])]
assert dump(newexec)==dump(oldexec),'All kernel checks, context, EOF, exception and cancellation cleanup must remain exact'
alloc=[n for n in ast.walk(new) if isinstance(n,ast.Call) and dump(n.func)==dump(ast.parse('object.__new__',mode='eval').body)];assert len(alloc)==1
write(proof/'issuer-delta.json',{'status':'SOURCE_INVERSE_PASS','old_global_registry_removed':True,'global_mint_function_removed':True,'new_registry':'one WeakSet per AttestFaultClient instance; at most one execute/minted receipt','receipt_private_issuer':'exact native client identity; consume requires membership in THAT instance registry plus same context/native fields; uninitialized paths use data-free getattr guards','no_public_accept_boolean':True,'only_authenticated_allocation_location':'inline execute after unchanged actual pre/post SO_PEERCRED/context/EOF checks','execute_whole_AST_inverse_exact_after_only_inline_mint_change':True,'constructor_whole_AST_inverse_exact_after_only_instance_registry_addition':True,'all_other_codec_context_peer_timeout_cleanup_defs_exact':True,'runner_and_brain_cli_proposals_byte_exact_b96':True,'new_global_mutable_state':False,'HYG_rule_Final_allowlist_ignore_changes':False})
# Preserve ALL 51 original ordinary test bodies, only adding issuer to old forged setup.
oldtest=ast.parse((base/'candidate'/files[3]).read_text(encoding='utf-8'));newtest=ast.parse((candidate/files[3]).read_text(encoding='utf-8'));revtest=deepcopy(newtest)
added={'test_uninitialized_receipt_or_issuer_is_a_data_free_refusal','test_another_client_registry_cannot_own_a_receipt_with_a_different_issuer'}
assert {n.name for n in revtest.body if isinstance(n,ast.FunctionDef) and n.name in added}==added
revtest.body=[n for n in revtest.body if not(isinstance(n,ast.FunctionDef) and n.name in added)]
method=next(n for n in revtest.body if isinstance(n,ast.FunctionDef) and n.name=='test_raw_decoder_or_matching_integer_fields_cannot_construct_a_registered_receipt')
setup=ast.parse('object.__setattr__(forged, "_issuer", AttestFaultClient(ctx))').body[0]
assert sum(dump(n)==dump(setup) for n in method.body)==1;method.body=[n for n in method.body if dump(n)!=dump(setup)]
assert dump(revtest)==dump(oldtest)
write(proof/'test-lineage.json',{'original_test_module_AST_inverse_exact':True,'original51tests_predicates_raises_assertions_preserved':True,'original_forged_receipt_case_only_setup_adds_real_unregistered_issuer':True,'new_negative_functions':sorted(added),'positive_uid1120_proof_still_REQUIRED_not_integer_fixture':True,'tests_executed':0})
# Raw scanners are unchanged existing test code, never candidate product imports.
sys.dont_write_bytecode=True;sys.path.insert(0,str(wt))
from tests.architecture.rules.hygiene import scan_import_time_state
before_hyg=[asdict(v) for v in scan_import_time_state(old,files[0])]
static=json.loads((out/'static-final/result.json').read_text(encoding='utf-8'));assert all(r['check_exit']==r['format_exit']==0 for r in static['checks']);assert all(not rows for rows in static['hygiene'].values())
assert not any(n.startswith(('trader.','trader_')) for n in sys.modules)
write(proof/'hygiene-and-scope.json',{'old_b96_hygiene':before_hyg,'v2_hygiene':static['hygiene'],'v2_raw_scope':static['raw_scope'],'hygiene_rule_source_unchanged':str(wt/'tests/architecture/rules/hygiene.py'),'hygiene_rule_sha256':sha(wt/'tests/architecture/rules/hygiene.py'),'source_hygiene_zero_findings':True,'no_new_grants_or_suppressions':True,'static_raw_logs':str(out/'static-final/result.json')})
write(proof/'history-and-tracked-pins.json',{'old_b96_source_ready_sha256':sha(base/'proof/source-ready.json'),'old_original_candidate4_untouched':True,'history_manifest':str(history/'history-manifest.json'),'history_manifest_sha256':sha(history/'history-manifest.json'),'history_files':len(manifest['files']),'history_all_files_rehashed_match':True,'tracked_owned_preimages_exact_and_new_paths_absent':True,'protected':protected,'tracked_edits':0})
plan=[]
for n in newtest.body:
    if not isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) or not n.name.startswith('test_'):continue
    count=1
    for d in n.decorator_list:
        if isinstance(d,ast.Call) and isinstance(d.func,ast.Attribute) and d.func.attr=='parametrize':count*=len(d.args[1].elts)
    plan.append({'selector':files[3]+'::'+n.name,'proposed_cases':count,'function_ast_sha256':hashlib.sha256(dump(n).encode()).hexdigest()})
oldplan=json.loads((base/'native-plan.json').read_text(encoding='utf-8'));native=deepcopy(oldplan);native['ordinary_named']=plan;native['ordinary_static_case_count']=sum(r['proposed_cases'] for r in plan);assert native['ordinary_static_case_count']==oldplan['ordinary_static_case_count']+2
native['ordinary_v2_delta']='only two issuer/uninitialized negative cases; old51 retained; actual count governs';native['ROOT_positive_required']['not_equivalent']=['integer UID fixture','direct object allocation/instance-registry insertion as positive proof','patched getsockopt/peer validation','S09 expected_reason shortcut'];write(out/'native-plan.json',native)
patch='';delta='';rows=[]
for rel in files:
    before=(base/'preimages'/rel).read_text(encoding='utf-8') if(base/'preimages'/rel).exists() else ''
    newsource=(candidate/rel).read_text(encoding='utf-8');oldsource=(base/'candidate'/rel).read_text(encoding='utf-8')
    patch+=''.join(difflib.unified_diff(before.splitlines(True),newsource.splitlines(True),fromfile='a/'+rel,tofile='b/'+rel));delta+=''.join(difflib.unified_diff(oldsource.splitlines(True),newsource.splitlines(True),fromfile='b96/'+rel,tofile='v2/'+rel))
    rows.append({'path':rel,'proposed_absolute_path':str(wt/rel),'cache_source':str(candidate/rel),'sha256':sha(candidate/rel),'size':(candidate/rel).stat().st_size,'preimage_sha256':sha(base/'preimages'/rel) if(base/'preimages'/rel).exists() else None})
(out/'changes.patch').write_text(patch,encoding='utf-8',newline='\n');(out/'v1-to-v2.patch').write_text(delta,encoding='utf-8',newline='\n')
assert {r['path']:r['sha256'] for r in static['checks']}=={r['path']:r['sha256'] for r in rows}
oldready=json.loads((base/'proof/source-ready.json').read_text(encoding='utf-8'))
ready={'schema':'authenticated-fault-client-cache-proposal-v2','status':'FROZEN_CACHE_SOURCE_ONLY_HYGIENE_RUFF_FORMAT_SYNTAX_PASS_NOT_APPLIED','supersedes_source_ready_sha256':'b96bb509ce8d086a8beeb783b9c42c10c5acea1ca0abe13507ea4dac41f35c1c','history_manifest':str(history/'history-manifest.json'),'history_manifest_sha256':sha(history/'history-manifest.json'),'candidate_root':str(candidate),'files':rows,'static':str(out/'static-final/result.json'),'static_sha256':sha(out/'static-final/result.json'),'typing':'NOT_RUN until actual claimed new-module context, no mirror/ignore','patch':str(out/'changes.patch'),'patch_sha256':sha(out/'changes.patch'),'v1_to_v2_patch':str(out/'v1-to-v2.patch'),'v1_to_v2_patch_sha256':sha(out/'v1-to-v2.patch'),'native_plan':str(out/'native-plan.json'),'native_plan_sha256':sha(out/'native-plan.json'),'ordinary_proposed_cases':native['ordinary_static_case_count'],'wire_contract_sha256':oldready['wire_contract_sha256'],'proofs':{p.name:sha(p) for p in proof.iterdir() if p.is_file()},'tracked_edits':0,'native':0,'pytest':0,'product_runtime_imports':0,'registry':'instance-owned bounded one-call registry, no accountbook/global/mutable import-time state','kernel_auth_context_cancellation_oldrunner_inverse_preserved':True,'raw_decoder_or_fake_UID_cannot_mint_or_consume_through_any_public_API':True,'ROOT_positive_uid1120_real_fixture_still_pending':True,'ROOT_metadata_only':['scope_brain.py exact two NET rows','test_prep_grok.py exact matching fixture'],'no_S09_or_fullP6_acceptance':True}
write(proof/'source-ready.json',ready)
print(json.dumps({'ready':str(proof/'source-ready.json'),'ready_sha256':sha(proof/'source-ready.json'),'files':rows,'old_hygiene':before_hyg,'new_hygiene':static['hygiene'],'native_planned':native['ordinary_static_case_count'],'typing':'NOT_RUN','tracked0_native0':True},indent=2))
