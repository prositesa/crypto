"""Independent metadata delta review and supported seam proposal; no source imports."""
from pathlib import Path
import ast
import copy
import hashlib
import json
import tomllib

ROOT=Path('C:/Users/NSDAA/CRYPTO')
BASE=Path(__file__).resolve().parents[1]
sha=lambda raw:hashlib.sha256(raw).hexdigest()
ready=BASE/'proof/source-ready.json'
assert sha(ready.read_bytes())=='b2f21df819afa94ab77bdac8f1ae79de915f6dce8aefd38d8de3253edf65fa69'
j=json.loads(ready.read_text(encoding='utf-8'))
trees={}
for rel,pin in j['files'].items():
    assert sha((BASE/'source'/rel).read_bytes())==pin['sha256']
    assert sha((BASE/'before'/rel).read_bytes())==j['preimages'][rel]
    if rel.endswith('.py'):
        trees[rel]=(ast.parse((BASE/'before'/rel).read_text(encoding='utf-8')),ast.parse((BASE/'source'/rel).read_text(encoding='utf-8')))
dump=lambda n:ast.dump(n,include_attributes=False)
scope_rel='tests/architecture/rules/scope.py'
oldscope,newscope=trees[scope_rel]
newscope=copy.deepcopy(newscope)
row_node=next(n for n in newscope.body if isinstance(n,ast.AnnAssign) and isinstance(n.target,ast.Name) and n.target.id=='LINUX_PORT_GRANTS')
row=tuple(ast.literal_eval(a) for a in row_node.value.elts[0].args)
expected=('src/trader/admin/vault/fileformat.py','SCOPE-CRED','imports cryptography',"readme-answers 2026-10-15 'Windows dropped' and 'Linux port approvals'; RULES-PRECEDENCE M\u00a756 amendment; ARCHITECTURE AR-P-02",'AES-256-GCM sealing of the encrypted local vault')
assert row==expected
assert len(row_node.value.elts)==1
newscope.body.remove(row_node)
assert dump(oldscope)==dump(newscope)
unit_rel='tests/unit/boundary/test_scope_rule.py'
oldunit,newunit=trees[unit_rel]
newunit=copy.deepcopy(newunit)
new_unit=[n.name for n in newunit.body if isinstance(n,ast.FunctionDef) and n.name not in {x.name for x in oldunit.body if isinstance(x,ast.FunctionDef)}]
newunit.body=[n for n in newunit.body if not(isinstance(n,ast.FunctionDef) and n.name in new_unit)]
for n in newunit.body:
    if isinstance(n,ast.ImportFrom):n.names=[a for a in n.names if a.name!='LINUX_PORT_GRANTS']
assert dump(oldunit)==dump(newunit)
trip_rel='tests/architecture/test_tripwires.py'
oldtrip,newtrip=trees[trip_rel]
newtrip=copy.deepcopy(newtrip)
old_defs={n.name:n for n in oldtrip.body if isinstance(n,ast.FunctionDef)}
new_arch=[n.name for n in newtrip.body if isinstance(n,ast.FunctionDef) and n.name not in old_defs]
newtrip.body=[n for n in newtrip.body if not(isinstance(n,ast.FunctionDef) and n.name in new_arch) and not(isinstance(n,ast.AugAssign) and isinstance(n.value,ast.Name) and n.value.id=='LINUX_PORT_GRANTS')]
for index,n in enumerate(newtrip.body):
    if isinstance(n,ast.ImportFrom):n.names=[a for a in n.names if a.name!='LINUX_PORT_GRANTS']
    if isinstance(n,ast.FunctionDef) and n.name=='test_no_phase_3_grant_names_a_trade_credential_process_later_or_stream_finding':
        old=old_defs[n.name]
        assert len(n.body)==len(old.body)==2
        call=n.body[1].test.left
        assert isinstance(call,ast.Call)
        assert ast.unparse(call.args[0])=='PHASE_2_GRANTS + LINUX_PORT_GRANTS'
        assert ast.unparse(call.args[1])=='PHASE_3_GRANTS'
        newtrip.body[index]=copy.deepcopy(old)
assert dump(oldtrip)==dump(newtrip)

old_toml=tomllib.loads((BASE/'before/pyproject.toml').read_text(encoding='utf-8'))
new_toml=tomllib.loads((BASE/'source/pyproject.toml').read_text(encoding='utf-8'))
prefixes=['cryptography.hazmat.primitives.ciphers','cryptography.hazmat.primitives.kdf']
def contract(data,key):return next(x for x in data['tool']['importlinter']['contracts'] if x['id']==key)
native_id='AR-B-01-VAULT'
oc=contract(old_toml,native_id)
nc=contract(new_toml,native_id)
assert nc['forbidden_modules']==oc['forbidden_modules']+prefixes
nc['forbidden_modules']=oc['forbidden_modules']
assert old_toml==new_toml
forbidden=ROOT/'.venv/Lib/site-packages/importlinter/contracts/forbidden.py'
use_cases=ROOT/'.venv/Lib/site-packages/importlinter/application/use_cases.py'
contract_api=ROOT/'.venv/Lib/site-packages/importlinter/domain/contract.py'
forbidden_tree=ast.parse(forbidden.read_text(encoding='utf-8'))
reject=next(n for n in ast.walk(forbidden_tree) if isinstance(n,ast.FunctionDef) and n.name=='_check_external_forbidden_modules')
reject_source=ast.get_source_segment(forbidden.read_text(encoding='utf-8'),reject)
assert 'subpackages of external packages are not valid.' in reject_source
external_roots=old_toml['tool']['importlinter']['root_packages']
assert not any(p=='cryptography' or p.startswith('cryptography.') for p in external_roots)
sb=contract(old_toml,'AR-SB-03')
assert 'trader.adapters.binance' in sb['source_modules']
assert 'trader.adapters.base' not in sb['source_modules']
assert 'trader.adapters.base.transport' not in sb['source_modules']
assert 'cryptography' in sb['forbidden_modules']
assert sb['allow_indirect_imports'] is True
receipt={
 'status':'INDEPENDENT_METADATA_SOURCE_REVIEW_CHANGES_REQUESTED_NATIVE_TOOL_BLOCKER_AND_MASKED_FIXTURE',
 'reviewer':'/root/kr4_review','source_ready':{'path':str(ready),'sha256':sha(ready.read_bytes())},'files_before_after':j['files'],
 'source_bound_proofs':{'literal_grant_exact_one':row,'raw_scope_whole_module_except_added_row_AST_exact':True,'all_old_PHASE_tables_and_raw_scanners_apply_unused_identity_AST_exact':True,'all_original_unit_scope_AST_exact_except_newimport_new7defs':True,'tripwires_all_original_AST_except_one_declared_Phase3_earlieridentity_argument_doc_exact':True,'tripwires_Phase3_subject_unchanged':True,'TOML_semantic_delta_only_two_prefix_additions':True,'new_architecture_functions':new_arch,'new_unit_definitions':new_unit},
 'tool_primary_evidence':{'forbidden.py':{'path':str(forbidden),'sha256':sha(forbidden.read_bytes()),'function_line':reject.lineno,'end_line':reject.end_lineno,'exact_function_source':reject_source},'custom_plugin_registration':{'path':str(use_cases),'sha256':sha(use_cases.read_bytes()),'supported_syntax':'contract_types = ["name: tests.architecture.rules.module.ContractSubclass"]','relevant_lines':[359,397]},'Contract_API':{'path':str(contract_api),'sha256':sha(contract_api.read_bytes()),'interface':'Contract.check(graph,verbose)->ContractCheck; render_broken_contract(check); ContractCheck(kept,metadata,warnings,ignored_import_count)'},'configured_roots':external_roots},
 'findings':[
 {'id':'L6-METADATA-REVIEW-01','priority':'P1','path':'pyproject.toml','line':386,'issue':'Built-in forbidden rejects the two external cryptography subpackage names as invalid configuration before a valid KEPT/BROKEN result.','cause':'Installed _check_external_forbidden_modules explicitly rejects root_package_name != name for external names; cryptography is not a project root.','required':'Use a supported exact-prefix AST custom contract, preserving existing native Win32 contract/controls; do not replace with a broad rootcrypto ban or an ignore exception.'},
 {'id':'L6-METADATA-REVIEW-02','priority':'P2','path':'tests/architecture/rules/contracts.py','line':211,'issue':'The expanded AR-B-01-VAULT fixture combines Win32/AEAD/HKDF in binance/leak.py, which also violates existing AR-SB-03; its native oracle requires exactly one contract broken. Simultaneous imports additionally mask missing individual crypto prefix enforcement.','cause':'AR-SB-03 already forbids rootcryptography for trader.adapters.binance; generic fixture test155–163 requires broken()=={spec.name}.','required':'Keep original Win32 fixture exact. Add independently named AEAD/HKDF negatives in existing legacybase area excluded by AR-SB-03 and separate nearprefix/allowedadmin controls; no new exemption.'},
 ],
 'no_other_grant_scanner_findings':True,'actions':{'source_edits_imports_tests_native_mutants_Git':0},
 'exact_NEXT':'ROOT reviews supported seam proposal, publishes/syncs exact additional claims before coding. Frozen b2f metadata kept unchanged; no failed tool configuration or multi-contract fixture can count as financial/architecture kill.'}
out=BASE/'proof/kr4-independent-review.json'
assert not out.exists()
out.write_text(json.dumps(receipt,indent=2,sort_keys=True)+'\n',encoding='utf-8')
print(json.dumps({'review':str(out),'sha256':sha(out.read_bytes()),'findings':2}))

proposal={
 'status':'CACHE_ONLY_SUPPORTED_MINIMAL_SEAM_PROPOSAL_ROOT_CLAIM_REQUIRED_NO_IMPLEMENTATION',
 'review_sha256':sha(out.read_bytes()),
 'decision_recommended':'Retain existing AR-B-01-VAULT built-in Windows contract, all IDs/options/guidance/indirect semantics and oldWin32 fixture EXACT. Append one separately named Linux primitive-import contract, rather than replacing or bypassing native ForbiddenContract.',
 'proposed_contract':{'id':'AR-B-01-VAULT-PRIMITIVES','type':'vault_primitive_imports','plugin':'vault_primitive_imports: tests.architecture.rules.vault_crypto.VaultPrimitiveImportContract','source_modules':'Same exact13 CORE_PACKAGES minus trader.admin; include each package __init__ and descendants. No root wildcard/optional missing sources.','forbidden_import_prefixes':prefixes,'matching':'Imported module equals prefix or starts prefix+dot; bare nearprefix strings never match. Import and ImportFrom members (module+member) including aliases are checked syntactically at any AST depth. No indirect-import or runtime-import claim; existing raw scope/othercontracts remain active.','invalid_config':'Reject missing/empty/malformed source scopes or prefix list; syntax/read/patherrors failclosed, never KEPT. No ignore_imports/skip/placeholder.'},
 'paths_existing5_still_owned':['pyproject.toml','tests/architecture/rules/contracts.py','tests/architecture/rules/scope.py','tests/architecture/test_tripwires.py','tests/unit/boundary/test_scope_rule.py'],
 'additional_exact_claims_needed':[
 {'path':'tests/architecture/rules/vault_crypto.py','action':'NEW','purpose':'Small pure-stdlib AST checker + supported importlinter Contract subclass/ContractCheck/render. No product imports, no own crypto, no native ForbiddenContract override; ruledata remains TOML+independent literalpins.'},
 {'path':'tests/architecture/rules/linter.py','action':'CHANGE','purpose':'Load test-only plugin in actualreal/fixture CLI child while preserving fixture/src FIRST. Append PROJECT_ROOT, never PROJECT_ROOT/src, only for testplugin modules; existing fixture mirror regularizes every configured root so no editable source fallback. Bind pluginorigin to actualtestsrules and producerorigin to fixture/src with explicit source-only/nativecontrols.'},
 {'path':'tests/architecture/test_import_contracts.py','action':'CHANGE','purpose':'Append independent oldWin32+AEAD+HKDF controls and nearprefix/allowedadmin/legacyasym/control plus exactprefix/source/registration pins. Existing ordinary exact-contract fixture oracles remain unchanged.'},
 ],
 'framework_API_supported_by_pinned_source':receipt['tool_primary_evidence'],
 'scope_module_metadata_reuse':'Keep exact one-row LINUX_PORT_GRANTS and all new copiedrow/raw/otherrestricted controls unchanged. Revert only unsupported native forbidden prefix additions and combined ARB01 fixture; append actual newcontract/mirror/plugin entries transparently.',
 'minimum_native_controls_after_coherent_checkpoint':[
 'Unchanged original Win32 fixture [AR-B-01-VAULT] produces only that native contract BROKEN.',
 'AEAD-only import from cryptography...ciphers.aead in trader/adapters/base/transport/leak.py produces only newcontract BROKEN; allother contracts KEPT.',
 'HKDF-only import cryptography...kdf.hkdf same legacybase path produces only newcontract BROKEN; separate actual assertion.',
 'ciphers_extra and kdf_extra nearprefix imports in legacybase produce newcontract KEPT, distinguishing prefix+dot from substring; no product permission inferred.',
 'Actual admin/fileformat allowed while existing legacyasymmetric readsigner remains allowed by unchanged native lists.',
 'Real-tree and emptyfixture native plugin loaded from pinned testmodule; fixture regular roots originate fixture/src, all configuredroots represented; native nonzero graph counts retained.',
 'Missing or malformed configured scope refuses; explicit ImportFrom parent+member and aliased spelling checks do not miss nativeprefix imports. No suppressing parse/import/setup errors into KEPT.',
 ],
 'tests_and_execution':0,'no_old_proof_replay':'Reuse frozen metadata AST proofs; no candidate1429/native/fullgate repeat here.',
 'exact_NEXT':'ROOT chooses/proclaims additional3paths and contractID, commits+syncs claims, then release code. Current original5 and unsupported b2f remain frozen as RED-by-source proposal, not runtime result.'}
pp=BASE/'proof/kr4-supported-seam-proposal.json'
assert not pp.exists()
pp.write_text(json.dumps(proposal,indent=2,sort_keys=True)+'\n',encoding='utf-8')
print(json.dumps({'proposal':str(pp),'sha256':sha(pp.read_bytes()),'additional_paths':3}))
