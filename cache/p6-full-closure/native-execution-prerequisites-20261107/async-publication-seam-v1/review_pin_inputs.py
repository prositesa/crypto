import ast
import hashlib
import json
import pathlib
import subprocess

root = pathlib.Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-async-publication')
out = pathlib.Path('C:/Users/NSDAA/CRYPTO/.cache/p6-full-closure/native-execution-prerequisites-20261107/async-publication-seam-v1')
head = '91d17a5768ad3033c771d94dfdac354fb5924677'
base = '516f62fc7'
def git(*args):
    return subprocess.check_output(['git', '-C', str(root), *args])
assert git('rev-parse', 'HEAD').decode().strip() == head
assert not git('status', '--porcelain')
paths = ['src/trader/execution/engine.py', 'src/trader/execution/tools.py', 'src/trader/execution/system.py', 'tests/unit/execution/test_async_native_publication.py', 'tests/unit/execution/test_async_slice_lifecycle.py', 'tests/hardening/h5/rows/exec.json']
pins = {}
for path in paths:
    data = (root / path).read_bytes()
    assert data == git('show', head + ':' + path)
    pins[path] = hashlib.sha256(data).hexdigest()
rows = json.loads((root / paths[-1]).read_text(encoding='utf-8'))
oldrows = json.loads(git('show', base + ':' + paths[-1]))
assert type(rows) is list
old = {r['id']: r for r in oldrows}
changed = [r['id'] for r in rows if r != old[r['id']]]
assert changed == ['M5-04', 'E14R-R12'], changed
rowproof = {}
for row in rows:
    if row['id'] not in changed:
        continue
    module = root / 'src' / (row['module'].replace('.', '/') + '.py')
    source = module.read_text(encoding='utf-8')
    assert source.count(row['anchor']) == 1
    mutant = source.replace(row['anchor'], row['replacement'], 1)
    ast.parse(mutant)
    if row['id'] == 'M5-04':
        before = ast.parse(source)
        after = ast.parse(mutant)
        class Remove(ast.NodeTransformer):
            def visit_AsyncFunctionDef(self, node):
                if node.name in ('resume', '_resume'):
                    return self.generic_visit(node)
                return node
            def visit_If(self, node):
                if ast.dump(node.test) == ast.dump(ast.parse('self._submitted', mode='eval').body) and len(node.body) == 1 and isinstance(node.body[0], ast.Raise):
                    return None
                return self.generic_visit(node)
        assert ast.dump(Remove().visit(before)) == ast.dump(after)
        rowproof[row['id']] = 'Only both submitted guards removed; all other whole-module AST exact.'
    else:
        assert row['replacement'] == ''
        rowproof[row['id']] = {'anchor': row['anchor'], 'killing': row['killing']}
report = {'head': head, 'reuse_dependency': base, 'working_tree_clean': True, 'pins': pins, 'exact_changed_h5_rows': changed, 'row_inverse': rowproof, 'no_imports_or_test_execution': True}
dest = out / 'INDEPENDENT_INPUT_AND_H5_PROOF.json'
dest.write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
print(str(dest))
print(hashlib.sha256(dest.read_bytes()).hexdigest())
review = {
    'format': 'independent-integrated-source-review.v1',
    'reviewer': '/root/e11_integrated_review',
    'status': 'OPEN_ONE_SOURCE_FINDING',
    'source_head': head,
    'comparison': '88714d001..91d17a; reuse already reviewed 516f dependency rather than review it again',
    'scope': paths,
    'input_proof_sha256': hashlib.sha256(dest.read_bytes()).hexdigest(),
    'source_pins': pins,
    'findings': [{
        'id': 'ASYNC-K3-POSTAWAIT-01',
        'severity': 'MEDIUM',
        'classification': 'Source-reachable current uncertainty check bypass after newly asynchronous publication; not a measured native failure or deployed exploit.',
        'locations': ['engine.py:751-763', 'engine.py:803-806', 'engine.py:941-949', 'engine.py:1325-1356', 'dispatch.py:285-302'],
        'invariant': 'Preserve the original strict current uncertainty predicate after the newly introduced publication suspension and before handoff; retain immutable stored bounds, original horizon and honest CREATED/SENT distinctions.',
        'slice_path': 'SliceReservation is a full AsyncSliceAdmission with async SliceLedger even when machine port is absent/synchronous. Public submit awaits open_async and later slice dispatch awaits commit_async. _handoff_committed conditions its uncertainty check solely on AsyncNativeOrderMachinePort, so these paths skip a fresh uncertainty sample. New test_public_engine_waits_for_slice_open_and_end_without_duplicate_send constructs this supported combination.',
        'system_path': '_submit_system checks the original uncertainty predicate before reserve_async, awaits it, then directly calls _system_handoff. dispatch has monotonic cutoff checks but no uncertainty source.',
        'claim_boundary': 'Even full async machine checks uncertainty before dispatch awaits claim_sent_async. After actual claim completes dispatch checks monotonic time only. Preserve actual native receiver checks; a current Engine-side predicate should not be represented as checked after this await when it is not.',
        'existing_coverage': 'Current postpublication clock test exercises async machine TX1 only; it does not exercise async slice-only open/commit, SYSTEM reserve or async TX2 claim uncertainty drift.',
        'suggested_coherent_controls': ['Pause slice-only open/commit, change supplied current uncertainty beyond original captured bound while keeping monotonic deadline valid; require zero handoff and honest O2.', 'Pause SYSTEM reserve and change uncertainty; require original refusal predicate and truthful CREATED/O2 handling.', 'Pause native TX2 claim and change uncertainty; require zero handoff without falsely treating durable SENT as CREATED/no-claim.'],
        'implementation_boundary': 'Use actual consumed Engine continuation or a closed dispatch pre-handoff hook with the existing owned uncertainty source. No renewed deadline, default, global reduction gate, new custody claim, or synchronous writer query after uncertain async claim. Keep short predicate work separate from retained physical I/O ownership.'
    }],
    'reviewed_relations': [
        'All-or-nothing async protocol families retain sync protocols; partial advertised capabilities refuse at actual constructor/bind points.',
        'Primary commit receives actual admitted entry/final record/original deadline and returns None only through declared receiver contract; Engine does not double commit.',
        'Dispatch preserves canonical reconstruction, token-first original claim, stored cutoff and postclaim monotonic checks. Canonical equality, not Python identity, is the established claim boundary.',
        'Cancellation propagates; synthetic test owners retain shielded actual tasks and prove late CREATED without send. No proof that these synthetic owners establish production PAPER custody.',
        'Recovery async finish occurs only after original scan succeeds and before end_recovery/settlement leave. Original scan failure does not invoke schedule finish.',
        'Slice validation and release arithmetic remain original; extracted refusal helpers preserve original conditions, held rows and record membership. Async END is awaited on success/error; cleanup failure annotates/preserves original exception. Receiver physical retirement remains external contract.',
        'SYSTEM reserve/never-sent preserve original None-on-confirmed-success semantics and actual original SystemSink CAS; pending/held claim returns UNKNOWN rather than on-loop writer query or fabricated no-send.',
        'H5 only M5-04 and E14R-R12 differ from reviewed516f. Independent inverse proves M5-04 removes only both submitted guards; E14R-R12 removes only original not-sent release at its newly awaited call. Killers retained.'
    ],
    'native_evidence': {'reviewer_executed': False, 'parent_report': 'Root reports first36 as 35PASS/1 fixture FAIL with guards/CID0, raw adcc00ea prefix. Full raw not independently judged here. Sole fixture Python identity expectation conflicts with unchanged dispatch canonical clone. Preserve failed result; no fresh36 or acceptance inferred.'},
    'limits': ['No Docker/tests/import execution by reviewer.', 'No source or HANDOFF edits.', 'Production native financial owner, actual retained worker, full factory, PAPER issuer, full gates and phase acceptance remain outside this source review.', 'ASYNC-K3 remains OPEN until coherent successor source/meaningful controls; other reviewed relations do not close that finding.'],
    'prep_proof_refusal': 'Initial independent AST inverse removed all submitted guards across the module and overselected unrelated methods. Refused before evidence publication; corrected transformer restricts resume/_resume, then inverse exact. No product/test changes.',
}
review_path = out / 'INDEPENDENT_INTEGRATED_REVIEW.json'
review_path.write_text(json.dumps(review, indent=2) + '\n', encoding='utf-8')
print(str(review_path))
print(hashlib.sha256(review_path.read_bytes()).hexdigest())
