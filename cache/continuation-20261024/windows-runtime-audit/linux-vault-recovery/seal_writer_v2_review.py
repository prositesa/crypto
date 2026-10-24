"""Independent exact v2 repair delta review; no product imports or execution."""
from pathlib import Path
import ast
import copy
import hashlib
import json

BASE=Path(__file__).resolve().parent
V1=BASE/'transaction-owner-candidate'
V2=BASE/'transaction-owner-candidate-v2'
sha=lambda raw:hashlib.sha256(raw).hexdigest()
ready=V2/'proof/source-ready.json'
assert sha(ready.read_bytes())=='e4567a8e891632722228958eb5ece5255fa0b7b8e2d87c454c79f9bebd9a454b'
j=json.loads(ready.read_text(encoding='utf-8'))
pins={}
for item in j['files']:
    rel=item['path']
    assert sha((V1/rel).read_bytes())==item['v1_sha256']
    assert sha((V2/'source'/rel).read_bytes())==item['sha256']
    pins[rel]=item['sha256']
dump=lambda n:ast.dump(n,include_attributes=False)
def definitions(tree):
    result={}
    for node in tree.body:
        if isinstance(node,ast.FunctionDef):result[node.name]=node
        elif isinstance(node,ast.ClassDef):
            result[node.name]=node
            for n in node.body:
                if isinstance(n,ast.FunctionDef):result[node.name+'.'+n.name]=n
    return result
old=ast.parse((V1/'src/trader/admin/vault/filevault.py').read_text(encoding='utf-8'))
new=ast.parse((V2/'source/src/trader/admin/vault/filevault.py').read_text(encoding='utf-8'))
od=definitions(old)
nd=definitions(new)
changed=sorted(name for name in od if name!='FileVault' and dump(od[name])!=dump(nd[name]))
added=sorted(set(nd)-set(od))
expected_changed=['FileVault.__init__','FileVault.create','FileVault.delete','FileVault.exists','FileVault.fetch','FileVault.names','FileVault.open','FileVault.store','FileVault.target_name','_closed_read','_perform_owner','_prepare_update','_raise_owner']
assert changed==expected_changed,changed
assert added==['_closed_target_name','_validate_public_name','_validate_rotation_candidate','_validated_query']
restored=copy.deepcopy(new)
restored.body=[n for n in restored.body if not(isinstance(n,ast.FunctionDef) and n.name in added)]
for i,n in enumerate(restored.body):
    if isinstance(n,ast.FunctionDef) and n.name in changed:restored.body[i]=copy.deepcopy(od[n.name])
    elif isinstance(n,ast.ClassDef) and n.name=='FileVault':
        for m,method in enumerate(n.body):
            if isinstance(method,ast.FunctionDef) and 'FileVault.'+method.name in changed:n.body[m]=copy.deepcopy(od['FileVault.'+method.name])
assert dump(old)==dump(restored)
original=Path('C:/Users/NSDAA/CRYPTO/.cache/si-impl/SI3/candidate/tree/src/trader_safebox/vault/filevault.py')
originald=definitions(ast.parse(original.read_text(encoding='utf-8')))
original32=json.loads((V1/'proof/source-ready.json').read_text(encoding='utf-8'))['retained32']['original32_names']
assert len(original32)==32
for name in original32:assert dump(originald[name])==dump(nd[name]),name
tests=[]
for rel in ['tests/unit/vault/test_file_vault_io.py','tests/unit/vault/test_vault_states.py']:
    ot=ast.parse((V1/rel).read_text(encoding='utf-8'))
    nt=ast.parse((V2/'source'/rel).read_text(encoding='utf-8'))
    olddefs=definitions(ot)
    newdefs=definitions(nt)
    fixture='world' if rel.endswith('test_file_vault_io.py') else 'state_world'
    for name in olddefs:
        if name!=fixture:assert dump(olddefs[name])==dump(newdefs[name]),(rel,name)
    f=newdefs[fixture]
    calls=[ast.unparse(n.func) for n in ast.walk(f) if isinstance(n,ast.Call)]
    assert calls.count('directory.chmod')==1
    assert 'base.chmod' not in calls
    assert '/vault-test' not in ast.unparse(f)
    tests.append({'path':rel,'old_functions_except_fixture_AST_exact':True,'changed_fixture':fixture,'new_definitions':sorted(set(newdefs)-set(olddefs))})
errors=V2/'source/src/trader/admin/vault/errors.py'
assert errors.read_bytes()==(V1/'src/trader/admin/vault/errors.py').read_bytes()
receipt={
 'status':'BOUNDED_INDEPENDENT_V2_SOURCE_REVIEW_CLOSED_3_FINDINGS_SOURCE_FIXED_NATIVE_PENDING',
 'reviewer':'/root/kr4_review','author':'/root/handoff_audit','source_ready':{'path':str(ready),'sha256':sha(ready.read_bytes())},'files_before_after':pins,'issues':[],
 'preserved_v1_reviews':{'two_findings':'d9227ba5f553d2dd527a7574fe6792f5fc00eef7c4e08ed5411269ae8dd68443','noop_supplement':'837e6ca14289ef3d15e271acf15f82c9c6b3bc99a1f7fa4716e27b62e0feeac4'},
 'closures':[
 {'finding':'L6-WRITER-REVIEW-01','source_result':'CLOSED','evidence':'Rotation calls _validate_rotation_candidate on exact sealed bytes before returning to _publish. It opens with target-only tuple/configurednamespace, checks planned generation and actual selected AEAD holder identities, then checks entry decryptability and wipes each temporary opened Secret. No separate library/format reimplementation.',
  'authored_controls':'2 distinct wrong-key/corrupt substituted complete candidates; real _publish is replaced by pytest.fail witness, one actualsealer call and unchanged primary/backups/value asserted. Unexecuted; not donated native proof.'},
 {'finding':'L6-WRITER-REVIEW-02','source_result':'CLOSED','evidence':'Write names validated inside _run_owner/_perform_owner; read names/prefixes inside _closed_read; target_name uses closed helper. InvalidName fixed originalclass/text rebuilt outside clearingboundary. __init__ clears self onfailure, create/open catch ctor failure, delete allrawargs, then outwardfixedraise after handler.',
  'authored_controls':'6 publicname/prefix/target routes +3 ctor/create/open controls inspect actual source-owned frames, types and capture_locals canaries, preserve callerSecret and unchanged primary. Unexecuted.'},
 {'finding':'L6-WRITER-REVIEW-03','source_result':'CLOSED','evidence':'Absent delete detection now precedes _next_generation. Actual mutations still allocate/bound generation before nonce/publication; unrelated rollback/fence clauses unchanged.',
  'authored_controls':'Complete native-sealer MAX-generation validemptyprimary, absentdeleteFalse, generation/ciphertext/backups unchanged, nonce forbidden. Unexecuted.'},
 ],
 'source_AST_delta':{'exact_changed13':changed,'new_helpers4':added,'all_other_module_AST_exact_after_declared_reversal':True,'original32_kernels_AST_exact':True,'errors86_byte_exact':True},
 'test_AST_delta':tests,
 'fixture_qualification':'Only world/state_world switch from /vault-test to official pytest tmp_path. Assert uid1000 and currentbase0700; only their new own child chmod0700. No ancestor chmod, sourcepermission relaxation, custom gate or hostconfiguration. Original strict ancestor checks remain byte/AST exact. Actual official /scratch provisioning is ROOT-bound native prerequisite, not simulated by reviewer.',
 'unchanged_bounded_reviews_reused':'Authgeneration/restore/backup11bound/heldFD+parent+lockidentity/one5sdeadline/outcome/onceclose source findings remain closed from v1 exact unchanged functions; no fresh broad campaign.',
 'acceptance':'Sourceonly. ActualWT mypy/newnative/correctness/callcanary/real5s/twoforkwriters/SIGKILL/CLI/protection/readiness/fullL6/L7/ARM/SI9 remain pending; no old1429 replay or wholemigrationclaim.',
 'actions':{'source_edits_Git_docs_imports_tests_native_mutants':0},
 'exact_NEXT':'ROOT coherent apply/checkpoint, actualWT scopedmypy and necessary focusednative once; preserve any realfailure and originalv1 reviews. Metadata supportedASTseam separately claimed/source release pending.'}
for rel,pin in pins.items():assert sha((V2/'source'/rel).read_bytes())==pin
out=V2/'proof/kr4-independent-review.json'
assert not out.exists()
out.write_text(json.dumps(receipt,indent=2,sort_keys=True)+'\n',encoding='utf-8')
print(json.dumps({'path':str(out),'sha256':sha(out.read_bytes()),'issues':0,'source_findings_fixed':3,'original32exact':True}))
