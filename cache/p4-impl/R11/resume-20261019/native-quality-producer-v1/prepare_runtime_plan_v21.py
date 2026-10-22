"""Finite future runtime scope only; does not start Docker or import product code."""
import ast
import hashlib
import json
from pathlib import Path

ROOT = Path('C:/Users/NSDAA/CRYPTO')
HERE = Path(__file__).resolve().parent
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
bundle = HERE/'candidate-bundle-source20-test21-pinned.json'
assert sha(bundle) == 'e7f0bccfadb5d3c4c96b84e6aeff315600e20afb0e9be9c66fcf686bee4eed6a'
affected = {}
reasons = {
    'tests/unit/marketdata/test_quality_publication.py':'Legacy quality DTO/copy graph compatibility; original functions retained beside new structural time variant.',
    'tests/unit/marketdata/test_publisher.py':'Original legacy producer/reset/forget math/counters/hysteresis compatibility beside the new transient candidate field.',
    'tests/unit/risk/test_market_source.py':'Original market same-root CAS/fence/row behavior; native child must be carried without altering legacy publish body.',
    'tests/unit/ctl/test_market_source_wiring.py':'Original bridge/source operation composition and legacy publication wiring retained beside the native path.',
}
for name,reason in reasons.items():
    path = ROOT/name
    tree = ast.parse(path.read_bytes())
    functions = [n for n in ast.walk(tree) if isinstance(n,ast.FunctionDef) and n.name.startswith('test_')]
    affected[name] = {'sha256':sha(path),'test_function_count_not_case_acceptance':len(functions),'reason':reason}
out = HERE/'runtime-plan-source20-test21-pending-release.json'
assert not out.exists()
out.write_bytes((json.dumps({
    'status':'PREPARED_ONLY_RUNTIME_HOLD_UNTIL_FRESH_ROOT_FREEZE_AND_SOURCE_PEER',
    'bundle_sha256':sha(bundle),
    'new_suite':{'selectors':['tests/unit/ctl/test_native_quality_producer.py','tests/unit/marketdata/test_native_quality_inputs.py'],'static_expected_cases':76},
    'affected_existing_modules':affected,
    'order':'First run the two new modules under normal immutable snapshot with tb=line and normal package imports. Preserve any RED terminal without treating fail-fast/collection as acceptance. After source concerns and the new suite are closed, run only the four affected old modules; no old guard211 or whole gate repeat.',
    'image':'sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba',
    'bounds':{'normal_memory':'4GiB unchanged','network':False,'suite_timeout_s':480,'source_mount':'readonly','snapshot_before_overlays':970,'expected_tracked_after_5_replacements_2_additions':971,'snapshot_including_original_hash_only_extra':972},
    'freeze':'Root must explicitly release fresh HEAD/all969/SAME2/hash-only extra/status after whole2 dual audits and checkpoint; neither historical629af nor source20 metadata alone authorizes launch.',
    'no_runtime_or_product_import_performed_by_this_helper':True,
    'acceptance_limits':['No ENTRY, production session routing, proof scheduling or trusted UTC-dependent consumer verdict.','No arbitrary Python closure/global/interpreter rewriting isolation.','Historical v5 wildcard RED and v8 causal2 functional RED remain attached to their own exact source epochs.'],
},indent=2)+'\n').encode())
print(json.dumps({'path':str(out),'sha256':sha(out)}))
