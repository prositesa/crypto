"""Pin applied contract test split, its oracle mapping and exact seven-case native plan."""
import ast
import difflib
import hashlib
import json
from pathlib import Path

ROOT = Path('C:/Users/NSDAA/CRYPTO')
WT = ROOT / '.claude/worktrees/codex-phase4-integration'
HERE = Path(__file__).resolve().parent
PROPOSAL = HERE / 'contract-window-v2'
OUT = HERE / 'contract-applied-final'
OUT.mkdir(exist_ok=False)
paths = ['tests/unit/ctl/test_risk_command.py', 'tests/unit/ctl/risk_support.py']
review = json.loads((PROPOSAL / 'review.json').read_bytes())
scope = {}
patch = []
for path in paths:
    actual = (WT / path).read_bytes()
    proposed = (PROPOSAL / path).read_bytes()
    assert ast.dump(ast.parse(actual), include_attributes=False) == ast.dump(ast.parse(proposed), include_attributes=False)
    original = (ROOT / '.cache/continuation-20261024/linux-archives/P4-REPAIR13-6D8/source' / path).read_bytes()
    target = OUT / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(actual)
    scope[path] = hashlib.sha256(actual).hexdigest()
    patch.extend(difflib.unified_diff(original.decode().splitlines(keepends=True), actual.decode().splitlines(keepends=True), fromfile='a/' + path, tofile='b/' + path))
(OUT / 'final-two-testpaths.patch').write_text(''.join(patch), encoding='utf-8', newline='')
static_path = ROOT / '.cache/continuation-20261024/r12-clock-repair/catalog-contract-v2-static-r2/receipt.json'
static = json.loads(static_path.read_bytes())
assert static['files'] == scope and all(row['exit'] == 0 for row in static['tools'].values())
wire = WT / 'src/trader/admin/ctl/risk_wiring.py'
assert hashlib.sha256(wire.read_bytes()).hexdigest() == '8cd551c7ea01444f8a28a413f37f68ca384dc64b56ad6cef7df06aeedcf2c80b'
selectors = [
    'tests/unit/ctl/test_risk_command.py::test_r12_catalog_read_recovery_requires_a_fresh_native_publication',
    'tests/unit/ctl/test_risk_command.py::test_r12_full_command_missing_or_conflicted_listing_remains_refused',
    'tests/unit/ctl/test_risk_command.py::test_r12_check_computes_a_preview_on_one_native_public_graph',
]
plan = {'status': 'NATIVE_PENDING_ROOT_COMMITTED_ARCHIVE_REQUIRED', 'selectors': selectors, 'expected_cases': 7, 'case_breakdown': {'explicit_native_helper_contract': 3, 'retained_full_command_negative_controls': 2, 'unchanged_full_PAPER_SIM_positive_controls': 2}, 'not_included': ['just-accepted unchanged instrumented1 replay', 'old13cohort', 'whole299cohort', 'clock2 or budget16 alreadyaccepted'], 'source_pins': scope, 'product_source_sha256': hashlib.sha256(wire.read_bytes()).hexdigest()}
(OUT / 'native-selection.json').write_text(json.dumps(plan, indent=2, sort_keys=True) + '\n', encoding='ascii')
document = {
    'status': 'APPLIED_TWO_TESTPATH_CONTRACT_SPLIT_STATIC_GREEN_NATIVE_PENDING',
    'scope': scope, 'root_claim': '4a8ae022f sync90133EXIT0',
    'reviewed_cache_patch': 'c766f5ea5d08ac3eb4c5db8f7fdba05c65c6fbf3d13967e4d2305589b0476c99',
    'formatted_applied_AST_equals_reviewed_proposal': True,
    'production_risk_wiring_unchanged': hashlib.sha256(wire.read_bytes()).hexdigest(),
    'static_receipt': str(static_path), 'native_plan': str(OUT / 'native-selection.json'),
    'contract_separation': 'Explicit original helper invocation receives its own unit-test deadline only after two genuine ordinary native listing reads. No full-command call receives a replaced deadline.',
    'normal_native_fact_authority': 'Same real supported SystemClock/config loader/bundle/repository, actual public client parse/publication, constructed/bound native hub and OwnedInstruments; no fake spec/admission/verdict.',
    'positive_original_code0_oracle': 'Retained unchanged full PAPER/SIM command controls assert actual code0/native approved verdict. Unit positive adds actual owned publication/count2/rootwinner. These are distinct obligations, not all17predicate ASTs in one new helper test.',
    'original_17_predicate_mapping': review['original_17_predicate_mapping'],
    'retained_negative_full_command_oracles': 'code1 +INSTRUMENT_UNMAPPED, original shareddeadline, actual native verdict/effectfree state; exact original missing/count bounds retained.',
    'full_PAPER_SIM_positive_function_AST_unchanged': True,
    'old_A70_exact_cause_proven_or_fixed': False,
    'scope_of_fix': 'Deterministically separate helper contract time input from unrelated end-to-end readiness control flow; do not claim historical root cause measured.',
    'no_tracked_source_Git_index_docs_or_native_network_changes': True,
}
out = OUT / 'receipt.json'
out.write_text(json.dumps(document, indent=2, sort_keys=True) + '\n', encoding='ascii')
print(json.dumps({'receipt': str(out), 'sha256': hashlib.sha256(out.read_bytes()).hexdigest(), 'pins': scope, 'native_plan': str(OUT / 'native-selection.json'), 'expected_cases': 7}))
