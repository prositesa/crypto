"""Freeze whole claimed fixture, exact original exception/assertion mapping."""
from pathlib import Path
from collections import Counter
import ast
import difflib
import hashlib
import json
import subprocess

root=Path('C:/Users/NSDAA/CRYPTO');out=Path(__file__).parent/'high3-repair/admin-binding-fixture-remedy'
rel='tests/unit/service/test_safety_admin_binding.py';p=out/'files'/rel;original=out/'originals'/rel
oldraw=original.read_bytes();raw=p.read_bytes()
assert oldraw==subprocess.check_output(['git','show','29c8b773b:'+rel],cwd=root)
assert all(r['exit']==0 for r in json.loads((out/'ruff.json').read_text(encoding='utf-8')))
assert json.loads((out/'mypy.json').read_text(encoding='utf-8'))['exit']==0
old=ast.parse(oldraw);new=ast.parse(raw)
def funcs(tree):return {n.name:n for n in tree.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef))}
of,nf=funcs(old),funcs(new)
changed={'test_actual_deferred_owner_live_read_and_endpoint_close_preserves_borrowed_store','test_foreign_companion_never_heals_and_borrowed_store_survives'}
for name,node in of.items():
    if name not in changed:assert ast.dump(node,include_attributes=False)==ast.dump(nf[name],include_attributes=False),name
def assertions(tree):return Counter(ast.dump(n,include_attributes=False) for n in ast.walk(tree) if isinstance(n,ast.Assert))
def raises(tree):return Counter(ast.dump(n,include_attributes=False) for n in ast.walk(tree) if isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute) and ast.unparse(n.func)=='pytest.raises')
assert not assertions(old)-assertions(new)
assert raises(old)==raises(new)
assert [n for n in of if n.startswith('test_')]==[n for n in nf if n.startswith('test_')]
for n in ast.walk(new):
    if isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute) and n.func.attr=='parametrize':assert 'request' not in n.args[0].value.split(',')
result=subprocess.run(['git','diff','--no-index','--numstat','--',str(original),str(p)],capture_output=True);assert result.returncode==1
a,d=map(int,result.stdout.decode().split('\t')[:2])
sourcepaths=['src/trader/sys/service/admin_composition.py','src/trader/sys/service/safety_runtime.py','src/trader/sys/service/safety_boot.py','src/trader/execution/ejournal.py','src/trader/admin/audit/replay.py','src/trader/sys/service/admin_reads.py','src/trader/sys/service/server.py']
sourcepins={r:hashlib.sha256(subprocess.check_output(['git','show','29c8b773b:'+r],cwd=root)).hexdigest() for r in sourcepaths}
proof={'original_sha256':hashlib.sha256(oldraw).hexdigest(),'all_original_assert_AST_multiset_preserved':True,'original_assert_count':sum(assertions(old).values()),'candidate_assert_count':sum(assertions(new).values()),'ALL_original_pytest_raises_calls_types_regex_AST_exact':True,'ALL_other_original_named_function_AST_exact':True,'ALL_original_test_names_param_payloads_order_exact':True,'reserved_request':'PASS','changed_functions':sorted(changed),'new_helper':'prove_held_health_and_close actualfactory output/endpoint/closednoowner controls','expression_disposition':'Only original create(factory...) expressions inside2 raises blocks replaced by unchanged strictSafetyRuntime.open_existing(settings,store,directory). Same errorclasses/regexes retained. Unexpected successfulowner closes inoutsidefinally, so teardown cannot manufacture expected constructor refusal. Factory itself then positively checkedheld andclosed; noheal/originalbytes/borrowedStore assertionsretained andstrengthened.'}
(out/'AST-proof.json').write_text(json.dumps(proof,indent=2),encoding='utf-8')
(out/'candidate.patch').write_text(''.join(difflib.unified_diff(oldraw.decode('utf-8').splitlines(True),raw.decode('utf-8').splitlines(True),fromfile='a/'+rel,tofile='b/'+rel)),encoding='utf-8')
packet={'status':'CACHE_WHOLE_FIXTURE_STATIC_READY_NATIVE_UNRUN','claim':'PR48branch29c8b773b verified publishedorigin/claude/p6-attestd-runkinds ancestor beforecode; mainpointer Rootserialized','file':rel,'sha256':hashlib.sha256(raw).hexdigest(),'whole_lines':len(raw.splitlines()),'added':a,'deleted':d,'total_changed':a+d,'actual_current_source':'29c8b773b (productsame9eb, before-onlyfixture repair)','production_source_pins':sourcepins,'AST_proof':proof,'old_actual_evidence':'Root exactARM9eb high123-integrated-first-9eb278PASS8FAIL/log8195 retained; thisleaseONLY3 safetyfactory oldexpectations, other5E11R7owner. No RED erased/provisionalwholeGREEN.','selectors':[rel+'::test_actual_deferred_owner_live_read_and_endpoint_close_preserves_borrowed_store',rel+'::test_foreign_companion_never_heals_and_borrowed_store_survives[corrupt]',rel+'::test_foreign_companion_never_heals_and_borrowed_store_survives[alias]'],'cases':3,'old_new_oracle_map':[{'case':'initialmissingstate','old':'factory FileNotFoundError; emergencyinventoryempty','new':'UNCHANGED strictSafetyRuntime consumer FileNotFoundError; inventoryempty; actualfactory SAFETY_HELD/ownerNone/noauthority/noeffectports/Refusedlive.status +realendpointstartclose; inventory stillempty. Subsequentexplicitprovision/normalowner/read/endpointclose/borrowedStore originalassertionsallunchanged.'},{'case':'corrupthead','old':'factory SinkFailureError CONTROL_FALLBACK_UNAVAILABLE|JOURNAL_FILE_REFUSED; originalbytes/Storealive','new':'UNCHANGED strictconsumer SAMEexception/regex; SAMEoriginalbyteinventory; actualfactoryheld/noowner/noLive/noeffectports/endpointcleanup; SAMEinventory+Storealive.'},{'case':'hardlinkalias','old':'actualhardlink/nlinkguardrefusal +noheal/borrowedStore','new':'SAMEactualhardlinkpayload/nativeguard viaUNCHANGEDstrictconsumer andSAMEexception/regex; newfactoryheld/close controls; allinodes/alias/bytes untouched.'}],'static':'Ruffcheck+format2 andstrictmypy1 GREEN onfullactual29c sourceprojection+soleWHOLEfixture; no imports/pytest/native/Docker.','native_plan':'Root runs ONLYthese3previousfailedcases afterindependentfixtureIR/exactsourcefreeze. H3new18+causal2/EJ/replay/defaultscopes alreadyPASS andnotreplayed absentchangedinputs. Wholegates/integratedreview/verifiedmerge remainrequired.','limits':'ExistingdeclaredDATA fixture/APIUID seam remains; no SO_PEERCRED/Root1001/HUMAN/LIVE/paid proof inferred. No productionalgorithm/Store/guard/budget/skip/xfail change. LOGOUTaudit paused separately.'}
(out/'SOURCE_READY.json').write_text(json.dumps(packet,indent=2),encoding='utf-8')
(out/'FREEZE.json').write_text(json.dumps({n:hashlib.sha256((out/n).read_bytes()).hexdigest() for n in ['SOURCE_READY.json','AST-proof.json','candidate.patch','ruff.json','mypy.json','mypy.log']},indent=2),encoding='utf-8')
print(json.dumps({'READY':hashlib.sha256((out/'SOURCE_READY.json').read_bytes()).hexdigest(),'file':hashlib.sha256(raw).hexdigest(),'numstat':a+d,'old_asserts':proof['original_assert_count'],'new_asserts':proof['candidate_assert_count'],'FREEZE':hashlib.sha256((out/'FREEZE.json').read_bytes()).hexdigest()}))
