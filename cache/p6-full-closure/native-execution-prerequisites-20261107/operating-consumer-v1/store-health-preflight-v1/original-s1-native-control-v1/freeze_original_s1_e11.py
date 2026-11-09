import ast
import hashlib
import io
import json
import subprocess
import tarfile
from pathlib import Path

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p5-store-health-original-control'
Q = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/operating-consumer-v1/store-health-preflight-v1/original-s1-native-control-v1'
BASE = '0d6b66a5c39aee231b3f3df851f42fee72a95a8c'
CLAIM = 'b57d447e5f0947e135f03d4ccb5e38d81a1cdbfd'
TEST = 'tests/unit/store/test_store_s1_original_witness.py'
assert subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=W, text=True).strip() == CLAIM
archive = subprocess.check_output(['git', 'archive', '--format=tar', BASE], cwd=W)
with tarfile.open(fileobj=io.BytesIO(archive)) as bundle:
    original = {node.name: bundle.extractfile(node).read() for node in bundle.getmembers() if node.isfile()}
for name, body in original.items():
    if name != 'docs/HANDOFF.md':
        assert (W / name).read_bytes() == body, name
tree = ast.parse((W / TEST).read_text(encoding='utf-8'))
cases = [node.name for node in tree.body if isinstance(node, ast.FunctionDef) and node.name.startswith('test_')]
assert cases == ['test_original_s1_reopens_existing_check_violation_without_detecting_it']
assert not any(isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == 'parametrize' for node in ast.walk(tree))
imports = [ast.unparse(node) for node in tree.body if isinstance(node, (ast.Import, ast.ImportFrom))]
assert all('health_' not in line and '_NATIVE' not in line for line in imports)
digest = hashlib.sha256((W / TEST).read_bytes()).hexdigest()
selector = TEST + '::' + cases[0]
proof = {
    'grade': 'TESTONLY_ORIGINAL_DEFECT_WITNESS_NATIVE1_UNRUN_NOT_HEALTH_ACCEPTANCE',
    'source_base': BASE, 'claim_head': CLAIM,
    'worktree': str(W), 'branch': 'codex/p5-store-health-original-control',
    'all_original_nonHF_files_BYTE_EXACT': len(original) - 1,
    'all_original_product_BYTE_EXACT': sum(name.startswith('src/') for name in original),
    'all_original_test_BYTE_EXACT': sum(name.startswith('tests/') for name in original),
    'method': 'One git archive0d6 -> raw bytes comparison; no module imports/test execution',
    'new_whole_test': TEST, 'test_sha256': digest, 'selector': selector,
    'imports_original_APIs_only': imports,
    'reserved_parametrize': 'NONE',
    'actual_subject': 'Actual original ExecutionStoreRuntime.open_writer -> original WriterThread.open/migrate/audit verify -> existing startup grade real COMMIT accepts the same pre-existing event_cursor CHECK violation. Actual quick_check still reports it. Native original outcome is UNRUN, never inferred from HOST.',
    'fixture': 'Same original table, last_seq=-1 only, original valid audit FK, original unchanged schema_digest/observe_schema/AuditLog.verify, no extra table/schema/authorizer change. Synthetic negative DATA only.',
    'cleanup': 'Both actual WriterThreads and Runtime close in finally. A further original native Store reacquires the same real OS writer lock and closes its handle, with CHECK failure still present. Not repaired healthy data.',
    'checks': {'ruff1': 'GREEN', 'format1': 'GREEN', 'strict_mypy1': 'GREEN', 'native1': 'UNRUN', 'current_default_PG': 'NEXT_ON_CLEAN_FREEZE', 'Root_review': 'PENDING'},
    'limits': 'A PASS proves ORIGINAL DEFECT only; this deliberate witness branch/test is NEVERMERGE. Corrected current health922 scope22+old1 separate and UNRUN. No old20/44/native/performance/phase acceptance upgrade.',
    'preparation': 'Ruff required explicit bounded diagnostic print annotation; fixed before native. No fabricated product RED/GREEN. Normal sync31257 invoked before code, pending/LOCK_HELD handled without override.',
}
path = Q / 'SOURCE_PROOF_E11.json'
path.write_text(json.dumps(proof, indent=2) + '\n', encoding='utf-8')
sha = hashlib.sha256(path.read_bytes()).hexdigest()
hf = W / 'docs/HANDOFF.md'
before = hf.read_bytes()
text = before.decode('utf-8')
prior = next(line for line in text.splitlines() if line.startswith('E11 / e11_takeover / win-naji CURRENT ORIGINAL_S1_WITNESS '))
now = ('E11 / e11_takeover / win-naji CURRENT ORIGINAL_S1_WITNESS SOURCE_FROZEN_STATIC1_GREEN_NATIVE1_UNRUN. '
       f'Proof {sha}, base original0d6b66a5c39aee231b3f3df851f42fee72a95a8c / precode claimb57d447e. '
       f'NEW standalone {TEST} uses ONLY original APIs, real SystemClock/nativeCore/SQLite and long functional journal waits. '
       'Actual existing event_cursor last_seq=-1 retains original schema/FK/audit; original ExecutionStoreRuntime→Writer reopen is expected to accept it and quick_check must still exposeCHECKfailure, with actual Store/OS lock/handle retirement. '
       f'All{len(original)-1} original nonHF files BYTEEXACT, all product/oldtests unchanged. Ruff/format/strictmypy1 GREEN, reserved selectors source-qualified; native1 UNRUN/Root review-currentPG next. '
       'Native PASS means ORIGINAL DEFECT witness only, NEVER health/phase acceptance; branch NEVERMERGE. Corrected health922 remains frozen/separate/native22UNRUN. No new health imports or old20/44 replay, no author native; normal sync31257 invoked/no override.')
assert text.count(prior) == 1
text = text.replace(prior, now, 1)
old_row = next(line for line in text.splitlines() if line.startswith('| P5 Store S1 original native causal witness |'))
row = '| P5 Store S1 original native causal witness | E11 test-only / Root native / win-naji | SOURCE_FROZEN ' + sha[:8] + '; all original product/oldtests BYTEEXACT0d6, new1 actual Runtime/Writer reopen/quick_check/close witness UNRUN. Ruff/format/strictmypy1 GREEN, currentPG/Rootreview then Root native1 before correctedhealth22. PASS means ONLY original defect; NEVERMERGE/no phase credit. |'
assert text.count(old_row) == 1
text = text.replace(old_row, row, 1)
old_summary = next(line for line in text.splitlines() if line.startswith('- E11 يجهّز شاهدًا فعليًا على المصدر الأصلي'))
text = text.replace(old_summary, '- جاهز شاهد واحد على المصدر الأصلي لقبول حالة SQLite المعيبة: فحوص المصدر والتنسيق والأنواع ناجحة، والفحص الفعلي لم يُنفذ بعد. نجاح هذا الشاهد يثبت العيب القديم فقط؛ مصدر الإصلاح وضوابطه الاثنان والعشرون منفصلان وثابتان للمراجعة والفحص التالي.', 1)
assert hf.read_bytes() == before
hf.write_text(text, encoding='utf-8', newline='\n')
print(json.dumps({'proof_sha256': sha, 'test_sha256': digest, 'selector': selector, 'all_original_files_exact': len(original) - 1}))
