"""Pin exact original source cutsets without importing application modules."""
from pathlib import Path
import ast
import hashlib
import json
import runpy

ROOT = Path('C:/Users/NSDAA/CRYPTO')
HERE = Path(__file__).resolve().parent
BINDING = HERE.parent / 'native-configured-binding-v1'
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
dump_sha = lambda n: hashlib.sha256(ast.dump(n, include_attributes=False).encode()).hexdigest()


def assigned(tree, name):
    for node in tree.body:
        targets = node.targets if isinstance(node, ast.Assign) else [node.target] if isinstance(node, ast.AnnAssign) else []
        if any(isinstance(target, ast.Name) and target.id == name for target in targets):
            return node.value
    raise AssertionError(name)


def function(tree, name, owner=None):
    body = tree.body
    if owner:
        body = next(n for n in body if isinstance(n, ast.ClassDef) and n.name == owner).body
    return next(n for n in body if isinstance(n, ast.FunctionDef) and n.name == name)


def fields(tree, name):
    node = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == name)
    return [n.target.id for n in node.body if isinstance(n, ast.AnnAssign) and isinstance(n.target, ast.Name)]


def main():
    out = HERE / 'guard-association-exact-links-api-delta-01a16039-v2.json'
    assert not out.exists()
    old = HERE / 'guard-association-source-api-proposal-01a16039-v1.json'
    assert sha(old) == '659502849173ca8768364a878e30b840bdf5bedb178f3ce012d9b164da028e3f'
    freeze_path = BINDING / 'whole-before-01a16039.json'
    assert sha(freeze_path) == 'b240fa1107de7394322b0c99ba37510782e28d0d0eb0fcceec42e57082002336'
    freeze = json.loads(freeze_path.read_text())
    meta = runpy.run_path(str(BINDING / 'observe_whole_freeze_v1.py'), run_name='source_metadata_only')

    def unchanged():
        assert all(sha(ROOT / p) == value for p, value in freeze['pins'].items())
        assert all(sha(Path(p)) == value for p, value in freeze['shared_memory_pins'].items())
        assert meta['inventory']() == set(freeze['pins']) | set(freeze['ignored_extra_file_pins_hash_only_no_config_content'])
        assert all(sha(ROOT / p) == value for p, value in freeze['ignored_extra_file_pins_hash_only_no_config_content'].items())
        assert meta['git']('rev-parse', 'HEAD') == meta['git']('rev-parse', 'origin/main') == freeze['head']
        assert not meta['git']('status', '--porcelain')

    unchanged()
    paths = [
        'src/trader/risk/paper_guard.py', 'src/trader/risk/paper_config.py',
        'src/trader/risk/virtual_account.py', 'src/trader/admin/ctl/virtual_account.py',
        'src/trader_domain/guard_wire.py', 'src/trader_domain/risk_inputs.py',
        'src/trader_domain/risk_ceilings.py', 'src/trader_domain/virtual_account.py',
    ]
    trees = {p: ast.parse((ROOT / p).read_text(encoding='utf-8')) for p in paths}
    guard, native = trees[paths[0]], trees[paths[3]]
    graph = assigned(native, '_GRAPH_FIELDS')
    graph_fields = {ast.unparse(key): ast.literal_eval(value) for key, value in zip(graph.keys, graph.values, strict=True)}
    terminal = function(native, '_bind_terminal', '_NativePaperConfiguration')
    original_fields = ast.literal_eval(assigned(terminal, 'names'))
    original_methods = ast.literal_eval(assigned(terminal, 'methods'))
    guard_suffix = [
        {'storage': 'same original producer raw native dict', 'name': '_guard_profile', 'expected': 'same original profile'},
        {'storage': 'same original producer raw native dict', 'name': '_guard_binding_record', 'expected': 'original ABSENT sentinel'},
        {'storage': 'same original producer raw native dict', 'name': 'validate_guard', 'expected': 'original ABSENT sentinel'},
        {'storage': 'same original native producer class namespace', 'name': '_guard_binding', 'expected': 'original ABSENT sentinel'},
        {'storage': 'same original native producer class namespace', 'name': '_guard_profile', 'expected': 'original ABSENT sentinel'},
    ]
    preserved = {}
    for n in ['_binding_current', '_checked_load', '_native_validate', '_current_reason', '_initial_financial_current', '_financial_anchor', '_view', '_state', '_install_state', '_make_prepare_guard_activation', '_hold_owner_core']:
        preserved['paper_guard.' + n] = dump_sha(function(guard, n))
    for n in ['__init__', '_registered_in', '_register_native', 'capture', 'ceilings', 'facts', 'close', 'reload', '_historical_result', '_retire', '_activate_initial_native', '_publish_initial']:
        preserved['PaperGuardOwner.' + n] = dump_sha(function(guard, n, 'PaperGuardOwner'))
    for n in ['validate_guard', 'validate', '_guard_binding_record', '_bind_terminal', 'finish']:
        preserved['_NativePaperConfiguration.' + n] = dump_sha(function(native, n, '_NativePaperConfiguration'))
    preserved['native._make_native_finalizer'] = dump_sha(function(native, '_make_native_finalizer'))
    record_fields = {}
    for p, names in {
        paths[0]: ['_PreparedAssociation', '_Prepared', '_GuardActive', '_FinancialAnchor', '_NativeBinding', '_NativePaperGuardLoad', 'PaperGuardActivation', 'PaperGuardActivationPayload', 'PaperGuardProfile', 'PaperGuardEvent'],
        paths[1]: ['_NativeStorage', '_NativeIdentityLink', '_RiskSlotSnapshot'],
        paths[2]: ['VirtualGenesisReceipt', '_OwnedVirtual'],
        paths[4]: ['CeilingView', 'GuardFacts', 'VenueGuardFacts', 'LiquidityLimits', 'BandToleranceRule', 'VenueSteps', 'GlobalSteps', 'StepsPending', 'B3Steps'],
        paths[5]: ['GuardOrigin'],
        paths[6]: ['PaperAccount', 'PaperVenueAccount', 'PaperPool', 'PaperSteps'],
        paths[7]: ['VirtualGenesis'],
    }.items():
        for name in names:
            record_fields[p + ':' + name] = fields(trees[p], name)
    result = {
        'schema': 'same-r11-guard-association-exact-native-links-api-delta-v2',
        'status': 'ROOT_AUTHORIZED_CACHE_PROTOTYPE_PREPARATION_ONLY_ACTUAL_FROZEN',
        'v1_proposal_sha256': sha(old), 'published_head_origin': freeze['head'],
        'source968_same_memory2_inventory969_exact_before_after': True,
        'no_product_import_or_runtime_or_partial_gate_raw': True,
        'root_review_resolution': 'Only declared _prepare capture-only change and _PreparedAssociation layout/native inventories/new private operations are intended exceptions. Existing initial validator/control/current/read/finalizer function ASTs below remain exact. No wrapper or Boolean authority.',
        'native_original_load_fields_13': ast.literal_eval(assigned(guard, '_LOAD_FIELDS')),
        'native_binding_fields_all_exact_container_rows_and_original_values': fields(guard, '_NativeBinding'),
        'exact_graph_storage_fields_from_actual_AST': graph_fields,
        'same_producer_original_terminal_fields': original_fields,
        'same_producer_original_method_absence_rows': original_methods,
        'same_producer_original_class_absence_rows': list(original_fields) + ['_binding'],
        'original_guard_binding_suffix_5': guard_suffix,
        'global_and_class_function_links': {
            name: {'definition_AST_sha256': dump_sha(assigned(native, name)), 'expression': ast.unparse(assigned(native, name)) if name in ('_LOCAL_METHODS', '_LOCAL_DISPATCH') else 'Retain every original expanded tuple row; do not recalculate from current module/class graph or exempt entries'}
            for name in ['_NATIVE_GLOBALS', '_NATIVE_METHODS', '_NATIVE_DISPATCH', '_LOCAL_FUNCTIONS', '_LOCAL_METHODS', '_LOCAL_DISPATCH']
        },
        'retained_completion_pair_recognition': {
            'prerequisites_first': [
                'actual repository._paper_guards[book] is this exact PaperGuardOwner, native owner storage and held import/class/helper checks current',
                'same actual current root/book/OwnedVirtual receipt/config and _GuardActive registration originally installed; its prepared association is owner._prepared.association, same binding/load and owner attempt token',
                'active.activation.payload is owner._prepared.private_payload; the private cutset was produced by original _prepare before successful _publish_initial, never reconstructed from current public/capture/foreign objects',
                'cutset captures _NativeBinding dataclass every C slot including values, links, storages, profile_slots; preserve EACH container identity, tuple element, original row object and its individual fields/expected values independently, not just outer binding identity',
                'all original source load13 descriptor fields and native seal/type/producer raw storage/validator/clock/profile/cutset schemas remain exact',
            ],
            'only_original_producer_storage_rows': {'alive': {'original_expected': True, 'actual_current': False, 'count': 1}, 'stage': {'original_expected': 'COMPLETE', 'actual_current': 'ENDED', 'count': 1}},
            'all_other_rows': 'Exact original row object/storage/name/expected AND current storage value identity. Reject mutated row.expected together with current value; backups are individually held initial immutable tuple fields.',
            'limitation': 'This pair is a narrow observation of the existing finalizer on an already proven actual installed source, not proof of arbitrary private execution history. Fresh/foreign/copied/manually ended graphs never satisfy owner/active/prepared/cutset provenance.',
        },
        'capture_only_prepare_delta': {
            'original_prepare_AST_sha256': dump_sha(function(guard, '_prepare', 'PaperGuardOwner')),
            'placement': 'One new private cutset capture entirely off-lock after existing private/public payload copies, before final original core/_binding_current checks; carry tuple via one new _PreparedAssociation private field. Keep every original _prepare statement/evaluation and initial final check unchanged modulo this exact insertion/argument.',
            'concrete_tuple_components': [
                'Original native C-slot rows for load, binding, composition seal, original binding row objects/profile slot rows; every container and row original field is independently saved.',
                'Existing full original source graph storage rows and identity link tuples, with separate immutable backups, plus same original owner native storage and fixed dictionary fields except _prepared (assigned only after return).',
                'Original load.genesis receipt/genesis/PaperAccount flat graph and original source profile; private activation payload/profile/facts/origin graphs, each copied/inspected only off-lock through held exact native descriptors.',
                'BaseModel GuardOrigin dictionary descriptor/storage/fixed fields and field-set/extras/private metadata; retained field-values individually, with exact native key scans.',
                'Fixed typed immutable mapping/tuple structure and native leaves; mapping containers must be the known original MappingProxyType/native schema, and nested dataclass/model leaves have their own slot/storage rows. Capture immutable expected keys/lengths/value references off-lock. No arbitrary mapping instance enters the source cutset.',
                'Original financial predecessor tuple independently saved from actual root/current book: audit head, book revision, states identity, ledger identity, cash-holds identity. This tuple is independent of mutable _FinancialAnchor dataclass fields.',
            ],
            'no_new_DTO_or_source': 'Use a private type alias/native tuples and existing private row shapes, no new public record/policy DTO, owner/store/token/clock/finalizer or source authority. Existing _PreparedAssociation carries the private tuple.',
        },
        'exact_final_anchor_requirements': [
            'current root is actual repository root being committed, exact same native book/receipt/config identity as active association; source capture old root identity itself is not required after legitimate clock/market-only publication',
            'association.anchor has exact original fixed head/revision/states/ledger/cash-holds values from independent initial cutset; then current financial values match those same originals',
            'Call the existing held _current_reason off-lock for original availability reason; final CAS repeats only its exact fixed field comparisons plus descriptor/source cutset checks, no live constructor or copier',
            'First financial commit changes original head/revision/states/ledger/cash-holds and makes source unavailable; no reanchor/reset/reseed. Exact request duplicate occurs earlier and returns old receipt. Minimal valid reduction bypass remains unchanged.',
        ],
        'callbacks_and_CAS_contract': {
            'off_lock_only': ['original payload copy/capture/validation', 'full wire encode/equality for ceiling and guard', 'fixed complete GuardOrigin comparison', 'model shape/metadata preparation', 'any class schema enumeration or allowed-container construction'],
            'before_any_get_hash_equal_encode': 'Exact native type/container/schema checks and native string-key scan BEFORE dictionary lookup. Source C-slot descriptor identities and relevant held original function/class inventories are checked before reading data. Under CAS use only held descriptor access, fixed bounded native dict/tuple reads and immutable value identities.',
            'dict_key_scan': 'For every BaseModel/native instance dictionary consumed at CAS: check exact dict, fixed expected length where complete-schema applies, and every key exact str before dict.get/lookup. Names and schemas are finite captured originals. No foreign key hash/equality or arbitrary descriptor dispatch.',
            'prohibited_under_lock': ['wire encoding/hashing', 'copy or Pydantic model factory/validation/dump', 'current class field/schema/history discovery', 'clock/loader/HTTP read', 'callback or donor method', 'GR1/profile regeneration', 'history-length walk or financial calculation'],
        },
        'specific_negative_controls': [
            'genuine finalized PAPER and SIM pass first using original factory and independent financial verification; source capture proves original finalizer already ran without modifying source',
            'fresh unavailable owner + copied genuine payload; separately genuine foreign finalized producer with False/ENDED; premature/mixed/changed original lifecycle row; all refused without donor call',
            'replace binding.values/links/storages containers; replace their original row objects; mutate row storage/name/expected together with referenced value; expected initial backups must refuse each',
            'replace _PreparedAssociation private cutset/public copied association or private payload; use different guard activation/receipt/config/owner; never reconstitute current donated graph as original',
            'mutate original and private guard leaves equally after initialization; retained initial leaf identities must refuse before encoder, and final CAS catches mutations after matcher',
            'class/instance/helper/descriptor donation early and late never called; complete valid financial unit before patches; own root unchanged or actual close/financial winner retained',
            'actual guard/config close and first financial predecessor change; historical read records preserved; novel second independently verified increase denied, duplicate and reducing branches retained',
        ],
        'actual_schema_fields_from_AST': record_fields,
        'preserve_complete_existing_function_AST_sha256': preserved,
        'read_source_sha256': {p: freeze['pins'][p] for p in paths},
        'prototype_runtime_yet_executed': False,
        'helper_sha256': sha(Path(__file__)),
    }
    unchanged()
    out.write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({'receipt': str(out), 'sha256': sha(out), 'original_load_fields': len(result['native_original_load_fields_13']), 'preserved_function_AST_count': len(preserved), 'cache_only': True}))


if __name__ == '__main__':
    main()
