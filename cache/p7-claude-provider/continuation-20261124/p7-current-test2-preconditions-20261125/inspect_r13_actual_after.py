import ast
import hashlib
import json
import subprocess
import zipfile
from pathlib import Path

root = Path('C:/Users/NSDAA/CRYPTO')
packet = root / '.cache/p7-claude-provider/continuation-20261124/b6-journal-own-seal-adoption-r13-01a20b62'
label = 'DIAG-P7-JOURNAL-REUSE-BB06D5B-B-20261125'
head = 'bb06d5baadbdecaa69e264a61f4fdb14db1869fb'
base = 'e6da23e7697c4a26d212c474536696e50880c976'
product = 'src/trader/agent/brain/journal.py'
test = 'tests/unit/brain/test_journal_own_seal_cost_r13.py'
sha = lambda data: hashlib.sha256(data).hexdigest()
git = lambda *args: subprocess.check_output(['git', *args], cwd=root)
out = Path(__file__).resolve().parent / 'R13_ACTUAL_AFTER_PARENT_INSPECTION.json'
assert not out.exists()
result_raw = (packet / label / 'result.json').read_bytes()
result = json.loads(result_raw)
assert result['head'] == head and result['base'] == base
assert result['status'] == 'DIAG_GREEN' and result['exit'] == 0
assert result['worktree_removed'] and not Path(result['frozen']).exists()
assert result['workflow_pins_before'] == result['workflow_pins_after']
assert result['selectors'] == [test]
assert result['scope'] == 'DIAGNOSTIC_NOT_QUALIFYING'
assert result['summary_body']['steps']['pytest-B']['report'] == {
    'exit_status': 0, 'outcomes': {'passed': 2}, 'deselected': 0,
    'failures': [], 'skips': {}, 'skip_ids': {}}
receipt_raw = Path(result['receipt']).read_bytes()
receipt = json.loads(receipt_raw)
assert receipt == result['receipt_record']
assert receipt['state'] == 'TERMINAL' and receipt['exit'] == 0
assert receipt['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED'
for moment in ('before', 'after'):
    assert receipt[moment]['head'] == head and receipt[moment]['detached']
    assert receipt[moment]['status_porcelain'] == []
assert receipt['before']['tracked_index_sha256'] == receipt['after']['tracked_index_sha256']
archive = Path(result['archive'])
assert sha(archive.read_bytes()) == result['archive_sha256'] == '0c0ca92f7f01478b97638831517b01d3277d349df6731059be40184a9d68e9c5'
with zipfile.ZipFile(archive) as bundle:
    names = bundle.namelist()
    assert len(names) == len(set(names)) and bundle.testzip() is None
    summaries = [n for n in names if n.endswith('/summary.json')]
    assert len(summaries) == 1
    assert json.loads(bundle.read(summaries[0])) == result['summary_body']
    archive_count = len(names)
before = git('show', f'{base}:{product}')
after = git('show', f'{head}:{product}')
test_bytes = git('show', f'{head}:{test}')
assert sha(before) == '6704a611f935c7028ae66167597acbe7aca4dde97f0cfad1b2da38c2dae59bd6'
assert sha(after) == '0bf7a89ff3b4185b7527ec96b03b2e4ccf9b9e31919f02853e3f8aa64db8a902'
assert sha(test_bytes) == 'c37e8b26524fb05b291cb2ee068dd31c5638edec54234cc6eaab7fc330cd465b'
assert before.replace(b'entry = read_entry(JournalEntry.seal(self.tip, record).line())', b'entry = JournalEntry.seal(self.tip, record)') == after
ast.parse(after)
ast.parse(test_bytes)
names = git('diff', '--name-only', base, head).decode().splitlines()
assert set(names) == {product, test, 'docs/HANDOFF.md', 'docs/spec/lessons.md', 'docs/spec/mistakes-ledger.md'}
pg = json.loads((packet / 'PREGATE_BB06_BASE_E6DA/RESULT.json').read_bytes())
assert pg['exit'] == 0 and pg['before_after_source_and_tool_held']
markers = pg['literal_scope_and_markers']
b = json.loads(next(row.removeprefix('PREGATE-AFFECTED ') for row in markers if row.startswith('PREGATE-AFFECTED ')))
a = json.loads(next(row.removeprefix('PREGATE-LEG-A ') for row in markers if row.startswith('PREGATE-LEG-A ')))
assert len(b) == 31 and a == [test]
assert 'tests/architecture' in b and 'tests/hardening' in b
observed = {
    'format': 'p7.r13.actual-after.parent-inspection.v1',
    'head': head, 'base': base, 'result_sha256': sha(result_raw),
    'receipt_sha256': sha(receipt_raw), 'archive_sha256': sha(archive.read_bytes()),
    'archive_unique_CRC_summary_members_verified': archive_count,
    'source2_exact_and_outside_source_held': True,
    'outcomes': {'passed': 2}, 'receipt_source_index_clean_unchanged': True,
    'owned_frozen_absent': True, 'workflow_inputs_held': True,
    'bounded_full_static_PG_exit': 0, 'literal_B': b, 'literal_required_A': a,
    'original_result_never_merge_field': result['never_merge'],
    'metadata_scope_clarification_requested_from_writer': True,
    'mutant_from_this_inspection': 'NOT_YET_DELIVERED',
    'qualification_or_native_or_phase_or_timing_gain_granted': False,
}
out.write_bytes((json.dumps(observed, indent=2) + '\n').encode())
print(json.dumps({'path': str(out), 'sha256': sha(out.read_bytes()), 'archive_members': archive_count, 'outcomes': {'passed': 2}}))
