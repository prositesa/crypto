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
BASE = '9562f12feaf6d2d7e02eff687af7095589854d23'
PRODUCT = '911f2b47e71d120d10cf99f13239b32a5f279834'
FILL = 'tests/unit/service/test_native_paper_fill_protection.py'
LIFE = 'tests/unit/service/test_native_paper_query_lifecycle.py'
PACKET = R / '.cache/p5-workers/runtime-retirement-test-20261125/.cache/query-whole-result-20261125'
assert len(sys.argv) == 3
manifest = Path(sys.argv[1]).resolve(strict=True)
assert manifest.parent == PACKET

def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    value = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value

def sha(raw):
    return hashlib.sha256(raw).hexdigest()

g = module('query_difference_git', R / '.cache/p5-closure-20261123/checked_git_evidence.py')
c = module('query_difference_commit', C / '_wf/codex-01a20b61/checked_commit.py')
assert g.git(R, 'rev-parse', 'HEAD') == BASE and g.git(R, 'diff', '--name-only').splitlines() == [LIFE]
assert not g.git(R, 'diff', '--name-only', PRODUCT, 'HEAD', '--', 'src', 'scripts')
out = A / 'query-difference-observer-20261125'
out.mkdir(exist_ok=True)
assert not (out / 'source-proof.json').exists()
custody = out / 'core'
custody.mkdir(exist_ok=True)
proc = subprocess.run([sys.executable, '-I', '-X', 'utf8', str(R / '.cache/p5-closure-20261123/preserve_source_packet.py'), str(manifest), sys.argv[2], str(custody)], capture_output=True)
(out / 'custody.stdout.txt').write_bytes(proc.stdout)
(out / 'custody.stderr.txt').write_bytes(proc.stderr)
assert proc.returncode == 0, proc.stderr.decode('utf-8', 'replace')
old, new = (R / FILL).read_bytes(), (PACKET / 'fill.candidate.py').read_bytes()
assert sha(old) == '9e12c502c866709d426ce206fb15bc266f7ee9678b7dbfb41cd773e5d35c4be3'
assert sha(new) == 'a35f2b9d5a9ab86e1cafa468789b434be7f5acf195a3f671c48e94a5378bf43b'
ast.parse(new)
raw = (PACKET / 'query-whole.patch').read_bytes()
assert sha(raw) == 'cab5b09e4e56ffaabca936a88f2d85eb4d96446376626128c0931364473110a5'
expected = ''.join(difflib.unified_diff(old.decode().splitlines(keepends=True), new.decode().splitlines(keepends=True), fromfile='a/' + FILL, tofile='b/' + FILL)).encode()
assert raw.replace(b'\r\n', b'\n') == expected
patch = out / 'proposal.lf.patch'
patch.write_bytes(expected)
g.runner(['git', '-C', str(R), 'apply', '--check', str(patch)])
(R / FILL).write_bytes(new)
msg = ('Actual QUERY whole-result mismatch remains measured at original strict committed-Saved comparison; source does not establish its exact fields. Adopted ONE finite failure-only diagnostic in existing Fill fixture: original check exactly once, original exception preserved even if extraction fails, first exact failure only, at most4 transient traceback-frame visits, retain only two immutable result DTOs, no frame/owner/receipt/lifecycle; typed canonical comparison after subject horizon, max64nodes/16differences plus hashes, references cleared finally. Other failures scalar drops/unknown, no new profiler/clock/control/retry or success claim. Root actual preclose cursor-scope test repair retained; its first frozen static was RED only104charline/format, archived37c63ed4 and owned cleanup, now exact formatter layout applied. Root local unqualified Ruff preparation had no terminal, cause UNKNOWN; initial Stop-Process emitted errors, so its completion statement was superseded, original state preserved, exact own process identities rechecked and native taskkill plus zeroPID census verified cleanup. Use official detached static as authority. Previous CODEC12/NEW4four GREEN, LIFE cancel1GREEN/3RED and FillRED retained; native BUSY no pytest remains. Next ONE combined full frozen PG, Root direct test-only diagnostic review reusing unchanged product C0262f2ba5; then actual x86 field-difference run and corrected Source.close regression, separate frozen trees. No native retry before actual foreign holder ends. All18/46B2A/prior broader qualification/mutations/final review/merge/release/deploy OPEN.')
replacements = {
    '- **Current P5 source:**': '- **Current P5 source:** ' + msg + '\n',
    '- **P5-VERIFIED-SOURCE-UNION-': '- **P5-VERIFIED-SOURCE-UNION-20261125:** Finite actual query-result difference observer plus exact close-test formatting correction adopted. Product911f source/C0 unchanged; full frozen static and two real changed diagnostics next, all18OPEN.\n',
    '| Phase5 full closure |': '| Phase5 full closure | Root Codex01a20925 / win-naji | Actual difference observer and corrected close fixture adopted; full frozen static then x86 actual delta/close runs next. Product remains911f, nativebusy no test, all18OPEN. |\n',
    '| P5-RUNTIME-PROTECTION-RETIREMENT-CACHE |': '| P5-RUNTIME-PROTECTION-RETIREMENT-CACHE | Root Codex01a20925 / win-naji; Core observer delivered | Finite original-failure-only actual result DTO capture adopted, no product repair or representation guess. Root actual measurement next; Core source paper.py/paper_risk.py repair lease held pending measured field cause, author no runtime. |\n',
}
p = R / 'docs/HANDOFF.md'
raw = p.read_bytes()
rows = raw.decode().splitlines(keepends=True)
for prefix, value in replacements.items():
    i, = [i for i, row in enumerate(rows) if row.startswith(prefix)]
    rows[i] = value
assert p.read_bytes() == raw
p.write_text(''.join(rows), newline='\n')
p = R / 'docs/evidence/phase-5/report.md'
rows = p.read_text().splitlines(keepends=True)
i, = [i for i, row in enumerate(rows) if row.startswith('Current checkpoint (2026-11-24):')]
rows[i] = 'Current checkpoint (2026-11-24): ' + msg + '\n'
p.write_text(''.join(rows), newline='\n')
p = R / 'docs/spec/mistakes-ledger.md'
p.write_text(p.read_text() + '\n\n### 2026-11-25 — Keep static and diagnostic observations honest\n\nThe scope fixture repair introduced a104-character tuple assignment; actual frozen pre-gate correctly refused its formatting, archive37c63ed4. Apply its exact tuple layout and rerun only the changed input. A separate Root local Ruff preparation did not finish; a PowerShell stop command emitted errors despite a final completion line. Preserve that line as unverified, retain the errors, and require fresh exact process identity and post-stop zeroPID proof before claiming owned cleanup; no static pass follows from process cleanup. The official detached pre-gate is the authoritative static guard. For the actual QUERY failure, do not turn a plausible Decimal representation theory into a cause: one bounded passive capture must preserve the original call/exception and report the two actual typed results after the horizon, clearing diagnostic DATA even on reporting failure. The whole-result real durable/serve consistency check stays until its actual cause is measured.\n', newline='\n')
files = [FILL, LIFE, 'docs/HANDOFF.md', 'docs/evidence/phase-5/report.md', 'docs/spec/mistakes-ledger.md']
assert set(g.git(R, 'diff', '--name-only').splitlines()) == set(files)
c.pipeline(R, 'test: measure the original query result mismatch after its horizon', files, 'HEAD:claude/p5-path-merge', g.runner, expected_head=BASE)
head = g.git(R, 'rev-parse', 'HEAD')
proof = dict(base=BASE, head=head, clean=not bool(g.git(R, 'status', '--porcelain')), paths=[dict(path=path, sha256=sha((R / path).read_bytes())) for path in (FILL, LIFE)], author_manifest_sha256=sys.argv[2], product_unchanged=PRODUCT, runtime=False, direct_review='ROOT_DIRECT_TEST_DIAGNOSTIC_REVIEW; final independent integrated phase review remains OPEN')
(out / 'source-proof.json').write_text(json.dumps(proof, indent=2) + '\n')
review = dict(head=head, status='ROOT_DIRECT_TEST_DIAGNOSTIC_REVIEW', product_head=PRODUCT, unchanged_product_review_sha256='262f2ba565e0435012ad403ac7f4f6879003ceab462eee15334dc7dcbad28aa1', paths=proof['paths'], findings=[], scope='Original calls/errors/assertions held, finite failure-only DATA measurement and exact tuple formatting. Diagnostic only, final independent integrated review OPEN.', phase_acceptance=False)
(out / 'root-direct-review.json').write_text(json.dumps(review, indent=2) + '\n')
p = A / 'current-v7.json'
v = json.loads(p.read_text())
assert v['p5_root_head'] == BASE and v['p5_current_root_code_head'] == BASE
v.update(p5_root_head=head, p5_current_root_code_head=head, p5_query_whole_observer_union=proof, p5_product_source_head=PRODUCT, next='Actual combined full frozen static then diagnostic original result field delta and corrected Source.close case. Core source repair only after actual field difference.', updated_utc=datetime.now(timezone.utc).isoformat())
p.write_text(json.dumps(v, indent=2) + '\n')
(C / '.cache/p5-closure-20261123' / Path(__file__).name).write_bytes(Path(__file__).read_bytes())
print(json.dumps(dict(head=head, product_unchanged=PRODUCT, paths=2, phase_acceptance=False)))
