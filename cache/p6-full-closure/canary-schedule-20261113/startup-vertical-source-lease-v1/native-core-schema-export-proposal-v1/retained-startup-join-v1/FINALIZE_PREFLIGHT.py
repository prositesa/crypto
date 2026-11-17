from pathlib import Path
from datetime import datetime, timezone
import ast
import hashlib
import json
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
E = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/native-core-schema-export-proposal-v1'
J = E / 'retained-startup-join-v1'
W = R / '.claude/worktrees/wf_716d3a0b-6d1-1'
F = E / 'proposal/freeze-v1'

def sha(raw):
    return hashlib.sha256(raw).hexdigest()

def read(path):
    return json.loads(path.read_text(encoding='utf-8'))

def pin(path):
    raw = path.read_bytes()
    return {'path': str(path), 'sha256': sha(raw), 'bytes': len(raw)}

def git(*args):
    return subprocess.run(['git', *args], cwd=W, capture_output=True, check=True).stdout.decode('utf-8').strip()

def put(name, data):
    path = J / name
    assert not path.exists(), name
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    return pin(path)

start = read(J / 'METADATA_START.json')
current = read(J / 'CURRENT_PUBLIC_INPUTS.json')
boundary = read(J / 'JOIN_BOUNDARY_INPUTS.json')
old = read(F / 'MANIFEST.json')
before_head = git('rev-parse', 'HEAD')
names = list(boundary['selected_public_paths'])
index = {}
for line in git('ls-files', '--stage', '--', *names).splitlines():
    info, name = line.split('\t', 1)
    mode, oid, stage = info.split()
    assert stage == '0' and not oid.startswith('007735'), 'public input metadata refusal'
    index[name] = {'mode': mode, 'index_oid': oid}
after = {}
for name, row in boundary['selected_public_paths'].items():
    if not row['tracked_current']:
        assert name not in index, (name, 'metadata-presence-drift')
        after[name] = {'tracked_current': False, 'same_before': True, 'bytes_read': False}
        continue
    assert index[name] == {k: row[k] for k in ('mode', 'index_oid')}
    raw = (W / name).read_bytes()
    assert sha(raw) == row['sha256'], (name, 'physical-selected-drift')
    assert raw == (J / 'before/currentP5' / name).read_bytes()
    dirty = git('status', '--porcelain', '--untracked-files=no', '--', name)
    assert dirty == row['selected_dirty']
    after[name] = {'sha256': sha(raw), 'index_oid': index[name]['index_oid'], 'selected_dirty': dirty, 'same_before': True}
assert git('rev-parse', 'HEAD') == before_head
delta = git('diff', '--name-only', current['source_HEAD'], before_head, '--', *names).splitlines()
assert not delta

frozen_receipts = {}
for name, expected in {
    'CHECKPOINT.json': '26514d580bdd1d493754e93a2dd03916a4a9ce17d6baeb0f0e87e3b7567e1834',
    'MANIFEST.json': '85c52c1eb9a1118be3fd559c55b2815b018e81b7d2b694c8d7a0b9b3a9b53996',
    'SOURCE_PROOF.json': '9113747d8ee0b06839c2043041af69ee50cdc09ae9cbb852bd522019fe9af1f6',
}.items():
    frozen_receipts[name] = pin(F / name)
    assert frozen_receipts[name]['sha256'] == expected
snapshots = []
for name, stages in old['snapshots20'].items():
    for stage, entry in stages.items():
        if entry is None:
            continue
        raw = (F / stage / name).read_bytes()
        assert sha(raw) == entry['sha256'] and len(raw) == entry['bytes'], (stage, name, 'old-freeze-drift')
        snapshots.append({'stage': stage, 'path': name, 'sha256': sha(raw)})
review = pin(E / 'independent-review-v1/SOURCE_REVIEW.json')
assert review['sha256'] == '0151d1a73fe3189d96b8ac47578a785670a1b876a96200fe21c9a40cafc18f37'
effective = {}
for name, entry in start['effective'].items():
    raw = (R / name).read_bytes()
    observed = sha(raw)
    assert observed == entry['current_sha256'], (name, 'effective-amendment-drift')
    assert raw == (J / 'metadata-before/effective' / name).read_bytes()
    effective[name] = entry | {'after_sha256': observed, 'same_start': True}

selectors = {}
for name in ('tests/unit/service/test_production_execution_inputs.py', 'tests/unit/service/test_app.py', 'tests/unit/service/test_execution_store.py'):
    parsed = ast.parse((J / 'before/currentP5' / name).read_text(encoding='utf-8'))
    direct = [node.name for node in parsed.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith('test_')]
    reserved = []
    literals = []
    for node in ast.walk(parsed):
        if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Attribute) or node.func.attr != 'parametrize' or not node.args:
            continue
        value = node.args[0]
        try:
            raw_names = ast.literal_eval(value)
        except (ValueError, TypeError):
            continue
        params = [item.strip() for item in raw_names.split(',')] if isinstance(raw_names, str) else list(raw_names)
        literals.append({'line': node.lineno, 'names': params})
        if 'request' in params:
            reserved.append(node.lineno)
    assert not reserved
    selectors[name] = {'actual_direct_test_functions': direct, 'literal_parametrize_names': literals, 'reserved_request': reserved, 'new_tests': 'UNWRITTEN/UNRUN; future selectors must be checked from candidate AST before runtime'}

verification = put('READONLY_AFTER_VERIFICATION.json', {
    'at': datetime.now(timezone.utc).isoformat(), 'status': 'PASS_FINITE_READONLY_BYTE_INDEX_HEAD_EFFECTIVE_AND_OLD_FREEZE_IDENTITY',
    'owner_worktree': str(W), 'HEAD_before_verification': before_head, 'HEAD_after_verification': git('rev-parse', 'HEAD'),
    'source728_selected_delta': delta, 'public_before_after': after, 'effective6': effective,
    'old_immutable_receipts': frozen_receipts, 'old_immutable_snapshot_pins': snapshots, 'independent_component_review': review,
    'selectors_current_existing_only': selectors,
    'not_acceptance': 'Metadata/bytes/AST only; no new target, product execution, static run or runtime/gate credit.'
})

requested_new = ['src/trader/sys/service/execution_bootstrap.py', 'tests/unit/service/test_production_execution_inputs.py']
before_pins = {name: boundary['selected_public_paths'][name] for name in requested_new}
landmarks = {
    'default_composition': {'path': 'src/trader/sys/service/app.py', 'lines': [207, 216], 'meaning': 'production_ports gives one original Runtime to ProductionExecutionBootstrap and AdminServerFactory'},
    'retained_preflight': {'path': 'src/trader/sys/service/execution_bootstrap.py', 'lines': [514, 559], 'meaning': 'same _preflight_job, original_preflight527, actual Core open530-539, grade540, vault543, NativePreflight544, quiesce550, closed fence557'},
    'factory_after_preflight': {'path': 'src/trader/sys/service/app.py', 'lines': [658, 689], 'meaning': 'prepare completes before original public wiring/hub and server_factory; factory captures SchemaReads current market lifetime'},
    'schema_capture_in_frozen_component': {'path': 'src/trader/sys/service/admin_composition.py', 'input': 'old frozen target', 'lines': [174, 213], 'meaning': '_AdminLifetime constructs one sameRuntime SchemaReads before requests; no read-time owner provisioning'},
    'retained_worker_retirement': {'path': 'src/trader/sys/service/execution_bootstrap.py', 'lines': [848, 922], 'meaning': 'existing preflight job reaped along with existing jobs; actual physical_reaped participates in workers_retired/disposal_ready'},
    'service_disposal_order': {'path': 'src/trader/sys/service/app.py', 'lines': [431, 510], 'meaning': 'revoke; retain/wait startup; factory.reap451; reconciliation/borrowers; bootstrap.reap482; original Store.close499 via offloop; independent vault close504'},
    'Meta_original_open': {'path': 'src/trader/store/runtime.py', 'input': 'old frozen target', 'lines': [558, 605], 'meaning': 'original Meta market settings validation/current core home, same Clock, once lifetime, failure/cleanup debt retained'},
}

preflight = {
    'at': datetime.now(timezone.utc).isoformat(),
    'status': 'PRE_EDIT_PREFLIGHT_COMPLETE_CACHE_ONLY_NO_CANDIDATE_AUTHORED',
    'goal': 'Compose genuine Meta202 S1 market metadata owner into current P5 existing retained native startup before frozen Core schema-reader lifetime capture. Schema export remains a separate Root-only read capability; NativeCore/PAPER does not call or depend on Root export.',
    'effective_owner': 'P5/Root remains physical Runtime/default-startup owner. This child has only read-only/cache proposal preflight. New exact cache code claim required before authoring; physical/development integration separate.',
    'base': {k: current[k] for k in ('physical_carrier_HEAD', 'physical_carrier_tree', 'source_HEAD', 'source_tree')},
    'owner_worktree': str(W), 'branch': 'claude/p5-primary-receiver',
    'mapping': 'Current58085839 is a docs-only descendant of current product728eb914 for all29 named public inputs, not an obsolete product revision. Current Runtimefab734 includes R16; old a130 cannot replace it.',
    'prior_component': {'receipts': frozen_receipts, 'review': review, 'scope': 'C0 frozen20 only. Current-owner/default-startup composition NOT reviewed/qualified. No rewrite of immutable proposal/freeze-v1 or its old targets.'},
    'inputs': {'start_metadata': pin(J/'METADATA_START.json'), 'current15': pin(J/'CURRENT_PUBLIC_INPUTS.json'), 'boundary29': pin(J/'JOIN_BOUNDARY_INPUTS.json'), 'after_verification': verification, 'effective6': effective, 'P5_metadata': current['metadata_read_before_source']},
    'causal_source_landmarks': landmarks,
    'minimal_new_cache_lease_paths': before_pins,
    'current_runtime_reconciliation': {
        'path': 'src/trader/store/runtime.py', 'before': boundary['selected_public_paths']['src/trader/store/runtime.py'],
        'action_after_claim': 'Apply only already-reviewed Meta owner and Core schema-read islands contextually onto currentfab734; preserve current R16 completion footer/collector/constructor-origin guards and original health/R17 methods. Never replace current file with old c369 target or Meta e557 whole file.',
        'actual_function_delta': boundary['Runtime_a130_to_R16_fab734_function_delta'],
        'inverse_required': 'Current728 base -> contextual Meta dependency -> composed current target must have whole-byte and AST inverses; exact R16 function raw/AST bodies held except explicitly claimed additions to Runtime init/close for original Meta lifetime.'
    },
    'existing_component_paths': old['snapshots20'],
    'dependency_original_Meta10': old['Meta_dependency_original10'],
    'conflicts': {
        'current_old20_base_drift': boundary['physical_old20_conflict_paths'],
        'Meta_obsolete_startup_replacement': ['src/trader/sys/service/app.py', 'tests/unit/service/test_app.py', 'tests/unit/store/test_execution_runtime.py'],
        'resolution': 'Keep old rejected/unapplied three-way conflicts as evidence. Do not integrate Meta old app or test whole files. Use current actual native callback and append genuine controls in test_production_execution_inputs.py. App/test_app/test_execution_runtime can remain byteheld.',
        'new_composed_target_pins': 'UNWRITTEN: no candidate code exists in this preflight, so no invented target SHA.'
    },
    'proposed_actual_join_contract': [
        'ProductionExecutionBootstrap.prepare original_preflight is the sole new S1 call site. Import original market_database_settings; derive exact same registered data path/busy timeout/WAL settings, use wait_for_dead_holder=True. Runtime uses genuine Meta202 original FULL provision -> fully retired provision lifetime -> NORMAL metadata writer; no new Writer, duplicate SQLite opener, caller DB path or Root SQLite.',
        'After actual Coreopen/grade, check original bootstrap revoked/closed barrier before admitting new Market work. If Core grade is BLOCKER, preserve original NativePreflight/health log/refusal and do not start Market metadata work. No schema/version constant or boolean ready substitutes for actual facts.',
        'After admission, cancellation/revocation may not stop native work. Keep the same preflight job until actual callback finishes; existing closed fence refuses publication. Do not claim zero effects for an in-flight race or introduce rollback/short-lived owner/second preflight. Existing vault state read stays after genuine startup and must not be newly consumed after revocation.',
        'NativePreflight remains original Core schema + grade + vault_state; no Market fact field, Root readiness flag, new public ABI, caller UID/authority or export dependency. Missing/malformed Market fact stays UNAVAILABLE/HOLD to Root schema reads; startup failures keep genuine primary and cleanup debt, no fake healthy or swallowed error.',
        'Do not change app resource/startup lifecycle. Same Runtime retains Meta owner and cleanup debt. Existing startup retention, Admin factory.reap/schema jobs, borrower/reconciliation retirement and original bootstrap physical reap precede offloop Runtime.close and vault close. No physical wall-clock bound invented beyond original API.'
    ],
    'scope_preservation': [
        'Current Core registry versions1/3/4/5 and PAPER2 stay exact; only genuine Meta dependency MARKET5 is added. No absent-DB version0, new default config or installed-platform assumption.',
        'R17/health/constructor/collector/R16 original guards remain. No generic matcher/source grant relaxation, new source callback seam, Candle ownership or existing financial endpoint/write/budget authority changes.',
        'Active Candle postcommit_controls lease90b381 and actualCore offloop fixture1 lease768cd remain excluded. FIRST23 7PASS16FAIL fixture entry is a separate genuine offloop retained-fixture repair, not authority to remove current product guard.',
        'P5 AMENDMENT5, S1/E4, Linux L8/L10, Q-SI3-1/A3 and B12 retain their own effective ownership/acceptance. Core-root export/Native consumers and kernel third remain separate exact leases after Native3.'
    ],
    'future_genuine_controls_to_author_only_after_claim': [
        'Actual default native prepare opens genuine Core and Market once on same Runtime/Clock/configured settings before actual Admin factory SchemaReads captures its lifetime; use original APIs and exact native facts, not a replaced factory or synthetic ready flag.',
        'Cancellation at existing vault barrier reuses same physical Core+Market owner and NativePreflight object; one original init/job, no second Coreopen/Market job; keep original current four tests and unchanged financial unavailable oracles.',
        'Hold actual Market work, cancel observer/revoke owner; no premature preflight/factory/socket/vault result; original task/job remains retained until release. Actual physical worker retirement before Store close; cancellation of cleanup observer keeps original cleanup task.',
        'Revoke after Coreopen before Market admission => zero new Market work/vault consumption; Core BLOCKER => no Market work and original refusal; midflight revocation => no accepted late result or fake ready.',
        'Actual missing/unversioned/malformed Market or genuine opener failure refuses; preserve first failure plus independent close debt, no swallowed error/absentDB0. Existing actual financial source absence remains unavailable.',
        'Current R16/footer/health/source joins are exercised by concretely affected retained startup/default tests and architecture predicates. Negative callback/class/code/currentness drift rejects before foreign effects; full current dependency qualification remains separate.'
    ],
    'review_and_gate_impact': {
        'reuse': 'Reuse frozen20 independent C0, inverses, old84 tests/wire2 proof and completed static9 evidence on exact old pins only. Do not repeat unchanged lower Meta tests/static merely to manufacture progress.',
        'new_source_only_checks_after_claim': 'Current728 contextual Runtime reconciliation + new bootstrap/test companion: actual source/AST inverse, old-body preservation, actual selectors/literal names, dependency/source-order and configured Ruff/format/strict Mypy with original typed inputs. Current HYG architecture companion stays minimal contextual append; re-read latest owner pin before applying.',
        'independent_delta_needed': 'Integrated review of new currentRuntime/retained-startup/test composition including original failure paths and cleanup; previous C0 cannot qualify mutable/new join.',
        'runtime_needed': 'Root/P5 owns exact window and archive identity. Run new/changed/failed or concretely affected retained/default native scopes, and authoritative acceptance/gates on final joined inputs. Existing fixture16 repair is separate owner; no replay of historical full46/Native44 or other unchanged GREEN without cause.',
        'acceptance_now': 'ALL NEW JOIN RUNTIME/STATIC/PHYSICAL/DEFAULT_META_JOIN/DEPENDENCY_INTEGRATION/WHOLE5_AND6 OPEN. No .3/native/Docker/import/pytest/runtime/build/SSH/network executed in this preflight.'
    },
    'preparation_failures_preserved': [
        {'kind': 'Exploratory AST report shape mismatch', 'details': 'INSPECT_JOIN stdout compared old class+function index to new function-only index; class aggregates were falsely listed as missing changes. JOIN_BOUNDARY_INPUTS corrects by excluding ClassDef, proves no removed functions and exact15changed+2new R16 helper functions. No source/test failure or acceptance credit.'},
        {'kind': 'Read-only inspection path typo', 'exit_code': 1, 'details': 'One Get-Content used J/proposal/freeze-v1/.../market_schema.py instead of E/proposal/freeze-v1. Missing path was not read. Corrected read from original immutable public target; no dependent check/readiness ran through failure. Original tool result retained in session; no protected path involved.'}
    ],
    'exact_next_step': 'Root records exact cache-only claim/release naming new2 paths plus requalification of original20 onto current728 Runtimefab734. Then author a new contextual composition subsection without altering immutable CP26514, produce new target pins and inverses, static delta, independent current-join review; physical integration requires separate P5 ownership release. No user input needed.',
    'protected_boundary': 'No read/stat/hash/copy/blob/archive of old protected OID007735 or aliases/templates; exact named public files screened by index metadata only. No full-source/context copy.'
}
result = put('PRE_EDIT_PREFLIGHT.json', preflight)
claim = put('BEFORE_EDIT_CLAIM_REQUEST.json', {
    'status': 'ROOT_COORDINATION_INPUT_ONLY_NOT_AN_AUTHORIZATION_OR_CODE_CHANGE',
    'preflight': result,
    'proposed_owner': '/root/p6_http_source cache author; P5/Root remains physical owner',
    'original_claim': 'cc5f5e49e6a1af0345c4977b8170d41a5d2e341068f11f2e7ea62da8d89eb299 original20 only',
    'exact_new2_before_pins': before_pins,
    'original20_current_before_pins': {name: boundary['selected_public_paths'][name] for name in old['snapshots20']},
    'permitted_next_target': 'NEW cache contextual current728 composition only, in separate retained-startup-join subsection after Root claim. No candidate written in PRE_EDIT task. Frozen20 remains immutable.',
    'additional_physical_or_broad_paths_requested': [],
    'app_test_app_test_execution_runtime': 'BYTEHELD proposed; genuine new default integration controls can append in new test_production_execution_inputs companion',
    'lease_exclusions': ['active Candle/privateports/financial authority', 'native_quote active actualCore fixture1', 'physicalsource/index/HF/PR/branches', 'Nativeconsumer/kernel', 'protected old7 and all aliases', '.3/native/Docker/build/imports/pytest/network/SSH'],
    'new_target_SHA': 'UNWRITTEN', 'source_readonly_verification': verification
})
checkpoint = put('CHECKPOINT.json', {
    'at': datetime.now(timezone.utc).isoformat(), 'status': 'READONLY_PRE_EDIT_PREFLIGHT_FROZEN_READY_FOR_ROOT_EXACT_CACHE_CLAIM',
    'preflight': result, 'before_edit_claim_input': claim, 'after_verification': verification,
    'boundary29': pin(J/'JOIN_BOUNDARY_INPUTS.json'), 'current15': pin(J/'CURRENT_PUBLIC_INPUTS.json'),
    'old_component_immutable': frozen_receipts, 'independent_old_component_receipt': review,
    'code_edits': 0, 'new_target': 'NONE', 'runtime_or_static_runs': 0,
    'next': preflight['exact_next_step']
})
print(json.dumps({'checkpoint': checkpoint, 'preflight': result, 'claim_input': claim, 'verification': verification, 'new2_before_pins': before_pins, 'selected_paths': len(names), 'old_snapshot_stage_entries_verified': len(snapshots), 'old20_immutable': True}, indent=2))
