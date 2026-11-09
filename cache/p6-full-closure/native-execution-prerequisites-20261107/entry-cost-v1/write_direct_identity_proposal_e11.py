from pathlib import Path
import json
import hashlib
import ast

Q = Path('C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/native-execution-prerequisites-20261107/entry-cost-v1')
probe = Q / 'measure_direct_metadata_identity_e11.py'
node = next(n for n in ast.parse(probe.read_text(encoding='utf-8')).body if isinstance(n, ast.FunctionDef) and n.name == 'direct_class_matches')
host = Q / 'HOST_DIRECT_METADATA_IDENTITY_PARITY_COST_V2_E11.json'
data = json.loads(host.read_text(encoding='utf-8'))
proposal = {
    'status': 'SOURCE_LEASE_PROPOSAL_ONLY_HOST_PARITY_MEASURED_NO_PRODUCT_EDIT',
    'actual_native_evidence': {'joined': 'ANNOTATION_NATIVE_JOINED_RESULT_E11.json', 'sha256': hashlib.sha256((Q / 'ANNOTATION_NATIVE_JOINED_RESULT_E11.json').read_bytes()).hexdigest(),
                               'conclusion': '19860 nested perlookup checks in30s bounded head; directBaseModel0calls and no active HOSTfreshwinner. Keep every lookup and every strict value check.'},
    'host_before_after': {'path': str(host), 'sha256': hashlib.sha256(host.read_bytes()).hexdigest(),
                         'classes': data['dependency_classes_checked'], 'base_models': data['base_model_dependency_classes'],
                         'controls': len(data['controls']), 'donor_getter_calls': data['property_donor_calls'],
                         'weighted_host_potential_ns': data['host_weighted_potential_saving_ns'],
                         'limitation': 'Paired21 alternatingAB/BA blocks, all active31 ordinals. Only modest/noisy HOSTbenefit, not proof of native speed or sufficient ACTIVE/ENTRY remedy. Nonmodel ordinal39 variations demonstrate noise. No claim this solves whole30s cost.'},
    'lease_requested': {
        'destination': 'SAME149 actual production branch, not NEVERMERGE diagnostic branch',
        'product_file': 'src/trader_domain/paper_financial.py',
        'nodes': ['NEW private _codec_class_matches(kind,before) helper', '_codec_schema_adapter: replace exactly all(_codec_class_definition(kind)==before...) comparison with same direct matching call'],
        'new_whole_test': 'tests/unit/paper/test_financial_schema_identity.py',
        'typing_import': 'Only if needed for precise internal defining-census tuple annotation; no new runtime producer/API/cache/registration',
        'old_methods': 'All old class_definition/definition/layout/template functions, math/derive/canonical codec/validation/dump/finalJSON byte/AST exact. Only one existing comparison expression changes.',
        'known_before_only': 'Existing immutable module-completion captured dependency metadata only. No caller snapshot, eligibility state, cross-call memo, hoist or new cache.'},
    'direct_algorithm_metadata_only_prototype': ast.unparse(node),
    'exact_equivalence': {
        'model_path': 'Compare all3 actual current core_schema/validator/serializer references; compare full MRO length and ordered class refs; for EVERYMRO element compare actual schema-hook slot, exact class/static underlying function and Code references. Same exact-type unwrapping and FunctionType condition as original.',
        'other_paths': 'All dataclass/Enum/Fraction/unknown declarations use unchanged original _codec_class_definition(kind)==before each lookup.',
        'fallback': 'Original selector exception handler/declaration guards/unknown or changed annotation/schema=>fresh TypeAdapter remain exact; no value exception caught by metadata guard.',
        'allocation_boundary': 'For a BaseModel lookup original definition creates3 +4*len(MRO) temporary _CodecIdentity objects plus comparison tuples; direct helper constructs none of those wrappers. Check reads still run each lookup; no before result or validated value retained.'},
    'meaningful_controls': [
        'All96 declaration booleans match original baseline including32 BaseModels',
        'Each actual3compiled ref swapped/refused and restored/healthy',
        'Actual model and inherited MRO classmethod/staticmethod slots replaced/refused and restored/healthy',
        'Same actual inherited descriptor/function with changed underlying Code refuses then restored healthy',
        'Actual model_rebuild(force=True) changes compiled refs and refuses, restored original refs healthy',
        'Actual model property schema-hook replacement refuses without getter execution',
        'New actual constructor-allocation count control if sourceleased: original metadata definition allocates expected wrappers; direct comparison zero wrappers while still refusing changed refs',
        'Retain original25 byte/refusal/proxy/schema/annotation/dataclass/hooks/unknown/final strict JSON financial controls unchanged; these remain affected checks, not a waiver'
    ],
    'validation_after_lease': 'Ownclaim before code; helper+onecomparison inverse/allotherproduct exact; statics/defaultcurrentPG/ONEindependentRoot review then Root-only native failedACTIVE one FIRST plus genuinely affected old25/new metadata controls. OriginalRoot/market/currentness/READ1000/TOTAL6000/4s/30s/source schedule and money unchanged. A bounded pass does not close ENTRY/default/full5-6.',
    'no_more_measurement_scope': 'No third market attribution or broad profiling/native diagnostic proposed; actual source fix remains parent decision from this exact packet.'
}
p = Q / 'DIRECT_IDENTITY_COMPARATOR_SOURCE_PROPOSAL_E11.json'
p.write_text(json.dumps(proposal, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
print(p)
print(hashlib.sha256(p.read_bytes()).hexdigest())
