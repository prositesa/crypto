import ast
import hashlib
import json
from pathlib import Path

ROOT = Path('C:/Users/NSDAA/CRYPTO')
WT = ROOT / '.claude/worktrees/p5-native-reconciliation-runtime'
Q = Path(__file__).parent
actual = json.loads((Q / 'ABSENCE6B_ACTUAL.json').read_text(encoding='utf-8'))
assert actual['clean_unchanged'] and actual['exit_code'] == 1
assert actual['receipt']['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED'
label = actual['receipt']['label']
raw = WT / '.cache/linux-gate' / label / 'run-0001/pytest-A.log'
text = raw.read_text(encoding='utf-8')
assert '1 failed in 3.39s' in text
assert 'OWNERSHIP_POSITION_ABSENCE_FUTURE_CLOCK_REFUSED' in text
source_path = WT / 'src/trader/store/repos/execution.py'
source = source_path.read_text(encoding='utf-8')
module = ast.parse(source)
consumer = next(n for n in ast.walk(module) if isinstance(n, ast.FunctionDef) and n.name == 'position_absence_pending')
old = '        # Source captures the original Clock once for the whole FULL batch.\n        # A second SystemClock sample cannot equal that earlier capture exactly.\n        if projection.ts_utc_ns > now(self.owner.clock):\n            raise RepositoryConflictError("OWNERSHIP_POSITION_ABSENCE_FUTURE_CLOCK_REFUSED")'
assert source.count(old) == 1
new = '        # The original Source owns the captured corrected cut. Raw host time is\n        # a different clock domain and cannot veto that already captured value.\n        if type(projection.ts_utc_ns) is not int or not 0 <= projection.ts_utc_ns <= MAX_SQL_INT:\n            raise RepositoryConflictError("OWNERSHIP_POSITION_ABSENCE_CAPTURED_CUT_REFUSED")'
cause = {
    'grade': 'ACTUAL_ORIGINAL_CONSUMER_NATIVE_CAUSE_MEASURED_NOT_FULL_SOURCE_ACCEPTANCE',
    'head': actual['before']['head'], 'tree': actual['before']['tree'],
    'label': label, 'receipt_identity': actual['receipt']['identity'],
    'actual_counts': {'passed': 0, 'failed': 1, 'unrun': 5, 'seconds': 3.39},
    'actual_selector': actual['scope']['literal_selectors_in_order'][0],
    'raw_path': str(raw), 'raw_sha256': hashlib.sha256(raw.read_bytes()).hexdigest(),
    'consumer': 'src/trader/store/repos/execution.py::IntentRepository.position_absence_pending',
    'consumer_ast_sha256': hashlib.sha256(ast.dump(consumer, include_attributes=False).encode()).hexdigest(),
    'module_sha256': hashlib.sha256(source_path.read_bytes()).hexdigest(),
    'cause': 'Actual original owned RepositoryClock probe produced exact int corrected UTC greater than raw host UTC; the original test assertions, strict paired LIVE insert, original proof.body and original physical before-row CAS reached the consumer raw-host comparison, which refused the genuine corrected cut at execution.py1121-1122.',
    'boundaries': 'Actual native Store/owned Clock with synthetic exchange time and proof DATA. No Source pass/adoption, exchange absence, RootREADY, financial or LIVE permission acceptance. Earlier915 ROW_AUDIT_BOOK_REFUSED remains distinct setup RED. Remaining negative offset/Count/MAX5 UNRUN.',
    'no_replayed_completed_scopes': ['supplier28', 'supplier20', 'earliest5', 'old8'],
}
proposal = {
    'grade': 'PRE_EDIT_PRECISE_CAUSE_BASED_PROPOSAL_ROOT_SCOPE_REQUIRED',
    'source_head': actual['before']['head'],
    'cause_packet': 'ABSENCE_CAUSE.json',
    'cause_packet_sha256': hashlib.sha256((json.dumps(cause, indent=2) + '\n').encode()).hexdigest(),
    'files_nodes': {'src/trader/store/repos/execution.py': ['existing MAX_SQL_INT models import only', 'IntentRepository.position_absence_pending exact raw-host fence replacement only']},
    'old': old, 'proposed': new,
    'semantics': 'Keep original proof.body exact; it already requires an exact-int nonnegative as_of and exact projection.ts == as_of. Replace the invalid raw-host comparison with strict original SQL Count type/range of the captured projection timestamp, rejecting bool/negative/overflow before any effect while accepting inclusive MAX as DATA. Import the existing models.MAX_SQL_INT constant; no new clock source or resampling.',
    'unchanged': ['original native writer/owner/FULL/transaction guards', 'original closed proof/hash/scope/cut equality codec', 'actual before-row and audit-sequence CAS', 'original append/adjacent replace/effect references', 'original financial/full-marker replay and owner authorization', 'all existing six tests and shared helpers', 'all other methods/imports except one existing models constant'],
    'not_granted': ['new capability from DATA', 'current/foreign boot reinterpretation', 'Source readiness or financial authority', 'new clock/GET/SQL schema/cache/pool', 'mapper-native equivalence', 'effect/debt clearing'],
    'next_actual_native': {'scope': actual['scope']['literal_selectors_in_order'], 'order': 'failed positive-offset first/-x, then unrun negative-offset/Count3/inclusiveMAX only', 'preconditions': 'Root narrow source release; same-commit existing lesson/HF claim; whole-module inverse and all tests exact; static/grants/current defaultPG; Root resource release; no completed5/20/28/8 replay'},
}
for name, data in [('ABSENCE_CAUSE.json', cause), ('ABSENCE_REMEDY_PROPOSAL.json', proposal)]:
    target = Q / name
    target.write_text(json.dumps(data, indent=2) + '\n', encoding='utf-8', newline='\n')
    print(name, hashlib.sha256(target.read_bytes()).hexdigest())
