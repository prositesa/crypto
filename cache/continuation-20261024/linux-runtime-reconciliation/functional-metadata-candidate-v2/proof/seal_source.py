import ast
import copy
import difflib
import hashlib
import json
import tomllib
from pathlib import Path
root=Path('C:/Users/NSDAA/CRYPTO')
b=root/'.cache/continuation-20261024/linux-runtime-reconciliation/functional-metadata-candidate-v2'
v1=b.parent/'functional-metadata-candidate'
source=b/'source'
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def tree(p): return ast.parse(p.read_text(encoding='utf-8'))
def dump(n): return ast.dump(n,include_attributes=False)
pre=json.loads((b/'proof/preimages.json').read_text(encoding='utf-8'))
paths=[r['path'] for r in pre]
assert len(paths)==8 and len(set(paths))==8
assert sha(v1/'proof/source-ready.json')=='b2f21df819afa94ab77bdac8f1ae79de915f6dce8aefd38d8de3253edf65fa69'
for name in ('tests/architecture/rules/scope.py','tests/architecture/test_tripwires.py','tests/unit/boundary/test_scope_rule.py'):
    assert (source/name).read_bytes()==(v1/'source'/name).read_bytes()
old=tomllib.loads((b/'before/pyproject.toml').read_text(encoding='utf-8'))
new=tomllib.loads((source/'pyproject.toml').read_text(encoding='utf-8'))
normalized=copy.deepcopy(new)
cfg=normalized['tool']['importlinter']
assert cfg.pop('contract_types')==['vault_primitive_imports: tests.architecture.rules.vault_crypto.VaultPrimitiveImportContract']
assert len(cfg['contracts'])==23 and len(old['tool']['importlinter']['contracts'])==22
new_row=cfg['contracts'].pop()
assert new_row['id']=='AR-B-01-VAULT-PRIMITIVES'
assert len(new_row['source_modules'])==13
assert set(new_row['forbidden_modules'])=={'cryptography.hazmat.primitives.ciphers','cryptography.hazmat.primitives.kdf'}
assert old==normalized
path='tests/architecture/rules/contracts.py'
a=tree(b/'before'/path); z=tree(source/path)
node=next(n for n in z.body if isinstance(n,ast.AnnAssign) and isinstance(n.target,ast.Name) and n.target.id=='CONTRACTS')
assert isinstance(node.value,ast.Tuple)
row=node.value.elts.pop()
assert isinstance(row,ast.Call) and next(ast.literal_eval(k.value) for k in row.keywords if k.arg=='contract_id')=='AR-B-01-VAULT-PRIMITIVES'
assert dump(a)==dump(z)
path='tests/architecture/test_import_contracts.py'
a=tree(b/'before'/path); z=tree(source/path)
old_defs={n.name:dump(n) for n in a.body if isinstance(n,(ast.FunctionDef,ast.ClassDef))}
new_defs={n.name:dump(n) for n in z.body if isinstance(n,(ast.FunctionDef,ast.ClassDef))}
assert all(new_defs[n]==v for n,v in old_defs.items())
new_tests=[]
for n in z.body:
    if not isinstance(n,ast.FunctionDef) or not n.name.startswith('test_') or n.name in old_defs: continue
    count=1
    for dec in n.decorator_list:
        if isinstance(dec,ast.Call) and isinstance(dec.func,ast.Attribute) and dec.func.attr=='parametrize':
            count*=len(ast.literal_eval(dec.args[1]))
    new_tests.append({'node':path+'::'+n.name,'expected_source_cases':count})
assert len(new_tests)==15
# Driver is parsed as source, never run; its origin checks precede the actual normal CLI invocation.
linter=tree(source/'tests/architecture/rules/linter.py')
driver=ast.literal_eval(next(n.value for n in linter.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='_DRIVER' for t in n.targets)))
driver_tree=ast.parse(driver)
assert 'IMPORT_LINTER_ORIGINS ' in driver and 'IMPORT_LINTER_SOURCES ' in driver
assert driver.index('fixture package origin mismatch')<driver.index('from importlinter.cli import lint_imports')
assert 'lint_imports(no_cache=True, no_logo=True)' in driver
assert not any(isinstance(n,ast.ImportFrom) and (n.module or '').startswith(('trader.','trader_domain','trader_safebox')) for n in ast.walk(driver_tree))
initial=json.loads((b/'proof/static-initial.json').read_text(encoding='utf-8'))
r2=json.loads((b/'proof/static-r2.json').read_text(encoding='utf-8'))
r3=json.loads((b/'proof/static-r3.json').read_text(encoding='utf-8'))
static={r['path']:r for r in initial}
static.update({r['path']:r for r in r2 if r['ruff']==0})
static[r3['path']]=r3
assert len(static)==7
for name,r in static.items():
    assert r['ruff']==r['format']==0
    assert sha(source/name)==r['sha256']
rows=[]
patch=[]
wt=Path('C:/Users/NSDAA/.codex/worktrees/linux-runtime-reconciliation/CRYPTO')
for row in pre:
    name=row['path']; p=source/name
    assert p.is_file()
    before=b/'before'/name
    if row['before_sha256'] is not None: assert sha(before)==row['before_sha256']
    actual=wt/name
    actual_pin=sha(actual) if actual.exists() else None
    rows.append({'path':name,'sha256':sha(p),'bytes':p.stat().st_size,'preimage_sha256':row['before_sha256'],'actual_WT_before_sha256':actual_pin,'actual_WT_matches_preimage':actual_pin==row['before_sha256']})
    before_text=before.read_text(encoding='utf-8') if before.exists() else ''
    patch.extend(difflib.unified_diff(before_text.splitlines(keepends=True),p.read_text(encoding='utf-8').splitlines(keepends=True),fromfile='a/'+name,tofile='b/'+name))
(b/'proof/metadata-v2.patch').write_text(''.join(patch),encoding='utf-8')
proof={'all_original_TOML_exact_except_appended_contract_and_registration':True,'original_contracts_22_unchanged':True,'native_Win32_contract_and_fixture_exact':True,'contracts_module_AST_exact_after_removing_new23rdrow':True,'all_original_import_contract_test_definitions_AST_exact':True,'scope_grant_tripwire_boundary_three_bytes_exact_b2f':True,'driver_AST_parsed_not_run':True,'new_tests':new_tests,'expected_new_test_cases_from_literal_source':sum(r['expected_source_cases'] for r in new_tests),'actual_collected_or_run':0,'static_final':list(static.values())}
(b/'proof/AST-TOML-and-static.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
selection={'status':'PROPOSED_ONLY_NOT_EXECUTED','selectors':['tests/architecture/test_import_contracts.py','tests/architecture/test_tripwires.py::test_linux_port_grants_are_exactly_the_single_literal_file_vault_import','tests/architecture/test_tripwires.py::test_linux_port_grant_is_live_and_used_once_by_the_real_scope_tables','tests/unit/boundary/test_scope_rule.py::test_linux_port_table_has_only_its_literal_owned_crypto_row','tests/unit/boundary/test_scope_rule.py::test_a_second_linux_port_grant_cannot_pass_the_literal_pin','tests/unit/boundary/test_scope_rule.py::test_linux_port_grant_matches_the_original_raw_crypto_finding','tests/unit/boundary/test_scope_rule.py::test_linux_port_grant_does_not_authorize_crypto_in_another_file','tests/unit/boundary/test_scope_rule.py::test_linux_port_crypto_grant_does_not_hide_other_restricted_imports','tests/unit/boundary/test_scope_rule.py::test_linux_port_identity_does_not_forgive_a_new_equal_restricted_row'],'reason':'New plugin registration affects every native import-linter fixture and real-tree invocation, so the existing contract module is directly affected. Separate unchanged raw-scope controls prove only the one authorized grant is used. No product or old vault financial replay.'}
(b/'proof/native-selection-proposed.json').write_text(json.dumps(selection,indent=2)+'\n',encoding='utf-8')
receipt={'status':'FROZEN_METADATA_V2_EIGHT_CACHE_CANDIDATES_PEER_NATIVE_PENDING','source_root':str(source),'source_release':'Existing completed syncwatch rounds1532+1591 at canonical89fb5641; root evidence0975aa7b. Manual59479/72540 LOCK_BUSY remain so.','supersedes_only_for_proposed_adoption':{'b2f_source_ready_sha256':sha(v1/'proof/source-ready.json'),'approved_seam_sha256':'5eff685c7bf9f5402decc594477fc0968b23390741881ebee88c7057518d6ba8','original_held_source_preserved':True},'files':rows,'AST_TOML_proof_sha256':sha(b/'proof/AST-TOML-and-static.json'),'patch_sha256':sha(b/'proof/metadata-v2.patch'),'selection_sha256':sha(b/'proof/native-selection-proposed.json'),'static':'Ruff and format seven logical Python paths GREEN; original static findings retained, only changed2 then changed1 rechecked. Formatting AST-exact. TOML parsed with stdlib.','contract':'Separate supported import-linter Contract API implements direct AST imports at every depth with exact dot-prefix boundaries, UTF8 and full regular package traversal. Missing/invalid/read/parse/linked-path setup fails closed. Original22 native graph contracts and their options/fixtures/indirect behavior unchanged.','controls':'15 new ordinary test functions, literal expected cases in proof. Native AEAD/HKDF failures independent in the legacy base scope; old Win32 pair, near-prefix permits, owned-admin permits, legacy asymmetric signer permit, package initializer, aliases/from members/deferred depth, invalid/missing options and sources, malformed source, actual child plugin/producer/root origins, no source fallback. Source declarations only, no pass claim.','grant':'Exactly b2f one credential grant/identity literal remains, no additional row or scanner relaxation.','scope_limit':'Direct primitive import rule only; no dynamic-import or transitive-path claim. Existing native graph contracts remain responsible for their old scopes. No Windows removal/L6 writer/whole-gate acceptance is claimed by this metadata slice.','actions':{'product_imports':0,'pytest_native_mypy':0,'source_mirrors':0,'tracked_Git_docs':0},'next':'Independent peer source review; ROOT applies exact8, checks actualWT, checkpoints once, runs directly affected official native selection. No native execution authorized to this author.'}
out=b/'proof/source-ready.json'
out.write_text(json.dumps(receipt,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'path':str(out),'sha256':sha(out),'files':len(rows),'new_functions':len(new_tests),'new_source_expected_cases':proof['expected_new_test_cases_from_literal_source'],'actual_WT_preimages_all_match':all(r['actual_WT_matches_preimage'] for r in rows),'pins':rows},indent=2))

