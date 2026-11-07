import ast
import hashlib
import json
import subprocess
from pathlib import Path

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p5-native-query-publication'
Q = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-query-publication-producer-v1/predispatch-context-v1/hot-owner-causal-v1'
HEAD = '2f365232d5902ba75e46aae9f3298a387cb93a58'
BASE = 'c0fa62e934fc4faffa5d15348bb4ad22cf7010e1'
F = '0e08569f62b716f52a305ff9e88f070657adff29'

def git(*args: str) -> bytes:
    return subprocess.check_output(['git', *args], cwd=W)

assert git('rev-parse', 'HEAD').decode().strip() == HEAD
assert not git('status', '--porcelain').strip()
out = Q / 'ORIGINAL_SOURCE_PREGATE_RED.json'
assert not out.exists()
paths = [
    'tests/unit/store/test_account_seed.py',
    'src/trader/store/repos/execution.py',
    'tests/unit/deploy/test_brain_clock_daemon_relay.py',
    'tests/unit/deploy/test_brain_status_cancel_native.py',
    'deploy/router/brain_spawn_helper.py',
    'deploy/router/brain_root_policy.py',
    'deploy/router/brain_account_homes.py',
]
snapshots = {}
blobs = {}
for ref in (HEAD, BASE, F):
    snapshots[ref] = {}
    for path in paths:
        present = git('ls-tree', '--name-only', ref, '--', path).decode('utf-8').splitlines()
        assert present in ([], [path])
        if not present:
            assert ref == F
            blobs[ref, path] = None
            snapshots[ref][path] = None
            continue
        raw = git('show', f'{ref}:{path}')
        blobs[ref, path] = raw
        snapshots[ref][path] = hashlib.sha256(raw).hexdigest()
assert all(blobs[HEAD, path] == blobs[BASE, path] for path in paths)
function = next(
    node for node in ast.parse(blobs[HEAD, paths[1]].decode('utf-8')).body
    if isinstance(node, ast.FunctionDef) and node.name == '_ownership_history'
)
call = next(
    node for node in ast.walk(ast.parse(blobs[HEAD, paths[0]].decode('utf-8')))
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
    and node.func.attr == '_ownership_history'
)
record = {
    'state': 'PREGATE_RED_PRESERVED_NO_NATIVE_NO_PRODUCT_CHANGE',
    'source': HEAD,
    'command': 'C:/Python314/python.exe -I -B -X utf8 C:/Users/NSDAA/CRYPTO/_wf/claude-85437152/pregate.py ' + str(W),
    'observed_exit': 1,
    'observed_stdout': '''base origin/main merge-base 3e77e934c, HEAD 2f365232d, 497 changed files (474 .py)
note: a changed product file is named in tests/hardening: run it (lesson 2)
PREGATE RED:
 - mypy --strict:
  tests\\unit\\store\\test_account_seed.py:655: error: Missing positional argument "positions" in call to "_ownership_history"  [call-arg]
  Found 1 error in 1 file (checked 474 source files)
 - stale pin in tests/unit/deploy/test_brain_clock_daemon_relay.py: brain_spawn_helper.py pinned c4a8ad3f2995..., committed 5b73edeac54c...
 - stale pin in tests/unit/deploy/test_brain_clock_daemon_relay.py: brain_root_policy.py pinned 0dd54309e51b..., committed 4c8e992223b3...
 - stale pin in tests/unit/deploy/test_brain_clock_daemon_relay.py: brain_account_homes.py pinned b938d579fb98..., committed e17a5a6ca261...
 - stale pin in tests/unit/deploy/test_brain_status_cancel_native.py: brain_spawn_helper.py pinned cd242f9f440f..., committed 5b73edeac54c...
 - stale pin in tests/unit/deploy/test_brain_status_cancel_native.py: brain_account_homes.py pinned b938d579fb98..., committed e17a5a6ca261...
 - stale pin in tests/unit/deploy/test_brain_status_cancel_native.py: brain_root_policy.py pinned 0dd54309e51b..., committed 4c8e992223b3...
''',
    'attribution': 'Every implicated test/product file is byte-exact on original c0fa and causal-only 2f365; new E11 test imports/definitions did not introduce these source mismatches. F comparison is per-file below; this result grants no claim about F running gate.',
    'sha256_by_exact_ref': snapshots,
    'mypy_original_cause': {
        'callee': 'trader.store.repos.execution._ownership_history',
        'positional_parameters': [arg.arg for arg in function.args.posonlyargs + function.args.args],
        'caller_line': call.lineno,
        'caller_positional_count': len(call.args),
    },
    'printed_focused_leg': None,
    'no_print_reason': 'Canonical pregate exits RED before printing the all-owner affected command.',
    'receipt_scope': 'Observed static output preserved, not a fabricated native before/after receipt.',
    'preserved_preparation': 'Initial provenance helper refused git show of test_brain_clock_daemon_relay.py because it is absent from exact F. No tracked edit or proof/readiness followed. The corrected helper inventories each exact ref with checked git ls-tree before reading; null denotes confirmed absent path, never failed Git access.',
    'next': 'Root routes cross-owner source mismatches to their owners/integration train. Keep original hot getter causal measurement first, native UNRUN until explicit F release. Do not repair outside six-file lease, bypass pregate, claim ready head or phase acceptance.',
}
out.write_text(json.dumps(record, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
print('PROOF', hashlib.sha256(out.read_bytes()).hexdigest())
print(json.dumps({'mypy_original_cause': record['mypy_original_cause'], 'F_byte_relations': {p: blobs[HEAD, p] == blobs[F, p] for p in paths}}, indent=2))

p = W / 'docs/HANDOFF.md'
old = p.read_bytes()
lines = old.decode('utf-8').splitlines()
state = ('e11_takeover successor SAME task; causal FIRST WIP2f365 test authored, product3 byte-exactc0fa. Current canonical pregate on clean2f365 RED: test_account_seed.py655 missing positions argument plus six stale literal pins in two brain deploy tests. All implicated7files byte-exactc0fa (read-only attribution proof ORIGINAL_SOURCE_PREGATE_RED.json); no outside-lease edit/native/bypass. Pregate exits before printing affected leg; no ready source/fullgate/merge. OPEN1 legacy core_writer hot getter remains UNFIXED pending allowed original-source causal measurement after exclusiveTRAIN6F release. New SystemClock+20k audit+actual FULL Writer/publication hold/loop control1UNRUN, Ruff/format/mypy1 GREEN only. Original metadata-dependency finding REFUTED4fc2da4c/bed ancestor42be, no merge/replay4. UTC9689 source review CLOSED0a557, native27UNRUN. Root routes cross-owner pregate mismatches; next explicit F release ->frozen selector/archive qualification ->causal measurement before exact metadata custody remedy, then clean pregate/printed all-owner affected source-receipted leg before train integration. Full5/6/ABSENT/PAPER remainOPEN.')
for prefix in ('- **ROOT/E11 native QUERY producer CURRENT:**', '| Native QUERY order/fill pending producer |'):
    indexes = [i for i, line in enumerate(lines) if line.startswith(prefix)]
    assert len(indexes) == 1
    lines[indexes[0]] = prefix + ' ' + state if prefix.startswith('-') else prefix + ' e11_takeover / Root coordinator / P6 consumer / win-naji | ' + state + ' |'
prefix = '- ضابط E11 السببي مكتوب أولًا على المصدر القديم:'
indexes = [i for i, line in enumerate(lines) if line.startswith(prefix)]
assert len(indexes) == 1
lines[indexes[0]] = '- ضابط E11 السببي محفوظ وكود المنتج لم يتغير؛ فحص التجهيز الحالي أحمر على استدعاء اختبار ناقص وست بصمات لا تطابق مصادرها، وكل الملفات المعنية مطابقة للمصدر السابق. حُفظ السبب للمنسّق دون تعديل ملفات أصحابها؛ التشغيل الفعلي والإصلاح والقبول باقية.'
assert p.read_bytes() == old
p.write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
for args in (
    ['git', 'diff', '--check'],
    ['git', 'add', '--', 'docs/HANDOFF.md'],
    ['git', 'commit', '-m', 'docs: retain E11 pregate refusal pending source integration'],
    ['git', 'push', 'origin', 'codex/p5-native-query-publication'],
):
    subprocess.run(args, cwd=W, check=True)
print('CHECKPOINT', git('rev-parse', 'HEAD').decode().strip())
