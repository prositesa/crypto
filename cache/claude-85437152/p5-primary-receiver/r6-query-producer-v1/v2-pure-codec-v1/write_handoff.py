"""Save bounded action/check receipts without conversation transcripts or secrets."""
from pathlib import Path
import ast
import hashlib
import json

E = Path(__file__).parent
manifest = json.loads((E / 'DELIVERY_MANIFEST.json').read_text(encoding='utf-8'))
result = json.loads((E / 'V2_MYPY_FINAL_RESULT.json').read_text(encoding='utf-8'))
assert result['exit'] == 0 and result['identity_qualified']
assert result['candidate_after'] == manifest['paths']
test_path = 'tests/unit/store/test_paper_primary_effect_completion_v2.py'
tree = ast.parse((E / 'delivery' / test_path).read_text(encoding='utf-8'))
selectors = []
cases = 0
for node in tree.body:
    if isinstance(node, ast.FunctionDef) and node.name.startswith('test_'):
        selectors.append(test_path + '::' + node.name)
        count = 1
        for deco in node.decorator_list:
            if isinstance(deco, ast.Call) and isinstance(deco.func, ast.Attribute) and deco.func.attr == 'parametrize':
                assert isinstance(deco.args[1], (ast.List, ast.Tuple))
                count *= len(deco.args[1].elts)
        cases += count
checks = {}
for p in sorted(E.glob('V2_STATIC_*.json')):
    value = json.loads(p.read_text(encoding='utf-8'))
    checks[p.name] = {'sha256': hashlib.sha256(p.read_bytes()).hexdigest(), 'command_exits': [x['exit'] for x in value['commands']], 'terminal_original_ast_exact': value.get('preserved_original_nodes')}
for p in sorted(E.glob('V2_MYPY_*_RESULT.json')):
    value = json.loads(p.read_text(encoding='utf-8'))
    checks[p.name] = {'sha256': hashlib.sha256(p.read_bytes()).hexdigest(), 'exit': value['exit'], 'identity_qualified': value['identity_qualified'], 'candidate_inputs': value['candidate_before']}
ledger = {
    'owner': '/root/recovery_source', 'scope': manifest['status'], 'source_base': manifest['source_base'],
    'original': manifest['original_sha256'], 'delivery': manifest['paths'],
    'actions': [
        {'action': 'read accepted R6 section3.7/Q-A/Q-B, original V1 implementation and original pure E2/H1 producers', 'result': 'effective scope confirmed before coding; no observed synthetic discharge helper reused'},
        {'action': 'freeze CLAIM/original/ORIGINAL_AST', 'result': 'old source22f20 and39 top-level nodes retained'},
        {'action': 'clarify missing debt outbox sequence in new pure ABI with Root', 'result': 'required keyword debt:OutboxEvent; same event_id/audit/canonical payload join; only actual debt.sequence chronology; no V1 ABI or codec field changes'},
        {'action': 'cache-only one source insertion plus one new dedicated pure test', 'result': 'closed per-effect V2 codec; original own-publication H1; verified-Q E2 journal/resolved/stable; whole snapshot/four-order-field pair; linear stable scan; unsupported typed refusal'},
        {'action': 'preserve explicit protection component debt', 'result': 'strict protection row grammar only; no checked boolean/token/callback/getter; original PROTECT_FILL still EXECUTOR_UNAVAILABLE until original checkpoint checker/same-FULL hook'},
        {'action': 'static controls and exact source-context Mypy', 'result': 'terminal2PASS/Ruff2PASS;39 original ASTs and entire original byte stream preserved around one insertion; no product imports/tests/native'},
        {'action': 'immutable delivery and one integrated batch review requested from maintenance_recovery', 'result': 'review pending; no physical integration/Git performed'},
    ],
    'preparation_failures': [
        {'action': 'read prior preflight at E/QE/v2-next-slice-preflight.json', 'exit': 1, 'cause': 'wrong historical path; actual E/v2-next-slice-preflight.json found by narrow rg and read'},
        {'action': 'read domain file at packages/domain/src/trader_domain/paper_ports.py', 'exit': 1, 'cause': 'wrong layout; actual src/trader_domain/paper_ports.py used'},
        {'action': 'read guessed venue_port.py/native_paper_journal.py paths', 'exit': 1, 'cause': 'nonexistent guessed names; original venue_models.py and test_native_paper_journal_kernel.py found and read'},
        {'action': 'large independent read output', 'cause': 'tool truncation; relevant sections re-read in bounded chunks; truncated content not treated as fully inspected'},
        {'action': 'initial cache-path Ruff', 'exit': 1, 'cause': 'cache paths missed logical test per-file ignores; preserve FIRST logs; corrected orchestration uses --stdin-filename original logical path, no lint suppression'},
        {'action': 'initial source refactor assembly', 'exit': 1, 'cause': 'SyntaxError unmatched right parenthesis in generated new helper; fixed source-only before any qualification', 'qualification': 'preparation-only, direct tool error observed; no runtime result'},
        {'action': 'V2_STATIC_THIRD', 'exit': 1, 'cause': 'orchestration invoked old candidate after failed assembly; explicitly UNQUALIFIED stale check, no readiness claim; subsequent calls stop on nonzero assembly'},
        {'action': 'V2_MYPY_FIRST', 'exit': 1, 'identity_qualified': True, 'cause': '17 new source/test typing findings plus one incomplete static-context scripts import; fixed bytes/str JSON and optional guards/typed JsonObject; copied original scripts into next static context'},
        {'action': 'initial write_handoff selector count', 'exit': 1, 'cause': 'ast.literal_eval cannot evaluate enum attributes; count now reads only original list/tuple AST element count without importing anything; no source/test changes'},
    ],
    'checks': checks, 'selectors': selectors, 'literal_model_case_count': cases,
    'runtime': 'UNRUN-PENDING-LINUX', 'phase_acceptance': False, 'physical_changes': False,
    'next': 'Independent one-batch pure review; Root alone integrates exact bounded hunks and executes genuine Linux controls. Later original Writer/V2 replay routing/cross-version uniqueness and PROTECT_FILL hook remain required.',
}
(E / 'ACTION_LEDGER.json').write_text(json.dumps(ledger, indent=2) + '\n', encoding='utf-8')
handoff = {
    'status': 'STATIC_PASS_REVIEW_PENDING_PURE_DATA_ONLY', 'owner': ledger['owner'],
    'manifest_sha256': hashlib.sha256((E / 'DELIVERY_MANIFEST.json').read_bytes()).hexdigest(),
    'action_ledger_sha256': hashlib.sha256((E / 'ACTION_LEDGER.json').read_bytes()).hexdigest(),
    'patch_sha256': manifest['patch_sha256'], 'source_and_test': manifest['paths'],
    'selectors': selectors, 'literal_model_cases': cases, 'review': 'maintenance_recovery requested; disposition pending',
    'scope': 'Pure R6 3.7/Q-A/Q-B V2 schema/strict codec/derive/check DATA only above23c; no Writer/Source/default/receiver/index changes',
    'protection_boundary': 'Codec accepts exact CHECKPOINT_VERIFIED/FLAT DATA shapes. Derive/check always typed unavailable for PROTECT_FILL; no original closure checker or in-FULL hook is claimed.',
    'v1': 'ALL39 previous top-level definitions/classes AST exact and ALL original source bytes preserved around ONE insertion; canonical V1 observed all-H1 route unchanged',
    'remaining': manifest['integration_debt'], 'runtime': ledger['runtime'], 'physical_changes': False,
}
(E / 'FINAL_HANDOFF.json').write_text(json.dumps(handoff, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'handoff_sha256': hashlib.sha256((E / 'FINAL_HANDOFF.json').read_bytes()).hexdigest(), 'ledger_sha256': hashlib.sha256((E / 'ACTION_LEDGER.json').read_bytes()).hexdigest(), 'selectors': len(selectors), 'literal_model_cases': cases}))
