from pathlib import Path
import ast
import hashlib
import json
import subprocess

q = Path(__file__).parent
head = subprocess.check_output(['git', 'rev-parse', 'HEAD'], text=True).strip()
assert not subprocess.check_output(['git', 'status', '--porcelain'])
paths = ('src/trader/execution/guard.py', 'src/trader/sys/service/guard_group.py',
         'tests/unit/execution/test_guard_group.py')
pins = {p: hashlib.sha256(Path(p).read_bytes()).hexdigest() for p in paths}
protect = 'tests/hardening/h5/rows/protect.json'
old = json.loads(subprocess.check_output(['git', 'show', '516f62fc7:' + protect]))
new = json.loads(Path(protect).read_text(encoding='utf-8'))
assert [a['id'] for a,b in zip(old,new) if a != b] == ['E12R-G03']
tree = ast.parse(Path(paths[-1]).read_text(encoding='utf-8'))
functions = [n.name for n in tree.body if isinstance(n,ast.FunctionDef) and n.name.startswith('test_')]
out = {
    'status': 'AUTHOR_STOPPED_FOR_ONE_ROOT_INTEGRATED_REVIEW',
    'current_clean_doc_head': head,
    'executed_fixture_source': 'eb888dc3f72dccb434f48db36eaaabb412233de6',
    'product_source_exact': 'e9f35fccaa765799b879531e8808a8777031759f',
    'released_P6_base': 'd0258f099',
    'reviewed_control_dependency': '516f62fc7',
    'own_source_pins': pins,
    'own_row': next(r for r in new if r['id'] == 'E12R-G03'),
    'all_other_rows_exact_to_reviewed_control': True,
    'test_functions': len(functions),
    'new_literal_cases': 27,
    'static3': 'Ruff/format/strictmypy PASS',
    'actual_receipts': {
        'first36': 'first36/ACTUAL_FIRST_RED_QUALIFICATION.json',
        'failed27_remedy': 'fixture-paper-v2/ACTUAL_FAILED27_REMEDY_QUALIFICATION.json',
        'fixture_delta': 'fixture-paper-v2/FIXTURE_CANONICAL_DELTA_PROOF.json',
    },
    'source_only_open_concern': 'Captured-owner check is not repeated between handler awaits; no actual service private-ref replacement found. Separate boundary trace pending.',
    'no_fresh36_or_old32_replay': True,
    'native_factory_PAPER_writer_ARM_full_gate_phase_accepted': False,
}
(q / 'INTEGRATED_REVIEW_READY.json').write_text(json.dumps(out,indent=2)+'\n',encoding='utf-8')
(q / 'own-source.patch').write_bytes(subprocess.check_output(['git','diff','--binary','d0258f099',head,'--',*paths]))
print(head, hashlib.sha256((q/'INTEGRATED_REVIEW_READY.json').read_bytes()).hexdigest(), pins)
