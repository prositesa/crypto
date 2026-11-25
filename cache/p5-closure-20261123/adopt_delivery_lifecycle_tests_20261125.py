from pathlib import Path
from datetime import datetime, timezone
import ast
import difflib
import hashlib
import importlib.util
import json
import subprocess
import sys

R = Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
C = Path('C:/Users/NSDAA/CRYPTO')
A = C / '.cache/integration/p5-continuity-20261124'
BEFORE = '39cced2b2ec316cbbcd2ede5b62a9a5381f42c41'
BASE = 'cf152a666254f2d51489c06dfbedaf1c640097a9'
PACKET = R / '.cache/p5-delivery-role-tests-20261125/frozen-v3'
TARGET = 'tests/unit/service/test_native_paper_query_lifecycle.py'
MANIFEST_SHA = '0134481e6809036cf5e5941b0989f85e93b8cf07906ab0d661b124c0b52eea82'

def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    value = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value

def sha(raw):
    return hashlib.sha256(raw).hexdigest()

g = module('delivery_tests_git', R / '.cache/p5-closure-20261123/checked_git_evidence.py')
c = module('delivery_tests_commit', C / '_wf/codex-01a20b61/checked_commit.py')
assert g.git(R, 'rev-parse', 'HEAD') == BEFORE and not g.git(R, 'status', '--porcelain')
out = A / 'delivery-lifecycle-tests-20261125'
out.mkdir(exist_ok=True)
assert not (out / 'source-proof.json').exists()
custody = out / 'author'
custody.mkdir(exist_ok=True)
proc = subprocess.run([sys.executable, '-I', '-X', 'utf8', str(R / '.cache/p5-closure-20261123/preserve_source_packet.py'), str(PACKET / 'packet.json'), MANIFEST_SHA, str(custody)], capture_output=True)
(out / 'custody.stdout.txt').write_bytes(proc.stdout)
(out / 'custody.stderr.txt').write_bytes(proc.stderr)
assert proc.returncode == 0, proc.stderr.decode('utf-8', 'replace')
old, new = (R / TARGET).read_bytes(), (PACKET / 'candidate.py').read_bytes()
assert sha(old) == 'd5fe356280b1c2caee6de2be8db028f4daed4a32b5dabab232393f21cd675e73'
assert sha(new) == 'ccaaf9a364db7279bffa537bc5f8ee308d80600508e3418a3b150fbcbd923437'
assert old == (PACKET / 'original.py').read_bytes()
ast.parse(new)
raw = (PACKET / 'proposal.patch').read_bytes()
assert sha(raw) == '9d557c284df0dc39dc206067b98db71bf987bd532f98492a3ead23fa4f6451db'
expected = ''.join(difflib.unified_diff(old.decode().splitlines(keepends=True), new.decode().splitlines(keepends=True), fromfile='a/' + TARGET, tofile='b/' + TARGET)).encode()
assert raw.replace(b'\r\n', b'\n') == expected
patch = out / 'proposal.lf.patch'
patch.write_bytes(expected)
g.runner(['git', '-C', str(R), 'apply', '--check', str(patch)])
assert (R / TARGET).read_bytes() == old
(R / TARGET).write_bytes(new)
note = ('Four genuine operational-delivery lifecycle controls adopted: startup/S9 separation and fresh READY slot release; busy refusal preserves another real read loan; actual caller cancellation joins exact opener and retains raw debt/cursor; Source.close/quiesce joins actual read loan and retains FAULTED debt. Original delegates/arguments/results and original17 definitions/112 assertions held. Functional waits use existing audited FJW inputs off loop; intrinsic protection5s unchanged. No fabricated native receipt/binding/loan, filtered debt, clock restamp or success suppression. Author static GREEN is preparation only; one combined full frozen PG/SAME source+test review and changed codec/lifecycle/Fill x86/test3 diagnostics next. All18/full affected/broader gates/mutations/final merged-tree review/merge/release/deploy OPEN.')
p = R / 'docs/HANDOFF.md'
raw = p.read_bytes()
rows = raw.decode().splitlines(keepends=True)
for prefix, value in {
    '| P5-JOURNAL-OWN-FULL-LATENCY-CACHE |': '| P5-JOURNAL-OWN-FULL-LATENCY-CACHE | Root Codex01a20925 / win-naji; SourceReuse packet adopted, lease released | ' + note + ' |\n',
    '| Phase5 full closure |': '| Phase5 full closure | Root Codex01a20925 / win-naji | QUERY codec/predecessor repair plus4 genuine lifecycle controls adopted. Combined full PG/SAME review/changed actual runtime next; all18OPEN. |\n',
}.items():
    i, = [i for i, row in enumerate(rows) if row.startswith(prefix)]
    rows[i] = value
i, = [i for i, row in enumerate(rows) if row.startswith('- **Current P5 source:**')]
rows[i] = rows[i].replace('SourceReuse still owns the disjoint genuine operational lifecycle test batch.', note)
assert p.read_bytes() == raw
p.write_text(''.join(rows), newline='\n')
p = R / 'docs/evidence/phase-5/report.md'
text = p.read_text()
assert text.count('SourceReuse still owns the disjoint genuine operational lifecycle test batch.') == 1
p.write_text(text.replace('SourceReuse still owns the disjoint genuine operational lifecycle test batch.', note), newline='\n')
p = R / 'docs/spec/mistakes-ledger.md'
p.write_text(p.read_text() + '\n\n### 2026-11-25 — Preserve the observed packet schema before source adoption\n\nThe lifecycle delivery used files mapping absolute source names directly to SHA strings. The existing custody helper accepted dictionary rows and refused before any tracked write; original refusal was preserved in delivery-lifecycle-tests-20261125/custody.stderr.txt. Extend the shared helper to normalize only this observed string row into its SHA declaration, retaining whole-packet hash/path confinement/duplicate/size/destination validation before every copy. Read the exact packet and helper schemas together before adopting; no unchecked copy or bypass. The actual successful custody run verifies the correction.\n', newline='\n')
files = [TARGET, 'docs/HANDOFF.md', 'docs/evidence/phase-5/report.md', 'docs/spec/mistakes-ledger.md']
assert set(g.git(R, 'diff', '--name-only').splitlines()) == set(files)
c.pipeline(R, 'test: cover real operational paper query ownership and retirement', files, 'HEAD:claude/p5-path-merge', g.runner, expected_head=BEFORE)
head = g.git(R, 'rev-parse', 'HEAD')
proof = dict(base=BEFORE, head=head, clean=not bool(g.git(R, 'status', '--porcelain')), paths=[dict(path=TARGET, base_sha256=sha(old), sha256=sha(new))], author_manifest_sha256=MANIFEST_SHA, runtime=False)
(out / 'source-proof.json').write_text(json.dumps(proof, indent=2) + '\n')
combined = A / 'query-evidence-lifecycle-20261125'
combined.mkdir(exist_ok=False)
changed = g.git(R, 'diff', '--name-only', BASE, head, '--', 'src', 'tests', 'scripts').splitlines()
assert set(changed) == {TARGET, 'src/trader/store/repos/paper.py', 'src/trader_domain/exec_journal.py', 'tests/unit/execution/test_liquidation_metadata.py'}
union = dict(base=BASE, head=head, clean=proof['clean'], paths=[dict(path=path, sha256=sha((R / path).read_bytes())) for path in changed], independent_review='OPEN_REQUIRED', runtime=False)
(combined / 'source-proof.json').write_text(json.dumps(union, indent=2) + '\n')
p = A / 'current-v7.json'
v = json.loads(p.read_text())
assert v['p5_root_head'] == BEFORE and v['p5_current_root_code_head'] == BEFORE
v.update(p5_root_head=head, p5_current_root_code_head=head, p5_delivery_lifecycle_test_union=proof, p5_query_evidence_lifecycle_combined=union, next='Combined full frozen PG/SAME source+tests review, then genuine codec/lifecycle/Fill x86/test3 diagnostics. All18OPEN.', updated_utc=datetime.now(timezone.utc).isoformat())
p.write_text(json.dumps(v, indent=2) + '\n')
(C / '.cache/p5-closure-20261123' / Path(__file__).name).write_bytes(Path(__file__).read_bytes())
print(json.dumps(dict(head=head, source_files=0, test_files=1, combined_paths=changed, phase_acceptance=False)))
