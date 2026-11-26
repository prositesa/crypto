"""Freeze source-only evidence. No imports from the product and no test execution."""
from pathlib import Path
from collections import Counter
import ast
import difflib
import hashlib
import json
import subprocess
import zipfile

ROOT = Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
OUT = Path(__file__).resolve().parent
AUTH = json.loads((OUT / 'AUTHORING.json').read_text(encoding='utf-8'))
BASE, PATHS = AUTH['baseline'], AUTH['paths']

def sha(raw):
    return hashlib.sha256(raw).hexdigest()

def write(name, value):
    (OUT / name).write_text(json.dumps(value, indent=2) + '\n', encoding='utf-8')

def git(*args):
    return subprocess.check_output(['git', *args], cwd=ROOT)

def segment(raw, node):
    first = min([node.lineno] + [n.lineno for n in node.decorator_list])
    return ''.join(raw.splitlines(keepends=True)[first-1:node.end_lineno])

static = json.loads((OUT / 'static-02/results.json').read_text(encoding='utf-8'))
assert static['mypy'] == 0 and static['owned_fresh_cache_removed']
changed = {
    PATHS[0]: {'open_risk', 'snapshot', 'main'},
    PATHS[1]: {'run_real_case'},
    PATHS[2]: {'test_two_hundred_actual_child_sigkills_preserve_parent_wire_truth'},
}
held, adds, hashes, classifications, forward, inverse = [], [], [], [], [], []
for relative in PATHS:
    oldraw = (OUT / 'before' / relative).read_bytes()
    newraw = (OUT / 'candidate' / relative).read_bytes()
    assert git('show', BASE + ':' + relative) == oldraw == (ROOT / relative).read_bytes()
    checks = static['files'][relative]
    assert checks['sha256'] == sha(newraw)
    assert checks['ast'] == checks['ruff'] == checks['format'] == 0
    old, new = oldraw.decode('utf-8'), newraw.decode('utf-8')
    defs = lambda text: {n.name: n for n in ast.parse(text).body
                        if isinstance(n, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef))}
    original, candidate = defs(old), defs(new)
    for name, node in original.items():
        after = candidate[name]
        if name not in changed[relative]:
            assert segment(old, node) == segment(new, after), (relative, name)
            assert ast.dump(node, include_attributes=False) == ast.dump(after, include_attributes=False)
            held.append({'path': relative, 'name': name, 'sha256': sha(segment(old, node).encode())})
            continue
        old_asserts = Counter(ast.dump(n, include_attributes=False) for n in ast.walk(node) if isinstance(n, ast.Assert))
        new_asserts = Counter(ast.dump(n, include_attributes=False) for n in ast.walk(after) if isinstance(n, ast.Assert))
        removed = list((old_asserts - new_asserts).elements())
        if name == 'snapshot':
            assert len(removed) == 2
            assert 'len' in removed[0] and 'len' in removed[1]
            explanation = 'Only singular whole-journal/whole-ledger counts replaced by exact current PRIMARY key membership and ONE matching current-intent reservation; no outcome/FULL/money oracle removed.'
        else:
            assert not removed, (relative, name, removed)
            explanation = 'Every original assertion AST retained. No assertion lowered or outcome changed.'
        classifications.append({'path': relative, 'name': name, 'removed_original_assertions': removed,
                                'classification': explanation,
                                'original_assertion_count': sum(old_asserts.values()),
                                'candidate_assertion_count': sum(new_asserts.values())})
    for name in candidate.keys() - original.keys():
        adds.append({'path': relative, 'name': name, 'line': candidate[name].lineno})
    hashes.append({'path': relative, 'before_sha256': sha(oldraw), 'candidate_sha256': sha(newraw)})
    forward.append(''.join(difflib.unified_diff(old.splitlines(keepends=True), new.splitlines(keepends=True), fromfile='a/'+relative, tofile='b/'+relative)))
    inverse.append(''.join(difflib.unified_diff(new.splitlines(keepends=True), old.splitlines(keepends=True), fromfile='a/'+relative, tofile='b/'+relative)))
for name, data in [('SHARED_DB_200.patch', forward), ('SHARED_DB_200.inverse.patch', inverse)]:
    (OUT / name).write_text(''.join(data), encoding='utf-8', newline='')
proof = OUT / 'inverse-proof'
proof.mkdir(exist_ok=False)
assert proof.resolve().parent == OUT.resolve()
for relative in PATHS:
    p = proof / relative
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes((OUT / 'before' / relative).read_bytes())
for filename, expected in [('SHARED_DB_200.patch', 'candidate'), ('SHARED_DB_200.inverse.patch', 'before')]:
    command = ['git', 'apply', '--directory='+proof.relative_to(ROOT).as_posix(), str(OUT / filename)]
    for check in [True, False]:
        args = [*command[:2], '--check', *command[2:]] if check else command
        done = subprocess.run(args, cwd=ROOT, capture_output=True)
        assert done.returncode == 0, done.stderr
    assert all((proof/r).read_bytes() == (OUT/expected/r).read_bytes() for r in PATHS)
write('DELTA-PROOF.json', {'baseline': BASE, 'root_head_at_freeze': git('rev-parse', 'HEAD').decode().strip(),
    'hashes': hashes, 'outside_changed_blocks_byte_and_AST_exact': held,
    'modified_block_assertion_classification': classifications, 'new_blocks': adds,
    'tracked_leased_paths_held': True, 'forward_inverse_bytes_verified': True,
    'other_Root_changes_not_owned_or_overwritten': True,
    'original_pair_oracles_and_20_schedule_retained': True,
    'runtime': 'UNRUN; source/static preparation only'})

contracts = {
    'src/trader/execution/oms.py': [602, 704],
    'src/trader/sys/service/oms_publication.py': [25, 118],
    'src/trader_domain/exec_machine.py': [799, 885],
    'src/trader/sys/service/recon_runtime.py': [1243, 1264],
    'src/trader/risk/durable_repository.py': [961, 1025],
    'src/trader_domain/exec_publication.py': [425, 459],
    'src/trader/store/repos/reservations.py': [210, 220],
    'src/trader/store/migrations/0003_risk_publication.sql': [1, 18],
    'src/trader/store/journal_db.py': [541, 562],
    'tests/unit/execution/e11_support.py': [233, 258],
    'tests/unit/execution/test_engine.py': [755, 825],
    'tests/integration/execution/parent_loopback.py': [1, 133],
    'tests/integration/execution/filled_core.py': [1, 335],
    'tests/integration/execution/test_filled_kill.py': [1, 210],
}
contract_rows = []
for relative, lines in contracts.items():
    raw = git('show', BASE + ':' + relative)
    assert (ROOT / relative).read_bytes() == raw, ('Source changed during authoring; retain exact baseline proof', relative)
    p = OUT / 'source-contracts' / relative
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(raw)
    contract_rows.append({'path': relative, 'sha256': sha(raw), 'anchor_start': lines[0], 'anchor_end': lines[1]})
plan = Path('C:/Users/NSDAA/CRYPTO/.cache/p5-design/PLAN.md')
raw_plan = plan.read_bytes()
lines = raw_plan.decode('utf-8').splitlines(keepends=True)
(OUT / 'ORIGINAL-E19-H2.txt').write_text(''.join(lines[1736:1795]) + '\n' + ''.join(lines[2289:2299]), encoding='utf-8')
issuers = subprocess.run(['rg', '-n', '_issue_prepared_recon|_issue_native_recon_store', 'src', '-g', '*.py'], cwd=ROOT, capture_output=True)
assert issuers.returncode == 0
(OUT / 'native-recon-issuer-occurrences.txt').write_bytes(issuers.stdout)
assert len(issuers.stdout.splitlines()) == 2
write('CONTRACTS.json', {'sources': contract_rows, 'original_plan': {'path': str(plan), 'sha256': sha(raw_plan)},
    'requirement': 'Original H2 200 real pidfd SIGKILL/restart cycles; E19 parent venue, DbJournal FULL/same inode, no duplicate orders, native financial preservation.',
    'implemented': ['same core directory over original seeded200 schedule', 'parent venue/log unchanged', 'current intent-key and exact matching reservation', 'initialize clean fixture only once', 'exact prior durable order/record/item codec plus verified audit/financial history prefixes', 'retained-zero/original terminal facts required before following cycle'],
    'unchanged': ['original CP1/CP2a/CP2b/CP3/CPC pair expectations and request log', 'separate original20 schedule', 'parent venue implementation', 'filled kill helper/test', 'all production5s/6s/FULL/financial/secret/LIVE/OS guards'],
    'no_optional_new_test_or_product_path': True})
write('BLOCKER.json', {
    'status': 'PARTIAL_IMPLEMENTATION_BLOCKED_NATIVE_SETTLEMENT',
    'runtime': 'UNRUN; no claim200 executed or passed',
    'exact_measured_source_gap': [
        {'path': 'src/trader/sys/service/oms_publication.py', 'boundary': 'NativeOmsPublication.outcome', 'fact': 'Delegates to native OMS prepare_order_outcome; no absence/quarantine publisher.'},
        {'path': 'src/trader/execution/oms.py', 'boundary': 'OMS.prepare_order_outcome602-627', 'fact': 'Only OrderEvidence or LocalEvidence; local requires CREATED/never-sent. AbsenceFacts refused.'},
        {'path': 'src/trader_domain/exec_machine.py', 'boundary': 'O17 _absence857-885', 'fact': 'PRIMARY ABSENT keeps reservation and quarantines; -2013 alone is never release.'},
        {'path': 'src/trader/sys/service/recon_runtime.py', 'boundary': 'NativeLocalStateSource.adopt1243/update_quarantines1250', 'fact': 'Both actual current mutations hard-refuse RECON_OWNED_ASYNC_PASS_REQUIRED.'},
        {'path': 'src/trader/risk/durable_repository.py', 'boundary': 'commit_reconciliation961', 'fact': 'Prepared native publication API exists, but no actual src caller of either issuer; only FILL/TERMINAL/UNKNOWN lifecycle kinds, no completed absence quarantine release producer.'},
        {'path': 'tests/unit/execution/e11_support.py', 'boundary': 'RowOrders.order233', 'fact': 'Existing child read composition reconstructs SENT facts for original pair; it is not actual native acceptance-horizon/fills-cursor/read-set lineage and cannot be borrowed for O17 proof.'},
    ],
    'required_owner_work_before_original_shared_acceptance': 'Root/source owner must supply genuine owned native Recon completed-read -> O17/quarantine -> same FULL financial publication, retaining real original horizons/two reads/position/history coverage and later quarantine rules. Found ACKED entries also require actual terminal cancel/reconciliation cleanup. No made-up timestamps, manual lifecycle terminal, SQL state mutation or direct publisher issuance is proposed here.',
    'candidate_behavior': 'Original seeded schedule starts CP1 then CP2a. Native CP1 never-sent path can release legitimately; CP2a retains risk and the exact original zero-retained acceptance remains RED. This is predicted from source, not an observed runtime result.',
    'do_not_qualify_as_complete_H2_or_adopt_as_green': True,
    'unaffected_work_delivered': 'One-DB history/current-key/initialize-once implementation with original pair oracles held.',
    'separate_original_obligations_still_open': ['CP4/4s/kill-during-repair', 'native protect-first and installed hook/IMAGE producer', 'power loss/clock jumps/midnight', 'H2 remaining original adversaries and8mutations', 'whole gates/native/review/finaltrain/merge/deploy'],
})
write('SYNC-START.json', {'session_id': 59803, 'terminal_exit': 1, 'stdout': 'sync: the sync lock is held (C:\\Users\\NSDAA\\CRYPTO\\.git\\sync-state\\lock)', 'no_override_or_retry': True})
members = []
for p in sorted(OUT.rglob('*')):
    if not p.is_file() or 'inverse-proof' in p.relative_to(OUT).parts or 'end-sync' in p.relative_to(OUT).parts:
        continue
    if p.name in {'MANIFEST.json', 'DELIVERY.json', 'SHARED-DB-200.zip'}:
        continue
    members.append({'path': p.relative_to(OUT).as_posix(), 'size': p.stat().st_size, 'sha256': sha(p.read_bytes())})
write('MANIFEST.json', {'status': 'PARTIAL_IMPLEMENTATION_BLOCKED_NATIVE_SETTLEMENT', 'baseline': BASE, 'runtime': 'UNRUN', 'members': members})
archive = OUT / 'SHARED-DB-200.zip'
with zipfile.ZipFile(archive, 'w', zipfile.ZIP_DEFLATED) as z:
    for member in members:
        z.write(OUT / member['path'], member['path'])
    z.write(OUT / 'MANIFEST.json', 'MANIFEST.json')
with zipfile.ZipFile(archive) as z:
    assert z.testzip() is None
    assert len(z.namelist()) == len(set(z.namelist())) == len(members) + 1
    for member in members:
        assert sha(z.read(member['path'])) == member['sha256']
    assert z.read('MANIFEST.json') == (OUT / 'MANIFEST.json').read_bytes()
assert all((ROOT/r).read_bytes() == (OUT/'before'/r).read_bytes() for r in PATHS)
delivery = {'status': 'PARTIAL_IMPLEMENTATION_BLOCKED_NATIVE_SETTLEMENT',
    'manifest_sha256': sha((OUT/'MANIFEST.json').read_bytes()),
    'patch_sha256': sha((OUT/'SHARED_DB_200.patch').read_bytes()),
    'inverse_sha256': sha((OUT/'SHARED_DB_200.inverse.patch').read_bytes()),
    'archive_sha256': sha(archive.read_bytes()), 'archive_members': len(members)+1,
    'CRC_member_bytes_inverse_verified': True, 'AST_Ruff_format_strict_Mypy': {'files':3,'exit':0},
    'tracked_leased_paths_held': True, 'runtime': 'UNRUN', 'full_H2_acceptance': 'OPEN'}
write('DELIVERY.json', delivery)
print(json.dumps(delivery))
