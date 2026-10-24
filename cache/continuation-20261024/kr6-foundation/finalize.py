"""Truthful KR6 foundation evidence accounting; this does not run any check."""
import ast
import hashlib
import json
from pathlib import Path
import xml.etree.ElementTree as ET

ROOT = Path('C:/Users/NSDAA/CRYPTO')
WT = ROOT/'.claude/worktrees/codex-kr6-public-foundation'
EVIDENCE = ROOT/'.cache/continuation-20261024/kr6-foundation'

def read(name):
    return json.loads((EVIDENCE/name).read_text(encoding='utf-8'))

def cases(name):
    result = {}
    for case in ET.parse(EVIDENCE/name/'junit.xml').findall('.//testcase'):
        node = case.attrib['classname'].replace('.', '/') + '.py::' + case.attrib['name']
        assert not any(case.find(tag) is not None for tag in ('failure', 'error', 'skipped'))
        result[node] = {'evidence': name+'/junit.xml', 'result': 'PASS'}
    return result

final = read('ruff-final/receipt.json')['pins_after']
for name, digest in final.items():
    assert hashlib.sha256((WT/name).read_bytes()).hexdigest() == digest
fixture_manifest = read('fixture-manifest.json')
for entry in fixture_manifest.values():
    assert Path(entry['source']).read_bytes() == Path(entry['destination']).read_bytes()
    assert hashlib.sha256(Path(entry['destination']).read_bytes()).hexdigest() == entry['sha256']
baseline, affected, restored = cases('pytest-initial'), cases('pytest-outcomes-final'), cases('restored-429')
assert len(baseline) == 117 and len(affected) == 82 and len(restored) == 1
assert set(affected) <= set(baseline) and set(restored) <= set(affected)
union = baseline | affected | restored
assert len(union) == 117
initial_pins = read('pytest-initial/receipt.json')['pins_after']
test = 'tests/unit/adapters/kraken/test_budget.py'
current = (WT/test).read_text(encoding='utf-8')
initial_spelling = current.replace(r'\uff11\uff12', '\uff11\uff12')
assert ast.dump(ast.parse(current)) == ast.dump(ast.parse(initial_spelling))
assert hashlib.sha256(initial_spelling.encode('utf-8')).hexdigest() == initial_pins[test]
assert initial_pins['src/trader/adapters/kraken/budget.py'] == final['src/trader/adapters/kraken/budget.py']
for kind in ('ruff-final', 'mypy-final', 'format-check'):
    evidence = read(kind+'/receipt.json')
    assert evidence['returncode'] == 0 and evidence['pins_unchanged']
    assert evidence['pins_after'] == final
mutation = read('K6-5/receipt.json')
assert mutation['source_restored_byte_exact']
assert mutation['restored_sha256'] == final['src/trader/adapters/kraken/budget.py']
imports = {}
for name in ('src/trader/adapters/kraken/outcomes.py', 'src/trader/adapters/kraken/budget.py'):
    tree = ast.parse((WT/name).read_text(encoding='utf-8'))
    imports[name] = [n.module if isinstance(n, ast.ImportFrom) else a.name for n in ast.walk(tree)
                    if isinstance(n, (ast.Import, ast.ImportFrom))
                    for a in (n.names if isinstance(n, ast.Import) else [None])]
    source = (WT/name).read_text(encoding='utf-8')
    assert 'https://' not in source and 'wss://' not in source
    assert all(not any(forbidden in module for forbidden in ('.binance', '.bybit', '.okx', 'signing', 'http', 'socket', 'safebox')) for module in imports[name])
receipt = {
    'status': 'OFFLINE_FOUNDATION_FOCUSED_GREEN_INDEPENDENT_REVIEW_PENDING',
    'scope': 'Preparatory KR6 classifier and injected-clock budget only; NOT full KR6 acceptance/runtime adoption',
    'worktree': str(WT), 'files_sha256': final,
    'functional': {'distinct_pass': 117, 'fail': 0, 'error': 0, 'skip': 0,
        'initial_run': '117PASS', 'changed_outcomes_and_429_final': '82PASS',
        'reuse': '35 unaffected budget cases retained; budget kernel byte-identical and test Unicode escape cleanup AST/old-SHA equivalence proved',
        'mutation_restoration_recheck': '1PASS, no extra distinct credit'},
    'static': {'ruff': 'PASS 5files', 'format_check': 'PASS 5files', 'strict_mypy': 'PASS 5files'},
    'mutation': mutation,
    'fixtures': {'files': 5, 'bytes': sum(v['bytes'] for v in fixture_manifest.values()),
                 'byte_exact_source_and_destination': True, 'manifest': 'fixture-manifest.json'},
    'source_imports': imports,
    'preliminary_review': 'Independent reviewer identified overlapping regex separators; fixed before first117PASS, malformed long-whitespace case included',
    'historical_red': ['ruff-initial/run.log: 19 genuine style findings; preserved; wrapper stdout cp1256 print failed after saving result',
                       'mutant-429/run.log: intentional K6-5 actual behavioral failure; restored byte-exact'],
    'pending': ['Independent final review receipt', 'Parent native Linux focused acceptance if assigned',
                'Full KR6 remaining clients/parsers/runtime adoption and prerequisite gates',
                'venue.kraken.public_rps registry/runtime integration belongs to later KR9; no new setting registered'],
    'not_run': 'No network, signing, account/write/private calls; no existing fullgate/ARM/P5 campaign duplicated',
}
(EVIDENCE/'final-verification.json').write_text(json.dumps(receipt, indent=2)+'\n', encoding='utf-8')
(EVIDENCE/'selection-nodes.json').write_text(json.dumps({'nodes': union, 'distinct_nodes': len(union)}, indent=2)+'\n', encoding='utf-8')
print(json.dumps({'status': receipt['status'], 'distinct_pass': len(union), 'sha256': hashlib.sha256((EVIDENCE/'final-verification.json').read_bytes()).hexdigest(), 'receipt': str(EVIDENCE/'final-verification.json')}))
