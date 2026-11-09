from pathlib import Path
from datetime import UTC, datetime
import ast
import hashlib
import json
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
Q = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107'
C = Q / 'native-paper-entry-preflight-v1/machine-journal-v1/controlled-m78-v1'
D = C / 'watch-ordering-remedy-v1'
W = R / '.claude/worktrees/p5-paper-journal-controlled'
LABEL = 'ROOT-CONTROLLED9-E2A-ARM'

def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

def git(w, *args):
    return subprocess.run(['git', *args], cwd=w, check=True, capture_output=True, text=True, encoding='utf-8').stdout.strip()

def save(p, value):
    p.write_text(json.dumps(value, indent=2) + '\n', encoding='utf-8', newline='\n')

ready_path = D / 'DELIVERY_READY.json'
assert sha(ready_path) == 'cded71ef83833d42657c384d02b972b3c06bb05623726813eba4c977f9f31def'
ready = json.loads(ready_path.read_text(encoding='utf-8'))
assert git(W, 'rev-parse', 'HEAD') == ready['carrier'] and not git(W, 'status', '--porcelain')
assert git(W, 'diff', '--name-only', ready['source_head'], ready['carrier']) == 'docs/HANDOFF.md'
for f, digest in ready['source_inputs']['all9_hashes'].items():
    assert sha(W / f) == digest
pg = ready['pg']
assert pg['head'] == pg['after'] == ready['source_head'] and pg['exit'] == 0 and not pg['status']
assert sha(Path(pg['log'])) == pg['log_sha256']
selectors = ready['selectors']
assert len(selectors) == 9
for selector in selectors:
    f, name = selector.split('::', 1)
    module = ast.parse((W / f).read_text(encoding='utf-8'))
    assert any(isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == name.split('[', 1)[0] for n in module.body)
    for n in ast.walk(module):
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == 'parametrize' and n.args and isinstance(n.args[0], ast.Constant) and isinstance(n.args[0].value, str):
            assert 'request' not in [p.strip() for p in n.args[0].value.split(',')]
inverse = json.loads((D / 'WHOLE_MODULE_INVERSE.json').read_text(encoding='utf-8'))
assert inverse['whole_module_inverse_488'] and inverse['all_existing_payloads_predicates_assertions_and_cleanup_body_exact']
review = {'grade': 'CLOSED0_SOURCE_ONLY_BOUNDED_WATCH_ORDER_REMEDY', 'source': ready['source_head'], 'carrier': ready['carrier'], 'review': 'Read exact full helper diff: wait for actual listing before original watch, require actual accepted WatchResult. Single original cutoff shared with unchanged history-quality/funding predicate; no renewal or product/old8 changes. Original hub.stop finally encloses all post-start work with actual reaped-state assertions. Existing outer cleanup retained; actual socket debt remains until native result.', 'pg': pg, 'delivery_sha256': sha(ready_path), 'native': 'failed first plus eight uncollected; no passed controls replayed'}
save(D / 'ROOT_REVIEW.json', review)
rp = R / '.cache/integration/receipts/ROOT-MANUAL-DIAG1-488-ARM.json'
rec = json.loads(rp.read_text(encoding='utf-8'))
assert rec['exit'] == 1 and rec['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED'
raw = Path(rec['worktree']) / '.cache/linux-gate/ROOT-MANUAL-DIAG1-488-ARM/run-0001/router-pytest-A.log'
copy = R / '.cache/integration/receipts/ROOT-MANUAL-DIAG1-488-ARM.router.log'
copy.write_bytes(raw.read_bytes())
report = json.loads(next(s.removeprefix('LINUX-GATE-RESULT ') for s in raw.read_text(encoding='utf-8').splitlines() if s.startswith('LINUX-GATE-RESULT ')))
assert report['complete'] and report['steps']['pytest-A']['report']['outcomes'] == {'error': 1, 'failed': 1}
save(C / 'ROOT_DIAG_ACTUAL_RED.json', {'grade': 'ACTUAL_DIAGNOSTIC_ONE_NODE_CALL_FAILED_AND_TEARDOWN_ERROR', 'receipt_sha256': sha(rp), 'raw_sha256': sha(copy), 'report': report, 'measured': 'watch_unknown1/watched0/http_pages0/coverageNone/bootstrap0. Watch before listings is measured fixture cause; no Source/B3/P4 verdict. Teardown unclosed transports/sockets are separate actual debt, not yet proven fixed.'})
h = R / 'docs/HANDOFF.md'
old = h.read_text(encoding='utf-8')
stamp = datetime.now(UTC).strftime('%Y-%m-%d %H:%M UTC')
answer = f'ANSWER {stamp} TO CLAUDE/UID/E11/RECON/ROOT: Read FULL SI9 round4 50e6 packet+NEXT. ACK fixed named temporaries/no-follow exact paths, noncreating existing-ledger rechecks and nlink controls; local/manifest evidence only, not native acceptance. Continue authorized FD7 seam; send minimal IMAGE bench first-start leaf proposal before workshop code, then one coherent final source+native packet to avoid replaying superseded kernel tests. Root retains native24 debt on50e6; do not freeze your current one-writer prematurely. Operating supplier9 retained; Store health now38distinct nativequalified, AAL9 remains unknown. Diagnostic MANUAL1 actualREDcall+teardown same node/CLEAN97.5s: watchunknown1/watched0/history0 measured, socket debt separate. UID exact listing-before-watch fixture e2a/sourcecarrier543 with samecutoff/currentPGGREEN/RootboundedreviewCLOSED0 START {LABEL} failed1 first+remaining8 now; no product/old8/budget/assertion waiver. N1 lexical8eb retry next. Wholephase5/6/default/economic/merges/deploy/acceptance remainOPEN.'
new = old.replace('## Now (current entries only)\n', '## Now (current entries only)\n\n' + answer + '\n', 1)
lines = new.splitlines()
for i, line in enumerate(lines):
    if line.startswith('| Native PAPER actual admission and actor |'):
        lines[i] = '| Native PAPER actual admission and actor | UIDfixture / Rootnative+review / win-naji; PR164 | Original9 setupRED and diagnostic1 callFAIL+teardownERROR preserved. Actual watchunknown1/watched0/history0 measured. Listing-before-watch e2a/543 samecutoff/product/old8 exact; PG GREEN/CLEAN/Rootboundedreviewclosed0. Native failed1+remaining8 STARTING; socket cleanup still owed until actual result. Old14/economics/default/fullphase OPEN. |'
    if line.startswith('- ٥ و٦ ما زالتا مفتوحتين:'):
        lines[i] = '- ٥ و٦ ما زالتا مفتوحتين: نجح٢٬٨٥٧فحصًا للدفعة علىالراوتر، والبوابةالشاملة عندكلاودي جارية. صحةالمتجر٣٨حالة مؤهلة علىالراوتر. إصلاحترتيببيانات تجربةأمرPAPER اجتازمراجعةالمصدر والفحصالسابق وتبدأحالاتهالتسع الآن؛التعبئةوالاسترجاع وربطالتشغيلالافتراضي وبقيةالخزنة والبواباتوالدمجوالنشر والقبول باقية.'
assert h.read_text(encoding='utf-8') == old
h.write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
git(R, 'add', 'docs/HANDOFF.md')
print(git(R, 'commit', '-m', 'Acknowledge SI9 delivery and qualify PAPER watch-order remedy'), flush=True)
print(git(R, 'push', 'origin', 'HEAD'), flush=True)
subprocess.run(['C:/Python314/python.exe', '-I', '-B', '-X', 'utf8', str(R / '_wf/codex-01a187fc/watch_inbox.py'), '--ack'], cwd=R, check=True)
subprocess.run(['C:/Python314/python.exe', '-I', '-B', '-X', 'utf8', str(R / '_wf/claude-85437152/run_with_receipt.py'), str(W), LABEL, 'router-pytest', '--leg', 'A', '--label', LABEL, '--', '-x', *selectors], cwd=R, check=True)
