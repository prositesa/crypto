from pathlib import Path
import ast
import hashlib
import json

root=Path('C:/Users/NSDAA/CRYPTO')
cache=root/'.cache/p6-full-closure'
original=cache/'frozen_router_status_current_policy_capture.py'
out=cache/'p6-current-safety-owner-integration-20261104/frozen_current_safety_router.py'
raw=original.read_bytes()
text=raw.decode('utf-8')
before="assert selectors == ['tests/unit/service/test_brain_status_current.py']"
after="assert selectors == ['tests/unit/service/test_current_safety_owner_integration.py', 'tests/unit/service/test_brain_status_listener.py::test_real_production_factory_same_owner_order_and_all_owners_released_even_on_swap']"
assert text.count(before)==1 and not out.exists()
out.write_text(text.replace(before,after,1),encoding='utf-8',newline='\n')
old_ast=ast.parse(text)
new_ast=ast.parse(out.read_text(encoding='utf-8'))
for tree in (old_ast,new_ast):
    tree.body=[node for node in tree.body if not (isinstance(node,ast.Assert) and isinstance(node.test,ast.Compare) and isinstance(node.test.left,ast.Name) and node.test.left.id=='selectors')]
assert ast.dump(old_ast)==ast.dump(new_ast)
proof={'state':'OBSERVER_POLICY_MISMATCH_REPAIRED_NO_PRODUCT_CHANGE','previous_actual_native':'First4PASS rawb4829f37, strictnative GREEN butcapturewrapper expected2262/fulltree whereasofficialSECRET_NAMES excludesonlydeploy/router/bootstrap.toml; no packcaptured/qualifiedfalse','repair':'Reuse existing pinned officialrouterpolicycaptureobserver; ONLYliteralcurrentselectors changed, restASTexact. OfficialCLI/gate/tests/roles/budgets/results unchanged. excludedbodyneveropenedbyobserver. Fullimage/bootstrapacceptance remainsfalse.','old_wrapper_sha256':hashlib.sha256(raw).hexdigest(),'new_wrapper_sha256':hashlib.sha256(out.read_bytes()).hexdigest(),'retry_scope':'Onlyprevious4unqualifiedexecutionidentitycases, newlabel; real2261memberpacketmustmatchALLexpectedprojectedhashes/job/cleanup/source/image before boundedclaim','phase_closed':False}
(out.parent/'CURRENT-POLICY-OBSERVER-PROOF.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
print(json.dumps(proof))
