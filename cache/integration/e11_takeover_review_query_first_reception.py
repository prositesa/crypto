import ast
import hashlib
import json
import subprocess
from datetime import datetime, timezone
from pathlib import Path

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p5-native-reconciliation-runtime'
Q = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-position-absence-preflight-v1/physical-pass-publisher-v1/query-first-reception-v1'
SOURCE = 'd860cee9039e32b51dd9cdee601582b2a1ddb92d'
SUCCESSOR = '69c756932044c17a2d946f02312a2ec38f1eb413'
BASE = 'f7f02d5421dc80f89d87f356e5d9850f44404871'

def git(*args: str) -> bytes:
    return subprocess.check_output(['git', *args], cwd=W)

def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()

def nodes(raw: bytes) -> dict[str, ast.AST]:
    found = {}
    for node in ast.parse(raw.decode('utf-8')).body:
        if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            found[node.name] = node
            if isinstance(node, ast.ClassDef):
                for child in node.body:
                    if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        found[node.name + '.' + child.name] = child
    return found

proof = json.loads((Q / 'SOURCE_PROOF.json').read_text(encoding='utf-8'))
assert proof['base'] == BASE and proof['source_head'] == SOURCE
out = Q / 'INDEPENDENT_QUERY_FIRST_RECEPTION_REVIEW_E11_TAKEOVER_OPEN1.json'
assert not out.exists()
observed_head = git('rev-parse', 'HEAD').decode().strip()
observed_status = git('status', '--porcelain').decode('utf-8').splitlines()
assert set(git('diff', '--name-only').decode('utf-8').splitlines()) <= {'docs/HANDOFF.md', 'tests/unit/service/test_native_recon_adoption.py'}
assert git('diff', '--name-only', SUCCESSOR, observed_head).decode().splitlines() in ([], ['docs/HANDOFF.md'])
pins = {}
frozen = {}
for path, expected in proof['file_sha256'].items():
    raw = git('show', SOURCE + ':' + path)
    assert sha(raw) == expected
    assert raw == git('show', SUCCESSOR + ':' + path)
    if path.startswith('src/'):
        assert raw == (W / path).read_bytes()
    pins[path] = expected
    frozen[path] = raw
test = 'tests/unit/service/test_native_recon_adoption.py'
old_test, new_test = nodes(git('show', BASE + ':' + test)), nodes(frozen[test])
old_functions = {name: node for name, node in old_test.items() if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))}
assert all(ast.dump(node) == ast.dump(new_test[name]) for name, node in old_functions.items())
service = 'src/trader/sys/service/recon_runtime.py'
raw_service = frozen[service].decode('utf-8')
assert raw_service.count('received.first_received_mono_ns') == 2
inverse = raw_service.replace('received.first_received_mono_ns', 'received.first_evidence.observed_mono_ns')
assert ast.dump(ast.parse(inverse)) == ast.dump(ast.parse(git('show', BASE + ':' + service).decode('utf-8')))
store = 'src/trader/store/repos/recon_runtime.py'
old_store, new_store = nodes(git('show', BASE + ':' + store)), nodes(frozen[store])
changed_allowed = {'NativeFillObservation', 'NativeReconRepository', 'NativeReconRepository._fill_observation_owned', 'NativeReconRepository._trade_associations_pending', 'NativeReconRepository._associate_trade_owned'}
assert all(ast.dump(node) == ast.dump(new_store[name]) for name, node in old_store.items() if name not in changed_allowed)
supplier_paths = ('src/trader/execution/oms.py', 'src/trader/recon/recon.py', 'src/trader/store/repos/events.py', 'src/trader/store/repos/models.py', 'src/trader/store/journal_db.py')
suppliers = {}
for path in supplier_paths:
    raw = (W / path).read_bytes()
    assert raw == git('show', SOURCE + ':' + path)
    suppliers[path] = sha(raw)
plan = R / '.cache/p5-design/PLAN.md'
assert sha(plan.read_bytes()) == 'a370c67987028d9a8b2e08a17c580e2bc5d9d95d45710ef2bfa88b895616f85d'
record = {
    'reviewer': 'e11_takeover / Root01a187fc / win-naji; nonauthor integrated source review only',
    'utc': datetime.now(timezone.utc).isoformat(),
    'source': SOURCE,
    'successor': SUCCESSOR,
    'observed_docs_head': observed_head,
    'observed_concurrent_status_not_a_gate_receipt': observed_status,
    'base': BASE,
    'disposition': 'SOURCE_OPEN1_VALID_EARLIER_PASS_RECEPTION_REFUSED; NATIVE_UNRUN',
    'source_sha256': pins,
    'consumed_supplier_sha256': suppliers,
    'effective_scope': 'P5 E13/E17 current P5 plan a370/P5 AM5; historical native Store DATA reception lineage only. Original Source Task/reader/result/Clock/Writer/FULL/digest/pass ownership remains authority. No Store->OMS import, new exchange write or account/adoption/phase permission.',
    'plan_sha256': sha(plan.read_bytes()),
    'reviewed_actual_abi': [
        'Source.capture_fills captures actual original native response immediately, hashes complete VenueResult and retains opaque original Source/Task/reader/result/current-boot/reception references. Independent Source flusher validates those references and appends closed eight-field historical reception DATA through original native Store owner; admitted notes survive logical-pass discard.',
        'Recon.fill_receipts is original current-task/read-only and only the current _Collected fill results. Source.capture_pass copies those current actual opaque receptions into the captured pass; no historical receipt is donated as current native pass permission.',
        'OMS._query_data_pending reselects original compare evidence, checks same native machine/read boot, financial predecessor, current order/reservation/fill history and exact reception completeness. _query_captured_fills chooses earliest receipt within the current pass tuple. Actual same-FULL _query_order_pending creates original OrderEvent note, ten-field OMS_QUERY_FILL_RECORDED causal audit payload, original FillRow, order after/before-hash and exactly linked outbox.',
        'New Store join starts from actual fill.audit_seq, verifies full audit chain/action/closed ten-field grammar, exact QUERY OrderEvent row/hash/dispatch/client/scope/evidence note, typed/canonical complete VenueFill fields and closed eight-field reception, same machine boot, earlier historical note, original order identity/effect hash and exact outbox kind/payload/audit binding. This is historical timing DATA, not read/pass authority.',
        'Both Source consumers now use explicit first_received_mono_ns rather than later QUERY order-evidence observation time: initial first-cover timing and restored cover original-fill validation. Current Source guards/default restrictions are otherwise byte/AST exact.',
    ],
    'findings': [
        {
            'id': 'NQ-FIRST-RECEIVE-01',
            'severity': 'P1',
            'state': 'OPEN; recon_takeover independently confirmed exact-source trace/no cross-pass earliest ingress',
            'location': 'NativeReconRepository._query_fill_reception_pending earlier-note any(< effect reception) refusal',
            'exact_cause': 'The join requires the effect-embedded reception to be no later than every earlier same-boot/same-fill_json Source note. Source intentionally persists earlier admitted observations independently of logical pass success, while OMS receives only current-pass receptions. A valid earlier unadopted observation therefore makes every later valid QUERY effect fail historical fill adoption.',
            'causal_schedule_from_actual_source': [
                'Pass1 receives genuine fill F at t10; Source.capture_fills queues its actual original reception and independent flusher commits historical note10.',
                'Original Recon._run_pass returns None after the reads when corrected clock is unusable (or collected ban), without OMS financial adoption. Its per-pass _Collected/receipt tuple is retired; historical note10 remains.',
                'Pass2 in same boot receives the same fill at t20, persists note20 and commits valid original OMS QUERY fill with effect reception20 using only current-pass opaque receipts.',
                'New join finds both authenticated note10 and note20, but any(note.received_mono_ns < effect.reception20) is true, so it raises RECON_QUERY_FILL_ORIGINAL_RECEPTION_REQUIRED instead of returning first reception10. First protection/adoption/association remains unavailable for a valid native fill.',
            ],
            'existing_controls_gap': 'New partial/full positives persist only one original reception; duplicate STREAM case is later duplicate after that single QUERY publication. Eight damaged-edge controls exercise modified or missing history, not genuine earlier discarded-pass history.',
            'required_next': 'Author first adds and measures original-source valid earlier-note/later-OMS-effect causal control after Root releases F; preserve failure before remedy under no-guessing law. Then authenticate the exact effect reception against its own original note and independently derive earliest authenticated historical reception for the same original fill/boot. Preserve missing-original/restamped/digest/effects/cause/outbox/foreign-boot refusals, no new now or current-boot fabrication and no historical DATA promotion into current pass custody.',
            'execution_limit': 'Source trace and owner acknowledgement only; no before/after runtime measurement, tests or native run by reviewer.',
        },
    ],
    'qualified_unchanged': {
        'old_test_function_and_method_nodes_full_ast_exact': len(old_functions),
        'source_packet_old_function_count': 46,
        'service_whole_ast_inverse_exact_after_only_two_attribute_substitutions': True,
        'other_original_store_methods_and_global_functions_full_ast_exact': True,
        'original_stream': 'Original STREAM validation predicates and original first evidence reception values retained; wrapping adds explicit received time, association event and nullable boot DATA. Historical STREAM boot remains None; no current boot identity inferred from missing history.',
        'actual_oms_recon_supplier_bytes_unchanged': True,
    },
    'verification_limits': {
        'new_cases': 'New10 actual SQL+declared synthetic read DATA nodes remain UNRUN. No real Source pass, native read custody, protection dispatch, restore/account, x86/ARM whole gate or acceptance demonstrated.',
        'static_evidence': 'Existing owner Ruff/format/types/import32/source-origin receipts reused only for their exact unchanged three files; no static or native replay by reviewer.',
        'production_read_timing': 'New10 controls use ManualClock fixtures; no current real-clock/production-sized timing acceptance follows. New history scan/joins still require appropriate native affected qualification before acceptance.',
        'pregate': 'Original mandatory default PRE_GATE.log RED7 preserved: account_seed missing positions argument and six brain source-pin mismatches. Other-owner inputs untouched; no printed GREEN affected leg, native dispatch or ready-head inference.',
        'later_successor': '69c adds unrelated original-absence causal test only; observed45f4 docs-only successor. This review is bound to immutable d860 three-file Git blobs, also exact on69c. Recon owner has concurrently begun new earlier-reception causal test edits in the same whole test module; those uncommitted additions are outside this review and no whole-tree current/clean/gate identity is claimed. Actual product/supplier bytes remain exactd860. No review or native inference for the separate absence test/remedy.',
        'preserved_preparation': 'Initial review helper correctly refused whole-tree clean assertion when owner began the new causal test+HANDOFF. A subsequent helper assumed the source packet function46 count included class methods; it refused before output when counting all function/method nodes. The corrected proof reports its exact taxonomy and authenticates every original node against the frozen source. No product write, review artifact or readiness followed either refusal; disposition is bound to frozen Git source/test blobs with concurrent status reported.',
    },
    'remaining': 'New source finding and measured remedy; genuine Source full-pass/physical accounting integration, exact absence cursor/horizon/two-read/quarantine path, actual PAPER/S9/default producers, current all-owner pregate/affected source receipts/x86+ARM full acceptance, train integration/verified merge/deployment and full phases5/6 closure remain OPEN.',
    'own_e11': 'Unchanged separate same-task QUERY precontext remains HOLD446177, productc0fa/causaltestaf52/nativeUNRUN/currentpregateRED8335; no dependency merge/replay4.',
}
for path, expected in pins.items():
    if path.startswith('src/'):
        assert sha((W / path).read_bytes()) == expected
assert set(git('diff', '--name-only').decode('utf-8').splitlines()) <= {'docs/HANDOFF.md', 'tests/unit/service/test_native_recon_adoption.py'}
record['concurrent_status_after_not_a_gate_receipt'] = git('status', '--porcelain').decode('utf-8').splitlines()
out.write_text(json.dumps(record, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
print('REVIEW', str(out))
print('SHA256', sha(out.read_bytes()))
