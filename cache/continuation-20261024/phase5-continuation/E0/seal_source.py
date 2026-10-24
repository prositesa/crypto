"""Cache-only E0 source/metadata receipt. No project import, tests, Git or mutations run."""

import ast
import difflib
import hashlib
import json
import re
import subprocess
import tomllib
from pathlib import Path

ROOT = Path('C:/Users/NSDAA/CRYPTO')
WT = ROOT / '.claude/worktrees/codex-p5-e0-guardrails'
OUT = Path(__file__).resolve().parent
FINAL = OUT / 'final'
FINAL.mkdir(exist_ok=False)
before_receipt = json.loads((OUT / 'before.json').read_text(encoding='utf-8'))
NAMES = tuple(row['path'] for row in before_receipt['scope'])


def sha(data):
    return hashlib.sha256(data).hexdigest()


def save(name, value):
    target = FINAL / name
    target.write_text(json.dumps(value, indent=2, sort_keys=True) + '\n', encoding='utf-8')
    print(name, sha(target.read_bytes()), flush=True)
    return {'path': str(target), 'sha256': sha(target.read_bytes())}


pins = {name: sha((WT / name).read_bytes()) for name in NAMES}
trees = {name: ast.parse((WT / name).read_bytes()) for name in NAMES if name.endswith('.py')}
for name, tree in trees.items():
    compile(tree, name, 'exec')

old_toml = tomllib.loads((OUT / 'before-pyproject.toml').read_text(encoding='utf-8'))
new_toml = tomllib.loads((WT / 'pyproject.toml').read_text(encoding='utf-8'))
old_contracts = {c['id']: c for c in old_toml['tool']['importlinter']['contracts']}
new_contracts = {c['id']: c for c in new_toml['tool']['importlinter']['contracts']}
expected_ids = {'AR-P-05-' + suffix for suffix in ('DISPATCH', 'GUARD', 'TRADEFACE', 'VENUES', 'INV03')}
assert set(new_contracts) - set(old_contracts) == expected_ids
assert set(old_contracts) <= set(new_contracts)
old_contract_delta = {}
for name, old in old_contracts.items():
    new = new_contracts[name]
    changed = {key: {'old': old.get(key), 'new': new.get(key)}
               for key in old.keys() | new.keys() if old.get(key) != new.get(key)}
    if changed:
        assert name == 'AR-SB-03' and set(changed) == {'broken_contract_guidance'}
        old_contract_delta[name] = changed
old_toml['tool']['importlinter']['contracts'] = []
new_toml['tool']['importlinter']['contracts'] = []
assert old_toml == new_toml

exec_name = 'tests/architecture/rules/exec_static.py'
tree = trees[exec_name]
legacy_assignment = next(node for node in tree.body if isinstance(node, ast.Assign)
                         and any(isinstance(t, ast.Name) and t.id == 'LEGACY_SIGNING_AST'
                                 for t in node.targets))
legacy_pins = ast.literal_eval(legacy_assignment.value)
legacy_actual = {name: sha(ast.dump(ast.parse((WT / name).read_bytes()),
                                  include_attributes=False).encode('utf-8')) for name in legacy_pins}
assert legacy_pins == legacy_actual
scope_name = 'tests/architecture/rules/scope.py'
scope_decl = next(node for node in trees[scope_name].body
                  if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name)
                  and node.target.id == 'PHASE_5_GRANTS')
assert ast.literal_eval(scope_decl.value) == ()

tripwire_receipt = json.loads((OUT / 'tripwire-frozen/receipt.json').read_text(encoding='utf-8'))
assert pins['tests/architecture/test_tripwires.py'] == tripwire_receipt['after_sha256']
assert all(x['exit'] == 0 for x in tripwire_receipt['checks'])

# Each source is accepted only under an actual successful invocation at these exact bytes.
static_refs = {}
reuse_map = {
    'tests/architecture/rules/exec_static.py': {'ruff': 'r7', 'format': 'r7', 'mypy': 'r7'},
    'tests/architecture/test_exec_static.py': {'format': 'r6', 'mypy': 'r6'},
    'tests/architecture/test_import_contracts.py': {'ruff': 'r4', 'format': 'r4', 'mypy': 'r4'},
    'tests/architecture/rules/scope.py': {'ruff': 'r4', 'format': 'r2', 'mypy': 'r2'},
    'tests/architecture/rules/contracts.py': {'ruff': 'r4', 'format': 'r2', 'mypy': 'r2'},
    'tests/security/test_write_path_confinement.py': {'ruff': 'r4', 'format': 'r2', 'mypy': 'r2'},
    'tests/security/test_no_withdraw_path.py': {'ruff': 'r4', 'format': 'r2', 'mypy': 'r2'},
}
for name, checks in reuse_map.items():
    static_refs[name] = {}
    for label, run in checks.items():
        receipt_path = OUT / ('static-' + run) / 'receipt.json'
        receipt = json.loads(receipt_path.read_text(encoding='utf-8'))
        assert receipt['after'][name] == pins[name]
        check = next(x for x in receipt['checks'] if x['label'] == label)
        assert check['exit'] == 0
        static_refs[name][label] = {'receipt': str(receipt_path), 'receipt_sha256': sha(receipt_path.read_bytes()),
                                    'log_sha256': check['sha256'], 'exit': 0}
command = [str(ROOT / '.venv/Scripts/python.exe'), '-m', 'ruff', 'check', 'tests/architecture/test_exec_static.py']
run = subprocess.run(command, cwd=WT, capture_output=True, check=False)
log = FINAL / 'test-exec-final-ruff.log'
log.write_bytes(run.stdout + run.stderr)
assert run.returncode == 0, run.stdout + run.stderr
static_refs['tests/architecture/test_exec_static.py']['ruff'] = {
    'command': command, 'exit': run.returncode, 'log': str(log), 'sha256': sha(log.read_bytes())}
static_refs['tests/architecture/test_tripwires.py'] = {'receipt': str(OUT / 'tripwire-frozen/receipt.json'),
    'sha256': sha((OUT / 'tripwire-frozen/receipt.json').read_bytes()), 'status': 'PASS'}

diff_parts = []
for row in before_receipt['scope']:
    old = Path(row['snapshot']).read_text(encoding='utf-8') if row['exists'] else ''
    new = (WT / row['path']).read_text(encoding='utf-8')
    diff_parts.extend(difflib.unified_diff(old.splitlines(keepends=True), new.splitlines(keepends=True),
                                         fromfile='before/' + row['path'], tofile='after/' + row['path']))
diff_path = FINAL / 'owned-nine.patch'
diff_path.write_text(''.join(diff_parts), encoding='utf-8', newline='\n')

selectors = [
    'tests/architecture/test_exec_static.py',
    'tests/architecture/test_import_contracts.py',
    'tests/architecture/test_tripwires.py',
    'tests/security/test_write_path_confinement.py',
    'tests/security/test_no_withdraw_path.py',
]
native_plan = save('native-selection.json', {
    'status': 'PREPARED_ONLY_AWAITING_ROOT_COMMITTED_ARCHIVE', 'selectors': selectors,
    'source_pins': pins,
    'rationale': {
        selectors[0]: 'Added rule implementations affect the historical53 fixtures; run actual final native controls once, no historical raw acceptance donated.',
        selectors[1]: 'Five appended contracts affect the verdict set of every existing graph fixture; all configured contracts must still break alone, including native future-leaf fixtures.',
        selectors[2]: 'Phase5 changes global package/grant assembly and four earlier future-package expectations, plus exact new owner/identity pins.',
        selectors[3]: 'New empty-builder/method, forbidden endpoint, preserved exact READ, gate union and request-log checks.',
        selectors[4]: 'New financial path refusals and gate-allowlist union checks.'},
    'no_completed_phase4_campaigns_selected': True,
    'old53': {'status': 'HISTORICAL_HANDOFF_ONLY_NO_RAW_POINTER', 'not_native_credit': True},
    'actual_node_count': None, 'count_authority': 'future_native_collection_not_AST_estimate',
})


def candidate(mid, path, old, new, test, reason, mapping, kind='python_module'):
    base = (WT / path).read_text(encoding='utf-8')
    assert base.count(old) == 1, (mid, base.count(old))
    changed = base.replace(old, new, 1)
    if path.endswith('.py'):
        compile(ast.parse(changed), path, 'exec')
    elif path.endswith('.toml'):
        tomllib.loads(changed)
    return {'id': mid, 'status': 'PROPOSED_UNEXECUTED', 'path': path,
            'base_sha256': sha((WT / path).read_bytes()), 'target_kind': kind,
            'application': {'kind': 'scoped_replace', 'scope': None, 'old': old, 'new': new, 'expected_matches': 1},
            'candidate_mutant_sha256': sha(changed.encode('utf-8')),
            'tests': [test], 'primary_nodes': [test], 'requirement': reason,
            'original_plan_payload_mapping': mapping,
            'expected_assertion': {'any_message_contains': []},
            'acceptance': 'Fresh pinned native baseline GREEN, valid exact candidate, actual named call assertion, 0 import/setup/collection errors, byteexact restore GREEN; no kill credit until observed.'}


scope_source = (WT / scope_name).read_text(encoding='utf-8')
scope_old = ast.get_source_segment(scope_source, scope_decl)
scope_new = 'PHASE_5_GRANTS: tuple[Grant, ...] = (\n    Grant("src/trader/execution/dispatch.py", "SCOPE-TRADE", "calls submit_order",\n          "ARCHITECTURE AR-P-05", "E0 mutation only"),\n)'
rows = [candidate('P5-E0-M01', scope_name, scope_old, scope_new,
    'tests/architecture/test_tripwires.py::test_phase_5_opens_exactly_its_named_homes_without_a_grant',
    'E0/PLAN1030: no SCOPE-TRADE row before the owned write implementation.',
    'Exact planned fault: append one actual Grant; the primary asserts empty before file existence/stale-grant checks.')]
sim = 'src/trader/adapters/sim/__init__.py'
sim_base = (WT / sim).read_text(encoding='utf-8')
rows.append(candidate('P5-E0-M02', sim, sim_base, sim_base + "\nWRITE_TABLE = (('POST', '/fapi/v1/batchOrders'),)\n",
    'tests/security/test_write_path_confinement.py::test_the_core_write_builder_table_is_empty_before_e8',
    'E0/AMD5: core builders empty; batchOrders is never an allowed write.',
    'Exact planned batchOrders WRITE_TABLE payload, in an existing E0-owned empty package. Source-text oracle reads full mutated file; no fake new producer or import claim.', 'source_text'))
toml_source = (WT / 'pyproject.toml').read_text(encoding='utf-8')
for mid, cid, old_value, new_value, reason in (
    ('P5-E0-M03', 'AR-P-05-DISPATCH', '"trader.store", ', '', 'dispatch fixture must refuse trader.store'),
    ('P5-E0-M04', 'AR-P-05-GUARD', '["trader.risk"]', '["trader.config"]', 'Guard fixture must refuse trader.risk'),
):
    start = toml_source.index('[[tool.importlinter.contracts]]\nid = "' + cid + '"')
    next_block = toml_source.find('[[tool.importlinter.contracts]]', start + 1)
    block = toml_source[start:next_block if next_block != -1 else len(toml_source)]
    assert block.count(old_value) == 1
    rows.append(candidate(mid, 'pyproject.toml', block, block.replace(old_value, new_value, 1),
        'tests/architecture/test_import_contracts.py::test_violating_fixture_breaks_exactly_its_contract[' + cid + ']',
        'E0/PLAN1032-1033: ' + reason,
        'Guard-removal causal mutation. The unchanged ordinary test injects EXACT planned import in the named future fixture. Only native policy is weakened, making that graph KEPT; primary requires BROKEN. No historical injected-fault kill donated.', 'metadata'))
broad_node = next(node for node in tree.body if isinstance(node, ast.Assign)
                  and any(isinstance(t, ast.Name) and t.id == '_BROAD_EXCEPTIONS' for t in node.targets))
exec_source = (WT / exec_name).read_text(encoding='utf-8')
broad_old = ast.get_source_segment(exec_source, broad_node)
rows.append(candidate('P5-E0-M05', exec_name, broad_old, '_BROAD_EXCEPTIONS = frozenset()',
    'tests/architecture/test_exec_static.py::test_a_crash_cannot_be_swallowed',
    'E0/PLAN1034: BaseException catch ban may not disappear.',
    'Exact ban removal; bare except remains banned. Baseline has4 cases; direct/aliased BaseException must actually fail the unchanged named call assertion.'))
mutation_plan = save('mutation-proposal.json', {
    'status': 'ROOT_REVIEW_REQUIRED_NOT_EXECUTED', 'source_head': 'ROOT_CHECKPOINT_PENDING',
    'mutations': rows, 'unique_planned_faults': 5, 'actual_executions': 0, 'actual_kill_credit': 0,
    'strict_classifier_unchanged': True, 'existing_validated_driver_rebind_by_root': True,
})

future = [
    'trader.adapters.binance.' + name for name in ('trade_face', 'trade_endpoints', 'user_stream', 'recon_reads', 'license')
] + ['trader.execution.' + name for name in ('dispatch', 'emergency', 'ejournal', 'volatile', 'guard', 'oms')] + [
    'trader.sys.control.emergency_mode', 'trader.admin.api']
future_status = {name: (WT / 'src' / (name.replace('.', '/') + '.py')).is_file()
               or (WT / 'src' / name.replace('.', '/') / '__init__.py').is_file() for name in future}
gate = WT / 'src/trader_safebox/data/allowlist'
gate_files = sorted(str(p.relative_to(WT)) for p in gate.glob('*.json')) if gate.is_dir() else []
assert pins == {name: sha((WT / name).read_bytes()) for name in NAMES}
save('final-verification.json', {
    'status': 'SOURCE_FROZEN_STATIC_PASS_NATIVE_AND_MUTATION_ACCEPTANCE_PENDING',
    'worktree': str(WT), 'branch': 'codex/p5-e0-guardrails',
    'claim': before_receipt['claim'], 'canonical_claim': before_receipt['canonical_claim'],
    'sync': before_receipt['sync'], 'owned_source_pins': pins,
    'root_owned_paper_doc': {'path': 'src/trader/adapters/paper/__init__.py',
                             'sha256': sha((WT / 'src/trader/adapters/paper/__init__.py').read_bytes())},
    'static_exact_source_reuse': static_refs,
    'source_syntax_compilation': '8 Python ASTs; no import/execution',
    'toml': {'old_contracts': len(old_contracts), 'new_contracts': len(new_contracts),
             'added_ids': sorted(expected_ids), 'existing_delta': old_contract_delta,
             'all_noncontract_configuration_and_locks_unchanged': True},
    'legacy_read_exceptions': ['POSITION_MODE position_mode /fapi/v1/positionSide/dual',
                               'MULTI_ASSETS_MODE multi_assets_mode /fapi/v1/multiAssetsMargin',
                               'API_RESTRICTIONS api_restrictions /sapi/v1/account/apiRestrictions'],
    'legacy_signing_ast_pins_actual_equal': legacy_actual,
    'future_modules_present': future_status,
    'gate_allowlist_files_present': gate_files,
    'limitations': ['No native/pytest result donated from historical53.',
        'Absent future sources use supported native wildcard matching and explicit missing-forbidden pins; actual breaking fixtures must establish nonvacuous native behavior.',
        'No write permission/product implementation: PHASE5 grants empty; real gate allowlist and builder tables absent/empty.',
        'Future concrete gate JSON schema and egress campaign logs are not yet implemented; strict reader and synthetic refusal controls cannot substitute for E6/E7/E8/E9/E19 runtime acceptance.',
        'The four exact legacy signer holders remain E7/LX-L6/SI9 migration debt; no broad package exception added.',
        'Durable LiveAuthorization allowed under AMD3; no obsolete blanket live_authorized persistence ban.',
        'Existing P4/MV/KR/SB rules and exact earlier grants retained; no Phase4 campaign repeated.'],
    'native_plan': native_plan, 'mutation_plan': mutation_plan,
    'owned_diff': {'path': str(diff_path), 'sha256': sha(diff_path.read_bytes())},
    'no_pytest_native_git_or_network': True,
})
