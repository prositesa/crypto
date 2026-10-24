"""Freeze owned source, selectors and AST-only static reuse proof; no project imports."""
import ast
import difflib
import hashlib
import json
import shutil
from pathlib import Path

HERE = Path(__file__).parent
FINAL = HERE / 'final'
WT = Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/codex-phase4-integration')
PATHS = ['src/trader/adapters/binance/budget.py', 'tests/unit/binance_read/test_budget.py']
FINAL.mkdir(exist_ok=True)
patch = []
pins = {}
for path in PATHS:
    raw = (WT / path).read_bytes()
    pins[path] = hashlib.sha256(raw).hexdigest()
    out = FINAL / 'candidate' / path
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(raw)
    before = FINAL / 'before' / path
    before.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(HERE / 'before' / path, before)
    initial = HERE / 'pre-style' / Path(path).name
    a, b = (ast.dump(ast.parse(p.read_text(encoding='utf-8-sig')), include_attributes=False)
            for p in (initial, out))
    assert a == b, path
    patch.extend(difflib.unified_diff(before.read_text(encoding='utf-8-sig').splitlines(True),
                                      out.read_text().splitlines(True),
                                      fromfile='a/' + path, tofile='b/' + path))
shutil.copyfile(HERE / 'prove_scope.py', FINAL / 'prove_scope.py')
(FINAL / 'source.patch').write_text(''.join(patch))
file = PATHS[1]
new_names = [
    'test_lifetime_weight_survives_window_expiry_and_refunds_expired_tickets_once',
    'test_lifetime_weight_does_not_count_refusals_or_adopt_the_ip_header',
    'test_lifetime_refunds_ignore_foreign_rebuilt_and_altered_receipts',
    'test_native_ticket_keeps_its_four_argument_repr_equality_and_hash',
    'test_native_client_lifetime_weight_refunds_only_a_proved_never_sent_request',
    'test_the_shared_futures_pool_lifetime_counts_both_native_read_owners',
]
affected_names = [
    'test_weight_leaves_the_window_after_sixty_seconds',
    'test_a_refund_gives_the_weight_back_and_only_once',
    'test_a_non_protect_lane_may_fill_the_cap_exactly_and_not_one_more',
    'test_the_other_half_of_the_pool_is_reserved_for_protect',
    'test_the_exchange_counter_replaces_the_guess_when_it_is_higher',
    'test_the_estimate_never_falls_below_what_this_process_charged',
]
selection = {
    'purpose': 'New8 lifetime controls plus directly affected8 quota/response compatibility cases.',
    'expected_case_count': 16,
    'selectors': [file + '::' + name for name in new_names + affected_names],
    'new_case_count': 8, 'affected_case_count': 8,
}
(FINAL / 'native-selection.json').write_text(json.dumps(selection, indent=2) + '\n')
receipt = {
    'status': 'SOURCE_FROZEN_STATIC_READY_NATIVE_PENDING',
    'owned_paths_sha256': pins,
    'selection_sha256': hashlib.sha256((FINAL / 'native-selection.json').read_bytes()).hexdigest(),
    'whole_module_pre_style_final_ast_exact': True,
    'strict_mypy': {
        'status': 'PASS', 'files': 2, 'source': str(HERE / 'static-initial.json'),
        'reuse_reason': 'Only whitespace/import-group blank line and one private-protocol noqa changed afterwards; whole two-module ASTs exactly identical.',
    },
    'runtime': 'NOT_RUN_PENDING_ROOT_CHECKPOINT_AND_IMMUTABLE_SOURCE',
    'tracked_edits_only_owned_two_paths': True,
    'git_index_docs_actions': False,
}
(FINAL / 'receipt.json').write_text(json.dumps(receipt, indent=2) + '\n')
print(json.dumps(receipt))
