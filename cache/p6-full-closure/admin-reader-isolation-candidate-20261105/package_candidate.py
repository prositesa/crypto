"""Static-only proposal packet; no product imports or test execution."""
import ast
import copy
import hashlib
import json
import os
import subprocess
from pathlib import Path

root = Path('C:/Users/NSDAA/CRYPTO')
out = Path(__file__).parent
python = str(root / '.venv/Scripts/python.exe')
sha = lambda data: hashlib.sha256(data).hexdigest()
paths = sorted(p.relative_to(out / 'files').as_posix() for p in (out / 'files').rglob('*.py'))
pins, patches, total = {}, [], 0
for rel in paths:
    path, old = out / 'files' / rel, out / 'originals' / rel
    raw = path.read_bytes()
    ast.parse(raw.decode('utf-8'))
    if old.exists():
        assert old.read_bytes() == (root / rel).read_bytes(), rel
        done = subprocess.run(['git', 'diff', '--no-index', '--numstat', '--', str(old), str(path)], capture_output=True, text=True, encoding='utf-8')
        assert done.returncode == 1
        added, deleted = map(int, done.stdout.split('\t')[:2])
        previous = old.read_bytes()
    else:
        assert not (root / rel).exists()
        added, deleted, previous = len(raw.decode('utf-8').splitlines()), 0, b''
    import difflib
    patches.extend(difflib.unified_diff(previous.decode('utf-8').splitlines(keepends=True), raw.decode('utf-8').splitlines(keepends=True), fromfile='a/' + rel, tofile='b/' + rel))
    pins[rel] = {'original': sha(previous) if previous else None, 'candidate': sha(raw), 'added': added, 'deleted': deleted}
    total += added + deleted

def classes(rel, folder):
    tree = ast.parse((out / folder / rel).read_text(encoding='utf-8'))
    return {node.name: node for node in tree.body if isinstance(node, ast.ClassDef)}
def methods(node):
    return {child.name: child for child in node.body if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef))}
def dump(node):
    return ast.dump(node, include_attributes=False)

proof = {}
for rel, cls, changed in [
    ('src/trader/store/connection.py', 'WriterConnection', set()),
    ('src/trader/store/connection.py', 'ReaderConnection', {'__init__', 'query'}),
    ('src/trader/store/writer_thread.py', 'WriterThread', {'__init__', '_open', 'close'}),
    ('src/trader/store/audit_db.py', 'AuditLog', {'__init__', '_verify_after'}),
    ('src/trader/sys/service/admin_reads.py', 'StoreAdminReads', {'__init__'}),
]:
    old, new = methods(classes(rel, 'originals')[cls]), methods(classes(rel, 'files')[cls])
    exact = [name for name in old if name not in changed]
    assert all(dump(old[name]) == dump(new[name]) for name in exact)
    proof[cls] = {'unchanged_original_methods_AST_exact': exact}

class RemoveAbort(ast.NodeTransformer):
    def visit_If(self, node):
        if dump(node.test) == dump(ast.parse('self._abort_check is not None', mode='eval').body):
            return None
        return self.generic_visit(node)
rel = 'src/trader/store/audit_db.py'
old = methods(classes(rel, 'originals')['AuditLog'])['_verify_after']
new = methods(classes(rel, 'files')['AuditLog'])['_verify_after']
assert dump(old) == dump(RemoveAbort().visit(copy.deepcopy(new)))
proof['AuditLog']['all_original_verify_after_AST_exact_after_removing_only_abort_checks'] = True
retained = {}
for saved in (out / 'retained-tests').rglob('*.py'):
    rel = saved.relative_to(out / 'retained-tests').as_posix()
    assert saved.read_bytes() == (root / rel).read_bytes()
    retained[rel] = sha(saved.read_bytes())

# Only changed-after-last-static writer cleanup needs this supplemental qualification.
rel = 'src/trader/store/writer_thread.py'
argv = [python, '-I', '-m', 'ruff', 'check', '--no-cache', '--config', str(root / 'pyproject.toml'), '--stdin-filename', str(root / rel), '-']
ruff = subprocess.run(argv, input=(out / 'files' / rel).read_bytes(), capture_output=True)
assert ruff.returncode == 0, ruff.stdout
env = dict(os.environ)
env['MYPYPATH'] = ';'.join(str(p) for p in [out / 'files/src', out / 'files', root / 'src', root])
argv = [python, '-I', '-B', '-m', 'mypy', '--strict', '--explicit-package-bases', '--no-incremental', '--config-file', str(root / 'pyproject.toml'), '--cache-dir', str(out / 'mypy-cache-supplement')]
for name in paths:
    if name.startswith('src/'):
        argv += ['--shadow-file', str(root / name), str(out / 'files' / name)]
argv += [str(out / 'files' / rel)]
done = subprocess.run(argv, cwd=root, env=env, capture_output=True, text=True, encoding='utf-8')
(out / 'static-supplement.json').write_text(json.dumps({'mypy_exit': done.returncode, 'output': done.stdout + done.stderr, 'ruff_exit': ruff.returncode}, indent=2) + '\n', encoding='utf-8')
assert done.returncode == 0, done.stdout + done.stderr
(out / 'candidate.patch').write_text(''.join(patches), encoding='utf-8')
(out / 'AST-proof.json').write_text(json.dumps(proof, indent=2) + '\n', encoding='utf-8')
packet = {
    'status': 'SIZE_HELD; STATIC_GREEN_CANDIDATE_NATIVE_UNRUN; NOT_READY_FOR_ADOPTION',
    'lease_commits': ['65bfb27ebbaf2d26c15454519ea8f6bdfa563a73', 'd1a38439f'],
    'current_CAS_main': subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=root, text=True).strip(),
    'source_and_test_pins': pins,
    'whole_source_test_added_deleted': total,
    'coordination': 'Further actual tracked coordination not yet authored. Source+WHOLEtest already exceeds400, so finalALLtracked necessarily SIZE_HELD. No code/test/assertion partition or minification used.',
    'retained_original_test_bytes': retained,
    'effective_hashes': {rel: sha((root / rel).read_bytes()) for rel in ['.cache/p5-design/PLAN.md', '.cache/si-design/PLAN.md', 'docs/spec/RULES-PRECEDENCE.md', 'docs/spec/readme-answers.md', 'pyproject.toml']},
    'runtime': 'Existing app production_ports→ExecutionStoreRuntime→compose_admin→StoreAdminReads realbudget→AdminReadRepository→SAMEWriterThread.read_snapshot→separateReaderThread. No unused optional port, no heavy audit/selection on writer, no new writerhop.',
    'checks': 'Ruff/format7 and strictmypy7 GREEN; final writercleanup supplemental Ruff+mypy1 GREEN. Original static failures retained. AST only, no project import or pytest/Docker/router.',
    'native_plan': {
        'case_count': 7,
        'baseline_first': 'Freeze same new module against old currentmain and run only test_real_admin_snapshot_does_not_occupy_execution_writer_after_admission. It gates actual delegated auditSELECT after query, then real DbJournal500reserve executes before release; old writerserialization causes actual causal failure. Alwaysrelease/join finally, no false data/authority supplied.',
        'repair_next': 'After actual adopted source qualifies, same unchanged test plus other6 and affected original admin orders/fills/journal/composition+Store reader on native x86 and ARM via Root runners. Identity before/after, no green transfer from old sources.',
        'old_oracle_disposition_required': 'Original timeout tests stall WriterThread and assume admin must wait there: obsolete incidental executor assumption after isolation, preserve originals and add a real reader stall oracle. Direct AdminReadRepository(owner) fixtures need actual explicit timeout_ms; no default invented, no heavy unbounded fallback retained. Requires separate precise fixture lease before native old scope.',
        'test_limits': '7 tests cover actual factory/writer interference, concurrent refusal, cancel/timeout/SAMEClockexpiry/close, Pythonauditclock checkpoint and consistent snapshot concurrent writer commit. Original corruption/effect/frame/bounds/read-only tests retained as required affected scope; no invented fresh passes.'
    },
    'critical_limits': [
        'Threaded read-only worker and deadlines are a source proposal, not proven native results. No independent review yet.',
        'Full JSON/canonical hash of ONE enormous audit row and uninterruptible kernel IO have no hard wall completion proof. Per-row and SQL checkpoints only bound cooperative work boundaries; no ledger cap introduced.',
        'Reader.close joins synchronously through current WriterThread.close; actual service synchronous close can still block its eventloop while native disk/large Python work finishes. A separately claimed async lifecycle correction/qualification is required before a full finite shutdown claim; not hidden by asyncio.timeout.',
        'Existing Store and DatabaseFile validations pin original writer path/device/inode and schema before/after snapshot. A hostile replace-and-restore during SQLite open is not independently proven excluded by these path checks; do not advertise a new atomic fd-level binding guarantee.',
        'Reader WAL snapshots can retain WAL and share CPU/IO. Queue isolation does not prove absence of every resource interference.',
        'Old direct repository timeout-fixture/oracle disposition remains OPEN and preserved; no wholegate/PR83/phase closure claim. No source adopted.'
    ],
    'next': 'Root keeps SIZE_HELD, reviews complete source and genuine prerequisites/oldfixtures/lifecycle limits. No native before Root exclusive slot/source lease; no arbitrary split to fit400.'
}
(out / 'SOURCE_READY_HELD.json').write_text(json.dumps(packet, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
print(json.dumps({'status': packet['status'], 'whole_source_test': total, 'packet_sha256': sha((out / 'SOURCE_READY_HELD.json').read_bytes())}))
