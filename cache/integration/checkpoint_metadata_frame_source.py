from pathlib import Path
import ast
import hashlib
import json
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p5-durable-metadata-frame'
Q = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/durable-metadata-frame-v1'
paths = ['src/trader/risk/durable_repository.py', 'tests/unit/risk/test_durable_metadata_frame.py']
hashes = {p: hashlib.sha256((W / p).read_bytes()).hexdigest() for p in paths}
tests = ast.parse((W / paths[1]).read_text(encoding='utf-8'))
selectors = [x.name for x in tests.body if isinstance(x, ast.FunctionDef) and x.name.startswith('test_')]
assert len(selectors) == 4
for node in ast.walk(tests):
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == 'parametrize':
        first = ast.literal_eval(node.args[0])
        assert 'request' not in (first.split(',') if isinstance(first, str) else first)
old = ast.parse(subprocess.check_output(['git', 'show', 'fee53cbdf:src/trader/risk/durable_repository.py'], cwd=R).decode('utf-8'))
new = ast.parse((W / paths[0]).read_text(encoding='utf-8'))
def methods(tree: ast.Module) -> dict[str, ast.FunctionDef]:
    owner = next(x for x in tree.body if isinstance(x, ast.ClassDef) and x.name == 'DurableRiskRepository')
    return {x.name: x for x in owner.body if isinstance(x, ast.FunctionDef)}
before, after = methods(old), methods(new)
allowed = {'__init__', '_capture_root', '_capture_published', 'financial_digest', '_commit_known_entry', 'commit_entry', 'commit_fill', 'commit_order_outcome', 'commit_reconciliation'}
changed = []
for name, node in before.items():
    if ast.dump(node, include_attributes=False) != ast.dump(after[name], include_attributes=False):
        assert name in allowed, name
        changed.append(name)
assert set(changed) == allowed
for name in ('_persist', 'is_durable', 'read', 'lookup', 'apply_lifecycle', 'commit_state_events', 'expire_due'):
    assert ast.dump(before[name], include_attributes=False) == ast.dump(after[name], include_attributes=False)
evidence = {'status': 'SOURCE_WIP_NATIVE_UNRUN', 'base': 'fee53cbdf081717658fb4c3144a3c13b594e0a12', 'source_sha256': hashes,
    'changed_existing_methods': changed, 'all_other_existing_methods_ast_exact': True, 'new_literal_selectors': selectors,
    'observed_static_checks': {'ruff_check': 'GREEN2', 'ruff_format_check': 'GREEN2', 'mypy_strict': 'GREEN2'},
    'pre_native_static_repair': 'First new-test ruff check flagged TYPE_CHECKING import placement, composite asserts and whole-lifecycle statement count; corrected before any native dispatch, original product source ruff/mypy stayed GREEN.',
    'native': 'UNRUN, no new Docker/native until explicit Claude TRAIN6E terminal/release',
    'limits': ['Only read-side metadata liveness; original controller write publication can still wait on FULL write lock.', 'Original read clone cost retained; 20k fixture is actual Store audit history, not a claim of bounded arbitrary financial ledger cloning.', 'Genuine postCOMMIT Source lease, account/entry denial and full reconciliation remain P6 ownership.']}
(Q / 'SOURCE_CHECKPOINT.json').write_text(json.dumps(evidence, indent=2) + '\n', encoding='utf-8')
p = W / 'docs/HANDOFF.md'
raw = p.read_bytes()
lines = raw.decode('utf-8').splitlines()
status = ('SOURCE WIP: exact fee53 handover, new immutable root/digest publication frame under short noIO metadata lock. Class-local _root property captures every original financial/clock/market assignment; native final methods retain original FULL/CAS/head checks and set final digest before publishing root. Existing _persist/is_durable/read/state/lifecycle/expiry algorithms AST exact; only metadata capture and final pair installation change. New whole4 causal controls prepared: real SystemClock+20k actual audit rows+held Writer+Core heartbeat/physical completion/CAS, real SQL abort, actual clock invalidation, detached data+external actual FULL winner/staleowner refusal. Ruff/check/format/strictmypy2 GREEN; first new-test formatting/lint findings fixed before dispatch and retained in SOURCE_CHECKPOINT.json. Native UNRUN, queued until explicit Claude TRAIN6E terminal/release; no READY/review/native/full/phase acceptance. Next independent P6 source review then only qualified new4+affected exact scope after quiet turn.')
for i, line in enumerate(lines):
    if line.startswith('- **ROOT durable metadata-frame CURRENT:**'):
        lines[i] = '- **ROOT durable metadata-frame CURRENT:** ' + status
    if line.startswith('| Native durable metadata frame and read liveness |'):
        lines[i] = '| Native durable metadata frame and read liveness | Root01a187fc / win-naji; P6 consumer/reviewer | ' + status + ' |'
i = next(i for i, x in enumerate(lines) if x.startswith('## Summary for the user') or x.startswith('## ملخص للمستخدم'))
lines.insert(i + 2, '- إصلاح قراءة الحالة المالية جاهز كمصدر أولي مع٤ ضوابط سببية جديدة؛ فحوص التنسيق والأنواع ناجحة. تشغيل الاختبارات والمراجعة والقبول لم تُغلق بعد، التزامًا بهدوء TRAIN6E.')
assert p.read_bytes() == raw
p.write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
for args in [['git', 'diff', '--check'], ['git', 'add', '--', *paths, 'docs/HANDOFF.md'], ['git', 'commit', '-m', 'risk: publish coherent financial metadata without waiting on FULL I/O'], ['git', 'push', 'origin', 'codex/p5-durable-metadata-frame']]:
    subprocess.run(args, cwd=W, check=True)
print(subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=W, text=True).strip())
