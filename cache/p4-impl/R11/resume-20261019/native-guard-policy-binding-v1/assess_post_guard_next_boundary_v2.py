"""Read-only incremental refresh of the existing next-boundary map; no new lane."""
from pathlib import Path
import ast
import hashlib
import json

ROOT = Path('C:/Users/NSDAA/CRYPTO')
HERE = Path(__file__).resolve().parent
BASE = HERE.parent
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
prior_path = BASE / 'next-policy-source-boundary-code-current-01a16039-v1.json'
prior = json.loads(prior_path.read_text())
old_freeze = json.loads((BASE / 'native-configured-binding-v1/actual148-before-v1.json').read_text())
current_path = HERE / 'actual211-before-v18.json'
current = json.loads(current_path.read_text())
assert len(current['pins']) == 969
assert all(sha(ROOT / p) == value for p, value in current['pins'].items())
assert all(sha(Path(p)) == value for p, value in current['shared_memory_pins'].items())
assert all(sha(ROOT / p) == value for p, value in current['ignored_extra_file_pins_hash_only_no_config_content'].items())
old_sources = {p for p in old_freeze['pins'] if p.startswith('src/trader/') and p.endswith('.py')}
new_sources = {p for p in current['pins'] if p.startswith('src/trader/') and p.endswith('.py')}
assert old_sources == new_sources
changed = {p for p in new_sources if current['pins'][p] != old_freeze['pins'][p]}
assert changed == {'src/trader/risk/paper_guard.py', 'src/trader/risk/memory_store.py', 'src/trader/admin/ctl/virtual_account.py'}
calls = {name: [row for row in rows if row['path'] not in changed] for name, rows in prior['bounded_AST_constructor_scan']['calls'].items()}
for name in changed:
    tree = ast.parse((ROOT / name).read_bytes())
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            called = node.func.id if isinstance(node.func, ast.Name) else node.func.attr if isinstance(node.func, ast.Attribute) else None
            if called in calls:
                calls[called].append({'path': name, 'line': node.lineno})
engine_path = 'src/trader/risk/engine.py'
engine = ast.parse((ROOT / engine_path).read_bytes())
kind = next(node for node in engine.body if isinstance(node, ast.ClassDef) and node.name == 'RiskEngine')
methods = {node.name: node.lineno for node in kind.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))}
assert set(methods) == {'__init__', 'dry_run', 'feasibility', '_preview'}
quality_paths = ('src/trader_domain/quality_publication.py', 'src/trader/marketdata/publisher.py', 'src/trader/marketdata/state.py', 'src/trader/admin/ctl/market_source.py', 'src/trader/risk/inputs.py', 'src/trader_domain/risk_state.py')
assert all(current['pins'][name] == old_freeze['pins'][name] for name in quality_paths)
quality_tree = ast.parse((ROOT / quality_paths[0]).read_bytes())
legacy = next(node for node in quality_tree.body if isinstance(node, ast.ClassDef) and node.name == 'LegacyQualityTime')
judgment = next(node for node in legacy.body if isinstance(node, ast.FunctionDef) and node.name == 'judgment_utc_ns')
assert isinstance(judgment.body[-1], ast.Return) and isinstance(judgment.body[-1].value, ast.Constant) and judgment.body[-1].value.value is None
memory_tree = ast.parse((ROOT / 'src/trader/risk/memory_store.py').read_bytes())
association = next(node for node in memory_tree.body if isinstance(node, ast.FunctionDef) and node.name == '_fee_association')
assert '_paper_guards' in {node.attr for node in ast.walk(association) if isinstance(node, ast.Attribute)}
assert 'guard_check' in {node.func.id for node in ast.walk(association) if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)}
quality_review = BASE / 'native-quality-time-next-review-01a15df5-v1.json'
out = BASE / 'next-policy-source-boundary-code-current-01a16039-v2.json'
assert not out.exists()
result = {
    'schema': 'same-r11-post-guard-next-boundary-read-only-incremental-v2',
    'status': 'READ_ONLY_CACHE_ASSESSMENT_NO_NEW_SOURCE_CLAIM_OR_RUNTIME_ACCEPTANCE',
    'actual_epoch': {'head': current['head'], 'actual_source_files': 969, 'actual7_adopted': True, 'actual211_status_when_assessed': 'RUNNING; terminal root+independent audits still required', 'authoritative_whole24165_each_leg': 'PENDING after source checkpoint/publication; previous whole24109 applies only to configured-binding bytes', 'freeze_sha256': sha(current_path)},
    'prior_assessment_sha256': sha(prior_path),
    'incremental_scan': {'all_prior_src_trader_python_paths_unchanged': True, 'actual_changed_source_paths_reparsed': sorted(changed), 'all_other_source_bytes_exact_old_actual148_freeze': True, 'bounded_direct_constructor_call_map': calls, 'scope': 'Only direct Name/Attribute Call type names from the prior scan. No claim about arbitrary dynamic aliases or raw adapter observations. No full-source scan or old runtime checks repeated.'},
    'completed_available_boundary_no_recode': {
        'actual_source_finding': '_fee_association now retrieves the actual _paper_guards owner and invokes held guard_check between risk and fee matching; held final current combines fee/risk/guard. The previous available guard-context association gap is implemented in actual source18, with its acceptance still pending current actual/full gates.',
        'initial_guard_limit_retained': 'Existing initial source expires on first financial predecessor change. Its original private cutset/cell is retained from preparation; False/ENDED alone, fresh/foreign ended source or matching public records do not supply authority. No renewal, nonflat producer or reload is added.',
        'runtime_boundary': 'The successful211-case union and functional original-source causal1 ran on14/17. Final18 differs only by five CRLF-to-LF normalizations with exact whole AST and compiled code-object bytes. Actual211 runs final18; no cached18 pytest or whole acceptance is inferred.',
    },
    'actual_engine_methods': methods,
    'remaining_compiler_boundary': 'Concrete RiskEngine still implements historical dry_run/feasibility only. NativeStageA supplies authentic captured method/series/mapping/clock-derived data, not complete native RiskInputs/EvaluationPolicy. No executable evaluate/recheck façade or source-backed full69/18P compiler follows from source matching.',
    'smallest_next_genuine_missing_producer_design': {
        'name': 'Native frozen-raw quality judgment time through the existing publisher/writer/owned clock, preserving legacy semantics',
        'code_current_basis': {'legacy_judgment_utc_ns': None, 'LegacyQualityTime.judgment_utc_ns_line': judgment.lineno, 'publisher_live_read_path_unchanged': 'VerdictPublisher.run_pass390 reads now before context/live inputs; _context463 and later helpers read original live trackers/links/books/proofs/latency/hysteresis.', 'actual_quality_wrapper_not_UTC_evidence': 'admin/ctl/market_source.py262 _NativeQualityPass wraps original invocation/publish ownership only; it does not make LegacyQualityTime UTC-mapped.', 'source_listing_basis_unchanged': 'market_source.py639/654/918/1258 retain HOST_UTC_UNMAPPED and original listing times. No offset/currentnow may be retroactively attached.'},
        'reuse_design': str(quality_review.relative_to(ROOT)),
        'design_sha256': sha(quality_review),
        'bounded_preimplementation_step': 'Inventory and freeze every actual raw operand plus a defined hysteresis predecessor before a new original M0/U/M1 bracket, using the existing quality writer/control source and actual owned clock leaf. A typed time variant without that producer chronology would not close the gap.',
        'time_semantics': 'M1 may be the explicit evaluation reference; U is an observation somewhere inside[M0,M1]. U+selectedOffset is an observation association, never exact UTC atM1. Existing judgment_utc_nsNone and split-floor legacy graphs/bytes remain unchanged.',
        'required_source_dependencies': ['Actual same-repository owned clock leaf/snapshot and fixed SystemClock original bracket', 'Frozen symbol/listing/admission/connection/book/candle/proof and activity/global latency/reconnect/resume operands', 'Quality/book policy plus coherent accepted hysteresis predecessor', 'Existing same owner quality writer, governing invalidations and final original predecessor recheck'],
        'validation_if_root_later_claims': ['Actual new producer positive and unavailable clock/source siblings, without forged times or copied public plans donating native authority', 'Legacy bytes exact and new original bracket/floor/interval edge cases', 'Raw data/control/clock changes including A-B-A preserve actual winner; delayed publication retains original reference', 'Aborted candidate does not advance accepted hysteresis; no live getter after raw freeze', 'No native temporal/ENTRY/full-policy claim from a structural record or generic scalar as_of'],
    },
    'larger_remaining_debts_unchanged': ['Native operating/venue permission/schedule/current account/funding/bracket/liquidity/last-price/guard-leverage facts still need genuine producers and explicit source associations; direct constructor absence alone is a bounded finding, not proof about raw adapters.', 'RiskObservation/evaluate_trips remain pure state-domain operations rather than real application prelude coordination. Never make defaultFalse/defaultTrue fields source evidence or replace conditional P01-P18 invocation/noninvocation with an empty tuple.', 'Virtual account still exposes original genesis account; evolving nonflat account/orders/fills/fees/funding and durable recovery/protection remain separate. Initial guard cannot be reseeded to imitate them.', 'Eventual executable evaluate/recheck must compose complete native sources and actual consumed clock pair, use shared lease and independent financial verification, and obey original duplicate/replacement/dispatched-exposure semantics.'],
    'historical_status_correction': 'Old design memo mentions an earlier fee gate RED. That status is historical: configured binding whole24109 was later accepted. Reuse its still-unchanged producer analysis, not the old status. Current guard component whole acceptance is separately pending.',
    'source_pins': {name: current['pins'][name] for name in sorted(set(quality_paths) | changed | {engine_path})},
    'scope': 'Only stdlib AST/hash/read evidence in project cache; no product import, source/docs/memory/router/account/Git mutation, new DTO/policy/limit or runtime/gate rerun. Root owns future claim after current gate.',
    'helper_sha256': sha(Path(__file__)),
}
assert all(sha(ROOT / p) == value for p, value in current['pins'].items())
assert all(sha(Path(p)) == value for p, value in current['shared_memory_pins'].items())
out.write_text(json.dumps(result, indent=2) + '\n')
print(json.dumps({'receipt': str(out), 'sha256': sha(out), 'actual969_same_memory2_unchanged': True, 'changed_sources_reparsed': sorted(changed), 'next_genuine_producer': result['smallest_next_genuine_missing_producer_design']['name'], 'actual_or_gate_acceptance': False}))
