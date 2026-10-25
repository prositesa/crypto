import ast
import hashlib
import json
from pathlib import Path
b=Path('C:/Users/NSDAA/CRYPTO/.cache/continuation-20261024/windows-runtime-audit/linux-vault-recovery/l6-integration-candidate')
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def dump(n): return ast.dump(n,include_attributes=False)
def tree(p): return ast.parse(p.read_text(encoding='utf-8'))
ready=b/'proof/source-ready.json'
assert sha(ready)=='3e8b714ea3dc8a429671b06b534285645683edfeec4dac5e57bdc792bf7964bf'
r=json.loads(ready.read_text(encoding='utf-8'))
lineage=[]
for row in r['files']:
    path=row['path']; before=b/'before'/path; after=b/'source'/path
    assert sha(before)==row['before_sha256']
    assert sha(after)==row['sha256']
    a=tree(before); z=tree(after)
    old={n.name:n for n in a.body if isinstance(n,(ast.FunctionDef,ast.ClassDef))}
    new={n.name:n for n in z.body if isinstance(n,(ast.FunctionDef,ast.ClassDef))}
    changed=sorted(n for n in old if n not in new or dump(old[n])!=dump(new[n]))
    if path.startswith('src/'):
        assert dump(ast.Module(body=a.body[1:],type_ignores=[]))==dump(ast.Module(body=z.body[1:],type_ignores=[]))
        assert changed==[]
    elif path.endswith('/test_vault_contract.py'): assert changed==['vault']
    elif path.endswith('/test_private_half.py'): assert changed==['pair']
    elif path.endswith('/test_static_rules.py'): assert changed==['test_every_module_names_its_owner_document_and_phase','test_only_the_dpapi_store_writes_files']
    else: assert changed==[]
    for name,node in old.items():
        if name.startswith('test_'):
            before_asserts=[dump(n) for n in ast.walk(node) if isinstance(n,ast.Assert)]
            after_asserts=[dump(n) for n in ast.walk(new[name]) if isinstance(n,ast.Assert)]
            assert all(n in after_asserts for n in before_asserts),(path,name)
    lineage.append({'path':path,'before_sha256':row['before_sha256'],'sha256':row['sha256'],'changed_existing_definitions':changed,'added_definitions':sorted(set(new)-set(old)),'original_assertion_nodes_retained':True})
static_tree=tree(b/'source/tests/unit/vault/test_static_rules.py')
funcs={n.name:n for n in static_tree.body if isinstance(n,ast.FunctionDef)}
bindings=funcs['_io_bindings']
assert any(isinstance(n,ast.For) and dump(n.iter)==dump(ast.parse('tree.body',mode='eval').body) for n in bindings.body)
locked=tree(b/'source/tests/unit/ctl/test_real_wiring.py')
state_tuple=next(n for n in locked.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='LOCKED_NATIVE_FILE_STATES' for t in n.targets)).value
assert isinstance(state_tuple,ast.Tuple)
assert [n.attr for n in state_tuple.elts]==['ABSENT','KEY_MISSING','KEY_MALFORMED','KEY_WRONG','FILE_CORRUPT','FORMAT_UNSUPPORTED','PERMISSIONS','STORAGE_UNAVAILABLE']
private=tree(b/'source/tests/unit/vault/test_private_half.py')
public_test=next(n for n in private.body if isinstance(n,ast.FunctionDef) and n.name=='test_native_file_public_paths_never_decrypt_the_private_entry')
assert 'owner.open_entry_record' in ast.unparse(public_test)
assert 'monkeypatch.setattr(owner' in ast.unparse(public_test)
assert 'decrypted.count(private_entry(LABEL)) == 0' in ast.unparse(public_test)
assert 'decrypted.count(private_entry(LABEL)) == 1' in ast.unparse(next(n for n in private.body if isinstance(n,ast.FunctionDef) and n.name=='test_native_file_private_operations_decrypt_exactly_once_as_a_positive_control'))
issues=[
 {'id':'L6-INT-01','priority':'medium','path':'tests/unit/vault/test_static_rules.py','function':'_io_bindings/linux_file_writes/test_linux_vault_does_not_read_environment_or_spawn_or_open_a_network','line':bindings.lineno,'cause':'The binding collector walks only tree.body while checks walk every nested AST call. A valid nested from-os-write alias is never resolved, so a second descriptor writer can pass both the new writer fence and original FILE_WRITE_CALLS. A nested os alias likewise escapes the qualified environment predicate.','concrete_source':'def leak(fd, data):\n    from os import write as spill\n    spill(fd, data)\n','expected':'The new source fence must report this non-filevault write.','smallest_repair':'Per-scope/all-depth conservative alias resolution with local-import and assignment negative controls, an ordinary read positive, and shadow qualification. No product changes or old assertion weakening.'},
 {'id':'L6-INT-02','priority':'low','path':'tests/unit/vault/test_static_rules.py','function':'test_every_module_names_its_owner_document_and_phase','line':funcs['test_every_module_names_its_owner_document_and_phase'].lineno,'cause':'For the eight migrated module names, the new branch asserts only Linux in the docstring then continues. A docstring literally Linux passes without any owner document/phase; retaining the old assertion syntax below does not preserve its semantic coverage for these modules.','smallest_repair':'For this precise migrated set require an actual owner-document marker plus the legitimate Linux/L6 marker, preserving Phase2 checks for every other module, and an independent missing-owner negative.'}
]
receipt={'status':'INDEPENDENT_L6_INTEGRATION8_SOURCE_REVIEW_CHANGES_REQUESTED','issues':issues,'source_ready':{'path':str(ready),'sha256':sha(ready)},'lineage':lineage,'positive_review':{'native_vault_contract':'Adds only genuine FileVault linux_file parameter; all original assertions/decorators remain. UID1000/private tmp_path and synthetic derived keys are explicit, with no donor state or ancestor permission relaxation. V4 named missing/wiped contract is a declared external dependency, not a bypass.','private_half':'Native FileVault consumer-held open_entry_record alias is explicitly checked against original then intercepted. Seven ordinary operations assert zero private decrypts; verify and signer assert exactly one, with metadata decrypt positive controls. Original Windows test bodies remain exact and their existing skip moves to old pair fixture only.','locked':'Exactly eight actual native closed states are constructed through source file/key/permission/IO conditions, then status and allows_signing are asserted before real KeyManager/BinanceWiring. Three-host recording loopback asserts no requests; no fake health verdict/Vault wrapper.','RSA':'Native FileVault stores actual RSA2048 PKCS8 larger than old960 threshold, verifies exact stored bytes and independent signature, checks ciphertext absence and final deletion; legacy cases remain.','canary':'Actual FIFO production composition shares the Masker, genuine native KeyManager with public RFC input, success/write-EIO paths, observable mask positive control and independent output/log/stray-stream fragment checks; no actual credentials.','crypto_and_export':'AEAD/KDF dotted boundaries/near-prefix are independent; owner render_text count is exact; original no-print/no-private-export assertions retained. No new grant, runtime limit, producer behavior or dependency change.','documentation':'Only two module docstrings change in producers; all executable AST nodes exact. Private-half claims apply to named ordinary operations; bulk rotation remains separately covered by owner proofs.'},'source_expected_not_runtime':'The proposed native selectors are not executed or collected by this peer. No claim of source-independent functional acceptance, fullL6/L7, strict gate or ARM completion.','actions':{'product_imports_tests_mypy_native':0,'tracked_edits_Git_docs':0,'credential_reads':0},'next':'Author produces separate narrowly repaired static-test V2; preserve this3e8 source/receipt and every other7 file pin. ROOT independently reviews/applies/checkpoints and runs only directly affected native checks.'}
out=b/'proof/kr4-independent-review.json'
out.write_text(json.dumps(receipt,indent=2,ensure_ascii=True)+'\n',encoding='utf-8')
print(json.dumps({'path':str(out),'sha256':sha(out),'issues':len(issues),'pins':len(lineage)},indent=2))
