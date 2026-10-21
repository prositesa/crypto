"""Cache-only source/API proposal. No product imports or runtime checks."""
from pathlib import Path
import ast
import hashlib
import json
import runpy

ROOT = Path('C:/Users/NSDAA/CRYPTO')
HERE = Path(__file__).resolve().parent
BINDING = HERE.parent / 'native-configured-binding-v1'
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()


def ast_definitions(path):
    tree = ast.parse(path.read_text(encoding='utf-8'))
    rows = {}
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            rows[node.name] = {'line': node.lineno, 'end_line': node.end_lineno}
            if isinstance(node, ast.ClassDef):
                rows[node.name]['methods'] = {
                    member.name: {'line': member.lineno, 'end_line': member.end_lineno}
                    for member in node.body
                    if isinstance(member, (ast.FunctionDef, ast.AsyncFunctionDef))
                }
    return rows


def main():
    output = HERE / 'guard-association-source-api-proposal-01a16039-v1.json'
    assert not output.exists()
    freeze_path = BINDING / 'whole-before-01a16039.json'
    assert sha(freeze_path) == 'b240fa1107de7394322b0c99ba37510782e28d0d0eb0fcceec42e57082002336'
    freeze = json.loads(freeze_path.read_text())
    observer = runpy.run_path(str(BINDING / 'observe_whole_freeze_v1.py'), run_name='source_metadata_only')
    pins, memories = freeze['pins'], freeze['shared_memory_pins']
    extra = freeze['ignored_extra_file_pins_hash_only_no_config_content']

    def unchanged():
        assert len(pins) == 968 and len(memories) == 2
        assert all(sha(ROOT / p) == value for p, value in pins.items())
        assert all(sha(Path(p)) == value for p, value in memories.items())
        assert observer['inventory']() == set(pins) | set(extra)
        assert all(sha(ROOT / p) == value for p, value in extra.items())
        assert observer['git']('rev-parse', 'HEAD') == observer['git']('rev-parse', 'origin/main') == freeze['head']
        assert observer['git']('status', '--porcelain') == ''

    unchanged()
    production = [
        'src/trader/risk/paper_guard.py',
        'src/trader/risk/memory_store.py',
        'src/trader/admin/ctl/virtual_account.py',
    ]
    existing_tests = [
        'tests/unit/ctl/test_native_risk_policy_binding.py',
        'tests/unit/ctl/test_paper_fee_wiring.py',
        'tests/unit/ctl/test_stage_a_wiring.py',
    ]
    new_test = 'tests/unit/ctl/test_native_guard_policy_binding.py'
    read_dependencies = [
        'src/trader/risk/paper_config.py',
        'src/trader/risk/virtual_account.py',
        'src/trader_domain/guard_wire.py',
        'src/trader_domain/contract_family.py',
        'src/trader_domain/risk_replay.py',
        'src/trader_domain/risk_inputs.py',
        'src/trader_domain/risk_ceilings.py',
        'src/trader_domain/risk_records.py',
        'tests/unit/ctl/test_paper_guard_wiring.py',
        'tests/unit/ctl/test_native_risk_config_source.py',
        'tests/unit/ctl/test_paper_config_wiring.py',
        'tests/unit/risk/test_memory_store.py',
    ]
    assert not (ROOT / new_test).exists()
    definitions = {p: ast_definitions(ROOT / p) for p in production + read_dependencies}
    test_originals = {}
    for p in existing_tests:
        tree = ast.parse((ROOT / p).read_text(encoding='utf-8'))
        assertions = [ast.dump(n, include_attributes=False) for n in ast.walk(tree) if isinstance(n, ast.Assert)]
        tests = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name.startswith('test_')]
        test_originals[p] = {
            'sha256': pins[p],
            'all_assertions_count': len(assertions),
            'all_assertions_ast_sha256': hashlib.sha256(json.dumps(assertions).encode()).hexdigest(),
            'test_function_names': [n.name for n in tests],
            'test_function_and_decorators_ast_sha256': hashlib.sha256(json.dumps([ast.dump(n, include_attributes=False) for n in tests]).encode()).hexdigest(),
        }

    result = {
        'schema': 'same-r11-native-initial-guard-association-source-api-proposal-v1',
        'status': 'CACHE_PROPOSAL_ONLY_NO_PROTOTYPE_OR_ACTUAL_CLAIM_OR_ACCEPTANCE',
        'reviewer': '/root/r11_feasibility',
        'published_epoch': {'head_origin': freeze['head'], 'source_count': 968, 'memory_count': 2, 'snapshot_inventory_count': 969, 'freeze_sha256': sha(freeze_path)},
        'current_gate': {'label': 'R11-CONFIGURED-BINDING', 'run': 'run-0001', 'status': 'RUNNING when proposal made; no partial raw was read', 'expected_passes_each_leg': 24109, 'acceptance_claimed': False},
        'prior_assessment': {'path': str(HERE.parent / 'next-policy-source-boundary-code-current-01a16039-v1.json'), 'sha256': sha(HERE.parent / 'next-policy-source-boundary-code-current-01a16039-v1.json')},
        'observed_gap': 'Actual memory positive binding now covers full configured risk and fees, but never reads _paper_guards or associates the checked ceiling/guard/origin with the existing native guard owner. Static gap only; no exploit or runtime outcome newly executed.',
        'read_operations_already_present': [
            'PaperGuardOwner.capture checks the original control guard, fixed registered owner/root, and _view; copies through held historical native copier.',
            'ceilings and facts add _view ACTIVE and original activation checks, then copy only already retained original values. These are historical factual reads; they do not invoke a post-finalizer initial validator or renew timestamps.',
            '_view/_current_reason already closes current availability on configuration closure/replacement or audit-head/book-revision/states/ledger/cash predecessor change. Preserve these complete original functions.',
            'There is no PaperGuardOwner.read method. The actual three read operations above must be reused, without adding another public getter or profile factory.',
        ],
        'lifecycle_observation': [
            '_NativePaperConfiguration.validate and validate_guard are for the still-live COMPLETE invocation; validate rejects the native finalized False/ENDED source. Initial guard _binding_current checks every original link and likewise rejects the legitimate finalizer transition.',
            'build_virtual_account_runtime returns a runtime in try and ALWAYS executes the held finish_native closure in finally; the original closure writes only alive=False and stage=ENDED. Genuine post-build source matching therefore cannot call the initial validators or initial _binding_current.',
            'Do not change _binding_current, _checked_load, _native_validate, validate_guard, existing finalizer, existing availability reads, _initial_financial_current or _current_reason. False/ENDED alone is never source ownership, a successful-build receipt or authority.',
        ],
        'proposed_exact_scope_only_if_root_later_claims': {'production3': production, 'existing_test_fixture3': existing_tests, 'new_test1': new_test, 'total_paths': 7, 'current_actual_claim_extended': False},
        'private_cutset_design': {
            'source_of_authority': 'Only the exact registered PaperGuardOwner of the current repository/book and its actually installed _GuardActive produced by the held original prepare/publish chain. Never accept a caller guard record, caller root, copied source, fresh unavailable owner, or foreign ended native producer as a cutset.',
            'initial_capture': 'Extend existing private _PreparedAssociation with finite native tuples using existing _RiskSlotSnapshot/_NativeStorage/_NativeIdentityLink shapes, no new public or policy DTO. Capture off-lock inside existing _prepare, after existing original validation and private/public copies, before final existing composition/current checks. Capture actual original load/genesis PaperAccount/profile and the private payload profile/facts/origin. Histories retain tuple identity; do not traverse configuration history for final CAS.',
            'successful_install_only': 'The existing successful _publish_initial branch installs that exact prepared association into _GuardActive. A failed/unavailable/stale preparation never gains an active association. No new owner, store, token, renewal, root reset or account mutation. Bind active.registration, active.prepared_association, owner._load/_binding/_prepared, private payload and same original genesis/configuration to that successful construction; exact field checks precede any encoder or collaborator.',
            'retained_source_lifecycle': 'Add a separate held private retained-cutset checker; initial _binding_current stays unchanged. It receives only the actual successful private association, retains exact load descriptors/producer storage/type/native composition and original identity-link records, requires the same original producer completion pair expected True/COMPLETE -> current False/ENDED exactly once each, and all other original links byte/identity exact. Pair recognition occurs only after actual owner/active/registration/prepared association proof, and is not a generic completion capability.',
            'strict_graph_at_CAS': 'Capture and recheck original C-slot descriptors/value identities, exact BaseModel dictionaries/field sets/extras/private metadata and fixed known typed mapping/tuple leaves. Reject foreign/non-string storage keys before hashing/equality. All required original and private graph leaves, profile event/time, account and origin fields remain strict identities/representations. MappingProxyType private copies and native schemas are checked before access. No arbitrary donor equality/getattr/hash callback. The check walks only its finite private captured rows and fixed original source links, never current histories or an untrusted new graph.',
            'context_match_off_lock': 'Add held private _check_guard_model(root, ceiling, guard, origin) and _guard_current(root, private_association) operations on the existing owner. Require exact current ceiling/facts/origin types and complete declared fields. After source/cutset checks, compare full existing canonical wire bytes for ceiling and guard to the unchanged private activation payload, plus all GuardOrigin fields (book/source/virtual_account_hash/canary_source/canary_other_venues). Recheck the source/cutset after this off-lock work and at final CAS. No GR1 rerun, profile rebuild, clock/loader/HTTP read, new timestamp or guessed freshness is necessary.',
            'canonical_reason': 'risk_replay._Policy.of serializes full ceiling/guard using guard_wire.encode and restores with decode. guard_wire uses the existing canonical Decimal decimal_text and finite strict reader. Full wire equality therefore preserves exact finite financial values while canonicalizing Decimal scale, with no tolerance. It also binds hashes, versions, sequence, original timestamps, every mapping and all switches. Native original/private cutset identity guards remain separate and stricter; do not reuse or broaden the risk-context numeric helper.',
            'memory_wiring': 'Retain original held private guard matcher/current functions in the existing private commit closure. Keep duplicate lookup, pending-genesis check, full replay/financial proof/audit/H1/cash preparation and final linearization order. For native PAPER/SIM executable positives only, after held risk match and before existing held fee check, require actual same-book guard owner and check its context. Existing fee check remains last so existing late-return traces still cover mutation of all sources. Carry private guard association beside current risk/fee association into final bounded current predicate. No public commit ABI or context/domain schema change.',
            'availability_and_winners': 'Missing/unavailable/closed/foreign or pre-finalized source refuses positive publication. A real competing root winner remains Stale through existing final CAS, never automatic rebase. Exact duplicates return the original receipt before source reads, including after guard becomes unavailable. Minimal valid reductions/rejections remain source-free. After first real financial commit the original initial guard becomes unavailable; a novel second increase cannot reuse it. Preserve historical values and source timestamps, no renewal/nonflat claim.',
            'native_inventory': 'Only add the private method/helper/association-field names actually required by this candidate to existing fixed native composition inventories. No broader source graph exemption or source lifecycle change. The existing private _PreparedAssociation layout addition is intentional and must be included in both original class guards and native inventory.',
        },
        'meaningful_new_test_matrix': [
            'Genuine finalized PAPER and SIM positives from normal actual runtime factory. Real raw-bars derive, evaluate and independent verify before commit; own book/account/configured method/eight controls/fees/T/native guard/ceiling/origin. q1, P100, cash100.05, unchanged WorkingLimits and no double debit or original time changes.',
            'Financially valid declared guard mismatch siblings: harmless higher headroom/small cap change with correct recomputed declared hash, guard sequence/time/origin field changes where independently valid, full extra field mismatch not consumed by financial L0. Require approval+verify BEFORE source submission; if a candidate mismatch fails financial validation, preserve diagnostic and choose another meaningful valid control, never weaken financial assertions.',
            'Fresh unavailable repository/owner and public copied genuine guard cannot become native; foreign genuine finalized runtime cannot satisfy current owner/root/registration. A False/ENDED foreign producer and mixed/premature lifecycle values confer no authority. Original link and source-profile mutations are independently refused.',
            'Original/private source mutation BEFORE and AFTER real matcher: exact slot replacement, BaseModel dictionary leaf change, origin or nested guard field change, mapping replacement, and equally changed original/private operands where retained original cutset must detect it. Full financial unit first; no root/audit/H1/cash publication.',
            'Matcher/current/helper donation BEFORE and AFTER actual matcher. Never invoke donated function/classmethod/descriptor; use original held return trace, assert called==[] and actual root unchanged or real winner retained. No mocked source success.',
            'Real guard close and real configuration close during preparation preserve winner and yield Stale. A prior actual reducing audit causes original financial-anchor unavailability. A first actual positive commit closes availability, exact duplicate still succeeds without source calls, and a novel independently verified second increase cannot reuse old original guard. Do not repair by reanchoring/reseeding.',
            'Existing source-free minimal reductions and generic legacy repository controls remain valid; explicitly synthetic management fixtures remain negative-only. Actual current post-finalizer capture/facts/ceilings historical behavior remains unchanged.',
        ],
        'fixture_migration_and_AST_requirements': [
            'Only the three existing positive fixture seams listed above project their own native guard in PAPER as already done for SIM. Include original native guard facts time in synthetic decision retiming maximum; never retime native data. Require availability/own-book/origin/native time prerequisites before using original payload.',
            'Retain all original assertions/decorators/test names, full financial approval/verification and expected q/cash/limit outcomes. Fee helper and StageA original selected method/ewma.hex/limit prerequisites remain. Re-derive new declared method fixtures with normal derive, never relabel DerivedInputs.',
            'Prepare AST normalization proof for only declared fixture reads/projection/time maximum, preserving whole other modules/all original assertions. Existing source initial/current/availability functions must AST-match original exactly; expected changed existing source defs are only private association layout, _prepare finite cutset capture and memory association/held current plumbing plus native inventory.',
        ],
        'proposed_validation_after_review': [
            'Cache prototype only after root accepts concrete API/scope. Normal isolated immutable Linux snapshot with exact published actual968 input, only declared candidate7 overlays, normal package imports and unchanged4GiB/network-none. No source hooks or alternate import class authority.',
            'One genuine finalized PAPER first-case with --tb=line may precede all focused cases to make any failure diagnosable without huge pytest repr. Preserve all RED/SIGKILL/raw reports and four-GiB cap; no weakened proof/oracles.',
            'New tests plus existing configured binding38, fee28, native getter35, StageA47, and original native guard wiring case-count determined from actual AST before execution. Source/test Ruff, format, strict mypy shadow, whole AST/default proofs and independent peer/raw audits. No repeat of unchanged original68 domain comparator.',
            'Only after reviewed cache source/runtime and root published exact claim, adopt exact candidate bytes and run focused actual once. Root then source checkpoint commit/sync and one fresh whole authoritative gate; the current running configured-binding gate has no guard prototype acceptance.',
        ],
        'not_solved_by_this_boundary': 'No full executable RiskEngine.evaluate/recheck, complete69/18P/native quality UTC/compiler, evolving nonflat account, durable orders/protection lifecycle, ENTRY/signing/LIVE or router authority. Initial guard is deliberately finite and expires after financial predecessor change.',
        'read_source_sha256': {p: pins[p] for p in production + existing_tests + read_dependencies},
        'actual_definition_locations': definitions,
        'original_test_AST_pins': test_originals,
        'product_imports_or_test_runs': False,
        'actual_source_docs_memory_git_router_account_writes': False,
        'current_source968_same_memory2_inventory969_exact_before_and_after': True,
        'helper_sha256': sha(Path(__file__)),
    }
    unchanged()
    output.write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({'receipt': str(output), 'sha256': sha(output), 'scope_paths_if_later_claimed': 7, 'source968_same2_inventory969_exact': True, 'cache_proposal_only': True}))


if __name__ == '__main__':
    main()
