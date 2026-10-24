"""Read saved A70 R12 failure and compare exact final source; no project imports/tests."""
import ast
import hashlib
import json
import re
from pathlib import Path

ROOT = Path('C:/Users/NSDAA/CRYPTO')
HERE = Path(__file__).resolve().parent
OLD = ROOT / '.cache/continuation-20261024/linux-archives/P4-INTEGRATED-A70'
FINAL = ROOT / '.cache/continuation-20261024/linux-archives/P4-R12-FINAL'
raw_path = OLD / 'source/.cache/linux-gate/P4-H4-V1/run-0001/pytest-B.log'
raw = raw_path.read_text(encoding='utf-8')
node = 'tests/unit/ctl/test_risk_command.py::test_r12_catalog_read_recovery_requires_a_fresh_native_publication[1-False-True]'
gate = json.loads(re.search(r'^LINUX-GATE-RESULT (.*)$', raw, re.M).group(1))
failure = next(row for row in gate['steps']['pytest-B']['report']['failures'] if row['id'] == node)
assert failure['kind'] == 'failed'
start = raw.index('_ test_r12_catalog_read_recovery_requires_a_fresh_native_publication[1-False-True] _')
end = raw.index('_________________ test_no_input_field_has_a_default_or_a_float', start)
excerpt = raw[start:end]
assert "assert code == EXIT_OK" in excerpt and "E           assert 1 == 0" in excerpt
assert 'RISK.CALC_FAILURE, RISK.LIQUIDITY_UNKNOWN, RISK.INSTRUMENT_UNMAPPED' in excerpt
assert 'request weight used: 185' in excerpt
(HERE / 'actual-B-failure.txt').write_text(excerpt, encoding='utf-8', newline='')

def function(source, rel, qualified):
    nodes = ast.parse((source / rel).read_bytes()).body
    for part in qualified.split('.'):
        found = [item for item in nodes if isinstance(item, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and item.name == part]
        assert len(found) == 1, qualified
        selected = found[0]
        nodes = selected.body
    return selected

checks = [
    ('src/trader/admin/ctl/risk_wiring.py', '_bootstrap_risk_listings'),
    ('src/trader/adapters/binance/market_client.py', 'BinanceMarketClient.fetch_instrument_risk'),
    ('src/trader/risk/inputs.py', 'OwnedInstruments.instrument'),
    ('tests/unit/ctl/test_risk_command.py', 'test_r12_catalog_read_recovery_requires_a_fresh_native_publication'),
    ('tests/unit/ctl/risk_support.py', 'PublicScenarioHttp.failure_for_path'),
    ('tests/unit/ctl/risk_support.py', 'PublicScenarioHttp.catalog_response'),
    ('tests/unit/ctl/risk_support.py', 'ScenarioRiskWiring.resources.catalog_boundary'),
    ('tests/unit/ctl/risk_support.py', 'ScenarioRiskWiring.resources.interleave_catalog'),
    ('tests/unit/ctl/risk_support.py', 'ScenarioRiskWiring.pump'),
]
ast_equal = {}
for rel, name in checks:
    first = function(OLD / 'source', rel, name)
    second = function(FINAL / 'source', rel, name)
    ast_equal[rel + '::' + name] = ast.dump(first, include_attributes=False) == ast.dump(second, include_attributes=False)
assert all(ast_equal.values())
old_boot = function(OLD / 'source', 'src/trader/admin/ctl/risk_wiring.py', '_bootstrap_market')
new_boot = function(FINAL / 'source', 'src/trader/admin/ctl/risk_wiring.py', '_bootstrap_market')
assert ast.dump(ast.Module(body=old_boot.body[:6], type_ignores=[]), include_attributes=False) == ast.dump(ast.Module(body=new_boot.body[:6], type_ignores=[]), include_attributes=False)
manifest = json.loads((FINAL / 'manifest.json').read_bytes())
record = {
    'status': 'SAVED_ACTUAL_R12_FULL_GATE_FAILURE_DIAGNOSED_SOURCE_ONLY_CAUSE_NOT_FULLY_OBSERVABLE',
    'actual_node': node,
    'raw_B_log': {'path': str(raw_path), 'sha256': hashlib.sha256(raw_path.read_bytes()).hexdigest()},
    'actual_failure_excerpt': {'path': str(HERE / 'actual-B-failure.txt'), 'sha256': hashlib.sha256(excerpt.encode()).hexdigest()},
    'actual_failure': failure,
    'observed': {'cli_exit': 1, 'stderr': '', 'verdict': 'REJECTED', 'codes': ['CALC_FAILURE', 'LIQUIDITY_UNKNOWN', 'INSTRUMENT_UNMAPPED'], 'printed_rolling_weight': 185, 'expected_exit': 0, 'actual_retry_count': 'NOT_OBSERVED: prior EXIT_OK assertion failed before reads assertion', 'actual_root_interleavings': 'NOT_OBSERVED: prior EXIT_OK assertion failed before assertion'},
    'final_head': manifest['head'],
    'unchanged_AST_on_failure_path': ast_equal,
    'bootstrap_prefix_through_listing_call_AST_identical': True,
    'new_clock_delta': 'Only corrected-time consumers after listing retries plus final weight capture. Missing clock error is CLI4; the observed actual computed-unmapped CLI1 is a different route. No closure donation from clock2 proof.',
    'source_known_timing_contract': {
        'shared_deadline': 'created at _bootstrap_market entry and spent waiting hub/bar/gate readiness; original deadline passed unchanged to _bootstrap_risk_listings',
        'mandatory_first_read': 'still happens even if shared deadline already expired',
        'fresh_retry': 'after first intentionally stale completion, only when vendor contains row and original deadline not expired; max3, no old-payload reuse',
        'fixture': 'one native clock publication held across actual first risk-filter HTTP read, while real hub/clock/history workers also run',
        'test_oracle_problem': 'unconditional EXIT_OK/read2 assumes a surviving shared time window, but test records neither exact remaining window nor actual owned source publication state',
        'full_load_deadline_exhaustion': 'PLAUSIBLE source explanation consistent with observed unmapped refusal; not proven by saved trace',
        'other_native_publication_or_global_exchangeInfo_counter_race': 'not excluded by saved trace; no unsupported concrete-cause claim',
    },
    'minimal_next_claim_proposal': {
        'paths': ['tests/unit/ctl/test_risk_command.py', 'tests/unit/ctl/risk_support.py'],
        'first_step': 'add metadata-only test observation for exact helper deadline/start/completion, read ordinal, native owned-row presence and actual publication winner; include in existing failed assertion',
        'test_selection': [node],
        'no_identical_completed_campaign_replay': True,
        'if_deadline_confirmed': 'isolate real _bootstrap_risk_listings native retry contract with a fresh dedicated unit test window; retain existing full native PAPER/SIM command positives. Do not enlarge product deadline or conditionally accept refusal as the recovery oracle.',
        'if_actual_native_bug_confirmed': 'report precise producer boundary first; root must extend claim before any production change',
    },
    'source_tests_imports_Docker_or_Git_mutations_executed': 0,
    'no_product_gate_or_time_limit_relaxation': True,
}
out = HERE / 'diagnosis.json'
out.write_text(json.dumps(record, indent=2, sort_keys=True) + '\n', encoding='ascii')
print(json.dumps({'path': str(out), 'sha256': hashlib.sha256(out.read_bytes()).hexdigest(), 'AST_checks_equal': len(ast_equal), 'actual_cause_fully_proven': False}))
