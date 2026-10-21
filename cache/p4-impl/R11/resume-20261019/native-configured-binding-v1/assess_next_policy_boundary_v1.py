"""Read-only code-current next-boundary map against adopted actual968 freeze."""
from pathlib import Path
import ast
import hashlib
import json
import subprocess

ROOT = Path('C:/Users/NSDAA/CRYPTO')
HERE = Path(__file__).resolve().parent
BASE = HERE.parent
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
freeze_path = HERE / 'actual148-before-v1.json'
freeze = json.loads(freeze_path.read_text())
assert len(freeze['pins']) == 968
assert all(sha(ROOT / p) == value for p, value in freeze['pins'].items())
assert all(sha(Path(p)) == value for p, value in freeze['shared_memory_pins'].items())
interesting = {'EvaluationPolicy', 'GatePolicy', 'OperatingFacts', 'VenueOperatingFacts', 'FundingSample', 'BracketTable', 'LiquidityFacts', 'GuardLeverageBound', 'RiskObservation', 'PreviewPacket', 'RiskEngine'}
calls = {name: [] for name in sorted(interesting)}
count = 0
for path in sorted((ROOT / 'src/trader').rglob('*.py')):
    tree = ast.parse(path.read_bytes())
    count += 1
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            name = node.func.id if isinstance(node.func, ast.Name) else node.func.attr if isinstance(node.func, ast.Attribute) else None
            if name in calls:
                calls[name].append({'path': path.relative_to(ROOT).as_posix(), 'line': node.lineno})
engine = ast.parse((ROOT / 'src/trader/risk/engine.py').read_bytes())
kind = next(n for n in engine.body if isinstance(n, ast.ClassDef) and n.name == 'RiskEngine')
methods = {n.name: n.lineno for n in kind.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
assert set(methods) == {'__init__', 'dry_run', 'feasibility', '_preview'}
guard = ast.parse((ROOT / 'src/trader/risk/paper_guard.py').read_bytes())
owner = next(n for n in guard.body if isinstance(n, ast.ClassDef) and n.name == 'PaperGuardOwner')
guard_methods = {n.name: n.lineno for n in owner.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
source_names = ('src/trader/risk/engine.py', 'src/trader/risk/inputs.py', 'src/trader/risk/memory_store.py', 'src/trader/risk/paper_config.py', 'src/trader/risk/paper_guard.py', 'src/trader/risk/virtual_account.py', 'src/trader/admin/ctl/virtual_account.py', 'src/trader/admin/ctl/market_source.py', 'src/trader_domain/risk_ports.py', 'src/trader_domain/risk_evaluate.py', 'src/trader_domain/risk_replay.py', 'src/trader_domain/risk_state.py', 'src/trader_domain/quality_publication.py', 'src/trader_domain/market_source.py', 'src/trader/marketdata/publisher.py', 'src/trader/marketdata/state.py')
memos = ('next-native-configured-binding-review-01a16039-v1.json', 'next-engine-scope-review-01a15df5.json', 'native-quality-time-next-review-01a15df5-v1.json', 'temporal-compiler-concrete-root-disposition.json', 'state-producer-seams-review.json', 'next-guard-source-root-api-freeze-v1.json')
result = {
    'schema': 'same-r11-post-configured-binding-next-policy-boundary-code-current-v1',
    'status': 'READ_ONLY_CACHE_ASSESSMENT_NOT_CODE_CLAIM_OR_ACCEPTANCE',
    'reviewer': '/root/r11_feasibility',
    'actual_epoch': {'head': freeze['head'], 'source_files': 968, 'actual_adopted6': True, 'actual148_status': 'RUNNING when assessment prepared; source holds match actual148 freeze', 'full_current_component_gate': 'Pending after actual focused checks/source checkpoint; historical whole12f is accepted only for its old bytes', 'actual148_freeze_sha256': sha(freeze_path)},
    'reconcile_completed_work': [
        'Historical minimum feasibility and dry_run are implemented in RiskEngine; never redo that component or infer missing minimum support from old memos.',
        'Actual new _fee_association now invokes held _check_risk_model before held _check_fee_model and combines risk/fee final-current checks. Full selected limits/status/families/method/fundingintervals/eight direct controls now bind to actual configured source; old missing-config-association finding is closed in adopted bytes, pending its own full gate.',
        'Canonical context Decimal values compare exact finite numeric values without tolerance, while actual original/active native source selection and model storage/leaf identity remain strict. Do not restore representation-sensitive context rejection or weaken original-source guards.',
        'Existing PaperGuardOwner already creates, owns, reads and closes one original offline native guard with exact source book/profile/account/clock association. Reuse it; do not implement another guard getter/profile or live substitute.',
        'Native StageA already authenticates its original method, derived series/mapping and final original clock/root; its returned NativeStageA is historical factual data, not a whole native RiskInputs/EvaluationPolicy or ENTRY capability.'
    ],
    'actual_engine_and_compiler': {
        'RiskEngine_methods_from_actual_AST': methods,
        'public_contract': 'risk_ports.py368 defines RiskGate.evaluate/dry_run/recheck/feasibility; concrete RiskEngine supplies only two historical read methods plus private preview. No evaluate/recheck production method exists in this class.',
        'source_implementation': 'PreviewSource is a protocol; PreviewPacket contains caller policy/limits/inputs. Current src/trader constructor scan below finds no production PreviewPacket or EvaluationPolicy/GatePolicy builder. Using that port for executable approval would grant unowned caller data authority.',
        'native_StageA_boundary': 'admin/ctl/market_source.py_configuration1182 returns only selected.method and existing Settings; collect_stage_a returns series, decisionbars, mappings, clock, method and derived. It does not construct full RiskInputs or policy.',
        'existing_transaction_primitives': 'MemoryRiskRepository has admission(book), exact request lookup/duplicate branch, full V2 replay/independent financial verification and atomic audit/context/state/H1/cash commit. These are reserve-only primitives, not an executable façade, nonflat account feed, dispatch lifecycle or recheck replacement.'
    },
    'smallest_available_next_binding_boundary': {
        'name': 'Bind original initial PAPER/SIM guard context to its actual fixed guard owner at positive memory publication',
        'observed_static_gap': 'memory_store.py973-1037 binds configured fee/risk operands but never looks up _paper_guards or matches policy.ceiling, policy.guard and policy.guard_origin to the actual active guard source. _paper_guards currently appears only in construction/accessor. This is source-read evidence, not a newly executed exploit.',
        'why_bounded': 'The native guard data and owner already exist, and actual SIM positive fixture has already used its own native guard under real derive/evaluate/verify. A private source match can close this one remaining available policy source association without inventing missing market/operating/funding/69 facts or a partly complete policy DTO.',
        'retain_initial_limit': 'paper_guard.py1050-1104 anchors original audithead/book revision/states/ledger/cash. Any financial predecessor change makes the initial guard unavailable. Preserve that boundary; do not reset/reseed/refresh it or call this an evolving nonflat guard. Exact duplicates must still return the original receipt before source reads; valid reductions keep their bypass.',
        'candidate_production_paths_if_root_later_claims': ['src/trader/risk/paper_guard.py', 'src/trader/risk/memory_store.py', 'src/trader/admin/ctl/virtual_account.py only required fixed native method/helper inventory additions'],
        'candidate_test_scope_if_root_later_claims': ['NEW tests/unit/ctl/test_native_guard_policy_binding.py', 'tests/unit/ctl/test_native_risk_policy_binding.py only its positive helper using actual guard in PAPER as already in SIM', 'tests/unit/ctl/test_paper_fee_wiring.py only native fixture guard projection with all economics retained', 'tests/unit/ctl/test_stage_a_wiring.py only retained-reservation fixture guard projection with all47 original controls retained'],
        'design_constraints': [
            'Add only held original private matcher/current operations through the actual registered PaperGuardOwner; no public root/custody token/native bool/new policy field/complete marker or another source store.',
            'Match existing checked complete mathematical context ceiling/facts/origin to actual same-book active payload and original native binding. Existing guard_wire codec/hash and strict typed original copier are available; verify exact context codec semantics before choosing a comparison, rather than guessing Decimal representation or weakening source metadata.',
            'Capture whole graph/profile/origin/clock/config/financial predecessor off-lock. Under final publication lock, recheck only fixed held descriptors, finite leaf identities/scalars and original source/current predecessor. No wire encode/hash/copier/loader/clock/validator callback or history walk under the lock.',
            'Source closed/missing/foreign/unavailable or changed original/active data refuses positive publication; real winner changes remain Stale. Native original fact timestamps/profile creation bracket and origin hash remain original, with no current offset or now stamp.'
        ],
        'meaningful_validation_if_claimed': [
            'Genuine native PAPER and SIM positives with own account/actual guard/config/T and actual raw-bar derive+evaluate+independent verify; retain q1/P100/cash100.05/no doubledebit/WorkingLimits unchanged oracles.',
            'Separately financially valid but mismatched guard field/ceiling/origin/hash/book data must fail source match without root/audit/H1/cash publication. First prove independent financial verification, so no upstream refusal masks the source check.',
            'Observe real source checks and mutate original/active source storage or substitute held matcher/current/helper early and late; prove donated call never runs and final winner unchanged. Preserve exact duplicate and minimal reduction branches.',
            'After a real first commit the initial financial anchor closes: a novel second increase cannot reuse the old guard. Do not loosen that failure to simulate a nonflat account producer. Existing original payload remains readable historical data only.',
            'Focused meaningful old controls plus new source/fixture statics and actual import origins; then one full authoritative gate after root claim, adoption review and committed published freeze. Reuse unchanged original68 domain byte evidence.'
        ]
    },
    'why_full_policy_evaluate_recheck_still_not_next_small_method': [
        'Full RiskInputs still lacks native OperatingFacts/VenueOperatingFacts, predicted+last funding, complete bracket/liquidity/guard-leverage and some schedule/integrity/open-move evidence. Absence of direct constructors is a bounded AST finding below, not proof that a protocol or raw adapter DTO supplies these inputs.',
        'VirtualAccount.account currently returns only original genesis.account. No common evolving AccountState/PaperAccount/fills/fee/funding ledger exists; the initial guard intentionally expires when its financial predecessor changes.',
        'LegacyQualityTime.judgment_utc_ns remainsNone and current listings retain HOST_UTC_UNMAPPED. publisher.run_pass reads now before visiting live raw inputs and later clock reads; cannot assign a later offset/now to that earlier judgment. Reuse existing detailed frozen-raw native quality-time design, which requires a genuine new producer path and coherent hysteresis predecessor, not a one-field timestamp patch.',
        'Actual evaluate_trips/RiskObservation is pure and not coordinated by the application. Defaults such as empty outcomes/False data_bad/True reconciled are not source evidence. 18P is conditional real P01-P18 invocation/noninvocation inside69=38T+4A+18P+9K, not selected settings or an empty tuple.',
        'Eventual evaluate must use the shared book lease, real complete same-root source compiler, correct actual single consumed BarClock pair from adopted source-read contract, real prelude on copies, independent L0 verification and audit/context/state/H1/full-cash commit before payload.',
        'Eventual recheck needs separate revision/reservation replacement semantics and actual never-dispatched/terminal reconciliation facts. Re-running evaluate hits original duplicate receipt or double counts old exposure; dispatched/working/unknown exposure cannot be released on a smaller/rejected new verdict.'
    ],
    'quality_source_alternative_parallel_preparation': 'The existing native-quality-time-next-review remains the next genuine missing producer prerequisite for a complete policy compiler. It is larger than the finite available guard-context match, and can be prepared cache-only in parallel. Freeze every raw operand before original M0/U/M1; retain full owned clock interval/sample/uncertainty and original M1 reference, preserve legacy bytes, coherent hysteresis and unavailable UTC when not established. No currentness/ENTRY claim follows from structural time records.',
    'bounded_AST_constructor_scan': {'root': 'src/trader', 'python_files': count, 'pattern': 'Only direct Call whose function is Name or Attribute with these exact type names. No source execution; no claim about arbitrary dynamic aliases/metaprogramming.', 'calls': calls},
    'actual_guard_owner_methods_AST': guard_methods,
    'source_pins': {p: sha(ROOT / p) for p in source_names},
    'prior_read_memo_pins': {p: sha(BASE / p) for p in memos},
    'scope': 'Cache read-only map only, no new implementation, test/diagnostic execution, tracked/docs/memory/router/account/Git mutation, product import, new claim or acceptance. Root owns next scope/claim after current actual/full gates.'
}
assert all(sha(ROOT / p) == value for p, value in freeze['pins'].items())
assert all(sha(Path(p)) == value for p, value in freeze['shared_memory_pins'].items())
out = BASE / 'next-policy-source-boundary-code-current-01a16039-v1.json'
assert not out.exists()
out.write_text(json.dumps(result, indent=2) + '\n')
print(json.dumps({'receipt': str(out), 'sha256': sha(out), 'actual968_same2_unchanged': True, 'direct_constructor_calls': calls, 'recommended_smallest_available_boundary': result['smallest_available_next_binding_boundary']['name'], 'scope': 'read-only/cache only; no claims or code'}))
