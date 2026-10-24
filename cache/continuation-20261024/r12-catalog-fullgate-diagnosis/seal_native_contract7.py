"""Summarize only actual seven-case native proof on the committed97E source."""
import ast
import hashlib
import json
import re
from pathlib import Path

ROOT = Path('C:/Users/NSDAA/CRYPTO')
HERE = Path(__file__).resolve().parent
ARCHIVE = ROOT / '.cache/continuation-20261024/linux-archives/P4-CLOSE-97E'
RUN = ARCHIVE / 'P4-CATALOG-CONTRACT7'
manifest = json.loads((ARCHIVE / 'manifest.json').read_bytes())
result = json.loads((RUN / 'result.json').read_bytes())
raw = (RUN / 'run.log').read_text(encoding='utf-8')
gate = json.loads(re.search(r'^LINUX-GATE-RESULT (.*)$', raw, re.M).group(1))
report = gate['steps']['pytest-B']['report']
assert manifest['head'] == result['head'] == '97e636807182ccfc19058232b848c98509e4faf6'
assert manifest['archive_sha256'] == '6957b2f92d0960a31b8b7c155364e985c6fcc7364d8c865366160a7085d4e6b7'
assert len(manifest['files']) == 1279
assert result['exit'] == 0 and result['source_unchanged'] is True
assert report['outcomes'] == {'passed': 7} and report['deselected'] == 0
assert not report['failures'] and not report['skips']
assert '7 passed in 27.02s' in raw
paths = ['tests/unit/ctl/test_risk_command.py', 'tests/unit/ctl/risk_support.py', 'src/trader/admin/ctl/risk_wiring.py']
pins = {path: manifest['files'][path] for path in paths}
assert pins == {
    paths[0]: '68c11c3535a9d990726bb0ee5c6187cb88163874398d099ac0b3c6915a7430ad',
    paths[1]: 'a74b7b6bb04517f6c5c67bb96c02ea5bad3a5fdcbcbdcbf34ce29f804ea957f5',
    paths[2]: '8cd551c7ea01444f8a28a413f37f68ca384dc64b56ad6cef7df06aeedcf2c80b',
}
module = ast.parse((ARCHIVE / 'source' / paths[0]).read_bytes())
counts = {}
for name in ('test_r12_catalog_read_recovery_requires_a_fresh_native_publication', 'test_r12_full_command_missing_or_conflicted_listing_remains_refused', 'test_r12_check_computes_a_preview_on_one_native_public_graph'):
    node = next(row for row in module.body if isinstance(row, ast.FunctionDef) and row.name == name)
    params = [decorator for decorator in node.decorator_list if isinstance(decorator, ast.Call) and ast.unparse(decorator.func) == 'pytest.mark.parametrize']
    assert len(params) == 1
    counts[name] = len(params[0].args[1].elts)
assert list(counts.values()) == [3, 2, 2]
document = {
    'status': 'ACTUAL_NATIVE_CONTRACT7_GREEN',
    'head': manifest['head'], 'files': 1279,
    'manifest_sha256': hashlib.sha256((ARCHIVE / 'manifest.json').read_bytes()).hexdigest(),
    'archive_sha256': manifest['archive_sha256'], 'source_pins': pins,
    'raw_result': str(RUN / 'result.json'), 'raw_log_sha256': result['log_sha256'],
    'actual_report': report, 'case_seconds': '27.02', 'native_pytest_seconds_rounded': '28.9',
    'native_machine': gate['machine'], 'native_python': gate['python'], 'native_max_rss_kib': gate['max_rss_kib'],
    'all_1279_immutable_source_pins_unchanged': True,
    'actual_selectors': json.loads((RUN / 'selection.json').read_bytes())['command'],
    'distinct_selected_case_counts_confirmed_by_frozen_decorators_and_actual7report': counts,
    'proved_contracts': [
        'Direct original helper after two actual native listing preparation reads: one genuine native clock winner then fresh second read opens actual OwnedInstruments.',
        'Three deliberate native clock winners consume3real reads and keep actual owned scope unavailable.',
        'Actual missing vendor row consumes1real read and remains unavailable.',
        'Both real full-command negative controls keep original shareddeadline and compute native unmapped refusal with no financial effects.',
        'Unchanged real full-command PAPER and SIMULATION positives compute native code0/approved preview with no financial effects.',
    ],
    'no_full_command_deadline_override': True,
    'no_production_clock_limits_gates_or_wiring_edits': True,
    'oracle_mapping': str(HERE / 'contract-applied-final/receipt.json'),
    'static_receipt': str(ROOT / '.cache/continuation-20261024/r12-clock-repair/catalog-contract-v2-static-r2/receipt.json'),
    'historical_A70_failure_and_cause': 'Raw failure retained; exact old full-load cause still not measured. The deterministic unit-contract coupling is removed by explicit test separation, not claimed product repair.',
    'fullgate_OOM': 'UNKNOWN; bounded native7 peak alone does not establish whole-suite memory behavior.',
    'previous_native1': 'Preserved separate accepted observation; not replayed unchanged or counted as one of these7 without changed fixture.',
    'extra_H4_mutation_credit': 0,
    'tracked_source_Git_docs_stop_or_public_network_actions': 0,
    'phase4_complete': False,
}
out = HERE / 'native-contract7-verification.json'
assert not out.exists()
out.write_text(json.dumps(document, indent=2, sort_keys=True) + '\n', encoding='ascii')
print(json.dumps({'path': str(out), 'sha256': hashlib.sha256(out.read_bytes()).hexdigest(), 'cases': counts, 'manifest_sha256': document['manifest_sha256']}))
