from pathlib import Path
import json
import hashlib
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p5-native-paper-issuer'
Q = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/entry-cost-v1'
cost = Q / 'ROOT_COST_DIAGNOSTIC_RESULT.json'
host = Q / 'HOST_FIXED_METADATA_CATEGORY_COST_E11.json'
rows = json.loads(host.read_text(encoding='utf-8'))['rows']
doc = {
    'status': 'READONLY_MEASURED_METADATA_PROPOSAL_NO_PRODUCT_LEASE_OR_SPEED_ACCEPTANCE',
    'head': subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=W, text=True).strip(),
    'financial_source_sha256': hashlib.sha256((W / 'src/trader_domain/paper_financial.py').read_bytes()).hexdigest(),
    'native_bounded_cost': {'path': str(cost), 'sha256': hashlib.sha256(cost.read_bytes()).hexdigest(),
        'limit': '100001 event cap at 3.174965237s, 8 incomplete intervals, before ENTRY prepare; overlapping inclusive times are not additive, no complete bottleneck or speed proof'},
    'host_metadata': {'path': str(host), 'sha256': hashlib.sha256(host.read_bytes()).hexdigest(),
        'scope': 'Windows CPython3.14.6/Pydantic2.13.5 metadata only, no test modules/values/owners/runtime/native'},
    'counts': {category: sum(x['category'] == category for x in rows) for category in ('BaseModel', 'builtin', 'dataclass', 'composite')},
    'conclusion': 'Direct fresh BaseModel construction is much cheaper than checking its transitive metadata on HOST. Builtins, dataclasses and all measured composites favor existing checked reuse on HOST. No whole-category cache removal or native performance claim is supported.',
    'minimal_safe_candidate': {
        'file': 'src/trader_domain/paper_financial.py',
        'node': '_codec_schema_adapter',
        'delta': 'Before the existing catalogue loop, route actual BaseModel annotations to the same original TypeAdapter(annotation) fallback. Keep every existing dataclass/composite declaration/MRO-hook/rebuild/unknown fallback check byte-exact.',
        'alternative_smallest_fixed_scope': 'Use identity comparisons against only the three actual root model classes PaperFinancialPolicy/PaperFinancialInputs/PaperFinancialCut, rather than classifying arbitrary annotations. All four BaseModel catalogue entries are these three classes (Inputs appears twice).',
        'value_contract': 'Every original strict validate_python/dump_python/_numbers/canonical bytes/final fresh strict validate_json remains unchanged per value and per call; no cross-call or outer-call eligibility memo, values, policies, roots, owners or approval cache.',
        'limitation': 'Healthy Policy/Inputs/Cut values contain a MappingProxyType in steps/registered_authorities. _has_proxy sends those roots through manual recursive _codec_model instead of the direct model-adapter branch. Therefore this tiny safe candidate alone is not proven to touch the native hot path or fix ACTIVE/ENTRY cost.'},
    'why_not_once_approved_outer_map': {
        'recon': 'Immutable7f _recon_bytes and Prepared.data each perform one whole outer TypeAdapter operation, no eligibility ContextVar/memo/flag. Its layout-hoist changes apply inside each lookup, not across future value callbacks.',
        'paper': 'The original proxy codec recursively validates individual annotations. An earlier real validator may mutate/rebuild metadata before a later nested annotation. A once-approved adapter map can miss that drift; final root validation need not rebuild the same nested schema. No such map is proposed.'},
    'next_needed_measurement_before_claiming_hotpath_remedy': {
        'target': 'Original _codec_schema_adapter CodeObject only, current qualified financial source, same original ENTRY cost fixture',
        'allowed_data': 'Match annotation identity to the immutable module-completion60-entry census; retain only closed ordinal/category, start/completion counts and aggregate inclusive elapsed per original thread/call. Unknown annotations count UNKNOWN; never read/retain value, policy, Root, owner, key, approval or generic frame locals.',
        'purpose': 'Determine actual native annotation frequency and eligibility cost instead of attributing all1050 calls to BaseModel roots. Then choose a finite original-fresh versus checked-reuse selection only for a demonstrated target.',
        'limits': 'Bounded fixed events/depth/calls with overflow/incomplete UNKNOWN; no new product guards, values, schedule, budget, retry or completion acceptance. Parent owns source lease and any native dispatch.'},
    'existing_oracle_consequences': {
        'file': 'tests/unit/paper/test_financial_schema_adapters.py',
        'policy_constructor_count': 'Do not weaken the existing final-root-only constructor count: Policy proxy path ordinarily never selects a direct BaseModel cached adapter. Verify this exact implication if a candidate is implemented.',
        'model_rebuild': 'Existing test_model_rebuild_same_class_uses_fresh_original_schema still needs to prove current schema identity/refusal. Direct model always-fresh behavior should receive its own constructor count/current validator control; do not treat cached-object inequality alone as mutation proof.',
        'all_other_25': 'Preserve all byte/refusal/proxy/metadata/dataclass/hooks/unknown and final strict JSON controls unless an exact newly affected assertion is explained. No replay or native claim has been made.'},
    'source_only_next_step': 'Root chooses narrow safe candidate source lease or original per-annotation native classification. Current actual ACTIVE changed-market refusal remains correct; three-controller attribution proposal is saved and explicitly held by Root.'
}
p = Q / 'FINANCIAL_OUTER_CODEC_ELIGIBILITY_PROPOSAL_E11.json'
p.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
print(p)
print(hashlib.sha256(p.read_bytes()).hexdigest())
