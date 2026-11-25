from pathlib import Path
import ast
import copy
import difflib
import hashlib
import json
import subprocess

ROOT = Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
OUT = Path(__file__).resolve().parent
BASE = '8b5fde8cabbc0b6d086f7b3a01d29a2e659b8fe8'
plan = json.loads((OUT / 'candidates.json').read_text(encoding='utf-8'))

def git(*args):
    return subprocess.run(['git', '-C', str(ROOT), *args], capture_output=True, check=True).stdout

def dump(node):
    return ast.dump(node, include_attributes=False)

allowed = {
    plan['files'][0]['path']: {'_actual_new_intent', 'test_actual_service_primary_submit_has_original_answer_and_unchanged_parent', 'test_original_settings_preparation_uses_same_retained_intake_parent', '_leave_original_restart_row'},
    plan['files'][1]['path']: {'test_default_paper_ioc_expiry_restores_same_physical_terminal_state'},
}
patch, inverse, proofs = [], [], []
for row in plan['files']:
    name = row['path']
    old = (OUT / 'before' / name).read_text(encoding='utf-8')
    new = (OUT / 'candidate' / name).read_text(encoding='utf-8')
    raw = git('show', BASE + ':' + name)
    assert raw == old.encode()
    assert hashlib.sha256(raw).hexdigest() == row['before_sha256']
    left, right = ast.parse(old), ast.parse(new)
    original = {n.name:n for n in left.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
    proposed = {n.name:n for n in right.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
    assert original.keys() == proposed.keys()
    changed = {key for key in original if dump(original[key]) != dump(proposed[key])}
    assert changed == allowed[name], changed
    original_assertions = [dump(n) for n in ast.walk(left) if isinstance(n, ast.Assert)]
    candidate_assertions = [dump(n) for n in ast.walk(right) if isinstance(n, ast.Assert)]
    assert original_assertions == candidate_assertions
    proof = []
    for function in changed:
        node = copy.deepcopy(proposed[function])
        if function == '_actual_new_intent':
            assert len(node.args.kwonlyargs) == 1 and node.args.kwonlyargs[0].arg == 'risk_fraction'
            assert len(node.args.kw_defaults) == 1 and dump(node.args.kw_defaults[0]) == dump(ast.Constant(None))
            node.args.kwonlyargs.clear()
            node.args.kw_defaults.clear()
            assert isinstance(node.body[1], ast.If)
            assert dump(node.body[1].test) == dump(ast.parse('risk_fraction is not None', mode='eval').body)
            assert len(node.body[1].body) == 1
            assert dump(node.body[1].body[0]) == dump(ast.parse('document["sizing"] = {"basis": "RISK_FRACTION", "value": risk_fraction}').body[0])
            node.body.pop(1)
        elif function == 'test_default_paper_ioc_expiry_restores_same_physical_terminal_state':
            expected = dump(ast.parse('document["sizing"] = {"basis": "RISK_FRACTION", "value": "0.0003"}').body[0])
            class RemoveSizing(ast.NodeTransformer):
                count = 0
                def visit_Assign(self, item):
                    if dump(item) == expected:
                        self.count += 1
                        return None
                    return self.generic_visit(item)
            removal = RemoveSizing()
            node = removal.visit(node)
            assert removal.count == 1
        else:
            calls = [n for n in ast.walk(node) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == '_actual_new_intent']
            assert len(calls) == 1
            call = calls[0]
            assert len(call.keywords) == 1 and call.keywords[0].arg == 'risk_fraction' and dump(call.keywords[0].value) == dump(ast.Constant('0.0003'))
            call.keywords.clear()
        assert dump(node) == dump(original[function]), function
        proof.append({'function': function, 'inverse_AST_equals_original': True})
    def outside(text, nodes):
        lines = text.splitlines(keepends=True)
        removed = set()
        for key in changed:
            n = nodes[key]
            removed.update(range(n.lineno - 1, n.end_lineno))
        return ''.join(line for i, line in enumerate(lines) if i not in removed)
    assert outside(old, original) == outside(new, proposed)
    patch.extend(difflib.unified_diff(old.splitlines(True), new.splitlines(True), fromfile='a/' + name, tofile='b/' + name))
    inverse.extend(difflib.unified_diff(new.splitlines(True), old.splitlines(True), fromfile='a/' + name, tofile='b/' + name))
    proofs.append({'path': name, 'before_sha256': row['before_sha256'], 'candidate_sha256': hashlib.sha256(new.encode()).hexdigest(), 'changed_definitions': sorted(changed), 'assertions_identical': len(original_assertions), 'outside_changed_definitions_bytes_equal': True, 'exact_inverse_subject_proofs': proof})
(OUT / 'candidate.patch').write_text(''.join(patch), encoding='utf-8', newline='\n')
(OUT / 'inverse.patch').write_text(''.join(inverse), encoding='utf-8', newline='\n')

# Preserve exact current source, defaults, and external filter evidence used in arithmetic.
subjects = {
    'tests/unit/risk/engine_support.py': ['entry_case'],
    'tests/unit/risk/support.py': ['intent_document'],
    'tests/unit/service/test_native_paper_financial_source.py': ['actual_core'],
    'tests/unit/service/test_native_paper_service.py': ['_public'],
    'src/trader_domain/risk_money.py': ['CostTerms', 'loss_per_unit'],
    'src/trader_domain/risk_evaluate.py': ['_EntryCase.__init__', '_EntryCase._cost_context', '_EntryCase._check_minimum', '_EntryCase._risk_fraction'],
    'src/trader_domain/risk_sizing.py': ['effective_risk_fraction', '_bootstrap_value'],
    'src/trader/sys/service/paper_execution.py': ['NativePaperExecution._submit', 'NativePaperExecution._prepare_settings'],
    'src/trader/sys/service/paper_plans.py': ['NativePaperPlans.setting_inputs'],
}
sources = []
for name, names in subjects.items():
    raw = git('show', BASE + ':' + name)
    text = raw.decode('utf-8')
    tree = ast.parse(text)
    excerpts = []
    for qualname in names:
        body = tree.body
        for part in qualname.split('.'):
            node = next(n for n in body if isinstance(n, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == part)
            body = node.body
        excerpts.append({'subject': qualname, 'line': node.lineno, 'end_line': node.end_lineno, 'source': ''.join(text.splitlines(keepends=True)[node.lineno - 1:node.end_lineno])})
    sources.append({'path': name, 'sha256': hashlib.sha256(raw).hexdigest(), 'excerpts': excerpts})
for name, anchors in {
    'src/trader/admin/ctl/virtual_account.py': ['D13_STOP_SLIPPAGE_BPS: Final', 'stop_slippage_bps=D13_STOP_SLIPPAGE_BPS'],
    'src/trader/config/keys.py': ['"paper.starting_equity_usd"', '"paper.fee.taker_rate"', '"risk.inv.slippage_k"', '"risk.inv.funding_intervals"', '"risk.limits.initial_risk_fraction"', '"risk.limits.max_risk_per_trade_fraction"'],
    'tests/unit/service/test_native_paper_order_records.py': ['# entry_case asks RISK_FRACTION 0.00015'],
}.items():
    raw = git('show', BASE + ':' + name)
    lines = raw.decode().splitlines()
    excerpts = []
    for anchor in anchors:
        line = next(i for i, text in enumerate(lines) if anchor in text)
        excerpts.append({'anchor': anchor, 'line': line + 1, 'source': '\n'.join(lines[line:line + 8])})
    sources.append({'path': name, 'sha256': hashlib.sha256(raw).hexdigest(), 'excerpts': excerpts})
name = 'tests/unit/binance_market/rest_data/exchange_info_fapi.json'
raw = git('show', BASE + ':' + name)
btc = next(row for row in json.loads(raw)['symbols'] if row['symbol'] == 'BTCUSDT')
filters = {row['filterType']: row for row in btc['filters']}
assert filters['LOT_SIZE']['stepSize'] == '0.001' and filters['LOT_SIZE']['minQty'] == '0.001'
assert filters['MIN_NOTIONAL']['notional'] == '50'
sources.append({'path': name, 'sha256': hashlib.sha256(raw).hexdigest(), 'BTCUSDT_filters': filters})
(OUT / 'contracts.json').write_text(json.dumps({'base': BASE, 'source_evidence': sources}, indent=2) + '\n', encoding='utf-8')
(OUT / 'preservation.json').write_text(json.dumps({'base': BASE, 'files': proofs, 'source_edits': [], 'negative_and_unknown_callers': 'All callers other than three explicit positive functions preserve their original bytes and invoke the helper default. New optional sizing is not applied by default.', 'five_case_dependency': 'Both setting paths call the original intake evaluate before setting_inputs requires latest approved P4. Submit also evaluates before ExecEngine commit boundary. All five therefore share this undersized request input. Only runtime can establish remaining failures after correction.', 'timeouts': 'No deadline, journal wait, cap, money/owner/FULL/cancellation/recovery assertion changed.', 'runtime': 'UNRUN'}, indent=2) + '\n', encoding='utf-8')
(OUT / 'lesson.txt').write_text('Current native positive fixtures must size the request against native account capital and original fee/funding/stop-slippage/lot filters before claiming an intake or recovery defect. Here risk 1.50 USD floors to zero BTC; the existing actor recipe requests risk 3.00 USD, then original Risk still applies every cap and brake. Keep unknown/negative fixtures at their original request. Latest-P4 or unreached-cancellation failures downstream of a rejected decision are causal dependents until rerun. No source or limit change is justified by this evidence.\n', encoding='utf-8')
ruff = json.loads((OUT / 'static01/ruff.json').read_text(encoding='utf-8'))
mypy = json.loads((OUT / 'mypy02/result.json').read_text(encoding='utf-8'))
assert all(row['ruff_exit'] == 0 for row in ruff) and mypy['exit'] == 0
files = {str(path): hashlib.sha256(path.read_bytes()).hexdigest() for path in sorted(OUT.rglob('*')) if path.is_file() and path.name != 'manifest.json'}
manifest = {'status': 'FROZEN_CACHE_TEST_ONLY_STATIC_2_GREEN_RUNTIME_UNRUN', 'base': BASE, 'files_proposed': proofs, 'ruff': '2 PASS', 'strict_mypy': '2 PASS', 'product_source_edits': [], 'runtime': 'UNRUN; Root owns cheap causal five-case DIAG then required integrated gates', 'files': files}
(OUT / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'manifest': str(OUT / 'manifest.json'), 'sha256': hashlib.sha256((OUT / 'manifest.json').read_bytes()).hexdigest(), 'files': len(files), 'patch_sha256': hashlib.sha256((OUT / 'candidate.patch').read_bytes()).hexdigest(), 'paths': proofs}, indent=2))
